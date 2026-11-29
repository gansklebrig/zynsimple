#!/usr/bin/env python3
"""Prüft: Die Hintergrund-Arbeiter (Analyse, Stems) pausieren, sobald irgendwo gespielt wird –
in einem der Vollbild-Programme oder im Mischpult (Meldedatei /run/zynsimple-spielt)."""
import importlib.util
import os
import sys
import tempfile
import time

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["ZS_SPIELT"] = os.path.join(tmp, "spielt")
fehler = 0


def laden(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(HIER, "dj", name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


for name in ("analyse-arbeiter", "stems-arbeiter"):
    m = laden(name)
    aufrufe = []

    def call(cmd, **k):
        aufrufe.append(cmd)
        if cmd[0] == "systemctl":
            return 0 if call.dienst else 3
        return 0 if call.mixxx else 1
    call.dienst = call.mixxx = False
    m.subprocess.call = call
    pruef(f"{name}: nichts läuft → arbeiten", m.wird_gespielt() is False)
    for d in ("zynsimple-dj", "imres-buehne", "tekk-maschine", "bard-hero"):
        pruef(f"{name}: fragt nach {d}", any(d in c for c in aufrufe if c[0] == "systemctl"))
    call.dienst = True
    pruef(f"{name}: Vollbild-Programm läuft → Pause", m.wird_gespielt() is True)
    call.dienst = False
    call.mixxx = True
    pruef(f"{name}: Mixxx läuft → Pause", m.wird_gespielt() is True)
    call.mixxx = False
    open(os.environ["ZS_SPIELT"], "w").close()
    pruef(f"{name}: im Mischpult klingt etwas → Pause", m.wird_gespielt() is True)
    alt = time.time() - m.SPIELT_RUHE - 5
    os.utime(os.environ["ZS_SPIELT"], (alt, alt))
    pruef(f"{name}: seit {m.SPIELT_RUHE} s still → arbeiten", m.wird_gespielt() is False)
    open(os.environ["ZS_SPIELT"], "w").close()
    nacht = os.path.join(tmp, "nacht")
    m.NACHT = nacht
    open(nacht, "w").close()
    pruef(f"{name}: über Nacht zählt Ton im Mischpult nicht", m.wird_gespielt() is False)
    call.dienst = True
    pruef(f"{name}: über Nacht ruht er trotzdem, wenn ein Programm läuft", m.wird_gespielt() is True)
    call.dienst = False
    os.remove(nacht)
    os.remove(os.environ["ZS_SPIELT"])

print("Arbeiter-Test: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
