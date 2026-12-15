# -*- coding: utf-8 -*-
"""
ZynSimple – Keytar anlernen, Tasten belegen, Hotkeys

Die Seiten rund um die Bedienelemente: Keytar/Gerät anlernen (Taste drücken → Gerät und Kanal erkannt → Synth
wählen), Tasten belegen (Funktion auf eine andere Taste legen, Tausch) und Hotkeys (Funktion wählen, dann Tasten
drücken; für Mischpult, DJ-Pult, Barden Beats, Tekk-Maschine).

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt TastenSeitenBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren.
"""

import math
import time

from .zeichen import P


class TastenSeitenBaustein:
    """Keytar anlernen, Tasten belegen, Hotkeys."""

    # ------------------------------------------------------------------
    # Keytar anlernen: Taste drücken → Gerät und Kanal erkannt → Synth wählen
    # ------------------------------------------------------------------
    def open_lernen(self, was="keytar"):
        g = getattr(self.bridge, "geraete", None)
        if g is None:
            self._flash("MIDI mithören geht hier nicht")
            return
        self.lern = {"t0": time.monotonic(), "ergebnis": None, "was": was}
        lern = self.lern

        def treffer(geraet, kanal):
            lern["ergebnis"] = (geraet, kanal)
        g.lernen(treffer)
        self.mode = "lernen"
        self.fokus_i = 0
        self.draw_lernen()

    def draw_lernen(self):
        cv = self.canvas
        cv.delete("all")
        self.trk_hits = []
        W, H = self._geom()
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        hp = self.lern.get("was") == "handpan"
        cv.create_text(W / 2, H * 0.2, text="◎ Handpan anlernen" if hp else "🎸 Keytar anlernen", font=self.f_huge,
                       fill=P["gold"])
        n = int((time.monotonic() - self.lern["t0"]) * 2) % 4
        cv.create_text(W / 2, H * 0.42, text=("Spiel jetzt einen Ton auf der Handpan" if hp
                                              else "Drück jetzt eine Taste auf der Keytar") + "." * n,
                       font=self.f_big, fill=P["champ"])
        cv.create_text(W / 2, H * 0.55, width=W - 80, justify="center", font=self.f_small, fill=P["tx2"],
                       text=("Der Zynthian merkt sich Buchse und MIDI-Kanal der Handpan. Danach suchst du einen Klang aus, "
                             "der mitspielt – und kannst die Töne zusätzlich an den Streichfett weitergeben "
                             "(Einstellungen → Geräte)." if hp else
                             "Der Zynthian merkt sich, an welcher Buchse und auf welchem MIDI-Kanal sie sendet. "
                             "Danach suchst du den Klang aus – und am Display steht immer, welcher Ton gerade spielt."))
        self._tbtn(W / 2 - 120, H * 0.72, W / 2 + 120, H * 0.72 + 56, "Abbrechen", "l_ab", font=self.f_mid)

    def tick_lernen(self):
        r = self.lern.get("ergebnis")
        if not r:
            return self.draw_lernen()
        geraet, kanal = r
        from . import settings as st
        if self.lern.get("was") == "handpan":
            st.save(self.settings, {"handpan_geraet": geraet, "handpan_kanal": kanal})
            try:
                self.bridge.geraete.start()
            except Exception:
                pass
            self._flash(f"Handpan erkannt: „{geraet}“, Kanal {kanal + 1} – jetzt den Klang wählen, der mitspielt")
            self.open_synth_browser(kanal=kanal, titel="Handpan-Synth")
            return
        st.save(self.settings, {"keytar_geraet": geraet, "keytar_kanal": kanal,
                                "ton_anzeige": self.settings.get("ton_anzeige") if self.settings.get("ton_anzeige") != "aus"
                                else "keytar"})
        try:
            self.bridge.geraete.multi_setzen({geraet})
        except Exception:
            pass
        self._flash(f"Keytar erkannt: „{geraet}“, Kanal {kanal + 1} – jetzt den Klang wählen")
        self.open_synth_browser(kanal=kanal, titel="Keytar")

    def lern_press(self, ev):
        h = next((hh for hh in reversed(self.trk_hits) if hh[0] <= ev.x <= hh[2] and hh[1] <= ev.y <= hh[3]), None)
        if h and h[4] == "l_ab":
            self.lern_ab()

    def lern_ab(self):
        try:
            self.bridge.geraete.lernen_abbrechen()
        except Exception:
            pass
        self.mode = "mix"
        self.sig = None

    # ------------------------------------------------------------------
    # Tasten belegen: jede Funktion auflisten, auf eine andere Taste legen (Tausch)
    # ------------------------------------------------------------------
    def open_tasten(self, modus="mischer"):
        self.tst = {"modus": modus, "seite": 0, "wahl": None, "armed": 0}
        self.mode = "tasten"
        self.fokus_i = 0
        self.draw_tasten()

    def draw_tasten(self):
        from . import dj
        tb = dj.tasten_modul()
        cv = self.canvas
        cv.delete("all")
        self.trk_hits = []
        W, H = self._geom()
        t = self.tst
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        cv.create_text(20, 28, anchor="w", text="⌨ Tasten belegen", font=self.f_big, fill=P["gold"])
        self._tbtn(W - 150, 8, W - 12, 50, "✓ Fertig", "u_zu", fill=P["gold"], fg=P["black"], font=self.f_small)
        # Reiter: Mischer · DJ-Pult · Barden Beats
        tx = 20
        tw = (W - 40 - 16) / 3
        for m in ("mischer", "dj", "barden"):
            an = m == t["modus"]
            self._tbtn(tx, 58, tx + tw, 98, tb.MODUS_NAME[m], "u_modus", m, fill="#2a2014" if an else None,
                       outline=P["gold"] if an else None, fg=P["gold"] if an else None, font=self.f_small)
            tx += tw + 8
        if t["wahl"]:
            return self._tasten_auswahl(tb, W, H)
        rows = tb.liste(t["modus"])
        y0, y1 = 108, H - 70
        rh = max(44, int(H / 10.5))
        pro = max(1, int((y1 - y0) // rh))
        seiten = max(1, math.ceil(len(rows) / pro))
        t["seite"] = min(t["seite"], seiten - 1)
        for k, r in enumerate(rows[t["seite"] * pro:(t["seite"] + 1) * pro]):
            ya, yb = y0 + k * rh + 2, y0 + (k + 1) * rh - 2
            self.rrect(14, ya, W - 14, yb, 12, fill="#2a2014" if r["geaendert"] else P["card"],
                       outline=P["gold_dim"] if r["geaendert"] else P["line"])
            text = r["kurz"]
            mehr = " · ".join(x for x in ((f"ALT: {r['alt']}" if r["alt"] else ""),
                                          (f"halten: {r['halten']}" if r["halten"] else "")) if x)
            cv.create_text(28, ya + (yb - ya) * (0.36 if mehr else 0.5), anchor="w", font=self.f_small,
                           fill=P["champ"], text=self._clip_text(text, W * 0.62, self.f_small))
            if mehr:
                cv.create_text(28, ya + (yb - ya) * 0.72, anchor="w", font=self.f_tiny, fill=P["tx2"],
                               text=self._clip_text(mehr, W * 0.62, self.f_tiny))
            bw = max(110, W * 0.2)
            lab = r["taste_name"] + ("  (sonst " + r["name"] + ")" if r["geaendert"] else "")
            self._tbtn(W - 22 - bw * 1.35, ya + 4, W - 22, yb - 4, "Taste: " + lab, "u_fkt", r["funktion"],
                       fill=P["gold"] if r["geaendert"] else None, fg=P["black"] if r["geaendert"] else P["gold"],
                       font=self.f_tiny)
            self.trk_hits.append((14, ya, W - 22 - bw * 1.35, yb, "u_fkt", r["funktion"]))
        by0, by1 = H - 60, H - 10
        bx = 14
        if seiten > 1:
            self._tbtn(bx, by0, bx + 56, by1, "▲", "u_seite", -1, font=self.f_small)
            cv.create_text(bx + 92, (by0 + by1) / 2, text=f"{t['seite'] + 1}/{seiten}", font=self.f_tiny, fill=P["tx2"])
            self._tbtn(bx + 128, by0, bx + 184, by1, "▼", "u_seite", 1, font=self.f_small)
            bx += 196
        cv.create_text(bx + 6, (by0 + by1) / 2, anchor="w", font=self.f_tiny, fill=P["tx2"], width=W - bx - 290,
                       text="Zeile antippen → neue Taste wählen · die zwei Tasten tauschen · BACK bleibt immer BACK")
        armed = t["armed"] > time.monotonic()
        self._tbtn(W - 264, by0, W - 14, by1, "Wirklich?" if armed else "↺ Standard", "u_reset",
                   fill=P["rose"] if armed else None, fg="#ffffff" if armed else None, font=self.f_small)

    def _tasten_auswahl(self, tb, W, H):
        """Auswahl der neuen Taste – so angeordnet wie am Gerät."""
        cv = self.canvas
        t = self.tst
        f = t["wahl"]
        fk = tb.FUNKTIONEN.get(t["modus"], {}).get(f, ("", "", ""))[0]
        cv.create_text(W / 2, 118, text=f"„{fk}“ auf welche Taste?", font=self.f_mid, fill=P["champ"])
        k = tb.karte(t["modus"])
        jetzt = tb.taste(t["modus"], f)
        gx0, gy0, gx1, gy1 = W * 0.12, 140, W * 0.88, H - 66
        cw, ch = (gx1 - gx0) / 4, (gy1 - gy0) / 5
        for zi, zeile in enumerate(tb.LAYOUT):
            for si, phys in enumerate(zeile):
                x0, y0 = gx0 + si * cw, gy0 + zi * ch
                frei = phys in k
                hier = phys == jetzt
                fkt = k.get(phys)
                sub = (tb.FUNKTIONEN.get(t["modus"], {}).get(fkt, ("",))[0] if frei else "fest")
                self._tbtn(x0 + 3, y0 + 3, x0 + cw - 3, y0 + ch - 3, tb.ANZEIGE.get(phys, phys), "u_ziel" if frei else "u_nix",
                           phys, sub=self._clip_text(sub, cw - 10, self.f_tiny), on=frei,
                           fill=P["gold"] if hier else None, fg=P["black"] if hier else None, font=self.f_small)
        self._tbtn(W / 2 - 110, H - 58, W / 2 + 110, H - 10, "Abbrechen", "u_ab", font=self.f_small)

    def tasten_press(self, ev):
        h = next((hh for hh in reversed(self.trk_hits) if hh[0] <= ev.x <= hh[2] and hh[1] <= ev.y <= hh[3]), None)
        if not h:
            return
        art, extra = h[4], h[5]
        from . import dj
        tb = dj.tasten_modul()
        t = self.tst
        if art == "u_zu":
            self.mode = "settings"
            return self.draw_settings()
        if art == "u_modus":
            t.update(modus=extra, seite=0, wahl=None)
        elif art == "u_seite":
            t["seite"] = max(0, t["seite"] + extra)
        elif art == "u_fkt":
            t["wahl"] = extra
        elif art == "u_ab":
            t["wahl"] = None
        elif art == "u_ziel":
            # Schreiben (Sperre + fsync) nie im Tk-Faden abwarten: steht die Karte, geht das Bild weiter und die
            # Meldung kommt nach (hintergrund.ausfuehren_kurz) – sonst stand die Oberfläche so lange.
            modus, wahl = t["modus"], t["wahl"]

            def getauscht(ok, w, modus=modus, wahl=wahl, extra=extra):
                self._flash(f"{tb.ANZEIGE.get(extra, extra)}: jetzt „{tb.FUNKTIONEN[modus].get(wahl, ('',))[0]}“" if ok else str(w))
                if self.mode == "tasten":
                    self.draw_tasten()
            from . import hintergrund
            hintergrund.ausfuehren_kurz(lambda: tb.tauschen(modus, wahl, extra), getauscht, name="zs-tasten")
            t["wahl"] = None
        elif art == "u_reset":
            if t["armed"] > time.monotonic():
                modus = t["modus"]

                def zurueck(ok, w, modus=modus):
                    self._flash(f"{tb.MODUS_NAME[modus]}: alle Tasten wieder wie ab Werk" if ok else str(w))
                    if self.mode == "tasten":
                        self.draw_tasten()
                from . import hintergrund
                hintergrund.ausfuehren_kurz(lambda: tb.zuruecksetzen(modus), zurueck, name="zs-tasten")
                t["armed"] = 0
            else:
                t["armed"] = time.monotonic() + 3
                self.canvas.after(3100, lambda: self.mode == "tasten" and self.draw_tasten())
        self.fokus_i = 0 if art in ("u_modus", "u_fkt", "u_ab", "u_ziel") else self.fokus_i
        self.draw_tasten()

    # ------------------------------------------------------------------
    # Hotkeys: Funktion wählen, dann Tasten drücken (für Mischpult, DJ-Pult, Barden Beats, Tekk-Maschine)
    # ------------------------------------------------------------------
    def open_hotkeys(self, programm="mischer"):
        self.hk = {"programm": programm, "gruppe": None, "seite": 0, "aktion": None, "lerner": None,
                   "vorher": None, "ersetzt": None}
        self.mode = "hotkeys"
        self.fokus_i = 0
        self.draw_hotkeys()

    def draw_hotkeys(self):
        from . import dj
        km = dj.kombis_modul()
        cv = self.canvas
        cv.delete("all")
        self.trk_hits = []
        W, H = self._geom()
        h = self.hk
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        cv.create_text(20, 26, anchor="w", text="⌨ Hotkeys", font=self.f_big, fill=P["gold"])
        cv.create_text(170, 26, anchor="w", font=self.f_tiny, fill=P["tx2"], width=W - 340,
                       text="Funktion antippen, dann die Tasten drücken – bis zu 3 zusammen, oder Tasten halten + Regler drehen")
        self._tbtn(W - 150, 6, W - 12, 46, "✓ Fertig", "h_zu", fill=P["gold"], fg=P["black"], font=self.f_small)
        tx, tw = 14, (W - 28 - 24) / 4
        for p_, name in km.PROGRAMME.items():
            an = p_ == h["programm"]
            self._tbtn(tx, 52, tx + tw, 88, name, "h_prog", p_, fill="#2a2014" if an else None,
                       outline=P["gold"] if an else None, fg=P["gold"] if an else None, font=self.f_small)
            tx += tw + 8
        kat = km.katalog(h["programm"])
        if not kat:
            cv.create_text(W / 2, H / 2, width=W - 80, justify="center", font=self.f_mid, fill=P["champ"],
                           text=f"{km.PROGRAMME[h['programm']]} kennt eigene Hotkeys noch nicht – kommt mit seinem nächsten "
                                "Update. Bis dahin: Einstellungen → Tasten belegen.")
            return self._fokus_zeichnen()
        gruppen = []
        for a_ in kat:
            if a_["gruppe"] not in gruppen:
                gruppen.append(a_["gruppe"])
        if h["gruppe"] not in gruppen:
            h["gruppe"], h["seite"] = gruppen[0], 0
        gh = (H - 100) / len(gruppen)
        for i, g in enumerate(gruppen):
            y0 = 96 + i * gh
            an = g == h["gruppe"]
            self._tbtn(14, y0 + 1, 184, y0 + gh - 1, f"{km.SYMBOL.get(g, '•')} {g}", "h_gruppe", g,
                       fill="#2a2014" if an else None, outline=P["gold"] if an else None, fg=P["gold"] if an else None,
                       font=self.f_tiny)
        liste = [a_ for a_ in kat if a_["gruppe"] == h["gruppe"]]
        pro = 10
        seiten = max(1, math.ceil(len(liste) / pro))
        h["seite"] = min(h["seite"], seiten - 1)
        x0, x1 = 194, W - 14
        rh = (H - 100 - (40 if seiten > 1 else 0)) / 5
        cw = (x1 - x0) / 2
        std = km.STANDARD.get(h["programm"], {})
        for j, a_ in enumerate(liste[h["seite"] * pro:(h["seite"] + 1) * pro]):
            xx, yy = x0 + (j % 2) * cw, 96 + (j // 2) * rh
            bel = km.belegung_text(h["programm"], a_["id"])
            sub = ("⌨ " + bel) if bel else (("Standard: " + std[a_["id"]]) if a_["id"] in std
                                                             else "frei – antippen zum Belegen")
            sub += {"halten": " · solange gedrückt", "drehen": " · Tasten + Regler"}.get(a_["art"], "")
            self._tbtn(xx + 3, yy + 2, xx + cw - 3, yy + rh - 2, a_["name"], "h_aktion", a_["id"], sub=sub,
                       outline=P["gold"] if bel else None, font=self.f_small)
        if seiten > 1:
            self._tbtn(x0 + 3, H - 42, x1 - 3, H - 6, f"Seite {h['seite'] + 1}/{seiten} · weiter →", "h_seite",
                       font=self.f_small)
        self._fokus_zeichnen()

    def draw_hklernen(self):
        from . import dj
        km = dj.kombis_modul()
        tb = dj.tasten_modul()
        cv = self.canvas
        cv.delete("all")
        self.trk_hits = []
        W, H = self._geom()
        h = self.hk
        L = h["lerner"]
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        cv.create_text(W / 2, 28, text=f"„{km.name_von(h['programm'], h['aktion'])}“ · {km.PROGRAMME[h['programm']]}",
                       font=self.f_big, fill=P["gold"], width=W - 40)
        drehen = any(x["id"] == h["aktion"] and x["art"] == "drehen" for x in km.katalog(h["programm"]))
        if L.fertig:
            text, farbe = "✓ " + km.beschreiben(L.fertig) + " – gespeichert", P["emerald"]
        elif L.reihe:
            text, farbe = km.beschreiben(L.reihe) + " …", P["champ"]
        elif drehen:
            text, farbe = "Jetzt Tasten halten (1–3) und dabei einen Drehregler drehen", P["champ"]
        else:
            text, farbe = "Jetzt die Tasten drücken – bis zu drei zusammen.\nDie zuletzt gedrückte löst aus, die anderen hältst du.", P["champ"]
        cv.create_text(W / 2, 84, text=text, font=self.f_mid, fill=farbe, justify="center", width=W - 60)
        if L.fehler:
            cv.create_text(W / 2, 128, text="⚠ " + L.fehler, font=self.f_small, fill=P["rose"], width=W - 60)
        elif h["ersetzt"]:
            cv.create_text(W / 2, 128, text="ersetzt: " + km.name_von(h["programm"], h["ersetzt"]) + " (lag vorher dort)",
                           font=self.f_small, fill=P["gold"], width=W - 60)
        gx0, gy0, gx1, gy1 = W * 0.28, 150, W * 0.72, H - 74
        cw, ch = (gx1 - gx0) / 4, (gy1 - gy0) / 5
        an = set(L.gehalten) | set(L.fertig or [])
        for zi, zeile in enumerate(tb.LAYOUT):
            for si, phys in enumerate(zeile):
                x0, y0 = gx0 + si * cw, gy0 + zi * ch
                fest = phys in km.FEST
                self.rrect(x0 + 2, y0 + 2, x0 + cw - 2, y0 + ch - 2, 8,
                           fill=P["gold"] if phys in an else (P["bg"] if fest else P["card"]), outline=P["line"])
                cv.create_text(x0 + cw / 2, y0 + ch / 2, text=tb.ANZEIGE.get(phys, phys), font=self.f_tiny,
                               fill=P["black"] if phys in an else (P["tx2"] if fest else P["champ"]))
        y0, y1 = H - 62, H - 8
        if L.fertig:
            self._tbtn(14, y0, W / 3 - 4, y1, "✓ Fertig", "h_ok", fill=P["gold"], fg=P["black"], font=self.f_small)
            self._tbtn(W / 3 + 4, y0, 2 * W / 3 - 4, y1, "↶ Rückgängig", "h_undo", font=self.f_small)
            self._tbtn(2 * W / 3 + 4, y0, W - 14, y1, "↻ Andere Tasten", "h_neu", font=self.f_small)
        else:
            bel = km.belegung(h["programm"], h["aktion"])
            self._tbtn(14, y0, W / 2 - 4, y1, "✕ Belegung löschen", "h_weg" if bel else "h_nix",
                       sub="dann gilt wieder der Standard" if bel else "ist nicht belegt", on=bool(bel), font=self.f_small)
            self._tbtn(W / 2 + 4, y0, W - 14, y1, "← Abbrechen (BACK)", "h_ab", font=self.f_small)

    def _hk_lernen(self, aktion):
        from . import dj
        km = dj.kombis_modul()
        h = self.hk
        drehen = any(x["id"] == aktion and x["art"] == "drehen" for x in km.katalog(h["programm"]))
        h.update(aktion=aktion, lerner=km.Lerner(drehen=drehen), ersetzt=None, gespeichert=False)
        self.mode = "hklernen"
        self.draw_hklernen()

    def _hk_ende(self):
        self._erk = None                      # Erkenner neu laden (neue Belegung gilt sofort)

    def _hk_taste(self, i, t):
        """Im Lern-Bild: rohe Tasten aufnehmen. BACK = abbrechen, STOP bleibt Panik."""
        from . import dj
        km = dj.kombis_modul()
        name = km.NUMMER.get(i - 3)
        if name in km.FEST or name is None:
            return self._switch_roh(i, t)
        L = self.hk["lerner"]
        if L.fertig:
            return True
        try:
            alt = bool(self.zyngui.get_alt_mode())
        except Exception:
            alt = False
        if alt and "ALT" not in L.gehalten and t == "P":
            L.druck("ALT", True)
        L.druck(name, t == "P")
        if not alt and "ALT" in L.gehalten and not (L.gehalten - {"ALT"}):
            L.druck("ALT", False)
        self._hk_pruefen()
        return True

    def _hk_pruefen(self):
        from . import dj
        km = dj.kombis_modul()
        h = self.hk
        L = h["lerner"]
        if L.fertig and not h.get("gespeichert"):
            h["gespeichert"] = True
            programm, aktion, tasten = h["programm"], h["aktion"], L.fertig

            def gesetzt(ok, w, h=h, programm=programm):     # Schreiben (fsync) nie im Tk-Faden abwarten
                self._hk_ende()                             # erst jetzt: der Erkenner soll die NEUE Belegung laden
                if ok:
                    h["vorher"], h["ersetzt"] = w
                    if programm == "dj":
                        self._flash("Gilt im DJ-Pult beim nächsten Start")
                else:
                    self._flash(f"Belegung nicht gespeichert: {w}")
                if self.mode == "hklernen":
                    self.draw_hklernen()
            from . import hintergrund
            hintergrund.ausfuehren_kurz(lambda: km.setzen(programm, aktion, tasten), gesetzt, name="zs-hotkey")
        self.draw_hklernen()

    def hotkeys_press(self, ev):
        h_ = next((hh for hh in reversed(self.trk_hits) if hh[0] <= ev.x <= hh[2] and hh[1] <= ev.y <= hh[3]), None)
        if not h_:
            return
        art, extra = h_[4], h_[5]
        from . import dj
        km = dj.kombis_modul()
        h = self.hk
        if art == "h_zu":
            self.mode = "settings"
            return self.draw_settings()
        if art == "h_prog":
            h.update(programm=extra, gruppe=None, seite=0)
        elif art == "h_gruppe":
            h.update(gruppe=extra, seite=0)
        elif art == "h_seite":
            h["seite"] += 1
            if h["seite"] * 10 >= len([a_ for a_ in km.katalog(h["programm"]) if a_["gruppe"] == h["gruppe"]]):
                h["seite"] = 0
        elif art == "h_aktion":
            return self._hk_lernen(extra)
        elif art == "h_neu":
            return self._hk_lernen(h["aktion"])
        elif art == "h_undo":
            from . import hintergrund
            programm, vorher = h["programm"], h["vorher"] or []
            hintergrund.ausfuehren_kurz(lambda: km.speichern(programm, vorher),
                                        lambda ok, w: (self._hk_ende(), self._flash("Rückgängig – wie vorher" if ok else str(w))),
                                        name="zs-hotkey")
        elif art == "h_weg":
            from . import hintergrund
            programm, aktion = h["programm"], h["aktion"]
            hintergrund.ausfuehren_kurz(lambda: km.entfernen(programm, aktion),
                                        lambda ok, w: (self._hk_ende(), self._flash("Belegung gelöscht" if ok else str(w))),
                                        name="zs-hotkey")
        elif art in ("h_ok", "h_ab"):
            pass
        else:
            return
        self.mode = "hotkeys"
        self.fokus_i = 0 if art in ("h_prog", "h_gruppe") else self.fokus_i
        self.draw_hotkeys()
