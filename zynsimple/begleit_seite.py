# -*- coding: utf-8 -*-
"""
ZynSimple – Seite „Begleitung“ (begleitung.py): was ich höre, welcher Stil, welche Begleiter wohin.

Oben: an/aus (PLAY) und die Stile (F1 weiter · ALT+F1 zurück) · ⟳ Wechsel.
Links: „Was ich höre“ – Grundton, Leiter, Akkord, Tempo, Dichte; darunter die letzten Anschläge als Punkte
(waagerecht die Zeit – man sieht die Abstände –, senkrecht die Tonhöhe, groß = kräftig) und die betonten Achtel.
Rechts: die vier Begleiter – antippen = an/aus, Ziel antippen = wohin (automatisch, Klangteppich, Streichfett,
eine Synth-Spur, aus).
Tasten: F1 Stil · F2 Harmonie festhalten · F3 Antworten · F4 Bass · PLAY an/aus · ZS3 Wechsel · BACK zurück.
Regler: 1 Stärke · 2 Fenster (10/20/30) · 3 Dichte · 4 Abenteuer; drücken = Grundwert.
Gezeichnet wird flüssig (glatt.Zeichnung) – alle 0,3 s nur, was sich ändert. Läuft im Tk-Faden, wartet nie.
"""
import logging
import time

from . import glatt
from .zeichen import P

log = logging.getLogger("zynsimple")

REGLER = [("staerke", "Stärke"), ("fenster", "Fenster"), ("dichte", "Dichte"), ("abenteuer", "Abenteuer")]
ROLLEN_FARBE = {"teppich": "emerald", "bass": "gold", "antwort": "rose", "arpeggio": "gold2"}


