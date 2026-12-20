#!/usr/bin/env python3
"""Ruhebild „Teich“: flüssig, ohne Sprünge, wenig Last.

Am Gerät (6.12.2026): „Die Ente springt mehrere Zentimeter.“ Ursache: die Ente lief streng nach der Uhr, und der
X-Server stand immer wieder 2 s (Xorg wartet in dma_fence_default_wait), weil jedes Bild den ganzen Schirm neu zeichnen
ließ. Nach so einem Hänger stand die Ente 45–50 px weiter. Geprüft wird hier mit simulierter Uhr:
  1. Sprung je Bild: keine Figur springt mehr als 4 px – auch nicht nach verspäteten Bildern (0,3 s, 2 s, 6 s).
  2. Gleichmäßig: bei pünktlichen Bildern rückt die Ente in gleich großen Schritten vor, und verpasste Zeit wird
     weich nachgeholt (danach wieder im Gleichschritt mit der Uhr).
  3. Nur verschieben: nach dem ersten Bild wird nichts mehr angelegt oder gelöscht.
  4. Last je Bild: Tk-Aufrufe, neu zu zeichnende Fläche (Tk zeichnet das Rechteck um alle Änderungen neu) und
     Rechenzeit.
Aufruf (im Repo): python3 tests/ruhebild_test.py   → Rückgabe 1, wenn etwas schiefging"""
import math
import os
import random
import statistics
import sys
import time

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
sys.path[:0] = [REPO, os.path.join(HIER, "stub")]
from zynsimple import teich  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"))
    fehler += 0 if ok else 1


class Leinwand:
    """Canvas-Ersatz: merkt sich Lage und Optionen jeder Figur und das Rechteck, das Tk neu zeichnen müsste."""

    def __init__(self, W, H):
        self.W, self.H = W, H
        self.fig, self.n, self.angelegt, self.geloescht, self.aufrufe = {}, 0, 0, 0, 0
        self.dreck = None

    def _box(self, i):
        art, p, o = self.fig[i]
        if o.get("state") == "hidden" or not p:
            return None
        xs, ys = p[0::2], p[1::2]
        w = float(o.get("width", 1) or 1) + 2
        if art == "text":
            return (p[0] - 200, p[1] - 15, p[0] + 200, p[1] + 15)
        return (min(xs) - w, min(ys) - w, max(xs) + w, max(ys) + w)

    def _merk(self, i):
        b = self._box(i)
        if b:
            r = self.dreck
            self.dreck = b if r is None else (min(r[0], b[0]), min(r[1], b[1]), max(r[2], b[2]), max(r[3], b[3]))

    def _neu(self, art, p, o):
        self.n += 1
        self.angelegt += 1
        self.fig[self.n] = (art, list(p), dict(o))
        self._merk(self.n)
        return self.n

    def __getattr__(self, name):
        if name.startswith("create_"):
            return lambda *p, **o: self._neu(name[7:], p, o)
        raise AttributeError(name)

    def coords(self, i, *p):
        self.aufrufe += 1
        self._merk(i)
        art, _, o = self.fig[i]
        self.fig[i] = (art, list(p), o)
        self._merk(i)

    def itemconfig(self, i, **o):
        self.aufrufe += 1
        self._merk(i)
        self.fig[i][2].update(o)
        self._merk(i)

    def delete(self, *a):
        self.geloescht += 1
        if a and a[0] == "all":
            self.fig.clear()

    def type(self, i):
        f = self.fig.get(i)
        return f[0] if f else None

    def flaeche(self):
        d = self.dreck
        if not d:
            return 0.0
        x0, y0, x1, y1 = max(0, d[0]), max(0, d[1]), min(self.W, d[2]), min(self.H, d[3])
        return max(0.0, (x1 - x0) * (y1 - y0)) / (self.W * self.H)


