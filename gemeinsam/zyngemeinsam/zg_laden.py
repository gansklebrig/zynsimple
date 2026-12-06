# -*- coding: utf-8 -*-
"""
zyngemeinsam/zg_laden.py – die gemeinsame Bibliothek sicher laden: installierte Fassung ODER Ersatzkopie der App,
immer die neuere. Diese Datei hängt von nichts im Paket ab und wird OHNE das Paket geladen (nach Pfad).

Jede App bringt eine Ersatzkopie der Bibliothek mit (<app>/zyngemeinsam_ersatz/zyngemeinsam/, beim Bauen aus
gansklebrig/zynsimple:gemeinsam/zyngemeinsam kopiert) und lädt dann IMMER die neuere der beiden:

    import importlib.util, os
    ERSATZ = os.path.join(HIER, "zyngemeinsam_ersatz")
    def _zg_laden(mindest_api):
        for p in ("/usr/local/lib/zyngemeinsam/zyngemeinsam/zg_laden.py", os.path.join(ERSATZ, "zyngemeinsam", "zg_laden.py")):
            try:
                spec = importlib.util.spec_from_file_location("zg_laden", p)
                m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
                return m.laden(mindest_api, ERSATZ)
            except Exception:
                continue
        return None
    zg = _zg_laden(2)
    if zg is None:
        …                                  # eigener, bisheriger Weg (Bibliothek fehlt oder ist zu alt)
    else:
        from zyngemeinsam import midiweg, zustand, auftritt

Regeln:
  • Kandidaten: die installierte Bibliothek (/usr/local/lib/zyngemeinsam, kommt mit ZynSimple und aktualisiert sich
    vor den Apps) und die Ersatzkopie der App. Gewählt wird die höchste VERSION, die mindestens mindest_api kann.
  • Gelesen wird nur VERSION und API_VERSION (Text), nichts ausgeführt, bevor die Wahl steht.
  • Ist zyngemeinsam schon geladen (anderer Teil der App), wird nichts getauscht – nur die API geprüft.
  • Nur Standardbibliothek; wirft nie.
"""
import importlib
import os
import re
import sys

INSTALLIERT = os.environ.get("ZG_ZIEL", "/usr/local/lib/zyngemeinsam")


def _ver(s):
    try:
        return tuple(int(x) for x in str(s).strip().lstrip("v").split("."))
    except ValueError:
        return (0,)


def kandidat(wurzel):
    """wurzel enthält den Ordner zyngemeinsam/ → {"wurzel", "version", "api"} oder None"""
    paket = os.path.join(wurzel or "", "zyngemeinsam")
    try:
        with open(os.path.join(paket, "__init__.py"), encoding="utf-8") as f:
            m = re.search(r"^API_VERSION\s*=\s*(\d+)", f.read(), re.M)
    except OSError:
        return None
    if not m:
        return None
    try:
        with open(os.path.join(paket, "VERSION"), encoding="utf-8") as f:
            version = f.read().strip() or "0"
    except OSError:
        version = "0"
    return {"wurzel": wurzel, "version": version, "api": int(m.group(1))}


def wahl(mindest_api=1, ersatz_pfad=None, installiert=None):
    """→ der Kandidat, der geladen würde (oder None)"""
    ks = [k for k in (kandidat(installiert or INSTALLIERT), kandidat(ersatz_pfad)) if k and k["api"] >= mindest_api]
    if not ks:
        return None
    return max(ks, key=lambda k: (_ver(k["version"]), k["wurzel"] == (installiert or INSTALLIERT)))


def laden(mindest_api=1, ersatz_pfad=None, installiert=None):
    """→ das Modul zyngemeinsam (die neuere passende Fassung) oder None"""
    try:
        schon = sys.modules.get("zyngemeinsam")
        if schon is not None:
            return schon if getattr(schon, "API_VERSION", 0) >= mindest_api else None
        k = wahl(mindest_api, ersatz_pfad, installiert)
        if k is None:
            return None
        for p in (installiert or INSTALLIERT, ersatz_pfad):
            while p and p in sys.path:
                sys.path.remove(p)
        sys.path.insert(0, k["wurzel"])
        importlib.invalidate_caches()
        m = importlib.import_module("zyngemeinsam")
        return m if getattr(m, "API_VERSION", 0) >= mindest_api else None
    except Exception:
        return None
