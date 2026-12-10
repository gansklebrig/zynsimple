# -*- coding: utf-8 -*-
"""
MIDI-Thru an der DIN-Buchse, solange die Zynthian-Oberfläche (und damit ttymidi) nicht läuft – im DJ-Pult.
Was am DIN-Eingang ankommt (Handpan, Keytar), geht sofort an den DIN-Ausgang (z. B. Streichfett):
Kanal-Nachrichten (Note an/aus, Aftertouch, CC, Programmwechsel, Pitchbend) und – wenn im MIDI-Weg „Takt durchreichen“
an ist – Clock/Start/Stop; kein SysEx.

Die Buchse ist beim Zynthian V5 die serielle Schnittstelle /dev/ttyAMA0 (Overlay midi-uart: 38400 = 31250 Baud).
"""
import os
import select
import subprocess
import threading
import time

# Datenbytes je Statusbyte (obere 4 Bit)
_LAENGE = {0x80: 2, 0x90: 2, 0xA0: 2, 0xB0: 2, 0xC0: 1, 0xD0: 1, 0xE0: 2}


class Zerleger:
    """MIDI-Bytes → vollständige Kanal-Nachrichten (mit Statusbyte, auch bei Running Status).
    Realtime-Bytes (0xF8–0xFF) dürfen mitten in einer Nachricht stehen und werden übergangen; SysEx wird übersprungen."""

    def __init__(self):
        self.status = None
        self.daten = []
        self.sysex = False

    def futter(self, roh):
        aus = []
        for b in roh:
            if b >= 0xF8:                       # Realtime: Clock, Start, Stop … – nicht weitergeben, Nachricht läuft weiter
                continue
            if b == 0xF0:
                self.sysex, self.status, self.daten = True, None, []
                continue
            if b == 0xF7:
                self.sysex = False
                continue
            if b >= 0xF1:                       # System Common (Songposition …) beendet Running Status
                self.sysex, self.status, self.daten = False, None, []
                continue
            if b & 0x80:
                self.sysex, self.status, self.daten = False, b, []
                continue
            if self.sysex or self.status is None:
                continue
            self.daten.append(b)
            if len(self.daten) == _LAENGE[self.status & 0xF0]:
                aus.append(bytes([self.status] + self.daten))
                self.daten = []                 # Status bleibt (Running Status)
        return aus


def umkanalen(n, kanal_ein=0, kanal_aus=0):
    """Kanal-Filter und -Umschreiben für eine vollständige Kanal-Nachricht → Bytes oder None (nicht weiterleiten)"""
    if kanal_ein and (n[0] & 0x0F) != kanal_ein - 1:
        return None
    if kanal_aus:
        return bytes([(n[0] & 0xF0) | (kanal_aus - 1)]) + n[1:]
    return n


def baud():
    try:
        with open("/boot/firmware/config.txt", encoding="utf-8", errors="replace") as f:
            return "38400" if "midi-uart" in f.read() else "31250"
    except OSError:
        return "38400"


def baud_einstellen(fd, pfad, melden=None):
    """Geschwindigkeit der DIN-Buchse – zentral in zyngemeinsam.midi.din_baud_einstellen: mit Overlay midi-uart 38400
    (= 31250 an der Buchse), sonst echte 31250 über termios2; nie still auf 38400 zurückfallen. → Text"""
    melden = melden or (lambda *a: None)
    try:
        import zg
        m = zg.modul("midi")
    except Exception:
        m = None
    if m is not None:
        b = m.din_baud_einstellen(fd)
        if not b["ok"]:
            melden("DIN-Buchse: " + b["text"])
        return b["text"]
    # ohne Bibliothek (sollte nie sein): wie bisher über stty – aber laut melden, wenn 31250 nicht geht
    if pfad.startswith("/dev/") and subprocess.call(["stty", "-F", pfad, baud(), "raw", "-echo"], stdout=subprocess.DEVNULL,
                                                    stderr=subprocess.DEVNULL) != 0:
        melden("DIN-Buchse: Geschwindigkeit ließ sich nicht setzen (stty) – ohne Overlay midi-uart wäre MIDI Kauderwelsch")
        return "unbekannt"
    return baud()