def lauf(W, H, takte, kinds=(), lvl=0.0, frozen=False, saat=1):
    """takte: Liste der Abstände zwischen den Bildern (s). → Messwerte je Bild."""
    random.seed(saat)
    cv = Leinwand(W, H)
    tb = teich.Teich(W, H)
    tb.zufall.seed(saat)
    jetzt = 1000.0
    tb.bild(cv, jetzt, lvl=lvl, kinds=kinds, frozen=frozen, tempo=120, info="120 BPM")
    vorher = {k: (list(cv.fig[i][1]), cv.fig[i][2].get("state")) for k, i in tb.ids.items()}
    ang0 = cv.angelegt
    erg = {"sprung": [], "ente": [], "ta": [], "echt": [], "aufrufe": [], "flaeche": [], "ms": [], "wer": []}
    for d in takte:
        jetzt += d
        cv.dreck, cv.aufrufe = None, 0
        t0 = time.perf_counter()
        ta = tb.bild(cv, jetzt, lvl=lvl, kinds=kinds, frozen=frozen, tempo=120, info="120 BPM")
        erg["ms"].append((time.perf_counter() - t0) * 1000)
        groesst, wer = 0.0, ""
        for k, i in tb.ids.items():
            p, st = list(cv.fig[i][1]), cv.fig[i][2].get("state")
            p0, st0 = vorher[k]
            # nur Figuren, die sichtbar waren und sichtbar bleiben (ein Teilchen, das neu erscheint, „springt“ nicht)
            if st != "hidden" and st0 != "hidden" and len(p) == len(p0):
                s = max((abs(a - b) for a, b in zip(p, p0)), default=0)
                if s > groesst:
                    groesst, wer = s, k
            vorher[k] = (p, st)
        erg["sprung"].append(groesst)
        erg["wer"].append(wer)
        erg["ente"].append(tb.ente_x)
        erg["ta"].append(ta)
        erg["echt"].append(jetzt - 1000.0)
        erg["aufrufe"].append(cv.aufrufe)
        erg["flaeche"].append(cv.flaeche())
    erg["neu_angelegt"] = cv.angelegt - ang0
    erg["geloescht"] = cv.geloescht
    return erg


def mit_haengern(n=600, takt=0.04, jitter=0.006, haenger=((150, 0.3), (300, 2.0), (450, 6.0)), saat=3):
    r = random.Random(saat)
    t = [max(0.005, takt + r.uniform(-jitter, jitter)) for _ in range(n)]
    for i, d in haenger:
        t[i] = d
    return t


# ---------------- 1. Uhr allein ----------------
u = teich.Uhr(0.0)
echt, ta_l = 0.0, []
for d in mit_haengern():
    echt += d
    ta_l.append(u.schritt(echt))
schritte = [b - a for a, b in zip(ta_l, ta_l[1:])]
pruef(f"Uhr: höchstens {teich.SCHRITT_MAX:.2f} s Animationszeit je Bild (größter Schritt {max(schritte):.3f} s)",
      max(schritte) <= teich.SCHRITT_MAX + 1e-9, max(schritte))
pruef("Uhr: läuft nie rückwärts", min(schritte) >= 0, min(schritte))

# ---------------- 2. Sprung je Bild (Ente und alle anderen Figuren) ----------------
alle_ergebnisse = {}
for (W, H) in ((800, 480), (1280, 720)):
    for name, kinds, lvl in (("still", (), 0.0), ("alle Effekte", ("reverb", "delay", "mod", "grain"), 0.0),
                             ("Musik", ("reverb", "mod"), 0.6), ("Freeze", ("reverb",), 0.0)):
        takt = teich.BILD_S_TON if lvl > 0.05 else teich.BILD_S
        e = lauf(W, H, mit_haengern(takt=takt), kinds=kinds, lvl=lvl, frozen=(name == "Freeze"))
        alle_ergebnisse[(W, H, name)] = e
        ente_spr = [abs(b - a) for a, b in zip(e["ente"], e["ente"][1:])]
        i_max = max(range(len(e["sprung"])), key=lambda i: e["sprung"][i])
        pruef(f"{W}x{H} {name}: Ente höchstens 4 px je Bild, auch nach Hängern von 0,3/2/6 s (größter {max(ente_spr):.2f} px)",
              max(ente_spr) <= 4.0, max(ente_spr))
        pruef(f"{W}x{H} {name}: keine Figur springt mehr als 4 px je Bild (größter {e['sprung'][i_max]:.0f} px: {e['wer'][i_max]})",
              e["sprung"][i_max] <= 4.0, (e["sprung"][i_max], e["wer"][i_max], i_max))
        pruef(f"{W}x{H} {name}: nach dem ersten Bild nichts neu angelegt, nichts gelöscht "
              f"({e['neu_angelegt']} neu, {e['geloescht']}× gelöscht)", e["neu_angelegt"] == 0 and e["geloescht"] == 0,
              (e["neu_angelegt"], e["geloescht"]))

