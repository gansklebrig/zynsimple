#!/usr/bin/env python3
"""Hinweisleiste des DJ-Pults (dj/dj-hud.py) mit dem echten Tk und den echten Texten aus dem Mixxx-Mapping:
- in jeder Ebene (mit/ohne ALT, CTRL, alle Pad-Seiten, mit/ohne DDJ, jeder Regler-Inhalt) steht nie Text über Text oder
  über dem Rand,
- beim Drehen bewegen sich nur die Balken – die Leiste wird nicht neu aufgebaut,
- Warnung und Einblendung passen immer in ihr Feld.
Braucht Xvfb, tkinter und node; fehlt etwas, wird übersprungen.   Aufruf: python3 tests/hud_test.py"""
import json
import os
import shutil
import subprocess
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, HIER)

NODE = r"""
const fs = require("fs");
let t = fs.readFileSync(process.argv[1], "utf8");
t = t.slice(0, t.indexOf("// ---- 1. Ohne DDJ")).replace(/__dirname/g, JSON.stringify(process.argv[2]));
eval(t + `
const aus = [], pads = JSON.parse(process.argv[3]);
const nimm = (w) => { aus.push("B|" + w.letzte("B"), "V|" + w.letzte("V")); };
for (const cfg of [{ ddj: false, kopfhoerer: false, handpanFx: false }, { ddj: true, kopfhoerer: true }, { ddj: false, kopfhoerer: true }]) {
  for (const stems of [0, 4]) {
    const w = neueWelt(Object.assign({ padListe: pads.padListe, padSeiten: pads.padSeiten }, cfg), true);
    w.werte["[Channel1],stem_count"] = stems; w.werte["[Channel2],stem_count"] = stems;
    for (let e = 0; e < 4; e++) {
      w.Z.ebeneMelden(); nimm(w); w.taste(5, true); nimm(w); w.taste(5, false); w.ebene();
      // jeder mögliche Inhalt auf jedem Regler
      if (!stems) { continue; }
      for (let i = 0; i < 40; i++) { [1, 2, 3, 4].forEach(r => { w.taste(20 + r, true); w.dreh(r, 1); w.taste(20 + r, false); }); w.Z.ebeneMelden(); nimm(w); }
    }
    w.taste(3, true); nimm(w); w.taste(5, true); nimm(w); w.taste(5, false); w.taste(3, false);
    while (w.Z.ansicht() !== "MISCHEN") { w.ebene(); }
    for (let i = 0; i < pads.padListe.length; i++) {        // jeder Pad-Name auf jeder Taste, auch mit Spur
      for (let k = 0; k < 24; k++) { w.Z.padBelegung[k] = pads.padListe[(i + k) % pads.padListe.length][0]; }
      if (i % 3 === 2) { w.Z.padBelegung[1] = w.Z.padText(w.Z.padBelegung[1], 3); }
      w.tippe(7); w.Z.ebeneMelden(); nimm(w); w.taste(5, true); nimm(w); w.taste(5, false);
    }
  }
}
process.stdout.write(JSON.stringify(aus));`);
"""


