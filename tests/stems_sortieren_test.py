#!/usr/bin/env python3
"""„Stems nach Ordnern sortieren“ (dj/stems_ordner.py): flach liegende Stem-Dateien wandern in den Ordner ihres Songs
(Stems/Künstler/Album/…), die Pfade in der DJ-Bibliothek werden mitgezogen – Playlists, Kisten und Auto-DJ bleiben heil.
Unzuordenbares kommt nach „Stems/_unsortiert“, nichts wird gelöscht. Läuft das DJ-Pult, wird nur vorgemerkt."""
import json
import os
import sqlite3
import sys
import tempfile

HIER = os.path.dirname(os.path.abspath(__file__))
T = tempfile.mkdtemp()
DJ = os.path.join(T, "dj")
os.environ.update(ZS_DJ_DATEN=DJ, ZS_STEMS_GEMERKT=os.path.join(DJ, ".stems-erledigt.json"),
                  ZS_STEMS_LISTE=os.path.join(DJ, ".stems-warteschlange.json"))
sys.path.insert(0, os.path.join(HIER, "..", "dj"))
import stems_ordner as so  # noqa: E402

fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


pruef("kein Pfad unter /zynthian", not so.MUSIK.startswith("/zynthian") and not so.GEMERKT.startswith("/zynthian"))
M, S, DB = so.MUSIK, so.STEMS, so.DB
os.makedirs(os.path.join(DJ, ".mixxx"))


def datei(p, inhalt=b"x" * 100):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(inhalt)
    return p


eins = datei(os.path.join(M, "Die Gänse", "Federlesen", "01 Eins.mp3"))
zwei_a = datei(os.path.join(M, "Die Gänse", "Federlesen", "02 Zwei.mp3"))
zwei_b = datei(os.path.join(M, "Die Enten", "Quaken", "02 Zwei.mp3"))           # gleicher Dateiname, anderes Album
lied = datei(os.path.join(M, "Kater Karlo", "Nachts", "Lied 7.flac"))           # Stem heißt anders → Künstler + Titel
lose = datei(os.path.join(M, "Lose.mp3"))                                       # Song direkt im Musik-Ordner
alt = datei(os.path.join(M, "Neu sortiert", "Album", "Altname.mp3"))
stems = {n: datei(os.path.join(S, n), b"\x00\x00\x00\x18ftypM4A " + n.encode()) for n in
         ("01 Eins.stem.mp4", "02 Zwei.stem.mp4", "Track 07.stem.mp4", "Lose.stem.mp4", "Altname.stem.mp4", "Weg.stem.mp4")}
vorher = sorted(open(p, "rb").read() for p in stems.values())

c = sqlite3.connect(DB)
c.execute("CREATE TABLE track_locations (id INTEGER PRIMARY KEY, location TEXT UNIQUE, filename TEXT, directory TEXT, "
          "filesize INTEGER, fs_deleted INTEGER DEFAULT 0, needs_verification INTEGER DEFAULT 0)")
c.execute("CREATE TABLE library (id INTEGER PRIMARY KEY, artist TEXT, title TEXT, duration REAL, location INTEGER, "
          "mixxx_deleted INTEGER DEFAULT 0)")
c.execute("CREATE TABLE Playlists (id INTEGER PRIMARY KEY, name TEXT, position INTEGER, hidden INTEGER DEFAULT 0)")
c.execute("CREATE TABLE PlaylistTracks (id INTEGER PRIMARY KEY, playlist_id INTEGER, track_id INTEGER, position INTEGER)")
c.execute("CREATE TABLE crates (id INTEGER PRIMARY KEY, name TEXT UNIQUE, count INTEGER, show INTEGER, locked INTEGER, autodj_source INTEGER)")
c.execute("CREATE TABLE crate_tracks (crate_id INTEGER, track_id INTEGER, UNIQUE(crate_id, track_id))")
eintraege = [(1, eins, "Die Gänse", "Eins"), (2, zwei_a, "Die Gänse", "Zwei"), (3, zwei_b, "Die Enten", "Zwei"),
             (4, lied, "Kater Karlo", "Lied 7"), (5, lose, "", "Lose"),
             (11, stems["01 Eins.stem.mp4"], "Die Gänse", "Eins [Stems]"),
             (12, stems["02 Zwei.stem.mp4"], "Die Enten", "Zwei [Stems]"),
             (13, stems["Track 07.stem.mp4"], "Kater Karlo", "Lied 7 [Stems]"),
             (14, stems["Weg.stem.mp4"], "Niemand", "Weg [Stems]"),
             (15, stems["Lose.stem.mp4"], "", "Lose [Stems]")]
