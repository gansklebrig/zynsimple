# -*- coding: utf-8 -*-
"""ZynSimple – Weiterleitung auf dj/sicher_schreiben.py (die eine Quelle für sicheres Lesen und Schreiben gemeinsamer Dateien).

Auf dem Gerät liegen Mischpult und DJ-Teil nebeneinander (install.sh):
    /zynthian/zynthian-my-data/zynsimple/zynsimple/   ← dieses Paket
    /zynthian/zynthian-my-data/zynsimple/dj/          ← sicher_schreiben.py
Das Modul wird per Dateipfad geladen und unter dem Namen „sicher_schreiben“ eingetragen – so benutzen Mischpult und die
DJ-Module, die das Mischpult lädt (tastenbelegung.py, kombis.py …), dasselbe Modul und dieselben Sperren.

Benutzen:  from . import sicher;  sicher.json_lesen(pfad, {}) · sicher.json_aendern(pfad, fn, zeitgrenze=0.3) · …
Im Tk-Faden nur lesen; schreiben über hintergrund.schreiben(pfad, lambda: sicher.…) oder mit kurzer Sperr-Zeitgrenze.

Fehlt dj/sicher_schreiben.py (sollte nie sein), springt ein kleiner Notbehelf ein, damit das Mischpult trotzdem startet.
"""
import importlib.util
import json
import logging
import os
import sys

log = logging.getLogger("zynsimple")

PFAD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dj", "sicher_schreiben.py")


def _laden():
    mod = sys.modules.get("sicher_schreiben")
    if mod is not None:
        return mod
    spec = importlib.util.spec_from_file_location("sicher_schreiben", PFAD)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.modules["sicher_schreiben"] = mod
    return mod


try:
    _mod = _laden()
except Exception as _e:                                     # Notbehelf – nur, damit nichts am Start scheitert
    log.error(f"ZynSimple: dj/sicher_schreiben.py nicht ladbar ({_e}) – Notbehelf ohne Sperre")
    _mod = None

    def json_lesen(pfad, vorgabe=None):
        for p in (pfad, pfad + ".bak"):
            try:
                with open(p, encoding="utf-8") as f:
                    return json.load(f)
            except FileNotFoundError:
                if p == pfad:
                    return vorgabe
            except (OSError, ValueError):
                pass
        return vorgabe

    def datei_schreiben(pfad, inhalt, rechte=None, sichern=True, pruefen=None):
        if isinstance(inhalt, str):
            inhalt = inhalt.encode("utf-8")
        tmp = pfad + ".zs.tmp"
        with open(tmp, "wb") as f:
            f.write(inhalt)
            f.flush()
            os.fsync(f.fileno())
        if rechte is not None:
            os.chmod(tmp, rechte)
        os.replace(tmp, pfad)

    def json_schreiben(pfad, daten, einrueckung=None, ascii=False, rechte=None, sichern=True):
        datei_schreiben(pfad, json.dumps(daten, ensure_ascii=ascii, indent=einrueckung), rechte=rechte)
        return daten

    def json_aendern(pfad, funktion, vorgabe=None, zeitgrenze=3.0, **schreib_optionen):
        daten = json_lesen(pfad, vorgabe() if callable(vorgabe) else vorgabe)
        neu = funktion(daten)
        if neu is not None:
            daten = neu
        return json_schreiben(pfad, daten, **schreib_optionen)

    class _KeineSperre:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def sperre(pfad, zeitgrenze=3.0):
        return _KeineSperre()
else:
    json_lesen = _mod.json_lesen
    json_schreiben = _mod.json_schreiben
    json_aendern = _mod.json_aendern
    datei_schreiben = _mod.datei_schreiben
    sperre = _mod.sperre
