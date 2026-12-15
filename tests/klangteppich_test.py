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
from zynsimple import klang_bearbeiten as KB  # noqa: E402
for _ in range(50):
    if os.path.isdir(os.path.join(T, "papierkorb")) and os.listdir(os.path.join(T, "papierkorb")):
        break
    time.sleep(0.05)
pruefe(not kl.st["eigene"] and any(x.startswith("klangteppich-") for x in os.listdir(os.path.join(T, "papierkorb"))),
       "Eigenes löschen legt es in den Papierkorb")
# Töne ausnehmen + Klang live bearbeiten
gesendet = []
kl._senden = lambda b_: (gesendet.append(b_), True)[1]
pruefe(kl.note_ausnehmen(57) and 57 in kl.st["aus_noten"] and any(b_.startswith("E ") and b_.split()[4] != "0" for b_ in gesendet),
       "Ton ausnehmen: gemerkt und als Maske an den Kern (E)")
pruefe(not kl.note_ausnehmen(57) and 57 not in kl.st["aus_noten"], "nochmal antippen = wieder an")
pruefe(set(kl.gelernte_noten()) >= {50, 57, 69}, "gelernte Töne für die Töne-Seite")
# Rhythmus
del gesendet[:]
pruefe(kl.muster_waehlen(1) == "2 mit · 1 nicht" and "Y 3 2 2 0 0.00" in gesendet, "Rhythmus wählen schickt das Muster (Y)")
pruefe(kl.muster_schritt_tippen(1) == "●·–" and kl.regler_text("muster_nr") == "Eigener Rhythmus",
       "Schritt antippen: Pause → … wird zum eigenen Rhythmus")
pruefe(kl.muster_laenge(1) == "●·––" and kl.muster_laenge(-1) == "●·–", "Rhythmus länger/kürzer")
for _ in range(20):
    kl.muster_laenge(1)
pruefe(len(kl.st["muster"]) == 16, "höchstens 16 Schritte")
kl.regler("atem", 1)
kl.regler("tupfer", 1)
kl.regler("nur_neue", 1)
pruefe("P 0.10 1 0.05" in gesendet and any(x.startswith("C 2 12 0 18") for x in gesendet[-3:]) and kl.regler_text("nur_neue") == "an" and kl.regler_text("tupfer") == "0,05 s",
       f"Atempause, nur neue Töne, Tupfer gehen an den Kern (P) {gesendet[-1]}")
# Getippter Takt (ALT + METRONOM): ohne MIDI-Clock läuft der Teppich im getippten Tempo
del gesendet[:]
pruefe(kl.takt_quelle() == (None, 0.0), "ohne Clock und ohne Tippen: kein Takt")
kl.takt_tippen(96.0)
pruefe("I 96.0 1" in gesendet and kl.takt_quelle() == ("getippt", 96.0), f"Tippen schickt Tempo + „hier ist die Eins“ {gesendet}")
kl.b.geraete = type("G", (), {"stat": {"TR-8S": {"takt": time.time(), "bpm": 122.0}}})()
pruefe(kl.takt_quelle() == ("TR-8S", 122.0), "MIDI-Clock hat Vorrang vor dem Getippten")
kl.b.geraete = None
del gesendet[:]
kl._ausduennen_senden()
pruefe("I 96.0 0" in gesendet, "das getippte Tempo wird dem Kern regelmäßig neu gesagt (ohne die Eins zu verschieben)")
kl.takt_tippen(0)
pruefe(kl.takt_quelle() == (None, 0.0), "Tempo 0 = getippter Takt aus")
# Tempo aus der Handpan (15.12.): Raster bis 16 Takte, Kern meldet das erkannte Tempo in STAT
pruefe([n for n, _ in KT.RASTER[5:]] == ["1 Takt", "2 Takte", "3 Takte", "4 Takte", "8 Takte", "16 Takte"]
       and [t for _, t in KT.RASTER[5:]] == [96, 192, 288, 384, 768, 1536]
       and KT.EINSTELLUNGEN["raster"]["max"] == len(KT.RASTER) - 1, "Raster: 1, 2, 3, 4, 8 und 16 Takte wählbar")
