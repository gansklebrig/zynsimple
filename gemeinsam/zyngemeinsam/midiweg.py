# -*- coding: utf-8 -*-
"""
zyngemeinsam.midiweg – EIN MIDI-Weg für alle Programme: eine Datei, ein Bild, eine Einstellung.

Datei: /zynthian/zynthian-my-data/midi-weg.json (Umgebung ZG_MIDI_WEG). Alle Apps lesen sie; umgestellt wird nur über
die Funktionen hier (atomar, mit .bak, siehe einstellungen). Beim ersten Lesen werden die alten Speicher EINMAL übernommen
(midi.json der Bibliothek, zynsimple.json, Tekk-Maschine, Barden Beats, Bard Hero) – sie bleiben unangetastet liegen.

Inhalt
  quellen  Geräte, die MIDI schicken: Handpan, Keytar (beide DIN), TR-8S, BeatStep Pro, weitere USB-Geräte (erkannt)
           {"id", "name", "sub", "anschluss": "din" | "usb:<schlüssel>", "kanal": 0 = alle | 1–16, "erkennen": bool,
            "erkannt": bool}
           Kanal „erkennen“: der erste Ton des Geräts legt den Kanal fest (danach „Kanal 3 · erkannt“).
  ziele    wohin es geht: Streichfett (DIN-Ausgang), die App vorne, Zynthian
           {"id", "name", "sub", "anschluss": "din" | "app" | "zynthian" | "usb:…", "kanal": 0 = wie gekommen | 1–16}
  wege     Verbindungen {"von": quelle-id, "nach": ziel-id, "art": "thru" | "spielt_mit" | "takt", "an": bool,
                         "kanal_rein": 0 = alle | 1–16 (nur Thru)}
           thru        geht sofort weiter (Handpan → Streichfett), Kanal raus = Kanal des Ziels
           spielt_mit  die App vorne hört das Gerät (Keytar spielt eine Spur, Handpan gibt die Tonart)
           takt        die App folgt der Clock dieses Geräts
  takt     DIE Takt-Quelle, nur hier umstellbar (nie per Taste): {"modus": "extern" | "app" | "aus", "geraet": quelle-id}
             extern = TR-8S (oder das gewählte Gerät) gibt den Takt · app = die App vorne führt · aus
  midi_verteiler  der gemeinsame MIDI-Verteiler (Standard aus) – nur Einstellung, schalten: midi.verteiler_schalten()
  thru_stand      2 = Thru-Wege geprüft (ZynSimple 11.04). Ältere Dateien (1) konnten ein Thru „aus“ tragen, das der Nutzer
                  nie gewählt hat (Übernahme fremder App-Schalter, Dauertest) – beim ersten Lesen gehen sie EINMAL wieder an.
                  3 (ZynSimple 11.49): noch einmal – die Handpan soll auch an MIDI OUT (8.12.2026), und das Ziel heißt
                  jetzt ehrlich „MIDI OUT“ (THRU-Buchse ist fest mit IN verdrahtet, dort hing der Streichfett).

Thru ist immer an, außer der Nutzer schaltet es selbst aus (Linie im MIDI-Weg, Menüzeile). Die Übernahme schaltet es nie
aus, und während des Dauertests ändert niemand den MIDI-Weg (nur erkannte Kanäle und Geräte werden gemerkt).

Für Apps (alles nie blockierend, nur Datei lesen; Schreiben atomar, < 50 ms):
  lesen()                         → ganzes dict (Standard ergänzt, alte Speicher beim ersten Mal übernommen)
  beobachten(rueckruf, abstand)   ruft rueckruf(lesen()) in einem Hintergrund-Faden, sobald die Datei sich ändert
  stand_nr()                      ändert sich mit jeder Änderung der Datei (zum Abfragen ohne Faden)
  thru(quelle_anschluss, ziel_anschluss) → {"an", "kanal_rein", "kanal_raus"} – das, was eine App für ihr Thru braucht
  eingang_kanal(geraet_id)        → 0 (alle) oder 1–16 – auf welchem Kanal ein Gerät spielt
  hoert_mit(anschluss, kanal)     → hört die App vorne dieses Gerät (Weg „spielt_mit“ an)?
  takt()                          → {"modus", "geraet", "name", "text"} · takt_zustand() mit Wort und Farbe
  zeilen() / weiter(schluessel, ±1)  fertige Zeilen für ein flaches Menü
  bild_daten(app_name)            alles für eine gezeichnete Seite: Geräte links, Ziele rechts, Linien, Lämpchen
  aktivitaet(anschluss, daten)    MIDI gesehen (aus dem MIDI-Faden, nur Speicher) – Lämpchen und Selbsterkennung
  gesendet(ziel_anschluss, daten) MIDI an ein Ziel geschickt (Lämpchen rechts)
  takt_melden(anschluss, bpm)     Clock kommt (wer selbst zählt, statt jedes F8 an aktivitaet zu geben)
  aktivitaet_schreiben()          aus der Oberfläche alle ~1 s: Lämpchen für andere Programme, erkannte Kanäle speichern
  erkennen(geraet_id)             nächster Ton dieses Geräts legt seinen Kanal fest (Bühnen-Check: „schlag die Handpan an“)
  -- seit 2.4 (HAT_AUSWAHLBLATT) --
  kanal_auswahl(ref)              Auswahlblatt (Gerät/Ziel halten): Optionen „alle“ 1–16 „erkennen“ bzw. „wie gekommen“ 1–16,
                                  aktueller Wert, Zusatzzeilen (Eingang, anpinnen, verbergen); ref = „quelle:handpan“ / „ziel:…“
  kanal_setzen(ref, wert)         eine Option wählen · zusatz_setzen(ref, „eingang“|„anpinnen“|„verbergen“)
  sichtbar(q) / alle_zeigen()     Entschlacken: nur aktive Geräte im Bild (BeatStep nur, wenn er eben gesendet hat)
  eingaenge() / eingang_setzen()  Zuordnung: welcher Eingang (DIN / USB-Gerät) gehört zur Handpan, welcher zur Keytar
  takt_stellungen(app) / takt_wort(modus)  der große Takt-Schalter (TR-8S gibt den Takt · Zynthian gibt den Takt · aus)
"""
import json
import os
import threading
import time

from . import DATEN
from . import einstellungen as _e
from . import probe as _probe

PFAD = os.environ.get("ZG_MIDI_WEG") or (os.path.join(DATEN, "midi-weg.json") if os.environ.get("ZG_DATEN")
                                         else "/zynthian/zynthian-my-data/midi-weg.json")
AKTIV = os.environ.get("ZG_MIDI_AKTIV", "/tmp/zyngemeinsam-midiweg-aktiv.json")
ALT_MIDI_JSON = os.environ.get("ZG_MIDI_JSON", os.path.join(DATEN, "midi.json"))
ALT_ZS = os.environ.get("ZS_JSON", "/zynthian/zynthian-my-data/zynsimple/zynsimple.json")
ALT_TEKK = os.environ.get("ZG_ALT_TEKK", "/zynthian/zynthian-my-data/tekkmaschine/einstellungen.json")
ALT_BB = os.environ.get("ZG_ALT_BB", "/zynthian/zynthian-my-data/imres/optionen.json")
ALT_BH = os.environ.get("ZG_ALT_BH", "/zynthian/zynthian-my-data/bardhero/einstellungen.json")

ARTEN = ("thru", "spielt_mit", "takt")
HAT_AUSWAHLBLATT = True             # seit API 2.4: kanal_auswahl, kanal_setzen, zusatz_setzen, alle_zeigen, takt_stellungen
THRU_STAND = 3                      # siehe Kopf: ab 3 ist jedes „Thru aus“ eine Entscheidung des Nutzers
TAKT_VON_BB = {"slave": "extern", "master": "app", "aus": "aus"}     # Barden Beats „takt“ → Takt-Modus (umgekehrt zu TAKT_VON_MW dort)
TAKT_MODI = ("extern", "app", "aus")
TAKT_TEXT = {"extern": "von außen", "app": "die App führt", "aus": "aus"}
# Farben (Glut, ohne Blau) – dieselben wie zyngemeinsam.tasten.GLUT
FARBEN = {"gruen": (61, 214, 140), "gelb": (245, 217, 10), "rot": (229, 72, 77), "gold": (232, 176, 74),
          "glut": (242, 163, 58), "violett": (176, 74, 208), "matt": (166, 154, 138), "aus": (58, 46, 36),
          "orange": (255, 144, 0)}
LINIEN_FARBE = {"thru": "glut", "spielt_mit": "violett", "takt": "gelb"}
LEGENDE = [("thru", "geht weiter (Thru)"), ("spielt_mit", "spielt mit"), ("takt", "Takt")]
NOTEN = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "H"]
# Entschlacken (seit 2.4): was im Bild steht
ANZEIGEN = ("auto", "angepinnt", "verborgen")
BEATSTEP_S = 300                    # der BeatStep erscheint nur, wenn er in den letzten 5 Minuten gesendet hat (oder angepinnt ist)
STILL_S = 1800                      # USB-Gerät ohne Anschluss-Auskunft: nach 30 min ohne MIDI ausgeblendet
ROLLEN_GERAETE = ("handpan", "keytar")   # diesen Geräten ordnet man Eingang (DIN / USB-Gerät) und Kanal bewusst zu
KARTEN = os.environ.get("ZG_ASOUND_CARDS", "/proc/asound/cards")

