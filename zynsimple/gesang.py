# -*- coding: utf-8 -*-
"""
ZynSimple – Gesang: ein Mikrofon live, mit Autotune, Harmonie und Effekten (Vorbild: Zoom V3, aber stapelbar)

  Tonart      von der Handpan (hört die letzten Anschläge), nur die Handpan-Töne, die Band-Tonart oder fest gewählt
  Autotune    0–100 %, Tempo von „sofort“ bis „sanft“, in der Tonart oder auf Halbtöne
  Höher/Tiefer  die ganze Stimme in Schritten der Tonleiter – passt immer zur Tonart
  Harmonie    bis zu zwei Stimmen: Tiefer · Tief · Fest · Hoch · Höher, jede fein verschiebbar
  Effekte     16 Kacheln wie am V3; eine Stimm-Art (Talk Box, Vocoder, Pfeifen, Roboter, Tief, Kind) und beliebig
              viele andere zugleich, jeder mit eigener gemerkter Stärke
  Vorlagen    acht fertige Klänge, überschreibbar

Der Ton entsteht im Gesangskern (klang/gesangkern.c), einem eigenen JACK-Programm neben dem Klangkern: Mikro → Kern →
normale Mischpult-Spur „Stimme“ (Fader, Mute, Effekte wie jede Spur). Klangteppich, Handpan, Begleitung und der Synth am
MIDI-Ausgang laufen unabhängig davon weiter. Dieser Teil schickt nur Befehle, bestimmt die Tonart und hält die
Verbindungen – in einem eigenen Faden („zs-gesang“), nur solange der Gesang an ist. Nichts davon läuft im Tk-Faden.
"""
import collections
import copy
import logging
import os
import socket
import subprocess
import threading
import time

from . import jack_sicher
from . import klangteppich as KT

log = logging.getLogger("zynsimple")

HIER = os.path.dirname(os.path.abspath(__file__))
HOME_DIR = os.path.dirname(HIER)
DATEI = os.environ.get("ZS_GESANG_DATEI") or os.path.join(HOME_DIR, "gesang.json")
QUELLE = os.path.join(HIER, "klang", "gesangkern.c")
SOCK = os.environ.get("ZS_GESANG_SOCK", "/tmp/zs-gesang.sock")
ANTWORT = os.environ.get("ZS_GESANG_ANTWORT", "/tmp/zs-gesang-antwort.sock")
KERN_NAME = "gesangkern"
SPUR_TITEL = "Stimme"                 # („Gesang“ heißt schon die Vorlage einer gewöhnlichen Mikro-Spur)
KERN_RUHT_S = 45.0                    # ausgeschaltet: nach so langer Zeit (Hall ist längst verklungen) endet der Kern

