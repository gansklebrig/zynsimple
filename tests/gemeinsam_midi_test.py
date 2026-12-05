#!/usr/bin/env python3
"""zyngemeinsam.midi – der MIDI-Verteiler mit einer Attrappen-DIN-Buchse (pty) und einem Attrappen-ttymidi:
Bytes von DIN kommen bei zwei angemeldeten Apps an (Filter nach Quelle/Kanal), Thru zur Ausgangsbuchse (Kanal-Filter und
-Umschreiben, Running Status, Realtime mitten in einer Nachricht), Zynthian (ttymidi) bekommt die Bytes und kann an
den DIN-Ausgang senden, nie zwei Leser, Übergabe an Apps, die die Buchse selbst lesen, Ausfall → Rückfall der Wache.
Misst die Latenz DIN → App und DIN → Thru."""
import os
import select
import signal
import statistics
import subprocess
import sys
import tempfile
import time

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WURZEL, "gemeinsam"))
T = tempfile.mkdtemp(prefix="zg-midi-")
os.environ.update(ZG_DATEN=T, ZG_MIDI_JSON=os.path.join(T, "midi.json"), ZS_JSON=os.path.join(T, "zynsimple.json"),
                  ZG_MIDI_SOCK=os.path.join(T, "verteiler.sock"), ZG_MIDI_STAND=os.path.join(T, "stand.json"),
                  ZG_DIENST_ORDNER=os.path.join(T, "cgroup"), ZG_ALSA="0", ZG_BOOT_KONFIG=os.path.join(T, "config.txt"),
                  ZG_MIDI_RUECKFALL=os.path.join(T, "rueckfall"), ZG_UPDATESPERRE=os.path.join(T, "sperre.json"),
                  ZS_AUFTRITT=os.path.join(T, "auftritt-modus"), ZS_SYSTEMCTL=os.path.join(T, "systemctl"),
                  PYTHONPATH=os.path.join(WURZEL, "gemeinsam"))
os.makedirs(os.environ["ZG_DIENST_ORDNER"])
open(os.environ["ZG_BOOT_KONFIG"], "w").write("dtoverlay=midi-uart0\n")
# systemctl-Attrappe: schreibt Aufrufe mit; is-active → läuft nicht
SC_LOG = os.path.join(T, "systemctl.log")
with open(os.environ["ZS_SYSTEMCTL"], "w") as f:
    f.write(f"#!/bin/sh\necho \"$*\" >> {SC_LOG}\ncase \"$1\" in is-active) exit 3;; esac\nexit 0\n")
os.chmod(os.environ["ZS_SYSTEMCTL"], 0o755)
# ttymidi-Attrappe: liest die Pseudo-Buchse (wie ttymidi für Zynthian) und schickt einmal CC 7 = 100 hinaus
TTY_LOG = os.path.join(T, "ttymidi.bin")
with open(os.path.join(T, "ttymidi.py"), "w") as f:
    f.write(f"""import os, sys, time
p = sys.argv[sys.argv.index("-s") + 1]
fd = os.open(p, os.O_RDWR | os.O_NOCTTY)
time.sleep(0.3)
os.write(fd, bytes([0xB0, 7, 100]))
with open({TTY_LOG!r}, "ab", buffering=0) as aus:
    while True:
        d = os.read(fd, 256)
        if d:
            aus.write(d)
""")
os.environ["ZG_TTYMIDI"] = f"{sys.executable} {os.path.join(T, 'ttymidi.py')} -s {{pty}} -b 38400"

from zyngemeinsam import midi, kanaele  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"), flush=True)
    fehler += 0 if ok else 1


# ---- Bausteine ----
z = midi.Zerleger()
pruef("Zerleger: Running Status + Clock mitten drin",
      z.futter(bytes([0x90, 60, 0xF8, 100, 62, 90, 0xF0, 1, 2, 0xF7, 0xB0, 7, 5])) ==
      [b"\xf8", bytes([0x90, 60, 100]), bytes([0x90, 62, 90]), bytes([0xB0, 7, 5])])
