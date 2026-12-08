#!/usr/bin/env python3
"""Live-Fehler 06.12.2026 (ZynSimple 11.02/11.03): Handpan (Neotone, DIN-Eingang) → Streichfett (DIN-Ausgang) blieb
stumm, Kanal rein/raus durchschalten half nicht. Ursache: im MIDI-Weg (midi-weg.json) stand das Thru auf „aus“, ohne
dass der Nutzer es gewählt hatte – durch die Übernahme fremder App-Schalter (Barden Beats midiThru, Tekk midi_thru) oder
durch Zufallstasten des Dauertests in Tekk/Barden Beats (midi-weg.json wurde danach nicht zurückgespielt).

Geprüft wird der ganze Weg mit Attrappen: alte Datei heilt sich einmal, Übernahme schaltet nie aus, der Nutzer kann
danach selbst aus- und einschalten, der Dauertest ändert nichts, der Dauertest sichert midi-weg.json, und das Mischpult
(geraete.py) gibt eine Neotone-Note Kanal 1 unverändert an ttymidi:MIDI_out weiter."""
import json
import os
import sys
import tempfile
import time
import types

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="handpan-thru-")
os.environ.update(ZG_DATEN=os.path.join(T, "zg"), ZG_MIDI_JSON=os.path.join(T, "zg", "midi.json"),
                  ZG_MIDI_WEG=os.path.join(T, "midi-weg.json"), ZG_MIDI_AKTIV=os.path.join(T, "aktiv.json"),
                  ZS_JSON=os.path.join(T, "zynsimple.json"), ZG_ALT_TEKK=os.path.join(T, "tekk.json"),
                  ZG_ALT_BB=os.path.join(T, "bb.json"), ZG_ALT_BH=os.path.join(T, "bh.json"),
                  ZS_DT_MARKE=os.path.join(T, "dt.laeuft"), ZS_DT_STOPP=os.path.join(T, "dt.stopp"),
                  ZG_MIDI_STAND=os.path.join(T, "stand.json"), ZS_AUFTRITT=os.path.join(T, "auftritt-modus"),
                  ZS_MIDI_THRU_LOG=os.path.join(T, "logs", "midi-thru.log"))
os.makedirs(os.path.join(T, "logs"))
os.makedirs(os.path.join(T, "zg"))
sys.path.insert(0, os.path.join(WURZEL, "gemeinsam"))
sys.path.insert(0, WURZEL)
from zyngemeinsam import kanaele, midiweg  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"), flush=True)
    fehler += 0 if ok else 1


def schreib(pfad, d):
    with open(pfad, "w", encoding="utf-8") as f:
        json.dump(d, f)


def lies(pfad):
    with open(pfad, encoding="utf-8") as f:
        return json.load(f)


def neu_lesen():
    midiweg._cache.update(mtime=None, daten=None)
    return midiweg.lesen()


def weg_thru(d):
    return next(w for w in d["wege"] if (w["von"], w["nach"], w["art"]) == ("handpan", "streichfett", "thru"))


def alles_weg():
    for n in os.listdir(T):
        p = os.path.join(T, n)
        if os.path.isfile(p):
            os.remove(p)
    for n in os.listdir(os.path.join(T, "zg")):
        os.remove(os.path.join(T, "zg", n))
    midiweg._cache.update(mtime=None, daten=None)


