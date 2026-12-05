# -*- coding: utf-8 -*-
"""
zyngemeinsam.buehne – Grundlage für einen späteren „Bühnen-Check“: echte Prüfungen statt Vermutungen.

  midi_von(quelle, sekunden)     kam in den letzten N s MIDI von dieser Quelle („din“, „usb:…“)? (über den Verteiler)
  noten_von(quelle, sekunden)    … und war ein „Note an“ dabei?
  testnote(ziel, note, kanal)    eine kurze Testnote an einen Ausgang („din“, „usb:…“, „zynthian“) – nur über den
                                 Verteiler (der sendet nie an einen Ausgang, an dem nichts hängt)
  clock_da(sekunden)             kommt eine MIDI-Clock an? → (quelle, bpm) oder None
  xruns()                        Ton-Aussetzer seit Start (Zähler der Wache bzw. jack), cpu(), speicher_frei_mb(), waerme()
  updates_sperren(stunden)       „Updates für heute sperren“: Datei mit Ablaufzeit; ALLE Updater fragen updates_gesperrt()
  updates_gesperrt()             → (True, „bis 23:59“) / (False, "") – auch der Auftritts-Modus sperrt
  check()                        alles auf einmal als Liste (Zeichen ✓/⚠/✗, Name, Satz) – für Menüzeilen

Nichts davon wartet länger als ~1 s; aus der Oberfläche trotzdem im Hintergrund-Faden aufrufen (testnote, xruns).
"""
import os
import time

from . import DATEN, auftritt_an
from . import einstellungen as _e
from . import midi

SPERRE = os.environ.get("ZG_UPDATESPERRE", os.path.join(DATEN, "updates-gesperrt.json"))
AUSSETZER_LOG = os.environ.get("ZG_AUSSETZER_LOG", "/zynthian/zynthian-my-data/zynsimple/wache.log")


def _quelle(quelle):
    s = midi.stand_lesen()
    if not s:
        return None
    q = s.get("quellen", {}).get(quelle)
    if q is None and quelle.endswith("*"):
        alle = [v for k, v in s.get("quellen", {}).items() if k.startswith(quelle[:-1])]
        if alle:
            q = max(alle, key=lambda v: v.get("zuletzt") or 0)
    return q


def midi_von(quelle, sekunden=10.0):
    q = _quelle(quelle)
    return bool(q and q.get("zuletzt") and time.time() - q["zuletzt"] <= sekunden)


def noten_von(quelle, sekunden=10.0):
    q = _quelle(quelle)
    return bool(q and q.get("noten") and time.time() - q["noten"] <= sekunden)


def clock_da(sekunden=2.0):
    s = midi.stand_lesen()
    if not s:
        return None
    jetzt = time.time()
    beste = None
    for n, q in s.get("quellen", {}).items():
        if q.get("clock") and jetzt - q["clock"] <= sekunden and (beste is None or q["clock"] > beste[2]):
            beste = (n, q.get("bpm", 0), q["clock"])
    return (beste[0], beste[1]) if beste else None


def testnote(ziel="din", note=60, kanal=1, staerke=90, dauer=0.25, anmeldung=None):
    """Note an, kurz warten, Note aus – über den Verteiler. → True, wenn der Verteiler läuft und es abgeschickt ist."""
    if midi.stand_lesen() is None:
        return False
    a = anmeldung or midi.Anmeldung("testnote")
    try:
        k = max(1, min(16, int(kanal))) - 1
        ok = a.senden(ziel, bytes([0x90 | k, note & 0x7F, staerke & 0x7F]))
        time.sleep(max(0.0, min(1.0, dauer)))
        a.senden(ziel, bytes([0x80 | k, note & 0x7F, 0]))
        return ok
    finally:
        if anmeldung is None:
            a.ende()


def xruns():
    """Ton-Aussetzer laut Wache (Zeilen AUSSETZER … „seit Start N“) → Zahl oder None"""
    import re
    try:
        with open(AUSSETZER_LOG, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 200_000))
            text = f.read().decode("utf-8", "replace")
    except OSError:
        return None
    m = re.findall(r"AUSSETZER \d+ \(seit Start (\d+)\)", text)
    return int(m[-1]) if m else 0


