# -*- coding: utf-8 -*-
"""
ZynSimple – Klangteppich: Hintergrundklänge zur Handpan

  Sortiment   8 Richtungen × 8 Einträge (klang_katalog.py) – ein Tipp spielt, weich überblendet
  Würfel      baut neue Vibes aus Fläche, Stütze, Funke und Atmosphäre; gute merken („Eigene“)
  Morph       vier Ecken; die Handpan lenkt: hohe Töne → oben, tiefe → unten, kräftig → rechts, leise → links
  Gesten      nur mit der Handpan steuern: Ton halten, 2×/3× tippen, zwei Töne zusammen – frei belegbar

Der Ton entsteht im Klangkern (klang/klangkern.c), einem eigenen JACK-Programm. Es hört die Handpan selbst (kein Umweg
über Python) und spielt in eine normale Mischpult-Spur „Klangteppich“ (Fader, Mute, Effekte wie jede Spur).
Dieser Teil schickt ihm nur Befehle, wertet die Töne für Gesten und Morph aus und hält die Verbindungen.

Fäden: ein eigener Faden („zs-klang“, 20 Takte/s, ruhig 5/s), nur solange der Klangteppich an ist oder Gesten an sind –
er braucht kaum Rechenzeit (ein paar Zahlen je Ton). Nichts davon läuft im Tk-Faden.
"""
import collections
import copy
import hashlib
import json
import logging
import math
import os
import random
import re
import shutil
import socket
import subprocess
import threading
import time

from . import jack_sicher
from . import klang_katalog as K

log = logging.getLogger("zynsimple")

HIER = os.path.dirname(os.path.abspath(__file__))
HOME_DIR = os.path.dirname(HIER)
DATEI = os.environ.get("ZS_KLANG_DATEI") or os.path.join(HOME_DIR, "klangteppich.json")
KERN_ORDNER = os.environ.get("ZS_KLANG_KERN_ORDNER") or os.path.join(HOME_DIR, ".klangkern")
QUELLE = os.path.join(HIER, "klang", "klangkern.c")
SOCK = os.environ.get("ZS_KLANG_SOCK", "/tmp/zs-klang.sock")
ANTWORT = os.environ.get("ZS_KLANG_ANTWORT", "/tmp/zs-klang-antwort.sock")
SPUR_TITEL = "Klangteppich"
KERN_NAME = "klangkern"

SEITEN = ["auswahl", "wuerfel", "morph", "steuerung", "uebersicht", "eingang", "ausgang", "toene", "rhythmus", "bearbeiten"]
SEITEN_TEXT = {"bearbeiten": "Bearbeiten", "toene": "Töne", "rhythmus": "Rhythmus", "auswahl": "Klänge", "wuerfel": "Würfeln", "morph": "Morph", "steuerung": "Gesten", "uebersicht": "Übersicht",
               "eingang": "Eingang", "ausgang": "Ausgang"}
# Drei Aufbauten zum Vergleichen (Einstellung „klang_aufbau“, 11.11): je Reiter (Schlüssel, Beschriftung, Seiten).
# Dieselbe Reiter-Taste nochmal = nächste Seite dieses Reiters; ZS3 = nächster Reiter.
AUFBAU = {
    "a": [("klaenge", "≈ Klänge", ["auswahl"]), ("wuerfel", "⚄ Würfeln", ["wuerfel"]), ("morph", "✥ Morph", ["morph"]),
          ("gesten", "✋ Gesten", ["steuerung", "toene", "rhythmus"])],
    "b": [("eingang", "① Eingang", ["eingang", "toene", "rhythmus"]), ("klang", "② Klang", ["auswahl", "wuerfel"]),
          ("bewegung", "③ Bewegung", ["morph", "steuerung"]), ("ausgang", "④ Ausgang", ["ausgang"])],
    "c": [("uebersicht", "◉ Übersicht", ["uebersicht"]), ("klaenge", "≈ Klänge", ["auswahl"]),
          ("wuerfel", "⚄ Würfeln", ["wuerfel"]), ("morph", "✥ Morph", ["morph"]), ("gesten", "✋ Gesten", ["steuerung", "toene", "rhythmus"])],
}


def reiter(aufbau):
    return AUFBAU.get(aufbau) or AUFBAU["a"]


def reiter_von(aufbau, seite):
    """Index des Reiters, zu dem diese Seite gehört (-1 = keiner)."""
    for i, (_, _, seiten) in enumerate(reiter(aufbau)):
        if seite in seiten:
            return i
    return -1
MORPH_MODI = ["lenken", "treiben", "fest"]
MORPH_TEXT = {"lenken": "Lenken", "treiben": "Treiben", "fest": "Fest"}

# Was sich mit der Handpan auslösen lässt (Reihenfolge = Liste auf der Gesten-Seite)
AKTIONEN = [
    ("naechster", "Nächster Klang"),
    ("vorheriger", "Voriger Klang"),
    ("richtung", "Nächste Richtung"),
    ("wuerfeln", "Würfeln"),
    ("halten", "Halten an/aus"),
    ("stumm", "Klangteppich an/aus"),
    ("morph", "Morph an/aus"),
    ("morph_modus", "Morph: Lenken · Treiben · Fest"),
]
AKTION_TEXT = dict(AKTIONEN)
# Drehregler: was es einzustellen gibt. art: lin (Schritt dazu) · log (Schritt mal) · ganz (ganze Zahlen).
# wirkt: V (Lautstärke) · fx (Hall/Echo) · klang (Schichten neu schicken) · gesten · – (nur gemerkt)
def _e(titel, grund, lo, hi, schritt, art="lin", zeige="%", wirkt="", morph=False):
    return {"titel": titel, "grund": grund, "min": lo, "max": hi, "schritt": schritt, "art": art, "zeige": zeige,
            "wirkt": wirkt, "morph": morph}


EINSTELLUNGEN = {
    "lautstaerke": _e("Lautstärke", 0.8, 0.0, 1.5, 0.02, wirkt="V"),
    "hall": _e("Hall", 1.0, 0.0, 2.0, 0.05, wirkt="fx"),
    "echo": _e("Echo", 1.0, 0.0, 2.0, 0.05, wirkt="fx"),
    "hell": _e("Helligkeit", 1.0, 0.25, 4.0, 1.08, art="log", wirkt="klang"),
    "oktave": _e("Oktave", 0, -2, 2, 1, art="ganz", zeige="okt", wirkt="klang"),
    "atmo": _e("Geräusche", 1.0, 0.0, 2.0, 0.05, wirkt="klang"),
    "raum": _e("Raumgröße", 1.0, 0.3, 1.6, 0.05, wirkt="fx"),
    "breite": _e("Stereo-Breite", 1.0, 0.0, 1.5, 0.05, wirkt="fx"),
    "echozeit": _e("Echo-Zeit", 1.0, 0.5, 2.0, 1.06, art="log", wirkt="fx"),
    "ueberblenden": _e("Überblenden", 2.5, 0.1, 12.0, 0.25, zeige="s"),
    "wildheit": _e("Wildheit", 0.4, 0.0, 1.0, 0.05),
    "traegheit": _e("Trägheit", 3.0, 0.3, 20.0, 1.12, art="log", zeige="s", morph=True),
    "drift": _e("Drift", 0.35, 0.0, 1.0, 0.05, morph=True),
    "haltezeit": _e("Haltezeit", 1.5, 0.6, 5.0, 0.1, zeige="s", wirkt="gesten"),
    # Ausdünnen (06.12.: „die meisten Teppiche sind ein Brei“): nur jeder x-te Handpan-Ton spielt den Teppich an,
    # und/oder nur kräftige Anschläge. Wirkt im Klangkern selbst (keine Verzögerung).
    "jeder": _e("Jeder x-te Ton", 1, 1, 8, 1, art="ganz", zeige="x", wirkt="kern"),
    "anschlag": _e("Nur ab Anschlag", 0, 0, 120, 10, art="ganz", zeige="vel", wirkt="kern"),
    # Rhythmus (08.12.: „der Teppich soll einem Pattern folgen – 2 mit, 1 nicht …, dem Hintergrund einen stärkeren
    # Takt geben, ohne jede Note nachzuspielen“): Muster über die Anschläge, dazu Lebendigkeit, Atempause, Tupfer.
    "muster_nr": _e("Rhythmus", 0, 0, 0, 1, art="ganz", zeige="muster", wirkt="muster"),
    "lebendig": _e("Lebendig", 0.0, 0.0, 1.0, 0.05, wirkt="kern"),
    "atem": _e("Atempause", 0.0, 0.0, 4.0, 0.1, zeige="s0", wirkt="kern"),
    "tupfer": _e("Tupfer", 0.0, 0.0, 2.0, 0.05, zeige="tupfer", wirkt="kern"),
    "nur_neue": _e("Nur neue Töne", 0, 0, 1, 1, art="ganz", zeige="anaus", wirkt="kern"),
    # Takt (08.12.: „dem Takt der TR-8S folgen, Delays/Echo im Verhältnis, Töne im Takt des Beats – die Handpan groovt
    # frei dazwischen“). Wirkt nur, solange MIDI-Clock kommt; sonst zählt der Rhythmus wie gehabt die Anschläge.
    "takt_an": _e("Im Takt", 1, 0, 1, 1, art="ganz", zeige="anaus", wirkt="kern"),
    "raster": _e("Raster", 1, 0, 10, 1, art="ganz", zeige="raster", wirkt="kern"),
    # 15.12.: „automatisch die BPM, die man mit der Handpan spielt, erkennen … alle 1, 2, 3, 4, 8, 16 Takte“ – ohne MIDI-Clock
    # schätzt der Kern das Tempo aus den Anschlägen; schnelle Wirbel zählen dafür kaum.
    "takt_auto": _e("Tempo aus der Handpan", 1, 0, 1, 1, art="ganz", zeige="anaus", wirkt="kern"),
    "weiter": _e("Weiterpulsen", 0, 0, 8, 1, art="ganz", zeige="takte", wirkt="kern"),
    "echo_takt": _e("Echo im Takt", 2, 0, 6, 1, art="ganz", zeige="echotakt", wirkt="kern"),
}
# Rasterschritte des Rhythmus im Takt (MIDI-Clock-Ticks, 24 je Viertel)
RASTER = [("1/16", 6), ("1/8", 12), ("1/4", 24), ("1/8 Triole", 8), ("1/2", 48),
          ("1 Takt", 96), ("2 Takte", 192), ("3 Takte", 288), ("4 Takte", 384), ("8 Takte", 768), ("16 Takte", 1536)]
