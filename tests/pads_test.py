#!/usr/bin/env python3
"""Pad-Effekte im DJ-Pult: Liste in dj/pads.py und Ausführung in der Mixxx-Belegung passen zusammen;
Laden/Speichern; die Belegung kommt in die Mixxx-Einstellungen; Menü-Befehle 116/117 sind verdrahtet."""
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["ZS_PADS"] = os.path.join(tempfile.mkdtemp(), "pads.json")
spec = importlib.util.spec_from_file_location("pads", os.path.join(HIER, "dj", "pads.py"))
pads = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pads)
fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


js = open(os.path.join(HIER, "dj", "mixxx", "Zynthian-V5-ZynSimple.js"), encoding="utf-8").read()
art = re.search(r"ZynV5\.PAD_ART = \{(.*?)\n\};", js, re.S).group(1)
js_ids = set(re.findall(r'"([a-z0-9]*)":', art))
pruef("jede Kennung aus pads.py hat eine Ausführung in der Belegung", set(pads.IDS) <= js_ids)
pruef("keine Ausführung ohne Eintrag in pads.py", js_ids <= set(pads.IDS))
js_std = re.search(r"ZynV5\.PAD_STANDARD = (\[.*?\]);", js, re.S).group(1)
pruef("Standard-Belegung gleich", json.loads(js_std) == pads.STANDARD)
pruef("3 Seiten × 8 Pads, alle bekannt", len(pads.STANDARD) == 24 and all(k in pads.IDS for k in pads.STANDARD))
pruef("ohne Datei: Standard", pads.laden() == pads.STANDARD)
pads.speichern(["hall", "unsinn", "", "bremse"])
pruef("Speichern prüft: Unbekanntes → Standard, frei bleibt frei, Rest aufgefüllt",
      pads.laden() == ["hall", "echo", "", "bremse"] + pads.STANDARD[4:])
open(pads.DATEI, "w").write(json.dumps(["bremse"] * 8))
pruef("alte Belegung (8 Pads) = Seite 1, Seiten 2 und 3 ab Werk", pads.laden() == ["bremse"] * 8 + pads.STANDARD[8:])
pruef("Spur: „hall@4“ bleibt, Unsinn wird zum ganzen Titel", pads.pruefen(["hall@4", "stotter@2", "echo@9", "gibts@1"])[:4]
      == ["hall@4", "stotter", "echo", pads.STANDARD[3]])
pruef("Spur-Name", pads.name("hall@4") == "Hall · Gesang" and pads.name("") == "frei")
pruef("Tastenname mit Seite", pads.tastenname(23) == "Seite 3 · ALT + F4" and pads.tastenname(11) == "Seite 2 · F4")
m = pads.fuer_mixxx()
pruef("für Mixxx: Belegung und Liste (Kennung, Name)", m["pads"] == pads.laden() and m["padListe"][0] == ["stotter", "Stotter"])
xml = open(os.path.join(HIER, "dj", "mixxx", "Zynthian-V5-ZynSimple.midi.xml"), encoding="utf-8").read()
pruef("Menü-Befehle CC 116/117 in der Belegung verdrahtet", "<midino>0x74</midino>" in xml and "<midino>0x75</midino>" in xml)
pruef("Pad-Effekte nutzen nicht den Effekt-Platz der DDJ-PAD-FX (Platz 1)", "padPlaetze" in js
      and "EffectUnit4_Effect1]" not in js)
