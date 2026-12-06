#!/usr/bin/env python3
"""Bild bleibt an: das Ruhebild verschwindet nie von selbst.

Am Gerät (6.12.2026, Hänger-Berichte 12:31/12:49): das Energiesparen des Zynthian („Power Save“, Standard 10 min) rief
`powersave_control.sh on` – Bildschirm per DPMS aus, Hintergrundlicht aus, Prozessor auf Sparflamme. Geprüft wird:
  1. Standard „Bild aus nach: nie“; ZynSimple stellt Zynthians Energiesparen sofort und dauerhaft auf 0 und beendet
     ein gerade laufendes Energiesparen; mit gewählter Zeit wird genau diese gesetzt und die Marke für die Wache gelegt.
  2. Jede X-Sitzung (Mischpult über ZynSimple, DJ-Pult) schaltet Bildschirmschoner und DPMS aus.
  3. Kein Programmteil schaltet das Bild selbst ab (kein „dpms force off“, kein „xset s on“, kein bl_power=1 …).
Aufruf (im Repo): python3 tests/bild_an_test.py   → Rückgabe 1, wenn etwas schiefging"""
import os
import re
import sys
import tempfile

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
sys.path[:0] = [REPO, os.path.join(HIER, "stub")]
from zynsimple import bild_an, DEFAULTS, settings as einst  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"))
    fehler += 0 if ok else 1


class Cfg:
    power_save_secs = 600


class SM:
    def __init__(self, an):
        self.power_save_mode = an
        self.aufrufe = []

    def set_power_save_mode(self, psm=True):
        self.aufrufe.append(psm)
        self.power_save_mode = psm


# 1. Standard und Zynthian-Energiesparen
pruef("Standard: Bild aus nach „nie“", DEFAULTS.get("bild_aus_min") == 0, DEFAULTS.get("bild_aus_min"))
pruef("Einstellung steht in der Liste", any(k == "bild_aus_min" for k, *_ in einst.SPEC))
pruef("unbekannter Wert zählt als „nie“", bild_an.minuten({"bild_aus_min": 7}) == 0 and bild_an.minuten({}) == 0)

cfg, sm, gespeichert, umg = Cfg(), SM(True), [], {"ZYNTHIAN_UI_POWER_SAVE_MINUTES": "10"}
g = bild_an.zynthian_einstellen(0, cfg, sm, gespeichert.append, umg)
pruef("Energiesparen sofort aus (power_save_secs = 0)", cfg.power_save_secs == 0, cfg.power_save_secs)
pruef("laufendes Energiesparen wird beendet (Bild, Licht, Prozessor wieder an)", sm.aufrufe == [False], sm.aufrufe)
pruef("dauerhaft gespeichert: ZYNTHIAN_UI_POWER_SAVE_MINUTES = 0",
      gespeichert == [{"ZYNTHIAN_UI_POWER_SAVE_MINUTES": "0"}], gespeichert)
g2 = bild_an.zynthian_einstellen(0, cfg, SM(False), gespeichert.append, umg)
pruef("zweiter Start ändert nichts mehr", g2 == [] and len(gespeichert) == 1, g2)

cfg, sm, gespeichert = Cfg(), SM(False), []
bild_an.zynthian_einstellen(30, cfg, sm, gespeichert.append, {})
pruef("gewählt 30 min: Zynthian spart nach 30 min", cfg.power_save_secs == 1800 and
      gespeichert == [{"ZYNTHIAN_UI_POWER_SAVE_MINUTES": "30"}] and sm.aufrufe == [], (cfg.power_save_secs, gespeichert))

with tempfile.TemporaryDirectory() as d:
    m = os.path.join(d, ".bild-darf-aus")
    bild_an.marke_setzen(30, m)
    pruef("Marke für die Wache bei gewählter Zeit", open(m).read().strip() == "30")
    bild_an.marke_setzen(0, m)
    pruef("Marke weg bei „nie“", not os.path.exists(m))

pruef("xset-Befehl: Schoner und DPMS aus", bild_an.XSET_AUS == ["xset", "s", "off", "-dpms", "s", "noblank"])

# 2. Sitzungs-Skripte
for f in ("dj/dj-sitzung.sh",):
    txt = open(os.path.join(REPO, f), encoding="utf-8").read()
    pruef(f"{f} setzt „xset s off -dpms s noblank“", "xset s off -dpms s noblank" in txt)
    pruef(f"{f} schaltet das Hintergrundlicht an", re.search(r"echo 0 > \"\$b\"", txt) is not None)
txt = open(os.path.join(REPO, "zynsimple/__init__.py"), encoding="utf-8").read()
pruef("Mischpult-Start ruft bild_an.anwenden", "bild_an.anwenden(zyngui, settings)" in txt)

# 3. Niemand schaltet das Bild selbst ab
VERBOTEN = [r"dpms\s+force\s+(off|standby|suspend)", r"xset\s+s\s+on\b", r"xset\s+s\s+blank", r"xset\s+s\s+[1-9]",
            r"echo\s+1\s*>\s*\S*bl_power", r"powersave_control\.sh\s+on", r"consoleblank=[1-9]",
            r"IdleAction=(?!ignore)", r"vcgencmd\s+display_power\s+0"]
funde = []
for wurzel, ordner, dateien in os.walk(REPO):
    ordner[:] = [o for o in ordner if o not in (".git", "tests", "node_modules")]
    for n in dateien:
        if not n.endswith((".py", ".sh", ".js", ".html", ".service", ".conf")) and n not in ("zynsimple-dj", "zynsimple-notfall"):
            continue
        p = os.path.join(wurzel, n)
        try:
            zeilen = open(p, encoding="utf-8", errors="ignore").read().splitlines()
        except OSError:
            continue
        for i, z in enumerate(zeilen, 1):
            code = z.split("#", 1)[0] if n.endswith((".sh", ".py", ".service", ".conf")) else z
            for v in VERBOTEN:
                if re.search(v, code):
                    funde.append(f"{os.path.relpath(p, REPO)}:{i}: {z.strip()[:90]}")
pruef("kein Programmteil schaltet das Bild ab", not funde, "; ".join(funde[:5]))

print("Bild-an-Test: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
