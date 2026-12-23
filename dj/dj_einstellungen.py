# -*- coding: utf-8 -*-
"""
DJ-Pult: Einstellungen (☰ → ⚙ Einstellungen) – eine flache, blätterbare Liste mit Überschriften.

Eine Quelle für alles: diese Liste. Das DJ-Menü zeichnet sie, dj-einrichten.py überträgt die Mixxx-Werte beim Start
in mixxx.cfg (mixxx_anwenden), die Zuordnung bleibt in den ZynSimple-Einstellungen (zynsimple.json, Schlüssel dj_…).

Jede Zeile: (schluessel, gruppe, text, erklaerung, werte, wann, ziel)
  werte  – Liste (wert, anzeige); antippen/SEL = nächster Wert, ◀ ▶ = zurück/weiter
  wann   – "sofort" (wirkt gleich) oder "neustart" (beim nächsten Laden des DJ-Pults – im Menü „↻ Übernehmen“)
  ziel   – None (nur zynsimple.json), ("mixxx", Abschnitt, Schlüssel) oder ("datei", pfad, feld)
Zeilen mit werte=None sind Sprünge auf eine Detail-Seite (wann = Seitenname).
Die Mixxx-Schlüssel stammen aus dem Quelltext von Mixxx 2.6 (DlgPrefDeck, keydetectionsettings.h, AutoDJProcessor,
replaygainsettings.cpp).
"""
import os
import sys

_HIER = os.path.dirname(os.path.abspath(__file__))
if _HIER not in sys.path:
    sys.path.append(_HIER)          # auch wenn das Mischpult dieses Modul per Dateipfad lädt (hinten anhängen: verdrängt nichts)
import sicher_schreiben as sicher  # noqa: E402   gemeinsame Dateien atomar, mit .bak und Sperre

ZS_EINST = os.environ.get("ZS_EINST", "/zynthian/zynthian-my-data/zynsimple/zynsimple.json")
DATEN = os.environ.get("ZS_DJ_DATEN", "/zynthian/zynthian-my-data/dj")
MIXXX_CFG = os.path.join(DATEN, ".mixxx", "mixxx.cfg")
UEBERGANG = os.path.join(DATEN, "uebergang.json")
OFFEN = "/run/zynsimple-dj-einstellungen-offen"      # Änderungen, die erst beim Neuladen wirken

AN_AUS = [(True, "an"), (False, "aus")]

# Lautstärke angleichen (Mixxx-ReplayGain 2 = EBU R128): Mixxx misst jeden Titel und bringt ihn auf −18 LUFS;
# „InitialReplayGainBoost“ (ganze dB) hebt alle angeglichenen Titel gemeinsam an. +4 dB → −14 LUFS – der übliche
# Streaming-Pegel: laute Clubtitel (−6 … −9 LUFS) werden 5–8 dB leiser und haben danach mit Spitzen um −5 dBFS
# Luft für zwei Decks im Übergang; leise Ambient-Titel (≈ −20 LUFS) kommen 6 dB hoch – was dann noch über 0 dBFS
# ginge, fängt der Pegel-Schutz ab. leiser/normal/lauter = 2 / 4 / 6 dB (−16 / −14 / −12 LUFS).
ZIELPEGEL_NORMAL = 4

