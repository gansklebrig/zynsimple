#!/usr/bin/env python3
"""Test der Zynthian-Zentrale (dj/zentrale.py) ohne Zynthian: falsche Ordner, kleine Mixxx-Bibliothek, echter Webserver.
Aufruf: python3 tests/zentrale_test.py"""
import json
import os
import sqlite3
import sys
import tempfile
import threading
import urllib.request
from http.server import ThreadingHTTPServer

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "dj"))
import speicher  # noqa: E402
import zentrale as z  # noqa: E402

T = tempfile.mkdtemp(prefix="zentrale-test-")
DJ = os.path.join(T, "dj")
M = os.path.join(DJ, "MUSIK gekauft")
os.makedirs(os.path.join(M, "Band", "Album"))
os.makedirs(os.path.join(M, "Stems"))
os.makedirs(os.path.join(DJ, ".mixxx"))
os.makedirs(os.path.join(T, "capture"))
for i in (1, 2):
    with open(os.path.join(M, "Band", "Album", f"Lied {i}.mp3"), "wb") as f:
        f.write(b"ID3" + bytes(5000))
with open(os.path.join(M, "neu.flac"), "wb") as f:
    f.write(bytes(3000))
with open(os.path.join(T, "capture", "set.wav"), "wb") as f:
    f.write(bytes(2000))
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
          "datetime_added TEXT, tracknumber TEXT)")
for i in (1, 2):
    p = os.path.join(M, "Band", "Album", f"Lied {i}.mp3")
    c.execute("INSERT INTO track_locations (id, location, filename, directory, filesize) VALUES (?,?,?,?,?)", (i, p, os.path.basename(p), os.path.dirname(p), 5003))
    c.execute("INSERT INTO library (id, artist, title, album, bpm, key_id, rating, duration, location) VALUES (?,?,?,?,?,?,?,?,?)",
              (i, "Band", f"Lied {i}", "Album", 120 + i, 22, 0, 200, i))
c.commit()
c.close()

speicher.DATEN, speicher.DJ, speicher.MUSIK, speicher.STEMS, speicher.DB = T, DJ, M, os.path.join(M, "Stems"), DB
speicher.AUFNAHMEN, speicher._EIGEN, speicher.SYSTEM_BEFEHLE = os.path.join(T, "capture"), {os.path.realpath(os.path.join(M, "Stems"))}, []
mixxx = {"laeuft": False}
speicher._mixxx_laeuft = lambda: mixxx["laeuft"]
z.DATEN, z.MUSIK, z.STEMS, z.EINGANG, z.DB = DJ, M, os.path.join(M, "Stems"), os.path.join(M, "Stems erzeugen"), DB
z.DIAG, z.AENDERUNGEN, z.ANALYSE_ERLEDIGT = os.path.join(M, "_Diagnose"), os.path.join(DJ, ".aend.json"), os.path.join(DJ, ".an.json")
z.AUTODJ_START = os.path.join(DJ, ".autodj.json")
z.AUFNAHME_ORTE = [("Mitschnitte", os.path.join(T, "capture"))]
z.ZS_JSON = os.path.join(T, "zs.json")
befehle = []
z._befehl = lambda *a: befehle.append(a)
z.modus = lambda: "mischpult"
subprocess_call = z.subprocess.call
z.subprocess.call = lambda *a, **k: 0

