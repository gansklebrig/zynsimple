#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Beispiel-App für zyngemeinsam – das kleinste Gerüst einer neuen Zynthian-App (Vollbild, pygame) mit allem, was jede App
haben soll. Vorlage für Tekk-Maschine, Bard Hero und jede neue App (Tk: siehe ZynSimple zynsimple/leiste.py,
midiweg_seite.py, buehnencheck_seite.py; HTML: Zentrale dj/www/zentrale.html, Funktion mwSvg).

Anschlüsse:
  1. Tasten/Regler   – „T NAME 1|0 zeit“ / „D nr schritte“ vom Tasten-Helfer (zyngemeinsam.tasten)
  2. LEDs + Karte    – EINE Quelle: karte() erbt die Grund-Karte (tasten.karte_erben) → tasten.Licht
  3. MIDI            – gemeinsamer Verteiler (midi.Anmeldung) oder eigener DinLeser (midi.DinLeser), Thru/Kanäle
                       aus dem MIDI-Weg; alles Gesehene geht an midiweg.aktivitaet (Lämpchen, Selbsterkennung)
  4. Leiste          – „Was spielt gerade“ oben (zustand.zustand), 52 px; eigene Werte über zustand.melden
  5. Fenster         – PAD = MIDI-Weg (Bild aus midiweg.bild_daten) · nochmal PAD = Bühnen-Check (buehne.BuehnenCheck)
  6. Menü            – flache Liste: Auftritts-Zeile (auftritt.zeile) + midiweg.zeilen() + Update
  7. Update          – zyngemeinsam.update (prüft im Hintergrund, respektiert Auftritts-Modus und Update-Sperre)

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
    if not zyngemeinsam.passt(2):
        raise ImportError("zu alt")
    from zyngemeinsam import auftritt, buehne, midi, midiweg, tasten, update, zustand
except ImportError:
    zyngemeinsam = None

NAME = "beispiel"
UI_SOCK = os.environ.get("BSP_UI_SOCK", f"/tmp/{NAME}-ui.sock")
LED_SOCK = os.environ.get("BSP_LED_SOCK", f"/tmp/{NAME}-tasten.sock")
HIER = os.path.dirname(os.path.abspath(__file__))
GOLD, GRUEN, ROT, ORANGE = (150, 100, 20), (0, 140, 40), (160, 10, 10), (160, 60, 0)
if zyngemeinsam:
    GOLD, GRUEN, ROT, ORANGE = tasten.GOLD, tasten.GRUEN, tasten.ROT, tasten.ORANGE
FENSTER = {"PAD": "MIDI-Weg", "CTRL": "Klang", "MIXER": "Mischer", "ZS3": "Spielen"}


