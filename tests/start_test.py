#!/usr/bin/env python3
"""Start im zuletzt offenen Programm: Standard, Umstellung alter Einstellungen, bewusste Wahl bleibt; Notausgang vorhanden."""
import json
import os
import subprocess
import sys
import tempfile

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "tests", "stub"))
import zynsimple as z            # noqa: E402
from zynsimple import settings   # noqa: E402

fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


tmp = tempfile.mkdtemp()
z.CONFIG_FILE = os.path.join(tmp, "zynsimple.json")
pruef("ohne Einstellungen: zuletzt offenes Programm", z.load_settings()["start_modus"] == "letztes")
with open(z.CONFIG_FILE, "w") as f:
    json.dump({"start_modus": "zynthian"}, f)
pruef("alte Einstellung (Mischpult) wird einmal auf „zuletzt offen“ umgestellt", z.load_settings()["start_modus"] == "letztes")
settings._config_file = lambda: z.CONFIG_FILE
s = z.load_settings()
settings.save(s, {"start_modus": "tekk"})
from zynsimple import hintergrund  # noqa: E402   gespeichert wird im Hintergrund (nie im Tk-Faden warten)
hintergrund.schreiber_warten(3)
pruef("bewusst gewählt (Tekk-Maschine) bleibt", z.load_settings()["start_modus"] == "tekk")
settings.save(s, {"start_modus": "zynthian"})
hintergrund.schreiber_warten(3)
pruef("bewusst gewählt (Mischpult) bleibt", z.load_settings()["start_modus"] == "zynthian")
# halbe/kaputte zynsimple.json (Strom weg beim Schreiben): letzte gute .bak gilt – auch beim nächsten Speichern
with open(z.CONFIG_FILE, "w") as f:
    f.write('{"start_modus": "tek')
pruef("kaputte Einstellungen → letzte gute .bak", z.load_settings()["start_modus"] == "tekk")
settings.save(s, {"strip_min_width": 165})
hintergrund.schreiber_warten(3)
with open(z.CONFIG_FILE) as f:
    gerettet = json.load(f)
pruef("Speichern über kaputter Datei baut auf der .bak auf (nicht auf {})",
      gerettet.get("start_modus") == "tekk" and gerettet.get("strip_min_width") == 165)
settings.save(s, {"start_modus": "zynthian"})
hintergrund.schreiber_warten(3)
pruef("„zuletzt offen“ ist wählbar", "letztes" in [c[0] for c in settings.choices_of("start_modus")])
notfall = os.path.join(HIER, "dj", "zynsimple-notfall")
pruef("Notausgang-Skript da und ausführbar", os.access(notfall, os.X_OK))
pruef("Notausgang-Skript: Syntax", subprocess.call(["bash", "-n", notfall]) == 0)
with open(os.path.join(HIER, "dj", "dj-helfer.py"), encoding="utf-8") as f:
    pruef("DJ-Pult: BACK 10 s ruft den Notausgang", "notausgang(\"dj\"" in f.read())
# Start im zuletzt offenen Programm: sichtbar angekündigt, antippen bricht ab, nie doppelt
import threading  # noqa: E402
z.STARTZIEL = os.path.join(tmp, "startziel")
z.STARTZIEL_OFFEN = os.path.join(tmp, "start-wartet")


class Top:
    def __init__(self):
        self.jobs = []

    def after(self, ms, fn):
        self.jobs.append((ms, fn))

    def alle(self):
        for _, fn in sorted(self.jobs, key=lambda j: j[0]):
            fn()


class Scr:
    mode = "mix"
    upd = {}

    def show_update(self, text, sub="", done=False, error=False, abbrechbar=False):
        self.mode, self.upd = "update", {"text": text, "abbrechbar": abbrechbar}


class Gui:
    def __init__(self):
        self.screens = {z.SCREEN_NAME: Scr()}


gestartet = []
z.start_dj = lambda gui: gestartet.append("dj")
echt_threading = threading.Thread


class SofortFaden:
    def __init__(self, target=None, **k):
        self.t = target

    def start(self):
        self.t()


threading.Thread = SofortFaden
# a) niemand greift ein → genau ein Start, Ankündigung war abbrechbar
z._programm_laeuft = lambda: False
gui, top = Gui(), Top()
z._start_ankuendigen(gui, top, "dj")
pruef("Ankündigung markiert „Start wartet“ (♪-Knopf bleibt weg)", os.path.exists(z.STARTZIEL_OFFEN))
top.jobs[0][1]()
pruef("Ankündigung: „Gleich: DJ-Pult“, antippen bricht ab", gui.screens[z.SCREEN_NAME].upd == {"text": "Gleich: DJ-Pult", "abbrechbar": True})
top.jobs[1][1]()
pruef("ohne Eingriff: DJ-Pult startet genau einmal", gestartet == ["dj"] and not os.path.exists(z.STARTZIEL_OFFEN))
# b) angetippt (Anzeige zu) → kein Start, Mischpult wird gemerkt
gestartet.clear()
gui, top = Gui(), Top()
z._start_ankuendigen(gui, top, "dj")
top.jobs[0][1]()
gui.screens[z.SCREEN_NAME].mode = "mix"
top.jobs[1][1]()
pruef("angetippt: kein Start, bleibt im Mischpult", gestartet == [] and open(z.STARTZIEL).read().strip() == "mischpult")
# c) inzwischen läuft schon ein Programm (z. B. über ⇄ Apps gestartet) → nicht noch einmal
z._programm_laeuft = lambda: True
gui, top = Gui(), Top()
z._start_ankuendigen(gui, top, "dj")
top.alle()
pruef("läuft schon ein Programm: kein zweiter Start", gestartet == [])
threading.Thread = echt_threading
print("Start-Test:", "alles gut" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
