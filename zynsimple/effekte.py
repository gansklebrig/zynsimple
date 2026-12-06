# -*- coding: utf-8 -*-
"""
ZynSimple – Effekte: XY-Feld, Effekt-Ansicht, Auswahl, Regler

XY-Feld, große Effekt-Ansicht (alle Kanäle, alle Effekte, große Mute-Tasten), Effekt-/Synth-Auswahl (9 Kacheln
pro Seite) und die Effekt-Regler- bzw. Pegel-Seite einer Spur samt Tempo-Sync.

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt EffekteBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren.
"""

import logging
import math
import threading
import time

from .zeichen import P, KIND_COL

log = logging.getLogger("zynsimple")


class EffekteBaustein:
    """Effekte: XY-Feld, Effekt-Ansicht, Auswahl, Regler."""

    # ------------------------------------------------------------------
    # XY-Feld
    # ------------------------------------------------------------------

    def open_xy(self, cid):
        self.mode = "xy"
        self.xy_chain = cid
        self.xy_spring = bool(self.settings.get("xy_spring", False))
        self.edit_tick = 0
        self.draw_xy()

    def draw_xy(self):
        cv = self.canvas
        cv.delete("all")
        self.xy_hits = []
        W, H = self._geom()
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        try:
            chain = self.bridge._chain(self.xy_chain)
            x, y = self.pf.xy_pos(chain)
            name = self.bridge._name(chain)
        except Exception:
            self.mode = "mix"
            self.sig = None
            return
        side = 120
        bx0, by0, bx1, by1 = 20, 44, W - side - 20, H - 16
        self.xy_box = (bx0, by0, bx1, by1)
        self.rrect(bx0, by0, bx1, by1, 16, fill=P["card"], outline=P["gold_dim"], width=1)
        for k in range(1, 4):
            gx = bx0 + (bx1 - bx0) * k / 4
            gy = by0 + (by1 - by0) * k / 4
            cv.create_line(gx, by0 + 6, gx, by1 - 6, fill=P["line"], dash=(2, 6))
            cv.create_line(bx0 + 6, gy, bx1 - 6, gy, fill=P["line"], dash=(2, 6))
        px, py = bx0 + (bx1 - bx0) * x, by1 - (by1 - by0) * y
        self.xy_dot = []
        for r, col in ((34, "#2a2014"), (24, "#4a3618"), (15, P["gold_dim"]), (9, P["gold"]), (4, P["gold2"])):
            self.xy_dot.append((cv.create_oval(px - r, py - r, px + r, py + r, fill=col, outline=""), r))
        cv.create_text(20, 22, anchor="w", text=f"XY · {name}", font=self.f_big, fill=P["gold"])
        cv.create_text(bx1 - 10, by1 - 12, anchor="e", text="Echo →", font=self.f_small, fill=P["tx2"])
        cv.create_text(bx0 + 12, by0 + 14, anchor="w", text="↑ Raum", font=self.f_small, fill=P["tx2"])
        self.xy_lbl = cv.create_text(px, py - 42, text=f"Echo {int(x * 100)} · Raum {int(y * 100)}", font=self.f_tiny,
                                     fill=P["champ"])
        sx = W - side - 4
        def btn(yy, label, art, on=False):
            self.rrect(sx, yy, W - 10, yy + 56, 12, fill=P["gold"] if on else P["card2"], outline=P["line"])
            cv.create_text((sx + W - 10) / 2, yy + 28, text=label, font=self.f_small,
                           fill=P["black"] if on else P["champ"], width=side - 20, justify="center")
            self.xy_hits.append((sx, yy, W - 10, yy + 56, art))
        btn(44, "zurück-\nfedern", "spring", self.xy_spring)
        btn(110, "Fertig", "close")

    def xy_press(self, ev):
        for h in self.xy_hits:
            if h[0] <= ev.x <= h[2] and h[1] <= ev.y <= h[3]:
                if h[4] == "close":
                    self.mode = "mix"
                    self.sig = None
                    self._save_soon()
                elif h[4] == "spring":
                    self.xy_spring = not self.xy_spring
                    self.draw_xy()
                return
        bx0, by0, bx1, by1 = self.xy_box
        if bx0 <= ev.x <= bx1 and by0 <= ev.y <= by1:
            try:
                chain = self.bridge._chain(self.xy_chain)
                self.xy_start = self.pf.xy_pos(chain)
            except Exception:
                self.xy_start = (0, 0)
            self.edit_drag = "xy"
            self.xy_motion(ev)

    def _xy_move(self, x, y):
        bx0, by0, bx1, by1 = self.xy_box
        x, y = max(0.0, min(1.0, x)), max(0.0, min(1.0, y))
        px, py = bx0 + (bx1 - bx0) * x, by1 - (by1 - by0) * y
        cv = self.canvas
        for item, r in getattr(self, "xy_dot", []):
            cv.coords(item, px - r, py - r, px + r, py + r)
        if getattr(self, "xy_lbl", None):
            cv.coords(self.xy_lbl, px, py - 42)
            cv.itemconfig(self.xy_lbl, text=f"Echo {int(x * 100)} · Raum {int(y * 100)}")

    def xy_motion(self, ev):
        if self.edit_drag != "xy":
            return
        bx0, by0, bx1, by1 = self.xy_box
        x = (ev.x - bx0) / max(1, bx1 - bx0)
        y = (by1 - ev.y) / max(1, by1 - by0)
        try:
            self.bridge.action(self.xy_chain, "xy", {"x": x, "y": y})
        except Exception:
            pass
        self._xy_move(x, y)

    def xy_release(self):
        if self.edit_drag == "xy" and getattr(self, "xy_spring", False):
            x, y = getattr(self, "xy_start", (0, 0))
            try:
                self.bridge.action(self.xy_chain, "xy", {"x": x, "y": y})
            except Exception:
                pass
            self._xy_move(x, y)

    # ------------------------------------------------------------------
    # Große Effekt-Ansicht: alle Kanäle, alle Effekte, große Mute-Tasten
    # ------------------------------------------------------------------

    def open_fxview(self):
        self.mode = "fxview"
        self.fx_page = 0
        self.fx_sig = None
        self.draw_fxview()

    def draw_fxview(self):
        cv = self.canvas
        cv.delete("all")
        self.fxv_hits = []
        W, H = self._geom()
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        bar_h = max(40, H // 10)
        chans = [s for s in self.strips if s["kind"] != "main"]
        per = 4
        pages = max(1, math.ceil(len(chans) / per))
        self.fx_page = max(0, min(getattr(self, "fx_page", 0), pages - 1))
        shown = chans[self.fx_page * per:self.fx_page * per + per]
        rh = (H - bar_h - 8) / per
        mw = int(W * 0.2)
        if not chans:
            cv.create_text(W / 2, (H - bar_h) / 2, text="Noch keine Kanäle", font=self.f_mid, fill=P["tx2"])
        for r, s in enumerate(shown):
            y0, y1 = 6 + r * rh, 6 + (r + 1) * rh - 6
            muted = bool(s.get("mute"))
            self.rrect(6, y0, 6 + mw, y1, 14, fill=P["rose"] if muted else P["card2"], outline=P["line"])
            cv.create_text(6 + mw / 2, y0 + (y1 - y0) * 0.36, text=self._clip_text(s["name"], mw - 12, self.f_small),
                           font=self.f_small, fill="#ffffff" if muted else P["champ"])
            cv.create_text(6 + mw / 2, y0 + (y1 - y0) * 0.7, text="STUMM" if muted else "MUTE",
                           font=self.f_mid, fill="#ffffff" if muted else P["tx2"])
            self.fxv_hits.append((6, y0, 6 + mw, y1, "vmute", s["id"], None))
            fx = s["fx"]
            n = max(1, min(6, len(fx) + 1))
            gx0 = 14 + mw
            gw = (W - gx0 - 6) / max(4, n)
            for k, f in enumerate(fx[:5]):
                x0 = gx0 + k * gw
                on = f.get("on")
                col = KIND_COL.get(f.get("kind"), P["emerald"])
                self.rrect(x0, y0, x0 + gw - 8, y1, 14, fill=col if on else P["card"],
                           outline=col, width=2 if not on else 1)
                cv.create_text(x0 + (gw - 8) / 2, y0 + (y1 - y0) * 0.4, width=gw - 20, justify="center",
                               text=self._clip_text(f["name"], (gw - 16) * 1.8, self.f_small), font=self.f_small,
                               fill=P["black"] if on else P["champ"])
                cv.create_text(x0 + (gw - 8) / 2, y0 + (y1 - y0) * 0.78, font=self.f_tiny,
                               fill="#3a2a10" if on else P["tx2"], text="AN" if on else "aus")
                self.fxv_hits.append((x0, y0, x0 + gw - 8, y1, "vfx", s["id"], f["i"]))
            if len(fx) < 5:
                x0 = gx0 + len(fx) * gw
                self.rrect(x0, y0, x0 + gw - 8, y1, 14, fill=P["bg"], outline=P["gold_dim"], dash=(4, 4))
                cv.create_text(x0 + (gw - 8) / 2, (y0 + y1) / 2, text="＋ Effekt", font=self.f_small, fill=P["gold"])
                self.fxv_hits.append((x0, y0, x0 + gw - 8, y1, "vadd", s["id"], None))
        yb = H - bar_h
        cv.create_line(8, yb + 1, W - 8, yb + 1, fill=P["gold_dim"])
        bw = max(80, W // 7)
        synths = [s for s in chans if s["kind"] == "synth"]

        def btn(xx, w, label, art, on=True, fill=None, fg=None):
            self.rrect(xx, yb + 6, xx + w, H - 4, 10, fill=fill or P["card2"], outline="")
            cv.create_text(xx + w / 2, (yb + H) / 2 + 1, text=label, font=self.f_small,
                           fill=(fg or P["champ"]) if on else P["tx2"])
            if on:
                self.fxv_hits.append((xx, yb + 6, xx + w, H - 4, art, None, None))
        btn(4, int(bw * 0.6), "◀", "vpage-", self.fx_page > 0)
        btn(8 + int(bw * 0.6), int(bw * 0.6), "▶", "vpage+", self.fx_page < pages - 1)
        cv.create_text(16 + int(bw * 1.2), (yb + H) / 2, anchor="w", font=self.f_tiny, fill=P["tx2"],
                       text="tippen = an/aus · lang = Regler")
        btn(W - 3 * bw - 12, bw, "＋ Synth", "vsynth", True, fg=P["gold"])
        if synths:
            allm = all(s.get("mute") for s in synths)
            btn(W - 2 * bw - 8, bw, "Synths laut" if allm else "Synths stumm", "vsmute", True,
                fill=P["rose"] if allm else None)
        btn(W - bw - 4, bw, "Mischer", "vclose", True, fill=P["gold"], fg=P["black"])

    def fxview_press(self, ev):
        h = self._hit(self.fxv_hits, ev.x, ev.y)
        if not h:
            return
        art, cid, extra = h[4], h[5], h[6]
        b = self.bridge
        try:
            if art == "vmute":
                b.action(cid, "mute")
            elif art == "vfx":
                aid = self.canvas.after(550, lambda: self._long_press())
                self.press = ["vfx", cid, extra, aid, time.monotonic(), False]
                return
            elif art == "vadd":
                self.open_browser(cid)
                return
            elif art == "vpage-":
                self.fx_page -= 1
            elif art == "vpage+":
                self.fx_page += 1
            elif art == "vsynth":
                self.open_synth_browser()
                return
            elif art == "vsmute":
                b.action(None, "mute_kind", {"kind": "synth"})
            elif art == "vclose":
                self.mode = "mix"
                self.sig = None
                return
        except Exception as e:
            self._flash(str(e))
        self.fx_sig = None
        self.data = b.snapshot()
        self.strips = self.data["strips"]
        self.draw_fxview()

    # ------------------------------------------------------------------
    # Effekt-Auswahl (9 Kacheln pro Seite)
    # ------------------------------------------------------------------

    def open_synth_browser(self, kanal=None, titel=None):
        items = [dict(t) for t in self.x.synth_tiles()]
        known = {t["eng"] for t in items}
        for c in self.x.all_synths():
            for it in c["items"]:
                if it["eng"] not in known:
                    items.append({"group": c["cat"], "label": it["name"], "icon": "", "eng": it["eng"]})
        self.browser = {"chain": None, "page": 0, "items": items, "busy": None, "synth": True, "kanal": kanal,
                        "titel": titel}
        self.mode = "browse"
        self.draw_browser()

    def open_browser(self, cid):
        items = [dict(t) for t in self.x.fx_tiles()]
        known = {t["eng"] for t in items}
        for c in self.x.all_fx():
            for it in c["items"]:
                if it["eng"] not in known:
                    items.append({"group": c["cat"], "label": it["name"], "icon": "", "eng": it["eng"]})
        self.browser = {"chain": cid, "page": 0, "items": items, "busy": None}
        self.mode = "browse"
        self.draw_browser()

    def close_browser(self):
        self.browser = None
        self.mode = "mix"
        self.sig = None
        self._save_soon()

    def draw_browser(self):
        cv = self.canvas
        b = self.browser
        cv.delete("all")
        self.browse_hits = []
        W, H = self._geom()
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        bar_h = max(40, H // 10)
        per = 9
        pages = max(1, math.ceil(len(b["items"]) / per))
        b["page"] = max(0, min(b["page"], pages - 1))
        shown = b["items"][b["page"] * per:b["page"] * per + per]
        try:
            name = self.bridge._name(self.bridge._chain(b["chain"])) if b["chain"] is not None else \
                f"spielt auf MIDI-Kanal {int(self.settings.get('synth_midi_chan', 0)) + 1} mit"
        except Exception:
            name = ""
        cv.create_text(16, 8 + self.f_big[1], anchor="w", font=self.f_big, fill=P["gold"],
                       text="＋ Synth" if b.get("synth") else "＋ Effekt")
        nx = 16 + self._textbreite("＋ Synth" if b.get("synth") else "＋ Effekt", self.f_big) + 16
        cv.create_text(nx, 8 + self.f_big[1], anchor="w", font=self.f_mid, fill=P["champ"],
                       text=self._clip_text(name, W * 0.5 - nx, self.f_mid))
        cv.create_text(W - 16, 8 + self.f_big[1], anchor="e", font=self.f_tiny, fill=P["tx2"],
                       text="antippen = eigener Kanal mit Fader & Effekten" if b.get("synth")
                       else "antippen = sofort einsetzen · der nächste ersetzt ihn")
        y0 = 8 + self.f_big[1] * 2 + 8
        gh = (H - bar_h - 8 - y0) / 3
        gw = (W - 16) / 3
        for k, t in enumerate(shown):
            cx, cy = 8 + (k % 3) * gw, y0 + (k // 3) * gh
            busy = b["busy"] == t["eng"]
            self.rrect(cx + 4, cy + 4, cx + gw - 4, cy + gh - 4, 14, outline=P["gold"] if busy else P["line"],
                       width=2 if busy else 1, fill="#2a2014" if busy else P["card"])
            cv.create_text(cx + gw / 2, cy + gh * 0.32, text=t["group"].upper(), font=self.f_tiny, fill=P["gold"])
            cv.create_text(cx + gw / 2, cy + gh * 0.62, text=self._clip_text(t["label"], gw * 1.7, self.f_mid),
                           font=self.f_mid if t["icon"] else self.f_small, fill=P["champ"], width=gw - 18, justify="center")
            self.browse_hits.append((cx, cy, cx + gw, cy + gh, "pick", t["eng"]))
        yb = H - bar_h
        bw = max(90, W // 6)

        def btn(xx, label, art, val=None, on=True):
            self.rrect(xx, yb + 4, xx + bw, H - 4, 10, fill=P["card2"], outline="")
            cv.create_text(xx + bw / 2, (yb + H) / 2, text=label, font=self.f_mid, fill=P["champ"] if on else P["tx2"])
            if on:
                self.browse_hits.append((xx, yb + 4, xx + bw, H - 4, art, val))
        btn(4, "◀", "bpage", -1, b["page"] > 0)
        btn(8 + bw, "▶", "bpage", 1, b["page"] < pages - 1)
        cv.create_text(16 + 2 * bw, (yb + H) / 2, anchor="w", font=self.f_small, fill=P["tx2"],
                       text=f"Seite {b['page'] + 1}/{pages}" + ("  · lädt …" if b["busy"] else "  · Drehknopf blättert"))
        btn(W - bw - 4, "Zurück", "bclose")

    def browser_press(self, ev):
        b = self.browser
        if b["busy"]:
            return
        for h in self.browse_hits:
            if h[0] <= ev.x <= h[2] and h[1] <= ev.y <= h[3]:
                art, val = h[4], h[5]
                if art == "bpage":
                    b["page"] += val
                    self.draw_browser()
                elif art == "bclose":
                    self.close_browser()
                elif art == "pick":
                    self.pick_fx(val)
                return

    def pick_fx(self, eng):
        b = self.browser
        b["busy"] = eng
        self.draw_browser()
        cid = b["chain"]
        result = {}

        synth = b.get("synth")

        def run():
            try:
                if synth:
                    kanal = b.get("kanal")
                    if kanal is None:                  # spielt mit der Handpan: auf ihrem Kanal (hört sie auch, wenn
                        kanal = getattr(getattr(self.bridge, "geraete", None), "hp_kanal", None)   # die Keytar den
                    if kanal is None:                  # Eingang teilt und jede Spur nur ihren Kanal hört)
                        kanal = self.settings.get("synth_midi_chan", 0)
                    result["chain"] = self.x.create_synth(eng, int(kanal), b.get("titel"))
                else:
                    result["fx"] = self.x.try_fx(self.bridge._chain(cid), eng)
            except Exception as e:
                result["error"] = str(e)

        def wait(t):
            if t.is_alive():
                self.canvas.after(200, lambda: wait(t))
                return
            self.browser = None
            if "chain" in result:
                self.mode = "mix"
                self.sig = None
                self.strips = self.bridge.snapshot()["strips"]
                idx = self._index_of(result["chain"])
                if idx is not None:
                    self.selected = idx
                self._flash("Synth ist da – eigener Kanal, Mute unten")
            elif "fx" in result:
                self.open_editor(cid, result["fx"])
            else:
                self.mode = "mix"
                self.sig = None
                self._flash(f"Effekt: {result.get('error')}")

        t = threading.Thread(target=run, daemon=True)
        t.start()
        self.canvas.after(200, lambda: wait(t))

    # ------------------------------------------------------------------
    # Effekt-Regler / Pegel-Seite
    # ------------------------------------------------------------------

    def open_editor(self, cid, fx):
        self.press = None
        self.fxedit = {"chain": cid, "fx": fx, "page": 0}
        self.mode = "edit"
        self.edit_tick = 0
        self.edit_drag = None
        self.draw_editor()

    def close_editor(self):
        self.fxedit = None
        self.mode = "mix"
        self.sig = None
        self._save_soon()

    def _editor_params(self):
        chain = self.bridge._chain(self.fxedit["chain"])
        if self.fxedit["fx"] == "chan":
            flat = []
            g = self.bridge._ctrl(chain, "gain")
            if g is not None:
                flat.append(g)
            flat += list(self.x._input_ctrls().values())
            return self.x, chain, None, flat
        proc = self.x.find_fx(chain, self.fxedit["fx"])
        flat = [z for _, items in self.x.params(proc) for z in items]
        return self.x, chain, proc, flat

    def draw_editor(self):
        cv = self.canvas
        try:
            x, chain, proc, flat = self._editor_params()
        except Exception:
            return self.close_editor()
        cv.delete("all")
        self.edit_hits = []
        self.ed_items = []
        W, H = self._geom()
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        pages = max(1, math.ceil(len(flat) / 4))
        pg = self.fxedit["page"] = max(0, min(self.fxedit["page"], pages - 1))
        shown = flat[pg * 4:pg * 4 + 4]
        self.edit_shown = shown
        pins = set()
        if proc is not None:
            pins = {sym for eng, sym in self.pf.pinned(chain) if eng == proc.eng_code}
        cv.create_text(16, 8 + self.f_big[1], anchor="w", font=self.f_big, fill=P["gold"],
                       text=(proc.get_name() if proc else "Gain & Eingang"))
        cv.create_text(W - 16, 8 + self.f_big[1], anchor="e", font=self.f_small, fill=P["champ"], text=self.bridge._name(chain))
        bar_h = max(40, H // 10)
        area_y0, area_y1 = 8 + self.f_big[1] * 2 + 10, H - bar_h - 8
        row = (area_y1 - area_y0) / 4
        for k, z in enumerate(shown):
            y = area_y0 + k * row
            lbl = getattr(z, "short_name", None) or getattr(z, "name", z.symbol)
            if proc is None:
                lbl = "Gain (Mischer)" if z.symbol == "gain" else f"Eingang Soundkarte: {getattr(z, 'name', z.symbol)}"
            cv.create_text(16, y + row * 0.28, anchor="w", font=self.f_mid, fill=P["champ"], text=f"{k + 1}   {lbl}")
            try:
                txt = str(z.get_value2label())
            except Exception:
                txt = str(z.value)
            star_w = 0
            if proc is not None:
                star_w = 44
                on = z.symbol in pins
                self.rrect(W - 16 - star_w + 4, y + row * 0.06, W - 16, y + row * 0.46, 8,
                           fill=P["gold"] if on else P["card2"], outline=P["line"])
                cv.create_text(W - 16 - star_w / 2 + 2, y + row * 0.26, text="★", font=self.f_mid,
                               fill=P["black"] if on else P["tx2"])
                self.edit_hits.append((W - 16 - star_w, y, W - 16, y + row * 0.5, "pin", k, None))
            vt = cv.create_text(W - 24 - star_w, y + row * 0.28, anchor="e", font=self.f_mid, fill=P["gold2"], text=txt)
            bx0, bx1, by0, by1 = 16, W - 16, y + row * 0.55, y + row * 0.85
            self.rrect(bx0, by0, bx1, by1, 6, fill=P["black"], outline=P["line"])
            try:
                frac = (float(z.value) - float(z.value_min)) / max(1e-9, float(z.value_max) - float(z.value_min))
            except Exception:
                frac = 0
            bar = cv.create_rectangle(bx0 + 2, by0 + 2, bx0 + 2 + (bx1 - bx0 - 4) * max(0, min(1, frac)), by1 - 2,
                                      fill=P["gold"], outline="")
            self.ed_items.append((z, vt, bar, (bx0, by0, bx1, by1)))
            self.edit_hits.append((bx0, by0 - 8, bx1, by1 + 8, "param", k, (bx0, bx1)))
        if not shown:
            cv.create_text(W / 2, (area_y0 + area_y1) / 2, font=self.f_mid, fill=P["tx2"], text="Keine Regler vorhanden.")
        y0 = H - bar_h
        bw = max(84, int(W / 6.5))

        def btn(xx, label, art, extra=None, on=True, fill=None, fg=None):
            self.rrect(xx, y0 + 4, xx + bw, H - 4, 10, fill=fill or P["card2"], outline="")
            cv.create_text(xx + bw / 2, (y0 + H) / 2, text=label, font=self.f_mid if len(label) < 11 else self.f_small,
                           fill=(fg or P["champ"]) if on else P["tx2"])
            if on:
                self.edit_hits.append((xx, y0 + 4, xx + bw, H - 4, art, None, extra))
        btn(4, "◀ Seite", "epage", -1, pg > 0)
        btn(8 + bw, "Seite ▶", "epage", 1, pg < pages - 1)
        # rechte Knöpfe von rechts nach links
        right = [("Fertig", "eclose", None, None)]
        if proc is None:
            right.append(("＋ Effekte", "ebrowse", P["gold"], P["black"]))
        elif x.is_trial(chain, self.fxedit["fx"]):
            right += [("✓ Behalten", "ekeep", P["emerald"], P["black"]), ("↺ Andere", "ebrowse", None, None)]
        else:
            armed = getattr(self, "fx_del_armed", 0) > time.monotonic()
            right.append(("Wirklich?" if armed else "Entfernen", "edel", P["rose"] if armed else None,
                          "#ffffff" if armed else P["rose"]))
        if proc is not None and x.fx_kind(proc) == "delay" and x._sync_target(proc):
            cur = x.state["sync"].get(str(proc.id))
            right.append((f"♩ {cur}" if cur else "♩ aus", "esync", P["gold"] if cur else None, P["black"] if cur else None))
        xx = W - 4
        for label, art, fill, fg in right:
            xx -= bw
            btn(xx, label, art, None, True, fill=fill, fg=fg)
            xx -= 6
        tx0 = 16 + 2 * bw
        if xx - tx0 > 60:
            cv.create_text(tx0, (y0 + H) / 2, anchor="w", font=self.f_small, fill=P["tx2"],
                           text=self._clip_text(f"{pg + 1}/{pages}" + ("  · ★ = auf die Live-Knöpfe" if proc is not None else ""),
                                                xx - tx0, self.f_small))
        self.ed_sig = self._editor_sig()

    def _editor_sig(self):
        try:
            x, chain, proc, flat = self._editor_params()
        except Exception:
            return None
        pins = tuple(self.pf.pinned(chain)) if proc is not None else ()
        sync = x.state["sync"].get(str(proc.id)) if proc is not None else None
        trial = x.is_trial(chain, self.fxedit["fx"]) if proc is not None else None
        return (self.fxedit["page"], tuple(id(z) for z in flat), pins, sync, trial, self._geom())

    def refresh_editor(self):
        """Nur Werte und Balken nachziehen – kein Neuzeichnen (sonst flackert das Bild)."""
        sig = self._editor_sig()
        if sig is None:
            return self.close_editor()
        if sig != getattr(self, "ed_sig", None) or not getattr(self, "ed_items", None):
            self.ed_sig = sig
            return self.draw_editor()
        cv = self.canvas
        for z, vt, bar, (bx0, by0, bx1, by1) in self.ed_items:
            try:
                txt = str(z.get_value2label())
            except Exception:
                txt = str(z.value)
            try:
                frac = (float(z.value) - float(z.value_min)) / max(1e-9, float(z.value_max) - float(z.value_min))
            except Exception:
                frac = 0
            if cv.itemcget(vt, "text") != txt:
                cv.itemconfig(vt, text=txt)
            cv.coords(bar, bx0 + 2, by0 + 2, bx0 + 2 + (bx1 - bx0 - 4) * max(0, min(1, frac)), by1 - 2)

    def editor_press(self, ev):
        for h in self.edit_hits:
            if h[0] <= ev.x <= h[2] and h[1] <= ev.y <= h[3]:
                art, extra = h[4], h[6]
                if art == "param":
                    self.edit_drag = (h[5], extra)
                    self.editor_motion(ev)
                elif art == "pin":
                    try:
                        z = self.edit_shown[h[5]]
                        on = self.pf.toggle_pin(self.bridge._chain(self.fxedit["chain"]), self.fxedit["fx"], z.symbol)
                        self._flash("★ liegt jetzt auf einem Live-Knopf" if on else "★ entfernt")
                    except Exception as e:
                        self._flash(str(e))
                    self.draw_editor()
                elif art == "epage":
                    self.fxedit["page"] += extra
                    self.draw_editor()
                elif art == "esync":
                    self.cycle_sync()
                elif art == "eclose":
                    self.close_editor()
                elif art == "ebrowse":
                    cid = self.fxedit["chain"]
                    self.fxedit = None
                    self.open_browser(cid)
                elif art == "ekeep":
                    _, chain, _, _ = self._editor_params()
                    self.x.keep_fx(chain)
                    self.draw_editor()
                elif art == "edel":
                    if getattr(self, "fx_del_armed", 0) > time.monotonic():
                        self.fx_del_armed = 0
                        try:
                            self.bridge.action(self.fxedit["chain"], "fx_remove", self.fxedit["fx"])
                            self._flash("Effekt entfernt")
                        except Exception as e:
                            self._flash(str(e))
                        self.close_editor()
                    else:
                        self.fx_del_armed = time.monotonic() + 3
                        self.draw_editor()
                        self.canvas.after(3100, lambda: self.mode == "edit" and self.draw_editor())
                return

    def editor_motion(self, ev):
        d = self.edit_drag
        if not d or d == "xy":
            return
        k, (bx0, bx1) = d
        try:
            z = self.edit_shown[k]
            frac = max(0.0, min(1.0, (ev.x - bx0) / max(1, bx1 - bx0)))
            v = float(z.value_min) + frac * (float(z.value_max) - float(z.value_min))
            if getattr(z, "is_integer", False) or getattr(z, "is_toggle", False) or getattr(z, "labels", None):
                v = int(round(v))
            z.set_value(v)
            self.x.mark_dirty()
        except Exception as e:
            log.debug(f"Regler: {e}")
        self.refresh_editor()

    def cycle_sync(self):
        from .extras import DIVISIONS
        x, chain, proc, _ = self._editor_params()
        order = [None] + list(DIVISIONS)
        cur = x.state["sync"].get(str(proc.id))
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "1/4"
        try:
            x.set_sync(chain, self.fxedit["fx"], nxt)
        except Exception as e:
            self._flash(str(e))
        self.draw_editor()
