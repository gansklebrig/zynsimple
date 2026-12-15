#!/usr/bin/env python3
"""Test der Zynthian-Zentrale (dj/zentrale.py) ohne Zynthian: falsche Ordner, kleine Mixxx-Bibliothek, echter Webserver.
Aufruf: python3 tests/zentrale_test.py"""
import json
import os
import sqlite3
import sys
import tempfile
os.environ.setdefault("ZS_STEMS_LISTE", os.path.join(tempfile.mkdtemp(), "stems-liste.json"))   # nie die echte Liste
os.environ.setdefault("ZS_AUFTRITT", os.path.join(tempfile.mkdtemp(), "auftritt-modus"))       # nie die echte 🎤-Datei
_zg_t = tempfile.mkdtemp()                                                                     # gemeinsame Bibliothek: Testordner
os.environ.setdefault("ZG_DATEN", _zg_t)
os.environ.setdefault("ZG_EIGENES_WLAN", os.path.join(_zg_t, "eigenes-wlan.json"))
os.environ.setdefault("ZG_EIGENES_WLAN_STAND", os.path.join(_zg_t, "eigenes-wlan-stand.json"))
os.environ.setdefault("ZG_MIDI_WEG", os.path.join(_zg_t, "midi-weg.json"))
os.environ.setdefault("ZG_MIDI_AKTIV", os.path.join(_zg_t, "aktiv.json"))
os.environ.setdefault("ZG_CHECK_LOG", os.path.join(_zg_t, "check.log"))
os.environ.setdefault("ZS_UPDATE_PROTOKOLL", os.path.join(tempfile.mkdtemp(), "update.log"))    # nie ins Repo schreiben
os.environ.setdefault("ZS_UPDATE_INSTALL_LOG", os.path.join(tempfile.mkdtemp(), "update-install.log"))
import threading
import time
import urllib.parse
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

z.UPDATE_WARTEN_S = 60.0          # die Prüfungen unten wollen das Ergebnis der Update-Suche sehen (nicht „sucht noch“)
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
# ---- Im Hintergrund: Analyse und Stems von Hand pausieren (auf Zeit oder bis „Weitermachen“) ----
z.HAND_PAUSE = os.path.join(DJ, ".hintergrund-pause")
soll(get("/api/status")["hand_pause"] is None, "Pause: am Anfang läuft alles")
a = post("/api/analyse", {"was": "pause"})
soll(a.get("ok") and "pausiert" in a["text"] and get("/api/status")["hand_pause"] == {"bis": 0}, "Pause: bis „Weitermachen“")
a = post("/api/analyse", {"was": "pause-60"})
bis = get("/api/status")["hand_pause"]["bis"]
soll(a.get("ok") and 3500 < bis - time.time() < 3700, "Pause: 1 Stunde")
with open(z.HAND_PAUSE, "w") as f:
    f.write(str(int(time.time()) - 5))
soll(get("/api/status")["hand_pause"] is None, "Pause: abgelaufene Zeit zählt nicht mehr")
post("/api/analyse", {"was": "pause"})
a = post("/api/analyse", {"was": "weiter"})
soll(a.get("ok") and not os.path.exists(z.HAND_PAUSE) and get("/api/status")["hand_pause"] is None, "Pause: Weitermachen")
soll(post("/api/analyse", {"was": "weiter"}).get("ok"), "Pause: Weitermachen ohne Pause ist kein Fehler")
with open(os.path.join(HIER, "..", "dj", "www", "zentrale.html"), encoding="utf-8") as f:
    seite = f.read()
soll('id="an-pause"' in seite and "pause-60" in seite, "Pause: Knopf in der Seite")
import glob as _glob  # noqa: E402
import re as _re  # noqa: E402
_REPO = os.path.dirname(HIER)
_dialoge = {}
for _p in sorted(_glob.glob(os.path.join(_REPO, "*", "www", "*.html")) + _glob.glob(os.path.join(_REPO, "*", "*", "www", "*.html"))):
    _t = open(_p, encoding="utf-8").read()
    _treffer = [n for n, z in enumerate(_t.splitlines(), 1) if _re.search(r"(?<![\w$])(confirm|alert|prompt)\s*\(", z)]
    if _treffer:
        _dialoge[os.path.relpath(_p, _REPO)] = _treffer
soll(not _dialoge and len(_glob.glob(os.path.join(_REPO, "*", "www", "*.html"))) >= 2,
     f"alle www-Seiten: keine Rückfrage-Dialoge confirm()/alert()/prompt() – zweimal tippen bzw. Feld in der Zeile {_dialoge}")
soll("confirm(" not in seite and "alert(" not in seite and "prompt(" not in seite, "Zentrale-Seite: keine Rückfrage-Dialoge (zweimal tippen statt confirm)")
soll('id="pl-name-neu"' in seite and "pl-name-ok" in seite, "Playlist umbenennen: Name direkt in der Zeile mit ✓")

# ---- Nacht-Analyse abbrechen: Nacht-Modus aus, „danach ausschalten“ und ein laufender Countdown abgesagt ----
z.NACHT, z.NACHT_WAHL, z.NACHT_AUS_GLEICH = os.path.join(DJ, ".nacht-analyse"), os.path.join(DJ, ".nacht-ausschalten"), os.path.join(T, "nacht-aus")
post("/api/analyse", {"was": "nacht"})
post("/api/analyse", {"was": "danach-alles"})
st_ = get("/api/status")
soll(st_["nacht_analyse"] and st_["nacht_aus"] == "alles", "Nacht-Analyse: an, danach ausschalten gewählt")
with open(z.NACHT_AUS_GLEICH, "w") as f:
    f.write(str(time.time() + 120))
a = post("/api/analyse", {"was": "nacht-aus"})
st_ = get("/api/status")
soll(a.get("ok") and "beendet" in a["text"] and "Ausschalten abgesagt" in a["text"], "Nacht-Analyse: abgebrochen, Meldung nennt das abgesagte Ausschalten")
soll(not st_["nacht_analyse"] and not st_["nacht_countdown"] and st_["nacht_aus"] == "" and not os.path.exists(z.NACHT_AUS_GLEICH),
     "Nacht-Analyse: Modus, Wahl und Countdown sind weg")
