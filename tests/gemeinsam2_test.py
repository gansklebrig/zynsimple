#!/usr/bin/env python3
"""zyngemeinsam API 2 – mit Attrappen, ohne Gerät:
midiweg (Übernahme aus allen alten Speichern, alte Sicht für kanaele/Verteiler, Menüzeilen, Selbsterkennung, Lämpchen,
Bild-Daten, Takt), zustand (Leiste), auftritt (Schalter, Sperre, Dauertest, spielt), Bühnen-Check (ganzer Ablauf mit
F1/F2, Zeitgrenze, Auftritts-Modus am Ende), Grund-Karte, Teil-Update / Git-Weg / Bibliothek zuerst, zg_laden
(die neuere Fassung), DinLeser (ein Leser, Thru, Note aus folgt Note an, Takt, Wiederöffnen) und das DJ-Pult
(EIN Leser an der DIN-Buchse für Thru und Takt)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="zg2-test-")
os.environ.update(ZG_DATEN=os.path.join(T, "zg"), ZG_MIDI_JSON=os.path.join(T, "zg", "midi.json"),
                  ZG_MIDI_WEG=os.path.join(T, "midi-weg.json"), ZG_MIDI_AKTIV=os.path.join(T, "aktiv.json"),
                  ZS_JSON=os.path.join(T, "zynsimple.json"), ZG_ALT_TEKK=os.path.join(T, "tekk.json"),
                  ZG_ALT_BB=os.path.join(T, "bb.json"), ZG_ALT_BH=os.path.join(T, "bh.json"),
                  ZG_UPDATESPERRE=os.path.join(T, "sperre.json"), ZS_AUFTRITT=os.path.join(T, "auftritt-modus"),
                  ZS_DT_MARKE=os.path.join(T, "dt.laeuft"), ZS_DT_STOPP=os.path.join(T, "dt.stopp"),
                  ZS_SPIELT=os.path.join(T, "spielt"), ZG_MIDI_STAND=os.path.join(T, "stand.json"),
                  ZG_MIDI_SOCK=os.path.join(T, "v.sock"), ZG_BOOT_KONFIG=os.path.join(T, "config.txt"),
                  ZG_CHECK_LOG=os.path.join(T, "check.log"), ZG_PLATZ_ORDNER=T, ZG_OHNE_SYSTEMD="1")
os.makedirs(os.path.join(T, "zg"))
with open(os.path.join(T, "config.txt"), "w") as f:
    f.write("dtoverlay=midi-uart0\n")
sys.path.insert(0, os.path.join(WURZEL, "gemeinsam"))
import zyngemeinsam  # noqa: E402
from zyngemeinsam import auftritt, buehne, kanaele, midi, midiweg, tasten, update, zustand  # noqa: E402
auftritt.ABGESCHALTET = False     # prüft das Verhalten, wenn er wieder an geht (vorerst abgeschaltet)

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"), flush=True)
    fehler += 0 if ok else 1


def _kanal_or0(k):
    return int(k) if isinstance(k, int) and 1 <= k <= 16 else 0


def schreib(p, d):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f)


pruef("API-Version 2, passt(1) und passt(2)", zyngemeinsam.API_VERSION == 2 and zyngemeinsam.passt(1) and zyngemeinsam.passt(2))

# ---------------------------------------------------------------------------------------------------------
# 1) Übernahme der alten Speicher
# ---------------------------------------------------------------------------------------------------------
schreib(os.environ["ZS_JSON"], {"din_thru": True, "thru_kanal_ein": 0, "thru_kanal_aus": 5, "takt": "folgen",
                                "keytar_geraet": "ttymidi MIDI in", "keytar_kanal": 2, "anderes": 1})
schreib(os.environ["ZG_ALT_TEKK"], {"midi_thru": False, "thru_rein": 3, "thru_raus": 7})
schreib(os.environ["ZG_ALT_BH"], {"midi_kanal": 9})
d = midiweg.lesen()
t = midiweg.thru("din", "din", d)
pruef("Übernahme: zynsimple.json gewinnt vor Tekk (Thru an, alle → 5)", t == {"an": True, "kanal_rein": 0, "kanal_raus": 5}, t)
pruef("Übernahme: Takt folgen → extern", d["takt"]["modus"] == "extern", d["takt"])
kt = midiweg._quelle(d, "keytar")
pruef("Übernahme: Keytar-Kanal aus ZynSimple (2 → Kanal 3), nicht aus Bard Hero", kt["kanal"] == 3 and kt["erkannt"], kt)
pruef("Übernahme vermerkt", d["uebernommen"]["aus"] == ["zynsimple.json", "Tekk-Maschine", "Bard Hero"], d.get("uebernommen"))
pruef("Datei midi-weg.json angelegt + midi.json gespiegelt", os.path.exists(os.environ["ZG_MIDI_WEG"]) and
      json.load(open(os.environ["ZG_MIDI_JSON"]))["thru_kanal_aus"] == 5)
z = json.load(open(os.environ["ZS_JSON"]))
pruef("zynsimple.json beim Übernehmen unangetastet", z["anderes"] == 1 and z["thru_kanal_aus"] == 5 and z["takt"] == "folgen")

# zweiter Durchgang: midi.json (gemeinsam) gewinnt vor allem
for p in (os.environ["ZG_MIDI_WEG"], os.environ["ZG_MIDI_WEG"] + ".bak"):
    if os.path.exists(p):
        os.remove(p)
schreib(os.environ["ZG_MIDI_JSON"], {"din_thru": True, "thru_kanal_ein": 1, "thru_kanal_aus": 4, "midi_verteiler": False,
                                     "eingang": {"din": 2}, "thru_regeln": [{"von": "usb:x", "nach": "din"}], "takt_quelle": "auto"})
midiweg._cache.update(mtime=None, daten=None)
d = midiweg.lesen()
pruef("Übernahme: midi.json zuerst (Kanal 1 → 4)", midiweg.thru("din", "din", d) == {"an": True, "kanal_rein": 1, "kanal_raus": 4})
a = kanaele.laden()
pruef("kanaele = alte Sicht auf den MIDI-Weg", (a["din_thru"], a["thru_kanal_ein"], a["thru_kanal_aus"], a["eingang"]) == (True, 1, 4, {"din": 2})
      and a["thru_regeln"][0]["von"] == "usb:x", a)

# 1b) Übernahme nur aus Barden Beats (imres/optionen.json): „midiThru“ (nicht „thru“) und „takt“ (aus | slave | master)
_alt = {n: getattr(midiweg, n) for n in ("ALT_MIDI_JSON", "ALT_ZS", "ALT_TEKK", "ALT_BB", "ALT_BH")}
_bbdir = os.path.join(T, "nur-bb")
os.makedirs(_bbdir)
for n in ("ALT_MIDI_JSON", "ALT_ZS", "ALT_TEKK", "ALT_BH"):
    setattr(midiweg, n, os.path.join(_bbdir, "fehlt-" + n + ".json"))
midiweg.ALT_BB = os.path.join(_bbdir, "optionen.json")
# Seit 11.04: die Übernahme schaltet Thru NIE aus (midiThru=False war oft nur ein Spiegel) – Kanäle und Takt schon
for opt, soll_an, soll_takt in (({"midiThru": False, "thruKanalEin": 2, "thruKanalAus": 9, "takt": "master"}, True, "app"),
                                ({"midiThru": True, "takt": "slave"}, True, "extern"),
                                ({"midiThru": False, "takt": "aus"}, True, "aus"),
                                ({"thru": False, "takt": "quatsch"}, None, "extern")):
    schreib(midiweg.ALT_BB, opt)
    d_bb = midiweg._uebernehmen()
    w_bb = next(w for w in d_bb["wege"] if (w["von"], w["nach"], w["art"]) == ("handpan", "streichfett", "thru"))
    sf = next(z for z in d_bb["ziele"] if z["id"] == "streichfett")
    if soll_an is not None:
        pruef(f"Barden Beats: midiThru={opt.get('midiThru')} wird übernommen", w_bb["an"] is soll_an
              and w_bb["kanal_rein"] == _kanal_or0(opt.get("thruKanalEin")) and sf["kanal"] == _kanal_or0(opt.get("thruKanalAus")),
              (w_bb, sf))
    else:
        pruef("Barden Beats: alter Schlüssel „thru“ allein zählt nicht (Standard bleibt)", w_bb["an"] is True, w_bb)
    pruef(f"Barden Beats: takt={opt['takt']} → Takt-Modus {soll_takt}", d_bb["takt"]["modus"] == soll_takt, d_bb["takt"])
schreib(midiweg.ALT_BB, {"midiThru": False, "takt": "master"})
midiweg.ALT_ZS = os.path.join(_bbdir, "zynsimple.json")
schreib(midiweg.ALT_ZS, {"takt": "aus"})
pruef("zynsimple.json (jünger) gewinnt beim Takt vor Barden Beats", midiweg._uebernehmen()["takt"]["modus"] == "aus")
for n, v in _alt.items():
    setattr(midiweg, n, v)

# ---------------------------------------------------------------------------------------------------------
# 2) Umstellen: alte Schlüssel, Spiegel, Menüzeilen
# ---------------------------------------------------------------------------------------------------------
kanaele.speichern(thru_kanal_ein=0, thru_kanal_aus=5)
pruef("kanaele.speichern → MIDI-Weg", midiweg.thru("din", "din") == {"an": True, "kanal_rein": 0, "kanal_raus": 5})
z = json.load(open(os.environ["ZS_JSON"]))
pruef("… geänderte Thru-Werte nach zynsimple.json gespiegelt", (z["thru_kanal_ein"], z["thru_kanal_aus"]) == (0, 5), z)
pruef("weiter(din_thru) über kanaele", kanaele.weiter("din_thru") == "aus" and not midiweg.thru("din", "din")["an"])
kanaele.weiter("din_thru")
zl = midiweg.zeilen(mit_verteiler=True)
schl = [x["schluessel"] for x in zl]
pruef("Menüzeilen: Titel, Takt, Thru, Kanal raus, Geräte, spielt mit, Verteiler",
      zl[0]["art"] == "titel" and "takt" in schl and "ziel:streichfett:kanal" in schl and "quelle:handpan:kanal" in schl
      and "midi_verteiler" in schl and any(x["text"] == "Keytar spielt in der App mit" for x in zl), schl)
i = next(x["schluessel"] for x in zl if x["schluessel"].endswith(":kanal_rein"))
pruef("Thru Kanal rein: alle → 1", midiweg.weiter(i) == "nur Kanal 1")
pruef("… rückwärts → alle", midiweg.weiter(i, -1) == "alle Kanäle")
pruef("Streichfett: 5 → 6", midiweg.weiter("ziel:streichfett:kanal") == "Kanal 6" and kanaele.laden()["thru_kanal_aus"] == 6)
midiweg.weiter("ziel:streichfett:kanal", -1)
pruef("Gerät-Kanal: alle → erkennen → 1", midiweg.weiter("quelle:handpan:kanal") == "erkennt beim ersten Ton"
      and midiweg.weiter("quelle:handpan:kanal") == "Kanal 1")
midiweg.weiter("quelle:handpan:kanal", -1)
pruef("… zurück → erkennen", midiweg.eingang_kanal("handpan") == 0 and midiweg._quelle(midiweg.lesen(), "handpan")["erkennen"])
pruef("Takt: extern → Zynthian gibt den Takt → aus → extern", [midiweg.weiter("takt") for _ in range(3)] ==
      ["Zynthian gibt den Takt", "aus", "TR-8S gibt den Takt"])
z = json.load(open(os.environ["ZS_JSON"]))
pruef("Takt nach zynsimple.json gespiegelt (folgen)", z["takt"] == "folgen", z.get("takt"))

# ---------------------------------------------------------------------------------------------------------
# 3) Aktivität, Selbsterkennung, Lämpchen, Bild
# ---------------------------------------------------------------------------------------------------------
midiweg.lesen()                         # Zwischenspeicher füllen (die Erkennung arbeitet im MIDI-Faden ohne Datei)
midiweg.aktivitaet("din", bytes([0x93, 50, 90]))
pruef("Selbsterkennung: Handpan wartet allein (Keytar fest auf 3) → aber Kanal 4 ist frei → erkannt",
      midiweg._quelle(midiweg._cache["daten"], "handpan")["kanal"] == 4)
midiweg.aktivitaet_schreiben(app="Test", erzwingen=True)
pruef("… und gespeichert (Kanal 4 · erkannt)", midiweg.zeilen()[[x["schluessel"] for x in midiweg.zeilen()].index("quelle:handpan:kanal")]["wert"]
      == "Kanal 4 · erkannt")
pruef("Lämpchen nach /tmp geschrieben", json.load(open(os.environ["ZG_MIDI_AKTIV"]))["quellen"]["din"]["note"] == 50)
midiweg.gesendet("din", bytes([0x94, 50, 90]))
b = midiweg.bild_daten("Testapp")
hp = next(x for x in b["links"] if x["id"] == "handpan")
sf = next(x for x in b["rechts"] if x["id"] == "streichfett")
pruef("Bild: Handpan grün mit Note und Zeit", hp["lampe"] == "gruen" and hp["aktiv"].startswith("D3 vor"), hp)
pruef("Bild: Streichfett grün", sf["lampe"] == "gruen" and sf["kanal_text"] == "Kanal 5", sf)
kt = next(x for x in b["links"] if x["id"] == "keytar")
pruef("Bild: Keytar (Kanal 3) leuchtet nicht bei Kanal-4-Tönen", kt["lampe"] == "aus", kt)
pruef("Bild: Linien mit Farben, Thru-Text", any(li["art"] == "thru" and li["text"] == "Thru · alle → K5" and li["rgb"] == midiweg.FARBEN["glut"]
                                               for li in b["linien"]), b["linien"])
pruef("Bild: Mitte = App, hört mit", b["mitte"]["name"] == "Testapp" and "Handpan" in b["mitte"]["zeilen"][1], b["mitte"])
pruef("Bild: nie Blau", all(not (c[2] > max(c[0], c[1]) and c[0] < 0.6 * c[2]) for c in
                            [x["rgb"] for x in b["links"] + b["rechts"] + b["linien"]]))
tz = midiweg.takt_zustand()
pruef("Takt-Zustand ohne Clock: rot „TR-8S? · kein Takt!“", (tz["wort"], tz["unter"], tz["farbe"]) == ("TR-8S?", "kein Takt!", "rot"), tz)
for i in range(30):
    midiweg.aktivitaet("usb:tr-8s", b"\xf8", time.time() - 0.6 + i * 0.02)
tz = midiweg.takt_zustand()
pruef("Takt-Zustand mit Clock: grün „Takt kommt“ + BPM", tz["farbe"] == "gruen" and tz["unter"] == "Takt kommt" and 100 < tz["bpm"] < 150, tz)
pruef("hoert_mit: Keytar an, BeatStep aus", midiweg.hoert_mit("din", 3) and not midiweg.hoert_mit("usb:arturia-beatstep-pro"))
neu = midiweg.geraete_erkennen([(24, 0, "Arturia BeatStep Pro"), (28, 0, "Korg nanoKEY2")])
pruef("USB-Geräte erkannt: nur das neue, mit Namen", neu == ["Korg nanoKEY2"] and
      midiweg._quelle(midiweg.lesen(), "usb-korg-nanokey2")["anschluss"] == "usb:korg-nanokey2", neu)
gesehen = []
bo = midiweg.beobachten(lambda d: gesehen.append(d), abstand=0.2)
time.sleep(0.3)
midiweg.weiter("ziel:zynthian:kanal")
time.sleep(0.8)
bo.stop()
pruef("beobachten meldet Änderungen", gesehen and midiweg._ziel(gesehen[-1], "zynthian")["kanal"] == 1)
# kaputte Datei → .bak → nie ein Fehler
with open(os.environ["ZG_MIDI_WEG"], "w") as f:
    f.write("{kaputt")
midiweg._cache.update(mtime=None, daten=None)
pruef("kaputte Datei: letzte gute Fassung", midiweg.thru("din", "din")["kanal_raus"] == 5)

# ---------------------------------------------------------------------------------------------------------
# 3b) seit 2.4: Auswahlblatt, Entschlacken, Zuordnung Handpan/Keytar, Takt-Schalter
# ---------------------------------------------------------------------------------------------------------
pruef("2.4 angekündigt", getattr(midiweg, "HAT_AUSWAHLBLATT", False) and zyngemeinsam.API_UNTERVERSION >= 4)
_a = midiweg.kanal_auswahl("quelle:keytar")
pruef("Auswahlblatt Gerät: alle, 1–16, erkennen + Eingang/anpinnen/verbergen",
      [o["text"] for o in _a["optionen"]] == ["alle"] + [str(k) for k in range(1, 17)] + ["erkennen"]
      and [z["schluessel"] for z in _a["zusatz"]] == ["eingang", "anpinnen", "verbergen"] and _a["wert"] == 3, _a)
_z = midiweg.kanal_auswahl("ziel:streichfett:kanal")
pruef("Auswahlblatt Ziel: wie gekommen, 1–16, keine Zusatzzeilen",
      _z["optionen"][0]["text"] == "wie gekommen" and len(_z["optionen"]) == 17 and not _z["zusatz"] and _z["wert"] == 5, _z)
pruef("BeatStep/TR-8S haben keine Eingangs-Zeile", [z["schluessel"] for z in midiweg.kanal_auswahl("beatstep")["zusatz"]]
      == ["anpinnen", "verbergen"])
pruef("kanal_setzen: Gerät 11", midiweg.kanal_setzen("quelle:keytar", 11) == "Kanal 11" and midiweg.eingang_kanal("keytar") == 11)
pruef("kanal_setzen: erkennen", midiweg.kanal_setzen("quelle:keytar", -1) == "erkennt beim ersten Ton")
pruef("kanal_setzen: Ziel wie gekommen", midiweg.kanal_setzen("ziel:zynthian", 0) == "wie gekommen")
for _falsch in (("quelle:keytar", 17), ("ziel:streichfett", -1), ("quelle:keytar", "x")):
    try:
        midiweg.kanal_setzen(*_falsch)
        pruef(f"kanal_setzen lehnt {_falsch} ab", False)
    except (ValueError, KeyError):
        pass
midiweg.kanal_setzen("quelle:keytar", 3)
# Entschlacken
_karten = os.path.join(_bbdir, "cards")
midiweg.KARTEN = _karten
with open(_karten, "w") as _f:
    _f.write(" 0 [vc4hdmi0       ]: vc4-hdmi - vc4-hdmi-0\n                      vc4-hdmi-0\n"
             " 2 [nanoKEY2       ]: USB-Audio - Korg nanoKEY2\n                      KORG INC. nanoKEY2 at usb-1\n")
pruef("USB-Geräte aus /proc/asound/cards", midiweg.usb_angeschlossen() == {"usb:korg-nanokey2": "Korg nanoKEY2"},
      midiweg.usb_angeschlossen())
_leer = {"quellen": {}, "ziele": {}}
_b = midiweg.bild_daten("T", akt=_leer)
_ids = [x["id"] for x in _b["links"]]
pruef("Bild: Handpan, Keytar (DIN), TR-8S (gibt den Takt), nanoKEY (steckt) – BeatStep ohne Aktivität nicht",
      _ids == ["handpan", "keytar", "tr8s", "usb-korg-nanokey2"] and [v["id"] for v in _b["verborgen"]] == ["beatstep"], _ids)
_b = midiweg.bild_daten("T", akt={"quellen": {"usb:arturia-beatstep-pro": {"zuletzt": time.time() - 30}}, "ziele": {}})
pruef("BeatStep erscheint, wenn er in den letzten Minuten gesendet hat", "beatstep" in [x["id"] for x in _b["links"]])
_b = midiweg.bild_daten("T", akt={"quellen": {"usb:arturia-beatstep-pro": {"zuletzt": time.time() - 900}}, "ziele": {}})
pruef("… nach 15 min wieder weg", "beatstep" not in [x["id"] for x in _b["links"]])
midiweg.takt_setzen("app")
with open(_karten, "w") as _f:
    _f.write("")
pruef("TR-8S ausgeblendet, wenn sie weder steckt noch den Takt gibt",
      "tr8s" not in [x["id"] for x in midiweg.bild_daten("T", akt=_leer)["links"]])
pruef("anpinnen", "angepinnt" in midiweg.zusatz_setzen("tr8s", "anpinnen")
      and "tr8s" in [x["id"] for x in midiweg.bild_daten("T", akt=_leer)["links"]])
midiweg.zusatz_setzen("tr8s", "anpinnen")
midiweg.takt_setzen("extern")
pruef("verbergen", "verborgen" in midiweg.zusatz_setzen("keytar", "verbergen")
      and "keytar" not in [x["id"] for x in midiweg.bild_daten("T", akt=_leer)["links"]])
pruef("alle Geräte zeigen", midiweg.alle_zeigen() and len(midiweg.bild_daten("T", akt=_leer)["links"]) == len(midiweg.lesen()["quellen"]))
pruef("… und wieder nur aktive (auch als Menüzeile)", midiweg.weiter("alle_zeigen") == "nur aktive")
midiweg.zusatz_setzen("keytar", "verbergen")
pruef("Keytar wieder sichtbar", "keytar" in [x["id"] for x in midiweg.bild_daten("T", akt=_leer)["links"]])
# Zuordnung: Eingang und Kanal
pruef("Eingänge: DIN zuerst, dann USB-Geräte", [e[0] for e in midiweg.eingaenge()][:2] == ["din", "usb:arturia-beatstep-pro"],
      midiweg.eingaenge())
pruef("Handpan auf den nanoKEY (USB)", midiweg.eingang_setzen("handpan", "usb:korg-nanokey2") == "USB: Korg nanoKEY2"
      and midiweg._quelle(midiweg.lesen(), "handpan")["anschluss"] == "usb:korg-nanokey2")
midiweg.kanal_setzen("handpan", 2)
pruef("… dann ist ein Ton vom nanoKEY die Handpan", midiweg.geraet_fuer("usb:korg-nanokey2", 2)["id"] == "handpan")
pruef("… das erkannte nanoKEY-Gerät steht nicht doppelt im Bild",
      [x["id"] for x in midiweg.bild_daten("T", akt=_leer)["links"]].count("usb-korg-nanokey2") == 0)
pruef("… und am DIN ist nur noch die Keytar", midiweg.geraet_fuer("din", 2)["id"] == "keytar")
pruef("Menüzeile Eingang (andere Apps erben sie)", any(z["schluessel"] == "quelle:handpan:eingang" and z["wert"] == "USB: Korg nanoKEY2"
                                                       for z in midiweg.zeilen()))
pruef("Eingang per Menüzeile weiter (antippen)", midiweg.weiter("quelle:handpan:eingang") != "USB: Korg nanoKEY2")
midiweg.eingang_setzen("handpan", "din")
midiweg.kanal_setzen("handpan", 4)
pruef("Handpan zurück auf DIN Kanal 4", midiweg.geraet_fuer("din", 4)["id"] == "handpan"
      and "DIN" in midiweg._quelle(midiweg.lesen(), "handpan")["sub"])
pruef("Ohne eigenen Kanal gehört ein Ton weiter der Handpan (11.06 bleibt)", midiweg.geraet_fuer("din", 9)["id"] == "handpan")
try:
    midiweg.eingang_setzen("beatstep", "din")
    pruef("Eingang nur für Handpan/Keytar", False)
except KeyError:
    pass
# Takt-Schalter
_ts = midiweg.takt_stellungen("Tekk-Maschine", akt=_leer)
pruef("Takt-Schalter: drei Stellungen, extern an",
      [s["text"] for s in _ts] == ["TR-8S gibt den Takt", "Zynthian gibt den Takt", "aus"] and _ts[0]["an"]
      and "DIN-Out" in _ts[1]["unter"], _ts)
pruef("Takt-Schalter wirkt auf takt() und zynsimple.json", midiweg.weiter("takt:app") == "Zynthian gibt den Takt"
      and midiweg.takt()["modus"] == "app" and json.load(open(os.environ["ZS_JSON"]))["takt"] == "senden")
pruef("Menüzeile „Takt“ zeigt denselben Wert", next(z for z in midiweg.zeilen() if z["schluessel"] == "takt")["wert"]
      == "Zynthian gibt den Takt")
midiweg.weiter("takt:extern")
midiweg.KARTEN = "/gibt-es-nicht/cards"
pruef("ohne /proc/asound: None, nie ein Fehler", midiweg.usb_angeschlossen() is None and midiweg.bild_daten("T")["links"])

# ---------------------------------------------------------------------------------------------------------
# 4) Zustand (Leiste)
# ---------------------------------------------------------------------------------------------------------
zustand.melden("spielt", True)
zustand.melden("tempo", 128.0)
zustand.melden("tonart", "D Moll")
zustand.melden("pegel", 0.4)
zustand.melden("meldung", "kurz", dauer=0.2)
f = zustand.als_dict(zustand.zustand("Test"))
pruef("Leiste: alle Felder", set(f) == set(zustand.FELDER), sorted(f))
pruef("Leiste: ▶ 128, D Moll, Ton grün", (f["start"]["text"], f["tempo"]["text"], f["tonart"]["text"], f["ton"]["farbe"]) ==
      ("▶", "128", "D Moll", "gruen"), f)
pruef("Leiste: Takt TR-8S · Takt kommt (grün)", (f["takt"]["text"], f["takt"]["unter"], f["takt"]["farbe"]) == ("TR-8S", "Takt kommt", "gruen"))
pruef("Leiste: Handpan → MIDI OUT", f["midi"]["text"] == "Handpan → MIDI OUT" and f["midi"]["wert"]["quelle"][1] == "gruen", f["midi"])
time.sleep(0.25)
zustand.melden("ton", False)
f = zustand.als_dict(zustand.zustand("Test"))
pruef("Leiste: Ton weg → KEIN TON rot, Wichtigkeit 3; Meldung abgelaufen", f["ton"]["text"] == "KEIN TON" and f["ton"]["wichtig"] == 3
      and "meldung" not in f)
pruef("schlimmstes() nennt das rote Feld", zustand.schlimmstes(list(f.values()))["feld"] == "ton")
zustand.melden("ton", True)
t0 = time.perf_counter()
for _ in range(50):
    zustand.zustand("Test")
pruef("Leiste: schnell (< 5 ms je Aufruf)", (time.perf_counter() - t0) / 50 < 0.005, (time.perf_counter() - t0) / 50)

# ---------------------------------------------------------------------------------------------------------
# 5) Auftritts-Modus
# ---------------------------------------------------------------------------------------------------------
pruef("Auftritt aus, keine Zeile", not auftritt.an() and auftritt.zeile() is None)
auftritt.setzen(True, von="test")
pruef("setzen() kennt den Stand sofort", auftritt.an() and zyngemeinsam.auftritt_an())
auftritt.warten()
pruef("Datei mit Herkunft, Zeile zum Ausschalten", os.path.exists(os.environ["ZS_AUFTRITT"]) and auftritt.info()["von"] == "test"
      and auftritt.zeile()["text"].startswith("Auftritts-Modus ist an"))
pruef("Updates gesperrt im Auftritt", auftritt.updates_gesperrt()[0] and update.gesperrt()[0])
f = zustand.als_dict(zustand.zustand())
pruef("Leiste: Schloss violett", f["schloss"]["farbe"] == "violett" and f["schloss"]["wert"] is True)
auftritt.setzen(False, warten=True)
pruef("ausschalten", not auftritt.an() and not os.path.exists(os.environ["ZS_AUFTRITT"]))
open(os.environ["ZS_DT_MARKE"], "w").close()
pruef("Dauertest läuft (Marke frisch)", auftritt.dauertest_laeuft() and auftritt.dauertest_sperrt("Update"))
alt = time.time() - 100
os.utime(os.environ["ZS_DT_MARKE"], (alt, alt))
pruef("Dauertest-Marke alt → läuft nicht", not auftritt.dauertest_laeuft())
pruef("Dauertest stoppen legt die Stopp-Datei an", auftritt.dauertest_stoppen() and os.path.exists(os.environ["ZS_DT_STOPP"]))
auftritt.spielt_melden()
pruef("spielt gerade → kein Hintergrund", auftritt.spielt_gerade() and not auftritt.darf_hintergrund())

# ---------------------------------------------------------------------------------------------------------
# 6) Bühnen-Check
# ---------------------------------------------------------------------------------------------------------
gesendet = []
chk = buehne.BuehnenCheck("Testapp", senden=lambda z, b: gesendet.append((z, bytes(b))) or True, ton_pegel=lambda: -18.0,
                          eingang_pegel=lambda: -20.0, warten_s=1.5, clock_s=0.5)
pruef("vor dem Start: offen, PLAY = prüfen", chk.urteil()["stufe"] == "offen")
chk.starten()
time.sleep(0.25)
p = {x["id"]: x for x in chk.punkte()}
pruef("Handpan wartet: „schlag die Handpan an“ (gelb ?)", p["handpan"]["stufe"] == "wartet" and p["handpan"]["zeichen"] == "?"
      and "schlag" in p["handpan"]["satz"], p["handpan"])
pruef("Testnote wartet auf F1/F2", chk.wartet_auf_antwort() and chk.urteil()["stufe"] == "laeuft")
chk.note_gesehen("din", bytes([0x93, 62, 100]))
for i in range(30):
    chk.takt_tick(time.time() + i * 0.0208)
pruef("F1 = klingt", chk.antwort(True))
chk.warten(10)
pruef("Testnote ging an den Streichfett-Kanal 5 (Note an + aus)", gesendet[:2] == [("din", bytes([0x94, 48, 80])), ("din", bytes([0x84, 48, 0]))],
      gesendet)
p = {x["id"]: x for x in chk.punkte()}
pruef("Handpan grün (D4 · Kanal 4)", p["handpan"]["stufe"] == "gruen" and "D4" in p["handpan"]["satz"] and "Kanal 4" in p["handpan"]["satz"],
      p["handpan"])
pruef("Testnote grün", p["testnote"]["stufe"] == "gruen", p["testnote"])
pruef("Ton raus / Eingang grün mit dB", p["ton"]["stufe"] == "gruen" and "-18 dB" in p["ton"]["satz"] and p["eingang"]["stufe"] == "gruen",
      (p["ton"], p["eingang"]))
pruef("Speicher: Stunden Mitschnitt", "h Mitschnitt" in p["speicher"]["satz"], p["speicher"])
pruef("am Ende Auftritts-Modus an", auftritt.an() and p["auftritt"]["stufe"] == "gruen", p["auftritt"])
u = chk.urteil()
pruef("Urteil ohne Rot", u["stufe"] in ("gruen", "rot") and (u["stufe"] == "gruen" or p["rechner"]["stufe"] == "rot"), u)
pruef("Protokoll geschrieben", "Bühnen-Check" in open(os.environ["ZG_CHECK_LOG"], encoding="utf-8").read())
auftritt.setzen(False, warten=True)
# zweiter Lauf: niemand antwortet, F2 → rot mit „was tun“
chk2 = buehne.BuehnenCheck("Testapp", senden=lambda z, b: True, warten_s=0.6, clock_s=0.3, auftritt_am_ende=False)
chk2.starten()
time.sleep(0.2)
chk2.antwort(False)
chk2.warten(10)
p = {x["id"]: x for x in chk2.punkte()}
u = chk2.urteil()
pruef("F2 = rot mit Was-tun-Satz", p["testnote"]["stufe"] == "rot" and "Streichfett" in p["testnote"]["was_tun"], p["testnote"])
pruef("ohne Anschlag nach Zeitgrenze gelb (sperrt nichts)", p["handpan"]["stufe"] == "gelb", p["handpan"])
pruef("ohne Clock: Takt rot", p["takt"]["stufe"] == "rot" and "MIDI-Clock" in p["takt"]["was_tun"], p["takt"])
pruef("Urteil rot, Was tun = erster roter Punkt", u["stufe"] == "rot" and u["titel"] == "Noch nicht bereit" and u["was_tun"].startswith("Testnote"), u)
pruef("ohne auftritt_am_ende bleibt er aus", not auftritt.an())
# im Dauertest schaltet der Check den Auftritts-Modus nicht an (Vertrag: nichts Dauerhaftes ändern)
open(os.environ["ZS_DT_MARKE"], "w").close()
chk_dt = buehne.BuehnenCheck("Testapp", senden=lambda z, b: True, warten_s=0.3, clock_s=0.1)
chk_dt.starten()
chk_dt.warten(10)
p = {x["id"]: x for x in chk_dt.punkte()}
pruef("im Dauertest: Auftritts-Modus bleibt aus, Punkt sagt warum", not auftritt.an() and "Dauertest" in p["auftritt"]["satz"],
      p["auftritt"])
os.remove(os.environ["ZS_DT_MARKE"])
chk3 = buehne.BuehnenCheck("ohne Senden", warten_s=0.3, clock_s=0.1, auftritt_am_ende=False)
chk3.starten()
chk3.warten(10)
p = {x["id"]: x for x in chk3.punkte()}
pruef("ohne Senden und ohne Verteiler: Testnote gelb statt ins Leere", p["testnote"]["stufe"] == "gelb", p["testnote"])

# ---------------------------------------------------------------------------------------------------------
# 7) Grund-Karte
# ---------------------------------------------------------------------------------------------------------
k = tasten.karte_erben({"PLAY": ("Echo", tasten.ROT), "F1": ("Drums weg", tasten.ORANGE), "UP": None},
                       fenster={"PAD": "Raster", "CTRL": "Klang", "MIXER": "Mischer", "ZS3": "Spielen"}, aktiv="ZS3",
                       zustand={"spielt": True})
pruef("Grund-Karte: PLAY bleibt Start/Stop (hell, spielt)", k["PLAY"] == ("Start/Stop", tasten.GRUEN), k["PLAY"])
pruef("Grund-Karte: STOP Panik, REC Aufnahme, TEMPO Tap, BACK, MENU", (k["STOP"][0], k["REC"][0], k["TEMPO"][0], k["BACK"][0], k["MENU"][0])
      == ("Panik", "5 s halten: Aufnahme an/aus", "Tap", "Zurück", "Menü"), k["REC"])
pruef("Grund-Karte: Fenster, aktives hell", k["ZS3"] == ("Spielen", tasten.GOLD) and k["PAD"][0] == "Raster" and k["PAD"][1] != tasten.GOLD)
pruef("Grund-Karte: App-Teile (F1) und None = aus", k["F1"] == ("Drums weg", tasten.ORANGE) and "UP" not in k)
k2 = tasten.karte_erben({"PLAY": ("Saite", tasten.GRUEN)}, ausnahmen={"PLAY": "Bard Hero im Spiel"})
pruef("Ausnahme mit Grund wirkt", k2["PLAY"][0] == "Saite")
ab = tasten.abweichungen({"REC": "freeze", "PLAY": "start_stop", "ALT+TEMPO": "takt_quelle"})
pruef("abweichungen: REC anders, Takt-Quelle auf Taste verboten", ("REC", "aufnahme", "freeze") in ab and
      any(x[0] == "ALT+TEMPO" for x in ab) and not any(x[0] == "PLAY" for x in ab), ab)
licht = tasten.Licht(os.path.join(T, "led.sock"))
pruef("LEDs aus der geerbten Karte, kein Blau", licht.karte(k) >= 0 and all(r[2] <= max(r[0], r[1]) or r[0] >= 0.6 * r[2]
                                                                            for r in licht.stand.values()))

# ---------------------------------------------------------------------------------------------------------
# 7b) REC = 5 s halten (HalteTaste) – simulierte Zeit
# ---------------------------------------------------------------------------------------------------------
pruef("API 2.1: HAT_HALTETASTE, REC_HALTEN_S = 5, API_VERSION bleibt 2",
      tasten.HAT_HALTETASTE is True and tasten.REC_HALTEN_S == 5.0 and zyngemeinsam.API_VERSION == 2
      and getattr(zyngemeinsam, "API_UNTERVERSION", 0) >= 1)
UHR = [100.0]
aus_ = []
ht = tasten.HalteTaste("REC", tasten.REC_HALTEN_S, bei_fertig=lambda: aus_.append(UHR[0]), uhr=lambda: UHR[0])
ht.druck()
for t_ in (0.5, 1.0, 2.0, 3.0, 4.0, 4.9):
    UHR[0] = 100.0 + t_
    ht.tick()
pruef("4,9 s gehalten: löst nicht aus", not aus_ and ht.gehalten() and abs(ht.fortschritt() - 0.98) < 1e-6, (aus_, ht.fortschritt()))
pruef("Text: weiter halten → Aufnahme starten (1 s)", ht.text(False) == "weiter halten → Aufnahme starten (1 s)", ht.text(False))
pruef("Text bei laufender Aufnahme: stoppen", "Aufnahme stoppen" in ht.text(True))
UHR[0] = 104.95
pruef("bei 4,95 s immer noch nichts", not ht.tick() and not aus_)
pruef("4,9 s und dann loslassen: abgebrochen, nichts passiert", ht.los() == "abgebrochen" and not aus_)
UHR[0] = 200.0
ht.druck()
UHR[0] = 205.0
pruef("genau 5 s: löst aus (einmal)", ht.tick() is True and len(aus_) == 1 and ht.fortschritt() == 1.0)
UHR[0] = 207.0
pruef("weiter gehalten: kein zweites Mal", ht.tick() is False and len(aus_) == 1)
pruef("loslassen nach dem Auslösen = fertig", ht.los() == "fertig" and len(aus_) == 1)
UHR[0] = 300.0
ht.druck()
UHR[0] = 305.0
pruef("Loslassen genau bei 5 s (ohne tick) löst noch aus", ht.los() == "fertig" and len(aus_) == 2)
UHR[0] = 400.0
ht.druck()
UHR[0] = 400.2
pruef("kurz angetippt (< 0,45 s) = antippen, nichts ausgelöst, kein Fortschritt gezeigt",
      not ht.zeigt() and ht.los() == "antippen" and len(aus_) == 2)
UHR[0] = 500.0
ht.druck()
UHR[0] = 502.0
pruef("andere Taste während des Haltens bricht ab", ht.andere_taste() is True and not ht.gehalten())
UHR[0] = 506.0
ht.tick()
pruef("… und auch nach 6 s passiert nichts, Loslassen = abgebrochen", ht.los() == "abgebrochen" and len(aus_) == 2)
UHR[0] = 600.0
ht.druck()
UHR[0] = 600.1
ht.andere_taste()
pruef("andere Taste schon im Vorlauf: Loslassen ist kein Antippen", ht.los() == "abgebrochen")
pruef("andere Taste ohne Halten: nichts", ht.andere_taste() is False)
kaputt = tasten.HalteTaste(bei_fertig=lambda: 1 / 0, uhr=lambda: UHR[0])
UHR[0] = 700.0
kaputt.druck()
UHR[0] = 706.0
pruef("Fehler in bei_fertig wird gefangen", kaputt.tick() is True and "division" in (kaputt.fehler or ""))
# LED-Fortschritt: matt → hellrot, Blinken beim Auslösen, Puls bei laufender Aufnahme, sonst None (App-Farbe)
led_ht = tasten.HalteTaste(uhr=lambda: UHR[0])
UHR[0] = 800.0
pruef("LED ungehalten, keine Aufnahme: None (eigene Farbe der App)", led_ht.led(False) is None)
led_ht.druck()
UHR[0] = 800.2
pruef("LED im Vorlauf (Antippen): noch None", led_ht.led(False) is None)
reihe = []
for t_ in (0.5, 1.5, 2.5, 3.5, 4.5, 4.99):
    UHR[0] = 800.0 + t_
    reihe.append(led_ht.led(False))
pruef("LED füllt sich: Rot steigt stetig, kein Blau", all(b[0] < a[0] for b, a in zip(reihe, reihe[1:]))
      and all(c[2] <= c[0] for c in reihe) and reihe[0][0] < 60 and reihe[-1][0] > 200, reihe)
UHR[0] = 805.0
led_ht.tick()
blink = []
for t_ in (0.0, 0.05, 0.1, 0.15, 0.2, 0.25):
    UHR[0] = 805.0 + t_
    blink.append(led_ht.led(False))
pruef("LED blinkt kurz beim Auslösen (hell/aus im Wechsel)", tasten.ROT_HELL in blink and tasten.AUS in blink, blink)
led_ht.los()
UHR[0] = 810.0
puls = set()
for i_ in range(12):
    UHR[0] = 810.0 + i_ * 0.1
    puls.add(led_ht.led(True))
pruef("LED pulsiert rot bei laufender Aufnahme", len(puls) > 4 and all(c[0] > c[1] and c[2] <= c[0] for c in puls), puls)
pruef("rec_led: ohne alles matt rot", tasten.rec_led(False) == tasten.matt(tasten.ROT, 0.35))
pruef("Balken", led_ht.balken() == "▱" * 10)
# karte_erben zeigt die Regel: Grund-REC und App-Ausnahme (Freeze) mit Zusatz „5 s halten: Aufnahme“
k3 = tasten.karte_erben({"REC": ("❄ Freeze", tasten.WARMWEISS)}, ausnahmen={"REC": "Mischpult: Antippen = Freeze"},
                        zustand={"aufnahme": False, "rec_halte": led_ht})
pruef("karte_erben: Ausnahme-Beschriftung zeigt die 5-s-Regel", k3["REC"][0] == "❄ Freeze · 5 s halten: Aufnahme", k3["REC"])
UHR[0] = 900.0
led_ht.druck()
UHR[0] = 902.5
k4 = tasten.karte_erben({"REC": ("❄ Freeze", tasten.WARMWEISS)}, ausnahmen={"REC": "Freeze"},
                        zustand={"aufnahme": False, "rec_halte": led_ht})
pruef("karte_erben: beim Halten zeigt REC den Fortschritt", k4["REC"][1] == led_ht.led(False) and k4["REC"][1] != tasten.WARMWEISS)
k5 = tasten.karte_erben(zustand={"aufnahme": False, "rec_halte": led_ht})
pruef("Grund-Karte: REC-LED aus der HalteTaste", k5["REC"] == ("5 s halten: Aufnahme an/aus", led_ht.led(False)), k5["REC"])
led_ht.los()

# ---------------------------------------------------------------------------------------------------------
# 8) Updates: sparsam, Git-Weg, Bibliothek zuerst
# ---------------------------------------------------------------------------------------------------------
QUELLE = os.path.join(T, "gh")                 # „GitHub“: Dateien des neuen Stands
os.makedirs(os.path.join(QUELLE, "gemeinsam", "zyngemeinsam"))
for n, inhalt in (("install.sh", "echo 'SCHRITT 1/1 Kopieren'\necho 'Fertig! Version 2.0 ist installiert.'\n"),
                  ("app.py", "print('neu')\n"), ("bleibt.txt", "gleich\n"), ("VERSION", "2.0\n"),
                  ("gemeinsam/zyngemeinsam/__init__.py", "API_VERSION = 9\n"), ("gemeinsam/zyngemeinsam/neu.py", "x = 1\n")):
    with open(os.path.join(QUELLE, n), "w") as f:
        f.write(inhalt)
STAND = "a" * 40
geladen = []


def falsch_holen_alles(url, timeout=30, ua=None):
    if "/commits/" in url:
        return json.dumps({"sha": STAND}).encode()
    if "/git/trees/" in url:
        baum = []
        for w, _, fs in os.walk(QUELLE):
            for n in fs:
                p = os.path.join(w, n)
                baum.append({"path": os.path.relpath(p, QUELLE), "type": "blob", "sha": update.blob_sha(p), "size": os.path.getsize(p),
                             "mode": "100755" if n.endswith(".sh") else "100644"})
        return json.dumps({"tree": baum}).encode()
    if url.startswith("https://raw.githubusercontent.com/") and "/VERSION" in url:
        return open(os.path.join(QUELLE, "VERSION"), "rb").read()
    raise OSError(url)


def falsch_datei(url, ziel, timeout=60, ua=None):
    rel = url.split(STAND + "/", 1)[1]
    geladen.append(rel)
    shutil.copy(os.path.join(QUELLE, rel), ziel)


update._holen_alles, update._datei_holen = falsch_holen_alles, falsch_datei
HIER = os.path.join(T, "app")
DAT = os.path.join(T, "appdaten")
os.makedirs(HIER)
for n, inhalt in (("app.py", "print('alt')\n"), ("bleibt.txt", "gleich\n"), ("VERSION", "1.0\n")):
    with open(os.path.join(HIER, n), "w") as f:
        f.write(inhalt)
app = update.App("testapp", "gans/test", HIER, DAT, "app.py")
u = update.Updater(app, teilweise=True)
u.starten("2.0")
t0 = time.time()
while u.stand["aktiv"] and time.time() - t0 < 20:
    time.sleep(0.1)
pruef("Teil-Update: installiert", u.stand["fertig"] and not u.stand["fehler"], u.stand)
pruef("Teil-Update: nur Geändertes geladen (nicht bleibt.txt)", "bleibt.txt" not in geladen and "app.py" in geladen, geladen)
pruef("blob_sha wie git", update.blob_sha(os.path.join(QUELLE, "bleibt.txt")) ==
      subprocess.run(["git", "hash-object", os.path.join(QUELLE, "bleibt.txt")], capture_output=True, text=True).stdout.strip())
# Bibliothek zuerst
BIB = os.path.join(T, "bib")
os.makedirs(os.path.join(BIB, "zyngemeinsam"))
with open(os.path.join(BIB, "zyngemeinsam", "VERSION"), "w") as f:
    f.write("1.0\n")
r = update.bibliothek_aktualisieren(zweig="main", ziel=BIB, repo="gans/zynsimple")
pruef("Bibliothek: atomar ersetzt, mit VERSION", r["ok"] and r["nachher"] == "2.0" and
      os.path.exists(os.path.join(BIB, "zyngemeinsam", "neu.py")) and update.bibliothek_installiert(BIB) == "2.0"
      and not os.path.exists(os.path.join(BIB, "zyngemeinsam.neu")), r)
r = update.bibliothek_aktualisieren(zweig="main", ziel=BIB, repo="gans/zynsimple")
pruef("Bibliothek: zweites Mal „aktuell“", r["ok"] and "aktuell" in r["text"], r)
auftritt.setzen(True, warten=True)
r = update.bibliothek_aktualisieren(zweig="main", ziel=BIB)
pruef("Bibliothek: im Auftritt gesperrt", not r["ok"] and "Auftritt" in r["text"], r)
pruef("Git-Weg: im Auftritt gesperrt", not update.GitWeg(os.path.join(T, "x"), "r").aktualisieren()["ok"])
auftritt.setzen(False, warten=True)
# Git-Weg mit lokalem „GitHub“
ORIGIN = os.path.join(T, "origin")
SEITE = os.path.join(T, "seite")
g = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")


def git(*a, cwd=None):
    return subprocess.run(["git"] + list(a), cwd=cwd, env=g, capture_output=True, text=True, check=True).stdout.strip()


os.makedirs(ORIGIN)
git("init", "-q", "-b", "main", cwd=ORIGIN)
with open(os.path.join(ORIGIN, "a.txt"), "w") as f:
    f.write("eins\n")
with open(os.path.join(ORIGIN, "b.txt"), "w") as f:
    f.write("bleibt\n")
git("add", "-A", cwd=ORIGIN)
git("commit", "-qm", "1", cwd=ORIGIN)
git("clone", "-q", "--depth", "1", "file://" + ORIGIN, SEITE)
ino_b = os.stat(os.path.join(SEITE, "b.txt")).st_ino
with open(os.path.join(ORIGIN, "a.txt"), "w") as f:
    f.write("zwei\n")
git("commit", "-qam", "2", cwd=ORIGIN)
gw = update.GitWeg(SEITE, "egal", "main", behalten=2)
schritte = []
r = gw.aktualisieren(lambda n, m, t: schritte.append(n))
alte = sorted(x for x in os.listdir(T) if x.startswith("seite.alt-"))
pruef("Git-Weg: aktualisiert, alte Fassung behalten", r["ok"] and open(os.path.join(SEITE, "a.txt")).read() == "zwei\n" and len(alte) == 1, r)
pruef("Git-Weg: alte Fassung heil (Hardlinks nicht verändert)", open(os.path.join(T, alte[0], "a.txt")).read() == "eins\n")
pruef("Git-Weg: Unverändertes als Hardlink", os.stat(os.path.join(SEITE, "b.txt")).st_ino == ino_b)
pruef("Git-Weg: Fortschritt 1–5", schritte == [1, 2, 3, 4, 5], schritte)
pruef("Git-Weg: zweites Mal „schon aktuell“", "aktuell" in gw.aktualisieren()["text"])
os.rename(SEITE, SEITE + ".neu")                          # Strom weg mitten im Tausch …
with open(os.path.join(SEITE + ".neu", ".zg-fertig"), "w") as f:
    f.write("x")
pruef("Git-Weg: halber Tausch repariert sich", gw.reparieren() == "halben Tausch nachgeholt" and os.path.isdir(SEITE))
pruef("Git-Weg: zurück zur vorigen Fassung", gw.zurueck() and open(os.path.join(SEITE, "a.txt")).read() == "eins\n")

# Leise auf der Karte: Ein Update darf dem, was gerade spielt, nicht den Takt nehmen (15.12.2026: beim Laden von
# Barden Beats stieg die Last von 1,6 auf 6,4 und die Wache kam 25 s nicht zum Messen). cp und git laufen deshalb
# mit kleiner Priorität – kann das Gerät kein ionice, läuft der Befehl unverändert (lieber langsam als gar nicht).
kann_leise = update.leise(["true"])[:1] == ["nice"]
update._LEISE = False
pruef("leise: ohne nice/ionice unverändert", update.leise(["git", "x"]) == ["git", "x"], update.leise(["git", "x"]))
update._LEISE = True
pruef("leise: kleine Priorität auf Rechenzeit und Karte",
      update.leise(["git", "x"]) == ["nice", "-n", "10", "ionice", "-c", "3", "git", "x"], update.leise(["git", "x"]))
update._LEISE = bool(kann_leise)
aufrufe = []


def _run_merker(befehl, *a, **k):
    aufrufe.append(list(befehl))
    return subprocess.run(befehl, *a, **k)


update.subprocess = types.SimpleNamespace(run=_run_merker, Popen=subprocess.Popen, call=subprocess.call,
                                          DEVNULL=subprocess.DEVNULL, TimeoutExpired=subprocess.TimeoutExpired)
try:
    r = gw.aktualisieren()
finally:
    update.subprocess = subprocess
pruef("Git-Weg: läuft auch leise durch", r["ok"] and open(os.path.join(SEITE, "a.txt")).read() == "zwei\n", r)
pruef("Git-Weg: .git wird mit cp -a kopiert (größter Schreibbatzen, nicht im eigenen Prozess)",
      any(b[-3:-2] == ["-a"] or ("-a" in b and b[-1].endswith(".neu/.git")) for b in aufrufe), aufrufe)
if kann_leise:
    ohne = [b for b in aufrufe if b[:1] != ["nice"]]
    pruef("Git-Weg: jeder Befehl mit kleiner Priorität (nice/ionice)", not ohne, ohne)
else:
    print("ok   (nice/ionice gibt es hier nicht – kleine Priorität nicht prüfbar)")

# ---------------------------------------------------------------------------------------------------------
# 9) zg_laden: immer die neuere Fassung
# ---------------------------------------------------------------------------------------------------------
from zyngemeinsam import zg_laden  # noqa: E402
INST, ERS = os.path.join(T, "inst"), os.path.join(T, "ersatz")
for w, v, api in ((INST, "10.84", 1), (ERS, "10.90", 2)):
    os.makedirs(os.path.join(w, "zyngemeinsam"))
    with open(os.path.join(w, "zyngemeinsam", "__init__.py"), "w") as f:
        f.write(f"API_VERSION = {api}\nWO = {w!r}\n")
    with open(os.path.join(w, "zyngemeinsam", "VERSION"), "w") as f:
        f.write(v)
pruef("zg_laden: Ersatzkopie ist neuer → sie", zg_laden.wahl(1, ERS, INST)["wurzel"] == ERS)
pruef("zg_laden: braucht API 2 → nur die Ersatzkopie passt", zg_laden.wahl(2, ERS, INST)["wurzel"] == ERS)
pruef("zg_laden: braucht API 3 → keine (eigener Weg)", zg_laden.wahl(3, ERS, INST) is None)
with open(os.path.join(INST, "zyngemeinsam", "VERSION"), "w") as f:
    f.write("11.0")
pruef("zg_laden: installierte neuer → sie", zg_laden.wahl(1, ERS, INST)["wurzel"] == INST)
r = subprocess.run([sys.executable, "-I", "-c", "import importlib.util,sys;"
                    f"s=importlib.util.spec_from_file_location('zg_laden', {os.path.join(WURZEL, 'gemeinsam', 'zyngemeinsam', 'zg_laden.py')!r});"
                    "m=importlib.util.module_from_spec(s);s.loader.exec_module(m);"
                    f"z=m.laden(1, {ERS!r}, {INST!r});print(z.WO)"], capture_output=True, text=True)
pruef("zg_laden: lädt wirklich die gewählte (nach Pfad, ohne Paket)", r.stdout.strip() == INST, r.stdout + r.stderr)

# ---------------------------------------------------------------------------------------------------------
# 10) DinLeser: ein Leser, Thru, Note aus folgt Note an, Takt, Wiederöffnen
# ---------------------------------------------------------------------------------------------------------
import pty  # noqa: E402,F401
import select  # noqa: E402
import tty  # noqa: E402
m_fd, s_fd = os.openpty()
tty.setraw(m_fd)
tty.setraw(s_fd)
pfad = os.ttyname(s_fd)
nachrichten, takte = [], []
leser = midi.DinLeser(pfad, bei_nachricht=lambda m, t: nachrichten.append(m), bei_takt=lambda b, t: takte.append(b),
                      thru=(True, 1, 5), warten_auf_frei=False, neu_oeffnen_s=0.2)
leser.start()
t0 = time.time()
while leser.fd is None and time.time() - t0 < 3:
    time.sleep(0.05)
pruef("DinLeser: Buchse offen, Geschwindigkeit eingestellt", leser.fd is not None and leser.baud.get("ok"), leser.stand())


def lesen_master(n_erwartet, zeit=2.0):
    roh, ende = b"", time.time() + zeit
    while len(roh) < n_erwartet and time.time() < ende:
        r, _, _ = select.select([m_fd], [], [], 0.1)
        if r:
            roh += os.read(m_fd, 256)
    return roh


# Running Status (zweite Note ohne Statusbyte), Clock mitten in der Nachricht, Kanal 2 wird nicht durchgelassen
os.write(m_fd, bytes([0x90, 60, 100, 0xF8, 62, 100, 0x91, 64, 100]))
roh = lesen_master(6)
pruef("DinLeser: Thru Kanal 1 → 5 mit Running Status", roh == bytes([0x94, 60, 100, 0x94, 62, 100]), roh.hex())
time.sleep(0.1)
pruef("DinLeser: alle Nachrichten an die App, Clock extra", nachrichten[:3] == [bytes([0x90, 60, 100]), bytes([0x90, 62, 100]),
                                                                              bytes([0x91, 64, 100])] and takte == [0xF8], (nachrichten, takte))
leser.thru_fest = (True, 1, 7)                    # Kanal raus umgestellt, während der Ton klingt
os.write(m_fd, bytes([0x80, 60, 0]))
roh = lesen_master(3)
pruef("DinLeser: Note aus nimmt den Weg seines Note an (Kanal 5, nicht 7)", roh == bytes([0x84, 60, 0]), roh.hex())
pruef("DinLeser: senden() aus der App", leser.senden(bytes([0xB0, 7, 100])) and lesen_master(3) == bytes([0xB0, 7, 100]))
pruef("DinLeser: Aktivität für die Lämpchen", midiweg._akt["quellen"]["din"]["noten"] > t0 and midiweg._akt["ziele"]["din"]["zuletzt"] > t0)
leser.schliessen("Test: Buchse weg")
t1 = time.time()
while leser.fd is None and time.time() - t1 < 3:
    time.sleep(0.05)
pruef("DinLeser: öffnet von selbst wieder", leser.fd is not None)
leser.stop()
os.close(m_fd)
os.close(s_fd)

# ---------------------------------------------------------------------------------------------------------
# 11) DJ-Pult: EIN Leser an der DIN-Buchse – das Thru reicht die Clock an den Takt-Folger
# ---------------------------------------------------------------------------------------------------------
sys.path.insert(0, os.path.join(WURZEL, "dj"))
import din_thru  # noqa: E402
quelltext = open(os.path.join(WURZEL, "dj", "dj-helfer.py"), encoding="utf-8").read()
pruef("dj-helfer: ClockEin öffnet die DIN-Buchse nicht, wenn das Thru läuft",
      "ClockEin(v, din_ueber_thru=bool(s.get(\"din_thru\", True) or takt_durch))" in quelltext
      and "bei_takt=takt_ein.takt_byte" in quelltext)
m_fd, s_fd = os.openpty()
tty.setraw(m_fd)
takt = []
th = din_thru.DinThru(os.ttyname(s_fd), bei_takt=lambda b, t: takt.append(b))
th.start()
time.sleep(0.3)
os.write(m_fd, bytes([0xFA, 0xF8, 0x90, 60, 100, 0xF8]))
roh = lesen_master(3)
time.sleep(0.1)
pruef("DJ-Thru: Clock/Start an den Takt-Folger, Noten weiter durch", takt == [0xFA, 0xF8, 0xF8] and roh == bytes([0x90, 60, 100]),
      (takt, roh.hex()))
ziel = os.path.realpath(os.ttyname(s_fd))
offen = [fd for fd in os.listdir("/proc/self/fd") if os.path.realpath("/proc/self/fd/" + fd) == ziel]
pruef("DJ-Thru: genau ein Leser an der Buchse (dazu nur der Test selbst)", len(offen) == 2, offen)
th.stop()

# ---------------------------------------------------------------------------------------------------------
# 12) Takt durchreichen (2.11): Clock/Start/Stop vom MIDI IN gehen am MIDI OUT weiter – wie eine Thru-Buchse
# ---------------------------------------------------------------------------------------------------------
midiweg.takt_setzen("extern")
pruef("Takt durchreichen: Grundwert an (Takt von außen)", midiweg.takt_durch() is True)
zl_t = {z["schluessel"]: z for z in midiweg.zeilen()}
pruef("Menüzeile „Takt durchreichen“ steht da", zl_t.get("takt_durch", {}).get("wert") == "an", zl_t.get("takt_durch"))
pruef("alte Sicht: eigener Schlüssel takt_durch (kein Noten-Weg)", midiweg.alt_ansicht().get("takt_durch", {}).get("nach") == "din"
      and not any(r.get("takt") for r in midiweg.alt_ansicht()["thru_regeln"]), midiweg.alt_ansicht())
rg = [r for r in kanaele.thru_regeln() if r.get("nur_takt")]
pruef("Verteiler-Regel: nur Takt, keine Noten", len(rg) == 1 and rg[0]["takt"] and rg[0]["nach"] == "din", rg)
midiweg.takt_setzen("app")
pruef("Zynthian gibt den Takt → fremder Takt geht NICHT durch (nie zwei Takte)", midiweg.takt_durch() is False
      and not [r for r in kanaele.thru_regeln() if r.get("nur_takt")])
midiweg.takt_setzen("extern")
pruef("abschalten per Menü", midiweg.weiter("takt_durch") is not None and midiweg.takt_durch() is False)
midiweg.weiter("takt_durch")
m_fd, s_fd = os.openpty()
tty.setraw(m_fd)
takt2, noten2 = [], []
ls = midi.DinLeser(os.ttyname(s_fd), bei_nachricht=lambda m_, t_: noten2.append(bytes(m_)), bei_takt=lambda b_, t_: takt2.append(b_),
                   warten_auf_frei=False)
ls.start()
for _ in range(60):
    if ls.fd is not None:
        break
    time.sleep(0.05)
os.write(m_fd, bytes([0xFA, 0xF8, 0x90, 60, 0xF8, 100, 0xF8, 0x80, 60, 0, 0xFC]))
aus_ = b""
ende_ = time.time() + 3
while time.time() < ende_ and len(aus_) < 11:
    r_, _, _ = select.select([m_fd], [], [], 0.2)
    if r_:
        aus_ += os.read(m_fd, 64)
pruef("DinLeser: Start, Clock, Stop gehen hinaus – und die Noten unversehrt (Clock mitten in der Note stört nicht)",
      [b for b in aus_ if b >= 0xF8] == [0xFA, 0xF8, 0xF8, 0xF8, 0xFC]
      and [b & 0xF0 if b & 0x80 else b for b in aus_ if b < 0xF8] == [0x90, 60, 100, 0x80, 60, 0], aus_.hex(" "))
for _ in range(100):      # die Bytes sind schon draußen, bevor der Leser sie auch der App gemeldet hat – kurz warten
    if len(takt2) >= 5 and len(noten2) >= 2 and ls.takt_n >= 5:
        break
    time.sleep(0.02)
pruef("… die App bekommt Takt und Noten trotzdem beide", takt2 == [0xFA, 0xF8, 0xF8, 0xF8, 0xFC] and len(noten2) == 2, (takt2, noten2))
pruef("… Takt zählt nicht als gesendete Note", ls.takt_n == 5 and ls.raus_n == 2, (ls.takt_n, ls.raus_n))
midiweg.weiter("takt_durch")
os.write(m_fd, bytes([0xF8, 0xF8]))
time.sleep(0.4)
r_, _, _ = select.select([m_fd], [], [], 0.2)
pruef("aus: kein Takt mehr am Ausgang", not r_ and takt2.count(0xF8) == 5, takt2)
midiweg.weiter("takt_durch")
ls.stop()
os.close(m_fd)
os.close(s_fd)
# DJ-Pult-Thru
m_fd, s_fd = os.openpty()
tty.setraw(m_fd)
th2 = din_thru.DinThru(os.ttyname(s_fd), takt_durch=True, noten=False)
th2.start()
time.sleep(0.4)
os.write(m_fd, bytes([0xF8, 0x90, 60, 100, 0xFA]))
time.sleep(0.4)
r_, _, _ = select.select([m_fd], [], [], 0.5)
aus_ = os.read(m_fd, 64) if r_ else b""
pruef("DJ-Pult: Noten-Thru aus, Takt durchreichen an → nur Clock/Start am Ausgang", aus_ == bytes([0xF8, 0xFA]), aus_.hex(" "))
th2.stop()
os.close(m_fd)

shutil.rmtree(T, ignore_errors=True)
# 2.15: Tasten-Helfer fragt beim Bedienen alle 4 ms ab, in Ruhe alle 10 ms
from zyngemeinsam import tasten as _zt  # noqa: E402
pruef("Tasten-Helfer: 4 ms beim Bedienen, ½ s danach 10 ms", _zt.abfrage_s(0.0) == 0.004 and _zt.abfrage_s(0.49) == 0.004
      and _zt.abfrage_s(0.5) == 0.010 and _zt.abfrage_s(99) == 0.010)

print("zyngemeinsam-2-Test: " + ("alles in Ordnung" if not fehler else f"{fehler} FEHLER"))
sys.exit(1 if fehler else 0)
