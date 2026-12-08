# -*- coding: utf-8 -*-
"""
Zynthian-Zentrale – „🩺 Alles prüfen“: ein Gesundheits-Check des ganzen Geräts als Ampel-Liste.

Jede Prüfung ist eine eigene Funktion und liefert ein Wörterbuch
  {"stufe": "gruen" | "gelb" | "rot" | "grau", "wert": "was gemessen wurde", "tun": "ein Satz, was zu tun ist"}
(grau = unbekannt, z. B. weil ein Werkzeug wie vcgencmd fehlt – das ist kein Fehler).

Alle Prüfungen laufen gleichzeitig in eigenen Fäden; jede hat eine harte Zeitgrenze (ZEITGRENZE). Wer nicht fertig wird,
erscheint grau mit „antwortet nicht“ – die Antwort kommt trotzdem pünktlich. Hängt eine Prüfung vom letzten Mal noch,
wird sie nicht ein zweites Mal gestartet (keine Fäden-Lawine). Werkzeuge werden immer mit Zeitgrenze aufgerufen.
Nichts hier schreibt etwas: Mixxx-Bibliothek und Einstellungen werden nur gelesen.

Alle Pfade sind über Umgebungsvariablen umstellbar (tests/gesundheit_test.py).
"""
import glob
import json
import os
import re
import socket
import sqlite3
import subprocess
import threading
import time

HIER = os.path.dirname(os.path.abspath(__file__))
ZS_DIR = os.path.dirname(HIER)
MEIN = os.environ.get("ZS_MEIN", "/zynthian/zynthian-my-data")
ZS = os.path.join(MEIN, "zynsimple")
PROC = os.environ.get("ZS_GH_PROC", "/proc")
SYS = os.environ.get("ZS_GH_SYS", "/sys")
TMP = os.environ.get("ZS_GH_TMP", "/tmp")
DIAG = os.environ.get("ZS_DIAG_ORDNER", os.path.join(MEIN, "dj", "MUSIK gekauft", "_Diagnose"))
WACHE = os.environ.get("ZS_GH_WACHE", os.path.join(ZS, "wache.log"))
EINST = os.environ.get("ZS_EINST", os.path.join(ZS, "zynsimple.json"))
MIXXX_DB = os.environ.get("ZS_GH_MIXXX_DB", os.path.join(MEIN, "dj", ".mixxx", "mixxxdb.sqlite"))
MIXXX_26 = os.environ.get("ZS_M26_PREFIX", "/opt/mixxx-2.6")
MIXXX_ABSTUERZE = os.environ.get("ZS_DT_MIXXX_ABSTUERZE", "/run/zynsimple-mixxx-abstuerze")
DAUERTEST_STAND = os.path.join(os.environ.get("ZS_DT_DATEN", ZS), "dauertest.json")
SELBSTHEILUNG = os.environ.get("ZS_GH_SELBSTHEILUNG", os.path.join(ZS, "selbstheilung.json"))   # dj/selbstheilung.py
BIB_SICHERUNGEN = os.environ.get("ZS_BIB_SICHERUNGEN", os.path.join(MEIN, "dj", ".bibliothek-sicherungen"))  # zentrale_extra
REPARIEREN = ("Knopf „Bibliothek reparieren“ (DJ-Pult vorher beenden): rettet alles Lesbare ohne Zusatzwerkzeug, "
              "die kaputte Fassung bleibt als Kopie – sonst unter 🛟 Sichern eine Sicherung zurückspielen.")
NEUSTARTS = os.environ.get("ZS_GH_NEUSTARTS", os.path.join(ZS, "haenger-neustart.json"))
GITHUB = os.environ.get("ZS_GH_GITHUB", "github.com:443")
ZEITGRENZE = float(os.environ.get("ZS_GH_ZEITGRENZE", "6"))      # je Prüfung und für alle zusammen (sie laufen parallel)
WERKZEUG_GRENZE = float(os.environ.get("ZS_GH_WERKZEUG_GRENZE", "3"))
platz = os.statvfs                                                  # in Tests ersetzbar (voller Speicher)

# eigene Programme: Name, Programm-Ordner, Daten-Ordner (für Versionen und liegen gebliebene Updates)
PROGRAMME = [("tekk", "Tekk-Maschine", "tekk-maschine", "tekkmaschine"),
             ("bardhero", "Bard Hero", "bard-hero", "bardhero")]
# Dienste: (Einheit, Name, muss laufen). Die anderen zählen nur, wenn sie „fehlgeschlagen“ sind.
DIENSTE = [("zynsimple-wache", "Wache", True), ("zynsimple-zentrale", "Zentrale", True), ("zynsimple-analyse", "Analyse", True),
           ("zynsimple-leistung", "Leistung", False), ("zynsimple-stems", "Stems", False), ("zynsimple-knopf", "Knopf", False),
           ("zynsimple-usbspeicher", "USB-Speicher", False), ("jack2", "Ton-Server", False), ("zynthian", "Mischpult", False),
           ("zynsimple-dj", "DJ-Pult", False), ("imres-buehne", "Barden Beats", False), ("bard-hero", "Bard Hero", False),
           ("tekk-maschine", "Tekk-Maschine", False)]
OBERFLAECHEN = ("zynthian", "zynsimple-dj", "imres-buehne", "bard-hero", "tekk-maschine")
# Einstellungsdateien, die gültiges JSON sein müssen (nur geprüft, wenn es sie gibt)
EINSTELLUNGEN = ["tasten.json", "tasten-kombis.json", "zynsimple/zynsimple.json", "zynsimple/settings.json",
                 "zynsimple/zynsimple_state.json", "zynsimple/diagnose.json", "zynsimple/klaenge.json", "zynsimple/dauertest.json",
                 "dj/pads.json", "dj/regler.json", "dj/uebergang.json", "imres/optionen.json", "bardhero/einstellungen.json",
                 "bardhero/rekorde.json", "tekkmaschine/einstellungen.json", "tekkmaschine/setliste.json"]

