# -*- coding: utf-8 -*-
"""zynsimple.dj._dj_modul: zwei Fäden laden dasselbe dj-Modul gleichzeitig → beide bekommen das fertige Modul
(8.12.2026, Tasten-Test: „partially initialized module 'wlan_ap' has no attribute 'DATEI'“)."""
import os, sys, tempfile, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zynsimple import dj

fehler = []
def pruef(t, ok, info=""):
    print(("ok   " if ok else "FEHLER ") + t + ("" if ok else f"  ({info})"))
    ok or fehler.append(t)

d = tempfile.mkdtemp()
open(os.path.join(d, "langsam_zs_test.py"), "w").write("import time\ntime.sleep(0.4)\nDATEI = 'fertig'\n")
dj._DJ_ORDNER = d
erg = []
def holen():
    try:
        erg.append(getattr(dj._dj_modul("langsam_zs_test"), "DATEI", None))
    except Exception as e:
        erg.append(repr(e))
fs = [threading.Thread(target=holen) for _ in range(4)]
[f.start() for f in fs]
[f.join() for f in fs]
pruef("Vier Fäden gleichzeitig: alle bekommen das fertige Modul", erg == ["fertig"] * 4, erg)
print("dj-Modul-Faden-Test: " + (f"{len(fehler)} FEHLER" if fehler else "alles in Ordnung"))
sys.exit(1 if fehler else 0)
