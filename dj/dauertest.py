#!/usr/bin/env python3
"""ZynSimple Dauertest: das Gerät probt allein – stundenlang, z. B. über Nacht.

Es wechselt reihum durch alle eingerichteten Programme (Mischpult, DJ-Pult, Barden Beats, Tekk-Maschine,
Bard Hero), bleibt in jedem ein paar Minuten, lässt dort etwas klingen und drückt wahllos Tasten und Regler
(Mischpult, DJ-Pult, Barden Beats, Bard Hero ab 1.4, Tekk-Maschine ab 0.45 – eine ältere Fassung wird nur
gestartet und beobachtet), und schreibt mit: wie lange jeder Wechsel dauerte, ob ein Programm abgestürzt ist oder hing, Ton-Aussetzer,
Last, Wärme, freier Speicher, Meldungen des Kernels (Unterspannung …).

Zu jedem Fehler (Absturz, Hänger, „nicht bedienbar“, Mixxx-Absturz) steht im Bericht unter „Fehler im Einzelnen“, was
davor geschah: die letzten 20 Aktionen des Tests mit Uhrzeit, welche Prüfung scheiterte und was die Ports antworteten,
die Prozesse des Programms (Zustand, CPU, Speicher, worauf sie warten), Speicher/Last, die Zeilen der Wache und von
haenger.log im Zeitfenster, das System-Protokoll des Dienstes und – im DJ-Pult – der passende Mixxx-Absturzbericht.

Am Ende steht ein Bericht im Ordner „MUSIK gekauft/_Diagnose“ (wird wie alle Diagnosen hochgeladen,
falls eingerichtet), und das Mischpult zeigt die Kurzfassung unter Einstellungen → System → Dauertest.

Abbrechen: BACK lange halten (wie sonst fürs System-Menü) – in jedem Programm, das den Dauertest kennt.
In einer älteren Fassung: dort von Hand das Programm wechseln.

Sicherheit: Solange der Test läuft, erneuert er alle 10 s die Marke /run/zynsimple-dauertest.laeuft. Mischpult,
DJ-Helfer und die Brücke von Barden Beats übergehen dann alles Gefährliche (Programmwechsel, Ausschalten, Update,
Aufnahme, Löschen, Ton-/Netz-Einstellungen). Spuren, Szenen und Einstellungen werden vorher gesichert und am Ende
zurückgespielt – der Test hinterlässt das Gerät so, wie er es vorgefunden hat.

Aufruf:  dauertest.py start [--stunden 6] [--minuten 5]   startet losgelöst (eigener systemd-Auftrag)
         dauertest.py stopp                               beendet nach dem laufenden Abschnitt (≤ 10 s)
         dauertest.py stand                               JSON: läuft?, wo gerade, letztes Ergebnis
         dauertest.py lauf …                              der eigentliche Lauf (ruft „start“ auf)
"""
import collections
import ctypes
import ctypes.util
import json
import os
import random
import re
import shutil
import socket
import struct
import subprocess
import sys
import time
import urllib.request

_HIER = os.path.dirname(os.path.abspath(__file__))
if _HIER not in sys.path:
    sys.path.append(_HIER)
import merker  # noqa: E402   Merker mit Ablaufzeit (gewollter Wechsel, Dauertest räumt auf, Installation läuft)

DATEN = os.environ.get("ZS_DT_DATEN", "/zynthian/zynthian-my-data/zynsimple")
DIAG = os.environ.get("ZS_DIAG_ORDNER", "/zynthian/zynthian-my-data/dj/MUSIK gekauft/_Diagnose")
STAND = os.path.join(DATEN, "dauertest.json")
STOPP = os.environ.get("ZS_DT_STOPP", "/run/zynsimple-dauertest.stopp")
MARKE = os.environ.get("ZS_DT_MARKE", "/run/zynsimple-dauertest.laeuft")
FEHLER_LOG = os.path.join(DATEN, "dauertest-fehler.log")
AUFRAEUMEN = os.environ.get("ZS_DT_AUFRAEUMEN", merker.DT_AUFRAEUMEN)   # „<bis>“: Test vorbei, Stand zurück, Mischpult kommt
RUN = os.environ.get("ZS_DT_RUN", merker.RUN)
# Ziel-Dateien der Programme („was nach dem Ende kommt“). „aus“ = nichts starten: so startet beim Beenden durch den Test
# nicht jedes Programm von sich aus das Mischpult (das kämpfte früher mit dem Test und mit dem Zurückspielen).
ZIEL_DATEIEN = ("zynsimple-dj", "tekk-maschine", "tekkmaschine", "bard-hero", "bardhero", "imres")
WECHSEL_S = 90                 # so lange gilt ein Wechsel des Tests als gewollt (Merker für Wache und Update-Rückfall)
SICHERUNG = os.path.join(DATEN, ".dauertest-sicherung")
# Was vor dem Test gesichert und danach zurückgespielt wird (nur was es gibt): Spuren und Klänge des Mischpults,
# ZynSimple-Einstellungen/Szenen, Tastenbelegung, Einstellungen und Favoriten von Barden Beats
# Hotkeys (dj/kombis.py) – derselbe Pfad, dieselbe Umgebungsvariable
KOMBIS = os.environ.get("ZS_KOMBIS", "/zynthian/zynthian-my-data/tasten-kombis.json")
SICHERN = ["/zynthian/zynthian-my-data/snapshots/last_state.zss",
           os.path.join(DATEN, "settings.json"), os.path.join(DATEN, "zynsimple_state.json"),
           "/zynthian/zynthian-my-data/tasten.json", KOMBIS,
           os.path.join(DATEN, "auftritt.zss"),
           "/zynthian/zynthian-my-data/imres/optionen.json",
           "/zynthian/zynthian-my-data/imres/profil/Default/Local Storage",
           "/zynthian/zynthian-my-data/bardhero/einstellungen.json", "/zynthian/zynthian-my-data/bardhero/rekorde.json",
           # Tekk-Maschine: Einstellungen (auch die gemerkte Regler-Wahl), der laufende Track, die Set-Liste
           "/zynthian/zynthian-my-data/tekkmaschine/einstellungen.json", "/zynthian/zynthian-my-data/tekkmaschine/aktuell.json",
           "/zynthian/zynthian-my-data/tekkmaschine/setliste.json",
           # DJ-Pult (ab 7.1): Einstellungen (☰ → ⚙), Mixxx-Einstellungen, Regler-, Pad- und Übergangs-Belegung
           "/zynthian/zynthian-my-data/zynsimple/zynsimple.json",
           # Klangteppich (ab 10.8): Auswahl, Morph-Ecken, Gesten, gemerkte Vibes
           "/zynthian/zynthian-my-data/zynsimple/klangteppich.json",
           # Gesang (ab 11.57): Effekte, Vorlagen, Tonart, Mikro-Pegel
           "/zynthian/zynthian-my-data/zynsimple/gesang.json",
           # Auftritts-Modus (die Datei selbst): war er vorher aus, ist er danach wieder aus – und umgekehrt
           os.environ.get("ZS_AUFTRITT", "/zynthian/zynthian-my-data/auftritt-modus"), "/zynthian/zynthian-my-data/dj/.mixxx/mixxx.cfg",
           "/zynthian/zynthian-my-data/dj/regler.json", "/zynthian/zynthian-my-data/dj/uebergang.json",
           "/zynthian/zynthian-my-data/dj/pads.json",
           # MIDI-Weg (ab 11.04): gilt für alle Programme – Zufallstasten in Tekk/Barden Beats schalteten am 06.12. das
           # Thru Handpan → Streichfett aus, und nur die App-Dateien kamen zurück. Spiegel midi.json gleich mit.
           os.environ.get("ZG_MIDI_WEG", "/zynthian/zynthian-my-data/midi-weg.json"),
           os.environ.get("ZG_MIDI_JSON", "/zynthian/zynthian-my-data/zyngemeinsam/midi.json")]
# Was die Zufalls-Tasten im DJ-Pult an den Titeln selbst ändern können: Sterne (ALT + ▲▼), gespielt-Zähler, Tempo
# (TEMPO tippen schreibt das Tempo in den Titel), Hotcues (Pads). Diese Spalten werden vorher gemerkt und danach
# zurückgeschrieben – nur, wenn Mixxx nicht läuft.
MIXXX_DB = os.environ.get("ZS_DT_MIXXX_DB", "/zynthian/zynthian-my-data/dj/.mixxx/mixxxdb.sqlite")
ANALYSE_SPALTEN = ("bpm", "beats", "beats_version", "beats_sub_version", "bpm_lock")
DB_SPALTEN = ("rating", "timesplayed", "last_played_at", "played", "bpm", "beats", "beats_version", "beats_sub_version", "bpm_lock")
# Damit die Hotkey-Erkennung (dj/kombis.py) mitgeprüft wird, auch wenn noch keine Hotkeys belegt sind: solange der Test
# läuft, gelten diese harmlosen Test-Hotkeys (die echten werden vorher gesichert und danach zurückgespielt)
TEST_KOMBIS = {
    "mischer": [{"tasten": ["F2", "F1"], "aktion": "kanal_rechts"}, {"tasten": ["F3", "F4"], "aktion": "tap"},
                {"tasten": ["F2", "F3", "F4"], "aktion": "stumm"}, {"tasten": ["F1", "DREH1"], "aktion": "d_laut"},
                {"tasten": ["F4", "DREH2"], "aktion": "d_kanal"}, {"tasten": ["UP", "F1"], "aktion": "freeze"},
                {"tasten": ["ZS3"], "aktion": "kanal_links"}],
    "dj": [{"tasten": ["F1", "F2"], "aktion": "loop4"}, {"tasten": ["F3", "F4"], "aktion": "loop_aus"},
           {"tasten": ["ALT", "PAD", "F2"], "aktion": "hall"}, {"tasten": ["F1", "DREH2"], "aktion": "d_filterA"},
           {"tasten": ["F4", "DREH1"], "aktion": "d_tempoB"}, {"tasten": ["ZS3", "F3"], "aktion": "pad:echo"},
           {"tasten": ["TEMPO", "PLAY"], "aktion": "playB"}],
}


