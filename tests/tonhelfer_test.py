"""Tonhelfer unter echtem JACK (Dummy-Treiber, Betriebsart -S wie am Zynthian): Mithörer, Eingangsmesser und Stimmgerät laufen
im Ton-Takt in C. Rechnet Python nebenher, darf der Ton des ganzen Geräts nicht mehr stehen (Dauertest 26.–29.12.2026).

Fehlen jackd, gcc, libjack-dev oder das Modul „jack“, wird übersprungen (Rückgabe 0).   python3 tests/tonhelfer_test.py"""
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import types

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
sys.path[:0] = [REPO, os.path.join(REPO, "dj")]
T = tempfile.mkdtemp()
os.environ.update(ZS_KLANG_DATEI=os.path.join(T, "klangteppich.json"), ZS_KLANG_KERN_ORDNER=os.path.join(T, "kern"),
                  JACK_DEFAULT_SERVER=f"zs_th_{os.getpid()}")
FEHLER = []


def pruefe(ok, text):
    print(("✓ " if ok else "✗ ") + text, flush=True)
    if not ok:
        FEHLER.append(text)


# Regel für alles Neue: kein Python-Rückruf im Ton-Takt – nur als Rückfall hinter tonhelfer.moeglich()
for ordner, _, dateien in os.walk(os.path.join(REPO, "zynsimple")):
    for d in dateien:
        if d.endswith(".py") and d != "tonhelfer.py":
            t = open(os.path.join(ordner, d), encoding="utf-8").read()
            if re.search(r"(?m)^[^#\n]*set_process_callback", t):
                pruefe("tonhelfer.moeglich(" in t, f"{d}: der Ton-Takt läuft in C (Python nur als Rückfall)")


def ende(grund=None):
    if grund:
        print(f"Tonhelfer unter JACK: übersprungen ({grund})")
    print("Tonhelfer: " + ("alles in Ordnung" if not FEHLER else f"{len(FEHLER)} Fehler"), flush=True)
    os._exit(1 if FEHLER else 0)


if not shutil.which("gcc") or not os.path.exists("/usr/include/jack/jack.h") or not shutil.which("jackd"):
    ende("gcc, JACK-Kopfdateien oder jackd fehlen")
try:
    import jack
except Exception as e:
    ende(f"Python-Modul fehlt: {e}")
