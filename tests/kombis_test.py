#!/usr/bin/env python3
"""Prüft die Tasten-Kombinationen (dj/kombis.py): Auslösen, Warten, Freigeben, Drehregler, Speichern."""
import importlib.util
import json
import os
import sys
import tempfile

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["ZS_KOMBIS"] = os.path.join(tmp, "kombis.json")
spec = importlib.util.spec_from_file_location("kombis", os.path.join(HIER, "dj", "kombis.py"))
k = importlib.util.module_from_spec(spec)
spec.loader.exec_module(k)
fehler = 0


def pruef(text, ist, soll):
    global fehler
    ok = ist == soll
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"\n       ist:  {ist}\n       soll: {soll}"))
    fehler += 0 if ok else 1


K = [{"tasten": ["REC", "PLAY"], "aktion": "zwei"},
     {"tasten": ["REC", "F1", "PLAY"], "aktion": "drei"},
     {"tasten": ["ALT", "PAD"], "aktion": "altpad"},
     {"tasten": ["ZS3"], "aktion": "einzeln"},
     {"tasten": ["REC", "DREH1"], "aktion": "d_laut"},
     {"tasten": ["MIXER"], "aktion": "mixeinzeln"},
     {"tasten": ["MIXER", "UP"], "aktion": "mixhoch"}]
e = k.Erkenner("test", kombis=K)

pruef("normale Taste wirkt sofort", e.druck("PLAY", True, 0), [("taste", "PLAY", True)])
pruef("… und lässt normal los", e.druck("PLAY", False, 0.1), [("taste", "PLAY", False)])
pruef("Anfang einer Kombination wartet", e.druck("REC", True, 1), [])
pruef("zweite Taste löst aus", e.druck("PLAY", True, 1.1), [("aktion", "zwei", True)])
pruef("Loslassen der Auslöse-Taste", e.druck("PLAY", False, 1.2), [("aktion", "zwei", False)])
pruef("gehaltene Taste: kein Antippen danach", e.druck("REC", False, 1.3), [])

pruef("REC kurz angetippt = normales REC", (e.druck("REC", True, 2), e.druck("REC", False, 2.1)),
      ([], [("taste", "REC", True), ("taste", "REC", False)]))
e.druck("REC", True, 3)
pruef("REC gehalten → nach 0,45 s normal", e.tick(3.5), [("taste", "REC", True)])
pruef("… und danach REC + PLAY trotzdem", e.druck("PLAY", True, 3.7), [("benutzt", "REC"), ("aktion", "zwei", True)])
e.druck("PLAY", False, 3.8)
pruef("… REC los normal (Programm weiß: benutzt)", e.druck("REC", False, 3.9), [("taste", "REC", False)])

e.druck("REC", True, 5)
pruef("REC + F1 wartet auf die dritte", e.druck("F1", True, 5.05), [])
pruef("REC + F1 + PLAY", e.druck("PLAY", True, 5.1), [("aktion", "drei", True)])
for t in ("PLAY", "F1", "REC"):
    e.druck(t, False, 5.2)

e.druck("REC", True, 6)
pruef("REC + andere Taste ohne Kombination: REC zuerst", e.druck("DOWN", True, 6.1),
      [("taste", "REC", True), ("taste", "DOWN", True)])
e.druck("DOWN", False, 6.2)
e.druck("REC", False, 6.3)

pruef("ALT wirkt sofort", e.druck("ALT", True, 7), [("taste", "ALT", True)])
pruef("ALT + PAD", e.druck("PAD", True, 7.1), [("benutzt", "ALT"), ("aktion", "altpad", True)])
e.druck("PAD", False, 7.2)
e.druck("ALT", False, 7.3)

pruef("einzelne Taste umbelegt", e.druck("ZS3", True, 8), [("aktion", "einzeln", True)])
e.druck("ZS3", False, 8.1)

