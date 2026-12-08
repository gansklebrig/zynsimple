import time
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
        p = p if isinstance(p, str) else p.name
        return [Port(n) for (a, n) in self.verb if a == p]

    def connect(self, a, b):
        self.verb.add((a.name if hasattr(a, "name") else a, b if isinstance(b, str) else b.name))

    def disconnect(self, a, b):
        self.verb.discard((a if isinstance(a, str) else a.name, b if isinstance(b, str) else b.name))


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
pruef("Standard: verbunden mit dem DIN-Ausgang (alle Kanäle: zusätzlich direkt in JACK)",
      g.jc.verb == {("zynsimple_midi:thru_out", "ttymidi:MIDI_out"), ("ttymidi:MIDI_in", "ttymidi:MIDI_out")}, g.jc.verb)
g.settings.update(handpan_geraet="Neotone USB", thru_ziel="Streichfett")
g._thru_pflegen()
pruef("Eigene Weitergabe geht vor", g._hp == "Neotone USB" and g.jc.verb == {("zynsimple_midi:thru_out", "system:midi_playback_3")}, (g._hp, g.jc.verb))
g.settings.update(handpan_geraet=None, thru_ziel="", din_thru=False)
g._thru_pflegen()
pruef("Aus: nichts mehr verbunden", g._hp is None and not g.jc.verb, (g._hp, g.jc.verb))
# Kanäle frei wählbar: nur Kanal 1 rein, auf Kanal 5 raus
class Ein:
    def __init__(self, ev):
        self.ev = ev

    def incoming_midi_events(self):
        return self.ev


class Aus:
    def __init__(self):
        self.raus = []

    def clear_buffer(self):
        pass

    def write_midi_event(self, t, d):
        self.raus.append(d)


g2 = Geraete(None, {"thru_kanal_ein": 1, "thru_kanal_aus": 5})
g2.jc = Jc()
g2.ports = {"DIN-5 MIDI in": Ein([(0, bytes([0x90, 60, 100])), (1, bytes([0x91, 62, 90])), (2, bytes([0xB0, 7, 99])), (3, bytes([0xF8]))])}
g2._thru_pflegen()
pruef("Kanäle aus den Einstellungen", g2._thru_kanaele == (1, 5), g2._thru_kanaele)
g2.thru = Aus()
g2._takt_durch = False
g2._process(64)
pruef("nur Kanal 1, umgeschrieben auf 5, keine Clock (Takt durchreichen aus)",
      g2.thru.raus == [bytes([0x94, 60, 100]), bytes([0xB4, 7, 99])], g2.thru.raus)
g2.thru = Aus()
g2._takt_durch = True
g2._process(64)
pruef("Takt durchreichen an: die Clock geht mit hinaus, Noten wie zuvor",
      g2.thru.raus == [bytes([0x94, 60, 100]), bytes([0xB4, 7, 99]), bytes([0xF8])], g2.thru.raus)

# 7.12.2026: Thru direkt in JACK (alle Kanäle) – die Handpan-Töne wurden nur gezählt und übersprungen. Klangteppich
# klang (sein Klangkern hört die Buchse selbst), aber Begleitung, Gesten und Morph bekamen nie einen Ton.
g3 = Geraete(None, {})
g3.jc = Jc()
g3.ports = {"DIN-5 MIDI in": Ein([(0, bytes([0x90, 62, 100])), (1, bytes([0x80, 62, 0])), (2, bytes([0xF8]))])}
g3._thru_pflegen()
g3.thru = Aus()
pruef("Standard-Thru läuft direkt in JACK", g3._direkt_an, g3.jc.verb)
g3._process(64)
pruef("direktes Thru: nichts doppelt geschrieben", g3.thru.raus == [], g3.thru.raus)
pruef("direktes Thru: Handpan-Töne kommen trotzdem bei Begleitung und Klangteppich an",
      [d for _, d in g3.q] == [bytes([0x90, 62, 100]), bytes([0x80, 62, 0])], list(g3.q))

# 8.12.2026: jeder Handpan-Ton weckt die Eingang-Automatik (leerer Eingang rauscht → abschalten)
g4 = Geraete(None, {"handpan_geraet": "DIN-5 MIDI in"})
toene = []
if hasattr(g4, "eingang_auto"):
    g4.eingang_auto.ton = lambda: toene.append(1)
import threading as _th  # noqa: E402
g4.q.append(("DIN-5 MIDI in", (0x90, 62, 100)))
g4.q.append(("KeyStep", (0x90, 64, 100)))
g4.q.append(("DIN-5 MIDI in", (0x80, 62, 0)))
g4.lauf = True
_t = _th.Thread(target=g4._auswerten, daemon=True)
_t.start()
time.sleep(0.3)
g4.lauf = False
_t.join(1)
pruef("Handpan-Ton weckt die Eingang-Automatik (nur Anschlag, nur Handpan)", toene == [1], toene)

print("Thru-Test (Mischpult): alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