def test_hotkeys():
    """Test-Hotkeys für Programme ohne eigene Hotkeys eintragen (die eigenen bleiben, wie sie sind)."""
    try:
        with open(KOMBIS, encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict):
            d = {}
    except Exception:
        d = {}
    neu = False
    for prog, liste in TEST_KOMBIS.items():
        if not d.get(prog):
            d[prog] = liste
            neu = True
    if neu:
        try:
            with open(KOMBIS + ".neu", "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, indent=1)
            os.replace(KOMBIS + ".neu", KOMBIS)
        except OSError:
            pass


WACHE = os.path.join(DATEN, "wache.log")
SPIELT = os.environ.get("ZS_SPIELT", "/run/zynsimple-spielt")
# Klang-Zustand, den das Mischpult für die Töne herstellt (zynsimple/dauertest.klang_herstellen): Spur, MIDI-Kanal, Grund
TON = os.environ.get("ZS_DT_TON", os.path.join(merker.RUN, "zynsimple-dauertest.ton"))


def ton_zustand(max_alter=60):
    """→ Wörterbuch aus TON (nur, wenn jünger als max_alter s) oder {}"""
    try:
        with open(TON, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and time.time() - float(d.get("t", 0)) <= max_alter:
            return d
    except Exception:
        pass
    return {}


def ton_ziel(tz):
    return f" an „{tz['spur']}“ (Kanal {tz['kanal'] + 1})" if tz.get("spur") and isinstance(tz.get("kanal"), int) else ""


def ton_urteil(tz, spielt_frisch):
    """Kam der Ton der Testnoten an? Seit 11.50 zählt nur der Pegel der Spur, die die Noten bekam (pegel_max vom Mischpult).
    Vorher reichte „irgendetwas im Mischpult klang“ (/run/zynsimple-spielt) – das war auch ohne Synth „ja“ (Rauschen eines
    offenen Eingangs, Klangteppich), und ohne Synth hieß es in der Hälfte der Abschnitte nur „übersprungen“ (7./8.12.2026)."""
    grund = str(tz.get("grund") or "")
    if grund.startswith("keine Spur mit Klangerzeuger"):
        rest = grund.split(" · ", 1)[1] if " · " in grund else ""
        return ("Ton-Prüfung übersprungen: im Mischpult ist gerade keine Spur mit Klangerzeuger (Synth) geladen"
                + (f" ({rest})" if rest else "")
                + (f" · Spuren: {', '.join(tz['spuren'])}" if tz.get("spuren") else ""))
    pm = tz.get("pegel_max")
    if tz.get("spur") and isinstance(pm, (int, float)):
        return (f"Ton kam an: ja (Spitze {pm:.0f} dB)" if pm > -42 else f"Ton kam an: {ton_erklaerung(tz)} (Spitze {pm:.0f} dB)")
    if tz.get("spur") and "pegel_max" in tz:
        return f"Ton kam an: {ton_erklaerung(tz)} (kein Pegel gemessen)"
    # ältere Mischpult-Fassung ohne pegel_max: wie bisher
    return f"Ton kam an: {'ja' if spielt_frisch else ton_erklaerung(tz)}"


def ton_erklaerung(d):
    """Warum kam kein Ton an? (für den Bericht)"""
    if not d:
        return "nein (das Mischpult meldete keinen Klang-Zustand – Ansicht ohne Mischpult oder ältere Fassung)"
    if d.get("grund"):
        return f"nein – {d['grund']}"
    k = d.get("kanal")
    return (f"nein – Spur „{d.get('spur', '?')}“ war bereit (MIDI-Kanal {k + 1 if isinstance(k, int) else '?'}, nicht stumm, "
            f"Fader ≥ 0,5), trotzdem kein Pegel über −42 dB (Klang ohne Ton? Hüllkurve/Lautstärke im Synth?)")
BEFEHL = "/usr/local/bin/zynsimple-dj"
BEFEHL_SOCK = "/tmp/zynsimple-dj-befehl.sock"
EINHEIT = "zynsimple-dauertest"
TAKT = 10                      # Sekunden zwischen zwei Messungen
WECHSEL_GRENZE = 180           # so lange darf ein Wechsel höchstens dauern, sonst gilt er als „hängt“
PRUEF_FEHLSCHLAEGE = 2         # Prüfer: so oft hintereinander (je TAKT s) nicht bedienbar → das Programm hängt
SEITE_STILL_S = 30             # Barden Beats: so lange darf die Seite schweigen (Chromium „Da ist etwas schiefgelaufen“)
TASTEN_AN = True               # wahllos Tasten drücken

# Schlüssel → (Befehl für zynsimple-dj, Dienst, Name)
PROGRAMME = [
    ("zynthian", "zynthian", "Mischpult"),
    ("dj", "zynsimple-dj", "DJ-Pult"),
    ("imres", "imres-buehne", "Barden Beats"),
    ("tekk", "tekk-maschine", "Tekk-Maschine"),
    ("bardhero", "bard-hero", "Bard Hero"),
]


# ---------------------------------------------------------------------------------------------
# kleine Helfer (alle ohne Ausnahme nach außen – der Test selbst darf nie das Problem sein)
# ---------------------------------------------------------------------------------------------
def _lauf(cmd, zeit=8):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=zeit)
    except Exception:
        return None


DJ_START_LOG = "/tmp/zynsimple-dj-start.log"
# wie die Mischpult-Oberfläche beim Wechsel endete (dj/zynthian-stopp.sh): „… STOPP selbst|term|kill <s> <zeit>“
STOPP_LOG = os.environ.get("ZS_STOPP_LOG", "/run/zynsimple-stopp.log")


def _zustand(dienst):
    """active / activating / deactivating (hängt beim Beenden) / inactive / failed"""
    r = _lauf(["systemctl", "is-active", dienst], 4)
    return ((getattr(r, "stdout", "") or "").strip() or "?") if r else "?"


def im_weg(dienst):
    """Läuft noch oder hängt beim Beenden – steht einem neuen Programm also im Weg."""
    return aktiv(dienst) or _zustand(dienst) in ("activating", "deactivating", "reloading")


def aktiv(dienst):
    r = _lauf(["systemctl", "is-active", "--quiet", dienst], 4)
    return bool(r) and r.returncode == 0


def ergebnis(dienst):
    """Wie endete der Dienst zuletzt? „success“ = ordentlich beendet (jemand hat gewechselt), sonst Absturz."""
    r = _lauf(["systemctl", "show", "-p", "Result", "--value", dienst], 4)
    return (r.stdout.strip() if r else "") or "?"


def http(url, daten=None, zeit=6):
    try:
        req = urllib.request.Request(url, data=json.dumps(daten).encode() if daten is not None else None,
                                     headers={"Content-Type": "application/json"},
                                     method="POST" if daten is not None else "GET")
        with urllib.request.urlopen(req, timeout=zeit) as r:
            return json.loads(r.read() or b"{}")
    except Exception:
        return None


def web_port():
    try:
        with open(os.path.join(DATEN, "settings.json"), encoding="utf-8") as f:
            return int(json.load(f).get("web_port", 8090))
    except Exception:
        return 8090


def vorhanden():
    """Welche Programme sind eingerichtet (und damit Teil der Runde)?"""
    erg = [PROGRAMME[0]]
    if shutil.which("mixxx") and os.path.exists("/etc/systemd/system/zynsimple-dj.service"):
        erg.append(PROGRAMME[1])
    if os.path.exists("/usr/local/bin/imres-modus"):
        erg.append(PROGRAMME[2])
    for eintrag, b in ((PROGRAMME[3], "/usr/local/bin/tekk-maschine"), (PROGRAMME[4], "/usr/local/bin/bard-hero")):
        r = _lauf([b, "bereit"], 20) if os.path.exists(b) else None
        if r is not None and r.returncode == 0:
            erg.append(eintrag)
    return erg


def wechsel_merken(sekunden=WECHSEL_S, wer="dauertest"):
    """Für Wache, Selbstrettung und Update-Rückfall: der folgende Wechsel ist gewollt (kein Absturz, nicht retten)."""
    merker.setzen(merker.WECHSEL, sekunden, wer)


def ziele_setzen(wert="aus"):
    """Ziel-Dateien aller Programme setzen (siehe ZIEL_DATEIEN) → Liste der geschriebenen Pfade."""
    erg = []
    for n in ZIEL_DATEIEN:
        p = os.path.join(RUN, f"{n}.ziel")
        try:
            with open(p, "w", encoding="utf-8") as f:
                f.write(wert + "\n")
            erg.append(p)
        except OSError:
            pass
    return erg


def ziele_weg(pfade, wert="aus"):
    """Die selbst gesetzten Ziel-Dateien wieder weg – nur, wenn noch unser Wert drinsteht (sonst gehört sie jemand anderem)."""
    for p in pfade:
        try:
            with open(p, encoding="utf-8") as f:
                if f.read().strip() != wert:
                    continue
            os.remove(p)
        except OSError:
            pass


def jetzt_vorne():
    """Welches Programm ist gerade vorne? → Schlüssel aus PROGRAMME oder ""."""
    for key, dienst, _n in PROGRAMME:
        if aktiv(dienst):
            return key
    return ""


def wechseln(ziel):
    wechsel_merken()
    cmd = [BEFEHL, ziel]
    if shutil.which("systemd-run"):
        cmd = ["systemd-run", "--no-block", "--collect", "--quiet"] + cmd
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception:
        pass


def retten(dienst, grund=""):
    """Prüfer: ein Programm, das hängt, hart beenden – sonst startet das nächste nicht (es wartet, bis das alte weg ist).
    Erst freundlich (stop), nach 15 s mit KILL. Das Programm startet dabei NICHT von selbst das Mischpult (Ziel „aus“)."""
    notiere(f"Prüfer: {dienst} beenden – {grund}")
    gesetzt = ziele_setzen()
    try:
        _lauf(["systemctl", "stop", "--no-block", dienst], 10)
        for _ in range(15):
            if not aktiv(dienst):
                break
            time.sleep(1)
        if aktiv(dienst):
            _lauf(["systemctl", "kill", "-s", "KILL", dienst], 10)
            _lauf(["systemctl", "stop", dienst], 30)
    finally:
        ziele_weg(gesetzt)
    return not aktiv(dienst)


def vor_dem_wechsel(nach, letzter=None, schlaf=time.sleep):
    """Prüfer vor jedem Programmwechsel: läuft das Programm, das gerade vorne ist, noch gescheit? Hängt es, wird es
    hart beendet (und sein Abschnitt im Bericht ergänzt) – sonst bleibt der nächste Wechsel daran hängen."""
    vorne = jetzt_vorne()
    if not vorne or vorne == nach:
        return ""
    dienst = {p[0]: p[1] for p in PROGRAMME}[vorne]
    name = {p[0]: p[2] for p in PROGRAMME}[vorne]
    for _ in range(PRUEF_FEHLSCHLAEGE):
        if _bereit_sicher(vorne):
            return ""
        schlaf(3)
    pruefung = _pruefen_sicher(vorne)[1]
    weg = retten(dienst, "hing vor dem Wechsel")
    text = (f"{name} hing vor dem Wechsel ({pruefung[-1] if pruefung else 'nicht bedienbar'}) – "
            + ("hart beendet" if weg else "ließ sich nicht beenden"))
    if letzter is not None and letzter.get("ziel") == vorne:
        letzter["meldung"] = (letzter.get("meldung") + " · " if letzter.get("meldung") else "") + text
        letzter["fehler"] = True
        letzter.setdefault("kontext", []).append(_kontext_sicher(vorne, dienst, text, time.time(), time.time() - 120, pruefung))
    return text


def _bereit_sicher(ziel):
    try:
        return bereit(ziel)
    except Exception:
        return False


def bereit(ziel):
    """Ist das Programm nicht nur gestartet, sondern bedienbar? (soweit sich das von außen sagen lässt)"""
    return bereit_pruefen(ziel)[0]


def _http_probe(url, zeit=3):
    """Fragt eine Seite ab und sagt, was dabei herauskam: (Antwort oder None, Text für den Bericht)."""
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(urllib.request.Request(url), timeout=zeit) as r:
            roh = r.read()
            try:
                j = json.loads(roh or b"{}")
            except ValueError:
                j = {}
            return (j if isinstance(j, dict) else {}), f"Antwort {r.status} nach {time.monotonic() - t0:.1f} s"
    except Exception as x:
        grund = getattr(x, "reason", None) or x
        return None, f"keine Antwort nach {time.monotonic() - t0:.1f} s ({str(grund)[:80]})"


def _port_text(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            return True, f"Port {port} offen"
    except OSError as x:
        return False, f"Port {port} zu ({x.strerror or x})"


def bereit_pruefen(ziel):
    """Wie bereit(), aber mit Begründung: (bedienbar?, [was genau geprüft wurde und was herauskam]).
    Steht im Bericht, wenn ein Programm zwar läuft, aber nicht bedienbar wurde."""
    texte = []
    if ziel == "zynthian":          # die Handy-Seite des Mischpults antwortet erst, wenn die Oberfläche steht
        basis = f"http://127.0.0.1:{web_port()}"
        j, t = _http_probe(basis + "/api/state")
        texte.append(f"Handy-Seite {basis}/api/state: {t}")
        if j is not None:
            return True, texte
        j, t = _http_probe(basis + "/")
        texte.append(f"Handy-Seite {basis}/: {t}")
        if j is not None:
            return True, texte
        ok, t = _port_text(web_port())
        texte.append(t)
        return ok, texte
    if ziel == "dj":
        r = _lauf(["pgrep", "-x", "mixxx"], 3)
        mixxx = bool(r) and r.returncode == 0
        texte.append("Mixxx läuft" + (f" (PID {r.stdout.split()[0]})" if mixxx and r.stdout.split() else "") if mixxx
                     else "Mixxx läuft nicht (pgrep fand nichts)")
        ok, t = _port_text(web_port())
        texte.append(t + " (Handy-Seite des DJ-Pults)")
        return mixxx and ok, texte
    if ziel == "imres":
        j, t = _http_probe("http://127.0.0.1:8790/zyn/status")
        texte.append(f"Brücke /zyn/status: {t}")
        if j is not None:
            texte.append(f"Modus „{j.get('modus')}“, Seite „{j.get('seite') or '–'}“ (gebraucht: Modus imres und eine Seite)")
        alter = (j or {}).get("seite_alter")          # ab Barden Beats 1.12: wie lange die Seite schon schweigt
        if isinstance(alter, (int, float)) and alter > SEITE_STILL_S:
            texte.append(f"die Seite meldet sich seit {alter:.0f} s nicht mehr (Chromium „Da ist etwas schiefgelaufen“?)")
            return False, texte
        return bool(j) and j.get("modus") == "imres" and bool(j.get("seite")), texte
    return True, texte


def messen():
    m = {}
    try:
        with open("/proc/loadavg") as f:
            m["last"] = float(f.read().split()[0])
    except Exception:
        pass
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            m["temp"] = int(f.read()) / 1000
    except Exception:
        pass
    try:
        with open("/proc/meminfo") as f:
            for z in f:
                if z.startswith("MemAvailable"):
                    m["frei"] = int(z.split()[1]) // 1024
    except Exception:
        pass
    return m


def wache_auswerten(von, bis, pfad=None):
    """Ton-Aussetzer und Kernel-Meldungen, die die Wache zwischen zwei Zeitpunkten mitgeschrieben hat."""
    aus, kernel = 0, []
    try:
        with open(pfad or WACHE, encoding="utf-8", errors="replace") as f:
            jetzt_drin = False
            for z in f:
                m = re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) ", z)
                if m:
                    try:
                        t = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
                    except ValueError:
                        continue
                    jetzt_drin = von <= t <= bis
                    if jetzt_drin:
                        a = re.search(r" aussetzer=(\d+)", z)
                        if a:
                            aus += int(a.group(1))
                elif z.startswith("KERNEL") and jetzt_drin:      # steht ohne eigene Zeit zwischen den Messzeilen
                    kernel.append(z.strip()[:160])
    except OSError:
        pass
    return aus, kernel


# ---------------------------------------------------------------------------------------------
# Kontext zu jedem Fehler: was der Test zuletzt tat, was die Programme und die Wache dazu schrieben
# ---------------------------------------------------------------------------------------------
AKTIONEN = collections.deque(maxlen=4000)    # (zeit, text) – jede Taste, jeder Ton, jeder Wechsel des Tests
_UHR = [time.time]                           # abschnitt() stellt hier seine Uhr ein (in den Tests eine falsche)
HAENGER = os.environ.get("ZS_DT_HAENGER", os.path.join(DATEN, "haenger.log"))
# Stapel aller Fäden, wenn die Mischpult-Oberfläche hart abbricht (faulthandler, zynsimple/__init__.py) bzw. wo ihr Beenden
# hing (Notbremse)
ABSTURZ = os.environ.get("ZS_DT_ABSTURZ", os.path.join(DATEN, "absturz-stapel.log"))


def absturz_stapel(von, bis, pfad=None, n=40):
    """Der letzte Absturz-Stapel aus absturz-stapel.log, wenn die Datei in [von, bis] geschrieben wurde: der Block ab
    „Fatal Python error“ bis zur nächsten Kopfzeile, gekürzt. → Liste von Zeilen (leer = nichts passendes)."""
    pfad = pfad or ABSTURZ
    try:
        if not (von <= os.path.getmtime(pfad) <= bis):
            return []
        with open(pfad, encoding="utf-8", errors="replace") as f:
            zeilen = f.read().splitlines()
    except OSError:
        return []
    start = max((i for i, z in enumerate(zeilen) if z.startswith("Fatal Python error")), default=None)
    if start is None:
        return []
    block = []
    for z in zeilen[start:]:
        if z.startswith("=== Oberfläche gestartet"):
            break
        if z.strip():
            block.append(z[:200])
    return block[:n]
CGROUP = os.environ.get("ZS_DT_CGROUP", "/sys/fs/cgroup/system.slice")
KONTEXT_AKTIONEN = 20


def notiere(text):
    """Eine Aktion des Tests merken – sie steht im Bericht, falls kurz danach etwas schiefgeht."""
    try:
        AKTIONEN.append((_UHR[0](), str(text)[:140]))
    except Exception:
        pass


def letzte_aktionen(bis, n=KONTEXT_AKTIONEN):
    return [x for x in list(AKTIONEN) if x[0] <= bis + 1][-n:]


def _zeit(t):
    return time.strftime("%H:%M:%S", time.localtime(t))


def zeilen_im_fenster(pfad, von, bis, n=12):
    """Die letzten n Zeilen einer Protokolldatei, deren Zeitstempel („JJJJ-MM-TT hh:mm:ss“ am Anfang) zwischen von und
    bis liegt; Zeilen ohne eigene Zeit (Aufrufliste, KERNEL …) gehören zur Zeile davor."""
    erg = []
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            drin = False
            for z in f:
                m = re.match(r"\[?(\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d)", z)
                if m:
                    try:
                        t = time.mktime(time.strptime(m.group(1).replace("T", " "), "%Y-%m-%d %H:%M:%S"))
                        drin = von <= t <= bis
                    except ValueError:
                        pass
                if drin and z.strip():
                    erg.append(z.rstrip()[:220])
    except OSError:
        return None
    return erg[-n:]


# DJ-Start in Abschnitten (Zeitmarken aus zynsimple-dj, dj-sitzung.sh, dj-einrichten.py und dj-helfer.py, seit 11.36)
DJ_POSTEN = [("anfang", "platz", "vorige App beenden"), ("platz", "dienst", "Dienst/JACK"), ("dienst", "sitzung", "X-Start"),
             ("sitzung", "einrichten-anfang", "Bild/Helfer"), ("einrichten-anfang", "einrichten-ende", "Einrichten"),
             ("einrichten-ende", "mixxx", "bis Mixxx-Aufruf"), ("mixxx", "mixxx-fenster", "Mixxx bis Fenster")]
DJ_TEIL_NAMEN = {"bibliothek-pruefen": "Bibliothek prüfen", "ton": "Ton", "controller": "Controller", "ddj-suchen": "DDJ suchen",
                 "musik-stand": "Musik-Ordner", "analyse-pc": "Analyse vom PC", "bibliothek": "Bibliothek",
                 "kiste-handpan": "Kiste Handpan", "kiste-stems": "Kiste Stems", "kiste-favoriten": "Kiste Favoriten",
                 "kisten-playlists": "Playlist-Kisten", "bibliothek-pflegen": "Bibliothek pflegen", "spalten": "Spalten",
                 "mixxx-version": "Mixxx-Version", "zentrale": "Zentrale", "config-js": "Einstellungen", "wiederauf": "Wiederaufnahme"}


def _s(x):
    return f"{x:.1f}".replace(".", ",")


def dj_start_zeiten(von, bis, pfad=None):
    """Zeitmarken des DJ-Starts, der zwischen von und bis begann → {"gesamt", "posten": [(Name, s)], "teile": [(Name, s)],
    "gdb", "versuche", "fenster"} oder None (keine Marken, z. B. ältere Fassung)."""
    marken, teile, zeiten, gdb, versuche = {}, [], {}, False, 0
    try:
        with open(pfad or DJ_START_LOG, encoding="utf-8", errors="replace") as f:
            zeilen = f.readlines()
    except OSError:
        return None
    for z in zeilen:
        w = z.split()
        if len(w) < 4:
            continue
        art = w[2]
        if art == "MARKE" and len(w) >= 5:
            try:
                t = float(w[4])
            except ValueError:
                continue
            if w[3] == "anfang":
                if von <= t <= bis:
                    marken, teile, zeiten, gdb, versuche = {"anfang": t}, [], {}, False, 0
                elif marken and t > bis:
                    break
                continue
            if not marken:
                continue
            if w[3] == "platz":
                versuche += 1
            if w[3] == "mixxx" and len(w) >= 6 and w[5] == "gdb":
                gdb = True
            if w[3] in ("platz",) or w[3] not in marken:      # „platz“: der letzte Versuch zählt
                marken[w[3]] = t
        elif marken and art == "TEILE" and not teile:
            for x in w[4:]:
                n, _, d = x.partition("=")
                try:
                    teile.append((DJ_TEIL_NAMEN.get(n, n), float(d)))
                except ValueError:
                    pass
        elif marken and art == "ZEIT" and len(w) >= 5:
            try:
                zeiten[w[3]] = float(w[4])
            except ValueError:
                pass
    if not marken:
        return None
    posten = []
    for a, b, name in DJ_POSTEN:
        if a in marken and b in marken and marken[b] >= marken[a]:
            posten.append((name, marken[b] - marken[a]))
    ende = marken.get("mixxx-fenster") or marken.get("mixxx") or max(marken.values())
    return {"gesamt": ende - marken["anfang"], "posten": posten, "teile": teile, "gdb": gdb, "versuche": versuche,
            "fenster": "mixxx-fenster" in marken, "vorab_warten": zeiten.get("vorab-warten"),
            "vorab_bibliothek": zeiten.get("vorab-bibliothek"),
            "stopp": mischpult_stopp(marken["anfang"], marken.get("platz", marken["anfang"] + 60) + 1)}


def mischpult_stopp(von, bis, pfad=None):
    """→ („selbst“|„term“|„kill“|„notbremse“, Sekunden[, wo]) des Mischpult-Endes zwischen von und bis, sonst None.
    Schrieb die Oberfläche vorher selbst „NOTBREMSE … <wo>“ (zynsimple/__init__.py), ging sie nicht wirklich selbst:
    ihr Beenden hing, und erst die Notbremse beendete sie – „wo“ ist die Stelle im Hauptfaden."""
    erg, bremse = None, None
    try:
        with open(pfad or STOPP_LOG, encoding="utf-8", errors="replace") as f:
            for z in f:
                w = z.split()
                if len(w) >= 6 and w[2] == "STOPP":
                    try:
                        t, d = float(w[5]), float(w[4])
                    except ValueError:
                        continue
                    if von <= t <= bis:
                        erg = (w[3], d)
                elif len(w) >= 5 and w[2] == "NOTBREMSE":
                    try:
                        t = float(w[4])
                    except ValueError:
                        continue
                    if von <= t <= bis:
                        bremse = " ".join(w[5:]) or "?"
    except OSError:
        return None
    if erg and bremse and erg[0] == "selbst":
        return ("notbremse", erg[1], bremse)
    return erg


def dj_start_text(z):
    """„DJ-Start: 12,3 s (davon vorige App beenden 6,1 s · … · Einrichten 2,1 s [Bibliothek prüfen 0,9 · Ton 0,2])“"""
    if not z:
        return ""
    teile = []
    for name, d in z["posten"]:
        t = f"{name} {_s(d)} s"
        if name == "Einrichten" and z["teile"]:
            t += " [" + " · ".join(f"{n} {_s(x)}" for n, x in z["teile"][:4]) + "]"
        if name == "vorige App beenden" and z.get("stopp"):
            art, d = z["stopp"][:2]
            wo = z["stopp"][2] if len(z["stopp"]) > 2 else "?"
            t += " [" + {"selbst": f"Mischpult ging selbst nach {_s(d)} s",
                         "term": f"Mischpult ging erst nach TERM ({_s(d)} s)",
                         "kill": f"Mischpult hing, abgeschossen nach {_s(d)} s",
                         "notbremse": f"Mischpult-Beenden hing, Notbremse nach {_s(d)} s – hing in {wo} (beenden-haenger.log)"
                         }.get(art, f"{art} {_s(d)} s") + "]"
        if name == "vorige App beenden" and z.get("vorab_warten") and z["vorab_warten"] >= 0.1:
            t += f" + {_s(z['vorab_warten'])} s auf die Bibliotheks-Prüfung gewartet"
        if name == "Mixxx bis Fenster" and z["gdb"]:
            t += " (unter gdb – nur im Dauertest)"
        teile.append(t)
    zusatz = []
    if not z["fenster"]:
        zusatz.append("Mixxx-Fenster nicht gemeldet – gezählt bis zum Mixxx-Aufruf")
    if z["versuche"] > 1:
        zusatz.append(f"{z['versuche']} Versuche")
    return (f"DJ-Start: {_s(z['gesamt'])} s" + (f" (davon {' · '.join(teile)})" if teile else "")
            + (" · " + " · ".join(zusatz) if zusatz else ""))


def haenger_im_fenster(von, bis, pfad=None):
    """Hänger der Mischpult-Oberfläche aus haenger.log zwischen von und bis: je Eintrag Zeit, wie lange (s), wo, und ob
    der Wächter die Oberfläche deshalb neu gestartet hat. Bis 11.30 zählte der Bericht sie nicht mit: „0 Hänger“, obwohl
    in der Nacht zum 7.12. die Oberfläche 44 s stand und einmal neu gestartet wurde."""
    erg, akt = [], None
    try:
        with open(pfad or HAENGER, encoding="utf-8", errors="replace") as f:
            for z in f:
                m = re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) HÄNGER (.*)", z)
                if m:
                    akt = None
                    try:
                        t = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
                    except ValueError:
                        continue
                    if von <= t <= bis:
                        s_ = re.search(r"seit ([\d.,]+) s", m.group(2))
                        akt = {"t": t, "text": m.group(2).strip()[:160], "neustart": False,
                               "s": float(s_.group(1).replace(",", ".")) if s_ else 0.0}
                        erg.append(akt)
                    continue
                if akt is not None and "neu gestartet" in z:
                    akt["neustart"] = True
                    s_ = re.search(r"seit ([\d.,]+) s", z)
                    if s_:
                        akt["s"] = max(akt["s"], float(s_.group(1).replace(",", ".")))
    except OSError:
        return []
    return erg