soll(post("/api/analyse", {"was": "nacht-aus"}).get("ok"), "Nacht-Analyse: zweimal beenden ist kein Fehler")
soll("■ Nacht-Analyse beenden" in seite, "Nacht-Analyse: Knopf heißt beim Laufen „beenden“")

# ---- Bandcamp und WLAN: Seiten da, ohne Anmeldung bzw. ohne NetworkManager klare Auskunft statt Fehler ----
z.bc.ORDNER = os.path.join(T, "bc")
for n_ in ("KONTO", "SAMMLUNG", "AUFTRAEGE", "GELADEN", "STAND", "SPERRE", "TEIL", "PLAYLISTS", "PL_OFFEN", "PL_WAHL"):
    setattr(z.bc, n_, os.path.join(z.bc.ORDNER, os.path.basename(getattr(z.bc, n_))))
z.bc.MUSIK = M
b = get("/api/bandcamp?sammlung=1")
soll(b["konto"]["angemeldet"] is False and b["sammlung"]["gesamt"] == 0 and "flac" in b["formate"], "Bandcamp: Stand ohne Anmeldung")
soll("anmelden" in post("/api/bandcamp", {"was": "laden", "ids": [1]}).get("fehler", ""), "Bandcamp: laden ohne Anmeldung → Hinweis")
soll("identity" in post("/api/bandcamp", {"was": "anmelden", "keks": "quatsch"}).get("fehler", ""), "Bandcamp: Unsinn als Keks abgelehnt")
soll(not os.path.exists(z.bc.KONTO), "Bandcamp: nichts gespeichert")
# Bandcamp-Playlist im DJ-Pult anlegen: Titel in der Bibliothek suchen, Reihenfolge wie bei Bandcamp, Fehlendes nachziehen
z.bc._schreiben(z.bc.PL_OFFEN, [{"id": 900, "name": "Abend", "gefunden": 0, "titel": [
    {"kuenstler": "Ganz Wer Anders", "titel": "Lied 2", "album": "Album"},        # nur über Album + Titel zu finden
    {"kuenstler": "Noch Nicht", "titel": "Kommt Später", "album": "Neu"},
    {"kuenstler": "BAND", "titel": "lied 1", "album": ""}]}])                      # über Künstler + Titel
mixxx["laeuft"] = True
soll(z.bandcamp_playlists_anlegen() == 0, "Bandcamp-Playlist: nichts anfassen, solange Mixxx läuft")
mixxx["laeuft"] = False
z.bandcamp_playlists_anlegen()
c = sqlite3.connect(DB)
pid = c.execute("SELECT id FROM Playlists WHERE name = 'Abend'").fetchone()
soll(pid and [r[0] for r in c.execute("SELECT track_id FROM PlaylistTracks WHERE playlist_id = ? ORDER BY position", pid)] == [2, 1],
     "Bandcamp-Playlist: im DJ-Pult angelegt, gefundene Titel in der richtigen Reihenfolge")
soll(z.bc._lesen(z.bc.PL_OFFEN, [])[0]["gefunden"] == 2, "Bandcamp-Playlist: bleibt vorgemerkt, solange ein Titel fehlt")
neu_pfad = os.path.join(M, "Noch Nicht", "Neu", "Noch Nicht - Neu - 03 Kommt Später.mp3")
c.execute("INSERT INTO track_locations (id, location, filename, directory, filesize) VALUES (9,?,?,?,1)", (neu_pfad, os.path.basename(neu_pfad), os.path.dirname(neu_pfad)))
c.execute("INSERT INTO library (id, artist, title, album, location) VALUES (9, '', '', '', 9)")      # eingelesen, aber ohne Tags
c.commit()
z.bandcamp_playlists_anlegen()
soll([r[0] for r in c.execute("SELECT track_id FROM PlaylistTracks WHERE playlist_id = ? ORDER BY position", pid)] == [2, 9, 1],
     "Bandcamp-Playlist: nach dem Einlesen vollständig (auch ohne Tags, über den Dateinamen)")
soll(z.bc._lesen(z.bc.PL_OFFEN, ["x"]) == [], "Bandcamp-Playlist: Vormerkung erledigt")
c.execute("DELETE FROM PlaylistTracks WHERE playlist_id = ?", pid)
c.execute("DELETE FROM Playlists WHERE id = ?", pid)
c.execute("DELETE FROM library WHERE id = 9")
c.execute("DELETE FROM track_locations WHERE id = 9")
c.commit()
c.close()
soll("anmelden" in post("/api/bandcamp", {"was": "playlist", "playlist": 900}).get("fehler", ""), "Bandcamp-Playlist: ohne Anmeldung → Hinweis")
# Filter „♫ Playlists“: nur die Titel der gewählten Playlist; die Playlists bleiben über Abrufe, Befehle und Neustarts erhalten
z.bc._schreiben(z.bc.SAMMLUNG, {"geholt": 1, "eintraege": [
    {"id": 1, "kuenstler": "Band", "titel": "Album", "art": "album", "laden": "x"},
    {"id": 2, "kuenstler": "Andere", "titel": "Fehlt Noch", "art": "album", "laden": "x"}]})
z.bc._schreiben(z.bc.PLAYLISTS, {"geholt": 1700000000, "fehler": "", "hinweis": "", "playlists": [
    {"id": 900, "name": "Abend", "titel": [{"id": 11, "titel": "Lied 1", "kuenstler": "Band", "album_id": 1, "album": "Album"},
                                           {"id": 12, "titel": "Neu", "kuenstler": "Andere", "album_id": 2, "album": "Fehlt Noch"}]},
    {"id": 901, "name": "Morgen", "titel": [{"id": 13, "titel": "Ohne", "kuenstler": "X", "album_id": 77, "album": "Y"}]}]})
