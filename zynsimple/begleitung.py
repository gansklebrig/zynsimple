# -*- coding: utf-8 -*-
"""
ZynSimple – Begleitung zur Handpan.

Hört die letzten 10/20/30 Anschläge der Handpan mit – welche Töne, wie laut und den Abstand dazwischen – und spielt dazu:
  • Teppich folgt der Harmonie: der Klangteppich bekommt Grundton und Leiter des Akkords, den du gerade betonst
    (Bordun und Akkord-Schichten wandern mit).
  • Bass im Groove: Grundton/Quinte auf deinen betonten Schlägen, im erkannten Tempo (ohne festes Tempo: tiefe,
    lange Töne auf deinen kräftigen Schlägen).
  • Antworten: in deinen Pausen spielt ein Synth deine letzte Phrase verändert zurück (verschoben, gespiegelt,
    rückwärts, gedehnt) – spielst du weiter, verstummt die Antwort.
  • Muster/Arpeggio: Akkordtöne im Tempo – auf den Schlägen, die du frei lässt; spielst du dicht, wird es dünner.
Stile mischen die Begleiter (Schwebe, Dialog, Puls, Ruhig, Voll); „Wechsel“ wechselt von selbst (alle paar Minuten
oder nach einer langen Pause).

Ziele je Begleiter: eine Synth-Spur im Zynthian (eigener JACK-MIDI-Ausgang, direkt an ihren Klangerzeuger), der
Klangteppich (Töne direkt in den Klangkern) oder der Streichfett (DIN-Ausgang).

Aufbau: Hoerer (reine Auswertung, testbar) · Musiker (entscheidet, was wann klingt – reine Logik, testbar) ·
Begleitung (Faden, Takt alle 5 ms, Ausgänge, Zustand in begleitung.json). Nie im Tk-Faden warten.
"""
import collections
import heapq
import json
import logging
import math
import os
import random
import re
import threading
import time

from . import jack_sicher

log = logging.getLogger("zynsimple")

HOME_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATEI = os.environ.get("ZS_BEGLEITUNG", os.path.join(HOME_DIR, "begleitung.json"))

NOTEN = ["C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "H"]
DUR = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]     # Krumhansl-Profile
MOLL = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
LEITER_DUR = [0, 2, 4, 5, 7, 9, 11]
LEITER_MOLL = [0, 2, 3, 5, 7, 8, 10]

ROLLEN = ["teppich", "bass", "antwort", "arpeggio"]
ROLLEN_TEXT = {"teppich": "Teppich folgt der Harmonie", "bass": "Bass im Groove", "antwort": "Antworten",
               "arpeggio": "Muster / Arpeggio"}
STILE = [("schwebe", "Schwebe", ["teppich"]), ("dialog", "Dialog", ["teppich", "antwort"]),
         ("puls", "Puls", ["bass", "arpeggio"]), ("ruhig", "Ruhig", ["teppich", "bass"]),
         ("voll", "Voll", ["teppich", "bass", "antwort", "arpeggio"])]
STIL_TEXT = {k: t for k, t, _ in STILE}
STIL_ROLLEN = {k: r for k, _, r in STILE}
FENSTER = [10, 20, 30]
WECHSEL_S = 180.0              # „Wechsel“: spätestens nach so vielen Sekunden ein anderer Stil
WECHSEL_PAUSE_S = 8.0          # … oder nach so langer Pause

GRUND = {"an": False, "stil": "dialog", "wechsel": False, "fenster": 20, "staerke": 0.8, "dichte": 0.5,
         "abenteuer": 0.4, "rollen_aus": [], "rollen_an": [], "harmonie_fest": False,
         "ziele": {"bass": "auto", "antwort": "auto", "arpeggio": "teppich"}}


def notenname(n):
    return NOTEN[int(n) % 12]