STANDARD_QUELLEN = [
    {"id": "handpan", "name": "Handpan", "sub": "Neotone · DIN", "anschluss": "din", "kanal": 0, "erkennen": False},
    {"id": "keytar", "name": "Keytar", "sub": "selbstgebaut · DIN", "anschluss": "din", "kanal": 0, "erkennen": False},
    {"id": "beatstep", "name": "BeatStep Pro", "sub": "USB", "anschluss": "usb:arturia-beatstep-pro", "kanal": 0,
     "erkennen": False},
    {"id": "tr8s", "name": "TR-8S", "sub": "USB", "anschluss": "usb:tr-8s", "kanal": 0, "erkennen": False},
]
STANDARD_ZIELE = [
    # Ziel ist die OUT-Buchse. Die THRU-Buchse daneben ist fest mit IN verdrahtet und gibt immer alles weiter (8.12.2026:
    # der Streichfett hing an THRU – „Streichfett · DIN-Ausgang“ führte in die Irre). id bleibt „streichfett“ (Dateien).
    {"id": "streichfett", "name": "MIDI OUT", "sub": "OUT-Buchse · THRU gibt immer alles vom IN weiter", "anschluss": "din",
     "kanal": 0},
    {"id": "app", "name": "App vorne", "sub": "das Programm, das gerade spielt", "anschluss": "app", "kanal": 0},
    {"id": "zynthian", "name": "Zynthian", "sub": "Synths im Mischpult", "anschluss": "zynthian", "kanal": 0},
]
STANDARD_WEGE = [
    {"von": "handpan", "nach": "streichfett", "art": "thru", "an": True, "kanal_rein": 0},
    {"von": "handpan", "nach": "app", "art": "spielt_mit", "an": True},
    {"von": "keytar", "nach": "app", "art": "spielt_mit", "an": True},
    {"von": "beatstep", "nach": "app", "art": "spielt_mit", "an": False},
    {"von": "tr8s", "nach": "app", "art": "takt", "an": True},
]


def _kanal(k):
    try:
        k = int(k or 0)
    except (TypeError, ValueError):
        return 0
    return k if 1 <= k <= 16 else 0


def _kopie(x):
    return json.loads(json.dumps(x))


# ---------------------------------------------------------------------------------------------------------
# Übernahme der alten Speicher (einmalig)
# ---------------------------------------------------------------------------------------------------------
def _alt_lesen(pfad):
    d = _e.lesen(pfad, None)
    return d if isinstance(d, dict) else None


def _uebernehmen():
    """→ (dict, liste der Herkünfte). Reihenfolge: midi.json (gemeinsam, jüngste) > zynsimple.json > Tekk > Barden Beats.
    Bard Hero gibt nur den Keytar-Kanal. Nichts wird an den alten Dateien geändert."""
    d = {"version": 1, "quellen": _kopie(STANDARD_QUELLEN), "ziele": _kopie(STANDARD_ZIELE), "wege": _kopie(STANDARD_WEGE),
         "takt": {"modus": "extern", "geraet": "tr8s"}, "midi_verteiler": False, "eingang": {}, "regeln_extra": [],
         "thru_stand": THRU_STAND}
    herkunft = []
    thru = None                         # (an, rein, raus)
    takt_da = False                     # Takt-Modus schon aus einer jüngeren Quelle übernommen?
    mj, zs = _alt_lesen(ALT_MIDI_JSON), _alt_lesen(ALT_ZS)
    if mj is not None:
        thru = (bool(mj.get("din_thru", True)), _kanal(mj.get("thru_kanal_ein")), _kanal(mj.get("thru_kanal_aus")))
        d["midi_verteiler"] = bool(mj.get("midi_verteiler", False))
        if isinstance(mj.get("eingang"), dict):
            d["eingang"] = {str(k): _kanal(v) for k, v in mj["eingang"].items()}
        if isinstance(mj.get("thru_regeln"), list):
            d["regeln_extra"] = [r for r in mj["thru_regeln"] if isinstance(r, dict)]
        tq = mj.get("takt_quelle")
        if tq and tq != "auto":
            for q in d["quellen"]:
                if q["anschluss"] == tq:
                    d["takt"]["geraet"] = q["id"]
        herkunft.append("midi.json")
    if zs is not None:
        if thru is None and any(k in zs for k in ("din_thru", "thru_kanal_ein", "thru_kanal_aus")):
            thru = (bool(zs.get("din_thru", True)), _kanal(zs.get("thru_kanal_ein")), _kanal(zs.get("thru_kanal_aus")))
        t = zs.get("takt")
        if t not in ("senden", "folgen", "aus"):
            t = "senden" if zs.get("dj_clock", True) else "aus"
        d["takt"]["modus"] = {"senden": "app", "folgen": "extern", "aus": "aus"}[t]
        takt_da = True
        for wer in ("handpan", "keytar"):
            g, k = zs.get(wer + "_geraet"), zs.get(wer + "_kanal")
            if g and k is not None and ("ttymidi" in str(g).lower() or "din" in str(g).lower()):
                q = _quelle(d, wer)
                try:
                    q["kanal"], q["erkennen"], q["erkannt"] = int(k) + 1, False, True
                except (TypeError, ValueError):
                    pass
        herkunft.append("zynsimple.json")
    tk = _alt_lesen(ALT_TEKK)
    if tk is not None:
        if thru is None and any(k in tk for k in ("midi_thru", "thru_rein", "thru_raus")):
            thru = (bool(tk.get("midi_thru", True)), _kanal(tk.get("thru_rein")), _kanal(tk.get("thru_raus")))
        herkunft.append("Tekk-Maschine")
    bb = _alt_lesen(ALT_BB)
    if bb is not None:
        # Barden Beats (imres/optionen.json, imres-bruecke.py): Thru heißt „midiThru“, Takt „takt“ = aus | slave | master
        if thru is None and any(k in bb for k in ("midiThru", "thruKanalEin", "thruKanalAus")):
            thru = (bool(bb.get("midiThru", True)), _kanal(bb.get("thruKanalEin")), _kanal(bb.get("thruKanalAus")))
        if not takt_da and bb.get("takt") in TAKT_VON_BB:
            d["takt"]["modus"] = TAKT_VON_BB[bb["takt"]]
            takt_da = True
        herkunft.append("Barden Beats")
    bh = _alt_lesen(ALT_BH)
    if bh is not None:
        k = _kanal(bh.get("midi_kanal"))
        q = _quelle(d, "keytar")
        if k and q and not q.get("erkannt"):
            q["kanal"], q["erkennen"], q["erkannt"] = k, False, True
        herkunft.append("Bard Hero")
    if thru is not None:
        # Nur die Kanäle übernehmen – nie „aus“: die alten Schalter waren oft nur Spiegel oder fremde App-Schalter
        # (Barden Beats midiThru, Tekk midi_thru), und ein fehlender Schlüssel heißt sowieso „an“ (Standard seit 10.5).
        _an, rein, raus = thru
        w = _weg(d, "handpan", "streichfett", "thru")
        w["an"], w["kanal_rein"] = True, rein
        _ziel(d, "streichfett")["kanal"] = raus
    d["uebernommen"] = {"zeit": time.strftime("%Y-%m-%d %H:%M:%S"), "aus": herkunft}
    return d


# ---------------------------------------------------------------------------------------------------------
# Lesen und Speichern
# ---------------------------------------------------------------------------------------------------------
def _quelle(d, gid):
    return next((q for q in d.get("quellen", []) if q.get("id") == gid), None)


def _ziel(d, zid):
    return next((z for z in d.get("ziele", []) if z.get("id") == zid), None)


def _weg(d, von, nach, art):
    w = next((w for w in d.get("wege", []) if (w.get("von"), w.get("nach"), w.get("art")) == (von, nach, art)), None)
    if w is None:
        w = {"von": von, "nach": nach, "art": art, "an": False}
        if art == "thru":
            w["kanal_rein"] = 0
        d.setdefault("wege", []).append(w)
    return w


