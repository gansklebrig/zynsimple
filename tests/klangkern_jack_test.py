"""Klangkern unter echtem JACK (Dummy-Treiber): Befehle, Handpan-MIDI, Ton, Morph, Panik, Lebenszeichen.

Braucht jackd, gcc, libjack-dev und das Python-Modul „jack“ (JACK-Client). Fehlt etwas, wird der Test übersprungen
(Rückgabe 0) – der Klang selbst ist zusätzlich ohne JACK in tests/klangteppich_test.py geprüft.
Aufruf: python3 tests/klangkern_jack_test.py"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
sys.path[:0] = [REPO, os.path.join(REPO, "dj")]
T = tempfile.mkdtemp()
os.environ.update(ZS_KLANG_DATEI=os.path.join(T, "klangteppich.json"), ZS_KLANG_KERN_ORDNER=os.path.join(T, "kern"),
                  ZS_KLANG_SOCK=os.path.join(T, "k.sock"), ZS_KLANG_ANTWORT=os.path.join(T, "a.sock"))


def ueberspringen(grund):
    print(f"Klangkern unter JACK: übersprungen ({grund})")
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
    server = subprocess.Popen(["jackd", "--no-realtime", "-d", "dummy", "-r", "48000", "-p", "256"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2.0)
    try:
        jc = jack.Client("pruefer", no_start_server=True)
    except Exception as e:
        server.terminate()
        ueberspringen(f"jackd startet hier nicht ({e})")

from zynsimple import klangteppich as KT  # noqa: E402

FEHLER = []


def pruefe(ok, text):
    print(("✓ " if ok else "✗ ") + text)
    if not ok:
        FEHLER.append(text)


aufnahme = []
midi_raus = []
mo = jc.midi_outports.register("midi_out")
ein = [jc.inports.register("in_1"), jc.inports.register("in_2")]


@jc.set_process_callback
def lauf(frames):
    mo.clear_buffer()
    while midi_raus:
        mo.write_midi_event(0, midi_raus.pop(0))
    aufnahme.append(np.array(ein[0].get_array()))


jc.activate()


class Bruecke:
    geraete = None
    cm = None
    settings = {}


from zynsimple import klang_proben as KP  # noqa: E402
echt = shutil.which("ffmpeg") and KP.vorbereiten(KT.KERN_ORDNER, "vc")      # eine echte Aufnahme (Cello) vorab
kl = KT.Klangteppich(Bruecke(), {})
ok, text = KT.kern_bauen()
pruefe(ok, f"Klangkern übersetzt ({text})")
kl.an_aus(True)
t0 = time.monotonic()
while kl.kern_status() != "laeuft" and time.monotonic() - t0 < 8:
    time.sleep(0.1)
pruefe(kl.kern_status() == "laeuft", f"Klangkern läuft und meldet sich (Status {kl.kern_status()}, {kl.kern_stat})")
jc.connect("klangkern:out_1", "pruefer:in_1")
jc.connect("klangkern:out_2", "pruefer:in_2")
jc.connect("pruefer:midi_out", "klangkern:midi_in")
if echt:
    t0 = time.monotonic()
    while "vc" not in kl.proben_bereit and time.monotonic() - t0 < 10:
        time.sleep(0.1)
    pruefe("vc" in kl.proben_bereit, f"Klangkern hat die Cello-Aufnahme geladen ({kl.proben_bereit})")
kl.waehlen(0, 1)                                    # Cello tief (echte Aufnahme, wenn geladen)


def pegel(sek):
    aufnahme.clear()
    time.sleep(sek)
    a = np.concatenate(aufnahme) if aufnahme else np.zeros(1)
    return float(np.sqrt(np.mean(a * a))), float(np.max(np.abs(a))), bool(np.all(np.isfinite(a)))


still = pegel(0.6)
pruefe(still[0] < 1e-4, f"ohne Ton still (RMS {still[0]:.6f})")
for n in (50, 57, 62, 65, 69):
    midi_raus.append(bytes([0x90, n, 100]))
    time.sleep(0.15)
    midi_raus.append(bytes([0x80, n, 0]))
laut = pegel(1.5)
pruefe(laut[0] > 0.01 and laut[2], f"Handpan-Töne (MIDI) klingen (RMS {laut[0]:.4f}, Spitze {laut[1]:.3f})")
pruefe(laut[1] <= 1.0, "nie über 0 dBFS")
kl.panik()
time.sleep(1.5)
nach = pegel(0.8)
pruefe(nach[0] < laut[0] * 0.3, f"Panik lässt ausklingen (RMS {nach[0]:.5f})")
# Morph: vier Ecken, Gewichte folgen
kl.morph_um(True)
kl.morph_pos(0.0, 1.0)
time.sleep(0.5)
for n in (69, 67, 69):
    midi_raus.append(bytes([0x90, n, 110]))
    time.sleep(0.2)
m = pegel(1.0)
pruefe(m[0] > 0.005, f"Morph: Ecke oben links klingt (RMS {m[0]:.4f})")
# Tempo aus der Handpan (15.12.): 120 BPM in Achteln, die Eins betont, dazu ein schneller Wirbel – der Rechen-Faden
# erkennt das Tempo, ohne den Ton anzuhalten
kl.morph_um(False)
t_start = time.monotonic()
for k in range(int(10.0 / 0.25)):
    ziel = t_start + k * 0.25
    while time.monotonic() < ziel:
        time.sleep(0.002)
    midi_raus.append(bytes([0x90, (50, 57, 62, 65)[k % 4], 120 if k % 8 == 0 else 90 if k % 2 == 0 else 60]))
    if k % 6 == 3:                                   # vier schnelle Tipper mit einem Finger
        for j in (1, 2, 3):
            time.sleep(0.06)
            midi_raus.append(bytes([0x90, 62, 50]))
time.sleep(0.8)
pruefe(abs(kl.handpan_bpm() - 120) < 3 and kl.takt_quelle()[0] == "Handpan",
       f"JACK: Tempo aus dem Handpan-Spiel erkannt ({kl.handpan_bpm():.1f} BPM, {kl.takt_quelle()}, {kl.kern_stat})")
# Würfeln, Halten, stumm
kl.wuerfeln()
kl.halten_um(True)
midi_raus.append(bytes([0x90, 62, 100]))
time.sleep(0.1)
midi_raus.append(bytes([0x80, 62, 0]))
h = pegel(5.0)
pruefe(h[0] > 0.003, f"Halten: Ton klingt weiter ({h[0]:.4f})")
kl.halten_um(False)
kl.an_aus(False)
time.sleep(4.0)
s = pegel(0.8)
pruefe(s[0] < 0.002, f"aus = still ({s[0]:.5f})")
stat = dict(kl.kern_stat)
pruefe("last" in stat and stat.get("grenze", 0) >= 12, f"STAT kommt an: {stat}")
# Lebenszeichen: Klangkern beendet sich ohne Oberfläche nach 30 s – hier nur, dass er auf Q sauber endet
k = kl.kern
kl.stoppen()
try:
    k.wait(5)
    pruefe(True, "Klangkern beendet sich auf Q")
except Exception:
    pruefe(False, "Klangkern beendet sich nicht")
    k.kill()
jc.deactivate()
jc.close()
if server is not None:
    server.terminate()
print("Fehler:", len(FEHLER))
sys.exit(1 if FEHLER else 0)
