#!/usr/bin/env python3
"""„Der Beat bleibt in der Hand“ (ZynSimple 11.01) – ohne Gerät, ohne Mixxx:

  1. zyngemeinsam.tasten (API 2.2): MenueWeiche, gehoert_menue, menue_durchreichen, menue_karte – die gemeinsame Regel
     für alle Apps; dazu ein Zufallstest (jedes Loslassen geht dorthin, wo sein Druck hinging; nichts hängt).
  2. DJ-Helfer (dj/dj-helfer.py): MenueWeg verteilt bei offenem DJ-Menü – F1/PLAY/STOP/Regler 3 an Mixxx, Pfeile/SEL/
     Regler 1 ans Menü, Ebenen-Taste nur angetippt = nichts; Licht (Leds.karte) = Menü-Tasten + Mixxx.
  3. DJ-Menü oben (dj/menue_oben.py): „Was spielt gerade“-Leiste + Balken je laufendem Deck, Restzeit, rot blinkend in der
     Endphase, nur Geändertes wird neu gesetzt; im DJ-Menü (dj/dj-menue.py) liegt die Leiste über dem Menü, Echo und
     Tastenkarte kommen vom Helfer an.
"""
import importlib.util
import json
import os
import random
import sys
import tempfile
import types

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(WURZEL, "dj"), os.path.join(WURZEL, "gemeinsam"), HIER]
T = tempfile.mkdtemp()
os.environ.update(ZG_DATEN=T, ZG_MIDI_WEG=os.path.join(T, "midi-weg.json"), ZG_MIDI_AKTIV=os.path.join(T, "aktiv.json"),
                  ZS_AUFTRITT=os.path.join(T, "auftritt-modus"), ZS_EINST=os.path.join(T, "zynsimple.json"))
import zyngemeinsam  # noqa: E402
from zyngemeinsam import tasten  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"), flush=True)
    fehler += 0 if ok else 1


# ---------------------------------------------------------------------------------------------------------------------
# 1. Bibliothek
# ---------------------------------------------------------------------------------------------------------------------
pruef("API 2.2: HAT_MENUE_DURCHREICHEN, API_UNTERVERSION ≥ 2",
      tasten.HAT_MENUE_DURCHREICHEN and zyngemeinsam.API_UNTERVERSION >= 2 and zyngemeinsam.API_VERSION == 2)
pruef("Menü-Tasten: Pfeile, SEL, BACK, MENU – Regler 1",
      set(tasten.MENUE_TASTEN) == {"UP", "DOWN", "LEFT", "RIGHT", "SEL", "BACK", "MENU"} and tasten.MENUE_REGLER == (1,))
pruef("gehoert_menue: F1/PLAY/Regler 3 nicht, UP/SEL/BACK/Regler 1 schon",
      not tasten.gehoert_menue("F1") and not tasten.gehoert_menue("PLAY") and not tasten.gehoert_menue(3)
      and tasten.gehoert_menue("UP") and tasten.gehoert_menue("SEL") and tasten.gehoert_menue("BACK")
      and tasten.gehoert_menue("DREH1") and tasten.gehoert_menue(1))
pruef("gehoert_menue mit gehaltener Ebene: Pfeile/SEL/Regler 1 an die Seite, BACK und MENU bleiben beim Menü",
      not tasten.gehoert_menue("UP", ebene_gehalten=True) and not tasten.gehoert_menue(1, ebene_gehalten=True)
      and tasten.gehoert_menue("BACK", ebene_gehalten=True) and tasten.gehoert_menue("MENU", ebene_gehalten=True))

UHR = [0.0]
w = tasten.MenueWeiche(uhr=lambda: UHR[0])
pruef("F1 drücken/loslassen → Seite", w.druck("F1") == [("seite", "F1", True)] and w.los("F1") == [("seite", "F1", False)])
pruef("PLAY, STOP, TEMPO, REC → Seite", all(w.druck(n)[0][0] == "seite" and w.los(n)[0][0] == "seite"
                                           for n in ("PLAY", "STOP", "TEMPO", "REC")))
