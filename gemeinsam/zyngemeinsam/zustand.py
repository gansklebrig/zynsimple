# -*- coding: utf-8 -*-
"""
zyngemeinsam.zustand – die Daten für die gemeinsame „Was spielt gerade“-Leiste (52 px oben, in jeder App gleich).

Feste Felder von links nach rechts:
  start    ▶ läuft / ■ steht                         (App meldet: melden("spielt", True/False))
  tempo    128                                       (App meldet: melden("tempo", 128.0))
  takt     Takt-Quelle als Wort und Farbe: „TR-8S · Takt kommt“ (grün) · rot „TR-8S? · kein Takt!“ · „App führt“
           (rot nur, wenn etwas läuft oder in den letzten 10 min Takt kam – sonst grau „TR-8S · kein Takt“)
           (aus dem MIDI-Weg; liest die App die Clock selbst: melden("clock", time.time()) bei jedem Takt-Schlag genügt)
  midi     Lämpchen Handpan → Streichfett            (aus der Aktivität im MIDI-Weg)
  tonart   „D Moll“ – nur, wenn die App sie meldet   (melden("tonart", "D Moll"))
  ton      Pegel 0…1 als Balken; fällt der Ton aus: ganzes Feld rot „KEIN TON“, Wichtigkeit 3
           (melden("pegel", 0.4) / melden("ton", False))
  last     „23 %“ und darunter „52 °C“
  schloss  Auftritts-Modus (violett, gefüllt = an)
  meldung  kurzer Text mit eigenem Platz – überdeckt nichts (melden("meldung", "…", dauer=3))

zustand(app) → Liste von Feldern, je {"feld", "text", "unter", "farbe" (Name), "rgb", "wichtig" 0–3, "wert"}.
  wichtig: 0 = still, 1 = normal, 2 = Achtung (gelb), 3 = Fehler (rot, groß zeigen).
Alles nur aus dem Speicher und kleinen Dateien (MIDI-Weg, /proc, /sys) – kein Warten, < 2 ms.
"""
import os
import time

from . import auftritt
from . import midiweg

FELDER = ("start", "tempo", "takt", "midi", "tonart", "ton", "last", "schloss", "meldung")
FARBEN = dict(midiweg.FARBEN, text=(243, 233, 216), matt=(166, 154, 138))
HOEHE = 52                  # Pixel bei 800 × 480 (mit der Skalier-Funktion der App umrechnen)
WAERME = os.environ.get("ZG_WAERME", "/sys/class/thermal/thermal_zone0/temp")
PROC_STAT = os.environ.get("ZG_PROC_STAT", "/proc/stat")

_werte = {}                 # feld → (wert, bis)
_cpu = {"alt": None, "wert": None, "zeit": 0.0}


def melden(feld, wert, dauer=None):
    """Einen eigenen Wert der App melden (aus jedem Faden). dauer = nach so vielen Sekunden wieder weg (Meldungen)."""
    _werte[feld] = (wert, time.monotonic() + dauer if dauer else None)


def vergessen(feld):
    _werte.pop(feld, None)


def wert(feld, vorgabe=None):
    w = _werte.get(feld)
    if w is None:
        return vorgabe
    if w[1] is not None and time.monotonic() > w[1]:
        _werte.pop(feld, None)
        return vorgabe
    return w[0]


def cpu():
    """Auslastung seit dem letzten Aufruf (zwei Blicke in /proc/stat, OHNE zu warten) → Prozent oder None"""
    jetzt = time.monotonic()
    if jetzt - _cpu["zeit"] < 0.8 and _cpu["wert"] is not None:
        return _cpu["wert"]
    try:
        with open(PROC_STAT, encoding="ascii") as f:
            w = [int(x) for x in f.readline().split()[1:]]
        neu = (sum(w), w[3] + (w[4] if len(w) > 4 else 0))
    except (OSError, ValueError, IndexError):
        return None
    alt, _cpu["alt"], _cpu["zeit"] = _cpu["alt"], neu, jetzt
    if alt and neu[0] > alt[0]:
        _cpu["wert"] = round(100.0 * (1 - (neu[1] - alt[1]) / (neu[0] - alt[0])))
    return _cpu["wert"]


def waerme():
    try:
        with open(WAERME, encoding="ascii") as f:
            return round(int(f.read().strip()) / 1000)
    except (OSError, ValueError):
        return None


def _f(feld, text, farbe, wichtig=1, unter="", wert_=None):
    return {"feld": feld, "text": text, "unter": unter, "farbe": farbe, "rgb": FARBEN.get(farbe, FARBEN["text"]),
            "wichtig": wichtig, "wert": wert_}


TAKT_WEG_S = 600            # so lange nach dem letzten Takt gilt ein fehlender Takt noch als Fehler (rot)
_takt = {"gesehen": None}


