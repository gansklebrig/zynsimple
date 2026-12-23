# -*- coding: utf-8 -*-
"""Das nachgestellte DJ-Pult (start.sh) bedienen: Tasten drücken, Regler drehen, Werte aus Mixxx lesen, Bilder machen.
    from bedienen import *
    tipp("PLAY"); halt("ALT"); dreh(3, 5); los("ALT"); print(w("[Channel1]", "play")); bild("a")
"""
import ctypes
import mmap
import os
import select
import struct
import subprocess
import time

Z = "/tmp/zsecht"
D = "/zynthian/zynthian-my-data/dj"
TASTEN = {1: "MENU", 2: "MIXER", 3: "CTRL", 4: "ZS3", 5: "ALT", 6: "TEMPO", 7: "PAD", 8: "F1", 9: "REC", 10: "STOP", 11: "PLAY",
          12: "F2", 13: "BACK", 14: "UP", 15: "SEL", 16: "F3", 17: "LEFT", 18: "DOWN", 19: "RIGHT", 20: "F4",
          21: "DREH1", 22: "DREH2", 23: "DREH3", 24: "DREH4"}
IDX = {v: k + 3 for k, v in TASTEN.items()}
_f = open(os.path.join(Z, "tasten"), "r+b")
_m = mmap.mmap(_f.fileno(), 4096)
_test = None


def _schreib(i, v):
    struct.pack_into("<i", _m, i * 4, v)


def _lies(i):
    return struct.unpack_from("<i", _m, i * 4)[0]


def halt(*namen):
    for n in namen:
        _schreib(IDX[n], 1)
        time.sleep(0.04)


def los(*namen):
    for n in reversed(namen):
        _schreib(32 + IDX[n], 1)
        _schreib(IDX[n], 0)
        time.sleep(0.04)


def tipp(*namen, sek=0.08, danach=0.15):
    """tipp("SEL") · tipp("ALT", "F1") = ALT halten, F1 tippen"""
    halt(*namen)
    time.sleep(sek)
    los(*namen)
    time.sleep(danach)


def dreh(nr, schritte, pause=0.02, danach=0.15):
    r = 1 if schritte > 0 else -1
    for _ in range(abs(schritte)):
        for _ in range(200):                      # erst weiter, wenn der Helfer den letzten Schritt geholt hat
            if _lies(64 + nr - 1) == 0:
                break
            time.sleep(0.002)
        _schreib(64 + nr - 1, r)
        time.sleep(pause)
    time.sleep(danach)


def _sysex(art, text):
    global _test
    if _test is None:
        _test = os.open(os.path.join(Z, "t-test"), os.O_RDWR | os.O_NONBLOCK | os.O_NOCTTY)
    while select.select([_test], [], [], 0)[0]:
        if not os.read(_test, 65536):
            break
    os.write(_test, bytes([0xF0, 0x7D, ord(art)]) + text.encode("ascii") + b"\xF7")
    b, ende = b"", time.monotonic() + 3
    while time.monotonic() < ende:
        if select.select([_test], [], [], 0.2)[0]:
            b += os.read(_test, 65536)
            a = b.rfind(b"\xF0\x7DV")
            if a >= 0 and b.find(b"\xF7", a) > 0:
                t = b[a + 3:b.find(b"\xF7", a)].decode("ascii")
                try:
                    return float(t)
                except ValueError:
                    return t
    return None


def w(gruppe, name):
    return _sysex("G", f"{gruppe}|{name}")


def setz(gruppe, name, wert):
    return _sysex("S", f"{gruppe}|{name}|{wert}")


def warte(bed, sek=10, takt=0.1):
    ende = time.monotonic() + sek
    while time.monotonic() < ende:
        if bed():
            return True
        time.sleep(takt)
    return False


BILDER = os.environ.get("ZSECHT_BILDER", "/tmp/zsecht/bilder")


def bild(name):
    os.makedirs(BILDER, exist_ok=True)
    p = os.path.join(BILDER, name + ".png")
    subprocess.run(["import", "-window", "root", p], env=dict(os.environ, DISPLAY=":0"), check=False)
    return p


def klick(x, y, sek=0.05):
    env = dict(os.environ, DISPLAY=":0")
    subprocess.run(["xdotool", "mousemove", str(x), str(y), "mousedown", "1"], env=env)
    time.sleep(sek)
    subprocess.run(["xdotool", "mouseup", "1"], env=env)
    time.sleep(0.2)


def zwei(name):
    """Kurz-Übersicht beider Decks"""
    return {d: {k: w(f"[Channel{d}]", k) for k in ("track_loaded", "play", "bpm", "rate", "volume", "playposition")} for d in (1, 2)}


def aufnehmen(name, sek=4):
    """Was gerade aus dem Pult kommt, als WAV (über JACK)."""
    p = os.path.join(BILDER, name + ".wav")
    os.makedirs(BILDER, exist_ok=True)
    env = dict(os.environ, JACK_DEFAULT_SERVER="zsecht")
    ports = subprocess.run(["jack_lsp"], env=env, capture_output=True, text=True).stdout.split("\n")
    q = [x for x in ports if ":out" in x and "system" not in x][:2]
    subprocess.run(["jack_rec", "-f", p, "-d", str(sek), "-b", "16"] + q, env=env, capture_output=True)
    return p