def oberflaeche_pid(dienst="zynthian", muster=b"zynthian_main.py"):
    """PID der Mischpult-Oberfläche (zynthian_main.py im Dienst) oder None – nur Dateien lesen, kein Befehl."""
    try:
        with open(os.path.join(CGROUP, dienst + ".service", "cgroup.procs")) as f:
            pids = [int(x) for x in f.read().split()]
    except (OSError, ValueError):
        return None
    for pid in pids:
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                if muster in f.read():
                    return pid
        except OSError:
            continue
    return None


_BRUECKE = {"pid": None}


def bruecke_pid():
    """PID der Barden-Beats-Brücke (imres-bruecke.py, läuft immer) oder None. Dauertest 9.12.2026: 3× „Seite schwieg ? s“ –
    das „?“ heißt, die Brücke hatte seit IHREM Start nie von der Seite gehört, sie war also neu angelaufen; warum, stand
    nirgends (ihr Protokoll war nicht im Bericht)."""
    return oberflaeche_pid("imres-bruecke", b"imres-bruecke.py")


def prozesse(dienst, warten=0.5):
    """Was tun die Prozesse eines Dienstes gerade? Zustand (R läuft, S schläft, D wartet aufs Gerät), Rechenzeit über
    eine halbe Sekunde, Speicher und worauf der Kern sie warten lässt (wchan). Kostet nur ein paar Dateizugriffe."""
    pids = []
    try:
        with open(os.path.join(CGROUP, dienst + ".service", "cgroup.procs")) as f:
            pids = [int(x) for x in f.read().split()]
    except (OSError, ValueError):
        r = _lauf(["systemctl", "show", "-p", "MainPID", "--value", dienst], 4)
        try:
            pids = [int(r.stdout.strip())] if r and int(r.stdout.strip()) > 0 else []
        except (ValueError, AttributeError):
            pids = []

    def zeit_von(pid):
        try:
            with open(f"/proc/{pid}/stat") as f:
                teile = f.read().rsplit(")", 1)[1].split()
            return int(teile[11]) + int(teile[12]), teile[0]
        except (OSError, IndexError, ValueError):
            return None, "?"
    vorher = {p: zeit_von(p)[0] for p in pids[:40]}
    if vorher:
        time.sleep(warten)
    takt = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
    erg = []
    for pid, v in vorher.items():
        n, zustand = zeit_von(pid)
        if n is None:
            continue
        info = {"pid": pid, "zustand": zustand, "cpu": round(100.0 * (n - (v or n)) / takt / max(warten, 0.01), 1)}
        try:
            with open(f"/proc/{pid}/comm") as f:
                info["name"] = f.read().strip()
        except OSError:
            info["name"] = "?"
        try:
            with open(f"/proc/{pid}/status") as f:
                for z in f:
                    if z.startswith("VmRSS:"):
                        info["mb"] = int(z.split()[1]) // 1024
                    elif z.startswith("Threads:"):
                        info["faeden"] = int(z.split()[1])
        except (OSError, ValueError):
            pass
        try:
            with open(f"/proc/{pid}/wchan") as f:
                info["wartet"] = f.read().strip()
        except OSError:
            pass
        erg.append(info)
    erg.sort(key=lambda x: (-x["cpu"], -x.get("mb", 0)))
    return erg


def dienst_zustand(dienst):
    r = _lauf(["systemctl", "show", "-p", "ActiveState,SubState,Result,ExecMainStatus,NRestarts", dienst], 4)
    if not r or not getattr(r, "stdout", ""):
        return ""
    return " · ".join(z.strip() for z in r.stdout.splitlines() if z.strip())


def journal(dienst, von, bis, n=25):
    """Zeilen aus dem System-Protokoll des Dienstes im Zeitfenster (None, wenn journalctl fehlt)."""
    if not shutil.which("journalctl"):
        return None
    r = _lauf(["journalctl", "-u", dienst, "--since", f"@{int(von)}", "--until", f"@{int(bis) + 1}", "--no-pager", "-q",
               "-o", "short-iso", "-n", str(n)], 8)
    if not r or getattr(r, "returncode", 1) != 0:
        return None
    return [z[:220] for z in r.stdout.splitlines() if z.strip()][-n:]


def wer_schaltete(von, bis, n=20):
    """Wer hat in der Zeit welches Programm gestartet oder beendet? Journal aller Programm-Dienste und JACK zusammen,
    nur die Start-/Stopp-Zeilen, dazu die offenen systemd-Aufträge. Dauertest 6.12. 09:40: das DJ-Pult wurde gestartet und
    in derselben Sekunde wieder beendet, danach lief das Mischpult – wer es angestoßen hatte, stand nirgends.
    → Liste von Zeilen (leer, wenn nichts) oder None, wenn journalctl fehlt."""
    if not shutil.which("journalctl"):
        return None
    cmd = ["journalctl", "--since", f"@{int(von)}", "--until", f"@{int(bis) + 1}", "--no-pager", "-q", "-o", "short-iso"]
    for d in [p[1] for p in PROGRAMME] + ["jack2"]:
        cmd += ["-u", d if d.endswith(".service") else d + ".service"]
    r = _lauf(cmd, 8)
    if not r or getattr(r, "returncode", 1) != 0:
        return None
    muster = ("Starting", "Started", "Stopping", "Stopped", "Deactivated", "canceled", "Failed", "failed", "Killing",
              "Main process exited", "Scheduled restart")
    erg = [z[:220] for z in (getattr(r, "stdout", "") or "").splitlines() if any(m in z for m in muster)][-n:]
    j = _lauf(["systemctl", "list-jobs", "--no-pager", "--no-legend"], 4)
    jobs = [z.strip()[:160] for z in (getattr(j, "stdout", "") or "").splitlines() if z.strip()] if j else []
    if jobs:
        erg.append("offene systemd-Aufträge: " + " | ".join(jobs[:6]))
    return erg


def mixxx_bericht(t, fenster=120):
    """Der Absturzbericht von Mixxx (mixxx-absturz-JJJJ-MM-TT_hhmmss.txt im Diagnose-Ordner), der zu dieser Zeit passt."""
    beste = None
    try:
        namen = os.listdir(DIAG)
    except OSError:
        return ""
    for n in namen:
        m = re.match(r"mixxx-absturz-(\d{4}-\d\d-\d\d_\d{6})\.txt$", n)
        if not m:
            continue
        try:
            d = abs(time.mktime(time.strptime(m.group(1), "%Y-%m-%d_%H%M%S")) - t)
        except ValueError:
            continue
        if d <= fenster and (beste is None or d < beste[0]):
            beste = (d, n)
    return beste[1] if beste else ""


RUCKLER_ART = {"ui": "Bedienung stand", "ton": "Ton im Browser stockte", "xrun": "JACK-Aussetzer"}


def _ruckler_text(h, alle=None):
    """Ein Eintrag aus /zyn/haenger der Brücke → „11:57:41 ton (Ton im Browser stockte) 180 ms · vollster Kern 92 % · 41 °C · …“.
    alle: das ganze Bühnen-Protokoll – steht darin eine „Ursache Stillstand“ (Barden Beats 1.22: welches Skript, welche
    Funktion) bis 10 s nach dem Ruckler, kommt sie dazu."""
    try:
        t = h["t"] if h["t"] < 1e11 else h["t"] / 1000
        teile = [f"{time.strftime('%H:%M:%S', time.localtime(t))} {h.get('art', '?')} ({RUCKLER_ART.get(h.get('art'), '?')})"
                 + (f" {h['ms']} ms" if isinstance(h.get("ms"), (int, float)) else "")]
        if isinstance(h.get("cpu"), (int, float)):
            teile.append(f"vollster Kern {h['cpu']:.0f} %")
        if isinstance(h.get("temp"), (int, float)):
            teile.append(f"{h['temp']:.0f} °C")
        if h.get("drossel"):
            teile.append(str(h["drossel"])[:40])
        if h.get("info"):
            teile.append(str(h["info"])[:80])
        if alle and h.get("art") == "ui":
            u = next((x for x in alle if isinstance(x, dict) and "Ursache Stillstand" in str(x.get("info", ""))
                      and isinstance(x.get("t"), (int, float)) and -2 <= (x["t"] if x["t"] < 1e11 else x["t"] / 1000) - t <= 10), None)
            if u:
                teile.append("→ " + str(u["info"]).replace("Ursache Stillstand: ", "Ursache: ")[:140])
        return " · ".join(teile)
    except Exception:
        return str(h)[:120]


