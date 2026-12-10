# -*- coding: utf-8 -*-
"""
zyngemeinsam.probe – „Probe mitschreiben“: bei einer echten Probe schreibt das Gerät mit, was gespielt und was
weitergeleitet wird. Danach steht ohne jede Beschreibung da, wo die Kette hakt (Handpan → Zynthian → Streichfett,
Audio über Klinke → Soundkarte → Spur → Summe) – auch ohne Internet, als Klartext-Urteil je Kettenglied.

Kein Ton-Mitschnitt, nichts im Ton-Faden: Die Apps melden MIDI ohnehin an midiweg.aktivitaet()/gesendet() (nur
Speicher); hier wird daraus gezählt. Ein Faden je Programm (Mitschreiber) schreibt höchstens alle 2 s eine kleine
Zeile, je Minute eine Zusammenfassung. Ist die Probe aus, kostet er einen Blick auf eine Datei alle 5 s.

Für Apps (alles kehrt sofort zurück, nichts blockiert):
  an()                           läuft eine Probe? (gemerkt, höchstens 1 Dateiblick je Sekunde)
  starten(von, stunden=2)        einschalten – läuft bis beenden() oder höchstens MAX_S (2 Stunden)
  beenden(von, grund)            ausschalten – der Bericht „probe-<Datum>.txt“ entsteht von selbst
  umschalten(von)                Schalter „Probe mitschreiben“
  stand()                        {"an", "seit", "rest_s", "von", "name", "dauer_text"} – für Knopf und Anzeige
  mitschreiber(app, zustand=fn)  EINMAL beim Start der App: Faden, der mitschreibt, solange die Probe läuft.
                                 zustand() → {"fest": {…}, "mess": {…}, "zaehler": {…}} (alles optional):
                                   fest     Zustände – geschrieben wird nur, was sich ändert (Seite, Thru, Spur stumm …)
                                   mess     Messwerte – je Minute kleinster/mittlerer/größter Wert (Pegel in dB …)
                                   zaehler  laufende Zähler – je Minute der Stand (Nachrichten am Eingang …)
  ereignis(art, text)            Bedienung: „seite“, „taste“ (gedrosselt), „programm“, „einstellung“ …
  midi_ein / midi_aus / takt     ruft midiweg selbst auf (aktivitaet, gesendet, takt_melden) – Apps tun nichts dazu
  liste()                        Berichte auf dem Gerät, neuester zuerst
  bericht(name=None)             Urteil als Daten: {"glieder": [{"id", "titel", "stufe", "satz", "was_tun"}],
                                 "ursache", "was_tun", "kopf", "laeuft", "programme": [wie glieder – je weiterem
                                 Programm (Tekk-Maschine, Barden Beats …) eine Zeile im Klartext, seit 2.13]}
  bericht_text(name=None)        der ganze Bericht als Text (Urteil + Verlauf) – so liegt er auch im Diagnose-Repo

Dateien (Ordner ORDNER, Umgebung ZG_PROBE): laeuft.json (Marke – übersteht Programmwechsel und Neustart),
probe-<Datum>.roh (Zeilen, JSON) und nach dem Ende probe-<Datum>.txt. Höchstens MAX_BERICHTE bleiben liegen.
"""
import collections
import json
import os
import threading
import time

from . import DATEN

ORDNER = os.environ.get("ZG_PROBE", os.path.join(DATEN, "probe"))
MARKE = os.path.join(ORDNER, "laeuft.json")
HALTER = os.environ.get("ZG_PROBE_HALTER", "/tmp/zyngemeinsam-probe-geraet")
MAX_S = 2 * 3600                # länger läuft keine Probe (vergessen auszuschalten)
MAX_ROH = 1_500_000             # so groß wird die Mitschrift höchstens (danach nur noch das Ende)
MAX_TEXT = 700_000              # so groß wird ein Bericht höchstens (passt in einen Upload)
MAX_BERICHTE = 8                # so viele Berichte bleiben auf dem Gerät
ROH_JE_MINUTE = 12              # Rohbytes der ersten N Ereignisse je Minute, je Quelle/Ziel
TASTEN_JE_MINUTE = 40           # Tasten/Bedienung: mehr wird nur gezählt
TAKT_AN_S = 2.0                 # so oft schaut der Mitschreiber, solange die Probe läuft
TAKT_AUS_S = 5.0                # … und solange sie aus ist (ein Blick auf eine Datei)
MINUTE_S = 60.0
GERAET_S = 30.0                 # Gerätezustand (Soundkarte, Buchse, Netz …) so oft neu lesen
SIGNAL_DB = -45.0               # darüber kommt ein Instrument an
STILL_DB = -70.0                # darunter: still
NOTEN = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "H"]
PROGRAMME = [("tekk-maschine", "Tekk-Maschine"), ("zynsimple-dj", "DJ-Pult"), ("imres-buehne", "Barden Beats"),
             ("bard-hero", "Bard Hero"), ("zynthian", "Mischpult")]
VERSIONEN = [("Mischpult/DJ-Pult/Zentrale", "zynsimple/VERSION"), ("Tekk-Maschine", "tekk-maschine/VERSION"),
             ("Bard Hero", "bard-hero/VERSION"), ("Barden Beats", "imres/seite/zynthian/VERSION")]
WURZEL = os.environ.get("ZG_PROBE_WURZEL", "/zynthian/zynthian-my-data")
HAT_PROBE = True
HAT_PROGRAMM_ZEILEN = True      # 2.13: der Bericht hat je weiterem Programm eine Zeile im Klartext (u["programme"])
OHNE_ZEILE = ("Mischpult", "DJ-Pult", "Zentrale", "Gerät")      # stehen schon in der Kette
KURZNAME = {"Tekk-Maschine": "Tekk"}
MAX_PROGRAMM_ZEILEN = 4

_sperre = threading.Lock()
_st = {"an": False, "marke": None, "geprueft": 0.0, "mtime": None, "name": None}
_midi = {"ein": {}, "aus": {}}              # seit dem letzten Wegschreiben (je Programm)
_ereignisse = collections.deque(maxlen=400)
_tasten = {"minute": 0, "n": 0, "mehr": 0}
_bericht_cache = {}
_einer = {"m": None}


def notenname(n):
    return f"{NOTEN[n % 12]}{n // 12 - 1}"


def db_text(v):
    return "still" if v is None or v <= STILL_DB else f"{v:.0f} dB".replace("-", "−")


def _uhr(t):
    return time.strftime("%H:%M:%S", time.localtime(t))


# ---------------------------------------------------------------------------------------------------------------
# Marke: an / aus
# ---------------------------------------------------------------------------------------------------------------
def _marke_lesen():
    try:
        with open(MARKE, encoding="utf-8") as f:
            m = json.load(f)
        if isinstance(m, dict) and m.get("name"):
            return m
    except (OSError, ValueError):
        pass
    return None


def _marke_schreiben(m):
    os.makedirs(ORDNER, exist_ok=True)
    tmp = f"{MARKE}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(m, f)
    os.replace(tmp, MARKE)


def _neu_beginnen(name):
    """Eine neue Probe fängt an: Reste einer früheren (im Speicher) weg – aber nichts, was schon zur neuen gehört."""
    if _st["name"] != name:
        _st["name"] = name
        with _sperre:
            _midi["ein"].clear()
            _midi["aus"].clear()
        _ereignisse.clear()


def _pruefen(jetzt=None, sofort=False):
    """Marke höchstens 1×/s ansehen (ein stat); gelesen wird sie nur, wenn sie sich geändert hat."""
    mono = time.monotonic()
    if not sofort and mono - _st["geprueft"] < 1.0:
        return _st["marke"]
    _st["geprueft"] = mono
    try:
        mt = os.stat(MARKE).st_mtime_ns
    except OSError:
        mt = None
    if mt != _st["mtime"]:
        _st["mtime"] = mt
        _st["marke"] = _marke_lesen() if mt is not None else None
        if _st["marke"]:
            _neu_beginnen(_st["marke"]["name"])
    m = _st["marke"]
    jetzt = time.time() if jetzt is None else jetzt
    _st["an"] = bool(m and not m.get("endet") and jetzt < float(m.get("ende", 0)))
    return m


def an():
    """Läuft eine Probe? Billig genug für jeden Takt einer Oberfläche."""
    _pruefen()
    return _st["an"]


def stand(jetzt=None):
    jetzt = time.time() if jetzt is None else jetzt
    m = _pruefen(jetzt)
    if not _st["an"] or not m:
        return {"an": False, "seit": 0, "rest_s": 0, "von": "", "name": "", "dauer_text": ""}
    d = int(jetzt - m["start"])
    return {"an": True, "seit": m["start"], "rest_s": max(0, int(m["ende"] - jetzt)), "von": m.get("von", ""),
            "name": m["name"], "dauer_text": f"{d // 60}:{d % 60:02d}"}


