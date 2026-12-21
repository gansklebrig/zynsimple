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

  4. Seit API 2 (Unterversion 1, tasten.HAT_HALTETASTE): REC startet/stoppt eine Aufnahme nur nach 5 s Halten
     (REC_HALTEN_S) – ein versehentlicher Druck nimmt nie etwas auf. Für alle Apps dieselbe Hilfsklasse:
         rec = tasten.HalteTaste("REC", tasten.REC_HALTEN_S, bei_fertig=aufnahme_umschalten)
         rec.druck() · rec.tick() (im Takt der App) · rec.los() → "fertig" | "antippen" | "abgebrochen" | ""
         rec.andere_taste() (jede andere Taste/jeder Regler bricht ab) · rec.fortschritt() 0..1
         rec.zeigt() → Fortschritt zeigen? · rec.text(laeuft) „weiter halten → Aufnahme starten (3 s)“
         rec.led(laeuft) → Farbe für REC (füllt sich matt → hellrot, blinkt beim Auslösen, pulsiert bei laufender
         Aufnahme) oder None (dann gilt die eigene Farbe der App). In karte_erben: zustand={"aufnahme": …, "rec_halte": rec}.
     Antippen (< 0,45 s) bleibt frei für etwas anderes (Mischpult: ❄ Freeze).
     Seit API 2.7 (tasten.HAT_PARTNER): ADMIN + REC zusammen 5 s halten – HalteTaste(…, partner=lambda: admin_gehalten).
     REC ohne ADMIN (oder ADMIN zu früh los) löst nie aus; rec.ohne_partner sagt es, rec.hinweis() den Satz dazu. Die App
     sorgt selbst dafür, dass ADMIN (MENU) beim Loslassen dann nicht auch noch das Menü öffnet.

  5. Seit API 2.2 (tasten.HAT_MENUE_DURCHREICHEN): „Der Beat bleibt in der Hand“ – ist ein Menü/eine Liste offen, gelten
     weiter die Tasten und Regler der zuletzt benutzten normalen Seite. Dem Menü gehören nur MENUE_TASTEN (Pfeile, SEL,
     BACK, MENU) und MENUE_REGLER (Regler 1). Ebenen-Tasten nur antippen tut im Menü nichts.
         weiche = tasten.MenueWeiche()                      # druck(name) / los(name) / drehen(nr) → [(ziel, name, an)]
         karte  = tasten.menue_durchreichen(karte_letzte_seite, menue_tasten, gehalten=weiche.ebene_gehalten())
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

# ---- REC: Aufnahme nur nach langem Halten (globale Regel aller Apps, seit API 2.1) ----
HAT_HALTETASTE = True          # Apps prüfen: getattr(tasten, "HAT_HALTETASTE", False)
REC_HALTEN_S = 5.0             # so lange REC halten = Aufnahme starten/stoppen
ANTIPPEN_S = 0.45              # kürzer = Antippen (bleibt frei für die eigene Funktion der Taste, z. B. Freeze)
ROT_HELL = (235, 25, 15)       # REC voll / Auslösen (Rot-Familie, nie Blau)
# Seit API 2.7: Aufnahme nur mit ADMIN + REC (beide 5 s halten). ADMIN ist die Taste oben links (Aufdruck „OPT / ADMIN“,
# Funktion MENU). Die App gibt HalteTaste(partner=lambda: <ADMIN gerade gedrückt?>) mit; REC allein nimmt nie auf.
HAT_PARTNER = True
REC_PARTNER = "MENU"           # physische Taste (Name wie in tasten.py der Apps)
REC_PARTNER_NAME = "ADMIN"     # so heißt sie im Bild


_GRUND = {}


