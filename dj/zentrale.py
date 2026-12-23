#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Zynthian-Zentrale – das Programm für den Computer (und das Tablet): http://zynthian.local:8091

Läuft immer im Hintergrund (Dienst zynsimple-zentrale), egal ob gerade Mischpult, DJ-Pult oder Barden Beats läuft:

  Übersicht      Was läuft gerade (Modus, Decks, Speicher, Stems, Analyse, Temperatur) · Fernbedienung
  Musik          die Musik auf dem Zynthian: suchen, sortieren, anhören, Tags ändern, Sterne, löschen,
                 in Ordner verschieben, Stems erzeugen, neu analysieren, ins Deck laden
  Hochladen      Dateien und ganze Ordner per Ziehen & Ablegen auf den Zynthian
  Aufnahmen      DJ-Sets und Mitschnitte anhören, herunterladen, löschen
  Speicher       Platz schaffen (gleiche Seite wie am Handy)
  System         Updates (ZynSimple, Barden Beats), Neustart, Ausschalten, Diagnose-Protokolle

Im Browser „Als App installieren“ (Chrome/Edge) macht daraus ein eigenes Programm-Fenster mit Symbol.
Geschützt mit derselben PIN wie die Handy-Seite (Einstellungen → PIN), falls eine gesetzt ist.
"""
import glob
import hmac
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import speicher  # noqa: E402
import zentrale_extra as extra  # noqa: E402   Tasten, Sichern, Protokoll, Dauertest
import bluetooth as bt  # noqa: E402   Musik zusätzlich über Bluetooth (alle Programme)
import steuerung_bib  # noqa: E402   Belegungen (Hotkeys, Pads, Regler …) unter Namen speichern und laden
import bandcamp as bc  # noqa: E402          Bandcamp-Abgleich (Netz-Befehle laufen als eigener Prozess)
import wlan  # noqa: E402                    WLAN-Netze verwalten (nmcli)
import handy_update as hu  # noqa: E402       📲 Update übers Handy (die Zentrale-App bringt Updates ohne Internet am Zynthian)
import wlan_ap  # noqa: E402                 📡 eigenes WLAN des Zynthian (Zugangspunkt, feste Adresse 10.42.0.1)
import stems_pc  # noqa: E402                Stems am PC rechnen lassen (dj/pc/zynstems.py)
import analyse_pc  # noqa: E402              Tempo/Tonart/Lautheit am PC rechnen lassen (dj/pc/zynanalyse.py)
import handy_app  # noqa: E402               📲 die Zentrale-App (APK) fürs Handy: vorladen, ausliefern, QR-Seite /app
import handheld  # noqa: E402                Taschen-DJ (Anbernic RG353V): Musik holen, Fehlerberichte annehmen (nur Heimnetz)
import stems_liste  # noqa: E402             eingereihte Titel für die Stems (Liste statt Verknüpfungen)
import stems_ordner  # noqa: E402            Stems im gleichen Unterordner wie ihr Original, flache sortieren
import usbspeicher  # noqa: E402             USB-Stick/Festplatte als Speicher-Erweiterung
import duplikate  # noqa: E402               Duplikate finden und aufräumen, Bibliothek pflegen
import schonend  # noqa: E402                große Übertragungen ohne Live-Programme zu bremsen (Priorität, Cache)
import mixxx_analyse  # noqa: E402           Tempo/Beatgrid/Tonart wie Mixxx (was noch offen ist)
import mixxx_korrektur  # noqa: E402         Mixxx 2.6 mit unseren Korrekturen aktuell halten
import fern  # noqa: E402                    Fernzugriff von unterwegs (Tailscale Funnel + Anmeldung)
import sicher_schreiben as sicher  # noqa: E402   gemeinsame Dateien atomar, mit .bak und Sperre; Mixxx-DB mit Zeitgrenze
import auftritt_dienst  # noqa: E402         🎤 Auftritts-Modus (Schalter, Stand, Update-Rückfall-Meldung)
import merker  # noqa: E402                  Merker mit Ablaufzeit: Dauertest räumt auf, Installation läuft, Wechsel
import update_kanal  # noqa: E402            Repo/Zweig für ZynSimple-Updates – dieselbe Stelle wie im Mischpult
import notfall  # noqa: E402                 🛟 Notfall: feste Rettungs-Abläufe und Terminal (eigene Schranken)
import zg  # noqa: E402                      gemeinsame Bibliothek zyngemeinsam (MIDI-Verteiler, Kanäle, Bühnen-Check)

WWW = os.path.join(HIER, "www")
ZS_DIR = os.path.dirname(HIER)
ZS_JSON = "/zynthian/zynthian-my-data/zynsimple/zynsimple.json"
DATEN = speicher.DJ
MUSIK = speicher.MUSIK
STEMS = speicher.STEMS
EINGANG = os.path.join(MUSIK, "Stems erzeugen")
DB = speicher.DB
DIAG = os.path.join(MUSIK, "_Diagnose")
WACHE_LOG = "/zynthian/zynthian-my-data/zynsimple/wache.log"
AENDERUNGEN = os.path.join(DATEN, ".zentrale-aenderungen.json")
ANALYSE_ERLEDIGT = os.path.join(DATEN, ".analyse-erledigt.json")
BEFEHL = "/usr/local/bin/zynsimple-dj"
BEFEHL_SOCK = "/tmp/zynsimple-dj-befehl.sock"
DECKS = "/run/zynsimple-decks.json"
TON = "/run/zynsimple-dj-ton.txt"
ENDUNGEN = (".mp3", ".flac", ".wav", ".ogg", ".m4a", ".aac", ".aif", ".aiff", ".opus", ".mp4", ".wma", ".alac")
TONARTEN = ["", "C", "D♭", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "H",
            "Cm", "C♯m", "Dm", "E♭m", "Em", "Fm", "F♯m", "Gm", "G♯m", "Am", "B♭m", "Hm"]
TAG_FELDER = {"title": str, "artist": str, "album": str, "genre": str, "year": str, "comment": str, "rating": int,
              "bpm": float, "key_id": int}
# Tonart als Text, wie Mixxx sie in die Spalte „key“ schreibt (Lancelot/Camelot rechnet Mixxx aus key_id)
KEY_TEXT = ["", "C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B",
            "Cm", "C#m", "Dm", "Ebm", "Em", "Fm", "F#m", "Gm", "G#m", "Am", "Bbm", "Bm"]
_lock = threading.Lock()
BIB_BESETZT = "Die DJ-Bibliothek ist gerade belegt – gleich nochmal versuchen"
DB_ZEITGRENZE = 3.0          # so lange wartet ein Zugriff auf die Mixxx-Bibliothek höchstens, wenn sie gesperrt ist


def einstellungen():
    d = sicher.json_lesen(ZS_JSON, {})               # halb geschriebene Datei → letzte gute Fassung
    return d if isinstance(d, dict) else {}


def pin_setzen(neu):
    """PIN der Zentrale (= PIN der Handy-Seite) setzen oder entfernen (leer). Schreibt nur den Schlüssel „pin“ in
    zynsimple.json – unter derselben Sperre wie ZynSimple, darum geht dort nichts verloren."""
    neu = str(neu or "").strip()
    if neu and not re.fullmatch(r"[0-9A-Za-z]{4,12}", neu):
        raise ValueError("Die PIN braucht 4 bis 12 Ziffern oder Buchstaben")

    def setzen(d):
        d = d if isinstance(d, dict) else {}
        d["pin"] = neu
        return d
    sicher.json_aendern(ZS_JSON, setzen, vorgabe=dict, zeitgrenze=3.0, einrueckung=2)
    extra.waehrend_test(ZS_JSON, setzen)             # läuft ein Dauertest: die PIN bleibt auch danach
    return ("✓ PIN gesetzt – die Handy-Seite übernimmt sie nach dem nächsten Neustart des Mischpults" if neu
            else "✓ PIN entfernt – das Terminal ist jetzt gesperrt")


def version():
    try:
        with open(os.path.join(ZS_DIR, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "?"


def _ver(v):
    return tuple(int(x) if x.isdigit() else 0 for x in re.split(r"[.\-]", str(v or "0")))


# ---------------------------------------------------------------------------------------------
# Werkzeuge, die hängen können (systemctl, vcgencmd, pgrep, nmcli, tailscale …): im Hintergrund fragen
# ---------------------------------------------------------------------------------------------
_frisch_stand = {}
_frisch_lock = threading.Lock()


def _frisch(name, funktion, alter=2.0, warten=1.5, sonst=None):
    """Ergebnis von funktion(), höchstens `alter` Sekunden alt. Die Abfrage läuft in einem eigenen Faden; ist sie nach
    `warten` Sekunden nicht fertig (Werkzeug hängt), kommt sofort der letzte bekannte Wert – oder `sonst`. So wartet eine
    Antwort der Zentrale nie auf ein hängendes Programm, und es läuft je Abfrage höchstens ein Faden."""
    jetzt = time.monotonic()
    with _frisch_lock:
        e = _frisch_stand.setdefault(name, {"wert": sonst, "t": -1e9, "faden": None, "da": False})
        if e["da"] and jetzt - e["t"] < alter:
            return e["wert"]
        f = e["faden"]
        if f is not None and f.is_alive() and e["da"]:
            return e["wert"]                          # fragt schon (hängt?) – nicht nochmal warten, letzter Stand
        if f is None or not f.is_alive():
            def lauf():  # hintergrund
                try:
                    w = funktion()
                except Exception:
                    w = sonst if not e["da"] else e["wert"]
                with _frisch_lock:
                    e.update(wert=w, t=time.monotonic(), da=True)
            f = e["faden"] = threading.Thread(target=lauf, daemon=True, name="zentrale-" + name)
            f.start()
    f.join(warten)
    with _frisch_lock:
        return e["wert"] if e["da"] else sonst


# ---------------------------------------------------------------------------------------------
# Zustand
# ---------------------------------------------------------------------------------------------
def _aktiv(dienst):
    try:
        return subprocess.run(["systemctl", "is-active", "--quiet", dienst], timeout=3).returncode == 0
    except Exception:
        return False


def modus():
    """Was läuft gerade? (systemctl im Hintergrund – hängt es, gilt der letzte bekannte Stand)"""
    return _frisch("modus", _modus_jetzt, alter=2.0, warten=1.5, sonst="wechselt")


def _mixxx_anzeige(warten=1.0):
    """Nur für die Anzeige: läuft Mixxx? (Schreib-Schutz fragt immer frisch – sicher_schreiben.mixxx_laeuft)"""
    return _frisch("mixxx", lambda: speicher._mixxx_laeuft(), alter=2.0, warten=warten, sonst=True)


def _modus_jetzt():
    if _aktiv("zynsimple-dj"):
        return "dj"
    if _aktiv("imres-buehne"):
        return "barden"
    if _aktiv("bard-hero"):
        return "bardhero"
    if _aktiv("tekk-maschine"):
        return "tekk"
    if _aktiv("zynthian"):
        return "mischpult"
    return "wechselt"


def _json(pfad, alter=None):
    try:
        if alter and time.time() - os.path.getmtime(pfad) > alter:
            return None
        with open(pfad, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _lesen(pfad):
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def geraet():
    d = {}
    try:
        d["temperatur"] = round(int(_lesen("/sys/class/thermal/thermal_zone0/temp") or 0) / 1000, 1)
    except ValueError:
        pass
    try:
        d["last"] = float(_lesen("/proc/loadavg").split()[0])
    except (ValueError, IndexError):
        pass
    try:
        m = dict(re.findall(r"^(\w+):\s+(\d+)", _lesen("/proc/meminfo"), re.M))
        d["ram_frei_mb"] = int(m.get("MemAvailable", 0)) // 1024
    except ValueError:
        pass
    schwach = _frisch("strom", _strom_schwach, alter=30.0, warten=0.5)
    if schwach is not None:
        d["strom_schwach"] = schwach
    d["name"] = socket.gethostname()
    return d


def _strom_schwach():
    try:
        out = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=3).stdout
        return bool(int(out.strip().split("=")[1], 16) & 0x50005)
    except Exception:
        return None


def _dauertest_kurz():
    try:
        st = extra.dauertest().stand_lesen()
    except Exception:
        return None
    return {k: st.get(k) for k in ("laeuft", "jetzt", "bis", "beginn", "nr")} if st.get("laeuft") else {"laeuft": False}


def status():
    _frisch("strom", _strom_schwach, alter=30.0, warten=0)          # alle Werkzeug-Fragen gleichzeitig anstoßen
    _mixxx_anzeige(warten=0)
    m = modus()
    d = {"version": version(), "modus": m, "zeit": int(time.time()), "geraet": geraet(), "auftritt": os.path.exists(AUFTRITT)}
    ap = wlan_ap.stand_lesen()                                          # 📡 nur eine kleine Datei, kein nmcli
    d["eigenes_wlan"] = {"aktiv": bool(ap.get("aktiv")), "ssid": ap.get("ssid", ""), "adresse": wlan_ap.ADRESSE}
    # läuft der Dauertest? (für das Band oben auf jeder Seite – im Hintergrund gefragt, systemctl kann hängen)
    d["dauertest"] = _frisch("dauertest", _dauertest_kurz, alter=5.0, warten=0, sonst=None)
    try:
        d["platte"] = speicher.platte()
    except Exception:
        pass
    decks = _json(DECKS, alter=15) if m == "dj" else None
    if decks:
        d["decks"] = decks
    d["stems"] = _json("/tmp/zynsimple-stems.json", alter=600)
    d["analyse"] = _json("/tmp/zynsimple-analyse.json", alter=600)
    try:                                   # wie viele Titel haben wirklich noch keine BPM/Tonart? (direkt aus der Bibliothek)
        con = _db()
        if con is not None:
            d["analyse_fehlen"] = con.execute(
                "SELECT COUNT(*) FROM library l JOIN track_locations t ON l.location = t.id WHERE l.mixxx_deleted = 0 "
                "AND t.fs_deleted = 0 AND (" + mixxx_analyse.OFFEN_SQL + ")").fetchone()[0]
            d["titel_gesamt"] = con.execute("SELECT COUNT(*) FROM library WHERE mixxx_deleted = 0").fetchone()[0]
            con.close()
    except Exception:
        pass
    d["nacht_analyse"] = os.path.exists(NACHT)
    d["nacht_countdown"] = os.path.exists(NACHT_AUS_GLEICH)
    try:
        d["stems_pc"] = stems_pc.stand()
    except Exception:
        d["stems_pc"] = None
    try:
        d["analyse_pc"] = analyse_pc.stand()
    except Exception:
        d["analyse_pc"] = None
    bis = hand_pause()
    d["hand_pause"] = None if bis is None else {"bis": bis}
    try:
        with open(NACHT_WAHL, encoding="utf-8") as f:
            d["nacht_aus"] = f.read().strip()
    except OSError:
        d["nacht_aus"] = ""
    d["ton"] = _lesen(TON) if m == "dj" else ""
    d["mixxx"] = _mixxx_anzeige()
    try:
        d["warteschlange_stems"] = len(stems_liste.lesen()) + \
            sum(1 for _, _, fs in os.walk(EINGANG) for f in fs if f.lower().endswith(ENDUNGEN))
    except OSError:
        d["warteschlange_stems"] = 0
    d["aenderungen_offen"] = len(_aenderungen())
    d["pin"] = bool(einstellungen().get("pin"))
    return d


# ---------------------------------------------------------------------------------------------
# Musik
# ---------------------------------------------------------------------------------------------
def _rel(pfad):
    p = os.path.realpath(pfad)
    m = os.path.realpath(MUSIK)
    return os.path.relpath(p, m) if p == m or p.startswith(m + os.sep) else None


def _sicher(rel, muss_da_sein=True):
    """Relativen Pfad in „MUSIK gekauft“ prüfen (kein .., keine Links nach draußen)."""
    rel = str(rel or "").strip().lstrip("/\\")
    if not rel or "\x00" in rel:
        raise ValueError("Pfad fehlt")
    p = os.path.realpath(os.path.join(MUSIK, rel))
    m = os.path.realpath(MUSIK)
    if not (p == m or p.startswith(m + os.sep)):
        raise ValueError("Pfad außerhalb des Musik-Ordners")
    if muss_da_sein and not os.path.exists(p):
        raise ValueError("Nicht gefunden: " + rel)
    return p


def _stem_namen():
    """Namen aller Stem-Dateien (ohne .stem.mp4, klein) – auch in den Unterordnern Künstler/Album."""
    return {os.path.basename(r)[:-len(".stem.mp4")].lower() for _, r in stems_ordner.alle_stems(STEMS)
            if r.lower().endswith(".stem.mp4")}


_dateien_cache = {"t": 0, "liste": []}


def _alle_dateien():
    """Alle Musikdateien im Musik-Ordner (ohne Stems/Diagnose) – 30 s gemerkt."""
    if time.time() - _dateien_cache["t"] < 30:
        return _dateien_cache["liste"]
    out = []
    ohne = {os.path.realpath(x) for x in (STEMS, DIAG, EINGANG)}
    for root, dirs, files in os.walk(MUSIK):
        dirs[:] = [d for d in dirs if not d.startswith(".") and os.path.realpath(os.path.join(root, d)) not in ohne]
        for f in files:
            if f.lower().endswith(ENDUNGEN) and not f.startswith(".") and not f.lower().endswith(".stem.mp4"):
                out.append(os.path.join(root, f))
    _dateien_cache.update(t=time.time(), liste=out)
    return out


_db_besetzt = {"bis": 0.0}


class _BibVerbindung(sqlite3.Connection):
    """Merkt sich, wenn die Bibliothek gesperrt war: die nächsten Zugriffe warten dann nur kurz (sonst summierten sich
    mehrere Abfragen einer Seite auf je DB_ZEITGRENZE Sekunden)."""

    def execute(self, *a, **k):
        try:
            return super().execute(*a, **k)
        except sqlite3.OperationalError as e:
            if "locked" in str(e) or "busy" in str(e):
                _db_besetzt["bis"] = time.monotonic() + 10
            raise


def _db(rw=False):
    """Mixxx-Bibliothek. Schreibend: verweigert (sicher.MixxxLaeuft), solange das DJ-Pult läuft."""
    if not os.path.exists(DB):
        return None
    zeit = 0.3 if time.monotonic() < _db_besetzt["bis"] else DB_ZEITGRENZE
    return sicher.db_verbinden(DB, schreiben=rw, zeitgrenze=zeit, mixxx_pruefen=lambda: speicher._mixxx_laeuft(),
                               fabrik=_BibVerbindung)


def musik(q="", sortierung="az", start=0, limit=200, ordner="", kiste="", playlist=""):
    woerter = [w for w in re.findall(r"[^\W_]+", str(q or ""), re.U)][:8]
    stems = _stem_namen()
    titel, bekannt = [], set()
    geister = 0
    con = _db()
    if con is not None:
        try:
            ordnung = {"neu": "l.datetime_added DESC", "sterne": "l.rating DESC, l.artist COLLATE NOCASE",
                       "bpm": "l.bpm", "titel": "l.title COLLATE NOCASE",
                       "album": "l.album COLLATE NOCASE, l.tracknumber",
                       "selten": "IFNULL(l.timesplayed, 0), l.datetime_added",
                       "oft": "IFNULL(l.timesplayed, 0) DESC, l.artist COLLATE NOCASE"}.get(
                sortierung, "l.artist COLLATE NOCASE, l.album COLLATE NOCASE, l.tracknumber, l.title COLLATE NOCASE")
            sql = ("SELECT l.id, l.artist, l.title, l.album, l.genre, l.year, l.bpm, l.key_id, l.rating, l.duration, "
                   "l.comment, t.location, t.filesize, IFNULL(l.timesplayed, 0) FROM library l JOIN track_locations t "
                   "ON l.location = t.id WHERE l.mixxx_deleted = 0 AND IFNULL(t.fs_deleted, 0) = 0 ORDER BY ")
            try:
                rows = con.execute(sql + ordnung).fetchall()
            except sqlite3.OperationalError:          # ältere Bibliothek ohne „timesplayed“
                rows = con.execute(sql.replace("IFNULL(l.timesplayed, 0)", "0") + ordnung.replace("IFNULL(l.timesplayed, 0)", "0")).fetchall()
        except sqlite3.OperationalError:
            rows = []
        finally:
            con.close()
        for r in rows:
            rel = _rel(r[11])
            bekannt.add(os.path.realpath(r[11]))
            if rel is None:
                continue                                   # USB-Stick o. ä. – nicht auf dem Zynthian
            if not os.path.exists(r[11]):
                geister += 1                               # steht noch in der Bibliothek, Datei ist weg → nicht zeigen
                continue
            titel.append({"id": r[0], "artist": r[1] or "", "title": r[2] or "", "album": r[3] or "", "genre": r[4] or "",
                          "year": r[5] or "", "bpm": round(r[6] or 0, 1), "key": TONARTEN[r[7]] if 0 < (r[7] or 0) < 25 else "", "key_id": r[7] or 0,
                          "rating": r[8] or 0, "dauer": int(r[9] or 0), "comment": r[10] or "", "pfad": rel,
                          "groesse": r[12] or 0, "gespielt": r[13] or 0,
                          "stems": os.path.splitext(os.path.basename(rel))[0].lower() in stems})
    # neue Dateien, die Mixxx noch nicht kennt
    neu = []
    for p in _alle_dateien():
        if os.path.realpath(p) in bekannt:
            continue
        rel = _rel(p)
        try:
            g = os.path.getsize(p)
        except OSError:
            continue
        name = os.path.splitext(os.path.basename(p))[0]
        neu.append({"id": None, "artist": "", "title": name, "album": os.path.basename(os.path.dirname(p)) if rel and "/" in rel else "",
                    "genre": "", "year": "", "bpm": 0, "key": "", "rating": 0, "dauer": 0, "comment": "", "pfad": rel,
                    "groesse": g, "stems": name.lower() in stems, "neu": True})
    alle = neu + titel
    if sortierung == "groesse":
        alle.sort(key=lambda t: -(t["groesse"] or 0))
    if playlist:
        con = _db()
        reihe = {}
        if con is not None:
            try:
                reihe = {r[0]: r[1] for r in con.execute(
                    "SELECT track_id, position FROM PlaylistTracks WHERE playlist_id = ?", (int(playlist),))}
            except (sqlite3.OperationalError, ValueError):
                pass
            finally:
                con.close()
        alle = sorted((t for t in alle if t["id"] in reihe), key=lambda t: reihe[t["id"]])
    if kiste:
        con = _db()
        ids = set()
        if con is not None:
            try:
                ids = {r[0] for r in con.execute("SELECT track_id FROM crate_tracks WHERE crate_id = ?", (int(kiste),))}
            except (sqlite3.OperationalError, ValueError):
                pass
            finally:
                con.close()
        alle = [t for t in alle if t["id"] in ids]
    if ordner:
        o = ordner.strip("/") + "/"
        alle = [t for t in alle if (t["pfad"] or "").startswith(o)]
    for w in woerter:
        wl = w.lower()
        alle = [t for t in alle if wl in " ".join(str(t[k]) for k in ("artist", "title", "album", "genre", "pfad")).lower()]
    gesamt = len(alle)
    return {"titel": alle[int(start):int(start) + int(limit)], "gesamt": gesamt, "mixxx": _mixxx_anzeige(), "ohne_datei": geister,
            "ordner": ordner_liste(), "kisten": kisten(), "playlists": playlists()}


def ordner_liste():
    out = []
    ohne = {os.path.realpath(x) for x in (STEMS, DIAG, EINGANG)}
    for root, dirs, _ in os.walk(MUSIK):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and os.path.realpath(os.path.join(root, d)) not in ohne)
        rel = _rel(root)
        if rel and rel != ".":
            out.append(rel)
        if len(out) > 3000:
            break
    return out


# ---- Änderungen an Tags: sofort, wenn Mixxx nicht läuft – sonst vor dem nächsten Start (dj-einrichten.py)
def _aenderungen():
    d = sicher.json_lesen(AENDERUNGEN, [])
    return d if isinstance(d, list) else []


def _aenderungen_schreiben(liste):
    sicher.json_schreiben(AENDERUNGEN, liste)        # liest/leert auch dj-einrichten.py (eigener Prozess)


def _tags_in_datei(pfad, felder):
    """Tags auch in die Datei schreiben, wenn mutagen da ist (sonst nur in die Bibliothek)."""
    try:
        import mutagen
    except ImportError:
        return False
    try:
        f = mutagen.File(pfad, easy=True)
        if f is None:
            return False
        if f.tags is None:
            f.add_tags()
        namen = {"title": "title", "artist": "artist", "album": "album", "genre": "genre", "year": "date"}
        for k, v in felder.items():
            if k in namen:
                if v:
                    f[namen[k]] = [str(v)]
                elif namen[k] in f:
                    del f[namen[k]]
        f.save()
        return True
    except Exception:
        return False


def aenderungen_anwenden(con=None):
    """Gemerkte Tag-Änderungen in die Mixxx-Bibliothek schreiben (nur wenn Mixxx nicht läuft)."""
    if con is None:
        try:
            bandcamp_playlists_anlegen()              # vorgemerkte Bandcamp-Playlists (dj/bandcamp.py)
        except Exception:
            pass
        try:
            stems_ordner.vorgemerkt_ausfuehren(STEMS_GEMERKT, laeuft=speicher._mixxx_laeuft)   # vorgemerktes „Stems sortieren“
        except Exception:
            pass
    offen = _aenderungen()
    if not offen:
        return 0
    eigen = con is None
    con = con or _db(rw=True)
    if con is None:
        return 0
    n = 0
    try:
        for a in offen:
            if a.get("art") == "kiste":
                _kiste_anwenden(con, a)
                n += 1
                continue
            if a.get("art") == "playlist":
                _playlist_anwenden(con, a)
                n += 1
                continue
            felder = {k: (TAG_FELDER[k](v) if v not in (None, "") else ("" if TAG_FELDER[k] is str else 0))
                      for k, v in (a.get("felder") or {}).items() if k in TAG_FELDER}
            if not felder:
                continue
            if "key_id" in felder:
                felder["key"] = KEY_TEXT[felder["key_id"]] if 0 <= felder["key_id"] < len(KEY_TEXT) else ""
            sets = ", ".join(f"{k} = ?" for k in felder)
            con.execute(f"UPDATE library SET {sets} WHERE id = ?", list(felder.values()) + [int(a["id"])])
            n += 1
        con.commit()
    finally:
        if eigen:
            con.close()
    _aenderungen_schreiben([])
    return n


# ---- Kisten (Crates in Mixxx): Titel für ein Set sammeln
def kisten():
    con = _db()
    if con is None:
        return []
    try:
        rows = con.execute("SELECT c.id, c.name, (SELECT COUNT(*) FROM crate_tracks t WHERE t.crate_id = c.id) "
                           "FROM crates c ORDER BY c.name COLLATE NOCASE").fetchall()
    except sqlite3.OperationalError:
        rows = []
    finally:
        con.close()
    offen = [a for a in _aenderungen() if a.get("art") == "kiste" and a.get("was") == "neu"]
    return [{"id": r[0], "name": r[1], "anzahl": r[2]} for r in rows] + \
           [{"id": None, "name": a["name"], "anzahl": len(a.get("ids") or []), "gemerkt": True} for a in offen]


def _kiste_id(con, a):
    if a.get("kiste"):
        return int(a["kiste"])
    name = str(a.get("name") or "").strip()[:80]
    if not name:
        raise ValueError("Name fehlt")
    r = con.execute("SELECT id FROM crates WHERE name = ?", (name,)).fetchone()
    if r:
        return r[0]
    return con.execute("INSERT INTO crates (name, count, show, locked, autodj_source) VALUES (?, 0, 1, 0, 0)", (name,)).lastrowid


def _kiste_anwenden(con, a):
    was = a.get("was")
    if was == "loeschen":
        con.execute("DELETE FROM crate_tracks WHERE crate_id = ?", (int(a["kiste"]),))
        con.execute("DELETE FROM crates WHERE id = ?", (int(a["kiste"]),))
        return
    kid = _kiste_id(con, a)
    for i in a.get("ids") or []:
        if was == "entfernen":
            con.execute("DELETE FROM crate_tracks WHERE crate_id = ? AND track_id = ?", (kid, int(i)))
        else:
            con.execute("INSERT OR IGNORE INTO crate_tracks (crate_id, track_id) VALUES (?, ?)", (kid, int(i)))
    con.execute("UPDATE crates SET count = (SELECT COUNT(*) FROM crate_tracks WHERE crate_id = ?) WHERE id = ?", (kid, kid))


def kiste_aendern(was, kiste=None, name=None, ids=()):
    """was: neu (name, ids) · hinzu (kiste, ids) · entfernen (kiste, ids) · loeschen (kiste)."""
    if was not in ("neu", "hinzu", "entfernen", "loeschen"):
        raise ValueError("Unbekannt")
    a = {"art": "kiste", "was": was, "kiste": kiste, "name": name, "ids": [int(i) for i in ids or []]}
    with _lock:
        if speicher._mixxx_laeuft():
            _aenderungen_schreiben(_aenderungen() + [a])
            return "✓ gemerkt – das DJ-Pult läuft gerade, die Kiste wird beim nächsten Start angepasst"
        con = _db(rw=True)
        if con is None:
            raise ValueError("Noch keine Bibliothek – das DJ-Pult einmal starten")
        try:
            _kiste_anwenden(con, a)
            con.commit()
        finally:
            con.close()
    return {"neu": f"✓ Kiste „{name}“ angelegt", "hinzu": f"✓ {len(a['ids'])} Titel in die Kiste",
            "entfernen": f"✓ {len(a['ids'])} Titel aus der Kiste", "loeschen": "🗑 Kiste gelöscht (die Titel bleiben)"}[was]


# ---- Playlists (in Mixxx links unter „Playlisten“) – mit Reihenfolge; „▶ Abspielen“ startet sie im DJ-Pult als Auto-DJ
AUTODJ_START = os.path.join(DATEN, ".autodj-start.json")


def playlists():
    con = _db()
    if con is None:
        return []
    try:
        rows = con.execute("SELECT p.id, p.name, (SELECT COUNT(*) FROM PlaylistTracks t WHERE t.playlist_id = p.id) "
                           "FROM Playlists p WHERE p.hidden = 0 ORDER BY p.position, p.name COLLATE NOCASE").fetchall()
    except sqlite3.OperationalError:
        rows = []
    finally:
        con.close()
    return [{"id": r[0], "name": r[1], "anzahl": r[2]} for r in rows]


def _playlist_id(con, a):
    if a.get("playlist"):
        return int(a["playlist"])
    name = str(a.get("name") or "").strip()[:48]
    if not name:
        raise ValueError("Name fehlt")
    r = con.execute("SELECT id FROM Playlists WHERE name = ? AND hidden = 0", (name,)).fetchone()
    if r:
        return r[0]
    pos = (con.execute("SELECT MAX(position) FROM Playlists").fetchone()[0] or 0) + 1
    jetzt = time.strftime("%Y-%m-%d %H:%M:%S")
    return con.execute("INSERT INTO Playlists (name, position, hidden, date_created, date_modified, locked) "
                       "VALUES (?, ?, 0, ?, ?, 0)", (name, pos, jetzt, jetzt)).lastrowid


def _playlist_anwenden(con, a):
    was = a.get("was")
    if was == "loeschen":
        con.execute("DELETE FROM PlaylistTracks WHERE playlist_id = ?", (int(a["playlist"]),))
        con.execute("DELETE FROM Playlists WHERE id = ? AND hidden = 0", (int(a["playlist"]),))
        return
    pid = _playlist_id(con, a)
    jetzt = time.strftime("%Y-%m-%d %H:%M:%S")
    if was == "umbenennen":
        con.execute("UPDATE Playlists SET name = ?, date_modified = ? WHERE id = ?", (str(a.get("name"))[:48], jetzt, pid))
        return
    ids = [int(i) for i in a.get("ids") or []]
    if was == "entfernen":
        for i in ids:
            con.execute("DELETE FROM PlaylistTracks WHERE playlist_id = ? AND track_id = ?", (pid, i))
    elif was == "reihenfolge":                        # ids = alle Titel in neuer Reihenfolge
        for pos, i in enumerate(ids, 1):
            con.execute("UPDATE PlaylistTracks SET position = ? WHERE playlist_id = ? AND track_id = ?", (pos, pid, i))
    else:                                             # neu / hinzu: hinten anhängen (doppelte nicht)
        da = {r[0] for r in con.execute("SELECT track_id FROM PlaylistTracks WHERE playlist_id = ?", (pid,))}
        pos = con.execute("SELECT IFNULL(MAX(position), 0) FROM PlaylistTracks WHERE playlist_id = ?", (pid,)).fetchone()[0]
        for i in ids:
            if i not in da:
                pos += 1
                con.execute("INSERT INTO PlaylistTracks (playlist_id, track_id, position, pl_datetime_added) VALUES (?, ?, ?, ?)",
                            (pid, i, pos, jetzt))
    # Positionen lückenlos halten
    for pos, (tid,) in enumerate(con.execute("SELECT id FROM PlaylistTracks WHERE playlist_id = ? ORDER BY position", (pid,)).fetchall(), 1):
        con.execute("UPDATE PlaylistTracks SET position = ? WHERE id = ?", (pos, tid))
    con.execute("UPDATE Playlists SET date_modified = ? WHERE id = ?", (jetzt, pid))


def playlist_aendern(was, playlist=None, name=None, ids=()):
    """was: neu (name, ids) · hinzu/entfernen (playlist, ids) · reihenfolge (playlist, ids) · umbenennen · loeschen."""
    if was not in ("neu", "hinzu", "entfernen", "reihenfolge", "umbenennen", "loeschen"):
        raise ValueError("Unbekannt")
    a = {"art": "playlist", "was": was, "playlist": playlist, "name": name, "ids": [int(i) for i in ids or []]}
    with _lock:
        if speicher._mixxx_laeuft():
            _aenderungen_schreiben(_aenderungen() + [a])
            return "✓ gemerkt – das DJ-Pult läuft gerade, die Playlist wird beim nächsten Start angepasst"
        con = _db(rw=True)
        if con is None:
            raise ValueError("Noch keine Bibliothek – das DJ-Pult einmal starten")
        try:
            _playlist_anwenden(con, a)
            con.commit()
        finally:
            con.close()
    return {"neu": f"✓ Playlist „{name}“ angelegt", "hinzu": f"✓ {len(a['ids'])} Titel hinzugefügt",
            "entfernen": f"✓ {len(a['ids'])} Titel entfernt", "reihenfolge": "✓ Reihenfolge gespeichert",
            "umbenennen": "✓ umbenannt", "loeschen": "🗑 Playlist gelöscht (die Titel bleiben)"}[was]


def playlist_abspielen(pid, zufall=False):
    """Playlist im DJ-Pult als Auto-DJ abspielen: startet das DJ-Pult (läuft es schon, startet Mixxx kurz neu)."""
    os.makedirs(DATEN, exist_ok=True)
    with open(AUTODJ_START, "w", encoding="utf-8") as f:
        json.dump({"playlist": int(pid), "zufall": bool(zufall), "t": int(time.time())}, f)
    if modus() == "dj":
        _befehl("neu-einlesen")
        return "Mixxx startet kurz neu und spielt dann die Playlist (Auto-DJ)"
    _befehl("dj")
    return "Das DJ-Pult startet und spielt die Playlist (Auto-DJ)"


def autodj_vorbereiten(con=None):
    """Vor dem Mixxx-Start (dj-einrichten.py): gewünschte Playlist in die Auto-DJ-Warteschlange. True = Auto-DJ starten."""
    d = _json(AUTODJ_START)
    try:
        os.remove(AUTODJ_START)
    except OSError:
        pass
    if not d or time.time() - d.get("t", 0) > 600:
        return False
    eigen = con is None
    con = con or _db(rw=True)
    if con is None:
        return False
    try:
        r = con.execute("SELECT id FROM Playlists WHERE hidden = 1").fetchone()
        if r:
            auto = r[0]
        else:
            auto = con.execute("INSERT INTO Playlists (name, position, hidden, locked) VALUES ('Auto DJ', 0, 1, 0)").lastrowid
        ids = [x[0] for x in con.execute("SELECT track_id FROM PlaylistTracks WHERE playlist_id = ? ORDER BY position",
                                         (int(d["playlist"]),))]
        if d.get("zufall"):
            import random
            random.shuffle(ids)
        con.execute("DELETE FROM PlaylistTracks WHERE playlist_id = ?", (auto,))
        jetzt = time.strftime("%Y-%m-%d %H:%M:%S")
        for pos, i in enumerate(ids, 1):
            con.execute("INSERT INTO PlaylistTracks (playlist_id, track_id, position, pl_datetime_added) VALUES (?, ?, ?, ?)",
                        (auto, i, pos, jetzt))
        con.commit()
        return bool(ids)
    finally:
        if eigen:
            con.close()


def tags_setzen(eintraege):
    """eintraege: [{id, pfad, felder:{title, artist, …, rating}}] – auch mehrere Titel auf einmal (z. B. Genre)."""
    n_datei = 0
    gemerkt = []
    for e in eintraege:
        felder = {k: v for k, v in (e.get("felder") or {}).items() if k in TAG_FELDER}
        if "rating" in felder:
            felder["rating"] = max(0, min(5, int(felder["rating"] or 0)))
        if "bpm" in felder:
            try:
                felder["bpm"] = round(max(0.0, min(300.0, float(str(felder["bpm"]).replace(",", ".") or 0))), 2)
            except ValueError:
                felder.pop("bpm")
        if "key_id" in felder:
            try:
                felder["key_id"] = max(0, min(24, int(felder["key_id"] or 0)))
            except ValueError:
                felder.pop("key_id")
        if not felder:
            continue
        if e.get("pfad"):
            try:
                if _tags_in_datei(_sicher(e["pfad"]), felder):
                    n_datei += 1
            except ValueError:
                pass
        if e.get("id"):
            gemerkt.append({"id": int(e["id"]), "felder": felder})
    if not gemerkt:
        return f"{n_datei} Datei(en) geändert" if n_datei else "Nichts zu ändern"
    with _lock:
        liste = _aenderungen() + gemerkt
        _aenderungen_schreiben(liste)
        if not speicher._mixxx_laeuft():
            n = aenderungen_anwenden()
            return f"✓ {n} Titel geändert" + (" (auch in den Dateien)" if n_datei else "")
    return (f"✓ {len(gemerkt)} Titel gemerkt – das DJ-Pult läuft gerade, die Änderung wird beim nächsten Start "
            "übernommen" + (" (in den Dateien schon geändert)" if n_datei else ""))


def loeschen(pfade):
    """Titel löschen. Steht ein Titel nur noch in der Bibliothek (Datei schon weg), wird er dort ausgetragen statt mit
    „nicht gefunden“ abzubrechen – früher scheiterte daran die ganze Auswahl."""
    abs_, fehlen = [], []
    for p in pfade:
        q = _sicher(p, muss_da_sein=False)
        (abs_ if os.path.exists(q) else fehlen).append(q)
    _dateien_cache["t"] = 0
    erg = speicher.loeschen("musik", abs_) if abs_ else {"titel": 0, "bytes": 0, "text": ""}
    if fehlen:
        speicher._bibliothek_austragen(fehlen)
        extra = f"{len(fehlen)} Eintrag/Einträge ohne Datei aus der Bibliothek genommen"
        if speicher._mixxx_laeuft():
            extra += " (wirkt, sobald das DJ-Pult zu ist)"
        erg["text"] = (erg["text"] + " · " if erg["text"] else "🗑 ") + extra
    return erg


def verschieben(pfade, ziel):
    ziel_abs = _sicher(ziel, muss_da_sein=False) if ziel not in ("", ".", "/") else os.path.realpath(MUSIK)
    os.makedirs(ziel_abs, exist_ok=True)
    n = 0
    for p in pfade:
        q = _sicher(p)
        dst = os.path.join(ziel_abs, os.path.basename(q))
        if os.path.realpath(q) == os.path.realpath(dst):
            continue
        if os.path.exists(dst):
            raise ValueError(f"Gibt es dort schon: {os.path.basename(q)}")
        shutil.move(q, dst)
        n += 1
    _dateien_cache["t"] = 0
    return (f"✓ {n} verschoben" + (" – Mixxx findet sie beim nächsten Einlesen am neuen Ort" if n else ""))


def ordner_neu(rel):
    p = _sicher(rel, muss_da_sein=False)
    os.makedirs(p, exist_ok=True)
    return "✓ Ordner angelegt: " + _rel(p)


STEMS_GEMERKT = os.path.join(DATEN, ".stems-erledigt.json")      # schreibt dj/stems-arbeiter.py


def stems_auftrag(pfade):
    """Titel für die Stems einreihen – als Liste außerhalb des Musik-Ordners (früher: Verknüpfungen in „Stems erzeugen“,
    die das DJ-Pult als zweiten Titel einlas). Der Stem-Dienst arbeitet sie nacheinander ab.
    Titel, die schon warten, aber einmal gescheitert sind, kommen noch einmal dran (sonst blieben sie für immer liegen)."""
    gem = _json(STEMS_GEMERKT) or {}
    fertig = _stem_namen()
    st_ = os.path.realpath(STEMS)
    liste = set(stems_liste.lesen())
    neu_, schon, haben, nochmal, anders = [], 0, 0, 0, 0
    geaendert, weg_schluessel = False, []
    for p in pfade:
        try:
            q = _sicher(p)
        except ValueError:
            anders += 1                                  # z. B. nur auf dem USB-Stick
            continue
        name = os.path.basename(q)
        rq = os.path.realpath(q)
        if not name.lower().endswith(ENDUNGEN) or name.lower().endswith((".stem.mp4", ".stem.m4a")) or rq.startswith(st_ + os.sep):
            anders += 1
            continue
        if os.path.splitext(name)[0].lower() in fertig:
            haben += 1
            continue
        if q in liste or rq.startswith(os.path.realpath(EINGANG) + os.sep):
            alt = [k for k, v in gem.items() if k.split("|")[0] == q and isinstance(v, dict) and v.get("fehler")]
            for k in alt:
                del gem[k]
                weg_schluessel.append(k)
                geaendert = True
            if alt:
                nochmal += 1
            else:
                schon += 1
            continue
        neu_.append(q)
    neu = stems_liste.dazu(neu_)
    if geaendert:
        def ohne_alte(d):                             # unter Sperre frisch gelesen – der Stem-Dienst schreibt dieselbe Datei
            d = d if isinstance(d, dict) else {}
            for k in weg_schluessel:
                d.pop(k, None)
            return d
        sicher.json_aendern(STEMS_GEMERKT, ohne_alte, {}, einrueckung=1)
    teile = [f"✓ {neu} Titel neu eingereiht"]
    if nochmal:
        teile.append(f"{nochmal} waren gescheitert und kommen noch einmal dran")
    if schon:
        teile.append(f"{schon} warten schon")
    if haben:
        teile.append(f"{haben} haben schon Stems")
    if anders:
        teile.append(f"{anders} übersprungen (Stem-Datei, USB-Stick o. ä.)")
    if neu_:
        teile.append(_stems_platz(neu_))
    da = os.path.exists("/opt/zynsimple-stems/venv")
    return " · ".join(teile) + ("" if da else " – das Stem-Werkzeug ist noch nicht eingerichtet (Übersicht → Stems)")


STEM_BYTES_S = 160_000            # eine Stem-Datei: 5 Tonspuren AAC 256 kbit/s ≈ 160 kB je Sekunde Musik


def _stems_platz(pfade):
    """Wie viel Platz brauchen die Stems dieser Titel ungefähr – und passt das?"""
    dauer = {}
    con = _db()
    if con is not None:
        try:
            dauer = {r[0]: r[1] for r in con.execute("SELECT t.location, l.duration FROM library l JOIN track_locations t "
                                                     "ON l.location = t.id WHERE l.mixxx_deleted = 0")}
        except sqlite3.Error:
            pass
        finally:
            con.close()
    noetig = sum((dauer.get(p) or 300) * STEM_BYTES_S for p in pfade)
    try:
        frei = shutil.disk_usage(MUSIK).free
    except OSError:
        return ""
    reserve = float(os.environ.get("ZS_STEMS_RESERVE_GB", "4")) * 1e9
    text = f"braucht etwa {speicher.groesse(noetig)} – frei sind {speicher.groesse(frei)}"
    if noetig > frei - reserve:
        text += (f" ⚠ passt nicht ganz: die Stems halten von selbst an, wenn nur noch {reserve / 1e9:.0f} GB frei sind "
                 "(mehr Platz: USB-Stick oder SSD, oder nur ausgewählte Titel)")
    return text


def stems_alle():
    """Die ganze Bibliothek (alles in „MUSIK gekauft“ außer Stem-Dateien) in die Warteschlange."""
    _dateien_cache["t"] = 0
    pfade = [_rel(p) for p in _alle_dateien()]
    return stems_auftrag([p for p in pfade if p])


NACHT = os.path.join(DATEN, ".nacht-analyse")
NACHT_WAHL = os.path.join(DATEN, ".nacht-ausschalten")          # „bpm“ / „alles“ = nach der Nacht-Analyse ausschalten
NACHT_AUS_GLEICH = os.environ.get("ZS_NACHT_AUS_GLEICH", "/run/zynsimple-nacht-aus")   # Countdown läuft – löschen = abbrechen


HAND_PAUSE = os.environ.get("ZS_HAND_PAUSE", os.path.join(DATEN, ".hintergrund-pause"))   # lesen analyse-/stems-arbeiter.py
PAUSE_DAUER = {"pause": 0, "pause-60": 60, "pause-180": 180, "pause-480": 480}             # Minuten; 0 = bis „Weitermachen“


def hand_pause():
    """None = Analyse und Stems laufen normal · sonst die Endzeit der Pause (0 = ohne Ende)."""
    try:
        with open(HAND_PAUSE, encoding="utf-8") as f:
            bis = int(float(f.read().strip() or 0))
    except OSError:
        return None
    except ValueError:
        bis = 0
    return None if bis and time.time() >= bis else bis


def analyse_befehl(was):
    """Zentrale → Analyse: „alle“ = alles Fehlende (auch früher Gescheitertes) noch einmal versuchen,
    „nacht“ = Nacht-Analyse an (Rauschen im Mischpult hält sie nicht an), „nacht-aus“ = wieder normal."""
    if was == "alle":
        try:
            sicher.json_aendern(ANALYSE_ERLEDIGT, lambda d: {}, {}, ascii=True)   # schreibt auch der Analyse-Dienst
        except OSError:
            pass
        text = "✓ Alle Titel ohne BPM/Tonart kommen noch einmal dran"
    elif was == "nacht":
        open(NACHT, "w").close()
        text = ("✓ Nacht-Analyse an – rechnet, solange das DJ-Pult zu ist und kein anderes Programm läuft; "
                "endet von selbst, wenn alles fertig ist")
    elif was in ("danach-an", "danach-bpm", "danach-alles"):
        w = was[7:]
        if w == "an":
            if os.path.exists(NACHT_WAHL):
                os.remove(NACHT_WAHL)
            return "✓ Nach der Nacht-Analyse bleibt der Zynthian an"
        with open(NACHT_WAHL, "w", encoding="utf-8") as f:
            f.write(w)
        return ("✓ Nach der Nacht-Analyse schaltet er sich aus" if w == "bpm" else
                "✓ Nach der Nacht-Analyse und allen Stems schaltet er sich aus") + " (2 Minuten Vorlauf, antippen = anlassen)"
    elif was in PAUSE_DAUER:
        bis = int(time.time()) + PAUSE_DAUER[was] * 60 if PAUSE_DAUER[was] else 0
        with open(HAND_PAUSE + ".neu", "w", encoding="utf-8") as f:
            f.write(str(bis))
        os.replace(HAND_PAUSE + ".neu", HAND_PAUSE)
        return ("❚❚ Analyse und Stems pausiert" + (time.strftime(" bis %H:%M", time.localtime(bis)) if bis else
                                                   " – bis du „Weitermachen“ tippst") + " · ein angefangener Titel bleibt stehen")
    elif was == "weiter":
        try:
            os.remove(HAND_PAUSE)
        except OSError:
            pass
        text = "▶ Analyse und Stems machen weiter"
    elif was == "nacht-aus":                          # abbrechen: Nacht-Modus aus, „danach ausschalten“ und Countdown abgesagt
        weg = []
        for p_ in (NACHT, NACHT_WAHL, NACHT_AUS_GLEICH):
            try:
                os.remove(p_)
                weg.append(p_)
            except OSError:
                pass
        text = "■ Nacht-Analyse beendet – Tempo und Tonart werden wieder nur ermittelt, wenn nichts gespielt wird" + \
            (" · Ausschalten abgesagt" if NACHT_WAHL in weg or NACHT_AUS_GLEICH in weg else "")
    else:
        raise ValueError("unbekannt")
    subprocess.call(["systemctl", "restart", "--no-block", "zynsimple-analyse"], stderr=subprocess.DEVNULL)
    if speicher._mixxx_laeuft() and was != "nacht-aus":
        text += " · gerade ist das DJ-Pult offen – los geht es, sobald es zu ist"
    return text


# ---- Bandcamp: eigene Sammlung durchsuchen, mit dem Zynthian abgleichen, Ausgewähltes im Wunschformat laden ----
BC_SKRIPT = os.path.join(HIER, "bandcamp.py")
_bc = {"faden": None, "lader": None}


def _bc_aufruf(was, zeit=3600):
    """Einen Netz-Befehl von bandcamp.py ausführen (eigener Prozess, niedrige Priorität) → dessen Antwort."""
    try:
        r = subprocess.run(["nice", "-n", "15", bc.python(), BC_SKRIPT, was], capture_output=True, text=True, timeout=zeit)
        return json.loads((r.stdout or "").strip().splitlines()[-1])
    except Exception as e:
        return {"ok": False, "fehler": f"{type(e).__name__}: {e}"}


def _bc_kette(*schritte):
    """Mehrere Befehle nacheinander im Hintergrund; der Stand steht in bc.stand(). Nur eine Kette zugleich."""
    if _bc["faden"] is not None and _bc["faden"].is_alive():
        raise ValueError("Bandcamp arbeitet gerade – einen Moment")

    def lauf():
        for s in schritte:
            if s == "einrichten":
                if not bc.stand().get("umgebung"):
                    _bc_aufruf("einrichten", zeit=1500)        # scheitert das, wird es ohne versucht
                continue
            a = _bc_aufruf(s)
            if not a.get("ok"):
                if a.get("abgewiesen") and not bc.stand().get("umgebung") and "einrichten" not in schritte:
                    _bc_aufruf("einrichten", zeit=1500)
                    a = _bc_aufruf(s)
                if not a.get("ok"):
                    return
    _bc["faden"] = threading.Thread(target=lauf, name="bandcamp", daemon=True)
    _bc["faden"].start()


def bandcamp_lader_starten():
    """Die Warteschlange abarbeiten lassen (falls etwas wartet und nicht schon geladen wird)."""
    if os.path.exists(AUFTRITT) or not bc.konto()["angemeldet"] or not bc.stand()["wartend"] or bc.lader_laeuft():
        return False
    if _bc["lader"] is not None and _bc["lader"].poll() is None:
        return False
    _bc["lader"] = subprocess.Popen(["nice", "-n", "15", bc.python(), BC_SKRIPT, "arbeiten"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


def _bibliothek_alben():
    try:
        con = _db()
        if con is None:
            return []
        rows = con.execute("SELECT DISTINCT IFNULL(artist, ''), IFNULL(album, '') FROM library WHERE mixxx_deleted = 0").fetchall()
        try:
            rows += con.execute("SELECT DISTINCT IFNULL(album_artist, ''), IFNULL(album, '') FROM library "
                                "WHERE mixxx_deleted = 0").fetchall()
        except sqlite3.Error:
            pass
        con.close()
        return rows
    except Exception:
        return []


_bc_pl = {"t": 0}


def bandcamp_playlists_anlegen(con=None):
    """Vorgemerkte Bandcamp-Playlists im DJ-Pult anlegen: jeden Titel in der DJ-Bibliothek suchen (Künstler + Titel,
    sonst Titel im passenden Album bzw. im Dateinamen) und die Playlist in der richtigen Reihenfolge schreiben.
    Neue Dateien kennt die Bibliothek erst, nachdem das DJ-Pult sie einmal eingelesen hat – darum bleibt eine Playlist
    vorgemerkt, bis alle Titel gefunden sind. Nur wenn Mixxx nicht läuft. → Zahl der bearbeiteten Playlists"""
    offen = bc._lesen(bc.PL_OFFEN, [])
    if not offen or (con is None and speicher._mixxx_laeuft()):
        return 0
    eigen = con is None
    con = con or _db(rw=True)
    if con is None:
        return 0
    try:
        nach_kt, nach_at, nach_datei = {}, {}, []
        for tid, kuenstler, titel, album, ort in con.execute(
                "SELECT l.id, IFNULL(l.artist, ''), IFNULL(l.title, ''), IFNULL(l.album, ''), IFNULL(t.location, '') FROM library l "
                "JOIN track_locations t ON l.location = t.id WHERE l.mixxx_deleted = 0 AND t.fs_deleted = 0"):
            nach_kt.setdefault((bc.norm(kuenstler), bc.norm(titel)), tid)
            nach_at.setdefault((bc.norm(album), bc.norm(titel)), tid)
            nach_datei.append((bc.norm(os.path.splitext(os.path.basename(ort))[0]), bc.norm(os.path.basename(os.path.dirname(ort))), tid))
        bleibt = []
        for o in offen:
            ids = []
            for t in o["titel"]:
                k, ti, al = bc.norm(t["kuenstler"]), bc.norm(t["titel"]), bc.norm(t.get("album", ""))
                tid = nach_kt.get((k, ti)) or (nach_at.get((al, ti)) if al else None)
                if not tid and ti:                     # ohne brauchbare Tags: Dateiname endet auf den Titel, Ordner = Album
                    tid = next((i for stamm, ordner, i in nach_datei if stamm.endswith(ti) and (not al or ordner.startswith(al))), None)
                if tid and tid not in ids:
                    ids.append(tid)
            if ids and len(ids) != o.get("gefunden"):
                pid = _playlist_id(con, {"name": o["name"]})
                con.execute("DELETE FROM PlaylistTracks WHERE playlist_id = ?", (pid,))
                _playlist_anwenden(con, {"was": "neu", "playlist": pid, "ids": ids})
            o["gefunden"] = len(ids)
            if len(ids) < len(o["titel"]):
                bleibt.append(o)
        con.commit()
    finally:
        if eigen:
            con.close()
    bc._schreiben(bc.PL_OFFEN, bleibt)
    return len(offen)


def bandcamp_stand(mit_sammlung=False):
    d = {"konto": bc.konto(), "stand": bc.stand(), "formate": {k: v[0] for k, v in bc.FORMATE.items()},
         "auftritt": os.path.exists(AUFTRITT), "arbeitet": _bc["faden"] is not None and _bc["faden"].is_alive()}
    try:
        d["frei"] = shutil.disk_usage(MUSIK if os.path.isdir(MUSIK) else DATEN).free
    except OSError:
        d["frei"] = 0
    # Wann die Playlists zuletzt geholt wurden – auch ohne Sammlung (billig), damit die Seite merkt, wann sie neu fragen muss.
    # Die Playlists selbst liegen dauerhaft in bandcamp/playlists.json und gehen bei keinem Befehl verloren.
    d["playlists_geholt"] = bc._lesen(bc.PLAYLISTS, {}).get("geholt", 0)
    if mit_sammlung:
        alben = _bibliothek_alben()
        d["sammlung"] = bc.sammlung(alben)
        d["playlists"] = bc.playlists(alben)
        if d["konto"].get("angemeldet") and d["sammlung"].get("geholt") and not d["playlists"].get("geholt") \
                and not d["arbeitet"] and not _bc_pl.get("auto"):
            _bc_pl["auto"] = True                       # noch nie geholt: einmal von selbst (danach über den Knopf)
            try:
                _bc_kette("playlists")
            except ValueError:
                pass
        if time.time() - _bc_pl["t"] > 60:            # vorgemerkte Playlists nachziehen (höchstens einmal pro Minute)
            _bc_pl["t"] = time.time()
            try:
                with _lock:
                    bandcamp_playlists_anlegen()
            except Exception:
                pass
    return d


def bandcamp_befehl(d):
    was = str(d.get("was", ""))
    if was == "anmelden":
        bc.konto_speichern(d.get("keks", ""))
        _bc_kette("einrichten", "pruefen", "sammlung")
        return "Anmeldung wird geprüft, danach wird deine Sammlung geholt …"
    if was == "abmelden":
        bc.abmelden()
        return "Abgemeldet – der Anmelde-Keks ist vom Zynthian gelöscht. Geladene Musik bleibt."
    if not bc.konto()["angemeldet"]:
        raise ValueError("Erst bei Bandcamp anmelden")
    if was == "neu":
        _bc_kette("sammlung")
        return "Sammlung wird neu geholt …"
    if was == "playlists":
        _bc_kette("playlists")
        return "Deine Bandcamp-Playlists werden geholt …"
    if was == "format":
        bc.format_merken(str(d.get("format", "")))
        return "✓ Format gemerkt"
    if was == "laden":
        if os.path.exists(AUFTRITT):
            raise ValueError("Im Auftritts-Modus wird nichts geladen – erst den Auftritts-Modus ausschalten")
        fmt = str(d.get("format") or bc.konto()["format"])
        n = bc.einreihen(d.get("ids") or [], fmt)
        bc.format_merken(fmt)
        bandcamp_lader_starten()
        if not n:
            return "Nichts Neues eingereiht (schon in der Warteschlange oder ohne Download)"
        return f"✓ {n} eingereiht ({fmt}) – wird nacheinander geladen" + (
            " · gerade wird gespielt, es geht danach los" if bc.wird_gespielt() else "")
    if was == "playlist":
        fmt = str(d.get("format") or bc.konto()["format"])
        nur = d.get("titel")
        n = bc.playlist_einreihen(d.get("playlist"), fmt, ganze_alben=bool(d.get("ganz")),
                                  nur=[str(x) for x in nur] if isinstance(nur, list) else None)
        bc.format_merken(fmt)
        if n and os.path.exists(AUFTRITT):
            return f"✓ {n} Käufe vorgemerkt – im Auftritts-Modus wird nichts geladen, es geht danach weiter"
        bandcamp_lader_starten()
        _bc_pl["t"] = 0
        return (f"✓ {n} Käufe eingereiht ({fmt})" if n else "✓ Alles dafür ist schon da") + \
            " – die Playlist erscheint im DJ-Pult, sobald es die Titel eingelesen hat"
    if was == "weiter":
        return "Es geht weiter" if bandcamp_lader_starten() else "Es wartet nichts – oder es wird schon geladen"
    if was == "leeren":
        return f"Warteschlange geleert ({bc.warteschlange_leeren()} gestrichen) – der laufende Kauf wird noch fertig"
    raise ValueError("unbekannt")


_dup = {"faden": None, "stand": {}}


def duplikate_stand():
    laeuft = _dup["faden"] is not None and _dup["faden"].is_alive()
    erg = None if laeuft else duplikate.letztes()
    return {"laeuft": laeuft, "stand": _dup["stand"], "ergebnis": erg, "mixxx": _mixxx_anzeige()}


def duplikate_befehl(d):
    was = str(d.get("was", ""))
    if was == "suchen":
        if _dup["faden"] is not None and _dup["faden"].is_alive():
            return "Die Suche läuft schon"

        def lauf():
            _dup["stand"] = {"schritt": "startet …", "prozent": 0}
            try:
                duplikate.suchen(lambda **k: _dup["stand"].update(k))
            except Exception as e:
                _dup["stand"] = {"fehler": f"{type(e).__name__}: {e}"}
        _dup["faden"] = threading.Thread(target=lauf, name="duplikate", daemon=True)
        _dup["faden"].start()
        return "Suche läuft – das dauert je nach Bibliothek ein paar Minuten"
    if was == "loeschen":
        auswahl = None if d.get("alle") else {"pfade": list(d.get("pfade") or []), "geister": [int(i) for i in d.get("geister") or []],
                                              "stem_paare": list(d.get("stem_paare") or [])}
        if d.get("nur_stems"):                           # nur die Paare Titel/Stem-Fassung, alle (auch die nicht gezeigten)
            auswahl = {"pfade": [], "geister": [], "stem_paare": [x["original"] for x in (duplikate.letztes() or {}).get("stem_paare", [])]}
        wahl = d.get("stem_behalten") or None
        if wahl not in (None, "stem", "original"):
            raise ValueError("Unbekannte Wahl")
        if duplikate.mixxx_laeuft():                     # DJ-Pult läuft: vormerken, kurz neu starten – dabei wird aufgeräumt
            if not duplikate.letztes():
                raise ValueError("Erst nach Duplikaten suchen")
            duplikate.vormerken(auswahl, wahl)
            _befehl("neu-einlesen")
            return "Das DJ-Pult startet kurz neu und räumt dabei auf – in einer halben Minute ist es wieder da"
        with _lock:
            r = duplikate.aufraeumen(auswahl, stem_behalten=wahl)
            try:
                duplikate.bibliothek_pflegen()
            except Exception:
                pass
        _dateien_cache["t"] = 0
        speicher._cache["daten"] = None
        t = f"🗑 {r['dateien']} Datei(en) gelöscht"
        if r.get("stem_paare"):
            t += f" (davon {r['stem_paare']} aus Paaren Titel/Stem-Fassung – " + \
                ("die Stem-Fassungen sind geblieben)" if wahl == "stem" else "die Originale sind geblieben)")
        if r["bytes"]:
            t += f" · {speicher.groesse(r['bytes'])} frei geworden"
        if r["geister"]:
            t += f" · {r['geister']} Einträge ohne Datei aus der Bibliothek genommen"
        if r["uebersprungen"]:
            t += f" · {r['uebersprungen']} übersprungen (hatten sich inzwischen geändert)"
        return t
    raise ValueError("unbekannt")


def wlan_befehl(d):
    was = str(d.get("was", ""))
    if was == "eintragen":
        return wlan.eintragen(d.get("name", ""), d.get("passwort", ""))
    if was == "bevorzugen":
        return wlan.bevorzugen(str(d.get("netz", "")))
    if was == "hartnaeckig":
        return wlan.hartnaeckig()
    if was == "loeschen":
        return wlan.loeschen(str(d.get("netz", "")))
    if was == "verbinden":
        return wlan.verbinden(str(d.get("netz", "")))
    raise ValueError("unbekannt")


CORS = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "GET, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type"}
HANDY_PORT = 8090


def _adressen():
    """Eigene IPv4-Adressen, höchstens 10 s alt (ip -4 läuft in einem Faden, hängt es, kommt der letzte Stand)."""
    return _frisch("adressen", wlan_ap.adressen, alter=10.0, warten=1.0, sonst=[]) or []


def ping(port):
    """Kurz und ohne PIN: Ist hier ein Zynthian? Unter welchen Adressen? (für die Suche der Zentrale am Handy)
    Verrät nichts Geheimes – kein Passwort, keine PIN."""
    st = wlan_ap.stand_lesen()
    liste = _adressen()
    return {"zynthian": True, "app": "Zynthian-Zentrale", "name": socket.gethostname(), "version": version(), "port": port,
            "handy_port": HANDY_PORT, "adressen": [a["ip"] for a in liste],
            "beste": wlan_ap.beste_adresse(liste, bool(st.get("aktiv"))),
            "eigenes_wlan": {"ssid": st.get("ssid") or wlan_ap.SSID, "aktiv": bool(st.get("aktiv")), "adresse": wlan_ap.ADRESSE,
                             "modus": st.get("modus", "")}}


def eigenes_wlan_stand(port=8091):
    """Alles für die Karte „📡 Eigenes WLAN“ der Zentrale (mit Passwort – liegt hinter der PIN)."""
    e = wlan_ap.lesen()
    st = wlan_ap.stand_lesen()
    liste = _adressen()
    beste = wlan_ap.beste_adresse(liste, bool(st.get("aktiv")))
    return {"modus": e["modus"], "modus_text": wlan_ap.MODUS_TEXT[e["modus"]], "modi": wlan_ap.MODUS_TEXT,
            "gleichzeitig": e["gleichzeitig"], "ssid": e["ssid"], "passwort": e["passwort"],
            "qr_wlan": wlan_ap.wlan_qr_text(e), "aktiv": bool(st.get("aktiv")), "text": st.get("text") or "Wache startet …",
            "grund": st.get("grund", ""), "geraet": st.get("geraet", ""), "teilen": st.get("teilen", ""),
            "funke": st.get("funke", []), "fehler": st.get("fehler", ""), "adresse": wlan_ap.ADRESSE, "adressen": liste, "beste": beste,
            "diagnose": wlan_ap.diagnose(st),             # Selbstdiagnose im Klartext (11.70): an? Geräte? Zentrale erreichbar? letzte Anfrage?
            "zentrale": f"http://{beste}:{port}/" if beste else "", "handy": f"http://{beste}:{HANDY_PORT}/" if beste else ""}


def eigenes_wlan_befehl(d):
    modus = str(d.get("modus", ""))
    if modus not in wlan_ap.MODI and "gleichzeitig" not in d:
        raise ValueError("Eigenes WLAN: aus, automatisch, immer an oder immer an + Internet teilen")
    marke = os.environ.get("ZS_DT_MARKE", "/run/zynsimple-dauertest.laeuft")
    if os.path.exists(marke) and time.time() - os.path.getmtime(marke) < 90:
        raise ValueError("Während des Dauertests bleibt das Netz, wie es ist")
    text = wlan_ap.modus_setzen(modus) if modus in wlan_ap.MODI else wlan_ap.gleichzeitig_setzen(bool(d.get("gleichzeitig")))
    w = wlan_ap.wache()
    if w is not None:
        w.anstossen()
    return text


# ---------------------------------------------------------------------------------------------
# 📲 Update übers Handy (dj/handy_update.py): die Zentrale-App lädt vor und schickt die Dateien über das eigene WLAN
# ---------------------------------------------------------------------------------------------
def handy_apps():
    """Programme, die übers Handy kommen können – mit Repo/Zweig, aus denen das Handy laden soll."""
    repo, zweig, _ = update_kanal.repo_zweig(einstellungen())
    erg = {"zynsimple": {"name": "ZynSimple", "ordner": ZS_DIR, "repo": repo, "zweige": [zweig] + (["main"] if zweig != "main" else []),
                         "haupt": "zynsimple_boot.py", "version": version()}}
    for wer, a in APPS.items():
        erg[wer] = {"name": a["name"], "ordner": a["app"], "repo": a["repo"], "zweige": list(a["zweige"]), "haupt": a["datei"],
                    "version": _app_version(wer)}
    b = {}
    _barden_stand(b)
    erg["barden"] = {"name": "Barden Beats", "repo": "gansklebrig/Imres-tales-Public", "zweige": ["main"], "version": b.get("version"),
                     "nur_anzeige": True, "grund": "kommt per git – das Update braucht Internet am Zynthian"}
    return erg


def handy_stand():
    apps = handy_apps()
    for wer, a in apps.items():
        a.pop("ordner", None)
        a["laeuft"] = hu._lauf.get(wer) or _app_lauf.get(wer) or ""
        a["fehler"] = hu._lauf.get(wer + "/fehler") or ""
    hu.aufraeumen()
    return {"apps": apps, "installation_laeuft": merker.installation_laeuft(), "auftritt": os.path.exists(AUFTRITT),
            "ablage": hu.ablage_groesse(), "reihenfolge": ["tekk", "bardhero", "zynsimple"]}


def _handy_app(d):
    wer = str(d.get("app", ""))
    a = handy_apps().get(wer)
    if not a or a.get("nur_anzeige"):
        raise ValueError("Dieses Programm kommt nicht übers Handy" + (f" ({a['grund']})" if a else ""))
    return wer, a


def handy_vergleich(d):
    wer, a = _handy_app(d)
    return dict(hu.vergleich(wer, a["ordner"], d.get("baum")), version=a["version"])


def handy_installieren(d):
    """Prüfen und im Hintergrund installieren – derselbe Weg wie das normale Update."""
    import tempfile
    wer, a = _handy_app(d)
    neu = str(d.get("version", "")).strip()
    if os.path.exists(AUFTRITT):
        raise ValueError("Auftritts-Modus ist an – keine Updates")
    if merker.installation_laeuft() or any(hu._lauf.get(w) for w in ("zynsimple", "tekk", "bardhero")):
        raise ValueError("Es läuft schon eine Installation – gleich nochmal")
    if not neu or hu.version_tupel(neu) <= hu.version_tupel(a["version"]):
        raise ValueError(f"{a['name']} {neu or '?'} ist nicht neuer als die installierte {a['version']}")
    baum = hu.baum_pruefen(d.get("baum"))
    ort = os.path.dirname(a["ordner"].rstrip("/")) or "/"
    brauch = sum(e["groesse"] for e in baum) * 2 + 100_000_000
    frei = shutil.disk_usage(ort).free if os.path.isdir(ort) else 0
    if frei < brauch:
        raise ValueError(f"Zu wenig Platz auf der Karte: {frei / 1e6:.0f} MB frei, {brauch / 1e6:.0f} MB nötig")
    tmp = tempfile.mkdtemp(prefix=f".{wer}-handy-", dir=ort)
    try:
        src = hu.quelle_bauen(wer, a["ordner"], baum, neu, a["haupt"], os.path.join(tmp, "quelle"))
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    hu._lauf.pop(wer + "/fehler", None)
    hu._lauf[wer] = f"installiert {neu} …"
    zs_protokoll(f"Update übers Handy: {a['name']} {neu} (Commit {str(d.get('commit', ''))[:12]}, Zweig {d.get('zweig', '')})")

    def lauf():
        try:
            if wer == "zynsimple":
                hu.aufraeumen(wer)
                _install_starten(src, tmp)               # losgelöst – startet am Ende auch die Zentrale neu
                return
            _app_installieren(wer, src, tmp, os.path.join(ort, f".{wer}-update.log"))
            hu.aufraeumen(wer)
        except Exception as e:
            hu._lauf[wer + "/fehler"] = str(e)[:300]
        finally:
            if wer != "zynsimple":
                shutil.rmtree(tmp, ignore_errors=True)
            hu._lauf.pop(wer, None)
    threading.Thread(target=lauf, daemon=True, name="handy-update-" + wer).start()
    return f"✓ {a['name']} {neu} wird installiert – die Musik spielt weiter"


def _dj_modul():
    """zynsimple/dj.py (Stem-Werkzeug, Mixxx 2.6) – direkt aus der Datei, ohne die Zynthian-Oberfläche zu laden."""
    import importlib.util
    pfad = os.path.join(os.path.dirname(HIER), "zynsimple", "dj.py")
    spec = importlib.util.spec_from_file_location("zs_dj", pfad)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def stems_stand():
    dj = _dj_modul()
    return {"bereit": dj.stems_bereit(), "einrichten": dj.stems_install_stand(),
            "mixxx26": dj.mixxx26_da(), "mixxx26_bau": dj.mixxx26_stand(), "korrektur": mixxx_korrektur.status(),
            "auto": bool(einstellungen().get("dj_stems", True))}


_sortier_lock = threading.Lock()


def stems_sortieren():
    """„Stems nach Ordnern sortieren“: flache Stem-Dateien in die Ordner ihrer Originale (Künstler/Album) legen und die
    Pfade in der DJ-Bibliothek mitziehen. Läuft das DJ-Pult, wird es vorgemerkt und beim nächsten Start erledigt."""
    if not _sortier_lock.acquire(blocking=False):
        return "Das Sortieren läuft schon"
    try:
        r = stems_ordner.sortieren(MUSIK, STEMS, EINGANG, DB, STEMS_GEMERKT, laeuft=speicher._mixxx_laeuft)
    finally:
        _sortier_lock.release()
    _dateien_cache["t"] = 0
    speicher._cache["daten"] = None
    return r["text"]


def stems_befehl(was):
    dj = _dj_modul()
    if was == "einrichten":
        if dj.stems_bereit():
            return "Das Stem-Werkzeug ist schon eingerichtet"
        dj.stems_einrichten()
        return "Stem-Werkzeug wird eingerichtet – etwa 1 GB, braucht Internet, dauert 10–30 Minuten"
    if was == "alle":
        return stems_alle()
    if was == "sortieren":
        return stems_sortieren()
    if was == "mixxx26":
        if dj.mixxx26_da() and mixxx_korrektur.noetig():
            _kein_auftritt()
            threading.Thread(target=mixxx_korrektur.einmal, daemon=True).start()
            return "Korrigiertes Mixxx 2.6 wird geholt (sobald das DJ-Pult zu ist und nichts spielt)"
        if dj.mixxx26_da():
            return "Mixxx 2.6 ist schon eingebaut"
        dj.mixxx26_starten()
        return "Mixxx 2.6 wird eingebaut – lädt das fertige Paket, braucht Internet und wenige Minuten"
    raise ValueError("unbekannt")


def neu_analysieren(ids):
    """BPM und Tonart dieser Titel vergessen – die Hintergrund-Analyse bestimmt sie neu."""
    if speicher._mixxx_laeuft():
        raise ValueError("Geht nur, solange das DJ-Pult nicht läuft (die Analyse pausiert dann ohnehin)")
    con = _db(rw=True)
    if con is None:
        raise ValueError("Noch keine Bibliothek")
    try:
        pfade = []
        for i in ids:
            r = con.execute("SELECT t.location FROM library l JOIN track_locations t ON l.location = t.id WHERE l.id = ?",
                            (int(i),)).fetchone()
            if r:
                pfade.append(r[0])
                con.execute("UPDATE library SET bpm = 0, key_id = 0, key = '' WHERE id = ?", (int(i),))
        con.commit()
    finally:
        con.close()
    def ohne(erledigt):                              # unter Sperre frisch gelesen – schreibt auch der Analyse-Dienst
        erledigt = erledigt if isinstance(erledigt, dict) else {}
        for p in pfade:
            erledigt.pop(p, None)
        return erledigt
    try:
        sicher.json_aendern(ANALYSE_ERLEDIGT, ohne, {}, ascii=True)
    except OSError:
        pass
    subprocess.call(["systemctl", "restart", "--no-block", "zynsimple-analyse"], stderr=subprocess.DEVNULL)
    return f"✓ {len(pfade)} Titel werden neu analysiert (im Hintergrund, solange das DJ-Pult nicht läuft)"


# ---------------------------------------------------------------------------------------------
# Fernbedienung, Updates
# ---------------------------------------------------------------------------------------------
def _befehl(*args):
    cmd = [BEFEHL] + list(args)
    if shutil.which("systemd-run"):
        cmd = ["systemd-run", "--no-block", "--collect", "--quiet"] + cmd
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def an_mixxx(cc, wert):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    try:
        s.sendto(f"CC {int(cc)} {int(wert)}".encode(), BEFEHL_SOCK)
    finally:
        s.close()


MODI = {"dj": "DJ-Pult", "zynthian": "Mischpult", "imres": "Barden Beats", "bardhero": "Bard Hero", "tekk": "Tekk-Maschine",
        "neustart": "Neustart", "aus": "Ausschalten"}


def modus_wechseln(ziel):
    if ziel not in MODI:
        raise ValueError("Unbekanntes Ziel")
    if ziel == "imres" and not os.path.exists("/usr/local/bin/imres-modus"):
        raise ValueError("Barden Beats ist nicht installiert")
    if ziel in ("bardhero", "tekk"):
        b = "/usr/local/bin/" + ("bard-hero" if ziel == "bardhero" else "tekk-maschine")
        if not os.path.exists(b) and modus() == "mischpult":
            raise ValueError(f"{MODI[ziel]} ist noch nicht installiert – am Zynthian unter ⇄ Apps antippen, "
                             "dann wird sie einmalig geladen")
    _befehl(ziel)
    return f"→ {MODI[ziel]} …"


DJ_BEFEHLE = {"play_a": (114, 1), "play_b": (114, 2), "panik": (115, 1), "normal": (115, 2)}


def dj_befehl(was):
    if modus() != "dj":
        raise ValueError("Das DJ-Pult läuft gerade nicht")
    if was not in DJ_BEFEHLE:
        raise ValueError("Unbekannter Befehl")
    an_mixxx(*DJ_BEFEHLE[was])
    return "✓"


def dj_laden(track_id, deck):
    """Über die Handy-Seite des DJ-Pults laden (sie läuft in der DJ-Sitzung und darf das Mixxx-Fenster bedienen)."""
    if modus() != "dj":
        raise ValueError("Das DJ-Pult läuft gerade nicht")
    req = urllib.request.Request(f"http://127.0.0.1:{einstellungen().get('web_port', 8090)}/api/bib/laden",
                                 data=json.dumps({"id": int(track_id), "deck": int(deck)}).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        j = json.loads(r.read() or b"{}")
    if j.get("fehler"):
        raise ValueError(j["fehler"])
    return f"→ Deck {'A' if int(deck) == 1 else 'B'}"


def einlesen():
    if modus() != "dj":
        return "Neue Titel erscheinen beim nächsten Start des DJ-Pults von selbst"
    import bibliothek
    if bibliothek.live_moeglich():
        _befehl("einlesen-live")
        return "Mixxx liest die neue Musik ein – was läuft, läuft weiter"
    _befehl("neu-einlesen")
    return "Mixxx startet kurz neu und liest die Musik ein …"


_update = {"t": 0, "daten": {}}
# eigene Programme mit eigener Version: werden hier geprüft und von GitHub geholt (ZIP → install.sh), egal welches Programm gerade läuft
APPS = {"tekk": {"name": "Tekk-Maschine", "app": "/zynthian/zynthian-my-data/tekk-maschine", "repo": "gansklebrig/tekkkeee", "datei": "maschine.py",
                 "zweige": ("stabil", "main"), "dienst": "tekk-maschine.service", "log": "/tmp/tekk-app-install.log",
                 "daten": "/zynthian/zynthian-my-data/tekkmaschine"},
        "bardhero": {"name": "Bard Hero", "app": "/zynthian/zynthian-my-data/bard-hero", "repo": "gansklebrig/Bard-Hero", "datei": "bardhero.py",
                     "zweige": ("stabil", "main"), "dienst": "bard-hero.service", "log": "/tmp/bardhero-app-install.log",
                     "daten": "/zynthian/zynthian-my-data/bardhero"}}
_app_lauf = {}                    # wer → Text, solange ein Update läuft;  wer + "/fehler" → letzter Fehler
# Barden Beats: kommt per git (die Seite liegt in BARDEN/seite), Update und „vorige Version“ macht imres-modus
BARDEN = "/zynthian/zynthian-my-data/imres"
BARDEN_BEFEHL = "/usr/local/bin/imres-modus"
APT_CACHE = "/var/cache/apt/archives"


def _git_barden(*args, zeit=15):
    """git im Ordner von Barden Beats → Ausgabe oder None (kein git, kein Internet, Zeit um)"""
    try:
        r = subprocess.run(["git", "-C", os.path.join(BARDEN, "seite")] + list(args), capture_output=True, text=True, timeout=zeit,
                           env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
        return r.stdout.strip() if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def _barden_online():
    """Stand von Barden Beats bei GitHub (Kennung der neuesten Fassung) – oder None"""
    aus = _git_barden("ls-remote", "origin", "refs/heads/main")
    return aus.split()[0] if aus else None


def _barden_stand(e):
    """Was von Barden Beats auf dem Gerät liegt: Version, Stand, ob es eine vorige Version zum Zurückholen gibt"""
    e["installiert"] = os.path.exists(BARDEN_BEFEHL)
    try:
        with open(os.path.join(BARDEN, "seite", "zynthian", "VERSION"), encoding="utf-8") as f:
            e["version"] = f.read().strip()
    except OSError:
        e["version"] = None
    hier = _git_barden("rev-parse", "HEAD", zeit=5) if e["installiert"] else None
    e["stand"] = hier[:7] if hier else None
    e["neu"] = bool(e["installiert"] and hier and e.get("online") and e["online"] != hier)
    alte = sorted(glob.glob(os.path.join(BARDEN, "seite.alt-*")))
    e["vorher"] = os.path.basename(alte[-1])[len("seite.alt-"):] if alte else None
    e["laeuft"] = _app_lauf.get("barden")
    e["fehler"] = _app_lauf.get("barden/fehler", "")
    return e


def barden_lauf(was):
    """Barden Beats aktualisieren oder die vorige Version zurückholen – der Fortschritt (SCHRITT n/m …) steht in der Zentrale."""
    _app_lauf.pop("barden/fehler", None)
    letzte = ""
    try:
        p = subprocess.Popen([BARDEN_BEFEHL, "aktualisieren" if was == "update" else "zurueck"], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, errors="replace")
        for zeile in p.stdout:
            zeile = zeile.replace("\r", "\n").strip().splitlines()[-1:] or [""]
            if not zeile[0]:
                continue
            letzte = zeile[0]
            m = re.match(r"SCHRITT (\d+)/(\d+) (.*)", letzte)
            if m:
                _app_lauf["barden"] = f"Schritt {m.group(1)} von {m.group(2)}: {m.group(3)}"
        if p.wait(timeout=900) != 0:
            raise RuntimeError(letzte[-220:] or "Barden Beats meldet einen Fehler")
        _update["t"] = 0                                  # Stand beim nächsten Blick neu holen
        if was == "update":
            nach_update_aufraeumen("Barden Beats")
    except Exception as e:
        _app_lauf["barden/fehler"] = str(e)
    finally:
        _app_lauf.pop("barden", None)


def _app_version(wer):
    try:
        with open(os.path.join(APPS[wer]["app"], "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return None


def _app_online(wer):
    a = APPS[wer]
    for zweig in a["zweige"]:
        try:
            url = f"https://raw.githubusercontent.com/{a['repo']}/{zweig}/VERSION?t={int(time.time())}"
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ZynSimple-Zentrale"}), timeout=8) as r:
                return r.read(40).decode("utf-8", "replace").strip()
        except Exception:
            continue
    return None


def _apps_stand(d):
    """laufende Angaben (Version auf dem Gerät, läuft gerade ein Update?) – immer frisch, auch wenn der Rest gemerkt ist"""
    for wer, a in APPS.items():
        e = d.setdefault("apps", {}).setdefault(wer, {"name": a["name"], "online": None})
        e["installiert"] = _app_version(wer)
        e["neu"] = bool(e.get("online") and (not e["installiert"] or _ver(e["online"]) > _ver(e["installiert"])))
        e["laeuft"] = _app_lauf.get(wer)
        e["fehler"] = _app_lauf.get(wer + "/fehler", "")
        e["vorher"] = _app_vorher(wer)
    _barden_stand(d.setdefault("barden", {}))
    z = d.get("zynsimple", {})
    if isinstance(z, dict):
        z["laeuft"] = _app_lauf.get("zynsimple") or ("Installation läuft …" if merker.installation_laeuft() else None)
        z["fehler"] = _app_lauf.get("zynsimple/fehler", "")
    d["offen"] = ([w for w, e in d["apps"].items() if e["neu"] and e["installiert"]] + (["barden"] if d["barden"]["neu"] else [])
                  + (["zynsimple"] if z.get("neu") else []))
    d["alle_laeuft"] = bool(_app_lauf.get("alle"))
    weg = update_reste()
    d["reste"] = {"anzahl": len(weg), "groesse": sum(g for _, g, _ in weg), "liste": [f"{os.path.basename(p)} – {grund}" for p, _, grund in weg][:12]}
    d["aufraeumen"] = aufraeum_schalter()          # Schalter „nach Updates automatisch aufräumen“ + zuletzt aufgeräumt
    return d


def _app_vorher(wer):
    """Version der vorigen Fassung (install.sh hebt sie als <ordner>.vorher auf) – oder None"""
    v = APPS[wer]["app"] + ".vorher"
    try:
        with open(os.path.join(v, "VERSION"), encoding="utf-8") as f:
            return f.read().strip() if os.path.isfile(os.path.join(v, "install.sh")) else None
    except OSError:
        return None


def _app_installieren(wer, src, tmp, protokoll):
    """install.sh aus src laufen lassen; läuft das Programm gerade, danach neu starten"""
    a = APPS[wer]
    with open(protokoll, "w") as logf:
        rc = subprocess.call(["bash", os.path.join(src, "install.sh")], stdout=logf, stderr=subprocess.STDOUT, timeout=600,
                             env=dict(os.environ, TMPDIR=tmp))          # auch der Übersetzer soll auf der Karte arbeiten
    if rc != 0:
        try:
            with open(protokoll, encoding="utf-8", errors="replace") as f:
                ende = " · ".join(x.strip() for x in f.read().splitlines()[-3:] if x.strip())[-220:]
        except OSError:
            ende = ""
        raise RuntimeError(f"Installation fehlgeschlagen (Schritt endete mit {rc}): {ende or 'kein Protokoll'}")
    if subprocess.call(["systemctl", "is-active", "-q", a["dienst"]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
        _app_lauf[wer] = "startet neu …"
        subprocess.call(["systemctl", "restart", "--no-block", a["dienst"]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(3)


def app_zurueck(wer):
    """Die vorige Version wieder einspielen. Sie wird erst kopiert: install.sh räumt <ordner>.vorher selbst weg, bevor es
    die laufende Fassung dorthin schiebt – direkt von dort gestartet, würde es sich die eigene Quelle löschen."""
    import tempfile
    a = APPS[wer]
    ort = os.path.dirname(a["app"])
    tmp = tempfile.mkdtemp(prefix=f".{wer}-zurueck-", dir=ort)
    try:
        _app_lauf.pop(wer + "/fehler", None)
        if not _app_vorher(wer):
            raise RuntimeError("Es gibt keine gesicherte vorige Version")
        src = os.path.join(tmp, "vorher")
        shutil.copytree(a["app"] + ".vorher", src, symlinks=True)
        _app_lauf[wer] = "vorige Version wird eingespielt …"
        _app_installieren(wer, src, tmp, os.path.join(ort, f".{wer}-update.log"))
    except Exception as e:
        _app_lauf[wer + "/fehler"] = str(e)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        _app_lauf.pop(wer, None)


# ---- Aufräumen: was von Updates liegen geblieben ist ----
def _groesse(p):
    try:
        if os.path.isdir(p) and not os.path.islink(p):
            return sum(os.path.getsize(os.path.join(w, f)) for w, _, fs_ in os.walk(p) for f in fs_ if not os.path.islink(os.path.join(w, f)))
        return os.path.getsize(p)
    except OSError:
        return 0


def _zip_version(p):
    """Version in einer Update-ZIP (None = beschädigt oder keine solche ZIP)"""
    import zipfile
    try:
        with zipfile.ZipFile(p) as zf:
            for n in zf.namelist():
                if n.count("/") <= 1 and n.endswith("VERSION"):
                    return zf.read(n).decode("utf-8", "replace").strip()
    except (OSError, zipfile.BadZipFile, RuntimeError):
        pass
    return None


def update_reste():
    """→ [(pfad, groesse, grund)] – nur, was sicher weg kann. Eine fertig geladene, noch nicht installierte neuere Version bleibt
    liegen (damit setzt das Programm eine abgebrochene Installation ohne neuen Download fort)."""
    import tempfile
    weg = []
    alt = lambda p: time.time() - os.path.getmtime(p) > 3600          # noqa: E731  älter als eine Stunde: gehört zu nichts Laufendem
    for wer, a in APPS.items():
        if _app_lauf.get(wer):
            continue
        for p in glob.glob(os.path.join(os.path.dirname(a["app"]), f".{wer}-update-*")) + glob.glob(os.path.join(os.path.dirname(a["app"]), f".{wer}-zurueck-*")):
            if os.path.isdir(p):
                weg.append((p, _groesse(p), "Rest eines abgebrochenen Updates"))
        jetzt = _ver(_app_version(wer) or "0")
        for p in sorted(glob.glob(os.path.join(a["daten"], "updates", "*"))):
            if p.endswith(".teil"):
                weg.append((p, _groesse(p), "abgebrochener Download"))
            elif p.endswith(".zip"):
                v = _zip_version(p)
                if v is None:
                    weg.append((p, _groesse(p), "beschädigte Datei"))
                elif _ver(v) <= jetzt:
                    weg.append((p, _groesse(p), f"Version {v} ist schon installiert"))
    for muster in ("tekk-update-*", "bardhero-update-*", "tekk-zentrale-*", "bardhero-zentrale-*", "tekk-app-*", "bardhero-app-*", "zynsimple-zurueck-*"):
        for p in glob.glob(os.path.join(tempfile.gettempdir(), muster)):
            try:
                if not p.endswith(".log") and alt(p):
                    weg.append((p, _groesse(p), "Entpack-Rest eines früheren Updates"))
            except OSError:
                pass
    if not _app_lauf.get("barden"):
        for p in glob.glob(os.path.join(BARDEN, "seite.verworfen-*")):
            weg.append((p, _groesse(p), "verworfene Fassung von Barden Beats"))
        neu = os.path.join(BARDEN, "seite.neu")
        try:
            if os.path.isdir(neu) and os.path.isdir(os.path.join(BARDEN, "seite")) and alt(neu):
                weg.append((neu, _groesse(neu), "Rest eines abgebrochenen Barden-Beats-Updates"))
        except OSError:
            pass
    debs = glob.glob(os.path.join(APT_CACHE, "*.deb"))
    if debs:
        weg.append((APT_CACHE, sum(_groesse(x) for x in debs), f"Paket-Zwischenspeicher ({len(debs)} Pakete)"))
    return weg


def aufraeum_schalter(an=None):
    """„Nach Updates automatisch aufräumen“ – eine Einstellung für alle Programme (zyngemeinsam.update).
    → {"an", "zeit", "frei", "programm"}; ohne Bibliothek: an, aber ohne gespeicherten Stand."""
    bib = zg.modul("update", 2)
    if bib is None or not hasattr(bib, "auto_aufraeumen_an"):
        return {"an": True, "zeit": 0, "frei": 0, "programm": ""}
    if an is not None:
        bib.auto_aufraeumen_setzen(an)
    b = bib.aufraeum_bericht()
    return {"an": bib.auto_aufraeumen_an(), "zeit": b.get("zeit", 0), "frei": b.get("frei", 0),
            "programm": b.get("programm", ""), "grund": b.get("grund", "")}


def nach_update_aufraeumen(wer="", zwang=False):
    """Nach JEDEM Update automatisch aufräumen (Standard an, abschaltbar) – in einem eigenen Faden, damit weder die
    Zentrale noch die Oberfläche darauf wartet. Löschen auf der Karte kann Sekunden dauern.
    Weg kommen dieselben Dinge wie beim Menüpunkt „Aufräumen“: ZIPs installierter und überholter Versionen,
    abgebrochene Downloads, beschädigte ZIPs, Entpack-Reste, verworfene Fassungen, apt-Zwischenspeicher. Die laufende
    und die vorige Fassung (`.vorher`, `seite.alt-…`) bleiben – „Zurück zur vorherigen Version“ geht weiter."""
    bib = zg.modul("update", 2)
    if bib is None or not hasattr(bib, "auto_aufraeumen_nebenher"):
        return None
    if not zwang and not bib.auto_aufraeumen_an():
        return None

    def tun():
        try:
            weg = update_reste()
        except Exception:
            return
        try:
            bib.auto_aufraeumen(wer or "ZynSimple", weg=weg, zwang=zwang,
                                grund="vor dem Entpacken: zu wenig Platz" if zwang else "nach dem Update")
        except Exception:
            pass
    f = threading.Thread(target=tun, name="zentrale-aufraeumen", daemon=True)
    f.start()
    return f


def update_aufraeumen():
    if any(v for k, v in _app_lauf.items() if "/" not in k):
        raise ValueError("Gerade läuft ein Update – danach aufräumen")
    frei = n = 0
    for p, g, _ in update_reste():
        try:
            if p == APT_CACHE:
                subprocess.call(["apt-get", "clean"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            elif os.path.isdir(p):
                shutil.rmtree(p)
            else:
                os.remove(p)
            frei += g
            n += 1
        except (OSError, subprocess.SubprocessError):
            pass
    if not n:
        return "Es liegt nichts herum"
    return f"✓ Aufgeräumt: {frei / 1e6:.0f} MB frei geworden".replace(" 0 MB", " unter 1 MB")


def alle_aktualisieren(liste):
    """Alles, wofür es etwas Neues gibt, der Reihe nach. ZynSimple kommt zuletzt: sein Update startet auch die Zentrale neu –
    liefe da noch ein anderes, wäre es mittendrin weg."""
    try:
        # die gemeinsame Bibliothek zuerst: Apps, die gleich neu starten, finden dann schon die neue Fassung
        bib = zg.modul("update", 2)
        if bib is not None and hasattr(bib, "bibliothek_aktualisieren") and any(w != "zynsimple" for w in liste):
            _app_lauf["alle"] = "gemeinsame Bibliothek …"
            try:
                kanal_ = "main" if (sicher.json_lesen(ZS_JSON, {}) or {}).get("update_kanal") == "test" else "stabil"
            except Exception:
                kanal_ = "stabil"
            try:
                r = bib.bibliothek_aktualisieren(kanal_)
                log_zeile = f"Bibliothek: {r.get('text')}"
            except Exception as e:
                log_zeile = f"Bibliothek: {e}"
            print("Zentrale:", log_zeile, flush=True)
        for i, was in enumerate(liste):
            _app_lauf["alle"] = f"{i + 1} von {len(liste)}"
            if was in APPS:
                _app_lauf[was] = "wird geladen …"
                app_update(was)
            elif was == "barden":
                _app_lauf["barden"] = "wird geladen …"
                barden_lauf("update")
            elif was == "zynsimple":
                _app_lauf.pop("alle", None)
                update_starten("zynsimple")
    finally:
        _app_lauf.pop("alle", None)
        _update["t"] = 0


def app_update(wer):
    """Programm von GitHub laden und installieren; läuft es gerade, wird es danach neu gestartet."""
    if os.path.exists(AUFTRITT):
        raise ValueError("Auftritts-Modus ist an – keine Updates. Ausschalten: am Zynthian in jedem Programm im Menü")
    import tempfile
    import zipfile
    a = APPS[wer]
    # auf der Karte arbeiten, nicht in /tmp: /tmp liegt im Arbeitsspeicher und ist für 150 MB Klänge (ZIP + ausgepackt) zu klein
    ort = os.path.dirname(a["app"])
    # Reste früherer Versuche weg – vor allem aus /tmp: der liegt im Arbeitsspeicher, und ist er voll, scheitert jede Installation
    # schon an ihrer ersten Protokoll-Zeile
    reste = glob.glob(os.path.join(ort, f".{wer}-update-*"))
    for muster in ("tekk-update-*", "tekk-zentrale-*", "bardhero-zentrale-*", "tekk-app-*", "bardhero-app-*", "tekk-*.zip", "tekk-*.zip.teil"):
        reste += glob.glob(os.path.join(tempfile.gettempdir(), muster))
    for alt in reste:
        if os.path.isdir(alt):
            shutil.rmtree(alt, ignore_errors=True)
        elif not alt.endswith(".log"):
            try:
                os.remove(alt)
            except OSError:
                pass
    protokoll = os.path.join(ort, f".{wer}-update.log")          # das Protokoll liegt auf der Karte, nicht in /tmp
    # Kann das Programm sich selbst sparsam aktualisieren (nur geänderte Dateien laden)? Dann das nehmen – es spart jedes Mal
    # über 100 MB. Scheitert es, geht es unten wie bisher mit dem ganzen Paket weiter.
    eigen = os.path.join(a["app"], "aktualisieren.py")
    try:
        kann = "--jetzt" in open(eigen, encoding="utf-8").read()
    except OSError:
        kann = False
    if kann:
        try:
            _app_lauf.pop(wer + "/fehler", None)
            p = subprocess.Popen(["/usr/bin/python3" if os.path.exists("/usr/bin/python3") else sys.executable, eigen, "--jetzt", "--auch-wenn-aktuell"],
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            letzte = ""
            for zeile in p.stdout:
                if zeile.strip():
                    letzte = zeile.strip()
                    _app_lauf[wer] = letzte[:90]
            if p.wait(timeout=900) == 0 and letzte.startswith("Fertig!"):
                if subprocess.call(["systemctl", "is-active", "-q", a["dienst"]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
                    _app_lauf[wer] = "startet neu …"
                    subprocess.call(["systemctl", "restart", "--no-block", a["dienst"]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    time.sleep(3)
                _app_lauf.pop(wer, None)
                nach_update_aufraeumen(a["name"])
                return
        except Exception:
            pass
        _app_lauf[wer] = "sparsames Update ging nicht – lade das ganze Paket …"
    tmp = tempfile.mkdtemp(prefix=f".{wer}-update-", dir=ort)
    try:
        # erst aufräumen, dann messen: ein halbes Update wegen voller Karte ist das Schlimmste (16.12.)
        frei = shutil.disk_usage(ort).free
        if frei < 500_000_000:
            f = nach_update_aufraeumen(a["name"], zwang=True)
            if f is not None:
                f.join(120)
            frei = shutil.disk_usage(ort).free
        if frei < 500_000_000:
            raise RuntimeError(f"Zu wenig Platz auf der Karte ({ort}): {frei / 1e6:.0f} MB frei, 500 MB nötig. "
                               f"Erst aufräumen (⋯ Mehr → Updates → Aufräumen) oder Musik/Stems auslagern.")
        _app_lauf.pop(wer + "/fehler", None)
        zp = os.path.join(tmp, "app.zip")
        ok = False
        for zweig in a["zweige"]:
            try:
                url = f"https://codeload.github.com/{a['repo']}/zip/refs/heads/{zweig}"
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ZynSimple-Zentrale"}), timeout=60) as r, open(zp, "wb") as f:
                    n = 0
                    while True:
                        b = r.read(256 * 1024)
                        if not b:
                            break
                        f.write(b)
                        n += len(b)
                        _app_lauf[wer] = f"wird geladen … {n / 1e6:.0f} MB"
                ok = True
                break
            except Exception:
                continue
        if not ok:
            raise RuntimeError("Kein Internet oder GitHub nicht erreichbar")
        _app_lauf[wer] = "wird ausgepackt …"
        with zipfile.ZipFile(zp) as zf:
            for name in zf.namelist():
                if name.startswith("/") or ".." in name.split("/"):
                    raise RuntimeError("Ungültige ZIP-Datei")
            zf.extractall(tmp)
        os.remove(zp)
        src = next((w for w, _, fs_ in os.walk(tmp) if "install.sh" in fs_ and a["datei"] in fs_), None)
        if not src:
            raise RuntimeError("In der ZIP fehlt install.sh")
        _app_lauf[wer] = "wird installiert …"
        _app_installieren(wer, src, tmp, protokoll)
        nach_update_aufraeumen(a["name"])
    except Exception as e:
        _app_lauf[wer + "/fehler"] = str(e)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        _app_lauf.pop(wer, None)


UPDATE_WARTEN_S = 3.0           # so lange wartet eine Anfrage höchstens auf die Update-Suche (ohne Internet hängt DNS)
UPDATE_WARTEN_FRISCH_S = 20.0   # … und so lange nach „Jetzt prüfen“
_update_suche = {"faden": None}
_update_suche_lock = threading.Lock()


def _updates_leer():
    return {"zynsimple": {"installiert": version(), "online": None, "neu": False}, "barden": {"online": None},
            "apps": {w: {"name": a["name"], "online": None} for w, a in APPS.items()}}


def _updates_suchen():  # hintergrund
    """Bei GitHub nachsehen (Netz!) und das Ergebnis merken. Läuft nie im Faden einer Anfrage: Ohne Internet wartet
    schon die Namensauflösung – die Zeitgrenze von urlopen gilt dafür nicht –, und die Seite „System & Updates“ der
    Zentrale stand so lange (im eigenen WLAN ohne Internet der Normalfall)."""
    s = einstellungen()
    repo, zweig, hinweise = update_kanal.repo_zweig(s)
    for h in hinweise:
        zs_protokoll(h)
    d = {"zynsimple": {"installiert": version(), "online": None, "kanal": f"github.com/{repo} · Zweig {zweig}"},
         "barden": {"online": None}}
    for z in dict.fromkeys((zweig, "main")):
        try:
            url = f"https://raw.githubusercontent.com/{repo}/{z}/VERSION?t={int(time.time())}"
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ZynSimple-Zentrale"}), timeout=8) as r:
                d["zynsimple"]["online"] = r.read(64).decode("utf-8", "replace").strip()
            break
        except Exception:
            continue
    on = d["zynsimple"]["online"]
    d["zynsimple"]["neu"] = bool(on and _ver(on) > _ver(version()))
    try:                                                # ging schon einmal schief (automatischer Rückfall) → nicht anbieten
        if d["zynsimple"]["neu"] and auftritt_dienst.rf().gesperrt(on):
            d["zynsimple"].update(neu=False, gesperrt=on)
    except Exception:
        pass
    d["internet"] = on is not None
    d["apps"] = {wer: {"name": a["name"], "online": _app_online(wer) if on is not None else None} for wer, a in APPS.items()}
    if on is not None and os.path.exists(BARDEN_BEFEHL):
        d["barden"]["online"] = _barden_online()
    _update.update(t=time.time(), daten=d)


def updates(frisch=False):
    if (not frisch and time.time() - _update["t"] < 600) or (os.path.exists(AUFTRITT) and _update["daten"]):
        return _apps_stand(_update["daten"])           # Auftritts-Modus: keine Update-Suche (nur das schon Bekannte)
    if os.path.exists(AUFTRITT):
        return _apps_stand(dict(_updates_leer(), auftritt=True))
    with _update_suche_lock:
        f = _update_suche["faden"]
        if f is None or not f.is_alive():              # höchstens eine Suche zugleich
            f = _update_suche["faden"] = threading.Thread(target=_updates_suchen, daemon=True, name="zentrale-updatesuche")
            f.start()
    f.join(UPDATE_WARTEN_FRISCH_S if frisch else UPDATE_WARTEN_S)
    if f.is_alive():                                    # hängt (kein Internet): letzter bekannter Stand, die Seite fragt nach
        d = dict(_update["daten"] or _updates_leer(), sucht=True, internet=False)
        return _apps_stand(d)
    return _apps_stand(_update["daten"] or _updates_leer())


AUFTRITT = os.environ.get("ZS_AUFTRITT", "/zynthian/zynthian-my-data/auftritt-modus")   # 🎤 wie zynsimple/auftritt.py DATEI


def _kein_auftritt():
    if os.path.exists(AUFTRITT):
        raise ValueError("Auftritts-Modus ist an – keine Updates. Ausschalten: am Zynthian in jedem Programm im Menü")


BEFEHLE = {"tekk": "/usr/local/bin/tekk-maschine", "bardhero": "/usr/local/bin/bard-hero"}


def app_entfernen(wer, systemctl=None):
    """Programm deinstallieren, das man nicht benutzt: Dienst, Befehl, Programm-Ordner und vorige Fassung weg. Die Daten
    (Projekte, Einstellungen, eigene Klänge, Aufnahmen) bleiben – „installieren“ holt es jederzeit zurück, alles ist wie vorher."""
    if wer not in APPS:
        raise ValueError("Dieses Programm lässt sich hier nicht entfernen")
    if _app_lauf.get(wer):
        raise ValueError("Gerade läuft ein Update – danach entfernen")
    a = APPS[wer]
    if not _app_version(wer):
        return f"{a['name']} ist nicht installiert"
    sc = systemctl or (lambda *x: subprocess.call(["systemctl"] + list(x), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60))
    lief = sc("is-active", "-q", a["dienst"]) == 0
    sc("stop", a["dienst"])
    sc("disable", a["dienst"])
    for p in ("/etc/systemd/system/" + a["dienst"], BEFEHLE.get(wer, "")):
        try:
            if p:
                os.remove(p)
        except OSError:
            pass
    sc("daemon-reload")
    for p in (a["app"], a["app"] + ".vorher"):
        shutil.rmtree(p, ignore_errors=True)
    if lief:                                            # lief es gerade, geht es zurück ins Mischpult
        sc("start", "--no-block", "zynthian.service")
    _update["t"] = 0
    return f"✓ {a['name']} entfernt – deine Daten bleiben; „installieren“ holt es zurück"


ZS_PROTOKOLL = os.environ.get("ZS_UPDATE_PROTOKOLL", os.path.join(ZS_DIR, "update.log"))             # dieselbe Datei wie zynsimple/updater.py (geht mit der Diagnose mit)
ZS_INSTALL_LOG = os.environ.get("ZS_UPDATE_INSTALL_LOG", os.path.join(ZS_DIR, "update-install.log"))     # Ausgabe von install.sh (auf der Karte, nicht in /tmp)
ZS_ZIP_MAX = 40 * 1024 * 1024
ZS_HAENGT_S = 600


def zs_protokoll(text):
    try:
        with open(ZS_PROTOKOLL, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + f"Zentrale: {text}\n")
    except OSError:
        pass


def _zs_fehler(text):
    _app_lauf["zynsimple/fehler"] = text
    zs_protokoll("Update abgebrochen: " + text)


def zynsimple_selbst_update(laden=None, starten=None):
    """ZynSimple-Update ganz aus der Zentrale – ohne aufs Mischpult angewiesen zu sein: Kanal bestimmen (update_kanal),
    ZIP laden und prüfen (unversehrt, keine „..“-Pfade, enthält install.sh, nie älter als die installierte Version), auf
    der Karte auspacken, install.sh losgelöst per systemd-run starten, SCHRITT-Zeilen als Fortschritt zeigen (hier und, wenn
    das Mischpult läuft, auch am Gerät). Jeder Abbruch steht mit Grund in der Zentrale und in update.log.
    laden/starten: in Tests ersetzbar."""
    import tempfile
    import zipfile
    _app_lauf.pop("zynsimple/fehler", None)
    ort = os.path.dirname(ZS_DIR.rstrip("/")) or "/"
    tmp = None
    try:
        repo, zweig, hinweise = update_kanal.repo_zweig(einstellungen())
        for h in hinweise:
            zs_protokoll(h)
        zs_protokoll(f"Update gestartet: github.com/{repo}, Zweig {zweig}, installiert {version()}")
        if os.path.exists(AUFTRITT):
            return _zs_fehler("Auftritts-Modus ist an – keine Updates")
        if merker.installation_laeuft():
            return _zs_fehler("Es läuft schon eine Installation")
        try:
            frei = shutil.disk_usage(ort).free
        except OSError:
            frei = 1 << 40
        if frei < 200_000_000:
            return _zs_fehler(f"Zu wenig Platz auf der Karte: {frei / 1e6:.0f} MB frei, 200 MB nötig")
        tmp = tempfile.mkdtemp(prefix=".zynsimple-update-", dir=ort)
        zp = os.path.join(tmp, "update.zip")
        _app_lauf["zynsimple"] = "wird geladen …"

        def _laden(url, ziel):
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ZynSimple-Zentrale"}), timeout=60) as r, \
                    open(ziel, "wb") as f:
                n = 0
                while True:
                    b = r.read(256 * 1024)
                    if not b:
                        break
                    n += len(b)
                    if n > ZS_ZIP_MAX:
                        raise RuntimeError("Download ist unerwartet groß")
                    f.write(b)
                    _app_lauf["zynsimple"] = f"wird geladen … {n / 1e6:.1f} MB"
        laden = laden or _laden
        ok, grund = False, ""
        for z in dict.fromkeys((zweig, "main")):
            try:
                laden(f"https://codeload.github.com/{repo}/zip/refs/heads/{z}", zp)
                ok = True
                if z != zweig:
                    zs_protokoll(f"Zweig {zweig} gibt es nicht – nehme {z}")
                break
            except Exception as e:
                grund = str(e)
        if not ok:
            return _zs_fehler(f"Download ging nicht ({grund or 'kein Internet?'}) – github.com/{repo}, Zweig {zweig}")
        _app_lauf["zynsimple"] = "wird geprüft und ausgepackt …"
        try:
            with zipfile.ZipFile(zp) as zf:
                if zf.testzip() is not None:
                    return _zs_fehler("Die geladene ZIP ist beschädigt – nochmal versuchen")
                for name in zf.namelist():
                    if name.startswith("/") or ".." in name.split("/"):
                        return _zs_fehler("Ungültige ZIP-Datei")
                zf.extractall(tmp)
        except zipfile.BadZipFile:
            return _zs_fehler("Das Geladene ist keine ZIP-Datei – nochmal versuchen")
        os.remove(zp)
        src = next((w for w, _, fs_ in os.walk(tmp) if "install.sh" in fs_ and os.path.isfile(os.path.join(w, "zynsimple", "__init__.py"))), None)
        if not src:
            return _zs_fehler("In der ZIP fehlt install.sh – ist das wirklich ZynSimple?")
        try:
            with open(os.path.join(src, "VERSION"), encoding="utf-8") as f:
                neu = f.read().strip()
        except OSError:
            return _zs_fehler("In der ZIP fehlt die Datei VERSION")
        if _ver(neu) < _ver(version()):
            return _zs_fehler(f"Die geladene Version {neu} ist älter als die installierte {version()} – wird nie von selbst eingespielt")
        zs_protokoll(f"Version {neu} geladen und geprüft – install.sh startet")
        _app_lauf["zynsimple"] = f"Version {neu} wird installiert …"
        (starten or _install_starten)(src, tmp)
        tmp = None                                       # räumt jetzt der losgelöste Auftrag weg
        _install_verfolgen(neu)
    except Exception as e:
        _zs_fehler(f"{type(e).__name__}: {e}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        _app_lauf.pop("zynsimple", None)


def _install_starten(src, tmp):
    """install.sh losgelöst (überlebt den Neustart der Zentrale, den es selbst auslöst)."""
    cmd = f"bash '{os.path.join(src, 'install.sh')}' > '{ZS_INSTALL_LOG}' 2>&1; rm -rf '{tmp}'"
    try:
        os.remove(ZS_INSTALL_LOG)
    except OSError:
        pass
    if shutil.which("systemd-run"):
        subprocess.Popen(["systemd-run", "--no-block", "--collect", "--quiet", "--unit", f"zynsimple-update-zentrale-{int(time.time())}",
                          "/bin/bash", "-c", cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen(["/bin/bash", "-c", cmd], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # am Gerät zeigen (läuft das Mischpult, zeigt es den Fortschritt aus demselben Protokoll); geht das nicht: egal
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{einstellungen().get('web_port', 8090)}/api/update_anzeigen",
                                     data=json.dumps({"log": ZS_INSTALL_LOG}).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=3).close()
    except Exception:
        pass


def _install_verfolgen(neu, schlaf=time.sleep, uhr=time.time):
    """SCHRITT-Zeilen als Fortschritt; „Fertig!“ = gut (danach startet install.sh auch die Zentrale neu)."""
    t0 = letzt = uhr()
    schritte = 0
    while True:
        schlaf(1)
        try:
            with open(ZS_INSTALL_LOG, encoding="utf-8", errors="replace") as f:
                zeilen = [z.strip() for z in f if z.strip()]
        except OSError:
            zeilen = []
        sch = [z for z in zeilen if z.startswith("SCHRITT ")]
        if len(sch) != schritte:
            schritte, letzt = len(sch), uhr()
            _app_lauf["zynsimple"] = f"Version {neu}: " + sch[-1][len("SCHRITT "):]
        if any(z.startswith("Fertig!") for z in zeilen):
            zs_protokoll(f"Version {neu} installiert")
            _app_lauf["zynsimple"] = f"Version {neu} ist installiert – startet neu …"
            return True
        if uhr() - letzt > ZS_HAENGT_S:
            _zs_fehler(f"Installation hing {ZS_HAENGT_S // 60} min ohne Fortschritt – nochmal versuchen")
            return False
        if uhr() - t0 > 5 and not merker.installation_laeuft() and zeilen and not any("Fertig!" in z for z in zeilen):
            schlaf(1)
            try:
                with open(ZS_INSTALL_LOG, encoding="utf-8", errors="replace") as f:
                    rest = f.read()
            except OSError:
                rest = ""
            if "Fertig!" in rest:
                continue
            ende = " · ".join(z for z in rest.strip().splitlines()[-2:])[-200:]
            _zs_fehler(f"install.sh endete ohne „Fertig!“: {ende or 'kein Protokoll'}")
            return False


def _zynsimple_update_los():
    """ZynSimple-Update anstoßen – die Zentrale macht es selbst (Hauptweg, braucht das Mischpult nicht)."""
    if _app_lauf.get("zynsimple"):
        return "Das ZynSimple-Update läuft schon"
    _app_lauf["zynsimple"] = "startet …"
    threading.Thread(target=zynsimple_selbst_update, name="zs-update", daemon=True).start()
    return "ZynSimple wird geladen und installiert – der Fortschritt steht hier (und am Zynthian)"


DT_WARTEN_S = 300


def _nach_dauertest_updaten(warten=DT_WARTEN_S, schlaf=time.sleep, uhr=time.time):
    """Erst warten, bis der Dauertest aufgeräumt hat – dann das Update anstoßen.
    (Mittendrin ging es früher schief: der Test beendete das Mischpult, das gerade das Update holte.)"""
    t0 = uhr()
    while uhr() - t0 < warten and merker.dauertest_zustand() != "aus":
        _app_lauf["zynsimple"] = "wartet, bis der Dauertest aufgeräumt hat …"
        schlaf(2)
    _app_lauf.pop("zynsimple", None)
    if merker.dauertest_zustand() != "aus":
        _zs_fehler("Der Dauertest ist noch nicht fertig – Update bitte gleich nochmal starten")
        return
    _zynsimple_update_los()


def update_starten(was):
    _kein_auftritt()
    if was == "zynsimple":
        dz = merker.dauertest_zustand()
        if dz == "laeuft":
            raise ValueError("Der Dauertest läuft – erst beenden (Stabilität → Dauertest beenden), dann updaten")
        if dz == "raeumt_auf":
            if _app_lauf.get("zynsimple"):
                return "Das Update wartet schon, bis der Dauertest aufgeräumt hat"
            _app_lauf.pop("zynsimple/fehler", None)
            _app_lauf["zynsimple"] = "wartet, bis der Dauertest aufgeräumt hat …"
            threading.Thread(target=_nach_dauertest_updaten, daemon=True).start()
            return "Das Update wartet, bis der Dauertest aufgeräumt hat – dann geht es von selbst los"
        if merker.installation_laeuft():
            return "Gerade läuft schon eine Installation – der Fortschritt steht am Zynthian"
        return _zynsimple_update_los()
    if was in APPS or was in ("barden", "alle"):
        dz = merker.dauertest_zustand()
        if dz == "laeuft":
            raise ValueError("Der Dauertest läuft – erst beenden (Stabilität → Dauertest beenden), dann updaten")
        if dz == "raeumt_auf":
            if _app_lauf.get("dt-warten"):
                return "Das Update wartet schon, bis der Dauertest aufgeräumt hat"
            _app_lauf["dt-warten"] = "wartet, bis der Dauertest aufgeräumt hat …"
            if was in APPS or was == "barden":
                _app_lauf[was] = "wartet, bis der Dauertest aufgeräumt hat …"

            def spaeter():
                t0 = time.time()
                while time.time() - t0 < DT_WARTEN_S and merker.dauertest_zustand() != "aus":
                    time.sleep(2)
                _app_lauf.pop("dt-warten", None)
                _app_lauf.pop(was, None)
                try:
                    update_starten(was)
                except Exception as e:
                    _app_lauf[was + "/fehler"] = str(e)
            threading.Thread(target=spaeter, daemon=True).start()
            return "Das Update wartet, bis der Dauertest aufgeräumt hat – dann geht es von selbst los"
    if was in APPS:
        if not os.path.isdir(os.path.dirname(APPS[was]["app"])):
            raise ValueError(f"{APPS[was]['name']} läuft nur auf dem Zynthian")
        if _app_lauf.get(was):
            return "Das läuft schon"
        _app_lauf[was] = "wird geladen …"
        threading.Thread(target=app_update, args=(was,), daemon=True).start()
        return f"{APPS[was]['name']} wird geladen und installiert – läuft sie gerade, startet sie danach neu"
    if was == "barden":
        if not os.path.exists(BARDEN_BEFEHL):
            raise ValueError("Barden Beats ist nicht installiert")
        if _app_lauf.get("barden"):
            return "Das läuft schon"
        _app_lauf["barden"] = "wird geladen …"
        threading.Thread(target=barden_lauf, args=("update",), daemon=True).start()
        return "Barden Beats wird aktualisiert – der Fortschritt steht hier"
    if was == "alle":
        if any(v for k, v in _app_lauf.items() if "/" not in k):
            return "Es läuft schon ein Update"
        liste = updates().get("offen", [])
        if not liste:
            return "Alles ist aktuell"
        _app_lauf["alle"] = f"1 von {len(liste)}"
        threading.Thread(target=alle_aktualisieren, args=(liste,), daemon=True).start()
        namen = [APPS[w]["name"] if w in APPS else {"barden": "Barden Beats", "zynsimple": "ZynSimple"}[w] for w in liste]
        return "Wird der Reihe nach aktualisiert: " + ", ".join(namen)
    if was == "zynthian":
        _befehl("update-zynthian")
        return "Der Zynthian wechselt ins Mischpult und startet das System-Update"
    raise ValueError("Unbekannt")


def zurueck_starten(was):
    """Vorige Version wieder einspielen (Tekk-Maschine, Bard Hero, Barden Beats)."""
    _kein_auftritt()
    if _app_lauf.get(was):
        return "Da läuft gerade etwas"
    if was in APPS:
        v = _app_vorher(was)
        if not v:
            raise ValueError(f"Von {APPS[was]['name']} gibt es keine gesicherte vorige Version")
        _app_lauf[was] = "vorige Version wird eingespielt …"
        threading.Thread(target=app_zurueck, args=(was,), daemon=True).start()
        return f"{APPS[was]['name']}: Version {v} wird wieder eingespielt"
    if was == "barden":
        if not glob.glob(os.path.join(BARDEN, "seite.alt-*")):
            raise ValueError("Von Barden Beats gibt es keine gesicherte vorige Version")
        _app_lauf["barden"] = "vorige Version wird eingespielt …"
        threading.Thread(target=barden_lauf, args=("zurueck",), daemon=True).start()
        return "Barden Beats: die vorige Version wird wieder eingespielt"
    raise ValueError("Unbekannt")


# ---------------------------------------------------------------------------------------------
# Aufnahmen (Mitschnitte des Mischpults und DJ-Sets)
# ---------------------------------------------------------------------------------------------
AUFNAHME_ORTE = [("Mitschnitte", speicher.AUFNAHMEN), ("DJ-Sets", os.path.join(DATEN, "DJ-Sets"))]


def _aufnahme_erlaubt(pfad):
    p = os.path.realpath(pfad or "")
    return any(p.startswith(os.path.realpath(w) + os.sep) for _, w in AUFNAHME_ORTE) and os.path.isfile(p)


def aufnahmen():
    out = []
    for name, wurzel in AUFNAHME_ORTE:
        for root, dirs, files in os.walk(wurzel):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for f in files:
                if f.startswith(".") or os.path.splitext(f)[1].lower() not in speicher.AUDIO | {".wav"}:
                    continue
                p = os.path.join(root, f)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                out.append({"name": f, "ort": name, "pfad": p, "bytes": st.st_size, "t": int(st.st_mtime)})
    out.sort(key=lambda x: -x["t"])
    return out


def aufnahmen_loeschen(pfade):
    n = frei = 0
    for p in pfade:
        if _aufnahme_erlaubt(p):
            frei += os.path.getsize(p)
            os.remove(p)
            n += 1
    return {"text": f"🗑 {n} Aufnahme(n) gelöscht · {speicher.groesse(frei)} frei geworden"}


# ---------------------------------------------------------------------------------------------
# Diagnose
# ---------------------------------------------------------------------------------------------
DIAG_KONF = "/zynthian/zynthian-my-data/zynsimple/diagnose.json"
DIAG_SKRIPT = os.path.join(HIER, "diagnose-hochladen.py")


def diagnose_upload_stand():
    try:
        with open(DIAG_KONF, encoding="utf-8") as f:
            k = json.load(f)
        return {"an": bool(k.get("token")), "repo": k.get("repo", "")}
    except Exception:
        return {"an": False, "repo": ""}


def diag_konf_schreiben(repo, token):
    """Schlüssel fürs Hochladen speichern: atomar und immer nur für root lesbar (0600) – auch wenn eine ältere Datei
    lockerere Rechte hatte. Ohne os.umask(): das gälte für den ganzen Prozess, also auch für die anderen Fäden."""
    os.makedirs(os.path.dirname(DIAG_KONF), exist_ok=True)
    sicher.json_schreiben(DIAG_KONF, {"repo": repo, "token": token}, rechte=0o600, sichern=False)


def diagnose_upload(d):
    """Automatisches Hochladen der Berichte (ZynSimple, DJ-Pult, Tekk-Maschine) in ein privates GitHub-Repository einrichten / testen / ausschalten."""
    was = d.get("was", "")
    if was == "aus":
        try:
            os.remove(DIAG_KONF)
        except OSError:
            pass
        return "Hochladen ausgeschaltet"
    if was == "einrichten":
        repo = re.sub(r"^https?://github\.com/", "", str(d.get("repo", "")).strip()).strip("/")
        repo = re.sub(r"\.git$", "", repo)
        token = str(d.get("token", "")).strip()
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
            raise ValueError("Repository bitte als name/repository angeben, z. B. gansklebrig/tekkdiagnose")
        if not re.fullmatch(r"(github_pat_|ghp_)\w{20,}", token):
            raise ValueError("Das sieht nicht wie ein GitHub-Schlüssel aus (beginnt mit github_pat_)")
        diag_konf_schreiben(repo, token)
    elif not diagnose_upload_stand()["an"]:
        raise ValueError("Erst einrichten (Repository und Schlüssel)")
    r = subprocess.run([sys.executable, DIAG_SKRIPT, "--test" if was in ("einrichten", "test") else "--jetzt"], capture_output=True, text=True, timeout=120)
    return ((r.stdout or r.stderr or "").strip().splitlines()[-1:] or ["fertig"])[0]


PACK_KONF = "/zynthian/zynthian-my-data/zynsimple/klaenge.json"
PACK_REPO = "gansklebrig/tekk-soundpacks"       # ab Werk eingetragen – nur der Schlüssel muss noch am Gerät dazu (der darf nie ins Repository)
PACK_SKRIPT = "/zynthian/zynthian-my-data/tekk-maschine/pack.py"
PACK_DATEN = "/zynthian/zynthian-my-data/tekkmaschine"


def klangpack_stand():
    """Klang-Pack der Tekk-Maschine: eigene gekaufte Klänge, die sie sich aus einem privaten Repository holt."""
    s = {"gesamt": 0, "fertig": 0, "eingerichtet": False, "laeuft": False, "text": "", "fehler": "", "da": os.path.exists(PACK_SKRIPT), "repo": PACK_REPO}
    try:
        with open(PACK_KONF, encoding="utf-8") as f:
            s["repo"] = json.load(f).get("repo", "") or PACK_REPO
    except Exception:
        pass
    if s["da"]:
        try:
            r = subprocess.run([sys.executable, PACK_SKRIPT, "--stand"], capture_output=True, text=True, timeout=20, env=dict(os.environ, TM_DATEN=PACK_DATEN))
            s.update(json.loads(r.stdout.strip().splitlines()[-1]))
        except Exception:
            pass
    return s


def _pack(*args, eingabe=None, zeit=60):
    """Das Pack-Werkzeug der Tekk-Maschine aufrufen. → (ok, letzte Zeile)"""
    r = subprocess.run([sys.executable, PACK_SKRIPT, *args], capture_output=True, text=True, timeout=zeit, input=eingabe, env=dict(os.environ, TM_DATEN=PACK_DATEN))
    return r.returncode == 0, ((r.stdout or r.stderr or "").strip().splitlines()[-1:] or [""])[0]


def klangpack_ordner(d):
    """Ohne GitHub: der Browser liest den Pack-Ordner am Rechner und schickt nur, was das Gerät braucht (im eigenen WLAN)."""
    was = d.get("was", "")
    if not os.path.exists(PACK_SKRIPT):
        raise ValueError("Die Tekk-Maschine ist nicht installiert")
    if "--plan" not in _lesen(PACK_SKRIPT):
        raise ValueError("Die Tekk-Maschine ist zu alt dafür – bitte erst aktualisieren (ab Version 0.38)")
    if was == "plan":                                           # was fehlt? (Datei und Bytes je Klang)
        ok, zeile = _pack("--plan")
        return json.loads(zeile)
    if was == "einlesen":                                       # die hochgeladenen Stücke prüfen und zuschneiden
        ok, zeile = _pack("--einlesen", zeit=600)
        return {"ok": ok, "text": zeile}
    if was == "liste":                                          # zum Vermessen: welche Dateien braucht das Gerät ganz?
        dateien = [{"pfad": str(x.get("pfad", ""))[:400], "bytes": int(x.get("bytes", 0))} for x in (d.get("dateien") or [])[:20000]]
        frei = shutil.disk_usage(PACK_DATEN).free
        ok, zeile = _pack("--liste", eingabe=json.dumps(dateien))
        if not ok:
            raise ValueError(zeile or "Die Liste konnte nicht gelesen werden")
        j = json.loads(zeile)
        groesste = max([x["bytes"] for x in dateien] or [0])
        if frei < 3 * groesste + 300 * 1024 * 1024:
            raise ValueError("Zu wenig Platz auf dem Zynthian für das Vermessen – erst unter „Speicher“ etwas löschen")
        subprocess.Popen([sys.executable, PACK_SKRIPT, "--vermessen"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         env=dict(os.environ, TM_DATEN=PACK_DATEN), start_new_session=True)
        return j
    raise ValueError("unbekannt")


def klangpack_ziel(q):
    """Wohin gehört, was der Browser gerade hochlädt? ?name=<Klang> (ein Stück) oder ?nr=<Nummer> (ganze Datei zum Vermessen)"""
    eingang = os.path.join(PACK_DATEN, "samples", "pack", "eingang")
    if q.get("nr"):
        nr = int(q["nr"][0])
        if not os.path.exists(os.path.join(eingang, "liste.json")) or not 0 <= nr < 100000:
            raise ValueError("Erst den Ordner wählen")
        return os.path.join(eingang, f"{nr}.wav"), 600 * 1024 * 1024
    ok, pfad = _pack("--stueck", q.get("name", [""])[0])
    if not pfad or os.path.dirname(pfad) != eingang:
        raise ValueError("Diesen Klang kennt das Rezept nicht")
    return pfad, 64 * 1024 * 1024


def klangpack(d):
    was = d.get("was", "")
    if was in ("plan", "einlesen", "liste"):
        return klangpack_ordner(d)
    if not os.path.exists(PACK_SKRIPT):
        raise ValueError("Die Tekk-Maschine ist nicht installiert oder zu alt (ab Version 0.27)")
    if was == "aus":
        try:
            os.remove(PACK_KONF)
        except OSError:
            pass
        return "Schlüssel entfernt – die schon geholten Klänge bleiben"
    if was == "einrichten":
        repo = re.sub(r"^https?://github\.com/", "", str(d.get("repo", "") or PACK_REPO).strip()).strip("/")
        repo = re.sub(r"\.git$", "", repo)
        token = str(d.get("token", "")).strip()
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
            raise ValueError("Repository bitte als name/repository angeben, z. B. gansklebrig/tekk-soundpacks")
        if not re.fullmatch(r"(github_pat_|ghp_)\w{20,}", token):
            raise ValueError("Das sieht nicht wie ein GitHub-Schlüssel aus (beginnt mit github_pat_)")
        os.makedirs(os.path.dirname(PACK_KONF), exist_ok=True)
        alt = os.umask(0o077)
        try:
            with open(PACK_KONF, "w", encoding="utf-8") as f:
                json.dump({"repo": repo, "token": token}, f)
        finally:
            os.umask(alt)
    umg = dict(os.environ, TM_DATEN=PACK_DATEN)
    r = subprocess.run([sys.executable, PACK_SKRIPT, "--pruefen"], capture_output=True, text=True, timeout=90, env=umg)
    text = ((r.stdout or r.stderr or "").strip().splitlines()[-1:] or ["?"])[0]
    if r.returncode != 0:
        raise ValueError(text)
    if was in ("einrichten", "holen"):                         # im Hintergrund holen; den Fortschritt zeigt die Seite
        subprocess.Popen([sys.executable, PACK_SKRIPT, "--holen"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=umg, start_new_session=True)
        return text + " – wird jetzt geholt"
    return text


def _aus(cmd, zeit=6):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=zeit).stdout.strip()
    except Exception:
        return ""


def _ende(pfad, zeilen):
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            return "".join(f.readlines()[-zeilen:]).rstrip() or "(leer)"
    except OSError:
        return "(nicht vorhanden)"


def bericht_senden(notiz=""):
    """Knopf „Fehlerbericht jetzt senden“: alles Nützliche in eine Datei im Diagnose-Ordner schreiben und hochladen.
    Ohne Internet bleibt sie dort liegen – die Wache lädt sie bei der nächsten Verbindung von selbst hoch."""
    if not diagnose_upload_stand()["an"]:
        raise ValueError("Erst einrichten: Repository und Schlüssel eintragen (gleich hier darüber)")
    tekk = "/zynthian/zynthian-my-data/tekkmaschine"
    teile = [f"Fehlerbericht von Hand · {time.strftime('%Y-%m-%d %H:%M:%S')}", f"ZynSimple {version()} · läuft gerade: {modus()}",
             "Programme: " + " · ".join(f"{a['name']} {_app_version(w) or '–'}" for w, a in APPS.items()), "",
             "--- Was ist passiert? ---", str(notiz).strip()[:4000] or "(keine Angabe)", "",
             "--- Gerät ---", "Last: " + _lesen("/proc/loadavg").strip(), _aus(["free", "-m"]), _aus(["df", "-h", "/", "/tmp", "/zynthian/zynthian-my-data"]),
             "Drosselung: " + _aus(["vcgencmd", "get_throttled"]) + " · Temperatur: " + _aus(["vcgencmd", "measure_temp"]),
             "Dienste: " + " · ".join(f"{d}={_aus(['systemctl', 'is-active', d]) or '?'}" for d in ("jack2", "zynthian", "zynsimple-dj", "imres-buehne", "bard-hero", "tekk-maschine")), "",
             "--- Tekk-Maschine: ton.log ---", _ende(os.path.join(tekk, "ton.log"), 80), "",
             "--- Tekk-Maschine: haenger.log ---", _ende(os.path.join(tekk, "haenger.log"), 60), "",
             "--- Tekk-Maschine: letztes Update ---", _ende(os.path.join(tekk, "updates", "update.log"), 25), _ende("/zynthian/zynthian-my-data/.tekk-update.log", 25), "",
             "--- Wache ---", "\n".join(_lesen(WACHE_LOG).splitlines()[-60:]), "",
             "--- Netz und eigenes WLAN ---", _netz_bericht(), "",
             "--- Zentrale (Journal des Dienstes) ---", _aus(["journalctl", "-u", "zynsimple-zentrale", "-n", "60", "--no-pager", "-o", "short-precise"]), "",
             "--- JACK ---", _aus(["journalctl", "-u", "jack2", "-n", "40", "--no-pager", "-o", "short-precise"]), "",
             "--- Fehler im System-Protokoll (letzte Stunde) ---", _aus(["journalctl", "-p", "3", "--since", "-1h", "-n", "60", "--no-pager", "-o", "short-precise"], 10), "",
             "--- Kern-Meldungen ---", "\n".join(_aus(["dmesg", "--ctime"]).splitlines()[-60:])]
    os.makedirs(DIAG, exist_ok=True)
    name = f"bericht-{time.strftime('%Y-%m-%d_%H-%M-%S')}.txt"
    with open(os.path.join(DIAG, name), "w", encoding="utf-8") as f:
        f.write("\n".join(teile)[-600000:])
    # wartende Berichte der Tekk-Maschine gleich mitnehmen (sie lädt sonst nur hoch, solange sie selbst läuft)
    offen = os.path.join(tekk, "berichte", "offen")
    try:
        for n in sorted(os.listdir(offen))[-15:]:
            if n.endswith(".txt"):
                shutil.move(os.path.join(offen, n), os.path.join(DIAG, "tekk-" + n))
    except OSError:
        pass
    r = subprocess.run([sys.executable, DIAG_SKRIPT, "--jetzt"], capture_output=True, text=True, timeout=180)
    aus = (r.stdout or r.stderr or "").strip().splitlines()
    if any(z_.startswith("hochgeladen: " + name) for z_ in aus):
        return f"Bericht gesendet ({name})"
    return f"Bericht gespeichert ({name}) – geht bei der nächsten Internet-Verbindung raus" + (f" · {aus[-1][:80]}" if aus else "")


_alles = {"laeuft": "", "ergebnis": "", "fehler": False, "gezaehlt": 0.0, "dateien": 0, "bytes": 0}


def _netz_bericht():
    """Für den Fehlerbericht: Selbstdiagnose des eigenen WLANs im Klartext, dazu was NetworkManager, Adressen, Firewall und
    der Adress-Verteiler sagen und das Ende des Protokolls (11.70 – am 13.12.2026 fehlte dazu jede Angabe im Bericht)."""
    def aus(cmd, zeit=5):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=zeit, stdin=subprocess.DEVNULL)
            return ((r.stdout or "") + (r.stderr or "")).strip()
        except Exception as e:
            return f"({cmd[0]}: {e})"
    teile = []
    try:
        st = wlan_ap.stand_lesen()
        teile.append(wlan_ap.diagnose_text(st))
        g = st.get("geraet") or "wlan0"
        pa = wlan_ap.pacht(g)
        teile.append(f"DHCP-Vergaben ({g}): " + ("Datei fehlt" if pa is None else (", ".join(pa) or "keine")))
    except Exception as e:
        teile.append(f"Selbstdiagnose ging nicht: {e!r}")
    teile.append("Geräte (nmcli): " + aus(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "dev", "status"]).replace("\n", " | "))
    teile.append("Adressen: " + aus(["ip", "-4", "-o", "addr", "show"]).replace("\n", " | "))
    teile.append("Lauscht: " + " | ".join(z for z in aus(["ss", "-ltnH"]).splitlines() if any(f":{p_} " in z for p_ in (80, 8090, 8091, 8790, 8085)))[:900])
    teile.append("Firewall (nft, gekürzt):\n" + "\n".join(aus(["nft", "list", "ruleset"]).splitlines()[:60]))
    teile.append("eigenes-wlan.log (Ende):\n" + "\n".join(_lesen(wlan_ap.LOG).splitlines()[-40:]))
    pw = ""
    try:
        pw = wlan_ap.lesen()["passwort"]
    except Exception:
        pass
    text = "\n".join(teile)
    return text.replace(pw, "•••") if pw else text


def alles_stand():
    """Wie viel liegt gespeichert auf dem Gerät – und läuft gerade ein „Alles senden“? (zählen höchstens alle 20 s)"""
    if time.time() - _alles["gezaehlt"] > 20 and not _alles["laeuft"]:
        _alles["gezaehlt"] = time.time()
        try:
            r = subprocess.run([sys.executable, DIAG_SKRIPT, "--alles-zaehlen"], capture_output=True, text=True, timeout=20)
            d = json.loads(r.stdout.strip().splitlines()[-1])
            _alles["dateien"], _alles["bytes"] = int(d["dateien"]), int(d["bytes"])
        except Exception:
            pass
    return {k: _alles[k] for k in ("laeuft", "ergebnis", "fehler", "dateien", "bytes")}


def alles_senden():
    """Knopf „Alle gespeicherten Meldungen senden“: sämtliche Protokolle und Berichte aller Programme – auch alte aus der
    Zeit vor der Einrichtung und schon gesendete – gebündelt ins Diagnose-Repository. Läuft im Hintergrund."""
    if not diagnose_upload_stand()["an"]:
        raise ValueError("Erst einrichten: Repository und Schlüssel eintragen (gleich hier darunter)")
    if _alles["laeuft"]:
        return "Läuft schon: " + _alles["laeuft"]
    _alles.update(laeuft="wird gesammelt …", ergebnis="", fehler=False)

    def lauf():
        letzte, code = "", 1
        try:
            p = subprocess.Popen([sys.executable, DIAG_SKRIPT, "--alles"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for zeile in p.stdout:
                zeile = zeile.strip()
                if not zeile:
                    continue
                letzte = zeile
                if zeile.startswith("SCHRITT "):
                    _alles["laeuft"] = "Teil " + zeile[8:].split(" ", 1)[0] + " gesendet …"
            code = p.wait()
        except Exception as e:
            letzte = f"Senden geht nicht: {e}"
        _alles.update(laeuft="", ergebnis=letzte[:300] or "fertig", fehler=code != 0, gezaehlt=0.0)

    threading.Thread(target=lauf, daemon=True).start()
    return "Alle gespeicherten Meldungen werden gesendet …"


def diagnose():
    out = []
    for p in sorted(glob.glob(os.path.join(DIAG, "*.txt")), key=os.path.getmtime, reverse=True)[:40]:
        out.append({"name": os.path.basename(p), "t": int(os.path.getmtime(p)), "groesse": os.path.getsize(p)})
    return {"dateien": out, "wache": "\n".join(_lesen(WACHE_LOG).splitlines()[-60:]), "upload": diagnose_upload_stand(), "alles": alles_stand(), "klangpack": klangpack_stand()}


# ---------------------------------------------------------------------------------------------
# Webserver
# ---------------------------------------------------------------------------------------------
TYPEN = {".mp3": "audio/mpeg", ".flac": "audio/flac", ".wav": "audio/wav", ".ogg": "audio/ogg", ".opus": "audio/ogg",
         ".m4a": "audio/mp4", ".mp4": "audio/mp4", ".aac": "audio/aac", ".aif": "audio/aiff", ".aiff": "audio/aiff",
         ".txt": "text/plain; charset=utf-8", ".html": "text/html; charset=utf-8", ".svg": "image/svg+xml",
         ".json": "application/json", ".webmanifest": "application/manifest+json", ".js": "text/javascript; charset=utf-8"}

STARTER = {
    "windows": ("Zynthian-Zentrale.bat", "@echo off\r\nrem Zynthian-Zentrale als eigenes Fenster öffnen\r\n"
                "start \"\" msedge --app=http://{h}:{p}/ 2>nul || start \"\" chrome --app=http://{h}:{p}/ "
                "2>nul || start http://{h}:{p}/\r\n"),
    "mac": ("Zynthian-Zentrale.command", "#!/bin/sh\nopen -na 'Google Chrome' --args --app=http://{h}:{p}/ 2>/dev/null "
            "|| open http://{h}:{p}/\n"),
    # Stems am PC: einmaliger Einrichter. Er legt den festen Starter nach %LOCALAPPDATA%\ZynStems (dj/pc/starten.cmd),
    # Verknüpfungen auf Desktop und Startmenü und den Knopf für die Zentrale (zynstems://) an, startet das Programm,
    # räumt frühere Kopien im Download-Ordner weg und löscht sich zum Schluss selbst – es bleibt kein Restmüll liegen.
    "stems": ("Zynthian-Stems.bat", "@echo off\r\ntitle Zynthian-Stems einrichten\r\nset \"ZS=%LOCALAPPDATA%\\ZynStems\"\r\n"
              "set \"ADR={h}:{p}\"\r\nif not exist \"%ZS%\" mkdir \"%ZS%\"\r\ncd /d \"%ZS%\"\r\n"
              "curl -fsS -m 20 -o starten.cmd.neu \"http://%ADR%/pc/starten.cmd\" && move /y starten.cmd.neu starten.cmd >nul\r\n"
              "if not exist starten.cmd (\r\n  echo Der Zynthian ist unter %ADR% nicht erreichbar. Bitte einschalten und noch einmal starten.\r\n"
              "  pause\r\n  exit /b 1\r\n)\r\n>adresse.txt echo %ADR%\r\n"
              "call starten.cmd einrichten \"%~f0\"\r\n"
              "if exist umgebung.ok (start \"\" /min \"%ZS%\\starten.cmd\") else start \"\" \"%ZS%\\starten.cmd\"\r\n"
              "(goto) 2>nul & del \"%~f0\"\r\n"),
    "linux": ("zynthian-zentrale.desktop", "[Desktop Entry]\nType=Application\nName=Zynthian-Zentrale\n"
              "Exec=sh -c 'chromium --app=http://{h}:{p}/ || google-chrome --app=http://{h}:{p}/ || xdg-open http://{h}:{p}/'\n"
              "Icon=audio-x-generic\n"),
}


class Handler(BaseHTTPRequestHandler):
    server_version = "Zynthian-Zentrale"
    protocol_version = "HTTP/1.1"
    # Zeitgrenze je Verbindung (Lesen/Senden ohne Fortschritt): Bricht ein Handy mitten im Hochladen weg (WLAN verlassen,
    # Bildschirm aus), endete die Verbindung bisher nie – der Faden hing für immer im Lesen, die halbe Datei (.teil) blieb
    # liegen. Lange Arbeiten des Zynthian selbst betrifft das nicht (die Uhr läuft nur, während auf das Netz gewartet wird).
    timeout = 180
    AUSSEN = False                  # True = Eingang für draußen (Tailscale Funnel), siehe AussenHandler

    def ich(self):
        return {"aussen": False}

    def log_message(self, *a):
        pass

    def antwort(self, code, daten, typ="application/json; charset=utf-8", kopf=None):
        roh = daten if isinstance(daten, bytes) else (daten.encode() if isinstance(daten, str) else
                                                      json.dumps(daten, ensure_ascii=False).encode())
        self.send_response(code)
        self.send_header("Content-Type", typ)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(roh)))
        for k, v in (kopf or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(roh)

    def erlaubt(self):
        pin = str(einstellungen().get("pin") or "")
        if not pin or self.client_address[0] in ("127.0.0.1", "::1"):
            return True
        q = parse_qs(urlparse(self.path).query)
        soll = pin.encode()                     # Vergleich in fester Zeit (verrät nicht, wie viele Zeichen stimmen)
        kopf = hmac.compare_digest(str(self.headers.get("X-Zynsimple-Pin", "")).encode(), soll)
        adresse = hmac.compare_digest(str(q.get("pin", [""])[0]).encode(), soll)
        return kopf or adresse

    def daten(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 2_000_000:
            raise ValueError("zu groß")
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def datei_senden(self, pfad, typ=None):
        """Datei mit Range-Unterstützung (zum Anhören und Springen im Browser)."""
        if not os.path.isfile(pfad):                   # Ordner (z. B. leerer Name): sonst gingen Kopfzeilen mit der
            raise FileNotFoundError(pfad)              # „Größe“ des Ordners raus und danach eine zweite, kaputte Antwort
        groesse = os.path.getsize(pfad)
        typ = typ or TYPEN.get(os.path.splitext(pfad)[1].lower(), "application/octet-stream")
        von, bis = 0, groesse - 1
        m = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if m and groesse:
            if m.group(1):
                von = int(m.group(1))
                bis = int(m.group(2)) if m.group(2) else groesse - 1
            elif m.group(2):
                von = max(0, groesse - int(m.group(2)))
            bis = min(bis, groesse - 1)
            if von > bis:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{groesse}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {von}-{bis}/{groesse}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", typ)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(bis - von + 1))
        q = parse_qs(urlparse(self.path).query)
        if q.get("download"):
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(os.path.basename(pfad)))
        self.end_headers()
        if self.command == "HEAD":
            return
        if bis - von + 1 > 4 * 1024 * 1024:            # große Datei (Titel für den PC …): Live-Programme haben Vorrang
            schonend.faden_schonen()
        with open(pfad, "rb") as f:
            rest = bis - von + 1
            try:
                # ohne Umweg über Python: der Kernel schickt die Datei direkt ins Netz (schneller, kaum Rechenzeit –
                # wichtig, wenn ein PC Titel zum Analysieren holt, auch während des Dauertests)
                self.wfile.flush()
                self.connection.sendfile(f, von, rest)
                schonend.nach_senden(f, von, rest)
                return
            except (BrokenPipeError, ConnectionResetError):
                return
            except (AttributeError, OSError, ValueError):
                pass                                    # (z. B. verschlüsselte Verbindung) → wie bisher stückweise
            f.seek(von)
            while rest > 0:
                stueck = f.read(min(256 * 1024, rest))
                if not stueck:
                    break
                try:
                    self.wfile.write(stueck)
                except (BrokenPipeError, ConnectionResetError):
                    return
                rest -= len(stueck)

    def seite(self, name):
        with open(os.path.join(WWW, name), "rb") as f:
            inhalt = f.read()
        self.antwort(200, inhalt, TYPEN.get(os.path.splitext(name)[1], "text/html; charset=utf-8"))

    def do_HEAD(self):
        self.do_GET()

    def do_OPTIONS(self):
        """Vorab-Anfrage des Browsers (CORS, „Private Network Access“) – nur /api/ping ist für fremde Seiten offen."""
        if urlparse(self.path).path == "/api/ping":
            return self.antwort(204, b"", "text/plain", dict(CORS, **{"Access-Control-Allow-Private-Network": "true",
                                                                       "Access-Control-Max-Age": "600"}))
        return self.antwort(405, b"", "text/plain")

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        p = u.path
        try:
            wlan_ap.anfrage_merken(self.client_address[0], p)   # 📡 kommt das Handy im eigenen WLAN an? (Selbstdiagnose)
        except Exception:
            pass
        try:
            if p in ("/", "/index.html"):
                return self.seite("zentrale.html")
            if p == "/speicher":
                with open(os.path.join(WWW, "speicher.html"), "rb") as f:
                    return self.antwort(200, f.read(), "text/html; charset=utf-8")
            if p in ("/manifest.webmanifest", "/zentrale-icon.svg", "/qr.js"):
                return self.seite(p.lstrip("/"))
            if p == "/sw.js":                       # Service Worker: Zentrale startet am Handy auch ohne Verbindung
                with open(os.path.join(WWW, "sw.js"), "rb") as f:
                    return self.antwort(200, f.read(), "text/javascript; charset=utf-8",
                                        {"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"})
            if p == "/api/ping":                    # „Bist du ein Zynthian?“ – für die Suche am Handy, ohne PIN, mit CORS
                return self.antwort(200, ping(self.server.server_port), kopf=CORS)
            if p == "/fern/ich":
                return self.antwort(200, self.ich())
            if p in ("/pc/zynstems.py", "/pc/lauf.cmd", "/pc/stemdatei.py", "/pc/starten.cmd", "/pc/link.ps1"):          # das Programm „Stems am PC“ (nichts Geheimes, darum ohne PIN)
                with open(os.path.join(stems_pc.PC_ORDNER, p.split("/")[-1]), "rb") as f:
                    return self.antwort(200, f.read(), "application/octet-stream")
            if p.startswith("/starter/"):
                art = p.split("/")[-1]
                if art not in STARTER:
                    return self.antwort(404, {"fehler": "?"})
                name, text = STARTER[art]
                h = (self.headers.get("Host") or "zynthian.local").split(":")[0]
                return self.antwort(200, text.format(h=h, p=self.server.server_port).encode(), "application/octet-stream",
                                    {"Content-Disposition": f'attachment; filename="{name}"'})
            if not self.erlaubt():
                return self.antwort(401, {"fehler": "pin"})
            if p == "/api/status":
                return self.antwort(200, status())
            if p == "/api/stems":
                return self.antwort(200, stems_stand())
            if p == "/api/bandcamp/playlist":
                return self.antwort(200, bc.playlist_titel(q.get("id", [""])[0], _bibliothek_alben()))
            if p == "/api/bandcamp":
                return self.antwort(200, bandcamp_stand(q.get("sammlung", [""])[0] == "1"))
            if p == "/api/stems/pc/naechster":
                return self.antwort(200, stems_pc.naechster(q.get("wer", [""])[0], q.get("nur_melden", [""])[0] == "1",
                                                            q.get("starter", [""])[0]))
            if p == "/api/stems/pc/quelle":
                return self.datei_senden(stems_pc.quelle(q.get("auftrag", [""])[0]))
            if p == "/api/stems/pc/liste":                          # Stems am PC sichern: was hat der Zynthian?
                return self.antwort(200, {"stems": stems_pc.stem_liste()})
            if p == "/api/stems/pc/datei":
                return self.datei_senden(stems_pc.stem_pfad(q.get("name", [""])[0]))
            if p == "/api/bluetooth":
                return self.antwort(200, bluetooth_stand())
            if p == "/api/midi":
                return self.antwort(200, midi_stand())
            if p == "/api/midiweg":
                return self.antwort(200, midiweg_stand())
            if p == "/api/probe":
                return self.antwort(200, probe_stand(q.get("name", [""])[0]))
            if p == "/api/probe/text":                    # der ganze Bericht als Text – am Handy ansehen und sichern
                name, text = probe_text(q.get("name", [""])[0])
                return self.antwort(200 if text else 404, text or "Diesen Bericht gibt es nicht (mehr).",
                                    "text/plain; charset=utf-8",
                                    {"Content-Disposition": f'inline; filename="{name or "probe"}.txt"'})
            if p == "/api/wlan":
                return self.antwort(200, wlan_stand(q.get("suchen", [""])[0] == "1"))
            if p == "/api/eigenes-wlan":
                return self.antwort(200, eigenes_wlan_stand(self.server.server_port))
            if p == "/api/update/handy":
                if not hu.lokal(self.client_address[0]):
                    return self.antwort(403, {"fehler": "Nur aus dem eigenen Netz"})
                return self.antwort(200, handy_stand())
            if p == "/api/duplikate":
                return self.antwort(200, duplikate_stand())
            if p == "/api/musik":
                return self.antwort(200, musik(q.get("q", [""])[0], q.get("sort", ["az"])[0], int(q.get("start", ["0"])[0]),
                                               int(q.get("limit", ["200"])[0]), q.get("ordner", [""])[0], q.get("kiste", [""])[0],
                                               q.get("playlist", [""])[0]))
            if p == "/api/datei":
                bereich = q.get("bereich", ["musik"])[0]
                if bereich == "musik":
                    pfad = _sicher(q.get("pfad", [""])[0])
                else:
                    pfad = os.path.realpath(q.get("pfad", [""])[0])
                    if not _aufnahme_erlaubt(pfad):
                        raise ValueError("Datei nicht erlaubt")
                return self.datei_senden(pfad)
            if p == "/api/aufnahmen":
                return self.antwort(200, aufnahmen())
            if p == "/api/updates":
                return self.antwort(200, updates(q.get("frisch", ["0"])[0] == "1"))
            if p == "/api/diagnose":
                return self.antwort(200, diagnose())
            if p == "/api/tasten":
                return self.antwort(200, extra.tasten_stand())
            if p == "/api/steuerung":
                return self.antwort(200, steuerung_bib.liste())
            if p == "/api/protokoll":
                return self.antwort(200, extra.protokoll(int(q.get("tage", ["14"])[0])))
            if p == "/api/dauertest":
                return self.antwort(200, extra.dauertest_stand())
            if p == "/api/auftritt":
                return self.antwort(200, auftritt_dienst.stand())
            if p == "/api/sicherungen":
                return self.antwort(200, {"liste": extra.sicherungen(), "zurueck": extra.zurueck_stand()})
            if p == "/api/sicherung/neu":
                roh = extra.sicherung_bauen()
                name = f"zynthian-sicherung-{time.strftime('%Y-%m-%d_%H%M')}.zip"
                return self.antwort(200, roh, "application/zip", {"Content-Disposition": f'attachment; filename="{name}"'})
            if p == "/api/sicherung/datei":
                pfad = extra.sicherung_datei(q.get("name", [""])[0])
                with open(pfad, "rb") as f:
                    return self.antwort(200, f.read(), "application/zip",
                                        {"Content-Disposition": f'attachment; filename="{os.path.basename(pfad)}"'})
            if p == "/api/diagnose/datei":
                name = os.path.basename(q.get("name", [""])[0])
                return self.datei_senden(os.path.join(DIAG, name), "text/plain; charset=utf-8")
            if p == "/api/usb":
                return self.antwort(200, usbspeicher.status())
            if p == "/api/fern":
                return self.antwort(200, fern_stand(self.AUSSEN))
            if p in ("/api/speicher", "/api/speicher/liste"):
                if p == "/api/speicher":
                    return self.antwort(200, {"platte": speicher.platte(), "bereiche": speicher.bereiche(q.get("frisch", ["0"])[0] == "1")})
                return self.antwort(200, speicher.liste(q.get("bereich", [""])[0], q.get("pfad", [""])[0] or None))
            return self.antwort(404, {"fehler": "nicht gefunden"})
        except (ValueError, RuntimeError) as e:
            return self.antwort(400, {"fehler": str(e)})
        except FileNotFoundError:
            return self.antwort(404, {"fehler": "Datei nicht gefunden"})
        except sqlite3.OperationalError as e:
            if "locked" in str(e) or "busy" in str(e):
                return self.antwort(503, {"fehler": BIB_BESETZT})
            return self.antwort(500, {"fehler": f"{type(e).__name__}: {e}"})
        except Exception as e:
            return self.antwort(500, {"fehler": f"{type(e).__name__}: {e}"})

    def do_POST(self):
        p = urlparse(self.path).path
        try:
            wlan_ap.anfrage_merken(self.client_address[0], p)
        except Exception:
            pass
        if not self.erlaubt():
            return self.antwort(401, {"fehler": "pin"})
        try:
            d = self.daten()
            if p == "/api/pin":                     # nur im Heimnetz; eine schon gesetzte PIN prüft erlaubt() oben
                if self.AUSSEN:
                    return self.antwort(403, {"fehler": "Die PIN lässt sich nur im Heimnetz ändern"})
                return self.antwort(200, {"ok": True, "text": pin_setzen(d.get("pin", ""))})
            if p == "/api/fern":
                return self.antwort(200, {"ok": True, "text": fern_befehl(d, self.AUSSEN, getattr(self, "_token", ""))})
            if p == "/api/steuerung":
                return self.antwort(200, {"ok": True, "text": steuerung_bib.befehl(
                    d, lambda: extra.kombis()._cache.update(mt=None, t=0.0))})
            if p == "/api/tasten":
                return self.antwort(200, dict(extra.tasten_speichern(str(d.get("programm", "")), d.get("liste") or []), ok=True))
            if p == "/api/auftritt":
                return self.antwort(200, dict(auftritt_dienst.befehl(d), ok=True))
            if p == "/api/dauertest":
                auftritt_dienst.dauertest_pruefen(d.get("was", ""))          # im Auftritts-Modus kein Dauertest
                return self.antwort(200, {"ok": True, "text": extra.dauertest_befehl(str(d.get("was", "")), d.get("stunden", 6),
                                                                                  d.get("minuten", 5), d.get("nur"))})
            if p == "/api/sicherung/zurueck":
                return self.antwort(200, {"ok": True, "text": extra.zurueckspielen(name=str(d.get("name", "")))})
            if p == "/api/sicherung/loeschen":
                return self.antwort(200, {"ok": True, "text": extra.sicherung_loeschen(str(d.get("name", "")))})
            if p == "/api/sicherung/jetzt":
                os.makedirs(extra.SICHERUNGEN, exist_ok=True)
                pf = extra.sicherung_bauen(os.path.join(extra.SICHERUNGEN, f"eigen-{time.strftime('%Y-%m-%d_%H%M%S')}.zip"))
                return self.antwort(200, {"ok": True, "text": "✓ auf dem Zynthian gesichert: " + os.path.basename(pf)})
            if p == "/api/musik/tags":
                return self.antwort(200, {"ok": True, "text": tags_setzen(d.get("eintraege") or [])})
            if p == "/api/musik/loeschen":
                return self.antwort(200, dict(loeschen(d.get("pfade") or []), ok=True))
            if p == "/api/musik/verschieben":
                return self.antwort(200, {"ok": True, "text": verschieben(d.get("pfade") or [], d.get("ziel", ""))})
            if p == "/api/musik/stems":
                return self.antwort(200, {"ok": True, "text": stems_auftrag(d.get("pfade") or [])})
            if p == "/api/bandcamp":
                return self.antwort(200, {"ok": True, "text": bandcamp_befehl(d)})
            if p == "/api/stems/pc/ordner":                          # Sortieren am PC: wohin gehört welche Stem-Datei?
                return self.antwort(200, {"ordner": stems_pc.ordner_fuer(d.get("namen") or [])})
            if p == "/api/stems/pc/abgeben":
                return self.antwort(200, {"ok": True, "text": stems_pc.abgeben(str(d.get("auftrag", "")), str(d.get("grund", "")))})
            if p == "/api/bluetooth":
                return self.antwort(200, {"ok": True, "text": bluetooth_befehl(d)})
            if p == "/api/midi":
                return self.antwort(200, {"ok": True, "text": midi_befehl(d)})
            if p == "/api/midiweg":
                return self.antwort(200, {"ok": True, "text": midiweg_befehl(d)})
            if p == "/api/probe":
                return self.antwort(200, {"ok": True, "text": probe_befehl(d)})
            if p == "/api/wlan":
                return self.antwort(200, {"ok": True, "text": wlan_befehl(d)})
            if p.startswith("/api/update/handy/") and not hu.lokal(self.client_address[0]):
                return self.antwort(403, {"fehler": "Nur aus dem eigenen Netz"})
            if p == "/api/update/handy/vergleich":
                return self.antwort(200, dict(handy_vergleich(d), ok=True))
            if p == "/api/update/handy/installieren":
                return self.antwort(200, {"ok": True, "text": handy_installieren(d)})
            if p == "/api/eigenes-wlan":
                return self.antwort(200, {"ok": True, "text": eigenes_wlan_befehl(d), "stand": eigenes_wlan_stand(self.server.server_port)})
            if p == "/api/usb":
                return self.antwort(200, {"ok": True, "text": usb_befehl(d), "stand": usbspeicher.status()})
            if p == "/api/duplikate":
                return self.antwort(200, {"ok": True, "text": duplikate_befehl(d)})
            if p == "/api/analyse":
                return self.antwort(200, {"ok": True, "text": analyse_befehl(d.get("was", ""))})
            if p == "/api/stems":
                return self.antwort(200, {"ok": True, "text": stems_befehl(d.get("was", "")), "stand": stems_stand()})
            if p == "/api/musik/analyse":
                return self.antwort(200, {"ok": True, "text": neu_analysieren(d.get("ids") or [])})
            if p == "/api/musik/einlesen":
                return self.antwort(200, {"ok": True, "text": einlesen()})
            if p == "/api/aufnahmen/loeschen":
                return self.antwort(200, aufnahmen_loeschen(d.get("pfade") or []))
            if p == "/api/kiste":
                return self.antwort(200, {"ok": True, "text": kiste_aendern(d.get("was", ""), d.get("kiste"), d.get("name"),
                                                                            d.get("ids") or [])})
            if p == "/api/playlist":
                return self.antwort(200, {"ok": True, "text": playlist_aendern(d.get("was", ""), d.get("playlist"), d.get("name"),
                                                                               d.get("ids") or [])})
            if p == "/api/playlist/abspielen":
                return self.antwort(200, {"ok": True, "text": playlist_abspielen(d.get("playlist"), d.get("zufall"))})
            if p == "/api/ordner/neu":
                return self.antwort(200, {"ok": True, "text": ordner_neu(d.get("pfad", ""))})
            if p == "/api/modus":
                return self.antwort(200, {"ok": True, "text": modus_wechseln(d.get("ziel", ""))})
            if p == "/api/dj":
                return self.antwort(200, {"ok": True, "text": dj_befehl(d.get("befehl", ""))})
            if p == "/api/dj/laden":
                return self.antwort(200, {"ok": True, "text": dj_laden(d.get("id"), d.get("deck", 1))})
            if p == "/api/update":
                return self.antwort(200, {"ok": True, "text": update_starten(d.get("was", ""))})
            if p == "/api/update/entfernen":
                return self.antwort(200, {"ok": True, "text": app_entfernen(d.get("was", ""))})
            if p == "/api/update/zurueck":
                return self.antwort(200, {"ok": True, "text": zurueck_starten(d.get("was", ""))})
            if p == "/api/update/aufraeumen":
                return self.antwort(200, {"ok": True, "text": update_aufraeumen()})
            if p == "/api/update/auto-aufraeumen":
                r = aufraeum_schalter(bool(d.get("an")))
                return self.antwort(200, {"ok": True, "an": r["an"],
                                          "text": "Nach Updates wird automatisch aufgeräumt" if r["an"]
                                                  else "Automatisches Aufräumen ist aus"})
            if p == "/api/diagnose/bericht":
                return self.antwort(200, {"ok": True, "text": bericht_senden(d.get("notiz", ""))})
            if p == "/api/diagnose/alles":
                return self.antwort(200, {"ok": True, "text": alles_senden()})
            if p == "/api/diagnose/upload":
                return self.antwort(200, {"ok": True, "text": diagnose_upload(d)})
            if p == "/api/klangpack":
                r = klangpack(d)
                return self.antwort(200, dict(r, ok=r.get("ok", True)) if isinstance(r, dict) else {"ok": True, "text": r})
            if p.startswith("/api/speicher/"):
                was, bereich = p.rsplit("/", 1)[-1], str(d.get("bereich", ""))
                try:                         # wie die Handy-Seite: Fehler als {"fehler"} mit 200
                    if was == "summe":
                        return self.antwort(200, speicher.summe(bereich, d.get("pfade") or []))
                    if was == "abwaehlen":
                        return self.antwort(200, {"wahl": speicher.abwaehlen(bereich, d.get("wahl") or [], d.get("pfad"))})
                    if was == "loeschen":
                        _dateien_cache["t"] = 0
                        return self.antwort(200, speicher.loeschen(bereich, d.get("pfade") or []))
                    if was == "leeren":
                        return self.antwort(200, speicher.leeren(bereich))
                except Exception as e:
                    return self.antwort(200, {"fehler": str(e)})
            return self.antwort(404, {"fehler": "nicht gefunden"})
        except (ValueError, RuntimeError, KeyError) as e:
            return self.antwort(400, {"fehler": str(e)})
        except sqlite3.OperationalError as e:
            if "locked" in str(e) or "busy" in str(e):
                return self.antwort(503, {"fehler": BIB_BESETZT})
            return self.antwort(500, {"fehler": f"{type(e).__name__}: {e}"})
        except Exception as e:
            return self.antwort(500, {"fehler": f"{type(e).__name__}: {e}"})

    def do_PUT(self):
        """Hochladen: PUT /api/upload?pfad=Ordner/Datei.mp3 – der Inhalt ist die Datei."""
        u = urlparse(self.path)
        if u.path == "/api/klangpack/hoch":
            return self.klangpack_hoch(u)
        if u.path == "/api/update/handy/datei":                 # 📲 eine Datei eines Updates vom Handy
            if not self.erlaubt():
                return self.antwort(401, {"fehler": "pin"})
            if not hu.lokal(self.client_address[0]):
                return self.antwort(403, {"fehler": "Nur aus dem eigenen Netz"})
            try:
                q = parse_qs(u.query)
                wer = str(q.get("app", [""])[0])
                if wer not in ("zynsimple",) + tuple(APPS):
                    raise ValueError("unbekanntes Programm")
                n = int(self.headers.get("Content-Length") or -1)
                if n < 0 or n > hu.DATEI_MAX:
                    self.close_connection = True
                    raise ValueError("Datei fehlt oder ist zu groß")
                return self.antwort(200, {"ok": True, "text": hu.datei_annehmen(wer, str(q.get("sha", [""])[0]), self.rfile.read(n))})
            except ValueError as e:
                return self.antwort(400, {"fehler": str(e)})
            except OSError as e:
                return self.antwort(500, {"fehler": str(e)})
        if u.path == "/api/sicherung/hoch":
            if not self.erlaubt():
                return self.antwort(401, {"fehler": "pin"})
            try:
                n = int(self.headers.get("Content-Length") or -1)
                if n <= 0 or n > 400 * 1024 * 1024:
                    raise ValueError("Die Datei ist leer oder zu groß")
                roh = self.rfile.read(n)
                return self.antwort(200, {"ok": True, "text": extra.zurueckspielen(zip_bytes=roh)})
            except (ValueError, RuntimeError) as e:
                return self.antwort(400, {"fehler": str(e)})
            except Exception as e:
                return self.antwort(500, {"fehler": f"{type(e).__name__}: {e}"})
        if u.path in ("/api/stems/pc/spur", "/api/stems/pc/stem", "/api/stems/pc/zurueck"):   # vom PC: Spur, fertige oder gesicherte Stem-Datei
            if not self.erlaubt():
                return self.antwort(401, {"fehler": "pin"})
            ziel = None
            ganz = u.path.endswith("/stem")
            zurueck = u.path.endswith("/zurueck")
            try:
                q = parse_qs(u.query)
                h = q.get("auftrag", [""])[0]
                n = int(self.headers.get("Content-Length") or -1)
                if n <= 0 or n > (stems_pc.STEM_MAX if ganz or zurueck else stems_pc.SPUR_MAX):
                    raise ValueError("Die Datei ist leer oder zu groß")
                if zurueck:
                    ziel = stems_pc.zurueck_ziel(q.get("name", [""])[0], n)
                else:
                    ziel = stems_pc.stem_ziel(h) if ganz else stems_pc.spur_ziel(h, q.get("spur", [""])[0])
                if not stems_pc.platz_fuer(n):
                    raise ValueError("Speicher des Zynthian fast voll – Stems angehalten")
                schonend.faden_schonen()
                with open(ziel + ".teil", "wb") as f:
                    schonend.empfangen(self.rfile, f, n)
                if zurueck:                                      # gesicherte Stem-Datei vom PC: prüfen und ablegen
                    stems_pc.pruefe_stem(ziel + ".teil")
                    os.replace(ziel + ".teil", ziel)
                    return self.antwort(200, {"ok": True, "fertig": True})
                os.replace(ziel + ".teil", ziel)
                fertig = stems_pc.stem_fertig(h) if ganz else stems_pc.spur_fertig(h)
                if fertig:                                       # der Stem-Dienst baut die Datei (läuft er nicht, anstoßen)
                    subprocess.call(["systemctl", "start", "--no-block", "zynsimple-stems"], stderr=subprocess.DEVNULL)
                return self.antwort(200, {"ok": True, "fertig": fertig})
            except ValueError as e:
                return self.antwort(400, {"fehler": str(e)})
            except Exception as e:
                return self.antwort(500, {"fehler": f"{type(e).__name__}: {e}"})
            finally:
                if ziel and os.path.exists(ziel + ".teil"):
                    os.remove(ziel + ".teil")
        if u.path != "/api/upload":
            return self.antwort(404, {"fehler": "nicht gefunden"})
        if not self.erlaubt():
            return self.antwort(401, {"fehler": "pin"})
        teil = None
        try:
            rel = parse_qs(u.query).get("pfad", [""])[0].replace("\\", "/")
            rel = "/".join(x for x in rel.split("/") if x not in ("", ".", ".."))
            if not rel.lower().endswith(ENDUNGEN + (".jpg", ".jpeg", ".png", ".cue", ".m3u")):
                raise ValueError("Nur Musikdateien (mp3, flac, wav, ogg, m4a, aiff …)")
            ziel = _sicher(rel, muss_da_sein=False)
            n = int(self.headers.get("Content-Length") or -1)
            if n < 0:
                raise ValueError("Größe fehlt")
            frei = shutil.disk_usage(MUSIK).free
            if n > frei - 300 * 1024 * 1024:
                raise ValueError("Zu wenig Platz auf dem Zynthian – erst unter „Speicher“ etwas löschen")
            if os.path.exists(ziel) and os.path.getsize(ziel) == n:
                self.rfile.read(n) if n < 64 * 1024 * 1024 else self._wegwerfen(n)
                return self.antwort(200, {"ok": True, "text": "schon da", "uebersprungen": True})
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            teil = os.path.join(os.path.dirname(ziel), f".teil-{os.getpid()}-{threading.get_ident()}-{os.path.basename(ziel)}")
            schonend.faden_schonen()
            with open(teil, "wb") as f:
                schonend.empfangen(self.rfile, f, n)
            os.replace(teil, ziel)
            teil = None
            _dateien_cache["t"] = 0
            return self.antwort(200, {"ok": True, "text": "✓", "pfad": _rel(ziel)})
        except (ValueError, OSError) as e:
            return self.antwort(400, {"fehler": str(e)})
        finally:
            if teil and os.path.exists(teil):
                try:
                    os.remove(teil)
                except OSError:
                    pass

    def klangpack_hoch(self, u):
        """Ein Stück (oder zum Vermessen eine ganze Datei) aus dem Pack-Ordner am Rechner – landet nur kurz im Eingang der Tekk-Maschine."""
        if not self.erlaubt():
            return self.antwort(401, {"fehler": "pin"})
        teil = None
        try:
            n = int(self.headers.get("Content-Length") or -1)
            ziel, hoechstens = klangpack_ziel(parse_qs(u.query))
            if n <= 0 or n > hoechstens:
                raise ValueError("Größe fehlt oder zu groß")
            if n > shutil.disk_usage(PACK_DATEN).free - 200 * 1024 * 1024:
                raise ValueError("Zu wenig Platz auf dem Zynthian")
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            teil = ziel + ".teil"
            schonend.faden_schonen()
            with open(teil, "wb") as f:
                schonend.empfangen(self.rfile, f, n)
            os.replace(teil, ziel)
            teil = None
            return self.antwort(200, {"ok": True})
        except (ValueError, OSError) as e:
            return self.antwort(400, {"fehler": str(e)})
        finally:
            if teil and os.path.exists(teil):
                try:
                    os.remove(teil)
                except OSError:
                    pass

    def _wegwerfen(self, n):
        while n > 0:
            s = self.rfile.read(min(1024 * 1024, n))
            if not s:
                break
            n -= len(s)


def usb_befehl(d):
    was, pfad = str(d.get("was", "")), str(d.get("pfad", ""))
    if was == "suchen":
        return usbspeicher.neu_suchen()
    if was == "einrichten":
        return usbspeicher.einrichten(pfad)
    if was == "trennen":
        return usbspeicher.trennen()
    if was == "verbinden":
        return usbspeicher.wieder_verbinden()
    if was == "zurueck":
        return usbspeicher.zurueck_auf_sd()
    if was == "weiter":
        return usbspeicher.fortsetzen()
    if was == "wechsel":                                   # anderes Laufwerk wird Hauptspeicher, alles zieht um
        return usbspeicher.wechsel(pfad)
    if was == "abbrechen":
        return usbspeicher.wechsel_abbrechen()
    if was == "uebernehmen":                               # Inhalt eines Sticks auf den Hauptspeicher kopieren
        return usbspeicher.uebernehmen(pfad)
    if was == "formatieren":                               # nur nach zweimal Tippen (Seite)
        return usbspeicher.formatieren(pfad)
    if was == "ok":
        usbspeicher.arbeit_quittieren()
        return ""
    raise ValueError("unbekannt: " + was)


# ---------------------------------------------------------------------------------------------
# Fernzugriff (dj/fern.py): Seite „Fernzugriff“ und der Eingang für draußen
# ---------------------------------------------------------------------------------------------
def _fern_ersatz():
    """Wenn tailscale nicht antwortet: was ohne tailscale bekannt ist."""
    d = {"installiert": False, "einstellung": {}, "konten": [], "sitzungen": [], "protokoll": [], "auftritt": False,
         "einrichten": False, "schritt": "", "fehler": "Tailscale antwortet gerade nicht – gleich nochmal versuchen",
         "freischalt_url": "", "anmelde_url": "", "zustand": "fehlt", "adresse": "", "offen": False, "soll_offen": False,
         "ausgabe": [], "funnel_ausgabe": [], "funnel_wartet": False}
    for k, f in (("einstellung", fern.einstellung), ("konten", fern.konten), ("sitzungen", fern.sitzungen),
                 ("protokoll", fern.protokoll_lesen), ("soll_offen", fern.soll_offen)):
        try:
            d[k] = f()
        except Exception:
            pass
    d["auftritt"] = os.path.exists(fern.AUFTRITT)
    return d


# ---------------------------------------------------------------------------------------------------------------
# Bluetooth (dj/bluetooth.py): Suchen, Verbinden, Einrichten dauern – sie laufen im Hintergrund, die Seite fragt nach
# ---------------------------------------------------------------------------------------------------------------
_bt = {"laeuft": "", "text": "", "fehler": False}


_midi = {"laeuft": "", "text": ""}


def midi_stand():
    """Gemeinsamer MIDI-Verteiler + Kanal-Einstellungen aller Apps + Bühnen-Check (zyngemeinsam)"""
    kg, m, bu = zg.modul("kanaele"), zg.modul("midi"), zg.modul("buehne")
    if kg is None or m is None:
        return {"da": False, "grund": "gemeinsame Bibliothek fehlt"}
    d = kg.laden()
    return {"da": True, "verteiler": bool(d.get("midi_verteiler")), "stand": m.stand_lesen(), "rueckfall": m.rueckfall_aktiv(),
            "zeilen": kg.zeilen(), "check": [list(z) for z in (bu.check() if bu else [])], "job": dict(_midi)}


# ---------------------------------------------------------------------------------------------------------------
# MIDI-Weg und Bühnen-Check (zyngemeinsam API 2) – dieselben Daten wie die Seiten am Gerät
# ---------------------------------------------------------------------------------------------------------------
_check = {"c": None}
_VORNE = {"mischpult": "Mischpult", "dj": "DJ-Pult", "barden": "Barden Beats", "bardhero": "Bard Hero", "tekk": "Tekk-Maschine"}


def _check_obj():
    bu = zg.modul("buehne", 2)
    if bu is None or not hasattr(bu, "BuehnenCheck"):
        return None
    if _check["c"] is None:
        _check["c"] = bu.BuehnenCheck("Zentrale", protokoll=lambda t: print("Zentrale:", t, flush=True))
    return _check["c"]


def midiweg_stand():
    mw = zg.modul("midiweg", 2)
    if mw is None:
        return {"da": False, "grund": "gemeinsame Bibliothek (API 2) fehlt"}
    try:
        vorne = _VORNE.get(_frisch("modus", _modus_jetzt, alter=2.0, warten=0, sonst=""), "App vorne")
    except Exception:
        vorne = "App vorne"
    d = {"da": True, "bild": mw.bild_daten(vorne), "zeilen": mw.zeilen(), "takt": mw.takt()}
    if hasattr(mw, "kanal_auswahl"):          # Auswahlblatt (Gerät/Ziel halten): alles gleich mitliefern – ein Abruf
        dd, aus = mw.lesen(), {}
        try:
            angeschl = mw.usb_angeschlossen() or {}
        except Exception:
            angeschl = {}
        for ref in [f"quelle:{q['id']}" for q in dd["quellen"]] + [f"ziel:{z['id']}" for z in dd["ziele"] if z["anschluss"] != "app"]:
            try:
                aus[ref] = mw.kanal_auswahl(ref, dd, angeschl)
            except Exception:
                pass
        d["auswahl"] = aus
    c = _check_obj()
    if c is not None:
        d["check"] = {"punkte": c.punkte(), "urteil": c.urteil(), "laeuft": c.laeuft, "zeit": c.zeit,
                      "wartet": c.wartet_auf_antwort()}
    return d


# ---------------------------------------------------------------------------------------------------------------
# „Probe mitschreiben“ (zyngemeinsam.probe): Schalter, Berichte ansehen und aufs Handy holen – ohne Internet
# ---------------------------------------------------------------------------------------------------------------
def probe_stand(name=""):
    pr = zg.modul("probe", 2)
    if pr is None:
        return {"da": False, "grund": "gemeinsame Bibliothek (API 2.12) fehlt"}
    liste = pr.liste()
    namen = [x["name"] for x in liste]
    name = name if name in namen else (namen[0] if namen else "")
    return {"da": True, "stand": pr.stand(), "liste": liste, "name": name, "bericht": pr.bericht(name) if name else None,
            "max_min": pr.MAX_S // 60, "behalten": pr.MAX_BERICHTE}


def probe_text(name=""):
    pr = zg.modul("probe", 2)
    if pr is None:
        return "", ""
    namen = [x["name"] for x in pr.liste()]
    name = name if name in namen else (namen[0] if namen and not name else "")
    return name, (pr.bericht_text(name) if name else "")


def probe_befehl(d):
    pr = zg.modul("probe", 2)
    if pr is None:
        raise ValueError("gemeinsame Bibliothek (API 2.12) fehlt")
    was = str(d.get("was", "umschalten"))
    if was not in ("umschalten", "an", "aus"):
        raise ValueError("Unbekannter Befehl")
    an = pr.an()
    if was == "aus" or (was == "umschalten" and an):
        pr.beenden("Zentrale", warten=True)
        return "Probe beendet – der Bericht steht gleich hier"
    if an:
        return "Probe läuft schon"
    pr.starten("Zentrale", warten=True)
    return f"Probe wird mitgeschrieben (höchstens {pr.MAX_S // 3600} Stunden) – einfach spielen"


def midiweg_befehl(d):
    mw = zg.modul("midiweg", 2)
    if mw is None:
        raise ValueError("gemeinsame Bibliothek (API 2) fehlt")
    was = str(d.get("was", ""))
    if was == "weiter":
        schl = str(d.get("schluessel", ""))
        erlaubt = {z["schluessel"] for z in mw.zeilen() if z["schluessel"]}
        if schl not in erlaubt:
            raise ValueError("Unbekannte Einstellung")
        return f"MIDI-Weg: {mw.weiter(schl, -1 if d.get('zurueck') else 1)}"
    if was in ("kanal", "zusatz", "alle", "takt") and not hasattr(mw, "kanal_auswahl"):
        raise ValueError("gemeinsame Bibliothek zu alt (MIDI-Weg 2.4 nötig)")
    if was in ("kanal", "zusatz"):
        ref = str(d.get("ref", ""))
        dd = mw.lesen()
        bekannt = {f"quelle:{q['id']}" for q in dd["quellen"]} | {f"ziel:{z['id']}" for z in dd["ziele"]}
        if ref not in bekannt:
            raise ValueError("Unbekanntes Gerät")
        if was == "kanal":
            name = mw.kanal_auswahl(ref, dd)["name"]
            return f"{name}: {mw.kanal_setzen(ref, d.get('wert'))}"
        schl = str(d.get("schluessel", ""))
        if schl not in ("eingang", "anpinnen", "verbergen"):
            raise ValueError("Unbekannte Zusatzzeile")
        return mw.zusatz_setzen(ref, schl)
    if was == "alle":
        return "alle Geräte im Bild" if mw.alle_zeigen() else "nur aktive Geräte im Bild"
    if was == "takt":
        modus = str(d.get("modus", ""))
        if modus not in ("extern", "app", "aus"):
            raise ValueError("Unbekannte Takt-Stellung")
        return "Takt: " + mw.weiter("takt:" + modus)
    c = _check_obj()
    if was == "check":
        if c is None:
            raise ValueError("Bühnen-Check fehlt")
        return "Bühnen-Check läuft" if c.starten() else "Bühnen-Check läuft schon"
    if was == "antwort":
        if c is None or not c.antwort(bool(d.get("klingt"))):
            return "keine Testnote wartet auf Antwort"
        return "danke"
    raise ValueError("Unbekannter Befehl")


def midi_befehl(d):
    kg, m = zg.modul("kanaele"), zg.modul("midi")
    if kg is None or m is None:
        raise ValueError("gemeinsame Bibliothek fehlt")
    was = str(d.get("was", ""))
    if was == "zeile":
        schl = str(d.get("schluessel", ""))
        if schl not in ("din_thru", "thru_kanal_ein", "thru_kanal_aus") and not schl.startswith("eingang:"):
            raise ValueError("Unbekannte Einstellung")
        neu = kg.weiter(schl, -1 if d.get("zurueck") else 1)
        return f"{schl.replace('_', ' ')}: {neu}"
    if was in ("verteiler_an", "verteiler_aus"):
        if _midi["laeuft"]:
            return "Läuft noch: " + _midi["laeuft"]
        _midi.update(laeuft="schaltet um …", text="")

        def lauf():
            try:
                t = m.verteiler_schalten(was == "verteiler_an")
            except Exception as e:
                t = f"ging nicht: {e}"
            _midi.update(laeuft="", text=t)
        threading.Thread(target=lauf, daemon=True, name="zentrale-midi").start()
        return _midi["laeuft"]
    if was in ("sperren", "freigeben"):
        bu = zg.modul("buehne")
        if was == "sperren":
            bu.updates_sperren()
            return "Updates für heute gesperrt (alle Programme)"
        bu.updates_freigeben()
        return "Updates wieder erlaubt"
    raise ValueError("Unbekannter Befehl")


def bluetooth_stand():
    d = _frisch("bluetooth", bt.stand, alter=3.0, warten=2.0, sonst=None) or {"da": False, "geraete": [], "grund": "schaut …"}
    return dict(d, job=dict(_bt))


def bluetooth_befehl(d):
    was = str(d.get("was", ""))
    if was not in ("suchen", "verbinden", "trennen", "vergessen", "an", "aus", "einrichten", "latenz", "lauter", "leiser",
                   "doktor", "koppelhilfe"):
        raise ValueError("Unbekannter Befehl")
    if _bt["laeuft"]:
        return "Läuft noch: " + _bt["laeuft"]
    args = [was] + ([str(d.get("mac", ""))] if was in ("verbinden", "vergessen") else []) + \
        ([str(d.get("wahl", "sicher"))] if was == "latenz" else []) + \
        ([str(d.get("ip", ""))] if was == "koppelhilfe" and d.get("ip") else [])
    _bt.update(laeuft={"suchen": "sucht Geräte (Bluetooth und WLAN) …", "verbinden": "verbindet …",
                       "einrichten": "richtet ein (kann ein paar Minuten dauern) …",
                       "doktor": "prüft Bluetooth von Grund auf und repariert …",
                       "koppelhilfe": "schaltet den Lautsprecher in den Kopplungs-Modus und sucht …"}.get(was, "…"),
               text="", fehler=False, schritte=[])

    def lauf():
        r = bt.befehl(args)
        _frisch_stand.pop("bluetooth", None)
        _bt.update(laeuft="", text=r.get("fehler") or r.get("text") or ("✓ fertig" if was == "suchen" else ""), fehler=bool(r.get("fehler")),
                   schritte=r.get("schritte") or [])
    threading.Thread(target=lauf, daemon=True, name="zentrale-bluetooth").start()
    return _bt["laeuft"]


def wlan_stand(suchen=False):
    """wlan.stand im Hintergrund – hängt nmcli, kommt der letzte Stand bzw. ein Klartext statt eines Hängers."""
    ersatz = {"da": False, "netze": [], "naehe": [], "grund": "Das WLAN-Programm (nmcli) antwortet gerade nicht – gleich nochmal versuchen"}
    d = _frisch("wlan-suche" if suchen else "wlan", lambda: wlan.stand(suchen), alter=0, warten=4.0 if suchen else 2.5)
    if d is None and suchen:
        d = dict(_frisch("wlan", lambda: wlan.stand(False), alter=0, warten=0.5) or ersatz)
        d["suche_fehler"] = "Die Suche dauert noch – gleich nochmal tippen"
    return dict(d) if d is not None else ersatz


def fern_stand(aussen=False):
    d = _frisch("fern", fern.stand, alter=0, warten=2.5)            # tailscale kann hängen
    d = dict(d) if d is not None else _fern_ersatz()
    d["aussen"] = aussen
    if aussen:                                             # von draußen nicht nötig: wer wann von wo
        d["protokoll"] = d["protokoll"][:10]
    return d


NUR_HEIMNETZ = ("konto_anlegen", "konto_loeschen", "geraet_abmelden", "einrichten")


def fern_befehl(d, aussen=False, token=""):
    was = str(d.get("was", ""))
    if aussen and was in NUR_HEIMNETZ:
        raise ValueError("Das geht nur im Heimnetz – aus Sicherheitsgründen nicht von unterwegs")
    try:
        if was == "einrichten":
            return fern.einrichten()
        if was == "konto_anlegen":
            return fern.konto_anlegen(str(d.get("email", "")), str(d.get("passwort", "")))
        if was == "konto_loeschen":
            return fern.konto_loeschen(str(d.get("email", "")))
        if was in ("an", "aus"):
            fern.einstellen(an=(was == "an"))
            return "✓ Fernzugriff wird geöffnet" if was == "an" else "✓ Fernzugriff wird geschlossen"
        if was in ("auftritt_an", "auftritt_aus"):
            fern.einstellen(auftritt=(was == "auftritt_an"))
            return "✓ Gespeichert"
        if was == "alle_abmelden":
            return fern.alle_abmelden()
        if was == "geraet_abmelden":
            return fern.geraet_abmelden()
        if was == "jetzt":
            r = fern.soll_anwenden()
            return {"an": "✓ Fernzugriff geöffnet", "aus": "✓ Fernzugriff geschlossen",
                    "an-fehler": "Ließ sich nicht öffnen – Hinweis auf der Seite beachten"}.get(r, "✓ Nichts zu tun")
    except fern.Fehler as e:
        raise ValueError(str(e))
    raise ValueError("unbekannt")


extra.einhaengen(Handler)         # /api/gesundheit („🩺 Alles prüfen“) und weitere Zusatz-Endpunkte aus zentrale_extra.py
analyse_pc.einhaengen(Handler)    # Analyse am PC: /api/analyse/pc/…, /pc/zynanalyse.py, /pc/zs-analyse.exe (nur Heimnetz)
handheld.einhaengen(Handler)      # 🎧 Taschen-DJ: /api/handheld/… (nur Heimnetz, nur lesend)
handy_app.einhaengen(Handler, lambda: update_kanal.repo_zweig(einstellungen())[0])    # 📲 /app, /app/Zynthian-Zentrale.apk
notfall.einhaengen(Handler)       # 🛟 Notfall: /api/notfall… (Knöpfe; Terminal nur Heimnetz + PIN, unterwegs nur mit Einstellung + frisch)

# GET, die etwas ändern (Sicherung anlegen, Stem-Auftrag abholen) – bekommen denselben Schutz wie POST/PUT
GET_AENDERT = ("/api/sicherung/neu", "/api/stems/pc/naechster")


def heim_schutz(klasse):
    """Gegen DNS-Rebinding und fremde Seiten: JEDE ändernde Anfrage im Heimnetz-Eingang (POST, PUT, DELETE und die GET aus
    GET_AENDERT) braucht einen Host-Namen aus dem eigenen Netz (IP-Adresse, *.local, Name ohne Punkt, *.fritz.box,
    *.ts.net …, siehe notfall.host_heimisch) und darf nicht von einer fremden Seite kommen (Origin ≠ Host).
    Wird als letztes eingehängt, liegt also außen um alles (auch Notfall, Analyse am PC). Der Eingang für draußen
    (AUSSEN) prüft das selbst (Anmeldung, Origin) und wird hier nicht noch einmal geprüft."""
    if klasse.__dict__.get("_heim_schutz"):
        return klasse

    def abgelehnt(self):
        if self.AUSSEN:
            return False
        if not notfall.host_heimisch(self.headers.get("Host")):
            grund = "Unbekannter Host-Name – bitte die Zentrale über ihre IP-Adresse öffnen"
        elif notfall.fremd(self):
            grund = "Fremde Seite – abgelehnt"
        else:
            return False
        self.close_connection = True              # ungelesenen Inhalt nie als nächste Anfrage deuten
        self.antwort(403, {"fehler": grund})
        return True

    def huelle(vorher, nur_get=False):
        def tu(self):
            if nur_get and urlparse(self.path).path not in GET_AENDERT:
                return vorher(self)
            if abgelehnt(self):
                return None
            return vorher(self)
        tu.__name__ = vorher.__name__
        return tu

    klasse.do_GET = huelle(klasse.do_GET, nur_get=True)
    for name in ("do_POST", "do_PUT", "do_DELETE", "do_PATCH"):
        if hasattr(klasse, name):
            setattr(klasse, name, huelle(getattr(klasse, name)))
    klasse._heim_schutz = True
    return klasse


heim_schutz(Handler)              # zuletzt: Host/Origin-Prüfung für alle ändernden Anfragen im Heimnetz

# Nur im Heimnetz, nie von draußen: das Programm „Stems am PC“ und seine Schnittstelle, Starter-Dateien
NUR_HEIMNETZ_PFADE = ("/pc/", "/starter/", "/api/stems/pc/", "/api/analyse/pc/", "/api/klangpack/", "/api/update/handy")
# GET, die draußen trotzdem frisch bestätigt sein müssen (ganze Sicherung = alles auf einmal)
GET_BESTAETIGEN = ("/api/sicherung/neu", "/api/sicherung/datei")


class AussenHandler(Handler):
    """Eingang für draußen (nur 127.0.0.1:8092, Tailscale Funnel leitet dorthin): ohne Anmeldung geht nichts,
    Änderungen brauchen ein frisch bestätigtes Passwort, Fremdseiten können nichts auslösen (Origin, SameSite)."""
    AUSSEN = True

    def end_headers(self):
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Strict-Transport-Security", "max-age=31536000")
        super().end_headers()

    def ip(self):
        # Die LETZTE Adresse hat Tailscale selbst eingetragen; alles davor kann der Absender frei erfinden (sonst ließe
        # sich die Sperre „5 Fehlversuche je Adresse“ mit wechselnden erfundenen Adressen umgehen).
        f = (self.headers.get("X-Forwarded-For") or "").split(",")[-1].strip()
        return f[:64] or self.client_address[0]

    def token(self):
        for teil in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = teil.strip().partition("=")
            if k == fern.COOKIE:
                return v.strip()
        return ""

    def ich(self):
        s = fern.sitzung(self.token())
        return {"aussen": True, "email": s["email"] if s else "", "frisch": bool(s and s["frisch"])}

    def erlaubt(self):
        return bool(getattr(self, "_sitz", None))

    def cookie(self, token, alter):
        return {"Set-Cookie": f"{fern.COOKIE}={token}; Path=/; Max-Age={alter}; HttpOnly; Secure; SameSite=Strict"}

    def _fremd(self):
        """Kommt die Anfrage von einer fremden Seite? (Browser schicken bei POST/PUT immer „Origin“)"""
        o = self.headers.get("Origin")
        if not o:
            return False
        return urlparse(o).netloc != (self.headers.get("Host") or "")

    def _pruefen(self, p, aendert):
        """True = weiter, sonst wurde schon geantwortet"""
        ok = self._pruefen_innen(p, aendert)
        if not ok:
            self.close_connection = True       # ungelesenen Inhalt nicht als nächste Anfrage deuten
        return ok

    def _pruefen_innen(self, p, aendert):
        if any(p.startswith(x) for x in NUR_HEIMNETZ_PFADE):
            self.antwort(403, {"fehler": "Das geht nur im Heimnetz"})
            return False
        self._token = self.token()
        # Eingabe = der Mensch tut etwas: Änderung, Seite öffnen oder Meldung „lebt“ der Seite bei Tippen/Klicken
        self._sitz = fern.sitzung(self._token, eingabe=aendert or not p.startswith("/api/"))
        if not self._sitz:
            if p.startswith("/api/") or aendert:
                self.antwort(401, {"fehler": "anmelden"})
            else:
                self.antwort(302, b"", "text/plain", {"Location": "/fern/anmelden"})
            return False
        if aendert and self._fremd():
            self.antwort(403, {"fehler": "Fremde Seite – abgelehnt"})
            return False
        if (aendert or p in GET_BESTAETIGEN) and not self._sitz["frisch"]:
            self.antwort(403, {"fehler": "bestaetigen"})
            return False
        return True

    def do_GET(self):
        p = urlparse(self.path).path
        if p == "/fern/anmelden":
            return self.seite("fern-anmelden.html")
        if p in ("/zentrale-icon.svg", "/manifest.webmanifest"):
            return self.seite(p.lstrip("/"))
        if p == "/fern/ich":
            return self.antwort(200, self.ich())
        if self._pruefen(p, False):
            super().do_GET()

    def do_POST(self):
        p = urlparse(self.path).path
        if p == "/fern/lebt":                        # Tippen/Klicken auf der Seite hält die Anmeldung wach
            self.close_connection = True
            if self._fremd():
                return self.antwort(403, {"fehler": "Fremde Seite – abgelehnt"})
            s = fern.sitzung(self.token(), eingabe=True)
            return self.antwort(200 if s else 401, {"ok": bool(s)} if s else {"fehler": "anmelden"})
        if p in ("/fern/anmelden", "/fern/abmelden", "/fern/bestaetigen"):
            if self._fremd():
                self.close_connection = True
                return self.antwort(403, {"fehler": "Fremde Seite – abgelehnt"})
            try:
                d = self.daten()
                if p == "/fern/anmelden":
                    if not fern.soll_offen():
                        raise fern.Fehler("Der Fernzugriff ist gerade geschlossen")
                    t = fern.anmelden(str(d.get("email", "")), str(d.get("passwort", "")), self.ip())
                    return self.antwort(200, {"ok": True}, kopf=self.cookie(t, fern.SITZUNG_TAGE * 86400))
                if p == "/fern/abmelden":
                    fern.abmelden(self.token())
                    return self.antwort(200, {"ok": True}, kopf=self.cookie("", 0))
                return self.antwort(200, {"ok": True, "text": fern.bestaetigen(self.token(), str(d.get("passwort", "")), self.ip())})
            except fern.Fehler as e:
                return self.antwort(400, {"fehler": str(e)})
            except ValueError as e:
                return self.antwort(400, {"fehler": str(e)})
        if self._pruefen(p, True):
            super().do_POST()

    def do_PUT(self):
        p = urlparse(self.path).path
        if self._pruefen(p, True):
            super().do_PUT()


def aussen_starten():
    """Zweiter Eingang nur auf 127.0.0.1 – erreichbar ausschließlich über Tailscale Funnel (oder am Gerät selbst)."""
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", fern.PORT_AUSSEN), AussenHandler)
    except OSError as e:
        print("Fernzugriff: Eingang", fern.PORT_AUSSEN, "belegt:", e, flush=True)
        return None
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True, name="fern-eingang").start()
    return srv


def main():
    port = int(einstellungen().get("zentrale_port", 8091))
    try:
        usbspeicher.verbinden()                                # vor allem anderen: die Musik liegt evtl. auf dem USB-Speicher
    except Exception as e:
        print("USB-Speicher:", e, flush=True)
    os.makedirs(MUSIK, exist_ok=True)
    usbspeicher.waechter_starten()
    extra.auto_sicherung_faden()
    if not os.environ.get("ZS_OHNE_FAEDEN"):
        mixxx_korrektur.faden_starten()                         # korrigiertes Mixxx 2.6 holen, sobald gebaut
        handy_app.faden_starten(lambda: update_kanal.repo_zweig(einstellungen())[0])   # 📲 App fürs Handy vorladen (≈ 50 KB)
        fern.wache_starten()                                    # Fernzugriff öffnen/schließen (Einstellung, Auftritt)
    aussen_starten()                                            # Eingang für draußen (nur 127.0.0.1:8092)
    if not os.environ.get("ZS_OHNE_FAEDEN"):
        try:                                                    # „Probe mitschreiben“: Die Zentrale läuft in jedem Programm –
            pr = zg.modul("probe", 2)                           # sie schreibt den Gerätezustand mit (ohne Probe: ein Dateiblick / 5 s)
            if pr is not None:
                pr.mitschreiber("Zentrale")
        except Exception as e:
            print("Probe-Mitschreiber:", e, flush=True)
        wlan_ap.wache_starten(lambda t: print(t, flush=True), port)   # 📡 eigenes WLAN: aus · an · automatisch (ein Faden, sparsam)
    def pflegen():                                             # Stem-Titel markieren, Reste von „Stems erzeugen“ austragen
        try:
            with _lock:
                duplikate.bibliothek_pflegen()
        except Exception as e:
            print("Bibliothek pflegen:", e, flush=True)
    threading.Thread(target=pflegen, daemon=True).start()
    t = threading.Timer(90, lambda: bandcamp_lader_starten())     # abgebrochene Bandcamp-Downloads fortsetzen
    t.daemon = True
    t.start()
    srv = ThreadingHTTPServer(("", port), Handler)
    srv.daemon_threads = True
    print(f"Zynthian-Zentrale: http://{socket.gethostname()}.local:{port}/", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