def _im_faden(fn, warten):
    if warten:
        return fn()
    threading.Thread(target=fn, name="zg-probe-marke", daemon=True).start()


def starten(von="App", stunden=None, warten=False, jetzt=None):
    """Probe einschalten. Kehrt sofort zurück (geschrieben wird im Faden); an() kennt den Stand sofort."""
    jetzt = time.time() if jetzt is None else jetzt
    _pruefen(jetzt, sofort=True)
    if _st["an"]:
        return False
    dauer = MAX_S if stunden is None else max(60.0, min(MAX_S, float(stunden) * 3600))
    m = {"name": "probe-" + time.strftime("%Y-%m-%d_%H%M%S", time.localtime(jetzt)), "start": jetzt,
         "ende": jetzt + dauer, "von": von, "endet": 0}
    _neu_beginnen(m["name"])
    _st.update(an=True, marke=m, geprueft=time.monotonic())

    def lauf():
        try:
            abschliessen(jetzt=jetzt, sofort=True)             # eine liegen gebliebene alte Probe erst fertig machen
            _marke_schreiben(m)
            _st["mtime"] = None
            _anhaengen(m["name"], [{"t": round(jetzt, 2), "p": von, "a": "start", "max_s": int(dauer)}])
        except OSError:
            pass
    _im_faden(lauf, warten)
    return True


def beenden(von="App", grund="ausgeschaltet", warten=False, jetzt=None):
    """Probe ausschalten: Die Mitschreiber aller Programme schreiben ihren Rest, danach entsteht der Bericht."""
    jetzt = time.time() if jetzt is None else jetzt
    m = _pruefen(jetzt, sofort=True)
    if not m or m.get("endet"):
        return False
    m = dict(m, endet=jetzt, grund=grund, beendet_von=von)
    _st.update(an=False, marke=m, geprueft=time.monotonic())

    def lauf():
        try:
            _marke_schreiben(m)
            _st["mtime"] = None
        except OSError:
            pass
    _im_faden(lauf, warten)
    return True


def umschalten(von="App", warten=False):
    """→ True, wenn die Probe jetzt läuft."""
    if an():
        beenden(von, warten=warten)
        return False
    starten(von, warten=warten)
    return True


# ---------------------------------------------------------------------------------------------------------------
# Mitschreiben: MIDI (nur Speicher – darf aus dem MIDI-Faden), Bedienung
# ---------------------------------------------------------------------------------------------------------------
def _fach(teil, schluessel):
    f = _midi[teil].get(schluessel)
    if f is None:
        f = _midi[teil][schluessel] = {"noten": 0, "aus": 0, "cc": 0, "andere": 0, "kanaele": {}, "erste": None,
                                       "letzte": None, "clock": 0, "start": 0, "bpm": 0.0, "roh": []}
    return f


def _zaehlen(teil, schluessel, daten, t):
    s = daten[0]
    with _sperre:
        f = _fach(teil, schluessel)
        if s >= 0xF8:
            if s == 0xF8:
                f["clock"] += 1
            elif s in (0xFA, 0xFB, 0xFC):
                f["start"] += 1
            return
        art = s & 0xF0
        k = (s & 0x0F) + 1 if s < 0xF0 else 0
        if art == 0x90 and len(daten) > 2 and daten[2]:
            f["noten"] += 1
            f["kanaele"][k] = f["kanaele"].get(k, 0) + 1
            eintrag = (daten[1], k, round(t, 2))
            if f["erste"] is None:
                f["erste"] = eintrag
            f["letzte"] = eintrag
        elif art in (0x80, 0x90):
            f["aus"] += 1
        elif art == 0xB0:
            f["cc"] += 1
        else:
            f["andere"] += 1
        if len(f["roh"]) < ROH_JE_MINUTE:
            f["roh"].append((round(t, 3), bytes(daten[:8]).hex()))


def midi_ein(anschluss, daten, t=None):
    """MIDI kam an (ganze Nachricht mit Statusbyte). Ruft midiweg.aktivitaet auf – nur Speicher."""
    if _st["an"] and daten:
        _zaehlen("ein", anschluss, daten, time.time() if t is None else t)


def midi_aus(ziel, daten, t=None):
    """MIDI ging an ein Ziel (DIN-Ausgang …). Ruft midiweg.gesendet auf – nur Speicher."""
    if _st["an"] and daten:
        _zaehlen("aus", ziel, daten, time.time() if t is None else t)


def takt(anschluss, bpm=None, t=None):
    """Für Apps, die die Clock selbst zählen (midiweg.takt_melden): Takt kam von hier, ggf. mit Tempo."""
    if not _st["an"]:
        return
    with _sperre:
        f = _fach("ein", anschluss)
        f["clock"] += 1                                # nur „Takt kam“ – die Ticks zählt die App selbst
        if bpm and 20 <= bpm <= 400:
            f["bpm"] = round(float(bpm), 1)


