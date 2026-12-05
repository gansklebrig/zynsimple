"""Klangteppich: Sortiment, Würfel, Gesten, Morph-Lenker, Zustand – und der Klangkern ohne JACK (Probe-Fassung).

Aufruf: python3 tests/klangteppich_test.py   → Rückgabe 1 bei Fehlern"""
import os
import random
import shutil
import subprocess
import sys
import tempfile

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
sys.path[:0] = [REPO, os.path.join(HIER, "stub"), os.path.join(REPO, "dj")]
T = tempfile.mkdtemp()
os.environ.update(ZS_KLANG_DATEI=os.path.join(T, "klangteppich.json"), ZS_KLANG_KEIN_KERN="1",
                  ZS_KLANG_KERN_ORDNER=os.path.join(T, "kern"), ZS_KLANG_SOCK=os.path.join(T, "k.sock"),
                  ZS_KLANG_ANTWORT=os.path.join(T, "a.sock"), ZS_AUFTRITT=os.path.join(T, "auftritt"))

from zynsimple import klang_katalog as K  # noqa: E402
from zynsimple import klangteppich as KT  # noqa: E402

FEHLER = []


def pruefe(ok, text):
    print(("✓ " if ok else "✗ ") + text)
    if not ok:
        FEHLER.append(text)


# ---------------------------------------------------------------- Sortiment
f = K.pruefen()
pruefe(not f, f"Sortiment vollständig ({len(K.RICHTUNGEN)} Richtungen) {f[:3]}")
pruefe(len(K.RICHTUNGEN) == 8 and all(len(r["eintraege"]) == 8 for r in K.RICHTUNGEN), "8 Richtungen × 8 Einträge")
namen = [e["name"] for r in K.RICHTUNGEN for e in r["eintraege"]]
pruefe(len(namen) == len(set(namen)), "Namen eindeutig")
fehlt = [n for n in namen if n not in K.LAUT]
pruefe(not fehlt, f"jeder Eintrag hat einen gemessenen Lautstärke-Ausgleich (fehlt: {fehlt[:4]}) – klang/lautheit_messen.py")
pruefe(all(k in K.KLANG_LAUT for k in K.KLANG), "jeder Grundklang hat einen Ausgleich")
arten = {e["art"] for r in K.RICHTUNGEN for e in r["eintraege"]}
pruefe(arten == {"instrument", "vibe", "geraeusch"}, f"Instrumente, Vibes und Geräusche dabei ({arten})")


def blau(rgb):
    import colorsys
    h, l_, s = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    return s > 0.2 and 170 <= h * 360 <= 260          # Türkis bis Blau – Violett (ab ~270°) ist erlaubt


pruefe(not any(blau([int(r["farbe"][i:i + 2], 16) for i in (1, 3, 5)]) or blau(r["led"]) for r in K.RICHTUNGEN),
       "keine blaue Richtungsfarbe (Bild und Tasten)")
b = K.befehle(K.eintrag(1, 4), 2, 0.8)
pruefe(len(b) == 4 and all(x.startswith("L 2 ") and len(x.split()) == 3 + 25 for x in b[:3]) and b[3].startswith("A 2 "),
       "Befehle: drei Schichten mit je 25 Werten und die Atmosphäre")
pruefe(K.fx_befehl({"fx": {"hall": 0.5}}, 2.0).startswith("F 1 "), "Hall-Regler wirkt auf den Hall-Befehl")
for i in range(40):
    v = K.wuerfeln(i / 40, random.Random(i), random.choice([None, "erde", "glanz"]))
    ok = 1 <= len(v["schichten"]) <= 3 and v["name"] and all(s.get("typ") in K.TYP for s in v["schichten"])
    if not ok:
        break
pruefe(ok, "Würfel: 40 Vibes, alle gültig und benannt")
pruefe(K.wuerfeln(0.5, random.Random(7))["name"] == K.wuerfeln(0.5, random.Random(7))["name"], "Würfel mit gleichem Zufall gleich")
pruefe(0.25 <= K.lautheit(K.wuerfeln(0.5, random.Random(3))) <= 3.0, "Lautstärke-Ausgleich für Gewürfeltes")

# ---------------------------------------------------------------- Gesten
g = KT.Gesten(1.5)
g.setzen({"naechster": {"typ": "halten", "noten": [50]}, "wuerfeln": {"typ": "doppelt", "noten": [62]},
          "richtung": {"typ": "dreifach", "noten": [62]}, "stumm": {"typ": "zusammen", "noten": [50, 69]}}, 1.5)
t = 100.0
# normales Spiel: kurze Töne – nichts löst aus
aus = []
for k in range(12):
    aus += g.an(50 + (k % 3) * 5, t)
    t += 0.12
    aus += g.aus(50 + (k % 3) * 5, t)
    t += 0.5
    aus += g.tick(t)