def _sauber(d):
    """Fehlendes ergänzen, Werte begrenzen – eine kaputte oder alte Datei wird nie zum Fehler."""
    if not isinstance(d, dict):
        d = {}
    try:
        stand = int(d.get("thru_stand", 1) or 1)
    except (TypeError, ValueError):
        stand = 1
    erg = {"version": 1, "midi_verteiler": bool(d.get("midi_verteiler", False)), "thru_stand": stand,
           "eingang": {str(k): _kanal(v) for k, v in (d.get("eingang") or {}).items()} if isinstance(d.get("eingang"), dict) else {},
           "regeln_extra": [r for r in d.get("regeln_extra", []) if isinstance(r, dict)] if isinstance(d.get("regeln_extra"), list) else []}
    qs = [q for q in d.get("quellen", []) if isinstance(q, dict) and q.get("id")] if isinstance(d.get("quellen"), list) else []
    if not qs:
        qs = _kopie(STANDARD_QUELLEN)
    erg["quellen"] = [{"id": str(q["id"]), "name": str(q.get("name") or q["id"]), "sub": str(q.get("sub", "")),
                       "anschluss": str(q.get("anschluss") or "din"), "kanal": _kanal(q.get("kanal")),
                       "erkennen": bool(q.get("erkennen", False)) and not _kanal(q.get("kanal")),
                       "erkannt": bool(q.get("erkannt", False)) and bool(_kanal(q.get("kanal"))),
                       "anzeige": q.get("anzeige") if q.get("anzeige") in ANZEIGEN else "auto"} for q in qs]
    zs = [z for z in d.get("ziele", []) if isinstance(z, dict) and z.get("id")] if isinstance(d.get("ziele"), list) else []
    if not zs:
        zs = _kopie(STANDARD_ZIELE)
    erg["ziele"] = [{"id": str(z["id"]), "name": str(z.get("name") or z["id"]), "sub": str(z.get("sub", "")),
                     "anschluss": str(z.get("anschluss") or z["id"]), "kanal": _kanal(z.get("kanal"))} for z in zs]
    ids_q, ids_z = {q["id"] for q in erg["quellen"]}, {z["id"] for z in erg["ziele"]}
    ws = d.get("wege") if isinstance(d.get("wege"), list) else _kopie(STANDARD_WEGE)
    erg["wege"] = []
    for w in ws:
        if not isinstance(w, dict) or w.get("von") not in ids_q or w.get("nach") not in ids_z or w.get("art") not in ARTEN:
            continue
        n = {"von": w["von"], "nach": w["nach"], "art": w["art"], "an": bool(w.get("an", True))}
        if w["art"] == "thru":
            n["kanal_rein"] = _kanal(w.get("kanal_rein"))
        erg["wege"].append(n)
    t = d.get("takt") if isinstance(d.get("takt"), dict) else {}
    erg["takt"] = {"modus": t.get("modus") if t.get("modus") in TAKT_MODI else "extern",
                   "geraet": t.get("geraet") if t.get("geraet") in ids_q else ("tr8s" if "tr8s" in ids_q else ""),
                   "durch": bool(t.get("durch", True))}
    a = d.get("ansicht") if isinstance(d.get("ansicht"), dict) else {}
    erg["ansicht"] = {"alle": bool(a.get("alle", False))}
    if isinstance(d.get("uebernommen"), dict):
        erg["uebernommen"] = d["uebernommen"]
    return erg


_cache = {"mtime": None, "daten": None}


def lesen():
    """→ der ganze MIDI-Weg (immer vollständig). Liest die Datei nur, wenn sie sich geändert hat. Fehlt sie, werden die
    alten Einstellungen EINMAL übernommen und gespeichert."""
    try:
        mt = os.path.getmtime(PFAD)
    except OSError:
        mt = None
    if mt is not None and mt == _cache["mtime"] and _cache["daten"] is not None:
        return _kopie(_cache["daten"])
    d = _e.lesen(PFAD, None) if mt is not None else None
    if isinstance(d, dict) and _sauber(d)["thru_stand"] < THRU_STAND:
        d = _thru_heilen(d)
        try:
            mt = os.path.getmtime(PFAD)
        except OSError:
            mt = None
    if not isinstance(d, dict):
        d = _sauber(_uebernehmen())
        try:
            _e.schreiben(PFAD, d)
            _alt_spiegeln({}, d, nur_midi_json=True)
            mt = os.path.getmtime(PFAD)
        except OSError:
            mt = None
    else:
        d = _sauber(d)
    _cache.update(mtime=mt, daten=d)
    return _kopie(d)


def _thru_heilen(roh):
    """Ältere Datei (thru_stand < 2): jeder Thru-Weg geht EINMAL wieder an (Standard), Kanäle bleiben. Ein „aus“ darin
    stammte meist nicht vom Nutzer (Übernahme fremder App-Schalter, Dauertest-Tasten). → neues dict (auch wenn das
    Schreiben scheitert – dann gilt es wenigstens im Speicher)."""
    vorher = _sauber(roh)
    neu = _sauber(roh)
    geheilt = [w for w in neu["wege"] if w["art"] == "thru" and not w["an"]]
    for w in geheilt:
        w["an"] = True
    neu["thru_stand"] = THRU_STAND
    z = _ziel(neu, "streichfett")
    if z is not None and z["name"] == "Streichfett" and z["sub"] in ("DIN-Ausgang", ""):   # alter Standardname → ehrlich
        z["name"], z["sub"] = STANDARD_ZIELE[0]["name"], STANDARD_ZIELE[0]["sub"]
    if not any(w["art"] == "thru" for w in neu["wege"]) and _quelle(neu, "handpan") and _ziel(neu, "streichfett"):
        _weg(neu, "handpan", "streichfett", "thru")["an"] = True
        neu = _sauber(neu)
    try:
        _e.schreiben(PFAD, neu)
        _alt_spiegeln(vorher, neu)
    except OSError:
        pass
    if geheilt:
        try:
            import logging
            logging.getLogger("zyngemeinsam").warning(
                "MIDI-Weg: Thru war aus, ohne dass es der Nutzer gewählt hat – wieder an: "
                + ", ".join(f"{w['von']} → {w['nach']}" for w in geheilt))
        except Exception:
            pass
    return neu


def stand_nr():
    try:
        return os.path.getmtime(PFAD)
    except OSError:
        return 0.0


def _dauertest():
    try:
        from . import auftritt
        return auftritt.dauertest_laeuft()
    except Exception:
        return False


def aendern(funktion, im_dauertest=False):
    """funktion(dict) ändert den MIDI-Weg (unter Sperre) → neuer Stand. Spiegelt die alten Schlüssel (siehe _alt_spiegeln).
    Während des Dauertests wird nichts geändert (er drückt wahllos Tasten in allen Programmen, und midi-weg.json gilt für
    alle) – außer im_dauertest=True (erkannte Kanäle, neue USB-Geräte)."""
    vorher = lesen()
    if not im_dauertest and _dauertest():
        return vorher

    def f(d):
        d = _sauber(d if isinstance(d, dict) else vorher)
        neu = funktion(d)
        return _sauber(neu if isinstance(neu, dict) else d)
    neu = _e.aendern(PFAD, f, vorgabe=lambda: _kopie(vorher), zeitgrenze=0.5)
    _cache.update(mtime=None, daten=None)
    _alt_spiegeln(vorher, neu)
    return neu


def _alt_spiegeln(vorher, neu, nur_midi_json=False):
    """Altbestand: midi.json bekommt immer die ganze alte Sicht (install.sh, Verteiler-Wache und ältere Bibliotheken
    lesen sie); zynsimple.json nur die Schlüssel, die sich wirklich geändert haben (DJ-Pult und Mischpult lesen sie dort)."""
    a_neu = alt_ansicht(neu)
    try:
        _e.schreiben(ALT_MIDI_JSON, a_neu, sichern=False)
    except OSError:
        pass
    if nur_midi_json or not os.path.exists(ALT_ZS):
        return
    a_alt = alt_ansicht(vorher) if vorher else {}
    spiegel = {k: a_neu[k] for k in ("din_thru", "thru_kanal_ein", "thru_kanal_aus") if a_alt.get(k) != a_neu[k]}
    if (vorher.get("takt") or {}).get("modus") != neu["takt"]["modus"]:
        spiegel["takt"] = {"app": "senden", "extern": "folgen", "aus": "aus"}[neu["takt"]["modus"]]
    if spiegel:
        try:
            _e.aendern(ALT_ZS, lambda d: (d if isinstance(d, dict) else {}) | spiegel, vorgabe=dict, zeitgrenze=0.5)
        except Exception:
            pass


# ---------------------------------------------------------------------------------------------------------
# Alte Sicht (für zyngemeinsam.kanaele, den Verteiler und die Apps, die noch die alten Namen nutzen)
# ---------------------------------------------------------------------------------------------------------
def _din_thru_wege(d):
    zid = {z["id"] for z in d["ziele"] if z["anschluss"] == "din"}
    qid = {q["id"] for q in d["quellen"] if q["anschluss"] == "din"}
    return [w for w in d["wege"] if w["art"] == "thru" and w["von"] in qid and w["nach"] in zid]


def _thru_ziel(d, anschluss="din"):
    return next((z for z in d["ziele"] if z["anschluss"] == anschluss), None)


def alt_ansicht(d=None):
    """→ {"midi_verteiler", "din_thru", "thru_kanal_ein", "thru_kanal_aus", "eingang", "thru_regeln", "takt_quelle"}"""
    d = _sauber(d) if d is not None else lesen()
    t = thru("din", "din", d)
    regeln = list(d.get("regeln_extra", []))
    qa = {q["id"]: q["anschluss"] for q in d["quellen"]}
    za = {z["id"]: z for z in d["ziele"]}
    for w in d["wege"]:
        if w["art"] != "thru" or not w["an"] or (qa.get(w["von"]) == "din" and za[w["nach"]]["anschluss"] == "din"):
            continue
        if za[w["nach"]]["anschluss"] in ("app",):
            continue
        regeln.append({"von": qa.get(w["von"]), "nach": za[w["nach"]]["anschluss"], "kanal_rein": w.get("kanal_rein", 0),
                       "kanal_raus": za[w["nach"]]["kanal"], "takt": False})
    durch = None                        # der Takt des Takt-Geräts geht am DIN-Ausgang weiter (eigener Schlüssel, damit
    if takt_durch(d):                   # ältere Leser ihn nicht für einen Noten-Weg halten)
        tq = _quelle(d, d["takt"]["geraet"]) if d["takt"]["modus"] == "extern" else None
        durch = {"von": tq["anschluss"] if tq and tq.get("anschluss") else "din", "nach": "din"}
    tg = _quelle(d, d["takt"]["geraet"])
    return {"midi_verteiler": d["midi_verteiler"], "din_thru": t["an"], "thru_kanal_ein": t["kanal_rein"],
            "thru_kanal_aus": t["kanal_raus"], "eingang": dict(d.get("eingang", {})), "thru_regeln": regeln,
            "takt_quelle": tg["anschluss"] if tg and d["takt"]["modus"] == "extern" else "auto", "takt_durch": durch}


