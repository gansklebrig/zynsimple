#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Analyse am PC: das Analyse-Programm (dj/analyse/zs-analyse.cpp + qm-dsp) für Windows übersetzen.

Dieselbe Quelle und dieselben Schalter wie auf dem Zynthian (mixxx_analyse.werkzeug), nur mit dem Übersetzer mingw-w64
und fest eingebundenen Bibliotheken – eine einzelne .exe ohne Zubehör. Sie heißt nach dem Abdruck der Quelle
(zs-analyse-<abdruck>.exe): Ändert sich die Quelle, passt der Name nicht mehr, die Zentrale gibt dem PC dann keine
Arbeit, und der Test (tests/analyse_pc_test.py) wird rot, bis jemand neu übersetzt hat.

Aufruf:  python3 dj/pc/bau_analyse_exe.py [--wenn-fehlt]   (braucht x86_64-w64-mingw32-g++, Debian/Ubuntu: apt install mingw-w64)
         --wenn-fehlt: nur bauen, wenn es zur aktuellen Quelle noch keine .exe gibt
Die GitHub-Aktion .github/workflows/analyse-exe.yml macht das von selbst, wenn sich die Quelle ändert."""
import os
import shutil
import subprocess
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HIER))
import mixxx_analyse as ma  # noqa: E402

BIN = os.path.join(HIER, "bin")
UEBERSETZER = os.environ.get("ZS_MINGW", "x86_64-w64-mingw32-g++")


def ziel():
    return os.path.join(BIN, "zs-analyse-" + ma._fingerabdruck() + ".exe")


def befehl(aus):
    q = os.path.join(ma.QUELLE, "qm-dsp")
    # wie auf dem Zynthian: -O2 -std=c++17 (ISO-Modus: keine zusammengezogenen Multiplikationen) und dieselben Dateien
    return ([UEBERSETZER, "-O2", "-std=c++17", "-Dkiss_fft_scalar=double", "-D__USE_MINGW_ANSI_STDIO=1", "-D_USE_MATH_DEFINES",
             "-I" + q, "-I" + os.path.join(q, "include"), os.path.join(ma.QUELLE, "zs-analyse.cpp")] +
            [os.path.join(q, d) for d in ma.QM_DATEIEN] + ["-x", "c"] + [os.path.join(q, d) for d in ma.QM_C] +
            ["-x", "none", "-static", "-s", "-o", aus])


def bauen():
    if not shutil.which(UEBERSETZER):
        print("Übersetzer fehlt:", UEBERSETZER, "(apt install mingw-w64)")
        return 2
    os.makedirs(BIN, exist_ok=True)
    z = ziel()
    r = subprocess.run(befehl(z + ".neu"))
    if r.returncode != 0 or not os.path.exists(z + ".neu"):
        print("Übersetzen gescheitert")
        return 1
    os.replace(z + ".neu", z)
    for alt in os.listdir(BIN):                       # alte Fassungen weg – es gilt nur die zur Quelle passende
        if alt.startswith("zs-analyse-") and os.path.join(BIN, alt) != z:
            os.remove(os.path.join(BIN, alt))
    print("gebaut:", os.path.relpath(z), f"({os.path.getsize(z) / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    if "--wenn-fehlt" in sys.argv and os.path.isfile(ziel()):
        print("schon da:", os.path.relpath(ziel()))
        sys.exit(0)
    sys.exit(bauen())