def kind():
    """Im Python mit tkinter, unter Xvfb: alle Meldungen zeichnen und die Texte ausmessen."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("hud", os.path.join(WURZEL, "dj", "dj-hud.py"))
    h = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(h)
    l = h.Leiste(test=True)
    fehler = []

    def messen(cv, b, hoehe, wo):
        texte = []
        for i in cv.find_all():
            if cv.type(i) == "text" and cv.itemcget(i, "state") != "hidden" and cv.itemcget(i, "text").strip():
                texte.append((cv.bbox(i), cv.itemcget(i, "text")))
        for n, (x, t) in enumerate(texte):
            if x[0] < -1 or x[2] > b + 1 or x[1] < -1 or x[3] > hoehe + 1:
                fehler.append(f"{wo}: ragt aus dem Bild: {t} {x}")
            for y, u in texte[n + 1:]:
                if min(x[2], y[2]) - max(x[0], y[0]) > 3 and min(x[3], y[3]) - max(x[1], y[1]) > 5:
                    fehler.append(f"{wo}: „{t}“ über „{u}“")
    zeilen = json.load(open(os.environ["ZS_HUD_TEXTE"], encoding="utf-8"))
    gesehen = set()
    for z in zeilen:
        if z in gesehen:
            continue
        gesehen.add(z)
        l.nachricht(z)
        messen(l.cv, l.W, h.HOEHE, z[:40])
    vorher = l.cv.find_all()
    l.nachricht("B|" + "|".join(zeilen[0].split("|")[1:]))
    vorher = l.cv.find_all()
    for k in range(50):
        l.nachricht(f"V|-|{k / 50:.2f}|{1 - k / 50:.2f}|0.50")
    if l.cv.find_all() != vorher:
        fehler.append("beim Drehen wurde die Leiste neu aufgebaut")
    k = l.balken_ids[1]
    x0, _, x1, _ = l.cv.coords(k["wert"])
    if not x1 > x0:
        fehler.append("Balken bewegt sich nicht")
    l.nachricht("W|⚠ Kein Ton? Deck A: Höhen, Mitten und Tiefen ganz unten · Deck B ist weggeblendet (Überblenden)  →  ☰ → „Kein Ton?“ stellt alles auf normal")
    messen(l.wcv, l.W, 26, "Warnung")
    for t in ("Übergang A → B · 8 Takte  ·  ⚠ Tempo weit auseinander (165 → 124 BPM) · Titel endet gleich – verkürzt · Tonarten beißen sich "
              "(8A → 3B)  ·  MIXER = zurück", "Filter A: aus", "Pads Seite 3/3 „Breaks“: Stille · Bass-Schnitt · Echo-Ausstieg · Aufbau · ALT: 4 weitere"):
        l.nachricht("T|" + t)
        messen(l.tcv, 440, 58, "Einblendung")
        if "…" in l.tcv.itemcget(l.tcv.find_all()[-1], "text"):
            fehler.append("Einblendung gekürzt: " + t)
    # Läuft eine Aufnahme, steht das links unten – auch nach 12 Stunden noch in seinem Feld
    l.nachricht("R|1")
    for alt_s in (0, 754, 12 * 3600):
        l.aufnahme = h.time.monotonic() - alt_s - 1
        l.zeichnen()
        messen(l.cv, l.W, h.HOEHE, "Aufnahme")
        if l.rec_id is None or "REC" not in l.cv.itemcget(l.rec_id, "text") or l.cv.bbox(l.rec_id)[2] > 100:
            fehler.append("Aufnahme-Anzeige fehlt oder ist zu breit")
    l.nachricht("R|0")
    if l.rec_id is not None:
        fehler.append("Aufnahme-Anzeige bleibt stehen")
    print(json.dumps({"fehler": fehler[:40], "zahl": len(gesehen)}, ensure_ascii=False))


if __name__ == "__main__":
    if "--kind" in sys.argv:
        kind()
        sys.exit(0)
    import lesbar
    if not lesbar.verfuegbar() or not shutil.which("node"):
        print("Hinweisleiste: übersprungen (Xvfb, tkinter oder node fehlt)")
        sys.exit(0)
    sys.path.insert(0, os.path.join(WURZEL, "dj"))
    import pads
    m = pads.fuer_mixxx()
    r = subprocess.run(["node", "-e", NODE, os.path.join(HIER, "mapping_test.js"), HIER, json.dumps(m)], capture_output=True, text=True, timeout=120)
    if r.returncode:
        print("FEHLER Texte aus dem Mapping:", r.stderr[-800:])
        sys.exit(1)
    import tempfile
    d = os.path.join(tempfile.mkdtemp(), "texte.json")
    open(d, "w", encoding="utf-8").write(r.stdout)
    r = subprocess.run(["xvfb-run", "-a", "-s", "-screen 0 800x480x24 -dpi 96", lesbar._python(), os.path.abspath(__file__), "--kind"],
                       capture_output=True, text=True, timeout=300, env=dict(os.environ, ZS_HUD_TEXTE=d))
    try:
        e = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        print("FEHLER", r.stdout[-500:], r.stderr[-1500:])
        sys.exit(1)
    for f in e["fehler"]:
        print("FEHLER " + f)
    print(f"Hinweisleiste: {e['zahl']} verschiedene Anzeigen geprüft –", "alles lesbar" if not e["fehler"] else f"{len(e['fehler'])} Fehler")
    sys.exit(1 if e["fehler"] else 0)