for i, p, a, t in eintraege:
    c.execute("INSERT INTO track_locations (id, location, filename, directory) VALUES (?, ?, ?, ?)",
              (i, p, os.path.basename(p), os.path.dirname(p)))
    c.execute("INSERT INTO library (id, artist, title, duration, location) VALUES (?, ?, ?, 200, ?)", (i, a, t, i))
c.execute("INSERT INTO Playlists (id, name, position, hidden) VALUES (1, 'Auto DJ', 0, 1), (2, 'Abend', 1, 0)")
c.execute("INSERT INTO PlaylistTracks (playlist_id, track_id, position) VALUES (1, 11, 1), (1, 13, 2), (2, 12, 1), (2, 14, 2)")
c.execute("INSERT INTO crates (id, name, count, show, locked, autodj_source) VALUES (1, 'Stems', 2, 1, 0, 1)")
c.execute("INSERT INTO crate_tracks VALUES (1, 11), (1, 12)")
c.commit()
c.close()
with open(so.GEMERKT, "w", encoding="utf-8") as f:
    json.dump({alt + "|100|1": {"ziel": stems["Altname.stem.mp4"], "t": 1}}, f)

# ---- alte flache Stems zählen weiter als fertig (nichts wird neu gerechnet) ----
pruef("flache Stem-Datei gilt als vorhanden", so.vorhanden(eins) == stems["01 Eins.stem.mp4"])
pruef("neuer Platz: Stems/Künstler/Album", so.ziel(eins) == os.path.join(S, "Die Gänse", "Federlesen", "01 Eins.stem.mp4"))

# ---- das DJ-Pult läuft: nur vormerken, nichts anfassen ----
r = so.sortieren(laeuft=lambda: True)
pruef("DJ-Pult läuft → vorgemerkt, nichts verschoben", r["vorgemerkt"] and so.ist_vorgemerkt()
      and all(os.path.isfile(p) for p in stems.values()) and "nächsten Start" in r["text"])
pruef("vorgemerkt: wartet, solange Mixxx läuft", so.vorgemerkt_ausfuehren(laeuft=lambda: True) is None and so.ist_vorgemerkt())

# ---- beim nächsten Start des DJ-Pults (Mixxx ist zu) ----
r = so.vorgemerkt_ausfuehren(laeuft=lambda: False)
pruef("vorgemerktes Sortieren erledigt", r and not so.ist_vorgemerkt() and "fehler" not in r)
print("     " + (r or {}).get("text", ""))
erwartet = {
    "01 Eins.stem.mp4": os.path.join(S, "Die Gänse", "Federlesen", "01 Eins.stem.mp4"),        # gleicher Name
    "02 Zwei.stem.mp4": os.path.join(S, "Die Enten", "Quaken", "02 Zwei.stem.mp4"),            # Name doppelt → Künstler
    "Track 07.stem.mp4": os.path.join(S, "Kater Karlo", "Nachts", "Track 07.stem.mp4"),        # Künstler + Titel
    "Lose.stem.mp4": os.path.join(S, "Lose.stem.mp4"),                                         # Song liegt oben → bleibt
    "Altname.stem.mp4": os.path.join(S, "Neu sortiert", "Album", "Altname.stem.mp4"),          # vom Stem-Dienst gemerkt
    "Weg.stem.mp4": os.path.join(S, "_unsortiert", "Weg.stem.mp4"),                             # kein Song dazu
}
for n, p in erwartet.items():
    pruef(f"{n} → {os.path.relpath(p, S)}", os.path.isfile(p))
pruef("Zählung: 4 sortiert, 1 unsortiert, 1 lag schon richtig", (r["sortiert"], r["unsortiert"], r["schon"]) == (4, 1, 1)
      and "4 Stems in Ordner sortiert" in r["text"])
nachher = sorted(open(os.path.join(w, f), "rb").read() for w, _, fs in os.walk(S) for f in fs)
pruef("nichts gelöscht, nichts verändert", nachher == vorher)