pruef("▲ SEL BACK MENU → Menü", all(w.druck(n) == [("menue", n, True)] and w.los(n) == [("menue", n, False)]
                                   for n in ("UP", "SEL", "BACK", "MENU")))
pruef("Regler 1 → Menü, Regler 2–4 → Seite",
      w.drehen(1) == [("menue", "DREH1", None)] and all(w.drehen(k) == [("seite", f"DREH{k}", None)] for k in (2, 3, 4)))
pruef("PAD antippen: nichts an die Seite, nur „angetippt“", w.druck("PAD") == [] and w.los("PAD") == [("angetippt", "PAD", False)])
ev = w.druck("PAD")
ev += w.druck("F1")
pruef("PAD halten + F1: erst PAD, dann F1 an die Seite (Ebene + Nummer)",
      ev == [("seite", "PAD", True), ("seite", "F1", True)] and w.ebene_gehalten() == "PAD")
pruef("… mit gehaltener Ebene geht auch ▲ an die Seite (Nummern-Taste), BACK bleibt beim Menü",
      w.druck("UP") == [("seite", "UP", True)] and w.los("UP") == [("seite", "UP", False)]
      and w.druck("BACK")[0][0] == "menue" and w.los("BACK")[0][0] == "menue")
pruef("… Loslassen: F1 und PAD an die Seite (PAD nie als Antippen)",
      w.los("F1") == [("seite", "F1", False)] and w.los("PAD") == [("seite", "PAD", False)] and w.ebene_gehalten() is None)
w.druck("CTRL")
ev = w.drehen(1)
pruef("CTRL halten + Regler 1: CTRL nachgeholt, Regler 1 an die Seite (Effekte)",
      ev == [("seite", "CTRL", True), ("seite", "DREH1", None)])
pruef("… CTRL loslassen → Seite", w.los("CTRL") == [("seite", "CTRL", False)])
w.druck("F2")
pruef("Druck vor dem Menü-Wechsel: Loslassen folgt dem Druck", w.los("F2") == [("seite", "F2", False)])
pruef("Loslassen ohne bekannten Druck: nach der Regel", w.los("UP") == [("menue", "UP", False)]
      and w.los("F3") == [("seite", "F3", False)])
w.druck("ZS3")
UHR[0] += 30
pruef("verlorenes Loslassen einer Ebene heilt sich nach 20 s", w.drehen(1) == [("menue", "DREH1", None)])
w.druck("MIXER")
w.zuruecksetzen()
pruef("Menü zu mit zurückgehaltener Ebene: ihr Loslassen tut nichts", w.los("MIXER") == [("nichts", "MIXER", False)])

seite = {"F1": ("Pad-Effekt 1", (160, 60, 0)), "PLAY": ("Deck A ▶", (0, 140, 40)), "UP": ("Titel hoch", (40, 30, 20)),
         "SEL": ("Titel laden", (1, 2, 3)), "PAD": ("Pad-Seite", (150, 100, 20)), "DREH1": ("Titel wählen", (1, 1, 1)),
         "DREH3": ("Filter A", (2, 2, 2)), "STOP": ("Panik", (160, 10, 10))}
k = tasten.menue_durchreichen(seite)
pruef("menue_durchreichen: F1/PLAY/STOP/Regler 3 von der Seite",
      k["F1"] == seite["F1"] and k["PLAY"] == seite["PLAY"] and k["STOP"] == seite["STOP"] and k["DREH3"] == seite["DREH3"])
pruef("… Pfeile gold, SEL warmweiß, BACK kupfer, MENU gold, Regler 1 = wählen",
      k["UP"][1] == tasten.GOLD and k["SEL"][1] == tasten.WARMWEISS and k["BACK"][1] == tasten.KUPFER
      and k["MENU"][1] == tasten.GOLD and "wählen" in k["DREH1"][0])