ZEILEN = [
    # --- Ansicht
    ("dj_ansicht", "Ansicht", "Bildschirm", "Pult: große Decks · Liste: schmale Decks, mehr Titel",
     [("pult", "Pult"), ("liste", "Liste")], "sofort", None),
    ("dj_mx_tonart", "Ansicht", "Tonart schreiben als", "wie die Tonart in der Titelliste und an den Decks steht",
     [("Lancelot", "Camelot (8A)"), ("Lancelot/Traditional", "Camelot + Noten"), ("Traditional", "Noten (Am)"),
      ("OpenKey", "Open Key (8m)")], "neustart", ("mixxx", "[Key]", "KeyNotation")),
    ("dj_mx_zeit", "Ansicht", "Zeit an den Decks", "Restzeit wie am CDJ oder schon gespielte Zeit",
     [("1", "Restzeit"), ("0", "gespielt"), ("2", "beides")], "neustart", ("mixxx", "[Controls]", "PositionDisplay")),
    ("dj_ende_warnung", "Ansicht", "Lied-Ende im Menü rot blinken", "so lange vor dem Ende blinkt der Balken des Decks oben im ☰-Menü",
     [(0, "aus"), (10, "10 s"), (20, "20 s"), (30, "30 s"), (45, "45 s"), (60, "60 s")], "sofort", None),
    # --- Tempo und Tonart
    ("dj_mx_tempo", "Tempo & Tonart", "Tempo-Bereich", "wie weit der Tempo-Regler reicht – klein = feiner",
     [("6", "± 6 %"), ("8", "± 8 %"), ("10", "± 10 %"), ("16", "± 16 %"), ("24", "± 24 %"), ("50", "± 50 %")],
     "neustart", ("mixxx", "[Controls]", "RateRangePercent")),
    ("dj_keylock", "Tempo & Tonart", "Tonhöhe halten (Keylock)",
     "Tempo ändern, ohne dass der Titel höher oder tiefer klingt – beide Decks", AN_AUS, "sofort", None),
    ("dj_mx_keylock_art", "Tempo & Tonart", "Keylock hält …", "die Original-Tonart oder die Tonart beim Einschalten",
     [("0", "Original-Tonart"), ("1", "aktuelle Tonart")], "neustart", ("mixxx", "[Controls]", "keylockMode")),
    ("dj_quantize", "Tempo & Tonart", "Auf den Takt einrasten (Quantize)",
     "Loops, Cues und Sprünge landen genau auf dem Schlag – beide Decks", AN_AUS, "sofort", None),
    # --- Titel laden
    ("dj_mx_ladestelle", "Titel laden", "Neuer Titel startet bei …", "wo ein frisch geladener Titel steht",
     [("0", "Cue-Punkt"), ("1", "ganz am Anfang"), ("2", "erstem Ton"), ("3", "Intro-Anfang")],
     "neustart", ("mixxx", "[Controls]", "CueRecall")),
    ("dj_mx_laden_laufend", "Titel laden", "In ein laufendes Deck laden",
     "Schutz für den Auftritt: ein spielendes Deck lässt sich nicht aus Versehen ersetzen",
     [("0", "nie"), ("2", "ja, Deck hält an"), ("1", "ja, spielt weiter")], "neustart",
     ("mixxx", "[Controls]", "LoadWhenDeckPlaying")),
    # --- Mischen
    ("dj_uebergang", "Mischen", "Übergang auf MIXER", "so viele Takte blendet MIXER zum anderen Deck über",
     [(4, "4 Takte"), (8, "8 Takte"), (16, "16 Takte"), (32, "32 Takte")], "sofort", ("datei", UEBERGANG, "takte")),
    ("dj_ueb_start", "Mischen", "Übergang beginnt …", "Eins = Takt liegt auf Takt · Phrase = immer nach 4 Takten (bis zu 8 s warten)",
     [("sofort", "sofort"), ("eins", "auf der Eins"), ("phrase", "auf der Phrase")], "sofort", None),
    ("dj_mx_autodj_art", "Mischen", "Auto-DJ blendet …", "wie Auto-DJ von Titel zu Titel wechselt",
     [("0", "über Intro/Outro"), ("2", "ganze Titel"), ("3", "ohne Stille")], "neustart",
     ("mixxx", "[Auto DJ]", "TransitionMode")),
    ("dj_mx_autodj_zeit", "Mischen", "Auto-DJ Überblendzeit", "Sekunden für den Wechsel (bei „ganze Titel“/„ohne Stille“)",
     [("5", "5 s"), ("10", "10 s"), ("15", "15 s"), ("20", "20 s"), ("30", "30 s")], "neustart",
     ("mixxx", "[Auto DJ]", "Transition")),
    # --- Ton
    ("dj_lautstaerke", "Ton", "Lautstärke beim Start", "Zynthian-Ausgang · im DJ-Pult: Regler 2",
     [(40, "40 %"), (60, "60 %"), (80, "80 %"), (100, "100 %"), (125, "125 %"), (150, "150 %")], "neustart", None),
    ("dj_lautheit", "Ton", "Lautstärke angleichen", "leise und laute Titel spielen gleich laut (ReplayGain, EBU R128)",
     [("1", "an"), ("0", "aus")], "sofort", ("mixxx", "[ReplayGain]", "ReplayGainEnabled")),
    ("dj_zielpegel", "Ton", "Zielpegel", "wie laut angeglichene Titel spielen: −16 · −14 · −12 LUFS",
     [(str(ZIELPEGEL_NORMAL - 2), "leiser"), (str(ZIELPEGEL_NORMAL), "normal"), (str(ZIELPEGEL_NORMAL + 2), "lauter")],
     "sofort", ("mixxx", "[ReplayGain]", "InitialReplayGainBoost")),
    ("dj_limiter", "Ton", "Pegel-Schutz (Limiter)", "fängt Spitzen am Hauptausgang bei −1 dBFS ab (nicht in der Aufnahme)",
     AN_AUS, "neustart", None),
    ("dj_schutz", "Ton", "Übersteuerungs-Schutz", "übersteuert der Ausgang, nimmt das Pult selbst etwas zurück",
     AN_AUS, "neustart", None),
    ("dj_handpan_fx", "Ton", "Handpan-Eingang", "Zynthian-Eingänge 1+2 im Mix, mit Handpan-Reglern · aus spart Rechenzeit",
     AN_AUS, "neustart", None),
    ("dj_auto_rec", "Ton", "Set automatisch aufnehmen", "jedes DJ-Set als Datei (USB-Stick oder Zynthian)",
     AN_AUS, "neustart", None),
    # --- Bibliothek
    ("ordner", "Bibliothek", "📁 Ordner: Interpret ▸ Album ▸ Titel", "die Titel als Ordner – auch mit ALT + ZS3 oder 📁 oben rechts",
     None, "ordner", None),
    ("doppelte", "Bibliothek", "Doppelte Titel finden und löschen", "gleiche Dateien, Einträge ohne Datei, Titel mit Stem-Fassung",
     None, "doppelte", None),
    ("dj_analyse", "Bibliothek", "Titel im Hintergrund analysieren", "Tempo, Tonart und Lautheit ermitteln, wenn Mixxx aus ist",
     AN_AUS, "sofort", None),
    ("dj_stems", "Bibliothek", "Stems im Hintergrund erzeugen", "Spuren trennen (Gesang, Melodie, Bass, Drums)",
     AN_AUS, "sofort", None),
    # --- Bedienung
    ("hotkeys", "Bedienung", "Hotkeys", "eigene Tasten-Kombinationen", None, "hotkeys", None),
    ("pads", "Bedienung", "Pad-Effekte", "F1–F4 · drei Seiten", None, "pads", None),
    ("tasten", "Bedienung", "Tasten tauschen", "Funktion auf eine andere Taste legen", None, "tasten", None),
    ("hilfe", "Bedienung", "So geht's", "Tasten und Regler auf einen Blick", None, "hilfe", None),
]