# ---------------- 3. Gleichmäßigkeit ----------------
e = lauf(800, 480, [teich.BILD_S] * 300)
d_ta = [b - a for a, b in zip(e["ta"], e["ta"][1:])]
pruef(f"pünktliche Bilder: Animationszeit rückt gleichmäßig vor (Streuung {statistics.pstdev(d_ta) * 1000:.3f} ms)",
      statistics.pstdev(d_ta) < 1e-6, statistics.pstdev(d_ta))
e = alle_ergebnisse[(800, 480, "still")]
for i_h, dauer in ((300, 2.0),):
    rueck = [e["echt"][i] - e["ta"][i] for i in range(len(e["ta"]))]
    pruef(f"Hänger {dauer} s: Rückstand direkt danach höchstens {dauer:.1f} s ({rueck[i_h]:.2f} s)", rueck[i_h] <= dauer, rueck[i_h])
    pruef(f"Hänger {dauer} s: weich nachgeholt – 140 Bilder später wieder im Gleichschritt (Rückstand {rueck[i_h + 140]:.3f} s)",
          rueck[i_h + 140] < rueck[i_h] * 0.2, rueck[i_h + 140])
# Gegenprobe: so lief es bis 11.01 – Lage streng nach der Uhr → der Test hätte den Sprung erkannt
alt = [teich.ente(t_, 1280, 720)[0] for t_ in e["echt"]]
alt_spr = max(abs(b - a) for a, b in zip(alt, alt[1:]))
pruef(f"Gegenprobe: Lage streng nach der Uhr hätte nach dem Hänger {alt_spr:.0f} px gesprungen (erkannt)", alt_spr > 20, alt_spr)

# ---------------- 4. Last je Bild ----------------
for (W, H, name), e in sorted(alle_ergebnisse.items()):
    f = e["flaeche"]
    q95 = sorted(f)[int(len(f) * 0.95)]
    grenze = {"still": 0.15, "Freeze": 1.01}.get(name, 0.45)     # Freeze: die Kristalle wachsen 6 s lang aus allen Ecken
    print(f"     {W}x{H} {name}: Tk-Aufrufe je Bild mittel {statistics.mean(e['aufrufe']):.0f} · neu zu zeichnen mittel "
          f"{100 * statistics.mean(f):.0f} % p95 {100 * q95:.0f} % · Rechnen mittel {statistics.mean(e['ms']):.2f} ms")
    pruef(f"{W}x{H} {name}: neu zu zeichnende Fläche im Mittel unter {100 * grenze:.0f} % des Schirms "
          f"({100 * statistics.mean(f):.0f} %; bis 11.01: 46–100 %)", statistics.mean(f) < grenze, statistics.mean(f))
    pruef(f"{W}x{H} {name}: im Mittel höchstens 80 Tk-Aufrufe je Bild ({statistics.mean(e['aufrufe']):.0f})",
          statistics.mean(e["aufrufe"]) <= 80, statistics.mean(e["aufrufe"]))
    pruef(f"{W}x{H} {name}: Rechnen je Bild im Mittel unter 4 ms ({statistics.mean(e['ms']):.2f} ms)",
          statistics.mean(e["ms"]) < 4.0, statistics.mean(e["ms"]))
e = alle_ergebnisse[(800, 480, "still")]
ruhig = sum(1 for a in e["aufrufe"] if a == 0)
print(f"     still: {ruhig} von {len(e['aufrufe'])} Bildern ganz ohne Tk-Aufruf")
pruef("Takt: 25 Bilder/s in der Stille, 15 Bilder/s, wenn Musik läuft (Ton hat Vorrang)",
      abs(1 / teich.BILD_S - 25) < 0.5 and abs(1 / teich.BILD_S_TON - 15) < 0.5)

