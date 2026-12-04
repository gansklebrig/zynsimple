#!/usr/bin/env python3
"""Hänger-Test für die Zynthian-Zentrale (dj/zentrale.py): antwortet sie auch dann in wenigen Sekunden, wenn
  (a) die Mixxx-Bibliothek gesperrt ist (eine andere Verbindung hält die Schreibsperre),
  (b) gemeinsame JSON-Dateien halb geschrieben/kaputt sind,
  (c) aufgerufene Werkzeuge (systemctl, amixer, pgrep, vcgencmd …) 30 s hängen (Ersatz über PATH)?
Eine Fehlermeldung ist erlaubt – Warten nicht. Gestartet wie in tests/zentrale_test.py (falsche Ordner, echter Webserver).
Aufruf: python3 tests/haenger_dienste_test.py"""
import json
import os
import sqlite3
import stat
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

T = tempfile.mkdtemp(prefix="haenger-dienste-")
# alle Pfade der Module, die sich per Umgebung umstellen lassen, in den Testordner – nie die echten Dateien
os.environ.update(ZS_MEIN=T, ZS_STEMS_LISTE=os.path.join(T, "stems-liste.json"), ZS_KOMBIS=os.path.join(T, "kombis.json"),
                  ZS_PADS=os.path.join(T, "pads.json"), ZS_BANDCAMP=os.path.join(T, "bandcamp"),
                  ZS_USB_ZIEL=os.path.join(T, "usb-ziel"), ZS_USB_BLICK=os.path.join(T, "usb-blick"),
                  ZS_SPIELT=os.path.join(T, "spielt"), ZS_STEMS_PC=os.path.join(T, "stems-pc"),
                  ZS_STEMS_PC_AKTIV=os.path.join(T, "stems-pc-aktiv"), ZS_DIAG_ORDNER=os.path.join(T, "diag"))

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "dj"))
import speicher  # noqa: E402
import zentrale as z  # noqa: E402

GRENZE = 8.0          # so lange darf eine Antwort höchstens dauern („wenige Sekunden“)

DJ = os.path.join(T, "dj")
M = os.path.join(DJ, "MUSIK gekauft")
os.makedirs(os.path.join(M, "Band", "Album"))
os.makedirs(os.path.join(M, "Stems"))
os.makedirs(os.path.join(DJ, ".mixxx"))
os.makedirs(os.path.join(T, "capture"))
os.makedirs(os.path.join(T, "zynsimple"))
for i in (1, 2):
    with open(os.path.join(M, "Band", "Album", f"Lied {i}.mp3"), "wb") as f:
        f.write(b"ID3" + bytes(5000))
DB = os.path.join(DJ, ".mixxx", "mixxxdb.sqlite")
c = sqlite3.connect(DB)
c.execute("CREATE TABLE track_locations (id INTEGER PRIMARY KEY, location TEXT, filename TEXT, directory TEXT, filesize INTEGER, fs_deleted INTEGER DEFAULT 0)")
c.execute("CREATE TABLE Playlists (id INTEGER PRIMARY KEY, name varchar(48), position INTEGER, hidden INTEGER DEFAULT 0 NOT NULL, "
          "date_created datetime, date_modified datetime, locked INTEGER DEFAULT 0)")
c.execute("CREATE TABLE PlaylistTracks (id INTEGER PRIMARY KEY, playlist_id INTEGER, track_id INTEGER, position INTEGER, pl_datetime_added)")
c.execute("INSERT INTO Playlists (name, position, hidden) VALUES ('Auto DJ', 1, 1)")
c.execute("CREATE TABLE crates (id INTEGER PRIMARY KEY, name TEXT UNIQUE, count INTEGER, show INTEGER, locked INTEGER, autodj_source INTEGER)")
c.execute("CREATE TABLE crate_tracks (crate_id INTEGER, track_id INTEGER, UNIQUE(crate_id, track_id))")
c.execute("CREATE TABLE library (id INTEGER PRIMARY KEY, artist TEXT, title TEXT, album TEXT, genre TEXT, year TEXT, bpm REAL, "
          "key_id INTEGER, key TEXT, rating INTEGER, duration REAL, comment TEXT, location INTEGER, mixxx_deleted INTEGER DEFAULT 0, "
          "datetime_added TEXT, tracknumber TEXT, replaygain REAL, timesplayed INTEGER)")