offen = {}
pruef("Thru: Kanal 1 → 5", midi.thru_umschreiben(bytes([0x90, 60, 100]), 1, 5, offen) == bytes([0x94, 60, 100]))
pruef("Thru: anderer Kanal bleibt draußen", midi.thru_umschreiben(bytes([0x91, 60, 100]), 1, 5, offen) is None)
pruef("Thru: Note aus nimmt den Weg ihres Note an (auch nach Umstellen)",
      midi.thru_umschreiben(bytes([0x80, 60, 0]), 0, 0, offen) == bytes([0x84, 60, 0]))
pruef("Thru: Clock ist keine Kanal-Nachricht", midi.thru_umschreiben(b"\xf8") is None)
pruef("ttymidi-Befehl: Buchse getauscht", midi.ttymidi_befehl("/dev/pts/9")[-3:] == ["/dev/pts/9", "-b", "38400"],
      midi.ttymidi_befehl("/dev/pts/9"))

# ---- DIN-Geschwindigkeit: eine Stelle, nie still falsch ----
_m, _s = os.openpty()
k = os.path.join(T, "ohne.txt")
open(k, "w").write("# kein Overlay\n")
b = midi.din_baud_einstellen(_s, k)
pruef("ohne Overlay: echte 31250 über termios2", b["ok"] and not b["overlay"] and b["baud"] == "31250", b)
b = midi.din_baud_einstellen(_s, os.environ["ZG_BOOT_KONFIG"])
pruef("mit Overlay: 38400 eingestellt (= 31250 an der Buchse)", b["ok"] and b["overlay"] and "38400" in b["text"], b)
_orig = midi.baud_31250
midi.baud_31250 = lambda fd: False
b = midi.din_baud_einstellen(_s, k)
pruef("31250 geht nicht → laut melden, kein stilles 38400", not b["ok"] and "FALSCH" in b["text"], b)
midi.baud_31250 = _orig
r_, w_ = os.pipe()
pruef("keine serielle Schnittstelle → nicht ok", not midi.din_baud_einstellen(r_, k)["ok"])
for fd in (_m, _s, r_, w_):
    os.close(fd)

# ---- Attrappen-Buchse ----
din_m, din_s = os.openpty()
DIN = os.ttyname(din_s)
os.close(din_s)                       # der Test selbst ist kein Leser
os.set_blocking(din_m, False)
os.environ["ZG_DIN"] = DIN
kanaele.speichern(midi_verteiler=True)


def starten():
    return subprocess.Popen([sys.executable, "-m", "zyngemeinsam.midi", "dienst"], stderr=open(os.path.join(T, "dienst.log"), "a"))


def warten(bed, s=6.0):
    ende = time.monotonic() + s
    while time.monotonic() < ende:
        try:
            if bed():
                return True
        except Exception:
            pass
        time.sleep(0.05)
    return False


def lesen_master(s=1.0):
    erg, ende = b"", time.monotonic() + s
    while time.monotonic() < ende:
        r, _, _ = select.select([din_m], [], [], 0.05)
        if r:
            try:
                erg += os.read(din_m, 4096)
            except OSError:
                pass
    return erg


v = starten()
pruef("Verteiler läuft, Buchse direkt offen",
      warten(lambda: (midi.stand_lesen() or {}).get("din_offen")), open(os.path.join(T, "dienst.log")).read()[-800:])
pruef("Stand zeigt die DIN-Geschwindigkeit", midi.stand_lesen().get("baud_ok") is True and "31250" in midi.stand_lesen()["baud"],
      midi.stand_lesen().get("baud"))