def ereignis(art, text, t=None):
    """Bedienung mitschreiben. „taste“ wird gedrosselt (höchstens TASTEN_JE_MINUTE je Minute, der Rest nur gezählt)."""
    if not _st["an"]:
        return
    t = time.time() if t is None else t
    if art == "taste":
        minute = int(t // 60)
        if minute != _tasten["minute"]:
            _tasten.update(minute=minute, n=0)
        _tasten["n"] += 1
        if _tasten["n"] > TASTEN_JE_MINUTE:
            _tasten["mehr"] += 1
            return
    _ereignisse.append((round(t, 2), str(art), str(text)[:160]))


# ---------------------------------------------------------------------------------------------------------------
# Datei
# ---------------------------------------------------------------------------------------------------------------
def _roh_pfad(name):
    return os.path.join(ORDNER, name + ".roh")


def _text_pfad(name):
    return os.path.join(ORDNER, name + ".txt")


def _anhaengen(name, zeilen):
    """Zeilen in einem Stück anhängen (O_APPEND – mehrere Programme schreiben in dieselbe Datei). Voll = nichts mehr."""
    if not zeilen:
        return 0
    pfad = _roh_pfad(name)
    try:
        if os.path.getsize(pfad) > MAX_ROH:
            return 0
    except OSError:
        os.makedirs(ORDNER, exist_ok=True)
    daten = "".join(json.dumps(z, ensure_ascii=False, separators=(",", ":")) + "\n" for z in zeilen).encode("utf-8")
    fd = os.open(pfad, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        os.write(fd, daten)
    finally:
        os.close(fd)
    return len(daten)


def _roh_lesen(name):
    zeilen = []
    try:
        with open(_roh_pfad(name), encoding="utf-8", errors="replace") as f:
            for z in f:
                try:
                    d = json.loads(z)
                    if isinstance(d, dict) and "a" in d:
                        zeilen.append(d)
                except ValueError:
                    continue
    except OSError:
        pass
    return zeilen


def abschliessen(jetzt=None, sofort=False):
    """Ist die Probe zu Ende (ausgeschaltet oder Zeit um), den Bericht schreiben und aufräumen. Jeder darf das
    aufrufen (Mitschreiber, Zentrale, Seite) – es passiert genau einmal. → Name des neuen Berichts oder None.
    Nach „ausschalten“ wird 2 Takte gewartet, damit jedes Programm seinen Rest noch schreibt (sofort=True: nicht)."""
    jetzt = time.time() if jetzt is None else jetzt
    m = _marke_lesen()
    if not m:
        return None
    endet = float(m.get("endet") or 0)
    schluss = endet or float(m.get("ende", 0))
    if jetzt < schluss or (not sofort and jetzt - schluss < 2 * TAKT_AN_S + 0.5):
        return None
    weg = f"{MARKE}.{os.getpid()}.fertig"
    try:
        os.replace(MARKE, weg)                     # wer die Marke bekommt, schreibt den Bericht
    except OSError:
        return None
    name = m["name"]
    try:
        _anhaengen(name, [{"t": round(endet or float(m.get("ende", jetzt)), 2), "p": m.get("beendet_von", "Zeit"),
                           "a": "ende", "grund": m.get("grund") or f"nach {int((m['ende'] - m['start']) // 60)} min von selbst"}])
        text = _text_bauen(name, _roh_lesen(name), laeuft=False)
        tmp = _text_pfad(name) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, _text_pfad(name))
        try:
            os.remove(_roh_pfad(name))
        except OSError:
            pass
    finally:
        try:
            os.remove(weg)
        except OSError:
            pass
        if (_st["marke"] or {}).get("name") == name:
            _st["mtime"] = -1
    aufraeumen()
    return name


def aufraeumen():
    """Nur die neuesten MAX_BERICHTE behalten; verwaiste Mitschriften (ohne Marke, älter als MAX_S) weg."""
    try:
        namen = sorted(n for n in os.listdir(ORDNER) if n.startswith("probe-"))
    except OSError:
        return 0
    weg = 0
    texte = [n for n in namen if n.endswith(".txt")]
    for n in texte[:-MAX_BERICHTE]:
        try:
            os.remove(os.path.join(ORDNER, n))
            weg += 1
        except OSError:
            pass
    m = _marke_lesen()
    for n in namen:
        if n.endswith(".roh") and not (m and n == m["name"] + ".roh"):
            p = os.path.join(ORDNER, n)
            try:
                if time.time() - os.path.getmtime(p) > MAX_S:
                    os.remove(p)
                    weg += 1
            except OSError:
                pass
    return weg


def liste():
    """Berichte auf dem Gerät, neuester zuerst: [{"name", "zeit", "bytes", "laeuft"}]"""
    erg = []
    m = _pruefen(sofort=True)
    if m and _st["an"]:
        try:
            gr = os.path.getsize(_roh_pfad(m["name"]))
        except OSError:
            gr = 0
        erg.append({"name": m["name"], "zeit": m["start"], "bytes": gr, "laeuft": True})
    try:
        for n in sorted(os.listdir(ORDNER), reverse=True):
            if n.startswith("probe-") and n.endswith(".txt"):
                p = os.path.join(ORDNER, n)
                erg.append({"name": n[:-4], "zeit": os.path.getmtime(p), "bytes": os.path.getsize(p), "laeuft": False})
    except OSError:
        pass
    return erg


# ---------------------------------------------------------------------------------------------------------------
# Gerätezustand (ein Programm schreibt ihn – wer zuerst da ist; die anderen sehen den Halter und lassen es)
# ---------------------------------------------------------------------------------------------------------------
def _datei(pfad, vorgabe=""):
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return vorgabe


def _programm_vorne():
    try:
        from .midi import dienst_aktiv
        for dienst, name in PROGRAMME:
            if dienst_aktiv(dienst):
                return name
    except Exception:
        pass
    return "?"


def _midiweg_fest():
    """Die Einstellungen des MIDI-Wegs als flache Zeilen (jede Änderung daran steht dann im Verlauf)."""
    from . import midiweg
    d = midiweg.lesen()
    erg = {}
    for q in d.get("quellen", []):
        if q["id"] in ("handpan", "keytar") or q.get("anschluss") != "din":
            k = q.get("kanal")
            erg[f"mw.geraet.{q['id']}"] = f"{q.get('anschluss')} · Kanal {'erkennen' if q.get('erkennen') else (k or 'alle')}"
    for z in d.get("ziele", []):
        erg[f"mw.ziel.{z['id']}"] = f"{z.get('anschluss')} · Kanal {z.get('kanal') or 'wie gekommen'}"
    for w in d.get("wege", []):
        erg[f"mw.weg.{w['von']}>{w['nach']}.{w['art']}"] = "an" if w.get("an") else "aus"
    t = midiweg.thru("din", "din", d)
    erg["mw.thru"] = "an" if t.get("an") else "aus"
    erg["mw.thru_kanal_rein"] = t.get("kanal_rein") or 0
    erg["mw.thru_kanal_raus"] = t.get("kanal_raus") or 0
    tk = midiweg.takt(d)
    erg["mw.takt"] = str(tk.get("modus") if isinstance(tk, dict) else tk)
    try:
        erg["mw.takt_durch"] = "an" if midiweg.takt_durch(d) else "aus"
    except Exception:
        pass
    hp = next((q for q in d.get("quellen", []) if q["id"] == "handpan"), None)
    if hp:
        erg["mw.handpan_anschluss"] = hp.get("anschluss") or "din"
        erg["mw.handpan_kanal"] = hp.get("kanal") or 0
    return erg


def _netz_fest():
    erg = {}
    try:
        for n in sorted(os.listdir("/sys/class/net")):
            if n.startswith(("wlan", "eth", "end", "uap")):
                erg[f"netz.{n}"] = _datei(f"/sys/class/net/{n}/operstate", "?")
    except OSError:
        pass
    return erg


def _jack_midi():
    """MIDI-Verbindungen in JACK (jack_lsp -c, höchstens 3 s, nur im Mitschreiber-Faden) → kurze Liste oder None."""
    import re
    import subprocess
    try:
        t = subprocess.run(["jack_lsp", "-c"], capture_output=True, text=True, timeout=3).stdout
    except Exception:
        return None
    erg, port = [], None
    for z in t.splitlines():
        if not z.startswith(" "):
            port = z.strip()
        elif port and re.search(r"midi|ttymidi|a2j", port + z, re.I):
            erg.append(f"{port} → {z.strip()}")
    return sorted(set(erg))[:60]


def geraet_fest(teuer=True):
    """Fester Zustand des Geräts (Zustände, die sich selten ändern). teuer=False lässt alles mit Unterprozess weg."""
    erg = {"programm": _programm_vorne()}
    try:
        erg.update(_midiweg_fest())
    except Exception as e:
        erg["mw.fehler"] = str(e)[:80]
    erg.update(_netz_fest())
    if not teuer:
        return erg
    try:
        from . import midi
        ov = midi.overlay_midi_uart()
        erg["din.baud"] = ("Overlay midi-uart: 38400 eingestellt = 31250 an der Buchse" if ov else
                           "kein Overlay: echte 31250 nötig" if ov is False else "config.txt nicht lesbar")
        halter = midi.tty_benutzer(midi.DIN, ich=-1)
        erg["din.halter"] = ", ".join(sorted({n for _, n in halter})) or "niemand"
        st = midi.stand_lesen()
        erg["verteiler"] = "läuft" if st else "aus"
        if st:
            erg["verteiler.din"] = "offen" if st.get("din_offen") else "zu"
    except Exception as e:
        erg["din.fehler"] = str(e)[:80]
    try:
        from . import soundkarte
        sk = soundkarte.eingang_stand()
        pr = soundkarte.pruefen(sk)
        erg["sk.zu"] = "ja" if pr["zu"] else "nein"
        erg["sk.satz"] = pr["satz"]
        for e in sk:
            erg[f"sk.{e['name']}.{e['art']}"] = (f"{e['prozent']} %" if e["art"] == "pegel" else
                                                "an" if e["wert"] is True else "aus" if e["wert"] is False else str(e["wert"]))
    except Exception as e:
        erg["sk.fehler"] = str(e)[:80]
    try:
        from . import buehne
        st, satz = buehne._unterspannung()
        erg["strom"] = satz
    except Exception:
        pass
    j = _jack_midi()
    if j is not None:
        erg["jack.midi"] = j
    for titel, rel in VERSIONEN:
        v = _datei(os.path.join(WURZEL, rel))
        if v:
            erg[f"version.{titel}"] = v
    try:
        from . import version
        erg["version.zyngemeinsam"] = version()
    except Exception:
        pass
    return erg


class _Cpu:
    """Auslastung zwischen zwei Blicken in /proc/stat (kein Warten)."""

    def __init__(self):
        self.alt = None

    def lesen(self):
        try:
            with open("/proc/stat", encoding="ascii") as f:
                w = [int(x) for x in f.readline().split()[1:]]
            neu = (sum(w), w[3] + (w[4] if len(w) > 4 else 0))
        except (OSError, ValueError, IndexError):
            return None
        alt, self.alt = self.alt, neu
        if alt is None or neu[0] <= alt[0]:
            return None
        return round(100.0 * (1 - (neu[1] - alt[1]) / (neu[0] - alt[0])), 1)


# ---------------------------------------------------------------------------------------------------------------
# Mitschreiber – ein Faden je Programm
# ---------------------------------------------------------------------------------------------------------------
class Mitschreiber(threading.Thread):
    def __init__(self, app="App", zustand=None, geraet=True, geraet_fest_fn=None, uhr=None):
        super().__init__(name="zg-probe", daemon=True)
        self.app = app
        self.zustand = zustand
        self.geraet = geraet
        self._geraet_fest = geraet_fest_fn or geraet_fest
        self._uhr = uhr or time.time
        self._stopp = threading.Event()
        self._fuer = None             # Name der Probe, für die gerade geschrieben wird
        self._erledigt = None         # diese Probe ist für dieses Programm abgeschlossen
        self._zuruecksetzen()
        self.fehler = None

    def _zuruecksetzen(self):
        self._fest = {}
        self._gfest = {}
        self._mess = {}
        self._zaehler = {}
        self._minute = 0.0
        self._geraet_zeit = 0.0
        self._cpu = _Cpu()
        self._zaehler_start = False
        self._aufwand = {"cpu": 0.0, "schritte": 0, "bytes": 0, "start": 0.0}

    def stop(self):
        self._stopp.set()

    def run(self):
        while not self._stopp.is_set():
            try:
                aktiv = self.schritt()
            except Exception as e:                # ein Fehler hier darf nie ein Programm stören
                self.fehler, aktiv = str(e), False
            self._stopp.wait(TAKT_AN_S if aktiv else TAKT_AUS_S)

    # -- ein Takt -------------------------------------------------------------------------------------------
    def schritt(self, jetzt=None):
        """→ True, solange eine Probe läuft. Für Tests von Hand aufrufbar (jetzt = Uhrzeit)."""
        jetzt = self._uhr() if jetzt is None else jetzt
        m = _pruefen(jetzt, sofort=True)
        if not m:
            if self._fuer:
                self._fuer = None
            return False
        if self._erledigt == m["name"] or (not _st["an"] and self._fuer != m["name"]):
            self._erledigt = m["name"]                 # zu Ende (oder erst danach dazugekommen): nur noch der Bericht fehlt
            if self._uhr is time.time:
                abschliessen()
            return False
        t0 = time.thread_time()
        zeilen = []
        if self._fuer != m["name"]:
            self._fuer = m["name"]
            self._zuruecksetzen()
            self._minute = jetzt
            self._aufwand["start"] = jetzt
            self._zaehler_start = True
            zeilen.append({"t": round(jetzt, 2), "p": self.app, "a": "dabei"})
        laeuft = _st["an"]
        if laeuft:
            self._app_lesen(jetzt, zeilen)
            if self.geraet and self._halter(jetzt):
                self._geraet_lesen(jetzt, zeilen)
            if self._zaehler_start and self._zaehler:          # Stand der Zähler beim Einstieg (seit 2.13): sonst fehlte in der
                self._zaehler_start = False                    # Differenz alles aus der ersten Minute (Lücken, Thru, Eingang)
                zeilen.append({"t": round(jetzt, 2), "p": self.app, "a": "mess", "mess": {},
                               "zaehler": {k: v for k, v in self._zaehler.items() if v is not None}})
        while _ereignisse:
            t, art, text = _ereignisse.popleft()
            zeilen.append({"t": t, "p": self.app, "a": "ereignis", "art": art, "text": text})
        if not laeuft or jetzt - self._minute >= MINUTE_S:
            self._minute_schreiben(jetzt, zeilen)
        if not laeuft:
            a = self._aufwand
            a["cpu"] += time.thread_time() - t0
            zeilen.append({"t": round(jetzt, 2), "p": self.app, "a": "aufwand", "cpu_s": round(a["cpu"], 3),
                           "schritte": a["schritte"], "bytes": a["bytes"], "dauer_s": int(jetzt - a["start"])})
            try:
                _anhaengen(m["name"], zeilen)
            except OSError:
                pass
            self._fuer, self._erledigt = None, m["name"]
            self._fertig_machen(jetzt)
            return False
        try:
            self._aufwand["bytes"] += _anhaengen(m["name"], zeilen)
        except OSError as e:
            self.fehler = str(e)
        self._aufwand["schritte"] += 1
        self._aufwand["cpu"] += time.thread_time() - t0
        return True

    def _fertig_machen(self, jetzt):
        """Bericht schreiben, sobald alle ihren Rest geschrieben haben (im eigenen kurzen Faden – nie warten)."""
        def lauf():
            for _ in range(6):
                if abschliessen() or not _marke_lesen():
                    return
                self._stopp.wait(TAKT_AN_S)
        if self._uhr is time.time:
            threading.Thread(target=lauf, name="zg-probe-ende", daemon=True).start()

    def _aenderungen(self, alt, neu):
        d = {k: v for k, v in neu.items() if alt.get(k) != v}
        alt.update(d)
        return d

    def _app_lesen(self, jetzt, zeilen):
        if self.zustand is None:
            return
        try:
            z = self.zustand() or {}
        except Exception as e:
            z = {"fest": {"zustand_fehler": str(e)[:100]}}
        d = self._aenderungen(self._fest, z.get("fest") or {})
        if d:
            zeilen.append({"t": round(jetzt, 2), "p": self.app, "a": "fest", "neu": d})
        self._messen(z.get("mess") or {})
        self._zaehler.update(z.get("zaehler") or {})

    def _messen(self, werte):
        for k, v in werte.items():
            if v is None:
                continue
            m = self._mess.get(k)
            if m is None:
                self._mess[k] = [v, v, v, 1]
            else:
                m[0], m[1], m[2], m[3] = min(m[0], v), m[1] + v, max(m[2], v), m[3] + 1

    def _halter(self, jetzt):
        """Nur EIN Programm schreibt den Gerätezustand: wer die Halter-Datei frisch hält."""
        ich = str(os.getpid())
        try:
            alter = time.time() - os.path.getmtime(HALTER)
            wer = _datei(HALTER)
        except OSError:
            alter, wer = 1e9, ""
        if wer == ich and alter < 3600:
            try:
                os.utime(HALTER)
            except OSError:
                pass
            return True
        if alter < 4 * TAKT_AN_S and wer and os.path.exists(f"/proc/{wer}"):
            return False
        try:
            with open(HALTER, "w", encoding="ascii") as f:
                f.write(ich)
        except OSError:
            pass
        return True

    def _geraet_lesen(self, jetzt, zeilen):
        from . import buehne
        teuer = jetzt - self._geraet_zeit >= GERAET_S
        if teuer:
            self._geraet_zeit = jetzt
        try:
            fest = self._geraet_fest(teuer)
        except Exception as e:
            fest = {"geraet_fehler": str(e)[:100]}
        d = self._aenderungen(self._gfest, fest)
        if d:
            zeilen.append({"t": round(jetzt, 2), "p": "Gerät", "a": "fest", "neu": d})
        self._messen({"g.last": self._cpu.lesen(), "g.waerme": buehne.waerme()})
        if teuer:
            try:
                self._zaehler["g.aussetzer"] = buehne.xruns()
                self._messen({"g.speicher_mb": buehne.speicher_frei_mb()})
            except Exception:
                pass

    def _minute_schreiben(self, jetzt, zeilen):
        self._minute = jetzt
        with _sperre:
            ein, aus = _midi["ein"], _midi["aus"]
            _midi["ein"], _midi["aus"] = {}, {}
        if ein or aus:
            zeilen.append({"t": round(jetzt, 2), "p": self.app, "a": "midi", "ein": ein, "aus": aus})
        if self._mess or self._zaehler:
            mess = {k: [round(m[0], 1), round(m[1] / m[3], 1), round(m[2], 1)] for k, m in self._mess.items()}
            zeilen.append({"t": round(jetzt, 2), "p": self.app, "a": "mess", "mess": mess,
                           "zaehler": {k: v for k, v in self._zaehler.items() if v is not None}})
            self._mess = {}
        if _tasten["mehr"]:
            zeilen.append({"t": round(jetzt, 2), "p": self.app, "a": "ereignis", "art": "taste",
                           "text": f"… und {_tasten['mehr']} weitere Tasten (nur gezählt)"})
            _tasten["mehr"] = 0


def mitschreiber(app="App", zustand=None, geraet=True):
    """EIN Mitschreiber je Programm (nochmal aufrufen ändert nur die Zustands-Funktion). Startet den Faden."""
    m = _einer["m"]
    if m is None or not m.is_alive():
        m = _einer["m"] = Mitschreiber(app, zustand, geraet)
        m.start()
    elif zustand is not None:
        m.zustand = zustand
    return m


# ---------------------------------------------------------------------------------------------------------------
# Auswertung – ohne Internet, aus der Mitschrift
# ---------------------------------------------------------------------------------------------------------------
def _glied(gid, titel, stufe, satz, was_tun=""):
    return {"id": gid, "titel": titel, "stufe": stufe, "satz": str(satz), "was_tun": str(was_tun or ""),
            "zeichen": {"gruen": "✓", "gelb": "!", "rot": "✗"}.get(stufe, "·")}


def _kanaele_text(kanaele):
    k = sorted(kanaele.items(), key=lambda e: -e[1])
    if not k:
        return ""
    if len(k) == 1:
        return f"auf Kanal {k[0][0]}"
    return "auf Kanal " + ", ".join(f"{a} ({n}×)" for a, n in k[:4])


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _fest_wert(v):
    """Zustände sind Text oder Zahl; Listen (JACK-Verbindungen) bleiben Listen aus Text."""
    if isinstance(v, list):
        return [str(x) for x in v[:80]]
    return v if _zahl(v) or isinstance(v, str) else str(v)


def _summe(s, teil, schl, f):
    z = s[teil].setdefault(str(schl), {"noten": 0, "aus": 0, "cc": 0, "andere": 0, "kanaele": {}, "erste": None,
                                       "letzte": None, "clock": 0, "start": 0, "bpm": [], "roh": []})
    for k in ("noten", "aus", "cc", "andere", "clock", "start"):
        z[k] += int(f.get(k) or 0)
    for k, n in (f.get("kanaele") or {}).items():
        z["kanaele"][int(k)] = z["kanaele"].get(int(k), 0) + int(n)
    for k, besser in (("erste", lambda neu, alt: neu[2] < alt[2]), ("letzte", lambda neu, alt: neu[2] >= alt[2])):
        e = f.get(k)
        if e and len(e) == 3 and all(_zahl(x) for x in e) and (z[k] is None or besser(e, z[k])):
            z[k] = [int(e[0]), int(e[1]), e[2]]
    if _zahl(f.get("bpm")) and f["bpm"] > 0:
        z["bpm"].append(float(f["bpm"]))


def _sammeln_zeile(s, z):
    a, t, p = z.get("a"), z.get("t", 0), str(z.get("p", ""))
    if not _zahl(t):
        t = 0
    if t and (s["start"] is None or t < s["start"]):
        s["start"] = t
    if t and (s["ende"] is None or t > s["ende"]):
        s["ende"] = t
    je = _je_programm(s, p) if a in ("dabei", "midi", "fest", "mess", "ereignis") else None
    if a == "start":
        s["von"] = p
    elif a == "dabei":
        s["dabei"].add(p)
    elif a == "ende":
        s["grund"] = str(z.get("grund", ""))
    elif a == "midi":
        s["midi_von"].add(p)
        for schl, f in (z.get("ein") or {}).items():
            _summe(s, "ein", schl, f)
            if je is not None:
                _summe(je, "ein", schl, f)
        for schl, f in (z.get("aus") or {}).items():
            _summe(s, "aus", schl, f)
            if je is not None:
                _summe(je, "aus", schl, f)
            if schl == "din":
                s["aus_von"].add(p)
    elif a == "fest":
        for k, v in (z.get("neu") or {}).items():
            v = _fest_wert(v)
            if je is not None:
                je["fest"][k] = v
                je["verlauf"].setdefault(k, []).append(v)
            s["verlauf"].setdefault(k, []).append((t, v))
            s["fest"][k] = v
            if k == "programm" and (not s["programme"] or s["programme"][-1][1] != str(v)):
                s["programme"].append((t, str(v)))
    elif a == "mess":
        for k, m in (z.get("mess") or {}).items():
            if not (isinstance(m, list) and len(m) == 3 and all(_zahl(x) for x in m)):
                continue
            e = s["mess"].get(k)
            if e is None:
                s["mess"][k] = [m[0], m[1], m[2], 1]
            else:
                e[0], e[1], e[2], e[3] = min(e[0], m[0]), e[1] + m[1], max(e[2], m[2]), e[3] + 1
            if je is not None:
                e = je["mess"].get(k)
                if e is None:
                    je["mess"][k] = [m[0], m[1], m[2], 1]
                else:
                    e[0], e[1], e[2], e[3] = min(e[0], m[0]), e[1] + m[1], max(e[2], m[2]), e[3] + 1
        for k, v in (z.get("zaehler") or {}).items():
            if _zahl(v):
                e = s["zaehler"].setdefault(k, [v, v])
                e[1] = v
                if je is not None:
                    e = je["zaehler"].setdefault(k, [v, v])
                    e[1] = v
    elif a == "ereignis":
        s["ereignisse"].append((t, p, str(z.get("art", "")), str(z.get("text", ""))))
        if je is not None and str(z.get("art", "")) == "fehler":
            je["fehler"].append(str(z.get("text", "")))
    elif a == "aufwand":
        s["aufwand"].append((p, float(z.get("cpu_s") or 0), int(z.get("dauer_s") or 0), int(z.get("bytes") or 0),
                             int(z.get("schritte") or 0)))


def _je_programm(s, p):
    """Eigene Summen für jedes weitere Programm (Tekk-Maschine, Barden Beats, Bard Hero …): daraus wird im Bericht
    je Programm EINE Zeile im Klartext. Mehrere Prozesse eines Programms („Tekk-Maschine/Ton“) zählen zusammen.
    Mischpult, DJ-Pult, Zentrale und der Gerätezustand stehen schon in der Kette – für sie gibt es keine Zeile."""
    name = p.split("/")[0].strip()
    if not name or name in OHNE_ZEILE:
        return None
    je = s["je"].get(name)
    if je is None:
        je = s["je"][name] = {"ein": {}, "aus": {}, "fest": {}, "verlauf": {}, "mess": {}, "zaehler": {}, "fehler": []}
    return je


def sammeln(zeilen):
    """Mitschrift → Summen: MIDI je Quelle/Ziel, Zustände (Verlauf und letzter Stand), Messwerte, Zähler, Ereignisse.
    Eine beschädigte Zeile (Stromausfall mitten im Schreiben) wird übersprungen – nie ein Fehler."""
    s = {"ein": {}, "aus": {}, "fest": {}, "verlauf": {}, "mess": {}, "zaehler": {}, "ereignisse": [], "start": None,
         "ende": None, "grund": "", "programme": [], "aufwand": [], "midi_von": set(), "dabei": set(), "von": "",
         "aus_von": set(), "je": {}}
    for z in zeilen:
        try:
            _sammeln_zeile(s, z)
        except (TypeError, ValueError, KeyError, IndexError, AttributeError):
            continue
    return s


def _war(s, schluessel, wert):
    return any(v == wert for _, v in s["verlauf"].get(schluessel, []))


def _ziel_text(z):
    return "DIN" if z == "din" else f"„{z}“"


def programm_zeile(name, je, hp_an="din"):
    """Was ein weiteres Programm (Tekk-Maschine, Barden Beats …) mitgeschrieben hat – als EINE Zeile im Klartext:
    „Handpan-Noten kamen an: 212 auf Kanal 1 · Clock von TR-8S: ja, 124 BPM · weitergegeben an DIN: 212 Noten · Ton: JACK
    da, 0 Lücken, Spitze −6 dB“. Namen, die dafür gelesen werden (alle freiwillig): fest `ton` (Text; beginnt er mit
    „weg“, ist der Ton weg), `takt_von` (Name der Takt-Quelle) · mess `summe_db`, `tempo_bpm` · zaehler `luecken`, `thru_n`
    · Ereignisse der Art „fehler“. → Glied wie in der Kette (id, titel, stufe, satz, was_tun, zeichen)."""
    f, teile, stufe, was = je["fest"], [], "offen", ""
    hp = je["ein"].get(hp_an) or {}
    noten_alle = sum(v.get("noten", 0) for v in je["ein"].values())
    if hp.get("noten"):
        teile.append(f"Handpan-Noten kamen an: {hp['noten']} {_kanaele_text(hp['kanaele'])}".strip())
    for k, v in sorted(je["ein"].items()):
        if k != hp_an and v.get("noten"):
            teile.append(f"Noten von „{k}“: {v['noten']} {_kanaele_text(v['kanaele'])}".strip())
    if not noten_alle:
        teile.append("keine Noten angekommen")
    takt_q = [(k, v) for k, v in je["ein"].items() if v.get("clock")]
    tempo = je["mess"].get("tempo_bpm")
    if takt_q:
        k, v = max(takt_q, key=lambda e: e[1]["clock"])
        bpm = (sum(v["bpm"]) / len(v["bpm"])) if v["bpm"] else (tempo[1] / tempo[3] if tempo else 0)
        teile.append(f"Clock von {f.get('takt_von') or '„' + k + '“'}: ja" + (f", {bpm:.0f} BPM" if bpm else ""))
    else:
        teile.append("Clock: nein" + (f" (eigener Takt, {tempo[1] / tempo[3]:.0f} BPM)" if tempo else ""))
    raus = [(k, v) for k, v in sorted(je["aus"].items()) if v.get("noten")]
    for k, v in raus:
        teile.append(f"weitergegeben an {_ziel_text(k)}: {v['noten']} Noten")
    thru = je["zaehler"].get("thru_n")
    if not raus and thru and thru[1] - thru[0] > 0:
        teile.append(f"weitergegeben: {thru[1] - thru[0]} Nachrichten")
    elif not raus and noten_alle:
        teile.append("nichts weitergegeben")
    ton, lu, su = [], je["zaehler"].get("luecken"), je["mess"].get("summe_db")
    ton_weg = str(f.get("ton", "")).startswith("weg")
    war_weg = any(str(v).startswith("weg") for v in je["verlauf"].get("ton", []))
    if f.get("ton"):
        ton.append(str(f["ton"]) + (" (zwischendurch weg)" if war_weg and not ton_weg else ""))
    luecken = (lu[1] - lu[0]) if lu else None
    if luecken is not None:
        ton.append(f"{luecken} Lücken")
    if su:
        ton.append(f"Spitze {db_text(su[2])}")
    if ton:
        teile.append("Ton: " + ", ".join(ton))
    if je["fehler"]:
        teile.append(f"{len(je['fehler'])} Fehler: {je['fehler'][-1][:70]}")
    if ton_weg:
        stufe, was = "rot", "Der Ton war am Ende weg – Programm neu starten; kommt es wieder: Bericht senden."
    elif je["fehler"] or war_weg or (luecken or 0) > 0:
        stufe, was = "gelb", "Im Verlauf unten stehen die Zeitpunkte – Bericht senden (Alle Meldungen senden)."
    elif noten_alle or takt_q or (su and su[2] > -60.0):
        stufe = "gruen"
    return _glied("programm:" + name, KURZNAME.get(name, name), stufe, " · ".join(teile), was)


def auswerten(zeilen, laeuft=False):
    """Mitschrift → Urteil je Kettenglied + „Wahrscheinliche Ursache / Was tun“. Reine Rechnung (Tests)."""
    s = sammeln(zeilen)
    f, g = s["fest"], []
    hp_an = str(f.get("mw.handpan_anschluss") or "din")
    hp = s["ein"].get(hp_an) or {}
    hat_app = bool(s["midi_von"]) or bool(s["dabei"] - {"Zentrale"})
    ein_zahl = s["zaehler"].get("ein_din")
    ein_delta = (ein_zahl[1] - ein_zahl[0]) if ein_zahl else 0
    noten = hp.get("noten", 0)

    # 1 – Handpan-MIDI kam an
    if noten:
        e, l = hp["erste"], hp["letzte"]
        satz = f"ja, {noten} Noten {_kanaele_text(hp['kanaele'])}"
        if e and l:
            satz += f" (erste {notenname(e[0])} um {_uhr(e[2])}, letzte {notenname(l[0])} um {_uhr(l[2])})"
        g.append(_glied("handpan_midi", "Handpan-MIDI kam an", "gruen", satz))
    elif hp.get("cc") or hp.get("andere") or hp.get("aus") or ein_delta > 0:
        n = (hp.get("cc", 0) + hp.get("andere", 0) + hp.get("aus", 0)) or ein_delta
        g.append(_glied("handpan_midi", "Handpan-MIDI kam an", "gelb", f"nur {n} Nachrichten, aber keine einzige Note",
                        "An der Handpan prüfen, ob sie Noten sendet (MIDI-Ausgabe an, richtiger Modus)."))
    elif not hat_app:
        g.append(_glied("handpan_midi", "Handpan-MIDI kam an", "offen", "unbekannt – das Programm vorne hat kein MIDI "
                        "mitgeschrieben", "Die Probe im Mischpult laufen lassen (oder das Programm aktualisieren)."))
    else:
        halter = f.get("din.halter")
        if hp_an == "din" and halter == "niemand":
            was = "Niemand liest die DIN-Buchse (ttymidi/Verteiler läuft nicht) – Gerät neu starten; kommt es wieder: Bericht senden."
        elif f.get("mithoerer") == "nein":
            was = "Der MIDI-Mithörer des Mischpults lief nicht (JACK) – Mischpult neu starten."
        elif hp_an == "din":
            was = ("Kabel prüfen: Handpan MIDI OUT → Zynthian MIDI IN (nicht OUT/THRU), Stecker ganz drin; an der Handpan "
                   "die MIDI-Ausgabe einschalten.")
        else:
            was = f"Die Handpan ist auf „{hp_an}“ gestellt – steckt sie wirklich dort? Sonst im MIDI-Weg auf DIN stellen."
        g.append(_glied("handpan_midi", "Handpan-MIDI kam an", "rot",
                        f"nein – kein einziges MIDI am Eingang „{hp_an}“" + (f" (Buchse hält: {halter})" if halter else ""), was))

    # 2 – weitergeleitet an DIN-Out
    aus = s["aus"].get("din") or {}
    thru_z = s["zaehler"].get("thru_n")
    thru_delta = (thru_z[1] - thru_z[0]) if thru_z else 0
    gesendet = aus.get("noten", 0)
    thru = f.get("mw.thru")
    k_rein = f.get("mw.thru_kanal_rein") if _zahl(f.get("mw.thru_kanal_rein")) else 0
    if gesendet or thru_delta > 0:
        satz = (f"ja, {gesendet} Noten {_kanaele_text(aus.get('kanaele') or {})}" if gesendet else
                f"ja, {thru_delta} Nachrichten")
        stufe, was = "gruen", ""
        if noten and gesendet and gesendet < noten * 0.5:
            stufe = "gelb"
            satz += f" – aber nur {gesendet} von {noten}"
            was = ("Thru war zeitweise aus oder der Kanal passte nicht immer" if _war(s, "mw.thru", "aus") or k_rein else
                   "Ein Teil ging nicht weiter – Verlauf unten ansehen")
        if s["aus_von"] <= {"Mischpult"} and f.get("thru_nach") == "nichts" and f.get("thru_direkt") in (None, "", "nein") \
                and f.get("verteiler") != "läuft":
            stufe, was = "rot", "MIDI-Weg öffnen und die Linie Handpan → Streichfett einmal aus- und wieder antippen."
            satz = "nein – Thru war an, aber der Ausgang war mit keiner Buchse verbunden"
        g.append(_glied("thru", "weitergeleitet an DIN-Out", stufe, satz, was))
    elif not noten:
        g.append(_glied("thru", "weitergeleitet an DIN-Out", "offen",
                        "nichts weiterzuleiten (es kam kein Ton der Handpan)" if hat_app else "unbekannt"))
    else:
        spiel_k = max(hp["kanaele"].items(), key=lambda e: e[1])[0] if hp.get("kanaele") else 0
        if thru == "aus":
            satz, was = "nein – Thru war aus", "MIDI-Weg (PAD): die Linie Handpan → Streichfett antippen, bis sie leuchtet."
        elif k_rein and spiel_k and k_rein != spiel_k:
            satz = f"nein – Thru lässt nur Kanal {k_rein} durch, die Handpan spielt auf Kanal {spiel_k}"
            was = f"MIDI-Weg: Handpan halten → Kanal {spiel_k} oder „alle“ wählen."
        elif f.get("thru_nach") == "nichts" and f.get("thru_direkt") in (None, "", "nein"):
            satz = "nein – Thru war an, aber der Ausgang war mit keiner Buchse verbunden"
            was = "MIDI-Weg öffnen und die Linie Handpan → Streichfett einmal aus- und wieder antippen; sonst Bericht senden."
        else:
            satz, was = "nein – Thru war an, trotzdem ging nichts hinaus", "Bericht senden (Alle Meldungen senden) – der Verlauf unten zeigt die Verbindungen."
        g.append(_glied("thru", "weitergeleitet an DIN-Out", "rot", satz, was))

    # 3 – Takt
    takt_q = [(k, v) for k, v in s["ein"].items() if v.get("clock")]
    if takt_q:
        k, v = max(takt_q, key=lambda e: e[1]["clock"])
        bpm = f" · etwa {sum(v['bpm']) / len(v['bpm']):.0f} BPM" if v["bpm"] else ""
        g.append(_glied("takt", "Takt (MIDI-Clock)", "gruen", f"kam von „{k}“{bpm}"))
    else:
        ext = f.get("mw.takt") == "extern"
        g.append(_glied("takt", "Takt (MIDI-Clock)", "gelb" if ext and hat_app else "offen",
                        "kein Takt gekommen" + (" – eingestellt ist „Takt von außen“" if ext else ""),
                        "TR-8S einschalten und starten (oder im MIDI-Weg den Takt umstellen)." if ext and hat_app else ""))

    # 4 – Soundkarte
    if _war(s, "sk.zu", "ja"):
        immer = f.get("sk.zu") == "ja"
        g.append(_glied("soundkarte", "Soundkarten-Eingang", "rot" if immer else "gelb",
                        (f.get("sk.satz") if immer else "war zeitweise zu, am Ende offen") or "war zu",
                        "Bühnen-Check → Eingang → „Eingang öffnen“ antippen." if immer else ""))
    elif "sk.zu" in f:
        g.append(_glied("soundkarte", "Soundkarten-Eingang", "gruen", "offen"))
    else:
        g.append(_glied("soundkarte", "Soundkarten-Eingang", "offen", "nicht gelesen"))

    # 5 – Audio roh am Eingang
    roh = s["mess"].get("eingang_roh_db")
    if roh is None:
        g.append(_glied("audio_ein", "Audio am Eingang (roh)", "offen", "nicht gemessen (nur das Mischpult misst an der Buchse)"))
    elif roh[2] > SIGNAL_DB:
        g.append(_glied("audio_ein", "Audio am Eingang (roh)", "gruen", f"ja – bis {db_text(roh[2])}"))
    elif roh[2] > STILL_DB:
        g.append(_glied("audio_ein", "Audio am Eingang (roh)", "gelb", f"nur {db_text(roh[2])} – eher Rauschen als ein Instrument",
                        "Lautstärke an der Handpan aufdrehen, Klinkenkabel prüfen; Eingang empfindlicher stellen (Bühnen-Check → Eingang)."))
    else:
        g.append(_glied("audio_ein", "Audio am Eingang (roh)", "rot", "nichts – die Buchse blieb still",
                        "Klinkenkabel Handpan → Eingang des Zynthian prüfen (richtige Buchse, Lautstärke an der Handpan)."))

    # 6 – Spur der Handpan
    if "spur" not in f:
        g.append(_glied("spur", "Handpan-Spur", "offen", "nicht gelesen"))
    elif f.get("spur") == "keine":
        g.append(_glied("spur", "Handpan-Spur", "rot", "keine Spur hört auf den Eingang",
                        "Bühnen-Check → Eingang → „Eingang öffnen“ legt die Spur „Handpan“ an."))
    else:
        stumm, leise = f.get("spur_stumm") == "ja", f.get("spur_fader_unten") == "ja"
        sp = s["mess"].get("spur_db")
        pegel = f" · Pegel bis {db_text(sp[2])}" if sp else ""
        if stumm or leise:
            g.append(_glied("spur", "Handpan-Spur", "rot", f"Spur „{f['spur']}“ – stumm: {'ja' if stumm else 'nein'} · "
                            f"Fader ganz unten: {'ja' if leise else 'nein'}{pegel}",
                            "M an der Spur antippen bzw. Fader hochziehen (oder „Eingang öffnen“)."))
        else:
            war = _war(s, "spur_stumm", "ja")
            g.append(_glied("spur", "Handpan-Spur", "gelb" if war else "gruen",
                            f"Spur „{f['spur']}“ – stumm: nein{' (zwischendurch ja)' if war else ''} · Fader {f.get('spur_fader', '?')}{pegel}"))

    # 7 – Summe
    su = s["mess"].get("summe_db")
    if su is None:
        g.append(_glied("summe", "Summe (Ausgang)", "offen", "nicht gemessen"))
    elif su[2] > -60.0:
        g.append(_glied("summe", "Summe (Ausgang)", "gruen", f"Ton ging hinaus – bis {db_text(su[2])}"))
    else:
        g.append(_glied("summe", "Summe (Ausgang)", "gelb", "blieb die ganze Zeit still", "Fader der Summe und die Spuren prüfen."))

    # 8 – Gerät
    xr = s["zaehler"].get("g.aussetzer")
    xd = (xr[1] - xr[0]) if xr else None
    last, warm = s["mess"].get("g.last"), s["mess"].get("g.waerme")
    teile = [f"Ton-Aussetzer: {xd if xd is not None else '?'}"]
    if last:
        teile.append(f"Last im Mittel {last[1] / last[3]:.0f} %, höchstens {last[2]:.0f} %")
    if warm:
        teile.append(f"bis {warm[2]:.0f} °C")
    if f.get("strom"):
        teile.append(str(f["strom"]))
    stufe = "gruen"
    if (xd or 0) > 0 or (warm and warm[2] >= 80) or "JETZT" in str(f.get("strom", "")):
        stufe = "rot" if (xd or 0) > 20 or (warm and warm[2] >= 85) else "gelb"
    g.append(_glied("geraet", "Gerät", stufe, " · ".join(teile),
                    "Aussetzer/Wärme/Strom im Verlauf ansehen – Netzteil und Lüftung prüfen." if stufe != "gruen" else ""))

    # Wahrscheinliche Ursache: der erste rote Punkt je Kette (MIDI, Audio)
    rot = {x["id"]: x for x in g if x["stufe"] == "rot"}
    midi_rot = next((rot[i] for i in ("handpan_midi", "thru") if i in rot), None)
    audio_rot = next((rot[i] for i in ("soundkarte", "audio_ein", "spur") if i in rot), None)
    ursachen = [x for x in (midi_rot, audio_rot) if x]
    if ursachen:
        ursache = " · ".join(f"{x['titel']}: {x['satz']}" for x in ursachen)
        was_tun = " ".join(x["was_tun"] for x in ursachen if x["was_tun"])
        stufe = "rot"
    else:
        gelb = [x for x in g if x["stufe"] == "gelb"]
        if gelb:
            ursache, was_tun, stufe = f"{gelb[0]['titel']}: {gelb[0]['satz']}", gelb[0]["was_tun"], "gelb"
        elif not hat_app or not noten:
            ursache, stufe = "Es wurde (noch) nichts gespielt – die Kette lässt sich so nicht beurteilen.", "offen"
            was_tun = "Probe einschalten, die Handpan spielen, danach hier nachsehen."
        else:
            ursache, was_tun, stufe = "Die ganze Kette hat funktioniert.", "nichts – viel Spaß!", "gruen"
    dauer = int((s["ende"] or 0) - (s["start"] or 0)) if s["start"] else 0
    kopf = (f"{time.strftime('%d.%m.%Y %H:%M', time.localtime(s['start'] or 0))} · {dauer // 60} min"
            + (f" · gestartet im {s['von']}" if s["von"] else "") + (" · läuft noch" if laeuft else ""))
    wechsel = len(s["programme"]) - 1 if s["programme"] else 0
    seiten = sum(1 for _, v in s["verlauf"].get("seite", [])) - 1
    aenderungen = sum(max(0, len(v) - 1) for k, v in s["verlauf"].items() if k.startswith("mw."))
    ablauf = (f"Programme: {' → '.join(v for _, v in s['programme']) or '?'} ({max(0, wechsel)} Wechsel) · "
              f"{max(0, seiten)} Seitenwechsel · {aenderungen} Änderungen am MIDI-Weg")
    aufwand = " · ".join(f"{p}: {cpu:.2f} s Rechenzeit in {max(1, d) // 60} min ({100 * cpu / max(1, d):.3f} % eines Kerns), "
                         f"{b // 1024} kB geschrieben" for p, cpu, d, b, _ in s["aufwand"]) or "wird am Ende gemessen"
    programme = []
    for name in sorted(s["je"])[:MAX_PROGRAMM_ZEILEN]:
        try:
            programme.append(programm_zeile(name, s["je"][name], hp_an))
        except Exception as e:                                 # eine schiefe Zeile kostet nie das Urteil
            programme.append(_glied("programm:" + name, KURZNAME.get(name, name), "offen", f"nicht lesbar ({type(e).__name__})"))
    return {"glieder": g, "ursache": ursache, "was_tun": was_tun, "stufe": stufe, "kopf": kopf, "ablauf": ablauf,
            "aufwand": aufwand, "laeuft": laeuft, "dauer_s": dauer, "programme": programme}


# ---------------------------------------------------------------------------------------------------------------
# Bericht als Text
# ---------------------------------------------------------------------------------------------------------------
def auswerten_sicher(zeilen, laeuft=False):
    """Wie auswerten – aber ein Fehler in der Auswertung kostet nie den Bericht: dann steht der Fehler oben und der
    Verlauf bleibt vollständig lesbar."""
    try:
        return auswerten(zeilen, laeuft)
    except Exception as e:
        return {"glieder": [_glied("auswertung", "Auswertung", "gelb", f"ging nicht ({type(e).__name__}: {e})",
                                   "Bericht senden – der Verlauf unten ist vollständig.")],
                "ursache": "Die Auswertung ist gescheitert – der Verlauf unten ist trotzdem vollständig.",
                "was_tun": "Bericht senden (Alle Meldungen senden).", "stufe": "gelb", "kopf": "", "ablauf": "", "aufwand": "",
                "laeuft": laeuft, "dauer_s": 0, "programme": []}


def _midi_zeile(richtung, schl, f):
    teile = [f"{f.get('noten', 0)} Noten"]
    if f.get("kanaele"):
        teile.append(_kanaele_text({int(k): v for k, v in f["kanaele"].items()}))
    if f.get("erste"):
        teile.append(f"erste {notenname(f['erste'][0])} {_uhr(f['erste'][2])}, letzte {notenname(f['letzte'][0])} {_uhr(f['letzte'][2])}")
    for k, wort in (("aus", "Note-aus"), ("cc", "CC"), ("andere", "andere"), ("clock", "Clock-Meldungen"), ("start", "Start/Stop")):
        if f.get(k):
            teile.append(f"{f[k]} {wort}")
    if f.get("bpm"):
        teile.append(f"{f['bpm']} BPM")
    roh = " ".join(h for _, h in f.get("roh") or [])
    return f"MIDI {richtung} {schl}: " + " · ".join(teile) + (f" · roh: {roh}" if roh else "")


def verlauf_zeilen(zeilen):
    """Die Mitschrift lesbar: eine Zeile je Eintrag, Uhrzeit vorn."""
    erg = []
    for z in zeilen:
        try:
            _verlauf_zeile(erg, z)
        except Exception:
            erg.append("?? " + json.dumps(z, ensure_ascii=False)[:300])
    return erg


def _verlauf_zeile(erg, z):
    t = z.get("t", 0)
    a, kopf = z.get("a"), f"{_uhr(t if _zahl(t) else 0)} [{z.get('p', '')}] "
    if a == "start":
        erg.append(kopf + f"PROBE AN (höchstens {int(z.get('max_s', 0)) // 60} min)")
    elif a == "dabei":
        erg.append(kopf + "schreibt mit")
    elif a == "ende":
        erg.append(kopf + f"PROBE AUS – {z.get('grund', '')}")
    elif a == "fest":
        for k, v in sorted((z.get("neu") or {}).items()):
            if isinstance(v, list):
                erg.append(kopf + f"{k}:")
                erg.extend(" " * 12 + str(x) for x in v)
            else:
                erg.append(kopf + f"{k} = {v}")
    elif a == "midi":
        for schl, f in sorted((z.get("ein") or {}).items()):
            erg.append(kopf + _midi_zeile("EIN", schl, f))
        for schl, f in sorted((z.get("aus") or {}).items()):
            erg.append(kopf + _midi_zeile("AUS →", schl, f))
    elif a == "mess":
        m = " · ".join(f"{k} {v[0]}/{v[1]}/{v[2]}" for k, v in sorted((z.get("mess") or {}).items()))
        zz = " · ".join(f"{k}={v}" for k, v in sorted((z.get("zaehler") or {}).items()))
        erg.append(kopf + ("Minute (kleinst/mittel/größt): " + " · ".join(x for x in (m, zz) if x) if m else "Zähler beim Einstieg: " + zz))
    elif a == "ereignis":
        erg.append(kopf + f"{z.get('art', '')}: {z.get('text', '')}")
    elif a == "aufwand":
        erg.append(kopf + f"Aufwand des Mitschreibens: {z.get('cpu_s')} s Rechenzeit in {z.get('dauer_s')} s, "
                          f"{z.get('bytes')} Bytes, {z.get('schritte')} Takte")


def _text_bauen(name, zeilen, laeuft):
    u = auswerten_sicher(zeilen, laeuft)
    kopf = [f"PROBE-BERICHT {name}", u["kopf"], "",
            "WAHRSCHEINLICHE URSACHE: " + u["ursache"], "WAS TUN: " + (u["was_tun"] or "–"), "", "KETTE:"]
    for x in u["glieder"]:
        kopf.append(f"  {x['zeichen']} {x['titel']}: {x['satz']}" + (f"  → {x['was_tun']}" if x["was_tun"] else ""))
    if u.get("programme"):
        kopf += ["", "PROGRAMME (was jedes weitere Programm gesehen hat):"]
        for x in u["programme"]:
            kopf.append(f"  {x['zeichen']} {x['titel']}: {x['satz']}" + (f"  → {x['was_tun']}" if x["was_tun"] else ""))
    kopf += ["", "ABLAUF: " + u["ablauf"], "LAST DES MITSCHREIBENS: " + u["aufwand"], "",
             "VERLAUF (alles, was mitgeschrieben wurde):"]
    verlauf = verlauf_zeilen(zeilen)
    text = "\n".join(kopf + verlauf) + "\n"
    if len(text.encode("utf-8")) > MAX_TEXT:            # zu groß: Anfang und Ende behalten, die Mitte zählen
        halb = max(50, len(verlauf) * MAX_TEXT // (2 * len(text.encode("utf-8"))) - 10)
        verlauf = verlauf[:halb] + [f"… {len(verlauf) - 2 * halb} Zeilen in der Mitte ausgelassen (Bericht begrenzt) …"] + verlauf[-halb:]
        text = "\n".join(kopf + verlauf) + "\n"
    return text


def _name_ok(name):
    return bool(name) and name.startswith("probe-") and "/" not in name and ".." not in name and len(name) < 60


def bericht(name=None):
    """Urteil als Daten – für die Seite „Probe-Bericht“. name=None: die laufende Probe, sonst der neueste Bericht.
    Fertige Berichte werden aus ihrem Text gelesen (Kopf), die laufende Probe frisch ausgewertet. None = es gibt keinen."""
    abschliessen()
    m = _pruefen(sofort=True)
    if name is None:
        if m and _st["an"]:
            name = m["name"]
        else:
            l = [x for x in liste() if not x["laeuft"]]
            if not l:
                return None
            name = l[0]["name"]
    if not _name_ok(name):
        return None
    if m and _st["an"] and name == m["name"]:
        u = auswerten_sicher(_roh_lesen(name), laeuft=True)
        u["name"] = name
        return u
    pfad = _text_pfad(name)
    try:
        st = os.stat(pfad)
    except OSError:
        return None
    c = _bericht_cache.get(name)
    if c and c[0] == st.st_mtime_ns:
        return c[1]
    u = _aus_text(_datei(pfad))
    u["name"] = name
    _bericht_cache.clear()
    _bericht_cache[name] = (st.st_mtime_ns, u)
    return u


def _aus_text(text):
    """Kopf eines fertigen Berichts zurück in Daten (die Mitschrift selbst ist dann schon gelöscht)."""
    u = {"glieder": [], "ursache": "", "was_tun": "", "stufe": "offen", "kopf": "", "ablauf": "", "aufwand": "",
         "laeuft": False, "dauer_s": 0, "programme": []}
    ziel = u["glieder"]
    zeilen = text.split("\n")
    if len(zeilen) > 1:
        u["kopf"] = zeilen[1]
    stufe = {"✓": "gruen", "!": "gelb", "✗": "rot", "·": "offen"}
    for z in zeilen[2:60]:
        if z.startswith("WAHRSCHEINLICHE URSACHE: "):
            u["ursache"] = z[25:]
        elif z.startswith("WAS TUN: "):
            u["was_tun"] = "" if z[9:] == "–" else z[9:]
        elif z.startswith("ABLAUF: "):
            u["ablauf"] = z[8:]
        elif z.startswith("LAST DES MITSCHREIBENS: "):
            u["aufwand"] = z[24:]
        elif z.startswith("VERLAUF"):
            break
        elif z.startswith("PROGRAMME"):
            ziel = u["programme"]
        elif z.startswith("  ") and len(z) > 4 and z[2] in stufe and ": " in z:
            titel, rest = z[4:].split(": ", 1)
            satz, _, was = rest.partition("  → ")
            ziel.append({"id": titel, "titel": titel, "stufe": stufe[z[2]], "satz": satz, "was_tun": was, "zeichen": z[2]})
    st = [x["stufe"] for x in u["glieder"]]
    u["stufe"] = "rot" if "rot" in st else "gelb" if "gelb" in st else "gruen" if "gruen" in st else "offen"
    if u["ursache"].startswith("Es wurde (noch) nichts gespielt"):
        u["stufe"] = "offen"
    return u


def bericht_text(name=None):
    """Der ganze Bericht als Text (Urteil + Verlauf). Für die laufende Probe frisch gebaut."""
    abschliessen()
    m = _pruefen(sofort=True)
    if name is None:
        l = liste()
        if not l:
            return ""
        name = l[0]["name"]
    if not _name_ok(name):
        return ""
    if m and _st["an"] and name == m["name"]:
        return _text_bauen(name, _roh_lesen(name), laeuft=True)
    return _datei(_text_pfad(name))


def knopf_text(jetzt=None):
    """Beschriftung für den Schalter in jeder App: („● Probe läuft 12:40“, True) / („○ Probe mitschreiben“, False)"""
    s = stand(jetzt)
    if s["an"]:
        return f"● Probe läuft {s['dauer_text']}", True
    return "○ Probe mitschreiben", False