b = get("/api/bandcamp?sammlung=1")
soll([p_["name"] for p_ in b["playlists"]["playlists"]] == ["Abend", "Morgen"], "Bandcamp-Playlists: mit der Sammlung geliefert")
pt = get("/api/bandcamp/playlist?id=900")
soll([(t["titel"], t["stand"]) for t in pt["titel"]] == [("Lied 1", "da"), ("Neu", "fehlt")], "Playlist-Filter: nur deren Titel, mit Stand da/fehlt")
soll([t["titel"] for t in get("/api/bandcamp/playlist?id=901")["titel"]] == ["Ohne"], "Playlist-Filter: andere Playlist → andere Titel")
leicht = get("/api/bandcamp")
soll("playlists" not in leicht and leicht["playlists_geholt"] == 1700000000, "Bandcamp: kurzer Abruf meldet, wann die Playlists geholt wurden")
post("/api/bandcamp", {"was": "playlist", "playlist": 900})
post("/api/bandcamp", {"was": "neu"})
soll(len(get("/api/bandcamp?sammlung=1")["playlists"]["playlists"]) == 2, "Bandcamp-Playlists: bleiben nach weiteren Abrufen und Befehlen")
z._bc_pl.clear()
z._bc_pl["t"] = 0                                       # wie nach einem Neustart der Zentrale: alles kommt aus der Datei
soll(len(get("/api/bandcamp?sammlung=1")["playlists"]["playlists"]) == 2, "Bandcamp-Playlists: überstehen einen Neustart der Zentrale")
for p_ in (z.bc.SAMMLUNG, z.bc.PLAYLISTS):
    os.remove(p_)
soll('<option value="pl">♫ Playlists</option>' in seite and 'id="bc-pl-wahl"' in seite and 'id="bc-pl-ganz-holen"' in seite
     and 'id="bc-pl-karte"' not in seite, "Bandcamp: Filter „♫ Playlists“ mit Playlist-Wahl statt eigener Karte")
soll("if (!d.playlists && BC) d.playlists = BC.playlists;" in seite, "Bandcamp: kurzer Abruf löscht die Playlists in der Seite nicht")
soll('bcMerk("bc-filter"' in seite and 'bcMerk("bc-playlist"' in seite, "Bandcamp: Filter und Playlist werden gemerkt")

z.wlan.da = lambda: False
soll(get("/api/wlan")["da"] is False, "WLAN: ohne NetworkManager klare Auskunft")
z.wlan.da = lambda: True
z.wlan._nm = lambda *a, zeit=20: (0, "Heim:uuid-1:802-11-wireless:yes:3:yes\n") if a[-2:] == ("con", "show") else (0, "Heim\ninfrastructure\n0\n")
w = get("/api/wlan")
soll(w["da"] and w["netze"][0]["name"] == "Heim" and w["netze"][0]["hartnaeckig"], "WLAN: gespeicherte Netze")
soll("gerade verbunden" in post("/api/wlan", {"was": "loeschen", "netz": "uuid-1"}).get("fehler", ""), "WLAN: verbundenes Netz bleibt")
soll(all(x in seite for x in ('id="s-bandcamp"', 'id="s-wlan"', 'data-s="bandcamp"', 'data-s="wlan"')), "Bandcamp und WLAN: Seiten in der Zentrale")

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
lied1 = os.path.realpath(os.path.join(M, "Band", "Album", "Lied 1.mp3"))
soll(z.stems_liste.lesen() == [lied1] and not os.listdir(os.path.join(M, "Stems erzeugen")) if os.path.isdir(os.path.join(M, "Stems erzeugen")) else z.stems_liste.lesen() == [lied1],
     "Stems eingereiht – in die Liste, nicht als zweite Datei in „Stems erzeugen“ (das DJ-Pult las sie doppelt ein)")
z.STEMS_GEMERKT = os.path.join(T, "stems-gemerkt.json")
r = post("/api/musik/stems", {"pfade": ["Band/Album/Lied 1.mp3"]})
soll("0 Titel neu" in r.get("text", "") and "1 warten schon" in r.get("text", ""), "nochmal einreihen: sagt, dass er schon wartet")
ziel1 = lied1
with open(z.STEMS_GEMERKT, "w") as f:
    json.dump({ziel1 + "|5003|1": {"fehler": "Demucs: kaputt"}}, f)
r = post("/api/musik/stems", {"pfade": ["Band/Album/Lied 1.mp3"]})
soll("noch einmal" in r.get("text", "") and not json.load(open(z.STEMS_GEMERKT)), "gescheiterte Titel kommen noch einmal dran")
r = post("/api/stems", {"was": "alle"})
soll(any(p.endswith("Lied 2.mp3") for p in z.stems_liste.lesen()) and "braucht etwa" in r.get("text", ""),
     "ganze Bibliothek eingereiht, mit Platzbedarf: " + r.get("text", ""))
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
z._zynsimple_update_los = lambda: gerufen.append("zynsimple") or "los"      # nie wirklich von GitHub laden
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
# ---- DNS-Rebinding / fremde Seiten: jede ändernde Anfrage braucht einen Host aus dem eigenen Netz ----
import http.client  # noqa: E402


def roh_anfrage(methode, pfad, kopf, daten=b"{}"):
    c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=10)
    c.putrequest(methode, pfad, skip_host=True)
    for k, v in dict({"Content-Type": "application/json", "Content-Length": str(len(daten))}, **kopf).items():
        c.putheader(k, v)
    c.endheaders()
    c.send(daten)
    r = c.getresponse()
    try:
        j = json.loads(r.read() or b"{}")
    except ValueError:
        j = {}
    c.close()
    return r.status, j


for methode in ("POST", "PUT"):
    st, j = roh_anfrage(methode, "/api/pin", {"Host": "boese.example:8091"}, b'{"pin": "1"}')
    soll(st == 403 and "Host" in j.get("fehler", ""), f"Rebinding: {methode} mit fremdem Host → 403")
st, j = roh_anfrage("GET", "/api/sicherung/neu", {"Host": "zynthian.boese.example"}, b"")
soll(st == 403, "Rebinding: ändernder GET (Sicherung anlegen) mit fremdem Host → 403")
st, j = roh_anfrage("GET", "/api/status", {"Host": "zynthian.boese.example"}, b"")
soll(st == 200, "Rebinding: reines Lesen ist davon nicht betroffen")
st, j = roh_anfrage("POST", "/api/pin", {"Host": "192.168.1.5:8091", "Origin": "http://boese.example"}, b'{"pin": "1"}')
soll(st == 403 and "Fremde" in j.get("fehler", ""), "Rebinding: fremde Seite (Origin) → 403")
erlaubt = ["192.168.1.5:8091", "[fe80::1]:8091", "zynthian.local:8091", "zynthian", "zynthian:8091", "zynthian.fritz.box",
           "zynthian.tail1234.ts.net", "100.101.2.3:8091"]