pruef("ttymidi (Attrappe) an der Pseudo-Buchse gestartet", warten(lambda: midi.stand_lesen().get("ttymidi")))
a = midi.Anmeldung("app-a", quellen=["din"])
b = midi.Anmeldung("app-b", kanaele=[2], arten=["kanal"])
warten(lambda: len(midi.stand_lesen().get("apps", [])) == 2, 3)
pruef("zwei Apps angemeldet", len(midi.stand_lesen().get("apps", [])) == 2, midi.stand_lesen().get("apps"))
pruef("Zynthian → DIN-Ausgang (ttymidi schickt CC 7)", bytes([0xB0, 7, 100]) in lesen_master(1.5))

# Handpan spielt: Kanal 1 mit Running Status und Clock mitten drin, dann Kanal 2
os.write(din_m, bytes([0x90, 60, 0xF8, 100, 62, 90, 0x91, 64, 80]))
time.sleep(0.4)
ea, eb = [d for _, _, d in a.holen()], [d for _, _, d in b.holen()]
pruef("App A bekommt alles von DIN", ea == [b"\xf8", bytes([0x90, 60, 100]), bytes([0x90, 62, 90]), bytes([0x91, 64, 80])], ea)
pruef("App B bekommt nur Kanal 2", eb == [bytes([0x91, 64, 80])], eb)
out = lesen_master(0.5)
pruef("Thru DIN → DIN: ganze Nachrichten mit Status, ohne Clock",
      out == bytes([0x90, 60, 100, 0x90, 62, 90, 0x91, 64, 80]), out.hex())
pruef("Zynthian (ttymidi) bekam die Bytes unverändert",
      warten(lambda: bytes([0x90, 60, 0xF8, 100]) in open(TTY_LOG, "rb").read(), 2))

# Kanäle umstellen (wie aus jedem Menü): nur Kanal 1 → Kanal 5
kanaele.speichern(thru_kanal_ein=1, thru_kanal_aus=5)
time.sleep(1.2)
os.write(din_m, bytes([0x90, 61, 100, 0x91, 61, 100, 0x80, 61, 0]))
out = lesen_master(0.6)
pruef("Thru: Kanal rein 1 / raus 5", out == bytes([0x94, 61, 100, 0x84, 61, 0]), out.hex())
kanaele.speichern(thru_kanal_ein=0, thru_kanal_aus=0)
time.sleep(1.2)

# App sendet an den DIN-Ausgang
a.senden("din", bytes([0xC0, 5]))
pruef("App → DIN-Ausgang", lesen_master(0.5) == bytes([0xC0, 5]))

# Latenz
lat_app, lat_thru = [], []
a.holen()
for i in range(200):
    t0 = time.perf_counter()
    os.write(din_m, bytes([0x90, 40 + i % 40, 64]))
    got_app = got_thru = None
    while (got_app is None or got_thru is None) and time.perf_counter() - t0 < 0.5:
        r, _, _ = select.select([a.fd(), din_m], [], [], 0.1)
        for fd in r:
            if fd == din_m and got_thru is None:
                os.read(din_m, 64)
                got_thru = time.perf_counter()
            elif fd == a.fd() and got_app is None and a.holen():
                got_app = time.perf_counter()
    if got_app:
        lat_app.append((got_app - t0) * 1000)
    if got_thru:
        lat_thru.append((got_thru - t0) * 1000)
    time.sleep(0.002)


def zahlen(x):
    x = sorted(x)
    return f"Median {statistics.median(x):.3f} ms, 99 % unter {x[int(len(x) * 0.99) - 1]:.3f} ms, höchstens {x[-1]:.3f} ms"


pruef("Latenz gemessen (200 Noten)", len(lat_app) >= 195 and len(lat_thru) >= 195, (len(lat_app), len(lat_thru)))
print(f"LATENZ DIN → App:  {zahlen(lat_app)}")
print(f"LATENZ DIN → Thru: {zahlen(lat_thru)}")
pruef("Latenz DIN → App im Median unter 2 ms", statistics.median(lat_app) < 2.0)

