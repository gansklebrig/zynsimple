# -*- coding: utf-8 -*-
"""Audio-Weg: fehlende JACK-Verbindung Buchse → Spur wird erkannt und gesetzt, fremdes Solo wird gemeldet/ausgeschaltet."""
import os
import re
import sys
import tempfile
import types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from zynsimple import audio_weg as A  # noqa: E402


class P:
    def __init__(s, n): s.name = n


class JC:
    def __init__(s):
        s.aus = ["system:capture_1", "system:capture_2"]
        s.ein = ["zynmixer_chan:input_03a", "zynmixer_chan:input_03b", "zynmixer_chan:input_04a", "zynmixer_chan:input_04b"]
        s.kabel = set()

    def get_ports(s, muster="", is_audio=True, is_input=False, is_output=False, is_physical=False):
        quelle = s.ein if is_input else s.aus
        return [P(n) for n in quelle if re.search(muster, n)]

    def get_all_connections(s, port):
        return [P(q) for q, z in s.kabel if z == port] + [P(z) for q, z in s.kabel if q == port]

    def connect(s, q, z): s.kabel.add((q, z))


class Proc:
    def __init__(s, kanal): s.mixer_chan = kanal
    def get_jackname(s): return "zynmixer_chan"


class Ctrl:
    def __init__(s, v=0): s.value = v


def kette(cid, ins, kanal, solo=0):
    c = types.SimpleNamespace(chain_id=cid, audio_in=ins, audio_out=[0], audio_slots=[[Proc(kanal)]])
    c.ctrl = {"solo": Ctrl(solo), "mute": Ctrl(0), "level": Ctrl(0.8)}
    return c


hp = kette(3, [1, 2], 3)
syn = kette(4, [], 4, solo=1)


class B:
    def _chains(s): return [hp, syn]
    def _ctrl(s, c, sym): return c.ctrl.get(sym)
    def _name(s, c): return {3: "Handpan", 4: "Synth"}[c.chain_id]
    def _kind(s, c): return "audio"
    def set_toggle(s, c, sym, v=None): c.ctrl[sym].value = v


b, jc = B(), JC()
befunde, fehlend = A.pruefen(b, jc, hp)
assert fehlend == [("system:capture_1", "zynmixer_chan:input_03a"), ("system:capture_2", "zynmixer_chan:input_03b")], fehlend
assert any("Solo" in x for x in befunde), befunde
getan = A.reparieren(b, jc, hp)
assert len([g for g in getan if "verbunden" in g]) == 2 and syn.ctrl["solo"].value == 0, getan
assert A.pruefen(b, jc, hp) == ([], [])
# Mono: Eingang 1 auf beide Seiten
hp.audio_in = [1]
jc.kabel.clear()
_, fehlend = A.pruefen(b, jc, hp)
assert fehlend == [("system:capture_1", "zynmixer_chan:input_03a"), ("system:capture_1", "zynmixer_chan:input_03b")], fehlend
with tempfile.TemporaryDirectory() as d:
    A.protokoll(d, "Test", A.bild(b, jc))
    t = open(os.path.join(d, A.LOG_NAME)).read()
    assert "Buchse system:capture_1" in t and "Handpan" in t, t
print("audio_weg_test: ok")
