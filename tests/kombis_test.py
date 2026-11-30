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

print("Kombi-Test: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