def alt_setzen(**werte):
    """Alte Schlüssel (kanaele.speichern) in den MIDI-Weg übernehmen."""
    def f(d):
        wege = _din_thru_wege(d)
        if not wege and ("din_thru" in werte or "thru_kanal_ein" in werte):
            hp = next((q for q in d["quellen"] if q["anschluss"] == "din"), None)
            sf = _thru_ziel(d)
            if hp and sf:
                wege = [_weg(d, hp["id"], sf["id"], "thru")]
        if "din_thru" in werte:
            for w in wege:
                w["an"] = bool(werte["din_thru"])
        if "thru_kanal_ein" in werte:
            for w in wege:
                w["kanal_rein"] = _kanal(werte["thru_kanal_ein"])
        if "thru_kanal_aus" in werte:
            z = _thru_ziel(d)
            if z:
                z["kanal"] = _kanal(werte["thru_kanal_aus"])
        if "midi_verteiler" in werte:
            d["midi_verteiler"] = bool(werte["midi_verteiler"])
        if "eingang" in werte and isinstance(werte["eingang"], dict):
            d["eingang"] = {str(k): _kanal(v) for k, v in werte["eingang"].items()}
        if "thru_regeln" in werte and isinstance(werte["thru_regeln"], list):
            d["regeln_extra"] = [r for r in werte["thru_regeln"] if isinstance(r, dict)]
        if "takt_quelle" in werte:
            tq = werte["takt_quelle"]
            q = next((q for q in d["quellen"] if q["anschluss"] == tq), None)
            if q:
                d["takt"]["geraet"] = q["id"]
        return d
    return aendern(f)


# ---------------------------------------------------------------------------------------------------------
# Abfragen für Apps
# ---------------------------------------------------------------------------------------------------------
def thru(quelle_anschluss="din", ziel_anschluss="din", d=None):
    """→ {"an", "kanal_rein", "kanal_raus"} für das Thru einer App (z. B. DIN rein → DIN raus = Handpan → Streichfett).
    Mehrere Geräte am selben Anschluss: „alle Kanäle“ gewinnt, sonst der Kanal des ersten eingeschalteten Wegs."""
    d = d or lesen()
    qid = {q["id"] for q in d["quellen"] if q["anschluss"] == quelle_anschluss}
    zs = [z for z in d["ziele"] if z["anschluss"] == ziel_anschluss]
    zid = {z["id"] for z in zs}
    ws = [w for w in d["wege"] if w["art"] == "thru" and w["von"] in qid and w["nach"] in zid]
    an = [w for w in ws if w["an"]]
    rein = 0 if not an or any(not w.get("kanal_rein") for w in an) else an[0]["kanal_rein"]
    if not an and ws:
        rein = ws[0].get("kanal_rein", 0)
    return {"an": bool(an), "kanal_rein": rein, "kanal_raus": zs[0]["kanal"] if zs else 0}


def takt_durch(d=None):
    """Geht der Takt (Clock, Start, Stop, Weiter), der am MIDI IN ankommt, auch am MIDI OUT wieder hinaus – wie die
    Thru-Buchse eines Hardware-Geräts (seit 2.11)? Ja, solange „Takt durchreichen“ an ist und NICHT der Zynthian selbst
    den Takt gibt: dann trägt der Ausgang seine eigene Clock, und zwei Takte auf einer Leitung gäbe Durcheinander.
    Unabhängig vom Noten-Thru (das hat eigene Schalter und Kanal-Filter)."""
    d = d or lesen()
    return bool(d["takt"].get("durch", True)) and d["takt"]["modus"] != "app"


def eingang_kanal(geraet_id, d=None):
    q = _quelle(d or lesen(), geraet_id)
    return q["kanal"] if q else 0


def geraet_fuer(anschluss, kanal=None, d=None):
    """Welches Gerät ist das? (Anschluss + Kanal 1–16) → quelle-dict oder None.
    1. ein Gerät mit genau diesem Kanal · 2. sonst die Handpan, wenn sie an diesem Anschluss hängt (bei Mehrdeutigkeit –
    z. B. Handpan und Keytar beide am DIN – ist sie der Standard; die Keytar braucht ihren eigenen Kanal) ·
    3. sonst das einzige Gerät auf „alle“ · 4. sonst das einzige Gerät am Anschluss."""
    d = d or lesen()
    am = [q for q in d["quellen"] if q["anschluss"] == anschluss]
    if kanal:
        genau = [q for q in am if q["kanal"] == kanal]
        if genau:
            return genau[0]
    hp = next((q for q in am if q["id"] == "handpan"), None)
    if hp is not None and len(am) > 1:
        return hp
    offen = [q for q in am if not q["kanal"]]
    return offen[0] if len(offen) == 1 else (am[0] if len(am) == 1 else None)


def hoert_mit(anschluss, kanal=None, d=None):
    """Soll die App vorne MIDI von diesem Anschluss/Kanal hören (Weg „spielt_mit“ an)? Unbekanntes Gerät = ja."""
    d = d or lesen()
    q = geraet_fuer(anschluss, kanal, d)
    if q is None:
        return True
    ws = [w for w in d["wege"] if w["von"] == q["id"] and w["art"] == "spielt_mit" and _ziel(d, w["nach"])["anschluss"] == "app"]
    return not ws or any(w["an"] for w in ws)


def takt(d=None):
    """→ {"modus": extern|app|aus, "geraet": id, "name": „TR-8S“, "anschluss", "text": „TR-8S gibt den Takt“}"""
    d = d or lesen()
    t = d["takt"]
    q = _quelle(d, t["geraet"]) or {}
    name = q.get("name", "extern")
    text = {"extern": f"{name} gibt den Takt", "app": "die App führt (schickt Takt)", "aus": "kein Takt"}[t["modus"]]
    return {"modus": t["modus"], "geraet": t["geraet"], "name": name, "anschluss": q.get("anschluss", ""), "text": text}


def takt_setzen(modus=None, geraet=None):
    """Takt-Quelle umstellen – NUR aus der Seite „MIDI-Weg“ oder dem Bühnen-Check (nie per Taste)."""
    def f(d):
        if modus in TAKT_MODI:
            d["takt"]["modus"] = modus
        if geraet and _quelle(d, geraet):
            d["takt"]["geraet"] = geraet
        return d
    return aendern(f)


def takt_wort(modus, d=None, name=None):
    """Der Wert der Takt-Quelle in Worten – überall derselbe (Schalter, Menüzeile, Einstellungen):
    „TR-8S gibt den Takt“ · „Zynthian gibt den Takt“ · „aus“."""
    if modus == "extern":
        if name is None:
            name = takt(d)["name"]
        return f"{name} gibt den Takt"
    return "Zynthian gibt den Takt" if modus == "app" else "aus"


def takt_stellungen(app_name="App", d=None, akt=None):
    """Der große Takt-Schalter (drei Stellungen) für jede Seite „MIDI-Weg“ →
    [{"modus", "text", "unter", "an": bool, "farbe", "rgb", "schluessel": "takt:<modus>"}]. Antippen = takt_setzen(modus)."""
    d = d or lesen()
    t = takt(d)
    tz = takt_zustand(d=d, akt=akt)
    erg = []
    for modus in TAKT_MODI:
        an = t["modus"] == modus
        if modus == "extern":
            unter = "Zynthian folgt der Clock (DIN-In/USB)"
            if an:
                unter = (f"Takt kommt · {tz.get('bpm', 0):.0f} BPM" if tz.get("bpm") else "Takt kommt") if tz["gut"] \
                    else "kein Takt! Kabel und TR-8S prüfen"
            farbe = tz["farbe"] if an else "matt"
        elif modus == "app":
            unter = "Master · schickt Clock an DIN-Out"
            farbe = "gold" if an else "matt"
        else:
            unter = "niemand schickt Takt"
            farbe = "matt"
        erg.append({"modus": modus, "text": takt_wort(modus, d, t["name"]), "unter": unter, "an": an, "farbe": farbe,
                    "rgb": FARBEN.get(farbe, FARBEN["matt"]), "schluessel": "takt:" + modus})
    return erg


# ---------------------------------------------------------------------------------------------------------
# Kanal-Auswahlblatt, Entschlacken, Zuordnung Handpan/Keytar (seit 2.4)
# ---------------------------------------------------------------------------------------------------------
def _ref(ref):
    """„quelle:handpan“, „quelle:handpan:kanal“, „ziel:streichfett“ oder nur „handpan“ → ("quelle"|"ziel", id)"""
    teile = str(ref or "").split(":")
    if teile[0] in ("quelle", "ziel") and len(teile) >= 2:
        return teile[0], teile[1]
    return ("quelle", teile[0]) if teile[0] else (None, None)


def usb_angeschlossen(pfad=None):
    """→ {anschluss: Name} der USB-Geräte, die gerade stecken (aus /proc/asound/cards – nur eine Datei lesen, kein
    Unterprozess), oder None, wenn das nicht lesbar ist (dann gilt „weiß nicht“)."""
    try:
        with open(pfad or KARTEN, encoding="utf-8", errors="replace") as f:
            zeilen_ = f.read().splitlines()
    except OSError:
        return None
    from .midi_alsa import schluessel
    erg = {}
    for z in zeilen_:
        if "]: " not in z:
            continue
        rest = z.split("]: ", 1)[1]
        art, _, name = rest.partition(" - ")
        if "usb" not in art.lower() or not name.strip():
            continue
        erg["usb:" + schluessel(name.strip())] = name.strip()
    return erg


