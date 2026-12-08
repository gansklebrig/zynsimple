# -*- coding: utf-8 -*-
"""Leerer Eingang wird automatisch abgeschaltet (zynsimple/eingang_auto.py).

8.12.2026: Rauschen hörte erst auf, als „Eingang öffnen“ angetippt wurde, während die Handpan spielte (Eingang 2 hörte
ohne Instrument mit). Jetzt geschieht das von selbst: spielt die Handpan (MIDI-Töne), misst das Mischpult kurz an den
Buchsen; hat ein Eingang klaren Ton und der andere nur Rauschen, hört die Spur nur noch auf den Eingang mit Ton.
Nie ohne Beweis: erst nach mehreren gespielten Tönen, nie wenn nichts ankommt, nie etwas hinzufügen, einmal je Start."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from zynsimple import eingang_auto as EA  # noqa: E402

fehler = []


def pruef(text, ok, info=""):
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"))
    if not ok:
        fehler.append(text)


class Chain:
    def __init__(self, cid, name, ins):
        self.chain_id, self.name, self.audio_in = cid, name, ins


class Tracks:
    def __init__(self, b):
        self.b, self.gesetzt = b, []

    def set_inputs(self, cid, ins):
        self.gesetzt.append((cid, list(ins)))
        for c in self.b.ketten:
            if c.chain_id == cid:
                c.audio_in = list(ins)


class Bruecke:
    def __init__(self, ins=(1, 2)):
        self.ketten = [Chain(0, "Haupt", []), Chain(3, "Handpan", list(ins)), Chain(5, "Klangteppich", [])]
        self.tracks = Tracks(self)

    def _chains(self):
        return self.ketten

    def _kind(self, c):
        return "audio"

    def _name(self, c):
        return c.name

    def _ctrl(self, c, n):
        return None


class Messer:
    def __init__(self, werte):
        self.werte, self.angestossen = werte, 0

    def anstossen(self):
        self.angestossen += 1

    def pegel(self):
        return list(self.werte)


def spielen(a, n, abstand=0.05):
    for _ in range(n):
        a.ton()
        time.sleep(abstand)


def warten(a, s=3.0):
    ende = time.monotonic() + s
    while time.monotonic() < ende and a.laeuft():
        time.sleep(0.02)


EA.MESS_TAKT_S = 0.01
EA.RUHE_ENDE_S = 0.3

# 1. Kabel nur in Eingang 1, Eingang 2 rauscht → Spur hört nur noch auf 1, Hinweis
b = Bruecke()
hinweise = []
a = EA.EingangAuto(b, {}, messer=lambda: Messer([-20.0, -62.0]), melden=hinweise.append)
spielen(a, 2)
warten(a)
pruef("zwei Töne reichen nicht als Beweis", b.tracks.gesetzt == [] and not a.fertig, b.tracks.gesetzt)
spielen(a, 4)
warten(a)
pruef("nach mehreren Tönen: Spur hört nur noch auf Eingang 1", b.tracks.gesetzt == [(3, [1])], b.tracks.gesetzt)
pruef("Hinweis im Bild", hinweise and "Eingang 2" in hinweise[-1] and "Eingang 1" in hinweise[-1], hinweise)
pruef("danach Ruhe (einmal je Start)", a.fertig)
spielen(a, 5)
warten(a)
pruef("kein zweites Mal", len(b.tracks.gesetzt) == 1)

# 2. beide Eingänge haben Ton (Stereo) → nichts ändern
b = Bruecke()
a = EA.EingangAuto(b, {}, messer=lambda: Messer([-20.0, -24.0]), melden=lambda t: None)
spielen(a, 6)
warten(a)
pruef("Stereo: beide Eingänge mit Ton bleiben", b.tracks.gesetzt == [] and a.fertig)

# 3. nichts kommt an (kein Audiokabel) → nichts ändern
b = Bruecke()
a = EA.EingangAuto(b, {}, messer=lambda: Messer([-75.0, -80.0]), melden=lambda t: None)
spielen(a, 6)
warten(a)
pruef("kein Ton an der Buchse: nichts geändert", b.tracks.gesetzt == [])

# 4. Ton nur an einem Eingang, auf den die Spur gar nicht hört → nichts hinzufügen (das macht „Eingang öffnen“ von Hand)
b = Bruecke(ins=(2,))
a = EA.EingangAuto(b, {}, messer=lambda: Messer([-20.0, -62.0]), melden=lambda t: None)
spielen(a, 6)
warten(a)
pruef("fügt nie einen Eingang hinzu", b.tracks.gesetzt == [])

# 5. abgeschaltet in den Einstellungen
b = Bruecke()
a = EA.EingangAuto(b, {"eingang_auto": False}, messer=lambda: Messer([-20.0, -62.0]), melden=lambda t: None)
spielen(a, 6)
warten(a)
pruef("Einstellung aus: nichts geändert", b.tracks.gesetzt == [])

# 6. ton() kehrt sofort zurück (läuft im MIDI-Faden)
b = Bruecke()
a = EA.EingangAuto(b, {}, messer=lambda: Messer([-20.0, -62.0]), melden=lambda t: None)
ab = time.perf_counter()
for _ in range(200):
    a.ton()
pruef("ton() kostet fast nichts (%.2f ms für 200)" % ((time.perf_counter() - ab) * 1000), time.perf_counter() - ab < 0.05)
warten(a)

# 7. Messer geht nicht (kein JACK) → nichts, kein Fehler
b = Bruecke()
a = EA.EingangAuto(b, {}, messer=lambda: Messer([]), melden=lambda t: None)
spielen(a, 6)
warten(a)
pruef("Messer ohne Werte: nichts geändert, kein Absturz", b.tracks.gesetzt == [])

if fehler:
    print(f"eingang_auto_test: {len(fehler)} Fehler")
    sys.exit(1)
print("eingang_auto_test: ok")