c = sqlite3.connect(DB)
loc = dict(c.execute("SELECT id, location FROM track_locations"))
pruef("DJ-Bibliothek: Pfade umgeschrieben", loc[11] == erwartet["01 Eins.stem.mp4"] and loc[12] == erwartet["02 Zwei.stem.mp4"]
      and loc[13] == erwartet["Track 07.stem.mp4"] and loc[14] == erwartet["Weg.stem.mp4"] and loc[15] == erwartet["Lose.stem.mp4"])
fd = c.execute("SELECT filename, directory, fs_deleted FROM track_locations WHERE id = 13").fetchone()
pruef("Dateiname und Ordner im Eintrag passen", fd == ("Track 07.stem.mp4", os.path.join(S, "Kater Karlo", "Nachts"), 0))
pruef("alle Einträge zeigen auf vorhandene Dateien", all(os.path.isfile(p) for p in loc.values()))
pl = c.execute("SELECT playlist_id, track_id FROM PlaylistTracks ORDER BY playlist_id, position").fetchall()
kiste = c.execute("SELECT track_id FROM crate_tracks WHERE crate_id = 1 ORDER BY track_id").fetchall()
pruef("Auto-DJ, Playlists und Kisten unverändert (gleiche Titel-Nummern)", pl == [(1, 11), (1, 13), (2, 12), (2, 14)]
      and kiste == [(11,), (12,)])
pruef("keine Titel doppelt oder gelöscht", c.execute("SELECT COUNT(*) FROM library WHERE mixxx_deleted = 0").fetchone()[0] == 10
      and c.execute("SELECT COUNT(*) FROM track_locations").fetchone()[0] == 10)
c.close()
gem = json.load(open(so.GEMERKT, encoding="utf-8"))
pruef("Stem-Dienst-Gedächtnis zeigt auf den neuen Platz", gem[alt + "|100|1"]["ziel"] == erwartet["Altname.stem.mp4"])
pruef("Stem-Datei am neuen Platz gilt als vorhanden", so.vorhanden(zwei_b) == erwartet["02 Zwei.stem.mp4"])

# ---- zweimal sortieren schadet nicht; taucht der Song später auf, holt es die Datei aus _unsortiert ----
r = so.sortieren(laeuft=lambda: False)
pruef("zweimal sortieren: nichts mehr zu tun", r["sortiert"] == 0 and os.path.isfile(erwartet["Weg.stem.mp4"]))
datei(os.path.join(M, "Niemand", "Spät", "Weg.mp3"))
r = so.sortieren(laeuft=lambda: False)
weg_neu = os.path.join(S, "Niemand", "Spät", "Weg.stem.mp4")
c = sqlite3.connect(DB)
pruef("Song später da → aus _unsortiert in seinen Ordner, Bibliothek mit", r["sortiert"] == 1 and os.path.isfile(weg_neu)
      and c.execute("SELECT location FROM track_locations WHERE id = 14").fetchone()[0] == weg_neu)
c.close()

# ---- gleicher Name liegt schon am Ziel: nichts überschreiben, die zweite kommt nach _unsortiert ----
doppel = datei(os.path.join(S, "01 Eins.stem.mp4"), b"\x00\x00\x00\x18ftypM4A anders")
r = so.sortieren(laeuft=lambda: False)
pruef("schon belegt → nichts überschrieben, zweite Fassung in _unsortiert", not os.path.exists(doppel)
      and open(erwartet["01 Eins.stem.mp4"], "rb").read().endswith(b"01 Eins.stem.mp4")
      and os.path.isfile(os.path.join(S, "_unsortiert", "01 Eins.stem.mp4")))

# ---- Zentrale: Knopf und Befehl sind da ----
html = open(os.path.join(HIER, "..", "dj", "www", "zentrale.html"), encoding="utf-8").read()
zentrale_py = open(os.path.join(HIER, "..", "dj", "zentrale.py"), encoding="utf-8").read()
pruef("Zentrale: Knopf „Stems nach Ordnern sortieren“", "Stems nach Ordnern sortieren" in html and 'was: "sortieren"' in html
      and 'was == "sortieren"' in zentrale_py)
ein = open(os.path.join(HIER, "..", "dj", "dj-einrichten.py"), encoding="utf-8").read()
pruef("DJ-Pult-Start erledigt Vorgemerktes vor Mixxx", "stems_ordner.vorgemerkt_ausfuehren" in ein)

print("Stems-Sortieren-Test: " + ("alles in Ordnung" if not fehler else f"{fehler} Fehler"))
sys.exit(1 if fehler else 0)