class App:
    def __init__(self):
        self.ansicht = "spielen"          # spielen | menue | midiweg | check
        self.menue_nr = 0
        self.alt = False
        self.spielt = False
        self.noten = []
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
        self.check = buehne.BuehnenCheck("Beispiel", senden=self._senden) if zyngemeinsam else None
        if zyngemeinsam:
            self.app = update.App(NAME, "gansklebrig/zynsimple", HIER, os.path.join("/tmp", NAME + "-daten"), "beispiel_app.py")
            threading.Thread(target=self._update_pruefen, daemon=True).start()

    def _senden(self, ziel, daten):
        """An den DIN-Ausgang – nur über den Verteiler (läuft er nicht: None = kein Weg, nie ins Leere)."""
        if self.midi is None or midi.stand_lesen() is None:
            return None
        ok = self.midi.senden(ziel, daten)
        midiweg.gesendet(ziel, daten)
        return ok

    def _update_pruefen(self):
        if os.environ.get("BSP_OHNE_NETZ"):
            self.update_stand = {"fehler": "ohne Netz (Test)"}
            return
        self.update_stand = update.pruefen(self.app, timeout=5)

    # ---- Menü: eine flache Liste ----
    def menue(self):
        zeilen = [{"schluessel": "zurueck", "text": "Zurück zum Spielen", "wert": "", "art": "ok"}]
        if zyngemeinsam:
            a = auftritt.zeile()
            if a:
                zeilen.insert(0, a)                     # „Auftritts-Modus ist an – ausschalten“ weit oben
            zeilen += [z for z in midiweg.zeilen() if z["art"] != "titel"]
            u = self.update_stand or {}
            text = u.get("gesperrt") or u.get("fehler") or (f"Version {u['neueste']} ist da" if u.get("verfuegbar") else "aktuell")
            zeilen.append({"schluessel": "update", "text": f"Update (installiert {update.installiert(self.app)})",
                           "wert": text if self.update_stand else "prüft …", "art": "ok"})
        return zeilen

    def menue_tippen(self, richtung=1):
        z = self.menue()[self.menue_nr % len(self.menue())]
        if z["schluessel"] == "zurueck":
            self.ansicht = "spielen"
        elif z["schluessel"] == "auftritt_aus":
            auftritt.setzen(False, von=NAME)
        elif z["schluessel"] == "update":
            self.meldung = "Update startet …" if (self.update_stand or {}).get("verfuegbar") else "nichts zu tun"
        elif zyngemeinsam:
            self.meldung = z["text"] + ": " + midiweg.weiter(z["schluessel"], richtung)

    # ---- EINE Quelle für LEDs und Tastenkarte: Grund-Karte + eigene Teile ----
    def karte(self):
        aktiv = {"midiweg": "PAD", "check": "PAD"}.get(self.ansicht, "ZS3")
        eigene = {"F1": ("Echo halten", ORANGE)}
        ausnahmen = {}
        if self.ansicht == "check" and self.check is not None:
            w = self.check.wartet_auf_antwort()
            eigene = {"F1": ("klingt", GRUEN if w else tasten.matt(GRUEN, 0.2)), "F2": ("nicht", ROT if w else tasten.matt(ROT, 0.2)),
                      "PLAY": ("nochmal", GRUEN)}
            ausnahmen = {"PLAY": "Bühnen-Check: PLAY = nochmal prüfen"}
        if not zyngemeinsam:
            return {"MENU": ("Menü", GOLD), "STOP": ("Panik", ROT)}
        return tasten.karte_erben(eigene, fenster=FENSTER, aktiv=aktiv, zustand={"spielt": self.spielt, "alt": self.alt},
                                  ausnahmen=ausnahmen)

    # ---- Eingaben ----
    def taste(self, name, an):
        if name == "ALT":
            self.alt = an
            return
        if not an:
            return
        if name == "STOP":                                 # Panik
            for k in range(16):
                self._senden("din", bytes([0xB0 | k, 123, 0]))
            self.spielt = False
        elif name == "MENU":
            self.ansicht = "spielen" if self.ansicht == "menue" else "menue"
        elif name == "PAD" and zyngemeinsam:               # Fenster-Taste: MIDI-Weg, nochmal = Bühnen-Check
            if self.ansicht == "midiweg":
                self.ansicht = "check"
                if not self.check.laeuft:
                    self.check.starten()
            else:
                self.ansicht = "midiweg"
        elif self.ansicht == "check":
            if name == "PLAY":
                self.check.starten()
            elif name in ("F1", "F2"):
                self.check.antwort(name == "F1")
            elif name == "BACK":
                self.ansicht = "spielen"
        elif self.ansicht == "midiweg":
            if name == "BACK":
                self.ansicht = "spielen"
        elif self.ansicht == "menue":
            if name == "UP":
                self.menue_nr -= 1
            elif name == "DOWN":
                self.menue_nr += 1
            elif name == "SEL":
                self.menue_tippen()
            elif name == "BACK":
                self.ansicht = "spielen"
        elif name == "PLAY":                               # Grund-Karte: PLAY = Start/Stop
            self.spielt = not self.spielt
        elif name == "TEMPO":
            self.meldung = "Tap"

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
            for quelle, zeit, d in self.midi.holen():
                midiweg.aktivitaet(quelle, d, zeit)          # Lämpchen + Selbsterkennung (nur Speicher)
                if d[0] & 0xF0 == 0x90 and len(d) > 2 and d[2]:
                    self.noten = (self.noten + [(quelle, d[1])])[-8:]
        if zyngemeinsam:
            zustand.melden("spielt", self.spielt)
            zustand.melden("tempo", 120.0)
            if self.meldung:
                zustand.melden("meldung", self.meldung, dauer=3)
                self.meldung = ""
            if self.spielt:
                auftritt.spielt_melden()
            midiweg.aktivitaet_schreiben(app="Beispiel")      # höchstens 1×/s wirksam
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


