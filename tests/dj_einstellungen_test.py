#!/usr/bin/env python3
"""DJ-Pult ☰ → ⚙ Einstellungen: Liste, Werte, Mixxx-Übernahme, Doppelte Titel – mit einer Tk-Attrappe (läuft ohne Bildschirm).
Mit Argument „bilder ORDNER“ werden die Seiten zusätzlich als SVG gespeichert (zum Anschauen)."""
import importlib.util
import json
import os
import random
import sys
import tempfile
import types

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="dj-einst-")
os.environ["ZS_EINST"] = os.path.join(T, "zynsimple.json")
os.environ["ZS_DJ_DATEN"] = os.path.join(T, "dj")
os.environ.setdefault("ZS_STEMS_LISTE", os.path.join(T, "stems-liste.json"))
os.environ["ZS_KOMBIS"] = os.path.join(T, "tasten-kombis.json")      # der Zufall tippt auch Hotkeys und Pads an
os.environ["ZS_PADS"] = os.path.join(T, "pads.json")
os.environ["ZS_AUFTRITT"] = os.path.join(T, "auftritt")             # 🎤 schaltet zynsimple/auftritt.py – nie die echte Datei
os.makedirs(os.path.join(T, "dj", ".mixxx"))
sys.path.insert(0, os.path.join(HIER, "dj"))
sys.path.insert(0, os.path.join(HIER, "tests"))
from canvas_attrappe import C  # noqa: E402

fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


import dj_einstellungen as dje  # noqa: E402
dje.OFFEN = os.path.join(T, "offen")

# --- Liste selbst
schluessel = [z[0] for z in dje.ZEILEN]
pruef("Liste: keine doppelten Schlüssel", len(schluessel) == len(set(schluessel)))
for z in dje.ZEILEN:
    if z[4]:
        pruef(f"{z[0]}: Standardwert ist einer der Werte", any(w == dje.STANDARD.get(z[0]) or str(w) == str(dje.STANDARD.get(z[0]))
                                                             for w, _ in z[4]))
        pruef(f"{z[0]}: wirkt sofort oder nach Neuladen", z[5] in ("sofort", "neustart"))
pruef("Schalter-Gruppen in sinnvoller Reihenfolge", [g for i, g in enumerate([z[1] for z in dje.ZEILEN]) if i == 0 or g != dje.ZEILEN[i - 1][1]]
      == ["Ansicht", "Tempo & Tonart", "Titel laden", "Mischen", "Ton", "Bibliothek", "Bedienung"])

# --- Werte: ohne Eintrag gilt, was Mixxx hat, sonst Standard
with open(dje.MIXXX_CFG, "w") as f:
    f.write("[Controls]\nRateRangePercent 16\nkeylockMode 7\n\n[Key]\nKeyNotation OpenKey\n")
pruef("ohne Einstellung: Wert aus mixxx.cfg", dje.wert("dj_mx_tempo") == "16" and dje.anzeige("dj_mx_tonart") == "Open Key (8m)")
pruef("unbekannter Mixxx-Wert → Standard", dje.wert("dj_mx_keylock_art") == "0")
neu, wann = dje.weiter("dj_mx_tempo")
pruef("weiter: nächster Wert, merkt „Übernehmen“", neu == "24" and wann == "neustart" and dje.offen() == ["dj_mx_tempo"])
neu, _ = dje.weiter("dj_mx_tempo", -1)
neu, _ = dje.weiter("dj_mx_tempo", -1)
pruef("zurück: voriger Wert", neu == "10")
for _ in range(len(dje.zeile("dj_mx_tempo")[4])):
    dje.weiter("dj_mx_tempo")
pruef("einmal rum = wieder derselbe", dje.wert("dj_mx_tempo") == "10")
dje.weiter("dj_keylock")
pruef("Schalter: aus → an, wirkt sofort (nicht in „Übernehmen“)", dje.wert("dj_keylock") is True and "dj_keylock" not in dje.offen())
pruef("Live-Befehl Keylock an = 1", dje.live_befehl("dj_keylock", True) == 1 and dje.live_befehl("dj_quantize", False) == 2)
# Übergang lebt in uebergang.json (das Pult ändert ihn auch selbst über MIXER halten + Regler)
dje.setzen("dj_uebergang", 16)
pruef("Übergang: in uebergang.json, nicht doppelt gemerkt", json.load(open(dje.UEBERGANG))["takte"] == 16
      and "dj_uebergang" not in json.load(open(os.environ["ZS_EINST"])))
