# -*- coding: utf-8 -*-
"""
ZynSimple – Ein- & Ausgänge: was ist angeschlossen, was ist es, wohin geht es?

Nichts ist fest auf ein Instrument zugeschnitten. Ein Eingang heißt nach seinem Anschluss („MIDI · USB“, „MIDI · DIN“,
„Audio 1“); WAS daran hängt, wird erkannt oder von Hand gewählt:

  erkennen(name, stat)  → (typ, grund)
      1. am Gerätenamen (USB meldet ihn: „Neotone“, „BeatStep Pro“, „KeyStep“ …)
      2. an dem, was es schickt: Takt (MIDI-Clock) + mehrere Kanäle = Sequencer · nur Kanal 10 = Drums ·
         großer Tonumfang = Keyboard · enger Tonumfang mit wechselndem Anschlag = Tonpercussion (Handpan, Pads)
      3. sonst „unbekannt“ – bis es etwas schickt
  Von Hand gewählt (Einstellung „anschluss_typ“) gilt immer vor der Erkennung.

Rollen (unabhängig vom Typ, je höchstens ein Gerät): „lenkt den Klangteppich“ (bisher: Handpan-Gerät, Einstellungen
handpan_geraet/_kanal) und „Ton-Anzeige“ (bisher: Keytar, keytar_geraet/_kanal). Wählt man als Typ „Tonpercussion“
und lenkt noch nichts den Klangteppich, übernimmt dieses Gerät das – so funktioniert es ohne weiteres Zutun.

liste(b, settings) sammelt alles für die Seite (nie blockierend: liest nur, was Geraete und der Eingangs-Messer schon
wissen). Die Seite selbst: anschluss_seite.py.
"""
import re
import time

TYPEN_MIDI = [
    ("auto", "Automatisch"),
    ("tonperc", "Handpan / Tonpercussion"),
    ("tasten", "Keyboard / Keytar"),
    ("drums", "Drums / Pads"),
    ("sequencer", "Sequencer / Groovebox"),
    ("controller", "Regler-Controller"),
    ("synth", "Synth (nur weitergeben)"),
    ("anderes", "Anderes"),
]
TYPEN_AUDIO = [
    ("auto", "Automatisch"),
    ("instrument", "Instrument"),
    ("mikro", "Mikrofon / Gesang"),
    ("synth_audio", "Synth / Keyboard"),
    ("zuspieler", "Zuspieler (Handy, Player)"),
]
TYP_TEXT = dict(TYPEN_MIDI + TYPEN_AUDIO)
TYP_TEXT.update({"unbekannt": "noch unbekannt", "takt": "Taktgeber"})
SYMBOL = {"tonperc": "◍", "tasten": "🎹", "drums": "▦", "sequencer": "⏱", "controller": "🎚", "synth": "🎛",
          "anderes": "•", "unbekannt": "?", "instrument": "🎤", "mikro": "🎤", "synth_audio": "🎛", "zuspieler": "♫"}

# Gerätenamen → Typ (USB meldet den Namen; die DIN-Buchse nicht)
NAMEN = [
    (r"neotone|handpan|percussa|sensory ?percussion|hang|tongue|steel ?drum|pantam", "tonperc"),
    (r"tr-?8|tr-?6|rytm|drumbrute|digitakt|mpd|launchpad|maschine|pads?\b|drum", "drums"),
    (r"beatstep|keystep ?pro|circuit|mpc|op-?z|groovebox|syntakt|model:?cycles|model:?samples|sq-?\d|t-?8\b|deluge", "sequencer"),
    (r"keystep|keylab|launchkey|minilab|keytar|piano|keyboard|oxygen|mpk|seaboard|key ?\d{2}|digitone keys", "tasten"),
    (r"launch ?control|nanokontrol|x-?touch|faderfox|intech|twister|bcr|korg nano", "controller"),
    (r"streichfett|blofeld|minilogue|microfreak|minifreak|hydrasynth|peak|summit|prophet|moog|sub ?37|juno|jd-?xi|volca",
     "synth"),
]
DIN_RX = re.compile(r"ttymidi|\bDIN\b|serial|uart|MIDI_in", re.I)
STILL_S = 120.0           # so lange nichts geschickt: „still“