e.druck("REC", True, 9)
pruef("REC halten + Regler 1", e.drehen(1, 3), [("drehen", "d_laut", 3)])
pruef("… nochmal drehen", e.drehen(1, -1), [("drehen", "d_laut", -1)])
pruef("… REC los: nichts", e.druck("REC", False, 9.5), [])
pruef("Regler ohne Tasten normal", e.drehen(2, 1), [("regler", 2, 1)])
e.druck("REC", True, 10)
pruef("REC + Regler 2 (keine Kombination): REC frei, Regler normal", e.drehen(2, 1),
      [("taste", "REC", True), ("regler", 2, 1)])
e.druck("REC", False, 10.2)

pruef("MIXER (Einzel + Anfang) kurz = eigene Aktion", (e.druck("MIXER", True, 11), e.druck("MIXER", False, 11.1)),
      ([], [("aktion", "mixeinzeln", True), ("aktion", "mixeinzeln", False)]))
e.druck("MIXER", True, 12)
pruef("MIXER + ▲", e.druck("UP", True, 12.1), [("aktion", "mixhoch", True)])
e.druck("UP", False, 12.2)
e.druck("MIXER", False, 12.3)

pruef("STOP bleibt immer STOP", e.druck("STOP", True, 13), [("taste", "STOP", True)])
e.druck("STOP", False, 13.1)

leer = k.Erkenner("leer", kombis=[])
pruef("ohne Kombinationen alles wie immer", (leer.druck("REC", True, 0), leer.drehen(1, 2)),
      ([("taste", "REC", True)], [("regler", 1, 2)]))

# Prüfen und Speichern
pruef("BACK nicht erlaubt", k.gueltig({"tasten": ["BACK"], "aktion": "x"}) is not None, True)
pruef("ALT nicht als letzte", k.gueltig({"tasten": ["F1", "ALT"], "aktion": "x"}) is not None, True)
pruef("vier Tasten zu viel", k.gueltig({"tasten": ["F1", "F2", "F3", "F4"], "aktion": "x"}) is not None, True)
gesp, f = k.speichern("dj", [{"tasten": ["ALT", "PAD"], "aktion": "autodj"},
                             {"tasten": ["REC", "DREH1"], "aktion": "d_lautA"},
                             {"tasten": ["REC", "DREH2"], "aktion": "playA"},
                             {"tasten": ["PAD", "ALT"], "aktion": "panik"},
                             {"tasten": ["F1"], "aktion": "gibtsnicht"}])
pruef("Speichern: gültige bleiben", gesp, [{"tasten": ["ALT", "PAD"], "aktion": "autodj"},
                                          {"tasten": ["REC", "DREH1"], "aktion": "d_lautA"},
                                          {"tasten": ["PAD", "ALT"], "aktion": "panik"}][:2] + [])
pruef("Speichern: Fehler gemeldet", len(f), 3)
pruef("Datei geschrieben", json.load(open(os.environ["ZS_KOMBIS"]))["dj"], gesp)
pruef("DJ-Aktionen passen in MIDI (< 128)", len(k.dj_ids()) < 128, True)
pruef("Pad-Effekte im DJ-Katalog", any(i.startswith("pad:") for i in k.dj_ids()), True)
pruef("Kennungen eindeutig", len(set(k.dj_ids())), len(k.dj_ids()))

# Am Gerät lernen
L = k.Lerner()
for t, an in (("REC", 1), ("PLAY", 1), ("PLAY", 0), ("REC", 0)):
    L.druck(t, an)
pruef("Lernen: REC halten, PLAY drücken", L.fertig, ["REC", "PLAY"])
L = k.Lerner()
for t, an in (("F1", 1), ("ALT", 1), ("ALT", 0), ("F1", 0)):
    L.druck(t, an)
