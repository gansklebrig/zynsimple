# -*- coding: utf-8 -*-
"""
ZynSimple – Bedienung mit den Zynthian-Tasten (Fokus und Rollen)

Fokus-Rahmen für die Seiten, die man mit Drehregler/Pfeilen bedient (SEL löst aus, BACK zurück), Blättern
und das beschleunigte Rollen, solange eine Pfeiltaste gehalten wird.

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt FokusBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren.
"""

import logging
import math
import time

from .zeichen import P

log = logging.getLogger("zynsimple")


class FokusBaustein:
    """Bedienung mit den Zynthian-Tasten (Fokus und Rollen)."""

    # ------------------------------------------------------------------
    # Bedienung mit den Zynthian-Tasten: Drehregler/Pfeile wählen, SEL löst aus, BACK zurück
    # ------------------------------------------------------------------
    FOKUS_MODES = ("more", "settings", "track", "newtrack", "autogain", "tuner", "looper", "stick", "lernen", "tasten", "hotkeys",
                   "speicher", "playlists", "wlan", "bluetooth", "midiweg", "buehnencheck", "probe", "anschluesse")

    def _fokus_ziele(self):
        roh = [(h[0], h[1], h[2], h[3], h[4], None) for h in getattr(self, "more_hits", [])] if self.mode == "more" \
            else [(h[0], h[1], h[2], h[3], h[4], h[5]) for h in getattr(self, "trk_hits", [])]
        beste = {}
        for x0, y0, x1, y1, art, extra in roh:
            k = (art, repr(extra))
            fl = (x1 - x0) * (y1 - y0)
            if k not in beste or fl < beste[k][0]:
                beste[k] = (fl, (x0, y0, x1, y1))
        ziele = [v[1] for v in beste.values()]
        ziele.sort(key=lambda r: (round((r[1] + r[3]) / 2 / 24), (r[0] + r[2]) / 2))
        return ziele

    def _fokus_zeichnen(self):
        if not getattr(self, "fokus_aktiv", False) or self.mode not in self.FOKUS_MODES:
            return
        if self.mode == "stick":                 # eigener Cursor über die Zeilen (rollt mit)
            return self._stick_rahmen()
        z = self._fokus_ziele()
        if not z:
            return
        self.fokus_i = min(getattr(self, "fokus_i", 0), len(z) - 1)
        x0, y0, x1, y1 = z[self.fokus_i]
        self.canvas.delete("fokusrahmen")
        self.rrect(x0 - 3, y0 - 3, x1 + 3, y1 + 3, 12, fill="", outline=P["gold2"], width=4, tags="fokusrahmen")

    def _fokus_neu(self):
        # Nur der Rahmen wandert – die Seite selbst hat sich durch einen Tastendruck nicht geändert und wird nicht neu aufgebaut.
        # (Wer blättert oder etwas auslöst, zeichnet seine Seite selbst neu; jedes draw_… setzt den Rahmen wieder.)
        if not getattr(self, "more_hits", None) and not getattr(self, "trk_hits", None):
            self._redraw()
        self._fokus_zeichnen()

    def _blaettern(self, schritt):
        """Listen mit Seiten (Titel laden, Stick, Tasten): eine Seite weiter/zurück. True, wenn geblättert."""
        try:
            if self.mode == "stick":
                st = self.stick
                if st.get("daten") and (st["seite"] + schritt >= 0):
                    alt = st["seite"]
                    st["seite"] += schritt
                    self.draw_stick()
                    if st["seite"] != alt:
                        return True
            elif self.mode == "wlan":
                return self._wlan_blaettern(schritt)
            elif self.mode == "bluetooth":
                return self._bt_blaettern(schritt)
            elif self.mode == "anschluesse":
                return self._an_blaettern(schritt)
            elif self.mode == "tasten" and not self.tst.get("wahl"):
                alt = self.tst["seite"]
                self.tst["seite"] = max(0, alt + schritt)
                self.draw_tasten()
                return self.tst["seite"] != alt
        except Exception as e:
            log.debug(f"Blättern: {e}")
        return False

    def fokus_linear(self, schritt):
        if self.mode == "stick":
            return self.stick_nav(1 if schritt > 0 else -1)
        z = self._fokus_ziele()
        if not z:
            return
        if not getattr(self, "fokus_aktiv", False):
            self.fokus_aktiv, self.fokus_i = True, 0
        else:
            i = getattr(self, "fokus_i", 0) + schritt
            if not 0 <= i < len(z) and self._blaettern(1 if i >= len(z) else -1):
                z = self._fokus_ziele()
                self.fokus_i = 0 if i >= 0 else len(z) - 1
            else:
                self.fokus_i = i % len(z)
        self._fokus_neu()

    def fokus_richtung(self, richtung):
        if self.mode == "stick":
            return self.stick_nav({"UP": -1, "DOWN": 1}.get(richtung, richtung))
        z = self._fokus_ziele()
        if not z:
            return
        if not getattr(self, "fokus_aktiv", False):
            self.fokus_aktiv, self.fokus_i = True, 0
            return self._fokus_neu()
        self._fokus_schritt(richtung, z)
        self._fokus_neu()

    def _fokus_schritt(self, richtung, z):
        """Ein Schritt des Fokus in diese Richtung, ohne zu zeichnen. Gibt zurück: "" (stehen geblieben, Listenende),
        "zug" (Rahmen wandert) oder "seite" (umgeblättert – die Seite hat sich schon selbst neu gezeichnet)."""
        x0, y0, x1, y1 = z[min(self.fokus_i, len(z) - 1)]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        dx, dy = {"UP": (0, -1), "DOWN": (0, 1), "LEFT": (-1, 0), "RIGHT": (1, 0)}[richtung]
        best, bi = None, None
        for i, (a, b, c, d) in enumerate(z):
            mx, my = (a + c) / 2 - cx, (b + d) / 2 - cy
            vor = mx * dx + my * dy
            if vor <= 4:
                continue
            if dx and not (b < y1 and d > y0):      # links/rechts nur innerhalb derselben Zeile
                continue
            wert = vor + (abs(mx * dy) + abs(my * dx)) * 2.5
            if best is None or wert < best:
                best, bi = wert, i
        if bi is not None:
            self.fokus_i = bi
            return "zug"
        if dy and self._blaettern(dy):                # unten/oben am Rand: nächste/vorige Seite
            self.fokus_i = 0 if dy > 0 else max(0, len(self._fokus_ziele()) - 1)
            return "seite"
        return ""

    def fokus_ausloesen(self):
        if self.mode == "stick":
            return self.stick_nav("SEL")
        z = self._fokus_ziele()
        if not z:
            return
        if not getattr(self, "fokus_aktiv", False):
            self.fokus_aktiv, self.fokus_i = True, 0
            return self._fokus_neu()
        x0, y0, x1, y1 = z[min(self.fokus_i, len(z) - 1)]

        class E:
            pass
        e = E()
        e.x, e.y = (x0 + x1) / 2, (y0 + y1) / 2
        modus_vorher = self.mode
        self._fokus_tippen = True
        try:
            self.on_press(e)
            self.on_release(e)
        finally:
            self._fokus_tippen = False
        if self.mode != modus_vorher:
            self.fokus_i = 0
        if self.mode in self.FOKUS_MODES:
            self._fokus_zeichnen()

    # ------------------------------------------------------------------
    # ▲ ▼ gedrückt halten: rollt in Stufen immer schneller durch die Liste (im tk-Takt, nie blockierend)
    # Kurz getippt = ein Eintrag · ab 0,4 s ~9/s · ab 1,5 s ~18/s · ab 3 s ~55/s · ab 5 s ~180/s.
    # Loslassen oder jede andere Taste hält sofort an, am Listenende bleibt es stehen.
    # ------------------------------------------------------------------
    ROLLEN_TAKT_MS = 55
    ROLLEN_START_S = 0.4
    # (ab Sekunden, Schritte je Takt, nur jeder n-te Takt)
    ROLLEN_STUFEN = ((5.0, 10, 1), (3.0, 3, 1), (1.5, 1, 1), (0.0, 1, 2))
    _rollen_uhr = staticmethod(time.monotonic)

    def _rollen_start(self, taste, richtung):
        self._rollen_stopp()
        self._rollen = {"taste": taste, "richtung": richtung, "modus": self.mode, "t0": self._rollen_uhr(), "takt": 0,
                        "job": self.canvas.after(int(self.ROLLEN_START_S * 1000), self._rollen_takt)}

    def _rollen_stopp(self):
        r = getattr(self, "_rollen", None)
        self._rollen = None
        if r and r.get("job"):
            try:
                self.canvas.after_cancel(r["job"])
            except Exception:
                pass

    def _rollen_stufe(self, sek):
        for ab, schritte, jeder in self.ROLLEN_STUFEN:
            if sek >= ab:
                return schritte, jeder
        return 1, 2

    def _rollen_takt(self):
        r = getattr(self, "_rollen", None)
        if not r:
            return
        r["job"] = None
        if self.mode != r["modus"]:
            return self._rollen_stopp()
        schritte, jeder = self._rollen_stufe(self._rollen_uhr() - r["t0"])
        r["takt"] += 1
        if r["takt"] % jeder == 0:
            try:
                weiter = self._rollen_schritt(r["richtung"], schritte)
            except Exception as e:
                log.debug(f"Rollen: {e}")
                weiter = False
            if not weiter or self.mode != r["modus"] or getattr(self, "_rollen", None) is not r:
                return self._rollen_stopp()                  # Listenende (oder Seite gewechselt): stehen bleiben
        self._touch()
        r["job"] = self.canvas.after(self.ROLLEN_TAKT_MS, self._rollen_takt)

    def _rollen_schritt(self, richtung, anzahl):
        """`anzahl` Einträge weiter – gezeichnet wird nur einmal und nur, was nötig ist. True, wenn sich etwas bewegt hat."""
        d = 1 if richtung == "DOWN" else -1
        if self.mode == "browse":
            b = self.browser
            if not b or b.get("busy"):
                return False
            seiten = max(1, math.ceil(len(b["items"]) / 9))
            neu = max(0, min(seiten - 1, b["page"] + d * anzahl))
            if neu == b["page"]:
                return False
            b["page"] = neu
            self.draw_browser()
            return True
        if self.mode == "stick":
            st = self.stick
            if not st.get("daten") or not getattr(self, "fokus_aktiv", False):
                return False
            n = st.get("n_zeilen", 0)
            gesamt = n + len(st.get("leiste") or [])
            cur = min(st.get("cur", 0), max(0, gesamt - 1))
            neu = max(0, min(gesamt - 1, cur + d * anzahl))
            if neu == cur:
                return False
            st["cur"] = neu
            start = st.get("start", 0)
            if neu < n and not (start <= neu < start + st.get("pro", 1)):
                self.draw_stick()                       # Liste rollt mit
            else:
                self._stick_rahmen()                    # nur der Rahmen wandert
            return True
        if self.mode not in self.FOKUS_MODES:
            return False
        z = self._fokus_ziele()
        if not z or not getattr(self, "fokus_aktiv", False):
            return False
        bewegt = False
        for _ in range(anzahl):
            erg = self._fokus_schritt(richtung, z)
            if not erg:
                break
            bewegt = True
            if erg == "seite":                          # höchstens einmal je Takt umblättern
                break
        if bewegt:
            self._fokus_neu()
        return bewegt