# Standardwerte, wenn noch nichts eingestellt ist (Mixxx-Werte: was Mixxx ohne Eintrag nimmt)
STANDARD = {"dj_ansicht": "pult", "dj_ende_warnung": 30, "dj_keylock": False, "dj_quantize": False, "dj_lautstaerke": 100, "dj_schutz": True,
            "dj_handpan_fx": False, "dj_lautheit": "1", "dj_zielpegel": str(ZIELPEGEL_NORMAL),
            "dj_limiter": True, "dj_auto_rec": False, "dj_analyse": True, "dj_stems": True, "dj_uebergang": 8, "dj_ueb_start": "eins",
            "dj_mx_tonart": "Traditional", "dj_mx_zeit": "1", "dj_mx_tempo": "8", "dj_mx_keylock_art": "0",
            "dj_mx_ladestelle": "0", "dj_mx_laden_laufend": "0", "dj_mx_autodj_art": "0", "dj_mx_autodj_zeit": "10"}


def zeile(schluessel):
    for z in ZEILEN:
        if z[0] == schluessel:
            return z
    raise KeyError(schluessel)


def _einst():
    d = sicher.json_lesen(ZS_EINST, {})              # halb geschriebene Datei → letzte gute Fassung
    return d if isinstance(d, dict) else {}