# Canvas zwischendurch geleert (andere Seite) → alles wieder angelegt, kein Fehler
cv = Leinwand(800, 480)
tb = teich.Teich(800, 480)
tb.bild(cv, 1.0)
cv.delete("all")
tb.bild(cv, 1.04)
pruef("Canvas geleert: Teich legt sich neu an", len(cv.fig) == len(tb.ids) and len(cv.fig) > 50, len(cv.fig))
pruef("kein Blau im Teich (alle Farben warm/grün)",
      all(not (int(c[5:7], 16) > int(c[1:3], 16) + 20 and int(c[5:7], 16) > int(c[3:5], 16) + 20)
          for _, _, o in cv.fig.values() for c in (o.get("fill"), o.get("outline")) if isinstance(c, str) and len(c) == 7))

# ---------------- 5. Ruhig = Stille, Bewegung = Musik (11.74) ----------------
def strecke(musik, kinds=("reverb", "delay", "mod", "grain"), n=250):
    cv_ = Leinwand(800, 480)
    tb_ = teich.Teich(800, 480)
    j = 50.0
    tb_.bild(cv_, j, musik=musik, kinds=kinds, lvl=0.5 if musik else 0.0, tempo=120)
    xs = []
    for _ in range(n):
        j += teich.BILD_S
        tb_.bild(cv_, j, musik=musik, kinds=kinds, lvl=0.5 if musik else 0.0, tempo=120)
        xs.append(tb_.ente_x)
    sichtbar = sum(1 for k, i in tb_.ids.items() if k.startswith(("ring", "puls", "mod", "funke")) and cv_.fig[i][2].get("state") != "hidden")
    return sum(abs(b - a) for a, b in zip(xs, xs[1:])), sichtbar, tb_


weg_still, eff_still, _ = strecke(False)
weg_musik, eff_musik, _ = strecke(True)
pruef(f"Stille: die Ente treibt nur sacht ({weg_still:.0f} px in 10 s, mit Musik {weg_musik:.0f} px)",
      weg_still < weg_musik * 0.25 and weg_still > 0, (weg_still, weg_musik))
pruef(f"Stille: keine Effekt-Bilder (Ringe, Pulse, Modulation, Funken: {eff_still} sichtbar, mit Musik {eff_musik})",
      eff_still == 0 and eff_musik > 0, (eff_still, eff_musik))
cv = Leinwand(800, 480)
tb = teich.Teich(800, 480)
j = 10.0
tb.bild(cv, j, musik=False)
for _ in range(40):
    j += teich.BILD_S
    tb.bild(cv, j, musik=False)
x_vor = []
for _ in range(120):                                          # Musik setzt ein: in gut einer Sekunde wieder lebendig, ohne Sprung
    j += teich.BILD_S_TON
    tb.bild(cv, j, musik=True)
    x_vor.append(tb.ente_x)
spr = max(abs(b - a) for a, b in zip(x_vor, x_vor[1:]))
pruef(f"Musik setzt ein: die Szene wird weich schneller (Tempo {tb.lauf:.2f}, größter Schritt der Ente {spr:.2f} px)",
      tb.lauf > 0.95 and spr <= 4.0, (tb.lauf, spr))

# ---------------- 6. Ganz still = seltener zeichnen (Leerlauf-Last, Dez. 2026) ----------------
_, _, tb_still = strecke(False)
_, _, tb_ton = strecke(True)
tb_ton.lauf = 0.6                                   # gerade im Übergang: Musik hörte eben auf, Szene wird langsamer
pruef(f"Stille eingependelt: {1 / tb_still.takt_s(False):.0f} Bilder/s (Übergang {1 / tb_ton.takt_s(False):.0f}, Musik {1 / tb_still.takt_s(True):.0f})",
      abs(tb_still.takt_s(False) - teich.BILD_S_STILL) < 1e-9 and tb_ton.takt_s(False) == teich.BILD_S
      and tb_still.takt_s(True) == teich.BILD_S_TON and 10 <= 1 / teich.BILD_S_STILL <= 13)

print("Ruhebild-Test:", "alles gut" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
