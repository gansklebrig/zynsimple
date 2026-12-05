# -*- coding: utf-8 -*-
"""ZynSimple (Mischpult) – Zugang zur gemeinsamen Bibliothek zyngemeinsam.

    from . import zg;  m = zg.modul("midi")     # zyngemeinsam.midi oder None (dann bisheriger eigener Weg)

Zuerst das installierte Paket, sonst der Ordner gemeinsam/ neben zynsimple/ (auf dem Gerät und im Repo immer da).
"""
import importlib
import os
import sys

_GEMEINSAM = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "gemeinsam")


def modul(name, mindestens=1):
    try:
        import zyngemeinsam
    except ImportError:
        if os.path.isdir(os.path.join(_GEMEINSAM, "zyngemeinsam")) and _GEMEINSAM not in sys.path:
            sys.path.insert(0, _GEMEINSAM)
        try:
            import zyngemeinsam
        except ImportError:
            return None
    if getattr(zyngemeinsam, "API_VERSION", 0) < mindestens:
        return None
    try:
        return importlib.import_module("zyngemeinsam." + name)
    except Exception:
        return None
