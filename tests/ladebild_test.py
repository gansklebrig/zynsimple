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

# ---- verwaiste Umbau-Merker (07.12.: Effekt/Spur – Zynthian ließ „remove_processor“ nach einer Ausnahme stehen) ----
import threading  # noqa: E402

beendet = []


class SM:
    def __init__(self, b):
        self.busy = set(b)

    def end_busy(self, k):
        beendet.append(k)
        self.busy.discard(k)

    def is_busy(self):
        return bool(self.busy)


z2 = types.SimpleNamespace(state_manager=SM({"remove_processor"}), current_screen="loading")
st2 = {}
leer = {}                                          # keine Fäden im Umbau-Code
assert L.verwaist(z2, 0.0, st2, leer) == [], "erst beobachten"
assert L.verwaist(z2, 3.0, st2, leer) == [], "noch keine 4 s"
assert L.verwaist(z2, 4.5, st2, leer) == ["remove_processor"], "seit 4 s niemand im Umbau: verwaist"
with tempfile.TemporaryDirectory() as d:
    L.merker_aufraeumen(z2, d, st2, ["remove_processor"])
    assert beendet == ["remove_processor"] and not z2.state_manager.is_busy()
    assert "remove_processor" in open(os.path.join(d, L.LOG_NAME)).read()

# ein Faden steckt wirklich noch im Umbau → nie anfassen
z3 = types.SimpleNamespace(state_manager=SM({"add_processor", "zynsimple_fx"}))
st3 = {}
code = compile("def add_processor(ev):\n    ev.wait(5)\n", "/zynthian/zynthian-ui/zyngine/zynthian_chain_manager.py", "exec")
ns = {}
exec(code, ns)
ev = threading.Event()
th = threading.Thread(target=ns["add_processor"], args=(ev,), daemon=True)
th.start()
import time as _t  # noqa: E402
_t.sleep(0.1)
assert L.jemand_baut_um(), "Faden im Umbau-Code erkannt"
with tempfile.TemporaryDirectory() as d:
    sth = {}
    assert not L.umbau_haengt(z3, 0.0, sth, d) and not L.umbau_haengt(z3, 29.0, sth, d)
    assert L.umbau_haengt(z3, 31.0, sth, d), "nach 30 s einmal melden"
    assert not L.umbau_haengt(z3, 40.0, sth, d), "nur einmal je Fall"
    inhalt = open(os.path.join(d, L.LOG_NAME)).read()
    assert "add_processor" in inhalt and "ev.wait" in inhalt.replace("ev.wait(5)", "ev.wait") or "add_processor" in inhalt, inhalt
assert L.verwaist(z3, 0.0, st3) == [] and L.verwaist(z3, 10.0, st3) == [], "läuft noch: nie aufräumen"
ev.set()
th.join()
assert not L.jemand_baut_um()
assert L.verwaist(z3, 11.0, st3) == [] and L.verwaist(z3, 15.5, st3) == ["add_processor"], "danach verwaist (eigener Merker daneben ok)"

# Dauer-Faden einer Engine (jalv proc_poll) zählt nicht als Umbau
code2 = compile("def proc_poll_thread_task(ev):\n    ev.wait(5)\n", "/zynthian/zynthian-ui/zyngine/zynthian_engine_jalv.py", "exec")
ns2 = {}
exec(code2, ns2)
ev2 = threading.Event()
th2 = threading.Thread(target=ns2["proc_poll_thread_task"], args=(ev2,), daemon=True)
th2.start()
_t.sleep(0.1)
assert not L.jemand_baut_um(), "Engine-Dauerfaden ist kein Umbau"
ev2.set()
th2.join()

# Snapshot lädt (anderer Merker) → nie anfassen
z4 = types.SimpleNamespace(state_manager=SM({"remove_chain", "load snapshot"}))
st4 = {}
assert L.verwaist(z4, 0.0, st4, leer) == [] and L.verwaist(z4, 99.0, st4, leer) == [], "Snapshot: Finger weg"
print("ladebild_test: ok")