def typ_am_namen(name):
    n = (name or "").lower()
    for rx, typ in NAMEN:
        if re.search(rx, n):
            return typ
    return None


def erkennen(name, stat=None, jetzt=None):
    """→ (typ, grund). stat: {"kanaele": {k: anzahl}, "lo", "hi", "n", "anschlaege": set(), "takt": zeit}"""
    jetzt = jetzt or time.time()
    t = typ_am_namen(name)
    if t:
        return t, "am Gerätenamen"
    stat = stat or {}
    kan = {int(k): int(v) for k, v in (stat.get("kanaele") or {}).items() if v}
    n = int(stat.get("n") or 0)
    takt = stat.get("takt") and jetzt - stat["takt"] < 30
    if takt and (len(kan) >= 2 or not n):
        return ("sequencer", "schickt Takt und mehrere Spuren") if kan else ("sequencer", "schickt Takt")
    if n >= 6 and set(kan) == {9}:
        return "drums", "spielt nur auf Kanal 10"
    if n >= 8:
        umfang = int(stat.get("hi", 0)) - int(stat.get("lo", 127))
        if umfang >= 30:
            return "tasten", f"großer Tonumfang ({umfang} Halbtöne)"
        if umfang <= 24 and len(stat.get("anschlaege") or ()) >= 5:
            return "tonperc", "wenige Töne, wechselnder Anschlag"
        return "tasten", "spielt Töne"
    return "unbekannt", "hat noch nichts geschickt" if not n else "noch zu wenig gehört"


def anschluss_text(name):
    """Gerätename → wie der Anschluss heißt (der Typ steht darunter)"""
    if DIN_RX.search(name or ""):
        return "MIDI · DIN-Buchse", ""
    return "MIDI · USB", name or ""


def gewaehlt(settings, schluessel):
    return (settings.get("anschluss_typ") or {}).get(schluessel, "auto")


def typ_setzen(settings, schluessel, typ):
    """Von Hand gewählten Typ merken (→ neue Einstellungs-Werte als dict; speichern macht der Aufrufer)."""
    d = dict(settings.get("anschluss_typ") or {})
    if typ in (None, "auto"):
        d.pop(schluessel, None)
    else:
        d[schluessel] = typ
    return {"anschluss_typ": d}


def _midi_eintrag(name, settings, stat, jetzt, ein_zahl):
    anschluss, geraet = anschluss_text(name)
    wahl = gewaehlt(settings, "midi:" + name)
    if wahl != "auto":
        typ, grund, auto = wahl, "von Hand gewählt", False
    else:
        typ, grund = erkennen(name if geraet else "", stat, jetzt)
        auto = True
    zuletzt = max(stat.get("zeit", 0) or 0, stat.get("takt", 0) or 0)
    rollen = []
    if settings.get("handpan_geraet") == name:
        rollen.append("klang")
    if settings.get("keytar_geraet") == name:
        rollen.append("anzeige")
    kan = sorted(int(k) + 1 for k, v in (stat.get("kanaele") or {}).items() if v)
    info = ("Kanal " + ", ".join(map(str, kan[:4])) + (" …" if len(kan) > 4 else "")) if kan else ""
    if stat.get("takt") and jetzt - stat["takt"] < 30:
        info = (info + " · " if info else "") + "Takt"
    return {"schluessel": "midi:" + name, "art": "midi", "name": name, "anschluss": anschluss, "geraet": geraet,
            "typ": typ, "typ_text": TYP_TEXT.get(typ, typ), "symbol": SYMBOL.get(typ, "•"), "grund": grund,
            "auto": auto, "aktiv": bool(zuletzt and jetzt - zuletzt < STILL_S), "zuletzt": zuletzt, "info": info,
            "rollen": rollen, "n": int(ein_zahl or 0)}


