# -*- coding: utf-8 -*-
"""
ZynSimple – leeren Eingang automatisch abschalten (seit 11.49).

8.12.2026: Ein leerer Eingang (Kabel nur in Eingang 1, die Spur hört auf 1+2) brachte dauerndes Rauschen. Weg war es
erst, als „Eingang öffnen“ angetippt wurde, während die Handpan spielte. Jetzt geschieht das von selbst:

  · Auslöser sind die MIDI-Töne der Handpan (sie spielt also gerade) – ohne Töne läuft hier nichts.
  · Dann misst der Eingangs-Messer kurz an den Buchsen (nur in den 1,5 s nach jedem Ton).
  · Nach mindestens 4 gemessenen Tönen: hat ein Eingang der Spur klaren Ton (über −45 dB) und ein anderer nie,
    hört die Spur nur noch auf die Eingänge mit Ton. Hinweis im Bild.
  · Nie ohne Beweis: kommt nirgends Ton an, haben alle Eingänge Ton (Stereo) oder liegt der Ton an einem Eingang, auf den
    die Spur gar nicht hört, wird nichts geändert (hinzufügen bleibt „Eingang öffnen“ von Hand).
  · Einmal je Start: danach kein Messen mehr. Einstellung „eingang_auto“ (Grundwert an).

ton() läuft im MIDI-Faden: es merkt sich nur die Zeit und weckt einmal einen eigenen Faden – kostet fast nichts.
"""
import logging
import threading
import time

from .handpan_kanal import SIGNAL_DB, kanaele

log = logging.getLogger("zynsimple")

MESS_S = 1.5          # so lange nach einem Ton zählt die Messung
NOETIG = 4            # so viele gemessene Töne braucht die Entscheidung
MESS_TAKT_S = 0.1
RUHE_ENDE_S = 10.0    # keine Töne mehr → Faden ruht (zählt beim nächsten Spielen weiter)


class EingangAuto:
    def __init__(self, b, settings, messer=None, melden=None):
        self.b = b
        self.settings = settings
        self._messer = messer
        self._melden = melden
        self.fertig = False
        self._letzter = 0.0
        self._gezaehlt = 0.0
        self.noten = 0
        self.spitze = []
        self._faden = None
        self._lock = threading.Lock()

    def laeuft(self):
        return self._faden is not None and self._faden.is_alive()

    def ton(self):
        """Handpan hat einen Ton gespielt (MIDI-Faden – kehrt sofort zurück)."""
        if self.fertig or not self.settings.get("eingang_auto", True):
            return
        self._letzter = time.monotonic()
        if self.laeuft():
            return
        with self._lock:
            if self.laeuft():
                return
            self._faden = threading.Thread(target=self._lauf, daemon=True, name="zs-eingang-auto")
            self._faden.start()

    def _messer_holen(self):
        if self._messer is not None:
            return self._messer()
        from . import eingang_messer
        return eingang_messer.messer()

    def _lauf(self):
        try:
            m = self._messer_holen()
        except Exception as e:
            log.debug(f"Eingang-Automatik: kein Messer ({e})")
            return
        zaehl_t = 0.0
        while not self.fertig:
            jetzt = time.monotonic()
            if jetzt - self._letzter > RUHE_ENDE_S:
                return
            try:
                m.anstossen()
                p = m.pegel()
            except Exception:
                p = None
            if p and jetzt - self._letzter < MESS_S:
                if len(self.spitze) < len(p):
                    self.spitze += [-120.0] * (len(p) - len(self.spitze))
                for i, v in enumerate(p):
                    self.spitze[i] = max(self.spitze[i], v)
                if self._letzter != zaehl_t:          # jeder neue Ton zählt einmal
                    zaehl_t = self._letzter
                    self.noten += 1
                if self.noten >= NOETIG:
                    self._entscheiden()
                    return
            time.sleep(MESS_TAKT_S)

    def _entscheiden(self):
        self.fertig = True
        ton = [i + 1 for i, v in enumerate(self.spitze) if v > SIGNAL_DB]
        try:
            spuren = kanaele(self.b)
        except Exception:
            return
        if not spuren or not ton:
            return
        hp = spuren[0]
        leer = [i for i in hp["inputs"] if i not in ton and i <= len(self.spitze)]
        bleibt = sorted(set(hp["inputs"]) & set(ton))
        if not leer or not bleibt:
            return
        try:
            self.b.tracks.set_inputs(hp["id"], bleibt)
        except Exception as e:
            log.warning(f"Eingang-Automatik: umstellen ging nicht: {e}")
            return
        satz = (f"🔇 Eingang {'+'.join(map(str, leer))} rauschte nur – „{hp['name']}“ hört jetzt nur auf "
                f"Eingang {'+'.join(map(str, bleibt))}")
        log.info("ZynSimple: " + satz)
        if self._melden:
            try:
                self._melden(satz)
            except Exception:
                pass
