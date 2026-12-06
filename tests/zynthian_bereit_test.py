# -*- coding: utf-8 -*-
"""ZynSimple fasst Spuren nicht an, solange der Zynthian startet oder einen Snapshot lädt (Hänger/Invalid snapshot 06.12.)."""
import os
import sys
import time
import types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from zynsimple import core  # noqa: E402

b = core.Bridge.__new__(core.Bridge)
b.zyngui = types.SimpleNamespace(startup_done=False)
busy = {"an": False}
b.sm = types.SimpleNamespace(is_busy=lambda: busy["an"])
assert not b.zynthian_bereit(), "während des Starts bereit?"
b.zyngui.startup_done = True
assert not b.zynthian_bereit(), "direkt nach dem Start ohne Ruhezeit bereit?"
b._nicht_bereit_t = time.monotonic() - 11
assert b.zynthian_bereit()
busy["an"] = True
assert not b.zynthian_bereit(), "während Snapshot-Laden bereit?"
busy["an"] = False
b._nicht_bereit_t = time.monotonic() - 11
assert b.zynthian_bereit()

# Klangteppich: _verbinden tut nichts, solange nicht bereit
from zynsimple import klangteppich as K  # noqa: E402
kt = K.Klangteppich.__new__(K.Klangteppich) if hasattr(K, "Klangteppich") else None
if kt is not None:
    kt.b = types.SimpleNamespace(zynthian_bereit=lambda: False)
    kt._jack = lambda: (_ for _ in ()).throw(AssertionError("_verbinden lief trotz Snapshot-Laden"))
    kt._verbinden()
print("zynthian_bereit_test: ok")