# Ablauf in der Belegung mit einer nachgebauten Mixxx-Umgebung (node)
probe = r"""
var werte = {}, gesendet = [], timer = [];
var engine = { getValue: function(g, k) { return werte[g + k] || 0; }, setValue: function(g, k, v) { werte[g + k] = v; },
  beginTimer: function(ms, fn, e) { timer.push(fn); return timer.length; }, stopTimer: function() {},
  makeConnection: function() { return { disconnect: function() {} }; }, connectControl: function() {},
  brake: function(d, an) { werte["brake" + d] = an ? 1 : 0; }, spinback: function(d, an) { werte["spin" + d] = an ? 1 : 0; } };
var midi = { sendShortMsg: function() {}, sendSysexMsg: function(d) { var s = ""; for (var i = 2; i < d.length - 2; i += 2) { s += String.fromCharCode((d[i] << 7) | d[i + 1]); } gesendet.push(s); } };
var print = function() {};
var ZynSimpleFxReihe = true;
var ZynV5Config = { pads: ["stotter", "hall", "", "bremse", "wirbel", "tauchen", "steigen", "bassweg"] };
""" + js + r"""
werte["[Channel1]play"] = 1;
var F1 = ZynV5.N.F1, F2 = ZynV5.N.F2, F3 = ZynV5.N.F3, F4 = ZynV5.N.F4;
ZynV5._taste(F1, true);
var r = [werte["[Channel1]beatlooproll_0.5_activate"] === 1, !werte["[Channel2]beatlooproll_0.5_activate"]];
ZynV5._taste(F1, false);
r.push(werte["[Channel1]beatlooproll_0.5_activate"] === 0);
var laufen = function() { for (var n = 0; n < 6; n++) { var l = timer.slice(); timer.length = 0; l.forEach(function(f) { try { f(); } catch (e) {} }); } };
laufen(); ZynV5._taste(F2, true); laufen();   // der Hall hat einen festen Platz (3) und liegt dort schon bereit
r.push(werte["[EffectRack1_EffectUnit4_Effect3]loaded_effect"] === 3 && werte["[EffectRack1_EffectUnit4_Effect3]enabled"] === 1
       && werte["[EffectRack1_EffectUnit4_Effect3]parameter4"] > 0);
ZynV5._taste(F2, false);
ZynV5._taste(ZynV5.N.PAD, true); ZynV5._taste(F2, true);
ZynV5._regler(1, 1);                          // PAD halten + Pad halten + Regler 1 → nächster Effekt (Kennung nach „hall“)
var neu = ZynV5.padBelegung[1];
ZynV5._taste(F2, false); ZynV5._taste(ZynV5.N.PAD, false);
r.push(neu !== "hall" && werte["[EffectRack1_EffectUnit4_Effect3]parameter4"] === 0);   // Hall klingt aus, nimmt nichts Neues mehr auf
r.push(gesendet.some(function(s) { return s.indexOf("P|") === 0 && JSON.parse(s.slice(2))[1] === neu; }));
ZynV5._taste(F4, true); r.push(werte["brake1"] === 1); ZynV5._taste(F4, false); r.push(werte["brake1"] === 0);
ZynV5._taste(ZynV5.N.ALT, true); ZynV5._taste(F4, true); r.push(werte["[EqualizerRack1_[Channel1]_Effect1]button_parameter1"] === 1);
ZynV5._taste(ZynV5.N.ALT, false); ZynV5._taste(F4, false);  // ALT vor dem Pad losgelassen: trotzdem aus
r.push(werte["[EqualizerRack1_[Channel1]_Effect1]button_parameter1"] === 0);
ZynV5._taste(F3, true); ZynV5._taste(F3, false); r.push(true);   // freies Pad: nichts passiert, kein Fehler
ZynV5._befehl(116, 2); ZynV5._befehl(117, 0); r.push(ZynV5.padBelegung[2] === "stotter");
ZynV5._taste(ZynV5.N.CTRL, true); ZynV5._taste(F1, true); r.push(!werte["[Channel1]beatlooproll_0.5_activate"]); ZynV5._taste(F1, false); ZynV5._taste(ZynV5.N.CTRL, false);
console.log(JSON.stringify(r));
"""
d = tempfile.mkdtemp()
open(os.path.join(d, "p.js"), "w", encoding="utf-8").write(probe)
aus = subprocess.run(["node", os.path.join(d, "p.js")], capture_output=True, text=True, timeout=30)
try:
    r = json.loads(aus.stdout.strip().splitlines()[-1])
except Exception:
    r = None
    print(aus.stdout[-800:], aus.stderr[-1500:])
namen = ["F1 Stotter an (nur laufendes Deck)", "nicht auf dem stillen Deck", "loslassen = aus", "F2 Hall lädt Effekt und schaltet an",
         "halten + drehen = anderer Effekt, Hall klingt aus", "neue Belegung wird gespeichert (P|…)", "Bandbremse an", "Bandbremse aus",
         "ALT + F4 = Bass weg", "ALT zuerst losgelassen: Bass kommt trotzdem zurück", "freies Pad ohne Fehler",
         "Menü-Befehl belegt Pad 3 um", "CTRL gehalten: F1 ist Loop, kein Pad"]
for i, n in enumerate(namen):
    pruef("Belegung: " + n, bool(r) and i < len(r) and r[i] is True)
print("Pad-Test: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
