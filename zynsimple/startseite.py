# -*- coding: utf-8 -*-
"""
ZynSimple – Startseite des Mischpults („Startseite mit Funktionen“, Entwurf B vom 6.12.2026)

Links ein kleiner Mischer (Name, woher der Ton kommt, Fader mit Pegel, M/S), rechts erklärte Kacheln für das,
was man beim Spielen braucht: ≈ Klangteppich · ♫ Begleitung · 🎤 Gesang · ▦ Szenen (1–8 direkt in der Kachel) · ● Aufnehmen (5 s halten) ·
✥ Live-Effekte (Freeze, Echo-Wurf, XY-Feld auf der gewählten Spur). Unten: alle Spuren (MIXER), TAP, Panik, Auftritt.
Bewusst klein und abseits: „⇄ Ein- & Ausgänge“ (nur gehalten – beim Spielen tippt man nicht versehentlich hinein) und
„⋯“ (Mehr: Apps, Einstellungen, Hilfe …). Die Programme (DJ-Pult, Barden Beats, Tekk …) liegen unter ⋯ und auf CTRL.

Umschalten: Einstellung „mix_ansicht“ (start · spuren) · MIXER: Start → alle Spuren → alle Effekte → Start ·
Namen einer Spur antippen = alle Spuren mit dieser Spur gewählt.

Wie der große Mischer: neu gezeichnet wird nur, wenn sich etwas ändert (Signatur); ändert sich nur eine Spur (Mute,
Solo), nur diese (start_teil_neu). Pegel und Fader zieht update_dynamic über self.items nach – ohne Neuaufbau.
Baustein der Mischpult-Oberfläche (screen.py); läuft im Tk-Faden, blockiert nie.
"""
import logging
import time

from .zeichen import P

log = logging.getLogger("zynsimple")

MINI_SPUREN = 4               # so viele Spuren passen in den kleinen Mischer (mehr: ◀ ▶)
EIN_AUS_HALTEN_MS = 600       # „⇄ Ein- & Ausgänge“ öffnet erst nach so langem Halten