del gesendet[:]
for _ in range(12):
    kl.regler("raster", 1)
pruefe(kl.regler_text("raster") == "16 Takte" and any(x.startswith("C 2 1536 ") for x in gesendet),
       f"Raster ganz aufgedreht = 16 Takte, Kern bekommt 1536 Ticks {gesendet[-2:]}")
kl.regler("takt_auto", -1)
pruefe(any(x.startswith("C 1 1536 ") for x in gesendet[-3:]) and kl.regler_text("takt_auto") == "aus",
       "Tempo aus der Handpan aus: Kern bekommt „Im Takt“ ohne Erkennung (C 1)")
kl.regler("takt_auto", 1)
kl.regler_grundwert("raster")


class _Antwort:
    def __init__(self, zeilen):
        self.z = list(zeilen)

    def recv(self, n):
        if not self.z:
            raise BlockingIOError
        return self.z.pop(0).encode()


_alt_antwort = kl._antwort
kl._antwort = _Antwort(["STAT 12.0 3 0.100 0.100 40 0 98.5 0.44"])
kl._antwort_lesen()
pruefe(kl.handpan_bpm() == 98.5 and kl.takt_quelle() == ("Handpan", 98.5), f"STAT mit Tempo: Takt kommt von der Handpan {kl.takt_quelle()}")
kl.takt_tippen(80.0)
pruefe(kl.takt_quelle() == ("Handpan", 98.5), "erkanntes Handpan-Tempo geht vor dem Getippten (der Kern führt es nach)")
kl.b.geraete = type("G", (), {"stat": {"TR-8S": {"takt": time.time(), "bpm": 122.0}}})()
pruefe(kl.takt_quelle() == ("TR-8S", 122.0), "MIDI-Clock geht auch vor dem Handpan-Tempo")
kl.b.geraete = None
kl.takt_tippen(0)
kl._antwort = _Antwort(["STAT 12.0 3 0.100 0.100 40 0"])
kl._antwort_lesen()
pruefe(kl.handpan_bpm() == 0.0 and kl.takt_quelle() == (None, 0.0), "alte STAT-Zeile (ohne Tempo) geht weiter")
kl._antwort = _alt_antwort
pruefe(KT.muster_text("x●?") == "●?" and KT.muster_text("") == "●", "kaputtes Muster wird bereinigt")
kl.regler_grundwert("muster_nr")
pruefe(kl.st["muster"] == "●" and kl.regler_text("muster_nr") == "Jeder Ton", "Regler drücken = zurück auf „Jeder Ton“")
for k_ in ("atem", "tupfer", "nur_neue"):
    kl.regler_grundwert(k_)
pruefe("rhythmus" in KT.SEITEN and all("rhythmus" in sum((x[2] for x in KT.reiter(a_)), []) for a_ in "abc"),
       "Seite „Rhythmus“ in allen drei Aufbauten erreichbar")
kl.morph_um(False)
kl.waehlen(3, 1)
n_ = kl.bearb_start("auswahl")
pruefe(n_ == "Klangschale" and kl.st["seite"] == "bearbeiten" and not kl.st["aktuell"].get("ref"),
       "1 s halten → Bearbeiten: feste Kopie, Original gemerkt")
