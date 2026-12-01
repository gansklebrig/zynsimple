#!/usr/bin/env python3
"""Prüft den Auftritts-Modus: Schalter (Datei), Hintergrund-Arbeiter ruhen, Updates gesperrt, Check liefert Werte."""
import importlib.util
import os
import sys
import tempfile
os.environ.setdefault("ZS_STEMS_LISTE", os.path.join(tempfile.mkdtemp(), "stems-liste.json"))   # nie die echte Liste
import time

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["ZS_AUFTRITT"] = os.path.join(tmp, "auftritt-modus")
os.environ["ZS_SPIELT"] = os.path.join(tmp, "spielt")
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "tests", "stub"))
fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


def laden(pfad, name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HIER, pfad))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


au = laden("zynsimple/auftritt.py", "auftritt")
pruef("anfangs aus", not au.an())
pruef("einschalten legt die Datei an", au.setzen(True) and os.path.exists(os.environ["ZS_AUFTRITT"]))
for name in ("analyse-arbeiter", "stems-arbeiter"):
    m = laden(f"dj/{name}.py", name.replace("-", "_"))
    m.subprocess.call = lambda *a, **k: 3
    pruef(f"{name}: ruht im Auftritts-Modus", m.wird_gespielt() is True)
    au.setzen(False)
    pruef(f"{name}: arbeitet wieder, wenn er aus ist", m.wird_gespielt() is False)
    au.setzen(True)
pruef("ausschalten löscht die Datei", not au.setzen(False) and not os.path.exists(os.environ["ZS_AUFTRITT"]))

# Check: erster Aufruf startet die Messung im Hintergrund und kehrt sofort zurück
t0 = time.time()
au.check()
pruef("Check blockiert nicht", time.time() - t0 < 0.5)
for _ in range(100):
    if au._stand["werte"]:
        break
    time.sleep(0.1)
w = au.check(60)
pruef("alle sechs Punkte gemessen", set(w) == {k for k, _, _ in au.PUNKTE} and all(len(v) == 2 and v[0] in "✓⚠✗" for v in w.values()))
pruef("Kurzfassung ist ein Satz", isinstance(au.kurz(), str) and au.kurz()[0] in "✓⚠✗")
# Unterspannung richtig gelesen
au._aus = lambda cmd, zeit=4: "throttled=0x50005"
pruef("Unterspannung jetzt → schlecht", au._strom()[0] == au.SCHLECHT)
au._aus = lambda cmd, zeit=4: "throttled=0x50000"
pruef("Unterspannung früher → Achtung", au._strom()[0] == au.ACHTUNG)
au._aus = lambda cmd, zeit=4: "throttled=0x0"
pruef("kein Problem → gut", au._strom()[0] == au.GUT)

print("Auftritts-Test: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
