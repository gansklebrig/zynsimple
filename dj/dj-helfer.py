#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZynSimple DJ-Pult: macht im DJ-Modus aus den Tasten und Reglern des Zynthian V5 einen Zusatz-Controller für Mixxx.

  Tasten & Drehregler  → virtueller MIDI-Anschluss (snd-virmidi) → Mixxx-Mapping „Zynthian V5 (ZynSimple)“
  Mixxx → LEDs der Tasten, Tempo und Takt des laufenden Tracks
  Tempo/Takt           → MIDI-Clock für die TR-8S (USB oder DIN-Buchse)   (Einstellung „Takt“: senden)
  MIDI-Clock der TR-8S → Tempo für Mixxx, die Decks laufen im Takt mit       (Einstellung „Takt“: folgen)
  Handy-Bibliothek     → Befehle über /tmp/zynsimple-dj-befehl.sock an Mixxx
  Strom zu schwach     → Hinweis in der Leiste (Unterspannung des Pi)

  BACK 3 s halten    → DJ-Menü (Updates, Neustart, Ausschalten, Mischpult)
  MENU kurz          → DJ-Menü auf/zu
  Im Menü: Regler 1 oder Pfeile = auswählen · SEL oder Regler 1 drücken = los · BACK = zurück/schließen ·
           MENU = zu · alle anderen Tasten und Regler 2–4 wirken weiter auf Mixxx (zyngemeinsam.tasten.MenueWeiche)
  CTRL halten        → Regler = Effekte (Mixxx) – so lange man will, es wird nie umgeschaltet
                       (fragt nach, wenn Musik läuft)