def _passt(a, b):
    return a == b or (a.startswith("usb:") and b.startswith("usb:") and (a.startswith(b) or b.startswith(a)))


def _zuletzt(akt, anschluss):
    a = akt["quellen"].get(anschluss) or {}
    return max(float(a.get("zuletzt") or 0), float(a.get("noten") or 0), float(a.get("clock") or 0))


def sichtbar(q, d=None, akt=None, jetzt=None, angeschlossen=None, alle=None):
    """Steht dieses Gerät im Bild? → (ja, grund). Angepinnt = immer, verborgen = nie (außer „alle Geräte zeigen“).
    Sonst: BeatStep nur, wenn er in den letzten BEATSTEP_S gesendet hat · DIN-Geräte (Handpan, Keytar) immer (ob ein
    DIN-Kabel steckt, sieht man nicht) · das Takt-Gerät, solange es den Takt gibt · USB-Geräte, wenn sie stecken oder
    eben gesendet haben · ein erkanntes USB-Gerät, dessen Eingang Handpan oder Keytar übernommen hat, nie doppelt."""
    d = d or lesen()
    akt = akt or _aktiv_alle()
    jetzt = time.time() if jetzt is None else jetzt
    alle = d["ansicht"]["alle"] if alle is None else alle
    if alle:
        return True, "alle Geräte"
    anz = q.get("anzeige", "auto")
    if anz == "verborgen":
        return False, "verborgen"
    if anz == "angepinnt":
        return True, "angepinnt"
    zl = _zuletzt(akt, q["anschluss"])
    if q["id"] == "beatstep":
        return (jetzt - zl < BEATSTEP_S), "BeatStep: nur wenn er eben gesendet hat"
    if q["id"] not in ROLLEN_GERAETE and any(r["anschluss"] == q["anschluss"] for r in d["quellen"] if r["id"] in ROLLEN_GERAETE):
        return False, "gehört zu " + next(r["name"] for r in d["quellen"] if r["id"] in ROLLEN_GERAETE and r["anschluss"] == q["anschluss"])
    if q["anschluss"] == "din" or q["id"] in ROLLEN_GERAETE:
        return True, "Grundgerät"
    if d["takt"]["modus"] == "extern" and d["takt"]["geraet"] == q["id"]:
        return True, "gibt den Takt"
    if jetzt - zl < STILL_S:
        return True, "hat eben gesendet"
    if angeschlossen is None:
        angeschlossen = usb_angeschlossen()
    if angeschlossen is not None and any(_passt(q["anschluss"], a) for a in angeschlossen):
        return True, "angeschlossen"
    return False, "nicht angeschlossen oder lange still"


def eingaenge(d=None, angeschlossen=None):
    """Wählbare Eingänge für Handpan/Keytar → [(anschluss, text)]: DIN und jedes bekannte oder steckende USB-Gerät."""
    d = d or lesen()
    if angeschlossen is None:
        angeschlossen = usb_angeschlossen() or {}
    erg = [("din", "DIN")]
    # feste Reihenfolge (damit antippen der Reihe nach durchgeht): DIN · bekannte USB-Geräte · steckende · Rest
    for q in d["quellen"]:
        a = q["anschluss"]
        if q["id"] not in ROLLEN_GERAETE and a.startswith("usb:") and not any(_passt(a, e[0]) for e in erg):
            erg.append((a, "USB: " + q["name"]))
    for a, name in sorted(angeschlossen.items()):
        if not any(_passt(a, e[0]) for e in erg):
            erg.append((a, "USB: " + name))
    for q in d["quellen"]:
        a = q["anschluss"]
        if q["id"] in ROLLEN_GERAETE and a.startswith("usb:") and not any(_passt(a, e[0]) for e in erg):
            erg.append((a, "USB: " + a[4:]))
    return erg


def eingang_text(anschluss, d=None, angeschlossen=None):
    for a, t in eingaenge(d, angeschlossen):
        if _passt(anschluss, a):
            return t
    return "USB: " + anschluss[4:] if anschluss.startswith("usb:") else anschluss


def kanal_auswahl(geraet_oder_ziel, d=None, angeschlossen=None):
    """Alles für das Auswahlblatt (Gerät oder Ziel halten) →
    {"ref", "art": "quelle"|"ziel", "id", "name", "titel", "wert", "optionen": [{"wert", "text"}],
     "zusatz": [{"schluessel", "text", "wert", "an"}]}
    Optionen: Gerät = „alle“, 1–16, „erkennen“ (-1) · Ziel = „wie gekommen“, 1–16. „wert“ = die aktuelle Option.
    Zusatz (nur Geräte): Eingang (Handpan/Keytar: DIN oder ein USB-Gerät) · anpinnen · verbergen."""
    d = d or lesen()
    art, gid = _ref(geraet_oder_ziel)
    if art == "ziel":
        z = _ziel(d, gid)
        if z is None:
            raise KeyError(geraet_oder_ziel)
        opt = [{"wert": 0, "text": "wie gekommen"}] + [{"wert": k, "text": str(k)} for k in range(1, 17)]
        return {"ref": f"ziel:{gid}", "art": "ziel", "id": gid, "name": z["name"], "titel": f"{z['name']} · Kanal raus",
                "wert": z["kanal"], "optionen": opt, "zusatz": []}
    q = _quelle(d, gid)
    if q is None:
        raise KeyError(geraet_oder_ziel)
    opt = [{"wert": 0, "text": "alle"}] + [{"wert": k, "text": str(k)} for k in range(1, 17)] + [{"wert": -1, "text": "erkennen"}]
    wert = -1 if q.get("erkennen") and not q["kanal"] else q["kanal"]
    zusatz = []
    if gid in ROLLEN_GERAETE:
        zusatz.append({"schluessel": "eingang", "text": "Eingang", "wert": eingang_text(q["anschluss"], d, angeschlossen),
                       "an": True})
    zusatz.append({"schluessel": "anpinnen", "text": "anpinnen", "wert": "angepinnt" if q["anzeige"] == "angepinnt" else "",
                   "an": q["anzeige"] == "angepinnt"})
    zusatz.append({"schluessel": "verbergen", "text": "verbergen", "wert": "verborgen" if q["anzeige"] == "verborgen" else "",
                   "an": q["anzeige"] == "verborgen"})
    return {"ref": f"quelle:{gid}", "art": "quelle", "id": gid, "name": q["name"], "titel": f"{q['name']} · Kanal",
            "wert": wert, "optionen": opt, "zusatz": zusatz}


def kanal_setzen(geraet_oder_ziel, wert):
    """Kanal aus dem Auswahlblatt setzen (Gerät: 0 = alle, 1–16, -1 = erkennen · Ziel: 0 = wie gekommen, 1–16)
    → Text des neuen Werts. Speichert sofort; eine bewusste Wahl wirft die Selbsterkennung nie mehr um."""
    art, gid = _ref(geraet_oder_ziel)
    try:
        wert = int(wert)
    except (TypeError, ValueError):
        raise ValueError("Kanal")
    if not -1 <= wert <= 16 or (art == "ziel" and wert < 0):
        raise ValueError("Kanal")

    def f(d):
        if art == "ziel":
            z = _ziel(d, gid)
            if z is None:
                raise KeyError(geraet_oder_ziel)
            z["kanal"] = wert
            return d
        q = _quelle(d, gid)
        if q is None:
            raise KeyError(geraet_oder_ziel)
        q["kanal"], q["erkennen"], q["erkannt"] = max(0, wert), wert == -1, False
        return d
    _akt["erkennen"].pop(gid, None)
    if art == "quelle" and wert == -1:
        _akt["erkennen"][gid] = time.time()
    d = aendern(f)
    if art == "ziel":
        z = _ziel(d, gid)
        return "wie gekommen" if not z["kanal"] else f"Kanal {z['kanal']}"
    return kanal_text_quelle(_quelle(d, gid))


def anzeige_setzen(geraet, anzeige):
    """Gerät anpinnen / verbergen / automatisch („auto“, „angepinnt“, „verborgen“) → neue Anzeige."""
    _, gid = _ref(geraet)
    if anzeige not in ANZEIGEN:
        raise ValueError(anzeige)

    def f(d):
        q = _quelle(d, gid)
        if q is None:
            raise KeyError(geraet)
        q["anzeige"] = anzeige
        return d
    return _quelle(aendern(f), gid)["anzeige"]


def eingang_setzen(geraet, anschluss=None, richtung=1, angeschlossen=None):
    """Welcher Eingang gehört zur Handpan / Keytar? anschluss = „din“ | „usb:<schlüssel>“; ohne anschluss = der nächste
    in eingaenge() (antippen). → Text („DIN“, „USB: …“). Der Kanal bleibt; sitzen danach zwei Geräte auf demselben
    Eingang und Kanal, gewinnt wie immer die Handpan (siehe geraet_fuer)."""
    _, gid = _ref(geraet)
    if gid not in ROLLEN_GERAETE:
        raise KeyError(geraet)
    d0 = lesen()
    liste = eingaenge(d0, angeschlossen)
    q0 = _quelle(d0, gid)
    if anschluss is None:
        i = next((k for k, e in enumerate(liste) if _passt(q0["anschluss"], e[0])), 0)
        anschluss = liste[_rund(i, richtung, len(liste))][0]
    elif not (anschluss == "din" or str(anschluss).startswith("usb:")):
        raise ValueError(anschluss)
    text = next((t for a, t in liste if _passt(anschluss, a)), "USB: " + anschluss[4:] if anschluss.startswith("usb:") else "DIN")

    def f(d):
        q = _quelle(d, gid)
        q["anschluss"] = anschluss
        basis = (q.get("sub") or "").split(" · ")[0] or q["name"]
        q["sub"] = f"{basis} · {text}"
        return d
    aendern(f)
    return text