class StartseiteBaustein:
    def startseite_an(self):
        return self.settings.get("mix_ansicht", "start") == "start"

    def mix_ansicht_setzen(self, wert):
        from . import settings as st
        self.settings["mix_ansicht"] = wert          # sofort (das Speichern läuft im Hintergrund)
        try:
            st.save(self.settings, {"mix_ansicht": wert})
        except Exception as e:
            log.debug(f"Ansicht merken: {e}")
        self.sig = None

    def _hoert_auf(self):
        """„Hört auf: …“ – höchstens alle 2 s neu bestimmen (liest nur, was die Geräte schon wissen)."""
        jetzt = time.monotonic()
        if jetzt - getattr(self, "_ha_zeit", -9.0) > 2.0:
            self._ha_zeit = jetzt
            try:
                from . import anschluesse, eingang_messer
                m = eingang_messer.messer()
                pegel = m.pegel() if m.laeuft() else None
                self._ha_text = anschluesse.kurz(anschluesse.liste(self.bridge, self.settings, pegel=pegel))
            except Exception as e:
                log.debug(f"Hört auf: {e}")
                self._ha_text = getattr(self, "_ha_text", "")
        return getattr(self, "_ha_text", "")

    # ------------------------------------------------------------------
    def draw_start(self, oben, W, H):
        """Zeichnet die Startseite unterhalb der Leiste (oben = Höhe der Leiste). Aufgerufen aus MischerBaustein.draw."""
        cv = self.canvas
        bar_h = max(40, H // 11)
        info_h = 40                # Knöpfe oben gut 36 px hoch – fingertauglich (vorher 24 px, Bedien-Test 7.12.2026)
        y0 = oben + info_h + 4
        y1 = H - bar_h - 4
        # ---- Zeile „Hört auf“ + kleine Knöpfe rechts
        ex1 = W - 8
        self._button(ex1 - 56, oben + 3, 56, info_h - 4, "⋯", True, "more", None, None, font=self.f_mid, fg=P["gold"],
                     outline=P["line"])
        self._anchor(ex1 - 56, oben + 3, ex1, oben + info_h, "⋯ Mehr: Apps (DJ-Pult, Barden Beats, Tekk …), Einstellungen, Hilfe",
                     "left")
        ew = 170
        ex0 = ex1 - 64 - ew
        self._button(ex0, oben + 3, ew, info_h - 4, "⇄ Ein- & Ausgänge", True, "start_anschl", None, None,
                     font=self.f_tiny, fg=P["tx2"], outline=P["line"])
        self._anchor(ex0, oben + 3, ex0 + ew, oben + info_h, "Ein- & Ausgänge: antippen öffnet · im Auftritts-Modus erst "
                     "gedrückt halten (beim Spielen kein versehentliches Antippen)", "left")
        cv.create_text(10, oben + info_h / 2 + 1, anchor="w", font=self.f_tiny, fill=P["tx2"],
                       text=self._clip_text("Hört auf: " + self._hoert_auf(), ex0 - 20, self.f_tiny))
        # ---- kleiner Mischer links
        mw = int(W * 0.46)
        self._start_mischer(8, y0, mw, y1)
        # ---- Kacheln rechts
        self._start_kacheln(mw + 16, y0, W - 8, y1)
        # ---- Leiste unten
        self._start_leiste(0, H - bar_h, W, bar_h)

    def _start_spuren(self):
        spuren = [s for s in self.strips if s["kind"] != "main"]
        seiten = max(1, -(-len(spuren) // MINI_SPUREN))
        sel = self._sel_strip()
        if sel is not None and sel in spuren:
            self._start_seite = spuren.index(sel) // MINI_SPUREN
        seite = max(0, min(getattr(self, "_start_seite", 0), seiten - 1))
        self._start_seite = seite
        return spuren, seite, seiten

    def _start_mischer(self, x0, y0, x1, y1):
        cv = self.canvas
        self.rrect(x0, y0, x1, y1, 12, fill=P["card"], outline=P["line"])
        cv.create_text(x0 + 12, y0 + 14, anchor="w", text="🎛 Mischer", font=self.f_small, fill=P["gold"])
        cv.create_text(x1 - 10, y0 + 14, anchor="e", text="Name tippen = alle Spuren · MIXER", font=self.f_tiny,
                       fill=P["tx2"])
        spuren, seite, seiten = self._start_spuren()
        self._start_geo = {}
        if not spuren:
            cv.create_text((x0 + x1) / 2, (y0 + y1) / 2, text="Noch keine Spur –\n＋ Spur anlegen", font=self.f_mid,
                           fill=P["tx2"], justify="center")
            self.hits.append((x0, y0, x1, y1, "newtrack", None, None))
            return
        zy0, zy1 = y0 + 28, y1 - 6
        rechts = x1 - (34 if seiten > 1 else 0)
        n = MINI_SPUREN
        zw = (rechts - x0 - 6) / n
        for k, s in enumerate(spuren[seite * n:(seite + 1) * n]):
            idx = self.strips.index(s)
            self._start_zug_zeichnen(s, idx, x0 + 6 + k * zw, zy0, zw - 6, zy1 - zy0)
        if seiten > 1:
            self._button(rechts + 2, zy0, 28, (zy1 - zy0) / 2 - 3, "▲", seite > 0, "start_seite", None, -1, font=self.f_tiny)
            self._button(rechts + 2, zy0 + (zy1 - zy0) / 2, 28, (zy1 - zy0) / 2, "▼", seite < seiten - 1, "start_seite",
                         None, 1, font=self.f_tiny)

    def _start_zug_zeichnen(self, s, index, x, y, w, h):
        """Einen kleinen Kanalzug zeichnen und merken, was dazugehört (für start_teil_neu)."""
        cv = self.canvas
        alle = cv.find_all()
        letzte = max(alle) if alle else 0          # höchste Nummer – NICHT das oberste Element (tag_raise ändert die Folge)
        nh, na = len(self.hits), len(self.help_anchors)
        self._start_zug(s, index, x, y, w, h)
        self._start_geo[index] = {"xywh": (x, y, w, h), "ids": [i for i in cv.find_all() if i > letzte],
                                  "hits": self.hits[nh:], "anker": self.help_anchors[na:]}

    def _start_zug(self, s, index, x, y, w, h):
        cv = self.canvas
        cid = s["id"]
        sel = index == self.selected
        teppich = s.get("quelle") == "≈ Klangteppich"
        rand = P["emerald"] if teppich and self._klang_sig() else (P["gold"] if sel else P["line"])
        self.rrect(x, y, x + w, y + h, 10, fill=P["card2"], outline=rand, width=2 if (sel or teppich) else 1)
        it = {}
        it["name"] = cv.create_text(x + w / 2, y + 13, text=self._clip_text(s["name"], w - 8, self.f_small),
                                    font=self.f_small, fill=P["champ"])
        cv.create_text(x + w / 2, y + 29, text=self._clip_text(s.get("quelle") or "", w - 6, self.f_tiny), font=self.f_tiny,
                       fill=P["tx2"])
        self.hits.append((x, y, x + w, y + 38, "start_spur", cid, index))
        # Fader + Pegel (wie im großen Mischer – update_dynamic zieht sie nach)
        ms_h = 38                  # M / S fingertauglich (vorher 24 px)
        fy0, fy1 = y + 44, y + h - ms_h - 12
        mx = x + 8
        it["meterA"] = (mx, fy0, mx + 3, fy1)
        it["meterB"] = (mx + 4, fy0, mx + 7, fy1)
        for key in ("meterA", "meterB"):
            a, b, c, d = it[key]
            cv.create_rectangle(a, b, c, d, fill=P["black"], outline="")
            it[key + "_bar"] = cv.create_rectangle(a, d, c, d, fill=P["emerald"], outline="")
            it[key + "_hold"] = cv.create_line(a, d, c, d, fill=P["champ"], width=2)
        fx0, fx1 = mx + 12, x + w - 8
        it["fader"] = (fx0, fy0, fx1, fy1)
        self.rrect(fx0, fy0, fx1, fy1, 7, fill=P["black"], outline=P["line"])
        it["fill"] = cv.create_rectangle(fx0 + 2, fy1, fx1 - 2, fy1 - 1, fill=P["gold"], outline="")
        it["glow"] = cv.create_line(fx0 + 2, fy1, fx1 - 2, fy1, fill=P["gold2"], width=2)
        it["cap"] = cv.create_rectangle(fx0 + 5, fy1 - 4, fx1 - 5, fy1 + 4, fill=P["champ"], outline="")
        it["val_xy"] = ((fx0 + fx1) / 2, fy0 + 10)
        it["val"] = cv.create_text(*it["val_xy"], text="", font=self.f_tiny, fill=P["champ"])
        if s["level"] is not None:
            self.hits.append((fx0, fy0, fx1, fy1, "fader", cid, (fy0, fy1)))
        self.items[cid] = it
        # M / S
        bw = (w - 18) / 2
        by = y + h - ms_h - 6
        mute, solo = s.get("mute"), s.get("solo")
        self._button(x + 6, by, bw, ms_h, "M", mute is not None, "mute", cid, None,
                     fill=P["rose"] if mute else P["bg"], fg="#ffffff" if mute else None, font=self.f_tiny, outline=P["line"])
        self._button(x + 12 + bw, by, bw, ms_h, "S", solo is not None, "solo", cid, None,
                     fill=P["solo"] if solo else P["bg"], fg=P["black"] if solo else None, font=self.f_tiny, outline=P["line"])

    def _start_kachel(self, x0, y0, x1, y1, sym, titel, was, taste=None, stand=None, stand_farbe=None, art=None,
                      rand=None, fuss=0):
        """Eine Kachel: Zeichen, Titel, ein Satz was sie tut, unten der Stand (oder Platz für eigene Knöpfe: fuss)."""
        cv = self.canvas
        self.rrect(x0, y0, x1, y1, 12, fill=P["card"], outline=rand or P["line"], width=2 if rand else 1)
        cv.create_text(x0 + 12, y0 + 18, anchor="w", text=sym, font=self.f_big, fill=P["gold"])
        # Titel gemessen: passt er nicht, wird die Schrift kleiner (halbe Kacheln: „Klangteppich“), erst dann „…“
        tb = x1 - x0 - 18
        ft = next((f for f in (self.f_mid, self.f_small, self.f_tiny) if self._textbreite(titel, f) <= tb), self.f_tiny)
        cv.create_text(x0 + 10, y0 + 44, anchor="w", text=self._clip_text(titel, tb, ft), font=ft, fill=P["champ"])
        if was:
            # der Satz bekommt so viele Zeilen, wie bis zum Stand unten Platz ist – er läuft nie in den Stand
            lh = self._zeilenhoehe(self.f_tiny)
            unten = y1 - 12 - fuss - (lh / 2 + 3 if stand else 0)
            nz = int((unten - (y0 + 58)) // lh)
            if nz >= 1:
                cv.create_text(x0 + 12, y0 + 58, anchor="nw", text=self._passend(was, x1 - x0 - 22, self.f_tiny, nz),
                               font=self.f_tiny, fill=P["tx2"])
        if taste:
            tw = 10 + self._textbreite(taste, self.f_tiny)
            self.rrect(x1 - 8 - tw, y0 + 8, x1 - 8, y0 + 24, 4, fill="#2d2418", outline=P["gold_dim"])
            cv.create_text(x1 - 8 - tw / 2, y0 + 16, text=taste, font=self.f_tiny, fill=P["gold"])
        if stand:
            cv.create_text(x0 + 12, y1 - 12 - fuss, anchor="w", text=self._clip_text(stand, x1 - x0 - 24, self.f_tiny),
                           font=self.f_tiny, fill=stand_farbe or P["tx2"])
        if art:
            self.hits.append((x0, y0, x1, y1, art, None, None))

    def _start_kacheln(self, x0, y0, x1, y1):
        g = 8
        kw, kh = (x1 - x0 - g) / 2, (y1 - y0 - g) / 2
        # ≈ Klangteppich
        kl_an = self._klang_sig()
        try:
            v = (self.kl.st.get("aktuell") or {}) if self.kl is not None else {}
            name = v.get("name")
        except Exception:
            name = None
        # oben links zwei halbe Kacheln: ≈ Klangteppich · ♫ Begleitung
        hw = (kw - 6) / 2
        self._start_kachel(x0, y0, x0 + hw, y0 + kh, "≈", "Klangteppich", "Klänge, die dein Spiel tragen",
                           taste="ZS3", stand=("● " + (name or "spielt")) if kl_an else "aus",
                           stand_farbe=P["emerald"] if kl_an else None, art="klang", rand=P["emerald"] if kl_an else None)
        bg_an, bg_stil = False, ""
        try:
            from . import begleitung as _bg
            b_ = getattr(self.bridge, "begleitung", None)
            if b_ is not None:
                bg_an, bg_stil = b_.st["an"], _bg.STIL_TEXT.get(b_.st["stil"], "")
        except Exception:
            pass
        self._start_kachel(x0 + hw + 6, y0, x0 + kw, y0 + kh, "♫", "Begleitung", "hört dir zu und spielt dazu",
                           stand=("● " + bg_stil) if bg_an else "aus", stand_farbe=P["emerald"] if bg_an else None,
                           art="begleitung", rand=P["emerald"] if bg_an else None)
        # ▦ Szenen – 1–8 direkt hier: tippen = laden, lang = speichern
        sx0 = x0 + kw + g
        scenes = self.data.get("scenes") or {}
        cur = str(self.data.get("last_scene") or "")
        # (der Satz „tippen = laden · lang = speichern“ steht in der Erklärung beim ersten Antippen und unter ?)
        self._start_kachel(sx0, y0, x1, y0 + kh, "▦", "Szenen", "", fuss=0)
        bw = (x1 - sx0 - 24 - 3 * 5) / 4
        bh = max(26, min(40, (kh - 62) / 2 - 3))      # gut 40 px hoch (vorher 26)
        for n in range(1, 9):
            bx = sx0 + 12 + ((n - 1) % 4) * (bw + 5)
            by = y0 + kh - 8 - (2 - (n - 1) // 4) * (bh + 5)
            has, on = str(n) in scenes, cur == str(n)
            self._button(bx, by, bw, bh, str(n), True, "scene", None, n,
                         fill=P["gold"] if on else (P["card2"] if has else P["bg"]),
                         fg=P["black"] if on else (P["champ"] if has else P["tx2"]),
                         outline=P["gold_dim"] if has and not on else P["line"], font=self.f_small)
        # unten links zwei halbe Kacheln: 🎤 Gesang · ● Aufnehmen (5 s halten)
        y2 = y0 + kh + g
        gs_an, gs_name = self._gesang_sig() or (False, "")
        self._start_kachel(x0, y2, x0 + hw, y1, "🎤", "Gesang", "Mikro mit Autotune, Harmonie, Effekten",
                           stand=("● " + gs_name) if gs_an else "aus", stand_farbe=P["emerald"] if gs_an else None,
                           art="gesang", rand=P["emerald"] if gs_an else None)
        self._start_kachel(x0 + hw + 6, y2, x0 + kw, y1, "●", "Aufnehmen", "alles, was rauskommt · ADMIN halten + Finger 5 s drauf",
                           stand="● läuft" if self.rec_on else "bereit",
                           stand_farbe=P["rose"] if self.rec_on else None, art="rec", rand=P["rose"] if self.rec_on else None)
        # ✥ Live-Effekte auf der gewählten Spur
        s = self._sel_strip()
        if s is not None and s["kind"] == "main":
            s = next((t for t in self.strips if t["kind"] != "main"), None)
        self._start_kachel(sx0, y2, x1, y1, "✥", "Live-Effekte", "auf der gewählten Spur · Freeze wirkt, solange gehalten",
                           stand=("auf: " + s["name"]) if s else "erst eine Spur anlegen", fuss=46)
        if s is not None:
            bw = (x1 - sx0 - 24 - 2 * 5) / 3
            by = y1 - 50
            kh_ = 40                                       # fingertauglich (vorher 28)
            frz, thr = s.get("freeze"), s.get("throw")
            self._button(sx0 + 12, by, bw, kh_, "❄ Freeze", frz is not None, "p_freeze", s["id"], None,
                         fill=P["ice"] if frz else P["bg"], fg=P["black"] if frz else None, font=self.f_tiny, outline=P["line"])
            self._button(sx0 + 17 + bw, by, bw, kh_, "↯ Echo", True, "p_throw", s["id"], None,
                         fill=P["gold"] if thr else P["bg"], fg=P["black"] if thr else None, font=self.f_tiny, outline=P["line"])
            self._button(sx0 + 22 + 2 * bw, by, bw, kh_, "XY-Feld", True, "xy", s["id"], None, fill=P["bg"], fg=P["gold"],
                         font=self.f_tiny, outline=P["gold_dim"])

    def _start_leiste(self, x, y, W, h):
        cv = self.canvas
        cv.create_line(8, y, W - 8, y, fill=P["gold_dim"])
        pad = 6
        bh = h - 2 * pad
        teile = [("🎛 Alle Spuren · MIXER", "start_spuren", None, None, None, 1.5),
                 ("TAP " + (f"{self.data.get('tempo'):g}" if self.data.get("tempo") else ""), "tap", P["bg"], P["gold"], P["gold"], 1.0),
                 ("■ Panik · STOP", "panic", P["bg"], P["rose"], P["rose"], 1.1)]
        au_an = self._auftritt_sig()
        teile.append(("🔒 AUFTRITT" if au_an else "🔒 Auftritt", "lock", P["purple"] if au_an else P["card2"], None, None, 0.9))
        summe = sum(t[5] for t in teile)
        bx = x + 8
        frei = W - 16 - pad * (len(teile) - 1)
        for text, art, fill, fg, ol, anteil in teile:
            bw = frei * anteil / summe
            self._button(bx, y + pad, bw, bh, text, True, art, None, "unten" if art == "lock" else None,
                         fill=fill, fg=fg, outline=ol or P["line"], font=self.f_small)
            bx += bw + pad
        self._anchor(x + 8, y, W - 8, y + h, "MIXER = alle Spuren mit Effekten · TAP = Tempo tippen · Panik beruhigt alles · "
                     "🔒 Auftritt: 3 s halten = an/aus", "up")

    # ------------------------------------------------------------------
    def start_teil_neu(self, alt, glob, teile):
        """Nur die kleinen Kanalzüge neu zeichnen, die sich geändert haben (Mute, Solo …). False = alles neu."""
        cv = self.canvas
        neu = [i for i, (a, b) in enumerate(zip(alt[1], teile)) if a != b]
        if glob != alt[0]:                   # Szenen, Klangteppich, gewählte Spur (Live-Effekte-Kachel) …: alles neu
            return False
        if len(neu) > 3 or not all(i in self._start_geo for i in neu):
            return False
        for i in neu:
            g = self._start_geo[i]
            for it in g["ids"]:
                cv.delete(it)
            self.hits = [h for h in self.hits if not any(h is x for x in g["hits"])]
            self.help_anchors = [a for a in self.help_anchors if not any(a is x for x in g["anker"])]
            self._start_zug_zeichnen(self.strips[i], i, *g["xywh"])
        return True
