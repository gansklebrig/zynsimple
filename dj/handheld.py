# -*- coding: utf-8 -*-
"""
Taschen-DJ (Android-App für den Anbernic RG353V): Musik vom Zynthian holen – nur im Heimnetz (bzw. im eigenen WLAN
des Zynthian), nur lesend aus der Mixxx-Bibliothek. Dazu nimmt die Zentrale die Fehlerberichte der App an.

  GET  /api/handheld/hallo              → {"zynthian": true, "name": …}            (zum Finden im Netz)
  GET  /api/handheld/listen             → {"playlists": [{id, name, titel: [ids]}], "alben": [{name, kuenstler, titel: [ids]}]}
  GET  /api/handheld/titel?ids=1,2,…    → {"titel": [{id, name, kuenstler, album, dauer_s, bpm, tonart, groesse, datei}]}
  GET  /api/handheld/datei/<id>         → die Musikdatei (mit Range, zum Fortsetzen)
  POST /api/handheld/bericht            {"name": …, "text": …} → Diagnose-Ordner „handheld/“

Ohne PIN, weil das Handheld keine Texteingabe hat – dafür nur aus dem Heimnetz und nie über den Eingang für draußen.
"""
import os
import re
import socket
import sqlite3
from urllib.parse import parse_qs, urlparse

import speicher

TONARTEN = ["", "C", "D♭", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "H",
            "Cm", "C♯m", "Dm", "E♭m", "Em", "Fm", "F♯m", "Gm", "G♯m", "Am", "B♭m", "Hm"]
MAX_IDS = 2000


def _db():
    db = os.environ.get("ZS_HANDHELD_DB") or speicher.DB
    if not os.path.exists(db):
        raise RuntimeError("Noch keine Bibliothek – das DJ-Pult einmal starten")
    return sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=3)


def _diag():
    return os.environ.get("ZS_HANDHELD_DIAG") or os.path.join(speicher.MUSIK, "_Diagnose", "handheld")


def hallo():
    return {"zynthian": True, "name": socket.gethostname()}


def listen():
    con = _db()
    try:
        pl = []
        for pid, name in con.execute("SELECT id, name FROM Playlists WHERE hidden = 0 ORDER BY position, name COLLATE NOCASE"):
            ids = [r[0] for r in con.execute("SELECT pt.track_id FROM PlaylistTracks pt JOIN library l ON l.id = pt.track_id "
                                             "WHERE pt.playlist_id = ? AND l.mixxx_deleted = 0 ORDER BY pt.position", (pid,))]
            pl.append({"id": pid, "name": name, "titel": ids})
        alben = {}
        for tid, album, kuenstler in con.execute("SELECT l.id, l.album, COALESCE(NULLIF(l.album_artist,''), l.artist) FROM library l "
                                                 "WHERE l.mixxx_deleted = 0 AND IFNULL(l.album,'') != '' "
                                                 "ORDER BY l.album COLLATE NOCASE, l.tracknumber, l.title COLLATE NOCASE"):
            alben.setdefault((album, kuenstler or ""), []).append(tid)
        return {"playlists": pl, "alben": [{"name": a, "kuenstler": k, "titel": t} for (a, k), t in alben.items()]}
    finally:
        con.close()


def _ids(text):
    ids = [int(x) for x in re.findall(r"\d+", str(text or ""))][:MAX_IDS]
    if not ids:
        raise ValueError("keine Titel angegeben")
    return ids