def _audio_eintraege(settings, pegel, spuren):
    erg = []
    for i in range(2):
        db = pegel[i] if pegel and i < len(pegel) else None
        if isinstance(db, (tuple, list)):
            db = db[0]
        schl = f"audio:{i + 1}"
        wahl = gewaehlt(settings, schl)
        hoeren = [s["name"] for s in spuren if (i + 1) in (s.get("inputs") or [])]
        if wahl != "auto":
            typ, grund, auto = wahl, "von Hand gewählt", False
        else:
            typ, grund, auto = ("instrument", "Pegel am Eingang", True) if db is not None and db > -60 else \
                ("unbekannt", "still" if db is not None else "wird gemessen", True)
        erg.append({"schluessel": schl, "art": "audio", "name": f"Audio {i + 1}", "anschluss": f"Audio {i + 1}",
                    "geraet": "Klinke " + ("links" if i == 0 else "rechts"), "typ": typ,
                    "typ_text": TYP_TEXT.get(typ, typ), "symbol": SYMBOL.get(typ, "🎤"), "grund": grund, "auto": auto,
                    "aktiv": db is not None and db > -60, "db": db, "info": ("→ " + ", ".join(hoeren)) if hoeren else
                    "keine Spur hört hierauf", "rollen": [], "spuren": hoeren})
    return erg


def liste(b, settings, pegel=None, jetzt=None):
    """{"ein": [...], "aus": [...]} – alles, was jetzt angeschlossen ist (nie blockierend)."""
    jetzt = jetzt or time.time()
    g = getattr(b, "geraete", None)
    ein = []
    stats = dict(getattr(g, "stat", None) or {})
    namen = list(getattr(g, "ports", None) or {}) if g is not None else []
    for n in list(stats):                              # Geräte, die etwas geschickt haben, auch wenn sie gerade fehlen
        if n not in namen and jetzt - max(stats[n].get("zeit", 0) or 0, stats[n].get("takt", 0) or 0) < STILL_S:
            namen.append(n)
    ein_zahl = dict(getattr(g, "ein_zahl", None) or {})
    for n in namen:
        ein.append(_midi_eintrag(n, settings, stats.get(n) or {}, jetzt, ein_zahl.get(n)))
    ein.sort(key=lambda e: (not e["aktiv"], e["anschluss"] != "MIDI · DIN-Buchse", e["name"].lower()))
    try:
        from . import handpan_kanal
        spuren = handpan_kanal.kanaele(b)
    except Exception:
        spuren = []
    ein += _audio_eintraege(settings, pegel, spuren)
    aus = []
    try:
        for n in (g.ausgaenge() if g is not None else []):
            anschluss, geraet = anschluss_text(n)
            t = typ_am_namen(n)
            aus.append({"name": n, "anschluss": anschluss.replace("MIDI · DIN-Buchse", "MIDI · DIN"),
                        "geraet": (geraet + " · Synth erkannt") if t == "synth" else geraet,
                        "ziel": settings.get("thru_ziel") == n})
    except Exception:
        pass
    return {"ein": ein, "aus": aus}


def kurz(lst):
    """Eine Zeile „Hört auf“ für Kopfzeilen: nur aktive bzw. mit Rolle, z. B. „🎹 MIDI USB (Handpan) · 🎤 Audio 1“."""
    teile = []
    for e in lst.get("ein", []):
        if not (e["aktiv"] or e["rollen"] or (e["art"] == "audio" and e.get("spuren"))):
            continue
        sym = "🎹" if e["art"] == "midi" else "🎤"
        was = e["anschluss"].replace("MIDI · ", "MIDI ").replace("DIN-Buchse", "DIN")
        if e["typ"] not in ("unbekannt",):
            was += f" ({e['typ_text'].split(' /')[0]})"
        teile.append(f"{sym} {was}")
    return " · ".join(teile[:3]) if teile else "noch nichts angeschlossen"


def klang_quelle(lst, settings):
    """Wer lenkt den Klangteppich? → Text für dessen Kopf, z. B. „🎹 MIDI · USB (Tonpercussion erkannt)“"""
    hp = settings.get("handpan_geraet")
    for e in lst.get("ein", []):
        if e["art"] == "midi" and e["name"] == hp:
            return f"{e['anschluss']} ({e['typ_text'].split(' /')[0]}{' erkannt' if e['auto'] else ''})"
    return "noch kein Eingang – Ein- & Ausgänge"