def takt_erwartet(spielt):
    """Soll ein fehlender Takt rot warnen? Ja, wenn gerade etwas läuft oder in den letzten TAKT_WEG_S Takt kam (dann ist
    er wirklich weggefallen). Sonst (TR-8S gar nicht an, nichts läuft) nur ruhig in Grau."""
    g = _takt["gesehen"]
    return bool(spielt) or (g is not None and time.monotonic() - g < TAKT_WEG_S)


def midi_lampen(weg=None, akt=None):
    """Handpan → Streichfett: [(name, farbe), (name, farbe)] – das erste Gerät mit Thru und sein Ziel."""
    weg = weg or midiweg.lesen()
    akt = akt or midiweg._aktiv_alle()
    w = next((w for w in weg["wege"] if w["art"] == "thru" and w["an"]), None) or \
        next((w for w in weg["wege"] if w["art"] == "thru"), None)
    if w is None:
        return []
    q, z = midiweg._quelle(weg, w["von"]), midiweg._ziel(weg, w["nach"])
    fq, _ = midiweg.lampe(q, akt)
    fz, _ = midiweg.lampe(z, akt, ist_ziel=True)
    if not w["an"]:
        fz = "aus"
    # gespielt, aber am Ziel kam (in 10 s) nichts an → Ziel rot; nichts gespielt seit dem Check → Quelle matt
    if fq == "gruen" and fz != "gruen" and w["an"] and (akt["ziele"].get(z["anschluss"]) is not None):
        fz = "rot"
    return [(q["name"], fq), (z["name"], fz)]


def zustand(app="", weg=None):
    """→ Liste der Felder (siehe oben). Nie blockierend."""
    weg = weg or midiweg.lesen()
    akt = midiweg._aktiv_alle()
    erg = []
    sp = wert("spielt")
    erg.append(_f("start", "▶" if sp else "■", "gruen" if sp else "matt", 1, wert_=bool(sp)))
    t = wert("tempo")
    erg.append(_f("tempo", f"{t:.0f}" if isinstance(t, (int, float)) and t else "–", "gold", 1, wert_=t))
    tz = midiweg.takt_zustand(clock_zeit=wert("clock"), d=weg, akt=akt)
    if tz["gut"]:
        _takt["gesehen"] = time.monotonic()
        erg.append(_f("takt", tz["wort"], tz["farbe"], 1, unter=tz["unter"], wert_=tz))
    elif takt_erwartet(sp):
        erg.append(_f("takt", tz["wort"], tz["farbe"], 3, unter=tz["unter"], wert_=tz))
    else:
        # Noch nie (bzw. seit TAKT_WEG_S nicht mehr) Takt gesehen und es läuft nichts: das ist kein Fehler, nur „aus“.
        # Bedien-Test 7.12.2026: das rote „TR-8S? · kein Takt!“ beim Einschalten ohne TR-8S wirkte wie ein Defekt.
        ruhig = tz["wort"].replace("?", "").replace("!", "").strip()
        erg.append(_f("takt", ruhig, "matt", 1, unter=tz["unter"], wert_=tz))
    lampen = midi_lampen(weg, akt)
    if lampen:
        (qn, qf), (zn, zf) = lampen
        erg.append(_f("midi", f"{qn} → {zn}", "rot" if zf == "rot" else "text", 3 if zf == "rot" else 1,
                      wert_={"quelle": (qn, qf, FARBEN[qf]), "ziel": (zn, zf, FARBEN[zf])}))
    ta = wert("tonart")
    if ta:
        erg.append(_f("tonart", str(ta), "text", 1, wert_=ta))
    ton, pegel = wert("ton", True), wert("pegel")
    if ton is False:
        erg.append(_f("ton", "KEIN TON", "rot", 3, wert_=0.0))
    else:
        p = max(0.0, min(1.0, float(pegel))) if isinstance(pegel, (int, float)) else None
        erg.append(_f("ton", "Ton", "gruen" if p is None or p < 0.85 else "gelb", 1 if p is None or p < 0.97 else 2, wert_=p))
    c, w = cpu(), waerme()
    wi = 1
    if (c or 0) >= 85 or (w or 0) >= 80:
        wi = 3
    elif (c or 0) >= 70 or (w or 0) >= 70:
        wi = 2
    erg.append(_f("last", f"{c} %" if c is not None else "– %", {1: "text", 2: "gelb", 3: "rot"}[wi], wi,
                  unter=f"{w} °C" if w is not None else "", wert_=(c, w)))
    au = auftritt.an()
    erg.append(_f("schloss", "🔒" if au else "🔓", "violett" if au else "matt", 1, unter=auftritt.NAME if au else "",
                  wert_=au))
    m = wert("meldung")
    if m:
        erg.append(_f("meldung", str(m), "gold", 1, wert_=m))
    return erg


def als_dict(felder):
    return {f["feld"]: f for f in felder}


def schlimmstes(felder):
    """Das wichtigste rote Feld (für einen Satz „was ist los“) oder None"""
    rot = [f for f in felder if f["wichtig"] >= 3]
    return rot[0] if rot else None