with open(dje.UEBERGANG, "w") as f:
    json.dump({"takte": 32}, f)
pruef("Übergang: was das Pult geändert hat, gilt", dje.anzeige("dj_uebergang") == "32 Takte")
pruef("Live-Befehl Übergang 32 = 7", dje.live_befehl("dj_uebergang", 32) == 7)

# --- in mixxx.cfg übernehmen
data = {"[Controls]": {"RateRangePercent": "8"}}
einst = json.load(open(os.environ["ZS_EINST"]))
einst["dj_mx_tonart"] = "kaputt"
dje.mixxx_anwenden(data, einst)
pruef("Übernehmen: Tempo-Bereich in [Controls]", data["[Controls"
                                                     "]"]["RateRangePercent"] == "10")
pruef("Übernehmen: unsinnige Werte bleiben draußen", "[Key]" not in data)
pruef("Übernehmen: nicht Eingestelltes bleibt, wie Mixxx es hat", "CueRecall" not in data["[Controls]"])
pruef("Übernehmen: „wartet“ ist danach weg", dje.offen() == [])
fm, fl = dje.fuer_mixxx(einst), dje.fuer_mixxx({})
pruef("Mapping: Keylock nur, wenn eingestellt", fm.get("keylock") is True and "keylock" not in fl and "quantize" not in fl)
pruef("Mapping: Übergang beginnt auf der Eins (Vorgabe), Laden in laufende Decks bekannt", fl["uebergangStart"] == "eins"
      and str(fl.get("ladenLaufend")) in ("0", "1", "2") and dje.live_befehl("dj_ueb_start", "phrase") == 12)

# --- dj-einrichten nimmt beides mit (statisch geprüft, ohne Mixxx)
quelle = open(os.path.join(HIER, "dj", "dj-einrichten.py"), encoding="utf-8").read()
pruef("dj-einrichten: mixxx_anwenden und fuer_mixxx eingebaut", "dj_einstellungen.mixxx_anwenden(data, s)" in quelle
      and "dj_einstellungen.fuer_mixxx(s)" in quelle)
js = open(os.path.join(HIER, "dj", "mixxx", "Zynthian-V5-ZynSimple.js"), encoding="utf-8").read()
xml = open(os.path.join(HIER, "dj", "mixxx", "Zynthian-V5-ZynSimple.midi.xml"), encoding="utf-8").read()
pruef("Mapping: CC 124 da (JS und XML)", "control === 124" in js and "<midino>0x7C</midino>" in xml)

# --- Ansicht: beide Decks immer gleich breit (früher wurde das Deck mit einem Stem-Titel breit, das andere schrumpfte)
import xml.etree.ElementTree as ET  # noqa: E402
haut = ET.parse(os.path.join(HIER, "dj", "mixxx", "skin", "ZynSimple-Glut", "skin.xml")).getroot()
for paar in (("PultDeck1", "PultDeck2"), ("Deck1", "Deck2")):
    gr = [g for g in haut.iter("WidgetGroup") if g.findtext("ObjectName") in paar]
    pruef(f"Ansicht {paar[0][:-1]}: Breite hängt nicht vom Inhalt ab, beide gleich",
          len(gr) == 2 and all(g.findtext("SizePolicy", "").split(",")[0] == "i" for g in gr)
          and gr[0].findtext("MinimumSize") == gr[1].findtext("MinimumSize")
          and int(gr[0].findtext("MinimumSize").split(",")[0]) >= 4 * 54 + 16)      # vier Spur-Knöpfe passen