srv = ThreadingHTTPServer(("127.0.0.1", 0), z.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASIS = f"http://127.0.0.1:{srv.server_port}"
probleme = 0


def soll(bed, text):
    global probleme
    print(("✓ " if bed else "✗ ") + text)
    probleme += 0 if bed else 1


def get(p):
    with urllib.request.urlopen(BASIS + p) as r:
        return json.loads(r.read())


def post(p, d, methode="POST", roh=None):
    req = urllib.request.Request(BASIS + p, data=roh if roh is not None else json.dumps(d).encode(), method=methode,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


with urllib.request.urlopen(BASIS + "/") as r:
    soll(b"Zynthian-Zentrale" in r.read(), "Startseite")
m = get("/api/musik")
soll(m["gesamt"] == 3 and any(t.get("neu") for t in m["titel"]), "Musik: 2 bekannte + 1 neue Datei")
soll(get("/api/musik?q=lied%202")["gesamt"] == 1, "Suche")
r = post("/api/musik/tags", {"eintraege": [{"id": 1, "felder": {"genre": "Ambient", "rating": 4}}]})
c = sqlite3.connect(DB)
soll(c.execute("SELECT genre, rating FROM library WHERE id=1").fetchone() == ("Ambient", 4), "Tags sofort in der Bibliothek: " + r.get("text", ""))
mixxx["laeuft"] = True
r = post("/api/musik/tags", {"eintraege": [{"id": 2, "felder": {"genre": "Techno"}}]})
soll("nächsten Start" in r.get("text", "") and c.execute("SELECT genre FROM library WHERE id=2").fetchone()[0] is None, "Mixxx läuft: gemerkt")
mixxx["laeuft"] = False
soll(z.aenderungen_anwenden() == 1 and c.execute("SELECT genre FROM library WHERE id=2").fetchone()[0] == "Techno", "beim DJ-Start übernommen")
c.close()
r = post("/api/kiste", {"was": "neu", "name": "Feuerinsel", "ids": [1, 2]})
k = get("/api/musik")["kisten"]
soll(k and k[0]["name"] == "Feuerinsel" and k[0]["anzahl"] == 2, "Kiste angelegt: " + r.get("text", ""))
soll(get("/api/musik?kiste=%d" % k[0]["id"])["gesamt"] == 2, "Filter nach Kiste")
post("/api/kiste", {"was": "entfernen", "kiste": k[0]["id"], "ids": [2]})
soll(get("/api/musik?kiste=%d" % k[0]["id"])["gesamt"] == 1, "aus der Kiste entfernt")
mixxx["laeuft"] = True
r = post("/api/kiste", {"was": "hinzu", "kiste": k[0]["id"], "ids": [2]})
mixxx["laeuft"] = False
soll("gemerkt" in r.get("text", "") and z.aenderungen_anwenden() == 1 and get("/api/musik?kiste=%d" % k[0]["id"])["gesamt"] == 2,
     "Kiste während DJ-Pult: beim Start übernommen")
r = post("/api/playlist", {"was": "neu", "name": "Feuerinsel", "ids": [2, 1]})
pl = get("/api/musik")["playlists"]
soll(pl and pl[0]["name"] == "Feuerinsel" and pl[0]["anzahl"] == 2, "Playlist angelegt (Auto DJ bleibt versteckt): " + r.get("text", ""))
soll([t["id"] for t in get("/api/musik?playlist=%d" % pl[0]["id"])["titel"]] == [2, 1], "Playlist-Reihenfolge")
post("/api/playlist", {"was": "reihenfolge", "playlist": pl[0]["id"], "ids": [1, 2]})
soll([t["id"] for t in get("/api/musik?playlist=%d" % pl[0]["id"])["titel"]] == [1, 2], "Reihenfolge geändert")
z.modus = lambda: "mischpult"
r = post("/api/playlist/abspielen", {"playlist": pl[0]["id"]})
soll(befehle[-1] == ("dj",) and os.path.exists(z.AUTODJ_START), "Abspielen startet das DJ-Pult: " + r.get("text", ""))
soll(z.autodj_vorbereiten() is True, "Auto-DJ-Warteschlange gefüllt")
c2 = sqlite3.connect(DB)
soll([x[0] for x in c2.execute("SELECT track_id FROM PlaylistTracks WHERE playlist_id = 1 ORDER BY position")] == [1, 2],
     "Auto DJ enthält die Playlist in Reihenfolge")
c2.close()
soll(get("/api/musik?sort=groesse")["titel"][0]["groesse"] >= get("/api/musik?sort=groesse")["titel"][-1]["groesse"], "Sortieren nach Größe")
r = post("/api/musik/stems", {"pfade": ["Band/Album/Lied 1.mp3"]})
soll(os.path.exists(os.path.join(M, "Stems erzeugen", "Lied 1.mp3")), "Stems eingereiht")
r = post("/api/musik/loeschen", {"pfade": ["../../etc/passwd"]})
soll("fehler" in r, "kein Zugriff außerhalb des Musik-Ordners")
r = post("/api/upload?pfad=Neu/Ordner/stueck.mp3", None, "PUT", b"ID3" + bytes(1000))
soll(r.get("ok") and os.path.getsize(os.path.join(M, "Neu", "Ordner", "stueck.mp3")) == 1003, "Hochladen")
r = post("/api/upload?pfad=boese.sh", None, "PUT", b"rm -rf /")
soll("fehler" in r, "nur Musikdateien hochladen")
r = post("/api/upload?pfad=../../raus.mp3", None, "PUT", b"x")
soll(not os.path.exists(os.path.join(T, "raus.mp3")), "Hochladen bleibt im Musik-Ordner")
r = post("/api/musik/verschieben", {"pfade": ["neu.flac"], "ziel": "Sortiert"})
soll(os.path.exists(os.path.join(M, "Sortiert", "neu.flac")), "Verschieben: " + r.get("text", ""))
r = post("/api/musik/loeschen", {"pfade": ["Neu/Ordner/stueck.mp3"]})
soll(r.get("ok") and not os.path.exists(os.path.join(M, "Neu")), "Löschen (leere Ordner weg)")
req = urllib.request.Request(BASIS + "/api/datei?pfad=" + urllib.request.quote("Band/Album/Lied 2.mp3"), headers={"Range": "bytes=10-19"})
with urllib.request.urlopen(req) as rr:
    soll(rr.status == 206 and len(rr.read()) == 10, "Anhören mit Range")
a = get("/api/aufnahmen")
soll(len(a) == 1 and a[0]["name"] == "set.wav", "Aufnahmen")
r = post("/api/aufnahmen/loeschen", {"pfade": [a[0]["pfad"], "/etc/passwd"]})
soll(not a or not os.path.exists(a[0]["pfad"]), "Aufnahme gelöscht (und nur die)")
r = post("/api/modus", {"ziel": "dj"})
soll(befehle and befehle[-1] == ("dj",), "Modus wechseln")
soll("fehler" in post("/api/modus", {"ziel": "rm"}), "unbekannter Modus abgelehnt")
soll("fehler" in post("/api/dj", {"befehl": "panik"}), "DJ-Befehl ohne DJ-Pult abgelehnt")
st = get("/api/status")
soll(st["modus"] == "mischpult" and "platte" in st, "Status")

# ---- Updates: Barden Beats mit Stand, vorige Version, Aufräumen, alles auf einmal (ohne Internet: der Online-Stand wird vorgegeben)
import shutil  # noqa: E402
import time  # noqa: E402
import zipfile  # noqa: E402
P = os.path.join(T, "prog")
APP, VORHER, TDATEN = os.path.join(P, "tekk-maschine"), os.path.join(P, "tekk-maschine.vorher"), os.path.join(P, "tekkmaschine")
for ordner, v in ((APP, "2.0"), (VORHER, "1.0")):
    os.makedirs(ordner)
    for name, inhalt in (("VERSION", v + "\n"), ("maschine.py", f"# {v}\n")):
        with open(os.path.join(ordner, name), "w") as f:
            f.write(inhalt)
for ordner in (APP, VORHER):      # wie das echte install.sh: räumt .vorher weg, schiebt die laufende Fassung dorthin
    with open(os.path.join(ordner, "install.sh"), "w") as f:
        f.write('set -e\nSRC="$(cd "$(dirname "$0")" && pwd)"\nDEST="$TEST_ZIEL"\nrm -rf "$DEST.vorher"\nmv "$DEST" "$DEST.vorher"\n'
                'mkdir -p "$DEST"\ncp -r "$SRC"/. "$DEST"/\necho "Fertig!"\n')
os.makedirs(os.path.join(TDATEN, "updates"))
with open(os.path.join(TDATEN, "updates", "tekk-2.1.zip.teil"), "wb") as f:
    f.write(bytes(4000))
for v in ("1.5", "9.0"):
    with zipfile.ZipFile(os.path.join(TDATEN, "updates", f"tekk-{v}.zip"), "w") as zf:
        zf.writestr("tekkkeee-main/VERSION", v)
os.makedirs(os.path.join(P, ".tekk-update-abc"))
BB = os.path.join(T, "imres")
os.makedirs(os.path.join(BB, "seite", "zynthian"))
os.makedirs(os.path.join(BB, "seite.alt-20260101-120000"))
os.makedirs(os.path.join(BB, "seite.verworfen-20260101-110000"))
with open(os.path.join(BB, "seite", "zynthian", "VERSION"), "w") as f:
    f.write("1.1\n")
git = ["git", "-C", os.path.join(BB, "seite"), "-c", "user.name=t", "-c", "user.email=t@t"]
hat_git = shutil.which("git") is not None
if hat_git:
    for a in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "x"]):
        subprocess_call(git + a)
