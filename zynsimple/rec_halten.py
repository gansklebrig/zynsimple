# -*- coding: utf-8 -*-
"""
ZynSimple – REC 5 s halten = Aufnahme an/aus (globale Regel aller Apps)

Ein versehentlicher Druck auf REC darf nie eine Aufnahme starten oder beenden. Deshalb gilt überall:
  - REC antippen (< 0,45 s) = was die Seite sonst damit tut (im Mischer: ❄ Freeze an/aus),
  - REC 5 s halten = Aufnahme starten/stoppen – mit Fortschrittsring im Bild und REC-Licht, das sich von matt zu hellem
    Rot füllt und beim Auslösen kurz blinkt; bei laufender Aufnahme pulsiert REC rot,
  - früher loslassen oder eine andere Taste/einen Regler benutzen = abbrechen, es passiert nichts.
Dasselbe gilt für den ● REC-Knopf unten im Mischer (Finger 5 s drauf) und für einen eigenen Hotkey „Aufnahme an/aus“.

Die Logik steckt in der gemeinsamen Bibliothek (zyngemeinsam.tasten.HalteTaste, ab API 2.1); fehlt sie in der
installierten Fassung, wird die mitgelieferte Datei aus gemeinsam/ geladen.

Baustein der Mischpult-Oberfläche (Mixin); läuft im Tk-Hauptfaden und blockiert nie (Takt per canvas.after).
"""

import importlib.util
import logging
import os
import time

from .zeichen import P

log = logging.getLogger("zynsimple")

TAKT_MS = 50
ADMIN_GUELTIG_S = 120.0         # länger „gehaltenes“ ADMIN zählt nicht mehr (verlorenes Loslassen)
_KLASSE = {}


def halte_klasse():
    """tasten.HalteTaste der Bibliothek (installiert oder gemeinsam/ im Repo) – oder None."""
    if "k" in _KLASSE:
        return _KLASSE["k"]
    k = None
    try:
        from . import zg
        tg = zg.modul("tasten", 2)
        if tg is not None and getattr(tg, "HAT_HALTETASTE", False):
            k = tg.HalteTaste
    except Exception as e:
        log.debug(f"REC halten: Bibliothek: {e}")
    if k is None:                                   # ältere installierte Bibliothek: die mitgelieferte Datei nehmen
        p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "gemeinsam", "zyngemeinsam", "tasten.py")
        try:
            spec = importlib.util.spec_from_file_location("zs_tasten_ersatz", p)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            k = m.HalteTaste
        except Exception as e:
            log.warning(f"REC halten: keine HalteTaste ({e})")
    _KLASSE["k"] = k
    return k


def rec_halten_s():
    try:
        from . import zg
        tg = zg.modul("tasten", 2)
        return float(getattr(tg, "REC_HALTEN_S", 5.0))
    except Exception:
        return 5.0


