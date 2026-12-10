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
            kw = dict(senden=self._bc_senden, ton_pegel=lambda: self._bc_pegel(False),
                      eingang_pegel=self._bc_eingang_roh, protokoll=lambda t: log.info("ZynSimple: " + t))
            try:
                c = self._bc_check = b.BuehnenCheck("Mischpult", eingang_weg=self._bc_eingang_weg, **kw)
            except TypeError:                     # ältere Bibliothek (vor 2.5) ohne eingang_weg
                c = self._bc_check = b.BuehnenCheck("Mischpult", **kw)
        return c

    # ---- Audio-Eingang der Handpan (Buchse → Soundkarte → Spur) ----
    def _bc_eingang_roh(self):  # hintergrund (läuft im Faden des Bühnen-Checks)
        """Lautester Eingang roh an der Buchse (vor Mute/Fader); ohne Messer wie bisher aus den Spuren."""
        from . import eingang_messer
        m = eingang_messer.messer()
        m.anstossen()
        import time as _t
        for _ in range(15):                       # läuft im Faden des Checks: kurz warten, bis der Messer misst
            w = m.pegel()
            if w is not None or m.fehler:
                break
            _t.sleep(0.1)
        if w:
            _t.sleep(0.5)                         # einen halben Moment sammeln
            w = m.pegel() or w
            return max(w)
        return self._bc_pegel(True)

    def _bc_eingang_weg(self):
        from . import eingang_messer, handpan_kanal
        return handpan_kanal.diagnose(handpan_kanal.kanaele(self.bridge), eingang_messer.messer().pegel())

    def _sk_leser(self):
        sk = self._zg2("soundkarte")
        if sk is None:
            return None, None
        le = self.__dict__.get("_sk_le")
        if le is None:
            le = self._sk_le = sk.Leser()
        return sk, le

    def _audio_hp_text(self, x, y, anchor="e", tag="audio_hp", font=None, kurz=False, breite=None):
        """Live-Anzeige „Audio Handpan: −23 dB“ (roh an der Buchse). Ein einziges Canvas-Element, nur itemconfig –
        die Seite wird dafür nie neu aufgebaut. Fehlt es (Seite neu gezeichnet), wird es neu angelegt."""
        from . import eingang_messer as em
        m = em.messer()
        m.anstossen()
        w = m.pegel()
        text = em.text(w, m.fehler, kurz=kurz)
        if breite is None:                         # Platz links bis zur Überschrift (nie darüber schreiben)
            breite = x - (16 + self._textbreite("Bühnen-Check", self.f_big) + 14 +
                          self._textbreite("Mischpult · 00:00", self.f_tiny) + 14)
        text = self._clip_text(text, max(40, breite), font or self.f_small)
        st = em.stufe(w)
        farbe = {"gruen": P["emerald"], "gelb": "#f5d90a", "rot": P["rose"]}.get(st, P["tx2"])
        cv = self.canvas
        ids = cv.find_withtag(tag) if hasattr(cv, "find_withtag") else ()
        if ids:
            self._dyn("cfg", ids[0], text=text, fill=farbe)
        else:
            cv.create_text(x, y, anchor=anchor, text=text, font=font or self.f_small, fill=farbe, tags=(tag,))
        return text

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
        self.bc_sk = False                        # Unterseite „Eingang“ (Soundkarte + Spur) zu
        from . import eingang_messer
        eingang_messer.messer().anstossen()
        sk, le = self._sk_leser()
        if le is not None:
            le.auffrischen()
        if starten and not c.laeuft:
            c.starten()
        self.draw_buehnencheck()

    def tick_buehnencheck(self):
        if self.mode != "buehnencheck":
            return
        c = self._bc()
        if c is None:
            return
        if getattr(self, "bc_sk", False):
            sk, le = self._sk_leser()
            if le is not None and le.alt(4.0):
                le.auffrischen()
            if self._bc_sk_sig() != getattr(self, "_bc_sk_gez", None):
                self.draw_buehnencheck()
            W, _ = self._geom()
            self._audio_hp_text(W - 160, 22, tag="bc_audio_hp")
            return
        sig = repr((c.punkte(), c.urteil(), c.laeuft, self.probe_an() if hasattr(self, "probe_an") else None))
        if sig != getattr(self, "_bc_sig", None):
            self.draw_buehnencheck()
        else:
            W, _ = self._geom()
            self._audio_hp_text(W - 160, 22, tag="bc_audio_hp")

    def draw_buehnencheck(self):
        if getattr(self, "bc_sk", False):
            return self.draw_bc_eingang()
        cv = self.canvas
        c = self._bc()
        cv.delete("all")
        self._dyn_vergessen()
        self.trk_hits = []
        W, H = self._geom()
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        if c is None:
            return
        punkte, u = c.punkte(), c.urteil()
        self._bc_sig = repr((punkte, u, c.laeuft, self.probe_an() if hasattr(self, "probe_an") else None))
        cv.create_text(16, 22, anchor="w", text="Bühnen-Check", font=self.f_big, fill=P["gold"])
        cv.create_text(16 + self._textbreite("Bühnen-Check", self.f_big) + 14, 24, anchor="w", text=f"Mischpult · {c.zeit}",
                       font=self.f_tiny, fill=P["tx2"])
        self._audio_hp_text(W - 160, 22, tag="bc_audio_hp")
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
        pk = self.probe_knopf() if hasattr(self, "probe_knopf") else None
        if pk is not None:                         # „Probe mitschreiben“ – kleiner Schalter im Urteil (PAD = Probe-Bericht)
            cv.create_text(W - 22, y0 + (y1 - y0) * 0.76, anchor="e", font=self.f_tiny, fill=P["rose"] if pk[1] else P["emerald"],
                           text="● Probe läuft · PAD" if pk[1] else "○ Probe mitschreiben · PAD")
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
            if p["id"] == "eingang":              # antippen = Unterseite Eingang (Soundkarte, Spur, öffnen)
                self.trk_hits.append((x0, yy0, x1, yy1, "bc_eingang", None))
                cv.create_text(x1 - 8, yy1 - 6, anchor="se", text="antippen ›", font=self.f_tiny, fill=P["gold"])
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
        if art.startswith("bc_sk") or art == "bc_eingang":
            return self.bc_eingang_druck(art, extra)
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
        if getattr(self, "bc_sk", False):        # BACK schließt zuerst die Unterseite „Eingang“
            self.bc_sk = False
            self._bc_sig = None
            self.fokus_i = 0
            return self.draw_buehnencheck()
        self.mode = "mix"
        self.sig = None

    # ------------------------------------------------------------------
    # Unterseite „Eingang“: Soundkarte (flache Zeilen) + Spur der Handpan + „Eingang öffnen“
    # ------------------------------------------------------------------
    def _bc_sk_sig(self):
        sk, le = self._sk_leser()
        return repr((le.nr if le is not None else None, getattr(self, "_bc_sk_meldung", ""),
                     getattr(self, "_bc_sk_arbeit", False), self._bc_weg_kurz()))

    def _bc_weg_kurz(self):
        from . import handpan_kanal
        try:
            return tuple((k["name"], tuple(k["inputs"]), k["mute"], (k["level"] or 0) < 0.05)
                         for k in handpan_kanal.kanaele(self.bridge)[:1])
        except Exception:
            return ()

    def draw_bc_eingang(self):
        from . import eingang_messer, glatt, handpan_kanal
        W, H = self._geom()
        sk, le = self._sk_leser()
        stand = le.stand() if le is not None else None
        self.trk_hits = []
        self._bc_sk_gez = self._bc_sk_sig()
        with glatt.Zeichnung(self, "bc_eingang"):
            cv = self.canvas
            cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
            cv.create_text(16, 22, anchor="w", text="Eingang Handpan", font=self.f_big, fill=P["gold"])
            self._tbtn(W - 150, 4, W - 8, 40, "← Zurück", "bc_zurueck", font=self.f_small)
            # großer Knopf: alles hörbar machen
            y = 50
            arbeit = getattr(self, "_bc_sk_arbeit", False)
            self._tbtn(10, y, W - 10, y + 54, "⏳ öffne …" if arbeit else "🔓 Eingang öffnen – alles hörbar machen",
                       "bc_sk_oeffnen", sub="Soundkarte auf, Spur laut, Fader hoch, fehlende Spur „Handpan“ anlegen",
                       fill="#16301f", fg=P["emerald"], outline=P["emerald"], font=self.f_small)
            y += 62
            spuren = handpan_kanal.kanaele(self.bridge)
            pr = sk.pruefen(stand) if (sk is not None and stand is not None) else None
            st, satz, was = handpan_kanal.diagnose(spuren, eingang_messer.messer().pegel(), pr)
            fa = {"gruen": P["emerald"], "gelb": "#f5d90a", "rot": P["rose"]}.get(st, P["tx2"])
            self.rrect(10, y, W - 10, y + 44, 10, fill=P["card"], outline=fa, width=2)
            cv.create_text(22, y + 14, anchor="w", font=self.f_small, fill=fa, text=self._clip_text(satz, W - 44, self.f_small))
            cv.create_text(22, y + 32, anchor="w", font=self.f_tiny, fill=P["champ"],
                           text=self._clip_text(was or getattr(self, "_bc_sk_meldung", "") or "Weg ist offen", W - 44, self.f_tiny))
            y += 52
            # Soundkarte: flache Zeilen
            if sk is None:
                cv.create_text(W / 2, y + 30, text="Soundkarte: braucht die gemeinsame Bibliothek 2.5", font=self.f_small, fill=P["tx2"])
            elif stand is None:
                cv.create_text(W / 2, y + 30, text="lese die Soundkarte …", font=self.f_small, fill=P["tx2"])
            elif not stand:
                cv.create_text(W / 2, y + 30, text="Die Soundkarte hat keine Eingangsregler", font=self.f_small, fill=P["tx2"])
            else:
                zeilen = sk.zeilen(stand)
                rh = max(30, min(44, (H - y - 8) / max(1, len(zeilen))))
                for k, z in enumerate(zeilen):
                    yy = y + k * rh
                    if yy + rh > H - 4:
                        break
                    fa = P["rose"] if z["zu"] else P["line"]
                    self.rrect(10, yy, W - 10, yy + rh - 4, 8, fill=P["card2"], outline=fa)
                    cv.create_text(22, yy + (rh - 4) / 2, anchor="w", font=self.f_small, fill=P["champ"],
                                   text=self._clip_text(z["text"], W * 0.5, self.f_small))
                    if z["art"] == "pegel":
                        bw = 54
                        self._tbtn(W - 14 - 2 * bw - 110, yy + 2, W - 14 - bw - 110, yy + rh - 6, "−", "bc_sk_minus", k,
                                   font=self.f_small)
                        cv.create_text(W - 14 - bw - 55, yy + (rh - 4) / 2, font=self.f_small,
                                       fill=P["rose"] if z["zu"] else P["gold"], text=z["wert"])
                        self._tbtn(W - 14 - bw, yy + 2, W - 14, yy + rh - 6, "+", "bc_sk_plus", k, font=self.f_small)
                    else:
                        cv.create_text(W - 22, yy + (rh - 4) / 2, anchor="e", font=self.f_small,
                                       fill=P["rose"] if z["zu"] else P["gold"],
                                       text=z["wert"] + ("  · antippen = weiter" if z["art"] == "quelle" else "  · antippen"))
                        self.trk_hits.append((10, yy, W - 10, yy + rh - 4, "bc_sk_zeile", k))
        self._dyn_vergessen()
        self._audio_hp_text(W - 160, 22, tag="bc_audio_hp")
        self._fokus_zeichnen()

    def bc_eingang_druck(self, art, extra):
        from . import eingang_messer, handpan_kanal, hintergrund
        if art == "bc_eingang":
            self.bc_sk = True
            self.fokus_i = 0
            from . import glatt
            glatt.vergessen(self, "bc_eingang")
            sk, le = self._sk_leser()
            if le is not None:
                le.auffrischen()
            return self.draw_buehnencheck()
        from . import dauertest
        if dauertest.gesperrt("Eingang/Soundkarte ändern"):
            return                                # Dauertest: Ton-Einstellungen bleiben, wie sie sind
        sk, le = self._sk_leser()

        def fertig(ok, wert):
            self._bc_sk_arbeit = False
            if wert:
                self._bc_sk_meldung = str(wert)
                self._flash(str(wert))
            if le is not None:
                le.auffrischen()
            if self.mode == "buehnencheck":
                self.draw_buehnencheck()
        if art == "bc_sk_oeffnen":
            if getattr(self, "_bc_sk_arbeit", False):
                return
            self._bc_sk_arbeit = True
            roh = eingang_messer.messer().pegel()
            hintergrund.ausfuehren(lambda: handpan_kanal.reparieren(self.bridge, roh, sk), fertig, name="zs-eingang-auf")
            return self.draw_buehnencheck()
        stand = le.stand() if le is not None else None
        if sk is None or not stand or not isinstance(extra, int) or extra >= len(stand):
            return
        e = stand[extra]
        if art in ("bc_sk_minus", "bc_sk_plus") and e["art"] == "pegel":
            v = max(0, min(100, int(e["prozent"]) + (5 if art == "bc_sk_plus" else -5)))
            e["prozent"] = e["wert"] = v                          # sofort zeigen, gesetzt wird im Faden
            e["zu"] = v <= 0
            le.nr += 1
            self._sk_auf(le, lambda: sk.setzen(e["name"], "pegel", v))
        elif art == "bc_sk_zeile" and e["art"] == "schalter":
            self._sk_auf(le, lambda: sk.setzen(e["name"], "schalter", not e["an"]))
        elif art == "bc_sk_zeile" and e["art"] == "quelle":
            n = sk.naechste_quelle(e)
            if n is not None:
                self._sk_auf(le, lambda: sk.setzen(e["name"], "quelle", n))
        self.draw_buehnencheck()

    def _sk_auf(self, le, arbeit):
        if not le.auffrischen(arbeit=arbeit):
            self._flash("Soundkarte wird gerade gelesen – gleich nochmal tippen")