BEF = os.path.join(T, "imres-modus")
with open(BEF, "w") as f:
    f.write(f'#!/bin/bash\necho "SCHRITT 1/2 Lade"\necho "$1" > "{T}/barden-befehl"\n[ -f "{T}/barden-kaputt" ] && {{ echo "Kein Platz"; exit 1; }}\necho "SCHRITT 2/2 Fertig"\n')
os.chmod(BEF, 0o755)
os.environ["TEST_ZIEL"] = APP
z.APPS = {"tekk": dict(z.APPS["tekk"], app=APP, daten=TDATEN), "bardhero": dict(z.APPS["bardhero"], app=os.path.join(P, "bard-hero"), daten=os.path.join(P, "bardhero"))}
z.BARDEN, z.BARDEN_BEFEHL, z.APT_CACHE = BB, BEF, os.path.join(T, "apt")
z.subprocess.call = lambda a, **k: 1 if a[0] == "systemctl" else subprocess_call(a, **k)


def online(tekk="2.0", barden="0" * 40, zs=False):
    z._update.update(t=time.time(), daten={"zynsimple": {"installiert": "1", "online": "2" if zs else "1", "neu": zs}, "barden": {"online": barden},
                                           "internet": True, "apps": {"tekk": {"name": "Tekk-Maschine", "online": tekk},
                                                                      "bardhero": {"name": "Bard Hero", "online": "1.3"}}})