pruef("Lernen: ALT kommt immer nach vorn", L.fertig, ["ALT", "F1"])
L = k.Lerner(drehen=True)
L.druck("REC", 1)
L.regler(2)
pruef("Lernen: Taste halten + Regler 2", L.fertig, ["REC", "DREH2"])
L = k.Lerner(drehen=True)
L.druck("REC", 1)
L.druck("REC", 0)
pruef("Lernen: Regler-Funktion ohne Regler → Hinweis", (L.fertig, bool(L.fehler)), (None, True))
L = k.Lerner()
L.druck("ALT", 1)
L.druck("ALT", 0)
pruef("Lernen: ALT allein geht nicht", (L.fertig, bool(L.fehler)), (None, True))
L.druck("ZS3", 1)
L.druck("ZS3", 0)
pruef("Lernen: danach neuer Versuch klappt", L.fertig, ["ZS3"])
L = k.Lerner()
L.druck("BACK", 1)
pruef("Lernen: BACK wird nicht aufgenommen", L.reihe, [])
k.speichern("dj", [])
vorher, ersetzt = k.setzen("dj", "playA", ["REC", "PLAY"])
vorher, ersetzt = k.setzen("dj", "playB", ["REC", "PLAY"])
pruef("Setzen ersetzt die alte Belegung", (k.belegung("dj", "playA"), k.belegung("dj", "playB"), ersetzt),
      ([], [["REC", "PLAY"]], "playA"))
k.speichern("dj", vorher)
pruef("Rückgängig", k.belegung("dj", "playA"), [["REC", "PLAY"]])

# Halten: dieselben Tasten antippen = A, x Sekunden halten = B
H = [{"tasten": ["ALT", "TEMPO"], "aktion": "syncA"},
     {"tasten": ["ALT", "TEMPO"], "aktion": "syncB", "halten": 1.0},
     {"tasten": ["PAD"], "aktion": "lang_pad", "halten": 1.5},
     {"tasten": ["REC", "PLAY"], "aktion": "zwei"},
     {"tasten": ["REC", "PLAY"], "aktion": "zwei_lang", "halten": 2}]
h = k.Erkenner("halten", kombis=H)
h.druck("ALT", True, 0)
pruef("Halten: Taste wartet erst", h.druck("TEMPO", True, 0.1), [])
pruef("Halten: nach 0,45 s noch nichts", h.tick(0.6), [])
pruef("Halten: kurz losgelassen = Antipp-Aktion", h.druck("TEMPO", False, 0.7),
      [("benutzt", "ALT"), ("aktion", "syncA", True), ("aktion", "syncA", False)])
h.druck("TEMPO", True, 1.0)
pruef("Halten: kurz vor der Zeit nichts", h.tick(1.95), [])
pruef("Halten: nach 1 s die Halte-Aktion", h.tick(2.0), [("aktion", "syncB", True)])
pruef("Halten: danach loslassen", h.druck("TEMPO", False, 2.5), [("aktion", "syncB", False)])
h.druck("ALT", False, 2.6)
h.druck("PAD", True, 3)
pruef("Halten einzeln: kurz = normale Taste", h.druck("PAD", False, 3.2), [("taste", "PAD", True), ("taste", "PAD", False)])
h.druck("PAD", True, 4)
pruef("Halten einzeln: 1,5 s", (h.tick(4.6), h.tick(5.5)), ([], [("aktion", "lang_pad", True)]))
h.druck("PAD", False, 5.6)
h.druck("REC", True, 6)
h.druck("PLAY", True, 6.1)
pruef("Halten: REC wartet mit, solange PLAY entscheidet", h.tick(6.7), [])
pruef("Halten: REC + PLAY 2 s", h.tick(8.1), [("aktion", "zwei_lang", True)])
pruef("… beide los ohne Nachklang", (h.druck("PLAY", False, 8.2), h.druck("REC", False, 8.3)), ([("aktion", "zwei_lang", False)], []))
h.druck("REC", True, 9)
h.druck("PLAY", True, 9.1)
pruef("Halten: REC + PLAY kurz = normale Kombination", (h.druck("PLAY", False, 9.3), h.druck("REC", False, 9.4)),
      ([("aktion", "zwei", True), ("aktion", "zwei", False)], []))
pruef("Haltezeit zu lang abgelehnt", k.gueltig({"tasten": ["PAD"], "aktion": "x", "halten": 9}) is not None, True)
pruef("Halten mit Drehregler abgelehnt", k.gueltig({"tasten": ["REC", "DREH1"], "aktion": "x", "halten": 1}) is not None, True)
gesp, f = k.speichern("dj", [{"tasten": ["ALT", "TEMPO"], "aktion": "syncA"},
                             {"tasten": ["ALT", "TEMPO"], "aktion": "syncB", "halten": 1.5}])