def _mixxx_cfg():
    """mixxx.cfg lesen: {Abschnitt: {Schlüssel: Wert}}"""
    erg, ab = {}, None
    try:
        with open(MIXXX_CFG, encoding="utf-8", errors="replace") as f:
            for z in f:
                z = z.rstrip("\n")
                if z.startswith("[") and z.endswith("]"):
                    ab = erg.setdefault(z, {})
                elif ab is not None and " " in z:
                    k, v = z.split(" ", 1)
                    ab[k] = v
    except OSError:
        pass
    return erg


def wert(schluessel, einst=None, cfg=None):
    """Aktueller Wert einer Zeile: eigene Einstellung → sonst, was Mixxx gerade hat → sonst Standard."""
    z = zeile(schluessel)
    s = _einst() if einst is None else einst
    ziel = z[6]
    if schluessel in s and not (ziel and ziel[0] == "datei"):     # Datei-Werte ändert auch das Pult selbst → Datei gilt
        return s[schluessel]
    if ziel and ziel[0] == "mixxx":
        v = (cfg if cfg is not None else _mixxx_cfg()).get(ziel[1], {}).get(ziel[2])
        if v is not None and any(str(w) == v for w, _ in z[4]):
            return v
    if ziel and ziel[0] == "datei":
        try:
            v = sicher.json_lesen(ziel[1], {}).get(ziel[2])
            if any(w == v for w, _ in z[4]):
                return v
        except Exception:
            pass
    return STANDARD.get(schluessel)


def anzeige(schluessel, einst=None, cfg=None):
    z = zeile(schluessel)
    v = wert(schluessel, einst, cfg)
    for w, a in z[4] or []:
        if w == v or str(w) == str(v):
            return a
    return str(v) if v is not None else "–"


def weiter(schluessel, schritt=1):
    """Nächsten (schritt=1) oder vorigen (-1) Wert setzen und speichern. Gibt (neuer Wert, wann) zurück."""
    z = zeile(schluessel)
    werte = [w for w, _ in z[4]]
    v = wert(schluessel)
    i = next((k for k, w in enumerate(werte) if w == v or str(w) == str(v)), 0 if schritt > 0 else 1)
    neu = werte[(i + schritt) % len(werte)]
    setzen(schluessel, neu)
    return neu, z[5]


def setzen(schluessel, neu):
    z = zeile(schluessel)

    def einst_aendern(s):                           # unter Sperre frisch gelesen – nichts vom Mischpult geht verloren
        s = dict(s) if isinstance(s, dict) else {}
        if not (z[6] and z[6][0] == "datei"):
            s[schluessel] = neu
        return s
    sicher.json_aendern(ZS_EINST, einst_aendern, {}, zeitgrenze=0.5, einrueckung=1)
    if z[6] and z[6][0] == "datei":                 # z. B. uebergang.json – dort liest das DJ-Pult

        def datei_aendern(d):
            d = dict(d) if isinstance(d, dict) else {}
            d[z[6][2]] = neu
            return d
        sicher.json_aendern(z[6][1], datei_aendern, {}, zeitgrenze=0.5, ascii=True)
    if z[5] == "neustart":
        try:
            with open(OFFEN, "a", encoding="utf-8") as f:
                f.write(schluessel + "\n")
        except OSError:
            pass


def offen():
    """Welche Änderungen warten auf „↻ Übernehmen“ (Neuladen des DJ-Pults)?"""
    try:
        with open(OFFEN, encoding="utf-8") as f:
            return sorted({z.strip() for z in f if z.strip()})
    except OSError:
        return []