del gesendet[:]
v0 = KB.wert(kl.st["aktuell"], "s0", "pegel")
kl.bearb_drehen("pegel", 1)
pruefe(KB.wert(kl.st["aktuell"], "s0", "pegel") > v0 and any(b_.startswith("L ") for b_ in gesendet), "Wert drehen klingt sofort (L)")
del gesendet[:]
kl.bearb_ziel("raum")
kl.regler(kl.regler_belegung("bearbeiten")[0], 1)
pruefe(any(b_.startswith("F ") for b_ in gesendet) and kl.regler_belegung("bearbeiten")[0] == "b:hall", "Raum: Regler 1 = Hall, sendet F")
kl.bearb_ziel("atmo")
KB.setzen(kl.st["aktuell"], "atmo", "typ", 0)
kl.st["aktuell"]["atmo"]["pegel"] = 0.0
kl.bearb_drehen("typ", 1)
pruefe(kl.st["aktuell"]["atmo"]["typ"] != "aus" and kl.st["aktuell"]["atmo"]["pegel"] > 0, "Geräusch wählen macht es hörbar")
kl.regler_grundwert("b:typ")
pruefe(KB.wert(kl.st["aktuell"], "atmo", "typ") == KB.wert(kl.bearb()["original"], "atmo", "typ"), "Regler drücken = wie im Original")
kl.bearb_ziel("s2")
kl.bearb_drehen("pegel", 1)
pruefe(len(kl.st["aktuell"]["schichten"]) == 3, "leere dritte Schicht lässt sich anlegen")
pruefe(kl.bearb_original() == "Klangschale" and KB.wert(kl.st["aktuell"], "s0", "pegel") == v0, "↶ Original holt alles zurück")
kl.bearb_drehen("okt", 1, ziel="s0")
kl.bearb_speichern()
kl.bearb_speichern()
pruefe(sum(1 for e in kl.st["eigene"] if e["name"] == "Klangschale") == 1, "Speichern legt ihn unter Eigene ab (gleicher Name ersetzt)")
kl.bearb_ende()
pruefe(kl.st["seite"] == "auswahl", "Fertig = zurück zur Auswahl")
for z_ in KB.ZIELE:
    for k_ in KB.schluessel(z_):
        for d_ in (1, -1) * 30:
            KB.drehen(kl.st["aktuell"], z_, k_, d_)
        t_ = KB.text(kl.st["aktuell"], z_, k_)
        pruefe(0.0 <= KB.anteil(kl.st["aktuell"], z_, k_) <= 1.0 and t_, f"{z_}/{k_}: in Grenzen ({t_})") if k_ == "pegel" else None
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
        # Ausdünnen (D = jeder x-te Ton, G = nur ab Anschlag) wirkt auf Handpan-Töne (H), wie vom MIDI-Eingang
        import numpy as _np

        def _energie(d, g, vel=100, aus=(), extra=(), noten=None):
            v_ = dict(proben[1])
            v_["atmo"] = None                          # nur die Schichten, die auf Töne reagieren
            m_ = [0] * 8
            for n_ in aus:
                m_[n_ // 16] |= 1 << (n_ % 16)
            bef = ["0 V 0.5", "0 W 1 0 0 0 0.02"] + ["0 " + b_ for b_ in K.befehle(v_, 0, 1.0, {})] + [f"0 D {d}", f"0 G {g}"]
            bef += ["0 E " + " ".join(str(x) for x in m_)]
            bef += ["0 " + x for x in extra]
            bef += noten or [f"{0.3 + i * 0.35:.2f} H {57 + (i % 5) * 2} {vel}" for i in range(12)]
            bp_ = os.path.join(T, "d.txt")
            with open(bp_, "w") as f:
                f.write("\n".join(bef) + "\n")
            wav_ = os.path.join(T, "d.wav")
            subprocess.run([probe, "--probe", bp_, wav_, "5"], capture_output=True)
            a_ = _np.fromfile(wav_, dtype="<i2", offset=44).astype(_np.float32)
            return float(_np.sum(a_ ** 2))
        e1, e4, eg = _energie(1, 0), _energie(4, 0), _energie(1, 110)
        print(f"  (Energie: alle {e1:.3g} · jeder 4. {e4:.3g} · ab 110 {eg:.3g})")
        pruefe(e1 > 0 and e4 < 0.5 * e1, f"Jeder 4. Ton: deutlich weniger Teppich ({e4 / max(e1, 1):.2f} der Energie)")
        pruefe(eg < 0.05 * e1, f"Nur ab Anschlag 110: Anschläge mit 100 spielen nichts an ({eg / max(e1, 1):.3f})")
        ea, eh = _energie(1, 0, aus=(57, 59, 61, 63, 65)), _energie(1, 0, aus=(57, 59))
        pruefe(ea < 0.05 * e1 and 0.3 * e1 < eh < 0.85 * e1,
               f"Töne ausnehmen: alle aus = still ({ea / max(e1, 1):.3f}), zwei von fünf aus = weniger ({eh / max(e1, 1):.2f})")
        # Rhythmus (Y), Atempause / nur neue Töne / Tupfer (P)
        def _m(z, leb=0.0):
            return KT.muster_befehl(z, leb)
        e_2von3, e_1von2 = _energie(1, 0, extra=[_m("●●–")]), _energie(1, 0, extra=[_m("●–")])
        e_leise = _energie(1, 0, extra=[_m("●···")])
        print(f"  (Energie: ●●– {e_2von3 / e1:.2f} · ●– {e_1von2 / e1:.2f} · ●··· {e_leise / e1:.2f})")
        pruefe(0.45 * e1 < e_2von3 < 0.9 * e1, f"Rhythmus „2 mit · 1 nicht“: etwa zwei Drittel ({e_2von3 / e1:.2f})")
        pruefe(0.25 * e1 < e_1von2 < 0.7 * e1 and e_1von2 < e_2von3, f"Rhythmus „1 mit · 1 nicht“: etwa die Hälfte ({e_1von2 / e1:.2f})")
        pruefe(0.1 * e1 < e_leise < 0.75 * e1, f"„Betont auf 1“: alle klingen, die übrigen leise ({e_leise / e1:.2f})")
        e_pause = _energie(1, 0, extra=[_m("––––")])
        e_leb = _energie(1, 0, extra=[_m("––––", 1.0)])
        pruefe(e_pause < 0.02 * e1 and e_leb > 3 * e_pause + 1, f"Nur Pausen = still, mit „Lebendig“ kommen leise Töne dazu "
               f"({e_pause / e1:.3f} → {e_leb / e1:.3f})")
        # Nach 2,5 s ohne Anschlag beginnt das Muster vorn: ●– mit zwei Tönen weit auseinander → beide klingen
        weit = ["0.3 H 60 100", "3.2 H 62 100"]
        e_weit_m, e_weit = _energie(1, 0, extra=[_m("●–")], noten=weit), _energie(1, 0, noten=weit)
        pruefe(e_weit_m > 0.8 * e_weit, f"Nach einer Spielpause beginnt der Rhythmus wieder bei Schritt 1 ({e_weit_m / e_weit:.2f})")
        e_atem = _energie(1, 0, extra=["P 1.0 0 0"])
        pruefe(0.15 * e1 < e_atem < 0.6 * e1, f"Atempause 1 s: bei Tönen alle 0,35 s nur jeder dritte ({e_atem / e1:.2f})")
        gleich = [f"{0.3 + i * 0.35:.2f} H 60 100" for i in range(12)]
        e_gleich, e_neu = _energie(1, 0, noten=gleich), _energie(1, 0, extra=["P 0 1 0"], noten=gleich)
        pruefe(e_neu < 0.3 * e_gleich, f"Nur neue Töne: zwölfmal derselbe Ton spielt den Teppich nur einmal an ({e_neu / e_gleich:.2f})")
        e_tupfer = _energie(1, 0, extra=["P 0 0 0.1"])
        pruefe(0.02 * e1 < e_tupfer < 0.7 * e1, f"Tupfer 0,1 s: kurze Akzente statt gehaltener Flächen ({e_tupfer / e1:.2f})")
        # Takt (C/T): MIDI-Clock 120 BPM ab 0,1 s (Start), 24 Ticks je Viertel
        def _takt(von=0.1, bis=6.0, bpm=120.0):
            d_ = 60.0 / bpm / 24
            return [f"{von:.4f} T 250"] + [f"{von + 0.001 + k * d_:.4f} T 248" for k in range(int((bis - von) / d_))]

        def _einsatz(extra, noten, sek_=3.0):
            v_ = dict(proben[1])
            v_["atmo"] = None
            bef = ["0 V 0.5", "0 W 1 0 0 0 0.02"] + ["0 " + b_ for b_ in K.befehle(v_, 0, 1.0, {})] + list(extra) + noten
            bef.sort(key=lambda z_: float(z_.split()[0]))
            bp_ = os.path.join(T, "t.txt")
            with open(bp_, "w") as f:
                f.write("\n".join(bef) + "\n")
            wav_ = os.path.join(T, "t.wav")
            subprocess.run([probe, "--probe", bp_, wav_, str(sek_)], capture_output=True)
            a_ = _np.abs(_np.fromfile(wav_, dtype="<i2", offset=44).astype(_np.float32).reshape(-1, 2)[:, 0])
            return a_
        def _beginn(a_):
            w_ = int(0.003 * 48000)
            h_ = _np.convolve(a_, _np.ones(w_) / w_, mode="same")
            i_ = _np.argmax(h_ > 0.05 * max(1.0, h_.max()))
            return i_ / 48000.0 if h_.max() > 50 else None
        frei = _beginn(_einsatz(["0 C 0 12 0 0"] + _takt(), ["1.03 H 60 100"]))
        im = _beginn(_einsatz(["0 C 1 12 0 0"] + _takt(), ["1.03 H 60 100"]))
        print(f"  (Einsatz frei {frei} · im Takt {im})")
        pruefe(frei is not None and im is not None and 0.05 < im - frei < 0.09,
               f"Im Takt (1/8): ein Ton bei 1,03 s landet auf dem nächsten Achtel 1,10 s ({frei} → {im})")
        ohne = _beginn(_einsatz(["0 C 1 12 0 0"], ["1.03 H 60 100"]))
        pruefe(ohne is not None and frei is not None and abs(ohne - frei) < 0.01,
               "Ohne MIDI-Clock spielt „Im Takt“ wie gehabt sofort")
        e_puls = float(_np.sum(_einsatz(["0 C 1 24 2 0", "0 P 0 0 0.1", "0 " + _m("●–")] + _takt(), ["0.5 H 60 100"], 5.0)[int(2.5 * 48000):] ** 2))
        e_still = float(_np.sum(_einsatz(["0 C 1 24 0 0", "0 P 0 0 0.1", "0 " + _m("●–")] + _takt(), ["0.5 H 60 100"], 5.0)[int(2.5 * 48000):] ** 2))
        pruefe(e_puls > 3 * e_still + 1, f"Weiterpulsen 2 Takte: ohne neue Töne spielt der Teppich im Muster weiter "
               f"({e_puls:.3g} gegen {e_still:.3g})")
        tipp = _beginn(_einsatz(["0 C 1 12 0 0", "0.1 I 120 1"], ["1.03 H 60 100"]))
        pruefe(tipp is not None and frei is not None and 0.05 < tipp - frei < 0.095,
               f"Getippter Takt 120 BPM (Eins bei 0,1 s): der Ton landet ebenfalls auf dem Achtel ({frei} → {tipp})")
        beide = _beginn(_einsatz(["0 C 1 12 0 0", "0.05 I 77 1"] + _takt(), ["1.03 H 60 100"]))
        pruefe(beide is not None and im is not None and abs(beide - im) < 0.012,
               f"Clock von außen und getipptes Tempo zugleich: die Clock bestimmt ({im} / {beide})")
        e_stop = float(_np.sum(_einsatz(["0 C 1 24 2 0"] + _takt(bis=1.0), ["1.5 H 60 100"], 3.0) ** 2))
        pruefe(e_stop > 0, "Takt hört auf: Töne kommen wieder sofort (kein Hänger)")
        # Tempo aus der Handpan (C 2): Groove mit schnellen Wirbeln → Tempo erkannt, Teppich nur auf der Eins jedes Takts
        def _groove(bpm, sek, seed, betont=True, wirbel=0.15, wackeln=0.012):
            rnd_ = random.Random(seed)
            s16, t_, k_, out_ = 60.0 / bpm / 4, 0.5, 0, []
            wahr = [.95, 0, .3, 0, .7, 0, .5, .2, .9, 0, .3, .1, .7, .2, .5, 0]
            while t_ < 0.5 + sek:
                if rnd_.random() < wahr[k_ % 16]:
                    out_.append(f"{t_ + rnd_.gauss(0, wackeln):.4f} H {rnd_.choice([50, 57, 60, 62, 64])} "
                                f"{(120 if k_ % 16 == 0 else 90 if k_ % 4 == 0 else 70) if betont else 90}")
                    if rnd_.random() < wirbel:          # vier schnelle Schläge mit einem Finger
                        out_ += [f"{t_ + j * s16 / 2 + rnd_.gauss(0, 0.006):.4f} H 62 70" for j in (1, 2, 3)]
                t_ += s16
                k_ += 1
            return out_

        def _probe_takt(noten, extra, sek_):
            v_ = dict(proben[1])
            v_["atmo"] = None
            bef = ["0 V 0.5", "0 W 1 0 0 0 0.02"] + ["0 " + b_ for b_ in K.befehle(v_, 0, 1.0, {})] + list(extra) + noten
            bef.sort(key=lambda z_: float(z_.split()[0]))
            bp_ = os.path.join(T, "t.txt")
            with open(bp_, "w") as f:
                f.write("\n".join(bef) + "\n")
            aus = subprocess.run([probe, "--probe", bp_, os.path.join(T, "t.wav"), str(sek_)],
                                 capture_output=True, text=True).stdout.split("\n")
            toene = [float(z_.split()[1]) for z_ in aus if z_.startswith("TON ")]
            tempo = [z_.split() for z_ in aus if z_.startswith("TEMPO ")]
            return toene, (float(tempo[0][1]), float(tempo[0][3])) if tempo else (0.0, 0.0)

        fehl = []
        for bpm_, seed_ in ((84, 1), (100, 2), (126, 3), (150, 4)):
            noten_ = _groove(bpm_, 22, seed_)
            toene, (erkannt, seit) = _probe_takt(noten_, ["0 C 2 96 0 0"], 24)
            takt_s = 240.0 / bpm_
            nach = [x for x in toene if x > seit + takt_s]
            abst = [b_ - a_ for a_, b_ in zip(nach, nach[1:])]
            eins = [((x - 0.5) / takt_s) % 1.0 for x in nach]
            ok_ = (abs(erkannt / bpm_ - 1) < 0.02 and seit < 12 and len(nach) >= 3
                   and all(abs(a_ / takt_s - 1) < 0.04 for a_ in abst) and sum(min(e_, 1 - e_) < 0.04 for e_ in eins) >= len(eins) - 1)
            print(f"  ({bpm_} BPM: erkannt {erkannt:.1f} nach {seit - 0.5:.1f} s · {len(noten_)} Anschläge · "
                  f"Teppich danach {len(nach)}× · Abstände {[round(a_, 2) for a_ in abst[:4]]} · Lage {[round(e_, 2) for e_ in eins[:4]]})")
            if not ok_:
                fehl.append(bpm_)
        pruefe(not fehl, f"Handpan-Groove mit Wirbeln: Tempo erkannt, Teppich nur einmal je Takt auf der Eins (daneben: {fehl})")
        noten_ = _groove(110, 22, 5)
        toene, (erkannt, seit) = _probe_takt(noten_, ["0 C 2 192 0 0"], 24)
        nach = [x for x in toene if x > seit + 4.4]
        abst = [b_ - a_ for a_, b_ in zip(nach, nach[1:])]
        pruefe(abs(erkannt - 110) < 2 and nach and all(abs(a_ / (480 / 110) - 1) < 0.04 for a_ in abst),
               f"Raster „2 Takte“: der Teppich setzt alle 2 Takte ein ({[round(a_, 2) for a_ in abst]})")
        frei_falsch = 0
        for seed_ in range(6):
            rnd_ = random.Random(200 + seed_)
            t_, noten_ = 0.5, []
            while t_ < 22:
                t_ += rnd_.uniform(*[(0.08, 0.9), (0.15, 0.5), (0.05, 1.5)][seed_ % 3])
                noten_.append(f"{t_:.4f} H 60 {rnd_.randint(40, 120)}")
            toene, (erkannt, _) = _probe_takt(noten_, ["0 C 2 96 0 0"], 23)
            frei_falsch += erkannt > 0
            if seed_ == 0:
                toene_ohne, _ = _probe_takt(noten_, ["0 C 0 96 0 0"], 23)
                pruefe(len(toene) == len(toene_ohne) and toene, f"Freies Spiel ohne Puls: der Teppich zählt wie bisher die Anschläge "
                       f"({len(toene)} / {len(toene_ohne)})")
        pruefe(frei_falsch <= 1, f"Freies Spiel rastet (fast) nie auf ein Tempo ein ({frei_falsch} von 6)")
        toene, (erkannt, _) = _probe_takt(_groove(100, 22, 2), ["0 C 1 96 0 0"], 24)
        pruefe(erkannt == 0, "„Tempo aus der Handpan“ aus: nichts erkannt, kein Takt")
        noten_ = _groove(120, 10, 6) + [f"{20 + k * 0.5:.4f} T 248" for k in range(0)]
        toene, (erkannt, _) = _probe_takt(noten_ + ["4.0 I 90 1"], ["0 C 2 96 0 0"], 14)
        pruefe(abs(erkannt - 120) < 2.5, f"Getipptes Tempo daneben: das Spiel setzt sich durch ({erkannt:.1f})")
    # Echte Aufnahmen: drei Instrumente vorbereiten (von der Bühne auf dem Gerät – hier von GitHub), Tonhöhe prüfen
    if r.returncode == 0 and shutil.which("ffmpeg"):
        from zynsimple import klang_proben as KP
        import numpy as np
        basis = os.path.join(T, "kern")
        ok = all(KP.vorbereiten(basis, k) for k in ("vc", "kal", "s_wind"))
        if not ok:
            print("(Aufnahmen nicht erreichbar – Prüfung der echten Instrumente übersprungen)")
        else:
            pruefe(KP.stand(basis)[0] == 3, "Aufnahmen vorbereitet (Cello, Kalimba, Wind)")
            z = KP.fertig(basis, "vc")
            pruefe(all(x["le"] > x["ls"] > 0 for x in z), "Cello: gehaltene Töne haben eine Schleife")
            pruefe(all(x["le"] == 0 for x in KP.fertig(basis, "kal")), "Kalimba: angeschlagen, ohne Schleife")
            def spielen(kuerzel, note, sek=2.2):
                bef = ["0 V 0.3", "0 R 50 0", "0 W 1 0 0 0 0.02"] + ["0 " + b for b in KP.lade_befehle(basis, kuerzel)]
                lay = K.schicht_werte({"typ": "saege", "probe": kuerzel, "okt": 0, "a": 0.01, "s": 1.0, "hall": 0.0,
                                       "halt": 3.0, "pegel": 1.0, "vel": 0.0, "breite": 0.0}, {kuerzel: KP.nummer(kuerzel)})
                bef += ["0 L 0 0 " + " ".join(str(x) for x in lay), f"0.2 N {note} 100"]
                bp_ = os.path.join(T, "p.txt")
                with open(bp_, "w") as f:
                    f.write("\n".join(bef) + "\n")
                wav_ = os.path.join(T, "p.wav")
                subprocess.run([probe, "--probe", bp_, wav_, str(sek)], capture_output=True)
                a_ = np.fromfile(wav_, dtype="<i2", offset=44).astype(np.float32).reshape(-1, 2)[:, 0]
                return a_[int(0.4 * 48000):int(1.4 * 48000)]

            def grundton(x):
                """Grundfrequenz (harmonisches Produktspektrum)"""
                X = np.abs(np.fft.rfft(x * np.hanning(len(x)), 4 * len(x)))
                fr = np.fft.rfftfreq(4 * len(x), 1 / 48000)
                hps = X.copy()
                for h in (2, 3):
                    hps[:len(X[::h])] *= X[::h]
                m = (fr > 40) & (fr < 2500)
                return float(fr[m][np.argmax(hps[m])])
            for kuerzel, note in (("vc", 57), ("vc", 60), ("vc", 52), ("vc", 69), ("kal", 75), ("kal", 64)):
                hz, soll = grundton(spielen(kuerzel, note)), 440 * 2 ** ((note - 69) / 12)
                cent = 1200 * np.log2(hz / soll)
                pruefe(abs(cent) < 25, f"{KP.INSTRUMENTE[kuerzel]['name']} spielt Note {note} richtig ({hz:.1f} Hz, "
                       f"{cent:+.0f} Cent)")
            bp, wav = os.path.join(T, "p.txt"), os.path.join(T, "p.wav")
            # Cello hält mit Schleife länger als die Aufnahme dauert
            bef = ["0 V 0.3", "0 W 1 0 0 0 0.02"] + ["0 " + b for b in KP.lade_befehle(basis, "vc")]
            lay = K.schicht_werte({"typ": "saege", "probe": "vc", "a": 0.05, "s": 1.0, "halt": 8.0, "pegel": 1.0, "hall": 0.0},
                                  {"vc": KP.nummer("vc")})
            bef += ["0 L 0 0 " + " ".join(str(x) for x in lay), "0.1 N 57 100"]
            with open(bp, "w") as f:
                f.write("\n".join(bef) + "\n")
            subprocess.run([probe, "--probe", bp, wav, "7.5"], capture_output=True)
            a = np.fromfile(wav, dtype="<i2", offset=44).astype(np.float32).reshape(-1, 2)[:, 0]
            spaet = float(np.sqrt(np.mean(a[int(6.5 * 48000):int(7.4 * 48000)] ** 2)))
            frueh = float(np.sqrt(np.mean(a[int(1.0 * 48000):int(2.0 * 48000)] ** 2)))
            pruefe(spaet > 0.3 * frueh, f"Cello klingt dank Schleife nach 7 s noch (RMS {spaet:.0f} gegen {frueh:.0f})")
            # Atmosphäre aus der Aufnahme
            v = {"schichten": [], "atmo": {"typ": "wind", "pegel": 0.6, "farbe": 0.5, "bew": 0.4, "reakt": 0.4}}
            b_ = K.befehle(v, 0, 1.0, {"s_wind": KP.nummer("s_wind")})
            pruefe(b_[-1].startswith("A 0 7 ") and b_[-1].endswith(f" {KP.nummer('s_wind')}"), "Wind kommt als echte Aufnahme")
else:
    print("(gcc fehlt – Klangkern-Probe übersprungen)")

print("Fehler:", len(FEHLER))
sys.exit(1 if FEHLER else 0)