pruef("… Ebenen-Taste matt mit „halten + Taste“", k["PAD"][1] == tasten.matt((150, 100, 20), 0.3) and "halten" in k["PAD"][0])
kg = tasten.menue_durchreichen(seite, gehalten="PAD")
pruef("… mit gehaltener Ebene: ganze Seite (▲ = Titel hoch), PAD warmweiß, BACK/MENU vom Menü",
      kg["UP"] == seite["UP"] and kg["PAD"][1] == tasten.WARMWEISS and kg["BACK"][1] == tasten.KUPFER)
pruef("… nie Blau", all(not (e[1][2] > e[1][0] and e[1][2] > e[1][1]) for e in list(k.values()) + list(kg.values())
                       if e[1] != (1, 2, 3)))

# Zufallstest: tausende Folgen – kein Fehler, jedes Loslassen folgt seinem Druck, keine Ebene bleibt hängen
random.seed(7)
namen = [n for reihe in tasten.LAGE for n in reihe]
ok, gedrueckt, ziele = True, set(), {}
w = tasten.MenueWeiche(uhr=lambda: UHR[0])
try:
    for _ in range(20000):
        r = random.random()
        if r < 0.45:
            n = random.choice([x for x in namen if x not in gedrueckt] or namen)
            if n in gedrueckt:
                continue
            gedrueckt.add(n)
            for z, nn, an in w.druck(n):
                ziele[nn] = z
        elif r < 0.9 and gedrueckt:
            n = random.choice(sorted(gedrueckt))
            gedrueckt.discard(n)
            for z, nn, an in w.los(n):
                if z in ("seite", "menue") and ziele.get(nn, z) != z:
                    ok = False
                ziele.pop(nn, None)
        else:
            w.drehen(random.randint(1, 4))
        if not gedrueckt and w.ebene_gehalten() is not None:
            ok = False
except Exception as e:
    ok = False
    print("Zufall:", e)
pruef("Zufallstest: 20000 Eingaben, jedes Loslassen folgt seinem Druck, keine Ebene hängt", ok)

# ---------------------------------------------------------------------------------------------------------------------
# 2. DJ-Helfer
# ---------------------------------------------------------------------------------------------------------------------
os.environ["ZYNCORE_LIB"] = os.path.join(T, "keine.so")
spec = importlib.util.spec_from_file_location("dj_helfer", os.path.join(WURZEL, "dj", "dj-helfer.py"))
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)
h.tb.DATEI = os.path.join(T, "tasten.json")
pruef("DJ-Helfer lädt die Weiche aus der Bibliothek", h.menue_weiche_laden() is not None)
menue, mixxx, regler = [], [], []
weg = h.MenueWeg(h.menue_weiche_laden(), menue.append, lambda n, an: mixxx.append((n, an)),
                 lambda: {"F1": ("Pad-Effekt 1", (1, 1, 1)), "PLAY": ("Deck A ▶ / ❚❚", (1, 1, 1))})
for n in ("F1", "PLAY", "STOP"):
    weg.druck(n)
    weg.los(n)
weg.drehen(3, 2, lambda nr, d: regler.append((nr, d)))
pruef("DJ-Menü offen: F1, PLAY, STOP und Regler 3 gehen an Mixxx",
      mixxx == [("F1", True), ("F1", False), ("PLAY", True), ("PLAY", False), ("STOP", True), ("STOP", False)]
      and regler == [(3, 2)], (mixxx, regler))
pruef("… mit Tasten-Echo im Menü", "ECHO:F1: Pad-Effekt 1" in menue and "ECHO:PLAY: Deck A ▶ / ❚❚" in menue, menue)
menue.clear(); mixxx.clear(); regler.clear()
weg.druck("DOWN"); weg.los("DOWN"); weg.druck("SEL"); weg.los("SEL"); weg.druck("DREH1"); weg.los("DREH1")
weg.drehen(1, -1, lambda nr, d: regler.append((nr, d)))
pruef("… ▼, SEL, Regler 1 (drücken = SEL, drehen) gehen ans Menü, nicht an Mixxx",
      menue == ["DOWN", "LOS:DOWN", "SEL", "SEL", "DREH:-1"] and not mixxx and not regler, (menue, mixxx))
