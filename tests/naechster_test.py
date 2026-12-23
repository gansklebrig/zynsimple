#!/usr/bin/env python3
"""DJ-Pult „🎯 Passt als Nächstes“ (dj/naechster.py + Seite „naechster“ in dj/dj-menue.py): zum laufenden Titel passende
Titel aus der Bibliothek – Tonart nach dem Camelot-Rad, Tempo (auch halb/doppelt), noch nicht gespielte zuerst.
Sparsam: gerechnet wird nur beim Öffnen (eine Abfrage), danach 60 s aus dem Zwischenspeicher. Mit Tk-Attrappe."""
import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import time
import types

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="dj-naechster-")
os.environ.update(ZS_DJ_DATEN=os.path.join(T, "dj"), ZS_EINST=os.path.join(T, "zynsimple.json"),
                  ZS_DJ_ORDNER_STAND=os.path.join(T, "ordner-stand.json"), ZS_STEMS_LISTE=os.path.join(T, "sl.json"),
                  ZS_KOMBIS=os.path.join(T, "kombis.json"), ZS_PADS=os.path.join(T, "pads.json"),
                  ZS_DJ_DECKS=os.path.join(T, "decks.json"))
os.makedirs(os.path.join(T, "dj", ".mixxx"))
sys.path.insert(0, os.path.join(HIER, "dj"))
sys.path.insert(0, os.path.join(HIER, "tests"))
from canvas_attrappe import C  # noqa: E402

fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


# Bibliothek: key_id wie Mixxx (1–12 Dur C…B, 13–24 Moll c…b) → Camelot: 22 = Am = 8A, 1 = C = 8B, 17 = Em = 9A, 15 = Dm = 7A
db = os.path.join(T, "dj", ".mixxx", "mixxxdb.sqlite")
con = sqlite3.connect(db)
con.executescript("""
CREATE TABLE track_locations (id INTEGER PRIMARY KEY, location TEXT, fs_deleted INTEGER DEFAULT 0);
CREATE TABLE library (id INTEGER PRIMARY KEY, location INTEGER, mixxx_deleted INTEGER DEFAULT 0, artist TEXT,
  album_artist TEXT, album TEXT, title TEXT, tracknumber TEXT, bpm REAL, key_id INTEGER, duration REAL, rating INTEGER DEFAULT 0,
  played INTEGER DEFAULT 0, timesplayed INTEGER DEFAULT 0);
""")
titel = [  # id, artist, title, bpm, key_id, dauer, gespielt, bewertung, gelöscht
    (1, "Läuft", "Jetzt", 124.0, 22, 301.0, 1, 0, 0),         # läuft gerade (8A, 124)
    (2, "Gleich", "Am 125", 125.0, 22, 280.0, 0, 0, 0),        # 8A, +1 %  → bester
    (3, "Nachbar", "Em 123", 123.0, 17, 250.0, 0, 0, 0),       # 9A Nachbar
    (4, "DurMoll", "C 124", 124.0, 1, 260.0, 0, 0, 0),         # 8B Dur/Moll
    (5, "Halb", "Am 62", 62.0, 22, 270.0, 0, 0, 0),            # halbes Tempo
    (6, "Beisst", "F#m 124", 124.0, 19, 240.0, 0, 0, 0),       # 11A – passt nicht
    (7, "Zuschnell", "Am 140", 140.0, 22, 290.0, 0, 0, 0),     # Tempo zu weit
    (8, "Schongespielt", "Am 124", 124.0, 22, 310.0, 1, 0, 0), # schon gespielt → nach hinten
    (9, "Gelöscht", "Am 124", 124.0, 22, 320.0, 0, 0, 1),
    (10, "Ohne", "unbekannt", 0.0, 0, 330.0, 0, 0, 0),         # nicht analysiert
    (11, "Moll7", "Dm 126", 126.0, 15, 340.0, 0, 5, 0),        # 7A Nachbar, 5 Sterne
]
for i, (tid, ar, ti, bpm, key, dauer, gesp, bew, weg) in enumerate(titel, 1):
    con.execute("INSERT INTO track_locations (id, location) VALUES (?, ?)", (i, f"/m/{tid}.mp3"))
    con.execute("INSERT INTO library (id, location, mixxx_deleted, artist, title, bpm, key_id, duration, played, rating) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)", (tid, i, weg, ar, ti, bpm, key, dauer, gesp, bew))
