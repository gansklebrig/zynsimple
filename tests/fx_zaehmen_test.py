# -*- coding: utf-8 -*-
"""Hall/Echo werden zahm eingesetzt: Effekt-Anteil ≤ 35 %, Rückkopplung ≤ 45 %, trocken ≤ 80 % (dB: ≤ −6 / 0 dB)."""
import os
import sys
import types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from zynsimple import extras as X  # noqa: E402


def z(sym, name, lo, hi, v, unit=""):
    o = types.SimpleNamespace(symbol=sym, name=name, short_name=name, value_min=lo, value_max=hi, value=v, unit=unit,
                              is_toggle=False, is_integer=False)
    o.set_value = lambda w, o=o: setattr(o, "value", w)
    return o


hall = types.SimpleNamespace(controllers_dict={
    "dry_level": z("dry_level", "Dry Level", 0, 100, 100),
    "late_level": z("late_level", "Late Level", 0, 100, 80),
    "early_level": z("early_level", "Early Level", 0, 100, 10),
    "size": z("size", "Size", 10, 60, 40),
    "decay": z("decay", "Decay", 0.1, 10, 2.0),
})
g = X.fx_zaehmen(hall)
c = hall.controllers_dict
assert c["dry_level"].value == 80 and c["late_level"].value == 35 and c["early_level"].value == 10, g
assert c["size"].value == 40 and c["decay"].value == 2.0, "Größe/Nachhall bleiben"
gv = types.SimpleNamespace(controllers_dict={"tail": z("tail", "Tail level (dB)", -70, 0, -3, "dB"),
                                             "dry": z("dry", "Dry signal level (dB)", -70, 0, 0, "dB")})
X.fx_zaehmen(gv)
assert gv.controllers_dict["tail"].value == -6 and gv.controllers_dict["dry"].value == 0
dl = types.SimpleNamespace(controllers_dict={"fb": z("fb", "Feedback", 0, 1, 0.9), "mix": z("mix", "Mix", 0, 1, 0.2)})
X.fx_zaehmen(dl)
assert abs(dl.controllers_dict["fb"].value - 0.45) < 1e-9 and dl.controllers_dict["mix"].value == 0.2, "nur senken"
assert X.ist_raum_fx("JV/Dragonfly Hall Reverb") and X.ist_raum_fx("JV/Bollie Delay") and not X.ist_raum_fx("JV/Calf Compressor")
# Delay im Takt: neue Delays sofort im Tempo, Tempo von der MIDI-Clock (TR-8S) vor dem Zynthian-Tempo
import time  # noqa: E402
ex = X.Extras.__new__(X.Extras)
ex.lock = __import__("threading").RLock()
ex.state = {"sync": {}, "foot": []}
ex._save = lambda: None
ex.settings = {}
geraete = types.SimpleNamespace(stat={"TR-8S": {"takt": time.time(), "bpm": 120.0}})
ex.b = types.SimpleNamespace(geraete=geraete, sm=types.SimpleNamespace(zynseq=types.SimpleNamespace(get_tempo=lambda: 90.0)))
assert ex.tempo() == 120.0, ex.tempo()
geraete.stat["TR-8S"]["takt"] = time.time() - 10
assert ex.tempo() == 90.0, "ohne Clock: Zynthian-Tempo"
geraete.stat["TR-8S"]["takt"] = time.time()
bol = types.SimpleNamespace(id=7, eng_code="BD", name="Bollie Delay", controllers_dict={
    "time": z("time", "Delay Time", 1, 2000, 300, "ms"), "fb": z("fb", "Feedback", 0, 1, 0.3)})
ex.fx_kind = lambda p_: "delay"
ex._neu_im_takt(bol)
assert ex.state["sync"].get("7") == "1/8." and abs(bol.controllers_dict["time"].value - 375.0) < 0.5, bol.controllers_dict["time"].value
ex.settings["delay_im_takt"] = ""
bol2 = types.SimpleNamespace(id=8, controllers_dict={"time": z("time", "Delay Time", 1, 2000, 300, "ms")})
ex._neu_im_takt(bol2)
assert "8" not in ex.state["sync"] and bol2.controllers_dict["time"].value == 300, "aus = frei lassen"
print("fx_zaehmen_test: ok")
