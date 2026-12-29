# -*- coding: utf-8 -*-
"""ZynSimple – Anbindung an klang/tonhelfer.c: was das Mischpult IM Ton-Takt tut, läuft in C, nie in Python.

Der Ton-Server wartet in jedem Takt auf jedes angemeldete Programm. Ein Python-Rückruf muss dafür auf die Interpreter-Sperre
warten; rechnen dort andere Fäden (Hochfahren!), stand der Ton des ganzen Geräts. Darum gilt für alles Neue:
**Nie set_process_callback mit einer Python-Funktion** – hier eine C-Funktion ergänzen (tests/tonhelfer_test.py passt auf).

  lib()                    → die übersetzte Bibliothek oder None (kein gcc o. ä.; dann bleibt der alte Weg in Python)
  Mithoerer(jc)            MIDI: ein(), aus(), stellen(), senden(), abholen()
  Audio(jc, port, port2)   Pegel und die letzten Werte
"""
import ctypes as C
import logging
import threading

log = logging.getLogger("zynsimple")
_LK = threading.Lock()
_LIB = None
_FEHLT = False


def _quelle():
    import os
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "klang", "tonhelfer.c")


def lib():
    """Beim ersten Mal wird übersetzt, falls install.sh das nicht konnte (unter einer Sekunde) – nur im Faden rufen."""
    global _LIB, _FEHLT
    with _LK:
        if _LIB is not None or _FEHLT:
            return _LIB
        try:
            from . import klangteppich as KT
            ok, text = KT.kern_bauen(apt_erlaubt=False, quelle=_quelle(), name="tonhelfer", flaggen=("-shared", "-fPIC"))
            if not ok:
                raise RuntimeError(text)
            L = C.CDLL(KT.kern_pfad(_quelle(), "tonhelfer"))
            P, I = C.c_void_p, C.c_int
            for name, erg, arg in (("mh_neu", P, []), ("mh_frei", None, [P]), ("mh_ein", None, [P, I, P, I]), ("mh_aus", None, [P, I, P]),
                                   ("mh_stellen", None, [P, I, I, I, I, I]), ("mh_senden", I, [P, I, C.c_char_p, I]),
                                   ("mh_abholen", I, [P, P, I]), ("mh_zahl", C.c_uint32, [P, I]), ("mh_takt", C.c_uint32, [P, I]),
                                   ("mh_thru", C.c_uint32, [P]), ("ah_neu", P, [P, P]), ("ah_frei", None, [P]),
                                   ("ah_spitze", C.c_float, [P, I]), ("ah_letzte", I, [P, P, I])):
                f = getattr(L, name)
                f.restype, f.argtypes = erg, arg
            _LIB = L
        except Exception as e:
            _FEHLT = True
            log.warning(f"ZynSimple: Tonhelfer geht nicht ({e}) – Mithören läuft in Python weiter")
        return _LIB


def _anmelden(jc, funktion, zustand):
    """Die C-Funktion als Rückruf eintragen (statt jc.set_process_callback, das immer durch Python geht)"""
    import jack
    ffi = jack._ffi
    adresse = C.cast(funktion, C.c_void_p).value
    if jack._lib.jack_set_process_callback(jc._ptr, ffi.cast("JackProcessCallback", adresse), ffi.cast("void*", zustand)):
        raise RuntimeError("JACK nimmt den Rückruf nicht an")


def _zeiger(port):
    import jack
    return int(jack._ffi.cast("uintptr_t", port._ptr)) if port is not None else None


def moeglich(jc):
    """Echter JACK-Client (keine Attrappe) und die Bibliothek ist da?"""
    try:
        import jack
        return isinstance(jc, jack.Client) and getattr(jc, "_ptr", None) is not None and lib() is not None
    except Exception:
        return False


class Mithoerer:
    EIN, AUS = 64, 17                                       # Ausgang 0 = Thru, 1–16 = Begleitung

    def __init__(self, jc):                                 # vor jc.activate()
        self.L = lib()
        self.m = self.L.mh_neu()                            # bleibt bis zum Ende des Programms: der Ton-Faden könnte noch darin sein
        self._lk = threading.Lock()
        self._feld = (C.c_uint8 * (4 * 256))()
        self.namen, self._ein, self._aus, self._zuletzt = [], {}, {}, None
        _anmelden(jc, self.L.mh_ton, self.m)

    def ein(self, name, port, ddj=False):
        if name not in self.namen:
            if len(self.namen) >= self.EIN:
                return
            self.namen.append(name)
        neu = (_zeiger(port), bool(ddj))
        if self._ein.get(name) != neu:
            self._ein[name] = neu
            self.L.mh_ein(self.m, self.namen.index(name), neu[0], int(neu[1]))

    def aus(self, nr, port):
        z = _zeiger(port)
        if self._aus.get(nr) != z:
            self._aus[nr] = z
            self.L.mh_aus(self.m, nr, z)

    def stellen(self, hp, k_ein, k_aus, direkt, takt_durch):
        neu = (self.namen.index(hp) if hp in self.namen else -1, int(k_ein), int(k_aus), int(bool(direkt)), int(bool(takt_durch)))
        if neu != self._zuletzt:
            self._zuletzt = neu
            self.L.mh_stellen(self.m, *neu)

    def senden(self, nr, daten):
        d = bytes(daten)
        with self._lk:
            return bool(self.L.mh_senden(self.m, nr, d, len(d)))

    def noten(self):
        """→ [(gerät, bytes)] seit dem letzten Mal"""
        erg = []
        while True:
            n = self.L.mh_abholen(self.m, self._feld, 256)
            r = bytes(self._feld[:4 * n])
            erg += [(self.namen[r[i]], r[i + 1:i + 4]) for i in range(0, 4 * n, 4)]
            if n < 256:
                return erg

    def zaehler(self):
        """→ (Nachrichten je Gerät, MIDI-Takte je Gerät seit dem letzten Mal, weitergegeben)"""
        z = {n: self.L.mh_zahl(self.m, i) for i, n in enumerate(self.namen)}
        t = {n: self.L.mh_takt(self.m, i) for i, n in enumerate(self.namen)}
        return {n: v for n, v in z.items() if v}, {n: v for n, v in t.items() if v}, self.L.mh_thru(self.m)


class Audio:
    def __init__(self, jc, a, b=None):                      # vor jc.activate()
        self.L = lib()
        self._lk = threading.Lock()                         # (frei() nie, während jemand liest)
        self.h = self.L.ah_neu(_zeiger(a), _zeiger(b))
        _anmelden(jc, self.L.ah_ton, self.h)

    def spitze(self, k):
        with self._lk:
            return float(self.L.ah_spitze(self.h, k)) if self.h else 0.0

    def letzte(self, n):
        """→ bytes (float32), höchstens 8192 Werte"""
        feld = (C.c_float * n)()
        with self._lk:
            k = self.L.ah_letzte(self.h, feld, n) if self.h else 0
        return bytes(feld)[:4 * k]

    def frei(self):                                         # erst nach jc.deactivate()
        with self._lk:
            h, self.h = self.h, None
            if h:
                self.L.ah_frei(h)