def zusatz_setzen(geraet, schluessel, richtung=1):
    """Eine Zusatzzeile des Auswahlblatts antippen: „eingang“ (nächster Eingang), „anpinnen“, „verbergen“ (an/aus)
    → kurzer Text fürs Bild."""
    _, gid = _ref(geraet)
    if schluessel == "eingang":
        return "Eingang: " + eingang_setzen(gid, richtung=richtung)
    q = _quelle(lesen(), gid)
    if q is None:
        raise KeyError(geraet)
    if schluessel == "anpinnen":
        neu = anzeige_setzen(gid, "auto" if q["anzeige"] == "angepinnt" else "angepinnt")
        return f"{q['name']}: " + ("angepinnt – bleibt immer im Bild" if neu == "angepinnt" else "nicht mehr angepinnt")
    if schluessel == "verbergen":
        neu = anzeige_setzen(gid, "auto" if q["anzeige"] == "verborgen" else "verborgen")
        return f"{q['name']}: " + ("verborgen – „alle Geräte zeigen“ holt es zurück" if neu == "verborgen" else "wieder sichtbar")
    raise KeyError(schluessel)


def alle_zeigen(an=None):
    """„alle Geräte zeigen / nur aktive“ – an=None schaltet um. → True = alle."""
    def f(d):
        d["ansicht"]["alle"] = (not d["ansicht"]["alle"]) if an is None else bool(an)
        return d
    return aendern(f)["ansicht"]["alle"]


# ---------------------------------------------------------------------------------------------------------
# Aktivität (Lämpchen) und Selbsterkennung – aus dem MIDI-Faden nur Speicher, nie Datei
# ---------------------------------------------------------------------------------------------------------
_akt = {"quellen": {}, "ziele": {}, "erkannt": [], "geschrieben": 0.0, "erkennen": {}}
_akt_sperre = threading.Lock()


def notenname(n):
    return f"{NOTEN[n % 12]}{n // 12 - 1}"


def aktivitaet(anschluss, daten, t=None):
    """MIDI kam von einem Anschluss an (ganze Nachricht mit Statusbyte). Nur Speicher – darf aus dem MIDI-Faden.
    Clock (F8) zählt als Takt; „Note an“ merkt Note und Kanal und erkennt den Kanal eines Geräts im Modus „erkennen“."""
    if not daten:
        return
    t = time.time() if t is None else t
    if _probe._st["an"]:                               # „Probe mitschreiben“ läuft: mitzählen (nur Speicher)
        _probe.midi_ein(anschluss, daten, t)
    s = daten[0]
    a = _akt["quellen"].get(anschluss)
    if a is None:
        a = _akt["quellen"][anschluss] = {"zuletzt": 0.0, "noten": 0.0, "note": None, "kanal": None, "clock": 0.0,
                                         "bpm": 0.0, "kanaele": {}}
    if s == 0xF8:
        vor = a["clock"]
        a["clock"] = t
        if vor and 0.004 < t - vor < 0.2:
            b = 60.0 / ((t - vor) * 24)
            a["bpm"] = b if not a["bpm"] else a["bpm"] * 0.9 + b * 0.1
        return
    if s >= 0xF0:
        return
    a["zuletzt"] = t
    k = (s & 0x0F) + 1
    a["kanaele"][k] = t
    if s & 0xF0 == 0x90 and len(daten) > 2 and daten[2]:
        a["noten"], a["note"], a["kanal"] = t, daten[1], k
        _erkennen_pruefen(anschluss, k)


def takt_melden(anschluss, bpm=None, t=None):
    """Für Apps, die die Clock selbst zählen (nicht jedes F8 einzeln melden wollen): „Takt kommt von hier“, ggf. mit
    Tempo. Nur Speicher – darf aus jedem Faden."""
    t = time.time() if t is None else t
    if _probe._st["an"]:
        _probe.takt(anschluss, bpm, t)
    a = _akt["quellen"].setdefault(anschluss, {"zuletzt": 0.0, "noten": 0.0, "note": None, "kanal": None, "clock": 0.0,
                                               "bpm": 0.0, "kanaele": {}})
    a["clock"] = t
    if bpm and 20 <= bpm <= 400:
        a["bpm"] = bpm if not a["bpm"] else a["bpm"] * 0.7 + bpm * 0.3


def gesendet(ziel_anschluss, daten, t=None):
    """MIDI ging an ein Ziel (DIN-Ausgang …) – für das Lämpchen rechts."""
    if not daten or daten[0] >= 0xF0:
        return
    t = time.time() if t is None else t
    if _probe._st["an"]:
        _probe.midi_aus(ziel_anschluss, daten, t)
    z = _akt["ziele"].setdefault(ziel_anschluss, {"zuletzt": 0.0, "note": None, "kanal": None})
    z["zuletzt"] = t
    if daten[0] & 0xF0 == 0x90 and len(daten) > 2 and daten[2]:
        z["note"], z["kanal"] = daten[1], (daten[0] & 0x0F) + 1


def erkennen(geraet_id, an=True):
    """Der nächste Ton dieses Geräts legt seinen Kanal fest (z. B. Bühnen-Check: „schlag die Handpan an“)."""
    if an:
        _akt["erkennen"][geraet_id] = time.time()
    else:
        _akt["erkennen"].pop(geraet_id, None)


def _erkennen_pruefen(anschluss, kanal):
    d = _cache["daten"]
    if d is None:
        return
    am = [q for q in d["quellen"] if q["anschluss"] == anschluss]
    if any(q["kanal"] == kanal for q in am):
        return
    gewuenscht = [q for q in am if q["id"] in _akt["erkennen"]]
    if not gewuenscht:
        # von selbst nur, wenn eindeutig: das Gerät hängt ALLEIN an diesem Anschluss. Teilen sich Geräte den Anschluss
        # (Handpan und Keytar am DIN), legt nur ein ausdrücklicher Wunsch (erkennen(), Kanal-Wahl „erkennen“, Bühnen-Check)
        # den Kanal fest – sonst nahm die Keytar beim ersten Handpan-Ton deren Kanal (06.12.2026: „verwechselt“).
        wartend = [q for q in am if q.get("erkennen")]
        if len(wartend) != 1 or len(am) != 1:
            return
        gewuenscht = wartend
    q = gewuenscht[0]
    _akt["erkennen"].pop(q["id"], None)
    with _akt_sperre:
        _akt["erkannt"].append((q["id"], kanal))
    q["kanal"], q["erkennen"], q["erkannt"] = kanal, False, True        # sofort im Speicher (Datei: aktivitaet_schreiben)


def aktivitaet_schreiben(app="", erzwingen=False):
    """Aus der Oberfläche (höchstens ~1×/s wirksam): erkannte Kanäle speichern und die Lämpchen für andere Programme
    nach /tmp legen (Arbeitsspeicher, nie die Karte). → True, wenn geschrieben wurde."""
    jetzt = time.time()
    if not erzwingen and jetzt - _akt["geschrieben"] < 1.0:
        return False
    _akt["geschrieben"] = jetzt
    with _akt_sperre:
        erkannt, _akt["erkannt"] = _akt["erkannt"], []
    if erkannt:
        def f(d):
            for gid, k in erkannt:
                q = _quelle(d, gid)
                if q:
                    q["kanal"], q["erkennen"], q["erkannt"] = k, False, True
            return d
        try:
            aendern(f, im_dauertest=True)
        except Exception:
            pass
    if not _akt["quellen"] and not _akt["ziele"]:
        return bool(erkannt)
    roh = {"zeit": jetzt, "app": app,
           "quellen": {k: {x: v[x] for x in ("zuletzt", "noten", "note", "kanal", "clock", "bpm")} for k, v in list(_akt["quellen"].items())},
           "ziele": {k: dict(v) for k, v in list(_akt["ziele"].items())}}
    alt = _e.lesen(AKTIV, None)
    if isinstance(alt, dict):
        for teil in ("quellen", "ziele"):
            for k, v in (alt.get(teil) or {}).items():
                if isinstance(v, dict) and (k not in roh[teil] or v.get("zuletzt", 0) > roh[teil][k].get("zuletzt", 0)):
                    roh[teil][k] = v
    try:
        _e.schreiben(AKTIV, roh, einrueckung=None, sichern=False)
    except OSError:
        pass
    return True


def _aktiv_alle():
    """Eigene Aktivität + die anderer Programme (/tmp) + die des Verteilers (falls er läuft) → {"quellen", "ziele"}"""
    erg = {"quellen": {}, "ziele": {}}

    def rein(teil, k, v):
        if isinstance(v, dict) and (k not in erg[teil] or (v.get("zuletzt") or 0) >= (erg[teil][k].get("zuletzt") or 0)):
            w = dict(erg[teil].get(k, {}))
            for x, y in v.items():
                if y or x not in w:
                    w[x] = y
            erg[teil][k] = w
    f = _e.lesen(AKTIV, None)
    if isinstance(f, dict) and time.time() - float(f.get("zeit", 0) or 0) < 3600:
        for teil in ("quellen", "ziele"):
            for k, v in (f.get(teil) or {}).items():
                rein(teil, k, v)
    try:
        from . import midi
        s = midi.stand_lesen()
    except Exception:
        s = None
    if s:
        for k, v in (s.get("quellen") or {}).items():
            rein("quellen", k, {"zuletzt": v.get("zuletzt") or 0, "noten": v.get("noten") or 0, "clock": v.get("clock") or 0,
                                "bpm": v.get("bpm") or 0})
    for teil in ("quellen", "ziele"):
        for k, v in list(_akt[teil].items()):
            rein(teil, k, {x: y for x, y in v.items() if x != "kanaele"})
    return erg


