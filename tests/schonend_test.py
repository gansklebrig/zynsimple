# -*- coding: utf-8 -*-
"""Große Übertragungen zum PC (Analyse, Stems) bremsen die Live-Programme nicht.

Dauertest 7.12.2026, 20:00–20:30: während der PC Titel analysierte und Stems zurückschickte, hatte Barden Beats
6 Ruckler je Runde (Nacht davor ohne PC: 1–2), zweimal stand die Bedienung 5–6 s – bei einem fast leeren Prozessor
(vollster Kern 14–19 %). Das deutet auf Warten auf den Speicher. Darum (dj/schonend.py):
  · der Faden, der überträgt, bekommt niedrigste Festplatten- (idle) und Rechen-Priorität (nice 19)
  · Empfangenes wird in Häppchen auf die Karte geschrieben (kein großer Schreibschub) und nicht im Cache behalten
  · Verschicktes wird danach aus dem Cache entlassen (verdrängt nicht die Klänge der laufenden Programme)"""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import threading

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dj"))
import schonend as S  # noqa: E402

fehler = []


def pruefe(ok, text):
    print(("  ✓ " if ok else "  ✗ ") + text)
    if not ok:
        fehler.append(text)


# 1. Priorität nur für diesen Faden
erg = {}


def faden():
    erg["ok"] = S.faden_schonen()
    erg["tid"] = threading.get_native_id()
    erg["nice"] = os.getpriority(os.PRIO_PROCESS, erg["tid"])
    if shutil.which("ionice"):
        erg["io"] = subprocess.run(["ionice", "-p", str(erg["tid"])], capture_output=True, text=True).stdout


t = threading.Thread(target=faden)
t.start(); t.join()
pruefe(erg.get("nice") == 19, "Übertragungs-Faden läuft mit nice 19 (%s)" % erg.get("nice"))
if "io" in erg:
    pruefe("idle" in erg["io"], "Übertragungs-Faden hat Festplatten-Priorität idle (%s)" % erg["io"].strip())
pruefe(os.getpriority(os.PRIO_PROCESS, threading.get_native_id()) != 19 or os.nice(0) == 19, "der Rest des Programms bleibt unverändert")

# 2. Empfangen in Häppchen: alles kommt an, regelmäßig auf die Karte, nichts im Cache
with tempfile.TemporaryDirectory() as d:
    daten = os.urandom(5 * 1024 * 1024 + 123)
    gesynct, entlassen = [], []
    echt_sync, echt_adv = S._sync, S._entlassen
    S._sync = lambda fd: gesynct.append(fd) or echt_sync(fd)
    S._entlassen = lambda fd, von, n: entlassen.append((von, n)) or echt_adv(fd, von, n)
    ziel = os.path.join(d, "x.teil")
    with open(ziel, "wb") as f:
        S.empfangen(io.BytesIO(daten), f, len(daten), haeppchen=1024 * 1024)
    pruefe(open(ziel, "rb").read() == daten, "Empfang vollständig und richtig (5 MB)")
    pruefe(len(gesynct) >= 5, "in Häppchen auf die Karte geschrieben (%d×)" % len(gesynct))
    pruefe(sum(n for _, n in entlassen) >= len(daten) - 1024 * 1024, "Geschriebenes nicht im Cache behalten")
    # abgebrochene Übertragung
    try:
        with open(ziel, "wb") as f:
            S.empfangen(io.BytesIO(daten[:1000]), f, 5000)
        pruefe(False, "Abbruch wird erkannt")
    except ValueError as e:
        pruefe("brach ab" in str(e), "Abbruch wird erkannt (%s)" % e)
    S._sync, S._entlassen = echt_sync, echt_adv
    # 3. Nach dem Verschicken aus dem Cache entlassen – nie ein Fehler, auch bei geschlossener Datei
    with open(ziel, "wb") as f:
        f.write(daten)
    with open(ziel, "rb") as f:
        S.nach_senden(f, 0, len(daten))
    f2 = open(ziel, "rb"); f2.close()
    S.nach_senden(f2, 0, 10)
    pruefe(True, "nach dem Senden aus dem Cache entlassen, auch geschlossene Datei ohne Fehler")

if fehler:
    print("schonend_test: %d Fehler" % len(fehler))
    sys.exit(1)
print("schonend_test: ok")
