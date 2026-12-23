#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fenster-Wächter des DJ-Helfers: Größe, Tastatur-Fokus und Dialoge von Mixxx – mit nachgestellten Fenstern (ohne X)."""
import importlib.util
import os
import sys

HIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DJ = os.path.join(HIER, "dj")
sys.path[:0] = [DJ, HIER]
import x11  # noqa: E402

spec = importlib.util.spec_from_file_location("dj_helfer", os.path.join(DJ, "dj-helfer.py"))
hel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hel)
fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


def f(i, name, b, h, x=0, y=0, dialog=False, popup=False):
    return {"id": i, "name": name, "klasse": "mixxx mixxx", "x": x, "y": y, "b": b, "h": h, "dialog": dialog, "popup": popup}


class X:
    def __init__(self, *fenster, fokus=1):
        self.f, self.fo, self.getan = list(fenster), fokus, []

    def fenster(self, klasse=None):
        return self.f

    def groesse(self):
        return 800, 480

    def fokus(self):
        return self.fo

    def fokus_setzen(self, w):
        self.fo = w
        self.getan.append(("fokus", w))

    def beiseite(self, w, b, h):
        self.getan.append(("beiseite", w))
        next(f for f in self.f if f["id"] == w)["x"] = -b - 4000

    def einpassen(self, w, b, h):
        self.getan.append(("passen", w, b, h))


HAUPT = f(1, "Mixxx", 800, 480)
SPIELT = f(1, "Barradin - Letzte Asche | Mixxx", 667, 440, 20, 10)       # so heißt das Hauptfenster, während ein Titel läuft
WINZIG = [f(8, "Mixxx", 6, 110, 734, 6), f(9, "Mixxx", 6, 110, 810, 6)]
KAPUTT = f(5, "Track konnte nicht geladen werden.", 400, 88, 190, 156, dialog=True)
FRAGE = f(6, "Beenden bestätigen", 360, 120, 200, 150, dialog=True)

pruef("Hauptfenster = das größte normale, nie die winzigen Anzeigen", x11.haupt_aus(WINZIG + [HAUPT, KAPUTT])["id"] == 1)
pruef("nur winzige Fenster oder ein Dialog: kein Hauptfenster", x11.haupt_aus(WINZIG + [KAPUTT]) is None)
pruef("Dialog wird erkannt", x11.dialog_aus([HAUPT, KAPUTT] + WINZIG)["id"] == 5 and x11.dialog_aus([HAUPT] + WINZIG) is None)

x, z = X(SPIELT, *WINZIG), {}
hel.fenster_schritt(x, z, 100.0)
pruef("zu kleines Hauptfenster wird eingepasst – auch wenn es nach dem Titel heißt", ("passen", 1, 800, 480) in x.getan)
x.getan.clear()
hel.fenster_schritt(x, z, 100.3)
pruef("… höchstens alle 2 s", not x.getan)
x = X(HAUPT, *WINZIG, fokus=77)
hel.fenster_schritt(x, {}, 10.0)
pruef("Fokus auf Leiste/Menü: zurück auf Mixxx", x.getan == [("fokus", 1)])
x = X(HAUPT, *WINZIG, fokus=8)
hel.fenster_schritt(x, {}, 10.0)
pruef("Fokus schon bei Mixxx: nichts tun", x.getan == [])

tasten = []
x = X(HAUPT, KAPUTT, *WINZIG)
t = hel.fenster_schritt(x, {}, 10.0, tasten.append)
pruef("kaputter Titel: Hinweis in der Leiste, Dialog bekommt die Tastatur", "nicht laden" in (t or "") and x.fo == 5 and not tasten)
pruef("… der Hinweis kommt nur einmal", hel.fenster_schritt(x, {}, 11.0, tasten.append) is None)
hel.fenster_schritt(x, {}, 13.1, tasten.append)
pruef("… nach 3 s schließt er sich selbst", tasten == ["Return"])
hel.fenster_schritt(x, {}, 13.4, tasten.append)
pruef("… und bekommt nicht gleich die nächste Taste", tasten == ["Return"])
x.f = [HAUPT]
hel.fenster_schritt(x, {}, 14.5, tasten.append)
pruef("danach ist Mixxx wieder dran", hel._dialog["da"] is None and x.fo == 1)

tasten.clear()
x = X(HAUPT, FRAGE)
t = hel.fenster_schritt(x, {}, 20.0, tasten.append)
hel.fenster_schritt(x, {}, 60.0, tasten.append)
pruef("eine echte Frage beantwortet sich nie selbst", "Beenden bestätigen" in t and "SEL" in t and not tasten)
hel._dialog["da"] = None
x = X(f(1, "Mixxx", 800, 480), f(7, "Keine Ausgabegeräte", 500, 200, dialog=True))
hel.fenster_schritt(x, {}, 30.0, tasten.append)
hel.fenster_schritt(x, {}, 33.5, tasten.append)
x.f = [HAUPT]
pruef("keine Soundkarte: „Weiter“, und der Hinweis kommt noch einmal, wenn das Startbild weg ist",
      tasten == ["Return"] and hel.fenster_schritt(x, {}, 34.0) is None and "Soundkarte" in (hel.fenster_schritt(x, {}, 40.0) or ""))
pruef("jeder Dialog, der sich selbst beantwortet, ist auf Deutsch und Englisch da",
      all(any(w == v and k != n for n, w in hel.DIALOG_SELBST.items()) for k, v in hel.DIALOG_SELBST.items()))
hel._dialog.update(da=None, danach=None)
x, z = X(HAUPT, f(4, "Bibliothek-Scanner", 480, 180, 160, 150, dialog=True), fokus=4), {}
t = hel.fenster_schritt(x, z, 50.0)
pruef("Einlesen: Fortschritts-Fenster aus dem Bild, Mixxx behält die Tastatur, Hinweis in der Leiste",
      ("beiseite", 4) in x.getan and x.fo == 1 and "weiterspielen" in (t or "") and hel._dialog["da"] is None)
x.getan.clear()
pruef("… nur einmal", hel.fenster_schritt(x, z, 50.3) is None and not x.getan)
x.f = [HAUPT]
pruef("… und danach „eingelesen“", "eingelesen" in (hel.fenster_schritt(x, z, 51.0) or "") and hel.fenster_schritt(x, z, 52.0) is None)
print("Fenster-Wächter: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
