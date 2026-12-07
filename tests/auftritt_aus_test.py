# -*- coding: utf-8 -*-
"""Auftritts-Modus vorerst abgeschaltet (7.12.2026: „geht andauernd aus Versehen an“).
Einschalten tut nichts (in Mischpult, DJ-Pult, Barden Beats, Tekk-Maschine – alle fragen dieselbe Datei), und eine schon
vorhandene Datei wird beim nächsten Nachsehen entfernt, damit nirgends mehr „Auftritts-Modus ist an“ steht."""
import os
import sys
import tempfile

T = tempfile.mkdtemp(prefix="zs-auftritt-aus-")
DATEI = os.path.join(T, "auftritt-modus")
os.environ["ZS_AUFTRITT"] = DATEI
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "gemeinsam"))
from zynsimple import auftritt as A  # noqa: E402
from zyngemeinsam import auftritt as G  # noqa: E402

fehler = []


def pruef(text, ok, info=""):
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"))
    if not ok:
        fehler.append(text)


pruef("Mischpult: Abschaltung ist aktiv", A.ABGESCHALTET is True)
r = A.setzen(True, warten=True)
pruef("Mischpult: Einschalten tut nichts", r is False and not A.an() and not os.path.exists(DATEI), (r, os.path.exists(DATEI)))
open(DATEI, "w").write('{"an": true}')
pruef("Mischpult: eine alte Datei zählt nicht und wird entfernt", not A.an() and not os.path.exists(DATEI))
pruef("Mischpult: Ausschalten geht weiter", A.setzen(False, warten=True) is False and not os.path.exists(DATEI))

G.DATEI = DATEI
r = G.setzen(True, warten=True)
pruef("Bibliothek: Einschalten tut nichts", r is False and not G.an() and not os.path.exists(DATEI), (r, os.path.exists(DATEI)))
open(DATEI, "w").write('{"an": true}')
pruef("Bibliothek: eine alte Datei zählt nicht und wird entfernt", not G.an() and not os.path.exists(DATEI))
pruef("Bibliothek: Updates nicht mehr gesperrt", not G.updates_gesperrt()[0])

if fehler:
    print(f"auftritt_aus_test: {len(fehler)} Fehler")
    sys.exit(1)
print("auftritt_aus_test: ok")