class RecHaltenBaustein:
    """REC 5 s halten = Aufnahme an/aus – Taste REC, ● REC-Knopf und Hotkey „Aufnahme“."""

    # Uhr der Halte-Taste – Tests stellen sie auf simulierte Zeit
    _halte_uhr = staticmethod(time.monotonic)

    def rec_ht(self):
        ht = getattr(self, "_rec_ht", None)
        if ht is None:
            k = halte_klasse()
            if k is None:
                return None
            try:                                        # seit Bibliothek 2.7: ADMIN + REC zusammen halten
                ht = k("REC", rec_halten_s(), self._rec_fertig, uhr=lambda: self._halte_uhr(),
                       partner=self._admin_gehalten)
            except TypeError:                           # ältere HalteTaste ohne Partner
                ht = k("REC", rec_halten_s(), self._rec_fertig, uhr=lambda: self._halte_uhr())
            self._rec_ht = ht
            self._rec_idx = None
            self._rec_takt = None
            self._rec_items = []
        return ht

    def _admin_gehalten(self):
        """Wird gerade ADMIN gehalten (Taste oben links, „OPT / ADMIN“, Funktion MENU)? (tasten_eingabe.switch merkt es)"""
        # Zählt nur frisch: geht ein Loslassen verloren (Seitenwechsel, Hänger), darf ADMIN nicht ewig „gehalten“ bleiben –
        # sonst nähme REC allein irgendwann doch auf (Zufallstest, Saat 10/11)
        if not getattr(self, "_admin_unten", False):
            return False
        if self._halte_uhr() - getattr(self, "_admin_seit", 0.0) > ADMIN_GUELTIG_S:
            self._admin_unten = False
            return False
        return True

    def rec_halten_start(self, quelle="taste", idx=None):
        """REC (bzw. der Knopf oder der Hotkey) wurde gedrückt."""
        ht = self.rec_ht()
        if ht is None:
            return
        if self._admin_gehalten():
            self._admin_benutzt = True                  # ADMIN öffnet beim Loslassen dann nicht das Menü
        ht.druck()
        self._rec_idx = idx
        self._rec_quelle = quelle
        self._rec_takt_planen()

    def rec_halten_los(self):
        """Losgelassen → "fertig" | "antippen" | "abgebrochen" | "" (siehe HalteTaste.los)."""
        ht = getattr(self, "_rec_ht", None)
        if ht is None:
            return ""
        durch_andere = bool(ht.abgebrochen)              # andere Taste: das wurde schon gemeldet
        erg = ht.los()
        self._rec_idx = None
        ohne = bool(getattr(ht, "ohne_partner", False))
        if erg == "abgebrochen" and ohne:
            self._flash("● Aufnahme nur mit " + ht.hinweis(bool(self.rec_on)))
        elif erg == "abgebrochen" and not durch_andere:
            self._flash("● REC zu früh losgelassen – Aufnahme unverändert (" + self._rec_satz() + ")")
        elif erg == "antippen" and getattr(self, "_rec_quelle", "") != "taste":
            self._flash("● Aufnahme: " + self._rec_satz())
        self._rec_bild()
        return erg

    @staticmethod
    def _rec_ohne_admin(ht):
        """REC wird ohne ADMIN gehalten (länger als ein Antippen): dann zeigt der Ring, wie es geht."""
        return bool(getattr(ht, "ohne_partner", False)) and ht.gedrueckt() and ht.vorlauf <= ht.dauer() < 4.0

    def _rec_satz(self):
        """„ADMIN + REC 5 s halten = Aufnahme starten“ – oder ohne Partner (ältere Bibliothek) „REC 5 s halten …“"""
        ht = self.rec_ht()
        if ht is not None and hasattr(ht, "hinweis"):
            return ht.hinweis(bool(self.rec_on))
        return "REC 5 s halten = Aufnahme " + ("beenden" if self.rec_on else "starten")

    def rec_halten_andere(self, idx=None):
        """Andere Taste oder Regler während des Haltens: abbrechen."""
        ht = getattr(self, "_rec_ht", None)
        if ht is None or not ht.gehalten() or (idx is not None and idx == getattr(self, "_rec_idx", None)):
            return False
        if ht.andere_taste():
            self._flash("● Aufnahme abgebrochen – andere Taste")
            self._rec_bild()
            return True
        return False

    def rec_led(self):
        """Farbe der REC-Taste (Fortschritt, Blinken, Puls) oder None = Farbe der Seite."""
        ht = getattr(self, "_rec_ht", None)
        if ht is None:
            return (int(200 * self._rec_puls()), 10, 5) if self.rec_on else None
        return ht.led(bool(self.rec_on))

    def _rec_puls(self):
        import math
        return 0.2 + 0.8 * (0.5 + 0.5 * math.sin(2 * math.pi * self._halte_uhr() / 1.2))

    # ---- Takt und Bild ----
    def _rec_takt_planen(self):
        if getattr(self, "_rec_takt", None) is None:
            try:
                self._rec_takt = self.canvas.after(TAKT_MS, self._rec_tick)
            except Exception:
                self._rec_takt = None

    def _rec_tick(self):
        self._rec_takt = None
        ht = getattr(self, "_rec_ht", None)
        if ht is None:
            return
        try:
            ht.tick()
            self._rec_bild()
        except Exception as e:
            log.warning(f"REC halten: {e}")
        if ht.gehalten() or ht.blinkt() or (getattr(ht, "ohne_partner", False) and ht.gedrueckt() and ht.dauer() < 4.5):
            self._rec_takt_planen()

    def _rec_fertig(self):
        """5 s gehalten: Aufnahme umschalten (über die Brücke – kehrt sofort zurück)."""
        try:
            r = self.bridge.action(None, "hf_rec") or {}
        except Exception as e:
            self._flash(f"Aufnahme: {e}")
            return
        if "on" in r:
            self.rec_on = bool(r["on"])
        else:
            self.rec_on = not self.rec_on
        self._flash(r.get("text") or ("● Aufnahme läuft" if self.rec_on else "■ Aufnahme beendet"))
        self.sig = None

    def _rec_bild(self):
        """Fortschrittsring über der Seite – nur solange gehalten; Teile werden verschoben/umgefärbt, nicht neu gebaut."""
        cv = self.canvas
        ht = getattr(self, "_rec_ht", None)
        items = getattr(self, "_rec_items", [])
        zeigen = ht is not None and (ht.zeigt() or self._rec_ohne_admin(ht))
        if not zeigen:
            for i in items:
                try:
                    cv.delete(i)
                except Exception:
                    pass
            self._rec_items = []
            return
        W, H = self._geom()
        r = max(34, int(min(W, H) * 0.11))
        bw, bh = max(260, int(W * 0.46)), r * 2 + max(56, int(H * 0.16))
        x0, y0 = (W - bw) / 2, (H - bh) / 2
        cx, cy = W / 2, y0 + 14 + r
        p = ht.fortschritt()
        text = ht.text(bool(self.rec_on))
        lebt = bool(items) and all(cv.type(i) for i in items)
        if not lebt:                                    # Seite wurde neu gezeichnet (oder erstes Mal): einmal anlegen
            for i in items:
                try:
                    cv.delete(i)
                except Exception:
                    pass
            karte = self.rrect(x0, y0, x0 + bw, y0 + bh, 16, fill=P["card"], outline=P["rose"], width=2)
            spur = cv.create_oval(cx - r, cy - r, cx + r, cy + r, outline=P["line"], width=8)
            bogen = cv.create_arc(cx - r, cy - r, cx + r, cy + r, start=90, extent=-359.9 * p, style="arc",
                                  outline=P["rose"], width=8)
            punkt = cv.create_text(cx, cy, text="● REC", font=self.f_mid, fill=P["rose"])
            zeile = cv.create_text(cx, y0 + bh - 26, text=text, font=self.f_small, fill=P["champ"], width=bw - 24)
            self._rec_items = items = [karte, spur, bogen, punkt, zeile]
        else:
            cv.itemconfig(items[2], extent=-359.9 * p)
            cv.itemconfig(items[4], text=text)
        for i in items:
            try:
                cv.tag_raise(i)
            except Exception:
                pass