def cpu(abstand=0.2):
    """Auslastung aller Kerne in Prozent (zwei Blicke in /proc/stat)"""
    def lesen():
        with open("/proc/stat", encoding="ascii") as f:
            w = [int(x) for x in f.readline().split()[1:]]
        return sum(w), w[3] + (w[4] if len(w) > 4 else 0)
    try:
        g1, l1 = lesen()
        time.sleep(abstand)
        g2, l2 = lesen()
        return round(100.0 * (1 - (l2 - l1) / max(1, g2 - g1)), 1)
    except (OSError, ValueError, IndexError):
        return None


def speicher_frei_mb():
    try:
        with open("/proc/meminfo", encoding="ascii") as f:
            for z in f:
                if z.startswith("MemAvailable:"):
                    return int(z.split()[1]) // 1024
    except (OSError, ValueError):
        pass
    return None


def waerme():
    try:
        with open("/sys/class/thermal/thermal_zone0/temp", encoding="ascii") as f:
            return round(int(f.read().strip()) / 1000, 1)
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------------------------------------------------
# Updates für heute sperren
# ---------------------------------------------------------------------------------------------------------
def updates_sperren(stunden=None, grund="Auftritt"):
    """Sperrt alle Updates bis Mitternacht (oder für N Stunden). Übersteht Neustarts."""
    jetzt = time.time()
    if stunden is None:
        lt = time.localtime(jetzt)
        bis = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 23, 59, 59, 0, 0, -1))
    else:
        bis = jetzt + float(stunden) * 3600
    _e.schreiben(SPERRE, {"bis": bis, "grund": grund, "seit": jetzt}, sichern=False)
    return bis


def updates_freigeben():
    try:
        os.remove(SPERRE)
    except OSError:
        pass


def updates_gesperrt():
    """→ (gesperrt, Text). Abgelaufene Sperren räumen sich selbst weg."""
    if auftritt_an():
        return True, "Auftritts-Modus ist an"
    d = _e.lesen(SPERRE, None)
    if not isinstance(d, dict):
        return False, ""
    try:
        bis = float(d.get("bis", 0))
    except (TypeError, ValueError):
        bis = 0
    if bis <= time.time():
        updates_freigeben()
        return False, ""
    return True, "Updates gesperrt bis " + time.strftime("%H:%M", time.localtime(bis))


def check(quellen=("din",)):
    """→ [(zeichen, name, satz)] – für eine Menüliste. Nur Lesen, < 0,3 s."""
    erg = []
    s = midi.stand_lesen()
    if s is None:
        erg.append(("⚠", "MIDI-Verteiler", "läuft nicht – die Apps lesen MIDI selbst (bisheriger Weg)"))
    else:
        erg.append(("✓", "MIDI-Verteiler", f"DIN: {s.get('din')} · {len(s.get('apps', []))} Apps angemeldet"))
        if s.get("baud"):
            erg.append(("✓" if s.get("baud_ok") else "✗", "DIN-Geschwindigkeit", s["baud"]))
        for q in quellen:
            if midi_von(q, 30):
                erg.append(("✓", f"MIDI von {q}", "kam in den letzten 30 s an"))
            else:
                erg.append(("⚠", f"MIDI von {q}", "seit 30 s nichts – einen Ton spielen, Kabel prüfen"))
    if s is None or not s.get("baud"):
        o = midi.overlay_midi_uart()
        erg.append(("✓" if o is not None else "⚠", "DIN-Geschwindigkeit",
                    "Overlay midi-uart an: 38400 = 31250 an der Buchse" if o else
                    ("kein Overlay: Apps müssen 31250 über termios2 setzen (zyngemeinsam.midi.din_baud_einstellen)"
                     if o is False else "config.txt nicht lesbar")))
    c = clock_da()
    erg.append(("✓", "Takt", f"Clock von {c[0]} · {c[1]:.0f} BPM") if c else ("⚠", "Takt", "keine MIDI-Clock (TR-8S an?)"))
    x = xruns()
    if x is not None:
        erg.append(("✓" if x == 0 else "⚠", "Ton-Aussetzer", f"{x} seit dem Start"))
    m = speicher_frei_mb()
    if m is not None:
        erg.append(("✓" if m > 400 else ("⚠" if m > 150 else "✗"), "Arbeitsspeicher", f"{m} MB frei"))
    w = waerme()
    if w is not None:
        erg.append(("✓" if w < 70 else ("⚠" if w < 80 else "✗"), "Wärme", f"{w:.0f} °C"))
    g, t = updates_gesperrt()
    erg.append(("✓" if g else "⚠", "Updates", t if g else "nicht gesperrt – für den Abend sperren?"))
    return erg