menue.clear()
weg.druck("ZS3"); weg.los("ZS3")
pruef("… ZS3 nur angetippt: nichts an Mixxx (Liste wechselt nicht), nur ein Hinweis",
      not mixxx and menue and menue[0].startswith("ECHO:ZS3"), menue)
weg.druck("ALT"); weg.druck("F1"); weg.los("F1"); weg.los("ALT")
pruef("… ALT halten + F1: ALT, F1 an Mixxx (Pad 5), Loslassen auch",
      mixxx == [("ALT", True), ("F1", True), ("F1", False), ("ALT", False)], mixxx)
q = open(os.path.join(WURZEL, "dj", "dj-helfer.py"), encoding="utf-8").read()
pruef("DJ-Helfer: PLAY ist im Menü nicht mehr SEL (nur ohne neue Bibliothek)", '"PLAY": "SEL"' in q and "MENUE_NAV" in q
      and '"PLAY"' not in q.split("MENUE_NAV = ")[1].split("\n")[0])
leds = h.Leds()
leds.stand.update({"F1": 2, "PLAY": 4, "UP": 1, "SEL": 5})
leds.tg = h.weiche_tg()
k0 = leds.karte()
leds.menue_setzen(True)
k1 = leds.karte()
pruef("Licht im DJ-Menü: F1/PLAY wie in Mixxx, ▲ gold, SEL warmweiß, BACK kupfer",
      k1["F1"][1] == k0["F1"][1] == h.FARBE[2] and k1["PLAY"][1] == h.FARBE[4] and k1["UP"][1] == tasten.GOLD
      and k1["SEL"][1] == tasten.WARMWEISS and k1["BACK"][1] == tasten.KUPFER, k1)
leds.menue_setzen(True, "CTRL")
pruef("… CTRL gehalten: ganze Mixxx-Belegung, CTRL warmweiß", leds.karte()["UP"][1] == h.FARBE[1]
      and leds.karte()["CTRL"][1] == tasten.WARMWEISS)
d = json.loads(h.karte_text(leds.karte(), "CTRL"))
pruef("Tastenkarte fürs Menü: eine Zeile JSON mit Titel und Farben", d["titel"].startswith("CTRL gehalten")
      and d["tasten"]["F1"][1].startswith("#") and len(h.karte_text(leds.karte(), "CTRL").encode()) < 8000)

# ---------------------------------------------------------------------------------------------------------------------
# 3. DJ-Menü oben: Leiste + Deck-Balken
# ---------------------------------------------------------------------------------------------------------------------
import menue_oben as mo  # noqa: E402
from canvas_attrappe import C  # noqa: E402

pruef("Restzeit als −m:ss", mo.zeit_text(83.4) == "−1:23" and mo.zeit_text(0) == "−0:00")
jetzt = 1000.0
d = {"zeit": jetzt - 1.0, "d1": {"dauer": 200.0, "pos": 0.5, "play": True, "bpm": 124.0},
     "d2": {"dauer": 180.0, "pos": 0.9, "play": False, "bpm": 120.0}}
s = mo.deck_stand(d, jetzt, 30, lambda dauer, bpm: "Orb – Little Fluffy Clouds")
pruef("nur laufende Decks, Stelle läuft seit der Meldung weiter",
      len(s) == 1 and s[0]["deck"] == "A" and abs(s[0]["anteil"] - 0.505) < 1e-6 and abs(s[0]["rest"] - 99.0) < 1e-6
      and s[0]["rest_text"] == "−1:39" and not s[0]["ende"], s)