# --- Tk-Attrappe
class Wurzel:
    def __init__(self):
        self.nach = []
    def overrideredirect(self, *a): pass
    def winfo_screenwidth(self): return 800
    def winfo_screenheight(self): return 480
    def geometry(self, *a): pass
    def configure(self, **k): pass
    def after(self, ms, f=None, *a): self.nach.append(f); return 1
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
m.DUP_STAND = os.path.join(T, "dup-stand.json")
m.DUP_AUFTRAG = os.path.join(T, "auftrag.json")
m.DUP_ERGEBNIS = os.path.join(T, "auftrag.txt")
m.NUR_LADEN = os.path.join(T, "nur-laden")
m.NACHT = os.path.join(T, "nacht")                    # der Zufall tippt auch die Nacht-Analyse an
m.NACHT_WAHL = os.path.join(T, "nacht-wahl")
m.AUFTRITT = os.path.join(T, "auftritt")
gesendet, befohlen = [], []
m.an_mixxx = lambda cc, w: gesendet.append((cc, w)) or True
m.ausfuehren = lambda a: befohlen.append(a)
m.musik_laeuft = lambda: False
m.anzahl_titel = lambda: 120
m.sticks = lambda: []
m.zentrale_adresse = lambda: "192.168.0.9:8091"
import kombis  # noqa: E402
import tastenbelegung  # noqa: E402
kombis.LERNEN = os.path.join(T, "lernen")
tastenbelegung.DATEI = os.path.join(T, "tasten.json")
import bluetooth_verwalter as btv  # noqa: E402   🎧 Bluetooth: nie das echte bluetoothctl/apt – Attrappe statt bluetooth.py
from bt_attrappe import BtAttrappe  # noqa: E402
BT = BtAttrappe(eingerichtet=False)
btv.befehl_ausfuehren = BT
btv.DAUERTEST = os.path.join(T, "dauertest")
btv.AUFTRITT = os.path.join(T, "auftritt")
menue = m.Menue()
bilder = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "bilder" else None


def bild(name):
    if bilder:
        os.makedirs(bilder, exist_ok=True)
        with open(os.path.join(bilder, name + ".svg"), "w") as f:
            f.write(menue.cv.svg())


def im_bild():
    return all(0 <= x0 < x1 <= 800 and 0 <= y0 < y1 <= 480 for x0, y0, x1, y1, _ in menue.hits)


pruef("Startseite: Kachel „Einstellungen“", any(k == "einstellungen" for *_, k in menue.hits))
menue.ausloesen("einstellungen")
bild("einstellungen-oben")
pruef("Einstellungen: Seite offen, alles im Bild", menue.seite == "einstellungen" and im_bild())
n = len(menue.e_eintraege())
gesehen = set()
for _ in range(n + 3):                               # mit dem Drehregler bis ganz unten
    gesehen |= {k[2:] for *_, k in menue.hits if k.startswith("e:")}
    pruef_ok = im_bild()
    if not pruef_ok:
        break
    menue.e_taste("DREH:1")
bild("einstellungen-unten")
pruef("Drehregler: jede Zeile kommt ins Bild, alles bleibt im Rahmen", gesehen == set(schluessel) and pruef_ok)
pruef("Drehregler: unten bleibt unten", menue.e_index == n - 1)
menue.e_index = 0
menue.e_taste("RIGHT")
pruef("◀ ▶ ändern die Ansicht sofort (CC 118)", gesendet[-1] == (118, 0) and dje.wert("dj_ansicht") == "liste")
menue.e_taste("LEFT")
pruef("… und zurück", gesendet[-1] == (118, 1) and dje.wert("dj_ansicht") == "pult")
menue.ausloesen("e:dj_quantize")
pruef("Quantize antippen → sofort an Mixxx (CC 124 = 3)", gesendet[-1] == (124, 3))
menue.ausloesen("e:dj_mx_ladestelle")
menue.zeichnen()
pruef("Neuladen nötig: „Übernehmen“ steht ganz oben", menue.e_eintraege()[0][0] == "uebernehmen")
bild("einstellungen-uebernehmen")
m.musik_laeuft = lambda: True
menue.ausloesen("e:uebernehmen")
pruef("Übernehmen bei laufender Musik: nichts passiert", not befohlen)
m.musik_laeuft = lambda: False
menue.ausloesen("e:uebernehmen")
pruef("Übernehmen: Mixxx lädt neu, ohne die Musik neu einzulesen", befohlen == ["neu-einlesen"] and os.path.exists(m.NUR_LADEN))
befohlen.clear()
# Unterseiten: hin und mit BACK zurück in die Einstellungen
for k in ("hotkeys", "pads", "tasten", "hilfe", "doppelte"):
    menue.seite = "einstellungen"
    menue.ausloesen("e:" + k)
    ok = menue.seite == k and im_bild()
    menue.zurueck()
    pruef(f"Unterseite {k}: öffnet, BACK führt zurück in die Einstellungen", ok and menue.seite == "einstellungen")