def kontext(ziel, dienst, meldung, t, von, pruefung=None, mit_prozessen=True):
    """Alles, was zu einem Fehler im Bericht stehen soll: letzte Aktionen, Prüfung, Prozesse, Speicher/Last, Wache,
    Protokolle des Programms. → Liste von Zeilen (schon eingerückt)."""
    z = [f"  {_zeit(t)}  {meldung}"]
    akt = letzte_aktionen(t)
    z.append(f"    Letzte {len(akt)} Aktionen des Tests:" if akt else "    Letzte Aktionen des Tests: keine")
    z += [f"      {_zeit(a)}  {txt}" for a, txt in akt]
    if pruefung:
        z.append("    Bedienbar-Prüfung:")
        z += [f"      {x}" for x in pruefung]
    zst = dienst_zustand(dienst)
    if zst:
        z.append(f"    Dienst {dienst}: {zst}")
    if mit_prozessen:
        pr = prozesse(dienst)
        if pr:
            z.append(f"    Prozesse von {dienst} (Rechenzeit über ½ s):")
            for p in pr[:6]:
                z.append(f"      {p['pid']:>7} {p['name'][:16]:16s} Zustand {p['zustand']}  CPU {p['cpu']:5.1f} %  "
                         f"{p.get('mb', '?')} MB  {p.get('faeden', '?')} Fäden" + (f"  wartet in {p['wartet']}" if p.get("wartet") not in (None, "", "0") else ""))
        elif aktiv(dienst):
            z.append(f"    Prozesse von {dienst}: nicht lesbar")
        else:
            z.append(f"    Prozesse von {dienst}: keiner läuft")
    m = messen()
    z.append(f"    Gerät jetzt: Last {m.get('last', '?')} · frei {m.get('frei', '?')} MB · {m.get('temp', '?')} °C")
    w = zeilen_im_fenster(WACHE, von - 30, t + 15, 8)
    if w is not None:
        z.append(f"    Wache {_zeit(von - 30)}–{_zeit(t + 15)}:" + ("" if w else " nichts"))
        z += [f"      {x}" for x in w]
    if ziel == "zynthian":
        h = zeilen_im_fenster(HAENGER, von - 60, t + 15, 15)
        z.append("    haenger.log (Mischpult): " + ("gibt es nicht" if h is None else "nichts im Zeitfenster" if not h else ""))
        z += [f"      {x}" for x in h or []]
        ab = absturz_stapel(von - 60, t + 60)
        if ab:
            z.append("    Absturz-Stapel (absturz-stapel.log – welcher Faden was tat, als die Oberfläche abbrach):")
            z += [f"      {x}" for x in ab]
    if ziel == "dj":
        n = mixxx_bericht(t)
        z.append("    Mixxx-Absturzbericht: " + (n + " (im Diagnose-Ordner)" if n else "keiner zu dieser Zeit"))
        sl = zeilen_im_fenster(DJ_START_LOG, von - 30, t + 15, 12)
        if sl is not None:
            z.append("    Start-Protokoll des DJ-Pults:" + ("" if sl else " nichts im Zeitfenster"))
            z += [f"      {x}" for x in sl]
    if not aktiv(dienst):
        # stand ein anderes Programm im Weg? („deactivating“ = hängt beim Beenden)
        andere = [f"{p[2]}: {_zustand(p[1])}" for p in PROGRAMME if p[1] != dienst]
        z.append("    Andere Programme: " + " · ".join(andere))
    j = journal(dienst, von - 30, t + 15)
    if j is not None:
        z.append(f"    journalctl -u {dienst}:" + ("" if j else " nichts im Zeitfenster"))
        z += [f"      {x}" for x in j]
    if ziel == "imres":
        # die Brücke liefert Seite, Tasten und Zustand – lief sie neu an, verliert die Seite ihre Verbindung
        zb = dienst_zustand("imres-bruecke")
        if zb:
            z.append(f"    Dienst imres-bruecke: {zb}")
        jb = journal("imres-bruecke", von - 30, t + 15, 20)
        if jb is not None:
            z.append("    journalctl -u imres-bruecke:" + ("" if jb else " nichts im Zeitfenster"))
            z += [f"      {x}" for x in jb]
    if not aktiv(dienst) or ziel == "dj":
        ws = wer_schaltete(von - 30, t + 15)
        if ws is not None:
            z.append("    Wer startete/beendete (alle Programme + JACK):" + ("" if ws else " nichts im Zeitfenster"))
            z += [f"      {x}" for x in ws]
    return z


# ---------------------------------------------------------------------------------------------
# In den Programmen etwas klingen lassen
# ---------------------------------------------------------------------------------------------
def an_helfer(text):
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        s.sendto(text.encode(), BEFEHL_SOCK)
        s.close()
    except OSError:
        pass


def an_mixxx(cc, wert):
    an_helfer(f"CC {int(cc)} {int(wert)}")


def marke():
    try:
        open(MARKE, "w").close()
    except OSError:
        pass


def sichern():
    """Stand vor dem Test wegschreiben (nur einmal – eine liegengebliebene Sicherung ist der echte Stand von vorher)."""
    if os.path.isdir(SICHERUNG):
        return
    tmp = SICHERUNG + ".neu"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, exist_ok=True)
    fehlten = []
    for nr, pfad in enumerate(SICHERN):
        try:
            if os.path.isdir(pfad):
                shutil.copytree(pfad, os.path.join(tmp, str(nr)))
            elif os.path.isfile(pfad):
                shutil.copy2(pfad, os.path.join(tmp, str(nr)))
            else:
                fehlten.append(pfad)     # gab es vorher nicht (z. B. noch keine Hotkeys) → danach wieder weg
        except OSError:
            pass
    with open(os.path.join(tmp, "fehlten.json"), "w", encoding="utf-8") as f:
        json.dump(fehlten, f)
    try:
        db_merken(os.path.join(tmp, "mixxx-titel.json"))
    except Exception as x:
        print("Titel merken:", x)
    os.replace(tmp, SICHERUNG)


def _db_spalten(con):
    da = {r[1] for r in con.execute("PRAGMA table_info(library)")}
    return [c for c in DB_SPALTEN if c in da]


def db_merken(ziel):
    if not os.path.exists(MIXXX_DB):
        return
    import base64
    import sqlite3
    con = sqlite3.connect(f"file:{MIXXX_DB}?mode=ro", uri=True, timeout=10)
    try:
        sp = _db_spalten(con)
        titel = {}
        for r in con.execute("SELECT id, " + ", ".join(sp) + " FROM library"):
            titel[r[0]] = [base64.b64encode(v).decode() if isinstance(v, bytes) else v for v in r[1:]]
        cues = [list(r) for r in con.execute("SELECT id, track_id, type, position, length, hotcue, label, color FROM cues WHERE type = 1")]
    finally:
        con.close()
    with open(ziel, "w", encoding="utf-8") as f:
        json.dump({"spalten": sp, "titel": titel, "hotcues": cues}, f)


def db_zurueck(quelle):
    """Sterne, gespielt-Zähler, Tempo und Hotcues der Titel auf den Stand von vor dem Test. → Zahl geänderter Titel"""
    if not os.path.exists(quelle) or not os.path.exists(MIXXX_DB):
        return 0
    import base64
    import sqlite3
    with open(quelle, encoding="utf-8") as f:
        d = json.load(f)
    sp = d["spalten"]
    con = sqlite3.connect(MIXXX_DB, timeout=10)
    n = 0
    try:
        jetzt = {r[0]: list(r[1:]) for r in con.execute("SELECT id, " + ", ".join(sp) + " FROM library")}
        for tid, werte in d["titel"].items():
            alt = [base64.b64decode(v) if sp[i] == "beats" and isinstance(v, str) else v for i, v in enumerate(werte)]
            if int(tid) in jetzt and not any(alt[i] for i, c in enumerate(sp) if c in ANALYSE_SPALTEN):
                # vor dem Test noch nicht analysiert: eine Analyse, die während des Tests dazukam (Zynthian oder PC),
                # bleibt – nur Sterne/gespielt-Zähler kommen zurück
                for i, c in enumerate(sp):
                    if c in ANALYSE_SPALTEN:
                        alt[i] = jetzt[int(tid)][i]
            if int(tid) in jetzt and jetzt[int(tid)] != alt:
                con.execute("UPDATE library SET " + ", ".join(f"{c} = ?" for c in sp) + " WHERE id = ?", alt + [int(tid)])
                n += 1
        gemerkt = {c[0] for c in d["hotcues"]}
        con.execute("DELETE FROM cues WHERE type = 1 AND id NOT IN (" + ",".join("?" * len(gemerkt)) + ")" if gemerkt
                    else "DELETE FROM cues WHERE type = 1", list(gemerkt))
        for c in d["hotcues"]:
            con.execute("INSERT OR REPLACE INTO cues (id, track_id, type, position, length, hotcue, label, color) VALUES (?,?,?,?,?,?,?,?)", c)
        con.commit()
    finally:
        con.close()
    return n


def _sicherungs_nr(pfad):
    """Nummer von pfad in SICHERN (oder None)."""
    echt = os.path.realpath(pfad)
    for nr, p in enumerate(SICHERN):
        if os.path.realpath(p) == echt:
            return nr
    return None


def test_laeuft_mit_sicherung():
    return os.path.isdir(SICHERUNG)


def echter_stand(pfad):
    """Woher liest man den Stand, den du selbst eingestellt hast? Läuft ein Dauertest, ist das die Sicherung von vor dem
    Test (das Live-Exemplar kann Test-Hotkeys und Zufallsänderungen enthalten). → Pfad oder None (gab es nicht)."""
    nr = _sicherungs_nr(pfad) if os.path.isdir(SICHERUNG) else None
    if nr is None:
        return pfad if os.path.exists(pfad) else None
    q = os.path.join(SICHERUNG, str(nr))
    return q if os.path.exists(q) else None


def uebernehmen(pfad, aendern=None):
    """Von Hand (Zentrale) während eines Dauertests Geändertes auch in die Sicherung schreiben – sonst spielte das Ende
    des Tests den alten Stand darüber. aendern=None: die ganze Datei, so wie sie jetzt ist; aendern=f: f(daten) auf das
    gesicherte JSON anwenden (nur der geänderte Teil – der Rest bleibt der Stand von vor dem Test).
    → True, wenn eine Sicherung angepasst wurde."""
    if not os.path.isdir(SICHERUNG):
        return False
    nr = _sicherungs_nr(pfad)
    if nr is None:
        return False
    q = os.path.join(SICHERUNG, str(nr))
    fl = os.path.join(SICHERUNG, "fehlten.json")
    try:
        with open(fl, encoding="utf-8") as f:
            fehlten = list(json.load(f))
    except (OSError, ValueError):
        fehlten = []
    if aendern is None:
        if os.path.isfile(pfad):
            shutil.copy2(pfad, q + ".neu")
            os.replace(q + ".neu", q)
            neu_da = True
        else:                                  # von Hand gelöscht → nach dem Test ebenfalls weg
            try:
                os.remove(q)
            except OSError:
                pass
            neu_da = False
    else:
        try:
            with open(q, encoding="utf-8") as f:
                daten = json.load(f)
        except (OSError, ValueError):
            daten = {}
        r = aendern(daten)
        daten = daten if r is None else r
        with open(q + ".neu", "w", encoding="utf-8") as f:
            json.dump(daten, f, ensure_ascii=False, indent=1)
        os.replace(q + ".neu", q)
        neu_da = True
    p_ = SICHERN[nr]
    if neu_da and p_ in fehlten:
        fehlten.remove(p_)
    elif not neu_da and p_ not in fehlten:
        fehlten.append(p_)
    with open(fl + ".neu", "w", encoding="utf-8") as f:
        json.dump(fehlten, f)
    os.replace(fl + ".neu", fl)
    return True


def zurueckspielen(behalten=False):
    """Stand von vor dem Test zurückspielen. Endgültig (behalten=False) nur, wenn weder das Mischpult noch die
    Bühne läuft – sonst überschreiben sie ihn beim Beenden wieder."""
    if not os.path.isdir(SICHERUNG):
        return False
    try:
        with open(os.path.join(SICHERUNG, "fehlten.json"), encoding="utf-8") as f:
            fehlten = set(json.load(f))
    except (OSError, ValueError):
        fehlten = set()
    for nr, pfad in enumerate(SICHERN):
        q = os.path.join(SICHERUNG, str(nr))
        if pfad in fehlten:                   # vor dem Test gab es das nicht: was der Test angelegt hat, kommt weg
            try:
                if os.path.isdir(pfad):
                    shutil.rmtree(pfad, ignore_errors=True)
                elif os.path.exists(pfad):
                    os.remove(pfad)
            except OSError:
                pass
            continue
        try:
            if os.path.isdir(q):
                shutil.rmtree(pfad, ignore_errors=True)
                shutil.copytree(q, pfad)
            elif os.path.isfile(q):
                shutil.copy2(q, pfad)
        except OSError:
            pass
    if not behalten:
        r_ = _lauf(["pgrep", "-x", "mixxx"], 3)
        if not (getattr(r_, "returncode", 1) == 0):               # Mixxx läuft nicht (sonst schriebe es beim Beenden darüber)
            try:
                n = db_zurueck(os.path.join(SICHERUNG, "mixxx-titel.json"))
                if n:
                    print(f"Dauertest: {n} Titel auf den Stand von vorher zurückgesetzt (Sterne, Tempo, Zähler, Hotcues)")
            except Exception as x:
                print("Titel zurück:", x)
                with open(FEHLER_LOG, "a", encoding="utf-8") as f:
                    f.write(time.strftime("%F %T ") + f"Titel zurücksetzen ging nicht: {x}\n")
        shutil.rmtree(SICHERUNG, ignore_errors=True)
    return True


def warten_bis_aus(dienste, zeit=40):
    t0 = time.time()
    while time.time() - t0 < zeit and any(aktiv(d) for d in dienste):
        time.sleep(1)


# Wahllose Tasten. Im Mischpult drückt ZynSimple selbst (zynsimple/dauertest.py, sobald die Marke da ist).
BB_TASTEN = ["MIXER", "CTRL", "ZS3", "TEMPO", "PAD", "F1", "F2", "F3", "F4", "STOP", "PLAY", "UP", "SEL", "LEFT", "DOWN",
             "RIGHT", "BACK", "MENU"]          # ohne REC (keine Aufnahmen); MENU/BACK nur kurz