d["d2"]["play"] = True
s = mo.deck_stand(d, jetzt, 30)
pruef("beide laufen: B in der Endphase (17 s < 30 s), Titel fehlt noch → „Deck B“",
      len(s) == 2 and s[1]["ende"] and s[1]["titel"] == "Deck B" and not s[0]["ende"], s)
pruef("Endphase einstellbar (10 s → noch nicht), aus = nie",
      not mo.deck_stand(d, jetzt, 10)[1]["ende"] and not mo.deck_stand(d, jetzt, 0)[1]["ende"])
pruef("alte Meldung (Mixxx weg) → keine Balken", mo.deck_stand(dict(d, zeit=jetzt - 60), jetzt) == [])
pruef("blinkt 2 × je Sekunde", mo.blink_an(0.0) and not mo.blink_an(0.3) and mo.blink_an(0.5))


class Lw(C):
    formen_bewegen = True

    def __init__(self):
        super().__init__(800, 80)
        self.aufrufe = 0

    def itemconfig(self, i, **kw):
        self.aufrufe += 1
        return super().itemconfig(i, **kw)

    def coords(self, i, *p):
        self.aufrufe += 1
        return super().coords(i, *p)


from zyngemeinsam import zustand  # noqa: E402

M = [0.0]
WAND = [jetzt]
deckdaten = [d]
cv = Lw()
ob = mo.Oben(cv, 800, 480, zustand=zustand, decks=lambda: deckdaten[0], titel=lambda dauer, bpm: "Orb – Little Fluffy Clouds",
             ende_s=lambda: 30, uhr=lambda: M[0], wanduhr=lambda: WAND[0])
n0 = len(cv.items)
ob.takt()
svg = cv.svg()
pruef("Leiste oben: ▶, Tempo 124, Takt-Feld, Last, Schloss", "▶" in svg and "124" in svg and "%" in svg, svg[:300])
pruef("Balken: A und B mit Titel und Restzeit", "Orb – Little" in svg and "−1:39" in svg and "−0:17" in svg)
fi_b = ob.decks_el[1]["fi"]
farbe1 = cv.items[fi_b][3].get("fill")
M[0] = 0.25
ob.takt()
farbe2 = cv.items[fi_b][3].get("fill")
pruef("B in der Endphase blinkt rot (Farbe wechselt zwischen hell- und dunkelrot)",
      {farbe1, farbe2} == {mo.ROT, mo.ROT_DUNKEL}, (farbe1, farbe2))
pruef("A nicht rot", cv.items[ob.decks_el[0]["fi"]][3].get("fill") == mo.GOLD)
pruef("keine neuen Elemente nach dem ersten Bild (flüssig)", len(cv.items) == n0)
cv.aufrufe = 0
M[0] = 0.75
ob.takt()
pruef("ein Takt ohne Änderung (außer Blinken) setzt kaum etwas neu", cv.aufrufe <= 2, cv.aufrufe)
deckdaten[0] = dict(d, d1=dict(d["d1"], play=False), d2=dict(d["d2"], play=False))
M[0] = 2.0
ob.takt()
svg = cv.svg()
pruef("nichts läuft: Balken weg, Hinweis da", "kein Deck läuft" in svg and "−1:39" not in svg)
ob.echo("F1: Pad-Effekt 1")
pruef("Tasten-Echo oben rechts", "F1: Pad-Effekt 1" in cv.svg())
M[0] = 4.0
ob.takt()
pruef("… nach gut 1 s wieder weg", "F1: Pad-Effekt 1" not in cv.svg())

# Titel im Hintergrund aus der Mixxx-Bibliothek
import sqlite3  # noqa: E402
db = os.path.join(T, "mixxxdb.sqlite")
con = sqlite3.connect(db)
con.execute("CREATE TABLE library (id INTEGER, artist TEXT, title TEXT, bpm REAL, duration REAL, mixxx_deleted INTEGER)")
con.execute("INSERT INTO library VALUES (1, 'The Orb', 'Blue Room', 120, 200.0, 0), (2, 'Andere', 'Falsch', 90, 200.1, 0)")
con.commit()
con.close()
ts = mo.TitelSucher(db)
erst = ts(200.0, 121)
import time  # noqa: E402
for _ in range(100):
    if not ts.laeuft:
        break
    time.sleep(0.02)
