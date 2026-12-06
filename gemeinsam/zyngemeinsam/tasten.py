# -*- coding: utf-8 -*-
"""
zyngemeinsam.tasten – Tasten, Drehregler und Tasten-LEDs für alle Apps.

Zwei Teile:
  1. Der Tasten-Helfer (eigener Prozess, Python der Zynthian-Oberfläche – kennt libzyncore und die LEDs):
         python3 -m zyngemeinsam.tasten --app /tmp/tekk-ui.sock --led /tmp/tekk-tasten.sock --name tekk --dienst tekk-maschine
     → an die App:  „T NAME 1|0 zeit“ (Taste), „D nr schritte“ (Drehregler), „T BACK_LANG 1“ (BACK 3 s)
     ← von der App: „L NAME r g b“ (eine LED), „A r g b“ (alle)
     BACK 10 s am Stück = Notausgang ins Mischpult (auch wenn die App hängt).
  2. Für die Oberfläche: Licht(led_sock) schickt LEDs aus EINER Quelle – der karte() der App:
         licht.karte({"PLAY": ("Start", GRUEN), "STOP": ("Stopp", ROT), …})   # nur Änderungen, alle 3 s alles
     Helligkeit über licht.hell (0–1, Einstellung led_hell). Blau wird nie gesendet (ohne_blau()).

Farben: GLUT (Bild) und die festen LED-Farben (Bedeutung immer gleich) – siehe Skill „Zynthian-Apps“.

  3. Seit API 2 die gemeinsame Grund-Karte (tasten-grund.json): PLAY Start/Stop · STOP Panik · REC Aufnahme ·
     TEMPO Tap · BACK kurz zurück / 3 s System / 10 s Notausgang · MENU Menü · ALT Schnellgriffe · F1–F4 Halte-Effekte ·
     PAD/CTRL/MIXER/ZS3 = die vier Fenster der App. Die Takt-Quelle liegt nie auf einer Taste.
         karte = tasten.karte_erben({"F1": ("Drums weg", tasten.ORANGE), …},
                                    fenster={"PAD": "Raster", "CTRL": "Klang", "MIXER": "Mischer", "ZS3": "Spielen"},
                                    aktiv="ZS3", zustand={"spielt": True})
     Die App ergänzt nur ihre Teile; feste Tasten bleiben, außer sie stehen mit Grund in ausnahmen
     (z. B. Bard Hero im Spiel: {"PLAY": "Saite"}). abweichungen(belegung) zeigt, wo eine App noch anders ist.
"""
import ctypes
import os
import socket
import subprocess
import sys
import threading
import time

TASTEN = {1: "MENU", 2: "MIXER", 3: "CTRL", 4: "ZS3", 5: "ALT", 6: "TEMPO", 7: "PAD", 8: "F1", 9: "REC", 10: "STOP",
          11: "PLAY", 12: "F2", 13: "BACK", 14: "UP", 15: "SEL", 16: "F3", 17: "LEFT", 18: "DOWN", 19: "RIGHT", 20: "F4",
          21: "DREH1", 22: "DREH2", 23: "DREH3", 24: "DREH4"}
LED_NR = {"MENU": 0, "MIXER": 1, "CTRL": 2, "ZS3": 3, "F1": 4, "PAD": 5, "TEMPO": 6, "ALT": 7, "REC": 8, "STOP": 9,
          "PLAY": 10, "F2": 11, "F3": 12, "SEL": 13, "UP": 14, "BACK": 15, "LEFT": 16, "DOWN": 17, "RIGHT": 18, "F4": 19}
# Tastenlage am V5 (Reihen von oben) – so auch in jeder Tastenkarte zeichnen
LAGE = [["MENU", "MIXER", "CTRL", "ZS3"], ["ALT", "TEMPO", "PAD", "F1"], ["REC", "STOP", "PLAY", "F2"],
        ["BACK", "UP", "SEL", "F3"], ["LEFT", "DOWN", "RIGHT", "F4"]]
NUMMERN = ["BACK", "UP", "SEL", "F3", "LEFT", "DOWN", "RIGHT", "F4"]       # die acht „Nummern-Tasten“ 1–8

