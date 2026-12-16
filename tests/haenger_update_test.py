#!/usr/bin/env python3
"""Hänger-Wächter: Was war die Lage? – Bei jedem Hänger stehen Last, freier Speicher und, ob gerade ein Update läuft,
in haenger.log; läuft eines, steht es schon in der Kopfzeile.

Grund (Fehlerbericht vom 15.12.2026): Während der Installation von 11.71 maß die Wache Last 9,99 und fiel selbst auf
46-s-Runden zurück – im haenger.log stand davon nichts, also war nicht zu belegen, ob ein Hänger zur Installation
gehörte. Die Lage liest nur Dateien (/proc/loadavg, /proc/meminfo, Update-Merker, update-install.log) – kein
Prozessstart, nichts, was im Wächter-Faden warten könnte.

Aufruf (im Repo): python3 tests/haenger_update_test.py   → Rückgabe 1, wenn etwas schiefging"""
import os
import sys
import tempfile
import time

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
TMP = tempfile.mkdtemp()
os.environ["ZS_DATEN"] = TMP
os.environ["ZS_HAENGER_LOG"] = os.path.join(TMP, "haenger.log")
os.environ["ZS_INST_MERKER"] = os.path.join(TMP, "installation")
os.environ["ZS_UPDATE_PROBE"] = os.path.join(TMP, "update-probe.json")
os.environ["ZS_UPDATE_INSTALL_LOG"] = os.path.join(TMP, "update-install.log")
os.environ["ZS_LOADAVG"] = os.path.join(TMP, "loadavg")
os.environ["ZS_MEMINFO"] = os.path.join(TMP, "meminfo")
sys.path[:0] = [REPO, os.path.join(HIER, "stub")]

from zynsimple import waechter  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok or not info else f"  ({info})"))
    fehler += 0 if ok else 1


def enthaelt(text, wo, was):
    pruef(text, was in wo, wo.strip()[:200])


# Attrappen für Last und Speicher (wie auf dem Zynthian am 15.12. um 23:34:24)
with open(os.environ["ZS_LOADAVG"], "w") as f:
    f.write("9.99 5.25 2.67 3/812 74671\n")
with open(os.environ["ZS_MEMINFO"], "w") as f:
    f.write("MemTotal:        8233984 kB\nMemFree:         1000000 kB\nMemAvailable:    7012352 kB\n")

# --- (a) kein Update: Lage steht trotzdem da -------------------------------------------------------------------
lage = waechter.Waechter.lage()
enthaelt("Lage: Last", lage, "Last 9.99 5.25 2.67")
enthaelt("Lage: freier Speicher", lage, "frei 6848 MB")
enthaelt("Lage: kein Update", lage, "kein Update")
pruef("ohne Update meldet update_laeuft nichts", waechter.update_laeuft() == "", waechter.update_laeuft())

# --- (b) Installation läuft (Merker von install.sh, dazu der letzte Schritt) ------------------------------------
with open(os.environ["ZS_UPDATE_INSTALL_LOG"], "w") as f:
    f.write("== ZynSimple wird installiert ==\nSCHRITT 4/6 Hänge ZynSimple in die Oberfläche ein\n"
            "SCHRITT 5/6 Selbsttest\nSelbsttest:    OK\n")
with open(os.environ["ZS_INST_MERKER"], "w") as f:
    f.write(f"{int(time.time()) + 600} 74000 zynsimple\n")
u = waechter.update_laeuft()
enthaelt("Installation wird erkannt", u, "Installation")
enthaelt("mit dem Schritt, bei dem sie gerade ist", u, "SCHRITT 5/6 Selbsttest")
enthaelt("Lage nennt das Update", waechter.Waechter.lage(), "Update: Installation (SCHRITT 5/6 Selbsttest)")

# abgelaufener Merker (Installation ist längst vorbei) zählt nicht mehr
with open(os.environ["ZS_INST_MERKER"], "w") as f:
    f.write(f"{int(time.time()) - 5} 74000 zynsimple\n")
pruef("abgelaufener Merker gilt nicht", waechter.update_laeuft() == "", waechter.update_laeuft())
os.remove(os.environ["ZS_INST_MERKER"])

# --- (c) Probe (die ersten Minuten nach einem Update) ------------------------------------------------------------
with open(os.environ["ZS_UPDATE_PROBE"], "w") as f:
    f.write('{"neu": "11.71", "alt": "11.68"}')
enthaelt("Update-Probe wird erkannt", waechter.update_laeuft(), "Probe")

# --- (d) Kopfzeile im haenger.log nennt das Update ---------------------------------------------------------------
log = os.path.join(TMP, "haenger.log")


class TopErsatz:
    def after(self, *a, **k):
        return "after#x"

    def after_cancel(self, *a, **k):
        pass


w = waechter.Waechter(TopErsatz(), datei=log, settings={"haenger_neustart": False}, neustart_s=99)
w.haenger = {"wand": time.time(), "seit": time.monotonic(), "gemeldet": True}
w._melden(23.4)
inhalt = open(log, encoding="utf-8").read()
kopf = inhalt.splitlines()[0]
enthaelt("Kopfzeile: Hänger", kopf, "HÄNGER")
enthaelt("Kopfzeile sagt, dass ein Update lief", kopf, "Update läuft: Probe")
enthaelt("Lage steht im Eintrag", inhalt, "--- Lage:")
enthaelt("Lage: Last auch im Eintrag", inhalt, "Last 9.99")

# ohne Update bleibt die Kopfzeile wie bisher (kein Anhängsel)
os.remove(os.environ["ZS_UPDATE_PROBE"])
os.remove(log)
w.haenger = {"wand": time.time(), "seit": time.monotonic(), "gemeldet": True}
w._melden(2.2)
kopf2 = open(log, encoding="utf-8").read().splitlines()[0]
pruef("ohne Update: Kopfzeile unverändert", "Update" not in kopf2, kopf2)

# --- (e) kaputte/fehlende Dateien halten den Wächter nicht auf ---------------------------------------------------
with open(os.environ["ZS_INST_MERKER"], "w") as f:
    f.write("kein-datum hier\n")
pruef("kaputter Merker: kein Absturz", waechter.update_laeuft() == "", waechter.update_laeuft())
os.environ["ZS_LOADAVG"] = os.path.join(TMP, "gibtsnicht")
waechter.LASTDATEI = os.environ["ZS_LOADAVG"]
pruef("fehlende /proc/loadavg: Lage trotzdem eine Zeile", waechter.Waechter.lage().startswith("  --- Lage:"),
      waechter.Waechter.lage())

print("Alles in Ordnung." if not fehler else f"{fehler} Fehler.")
sys.exit(1 if fehler else 0)
