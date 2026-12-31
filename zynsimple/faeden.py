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
   freigegeben → „ERROR: Invalid snapshot · 'utf-8' codec can't decode byte 0xfe“ (23.12.2026, 13:25: der heile Stand galt als
   kaputt).
   Jetzt ist Abfragen + Kopieren + Freigeben EIN Schritt unter einer Sperre, die nur die C-Aufrufe umfasst.

3) Anfragen an den Ton-Server – jack_anfragen()
   Jeder JACK-Client hat EINE Leitung zu jackd; libjack schreibt die Anfrage und liest die Antwort ohne eigene Sperre
   (JackGenericClientChannel::ServerSyncCall). Fragen zwei Fäden desselben Clients zugleich, bekommt jeder die Antwort des
   anderen: ein neuer Anschluss „gelang“ mit der Nummer 65534 oder 4294967295, der nächste Zugriff darauf bricht das ganze
   Mischpult ab („jack_port_flags called an incorrect port 65534 … AssertPort … Aborted“, 09.–25.12.2026 jeder „Aborted“ im
   Protokoll) – oder einer wartet für immer auf eine Antwort, die ein anderer schon gelesen hat. Bei uns teilen sich
   Geräte-Pflege, Begleitung und Bedienung den Client „zynsimple_midi“.
   Jetzt stellen sich die Anfragen je Client an.

(Die vierte, die Autoconnect-Sperre, steht in sperre.py: schuetzen().)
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


JACK_ANFRAGEN = ("jack_connect", "jack_disconnect", "jack_port_register", "jack_port_unregister", "jack_port_disconnect",
                 "jack_port_rename", "jack_activate", "jack_deactivate", "jack_set_buffer_size", "jack_set_freewheel",
                 "jack_client_get_uuid", "jack_get_uuid_for_client_name", "jack_get_client_name_by_uuid")
JACK_WARTEN_S = 10.0                              # hängt jackd selbst: lieber ein Fehler als alle Fäden für immer


class _JackBibliothek:
    """Steht im Modul jack anstelle von _lib: Anfragen an den Server einzeln je Client, alles andere unverändert durchgereicht
    (nach dem ersten Zugriff als gewöhnliches Attribut – kein Umweg im Ton-Faden)."""

    def __init__(self, lib, ffi):
        self._zs_lib, self._zs_ffi = lib, ffi
        self._zs_sperren, self._zs_lk = {}, threading.Lock()

    def __getattr__(self, name):                   # nur, was noch nicht als Attribut da ist
        wert = getattr(self._zs_lib, name)
        if name in JACK_ANFRAGEN:
            wert = self._anstellen(name, wert)
        self.__dict__[name] = wert
        return wert

    def _anstellen(self, name, fn):
        ffi = self._zs_ffi
        zeiger = ffi.typeof(fn).result.kind == "pointer"

        def anfrage(client, *a):
            nr = int(ffi.cast("uintptr_t", client))
            with self._zs_lk:
                lk = self._zs_sperren.setdefault(nr, threading.RLock())
            if not lk.acquire(timeout=JACK_WARTEN_S):
                log.warning(f"ZynSimple: {name}: JACK-Leitung seit {JACK_WARTEN_S:g} s belegt – aufgegeben")
                return ffi.NULL if zeiger else -1
            try:
                erg = fn(client, *a)
            finally:
                lk.release()
            if name == "jack_port_register" and int(ffi.cast("uintptr_t", erg)) & 0xFFFFFFFF in (0xFFFE, 0xFFFFFFFF):
                log.warning("ZynSimple: JACK gab einen ungültigen Anschluss zurück – als Fehler behandelt")
                return ffi.NULL                    # JACK-Client macht daraus einen JackError statt des Abbruchs
            return erg
        return anfrage


def jack_anfragen(jack=None):
    """→ True, wenn sich die Anfragen an den Ton-Server jetzt anstellen"""
    if jack is None:
        import jack
    lib, ffi = getattr(jack, "_lib", None), getattr(jack, "_ffi", None)
    if isinstance(lib, _JackBibliothek):
        return True
    if lib is None or not hasattr(ffi, "typeof"):
        return False
    jack._lib = _JackBibliothek(lib, ffi)
    return True


def einrichten(zyngui, sm):
    """Beim Start (Hauptfaden), vor dem Laden des letzten Stands."""
    try:
        if not jack_anfragen():
            log.warning("ZynSimple: JACK-Anfragen nicht geschützt (unbekannte Fassung der JACK-Bibliothek)")
    except Exception as e:
        log.warning(f"ZynSimple: JACK-Anfragen nicht geschützt ({e})")
    try:
        if not sequenzer_stand(sm):
            log.info("ZynSimple: Sequenzer-Stand: nichts zu schützen (andere Zynthian-Fassung)")
    except Exception as e:
        log.warning(f"ZynSimple: Sequenzer-Stand nicht geschützt ({e})")
    try:
        from . import seq_sperre                   # Sperre im Sequencer: hielt sie der Ton-Takt fest, stand der ganze Ton
        if seq_sperre.starten(sm) is None:
            log.info("ZynSimple: Sequencer-Sperre: nichts zu schützen (andere Zynthian-Fassung)")
        seq_sperre.mischer_nacheinander(sm)
    except Exception as e:
        log.warning(f"ZynSimple: Sequencer-Sperre nicht geschützt ({e})")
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