# ---- feste LED-Farben (R, G, B) ----
GOLD = (150, 100, 20)          # gewählt, Navigation, normale Aktion
GRUEN = (0, 140, 40)           # läuft, aktiv, bestätigen
ROT = (160, 10, 10)            # Aufnahme, stumm, zurück/abbrechen, Panik
ORANGE = (160, 60, 0)          # würfeln, Live-Effekt, Rückgängig
VIOLETT = (110, 20, 140)       # ALT / Schnellgriffe
GELB = (140, 120, 0)           # Tempo, Metronom, Solo
ROSA = (160, 30, 70)           # Stotter
WARMWEISS = (120, 110, 90)     # die gerade gehaltene Ebenen-Taste
MATT = (10, 6, 2)              # vorhanden, nicht aktiv
AUS = (0, 0, 0)
BERNSTEIN = (150, 45, 0)       # ZynSimple-Grundfarbe statt Blau
SPUREN = [ROT, ORANGE, GELB, (170, 130, 40), GRUEN, (90, 140, 0), VIOLETT, ROSA]

KUPFER = (140, 60, 20)         # BACK
FARB_NAMEN = {"GOLD": GOLD, "GRUEN": GRUEN, "ROT": ROT, "ORANGE": ORANGE, "VIOLETT": VIOLETT, "GELB": GELB, "ROSA": ROSA,
              "WARMWEISS": WARMWEISS, "MATT": MATT, "AUS": AUS, "BERNSTEIN": BERNSTEIN, "KUPFER": KUPFER}

# ---- Farben im Bild („Glut“) ----
GLUT = {
    "hintergrund": (11, 9, 8), "karte": (24, 19, 15), "karte2": (34, 27, 21), "linie": (58, 46, 36),
    "gold": (232, 176, 74), "gold_hell": (255, 217, 138), "text": (243, 233, 216), "text_matt": (166, 154, 138),
    "glut": (242, 163, 58), "rot": (229, 72, 77), "gruen": (61, 214, 140), "gelb": (245, 217, 10),
    "violett": (176, 74, 208), "orange": (255, 144, 0), "rosa": (255, 96, 150),
}

BACK_LANG_S = 3.0
NOTAUSGANG_S = 10.0


_GRUND = {}


def grund_laden():
    """Die Grund-Karte aus tasten-grund.json (einmal gelesen) → dict"""
    if not _GRUND:
        import json
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tasten-grund.json"), encoding="utf-8") as f:
                _GRUND.update(json.load(f))
        except (OSError, ValueError):
            _GRUND.update({"fest": {}, "halte": {}, "fenster": ["PAD", "CTRL", "MIXER", "ZS3"], "navigation": {},
                           "verboten": ["takt_quelle"]})
    return _GRUND


def grund_karte(fenster=None, aktiv=None, zustand=None, mit_navigation=True):
    """Die Grund-Karte als {TASTE: (beschriftung, rgb)}.
    fenster: {"PAD": "Raster", …} – Namen der vier Fenster der App (fehlende = aus) · aktiv: Taste des offenen Fensters
    zustand: {"spielt": bool, "aufnahme": bool, "alt": bool} – hell = läuft/gewählt, matt = möglich"""
    g = grund_laden()
    z = zustand or {}
    k = {}
    for taste, e in g.get("fest", {}).items():
        rgb = FARB_NAMEN.get(e.get("farbe"), GOLD)
        an = (taste == "PLAY" and z.get("spielt")) or (taste == "REC" and z.get("aufnahme")) or (taste == "ALT" and z.get("alt"))
        k[taste] = (e.get("text", taste), rgb if an or taste in ("STOP", "BACK", "MENU", "TEMPO") else matt(rgb, 0.35))
    for taste, e in g.get("halte", {}).items():
        k[taste] = (e.get("text", taste), matt(FARB_NAMEN.get(e.get("farbe"), ORANGE), 0.45))
    for taste in g.get("fenster", []):
        name = (fenster or {}).get(taste)
        if name:
            k[taste] = (name, GOLD if taste == aktiv else matt(GOLD, 0.3))
    if mit_navigation:
        for taste, e in g.get("navigation", {}).items():
            k[taste] = (e.get("text", taste), matt(FARB_NAMEN.get(e.get("farbe"), GOLD), 0.45))
    return k


def karte_erben(eigene=None, fenster=None, aktiv=None, zustand=None, ausnahmen=None, mit_navigation=True):
    """karte() einer App = Grund-Karte + eigene Teile. Feste Tasten (PLAY, STOP, REC, TEMPO, BACK, MENU, ALT) behalten
    ihre Grund-Bedeutung; nur was in ausnahmen steht ({TASTE: Grund}), darf die App dort anders belegen.
    Alles andere (F1–F4, Fenster, Pfeile, SEL) überschreibt die App frei; None als Wert = Taste aus."""
    k = grund_karte(fenster, aktiv, zustand, mit_navigation)
    fest = set(grund_laden().get("fest", {}))
    for taste, wert in (eigene or {}).items():
        if taste in fest and taste not in (ausnahmen or {}):
            continue
        if wert is None:
            k.pop(taste, None)
        else:
            k[taste] = wert
    return k


