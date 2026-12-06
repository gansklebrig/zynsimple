# -*- coding: utf-8 -*-
"""ZynSimple – LAN: steckt seit 10.88 in der gemeinsamen Bibliothek (zyngemeinsam.netz_lan), damit Tekk-Maschine,
Bard Hero und jede neue App dieselbe Fassung nutzen. Diese Datei leitet nur weiter: `import lan` liefert genau das
Bibliotheks-Modul (auch Tests, die Werte darin umstellen, stellen sie dort um)."""
import importlib
import importlib.util
import os
import sys

_G = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "gemeinsam")


def _holen():
    try:
        return importlib.import_module("zyngemeinsam.netz_lan")
    except ImportError:
        pass
    if os.path.isdir(os.path.join(_G, "zyngemeinsam")) and "zyngemeinsam" not in sys.modules:
        sys.path.insert(0, _G)
        try:
            return importlib.import_module("zyngemeinsam.netz_lan")
        except ImportError:
            pass
    # ältere installierte Bibliothek ohne dieses Modul: die Datei aus gemeinsam/ einzeln laden
    spec = importlib.util.spec_from_file_location("zg_" + __name__.strip("_"), os.path.join(_G, "zyngemeinsam", "netz_lan.py"))
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m


_m = _holen()
if __name__ == "__main__":
    sys.exit(_m.main(sys.argv) if hasattr(_m, "main") else 2)
sys.modules[__name__] = _m
