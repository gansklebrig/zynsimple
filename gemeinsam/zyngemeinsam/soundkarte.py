# -*- coding: utf-8 -*-
"""
zyngemeinsam.soundkarte – der Audio-EINGANG der Soundkarte (ALSA), für alle Apps gleich.

Warum: Steht vor allen Programmen ein Eingangsregler der Soundkarte auf 0 oder aus, kommt in KEINEM Programm Ton vom
Eingang an – egal wie Kanal, Gain und Effekte stehen. Beim Zynthian V5/V5.1 („V5 ADAC“ = HiFiBerry DAC+ADC Pro,
ADC PCM186x) sind das:
  ADC / ADC Left / ADC Right      Eingangspegel (Capture Volume)
  PGA Gain Left / Right           Vorverstärker
  ADC Left Input / Right Input    Eingangswahl: „No Select“ = Eingang ABGEKLEMMT · „VINL1[SE]“ = Klinke (Spitze),
                                  unsymmetrisch – das Richtige für ein normales Instrumentenkabel
Andere Karten haben andere Namen; gelesen wird darum allgemein über `amixer scontents` (alles mit Capture-Pegel,
Capture-Schalter oder einer Eingangswahl).

    stand = eingang_stand()           # → [{"name", "art": pegel|schalter|quelle, "prozent", "an", "wert", "optionen", "zu"}]
    p = pruefen(stand)                # → {"zu": bool, "satz": "…", "gruende": [...]}
    oeffnen(stand)                    # alles „zu“ auf einen sinnvollen Wert (Pegel 0 → 50 %, Schalter an, Quelle VINx1[SE])
    setzen(name, art, wert)           # eine Zeile ändern (+ alsactl store, übersteht den Neustart)
    zeilen(stand)                     # fertige flache Menüzeilen „Soundkarte Eingang: …“

Nie ungefragt laut drehen: pruefen() meldet nur, oeffnen()/setzen() laufen nur auf Tipp. Alles hier ruft Programme
auf (amixer, höchstens 5 s) – nur aus einem Hintergrund-Faden benutzen, nie im Oberflächen-Faden.
In Tests: ZG_AMIXER / ZG_ALSACTL / ZG_APLAY auf Attrappen stellen.
"""
import os
import re
import subprocess
import threading
import time

AMIXER = os.environ.get("ZG_AMIXER", "amixer")
ALSACTL = os.environ.get("ZG_ALSACTL", "alsactl")
APLAY = os.environ.get("ZG_APLAY", "aplay")

RX_QUELLE = re.compile(r"input|capture source|capture mux|eingang", re.I)       # Eingangswahl (Auswahlliste)
RX_NICHT = re.compile(r"mic bias|deemph|dsp|clock|mode", re.I)                   # Auswahllisten, die keine Quelle sind
RX_ZU = re.compile(r"^(no select|none|off|aus|disabled?)$", re.I)               # Quelle „nichts“
VORSCHLAG_PROZENT = 50          # sinnvoller Pegel für Line-Instrumente (Neotone, Synths): ungefähr Mitte
_karte = {"nr": None, "name": "?", "zeit": 0.0}
_sperre = threading.Lock()