con.commit()
con.close()

import naechster as N  # noqa: E402
N.DB = db
jetzt = time.time()
decks = {"zeit": jetzt - 1, "d1": {"dauer": 301.0, "pos": 0.4, "play": True, "bpm": 124.0}}
r = N.liste(decks, jetzt=jetzt)
ids = [t["id"] for t in r["titel"]]
pruef("Bezug: der laufende Titel wird erkannt (%s)" % (r.get("bezug") or {}).get("titel"), (r.get("bezug") or {}).get("id") == 1)
pruef("nur Passendes: Tonart nach Camelot, Tempo ±6 %% oder halb/doppelt (%s)" % ids, set(ids) == {2, 3, 4, 5, 8, 11})
pruef("gleiche Tonart und Tempo zuerst, schon gespielte ganz hinten (%s)" % ids, ids[0] == 2 and ids[-1] == 8)
pruef("nie der laufende Titel selbst", 1 not in ids)
g = {t["id"]: t for t in r["titel"]}
pruef("Begründung lesbar (%s / %s / %s)" % (g[2]["grund"], g[3]["grund"], g[5]["grund"]),
      "8A" in g[2]["grund"] and "gleiche Tonart" in g[2]["grund"] and "Nachbar" in g[3]["grund"]
      and "Dur/Moll" in g[4]["grund"] and "halbes Tempo" in g[5]["grund"] and "schon gespielt" in g[8]["grund"])

# zwei Decks laufen: Bezug ist das mit mehr Restzeit (das neue nach einem Übergang)
d2 = dict(decks, d1={"dauer": 301.0, "pos": 0.97, "play": True, "bpm": 124.0}, d2={"dauer": 250.0, "pos": 0.1, "play": True, "bpm": 123.0})
N._speicher.clear()
pruef("zwei Decks: Bezug ist das neuere (mehr Restzeit)", (N.liste(d2, jetzt=jetzt).get("bezug") or {}).get("id") == 3)

# nichts läuft / Mixxx meldet nichts mehr
pruef("nichts läuft: der geladene Titel zählt", N.liste({"zeit": jetzt, "d1": {"dauer": 301.0, "pos": 0, "play": False, "bpm": 124}}, jetzt=jetzt)["bezug"] is not None)
pruef("nichts geladen: Hinweis statt Liste", N.liste({"zeit": jetzt}, jetzt=jetzt)["titel"] == [] and "laden" in N.liste({"zeit": jetzt}, jetzt=jetzt)["grund"])
b_ = N.bezug_deck({"zeit": jetzt, "d2": {"dauer": 301.0, "pos": 0.1, "play": True, "bpm": 124.0, "tempo": 128.0}}, jetzt)
pruef("verglichen wird mit dem Tempo, das gerade läuft (nach Sync)", b_["tempo"] == 128.0 and b_["bpm"] == 124.0)
pruef("alte Meldung (Mixxx weg): keine Liste", N.liste(dict(decks, zeit=jetzt - 120), jetzt=jetzt)["titel"] == [])
pruef("Bibliothek fehlt: Hinweis, kein Absturz", N.liste(decks, jetzt=jetzt, db=os.path.join(T, "fehlt.sqlite"))["grund"] != "")

# sparsam: dieselbe Lage → aus dem Zwischenspeicher (keine neue Abfrage)
N._speicher.clear()
abfragen = [0]
echt = N._abfrage


def zaehlen(*a, **k):
    abfragen[0] += 1
    return echt(*a, **k)


