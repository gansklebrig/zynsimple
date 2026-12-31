# -*- coding: utf-8 -*-
"""Sequencer-Sperre: eine liegengebliebene wird gelöst, eine arbeitende nie angefasst; Mischer-Aufrufe laufen nacheinander;
vor dem Laden des Stands gilt der Zynthian nicht als bereit (Dauertests 26.–31.12.2026)."""
import ctypes
import os
import subprocess
import sys
import tempfile
import threading
import time
import types

T = tempfile.mkdtemp()
os.environ["ZS_WACHE_LOG"] = os.path.join(T, "wache.log")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from zynsimple import core, seq_sperre as S  # noqa: E402

# Nachbau von zynseq.cpp: Ton-Takt alle 2,67 ms; „song“ = setScene() im Ton-Takt, wartet auf die eigene Sperre
QUELLE = r"""
#include <pthread.h>
#include <stdbool.h>
#include <unistd.h>
volatile bool g_bMutex = false; volatile int takte = 0, song = 0, arbeit_us = 300, an = 1; static pthread_t f;
static void setScene(void) { while (g_bMutex) usleep(1000); g_bMutex = true; g_bMutex = false; }
static void *ton(void *x) { while (an) { while (g_bMutex) usleep(10); g_bMutex = true; usleep(arbeit_us);
  if (song) { song = 0; setScene(); } g_bMutex = false; takte++; usleep(2670 - arbeit_us); } return x; }
void los(void) { pthread_create(&f, 0, ton, 0); }
void halt(void) { an = 0; g_bMutex = false; pthread_join(f, 0); }
"""
c, so = os.path.join(T, "s.c"), os.path.join(T, "libs.so")
open(c, "w").write(QUELLE)
subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-o", so, c, "-lpthread"], check=True)
lib = ctypes.CDLL(so)
takte, song, arbeit = (ctypes.c_int.in_dll(lib, n) for n in ("takte", "song", "arbeit_us"))
sm = types.SimpleNamespace(zynseq=types.SimpleNamespace(libseq=lib))


def laeuft(s=0.3):
    a = takte.value
    time.sleep(s)
    return takte.value - a


lib.los()
bit = S.merkbit(sm)
assert bit is not None, "Merkbit nicht gefunden"
# Gegenprobe ohne Schutz: ein Song Select hält den Ton-Takt für immer an
song.value = 1
time.sleep(0.1)
assert laeuft() == 0, "Nachbau hängt nicht – der Test prüft nichts"
assert S.einmal(bit) and laeuft() > 30, "Sperre nicht gelöst"
assert "gelöst, Ton läuft weiter (1. Mal)" in open(os.environ["ZS_WACHE_LOG"], encoding="utf-8").read()
# mit Schutz: auch mehrmals hintereinander nach weniger als 1 s wieder da
assert S.starten(sm) is not None
for i in range(3):
    song.value = 1
    time.sleep(0.9)
    assert laeuft() > 30, f"Ton steht noch ({i})"
assert S.stand["geloest"] == 4, S.stand
# gesund, auch unter Last (Sperre den halben Takt lang gesetzt): nie eingreifen
arbeit.value = 1500
time.sleep(2.0)
assert S.stand["geloest"] == 4, "in eine arbeitende Sperre eingegriffen"
lib.halt()
# andere Zynthian-Fassung: nichts zu tun
assert S.starten(types.SimpleNamespace(zynseq=types.SimpleNamespace(libseq=ctypes.CDLL(None)))) is None
assert S.starten(types.SimpleNamespace()) is None
print("ok   Sequencer-Sperre")

# ---- Mischer: zwei Fäden zugleich bekommen nie denselben Platz ----


class Mischer:
    def __init__(self):
        self.plaetze, self.drin, self.zugleich = {}, 0, 0

    def add_strip(self):
        self.drin += 1
        self.zugleich = max(self.zugleich, self.drin)
        i = next(n for n in range(99) if n not in self.plaetze)
        time.sleep(0.002)
        self.plaetze[i] = 1
        self.drin -= 1
        return i

    def remove_strip(self, i):
        self.plaetze.pop(i)
        return i


m = types.SimpleNamespace(zynmixer_chan=Mischer(), zynmixer_bus=Mischer())
assert S.mischer_nacheinander(m) == 4 and S.mischer_nacheinander(m) == 0
nummern = []
fs = [threading.Thread(target=lambda: nummern.extend(m.zynmixer_chan.add_strip() for _ in range(10))) for _ in range(4)]
[f.start() for f in fs]
[f.join() for f in fs]
assert sorted(nummern) == list(range(40)) and m.zynmixer_chan.zugleich == 1, sorted(nummern)
print("ok   Mischer nacheinander")

# ---- Start: vor dem ersten Beschäftigt-Merker des Zynthian ist er NICHT bereit (Fassung ohne startup_done) ----
gui = types.SimpleNamespace(state_manager=types.SimpleNamespace(busy=set(), is_busy=lambda: False), chain_manager=None)
b = core.Bridge(gui)
assert not b.zynthian_bereit(), "beim Anlegen schon bereit – der Klangteppich baut mitten ins Laden"
b._nicht_bereit_t = time.monotonic() - 11
assert b.zynthian_bereit()
gui.state_manager.busy.add("load snapshot")
threading.Timer(0.4, gui.state_manager.busy.clear).start()
t0 = time.monotonic()
assert b.start_abwarten(5) and 0.3 < time.monotonic() - t0 < 2, "Spur auf Wunsch wartet nicht auf das Laden"
gui.state_manager.busy.add("ui startup")
assert not b.start_abwarten(0.2)
print("ok   Start abwarten")
print("seq_sperre_test: ok")
os._exit(0)
