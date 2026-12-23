#!/usr/bin/env python3
"""DJ-Pult 📁 Ordner (dj/ordner.py + Seite „ordner“ in dj/dj-menue.py): Interpret ▸ Album ▸ Titel aus der
Mixxx-Bibliothek, Ordner zu/auf, „Alle aufklappen“, A–Z, Tasten, Laden über Mixxx' Suche – mit Tk-Attrappe.
Mit „bilder ORDNER“ werden die Seiten zusätzlich als SVG gespeichert."""
import importlib.util
import json
import os
import random
import sqlite3
import sys
import tempfile
import types

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="dj-ordner-")
os.environ.update(ZS_DJ_DATEN=os.path.join(T, "dj"), ZS_EINST=os.path.join(T, "zynsimple.json"),
                  ZS_DJ_ORDNER_STAND=os.path.join(T, "ordner-stand.json"), ZS_STEMS_LISTE=os.path.join(T, "sl.json"),
                  ZS_KOMBIS=os.path.join(T, "kombis.json"), ZS_PADS=os.path.join(T, "pads.json"))
os.makedirs(os.path.join(T, "dj", ".mixxx"))
sys.path.insert(0, os.path.join(HIER, "dj"))
sys.path.insert(0, os.path.join(HIER, "tests"))
from canvas_attrappe import C  # noqa: E402

fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