def warten(wer):
    for _ in range(100):
        if not z._app_lauf.get(wer):
            return
        time.sleep(0.1)


online()
u = get("/api/updates")
soll(u["apps"]["tekk"]["vorher"] == "1.0" and u["apps"]["bardhero"]["vorher"] is None, "Updates: vorige Version der Tekk-Maschine erkannt")
soll(u["barden"]["installiert"] and u["barden"]["version"] == "1.1" and u["barden"]["vorher"] == "20260101-120000", "Updates: Barden Beats mit Version und voriger Fassung")
if hat_git:
    soll(u["barden"]["neu"] and u["barden"]["stand"] and "barden" in u["offen"], "Updates: Barden Beats – Neues bei GitHub erkannt")
    hier = z._git_barden("rev-parse", "HEAD")
    online(barden=hier)
    soll(not get("/api/updates")["barden"]["neu"], "Updates: Barden Beats aktuell, wenn der Stand gleich ist")
liste = " ".join(u["reste"]["liste"])
soll("tekk-2.1.zip.teil" in liste and "tekk-1.5.zip" in liste and ".tekk-update-abc" in liste and "seite.verworfen" in liste, "Aufräumen: Reste gefunden")
soll("tekk-9.0.zip" not in liste, "Aufräumen: fertig geladene neuere Version bleibt (Installation fortsetzen)")
r = post("/api/update/aufraeumen", {})
da = os.listdir(os.path.join(TDATEN, "updates"))
soll(r.get("ok") and da == ["tekk-9.0.zip"] and not os.path.exists(os.path.join(P, ".tekk-update-abc"))
     and not os.path.exists(os.path.join(BB, "seite.verworfen-20260101-110000")) and os.path.isdir(os.path.join(BB, "seite.alt-20260101-120000")),
     "Aufräumen: nur die Reste sind weg")
