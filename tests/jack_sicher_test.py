#!/usr/bin/env python3
"""JACK-Abfragen des Mischpults überstehen verschwindende Ports (zynsimple/jack_sicher.py).

Dauertest 9.12.2026, 18:22: „jack_port_flags called an incorrect port 65534“, danach Assertion im JackGraphManager –
die Oberfläche war weg. Die Python-Bibliothek „jack“ holt erst Namen und schlägt dann jeden einzeln nach; verschwindet
ein Port dazwischen, arbeitet sie mit einem Port, den es nicht mehr gibt. Hier, an einem echten JACK-Server (Treiber
„dummy“): ein zweiter Client legt Ports an, verbindet und verschwindet immer wieder, während mehrere Fäden abfragen.
Nie eine Ausnahme, nie ein Absturz, verschwundene Ports liefern [].

Braucht jackd und das Python-Modul „jack“; fehlt etwas, wird der JACK-Teil übersprungen (Rückgabe 0). Der Teil mit der
Attrappe und die Quelltext-Prüfung laufen immer.
Aufruf (im Repo): python3 tests/jack_sicher_test.py"""
import glob
import os
import re
import shutil
import subprocess
import sys
import threading
import time

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
sys.path[:0] = [REPO, os.path.join(HIER, "stub")]
from zynsimple import jack_sicher as js   # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + (f"  [{info}]" if info and not ok else ""))
    fehler += 0 if ok else 1


# ---------------------------------------------------------------------------------------------------------
# 1. Attrappe (kein echter jack.Client): der alte Weg, Fehler werden zu []
# ---------------------------------------------------------------------------------------------------------
class P:
    def __init__(s, n): s.name = n


class Attrappe:
    def get_ports(s, muster="", is_audio=False, is_input=False):
        return [P(n) for n in ("a:in_1", "a:in_2", "b:out") if re.search(muster, n)]

    def get_all_connections(s, port):
        if port == "weg:x":
            raise RuntimeError("Port 'weg:x' not available")
        return [P("b:out")]


a = Attrappe()
pruef("Attrappe: Namen", js.namen(a, "^a:", is_audio=True, is_input=True) == ["a:in_1", "a:in_2"])
pruef("Attrappe: Verbindungen als Namen", js.verbindungen(a, "a:in_1") == ["b:out"])
pruef("Attrappe: verschwundener Port → [] statt Ausnahme", js.verbindungen(a, "weg:x") == [])
pruef("Attrappe: da()", js.da(a, "b:out") and not js.da(a, "gibt:esnicht"))

# ---------------------------------------------------------------------------------------------------------
# 2. Quelltext: das Mischpult baut nirgends mehr Port-Objekte fremder Ports aus Abfragen
#    (gesang.py gehört einem Kollegen und wird dort umgestellt; helfer/eingang_messer fragen nur die festen Buchsen)
# ---------------------------------------------------------------------------------------------------------
AUSNAHMEN = {"jack_sicher.py", "gesang.py"}
funde = []
for pfad in sorted(glob.glob(os.path.join(REPO, "zynsimple", "*.py"))):
    if os.path.basename(pfad) in AUSNAHMEN:
        continue
    for nr, zeile in enumerate(open(pfad, encoding="utf-8"), 1):
        z = zeile.split("#", 1)[0]
        if ".get_all_connections(" in z or (".get_ports(" in z and "is_physical=True" not in z):
            funde.append(f"{os.path.basename(pfad)}:{nr}")
pruef("kein get_all_connections()/get_ports() der „jack“-Bibliothek mehr im Mischpult (nur über jack_sicher)", not funde,
      ", ".join(funde))

# ---------------------------------------------------------------------------------------------------------
# 3. Echter JACK-Server: Ports kommen und gehen, mehrere Fäden fragen
# ---------------------------------------------------------------------------------------------------------
def ende(text=None):
    if text:
        print("JACK-Teil übersprungen:", text)
    print("jack_sicher_test:", "alles in Ordnung" if not fehler else f"{fehler} Fehler")
    sys.exit(1 if fehler else 0)


try:
    import jack
except Exception as e:
    ende(f"kein Python-Modul „jack“ ({e})")
