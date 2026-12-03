#!/usr/bin/env python3
"""Mixxx 2.6 mit unseren Korrekturen (dj/mixxx_korrektur.py, dj-einrichten.keylock_sicher):
erkennt ein Paket ohne Korrektur, wartet, solange GitHub noch baut, das DJ-Pult offen ist oder gespielt wird, lädt sonst
(hier: nachgestelltes Holen-Skript) – und stellt das Tempo-Halten bis dahin auf SoundTouch und danach zurück."""
import importlib.util
import os
import sys
import tempfile
import time

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp()
PREFIX = os.path.join(T, "opt", "mixxx-2.6")
REL = os.path.join(T, "release")
os.makedirs(os.path.join(PREFIX, "bin"))
os.makedirs(REL)
open(os.path.join(PREFIX, "bin", "mixxx"), "w").close()
os.environ.update(ZS_M26_PREFIX=PREFIX, ZS_M26_URL="file://" + REL, ZS_AUFTRITT=os.path.join(T, "auftritt"),
                  ZS_SPIELT=os.path.join(T, "spielt"), ZS_M26_SPERRE=os.path.join(T, "sperre"),
                  ZS_M26_KORR_STATUS=os.path.join(T, "status.json"), HOME=os.path.join(T, "dj"))
sys.path.insert(0, os.path.join(HIER, "dj"))
import mixxx_korrektur as mk  # noqa: E402

fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


soll = mk.soll()
pruef("Soll-Stand kommt aus dj/mixxx/korrekturen/STAND", soll >= 1)
with open(os.path.join(PREFIX, "stand.txt"), "w") as f:
    f.write("mixxx=abc\nsystem=trixie arm64\n")                  # altes Paket: ohne „korrektur=“
pruef("altes Paket ohne Korrektur erkannt", mk.installiert() == 0 and mk.noetig())

mk._dienst_aktiv = lambda name: False
# GitHub baut noch (Release hat den alten Stand)
with open(os.path.join(REL, "stand.txt"), "w") as f:
    f.write("system=trixie arm64\n")
pruef("Paket bei GitHub noch nicht fertig → warten", mk.einmal() == "wartet: Paket wird noch gebaut")

# DJ-Pult offen / es wird gespielt / Auftritt → warten, nichts laden
mk._dienst_aktiv = lambda name: name == "zynsimple-dj"
pruef("DJ-Pult offen → warten", mk.einmal() == "wartet: DJ-Pult ist offen")
mk._dienst_aktiv = lambda name: False
open(os.environ["ZS_SPIELT"], "w").close()
pruef("es wird gespielt → warten", mk.einmal().startswith("wartet: es wird gerade gespielt"))
os.utime(os.environ["ZS_SPIELT"], (time.time() - 600, time.time() - 600))
open(os.environ["ZS_AUFTRITT"], "w").close()
pruef("Auftritts-Modus → warten", mk.einmal() == "wartet: Auftritts-Modus ist an")
os.remove(os.environ["ZS_AUFTRITT"])

# fertig gebaut → das Holen-Skript läuft (nachgestellt: schreibt den neuen Stand)
with open(os.path.join(REL, "stand.txt"), "w") as f:
    f.write(f"system=trixie arm64\nkorrektur={soll}\n")
aufrufe = []
echt_call = mk.subprocess.call


def holen(befehl, **k):
    aufrufe.append(befehl)
    with open(os.path.join(PREFIX, "stand.txt"), "w") as f:
        f.write(f"mixxx=def\nkorrektur={soll}\n")
    return 0


mk.subprocess.call = holen
pruef("fertig gebaut → wird eingebaut", mk.einmal() == "eingebaut" and aufrufe and aufrufe[0][-1].endswith("mixxx26-holen.sh"))
mk.subprocess.call = echt_call
pruef("danach aktuell, nichts mehr zu tun", not mk.noetig() and mk.einmal() == "aktuell")
st = mk.status()
pruef("Status für die Zentrale", st["installiert"] == soll and st["soll"] == soll and st["stand"] == "aktuell")

# ohne Mixxx 2.6 gibt es nichts zu korrigieren
os.remove(os.path.join(PREFIX, "bin", "mixxx"))
pruef("ohne Mixxx 2.6: nichts nötig", mk.installiert() is None and not mk.noetig())
open(os.path.join(PREFIX, "bin", "mixxx"), "w").close()

# ---- dj-einrichten: Keylock bis zur Korrektur auf SoundTouch, danach zurück ----
os.makedirs(os.environ["HOME"], exist_ok=True)
spec = importlib.util.spec_from_file_location("dj_einrichten", os.path.join(HIER, "dj", "dj-einrichten.py"))
de = importlib.util.module_from_spec(spec)
spec.loader.exec_module(de)
de.KEYLOCK_MERK = os.path.join(T, "keylock-vorher")
os.environ["ZS_MIXXX"] = PREFIX + "/bin/mixxx"
with open(os.path.join(PREFIX, "stand.txt"), "w") as f:
    f.write("mixxx=abc\n")                                        # wieder ohne Korrektur
data = {"[App]": {"keylock_engine": "2"}}
de.keylock_sicher(data)
pruef("ohne Korrektur: SoundTouch (0), vorige Wahl gemerkt", data["[App]"]["keylock_engine"] == "0"
      and open(de.KEYLOCK_MERK).read() == "2")
de.keylock_sicher(data)
pruef("zweimal einrichten überschreibt die gemerkte Wahl nicht", open(de.KEYLOCK_MERK).read() == "2")
with open(os.path.join(PREFIX, "stand.txt"), "w") as f:
    f.write(f"korrektur={soll}\n")
de.keylock_sicher(data)
pruef("mit Korrektur: wieder wie vorher, Merkdatei weg", data["[App]"]["keylock_engine"] == "2" and not os.path.exists(de.KEYLOCK_MERK))
os.environ["ZS_MIXXX"] = "mixxx"
with open(os.path.join(PREFIX, "stand.txt"), "w") as f:
    f.write("mixxx=abc\n")
data = {"[App]": {}}
de.keylock_sicher(data)
pruef("normales Mixxx (ohne Stems): Keylock bleibt, wie er ist", "keylock_engine" not in data["[App]"])

print("Mixxx-Korrektur-Test: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
