# -*- coding: utf-8 -*-
"""
ZynSimple – einen Klang des Klangteppichs live nachbearbeiten.

Einen Klang (Kachel in der Auswahl) 1 s halten → Seite „Bearbeiten“. Dort gibt es fünf Ziele:
  Schicht 1–3 (F1–F3), Geräusch und Raum (F4 schaltet zwischen beiden). Jedes Ziel hat seine Werte (Lautstärke,
  Oktave, Spielweise, Einschwingen, Ausklang, Helligkeit, Hall …). Jede Änderung klingt sofort – der Platz wird ohne
  Überblenden neu belegt. „↶ Original“ holt den Stand von vor dem Bearbeiten zurück, „★ Speichern“ legt ihn unter
  Auswahl → Eigene ab (gleicher Name überschreibt dort).

Reine Logik auf einem Vibe-Dict (klang_katalog-Format: schichten, atmo, fx) – ohne Tk und ohne Klangkern.
"""
import copy
import math

from . import klang_katalog as K

ARTEN = list(K.ART)                                     # folgen, bordun, funken, akkord, schweben, echo, tief, hoch
ATMO_TYPEN = ["aus", "wind", "regen", "meer", "knistern", "grollen", "tropfen", "tempel", "klangschale"]
ATMO_GRUND = {"typ": "aus", "pegel": 0.0, "farbe": 0.5, "bew": 0.4, "reakt": 0.4}


def _p(titel, lo, hi, schritt, art="lin", zeige="%"):
    return {"titel": titel, "min": lo, "max": hi, "schritt": schritt, "art": art, "zeige": zeige}


SCHICHT = {
    "pegel": _p("Lautstärke", 0.0, 1.5, 0.05),
    "okt": _p("Oktave", -3, 3, 1, "ganz", "okt"),
    "art": _p("Spielweise", 0, len(ARTEN) - 1, 1, "wahl", "art"),
    "cut": _p("Helligkeit", 60.0, 18000.0, 1.15, "log", "hz"),
    "a": _p("Einschwingen", 0.005, 8.0, 1.25, "log", "s"),
    "r": _p("Ausklang", 0.05, 12.0, 1.25, "log", "s"),
    "halt": _p("Haltezeit", 0.2, 10.0, 1.2, "log", "s"),
    "hall": _p("Hall", 0.0, 1.0, 0.05),
    "echo": _p("Echo", 0.0, 1.0, 0.05),
    "vib": _p("Vibrato", 0.0, 40.0, 2.0, "lin", "zahl"),
    "breite": _p("Breite", 0.0, 1.0, 0.05),
    "artwert": _p("Spielweise-Stärke", 0.0, 1.0, 0.05),
}
ATMO = {
    "pegel": _p("Lautstärke", 0.0, 1.2, 0.05),
    "typ": _p("Geräusch", 0, len(ATMO_TYPEN) - 1, 1, "wahl", "atmo"),
    "farbe": _p("Farbe", 0.0, 1.0, 0.05),
    "bew": _p("Bewegung", 0.0, 1.0, 0.05),
    "reakt": _p("Reagiert auf Schläge", 0.0, 1.0, 0.05),
}
RAUM = {
    "hall": _p("Hall", 0.0, 1.0, 0.05),
    "groesse": _p("Raumgröße", 0.0, 1.0, 0.05),
    "daempf": _p("Dämpfung", 0.0, 1.0, 0.05),
    "echo": _p("Echo", 0.0, 1.0, 0.05),
    "echozeit": _p("Echo-Zeit", 0.05, 2.0, 1.15, "log", "s"),
    "echorueck": _p("Echo-Wiederholung", 0.0, 0.95, 0.05),
    "breite": _p("Stereo-Breite", 0.0, 1.5, 0.05),
}
ZIELE = ["s0", "s1", "s2", "atmo", "raum"]


def tabelle(ziel):
    return SCHICHT if ziel.startswith("s") else (ATMO if ziel == "atmo" else RAUM)


def schluessel(ziel):
    return list(tabelle(ziel))


def _dict(v, ziel, anlegen=False):
    """Das Dict, in dem die Werte des Ziels stehen (bei anlegen=True fehlende anlegen)."""
    if ziel.startswith("s"):
        i = int(ziel[1])
        sch = v.setdefault("schichten", []) if anlegen else (v.get("schichten") or [])
        while anlegen and len(sch) <= i:
            sch.append({"typ": "saege", "pegel": 0.0, "_klang": "neu"})
        return sch[i] if i < len(sch) else {}
    if ziel == "atmo":
        if anlegen and not isinstance(v.get("atmo"), dict):
            v["atmo"] = dict(ATMO_GRUND)
        return v.get("atmo") or {}
    if anlegen and not isinstance(v.get("fx"), dict):
        v["fx"] = {}
    return v.get("fx") or {}