for i in (1, 2):
    p = os.path.join(M, "Band", "Album", f"Lied {i}.mp3")
    c.execute("INSERT INTO track_locations (id, location, filename, directory, filesize) VALUES (?,?,?,?,?)", (i, p, os.path.basename(p), os.path.dirname(p), 5003))
    c.execute("INSERT INTO library (id, artist, title, album, bpm, key_id, rating, duration, location) VALUES (?,?,?,?,?,?,?,?,?)",
              (i, "Band", f"Lied {i}", "Album", 120 + i, 22, 0, 200, i))
c.commit()
c.close()

speicher.DATEN, speicher.DJ, speicher.MUSIK, speicher.STEMS, speicher.DB = T, DJ, M, os.path.join(M, "Stems"), DB
speicher.AUFNAHMEN, speicher._EIGEN, speicher.SYSTEM_BEFEHLE = os.path.join(T, "capture"), {os.path.realpath(os.path.join(M, "Stems"))}, []
z.DATEN, z.MUSIK, z.STEMS, z.EINGANG, z.DB = DJ, M, os.path.join(M, "Stems"), os.path.join(M, "Stems erzeugen"), DB
z.DIAG, z.AENDERUNGEN, z.ANALYSE_ERLEDIGT = os.path.join(M, "_Diagnose"), os.path.join(DJ, ".aend.json"), os.path.join(DJ, ".an.json")
z.AUTODJ_START = os.path.join(DJ, ".autodj.json")
z.STEMS_GEMERKT = os.path.join(DJ, ".stems-erledigt.json")
z.AUFNAHME_ORTE = [("Mitschnitte", os.path.join(T, "capture"))]
z.ZS_JSON = os.path.join(T, "zynsimple", "zynsimple.json")
z.WACHE_LOG = os.path.join(T, "wache.log")
befehle = []
z._befehl = lambda *a: befehle.append(a)          # nie echte Programme umschalten
# Echte Werkzeug-Aufrufe bleiben (anders als in zentrale_test.py) – nur über PATH umgeleitet, siehe (c).

srv = ThreadingHTTPServer(("127.0.0.1", 0), z.Handler)
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASIS = f"http://127.0.0.1:{srv.server_port}"
probleme = 0


def soll(bed, text):
    global probleme
    print(("✓ " if bed else "✗ ") + text, flush=True)
    probleme += 0 if bed else 1


def anfrage(p, d=None):
    """→ (Sekunden, HTTP-Code oder Fehlertext)"""
    t0 = time.monotonic()
    req = urllib.request.Request(BASIS + p, data=None if d is None else json.dumps(d).encode(),
                                 method="GET" if d is None else "POST", headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=GRENZE + 30) as r:
            r.read()
            code = r.status
    except urllib.error.HTTPError as e:
        e.read()
        code = e.code
    except Exception as e:
        code = f"{type(e).__name__}: {e}"
    return time.monotonic() - t0, code


# Was die Zentrale-Seite laufend abfragt, und ein paar Änderungen, die die Bibliothek schreiben
GETS = ["/api/status", "/api/musik", "/api/musik?sort=neu&q=Lied", "/api/stems", "/api/duplikate", "/api/aufnahmen",
        "/api/updates", "/api/diagnose", "/api/tasten", "/api/protokoll", "/api/dauertest", "/api/sicherungen",
        "/api/usb", "/api/fern", "/api/speicher", "/api/wlan", "/api/bandcamp", "/api/gesundheit"]
POSTS = [("/api/kiste", {"was": "neu", "name": "Test-Kiste", "ids": [1]}),
         ("/api/playlist", {"was": "neu", "name": "Test-Liste", "ids": [1, 2]}),
         ("/api/musik/tags", {"pfade": ["Band/Album/Lied 1.mp3"], "tags": {"rating": 3}})]


# „🩺 Alles prüfen“ wartet absichtlich bis zu seiner eigenen Zeitgrenze (dj/gesundheit.py, ZEITGRENZE) auf alle Prüfungen
EIGENE_GRENZE = {"/api/gesundheit": float(os.environ.get("ZS_GH_ZEITGRENZE", "6")) + 1.5}


