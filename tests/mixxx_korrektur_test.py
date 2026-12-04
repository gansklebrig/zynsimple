#!/usr/bin/env python3
"""Mixxx 2.6 mit unseren Korrekturen (dj/mixxx_korrektur.py, dj-einrichten.keylock_sicher):
erkennt ein Paket ohne Korrektur, wartet, solange GitHub noch baut, das DJ-Pult offen ist oder gespielt wird, lädt sonst
(hier: nachgestelltes Holen-Skript) – und stellt das Tempo-Halten bis dahin auf SoundTouch und danach zurück."""
import importlib.util
import os
import re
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

os.environ["ZS_MIXXX"] = PREFIX + "/bin/mixxx"
with open(os.path.join(PREFIX, "stand.txt"), "w") as f:
    f.write("korrektur=1\n")                                       # 01 drin, neuere Korrektur fehlt noch
data = {"[App]": {"keylock_engine": "2"}}
de.keylock_sicher(data)
pruef("Korrektur 01 drin (nur 02 fehlt): Keylock bleibt RubberBand", data["[App]"]["keylock_engine"] == "2"
      and not os.path.exists(de.KEYLOCK_MERK))
os.environ["ZS_MIXXX"] = "mixxx"

# ---- Korrektur 02: Filter über der halben Abtastrate, fidlib ohne exit() ----
KORR = os.path.join(HIER, "dj", "mixxx", "korrekturen")
patches = sorted(p for p in os.listdir(KORR) if p.endswith(".patch"))
pruef("STAND = Zahl der Korrekturen", soll == len(patches) and soll >= 2)
p02 = [p for p in patches if p.startswith("02-")]
pruef("Korrektur 02 vorhanden", len(p02) == 1)
text = open(os.path.join(KORR, p02[0]), encoding="utf-8").read() if p02 else ""
neu = [z[1:] for z in text.splitlines() if z.startswith("+") and not z.startswith("+++")]
weg = [z[1:] for z in text.splitlines() if z.startswith("-") and not z.startswith("---")]
code_neu = [z.split("//")[0] for z in neu]
pruef("02 ändert fidlib.c und enginefilteriir.h",
      "+++ b/lib/fidlib/fidlib.c" in text and "+++ b/src/engine/filters/enginefilteriir.h" in text)
pruef("02: Ecken werden unter 0,49·Rate geklemmt", any("sampleRate * 0.49" in z for z in code_neu)
      and sum("engineFilterIIRClampFrequency(sampleRate" in z for z in code_neu) >= 5)
pruef("02: fidlib error() ruft kein exit() mehr", any(z.strip() == "exit(1);" for z in weg)
      and not any(re.search(r"\bexit\s*\(", z) for z in code_neu) and any("longjmp(" in z for z in code_neu))
pruef("02: fid_design/fid_design_coef fangen Fehler ab", sum("setjmp(sprung)" in z for z in code_neu) == 2)
pruef("02: alter Filter bleibt bei Fehler (Prüfung fast-math-fest)",
      any("util_isfinite(coef[i])" in z for z in code_neu) and not any("std::isfinite" in z for z in code_neu))
# Mit Mixxx-Quelle (z. B. ZS_MIXXX_QUELLE=/tmp/mixxx, sauberer Zweig 2.6): spielen sich alle Korrekturen ein?
quelle = os.environ.get("ZS_MIXXX_QUELLE")
if quelle and os.path.isdir(os.path.join(quelle, ".git")):
    import shutil
    import subprocess
    kopie = os.path.join(T, "quelle")
    subprocess.run(["git", "-C", quelle, "worktree", "add", "-f", "--detach", kopie, "HEAD"], capture_output=True)
    ok = os.path.isdir(kopie) and all(
        subprocess.run(["git", "-C", kopie, "apply", os.path.join(KORR, p)], capture_output=True).returncode == 0
        for p in patches)
    pruef("alle Korrekturen spielen sich auf die Mixxx-Quelle ein", ok)
    subprocess.run(["git", "-C", quelle, "worktree", "remove", "--force", kopie], capture_output=True)
    shutil.rmtree(kopie, ignore_errors=True)
else:
    print("(ohne Mixxx-Quelle: Einspielen nicht geprüft – ZS_MIXXX_QUELLE setzen)")

# ---- Abtastrate in soundconfig.xml (dj-einrichten.soundconfig_rate_pruefen) ----
SC = os.path.join(T, "soundconfig.xml")
LOG = os.path.join(T, "mixxx.log")


def sc(rate, geraet="hw:2,0"):
    with open(SC, "w", encoding="utf-8") as f:
        f.write('<!DOCTYPE SoundManagerConfig>\n<SoundManagerConfig api="ALSA" samplerate="%s" latency="5" '
                'sync_buffers="2" deck_count="4" force_network_clock="0">\n <SoundDevice name="%s" '
                'portAudioIndex="3">\n  <output type="Main" index="0" channel="0" channel_count="2"/>\n'
                ' </SoundDevice>\n</SoundManagerConfig>\n' % (rate, geraet))


def mlog(verlangt, ist):
    with open(LOG, "w", encoding="utf-8") as f:
        f.write(f"Debug [Main] Requested sample rate:  {verlangt} Hz Hz and buffer size: 23.22 ms\n"
                f"Debug [Main]    Actual sample rate:  {ist} Hz Hz, latency: 24 ms\n")


def rate_in_datei():
    return re.search(r'samplerate="([^"]*)"', open(SC, encoding="utf-8").read()).group(1)


sc(44100)
mlog(44100, 42666)
vorher = open(SC, encoding="utf-8").read()
pruef("44100 verlangt, 42666 bekommen → 48000", de.soundconfig_rate_pruefen(SC, LOG) == 48000 and rate_in_datei() == "48000")
nachher = open(SC, encoding="utf-8").read()
pruef("nur die Rate geändert, Gerät und Rest bleiben", nachher == vorher.replace('samplerate="44100"', 'samplerate="48000"'))
pruef("zweiter Lauf ändert nichts mehr", de.soundconfig_rate_pruefen(SC, LOG) is None and rate_in_datei() == "48000")
sc(44100)
mlog(44100, 44100)
pruef("44100 läuft genau → bleibt", de.soundconfig_rate_pruefen(SC, LOG) is None and rate_in_datei() == "44100")
os.remove(LOG)
pruef("ohne Protokoll: Standardrate bleibt", de.soundconfig_rate_pruefen(SC, LOG) is None and rate_in_datei() == "44100")
sc(42666)
pruef("krumme Rate eingetragen → 48000", de.soundconfig_rate_pruefen(SC, LOG) == 48000 and rate_in_datei() == "48000")
sc(48000)
mlog(48000, 47999)
pruef("48000 eingetragen → nie angefasst", de.soundconfig_rate_pruefen(SC, LOG) is None and rate_in_datei() == "48000")
pruef("keine soundconfig.xml → nichts", de.soundconfig_rate_pruefen(os.path.join(T, "fehlt.xml"), LOG) is None)

print("Mixxx-Korrektur-Test: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
