# -*- coding: utf-8 -*-
"""
ZynSimple – Pegel direkt an der Eingangsbuchse (system:capture_1/2), VOR jedem Kanal, Mute, Fader und Effekt.

Wofür: „Über das Klinkenkabel kommt nichts an“ – ist es die Buchse/Soundkarte oder der Kanal im Mischpult? Die
Pegelbalken der Kanäle messen hinter Mute und Fader; dieser Messer misst roh am Eingang. Anzeige „Audio Handpan:
−23 dB“ im MIDI-Weg und im Bühnen-Check, ganz ohne Internet.

Kostet nur etwas, solange eine dieser Seiten offen ist: ein kleiner JACK-Client mit zwei Eingängen, im Ton-Faden nur
„größter Betrag dieses Blocks“ (in C, tonhelfer.py). Wird pegel() 8 s lang nicht mehr gefragt, beendet er sich selbst
(eine Seite kann also nie vergessen, ihn zu stoppen). Start/Stopp laufen im eigenen Faden – nie in der Oberfläche.
"""
import logging
import math
import threading
import time

log = logging.getLogger("zynsimple")

STILL_DB = -70.0          # darunter: still
NACHLEUCHTEN_S = 1.2      # so lange hält die Anzeige den lautesten Wert
VERGESSEN_S = 8.0         # niemand fragt mehr → beenden


def _db(x):
    return 20 * math.log10(x) if x and x > 1e-6 else -120.0


class EingangMesser:
    def __init__(self, jack_modul=None):
        self._jack = jack_modul
        self.client = None
        self.ports = []
        self._kern = None            # tonhelfer.Audio (Spitzenwerte aus C)
        self._spitze = [0.0, 0.0]
        self._halt = [(-120.0, 0.0), (-120.0, 0.0)]
        self._gefragt = 0.0
        self._lock = threading.Lock()
        self._faden = None
        self.fehler = None
        self.verbunden = []          # welche Buchsen wirklich verbunden sind (Namen)

    # ---- Start / Stopp ----
    def laeuft(self):
        return self.client is not None

    def anstossen(self):
        """Von der Seite bei jedem Auffrischen: startet bei Bedarf (im Faden), hält ihn am Leben."""
        self._gefragt = time.monotonic()
        if self.client is None and (self._faden is None or not self._faden.is_alive()):
            self._faden = threading.Thread(target=self._start, name="zs-eingang-messer", daemon=True)
            self._faden.start()

    def _start(self):
        try:
            jack = self._jack
            if jack is None:
                import jack
            c = jack.Client("zynsimple_eingang", no_start_server=True)
            ports = [c.inports.register("ein_1"), c.inports.register("ein_2")]
            try:
                import numpy as np
            except Exception:
                np = None
            spitze = self._spitze

            from . import tonhelfer
            kern = tonhelfer.Audio(c, *ports) if tonhelfer.moeglich(c) else None      # in C: nie Python im Ton-Takt

            def process(frames):
                for k, p in enumerate(ports):
                    try:
                        if np is not None:
                            a = np.frombuffer(p.get_buffer(), dtype=np.float32)
                            v = float(np.max(np.abs(a))) if a.size else 0.0
                        else:
                            import array
                            a = array.array("f", bytes(p.get_buffer()))
                            v = max((abs(x) for x in a), default=0.0)
                        if v > spitze[k]:
                            spitze[k] = v
                    except Exception:
                        pass

            if kern is None:
                c.set_process_callback(process)
            c.activate()
            self._kern = kern
            quellen = c.get_ports(is_audio=True, is_output=True, is_physical=True)
            self.verbunden = []
            for k, q in enumerate(quellen[:2]):
                try:
                    c.connect(q, ports[k])
                    self.verbunden.append(q.name)
                except Exception as e:
                    log.debug(f"Eingangsmesser: {q.name}: {e}")
            self.ports = ports
            self.client = c
            self.fehler = None if quellen else "keine Eingangsbuchse in JACK"
            log.info(f"ZynSimple: Eingangsmesser an ({', '.join(self.verbunden) or 'keine Buchse'})")
            threading.Thread(target=self._wache, name="zs-eingang-wache", daemon=True).start()
        except Exception as e:
            self.fehler = f"nicht messbar ({e})"
            self.client = None
            log.info(f"ZynSimple: Eingangsmesser geht nicht: {e}")

    def _wache(self):
        while self.client is not None:
            time.sleep(1.0)
            if time.monotonic() - self._gefragt > VERGESSEN_S:
                self.stop()

    def stop(self):
        c, self.client = self.client, None
        if c is not None:
            try:
                c.deactivate()
                kern, self._kern = self._kern, None
                c.close()
                if kern is not None:
                    kern.frei()
            except Exception:
                pass
            log.info("ZynSimple: Eingangsmesser aus")

    # ---- Werte ----
    def pegel(self):
        """→ [dB Eingang 1, dB Eingang 2] (Spitze, kurz gehalten) oder None (läuft nicht/nicht messbar)."""
        self._gefragt = time.monotonic()
        if self.client is None:
            return None
        jetzt = time.monotonic()
        erg = []
        with self._lock:
            for k in range(2):
                v, self._spitze[k] = self._spitze[k], 0.0
                if self._kern is not None:
                    v = self._kern.spitze(k)
                db = _db(v)
                hdb, ht = self._halt[k]
                if db >= hdb or jetzt - ht > NACHLEUCHTEN_S:
                    self._halt[k] = (db, jetzt)
                    hdb = db
                erg.append(hdb)
        return erg[:len(self.verbunden)]


def text(werte, fehler=None, name="Handpan", kurz=False):
    """„Audio Handpan: −23 dB“ / „Audio Handpan: still“ – für Leiste, MIDI-Weg und Bühnen-Check."""
    if werte is None:
        return f"Audio {name}: {'misst …' if not fehler else fehler}"
    if not werte:
        return f"Audio {name}: keine Eingangsbuchse"
    hoechst = max(werte)
    if hoechst <= STILL_DB:
        return f"Audio {name}: still" + ("" if kurz else " (nichts an der Buchse)")
    teile = " · ".join(f"E{k + 1} {('still' if w <= STILL_DB else f'{w:.0f}'.replace('-', '−'))}" for k, w in enumerate(werte))
    return f"Audio {name}: {f'{hoechst:.0f}'.replace('-', '−')} dB" + (f"  ({teile})" if len(werte) > 1 and not kurz else "")


def stufe(werte):
    """→ gruen (Ton kommt), gelb (still), rot (übersteuert), None (nicht messbar)"""
    if not werte:
        return None
    h = max(werte)
    if h >= -1.0:
        return "rot"
    if h <= STILL_DB:
        return "gelb"
    return "gruen"


_messer = None


def messer():
    """EIN Messer für die ganze Oberfläche."""
    global _messer
    if _messer is None:
        _messer = EingangMesser()
    return _messer