def bb_zufall():
    r = random.random()
    if r < 0.6:
        name = random.choice(BB_TASTEN)
        art = "kurz" if name in ("MENU", "BACK") else random.choice(["kurz", "kurz", "kurz", "mittel", "lang"])
        notiere(f"Taste {name} ({art})")
        http("http://127.0.0.1:8790/zyn/taste", {"name": name, "art": art}, zeit=3)
    elif r < 0.7:
        art = random.choice(["druck", "los"])
        notiere(f"Taste ALT ({art})")
        http("http://127.0.0.1:8790/zyn/taste", {"name": "ALT", "art": art}, zeit=3)
    else:
        nr, d = random.randrange(4), random.choice([-5, -1, 1, 1, 3, 12])
        notiere(f"Regler {nr + 1} um {d:+d}")
        http("http://127.0.0.1:8790/zyn/dreh", {"nr": nr, "d": d}, zeit=3)


# Programme mit eigenem Tasten-Helfer (tasten.py → Socket): dieselben Meldungen, die der Helfer schickt.
# Nur für Programme, die den Dauertest kennen (Marke beachten: kein System-Menü, keine Einstellungen, kein Update) –
# die Tekk-Maschine kann das ab 0.45.
APP_SOCK = {"bardhero": "/tmp/bardhero-spiel.sock", "tekk": "/tmp/tekk-ui.sock"}
APP_TASTEN = ["MENU", "MIXER", "CTRL", "ZS3", "ALT", "TEMPO", "PAD", "F1", "STOP", "PLAY", "F2", "BACK", "UP", "SEL",
              "F3", "LEFT", "DOWN", "RIGHT", "F4", "DREH1", "DREH2", "DREH3", "DREH4"]      # ohne REC; nie BACK_LANG


APP_AB = {"bardhero": ("/zynthian/zynthian-my-data/bard-hero/VERSION", (1, 4)),
          "tekk": ("/zynthian/zynthian-my-data/tekk-maschine/VERSION", (0, 45))}


def kennt_dauertest(ziel):
    """Wahllos gedrückt wird nur in Programmen, die die Sperre des Dauertests kennen – eine ältere Fassung
    würde auf Zufallstasten hin auch ausschalten, aktualisieren oder Einstellungen ändern."""
    if ziel in ("zynthian", "dj"):
        return True
    if ziel == "imres":
        return bool((http("http://127.0.0.1:8790/zyn/status", zeit=3) or {}).get("kennt_dauertest"))
    if ziel in APP_AB and ziel in APP_SOCK:
        try:
            with open(APP_AB[ziel][0], encoding="utf-8") as f:
                v = tuple(int(x) for x in re.findall(r"\d+", f.read())[:2])
            return v >= APP_AB[ziel][1]
        except Exception:
            return False
    return False


def an_app(ziel, text):
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        s.setblocking(False)
        s.sendto(text.encode(), APP_SOCK[ziel])
        s.close()
    except OSError:
        pass


def app_zufall(ziel):
    if random.random() < 0.2:                   # mehrere Tasten zusammen (Hotkeys, Ebenen)
        namen = random.sample(APP_TASTEN, random.choice([2, 2, 3]))
        notiere("Tasten zusammen: " + " + ".join(namen))
        for n in namen:
            an_app(ziel, f"T {n} 1 {time.monotonic():.6f}")
            time.sleep(random.choice([0.02, 0.1, 0.5]))
        if random.random() < 0.3:
            nr, d = random.randrange(4), random.choice([-3, 1, 2])
            notiere(f"  dabei Regler {nr + 1} um {d:+d}")
            an_app(ziel, f"D {nr} {d}")
        for n in reversed(namen):
            an_app(ziel, f"T {n} 0 {time.monotonic():.6f}")
        return
    if random.random() < 0.75:
        name = random.choice(APP_TASTEN)
        dauer = random.choice([0.05, 0.05, 0.3, 1.0])
        notiere(f"Taste {name} ({dauer:g} s)")
        an_app(ziel, f"T {name} 1 {time.monotonic():.6f}")
        time.sleep(dauer)
        an_app(ziel, f"T {name} 0 {time.monotonic():.6f}")
    else:
        nr, d = random.randrange(4), random.choice([-5, -1, 1, 1, 3, 12])
        notiere(f"Regler {nr + 1} um {d:+d}")
        an_app(ziel, f"D {nr} {d}")


def dj_zufall():
    """Tasten 1–20 und die vier Regler, so wie der DJ-Helfer sie an Mixxx gibt (BACK und MENU lässt der Helfer aus).
    Alles geht durch den Hotkey-Erkenner des Helfers – auch mehrere Tasten zusammen und Tasten + Regler."""
    erlaubt = [n for n in range(1, 21) if n not in (1, 9, 10, 13)]         # ohne MENU, REC, STOP, BACK
    if random.random() < 0.25:
        namen = random.sample(erlaubt, random.choice([2, 2, 3]))
        notiere("Tasten zusammen: " + " + ".join(str(x) for x in namen))
        for nr in namen:
            an_helfer(f"T {nr} 1")
            time.sleep(random.choice([0.02, 0.1, 0.6]))
        if random.random() < 0.4:
            for _ in range(random.randint(1, 4)):
                nr, d = random.randint(1, 4), random.choice([-3, -1, 1, 2])
                notiere(f"  dabei Regler {nr} um {d:+d}")
                an_helfer(f"D {nr} {d}")
        for nr in reversed(namen):
            an_helfer(f"T {nr} 0")
        return
    if random.random() < 0.7:
        nr = random.choice([n for n in range(1, 25) if n not in (1, 9, 13)])     # ohne MENU, REC, BACK
        dauer = random.choice([0.05, 0.05, 0.3, 1.2])
        notiere(f"Taste {nr} ({dauer:g} s)")
        an_helfer(f"T {nr} 1")
        time.sleep(dauer)
        an_helfer(f"T {nr} 0")
    else:
        nr, d = random.randint(1, 4), random.choice([-5, -1, 1, 1, 3, 12])
        notiere(f"Regler {nr} um {d:+d}")
        an_mixxx(nr, 64 + d)


def dj_spielen(deck):
    """Zufälligen Titel ins Deck laden und starten (über die Handy-Seite des DJ-Pults)."""
    basis = f"http://127.0.0.1:{web_port()}"
    j = http(basis + "/api/bib?q=", zeit=10) or {}
    titel = j.get("titel") or []
    if not titel:
        return "keine Titel in der Bibliothek"
    t = random.choice(titel)
    notiere(f"Titel {t.get('id')} in Deck {'A' if deck == 1 else 'B'} laden")
    r = http(basis + "/api/bib/laden", {"id": t.get("id"), "deck": deck}, zeit=25)
    if r is None or r.get("fehler"):
        return "Laden ging nicht: " + str((r or {}).get("fehler") or "keine Antwort")
    time.sleep(4)
    notiere(f"Deck {'A' if deck == 1 else 'B'} starten")
    an_mixxx(114, deck)
    return f"Deck {'A' if deck == 1 else 'B'} spielt „{str(t.get('title') or t.get('titel') or '?')[:40]}“"


def buehne_spielen():
    notiere("PLAY (Band spielt)")
    r = http("http://127.0.0.1:8790/zyn/taste", {"name": "PLAY", "art": "kurz"})
    return "PLAY gedrückt – die Band spielt" if r is not None else "PLAY ging nicht"


# ALSA-Sequencer (libasound über ctypes, keine Zusatzpakete). Werte aus alsa/seq.h und alsa/seq_event.h.
SEQ_OPEN_OUTPUT, SEQ_NONBLOCK = 1, 1
SEQ_CAP_READ, SEQ_CAP_SUBS_READ = 1 << 0, 1 << 5
SEQ_TYPE_MIDI_GENERIC, SEQ_TYPE_APPLICATION = 1 << 1, 1 << 20
SEQ_NOTEON, SEQ_NOTEOFF, SEQ_CONTROLLER = 6, 7, 10
SEQ_QUEUE_DIRECT, SEQ_ADR_SUBSCRIBERS, SEQ_ADR_UNKNOWN = 253, 254, 253
SEQ_CLIENTS = os.environ.get("ZS_DT_SEQ_CLIENTS", "/proc/asound/seq/clients")
SEQ_NAME = b"Dauertest"           # bewusst ohne „ZynSimple“: das Mischpult blendet eigene Anschlüsse in der Geräteliste aus


def seq_ereignis(status, d1, d2, port):
    """Ein MIDI-Befehl (status, d1, d2) als snd_seq_event_t (28 Bytes): direkt, an alle Abonnenten des Ports.
    Aufbau: type flags tag queue | time (8) | source (client, port) | dest (client, port) | data (12)."""
    art, kanal = status & 0xF0, status & 0x0F
    if art == 0x90:
        typ, daten = SEQ_NOTEON, struct.pack("<BBBBI4x", kanal, d1 & 0x7F, d2 & 0x7F, 0, 0)
    elif art == 0x80:
        typ, daten = SEQ_NOTEOFF, struct.pack("<BBBBI4x", kanal, d1 & 0x7F, d2 & 0x7F, 0, 0)
    elif art == 0xB0:
        typ, daten = SEQ_CONTROLLER, struct.pack("<B3xIi", kanal, d1 & 0x7F, d2 & 0x7F)
    else:
        raise ValueError(f"MIDI-Befehl {status:#x} wird nicht gebraucht")
    return struct.pack("<BBBB8xBBBB", typ, 0, 0, SEQ_QUEUE_DIRECT, 0, port & 0xFF, SEQ_ADR_SUBSCRIBERS, SEQ_ADR_UNKNOWN) + daten