NOTEN = ["C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "H"]

# Reihenfolge wie W_… in gesangkern.c
KERN_WERTE = ["an", "gain", "lowcut", "tor", "comp", "enhance", "laut", "tune", "tune_ms", "chrom", "schritte", "formant",
              "art", "art_st", "h1", "h1_schritt", "h2", "h2_schritt", "okt", "okt_bal", "unison", "dist", "tel", "beat",
              "chor", "echo", "echo_zeit", "echo_rueck", "echo_teil", "hall", "hall_gr", "traeger"]
ARTEN = {"talkbox": 1, "vocoder": 2, "pfeifen": 3, "roboter": 4, "tief": 5, "kind": 6}

# Die 16 Kacheln (Reihenfolge = Lage auf dem V3): Schlüssel, Name, Grund-Stärke, was „Stärke“ hier heißt, Erklärung
EFFEKTE = [
    ("harmonie", "Harmonie", 0.7, "Lautstärke", "bis zu zwei Stimmen dazu, passend zur Tonart"),
    ("talkbox", "Talk Box", 1.0, "Mischung", "ein Synth, der mit deinem Mund spricht"),
    ("vocoder", "Vocoder", 1.0, "Mischung", "Akkorde, die deine Worte singen"),
    ("tune", "Autotune\nTonart", 1.0, "Korrektur", "zieht dich auf die Töne der Tonart"),
    ("oktave", "Oktave", 0.25, "tief ↔ hoch", "dieselbe Stimme eine Oktave tiefer und/oder höher"),
    ("unison", "Unison", 0.5, "Breite", "als sängen drei dasselbe"),
    ("pfeifen", "Pfeifen", 0.8, "Mischung", "singen klingt wie pfeifen"),
    ("chrom", "Autotune\nHalbtöne", 1.0, "Korrektur", "zieht dich auf den nächsten Halbton"),
    ("verzerrer", "Verzerrer", 0.4, "Stärke", "rau bis kaputt"),
    ("telefon", "Telefon", 0.6, "Enge", "klingt wie durchs Telefon"),
    ("beatbox", "Beat Box", 0.7, "Wucht", "macht aus Mund-Schlägen Kick und Snare"),
    ("chorus", "Chorus", 0.5, "Stärke", "weich und breit"),
    ("tief", "Tiefe Stimme", 0.5, "Stärke", "tiefe, große Stimme"),
    ("roboter", "Roboter", 1.0, "Mischung", "bleibt auf einem Ton stehen"),
    ("kind", "Kinderstimme", 0.5, "Stärke", "hohe, kleine Stimme"),
    ("charakter", "Charakter", 0.75, "groß ↔ klein", "verändert die Stimme, nicht die Tonhöhe"),
]
FX_NAME = {k: n.replace("\n", " ") for k, n, *_ in EFFEKTE}
FX_GRUND = {k: g for k, _, g, *_ in EFFEKTE}
FX_STAERKE = {k: s for k, _, _, s, _ in EFFEKTE}
FX_ERKL = {k: e for k, *_, e in EFFEKTE}
FX_REIHE = [e[0] for e in EFFEKTE]
GRUPPEN = [tuple(ARTEN), ("tune", "chrom")]         # davon gilt immer nur einer
ZWEISEITIG = ("oktave", "charakter")                # Stärke geht von einer Seite zur anderen, Mitte = neutral

FEST = 99
STIMMEN = [("tiefer", "Tiefer", -4), ("tief", "Tief", -2), ("fest", "Fest", FEST), ("hoch", "Hoch", 2), ("hoeher", "Höher", 4)]

LEITERN = [("moll", "Moll", (0, 2, 3, 5, 7, 8, 10)), ("dur", "Dur", (0, 2, 4, 5, 7, 9, 11)),
           ("harm", "Harm. Moll", (0, 2, 3, 5, 7, 8, 11)), ("dorisch", "Dorisch", (0, 2, 3, 5, 7, 9, 10)),
           ("phryg", "Phrygisch", (0, 1, 3, 5, 7, 8, 10)), ("mixo", "Mixolydisch", (0, 2, 4, 5, 7, 9, 10)),
           ("hijaz", "Hijaz", (0, 1, 4, 5, 7, 8, 10)), ("lydisch", "Lydisch", (0, 2, 4, 6, 7, 9, 11)),
           ("pentmoll", "Penta Moll", (0, 3, 5, 7, 10)), ("pentdur", "Penta Dur", (0, 2, 4, 7, 9))]
LEITER_NAME = {k: n for k, n, _ in LEITERN}
LEITER_TOENE = {k: t for k, _, t in LEITERN}
QUELLEN = [("handpan", "Handpan"), ("handpan_nur", "Nur Handpan-Töne"), ("band", "Band-Tonart"), ("fest", "Fest gewählt")]
QUELLE_TEXT = dict(QUELLEN)


def _e(titel, grund, lo, hi, schritt, zeige="%", ganz=False):
    return {"titel": titel, "grund": grund, "min": lo, "max": hi, "schritt": schritt, "zeige": zeige, "ganz": ganz}


# Alles, was ein Drehregler stellen kann („autotune“, „staerke“ und „harm…“ greifen in die Effekte, siehe _wert/_setzen)
EINSTELLUNGEN = {
    "autotune": _e("Autotune", 1.0, 0.0, 1.0, 0.05, "tune"),
    "schritte": _e("Höher / Tiefer", 0, -8, 8, 1, "schritt", True),
    "staerke": _e("Stärke", 0.5, 0.0, 1.0, 0.05),
    "hall": _e("Hall", 0.25, 0.0, 1.0, 0.04),
    "echo": _e("Echo", 0.0, 0.0, 1.0, 0.04),
    "comp": _e("Kompressor", 0.4, 0.0, 1.0, 0.05),
    "tune_ms": _e("Autotune-Tempo", 40, 0, 400, 20, "tempo", True),
    "harm1": _e("Stimme 1", 2, -7, 7, 1, "harm", True),
    "harm2": _e("Stimme 2", -2, -7, 7, 1, "harm", True),
    "harm_laut": _e("Harmonie laut", 0.7, 0.0, 1.0, 0.05),
    "enhance": _e("Glanz", 0.0, 0.0, 1.0, 0.05),
    "laut": _e("Lautstärke", 1.0, 0.0, 1.5, 0.05),
    "hall_gr": _e("Raumgröße", 0.5, 0.0, 1.0, 0.05),
    "echo_rueck": _e("Echo-Wiederholungen", 0.35, 0.0, 0.85, 0.05),
    "echo_takt": _e("Echo-Zeit", 2, 0, 6, 1, "echotakt", True),
    "echo_zeit": _e("Echo frei", 0.35, 0.08, 1.5, 0.03, "s"),
    "gain": _e("Mikro-Pegel", 0, -12, 36, 1, "db", True),
    "tor": _e("Rausch-Tor", 0.3, 0.0, 1.0, 0.05),
    "lowcut": _e("Low-Cut", 90, 20, 300, 10, "hz", True),
}
REGLER_REIHE = list(EINSTELLUNGEN)
REGLER_GRUND = {"effekte": ["autotune", "schritte", "staerke", "hall"], "ton": ["gain", "tor", "tune_ms", "echo_takt"]}
SEITEN = ["effekte", "ton"]
SEITEN_TEXT = {"effekte": "Effekte", "ton": "Tonart & Mikro"}

KLANG_WERTE = ["schritte", "hall", "echo", "comp", "enhance", "tune_ms", "hall_gr", "echo_rueck", "echo_takt", "echo_zeit"]


def _vorlage(name, an=(), stimmen=None, traeger=None, **werte):
    """Vorlage: eingeschaltete Effekte (mit Stärke), Harmonie-Stimmen und abweichende Werte."""
    v = {k: EINSTELLUNGEN[k]["grund"] for k in KLANG_WERTE}
    fx = dict(an)
    v.update({k: w for k, w in werte.items() if k in v})
    return {"name": name, "werte": v, "an": list(fx), "staerke": fx, "stimmen": list(stimmen or [2]),
            "traeger": traeger or "akkord"}


VORLAGEN = [
    _vorlage("Klar", hall=0.22, enhance=0.4),
    _vorlage("Sanft gestimmt", {"tune": 0.6}, hall=0.34, echo=0.12, enhance=0.3, tune_ms=120),
    _vorlage("Kleiner Chor", {"tune": 0.7, "harmonie": 0.7, "unison": 0.35}, [2, -2], hall=0.5, hall_gr=0.7),
    _vorlage("Tiefes Mantra", {"tune": 0.7, "harmonie": 0.6, "oktave": 0.0}, [-4], hall=0.6, hall_gr=0.85, echo=0.2,
             tune_ms=120),
    _vorlage("Handpan singt", {"vocoder": 0.9}, traeger="handpan", hall=0.5, hall_gr=0.7, echo=0.25),
    _vorlage("Autotune hart", {"tune": 1.0}, tune_ms=0, hall=0.25, echo=0.25, enhance=0.5),
    _vorlage("Roboter", {"roboter": 1.0, "chorus": 0.4}, hall=0.2, echo=0.2),
    _vorlage("Altes Radio", {"telefon": 0.7, "verzerrer": 0.15}, hall=0.1),
]

GRUNDSTAND = {
    "version": 1, "an": False, "seite": "effekte", "wahl": "tune",
    "fx": {k: False for k in FX_REIHE}, "staerke": dict(FX_GRUND),
    "stimmen": [2], "traeger": "akkord",
    "quelle": "handpan", "grund": 2, "leiter": "moll",
    "eingang": 0,                            # 0 = von selbst (siehe eingang_nr)
    "regler": {}, "vorlagen": {}, "vorlage": 0, "eingemessen": False,
    **{k: e["grund"] for k, e in EINSTELLUNGEN.items() if k not in ("autotune", "staerke", "harm1", "harm2", "harm_laut")},
}


# ---------------------------------------------------------------------------------------------------------------------
# Tonart (reine Logik)
# ---------------------------------------------------------------------------------------------------------------------
def maske_von(toene, grund):
    m = 0
    for t in toene:
        m |= 1 << ((t - grund) % 12)
    return m


def leiter_finden(toene, grund):
    """Gespielte Tonklassen + Grundton → (Schlüssel, Töne) der ersten 7-stufigen Leiter, die sie alle enthält (oder None)."""
    for k, _, stufen in LEITERN:
        if len(stufen) == 7 and all((t - grund) % 12 in stufen for t in toene):
            return k, sorted((grund + s) % 12 for s in stufen)
    return None


def leiter_text(toene):
    return " ".join(NOTEN[t] for t in toene)


class Gesang:
    _ziel_ports = KT.Klangteppich._ziel_ports          # Eingänge der Mischpult-Spur finden: wie beim Klangteppich
    _jack = KT.Klangteppich._jack

    def __init__(self, bridge, settings):
        self.b = bridge
        self.settings = settings
        self.st = self._laden()
        self.hinweis = None                             # Meldung fürs Bild (holt screen.tick ab)
        self.stat = {}                                  # letzte Meldung des Kerns
        self.stat_zeit = 0.0
        self.kern = None
        self.bau = {"laeuft": False, "text": "", "fehler": None}
        self.tonart = {"grund": 2, "toene": sorted((2 + s) % 12 for s in LEITER_TOENE["moll"]), "name": "D Moll",
                       "woher": "Grundwert"}
        from .begleitung import Hoerer
        self.hoerer = Hoerer()
        self.q = collections.deque(maxlen=256)
        self.messen = None                              # Pegel einmessen: {"bis", "spitze", "runde"}
        self.mithoerer = []                             # andere Spuren, die denselben Eingang hören (roh, ohne Effekte)
        self._mit_gesagt = False
        self._gestartet = 0.0
        self.eingaenge = 2
        self._gesendet = {}
        self._tonart_gesendet = None
        self._ton_kandidat = None
        self._jc_eigen = None
        self._faden = None
        self._lauf = False
        self._raus = collections.deque()
        self._wecker = threading.Event()
        self._sock = self._antwort = None
        self._dirty = 0.0
        self._aus_seit = time.monotonic()
        self._spur_anlegen_t = -99.0
        self._lock = threading.RLock()
        if self.st["an"]:
            self.starten()

    # ---- Zustand ----------------------------------------------------------------------------------------------------
    def _laden(self):
        st = copy.deepcopy(GRUNDSTAND)
        try:
            from . import sicher
            d = sicher.json_lesen(DATEI, None)
        except Exception as e:
            log.warning(f"Gesang laden: {e}")
            d = None
        if isinstance(d, dict):
            for k, v in d.items():
                if k in ("fx", "staerke") and isinstance(v, dict):
                    st[k].update({a: b for a, b in v.items() if a in st[k]})
                elif k in st and (isinstance(v, type(st[k])) or (isinstance(v, (int, float)) and isinstance(st[k], (int, float)))):
                    st[k] = v
        for k in EINSTELLUNGEN:
            if k in st and k != "staerke":               # („staerke“ ist hier die Liste je Effekt)
                st[k] = self._klemmen(k, st[k])
        st["stimmen"] = [int(s) for s in st["stimmen"] if isinstance(s, (int, float))][:2] or [2]
        for k, erlaubt, grund in (("seite", SEITEN, "effekte"), ("wahl", FX_REIHE, "tune"), ("quelle", QUELLE_TEXT, "handpan"),
                                  ("leiter", LEITER_NAME, "moll"), ("traeger", ("akkord", "handpan"), "akkord")):
            if st[k] not in erlaubt:
                st[k] = grund
        st["grund"] = int(st["grund"]) % 12
        return st

    @staticmethod
    def _klemmen(name, v):
        e = EINSTELLUNGEN[name]
        v = max(e["min"], min(e["max"], float(v)))
        return int(round(v)) if e["ganz"] else round(v, 3)

    def merken(self):
        self._dirty = time.monotonic()
        self._wecker.set()

    def _speichern(self):  # hintergrund – Faden „zs-gesang“
        try:
            from . import sicher
            sicher.json_schreiben(DATEI, copy.deepcopy(self.st))
        except Exception as e:
            log.warning(f"Gesang speichern: {e}")

    def ist_an(self):
        return bool(self.st["an"])

    def kern_status(self):
        if self.bau["laeuft"]:
            return "baut"
        if self.kern is not None and self.kern.poll() is None:
            return "laeuft" if time.monotonic() - self.stat_zeit < 2.0 else "startet"
        return "fehler" if self.bau.get("fehler") else "aus"

    # ---- Bedienung (Tk-Faden, Hotkeys): ändert nur den Zustand, der Faden schickt ihn ---------------------------------
    def an_aus(self, an=None):
        an = (not self.st["an"]) if an is None else bool(an)
        self.st["an"] = an
        self._aus_seit = time.monotonic()
        self.messen = None
        self.starten()
        self.merken()
        return an

    def _fx_an(self, k):
        for g in GRUPPEN:
            if k in g:
                for a in g:
                    self.st["fx"][a] = False
        self.st["fx"][k] = True

    def fx_um(self, k, an=None):
        """Effekt an/aus. Stimm-Arten schließen sich gegenseitig aus, ebenso die beiden Autotunes. → an?"""
        with self._lock:
            an = (not self.st["fx"][k]) if an is None else bool(an)
            if an:
                for g in GRUPPEN:
                    if k in g:
                        for a in g:
                            self.st["fx"][a] = False
                if k != "oktave" and k != "charakter" and self.st["staerke"][k] < 0.05:
                    self.st["staerke"][k] = FX_GRUND[k]            # an, aber auf null gedreht: hörbar machen
            self.st["fx"][k] = an
            self.st["wahl"] = k
        self.merken()
        return an

    def alles_aus(self):
        """„Effect off“: nur die Stimme – Kompressor, Echo und Hall bleiben. Nochmal = wieder wie vorher."""
        with self._lock:
            if any(self.st["fx"].values()) or self.st["schritte"]:
                self._vorher = (dict(self.st["fx"]), self.st["schritte"])
                self.st["fx"] = {k: False for k in FX_REIHE}
                self.st["schritte"] = 0
                weg = True
            else:
                fx, s = getattr(self, "_vorher", (None, 0))
                if fx:
                    self.st["fx"], self.st["schritte"] = dict(fx), s
                weg = False
        self.merken()
        return weg

    def stimme_um(self, schritt):
        """Harmonie-Knopf (Tiefer … Höher): dazu oder weg, höchstens zwei – die dritte löst die älteste ab."""
        self.weg_stimme = None
        with self._lock:
            s = list(self.st["stimmen"])
            if schritt in s and self.st["fx"]["harmonie"]:
                s.remove(schritt)
                if not s:
                    self.st["fx"]["harmonie"] = False
                    s = [schritt]
            else:
                if not self.st["fx"]["harmonie"]:
                    s = []
                rest = [x for x in s if x != schritt]
                self.weg_stimme = rest[0] if len(rest) >= 2 else None     # für die Meldung: diese musste gehen
                s = rest[-1:] + [schritt]
                self.st["fx"]["harmonie"] = True
            self.st["stimmen"] = s
            self.st["wahl"] = "harmonie"
        self.merken()
        return schritt in s and self.st["fx"]["harmonie"]

    def seite(self, s=None):
        if s is None:
            s = SEITEN[(SEITEN.index(self.st["seite"]) + 1) % len(SEITEN)]
        self.st["seite"] = s
        self.merken()
        return s

    def quelle_setzen(self, q):
        if q in QUELLE_TEXT:
            self.st["quelle"] = q
            self._ton_kandidat = None
            self.tonart_bestimmen(sofort=True)
            self.merken()

    def grund_setzen(self, g):
        """Grundton antippen = Tonart fest wählen. Die gerade erkannte Leiter wird übernommen, wenn sie einen Namen hat."""
        if self.st["quelle"] != "fest" and self.tonart.get("leiter"):
            self.st["leiter"] = self.tonart["leiter"]
        self.st["grund"] = int(g) % 12
        self.quelle_setzen("fest")

    def leiter_setzen(self, k):
        if k in LEITER_NAME:
            if self.st["quelle"] != "fest":
                self.st["grund"] = self.tonart["grund"]
            self.st["leiter"] = k
            self.quelle_setzen("fest")

    def traeger_um(self):
        self.st["traeger"] = "handpan" if self.st["traeger"] == "akkord" else "akkord"
        self.merken()
        return self.st["traeger"]

    # ---- Vorlagen
    def vorlage(self, i):
        v = (self.st["vorlagen"] or {}).get(str(i))
        return v if isinstance(v, dict) and isinstance(v.get("werte"), dict) else VORLAGEN[i]

    def vorlage_laden(self, i):
        i = int(i) % len(VORLAGEN)
        v = self.vorlage(i)
        with self._lock:
            for k in KLANG_WERTE:
                if k in v["werte"]:
                    self.st[k] = self._klemmen(k, v["werte"][k])
            self.st["fx"] = {k: k in v.get("an", []) for k in FX_REIHE}
            self.st["staerke"] = dict(FX_GRUND, **{k: float(x) for k, x in (v.get("staerke") or {}).items() if k in FX_GRUND})
            self.st["stimmen"] = [int(s) for s in v.get("stimmen") or [2]][:2]
            self.st["traeger"] = v.get("traeger", "akkord")
            self.st["vorlage"] = i
            if v.get("an"):
                self.st["wahl"] = v["an"][0]
        self.merken()
        return v["name"]

    def vorlage_speichern(self, i):
        """Lang drücken: der jetzige Klang auf diesen Platz (Name bleibt, mit ★). Nochmal lang auf ★ ohne Änderung =
        Werks-Fassung zurück – nichts geht verloren."""
        from . import dauertest
        if dauertest.gesperrt("Gesang: Vorlage speichern"):
            return None
        with self._lock:
            neu = {"name": "★ " + VORLAGEN[i]["name"], "werte": {k: self.st[k] for k in KLANG_WERTE},
                   "an": [k for k in FX_REIHE if self.st["fx"][k]], "staerke": dict(self.st["staerke"]),
                   "stimmen": list(self.st["stimmen"]), "traeger": self.st["traeger"]}
            if self.st["vorlagen"].get(str(i)) == neu:
                self.st["vorlagen"].pop(str(i))
                self.vorlage_laden(i)
                return VORLAGEN[i]["name"] + " – wieder wie ab Werk"
            self.st["vorlagen"][str(i)] = neu
            self.st["vorlage"] = i
        self.merken()
        return neu["name"] + " gespeichert"

    # ---- Drehregler
    def _tune_fx(self):
        return "chrom" if self.st["fx"]["chrom"] or (not self.st["fx"]["tune"] and self.st["wahl"] == "chrom") else "tune"

    def wert(self, name):
        st = self.st
        if name == "autotune":
            k = self._tune_fx()
            return st["staerke"][k] if st["fx"][k] else 0.0
        if name == "staerke":
            return st["staerke"][st["wahl"]]
        if name == "harm_laut":
            return st["staerke"]["harmonie"]
        if name in ("harm1", "harm2"):
            i = 0 if name == "harm1" else 1
            return st["stimmen"][i] if i < len(st["stimmen"]) else 0
        return st[name]

    def setzen(self, name, v):
        st = self.st
        with self._lock:
            if name == "autotune":                      # Prozent-Regler: 0 % = aus, aufdrehen = an
                k, v = self._tune_fx(), self._klemmen(name, v)
                if v > 0:
                    st["staerke"][k] = v
                    st["fx"][k] = True
                else:
                    st["fx"][k] = False
            elif name == "staerke":                     # wie der Autotune-Regler: aufdrehen = an, auf 0 = aus
                k, v = st["wahl"], self._klemmen(name, v)
                st["staerke"][k] = v
                if k in ZWEISEITIG:                     # (Oktave, Charakter: jede Stellung klingt – drehen schaltet nur ein)
                    if not st["fx"][k]:
                        self._fx_an(k)
                elif v > 0 and not st["fx"][k]:
                    self._fx_an(k)
                elif v <= 0:
                    st["fx"][k] = False
            elif name == "harm_laut":
                st["staerke"]["harmonie"] = self._klemmen(name, v)
            elif name in ("harm1", "harm2"):
                i = 0 if name == "harm1" else 1
                s = list(st["stimmen"])
                while len(s) <= i:
                    s.append(0)
                s[i] = self._klemmen(name, v)
                st["stimmen"] = s
                st["fx"]["harmonie"] = True
            else:
                st[name] = self._klemmen(name, v)
        self.merken()

    def drehen(self, name, d):
        e = EINSTELLUNGEN[name]
        alt = self.wert(name)
        if name in ("harm1", "harm2"):
            alt = 0 if alt == FEST else alt
            neu = alt + d
            if neu == 0:                                # 0 wäre dieselbe Stimme nochmal: überspringen
                neu = d
            return self.setzen(name, neu)
        self.setzen(name, alt + d * e["schritt"])

    def grundwert(self, name):
        if name == "staerke":
            return self.setzen(name, FX_GRUND[self.st["wahl"]])
        if name == "autotune":                          # drücken = Autotune an/aus
            return self.fx_um(self._tune_fx())
        self.setzen(name, EINSTELLUNGEN[name]["grund"])

    def regler_titel(self, name):
        return FX_NAME[self.st["wahl"]] if name == "staerke" else EINSTELLUNGEN[name]["titel"]

    def regler_text(self, name):
        v, z = self.wert(name), EINSTELLUNGEN[name]["zeige"]
        if name == "staerke":
            w = self.st["wahl"]
            if w == "oktave":
                return "nur tief" if v <= 0.01 else "nur hoch" if v >= 0.99 else f"tief {round(100 - v * 100)} · hoch {round(v * 100)}"
            if w == "charakter":
                h = round((v - 0.5) * 200)
                return "neutral" if not h else (f"kleiner +{h} %" if h > 0 else f"größer +{-h} %")
            return f"{round(v * 100)} %"
        if z == "tune":
            return f"{round(v * 100)} %" if v > 0 else "aus"
        if z == "schritt":
            return "±0" if not v else (f"+{v}" if v > 0 else f"−{-v}") + (" Stufe" if abs(v) == 1 else " Stufen")
        if z == "harm":
            return "Grundton" if v == FEST else "–" if not v else (f"+{v}" if v > 0 else f"−{-v}")
        if z == "tempo":
            return "sofort" if v < 10 else f"{v} ms" + (" · sanft" if v >= 150 else "")
        if z == "echotakt":
            t = KT.ECHO_TAKT[int(v) % len(KT.ECHO_TAKT)]
            return "frei" if not t[1] else t[0]
        if z == "db":
            return f"{v:+d} dB" if v else "±0 dB"
        if z == "hz":
            return "aus" if v <= 20 else f"{v} Hz"
        if z == "s":
            return f"{v:.2f} s".replace(".", ",")
        return f"{round(v * 100)} %"

    def regler_anteil(self, name):
        e, v = EINSTELLUNGEN[name], self.wert(name)
        if v == FEST:
            return 0.5
        return max(0.0, min(1.0, (v - e["min"]) / (e["max"] - e["min"])))

    def regler_belegung(self, seite):
        eigen = (self.st.get("regler") or {}).get(seite) or []
        return [eigen[i] if i < len(eigen) and eigen[i] in EINSTELLUNGEN else g for i, g in enumerate(REGLER_GRUND[seite])]

    def regler_umbelegen(self, seite, i, d):
        bel = self.regler_belegung(seite)
        bel[i] = REGLER_REIHE[(REGLER_REIHE.index(bel[i]) + d) % len(REGLER_REIHE)]
        self.st["regler"][seite] = bel
        self.merken()
        return bel[i]

    def regler_umbelegt(self, seite, i):
        return self.regler_belegung(seite)[i] != REGLER_GRUND[seite][i]

    def panik(self):
        self._raus.append("X")
        self._wecker.set()

    # ---- Tonart -----------------------------------------------------------------------------------------------------
    def midi(self, geraet, kanal, status, note, vel):
        """Vom Mithörer (geraete.py, MIDI-Faden): nur die Handpan, nur einreihen – gleiche Regel wie beim Klangteppich."""
        if status & 0xF0 != 0x90 or vel <= 0:
            return
        hp, hk = self.settings.get("handpan_geraet"), self.settings.get("handpan_kanal")
        if hp:
            if geraet != hp or (hk is not None and kanal != int(hk)):
                return
        else:
            from .geraete import RX_DIN
            if not RX_DIN.search(str(geraet)):
                return
        self.q.append((time.monotonic(), note, vel))

    def _band_tonart(self):
        from . import helfer
        w = self.settings.get("tonart") or ""
        toene = helfer.tonleiter(w)
        if not toene:
            return None
        g = int(str(w).split(":")[0]) % 12
        return {"grund": g, "toene": sorted(toene), "leiter": "moll" if str(w).endswith("moll") else "dur",
                "name": helfer.tonart_name(w), "woher": "Band-Tonart"}

    def _handpan_tonart(self, nur):
        """Tonart aus dem Spiel: erst die letzten Anschläge (die Neotone kann ihre Skala wechseln), sonst die Töne, die der
        Klangteppich gelernt hat. None = noch zu wenig gehört."""
        erg = self.hoerer.auswerten(time.monotonic(), fenster=48)
        gespielt = sorted({n % 12 for _, n, _ in list(self.hoerer.anschlaege)[-48:]})
        grund, modus, woher = erg.get("grundton"), erg.get("modus"), "Handpan"
        if len(gespielt) < 5:
            kl = getattr(self.b, "klang", None)
            bekannt = kl.bekannte_noten() if kl is not None else []
            if len({n % 12 for n in bekannt}) >= 5:
                gespielt, grund, modus, woher = sorted({n % 12 for n in bekannt}), bekannt[0] % 12, None, "Handpan (gelernt)"
            elif grund is None:
                return None
        gef = leiter_finden(gespielt, grund)
        if modus and gef and gef[0] not in ("dur", "moll"):
            vorlage = [(grund + s) % 12 for s in LEITER_TOENE[modus]]        # erkannter Modus vor exotischen Leitern
            if set(gespielt) <= set(vorlage):
                gef = (modus, sorted(vorlage))
        if nur and len(gespielt) >= 3:
            return {"grund": grund, "toene": gespielt, "leiter": gef[0] if gef else None, "woher": woher,
                    "name": f"{NOTEN[grund]} · {len(gespielt)} Töne"}
        if gef:
            return {"grund": grund, "toene": gef[1], "leiter": gef[0], "name": f"{NOTEN[grund]} {LEITER_NAME[gef[0]]}", "woher": woher}
        return {"grund": grund, "toene": gespielt, "leiter": None, "name": f"{NOTEN[grund]} (eigene)", "woher": woher}

    def tonart_bestimmen(self, sofort=False):
        q, t = self.st["quelle"], None
        if q in ("handpan", "handpan_nur"):
            t = self._handpan_tonart(q == "handpan_nur") or self._band_tonart()
        elif q == "band":
            t = self._band_tonart()
        if t is None:
            g, k = self.st["grund"], self.st["leiter"]
            t = {"grund": g, "toene": sorted((g + s) % 12 for s in LEITER_TOENE[k]), "leiter": k,
                 "name": f"{NOTEN[g]} {LEITER_NAME[k]}",
                 "woher": "fest" if q == "fest" else "fest – Band-Tonart ist nicht gesetzt" if q == "band" else
                          "fest – spiel ein paar Handpan-Töne"}
        # Von selbst erkannt: erst übernehmen, wenn es zweimal hintereinander gleich ist (kein Springen beim Singen)
        sig = (t["grund"], tuple(t["toene"]))
        if not sofort and sig != (self.tonart["grund"], tuple(self.tonart["toene"])) and sig != self._ton_kandidat:
            self._ton_kandidat = sig
            return self.tonart
        self._ton_kandidat = sig
        self.tonart = t
        return t

    # ---- Werte für den Kern -----------------------------------------------------------------------------------------
    def kern_werte(self):
        """Der ganze Zustand als Zahlen in der Reihenfolge KERN_WERTE (reine Rechnung, getestet)."""
        st, fx, s = self.st, self.st["fx"], self.st["staerke"]
        w = {k: st[k] for k in ("gain", "lowcut", "tor", "comp", "enhance", "laut", "tune_ms", "schritte", "echo", "echo_zeit",
                                "echo_rueck", "hall", "hall_gr")}
        w["an"] = 1 if st["an"] else 0
        tk = "chrom" if fx["chrom"] else "tune"
        w["tune"], w["chrom"] = (s[tk] if fx[tk] else 0.0), int(fx["chrom"])
        w["formant"] = (s["charakter"] - 0.5) * 2 if fx["charakter"] else 0.0
        art = next((a for a in ARTEN if fx[a]), None)
        w["art"], w["art_st"] = ARTEN.get(art, 0), s[art] if art else 0.0
        stimmen = [x for x in st["stimmen"] if x][:2] if fx["harmonie"] else []
        for i in range(2):
            w[f"h{i + 1}"] = s["harmonie"] if i < len(stimmen) else 0.0
            w[f"h{i + 1}_schritt"] = stimmen[i] if i < len(stimmen) else (2, -2)[i]
        w["okt"], w["okt_bal"] = (0.75 if fx["oktave"] else 0.0), s["oktave"]
        for ziel, k in (("unison", "unison"), ("dist", "verzerrer"), ("tel", "telefon"), ("beat", "beatbox"), ("chor", "chorus")):
            w[ziel] = max(0.02, s[k]) if fx[k] else 0.0
        w["echo_teil"] = KT.ECHO_TAKT[int(st["echo_takt"]) % len(KT.ECHO_TAKT)][1]
        w["traeger"] = 1 if st["traeger"] == "handpan" else 0
        return [round(float(w[k]), 4) for k in KERN_WERTE]

    def _werte_senden(self):  # hintergrund – Faden „zs-gesang“
        neu = [(i, v) for i, v in enumerate(self.kern_werte()) if self._gesendet.get(i) != v]
        neu.sort(key=lambda x: x[0] == 0)                # „an“ zuletzt: erst klingt alles richtig, dann geht es auf
        for i, v in neu:
            self._raus.append(f"P {i} {v}")
            self._gesendet[i] = v
        t = (self.tonart["grund"], maske_von(self.tonart["toene"], self.tonart["grund"]))
        if t != self._tonart_gesendet:
            self._tonart_gesendet = t
            self._raus.append("R %d %d" % t)
        hp, hk = self.settings.get("handpan_geraet"), self.settings.get("handpan_kanal")
        kl = getattr(self.b, "klang", None)
        try:   # Echo im Takt ohne Clock: das aus der Handpan erkannte Tempo (ganze BPM, damit nicht dauernd gesendet wird)
            bpm = float(round(kl.handpan_bpm())) if kl is not None and hasattr(kl, "handpan_bpm") else 0.0
        except Exception:
            bpm = 0.0
        rest = (f"K {int(hk) if hp and hk is not None else -1}",
                "I %.1f" % (bpm or getattr(kl, "tap_bpm", 0.0) or 0.0))
        for k, b in enumerate(rest):
            if self._gesendet.get(f"r{k}") != b:
                self._gesendet[f"r{k}"] = b
                self._raus.append(b)

    # ---- Kern: starten, Befehle, Antworten ----------------------------------------------------------------------------
    def starten(self):
        if self._lauf:
            return
        self._lauf = True
        self._faden = threading.Thread(target=self._schleife, name="zs-gesang", daemon=True)
        self._faden.start()

    def stoppen(self):
        """Beim Beenden der Oberfläche: Kern sofort beenden."""
        self._lauf = False
        self._wecker.set()
        self._kern_beenden()

    def _kern_beenden(self):
        k, self.kern = self.kern, None
        if k is not None:
            try:
                k.terminate()
            except Exception:
                pass

    def _kern_starten(self):  # hintergrund – Faden „zs-gesang“
        if os.environ.get("ZS_KLANG_KEIN_KERN"):
            self.bau.update(fehler="Testbetrieb – kein Gesangskern", t=time.monotonic())
            return False
        if self.bau.get("fehler") and time.monotonic() - self.bau.get("t", 0) < 30:
            return False
        pfad = KT.kern_pfad(QUELLE, KERN_NAME)
        if not os.path.isfile(pfad):
            self.bau.update(laeuft=True, text="Gesangskern wird vorbereitet …", fehler=None)
            try:
                from . import auftritt
                apt = not auftritt.an()
            except Exception:
                apt = True
            ok, text = KT.kern_bauen(lambda t: self.bau.update(text=t.replace("Klangkern", "Gesangskern")), apt, QUELLE, KERN_NAME)
            self.bau.update(laeuft=False, text=text, fehler=None if ok else text, t=time.monotonic())
            if not ok:
                self.hinweis = "🎤 Gesang: " + text
                return False
        pidf = os.path.join(KT.KERN_ORDNER, "gesang.pid")
        try:                                             # ein verwaister Kern aus dem letzten Lauf?
            with open(pidf) as f:
                pid = int(f.read())
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                if b"gesangkern" in f.read():
                    os.kill(pid, 15)
                    time.sleep(0.3)
        except (OSError, ValueError):
            pass
        try:
            if os.path.exists(SOCK):                     # Rest eines abgestürzten Kerns: sonst gälte der neue sofort als da
                os.unlink(SOCK)
            with open(os.path.join(KT.KERN_ORDNER, "gesangkern.log"), "w") as lg:
                self.kern = subprocess.Popen([pfad, "--sock", SOCK, "--antwort", ANTWORT, "--name", KERN_NAME], stdout=lg,
                                             stderr=lg, stdin=subprocess.DEVNULL, start_new_session=True)
            with open(pidf, "w") as f:
                f.write(str(self.kern.pid))
        except OSError as e:
            self.bau.update(fehler=f"startet nicht ({e})", t=time.monotonic())
            self.hinweis = f"🎤 Gesang: Gesangskern startet nicht ({e})"
            return False
        t0 = time.monotonic()
        while time.monotonic() - t0 < 3.0 and not os.path.exists(SOCK) and self.kern.poll() is None:
            time.sleep(0.02)
        self._gesendet, self._tonart_gesendet = {}, None
        self.stat_zeit = 0.0                             # Meldungen des alten Kerns zählen nicht mehr
        self.bau.update(fehler=None)
        self._gestartet = time.monotonic()
        log.info("Gesang: Gesangskern gestartet")
        return True

    def _raus_schicken(self):  # hintergrund – Faden „zs-gesang“
        if self._sock is None:
            self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            self._sock.settimeout(0.5)
        while self._raus:
            try:
                self._sock.sendto(self._raus[0].encode(), SOCK)
            except (FileNotFoundError, ConnectionRefusedError):
                self._raus.clear()
                self._gesendet, self._tonart_gesendet = {}, None    # nichts davon ist angekommen
                return
            except OSError:
                return                                  # Puffer voll: gleich nochmal
            self._raus.popleft()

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
        for _ in range(12):
            try:
                d = self._antwort.recv(256).decode("ascii", "replace").split()
            except OSError:
                return
            if len(d) >= 10 and d[0] == "STAT":
                try:
                    x = [float(v) for v in d[1:10]]
                except ValueError:
                    continue
                self.stat = {"last": x[0], "ein": x[1], "tor": x[2] > 0, "red": x[3], "stimmhaft": x[4] > 0, "note": x[5],
                             "ziel": x[6], "spitze": x[7], "handpan": int(x[8])}
                self.stat_zeit = time.monotonic()
                if self.messen is not None:
                    self.messen["spitze"] = max(self.messen["spitze"], x[1])

    # ---- Mikro: Eingang, Pegel ----------------------------------------------------------------------------------------
    def _eingangs_ports(self):
        try:
            import zynautoconnect as za
            return [p.name for p in za.get_audio_capture_ports()]
        except Exception:
            return []

    def eingang_nr(self):
        """An welchem Eingang das Mikro hängt: von Hand gewählt · unter Ein- & Ausgänge als „Mikrofon“ markiert · sonst der
        Eingang, auf den keine andere Spur hört (die Handpan steckt meist in 1)."""
        n = max(1, self.eingaenge)
        if 1 <= self.st["eingang"] <= n:
            return self.st["eingang"]
        typ = self.settings.get("anschluss_typ") or {}
        for i in range(1, n + 1):
            if typ.get(f"audio:{i}") == "mikro":
                return i
        from . import handpan_kanal
        belegt = {i for s in handpan_kanal.kanaele(self.b) for i in s["inputs"]}
        return next((i for i in range(1, n + 1) if i not in belegt), min(2, n))

    def eingang_weiter(self):
        self.st["eingang"] = (self.st["eingang"] + 1) % (max(1, self.eingaenge) + 1)
        self.merken()
        return f"Audio {self.eingang_nr()}" + ("" if self.st["eingang"] else " (von selbst)")

    def trennen(self):
        """Andere Spuren hören das Mikro roh mit: diesen Eingang dort abklemmen (nur auf Tipp). → Satz"""
        nr, getan = self.eingang_nr(), []
        for s in list(self.mithoerer):
            rest = [i for i in s["inputs"] if i != nr]
            if not rest:                                 # ihr einziger Eingang: das ist ihr Instrument, nicht das Mikro
                getan.append(f"„{s['name']}“ bleibt – sie hat nur Audio {nr}; steckt das Mikro woanders, Eingang wechseln")
                continue
            try:
                self.b.tracks.set_inputs(s["id"], rest)
                getan.append(f"„{s['name']}“ hört jetzt " + ("auf Audio " + "+".join(map(str, rest)) if rest else "auf keinen Eingang"))
            except Exception as e:
                getan.append(f"„{s['name']}“: {e}")
        self.mithoerer = []
        return " · ".join(getan) or "keine andere Spur hört mit"

    def einmessen(self):
        """5 s singen lassen und den Mikro-Pegel danach stellen."""
        from . import dauertest
        if dauertest.gesperrt("Gesang: Mikro einmessen"):
            return False
        if not self.st["an"]:
            self.an_aus(True)
        self.messen = {"bis": time.monotonic() + 6.0, "spitze": -120.0, "runde": 1}
        return True

    ZIEL_DB = -9.0

    def _messen_fertig(self):  # hintergrund – Faden „zs-gesang“ (amixer darf dauern)
        m, self.messen = self.messen, None
        if m["spitze"] < -65.0:
            self.hinweis = "🎤 Kein Ton vom Mikro – Kabel, Schalter am Mikro und Eingang prüfen (Zynthian liefert keine 48 V)"
            return
        soll = self.st["gain"] + self.ZIEL_DB - m["spitze"]
        if soll > 18 and m["runde"] == 1 and self.eingang_nr() <= 2:
            # sehr leise: erst die Soundkarte empfindlicher stellen (rauscht weniger), dann nochmal hören
            try:
                from . import zg
                sk = zg.modul("soundkarte")
                stufe = sk.empfindlicher(self.eingang_nr()) if sk is not None and hasattr(sk, "empfindlicher") else None
            except Exception as e:
                log.info(f"Gesang: Empfindlichkeit: {e}")
                stufe = None
            if stufe:
                self.messen = {"bis": time.monotonic() + 5.0, "spitze": -120.0, "runde": 2}
                self.hinweis = "🎤 Leises Mikro – Eingang empfindlicher gestellt, sing bitte noch 5 s weiter"
                return
        self.setzen("gain", soll)
        self.st["eingemessen"] = True
        self.hinweis = f"🎤 Mikro-Pegel eingestellt: {self.regler_text('gain')}" + \
                       (" – mehr geht nicht, näher ans Mikro" if soll > EINSTELLUNGEN["gain"]["max"] else "")

    # ---- Verbindungen: Mikro → Kern, Kern → Spur, Handpan und Takt → Kern ------------------------------------------------
    def _spur(self):
        cm = getattr(self.b, "cm", None)
        for cid, ch in list((cm.chains if cm is not None else {}).items()):
            if cid != 0 and str(getattr(ch, "title", "") or "") == SPUR_TITEL:
                return ch
        return None

    def _spur_sicher(self):
        ch = self._spur()
        if ch is None and time.monotonic() - self._spur_anlegen_t > 30:
            self._spur_anlegen_t = time.monotonic()
            x = getattr(self.b, "extras", None)
            if x is not None:
                x.create_handpan([1], SPUR_TITEL, template="audio", wait=True)
                log.info("Gesang: Spur „Stimme“ angelegt")
            ch = self._spur()
        if ch is not None and [i for i in (getattr(ch, "audio_in", None) or []) if isinstance(i, int)]:
            self.b.tracks.set_inputs(ch.chain_id, [])       # das Mikro kommt über den Kern, nicht noch einmal roh
        return ch

    @staticmethod
    def _genau(jc, port, soll, ist_quelle):
        """Port genau mit „soll“ verbinden. ist_quelle: port ist ein Ausgang."""
        ist = jack_sicher.verbindungen(jc, port)           # nur Namen – Ports können jederzeit verschwinden (11.62)
        for n in ist:
            if n not in soll:
                jc.disconnect(*((port, n) if ist_quelle else (n, port)))
        for n in soll:
            if n not in ist:
                jc.connect(*((port, n) if ist_quelle else (n, port)))

    def _verbinden(self):  # hintergrund – Faden „zs-gesang“
        try:
            if not self.b.zynthian_bereit():
                return
        except AttributeError:
            pass
        jc = self._jack()
        if not jack_sicher.da(jc, f"{KERN_NAME}:out_2"):      # (der letzte, den er anmeldet)
            raise RuntimeError("Gesangskern ist noch nicht bei JACK angemeldet")
        ein = self._eingangs_ports()
        if ein:
            self.eingaenge = len(ein)
        nr = self.eingang_nr()
        from . import handpan_kanal
        self.mithoerer = [s for s in handpan_kanal.kanaele(self.b) if nr in s["inputs"] and not s["mute"]]
        if self.mithoerer and self.st["an"] and not self._mit_gesagt:
            self._mit_gesagt = True                      # einmal je Start sagen; geändert wird nur auf Tipp
            s0 = self.mithoerer[0]
            self.hinweis = (f"⚠ Audio {nr} ist der Eingang von „{s0['name']}“ – steckt das Mikro woanders? 🎤 Gesang → Tonart & Mikro"
                            if s0["inputs"] == [nr] else
                            f"⚠ „{s0['name']}“ hört das Mikro auch – 🎤 Gesang → Tonart & Mikro → trennen")
        try:
            ch = self._spur_sicher()
        except Exception as e:
            log.warning(f"Gesang: Spur: {e}")
            ch = self._spur()
        ziele = self._ziel_ports(jc, ch) if ch is not None else []
        if not ziele:
            try:
                import zynautoconnect as za
                ziele = [p.name for p in za.get_hw_audio_dst_ports()][:2]
            except Exception:
                ziele = []
        for i in range(2 if ziele else 0):
            self._genau(jc, f"{KERN_NAME}:out_{i + 1}", [ziele[min(i, len(ziele) - 1)]], True)
        if ein:
            self._genau(jc, f"{KERN_NAME}:mikro_in", [ein[min(nr, len(ein)) - 1]], False)
        try:
            import zynautoconnect as za
            from .geraete import RX_NICHT, RX_DDJ, RX_BSP, RX_DIN, _name, _text
        except Exception:
            return
        hp = self.settings.get("handpan_geraet")
        da = [p for p in list(za.devices_in) if p is not None and not RX_NICHT.search(_text(p))]
        quellen = [p.name for p in da if (_name(p) == hp if hp else RX_DIN.search(_text(p)) and not RX_DDJ.search(_text(p))
                                          and not RX_BSP.search(_text(p)))]
        self._genau(jc, f"{KERN_NAME}:midi_in", quellen, False)
        tq = KT.Klangteppich.takt_clock(self)[0]
        if tq:
            self._genau(jc, f"{KERN_NAME}:takt_in", [p.name for p in da if _name(p) == tq][:1], False)

    # ---- Faden ------------------------------------------------------------------------------------------------------
    def _schleife(self):
        pflege = herz = ton = 0.0
        while self._lauf:
            jetzt = time.monotonic()
            an = self.st["an"]
            try:
                laeuft = self.kern is not None and self.kern.poll() is None
                if an and not laeuft:
                    if self.kern is not None:
                        log.warning("Gesang: Gesangskern lief nicht mehr – starte neu")
                        self.kern = None
                    laeuft = self._kern_starten()
                    pflege = 0.0
                elif not an and laeuft and jetzt - self._aus_seit > KERN_RUHT_S:
                    self._kern_beenden()
                    laeuft = False
                while self.q:
                    self.hoerer.ton(*self.q.popleft())
                if jetzt - ton > 1.0:
                    ton = jetzt
                    self.tonart_bestimmen()
                if laeuft:
                    self._werte_senden()
                    if jetzt - herz > 2.0:
                        herz = jetzt
                        self._raus.append("H")
                    self._raus_schicken()
                    self._antwort_lesen()
                    if self.messen is not None and jetzt > self.messen["bis"]:
                        self._messen_fertig()
                    # alle 3 s; frisch gestartet öfter (ein abgestürzter Kern steht noch kurz mit demselben Namen in JACK)
                    if jetzt - pflege > (0.4 if jetzt - self._gestartet < 4.0 else 3.0):
                        pflege = jetzt
                        try:
                            self._verbinden()
                        except Exception as e:           # Kern meldet sich gerade erst bei JACK an
                            log.debug(f"Gesang verbinden: {e} – gleich nochmal")
                            pflege = max(0.0, jetzt - 2.7)
                else:
                    self._raus.clear()
                if self._dirty and jetzt - self._dirty > 2.0:
                    self._dirty = 0.0
                    self._speichern()
            except Exception as e:
                log.warning(f"Gesang: {e}")
                time.sleep(0.5)
            self._wecker.wait(0.1 if an else 1.0)
            self._wecker.clear()
        if self._dirty:
            self._speichern()


def schon_benutzt():
    return os.path.exists(DATEI)


def holen(bridge, settings=None, anlegen=True):
    """Der Gesang der Brücke (wird beim ersten Mal angelegt)."""
    g = getattr(bridge, "gesang", None)
    if g is None and anlegen:
        try:
            g = bridge.gesang = Gesang(bridge, settings if settings is not None else getattr(bridge, "settings", {}) or {})
            ger = getattr(bridge, "geraete", None)
            if ger is not None and hasattr(ger, "start"):
                ger.start()                              # Handpan mithören (Tonart) – startet nur einmal
        except Exception as e:
            log.warning(f"Gesang: {e}")
            return None
    return g
