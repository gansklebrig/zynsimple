# -*- coding: utf-8 -*-
"""ZynSimple – Stellen im Zynthian-Kern, an denen sich Fäden in die Quere kommen. Der Zynthian-Code bleibt unverändert,
alles wird nur zur Laufzeit ummantelt.

1) Bildschirm-Sperre (zyngui.screen_lock) – bildschirm_sperre()
   Tk-Aufrufe aus Nebenfäden warten, bis der Hauptfaden sie ausführt. Hält ein Nebenfaden die Sperre und ruft dabei Tk auf,
   während der Hauptfaden auf genau diese Sperre wartet, stehen beide für immer. show_screen ist seit 11.57 geschützt
   (zynsimple_boot.py), alle anderen Wege (show_keyboard, close_screen, show_info …) waren es nicht:
   Dauertest 24.12.2026, 20:15: Spur umbenennen → show_keyboard wartete auf die Sperre, der Faden „Busy“ hielt sie in
   close_screen und wollte zeichnen → Oberfläche stand 3 Minuten, bis der Test weiterschaltete.
   Jetzt führt der Hauptfaden beim Warten die Tk-Aufrufe der Nebenfäden weiter aus (dooneevent ohne Fenster-, Zeit- und
   Leerlauf-Ereignisse) – der Nebenfaden wird fertig und gibt die Sperre frei.

2) Sequenzer-Stand (libzynseq getState/freeState) – sequenzer_stand()
   getState legt den Stand in EINEN gemeinsamen Speicher und gibt den alten frei; freeState gibt ihn noch einmal frei.
   ctypes lässt dabei andere Fäden laufen: fragen zwei zugleich, liest einer schon freigegebenen Speicher oder er wird doppelt
   freigegeben → „Fatal Python error: Aborted“ kurz nach dem Start (24.12.2026, 05:52 und 17:16) und „ERROR: Invalid
   snapshot · 'utf-8' codec can't decode byte 0xfe“ (23.12.2026, 13:25: der heile Stand galt als kaputt).
   Jetzt ist Abfragen + Kopieren + Freigeben EIN Schritt unter einer Sperre, die nur die C-Aufrufe umfasst.

(Die dritte, die Autoconnect-Sperre, steht in sperre.py: schuetzen().)
"""
import logging
import threading
import time

log = logging.getLogger("zynsimple")

NICHT_WARTEN, DATEI_EREIGNISSE = 2, 8          # Tcl: TCL_DONT_WAIT, TCL_FILE_EVENTS (Fenster/Zeitgeber/Leerlauf bleiben liegen)
SCHRITT_S = 0.002
MELDEN_S = 5.0


class BildschirmSperre:
    """Mantel um die vorhandene Sperre: Nebenfäden warten wie immer, der Hauptfaden arbeitet beim Warten Tk-Aufrufe ab."""

    def __init__(self, sperre, tk):
        self.sperre, self._tk = sperre, tk

    def acquire(self, blocking=True, timeout=-1):
        if threading.current_thread() is not threading.main_thread():
            return self.sperre.acquire(blocking, timeout) if blocking else self.sperre.acquire(False)
        if self.sperre.acquire(False):
            return True
        if not blocking:
            return False
        t0, gemeldet = time.monotonic(), False
        while True:
            try:
                while self._tk.dooneevent(NICHT_WARTEN | DATEI_EREIGNISSE):
                    pass
            except Exception:                      # Tk schon abgebaut: einfach weiter warten
                pass
            if self.sperre.acquire(True, SCHRITT_S):
                return True
            dauer = time.monotonic() - t0
            if 0 <= timeout <= dauer:
                return False
            if dauer > MELDEN_S and not gemeldet:
                gemeldet = True
                log.warning("ZynSimple: Bildschirm-Sperre seit über 5 s belegt – der Hauptfaden wartet und bedient Tk weiter")

    def release(self):
        self.sperre.release()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *_):
        self.release()

    def __getattr__(self, name):                   # locked() u. a.
        return getattr(self.sperre, name)


def bildschirm_sperre(zyngui, top):
    """→ True, wenn die Sperre jetzt ummantelt ist (auch, wenn sie es schon war)"""
    lk = getattr(zyngui, "screen_lock", None)
    if isinstance(lk, BildschirmSperre):
        return True
    tk = getattr(top, "tk", None)
    if not (hasattr(lk, "acquire") and hasattr(lk, "release")) or not hasattr(tk, "dooneevent"):
        return False
    if type(lk).__name__ == "MainLoopLock":        # neuere Zynthian-Fassungen (ab 12/2026) bringen dasselbe selbst mit
        return True
    zyngui.screen_lock = BildschirmSperre(lk, tk)
    return True


def sequenzer_stand(sm):
    """→ True, wenn getState/freeState der Sequenzer-Bibliothek jetzt fadensicher sind"""
    lib = getattr(getattr(sm, "zynseq", None), "libseq", None)
    holen = getattr(lib, "getState", None)
    if holen is None:
        return False
    if getattr(holen, "_zs_sicher", False):
        return True
    frei = getattr(lib, "freeState", None)
    lk = threading.Lock()

    def getState(*a):
        with lk:                                   # nur C-Aufrufe unter der Sperre, nie Python-Code des Zynthian
            text = holen(*a)                       # restype c_char_p: ctypes kopiert hier sofort in eigene Bytes
            if frei is not None:
                frei()
            return text

    def freeState(*_a):
        return None                                # schon in getState erledigt

    getState._zs_sicher = True
    lib.getState = getState
    if frei is not None:
        lib.freeState = freeState
    return True


def einrichten(zyngui, sm):
    """Beim Start (Hauptfaden), vor dem Laden des letzten Stands."""
    try:
        if not sequenzer_stand(sm):
            log.info("ZynSimple: Sequenzer-Stand: nichts zu schützen (andere Zynthian-Fassung)")
    except Exception as e:
        log.warning(f"ZynSimple: Sequenzer-Stand nicht geschützt ({e})")
    try:
        from . import sperre                       # Autoconnect-Sperre: bleibt nach einem Fehler im Umbau nicht mehr liegen
        sperre.schuetzen()
    except Exception as e:
        log.warning(f"ZynSimple: Autoconnect-Sperre nicht geschützt ({e})")
    try:
        from zyngui import zynthian_gui_config
        if not bildschirm_sperre(zyngui, zynthian_gui_config.top):
            log.info("ZynSimple: Bildschirm-Sperre bleibt, wie sie ist")
    except Exception as e:
        log.warning(f"ZynSimple: Bildschirm-Sperre nicht geschützt ({e})")
