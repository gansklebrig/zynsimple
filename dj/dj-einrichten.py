#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZynSimple DJ-Pult: richtet Mixxx vor jedem Start passend ein, damit niemand in die Menüs muss.

  - Ton: Zynthian-Ausgang = Master, USB-Soundkarte (falls gesteckt) = Kopfhörer, Eingänge 1+2 = Handpan/Mikro (Aux)
  - Controller: Pioneer DDJ (200, 400, FLX4 …) und die Zynthian-Tasten/-Regler werden aktiviert
  - Bibliothek: Ordner „MUSIK gekauft“ (WLAN-Freigabe und auf USB-Sticks), Neu-Einlesen beim Start
  - Kiste „Passt zur Handpan“: Tracks in harmonisch passenden Tonarten
  - Kiste „★ Favoriten“: alle Tracks ab vier Sternen (Sterne: ALT + ▲ ▼ am Zynthian)
  - Aufnahmen: auf den USB-Stick (Ordner DJ-Sets), sonst in den DJ-Ordner
  - Ansicht: eigene kompakte Ansicht „ZynSimple Glut“ (ohne Blau), Rückfall auf LateNight

Alles, was der Nutzer in Mixxx selbst ändert, bleibt – außer den hier verwalteten Schlüsseln.
"""
import filecmp
import io
import glob
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dj_einstellungen  # noqa: E402
import sicher_schreiben as sicher  # noqa: E402   gemeinsame Dateien atomar, mit .bak und Sperre

HIER = os.path.dirname(os.path.abspath(__file__))
DATEN = os.environ.get("HOME", "/zynthian/zynthian-my-data/dj")
MIXXX = os.path.join(DATEN, ".mixxx")
ZS_JSON = "/zynthian/zynthian-my-data/zynsimple/zynsimple.json"
MUSIK = os.path.join(DATEN, "MUSIK gekauft")
SKIN = "ZynSimple-Glut"
SKIN_ERSATZ = "LateNight"
OHNE_KH = re.compile(r"TR-?8|TR-?6|DDJ|VirMIDI|Virtual|MIDI", re.I)


def log(*a):
    print("DJ-Einrichtung:", *a, flush=True)


# Wie lange jeder Schritt braucht – steht als eine Zeile „TEILE einrichten …“ im Start-Protokoll des DJ-Pults und so im
# Dauertest-Bericht („DJ-Start: x s (davon … Einrichten 2,1 s [Bibliothek prüfen 0,9 · Ton 0,2 …])“).
START_LOG = os.environ.get("ZS_DJ_START_LOG", "/tmp/zynsimple-dj-start.log")
_TEILE = []


# Schreiben kostet Zeit: Die Karte braucht in schlechten Phasen je dauerhaftem Schreibvorgang rund 1 s (Dauertest 25.12.2026:
# „Einrichten“ meist 0,8 s, zeitweise bis 21,8 s – immer in Sekunden-Schritten). Bei fast jedem Start ist aber alles schon so,
# wie es sein soll. Darum: erst vergleichen, nur Geändertes schreiben.
class nur_neu:
    """with nur_neu(pfad) as f: f.write(…) – schreibt die Datei nur, wenn sich ihr Inhalt ändert."""

    def __init__(self, pfad):
        self.pfad = pfad

    def __enter__(self):
        self.puffer = io.StringIO()
        return self.puffer

    def __exit__(self, art, *_):
        if art is None:
            inhalt = self.puffer.getvalue().encode("utf-8")
            try:
                with open(self.pfad, "rb") as f:
                    if f.read() == inhalt:
                        return False
            except OSError:
                pass
            with open(self.pfad, "wb") as f:
                f.write(inhalt)
        return False


def ersetzen(neu, pfad):
    """os.replace, aber eine gleiche Datei bleibt liegen (die Zwischendatei erreicht dann die Karte nie)."""
    try:
        if filecmp.cmp(neu, pfad, shallow=False):
            os.remove(neu)
            return
    except OSError:
        pass
    os.replace(neu, pfad)


def kopieren(quelle, ordner):
    """shutil.copy, aber nur, wenn dort noch nicht dasselbe liegt."""
    ziel = os.path.join(ordner, os.path.basename(quelle))
    try:
        if filecmp.cmp(quelle, ziel, shallow=False):
            return
    except OSError:
        pass
    shutil.copy(quelle, ordner)


def gleicher_baum(a, b):
    """Sind zwei Ordner samt Unterordnern Datei für Datei gleich?"""
    def dateien(w):
        return {os.path.relpath(os.path.join(o, n), w) for o, _, ns in os.walk(w) for n in ns}
    try:
        na = dateien(a)
        return bool(na) and na == dateien(b) and all(filecmp.cmp(os.path.join(a, n), os.path.join(b, n), shallow=False) for n in na)
    except OSError:
        return False


def kiste_stimmt(con, kid, ids):
    """Enthält die Kiste schon genau diese Titel (und stimmt ihre Anzahl)?"""
    ids = set(ids)
    da = {r[0] for r in con.execute("SELECT track_id FROM crate_tracks WHERE crate_id = ?", (kid,))}
    n = con.execute("SELECT count FROM crates WHERE id = ?", (kid,)).fetchone()
    return da == ids and n is not None and n[0] == len(ids)


class schritt_zeit:
    def __init__(self, name):
        self.name = name

    def __enter__(self):
        self.t0 = time.monotonic()
        return self

    def __exit__(self, *_):
        _TEILE.append((self.name, time.monotonic() - self.t0))
        return False                       # Fehler gehen wie bisher weiter nach oben


def teile_schreiben(pfad=None):
    """Eine Zeile ins Start-Protokoll: alle Schritte ab 0,05 s, die längsten zuerst."""
    lang = sorted((t for t in _TEILE if t[1] >= 0.05), key=lambda t: -t[1])
    try:
        with open(pfad or START_LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + " TEILE einrichten "
                    + " ".join(f"{n}={d:.2f}" for n, d in lang) + "\n")
    except OSError:
        pass


def einstellungen():
    s = {"tonart": "", "dj_auto_rec": False, "dj_clock": True, "dj_handpan_fx": False}
    try:
        s.update(sicher.json_lesen(ZS_JSON, {}))     # halb geschriebene Datei → letzte gute Fassung
    except Exception:
        pass
    # einstellungen.sh im DJ-Ordner überschreibt (z. B. DJ_SKIN=LateNight)
    try:
        with open(os.path.join(DATEN, "einstellungen.sh"), encoding="utf-8") as f:
            for z in f:
                m = re.match(r"\s*(?:export\s+)?(DJ_[A-Z_]+)=[\"']?([^\"'#\n]*)", z)
                if m:
                    s[m.group(1)] = m.group(2).strip()
    except OSError:
        pass
    # Takt: „senden“ (Mixxx/Zynthian geben den Takt an die TR-8S), „folgen“ (TR-8S gibt den Takt vor), „aus“
    if s.get("takt") not in ("senden", "folgen", "aus"):
        s["takt"] = "senden" if s.get("dj_clock", True) else "aus"
    return s


MIXXX_BIN = os.environ.get("ZS_MIXXX", "mixxx")
MIXXX_SHARE = ["/opt/mixxx-2.6/share/mixxx"] if MIXXX_BIN.startswith("/opt/mixxx-2.6") else []


def mixxx_version():
    """Mixxx-Version – „mixxx --version“ dauert auf dem Pi Sekunden, darum gemerkt, solange Mixxx gleich bleibt."""
    merk = os.path.join(DATEN, ".mixxx-version")
    try:
        import shutil
        pfad = MIXXX_BIN if os.path.isabs(MIXXX_BIN) else (shutil.which(MIXXX_BIN) or MIXXX_BIN)
        schluessel = f"{pfad}|{os.stat(pfad).st_mtime:.0f}"
    except Exception:
        schluessel = None
    try:
        with open(merk) as f:
            k, v = f.read().strip().rsplit("=", 1)
        if schluessel and k == schluessel:
            a, b = v.split(".")
            return int(a), int(b)
    except Exception:
        pass
    try:
        out = subprocess.run([MIXXX_BIN, "--version"], capture_output=True, text=True, timeout=20).stdout
        m = re.search(r"(\d+)\.(\d+)", out)
        if m:
            ver = int(m.group(1)), int(m.group(2))
            if schluessel:
                try:
                    with open(merk, "w") as f:
                        f.write(f"{schluessel}={ver[0]}.{ver[1]}")
                except Exception:
                    pass
            return ver
    except Exception:
        pass
    return 2, 4


def musik_stand(ordner):
    """Fingerabdruck der Musikordner (neueste Änderung eines Unterordners + Anzahl) – ändert sich,
    sobald Musik dazukommt oder verschwindet (Stick-Import, WLAN-Ordner, Stick eingesteckt)."""
    teile = []
    for o in ordner:
        neu, n = 0.0, 0
        try:
            for wurzel, dirs, dateien in os.walk(o):
                try:
                    neu = max(neu, os.stat(wurzel).st_mtime)
                except OSError:
                    pass
                n += len(dateien)
        except Exception:
            pass
        teile.append(f"{o}:{neu:.0f}:{n}")
    return "|".join(teile)


def neu_einlesen_noetig(ordner):
    """Bibliothek nur neu einlesen, wenn sich an der Musik etwas geändert hat – spart beim Start Zeit."""
    merk = os.path.join(DATEN, ".musik-stand")
    jetzt = musik_stand(ordner)
    try:
        with open(merk) as f:
            alt = f.read()
    except Exception:
        alt = None
    try:
        with open(merk, "w") as f:
            f.write(jetzt)
    except Exception:
        return True
    return alt != jetzt or not os.path.exists(os.path.join(MIXXX, "mixxxdb.sqlite"))


# ---------------------------------------------------------------------------------------------
# Soundkarten
# ---------------------------------------------------------------------------------------------
def karten():
    """[(nr, id, name, treiber, kann_abspielen, kann_aufnehmen)]"""
    out = []
    try:
        with open("/proc/asound/cards", encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return out
    for m in re.finditer(r"^\s*(\d+)\s+\[(\S+)\s*\]:\s*(\S+)\s+-\s+(.*)$", text, re.M):
        nr, kid, treiber, name = int(m.group(1)), m.group(2), m.group(3), m.group(4).strip()
        play = bool(glob.glob(f"/proc/asound/card{nr}/pcm*p"))
        cap = bool(glob.glob(f"/proc/asound/card{nr}/pcm*c"))
        out.append((nr, kid, name, treiber, play, cap))
    return out


def wiedergabe_kanaele(nr):
    """Wie viele Ausgangskanäle die USB-Soundkarte hat (DDJ-400/FLX4: 4 = Master 1/2 + Kopfhörer 3/4)."""
    try:
        with open(f"/proc/asound/card{nr}/stream0", encoding="utf-8", errors="replace") as f:
            text = f.read()
        teil = text.split("Capture:")[0]
        werte = [int(x) for x in re.findall(r"Channels:\s*(\d+)", teil)]
        if werte:
            return max(werte)
    except OSError:
        pass
    return 2


BT_KONF = os.environ.get("ZS_BT_KONF", "/zynthian/zynthian-my-data/zynsimple/bluetooth.json")
AUFTRITT = os.environ.get("ZS_AUFTRITT", "/zynthian/zynthian-my-data/auftritt-modus")


def spiegel_gewuenscht():
    """Soll die Musik zusätzlich an Bluetooth / Netz-Lautsprecher (WiiM) gehen? Nie im Auftritts-Modus."""
    if os.path.exists(AUFTRITT):
        return False
    try:
        with open(BT_KONF, encoding="utf-8") as f:
            k = json.load(f)
        return bool(k.get("an") and k.get("ziel"))
    except (OSError, ValueError, AttributeError):
        return False


def spiegel_laden(karte_id):
    """Ton-Schleife „ZynStrom“ laden, im Takt der Haupt-Soundkarte. → True, wenn sie da ist."""
    try:
        from zyngemeinsam import netzton
    except Exception as e:
        log("Bluetooth/WLAN im DJ-Pult: Bibliothek fehlt –", e)
        return False
    return netzton.loopback_laden(f"hw:{karte_id},0")


def spiegel_zeilen(alt, mixxx_kanaele=2):
    """Siehe zyngemeinsam.netzton.asoundrc_mit_spiegel (gemeinsam für alle Programme ohne JACK)."""
    from zyngemeinsam import netzton
    return netzton.asoundrc_mit_spiegel(alt)


def ton_einrichten(s):
    k = karten()
    haupt = next((c for c in k if c[4] and c[3] != "USB-Audio" and not re.search(r"hdmi|vc4|headphones|loopback", c[1] + c[2], re.I)), None)
    if haupt is None:
        haupt = next((c for c in k if c[4]), None)
    # Kopfhörer: am liebsten die Buchse am DJ-Controller (DDJ-400/FLX4 haben eine Soundkarte eingebaut),
    # sonst eine andere USB-Soundkarte
    ddj = next((c for c in k if c[4] and c is not haupt and re.search(r"DDJ", c[1] + " " + c[2], re.I)
                and wiedergabe_kanaele(c[0]) >= 4), None)
    kh = ddj or next((c for c in k if c[4] and c[3] == "USB-Audio" and c is not haupt
                      and not OHNE_KH.search(c[1] + " " + c[2])), None)
    if haupt is None:
        log("keine Soundkarte gefunden")
        return False, None
    s["_eingang"] = haupt[5]                 # hat die Karte Eingänge? (Handpan)
    log(f"Master: {haupt[2]} ({haupt[1]})" + (f" · Kopfhörer: {kh[2]} ({kh[1]})" if kh else " · keine Kopfhörer-Soundkarte"))
    zeilen = [
        "# Von ZynSimple erzeugt (DJ-Pult) – wird bei jedem Start neu geschrieben",
        f'pcm.zs_haupt {{ type hw; card "{haupt[1]}"; device 0 }}',
        f'ctl.!default {{ type hw; card "{haupt[1]}" }}',
    ]
    if kh and kh is ddj:
        # DJ-Controller: Kanal 1/2 = seine MASTER-Buchsen (bekommen den Mix auch), 3/4 = PHONES vorne
        zeilen += [
            f'pcm.zs_kh {{ type hw; card "{kh[1]}"; device 0; channels 4 }}',
            # über plug: der DDJ kann andere Formate/Raten als die Zynthian-Soundkarte
            'pcm.zs_haupt_p { type plug; slave.pcm "zs_haupt" }',
            'pcm.zs_kh_p { type plug; slave { pcm "zs_kh"; channels 4 } }',
            "pcm.zs_multi {",
            "  type multi",
            '  slaves.a.pcm "zs_haupt_p"', "  slaves.a.channels 2",
            '  slaves.b.pcm "zs_kh_p"', "  slaves.b.channels 4",
            "  bindings.0 { slave a; channel 0 }", "  bindings.1 { slave a; channel 1 }",
            "  bindings.2 { slave b; channel 2 }", "  bindings.3 { slave b; channel 3 }",
            "  bindings.4 { slave b; channel 0 }", "  bindings.5 { slave b; channel 1 }",
            "}",
            'pcm.zs_aus { type plug; slave.pcm "zs_multi"; slave.channels 6; '
            "ttable.0.0 1; ttable.1.1 1; ttable.2.2 1; ttable.3.3 1; ttable.0.4 1; ttable.1.5 1 }",
        ]
    elif kh:
        zeilen += [
            f'pcm.zs_kh {{ type hw; card "{kh[1]}"; device 0 }}',
            "pcm.zs_multi {",
            "  type multi",
            '  slaves.a.pcm "zs_haupt"', "  slaves.a.channels 2",
            '  slaves.b.pcm "zs_kh"', "  slaves.b.channels 2",
            "  bindings.0 { slave a; channel 0 }", "  bindings.1 { slave a; channel 1 }",
            "  bindings.2 { slave b; channel 0 }", "  bindings.3 { slave b; channel 1 }",
            "}",
            'pcm.zs_aus { type plug; slave.pcm "zs_multi"; ttable.0.0 1; ttable.1.1 1; ttable.2.2 1; ttable.3.3 1 }',
        ]
    else:
        zeilen += ['pcm.zs_aus { type plug; slave.pcm "zs_haupt" }']
    zeilen += ['pcm.!default { type asym; playback.pcm "zs_aus"; capture.pcm "plug:zs_haupt" }']
    with nur_neu(os.path.join(DATEN, ".asoundrc")) as f:
        f.write("\n".join(zeilen) + "\n")
    if kh and not ton_probe(4):
        # Zusammenschalten klappt mit dieser Karte nicht → lieber ohne Kopfhörer als ganz ohne Ton
        log(f"Kopfhörer über {kh[2]} lässt sich nicht öffnen – DJ-Pult spielt nur über den Zynthian-Ausgang")
        zeilen = zeilen[:3] + ['pcm.zs_aus { type plug; slave.pcm "zs_haupt" }',
                               'pcm.!default { type asym; playback.pcm "zs_aus"; capture.pcm "plug:zs_haupt" }']
        with nur_neu(os.path.join(DATEN, ".asoundrc")) as f:
            f.write("\n".join(zeilen) + "\n")
        kh = None
    # Bluetooth / Netz-Lautsprecher an: Mixxx schreibt zusätzlich in die Ton-Schleife (seit 11.42). Klappt das
    # Öffnen nicht, bleibt alles wie ohne – der Kabelausgang geht immer vor.
    if spiegel_gewuenscht() and spiegel_laden(haupt[1]):
        mit = spiegel_zeilen(zeilen, 4 if kh else 2)
        with nur_neu(os.path.join(DATEN, ".asoundrc")) as f:
            f.write("\n".join(mit) + "\n")
        if ton_probe(4 if kh else 2):
            log("Bluetooth/WLAN: Mixxx spielt zusätzlich in die Ton-Schleife (für Bluetooth bzw. den Netz-Lautsprecher)")
            s["_spiegel"] = True
        else:
            log("Bluetooth/WLAN: Ton-Schleife ließ sich nicht mit öffnen – DJ-Pult spielt ohne")
            with nur_neu(os.path.join(DATEN, ".asoundrc")) as f:
                f.write("\n".join(zeilen) + "\n")
    return True, kh


def ton_probe(kanaele):
    """Kurz Stille über „default“ abspielen – geht das Gerät überhaupt auf? Eine Zehntelsekunde reicht dafür (bis 11.35:
    „-d 1“ = eine volle Sekunde bei jedem Start mit DDJ, die Mixxx warten musste)."""
    stille = bytes(48000 // 10 * kanaele * 2)          # 0,1 s, 16 bit
    try:
        r = subprocess.run(["aplay", "-q", "-t", "raw", "-D", "default", "-c", str(kanaele), "-r", "48000", "-f", "S16_LE",
                            "-"], input=stille, env=dict(os.environ, HOME=DATEN), capture_output=True, timeout=8)
        return r.returncode == 0
    except FileNotFoundError:
        return True                 # kein aplay → nicht prüfbar, einfach versuchen
    except Exception:
        return False


def soundconfig_zurueck():
    """Rest früherer Versionen („DJ + Instrumente“): die DJ-Ton-Einstellung wiederherstellen."""
    pfad = os.path.join(MIXXX, "soundconfig.xml")
    merker = os.path.join(MIXXX, ".soundconfig.zynsimple")
    if os.path.exists(pfad + ".dj"):
        os.replace(pfad + ".dj", pfad)
        if os.path.exists(merker + ".dj"):
            os.replace(merker + ".dj", merker)
        log("Ton-Einstellung vom DJ-Pult wiederhergestellt")


STANDARD_RATEN = (44100, 48000, 88200, 96000)
SICHERE_RATE = 48000


def _letzte_raten(log_pfad):
    """Aus dem Protokoll des letzten Mixxx-Laufs: (verlangte, tatsächliche) Abtastrate der Soundkarte oder None."""
    try:
        with open(log_pfad, encoding="utf-8", errors="replace") as f:
            text = f.read()[-400000:]
    except OSError:
        return None
    verlangt = re.findall(r"Requested sample rate:\s*(\d+)", text)
    ist = re.findall(r"Actual sample rate:\s*(\d+)", text)
    if not verlangt or not ist:
        return None
    return int(verlangt[-1]), int(ist[-1])


def soundconfig_rate_pruefen(pfad, log_pfad=None):
    """Nur die Abtastrate in soundconfig.xml richten – auch in eigenen Ton-Einstellungen, sonst nichts.
    Hintergrund (Absturz 04.12.2026): Mixxx öffnete die HiFiBerry direkt (hw:2,0) mit 44100 Hz, bekam aber 42666 Hz
    (die Karte taktet dabei aus dem 48-kHz-Quarz). Dann liegt die obere Ecke des Filter-Effekts (22050 Hz) über der
    halben Abtastrate, fidlib beendete Mixxx aus dem Ton-Faden heraus. Mit 48000 Hz läuft die Karte genau.
    Gerichtet wird, wenn die eingetragene Rate keine Standardrate ist – oder wenn Mixxx beim letzten Lauf eine andere
    (krumme) Rate bekam als verlangt. Rückgabe: neue Rate oder None (nichts geändert)."""
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            xml = f.read()
    except OSError:
        return None
    m = re.search(r'(<SoundManagerConfig\b[^>]*?\bsamplerate=")([^"]*)(")', xml)
    if not m:
        return None
    try:
        rate = int(float(m.group(2)))
    except ValueError:
        rate = 0
    grund = ""
    if rate not in STANDARD_RATEN:
        grund = f"{m.group(2)} Hz ist keine übliche Abtastrate"
    else:
        r = _letzte_raten(log_pfad or os.path.join(MIXXX, "mixxx.log"))
        if r and r[0] == rate and r[1] != rate and r[1] not in STANDARD_RATEN and rate != SICHERE_RATE:
            grund = f"die Soundkarte lief beim letzten Mal mit {r[1]} statt {rate} Hz"
    if not grund:
        return None
    neu = xml[:m.start(2)] + str(SICHERE_RATE) + xml[m.end(2):]
    with open(pfad + ".neu", "w", encoding="utf-8") as f:
        f.write(neu)
    ersetzen(pfad + ".neu", pfad)
    log(f"Ton-Einstellungen: Abtastrate auf {SICHERE_RATE} Hz gestellt ({grund}) – sonst bleibt alles, wie es ist")
    return SICHERE_RATE


SPIEGEL_VORHER = ".soundconfig.vor-bluetooth.xml"       # eigene Ton-Einstellung, solange Bluetooth/Netz-Lautsprecher mitspielt
AUX_MERK = ".soundconfig.handpan"                       # wir haben den Handpan-Eingang in eine eigene Einstellung ergänzt


def ton_inhalt(xml):
    """Was in einer soundconfig.xml wirklich eingestellt ist – unabhängig davon, wie Mixxx sie schreibt (es schreibt die
    Datei nach jedem Start selbst neu: andere Reihenfolge, zusätzliche Angaben). None = nicht lesbar."""
    import xml.etree.ElementTree as ET
    try:
        w = ET.fromstring(re.sub(r"<!DOCTYPE[^>]*>", "", xml))
    except ET.ParseError:
        return None
    wege = []
    for d in w.iter("SoundDevice"):
        for art in ("output", "input"):
            for e in d.iter(art):
                wege.append([d.get("name") or "", art, e.get("type") or "", e.get("index") or "0", e.get("channel") or "0",
                             e.get("channel_count") or "2"])
    return {"api": w.get("api") or "", "rate": w.get("samplerate") or "", "puffer": w.get("latency") or "", "wege": sorted(wege)}


def _xml_schreiben(pfad, wurzel):
    import xml.etree.ElementTree as ET
    with open(pfad + ".neu", "w", encoding="utf-8") as f:
        f.write("<!DOCTYPE SoundManagerConfig>\n" + ET.tostring(wurzel, encoding="unicode") + "\n")
    ersetzen(pfad + ".neu", pfad)


def eigene_ergaenzen(pfad, s):
    """In Mixxx selbst gewählte Ton-Einstellungen bleiben – nur was am Zynthian eingeschaltet ist, kommt dazu:
      Handpan-Eingang an  → Eingang 1+2 derselben Soundkarte als „Aux“ (aus → wieder heraus)
      Bluetooth/Netz-Lautsprecher an → Ausgang über „default“ (Kabel + Ton-Schleife, siehe ton_einrichten); danach kommt
      die eigene Einstellung unverändert zurück.
    Bis 11.81 taten beide Schalter mit eigenen Ton-Einstellungen im DJ-Pult einfach nichts."""
    import xml.etree.ElementTree as ET
    vorher, merk = os.path.join(MIXXX, SPIEGEL_VORHER), os.path.join(MIXXX, AUX_MERK)
    if not s.get("_spiegel") and os.path.exists(vorher):
        os.replace(vorher, pfad)
        log("Ton: wieder deine eigene Einstellung (Bluetooth/WLAN ist aus)")
    with open(pfad, encoding="utf-8", errors="replace") as f:
        xml = f.read()
    try:
        w = ET.fromstring(re.sub(r"<!DOCTYPE[^>]*>", "", xml))
    except ET.ParseError:
        return
    haupt = next((d for d in w.iter("SoundDevice") if any((o.get("type") or "").lower() == "master" for o in d.iter("output"))), None)
    if haupt is None:
        return
    neu = []
    if s.get("_spiegel") and haupt.get("name") != "default":
        shutil.copyfile(pfad, vorher)
        haupt.set("name", "default")
        haupt.set("alsaHwDevice", "")
        haupt.set("portAudioIndex", "-1")
        neu.append("Ausgang auch an Bluetooth/WLAN")
    aux = [(d, i) for d in w.iter("SoundDevice") for i in d.findall("input") if (i.get("type") or "") == "Auxiliary"]
    if s.get("dj_handpan_fx") and not aux and s.get("_eingang", True):
        ET.SubElement(haupt, "input", {"type": "Auxiliary", "index": "0", "channel": "0", "channel_count": "2"})
        with open(merk, "w", encoding="utf-8") as f:
            f.write("vom Handpan-Schalter ergänzt\n")
        neu.append("Handpan-Eingang (Eingänge 1+2)")
    elif not s.get("dj_handpan_fx") and os.path.exists(merk):
        for d, i in aux:
            d.remove(i)
        os.remove(merk)
        neu.append("Handpan-Eingang wieder aus")
    if neu:
        _xml_schreiben(pfad, w)
        log("eigene Ton-Einstellungen ergänzt:", " · ".join(neu))


def kopfhoerer_da():
    """Gibt es in der Ton-Einstellung wirklich einen Kopfhörer-Ausgang? (sonst verspräche das Pult ein Vorhören, das man
    nicht hört)"""
    try:
        with open(os.path.join(MIXXX, "soundconfig.xml"), encoding="utf-8", errors="replace") as f:
            i = ton_inhalt(f.read())
        return bool(i) and any(w[1] == "output" and w[2] == "Headphones" for w in i["wege"])
    except OSError:
        return False


def soundconfig(s, kh, ver):
    """soundconfig.xml – nur verwaltet, solange der Nutzer sie nicht selbst geändert hat."""
    pfad = os.path.join(MIXXX, "soundconfig.xml")
    merker = os.path.join(MIXXX, ".soundconfig.zynsimple")
    soundconfig_zurueck()
    try:
        soundconfig_rate_pruefen(pfad)
    except Exception as e:
        log("Abtastrate prüfen:", e)
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            if 'api="JACK' in f.read():
                os.remove(pfad)             # Rest vom Hybrid-Modus – im reinen DJ-Pult gibt es kein JACK
                log("JACK-Einstellung vom Hybrid-Modus entfernt")
    except OSError:
        pass
    if os.path.exists(pfad):
        with open(pfad, encoding="utf-8", errors="replace") as f:
            roh = f.read()
        ist = ton_inhalt(roh)
        try:
            with open(merker, encoding="utf-8") as f:
                war = f.read().strip()
        except OSError:
            war = ""
        unsere = war == hashlib.sha1(roh.encode()).hexdigest() or (war.startswith("{") and json.loads(war) == ist)
        # Ganz ohne Ausgang (Mixxx fragt dann bei jedem Start „ohne Tonausgabe-Geräte konfiguriert“): das hat niemand so gewollt
        stumm = not ist or not any(w[1] == "output" for w in ist["wege"])
        if not unsere and not stumm:
            log("eigene Ton-Einstellungen gefunden – bleiben so" if not war else "Ton-Einstellungen wurden in Mixxx geändert – bleiben so")
            eigene_ergaenzen(pfad, s)
            return
    # „Master“, nicht „Main“: Mixxx nennt den Ausgang in der Datei bis heute so (soundmanagerutil.cpp). Bis 11.81 stand hier
    # für Mixxx ab 2.4 „Main“ – das kennt es nicht, warf den Ausgang weg und fragte beim Start nach dem Ausgabegerät.
    teile = ['  <output type="Master" index="0" channel="0" channel_count="2"/>']
    if kh:
        teile.append('  <output type="Headphones" index="0" channel="2" channel_count="2"/>')
    if s.get("dj_handpan_fx", False):
        teile.append('  <input type="Auxiliary" index="0" channel="0" channel_count="2"/>')
    xml = ('<!DOCTYPE SoundManagerConfig>\n'
           '<SoundManagerConfig api="ALSA" samplerate="48000" latency="5" sync_buffers="2" deck_count="4" '
           'force_network_clock="0">\n'
           ' <SoundDevice name="default" alias="default" portAudioIndex="-1">\n' + "\n".join(teile) + "\n"
           ' </SoundDevice>\n</SoundManagerConfig>\n')
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(xml)
    with open(merker, "w", encoding="utf-8") as f:
        f.write(json.dumps(ton_inhalt(xml)))


# ---------------------------------------------------------------------------------------------
# mixxx.cfg
# ---------------------------------------------------------------------------------------------
def cfg_lesen(pfad):
    data, order = {}, []
    sek = None
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            for z in f:
                z = z.rstrip("\n")
                m = re.match(r"^\[(.+)\]\s*$", z)
                if m:
                    sek = "[" + m.group(1) + "]"
                    if sek not in data:
                        data[sek] = {}
                        order.append(sek)
                elif sek and z.strip():
                    k, _, v = z.partition(" ")
                    data[sek][k] = v
    except OSError:
        pass
    return data, order


def cfg_schreiben(pfad, data, order):
    for sek in data:
        if sek not in order:
            order.append(sek)
    with open(pfad + ".neu", "w", encoding="utf-8") as f:
        for sek in order:
            f.write(sek + "\n")
            for k, v in data[sek].items():
                f.write(f"{k} {v}\n")
            f.write("\n")
    ersetzen(pfad + ".neu", pfad)


def midi_namen():
    """Namen der MIDI-Geräte, wie Mixxx sie sieht (ALSA-Sequencer-Ports)."""
    namen = set()
    try:
        out = subprocess.run(["amidi", "-l"], capture_output=True, text=True, timeout=5).stdout
        for z in out.splitlines()[1:]:
            teile = z.split(None, 2)
            if len(teile) == 3:
                namen.add(teile[2].strip())
    except Exception:
        pass
    try:
        out = subprocess.run(["aconnect", "-l"], capture_output=True, text=True, timeout=5).stdout
        for m in re.finditer(r"^\s+\d+\s+'([^']+)'", out, re.M):
            namen.add(m.group(1).strip())
    except Exception:
        pass
    return namen


def schluessel(name):
    return re.sub(r"[ /\\]", "_", name)


RX_DDJ = re.compile(r"DDJ-?(FLX\d+|[A-Z]{0,3}\d+|[A-Z]{2,3}\d?)", re.I)

def ddj_modell(name):
    """„DDJ-400 MIDI 1“ → „400“, „DDJ-FLX4“ → „FLX4“, „DDJ-200“ → „200“."""
    m = RX_DDJ.search(name or "")
    return m.group(1).upper() if m else None


def ddj_mapping(modell):
    """Mitgelieferte Mixxx-Belegung für das DDJ-Modell (z. B. Pioneer-DDJ-400.midi.xml)."""
    for basis in [b + "/controllers" for b in MIXXX_SHARE] + ["/usr/share/mixxx/controllers",
                                                              "/usr/local/share/mixxx/controllers"]:
        kand = sorted(f for f in glob.glob(os.path.join(basis, f"*DDJ-{modell}.midi.xml")) +
                      glob.glob(os.path.join(basis, f"*DDJ-{modell} *.midi.xml")) if "lternative" not in f)
        if kand:
            return kand[0]
    return None


def angeschlossene_ddj():
    """Modelle der angeschlossenen Pioneer-Controller (aus den MIDI-Namen und /proc/asound/cards)."""
    out = set()
    texte = list(midi_namen())
    try:
        with open("/proc/asound/cards", encoding="utf-8") as f:
            texte.append(f.read())
    except OSError:
        pass
    for t in texte:
        for m in RX_DDJ.finditer(t):
            out.add(m.group(1).upper())
    return out


# Reihenfolge der Effekte in Mixxx – die PAD-FX-Pads (ZynSimple-DDJ-PadFX.js) laden Effekte über diese Nummern
EFFEKT_REIHE = ["echo", "flanger", "reverb", "phaser", "bitcrusher", "tremolo", "autopan", "distortion",
                "filter", "moogladder4filter", "pitchshift", "whitenoise"]


def effekt_reihe():
    """In effects.xml die Liste sichtbarer Effekte so ordnen, dass die ersten acht EFFEKT_REIHE sind.
    Gibt True zurück, wenn die Reihenfolge danach sicher stimmt (sonst lassen die Pads Effekte weg)."""
    import xml.etree.ElementTree as ET
    pfad = os.path.join(MIXXX, "effects.xml")
    if not os.path.exists(pfad):
        return False                     # erster Start: Mixxx legt die Datei selbst an – ab dem nächsten Start
    try:
        baum = ET.parse(pfad)
        wurzel = baum.getroot()
        vis = wurzel.find("VisibleEffects")
        alt = []
        if vis is not None:
            for e in vis.findall("Effect"):
                i, b = e.findtext("Id") or "", e.findtext("BackendType") or "Built-In"
                if b != "LV2" and i:
                    alt.append(i)
            wurzel.remove(vis)
        neu_ids = ["org.mixxx.effects." + x for x in EFFEKT_REIHE]
        neu_ids += [i for i in alt if i not in neu_ids]
        vis = ET.SubElement(wurzel, "VisibleEffects")
        for i in neu_ids:
            e = ET.SubElement(vis, "Effect")
            ET.SubElement(e, "Id").text = i
            ET.SubElement(e, "BackendType").text = "Built-In"
        baum.write(pfad + ".neu", encoding="utf-8", xml_declaration=True)
        ersetzen(pfad + ".neu", pfad)
        return True
    except Exception as e:
        log("Effekt-Reihenfolge:", e)
        return False


# ---------------------------------------------------------------------------------------------
# Lautstärke angleichen + Pegel-Schutz
# ---------------------------------------------------------------------------------------------
LAUTHEIT_ERLEDIGT = os.path.join(DATEN, ".lautheit-72")


def lautheit_einmalig(data, s):
    """7.2: Lautstärke angleichen (ReplayGain 2 / EBU R128) einmal für alle einschalten – auch bei bestehenden
    Installationen. Danach gilt, was der Nutzer im ☰ → ⚙ wählt (mixxx_anwenden), die Merkdatei verhindert ein
    erneutes Überschreiben."""
    if os.path.exists(LAUTHEIT_ERLEDIGT):
        return False
    dj_einstellungen.lautheit_grundwerte(data, s)
    with open(LAUTHEIT_ERLEDIGT, "w", encoding="utf-8") as f:
        f.write("Lautstärke angleichen eingeschaltet (ZynSimple 7.2)\n")
    log("Lautstärke angleichen: eingeschaltet (EBU R128, Ziel −14 LUFS, Titel ohne Messung 0 dB)")
    return True


# Mixxx 2.6 hat keinen eigenen Limiter. Es hat aber einen Effekt-Platz nur für den Hauptausgang
# ([OutputEffectRack_[Master]_Effect1], in den Mixxx-Einstellungen „Main EQ“), der NACH der Gesamtlautstärke und vor
# dem Pegelmesser sitzt und die Aufnahme nicht berührt. Dorthin legen wir den eingebauten Kompressor als Begrenzer:
# Schwelle −1 dBFS, Verhältnis 1000:1 (praktisch eine Wand), sofortiger Einsatz (0 ms), 200 ms Rückkehr, keine
# Aufholverstärkung. Die Effekt-Einheiten 1–4 (Effekt 1/2, Handpan, Pads) bleiben frei.
# Gespeichert wird das in effects.xml unter <MainEQ> – Mixxx lädt es beim Start und schreibt es beim Beenden zurück.
KOMPRESSOR = "org.mixxx.effects.compressor"
PEGEL_SCHUTZ_NAME = "ZynSimple Pegel-Schutz"
PEGEL_SCHUTZ_WERTE = [("automakeup", 0), ("threshold", -1), ("ratio", 1000), ("knee", 1), ("attack", 0),
                      ("release", 200), ("level", 0)]


def pegel_schutz(an, data=None):
    """Begrenzer am Hauptausgang ein-/ausbauen. Ein anderer Haupt-EQ, den jemand in Mixxx gewählt hat, bleibt.
    Gibt zurück: „an“, „aus“, „fremd“ (anderer Effekt dort) oder „spaeter“ (effects.xml gibt es noch nicht)."""
    import xml.etree.ElementTree as ET
    pfad = os.path.join(MIXXX, "effects.xml")
    if not os.path.exists(pfad):
        return "spaeter"                 # erster Start: Mixxx legt die Datei selbst an – ab dem nächsten Start
    alt_eq = ((data or {}).get("[Mixer Profile]", {}).get("EffectForGroup_[Master]", "") or "").strip()
    baum = ET.parse(pfad)
    wurzel = baum.getroot()
    haupt = wurzel.find("MainEQ")
    kette = haupt.find("EffectChain") if haupt is not None else None
    ids = [e.findtext("Id") or "" for e in kette.iter("Effect")] if kette is not None else []
    ids = [i for i in ids if i]
    unserer = ids == [KOMPRESSOR]
    if (ids and not unserer) or (alt_eq and alt_eq != KOMPRESSOR):
        return "fremd"
    if not an:
        if not unserer:
            return "aus"
        wurzel.remove(haupt)             # ohne <MainEQ> bleibt der Platz leer
    else:
        if unserer and (kette.findtext("Name") or "") == PEGEL_SCHUTZ_NAME:
            werte = {p.findtext("Id"): p.findtext("Value") for p in kette.iter("Parameter")}
            if all(werte.get(k) == str(v) for k, v in PEGEL_SCHUTZ_WERTE):
                return "an"              # schon richtig – Datei nicht anfassen
        if haupt is not None:
            wurzel.remove(haupt)
        haupt = ET.SubElement(wurzel, "MainEQ")
        kette = ET.SubElement(haupt, "EffectChain")
        ET.SubElement(kette, "Name").text = PEGEL_SCHUTZ_NAME
        ET.SubElement(kette, "MixMode").text = "DRY/WET"
        ET.SubElement(kette, "SuperParameterValue").text = "0"
        effekte = ET.SubElement(kette, "Effects")
        eff = ET.SubElement(effekte, "Effect")
        ET.SubElement(eff, "MetaParameterValue").text = "0"
        ET.SubElement(eff, "Id").text = KOMPRESSOR
        ET.SubElement(eff, "BackendType").text = "Built-In"
        par = ET.SubElement(eff, "Parameters")
        for k, v in PEGEL_SCHUTZ_WERTE:
            p = ET.SubElement(par, "Parameter")
            ET.SubElement(p, "Id").text = k
            ET.SubElement(p, "Value").text = str(v)
            ET.SubElement(p, "LinkType").text = "NONE"
            ET.SubElement(p, "LinkInversion").text = "0"
            ET.SubElement(p, "Hidden").text = "0"
    baum.write(pfad + ".neu", encoding="utf-8", xml_declaration=True)
    ersetzen(pfad + ".neu", pfad)
    return "an" if an else "aus"


def ddj400_padfx(orig, ziel, reihe_ok):
    """Kopie der Mixxx-Belegung für den DDJ-400 mit PAD FX 1/2 (fehlen im Original)."""
    try:
        with open(orig, encoding="utf-8") as f:
            xml = f.read()
        # Skripte des Originals mitkopieren (Mixxx sucht sie neben der Belegung)
        for m in re.finditer(r'filename="([^"]+\.js)"', xml):
            q = os.path.join(os.path.dirname(orig), m.group(1))
            if os.path.exists(q):
                kopieren(q, ziel)
        with nur_neu(os.path.join(ziel, "ZynSimple-DDJ-PadFX-config.js")) as f:
            f.write("var ZynSimpleFxReihe = %s;\n" % ("true" if reihe_ok else "false"))
        xml = xml.replace("</scriptfiles>",
                          '    <file functionprefix="" filename="ZynSimple-DDJ-PadFX-config.js"/>\n'
                          '            <file functionprefix="ZSPadFx" filename="ZynSimple-DDJ-PadFX.js"/>\n'
                          '        </scriptfiles>', 1)
        ctl = []
        for st in ("0x97", "0x99"):
            for basis in (0x10, 0x50):
                for k in range(8):
                    ctl.append(f"""            <control>
                <description>ZynSimple PAD FX {1 if basis == 0x10 else 2} Pad {k + 1}</description>
                <group>[Channel{1 if st == "0x97" else 2}]</group>
                <key>ZSPadFx.pad</key>
                <status>{st}</status>
                <midino>0x{basis + k:02X}</midino>
                <options>
                    <script-binding/>
                </options>
            </control>""")
        xml = xml.replace("</controls>", "\n".join(ctl) + "\n        </controls>", 1)
        xml = re.sub(r"<name>([^<]*)</name>", r"<name>\1 (ZynSimple)</name>", xml, count=1)
        neu = os.path.join(ziel, "Pioneer-DDJ-400-ZynSimple.midi.xml")
        with nur_neu(neu) as f:
            f.write(xml)
        return neu
    except Exception as e:
        log("DDJ-400 PAD FX:", e)
        return None


def controller(data, ver):
    ziel = os.path.join(MIXXX, "controllers")
    os.makedirs(ziel, exist_ok=True)
    for f in glob.glob(os.path.join(HIER, "mixxx", "*.midi.xml")) + glob.glob(os.path.join(HIER, "mixxx", "*.js")):
        kopieren(f, ziel)
    # Belegung je DDJ-Modell (DDJ-200, DDJ-400, DDJ-FLX4 …) – angeschlossene zuerst, sonst die üblichen
    modelle = angeschlossene_ddj() or {"200", "400", "FLX4"}
    mappings = {}
    for mo in modelle:
        x = ddj_mapping(mo)
        if x:
            mappings[mo] = x
    reihe_ok = effekt_reihe()            # auch für die Zynthian-Regler: Effekte mit Namen durchschalten
    with nur_neu(os.path.join(ziel, "ZynSimple-FxReihe.js")) as f:
        f.write("var ZynSimpleFxReihe = %s;\n" % ("true" if reihe_ok else "false"))
    if "400" in mappings:
        mappings["400"] = ddj400_padfx(mappings["400"], ziel, reihe_ok) or mappings["400"]
    log("DDJ-Modelle:", ", ".join(sorted(modelle)), "→", ", ".join(os.path.basename(v) for v in mappings.values()) or "keine Belegung")
    zyn = os.path.join(ziel, "Zynthian-V5-ZynSimple.midi.xml")
    namen = midi_namen()
    for mo in mappings:
        namen |= {f"DDJ-{mo}", f"DDJ-{mo} MIDI 1"}          # auch wenn der DDJ gerade nicht steckt
    # alte Zuordnungen (frühere Versionen: VirMIDI, „ZynSimple DDJ-200“ …) erst einmal aus – unten wird neu belegt
    for sek in ("[Controller]",):
        for k in list(data.get(sek, {})):
            if re.search(r"VirMIDI|Virtual_Raw|ZynSimple|DDJ", k, re.I):
                data[sek][k] = "0"
    for name in namen:
        datei = None
        mo = ddj_modell(name) if not re.search(r"ZynSimple", name, re.I) else None
        if mo:
            datei = mappings.get(mo)
        elif re.search(r"VirMIDI|Virtual Raw MIDI", name, re.I):
            datei = zyn
        if not datei:
            continue
        for k in {schluessel(name), schluessel(re.sub(r"\s+MIDI\s*\d*$", "", name)), schluessel(name + " MIDI 1")}:
            for sek in ("[ControllerPreset]", "[ControllerMapping]"):
                data.setdefault(sek, {})[k] = datei
            data.setdefault("[Controller]", {})[k] = "1"
        log(f"Controller {name} → {os.path.basename(datei)}")


def sticks():
    """Eingehängte USB-Sticks/SD-Karten (hängt nicht eingehängte selbst ein) – siehe stick.py."""
    try:
        sys.path.insert(0, HIER)
        import stick
        return [x["pfad"] for x in stick.sticks(warten=True)]
    except Exception as e:
        log("Sticks:", e)
    out = []
    for base in ("/media/root", "/media"):
        try:
            for d in sorted(os.listdir(base)):
                p = os.path.join(base, d)
                if os.path.ismount(p) and p not in out:
                    out.append(p)
        except OSError:
            pass
    return out


def usb_musik():
    """Musik auf USB-Sticks: der Ordner „MUSIK gekauft“, wenn es ihn gibt – sonst der ganze Stick."""
    out = []
    for stick in sticks():
        p = os.path.join(stick, "MUSIK gekauft")
        if not os.path.isdir(p):
            p = stick
        # schon auf den Zynthian übernommen (Import-Knopf)? Dann nicht doppelt in die Bibliothek
        if not os.path.exists(os.path.join(p, ".zynsimple-importiert")):
            out.append(p)
    for p in out:
        log("USB-Musik:", p)
    return out


def usb_stick():
    for base in ("/media/root", "/media"):
        try:
            for d in sorted(os.listdir(base)):
                p = os.path.join(base, d)
                if os.path.ismount(p) and os.access(p, os.W_OK):
                    return p
        except OSError:
            pass
    return None


def bibliothek(ordner):
    db = os.path.join(MIXXX, "mixxxdb.sqlite")
    if not os.path.exists(db):
        return
    try:
        con = sicher.db_verbinden(db, schreiben=True)
        for o in ordner:
            con.execute("INSERT OR IGNORE INTO directories (directory) VALUES (?)", (o,))
        con.commit()
        con.close()
    except Exception as e:
        log("Bibliothek:", e)


def passende_kiste(s):
    """Kiste „Passt zur Handpan (…)“ aus den erkannten Tonarten füllen."""
    db = os.path.join(MIXXX, "mixxxdb.sqlite")
    if not os.path.exists(db):
        return
    sys.path.insert(0, "/zynthian/zynthian-my-data/zynsimple")
    try:
        from zynsimple.helfer import passende_tonarten, tonart_name
    except Exception as e:
        log("Tonarten:", e)
        return
    wert = s.get("tonart") or ""
    try:
        con = sicher.db_verbinden(db, schreiben=True)
        alt = con.execute("SELECT id, name FROM crates WHERE name LIKE 'Passt zur Handpan%'").fetchall()
        keys = []
        for ton, art in passende_tonarten(wert):
            keys.append(ton + 1 if art == "dur" else ton + 13)      # Mixxx: 1–12 Dur ab C, 13–24 Moll ab C
        if keys:
            name = f"Passt zur Handpan ({tonart_name(wert)})"
            q = "SELECT id FROM library WHERE mixxx_deleted=0 AND key_id IN (%s)" % ",".join("?" * len(keys))
            ids = [r[0] for r in con.execute(q, keys).fetchall()]
            if [n for _, n in alt] == [name] and kiste_stimmt(con, alt[0][0], ids):
                con.close()
                return
        for cid, _ in alt:
            con.execute("DELETE FROM crate_tracks WHERE crate_id=?", (cid,))
            con.execute("DELETE FROM crates WHERE id=?", (cid,))
        if keys:
            cur = con.execute("INSERT INTO crates (name, count, show, locked, autodj_source) VALUES (?, 0, 1, 0, 0)", (name,))
            cid = cur.lastrowid
            con.executemany("INSERT OR IGNORE INTO crate_tracks (crate_id, track_id) VALUES (?, ?)", [(cid, t) for t in ids])
            con.execute("UPDATE crates SET count=? WHERE id=?", (len(ids), cid))
            log(f"Kiste „{name}“: {len(ids)} Tracks")
        con.commit()
        con.close()
    except Exception as e:
        log("Kiste:", e)


def stem_kiste():
    """Kiste „Stems vorbereiten“ anlegen: Tracks hineinziehen → werden im Hintergrund in Stems zerlegt."""
    db = os.path.join(MIXXX, "mixxxdb.sqlite")
    if not os.path.exists(db):
        return
    try:
        con = sicher.db_verbinden(db, schreiben=True)
        if not con.execute("SELECT id FROM crates WHERE name='Stems vorbereiten'").fetchone():
            con.execute("INSERT INTO crates (name, count, show, locked, autodj_source) VALUES ('Stems vorbereiten', 0, 1, 0, 0)")
        con.commit()
        con.close()
    except Exception as e:
        log("Stem-Kiste:", e)
    for d in ("Stems", "Stems erzeugen"):
        os.makedirs(os.path.join(MUSIK, d), exist_ok=True)


def bibliothek_pflegen():
    """Stem-Dateien „[Stems]“ im Titel, Reste aus „Stems erzeugen“ ohne Datei austragen (dj/duplikate.py)."""
    sys.path.insert(0, HIER)
    import duplikate
    try:                                              # „Stems nach Ordnern sortieren“, während das DJ-Pult lief
        import stems_ordner
        r = stems_ordner.vorgemerkt_ausfuehren(laeuft=lambda: False)
        if r:
            log("Stems sortiert (vorgemerkt):", r.get("text") or r.get("fehler"))
    except Exception as e:
        log("Stems sortieren:", e)
    r = duplikate.vorgemerkt_ausfuehren()             # in der Zentrale gelöscht, während das DJ-Pult lief
    if r:
        log("Duplikate aufgeräumt (vorgemerkt):", {k: v for k, v in r.items() if k != "fertig"})
    n_stem, n_weg = duplikate.bibliothek_pflegen(laeuft=lambda: False)     # Mixxx startet erst danach
    if n_stem or n_weg:
        log(f"Bibliothek: {n_stem} Stem-Titel markiert, {n_weg} Einträge ohne Datei ausgetragen")


PL_KISTE = "♫ "                    # Kisten, die eine Playlist spiegeln: „♫ Name“ (für die Titelliste als Quelle)


def playlist_kisten():
    """Zu jeder Playlist (auch den aus Bandcamp) eine Kiste „♫ Name“ mit denselben Titeln – vor jedem Start frisch.
    Mixxx kann die Titelliste nach einer Kiste filtern (crate:"…"); so wird eine Playlist zur Quelle der Titelliste,
    ohne dass man in der Seitenleiste suchen muss (☰ → ♫ Playlist → „als Titelliste“). Kisten zu gelöschten Playlists gehen."""
    db = os.path.join(MIXXX, "mixxxdb.sqlite")
    if not os.path.exists(db):
        return
    con = sicher.db_verbinden(db, schreiben=True)
    try:
        pls = con.execute("SELECT id, name FROM Playlists WHERE hidden = 0 AND IFNULL(name, '') != ''").fetchall()
        soll = {PL_KISTE + n: pid for pid, n in pls}
        da = {n: kid for kid, n in con.execute("SELECT id, name FROM crates WHERE name LIKE ?", (PL_KISTE + "%",))}
        for name, kid in da.items():
            if name not in soll:
                con.execute("DELETE FROM crate_tracks WHERE crate_id = ?", (kid,))
                con.execute("DELETE FROM crates WHERE id = ?", (kid,))
        for name, pid in soll.items():
            if name in da and kiste_stimmt(con, da[name], [r[0] for r in con.execute(
                    "SELECT track_id FROM PlaylistTracks WHERE playlist_id = ?", (pid,))]):
                continue
            kid = da.get(name) or con.execute("INSERT INTO crates (name, count, show, locked, autodj_source) VALUES (?, 0, 1, 0, 0)",
                                              (name,)).lastrowid
            con.execute("DELETE FROM crate_tracks WHERE crate_id = ?", (kid,))
            con.execute("INSERT OR IGNORE INTO crate_tracks (crate_id, track_id) SELECT ?, track_id FROM PlaylistTracks "
                        "WHERE playlist_id = ?", (kid, pid))
            n = con.execute("SELECT COUNT(*) FROM crate_tracks WHERE crate_id = ?", (kid,)).fetchone()[0]
            try:
                con.execute("UPDATE crates SET count = ? WHERE id = ?", (n, kid))
            except sqlite3.Error:
                pass
        con.commit()
    finally:
        con.close()


def favoriten_kiste():
    """Kiste „★ Favoriten“: alle Tracks mit mindestens vier Sternen (vor jedem Start neu gefüllt)."""
    db = os.path.join(MIXXX, "mixxxdb.sqlite")
    if not os.path.exists(db):
        return
    try:
        con = sicher.db_verbinden(db, schreiben=True)
        row = con.execute("SELECT id FROM crates WHERE name='★ Favoriten'").fetchone()
        cid = row[0] if row else con.execute(
            "INSERT INTO crates (name, count, show, locked, autodj_source) VALUES ('★ Favoriten', 0, 1, 0, 0)").lastrowid
        ids = [r[0] for r in con.execute("SELECT id FROM library WHERE mixxx_deleted=0 AND rating>=4").fetchall()]
        if row and kiste_stimmt(con, cid, ids):
            con.close()
            return
        con.execute("DELETE FROM crate_tracks WHERE crate_id=?", (cid,))
        con.executemany("INSERT OR IGNORE INTO crate_tracks (crate_id, track_id) VALUES (?, ?)", [(cid, t) for t in ids])
        con.execute("UPDATE crates SET count=? WHERE id=?", (len(ids), cid))
        con.commit()
        con.close()
        log(f"Kiste „★ Favoriten“: {len(ids)} Tracks")
    except Exception as e:
        log("Favoriten:", e)


def skin(data, s):
    wahl = s.get("DJ_SKIN") or SKIN
    if wahl == SKIN:
        quelle = os.path.join(HIER, "mixxx", "skin", SKIN)
        for basis in [b + "/skins" for b in MIXXX_SHARE] + ["/usr/share/mixxx/skins", "/usr/local/share/mixxx/skins"]:
            if os.path.isdir(basis):
                ziel = os.path.join(basis, SKIN)
                if not gleicher_baum(quelle, ziel):
                    shutil.rmtree(ziel, ignore_errors=True)
                    shutil.copytree(quelle, ziel)
                break
        if os.path.exists("/run/zynsimple-dj-skin-ersatz"):      # setzt dj-sitzung.sh, nur für diese Sitzung
            wahl = SKIN_ERSATZ
            log("eigene Ansicht ging in dieser Sitzung zweimal nicht → LateNight")
    data.setdefault("[Config]", {})["ResizableSkin"] = wahl
    data["[Config]"]["Skin"] = wahl


def regler_belegung():
    """Eigene Belegung der Zynthian-Drehregler im DJ-Pult (Regler halten + drehen), vom DJ-Helfer gespeichert."""
    d = sicher.json_lesen(os.path.join(DATEN, "regler.json"), {})
    return d if isinstance(d, dict) else {}


def handpan_tonarten(s):
    """Mixxx-Nummern (1–12 Dur ab C, 13–24 Moll ab C) der Tonarten, die zur eingestellten Handpan passen – [] = keine."""
    try:
        if "/zynthian/zynthian-my-data/zynsimple" not in sys.path:
            sys.path.insert(0, "/zynthian/zynthian-my-data/zynsimple")
        from zynsimple.helfer import passende_tonarten
        return [t + 1 if art == "dur" else t + 13 for t, art in passende_tonarten(s.get("tonart") or "")]
    except Exception as e:
        log("Handpan-Tonart:", e)
        return []


def config_js(s):
    ziel = os.path.join(MIXXX, "controllers", "Zynthian-V5-ZynSimple-config.js")
    with nur_neu(ziel) as f:
        f.write("// Von ZynSimple erzeugt – Einstellungen kommen aus dem Zynthian (Einstellungen → DJ-Pult)\n")
        f.write("var ZynV5Config = " + json.dumps({
            "autoRec": bool(s.get("dj_auto_rec")),
            "clock": s.get("takt") == "senden",
            "folgen": s.get("takt") == "folgen",
            "handpanFx": bool(s.get("dj_handpan_fx", False)),
            "lautstaerke": int(s.get("dj_lautstaerke", 100) or 100),
            "kopfhoerer": bool(s.get("_kopfhoerer", True)),
            "ddj": bool(s.get("_ddj", True)),
            "regler": regler_belegung(),
            "autoDjStart": bool(s.get("_autodj")),
            "schutz": bool(s.get("dj_schutz", True)),
            **pad_belegung(),
            "uebergangTakte": uebergang_takte(),
            "handpanTon": handpan_tonarten(s) or None,
            "kombiIds": kombi_ids(),
            **dj_einstellungen.fuer_mixxx(s),
        }) + ";\n")


KEYLOCK_MERK = os.path.join(DATEN, ".keylock-vorher")


def keylock_sicher(data):
    """Mixxx 2.6 ohne unsere Korrektur 01 stürzt ab, sobald RubberBand einen Stem-Titel (8 Kanäle) über seinen
    Faden-Pool rechnet (Absturz-Berichte 29.11.–03.12.2026). Bis das korrigierte Paket eingebaut ist, hält
    SoundTouch das Tempo (Keylock) – kann Stems, braucht weniger Rechenzeit, klingt bei großen Tempo-Sprüngen etwas
    rauer. Danach kommt die vorige Einstellung von selbst zurück."""
    sys.path.insert(0, HIER)
    import mixxx_korrektur
    app = data.setdefault("[App]", {})
    ist26 = "mixxx-2.6" in os.environ.get("ZS_MIXXX", "")
    inst = mixxx_korrektur.installiert()
    # nur Korrektur 01 betrifft RubberBand – spätere Korrekturen (02: Filter) brauchen kein SoundTouch
    if ist26 and inst is not None and inst < 1 <= mixxx_korrektur.soll():
        if app.get("keylock_engine", "") != "0":
            if not os.path.exists(KEYLOCK_MERK):
                with open(KEYLOCK_MERK, "w", encoding="utf-8") as f:
                    f.write(app.get("keylock_engine", ""))
            app["keylock_engine"] = "0"
            log("Keylock: SoundTouch, bis das korrigierte Mixxx 2.6 da ist")
    elif os.path.exists(KEYLOCK_MERK):
        with open(KEYLOCK_MERK, encoding="utf-8") as f:
            vorher = f.read().strip()
        if vorher:
            app["keylock_engine"] = vorher
        else:
            app.pop("keylock_engine", None)
        os.remove(KEYLOCK_MERK)
        log("Keylock: wieder wie vorher (Korrektur ist eingebaut)")


def kombi_ids():
    """Nummer → Aktion für eigene Tasten-Kombinationen (dj/kombis.py)"""
    try:
        sys.path.insert(0, HIER)
        import kombis
        return kombis.dj_ids()
    except Exception as e:
        log("Tasten-Kombinationen:", e)
        return []


def uebergang_takte():
    """Länge des Übergangs auf MIXER (4/8/16/32 Takte), vom DJ-Helfer gespeichert"""
    try:
        t = int(sicher.json_lesen(os.path.join(DATEN, "uebergang.json"), {}).get("takte", 8))
        return t if t in (4, 8, 16, 32) else 8
    except Exception:
        return 8


def pad_belegung():
    """Pad-Effekte (F1–F4, ALT + F1–F4) – Liste und Belegung aus dj/pads.py"""
    try:
        sys.path.insert(0, HIER)
        import pads
        return pads.fuer_mixxx()
    except Exception as e:
        log("Pad-Effekte:", e)
        return {}


def zentrale_aenderungen():
    """Tag-Änderungen aus der Zynthian-Zentrale, die während des DJ-Pults gemacht wurden, jetzt eintragen."""
    sys.path.insert(0, HIER)
    import zentrale
    n = zentrale.aenderungen_anwenden()
    if n:
        log(f"Zentrale: {n} Tag-Änderung(en) übernommen")


def analyse_pc_einspielen():
    """Analyse am PC: Ergebnisse, die kamen, während das DJ-Pult lief, jetzt eintragen – bevor Mixxx die Bibliothek
    übernimmt (im Auftritts-Modus nicht, dann bleiben sie vorgemerkt)."""
    sys.path.insert(0, HIER)
    import analyse_pc
    n = analyse_pc.einspielen(zeitgrenze=8.0)
    if n:
        log(f"Analyse am PC: {n} Titel eingetragen")


def wiederauf_leeren():
    """Normaler Start: keine Wiederaufnahme (die Datei muss aber da sein – das Mapping lädt sie)."""
    with nur_neu(os.path.join(MIXXX, "controllers", "ZynSimple-Wiederauf.js")) as f:
        f.write("var ZynSimpleWiederauf = null;\n")


def stick_status():
    """Kurzinfo für das DJ-Menü: welcher Stick, wie viele Musikdateien."""
    endungen = (".mp3", ".flac", ".wav", ".ogg", ".m4a", ".aac", ".aif", ".aiff", ".opus", ".mp4")
    info = []
    for p in usb_musik():
        n = 0
        for _, _, files in os.walk(p):
            n += sum(1 for f in files if f.lower().endswith(endungen))
            if n > 20000:
                break
        info.append({"pfad": p, "name": os.path.basename(p.rstrip("/")) or p, "dateien": n})
    try:
        with open("/tmp/zynsimple-dj-sticks.json", "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False)
    except OSError:
        pass


def bibliothek_waechter():
    """Vor jedem Mixxx-Start: Bibliothek prüfen (selbstheilung.py --vor-mixxx, höchstens ~25 s). Kaputt → reparieren;
    fehlt sie, obwohl es vorher Titel gab → aus der weggelegten Fassung oder einer Sicherung zurückholen, sonst deutlich
    melden; viel kleiner als zuletzt → deutlich melden. Mixxx legt so nie still eine leere Bibliothek an."""
    try:
        r = subprocess.run([sys.executable, os.path.join(HIER, "selbstheilung.py"), "--vor-mixxx"], capture_output=True,
                           text=True, timeout=30, stdin=subprocess.DEVNULL,
                           env=dict(os.environ, ZS_SH_DJ=DATEN, ZS_SH_MIXXX=MIXXX))   # dieselbe Bibliothek wie hier
        for z in (r.stdout or "").splitlines():
            if z.strip().startswith(("✓", "✗")):
                log("Bibliothek:", z.strip())
    except Exception as e:
        log("Bibliothek prüfen:", e)


def main():
    try:
        _main()
    finally:
        teile_schreiben()


def _main():
    os.makedirs(MIXXX, exist_ok=True)
    os.makedirs(MUSIK, exist_ok=True)
    with schritt_zeit("bibliothek-pruefen"):
        bibliothek_waechter()              # zuerst: nie still eine leere oder kaputte Bibliothek an Mixxx geben
    s = einstellungen()
    with schritt_zeit("mixxx-version"):
        ver = mixxx_version()
    try:
        with schritt_zeit("ddj-suchen"):
            s["_ddj"] = bool(angeschlossene_ddj())   # ohne DDJ: Zynthian-Regler übernehmen Überblenden & Co.
    except Exception as e:
        log("DDJ-Erkennung:", e)
    try:
        with schritt_zeit("ton"):
            ok, kh = ton_einrichten(s)
            s["_kopfhoerer"] = bool(kh)
            if ok:
                soundconfig(s, kh, ver)
                s["_kopfhoerer"] = kopfhoerer_da()
    except Exception as e:
        log("Ton-Einrichtung:", e)
    pfad = os.path.join(MIXXX, "mixxx.cfg")
    data, order = cfg_lesen(pfad)
    # Controller zuerst – der DDJ muss steuern, auch wenn weiter unten etwas schiefgeht
    try:
        with schritt_zeit("controller"):
            controller(data, ver)
    except Exception as e:
        log("Controller:", e)
    try:
        ordner = [MUSIK] + usb_musik()
    except Exception as e:
        log("USB-Musik:", e)
        ordner = [MUSIK]
    data.setdefault("[Playlist]", {})["Directory"] = ordner[-1]
    lib = data.setdefault("[Library]", {})
    # Neu einlesen nur, wenn sich an der Musik etwas geändert hat (Fingerabdruck der Ordner) – Mixxx liest sonst beim
    # Start nicht die ganze Sammlung neu ein. „USB-Stick neu einlesen“ im Menü erzwingt es (ZS_NEU_EINLESEN).
    with schritt_zeit("musik-stand"):
        lib["RescanOnStartup"] = "1" if (neu_einlesen_noetig(ordner) or os.environ.get("ZS_NEU_EINLESEN")) else "0"
    # Mixxx 2.6 legt nach jedem Einlesen mit neuen Titeln ein Fenster „Scan took … – 12 new tracks found“ über das Pult
    lib["show_library_scan_summary"] = "0"
    # Suchfeld nie selbst ergänzen lassen: aus „id:12“ wurde sonst „id:12 | id:4“ aus dem Verlauf – und der falsche Titel geladen
    lib["EnableSearchCompletions"] = "0"
    # Seitenleiste aufräumen: nur, was man hier braucht (keine iTunes/Rekordbox/Serato/Traktor …)
    for k in ("ShowITunesLibrary", "ShowRekordboxLibrary", "ShowSeratoLibrary", "ShowTraktorLibrary",
              "ShowRhythmboxLibrary", "ShowBansheeLibrary"):
        lib[k] = "0"
    if lib.get("RowHeight") in (None, "", "30"):
        lib["RowHeight"] = "34"         # etwas mehr Luft zwischen den Zeilen – gleiche Schriftgröße
    # Mixxx 2.5+/2.6: nie mehr fragen „Darf Mixxx die Menüleiste ausblenden?“ – ausgeblendet, ohne Rückfrage
    data.setdefault("[Config]", {})["hide_menubar"] = "1"
    # Ansicht: Pult (große Decks) oder Liste (schmale Decks, mehr Titel) – Einstellungen → DJ-Pult / ☰ → Ansicht
    data.setdefault("[Skin]", {})["zs_pult"] = "0" if s.get("dj_ansicht") == "liste" else "1"
    data["[Skin]"]["show_maximized_library"] = "0"
    data["[Config]"]["show_menubar_hint"] = "0"
    # Zeit wie am CDJ: Restzeit (passt groß in die Pult-Ansicht)
    data.setdefault("[Controls]", {}).setdefault("PositionDisplay", "1")
    # Tastenkürzel von Mixxx aus: am Zynthian hängt keine Tastatur, und ein Suchtext, den wir tippen, darf nie als Kürzel
    # landen (bis 11.81 verstellte „id:42“ so das Tempo von Deck B und schaltete die Liste groß)
    data.setdefault("[Keyboard]", {})["Enabled"] = "0"
    # Tonart-Farben aus: die Farbstreifen in der Titelliste sind zum Teil blau
    data["[Config]"]["key_colors_enabled"] = "0"
    # Mixxx auf Deutsch
    if not data.setdefault("[Config]", {}).get("Locale", "").strip():
        data["[Config]"]["Locale"] = "de_DE"
    stick = usb_stick()
    rec = os.path.join(stick, "DJ-Sets") if stick else os.path.join(DATEN, "DJ-Sets")
    try:
        os.makedirs(rec, exist_ok=True)
    except OSError:
        rec = os.path.join(DATEN, "DJ-Sets")
        os.makedirs(rec, exist_ok=True)
    data.setdefault("[Recording]", {})["Directory"] = rec
    data["[Recording]"].setdefault("Encoding", "FLAC")
    skin(data, s)
    try:                                   # 7.2: Lautstärke angleichen einmal für alle an
        lautheit_einmalig(data, s)
    except Exception as e:
        log("Lautstärke angleichen:", e)
    try:                                   # ☰ → ⚙ Einstellungen: Tempo-Bereich, Tonart-Schreibweise, Auto-DJ …
        dj_einstellungen.mixxx_anwenden(data, s)
    except Exception as e:
        log("DJ-Einstellungen:", e)
    try:
        keylock_sicher(data)
    except Exception as e:
        log("Keylock:", e)
    cfg_schreiben(pfad, data, order)
    try:                                   # Pegel-Schutz (Limiter) am Hauptausgang – ☰ → ⚙ Einstellungen → Ton
        stand = pegel_schutz(bool(s.get("dj_limiter", True)), data)
        if stand == "fremd":
            log("Pegel-Schutz: am Hauptausgang liegt schon ein anderer Effekt – bleibt so")
        elif stand == "spaeter":
            log("Pegel-Schutz: kommt ab dem nächsten Start (Mixxx legt effects.xml erst an)")
    except Exception as e:
        log("Pegel-Schutz:", e)
    try:                                   # „▶ Abspielen“ aus der Zentrale/dem Menü: Playlist → Auto-DJ
        sys.path.insert(0, HIER)
        import zentrale
        s["_autodj"] = zentrale.autodj_vorbereiten()
        if s["_autodj"]:
            log("Auto-DJ: Playlist liegt bereit")
    except Exception as e:
        log("Auto-DJ:", e)
    # stick_status läuft seit 11.36 nicht mehr hier, sondern danach im Hintergrund (dj-sitzung.sh: --nur-sticks)
    for name, schritt in (("config-js", lambda: config_js(s)), ("wiederauf", wiederauf_leeren),
                          ("bibliothek", lambda: bibliothek(ordner)), ("zentrale", zentrale_aenderungen),
                          ("analyse-pc", analyse_pc_einspielen), ("kiste-handpan", lambda: passende_kiste(s)),
                          ("kiste-stems", stem_kiste), ("kiste-favoriten", favoriten_kiste),
                          ("spalten", spalten_einrichten), ("bibliothek-pflegen", bibliothek_pflegen),
                          ("kisten-playlists", playlist_kisten)):
        try:
            with schritt_zeit(name):
                schritt()
        except Exception as e:
            log("Fehler (übersprungen):", e)
    log("fertig")


# ---------------------------------------------------------------------------------------------
# Spalten der Titelliste: auf 800 px passen nur wenige. Mixxx zeigt ab Werk „Vorhören, Cover, Zuletzt gespielt,
# Album, Interpret, Titel …“ – Titel und Tonart lagen rechts außerhalb des Bildes. Einmal je Ansicht (Bibliothek,
# Kisten, Playlists, Auto-DJ …) stellen wir ein: Titel · Interpret · Tonart · BPM · Dauer · Bewertung.
# Mixxx speichert das als „header_state_pb“ (Protobuf, base64) in der Tabelle settings, mit Spaltennamen.
# Danach gilt, was man in Mixxx selbst umstellt (wir fassen eine Ansicht nur einmal an).
# ---------------------------------------------------------------------------------------------
SPALTEN = [("title", 232), ("artist", 148), ("key", 68), ("bpm", 72), ("duration", 66), ("rating", 100)]     # zusammen 686, Platz sind 694
# 7.1: BPM war mit 54 px zu schmal („128.…“), die Tonart zu breit – einmalig nachziehen, ohne die Spalten neu zu ordnen
BREITEN_NEU = {"bpm": 72, "key": 68}
BREITEN_ERLEDIGT = os.path.join(DATEN, ".spalten-breiten-71")
SPALTEN_VORNE_LASSEN = ("position",)          # Playlists/Auto-DJ: die Reihenfolge-Nummer bleibt vorne sichtbar
SPALTEN_ERLEDIGT = os.path.join(DATEN, ".spalten-eingerichtet-82.json")   # 11.82: noch einmal, jetzt in der richtigen Reihenfolge


def _varint(b, i):
    r = s = 0
    while True:
        x = b[i]
        i += 1
        r |= (x & 0x7F) << s
        s += 7
        if x < 0x80:
            return r, i


def _pb_lesen(b):
    """Protobuf-Felder als Liste (nummer, art, wert) – nur Varint (0) und Länge (2), mehr nutzt Mixxx hier nicht."""
    i, aus = 0, []
    while i < len(b):
        k, i = _varint(b, i)
        f, t = k >> 3, k & 7
        if t == 0:
            v, i = _varint(b, i)
        elif t == 2:
            n, i = _varint(b, i)
            v, i = b[i:i + n], i + n
        else:
            raise ValueError(f"unerwartete Protobuf-Art {t}")
        aus.append((f, t, v))
    return aus


def _vi(n):
    out = bytearray()
    n &= (1 << 64) - 1
    while True:
        x = n & 0x7F
        n >>= 7
        out.append(x | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _pb_schreiben(felder):
    out = bytearray()
    for f, t, v in felder:
        out += _vi((f << 3) | t)
        if t == 0:
            out += _vi(int(v))
        else:
            out += _vi(len(v)) + v
    return bytes(out)


def spalten_umbauen(wert):
    """header_state_pb (base64) → neu geordnet/ausgeblendet (base64), oder None, wenn die Ansicht nicht passt.
    Mixxx geht beim Laden die Einträge der Reihe nach durch und schiebt den n-ten an die n-te Stelle – die Nummer in
    Feld 4 beachtet es nicht. Bis 11.81 blieb die Reihenfolge der Einträge stehen, die Spalten kamen darum in Mixxx'
    eigener Reihenfolge. Einträge ohne Namen (innere Spalten) fallen weg: ihre alte Nummer träfe die falsche Spalte;
    Mixxx blendet sie selbst aus. Spalten, die im Zustand fehlen, zeigt Mixxx immer – darum kommen sie versteckt dazu."""
    import base64
    oben = _pb_lesen(base64.b64decode(wert))
    spalten = {}
    for f, t, v in oben:
        if f == 1 and t == 2:
            d = {ff: vv for ff, tt, vv in _pb_lesen(v)}
            name = d.get(5, b"").decode("utf-8", "replace") if isinstance(d.get(5), bytes) else ""
            if name:
                spalten[name] = d
    if "title" not in spalten:
        return None
    vorne = [n for n in SPALTEN_VORNE_LASSEN if n in spalten] + [n for n, _ in SPALTEN]
    breite = dict(SPALTEN)
    rest = [n for n in spalten if n not in vorne]
    rest += [n for n in SPALTEN_VORLAGE if n and n not in spalten and n not in vorne]
    neu = []
    for pos, n in enumerate(vorne + rest):
        d = spalten.get(n, {})
        zeigen = n in vorne
        neu.append((1, 2, _pb_schreiben([(1, 0, 0 if zeigen else 1), (2, 0, breite.get(n, 40) if zeigen else d.get(2, 80)),
                                         (3, 0, d.get(3, 0)), (4, 0, pos), (5, 2, n.encode("utf-8"))])))
    neu += [(f, t, v) for f, t, v in oben if f != 1]
    return base64.b64encode(_pb_schreiben(neu)).decode("ascii")


# Spalten, wie Mixxx (2.4–2.6) sie in der Bibliothek führt (Namen sind das, worauf es ankommt: Mixxx ordnet beim Laden
# nach Namen zu). Damit legen wir den Zustand für Ansichten an, die noch keinen gespeicherten haben – Mixxx
# speichert ihn erst, wenn jemand selbst Spalten umstellt.
SPALTEN_VORLAGE = ["", "preview", "coverart", "", "timesplayed", "last_played_at", "album_artist", "album", "artist",
                   "title", "year", "rating", "genre", "composer", "grouping", "tracknumber", "key", "", "bpm", "",
                   "duration", "bitrate", "replaygain", "filetype", "datetime_added", "location", "", "comment", "",
                   "color", "", "", "", "", "", "", "wavesummaryhex"]
SPALTEN_ANSICHTEN = {"mixxx.db.model.library": [], "mixxx.db.model.crate": [],
                     "mixxx.db.model.playlist": ["position", "pl_datetime_added"],
                     "mixxx.db.model.autodj": ["position", "pl_datetime_added"]}


def spalten_vorlage(vorne):
    """header_state_pb aus der Vorlage (alle Spalten sichtbar, Mixxx-Reihenfolge) – wird danach umgebaut."""
    import base64
    namen = list(vorne) + SPALTEN_VORLAGE
    eintraege = []
    for i, n in enumerate(namen):
        felder = [(1, 0, 0), (2, 0, 80), (3, 0, i), (4, 0, i)]
        if n:
            felder.append((5, 2, n.encode("utf-8")))
        eintraege.append((1, 2, _pb_schreiben(felder)))
    eintraege += [(2, 0, 1), (3, 0, len(vorne) + 8), (4, 0, 0)]      # sortiert nach Interpret, aufsteigend
    return base64.b64encode(_pb_schreiben(eintraege)).decode("ascii")


def breiten_umbauen(wert):
    """Nur die Breiten aus BREITEN_NEU setzen (Reihenfolge, Sichtbarkeit und alles andere bleibt) → base64 oder None."""
    import base64
    oben = _pb_lesen(base64.b64decode(wert))
    neu, geaendert = [], False
    for f, t, v in oben:
        if f == 1 and t == 2:
            felder = _pb_lesen(v)
            d = {ff: vv for ff, tt, vv in felder}
            name = d.get(5, b"").decode("utf-8", "replace") if isinstance(d.get(5), bytes) else ""
            if name in BREITEN_NEU and d.get(2) != BREITEN_NEU[name]:
                felder = [(ff, tt, BREITEN_NEU[name] if ff == 2 else vv) for ff, tt, vv in felder]
                geaendert = True
            neu.append((f, t, _pb_schreiben(felder)))
        else:
            neu.append((f, t, v))
    return base64.b64encode(_pb_schreiben(neu)).decode("ascii") if geaendert else None


def breiten_nachziehen():
    db = os.path.join(MIXXX, "mixxxdb.sqlite")
    if os.path.exists(BREITEN_ERLEDIGT) or not os.path.exists(db):
        return
    con = sicher.db_verbinden(db, schreiben=True)
    try:
        for name, wert in con.execute("SELECT name, value FROM settings WHERE name LIKE '%header_state_pb'").fetchall():
            try:
                neu = breiten_umbauen(wert)
            except Exception as e:
                log("Spaltenbreiten:", name, e)
                continue
            if neu:
                con.execute("UPDATE settings SET value = ? WHERE name = ?", (neu, name))
        con.commit()
    finally:
        con.close()
    open(BREITEN_ERLEDIGT, "w").close()


def spalten_einrichten():
    db = os.path.join(MIXXX, "mixxxdb.sqlite")
    if not os.path.exists(db):
        return
    try:
        with open(SPALTEN_ERLEDIGT, encoding="utf-8") as f:
            erledigt = set(json.load(f))
    except Exception:
        erledigt = set()
    con = sicher.db_verbinden(db, schreiben=True)
    neu_erledigt = set(erledigt)
    try:
        da = {n for (n,) in con.execute("SELECT name FROM settings WHERE name LIKE '%header_state_pb'")}
        for ansicht, vorne in SPALTEN_ANSICHTEN.items():           # noch nie gespeichert: aus der Vorlage anlegen
            schluessel = ansicht + ".header_state_pb"
            if schluessel not in da and schluessel not in erledigt:
                con.execute("INSERT INTO settings (name, value) VALUES (?, ?)", (schluessel, spalten_vorlage(vorne)))
        for name, wert in con.execute("SELECT name, value FROM settings WHERE name LIKE '%header_state_pb'").fetchall():
            if name in erledigt:
                continue
            try:
                umgebaut = spalten_umbauen(wert)
            except Exception as e:
                log("Spalten:", name, e)
                continue
            if umgebaut:
                con.execute("UPDATE settings SET value = ? WHERE name = ?", (umgebaut, name))
                log("Spalten eingerichtet:", name)
            neu_erledigt.add(name)
        con.commit()
    finally:
        con.close()
    if neu_erledigt != erledigt:
        with open(SPALTEN_ERLEDIGT + ".neu", "w", encoding="utf-8") as f:
            json.dump(sorted(neu_erledigt), f)
        os.replace(SPALTEN_ERLEDIGT + ".neu", SPALTEN_ERLEDIGT)
    try:
        breiten_nachziehen()
    except Exception as e:
        log("Spaltenbreiten:", e)


if __name__ == "__main__":
    try:
        if "--nur-ordner" in sys.argv:     # „USB-Stick neu einlesen“, während Musik läuft: nur die Ordner eintragen, Mixxx liest dann selbst
            bibliothek([MUSIK] + usb_musik())
            stick_status()
        elif "--nur-sticks" in sys.argv:
            stick_status()                 # Kurzinfo fürs DJ-Menü, im Hintergrund nach dem Einrichten
        else:
            main()
    except Exception as e:
        log("Fehler:", e)