# Nie zwei Leser: öffnet ein anderes Programm die Buchse, tritt der Verteiler zurück
lesen_master(0.2)
try:
    fremd = os.open(DIN, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
except OSError as e:
    fremd = None
    pruef("zweiter Leser bekommt „belegt“ (exklusiv)", e.errno == 16, e)
if fremd is not None:
    pruef("zweiter Leser → Verteiler gibt die Buchse frei", warten(lambda: not midi.stand_lesen()["din_offen"], 5),
          midi.stand_lesen()["din"])
    pruef("… und sagt, wer liest", "abgegeben" in midi.stand_lesen()["din"], midi.stand_lesen()["din"])
    pruef("… ttymidi an der Pseudo-Buchse ist mit aus", not midi.stand_lesen()["ttymidi"])
    os.close(fremd)
    pruef("Leser weg → Verteiler übernimmt wieder", warten(lambda: midi.stand_lesen()["din_offen"], 6))

# Übergabe an eine App, die die Buchse noch selbst liest (Tekk-Maschine vorne)
cg = os.path.join(os.environ["ZG_DIENST_ORDNER"], "tekk-maschine.service")
os.mkdir(cg)
pruef("Tekk-Maschine vorne → Buchse freigegeben", warten(lambda: midi.stand_lesen()["din"] == "abgegeben an tekk-maschine", 4),
      midi.stand_lesen()["din"])
c = midi.Anmeldung("tekk-neu", quellen=["din"], uebernimmt_din=True)
pruef("App mit „uebernimmt_din“ → Verteiler behält die Buchse", warten(lambda: midi.stand_lesen()["din_offen"], 4))
c.ende()
pruef("… abgemeldet → wieder freigegeben", warten(lambda: not midi.stand_lesen()["din_offen"], 4))
os.rmdir(cg)
pruef("Tekk-Maschine beendet → Verteiler übernimmt", warten(lambda: midi.stand_lesen()["din_offen"], 4))

# App verschwindet ohne Abmelden → wird beim nächsten Senden vergessen
b.s.close()
os.remove(b.pfad)
os.write(din_m, bytes([0x91, 70, 70]))
pruef("verschwundene App wird abgemeldet", warten(lambda: len(midi.stand_lesen()["apps"]) == 1, 3), midi.stand_lesen()["apps"])
lesen_master(0.3)

# Ausfall → Rückfall der Wache
v.send_signal(signal.SIGKILL)
v.wait()
r = subprocess.run(["bash", os.path.join(WURZEL, "gemeinsam", "verteiler-wache.sh"), "einmal"], capture_output=True, text=True,
                   env=dict(os.environ))
pruef("Wache meldet Rückfall", "Rückfall" in r.stdout, r.stdout + r.stderr)
pruef("Wache startet den alten Weg", "start --no-block mod-ttymidi.service zynsimple-din.service" in open(SC_LOG).read())
pruef("Rückfall-Merker gesetzt", midi.rueckfall_aktiv() != "")
kanaele.speichern(midi_verteiler=False)
os.remove(os.environ["ZG_MIDI_RUECKFALL"])
r = subprocess.run(["bash", os.path.join(WURZEL, "gemeinsam", "verteiler-wache.sh"), "einmal"], capture_output=True, text=True,
                   env=dict(os.environ))
pruef("Verteiler aus → Wache tut nichts", r.stdout.strip() == "" and not os.path.exists(os.environ["ZG_MIDI_RUECKFALL"]))

# sauber beenden (SIGTERM) gibt alles frei
os.remove(os.environ["ZG_MIDI_STAND"])
v = starten()
warten(lambda: (midi.stand_lesen() or {}).get("din_offen"))
v.terminate()
v.wait(5)
pruef("SIGTERM: Verteiler endet sauber", v.returncode == 0 and not os.path.exists(os.environ["ZG_MIDI_SOCK"]), v.returncode)
a.ende()
print("MIDI-Verteiler-Test:", "alles in Ordnung" if not fehler else f"{fehler} Fehler")
if fehler:
    print(open(os.path.join(T, "dienst.log")).read()[-3000:])
sys.exit(1 if fehler else 0)