menue.zurueck()
pruef("BACK aus den Einstellungen → Startseite", menue.seite == "start")
menue.ausloesen("hotkeys")
menue.zurueck()
pruef("Hotkeys von der Startseite → BACK → Startseite", menue.seite == "start")

# --- Doppelte Titel
import duplikate  # noqa: E402
duplikate.ERGEBNIS = os.path.join(T, "dj", ".duplikate.json")
menue.seite = "doppelte"
menue.zeichnen()
bild("doppelte-leer")
pruef("Doppelte: ohne Suche „nichts zu löschen“", any(k == "dup-weg" for *_, k in menue.hits))
menue.ausloesen("dup-weg")
pruef("… und Löschen tut nichts", not befohlen and not os.path.exists(m.DUP_AUFTRAG))
with open(duplikate.ERGEBNIS, "w") as f:
    json.dump({"zeit": 1764800000, "dateien": 300, "gruppen": [{"art": "gleich", "behalten": "A/x.mp3", "weg": ["B/x.mp3"], "bytes": 9e6}],
               "geister": [{"id": 4, "pfad": "weg.mp3"}], "aehnlich": [], "stem_paare": [{"original": "a.mp3", "stem": "a.stem.mp4"}],
               "weg_dateien": 1, "frei_bytes": 9e6}, f)
with open(m.DUP_STAND, "w") as f:
    json.dump({"laeuft": True, "prozent": 40, "schritt": "vergleiche …", "t": 9e12}, f)
menue.zeichnen()
bild("doppelte-sucht")
menue.ausloesen("dup-weg")
menue.ausloesen("dup-weg")
pruef("Während der Suche wird nicht gelöscht", not befohlen)
os.remove(m.DUP_STAND)
menue.ausloesen("dup-stem")
menue.zeichnen()
bild("doppelte-ergebnis")
pruef("Stem-Wahl schaltet durch", menue.dup_stem == "stem" and im_bild())
menue.ausloesen("dup-weg")
pruef("Löschen: erst „Wirklich? Nochmal tippen“", not befohlen and menue.scharf.get("dup-weg"))
menue.ausloesen("dup-weg")
pruef("zweimal tippen: Auftrag liegt bereit, Mixxx lädt neu", befohlen == ["neu-einlesen"]
      and json.load(open(m.DUP_AUFTRAG))["stem"] == "stem")

# --- Auftrag selbst (so ruft ihn dj-sitzung.sh, während Mixxx zu ist)
musik = os.path.join(T, "dj", "MUSIK gekauft")
for d in ("A", "B"):
    os.makedirs(os.path.join(musik, d), exist_ok=True)
    with open(os.path.join(musik, d, "x.mp3"), "wb") as f:
        f.write(b"gleich" * 1000)
duplikate.MUSIK = musik
duplikate.STEMS = os.path.join(musik, "Stems")
duplikate.EINGANG = os.path.join(musik, "Stems erzeugen")
duplikate.DB = os.path.join(T, "dj", ".mixxx", "gibtsnicht.sqlite")
duplikate.suchen()
with open(m.DUP_AUFTRAG, "w") as f:
    json.dump({"stem": None}, f)
text = duplikate.auftrag_ausfuehren(m.DUP_AUFTRAG)
pruef("Auftrag: löscht die Kopie, behält eine", text.startswith("✓ 1 Dateien") and
      sum(os.path.exists(os.path.join(musik, d, "x.mp3")) for d in ("A", "B")) == 1)
pruef("Auftrag: Datei weg – läuft nie zweimal", not os.path.exists(m.DUP_AUFTRAG)
      and duplikate.auftrag_ausfuehren(m.DUP_AUFTRAG) == "Kein Auftrag")
sitzung = open(os.path.join(HIER, "dj", "dj-sitzung.sh"), encoding="utf-8").read()
pruef("dj-sitzung.sh: Auftrag und „nur laden“ eingebaut", "duplikate.py\" auftrag" in sitzung and "zynsimple-dj-nur-laden" in sitzung)


