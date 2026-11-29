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
pruef("bewusst gewählt (Tekk-Maschine) bleibt", z.load_settings()["start_modus"] == "tekk")
settings.save(s, {"start_modus": "zynthian"})
pruef("bewusst gewählt (Mischpult) bleibt", z.load_settings()["start_modus"] == "zynthian")
pruef("„zuletzt offen“ ist wählbar", "letztes" in [c[0] for c in settings.choices_of("start_modus")])
notfall = os.path.join(HIER, "dj", "zynsimple-notfall")
pruef("Notausgang-Skript da und ausführbar", os.access(notfall, os.X_OK))
pruef("Notausgang-Skript: Syntax", subprocess.call(["bash", "-n", notfall]) == 0)
with open(os.path.join(HIER, "dj", "dj-helfer.py"), encoding="utf-8") as f:
    pruef("DJ-Pult: BACK 10 s ruft den Notausgang", "notausgang(\"dj\"" in f.read())
print("Start-Test:", "alles gut" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
