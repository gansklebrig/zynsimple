#!/usr/bin/env python3
"""Lesbarkeit aller Tk-Seiten (Mischpult und DJ-Menü) – mit dem echten Tk und der Gerät-Schrift Audiowide gemessen.

Lässt den Tasten-Test (2 Saaten) und die beiden DJ-Menü-Tests mit ZS_LESBAR laufen und schlägt fehl, sobald irgendwo
Text über Text steht, aus seinem Feld oder aus dem Bild ragt. So fällt jede neue Seite auf, bevor sie aufs Gerät kommt.
Braucht Xvfb und tkinter; fehlen sie, wird übersprungen (Rückgabe 0).

Aufruf: python3 tests/lesbar_test.py [Schritte]   (ZS_LESBAR_BILDER=ordner speichert je Fund ein Bild)
"""
import json
import os
import subprocess
import sys
import tempfile

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import lesbar  # noqa: E402

if not lesbar.verfuegbar():
    print("Lesbarkeit: übersprungen (kein Xvfb oder kein tkinter)")
    sys.exit(0)

schritte = sys.argv[1] if len(sys.argv) > 1 else "2000"
tmp = tempfile.mkdtemp()
laeufe = [("Tasten-Test Saat 2", [sys.executable, os.path.join(HIER, "fuzz.py"), schritte, "2"]),
          ("Tasten-Test Saat 3", [sys.executable, os.path.join(HIER, "fuzz.py"), schritte, "3"]),
          ("DJ-Einstellungen", [sys.executable, os.path.join(HIER, "dj_einstellungen_test.py")]),
          ("DJ-Ordner", [sys.executable, os.path.join(HIER, "ordner_test.py")])]
funde = []
for k, (name, cmd) in enumerate(laeufe):
    bericht = os.path.join(tmp, f"{k}.json")
    env = dict(os.environ, ZS_LESBAR=bericht)
    # Die Tests selbst prüfen anderes (und laufen ohnehin einzeln) – hier zählt nur der Lesbarkeits-Bericht
    subprocess.run(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1800)
    try:
        with open(bericht, encoding="utf-8") as f:
            liste = json.load(f)
    except (OSError, ValueError):
        print(f"✗ {name}: kein Lesbarkeits-Bericht")
        funde.append(("kein Bericht", name, "", ""))
        continue
    print(f"{'✓' if not liste else '✗'} {name}: {len(liste)} Stellen")
    for art, seite, text, detail in liste:
        print(f"    {seite} · {art}: {text}  ({detail})")
    funde += liste
print("Lesbarkeit:", "alles lesbar" if not funde else f"{len(funde)} Stellen")
sys.exit(1 if funde else 0)
