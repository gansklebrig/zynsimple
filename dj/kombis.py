# -*- coding: utf-8 -*-
"""
Tasten-Kombinationen: eigene Hotkeys aus 1, 2 oder 3 Tasten – und Tasten halten + Drehregler drehen –
für jedes Programm (Mischpult, DJ-Pult, Barden Beats, Tekk-Maschine). Eingestellt wird in der
Zynthian-Zentrale (Tasten), gespeichert in /zynthian/zynthian-my-data/tasten-kombis.json:

    {"dj": [{"tasten": ["ALT", "PAD"], "aktion": "autodj"},
            {"tasten": ["REC", "DREH1"], "aktion": "lautA"}], "mischer": [...], ...}

Regeln (für alle Programme gleich):
- Die LETZTE Taste löst aus, die anderen hält man vorher (in beliebiger Reihenfolge). Endet die Kombination auf
  DREH1–DREH4, wirkt das Drehen dieses Reglers, solange die Tasten gehalten werden.
- Eine einzelne Taste kann ebenfalls eine andere Aktion bekommen.
- Tasten, die eine Kombination beginnen, warten kurz (bis 0,45 s oder bis zur nächsten Taste): Kommt keine
  Kombination, tun sie danach ganz normal das Übliche – nur eben einen Augenblick später. Alle anderen Tasten
  wirken sofort wie immer.
- BACK und STOP sind fest (Rückweg, System-Menü, Panik) und kommen in keiner Kombination vor.
- ALT und CTRL sind Ebenen-Tasten: sie wirken immer sofort und können nur als gehaltene Tasten vorkommen.
- „Halten“ (seit 8.3): ein Eintrag kann zusätzlich {"halten": 1.5} haben – dann löst die Kombination erst aus, wenn die
  letzte Taste so viele Sekunden (0,5–5) gehalten wird. Kürzer losgelassen tut sie, was sie ohne Halten tut (normale
  Kombination derselben Tasten, eigene Belegung der Taste oder ihre übliche Funktion). Dieselben Tasten können so
  zwei Aktionen tragen: antippen = A, halten = B. Bisher nur Mischpult und DJ-Pult (HALTEN_PROGRAMME).

Dieselbe Datei nutzen Barden Beats und die Tekk-Maschine (Kopie dieses Moduls, Vertrag siehe ANLEITUNG):
jedes Programm legt seine Aktionsliste als tasten-aktionen.json in den Programmordner, die Zentrale zeigt sie an.
"""
import json
import os
import sys
import time

_HIER = os.path.dirname(os.path.abspath(__file__))
if _HIER not in sys.path:
    sys.path.append(_HIER)          # auch wenn das Mischpult dieses Modul per Dateipfad lädt (hinten anhängen: verdrängt nichts)
import sicher_schreiben as sicher  # noqa: E402   gemeinsame Dateien atomar, mit .bak und Sperre

DATEI = os.environ.get("ZS_KOMBIS", "/zynthian/zynthian-my-data/tasten-kombis.json")
WARTEN = 0.45
MAX_TASTEN = 3
HALTEN_MIN, HALTEN_MAX = 0.5, 5.0
HALTEN_PROGRAMME = ("mischer", "dj")      # nur diese kennen „Taste x Sekunden halten“ (die Kopien in Tekk/Barden noch nicht)

FEST = ("BACK", "STOP")
EBENE = ("ALT", "CTRL")          # wirken immer sofort, nur als gehaltene Taste
DREH = ("DREH1", "DREH2", "DREH3", "DREH4")
TASTEN = ["MENU", "MIXER", "CTRL", "ZS3", "ALT", "TEMPO", "PAD", "F1", "REC", "PLAY", "F2",
          "UP", "SEL", "F3", "LEFT", "DOWN", "RIGHT", "F4"]
# Schalter-Nummer (wie im DJ-Helfer: Zynthian-Index − 3) → Taste
NUMMER = {1: "MENU", 2: "MIXER", 3: "CTRL", 4: "ZS3", 5: "ALT", 6: "TEMPO", 7: "PAD", 8: "F1", 9: "REC", 10: "STOP",
          11: "PLAY", 12: "F2", 13: "BACK", 14: "UP", 15: "SEL", 16: "F3", 17: "LEFT", 18: "DOWN", 19: "RIGHT", 20: "F4"}

PROGRAMME = {"mischer": "Mischpult", "dj": "DJ-Pult", "barden": "Barden Beats", "tekk": "Tekk-Maschine"}