pruef("Titel: erst None (sucht im Hintergrund), dann aus der Bibliothek (Tempo entscheidet)",
      erst is None and ts(200.0, 121) == "The Orb – Blue Room", ts.bekannt)

# DJ-Menü mit Tk-Attrappe: Leiste über dem Menü, Echo und Tastenkarte vom Helfer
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


class Leinwand(C):
    formen_bewegen = True

    def __init__(self, root, width=800, height=480, **k):
        super().__init__(width, height)
    def pack(self, **k): pass
    def bind(self, *a): pass


tk = types.ModuleType("tkinter")
tk.Tk = Wurzel
tk.Canvas = Leinwand
sys.modules["tkinter"] = tk
os.environ["ZS_DECKS"] = os.path.join(T, "decks.json")
spec = importlib.util.spec_from_file_location("dj_menue", os.path.join(WURZEL, "dj", "dj-menue.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
m.SOCK = os.path.join(T, "menue.sock")
m.musik_laeuft = lambda: True
m.anzahl_titel = lambda: 8
m.sticks = lambda: []
m.zentrale_adresse = lambda: "192.168.0.9:8091"
m.menue_oben.decks_lesen = lambda pfad=None: None
men = m.Menue()
men.oben.decks = lambda: {"zeit": time.time(), "d1": {"dauer": 240.0, "pos": 0.95, "play": True, "bpm": 126.0}}
men.oben.titel = lambda dauer, bpm: "Moderat – Bad Kingdom"
men.oben_takt()
pruef("DJ-Menü: Leiste + Balken oben, Menü darunter (Platz abgezogen)",
      men.oben is not None and men.H == 480 - men.oben_h and men.oben_h >= 70
      and "Moderat – Bad Kingdom" in men.oben_cv.svg() and all(y1 <= men.H for *_, y1, _k in men.hits),
      (men.oben_h, men.H))
pruef("… letzter Rest (12 s) → Balken rot", men.oben.decks_el[0]["fi"] in men.oben_cv.items
      and men.oben_cv.items[men.oben.decks_el[0]["fi"]][3].get("fill") in (mo.ROT, mo.ROT_DUNKEL))
import socket  # noqa: E402
sk = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
karte = h.karte_text({"F1": ("Pad-Effekt 1", (160, 60, 0)), "UP": ("▲ wählen", (150, 100, 20))}, "PAD")
for text in ("ECHO:PLAY: Deck A ▶ / ❚❚", "KARTE:" + karte):
    sk.sendto(text.encode(), m.SOCK)
men.tasten()
pruef("Echo vom Helfer erscheint oben", "PLAY: Deck A" in men.oben_cv.svg())
pruef("Tastenkarte vom Helfer erscheint im Menü", "PAD gehalten" in men.cv.svg() and "Pad-Effekt 1" in men.cv.svg())
sk.sendto(b"KARTE:", m.SOCK)
men.tasten()
pruef("… und geht wieder weg", "PAD gehalten" not in men.cv.svg())
if len(sys.argv) > 2 and sys.argv[1] == "bilder":
    os.makedirs(sys.argv[2], exist_ok=True)
    sk.sendto(("KARTE:" + karte).encode(), m.SOCK)
    men.tasten()
    with open(os.path.join(sys.argv[2], "dj-menue-oben.svg"), "w") as f:
        f.write(men.oben_cv.svg())
    with open(os.path.join(sys.argv[2], "dj-menue.svg"), "w") as f:
        f.write(men.cv.svg())
men.schliessen()

print("Menü-Weiche: alles in Ordnung" if not fehler else f"Menü-Weiche: {fehler} Fehler")
sys.exit(1 if fehler else 0)
