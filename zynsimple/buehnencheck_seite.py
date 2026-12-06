# -*- coding: utf-8 -*-
"""
ZynSimple – Seite „Bühnen-Check“ (PAD zweimal, ⇄ Apps oder die Leiste: Ton/CPU antippen)

Prüft die ganze Kette echt am Gerät, mit dem MIDI-Weg des Mischpults (zyngemeinsam.buehne.BuehnenCheck):
Handpan kommt an (schlag sie an) · Testnote an den Streichfett-Kanal (F1 klingt / F2 nicht – ein Messschritt, kein
Dialog: ohne Antwort nach 20 s gelb) · Takt 3 s zählen · Ton raus (Pegel der Summe 1 s) · Eingang · USB-Geräte ·
Rechner (CPU, °C, Strom) · Speicher (Stunden Mitschnitt) · am Ende Auftritts-Modus an.
Oben ein großes Urteil grün/rot, unten EIN Satz „Was tun“ zum ersten roten Punkt. PLAY = nochmal prüfen.
Das Ergebnis landet im Protokoll (zynsimple.log) und in buehnen-check.log der Bibliothek (für den Fehlerbericht).

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt BuehnenCheckBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren (der Check läuft in seinem eigenen Faden).
"""

import logging

from .zeichen import FLOOR, P

log = logging.getLogger("zynsimple")
STUFE_FARBE = {"gruen": P["emerald"], "gelb": "#f5d90a", "wartet": "#f5d90a", "rot": P["rose"], "laeuft": P["gold"],
               "offen": P["tx2"]}
STUFE_GRUND = {"gruen": "#16241b", "gelb": "#2c2a10", "wartet": "#2c2a10", "rot": "#3a1218", "laeuft": "#2a2014",
               "offen": P["card"]}


