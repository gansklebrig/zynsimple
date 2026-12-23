# -*- coding: utf-8 -*-
"""Fenster von Mixxx sehen und ansprechen – direkt über libX11 statt über xdotool.

Bis 11.81 rief das DJ-Pult dafür dauernd xdotool auf (Fokus, Größe, „ist Mixxx da?“): je Aufruf ein eigenes Programm,
auf dem Pi 10–100 ms, zusammen mehrmals in der Sekunde – auch mitten im Set. Über libX11 (ist da, weil Mixxx und Tk sie selbst
brauchen) kostet dasselbe Bruchteile einer Millisekunde. Tasten tippen macht weiter xdotool, das passiert nur selten."""
import ctypes
import os
import threading

_ZEIGER, _LANG, _GANZ, _KURZ = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_uint


class _Attribute(ctypes.Structure):
    _fields_ = [("x", _GANZ), ("y", _GANZ), ("b", _GANZ), ("h", _GANZ), ("rand", _GANZ), ("tiefe", _GANZ), ("visual", _ZEIGER),
                ("root", _LANG), ("klasse", _GANZ), ("bit_gravity", _GANZ), ("win_gravity", _GANZ), ("backing_store", _GANZ),
                ("backing_planes", _LANG), ("backing_pixel", _LANG), ("save_under", _GANZ), ("colormap", _LANG),
                ("map_installed", _GANZ), ("map_state", _GANZ), ("all_event_masks", ctypes.c_long),
                ("your_event_mask", ctypes.c_long), ("do_not_propagate", ctypes.c_long), ("override", _GANZ), ("screen", _ZEIGER)]


_FEHLER = ctypes.CFUNCTYPE(_GANZ, _ZEIGER, _ZEIGER)
_meine, _vorher = set(), {"f": None}


@_FEHLER
def _ruhig(d, e):
    """Ein Fenster kann jederzeit verschwinden – ohne das beendet libX11 das ganze Programm. Fehler anderer Verbindungen
    (Tk im selben Programm) gehen an den, der vorher zuständig war."""
    if d in _meine or not _vorher["f"]:
        return 0
    return _vorher["f"](d, e)


