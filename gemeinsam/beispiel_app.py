#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Beispiel-App für zyngemeinsam – das kleinste Gerüst einer neuen Zynthian-App (Vollbild-Stub).

Zeigt die fünf Anschlüsse, die jede App braucht:
  1. Tasten/Regler  – Meldungen „T NAME 1|0 zeit“ / „D nr schritte“ vom Tasten-Helfer (zyngemeinsam.tasten)
  2. LEDs           – aus EINER Quelle: karte() → zyngemeinsam.tasten.Licht
  3. MIDI           – Anmeldung beim gemeinsamen Verteiler (zyngemeinsam.midi.Anmeldung), sonst ohne MIDI weiter
  4. Menü           – flache Liste; die MIDI-Kanal-Zeilen kommen fertig aus zyngemeinsam.kanaele.zeilen()
  5. Update         – zyngemeinsam.update (prüft im Hintergrund, respektiert Auftritts-Modus und Update-Sperre)

Start:   python3 beispiel_app.py                 (mit pygame: Vollbild 800×480)
Test:    python3 beispiel_app.py --headless 2    (ohne Bildschirm, 2 s, drückt selbst ein paar Tasten)
Rückfall: Ist zyngemeinsam nicht installiert oder zu alt, läuft die App ohne gemeinsame Teile (eigene Logik).
"""
import os
import select
import socket
import sys
import threading
import time

try:
    import zyngemeinsam
    if not zyngemeinsam.passt(1):
        raise ImportError("zu alt")
    from zyngemeinsam import kanaele, midi, tasten, update
except ImportError:
    zyngemeinsam = None

NAME = "beispiel"
UI_SOCK = os.environ.get("BSP_UI_SOCK", f"/tmp/{NAME}-ui.sock")
LED_SOCK = os.environ.get("BSP_LED_SOCK", f"/tmp/{NAME}-tasten.sock")
HIER = os.path.dirname(os.path.abspath(__file__))
GOLD, GRUEN, ROT, VIOLETT, WARMWEISS = ((150, 100, 20), (0, 140, 40), (160, 10, 10), (110, 20, 140), (120, 110, 90))
if zyngemeinsam:
    GOLD, GRUEN, ROT, VIOLETT, WARMWEISS = tasten.GOLD, tasten.GRUEN, tasten.ROT, tasten.VIOLETT, tasten.WARMWEISS


class App:
    def __init__(self):
        self.ansicht = "spielen"          # spielen | menue
        self.menue_nr = 0
        self.alt = False                  # ALT gehalten
        self.noten = []                   # zuletzt empfangene Noten (für die Anzeige)
        self.meldung = ""
        self.update_stand = None
        self.laeuft = True
        try:
            os.remove(UI_SOCK)
        except OSError:
            pass
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.s.bind(UI_SOCK)
        self.s.setblocking(False)
        self.licht = tasten.Licht(LED_SOCK) if zyngemeinsam else None
        self.midi = midi.Anmeldung(NAME, quellen=None, arten=["kanal", "takt"]) if zyngemeinsam else None
        if zyngemeinsam:
            self.app = update.App(NAME, "gansklebrig/zynsimple", HIER, os.path.join("/tmp", NAME + "-daten"), "beispiel_app.py")
            threading.Thread(target=self._update_pruefen, daemon=True).start()

    # ---- Update: nie im Haupt-Faden ----
    def _update_pruefen(self):
        if os.environ.get("BSP_OHNE_NETZ"):
            self.update_stand = {"fehler": "ohne Netz (Test)"}
            return
        self.update_stand = update.pruefen(self.app, timeout=5)

    # ---- Menü: eine flache Liste ----
    def menue(self):
        zeilen = [{"schluessel": "zurueck", "text": "Zurück zum Spielen", "wert": "", "art": "ok"}]
        if zyngemeinsam:
            zeilen += kanaele.zeilen()
            u = self.update_stand or {}
            text = u.get("gesperrt") or u.get("fehler") or (f"Version {u['neueste']} ist da" if u.get("verfuegbar") else "aktuell")
            zeilen.append({"schluessel": "update", "text": f"Update (installiert {update.installiert(self.app)})",
                           "wert": text if self.update_stand else "prüft …", "art": "ok"})
        return zeilen

    def menue_tippen(self, richtung=1):
        z = self.menue()[self.menue_nr % len(self.menue())]
        if z["schluessel"] == "zurueck":
            self.ansicht = "spielen"
        elif z["schluessel"] == "update":
            self.meldung = "Update startet …" if (self.update_stand or {}).get("verfuegbar") else "nichts zu tun"
        elif zyngemeinsam:
            self.meldung = z["text"] + ": " + kanaele.weiter(z["schluessel"], richtung)

    # ---- EINE Quelle für LEDs und Tastenkarte ----
    def karte(self):
        if self.ansicht == "menue":
            return {"UP": ("hoch", GOLD), "DOWN": ("runter", GOLD), "SEL": ("tippen", WARMWEISS), "BACK": ("zurück", ROT),
                    "MENU": ("schließen", GOLD), "STOP": ("Panik", ROT)}
        k = {"MENU": ("Menü", GOLD), "STOP": ("Panik", ROT), "PLAY": ("Testnote", GRUEN), "ALT": ("Schnellgriffe", VIOLETT)}
        if self.alt:
            k["ALT"] = ("gehalten", WARMWEISS)
        return k

    # ---- Eingaben ----
    def taste(self, name, an):
        if name == "ALT":
            self.alt = an
            return
        if not an:
            return
        if name == "STOP":
            for k in range(16):                         # Panik: alle Noten aus – nur über den Verteiler (nie ins Leere)
                if self.midi is not None:
                    self.midi.senden("din", bytes([0xB0 | k, 123, 0]))
        elif name == "MENU":
            self.ansicht = "spielen" if self.ansicht == "menue" else "menue"
        elif self.ansicht == "menue":
            if name == "UP":
                self.menue_nr -= 1
            elif name == "DOWN":
                self.menue_nr += 1
            elif name == "SEL":
                self.menue_tippen()
            elif name == "BACK":
                self.ansicht = "spielen"
        elif name == "PLAY" and self.midi is not None:
            self.midi.senden("din", bytes([0x90, 60, 90]))
            self.midi.senden("din", bytes([0x80, 60, 0]))

    def schritt(self, warten=0.02):
        fds = [self.s] + ([self.midi.fd()] if self.midi else [])
        r, _, _ = select.select(fds, [], [], warten)
        if self.s in r:
            for _ in range(64):
                try:
                    t = self.s.recv(256).decode("utf-8", "replace").split()
                except (BlockingIOError, OSError):
                    break
                if len(t) >= 3 and t[0] == "T":
                    self.taste(t[1], t[2] == "1")
                elif len(t) >= 3 and t[0] == "D" and self.ansicht == "menue":
                    self.menue_nr += 1 if int(t[2]) > 0 else -1
        if self.midi is not None:
            for quelle, _, d in self.midi.holen():
                if d[0] & 0xF0 == 0x90 and len(d) > 2 and d[2]:
                    self.noten = (self.noten + [(quelle, d[1])])[-8:]
        if self.licht is not None:
            self.licht.karte(self.karte())

    def ende(self):
        self.laeuft = False
        if self.midi is not None:
            self.midi.ende()
        try:
            os.remove(UI_SOCK)
        except OSError:
            pass


def headless(sekunden):
    app = App()
    tst = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    folge = ["T MENU 1", "T MENU 0", "T DOWN 1", "T DOWN 0", "T SEL 1", "T SEL 0", "D 0 1", "T BACK 1", "T BACK 0",
             "T ALT 1", "T PLAY 1", "T PLAY 0", "T ALT 0", "T STOP 1", "T STOP 0"]
    ende = time.monotonic() + sekunden
    i = 0
    while time.monotonic() < ende:
        if i < len(folge):
            tst.sendto(folge[i].encode(), UI_SOCK)
            i += 1
        app.schritt(0.02)
    zeilen = app.menue()
    print(f"Beispiel-App lief {sekunden} s ohne Bildschirm · Ansicht: {app.ansicht} · Menüzeilen: {len(zeilen)} · "
          f"Meldung: {app.meldung or '-'} · gemeinsame Bibliothek: {'ja' if zyngemeinsam else 'nein (eigener Weg)'}")
    app.ende()
    return 0


def vollbild():
    import pygame
    pygame.init()
    bild = pygame.display.set_mode((800, 480), pygame.FULLSCREEN)
    schrift = pygame.font.SysFont(None, 34)
    app = App()
    glut = tasten.GLUT if zyngemeinsam else {"hintergrund": (11, 9, 8), "text": (243, 233, 216), "gold": (232, 176, 74)}
    try:
        while app.laeuft:
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    app.laeuft = False
            app.schritt(0.03)
            bild.fill(glut["hintergrund"])
            if app.ansicht == "menue":
                for i, z in enumerate(app.menue()):
                    farbe = glut["gold"] if i == app.menue_nr % len(app.menue()) else glut["text"]
                    bild.blit(schrift.render(f"{z['text']}  {z['wert']}", True, farbe), (30, 30 + i * 40))
            else:
                bild.blit(schrift.render("Beispiel-App · MENU = Menü · PLAY = Testnote", True, glut["text"]), (30, 30))
                bild.blit(schrift.render("Noten: " + " ".join(f"{q}:{n}" for q, n in app.noten), True, glut["gold"]), (30, 90))
            pygame.display.flip()
    finally:
        app.ende()


if __name__ == "__main__":
    if "--headless" in sys.argv:
        i = sys.argv.index("--headless")
        sys.exit(headless(float(sys.argv[i + 1]) if len(sys.argv) > i + 1 else 2.0))
    vollbild()