# --- Hotkey für einen Drehregler belegen (auch auf Seite 2 des Katalogs): danach Regler drücken macht nichts rückgängig
menue.seite = "hotkeys"
menue.zeichnen()
dreh_aktionen = [a_ for a_ in kombis.katalog("dj") if a_["art"] == "drehen"]
ziel = dreh_aktionen[-1]["id"]
menue.fokus = 12                                    # Auswahl stand irgendwo weiter hinten (z. B. „Seite 2“)
menue.hk_lernen_start(ziel)
menue.lerner.druck("REC", True)
menue.lerner.regler(2)
menue.hk_pruefen()
gesetzt = kombis.belegung("dj", ziel)
pruef("Hotkey-Regler: gespeichert", bool(gesetzt))
pruef("Hotkey-Regler: Auswahl steht auf „Fertig“", menue.hits[menue.fokus][4] == "hkok")
menue.sock = type("S", (), {"recv": staticmethod(lambda n, q=[b"SEL"]: q.pop() if q else (_ for _ in ()).throw(BlockingIOError())),
                            "close": lambda self_: None})()
menue.tasten()
pruef("Regler gleich danach gedrückt: nichts passiert, Belegung bleibt", kombis.belegung("dj", ziel) == gesetzt and menue.seite == "hklernen")
menue.hk_fertig_t -= 5
menue.sock = type("S", (), {"recv": staticmethod(lambda n, q=[b"SEL"]: q.pop() if q else (_ for _ in ()).throw(BlockingIOError())),
                            "close": lambda self_: None})()
menue.tasten()
pruef("Regler später gedrückt = „Fertig“: Belegung bleibt", kombis.belegung("dj", ziel) == gesetzt and menue.seite == "hotkeys")
menue.sock = None

# --- ☰ → SYSTEM → 📶 WLAN: Liste, Bildschirm-Tastatur mit Regler/SEL, Verbinden im Hintergrund (Mixxx wird nicht angefasst)
import time  # noqa: E402
import wlan  # noqa: E402
from nmcli_attrappe import NmAttrappe  # noqa: E402
NM = NmAttrappe()
wlan._nm = NM
wlan.da = lambda: True
wlan.lan.SYS_NET = os.path.join(T, "sys-net")                  # LAN-Kabel nachgebaut (nicht das des Testrechners)
for _n, _w in (("type", "1"), ("carrier", "1"), ("speed", "1000"), ("ip4", "192.168.178.77")):
    os.makedirs(os.path.join(wlan.lan.SYS_NET, "eth0"), exist_ok=True)
    open(os.path.join(wlan.lan.SYS_NET, "eth0", _n), "w").write(_w + "\n")
m.wlan_dj.DAUERTEST = os.path.join(T, "dauertest")


def warten(v):
    for _ in range(200):
        if not v.beschaeftigt() and not v.vorgemerkt():
            return
        time.sleep(0.02)


menue.seite = "start"
menue.zeichnen()
pruef("Startseite: Kachel „📶 WLAN“ unter SYSTEM", any(k == "wlan" for *_, k in menue.hits))
menue.ausloesen("wlan")
warten(menue.wlan_v())
pruef("WLAN: verbunden → beim Öffnen keine Suche von selbst (Regel)", menue.wlan_v().naehe == [])
menue.ausloesen("wlan-suchen")                  # ↻ Suchen von Hand
warten(menue.wlan_v())
menue.wlan_takt()
bild("wlan-liste")
pruef("WLAN: Liste offen, Netze da, alles im Bild", menue.seite == "wlan" and any(k.startswith("wn:") for *_, k in menue.hits) and im_bild())
pruef("WLAN: IP groß, Netz und Signal oben", menue.wlan_v().stand["wlan"]["ssid"] == "Heim" and "192.168.178.77" in menue.cv.svg())
pruef("WLAN: oben die LAN-Zeile (Kabel steckt, IP)", "🔌 LAN: verbunden · IP 192.168.178.77" in menue.cv.svg())
open(os.path.join(wlan.lan.SYS_NET, "eth0", "carrier"), "w").write("0\n")
menue.wlan_v()._lan_zeit = -9.0
menue.wlan_takt()
pruef("WLAN: Kabel gezogen → Zeile „kein Kabel“ ohne nmcli", "🔌 LAN: kein Kabel" in menue.cv.svg())
i = next(i for i, n in enumerate(menue.wlan_v().naehe) if n["ssid"] == "Proberaum")
menue.ausloesen(f"wn:{i}")
pruef("WLAN: Netz mit Passwort → Bildschirm-Tastatur", menue.seite == "wlanpw" and any(k == "wt:q" for *_, k in menue.hits) and im_bild())
bild("wlan-tastatur")
gesendet.clear()
befohlen.clear()


