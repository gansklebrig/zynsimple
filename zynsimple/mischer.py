# -*- coding: utf-8 -*-
"""
ZynSimple – Mischer-Ansicht (Hauptansicht)

Zeichnet das Mischpult: Kanalzüge, LIVE-Leiste mit den vier Drehknöpfen, untere Leiste (Seiten, Szenen,
Überblenden, Sperre, ⋯), Ton-Anzeige und Systemlast; Signaturen entscheiden, welcher Teil neu gezeichnet wird,
update_dynamic frischt Pegel und Warnungen ohne Neuaufbau auf.

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt MischerBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren.
"""

import logging
import math
import time

from .zeichen import P, KIND_COL, FLOOR

log = logging.getLogger("zynsimple")


class MischerBaustein:
    """Mischer-Ansicht (Hauptansicht)."""

    def _signature(self):
        W, H = self._geom()
        d = self.data
        return repr(self.rec_on) + repr([(s["id"], s["name"], s["mute"], s["solo"], s["preset"] and s["preset"]["name"], s.get("gain"),
                      s.get("freeze"), s.get("throw"), [(f["name"], f["on"], f.get("sync")) for f in s["fx"]])
                     for s in self.strips]) + \
            f"|{self.selected}|{W}x{H}|{d.get('scenes')}|{d.get('last_scene')}|{d.get('morph')}|" \
            f"{d.get('morph_beats')}|{self.locked}|{d.get('undo')}|{d.get('szene_undo')}|{self._auftritt_sig()}|" \
            f"{self._klang_sig()}|{self._begl_sig()}|{self._gesang_sig()}|{self.settings.get('mix_ansicht', 'start')}|" \
            f"{self._hoert_auf() if self.startseite_an() else ''}|{self.data.get('tempo') if self.startseite_an() else ''}"

    def _begl_sig(self):
        b_ = getattr(self.bridge, "begleitung", None)
        return None if b_ is None else (b_.st.get("an"), b_.st.get("stil"))

    def _sig_teile(self):
        """Signatur aufgeteilt: was den ganzen Bildschirm betrifft · und je Kanal."""
        W, H = self._geom()
        d = self.data
        pp = max(1, getattr(self, "per_page", 1) or 1)
        # (der gewählte Kanal und die LIVE-Spalte stehen hinten: ändern sich nur sie, wird nur dort neu gezeichnet)
        glob = (self.rec_on, tuple(s["id"] for s in self.strips), pp, W, H,
                repr(d.get("scenes")), d.get("last_scene"), repr(d.get("morph")), d.get("morph_beats"),
                self.locked, repr(d.get("undo")), repr(d.get("szene_undo")), self._auftritt_sig(), self._klang_sig(),
                self._begl_sig(), self._gesang_sig(), self.mode, self.selected,
                self._live_sig())
        teile = [repr((s["name"], s["mute"], s["solo"], s["preset"] and s["preset"]["name"], s.get("gain"),
                       s.get("freeze"), s.get("throw"), s.get("kind"),
                       [(f["name"], f["on"], f.get("sync")) for f in s["fx"]]))
                 for s in self.strips]
        return glob, teile

    def _auftritt_sig(self):
        """Auftritts-Modus an? (für die Statusleiste) – höchstens alle 2 s nachsehen, nie warten."""
        jetzt = time.monotonic()
        if jetzt - getattr(self, "_au_zeit", -9.0) > 2.0:
            self._au_zeit = jetzt
            try:
                from . import auftritt as _au
                self._au_an = _au.an()
            except Exception:
                self._au_an = False
            # EIN Begriff: die alte Mischpult-„Sperre“ ist jetzt der Schutz im Auftritts-Modus (Einstellung, Standard aus)
            self.locked = bool(self._au_an and self.settings.get("auftritt_schutz", False))
        return getattr(self, "_au_an", False)

    def _live_sig(self):
        """Was die LIVE-Spalte rechts vom gewählten Kanal zeigt."""
        s = self._sel_strip()
        if not s:
            return None
        return repr((s["id"], s["name"], s["kind"], s.get("freeze"), s.get("throw"),
                     [(f["name"], f["on"]) for f in s["fx"]]))

    def _teil_neu(self):
        """Nur die Kanäle neu zeichnen, die sich geändert haben (Mute, Solo, Effekt an/aus …).
        Gibt False zurück, wenn doch alles neu gezeichnet werden muss."""
        alt = getattr(self, "_gez", None)
        if not alt or self.mode != "mix":
            return False
        try:
            glob, teile = self._sig_teile()
            if self.startseite_an():
                if len(teile) != len(alt[1]) or self.canvas.type(self._bg_id) != "rectangle":
                    return False
                if not self.start_teil_neu(alt, glob, teile):
                    return False
                for it in tuple(getattr(self, "warn_items", ())) + tuple(self.tip_items):
                    self.canvas.tag_raise(it)
                self._gez = (glob, teile)
                return True
            if glob[:-2] != alt[0][:-2] or len(teile) != len(alt[1]):
                return False
            cv = self.canvas
            if cv.type(self._bg_id) != "rectangle":       # inzwischen etwas anderes gezeichnet
                return False
            neu = [i for i, (a, b) in enumerate(zip(alt[1], teile)) if a != b]
            wahl_alt, wahl_neu = alt[0][-2], glob[-2]
            pp = max(1, getattr(self, "per_page", 1) or 1)
            if wahl_alt != wahl_neu:                       # ein anderer Kanal ist gewählt: nur die beiden Kanäle und die LIVE-Spalte
                if wahl_alt // pp != wahl_neu // pp:       # … außer er liegt auf einer anderen Seite
                    return False
                neu = sorted(set(neu) | {wahl_alt, wahl_neu})
            if len(neu) > 3:
                return False
            live_neu = glob[-2:] != alt[0][-2:] or bool(neu)
            lg = getattr(self, "_live_geo", None)
            if live_neu and not lg:
                return False
            for i in neu:
                g = self._strip_geo.get(i)
                if g is None:                              # Kanal auf einer anderen Seite
                    continue
                ids, hits, anker = g["ids"], g["hits"], g["anker"]
                for it in ids:
                    cv.delete(it)
                self.hits = [h for h in self.hits if not any(h is x for x in hits)]
                self.help_anchors = [a for a in self.help_anchors if not any(a is x for x in anker)]
                self._strip_zeichnen(self.strips[i], i, *g["xywh"])
            if live_neu:
                for it in lg["ids"]:
                    cv.delete(it)
                self.hits = [h for h in self.hits if not any(h is x for x in lg["hits"])]
                self.help_anchors = [a for a in self.help_anchors if not any(a is x for x in lg["anker"])]
                self._live_zeichnen(*lg["xywh"])
            for it in tuple(getattr(self, "warn_items", ())) + tuple(self.tip_items):
                cv.tag_raise(it)
            self._gez = (glob, teile)
            return True
        except Exception as e:
            log.debug(f"Teil-Neuzeichnen: {e}")
            return False

    def _strip_zeichnen(self, s, index, x, y, w, h):
        """Einen Kanal zeichnen und sich merken, was dazugehört (für _teil_neu)."""
        cv = self.canvas
        alle = cv.find_all()
        letzte = max(alle) if alle else 0          # höchste Nummer – NICHT das oberste Element (tag_raise ändert die Folge)
        nh, na = len(self.hits), len(self.help_anchors)
        self._draw_strip(s, index, x, y, w, h)
        self._strip_geo[index] = {"xywh": (x, y, w, h), "ids": [i for i in cv.find_all() if i > letzte],
                                  "hits": self.hits[nh:], "anker": self.help_anchors[na:]}

    def _live_zeichnen(self, x, y, w, h):
        """Die LIVE-Spalte zeichnen und sich merken, was dazugehört (für _teil_neu)."""
        cv = self.canvas
        alle = cv.find_all()
        letzte = max(alle) if alle else 0          # höchste Nummer – NICHT das oberste Element (tag_raise ändert die Folge)
        nh, na = len(self.hits), len(self.help_anchors)
        self.live_items = []
        self._draw_live(x, y, w, h)
        self._live_geo = {"xywh": (x, y, w, h), "ids": [i for i in cv.find_all() if i > letzte],
                          "hits": self.hits[nh:], "anker": self.help_anchors[na:]}

    # ------------------------------------------------------------------
    # Hauptansicht
    # ------------------------------------------------------------------

    def draw(self):
        r = self._draw_mischer()
        if getattr(self, "_rec_ht", None) is not None:     # REC-Ring / Hinweis überlebt ein volles Neuzeichnen
            try:
                self._rec_bild()
            except Exception:
                pass
        return r

    def _draw_mischer(self):
        cv = self.canvas
        cv.delete("all")
        self.items = {}
        self.live_items = []
        self.hits = []
        self.help_anchors = []
        self.tip_items = []
        W, H = self._geom()
        self._gez = None
        self._strip_geo = {}
        self._live_geo = None
        self._bg_id = cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        if self.startseite_an() and self.mode in ("mix", "help"):
            return self._draw_startseite(W, H)
        bar_h = max(40, H // 10)
        live_w = int(max(170, W * 0.24))
        mix_w = W - live_w
        oben = self._leiste_h()                     # „Was spielt gerade“-Leiste (0 = ohne Bibliothek: wie früher)
        strip_h = H - bar_h
        n = len(self.strips)

        add_w = max(64, int(W * 0.085))            # rechts: ＋ Spur (klein) und ≈ Klangteppich (groß, gut zu treffen)
        mix_w -= add_w
        min_w = int(self.settings.get("strip_min_width", 124))
        self.per_page = max(1, min(n if n else 1, mix_w // min_w))
        pages = max(1, math.ceil(n / self.per_page)) if n else 1
        self.page = min(self.selected // self.per_page, pages - 1)
        first = self.page * self.per_page
        visible = self.strips[first:first + self.per_page]
        sw = mix_w / self.per_page

        leer = not any(s_["kind"] != "main" for s_ in self.strips)
        if leer:
            self._draw_empty(0, oben, mix_w + add_w, strip_h - oben)
        else:
            for k, s in enumerate(visible):
                self._strip_zeichnen(s, first + k, k * sw + 4, oben + 4, sw - 6, strip_h - oben - 6)

        # ＋ Neue Spur
        ax0, ax1 = mix_w + 1, mix_w + add_w - 3
        if not leer:
            # oben ＋ Spur (klein) · darunter ≈ Klangteppich – groß, farbig, mit Zustand (08.12.: „größer und auffälliger“)
            ty = int(oben + (strip_h - oben) * 0.22)
            mx = (ax0 + ax1) / 2
            self.rrect(ax0, oben + 4, ax1, ty - 3, 12, fill=P["bg"], outline=P["gold_dim"], dash=(4, 4))
            cv.create_text(mx, oben + 4 + (ty - oben - 7) * 0.40, text="＋", font=self.f_big, fill=P["gold"])
            cv.create_text(mx, oben + 4 + (ty - oben - 7) * 0.78, text="Spur", font=self.f_tiny, fill=P["gold"])
            self.hits.append((ax0, oben + 4, ax1, ty - 3, "newtrack", None, None))
            self._anchor(ax0, oben + 4, ax1, ty - 3, "＋ neue Spur: Handpan, Mikro, Synth, Looper …", "left")
            kl_an = self._klang_sig()
            farbe = P["emerald"] if kl_an else P["gold"]
            kb0, kb1 = ty + 3, int(oben + (strip_h - oben) * 0.66)
            kh = kb1 - kb0
            self.rrect(ax0 - 1, kb0, ax1 + 1, kb1, 14, fill="#173323" if kl_an else "#3a2a10", outline=farbe, width=3)
            self.rrect(ax0 + 4, kb0 + 4, ax1 - 4, kb0 + kh * 0.42, 10, fill=farbe, outline="")
            cv.create_text(mx, kb0 + 4 + (kh * 0.42 - 4) / 2, text="≈", font=self.f_huge, fill=P["black"])
            cv.create_text(mx, kb0 + kh * 0.56, text="Klang-", font=self.f_small, fill=P["champ"])
            cv.create_text(mx, kb0 + kh * 0.56 + 18, text="teppich", font=self.f_small, fill=P["champ"])
            cv.create_text(mx, kb0 + kh * 0.86, text="● spielt" if kl_an else "antippen", font=self.f_tiny, fill=farbe)
            self.hits.append((ax0, ty + 3, ax1, kb1, "klang", None, None))
            self._anchor(ax0, ty + 3, ax1, kb1, "≈ Klangteppich: Hintergrundklänge zur Handpan (auch ZS3)", "left")
            # 🎤 Gesang – gleich darunter, mit Zustand
            gs_an = bool((self._gesang_sig() or (False,))[0])
            farbe = P["emerald"] if gs_an else P["gold"]
            gb0, gb1 = kb1 + 6, strip_h - 2
            self.rrect(ax0 - 1, gb0, ax1 + 1, gb1, 14, fill="#173323" if gs_an else "#3a2a10", outline=farbe, width=3)
            cv.create_text(mx, gb0 + (gb1 - gb0) * 0.28, text="🎤", font=self.f_big, fill=farbe)
            cv.create_text(mx, gb0 + (gb1 - gb0) * 0.58, text="Gesang", font=self.f_small, fill=P["champ"])
            cv.create_text(mx, gb0 + (gb1 - gb0) * 0.82, text="● an" if gs_an else "antippen", font=self.f_tiny, fill=farbe)
            self.hits.append((ax0, gb0, ax1, gb1, "gesang", None, None))
            self._anchor(ax0, gb0, ax1, gb1, "🎤 Gesang: Mikro mit Autotune, Harmonie und Effekten", "left")
        # Rückgängig nach dem Löschen
        u = self.data.get("undo")
        su = None if u else self.data.get("szene_undo")
        if su:
            bw_, bh_ = min(mix_w - 20, 420), max(44, int(H * 0.1))
            bx, by = (mix_w - bw_) / 2, strip_h * 0.42
            self.rrect(bx, by, bx + bw_, by + bh_, 14, fill="#2a2014", outline=P["gold"], width=2)
            cv.create_text(bx + 16, by + bh_ / 2, anchor="w", font=self.f_small, fill=P["champ"],
                           text=self._clip_text(f"Szene {su['n']} gespeichert", bw_ * 0.55, self.f_small))
            self._button(bx + bw_ - 190, by + 6, 182, bh_ - 12, f"↶ Rückgängig {su['left']}", True, "szene_undo",
                         None, None, fill=P["gold"], fg=P["black"], font=self.f_small)
        if u:
            bw_, bh_ = min(mix_w - 20, 420), max(44, int(H * 0.1))
            bx, by = (mix_w - bw_) / 2, strip_h * 0.42
            self.rrect(bx, by, bx + bw_, by + bh_, 14, fill="#2a2014", outline=P["gold"], width=2)
            cv.create_text(bx + 16, by + bh_ / 2, anchor="w", font=self.f_small, fill=P["champ"],
                           text=self._clip_text(f"„{u['name']}“ gelöscht", bw_ * 0.55, self.f_small))
            self._button(bx + bw_ - 190, by + 6, 182, bh_ - 12, f"↶ Zurückholen {u['left']}", True, "undo",
                         None, None, fill=P["gold"], fg=P["black"], font=self.f_small)
            mix_w += add_w
        else:
            mix_w += add_w

        self._live_zeichnen(mix_w + 2, oben + 4, live_w - 6, strip_h - oben - 6)
        self._draw_bar(0, strip_h, W, bar_h, pages)
        if oben:
            try:
                self.draw_leiste(0)
            except Exception as e:
                log.debug(f"Leiste: {e}")
        # Warn-Banner (Klartext, wird in update_dynamic ein-/ausgeblendet) – unter der Leiste, verdeckt sie nie
        bx1 = mix_w - 6
        wb = self.rrect(8, oben + 6, bx1, oben + 6 + max(34, int(H * 0.08)), 10, fill="#3a1218", outline=P["rose"], width=2,
                        state="hidden")
        wt = cv.create_text(20, oben + 6 + max(34, int(H * 0.08)) / 2, anchor="w", text="", font=self.f_small,
                            fill="#ffe9ec", width=bx1 - 36, state="hidden")
        self.warn_items = (wb, wt)
        if self.mode == "help":
            self.draw_help()
        elif self.mode == "mix" and not leer:
            self._gez = self._sig_teile()

    def _draw_startseite(self, W, H):
        """Startseite mit Funktionen (startseite.py) statt der Kanalzüge – Leiste oben, Warnung und Hilfe wie gewohnt."""
        cv = self.canvas
        oben = self._leiste_h()
        self.sys_item = None
        self.draw_start(oben, W, H)
        if oben:
            try:
                self.draw_leiste(0)
            except Exception as e:
                log.debug(f"Leiste: {e}")
        wb = self.rrect(8, oben + 6, W - 8, oben + 6 + max(34, int(H * 0.08)), 10, fill="#3a1218", outline=P["rose"],
                        width=2, state="hidden")
        wt = cv.create_text(20, oben + 6 + max(34, int(H * 0.08)) / 2, anchor="w", text="", font=self.f_small,
                            fill="#ffe9ec", width=W - 36, state="hidden")
        self.warn_items = (wb, wt)
        if self.mode == "help":
            self.draw_help()
        elif self.mode == "mix":
            self._gez = self._sig_teile()

    # ------------------------------------------------------------------
    # Ton-Anzeige (oben in der Mitte, über dem Mischer)
    # ------------------------------------------------------------------
    def _ton_anzeige(self):
        g = getattr(self.bridge, "geraete", None)
        cv = self.canvas
        r = g.gespielt() if g is not None else None
        sig = (r[0], r[1], tuple(r[2])) if r else None
        if sig == getattr(self, "_ton_sig", None):
            if sig:
                cv.tag_raise("tonanz")
            return
        self._ton_sig = sig
        cv.delete("tonanz")
        if not r or not r[2]:
            return
        self._touch()
        from . import helfer
        from .geraete import notenname
        geraet, kanal, noten = r
        leiter = helfer.tonleiter(self.settings.get("tonart"))
        W, H = self._geom()
        teile = noten[-6:]
        fb = (self.f_huge[0], max(18, int(H / 9)))
        breite = max(W * 0.22, min(W * 0.9, len(teile) * fb[1] * 2.4 + 40))
        x0, x1 = (W - breite) / 2, (W + breite) / 2
        y0, y1 = H * 0.16, H * 0.16 + fb[1] * 2.2 + 26
        self.rrect(x0, y0, x1, y1, 18, fill="#16120f", outline=P["gold"], width=3, tags="tonanz")
        schritt = (breite - 40) / len(teile)
        for i, n in enumerate(teile):
            passt = leiter is None or (n % 12) in leiter
            cv.create_text(x0 + 20 + schritt * (i + 0.5), y0 + fb[1] * 1.2, text=notenname(n), font=fb,
                           fill=(P["emerald"] if leiter is not None else P["gold2"]) if passt else P["rose"],
                           tags="tonanz")
        name = "Keytar" if (geraet, kanal) == (self.settings.get("keytar_geraet"), self.settings.get("keytar_kanal")) \
            else geraet
        zusatz = "" if leiter is None else ("  ·  " + helfer.tonart_name(self.settings.get("tonart")))
        cv.create_text(W / 2, y1 - 16, text=f"{name} · Kanal {kanal + 1}{zusatz}", font=self.f_tiny, fill=P["tx2"],
                       tags="tonanz")

    def _draw_empty(self, x, y, w, h):
        """Leerer Start: statt eines leeren Mischers die Frage, was angeschlossen wird."""
        cv = self.canvas
        cv.create_text(x + w / 2, y + 30, text="Was schließt du an?", font=self.f_huge, fill=P["gold"])
        cv.create_text(x + w / 2, y + 62, font=self.f_small, fill=P["tx2"],
                       text="Antippen – die Spur ist sofort da, mit passenden Effekten")
        tiles = [("handpan", "Handpan", "Low-Cut, Kompressor,\nDelay im Takt, Hall"),
                 ("vocal", "Mikro / Gesang", "Kompressor und\nPlatten-Hall"),
                 ("instrument", "Instrument", "Gitarre, Didgeridoo …\nmit etwas Raum"),
                 ("synth", "Synth", "klingt am Ausgang ·\nHandpan spielt ihn"),
                 ("looper", "Looper", "Schichten aufnehmen\nund übereinanderlegen"),
                 ("audio", "Leerer Eingang", "ohne Effekte –\nselbst zusammenstellen")]
        cols, rows = 3, 2
        gx0, gy0, gx1, gy1 = x + 10, y + 86, x + w - 10, y + h - 6
        gw, gh = (gx1 - gx0) / cols, (gy1 - gy0) / rows
        for k, (key, title, sub) in enumerate(tiles):
            x0, y0 = gx0 + (k % cols) * gw, gy0 + (k // cols) * gh
            hot = key == "handpan"
            self.rrect(x0 + 5, y0 + 5, x0 + gw - 5, y0 + gh - 5, 14, fill="#2a2014" if hot else P["card2"],
                       outline=P["gold"] if hot else P["gold_dim"], width=2 if hot else 1)
            cv.create_text(x0 + gw / 2, y0 + gh * 0.36, text=title, font=self.f_mid, fill=P["champ"])
            cv.create_text(x0 + gw / 2, y0 + gh * 0.66, text=sub, font=self.f_tiny, fill=P["tx2"], justify="center")
            self.hits.append((x0 + 5, y0 + 5, x0 + gw - 5, y0 + gh - 5, "empty_tpl", None, key))
        self._anchor(gx0 + 5, gy0 + 5, gx1 - 5, gy1 - 5, "Tippe an, was du anschließt – Eingang 1 ist vorgewählt, "
                     "ändern kannst du ihn danach auf der Spur-Seite (Name antippen)")
    def _draw_bar(self, x, y, W, h, pages):
        cv = self.canvas
        cv.create_line(8, y + 1, W - 8, y + 1, fill=P["gold_dim"])
        pad = 4
        bw = max(44, int(W * 0.06))
        self._button(pad, y + pad + 2, bw, h - 2 * pad - 2, "◀", self.page > 0, "page", None, -1)
        self._button(2 * pad + bw, y + pad + 2, bw, h - 2 * pad - 2, "▶", self.page < pages - 1, "page", None, 1)
        # Szenen
        sx = 3 * pad + 2 * bw + 8
        cv.create_text(sx, y + h / 2, anchor="w", text="SZENE", font=self.f_tiny, fill=P["gold"])
        sx += int(self.f_tiny[1] * 5.8)
        scenes = self.data.get("scenes") or {}
        cur = self.data.get("last_scene")
        alt = False
        try:
            alt = bool(self.zyngui.get_alt_mode())
        except Exception:
            pass
        sbw = max(42, int(W * 0.058))
        for k in range(1, 5):
            n = k + 4 if alt else k
            has = scenes.get(str(n))
            on = cur == str(n)
            self._button(sx, y + pad + 2, sbw, h - 2 * pad - 2, str(n), True, "scene", None, n,
                         fill=P["gold"] if on else (P["card2"] if has else P["bg"]),
                         fg=P["black"] if on else (P["champ"] if has else P["tx2"]),
                         outline=P["gold_dim"] if has and not on else P["line"], font=self.f_mid)
            sx += sbw + pad
        self._anchor(3 * pad + 2 * bw + 8, y + pad, sx, y + h - pad,
                     "Szenen: tippen = laden · lang drücken = jetzigen Klang speichern", "up")
        mb = self.data.get("morph_beats", 4)
        lbl = "hart" if not mb else f"↝ {int(mb)}"
        self._button(sx + 4, y + pad + 2, int(sbw * 1.3), h - 2 * pad - 2, lbl, True, "morph", None, None,
                     fill=P["card2"], fg=P["gold2"] if self.data.get("morph") else P["champ"], font=self.f_small)
        tx = sx + 12 + int(sbw * 1.3)
        bpm = self.data.get("tempo")
        tw_ = int(sbw * 1.65)
        self.tap_btn = (tx, y + pad + 2, tw_, h - 2 * pad - 2)
        self._button(tx, y + pad + 2, tw_, h - 2 * pad - 2, f"TAP {bpm:g}" if bpm else "TAP", True, "tap",
                     None, None, fill=P["bg"], fg=P["gold"], outline=P["gold"], font=self.f_small)
        self._anchor(sx + 4, y + pad, tx + tw_, y + h - pad, "Überblenden zwischen Szenen · TAP: Tempo im Takt tippen", "up")
        rx = tx + tw_ + pad
        rw_ = int(sbw * 1.15)
        self._button(rx, y + pad + 2, rw_, h - 2 * pad - 2, "● REC", True, "rec", None, None,
                     fill=P["rose"] if self.rec_on else P["bg"], fg="#ffffff" if self.rec_on else P["rose"],
                     outline=P["rose"], font=self.f_tiny)
        self._anchor(rx, y + pad, rx + rw_, y + h - pad, "Set aufnehmen (alles, was rauskommt): 5 s gedrückt halten = starten/beenden", "up")
        # rechts: Effekte, Sperre, Mehr
        mw = max(54, int(W * 0.08))
        ew = int(mw * 1.35)
        # Der Weg zu den anderen Programmen – DJ-Pult, Barden Beats, Bard Hero (groß und golden)
        self._button(W - 3 * (pad + mw) - (ew - mw), y + pad + 2, ew, h - 2 * pad - 2,
                     "⇄ Apps", True, "apps", None, None, fill=P["gold"], fg=P["black"], outline=P["gold"],
                     font=self.f_mid)
        self._anchor(W - 3 * (pad + mw) - (ew - mw), y + pad, W - 2 * (pad + mw), y + h - pad,
                     "Andere Programme: DJ-Pult, Barden Beats, Bard Hero", "up")
        self._button(W - pad - mw, y + pad + 2, mw, h - 2 * pad - 2, "⋯", True, "more", None, None,
                     font=self.f_big, fg=P["gold"])
        au_an = self._auftritt_sig()
        self._button(W - 2 * (pad + mw), y + pad + 2, mw, h - 2 * pad - 2,
                     "🔒 AUFTRITT" if au_an else "🔒 Auftritt", True, "lock", None, "unten",
                     fill=P["purple"] if au_an else P["card2"], font=self.f_tiny)
        self._anchor(W - 3 * (pad + mw) - (ew - mw), y + pad, W - 3 * (pad + mw) - (ew - mw) + ew, y + h - pad,
                     "DJ-Pult: Mixxx im Vollbild mit dem DDJ (⇄ Apps)" if getattr(self, "dj_installed", False)
                     else "alle Effekte aller Spuren", "up")
        self._anchor(W - 2 * (pad + mw), y + pad, W - pad, y + h - pad,
                     "🔒 Auftritts-Modus: 3 s halten = an/aus (keine Updates; Schutz fürs Mischpult wählbar) · "
                     "⋯ = Mehr: DJ, Barden Beats, Einstellungen", "up")
        try:
            from . import auftritt as _au
            from . import updater
            # zwischen REC und ⇄ Apps: nur so viel, wie in die Lücke passt (der Auftritts-Modus zeigt sich am 🔒-Knopf)
            luecke = (W - 3 * (pad + mw) - (ew - mw) - 8) - (rx + rw_ + 6)
            if not _au.an() and updater.status.get("available") and luecke > 30:
                cv.create_text(W - 3 * (pad + mw) - (ew - mw) - 8, y + h / 2, anchor="e", font=self.f_tiny, fill=P["gold"],
                               text=self._passend(f"Update {updater.status.get('latest')} → ⋯", luecke, self.f_tiny, 2),
                               justify="right")
        except Exception:
            pass

    def _draw_strip(self, s, index, x, y, w, h):
        cv = self.canvas
        cid = s["id"]
        sel = index == self.selected
        it = {}
        self.rrect(x, y, x + w, y + h, 12, fill=P["card2"] if sel else P["card"],
                   outline=P["gold"] if sel else P["line"], width=2 if sel else 1)
        self.hits.append((x, y, x + w, y + h, "select", cid, index))
        pad = 6
        cx0, cx1 = x + pad, x + w - pad
        cy = y + pad

        # Name (antippen → Spur-Seite: Eingänge, Name, Löschen …)
        first_vis = not any(a[4].startswith("Name antippen") for a in self.help_anchors)
        name = self._clip_text(s["name"], w - 2 * pad, self.f_big)
        it["name"] = cv.create_text(x + w / 2, cy + self.f_big[1] * 0.95, text=name, font=self.f_big, fill=P["champ"])
        if s["kind"] != "main":
            self.hits.append((x, y, x + w, cy + self.f_big[1] * 2, "chanedit", cid, None))
        if first_vis and s["kind"] != "main":
            self._anchor(x, y, x + w, cy + self.f_big[1] * 2, "Name antippen: Eingang, Auto-Gain, Stimmgerät, Löschen …")
        cy += self.f_big[1] * 2
        cv.create_line(cx0 + 10, cy, cx1 - 10, cy, fill=P["gold_dim"] if sel else P["line"])
        cy += 4

        # Preset- oder Gain-Zeile
        row_h = max(28, int(h * 0.085))
        aw = max(26, int(w * 0.22))
        if s["preset"]:
            self._button(cx0, cy, aw, row_h, "‹", True, "preset", cid, -1, fill=P["bg"], fg=P["gold"], font=self.f_big)
            self._button(cx1 - aw, cy, aw, row_h, "›", True, "preset", cid, 1, fill=P["bg"], fg=P["gold"], font=self.f_big)
            cv.create_text(x + w / 2, cy + row_h / 2, font=self.f_small, fill=P["champ"],
                           text=self._clip_text(s["preset"]["name"], w - 2 * aw - 8, self.f_small))
        elif s.get("gain") is not None:
            self._button(cx0, cy, aw, row_h, "−", True, "gain", cid, -1, fill=P["bg"], fg=P["gold"], font=self.f_big)
            self._button(cx1 - aw, cy, aw, row_h, "+", True, "gain", cid, 1, fill=P["bg"], fg=P["gold"], font=self.f_big)
            g = s["gain"]
            lt, ls = self._zeilenhoehe(self.f_tiny), self._zeilenhoehe(self.f_small)
            if row_h >= lt + ls - 2:                 # „GAIN“ nur, wenn es über dem Wert Platz hat
                gy = cy + (row_h - lt - ls) / 2
                cv.create_text(x + w / 2, gy, anchor="n", font=self.f_tiny, fill=P["tx2"], text="GAIN")
                cv.create_text(x + w / 2, gy + lt, anchor="n", font=self.f_small, fill=P["champ"],
                               text=f"{'+' if g > 0 else ''}{g} dB")
            else:
                cv.create_text(x + w / 2, cy + row_h / 2, font=self.f_small, fill=P["champ"],
                               text=f"{'+' if g > 0 else ''}{g} dB")
            self.hits.append((cx0 + aw, cy, cx1 - aw, cy + row_h, "gain0", cid, None))
            if first_vis:
                self._anchor(cx0, cy, cx1, cy + row_h, "Gain: Eingang lauter/leiser")
        else:
            kind = {"audio": "Audio-Eingang", "main": "Hauptausgang", "bus": "Bus"}.get(s["kind"], "")
            cv.create_text(x + w / 2, cy + row_h / 2, text=kind, font=self.f_small, fill=P["tx2"])
        cy += row_h + 6

        # unten: M/S/❄ und Effekte
        ms_h = max(34, int(h * 0.1))
        fx_h = max(28, int(h * 0.08))
        prio = {"reverb": 0, "delay": 1, "comp": 2, "eq": 3}
        max_fx = 3 if h > 300 else 2
        fx_list = sorted(sorted(s["fx"], key=lambda f: prio.get(f.get("kind"), 4))[:max_fx], key=lambda f: f["i"])
        add_btn = s["kind"] != "main"
        bottom = y + h - pad
        ms_y = bottom - ms_h
        fx_y = ms_y - 6 - (len(fx_list) + (1 if add_btn else 0)) * (fx_h + 4)

        # Fader + Pegel
        fy0, fy1 = cy, fx_y - 6
        mw = max(8, int(w * 0.09))
        it["meterA"] = (cx0, fy0, cx0 + mw / 2 - 1, fy1)
        it["meterB"] = (cx0 + mw / 2 + 1, fy0, cx0 + mw, fy1)
        for key in ("meterA", "meterB"):
            a, b, c, d = it[key]
            cv.create_rectangle(a, b, c, d, fill=P["black"], outline="")
            it[key + "_bar"] = cv.create_rectangle(a, d, c, d, fill=P["emerald"], outline="")
            it[key + "_hold"] = cv.create_line(a, d, c, d, fill=P["champ"], width=2)
        fx0 = cx0 + mw + 6
        it["fader"] = (fx0, fy0, cx1, fy1)
        self.rrect(fx0, fy0, cx1, fy1, 8, fill=P["black"], outline=P["line"])
        it["fill"] = cv.create_rectangle(fx0 + 2, fy1, cx1 - 2, fy1 - 1, fill=P["gold"], outline="")
        it["glow"] = cv.create_line(fx0 + 2, fy1, cx1 - 2, fy1, fill=P["gold2"], width=2)
        it["cap"] = cv.create_rectangle(fx0 + 5, fy1 - 4, cx1 - 5, fy1 + 4, fill=P["champ"], outline="")
        it["val_xy"] = ((fx0 + cx1) / 2, fy0 + self.f_small[1] + 4)
        it["val"] = cv.create_text(*it["val_xy"], text="", font=self.f_small, fill=P["champ"])
        if s["level"] is not None:
            self.hits.append((fx0, fy0, cx1, fy1, "fader", cid, (fy0, fy1)))
        if first_vis and s["kind"] != "main":
            self._anchor(cx0, fy0 + (fy1 - fy0) * 0.3, cx1, fy0 + (fy1 - fy0) * 0.62,
                         "Fader: Lautstärke ziehen · Balken links = Pegel (rot = zu laut)")

        # Effekte (kurz = an/aus, lang = Regler)
        fy = fx_y
        for f in fx_list:
            on = f["on"]
            col = KIND_COL.get(f.get("kind"), P["emerald"])
            label = f["name"] + (f"  ♩{f['sync']}" if f.get("sync") else "")
            self._button(cx0, fy, cx1 - cx0, fx_h, self._clip_text(label, cx1 - cx0 - 8, self.f_small), True,
                         "fx", cid, f["i"], fill=col if on else P["bg"], fg=P["black"] if on else P["champ"],
                         font=self.f_small, outline=col if not on else "", r=6)
            fy += fx_h + 4
        if first_vis and s["kind"] != "main" and fx_list:
            self._anchor(cx0, fx_y, cx1, fy, "Effekt antippen = an/aus · lang drücken = Regler")
        if add_btn:
            more = len(s["fx"]) - len(fx_list)
            self._button(cx0, fy, cx1 - cx0, fx_h, "＋ Effekt" + (f"  (+{more})" if more > 0 else ""), True,
                         "browse", cid, None, fill=P["bg"], fg=P["gold"], font=self.f_small, outline=P["gold_dim"], r=6)

        # Mute / Solo / Freeze
        bx1 = cx1
        if s.get("freeze") is not None:
            fw = max(28, int((cx1 - cx0) * 0.3))
            self._button(cx1 - fw, ms_y, fw, ms_h, "❄", True, "freeze", cid, None,
                         fill=P["ice"] if s["freeze"] else P["bg"], fg=P["black"] if s["freeze"] else P["champ"],
                         font=self.f_big, outline=P["line"])
            bx1 = cx1 - fw - 4
        if s["solo"] is None:
            self._button(cx0, ms_y, bx1 - cx0, ms_h, "MUTE", True, "mute", cid, None,
                         fill=P["rose"] if s["mute"] else P["bg"], outline=P["line"])
        else:
            half = (bx1 - cx0 - 4) / 2
            self._button(cx0, ms_y, half, ms_h, "M", True, "mute", cid, None,
                         fill=P["rose"] if s["mute"] else P["bg"], outline=P["line"])
            self._button(cx0 + half + 4, ms_y, half, ms_h, "S", True, "solo", cid, None,
                         fill=P["solo"] if s["solo"] else P["bg"], fg=P["black"] if s["solo"] else None,
                         outline=P["line"])
        if first_vis and s["kind"] != "main":
            self._anchor(cx0, ms_y, cx1, ms_y + ms_h, "M stumm · S solo · ❄ Hall einfrieren (lang drücken erklärt)", "down")
        self.items[cid] = it

    def _draw_live(self, x, y, w, h):
        cv = self.canvas
        s = self._sel_strip()
        self.rrect(x, y, x + w, y + h, 14, fill=P["card"], outline=P["gold_dim"], width=1)
        cv.create_text(x + 12, y + 14, anchor="w", text="LIVE", font=self.f_small, fill=P["gold"])
        # ?-Knopf: erklärt alles auf dieser Seite
        qx = x + 12 + int(self.f_small[1] * 3.6)
        self.rrect(qx, y + 3, qx + 34, y + 26, 99, fill="#2a2014", outline=P["gold"], width=2)
        cv.create_text(qx + 17, y + 14, text="?", font=self.f_small, fill=P["gold"])
        self.hits.append((qx - 6, y, qx + 40, y + 30, "help", None, None))
        # Systemlast oben rechts (wird in update_dynamic aufgefrischt)
        self.sys_item = cv.create_text(x + w - 10, y + 14, anchor="e", font=self.f_tiny, fill=P["tx2"], text="")
        self.sys_hit = (x + w * 0.45, y, x + w, y + 28)
        self.hits.append((x + w * 0.45, y, x + w, y + 28, "sysinfo", None, None))
        if not s or s["kind"] == "main":
            leer = not any(s_["kind"] != "main" for s_ in self.strips)
            cv.create_text(x + w / 2, y + h / 2, font=self.f_small, fill=P["tx2"], width=w - 24, justify="center",
                           text="Hier erscheinen die Live-Regler,\nsobald es eine Spur gibt" if leer else "Kanal wählen")
            return
        cv.create_text(x + 12, y + 32, anchor="w", font=self.f_tiny, fill=P["champ"],
                       text=self._clip_text(s["name"], w - 24, self.f_tiny))
        chain = self._sel_chain()
        slots = []
        if chain is not None:
            try:
                slots = [self.pf.slot_info(chain, sl) for sl in self.pf.live_slots(chain)]
            except Exception as e:
                log.debug(f"Live: {e}")
        top = y + 42
        pads_h = int(h * 0.32)
        self._anchor(x + 6, top, x + w - 6, y + h - pads_h - 8,
                     "Die 4 Drehregler am Zynthian – oder hier ziehen", "left")
        self._anchor(x + 6, y + h - pads_h, x + w - 6, y + h - 4,
                     "Halten wirkt solange gedrückt · Panik beruhigt alles", "left")
        sh = (h - 42 - pads_h - 8) / 4
        for k, sl in enumerate(slots):
            sy = top + k * sh
            star = "★ " if sl.get("pin") else ""
            label = f"{k + 1}  {star}{sl['name']}"
            if sl.get("fxname") and not sl.get("pin"):
                label += f" · {sl['fxname']}"
            cv.create_text(x + 12, sy + sh * 0.26, anchor="w", font=self.f_tiny, fill=P["champ"],
                           text=self._clip_text(label, w - 70, self.f_tiny))
            vt = cv.create_text(x + w - 12, sy + sh * 0.26, anchor="e", font=self.f_tiny, fill=P["gold2"],
                                text=sl.get("text", ""))
            bx0, bx1, by0, by1 = x + 12, x + w - 12, sy + sh * 0.5, sy + sh * 0.78
            self.rrect(bx0, by0, bx1, by1, 5, fill=P["black"], outline=P["line"])
            bar = cv.create_rectangle(bx0 + 1, by0 + 1, bx0 + 1, by1 - 1, fill=P["gold"], outline="")
            self.live_items.append((k, bar, vt, (bx0, by0, bx1, by1)))
            if sl["kind"] != "none":
                self.hits.append((bx0, sy, bx1, sy + sh, "slot", s["id"], (k, bx0, bx1)))
        # Halte-Tasten
        py = y + h - pads_h
        gw = (w - 30) / 2
        gh = (pads_h - 16) / 2
        frz = s.get("freeze")
        thr = s.get("throw")
        self._button(x + 10, py, gw, gh, "❄ Freeze", frz is not None, "p_freeze", s["id"], None,
                     fill=P["ice"] if frz else P["bg"], fg=P["black"] if frz else None, font=self.f_small,
                     outline=P["line"])
        self._button(x + 20 + gw, py, gw, gh, "↯ Echo", True, "p_throw", s["id"], None,
                     fill=P["gold"] if thr else P["bg"], fg=P["black"] if thr else None, font=self.f_small,
                     outline=P["line"])
        self._button(x + 10, py + gh + 6, gw, gh, "XY-Feld", True, "xy", s["id"], None, fill=P["bg"],
                     font=self.f_small, fg=P["gold"], outline=P["gold_dim"])
        self._button(x + 20 + gw, py + gh + 6, gw, gh, "Panik", True, "panic", None, None, fill=P["bg"],
                     font=self.f_small, fg=P["rose"], outline=P["rose"])

    def _warn(self, text):
        now = time.monotonic()
        if self.warn and self.warn["text"] == text:
            self.warn["t"] = now
        elif not self.warn or now - self.warn["t"] > 1.5:
            self.warn = {"text": text, "t": now}

    def _dyn(self, art, item, *werte, **kw):
        """coords/itemconfig nur, wenn sich der Wert geändert hat. update_dynamic läuft alle 80 ms für jeden Kanal –
        früher gingen so ~1500 Tk-Aufrufe je Sekunde an Tcl/X, auch wenn sich nichts bewegte (Nacht-Dauertest
        2026-12-04: Hänger in update_dynamic, Xorg dauerhaft ~12 % CPU). Der Merker gilt je Canvas-Element; nach dem
        Neuzeichnen (neue Element-Nummern) leert ihn tick()."""
        c = self.__dict__.setdefault("_dyn_merker", {})
        schl = (art, item)
        if art == "coords":
            werte = tuple(int(round(v)) for v in werte)          # ganze Bildpunkte: kleinere Schwankungen zeichnen nichts neu
        wert = (werte, tuple(sorted(kw.items()))) if kw else werte
        if c.get(schl) == wert:
            return False
        c[schl] = wert
        if art == "coords":
            self.canvas.coords(item, *werte)
        else:
            self.canvas.itemconfig(item, **kw)
        return True

    def _dyn_vergessen(self):
        self.__dict__["_dyn_merker"] = {}

    def update_dynamic(self):
        if getattr(self, "_durchreichen", False):
            return                      # Taste im Menü wirkt auf den Mischer – das Menü bleibt stehen (menue_weiche.py)
        now = time.monotonic()
        cv = self.canvas
        if len(self.__dict__.get("_dyn_merker") or ()) > 4000:      # Sicherung: Merker wächst nie unbegrenzt
            self._dyn_vergessen()
        for s in self.strips:
            it = self.items.get(s["id"])
            if not it:
                continue
            fx0, fy0, fx1, fy1 = it["fader"]
            lvl = s["level"] if s["level"] is not None else 0.0
            if self.drag and self.drag[0] == "fader" and self.drag[1] == s["id"] and self.drag[4] is not None:
                lvl = self.drag[4]
            yy = fy1 - (fy1 - fy0) * max(0.0, min(1.0, lvl))
            self._dyn("coords", it["fill"], fx0 + 2, yy, fx1 - 2, fy1 - 1)
            self._dyn("coords", it["glow"], fx0 + 2, yy, fx1 - 2, yy)
            self._dyn("coords", it["cap"], fx0 + 5, yy - 4, fx1 - 5, yy + 4)
            self._dyn("cfg", it["fill"], fill="#4a3f33" if s["mute"] else P["gold"])
            db = "−∞" if lvl <= 0.0001 else f"{20 * math.log10(lvl):.1f}"
            # dB-Zahl: steht der Fader-Knopf genau darauf (fast ganz oben), rückt sie darunter; auf dem Balken dunkel
            vx, vy = it.get("val_xy") or ((fx0 + fx1) / 2, fy0 + 14)
            if abs(yy - vy) < 14:
                vy = yy + 15
            self._dyn("coords", it["val"], vx, vy)
            self._dyn("cfg", it["val"], text=f"{db} dB", fill=P["black"] if yy < vy and not s["mute"] else P["champ"])
            m = s.get("meter") or [FLOOR] * 4
            if max(m[2], m[3]) >= -0.5:
                self.clip_t[s["id"]] = now
                if s["kind"] == "main":
                    self._warn("Hauptausgang übersteuert – Fader runter oder in den Einstellungen "
                               "„Schutz vor Übersteuern“ einschalten")
                elif s.get("gain") is not None:
                    self._warn(f"„{s['name']}“ ist zu laut – Gain runter (−) oder Auto-Gain (Namen antippen)")
                else:
                    self._warn(f"„{s['name']}“ ist zu laut – Fader runter")
            self._dyn("cfg", it["name"], fill=P["rose"] if now - self.clip_t.get(s["id"], -99) < 2.5 else P["champ"])
            for k, key in enumerate(("meterA", "meterB")):
                a, b, c, d = it[key]
                frac = max(0.0, min(1.0, (m[k] - FLOOR) / -FLOOR))
                hold = max(0.0, min(1.0, (m[k + 2] - FLOOR) / -FLOOR))
                self._dyn("coords", it[key + "_bar"], a, d - (d - b) * frac, c, d)
                self._dyn("cfg", it[key + "_bar"], fill=P["emerald"] if m[k] < -12 else (P["gold2"] if m[k] < -3 else P["rose"]))
                yh = d - (d - b) * hold
                self._dyn("coords", it[key + "_hold"], a, yh, c, yh)
        # Systemlast
        self._paint_sys()
        getattr(self, "_leiste_pflegen", lambda: None)()          # Leiste oben (leiste.py) – höchstens 1×/s
        v = self.data.get("sys") or {}
        if v.get("xrun"):
            self._warn("Kurze Aussetzer im Ton – zu viele Effekte? Einen Hall weniger hilft meist.")
        elif v.get("hot"):
            self._warn("Der Zynthian wird sehr warm – für Luft sorgen.")
        elif v.get("volt"):
            self._warn("Zu wenig Strom – Netzteil oder Akku prüfen.")
        wi = self.warn_items
        if wi:
            show = self.warn and now - self.warn["t"] < 4.0
            try:
                self._dyn("cfg", wi[0], state="normal" if show else "hidden")
                self._dyn("cfg", wi[1], state="normal" if show else "hidden", text=self.warn["text"] if show else "")
                if show:
                    cv.tag_raise(wi[0])
                    cv.tag_raise(wi[1])
            except Exception:
                pass
        # Live-Leiste
        chain = self._sel_chain()
        if chain is not None and self.live_items:
            try:
                slots = [self.pf.slot_info(chain, sl) for sl in self.pf.live_slots(chain)]
                for k, bar, vt, (bx0, by0, bx1, by1) in self.live_items:
                    if k < len(slots):
                        v = max(0.0, min(1.0, float(slots[k].get("value") or 0)))
                        self._dyn("coords", bar, bx0 + 1, by0 + 1, bx0 + 1 + (bx1 - bx0 - 2) * v, by1 - 1)
                        self._dyn("cfg", vt, text=slots[k].get("text", ""))
            except Exception as e:
                log.debug(f"Live-Anzeige: {e}")

    # ------------------------------------------------------------------
    # Systemlast
    # ------------------------------------------------------------------

    def _paint_sys(self):
        it = getattr(self, "sys_item", None)
        if not it:
            return
        v = self.data.get("sys") or {}
        parts, col = [], P["tx2"]
        load = v.get("dsp") if v.get("dsp") is not None else v.get("cpu")
        if load is not None:
            parts.append(f"{'DSP' if v.get('dsp') is not None else 'CPU'} {load}%")
            col = P["emerald"] if load < 60 else (P["gold2"] if load < 80 else P["rose"])
        if v.get("temp") is not None:
            parts.append(f"{v['temp']}°")
            if v["temp"] >= 75:
                col = P["rose"]
        if v.get("xrun"):
            parts.append("⚠ Aussetzer")
            col = P["rose"]
        elif v.get("volt"):
            parts.append("⚡ Strom")
            col = P["rose"]
        try:
            self.canvas.itemconfig(it, text=" · ".join(parts), fill=col)
        except Exception:
            pass