# ======================================================================================================================
# Hören
# ======================================================================================================================
class Hoerer:
    """Die letzten Anschläge: (Zeit, Note, Anschlag). auswerten() → was gerade los ist."""

    def __init__(self, n=30):
        self.n = n
        self.anschlaege = collections.deque(maxlen=64)

    def ton(self, t, note, vel):
        self.anschlaege.append((float(t), int(note), int(vel)))

    def auswerten(self, jetzt, fenster=20):
        a = list(self.anschlaege)[-int(fenster):]
        erg = {"n": len(a), "grundton": None, "modus": None, "leiter": [], "akkord": None, "beat": None, "bpm": None,
               "sicher": 0.0, "dichte": 0.0, "pause": None, "laut": 0.0, "akzente": [0.0] * 8, "ursprung": None,
               "phrase": [], "lage": 60, "zuletzt": a[-1][0] if a else None}
        if not a:
            return erg
        erg["pause"] = jetzt - a[-1][0]
        erg["laut"] = sum(v for _, _, v in a) / len(a)
        erg["lage"] = sorted(n for _, n, _ in a)[len(a) // 2]
        erg["dichte"] = sum(1 for t, _, _ in a if jetzt - t <= 4.0) / 4.0
        # --- Töne: Gewicht = Anschlag × (Länge bis zum nächsten Ton, höchstens 1 s); der tiefste Ton (Ding) zählt mehr
        gew = [0.0] * 12
        for i, (t, n, v) in enumerate(a):
            dauer = min(1.0, (a[i + 1][0] - t) if i + 1 < len(a) else 0.5)
            gew[n % 12] += (v / 127.0) * (0.4 + dauer)
        tief = min(n for _, n, _ in a)
        gew[tief % 12] += 0.6 * len(a) / 10.0
        if sum(gew) > 0 and len(a) >= 3:
            best = None
            for r in range(12):
                for modus, prof in (("dur", DUR), ("moll", MOLL)):
                    k = _korrelation(gew, [prof[(i - r) % 12] for i in range(12)])
                    if best is None or k > best[0]:
                        best = (k, r, modus)
            erg["grundton"], erg["modus"] = best[1], best[2]
            gespielt = sorted({n % 12 for _, n, _ in a})
            vorlage = [(best[1] + s) % 12 for s in (LEITER_DUR if best[2] == "dur" else LEITER_MOLL)]
            erg["leiter"] = gespielt if len(gespielt) >= 5 else sorted(set(gespielt) | set(vorlage))
            erg["akkord"] = akkord(a[-6:], erg["leiter"], erg["grundton"])
        # --- Tempo aus den Abständen
        iois = [a[i + 1][0] - a[i][0] for i in range(len(a) - 1)]
        iois = [d for d in iois if 0.08 <= d <= 2.0]
        if len(iois) >= 4:
            gefaltet = []
            for d in iois:
                while d < 0.3:
                    d *= 2
                while d >= 0.9:
                    d /= 2
                gefaltet.append(d)
            gefaltet.sort()
            beat = gefaltet[len(gefaltet) // 2]
            treffer = sum(1 for d in gefaltet if abs(d - beat) <= 0.12 * beat)
            erg["sicher"] = treffer / len(gefaltet)
            if erg["sicher"] >= 0.5:
                erg["beat"] = beat
                erg["bpm"] = round(60.0 / beat)
        # --- Ursprung des Rasters: der kräftigste der letzten Schläge; Akzente auf 8 Achteln eines 4/4-Takts
        if erg["beat"]:
            b = erg["beat"]
            letzte = a[-8:]
            ursprung = max(letzte, key=lambda x: x[2])[0]
            erg["ursprung"] = ursprung
            for t, _, v in a:
                slot = int(round((t - ursprung) / (b / 2))) % 8
                erg["akzente"][slot] += v / 127.0
            m = max(erg["akzente"]) or 1.0
            erg["akzente"] = [round(x / m, 3) for x in erg["akzente"]]
        # --- letzte Phrase: Töne seit der letzten Lücke
        luecke = max(1.0, 1.6 * erg["beat"]) if erg["beat"] else 1.0
        phrase = [a[-1]]
        for i in range(len(a) - 2, -1, -1):
            if a[i + 1][0] - a[i][0] > luecke:
                break
            phrase.insert(0, a[i])
        erg["phrase"] = phrase
        erg["luecke"] = luecke
        return erg


def _korrelation(x, y):
    mx, my = sum(x) / 12, sum(y) / 12
    sx = math.sqrt(sum((v - mx) ** 2 for v in x)) or 1e-9
    sy = math.sqrt(sum((v - my) ** 2 for v in y)) or 1e-9
    return sum((x[i] - mx) * (y[i] - my) for i in range(12)) / (sx * sy)


def akkord(letzte, leiter, grundton):
    """Welcher Dreiklang der Leiter passt zu den letzten Tönen? → {"grund": pc, "toene": [pc, …]}"""
    if not leiter:
        return None
    best = None
    for r in leiter:
        toene = dreiklang(r, leiter)
        s = sum(v for _, n, v in letzte if n % 12 in toene) + (20 if r == grundton else 0)
        s += sum(30 for _, n, v in letzte[-2:] if n % 12 == r)          # der zuletzt betonte Ton zieht
        if best is None or s > best[0]:
            best = (s, r, toene)
    return {"grund": best[1], "toene": best[2]}


def dreiklang(r, leiter):
    """Grundton, Terz und Quinte aus der Leiter (fehlen sie, die nächstliegenden)."""
    ls = set(leiter)
    terz = next((r + d for d in (3, 4) if (r + d) % 12 in ls), r + 3)
    quinte = next((r + d for d in (7, 6, 8) if (r + d) % 12 in ls), r + 7)
    return [r % 12, terz % 12, quinte % 12]


def in_leiter(note, leiter):
    """Die nächste Note der Leiter (gleich oder darunter bevorzugt)."""
    if not leiter:
        return note
    for d in (0, -1, 1, -2, 2):
        if (note + d) % 12 in leiter:
            return note + d
    return note


def leiter_schritt(note, leiter, schritte):
    """schritte Leiterstufen weiter (auch negativ)."""
    if not leiter:
        return note + 2 * schritte
    n = in_leiter(note, leiter)
    s = 1 if schritte > 0 else -1
    for _ in range(abs(schritte)):
        n += s
        while n % 12 not in leiter:
            n += s
    return n


# ======================================================================================================================
# Spielen
# ======================================================================================================================
def antwort_phrase(phrase, leiter, abenteuer=0.4, rnd=None):
    """Die letzte Phrase verändert zurück: [(Abstand ab Beginn s, Note, Anschlag, Dauer s)] und der Name der Veränderung."""
    rnd = rnd or random
    if len(phrase) < 3:
        return [], ""
    t0 = phrase[0][0]
    zeiten = [t - t0 for t, _, _ in phrase]
    noten = [n for _, n, _ in phrase]
    vels = [v for _, _, v in phrase]
    arten = ["verschoben", "gespiegelt", "rückwärts", "gedehnt"]
    gewichte = [1.0, 0.4 + abenteuer, 0.3 + abenteuer, 0.5]
    art = rnd.choices(arten, gewichte)[0]
    if art == "verschoben":
        schritt = rnd.choice([1, 2, -1]) if abenteuer > 0.2 else 1
        noten = [leiter_schritt(n, leiter, schritt) for n in noten]
    elif art == "gespiegelt":
        a = noten[0]
        noten = [in_leiter(a - (n - a), leiter) for n in noten]
    elif art == "rückwärts":
        noten = list(reversed(noten))
        vels = list(reversed(vels))
    else:
        zeiten = [z * 1.5 for z in zeiten]
    if abenteuer > 0.6 and len(noten) > 3 and rnd.random() < abenteuer - 0.4:   # wild: einen Ton weglassen
        k = rnd.randrange(1, len(noten))
        del noten[k], zeiten[k], vels[k]
    noten = [in_leiter(n, leiter) for n in noten]                      # alles in der Leiter
    out = []
    for i, (z, n, v) in enumerate(zip(zeiten, noten, vels)):
        dauer = (zeiten[i + 1] - z) * 0.9 if i + 1 < len(zeiten) else 0.6
        out.append((z, int(max(24, min(108, n))), int(max(30, min(120, v * 0.8))), max(0.08, dauer)))
    return out, art


class Musiker:
    """Entscheidet je Takt-Schritt, was die Begleiter spielen. Reine Logik: plane(…) → Ereignisse."""

    def __init__(self, rnd=None):
        self.rnd = rnd or random.Random()
        self.naechster_slot = None       # Zeit des nächsten Achtel-Schritts
        self.slot = 0
        self.bass_frei_t = 0.0
        self.beantwortet = None          # Zeit der Phrase, die schon beantwortet wurde
        self.arp_i = 0

    def schritte(self, jetzt, ana, rollen, st):
        """→ Liste (Zeit, Rolle, Note, Anschlag, Dauer) für die nächsten Augenblicke."""
        out = []
        beat = ana.get("beat")
        staerke = float(st.get("staerke", 0.8))
        akk = ana.get("akkord")
        if not akk or ana.get("pause") is None:
            return out
        spielt = ana["pause"] < max(2.5, 4 * (beat or 0.6))          # der Mensch spielt noch (sonst verstummt der Groove)
        if beat and spielt and ("bass" in rollen or "arpeggio" in rollen):
            achtel = beat / 2
            if self.naechster_slot is None or self.naechster_slot < jetzt - achtel:
                u = ana.get("ursprung") or jetzt
                k = math.ceil((jetzt - u) / achtel)
                self.naechster_slot, self.slot = u + k * achtel, k % 8
            while self.naechster_slot <= jetzt + 0.05:
                t, s = self.naechster_slot, self.slot
                acc = ana["akzente"][s]
                if "bass" in rollen and (acc >= 0.45 or (s == 0 and ana["dichte"] < 1.5)):
                    grund = 36 + akk["grund"]
                    note = grund if s in (0, 4) or acc >= 0.8 else grund + ((akk["toene"][2] - akk["grund"]) % 12)
                    out.append((t, "bass", note, int(min(127, 60 + 50 * acc * staerke)),
                                beat * (0.9 if s in (0, 4) else 0.45)))
                dichte = float(st.get("dichte", 0.5))
                frei = acc < 0.35                                     # komplementär: wo du nicht betonst
                if "arpeggio" in rollen and frei and self.rnd.random() < 0.3 + 0.6 * dichte - 0.15 * ana["dichte"]:
                    toene = sorted(akk["toene"])
                    note = 60 + toene[self.arp_i % len(toene)] + (12 if (self.arp_i // len(toene)) % 2 else 0)
                    self.arp_i += 1
                    out.append((t, "arpeggio", note, int(min(110, 45 + 35 * staerke)), achtel * 0.8))
                self.naechster_slot += achtel
                self.slot = (self.slot + 1) % 8
        elif "bass" in rollen and not beat and spielt:
            # kein festes Tempo: lange tiefe Töne auf kräftigen Schlägen (höchstens alle 1,5 s)
            if ana["zuletzt"] and ana["zuletzt"] > self.bass_frei_t and jetzt - ana["zuletzt"] < 0.1 \
                    and ana["pause"] < 0.1 and ana["laut"] > 0:
                self.bass_frei_t = ana["zuletzt"] + 1.5
                out.append((jetzt, "bass", 36 + akk["grund"], int(min(127, 70 * staerke + 20)), 2.0))
        # Antworten in deinen Pausen
        if "antwort" in rollen and ana["phrase"] and len(ana["phrase"]) >= 3:
            p0 = ana["phrase"][0][0]
            if self.beantwortet != p0 and ana["pause"] >= ana.get("luecke", 1.0):
                self.beantwortet = p0
                noten, _ = antwort_phrase(ana["phrase"], ana["leiter"], float(st.get("abenteuer", 0.4)), self.rnd)
                hoch = 12 if ana["lage"] < 60 else 0
                for z, n, v, d in noten:
                    out.append((jetzt + 0.05 + z, "antwort", n + hoch, int(v * min(1.2, staerke + 0.2)), d))
        return out


# ======================================================================================================================
# Die Begleitung (Faden, Ausgänge, Zustand)
# ======================================================================================================================
class Begleitung:
    def __init__(self, bridge, settings):
        self.b = bridge
        self.settings = settings
        self.st = self._laden()
        self.hoerer = Hoerer()
        self.musiker = Musiker()
        self.ana = self.hoerer.auswerten(time.monotonic())
        self.q = collections.deque(maxlen=256)
        self._plan = []                  # Heap (Zeit, nr, art, rolle, note, vel)
        self._nr = 0
        self._klingt = {}                # (rolle, note) → Zeit des Ausschaltens
        self._lock = threading.RLock()
        self._faden = None
        self.lauf = False
        self.stil_seit = time.monotonic()
        self.harmonie_gesendet = None
        self.letzte_antwort = ""
        self.hinweis = None
        self.zeiten = collections.deque(maxlen=40)        # für das Bild: (Zeit, Note, Anschlag)
        self._ports = {}                 # rolle → Ziel-Ports (für die Pflege)
        self._pflege_t = 0.0
        # Zuhören läuft immer (Tonart, Tempo, Punkte auf der Seite) – gespielt wird nur, wenn sie an ist. Bis 11.43
        # startete der Faden erst mit „an“: ausgeschaltet zeigte die Seite „noch keine Töne“, obwohl die Handpan im
        # Klangteppich klang (7.12.2026). Ausgeschaltet kostet der Faden fast nichts (Pause 50 ms).
        self.starten()

    # ---- Zustand ----
    def _laden(self):
        st = json.loads(json.dumps(GRUND))
        try:
            with open(DATEI, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                for k, v in d.items():
                    if k == "ziele" and isinstance(v, dict):
                        st["ziele"].update(v)
                    elif k in st:
                        st[k] = v
        except (OSError, ValueError):
            pass
        if st["stil"] not in STIL_ROLLEN:
            st["stil"] = "dialog"
        if st["fenster"] not in FENSTER:
            st["fenster"] = 20
        return st

    def merken(self):
        try:
            from . import hintergrund
            hintergrund.schreiben(DATEI, json.dumps(self.st, ensure_ascii=False, indent=1))
        except Exception as e:
            log.debug(f"Begleitung merken: {e}")

    def rollen(self):
        r = [x for x in STIL_ROLLEN[self.st["stil"]] if x not in self.st["rollen_aus"]]
        return r + [x for x in self.st["rollen_an"] if x not in r]

    # ---- Bedienung ----
    def an_aus(self, an=None):
        an = (not self.st["an"]) if an is None else bool(an)
        self.st["an"] = an
        self.merken()
        if an:
            self.starten()
        else:
            self.alles_aus()
            kl = getattr(self.b, "klang", None)
            if kl is not None and self.harmonie_gesendet:   # der Klangteppich bekommt seine eigene Tonart zurück
                try:
                    kl._tonart_senden()
                except Exception:
                    pass
            self.harmonie_gesendet = None
        return an

    def stil_weiter(self, d=1):
        ks = [k for k, _, _ in STILE]
        self.st["stil"] = ks[(ks.index(self.st["stil"]) + d) % len(ks)]
        self.st["rollen_aus"], self.st["rollen_an"] = [], []
        self.stil_seit = time.monotonic()
        self._roll_aus_was_fehlt()
        self.merken()
        return STIL_TEXT[self.st["stil"]]

    def stil_setzen(self, k):
        if k in STIL_ROLLEN:
            self.st["stil"] = k
            self.st["rollen_aus"], self.st["rollen_an"] = [], []
            self.stil_seit = time.monotonic()
            self._roll_aus_was_fehlt()
            self.merken()

    def rolle_um(self, rolle):
        """Einen Begleiter im jetzigen Stil an/aus (F3 Antworten, F4 Bass). → True, wenn jetzt an."""
        an = rolle not in self.rollen()
        aus, mit = set(self.st["rollen_aus"]), set(self.st["rollen_an"])
        if an:
            aus.discard(rolle)
            if rolle not in STIL_ROLLEN[self.st["stil"]]:
                mit.add(rolle)
        else:
            mit.discard(rolle)
            if rolle in STIL_ROLLEN[self.st["stil"]]:
                aus.add(rolle)
        self.st["rollen_aus"], self.st["rollen_an"] = sorted(aus), sorted(mit)
        self._roll_aus_was_fehlt()
        self.merken()
        return an

    def wechsel_um(self):
        self.st["wechsel"] = not self.st["wechsel"]
        self.stil_seit = time.monotonic()
        self.merken()
        return self.st["wechsel"]

    def fest_um(self):
        self.st["harmonie_fest"] = not self.st["harmonie_fest"]
        self.merken()
        return self.st["harmonie_fest"]

    def fenster_weiter(self, d=1):
        i = FENSTER.index(self.st["fenster"]) if self.st["fenster"] in FENSTER else 1
        self.st["fenster"] = FENSTER[max(0, min(len(FENSTER) - 1, i + d))]
        self.merken()
        return self.st["fenster"]

    def wert(self, key, d=0, grund=False):
        """staerke 0–1.5 · dichte 0–1 · abenteuer 0–1 (Regler)."""
        hi = 1.5 if key == "staerke" else 1.0
        if grund:
            self.st[key] = GRUND[key]
        elif d:
            self.st[key] = round(max(0.0, min(hi, float(self.st.get(key, GRUND[key])) + 0.05 * (1 if d > 0 else -1))), 2)
        self.merken()
        return self.st[key]

    def ziel_weiter(self, rolle, d=1):
        opts = self.ziel_optionen()
        cur = self.st["ziele"].get(rolle, "auto")
        keys = [k for k, _ in opts]
        i = keys.index(cur) if cur in keys else 0
        self.st["ziele"][rolle] = keys[(i + d) % len(keys)]
        self._roll_aus_was_fehlt()
        self._pflege_t = 0.0
        self.merken()
        return dict(opts)[self.st["ziele"][rolle]]

    def ziel_optionen(self):
        opts = [("auto", "automatisch"), ("teppich", "Klangteppich"), ("din", "Streichfett (DIN)")]
        for cid, name in self._synth_spuren():
            opts.append((f"synth:{cid}", f"Synth „{name}“"))
        opts.append(("aus", "aus"))
        return opts

    def ziel_text(self, rolle):
        z = self._ziel_aufgeloest(rolle)
        kl = getattr(self.b, "klang", None)
        if z == "teppich" and (kl is None or not kl.ist_an()):
            return ("auto → " if self.st["ziele"].get(rolle) == "auto" else "") + "Klangteppich (ist aus – PLAY dort)"
        return dict(self.ziel_optionen()).get(z, z) if self.st["ziele"].get(rolle) != "auto" else \
            "auto → " + dict(self.ziel_optionen()).get(z, z)

    def _synth_spuren(self):
        out = []
        try:
            for c in list(self.b._chains()):
                if getattr(c, "chain_id", 0) and self.b._kind(c) == "synth":
                    out.append((c.chain_id, self.b._name(c)))
        except Exception:
            pass
        return out

    def _ziel_aufgeloest(self, rolle):
        z = self.st["ziele"].get(rolle, "auto")
        if z != "auto":
            return z
        syn = self._synth_spuren()
        if rolle == "bass" and syn:
            return f"synth:{syn[0][0]}"
        if rolle == "antwort" and syn:
            return f"synth:{syn[-1][0]}"
        return "teppich"

    # ---- Eingang ----
    def midi(self, geraet, kanal, status, note, vel):
        """Vom Mithörer (geraete): nur die Handpan zählt – wie beim Klangteppich."""
        hp, hk = self.settings.get("handpan_geraet"), self.settings.get("handpan_kanal")
        if hp and geraet != hp:
            return
        if not hp:
            from .geraete import RX_DIN
            if not RX_DIN.search(str(geraet)):
                return
        if hp and hk is not None and kanal != int(hk):
            return
        if (status & 0xF0) == 0x90 and vel > 0:
            self.q.append((time.monotonic(), note, vel))

    # ---- Faden ----
    def starten(self):
        if self._faden is not None and self._faden.is_alive():
            return
        g = getattr(self.b, "geraete", None)
        if g is not None:
            try:
                g.start()
            except Exception:
                pass
        self.lauf = True
        self._faden = threading.Thread(target=self._schleife, name="zs-begleitung", daemon=True)
        self._faden.start()

    def stoppen(self):
        self.lauf = False
        self.alles_aus()

    def _schleife(self):
        letzte_ana = 0.0
        while self.lauf:
            try:
                jetzt = time.monotonic()
                neu = False
                while self.q:
                    t, n, v = self.q.popleft()
                    self.hoerer.ton(t, n, v)
                    self.zeiten.append((t, n, v))
                    neu = True
                    self._antwort_abbrechen()                        # du spielst weiter: die Antwort verstummt
                if neu or jetzt - letzte_ana > 0.05:
                    letzte_ana = jetzt
                    self.ana = self.hoerer.auswerten(jetzt, self.st["fenster"])
                if not self.st["an"]:
                    time.sleep(0.05)
                    continue
                self._wechsel_pruefen(jetzt)
                rollen = self.rollen()
                if "teppich" in rollen:
                    self._harmonie(self.ana)
                for t, rolle, note, vel, dauer in self.musiker.schritte(jetzt, self.ana, rollen, self.st):
                    self._planen(t, rolle, note, vel, dauer)
                self._abarbeiten(jetzt)
                if jetzt - self._pflege_t > 2.0:
                    self._pflege_t = jetzt
                    self._ausgaenge_pflegen()
            except Exception as e:
                log.warning(f"Begleitung: {e}")
                time.sleep(0.2)
            time.sleep(0.005)

    def _wechsel_pruefen(self, jetzt):
        if not self.st["wechsel"]:
            return
        p = self.ana.get("pause")
        if jetzt - self.stil_seit > WECHSEL_S or (p is not None and p > WECHSEL_PAUSE_S and jetzt - self.stil_seit > 30):
            ks = [k for k, _, _ in STILE if k != self.st["stil"]]
            self.st["stil"] = self.musiker.rnd.choice(ks)
            self.st["rollen_aus"], self.st["rollen_an"] = [], []
            self.stil_seit = jetzt
            self._roll_aus_was_fehlt()
            self.hinweis = "♫ Begleitung wechselt: " + STIL_TEXT[self.st["stil"]]
            self.merken()

    def _harmonie(self, ana):
        if self.st["harmonie_fest"] or not ana.get("akkord"):
            return
        kl = getattr(self.b, "klang", None)
        if kl is None or not kl.ist_an():
            return
        a = ana["akkord"]
        maske = 0
        for pc in ana["leiter"]:
            maske |= 1 << ((pc - a["grund"]) % 12)
        befehl = f"R {48 + a['grund']} {maske}"
        if befehl != self.harmonie_gesendet:
            if kl._senden(befehl):
                self.harmonie_gesendet = befehl

    # ---- Planen und Ausgeben ----
    def _planen(self, t, rolle, note, vel, dauer):
        with self._lock:
            self._nr += 1
            heapq.heappush(self._plan, (t, self._nr, "an", rolle, int(note), int(max(1, min(127, vel)))))
            self._nr += 1
            heapq.heappush(self._plan, (t + max(0.05, dauer), self._nr, "aus", rolle, int(note), 0))

    def _abarbeiten(self, jetzt):
        while True:
            with self._lock:
                if not self._plan or self._plan[0][0] > jetzt:
                    return
                t, _, art, rolle, note, vel = heapq.heappop(self._plan)
            self._senden(rolle, art, note, vel)
            if rolle == "antwort" and art == "an":
                self.letzte_antwort = notenname(note)

    def _antwort_abbrechen(self):
        with self._lock:
            weg = [e for e in self._plan if e[3] == "antwort"]
            if not weg:
                return
            self._plan = [e for e in self._plan if e[3] != "antwort"]
            heapq.heapify(self._plan)
        for (rolle, note) in [k for k in list(self._klingt) if k[0] == "antwort"]:
            self._senden("antwort", "aus", note, 0)

    def alles_aus(self):
        with self._lock:
            self._plan = []
        for (rolle, note) in list(self._klingt):
            self._senden(rolle, "aus", note, 0)
        self._klingt.clear()

    def _roll_aus_was_fehlt(self):
        """Begleiter, die gerade nicht mehr spielen sollen: ihre Töne sofort aus."""
        r = set(self.rollen()) if self.st["an"] else set()
        with self._lock:
            self._plan = [e for e in self._plan if e[3] in r or e[2] == "aus"]
            heapq.heapify(self._plan)

    def _senden(self, rolle, art, note, vel):
        ziel = self._ziel_aufgeloest(rolle)
        if art == "an":
            self._klingt[(rolle, note)] = time.monotonic()
        else:
            self._klingt.pop((rolle, note), None)
        if ziel == "aus":
            return
        if ziel == "teppich":
            kl = getattr(self.b, "klang", None)
            if kl is not None and kl.ist_an():
                kl._senden(f"N {note} {vel}" if art == "an" else f"O {note}")
            return
        g = getattr(self.b, "geraete", None)
        if g is None:
            return
        kanal = self._kanal(ziel)
        st = (0x90 if art == "an" else 0x80) | (kanal & 0x0F)
        g.begleit_senden(rolle, bytes([st, note & 0x7F, vel & 0x7F]))

    def _kanal(self, ziel):
        if ziel == "din":
            try:
                return max(0, int(self.settings.get("thru_kanal_aus", 0) or 1) - 1)
            except (TypeError, ValueError):
                return 0
        try:
            cid = int(ziel.split(":")[1])
            c = self.b._chain(cid)
            mc = getattr(c, "midi_chan", 0)
            return int(mc) if isinstance(mc, int) and 0 <= mc < 16 else 0
        except Exception:
            return 0

    def _ausgaenge_pflegen(self):
        """Jeder Begleiter mit Synth- oder DIN-Ziel: eigener JACK-Ausgang, direkt am Ziel (Autoconnect lässt das stehen)."""
        g = getattr(self.b, "geraete", None)
        if g is None or getattr(g, "jc", None) is None:
            return
        try:
            if not self.b.zynthian_bereit():
                return
        except Exception:
            pass
        for rolle in ("bass", "antwort", "arpeggio"):
            ziel = self._ziel_aufgeloest(rolle)
            soll = self._ziel_ports(g.jc, ziel) if self.st["an"] and rolle in self.rollen() else []
            g.begleit_verbinden(rolle, soll)

    def _ziel_ports(self, jc, ziel):
        try:
            if ziel == "din":
                import zynautoconnect as za
                from .geraete import RX_DIN, _name, _text
                return [p.name for p in list(za.devices_out) if p is not None and RX_DIN.search(_text(p) + " " + _name(p))][:1]
            if ziel.startswith("synth:"):
                c = self.b._chain(int(ziel.split(":")[1]))
                proc = c.synth_slots[0][0]
                j = proc.get_jackname()
                return jack_sicher.namen(jc, "^" + re.escape(j), is_midi=True, is_input=True)[:1]
        except Exception as e:
            log.debug(f"Begleitung Ziel {ziel}: {e}")
        return []

    # ---- für das Bild ----
    def bild(self):
        a = self.ana
        akk = a.get("akkord")
        return {
            "an": self.st["an"], "stil": self.st["stil"], "stil_text": STIL_TEXT[self.st["stil"]], "rollen": self.rollen(),
            "wechsel": self.st["wechsel"], "fest": self.st["harmonie_fest"], "fenster": self.st["fenster"],
            "grundton": None if a.get("grundton") is None else notenname(a["grundton"]) + (" Dur" if a["modus"] == "dur" else " Moll"),
            "leiter": [notenname(x) for x in a.get("leiter") or []],
            "akkord": None if not akk else notenname(akk["grund"]),
            "bpm": a.get("bpm"), "sicher": a.get("sicher", 0.0), "dichte": a.get("dichte", 0.0),
            "pause": a.get("pause"), "akzente": a.get("akzente"), "n": a.get("n", 0),
            "antwort": self.letzte_antwort, "zeiten": list(self.zeiten)[-int(self.st["fenster"]):],
        }


_EINE = {}


def holen(bridge, settings):
    """Die eine Begleitung (lazy) – hängt sich an bridge.begleitung."""
    b = _EINE.get("b")
    if b is None:
        b = _EINE["b"] = Begleitung(bridge, settings)
        bridge.begleitung = b
    return b


def schon_benutzt():
    return os.path.exists(DATEI)