# Wo die anderen Programme ihre Aktionsliste ablegen
FREMDE_KATALOGE = {
    "barden": "/zynthian/zynthian-my-data/imres/seite/zynthian/tasten-aktionen.json",
    "tekk": "/zynthian/zynthian-my-data/tekk-maschine/tasten-aktionen.json",
}


def _a(id_, name, gruppe, art="tipp"):
    return {"id": id_, "name": name, "gruppe": gruppe, "art": art}


# ---------------------------------------------------------------------------------------------------------
# Aktionen – art: tipp (einmal), halten (solange gedrückt), drehen (nur mit DREH1–4 als letzter „Taste“)
# ---------------------------------------------------------------------------------------------------------
KATALOG = {
    "mischer": [
        _a("panik", "Panik (Hall, Echos, Töne aus)", "Allgemein"),
        _a("tap", "Tempo tippen", "Allgemein"),
        _a("aufnahme", "Aufnahme an/aus (5 s halten)", "Allgemein"),
        _a("auftritt", "Auftritts-Modus an/aus", "Allgemein"),
        _a("kanal_links", "Kanal links", "Kanal"), _a("kanal_rechts", "Kanal rechts", "Kanal"),
        _a("stumm", "Kanal stumm an/aus", "Kanal"), _a("solo", "Kanal solo an/aus", "Kanal"),
        _a("preset_vor", "Klang weiter", "Kanal"), _a("preset_zurueck", "Klang zurück", "Kanal"),
        _a("fx1", "Effekt 1 an/aus", "Effekte"), _a("fx2", "Effekt 2 an/aus", "Effekte"),
        _a("fx3", "Effekt 3 an/aus", "Effekte"), _a("fx4", "Effekt 4 an/aus", "Effekte"),
        _a("freeze", "❄ Freeze, solange gedrückt", "Effekte", "halten"),
        _a("freeze_um", "❄ Freeze an/aus", "Effekte"),
        _a("echowurf", "↯ Echo-Wurf, solange gedrückt", "Effekte", "halten"),
        _a("tiefe_hoch", "Tiefe hoch", "Effekte"), _a("tiefe_runter", "Tiefe runter", "Effekte"),
        _a("szene1", "Szene 1 laden", "Szenen"), _a("szene2", "Szene 2 laden", "Szenen"),
        _a("szene3", "Szene 3 laden", "Szenen"), _a("szene4", "Szene 4 laden", "Szenen"),
        _a("szene1_sp", "Szene 1 speichern", "Szenen"), _a("szene2_sp", "Szene 2 speichern", "Szenen"),
        _a("szene3_sp", "Szene 3 speichern", "Szenen"), _a("szene4_sp", "Szene 4 speichern", "Szenen"),
        _a("szene_zurueck", "Szene rückgängig", "Szenen"),
        _a("effekte", "Ansicht: alle Effekte", "Ansicht"), _a("apps", "Übersicht ⇄ Apps", "Ansicht"),
        _a("menue", "Menü ⋯", "Ansicht"), _a("klangteppich", "Klangteppich (Hintergrundklänge)", "Ansicht"),
        _a("klang_wuerfeln", "Klangteppich: würfeln", "Ansicht"), _a("klang_an", "Klangteppich an/aus", "Ansicht"),
        _a("gesang", "Gesang (Mikro)", "Gesang"), _a("gesang_an", "Gesang an/aus", "Gesang"),
        _a("gesang_tune", "Autotune an/aus", "Gesang"), _a("gesang_harmonie", "Harmonie an/aus", "Gesang"),
        _a("gesang_trocken", "Gesang: nur Stimme", "Gesang"), _a("gesang_vorlage", "Gesang: nächste Vorlage", "Gesang"),
        _a("prog_dj", "Programm: DJ-Pult", "Programme"), _a("prog_barden", "Programm: Barden Beats", "Programme"),
        _a("prog_bardhero", "Programm: Bard Hero", "Programme"), _a("prog_tekk", "Programm: Tekk-Maschine", "Programme"),
        _a("d_laut", "Lautstärke des Kanals", "Drehregler", "drehen"),
        _a("d_summe", "Lautstärke der Summe", "Drehregler", "drehen"),
        _a("d_tiefe", "Tiefe (Effekt-Anteil) des Kanals", "Drehregler", "drehen"),
        _a("d_kanal", "Kanal wählen", "Drehregler", "drehen"),
        _a("d_preset", "Klang blättern", "Drehregler", "drehen"),
        _a("d_tempo", "Tempo (BPM)", "Drehregler", "drehen"),
        _a("d_gesang_tune", "Autotune-Stärke (Gesang)", "Drehregler", "drehen"),
        _a("d_gesang_hoehe", "Stimme höher/tiefer (Gesang)", "Drehregler", "drehen"),
    ],
    "dj": [
        _a("playA", "Deck A ▶ / ❚❚", "Decks"), _a("playB", "Deck B ▶ / ❚❚", "Decks"),
        _a("cueA", "Deck A an den Anfang (Cue)", "Decks"), _a("cueB", "Deck B an den Anfang (Cue)", "Decks"),
        _a("syncA", "Deck A Sync", "Decks"), _a("syncB", "Deck B Sync", "Decks"),
        _a("tap", "Tempo tippen", "Decks"),
        _a("tonA", "Deck A: Tonart zur Handpan ⇄ original", "Decks"), _a("tonB", "Deck B: Tonart zur Handpan ⇄ original", "Decks"),
        _a("ladenA", "Titel in Deck A", "Titel"), _a("ladenB", "Titel in Deck B", "Titel"),
        _a("laden", "Titel ins freie Deck", "Titel"),
        _a("hoch", "Titel hoch", "Titel"), _a("runter", "Titel runter", "Titel"),
        _a("hoch10", "10 Titel hoch", "Titel"), _a("runter10", "10 Titel runter", "Titel"),
        _a("sterne_plus", "★ +1", "Titel"), _a("sterne_minus", "★ −1", "Titel"),
        _a("liste", "Titelliste groß / klein", "Titel"),
        _a("ordner", "📁 Ordner: Interpret ▸ Album ▸ Titel", "Titel"),
        _a("naechster", "🎯 Passt als Nächstes", "Titel"),
        _a("uebergang", "Übergang zum anderen Deck", "Mischen"),
        _a("autodj", "Auto-DJ an/aus", "Mischen"),
        _a("vorhoeren", "Vorhören (Kopfhörer) umschalten", "Mischen"),
        _a("bassA", "Bass weg Deck A", "Mischen"), _a("bassB", "Bass weg Deck B", "Mischen"),
        _a("loop4", "Loop 4 Schläge", "Loops"), _a("loop8", "Loop 8 Schläge", "Loops"),
        _a("loop16", "Loop 16 Schläge", "Loops"), _a("loop_aus", "Loop aus", "Loops"),
        _a("echo", "Echo an/aus", "Effekte"), _a("hall", "Hall an/aus", "Effekte"),
        _a("padseite", "Pad-Seite weiter", "Effekte"),
        _a("stemA1", "Deck A Drums stumm/an", "Spuren"), _a("stemA2", "Deck A Bass stumm/an", "Spuren"),
        _a("stemA3", "Deck A Melodie stumm/an", "Spuren"), _a("stemA4", "Deck A Gesang stumm/an", "Spuren"),
        _a("stemB1", "Deck B Drums stumm/an", "Spuren"), _a("stemB2", "Deck B Bass stumm/an", "Spuren"),
        _a("stemB3", "Deck B Melodie stumm/an", "Spuren"), _a("stemB4", "Deck B Gesang stumm/an", "Spuren"),
        _a("ebene_vor", "Regler-Ebene vor", "Ansicht"), _a("ebene_zurueck", "Regler-Ebene zurück", "Ansicht"),
        _a("handpan", "Handpan im Mix an/aus", "Handpan"), _a("durchsage", "Durchsage (Talkover) an/aus", "Handpan"),
        _a("aufnahme", "Set aufnehmen an/aus (5 s halten)", "Allgemein"),
        _a("panik", "Panik: Effekte, Filter, Loops aus", "Allgemein"),
        _a("normal", "↺ Alles auf normal", "Allgemein"),
        _a("d_lautA", "Lautstärke Deck A", "Drehregler", "drehen"),
        _a("d_lautB", "Lautstärke Deck B", "Drehregler", "drehen"),
        _a("d_filterA", "Filter Deck A", "Drehregler", "drehen"),
        _a("d_filterB", "Filter Deck B", "Drehregler", "drehen"),
        _a("d_tempoA", "Tempo Deck A", "Drehregler", "drehen"),
        _a("d_tempoB", "Tempo Deck B", "Drehregler", "drehen"),
        _a("d_tonA", "Tonart Deck A (Halbtöne)", "Drehregler", "drehen"),
        _a("d_tonB", "Tonart Deck B (Halbtöne)", "Drehregler", "drehen"),
        _a("d_ueber", "Überblenden (Crossfader)", "Drehregler", "drehen"),
        _a("d_summe", "Gesamtlautstärke", "Drehregler", "drehen"),
        _a("d_kopf", "Kopfhörer-Lautstärke", "Drehregler", "drehen"),
        _a("d_liste", "Titelliste blättern", "Drehregler", "drehen"),
        _a("d_echo", "Echo-Stärke", "Drehregler", "drehen"),
        _a("d_hall", "Hall-Stärke", "Drehregler", "drehen"),
    ],
}