pruefe(not aus, f"normales Spielen löst nichts aus ({aus})")
pruefe(abs(g.halte_schwelle() - 1.5) < 0.01, f"Halte-Schwelle bleibt 1,5 s bei kurzen Tönen ({g.halte_schwelle():.2f})")
aus = g.an(50, t)
aus += g.tick(t + 1.0)
pruefe(not aus, "nach 1 s gehalten: noch nichts")
aus += g.tick(t + 1.6)
pruefe(aus == ["naechster"], f"Halten 1,6 s → nächster Klang ({aus})")
aus = g.tick(t + 3.0) + g.aus(50, t + 3.2)
pruefe(not aus, "Halten löst nur einmal aus")
t += 10
aus = g.an(62, t) + g.aus(62, t + 0.05) + g.an(62, t + 0.3) + g.aus(62, t + 0.35)
pruefe(not aus, "2× getippt: wartet noch, ob ein dritter Tipp kommt")
aus = g.tick(t + 0.9)
pruefe(aus == ["wuerfeln"], f"2× getippt → würfeln ({aus})")
t += 10
aus = []
for k in range(3):
    aus += g.an(62, t + k * 0.3) + g.aus(62, t + k * 0.3 + 0.05)
aus += g.tick(t + 2)
pruefe(aus == ["richtung"], f"3× getippt → nächste Richtung, nicht zusätzlich 2× ({aus})")
t += 10
aus = g.an(69, t) + g.an(50, t + 0.03)
pruefe(aus == ["stumm"], f"zwei Töne zusammen → an/aus ({aus})")
g.aus(69, t + 0.1)
g.aus(50, t + 0.1)
aus = g.an(69, t + 5) + g.an(50, t + 5.3)
pruefe(not aus, "zwei Töne nacheinander sind nicht „zusammen“")
# Handpan, die das Loslassen erst spät meldet: Schwelle wächst mit
g2 = KT.Gesten(1.5)
g2.setzen({"naechster": {"typ": "halten", "noten": [50]}}, 1.5)
t = 0.0
for k in range(10):
    g2.an(57, t)
    g2.aus(57, t + 1.2)
    t += 2
pruefe(g2.halte_schwelle() > 2.0, f"lange Ton-Meldungen → Halten braucht länger ({g2.halte_schwelle():.1f} s)")
# … und eine, die es nie meldet
g3 = KT.Gesten(1.5)
for k in range(12):
    g3.an(60, k * 30.0)
    g3.tick(k * 30.0 + 29.0)
pruefe(g3.kein_loslassen(), "Handpan ohne Loslass-Meldung wird erkannt")
# Lernen
for vorspiel, erwartet in [([("an", 64, 0), ("tick", 0, 1.7)], {"typ": "halten", "noten": [64]}),
                           ([("an", 64, 0), ("aus", 64, .05), ("an", 64, .3), ("aus", 64, .35)], {"typ": "doppelt", "noten": [64]}),
                           ([("an", 64, 0), ("aus", 64, .05), ("an", 64, .3), ("aus", 64, .35), ("an", 64, .6)],
                            {"typ": "dreifach", "noten": [64]}),
                           ([("an", 69, 0), ("an", 57, .04)], {"typ": "zusammen", "noten": [57, 69]})]:
    g4 = KT.Gesten(1.5)
    g4.lernen_start(0.0)
    for art, n, tt in vorspiel:
        if art == "an":
            g4.an(n, tt)
        elif art == "aus":
            g4.aus(n, tt)
        g4.tick(tt)
    for k in range(40):
        if g4.gelernt is not None:
            break
        g4.tick(1.0 + k * 0.1)
    pruefe(g4.gelernt == erwartet, f"Anlernen: {erwartet['typ']} erkannt ({g4.gelernt})")
g5 = KT.Gesten(1.5)
g5.lernen_start(0.0)
g5.an(60, 0.1)
g5.aus(60, 0.2)
for k in range(40):
    g5.tick(0.3 + k * 0.1)
pruefe(bool((g5.gelernt or {}).get("fehler")), "Anlernen: ein einzelner kurzer Ton ist keine Geste (mit Erklärung)")

# ---------------------------------------------------------------- Morph
m = KT.MorphLenker((0.5, 0.5))
for k in range(10):
    m.note(1.0, 120 if k % 2 else 110, k * 0.3)
for k in range(60):
    m.schritt(0.05, "lenken", 1.0, 0.3, 3 + k * 0.05)
pruefe(m.pos[1] > 0.8, f"hohe Töne ziehen nach oben ({m.pos[1]:.2f})")
for k in range(10):
    m.note(0.0, 30, 10 + k * 0.3)
for k in range(80):
    m.schritt(0.05, "lenken", 1.0, 0.3, 13 + k * 0.05)
pruefe(m.pos[1] < 0.25 and m.pos[0] < 0.4, f"tiefe, leise Töne ziehen nach unten links ({m.pos[0]:.2f}, {m.pos[1]:.2f})")
fest = list(m.pos)
m.note(1.0, 127, 20)
m.schritt(1.0, "fest", 1.0, 0.3, 21)
pruefe(m.pos == fest, "„Fest“ bewegt sich nicht von selbst")
w = KT.morph_gewichte(0.3, 0.8)
pruefe(abs(sum(x * x for x in w) - 1.0) < 1e-6 and w[0] == max(w), "Morph-Gewichte: gleich laut, oben links am stärksten")

