# -*- coding: utf-8 -*-
"""Werkzeug (am PC oder in der Test-Action): misst, wie laut jeder Eintrag des Klangteppichs im Klangkern klingt, und
gibt die Ausgleichs-Faktoren für LAUT in zynsimple/klang_katalog.py aus.

    gcc -O2 -DOHNE_JACK -o /tmp/klangkern-probe zynsimple/klang/klangkern.c -lm
    python3 zynsimple/klang/lautheit_messen.py /tmp/klangkern-probe            → druckt LAUT = {...}

Gespielt wird eine feste, handpan-artige Folge (D-Kurd, leise bis kräftig). Ziel: alle Einträge etwa gleich präsent –
gezupfte und Glocken etwas leiser als Flächen, weil sie nur kurz klingen.
"""
import os
import random
import subprocess
import sys
import tempfile

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HIER)))
from zynsimple import klang_katalog as K  # noqa: E402

NOTEN = [50, 57, 58, 60, 62, 64, 65, 67, 69]


def skript(vibe, laut=1.0, dauer=10.0, lautstaerke=0.25, proben=None):
    """proben: Ordner mit vorbereiteten Aufnahmen (klang_proben) – dann spielen die echten Instrumente."""
    z = ["0 R 50 1453", f"0 V {lautstaerke}"]
    bereit = None
    if proben:
        from zynsimple import klang_proben as KP
        bereit = {}
        for k in KP.REIHE:
            bef = KP.lade_befehle(proben, k)
            if bef:
                z += ["0 " + b for b in bef]
                bereit[k] = KP.nummer(k)
    z += ["0 " + b for b in K.befehle(vibe, 0, laut, bereit)]
    z.append("0 " + K.fx_befehl(vibe))
    z.append("0 W 1 0 0 0 0.05")
    r = random.Random(1)
    t = 0.3
    while t < dauer - 3:
        n, v = r.choice(NOTEN), r.randint(50, 120)
        z += [f"{t:.3f} N {n} {v}", f"{t + 0.15:.3f} O {n}"]
        t += r.choice([0.25, 0.5, 0.5, 0.75, 1.0])
    return "\n".join(sorted(z, key=lambda s: float(s.split()[0]))) + "\n"


def messen(probe, vibe, laut=1.0, proben=None):
    d = tempfile.mkdtemp()
    p = os.path.join(d, "b.txt")
    with open(p, "w") as f:
        f.write(skript(vibe, laut, proben=proben))
    o = subprocess.run([probe, "--probe", p, os.path.join(d, "a.wav"), "10"], capture_output=True, text=True,
                       timeout=120).stdout.split()
    return dict(zip(o[0::2], [float(x) for x in o[1::2]]))


def faktor(m):
    if m["RMS"] <= 1e-6 or m["SPITZE"] <= 1e-6:
        return 1.0
    return max(0.15, min(6.0, min(0.16 / m["SPITZE"], 0.03 / m["RMS"])))


if __name__ == "__main__":
    # python3 lautheit_messen.py <klangkern-probe> [<Ordner mit vorbereiteten Aufnahmen>]
    probe = sys.argv[1] if len(sys.argv) > 1 else "/tmp/klangkern-probe"
    proben = sys.argv[2] if len(sys.argv) > 2 else None
    out = {}
    for r in K.RICHTUNGEN:
        for e in r["eintraege"]:
            out[e["name"]] = round(faktor(messen(probe, e, proben=proben)), 2)
    klang = {}
    for k in K.KLANG:
        klang[k] = round(faktor(messen(probe, {"schichten": [K.S(k)]}, proben=proben)), 2)
    nach = "_PROBE" if proben else ""
    print(f"LAUT{nach} = " + repr(out))
    print(f"KLANG_LAUT{nach} = " + repr(klang))