# Abfragetakt der Tasten-Helfer: alle 4 ms, solange bedient wird (und eine halbe Sekunde danach), sonst alle 10 ms.
# Vorher immer 4 ms – die Wache maß dafür ~4–5 % eines Kerns je Programm, auch wenn niemand etwas anfasst (Dez. 2026).
# Ein erster Tastendruck kommt so höchstens 6 ms später an (weniger als ein Bild); Reglerschritte zählt libzyncore
# selbst mit, es geht keiner verloren. Gehaltene Tasten (BACK 3 s, Notausgang) messen mit derselben Uhr.
ABFRAGE_AKTIV_S = 0.004
ABFRAGE_RUHE_S = 0.010
NACHLAUF_S = 0.5
LED_ABSTAND_S = 0.016


def abfrage_s(seit_eingabe_s):
    return ABFRAGE_AKTIV_S if seit_eingabe_s < NACHLAUF_S else ABFRAGE_RUHE_S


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


class HalteTaste:
    """Eine Taste, die erst nach langem Halten auslöst (REC: 5 s = Aufnahme an/aus). Reine Logik ohne Faden und ohne
    Bildschirm – die App ruft druck()/los() aus ihrer Tasten-Auswertung und tick() aus ihrem Takt (50–100 ms) und
    zeichnet aus fortschritt()/text()/led(). Uhr einsetzbar (Tests: simulierte Zeit); jedes jetzt= ist optional.

    - Auslösen genau einmal je Druck, sobald `sekunden` erreicht sind (auch wenn erst los() es bemerkt).
    - Loslassen vorher: nichts passiert ("antippen" unter ANTIPPEN_S, sonst "abgebrochen").
    - andere_taste(): eine andere Taste oder ein Regler während des Haltens bricht ab – auch das Loslassen löst dann nichts aus.
    - bei_fertig wird gefangen: ein Fehler darin bricht nie die Tasten-Auswertung der App ab."""

    BLINK_S = 0.8              # so lange blinkt REC nach dem Auslösen
    PULS_S = 1.2               # Pulsdauer bei laufender Aufnahme

    def __init__(self, name="REC", sekunden=REC_HALTEN_S, bei_fertig=None, uhr=None, vorlauf=ANTIPPEN_S,
                 was=("Aufnahme starten", "Aufnahme stoppen"), partner=None, partner_name=REC_PARTNER_NAME):
        self.name = name
        self.sekunden = max(0.1, float(sekunden))
        self.bei_fertig = bei_fertig
        self.uhr = uhr or time.monotonic
        self.vorlauf = min(float(vorlauf), self.sekunden)
        self.was = was
        self.seit = None           # Zeitpunkt des Drucks (None = nicht gedrückt)
        self.erledigt = False      # in diesem Druck schon ausgelöst
        self.abgebrochen = False   # in diesem Druck abgebrochen (andere Taste)
        self.ausgeloest = None     # Zeitpunkt des letzten Auslösens (für das Blinken)
        self.fehler = None
        self.partner = partner     # None oder Funktion → True, solange die zweite Taste (ADMIN) gehalten wird
        self.partner_name = partner_name
        self.ohne_partner = False  # in diesem Druck fehlte (oder fiel weg) die zweite Taste

    def _j(self, jetzt):
        return self.uhr() if jetzt is None else jetzt

    def _partner_da(self):
        if self.partner is None:
            return True
        try:
            return bool(self.partner())
        except Exception:
            return False

    def druck(self, jetzt=None):
        self.seit = self._j(jetzt)
        self.erledigt = self.abgebrochen = False
        self.ohne_partner = not self._partner_da()
        if self.ohne_partner:              # REC allein: nichts – kein Fortschritt, kein Auslösen
            self.abgebrochen = True

    def gedrueckt(self):
        return self.seit is not None

    def gehalten(self):
        """Läuft der Fortschritt gerade (gedrückt, weder ausgelöst noch abgebrochen)?"""
        return self.seit is not None and not self.erledigt and not self.abgebrochen

    def dauer(self, jetzt=None):
        return 0.0 if self.seit is None else max(0.0, self._j(jetzt) - self.seit)

    def fortschritt(self, jetzt=None):
        if self.seit is not None and self.erledigt:
            return 1.0
        if not self.gehalten():
            return 0.0
        return max(0.0, min(1.0, self.dauer(jetzt) / self.sekunden))

    def rest(self, jetzt=None):
        """Ganze Sekunden bis zum Auslösen (aufgerundet, mindestens 1 solange gehalten)."""
        import math
        if not self.gehalten():
            return 0
        return max(1, int(math.ceil(self.sekunden - self.dauer(jetzt) - 1e-9)))

    def zeigt(self, jetzt=None):
        """Fortschritt zeigen? Erst nach dem Vorlauf – ein kurzes Antippen zeigt nichts."""
        return self.gehalten() and self.dauer(jetzt) >= self.vorlauf

    def tick(self, jetzt=None):
        """Im Takt der App aufrufen. → True genau in dem Aufruf, der auslöst."""
        if not self.gehalten():
            return False
        if not self._partner_da():         # ADMIN vorher losgelassen: abbrechen
            self.abgebrochen = self.ohne_partner = True
            return False
        j = self._j(jetzt)
        if j - self.seit + 1e-9 < self.sekunden:
            return False
        self.erledigt = True
        self.ausgeloest = j
        if self.bei_fertig is not None:
            try:
                self.bei_fertig()
                self.fehler = None
            except Exception as e:           # nie die Tasten-Auswertung abbrechen
                self.fehler = str(e)
        return True

    def los(self, jetzt=None):
        """Taste losgelassen → "fertig" (hat ausgelöst), "antippen" (kurz, nichts anderes dazwischen),
        "abgebrochen" (zu kurz gehalten oder andere Taste) oder "" (war nicht gedrückt)."""
        if self.seit is None:
            return ""
        j = self._j(jetzt)
        self.tick(j)                        # genau zur Zeit losgelassen zählt noch
        d = j - self.seit
        if self.erledigt:
            erg = "fertig"
        elif self.ohne_partner and d < self.vorlauf:    # REC allein kurz getippt: bleibt Antippen (Freeze …)
            erg = "antippen"
        elif self.abgebrochen or d >= self.vorlauf:
            erg = "abgebrochen"
        else:
            erg = "antippen"
        self.seit = None
        self.erledigt = self.abgebrochen = False
        return erg

    def andere_taste(self, jetzt=None):
        """Andere Taste oder Regler während des Haltens: abbrechen. → True, wenn wirklich etwas abgebrochen wurde."""
        if self.gehalten():
            self.abgebrochen = True
            return True
        return False

    abbrechen = andere_taste

    def text(self, laeuft=False, jetzt=None):
        """„weiter halten → Aufnahme starten (3 s)“ – laeuft: läuft die Aufnahme schon (dann „stoppen“)."""
        if self.partner is not None and self.ohne_partner:
            return self.hinweis(laeuft)
        return f"weiter halten → {self.was[1] if laeuft else self.was[0]} ({self.rest(jetzt)} s)"

    def hinweis(self, laeuft=False):
        """„ADMIN + REC 5 s halten = Aufnahme starten“ (ohne Partner: „REC 5 s halten …“)."""
        tasten = f"{self.partner_name} + {self.name}" if self.partner is not None else self.name
        return f"{tasten} {self.sekunden:.0f} s halten = {self.was[1] if laeuft else self.was[0]}"

    def balken(self, n=10, jetzt=None):
        """Fortschritt als Textbalken (für Hinweisleisten ohne Grafik): ▰▰▰▱▱▱▱▱▱▱"""
        voll = int(round(self.fortschritt(jetzt) * n))
        return "▰" * voll + "▱" * (n - voll)

    def blinkt(self, jetzt=None):
        return self.ausgeloest is not None and 0 <= self._j(jetzt) - self.ausgeloest < self.BLINK_S

    def led(self, laeuft=False, jetzt=None):
        """Farbe für die Taste oder None (= die App nimmt ihre eigene Farbe):
        gehalten → füllt sich von matt zu hellem Rot · gerade ausgelöst → blinkt kurz · Aufnahme läuft → pulsiert rot."""
        import math
        j = self._j(jetzt)
        if self.blinkt(j):
            return ROT_HELL if int((j - self.ausgeloest) / 0.1) % 2 == 0 else AUS
        if self.zeigt(j):
            p = self.fortschritt(j)
            a = matt(ROT, 0.15)
            return tuple(int(a[i] + (ROT_HELL[i] - a[i]) * p) for i in range(3))
        if laeuft:
            f = 0.2 + 0.8 * (0.5 + 0.5 * math.sin(2 * math.pi * j / self.PULS_S))
            return tuple(int(x * f) for x in ROT_HELL)
        return None

    def bild(self, laeuft=False, jetzt=None):
        """Alles fürs Bild in einem: {"zeigen", "fortschritt", "text", "rest", "rgb", "blinkt"}"""
        j = self._j(jetzt)
        return {"zeigen": self.zeigt(j), "fortschritt": self.fortschritt(j), "text": self.text(laeuft, j),
                "rest": self.rest(j), "rgb": self.led(laeuft, j), "blinkt": self.blinkt(j)}


