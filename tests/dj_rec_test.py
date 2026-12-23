#!/usr/bin/env python3
"""DJ-Pult: REC 5 s halten = Set-Aufnahme an/aus (dj/rec_halten.py) – mit simulierter Zeit, ohne Gerät und ohne Mixxx.
Prüft: 4,9 s nichts, 5 s genau einmal, Abbruch durch Loslassen/andere Taste/Regler, Hinweisleiste mit Fortschritt,
REC-Licht (füllt sich, blinkt, pulsiert), Dauertest sperrt, Zufallsfolgen; und dass der DJ-Helfer REC nicht mehr direkt an
Mixxx gibt."""
import os
import random
import sys

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WURZEL, "dj"))
sys.path.insert(0, os.path.join(WURZEL, "gemeinsam"))
import rec_halten  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"), flush=True)
    fehler += 0 if ok else 1


UHR = [10.0]
aus = []
hud = []
darf = [True]
ADMIN = [False]
r = rec_halten.RecHalten(lambda: aus.append(UHR[0]), hud=hud.append, darf=lambda: darf[0], uhr=lambda: UHR[0],
                         partner=lambda: ADMIN[0])
pruef("HalteTaste aus der Bibliothek geladen", r.ht is not None and r.ht.sekunden == 5.0)
# REC allein (ohne ADMIN) nimmt nie auf – auch nicht nach 6 s (seit 11.21)
r.druck("REC")
for _ in range(120):
    UHR[0] += 0.05
    r.tick()
pruef("REC allein 6 s: keine Aufnahme, Hinweis ADMIN + REC", r.los() == "abgebrochen" and not aus and "ADMIN + REC" in hud[-1],
      (aus, hud[-1:]))
hud.clear()
ADMIN[0] = True                                       # ab hier hält ADMIN


def halten(sek, schritt=0.05, andere_bei=None, regler_bei=None):
    t0 = UHR[0]
    r.druck("REC")
    led = []
    while UHR[0] - t0 < sek - 1e-9:
        UHR[0] = min(t0 + sek, UHR[0] + schritt)
        if andere_bei is not None and UHR[0] - t0 >= andere_bei:
            r.andere("PLAY")
            andere_bei = None
        if regler_bei is not None and UHR[0] - t0 >= regler_bei:
            r.andere(None)
            regler_bei = None
        led.append(r.tick())
    return r.los(), led


erg, led = halten(4.9)
pruef("4,9 s gehalten: keine Aufnahme, abgebrochen", erg == "abgebrochen" and not aus, (erg, aus))
voll = [c for c in led if c is not None]
pruef("REC-Licht füllt sich von matt zu hellem Rot (ohne Blau)", voll and voll[0][0] < 60 and voll[-1][0] > 200
      and all(b[0] >= a[0] for a, b in zip(voll, voll[1:])) and all(c[2] <= c[0] for c in voll), voll[:3] + voll[-2:])
pruef("Hinweisleiste: Balken + „weiter halten → Aufnahme starten (1 s)“",
      any("▰" in h and "weiter halten → Aufnahme starten (1 s)" in h for h in hud), hud[-3:])
pruef("Hinweis nur bei Änderung (nicht 30 × je Sekunde)", len(hud) < 40, len(hud))
pruef("zu früh losgelassen: Hinweis", "zu früh" in hud[-1], hud[-1])
hud.clear()
UHR[0] += 10
erg, led = halten(5.0)
pruef("5 s gehalten: Aufnahme genau einmal", erg == "fertig" and len(aus) == 1, (erg, aus))
pruef("Hinweis „Aufnahme startet“", any("Aufnahme startet" in h for h in hud), hud[-2:])
blink = []
for _ in range(6):
    UHR[0] += 0.05
    blink.append(r.tick())
pruef("REC blinkt beim Auslösen", (0, 0, 0) in blink and any(c and c[0] > 200 for c in blink), blink)
r.laeuft = True
UHR[0] += 2
puls = {r.tick(UHR[0] + i * 0.1) for i in range(12)}
pruef("REC pulsiert bei laufender Aufnahme", len(puls) > 4 and None not in puls, puls)
r.laeuft = False
pruef("ohne Halten, ohne Aufnahme: Mixxx-Farbe (None)", r.tick() is None)
UHR[0] += 10
erg, _ = halten(7.0)
pruef("7 s gehalten: trotzdem nur einmal", erg == "fertig" and len(aus) == 2)
UHR[0] += 10
erg, _ = halten(6.0, andere_bei=2.0)
pruef("andere Taste während des Haltens: abgebrochen, nichts", erg == "abgebrochen" and len(aus) == 2, erg)
UHR[0] += 10
erg, _ = halten(6.0, regler_bei=1.0)
pruef("Regler während des Haltens: abgebrochen, nichts", erg == "abgebrochen" and len(aus) == 2, erg)
UHR[0] += 10
r.druck("REC")
pruef("REC selbst bricht sich nicht ab", r.andere("REC") is False)
UHR[0] += 0.2
pruef("antippen: nichts, Hinweis „ADMIN + REC 5 s halten“", r.los() == "antippen" and len(aus) == 2 and "ADMIN + REC 5 s halten" in hud[-1])
darf[0] = False
UHR[0] += 10
erg, _ = halten(5.5)
pruef("Dauertest: keine Aufnahme", len(aus) == 2 and "Dauertest" in hud[-2] + hud[-1], hud[-2:])
darf[0] = True

# Zufall: nur 5 s am Stück ohne andere Taste nimmt auf
rnd = random.Random(3)
erwartet = len(aus)
for _ in range(1500):
    UHR[0] += rnd.uniform(0.1, 3)
    sek = rnd.choice([0.05, 0.3, 0.44, 1, 2.5, 4.9, 4.99, 5.0, 5.3, 9])
    a = rnd.choice([None, None, rnd.uniform(0, sek)])
    erg, _ = halten(sek, schritt=rnd.choice([0.008, 0.03, 0.1]), andere_bei=a)
    if sek >= 5.0 and (a is None or a >= 5.0):
        erwartet += 1
    if len(aus) != erwartet:
        break
pruef("Zufall (1500 Folgen): Aufnahme nur nach 5 s am Stück", len(aus) == erwartet, (len(aus), erwartet))

# Der DJ-Helfer gibt REC nicht mehr an Mixxx, sondern an rec_halten
q = open(os.path.join(WURZEL, "dj", "dj-helfer.py"), encoding="utf-8").read()
pruef("dj-helfer: REC und Hotkey „aufnahme“ gehen durch RecHalten",
      'if n == "REC":' in q and "rec.druck(" in q and 'if e[1] == "aufnahme":' in q and "rec.andere(" in q
      and "leds.ueber_setzen(" in q)
pruef("dj-helfer: nach ADMIN + REC öffnet das Loslassen von ADMIN kein Menü",
      '{"MENU", "REC"} <= {TASTEN.get(i_ - 3) for i_ in seit}' in q and 'kombi_benutzt.add("MENU")' in q)
js = open(os.path.join(WURZEL, "dj", "mixxx", "Zynthian-V5-ZynSimple.js"), encoding="utf-8").read()
teil = js.split("case N.REC:", 1)[1].split("return;", 1)[0]
pruef("Mixxx: REC-Note allein schaltet keine Aufnahme mehr", "toggle_recording" not in teil, teil)

print("DJ-REC-Test: " + ("alles in Ordnung" if not fehler else f"{fehler} FEHLER"))
sys.exit(1 if fehler else 0)
