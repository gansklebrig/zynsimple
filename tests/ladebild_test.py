# -*- coding: utf-8 -*-
"""Lade-Bild-Wächter: schließt das Lade-Bild nur, wenn der Zynthian seit 2 s nicht mehr beschäftigt ist."""
import os
import sys
import tempfile
import types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from zynsimple import ladebild as L  # noqa: E402

busy = {"an": True}
geschlossen = []
z = types.SimpleNamespace(current_screen="loading", busy_screen_pending=True,
                          state_manager=types.SimpleNamespace(is_busy=lambda: busy["an"]),
                          screens={"loading": types.SimpleNamespace(title="Effekt wird geladen")})
z.close_screen = lambda s: (geschlossen.append(s), setattr(z, "current_screen", "zynsimple"))
st = {"seit": None}
assert not L.pruefen(z, 0.0, st), "beschäftigt: nie schließen"
assert not L.pruefen(z, 10.0, st)
busy["an"] = False
assert not L.pruefen(z, 11.0, st) and not L.pruefen(z, 12.5, st), "erst nach 2 s Ruhe"
busy["an"] = True
assert not L.pruefen(z, 12.8, st), "wieder beschäftigt: Uhr zurück"
busy["an"] = False
assert not L.pruefen(z, 13.0, st)
assert L.pruefen(z, 15.1, st), "2 s fertig und Bild steht noch: schließen"
with tempfile.TemporaryDirectory() as d:
    L.schliessen(z, d, st)
    assert geschlossen == ["loading"] and not z.busy_screen_pending
    assert "Effekt wird geladen" in open(os.path.join(d, L.LOG_NAME)).read()
assert not L.pruefen(z, 20.0, st), "anderes Bild: nichts tun"
print("ladebild_test: ok")