# ---------------------------------------------------------------------------------------------------------
# Zeichnen (pygame) – nur Daten aus der Bibliothek, gezeichnet wird hier
# ---------------------------------------------------------------------------------------------------------
def leiste_zeichnen(bild, schrift, felder, breite=800, hoehe=52):
    """Die „Was spielt gerade“-Leiste aus zustand.zustand() (Felder mit Text, Farbe, Wichtigkeit)."""
    import pygame
    x = 6
    for f in felder:
        w = {"midi": 220, "takt": 120, "ton": 110}.get(f["feld"], 70)
        if f["wichtig"] >= 3:                           # rot und groß: KEIN TON, kein Takt!
            pygame.draw.rect(bild, f["rgb"], (x, 4, w, hoehe - 8), border_radius=10)
            bild.blit(schrift.render(f["text"], True, (255, 255, 255)), (x + 8, 12))
        else:
            bild.blit(schrift.render(f["text"], True, f["rgb"]), (x + 4, 8))
            if f["unter"]:
                bild.blit(schrift.render(f["unter"], True, (166, 154, 138)), (x + 4, 28))
        x += w + 6
        if x > breite - 60:
            break


def midiweg_zeichnen(bild, schrift, b):
    """Geräte links, App in der Mitte, Ziele rechts, Linien – aus midiweg.bild_daten()."""
    import pygame
    pos = {}
    for i, e in enumerate(b["links"]):
        y = 60 + i * 80
        pygame.draw.rect(bild, (24, 19, 15), (10, y, 240, 72), border_radius=12)
        pygame.draw.circle(bild, e["rgb"] if e["lampe"] != "aus" else (58, 46, 36), (26, y + 16), 7)
        bild.blit(schrift.render(e["name"], True, (243, 233, 216)), (40, y + 6))
        bild.blit(schrift.render(e["kanal_text"] + "  " + e["aktiv"], True, (255, 217, 138)), (16, y + 42))
        pos[e["id"]] = (250, y + 36)
    pygame.draw.rect(bild, (42, 32, 20), (310, 180, 190, 120), border_radius=16)
    bild.blit(schrift.render(b["mitte"]["name"], True, (243, 233, 216)), (330, 190))
    pos["app"] = (310, 240)
    for i, e in enumerate(b["rechts"]):
        y = 120 + i * 110
        pygame.draw.rect(bild, (24, 19, 15), (550, y, 240, 80), border_radius=12)
        bild.blit(schrift.render(e["name"] + " · " + e["kanal_text"], True, (243, 233, 216)), (566, y + 10))
        pos[e["id"]] = (550, y + 40)
    for li in b["linien"]:
        if li["von"] in pos and li["nach"] in pos:
            pygame.draw.lines(bild, li["rgb"], False, [pos[li["von"]], (530 if li["nach"] != "app" else 280, pos[li["von"]][1]),
                                                       (530 if li["nach"] != "app" else 280, pos[li["nach"]][1]), pos[li["nach"]]],
                              3 if li["an"] else 1)
    t = b["takt"]
    bild.blit(schrift.render(f"Takt: {t['wort']} · {t['unter']}", True, t["rgb"]), (16, 440))


