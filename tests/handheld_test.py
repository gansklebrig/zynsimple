#!/usr/bin/env python3
"""Taschen-DJ (dj/handheld.py): Listen, Titel-Angaben, Datei mit Range, Fehlerbericht, nur Heimnetz – mit echter Zentrale
(Handler) auf 127.0.0.1 und einer kleinen Mixxx-Bibliothek. Aufruf: python3 tests/handheld_test.py"""
import json
import os
import sqlite3
import sys
import tempfile
import threading
import urllib.error
import urllib.request

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="handheld-")
DB = os.path.join(T, "mixxxdb.sqlite")
os.environ.update(ZS_HANDHELD_DB=DB, ZS_HANDHELD_DIAG=os.path.join(T, "diag"), ZS_DJ_DATEN=os.path.join(T, "dj"),
                  ZS_AUFTRITT=os.path.join(T, "auftritt-modus"))
sys.path.insert(0, os.path.join(HIER, "dj"))
import zentrale as z  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402

fehler = 0


def soll(ok, text):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text, flush=True)
    fehler += 0 if ok else 1


# --- kleine Mixxx-Bibliothek
musik = os.path.join(T, "MUSIK gekauft")
os.makedirs(musik)
dateien = {}
for i, n in enumerate(["Gans - Eins.mp3", "Gans - Zwei.flac", "Weg.mp3"], 1):
    p = os.path.join(musik, n)
    with open(p, "wb") as f:
        f.write(bytes((i * k) % 256 for k in range(5000 * i)))
    dateien[i] = p
con = sqlite3.connect(DB)
con.executescript("""
CREATE TABLE track_locations (id INTEGER PRIMARY KEY, location TEXT, filename TEXT);
CREATE TABLE library (id INTEGER PRIMARY KEY, artist TEXT, title TEXT, album TEXT, album_artist TEXT, duration REAL, bpm REAL,
  key_id INTEGER, location INTEGER, tracknumber TEXT, mixxx_deleted INTEGER DEFAULT 0);
CREATE TABLE Playlists (id INTEGER PRIMARY KEY, name TEXT, position INTEGER, hidden INTEGER DEFAULT 0);
CREATE TABLE PlaylistTracks (id INTEGER PRIMARY KEY, playlist_id INTEGER, track_id INTEGER, position INTEGER);
""")
for i, p in dateien.items():
    con.execute("INSERT INTO track_locations VALUES (?,?,?)", (i, p, os.path.basename(p)))
con.execute("INSERT INTO library VALUES (1,'Gans','Eins','Nacht','',300.5,128.0,22,1,'1',0)")
con.execute("INSERT INTO library VALUES (2,'Gans','Zwei','Nacht','',200,140.25,8,2,'2',0)")
con.execute("INSERT INTO library VALUES (3,'Weg','Weg','','',100,0,0,3,'',1)")
con.execute("INSERT INTO Playlists VALUES (1,'Darkpsy Nacht',1,0)")
con.execute("INSERT INTO Playlists VALUES (2,'Versteckt',2,1)")
con.executemany("INSERT INTO PlaylistTracks (playlist_id, track_id, position) VALUES (?,?,?)", [(1, 2, 1), (1, 1, 2), (1, 3, 3)])
con.commit()
con.close()

srv = ThreadingHTTPServer(("127.0.0.1", 0), z.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASIS = f"http://127.0.0.1:{srv.server_address[1]}"


def hol(pfad, kopf=None, daten=None):
    r = urllib.request.Request(BASIS + pfad, headers=kopf or {}, data=daten)
    try:
        with urllib.request.urlopen(r, timeout=10) as a:
            return a.status, a.read(), dict(a.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


s, b, _ = hol("/api/handheld/hallo")
soll(s == 200 and json.loads(b)["zynthian"] is True, "hallo antwortet")

s, b, _ = hol("/api/handheld/listen")
l = json.loads(b)
soll(s == 200 and [p["name"] for p in l["playlists"]] == ["Darkpsy Nacht"], "nur sichtbare Playlists")
soll(l["playlists"][0]["titel"] == [2, 1], "Playlist in Reihenfolge, gelöschte Titel fehlen")
soll(any(a["name"] == "Nacht" and a["titel"] == [1, 2] for a in l["alben"]), "Alben gruppiert")

s, b, _ = hol("/api/handheld/titel?ids=2,1,3")
t = json.loads(b)["titel"]
soll([x["id"] for x in t] == [2, 1], "Titel in gefragter Reihenfolge, gelöschte nicht")
soll(t[1]["tonart"] == "Am" and t[1]["bpm"] == 128.0 and t[1]["dauer_s"] == 300 and t[1]["groesse"] == 5000, "Angaben stimmen")

s, b, h = hol("/api/handheld/datei/2", {"Range": "bytes=100-"})
with open(dateien[2], "rb") as f:
    ganz = f.read()
soll(s == 206 and b == ganz[100:], "Datei mit Range (Fortsetzen)")
s, b, _ = hol("/api/handheld/datei/1")
soll(s == 200 and len(b) == 5000, "Datei ganz")
s, _, _ = hol("/api/handheld/datei/3")
soll(s == 404, "gelöschter Titel: 404")
s, _, _ = hol("/api/handheld/datei/99")
soll(s == 404, "unbekannter Titel: 404")
s, _, _ = hol("/api/handheld/titel?ids=")
soll(s == 400, "ohne Titel: 400")

s, b, _ = hol("/api/handheld/bericht", {"Content-Type": "application/json"},
              json.dumps({"name": "bericht-1/../böse", "text": "Absturz XY"}).encode())
ds = os.listdir(os.path.join(T, "diag"))
soll(s == 200 and len(ds) == 1 and "/" not in ds[0] and ds[0].endswith(".txt"), "Bericht abgelegt, Name entschärft")
soll(open(os.path.join(T, "diag", ds[0]), encoding="utf-8").read() == "Absturz XY", "Bericht-Inhalt")

# --- nie über den Eingang für draußen
if hasattr(z, "AussenHandler"):
    soll(getattr(z.AussenHandler, "AUSSEN", False) is True, "AussenHandler ist als draußen markiert")

import analyse_pc  # noqa: E402
soll(not analyse_pc.heimnetz("100.101.102.103") and not analyse_pc.heimnetz("8.8.8.8") and analyse_pc.heimnetz("10.42.0.5"),
     "Heimnetz-Prüfung (Tailscale/Internet nein, eigenes WLAN ja)")

srv.shutdown()
print(f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