class BegleitSeiteBaustein:
    @property
    def bg(self):
        try:
            from . import begleitung
            return begleitung.holen(self.bridge, self.settings)
        except Exception as e:
            log.warning(f"Begleitung: {e}")
            return None

    def open_begleitung(self):
        if self.bg is None:
            return self._flash("Begleitung ließ sich nicht laden – Protokoll ansehen")
        self.mode = "begleitung"
        self.sig = None
        self.draw_begleitung()

    def tick_begleitung(self):
        self.bg_tick = getattr(self, "bg_tick", 0) + 1
        if self.bg_tick % 4 == 0:
            self.draw_begleitung()

    def draw_begleitung(self):
        with glatt.Zeichnung(self, "begleitung"):
            self._bg_zeichnen()

    def _bg_knopf(self, x0, y0, x1, y1, text, art, extra=None, fill=None, fg=None, font=None, outline=None):
        self.rrect(x0, y0, x1, y1, 8, fill=fill or P["card2"], outline=outline or P["line"])
        self.canvas.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=self._clip_text(text, x1 - x0 - 8, font or self.f_small),
                                font=font or self.f_small, fill=fg or P["champ"])
        self.bg_hits.append((x0, y0, x1, y1, art, extra))

    def _bg_zeichnen(self):
        from . import begleitung as B
        cv = self.canvas
        self.bg_hits = []
        W, H = self._geom()
        bg = self.bg
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        if bg is None:
            return
        d = bg.bild()
        # ---- Kopf: an/aus + Stile + Wechsel
        an = d["an"]
        self._bg_knopf(8, 8, 150, 52, "♫ Begleitung " + ("AN" if an else "AUS") + "  PLAY", "an_aus",
                       fill=P["emerald"] if an else P["card2"], fg=P["black"] if an else P["champ"], font=self.f_small)
        sx = 158
        sw = (W - sx - 8 - 112 - 6 * len(B.STILE)) / len(B.STILE)
        for k, text, _ in B.STILE:
            aktiv = k == d["stil"]
            self._bg_knopf(sx, 8, sx + sw, 52, text, "stil", k, fill=P["gold"] if aktiv else P["card"],
                           fg=P["black"] if aktiv else P["champ"])
            sx += sw + 6
        self._bg_knopf(W - 118, 8, W - 8, 52, "⟳ Wechsel " + ("an" if d["wechsel"] else "aus"), "wechsel",
                       fill=P["gold2"] if d["wechsel"] else P["card"], fg=P["black"] if d["wechsel"] else P["tx2"],
                       font=self.f_tiny)
        # ---- links: was ich höre
        lx0, lx1, ly0 = 8, W * 0.56, 62
        self.rrect(lx0, ly0, lx1, H - 92, 10, fill=P["card"], outline=P["line"])
        cv.create_text(lx0 + 10, ly0 + 14, anchor="w", text=f"Was ich höre · letzte {d['fenster']} Anschläge",
                       font=self.f_tiny, fill=P["gold"])
        zeile = (f"{d['grundton'] or '…'}  ·  Akkord {d['akkord'] or '…'}{'  (fest)' if d['fest'] else ''}  ·  "
                 + (f"{d['bpm']} BPM" if d["bpm"] else "freies Tempo") + f"  ·  {d['dichte']:.1f} Töne/s")
        cv.create_text(lx0 + 10, ly0 + 34, anchor="w", text=self._clip_text(zeile, lx1 - lx0 - 20, self.f_small),
                       font=self.f_small, fill=P["champ"])
        cv.create_text(lx0 + 10, ly0 + 54, anchor="w", font=self.f_tiny, fill=P["tx2"],
                       text=self._clip_text("Leiter: " + (" ".join(d["leiter"]) or "spiel ein paar Töne"), lx1 - lx0 - 20,
                                            self.f_tiny))
        # Punkte: die letzten Anschläge (Abstände sichtbar)
        px0, px1, py0, py1 = lx0 + 10, lx1 - 10, ly0 + 70, H - 140
        cv.create_line(px0, py1, px1, py1, fill=P["line"])
        z = d["zeiten"]
        jetzt = time.monotonic()
        spanne = 8.0
        if z:
            lo, hi = min(n for _, n, _ in z), max(n for _, n, _ in z)
            for t, n, v in z:
                x = px1 - (jetzt - t) / spanne * (px1 - px0)
                if x < px0:
                    continue
                y = py1 - 6 - (0.5 if hi == lo else (n - lo) / (hi - lo)) * (py1 - py0 - 12)
                r = 3 + 5 * v / 127.0
                cv.create_oval(x - r, y - r, x + r, y + r, fill=P["gold"], outline="")
        else:
            cv.create_text((px0 + px1) / 2, (py0 + py1) / 2, text="noch keine Töne – die Handpan spielen",
                           font=self.f_small, fill=P["tx2"])
        # betonte Achtel
        ak = d.get("akzente") or [0] * 8
        aw = (lx1 - lx0 - 20) / 8
        for i, w in enumerate(ak):
            ax = lx0 + 10 + i * aw
            hgt = 4 + 22 * w
            cv.create_rectangle(ax + 3, H - 100 - hgt, ax + aw - 3, H - 100, fill=P["gold_dim"] if w < 0.45 else P["gold"],
                                outline="")
        # ---- rechts: die Begleiter
        rx0, rx1 = W * 0.56 + 8, W - 8
        rh = (H - 92 - ly0 - 3 * 6) / 4
        for i, rolle in enumerate(B.ROLLEN):
            y0 = ly0 + i * (rh + 6)
            ist = rolle in d["rollen"]
            farbe = P[ROLLEN_FARBE[rolle]]
            self.rrect(rx0, y0, rx1, y0 + rh, 10, fill="#2a2014" if ist else P["card"], outline=farbe if ist else P["line"],
                       width=2 if ist else 1)
            cv.create_text(rx0 + 10, y0 + 16, anchor="w", text=("● " if ist else "○ ") + B.ROLLEN_TEXT[rolle],
                           font=self.f_small, fill=P["champ"] if ist else P["tx2"])
            taste = {"antwort": "F3", "bass": "F4"}.get(rolle, "")
            if taste:
                cv.create_text(rx1 - 10, y0 + 16, anchor="e", text=taste, font=self.f_tiny, fill=P["gold"])
            self.bg_hits.append((rx0, y0, rx1, y0 + rh * 0.5, "rolle", rolle))
            if rolle == "teppich":
                unter = "Bordun und Akkord-Schichten wandern mit" + (" · festgehalten (F2)" if d["fest"] else "")
                cv.create_text(rx0 + 10, y0 + rh - 14, anchor="w", text=self._clip_text(unter, rx1 - rx0 - 20, self.f_tiny),
                               font=self.f_tiny, fill=P["tx2"])
            else:
                self._bg_knopf(rx0 + 8, y0 + rh * 0.5, rx1 - 8, y0 + rh - 6, "→ " + bg.ziel_text(rolle), "ziel", rolle,
                               fill=P["bg"], fg=P["gold"], font=self.f_tiny, outline=P["gold_dim"])
        # ---- unten: Regler und Hinweis
        rw = (W - 16 - 3 * 6) / 4
        for i, (key, name) in enumerate(REGLER):
            x0 = 8 + i * (rw + 6)
            wert = d["fenster"] if key == "fenster" else bg.st.get(key, 0)
            txt = f"{wert} Anschläge" if key == "fenster" else f"{int(round(float(wert) * 100))} %"
            self.rrect(x0, H - 84, x0 + rw, H - 44, 8, fill=P["card"], outline=P["line"])
            cv.create_text(x0 + 10, H - 72, anchor="w", text=f"{i + 1}  {name}", font=self.f_tiny, fill=P["champ"])
            cv.create_text(x0 + 10, H - 55, anchor="w", text=txt, font=self.f_tiny, fill=P["gold"])
            self._bg_knopf(x0 + rw - 64, H - 80, x0 + rw - 36, H - 48, "−", "wert", (key, -1), fill=P["bg"])
            self._bg_knopf(x0 + rw - 32, H - 80, x0 + rw - 4, H - 48, "+", "wert", (key, 1), fill=P["bg"])
        hinweis = ("Antwort zuletzt: " + d["antwort"] + " · " if d["antwort"] else "") + \
            "F1 Stil · F2 Harmonie festhalten · F3 Antworten · F4 Bass · ZS3 Wechsel · BACK zurück"
        cv.create_text(10, H - 26, anchor="w", text=self._clip_text(hinweis, W - 160, self.f_tiny), font=self.f_tiny,
                       fill=P["tx2"])
        self._bg_knopf(W - 140, H - 40, W - 8, H - 8, "⇠ Mischpult  BACK", "zurueck", fill=P["bg"], fg=P["gold"],
                       font=self.f_tiny, outline=P["gold_dim"])

    # ---- Bedienung ----
    def _bg_aktion(self, art, extra=None):
        bg = self.bg
        if bg is None:
            return
        from . import begleitung as B
        if art == "an_aus":
            self._flash("♫ Begleitung an – sie hört dir zu" if bg.an_aus() else "Begleitung aus")
        elif art == "stil":
            bg.stil_setzen(extra)
            self._flash("♫ Stil: " + B.STIL_TEXT[extra])
        elif art == "stil_weiter":
            self._flash("♫ Stil: " + bg.stil_weiter(extra or 1))
        elif art == "wechsel":
            self._flash("⟳ Wechsel an – der Stil wechselt von selbst" if bg.wechsel_um() else "Wechsel aus")
        elif art == "rolle":
            an = bg.rolle_um(extra)
            self._flash(f"{B.ROLLEN_TEXT[extra]}: " + ("an" if an else "aus"))
        elif art == "ziel":
            self._flash(f"{B.ROLLEN_TEXT[extra]} → {bg.ziel_weiter(extra)}")
        elif art == "fest":
            self._flash("Harmonie festgehalten" if bg.fest_um() else "Harmonie folgt wieder")
        elif art == "wert":
            key, d = extra
            if key == "fenster":
                self._flash(f"Fenster: letzte {bg.fenster_weiter(d)} Anschläge")
            else:
                self._flash(f"{dict(REGLER)[key]}: {int(round(bg.wert(key, d) * 100))} %")
        elif art == "zurueck":
            return self.begleitung_zurueck()
        self.draw_begleitung()

    def begleitung_press(self, ev):
        for h in reversed(getattr(self, "bg_hits", [])):
            if h[0] <= ev.x <= h[2] and h[1] <= ev.y <= h[3]:
                return self._bg_aktion(h[4], h[5])

    def begleitung_taste(self, role, t):
        if t != "P":
            return True
        try:
            alt = bool(self.zyngui.get_alt_mode())
        except Exception:
            alt = False
        self._touch()
        if role == "PLAY":
            self._bg_aktion("an_aus")
        elif role == "F1":
            self._bg_aktion("stil_weiter", -1 if alt else 1)
        elif role == "F2":
            self._bg_aktion("fest")
        elif role == "F3":
            self._bg_aktion("rolle", "antwort")
        elif role == "F4":
            self._bg_aktion("rolle", "bass")
        return True

    def begleitung_fremd(self, name, t):
        if t == "S" and name == "ZS3":
            self._bg_aktion("wechsel")
        return True

    def begleitung_dreh(self, i, dval):
        key = REGLER[max(0, min(3, i))][0]
        self._bg_aktion("wert", (key, 1 if dval > 0 else -1))
        return True

    def begleitung_regler_druck(self, i, t="S"):
        bg = self.bg
        key = REGLER[max(0, min(3, i))][0]
        if bg is not None:
            if key == "fenster":
                bg.st["fenster"] = 20
                bg.merken()
            else:
                bg.wert(key, grund=True)
            self._flash(f"{dict(REGLER)[key]}: zurück auf den Grundwert")
            self.draw_begleitung()
        return True

    def begleitung_zurueck(self):
        glatt.vergessen(self, "begleitung")
        self.mode = "mix"
        self.sig = None
        return True

    def begleitung_karte(self):
        """karte() der Seite: {TASTE: (Beschriftung, rgb)} – dieselbe Quelle für LEDs und Tastenbild."""
        bg = self.bg
        k = {}
        gold, gruen, rot, rosa = (150, 100, 20), (0, 140, 40), (160, 10, 10), (160, 30, 70)
        rollen = bg.rollen() if bg is not None else []
        an = bg is not None and bg.st["an"]
        k["PLAY"] = ("Begleitung an/aus", gruen if an else rot)
        k["F1"] = ("Stil weiter (ALT: zurück)", gold)
        k["F2"] = ("Harmonie festhalten", gold if bg is not None and bg.st["harmonie_fest"] else (40, 28, 6))
        k["F3"] = ("Antworten an/aus", rosa if "antwort" in rollen else (40, 8, 18))
        k["F4"] = ("Bass an/aus", gold if "bass" in rollen else (40, 28, 6))
        k["ZS3"] = ("Wechsel an/aus", gold)
        k["BACK"] = ("zurück", (150, 60, 20))
        k["STOP"] = ("Panik", (90, 0, 10))
        for i, (_, name) in enumerate(REGLER):
            k[f"DREH{i + 1}"] = (name, gold)
        return k

    def begleitung_leds(self, ws, col):
        k = self.begleitung_karte()
        self._karte_malen(ws, col, k, nur=set(k))