pruef("Speichern: antippen und halten auf denselben Tasten", (gesp, f),
      ([{"tasten": ["ALT", "TEMPO"], "aktion": "syncA"}, {"tasten": ["ALT", "TEMPO"], "aktion": "syncB", "halten": 1.5}], []))
pruef("Text mit Haltezeit", k.belegung_text("dj", "syncB"), "ALT + METRONOM 1,5 s halten")
k.setzen("dj", "playA", ["ALT", "TEMPO"])
pruef("Setzen am Gerät ersetzt nur die Antipp-Belegung", [e["aktion"] for e in k.laden("dj")], ["syncB", "playA"])
_, f = k.speichern("tekk", [{"tasten": ["PAD"], "aktion": "x", "halten": 1}])
pruef("Programme ohne Halten lehnen es ab", len(f), 1)
k.speichern("dj", [])

# Zufall: beliebige Kombinationen, wild gedrückt – jedes Drücken bekommt genau ein Loslassen, nichts bleibt hängen
import random
import collections
for seed in range(150):
    R = random.Random(seed)
    tasten = [t for t in k.TASTEN]
    kombis = []
    for _ in range(R.randint(0, 12)):
        n = R.randint(1, 3)
        t = R.sample(tasten, n)
        if R.random() < 0.3:
            t = t[:2] + ["DREH%d" % R.randint(1, 4)]
            t = t[:max(1, len(t) - 1)] + [t[-1]] if t[-1].startswith("DREH") else t
        e = {"tasten": t, "aktion": "a%d" % len(kombis)}
        if R.random() < 0.3 and not t[-1].startswith("DREH"):
            e["halten"] = R.choice([0.5, 1.0, 2.0])
        if k.gueltig(e) is None:
            kombis.append(e)
    erk = k.Erkenner("x", kombis=kombis)
    gedrueckt, jetzt = set(), 0.0
    offen_t, offen_a = collections.Counter(), collections.Counter()
    def ausgleich(ev):
        global fehler
        for e in ev:
            if e[0] == "taste":
                if e[2]: offen_t[e[1]] += 1
                else:
                    if offen_t[e[1]] <= 0:
                        fehler += 1; print("seed", seed, "los ohne druck", e, kombis); return
                    offen_t[e[1]] -= 1
            elif e[0] == "aktion":
                if e[2]: offen_a[e[1]] += 1
                else:
                    if offen_a[e[1]] <= 0:
                        fehler += 1; print("seed", seed, "aktion aus ohne an", e); return
                    offen_a[e[1]] -= 1
    for schritt in range(300):
        jetzt += R.choice([0.01, 0.05, 0.2, 0.5, 1.0])
        r = R.random()
        if r < 0.45:
            t = R.choice(tasten + ["BACK", "STOP"])
            if t in gedrueckt: gedrueckt.discard(t); ausgleich(erk.druck(t, False, jetzt))
            else: gedrueckt.add(t); ausgleich(erk.druck(t, True, jetzt))
        elif r < 0.6 and gedrueckt:
            t = R.choice(sorted(gedrueckt)); gedrueckt.discard(t); ausgleich(erk.druck(t, False, jetzt))
        elif r < 0.75:
            ausgleich(erk.drehen(R.randint(1, 4), R.choice([-2, 1, 3]), jetzt))
        else:
            ausgleich(erk.tick(jetzt))
    for t in sorted(gedrueckt): ausgleich(erk.druck(t, False, jetzt + 5))
    ausgleich(erk.tick(jetzt + 10))
    if erk.gehalten:
        fehler += 1; print("seed", seed, "bleibt gehalten:", [g.name for g in erk.gehalten])
    if any(v for v in offen_t.values()) or any(v for v in offen_a.values()):
        fehler += 1; print("seed", seed, "unausgeglichen", dict(+offen_t), dict(+offen_a), kombis); 
    if fehler > 5: break
print(("ok   " if not fehler else "FEHLER ") + "Zufall: nichts hängt, alles ausgeglichen")

print("Kombi-Test: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