def _vor(t, jetzt):
    s = jetzt - t
    if s < 60:
        return f"vor {max(0, int(s))} s"
    if s < 3600:
        return f"vor {int(s // 60)} min"
    return f"vor {int(s // 3600)} h"


def lampe(geraet_or_ziel, akt=None, jetzt=None, ist_ziel=False, d=None):
    """→ (farbe, text) – grün = eben (≤ 10 s), gold = vor Kurzem (≤ 10 min), aus = still. Takt-Geräte: Takt kommt?"""
    jetzt = time.time() if jetzt is None else jetzt
    akt = akt or _aktiv_alle()
    x = geraet_or_ziel
    a = (akt["ziele"] if ist_ziel else akt["quellen"]).get(x["anschluss"]) or {}
    if not ist_ziel and a.get("clock") and jetzt - a["clock"] < 2.0:
        return "gruen", f"Takt {a.get('bpm', 0):.0f} BPM" if a.get("bpm") else "Takt kommt"
    t = a.get("noten") or a.get("zuletzt") or 0
    if ist_ziel:
        t = a.get("zuletzt") or 0
    if not ist_ziel and a.get("kanal"):
        wer = geraet_fuer(x["anschluss"], a["kanal"], d) if "id" in x else None
        if wer is not None and wer.get("id") != x.get("id"):
            t = 0                     # am Anschluss spielt ein anderes Gerät (dessen Kanal bzw. die Handpan als Standard)
        elif wer is None and x.get("kanal") and a["kanal"] != x["kanal"]:
            t = 0
    if not t:
        return "aus", "still"
    n = a.get("note")
    vorne = (notenname(n) + " ") if isinstance(n, int) else ""
    if jetzt - t <= 10:
        return "gruen", vorne + _vor(t, jetzt)
    if jetzt - t <= 600:
        return "gold", vorne + _vor(t, jetzt)
    return "aus", "still"


def takt_zustand(clock_zeit=None, bpm=None, d=None, akt=None):
    """Takt-Quelle als Wort und Farbe für Leiste und Seite → {"wort", "unter", "farbe", "rgb", "gut"}.
    clock_zeit/bpm: wenn die App die Clock selbst liest, hier mitgeben (time.time() des letzten Ticks)."""
    d = d or lesen()
    t = takt(d)
    jetzt = time.time()
    if t["modus"] == "aus":
        return {"wort": "Takt aus", "unter": "", "farbe": "matt", "rgb": FARBEN["matt"], "gut": True}
    if t["modus"] == "app":
        return {"wort": "App führt", "unter": "schickt Takt", "farbe": "gold", "rgb": FARBEN["gold"], "gut": True}
    akt = akt or _aktiv_alle()
    a = akt["quellen"].get(t["anschluss"]) or {}
    c = clock_zeit or a.get("clock") or 0
    if not c:                         # irgendeine Clock? (TR-8S an DIN statt USB)
        alle = [(v.get("clock") or 0, v.get("bpm") or 0) for v in akt["quellen"].values()]
        if alle:
            c, b2 = max(alle)
            bpm = bpm or b2
    if c and jetzt - c < 2.0:
        return {"wort": t["name"], "unter": "Takt kommt", "farbe": "gruen", "rgb": FARBEN["gruen"], "gut": True,
                "bpm": bpm or a.get("bpm") or 0}
    return {"wort": t["name"] + "?", "unter": "kein Takt!", "farbe": "rot", "rgb": FARBEN["rot"], "gut": False}


# ---------------------------------------------------------------------------------------------------------
# Menüzeilen (flach) und Umstellen
# ---------------------------------------------------------------------------------------------------------
def kanal_text_quelle(q):
    if q.get("erkennen") and not q["kanal"]:
        return "erkennt beim ersten Ton"
    if not q["kanal"]:
        return "alle Kanäle"
    return f"Kanal {q['kanal']}" + (" · erkannt" if q.get("erkannt") else "")


def zeilen(mit_verteiler=False, d=None):
    """Fertige Zeilen für ein flaches Menü: {"schluessel", "text", "wert", "art": "ok"|"dreh"|"titel", "hinweis"}.
    Reihenfolge: Takt · Thru-Wege · Ziele (Kanal raus) · Geräte (Kanal) · spielt mit · [Verteiler]."""
    d = d or lesen()
    t = takt(d)
    z = [{"schluessel": "", "text": "MIDI-Weg · gilt in jedem Programm", "wert": "", "art": "titel", "hinweis": ""},
         {"schluessel": "takt", "text": "Takt", "art": "dreh", "wert": takt_wort(t["modus"], d, t["name"]),
          "hinweis": "nur hier umstellbar · TR-8S gibt den Takt → Zynthian gibt den Takt (Master) → aus"}]
    if t["modus"] == "extern":
        z.append({"schluessel": "takt_geraet", "text": "Takt-Gerät", "wert": t["name"], "art": "dreh",
                  "hinweis": "welches Gerät die Clock schickt"})
    z.append({"schluessel": "takt_durch", "text": "Takt durchreichen (IN → OUT)", "art": "ok",
              "wert": ("an" if d["takt"].get("durch", True) else "aus") if t["modus"] != "app" else "– der Zynthian schickt seinen Takt",
              "hinweis": "Clock, Start und Stop vom MIDI IN gehen am MIDI OUT weiter, wie bei einer Thru-Buchse"})
    for i, w in enumerate(d["wege"]):
        if w["art"] != "thru":
            continue
        q, zi = _quelle(d, w["von"]), _ziel(d, w["nach"])
        z.append({"schluessel": f"weg:{i}:an", "text": f"Thru {q['name']} → {zi['name']}", "wert": "an" if w["an"] else "aus",
                  "art": "ok", "hinweis": "geht sofort weiter, ohne Umweg"})
        z.append({"schluessel": f"weg:{i}:kanal_rein", "text": f"Thru {q['name']}: Kanal rein", "art": "dreh",
                  "wert": "alle Kanäle" if not w.get("kanal_rein") else f"nur Kanal {w['kanal_rein']}",
                  "hinweis": "nur dieser Kanal geht weiter"})
    for zi in d["ziele"]:
        if zi["anschluss"] in ("app",):
            continue
        z.append({"schluessel": f"ziel:{zi['id']}:kanal", "text": f"{zi['name']}: Kanal raus", "art": "dreh",
                  "wert": "wie gekommen" if not zi["kanal"] else f"Kanal {zi['kanal']}",
                  "hinweis": "z. B. Handpan Kanal 1 → Streichfett Kanal 5"})
    for q in d["quellen"]:
        z.append({"schluessel": f"quelle:{q['id']}:kanal", "text": f"{q['name']}: Kanal", "wert": kanal_text_quelle(q),
                  "art": "dreh", "hinweis": "alle · erkennen (erster Ton) · 1–16"})
        if q["id"] in ROLLEN_GERAETE:
            z.append({"schluessel": f"quelle:{q['id']}:eingang", "text": f"{q['name']}: Eingang",
                      "wert": eingang_text(q["anschluss"], d), "art": "dreh", "hinweis": "DIN oder ein USB-Gerät"})
    z.append({"schluessel": "alle_zeigen", "text": "Geräte im Bild", "art": "ok",
              "wert": "alle Geräte" if d["ansicht"]["alle"] else "nur aktive",
              "hinweis": "nur aktive: BeatStep erst, wenn er sendet · nicht angeschlossene ausgeblendet"})
    for i, w in enumerate(d["wege"]):
        if w["art"] != "spielt_mit":
            continue
        q = _quelle(d, w["von"])
        z.append({"schluessel": f"weg:{i}:an", "text": f"{q['name']} spielt in der App mit", "wert": "an" if w["an"] else "aus",
                  "art": "ok", "hinweis": "die App vorne hört das Gerät"})
    if mit_verteiler:
        z.append({"schluessel": "midi_verteiler", "text": "Gemeinsamer MIDI-Verteiler", "art": "ok",
                  "wert": "an" if d["midi_verteiler"] else "aus",
                  "hinweis": "Einstellung · umschalten mit midi.verteiler_schalten() (im Hintergrund)"})
    return z


def _rund(wert, schritt, n):
    return (wert + (1 if schritt >= 0 else -1)) % n


