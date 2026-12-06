#!/usr/bin/env python3
"""MIDI-Thru an der DIN-Buchse (dj/din_thru.py): Zerleger (Running Status, Realtime mitten drin, SysEx) und das
Zurückschreiben über ein Pseudo-Terminal als nachgestellte Buchse."""
import os
import pty
import sys
import time

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "dj"))
import din_thru  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"))
    fehler += 0 if ok else 1


z = din_thru.Zerleger()
aus = z.futter(bytes([0x90, 60, 100, 62, 90, 0xF8, 0x80]) + bytes([60, 0]))
pruef("Note an + Running Status + Clock mitten drin", aus == [bytes([0x90, 60, 100]), bytes([0x90, 62, 90]), bytes([0x80, 60, 0])], aus)
aus = z.futter(bytes([0xF0, 1, 2, 3, 0xF7, 0xB0, 7, 100, 0xC0, 5, 0xE0, 0, 64]))
pruef("SysEx übersprungen, CC/Programm/Pitchbend", aus == [bytes([0xB0, 7, 100]), bytes([0xC0, 5]), bytes([0xE0, 0, 64])], aus)
aus = z.futter(bytes([0x90, 60]))
aus += z.futter(bytes([70]))
pruef("Nachricht über zwei Lese-Happen", aus == [bytes([0x90, 60, 70])], aus)
pruef("Daten ohne Status werden verworfen", din_thru.Zerleger().futter(bytes([60, 70, 0xFA, 0xFC])) == [])

u = din_thru.umkanalen
pruef("Kanal raus umschreiben (1 → 5)", u(bytes([0x90, 60, 100]), 0, 5) == bytes([0x94, 60, 100]))
pruef("nur Kanal 2 rein: Kanal 1 bleibt draußen", u(bytes([0x90, 60, 100]), 2, 0) is None and u(bytes([0x81, 60, 0]), 2, 0) == bytes([0x81, 60, 0]))
pruef("wie gekommen", u(bytes([0xE3, 0, 64]), 0, 0) == bytes([0xE3, 0, 64]))

# Buchse nachstellen: Pseudo-Terminal – was „die Handpan“ schickt, muss zurückkommen (= DIN-Ausgang)
herr, knecht = pty.openpty()
pfad = os.ttyname(knecht)
os.system(f"stty -F {pfad} raw -echo 2>/dev/null")
t = din_thru.DinThru(pfad)
t.start()
time.sleep(0.3)
os.write(herr, bytes([0xF8, 0x91, 50, 80, 0xF8, 52, 81, 0xFA, 0x81, 50, 0]))
zurueck = b""
ende = time.monotonic() + 3
while time.monotonic() < ende and len(zurueck) < 9:
    try:
        zurueck += os.read(herr, 64)
    except OSError:
        break
pruef("Thru: genau die Kanal-Nachrichten kommen am Ausgang an (ohne Clock/Start)",
      zurueck == bytes([0x91, 50, 80, 0x91, 52, 81, 0x81, 50, 0]), zurueck.hex(" "))
time.sleep(0.2)                     # der Faden zählt erst nach dem Schreiben
pruef("Zählung und Zeit", t.zahl == 3 and t.zuletzt > 0, (t.zahl, t.zuletzt))
t.stop()
print("DIN-Thru-Test: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