def abweichungen(belegung):
    """belegung: {TASTE: aktion} einer App → [(taste, soll, ist)] wo sie von der Grund-Karte abweicht (feste Tasten)
    plus jede Taste mit einer verbotenen Aktion (Takt-Quelle umschalten)."""
    g = grund_laden()
    erg = []
    for taste, e in g.get("fest", {}).items():
        ist = belegung.get(taste)
        if ist is not None and ist != e.get("aktion"):
            erg.append((taste, e.get("aktion"), ist))
    for taste, ist in belegung.items():
        if ist in g.get("verboten", []):
            erg.append((taste, "nie per Taste", ist))
    return erg


def ohne_blau(rgb):
    """Niemals Blau: der Blau-Anteil darf nie über Rot und Grün liegen (Violett bleibt Violett, Blau wird Grau)."""
    r, g, b = (max(0, min(255, int(x))) for x in rgb[:3])
    if b > max(r, g) and not (r >= 0.6 * b):          # Violett (viel Rot + Blau) ist erlaubt
        b = max(r, g)
    return r, g, b


def matt(rgb, anteil=0.25):
    return tuple(int(x * anteil) for x in rgb[:3])


class Licht:
    """LEDs aus der karte() der App. Nie blockierend (Datagramm, voller Puffer = Meldung verworfen)."""

    def __init__(self, led_sock, hell=1.0, gebuendelt=False):
        self.ziel = led_sock
        self.hell = hell
        # gebündelt: alle Änderungen in EINER Meldung (Zeilen) – Unix-Datagramm-Warteschlangen fassen oft nur 10 Meldungen.
        # Nur mit dem gemeinsamen Tasten-Helfer (zyngemeinsam.tasten); ältere Helfer verstehen je Meldung eine Zeile.
        self.gebuendelt = gebuendelt
        self.stand = {}
        self.zuletzt_alles = 0.0
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.s.setblocking(False)

    def _senden(self, text):
        try:
            self.s.sendto(text.encode(), self.ziel)
        except OSError:
            pass

    def farbe(self, rgb):
        h = max(0.0, min(1.0, float(self.hell)))
        return tuple(int(x * h) for x in ohne_blau(rgb))

    def karte(self, karte):
        """karte: {TASTE: (beschriftung, rgb) oder rgb}; fehlende Tasten = aus. → Anzahl gesendeter Meldungen"""
        soll = {}
        for name in LED_NR:
            e = karte.get(name)
            rgb = e[1] if isinstance(e, (tuple, list)) and len(e) == 2 and isinstance(e[1], (tuple, list)) else e
            soll[name] = self.farbe(rgb) if rgb else AUS
        jetzt = time.monotonic()
        alles = jetzt - self.zuletzt_alles > 3.0
        if alles:
            self.zuletzt_alles = jetzt
        zeilen = [f"L {name} {rgb[0]} {rgb[1]} {rgb[2]}" for name, rgb in soll.items() if alles or self.stand.get(name) != rgb]
        if self.gebuendelt and zeilen:
            self._senden("\n".join(zeilen))
        else:
            for z in zeilen:
                self._senden(z)
        self.stand = soll
        return len(zeilen)

    def alle(self, rgb):
        r, g, b = self.farbe(rgb)
        self._senden(f"A {r} {g} {b}")
        self.stand = {n: (r, g, b) for n in LED_NR}


# ---------------------------------------------------------------------------------------------------------
# Der Helfer-Prozess
# ---------------------------------------------------------------------------------------------------------
def _log(*a):
    print("Tasten:", *a, file=sys.stderr, flush=True)


class Leds:
    def __init__(self, led_sock):
        self.sock = led_sock
        self.pix = None
        try:
            import board
            import neopixel_spi as neopixel
            self.pix = neopixel.NeoPixel_SPI(board.SPI(), 20, pixel_order=neopixel.GRB, auto_write=False,
                                             frequency=6400000)
        except Exception as e:
            _log("LEDs nicht verfügbar:", e)
        self.stand = {n: (0, 0, 0) for n in LED_NR}
        self.dirty = True
        threading.Thread(target=self._empfang, daemon=True).start()

    def verarbeiten(self, text):
        if "\n" in text:
            for z in text.split("\n"):
                self.verarbeiten(z)
            return
        t = text.split()
        if not t:
            return
        if t[0] == "L" and len(t) >= 5 and t[1] in self.stand:
            self.stand[t[1]] = ohne_blau([int(x) for x in t[2:5]])
        elif t[0] == "A" and len(t) >= 4:
            rgb = ohne_blau([int(x) for x in t[1:4]])
            self.stand = {n: rgb for n in LED_NR}
        self.dirty = True

    def _empfang(self):
        try:
            os.remove(self.sock)
        except OSError:
            pass
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        s.bind(self.sock)
        while True:
            try:
                self.verarbeiten(s.recv(2048).decode())
            except Exception:
                pass

    def zeigen(self):
        if self.pix is None or not self.dirty:
            return
        self.dirty = False
        try:
            for name, i in LED_NR.items():
                self.pix[i] = self.stand[name]
            self.pix.show()
        except Exception:
            pass