def weiter(schluessel, richtung=1):
    """Eine Menüzeile umstellen (antippen = +1, Drehregler ±1) und sofort speichern → neuer Wert als Text."""
    teile = schluessel.split(":")
    if teile[0] == "quelle" and len(teile) == 3 and teile[2] == "eingang":
        eingang_setzen(teile[1], richtung=richtung)
        teile = []

    def f(d):
        if not teile:
            return d
        if schluessel == "takt":
            d["takt"]["modus"] = TAKT_MODI[_rund(TAKT_MODI.index(d["takt"]["modus"]), richtung, 3)]
        elif schluessel == "takt_geraet":
            ids = [q["id"] for q in d["quellen"]]
            i = ids.index(d["takt"]["geraet"]) if d["takt"]["geraet"] in ids else 0
            d["takt"]["geraet"] = ids[_rund(i, richtung, len(ids))]
        elif schluessel == "midi_verteiler":
            d["midi_verteiler"] = not d["midi_verteiler"]
        elif schluessel == "takt_durch":
            d["takt"]["durch"] = not d["takt"].get("durch", True)
        elif schluessel == "alle_zeigen":
            d["ansicht"]["alle"] = not d["ansicht"]["alle"]
        elif teile[0] == "takt" and len(teile) == 2 and teile[1] in TAKT_MODI:
            d["takt"]["modus"] = teile[1]
        elif teile[0] == "weg" and len(teile) == 3:
            w = d["wege"][int(teile[1])]
            if teile[2] == "an":
                w["an"] = not w["an"]
            elif teile[2] == "kanal_rein":
                w["kanal_rein"] = _rund(w.get("kanal_rein", 0), richtung, 17)
        elif teile[0] == "ziel" and len(teile) == 3:
            zi = _ziel(d, teile[1])
            zi["kanal"] = _rund(zi["kanal"], richtung, 17)
        elif teile[0] == "quelle" and len(teile) == 3:
            q = _quelle(d, teile[1])
            # Reihenfolge: alle → erkennen → 1 … 16 → alle
            folge = [0, -1] + list(range(1, 17))
            stufe = -1 if q.get("erkennen") and not q["kanal"] else q["kanal"]
            stufe = folge[_rund(folge.index(stufe), richtung, len(folge))]
            q["kanal"], q["erkennen"], q["erkannt"] = max(0, stufe), stufe == -1, False
            if stufe == -1:
                _akt["erkennen"][q["id"]] = time.time()      # ausdrücklich gewünscht: der nächste Ton legt fest
        else:
            raise KeyError(schluessel)
        return d
    d = aendern(f)
    if schluessel.startswith("takt:"):
        return takt_wort(d["takt"]["modus"], d)
    for z in zeilen(True, d):
        if z["schluessel"] == schluessel:
            return z["wert"]
    return ""


# ---------------------------------------------------------------------------------------------------------
# Daten für die gezeichnete Seite „MIDI-Weg“ (pygame, Tk, HTML zeichnen daraus dasselbe Bild)
# ---------------------------------------------------------------------------------------------------------
def bild_daten(app_name="App", d=None, akt=None, jetzt=None, angeschlossen=None):
    """→ {"titel", "untertitel", "vorne", "links": [Gerät], "mitte": {...}, "rechts": [Ziel], "linien": [...],
    "legende": [...], "takt": takt_zustand, "takt_schalter": takt_stellungen, "alle_zeigen", "verborgen": [...], "hinweis"}
    Gerät/Ziel: {"id", "name", "sub", "kanal_text", "lampe": farbname, "rgb", "aktiv": text, "schluessel" (Menüzeile),
                 "ref" (für kanal_auswahl), Gerät auch "anzeige", "eingang"}
    links enthält nur sichtbare Geräte (siehe sichtbar()); die ausgeblendeten stehen in "verborgen".
    Linie: {"von", "nach", "art", "an", "farbe", "rgb", "text"} – nach = "app" für die Mitte."""
    d = d or lesen()
    jetzt = time.time() if jetzt is None else jetzt
    akt = akt or _aktiv_alle()
    angeschl = usb_angeschlossen() if angeschlossen is None else angeschlossen
    links, verborgen = [], []
    for q in d["quellen"]:
        ja, grund = sichtbar(q, d, akt, jetzt, angeschl)
        if not ja:
            verborgen.append({"id": q["id"], "name": q["name"], "grund": grund, "ref": f"quelle:{q['id']}"})
            continue
        f, txt = lampe(q, akt, jetzt, d=d)
        links.append({"id": q["id"], "name": q["name"], "sub": q["sub"], "kanal_text": kanal_text_quelle(q), "lampe": f,
                      "rgb": FARBEN[f], "aktiv": txt, "schluessel": f"quelle:{q['id']}:kanal", "ref": f"quelle:{q['id']}",
                      "anzeige": q["anzeige"], "eingang": eingang_text(q["anschluss"], d, angeschl or {})})
    rechts = []
    for zi in d["ziele"]:
        if zi["anschluss"] == "app":
            continue
        f, txt = lampe(zi, akt, jetzt, ist_ziel=True, d=d)
        rechts.append({"id": zi["id"], "name": zi["name"], "sub": zi["sub"],
                       "kanal_text": "wie gekommen" if not zi["kanal"] else f"Kanal {zi['kanal']}", "lampe": f,
                       "rgb": FARBEN[f], "aktiv": txt, "schluessel": f"ziel:{zi['id']}:kanal", "ref": f"ziel:{zi['id']}"})
    linien = []
    mithoeren = []
    for i, w in enumerate(d["wege"]):
        zi = _ziel(d, w["nach"])
        q = _quelle(d, w["von"])
        nach = "app" if zi["anschluss"] == "app" else zi["id"]
        if w["art"] == "thru":
            rein = f"K{w['kanal_rein']}" if w.get("kanal_rein") else "alle"
            raus = f"K{zi['kanal']}" if zi["kanal"] else "wie gekommen"
            text = f"Thru · {rein} → {raus}"
        elif w["art"] == "spielt_mit":
            text = "spielt mit"
            if w["an"] and nach == "app":
                mithoeren.append(q["name"])
        else:
            text = "Takt"
        if w["art"] == "takt" and (d["takt"]["modus"] != "extern" or d["takt"]["geraet"] != w["von"]):
            an = False
        else:
            an = w["an"]
        f = LINIEN_FARBE[w["art"]] if an else "aus"
        linien.append({"von": w["von"], "nach": nach, "art": w["art"], "an": an, "farbe": f, "rgb": FARBEN[f], "text": text,
                       "schluessel": f"weg:{i}:an"})
    tz = takt_zustand(d=d, akt=akt)
    tk = takt(d)
    return {"titel": "MIDI-Weg", "untertitel": "gilt in jedem Programm · eine Einstellung für alle", "vorne": app_name,
            "links": links, "rechts": rechts,
            "mitte": {"name": app_name, "zeilen": ["hört mit:", " · ".join(mithoeren) or "niemand",
                                                   "Takt: " + takt_wort(tk["modus"], d, tk["name"])]},
            "linien": linien, "legende": [{"art": a, "text": t, "rgb": FARBEN[LINIEN_FARBE[a]]} for a, t in LEGENDE],
            "takt": tz, "takt_schalter": takt_stellungen(app_name, d, akt),
            "alle_zeigen": d["ansicht"]["alle"], "verborgen": verborgen,
            "hinweis": "antippen = weiter · halten = Kanal-Raster · Regler 1 Kanal rein · 2 Kanal raus"}


# ---------------------------------------------------------------------------------------------------------
# USB-Geräte erkennen (nur aus einem Hintergrund-Faden – ruft aconnect, höchstens 3 s)
# ---------------------------------------------------------------------------------------------------------
def geraete_erkennen(liste=None):
    """Neue USB-MIDI-Geräte als Quelle eintragen (mit ihrem Namen). liste: [(client, port, name)] (Tests) oder None =
    midi_alsa.geraete_liste("i"). → Namen der neu eingetragenen Geräte."""
    if liste is None:
        from .midi_alsa import geraete_liste
        liste = geraete_liste("i")
    from .midi_alsa import schluessel
    neu = []
    d = lesen()
    bekannt = {q["anschluss"] for q in d["quellen"]}
    for _, _, name in liste:
        a = "usb:" + schluessel(name)
        if a in bekannt or any(a.startswith(b) or b.startswith(a) for b in bekannt if b.startswith("usb:")):
            continue
        bekannt.add(a)
        neu.append((a, name))
    if neu:
        def f(dd):
            for a, name in neu:
                gid = "usb-" + a[4:]
                if not _quelle(dd, gid):
                    dd["quellen"].append({"id": gid, "name": name[:24], "sub": "USB · erkannt", "anschluss": a, "kanal": 0,
                                          "erkennen": False})
                    dd["wege"].append({"von": gid, "nach": "app", "art": "spielt_mit", "an": True})
            return dd
        aendern(f, im_dauertest=True)
    return [n for _, n in neu]


# ---------------------------------------------------------------------------------------------------------
# Beobachten
# ---------------------------------------------------------------------------------------------------------
class Beobachter(threading.Thread):
    def __init__(self, rueckruf, abstand=1.0):
        super().__init__(daemon=True, name="midiweg-beobachter")
        self.rueckruf, self.abstand, self.lauf = rueckruf, max(0.2, float(abstand)), True
        self.nr = stand_nr()

    def run(self):
        while self.lauf:
            time.sleep(self.abstand)
            n = stand_nr()
            if n != self.nr:
                self.nr = n
                try:
                    self.rueckruf(lesen())
                except Exception:
                    pass

    def stop(self):
        self.lauf = False


def beobachten(rueckruf, abstand=1.0):
    """rueckruf(midiweg) läuft im Faden des Beobachters, sobald jemand (andere App, Zentrale) etwas umstellt.
    Tk/pygame: im Rückruf nur ein Merkzeichen setzen und im eigenen Takt neu zeichnen. → Beobachter (.stop())"""
    b = Beobachter(rueckruf, abstand)
    b.start()
    return b
