#!/usr/bin/env python3
"""Playlists als Quelle der Titelliste: zu jeder Playlist eine Kiste „♫ Name“ mit denselben Titeln (dj/dj-einrichten.py)."""
import importlib.util
import os
import sqlite3
import sys
import tempfile

T = tempfile.mkdtemp()
os.makedirs(os.path.join(T, ".mixxx"))
os.environ["ZS_DJ_DATEN"] = T
DB = os.path.join(T, ".mixxx", "mixxxdb.sqlite")
c = sqlite3.connect(DB)
c.executescript("""CREATE TABLE Playlists (id INTEGER PRIMARY KEY, name TEXT, hidden INTEGER);
CREATE TABLE PlaylistTracks (playlist_id INTEGER, track_id INTEGER, position INTEGER);
CREATE TABLE crates (id INTEGER PRIMARY KEY, name TEXT UNIQUE, count INTEGER, show INTEGER, locked INTEGER, autodj_source INTEGER);
CREATE TABLE crate_tracks (crate_id INTEGER, track_id INTEGER, UNIQUE(crate_id, track_id));
INSERT INTO Playlists VALUES (1, 'Abend', 0), (2, 'Auto DJ', 1), (3, 'Weg', 0);
INSERT INTO PlaylistTracks VALUES (1, 10, 1), (1, 11, 2), (3, 12, 1);
INSERT INTO crates (id, name, count, show, locked, autodj_source) VALUES (5, '♫ Alt', 0, 1, 0, 0), (6, '★ Favoriten', 0, 1, 0, 0);""")
c.commit()
c.close()
spec = importlib.util.spec_from_file_location("einr", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dj", "dj-einrichten.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
m.MIXXX = os.path.join(T, ".mixxx")
fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


m.playlist_kisten()
c = sqlite3.connect(DB)
kisten = dict(c.execute("SELECT name, count FROM crates"))
pruef("je Playlist eine Kiste „♫ Name“ mit ihren Titeln, die versteckte Auto-DJ-Liste nicht", kisten.get("♫ Abend") == 2 and kisten.get("♫ Weg") == 1
      and "♫ Auto DJ" not in kisten)
pruef("Kiste zu einer Playlist, die es nicht mehr gibt, ist weg; andere Kisten bleiben", "♫ Alt" not in kisten and "★ Favoriten" in kisten)
c.execute("DELETE FROM Playlists WHERE id = 3")
c.execute("INSERT INTO PlaylistTracks VALUES (1, 13, 3)")
c.commit()
c.close()
m.playlist_kisten()
c = sqlite3.connect(DB)
kisten = dict(c.execute("SELECT name, count FROM crates"))
pruef("beim nächsten Start: Titel nachgezogen, gelöschte Playlist ohne Kiste", kisten.get("♫ Abend") == 3 and "♫ Weg" not in kisten)
# Nichts geändert = nichts schreiben (25.12.2026: jeder Schreibvorgang kostete zeitweise 1 s, „Einrichten“ bis 21,8 s)
c.executescript("""CREATE TABLE library (id INTEGER PRIMARY KEY, mixxx_deleted INTEGER, key_id INTEGER, rating INTEGER);
INSERT INTO library VALUES (10, 0, 1, 5), (11, 0, 22, 0), (12, 0, 7, 4), (13, 1, 1, 5);""")
c.commit()
c.close()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "stub"))


def alles():
    m.playlist_kisten()
    m.favoriten_kiste()
    m.passende_kiste({"tonart": "0:moll"})
    con = sqlite3.connect(DB)
    d = {n: (z, sorted(t for (t,) in con.execute("SELECT track_id FROM crate_tracks WHERE crate_id = ?", (k,))))
         for k, n, z in con.execute("SELECT id, name, count FROM crates")}
    con.close()
    with open(DB, "rb") as f:
        return d, f.read(100)[24:28]                    # Zähler im Dateikopf: steigt mit jedem Schreibvorgang


eins, z1 = alles()
zwei, z2 = alles()
pruef("Favoriten und Handpan-Kiste gefüllt", eins["★ Favoriten"] == (2, [10, 12]) and any(n.startswith("Passt zur Handpan") for n in eins))
pruef("zweiter Start ohne Änderung schreibt nicht in die Bibliothek", eins == zwei and z1 == z2)
c = sqlite3.connect(DB)
c.execute("UPDATE library SET rating = 5 WHERE id = 11")
c.commit()
c.close()
pruef("neue Sterne kommen trotzdem an", alles()[0]["★ Favoriten"] == (3, [10, 11, 12]))
p = os.path.join(T, "x.js")
for inhalt in ("a", "a", "b"):
    with m.nur_neu(p) as f:
        f.write(inhalt)
    if inhalt == "a":
        os.utime(p, (1000, 1000))
pruef("nur_neu: Geändertes wird geschrieben", open(p).read() == "b" and os.stat(p).st_mtime > 1000)
os.utime(p, (1000, 1000))
with m.nur_neu(p) as f:
    f.write("b")
open(p + ".neu", "w").write("b")
m.ersetzen(p + ".neu", p)
pruef("nur_neu/ersetzen: Gleiches bleibt unberührt, keine Zwischendatei übrig", os.stat(p).st_mtime == 1000 and not os.path.exists(p + ".neu"))
print("Playlist-Kisten: " + ("alles in Ordnung" if not fehler else f"{fehler} Fehler"))
sys.exit(1 if fehler else 0)
