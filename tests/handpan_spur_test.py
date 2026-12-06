#!/usr/bin/env python3
"""Handpan spielt die gewählte Spur (6.12.: „das kleine M blinkt, aber es klingt nichts“).

Seit 11.11 wird „Handpan = dieses Gerät“ wirklich gespeichert. Dadurch stellte ZynSimple ihren Eingang auf „mehrere
Kanäle gleichzeitig“ – dann klingt eine Note nur, wenn eine Spur genau auf dem Kanal der Neotone hört. Geprüft wird mit
nachgebautem zynautoconnect/zyncore:
  • Handpan allein am Eingang → Eingang bleibt bzw. kommt zurück auf „spielt die gewählte Spur“
  • Keytar am selben Eingang → mehrere Kanäle bleiben (die Keytar braucht sie); hört keine Spur auf dem Handpan-Kanal,
    sagt es der Bildschirm (statt stumm zu bleiben), höchstens alle 60 s
  • BeatStep/Keytar an eigenen Eingängen: unverändert mehrere Kanäle"""
import os
import sys
import types

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HIER), os.path.join(HIER, "stub")]

modus = {}          # idev → True = spielt die gewählte Spur, False = mehrere Kanäle


class Port:
    def __init__(self, name):
        self.name = name
        self.aliases = [name]
        self.shortname = name


za = types.ModuleType("zynautoconnect")
za.devices_in = [Port("ttymidi:MIDI_in"), Port("BeatStep Pro"), Port("Neotone USB")]
za.devices_out = []
za.get_midi_in_dev_mode = lambda i: modus.get(i, True)
za.update_midi_in_dev_mode = lambda i: None
sys.modules["zynautoconnect"] = za
zc = types.ModuleType("zyncoder")
zz = types.ModuleType("zyncoder.zyncore")
zz.lib_zyncore = types.SimpleNamespace(zmip_set_flag_active_chain=lambda i, an: modus.__setitem__(i, bool(an)))
zc.zyncore = zz
sys.modules["zyncoder"] = zc
sys.modules["zyncoder.zyncore"] = zz

from zynsimple import geraete as G  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"))
    fehler += 0 if ok else 1


name_din = G._name(za.devices_in[0])


class Kette:
    def __init__(self, k):
        self.midi_chan, self.synth_slots = k, [1]


b = types.SimpleNamespace(cm=types.SimpleNamespace(chains={1: Kette(0)}), klang=None)
g = G.Geraete.__new__(G.Geraete)
g.b, g.hinweis = b, None

# 1) nur die Handpan am DIN; ihr Eingang stand (von 11.11–11.15) auf „mehrere Kanäle“ → zurück
modus.clear()
modus[0] = False
g.settings = {"handpan_geraet": name_din, "handpan_kanal": 1}
g._multi_pflegen()
pruef("Handpan allein: Eingang spielt wieder die gewählte Spur", modus[0] is True, modus)

# 2) Keytar teilt sich den DIN-Eingang → mehrere Kanäle bleiben, Handpan-Kanal ohne Spur → Hinweis
modus.clear()
g.settings = {"handpan_geraet": name_din, "handpan_kanal": 1, "keytar_geraet": name_din, "keytar_kanal": 0}
g._multi_pflegen()
pruef("Keytar am selben Eingang: mehrere Kanäle bleiben", modus.get(0) is False, modus)
g._handpan_pruefen(name_din, 1)
pruef("kein Ton auf Kanal 2 ohne Spur: der Bildschirm sagt es", g.hinweis and "Kanal 2" in g.hinweis, g.hinweis)
g.hinweis = None
g._handpan_pruefen(name_din, 1)
pruef("Hinweis höchstens alle 60 s", g.hinweis is None)
g._hp_hinweis_t = -999.0
g._handpan_pruefen(name_din, 0)
pruef("hört eine Spur auf dem Kanal: kein Hinweis", g.hinweis is None, g.hinweis)

# 2b) Keytar am selben Eingang, aber auf „alle“ (braucht keine eigenen Kanäle) → gewählte Spur
modus.clear()
modus[0] = False
g.settings = {"handpan_geraet": name_din, "keytar_geraet": name_din, "keytar_kanal": None}
g._multi_pflegen()
pruef("Keytar auf „alle“ am selben Eingang: gewählte Spur", modus[0] is True, modus)

# 3) BeatStep an eigenem Eingang: mehrere Kanäle wie bisher, die Handpan bleibt auf „gewählte Spur“
modus.clear()
g.settings = {"handpan_geraet": name_din, "bsp_an": True}
g._multi_pflegen()
pruef("BeatStep: mehrere Kanäle · Handpan: gewählte Spur", modus.get(1) is False and modus.get(0, True) is True, modus)

if fehler:
    print(f"{fehler} Fehler")
    sys.exit(1)
print("Handpan-Spur-Test: alles in Ordnung")