class X11:
    def __init__(self, name=None):
        self.zu = threading.RLock()
        self.x = x = ctypes.CDLL("libX11.so.6")
        x.XOpenDisplay.restype, x.XOpenDisplay.argtypes = _ZEIGER, [ctypes.c_char_p]
        x.XDefaultRootWindow.restype, x.XDefaultRootWindow.argtypes = _LANG, [_ZEIGER]
        x.XInternAtom.restype, x.XInternAtom.argtypes = _LANG, [_ZEIGER, ctypes.c_char_p, _GANZ]
        x.XQueryTree.argtypes = [_ZEIGER, _LANG, ctypes.POINTER(_LANG), ctypes.POINTER(_LANG),
                                 ctypes.POINTER(ctypes.POINTER(_LANG)), ctypes.POINTER(_KURZ)]
        x.XGetWindowAttributes.argtypes = [_ZEIGER, _LANG, ctypes.POINTER(_Attribute)]
        x.XGetWindowProperty.argtypes = [_ZEIGER, _LANG, _LANG, ctypes.c_long, ctypes.c_long, _GANZ, _LANG, ctypes.POINTER(_LANG),
                                         ctypes.POINTER(_GANZ), ctypes.POINTER(_LANG), ctypes.POINTER(_LANG), ctypes.POINTER(_ZEIGER)]
        x.XFree.argtypes = [_ZEIGER]
        x.XGetInputFocus.argtypes = [_ZEIGER, ctypes.POINTER(_LANG), ctypes.POINTER(_GANZ)]
        x.XSetInputFocus.argtypes = [_ZEIGER, _LANG, _GANZ, _LANG]
        x.XMoveResizeWindow.argtypes = [_ZEIGER, _LANG, _GANZ, _GANZ, _KURZ, _KURZ]
        x.XRaiseWindow.argtypes = [_ZEIGER, _LANG]
        x.XSync.argtypes = [_ZEIGER, _GANZ]
        x.XSetErrorHandler.argtypes, x.XSetErrorHandler.restype = [_FEHLER], _FEHLER
        self.d = x.XOpenDisplay((name or os.environ.get("DISPLAY") or ":0").encode())
        if not self.d:
            raise OSError("X ist nicht erreichbar")
        _meine.add(self.d)
        if len(_meine) == 1:
            _vorher["f"] = x.XSetErrorHandler(_ruhig)
        self.root = x.XDefaultRootWindow(self.d)
        self.atome = {}

    def _atom(self, name):
        if name not in self.atome:
            self.atome[name] = self.x.XInternAtom(self.d, name.encode(), 0)
        return self.atome[name]

    def _eigenschaft(self, w, name):
        """Rohwert einer Fenster-Eigenschaft: bytes (Text) oder Liste von Zahlen."""
        art, fmt, n, rest, daten = _LANG(), _GANZ(), _LANG(), _LANG(), _ZEIGER()
        if self.x.XGetWindowProperty(self.d, w, self._atom(name), 0, 256, 0, 0, ctypes.byref(art), ctypes.byref(fmt),
                                     ctypes.byref(n), ctypes.byref(rest), ctypes.byref(daten)) != 0 or not daten.value:
            return None
        try:
            if fmt.value == 32:
                return list(ctypes.cast(daten, ctypes.POINTER(_LANG))[:n.value])
            return ctypes.string_at(daten, n.value * max(1, fmt.value // 8))
        finally:
            self.x.XFree(daten)

    def _baum(self, w):
        r, e, k, n = _LANG(), _LANG(), ctypes.POINTER(_LANG)(), _KURZ()
        if not self.x.XQueryTree(self.d, w, ctypes.byref(r), ctypes.byref(e), ctypes.byref(k), ctypes.byref(n)):
            return 0, []
        kinder = list(k[:n.value]) if n.value else []
        if k:
            self.x.XFree(ctypes.cast(k, _ZEIGER))
        return e.value, kinder

    def fenster(self, klasse=None):
        """Alle sichtbaren Fenster (von hinten nach vorne): id, name, klasse, x, y, b, h, dialog, popup."""
        with self.zu:
            aus = []
            for w in self._baum(self.root)[1]:
                a = _Attribute()
                if not self.x.XGetWindowAttributes(self.d, w, ctypes.byref(a)) or a.map_state != 2:
                    continue
                k = (self._eigenschaft(w, "WM_CLASS") or b"").replace(b"\0", b" ").decode("utf-8", "replace").strip().lower()
                if klasse and klasse not in k:
                    continue
                name = self._eigenschaft(w, "_NET_WM_NAME") or self._eigenschaft(w, "WM_NAME") or b""
                arten = self._eigenschaft(w, "_NET_WM_WINDOW_TYPE") or []
                aus.append({"id": w, "name": bytes(name).decode("utf-8", "replace") if not isinstance(name, list) else "", "klasse": k,
                            "x": a.x, "y": a.y, "b": a.b, "h": a.h, "popup": bool(a.override),
                            "dialog": self._atom("_NET_WM_WINDOW_TYPE_DIALOG") in arten and not a.override})
            return aus

    def groesse(self):
        with self.zu:
            a = _Attribute()
            self.x.XGetWindowAttributes(self.d, self.root, ctypes.byref(a))
            return a.b, a.h

    def fokus(self):
        """Oberstes Fenster, das die Tastatur hat (0 = keines)."""
        with self.zu:
            w, r = _LANG(), _GANZ()
            self.x.XGetInputFocus(self.d, ctypes.byref(w), ctypes.byref(r))
            w = w.value
            for _ in range(8):
                if w in (0, 1, self.root):
                    return 0
                eltern = self._baum(w)[0]
                if eltern in (0, self.root):
                    return w
                w = eltern
            return w

    def fokus_setzen(self, w):
        with self.zu:
            self.x.XSetInputFocus(self.d, w, 2, 0)
            self.x.XSync(self.d, 0)

    def beiseite(self, w, b, h):
        """Fenster aus dem Bild schieben (es arbeitet dort weiter)."""
        with self.zu:
            self.x.XMoveResizeWindow(self.d, w, -b - 4000, 0, b, h)
            self.x.XSync(self.d, 0)

    def einpassen(self, w, b, h):
        with self.zu:
            self.x.XMoveResizeWindow(self.d, w, 0, 0, b, h)
            self.x.XSync(self.d, 0)


_eins = {"x": None}


def x11():
    """Die eine Verbindung dieses Programms (None, wenn X nicht erreichbar ist)."""
    if _eins["x"] is None:
        xa = os.path.join(os.environ.get("ZS_DJ_DATEN", "/zynthian/zynthian-my-data/dj"), ".Xauthority")
        if "XAUTHORITY" not in os.environ and os.path.exists(xa):
            os.environ["XAUTHORITY"] = xa              # dj-web läuft außerhalb der X-Sitzung
        try:
            _eins["x"] = X11()
        except (OSError, AttributeError):
            return None
    return _eins["x"]


def haupt_aus(liste):
    """Das Hauptfenster von Mixxx: das größte normale. Mixxx hat daneben winzige eigene Fenster (Pegelanzeigen, 6 × 110)."""
    normale = [f for f in liste if not f["dialog"] and not f["popup"] and f["b"] * f["h"] >= 300 * 200]
    return max(normale, key=lambda f: f["b"] * f["h"]) if normale else None


NEBENBEI = ("Bibliothek-Scanner", "Library Scanner")       # Fortschritt beim Einlesen: keine Frage, kommt aus dem Bild


def dialog_aus(liste):
    """Der vorderste Dialog von Mixxx („Track konnte nicht geladen werden.“, „Beenden bestätigen“ …) oder None."""
    dialoge = [f for f in liste if f["dialog"] and f["b"] >= 120 and f["h"] >= 50 and f["name"] not in NEBENBEI]
    return dialoge[-1] if dialoge else None


def scanner_aus(liste):
    """Das Fortschritts-Fenster des Einlesens oder None."""
    return next((f for f in liste if f["name"] in NEBENBEI), None)


def mixxx_haupt():
    x = x11()
    return haupt_aus(x.fenster("mixxx")) if x else None
