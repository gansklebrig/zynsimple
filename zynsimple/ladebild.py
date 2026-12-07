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

Zweiter Fehler (07.12., „hört nie auf zu rechnen“ beim Effekt zuschalten/entfernen und Spur löschen): Der Zynthian
setzt in add_processor / remove_processor / add_chain / remove_chain einen Beschäftigt-Merker und nimmt ihn am Ende
wieder weg – aber ohne try/finally. Fliegt unterwegs eine Ausnahme, bleibt der Merker für immer stehen: is_busy() ist
dauerhaft wahr, das Lade-Bild kommt immer wieder (BACK schließt es nur kurz), und ZynSimple fasst keine Spur mehr an
(zynthian_bereit()). Darum: steht NUR so ein Umbau-Merker, und ist seit VERWAIST_S kein Faden mehr im Umbau-Code des
Zynthian (add_processor … in der Kettenverwaltung – geprüft an den Stapeln aller Fäden), ist der Merker verwaist → end_busy().
Echte, lange Umbauten (ein Faden steckt noch drin) und Snapshot-Laden werden nie angefasst.
"""
import logging
import os
import sys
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


# Umbau-Merker des Zynthian ohne try/finally (zyngine/zynthian_chain_manager.py, Vangelis)
UMBAU_MERKER = frozenset(("add_processor", "remove_processor", "add_chain", "remove_chain"))
# eigene Merker von ZynSimple (immer in finally beendet) – stehen sie daneben, ist der Fall trotzdem eindeutig
EIGENE_MERKER = frozenset(("zynsimple_fx", "zynsimple_synth", "zynsimple_handpan"))
UMBAU_CODE = "zynthian_chain_manager"       # nur hier: Engines haben eigene Dauer-Fäden (jalv proc_poll …)
VERWAIST_S = 4.0


def jemand_baut_um(frames=None):
    """Steckt gerade irgendein Faden im Umbau-Code des Zynthian? (nur Stapel lesen, wartet nie)"""
    frames = sys._current_frames() if frames is None else frames
    for f in frames.values():
        while f is not None:
            if f.f_code.co_name in UMBAU_MERKER and UMBAU_CODE in f.f_code.co_filename:
                return True
            f = f.f_back
    return False


def verwaist(zyngui, jetzt, zustand, frames=None):
    """→ Liste verwaister Umbau-Merker (seit VERWAIST_S niemand mehr im Umbau-Code), sonst []."""
    try:
        busy = set(getattr(zyngui.state_manager, "busy", None) or ())
    except Exception:
        return []
    merker = busy & UMBAU_MERKER
    if not merker or (busy - UMBAU_MERKER - EIGENE_MERKER) or jemand_baut_um(frames):
        zustand["verwaist_seit"] = None
        return []
    if zustand.get("verwaist_seit") is None:
        zustand["verwaist_seit"] = jetzt
        return []
    if jetzt - zustand["verwaist_seit"] < VERWAIST_S:
        return []
    return sorted(merker)


HAENGT_S = 30.0


def umbau_haengt(zyngui, jetzt, zustand, ordner, frames=None):
    """Steckt ein Faden seit HAENGT_S in einem Umbau des Zynthian? Einmal je Fall alle Stapel ins Protokoll – damit
    man beim nächsten Mal sieht, worauf er wartet (der Tk-Faden läuft dabei weiter, darum meldet der Hänger-Wächter
    nichts). Ändert nichts."""
    frames = sys._current_frames() if frames is None else frames
    if not jemand_baut_um(frames):
        zustand["umbau_seit"], zustand["umbau_gemeldet"] = None, False
        return False
    if zustand.get("umbau_seit") is None:
        zustand["umbau_seit"] = jetzt
    if zustand.get("umbau_gemeldet") or jetzt - zustand["umbau_seit"] < HAENGT_S:
        return False
    zustand["umbau_gemeldet"] = True
    import traceback
    import threading
    namen = {t.ident: t.name for t in threading.enumerate()}
    try:
        busy = sorted(getattr(zyngui.state_manager, "busy", None) or ())
    except Exception:
        busy = []
    zeilen = [f"{time.strftime('%Y-%m-%d %H:%M:%S')} Umbau des Zynthian läuft seit {HAENGT_S:.0f} s (Merker {busy}) – Stapel:"]
    for ident, f in frames.items():
        zeilen.append(f"  --- Faden {namen.get(ident, ident)}")
        zeilen += ["    " + z.rstrip() for z in "".join(traceback.format_stack(f)[-14:]).splitlines()]
    log.warning(f"ZynSimple: Umbau des Zynthian hängt seit {HAENGT_S:.0f} s – Stapel in {LOG_NAME}")
    try:
        with open(os.path.join(ordner, LOG_NAME), "a", encoding="utf-8") as fh:
            fh.write("\n".join(zeilen) + "\n")
    except OSError:
        pass
    return True


def merker_aufraeumen(zyngui, ordner, zustand, merker):
    sm = zyngui.state_manager
    for m in merker:
        try:
            sm.end_busy(m)
        except Exception:
            pass
    zustand["verwaist_seit"] = None
    zustand["merker"] = zustand.get("merker", 0) + 1
    text = (f"Beschäftigt-Merker {', '.join(merker)} blieb nach einem Fehler im Zynthian stehen (kein Faden mehr im "
            f"Umbau) – entfernt · {zustand['merker']}. Mal seit dem Start")
    log.warning("ZynSimple: " + text)
    try:
        with open(os.path.join(ordner, LOG_NAME), "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")
    except OSError:
        pass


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
            frames = sys._current_frames()
            m = verwaist(zyngui, time.monotonic(), zustand, frames)
            if m:
                merker_aufraeumen(zyngui, ordner, zustand, m)
            umbau_haengt(zyngui, time.monotonic(), zustand, ordner, frames)
        except Exception as e:
            log.debug(f"ZynSimple: Merker-Wächter: {e}")
        try:
            if pruefen(zyngui, time.monotonic(), zustand):
                schliessen(zyngui, ordner, zustand)
        except Exception as e:
            log.debug(f"ZynSimple: Lade-Bild-Wächter: {e}")
        tk_root.after(TAKT_MS, takt)

    tk_root.after(TAKT_MS, takt)
    return zustand
