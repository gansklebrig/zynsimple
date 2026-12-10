#!/usr/bin/env python3
"""Alles gleichzeitig unter echtem JACK (Dummy-Treiber): Gesangskern und Klangkern laufen nebeneinander, die Handpan (MIDI)
geht an beide, ins Mikro „singt“ eine künstliche Stimme. Dazu: Gesangskern stürzt ab → der Klangteppich spielt weiter, der
Gesang kommt von selbst wieder; ausschalten = still.

Braucht jackd, gcc, libjack-dev und das Python-Modul „jack“; fehlt etwas, wird übersprungen (Rückgabe 0).
Aufruf: python3 tests/gesang_jack_test.py"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [REPO, os.path.join(REPO, "dj")]
T = tempfile.mkdtemp()
p = lambda n: os.path.join(T, n)
os.environ.update(ZS_KLANG_DATEI=p("k.json"), ZS_KLANG_KERN_ORDNER=p("kern"), ZS_KLANG_SOCK=p("k.sock"), ZS_KLANG_ANTWORT=p("ka.sock"),
                  ZS_GESANG_DATEI=p("g.json"), ZS_GESANG_SOCK=p("g.sock"), ZS_GESANG_ANTWORT=p("ga.sock"))


def ueberspringen(grund):
    print(f"Gesang unter JACK: übersprungen ({grund})")
    sys.exit(0)


if not shutil.which("gcc") or not os.path.exists("/usr/include/jack/jack.h"):
    ueberspringen("gcc oder JACK-Kopfdateien fehlen")
try:
    import jack
    import numpy as np
except Exception as e:
    ueberspringen(f"Python-Modul fehlt: {e}")
server = None
try:
    jc = jack.Client("pruefer", no_start_server=True)
except Exception:
    if not shutil.which("jackd"):
        ueberspringen("kein jackd")
    server = subprocess.Popen(["jackd", "--no-realtime", "-d", "dummy", "-r", "48000", "-p", "512"], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL)
    time.sleep(2.0)
    try:
        jc = jack.Client("pruefer", no_start_server=True)
    except Exception as e:
        server.terminate()
        ueberspringen(f"jackd startet hier nicht ({e})")

from zynsimple import gesang as G  # noqa: E402
from zynsimple import klangteppich as KT  # noqa: E402

FEHLER = []


def pruef(text, ok, mehr=""):
    print(("✓ " if ok else "✗ ") + text + (f"  ({mehr})" if mehr != "" and not ok else ""))
    if not ok:
        FEHLER.append(text)


# künstliche Stimme: A3, 30 Cent zu hoch, 1 s lang nahtlos im Kreis (221 Hz)
t = np.arange(48000) / 48000
mund = sum(np.sin(2 * np.pi * 224 * k * t) / k ** 1.3 for k in range(1, 20)).astype("float32")
mund *= 0.25 / np.max(np.abs(mund))
stand = {"pos": 0, "singt": True, "midi": []}
mic = jc.outports.register("mikro")
mo = jc.midi_outports.register("midi_out")
ein = {"teppich": jc.inports.register("teppich"), "stimme": jc.inports.register("stimme")}
auf = {k: [] for k in ein}


@jc.set_process_callback
def lauf(n):
    i = (stand["pos"] + np.arange(n)) % 48000
    mic.get_array()[:] = mund[i] if stand["singt"] else 0
    stand["pos"] = (stand["pos"] + n) % 48000
    mo.clear_buffer()
    while stand["midi"]:
        mo.write_midi_event(0, stand["midi"].pop(0))
    for k, port in ein.items():
        auf[k].append(np.array(port.get_array()))


jc.activate()


class Ctrl:
    def __init__(self, v):
        self.value = v


class Kette:
    def __init__(self, cid, title, ins):
        self.chain_id, self.title, self.audio_in, self.audio_slots = cid, title, ins, []


class CM:
    chains = {1: Kette(1, "Handpan", [1, 2])}


class Spuren:
    def set_inputs(self, cid, ins):
        CM.chains[cid].audio_in = list(ins)


class Extras:
    def create_handpan(self, ins, title, template="", wait=False):
        CM.chains[7] = Kette(7, title, list(ins))
        return 7


class Bruecke:
    """Wie die echte Brücke, so weit der Gesang sie braucht: eine Handpan-Spur hört auf beide Eingänge."""
    geraete = None
    cm, tracks, extras = CM, Spuren(), Extras()
    settings = {}
    _chains = lambda s: CM.chains.values()
    _kind = lambda s, c: "audio"
    _name = lambda s, c: c.title
    _ctrl = lambda s, c, was: Ctrl(0 if was == "mute" else 0.8)
    zynthian_bereit = lambda s: True


# Zynthians Verbindungs-Modul: zwei Audio-Eingänge (das Mikro steckt in 2), Ausgang = unser Prüf-Eingang
za = types.ModuleType("zynautoconnect")
leer = jc.outports.register("leer")
za.get_audio_capture_ports = lambda: [leer, mic]
za.get_hw_audio_dst_ports = lambda: [ein["stimme"]]
za.devices_in = []
sys.modules["zynautoconnect"] = za


def hoeren(sek):
    for k in auf:
        auf[k].clear()
    time.sleep(sek)
    return {k: np.concatenate(v) if v else np.zeros(1) for k, v in auf.items()}


def warten(fn, sek):
    t0 = time.monotonic()
    while not fn() and time.monotonic() - t0 < sek:
        time.sleep(0.05)
    return fn()


def verbinden():
    """Mikro und Ausgang verbindet der Gesang selbst; hier nur die Handpan (MIDI)."""
    warten(lambda: jc.get_all_connections("gesangkern:mikro_in") and jc.get_all_connections("gesangkern:out_1"), 8)
    if "pruefer:midi_out" not in [x.name for x in jc.get_all_connections("gesangkern:midi_in")]:
        jc.connect("pruefer:midi_out", "gesangkern:midi_in")


def handpan():
    for n in (50, 57, 62, 65):
        stand["midi"] += [bytes([0x90, n, 100])]
        time.sleep(0.05)
        stand["midi"] += [bytes([0x80, n, 0])]


def hz(y):
    s = np.abs(np.fft.rfft(y * np.hanning(len(y)), 1 << 18))
    f = np.fft.rfftfreq(1 << 18, 1 / 48000)
    b = (f > 180) & (f < 260)
    return float(f[b][np.argmax(s[b])])


br = Bruecke()
kl = KT.holen(br, {})
gs = G.holen(br, {})
kl._verbinden = lambda: None                      # der Teppich wird hier von Hand verbunden (eigener Test: klangkern_jack_test)
_vb = G.Gesang._verbinden


def _verb(self):                                  # wie echt, nur bleibt die MIDI-Verbindung des Prüfers stehen
    alt = self._genau
    self._genau = lambda j, port, soll, q: None if port.endswith("midi_in") else alt(j, port, soll, q)
    try:
        _vb(self)
    finally:
        del self._genau


G.Gesang._verbinden = _verb
kl.waehlen(0, 1)
gs.quelle_setzen("fest")
gs.vorlage_laden(0)
gs.st["hall"] = 0.0
gs.an_aus(True)
pruef("beide Kerne laufen", warten(lambda: kl.kern_status() == "laeuft" and gs.kern_status() == "laeuft", 25),
      (kl.kern_status(), gs.kern_status(), gs.bau))
jc.connect("klangkern:out_1", "pruefer:teppich")
jc.connect("pruefer:midi_out", "klangkern:midi_in")
verbinden()
pruef("Mikro von selbst an Eingang 2, Ausgang verbunden", [x.name for x in jc.get_all_connections("gesangkern:mikro_in")] == ["pruefer:mikro"]
      and [x.name for x in jc.get_all_connections("gesangkern:out_2")] == ["pruefer:stimme"], jc.get_all_connections("gesangkern:mikro_in"))
pruef("Spur „Stimme“ angelegt, ohne eigenen Eingang", CM.chains.get(7) and CM.chains[7].title == "Stimme" and CM.chains[7].audio_in == [])
pruef("Handpan-Spur hört mit: gemeldet, aber nicht verändert", [s["name"] for s in gs.mithoerer] == ["Handpan"]
      and CM.chains[1].audio_in == [1, 2] and "hört das Mikro auch" in (gs.hinweis or ""), (gs.mithoerer, gs.hinweis))
gs.trennen()
pruef("trennen: die Handpan behält Eingang 1", CM.chains[1].audio_in == [1], CM.chains[1].audio_in)
time.sleep(0.5)
handpan()
h = hoeren(1.5)
rms = {k: float(np.sqrt(np.mean(v ** 2))) for k, v in h.items()}
pruef("Handpan spielt den Teppich, zugleich klingt die Stimme", rms["teppich"] > 0.005 and rms["stimme"] > 0.02, rms)
pruef("ohne Effekt: gesungene Tonhöhe", abs(hz(h["stimme"]) - 224) < 1, hz(h["stimme"]))
pruef("Anzeige: erkannter Ton", gs.stat.get("stimmhaft") and abs(gs.stat["note"] - 57.31) < 0.1, gs.stat)
gs.setzen("tune_ms", 0)
gs.setzen("autotune", 1.0)
time.sleep(0.6)
f = hz(hoeren(1.5)["stimme"])
pruef("Autotune an (im Betrieb): 224 → 220 Hz", abs(f - 220) < 0.7, f)
gs.setzen("schritte", -2)
time.sleep(0.6)
f = gs.stat.get("ziel")
pruef("Stimme zwei Stufen tiefer: F3", f is not None and abs(f - 53) < 0.1, f)
gs.setzen("schritte", 0)
gs.st["traeger"] = "handpan"
gs.fx_um("vocoder")
handpan()
h = hoeren(1.2)
pruef("Vocoder mit Handpan-Tönen klingt, Teppich spielt weiter", np.std(h["stimme"]) > 0.01 and np.std(h["teppich"]) > 0.003
      and gs.stat.get("handpan", 0) >= 3, (np.std(h["stimme"]), np.std(h["teppich"]), gs.stat))
pruef("Last beider Kerne zusammen unter 60 %", gs.stat["last"] + kl.kern_stat["last"] < 60, (gs.stat["last"], kl.kern_stat["last"]))
# Absturz des Gesangskerns: der Teppich merkt nichts, der Gesang kommt wieder – mit allen Einstellungen
alt = gs.kern
alt.kill()
handpan()
h = hoeren(0.8)
pruef("Gesangskern abgestürzt: Teppich spielt weiter", np.std(h["teppich"]) > 0.003, np.std(h["teppich"]))
pruef("Gesang startet von selbst neu", warten(lambda: gs.kern is not None and gs.kern is not alt and gs.kern_status() == "laeuft", 8), gs.kern_status())
wieder = lambda: np.std(hoeren(0.2)["stimme"]) > 0.01
pruef("… und ist höchstens 1,5 s später wieder verbunden und zu hören", warten(wieder, 1.5))
verbinden()
gs.fx_um("vocoder", False)
time.sleep(0.8)
f = hz(hoeren(1.5)["stimme"])
pruef("… mit Autotune wie vorher", abs(f - 220) < 0.7, f)
gs.an_aus(False)
time.sleep(1.0)
h = hoeren(0.5)
pruef("Gesang aus = still", np.max(np.abs(h["stimme"])) < 1e-3, np.max(np.abs(h["stimme"])))
k = gs.kern
gs.stoppen()
kl.stoppen()
try:
    k.wait(5)
    pruef("Gesangskern endet sauber", True)
except subprocess.TimeoutExpired:
    pruef("Gesangskern endet sauber", False)
jc.deactivate()
jc.close()
if server is not None:
    server.terminate()
print("Gesang unter JACK:", "alles in Ordnung" if not FEHLER else f"{len(FEHLER)} FEHLER")
sys.exit(1 if FEHLER else 0)