server = subprocess.Popen(["jackd", "-n", os.environ["JACK_DEFAULT_SERVER"], "-r", "-S", "-d", "dummy", "-r", "48000", "-p", "128"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.5)
with open(os.path.join(T, "b.c"), "w") as f:                  # unbeteiligtes Programm: zählt den Takt, den es bekommt
    f.write("#include <jack/jack.h>\n#include <stdio.h>\n#include <unistd.h>\nstatic volatile long n;static int p(jack_nframes_t f,void*a){(void)f;(void)a;n++;return 0;}"
            "int main(void){jack_client_t*j=jack_client_open(\"unbeteiligt\",JackNoStartServer,0);if(!j)return 1;jack_set_process_callback(j,p,0);jack_activate(j);"
            "for(;;){long a=n;usleep(500000);printf(\"%ld\\n\",(n-a)*2);fflush(stdout);}}")
subprocess.run(["gcc", "-O2", os.path.join(T, "b.c"), "-o", os.path.join(T, "b"), "-ljack"], check=True)

from zynsimple import eingang_messer, geraete, helfer, tonhelfer  # noqa: E402

try:
    quelle = jack.Client("quelle", no_start_server=True)
except Exception as e:
    server.kill()
    ende(f"jackd startet hier nicht ({e})")
midi, ton, zurueck = quelle.midi_outports.register("din"), quelle.outports.register("ton"), quelle.midi_inports.register("zurueck")
q_midi, gehoert, phase = [], [], [0]


@quelle.set_process_callback
def _q(n):
    midi.clear_buffer()
    while q_midi:
        midi.write_midi_event(0, q_midi.pop(0))
    for _, d in zurueck.incoming_midi_events():
        gehoert.append(bytes(d))
    ton.get_buffer()[:] = struct.pack(f"{n}f", *(0.5 * math.sin(2 * math.pi * 440 * (phase[0] + i) / 48000) for i in range(n)))
    phase[0] += n


quelle.activate()


class Anschluss:
    def __init__(self, name):
        self.name, self.aliases = name, []

    def __str__(self):
        return self.name


za = types.SimpleNamespace(devices_in=[Anschluss("quelle:din")], devices_out=[Anschluss("quelle:zurueck")])
sys.modules["zynautoconnect"] = za
ein = geraete._name(za.devices_in[0])
raus = geraete._name(za.devices_out[0])
einst = {"din_thru": False, "thru_ziel": raus, "handpan_geraet": ein, "thru_kanal_ein": 0, "thru_kanal_aus": 5}
g = geraete.Geraete(types.SimpleNamespace(), einst)
g.eingang_auto = types.SimpleNamespace(ton=lambda: None)
g.start()
t0 = time.time()
while time.time() - t0 < 15 and not (g._kern is not None and g._hp and g.ports):
    time.sleep(0.05)
pruefe(g._kern is not None and g.lauf, "Mithörer läuft über den C-Teil")
time.sleep(0.5)
q_midi += [bytes([0x92, 60, 100]), bytes([0xB2, 1, 64]), b"\xf8", bytes([0x82, 60, 0])]
time.sleep(0.6)
pruefe(g.letzte_note and g.letzte_note[1:3] == (3, 60), f"Note gehört: {g.letzte_note}")
soll = [bytes([0x94, 60, 100]), bytes([0xB4, 1, 64])] + ([b"\xf8"] if g._takt_durch else []) + [bytes([0x84, 60, 0])]
pruefe(g.ein_zahl.get(ein) == 3 and g.thru_n == 3, f"gezählt: {g.ein_zahl}, weitergegeben {g.thru_n}")
pruefe(gehoert == soll, f"Thru auf Kanal 5 umgeschrieben, Takt durchreichen {'an' if g._takt_durch else 'aus'}: {gehoert}")
pruefe(g.stat.get(ein, {}).get("takt", 0) > 0, "MIDI-Takt erkannt")
gehoert.clear()
g.senden_din(b"\x90\x40\x50")
g.begleit_verbinden("bass", ["quelle:zurueck"])
g.begleit_senden("bass", b"\x91\x30\x60")
time.sleep(0.4)
pruefe(sorted(gehoert) == [b"\x90\x40\x50", b"\x91\x30\x60"], f"Testnote und Begleitung kommen an: {gehoert}")

sg = helfer.Stimmgeraet()
sg.start(1)
quelle.connect(ton, "zynsimple_stimmgeraet:ein")
time.sleep(0.8)
pruefe(sg.wert.get("hz") and abs(sg.wert["hz"] - 440) < 2, f"Stimmgerät: {sg.wert}")
sg.stop()
em = eingang_messer.EingangMesser()
em.anstossen()
t0 = time.time()
while time.time() - t0 < 5 and em.client is None:
    time.sleep(0.05)
quelle.connect(ton, "zynsimple_eingang:ein_1")
em.pegel()
time.sleep(0.4)
w = em.pegel()
pruefe(w and abs(w[0] + 6.0) < 0.5, f"Eingangsmesser: {w} (soll −6 dB)")
quelle.deactivate()                                             # (die Tonquelle dieses Tests ist selbst Python)
quelle.close()

b = subprocess.Popen([os.path.join(T, "b")], stdout=subprocess.PIPE, text=True)
[b.stdout.readline() for _ in range(3)]
stop = time.time() + 4


def rechnen():
    x = 0
    while time.time() < stop:
        for i in range(20000):
            x += i * i


for _ in range(4):
    threading.Thread(target=rechnen, daemon=True).start()
takt = [int(b.stdout.readline()) for _ in range(6)]
pruefe(min(takt) > 200, f"Python rechnet mit vier Fäden: der Ton läuft weiter, Takte je s {takt} (soll 375; mit Python im Takt waren es 8)")
b.kill()
em.stop()
g.stop()
server.kill()
ende()