STUFEN = {"rot": 3, "gelb": 2, "gruen": 1, "grau": 0}
ZEICHEN = {"rot": "✗", "gelb": "⚠", "gruen": "✓", "grau": "?"}
NAMEN = {"rot": "ROT", "gelb": "GELB", "gruen": "GRÜN", "grau": "UNBEKANNT"}


class Unbekannt(Exception):
    """Lässt sich nicht feststellen (Werkzeug fehlt, antwortet nicht …) → grau, kein Fehler."""


def _erg(stufe, wert, tun=""):
    return {"stufe": stufe, "wert": wert, "tun": tun}


def _werkzeug(befehl, zeit=None):
    """Werkzeug mit Zeitgrenze aufrufen → (Rückgabe, Ausgabe). Fehlt es oder hängt es: Unbekannt."""
    try:
        r = subprocess.run(befehl, capture_output=True, text=True, errors="replace", timeout=zeit or WERKZEUG_GRENZE,
                           stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise Unbekannt(f"„{befehl[0]}“ gibt es hier nicht")
    except subprocess.TimeoutExpired:
        raise Unbekannt(f"„{befehl[0]}“ antwortet nicht")
    except OSError as e:
        raise Unbekannt(f"„{befehl[0]}“ geht nicht: {e}")
    return r.returncode, (r.stdout or "") + (r.stderr or "" if r.returncode else "")


def _lesen(pfad, n=200_000):
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            return f.read(n)
    except OSError:
        return None


def _gb(b):
    return f"{b / 1e9:.1f} GB" if b >= 1e9 else f"{b / 1e6:.0f} MB"


def _zeit(t):
    return time.strftime("%d.%m. %H:%M", time.localtime(t))


def _wache_ereignisse(seit):
    """(zeit, zeile) aus wache.log, jünger als seit"""
    erg = []
    for z in (_lesen(WACHE, 3_000_000) or "").splitlines():
        m = re.match(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", z)
        if not m:
            continue
        try:
            t = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
        except ValueError:
            continue
        if t >= seit:
            erg.append((t, z))
    return erg


def _ver(v):
    return tuple(int(x) if x.isdigit() else 0 for x in re.split(r"[.\-]", str(v or "0")))


# =============================================================================================================
# Speicher
# =============================================================================================================
def pruef_daten_platz():
    try:
        s = platz(MEIN)
    except OSError:
        raise Unbekannt(f"{MEIN} gibt es hier nicht")
    frei, ganz = s.f_bavail * s.f_frsize, s.f_blocks * s.f_frsize
    anteil = frei / ganz if ganz else 0
    wert = f"{_gb(frei)} frei von {_gb(ganz)} ({anteil * 100:.0f} %)"
    if frei < 1e9:
        return _erg("rot", wert, "Karte fast voll – Updates, Aufnahmen und Sichern können scheitern: Zentrale → 💾 Speicher → Platz schaffen.")
    if frei < 3e9 or (anteil < 0.10 and frei < 10e9):
        return _erg("gelb", wert, "Wird knapp: unter 💾 Speicher alte Aufnahmen, Stems oder Update-Reste aufräumen.")
    return _erg("gruen", wert)


def pruef_tmp():
    try:
        s = platz(TMP)
    except OSError:
        raise Unbekannt("/tmp nicht lesbar")
    frei, ganz = s.f_bavail * s.f_frsize, s.f_blocks * s.f_frsize
    anteil = frei / ganz if ganz else 0
    wert = f"{_gb(frei)} frei von {_gb(ganz)}"
    if frei < 30e6 or (anteil < 0.03 and frei < 200e6):
        return _erg("rot", wert, "/tmp liegt im Arbeitsspeicher und ist voll – Gerät neu starten leert ihn.")
    if frei < 100e6 or (anteil < 0.15 and frei < 1e9):
        return _erg("gelb", wert, "/tmp wird knapp – Update-Reste unter ⚙ System & Updates aufräumen oder neu starten.")
    return _erg("gruen", wert)


def pruef_arbeitsspeicher():
    text = _lesen(os.path.join(PROC, "meminfo"))
    if not text:
        raise Unbekannt("/proc/meminfo nicht lesbar")
    w = {k: int(v) * 1024 for k, v in re.findall(r"^(\w+):\s+(\d+)", text, re.M)}
    if "MemTotal" not in w:
        raise Unbekannt("/proc/meminfo unverständlich")
    frei = w.get("MemAvailable", w.get("MemFree", 0))
    swap_ganz, swap_frei = w.get("SwapTotal", 0), w.get("SwapFree", 0)
    swap = swap_ganz - swap_frei
    wert = f"{_gb(frei)} frei von {_gb(w['MemTotal'])}" + (f" · Swap {_gb(swap)} von {_gb(swap_ganz)} belegt" if swap_ganz else " · kein Swap")
    if frei < 150e6:
        return _erg("rot", wert, "Arbeitsspeicher fast voll – Ton-Aussetzer drohen: Analyse/Stems pausieren oder das Programm neu starten.")
    if frei < 400e6 or (swap_ganz and swap > 0.8 * swap_ganz):
        return _erg("gelb", wert, "Arbeitsspeicher wird knapp – vor dem Auftritt einmal neu starten.")
    return _erg("gruen", wert)


# =============================================================================================================
# Strom und Wärme
# =============================================================================================================
def _gedrosselt():
    rc, aus = _werkzeug(["vcgencmd", "get_throttled"])
    m = re.search(r"throttled=(0x[0-9a-fA-F]+)", aus)
    if rc or not m:
        raise Unbekannt("vcgencmd liefert nichts")
    return int(m.group(1), 16)


STROM_BETRIEB = os.environ.get("ZS_STROM_BETRIEB", "/run/zynsimple-unterspannung-betrieb")


def _nur_beim_hochfahren():
    """Hat die Wache seit dem letzten Start Unterspannung *im Betrieb* gesehen (Bit 0 oder Bit 16 erst nach dem
    Start)? → False. Sonst True."""
    if os.path.exists(STROM_BETRIEB):
        return False
    text = _lesen(WACHE, 3_000_000) or ""
    start = text.rfind("=== Start ")
    for m in re.finditer(r"strom=(0x[0-9a-fA-F]+)", text[start if start >= 0 else 0:]):
        if int(m.group(1), 16) & 0x1:
            return False
    return True


def pruef_strom():
    wert = _gedrosselt()
    roh = f"get_throttled = {hex(wert)}"
    if wert & 0x1:
        return _erg("rot", "Unterspannung gerade jetzt · " + roh,
                    "Netzteil am Hohlstecker prüfen (Zynthian V5: 12–48 V, empfohlen 24 V / 1,5 A), Stecker und Kabel – "
                    "kein Schalter oder Verlängerung dazwischen; viele USB-Geräte über einen aktiven USB-Hub.")
    if wert & 0x10000:
        if _nur_beim_hochfahren():
            return _erg("gruen", "nur kurz beim Einschalten (beim Zynthian V5 üblich, harmlos) · " + roh)
        return _erg("gelb", "Unterspannung im Betrieb (nach dem Start) · " + roh,
                    "Netzteil am Hohlstecker, Stecker und Kabel prüfen; viele USB-Geräte über einen aktiven USB-Hub.")
    return _erg("gruen", "keine Unterspannung seit dem Start")


def _temperatur():
    try:
        rc, aus = _werkzeug(["vcgencmd", "measure_temp"])
        m = re.search(r"temp=([\d.]+)", aus)
        if not rc and m:
            return float(m.group(1))
    except Unbekannt:
        pass
    roh = _lesen(os.path.join(SYS, "class", "thermal", "thermal_zone0", "temp"), 50)
    try:
        return int(roh.strip()) / 1000
    except (AttributeError, ValueError):
        return None


def pruef_waerme():
    temp = _temperatur()
    try:
        wert = _gedrosselt()
    except Unbekannt:
        wert = None
    if temp is None and wert is None:
        raise Unbekannt("weder vcgencmd noch Temperaturfühler")
    teile = [f"{temp:.0f} °C" if temp is not None else "Temperatur ?"]
    jetzt = wert is not None and wert & 0x6
    weich = wert is not None and wert & 0x8
    frueher = wert is not None and wert & 0x60000
    if jetzt:
        teile.append("gedrosselt gerade jetzt")
    elif frueher:
        teile.append("seit dem Start schon gedrosselt")
    if (temp is not None and temp >= 80) or jetzt:
        return _erg("rot", " · ".join(teile), "Zu heiß, der Pi bremst: Lüfter prüfen, Gerät frei stellen, nicht in die Sonne/neben den Verstärker.")
    if (temp is not None and temp >= 70) or weich or frueher:
        return _erg("gelb", " · ".join(teile), "Warm: für Luft sorgen; der Lüfter sollte hörbar anspringen.")
    return _erg("gruen", " · ".join(teile))


# =============================================================================================================
# Ton
# =============================================================================================================
def _zahl(befehl):
    try:
        rc, aus = _werkzeug(befehl)
    except Unbekannt:
        return None
    m = re.search(r"(\d+)", aus)
    return int(m.group(1)) if not rc and m else None


def pruef_jack():
    rc, _ = _werkzeug(["pgrep", "-x", "jackd"])
    if rc:
        return _erg("rot", "Ton-Server (JACK) läuft nicht",
                    "Kein Ton möglich: unter ⌂ Übersicht ein Programm neu wählen oder das Gerät neu starten.")
    rate, puffer = _zahl(["jack_samplerate"]), _zahl(["jack_bufsize"])
    teile = ["läuft"]
    if rate:
        teile.append(f"{rate} Hz")
    if puffer:
        teile.append(f"Puffer {puffer}" + (f" (≈ {puffer / rate * 1000:.1f} ms)" if rate else ""))
    jetzt = time.time()
    stunde = tag = 0
    for t, z in _wache_ereignisse(jetzt - 86400):
        m = re.search(r" AUSSETZER (\d+)", z)
        if m:
            n = int(m.group(1))
            tag += n
            stunde += n if t >= jetzt - 3600 else 0
    teile.append(f"Aussetzer: {stunde} in der letzten Stunde, {tag} in 24 h")
    tipp = " Puffer auf 256 oder mehr stellen." if puffer and puffer < 256 else ""
    if stunde >= 10:
        return _erg("rot", " · ".join(teile), "Viele Knackser: Analyse/Stems pausieren, Netzteil und Wärme prüfen." + tipp)
    if stunde or tag >= 10:
        return _erg("gelb", " · ".join(teile), "Vereinzelte Knackser: unter 📈 Stabilität nachsehen, wann sie kamen." + tipp)
    return _erg("gruen", " · ".join(teile))


def pruef_dienste():
    einheiten = [d for d, _, _ in DIENSTE]
    rc, aus = _werkzeug(["systemctl", "show", "--property=Id,LoadState,ActiveState"] + [e + ".service" for e in einheiten])
    stand = {}
    for block in aus.strip().split("\n\n"):
        w = dict(z.split("=", 1) for z in block.splitlines() if "=" in z)
        if w.get("Id"):
            stand[w["Id"].replace(".service", "")] = w
    if not stand:
        raise Unbekannt("systemctl liefert nichts")
    kaputt, aus_, laeuft = [], [], []
    for einheit, name, muss in DIENSTE:
        w = stand.get(einheit, {})
        if w.get("LoadState") in (None, "not-found"):
            continue
        a = w.get("ActiveState", "")
        if a == "failed":
            kaputt.append(name)
        elif a in ("active", "activating", "reloading"):
            laeuft.append(name)
        elif muss:
            aus_.append(name)
    vorne = [n for e, n, _ in DIENSTE if e in OBERFLAECHEN and stand.get(e, {}).get("ActiveState") in ("active", "activating")]
    wert = (f"läuft: {', '.join(laeuft) or '–'}" + (f" · fehlgeschlagen: {', '.join(kaputt)}" if kaputt else "")
            + (f" · aus: {', '.join(aus_)}" if aus_ else ""))
    if kaputt:
        return _erg("rot", wert, f"{', '.join(kaputt)} ist abgestürzt: unter ⚙ System & Updates einen Fehlerbericht senden, dann neu starten.")
    if aus_:
        return _erg("gelb", wert, f"{', '.join(aus_)} läuft nicht – nach einem Neustart sollte es wieder da sein.")
    if not vorne:
        return _erg("gelb", wert, "Gerade ist kein Programm vorne: unter ⌂ Übersicht eins wählen.")
    return _erg("gruen", wert)


def pruef_midi():
    namen = []
    text = _lesen(os.path.join(PROC, "asound", "seq", "clients"))
    if text is not None:
        for nr, name, art in re.findall(r'^Client\s+(\d+)\s*:\s*"([^"]*)"\s*\[(\w+)', text, re.M):
            if art.lower() == "kernel" and int(nr) > 0 and "Midi Through" not in name:
                namen.append(name)
    else:
        rc, aus = _werkzeug(["aconnect", "-l"])
        for nr, name, art in re.findall(r"^client (\d+): '([^']*)' \[type=(\w+)", aus, re.M):
            if art == "kernel" and int(nr) > 0 and "Midi Through" not in name:
                namen.append(name)
    if not namen:
        return _erg("gelb", "keine MIDI-Geräte per USB",
                    "Nichts eingesteckt? TR-8S, Neotone, BeatStep Pro & Co. per USB anschließen (DIN-MIDI erscheint hier nicht).")
    return _erg("gruen", f"{len(namen)}: " + ", ".join(namen))


def pruef_audio():
    namen = []
    try:
        rc, aus = _werkzeug(["aplay", "-l"])
        namen = re.findall(r"^card \d+: [^\[]*\[([^\]]*)\]", aus, re.M)
    except Unbekannt:
        text = _lesen(os.path.join(PROC, "asound", "cards"))
        if text is None:
            raise
        namen = re.findall(r"^\s*\d+ \[[^\]]*\]: [^-]*- (.*)$", text, re.M)
    namen = list(dict.fromkeys(n.strip() for n in namen))
    if not namen:
        return _erg("rot", "keine Soundkarte gefunden", "Ohne Soundkarte kein Ton: Gerät aus- und wieder einschalten; bleibt es so, Fehlerbericht senden.")
    return _erg("gruen", f"{len(namen)}: " + ", ".join(namen))


# =============================================================================================================
# Netz
# =============================================================================================================
def pruef_wlan():
    text = _lesen(os.path.join(PROC, "net", "wireless"))
    if text is None:
        raise Unbekannt("kein WLAN-Baustein")
    for z in text.splitlines()[2:]:
        m = re.match(r"\s*(\w+):\s+\w+\s+([\d.]+)\s+(-?[\d.]+)", z)
        if m:
            pegel = float(m.group(3))
            wert = f"{m.group(1)}: {pegel:.0f} dBm"
            if pegel <= -80:
                return _erg("rot", wert + " (sehr schwach)", "Verbindung reißt gleich ab: näher an den Router oder Handy-Hotspot nutzen.")
            if pegel <= -70:
                return _erg("gelb", wert + " (schwach)", "Schwaches WLAN: Gerät näher an den Router stellen.")
            return _erg("gruen", wert + " (gut)")
    return _erg("grau", "nicht mit einem WLAN verbunden", "Nur nötig für Updates und Fernzugriff: unter 📶 WLAN verbinden.")


def pruef_lan():
    """LAN-Anschluss (dj/lan.py): Kabel, Adresse, Geschwindigkeit – und was die LAN-Einrichtung zuletzt fand."""
    import importlib.util
    import sys
    lan = sys.modules.get("lan")
    if lan is None:
        spec = importlib.util.spec_from_file_location("lan", os.path.join(os.path.dirname(os.path.abspath(__file__)), "lan.py"))
        lan = importlib.util.module_from_spec(spec)
        sys.modules["lan"] = lan
        spec.loader.exec_module(lan)
        lan = sys.modules.get("lan", lan)          # dj/lan.py leitet auf zyngemeinsam.netz_lan weiter
    st = lan.stand(os.path.join(SYS, "class", "net"))
    if not st["da"]:
        raise Unbekannt("kein LAN-Anschluss gefunden")
    ein = lan.letzte_einrichtung()
    if ein.get("zustand") == "anderer-dienst":
        tipp = "Den Anschluss bedient ein anderer Dienst (dhcpcd/ifupdown) – ZynSimple lässt ihn so."
    elif ein.get("zustand") in ("fehler", "kein-nm"):
        tipp = "LAN-Einrichtung: " + "; ".join(ein.get("hinweise", []))[:200]
    else:
        tipp = ""
    if not st["kabel"]:
        return _erg("grau", "kein Kabel eingesteckt", tipp or "Steckt ein Netzwerkkabel, verbindet sich der Zynthian von selbst "
                                                         "(LAN hat Vorrang, WLAN bleibt verbunden).")
    if not st["ip"]:
        return _erg("gelb", "Kabel steckt, aber noch keine Adresse",
                    tipp or "Router/Switch an? Kabel prüfen. Der Zynthian fragt immer wieder nach (DHCP).")
    return _erg("gruen", lan.text(st), tipp)


def pruef_internet():
    host, _, port = GITHUB.rpartition(":")
    t0 = time.time()
    try:
        with socket.create_connection((host, int(port)), timeout=WERKZEUG_GRENZE):
            pass
    except OSError as e:
        return _erg("gelb", f"GitHub nicht erreichbar ({type(e).__name__})",
                    "Kein Internet: Musik und Ton gehen trotzdem, nur Updates und Fehlerberichte warten – unter 📶 WLAN verbinden.")
    return _erg("gruen", f"GitHub erreichbar ({(time.time() - t0) * 1000:.0f} ms)")


def pruef_tailscale():
    rc, aus = _werkzeug(["tailscale", "status", "--json"])
    try:
        d = json.loads(aus)
    except ValueError:
        raise Unbekannt("tailscale antwortet unverständlich")
    zustand = d.get("BackendState", "?")
    if zustand == "Running":
        name = ((d.get("Self") or {}).get("DNSName") or "").rstrip(".")
        return _erg("gruen", "verbunden" + (f" als {name}" if name else ""))
    if zustand in ("NeedsLogin", "NeedsMachineAuth"):
        return _erg("gelb", "wartet auf Anmeldung", "Nur für den Fernzugriff: unter 🌐 Fernzugriff anmelden bzw. freischalten.")
    if zustand in ("Stopped", "NoState"):
        return _erg("grau", "aus", "Nur nötig, wenn du von unterwegs zugreifen willst (🌐 Fernzugriff).")
    return _erg("gelb", f"Zustand {zustand}", "Unter 🌐 Fernzugriff nachsehen.")


# =============================================================================================================
# Versionen und Updates
# =============================================================================================================
def _version(pfad):
    v = _lesen(pfad, 64)
    return v.strip() if v else None


def _mixxx_version():
    stand = _lesen(os.path.join(MIXXX_26, "stand.txt"), 2000)
    if stand is not None:
        k = re.search(r"korrektur=(\d+)", stand)
        return "2.6" + (f" (Korrektur {k.group(1)})" if k else "")
    try:
        rc, aus = _werkzeug(["dpkg-query", "-W", "-f=${Version}", "mixxx"])
        return aus.strip().split("~")[0] if not rc and aus.strip() else None
    except Unbekannt:
        return None


def _einstellungen():
    try:
        with open(EINST, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def pruef_versionen():
    s = _einstellungen()
    kanal = "Test" if s.get("update_kanal", "stabil") == "test" else "Stabil"
    teile = [f"ZynSimple {_version(os.path.join(ZS_DIR, 'VERSION')) or '?'}"]
    for _, name, ordner, _ in PROGRAMME:
        v = _version(os.path.join(MEIN, ordner, "VERSION"))
        teile.append(f"{name} {v or '–'}")
    teile.append(f"Barden Beats {_version(os.path.join(MEIN, 'imres', 'seite', 'zynthian', 'VERSION')) or '–'}")
    teile.append(f"Mixxx {_mixxx_version() or '–'}")
    teile.append(f"Update-Kanal {kanal}")
    return _erg("gruen", " · ".join(teile))


def pruef_updates(update_merker=None):
    """Liegt ein Update bereit (laut letzter Suche der Zentrale) oder eine abgebrochene Installation?"""
    halb, reste, bereit = [], [], []
    for wer, name, ordner, daten in PROGRAMME:
        jetzt = _ver(_version(os.path.join(MEIN, ordner, "VERSION")) or "0")
        for p in glob.glob(os.path.join(MEIN, daten, "updates", "*")):
            b = os.path.basename(p)
            if b.endswith(".teil"):
                reste.append(b)
            elif b.endswith(".zip"):
                m = re.search(r"-(\d+(?:\.\d+)+)\.zip$", b)
                if m and _ver(m.group(1)) > jetzt:
                    halb.append(f"{name} {m.group(1)}")
        reste += [os.path.basename(p) for p in glob.glob(os.path.join(MEIN, f".{wer}-update-*"))]
    d = {}
    try:
        d = (update_merker() if update_merker else None) or {}
    except Exception:
        d = {}
    if d:
        if (d.get("zynsimple") or {}).get("neu"):
            bereit.append(f"ZynSimple {d['zynsimple'].get('online')}")
        for wer, name, ordner, _ in PROGRAMME:
            on = ((d.get("apps") or {}).get(wer) or {}).get("online")
            ist = _version(os.path.join(MEIN, ordner, "VERSION"))
            if on and ist and _ver(on) > _ver(ist):
                bereit.append(f"{name} {on}")
    if halb:
        return _erg("gelb", "fertig geladen, nicht installiert: " + ", ".join(halb),
                    "Abgebrochene Installation: unter ⚙ System & Updates „Installation fortsetzen“ (lädt nichts neu).")
    if reste:
        return _erg("gelb", f"{len(reste)} Reste abgebrochener Updates", "Unter ⚙ System & Updates → Update-Reste aufräumen.")
    if bereit:
        return _erg("gelb", "Neues ist da: " + ", ".join(bereit),
                    "Unter ⚙ System & Updates aktualisieren – nicht direkt vor einem Auftritt.")
    if not d:
        return _erg("gruen", "nichts Halbfertiges · nach neuen Versionen wurde noch nicht gesucht",
                    "Neue Versionen zeigt ⚙ System & Updates → Jetzt prüfen.")
    return _erg("gruen", "alles aktuell, nichts Halbfertiges")


# =============================================================================================================
# Letzte Probleme
# =============================================================================================================
def _neustarts(seit):
    """Neustarts der Oberfläche durch den Wächter (haenger-neustart.json, falls es sie gibt) – Zeitpunkte"""
    roh = _lesen(NEUSTARTS)
    if roh is None:
        return None
    try:
        d = json.loads(roh)
    except ValueError:
        return None
    if isinstance(d, dict):
        d = d.get("neustarts") or d.get("liste") or d.get("zeiten") or ([d] if d.get("t") or d.get("zeit") else [])
    zeiten = []
    for e in d if isinstance(d, list) else []:
        t = e if isinstance(e, (int, float)) else (e.get("t") or e.get("zeit") if isinstance(e, dict) else None)
        if isinstance(t, (int, float)) and t >= seit:
            zeiten.append(t)
    return zeiten


def pruef_probleme():
    seit = time.time() - 86400
    haenger = 0
    for p in (os.path.join(ZS, "haenger.log"), os.path.join(MEIN, "tekkmaschine", "haenger.log")):
        for z in (_lesen(p, 2_000_000) or "").splitlines():
            m = re.match(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", z)
            if m:
                try:
                    haenger += time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")) >= seit
                except ValueError:
                    pass
    mixxx = 0
    for z in (_lesen(MIXXX_ABSTUERZE) or "").splitlines():
        try:
            mixxx += float(z.split()[0]) >= seit
        except (ValueError, IndexError):
            pass
    abstuerze = [os.path.basename(p) for p in glob.glob(os.path.join(DIAG, "*.txt"))
                 if ("absturz" in os.path.basename(p).lower() or "crash" in os.path.basename(p).lower()) and os.path.getmtime(p) >= seit]
    neu = _neustarts(seit)
    teile = [f"Hänger {haenger}", f"Mixxx-Abstürze {mixxx}", f"Absturzberichte {len(abstuerze)}"]
    if neu is not None:
        teile.append(f"Neustarts der Oberfläche {len(neu)}")
    summe = haenger + mixxx + len(abstuerze) + len(neu or [])
    wert = "letzte 24 h: " + " · ".join(teile)
    if summe >= 3:
        return _erg("rot", wert, "Gehäuft Probleme: unter 📈 Stabilität ansehen und unter ⚙ System & Updates einen Fehlerbericht senden.")
    if summe:
        return _erg("gelb", wert, "Einzelne Probleme: unter 📈 Stabilität nachsehen, was passiert ist.")
    return _erg("gruen", wert)


def pruef_dauertest():
    roh = _lesen(DAUERTEST_STAND)
    if roh is None:
        return _erg("grau", "noch nie gelaufen", "Vor einem Auftritt lohnt sich unter 📈 Stabilität die 🌙 Abendprobe.")
    try:
        d = json.loads(roh)
    except ValueError:
        return _erg("gelb", "Stand-Datei unlesbar", "Unter 📈 Stabilität einen neuen Dauertest starten.")
    if d.get("laeuft"):
        return _erg("grau", "läuft gerade", "Ergebnis kommt am Ende des Tests.")
    kurz = str(d.get("ergebnis") or "–")[:200]
    ende = d.get("ende") or d.get("beginn")
    wann = f" ({_zeit(ende)})" if isinstance(ende, (int, float)) and ende else ""
    if kurz.startswith("✗"):
        frisch = isinstance(ende, (int, float)) and time.time() - ende < 3 * 86400
        return _erg("rot" if frisch else "gelb", kurz + wann, "Unter 📈 Stabilität den Bericht ansehen; nach der Korrektur nochmal testen.")
    if kurz.startswith("⚠"):
        return _erg("gelb", kurz + wann, "Unter 📈 Stabilität den Bericht ansehen.")
    return _erg("gruen", kurz + wann)


# =============================================================================================================
# Dateien
# =============================================================================================================
def pruef_einstellungen():
    kaputt, gut = [], 0
    for rel in EINSTELLUNGEN:
        p = os.path.join(MEIN, rel)
        if not os.path.isfile(p):
            continue
        try:
            with open(p, encoding="utf-8") as f:
                json.load(f)
            gut += 1
        except (OSError, ValueError):
            kaputt.append(rel + (" (.bak liegt daneben)" if os.path.isfile(p + ".bak") else ""))
    if kaputt:
        return _erg("rot", "beschädigt: " + ", ".join(kaputt),
                    "Unter 🛟 Sichern die letzte Sicherung zurückspielen (oder die .bak-Kopie) – sonst startet das Programm mit Grundeinstellungen.")
    if not gut:
        return _erg("grau", "keine Einstellungsdateien gefunden")
    return _erg("gruen", f"{gut} Dateien gültig")


def _mixxx_laeuft():
    rc, _ = _werkzeug(["pgrep", "-x", "mixxx"])
    return rc == 0


def _rep(e, knopf="bibliothek"):
    """Ergebnis mit Knopf: „bibliothek“ = Bibliothek reparieren, „uebernehmen“ = alte Bibliothek retten und übernehmen
    (die Seite startet damit den gleichnamigen Notfall-Ablauf)."""
    e["knopf"] = knopf
    return e


def _alte_fassungen():
    """Weggelegte kaputte Bibliotheken (selbstheilung.py), die noch nicht übernommen sind – neueste zuerst."""
    return [p for p in sorted(glob.glob(glob.escape(MIXXX_DB) + ".kaputt-*[0-9]"), reverse=True)
            if not os.path.exists(p + ".uebernommen")]


UEBERNEHMEN = ("Knopf „Alte Bibliothek retten und übernehmen“ (DJ-Pult vorher beenden): holt Titel, Sterne, BPM, Tonart, "
               "Hotcues, Kisten und Playlists aus der weggelegten Fassung dazu – nichts Vorhandenes wird überschrieben.")


def pruef_mixxx_db():
    if not os.path.isfile(MIXXX_DB):
        return _erg("grau", "keine Mixxx-Bibliothek", "Entsteht beim ersten Start des DJ-Pults.")
    if _mixxx_laeuft():
        return _erg("grau", "übersprungen – Mixxx läuft gerade", "Wird geprüft, wenn das DJ-Pult nicht vorne ist.")
    ende = time.time() + max(0.5, ZEITGRENZE - 1)
    try:
        con = sqlite3.connect(f"file:{MIXXX_DB}?mode=ro", uri=True, timeout=1)
    except sqlite3.Error as e:
        return _rep(_erg("rot", f"lässt sich nicht öffnen: {e}", REPARIEREN))
    try:
        con.set_progress_handler(lambda: 1 if time.time() > ende else 0, 2000)    # bricht ab, statt zu hängen
        zeilen = [r[0] for r in con.execute("PRAGMA quick_check").fetchmany(5)]
    except sqlite3.OperationalError as e:
        if "interrupt" in str(e).lower():
            raise Unbekannt("Prüfung dauerte zu lange")
        if "locked" in str(e).lower() or "busy" in str(e).lower():
            return _erg("grau", "übersprungen – gerade gesperrt", "Später nochmal prüfen.")
        return _rep(_erg("rot", f"Fehler beim Lesen: {e}", REPARIEREN))
    except sqlite3.DatabaseError as e:
        return _rep(_erg("rot", f"beschädigt: {e}", REPARIEREN))
    finally:
        con.close()
    if zeilen == ["ok"]:
        alte = _alte_fassungen()
        if alte:
            return _rep(_erg("gelb", f"unversehrt ({_gb(os.path.getsize(MIXXX_DB))}) · weggelegte alte Fassung "
                                     f"{os.path.basename(alte[0])} ({_gb(os.path.getsize(alte[0]))}) noch nicht übernommen",
                             UEBERNEHMEN), "uebernehmen")
        return _erg("gruen", f"unversehrt ({_gb(os.path.getsize(MIXXX_DB))})")
    return _rep(_erg("rot", "beschädigt: " + " ".join("; ".join(zeilen).replace("*** in database main ***", "").split())[:200],
                     REPARIEREN))


def pruef_bib_sicherung():
    """Tägliche Sicherung der Mixxx-Bibliothek (zentrale_extra.bibliothek_sichern, nur heile, die letzten 3)."""
    if not os.path.isfile(MIXXX_DB):
        return _erg("grau", "keine Mixxx-Bibliothek")
    try:
        liste = sorted(glob.glob(os.path.join(BIB_SICHERUNGEN, "mixxxdb-*.sqlite")), key=os.path.getmtime, reverse=True)
    except OSError:
        liste = []
    if not liste:
        return _erg("grau", "noch keine Sicherung der Bibliothek",
                    "Die Zentrale sichert sie täglich, sobald sie heil ist und nichts spielt – bleibt das so, die Zeile "
                    "„Mixxx-Bibliothek“ ansehen.")
    alter = time.time() - os.path.getmtime(liste[0])
    wert = f"{len(liste)} Sicherung{'en' if len(liste) != 1 else ''}, neueste {_zeit(os.path.getmtime(liste[0]))}"
    if alter > 3 * 86400:
        return _erg("gelb", wert + " – älter als 3 Tage",
                    "Gesichert wird nur eine heile Bibliothek: unter „Mixxx-Bibliothek“ nachsehen, ggf. reparieren.")
    return _erg("gruen", wert)


# =============================================================================================================
# Alles zusammen
# =============================================================================================================
# (Kennung, Gruppe, Name, Funktion) – in dieser Reihenfolge erscheinen sie
def pruef_selbstheilung():
    """Was die Selbstheilung beim letzten Start gefunden und repariert hat (dj/selbstheilung.py → selbstheilung.json)."""
    try:
        with open(SELBSTHEILUNG, encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        return _erg("grau", "noch nie gelaufen – läuft ab dem nächsten Einschalten bei jedem Start")
    except (OSError, ValueError):
        return _erg("grau", "Ergebnis nicht lesbar")
    wann = _zeit(d.get("zeit", 0))
    wo = {"bibliothek": "beim Reparieren", "vor-mixxx": "vor dem Mixxx-Start"}.get(d.get("art"), "beim Start")
    if d.get("probleme"):
        e = _erg("rot", f"{wo} ({wann}): " + "; ".join(d["probleme"][:2])[:300],
                 "Nicht von selbst zu reparieren – Protokoll selbstheilung.log ansehen; unter 🛟 Sichern eine Sicherung zurückspielen.")
        if any("kleiner" in str(t) or "fehlt" in str(t) for t in d["probleme"]) and _alte_fassungen():
            e["tun"] = UEBERNEHMEN
            _rep(e, "uebernehmen")
        elif any("Bibliothek" in str(t) for t in d["probleme"]):
            e["tun"] = REPARIEREN
            _rep(e)
        return e
    if d.get("zeitgrenze"):
        return _erg("gelb", f"beim Start ({wann}) nicht fertig geworden (Zeitgrenze)",
                    "Läuft beim nächsten Start wieder – bleibt das so, ist die Karte langsam oder sehr voll.")
    if d.get("repariert") and time.time() - d.get("zeit", 0) < 7 * 86400:
        return _erg("gelb", f"{wo} ({wann}) repariert: " + "; ".join(d["repariert"][:2])[:300],
                    "Nichts zu tun – wiederholt sich das, Strom beim Ausschalten prüfen (erst herunterfahren, dann Stecker).")
    return _erg("gruen", f"beim letzten Start ({wann}) alles heil")


PRUEFUNGEN = [
    ("daten", "Speicher", "Speicherplatz (Daten)", pruef_daten_platz),
    ("tmp", "Speicher", "Speicherplatz /tmp", pruef_tmp),
    ("ram", "Speicher", "Arbeitsspeicher", pruef_arbeitsspeicher),
    ("strom", "Strom und Wärme", "Stromversorgung", pruef_strom),
    ("waerme", "Strom und Wärme", "Wärme und Drosselung", pruef_waerme),
    ("jack", "Ton", "Ton-Server (JACK)", pruef_jack),
    ("dienste", "Ton", "Dienste", pruef_dienste),
    ("midi", "Ton", "MIDI-Geräte", pruef_midi),
    ("audio", "Ton", "Audio-Geräte", pruef_audio),
    ("wlan", "Netz", "WLAN-Signal", pruef_wlan),
    ("lan", "Netz", "LAN (Kabel)", pruef_lan),
    ("internet", "Netz", "Internet / GitHub", pruef_internet),
    ("tailscale", "Netz", "Fernzugriff (Tailscale)", pruef_tailscale),
    ("versionen", "Versionen", "Versionen", pruef_versionen),
    ("updates", "Versionen", "Updates", pruef_updates),
    ("probleme", "Letzte Probleme", "Hänger und Abstürze", pruef_probleme),
    ("dauertest", "Letzte Probleme", "Letzter Dauertest", pruef_dauertest),
    ("einstellungen", "Dateien", "Einstellungsdateien", pruef_einstellungen),
    ("mixxxdb", "Dateien", "Mixxx-Bibliothek", pruef_mixxx_db),
    ("selbstheilung", "Dateien", "Selbstheilung beim Start", pruef_selbstheilung),
    ("bibsicherung", "Dateien", "Sicherung der Bibliothek", pruef_bib_sicherung),
]

_haengt = {}                    # Kennung → Faden, der beim letzten Mal nicht fertig wurde
_sperre = threading.Lock()
_letztes = {}


def _einzeln(fn, ablage, update_merker):
    t0 = time.time()
    try:
        e = fn(update_merker) if fn is pruef_updates else fn()
    except Unbekannt as x:
        e = _erg("grau", f"unbekannt – {x}")
    except Exception as x:                                            # eine kaputte Prüfung stört die anderen nie
        e = _erg("grau", f"unbekannt – {type(x).__name__}: {x}"[:200])
    e["dauer"] = round(time.time() - t0, 2)
    ablage.update(e)


def gesamt_stufe(liste):
    stufen = [e["stufe"] for e in liste if e["stufe"] != "grau"]
    return max(stufen, key=STUFEN.get) if stufen else "grau"


def zusammenfassung(d):
    """Text zum Kopieren (für Fehlerberichte)"""
    zeilen = [f"Zynthian – Alles prüfen · {time.strftime('%Y-%m-%d %H:%M', time.localtime(d['zeit']))} · {d.get('version', '')}".rstrip(" ·"),
              f"Gesamt: {NAMEN[d['gesamt']]} – {d['gesamt_text']}", ""]
    gruppe = None
    for e in d["pruefungen"]:
        if e["gruppe"] != gruppe:
            gruppe = e["gruppe"]
            zeilen.append(f"[{gruppe}]")
        zeilen.append(f"{ZEICHEN[e['stufe']]} {e['name']}: {e['wert']}" + (f" → {e['tun']}" if e["tun"] and e["stufe"] != "gruen" else ""))
    return "\n".join(zeilen)


def pruefe_alles(update_merker=None):
    """Alle Prüfungen gleichzeitig, jede höchstens ZEITGRENZE Sekunden. Läuft schon eine (zweiter Tipp, zweites Fenster),
    wird auf deren Ergebnis gewartet statt alles doppelt zu starten."""
    if not _sperre.acquire(timeout=ZEITGRENZE + 1):
        if _letztes:
            return _letztes
        raise RuntimeError("Prüfung läuft schon – gleich nochmal tippen")
    try:
        t0 = time.time()
        if _letztes and t0 - _letztes.get("zeit", 0) < 2:             # Doppeltipp: dasselbe Ergebnis
            return _letztes
        ablagen, faeden = {}, {}
        for kennung, _, _, fn in PRUEFUNGEN:
            ablagen[kennung] = {}
            alt = _haengt.get(kennung)
            if alt is not None and alt.is_alive():
                ablagen[kennung] = _erg("grau", "unbekannt – hängt noch vom letzten Mal", "Gerät neu starten, wenn das so bleibt.")
                continue
            f = threading.Thread(target=_einzeln, args=(fn, ablagen[kennung], update_merker), daemon=True, name=f"gesundheit-{kennung}")
            f.start()
            faeden[kennung] = f
        for kennung, f in faeden.items():
            f.join(max(0.0, t0 + ZEITGRENZE - time.time()))
            if f.is_alive():
                _haengt[kennung] = f
                ablagen[kennung] = _erg("grau", f"unbekannt – keine Antwort in {ZEITGRENZE:.0f} s", "Später nochmal prüfen.")
                ablagen[kennung]["dauer"] = ZEITGRENZE
            else:
                _haengt.pop(kennung, None)
        liste = []
        for kennung, gruppe, name, _ in PRUEFUNGEN:
            e = dict(ablagen[kennung]) or _erg("grau", "unbekannt")
            e.update(id=kennung, gruppe=gruppe, name=name)
            e.setdefault("tun", "")
            liste.append(e)
        g = gesamt_stufe(liste)
        n = {s: sum(1 for e in liste if e["stufe"] == s) for s in STUFEN}
        text = {"rot": f"{n['rot']} Problem{'e' if n['rot'] != 1 else ''}" + (f", {n['gelb']} Hinweis{'e' if n['gelb'] != 1 else ''}" if n["gelb"] else ""),
                "gelb": f"{n['gelb']} Hinweis{'e' if n['gelb'] != 1 else ''}, nichts Schlimmes",
                "gruen": "alles in Ordnung",
                "grau": "nichts ließ sich prüfen"}[g]
        d = {"zeit": int(t0), "dauer": round(time.time() - t0, 2), "gesamt": g, "gesamt_text": text, "anzahl": n,
             "version": "ZynSimple " + (_version(os.path.join(ZS_DIR, "VERSION")) or "?"), "pruefungen": liste}
        d["text"] = zusammenfassung(d)
        _letztes.clear()
        _letztes.update(d)
        return d
    finally:
        _sperre.release()
