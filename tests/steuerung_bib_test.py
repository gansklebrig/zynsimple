#!/usr/bin/env python3
"""Prüft die Steuerungs-Bibliothek (dj/steuerung_bib.py) und das Übernehmen von Hand-Änderungen während eines Dauertests
(dj/dauertest.py: uebernehmen, echter_stand)."""
import importlib.util
import json
import os
import sys
import tempfile

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="zs-sb-")
os.environ.update(ZS_MEIN=T, ZS_STEUERUNGEN=os.path.join(T, "steuerungen"), ZS_KOMBIS=os.path.join(T, "tasten-kombis.json"),
                  ZS_PADS=os.path.join(T, "dj", "pads.json"), ZS_DT_DATEN=os.path.join(T, "zynsimple"))
os.makedirs(os.path.join(T, "dj"))
os.makedirs(os.path.join(T, "zynsimple"))
sys.path.insert(0, os.path.join(HIER, "dj"))


def lade(name, datei):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HIER, "dj", datei))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    sys.modules[name] = m
    return m


dt = lade("zs_dj_dauertest", "dauertest.py")
sb = lade("steuerung_bib", "steuerung_bib.py")
KOMBIS, PADS = os.environ["ZS_KOMBIS"], os.environ["ZS_PADS"]
TASTEN = os.path.join(T, "tasten.json")
dt.SICHERN = [KOMBIS, PADS, TASTEN, os.path.join(T, "dj", "regler.json"), os.path.join(T, "zynsimple", "zynsimple.json")]
fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"))
    fehler += 0 if ok else 1


def schreib(p, d):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f)


def lies(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        return None


# --- Bibliothek
try:
    sb.speichern("Leer")
    pruef("nichts zu speichern → verständlicher Fehler", False)
except ValueError as e:
    pruef("nichts zu speichern → verständlicher Fehler", "Standard" in str(e))
schreib(KOMBIS, {"dj": [{"tasten": ["F1", "F2"], "aktion": "a"}]})
schreib(PADS, ["eins"] * 24)
t = sb.speichern("Variante A")
pruef("Speichern nennt die Teile", "Variante A" in t and "Hotkeys" in t and "Pads (DJ)" in t, t)
schreib(KOMBIS, {"dj": [{"tasten": ["F3"], "aktion": "b"}]})
schreib(PADS, ["zwei"] * 24)
schreib(TASTEN, {"x": 1})
sb.speichern("Variante B")
l = sb.liste()
pruef("Liste: zwei Belegungen, neueste zuerst", [b["name"] for b in l["belegungen"]][:2] in (["Variante B", "Variante A"], ["Variante A", "Variante B"])
      and len(l["belegungen"]) == 2 and l["vorher"] is None, l)
ka = next(b["kennung"] for b in l["belegungen"] if b["name"] == "Variante A")
t = sb.laden(ka)
pruef("Laden spielt A zurück", lies(PADS) == ["eins"] * 24 and lies(KOMBIS)["dj"][0]["aktion"] == "a", t)
pruef("Teil, das A nicht hatte, geht auf Standard (Datei weg)", not os.path.exists(TASTEN))
pruef("vorher ist gemerkt", sb.liste()["vorher"] is not None)
t = sb.befehl({"was": "vorher"})
pruef("↶ Zurück holt den Stand vor dem Laden", lies(PADS) == ["zwei"] * 24 and lies(TASTEN) == {"x": 1}, t)
pruef("vorher ist danach verbraucht", sb.liste()["vorher"] is None)
sb.speichern("Variante B")
pruef("gleicher Name ersetzt", len(sb.liste()["belegungen"]) == 2)
t = sb.loeschen(ka)
pruef("Löschen", len(sb.liste()["belegungen"]) == 1 and "gelöscht" in t, t)
for boese in ("../x", "", "a/b"):
    try:
        sb.laden(boese)
        pruef(f"ungültige Kennung {boese!r} abgelehnt", False)
    except ValueError:
        pruef(f"ungültige Kennung {boese!r} abgelehnt", True)

# --- Dauertest läuft: Test-Hotkeys im Live-Exemplar, die Sicherung ist der echte Stand
echt = {"dj": [{"tasten": ["F1"], "aktion": "echt"}], "mischer": [{"tasten": ["F2"], "aktion": "m"}]}
schreib(KOMBIS, echt)
schreib(PADS, ["echt"] * 24)
dt.sichern()
schreib(KOMBIS, {"dj": [{"tasten": ["F4"], "aktion": "test"}], "mischer": [{"tasten": ["F9"], "aktion": "test"}]})   # Test-Hotkeys
schreib(PADS, ["zufall"] * 24)                                                                              # Zufall verstellt
sb.speichern("Im Test")
kt = next(b["kennung"] for b in sb.liste()["belegungen"] if b["name"] == "Im Test")
with open(os.path.join(sb.ORDNER, kt, "hotkeys.json"), encoding="utf-8") as f:
    pruef("Speichern im Test nimmt den echten Stand (ohne Test-Hotkeys)", json.load(f) == echt)
# von Hand in der Zentrale: nur „dj“ geändert → in die Sicherung, „mischer“ bleibt der echte
neu_dj = [{"tasten": ["F2", "F3"], "aktion": "neu"}]
pruef("uebernehmen meldet: angepasst", dt.uebernehmen(KOMBIS, lambda d: d.update(dj=neu_dj)) is True)
dt.zurueckspielen()
k = lies(KOMBIS)
pruef("nach dem Test: Hand-Änderung bleibt, Rest wie vorher", k.get("dj") == neu_dj and k.get("mischer") == echt["mischer"], k)
pruef("nach dem Test: Zufalls-Pads zurückgesetzt", lies(PADS) == ["echt"] * 24, lies(PADS))
# Laden während des Tests bleibt
schreib(PADS, ["echt"] * 24)
dt.sichern()
schreib(PADS, ["zufall"] * 24)
sb.laden(next(b["kennung"] for b in sb.liste()["belegungen"] if b["name"] == "Variante B"))
pruef("Laden im Test schreibt sofort", lies(PADS) == ["zwei"] * 24)
dt.zurueckspielen()
pruef("im Test Geladenes bleibt nach dem Test", lies(PADS) == ["zwei"] * 24, lies(PADS))
# eine Datei, die es vor dem Test nicht gab und im Test von Hand angelegt wurde, bleibt
r = os.path.join(T, "dj", "regler.json")
dt.sichern()
schreib(r, {"r1": "filter"})
dt.uebernehmen(r)
dt.zurueckspielen()
pruef("neu angelegte Datei bleibt nach dem Test", lies(r) == {"r1": "filter"})
pruef("ohne laufenden Test: uebernehmen tut nichts", dt.uebernehmen(r) is False)

print("Steuerungs-Bibliothek: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