def taste(ev):
    menue.sock = type("S", (), {"recv": staticmethod(lambda n, q=[ev.encode()]: q.pop() if q else (_ for _ in ()).throw(BlockingIOError())),
                                "close": lambda self_: None})()
    menue.tasten()
    menue.sock = None


t_ = menue.wl_tast
for z in "probe":                                     # Buchstaben per Touch
    menue.ausloesen("wt:" + z)
menue.ausloesen("wt:ebene:123")
for z in "1234":                                      # Zahlen per Drehregler + SEL (wie vom DJ-Helfer)
    while t_.fokus_id() != z:
        taste("DREH:1")
    taste("SEL")
pruef("Tastatur: Touch und Regler/SEL tippen dasselbe Passwort", t_.pw.text() == "probe1234")
taste("DOWN")
taste("BACK")
pruef("Tastatur: BACK → zurück zur Liste, Passwort vergessen", menue.seite == "wlan" and t_.pw.text() == "")
menue.ausloesen(f"wn:{i}")
for z in "probe":
    menue.ausloesen("wt:" + z)
menue.ausloesen("wt:ebene:123")
for z in "1234":
    menue.ausloesen("wt:" + z)
NM.langsam = 0.3
t0_ = time.monotonic()
menue.ausloesen("wt:verbinden")
pruef("Verbinden: das Menü wartet nicht", time.monotonic() - t0_ < 0.15 and menue.wl_tast.pw.wartet)
menue.t0 -= 1000
menue.zeit()
pruef("Verbinden: Menü schließt sich währenddessen nicht von selbst", not getattr(menue.root, "zu", False))
warten(menue.wlan_v())
NM.langsam = 0
menue.wlan_takt()
pruef("Verbunden: zurück in der Liste, neues Netz aktiv", menue.seite == "wlan" and NM.profile[NM.aktiv]["ssid"] == "Proberaum")
pruef("Mixxx und Befehle unberührt", not gesendet and not befohlen)
menue.zeichnen()
bild("wlan-verbunden")
pruef("Liste zeigt „verbunden“", "verbunden" in menue.cv.svg())
menue.ausloesen("wlan-zurueck")
pruef("WLAN → Zurück → Startseite", menue.seite == "start")
menue.t0 = time.monotonic()

# --- ☰ → SYSTEM → 🎧 Bluetooth: Stand, Suchen, Verbinden, Vergessen (zweimal), Einrichten – alles im Hintergrund
def bt_warten():
    v_ = menue.bt_v()
    for _ in range(300):
        if not v_.beschaeftigt():
            return
        time.sleep(0.01)


menue.seite = "start"
menue.zeichnen()
bild("start-mit-bluetooth")
pruef("Startseite: Kachel „🎧 Bluetooth“ unter SYSTEM", any(k == "bluetooth" for *_, k in menue.hits) and im_bild())
open(btv.DAUERTEST, "w").close()
menue.ausloesen("bluetooth")
pruef("Dauertest: Bluetooth-Seite öffnet nicht", menue.seite == "start")
os.remove(btv.DAUERTEST)
BT.langsam = 0.3
t0 = time.monotonic()
menue.ausloesen("bluetooth")
pruef("Bluetooth: Seite offen, wartet nicht auf den Stand", menue.seite == "bluetooth" and time.monotonic() - t0 < 0.2)
bt_warten()
menue.bt_takt()
bild("bluetooth-start")
svg = menue.cv.svg()
pruef("Bluetooth: Stand oben, „noch nicht eingerichtet“, Knöpfe da", "noch nicht eingerichtet" in svg and "Geräte suchen" in svg
      and "Bluetooth-Ton einrichten" in svg and "Musik auch über Bluetooth" in svg and im_bild())
pruef("Bluetooth: Geräteliste mit gekoppeltem Gerät + „✕ vergessen“", any(k.startswith("bt-g:") for *_, k in menue.hits)
      and any(k.startswith("bt-v:") for *_, k in menue.hits))
