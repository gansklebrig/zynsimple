#!/usr/bin/env python3
"""Gesang: Tonart, Bedienlogik, Werte für den Kern – und der Gesangskern selbst ohne JACK mit einer künstlichen Stimme
(Tonhöhe, Autotune, Harmonie-Abstände, Stimmcharakter, Verzögerung, Rausch-Tor, Last).

Aufruf: python3 tests/gesang_test.py   → Rückgabe 1 bei Fehlern"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp()
os.environ.update(ZS_GESANG_DATEI=os.path.join(T, "gesang.json"), ZS_KLANG_KEIN_KERN="1", ZS_KLANG_KERN_ORDNER=os.path.join(T, "kern"),
                  ZS_GESANG_SOCK=os.path.join(T, "s"), ZS_GESANG_ANTWORT=os.path.join(T, "a"), ZS_KLANG_DATEI=os.path.join(T, "k.json"))
sys.path[:0] = [REPO, os.path.join(REPO, "dj")]
from zynsimple import gesang as G  # noqa: E402

FEHLER = []


def pruef(text, ok, mehr=""):
    print(("✓ " if ok else "✗ ") + text + (f"  ({mehr})" if mehr != "" and not ok else ""))
    if not ok:
        FEHLER.append(text)


class Bruecke:
    cm = geraete = klang = tracks = extras = None


# ---- die Reihenfolge der Werte muss in Python und C dieselbe sein
quelle = open(G.QUELLE, encoding="utf-8").read()
enum = re.search(r"enum \{\s*W_AN,(.*?)W_ANZAHL", quelle, re.S).group(1)
c_namen = ["an"] + [x.strip()[2:].lower() for x in enum.split(",") if x.strip()]
pruef("Werte: gleiche Reihenfolge in gesang.py und gesangkern.c", c_namen == G.KERN_WERTE, list(zip(c_namen, G.KERN_WERTE)))

# ---- Tonart
S = {"handpan_geraet": "Neotone", "handpan_kanal": 0}
g = G.Gesang(Bruecke(), S)
pruef("ohne alles: fester Grundwert D Moll", g.tonart_bestimmen(sofort=True)["name"] == "D Moll", g.tonart)


def spielen(noten, n=24):
    g.hoerer.anschlaege.clear()
    t = time.monotonic() - n * 0.3
    for i in range(n):
        g.midi("Neotone", 0, 0x90, noten[i % len(noten)], 90)
        g.hoerer.ton(t + i * 0.3, noten[i % len(noten)], 90)
    g.q.clear()


spielen([50, 57, 58, 60, 62, 64, 65, 67, 69])              # D Kurd
g.tonart_bestimmen(sofort=True)
pruef("Handpan D Kurd → D Moll", g.tonart["name"] == "D Moll" and g.tonart["woher"] == "Handpan", g.tonart)
spielen([50, 57, 58, 61, 62, 65, 69])                      # nur 5 Tonklassen: D A A♯ C♯ F
g.st["quelle"] = "handpan_nur"
g.tonart_bestimmen(sofort=True)
pruef("nur Handpan-Töne: genau die gespielten", g.tonart["toene"] == sorted({n % 12 for n in (50, 57, 58, 61, 62, 65, 69)}), g.tonart)
g.st["quelle"] = "handpan"
alt = g.tonart_bestimmen(sofort=True)["name"]
spielen([52, 59, 60, 62, 64, 66, 67, 69, 71])              # andere Skala: E Moll
erst = g.tonart_bestimmen()["name"]
pruef("Wechsel der Skala: erst beim zweiten Mal (kein Springen)", erst == alt and g.tonart_bestimmen()["name"] == "E Moll", g.tonart)
g.midi("TR-8S", 9, 0x90, 36, 100)
g.midi("Neotone", 3, 0x90, 60, 100)
pruef("fremde Geräte und Kanäle zählen nicht für die Tonart", not g.q)
g.grund_setzen(7)
pruef("Grundton antippen = fest, Leiter bleibt", g.st["quelle"] == "fest" and g.tonart["name"] == "G Moll", g.tonart)
g.leiter_setzen("hijaz")
pruef("Leiter wählen", g.tonart["name"] == "G Hijaz" and g.tonart["toene"] == sorted((7 + s) % 12 for s in (0, 1, 4, 5, 7, 8, 10)))
S["tonart"] = "9:moll"
g.quelle_setzen("band")
pruef("Band-Tonart", g.tonart["grund"] == 9 and g.tonart["woher"] == "Band-Tonart", g.tonart)
pruef("Maske relativ zum Grundton", G.maske_von([2, 4, 5], 2) == 0b1101)

# ---- Bedienung
w = lambda: dict(zip(G.KERN_WERTE, g.kern_werte()))
g.vorlage_laden(0)
pruef("Vorlage „Klar“: keine Effekte", w()["tune"] == 0 and w()["art"] == 0 and w()["h1"] == 0 and w()["okt"] == 0)
g.setzen("autotune", 0.35)
pruef("Autotune aufdrehen schaltet ein (35 %)", g.st["fx"]["tune"] and w()["tune"] == 0.35 and g.regler_text("autotune") == "35 %")
g.setzen("autotune", 0)
pruef("Autotune auf 0 % = aus", not g.st["fx"]["tune"] and g.regler_text("autotune") == "aus")
g.fx_um("tune")
pruef("wieder an: die gemerkten 35 %", w()["tune"] == 0.35)
g.fx_um("chrom")
pruef("Halbtöne löst Tonart ab", w()["chrom"] == 1 and not g.st["fx"]["tune"])
g.fx_um("vocoder")
g.fx_um("roboter")
g.fx_um("chorus")
pruef("eine Stimm-Art, Farben stapeln", w()["art"] == G.ARTEN["roboter"] and w()["chor"] > 0 and not g.st["fx"]["vocoder"])
g.st["fx"]["harmonie"] = False
g.stimme_um(2)
g.stimme_um(-2)
g.stimme_um(4)
pruef("Harmonie: höchstens zwei, die älteste geht", g.st["stimmen"] == [-2, 4], g.st["stimmen"])
g.stimme_um(4)
g.stimme_um(-2)
pruef("letzte Stimme weg = Harmonie aus", not g.st["fx"]["harmonie"] and w()["h1"] == 0)
g.setzen("harm1", -5)
pruef("Stimme fein verschieben", w()["h1_schritt"] == -5 and w()["h1"] > 0)
g.setzen("schritte", 3)
vor = (dict(g.st["fx"]), g.st["schritte"])
g.alles_aus()
leer = not any(g.st["fx"].values()) and w()["schritte"] == 0
g.alles_aus()
pruef("„nur Stimme“ und wieder zurück", leer and (g.st["fx"], g.st["schritte"]) == vor)
for i, v in enumerate(G.VORLAGEN):
    g.vorlage_laden(i)
    pruef(f"Vorlage {v['name']}: alle Werte im Bereich", all(isinstance(x, float) for x in g.kern_werte()) and set(v["an"]) <= set(G.FX_REIHE))
g.setzen("hall", 0.8)
g.vorlage_speichern(1)
g.vorlage_laden(0)
g.vorlage_laden(1)
pruef("Vorlage überschreiben und laden", abs(g.st["hall"] - 0.8) < 1e-6 and g.vorlage(1)["name"].startswith("★"))
g.vorlage_speichern(1)
pruef("nochmal lang ohne Änderung = wie ab Werk", g.vorlage(1) is G.VORLAGEN[1])
for k in G.EINSTELLUNGEN:
    for _ in range(40):
        g.drehen(k, 1)
    o = g.regler_anteil(k)
    for _ in range(80):
        g.drehen(k, -1)
    pruef(f"Regler {k}: bleibt in den Grenzen, hat Text", 0 <= g.regler_anteil(k) <= o <= 1 and g.regler_text(k) != "")
    if k != "autotune":
        g.grundwert(k)
        pruef(f"Regler {k}: drücken = Grundwert", g.wert(k) == (G.FX_GRUND[g.st["wahl"]] if k == "staerke" else G.EINSTELLUNGEN[k]["grund"]), g.wert(k))
g.st["fx"]["chorus"], g.st["wahl"] = False, "chorus"
g.setzen("staerke", 0.4)
an1 = g.st["fx"]["chorus"]
g.setzen("staerke", 0)
pruef("Stärke aufdrehen = an, auf 0 = aus", an1 and not g.st["fx"]["chorus"])
g.st["fx"]["oktave"], g.st["wahl"] = False, "oktave"
g.setzen("staerke", 0)
pruef("Oktave: ganz links (nur tief) schaltet ein, nicht aus", g.st["fx"]["oktave"])
g.fx_um("vocoder")
g.st["wahl"] = "roboter"
g.setzen("staerke", 0.6)
pruef("Stärke einer Stimm-Art löst die andere ab", g.st["fx"]["roboter"] and not g.st["fx"]["vocoder"])
g.st["fx"]["harmonie"] = False
g.stimme_um(2); g.stimme_um(-2); g.stimme_um(4)
pruef("dritte Harmonie-Stimme: meldet, welche gehen musste", g.weg_stimme == 2, g.weg_stimme)
g.regler_umbelegen("effekte", 3, 1)
pruef("Regler umbelegen, je Seite gemerkt", g.regler_umbelegt("effekte", 3) and not g.regler_umbelegt("ton", 3))
g._speichern()
json.load(open(G.DATEI))
g2 = G.Gesang(Bruecke(), S)
pruef("Stand übersteht den Neustart", g2.kern_werte() == g.kern_werte() and g2.st["regler"] == g.st["regler"])
with open(G.DATEI, "w") as f:
    json.dump({"fx": 5, "stimmen": ["x"], "quelle": "quatsch", "gain": "laut", "grund": 99, "seite": None}, f)
pruef("kaputte Datei: Grundwerte statt Absturz", G.Gesang(Bruecke(), S).kern_werte() is not None)

# ---- Eingang
S["anschluss_typ"] = {"audio:2": "mikro"}
g.st["eingang"] = 0
pruef("Eingang von selbst: als Mikrofon markiert", g.eingang_nr() == 2)
g.st["eingang"] = 1
pruef("Eingang von Hand", g.eingang_nr() == 1)
g.messen = {"bis": 0, "spitze": -19.0, "runde": 1}
g.st["gain"] = 0
g._messen_fertig()
pruef("Einmessen: −19 dB → +10 dB", g.st["gain"] == 10, g.st["gain"])
g.messen = {"bis": 0, "spitze": -90.0, "runde": 1}
g._messen_fertig()
pruef("Einmessen ohne Ton: Pegel bleibt, Hinweis kommt", g.st["gain"] == 10 and "Kein Ton" in g.hinweis)

# ---- trennen nimmt keiner Spur ihren einzigen Eingang
class Spuren:
    gesetzt = {}

    def set_inputs(self, cid, ins):
        Spuren.gesetzt[cid] = list(ins)


g.b.tracks = Spuren()
g.st["eingang"] = 1
g.mithoerer = [{"id": 1, "name": "Handpan", "inputs": [1]}, {"id": 2, "name": "Looper", "inputs": [1, 2]}]
satz = g.trennen()
pruef("trennen: Handpan (nur Audio 1) bleibt, Looper verliert Audio 1", Spuren.gesetzt == {2: [2]} and "bleibt" in satz, (Spuren.gesetzt, satz))

# ---- der Kern mit einer künstlichen Stimme
try:
    import numpy as np
except ImportError:
    np = None
if np is None or not shutil.which("gcc"):
    print("Kern-Probe übersprungen (gcc oder numpy fehlt)")
else:
    SR = 48000
    prog = os.path.join(T, "probe")
    r = subprocess.run(["gcc", "-O2", "-Wall", "-Wextra", "-Werror", "-DOHNE_JACK", "-o", prog, G.QUELLE, "-lm"], capture_output=True, text=True)
    pruef("Gesangskern übersetzt ohne Warnungen", r.returncode == 0, r.stderr[-400:])

    def stimme(hz, dauer=1.6, vibrato=0.0):
        t = np.arange(int(SR * dauer)) / SR
        ph = np.cumsum(hz * 2 ** (vibrato * np.sin(2 * np.pi * 5.5 * t) / 12)) / SR
        x = np.zeros(len(t))
        for k in range(1, 40):
            f = hz * k
            x += sum(a / (1 + ((f - fo) / bw) ** 2) for fo, bw, a in ((750, 110, 1), (1200, 130, .7), (2800, 200, .35), (0, 300, .5))) * np.sin(2 * np.pi * k * ph)
        x *= np.minimum(1, t / 0.03)
        return 0.3 * x / np.max(np.abs(x))

    def lauf(x, block=256, leiter=(2, "moll"), **werte):
        with wave.open(os.path.join(T, "e.wav"), "wb") as f:
            f.setnchannels(1), f.setsampwidth(2), f.setframerate(SR)
            f.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
        grund = dict(comp=0, tor=0)
        grund.update(werte)
        with open(os.path.join(T, "b.txt"), "w") as f:
            f.write("0 R %d %d\n" % (leiter[0], G.maske_von([leiter[0] + s for s in G.LEITER_TOENE[leiter[1]]], leiter[0])))
            f.writelines(f"0 P {G.KERN_WERTE.index(k)} {v}\n" for k, v in grund.items())
        aus = subprocess.run([prog, "--probe", os.path.join(T, "b.txt"), os.path.join(T, "e.wav"), os.path.join(T, "a.wav"), str(block)],
                             capture_output=True, text=True).stdout.strip().splitlines()[-1].split()
        with wave.open(os.path.join(T, "a.wav")) as f:
            y = np.frombuffer(f.readframes(f.getnframes()), "<i2").reshape(-1, 2) / 32767
        return y, {aus[i]: float(aus[i + 1]) for i in range(0, len(aus), 2)}

    def note(y, a=0.6, b=1.5):
        """Tonhöhe (MIDI) über die Autokorrelation, unabhängig vom Erkenner im Kern."""
        z = y[int(a * SR):int(b * SR)]
        z = z if z.ndim == 1 else z[:, 0]
        n = 1 << 18
        ak = np.fft.irfft(np.abs(np.fft.rfft(z, n)) ** 2)[:1200]
        ak = ak / (1 - np.arange(1200) / len(z))
        i = next(k for k in range(40, 1198) if ak[k] > 0.9 * ak[40:].max() and ak[k] >= ak[k - 1] and ak[k] >= ak[k + 1])
        d = 0.5 * (ak[i - 1] - ak[i + 1]) / (ak[i - 1] - 2 * ak[i] + ak[i + 1])
        return 69 + 12 * np.log2(SR / (i + d) / 440)

    mtof = lambda n: 440 * 2 ** ((n - 69) / 12)
    for n in (45, 52, 57, 64, 69):
        y, info = lauf(stimme(mtof(n + 0.3)), tune=1, tune_ms=0)
        pruef(f"Autotune 100 %: {n},30 → {n}", abs(note(y) - n) < 0.06 and info["NAN"] == 0, (note(y), info))
    y, _ = lauf(stimme(mtof(57.3)), tune=0.5, tune_ms=0)
    pruef("Autotune 50 %: halb korrigiert", abs(note(y) - 57.15) < 0.05, note(y))
    y, _ = lauf(stimme(mtof(58.4)), tune=1, tune_ms=0, chrom=0, schritte=0, leiter=(0, "pentdur"))
    pruef("zieht auf die Leiter, nicht auf Halbtöne (C Penta Dur: 58,4 → 57)", abs(note(y) - 57) < 0.06, note(y))
    for s, soll in ((2, 60), (4, 64), (-2, 53), (-4, 50), (7, 69)):
        y, _ = lauf(stimme(mtof(57)), schritte=s)
        pruef(f"höher/tiefer {s:+d} Stufen in D Moll: A3 → {soll}", abs(note(y) - soll) < 0.08, note(y))
    x = stimme(mtof(57))
    trocken, _ = lauf(x)
    for s, soll in ((2, 60), (-4, 50), (99, 62)):
        y, _ = lauf(x, h1=1, h1_schritt=s)
        pruef(f"Harmonie {'Grundton' if s == 99 else f'{s:+d}'}: {soll}", abs(note(y - trocken) - soll) < 0.08, note(y - trocken))
    roh, _ = lauf(x, lowcut=20)
    pruef("ohne Effekte: unverändert und ohne Verzögerung", np.max(np.abs(roh[24000:, 0] - x[24000:])) < 2e-3, np.max(np.abs(roh[24000:, 0] - x[24000:])))
    y, _ = lauf(x, tune=1)
    ein = lambda q: int(np.argmax(np.abs(q) > 0.03))
    ms = (ein(y[:, 0]) - ein(trocken[:, 0])) / 48
    pruef(f"Autotune verzögert höchstens 16 ms ({ms:.1f} ms)", ms < 16)

    def schwerpunkt(q):
        s = np.abs(np.fft.rfft(q[24000:72000, 0] * np.hanning(48000)))[:5000]
        return float((s * np.arange(5000)).sum() / s.sum())
    h = [schwerpunkt(lauf(x, **k)[0]) for k in ({}, {"schritte": 4}, {"formant": 1}, {"formant": -1})]
    pruef("Quinte höher: Klangfarbe bleibt (kein Micky-Maus-Effekt)", abs(h[1] / h[0] - 1) < 0.22, h)
    pruef("Charakter: kleiner = heller, größer = dunkler", h[2] > 1.12 * h[0] and h[3] < 0.9 * h[0], h)
    y, _ = lauf(stimme(mtof(57)), art=G.ARTEN["roboter"], art_st=1)
    y2, _ = lauf(stimme(mtof(60)), art=G.ARTEN["roboter"], art_st=1)
    pruef("Roboter: immer derselbe Ton (Grundton D)", abs(note(y) - note(y2)) < 0.1 and round(note(y)) % 12 == 2, (note(y), note(y2)))
    rn = np.random.default_rng(1).normal(0, 0.0015, SR)
    y, _ = lauf(rn, tor=0.5)
    pruef("Rausch-Tor: leises Rauschen bleibt draußen", np.max(np.abs(y[24000:])) < 1e-4, np.max(np.abs(y[24000:])))
    alles = dict(tune=1, h1=1, h1_schritt=2, h2=1, h2_schritt=-2, okt=.75, okt_bal=.5, unison=1, dist=.5, tel=.4, beat=1, chor=1, echo=1,
                 echo_rueck=.85, hall=1, hall_gr=1, enhance=1, comp=1, gain=20, laut=1.5)
    for art in range(7):
        y, info = lauf(stimme(mtof(57.2), 2.5, 0.4), art=art, art_st=.8, **alles)
        pruef(f"alles zugleich, Art {art}: kein NaN, nie über 0 dB, unter 30 % eines Kerns", info["NAN"] == 0 and info["SPITZE"] <= 1.0
              and info["ANTEIL"] < 0.30 and y.std() > 0.02, info)
    a, _ = lauf(stimme(200, 1, 0.4), 64, tune=1, h1=.7, hall=.4, art=2, art_st=.5)
    b, _ = lauf(stimme(200, 1, 0.4), 1024, tune=1, h1=.7, hall=.4, art=2, art_st=.5)
    pruef("klingt bei jeder JACK-Blockgröße gleich", np.max(np.abs(a - b)) < 1e-3, np.max(np.abs(a - b)))

print("Gesang-Test:", "alles in Ordnung" if not FEHLER else f"{len(FEHLER)} FEHLER")
sys.exit(1 if FEHLER else 0)