# 1) Übernahme: zynsimple.json ohne Thru-Schlüssel (vor 10.89 nie gespeichert), Barden Beats und Tekk mit „aus“
schreib(os.environ["ZS_JSON"], {"handpan_geraet": "DIN-5 MIDI", "handpan_kanal": 0, "thru_ziel": ""})
schreib(os.environ["ZG_ALT_BB"], {"midiThru": False, "thruKanalEin": 0, "thruKanalAus": 0})
schreib(os.environ["ZG_ALT_TEKK"], {"midi_thru": False})
d = neu_lesen()
pruef("Übernahme: Thru Handpan → Streichfett ist an (fremde App-Schalter schalten nie aus)", weg_thru(d)["an"] is True, d)
pruef("… alle Kanäle rein, wie gekommen raus", midiweg.thru("din", "din") == {"an": True, "kanal_rein": 0, "kanal_raus": 0})
pruef("… Mischpult (kanaele.laden) bekommt din_thru an", kanaele.laden()["din_thru"] is True)
pruef("… Handpan Kanal 1 aus der angelernten Handpan", next(q for q in d["quellen"] if q["id"] == "handpan")["kanal"] == 1)
pruef("… neue Datei trägt thru_stand 3", lies(os.environ["ZG_MIDI_WEG"]).get("thru_stand") == 3)
_z = next(z for z in d["ziele"] if z["id"] == "streichfett")
pruef("… Ziel heißt ehrlich „MIDI OUT“ (Streichfett u. a. hängen meist an THRU, das ist fest verdrahtet)",
      _z["name"] == "MIDI OUT" and "OUT-Buchse" in _z["sub"], _z)

# 2) Datei vom Gerät (11.02/11.03): Thru steht auf aus, Kanäle vom Durchschalten verstellt → heilt sich EINMAL
alles_weg()
alt = midiweg._sauber(midiweg._uebernehmen())
alt.pop("thru_stand", None)
weg_thru(alt)["an"] = False
weg_thru(alt)["kanal_rein"] = 7
next(z for z in alt["ziele"] if z["id"] == "streichfett")["kanal"] = 5
schreib(os.environ["ZG_MIDI_WEG"], alt)
schreib(os.environ["ZS_JSON"], {"din_thru": False, "thru_kanal_ein": 7, "thru_kanal_aus": 5})
d = neu_lesen()
pruef("Alte Datei mit Thru aus → wieder an", weg_thru(d)["an"] is True, weg_thru(d))
pruef("… Kanäle bleiben, wie eingestellt", midiweg.thru("din", "din", d) == {"an": True, "kanal_rein": 7, "kanal_raus": 5})
pruef("… geheilt gespeichert (thru_stand 3)", lies(os.environ["ZG_MIDI_WEG"])["thru_stand"] == 3
      and weg_thru(lies(os.environ["ZG_MIDI_WEG"]))["an"] is True)
pruef("… nach zynsimple.json gespiegelt (Mischpult liest dort)", lies(os.environ["ZS_JSON"])["din_thru"] is True)
pruef("… und nach midi.json (Verteiler/install.sh)", lies(os.environ["ZG_MIDI_JSON"])["din_thru"] is True)

# 2b) 8.12.2026: Datei mit Stand 2, Thru aus (Handpan kam nicht an MIDI OUT) → EINMAL wieder an; alter Name wird ehrlich
alles_weg()
alt = midiweg._sauber(midiweg._uebernehmen())
alt["thru_stand"] = 2
weg_thru(alt)["an"] = False
_zz = next(z for z in alt["ziele"] if z["id"] == "streichfett")
_zz["name"], _zz["sub"] = "Streichfett", "DIN-Ausgang"
schreib(os.environ["ZG_MIDI_WEG"], alt)
d = neu_lesen()
pruef("Stand 2 mit Thru aus → wieder an (Handpan auch an MIDI OUT)", weg_thru(d)["an"] is True and d["thru_stand"] == 3, weg_thru(d))
pruef("… alter Name „Streichfett · DIN-Ausgang“ wird „MIDI OUT“", next(z for z in d["ziele"] if z["id"] == "streichfett")["name"] == "MIDI OUT")
_zz = next(z for z in d["ziele"] if z["id"] == "streichfett")
_zz["name"] = "Mein Synth"
schreib(os.environ["ZG_MIDI_WEG"], d)
pruef("… ein selbst vergebener Name bleibt", next(z for z in neu_lesen()["ziele"] if z["id"] == "streichfett")["name"] == "Mein Synth")

# 3) Danach entscheidet der Nutzer: Linie antippen = aus bleibt aus, nochmal = an
i = next(k for k, w in enumerate(d["wege"]) if w["art"] == "thru")
midiweg.weiter(f"weg:{i}:an")
pruef("Nutzer schaltet die Linie aus → bleibt aus (keine zweite Heilung)", neu_lesen() and not midiweg.thru("din", "din")["an"])
midiweg.weiter(f"weg:{i}:an")
pruef("… nochmal antippen → an", midiweg.thru("din", "din")["an"] is True)