# --- Bibliothek
db = os.path.join(T, "dj", ".mixxx", "mixxxdb.sqlite")
con = sqlite3.connect(db)
con.executescript("""
CREATE TABLE track_locations (id INTEGER PRIMARY KEY, location TEXT, fs_deleted INTEGER DEFAULT 0);
CREATE TABLE library (id INTEGER PRIMARY KEY, location INTEGER, mixxx_deleted INTEGER DEFAULT 0, artist TEXT,
  album_artist TEXT, album TEXT, title TEXT, tracknumber TEXT, bpm REAL, key_id INTEGER, duration REAL);
""")
titel = [  # id, artist, album_artist, album, title, nr, pfad
    (1, "The Orb", "", "Adventures", "Little Fluffy Clouds", "2", "/m/The Orb/Adventures/02.flac"),
    (2, "The Orb", "", "Adventures", "Perpetual Dawn", "1", "/m/The Orb/Adventures/01.flac"),
    (3, "The Orb", "", "U.F.Orb", "Blue Room", "1/7", "/m/The Orb/U.F.Orb/01.flac"),
    (4, "Ólafur Arnalds", "", "Some Kind of Peace", "Saman", "3", "/m/Olafur/SKOP/03.mp3"),
    (5, "Moby", "Various", "Chill Sampler", "Porcelain", "1", "/m/Various/Chill/01.mp3"),
    (6, "Air", "Various", "Chill Sampler", "La Femme d'Argent", "2", "/m/Various/Chill/02.mp3"),
    (7, "", "", "", "", "", "/m/USB/Mixe/Waldfest 2026.mp3"),
    (8, "aphex twin", "", "", "Xtal", "", "/m/aphex/Xtal.flac"),
    (9, "Weg", "", "Gelöscht", "Weg", "", "/m/weg.mp3"),
]
for i, (tid, ar, aa, al, ti, nr, pfad) in enumerate(titel, 1):
    con.execute("INSERT INTO track_locations (id, location) VALUES (?, ?)", (i, pfad))
    con.execute("INSERT INTO library (id, location, mixxx_deleted, artist, album_artist, album, title, tracknumber, bpm, "
                "key_id, duration) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (tid, i, 1 if tid == 9 else 0, ar, aa, al, ti, nr, 120 + tid, (tid % 24) + 1, 300))
con.commit()
con.close()

import ordner  # noqa: E402
ordner.DB = db
d = ordner.laden_daten()
namen = [k["name"] for k in d]
pruef(f"Interpreten sortiert (A, Ó wie O, „The“ egal, Unbekannte ans Ende): {namen}",
      namen == ["aphex twin", "Ólafur Arnalds", "The Orb", "Various", "Ohne Interpret"])
orb = d[2]
pruef("The Orb: zwei Alben, Titel nach Nummer", [a["name"] for a in orb["alben"]] == ["Adventures", "U.F.Orb"]
      and [t["titel"] for t in orb["alben"][0]["titel"]] == ["Perpetual Dawn", "Little Fluffy Clouds"])
pruef("Sampler: Album-Interpret ist der Ordner, wer singt steht beim Titel",
      [t["titel"] for t in d[3]["alben"][0]["titel"]] == ["Moby – Porcelain", "Air – La Femme d'Argent"])
pruef("ohne Album: Ordnername / „Einzelne Titel“", d[4]["alben"][0]["name"] == "Mixe" and d[0]["alben"][0]["name"] == "aphex")
pruef("gelöschte Titel fehlen", all(t["id"] != 9 for k in d for a in k["alben"] for t in a["titel"]))
pruef("Tonart: Camelot, Open Key, Noten", ordner.tonart(22) == "8A" and ordner.tonart(22, "OpenKey") == "1m"
      and ordner.tonart(1, "OpenKey") == "1d" and ordner.tonart(22, "Traditional") == "Am" and ordner.tonart(0) == "")
pruef("Album-Suche für Mixxx", ordner.album_suche([3, 4, 5]) == "id:3 | id:4 | id:5")

# --- Laden über Mixxx' Suche (ohne echtes xdotool)
import bibliothek  # noqa: E402
bibliothek.FOKUS = bibliothek.DECKS = "/gibt/es/nicht"
bibliothek._x_fokus = lambda: None
befehle, getippt = [], []
ordner.laden(42, 2, [41, 42, 43], senden=lambda cc, w: befehle.append((cc, w)), schlaf=lambda s: None,
             xdo=lambda *a: getippt.append(a) or 0)
pruef("Laden: Suchfeld → „id:42“ → Deck B (sicher, CC 113 12) → Album als Liste → zurück in die Liste",
      [b for b in befehle if b != (112, 3)][:2] == [(112, 1), (113, 12)] and ("type", "--delay", "4", "id:42") in getippt
      and ("type", "--delay", "4", "id:41 | id:42 | id:43") in getippt and befehle[-1] == (112, 3))
t_ = [a[-1] for a in getippt]
pruef("nach dem Tippen: Ergänzung aus dem Verlauf löschen, dann das Suchfeld verlassen (rechnet die Suche)",
      t_[t_.index("id:42"):][:3] == ["id:42", "Delete", "Escape"])
# Meldet Mixxx zurück, wer die Tastatur hat, wird genau darauf gewartet
import tempfile as _t0, time as _z0  # noqa: E401,E402
bibliothek.FOKUS = os.path.join(_t0.mkdtemp(), "fokus")
open(bibliothek.FOKUS, "w").write("3 0")
ablauf = []
def _melden(cc, wv):
    ablauf.append(f"CC{cc}={wv}")
    if cc == 112:
        n_ = [0]
        def spaeter():
            n_[0] += 1
            if n_[0] == 5:
                open(bibliothek.FOKUS, "w").write(f"{wv} {_z0.time() + 1}")
        _melden.spaeter = spaeter
def _schlaf(s):
    if s == 0.01:
        ablauf.append("wartet")
        _melden.spaeter()
def _xdo_t(*a):
    ablauf.append(a[-1])
    if a[-1] == "Escape":
        open(bibliothek.FOKUS, "w").write(f"3 {_z0.time() + 1}")
    return 0
bibliothek.suchen("id:7", _melden, _schlaf, _xdo_t)
pruef(f"getippt wird erst, wenn das Suchfeld die Tastatur hat: {ablauf}",
      ablauf == ["CC112=1"] + ["wartet"] * 5 + ["ctrl+a", "id:7", "Delete", "Escape"])
bibliothek.FOKUS = bibliothek.DECKS = "/gibt/es/nicht"
befehle.clear()
ordner.laden(7, 3, [], senden=lambda cc, w: befehle.append((cc, w)), schlaf=lambda s: None, xdo=lambda *a: 0)
pruef("freies Deck = CC 113 13", (113, 13) in befehle)
# Nachsehen, ob wirklich der richtige Titel im Deck liegt – sonst ein zweites Mal
import json as _j, tempfile as _t, time as _z  # noqa: E401,E402
bibliothek.DECKS = os.path.join(_t.mkdtemp(), "decks.json")
bibliothek.DB = db
lang = sqlite3.connect(db).execute("SELECT duration FROM library WHERE id = 3").fetchone()[0]
def decks(d2):
    with open(bibliothek.DECKS, "w") as f:
        _j.dump({"zeit": _z.time() + 5, "d1": {"dauer": 11.0, "play": True}, "d2": {"dauer": d2, "play": False}}, f)
decks(1.0)
if lang:
    n = []
    def senden(cc, w):
        if cc == 113:
            n.append(w)
            decks(1.0 if len(n) == 1 else lang)
    pruef("falscher Titel im Deck: wird bemerkt und noch einmal geladen",
          bibliothek.titel_laden(3, 12, senden, lambda s: None, lambda *a: 0) is True and n == [12, 12])
# USB-Stick neu einlesen: liegt ein Titel im Deck, ohne Mixxx-Neustart – außer ein DDJ kam neu dazu (den sieht Mixxx nur beim Start)
bibliothek.DECKS = os.path.join(_t.mkdtemp(), "decks.json")
echt_ddj, bibliothek.ddj_neu = bibliothek.ddj_neu, lambda: False
with open(bibliothek.DECKS, "w") as f:
    _j.dump({"zeit": _z.time()}, f)
pruef("Decks leer: einlesen mit Neustart", not bibliothek.live_moeglich())
with open(bibliothek.DECKS, "w") as f:
    _j.dump({"zeit": _z.time(), "d2": {"dauer": 200.0, "play": False}}, f)
pruef("Titel im Deck: einlesen, ohne dass etwas abbricht", bibliothek.live_moeglich())
bibliothek.ddj_neu = lambda: True
pruef("DDJ neu eingesteckt: Neustart, damit er steuert", not bibliothek.live_moeglich())
bibliothek.ddj_neu = echt_ddj
js = open(os.path.join(HIER, "dj", "mixxx", "Zynthian-V5-ZynSimple.js"), encoding="utf-8").read()
pruef("Mapping: 113 mit 11/12/13 lädt nie in ein laufendes Deck, ALT + ZS3 und Hotkey öffnen die Ordner",
      "var sicher = value >= 11" in js and 'if (ZynV5.alt) { ZynV5.sage("O", "")' in js and 'case "ordner": ZynV5.sage("O", "")' in js)

# --- Menü mit Tk-Attrappe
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
import lesbar  # noqa: E402
lesbar.menue_einhaengen(m)                       # nur mit ZS_LESBAR=bericht.json: Texte auf Lesbarkeit prüfen
m.an_mixxx = lambda cc, w: True
m.ausfuehren = lambda a: None
m.musik_laeuft = lambda: False
m.anzahl_titel = lambda: 8
m.sticks = lambda: []
m.zentrale_adresse = lambda: "192.168.0.9:8091"
gestartet = []


m.losgeloest = lambda args: gestartet.append(["python3", "ordner.py"] + args)
bilder = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "bilder" else None


def bild(name):
    if bilder:
        os.makedirs(bilder, exist_ok=True)
        with open(os.path.join(bilder, name + ".svg"), "w") as f:
            f.write(menue.cv.svg())


def im_bild():
    return all(0 <= x0 < x1 <= 800 and 0 <= y0 < y1 <= 480 for x0, y0, x1, y1, _ in menue.hits)


def zeilen():
    return [menue.o_schluessel(z) for z in menue.o_zeilen()]


menue = m.Menue("ordner")
bild("ordner-zu")
pruef("öffnet gleich auf den Ordnern, alle zu: nur Interpreten", menue.seite == "ordner" and len(zeilen()) == 5 and im_bild())
menue.o_taste("DOWN"); menue.o_taste("DOWN")
menue.o_taste("RIGHT")
pruef("▶ öffnet The Orb: zwei Alben (zu)", zeilen()[3:5] == [("The Orb", "Adventures"), ("The Orb", "U.F.Orb")] and len(zeilen()) == 7)
menue.o_taste("RIGHT")
menue.o_taste("SEL")
pruef("▶ geht hinein, SEL öffnet das Album", zeilen()[menue.o_index] == ("The Orb", "Adventures") and len(zeilen()) == 9)
menue.o_taste("DOWN")
bild("ordner-album")
pruef("Titel gewählt: Perpetual Dawn", zeilen()[menue.o_index] == ("The Orb", "Adventures", 2) and im_bild())
pruef("Titel-Zeile hat ◀ A und B ▶ zum Antippen", any(k.startswith("o-laden:1:") for *_, k in menue.hits)
      and any(k.startswith("o-laden:2:") for *_, k in menue.hits))
menue.o_taste("BACK")
pruef("BACK auf einem Titel: hoch zum Album, Album zu", zeilen()[menue.o_index] == ("The Orb", "Adventures") and len(zeilen()) == 7)
menue.o_taste("BACK")
pruef("BACK auf dem Album: hoch zum Interpreten, zu", zeilen()[menue.o_index] == ("The Orb",) and len(zeilen()) == 5)
menue.o_index = 1
menue.o_taste("SEL")
pruef("Interpret mit nur einem Album: Album geht gleich mit auf",
      zeilen()[2:4] == [("Ólafur Arnalds", "Some Kind of Peace"), ("Ólafur Arnalds", "Some Kind of Peace", 4)])
menue.ausloesen("o-alle")
bild("ordner-alle-auf")
pruef("„Alle aufklappen“: jede Zeile da (5 + 6 Alben + 8 Titel)", len(zeilen()) == 5 + 6 + 8 and im_bild())
menue.ausloesen("o-alle")
pruef("„Alle zuklappen“: wieder nur Interpreten", len(zeilen()) == 5)
menue.ausloesen("o-bst:V")
pruef("A–Z: V springt zu Various", zeilen()[menue.o_index] == ("Various",))
menue.o_taste("RIGHT"); menue.o_taste("RIGHT"); menue.o_taste("RIGHT")
pruef("Various ▸ Chill Sampler ▸ erster Titel", zeilen()[menue.o_index] == ("Various", "Chill Sampler", 5))
menue.o_taste("RIGHT")
pruef("▶ auf einem Titel: lädt in Deck B (Album-Ids dabei), Menü zu",
      gestartet and gestartet[-1][2:] == ["laden", "5", "2", "5", "6"] and menue.schliessen in menue.root.nach)
st = json.load(open(os.environ["ZS_DJ_ORDNER_STAND"]))
pruef("Stand gemerkt (offene Ordner, Auswahl)", st["auswahl"] == ["Various", "Chill Sampler", 5] and ["Various", "Chill Sampler"] in st["offen_a"])

menue = m.Menue("ordner")
pruef("wieder geöffnet: dort, wo man war", zeilen()[menue.o_index] == ("Various", "Chill Sampler", 5))
menue.o_taste("LEFT")
pruef("◀ auf einem Titel: Deck A", gestartet[-1][2:5] == ["laden", "5", "1"])
menue = m.Menue("ordner")
menue.ausloesen("o:" + str(menue.o_index))
pruef("gewählten Titel antippen: ins freie Deck", gestartet[-1][2:5] == ["laden", "5", "3"])
menue = m.Menue("ordner")
menue.ausloesen("o-liste")
pruef("„Ganze Liste“: Suche leeren, Menü zu", gestartet[-1][2:] == ["alle"] and menue.root.zu)
menue = m.Menue("ordner")
for _ in range(10):
    menue.o_taste("BACK")
    if getattr(menue.root, "zu", False):
        break
pruef("BACK ganz oben: Menü zu", getattr(menue.root, "zu", False))
menue = m.Menue("")
menue.seite = "einstellungen"
menue.ausloesen("e:ordner")
pruef("auch über ⚙ Einstellungen → Bibliothek erreichbar", menue.seite == "ordner")

# Zufall: nichts stürzt ab, alles im Bild
rnd = random.Random(3)
menue = m.Menue("ordner")
for i in range(3000):
    if getattr(menue.root, "zu", False) or menue.schliessen in menue.root.nach:
        menue = m.Menue("ordner")
    ev = rnd.choice(["UP", "DOWN", "LEFT", "RIGHT", "SEL", "BACK", "DREH:1", "DREH:-1", "DREH:5", "DREH:-4", "TIPP", "TIPP"])
    try:
        if ev == "TIPP":
            if menue.hits:
                k = rnd.choice(menue.hits)[4]
                if not k.startswith("o-laden") or rnd.random() < 0.1:
                    menue.ausloesen(k)
        elif ev in ("LEFT", "RIGHT", "SEL") and menue.o_zeilen() and menue.o_zeilen()[menue.o_index][0] == "t" and rnd.random() < 0.8:
            menue.o_taste("DOWN")
        else:
            menue.o_taste(ev)
        if not getattr(menue.root, "zu", False):
            if menue.seite != "ordner":
                menue.seite = "ordner"
            menue.zeichnen()
            if not im_bild():
                raise AssertionError("Treffer außerhalb des Bildes")
    except Exception as e:
        import traceback
        traceback.print_exc()
        pruef(f"Zufall Schritt {i} ({ev}): {e!r}", False)
        break
else:
    pruef("3000 zufällige Eingaben ohne Fehler", True)

print("Ordner: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
