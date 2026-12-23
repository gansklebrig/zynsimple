# -*- coding: utf-8 -*-
"""
DJ-Pult – ADMIN + REC 5 s halten = Set-Aufnahme an/aus (globale Regel aller Apps).

Der DJ-Helfer gibt REC nicht mehr an Mixxx weiter, sondern wertet es hier aus (zyngemeinsam.tasten.HalteTaste):
  - ADMIN + REC 5 s am Stück halten → Mixxx schaltet die Aufnahme um (dieselbe Aktion wie der Hotkey „Set aufnehmen“),
  - währenddessen zeigt die Hinweisleiste „▰▰▰▱▱ weiter halten → Aufnahme starten (3 s)“, das REC-Licht füllt sich von
    matt zu hellem Rot und blinkt beim Auslösen; läuft die Aufnahme, pulsiert REC rot,
  - früher loslassen oder eine andere Taste/einen Regler benutzen = abbrechen, es passiert nichts.
Ein eigener Hotkey „Set aufnehmen“ geht denselben Weg (erst nach 5 s Halten).

Reine Logik ohne Faden, ohne Hardware testbar (Uhr einsetzbar): tests/dj_rec_test.py.
"""
import importlib.util
import os
import sys
import time

HIER = os.path.dirname(os.path.abspath(__file__))
_KLASSE = {}


def halte_modul():
    """zyngemeinsam.tasten mit HalteTaste (installiert, sonst gemeinsam/ im Repo bzw. auf dem Gerät)."""
    if "m" in _KLASSE:
        return _KLASSE["m"]
    m = None
    try:
        if HIER not in sys.path:
            sys.path.append(HIER)
        import zg
        tg = zg.modul("tasten", 2)
        if tg is not None and getattr(tg, "HAT_HALTETASTE", False):
            m = tg
    except Exception:
        m = None
    if m is None:
        p = os.path.join(os.path.dirname(HIER), "gemeinsam", "zyngemeinsam", "tasten.py")
        try:
            spec = importlib.util.spec_from_file_location("dj_tasten_ersatz", p)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
        except Exception:
            m = None
    _KLASSE["m"] = m
    return m


class RecHalten:
    """ausloesen(): Aufnahme in Mixxx umschalten · hud(text): Hinweisleiste · darf(): False = gesperrt (Dauertest)."""

    def __init__(self, ausloesen, hud=None, darf=None, uhr=None, partner=None):
        m = halte_modul()
        self.uhr = uhr or time.monotonic
        self.ausloesen = ausloesen
        self.hud = hud or (lambda t: None)
        self.darf = darf or (lambda: True)
        self.laeuft = False                # läuft die Aufnahme? (meldet Mixxx über die REC-LED)
        self.idx = None
        self._text = None
        self.ht = None
        if m:
            try:                           # seit Bibliothek 2.7: ADMIN + REC zusammen halten
                self.ht = m.HalteTaste("REC", getattr(m, "REC_HALTEN_S", 5.0), self._fertig, uhr=self.uhr, partner=partner)
            except TypeError:
                self.ht = m.HalteTaste("REC", getattr(m, "REC_HALTEN_S", 5.0), self._fertig, uhr=self.uhr)

    def druck(self, idx=None, jetzt=None):
        if self.ht is None:
            return
        self.ht.druck(jetzt)
        self.idx = idx
        self._text = None

    def los(self, jetzt=None):
        if self.ht is None:
            return ""
        durch_andere = bool(self.ht.abgebrochen)
        erg = self.ht.los(jetzt)
        self.idx = None
        if erg == "antippen" or (erg == "abgebrochen" and getattr(self.ht, "ohne_partner", False)):
            self.hud("T|● Aufnahme: " + self.satz())
        elif erg == "abgebrochen" and not durch_andere:
            self.hud("T|● REC zu früh losgelassen – Aufnahme unverändert (" + self.satz() + ")")
        return erg

    def satz(self):
        if self.ht is not None and hasattr(self.ht, "hinweis"):
            return self.ht.hinweis(self.laeuft)
        return "ADMIN + REC 5 s halten = Aufnahme " + ("beenden" if self.laeuft else "starten")

    def andere(self, idx=None, jetzt=None):
        """Andere Taste oder Regler: Halten abbrechen."""
        if self.ht is None or (idx is not None and idx == self.idx):
            return False
        if self.ht.andere_taste(jetzt):
            self.hud("T|● Aufnahme abgebrochen – andere Taste")
            return True
        return False

    def tick(self, jetzt=None):
        """Im Takt des Helfers. → Farbe für die REC-LED oder None (= Farbe, die Mixxx gesetzt hat)."""
        if self.ht is None:
            return None
        j = self.uhr() if jetzt is None else jetzt
        self.ht.tick(j)
        if self.ht.zeigt(j):
            t = f"T|● {self.ht.balken(10, j)}  {self.ht.text(self.laeuft, j)}"
            if t != self._text:
                self._text = t
                self.hud(t)
        return self.ht.led(self.laeuft, j)

    def _fertig(self):
        if not self.darf():
            self.hud("T|Dauertest läuft – keine Aufnahme")
            return
        self.ausloesen()
        self.hud("T|■ Aufnahme wird beendet …" if self.laeuft else "T|● Aufnahme startet …")