ok = True
for h in erlaubt:                                      # die Zentrale-App (android/) lädt über IP oder *.ts.net
    st, j = roh_anfrage("POST", "/api/pin", {"Host": h, "Origin": "http://" + h}, b'{"pin": "1"}')
    ok = ok and st == 400 and "4 bis 12" in j.get("fehler", "")
soll(ok, "Rebinding: IP, *.local, Name ohne Punkt, *.fritz.box, *.ts.net und gleiche Origin gehen durch")
st, j = roh_anfrage("POST", "/api/pin", {"Host": "zynthian.boese.box"}, b'{"pin": "1"}')
soll(st == 403, "Rebinding: „.box“ allein zählt nicht")

# ---- PIN der Zentrale setzen (System & Updates → „Einstellungen: PIN“) ----
with open(z.ZS_JSON, "w") as f:
    json.dump({"lautstaerke": 7}, f)
soll("4 bis 12" in post("/api/pin", {"pin": "12"}).get("fehler", ""), "PIN setzen: zu kurz → abgelehnt")
r = post("/api/pin", {"pin": "4711"})
gespeichert = json.load(open(z.ZS_JSON))
soll(r.get("ok") and gespeichert.get("pin") == "4711" and gespeichert.get("lautstaerke") == 7 and get("/api/status")["pin"],
     "PIN setzen: steht in zynsimple.json, andere Einstellungen bleiben")
r = post("/api/pin", {"pin": ""})
soll(r.get("ok") and json.load(open(z.ZS_JSON)).get("pin") == "" and "gesperrt" in r["text"], "PIN entfernen: Terminal-Hinweis")
soll("PIN-Einstellung" in urllib.request.urlopen(BASIS + "/").read().decode() and 'id="k-pin"' in
     urllib.request.urlopen(BASIS + "/").read().decode(), "PIN: Karte und Link aus dem Notfall auf der Seite")
with open(z.ZS_JSON, "w") as f:
    json.dump({"pin": "1234"}, f)
try:
    urllib.request.urlopen(urllib.request.Request(BASIS + "/api/status", headers={"X-Forwarded-For": "x"}))
    soll(True, "PIN: vom Gerät selbst erlaubt")
except urllib.error.HTTPError:
    soll(False, "PIN: vom Gerät selbst erlaubt")



class PinSchein:                                       # erlaubt() ohne Server, von einer anderen Adresse im Heimnetz
    def __init__(self, kopf="", pfad="/api/status"):
        self.client_address, self.headers, self.path = ("192.168.1.20", 1), {"X-Zynsimple-Pin": kopf} if kopf else {}, pfad


soll(z.Handler.erlaubt(PinSchein("1234")) and z.Handler.erlaubt(PinSchein(pfad="/api/status?pin=1234"))
     and not z.Handler.erlaubt(PinSchein("1235")) and not z.Handler.erlaubt(PinSchein("123")) and not z.Handler.erlaubt(PinSchein()),
     "PIN: richtig (Kopf oder ?pin=) ja, falsch/kürzer/fehlend nein")
soll("hmac.compare_digest" in open(z.__file__, encoding="utf-8").read().split("def erlaubt(self):")[1].split("def daten")[0],
     "PIN: Vergleich in fester Zeit (hmac.compare_digest)")

# ---- „Alle gespeicherten Meldungen senden“: alte und schon gesendete Protokolle gebündelt an ein nachgestelltes GitHub ----
import base64  # noqa: E402
import time  # noqa: E402
from http.server import BaseHTTPRequestHandler  # noqa: E402

empfangen = {}


