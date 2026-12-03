#!/usr/bin/env python3
"""Stellt die Nacht vom 1.12.2026 nach: „Ganze Bibliothek in Stems zerlegen“ legte jeden Titel als Verknüpfung in
„MUSIK gekauft/Stems erzeugen“ – das DJ-Pult las sie als zweiten Titel ein, nach dem Rechnen blieben Einträge ohne
Datei („nicht gefunden“ beim Löschen), und die Stems füllten die Karte, bis nichts mehr frei war.
Prüft: Warteschlange ohne Verknüpfungen, Umzug der alten, Duplikat-Suche und -Aufräumen, Bibliothek-Pflege,
Löschen von Einträgen ohne Datei und die Platzgrenze."""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time

HIER = os.path.dirname(os.path.abspath(__file__))
T = tempfile.mkdtemp()
DJ = os.path.join(T, "dj")
os.environ.update(ZS_DJ_DATEN=DJ, ZS_STEMS_LISTE=os.path.join(DJ, ".stems-warteschlange.json"))
sys.path.insert(0, os.path.join(HIER, "..", "dj"))
import duplikate as dp  # noqa: E402
import stems_liste as sl  # noqa: E402

fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


M = dp.MUSIK
EIN, STEMS = dp.EINGANG, dp.STEMS
for d in (EIN, STEMS, os.path.join(M, "Die Gänse", "Federlesen"), os.path.join(M, "Downloads"), os.path.join(DJ, ".mixxx")):
    os.makedirs(d, exist_ok=True)