class BuehnenCheckBaustein:
    """Bühnen-Check: ein Tipp prüft die ganze Kette."""

    def _bc_pegel(self, nur_eingang=False):
        werte = []
        for s in list(self.strips):
            if (s.get("kind") == "main") == nur_eingang:
                continue
            m = s.get("meter")
            if m:
                werte.append(max(m[0], m[1]))
        if not werte:
            return None
        v = max(werte)
        return None if v <= FLOOR else v

    def _bc_senden(self, ziel, daten):
        g = getattr(self.bridge, "geraete", None)
        if g is None or ziel != "din" or not hasattr(g, "senden_din"):
            return None
        return g.senden_din(daten)

    def _bc(self):
        c = getattr(self, "_bc_check", None)
        if c is None:
            b = self._zg2("buehne")
            if b is None or not hasattr(b, "BuehnenCheck"):
                return None
            c = self._bc_check = b.BuehnenCheck(
                "Mischpult", senden=self._bc_senden, ton_pegel=lambda: self._bc_pegel(False),
                eingang_pegel=lambda: self._bc_pegel(True), protokoll=lambda t: log.info("ZynSimple: " + t))
        return c

    def open_buehnencheck(self, starten=True):
        from . import dauertest
        if dauertest.gesperrt("Bühnen-Check"):
            return
        c = self._bc()
        if c is None:
            return self._flash("Bühnen-Check braucht die gemeinsame Bibliothek (zyngemeinsam 2)")
        self.mode = "buehnencheck"
        self.fokus_i = 0
        self._bc_sig = None
        if starten and not c.laeuft:
            c.starten()
        self.draw_buehnencheck()

    def tick_buehnencheck(self):
        if self.mode != "buehnencheck":
            return
        c = self._bc()
        if c is None:
            return
        sig = repr((c.punkte(), c.urteil(), c.laeuft))
        if sig != getattr(self, "_bc_sig", None):
            self.draw_buehnencheck()

    def draw_buehnencheck(self):
        cv = self.canvas
        c = self._bc()
        cv.delete("all")
        self.trk_hits = []
        W, H = self._geom()
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        if c is None:
            return
        punkte, u = c.punkte(), c.urteil()
        self._bc_sig = repr((punkte, u, c.laeuft))
        cv.create_text(16, 22, anchor="w", text="Bühnen-Check", font=self.f_big, fill=P["gold"])
        cv.create_text(W - 160, 22, anchor="e", text=f"geprüft für: Mischpult · {c.zeit}", font=self.f_tiny, fill=P["tx2"])
        self._tbtn(W - 150, 4, W - 8, 40, "← Zurück", "bc_zurueck", font=self.f_small)
        # Urteil
        y0, y1 = 46, 46 + H * 0.15
        fa = STUFE_FARBE.get(u["stufe"], P["tx2"])
        self.rrect(10, y0, W - 10, y1, 14, fill=STUFE_GRUND.get(u["stufe"], P["card"]), outline=fa, width=3)
        r = (y1 - y0) * 0.32
        cx, cy = 14 + r + 10, (y0 + y1) / 2
        cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=fa, outline="")
        cv.create_text(cx, cy, text={"gruen": "✓", "rot": "✗", "laeuft": "…"}.get(u["stufe"], "·"), font=self.f_big, fill="#ffffff")
        cv.create_text(cx + r + 14, y0 + (y1 - y0) * 0.36, anchor="w", text=u["titel"], font=self.f_big, fill=P["champ"])
        cv.create_text(cx + r + 14, y0 + (y1 - y0) * 0.74, anchor="w", font=self.f_tiny, fill=P["champ"],
                       text=self._clip_text(u["satz"], W - cx - r - 190, self.f_tiny))
        cv.create_text(W - 22, y0 + (y1 - y0) * 0.36, anchor="e", text="PLAY = nochmal", font=self.f_small, fill=P["gold"])
        self.trk_hits.append((W - 190, y0, W - 10, y1, "bc_nochmal", None))
        # Raster 3 × 3
        gy0 = y1 + 8
        was = H * 0.17
        gy1 = H - was - 8
        gw, gh = (W - 20) / 3, (gy1 - gy0) / 3
        for k, p in enumerate(punkte[:9]):
            x0, yy0 = 10 + (k % 3) * gw, gy0 + (k // 3) * gh
            x1, yy1 = x0 + gw - 6, yy0 + gh - 6
            fa = STUFE_FARBE.get(p["stufe"], P["tx2"])
            self.rrect(x0, yy0, x1, yy1, 12, fill=STUFE_GRUND.get(p["stufe"], P["card"]), outline=fa, width=2)
            rr = min(gh * 0.22, 18)
            cv.create_oval(x0 + 8, yy0 + 8, x0 + 8 + 2 * rr, yy0 + 8 + 2 * rr, fill=fa, outline="")
            cv.create_text(x0 + 8 + rr, yy0 + 8 + rr, text=p["zeichen"], font=self.f_small, fill="#ffffff" if p["stufe"] != "gelb" else P["black"])
            cv.create_text(x0 + 16 + 2 * rr, yy0 + 8 + rr, anchor="w", font=self.f_small, fill=P["champ"],
                           text=self._clip_text(p["titel"], x1 - x0 - 30 - 2 * rr, self.f_small))
            cv.create_text(x0 + 10, yy0 + 14 + 2 * rr, anchor="nw", font=self.f_tiny, fill=P["tx2"], width=x1 - x0 - 18,
                           text=p["satz"])
            if p["id"] == "testnote" and p["stufe"] == "wartet":
                bw = (x1 - x0 - 24) / 2
                self._tbtn(x0 + 8, yy1 - 30, x0 + 8 + bw, yy1 - 6, "F1 klingt", "bc_antwort", True, fill="#16301f",
                           fg=P["emerald"], outline=P["emerald"], font=self.f_tiny)
                self._tbtn(x0 + 16 + bw, yy1 - 30, x1 - 8, yy1 - 6, "F2 nicht", "bc_antwort", False, fill="#3a1218",
                           fg=P["rose"], outline=P["rose"], font=self.f_tiny)
        # Was tun
        wy0 = H - was
        self.rrect(10, wy0, W - 10, H - 6, 12, fill=P["card"], outline=P["gold"], width=2)
        cv.create_text(24, wy0 + 14, anchor="w", text="WAS TUN", font=self.f_tiny, fill=P["gold"])
        text = u["was_tun"] or ("nichts – viel Spaß beim Auftritt!" if u["stufe"] == "gruen" else
                                "warten … (Handpan anschlagen, Testnote: F1 klingt / F2 nicht)")
        cv.create_text(24, wy0 + 30, anchor="nw", text=text, font=self.f_small, fill=P["champ"], width=W - 48)
        self._fokus_zeichnen()

    def buehnencheck_press(self, ev):
        h = None
        for x in reversed(getattr(self, "trk_hits", [])):
            if x[0] <= ev.x <= x[2] and x[1] <= ev.y <= x[3]:
                h = x
                break
        if not h:
            return
        art, extra = h[4], h[5]
        if art == "bc_zurueck":
            return self.buehnencheck_zurueck()
        c = self._bc()
        if c is None:
            return
        if art == "bc_nochmal":
            if not c.starten():
                self._flash("Bühnen-Check läuft schon")
        elif art == "bc_antwort":
            c.antwort(bool(extra))
        self.draw_buehnencheck()

    def buehnencheck_taste(self, role, t):
        """PLAY = nochmal · F1 klingt · F2 nicht. → True, wenn verbraucht."""
        if t != "S":
            return role in ("PLAY", "F1", "F2")
        c = self._bc()
        if c is None:
            return False
        if role == "PLAY":
            if not c.starten():
                self._flash("Bühnen-Check läuft schon")
            self.draw_buehnencheck()
            return True
        if role in ("F1", "F2"):
            if c.antwort(role == "F1"):
                self.draw_buehnencheck()
            else:
                self._flash("F1/F2 antworten auf die Testnote, solange sie gelb wartet")
            return True
        return False

    def buehnencheck_zurueck(self):
        self.mode = "mix"
        self.sig = None