def check_zeichnen(bild, schrift, check):
    import pygame
    u = check.urteil()
    pygame.draw.rect(bild, u["rgb"], (10, 60, 780, 60), 3, border_radius=12)
    bild.blit(schrift.render(f"{u['titel']} – {u['satz']}", True, (243, 233, 216)), (24, 76))
    for k, p in enumerate(check.punkte()):
        x, y = 10 + (k % 3) * 262, 130 + (k // 3) * 90
        pygame.draw.rect(bild, p["rgb"], (x, y, 254, 82), 2, border_radius=10)
        bild.blit(schrift.render(f"{p['zeichen']} {p['titel']}", True, (243, 233, 216)), (x + 8, y + 6))
        bild.blit(schrift.render(p["satz"][:34], True, (166, 154, 138)), (x + 8, y + 40))
    bild.blit(schrift.render("WAS TUN: " + (u["was_tun"] or "–"), True, (232, 176, 74)), (16, 410))


def headless(sekunden):
    app = App()
    tst = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    folge = ["T MENU 1", "T MENU 0", "T DOWN 1", "T DOWN 0", "T SEL 1", "T SEL 0", "D 0 1", "T BACK 1", "T BACK 0",
             "T PAD 1", "T PAD 0", "T PAD 1", "T PAD 0", "T F2 1", "T F2 0", "T BACK 1", "T BACK 0",
             "T ALT 1", "T PLAY 1", "T PLAY 0", "T ALT 0", "T STOP 1", "T STOP 0"]
    ende = time.monotonic() + sekunden
    i = 0
    while time.monotonic() < ende:
        if i < len(folge):
            tst.sendto(folge[i].encode(), UI_SOCK)
            i += 1
        app.schritt(0.02)
    zeilen = app.menue()
    leiste = [f["feld"] for f in zustand.zustand(NAME)] if zyngemeinsam else []
    karte = app.karte()
    print(f"Beispiel-App lief {sekunden} s ohne Bildschirm · Ansicht: {app.ansicht} · Menüzeilen: {len(zeilen)} · "
          f"Leiste: {len(leiste)} Felder · PLAY = {karte.get('PLAY', ('-',))[0]} · "
          f"Meldung: {app.meldung or '-'} · gemeinsame Bibliothek: {'ja' if zyngemeinsam else 'nein (eigener Weg)'}")
    app.ende()
    return 0


def vollbild():
    import pygame
    pygame.init()
    bild = pygame.display.set_mode((800, 480), pygame.FULLSCREEN)
    schrift = pygame.font.SysFont(None, 26)
    app = App()
    glut = tasten.GLUT if zyngemeinsam else {"hintergrund": (11, 9, 8), "text": (243, 233, 216), "gold": (232, 176, 74)}
    try:
        while app.laeuft:
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    app.laeuft = False
            app.schritt(0.03)
            bild.fill(glut["hintergrund"])
            if zyngemeinsam:
                leiste_zeichnen(bild, schrift, zustand.zustand(NAME))
            if app.ansicht == "menue":
                for i, z in enumerate(app.menue()):
                    farbe = glut["gold"] if i == app.menue_nr % len(app.menue()) else glut["text"]
                    bild.blit(schrift.render(f"{z['text']}  {z['wert']}", True, farbe), (30, 60 + i * 30))
            elif app.ansicht == "midiweg" and zyngemeinsam:
                midiweg_zeichnen(bild, schrift, midiweg.bild_daten("Beispiel"))
            elif app.ansicht == "check" and zyngemeinsam:
                check_zeichnen(bild, schrift, app.check)
            else:
                bild.blit(schrift.render("Beispiel-App · MENU = Menü · PAD = MIDI-Weg · PLAY = Start/Stop", True, glut["text"]), (30, 70))
                bild.blit(schrift.render("Noten: " + " ".join(f"{q}:{n}" for q, n in app.noten), True, glut["gold"]), (30, 110))
            pygame.display.flip()
    finally:
        app.ende()


if __name__ == "__main__":
    if "--headless" in sys.argv:
        i = sys.argv.index("--headless")
        sys.exit(headless(float(sys.argv[i + 1]) if len(sys.argv) > i + 1 else 2.0))
    vollbild()