# 4) Dauertest: Zufallstasten in anderen Programmen ändern den MIDI-Weg nicht
_vorher_dt = midiweg.thru("din", "din")
open(os.environ["ZS_DT_MARKE"], "w").close()
kanaele.speichern(din_thru=False)                 # so schreiben Tekk/Barden Beats ihren Menü-Schalter
midiweg.weiter(f"weg:{i}:an")
midiweg.weiter("ziel:streichfett:kanal")
pruef("Dauertest: Thru und Kanäle bleiben unverändert", midiweg.thru("din", "din") == _vorher_dt and _vorher_dt["an"] is True,
      midiweg.thru("din", "din"))
midiweg._akt["erkennen"]["keytar"] = time.time()
midiweg._cache.update(mtime=None, daten=None)
midiweg.lesen()
midiweg.aktivitaet("din", bytes([0x92, 60, 90]))
midiweg.aktivitaet_schreiben("Test", erzwingen=True)
pruef("Dauertest: ein erkannter Kanal wird trotzdem gemerkt",
      next(q for q in neu_lesen()["quellen"] if q["id"] == "keytar")["kanal"] == 3)
os.remove(os.environ["ZS_DT_MARKE"])

# 4b) Handpan und Keytar beide am DIN: nichts verwechseln, Selbsterkennung wirft nichts um
alles_weg()
schreib(os.environ["ZS_JSON"], {"handpan_geraet": "DIN-5 MIDI", "handpan_kanal": 0})
d = neu_lesen()
midiweg._akt["quellen"].clear()
midiweg._akt["erkennen"].clear()
midiweg.aktivitaet("din", bytes([0x91, 60, 90]))          # Neotone spielt auf Kanal 2, eingetragen ist Kanal 1
midiweg.aktivitaet_schreiben("Test", erzwingen=True)
d = neu_lesen()
kt = next(q for q in d["quellen"] if q["id"] == "keytar")
pruef("Keytar übernimmt nicht von selbst den Kanal der Handpan", kt["kanal"] == 0 and not kt.get("erkannt"), kt)
pruef("Mehrdeutig am DIN → Handpan", midiweg.geraet_fuer("din", 2, d)["id"] == "handpan")
lampen = {x["id"]: x["lampe"] for x in midiweg.bild_daten("Test", d)["links"]}
pruef("Lämpchen: Handpan leuchtet, Keytar nicht", lampen["handpan"] == "gruen" and lampen["keytar"] == "aus", lampen)
midiweg.aendern(lambda dd: [q.update(kanal=5) for q in dd["quellen"] if q["id"] == "keytar"] and dd or dd)
d = neu_lesen()
midiweg.aktivitaet("din", bytes([0x94, 64, 90]))          # Keytar auf ihrem eigenen Kanal 5
lampen = {x["id"]: x["lampe"] for x in midiweg.bild_daten("Test", d)["links"]}
pruef("Keytar mit eigenem Kanal 5: ihr Lämpchen, nicht das der Handpan", lampen["keytar"] == "gruen"
      and lampen["handpan"] == "aus" and midiweg.geraet_fuer("din", 5, d)["id"] == "keytar", lampen)
midiweg.weiter("quelle:keytar:kanal", -1)                 # 5 → 4 (wählen, nicht erkennen)
midiweg.aendern(lambda dd: [q.update(kanal=0, erkennen=True) for q in dd["quellen"] if q["id"] == "keytar"] and dd or dd)
midiweg._akt["erkennen"]["keytar"] = time.time()          # ausdrücklich: „erkennen“ gewählt
midiweg._cache.update(mtime=None, daten=None)
midiweg.lesen()
midiweg.aktivitaet("din", bytes([0x92, 60, 90]))
midiweg.aktivitaet_schreiben("Test", erzwingen=True)
pruef("Ausdrücklich „erkennen“: der nächste Ton legt den Keytar-Kanal fest",
      next(q for q in neu_lesen()["quellen"] if q["id"] == "keytar")["kanal"] == 3)

