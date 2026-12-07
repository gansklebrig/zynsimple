# -*- coding: utf-8 -*-
"""Startbild / Lade-Animation: Startdateien nie im Start der Oberfläche neu bauen (07.12.: lief zugleich mit einem
Update, Gerät stand 13 min). Losgelöst, wartet auf Ruhe, höchstens ein Versuch am Tag, Ergebnis kommt zurück."""
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from zynsimple import bootbild as B  # noqa: E402

fehler = []


def pruef(text, ok):
    print(("ok   " if ok else "FEHLER ") + text)
    if not ok:
        fehler.append(text)


with tempfile.TemporaryDirectory() as T:
    erg = os.path.join(T, ".bootbild-anim.json")
    # Ergebnis übernehmen
    m = {"anim": "alt", "anim_versuch": 5}
    with open(erg, "w") as f:
        json.dump({"modus": "aus", "ok": True, "md5": ""}, f)
    pruef("„aus“ geklappt → Merker weg, Versuchs-Sperre weg", B.anim_ergebnis_uebernehmen(m, erg) and "anim" not in m
          and "anim_versuch" not in m and not os.path.exists(erg))
    m = {}
    with open(erg, "w") as f:
        json.dump({"modus": "an", "ok": True, "md5": "abc"}, f)
    pruef("„an“ geklappt → Merker = Bild", B.anim_ergebnis_uebernehmen(m, erg) and m["anim"] == "abc")
    m = {"anim": "x", "anim_versuch": 99}
    with open(erg, "w") as f:
        json.dump({"modus": "aus", "ok": False}, f)
    pruef("gescheitert → Merker bleibt, Versuchs-Sperre bleibt", not B.anim_ergebnis_uebernehmen(m, erg) and m == {"anim": "x", "anim_versuch": 99})
    pruef("kein Ergebnis → nichts", not B.anim_ergebnis_uebernehmen({}, erg))

    # höchstens ein Versuch am Tag
    m = {"anim": "x", "anim_versuch": 1000.0}
    pruef("innerhalb eines Tages kein neuer Versuch", not B.anim_losgeloest("aus", m, erg, jetzt=1000.0 + 3600))

    # der losgelöste Befehl: wartet (Installation läuft), baut, schreibt das Ergebnis
    skript = os.path.join(T, "plymouth-gans.sh")
    with open(skript, "w") as f:
        f.write("echo gebaut > \"$(dirname \"$0\")/gebaut\"; exit 0\n")
    frame = os.path.join(T, "frame-0.png")
    open(frame, "w").write("bild")
    B.ANIM_SKRIPT, B.ANIM_FRAME = skript, frame
    B.INST_MERKER, B.AUFTRITT = os.path.join(T, "installation"), os.path.join(T, "auftritt")
    cmd = B.anim_befehl("an", erg).replace("-lt 300", "-lt 0")      # Test: nicht auf 5 min Laufzeit warten
    open(B.INST_MERKER, "w").close()
    p = subprocess.Popen(["bash", "-c", cmd.replace("sleep 30", "sleep 0.2")])
    import time
    time.sleep(1.0)
    pruef("wartet, solange eine Installation läuft", p.poll() is None and not os.path.exists(os.path.join(T, "gebaut")))
    os.remove(B.INST_MERKER)
    p.wait(timeout=10)
    e = json.load(open(erg))
    pruef("danach gebaut und Ergebnis zurückgemeldet", os.path.exists(os.path.join(T, "gebaut")) and e["ok"] is True
          and e["modus"] == "an" and len(e["md5"]) == 32)
    m = {"anim_versuch": 1}
    pruef("… und beim nächsten Start übernommen", B.anim_ergebnis_uebernehmen(m, erg) and m.get("anim") == e["md5"])

src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "zynsimple", "bootbild.py"), encoding="utf-8").read()
pruef("nie mehr direkt im Start der Oberfläche gebaut", 'subprocess.call(["bash", ANIM_SKRIPT' not in src)
print("Startbild-Test: " + ("alles in Ordnung" if not fehler else f"{len(fehler)} Fehler"))
sys.exit(1 if fehler else 0)