def titel(ids_text):
    ids = _ids(ids_text)
    con = _db()
    try:
        frage = ",".join("?" * len(ids))
        rows = con.execute("SELECT l.id, l.title, l.artist, l.album, l.duration, l.bpm, l.key_id, t.location, t.filename "
                           f"FROM library l JOIN track_locations t ON l.location = t.id WHERE l.id IN ({frage}) "
                           "AND l.mixxx_deleted = 0", ids).fetchall()
    finally:
        con.close()
    aus = []
    for r in rows:
        pfad = r[7]
        groesse = os.path.getsize(pfad) if pfad and os.path.isfile(pfad) else 0
        aus.append({"id": r[0], "name": r[1] or os.path.splitext(r[8] or "")[0], "kuenstler": r[2] or "", "album": r[3] or "",
                    "dauer_s": int(r[4] or 0), "bpm": round(float(r[5] or 0), 2),
                    "tonart": TONARTEN[r[6]] if 0 < (r[6] or 0) < 25 else "", "groesse": groesse, "datei": r[8] or ""})
    reihenfolge = {i: n for n, i in enumerate(ids)}
    aus.sort(key=lambda x: reihenfolge.get(x["id"], 0))
    return {"titel": aus}


def datei_pfad(tid):
    con = _db()
    try:
        r = con.execute("SELECT t.location FROM library l JOIN track_locations t ON l.location = t.id "
                        "WHERE l.id = ? AND l.mixxx_deleted = 0", (int(tid),)).fetchone()
    finally:
        con.close()
    if not r or not r[0] or not os.path.isfile(r[0]):
        raise FileNotFoundError(str(tid))
    return r[0]


def bericht(d):
    name = re.sub(r"[^A-Za-z0-9_.-]", "_", str(d.get("name") or "bericht.txt"))[:120]
    if not name.endswith(".txt"):
        name += ".txt"
    text = str(d.get("text") or "")[:500_000]
    ordner = _diag()
    os.makedirs(ordner, exist_ok=True)
    with open(os.path.join(ordner, name), "w", encoding="utf-8") as f:
        f.write(text)
    return {"ok": True}


def einhaengen(klasse):
    """Endpunkte vor do_GET/do_POST der Zentrale hängen. Mehrfach aufrufen schadet nicht."""
    if klasse.__dict__.get("_handheld_eingehaengt"):
        return klasse
    import analyse_pc
    vorher_get, vorher_post = klasse.do_GET, klasse.do_POST

    def _darf(self):
        if getattr(self, "AUSSEN", False) or not analyse_pc.heimnetz(self.client_address[0]):
            self.antwort(403, {"fehler": "Das geht nur im Heimnetz"})
            return False
        return True

    def do_GET(self):
        u = urlparse(self.path)
        p = u.path
        if not p.startswith("/api/handheld/"):
            return vorher_get(self)
        if not _darf(self):
            return
        q = parse_qs(u.query)
        try:
            if p == "/api/handheld/hallo":
                return self.antwort(200, hallo())
            if p == "/api/handheld/listen":
                return self.antwort(200, listen())
            if p == "/api/handheld/titel":
                return self.antwort(200, titel(q.get("ids", [""])[0]))
            m = re.match(r"^/api/handheld/datei/(\d+)$", p)
            if m:
                return self.datei_senden(datei_pfad(m.group(1)), "application/octet-stream")
            return self.antwort(404, {"fehler": "nicht gefunden"})
        except FileNotFoundError:
            return self.antwort(404, {"fehler": "Titel nicht gefunden"})
        except (ValueError, RuntimeError) as e:
            return self.antwort(400, {"fehler": str(e)})
        except Exception as e:
            return self.antwort(500, {"fehler": f"{type(e).__name__}: {e}"})

    def do_POST(self):
        p = urlparse(self.path).path
        if not p.startswith("/api/handheld/"):
            return vorher_post(self)
        if not _darf(self):
            return
        try:
            if p == "/api/handheld/bericht":
                return self.antwort(200, bericht(self.daten()))
            return self.antwort(404, {"fehler": "nicht gefunden"})
        except (ValueError, RuntimeError) as e:
            return self.antwort(400, {"fehler": str(e)})
        except Exception as e:
            return self.antwort(500, {"fehler": f"{type(e).__name__}: {e}"})

    klasse.do_GET = do_GET
    klasse.do_POST = do_POST
    klasse._handheld_eingehaengt = True
    return klasse