def runde(name, gets=GETS, posts=POSTS):
    langsam = []
    for p in gets:
        dauer, code = anfrage(p)
        if dauer > EIGENE_GRENZE.get(p, GRENZE) or not isinstance(code, int):
            langsam.append(f"{p}: {dauer:.1f} s ({code})")
    for p, d in posts:
        dauer, code = anfrage(p, d)
        if dauer > GRENZE or not isinstance(code, int):
            langsam.append(f"POST {p}: {dauer:.1f} s ({code})")
    soll(not langsam, f"{name}: alle {len(gets) + len(posts)} Anfragen in ≤ {GRENZE:.0f} s beantwortet"
         + ("" if not langsam else " – zu langsam: " + "; ".join(langsam)))


# --- Ausgangslage: alles in Ordnung ------------------------------------------------------------------------
os.environ["PATH"] = os.path.join(T, "leer") + os.pathsep + os.environ.get("PATH", "")
runde("normal")

# --- (a) Mixxx-Bibliothek gesperrt -------------------------------------------------------------------------
halter = sqlite3.connect(DB, timeout=1, check_same_thread=False)
halter.execute("BEGIN EXCLUSIVE")                 # wie Mixxx mitten in einem großen Schreibvorgang
runde("(a) Bibliothek gesperrt")
dauer, code = anfrage("/api/kiste", {"was": "neu", "name": "Gesperrt", "ids": [1]})
soll(code in (200, 400, 503) and dauer <= GRENZE,
     f"(a) Kiste anlegen bei gesperrter Bibliothek: Klartext statt Absturz (Antwort {code} nach {dauer:.1f} s)")
halter.rollback()
halter.close()

# --- (b) halbe/kaputte JSON-Dateien ------------------------------------------------------------------------
import kombis  # noqa: E402
import pads  # noqa: E402
import stems_liste  # noqa: E402
import bandcamp as bc  # noqa: E402
kaputt = [z.ZS_JSON, z.AENDERUNGEN, z.ANALYSE_ERLEDIGT, z.STEMS_GEMERKT, z.AUTODJ_START, kombis.DATEI, pads.DATEI,
          stems_liste.LISTE, bc.STAND, bc.SAMMLUNG, bc.AUFTRAEGE, bc.PL_OFFEN]
for p in kaputt:
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write('{"halb": [1, 2, ')               # Strom weg mitten im Schreiben
runde("(b) halbe JSON-Dateien")
for p in kaputt:
    with open(p, "wb") as f:
        f.write(b"\x00\xff\xfe" * 10)             # Müll statt Text
runde("(b) Müll in den JSON-Dateien")
for p in kaputt:
    os.remove(p)

# --- (c) Werkzeuge hängen 30 s -----------------------------------------------------------------------------
HAENGT = os.path.join(T, "haengt")
os.makedirs(HAENGT)
WERKZEUGE = ["systemctl", "amixer", "pgrep", "vcgencmd", "nmcli", "tailscale", "journalctl", "df", "du", "lsblk",
             "findmnt", "iwgetid", "iwconfig", "ip", "hostname", "git", "aplay", "arecord", "jack_lsp", "aconnect",
             "ps", "flock", "ffprobe", "ffmpeg", "udisksctl", "mount", "umount", "apt-get", "dpkg", "which", "uptime",
             "free", "sensors", "nice", "timeout", "sudo", "systemd-run", "loginctl", "rfkill", "iw", "wpa_cli", "curl"]
for w in WERKZEUGE:
    p = os.path.join(HAENGT, w)
    with open(p, "w") as f:
        f.write("#!/bin/sh\nexec sleep 30\n")
    os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
os.environ["PATH"] = HAENGT + os.pathsep + os.environ["PATH"]
runde("(c) Werkzeuge hängen 30 s")

# und zum Schluss alles zusammen
halter = sqlite3.connect(DB, timeout=1, check_same_thread=False)
halter.execute("BEGIN EXCLUSIVE")
runde("(a)+(c) gesperrte Bibliothek und hängende Werkzeuge", posts=[])
halter.rollback()
halter.close()

print("ALLES GUT" if not probleme else f"{probleme} PROBLEM(E)")
os._exit(1 if probleme else 0)                    # hängende Ersatz-Werkzeuge nicht abwarten
