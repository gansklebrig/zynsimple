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
print("Playlist-Kisten: " + ("alles in Ordnung" if not fehler else f"{fehler} Fehler"))
sys.exit(1 if fehler else 0)