Läuft nur, solange die DJ-Sitzung läuft (wird von dj-sitzung.sh gestartet).
"""
import ctypes
import glob
import json
import os
import re
import select
import subprocess
import sys
import threading
import time

LIB = os.environ.get("ZYNCORE_LIB", "/zynthian/zyncoder/build/libzyncore.so")
BEFEHL = "/usr/local/bin/zynsimple-dj"
ZS_JSON = "/zynthian/zynthian-my-data/zynsimple/zynsimple.json"
IMRES = "/usr/local/bin/imres-modus"

# CUSTOM_SWITCH_nn → Index nn + 3; Nummer = MIDI-Note an Mixxx
TASTEN = {1: "MENU", 2: "MIXER", 3: "CTRL", 4: "ZS3", 5: "ALT", 6: "TEMPO", 7: "PAD", 8: "F1", 9: "REC", 10: "STOP",
          11: "PLAY", 12: "F2", 13: "BACK", 14: "UP", 15: "SEL", 16: "F3", 17: "LEFT", 18: "DOWN", 19: "RIGHT", 20: "F4",
          21: "DREH1", 22: "DREH2", 23: "DREH3", 24: "DREH4"}
LED_NR = {"MENU": 0, "MIXER": 1, "CTRL": 2, "ZS3": 3, "F1": 4, "PAD": 5, "TEMPO": 6, "ALT": 7, "REC": 8, "STOP": 9,
          "PLAY": 10, "F2": 11, "F3": 12, "SEL": 13, "UP": 14, "BACK": 15, "LEFT": 16, "DOWN": 17, "RIGHT": 18, "F4": 19}
NUMMER = {v: k for k, v in TASTEN.items()}
# LED-Farbcodes, die das Mixxx-Mapping schickt (ohne Blau)
FARBE = {0: (0, 0, 0), 1: (26, 12, 2), 2: (200, 130, 15), 3: (210, 20, 25), 4: (30, 170, 60), 5: (235, 210, 60)}
HALTEN = {"BACK": (3.0, "menue")}   # CTRL wechselt nie das Programm – CTRL halten = Effekte (Mixxx)
SELBST = {"BACK", "MENU"}          # diese Tasten wertet der Helfer selbst aus (gehen nicht an Mixxx)
# CTRL geht auch an Mixxx (gehalten = Effekte). Der Wechsel ins Mischpult zählt nur, wenn dabei nichts
# gedreht oder gedrückt wurde.
REGLER_DATEI = "/zynthian/zynthian-my-data/dj/regler.json"
UEBERGANG_DATEI = "/zynthian/zynthian-my-data/dj/uebergang.json"
TON_DATEI = "/run/zynsimple-dj-ton.txt"
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import tastenbelegung as tb  # noqa: E402   eigene Tastenbelegung (Einstellungen → Bedienung → Tasten belegen)
import kombis  # noqa: E402   eigene Tasten-Kombinationen (Zentrale → Tasten, ☰ → Hotkeys)
import sicher_schreiben as sicher  # noqa: E402   gemeinsame Dateien atomar, mit .bak und Sperre
_menue = {"proc": None}


def log(*a):
    print("DJ-Helfer:", *a, flush=True)


def einstellungen():
    s = {"dj_clock": True}
    try:
        s.update(sicher.json_lesen(ZS_JSON, {}))     # halb geschriebene Datei → letzte gute Fassung
    except Exception:
        pass
    if s.get("takt") not in ("senden", "folgen", "aus"):
        s["takt"] = "senden" if s.get("dj_clock", True) else "aus"
    return s


# ---------------------------------------------------------------------------------------------------------
# MIDI-Anschlüsse (roh, ohne Zusatzbibliotheken)
# ---------------------------------------------------------------------------------------------------------
def din_baud(fd, pfad):
    """Geschwindigkeit der DIN-Buchse über die gemeinsame Bibliothek (Overlay midi-uart → 38400 = 31250, sonst echte 31250
    über termios2 – nie still falsch). → Text fürs Protokoll"""
    import din_thru
    return din_thru.baud_einstellen(fd, pfad, log)


def karte_nach_name(rx):
    try:
        with open("/proc/asound/cards", encoding="utf-8") as f:
            for m in re.finditer(r"^\s*(\d+)\s+\[(\S+)\s*\]:\s*(.*)$", f.read(), re.M):
                if re.search(rx, m.group(2) + " " + m.group(3), re.I):
                    return int(m.group(1))
    except OSError:
        pass
    return None


def rawmidi(nr):
    if nr is None:
        return None
    p = sorted(glob.glob(f"/dev/snd/midiC{nr}D*"))
    return p[0] if p else None


class Virtuell:
    """Virtueller MIDI-Anschluss zu Mixxx."""

    def __init__(self):
        self.fd = None
        for _ in range(20):
            p = rawmidi(karte_nach_name(r"VirMIDI|Virtual"))
            if p:
                try:
                    self.fd = os.open(p, os.O_RDWR | os.O_NONBLOCK)
                    log("virtueller MIDI-Anschluss:", p)
                    break
                except OSError as e:
                    log("virtueller MIDI-Anschluss nicht offen:", e)
            time.sleep(0.5)

    def send(self, *b):
        if self.fd is not None:
            try:
                os.write(self.fd, bytes(b))
            except OSError:
                pass


class Clock:
    """MIDI-Clock (24 pro Viertel) im Tempo des laufenden Tracks, mit Start/Stopp und Takt-Ausrichtung."""

    def __init__(self, an):
        self.an = an
        self.bpm = 0.0
        self.spielt = False
        self.gestartet = False
        self.zaehler = 0
        self.ziele = []
        self.lock = threading.Lock()
        self.schlag = None
        if not an:
            return
        p = rawmidi(karte_nach_name(r"TR-?8|TR-?6"))
        if p:
            try:
                self.ziele.append(os.open(p, os.O_WRONLY | os.O_NONBLOCK))
                log("Clock an TR-8S (USB):", p)
            except OSError as e:
                log("TR-8S USB nicht offen:", e)
        din = os.environ.get("DJ_CLOCK_DIN", "/dev/ttyAMA0")
        if din and os.path.exists(din):
            try:
                fd = os.open(din, os.O_WRONLY | os.O_NONBLOCK | os.O_NOCTTY)
                self.ziele.append(fd)
                log("Clock an MIDI-OUT (DIN):", din, din_baud(fd, din))
            except OSError as e:
                log("DIN nicht offen:", e)
        threading.Thread(target=self._lauf, daemon=True).start()

    def _send(self, b):
        for fd in self.ziele:
            try:
                os.write(fd, bytes([b]))
            except OSError:
                pass

    def takt(self):
        """Mixxx meldet einen Schlag des führenden Decks."""
        with self.lock:
            self.schlag = time.monotonic()

    def _lauf(self):
        naechster = time.monotonic()
        while True:
            with self.lock:
                bpm, spielt, schlag = self.bpm, self.spielt, self.schlag
                self.schlag = None
            jetzt = time.monotonic()
            if not spielt or bpm < 30:
                if self.gestartet:
                    self._send(0xFC)
                    self.gestartet = False
                time.sleep(0.01)
                naechster = time.monotonic()
                continue
            iv = 60.0 / bpm / 24.0
            if schlag is not None:
                if not self.gestartet:
                    self._send(0xFA)            # Start genau auf dem Schlag
                    self.gestartet = True
                    self.zaehler = 0
                    naechster = schlag
                else:
                    pos = self.zaehler % 24
                    if 2 < pos < 22:            # weggelaufen → neu auf den Schlag setzen
                        self.zaehler = 0
                        naechster = schlag
            if not self.gestartet:
                time.sleep(0.002)
                continue
            if jetzt >= naechster:
                self._send(0xF8)
                self.zaehler += 1
                naechster += iv
                if jetzt - naechster > 0.05:
                    naechster = jetzt + iv
            else:
                # bis zum nächsten Tick schlafen (bei 150 BPM 16,7 ms) statt alle 2 ms nachzusehen: ~60 statt ~500
                # Weckrufe je Sekunde. Höchstens 20 ms am Stück, damit Takt/Stopp von Mixxx schnell ankommen.
                time.sleep(min(0.020, naechster - jetzt))


class ClockEin:
    """Takt von außen: liest MIDI-Clock (TR-8S per USB oder DIN-Buchse) und gibt Mixxx das Tempo (CC 110/111).
    din_ueber_thru=True: die DIN-Buchse liest schon das DIN-Thru – es reicht die Clock-Bytes über takt_byte() herein
    (EIN Leser an der Buchse; früher öffnete ClockEin sie zusätzlich, zwei Leser teilten sich die Bytes zufällig)."""

    def __init__(self, v, din_ueber_thru=False):
        self.v = v
        self.quellen = []
        self.lock = threading.Lock()
        self.din_ueber_thru = din_ueber_thru
        p = rawmidi(karte_nach_name(r"TR-?8|TR-?6"))
        if p:
            try:
                self.quellen.append(os.open(p, os.O_RDONLY | os.O_NONBLOCK))
                log("Takt von der TR-8S (USB):", p)
            except OSError as e:
                log("TR-8S USB nicht lesbar:", e)
        din = os.environ.get("DJ_CLOCK_DIN", "/dev/ttyAMA0")
        if din_ueber_thru:
            log("Takt von MIDI-IN (DIN): über das DIN-Thru (ein Leser)")
        elif din and os.path.exists(din):
            try:
                fd = os.open(din, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY)
                self.quellen.append(fd)
                log("Takt von MIDI-IN (DIN):", din, din_baud(fd, din))
            except OSError as e:
                log("DIN nicht lesbar:", e)
        self.ticks = []
        self.gesendet = 0.0
        if self.quellen or din_ueber_thru:
            threading.Thread(target=self._lauf, daemon=True).start()

    def takt_byte(self, b, t=None):
        """Ein Clock-/Start-Byte vom DIN-Thru (läuft in dessen Lese-Faden – nur merken)."""
        with self.lock:
            if b == 0xF8:
                self.ticks.append(time.monotonic() if t is None else t)
            elif b == 0xFA:
                self.ticks = []

    @staticmethod
    def bpm_aus(ticks):
        """Tempo aus den Zeitpunkten der letzten Clock-Ticks (24 pro Viertel)."""
        if len(ticks) < 13:
            return None
        dauer = ticks[-1] - ticks[0]
        if dauer <= 0:
            return None
        return 60.0 / (dauer / (len(ticks) - 1) * 24.0)

    def _lauf(self):
        letzte_meldung = 0.0
        while True:
            if self.quellen:
                r, _, _ = select.select(self.quellen, [], [], 0.5)
            else:
                time.sleep(0.5)
                r = []
            jetzt = time.monotonic()
            for fd in r:
                try:
                    daten = os.read(fd, 64)
                except OSError:
                    continue
                for b in daten:
                    self.takt_byte(b)
            with self.lock:
                if self.ticks and jetzt - self.ticks[-1] > 1.0:
                    self.ticks = []                          # Clock steht
                self.ticks = self.ticks[-49:]                # zwei Schläge mitteln
                ticks = list(self.ticks)
            if jetzt - letzte_meldung < 0.5:
                continue
            bpm = self.bpm_aus(ticks)
            if bpm and 30 <= bpm <= 300 and abs(bpm - self.gesendet) >= 0.1:
                letzte_meldung = jetzt
                self.gesendet = round(bpm, 1)
                w = int(round(self.gesendet * 10))
                self.v.send(0xB0, 110, (w >> 7) & 0x7F)
                self.v.send(0xB0, 111, w & 0x7F)


BEFEHL_SOCK = "/tmp/zynsimple-dj-befehl.sock"


def dauertest_laeuft():
    """Marke des Dauertests (dj/dauertest.py), alle 10 s erneuert – zählt 90 s."""
    try:
        return time.time() - os.path.getmtime("/run/zynsimple-dauertest.laeuft") < 90
    except OSError:
        return False


import queue  # noqa: E402
DT_EINGABE = queue.Queue(maxsize=200)        # Dauertest: Tasten/Regler für die Hauptschleife


def befehle_empfangen(v):
    """Befehle von der Handy-Bibliothek (dj-web.py): „CC <nr> <wert>“ → an Mixxx."""
    import socket
    try:
        os.remove(BEFEHL_SOCK)
    except OSError:
        pass
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.bind(BEFEHL_SOCK)
    os.chmod(BEFEHL_SOCK, 0o666)
    while True:
        try:
            teile = s.recv(256).decode("utf-8", "replace").split()
            if len(teile) == 3 and teile[0] == "CC":
                v.send(0xB0, max(0, min(127, int(teile[1]))), max(0, min(127, int(teile[2]))))
            elif len(teile) == 3 and teile[0] == "T" and dauertest_laeuft():
                # Dauertest: Taste wie am Gerät gedrückt/losgelassen (BACK, MENU und REC nie – kein Menü, keine Aufnahme).
                # Geht wie eine echte Taste durch den Hotkey-Erkenner (Hauptschleife).
                nr = int(teile[1])
                if TASTEN.get(nr) and TASTEN[nr] not in SELBST and TASTEN[nr] != "REC":
                    DT_EINGABE.put(("T", TASTEN[nr], teile[2] == "1"))
            elif len(teile) == 3 and teile[0] == "D" and dauertest_laeuft():
                DT_EINGABE.put(("D", max(1, min(4, int(teile[1]))), max(-12, min(12, int(teile[2])))))
        except Exception as e:
            log("Befehl:", e)


def fenster_marke(pfad=None, jetzt=None):
    """Zeitmarke „Mixxx-Fenster ist da“ ins Start-Protokoll – Ende des DJ-Starts im Dauertest-Bericht."""
    pfad = pfad or os.environ.get("ZS_DJ_START_LOG", "/tmp/zynsimple-dj-start.log")
    t = time.time() if jetzt is None else jetzt
    try:
        with open(pfad, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) + f" MARKE mixxx-fenster {t:.3f}\n")
    except OSError:
        pass


DIALOG_WEG_S = 3.0                    # diese Dialoge beantworten sich nach so viel Sekunden selbst (Return = der vorgewählte Knopf)
_KAPUTT = "⚠ Mixxx kann diesen Titel nicht laden – Datei beschädigt oder nicht da"
_BELEGUNG = "⚠ Kleiner Fehler in der Tastenbelegung – läuft weiter, steht im Protokoll"
_SOUND = "⚠ Soundkarte belegt oder nicht eingesteckt – ich versuche es weiter …"
_OHNE = "⚠ Keine Soundkarte gefunden – einstecken, dann ☰ → „USB-Stick neu einlesen“"
# Sie sperren sonst Mixxx, bis jemand sie wegtippt – mitten im Set. Vorgewählt ist OK, „Ignorieren“, „Wiederholen“ bzw. „Weiter“.
DIALOG_SELBST = {"Track konnte nicht geladen werden.": _KAPUTT, "Couldn't load track.": _KAPUTT,
                 "Fehler im Controller-Mapping": _BELEGUNG, "Controller Mapping Error": _BELEGUNG,
                 "Audiogerät beschäftigt": _SOUND, "Sound Device Busy": _SOUND,
                 "Audiogeräte-Fehler": _SOUND, "Sound Device Error": _SOUND,
                 "Keine Ausgabegeräte": _OHNE, "No Output Devices": _OHNE}
_dialog = {"da": None, "seit": 0.0, "danach": None}      # danach: (ab wann, Text) – noch einmal sagen, wenn das Startbild weg ist


def fenster_schritt(x, zustand, jetzt, taste=None):
    """Ein Blick auf die Fenster von Mixxx (alle 0,25 s): Größe, Tastatur-Fokus, Dialoge. → Meldung für die Hinweisleiste oder None.
    zustand: {„fokus_ab“, „einpassen_ab“}; taste(name) drückt eine Taste im Fenster mit dem Fokus."""
    import x11
    liste = x.fenster("mixxx")
    haupt, dialog = x11.haupt_aus(liste), x11.dialog_aus(liste)
    popup = any(f["popup"] for f in liste)
    # Mixxx liest Musik ein: sein weißes Fortschritts-Fenster stünde mitten über den Decks – weg damit, die Leiste sagt Bescheid
    scanner, meldung = x11.scanner_aus(liste), None
    if scanner:
        if scanner["x"] > -2000:
            x.beiseite(scanner["id"], scanner["b"], scanner["h"])
        if not zustand.get("scan"):
            zustand["scan"], meldung = True, "⟳ Mixxx liest neue Musik ein – du kannst weiterspielen"
    elif zustand.pop("scan", False):
        meldung = "✓ Musik eingelesen – neue Titel stehen in der Liste"
    if dialog:
        neu = _dialog["da"] is None or _dialog["da"]["id"] != dialog["id"]
        if neu:
            _dialog.update(da=dialog, seit=jetzt)
        if x.fokus() != dialog["id"] and not popup:
            x.fokus_setzen(dialog["id"])
        if dialog["name"] in DIALOG_SELBST and jetzt - _dialog["seit"] >= DIALOG_WEG_S:
            (taste or dialog_taste)("Return")
            _dialog["seit"] = jetzt
            if DIALOG_SELBST[dialog["name"]] is _OHNE:
                _dialog["danach"] = (jetzt + 6.0, _OHNE)
        if neu:
            return DIALOG_SELBST.get(dialog["name"]) or f"Mixxx fragt: „{dialog['name']}“ – ◀ ▶ wählen, SEL drücken, BACK = weg"
        return None
    _dialog["da"] = None
    if not haupt:
        return meldung
    if _dialog["danach"] and jetzt >= _dialog["danach"][0]:
        text, _dialog["danach"] = _dialog["danach"][1], None
        return text
    b, h = x.groesse()
    # Ohne Fenstermanager öffnet Mixxx sein Fenster in der zuletzt gespeicherten oder einer Standardgröße (z. B. 667 × 440) –
    # dann bliebe rechts und unten ein leerer Rand. Nur das Hauptfenster, nie ein Dialog.
    if (haupt["x"], haupt["y"], haupt["b"], haupt["h"]) != (0, 0, b, h) and jetzt >= zustand.get("einpassen_ab", 0):
        zustand["einpassen_ab"] = jetzt + 2.0
        x.einpassen(haupt["id"], b, h)
        log("Mixxx-Fenster auf ganzen Bildschirm gezogen")
    # Ohne Fenstermanager folgt die Tastatur dem Mauszeiger. Liegt er nach einem Tipp auf dem ☰-Knopf, der Leiste oder dem Menü,
    # verliert Mixxx den Fokus – dann scrollt der BROWSE-Knopf am DDJ nicht mehr durch die Titel. Darum: zurück auf Mixxx.
    if jetzt >= zustand.get("fokus_ab", 0):
        zustand["fokus_ab"] = jetzt + 0.9
        f = x.fokus()
        if f != haupt["id"] and (not any(w["id"] == f for w in liste) or (scanner and f == scanner["id"])):
            x.fokus_setzen(haupt["id"])
    return meldung


def dialog_taste(name):
    """Taste in den Mixxx-Dialog, der gerade den Fokus hat (Return, Escape, Left, Right)."""
    subprocess.Popen(["xdotool", "key", "--clearmodifiers", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     env=dict(os.environ, DISPLAY=os.environ.get("DISPLAY", ":0")))


DIALOG_TASTEN = {"SEL": "Return", "DREH1": "Return", "DREH2": "Return", "DREH3": "Return", "DREH4": "Return",
                 "LEFT": "Left", "RIGHT": "Right", "UP": "Left", "DOWN": "Right", "BACK": "Escape"}


def fenster_waechter():
    import x11
    marke, zustand = False, {}
    while True:
        time.sleep(0.25)
        try:
            x = x11.x11()
            if x is None:
                time.sleep(1.0)
                continue
            if not marke and x11.haupt_aus(x.fenster("mixxx")):
                marke = True
                fenster_marke()
            text = fenster_schritt(x, zustand, time.monotonic())
            if text:
                if _dialog["da"]:
                    log("Mixxx-Dialog:", _dialog["da"]["name"])
                an_hud("T|" + text)
        except Exception as e:
            log("Fenster-Wächter:", e)
            time.sleep(10)


def ddj_da():
    try:
        out = subprocess.run(["amidi", "-l"], capture_output=True, text=True, timeout=4).stdout
    except Exception:
        return None
    return bool(re.search(r"DDJ", out, re.I))


def ddj_beim_start():
    """War der DDJ da, als Mixxx (zuletzt) gestartet ist? Das schreibt dj-sitzung.sh. Nur dann zählt ein „neu
    erkannter“ DDJ wirklich als neu – ein DDJ, den Mixxx schon beim Start hatte, löst nie einen Neustart aus."""
    try:
        with open("/run/zynsimple-dj-ddj-start", encoding="utf-8") as f:
            return f.read().strip() == "1"
    except OSError:
        return ddj_da()


def ddj_waechter(clock):
    """Mixxx erkennt Controller nur beim Start. Wird der DDJ erst danach (oder neu) eingesteckt,
    startet das DJ-Pult Mixxx kurz neu, damit er wieder steuert – außer es läuft gerade Musik."""
    time.sleep(25)                               # Mixxx erst fertig starten lassen
    vorher = ddj_beim_start()
    gemeldet = False
    while True:
        time.sleep(3)
        jetzt = ddj_da()
        if jetzt is None:
            continue
        if jetzt and not vorher:
            # Mixxx nur neu starten, wenn in dieser Sitzung noch nie Musik lief – nie mitten im Set
            if getattr(clock, "musik", False) or getattr(clock, "je_musik", False):
                if not gemeldet:
                    an_hud("T|🎛 DDJ erkannt – damit er steuert: ☰ → „USB-Stick neu einlesen“ (startet Mixxx neu, Musik stoppt)")
                    gemeldet = True
                vorher = jetzt
                continue
            log("DDJ neu eingesteckt → Mixxx startet neu")
            an_hud("T|🎛 DDJ erkannt – DJ-Pult lädt neu …")
            subprocess.Popen([BEFEHL, "neu-einlesen"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
            time.sleep(30)                       # Mixxx neu starten lassen
            vorher = ddj_beim_start()
            continue
        vorher = jetzt
        gemeldet = False


def strom_waechter():
    """Unterspannung (zu schwaches Netzteil, leerer Akku) melden und Daten auf die Karte schreiben."""
    gemeldet = 0.0
    while True:
        time.sleep(5)
        try:
            out = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=5).stdout
            wert = int(out.strip().split("=")[1], 16)
        except Exception:
            continue
        if wert & 0x1 and time.monotonic() - gemeldet > 30:
            gemeldet = time.monotonic()
            subprocess.call(["sync"])
            an_hud("T|⚡ Strom zu schwach! Netzteil oder Akku prüfen – Aufnahme und Einstellungen sind gesichert")


# ---------------------------------------------------------------------------------------------------------
# LEDs
# ---------------------------------------------------------------------------------------------------------
class Leds:
    def __init__(self):
        self.pix = None
        self.stand = {n: 0 for n in LED_NR}
        try:
            import board
            import neopixel_spi as neopixel
            self.pix = neopixel.NeoPixel_SPI(board.SPI(), 20, pixel_order=neopixel.GRB, auto_write=False,
                                             frequency=6400000)
        except Exception as e:
            log("LEDs nicht verfügbar:", e)
        self.stand["BACK"] = 2
        self.stand["MENU"] = 4
        self.stand["STOP"] = 3
        self.ueber = {}             # Farbe, die den Mixxx-Code übersteuert (REC: Halte-Fortschritt, Puls bei Aufnahme)
        self.rec_code = 0           # was Mixxx für REC meldet (3 = Aufnahme läuft)
        self.menue = False          # DJ-Menü offen: Menü-Tasten + alles andere wie in Mixxx (menue_durchreichen)
        self.gehalten = None        # im Menü gehaltene Ebenen-Taste (dann gilt die ganze Mixxx-Belegung)
        self.tg = None              # zyngemeinsam.tasten (API 2.2) oder None
        self.zeigen()

    def menue_setzen(self, offen, gehalten=None):
        if (bool(offen), gehalten) != (self.menue, self.gehalten):
            self.menue, self.gehalten = bool(offen), gehalten
            self.zeigen()

    def karte(self):
        """EINE Quelle für Licht, Tastenkarte und Echo: {FUNKTION: (beschriftung, rgb)} – in Mixxx die Farben, die das
        Mapping schickt; bei offenem Menü: Menü-Tasten + alles andere wie in Mixxx (zyngemeinsam.tasten)."""
        texte = tb.FUNKTIONEN.get("dj", {})
        k = {}
        for name in LED_NR:
            f = tb.funktion("dj", name) if name in tb.TASTEN["dj"] else name
            rgb = self.ueber.get(name) or FARBE.get(self.stand.get(name, 0), (0, 0, 0))
            k[f] = (texte.get(f, ("",))[0] or {"BACK": "zurück · 3 s Menü", "MENU": "☰ DJ-Menü"}.get(f, f), tuple(rgb))
        if self.menue and self.tg is not None:
            k = self.tg.menue_durchreichen(k, {"MENU": ("☰ Menü zu", self.tg.GOLD)}, gehalten=self.gehalten)
        return k

    def ueber_setzen(self, name, rgb):
        """ADMIN + REC 5 s halten: eigene Farbe (oder None = wieder die von Mixxx). Nur Änderungen gehen an die LEDs."""
        rgb = tuple(rgb) if rgb else None
        if self.ueber.get(name) != rgb:
            if rgb is None:
                self.ueber.pop(name, None)
            else:
                self.ueber[name] = rgb
            self.zeigen()

    def setzen(self, name, code):
        if name in self.stand and name not in ("BACK", "MENU", "STOP"):
            self.stand[name] = code
            self.zeigen()

    def zeigen(self):
        if self.pix is None:
            return
        try:
            k = self.karte()
            for f, e in k.items():
                name = tb.taste("dj", f) if f in tb.TASTEN["dj"] else f
                if name in LED_NR:
                    self.pix[LED_NR[name]] = tuple(int(x) for x in e[1][:3])
            for name, i in LED_NR.items():
                f = tb.funktion("dj", name) if name in tb.TASTEN["dj"] else name
                if f not in k:
                    self.pix[i] = (0, 0, 0)
            self.pix.show()
        except Exception:
            pass


# ---------------------------------------------------------------------------------------------------------
def menue_python():
    """Ein Python mit Tk. Einmal gesucht, dann gemerkt – die Probe dauert auf dem Pi 0,2 s, und so lange stünde bei jedem
    Öffnen des Menüs die Tastenabfrage."""
    if not _menue.get("python"):
        for py in ("/zynthian/venv/bin/python3", "/usr/bin/python3"):
            if os.path.exists(py) and subprocess.call([py, "-c", "import tkinter"], stderr=subprocess.DEVNULL) == 0:
                _menue["python"] = py
                break
    return _menue.get("python")


def menue_zeigen(seite=""):
    """System-Menü über Mixxx legen (BACK 3 s) – mit seite="ordner" gleich die 📁 Ordner."""
    p = _menue["proc"]
    if p is not None and p.poll() is None:
        if seite:
            an_menue("SEITE:" + seite)
        return
    py = menue_python()
    if py:
        _menue["proc"] = subprocess.Popen([py, os.path.join(HIER, "dj-menue.py")] + ([seite] if seite else []),
                                          env=dict(os.environ, DISPLAY=":0"))
        return
    umschalten("zynthian")      # ohne Tk: wie früher direkt zurück zum Zynthian


MENUE_SOCK = "/tmp/zynsimple-dj-menue.sock"
_sock = {"s": None}


def an_menue(ereignis):
    """Taste ans offene DJ-Menü schicken. False, wenn kein Menü offen ist."""
    import socket
    if not os.path.exists(MENUE_SOCK):
        return False
    if _sock["s"] is None:
        _sock["s"] = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    try:
        _sock["s"].sendto(ereignis.encode(), MENUE_SOCK)
        return True
    except OSError:
        return False


def menue_offen():
    return os.path.exists(MENUE_SOCK) and an_menue("PING")


NAV = {"UP": "UP", "DOWN": "DOWN", "LEFT": "LEFT", "RIGHT": "RIGHT", "SEL": "SEL",
       "DREH1": "SEL", "DREH2": "SEL", "DREH3": "SEL", "DREH4": "SEL", "PLAY": "SEL"}


def umschalten(ziel):
    if ziel == "menue":
        return menue_zeigen()
    if ziel == "imres" and not os.path.exists(IMRES):
        return
    log("wechsle zu", ziel)
    cmd = [BEFEHL, ziel]
    if subprocess.call(["which", "systemd-run"], stdout=subprocess.DEVNULL) == 0:
        cmd = ["systemd-run", "--no-block", "--collect", "--quiet"] + cmd
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


HUD_SOCK = "/tmp/zynsimple-dj-hud.sock"
_hud = {"s": None}


DECKS = "/run/zynsimple-decks.json"


FOKUS = "/run/zynsimple-dj-fokus"


def fokus_merken(text):
    """Welcher Bereich von Mixxx die Tastatur hat (1 Suchfeld, 3 Titelliste) – darauf wartet bibliothek.py beim Tippen."""
    try:
        with open(FOKUS + ".neu", "w") as f:
            f.write(f"{text} {time.time():.3f}")
        os.replace(FOKUS + ".neu", FOKUS)
    except OSError:
        pass


def decks_merken(text):
    """„1|dauer|stelle|play|bpm|tempo;2|…“ von Mixxx (bpm = des Titels, tempo = gerade gespielt) → Datei für die Wiederaufnahme nach einem Absturz."""
    try:
        d = {"zeit": time.time()}
        for teil in text.split(";"):
            nr, dauer, pos, play, bpm, *mehr = teil.split("|")
            if float(dauer) > 0:
                d["d" + nr] = {"dauer": float(dauer), "pos": float(pos), "play": play == "1", "bpm": float(bpm),
                               "tempo": float(mehr[0]) if mehr else float(bpm)}
        with open(DECKS + ".neu", "w") as f:
            json.dump(d, f)
        os.replace(DECKS + ".neu", DECKS)
    except Exception:
        pass


def regler_merken(text):
    """Eigene Belegung der Drehregler (Regler halten + drehen) – beim nächsten Start lädt Mixxx sie wieder."""
    try:
        d = json.loads(text)
        if isinstance(d, dict):
            sicher.json_schreiben(REGLER_DATEI, d)
    except Exception as e:
        log("Regler-Belegung:", e)


def uebergang_merken(text):
    """Länge des Übergangs (MIXER halten + Regler drehen) – beim nächsten Start von Mixxx wieder dieselbe."""
    try:
        takte = int(text)
        if takte in (4, 8, 16, 32):
            with sicher.sperre(UEBERGANG_DATEI):     # dieselbe Datei ändert auch ☰ → ⚙ Einstellungen (dj_einstellungen.py)
                sicher.json_schreiben(UEBERGANG_DATEI, {"takte": takte}, ascii=True)
    except Exception as e:
        log("Übergang:", e)


def pads_merken(text):
    """Belegung der Pad-Effekte (Pad halten + Regler drehen) – dj/pads.py prüft und speichert sie."""
    try:
        sys.path.insert(0, HIER)
        import pads
        pads.speichern(json.loads(text))
    except Exception as e:
        log("Pad-Belegung:", e)


def ton_merken(text):
    """Warum gerade nichts zu hören ist (leer = alles gut) – zeigt das DJ-Menü unter „Kein Ton?“."""
    try:
        with open(TON_DATEI, "w", encoding="utf-8") as f:
            f.write(text)
    except OSError:
        pass


def an_hud(text):
    """Text an die Hinweisleiste (dj-hud.py) – z. B. „T|Filter A: 62 %“ oder „E|EFFEKTE|0|1“."""
    import socket
    if not os.path.exists(HUD_SOCK):
        return
    if _hud["s"] is None:
        _hud["s"] = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    try:
        _hud["s"].sendto(text.encode("utf-8"), HUD_SOCK)
    except OSError:
        pass


def mixxx_lesen(v, clock, leds):
    """Nachrichten von Mixxx: LEDs, Tempo, Takt, Texte für die Hinweisleiste (SysEx)."""
    puffer = []
    sysex = None
    bpm_msb = 0
    while True:
        if v.fd is None:
            time.sleep(1)
            continue
        r, _, _ = select.select([v.fd], [], [], 1.0)
        if not r:
            continue
        try:
            daten = os.read(v.fd, 256)
        except OSError:
            time.sleep(0.1)
            continue
        for b in daten:
            if b >= 0xF8:
                continue
            if b == 0xF0:
                sysex = []
                continue
            if sysex is not None:
                if b == 0xF7:
                    # F0 7D <Zeichen als je zwei 7-Bit-Bytes> F7
                    if sysex[:1] == [0x7D]:
                        roh = sysex[1:]
                        text = "".join(chr((roh[i] << 7) | roh[i + 1]) for i in range(0, len(roh) - 1, 2))
                        if text.startswith("S|"):
                            decks_merken(text[2:])
                        elif text.startswith("F|"):
                            fokus_merken(text[2:])
                        elif text.startswith("K|"):
                            regler_merken(text[2:])
                        elif text.startswith("P|"):
                            pads_merken(text[2:])
                        elif text.startswith("U|"):
                            uebergang_merken(text[2:])
                        elif text.startswith("O|"):          # ALT + ZS3: 📁 Ordner · ALT + SEL: 🎯 Passt als Nächstes
                            menue_zeigen(text[2:] if text[2:] in ("ordner", "naechster") else "ordner")
                        else:
                            if text.startswith("W|"):
                                ton_merken(text[2:])
                            an_hud(text)
                    sysex = None
                elif b & 0x80:
                    sysex = None
                else:
                    sysex.append(b)
                    if len(sysex) > 1200:
                        sysex = None
                continue
            if b & 0x80:
                puffer = [b]
            else:
                puffer.append(b)
            if len(puffer) == 3:
                st, d1, d2 = puffer
                puffer = [st]            # running status
                typ = st & 0xF0
                if typ == 0x90:
                    name = TASTEN.get(d1)
                    if name == "REC":
                        leds.rec_code = d2              # 3 = Aufnahme läuft (für den Puls beim REC-Halten)
                    if name:
                        leds.setzen(tb.taste("dj", name) if name in tb.TASTEN["dj"] else name, d2)
                elif typ == 0xB0:
                    if d1 == 100:
                        bpm_msb = d2
                    elif d1 == 101:
                        with clock.lock:
                            clock.bpm = ((bpm_msb << 7) | d2) / 10.0
                    elif d1 == 102 and d2:
                        clock.takt()
                    elif d1 == 103:
                        with clock.lock:
                            clock.spielt = d2 > 0
                    elif d1 == 104:
                        clock.musik = d2 > 0
                        if d2 > 0:
                            clock.je_musik = True


MENUE_NAV = {"UP": "UP", "DOWN": "DOWN", "LEFT": "LEFT", "RIGHT": "RIGHT", "SEL": "SEL", "DREH1": "SEL"}
_ZG_TASTEN = {}


def weiche_tg():
    """zyngemeinsam.tasten mit „Menü durchreichen“ (API 2.2) oder None (dann wie bisher: alles ans Menü)."""
    if "m" not in _ZG_TASTEN:
        try:
            import zg
            m = zg.modul("tasten", 2)
            _ZG_TASTEN["m"] = m if getattr(m, "HAT_MENUE_DURCHREICHEN", False) else None
        except Exception as e:
            log("Menü-Weiche:", e)
            _ZG_TASTEN["m"] = None
    return _ZG_TASTEN["m"]


def menue_weiche_laden():
    tg = weiche_tg()
    return tg.MenueWeiche() if tg is not None else None


class MenueWeg:
    """Tasten und Regler bei offenem DJ-Menü verteilen (Regel: zyngemeinsam.tasten.MenueWeiche):
    ▲ ▼ ◀ ▶, SEL, Regler 1 → Menü · alles andere → Mixxx (an_seite) · Ebenen-Taste nur angetippt → nichts (Echo).
    an_menue(text) schickt ans Menü, an_seite(name, an) an Mixxx, karte() liefert die Beschriftungen fürs Tasten-Echo."""

    def __init__(self, weiche, an_menue_, an_seite, karte):
        self.weiche, self.an_menue, self.an_seite, self.karte = weiche, an_menue_, an_seite, karte

    def _echo(self, n):
        try:
            e = self.karte().get(n)
        except Exception:
            e = None
        if e and e[0]:
            self.an_menue(f"ECHO:{n}: {e[0]}")

    def druck(self, name):
        for ziel, n, an in self.weiche.druck(name):
            if ziel == "menue":
                if n in MENUE_NAV:
                    self.an_menue(MENUE_NAV[n])
            else:
                self.an_seite(n, True)
                self._echo(n)

    def los(self, name):
        for ziel, n, an in self.weiche.los(name):
            if ziel == "menue" and n in ("UP", "DOWN"):
                self.an_menue(f"LOS:{n}")           # Pfeil losgelassen: das Menü hört auf zu rollen
            elif ziel == "seite":
                self.an_seite(n, False)
            elif ziel == "angetippt":
                self.an_menue(f"ECHO:{n}: im Menü nur halten + Taste · MENU schließt das Menü")

    def drehen(self, nr, d, an_regler):
        """an_regler(nr, d): Regler an Mixxx (über den Hotkey-Erkenner)."""
        for ziel, n, an in self.weiche.drehen(nr):
            if ziel == "menue":
                self.an_menue(f"DREH:{int(d)}")
            elif n.startswith("DREH"):
                an_regler(nr, int(d))
            else:
                self.an_seite(n, True)              # Druck einer gehaltenen Ebenen-Taste nachholen
                self._echo(n)


def karte_text(karte, gehalten=None):
    """Tastenkarte fürs DJ-Menü (eine Zeile JSON): {"titel", "tasten": {TASTE: [text, "#rrggbb"]}}"""
    t = {n: [str(e[0])[:40], "#%02x%02x%02x" % tuple(max(0, min(255, int(x))) for x in e[1][:3])]
         for n, e in karte.items() if e}
    return json.dumps({"titel": f"{gehalten} gehalten – so wirken die Tasten" if gehalten else "Tasten", "tasten": t},
                      ensure_ascii=False)


NOTAUSGANG_S = 10.0                  # BACK so lange halten = zurück ins Mischpult, auch wenn etwas hängt


def notausgang(wer, dienst):
    """BACK 10 s: losgelöst ins Mischpult wechseln – dieser Helfer wird dabei mit seiner App beendet."""
    befehl = "/usr/local/bin/zynsimple-notfall"
    cmd = [befehl, wer] if os.path.exists(befehl) else ["/bin/sh", "-c", f"systemctl stop {dienst}; systemctl start zynthian"]
    try:
        subprocess.Popen(["systemd-run", "--no-block", "--collect", "--quiet", f"--unit=zynsimple-notfall-{os.getpid()}"] + cmd,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        try:
            subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass


def _probe_anbinden(thru, s):
    """„Probe mitschreiben“ (zyngemeinsam.probe) gilt auch im DJ-Pult: was an der DIN-Buchse ankommt und was das Thru
    weitergibt, wird gezählt (nur Speicher); ein Faden schreibt mit, solange eine Probe läuft (sonst ein Dateiblick / 5 s)."""
    try:
        import zg
        pr = zg.modul("probe", 2)
        if pr is None:
            return
        thru.mitlesen = lambda richtung, n: (pr.midi_ein if richtung == "ein" else pr.midi_aus)("din", n)
        pr.mitschreiber("DJ-Pult", zustand=lambda: {
            "fest": {"dj_thru": "an" if thru.noten else "aus", "dj_thru_buchse": "offen" if thru.fd is not None else "zu",
                     "dj_thru_kanaele": f"rein {thru.kanal_ein or 'alle'} → raus {thru.kanal_aus or 'wie gekommen'}",
                     "dj_takt": s.get("takt", "")},
            "zaehler": {"thru_n": thru.zahl}})
    except Exception as e:
        log("Probe mitschreiben:", e)


def main():
    scharf = {}                     # Wechsel, die nach einer Nachfrage bestätigt werden dürfen (Ziel → bis wann)
    s = einstellungen()
    v = Virtuell()
    clock = Clock(s["takt"] == "senden")
    # MIDI-Thru an der DIN-Buchse (Handpan/Keytar → Streichfett): die Zynthian-Oberfläche (ttymidi) läuft hier nicht.
    # EIN Leser an der Buchse: läuft das Thru, bekommt der Takt-Folger (ClockEin) die Clock-Bytes von ihm.
    thru_laeuft = False
    # Takt durchreichen (MIDI-Weg, 11.54): Clock/Start/Stop vom DIN-Eingang gehen am Ausgang weiter – nur, wenn das
    # DJ-Pult nicht selbst den Takt schickt (sonst lägen zwei Takte auf der Leitung).
    takt_durch = False
    try:
        import zg
        _mw = zg.modul("midiweg", 2)
        takt_durch = bool(_mw and _mw.takt_durch()) and s["takt"] != "senden"
    except Exception as e:
        log("Takt durchreichen:", e)
    takt_ein = ClockEin(v, din_ueber_thru=bool(s.get("din_thru", True) or takt_durch)) if s["takt"] == "folgen" else None
    if (s.get("din_thru", True) or takt_durch) and os.path.exists(os.environ.get("DJ_DIN", "/dev/ttyAMA0")):
        try:
            import din_thru
            thru = din_thru.DinThru(os.environ.get("DJ_DIN", "/dev/ttyAMA0"), melden=log,
                                    kanal_ein=s.get("thru_kanal_ein", 0), kanal_aus=s.get("thru_kanal_aus", 0),
                                    takt_durch=takt_durch, noten=bool(s.get("din_thru", True)),
                                    bei_takt=takt_ein.takt_byte if takt_ein else None)
            _probe_anbinden(thru, s)
            thru.start()                                                                  # wartet, bis ttymidi weg ist
            thru_laeuft = True
        except Exception as e:
            log("DIN-Thru:", e)
    if takt_ein is not None and takt_ein.din_ueber_thru and not thru_laeuft:
        log("DIN-Thru läuft nicht – Takt nur über USB")
    leds = Leds()
    threading.Thread(target=mixxx_lesen, args=(v, clock, leds), daemon=True).start()
    threading.Thread(target=befehle_empfangen, args=(v,), daemon=True).start()
    threading.Thread(target=strom_waechter, daemon=True).start()
    threading.Thread(target=fenster_waechter, daemon=True).start()
    threading.Thread(target=menue_python, daemon=True).start()
    threading.Thread(target=ddj_waechter, args=(clock,), daemon=True).start()
    try:
        lib = ctypes.cdll.LoadLibrary(LIB)
    except OSError as e:
        log("zyncore nicht gefunden – keine Tasten:", e)
        while True:
            time.sleep(60)
    lib.get_zynswitch.restype = ctypes.c_int
    lib.get_value_zynpot.restype = ctypes.c_int32
    if not lib.init_zyncontrol():
        log("zyncontrol ließ sich nicht starten")
        while True:
            time.sleep(60)
    try:
        npots = lib.get_num_zynpots()
    except Exception:
        npots = 4
    for i in range(npots):
        try:
            lib.setup_behaviour_zynpot(i, 0)
        except Exception:
            pass
    try:
        letzter = lib.get_last_zynswitch_index()
    except Exception:
        letzter = 27
    log("bereit:", letzter + 1, "Schalter,", npots, "Drehregler")
    seit = {}                       # gedrückte Tasten (idx → seit wann) – auch für ADMIN + REC
    erledigt = set()
    notaus = set()
    gesperrt = set()
    benutzt = set()                 # gehaltene Tasten, während derer etwas anderes bedient wurde
    erk = kombis.Erkenner("dj")
    ids = kombis.dj_ids()
    kombi_benutzt = set()           # Tasten, die Teil einer ausgelösten Kombination waren
    import rec_halten               # ADMIN + REC 5 s halten = Set-Aufnahme an/aus (globale Regel, nie ein versehentlicher Druck)

    def rec_an_mixxx():
        if "aufnahme" in ids:
            n_ = ids.index("aufnahme")
            v.send(0xB0, 119, n_)
            v.send(0xB0, 120, n_)
    rec = rec_halten.RecHalten(rec_an_mixxx, hud=an_hud, darf=lambda: not dauertest_laeuft(),
                               partner=lambda: any(TASTEN.get(i_ - 3) == "MENU" for i_ in seit))
    rec_led = {"taste": "REC", "t": 0.0, "n": 0}
    # „Der Beat bleibt in der Hand“: bei offenem DJ-Menü gehören nur ▲ ▼ ◀ ▶, SEL, BACK, MENU und Regler 1 dem Menü –
    # alles andere (F1–F4, ALT …, PLAY, STOP, TEMPO, REC, Ebenen-Tasten gehalten, Regler 2–4) wirkt weiter auf Mixxx.
    weiche = menue_weiche_laden()
    leds.tg = weiche_tg()
    weiche_idx = set()              # Tasten, deren Druck über die Weiche lief (ihr Loslassen auch)
    mz = {"offen": False, "t": 0.0, "karte_ab": None, "karte_an": False}

    def an_seite(n, an):
        """Taste an Mixxx, als wäre das Menü zu (über den Hotkey-Erkenner wie sonst auch)."""
        if n.startswith("DREH"):
            v.send(0x90 if an else 0x80, NUMMER[n], 127 if an else 0)
        else:
            ausgeben(erk.druck(n, an, time.monotonic()))

    weg = MenueWeg(weiche, an_menue, an_seite, leds.karte) if weiche is not None else None

    def ausgeben(ereignisse):
        """Was der Kombi-Erkenner sagt, an Mixxx (oder ans Menü) weitergeben."""
        for e in ereignisse:
            art = e[0]
            if art == "taste":
                n, an = e[1], e[2]
                if n == "REC":                      # REC geht nicht an Mixxx: erst 5 s halten = Aufnahme an/aus
                    if an:
                        rec.druck("REC")
                    else:
                        rec.los()
                    continue
                if n == "MENU":                     # MENU wertet der Helfer selbst aus (beim Loslassen)
                    if not an:
                        if n in kombi_benutzt:
                            kombi_benutzt.discard(n)
                        elif not an_menue("BACK"):
                            menue_zeigen()
                    continue
                if not an:
                    kombi_benutzt.discard(n)
                v.send(0x90 if an else 0x80, NUMMER[n], 127 if an else 0)
            elif art == "benutzt":
                kombi_benutzt.add(e[1])
                if e[1] in NUMMER:
                    v.send(0xB0, 121, NUMMER[e[1]])
            elif art == "aktion":
                if e[1] == "aufnahme":              # eigener Hotkey „Set aufnehmen“: ebenfalls erst nach 5 s Halten
                    if e[2]:
                        rec.druck(None)
                    else:
                        rec.los()
                    continue
                if e[1] in ids:
                    v.send(0xB0, 119 if e[2] else 120, ids.index(e[1]))
            elif art == "drehen":
                if e[1] in ids:
                    v.send(0xB0, 122, ids.index(e[1]))
                    v.send(0xB0, 123, max(1, min(127, 64 + int(e[2]))))
            elif art == "regler":
                v.send(0xB0, e[1], max(1, min(127, 64 + int(e[2]))))

    while True:
        jetzt = time.monotonic()
        for idx in range(4, letzter + 1):
            nr = idx - 3
            name = TASTEN.get(nr)
            if not name:
                continue
            if name in tb.TASTEN["dj"]:
                name = tb.funktion("dj", name)        # umbelegt? dann zählt die Funktion, nicht die Taste
                nr = NUMMER[name]
            d = lib.get_zynswitch(idx, 20 * 1000000)
            if d == 0:
                if idx not in seit:
                    if name != "REC":
                        rec.andere(name, jetzt)     # andere Taste, während REC gehalten wird: Aufnahme-Halten bricht ab
                    benutzt.update(seit)            # andere Taste gedrückt → gehaltene Tasten sind „benutzt“
                    seit[idx] = jetzt
                    if name in ("MENU", "REC") and {"MENU", "REC"} <= {TASTEN.get(i_ - 3) for i_ in seit}:
                        kombi_benutzt.add("MENU")   # ADMIN + REC = aufnehmen: beim Loslassen von ADMIN geht kein Menü auf
                    # Menü offen? Dann steuern die Tasten das Menü, nicht Mixxx
                    if menue_offen() and name != "BACK" and os.path.exists(kombis.LERNEN):
                        an_menue(f"K:{name}:1")         # Hotkey belegen: rohe Tasten ans Menü
                        gesperrt.add(idx)
                    elif _dialog["da"] is not None and name in DIALOG_TASTEN and not menue_offen():
                        dialog_taste(DIALOG_TASTEN[name])   # Mixxx fragt etwas: ◀ ▶, SEL und BACK gehören der Frage
                        gesperrt.add(idx)
                    elif weg is not None and name not in SELBST and menue_offen():
                        weiche_idx.add(idx)
                        weg.druck(name)
                        if weiche.wartend and mz["karte_ab"] is None:
                            mz["karte_ab"] = jetzt + 0.22  # Ebenen-Taste länger gehalten → Tastenkarte im Menü
                    elif menue_offen():
                        erk.los()
                        if name in NAV:
                            an_menue(NAV[name])
                        if name not in SELBST:
                            gesperrt.add(idx)
                    elif name.startswith("DREH"):
                        v.send(0x90, nr, 127)
                    elif name != "BACK":
                        ausgeben(erk.druck(name, True, jetzt))
            elif d > 0:
                rec_led["bedient"] = jetzt
                t0_ = seit.pop(idx, None)
                kurz = t0_ is not None and idx not in erledigt
                erledigt.discard(idx)
                benutzt.discard(idx)
                if idx in weiche_idx:
                    weiche_idx.discard(idx)
                    weg.los(name)
                elif idx in gesperrt:
                    gesperrt.discard(idx)
                    if os.path.exists(kombis.LERNEN):
                        an_menue(f"K:{name}:0")
                    elif name in ("UP", "DOWN"):        # Pfeil losgelassen: das Menü hört auf zu rollen
                        an_menue(f"LOS:{name}")
                elif name.startswith("DREH"):
                    v.send(0x80, nr, 0)
                elif name != "BACK":
                    ausgeben(erk.druck(name, False, jetzt))
                elif kurz:
                    an_menue("BACK")                    # BACK kurz: im Menü zurück / Menü schließen
            t0 = seit.get(idx)
            if t0 is None:
                notaus.discard(idx)
            elif name == "BACK" and idx not in notaus and jetzt - t0 >= NOTAUSGANG_S:
                notaus.add(idx)
                an_hud("T|⏏ Notausgang: zurück ins Mischpult …")
                notausgang("dj", "zynsimple-dj")
            if t0 is not None and name in HALTEN and idx not in erledigt and idx not in benutzt \
                    and jetzt - t0 >= HALTEN[name][0]:
                erledigt.add(idx)
                ziel = HALTEN[name][1]
                if dauertest_laeuft():              # BACK lange halten beendet den Dauertest (statt das Menü zu öffnen)
                    try:
                        open("/run/zynsimple-dauertest.stopp", "w").close()
                    except OSError:
                        pass
                    an_hud("T|Dauertest wird beendet – der Bericht kommt gleich")
                    continue
                musik = getattr(clock, "musik", False)
                if ziel in ("imres", "zynthian") and musik and scharf.get(ziel, 0) < jetzt:
                    # Musik läuft: ein Wechsel würde sie abbrechen → erst nachfragen (noch einmal halten = ja)
                    scharf[ziel] = jetzt + 8
                    wohin = "Barden Beats" if ziel == "imres" else "ins Mischpult"
                    an_hud(f"T|⚠ Musik läuft! Wirklich {'zu ' if ziel == 'imres' else ''}{wohin}? "
                           f"{name} noch einmal 1,5 s halten – sonst einfach weiterspielen")
                else:
                    scharf.pop(ziel, None)
                    umschalten(ziel)
        while not DT_EINGABE.empty():
            try:
                art_, a1, a2 = DT_EINGABE.get_nowait()
            except queue.Empty:
                break
            if art_ == "T":
                if a1.startswith("DREH"):
                    v.send(0x90 if a2 else 0x80, NUMMER[a1], 127 if a2 else 0)
                else:
                    ausgeben(erk.druck(a1, a2, jetzt))
            else:
                ausgeben(erk.drehen(a1, a2, jetzt))
        if erk.wartet():
            ausgeben(erk.tick(jetzt))
        if weiche is not None and jetzt - mz["t"] > 0.25:
            mz["t"] = jetzt
            offen = os.path.exists(MENUE_SOCK)      # nur nachsehen (kein PING): 4 × je Sekunde
            if offen != mz["offen"]:
                mz["offen"] = offen
                weiche.zuruecksetzen()              # Menü auf/zu: zurückgehaltene Ebenen-Drücke verfallen
            geh = weiche.ebene_gehalten() if offen else None
            leds.menue_setzen(offen, geh)
            if mz["karte_ab"] is not None and jetzt >= mz["karte_ab"] and weiche.wartend and offen and not mz["karte_an"]:
                mz["karte_an"] = True
                an_menue("KARTE:" + karte_text(leds.karte(), weiche.ebene_gehalten()))
            if geh is None:
                mz["karte_ab"] = None
                if mz["karte_an"]:
                    mz["karte_an"] = False
                    an_menue("KARTE:")
        if jetzt - rec_led.get("z", 0.0) >= 0.032:   # REC-Licht ≈ 30 × je Sekunde: Fortschritt, Blinken, Puls bei Aufnahme
            rec_led["z"] = jetzt
            if jetzt - rec_led["t"] > 2.0:
                rec_led["t"] = jetzt
                try:
                    rec_led["taste"] = tb.taste("dj", "REC")
                except Exception:
                    rec_led["taste"] = "REC"
            rec.laeuft = leds.rec_code == 3
            leds.ueber_setzen(rec_led["taste"], rec.tick(jetzt))
        for i in range(npots):
            d = lib.get_value_zynpot(i)
            if d:
                rec_led["bedient"] = jetzt
                rec.andere(None, jetzt)             # Regler während REC gehalten wird: abbrechen
                benutzt.update(seit)                # gedreht, während eine Taste gehalten wird
                if menue_offen() and os.path.exists(kombis.LERNEN):
                    an_menue(f"KD:{i + 1}:{int(d)}")
                elif weg is not None and menue_offen():
                    weg.drehen(i + 1, int(d), lambda nr, dd: ausgeben(erk.drehen(nr, dd, time.monotonic())))
                elif menue_offen():
                    an_menue(f"DREH:{int(d)}")
                else:
                    ausgeben(erk.drehen(i + 1, int(d), jetzt))
        # Abfragetakt: 8 ms, solange bedient wird (gehaltene Taste, Regler, Menü-Weiche wartet, REC-Halten) und ½ s
        # danach – sonst 12 ms. Der Helfer lief immer mit 8 ms (~5 % eines Kerns, Wache Dez. 2026).
        if seit or erk.wartet() or (weiche is not None and weiche.wartend) or rec.laeuft:
            rec_led["bedient"] = jetzt
        time.sleep(0.008 if jetzt - rec_led.get("bedient", 0.0) < 0.5 else 0.012)


if __name__ == "__main__":
    main()
