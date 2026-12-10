# -*- coding: utf-8 -*-
"""ZynSimple – JACK-Abfragen, die mit verschwindenden Ports rechnen.

Die Python-Bibliothek „jack“ fragt in zwei Schritten: erst die NAMEN (get_ports, get_all_connections), dann schlägt sie
JEDEN Namen einzeln nach und baut daraus ein Port-Objekt (Zeiger). Verschwindet ein Port dazwischen (der Klangkern
endet, ein Synth wird entladen, ein USB-Gerät geht), gibt es im besten Fall eine Ausnahme mitten in der Liste – im
schlechteren arbeitet libjack mit einem Port, den es nicht mehr gibt. Dauertest 9.12.2026, 18:22: „jack_port_flags
called an incorrect port 65534“ (65534 = „kein Port“), danach Assertion im JackGraphManager – die Oberfläche war weg.

Darum fragt das Mischpult hier nur noch NAMEN ab und baut nie Port-Objekte fremder Ports:
  namen(jc, muster, is_audio=…, is_input=…, …)   → Liste der Portnamen (wie get_ports, ohne Nachschlagen)
  verbindungen(jc, port)                         → Namen der verbundenen Ports; port = Name oder eigener Port.
                                                   Gibt es den Port nicht (mehr): [] – ohne libjack damit zu behelligen
  da(jc, name)                                   → gibt es den Port?
Alle Aufrufe laufen nacheinander (eine Sperre für den ganzen Prozess) – nie zwei eigene Fäden zugleich in libjack.
Verbinden/Trennen geht in „jack“ ohnehin über Namen (jc.connect("a:x", "b:y")).

Mit Attrappen (Tests) oder einer unbekannten „jack“-Fassung gilt der alte Weg über die Methoden des Clients.
"""
import logging
import threading

log = logging.getLogger("zynsimple")

SPERRE = threading.RLock()
KEIN_PORT = 0xFFFD                 # ab hier sind es libjack-Merker (EMPTY 0xFFFD, NO_PORT 0xFFFE), keine Ports
_AUDIO = b"32 bit float mono audio"
_MIDI = b"8 bit raw midi"


def _echt(jc):
    """→ (lib, ffi), wenn jc ein echter jack.Client mit Zeiger ist; sonst None (Attrappe)."""
    try:
        import jack
    except Exception:
        return None
    if not isinstance(jc, getattr(jack, "Client", ())):
        return None
    lib, ffi = getattr(jack, "_lib", None), getattr(jack, "_ffi", None)
    if lib is None or ffi is None or getattr(jc, "_ptr", None) is None:
        return None
    return lib, ffi


def _liste(lib, ffi, feld):
    """char** von libjack → Namen; gibt das Feld frei."""
    if feld == ffi.NULL:
        return []
    erg = []
    try:
        i = 0
        while feld[i] != ffi.NULL and i < 4096:
            erg.append(ffi.string(feld[i]).decode("utf-8", "replace"))
            i += 1
    finally:
        lib.jack_free(feld)
    return erg


def namen(jc, muster="", is_audio=False, is_midi=False, is_input=False, is_output=False, is_physical=False):
    """Portnamen, die passen (muster = regulärer Ausdruck wie bei get_ports). Wirft nie; ohne JACK: []."""
    e = _echt(jc)
    try:
        if e is None:
            with SPERRE:
                return [p if isinstance(p, str) else p.name
                        for p in jc.get_ports(muster, **{k: True for k, v in (
                            ("is_audio", is_audio), ("is_midi", is_midi), ("is_input", is_input),
                            ("is_output", is_output), ("is_physical", is_physical)) if v})]
        lib, ffi = e
        art = _AUDIO if is_audio and not is_midi else (_MIDI if is_midi and not is_audio else b"")
        flags = (lib.JackPortIsInput if is_input else 0) | (lib.JackPortIsOutput if is_output else 0) | \
                (lib.JackPortIsPhysical if is_physical else 0)
        with SPERRE:
            return _liste(lib, ffi, lib.jack_get_ports(jc._ptr, str(muster).encode(), art, flags))
    except Exception as ex:
        log.debug(f"ZynSimple: JACK-Ports „{muster}“: {ex}")
        return []


def _zeiger(jc, lib, ffi, port):
    """Port-Zeiger für einen Namen oder einen EIGENEN Port – None, wenn es ihn nicht (mehr) gibt."""
    if isinstance(port, str):
        z = lib.jack_port_by_name(jc._ptr, port.encode())
    else:
        z = getattr(port, "_ptr", None)
        if z is None:
            return None
    if z == ffi.NULL or int(ffi.cast("uintptr_t", z)) >= KEIN_PORT:
        return None                               # NULL oder der Merker „kein Port“ (65534): nie an libjack weitergeben
    return z


def da(jc, name):
    e = _echt(jc)
    try:
        if e is None:
            return bool(namen(jc, "^" + __import__("re").escape(name) + "$"))
        lib, ffi = e
        with SPERRE:
            return _zeiger(jc, lib, ffi, name) is not None
    except Exception:
        return False


def verbindungen(jc, port):
    """Namen der Ports, mit denen `port` (Name oder eigener Port) verbunden ist. Wirft nie; Port weg: []."""
    e = _echt(jc)
    try:
        if e is None:
            with SPERRE:
                return [p if isinstance(p, str) else p.name for p in jc.get_all_connections(port)]
        lib, ffi = e
        with SPERRE:
            z = _zeiger(jc, lib, ffi, port)
            if z is None:
                return []
            return _liste(lib, ffi, lib.jack_port_get_all_connections(jc._ptr, z))
    except Exception as ex:
        log.debug(f"ZynSimple: JACK-Verbindungen von „{port}“: {ex}")
        return []