def datei(rel, inhalt):
    p = os.path.join(M, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(inhalt)
    return p


eins = datei("Die Gänse/Federlesen/01 Eins.mp3", b"EINS" * 5000)
zwei = datei("Die Gänse/Federlesen/02 Zwei.mp3", b"ZWEI" * 5000)
drei = datei("Die Gänse/Federlesen/03 Drei.mp3", b"DREI" * 5000)
kopie = datei("Downloads/01 Eins (2).mp3", b"EINS" * 5000)                  # echte Kopie mit gleichem Inhalt
flac = datei("Die Gänse/Federlesen (flac)/01 Eins.flac", b"fLaC" * 9000)   # gleicher Titel, anderes Format
stem1 = datei("Stems/01 Eins.stem.mp4", b"STEM" * 8000)
# so hat 6.83 eingereiht: Verknüpfungen im Eingangsordner
os.link(zwei, os.path.join(EIN, "02 Zwei.mp3"))
os.link(drei, os.path.join(EIN, "03 Drei.mp3"))
selbst = datei("Stems erzeugen/Mein Mitschnitt.wav", b"RIFF" * 100)       # selbst per WLAN hineingelegt

DB = dp.DB
c = sqlite3.connect(DB)
c.execute("CREATE TABLE track_locations (id INTEGER PRIMARY KEY, location TEXT, filename TEXT, directory TEXT, filesize INTEGER, fs_deleted INTEGER DEFAULT 0)")
c.execute("CREATE TABLE library (id INTEGER PRIMARY KEY, artist TEXT, title TEXT, album TEXT, duration REAL, bpm REAL, key_id INTEGER, "
          "rating INTEGER, timesplayed INTEGER, location INTEGER, mixxx_deleted INTEGER DEFAULT 0)")
c.execute("CREATE TABLE Playlists (id INTEGER PRIMARY KEY, name TEXT, position INTEGER, hidden INTEGER DEFAULT 0)")
c.execute("CREATE TABLE PlaylistTracks (id INTEGER PRIMARY KEY, playlist_id INTEGER, track_id INTEGER, position INTEGER)")
c.execute("CREATE TABLE crates (id INTEGER PRIMARY KEY, name TEXT UNIQUE, count INTEGER, show INTEGER, locked INTEGER, autodj_source INTEGER)")
c.execute("CREATE TABLE crate_tracks (crate_id INTEGER, track_id INTEGER, UNIQUE(crate_id, track_id))")
eintraege = [  # id, pfad, artist, title, dauer, bpm, key, rating
    (1, eins, "Die Gänse", "Eins", 300, 128, 3, 4), (2, zwei, "Die Gänse", "Zwei", 280, 0, 0, 0),
    (3, os.path.join(EIN, "02 Zwei.mp3"), "Die Gänse", "Zwei", 280, 0, 0, 0),        # Doppel aus „Stems erzeugen“
    (4, os.path.join(EIN, "01 Eins.mp3"), "Die Gänse", "Eins", 300, 0, 0, 0),        # nach dem Rechnen: Datei weg
    (5, kopie, "Die Gänse", "Eins", 300, 0, 0, 0), (6, flac, "Die Gänse", "Eins", 301, 0, 0, 0),
    (7, stem1, "Die Gänse", "Eins", 300, 0, 0, 0),                                   # Stem: gleicher Titel wie das Original
    (8, os.path.join(M, "Verschoben/Alt.mp3"), "Wer", "Alt", 200, 0, 0, 0),          # Datei woanders hin verschoben
]
for i, p, a, t, d, bpm, key, r in eintraege:
    c.execute("INSERT INTO track_locations (id, location, fs_deleted) VALUES (?, ?, 0)", (i, p))
    c.execute("INSERT INTO library (id, artist, title, album, duration, bpm, key_id, rating, timesplayed, location) VALUES "
              "(?, ?, ?, 'Federlesen', ?, ?, ?, ?, 0, ?)", (i, a, t, d, bpm, key, r, i))
c.execute("INSERT INTO Playlists (id, name, position) VALUES (1, 'Abend', 1)")
c.execute("INSERT INTO PlaylistTracks (playlist_id, track_id, position) VALUES (1, 5, 1), (1, 3, 2)")
c.execute("INSERT INTO crates (id, name, count, show, locked, autodj_source) VALUES (1, 'Lieblinge', 2, 1, 0, 0)")
c.execute("INSERT INTO crate_tracks VALUES (1, 5), (1, 1)")
c.commit()
c.close()

# ---- 1) alte Verknüpfungen ziehen in die Liste um, Selbst-Hineingelegtes bleibt ----
weg = sl.links_umziehen(M, EIN)
pruef("Verknüpfungen aus „Stems erzeugen“ gelöscht, Originale in der Warteschlange",
      sorted(os.path.basename(p) for p in weg) == ["02 Zwei.mp3", "03 Drei.mp3"] and sorted(sl.lesen()) == sorted([zwei, drei]))
pruef("Originale unversehrt, selbst hineingelegte Datei bleibt liegen", os.path.exists(zwei) and os.path.exists(drei) and os.path.exists(selbst))
pruef("zweimal umziehen ändert nichts", sl.links_umziehen(M, EIN) == [] and len(sl.lesen()) == 2)
pruef("Liste: nichts doppelt, Austragen geht", sl.dazu([zwei, eins]) == 1 and sl.weg([eins]) == 1 and len(sl.lesen()) == 2)

# ---- 2) Duplikat-Suche ----
os.link(eins, os.path.join(M, "Downloads", "Eins-Verknüpfung.mp3"))                 # noch eine Verknüpfung, außerhalb
schritte = []
e = dp.suchen(lambda **k: schritte.append(k))
gl = [g for g in e["gruppen"] if g["art"] == "gleich"]
ln = [g for g in e["gruppen"] if g["art"] == "link"]
pruef("gleicher Inhalt erkannt: das Original im Album-Ordner bleibt, die „(2)“-Kopie geht",
      len(gl) == 1 and gl[0]["behalten"] == "Die Gänse/Federlesen/01 Eins.mp3" and gl[0]["weg"] == ["Downloads/01 Eins (2).mp3"]
      and gl[0]["bytes"] == 20000)
pruef("gleiche Datei an zwei Stellen erkannt (Verknüpfung), kostet keinen Platz",
      len(ln) == 1 and ln[0]["weg"] == ["Downloads/Eins-Verknüpfung.mp3"] and ln[0]["bytes"] == 0)
pruef("Einträge ohne Datei erkannt (aus „Stems erzeugen“ und verschoben)",
      sorted(g["pfad"] for g in e["geister"]) == ["Stems erzeugen/01 Eins.mp3", "Stems erzeugen/02 Zwei.mp3", "Verschoben/Alt.mp3"])
pruef("ähnlicher Titel (FLAC) nur als Hinweis, Stem-Datei zählt nicht",
      len(e["aehnlich"]) == 1 and [a["pfad"] for a in e["aehnlich"][0]["andere"]] == ["Die Gänse/Federlesen (flac)/01 Eins.flac"]
      and not any("Stems/" in w for g in e["gruppen"] for w in g["weg"]))
pruef("Fortschritt gemeldet, Ergebnis gemerkt", schritte and schritte[-1]["prozent"] == 100 and dp.letztes()["weg_dateien"] == 2)
pruef("Stem-Titel ohne Markierung gezählt", e["stem_titel"] == 1)

# ---- 3) Aufräumen ----
try:
    dp.aufraeumen(laeuft=lambda: True)
    pruef("läuft das DJ-Pult, wird nichts gelöscht", False)
except dp.Fehler:
    pruef("läuft das DJ-Pult, wird nichts gelöscht", os.path.exists(kopie))
r = dp.aufraeumen(laeuft=lambda: False)
pruef("alle Duplikate gelöscht, Platz frei, Einträge ohne Datei ausgetragen", r["dateien"] == 2 and r["bytes"] == 20000 and r["geister"] == 3
      and not os.path.exists(kopie) and os.path.exists(eins))
pruef("die Stem-Datei mit gleichem Namen bleibt (früher löschte „Löschen“ sie mit)", os.path.exists(stem1))
pruef("der FLAC (nur ähnlich) bleibt", os.path.exists(flac))
pruef("leerer Ordner „Downloads“ mit weggeräumt, feste Ordner bleiben", not os.path.exists(os.path.join(M, "Downloads"))
      and os.path.isdir(EIN) and os.path.isdir(STEMS))
c = sqlite3.connect(DB)
pl = [r_[0] for r_ in c.execute("SELECT track_id FROM PlaylistTracks WHERE playlist_id = 1 ORDER BY position")]
kr = sorted(r_[0] for r_ in c.execute("SELECT track_id FROM crate_tracks WHERE crate_id = 1"))
geloescht = {r_[0]: (r_[1], r_[2]) for r_ in c.execute("SELECT l.id, l.mixxx_deleted, t.fs_deleted FROM library l JOIN track_locations t ON l.location = t.id")}
c.close()
pruef("Playlist zeigt auf die behaltene Fassung", pl[0] == 1)
pruef("Kiste: auf die behaltene Fassung, nichts doppelt", kr == [1])
pruef("Bibliothek: Kopie gelöscht, Rest aus „Stems erzeugen“ gelöscht, Verschobenes nur „fehlt“ (Mixxx findet es wieder)",
      geloescht[5] == (1, 1) and geloescht[4] == (1, 1) and geloescht[8] == (0, 1) and geloescht[1] == (0, 0))
pruef("Ergebnis danach veraltet", dp.letztes() is None)

# ---- 4) Bibliothek pflegen: Stems sichtbar unterscheiden, Reste aus „Stems erzeugen“ austragen ----
n_stem, n_weg = dp.bibliothek_pflegen(laeuft=lambda: False)
c = sqlite3.connect(DB)
t7 = c.execute("SELECT title FROM library WHERE id = 7").fetchone()[0]
d3 = c.execute("SELECT mixxx_deleted FROM library WHERE id = 3").fetchone()[0]
c.close()
pruef("Stem-Datei heißt jetzt „Eins [Stems]“", t7 == "Eins [Stems]" and n_stem == 1)
pruef("Eintrag aus „Stems erzeugen“ ohne Datei ist ausgetragen", d3 == 1 and n_weg == 0)
c = sqlite3.connect(DB)
c.execute("INSERT INTO track_locations (id, location, fs_deleted) VALUES (20, ?, 0)", (os.path.join(EIN, "09 Neun.mp3"),))
c.execute("INSERT INTO library (id, artist, title, location, mixxx_deleted) VALUES (20, 'X', 'Neun', 20, 0)")
c.commit()
c.close()
pruef("pflegen allein trägt Reste aus „Stems erzeugen“ aus", dp.bibliothek_pflegen(laeuft=lambda: False) == (0, 1))
pruef("zweimal pflegen ändert nichts", dp.bibliothek_pflegen(laeuft=lambda: False) == (0, 0))
pruef("läuft das DJ-Pult, wird die Bibliothek nicht angefasst", dp.bibliothek_pflegen(laeuft=lambda: True) == (0, 0))
# Leichen vom 1.12.: derselbe Titel ohne Datei, während es ihn mit Datei gibt → austragen, Playlist umhängen;
# ein einzelner verschobener Titel ohne Gegenstück bleibt (Mixxx findet ihn wieder)
c = sqlite3.connect(DB)
c.execute("INSERT INTO track_locations (id, location, fs_deleted) VALUES (130, ?, 1)", (os.path.join(M, "Weg/02 Zwei.mp3"),))
c.execute("INSERT INTO library (id, artist, title, duration, location, mixxx_deleted) VALUES (130, 'Die Gänse', 'Zwei', 280, 130, 0)")
c.execute("INSERT INTO track_locations (id, location, fs_deleted) VALUES (131, ?, 1)", (os.path.join(M, "Weg/Einzeln.mp3"),))
c.execute("INSERT INTO library (id, artist, title, duration, location, mixxx_deleted) VALUES (131, 'Wer', 'Einzeln', 99, 131, 0)")
c.execute("INSERT INTO PlaylistTracks (playlist_id, track_id, position) VALUES (1, 130, 3)")
c.commit()
c.close()
pruef("Leiche mit vorhandenem Gegenstück ausgetragen", dp.bibliothek_pflegen(laeuft=lambda: False) == (0, 1))
c = sqlite3.connect(DB)
d30, d31 = (c.execute("SELECT mixxx_deleted FROM library WHERE id = ?", (i,)).fetchone()[0] for i in (130, 131))
pl3 = c.execute("SELECT track_id FROM PlaylistTracks WHERE playlist_id = 1 AND position = 3").fetchone()[0]
c.execute("UPDATE library SET mixxx_deleted = 1 WHERE id = 131")      # für die Suche unten aus dem Weg
c.commit()
c.close()
pruef("Playlist zeigt auf die vorhandene Fassung, Einzelstück ohne Gegenstück bleibt", d30 == 1 and d31 == 0 and pl3 == 2)
e2 = dp.suchen()
pruef("zweite Suche: nichts mehr doppelt", e2["weg_dateien"] == 0 and e2["geister"] == [] and e2["stem_titel"] == 0)

# ---- 5) gleicher Inhalt, aber eine Datei hat sich seit der Suche geändert → wird nicht gelöscht ----
k2 = datei("Neu/Zwei Kopie.mp3", b"ZWEI" * 5000)
dp.suchen()
with open(k2, "ab") as f:
    f.write(b"!")
r = dp.aufraeumen(laeuft=lambda: False)
pruef("geänderte Datei wird übersprungen", r["dateien"] == 0 and r["uebersprungen"] == 1 and os.path.exists(k2))
shutil.rmtree(os.path.join(M, "Neu"))

# ---- 6) Titel und Stem-Fassung (wie in der Zentrale am 1.12. abends): erkannt, und man wählt, was bleibt ----
sherpa = datei("Angine de Poitrine/Vol.1/Sherpa.mp3", b"SHER" * 3500)
sherpa_st = datei("Stems/Sherpa.stem.mp4", b"\x00\x00\x00\x18ftypM4A " + b"S" * 56000)
tamebsz = datei("Angine de Poitrine/Vol.1/Tamebsz.mp3", b"TAME" * 4750)
tamebsz_st = datei("Stems/Tamebsz.stem.mp4", b"\x00\x00\x00\x18ftypM4A " + b"T" * 76000)
intro_a = datei("A/Eins/01 Intro.mp3", b"IA" * 100)
intro_b = datei("B/Zwei/01 Intro.mp3", b"IB" * 100)
intro_st = datei("Stems/01 Intro.stem.mp4", b"\x00\x00\x00\x18ftypM4A " + b"I" * 300)    # gleicher Name, zwei Alben
c = sqlite3.connect(DB)
for i, p_, t_, d_ in ((30, sherpa, "Sherpa", 343), (31, sherpa_st, "Sherpa [Stems]", 343), (32, tamebsz, "Tamebsz", 476),
                      (33, tamebsz_st, "Tamebsz [Stems]", 475)):
    c.execute("INSERT INTO track_locations (id, location, fs_deleted) VALUES (?, ?, 0)", (i, p_))
    c.execute("INSERT INTO library (id, artist, title, album, duration, location, mixxx_deleted) VALUES (?, 'Angine de Poitrine', ?, 'Vol.1', ?, ?, 0)",
              (i, t_, d_, i))
c.execute("INSERT INTO PlaylistTracks (playlist_id, track_id, position) VALUES (1, 30, 5)")
c.commit()
c.close()
e = dp.suchen()
paare = {x["original"]: x for x in e["stem_paare"]}
pruef("Titel mit Stem-Fassung erkannt (Sherpa, Tamebsz)", sorted(paare) == ["Angine de Poitrine/Vol.1/Sherpa.mp3", "Angine de Poitrine/Vol.1/Tamebsz.mp3"]
      and paare["Angine de Poitrine/Vol.1/Sherpa.mp3"]["stem"] == "Stems/Sherpa.stem.mp4")
pruef("gleicher Name in zwei Alben: lieber nichts als das Falsche", not any("Intro" in k for k in paare))
pruef("ohne Wahl werden die Paare nicht angefasst", dp.aufraeumen(laeuft=lambda: False)["stem_paare"] == 0 and os.path.exists(sherpa)
      and os.path.exists(sherpa_st))
dp.suchen()
try:
    dp.aufraeumen(laeuft=lambda: False, stem_behalten="quatsch")
    pruef("unbekannte Wahl abgelehnt", False)
except dp.Fehler:
    pruef("unbekannte Wahl abgelehnt", True)
r = dp.aufraeumen({"pfade": [], "geister": [], "stem_paare": ["Angine de Poitrine/Vol.1/Sherpa.mp3"]}, laeuft=lambda: False, stem_behalten="stem")
c = sqlite3.connect(DB)
pl30 = c.execute("SELECT COUNT(*) FROM PlaylistTracks WHERE track_id = 30").fetchone()[0]
pl31 = c.execute("SELECT COUNT(*) FROM PlaylistTracks WHERE track_id = 31").fetchone()[0]
c.close()
pruef("Stem-Fassung behalten: Original weg, Stem bleibt, Playlist zeigt auf die Stem-Fassung",
      r["stem_paare"] == 1 and not os.path.exists(sherpa) and os.path.exists(sherpa_st) and pl30 == 0 and pl31 == 1)
pruef("nur das angekreuzte Paar", os.path.exists(tamebsz) and os.path.exists(tamebsz_st))
dp.suchen()
sl.dazu([tamebsz])
r = dp.aufraeumen({"pfade": [], "geister": [], "stem_paare": ["Angine de Poitrine/Vol.1/Tamebsz.mp3"]}, laeuft=lambda: False, stem_behalten="original")
pruef("Original behalten: Stem-Datei weg, Original bleibt, nicht wieder für Stems eingereiht",
      r["stem_paare"] == 1 and os.path.exists(tamebsz) and not os.path.exists(tamebsz_st) and tamebsz not in sl.lesen()
      and r["bytes"] == os.path.getsize(tamebsz) * 0 + 76000 + 12)
with open(sherpa_st, "wb") as f:
    f.write(b"kaputt")
datei("Angine de Poitrine/Vol.1/Sherpa.mp3", b"SHER" * 3500)
dp.suchen()
r = dp.aufraeumen(None, laeuft=lambda: False, stem_behalten="stem")
pruef("kaputte Stem-Datei: das Original wird nicht gelöscht", os.path.exists(sherpa) and r["uebersprungen"] >= 1)


# ---- 7) Lied liegt NUR in „Stems erzeugen“ (hineinkopiert, keine Verknüpfung): Paar wird trotzdem gefunden ----
nur_ein = datei("Stems erzeugen/Wolkenbruch.mp3", b"WOLK" * 3000)
nur_ein_st = datei("Stems/Wolkenbruch.stem.mp4", b"\x00\x00\x00\x18ftypM4A " + b"W" * 40000)
c = sqlite3.connect(DB)
c.execute("INSERT INTO track_locations (id, location, fs_deleted) VALUES (40, ?, 0)", (nur_ein,))
c.execute("INSERT INTO library (id, artist, title, album, duration, location, mixxx_deleted) VALUES (40, 'X', 'Wolkenbruch', '', 200, 40, 0)")
c.execute("INSERT INTO track_locations (id, location, fs_deleted) VALUES (41, ?, 0)", (nur_ein_st,))
c.execute("INSERT INTO library (id, artist, title, album, duration, location, mixxx_deleted) VALUES (41, 'X', 'Wolkenbruch [Stems]', '', 200, 41, 0)")
# gleicher Name in zwei Alben, aber Künstler + Titel der Stem-Datei passen nur zu einem
for i, p_, a_, t_ in ((42, intro_a, "Band A", "Intro"), (43, intro_b, "Band B", "Intro"), (44, intro_st, "Band B", "Intro [Stems]")):
    c.execute("INSERT INTO track_locations (id, location, fs_deleted) VALUES (?, ?, 0)", (i, p_))
    c.execute("INSERT INTO library (id, artist, title, album, duration, location, mixxx_deleted) VALUES (?, ?, ?, '', 0, ?, 0)", (i, a_, t_, i))
c.commit()
c.close()
e = dp.suchen()
paare = {x["original"]: x["stem"] for x in e["stem_paare"]}
pruef("Lied nur in „Stems erzeugen“: Paar mit der Stem-Fassung erkannt", paare.get("Stems erzeugen/Wolkenbruch.mp3") == "Stems/Wolkenbruch.stem.mp4")
pruef("gleicher Dateiname in zwei Alben: Künstler + Titel entscheiden", paare.get("B/Zwei/01 Intro.mp3") == "Stems/01 Intro.stem.mp4"
      and "A/Eins/01 Intro.mp3" not in paare)
r = dp.aufraeumen(None, laeuft=lambda: False, stem_behalten="stem")
pruef("„alle löschen“ mit Wahl Stem: die Originale sind weg, die Stem-Fassungen bleiben, nichts neu eingereiht",
      not os.path.exists(nur_ein) and os.path.exists(nur_ein_st) and not os.path.exists(intro_b) and os.path.exists(intro_a)
      and nur_ein_st not in sl.lesen())

# ---- 8) Löschen, während das DJ-Pult läuft: vormerken, beim nächsten Start des DJ-Pults erledigen ----
dp.suchen()
dp.vormerken(None, "stem")
r = dp.vorgemerkt_ausfuehren()
pruef("vorgemerktes Aufräumen wird beim Start des DJ-Pults erledigt und ist danach weg", r is not None and "fehler" not in r
      and not os.path.exists(dp.VORGEMERKT) and dp.vorgemerkt_ausfuehren() is None)

print("Duplikate-Test: " + ("alles in Ordnung" if not fehler else f"{fehler} Fehler"))
sys.exit(1 if fehler else 0)