# 5) Der Dauertest sichert midi-weg.json und spielt sie zurück
sys.path.insert(0, os.path.join(WURZEL, "dj"))
try:
    import dauertest as djdt
    pruef("Dauertest sichert midi-weg.json", os.environ["ZG_MIDI_WEG"] in djdt.SICHERN, djdt.SICHERN[-3:])
except Exception as e:
    pruef("Dauertest-Modul ladbar", False, e)

# 6) Mischpult (geraete.py): Einstellungen wie beim Start (kanaele.laden), Neotone Kanal 1 → ttymidi:MIDI_out


class Port:
    def __init__(self, name, aliases=()):
        self.name, self.aliases = name, list(aliases)


za = types.ModuleType("zynautoconnect")
za.devices_in = [Port("ttymidi:MIDI_in", ["ttymidi:MIDI_in", "DIN-5 MIDI"]), None]
za.devices_out = [Port("ttymidi:MIDI_out", ["ttymidi:MIDI_out", "DIN-5 MIDI"])]
sys.modules["zynautoconnect"] = za
from zynsimple.geraete import Geraete  # noqa: E402


class Jc:
    def __init__(self):
        self.verb = set()
        self.midi_outports = types.SimpleNamespace(register=lambda n: Port("zynsimple_midi:" + n))

    def get_all_connections(self, p):
        p = p if isinstance(p, str) else p.name
        return [Port(n) for (a, n) in self.verb if a == p]

    def connect(self, a, b):
        self.verb.add((a.name if hasattr(a, "name") else a, b if isinstance(b, str) else b.name))

    def disconnect(self, a, b):
        self.verb.discard((a if isinstance(a, str) else a.name, b if isinstance(b, str) else b.name))


class Ein:
    def __init__(self, ev):
        self.ev = ev

    def incoming_midi_events(self):
        return self.ev


class Aus:
    def __init__(self):
        self.raus = []

    def clear_buffer(self):
        pass

    def write_midi_event(self, t, dd):
        self.raus.append(bytes(dd))


kanaele.speichern(thru_kanal_ein=0, thru_kanal_aus=0)
k = kanaele.laden()
einst = {"handpan_geraet": "DIN-5 MIDI", "handpan_kanal": 0, "thru_ziel": ""}
for s in ("din_thru", "thru_kanal_ein", "thru_kanal_aus"):
    einst[s] = k[s]
g = Geraete(None, einst)
g.jc = Jc()
noten = [(0, bytes([0x90, 62, 100])), (5, bytes([0x80, 62, 0])), (9, bytes([0xF8]))]
g.ports = {"DIN-5 MIDI": Ein(noten)}
g._thru_pflegen()
pruef("Mischpult: DIN-Eingang direkt in JACK mit dem DIN-Ausgang verbunden (wie 10.7, ohne Mithörer-Umweg)",
      g.jc.verb == {("zynsimple_midi:thru_out", "ttymidi:MIDI_out"), ("ttymidi:MIDI_in", "ttymidi:MIDI_out")}, g.jc.verb)
pruef("Mischpult: Quelle = DIN-Eingang", g._hp == "DIN-5 MIDI", g._hp)
g.thru = Aus()
g._process(128)
pruef("Direkt: der eigene Thru-Ausgang gibt nichts doppelt weiter, zählt aber mit", g.thru.raus == [] and g.thru_n == 2,
      (g.thru.raus, g.thru_n))
# Mit Kanal-Umschreiben (Streichfett Kanal 5) geht es über den eigenen Ausgang, die direkte Verbindung fällt weg
gk = Geraete(None, dict(einst, thru_kanal_aus=5))
gk.jc = Jc()
gk.ports = {"DIN-5 MIDI": Ein(noten)}
gk._thru_pflegen()
gk.thru = Aus()
gk._process(128)
pruef("Kanal raus 5: keine direkte Verbindung, Note an/aus auf Kanal 5 umgeschrieben",
      not gk._direkt and gk.thru.raus == [bytes([0x94, 62, 100]), bytes([0x84, 62, 0])], (gk._direkt, gk.thru.raus))