# Echo-Zeit im Tempo (frei = wie der Klang es mitbringt)
ECHO_TAKT = [("frei", 0), ("1/4", 24), ("1/8 punktiert", 18), ("1/8", 12), ("1/16", 6), ("1/4 Triole", 16), ("1/2", 48)]
# Fertige Rhythmen. Zeichen je Schritt: ● voll · · leise · ? vielleicht · – Pause (der Kern bekommt 2/1/3/0).
# Gezählt werden die Anschläge, die die Handpan spielt (nach „Jeder x-te“, „Nur ab Anschlag“ und den Tönen).
# Nach 2,5 s ohne Anschlag beginnt das Muster wieder vorn – jede Phrase startet auf Schritt 1.
MUSTER = [
    ("Jeder Ton", "●"),
    ("2 mit · 1 nicht", "●●–"),
    ("1 mit · 1 nicht", "●–"),
    ("1 mit · 2 nicht", "●––"),
    ("Betont auf 1", "●···"),
    ("Welle", "●·–·"),
    ("Puls (1 von 4)", "●–––"),
    ("3 + 3 + 2", "●––●––●–"),
    ("Frage · Antwort", "●●––··––"),
    ("Clave", "●––●––●–––●–●–––"),
    ("Tresillo leise", "●··●··●·"),
    ("Selten (1 von 8)", "●–––––––"),
    ("Halb-halb (Zufall)", "?"),
]
MUSTER_ZEICHEN = {"●": 2, "·": 1, "?": 3, "–": 0}
EINSTELLUNGEN["muster_nr"]["max"] = len(MUSTER) - 1


def muster_text(m):
    """Nur erlaubte Zeichen, 1–16 Schritte (sonst „●“)."""
    m = "".join(c for c in str(m or "") if c in MUSTER_ZEICHEN)[:16]
    return m or "●"


def muster_befehl(m, lebendig):
    m = muster_text(m)
    return "Y %d %s %.2f" % (len(m), " ".join(str(MUSTER_ZEICHEN[c]) for c in m), max(0.0, min(1.0, float(lebendig))))


def muster_name(m):
    m = muster_text(m)
    for name, z in MUSTER:
        if z == m:
            return name
    return "Eigener Rhythmus"

# Grundbelegung je Seite; „eintrag/richtung/zeile“ sind Wähl-Regler (drücken = antippen)
REGLER_GRUND = {
    "auswahl": ["eintrag", "richtung", "lautstaerke", "hall"],
    "wuerfel": ["wildheit", "echo", "lautstaerke", "hall"],
    "morph": ["traegheit", "drift", "lautstaerke", "hall"],
    "steuerung": ["zeile", "haltezeit", "lautstaerke", "hall"],
    "uebersicht": ["lautstaerke", "hall", "hell", "jeder"],
    "eingang": ["lautstaerke", "jeder", "anschlag", "hall"],
    "ausgang": ["lautstaerke", "hall", "echo", "raum"],
    "toene": ["jeder", "anschlag", "lautstaerke", "hall"],
    "rhythmus": ["muster_nr", "raster", "lebendig", "tupfer"],
}
WAEHL_REGLER = {"auswahl": ["eintrag", "richtung"], "steuerung": ["zeile"]}
# Reihenfolge beim Durchschalten (grobe vorn)
REGLER_REIHE = ["lautstaerke", "hall", "echo", "jeder", "anschlag", "muster_nr", "lebendig", "atem", "tupfer", "nur_neue",
                "takt_an", "raster", "takt_auto", "weiter", "echo_takt", "hell", "oktave", "atmo", "ueberblenden", "wildheit", "traegheit", "drift",
                "raum", "breite", "echozeit", "haltezeit"]


def regler_auswahl(seite):
    return WAEHL_REGLER.get(seite, []) + REGLER_REIHE


GESTEN_TYPEN = {"halten": "halten", "doppelt": "2× tippen", "dreifach": "3× tippen", "zusammen": "zusammen"}

GRUNDSTAND = {
    "version": 1,
    "aktiv": False,
    "quelle": "einzeln",                 # einzeln (Auswahl/Würfel) | morph
    "seite": "auswahl",
    "richtung": 0,
    "eintrag": 0,
    "aktuell": None,                     # Vibe (mit "ref": [r, e], wenn aus dem Sortiment)
    "lautstaerke": 0.8,
    "hall": 1.0,
    "echo": 1.0,
    "hell": 1.0,
    "oktave": 0,
    "atmo": 1.0,
    "raum": 1.0,
    "breite": 1.0,
    "echozeit": 1.0,
    "ueberblenden": 2.5,
    "wildheit": 0.4,
    "regler": {},                        # eigene Belegung der Drehregler je Seite
    "jeder": 1,                          # Ausdünnen: nur jeder x-te Handpan-Ton spielt den Teppich an
    "anschlag": 0,                       # … und nur ab dieser Anschlagstärke
    "aus_noten": [],                     # diese Handpan-Töne (MIDI-Nummern) spielen den Teppich nie an
    "muster": "●",                       # Rhythmus über die Anschläge (siehe MUSTER), "●" = jeder Ton
    "muster_nr": 0,
    "lebendig": 0.0,                     # 0 = Muster genau · 1 = locker (Schritte fallen aus / kommen leise dazu)
    "atem": 0.0,                         # nach einem Teppich-Ton so viele Sekunden keinen weiteren
    "tupfer": 0.0,                       # > 0: Teppich-Töne nur kurz (s) statt gehalten – kleine Akzente
    "nur_neue": 0,                       # 1: derselbe Ton nochmal spielt den Teppich nicht an
    "takt_an": 1,                        # Rhythmus im Takt der Drum-Machine (nur, solange MIDI-Clock kommt)
    "raster": 1,                         # Index in RASTER (1/8 … 16 Takte)
    "takt_auto": 1,                      # ohne MIDI-Clock: Tempo aus dem Handpan-Spiel erkennen
    "weiter": 0,                         # Takte weiterpulsen ohne neue Töne (0 = aus)
    "echo_takt": 2,                      # Index in ECHO_TAKT (1/8 punktiert)
    "verlauf": [],
    "eigene": [],
    "morph": {"ecken": [{"ref": [1, 3]}, {"ref": [2, 3]}, {"ref": [0, 7]}, {"ref": [6, 4]}],
              "modus": "lenken", "pos": [0.5, 0.5], "traegheit": 3.0, "drift": 0.35},
    "gesten_an": True,
    "haltezeit": 1.5,
    # Ab Werk nur Halten (kommt beim normalen Spielen nicht vor) – Tippen/Zusammen legt man sich selbst an
    "gesten": {"naechster": {"typ": "halten", "noten": ["tief"]},
               "wuerfeln": {"typ": "halten", "noten": ["hoch"]}},
    "noten": {},
}