class Github(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_PUT(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        empfangen[urllib.request.unquote(self.path)] = base64.b64decode(d["content"])
        self.send_response(201)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")


gh = ThreadingHTTPServer(("127.0.0.1", 0), Github)
threading.Thread(target=gh.serve_forever, daemon=True).start()
W = os.path.join(T, "daten")
os.makedirs(os.path.join(W, "tekkmaschine", "berichte", "offen"))
os.makedirs(os.path.join(W, "tekkmaschine", "berichte", "gesendet"))
os.makedirs(os.path.join(W, "zynsimple"))
os.makedirs(z.DIAG, exist_ok=True)
with open(os.path.join(z.DIAG, "absturz-alt.txt"), "w") as f:
    f.write("ALTER-ABSTURZ vor der Einrichtung\n")
with open(os.path.join(z.DIAG, ".hochgeladen.json"), "w") as f:      # gilt als längst gesendet – „alles“ nimmt ihn trotzdem mit
    json.dump({"absturz-alt.txt": int(os.path.getmtime(os.path.join(z.DIAG, "absturz-alt.txt")))}, f)
with open(os.path.join(W, "tekkmaschine", "berichte", "gesendet", "haenger.txt"), "w") as f:
    f.write("TEKK-HAENGER\n")
with open(os.path.join(W, "tekkmaschine", "berichte", "offen", "ton.txt"), "w") as f:
    f.write("TEKK-TON-WEG\n")
with open(os.path.join(W, "tekkmaschine", "ton.log"), "w") as f:
    f.write("TON-PROTOKOLL " + "x" * 900000 + " ENDE-TON\n")              # groß: kommt ganz an, in Stücken
with open(os.path.join(W, "zynsimple", "wache.log"), "w") as f:
    f.write("WACHE-ZEILE\n")
z.DIAG_KONF = os.path.join(W, "zynsimple", "diagnose.json")
os.environ.update(ZS_DIAG_WURZEL=W, ZS_DIAG_KONF=z.DIAG_KONF, ZS_DIAG_ORDNER=z.DIAG, ZS_DIAG_WACHE=os.path.join(W, "zynsimple", "wache.log"),
                  ZS_DIAG_SPERRE=os.path.join(T, "diagnose.lock"), ZS_DIAG_API=f"http://127.0.0.1:{gh.server_port}")
soll("fehler" in post("/api/diagnose/alles", {}), "Alles senden: ohne Einrichtung abgelehnt")
with open(z.DIAG_KONF, "w") as f:
    json.dump({"repo": "x/alt", "token": "alt"}, f)
os.chmod(z.DIAG_KONF, 0o644)                                     # ältere Fassung mit zu lockeren Rechten
z.diag_konf_schreiben("x/diagnose", "github_pat_" + "a" * 30)
soll(os.stat(z.DIAG_KONF).st_mode & 0o777 == 0o600 and json.load(open(z.DIAG_KONF))["repo"] == "x/diagnose",
     "Diagnose-Schlüssel: immer nur für root lesbar (0600), auch wenn die alte Datei 0644 war")
st = get("/api/diagnose")["alles"]
soll(st["dateien"] == 5 and st["bytes"] > 900000, f"Alles senden: zählt, was gespeichert ist ({st['dateien']} Dateien)")
r = post("/api/diagnose/alles", {})
soll(r.get("ok"), "Alles senden: gestartet")
for _ in range(100):
    st = get("/api/diagnose")["alles"]
    if not st["laeuft"]:
        break
    time.sleep(0.1)
alles = b"".join(v for k, v in sorted(empfangen.items()) if "/teil-" in k)
inhalt = next((v.decode() for k, v in empfangen.items() if k.endswith("/inhalt.txt")), "")
soll(not st["laeuft"] and not st["fehler"] and st["ergebnis"].startswith("Fertig! 5 Dateien"), f"Alles senden: fertig gemeldet ({st['ergebnis'][:60]})")
soll(all(k.startswith("/repos/x/diagnose/contents/") and "/alles-" in k for k in empfangen), "Alles senden: ein eigener Ordner im Repository")
soll(all(t in alles for t in (b"ALTER-ABSTURZ", b"TEKK-HAENGER", b"TEKK-TON-WEG", b"WACHE-ZEILE", b"ENDE-TON")), "Alles senden: alte, offene und schon gesendete Meldungen sind dabei")
soll(b"TON-PROTOKOLL" in alles and b"ENDE-TON" in alles and alles.count(b"x") >= 900000 and all(len(v) <= 900 * 1024 for v in empfangen.values())
     and "Tekk-Maschine/ton.log · Stück 1/" in inhalt,
     "Alles senden: große Protokolle ganz (in Stücken, seit 11.50 nicht mehr nur das Ende), kein Teil zu groß")
soll("Diagnose/absturz-alt.txt" in inhalt and "Tekk-Maschine/berichte/gesendet/haenger.txt" in inhalt, "Alles senden: inhalt.txt nennt jede Datei")
soll(not os.path.exists(os.path.join(z.DIAG, "absturz-alt.txt")) and not os.path.exists(os.path.join(W, "tekkmaschine", "berichte", "offen", "ton.txt"))
     and not os.path.exists(os.path.join(W, "tekkmaschine", "berichte", "gesendet", "haenger.txt")), "Alles senden: die gesendeten Berichte sind vom Gerät gelöscht")
soll(os.path.exists(os.path.join(W, "tekkmaschine", "ton.log")) and os.path.getsize(os.path.join(W, "tekkmaschine", "ton.log")) == 0
     and os.path.getsize(os.path.join(W, "zynsimple", "wache.log")) == 0, "Alles senden: laufende Protokolle bleiben als Datei, sind aber geleert")
soll("aufgeräumt: 3 gelöscht, 2 Protokolle geleert" in st["ergebnis"] and os.path.exists(z.DIAG_KONF) and json.load(open(os.path.join(z.DIAG, ".hochgeladen.json"))) == {},
     f"Alles senden: meldet, was aufgeräumt wurde – Einstellungen bleiben ({st['ergebnis'][-70:]})")
gh.shutdown()
gh.server_close()
empfangen.clear()
with open(os.path.join(z.DIAG, "absturz-neu.txt"), "w") as f:
    f.write("NEUER-ABSTURZ\n")
post("/api/diagnose/alles", {})
for _ in range(400):
    st = get("/api/diagnose")["alles"]
    if not st["laeuft"]:
        break
    time.sleep(0.1)
soll(st["fehler"] and "Abgebrochen" in st["ergebnis"], f"Alles senden: ohne Verbindung sauber abgebrochen ({st['ergebnis'][:50]})")
soll(os.path.exists(os.path.join(z.DIAG, "absturz-neu.txt")), "Alles senden: bricht es ab, wird nichts gelöscht")

# ---- Klang-Pack vom Rechner (ohne GitHub): Plan → Stücke hochladen → einlesen; Vermessen: Liste → ganze Dateien ----
PD = os.path.join(T, "tekkmaschine")
EIN = os.path.join(PD, "samples", "pack", "eingang")
os.makedirs(os.path.join(PD, "samples", "pack"))
falsch = os.path.join(T, "pack.py")                          # steht für das Werkzeug der Tekk-Maschine (dort eigens getestet)
with open(falsch, "w", encoding="utf-8") as f:
    f.write("""import json, os, sys
E = os.path.join(os.environ["TM_DATEN"], "samples", "pack", "eingang")
was = sys.argv[1]
if was == "--stand":
    print(json.dumps({"gesamt": 2, "fertig": len([n for n in os.listdir(os.path.dirname(E)) if n.endswith(".wav")]), "eingerichtet": False, "laeuft": False,
                      "text": "", "fehler": "", "wartet": len(os.listdir(E)) if os.path.isdir(E) else 0}))
elif was == "--plan":
    print(json.dumps({"gesamt": 2, "klaenge": [{"name": "perc Zen 1", "quelle": "Pack/a.wav", "ab": 44, "bytes": 100}, {"name": "hat Zen 1", "quelle": "Pack/b.wav", "ab": 10, "bytes": 50}]}))
elif was == "--stueck":
    print(os.path.join(E, sys.argv[2] + ".roh") if sys.argv[2] in ("perc Zen 1", "hat Zen 1") else "")
elif was == "--einlesen":
    n = 0
    for x in sorted(os.listdir(E)):
        os.replace(os.path.join(E, x), os.path.join(os.path.dirname(E), x[:-4] + ".wav")); n += 1
    os.rmdir(E)
    print(f"{n} Klänge neu")
elif was == "--liste":
    d = json.load(sys.stdin)
    os.makedirs(E, exist_ok=True)
    open(os.path.join(E, "liste.json"), "w").write("{}")
    print(json.dumps({"brauche": [x["pfad"] for x in d if x["pfad"].endswith(".wav")], "bytes": 1, "andere": 0}))
elif was == "--vermessen":
    open(os.path.join(os.path.dirname(E), "vermessen-lief"), "w").write("ja")
""")
z.PACK_SKRIPT, z.PACK_DATEN = falsch, PD
pl = post("/api/klangpack", {"was": "plan"})
soll(pl.get("ok") and len(pl["klaenge"]) == 2 and pl["klaenge"][0]["bytes"] == 100, "Klang-Pack: der Plan kommt beim Browser an")
r1 = post("/api/klangpack/hoch?name=" + urllib.parse.quote("perc Zen 1"), None, "PUT", bytes(range(100)))
r2 = post("/api/klangpack/hoch?name=" + urllib.parse.quote("../../boese"), None, "PUT", b"x" * 10)
r3 = post("/api/klangpack/hoch?name=" + urllib.parse.quote("hat Zen 1"), None, "PUT", b"y" * 50)
soll(r1.get("ok") and r3.get("ok") and "fehler" in r2 and sorted(os.listdir(EIN)) == ["hat Zen 1.roh", "perc Zen 1.roh"], "Klang-Pack: Stücke landen im Eingang, fremde Namen werden abgewiesen")
soll(open(os.path.join(EIN, "perc Zen 1.roh"), "rb").read() == bytes(range(100)) and get("/api/diagnose")["klangpack"]["wartet"] == 2, "Klang-Pack: die Bytes kommen unverändert an")
r = post("/api/klangpack", {"was": "einlesen"})
soll(r.get("ok") and "2 Klänge" in r["text"] and not os.path.exists(EIN), f"Klang-Pack: einlesen ({r.get('text')})")
r = post("/api/klangpack/hoch?nr=0", None, "PUT", b"z" * 20)
soll("fehler" in r, "Vermessen: ohne Liste wird keine ganze Datei angenommen")
r = post("/api/klangpack", {"was": "liste", "dateien": [{"pfad": "Pack/a.wav", "bytes": 2000}, {"pfad": "Pack/lies.txt", "bytes": 5}]})
soll(r.get("ok") and r["brauche"] == ["Pack/a.wav"], "Vermessen: das Gerät sagt, welche Dateien es ganz braucht")
r = post("/api/klangpack/hoch?nr=0", None, "PUT", b"RIFF" + bytes(1996))
for _ in range(50):
    if os.path.exists(os.path.join(PD, "samples", "pack", "vermessen-lief")):
        break
    time.sleep(0.1)
soll(r.get("ok") and os.path.getsize(os.path.join(EIN, "0.wav")) == 2000 and os.path.exists(os.path.join(PD, "samples", "pack", "vermessen-lief")),
     "Vermessen: die Datei kommt an und das Vermessen wurde gestartet")
seite = urllib.request.urlopen(BASIS + "/").read().decode()
soll("kp-ordner" in seite and "webkitdirectory" in seite and "Pack neu vermessen" in seite, "Klang-Pack: die Seite hat Ordner-Wahl und Vermessen")

# ---- Programme entfernen (Daten bleiben) ----
_EA = tempfile.mkdtemp()
_eapp, _edat = os.path.join(_EA, "bard-hero"), os.path.join(_EA, "bardhero")
for _d in (_eapp, _eapp + ".vorher", _edat):
    os.makedirs(_d)
open(os.path.join(_eapp, "VERSION"), "w").write("1.5")
open(os.path.join(_edat, "einstellungen.json"), "w").write("{}")
_alt_apps = z.APPS
z.APPS = dict(z.APPS, bardhero=dict(z.APPS["bardhero"], app=_eapp, daten=_edat))
_sc = []
_text = z.app_entfernen("bardhero", systemctl=lambda *a: (_sc.append(a), 0 if a[0] == "is-active" else 0)[1])
soll(not os.path.exists(_eapp) and not os.path.exists(_eapp + ".vorher") and os.path.exists(os.path.join(_edat, "einstellungen.json")),
     "Entfernen: Programm und vorige Fassung weg, Daten bleiben")
soll(("stop", "bard-hero.service") in _sc and ("start", "--no-block", "zynthian.service") in _sc and "Daten bleiben" in _text,
     "Entfernen: lief es gerade, geht es zurück ins Mischpult")
soll("nicht installiert" in z.app_entfernen("bardhero", systemctl=lambda *a: 1), "Entfernen: zweimal tippen schadet nicht")
soll("fehler" in post("/api/update/entfernen", {"was": "zynsimple"}), "Entfernen: ZynSimple selbst lässt sich hier nicht entfernen")
z.APPS = _alt_apps
soll("data-entfernen" in urllib.request.urlopen(BASIS + "/").read().decode(), "Entfernen: Knopf auf der Seite")

# MIDI-Weg und Bühnen-Check (zyngemeinsam API 2)
mwd = get("/api/midiweg")
soll(mwd["da"] and [x["name"] for x in mwd["bild"]["links"]][:3] == ["Handpan", "Keytar", "TR-8S"]
     and any(li["art"] == "thru" for li in mwd["bild"]["linien"]), "MIDI-Weg: Bild mit Geräten und Thru-Linie")
soll(any(v["id"] == "beatstep" for v in mwd["bild"]["verborgen"]), "MIDI-Weg: BeatStep ohne Aktivität ausgeblendet")
soll(len(mwd["bild"]["takt_schalter"]) == 3 and mwd["bild"]["takt_schalter"][0]["text"] == "TR-8S gibt den Takt",
     "MIDI-Weg: Takt-Schalter mit drei Stellungen")
_a = mwd.get("auswahl", {}).get("quelle:keytar") or {}
soll(len(_a.get("optionen", [])) == 18 and [z["schluessel"] for z in _a.get("zusatz", [])] == ["eingang", "anpinnen", "verbergen"]
     and mwd["auswahl"]["ziel:streichfett"]["optionen"][0]["text"] == "wie gekommen", "MIDI-Weg: Auswahlblatt-Daten mitgeliefert")
soll(post("/api/midiweg", {"was": "kanal", "ref": "quelle:keytar", "wert": 9}).get("ok")
     and get("/api/midiweg")["auswahl"]["quelle:keytar"]["wert"] == 9, "MIDI-Weg: Kanal aus dem Raster setzen")
post("/api/midiweg", {"was": "kanal", "ref": "quelle:keytar", "wert": 0})
soll("fehler" in post("/api/midiweg", {"was": "kanal", "ref": "quelle:../x", "wert": 1})
     and "fehler" in post("/api/midiweg", {"was": "kanal", "ref": "quelle:keytar", "wert": 99}), "MIDI-Weg: Unsinn abgelehnt")
post("/api/midiweg", {"was": "zusatz", "ref": "quelle:beatstep", "schluessel": "anpinnen"})
soll("BeatStep Pro" in [x["name"] for x in get("/api/midiweg")["bild"]["links"]], "MIDI-Weg: anpinnen holt den BeatStep ins Bild")
post("/api/midiweg", {"was": "zusatz", "ref": "quelle:beatstep", "schluessel": "anpinnen"})
post("/api/midiweg", {"was": "zusatz", "ref": "quelle:keytar", "schluessel": "verbergen"})
soll("Keytar" not in [x["name"] for x in get("/api/midiweg")["bild"]["links"]], "MIDI-Weg: verbergen")
post("/api/midiweg", {"was": "alle"})
soll(len(get("/api/midiweg")["bild"]["links"]) >= 4, "MIDI-Weg: alle Geräte zeigen")
post("/api/midiweg", {"was": "alle"})
post("/api/midiweg", {"was": "zusatz", "ref": "quelle:keytar", "schluessel": "verbergen"})
post("/api/midiweg", {"was": "zusatz", "ref": "quelle:handpan", "schluessel": "eingang"})
soll(get("/api/midiweg")["auswahl"]["quelle:handpan"]["zusatz"][0]["wert"].startswith("USB"), "MIDI-Weg: Eingang der Handpan wählen")
for _ in range(8):
    if get("/api/midiweg")["auswahl"]["quelle:handpan"]["zusatz"][0]["wert"] == "DIN":
        break
    post("/api/midiweg", {"was": "zusatz", "ref": "quelle:handpan", "schluessel": "eingang"})
for _m in ("app", "aus", "extern"):
    post("/api/midiweg", {"was": "takt", "modus": _m})
    soll(get("/api/midiweg")["takt"]["modus"] == _m, f"MIDI-Weg: Takt-Schalter {_m}")
soll("fehler" in post("/api/midiweg", {"was": "takt", "modus": "laut"}), "MIDI-Weg: falsche Takt-Stellung abgelehnt")
soll('id="d-mw"' in seite and "data-mwtakt" in seite and "mwBlatt" in seite and "mw-alle" in seite,
     "MIDI-Weg: Kanal-Raster, Takt-Schalter und „alle Geräte zeigen“ in der Seite")
_tk = mwd["takt"]["modus"]
r = post("/api/midiweg", {"was": "weiter", "schluessel": "takt"})
soll(r.get("ok") and get("/api/midiweg")["takt"]["modus"] != _tk, "MIDI-Weg: Takt-Quelle umstellen")
post("/api/midiweg", {"was": "weiter", "schluessel": "takt"}); post("/api/midiweg", {"was": "weiter", "schluessel": "takt"})
soll("fehler" in post("/api/midiweg", {"was": "weiter", "schluessel": "../x"}), "MIDI-Weg: unbekannte Zeile abgelehnt")
soll(post("/api/midiweg", {"was": "check"}).get("ok") and "check" in get("/api/midiweg"), "Bühnen-Check: startet, Stand abrufbar")
soll('id="s-midiweg"' in seite and 'data-s="midiweg"' in seite and "mwSvg" in seite, "MIDI-Weg: Seite in der Zentrale")
# ---- „Probe mitschreiben“: Schalter, Bericht ansehen und als Text holen (ohne Internet)
_p = get("/api/probe")
soll(_p.get("da") and not _p["stand"]["an"] and _p["max_min"] == 120, "Probe: Stand abrufbar, aus, höchstens 2 Stunden")
soll(post("/api/probe", {"was": "umschalten"}).get("ok") and get("/api/probe")["stand"]["an"], "Probe: einschalten aus der Zentrale")
_p = get("/api/probe")
soll(_p["liste"] and _p["liste"][0]["laeuft"] and _p["bericht"] and len(_p["bericht"]["glieder"]) == 8
     and _p["bericht"]["ursache"], "Probe: laufende Probe mit Urteil je Kettenglied")
soll("läuft schon" in post("/api/probe", {"was": "an"}).get("text", ""), "Probe: zweimal einschalten = eine Probe")
post("/api/probe", {"was": "aus"})
soll(not get("/api/probe")["stand"]["an"], "Probe: ausschalten")
import zyngemeinsam.probe as _zpr  # noqa: E402
_zpr.abschliessen(sofort=True)
_p = get("/api/probe")
soll(_p["liste"] and not _p["liste"][0]["laeuft"] and _p["name"].startswith("probe-20"), "Probe: fertiger Bericht probe-<Datum> in der Liste")
_t = urllib.request.urlopen(BASIS + "/api/probe/text?name=" + _p["name"], timeout=10).read().decode()
soll(_t.startswith("PROBE-BERICHT probe-") and "WAHRSCHEINLICHE URSACHE:" in _t and "VERLAUF" in _t, "Probe: ganzer Bericht als Text (fürs Handy)")
soll("fehler" in post("/api/probe", {"was": "loeschen"}) and get("/api/probe?name=../../etc/passwd")["name"] == _p["name"],
     "Probe: Unsinn abgelehnt, fremde Namen führen nirgendwohin")
soll('id="pr-schalter"' in seite and "prLaden" in seite and "/api/probe/text" in seite, "Probe: Karte auf der Seite MIDI-Weg der Zentrale")
soll('id="s-saetze"' in seite and 'data-s="saetze"' in seite and ":8790/zyn/fern#saetze" in seite and '["saetze", "Sätze", "sprache"]' in seite,
     "Barden Beats: „Sätze & Stimme“ (Handy-Seite der Bühne) in der Zentrale, auch am Handy erreichbar")

# ---- Ohne Internet (eigenes WLAN im Proberaum): keine Anfrage der Zentrale darf auf GitHub warten. Nachgebaut wird der
#      schlimmste Fall: die Namensauflösung hängt (für sie gilt die Zeitgrenze von urlopen nicht). Bis 11.68 stand
#      /api/updates dann je Zweig so lange – die Seite „System & Updates“ blieb leer.
import re as _re2  # noqa: E402
_urlopen = urllib.request.urlopen
_dns = {"n": 0}


def _netz_haengt(*a, **k):
    """wie eine hängende Namensauflösung: lange nichts, dann ein Fehler (gilt auch hinter einem Proxy)"""
    _dns["n"] += 1
    time.sleep(7)
    raise urllib.error.URLError("Temporary failure in name resolution")


with open(os.path.join(HIER, "..", "dj", "zentrale.py"), encoding="utf-8") as f:
    _quelle = f.read()
_anfang = _quelle.index("    def do_GET(self):")
_ende = _quelle.index("    def do_POST(self):", _anfang)
_wege = sorted(set(_re2.findall(r'if p == "(/api/[a-z0-9/_-]+)"', _quelle[_anfang:_ende])))
soll(len(_wege) > 30 and "/api/updates" in _wege, f"Ohne Internet: {len(_wege)} Abruf-Wege der Zentrale gefunden")
z._update.update(t=0, daten={})
z.UPDATE_WARTEN_S = 1.0
urllib.request.urlopen = _netz_haengt
_lang = []
try:
    for _w in _wege + ["/", "/api/updates"]:
        _t0 = time.time()
        try:
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(BASIS + _w, timeout=30).read()
        except urllib.error.HTTPError:
            pass                                       # 400/404 ohne Angaben ist in Ordnung – es geht um die Zeit
        except Exception as _e:
            _lang.append(f"{_w}: {_e!r}"[:80])
        _dauer = time.time() - _t0
        if _dauer > 3.0:
            _lang.append(f"{_w}: {_dauer:.1f} s")
finally:
    urllib.request.urlopen = _urlopen
soll(not _lang, f"Ohne Internet: jeder Abruf antwortet in unter 3 s, auch wenn die Namensauflösung hängt ({_lang or 'alle schnell'})")
soll(_dns["n"] >= 1, "Ohne Internet: die Update-Suche lief dabei wirklich (im Hintergrund)")
_u = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(BASIS + "/api/updates", timeout=30).read()
soll(json.loads(_u).get("zynsimple", {}).get("installiert"), "Ohne Internet: /api/updates nennt trotzdem die installierten Versionen")
z.UPDATE_WARTEN_S = 3.0
try:
    urllib.request.urlopen(BASIS + "/api/diagnose/datei", timeout=10).read()
    soll(False, "Datei-Abruf ohne Namen: saubere Absage")
except urllib.error.HTTPError as _e:
    soll(_e.code in (400, 404) and b"fehler" in _e.read(), "Datei-Abruf ohne Namen (Ordner): saubere Absage statt halber Antwort")
except Exception as _e:
    soll(False, f"Datei-Abruf ohne Namen: saubere Absage ({_e!r})")
# ---- Abgebrochenes Hochladen: das Handy verschwindet mitten in der Datei (ohne die Verbindung zu schließen)
import socket as _so  # noqa: E402
soll(30 <= (z.Handler.timeout or 0) <= 600, f"Hochladen: Verbindungen haben eine Zeitgrenze ({z.Handler.timeout} s)")
_zeit_vorher, z.Handler.timeout = z.Handler.timeout, 1.5
_sk = _so.create_connection(("127.0.0.1", srv.server_port), timeout=10)
_sk.sendall(b"PUT /api/upload?pfad=Band/halb.mp3 HTTP/1.1\r\nHost: x\r\nContent-Length: 500000\r\n\r\n" + b"ID3" + bytes(2000))
_t0 = time.time()
try:
    _antw = _sk.recv(4096)                             # Server gibt nach der Zeitgrenze auf (Antwort oder Ende)
except OSError:
    _antw = b""
_dauer = time.time() - _t0
_sk.close()
time.sleep(0.3)
_reste = [n for n in os.listdir(os.path.join(M, "Band")) if "halb" in n]
soll(_dauer < 6 and not _reste, f"Hochladen bricht ab: Verbindung endet nach der Zeitgrenze ({_dauer:.1f} s), keine halbe Datei bleibt liegen ({_reste})")
z.Handler.timeout = _zeit_vorher
soll(get("/api/status") is not None, "Hochladen bricht ab: die Zentrale antwortet danach normal weiter")
# ---- Pfade mit „..“: kein Abruf-Weg gibt etwas von außerhalb heraus
_geheim = os.path.join(T, "geheim.txt")
with open(_geheim, "w") as f:
    f.write("STRENG-GEHEIM-4711")
_leck = []
for _w in _wege + ["/pc/zynstems.py", "/starter/x"]:
    for _wert in ("../geheim.txt", "../../geheim.txt", _geheim, "..%2f..%2fgeheim.txt", "Band/../../geheim.txt", "....//geheim.txt"):
        _qs = "&".join(f"{k}={urllib.parse.quote(_wert, safe='%')}" for k in ("name", "pfad", "datei", "auftrag", "id", "bereich", "p"))
        for _adr in (f"{_w}?{_qs}", f"{_w}/{_wert}"):
            try:
                _b = urllib.request.urlopen(BASIS + _adr, timeout=20).read()
            except urllib.error.HTTPError as _e:
                _b = _e.read()
            except Exception:
                _b = b""
            if b"STRENG-GEHEIM-4711" in _b:
                _leck.append(_adr[:70])
soll(not _leck, f"Pfade mit „..“: nichts von außerhalb der erlaubten Ordner abrufbar ({_leck[:3] or 'dicht'})")
# eigenes WLAN: Anfragen aus 10.42.0.x werden gemerkt, die Selbstdiagnose steht in /api/eigenes-wlan
soll("diagnose" in get("/api/eigenes-wlan") and get("/api/eigenes-wlan")["diagnose"]["kurz"], "Eigenes WLAN: Selbstdiagnose in /api/eigenes-wlan")
soll(z.wlan_ap.anfrage_merken("10.42.0.77", "/") and z.wlan_ap.anfragen()["ip"] == "10.42.0.77"
     and not z.wlan_ap.anfrage_merken("127.0.0.1", "/"), "Eigenes WLAN: Anfragen aus 10.42.0.x gemerkt, andere nicht")
soll("wlan_ap.anfrage_merken(self.client_address[0]" in _quelle and 'id="ap-diag"' in seite, "Eigenes WLAN: Zentrale meldet jede Anfrage, Seite zeigt die Diagnose")

z.subprocess.call = subprocess_call
print("\nalles gut" if not probleme else f"\n{probleme} Problem(e)")
sys.exit(1 if probleme else 0)