if not shutil.which("jackd"):
    ende("kein jackd")
os.environ["JACK_DEFAULT_SERVER"] = f"zs-test-{os.getpid()}"
os.environ["JACK_NO_AUDIO_RESERVATION"] = "1"
server = subprocess.Popen(["jackd", "--no-realtime", "-n", os.environ["JACK_DEFAULT_SERVER"], "-d", "dummy", "-r", "48000",
                           "-p", "256"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
jc = None
for _ in range(50):
    time.sleep(0.1)
    if server.poll() is not None:
        break
    try:
        jc = jack.Client("zs_abfrage", no_start_server=True)
        break
    except Exception:
        jc = None
if jc is None:
    try:
        server.kill()
    except Exception:
        pass
    ende("jackd startet hier nicht")

KOMMT_GEHT = r'''
import jack, sys, time
c = jack.Client("kommtgeht", no_start_server=True)
aus = [c.outports.register(f"out_{i}") for i in range(4)]
ein = [c.midi_inports.register(f"midi_{i}") for i in range(4)]
c.activate()
for o in aus:
    for z in c.get_ports("system:playback", is_audio=True, is_input=True)[:2]:
        try: c.connect(o, z)
        except Exception: pass
time.sleep(float(sys.argv[1]))
'''
try:
    eigen = jc.inports.register("mess_1")
    jc.activate()
    pruef("echter Client: feste Ports gefunden", len(js.namen(jc, "^system:playback", is_audio=True, is_input=True)) >= 2)
    pruef("echter Client: eigener Port als Objekt → Liste (leer)", js.verbindungen(jc, eigen) == [])
    pruef("echter Client: Port, den es nie gab → [] und da() = False",
          js.verbindungen(jc, "gibt:esnicht") == [] and not js.da(jc, "gibt:esnicht"))
    stopp = threading.Event()
    ausnahmen, gesehen, runden = [], set(), [0]

    def fragen():
        while not stopp.is_set():
            try:
                for n in js.namen(jc, "^kommtgeht:"):
                    for v in js.verbindungen(jc, n):
                        gesehen.add(v)
                    js.da(jc, n)
                js.verbindungen(jc, "kommtgeht:out_0")
                js.verbindungen(jc, "system:playback_1")
                runden[0] += 1
            except Exception as e:                # jack_sicher verspricht: wirft nie
                ausnahmen.append(repr(e))
    faeden = [threading.Thread(target=fragen, daemon=True) for _ in range(3)]
    for f in faeden:
        f.start()
    ab = time.monotonic()
    kommen = 0
    while time.monotonic() - ab < 6.0:
        p = subprocess.Popen([sys.executable, "-c", KOMMT_GEHT, "0.15"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        p.wait(timeout=20)
        kommen += 1
    stopp.set()
    for f in faeden:
        f.join(5)
    pruef(f"{kommen}× kam und ging ein Client mit 8 Ports, {runden[0]} Abfrage-Runden in 3 Fäden: keine Ausnahme",
          not ausnahmen and runden[0] > 50 and kommen >= 3, str(ausnahmen[:3]))
    pruef("die Verbindungen des kommenden Clients wurden gesehen (die Abfrage liefert echte Namen)",
          any(v.startswith("system:playback") for v in gesehen), str(sorted(gesehen)[:4]))
    pruef("der JACK-Server und der abfragende Client leben noch", server.poll() is None
          and len(js.namen(jc, "^system:playback", is_audio=True, is_input=True)) >= 2)
    pruef("nach dem Verschwinden: keine Ports, keine Verbindungen",
          js.namen(jc, "^kommtgeht:") == [] and js.verbindungen(jc, "kommtgeht:out_0") == [])
    # der Merker „kein Port“ (65534) geht nie an libjack
    lib, ffi = jack._lib, jack._ffi

    class Falsch:
        _ptr = ffi.cast("jack_port_t *", 65534)
    pruef("ein Zeiger mit dem Merker „kein Port“ (65534) wird abgewiesen", js.verbindungen(jc, Falsch()) == [])
finally:
    try:
        jc.deactivate()
        jc.close()
    except Exception:
        pass
    server.terminate()
    try:
        server.wait(5)
    except Exception:
        server.kill()
ende()