NOTEN_NAMEN = ["C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "H"]


def sek(x):
    """1.5 → „1,5 s“"""
    return f"{float(x):.1f} s".replace(".", ",")


def notenname(n):
    if n == "tief":
        return "tiefster Ton"
    if n == "hoch":
        return "höchster Ton"
    try:
        n = int(n)
        return f"{NOTEN_NAMEN[n % 12]}{n // 12 - 1}"
    except (TypeError, ValueError):
        return "?"


def geste_text(g):
    if not g:
        return "–"
    noten = " + ".join(notenname(n) for n in g.get("noten") or [])
    return f"{noten} {GESTEN_TYPEN.get(g.get('typ'), '')}".strip()


# ---------------------------------------------------------------------------------------------------------------------
# Gesten-Erkenner (reine Logik, Zeiten in Sekunden)
# ---------------------------------------------------------------------------------------------------------------------
class Gesten:
    """Erkennt Halten, 2×/3× Tippen und zwei Töne zusammen. Liefert Aktionen über pruefen()/an()/aus()/tick().

    Halten: Viele digitale Handpans melden das Loslassen sofort, manche erst, wenn der Ton verklungen ist. Darum misst der
    Erkenner, wie lange normale Töne „gedrückt“ bleiben, und verlangt für Halten deutlich länger (mindestens haltezeit).
    Kommt fast nie eine Loslass-Meldung, ist Halten nicht erkennbar (kein_loslassen) – dann helfen Tippen oder Zusammen."""

    TIPP_FENSTER = 0.45       # zwischen zwei Tipps höchstens
    ZUSAMMEN = 0.08           # zwei Töne „zusammen“
    VERWAIST = 25.0           # ohne Loslassen: nach so langer Zeit vergessen

    def __init__(self, haltezeit=1.5):
        self.haltezeit = haltezeit
        self.gesten = {}           # aktion → {"typ", "noten": [int]}
        self.unten = {}            # note → {"t", "gefeuert"}
        self.tipps = {}            # note → [zeiten]
        self.warten = []           # (frist, aktion, note) – Doppeltipp wartet, ob ein dritter kommt
        self.an_zeiten = collections.deque(maxlen=8)    # (t, note) für „zusammen“
        self.dauern = collections.deque(maxlen=40)      # wie lange normale Töne gedrückt bleiben
        self.mit_aus, self.ohne_aus = 0, 0
        self.lernen = None         # {"bis", "ereignisse": [], "erste"}
        self.gelernt = None        # Ergebnis des Lernens: {"typ", "noten"} oder {"fehler"}

    # -- Einstellungen
    def setzen(self, gesten_aufgeloest, haltezeit):
        self.gesten = {a: g for a, g in (gesten_aufgeloest or {}).items() if g and g.get("noten")}
        self.haltezeit = max(0.6, float(haltezeit))

    def halte_schwelle(self):
        if len(self.dauern) >= 5:
            typisch = sorted(self.dauern)[len(self.dauern) // 2]
            return max(self.haltezeit, typisch * 1.6 + 0.35)
        return self.haltezeit

    def kein_loslassen(self):
        n = self.mit_aus + self.ohne_aus
        return n >= 10 and self.ohne_aus > 0.7 * n

    # -- Ereignisse
    def an(self, note, t):
        out = []
        if self.lernen is not None:
            self._lern_ereignis("an", note, t)
        self.unten[note] = {"t": t, "gefeuert": False}
        # zusammen
        for (t0, n0) in list(self.an_zeiten):
            if n0 != note and t - t0 <= self.ZUSAMMEN:
                for aktion, g in self.gesten.items():
                    if g["typ"] == "zusammen" and set(g["noten"][:2]) == {n0, note}:
                        out.append(aktion)
        self.an_zeiten.append((t, note))
        # tippen
        z = [x for x in self.tipps.get(note, []) if t - x <= self.TIPP_FENSTER * 3]
        if z and t - z[-1] > self.TIPP_FENSTER:
            z = []
        z.append(t)
        self.tipps[note] = z
        hat3 = any(g["typ"] == "dreifach" and g["noten"][0] == note for g in self.gesten.values())
        for aktion, g in self.gesten.items():
            if g["noten"][0] != note:
                continue
            if g["typ"] == "dreifach" and len(z) == 3:
                out.append(aktion)
                self.warten = [w for w in self.warten if w[2] != note]
                self.tipps[note] = []
            elif g["typ"] == "doppelt" and len(z) == 2:
                if hat3:
                    self.warten.append((t + self.TIPP_FENSTER, aktion, note))
                else:
                    out.append(aktion)
                    self.tipps[note] = []
        if self.lernen is not None:
            return []                 # beim Lernen nichts auslösen
        return out

    def aus(self, note, t):
        if self.lernen is not None:
            self._lern_ereignis("aus", note, t)
        u = self.unten.pop(note, None)
        if u is not None:
            self.mit_aus += 1
            if not u["gefeuert"]:
                self.dauern.append(t - u["t"])
        return []

    def tick(self, t):
        out = []
        schwelle = self.halte_schwelle()
        for note, u in list(self.unten.items()):
            if t - u["t"] > self.VERWAIST:
                self.unten.pop(note, None)
                self.ohne_aus += 1
                continue
            if not u["gefeuert"] and t - u["t"] >= schwelle:
                u["gefeuert"] = True
                if self.lernen is not None:
                    self._lern_ereignis("halten", note, t)
                    continue
                for aktion, g in self.gesten.items():
                    if g["typ"] == "halten" and g["noten"][0] == note:
                        out.append(aktion)
        bleiben = []
        for frist, aktion, note in self.warten:
            if t >= frist:
                if len(self.tipps.get(note, [])) == 2 and self.lernen is None:
                    out.append(aktion)
                    self.tipps[note] = []
            else:
                bleiben.append((frist, aktion, note))
        self.warten = bleiben
        if self.lernen is not None:
            self._lern_pruefen(t)
        return out

    # -- Lernen: Geste vorspielen
    def lernen_start(self, t, warten=10.0):
        self.lernen = {"bis": t + warten, "ereignisse": [], "erste": None}
        self.gelernt = None

    def lernen_abbrechen(self):
        self.lernen = None

    def _lern_ereignis(self, art, note, t):
        L = self.lernen
        if L["erste"] is None and art == "an":
            L["erste"] = t
            L["bis"] = t + max(2.4, self.halte_schwelle() + 0.6)
        L["ereignisse"].append((art, note, t))

    def _lern_pruefen(self, t):
        L = self.lernen
        ev = L["ereignisse"]
        halte = [e for e in ev if e[0] == "halten"]
        if halte and sum(1 for e in ev if e[0] == "an") == 1:     # genau ein Ton, lange gehalten
            self._lern_ende({"typ": "halten", "noten": [halte[0][1]]})
            return
        if t < L["bis"]:
            return
        ans = [(n, tt) for a, n, tt in ev if a == "an"]
        if not ans:
            self._lern_ende({"fehler": "Kein Ton gekommen – ist die Handpan angelernt und eingesteckt?"})
            return
        if len(ans) >= 2 and ans[1][0] != ans[0][0] and ans[1][1] - ans[0][1] <= self.ZUSAMMEN * 1.5:
            self._lern_ende({"typ": "zusammen", "noten": sorted([ans[0][0], ans[1][0]])})
            return
        erste = ans[0][0]
        gleich = [tt for n, tt in ans if n == erste]
        kette = 1
        for a, b in zip(gleich, gleich[1:]):
            if b - a <= self.TIPP_FENSTER:
                kette += 1
            else:
                break
        if kette >= 3:
            self._lern_ende({"typ": "dreifach", "noten": [erste]})
        elif kette == 2:
            self._lern_ende({"typ": "doppelt", "noten": [erste]})
        elif self.kein_loslassen():
            self._lern_ende({"fehler": "Nur ein Ton erkannt. Deine Handpan meldet das Loslassen nicht – nimm 2× oder "
                                       "3× tippen oder zwei Töne zusammen."})
        else:
            self._lern_ende({"fehler": f"Nur ein Ton erkannt – halte ihn länger ({sek(self.halte_schwelle())}) oder "
                                       "tippe 2–3× schnell."})

    def _lern_ende(self, erg):
        self.gelernt = erg
        self.lernen = None


# ---------------------------------------------------------------------------------------------------------------------
# Morph-Lenker (reine Logik)
# ---------------------------------------------------------------------------------------------------------------------
class MorphLenker:
    """Die Handpan lenkt den Punkt im Morph-Feld: Tonhöhe (Rang unter den Tönen der Handpan) → oben/unten,
    Anschlag (gemessen an deinem eigenen Spiel) → links/rechts. Der Punkt gleitet mit „Trägheit“ hinterher."""

    def __init__(self, pos=(0.5, 0.5)):
        self.pos = [float(pos[0]), float(pos[1])]
        self.ziel = list(self.pos)
        self.velos = collections.deque(maxlen=48)
        self.spur = collections.deque(maxlen=14)
        self.letzte = -1e9
        self.anfang = time.monotonic()

    def _velo_norm(self, vel):
        v = sorted(self.velos)
        if len(v) < 8:
            lo, hi = 35.0, 115.0
        else:
            lo, hi = v[int(len(v) * 0.1)], v[int(len(v) * 0.9) - 1]
            if hi - lo < 20:
                m = (hi + lo) / 2
                lo, hi = m - 10, m + 10
        return max(0.0, min(1.0, (vel - lo) / (hi - lo)))

    def note(self, rang, vel, t):
        self.velos.append(float(vel))
        x = self._velo_norm(float(vel))
        a = 0.35
        self.ziel[1] += (max(0.0, min(1.0, rang)) - self.ziel[1]) * a
        self.ziel[0] += (x - self.ziel[0]) * a
        self.letzte = t

    def setzen(self, x, y):
        self.pos = [max(0.0, min(1.0, x)), max(0.0, min(1.0, y))]
        self.ziel = list(self.pos)

    def schritt(self, dt, modus, traegheit, drift, t):
        if modus == "fest":
            return False
        zx, zy = self.ziel
        if modus == "treiben":
            # ein langsamer Bogen um den Mittelpunkt; ohne Spiel übernimmt er ganz
            ph = (t - self.anfang)
            bx = 0.5 + 0.38 * math.sin(ph * 0.051) * math.cos(ph * 0.017)
            by = 0.5 + 0.38 * math.sin(ph * 0.037 + 1.3)
            ruhe = max(0.0, min(1.0, (t - self.letzte - 4.0) / 6.0))
            anteil = max(drift * 0.6, ruhe)
            zx += (bx - zx) * anteil
            zy += (by - zy) * anteil
        k = 1.0 - math.exp(-dt / max(0.2, float(traegheit)))
        alt = tuple(self.pos)
        self.pos[0] += (zx - self.pos[0]) * k
        self.pos[1] += (zy - self.pos[1]) * k
        if abs(self.pos[0] - alt[0]) + abs(self.pos[1] - alt[1]) > 0.004:
            if not self.spur or abs(self.spur[-1][0] - self.pos[0]) + abs(self.spur[-1][1] - self.pos[1]) > 0.03:
                self.spur.append(tuple(self.pos))
            return True
        return False


def morph_gewichte(x, y):
    """Ecken 0 oben links · 1 oben rechts · 2 unten links · 3 unten rechts (oben = hohe Töne, rechts = kräftig).
    Wurzel der Flächenanteile: gleiche Lautheit beim Mischen."""
    x, y = max(0.0, min(1.0, x)), max(0.0, min(1.0, y))
    b = [(1 - x) * y, x * y, (1 - x) * (1 - y), x * (1 - y)]
    return [math.sqrt(max(0.0, v)) for v in b]


# ---------------------------------------------------------------------------------------------------------------------
# Klangkern: bauen, starten, Befehle schicken
# ---------------------------------------------------------------------------------------------------------------------
def _fingerabdruck(quelle=None):
    try:
        with open(quelle or QUELLE, "rb") as f:
            return hashlib.sha1(f.read()).hexdigest()[:10]
    except OSError:
        return "fehlt"


def kern_pfad(quelle=None, name=KERN_NAME):
    """Übersetztes Programm zu dieser Quelle (Klangkern; der Gesangskern nutzt denselben Weg, siehe gesang.py)."""
    return os.path.join(KERN_ORDNER, f"{name}-{_fingerabdruck(quelle)}")


def kern_da():
    p = kern_pfad()
    return os.path.isfile(p) and os.access(p, os.X_OK)


def kern_bauen(melden=None, apt_erlaubt=True, quelle=None, name=KERN_NAME, flaggen=()):  # hintergrund – nur im Faden „zs-klang“ (und in Tests)
    """Klangkern übersetzen (wenige Sekunden). Fehlen gcc oder die JACK-Kopfdateien, werden sie geholt (nicht im
    Auftritts-Modus). → (ok, text). Alte Fassungen werden weggeräumt."""
    melden = melden or (lambda t: None)
    ziel = kern_pfad(quelle, name)
    if os.path.isfile(ziel):
        return True, "fertig"
    os.makedirs(KERN_ORDNER, exist_ok=True)
    fehlt = []
    if not shutil.which("gcc"):
        fehlt.append("gcc")
    if not os.path.exists("/usr/include/jack/jack.h"):
        fehlt.append("libjack-jackd2-dev")
    if fehlt:
        if not apt_erlaubt:
            return False, "Klangkern braucht noch " + ", ".join(fehlt) + " – im Auftritts-Modus wird nichts geladen"
        melden("Lade Werkzeug: " + ", ".join(fehlt))
        try:
            subprocess.run(["apt-get", "install", "-y", "-q", "--no-install-recommends"] + fehlt, capture_output=True,
                           timeout=600, env=dict(os.environ, DEBIAN_FRONTEND="noninteractive"))
        except Exception as e:
            return False, f"Werkzeug ließ sich nicht laden ({e})"
        if not shutil.which("gcc") or not os.path.exists("/usr/include/jack/jack.h"):
            return False, "gcc oder JACK-Kopfdateien fehlen noch (kein Internet?)"
    melden("Übersetze den Klangkern …")
    teil = ziel + ".teil"
    try:
        r = subprocess.run(["nice", "-n", "10", "gcc", "-O2", *flaggen, "-o", teil, quelle or QUELLE, "-ljack", "-lm", "-lpthread"],
                           capture_output=True, text=True, timeout=180)
    except Exception as e:
        return False, f"Übersetzen ging nicht ({e})"
    if r.returncode != 0 or not os.path.isfile(teil):
        log.warning("Klangkern: gcc: " + (r.stderr or "")[-600:])
        return False, "Übersetzen ging nicht: " + ((r.stderr or "").strip().splitlines() or ["?"])[-1][:120]
    os.replace(teil, ziel)
    for alt in os.listdir(KERN_ORDNER):
        if alt.startswith(name + "-") and os.path.join(KERN_ORDNER, alt) != ziel:
            try:
                os.remove(os.path.join(KERN_ORDNER, alt))
            except OSError:
                pass
    return True, "fertig"


class Klangteppich:
    def __init__(self, bridge, settings):
        self.b = bridge
        self.settings = settings
        self.st = self._laden()
        self.gesten = Gesten(self.st.get("haltezeit", 1.5))
        m = self.st["morph"]
        self.lenker = MorphLenker(m.get("pos", (0.5, 0.5)))
        self.q = collections.deque(maxlen=256)      # (art, note, vel, t) von der Handpan
        self.hinweis = None                          # Meldung für den Bildschirm (holt screen.tick ab)
        self.halten = False
        self.platz = 0                               # Einzeln: welcher Platz gerade klingt (0/1)
        self.kern = None                             # subprocess des Klangkerns
        self.kern_stat = {}                          # letzte STAT-Meldung
        self.kern_zeit = 0.0
        self.bau = {"laeuft": False, "text": "", "fehler": None}
        self.lern_aktion = None
        self._faden = None
        self._lauf = False
        self._sock = None
        self._antwort = None
        self._raus = collections.deque()
        self._wecker = threading.Event()
        self.proben_bereit = {}                      # Kürzel → Satz-Nummer (vom Klangkern bestätigt)
        self._proben_geschickt = set()
        self.proben_stand = ""
        self._proben_faden = None
        self._dirty = 0.0
        self._w_gesendet = None
        self._fx_gesendet = None
        self._letzte_pflege = 0.0
        self._letztes_h = 0.0
        self._lock = threading.RLock()
        self._jc_eigen = None
        self._spur_anlegen_t = 0.0
        if self.st.get("aktiv") or self.st.get("gesten_an"):
            self.starten()

    # ------------------------------------------------------------------------------------------------------------------
    # Zustand
    def _laden(self):
        st = copy.deepcopy(GRUNDSTAND)
        try:
            from . import sicher
            d = sicher.json_lesen(DATEI, None)
        except Exception:
            d = None
            try:
                with open(DATEI, encoding="utf-8") as f:
                    d = json.load(f)
            except Exception:
                d = None
        if isinstance(d, dict):
            for k, v in d.items():
                if k == "morph" and isinstance(v, dict):
                    st["morph"].update(v)
                elif k in st:
                    st[k] = v
        st["seite"] = st.get("seite") if st.get("seite") in SEITEN and st.get("seite") != "bearbeiten" else "auswahl"
        st["muster"] = muster_text(st.get("muster"))
        if not isinstance(st.get("aus_noten"), list):
            st["aus_noten"] = []
        if st["morph"].get("modus") not in MORPH_MODI:
            st["morph"]["modus"] = "lenken"
        if not isinstance(st["morph"].get("ecken"), list) or len(st["morph"]["ecken"]) != 4:
            st["morph"]["ecken"] = copy.deepcopy(GRUNDSTAND["morph"]["ecken"])
        st["eigene"] = [v for v in st.get("eigene") or [] if isinstance(v, dict)][:24]
        st["verlauf"] = [v for v in st.get("verlauf") or [] if isinstance(v, dict)][-12:]
        if not isinstance(st.get("gesten"), dict):
            st["gesten"] = copy.deepcopy(GRUNDSTAND["gesten"])
        if not isinstance(st.get("noten"), dict):
            st["noten"] = {}
        if not isinstance(st.get("regler"), dict):
            st["regler"] = {}
        return st

    def merken(self):
        self._dirty = time.monotonic()

    def _speichern(self):
        st = copy.deepcopy(self.st)
        st["morph"]["pos"] = [round(self.lenker.pos[0], 3), round(self.lenker.pos[1], 3)]
        try:
            from . import sicher
            sicher.json_schreiben(DATEI, st)
        except Exception:
            try:
                d = os.path.dirname(DATEI)
                if d:
                    os.makedirs(d, exist_ok=True)
                with open(DATEI + ".neu", "w", encoding="utf-8") as f:
                    json.dump(st, f, ensure_ascii=False)
                os.replace(DATEI + ".neu", DATEI)
            except Exception as e:
                log.debug(f"Klangteppich speichern: {e}")

    # ------------------------------------------------------------------------------------------------------------------
    # Sortiment und was gerade klingt
    def richtungen(self):
        """Die Richtungen fürs Bild: 8 feste + „Eigene“, wenn es gemerkte gibt."""
        out = [{"key": r["key"], "name": r["name"], "farbe": r["farbe"], "led": r["led"], "eintraege": r["eintraege"]}
               for r in K.RICHTUNGEN]
        if self.st["eigene"]:
            out.append(dict(K.EIGENE, eintraege=self.st["eigene"]))
        return out

    def vibe_aus(self, eintrag):
        """Gespeicherten Eintrag auflösen (Sortiment über ref → immer die aktuelle Fassung)."""
        if not isinstance(eintrag, dict):
            return None
        ref = eintrag.get("ref")
        if ref and len(ref) == 2 and not eintrag.get("gewuerfelt"):
            v = K.eintrag(int(ref[0]), int(ref[1]))
            if v is not None:
                v["ref"] = [int(ref[0]), int(ref[1])]
                return v
        if eintrag.get("schichten") is not None or eintrag.get("atmo"):
            return copy.deepcopy(eintrag)
        return None

    def aktuell(self):
        v = self.vibe_aus(self.st.get("aktuell"))
        return v

    def ecke(self, i):
        try:
            return self.vibe_aus(self.st["morph"]["ecken"][i])
        except (IndexError, TypeError):
            return None

    def ist_an(self):
        return bool(self.st.get("aktiv"))

    def stand(self):
        """Alles, was das Bild braucht – billig, ohne Warten."""
        g = self.gesten
        return {"aktiv": self.ist_an(), "quelle": self.st["quelle"], "seite": self.st["seite"],
                "richtung": self.st["richtung"], "eintrag": self.st["eintrag"], "aktuell": self.aktuell(),
                "halten": self.halten, "lautstaerke": self.st["lautstaerke"], "hall": self.st["hall"],
                "wildheit": self.st["wildheit"], "ueberblenden": self.st["ueberblenden"],
                "morph": {"modus": self.st["morph"]["modus"], "pos": tuple(self.lenker.pos),
                          "ziel": tuple(self.lenker.ziel), "spur": list(self.lenker.spur),
                          "traegheit": self.st["morph"]["traegheit"], "drift": self.st["morph"]["drift"]},
                "kern": self.kern_status(), "bau": dict(self.bau), "stat": dict(self.kern_stat),
                "lernen": self.lern_aktion, "kein_loslassen": g.kein_loslassen(), "schwelle": g.halte_schwelle(),
                "bekannte": self.bekannte_noten(), "proben": self.proben_stand,
                "proben_n": len(self.proben_bereit)}

    def kern_status(self):
        if self.bau.get("laeuft"):
            return "baut"
        if self.kern is not None and self.kern.poll() is None:
            return "laeuft" if time.monotonic() - self.kern_zeit < 3.0 else "startet"
        if self.bau.get("fehler"):
            return "fehler"
        return "aus"

    # ------------------------------------------------------------------------------------------------------------------
    # Aktionen (Tasten, Touch, Gesten, Handy) – laufen in jedem Faden, schicken nur Befehle
    def waehlen(self, r, e):
        rs = self.richtungen()
        if not 0 <= r < len(rs) or not 0 <= e < len(rs[r]["eintraege"]):
            return None
        with self._lock:
            self.st["richtung"], self.st["eintrag"] = r, e
            if r < len(K.RICHTUNGEN):
                v = K.eintrag(r, e)
                v["ref"] = [r, e]
            else:
                v = copy.deepcopy(rs[r]["eintraege"][e])
            self._einzeln_spielen(v)
        return v["name"]

    def naechster(self, d=1):
        rs = self.richtungen()
        r = max(0, min(len(rs) - 1, self.st["richtung"]))
        n = len(rs[r]["eintraege"]) or 1
        return self.waehlen(r, (self.st["eintrag"] + d) % n)

    def richtung_weiter(self, d=1):
        rs = self.richtungen()
        r = (self.st["richtung"] + d) % len(rs)
        return self.waehlen(r, 0)

    def wuerfeln(self, richtung=None):
        with self._lock:
            key = None
            if richtung is not None and 0 <= richtung < len(K.RICHTUNGEN):
                key = K.RICHTUNGEN[richtung]["key"]
            v = K.wuerfeln(self.st["wildheit"], random.Random(), key)
            self.st["verlauf"] = (self.st["verlauf"] + [v])[-12:]
            self._einzeln_spielen(v)
        return v["name"]

    def wuerfel_zurueck(self):
        with self._lock:
            ver = self.st["verlauf"]
            akt = self.st.get("aktuell") or {}
            i = next((k for k in range(len(ver) - 1, -1, -1) if ver[k].get("name") == akt.get("name")), len(ver))
            if i <= 0:
                return None
            v = copy.deepcopy(ver[i - 1])
            self._einzeln_spielen(v)
        return v["name"]

    def merken_eigen(self):
        from . import dauertest
        if dauertest.gesperrt("Klangteppich merken"):
            return None
        v = self.aktuell()
        if not v:
            return None
        with self._lock:
            v = copy.deepcopy(v)
            if v.get("ref"):                       # aus dem Sortiment: eigene Kopie mit festen Werten
                v.pop("ref", None)
                v["gewuerfelt"] = True
            namen = {e.get("name") for e in self.st["eigene"]}
            if v.get("name") in namen:
                return v["name"]
            v["kurz"] = "gemerkt"
            self.st["eigene"] = (self.st["eigene"] + [v])[-24:]
            self.merken()
        return v["name"]

    # ---- Klang live bearbeiten (klang_bearbeiten.py) ----------------------------------------------------------------
    def bearb_start(self, zurueck=None):
        """Den gerade spielenden Klang bearbeiten: feste Kopie als „aktuell“, Original merken, Seite „Bearbeiten“."""
        from . import klang_bearbeiten as KB
        v = self.aktuell()
        if not v:
            return None
        if self.st["quelle"] != "einzeln":
            return None
        with self._lock:
            kopie = KB.kopie(v)
            self.st["bearb"] = {"original": copy.deepcopy(kopie), "ziel": self.st.get("bearb", {}).get("ziel", "s0"),
                                "zurueck": zurueck or self.st.get("seite", "auswahl")}
            self.st["aktuell"] = kopie
        self.seite("bearbeiten")
        return kopie.get("name")

    def bearb(self):
        return self.st.get("bearb") or {}

    def bearb_ziel(self, ziel=None, d=0):
        from . import klang_bearbeiten as KB
        b = self.st.setdefault("bearb", {})
        z = b.get("ziel", "s0")
        if ziel in KB.ZIELE:
            z = ziel
        elif d:
            z = KB.ZIELE[(KB.ZIELE.index(z) + d) % len(KB.ZIELE)] if z in KB.ZIELE else "s0"
        b["ziel"] = z
        return z

    def bearb_wirken(self, ziel):
        """Eine Änderung hörbar machen – sofort, ohne Überblenden."""
        v = self.aktuell()
        if not v:
            return
        if ziel == "raum":
            self._fx_senden(sofort=True)
        else:
            self._platz_belegen(self.platz, v)
        self.merken()

    def bearb_drehen(self, key, d, ziel=None):
        from . import klang_bearbeiten as KB
        z = ziel or self.bearb().get("ziel", "s0")
        v = self.st.get("aktuell")
        if not isinstance(v, dict) or v.get("ref") or key not in KB.tabelle(z):
            return None
        with self._lock:
            KB.drehen(v, z, key, d)
        self.bearb_wirken(z)
        return KB.text(v, z, key)

    def bearb_grund(self, key, ziel=None):
        """Regler drücken: dieser Wert wie im Original."""
        from . import klang_bearbeiten as KB
        z = ziel or self.bearb().get("ziel", "s0")
        v, o = self.st.get("aktuell"), self.bearb().get("original")
        if not isinstance(v, dict) or not isinstance(o, dict) or key not in KB.tabelle(z):
            return None
        with self._lock:
            KB.setzen(v, z, key, KB.wert(o, z, key))
        self.bearb_wirken(z)
        return KB.text(v, z, key)

    def bearb_original(self):
        o = self.bearb().get("original")
        if not isinstance(o, dict):
            return None
        with self._lock:
            self.st["aktuell"] = copy.deepcopy(o)
        self._platz_belegen(self.platz, self.st["aktuell"])
        self._fx_senden(sofort=True)
        self.merken()
        return o.get("name")

    def bearb_speichern(self):
        """Als eigenen Klang ablegen; gibt es den Namen dort schon, wird er ersetzt."""
        from . import dauertest
        if dauertest.gesperrt("Klangteppich: bearbeiteten Klang speichern"):
            return None
        v = self.st.get("aktuell")
        if not isinstance(v, dict) or v.get("ref"):
            return None
        with self._lock:
            neu = copy.deepcopy(v)
            neu["kurz"] = "bearbeitet"
            eig = [e for e in self.st["eigene"] if e.get("name") != neu.get("name")]
            self.st["eigene"] = (eig + [neu])[-24:]
            self.st.setdefault("bearb", {})["original"] = copy.deepcopy(neu)
            self.merken()
        return neu.get("name")

    def bearb_ende(self):
        z = self.bearb().get("zurueck") or "auswahl"
        self.seite(z if z != "bearbeiten" else "auswahl")

    def eigen_loeschen(self, i):
        from . import dauertest
        if dauertest.gesperrt("Klangteppich: Eigenen löschen"):
            return None
        with self._lock:
            if 0 <= i < len(self.st["eigene"]):
                v = self.st["eigene"].pop(i)
                self._papierkorb(v)
                self.merken()
                return v.get("name")
        return None

    def _papierkorb(self, v):
        def schreiben():  # hintergrund – nie im Tk-Faden auf die Karte warten
            try:
                d = os.path.join(os.path.dirname(DATEI), "papierkorb")
                os.makedirs(d, exist_ok=True)
                with open(os.path.join(d, f"klangteppich-{int(time.time())}.json"), "w", encoding="utf-8") as f:
                    json.dump(v, f, ensure_ascii=False)
            except Exception:
                pass
        threading.Thread(target=schreiben, daemon=True, name="zs-klang-papierkorb").start()

    def panik(self):
        """STOP/Panik: alle Stimmen des Klangteppichs ausklingen lassen, Halten lösen."""
        self.halten = False
        self._senden("X")

    def halten_um(self, an=None):
        self.halten = (not self.halten) if an is None else bool(an)
        self._senden(f"Z {1 if self.halten else 0}")
        return self.halten

    def an_aus(self, an=None):
        an = (not self.ist_an()) if an is None else bool(an)
        with self._lock:
            self.st["aktiv"] = an
            self.merken()
        if an:
            self.starten()
            if not self.st.get("aktuell") and self.st["quelle"] == "einzeln":
                self.waehlen(self.st["richtung"], self.st["eintrag"])
            self._senden("S 0")
        else:
            self._senden("S 1")
        return an

    def morph_um(self, an=None):
        an = (self.st["quelle"] != "morph") if an is None else bool(an)
        with self._lock:
            if an:
                self.st["quelle"] = "morph"
                self._morph_laden()
            else:
                self.st["quelle"] = "einzeln"
                v = self.aktuell()
                if v:
                    self._einzeln_spielen(v)
            self.merken()
        if an and not self.ist_an():
            self.an_aus(True)
        return an

    def morph_modus_weiter(self):
        m = self.st["morph"]
        m["modus"] = MORPH_MODI[(MORPH_MODI.index(m.get("modus", "lenken")) + 1) % len(MORPH_MODI)]
        self.merken()
        return m["modus"]

    def morph_modus(self, modus):
        if modus in MORPH_MODI:
            self.st["morph"]["modus"] = modus
            self.merken()

    def morph_pos(self, x, y):
        self.lenker.setzen(x, y)
        if self.st["quelle"] != "morph":
            self.morph_um(True)
        self._gewichte_senden(sofort=True)
        self.merken()

    def ecke_setzen(self, i, vibe):
        if not 0 <= i < 4 or not vibe:
            return None
        with self._lock:
            v = copy.deepcopy(vibe)
            self.st["morph"]["ecken"][i] = {"ref": v["ref"]} if v.get("ref") and not v.get("gewuerfelt") else v
            if self.st["quelle"] == "morph":
                self._platz_belegen(i, self.ecke(i))
            self.merken()
        return v.get("name")

    def ecke_wuerfeln(self, i):
        e = self.ecke(i) or {}
        r = (e.get("ref") or [None])[0]
        return self.ecke_setzen(i, K.wuerfeln(self.st["wildheit"], random.Random(), K.RICHTUNGEN[r]["key"] if r is not None
                                              and r < len(K.RICHTUNGEN) else None))

    def ecke_naechster(self, i, d=1):
        e = self.ecke(i) or {}
        ref = e.get("ref") or [self.st["richtung"] % len(K.RICHTUNGEN), -1]
        r, n = ref[0], len(K.RICHTUNGEN[ref[0]]["eintraege"])
        v = K.eintrag(r, (ref[1] + d) % n)
        v["ref"] = [r, (ref[1] + d) % n]
        return self.ecke_setzen(i, v)

    # -- Einstellungen der Drehregler (eine Tabelle: Name, Grundwert, Bereich, Schritt, wie anzeigen, worauf wirken)
    def _wert(self, name):
        e = EINSTELLUNGEN[name]
        return self.st["morph"][name] if e["morph"] else self.st.get(name, e["grund"])

    def _setzen(self, name, v):
        e = EINSTELLUNGEN[name]
        v = max(e["min"], min(e["max"], v))
        v = int(round(v)) if e["art"] == "ganz" else round(v, 4)
        if e["morph"]:
            self.st["morph"][name] = v
        else:
            self.st[name] = v
        self._wirken(e["wirkt"])
        self.merken()

    def _wirken(self, wirkt):
        if wirkt == "V":
            self._senden(f"V {self.st['lautstaerke']}")
        elif wirkt == "fx":
            self._fx_senden(sofort=True)
        elif wirkt == "klang":
            self._neu_belegen()
        elif wirkt == "gesten":
            self._gesten_stellen()
        elif wirkt == "kern":
            self._ausduennen_senden()
        elif wirkt == "muster":
            self.st["muster"] = MUSTER[int(self.st.get("muster_nr", 0)) % len(MUSTER)][1]
            self._ausduennen_senden()

    def regler(self, was, d):
        """Feinstellungen in kleinen Schritten (Drehregler)."""
        if str(was).startswith("b:"):
            self.bearb_drehen(was[2:], d)
            return
        if was not in EINSTELLUNGEN:
            return
        e = EINSTELLUNGEN[was]
        v = self._wert(was)
        if e["art"] == "log":
            v = v * (e["schritt"] if d > 0 else 1 / e["schritt"])
        else:
            v = v + (1 if d > 0 else -1) * e["schritt"]
        self._setzen(was, v)

    def regler_grundwert(self, was):
        """Regler drücken: zurück auf den Grundwert (beim Bearbeiten: auf den Wert des Originals)."""
        if str(was).startswith("b:"):
            self.bearb_grund(was[2:])
            return
        if was in EINSTELLUNGEN:
            self._setzen(was, EINSTELLUNGEN[was]["grund"])

    def regler_text(self, was):
        if str(was).startswith("b:"):
            from . import klang_bearbeiten as KB
            z = self.bearb().get("ziel", "s0")
            return KB.text(self.st.get("aktuell"), z, was[2:]) if was[2:] in KB.tabelle(z) else ""
        if was not in EINSTELLUNGEN:
            return ""
        e, v = EINSTELLUNGEN[was], self._wert(was)
        if e["zeige"] == "%":
            return f"{int(round(v * 100))} %"
        if e["zeige"] == "s":
            return sek(v)
        if e["zeige"] == "okt":
            return f"{v:+d} Okt." if v else "±0"
        if e["zeige"] == "x":
            return "jeder Ton" if v <= 1 else f"jeder {v}."
        if e["zeige"] == "vel":
            return "alle" if v <= 0 else f"ab {v}"
        if e["zeige"] == "muster":
            return muster_name(self.st.get("muster"))
        if e["zeige"] == "s0":
            return "aus" if v <= 0 else sek(v)
        if e["zeige"] == "tupfer":
            return "gehalten" if v <= 0 else f"{v:.2f} s".replace(".", ",")
        if e["zeige"] == "anaus":
            return "an" if v else "aus"
        if e["zeige"] == "raster":
            return RASTER[int(v) % len(RASTER)][0]
        if e["zeige"] == "echotakt":
            return ECHO_TAKT[int(v) % len(ECHO_TAKT)][0]
        if e["zeige"] == "takte":
            return "aus" if v <= 0 else f"{v} Takt" + ("e" if v > 1 else "")
        return str(v)

    def regler_wert(self, was):
        """0..1 für den Bogen im Bild."""
        if str(was).startswith("b:"):
            from . import klang_bearbeiten as KB
            z = self.bearb().get("ziel", "s0")
            return KB.anteil(self.st.get("aktuell"), z, was[2:]) if was[2:] in KB.tabelle(z) else 0.0
        if was not in EINSTELLUNGEN:
            return 0.0
        e, v = EINSTELLUNGEN[was], self._wert(was)
        if e["art"] == "log":
            return math.log(v / e["min"]) / math.log(e["max"] / e["min"])
        return (v - e["min"]) / (e["max"] - e["min"])

    def _bearb_regler(self):
        """Bearbeiten: Grundbelegung und Auswahl hängen vom Ziel ab (Schicht · Geräusch · Raum)."""
        from . import klang_bearbeiten as KB
        z = self.bearb().get("ziel", "s0")
        opts = ["b:" + k for k in KB.schluessel(z)]
        art = "s" if z.startswith("s") else z
        return opts, opts[:4], "bearbeiten-" + art

    def regler_belegung(self, seite):
        """Was die vier Regler auf dieser Seite einstellen (Grund + eigene Umbelegung)."""
        if seite == "bearbeiten":
            opts, grund, merk = self._bearb_regler()
            eigen = (self.st.get("regler") or {}).get(merk) or []
            return [eigen[i] if i < len(eigen) and eigen[i] in opts else grund[i] for i in range(4)]
        grund = list(REGLER_GRUND.get(seite, REGLER_GRUND["auswahl"]))
        eigen = (self.st.get("regler") or {}).get(seite) or []
        return [eigen[i] if i < len(eigen) and eigen[i] in regler_auswahl(seite) else grund[i] for i in range(4)]

    def regler_umbelegen(self, seite, i, d):
        """Regler gedrückt halten und drehen: nächste Einstellung auf diesen Regler legen (gemerkt je Seite)."""
        bel = self.regler_belegung(seite)
        opts = regler_auswahl(seite)
        if seite == "bearbeiten":
            opts, _, seite = self._bearb_regler()
        k = opts.index(bel[i]) if bel[i] in opts else 0
        bel[i] = opts[(k + (1 if d > 0 else -1)) % len(opts)]
        st = self.st.setdefault("regler", {})
        st[seite] = bel
        self.merken()
        return bel[i]

    def regler_umbelegt(self, seite, i):
        if seite == "bearbeiten":
            return self.regler_belegung(seite)[i] != self._bearb_regler()[1][i]
        return self.regler_belegung(seite)[i] != REGLER_GRUND.get(seite, REGLER_GRUND["auswahl"])[i]

    def seite(self, s):
        if s in SEITEN:
            self.st["seite"] = s
            self.merken()

    def ausfuehren(self, aktion):
        """Eine Aktion (Geste, Hotkey) – gibt einen kurzen Text zurück."""
        try:
            if aktion == "naechster":
                return "▶ " + (self.naechster(1) or "")
            if aktion == "vorheriger":
                return "◀ " + (self.naechster(-1) or "")
            if aktion == "richtung":
                n = self.richtung_weiter(1)
                return f"➜ {self.richtungen()[self.st['richtung']]['name']}: {n}"
            if aktion == "wuerfeln":
                return "⚄ " + self.wuerfeln()
            if aktion == "halten":
                return "❄ Halten an" if self.halten_um() else "Halten aus"
            if aktion == "stumm":
                return "Klangteppich an" if self.an_aus() else "Klangteppich aus"
            if aktion == "morph":
                return "Morph an" if self.morph_um() else "Morph aus"
            if aktion == "morph_modus":
                return "Morph: " + MORPH_TEXT[self.morph_modus_weiter()]
        except Exception as e:
            log.warning(f"Klangteppich {aktion}: {e}")
            return f"{AKTION_TEXT.get(aktion, aktion)}: {e}"
        return ""

    # ------------------------------------------------------------------------------------------------------------------
    # Gesten einstellen
    def bekannte_noten(self):
        """Töne der Handpan (mindestens zweimal gespielt), aufsteigend."""
        return sorted(int(n) for n, c in self.st["noten"].items() if c >= 2)

    def _aufloesen(self, n):
        b = self.bekannte_noten()
        if n == "tief":
            return b[0] if len(b) >= 3 else None
        if n == "hoch":
            return b[-1] if len(b) >= 3 else None
        try:
            return int(n)
        except (TypeError, ValueError):
            return None

    def _gesten_stellen(self):
        aufg = {}
        for a, g in (self.st.get("gesten") or {}).items():
            if not isinstance(g, dict):
                continue
            noten = [self._aufloesen(n) for n in g.get("noten") or []]
            if noten and all(n is not None for n in noten):
                aufg[a] = {"typ": g.get("typ"), "noten": noten}
        self.gesten.setzen(aufg if self.st.get("gesten_an") else {}, self.st.get("haltezeit", 1.5))

    def geste_lernen(self, aktion):
        from . import dauertest
        if dauertest.gesperrt("Geste anlernen"):
            return False
        self.starten()
        self.lern_aktion = aktion
        self.gesten.lernen_start(time.monotonic())
        return True

    def geste_lernen_abbrechen(self):
        self.lern_aktion = None
        self.gesten.lernen_abbrechen()

    def geste_loeschen(self, aktion):
        from . import dauertest
        if dauertest.gesperrt("Geste löschen"):
            return
        self.st["gesten"].pop(aktion, None)
        self._gesten_stellen()
        self.merken()

    def gesten_an_aus(self):
        self.st["gesten_an"] = not self.st.get("gesten_an")
        self._gesten_stellen()
        if self.st["gesten_an"]:
            self.starten()
        self.merken()
        return self.st["gesten_an"]

    def gesten_zuruecksetzen(self):
        from . import dauertest
        if dauertest.gesperrt("Gesten zurücksetzen"):
            return
        self.st["gesten"] = copy.deepcopy(GRUNDSTAND["gesten"])
        self._gesten_stellen()
        self.merken()

    # ------------------------------------------------------------------------------------------------------------------
    # Handpan-Töne (aus geraete.py, Faden des MIDI-Mithörens) – nur einreihen
    def midi(self, geraet, kanal, status, note, vel):
        hp, hk = self.settings.get("handpan_geraet"), self.settings.get("handpan_kanal")
        if hp and geraet != hp:
            return
        if not hp:                                    # nicht angelernt: wie der Klangkern nur die DIN-Buchse
            from .geraete import RX_DIN
            if not RX_DIN.search(str(geraet)):
                return
        if hp and hk is not None and kanal != int(hk):
            return
        art = status & 0xF0
        t = time.monotonic()
        if art == 0x90 and vel > 0:
            self.q.append(("an", note, vel, t))
        elif art in (0x80, 0x90):
            self.q.append(("aus", note, 0, t))

    def _rang(self, note):
        b = self.bekannte_noten()
        if len(b) >= 4:
            if note <= b[0]:
                return 0.0
            if note >= b[-1]:
                return 1.0
            # zwischen bekannten Tönen: nach Lage in der Liste
            i = 0
            while i < len(b) - 1 and b[i + 1] <= note:
                i += 1
            frac = 0.0 if b[i + 1] == b[i] else (note - b[i]) / (b[i + 1] - b[i])
            return (i + frac) / (len(b) - 1)
        return max(0.0, min(1.0, (note - 48) / 32.0))

    def _noten_verarbeiten(self):
        aktionen = []
        neu_gelernt = False
        while self.q:
            art, note, vel, t = self.q.popleft()
            if art == "an":
                k = str(note)
                vorher = self.st["noten"].get(k, 0)
                self.st["noten"][k] = min(9999, vorher + 1)
                if vorher < 2 <= self.st["noten"][k]:
                    neu_gelernt = True
                if len(self.st["noten"]) > 40:          # Ausreißer (z. B. Keytar) vergessen
                    for kk, _ in sorted(self.st["noten"].items(), key=lambda x: x[1])[:len(self.st["noten"]) - 32]:
                        self.st["noten"].pop(kk, None)
                self.lenker.note(self._rang(note), vel, t)
                aktionen += self.gesten.an(note, t)
            else:
                aktionen += self.gesten.aus(note, t)
        if neu_gelernt:
            self._gesten_stellen()
            self._tonart_senden()
            self.merken()
        aktionen += self.gesten.tick(time.monotonic())
        if self.lern_aktion and self.gesten.gelernt is not None:
            erg, self.gesten.gelernt = self.gesten.gelernt, None
            a, self.lern_aktion = self.lern_aktion, None
            if erg.get("fehler"):
                self.hinweis = "✋ " + erg["fehler"]
            else:
                self.st["gesten"][a] = erg
                self._gesten_stellen()
                self.merken()
                self.hinweis = f"✋ {AKTION_TEXT.get(a, a)}: {geste_text(erg)}"
        for a in aktionen:
            txt = self.ausfuehren(a)
            if txt:
                self.hinweis = "✋ " + txt

    # ------------------------------------------------------------------------------------------------------------------
    # Klangkern
    def starten(self):
        """Faden starten (idempotent). Der Klangkern selbst startet erst, wenn der Klangteppich an ist."""
        if self._lauf:
            return
        self._lauf = True
        self._gesten_stellen()
        self._faden = threading.Thread(target=self._schleife, name="zs-klang", daemon=True)
        self._faden.start()

    def stoppen(self):
        self._lauf = False
        self._senden("Q")
        k, self.kern = self.kern, None
        if k is not None:
            try:
                k.terminate()
            except Exception:
                pass

    def _kern_starten(self):  # hintergrund – Faden „zs-klang“
        if self.kern is not None and self.kern.poll() is None:
            return True
        if os.environ.get("ZS_KLANG_KEIN_KERN"):          # Tests: nie bauen, nie starten
            self.bau.update(fehler="Testbetrieb – kein Klangkern", t=time.monotonic())
            return False
        if not kern_da():
            if self.bau["laeuft"]:
                return False
            if self.bau.get("fehler") and time.monotonic() - self.bau.get("t", 0) < 60:
                return False
            self.bau.update(laeuft=True, text="Klangkern wird vorbereitet …", fehler=None)
            try:
                from . import auftritt
                apt = not auftritt.an()
            except Exception:
                apt = True
            ok, text = kern_bauen(lambda t: self.bau.update(text=t), apt_erlaubt=apt)
            self.bau.update(laeuft=False, text=text, fehler=None if ok else text, t=time.monotonic())
            if not ok:
                self.hinweis = "Klangteppich: " + text
                return False
        self._alten_kern_beenden()
        try:
            logd = open(os.path.join(KERN_ORDNER, "klangkern.log"), "a")
            self.kern = subprocess.Popen([kern_pfad(), "--sock", SOCK, "--antwort", ANTWORT, "--name", KERN_NAME],
                                         stdout=logd, stderr=logd, stdin=subprocess.DEVNULL, start_new_session=True)
            logd.close()
            with open(os.path.join(KERN_ORDNER, "pid"), "w") as f:
                f.write(str(self.kern.pid))
        except Exception as e:
            self.hinweis = f"Klangteppich: Klangkern startet nicht ({e})"
            self.kern = None
            return False
        log.info("Klangteppich: Klangkern gestartet")
        t0 = time.monotonic()
        while time.monotonic() - t0 < 3.0 and not os.path.exists(SOCK):
            time.sleep(0.05)
        self._alles_senden()
        return True

    def _alten_kern_beenden(self):  # hintergrund – Faden „zs-klang“
        try:
            with open(os.path.join(KERN_ORDNER, "pid")) as f:
                pid = int(f.read().strip())
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                if b"klangkern" in f.read():
                    os.kill(pid, 15)
                    time.sleep(0.3)
        except Exception:
            pass

    def _senden(self, befehl):
        """Befehl einreihen – der Faden „zs-klang“ schickt ihn (in Reihenfolge, nichts geht verloren). Nie warten."""
        if self.kern is None or self.kern.poll() is not None:
            return False
        self._raus.append(befehl)
        self._wecker.set()
        return True

    def _raus_schicken(self):  # hintergrund – Faden „zs-klang“
        """Warteschlange abarbeiten. Der Datagramm-Puffer ist klein (10 Meldungen) – hier darf kurz gewartet werden."""
        if not self._raus:
            return
        if self._sock is None:
            self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            self._sock.settimeout(0.5)
        while self._raus:
            b = self._raus[0]
            try:
                self._sock.sendto(b.encode("utf-8", "replace"), SOCK)
            except (FileNotFoundError, ConnectionRefusedError):
                self._raus.clear()                         # Klangkern weg – er bekommt beim Neustart ohnehin alles
                return
            except (socket.timeout, BlockingIOError, OSError):
                return                                     # voll: gleich nochmal
            self._raus.popleft()

    def _tonart_senden(self):
        """Grundton und Tonleiter: aus den Tönen der Handpan (die sind ihre Tonleiter), sonst aus der Band-Tonart."""
        b = self.bekannte_noten()
        if len(b) >= 5:
            root, maske = b[0], 0
            for n in b:
                maske |= 1 << ((n - root) % 12)
            while root > 55:
                root -= 12
            while root < 36:
                root += 12
        else:
            root, maske = 50, 0
            try:
                from . import helfer
                w = self.settings.get("tonart") or ""
                leiter = helfer.tonleiter(w)
                if leiter:
                    ton = int(str(w).split(":")[0]) % 12
                    root = 48 + ton if ton >= 2 else 60 + ton - 12
                    for n in leiter:
                        maske |= 1 << ((n - ton) % 12)
            except Exception:
                pass
        self._senden(f"R {root} {maske}")

    def _kanal_senden(self):
        hp, hk = self.settings.get("handpan_geraet"), self.settings.get("handpan_kanal")
        self._senden(f"K {int(hk) if hp and hk is not None else -1}")
        self._ausduennen_senden()                     # (alle 3 s – so kennt auch ein neu gestarteter Kern den Stand)

    def _ausduennen_senden(self):
        self._senden(f"D {int(self._wert('jeder'))}")
        self._senden(f"G {int(self._wert('anschlag'))}")
        m = [0] * 8                                    # 128 Töne als 8 × 16 Bit (der Kern liest Zahlen als float)
        for n in self.st.get("aus_noten") or []:
            if isinstance(n, int) and 0 <= n < 128:
                m[n // 16] |= 1 << (n % 16)
        self._senden("E " + " ".join(str(x) for x in m))
        self._senden(muster_befehl(self.st.get("muster"), self._wert("lebendig")))
        self._senden("P %.2f %d %.2f" % (self._wert("atem"), 1 if self._wert("nur_neue") else 0, self._wert("tupfer")))
        takt = (2 if self._wert("takt_auto") else 1) if self._wert("takt_an") else 0
        self._senden("C %d %d %d %d" % (takt, RASTER[int(self._wert("raster")) % len(RASTER)][1],
                                        int(self._wert("weiter")), ECHO_TAKT[int(self._wert("echo_takt")) % len(ECHO_TAKT)][1]))

        self._senden("I %.1f 0" % (getattr(self, "tap_bpm", 0.0) or 0.0))

    def takt_clock(self):
        """Von wem kommt gerade MIDI-Clock? → (Gerätename, BPM) oder (None, 0)."""
        g = getattr(self.b, "geraete", None)
        jetzt, beste = time.time(), (None, 0.0, 0.0)
        for name, st in list((getattr(g, "stat", None) or {}).items()):
            t = st.get("takt") or 0.0
            if jetzt - t < 3.0 and t > beste[2]:
                beste = (name, st.get("bpm") or 0.0, t)
        return beste[0], beste[1]

    def takt_quelle(self):
        """Woher der Takt gerade kommt: MIDI-Clock eines Geräts (hat Vorrang) oder das getippte Tempo
        (ALT + METRONOM / TAP). → (Name, BPM) oder (None, 0)."""
        name, bpm = self.takt_clock()
        if name:
            return name, bpm
        hb = self.handpan_bpm()
        if hb:
            return "Handpan", hb
        tb = getattr(self, "tap_bpm", 0.0) or 0.0
        return ("getippt", tb) if tb else (None, 0.0)

    def handpan_bpm(self):
        """Das aus dem Handpan-Spiel erkannte Tempo (0 = keins erkannt / aus / Kern still)."""
        st = self.kern_stat or {}
        if not st.get("bpm") or time.monotonic() - (getattr(self, "kern_zeit", 0.0) or 0.0) > 3.0:
            return 0.0
        return float(st["bpm"])

    def takt_tippen(self, bpm, eins=True):
        """Getipptes Tempo als Takt für den Teppich (9.12.: „Takt soll auch tappbar sein“). Jeder Tipp ist die Eins.
        bpm 0 = getippten Takt wieder aus. Kommt MIDI-Clock, gilt die – das Getippte wartet im Hintergrund."""
        self.tap_bpm = max(0.0, min(400.0, float(bpm or 0.0)))
        self._senden("I %.1f %d" % (self.tap_bpm, 1 if eins and self.tap_bpm else 0))
        return self.tap_bpm

    def muster_schritt_tippen(self, i):
        """Einen Schritt des Rhythmus antippen: ● → · → ? → – → ● (das Muster wird damit zum eigenen)."""
        with self._lock:
            m = list(muster_text(self.st.get("muster")))
            if 0 <= i < len(m):
                reihe = "●·?–"
                m[i] = reihe[(reihe.index(m[i]) + 1) % len(reihe)]
                self.st["muster"] = "".join(m)
        self._ausduennen_senden()
        self.merken()
        return muster_text(self.st.get("muster"))

    def muster_laenge(self, d):
        """Rhythmus länger (neuer Schritt: Pause) oder kürzer, 1–16 Schritte."""
        with self._lock:
            m = muster_text(self.st.get("muster"))
            m = (m + "–")[:16] if d > 0 else (m[:-1] or "●")
            self.st["muster"] = m
        self._ausduennen_senden()
        self.merken()
        return m

    def muster_waehlen(self, d):
        """Nächster/voriger fertiger Rhythmus → Name"""
        self._setzen("muster_nr", (int(self.st.get("muster_nr", 0)) + d) % len(MUSTER))
        return muster_name(self.st.get("muster"))

    def note_ausnehmen(self, note):
        """Ein Handpan-Ton spielt den Teppich nicht mehr an (nochmal = wieder an). → True, wenn jetzt ausgenommen."""
        note = int(note)
        with self._lock:
            aus = [n for n in self.st.get("aus_noten") or [] if isinstance(n, int)]
            jetzt = note not in aus
            self.st["aus_noten"] = sorted(set(aus) | {note}) if jetzt else [n for n in aus if n != note]
        self._ausduennen_senden()
        self.merken()
        return jetzt

    def gelernte_noten(self):
        """Die Töne, die die Handpan wirklich spielt (mindestens 2× gehört), aufsteigend."""
        return sorted(int(k) for k, n in (self.st.get("noten") or {}).items() if str(k).isdigit() and n >= 2)

    def _platz_belegen(self, platz, vibe):
        v = K.anpassen(vibe, self.st.get("hell", 1.0), self.st.get("oktave", 0), self.st.get("atmo", 1.0))
        for b in K.befehle(v, platz, K.lautheit(vibe, self.proben_bereit), self.proben_bereit):
            self._senden(b)

    def _neu_belegen(self):
        """Helligkeit/Oktave/Geräusche geändert: die klingenden Plätze neu schicken (ohne Überblenden)."""
        if self.st["quelle"] == "morph":
            for i in range(4):
                self._platz_belegen(i, self.ecke(i) or {})
        else:
            v = self.aktuell()
            if v:
                self._platz_belegen(self.platz, v)

    def _einzeln_spielen(self, v):
        """Neuen Vibe auf den freien Platz und weich hinüberblenden."""
        self.st["aktuell"] = {"ref": v["ref"]} if v.get("ref") and not v.get("gewuerfelt") else v
        self.st["quelle"] = "einzeln"
        self.merken()
        if not self.ist_an():
            self.st["aktiv"] = True
            self.starten()
            self._senden("S 0")
        self.platz = 1 - self.platz if self.platz in (0, 1) else 0
        self._platz_belegen(self.platz, v)
        w = [0.0, 0.0, 0.0, 0.0]
        w[self.platz] = 1.0
        self._senden("W %s %s" % (" ".join(str(x) for x in w), K._z(self.st["ueberblenden"])))
        self._w_gesendet = None
        self._fx_gesendet = None
        self._fx_senden(sofort=True)

    def _morph_laden(self):
        for i in range(4):
            self._platz_belegen(i, self.ecke(i) or {})
        self._w_gesendet = None
        self._gewichte_senden(sofort=True)
        self._fx_senden(sofort=True)

    def _fx_senden(self, sofort=False):
        if self.st["quelle"] == "morph":
            w = morph_gewichte(*self.lenker.pos)
            s = sum(x * x for x in w) or 1.0
            fx = dict(K.FX_GRUND)
            werte = [dict(K.FX_GRUND, **((self.ecke(i) or {}).get("fx") or {})) for i in range(4)]
            for k in fx:
                fx[k] = sum(werte[i][k] * w[i] * w[i] for i in range(4)) / s
            vibe = {"fx": fx}
        else:
            vibe = self.aktuell() or {}
        b = K.fx_befehl(vibe, self.st["hall"], self.st["echo"], self.st.get("raum", 1.0), self.st.get("breite", 1.0),
                        self.st.get("echozeit", 1.0))
        if sofort or b != self._fx_gesendet:
            if self._senden(b):
                self._fx_gesendet = b

    def _gewichte_senden(self, sofort=False):
        if self.st["quelle"] != "morph":
            return
        w = [round(x, 3) for x in morph_gewichte(*self.lenker.pos)]
        if sofort or self._w_gesendet is None or max(abs(a - b) for a, b in zip(w, self._w_gesendet)) > 0.01:
            if self._senden("W %s 0.25" % " ".join(str(x) for x in w)):
                self._w_gesendet = w

    def _proben_schicken(self):
        """Fertig vorbereitete Aufnahmen in den Klangkern laden (einmal je Klangkern-Lauf)."""
        from . import klang_proben as KP
        for k in KP.REIHE:
            if k in self._proben_geschickt:
                continue
            bef = KP.lade_befehle(KERN_ORDNER, k)
            if bef:
                for b in bef:
                    self._senden(b)
                self._proben_geschickt.add(k)

    def _proben_vorbereiten(self):
        """Echte Aufnahmen einmal vorbereiten (eigener Faden, ruht während gespielt wird und im Auftritts-Modus)."""
        if os.environ.get("ZS_KLANG_KEIN_KERN") or (self._proben_faden is not None and self._proben_faden.is_alive()):
            return
        from . import klang_proben as KP
        if KP.stand(KERN_ORDNER)[0] >= len(KP.REIHE):
            return

        def darf():
            try:
                from . import auftritt
                if auftritt.an():
                    return False
            except Exception:
                pass
            return not KP.spielt_gerade()

        def lauf():  # hintergrund – Faden „zs-klang-proben“
            try:
                KP.alle_vorbereiten(KERN_ORDNER, lambda t: setattr(self, "proben_stand", t), darf)
                self.proben_stand = ""
                if self.kern is not None and self.kern.poll() is None:
                    self._proben_schicken()
            except Exception as e:
                log.warning(f"Klangteppich: Aufnahmen vorbereiten: {e}")
                self.proben_stand = f"Aufnahmen: {e}"
        self._proben_faden = threading.Thread(target=lauf, name="zs-klang-proben", daemon=True)
        self._proben_faden.start()

    def _alles_senden(self):
        self.proben_bereit = {}
        self._proben_geschickt = set()
        self._proben_schicken()
        self._proben_vorbereiten()
        self._senden(f"V {self.st['lautstaerke']}")
        self._kanal_senden()
        self._tonart_senden()
        self._senden(f"Z {1 if self.halten else 0}")
        if self.st["quelle"] == "morph":
            self._morph_laden()
        else:
            v = self.aktuell()
            if v:
                self.platz = 0
                self._platz_belegen(0, v)
                self._senden("W 1 0 0 0 0.3")
            self._fx_senden(sofort=True)
        self._senden("S %d" % (0 if self.ist_an() else 1))

    # ------------------------------------------------------------------------------------------------------------------
    # Verbindungen: Handpan → Klangkern, Klangkern → Spur „Klangteppich“
    def _jack(self):
        g = getattr(self.b, "geraete", None)
        jc = getattr(g, "jc", None) if g is not None else None
        if jc is not None:
            return jc
        if self._jc_eigen is None:
            import jack
            self._jc_eigen = jack.Client("zynsimple_klang", no_start_server=True)
            self._jc_eigen.activate()
        return self._jc_eigen

    def _spur(self):
        cm = getattr(self.b, "cm", None)
        try:
            for cid, ch in list((cm.chains if cm is not None else {}).items()):
                if cid != 0 and str(getattr(ch, "title", "") or "") == SPUR_TITEL:
                    return ch
        except Exception:
            pass
        return None

    def _spur_anlegen(self):
        x, tr = getattr(self.b, "extras", None), getattr(self.b, "tracks", None)
        if x is None or tr is None:
            return None
        cid = x.create_handpan([1], SPUR_TITEL, template="audio", wait=True)
        if cid is not None:
            try:
                tr.set_inputs(cid, [])
            except Exception as e:
                log.warning(f"Klangteppich: Spur ohne Eingang: {e}")
            log.info(f"Klangteppich: Spur {cid} angelegt")
        return cid

    def _ziel_ports(self, jc, chain):
        try:
            slots = getattr(chain, "audio_slots", None) or []
            if not slots or not slots[0]:
                return []
            proc = slots[0][0]
            j = proc.get_jackname()
            if j.startswith("zynmixer"):
                muster = "^" + re.escape(f"{j}:input_{int(proc.mixer_chan):02d}")
            else:
                muster = "^" + re.escape(j) + ":"
            ports = jack_sicher.namen(jc, muster, is_input=True, is_audio=True)
            try:
                import zynautoconnect as za
                seiten = set(getattr(za, "sidechain_ports", None) or [])
            except Exception:
                seiten = set()
            return [n for n in ports if n not in seiten][:2]
        except Exception as e:
            log.debug(f"Klangteppich Ziel: {e}")
            return []

    def _verbinden(self):
        try:
            if not self.b.zynthian_bereit():          # Start / Snapshot läuft: Spur nicht anfassen (siehe core)
                return
        except Exception:
            pass
        try:
            jc = self._jack()
        except Exception as e:
            log.debug(f"Klangteppich JACK: {e}")
            return
        aus = [f"{KERN_NAME}:out_1", f"{KERN_NAME}:out_2"]
        try:
            if not jack_sicher.namen(jc, "^" + KERN_NAME + ":", is_audio=True):
                return
        except Exception:
            return
        # Audio → Spur
        chain = self._spur()
        if chain is None and time.monotonic() - self._spur_anlegen_t > 30:
            self._spur_anlegen_t = time.monotonic()
            try:
                self._spur_anlegen()
            except Exception as e:
                log.warning(f"Klangteppich: Spur anlegen: {e}")
            chain = self._spur()
        if chain is not None and [i for i in (getattr(chain, "audio_in", None) or []) if isinstance(i, int)]:
            try:                                          # die Spur darf keinen Eingang hören (sonst doppelte Handpan)
                self.b.tracks.set_inputs(chain.chain_id, [])
            except Exception as e:
                log.debug(f"Klangteppich: Eingang der Spur: {e}")
        ziele = self._ziel_ports(jc, chain) if chain is not None else []
        if not ziele:
            try:
                import zynautoconnect as za
                ziele = [p.name for p in za.get_hw_audio_dst_ports()][:2]
            except Exception:
                ziele = []
        for i, quelle in enumerate(aus if ziele else []):       # kein Ziel bekannt: Verbindungen nicht anfassen
            soll = ziele[min(i, len(ziele) - 1)]
            try:
                ist = jack_sicher.verbindungen(jc, quelle)
                for n in ist:
                    if n != soll:
                        jc.disconnect(quelle, n)
                if soll not in ist:
                    jc.connect(quelle, soll)
            except Exception as e:
                log.debug(f"Klangteppich Audio: {e}")
        # Handpan → Klangkern (MIDI)
        try:
            import zynautoconnect as za
            from .geraete import RX_NICHT, RX_DDJ, RX_BSP, RX_DIN, _name, _text
            hp = self.settings.get("handpan_geraet")
            quellen = []
            for p in list(za.devices_in):
                if p is None or RX_NICHT.search(_text(p)):
                    continue
                if hp:
                    if _name(p) == hp:
                        quellen.append(p.name)
                elif RX_DIN.search(_text(p)) and not RX_DDJ.search(_text(p)) and not RX_BSP.search(_text(p)):
                    quellen.append(p.name)
            ziel = f"{KERN_NAME}:midi_in"
            ist = jack_sicher.verbindungen(jc, ziel)
            for n in ist:
                if n not in quellen:
                    jc.disconnect(n, ziel)
            for n in quellen:
                if n not in ist:
                    jc.connect(n, ziel)
                    log.info(f"Klangteppich: höre „{n}“")
            # Takt: genau ein Gerät, das gerade MIDI-Clock schickt (z. B. die TR-8S), an takt_in – nie zwei (doppelte Ticks)
            tq, _ = self.takt_clock()
            takt = [p.name for p in list(za.devices_in) if p is not None and tq and _name(p) == tq][:1]
            ziel = f"{KERN_NAME}:takt_in"
            if jack_sicher.namen(jc, "^" + KERN_NAME + ":takt_in$"):
                ist = jack_sicher.verbindungen(jc, ziel)
                if takt or not tq:                      # Gerät gerade nicht zu finden: Verbindung lassen
                    for n in ist:
                        if n not in takt:
                            jc.disconnect(n, ziel)
                for n in takt:
                    if n not in ist:
                        jc.connect(n, ziel)
                        log.info(f"Klangteppich: Takt von „{n}“")
        except Exception as e:
            log.debug(f"Klangteppich MIDI: {e}")

    def _antwort_lesen(self):
        if self._antwort is None:
            try:
                if os.path.exists(ANTWORT):
                    os.unlink(ANTWORT)
                s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
                s.bind(ANTWORT)
                s.setblocking(False)
                self._antwort = s
            except OSError:
                return
        for _ in range(8):
            try:
                d = self._antwort.recv(256).decode("ascii", "replace").split()
            except (BlockingIOError, OSError):
                return
            if d and d[0] == "GELADEN" and len(d) >= 2:
                from . import klang_proben as KP
                try:
                    n = int(d[1])
                    if 0 <= n < len(KP.REIHE):
                        self.proben_bereit[KP.REIHE[n]] = n
                        self._proben_neu = True
                except ValueError:
                    pass
                continue
            if d and d[0] == "STAT" and len(d) >= 7:
                try:
                    self.kern_stat = {"last": float(d[1]), "stimmen": int(d[2]), "spitze": max(float(d[3]), float(d[4])),
                                      "noten": int(d[5]), "grenze": int(d[6]),
                                      "bpm": float(d[7]) if len(d) >= 9 else 0.0, "puls": float(d[8]) if len(d) >= 9 else 0.0}
                    self.kern_zeit = time.monotonic()
                except ValueError:
                    pass

    # ------------------------------------------------------------------------------------------------------------------
    def _schleife(self):
        t_alt = time.monotonic()
        while self._lauf:
            jetzt = time.monotonic()
            dt, t_alt = jetzt - t_alt, jetzt
            try:
                if self.ist_an() and (self.kern is None or self.kern.poll() is not None):
                    if self.kern is not None:
                        log.warning("Klangteppich: Klangkern lief nicht mehr – starte neu")
                        self.kern = None
                    self._kern_starten()
                self._noten_verarbeiten()
                laeuft = self.kern is not None and self.kern.poll() is None
                if laeuft:
                    self._antwort_lesen()
                    if self.st["quelle"] == "morph":
                        m = self.st["morph"]
                        if self.lenker.schritt(dt, m["modus"], m["traegheit"], m["drift"], jetzt):
                            self._gewichte_senden()
                            if int(jetzt * 2) != int((jetzt - dt) * 2):
                                self._fx_senden()
                    if jetzt - self._letztes_h > 2.0:
                        self._letztes_h = jetzt
                        self._senden("H")
                    if jetzt - self._letzte_pflege > 3.0:
                        self._letzte_pflege = jetzt
                        self._verbinden()
                        self._kanal_senden()
                if self._dirty and jetzt - self._dirty > 2.0:
                    self._dirty = 0.0
                    self._speichern()
            except Exception as e:
                log.warning(f"Klangteppich: {e}")
                time.sleep(0.5)
            try:
                self._raus_schicken()
                if getattr(self, "_proben_neu", False) and not self._raus:
                    self._proben_neu = False
                    self._neu_belegen()                    # neu geladene Aufnahmen gleich hörbar machen
                    self._raus_schicken()
            except Exception as e:
                log.debug(f"Klangteppich senden: {e}")
            ruhig = not self.q and not (self.st["quelle"] == "morph" and self.ist_an()) and not self.lern_aktion \
                and not self.gesten.unten and not self._raus
            self._wecker.wait(0.2 if ruhig else 0.05)
            self._wecker.clear()
        if self._dirty:
            self._speichern()


def schon_benutzt():
    return os.path.exists(DATEI)


def holen(bridge, settings=None, anlegen=True):
    """Der Klangteppich der Brücke (wird beim ersten Mal angelegt)."""
    kl = getattr(bridge, "klang", None)
    if kl is None and anlegen:
        try:
            kl = Klangteppich(bridge, settings if settings is not None else getattr(bridge, "settings", {}) or {})
            bridge.klang = kl
            g = getattr(bridge, "geraete", None)
            if g is not None and hasattr(g, "start"):
                g.start()                             # Handpan mithören (Gesten, Morph) – startet nur einmal
        except Exception as e:
            log.warning(f"Klangteppich: {e}")
            return None
    return kl