def rec_led(aufnahme=False, halte=None, jetzt=None):
    """Farbe der REC-Taste nach der Grund-Regel: Halte-Fortschritt/Blinken > Puls bei laufender Aufnahme > matt rot."""
    if halte is not None:
        rgb = halte.led(aufnahme, jetzt)
        if rgb is not None:
            return rgb
    elif aufnahme:
        return HalteTaste(uhr=time.monotonic).led(True, jetzt)
    return matt(ROT, 0.35)


def grund_karte(fenster=None, aktiv=None, zustand=None, mit_navigation=True):
    """Die Grund-Karte als {TASTE: (beschriftung, rgb)}.
    fenster: {"PAD": "Raster", …} – Namen der vier Fenster der App (fehlende = aus) · aktiv: Taste des offenen Fensters
    zustand: {"spielt": bool, "aufnahme": bool, "alt": bool, "rec_halte": HalteTaste} – hell = läuft/gewählt, matt = möglich.
    REC: Beschriftung „5 s halten: Aufnahme an/aus“; Farbe aus rec_led() (Fortschritt beim Halten, Puls bei Aufnahme)."""
    g = grund_laden()
    z = zustand or {}
    k = {}
    for taste, e in g.get("fest", {}).items():
        rgb = FARB_NAMEN.get(e.get("farbe"), GOLD)
        an = (taste == "PLAY" and z.get("spielt")) or (taste == "REC" and z.get("aufnahme")) or (taste == "ALT" and z.get("alt"))
        k[taste] = (e.get("text", taste), rgb if an or taste in ("STOP", "BACK", "MENU", "TEMPO") else matt(rgb, 0.35))
    if "REC" in k:                                      # REC: 5 s halten = Aufnahme (füllt sich, blinkt, pulsiert)
        k["REC"] = (k["REC"][0], rec_led(z.get("aufnahme"), z.get("rec_halte")))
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
    Alles andere (F1–F4, Fenster, Pfeile, SEL) überschreibt die App frei; None als Wert = Taste aus.
    REC-Regel: belegt eine App REC (mit Grund in ausnahmen) für etwas anderes, nimmt REC trotzdem nach 5 s Halten auf,
    sobald zustand["rec_halte"] gesetzt ist – dann steht „· 5 s halten: Aufnahme“ mit in der Beschriftung, und während
    des Haltens/Aufnehmens zeigt die LED den Fortschritt bzw. den Puls."""
    z = zustand or {}
    k = grund_karte(fenster, aktiv, zustand, mit_navigation)
    fest = set(grund_laden().get("fest", {}))
    for taste, wert in (eigene or {}).items():
        if taste in fest and taste not in (ausnahmen or {}):
            continue
        if wert is None:
            k.pop(taste, None)
        else:
            k[taste] = wert
    eigen_rec = (eigene or {}).get("REC")
    if eigen_rec is not None and "REC" in (ausnahmen or {}) and z.get("rec_halte") is not None:
        text, rgb = eigen_rec[0], eigen_rec[1]
        regel = rec_regel_text()
        if "5 s" not in str(text):
            text = f"{text} · {regel}"
        rgb_h = z["rec_halte"].led(z.get("aufnahme"))
        k["REC"] = (text, rgb_h if rgb_h is not None else rgb)
    return k


# ---------------------------------------------------------------------------------------------------------
# „Der Beat bleibt in der Hand“ (seit API 2.2): Hotkeys gelten auch, während ein Menü / eine Liste offen ist
# ---------------------------------------------------------------------------------------------------------
HAT_MENUE_DURCHREICHEN = True  # Apps prüfen: getattr(tasten, "HAT_MENUE_DURCHREICHEN", False)
MENUE_TASTEN = ("UP", "DOWN", "LEFT", "RIGHT", "SEL", "BACK", "MENU")   # diese Tasten gehören im Menü dem Menü
MENUE_REGLER = (1,)                                                      # … und dieser Regler (drehen und drücken)
EBENEN_TASTEN = ("ALT", "PAD", "CTRL", "MIXER", "ZS3")                   # antippen im Menü = nichts, halten = Ebene
REGLER_NAMEN = ("DREH1", "DREH2", "DREH3", "DREH4")
ALLE_TASTEN = tuple(t for reihe in LAGE for t in reihe)


def menue_karte(texte=None):
    """Die Grund-Belegung der Menü-Tasten {TASTE: (beschriftung, rgb)}: Pfeile gold (wählen), SEL warmweiß (antippen),
    BACK kupfer (zurück), MENU gold (schließt), Regler 1 = wählen. texte={TASTE: "…"} ändert nur die Beschriftung."""
    k = {"UP": ("▲ wählen", GOLD), "DOWN": ("▼ wählen", GOLD), "LEFT": ("◀ wählen", GOLD), "RIGHT": ("▶ wählen", GOLD),
         "SEL": ("antippen", WARMWEISS), "BACK": ("zurück · 3 s System", KUPFER), "MENU": ("Menü zu", GOLD),
         "DREH1": ("wählen · drücken = antippen", GOLD)}
    for t, text in (texte or {}).items():
        if t in k and text:
            k[t] = (text, k[t][1])
    return k


def gehoert_menue(name, menue_tasten=MENUE_TASTEN, menue_regler=MENUE_REGLER, ebene_gehalten=False):
    """Gehört diese Taste (oder „DREHn“ / Regler-Nummer n) im offenen Menü dem Menü? Ist eine Ebenen-Taste gehalten,
    gehört alles außer MENU und BACK der Seite (Ebene + Nummern-Taste wirkt wie auf der Seite) – BACK bleibt immer der
    Rückweg (kurz zurück, 3 s System, 10 s Notausgang)."""
    if isinstance(name, int):
        name = f"DREH{name}"
    if name in ("MENU", "BACK") and name in tuple(menue_tasten) + ("MENU",):
        return True
    if ebene_gehalten:
        return False
    if name in REGLER_NAMEN:
        return int(name[4:]) in tuple(menue_regler)
    return name in tuple(menue_tasten)


def menue_durchreichen(karte_letzte_seite, menue_tasten=None, menue_regler=MENUE_REGLER, ebenen=EBENEN_TASTEN,
                       gehalten=None):
    """karte() bei offenem Menü = Menü-Tasten aus menue_tasten (Standard: menue_karte()) + ALLES andere wie auf der zuletzt
    benutzten normalen Seite (F1–F4, ALT …, PLAY, STOP, TEMPO, REC, Regler 2–4 …).

    karte_letzte_seite: {TASTE: (beschriftung, rgb)} – auch "DREH1"…"DREH4" für die Regler-Beschriftungen.
    menue_tasten: {TASTE: (beschriftung, rgb)} – nur die Tasten, die das Menü selbst braucht (fehlende = menue_karte()).
    ebenen: Ebenen-/Fenster-Tasten: antippen tut im Menü nichts → matt, Beschriftung „… (halten + Taste)“.
    gehalten: die gerade gehaltene Ebenen-Taste (oder None) – dann gilt die ganze Seite (Ebene + Nummer), die gehaltene
              Taste leuchtet warmweiß.  → {TASTE: (beschriftung, rgb)}"""
    seite = dict(karte_letzte_seite or {})
    if gehalten:
        k = dict(seite)
        alt = k.get(gehalten)
        k[gehalten] = ((alt[0] if alt else gehalten) + " (gehalten)", WARMWEISS)
        mk = menue_karte()
        mk.update(menue_tasten or {})
        k["MENU"], k["BACK"] = mk["MENU"], mk["BACK"]
        return k
    mk = menue_karte()
    mk.update(menue_tasten or {})
    k = {}
    for t, e in seite.items():
        if gehoert_menue(t, tuple(x for x in mk if x not in REGLER_NAMEN), menue_regler):
            continue
        if t in ebenen and e:
            text = str(e[0])
            k[t] = (text if "halten" in text else f"{text} (halten + Taste)", matt(e[1], 0.3))
        else:
            k[t] = e
    for t, e in mk.items():
        if t in REGLER_NAMEN and int(t[4:]) not in tuple(menue_regler):
            continue
        if e is not None:
            k[t] = e
    return k


class MenueWeiche:
    """Verteilt Tasten und Regler, solange ein Menü offen ist: was dem Menü gehört (Pfeile, SEL, BACK, MENU, Regler 1),
    geht ans Menü – alles andere an die zuletzt benutzte normale Seite, als wäre das Menü zu. Reine Logik, kein Faden.

        w = tasten.MenueWeiche()
        Taste gedrückt:  for ziel, name, an in w.druck("F1"): …      ziel = "menue" | "seite"
        Taste los:       for ziel, name, an in w.los("F1"): …        ziel = "menue" | "seite" | "angetippt"
        Regler gedreht:  w.drehen(3) → [("seite", "DREH3", None)] (bzw. "menue"; davor ggf. nachgeholte Ebenen-Drücke)

    Ebenen-Tasten (ALT, PAD, CTRL, MIXER, ZS3): der Druck wird zurückgehalten. Kommt, solange sie gehalten wird, eine andere
    Taste oder ein Regler, geht erst der zurückgehaltene Druck an die Seite, dann die Taste – Ebene + Nummer wirkt wie auf der
    Seite, auch mit Pfeilen/SEL (Nummern-Tasten) und Regler 1. Nur angetippt → ("angetippt", name, False): das Fenster wechselt
    nicht (die App zeigt höchstens ein Echo). Das Loslassen geht immer dorthin, wo der Druck hinging."""

    VERFALL_S = 20.0               # so lange gilt eine gehaltene Ebenen-Taste höchstens (verlorenes Loslassen heilt sich)

    def __init__(self, menue_tasten=MENUE_TASTEN, menue_regler=MENUE_REGLER, ebenen=EBENEN_TASTEN, uhr=None):
        self.menue_tasten = tuple(menue_tasten)
        self.menue_regler = tuple(menue_regler)
        self.ebenen = tuple(ebenen)
        self.uhr = uhr or time.monotonic
        self.wartend = []          # gedrückte Ebenen-Tasten, deren Druck noch zurückgehalten wird
        self.weiter = set()        # Ebenen-Tasten, deren Druck schon an die Seite ging
        self.ziel = {}             # Taste → wohin ihr Druck ging (das Loslassen folgt)
        self.seit = {}             # Ebenen-Taste → wann gedrückt

    def _aufraeumen(self):
        """Ebenen-Tasten, deren Loslassen nie kam (älter als VERFALL_S), gelten als losgelassen."""
        j = self.uhr()
        for e in [e for e, t0 in self.seit.items() if j - t0 > self.VERFALL_S]:
            self.seit.pop(e, None)
            if e in self.wartend:
                self.wartend.remove(e)
            self.weiter.discard(e)
            self.ziel.pop(e, None)

    def ebene_gehalten(self):
        """Die gehaltene Ebenen-Taste (zuerst gedrückte) oder None."""
        if self.wartend:
            return self.wartend[0]
        return sorted(self.weiter)[0] if self.weiter else None

    def _nachholen(self):
        ev = [("seite", e, True) for e in self.wartend]
        for e in self.wartend:
            self.weiter.add(e)
            self.ziel[e] = "seite"
        self.wartend = []
        return ev

    def druck(self, name):
        self._aufraeumen()
        if name in self.ebenen:
            self.seit[name] = self.uhr()
        if name in self.ebenen and name not in self.wartend and name not in self.weiter:
            if self.wartend or self.weiter:                  # zweite Ebenen-Taste: beide wirken auf der Seite
                ev = self._nachholen()
                self.weiter.add(name)
                self.ziel[name] = "seite"
                return ev + [("seite", name, True)]
            self.wartend.append(name)
            return []
        gehalten = bool(self.wartend or self.weiter)
        if gehoert_menue(name, self.menue_tasten, self.menue_regler, ebene_gehalten=gehalten):
            self.ziel[name] = "menue"
            return [("menue", name, True)]
        ev = self._nachholen()
        self.ziel[name] = "seite"
        return ev + [("seite", name, True)]

    def los(self, name):
        self.seit.pop(name, None)
        if name in self.wartend:
            self.wartend.remove(name)
            self.ziel.pop(name, None)
            return [("angetippt", name, False)]
        self.weiter.discard(name)
        ziel = self.ziel.pop(name, None)
        if ziel is None:                                    # Druck kam vor dem Menü: nach der Regel entscheiden
            ziel = "menue" if gehoert_menue(name, self.menue_tasten, self.menue_regler) else "seite"
        return [(ziel, name, False)]

    def drehen(self, nr):
        self._aufraeumen()
        name = f"DREH{int(nr)}"
        if gehoert_menue(name, self.menue_tasten, self.menue_regler, ebene_gehalten=bool(self.wartend or self.weiter)):
            return [("menue", name, None)]
        return self._nachholen() + [("seite", name, None)]

    def zuruecksetzen(self, alles=False):
        """Menü ist zu: zurückgehaltene Drücke verfallen (ihr Loslassen tut nichts); was schon an der Seite ist, bleibt.
        alles=True (Menü geht neu auf): die Weiche vergisst alles – das Loslassen alter Drücke geht dann nach der Regel."""
        if alles:
            self.wartend, self.weiter, self.ziel, self.seit = [], set(), {}, {}
            return
        for e in self.wartend:
            self.ziel[e] = "nichts"
            self.seit.pop(e, None)
        self.wartend = []


def menue_durchreichen_text():
    """Ein Satz für Anleitung/Hilfe: was im Menü dem Menü gehört."""
    return ("Im Menü: Pfeile, SEL, BACK, MENU und Regler 1 bedienen das Menü – alle anderen Tasten und Regler wirken wie "
            "auf der letzten Seite. Ebenen-Tasten nur halten (antippen wechselt kein Fenster).")


def rec_regel_text():
    """Die REC-Regel als kurzer Text für Tastenkarten („5 s halten: Aufnahme“)."""
    s_ = REC_HALTEN_S
    zahl = int(s_) if float(s_).is_integer() else str(s_).replace(".", ",")
    return f"{zahl} s halten: Aufnahme"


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
    zuletzt = [0.0]

    def senden_merken(text):
        zuletzt[0] = time.monotonic()
        senden(text)

    aw = Auswerter(senden_merken, name, dienst)
    _log("bereit:", letzter + 1, "Schalter,", npots, "Drehregler")
    led_t = 0.0
    while True:
        jetzt = time.monotonic()
        for idx in range(4, letzter + 1):
            aw.schalter(idx, lib.get_zynswitch(idx, 20 * 1000000), jetzt)
        for i in range(npots):
            d = lib.get_value_zynpot(i)
            if d:
                senden_merken(f"D {i} {int(d)}")
        if jetzt - led_t >= LED_ABSTAND_S:                # Licht ≈ 60 × je Sekunde, unabhängig vom Abfragetakt
            led_t = jetzt
            leds.zeigen()
        time.sleep(abfrage_s(jetzt - zuletzt[0]))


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