def notausgang(name, dienst):
    befehl = "/usr/local/bin/zynsimple-notfall"
    cmd = [befehl, name] if os.path.exists(befehl) else ["/bin/sh", "-c", f"systemctl stop {dienst}; systemctl start zynthian"]
    _log("Notausgang: BACK 10 s → Mischpult")
    try:
        subprocess.Popen(["systemd-run", "--no-block", "--collect", "--quiet", "--unit=zynsimple-notfall-" + str(os.getpid())]
                         + cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        try:
            subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass


class Auswerter:
    """Schalter-Zustände → Meldungen (ohne Hardware testbar). schritt(idx→wert) mit wert 0 = gedrückt, > 0 = losgelassen,
    < 0 = keine Änderung (so liefert es get_zynswitch)."""

    def __init__(self, senden, name="app", dienst="", notaus=None):
        self.senden = senden
        self.name, self.dienst = name, dienst
        self.notaus = notaus or (lambda: notausgang(name, dienst))
        self.seit, self.lang, self.not_ = {}, set(), set()

    def schalter(self, idx, d, jetzt):
        name = TASTEN.get(idx - 3)
        if not name:
            return
        if d == 0 and idx not in self.seit:
            self.seit[idx] = jetzt
            self.senden(f"T {name} 1 {jetzt:.6f}")
        elif d > 0:
            self.seit.pop(idx, None)
            self.lang.discard(idx)
            self.not_.discard(idx)
            self.senden(f"T {name} 0 {jetzt:.6f}")
        t0 = self.seit.get(idx)
        if name == "BACK" and t0 is not None:
            if idx not in self.lang and jetzt - t0 > BACK_LANG_S:
                self.lang.add(idx)
                self.senden("T BACK_LANG 1")
            if idx not in self.not_ and jetzt - t0 > NOTAUSGANG_S:
                self.not_.add(idx)
                self.notaus()


def laufen(app_sock, led_sock, name="app", dienst="", lib_pfad=None):
    """Der Helfer: Schleife alle 4 ms, LEDs alle 16 ms. Kehrt nie zurück."""
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    sock.setblocking(False)          # hängt die Oberfläche, geht die Meldung verloren – besser als zu hängen

    def senden(text):
        try:
            sock.sendto(text.encode(), app_sock)
        except OSError:
            pass

    leds = Leds(led_sock)
    lib_pfad = lib_pfad or os.environ.get("ZYNCORE_LIB", "/zynthian/zyncoder/build/libzyncore.so")
    try:
        lib = ctypes.cdll.LoadLibrary(lib_pfad)
        lib.get_zynswitch.restype = ctypes.c_int
        lib.get_value_zynpot.restype = ctypes.c_int32
        if not lib.init_zyncontrol():
            raise OSError("init_zyncontrol")
    except (OSError, AttributeError) as e:
        _log("keine Tasten:", e)
        while True:
            leds.zeigen()
            time.sleep(0.05)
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
    aw = Auswerter(senden, name, dienst)
    _log("bereit:", letzter + 1, "Schalter,", npots, "Drehregler")
    n = 0
    while True:
        jetzt = time.monotonic()
        for idx in range(4, letzter + 1):
            aw.schalter(idx, lib.get_zynswitch(idx, 20 * 1000000), jetzt)
        for i in range(npots):
            d = lib.get_value_zynpot(i)
            if d:
                senden(f"D {i} {int(d)}")
        n += 1
        if n % 4 == 0:
            leds.zeigen()
        time.sleep(0.004)


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description="Tasten-Helfer für eine Zynthian-App")
    p.add_argument("--app", required=True, help="Socket der App (Tasten → App)")
    p.add_argument("--led", required=True, help="eigener Socket für LED-Meldungen")
    p.add_argument("--name", default="app", help="Kurzname für den Notausgang (tekk, bardhero …)")
    p.add_argument("--dienst", default="", help="systemd-Dienst der App")
    a = p.parse_args(argv)
    laufen(a.app, a.led, a.name, a.dienst)


if __name__ == "__main__":
    main()