open(btv.AUFTRITT, "w").close()
menue.ausloesen("bt-k:einrichten")
pruef("Auftritts-Modus: einrichten startet nicht, Meldung", not menue.bt_v().arbeit and "Auftritts-Modus" in menue.cv.svg())
os.remove(btv.AUFTRITT)
menue.ausloesen("bt-k:einrichten")
pruef("einrichten: läuft im Hintergrund, Seite zeigt es", menue.bt_v().arbeit == "richtet ein" and "richtet" in menue.cv.svg())
bt_warten()
menue.bt_takt()
pruef("eingerichtet: ⚙-Knopf weg", "bt-k:einrichten" not in [k for *_, k in menue.hits])
t0 = time.monotonic()
menue.ausloesen("bt-k:suchen")
pruef("suchen: kehrt sofort zurück, „sucht …“", time.monotonic() - t0 < 0.2 and "sucht" in menue.cv.svg())
bt_warten()
menue.bt_takt()
bild("bluetooth-geraete")
pruef("suchen: Geräte da, Seite blättert (▲ ▼)", len(menue.bt_v().geraete()) == 6 and any(k == "bt-seite:1" for *_, k in menue.hits) and im_bild())
i = next(i for i, g in enumerate(menue.bt_v().geraete()) if g["name"] == "Anlage Wohnzimmer")
menue.ausloesen(f"bt-g:{i}")
pruef("Gerät antippen: „verbindet mit …“", "verbindet mit „Anlage Wohnzimmer“" in menue.cv.svg())
bt_warten()
menue.bt_takt()
bild("bluetooth-verbunden")
pruef("verbunden: Stand grün, Knopf ■ Trennen", "Gerät „Anlage Wohnzimmer“ · verbunden" in menue.cv.svg() and "■ Trennen" in menue.cv.svg())
i = next(i for i, g in enumerate(menue.bt_v().geraete()) if g["name"] == "Anlage Wohnzimmer")
menue.ausloesen(f"bt-v:{i}")
pruef("✕ vergessen einmal: nur „Nochmal tippen = vergessen“", "Nochmal tippen = vergessen" in menue.cv.svg() and not menue.bt_v().arbeit)
menue.ausloesen(f"bt-v:{i}")
bt_warten()
menue.bt_takt()
pruef("✕ vergessen zweimal: Gerät weg, Musik aus", BT.ziel == "" and not BT.an and "AA:BB:CC:00:00:01" not in BT.geraete)
pruef("Mixxx und Befehle unberührt", not gesendet and not befohlen)
BT.langsam = 0.0
# Tasten wie vom DJ-Helfer: Regler wählt, SEL tippt, BACK zurück
menue.sock = type("S", (), {"recv": staticmethod(lambda n, q=[b"BACK", b"DREH:1"]: q.pop() if q else (_ for _ in ()).throw(BlockingIOError())),
                            "close": lambda self_: None})()
menue.tasten()
menue.sock = None
pruef("BACK: von Bluetooth zurück zur Startseite", menue.seite == "start")
menue.t0 = time.monotonic()

# --- Zufällige Bedienung: nichts darf abstürzen, Fokus und Treffer bleiben im Bild
rnd = random.Random(7)
menue.seite = "einstellungen"
for i in range(3000):
    ev = rnd.choice(["UP", "DOWN", "LEFT", "RIGHT", "SEL", "DREH:1", "DREH:-1", "DREH:3", "TIPP", "BACK"])
    try:
        if ev == "TIPP" and menue.hits:
            menue.ausloesen(rnd.choice(menue.hits)[4])
        elif ev == "BACK":
            if menue.seite != "start":
                menue.zurueck()
        elif menue.seite == "einstellungen":
            menue.e_taste(ev)
        elif ev.startswith("DREH:"):
            menue.bewegen_linear(1 if int(ev[5:]) > 0 else -1)
        elif ev == "SEL" and menue.hits:
            menue.ausloesen(menue.hits[min(menue.fokus, len(menue.hits) - 1)][4])
        elif ev in ("UP", "DOWN", "LEFT", "RIGHT"):
            menue.bewegen(ev)
        if menue.seite == "start" and rnd.random() < 0.3:
            menue.ausloesen("einstellungen")
        menue.zeichnen()
        if not im_bild():
            raise AssertionError("Treffer außerhalb des Bildes auf " + menue.seite)
    except Exception as e:
        pruef(f"Zufall Schritt {i} ({ev} auf {menue.seite}): {e!r}", False)
        break
else:
    pruef("3000 zufällige Eingaben ohne Fehler", True)

print("DJ-Einstellungen: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
