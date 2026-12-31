# -*- coding: utf-8 -*-
"""
Sequencer-Sperre: löst eine liegengebliebene Sperre im Sequencer des Zynthian, bevor sie den ganzen Ton anhält.

zynseq.cpp schützt seinen Notenplan mit einem einfachen Merkbit (g_bMutex) und wartet IM Ton-Takt darauf:
    onJackProcess():  while (g_bMutex) sleep(10 µs);  g_bMutex = true;  …  g_bMutex = false;
Bleibt es gesetzt, wartet der Ton-Server in jedem Takt bis zu seinem Zeitlimit: 18–20 statt 375 Takte je Sekunde, Verzögerung
48,7 ms – so standen die Stillstände der Dauertests vom 26. bis 31.12.2026 im Protokoll. Ein sicherer Weg dahin steht im Code
selbst: Kommt eine MIDI-Nachricht „Song Select“ (F3) an, ruft der Ton-Takt setScene() auf, das auf dieselbe Sperre wartet, die er
gerade hält – für immer. Am echten Sequencer nachgestellt (31.12.2026): Merkbit löschen → sofort wieder 376 Takte je Sekunde.

Im gesunden Betrieb ist das Bit nur Bruchteile einer Millisekunde gesetzt und in jedem Takt (2,7 ms) wieder frei. Gelöst wird erst,
wenn es FEST_S lang bei jedem Blick gesetzt war – dann steht der Ton ohnehin. Der Zynthian-Code bleibt unverändert.
"""

import ctypes
import logging
import os
import threading
import time

log = logging.getLogger("zynsimple")

BLICK_S = 0.05            # Grundtakt: ein Blick aufs Merkbit
FEIN_S = 0.003            # ist es gesetzt: genauer hinsehen (ungleich zum Ton-Takt von 2,67 ms)
FEST_S = 0.3
WACHE_LOG = os.environ.get("ZS_WACHE_LOG", "/zynthian/zynthian-my-data/zynsimple/wache.log")

stand = {"geloest": 0, "zuletzt": 0.0}


def merkbit(sm):
    """→ das Merkbit der geladenen Sequencer-Bibliothek oder None (andere Zynthian-Fassung: nichts zu tun)"""
    lib = getattr(getattr(sm, "zynseq", None), "libseq", None)
    if not isinstance(lib, ctypes.CDLL):
        return None
    try:
        return ctypes.c_bool.in_dll(lib, "g_bMutex")
    except (ValueError, AttributeError):
        return None


def liegt_fest(bit, fest_s=None):  # hintergrund – nur im Faden „zs-seq-sperre“
    """War das Bit fest_s lang bei jedem Blick gesetzt?"""
    ende = time.monotonic() + (FEST_S if fest_s is None else fest_s)
    n = 0
    while bit.value:
        n += 1
        if time.monotonic() >= ende:
            return n >= 20                       # kam dieser Faden selbst kaum dran, sagt es nichts: nächster Blick
        time.sleep(FEIN_S)
    return False


def _notiz(text):
    log.warning("ZynSimple: " + text)
    try:
        with open(WACHE_LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
    except OSError:
        pass


def einmal(bit):
    """→ True, wenn eine liegengebliebene Sperre gelöst wurde"""
    if not bit.value or not liegt_fest(bit):
        return False
    bit.value = False
    stand["geloest"] += 1
    stand["zuletzt"] = time.time()
    if stand["geloest"] <= 20 or stand["geloest"] % 100 == 0:
        _notiz(f"TON hing im Sequencer des Zynthian (Sperre lag {FEST_S:g} s fest) – gelöst, Ton läuft weiter ({stand['geloest']}. Mal)")
    return True


def starten(sm):
    """→ der Faden oder None (Merkbit nicht zu finden)"""
    bit = merkbit(sm)
    if bit is None:
        return None

    def lauf():
        while True:
            try:
                einmal(bit)
            except Exception as e:
                log.warning(f"ZynSimple: Sequencer-Sperre: {e}")
                return
            time.sleep(BLICK_S)
    t = threading.Thread(target=lauf, name="zs-seq-sperre", daemon=True)
    t.start()
    return t


# ---------------------------------------------------------------------------
# Mischer-Bibliothek: Spuren nur nacheinander an- und abbauen
# ---------------------------------------------------------------------------
MISCHER = ("add_strip", "remove_strip", "add_send", "remove_send")
WARTE_S = 4.0             # länger nicht: steht der Ton, wartet remove_strip für immer – dann lieber wie bisher weiter


def mischer_nacheinander(sm):
    """addStrip/removeStrip suchen einen freien Platz ohne jede Sperre. Zwei Fäden zugleich (Snapshot lädt, daneben entsteht eine
    Spur) bekamen denselben Platz: Im Nachbau stürzte der Mischer in 8 von 10 Läufen ab. → Zahl der geschützten Aufrufe"""
    import functools
    lk = threading.RLock()
    n = 0
    for name in ("zynmixer_chan", "zynmixer_bus"):
        m = getattr(sm, name, None)
        for ruf in MISCHER:
            fn = getattr(m, ruf, None)
            if not callable(fn) or getattr(fn, "_zs_einzeln", False):
                continue

            def einzeln(*a, _fn=fn, **k):
                ok = lk.acquire(timeout=WARTE_S)
                try:
                    return _fn(*a, **k)
                finally:
                    if ok:
                        lk.release()
            einzeln = functools.wraps(fn)(einzeln)
            einzeln._zs_einzeln = True
            setattr(m, ruf, einzeln)
            n += 1
    return n
