# -*- coding: utf-8 -*-
"""Fäden, die sich in die Quere kommen (zynsimple/faeden.py, sperre.schuetzen, Notbremse) – nachgestellt nach den Dauertests
22.–24.12.2026. Jeder Fall zeigt zuerst OHNE Schutz den Fehler vom Gerät (Gegenprobe), dann mit Schutz, dass er weg ist.
Mit echtem Tk (Xvfb), wenn vorhanden; der Rest läuft überall."""
import os
import subprocess
import sys
import tempfile
import threading
import time
import types

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, ".."))
sys.path.insert(0, os.path.join(HIER, "stub"))
fehler = []


def soll(ok, text, info=""):
    print(("  ✓ " if ok else "  ✗ ") + text + (f" – {info}" if info and not ok else ""))
    if not ok:
        fehler.append(text)


# ---- 1. Sequenzer-Stand: getState/freeState aus zwei Fäden (echte C-Bibliothek, wie in zynseq.cpp gebaut) ----
C = r"""
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static char *g = NULL;
const char *getState(void) { size_t n = 60000; char *t = malloc(n); memset(t, 'a', n - 1); t[n - 1] = 0; usleep(50);
  free(g); g = malloc(n); usleep(20); strcpy(g, t); free(t); return g; }
void freeState(void) { free(g); usleep(20); g = NULL; }
"""
tmp = tempfile.mkdtemp()
open(os.path.join(tmp, "s.c"), "w").write(C)
subprocess.run(["gcc", "-shared", "-fPIC", "-O1", "-w", "-o", os.path.join(tmp, "s.so"), os.path.join(tmp, "s.c")], check=True)
PROBE = f"""
import ctypes, sys, threading, types
sys.path[:0] = [{os.path.join(HIER, '..')!r}, {os.path.join(HIER, 'stub')!r}]
lib = ctypes.CDLL({os.path.join(tmp, 's.so')!r}); lib.getState.restype = ctypes.c_char_p
if sys.argv[1] == "schutz":
    from zynsimple import faeden
    sm = types.SimpleNamespace(zynseq=types.SimpleNamespace(libseq=lib))
    assert faeden.sequenzer_stand(sm) and faeden.sequenzer_stand(sm)
soll = "a" * 59999
def lauf():
    for _ in range(1500):
        if lib.getState().decode("utf-8") != soll: print("KAPUTT"); import os; os._exit(3)
        lib.freeState()
f = [threading.Thread(target=lauf) for _ in range(4)]
[x.start() for x in f]; [x.join() for x in f]
"""
for _ in range(5):                                  # Zufall der Fäden: meist schlägt es beim ersten Mal zu
    r = subprocess.run([sys.executable, "-c", PROBE, "ohne"], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        break
print("  " + (f"✓ Gegenprobe: ohne Schutz bricht der gleichzeitige Zugriff ab (Rückgabe {r.returncode})" if r.returncode != 0
              else "– Gegenprobe schlug diesmal nicht zu (reiner Zufall, kein Fehler)"))
r = subprocess.run([sys.executable, "-c", PROBE, "schutz"], capture_output=True, text=True, timeout=120)
soll(r.returncode == 0, "mit Schutz: 6000 gleichzeitige Abfragen, jede heil, kein Abbruch", f"rc={r.returncode} {r.stderr[-300:]}")

# ---- 2. Autoconnect-Sperre: liegt im Untermodul (im Paket steht für immer None) und bleibt nach einem Fehler nicht liegen ----
unter = types.ModuleType("zynautoconnect.zynthian_autoconnect")
paket = types.ModuleType("zynautoconnect")
unter.lock = None
code = """
def acquire_lock():
    try:
        lock.acquire()
    except Exception:
        return False
    return True
def release_lock():
    try:
        lock.release()
    except Exception:
        pass
def audio_autoconnect():
    acquire_lock()
    if stoerung:
        raise KeyError("Anschluss weg")
    release_lock()
def midi_autoconnect():
    acquire_lock(); release_lock()
def update_hw_midi_ports():
    acquire_lock(); release_lock()
"""
exec(code, unter.__dict__)
unter.stoerung = False
paket.__dict__.update({k: v for k, v in unter.__dict__.items() if not k.startswith("__")})   # wie „from … import *“
unter.lock = threading.Lock()                                                               # wie start(): erst danach
sys.modules["zynautoconnect"], sys.modules["zynautoconnect.zynthian_autoconnect"] = paket, unter


class Kette:
    def rebuild_audio_graph(self, kaputt=False):
        paket.acquire_lock()
        if kaputt:
            raise IndexError("list index out of range")
        paket.release_lock()

    def rebuild_midi_graph(self):
        paket.acquire_lock()
        paket.release_lock()


sys.modules.setdefault("zyngine", types.ModuleType("zyngine"))
sys.modules["zyngine.zynthian_chain"] = types.SimpleNamespace(zynthian_chain=Kette)
from zynsimple import sperre  # noqa: E402
soll(paket.lock is None and sperre._sperre() is unter.lock, "die echte Sperre wird gefunden, obwohl im Paket None steht")
unter.lock.acquire()
soll(not sperre.frei(0.05), "belegte Sperre wird als belegt erkannt (bis 11.83 am Gerät immer „frei“)")
unter.lock.release()


def mit_fehler(fn, *a):
    def lauf():
        try:
            fn(*a)
        except (IndexError, KeyError):
            pass
    t = threading.Thread(target=lauf)
    t.start()
    t.join(3)


mit_fehler(Kette().rebuild_audio_graph, True)
soll(unter.lock.locked(), "Gegenprobe: ohne Schutz bleibt die Sperre nach einem Fehler im Umbau für immer liegen")
unter.lock.release()
soll(sperre.schuetzen() == 5 and sperre.schuetzen() == 0, "fünf Umbau-Funktionen geschützt, nichts doppelt")
mit_fehler(Kette().rebuild_audio_graph, True)
soll(not unter.lock.locked(), "Fehler in rebuild_audio_graph: Sperre wieder frei")
unter.stoerung = True
mit_fehler(unter.audio_autoconnect)
soll(not unter.lock.locked(), "Fehler im Autoconnect-Faden: Sperre wieder frei")
unter.stoerung = False
Kette().rebuild_audio_graph()
Kette().rebuild_midi_graph()
unter.midi_autoconnect()
soll(not unter.lock.locked(), "ohne Fehler alles wie bisher")
# Hält ein ANDERER Faden die Sperre, darf ein Fehler sie ihm nicht wegnehmen
paket.acquire_lock()
unter.stoerung = True


def nur_fehler():
    raise KeyError("vor dem Nehmen")


mit_fehler(sperre._aufraeumend(nur_fehler))
soll(unter.lock.locked(), "fremde Sperre bleibt unangetastet")
paket.release_lock()

# ---- 3. Bildschirm-Sperre mit echtem Tk: Nebenfaden hält sie und zeichnet, Hauptfaden will sie ----
TK = f"""
import tkinter
import sys, threading, time, types, faulthandler
sys.path[:0] = [{os.path.join(HIER, '..')!r}, {os.path.join(HIER, 'stub')!r}]
top = tkinter.Tk(); cv = tkinter.Canvas(top); cv.pack(); it = cv.create_rectangle(0, 0, 9, 9)
g = types.SimpleNamespace(screen_lock=threading.Lock())
if sys.argv[1] == "schutz":
    from zynsimple import faeden
    assert faeden.bildschirm_sperre(g, top) and faeden.bildschirm_sperre(g, top)
drin = threading.Event(); erg = []
def busy():
    with g.screen_lock:
        drin.set(); time.sleep(0.2)
        for i in range(50): cv.coords(it, 0, 0, i, i)
        erg.append("fertig")
def tipp():
    threading.Thread(target=busy, daemon=True).start(); drin.wait(2)
    g.screen_lock.acquire(); erg.append("tastatur"); g.screen_lock.release(); top.after(10, top.quit)
top.after(50, tipp); faulthandler.dump_traceback_later(6, exit=True); top.mainloop()
faulthandler.cancel_dump_traceback_later(); print(erg)
"""
import shutil  # noqa: E402
py = next((p for p in (sys.executable, "/usr/bin/python3", "/usr/bin/python3.12", "/usr/bin/python3.13") if os.path.exists(p) and subprocess.run([p, "-c", "import tkinter"], capture_output=True).returncode == 0), None)
if py and shutil.which("xvfb-run"):
    def tk(art):
        return subprocess.run(["xvfb-run", "-a", py, "-c", TK, art], capture_output=True, text=True, timeout=60)
    t0 = time.monotonic()
    r = tk("ohne")
    soll(r.returncode != 0 and "tastatur" not in r.stdout and time.monotonic() - t0 > 5, "Gegenprobe: ohne Schutz stehen beide Fäden wie am 24.12. um 20:15", f"rc={r.returncode} {r.stderr[-200:]}")
    r = tk("schutz")
    soll(r.returncode == 0 and "['fertig', 'tastatur']" in r.stdout, "mit Schutz: Nebenfaden zeichnet fertig, dann kommt die Tastatur",
         f"rc={r.returncode} {r.stdout} {r.stderr[-400:]}")
elif os.environ.get("CI"):
    soll(False, "Tk und Xvfb fehlen im CI – dieser Fall muss dort laufen")
else:
    print("  – kein Tk/Xvfb hier: Bildschirm-Sperre mit echtem Tk übersprungen (läuft im CI)")

# ---- 3b. Anfragen an den Ton-Server aus mehreren Fäden über EINEN Client – mit echtem jackd (Treiber „dummy“) ----
JK = f"""
import os, sys, threading
import jack
sys.path[:0] = [{os.path.join(HIER, '..')!r}, {os.path.join(HIER, 'stub')!r}]
if sys.argv[1] == "schutz":
    from zynsimple import faeden
    assert faeden.jack_anfragen(jack) and faeden.jack_anfragen(jack)
c = jack.Client("probe", no_start_server=True, servername=os.environ["JACK_DEFAULT_SERVER"])
c.activate()
a, b = c.outports.register("a"), c.inports.register("b")
schlecht = []
def verbinden():
    for _ in range(1500):
        try: c.connect(a, b); c.disconnect(a, b)
        except jack.JackError as e: schlecht.append(str(e))
def anlegen(k):
    for i in range(700):
        p = c.midi_inports.register(f"in_{{k}}_{{i % 7}}"); assert p.name.startswith("probe:in_"), p.name; p.unregister()
f = [threading.Thread(target=verbinden)] + [threading.Thread(target=anlegen, args=(k,)) for k in range(2)]
[x.start() for x in f]; [x.join() for x in f]
print("HEIL" if not schlecht else schlecht[:2], flush=True)
os._exit(0 if not schlecht else 4)
"""
pj = next((p for p in (sys.executable, "/usr/bin/python3") if subprocess.run([p, "-c", "import jack"], capture_output=True).returncode == 0
           and os.path.basename(p)), None) if shutil.which("jackd") else None
if pj:
    umg = dict(os.environ, JACK_DEFAULT_SERVER=f"zsfaeden{os.getpid()}", JACK_NO_AUDIO_RESERVATION="1")
    srv = subprocess.Popen(["jackd", "-r", "-n", umg["JACK_DEFAULT_SERVER"], "-d", "dummy", "-r", "48000", "-p", "128"],
                           env=umg, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def jk(art):
        try:
            return subprocess.run([pj, "-c", JK, art], capture_output=True, text=True, timeout=60, env=umg)
        except subprocess.TimeoutExpired:
            return types.SimpleNamespace(returncode="steht", stdout="", stderr="")
    try:
        time.sleep(2)
        r = jk("schutz")
        soll(r.returncode == 0 and "HEIL" in r.stdout, "mit Schutz: 5800 gleichzeitige JACK-Anfragen, jede mit der eigenen Antwort",
             f"rc={r.returncode} {r.stdout} {r.stderr[-400:]}")
        for _ in range(4):                          # Zufall der Fäden: meist schlägt es beim ersten Mal zu
            r = jk("ohne")
            if r.returncode != 0:
                break
        print("  " + ("✓ Gegenprobe: ohne Schutz vertauscht JACK die Antworten" if r.returncode != 0
                      else "– Gegenprobe schlug diesmal nicht zu (reiner Zufall, kein Fehler)"))
        print(f"      (Rückgabe {r.returncode}: {' | '.join((r.stderr or r.stdout).strip().splitlines()[:2])[:230]})")
    finally:
        srv.kill()
        srv.wait()
elif os.environ.get("CI"):
    soll(False, "jackd oder JACK-Client fehlt im CI – dieser Fall muss dort laufen")
else:
    print("  – kein jackd hier: Anfragen an den Ton-Server übersprungen (läuft im CI)")

# ---- 4. Notbremse beim Sichern: kein verwaister Klangerzeuger ----
import zynsimple  # noqa: E402
kinder = [subprocess.Popen(["sleep", "60"]) for _ in range(3)]
eng = types.SimpleNamespace(proc=kinder[0])
gui = types.SimpleNamespace(chain_manager=types.SimpleNamespace(zyngines={"JV": eng}), state_manager=None,
                            _zs_bridge=types.SimpleNamespace(klang=types.SimpleNamespace(kern=kinder[1]), gesang=types.SimpleNamespace(kern=kinder[2])))
zynsimple._NOTBREMSE["zyngui"] = gui
t0 = time.monotonic()
n = zynsimple._klangerzeuger_abschiessen()
for k in kinder:
    try:
        k.wait(2)
    except subprocess.TimeoutExpired:
        pass
soll(n == 3 and all(k.poll() is not None for k in kinder) and time.monotonic() - t0 < 1,
     "Notbremse beendet Klangerzeuger, Klangkern und Gesangskern sofort", str([k.poll() for k in kinder]))
zynsimple._NOTBREMSE["zyngui"] = None
soll(zynsimple._klangerzeuger_abschiessen() == 0, "ohne Oberfläche passiert nichts")

shutil.rmtree(tmp, ignore_errors=True)
print("faeden_test: " + (f"{len(fehler)} Fehler" if fehler else "alles in Ordnung"))
sys.exit(1 if fehler else 0)