def _pad_aktionen():
    """Jeder Pad-Effekt als Aktion „solange gedrückt“ (Liste aus pads.py)."""
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("zs_pads", os.path.join(os.path.dirname(os.path.abspath(__file__)), "pads.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return [_a("pad:" + k, "Pad: " + n, "Pad-Effekte", "halten") for k, n, _ in m.EFFEKTE if k]
    except Exception:
        return []


KATALOG["dj"] += _pad_aktionen()


def dj_ids():
    """Reihenfolge = Nummer, die der DJ-Helfer an Mixxx schickt (CC 119/120/122, Wert = Nummer)."""
    return [a["id"] for a in KATALOG["dj"]]


def katalog(programm):
    if programm in KATALOG:
        return KATALOG[programm]
    pfad = FREMDE_KATALOGE.get(programm)
    try:
        with open(pfad, encoding="utf-8") as f:
            d = json.load(f)
        return [_a(str(x["id"]), str(x.get("name", x["id"])), str(x.get("gruppe", "")), str(x.get("art", "tipp")))
                for x in d if isinstance(x, dict) and x.get("id")]
    except Exception:
        return []


# ---------------------------------------------------------------------------------------------------------
# Datei
# ---------------------------------------------------------------------------------------------------------
_cache = {"mt": None, "d": {}, "t": 0.0}


def alle():
    if time.monotonic() - _cache["t"] < 1.0 and _cache["mt"] is not None:
        return _cache["d"]
    _cache["t"] = time.monotonic()
    try:
        mt = os.path.getmtime(DATEI)
    except OSError:
        _cache.update(mt=None, d={})
        return {}
    if mt != _cache["mt"]:
        d = sicher.json_lesen(DATEI, {})              # halb geschrieben/kaputt → letzte gute Fassung (.bak)
        _cache.update(mt=mt, d=d if isinstance(d, dict) else {})
    return _cache["d"]


def gueltig(eintrag, ids=None):
    """Ist eine Kombination erlaubt? Gibt einen Fehlertext zurück oder None."""
    try:
        t = list(eintrag["tasten"])
        a = str(eintrag["aktion"])
    except Exception:
        return "unvollständig"
    if isinstance(eintrag["tasten"], str) or not all(isinstance(x, str) for x in t):
        return "Tasten müssen Namen sein"             # (eine Liste in der Liste ließ sonst die Prüfung selbst scheitern)
    if not 1 <= len(t) <= MAX_TASTEN:
        return f"1 bis {MAX_TASTEN} Tasten"
    if len(set(t)) != len(t):
        return "eine Taste doppelt"
    for x in t[:-1]:
        if x not in TASTEN:
            return f"{x} kann man hier nicht halten"
    letzte = t[-1]
    if letzte in FEST or (letzte not in TASTEN and letzte not in DREH):
        return f"{letzte} ist fest belegt"
    if letzte in EBENE:
        return f"{letzte} ist eine Ebenen-Taste – nur zum Halten (an den Anfang)"
    if ids is not None and a not in ids:
        return "unbekannte Aktion"
    if "halten" in eintrag and eintrag["halten"] not in (None, 0):
        try:
            h = float(eintrag["halten"])
        except (TypeError, ValueError):
            return "Haltezeit ist keine Zahl"
        if not HALTEN_MIN <= h <= HALTEN_MAX:
            return f"Haltezeit {HALTEN_MIN:g}–{HALTEN_MAX:g} s".replace(".", ",")
        if letzte in DREH:
            return "Halten geht nicht mit einem Drehregler"
    return None


def haltezeit(eintrag):
    """Sekunden, die die letzte Taste gehalten werden muss (0 = sofort / normal)."""
    try:
        h = float(eintrag.get("halten") or 0)
    except (TypeError, ValueError, AttributeError):
        return 0.0
    return round(min(HALTEN_MAX, max(HALTEN_MIN, h)), 1) if h > 0 else 0.0


def _eintrag(tasten, aktion, halten=0.0):
    e = {"tasten": list(tasten), "aktion": str(aktion)}
    if halten:
        e["halten"] = halten
    return e


def _schluessel(e):
    """Gleiche Tasten mit und ohne Halten sind zwei verschiedene Plätze."""
    t = e["tasten"]
    return (frozenset(t[:-1]), t[-1], haltezeit(e) > 0)


def laden(programm):
    """Die gültigen Kombinationen eines Programms."""
    erg = []
    liste = alle().get(programm)
    if not isinstance(liste, list):                   # Datei mit falschem Inhalt (Zahl, Text …): wie „keine Hotkeys“ –
        liste = []                                    # sonst scheiterte im Mischer JEDER Tastendruck und jede Reglerdrehung
    for e in liste:
        if isinstance(e, dict) and gueltig(e) is None:
            erg.append(_eintrag(e["tasten"], e["aktion"], haltezeit(e)))
    return erg


def speichern(programm, liste):
    """Liste prüfen und speichern; gibt (gespeichert, fehler) zurück. Spätere Doppelte ersetzen frühere."""
    ids = {a["id"]: a for a in katalog(programm)}
    sauber, fehler, schluessel = [], [], {}
    for e in liste if isinstance(liste, list) else []:
        f = gueltig(e, ids if ids else None)
        if f:
            fehler.append({"eintrag": e, "fehler": f})
            continue
        t = list(e["tasten"])
        art = (ids.get(e["aktion"]) or {}).get("art", "tipp")
        if (art == "drehen") != (t[-1] in DREH):
            fehler.append({"eintrag": e, "fehler": "Regler-Aktionen gehören auf einen Drehregler (und umgekehrt)"})
            continue
        h = haltezeit(e)
        if h and programm not in HALTEN_PROGRAMME:
            fehler.append({"eintrag": e, "fehler": f"{PROGRAMME.get(programm, programm)} kennt „Halten“ noch nicht"})
            continue
        k = _schluessel(e)
        if k in schluessel:
            sauber[schluessel[k]] = None
        schluessel[k] = len(sauber)
        sauber.append(_eintrag(t, e["aktion"], h))
    sauber = [s for s in sauber if s]

    def aendern(d):                                   # unter Sperre: frisch gelesen, nur dieses Programm ersetzt
        d = dict(d) if isinstance(d, dict) else {}
        d[programm] = sauber
        return d
    sicher.json_aendern(DATEI, aendern, {}, einrueckung=1)
    _cache.update(mt=None, t=0.0)
    return sauber, fehler


# ---------------------------------------------------------------------------------------------------------
# Erkennen
# ---------------------------------------------------------------------------------------------------------
class _Gehalten:
    __slots__ = ("name", "zustand", "aktion", "seit", "benutzt", "einzel", "kandidat", "lang")

    def __init__(self, name, zustand, seit, aktion=None, einzel=None, kandidat=None, lang=None):
        self.name, self.zustand, self.seit, self.aktion = name, zustand, seit, aktion
        self.einzel, self.kandidat, self.benutzt = einzel, kandidat, False
        self.lang = lang                              # (aktion, sekunden): löst aus, wenn so lange gehalten


class Erkenner:
    """Bekommt Tasten (druck) und Drehregler (drehen) und sagt, was passieren soll – als Liste von Ereignissen:

        ("taste", name, True/False)        normal weitergeben (gedrückt / losgelassen)
        ("benutzt", name)                  die gehaltene Taste war Teil einer Kombination: beim Loslassen kein „Antippen“
        ("aktion", id, True/False)         eigene Aktion an / aus (aus nur wichtig für „halten“)
        ("drehen", id, schritte)           Regler-Aktion
        ("regler", nr, schritte)           Drehregler normal weitergeben (nr 1–4)

    tick() regelmäßig aufrufen (alle ~20 ms): gibt wartende Tasten nach 0,45 s frei.
    """

    def __init__(self, programm, kombis=None, sofort=EBENE):
        self.programm = programm
        self._fest = kombis
        self.sofort = set(sofort)
        self.gehalten = []
        self._quelle = None
        self._baue()

    # --- Kombinationen vorbereiten
    def _baue(self):
        liste = self._fest if self._fest is not None else laden(self.programm)
        if liste is self._quelle and self._quelle is not None:
            return
        self._quelle = liste
        self.einzeln, self.mehr, self.anfaenge, self.lang = {}, {}, [], {}
        for e in liste:
            t = e["tasten"]
            h = haltezeit(e)
            if h:
                if t[-1] not in self.sofort and t[-1] not in DREH:
                    self.lang[(frozenset(t[:-1]), t[-1])] = (e["aktion"], h)
                continue
            if len(t) == 1:
                if t[0] not in self.sofort:
                    self.einzeln[t[0]] = e["aktion"]
            else:
                self.mehr[(frozenset(t[:-1]), t[-1])] = e["aktion"]
                self.anfaenge.append(frozenset(t[:-1]))

    def aktiv(self):
        self._baue()
        return bool(self.einzeln or self.mehr or self.lang)

    def _namen(self):
        return frozenset(g.name for g in self.gehalten)

    def _finde(self, name):
        for g in self.gehalten:
            if g.name == name:
                return g
        return None

    def _ist_anfang(self, menge):
        return any(menge <= a for a in self.anfaenge)

    def _verbrauchen(self, ausser=None):
        """Alle gehaltenen Tasten gehören zur ausgelösten Kombination."""
        ev = []
        for g in self.gehalten:
            if g is ausser:
                continue
            if g.zustand == "wartet":
                g.zustand = "still"
            elif g.zustand in ("durch", "aktion") and not g.benutzt:
                g.benutzt = True
                if g.zustand == "durch":
                    ev.append(("benutzt", g.name))
        return ev

    def _freigeben(self, g):
        if g.zustand != "wartet":
            return []
        if g.einzel:
            g.zustand, g.aktion = "aktion", g.einzel
            return [("aktion", g.einzel, True)]
        g.zustand = "durch"
        return [("taste", g.name, True)]

    def _alle_freigeben(self):
        ev = []
        for g in self.gehalten:
            ev += self._freigeben(g)
        return ev

    def druck(self, name, an, jetzt=None):
        jetzt = time.monotonic() if jetzt is None else jetzt
        self._baue()
        if name in FEST or not (self.einzeln or self.mehr or self.lang):
            if an:
                ev = self._alle_freigeben()
                return ev + [("taste", name, True)]
            g = self._finde(name)
            if g:
                self.gehalten.remove(g)
            return [("taste", name, False)]
        if an:
            if self._finde(name):
                return []
            vorher = self._namen()
            treffer = self.mehr.get((vorher, name)) if vorher else None
            neu = vorher | {name}
            anfang = name not in self.sofort and self._ist_anfang(neu)
            if name in self.sofort:
                # Ebenen-Tasten wirken immer sofort
                ev = self._alle_freigeben()
                self.gehalten.append(_Gehalten(name, "durch", jetzt))
                return ev + [("taste", name, True)]
            lang = self.lang.get((vorher, name))
            if lang:
                # Erst beim Loslassen (zu kurz → das Übliche) oder nach der Haltezeit (→ lange Aktion) entscheiden
                self.gehalten.append(_Gehalten(name, "wartet", jetzt, einzel=None if vorher else self.einzeln.get(name),
                                               kandidat=treffer, lang=lang))
                return []
            if treffer and not anfang:
                ev = self._verbrauchen()
                self.gehalten.append(_Gehalten(name, "aktion", jetzt, aktion=treffer))
                return ev + [("aktion", treffer, True)]
            if anfang:
                self.gehalten.append(_Gehalten(name, "wartet", jetzt, einzel=None if vorher else self.einzeln.get(name),
                                               kandidat=treffer))
                return []
            ev = self._alle_freigeben()
            einz = self.einzeln.get(name) if not vorher else None
            if einz:
                self.gehalten.append(_Gehalten(name, "aktion", jetzt, aktion=einz))
                return ev + [("aktion", einz, True)]
            self.gehalten.append(_Gehalten(name, "durch", jetzt))
            return ev + [("taste", name, True)]
        # losgelassen
        g = self._finde(name)
        if g is None:
            return [("taste", name, False)]
        if g.zustand == "wartet":
            if g.kandidat:
                ev = self._verbrauchen(ausser=g)
                self.gehalten.remove(g)
                return ev + [("aktion", g.kandidat, True), ("aktion", g.kandidat, False)]
            ev = []
            for h in self.gehalten:
                if h is g:
                    break
                ev += self._freigeben(h)
            self.gehalten.remove(g)
            if g.einzel:
                return ev + [("aktion", g.einzel, True), ("aktion", g.einzel, False)]
            return ev + [("taste", name, True), ("taste", name, False)]
        self.gehalten.remove(g)
        if g.zustand == "durch":
            return [("taste", name, False)]
        if g.zustand == "aktion":
            return [("aktion", g.aktion, False)]
        return []                                     # still: war Teil einer Kombination

    def drehen(self, nr, schritte, jetzt=None):
        """Drehregler nr (1–4). Mit gehaltenen Tasten ggf. eine eigene Regler-Aktion."""
        self._baue()
        vorher = self._namen()
        if vorher:
            akt = self.mehr.get((vorher, f"DREH{nr}"))
            if akt:
                return self._verbrauchen() + [("drehen", akt, schritte)]
            return self._alle_freigeben() + [("regler", nr, schritte)]
        return [("regler", nr, schritte)]

    def tick(self, jetzt=None):
        jetzt = time.monotonic() if jetzt is None else jetzt
        ev = []
        for i, g in enumerate(list(self.gehalten)):
            if g.zustand != "wartet":
                continue
            if any(h.zustand == "wartet" for h in self.gehalten[i + 1:]):
                continue                              # eine spätere Taste wartet noch: sie entscheidet (auch für diese)
            if g.lang:
                if jetzt - g.seit >= g.lang[1]:       # lange genug gehalten → die Halte-Aktion
                    ev += self._verbrauchen(ausser=g)
                    g.zustand, g.aktion = "aktion", g.lang[0]
                    ev.append(("aktion", g.lang[0], True))
                continue
            if jetzt - g.seit < WARTEN:
                continue
            if g.kandidat:                            # Kombination steht, wird aber weiter gehalten → als „halten“
                ev += self._verbrauchen(ausser=g)
                g.zustand, g.aktion = "aktion", g.kandidat
                ev.append(("aktion", g.kandidat, True))
                continue
            for h in self.gehalten:                   # ältere zuerst
                ev += self._freigeben(h)
                if h is g:
                    break
        return ev

    def wartet(self):
        return any(g.zustand == "wartet" for g in self.gehalten)

    def los(self):
        """Alles loslassen (z. B. wenn ein Menü aufgeht)."""
        self.gehalten = []


# ---------------------------------------------------------------------------------------------------------
# Am Gerät belegen: Funktion wählen, dann die Tasten einfach drücken (Lerner) – gleiche Bedienung überall
# ---------------------------------------------------------------------------------------------------------
LERNEN = "/run/zynsimple-kombi-lernen"        # solange es die Datei gibt, schickt der DJ-Helfer rohe Tasten ans Menü

SYMBOL = {"Allgemein": "⚑", "Kanal": "▤", "Effekte": "✦", "Szenen": "▣", "Ansicht": "▦", "Programme": "⇄",
          "Drehregler": "◔", "Decks": "▶", "Titel": "♫", "Mischen": "⇋", "Loops": "⟲", "Spuren": "≡",
          "Handpan": "◎", "Pad-Effekte": "◉"}

# Was ohne eigene Belegung schon auf den Tasten liegt (nur zur Anzeige „Standard: …“)
STANDARD = {
    "mischer": {"panik": "STOP", "tap": "METRONOM", "kanal_links": "◀", "kanal_rechts": "▶", "fx1": "F1", "fx2": "F2",
                "fx3": "F3", "fx4": "F4", "freeze_um": "REC antippen", "aufnahme": "ADMIN + REC 5 s halten", "echowurf": "PLAY",
                "tiefe_hoch": "▲", "tiefe_runter": "▼", "szene1": "ALT + F1", "szene2": "ALT + F2", "szene3": "ALT + F3",
                "szene4": "ALT + F4", "effekte": "MIXER", "apps": "CTRL", "menue": "MENU",
                "klangteppich": "ZS3"},
    "dj": {"playA": "PLAY", "playB": "ALT + PLAY", "tap": "METRONOM", "syncA": "ALT + METRONOM", "ladenA": "◀",
           "ladenB": "▶", "laden": "SEL", "hoch": "▲", "runter": "▼", "sterne_plus": "ALT + ▲", "sterne_minus": "ALT + ▼",
           "liste": "ZS3", "ordner": "ALT + ZS3", "naechster": "ALT + SEL", "uebergang": "MIXER", "autodj": "ALT + PAD kurz", "vorhoeren": "CTRL kurz", "padseite": "PAD kurz",
           "ebene_vor": "ALT + MIXER", "aufnahme": "ADMIN + REC 5 s halten", "panik": "STOP"},
}


def belegung(programm, aktion):
    """Alle eigenen Belegungen einer Aktion (Liste von Tastenlisten)."""
    return [e["tasten"] for e in laden(programm) if e["aktion"] == aktion]


def belegung_text(programm, aktion):
    """Die eigene Belegung als Text („ALT + PLAY 1,5 s halten“) oder "" wenn keine."""
    for e in laden(programm):
        if e["aktion"] == aktion:
            return beschreiben(e["tasten"], haltezeit(e))
    return ""


def setzen(programm, aktion, tasten, halten=0.0):
    """Aktion auf diese Tasten legen (eine Aktion hat höchstens eine eigene Belegung).
    Gibt (vorher, ersetzt) zurück: vorher = alte Liste zum Rückgängigmachen, ersetzt = Aktion, die dort lag."""
    vorher = laden(programm)
    neu_e = _eintrag(tasten, aktion, haltezeit({"halten": halten}))
    key = _schluessel(neu_e)
    ersetzt = None
    neu = []
    for e in vorher:
        if e["aktion"] == aktion:
            continue
        if _schluessel(e) == key:
            ersetzt = e["aktion"]
            continue
        neu.append(e)
    neu.append(neu_e)
    speichern(programm, neu)
    return vorher, ersetzt


def entfernen(programm, aktion):
    vorher = laden(programm)
    speichern(programm, [e for e in vorher if e["aktion"] != aktion])
    return vorher


def name_von(programm, aktion):
    for a in katalog(programm):
        if a["id"] == aktion:
            return a["name"]
    return aktion


class Lerner:
    """Nimmt auf, was gedrückt wird: bis zu drei Tasten (die zuletzt gedrückte löst später aus) – oder Tasten halten
    und einen Drehregler drehen. fertig ist dann die Tastenliste, fehler ein Text."""

    def __init__(self, drehen=False):
        self.drehen_erwartet = drehen
        self.reihe, self.gehalten = [], set()
        self.fertig, self.fehler = None, None

    def druck(self, name, an):
        if self.fertig or name in FEST:
            return
        if an:
            if name not in TASTEN:
                return
            self.gehalten.add(name)
            if name not in self.reihe:
                self.reihe.append(name)
            return
        self.gehalten.discard(name)
        if not self.gehalten and self.reihe:
            self._ende(list(self.reihe))

    def regler(self, nr):
        if self.fertig or not self.gehalten:
            if not self.gehalten and not self.fertig:
                self.fehler = "Erst Tasten halten, dann den Regler drehen"
            return
        self._ende([t for t in self.reihe if t in self.gehalten] + [f"DREH{nr}"])

    def _ende(self, t):
        # Ebenen-Tasten (ALT, CTRL) können nur gehalten werden → nach vorn
        t = [x for x in t if x in EBENE] + [x for x in t if x not in EBENE]
        if self.drehen_erwartet and t[-1] not in DREH:
            self.fehler = "Diese Funktion braucht einen Drehregler: Tasten halten und dabei drehen"
            self.reihe, self.gehalten = [], set()
            return
        if not self.drehen_erwartet and t[-1] in DREH:
            self.fehler = "Diese Funktion ist zum Drücken – ohne Drehregler"
            self.reihe, self.gehalten = [], set()
            return
        f = gueltig({"tasten": t, "aktion": "x"})
        if f:
            self.fehler = f
            self.reihe, self.gehalten = [], set()
            return
        self.fehler = None
        self.fertig = t


def beschreiben(tasten, halten=0.0):
    anz = {"UP": "▲", "DOWN": "▼", "LEFT": "◀", "RIGHT": "▶", "TEMPO": "METRONOM",
           "DREH1": "Regler 1", "DREH2": "Regler 2", "DREH3": "Regler 3", "DREH4": "Regler 4"}
    text = " + ".join(anz.get(t, t) for t in tasten)
    if halten:
        text += f" {halten:g} s halten".replace(".", ",")
    return text