def _lauf(args, zeit=5):
    try:
        r = subprocess.run([str(a) for a in args], capture_output=True, text=True, timeout=zeit,
                           stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout
    except Exception as e:
        return 1, str(e)


def karte():
    """→ (nummer, name) der Soundkarte des Zynthian (nicht HDMI); 60 s gemerkt."""
    if _karte["nr"] is not None and time.monotonic() - _karte["zeit"] < 60:
        return _karte["nr"], _karte["name"]
    nr, name = "0", "?"
    c, t = _lauf([APLAY, "-l"], 5)
    for z in t.splitlines():
        m = re.match(r"card (\d+): (\S+) \[(.*?)\]", z)
        if m and "hdmi" not in z.lower() and "vc4" not in z.lower():
            nr, name = m.group(1), m.group(3)
            break
    _karte.update(nr=nr, name=name, zeit=time.monotonic())
    return nr, name


def lesen(text):
    """`amixer scontents` → Liste roher Regler {name, idx, caps, c_prozent[], c_an[], items[], item}."""
    regler, akt = [], None
    for z in text.splitlines():
        m = re.match(r"Simple mixer control '(.*)',(\d+)", z)
        if m:
            akt = {"name": m.group(1), "idx": int(m.group(2)), "caps": "", "c_prozent": [], "c_an": [], "items": [],
                   "item": None, "p_prozent": []}
            regler.append(akt)
            continue
        if akt is None:
            continue
        s = z.strip()
        if s.startswith("Capabilities:"):
            akt["caps"] = s[13:].strip()
        elif s.startswith("Items:"):
            akt["items"] = re.findall(r"'([^']*)'", s[6:])
        elif re.match(r"Item\d+:", s):
            w = re.findall(r"'([^']*)'", s)
            if w and akt["item"] is None:
                akt["item"] = w[0]
        elif ":" in s and "[" in s:
            teil = s.split(":", 1)[1]
            pct = re.search(r"\[(\d+)%\]", teil)
            ist_c = re.match(r"\s*Capture\b", teil) is not None
            if ist_c or ("cvolume" in akt["caps"] and "pvolume" not in akt["caps"] and "Playback" not in teil):
                if pct:
                    akt["c_prozent"].append(int(pct.group(1)))
                if ("cswitch" in akt["caps"] or "cvolume" not in akt["caps"]) and ("[on]" in teil or "[off]" in teil):
                    akt["c_an"].append("[on]" in teil)
            elif pct and re.match(r"\s*Playback\b", teil):
                akt["p_prozent"].append(int(pct.group(1)))
    return regler


def eingang_stand(text=None):
    """→ flache Liste der Eingangsregler. text = Ausgabe von amixer scontents (für Tests); sonst wird amixer gefragt.
    Leere Liste = Karte hat keine Eingangsregler (oder amixer fehlt)."""
    if text is None:
        nr, _ = karte()
        c, text = _lauf([AMIXER, "-c", nr, "scontents"], 5)
        if c != 0:
            return []
    erg = []
    for r in lesen(text):
        name = r["name"]
        if r["items"] and RX_QUELLE.search(name) and not RX_NICHT.search(name):
            zu = r["item"] is not None and bool(RX_ZU.match(r["item"].strip()))
            erg.append({"name": name, "art": "quelle", "wert": r["item"], "optionen": list(r["items"]), "zu": zu,
                        "prozent": None, "an": None})
            continue
        if r["c_prozent"]:
            p = min(r["c_prozent"])
            erg.append({"name": name, "art": "pegel", "prozent": p, "wert": p, "zu": p <= 0, "an": None,
                        "optionen": None, "prozente": list(r["c_prozent"])})
        if r["c_an"] and ("cswitch" in r["caps"] or not r["c_prozent"]):
            an = all(r["c_an"])
            erg.append({"name": name, "art": "schalter", "an": an, "wert": an, "zu": not any(r["c_an"]),
                        "prozent": None, "optionen": None})
    return erg


def pruefen(stand):
    """→ {"zu": bool, "satz": kurzer Grund, "gruende": [...]} – „zu“ heißt: so kommt am Eingang sicher nichts an."""
    gruende = []
    for e in stand or []:
        if not e.get("zu"):
            continue
        if e["art"] == "quelle":
            gruende.append(f"{e['name']} = {e['wert']} (Eingang abgeklemmt)")
        elif e["art"] == "schalter":
            gruende.append(f"{e['name']} aus")
        else:
            gruende.append(f"{e['name']} auf 0 %")
    return {"zu": bool(gruende), "gruende": gruende,
            "satz": ("Soundkarten-Eingang ist zu: " + ", ".join(gruende[:2])) if gruende else
                    ("Soundkarten-Eingang offen" if stand else "Soundkarte ohne Eingangsregler")}


def vorschlag(e):
    """Sinnvoller Wert, um einen „zu“-Eintrag zu öffnen (None = nichts zu tun)."""
    if not e.get("zu"):
        return None
    if e["art"] == "schalter":
        return True
    if e["art"] == "pegel":
        return VORSCHLAG_PROZENT
    opts = [o for o in (e.get("optionen") or []) if not RX_ZU.match(o.strip())]
    for muster in (r"^VIN[LR]?1\[SE\]$", r"1\[SE\]$", r"\[SE\]$", r"line", r"."):
        for o in opts:
            if "+" not in o and re.search(muster, o, re.I):
                return o
    return opts[0] if opts else None


def naechste_quelle(e):
    """Für „antippen = weiter“: die nächste Auswahl der Liste (nach der letzten wieder die erste)."""
    o = e.get("optionen") or []
    if not o:
        return None
    try:
        return o[(o.index(e["wert"]) + 1) % len(o)]
    except ValueError:
        return o[0]


def speichern():
    """alsactl store – damit es den Neustart übersteht (höchstens 10 s)."""
    c, _ = _lauf([ALSACTL, "store"], 10)
    return c == 0


def setzen(name, art, wert, speichern_=True):
    """Eine Zeile ändern. art: pegel (0–100 %) · schalter (True/False) · quelle (Name der Auswahl). → True/False"""
    nr, _ = karte()
    with _sperre:
        if art == "pegel":
            v = max(0, min(100, int(round(float(wert)))))
            c, _ = _lauf([AMIXER, "-c", nr, "sset", name, "capture", f"{v}%"], 5)
        elif art == "schalter":
            c, _ = _lauf([AMIXER, "-c", nr, "sset", name, "cap" if wert else "nocap"], 5)
        elif art == "quelle":
            c, _ = _lauf([AMIXER, "-c", nr, "sset", name, str(wert)], 5)
        else:
            return False
        if c == 0 and speichern_:
            speichern()
    return c == 0


# ---- Empfindlichkeit je Eingang (seit 2.11): Line/Instrument · Mikrofon · Mikrofon schwach --------------------------
# Ein schwaches Mikrofon (dynamisch, ohne Vorverstärker) braucht mehr Verstärkung VOR dem Wandler – das rauscht weniger,
# als hinterher im Mischer hochzudrehen. Stufen als Anteil des Eingangspegels der Karte (PCM186x: −12 … +40 dB →
# 50 % ≈ +14 dB · 75 % ≈ +27 dB · 100 % = +40 dB). Nur auf Tipp oder aus dem Auto-Gain, nie von selbst.
EMPFINDLICHKEIT = [("line", "Line / Instrument", 50), ("mikro", "Mikrofon", 75), ("mikro_schwach", "Mikrofon schwach", 100)]
RX_LINKS, RX_RECHTS = re.compile(r"\bleft\b|\blinks\b", re.I), re.compile(r"\bright\b|\brechts\b", re.I)


def _pegel_fuer(stand, eingang):
    """Die Pegel-Regler, die diesen Eingang (1 = links, 2 = rechts, None = beide) betreffen:
    → [(eintrag, kanal_index oder None für „alle Kanäle des Reglers“)]"""
    erg = []
    for e in stand or []:
        if e.get("art") != "pegel":
            continue
        li, re_ = bool(RX_LINKS.search(e["name"])), bool(RX_RECHTS.search(e["name"]))
        if eingang is None or (li and eingang == 1) or (re_ and eingang == 2):
            erg.append((e, None))
        elif not li and not re_:
            n = len(e.get("prozente") or [])
            erg.append((e, eingang - 1 if n >= 2 else None))
    return erg


def empfindlichkeit(eingang=None, stand=None):
    """→ {"stufe": line|mikro|mikro_schwach, "text", "prozent"} oder None (Karte ohne Eingangspegel)."""
    stand = eingang_stand() if stand is None else stand
    werte = []
    for e, k in _pegel_fuer(stand, eingang):
        ps = e.get("prozente") or [e["prozent"]]
        werte.append(ps[k] if k is not None and k < len(ps) else min(ps))
    if not werte:
        return None
    p = min(werte)
    stufe = min(EMPFINDLICHKEIT, key=lambda s: abs(s[2] - p))
    return {"stufe": stufe[0], "text": stufe[1], "prozent": p}


def empfindlichkeit_setzen(stufe, eingang=None, stand=None):
    """Eingangspegel der Karte für einen Eingang auf eine Stufe stellen. → Liste der Änderungen („Name → 75 %“)."""
    ziel = next((s[2] for s in EMPFINDLICHKEIT if s[0] == stufe), None)
    if ziel is None:
        return []
    stand = eingang_stand() if stand is None else stand
    nr, _ = karte()
    geaendert = []
    with _sperre:
        for e, k in _pegel_fuer(stand, eingang):
            ps = list(e.get("prozente") or [e["prozent"]])
            if k is None or len(ps) < 2:
                wert = f"{ziel}%"
            else:                               # Stereo-Regler: nur diesen Kanal, der andere bleibt
                ps[k] = ziel
                wert = ",".join(f"{x}%" for x in ps)
            c, _ = _lauf([AMIXER, "-c", nr, "sset", e["name"], "capture", wert], 5)
            if c == 0:
                geaendert.append(f"{e['name']} → {ziel} %")
        if geaendert:
            speichern()
    return geaendert


def empfindlicher(eingang=None, stand=None):
    """Eine Stufe hinauf (für das Auto-Gain bei sehr leisem Eingang). → neue Stufe oder None (schon ganz oben / keine Regler)."""
    stand = eingang_stand() if stand is None else stand
    e = empfindlichkeit(eingang, stand)
    if e is None:
        return None
    namen = [s[0] for s in EMPFINDLICHKEIT]
    i = namen.index(e["stufe"])
    if e["prozent"] >= EMPFINDLICHKEIT[i][2] and i + 1 >= len(namen):
        return None
    neu = namen[i + 1] if e["prozent"] >= EMPFINDLICHKEIT[i][2] - 2 else namen[i]
    return neu if empfindlichkeit_setzen(neu, eingang, stand) else None


def oeffnen(stand=None):
    """Alles, was zu ist, auf den Vorschlag stellen (nur auf Tipp!). → Liste „Name → Wert“ der Änderungen."""
    stand = eingang_stand() if stand is None else stand
    geaendert = []
    for e in stand:
        v = vorschlag(e)
        if v is None:
            continue
        if setzen(e["name"], e["art"], v, speichern_=False):
            geaendert.append(f"{e['name']} → {'an' if v is True else (str(v) + ' %' if e['art'] == 'pegel' else v)}")
    if geaendert:
        speichern()
    return geaendert


def zeile_text(e):
    """„Soundkarte Eingang: ADC Left Input = VINL1[SE]“ usw. – für flache Menüzeilen."""
    if e["art"] == "quelle":
        w = e["wert"] + ("  ⚠ abgeklemmt" if e["zu"] else "")
    elif e["art"] == "schalter":
        w = "an" if e["an"] else "AUS ⚠"
    else:
        w = f"{e['prozent']} %" + ("  ⚠" if e["zu"] else "")
    return f"Soundkarte Eingang: {e['name']}", w


def zeilen(stand):
    """Flache Menüzeilen: [{"text", "wert", "art", "name", "zu"}] – Pegel ◀ ▶ (5 %), Schalter/Quelle antippen."""
    erg = []
    for e in stand or []:
        t, w = zeile_text(e)
        erg.append({"text": t, "wert": w, "art": e["art"], "name": e["name"], "zu": e["zu"], "eintrag": e})
    return erg


class Leser:
    """Hält den letzten Stand im Speicher; auffrischen() liest im eigenen Faden. Für Oberflächen: stand() wartet nie."""

    def __init__(self):
        self._stand = None
        self._zeit = 0.0
        self._faden = None
        self.nr = 0                       # zählt jede Änderung (für Signaturen beim Zeichnen)

    def stand(self):
        return self._stand

    def alt(self, sek=5.0):
        return self._stand is None or time.monotonic() - self._zeit > sek

    def auffrischen(self, danach=None, arbeit=None):
        """Im Faden: erst arbeit() (z. B. setzen), dann neu lesen. Läuft schon einer, passiert nichts (→ False)."""
        if self._faden is not None and self._faden.is_alive():
            return False

        def lauf():
            erg = None
            try:
                if arbeit is not None:
                    erg = arbeit()
                self._stand = eingang_stand()
                self._zeit = time.monotonic()
                self.nr += 1
            except Exception as e:
                erg = f"Soundkarte: {e}"
            if danach is not None:
                try:
                    danach(erg)
                except Exception:
                    pass
        self._faden = threading.Thread(target=lauf, name="zg-soundkarte", daemon=True)
        self._faden.start()
        return True