def seq_clients(pfad=None):
    """/proc/asound/seq/clients lesen → {client: {"name", "art", "ports": {port: {"name", "zu": [(c, p)], "von": [(c, p)]}}}}
    (None, wenn die Datei fehlt – dann ist der Sequencer nicht geladen)."""
    try:
        with open(pfad or SEQ_CLIENTS, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return None
    erg, cl, po = {}, None, None
    for z in text.splitlines():
        m = re.match(r'\s*Client\s+(\d+)\s*:\s*"([^"]*)"\s*\[([^\]]*)\]', z)
        if m:
            cl = erg.setdefault(int(m.group(1)), {"name": m.group(2), "art": m.group(3), "ports": {}})
            po = None
            continue
        m = re.match(r'\s*Port\s+(\d+)\s*:\s*"([^"]*)"', z)
        if m and cl is not None:
            po = cl["ports"].setdefault(int(m.group(1)), {"name": m.group(2), "zu": [], "von": []})
            continue
        m = re.match(r"\s*(Connecting To|Connected From):\s*(.*)", z)
        if m and po is not None:
            ziele = [(int(a), int(b)) for a, b in re.findall(r"(\d+):(\d+)", m.group(2))]
            po["zu" if m.group(1).startswith("Connecting") else "von"] += ziele
    return erg


def seq_ziele(clients, ich, port):
    """Wohin gehen die Töne? Abonnenten unseres Ports (a2jmidid holt jeden neuen Anschluss von selbst nach JACK) –
    sonst ein Vorschlag, wohin wir uns selbst verbinden: der virtuelle MIDI-Anschluss (sein Sequencer-Port ist
    nie „belegt“, JACK liest ihn als Hardware-Eingang) oder Midi Through. Nie f_midi (USB zum Rechner)!
    → (schon_verbunden: [(name, c, p)], vorschlag: (name, c, p) oder None)"""
    if not clients:
        return [], None
    meins = ((clients.get(ich) or {}).get("ports") or {}).get(port) or {}
    da = [((clients.get(c) or {}).get("name") or f"Client {c}", c, p) for c, p in meins.get("zu", [])]
    # Der MIDI-Verteiler (zyngemeinsam) abonniert jeden neuen Anschluss nur zum Mithören, ins Mischpult reicht er nichts weiter.
    # Bis 11.83 galt er als Weg nach JACK: 28 von 28 Runden so „Ton kam an: nein“, über VirMIDI 85 von 86 „ja“ (22.–24.12.2026).
    da = [x for x in da if not re.search(r"zyngemeinsam", x[0], re.I)]
    if da:
        return da, None
    for muster in (r"Virtual Raw MIDI|VirMIDI", r"Midi Through"):
        for c in sorted(clients):
            if c != ich and re.search(muster, clients[c]["name"], re.I) and clients[c]["ports"]:
                return [], (clients[c]["name"], c, min(clients[c]["ports"]))
    return [], None


class SeqAnschluss:
    """Eigener ALSA-Sequencer-Client „Dauertest“ mit einem Ausgang „Noten“ – kann nie „belegt“ sein, anders als die
    Geräte von snd-virmidi, die jackd (MIDI-Treiber „raw“) samt aller 16 Unteranschlüsse selbst öffnet."""

    def __init__(self, lib=None, warten=1.5):
        self.lib = lib or ctypes.CDLL(ctypes.util.find_library("asound") or "libasound.so.2")
        self.h = ctypes.c_void_p()
        self.port = -1
        self.weg = ""
        self.fehlgeschlagen = 0
        L = self.lib
        L.snd_strerror.restype = ctypes.c_char_p
        r = L.snd_seq_open(ctypes.byref(self.h), b"default", SEQ_OPEN_OUTPUT, SEQ_NONBLOCK)
        if r < 0:
            raise OSError(f"snd_seq_open: {L.snd_strerror(r).decode(errors='replace')}")
        try:
            L.snd_seq_set_client_name(self.h, SEQ_NAME)
            self.port = L.snd_seq_create_simple_port(self.h, b"Noten", SEQ_CAP_READ | SEQ_CAP_SUBS_READ,
                                                     SEQ_TYPE_MIDI_GENERIC | SEQ_TYPE_APPLICATION)
            if self.port < 0:
                raise OSError(f"Port anlegen: {L.snd_strerror(self.port).decode(errors='replace')}")
            self.client = L.snd_seq_client_id(self.h)
            self._verbinden(warten)
        except Exception:
            self.schliessen()
            raise

    def _verbinden(self, warten):
        da, vorschlag = [], None
        t0 = time.monotonic()
        while True:                                # a2jmidid braucht einen Augenblick, bis es den neuen Anschluss abonniert
            cl = seq_clients()
            da, vorschlag = seq_ziele(cl, self.client, self.port)
            if da or cl is None or time.monotonic() - t0 >= warten:
                break
            time.sleep(0.25)
        if da:
            self.weg = f"ALSA-Sequencer {self.client}:{self.port} → " + ", ".join(f"{n} ({c}:{p})" for n, c, p in da)
        elif vorschlag:
            n, c, p = vorschlag
            r = self.lib.snd_seq_connect_to(self.h, self.port, c, p)
            if r < 0:
                raise OSError(f"Verbinden mit {n}: {self.lib.snd_strerror(r).decode(errors='replace')}")
            self.weg = f"ALSA-Sequencer {self.client}:{self.port} → {n} ({c}:{p}, selbst verbunden)"
        elif cl is None:
            self.weg = f"ALSA-Sequencer {self.client}:{self.port} (Verbindungen nicht lesbar)"
        else:
            raise OSError("niemand hört auf den Sequencer-Anschluss (kein a2jmidid, kein VirMIDI, kein Midi Through)")

    def senden(self, status, d1, d2):
        if not self.h:
            return False
        ev = ctypes.create_string_buffer(seq_ereignis(status, d1, d2, self.port), 28)
        r = self.lib.snd_seq_event_output_direct(self.h, ev)
        if r < 0:
            self.fehlgeschlagen += 1
        return r >= 0

    def schliessen(self):
        if self.h:
            try:
                self.lib.snd_seq_close(self.h)
            except Exception:
                pass
            self.h = ctypes.c_void_p()


class Noten:
    """Spielt im Mischpult Töne, so als wäre ein Keyboard angesteckt. Ob sie ankommen, hängt davon ab, ob eine Spur auf
    MIDI hört – das Mischpult meldet in /run/zynsimple-spielt, wenn Ton anliegt; daraus liest der Bericht „Ton kam an“.

    Weg 1 (seit 8.2): eigener ALSA-Sequencer-Anschluss (SeqAnschluss). a2jmidid reicht ihn nach JACK weiter, sonst
    verbinden wir ihn mit dem Sequencer-Port des virtuellen MIDI-Anschlusses.
    Weg 2 (Rückfall, wie bis 8.1): das Gerät /dev/snd/midiC*D* von snd-virmidi direkt beschreiben. Das ging auf dem
    Gerät nie: jackd öffnet mit dem MIDI-Treiber „raw“ alle 16 Unteranschlüsse selbst → „Device or resource busy“."""
    TOENE = [50, 53, 55, 57, 60, 62, 65, 67]

    def __init__(self, seq_fabrik=None):
        self.fd = None
        self.seq = None
        self.an = None
        self.zahl = 0
        self.grund = ""
        self.weg = ""
        try:
            self.seq = (seq_fabrik or SeqAnschluss)()
            self.weg = self.seq.weg
            notiere(f"Töne über {self.weg}")
            return
        except Exception as x:
            self.seq = None
            seq_grund = f"Sequencer: {x}"
        self._raw_oeffnen()
        if self.fd is not None:
            notiere(f"Töne über {self.weg} (Sequencer ging nicht: {seq_grund})")
        else:
            self.grund = f"{seq_grund} · {self.grund}" if self.grund else seq_grund

    def _raw_oeffnen(self):
        try:
            karten = open("/proc/asound/cards").read()
            if "VirMIDI" not in karten:
                _lauf(["modprobe", "snd-virmidi", "midi_devs=1"], 6)
                time.sleep(1)
                karten = open("/proc/asound/cards").read()
            m = re.search(r"^\s*(\d+)\s+\[[^\]]*\]:\s+VirMIDI", karten, re.M)
            self.grund = "kein virtueller MIDI-Anschluss"
            if m:
                # Ein Anschluss kann schon belegt sein (jackd, DJ-Helfer …) – dann den nächsten
                for d in range(8):
                    pf = f"/dev/snd/midiC{m.group(1)}D{d}"
                    if not os.path.exists(pf):
                        break
                    try:
                        self.fd = os.open(pf, os.O_WRONLY | os.O_NONBLOCK)
                        self.grund = ""
                        self.weg = pf
                        break
                    except OSError as x:
                        self.grund = f"virtueller MIDI-Anschluss belegt ({x.strerror})"
        except Exception as x:
            self.fd = None
            self.grund = f"virtueller MIDI-Anschluss: {x}"

    def bereit(self):
        return self.seq is not None or self.fd is not None

    def _schreiben(self, b):
        if self.seq is not None:
            try:
                return self.seq.senden(*b)
            except Exception:
                return False
        if self.fd is None:
            return False
        try:
            os.write(self.fd, bytes(b))
            return True
        except OSError:
            return False

    def kanal(self):
        """MIDI-Kanal der Spur, die das Mischpult für die Töne bereit gemacht hat (TON), sonst Kanal 1."""
        k = ton_zustand().get("kanal")
        return k if isinstance(k, int) and 0 <= k < 16 else 0

    def naechster(self):
        if self.an is not None:
            self._schreiben([0x80 | getattr(self, "_k", 0), self.an, 0])
        self._k = self.kanal()
        self.an = random.choice(self.TOENE)
        if self._schreiben([0x90 | self._k, self.an, 90]):
            self.zahl += 1
            notiere(f"Ton {self.an}")

    def aus(self):
        k = getattr(self, "_k", 0)
        if self.an is not None:
            self._schreiben([0x80 | k, self.an, 0])
            self.an = None
        if self.bereit():
            self._schreiben([0xB0 | k, 123, 0])     # alle Noten aus
        if self.seq is not None:
            self.seq.schliessen()
            self.seq = None
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None


# ---------------------------------------------------------------------------------------------
# Der Lauf
# ---------------------------------------------------------------------------------------------
def stand_schreiben(d):
    try:
        os.makedirs(DATEN, exist_ok=True)
        with open(STAND + ".neu", "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(STAND + ".neu", STAND)
    except OSError:
        pass


def stand_lesen():
    try:
        with open(STAND, encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        d = {}
    d["laeuft"] = bool(d.get("laeuft")) and aktiv(EINHEIT)
    return d


def abschnitt(prog, sekunden, schlaf=time.sleep, uhr=time.time):
    """Ein Programm: hin wechseln, bleiben, messen. Liefert ein Wörterbuch für den Bericht."""
    ziel, dienst, name = prog
    _UHR[0] = uhr
    e = {"name": name, "ziel": ziel, "beginn": uhr(), "meldung": "", "aktion": "", "abbruch": False, "kontext": []}
    # zuletzt gesehene PID (auch aus dem vorigen Bühnen-Abschnitt): so zählt auch ein Neustart der Brücke dazwischen
    bruecke = [_BRUECKE.get("pid") or bruecke_pid()] if ziel == "imres" else []
    # 1) wechseln und Zeit nehmen
    t0 = uhr()
    if not aktiv(dienst):
        notiere(f"Wechsel zu {name}")
        wechseln(ziel)
    else:
        notiere(f"{name} läuft schon")
    zweiter = False
    while uhr() - t0 < WECHSEL_GRENZE and not (aktiv(dienst) and bereit(ziel)):
        if os.path.exists(STOPP):
            e["abbruch"] = True
            return e
        if not zweiter and not aktiv(dienst) and uhr() - t0 >= WECHSEL_GRENZE / 2:
            # Prüfer: nach der halben Zeit noch nicht da – meist hängt das alte Programm noch. Alles andere hart beenden,
            # dann ein zweiter Anlauf (statt 3 min zu warten und danach alle weiteren Programme scheitern zu lassen)
            zweiter = True
            haengen = [p for p in PROGRAMME if p[1] != dienst and im_weg(p[1])]
            for p in haengen:
                retten(p[1], f"{name} startet nicht, solange es läuft")
            e["zweiter_anlauf"] = ", ".join(p[2] for p in haengen) or "–"
            notiere(f"Wechsel zu {name}: zweiter Anlauf")
            wechseln(ziel)
        marke()
        schlaf(1)
    e["wechsel"] = round(uhr() - t0, 1)
    if zweiter and aktiv(dienst):
        e["meldung"] = ("erst im zweiten Anlauf gestartet" + (f" (vorher hing noch: {e['zweiter_anlauf']} – hart beendet)"
                                                              if e["zweiter_anlauf"] != "–" else ""))
        e["fehler"] = True
        # auch hier: warum kam es erst im zweiten Anlauf? (Start-Protokoll, wer startete/beendete) – bisher stand im
        # Bericht nur die Zeile im Verlauf (Dauertest 6.12.: 4× „erst im zweiten Anlauf“ ohne jede Angabe)
        e["kontext"].append(_kontext_sicher(ziel, dienst, e["meldung"], uhr(), t0, mit_prozessen=False))
    if not aktiv(dienst):
        e["meldung"] = f"HÄNGT: nach {WECHSEL_GRENZE} s nicht gestartet"
        e["fehler"] = True
        e["kontext"].append(_kontext_sicher(ziel, dienst, e["meldung"], uhr(), t0))
        return e
    if not bereit(ziel):
        # noch einmal mit Begründung: welche Prüfung scheiterte, was antworteten die Ports, lief der Prozess, wie viel CPU
        pruefung = _pruefen_sicher(ziel)[1]
        e["meldung"] = f"gestartet, aber nach {WECHSEL_GRENZE} s nicht bedienbar"
        if pruefung:
            e["meldung"] += f" ({pruefung[-1]})"
        e["fehler"] = True
        e["kontext"].append(_kontext_sicher(ziel, dienst, e["meldung"], uhr(), t0, pruefung))
    # 2) bleiben, etwas klingen lassen, messen
    noten = Noten() if ziel == "zynthian" else None
    tasten = TASTEN_AN and ziel != "zynthian" and kennt_dauertest(ziel)
    lasten, temps, freie = [], [], []
    pids_gesehen = []
    ton = False
    getan = 0
    pruefen = "nicht bedienbar" not in e["meldung"]     # war es gar nicht erst bedienbar, steht das schon im Bericht
    schlecht = 0
    start = uhr()
    while uhr() - start < sekunden:
        if os.path.exists(STOPP):
            e["abbruch"] = True
            break
        vergangen = uhr() - start
        try:
            if ziel == "dj" and getan == 0 and vergangen >= 15:
                e["aktion"] = dj_spielen(1)
                getan = 1
            elif ziel == "dj" and getan == 1 and vergangen >= sekunden / 2:
                e["aktion"] += " · " + dj_spielen(2)
                getan = 2
            elif ziel == "imres" and getan == 0 and vergangen >= 20:
                e["aktion"] = buehne_spielen()
                getan = 1
        except Exception as x:               # eine misslungene Aktion ist kein Grund, den Test zu beenden
            e["aktion"] += f" (Aktion: {x})"
            getan += 1
        # zwischen zwei Messungen: im Mischpult alle 2 s ein Ton; in DJ-Pult und Bühne wahllose Tasten
        for _ in range(TAKT // 2):
            marke()
            if noten:
                noten.naechster()
            if tasten and vergangen >= 30:
                for _ in range(random.randint(1, 5)):
                    try:
                        if ziel == "dj":
                            dj_zufall()
                        elif ziel == "imres":
                            bb_zufall()
                        else:
                            app_zufall(ziel)
                    except Exception:
                        pass
                    e["tasten"] = e.get("tasten", 0) + 1
            schlaf(2)
        if ziel == "zynthian":
            # Lief die Oberfläche zwischendurch neu an? (8.12.2026 15:05: neuer Prozess 25 s nach dem Start, kein Hänger,
            # kein Eintrag im Bericht – nur an der Wache zu sehen; danach fehlte im Mischpult der DIN-Eingang)
            pid = oberflaeche_pid(dienst)
            if pid:
                if pids_gesehen and pid != pids_gesehen[-1]:
                    e.setdefault("neustarts", []).append(uhr())
                if not pids_gesehen or pid != pids_gesehen[-1]:
                    pids_gesehen.append(pid)
        if ziel == "imres":
            bp = bruecke_pid()
            if bp and bruecke and bruecke[-1] and bp != bruecke[-1]:
                e.setdefault("bruecke_neu", []).append(uhr())
            if bp:
                bruecke.append(bp)
        m = messen()
        for schluessel, sammlung in (("last", lasten), ("temp", temps), ("frei", freie)):
            if isinstance(m.get(schluessel), (int, float)):   # nicht gemessen ist nicht null → gar nicht erst sammeln
                sammlung.append(m[schluessel])
        if ziel == "zynthian":
            try:
                ton = ton or uhr() - os.path.getmtime(SPIELT) < 30
            except OSError:
                pass
        if pruefen and aktiv(dienst):
            # Prüfer: läuft es noch gescheit? (Dienst aktiv heißt nicht bedienbar – z. B. Chromium zeigt
            # „Da ist etwas schiefgelaufen“, Mixxx weg, Mischpult-Oberfläche steht)
            schlecht = 0 if _bereit_sicher(ziel) else schlecht + 1
            if schlecht >= PRUEF_FEHLSCHLAEGE:
                pruefung = _pruefen_sicher(ziel)[1]
                e["meldung"] = (f"HÄNGT nach {int(uhr() - start)} s: läuft, aber nicht mehr bedienbar"
                                + (f" ({pruefung[-1]})" if pruefung else ""))
                e["fehler"] = True
                e["kontext"].append(_kontext_sicher(ziel, dienst, e["meldung"], uhr(), max(start, uhr() - 120), pruefung))
                e["meldung"] += " – hart beendet" if retten(dienst, "nicht mehr bedienbar") else " – ließ sich nicht beenden"
                break
        if not aktiv(dienst):
            schlaf(3)
            if not aktiv(dienst) and ziel == "zynthian" and [h for h in haenger_im_fenster(start - 5, uhr() + 5)
                                                                if h["neustart"]]:
                # Der Wächter hat die hängende Oberfläche neu gestartet – das ist kein Wechsel von Hand (bis 11.30
                # endete der Test so: „von Hand das Programm gewechselt“, 7.12. 04:23). Warten, ob sie wiederkommt.
                t1 = uhr()
                while uhr() - t1 < 90 and not aktiv(dienst) and not os.path.exists(STOPP):
                    marke()
                    schlaf(2)
                if aktiv(dienst):
                    notiere(f"{name}: vom Wächter neu gestartet – Test läuft weiter")
                    continue
            if not aktiv(dienst):
                if ergebnis(dienst) == "success":
                    e["meldung"] = "von Hand das Programm gewechselt – Test beendet"
                    e["abbruch"] = True
                else:
                    e["meldung"] = f"ABSTURZ nach {int(uhr() - start)} s ({ergebnis(dienst)})"
                    e["fehler"] = True
                    e["kontext"].append(_kontext_sicher(ziel, dienst, e["meldung"], uhr(), max(start, uhr() - 120),
                                                        mit_prozessen=False))
                break
    if noten:
        noten.aus()
        weg = getattr(noten, "weg", "")
        tz = ton_zustand(max_alter=10 ** 9)
        if tz and float(tz.get("t") or 0) < e["beginn"]:
            tz = {}                       # noch vom vorigen Abschnitt – in diesem meldete das Mischpult nichts
        e["aktion"] = (f"{noten.zahl} Töne gespielt{ton_ziel(tz)}{' über ' + weg if weg else ''} · " + ton_urteil(tz, ton)
                       if noten.zahl else f"{getattr(noten, 'grund', '') or 'kein MIDI-Anschluss für Töne'} – ohne Töne")
    e["ende"] = uhr()
    if ziel == "zynthian" and e.get("neustarts"):
        n_ = len(e["neustarts"])
        e["aktion"] += f" · Oberfläche lief {n_}× zwischendurch neu an (neuer Prozess, ohne Hänger-Meldung)"
        for t_ in e["neustarts"][:2]:
            e["kontext"].append(_kontext_sicher(ziel, dienst, "Oberfläche lief neu an (neuer Prozess)", t_, max(e["beginn"], t_ - 60),
                                                mit_prozessen=False))
    if ziel == "zynthian":
        hg = haenger_im_fenster(e["beginn"] - 5, e["ende"] + 5)
        e["haenger"] = hg
        lang = [h for h in hg if h["neustart"] or h["s"] >= 6]
        if hg:
            e["aktion"] += (f" · {len(hg)} Hänger der Oberfläche (längster {max(h['s'] for h in hg):.0f} s"
                            + (f", {sum(1 for h in hg if h['neustart'])}× vom Wächter neu gestartet" if any(h["neustart"] for h in hg) else "")
                            + ")")
        if lang:
            e["fehler"] = True
            e["meldung"] = (e["meldung"] + " · " if e["meldung"] else "") + "Oberfläche hing: " + "; ".join(
                f"{time.strftime('%H:%M:%S', time.localtime(h['t']))} {h['s']:.0f} s ({h['text'][h['text'].find(' in ') + 4:][:60] if ' in ' in h['text'] else h['text'][:60]})"
                + (" → neu gestartet" if h["neustart"] else "") for h in lang)
            for h in lang:
                e["kontext"].append(_kontext_sicher(ziel, dienst, "Oberfläche hing", h["t"], max(e["beginn"], h["t"] - 60),
                                                    mit_prozessen=False))
    if ziel == "imres" and bruecke and bruecke[-1]:
        _BRUECKE["pid"] = bruecke[-1]
    if ziel == "imres" and e.get("bruecke_neu"):
        e["aktion"] += f" · Brücke (imres-bruecke) lief {len(e['bruecke_neu'])}× neu an"
        for t_ in e["bruecke_neu"][:2]:
            e["kontext"].append(_kontext_sicher(ziel, dienst, "Brücke von Barden Beats lief neu an (neuer Prozess)", t_,
                                                max(e["beginn"], t_ - 60), mit_prozessen=False))
    if ziel == "imres":                       # Barden Beats zählt seine Ruckler selbst (Bild oder Ton stand kurz)
        j = http("http://127.0.0.1:8790/zyn/haenger", zeit=4) or {}
        def _seit_beginn(h):
            return (isinstance(h, dict) and isinstance(h.get("t"), (int, float))
                    and (h["t"] if h["t"] < 1e11 else h["t"] / 1000) >= e["beginn"])
        e["ruckler"] = sum(1 for h in (j.get("liste") or []) if _seit_beginn(h))
        # jeden echten Ruckler einzeln: Uhrzeit, Art, wie lang, Kern-Last/Wärme – nur die Zahl je Abschnitt verriet nicht,
        # ob er am Anfang (Start der Seite) oder mitten im Spielen kam und wie groß er war (Dauertest 7.12.2026)
        e["ruckler_einzeln"] = [_ruckler_text(h, j.get("alle")) for h in (j.get("liste") or []) if _seit_beginn(h)][:8]
        # „arten“ der Brücke zählt die letzten 120 Einträge, nicht diesen Abschnitt – im Bericht stand so „xrun 116“ je
        # Runde, obwohl es 1–7 waren (Dauertest 6.12.). Darum selbst aus „alle“ zählen, nur seit Beginn des Abschnitts.
        if isinstance(j.get("alle"), list):
            arten = {}
            for h in j["alle"]:
                if _seit_beginn(h):
                    arten[str(h.get("art", "?"))] = arten.get(str(h.get("art", "?")), 0) + 1
            e["ruckler_arten"] = arten
        elif isinstance(j.get("arten"), dict):
            e["ruckler_arten"] = {str(k): v for k, v in j["arten"].items() if isinstance(v, int) and v > 0}
            e["ruckler_arten_alt"] = True
    # Wurde in diesem Abschnitt gar nicht gemessen (z. B. weil der Test gleich zu Beginn abbrach), steht None statt 0 –
    # im Bericht wird daraus „–“. Vorher las sich die letzte Zeile wie ein kaltes, leeres Gerät: „Last 0.00/0.00
    # 0.0 °C  frei 0 MB“ (Dauertest-Bericht alles-2026-12-16_104748, letzte Zeile).
    e["last"] = round(max(lasten), 2) if lasten else None
    e["last_mittel"] = round(sum(lasten) / len(lasten), 2) if lasten else None
    e["temp"] = round(max(temps), 1) if temps else None
    e["frei"] = min(freie) if freie else None
    e["aussetzer"], e["kernel"] = wache_auswerten(e["beginn"], e["ende"] + TAKT)
    e["aussetzer"] = aussetzer_gesamt(e["aussetzer"], e.get("ruckler_arten"))
    if ziel == "dj":                          # wo die Zeit beim Start hinging (Zeitmarken, seit 11.36)
        try:
            e["dj_start"] = dj_start_zeiten(e["beginn"] - 5, e["ende"])
        except Exception:
            e["dj_start"] = None
    # Mixxx startet nach einem Absturz von selbst neu (dj-sitzung.sh) – der Dienst bleibt also „aktiv“. Damit der
    # Absturz trotzdem zählt, schreibt die Sitzung jeden in MIXXX_ABSTUERZE (bis 6.91 blieb das unbemerkt: „Fehler 0“).
    if ziel == "dj":
        zeiten = mixxx_absturz_zeiten(e["beginn"], e["ende"] + 5)
        if zeiten:
            e["fehler"] = True
            e["meldung"] = (e["meldung"] + " · " if e["meldung"] else "") + \
                f"Mixxx {len(zeiten)}× abgestürzt (von selbst neu gestartet, Bericht im Diagnose-Ordner)"
            for t in zeiten:
                e["kontext"].append(_kontext_sicher(ziel, dienst, "Mixxx abgestürzt", t, max(e["beginn"], t - 120),
                                                    mit_prozessen=False))
    return e


def _pruefen_sicher(ziel):
    try:
        return bereit_pruefen(ziel)
    except Exception as x:
        return False, [f"Prüfung selbst ging schief: {x}"]


def _kontext_sicher(ziel, dienst, meldung, t, von, pruefung=None, mit_prozessen=True):
    """kontext(), aber nie mit Ausnahme – der Test selbst darf nie das Problem sein."""
    try:
        return kontext(ziel, dienst, meldung, t, von, pruefung, mit_prozessen)
    except Exception as x:
        return [f"  {_zeit(t)}  {meldung}", f"    (Kontext ließ sich nicht sammeln: {x})"]


MIXXX_ABSTUERZE = os.environ.get("ZS_DT_MIXXX_ABSTUERZE", "/run/zynsimple-mixxx-abstuerze")


def mixxx_absturz_zeiten(von, bis):
    """Wann ist Mixxx zwischen von und bis abgestürzt? (Zeilen „zeit rückgabe“ von dj-sitzung.sh)"""
    erg = []
    try:
        with open(MIXXX_ABSTUERZE, encoding="utf-8") as f:
            for z in f:
                try:
                    t = float(z.split()[0])
                except (ValueError, IndexError):
                    continue
                if von <= t <= bis:
                    erg.append(t)
    except OSError:
        pass
    return erg


def mixxx_abstuerze(von, bis):
    """Wie oft ist Mixxx zwischen von und bis abgestürzt?"""
    return len(mixxx_absturz_zeiten(von, bis))


def aussetzer_gesamt(wache_zahl, ruckler_arten):
    """Ton-Aussetzer eines Abschnitts: was die Wache zählte ODER was die Bühne als JACK-Aussetzer („xrun“) meldete – das
    Größere von beiden (nicht die Summe: dieselben Aussetzer können in beiden stehen). Die Wache sieht nur, was im
    Journal von jack2 steht; die Brücke von Barden Beats bekommt jeden Aussetzer direkt von JACK. Dauertest 13.12.2026:
    01:36 meldete die Bühne 118 JACK-Aussetzer, die Wache keinen – oben stand „0 Ton-Aussetzer“."""
    try:
        x = int((ruckler_arten or {}).get("xrun", 0) or 0)
    except (TypeError, ValueError, AttributeError):
        x = 0
    return max(int(wache_zahl or 0), x)


def kurzfassung(liste, beginn, ende):
    fehler = [x for x in liste if x.get("fehler")]
    aus = sum(x.get("aussetzer", 0) for x in liste)
    wechsel = [x["wechsel"] for x in liste if "wechsel" in x]
    kern = sum(len(x.get("kernel") or []) for x in liste)
    dauer = (ende - beginn) / 3600
    text = (f"{dauer:.1f} h · {len(liste)} Wechsel"
            + (f" (⌀ {sum(wechsel) / len(wechsel):.0f} s, längster {max(wechsel):.0f} s)" if wechsel else "")
            + f" · {len(fehler)} Abstürze/Hänger · {aus} Ton-Aussetzer"
            + (f" · {kern} Kernel-Meldungen" if kern else ""))
    return ("✓ " if not fehler and not kern else "⚠ ") + text


# Welche Fassungen liefen? (Steht oben im Bericht – sonst ist hinterher nicht klar, ob ein Update schon drauf war.)
VERSIONEN = (("ZynSimple", os.path.join(DATEN, "VERSION")),
             ("Tekk-Maschine", "/zynthian/zynthian-my-data/tekk-maschine/VERSION"),
             ("Barden Beats", "/zynthian/zynthian-my-data/imres/seite/zynthian/VERSION"),
             ("Bard Hero", "/zynthian/zynthian-my-data/bard-hero/VERSION"))


def versionen(liste_=None):
    """→ „ZynSimple 9.7 · Tekk-Maschine 1.0 · …“ (nur, was installiert ist)"""
    teile = []
    for name, pfad in (liste_ or VERSIONEN):
        try:
            with open(pfad, encoding="utf-8") as f:
                v = f.read().strip().splitlines()[0][:20]
        except (OSError, IndexError):
            continue
        if v:
            teile.append(f"{name} {v}")
    return " · ".join(teile)


def _pc_nebenher(beginn):
    """Hat ein PC während des Tests Titel analysiert oder Stems gerechnet? (Dateien gingen übers WLAN hin und her –
    fürs Lesen der Aussetzer wichtig)"""
    z = []
    for umg, vorgabe, was in (("ZS_ANALYSE_PC_AKTIV", "/run/zynsimple-analyse-pc", "Titel analysiert (eingetragen erst nach "
                                                                                     "dem Zurückspielen)"),
                              ("ZS_STEMS_PC_AKTIV", "/run/zynsimple-stems-pc", "Stems gerechnet (fertige Stem-Dateien "
                                                                              "abgelegt)")):
        p = os.environ.get(umg, vorgabe)
        try:
            if os.path.getmtime(p) >= beginn:
                with open(p, encoding="utf-8") as f:
                    wer = f.read().strip() or "ein PC"
                z.append(f"Nebenher: {wer} hat {was} – der Zynthian hat dafür nur Dateien verschickt und angenommen")
        except OSError:
            pass
    return z + ([""] if z else [])


def messwert(wert, form="{:4.2f}", breite=4):
    """Ein Messwert fürs Protokoll. Nicht gemessen ist nicht null: statt „0.00“ steht dann „–“ (rechtsbündig, damit
    die Spalten stehen bleiben)."""
    if not isinstance(wert, (int, float)) or isinstance(wert, bool):
        return "–".rjust(breite)
    return form.format(wert)


def _messwerte(teil, schluessel):
    """Alle wirklich gemessenen Werte eines Programms (None und Fehlendes fallen weg)."""
    return [x[schluessel] for x in teil
            if isinstance(x.get(schluessel), (int, float)) and not isinstance(x.get(schluessel), bool)]


def bericht(liste, beginn, ende, grund, nur=None):
    v = versionen()
    z = [f"ZynSimple Dauertest{' · nur ' + ', '.join(nur) if nur else ''} · {time.strftime('%F %H:%M', time.localtime(beginn))} bis "
         f"{time.strftime('%F %H:%M', time.localtime(ende))} · beendet: {grund}"] + ([f"Fassungen: {v}"] if v else []) + \
        [kurzfassung(liste, beginn, ende), ""] + _pc_nebenher(beginn)
    # je Programm zusammengefasst
    z.append("Je Programm:")
    for _, _, name in PROGRAMME:
        teil = [x for x in liste if x["name"] == name]
        if not teil:
            continue
        w = [x["wechsel"] for x in teil if "wechsel" in x]
        if not w:
            z.append(f"  {name:14s} {len(teil):3d}×  nie gestartet")
            continue
        lasten, temps, freie = _messwerte(teil, "last"), _messwerte(teil, "temp"), _messwerte(teil, "frei")
        z.append(f"  {name:14s} {len(teil):3d}×  Wechsel ⌀ {sum(w) / len(w):5.1f} s (max {max(w):5.1f})  "
                 f"Aussetzer {sum(x.get('aussetzer', 0) for x in teil):4d}  "
                 f"Last max {messwert(max(lasten) if lasten else None, '{:5.2f}', 5)}  "
                 f"wärmste {messwert(max(temps) if temps else None, '{:4.1f}')} °C  wenigster Speicher "
                 f"{messwert(min(freie) if freie else None, '{:d}', 1)} MB  Fehler {sum(1 for x in teil if x.get('fehler'))}")
    dj = [x["dj_start"] for x in liste if x.get("dj_start")]
    if dj:
        schnitt = {}
        for d in dj:
            for name, sek in d["posten"]:
                schnitt.setdefault(name, []).append(sek)
        z.append(f"  DJ-Start ⌀ {_s(sum(d['gesamt'] for d in dj) / len(dj))} s (max {_s(max(d['gesamt'] for d in dj))}, "
                 f"{len(dj)} gemessen) – ⌀ davon: " + " · ".join(f"{n} {_s(sum(v) / len(v))} s" for n, v in schnitt.items()))
    z += ["", "Verlauf:"]
    for x in liste:
        z.append(f"  {time.strftime('%H:%M:%S', time.localtime(x['beginn']))}  {x['name']:14s} Wechsel {x.get('wechsel', 0):5.1f} s  "
                 f"Aussetzer {x.get('aussetzer', 0):3d}  Last {messwert(x.get('last_mittel'))}/{messwert(x.get('last'))}  "
                 f"{messwert(x.get('temp'), '{:4.1f}')} °C  frei {messwert(x.get('frei'), '{:d}', 1)} MB  {x.get('aktion', '')}"
                 + (f" · {x['tasten']} Zufalls-Eingaben" if x.get("tasten") else "")
                 + (f" · {x['ruckler']} Ruckler (von der Bühne gemeldet)" if x.get("ruckler") else "")
                 + ((" (im Bühnen-Protokoll" + (", letzte 120 Einträge" if x.get("ruckler_arten_alt") else " in diesem Abschnitt")
                     + " je Art: ") + ", ".join(f"{k} {v}" for k, v in sorted(x["ruckler_arten"].items())) + ")"
                    if x.get("ruckler_arten") else "")
                 + (f"  ← {x['meldung']}" if x.get("meldung") else ""))
        if x.get("dj_start"):
            z.append(f"            {dj_start_text(x['dj_start'])}")
        for r in x.get("ruckler_einzeln") or []:
            z.append(f"            Ruckler {r}")
        for k in x.get("kernel") or []:
            z.append(f"            {k}")
    mit = [x for x in liste if x.get("kontext")]
    if mit:
        z += ["", "Fehler im Einzelnen (was davor geschah):"]
        for x in mit:
            for block in x["kontext"]:
                z.append("")
                z.append(f"  [{x['name']}]")
                z += block
    return "\n".join(z) + "\n"


def fehler_lesen(seit):
    """Ausnahmen, die das Mischpult beim wahllosen Drücken gemeldet hat (zynsimple/dauertest.py schreibt sie auf)."""
    try:
        if os.path.getmtime(FEHLER_LOG) < seit:
            return ""
        with open(FEHLER_LOG, encoding="utf-8", errors="replace") as f:
            return f.read()[-20000:]
    except OSError:
        return ""


BERICHT_ORDNER = os.environ.get("ZS_DT_BERICHTE", "/zynthian/zynthian-my-data")


def app_berichte(seit):
    """Fehlerberichte, die Programme mit eigenem Bericht-Ordner (Tekk-Maschine …) während des Tests angelegt haben –
    egal ob schon hochgeladen (gesendet) oder noch wartend (offen). Rückgabe: Text für den Bericht."""
    z = []
    try:
        programme = sorted(os.listdir(BERICHT_ORDNER))
    except OSError:
        return ""
    for prog in programme:
        for teil in ("offen", "gesendet"):
            o = os.path.join(BERICHT_ORDNER, prog, "berichte", teil)
            try:
                namen = sorted(os.listdir(o))
            except OSError:
                continue
            for n in namen:
                pf = os.path.join(o, n)
                try:
                    if os.path.getmtime(pf) < seit:
                        continue
                    with open(pf, encoding="utf-8", errors="replace") as f:
                        kopf = [x.strip() for x in f.read(3000).splitlines() if x.strip()][:4]
                except OSError:
                    continue
                z.append(f"  {prog}/{n} ({'hochgeladen' if teil == 'gesendet' else 'wartet aufs Hochladen'})")
                z += [f"      {x[:160]}" for x in kopf]
    return "\n".join(z)


def runde_fuer(nur=None, da=None):
    """Welche Programme kommen dran? nur = Liste von Schlüsseln (z. B. ["tekk"]) für einen gezielten Stresstest,
    sonst alle eingerichteten. Das Mischpult kommt zuletzt: so ist sein Stand schon gesichert, bevor dort gedrückt wird."""
    runde = vorhanden() if da is None else da
    if nur:
        runde = [p for p in runde if p[0] in nur]
    return runde[1:] + runde[:1] if runde and runde[0][0] == "zynthian" else runde


def lauf(stunden, minuten, nur=None):
    for pfad in (STOPP, FEHLER_LOG):
        try:
            os.remove(pfad)
        except OSError:
            pass
    runde = runde_fuer(nur)
    if not runde:
        stand_schreiben({"laeuft": False, "ergebnis": "✗ Dieses Programm ist nicht eingerichtet – nichts getestet",
                         "grund": "nicht eingerichtet"})
        return
    beginn = time.time()
    schluss = beginn + stunden * 3600
    liste, grund = [], "Zeit um"
    vorher = jetzt_vorne() or "zynthian"        # dorthin geht es nach dem Test zurück
    basis = {"laeuft": True, "beginn": beginn, "bis": schluss, "runde": [p[2] for p in runde], "nur": bool(nur)}
    stand_schreiben(dict(basis, jetzt="Stand sichern", nr=0, bisher=""))
    # 1) Mischpult ordentlich beenden (es speichert dabei), dann den Stand sichern – erst danach beginnt der Test.
    #    Der Merker „Dauertest läuft“ kommt VOR dem Beenden: sonst hielt die Wache das Sichern (bis ~30 s ohne Oberfläche)
    #    für einen Absturz und startete mitten hinein das Mischpult (6.12.: „RETTUNG: keine Oberfläche seit 28 s“).
    marke()
    import threading
    vorbereitet = threading.Event()

    def _pulsen():                                   # Merker frisch halten, solange Beenden und Sichern dauern
        while not vorbereitet.wait(15):
            marke()
    threading.Thread(target=_pulsen, daemon=True, name="dauertest-merker").start()
    try:
        _lauf(["systemctl", "stop", "zynthian"], 60)
        warten_bis_aus(["zynthian", "imres-buehne"])
        try:
            sichern()
        except Exception as x:
            print("Sichern:", x)
        test_hotkeys()
    finally:
        vorbereitet.set()
    marke()
    i = 0
    try:
        while time.time() < schluss:
            prog = runde[i % len(runde)]
            i += 1
            stand_schreiben(dict(basis, jetzt=prog[2], nr=i, bisher=kurzfassung(liste, beginn, time.time()) if liste else ""))
            if not aktiv(prog[1]) and prog[0] in ("zynthian", "imres"):
                try:                             # jede Runde beginnt mit dem Stand von vor dem Test
                    zurueckspielen(behalten=True)
                except Exception as x:
                    print("Zurückspielen:", x)
                test_hotkeys()
            try:
                vor_dem_wechsel(prog[0], liste[-1] if liste else None)
            except Exception as x:
                print("Prüfer:", x)
            e = abschnitt(prog, minuten * 60)
            if "wechsel" in e:
                liste.append(e)
            if e.get("abbruch"):
                grund = e.get("meldung") or "gestoppt (BACK gehalten)"
                break
            if len(runde) == 1 and time.time() < schluss:
                # nur ein Programm: zwischendurch ganz beenden und neu starten – prüft auch Start und Ende. Ohne dass das
                # Programm beim Ende von selbst das Mischpult startet (das wäre sofort wieder weg – nur Unruhe)
                wechsel_merken()
                gesetzt = ziele_setzen() if prog[0] != "zynthian" else []
                _lauf(["systemctl", "restart" if prog[0] == "zynthian" else "stop", prog[1]], 90)
                warten_bis_aus([prog[1]] if prog[0] != "zynthian" else [], 15)
                ziele_weg(gesetzt)
    finally:
        ende = time.time()
        # 2) alles anhalten, Stand von vorher zurückspielen, Sperre aufheben, zurück ins Mischpult.
        #    Merker „räumt auf“ (mit Ablaufzeit): ein Update wartet so lange, die Wache rettet nicht dazwischen, und die
        #    Programme starten beim Beenden NICHT von selbst das Mischpult (Ziel „aus“) – das lief früher mitten ins
        #    Zurückspielen hinein (Mischpult lief schon wieder, während seine Einstellungen überschrieben wurden).
        merker.setzen(AUFRAEUMEN, 300)
        gesetzt = ziele_setzen()
        for _, dienst, _n in PROGRAMME:
            if aktiv(dienst):
                _lauf(["systemctl", "stop", dienst], 60)
        warten_bis_aus([p[1] for p in PROGRAMME])
        try:
            zurueckspielen()
        except Exception as x:
            print("Zurückspielen:", x)
        merker.setzen(AUFRAEUMEN, 180)
        for pfad in (MARKE, STOPP):
            try:
                os.remove(pfad)
            except OSError:
                pass
        kurz = kurzfassung(liste, beginn, ende)
        ausnahmen = fehler_lesen(beginn)
        if ausnahmen:
            kurz = kurz.replace("✓ ", "⚠ ") + f" · {ausnahmen.count('=== ')} Fehler im Mischpult"
        andere = app_berichte(beginn)
        if andere:
            kurz = kurz.replace("✓ ", "⚠ ") + f" · {sum(1 for x in andere.splitlines() if x.startswith('  ') and not x.startswith('      '))} Fehlerberichte der Programme"
        datei = ""
        try:
            os.makedirs(DIAG, exist_ok=True)
            datei = os.path.join(DIAG, f"dauertest-{time.strftime('%F_%H%M', time.localtime(beginn))}.txt")
            with open(datei, "w", encoding="utf-8") as f:
                f.write(bericht(liste, beginn, ende, grund, [p[2] for p in runde] if nur else None))
                if ausnahmen:
                    f.write("\nFehler im Mischpult beim wahllosen Drücken (jede Stelle einmal):\n" + ausnahmen)
                if andere:
                    f.write("\nFehlerberichte der Programme während des Tests (die ganzen Berichte liegen im Diagnose-Repository"
                            " bzw. im Ordner berichte des Programms):\n" + andere + "\n")
        except OSError:
            datei = ""
        stand_schreiben({"laeuft": False, "beginn": beginn, "ende": ende, "ergebnis": kurz, "grund": grund,
                         "datei": os.path.basename(datei)})
        zurueck_nach_test(vorher, gesetzt)
        print(kurz)


def zurueck_nach_test(vorher, gesetzt, versuche=45):
    """Nach dem Test immer sauber in eine Oberfläche: dorthin, wo man vorher war (sonst Mischpult). Kommt sie nicht
    (nicht eingerichtet, startet nicht), direkt das Mischpult starten. Erst danach Ziel-Dateien und Merker weg."""
    ziel = vorher if vorher in {p[0] for p in PROGRAMME} else "zynthian"
    try:
        with open(merker.START_AKTION, encoding="utf-8") as f:
            if f.read().strip():
                ziel = "zynthian"                 # ein Auftrag fürs Mischpult wartet (z. B. ein Update)
    except OSError:
        pass
    dienst = {p[0]: p[1] for p in PROGRAMME}[ziel]
    ziele_weg(gesetzt)
    wechseln(ziel)
    da = False
    for _ in range(versuche):                     # ≈ 90 s
        if aktiv(dienst) or (ziel != "zynthian" and aktiv("zynthian")):
            da = True
            break
        time.sleep(2)
    if not da and ziel != "zynthian":
        wechseln("zynthian")
        for _ in range(versuche):
            if aktiv("zynthian"):
                da = True
                break
            time.sleep(2)
    if not da:
        _lauf(["systemctl", "start", "--no-block", "zynthian"], 15)
    merker.loeschen(AUFRAEUMEN)


def start(stunden, minuten, nur=None):
    if aktiv(EINHEIT):
        return "Der Dauertest läuft schon"
    if merker.installation_laeuft():
        return "Gerade läuft ein Update – den Dauertest danach starten"
    if merker.dauertest_zustand() == "raeumt_auf":
        return "Der letzte Dauertest räumt noch auf – gleich nochmal starten"
    nur = [k for k in (nur or []) if k in {p[0] for p in PROGRAMME}]
    if nur and not runde_fuer(nur):
        return "Dieses Programm ist nicht eingerichtet – erst einmal starten, dann testen"
    hier = os.path.abspath(__file__)
    r = _lauf(["systemd-run", "--unit", EINHEIT, "--collect", "--quiet", "--nice=5", sys.executable or "/usr/bin/python3",
               hier, "lauf", "--stunden", str(stunden), "--minuten", str(minuten)] + (["--nur", ",".join(nur)] if nur else []), 15)
    if r is None or r.returncode != 0:
        return "Dauertest ließ sich nicht starten" + (f": {r.stderr.strip()[:80]}" if r else "")
    if nur:
        namen = ", ".join(p[2] for p in PROGRAMME if p[0] in nur)
        return f"Stresstest läuft: {stunden:g} Stunden nur {namen} – alle {minuten:g} Minuten beendet und neu gestartet"
    return f"Dauertest läuft: {stunden:g} Stunden, alle {minuten:g} Minuten das nächste Programm"


def stopp():
    try:
        open(STOPP, "w").close()
    except OSError:
        pass
    return "Dauertest wird beendet – der Bericht kommt gleich"


SICHERUNG_MAX_ALTER_S = 2 * 86400


def _meldung(text):
    """Kurz im Mischpult zeigen, was zurückgespielt wurde (dieselbe Stelle wie die Selbstheilung)."""
    try:
        p = os.path.join(DATEN, ".selbstheilung-meldung")
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"text": text, "zeit": time.time()}, f, ensure_ascii=False)
        os.replace(p + ".tmp", p)
    except OSError:
        pass


def wiederherstellen(jetzt=None):
    """Der Test wurde hart unterbrochen (Strom weg, Wachhund): den Stand von vor dem Test zurückholen – aber NUR, wenn das
    wirklich ein unterbrochener Test ist (Stand sagt „läuft“, Sicherung jünger als 2 Tage). Eine alte, liegengebliebene
    Sicherung wird nie still über den jetzigen Stand gespielt, sondern beiseitegelegt. Was passiert, wird angezeigt."""
    jetzt = time.time() if jetzt is None else jetzt
    try:
        if jetzt - os.path.getmtime(MARKE) < 90:
            return "Dauertest läuft – nichts zu tun"
    except OSError:
        pass
    if not os.path.isdir(SICHERUNG):
        return "keine Sicherung"
    try:
        alter = jetzt - os.path.getmtime(SICHERUNG)
    except OSError:
        alter = SICHERUNG_MAX_ALTER_S + 1
    try:                                     # roh lesen: nach einem Neustart läuft der Test-Dienst ja nicht mehr
        with open(STAND, encoding="utf-8") as f:
            lief = bool(json.load(f).get("laeuft"))
    except Exception:
        lief = False
    if not lief or alter > SICHERUNG_MAX_ALTER_S:
        ziel = f"{SICHERUNG}.alt-{time.strftime('%Y-%m-%d_%H%M%S', time.localtime(jetzt))}"
        try:
            os.replace(SICHERUNG, ziel)
        except OSError:
            shutil.rmtree(SICHERUNG, ignore_errors=True)
            ziel = ""
        text = ("Alte Dauertest-Sicherung gefunden – NICHT zurückgespielt (dein jetziger Stand bleibt)"
                + (f", beiseitegelegt als {os.path.basename(ziel)}" if ziel else ""))
        _meldung(text)
        return text
    if zurueckspielen():
        stand_schreiben({"laeuft": False, "ergebnis": "⚠ unterbrochen (Gerät ging aus oder startete neu) – "
                         "Stand von vor dem Test wiederhergestellt", "grund": "unterbrochen"})
        _meldung("Dauertest war unterbrochen – Spuren und Einstellungen von vor dem Test wiederhergestellt")
        return "Dauertest war unterbrochen – Stand von vorher wiederhergestellt"
    return "nichts zurückgespielt"


def _zahl(name, vorgabe):
    try:
        return float(sys.argv[sys.argv.index(name) + 1])
    except (ValueError, IndexError):
        return vorgabe


if __name__ == "__main__":
    was = sys.argv[1] if len(sys.argv) > 1 else "stand"
    std, mi = _zahl("--stunden", 6.0), max(1.0, _zahl("--minuten", 5.0))
    nur_ = sys.argv[sys.argv.index("--nur") + 1].split(",") if "--nur" in sys.argv[:-1] else None
    if was == "lauf":
        # Wird der Test-Dienst von außen beendet (systemctl stop, Neustart der Zentrale): SIGTERM wie ein Stopp behandeln,
        # damit der finally-Teil von lauf() trotzdem alles auf den Stand von vorher zurücksetzt
        import signal

        def _beenden(*_a):
            raise SystemExit(0)
        signal.signal(signal.SIGTERM, _beenden)
        signal.signal(signal.SIGHUP, _beenden)
        lauf(std, mi, nur_)
    elif was == "start":
        print(start(std, mi, nur_))
    elif was == "stopp":
        print(stopp())
    elif was == "wiederherstellen":
        # Der Test wurde hart unterbrochen (Strom weg, Wachhund): beim nächsten Start des Mischpults den Stand
        # von vor dem Test zurückholen (ruft dj/zynthian-start-vor.sh auf, wenn kein Test läuft)
        print(wiederherstellen())
    else:
        print(json.dumps(stand_lesen(), ensure_ascii=False))