soll(get("/api/updates")["reste"]["anzahl"] == 0, "Aufräumen: danach liegt nichts mehr herum")
r = post("/api/update", {"was": "barden"})
warten("barden")
soll(r.get("ok") and open(os.path.join(T, "barden-befehl")).read().strip() == "aktualisieren" and not z._app_lauf.get("barden/fehler"), "Barden Beats aktualisieren")
open(os.path.join(T, "barden-kaputt"), "w").close()
post("/api/update/zurueck", {"was": "barden"})
warten("barden")
soll(open(os.path.join(T, "barden-befehl")).read().strip() == "zurueck" and "Kein Platz" in z._app_lauf.get("barden/fehler", ""), "Barden Beats: vorige Version, Fehlergrund wird gezeigt")
os.remove(os.path.join(T, "barden-kaputt"))
online()
r = post("/api/update/zurueck", {"was": "tekk"})
warten("tekk")
u = get("/api/updates")
soll(r.get("ok") and u["apps"]["tekk"]["installiert"] == "1.0" and u["apps"]["tekk"]["vorher"] == "2.0" and not u["apps"]["tekk"]["fehler"],
     "Tekk-Maschine: vorige Version eingespielt, die neuere liegt jetzt als vorige da")
soll(not [n for n in os.listdir(P) if n.startswith(".tekk-zurueck-")], "Vorige Version: Arbeitsordner wieder weg")
soll("fehler" in post("/api/update/zurueck", {"was": "bardhero"}) and "fehler" in post("/api/update/zurueck", {"was": "x"}), "Vorige Version: ohne Sicherung abgelehnt")
gerufen = []
z.app_update = lambda wer: (gerufen.append(wer), z._app_lauf.pop(wer, None))
z.barden_lauf = lambda was: (gerufen.append("barden"), z._app_lauf.pop("barden", None))
online(tekk="3.0")
u = get("/api/updates")
soll(u["offen"][:1] == ["tekk"] and "bardhero" not in u["offen"], "Alles aktualisieren: nur Installiertes mit Neuem steht auf der Liste")
online(tekk="3.0", zs=True)
z.alle_aktualisieren(get("/api/updates")["offen"])
soll(gerufen[0] == "tekk" and not z._app_lauf.get("alle"), "Alles aktualisieren: der Reihe nach")
online(tekk="1.0")
z._update["daten"]["barden"]["online"] = z._git_barden("rev-parse", "HEAD") if hat_git else None
soll("aktuell" in post("/api/update", {"was": "alle"}).get("text", ""), "Alles aktualisieren: nichts offen")
z.subprocess.call = lambda *a, **k: 0
with open(z.ZS_JSON, "w") as f:
    json.dump({"pin": "1234"}, f)
try:
    urllib.request.urlopen(urllib.request.Request(BASIS + "/api/status", headers={"X-Forwarded-For": "x"}))
    soll(True, "PIN: vom Gerät selbst erlaubt")
except urllib.error.HTTPError:
    soll(False, "PIN: vom Gerät selbst erlaubt")
z.subprocess.call = subprocess_call
print("\nalles gut" if not probleme else f"\n{probleme} Problem(e)")
sys.exit(1 if probleme else 0)