def ttymidi_laeuft():
    try:
        return subprocess.run(["pgrep", "-x", "ttymidi"], capture_output=True, timeout=3).returncode == 0
    except Exception:
        return False


class DinThru(threading.Thread):
    """Liest den DIN-Eingang und schreibt die Kanal-Nachrichten gleich wieder an den DIN-Ausgang."""

    def __init__(self, pfad="/dev/ttyAMA0", melden=None, kanal_ein=0, kanal_aus=0, bei_takt=None, takt_durch=False, noten=True):
        super().__init__(daemon=True, name="din-thru")
        # bei_takt(byte, zeit): Clock/Start/Stop vom DIN-Eingang – damit niemand sonst die Buchse für den Takt öffnet
        # (früher las ClockEin im DJ-Pult die Buchse zusätzlich: zwei Leser teilen sich die Bytes zufällig)
        self.bei_takt = bei_takt
        self.takt_durch = bool(takt_durch)      # Clock/Start/Stop am Ausgang weitergeben (MIDI-Weg: „Takt durchreichen“)
        self.noten = bool(noten)                # False: Noten-Thru ist aus, nur der Takt geht durch
        self.kanal_ein = max(0, min(16, int(kanal_ein or 0)))      # nur dieser Kanal (0 = alle)
        self.kanal_aus = max(0, min(16, int(kanal_aus or 0)))      # umschreiben auf (0 = wie gekommen)
        self.pfad = pfad
        self.melden = melden or (lambda *a: None)
        self.lauf = True
        self.zahl = 0
        self.zuletzt = 0.0
        self.fd = None
        self.baud_text = ""
        # „Probe mitschreiben“ (zyngemeinsam.probe): mitlesen("ein" | "aus", nachricht) – nur zählen im Speicher, kein
        # Dateizugriff. None = aus (dann kostet es nichts).
        self.mitlesen = None

    def oeffnen(self):
        self.fd = os.open(self.pfad, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        self.baud_text = baud_einstellen(self.fd, self.pfad, self.melden)

    def run(self):
        # ttymidi (Zynthian) liest die Buchse noch? ZynSimple hält es an, sobald das DJ-Pult vorne ist (dj/zynsimple-din.sh) –
        # bis dahin warten, nie gleichzeitig lesen (zwei Leser teilen sich die Bytes zufällig)
        while self.lauf and self.pfad.startswith("/dev/") and ttymidi_laeuft():
            time.sleep(2)
        if not self.lauf:
            return
        try:
            self.oeffnen()
        except OSError as e:
            self.melden(f"DIN-Thru: Buchse nicht offen ({e})")
            return
        self.melden(f"DIN-Thru an: {self.pfad} → DIN-Ausgang ({self.baud_text})")
        z = Zerleger()
        while self.lauf:
            try:
                r, _, _ = select.select([self.fd], [], [], 0.5)
                if not r:
                    continue
                roh = os.read(self.fd, 256)
            except BlockingIOError:
                continue
            except OSError as e:
                self.melden(f"DIN-Thru: Lesen geht nicht mehr ({e})")
                time.sleep(2)
                continue
            if self.bei_takt is not None or self.takt_durch:
                t = time.monotonic()
                for b in roh:
                    if b in (0xF8, 0xFA, 0xFB, 0xFC):
                        if self.takt_durch:         # Echtzeit-Bytes dürfen überall stehen – sofort hinaus
                            try:
                                os.write(self.fd, bytes([b]))
                            except OSError:
                                pass
                        if self.bei_takt is not None:
                            try:
                                self.bei_takt(b, t)
                            except Exception:
                                pass
            mit = self.mitlesen
            for n in (z.futter(roh) if (self.noten or mit is not None) else ()):
                if mit is not None:
                    try:
                        mit("ein", n)
                    except Exception:
                        pass
                if not self.noten:
                    continue
                n = umkanalen(n, self.kanal_ein, self.kanal_aus)
                if n is None:
                    continue
                try:
                    os.write(self.fd, n)
                    self.zahl += 1
                    self.zuletzt = time.monotonic()
                    if mit is not None:
                        mit("aus", n)
                except OSError:
                    pass

    def stop(self):
        self.lauf = False
        try:
            if self.fd is not None:
                os.close(self.fd)
        except OSError:
            pass