def _grund(ziel, key):
    if ziel.startswith("s"):
        return 0.0 if key == "pegel" else K.GRUND.get(key, 0.0)
    if ziel == "atmo":
        return ATMO_GRUND.get(key, 0.0)
    return K.FX_GRUND.get(key, 0.0)


def wert(v, ziel, key):
    """Zahlwert (bei Wahl-Werten der Index)."""
    d = _dict(v or {}, ziel)
    x = d.get(key, _grund(ziel, key))
    if key == "art" and ziel.startswith("s"):
        return ARTEN.index(x) if x in ARTEN else int(x) if isinstance(x, (int, float)) else 0
    if key == "typ" and ziel == "atmo":
        return ATMO_TYPEN.index(x) if x in ATMO_TYPEN else 0
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def setzen(v, ziel, key, x):
    e = tabelle(ziel)[key]
    x = max(e["min"], min(e["max"], x))
    d = _dict(v, ziel, anlegen=True)
    if e["art"] in ("ganz", "wahl"):
        x = int(round(x))
    else:
        x = round(x, 4)
    if key == "art" and ziel.startswith("s"):
        d[key] = ARTEN[x]
    elif key == "typ" and ziel == "atmo":
        d[key] = ATMO_TYPEN[x]
        if x and float(d.get("pegel", 0.0)) <= 0.0:          # Geräusch gewählt: hörbar machen
            d["pegel"] = 0.4
    else:
        d[key] = x
    return x


def drehen(v, ziel, key, d):
    e = tabelle(ziel)[key]
    x = wert(v, ziel, key)
    if e["art"] == "log":
        x = max(e["min"], x) * (e["schritt"] if d > 0 else 1 / e["schritt"])
    elif e["art"] == "wahl":
        n = int(e["max"]) + 1
        x = (int(x) + (1 if d > 0 else -1)) % n
    else:
        x = x + (1 if d > 0 else -1) * e["schritt"]
    return setzen(v, ziel, key, x)


def text(v, ziel, key):
    e = tabelle(ziel)[key]
    x = wert(v, ziel, key)
    z = e["zeige"]
    if z == "%":
        return f"{int(round(x * 100))} %"
    if z == "okt":
        return f"{int(x):+d} Okt." if x else "±0"
    if z == "art":
        a = ARTEN[int(x)] if 0 <= int(x) < len(ARTEN) else "folgen"
        return K.ART_TEXT.get(a, a)
    if z == "atmo":
        t = ATMO_TYPEN[int(x)] if 0 <= int(x) < len(ATMO_TYPEN) else "aus"
        return K.ATMO_TEXT.get(t, "aus")
    if z == "s":
        return f"{x:.2f} s" if x < 1 else f"{x:.1f} s"
    if z == "hz":
        return f"{x / 1000:.1f} kHz" if x >= 1000 else f"{int(x)} Hz"
    return f"{x:.0f}"


def anteil(v, ziel, key):
    """0..1 für Balken und Regler-Bogen."""
    e = tabelle(ziel)[key]
    x = wert(v, ziel, key)
    if e["art"] == "log":
        return max(0.0, min(1.0, math.log(max(e["min"], x) / e["min"]) / math.log(e["max"] / e["min"])))
    return max(0.0, min(1.0, (x - e["min"]) / ((e["max"] - e["min"]) or 1)))


def ziel_name(v, ziel):
    if ziel.startswith("s"):
        i = int(ziel[1])
        sch = (v or {}).get("schichten") or []
        if i >= len(sch) or float(sch[i].get("pegel", 0.0)) <= 0.0:
            return f"Schicht {i + 1} · leer"
        s = sch[i]
        name = str(s.get("_klang") or s.get("probe") or s.get("typ") or "Klang")
        return f"Schicht {i + 1} · {name.replace('_', ' ').capitalize()}"
    if ziel == "atmo":
        a = (v or {}).get("atmo") or {}
        return "Geräusch · " + K.ATMO_TEXT.get(a.get("typ", "aus"), "aus")
    return "Raum · Hall und Echo"


def kopie(v):
    """Eine bearbeitbare Kopie: feste Werte, kein Verweis aufs Sortiment."""
    v = copy.deepcopy(v or {})
    v.pop("ref", None)
    v["gewuerfelt"] = True
    return v