gk._thru_kanaele = (0, 0)
gk.settings["thru_kanal_aus"] = 0
gk.thru = None
gk._thru_pflegen()
pruef("… zurück auf „wie gekommen“ → direkte Verbindung wieder da", gk._direkt == {("ttymidi:MIDI_in", "ttymidi:MIDI_out")})
gk.settings["din_thru"] = False
gk._thru_pflegen()
pruef("… Thru aus → alles getrennt", not gk.jc.verb and not gk._direkt_an, gk.jc.verb)

g.thru = Port("zynsimple_midi:thru_out")
g.letzte_note = ("DIN-5 MIDI", 1, 62, time.time())
g._protokollieren(erzwingen=True)
zeile = open(os.environ["ZS_MIDI_THRU_LOG"], encoding="utf-8").read()
pruef("Protokollzeile für den Fehlerbericht: an, Mithörer, verbunden nach, letzte Note",
      "MIDI-Thru: an" in zeile and "Mithörer läuft: nein" in zeile and "nach ttymidi:MIDI_out" in zeile
      and "Kanal 1 Note 62" in zeile and "weitergegeben 2" in zeile, zeile)
dz = g.diagnose_zeilen()
pruef("Diagnose im Bild: Mithörer aus wird rot benannt", dz[0] == "Eingang: Mithörer läuft NICHT", dz)
g.lauf = True
g.ein_zahl = {"DIN-5 MIDI": 2}
g.ports["DIN-5 MIDI"] = Port("zynsimple_midi:in_0")
g.jc.verb.add(("zynsimple_midi:in_0", "ttymidi:MIDI_in"))
dz = g.diagnose_zeilen()
pruef("Diagnose im Bild: Eingang, Thru-Weg, Ausgang", dz[0].startswith("Eingang: 2 · D4 K1 vor")
      and dz[1] == "Thru: MIDI_in → MIDI_out (direkt)" and dz[2] == "Ausgang: 2 gesendet", dz)
g.settings["din_thru"] = False
pruef("Diagnose im Bild: Thru aus sagt, was zu tun ist", g.diagnose_zeilen()[1] == "Thru: AUS – Linie antippen")
g.settings["din_thru"] = True
g.start = lambda: None
g.anstossen()
pruef("anstossen() weckt die Pflege sofort", g._wecker.is_set())

# 7) Verwaistes „Handpan weitergeben an“ (Ziel gibt es nicht mehr) → nie stumm, DIN-Thru springt ein
g2 = Geraete(None, dict(einst, thru_ziel="Streichfett USB (alt)"))
g2.jc = Jc()
g2.ports = {"DIN-5 MIDI": Ein([])}
g2._thru_pflegen()
pruef("Verwaistes eigenes Ziel → DIN-Thru verbunden", ("ttymidi:MIDI_in", "ttymidi:MIDI_out") in g2.jc.verb
      and ("zynsimple_midi:thru_out", "ttymidi:MIDI_out") in g2.jc.verb, g2.jc.verb)

# 8) Protokollzeile sagt auch, wer sonst weitergibt (8.12.2026: „verbunden von – nach nichts“ ließ das offen)
g2._direkt = {("ttymidi:MIDI_in", "ttymidi:MIDI_out")}
schreib(os.environ["ZG_MIDI_STAND"], {"zeit": time.time(), "din_offen": True, "din": "31250 Baud", "thru_n": 17, "din_aus_n": 5})
z8 = g2.thru_zustand()
pruef("Protokollzeile: direkte JACK-Verbindung und Stand des MIDI-Verteilers",
      "direkt in JACK ttymidi:MIDI_in → ttymidi:MIDI_out" in z8 and "MIDI-Verteiler: DIN offen (31250 Baud) · Thru dort 17" in z8, z8)
pruef("Zähler des Verteilers stehen hinter „weitergegeben“ (lösen keine neue Protokollzeile aus)",
      "Thru dort" in z8.split(" · weitergegeben")[1] and "Thru dort" not in z8.split(" · weitergegeben")[0], z8)

print("Handpan-Thru-Test: alles in Ordnung" if not fehler else f"Handpan-Thru-Test: {fehler} FEHLER")
sys.exit(1 if fehler else 0)
