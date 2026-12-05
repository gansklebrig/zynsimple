#!/usr/bin/env python3
"""Mischpult: MIDI-Thru an der DIN-Buchse (zynsimple/geraete.py) – Standard an, DIN-Eingang → DIN-Ausgang;
ein eigenes „Handpan-Töne weitergeben an“ geht vor; aus = nichts verbunden."""
import os
import sys
import types

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)


class Port:
    def __init__(self, name, aliases=()):
        self.name, self.aliases = name, list(aliases)


za = types.ModuleType("zynautoconnect")
za.devices_in = [Port("ttymidi:MIDI_in", ["DIN-5 MIDI in"]), Port("system:midi_capture_2", ["x", "Neotone USB"])]
za.devices_out = [Port("ttymidi:MIDI_out", ["DIN-5 MIDI out"]), Port("system:midi_playback_3", ["x", "Streichfett"])]
sys.modules["zynautoconnect"] = za
from zynsimple.geraete import Geraete  # noqa: E402


class Jc:
    def __init__(self):
        self.verb = set()
        self.midi_outports = types.SimpleNamespace(register=lambda n: Port("zynsimple_midi:" + n))

    def get_all_connections(self, p):
        return [Port(n) for (a, n) in self.verb if a == p.name]

    def connect(self, a, b):
        self.verb.add((a.name if hasattr(a, "name") else a, b if isinstance(b, str) else b.name))

    def disconnect(self, a, b):
        self.verb.discard((a.name, b if isinstance(b, str) else b.name))


fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"))
    fehler += 0 if ok else 1


g = Geraete(None, {})
g.jc = Jc()
g.ports = {"DIN-5 MIDI in": object(), "Neotone USB": object()}
g._thru_pflegen()
pruef("Standard: DIN-Eingang ist die Quelle", g._hp == "DIN-5 MIDI in", g._hp)
pruef("Standard: verbunden mit dem DIN-Ausgang", g.jc.verb == {("zynsimple_midi:thru_out", "ttymidi:MIDI_out")}, g.jc.verb)
g.settings.update(handpan_geraet="Neotone USB", thru_ziel="Streichfett")
g._thru_pflegen()
pruef("Eigene Weitergabe geht vor", g._hp == "Neotone USB" and g.jc.verb == {("zynsimple_midi:thru_out", "system:midi_playback_3")}, (g._hp, g.jc.verb))
g.settings.update(handpan_geraet=None, thru_ziel="", din_thru=False)
g._thru_pflegen()
pruef("Aus: nichts mehr verbunden", g._hp is None and not g.jc.verb, (g._hp, g.jc.verb))
print("Thru-Test (Mischpult): alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
