# -*- coding: utf-8 -*-
"""Große Übertragungen (Analyse und Stems am PC, Musik hochladen) schonend für die Live-Programme.

Dauertest 7.12.2026 abends: während der PC Titel holte und Stems zurückschickte, ruckelte Barden Beats deutlich öfter
(6 statt 1–2 je Runde, zweimal 5–6 s stehende Bedienung) – bei fast leerem Prozessor. Ein Programm, das gerade auf die
Karte oder den USB-Speicher wartet, steht dabei. Darum:
  · faden_schonen(): nur der übertragende Faden läuft mit nice 19 und Festplatten-Priorität „idle“ (die Zentrale
    selbst bleibt flink)
  · empfangen(): in Häppchen schreiben und gleich auf den Speicher bringen – kein großer Schreibschub, den der Kernel
    sonst auf einmal wegschreibt; Geschriebenes nicht im Cache behalten
  · nach_senden(): Verschicktes aus dem Cache entlassen – sonst verdrängt das Durchreichen hunderter Titel die
    Klänge, die Barden Beats, Mixxx und die Tekk-Maschine gerade brauchen.
Alles hier scheitert nie hörbar: geht etwas nicht (anderes System, keine Rechte), läuft die Übertragung wie bisher."""
import ctypes
import os
import platform
import threading

_IOPRIO_WHO_PROCESS = 1          # mit einer Faden-ID: gilt nur für diesen Faden
_IOPRIO_IDLE = 3 << 13
_SYSCALL = {"aarch64": 30, "arm64": 30, "x86_64": 251, "armv7l": 314, "armv6l": 314}.get(platform.machine())
HAEPPCHEN = 4 * 1024 * 1024


def faden_schonen():
    """Diesen Faden auf nice 19 und Festplatten-Priorität idle setzen. → True, wenn beides ging."""
    tid = threading.get_native_id()
    ok = True
    try:
        os.setpriority(os.PRIO_PROCESS, tid, 19)
    except (OSError, AttributeError):
        ok = False
    try:
        if _SYSCALL is None:
            raise OSError("unbekannte Plattform")
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.syscall(_SYSCALL, _IOPRIO_WHO_PROCESS, tid, _IOPRIO_IDLE) != 0:
            raise OSError(ctypes.get_errno(), "ioprio_set")
    except (OSError, AttributeError):
        ok = False
    return ok


def _sync(fd):
    os.fdatasync(fd)


def _entlassen(fd, von, n):
    os.posix_fadvise(fd, von, n, os.POSIX_FADV_DONTNEED)


def empfangen(rfile, f, n, haeppchen=HAEPPCHEN):
    """n Bytes aus rfile nach f – je Häppchen auf den Speicher bringen und aus dem Cache entlassen."""
    fd = f.fileno()
    pos = seit = 0
    while n > 0:
        s = rfile.read(min(1024 * 1024, n))
        if not s:
            raise ValueError("Die Übertragung brach ab")
        f.write(s)
        n -= len(s)
        pos += len(s)
        if pos - seit >= haeppchen or n == 0:
            try:
                f.flush()
                _sync(fd)
                _entlassen(fd, seit, pos - seit)
            except (OSError, AttributeError):
                pass
            seit = pos


def nach_senden(f, von, n):
    """eine verschickte Datei(stelle) aus dem Cache entlassen – nie ein Fehler"""
    try:
        _entlassen(f.fileno(), von, n)
    except (OSError, ValueError, AttributeError):
        pass
