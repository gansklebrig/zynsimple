# -*- coding: utf-8 -*-
"""Auto-Gain bei schwachem Mikrofon: erst die Soundkarte empfindlicher (vor dem Wandler), dann der Rest im Mischer.
Line-Instrumente (Handpan) bleiben unberührt; „nichts dran“ dreht nie die Soundkarte auf."""
import os
import sys
import time
import types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from zynsimple import helfer as H  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"))
    fehler += 0 if ok else 1


class Bruecke:
    def __init__(self, pegel):
        self.pegel = pegel                  # dB am Kanal (steigt mit jeder Stufe der Soundkarte um 13 dB)
        self.gain = types.SimpleNamespace(value=0.0, value_min=-40.0, value_max=40.0)
        self.extras = None
        self.chain = types.SimpleNamespace(audio_in=[2])

    def _chain(self, cid):
        return self.chain

    def _ctrl(self, chain, name):
        return self.gain

    def _dpm(self, chain):
        return (self.pegel, self.pegel)

    def set_gain(self, chain, v):
        self.gain.value = v


def lauf(pegel, stufen):
    b = Bruecke(pegel)
    ag = H.AutoGain(b)
    gerufen = []

    def empfindlicher(chain):
        if not stufen:
            return None
        gerufen.append(stufen.pop(0))
        b.pegel += 13.0
        return gerufen[-1]
    ag._empfindlicher = empfindlicher
    ag.start(1, sekunden=0.3)
    ende = time.time() + 12
    while time.time() < ende and ag.info()["phase"] == "hoeren":
        time.sleep(0.05)
    return b, ag.info(), gerufen


b, info, gerufen = lauf(-12.0, ["Mikrofon"])
pruef("Handpan (Line, −12 dB): Soundkarte bleibt, Gain +4 dB", gerufen == [] and info["phase"] == "fertig" and round(b.gain.value) == 4,
      (gerufen, info, b.gain.value))
b, info, gerufen = lauf(-48.0, ["Mikrofon", "Mikrofon schwach"])
pruef("schwaches Mikrofon (−48 dB): zwei Stufen an der Soundkarte, Rest im Mischer",
      gerufen == ["Mikrofon", "Mikrofon schwach"] and info["phase"] == "fertig" and "Soundkarte: Mikrofon schwach" in info["text"]
      and round(b.gain.value) == 14, (gerufen, info, b.gain.value))
b, info, gerufen = lauf(-40.0, ["Mikrofon", "Mikrofon schwach"])
pruef("mittel leise (−40 dB): eine Stufe reicht (−27 dB), dann Gain", gerufen == ["Mikrofon"] and round(b.gain.value) == 19,
      (gerufen, b.gain.value))
b, info, gerufen = lauf(-80.0, ["Mikrofon"])
pruef("nichts angeschlossen (−80 dB): Soundkarte wird NICHT aufgedreht, klare Meldung",
      gerufen == [] and info["phase"] == "fehler" and "Nichts gehört" in info["text"], (gerufen, info))
b, info, gerufen = lauf(-45.0, [])
pruef("Karte ohne Eingangspegel: wie bisher nur der Mischer (+37 dB)", info["phase"] == "fertig" and round(b.gain.value) == 37,
      (info, b.gain.value))
print("Auto-Gain-Test: " + ("alles in Ordnung" if not fehler else f"{fehler} FEHLER"))
sys.exit(1 if fehler else 0)