N._abfrage = zaehlen
for _ in range(5):
    N.liste(decks, jetzt=jetzt)
pruef("fünfmal geöffnet = eine Abfrage (%d)" % abfragen[0], abfragen[0] == 1)
N.liste(dict(decks, zeit=jetzt + 60), jetzt=jetzt + 61)
pruef("nach 60 s neu gerechnet", abfragen[0] == 2)
N._abfrage = echt
ab = time.perf_counter()
N._speicher.clear()
N.liste(decks, jetzt=jetzt)
pruef("eine Rechnung dauert wenige ms (%.1f ms)" % ((time.perf_counter() - ab) * 1000), time.perf_counter() - ab < 0.2)

# --- Menü-Seite mit Tk-Attrappe
json.dump(decks, open(os.environ["ZS_DJ_DECKS"], "w"))


class Wurzel:
    def __init__(self):
        self.nach = []
    def overrideredirect(self, *a): pass
    def winfo_screenwidth(self): return 800
    def winfo_screenheight(self): return 480
    def geometry(self, *a): pass
    def configure(self, **k): pass
    def after(self, ms, f=None, *a): self.nach.append(f); return 1
    def after_cancel(self, *a): pass
    def lift(self): pass
    def attributes(self, *a): pass
    def update(self): pass
    def winfo_exists(self): return True
    def destroy(self): self.zu = True
    def mainloop(self): pass


class Leinwand(C):
    def __init__(self, root, width=800, height=480, **k):
        super().__init__(width, height)
    def pack(self, **k): pass
    def bind(self, *a): pass


tk = types.ModuleType("tkinter")
tk.Tk = Wurzel
tk.Canvas = Leinwand
sys.modules["tkinter"] = tk
spec = importlib.util.spec_from_file_location("dj_menue", os.path.join(HIER, "dj", "dj-menue.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
m.SOCK = os.path.join(T, "menue.sock")
m.an_mixxx = lambda cc, w: True
m.ausfuehren = lambda a: None
m.musik_laeuft = lambda: True
m.anzahl_titel = lambda: 10
m.sticks = lambda: []
m.zentrale_adresse = lambda: "192.168.0.9:8091"
gestartet = []
m.losgeloest = lambda args: gestartet.append(args)
m.naechster.DB = db
m.naechster._speicher.clear()
men = m.Menue()
men.zeichnen()
pruef("Startseite: Kachel „🎯 Passt als Nächstes“", any(h[4] == "naechster" for h in men.hits))
men.ausloesen("naechster")
texte = " ".join(str(i[3]) for i in men.cv.items.values() if isinstance(i, tuple))
pruef("Seite zeigt Bezug und passende Titel", men.seite == "naechster" and "Jetzt" in texte and "Am 125" in texte and "F#m 124" not in texte)
pruef("Laden-Knöpfe ◀ A / B ▶ an jeder Zeile", sum(1 for h in men.hits if h[4].startswith("n-laden:")) >= 2 * 4)
men.n_taste("DOWN")
pruef("Pfeil runter wählt den zweiten", men.n_index == 1)
zweiter = str(men.n_erg["titel"][1]["id"])
men.n_taste("SEL")
pruef("SEL lädt den gewählten ins freie Deck (%s)" % gestartet[-1:], gestartet and gestartet[-1][:3] == ["laden", zweiter, "3"])
men2 = m.Menue()
men2.ausloesen("naechster")
men2_erster = men2.n_erg["titel"][0]["id"]
men2.ausloesen("n-laden:2:0")
pruef("◀ A / B ▶ antippen lädt in Deck B (%s)" % gestartet[-1:], gestartet[-1][:3] == ["laden", str(men2_erster), "2"])
men3 = m.Menue()
men3.ausloesen("naechster")
men3.n_taste("BACK")
pruef("BACK zurück zur Startseite", men3.seite == "start")

if fehler:
    print(f"{fehler} Fehler")
    sys.exit(1)
print("Passt als Nächstes: alles in Ordnung")
