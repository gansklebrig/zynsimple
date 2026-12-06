# -*- coding: utf-8 -*-
"""
ZynSimple – Lade-Bild-Wächter.

Fehler (06.12., mit der neuen Zynthian-Fassung): Das Lade-Bild des Zynthian („Starting User Interface“, „Effekt wird
geladen“, „Synth wird geladen“) blieb stehen, obwohl alles längst fertig geladen war – erst BACK oder eine andere Taste
brachte das Mischpult zurück. Der Zynthian schließt dieses Bild selbst über einen Leerlauf-Rückruf (after_idle) im
Tk-Faden; kommt der nicht dran oder bleibt sein Merker „busy_screen_pending“ hängen, schließt es nie.

Darum schaut ZynSimple jede halbe Sekunde nach: zeigt der Zynthian das Lade-Bild, obwohl er seit 2 s nicht mehr
beschäftigt ist, wird es geschlossen (genau wie der Zynthian es selbst täte: close_screen("loading")). Jeder Fall
steht in ladebild.log (kommt mit der Diagnose mit). Läuft im Tk-Hauptfaden, wartet nie.
"""
import logging
import os
import time

log = logging.getLogger("zynsimple")

TAKT_MS = 500
GNADE_S = 2.0
LOG_NAME = "ladebild.log"


def pruefen(zyngui, jetzt, zustand):
    """→ True, wenn das Lade-Bild jetzt geschlossen werden soll."""
    if getattr(zyngui, "current_screen", None) != "loading":
        zustand["seit"] = None
        return False
    try:
        if zyngui.state_manager.is_busy():
            zustand["seit"] = None
            return False
    except Exception:
        return False
    if zustand.get("seit") is None:
        zustand["seit"] = jetzt
        return False
    return jetzt - zustand["seit"] >= GNADE_S


def schliessen(zyngui, ordner, zustand):
    titel = ""
    try:
        titel = str(getattr(zyngui.screens["loading"], "title", "") or "")
    except Exception:
        pass
    try:
        zyngui.busy_screen_pending = False          # falls der Merker des Zynthian hängen blieb
    except Exception:
        pass
    zyngui.close_screen("loading")
    zustand["seit"] = None
    zustand["anzahl"] = zustand.get("anzahl", 0) + 1
    log.warning(f"ZynSimple: Lade-Bild stand nach dem Laden noch – geschlossen ({titel})")
    try:
        with open(os.path.join(ordner, LOG_NAME), "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} Lade-Bild stand {GNADE_S:.0f} s nach dem Laden noch "
                    f"(„{titel}“) – geschlossen · {zustand['anzahl']}. Mal seit dem Start\n")
    except OSError:
        pass


def starten(zyngui, tk_root, ordner):
    zustand = {"seit": None, "anzahl": 0}

    def takt():
        try:
            if pruefen(zyngui, time.monotonic(), zustand):
                schliessen(zyngui, ordner, zustand)
        except Exception as e:
            log.debug(f"ZynSimple: Lade-Bild-Wächter: {e}")
        tk_root.after(TAKT_MS, takt)

    tk_root.after(TAKT_MS, takt)
    return zustand
