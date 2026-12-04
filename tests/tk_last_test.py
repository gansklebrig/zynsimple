#!/usr/bin/env python3
"""Tk-Last im Mischpult: update_dynamic (alle 80 ms) schickt nur noch Änderungen an Tcl/X.

Nacht-Dauertest 2026-12-04: kurze Hänger (1,6–2,5 s) mitten in Tcl/Tk („mainloop“, einmal update_dynamic), Xorg im
Mischpult dauerhaft ~12 % CPU. update_dynamic setzte bei 8 Kanälen jedes Mal ~120 coords/itemconfig, auch wenn sich
nichts bewegte – jede davon lässt Tk den Bereich neu zeichnen. Gemessen wird hier die Zahl der Tk-Aufrufe je Takt.

Aufruf (im Repo): python3 tests/tk_last_test.py   → Rückgabe 1, wenn etwas schiefging"""
import os
import sys
import types

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
sys.path[:0] = [REPO, os.path.join(HIER, "stub"), HIER]
from zynsimple.mischer import MischerBaustein  # noqa: E402
from canvas_attrappe import C  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok or not info else f"  ({info})"))
    fehler += 0 if ok else 1


class Zaehl(C):
    def __init__(s, *a):
        super().__init__(*a)
        s.aufrufe = 0

    def coords(s, *a):
        s.aufrufe += 1
        return super().coords(*a)

    def itemconfig(s, *a, **k):
        s.aufrufe += 1
        return super().itemconfig(*a, **k)

    def tag_raise(s, *a):
        s.aufrufe += 1
        return super().tag_raise(*a)


class Mischer(MischerBaustein):
    pass


def aufbauen(n=8):
    m = Mischer()
    cv = Zaehl(800, 480)
    m.canvas, m.clip_t, m.drag, m.warn, m.live_items = cv, {}, None, None, []
    m.data = {"sys": {}}
    m._paint_sys = lambda: None
    m._warn = lambda t: None
    m._sel_chain = lambda: None
    m.warn_items = [cv.create_rectangle(0, 0, 1, 1), cv.create_text(0, 0, text="")]
    m.strips, m.items = [], {}
    for i in range(n):
        m.strips.append({"id": i, "kind": "synth" if i else "main", "name": f"K{i}", "level": 0.7, "mute": False,
                         "gain": None, "meter": [-30.0, -31.0, -20.0, -21.0]})
        it = {"fader": (10 + i * 90, 100, 40 + i * 90, 400)}
        for k in ("fill", "glow", "cap", "val", "name", "meterA_bar", "meterA_hold", "meterB_bar", "meterB_hold"):
            it[k] = cv.create_rectangle(0, 0, 1, 1)
        it["meterA"] = (50 + i * 90, 100, 55 + i * 90, 400)
        it["meterB"] = (57 + i * 90, 100, 62 + i * 90, 400)
        m.items[i] = it
    return m, cv


m, cv = aufbauen()
m.update_dynamic()
erst = cv.aufrufe
cv.aufrufe = 0
for _ in range(25):                                     # 2 s Stillstand (25 Takte à 80 ms)
    m.update_dynamic()
pruef(f"erster Takt zeichnet alles ({erst} Aufrufe)", erst >= 8 * 12, erst)
pruef(f"Stillstand: 25 Takte ohne Änderung → keine Tk-Aufrufe (vorher ~{erst * 25})", cv.aufrufe == 0, cv.aufrufe)
m.strips[3]["level"] = 0.4
m.update_dynamic()
pruef("ein Fader bewegt: nur dessen Elemente (≤ 4 Aufrufe)", 1 <= cv.aufrufe <= 4, cv.aufrufe)
cv.aufrufe = 0
for s in m.strips:
    s["meter"] = [-30.04, -31.02, -20.0, -21.0]         # Schwankung unter einem Bildpunkt
m.update_dynamic()
pruef("Pegel schwankt unter einem Bildpunkt: nichts neu", cv.aufrufe == 0, cv.aufrufe)
m.strips[2]["mute"] = True
cv.aufrufe = 0
m.update_dynamic()
pruef("Stumm geschaltet: genau eine Farbe neu", cv.aufrufe == 1, cv.aufrufe)
# nach dem Neuzeichnen (neue Elemente) wird wieder alles gesetzt
m._dyn_vergessen()
cv.aufrufe = 0
m.update_dynamic()
pruef("nach dem Neuzeichnen: alles wieder gesetzt", cv.aufrufe == erst, (cv.aufrufe, erst))
m.warn = {"t": __import__("time").monotonic(), "text": "Hinweis"}
cv.aufrufe = 0
m.update_dynamic()
pruef("Warnung erscheint: sichtbar geschaltet und nach oben geholt", cv.aufrufe >= 4)
for _ in range(80):
    m._dyn("coords", object(), 1, 2, 3, 4)
pruef("Merker bleibt begrenzt", len(m._dyn_merker) < 5000)

print("\nTk-Last-Test:", "alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