def offen_erledigt():
    try:
        os.remove(OFFEN)
    except OSError:
        pass


def mixxx_anwenden(data, einst):
    """Für dj-einrichten.py: eigene Werte in mixxx.cfg übernehmen (nur, was wirklich eingestellt wurde)."""
    for z in ZEILEN:
        ziel = z[6]
        if ziel and ziel[0] == "mixxx" and z[0] in einst:
            if any(str(w) == str(einst[z[0]]) for w, _ in z[4]):
                data.setdefault(ziel[1], {})[ziel[2]] = str(einst[z[0]])
    offen_erledigt()


# Einmal für alle (auch bestehende Installationen, dj-einrichten.py mit Merkdatei): Lautstärke angleichen an.
# Schlüssel und Bedeutung wie in Mixxx 2.6 (src/preferences/replaygainsettings.cpp, dlgprefreplaygain.cpp):
LAUTHEIT_GRUNDWERTE = {
    "ReplayGainEnabled": "1",                       # angleichen an
    "InitialReplayGainBoost": str(ZIELPEGEL_NORMAL),  # Anhebung analysierter Titel in dB (−18 + 4 = −14 LUFS)
    "InitialDefaultBoost": "0",                     # Titel ohne Messung: unverändert (Mixxx ab Werk: −6 dB)
    "ReplayGainAnalyserEnabled": "1",               # Mixxx misst beim Laden ins Deck und in der Bibliotheks-Analyse
    "ReplayGainAnalyserVersion": "2",               # 2 = EBU R128 (libebur128), 1 = altes ReplayGain
    "ReplayGainReanalyze": "0",                     # vorhandene Messungen behalten
}


def lautheit_grundwerte(data, einst):
    """Grundwerte in [ReplayGain] eintragen – was der Nutzer im ☰ selbst gewählt hat, gewinnt danach (mixxx_anwenden)."""
    rg = data.setdefault("[ReplayGain]", {})
    for k, v in LAUTHEIT_GRUNDWERTE.items():
        rg[k] = v
    for schl in ("dj_lautheit", "dj_zielpegel"):
        if schl in einst:
            z = zeile(schl)
            if any(str(w) == str(einst[schl]) for w, _ in z[4]):
                rg[z[6][2]] = str(einst[schl])


def fuer_mixxx(einst):
    """Was das Mapping beim Start setzt (ZynV5Config)."""
    d = {k: bool(einst[s]) for k, s in (("keylock", "dj_keylock"), ("quantize", "dj_quantize")) if s in einst}
    d["uebergangStart"] = str(einst.get("dj_ueb_start") or STANDARD["dj_ueb_start"])
    try:
        d["ladenLaufend"] = str(wert("dj_mx_laden_laufend"))     # „nie“: dann hält das Mapping das Deck vorher selbst an
    except Exception:
        pass
    return d


def live_befehl(schluessel, neu):
    """CC 124 an Mixxx für Einstellungen, die sofort wirken: 0/1 Keylock, 2/3 Quantize, 4–7 Übergang 4/8/16/32 Takte,
    8/9 Lautstärke angleichen aus/an, 10–12 Übergang beginnt sofort/auf der Eins/auf der Phrase, 16–40 Zielpegel (ReplayGain-Anhebung = Wert − 28 dB)."""
    if schluessel == "dj_lautheit":
        return 9 if str(neu) == "1" else 8
    if schluessel == "dj_zielpegel":
        try:
            db = int(neu)
        except (TypeError, ValueError):
            return None
        return 28 + db if -12 <= db <= 12 else None
    if schluessel == "dj_keylock":
        return 1 if neu else 0
    if schluessel == "dj_quantize":
        return 3 if neu else 2
    if schluessel == "dj_uebergang" and neu in (4, 8, 16, 32):
        return 4 + (4, 8, 16, 32).index(neu)
    if schluessel == "dj_ueb_start" and neu in ("sofort", "eins", "phrase"):
        return 10 + ("sofort", "eins", "phrase").index(neu)
    return None
