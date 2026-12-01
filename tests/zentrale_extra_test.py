#!/usr/bin/env python3
"""Test der Zentrale-Erweiterungen (dj/zentrale_extra.py): Hotkeys, Sichern/Zurückspielen, Protokoll."""
import importlib.util
import io
import json
import os
import sys
import tempfile
os.environ.setdefault("ZS_STEMS_LISTE", os.path.join(tempfile.mkdtemp(), "stems-liste.json"))   # nie die echte Liste
import time
import zipfile

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="zentrale-extra-")
MEIN = os.path.join(T, "mein")
os.environ.update(ZS_MEIN=MEIN, ZS_KOMBIS=os.path.join(MEIN, "tasten-kombis.json"), ZS_SICHERUNGEN=os.path.join(MEIN, "sicherungen"),
                  ZS_DIAG_ORDNER=os.path.join(T, "diag"))
os.makedirs(os.path.join(MEIN, "dj"), exist_ok=True)
os.makedirs(os.path.join(MEIN, "zynsimple"), exist_ok=True)
os.makedirs(os.environ["ZS_DIAG_ORDNER"])
sys.path.insert(0, os.path.join(HIER, "dj"))
spec = importlib.util.spec_from_file_location("zentrale_extra", os.path.join(HIER, "dj", "zentrale_extra.py"))
x = importlib.util.module_from_spec(spec)
spec.loader.exec_module(x)
x._aktiv = lambda d: False                      # kein systemd hier
fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


# --- Hotkeys
st = x.tasten_stand()
pruef("Tasten: alle vier Programme", set(st["programme"]) == {"mischer", "dj", "barden", "tekk"})
pruef("Tasten: Katalog Mischpult und DJ da", st["programme"]["mischer"]["katalog"] and st["programme"]["dj"]["katalog"])
r = x.tasten_speichern("dj", [{"tasten": ["REC", "PLAY"], "aktion": "playB"}, {"tasten": ["BACK"], "aktion": "panik"}])
pruef("Tasten: speichern, BACK abgelehnt", r["kombis"] == [{"tasten": ["REC", "PLAY"], "aktion": "playB"}] and len(r["fehler"]) == 1)
try:
    x.tasten_speichern("gibtsnicht", [])
    pruef("Tasten: unbekanntes Programm abgelehnt", False)
except ValueError:
    pruef("Tasten: unbekanntes Programm abgelehnt", True)

# --- Sichern
with open(os.path.join(MEIN, "dj", "pads.json"), "w") as f:
    json.dump(["echo"] * 24, f)
with open(os.path.join(MEIN, "zynsimple", "zynsimple.json"), "w") as f:
    json.dump({"a": 1}, f)
with open(os.path.join(MEIN, "geheim.txt"), "w") as f:
    f.write("nicht sichern")
roh = x.sicherung_bauen()
namen = zipfile.ZipFile(io.BytesIO(roh)).namelist()
pruef("Sicherung: enthält Pads, Hotkeys, Einstellungen", {"dj/pads.json", "tasten-kombis.json", "zynsimple/zynsimple.json"} <= set(namen))
pruef("Sicherung: nichts anderes", "geheim.txt" not in namen)
# ändern, dann zurückspielen
with open(os.path.join(MEIN, "dj", "pads.json"), "w") as f:
    json.dump(["hall"] * 24, f)
b = io.BytesIO()
with zipfile.ZipFile(b, "w") as z:
    for n in namen:
        z.writestr(n, zipfile.ZipFile(io.BytesIO(roh)).read(n))
    z.writestr("../ausbruch.txt", "nein")
    z.writestr("zynsimple/zynsimple_boot.py", "nein")
text = x.zurueckspielen(zip_bytes=b.getvalue())
for _ in range(50):
    if not x.zurueck_stand()["laeuft"]:
        break
    time.sleep(0.1)
pruef("Zurückspielen: fertig ohne Fehler", not x.zurueck_stand()["fehler"])
pruef("Zurückspielen: Pads wieder wie gesichert", json.load(open(os.path.join(MEIN, "dj", "pads.json"))) == ["echo"] * 24)
pruef("Zurückspielen: keine fremden Pfade", not os.path.exists(os.path.join(T, "ausbruch.txt"))
      and not os.path.exists(os.path.join(MEIN, "zynsimple", "zynsimple_boot.py")))
vor = [s for s in x.sicherungen() if s["art"] == "vorher"]
pruef("Zurückspielen: vorheriger Stand liegt bereit (Rückgängig)", len(vor) == 1 and "vor-zurueckspielen" in text)
x.zurueckspielen(name=vor[0]["name"])
for _ in range(50):
    if not x.zurueck_stand()["laeuft"]:
        break
    time.sleep(0.1)
pruef("Rückgängig: Pads wieder wie vorher", json.load(open(os.path.join(MEIN, "dj", "pads.json"))) == ["hall"] * 24)
try:
    x.zurueckspielen(zip_bytes=b"kein zip")
    pruef("Zurückspielen: Unsinn abgelehnt", False)
except ValueError:
    pruef("Zurückspielen: Unsinn abgelehnt", True)
pruef("Auto-Sicherung: einmal am Tag", x.auto_sicherung() and x.auto_sicherung() is None)

# --- Protokoll
jetzt = time.strftime("%Y-%m-%d %H:%M:%S")
with open(x.WACHE, "w") as f:
    f.write(f"=== Start {jetzt} · 6.18 ===\n")
    f.write(f"{jetzt} strom=0x50000 temp=40.0'C last=0.1 frei=7000MB swap=0MB aussetzer=0 aktiv=[zynthian] top: x\n")
    f.write(f"{jetzt} AUSSETZER 3 (seit Start 3) · xrun\n")
    f.write(f"{jetzt} WECHSEL ungeplant: DJ-Pult beendet\n")
with open(os.path.join(os.environ["ZS_DIAG_ORDNER"], "mixxx-absturz-x.txt"), "w") as f:
    f.write("Mixxx unerwartet beendet")
p = x.protokoll()
arten = {e["art"] for e in p["ereignisse"]}
pruef("Protokoll: Start, Aussetzer, Wechsel, Unterspannung, Absturz", {"start", "aussetzer", "wechsel", "strom", "absturz"} <= arten)
pruef("Protokoll: Übersicht je Tag zählt Aussetzer", p["tage"] and p["tage"][0]["aussetzer"] == 3)

print("Zentrale-Erweiterungen: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
