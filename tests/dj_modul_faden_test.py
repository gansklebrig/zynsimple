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

# ---- 11.70: Der Tk-Faden wartet nie auf das erste Laden eines dj-Moduls (Gerät 13.12.2026: „⇄ Apps“ → Adresse der
#      Zentrale → dj/lan.py wurde im Tk-Faden geladen, übersetzt und auf die Karte geschrieben → 10,8 s Hänger)
import time  # noqa: E402
open(os.path.join(d, "lan.py"), "w").write("import time\ntime.sleep(1.0)\ndef bevorzugte_ip(ip):\n    return '1.2.3.4'\n")
sys.modules.pop("lan", None)
t0 = time.time()
m = dj._dj_modul_wenn_da("lan")
pruef("Anzeige fragt nach einem noch nicht geladenen Modul: sofort „noch nicht da“", m is None and time.time() - t0 < 0.3,
      f"{m} nach {time.time() - t0:.2f} s")
from zynsimple import settings as st  # noqa: E402
t0 = time.time()
a = st.address({"web_port": 8090})
pruef("Adresse im Haupt-Faden (Tk): kommt sofort, auch wenn dj/lan.py noch lädt", time.time() - t0 < 0.5 and a.get("ip") != "1.2.3.4",
      f"{time.time() - t0:.2f} s")
f = dj._vorlade["faden"]
f is not None and f.join(5)
pruef("… geladen wird im Hintergrund (Faden zs-vorladen), danach ist das Modul da",
      dj._dj_modul_wenn_da("lan") is not None and st.address({"web_port": 8090}).get("ip") == "1.2.3.4")
erg2 = []
sys.modules.pop("lan", None)
tn = threading.Thread(target=lambda: erg2.append(st.address({"web_port": 8090}).get("ip")))
tn.start()
tn.join(5)
pruef("andere Fäden (Handy-Seite) warten wie bisher auf das Modul", erg2 == ["1.2.3.4"], erg2)
for n in ("eins_zs_test", "zwei_zs_test"):
    open(os.path.join(d, n + ".py"), "w").write("WERT = 7\n")
dj.vorladen(("eins_zs_test", "zwei_zs_test", "gibt_es_nicht_zs_test")).join(5)
pruef("Vorladen: mehrere Module nacheinander, ein fehlendes stört nicht",
      "eins_zs_test" in sys.modules and "zwei_zs_test" in sys.modules and "gibt_es_nicht_zs_test" not in sys.modules)
_inst = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "install.sh"), encoding="utf-8").read()
pruef("install.sh übersetzt auch dj/ vor (sonst schreibt die Oberfläche beim ersten Laden selbst auf die Karte)",
      'compileall' in _inst and '"$DEST/dj"' in _inst)
_kern = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zynsimple", "core.py"), encoding="utf-8").read()
pruef("Oberfläche lädt die dj-Module beim Start im Hintergrund vor", "vorladen(" in _kern)
print("dj-Modul-Faden-Test: " + (f"{len(fehler)} FEHLER" if fehler else "alles in Ordnung"))
sys.exit(1 if fehler else 0)