# ---------------------------------------------------------------- Zustand


class Bruecke:
    geraete = None
    cm = None


kl = KT.Klangteppich(Bruecke(), {})
kl.waehlen(3, 1)
pruefe(kl.aktuell()["name"] == "Klangschale" and kl.st["aktiv"], "Auswahl spielt (Klangschale) und schaltet ein")
kl.naechster(1)
pruefe(kl.aktuell()["name"] == "Didgeridoo-Bordun", "nächster Klang in der Richtung")
kl.richtung_weiter(1)
pruefe(kl.st["richtung"] == 4 and kl.aktuell()["name"] == "Flöte", "nächste Richtung spielt ihren ersten Klang")
n1 = kl.wuerfeln()
n2 = kl.wuerfeln()
pruefe(kl.wuerfel_zurueck() == n1, "Würfel: zurück zum vorigen")
kl.merken_eigen()
pruefe(len(kl.st["eigene"]) == 1 and kl.richtungen()[-1]["key"] == "eigene", "Merken legt „Eigene“ an")
kl.ecke_setzen(2, kl.aktuell())
kl.morph_um(True)
pruefe(kl.st["quelle"] == "morph" and kl.ecke(2)["name"] == n1, "Morph: Ecke mit dem jetzigen Klang belegt")
for n in (50, 57, 58, 60, 62, 64, 65, 67, 69):
    kl.st["noten"][str(n)] = 5
kl._gesten_stellen()
pruefe(kl.gesten.gesten.get("naechster", {}).get("noten") == [50] and kl.gesten.gesten.get("wuerfeln", {}).get("noten") == [69],
       "„tiefster/höchster Ton“ wird aus den gespielten Tönen aufgelöst (Ding D3, A4)")
pruefe(abs(kl._rang(50)) < 1e-6 and abs(kl._rang(69) - 1) < 1e-6 and 0.4 < kl._rang(62) < 0.6, "Rang der Töne für das Morph-Feld")
kl.q.clear()
kl.midi("DIN-5 MIDI-IN", 0, 0x90, 60, 100)
kl.midi("Arturia KeyStep", 0, 0x90, 61, 100)
pruefe([x[1] for x in kl.q] == [60], "ohne angelernte Handpan zählt nur die DIN-Buchse")
kl.settings = {"handpan_geraet": "Neotone", "handpan_kanal": 2}
kl.q.clear()
kl.midi("Neotone", 2, 0x90, 62, 90)
kl.midi("Neotone", 3, 0x90, 63, 90)
kl.midi("DIN-5 MIDI-IN", 2, 0x90, 64, 90)
kl.midi("Neotone", 2, 0x80, 62, 0)
pruefe([(x[0], x[1]) for x in kl.q] == [("an", 62), ("aus", 62)], "angelernte Handpan: nur ihr Gerät und ihr Kanal")
kl.q.clear()
kl.settings = {}
kl._speichern()
kl2 = KT.Klangteppich(Bruecke(), {})
pruefe(kl2.st["quelle"] == "morph" and len(kl2.st["eigene"]) == 1 and kl2.ecke(2)["name"] == n1, "Zustand übersteht den Neustart")
kl.eigen_loeschen(0)
import time  # noqa: E402
for _ in range(50):
    if os.path.isdir(os.path.join(T, "papierkorb")):
        break
    time.sleep(0.05)
pruefe(not kl.st["eigene"] and any(x.startswith("klangteppich-") for x in os.listdir(os.path.join(T, "papierkorb"))),
       "Eigenes löschen legt es in den Papierkorb")
kl.stoppen()
kl2.stoppen()

# ---------------------------------------------------------------- Klangkern ohne JACK
if shutil.which("gcc"):
    probe = os.path.join(T, "klangkern-probe")
    r = subprocess.run(["gcc", "-O2", "-Wall", "-Wextra", "-Werror", "-DOHNE_JACK", "-o", probe,
                        os.path.join(REPO, "zynsimple", "klang", "klangkern.c"), "-lm"], capture_output=True, text=True)
    pruefe(r.returncode == 0, "Klangkern übersetzt ohne Warnungen " + r.stderr[-300:])
    if r.returncode == 0:
        sys.path.insert(0, os.path.join(REPO, "zynsimple", "klang"))
        import lautheit_messen as LM
        rnd = random.Random(5)
        proben = [K.eintrag(r_, rnd.randrange(8)) for r_ in range(8)] + [K.wuerfeln(0.9, random.Random(k)) for k in range(4)]
        schlecht = []
        for v in proben:
            mm = LM.messen(probe, v, K.lautheit(v))
            if mm["NAN"] or mm["SPITZE"] > 1.0 or mm["RMS"] < 0.002 or mm["ANTEIL"] > 0.5:
                schlecht.append((v["name"], mm))
        pruefe(not schlecht, f"12 Klänge gerechnet: hörbar, ohne NaN, nie übersteuert, Rechenzeit ok {schlecht[:2]}")
else:
    print("(gcc fehlt – Klangkern-Probe übersprungen)")

print("Fehler:", len(FEHLER))
sys.exit(1 if FEHLER else 0)
