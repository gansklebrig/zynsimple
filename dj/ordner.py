#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DJ-Pult: Titel in Ordnern – Interpret ▸ Album ▸ Titel (☰ → 📁 Ordner, der 📁-Knopf oben rechts, ALT + ZS3).

Die Daten kommen aus der Mixxx-Bibliothek (nur lesen, geht auch während Mixxx läuft): Interpret = Album-Interpret
(sonst Interpret), Album = Album-Feld (sonst der Ordnername), sortiert wie man es erwartet (Groß/Klein und „The“
egal, Titel nach Titelnummer). BPM und Tonart sind die, die Mixxx hat.

Laden: Mixxx nimmt von außen keinen Dateipfad entgegen. Deshalb wird – nachdem das Ordner-Bild zu ist – in Mixxx'
Suchfeld „id:123“ eingetippt (derselbe Weg wie die Handy-Suche in bibliothek.py), der eine Treffer ins Deck geladen
und danach das ganze Album als Liste gezeigt (Suche „id:1 | id:2 | …“).

Aufruf (vom DJ-Menü, losgelöst):  ordner.py laden ID DECK [ALBUM-IDS…]    DECK: 1 = A, 2 = B, 3 = freies Deck
"""
import json
import os
import socket
import sqlite3
import sys
import time
import unicodedata

DATEN = os.environ.get("ZS_DJ_DATEN", "/zynthian/zynthian-my-data/dj")
DB = os.path.join(DATEN, ".mixxx", "mixxxdb.sqlite")
BEFEHL_SOCK = "/tmp/zynsimple-dj-befehl.sock"
STAND = os.environ.get("ZS_DJ_ORDNER_STAND", "/run/zynsimple-dj-ordner.json")   # was zuletzt offen war
OHNE_INTERPRET = "Ohne Interpret"
OHNE_ALBUM = "Einzelne Titel"
CAMELOT = {1: "8B", 2: "3B", 3: "10B", 4: "5B", 5: "12B", 6: "7B", 7: "2B", 8: "9B", 9: "4B", 10: "11B", 11: "6B", 12: "1B",
           13: "5A", 14: "12A", 15: "7A", 16: "2A", 17: "9A", 18: "4A", 19: "11A", 20: "6A", 21: "1A", 22: "8A", 23: "3A",
           24: "10A"}


def sortier(text):
    """Groß/Klein, Akzente und ein „The “ vorn spielen fürs Sortieren keine Rolle."""
    t = unicodedata.normalize("NFKD", (text or "").strip()).encode("ascii", "ignore").decode().casefold()
    return t[4:] if t.startswith("the ") else t


def buchstabe(text):
    s = sortier(text)[:1].upper()
    return s if s.isalpha() else "#"


def laden_daten(db=None):
    """[{"name", "alben": [{"name", "titel": [{"id", "titel", "bpm", "key_id", "dauer", "nr"}]}]}] – sortiert."""
    con = sqlite3.connect(f"file:{db or DB}?mode=ro", uri=True, timeout=5)
    try:
        rows = con.execute(
            "SELECT l.id, l.artist, l.album_artist, l.album, l.title, l.tracknumber, l.bpm, l.key_id, l.duration, t.location "
            "FROM library l JOIN track_locations t ON l.location = t.id WHERE l.mixxx_deleted = 0 AND t.fs_deleted = 0").fetchall()
    finally:
        con.close()
    baum = {}
    for tid, artist, album_artist, album, title, nr, bpm, key_id, dauer, pfad in rows:
        k = (album_artist or "").strip() or (artist or "").strip() or OHNE_INTERPRET
        a = (album or "").strip()
        if not a:
            ordner = os.path.basename(os.path.dirname(pfad or ""))
            a = ordner if ordner and sortier(ordner) != sortier(k) else OHNE_ALBUM
        name = (title or "").strip() or os.path.splitext(os.path.basename(pfad or ""))[0]
        if album_artist and artist and sortier(artist) != sortier(album_artist):
            name = f"{artist.strip()} – {name}"                    # Sampler: wer singt, steht beim Titel
        try:
            nummer = int(str(nr or "").split("/")[0])
        except ValueError:
            nummer = 9999
        baum.setdefault(sortier(k), {"name": k, "alben": {}})["alben"].setdefault(
            sortier(a), {"name": a, "titel": []})["titel"].append(
            {"id": tid, "titel": name, "bpm": bpm or 0, "key_id": key_id or 0, "dauer": dauer or 0, "nr": nummer})
    aus = []
    for kk in sorted(baum, key=lambda s: (s == sortier(OHNE_INTERPRET), s)):
        alben = []
        for ak in sorted(baum[kk]["alben"], key=lambda s: (s == sortier(OHNE_ALBUM), s)):
            al = baum[kk]["alben"][ak]
            al["titel"].sort(key=lambda t: (t["nr"], sortier(t["titel"])))
            alben.append(al)
        aus.append({"name": baum[kk]["name"], "alben": alben})
    return aus


def tonart(key_id, schreibweise="Lancelot"):
    if not key_id:
        return ""
    if schreibweise.startswith("Lancelot") or schreibweise.startswith("OpenKey"):
        c = CAMELOT.get(key_id, "")
        if schreibweise.startswith("OpenKey") and c:          # Open Key: 8A → 1m usw.
            n, m = int(c[:-1]), c[-1]
            return f"{(n + 4) % 12 + 1}{'m' if m == 'A' else 'd'}"
        return c
    namen = ["", "C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B",
             "Cm", "C#m", "Dm", "Ebm", "Em", "Fm", "F#m", "Gm", "G#m", "Am", "Bbm", "Bm"]
    return namen[key_id] if 0 < key_id < len(namen) else ""


def stand_lesen():
    try:
        with open(STAND, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def stand_merken(d):
    try:
        with open(STAND + ".neu", "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(STAND + ".neu", STAND)
    except OSError:
        pass


# ---------------------------------------------------------------------------------------------
# Laden über Mixxx' Suchfeld
# ---------------------------------------------------------------------------------------------
def an_mixxx(cc, wert):
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        s.sendto(f"CC {cc} {wert}".encode(), BEFEHL_SOCK)
        s.close()
        return True
    except OSError:
        return False


def suchen(text, senden=an_mixxx, schlaf=time.sleep, xdo=None):
    """Text in Mixxx' Suchfeld tippen – derselbe Weg wie die Handy-Suche (bibliothek.py): Mixxx-Fenster bekommt den
    Tastatur-Fokus, CC 112 1 = Suchfeld, dann tippen."""
    import bibliothek
    xdo = xdo or bibliothek._xdo
    for w in bibliothek._x_fenster():
        xdo("windowfocus", w)
    schlaf(0.2)
    senden(112, 1)
    schlaf(0.25)
    xdo("key", "--clearmodifiers", "ctrl+a")
    ok = xdo("type", "--delay", "8", text) == 0
    schlaf(1.0)                                  # Mixxx filtert mit kurzer Verzögerung
    return ok


def album_suche(ids, max_anzahl=60):
    return " | ".join(f"id:{int(i)}" for i in list(ids)[:max_anzahl])


def laden(tid, deck, album_ids=(), senden=an_mixxx, schlaf=time.sleep, xdo=None):
    """Titel tid ins Deck laden (1 A, 2 B, 3 freies Deck) – nie in ein Deck, das gerade spielt –, danach das Album
    als Liste zeigen (Suche „id:1 | id:2 | …“; ✕ im Suchfeld oder 📁 → „Ganze Liste“ zeigt wieder alles)."""
    schlaf(0.3)                                  # das Ordner-Bild ist dann sicher zu
    if not suchen(f"id:{int(tid)}", senden, schlaf, xdo):
        return False
    senden(113, {1: 11, 2: 12}.get(int(deck), 13))   # 11/12 = Deck A/B, 13 = freies – spielt es, lädt Mixxx nicht
    schlaf(0.8)
    if album_ids:
        suchen(album_suche(album_ids), senden, schlaf, xdo)
    senden(112, 3)                               # zurück in die Liste: ▲ ▼ wählen darin
    return True


def ganze_liste(senden=an_mixxx, schlaf=time.sleep, xdo=None):
    """Suchfeld leeren – wieder alle Titel."""
    import bibliothek
    xdo = xdo or bibliothek._xdo
    for w in bibliothek._x_fenster():
        xdo("windowfocus", w)
    schlaf(0.3)
    senden(112, 1)
    schlaf(0.2)
    xdo("key", "--clearmodifiers", "ctrl+a", "BackSpace")
    schlaf(0.3)
    senden(112, 3)


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "laden":
        laden(int(sys.argv[2]), int(sys.argv[3]), [int(x) for x in sys.argv[4:]])
    elif len(sys.argv) == 2 and sys.argv[1] == "alle":         # Suche leeren: wieder die ganze Liste
        ganze_liste()
    elif len(sys.argv) == 2 and sys.argv[1] == "zeigen":       # zum Ausprobieren
        for k in laden_daten():
            print(k["name"], [(a["name"], len(a["titel"])) for a in k["alben"]])
    else:
        print("Aufruf: ordner.py laden ID DECK [ALBUM-IDS…] | alle | zeigen", file=sys.stderr)
        sys.exit(2)
