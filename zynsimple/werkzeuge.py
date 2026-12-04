# -*- coding: utf-8 -*-
"""
ZynSimple – Werkzeuge: Auto-Gain, Stimmgerät, Looper

Die Werkzeug-Seiten einer Spur (öffnen, zeichnen, antippen); die Messungen selbst laufen in perform/extras.

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt WerkzeugBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren.
"""

import math
import time

from .zeichen import P


class WerkzeugBaustein:
    """Werkzeuge: Auto-Gain, Stimmgerät, Looper."""

    # ------------------------------------------------------------------
    # Werkzeuge: Auto-Gain, Stimmgerät, Looper
    # ------------------------------------------------------------------

    def open_tool(self, art, cid):
        self.tool = {"art": art, "chain": cid, "t0": time.monotonic(), "loop": [], "n": 0}
        self.mode = art
        try:
            if art == "autogain":
                self.bridge.action(cid, "hf_autogain", {"sek": 10})
            elif art == "tuner":
                from . import helfer
                info = self.bridge.tracks.info(cid)
                self.tool["eingang"] = (info.get("inputs") or [1])[0]
                self.tool["n_in"] = max(2, info.get("n_inputs", 2))
                self.tuner = helfer.Stimmgeraet()
                self.tuner.start(self.tool["eingang"])
            elif art == "looper":
                r = self.bridge.action(cid, "hf_looper")
                self.tool["loop"], self.tool["takt"] = r["tasten"], r.get("takt")
        except Exception as e:
            self.tool["fehler"] = str(e)
        self.draw_tool()

    def close_tool(self):
        if self.mode == "tuner" and self.tuner:
            self.tuner.stop()
            self.tuner = None
        if self.mode == "autogain":
            ag = getattr(self.bridge, "autogain", None)
            if ag and ag.lauf and ag.lauf["phase"] == "hoeren":
                ag.stop()
        cid = self.tool.get("chain")
        self.mode = "track"
        self.trk = {"chain": cid, "armed": 0}
        self.draw_track()

    def draw_tool(self):
        cv = self.canvas
        cv.delete("all")
        self.trk_hits = []
        W, H = self._geom()
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        t = self.tool
        art = t["art"]
        try:
            name = self.bridge._name(self.bridge._chain(t["chain"]))
        except Exception:
            name = ""
        titel = {"autogain": "Auto-Gain", "tuner": "Stimmgerät", "looper": "Looper"}[art]
        cv.create_text(18, 30, anchor="w", text=f"{titel}  ·  {name}", font=self.f_big, fill=P["gold"])
        self._tbtn(W - 160, 10, W - 12, 52, "Fertig", "t_close", fill=P["gold"], fg=P["black"], font=self.f_small)
        if t.get("fehler"):
            cv.create_text(W / 2, H / 2, text=t["fehler"], font=self.f_mid, fill=P["rose"], width=W - 80, justify="center")
            return
        if art == "autogain":
            info = self.bridge.action(t["chain"], "hf_autogain_info") or {}
            ph = info.get("phase")
            cx, cy = W / 2, H * 0.5
            if ph == "hoeren":
                rest = info.get("rest", 0)
                cv.create_text(cx, H * 0.22, text="Jetzt spielen – so laut wie beim Auftritt", font=self.f_mid,
                               fill=P["champ"])
                cv.create_text(cx, cy, text=f"{int(rest + 0.99)}", font=(self.f_huge[0], self.f_huge[1] * 3),
                               fill=P["gold"])
                frac = max(0.0, min(1.0, (info.get("peak", -99) + 60) / 60))
                bx0, bx1, by = W * 0.15, W * 0.85, H * 0.78
                self.rrect(bx0, by, bx1, by + 22, 8, fill=P["black"], outline=P["line"])
                col = P["emerald"] if info.get("peak", -99) < -12 else (P["gold2"] if info.get("peak", -99) < -3 else P["rose"])
                cv.create_rectangle(bx0 + 2, by + 2, bx0 + 2 + (bx1 - bx0 - 4) * frac, by + 20, fill=col, outline="")
                cv.create_text(cx, by + 40, text="lautester Schlag bisher", font=self.f_tiny, fill=P["tx2"])
            else:
                ok = ph == "fertig"
                cv.create_text(cx, cy - 30, text="✓" if ok else "!", font=(self.f_huge[0], self.f_huge[1] * 2),
                               fill=P["emerald"] if ok else P["rose"])
                cv.create_text(cx, cy + 40, text=info.get("text", ""), font=self.f_mid, fill=P["champ"], width=W - 80,
                               justify="center")
                self._tbtn(cx - 120, H - 70, cx + 120, H - 20, "Nochmal messen", "t_again", font=self.f_small)
        elif art == "tuner":
            from . import helfer
            w = self.tuner.wert if self.tuner else {}
            cx, cy = W / 2, H * 0.48
            leiter = helfer.tonleiter(self.settings.get("tonart"))
            if w.get("note") is None:
                cv.create_text(cx, cy, text="Spiel einen einzelnen Ton …", font=self.f_mid, fill=P["tx2"])
            else:
                cent = w.get("cent", 0)
                gut = abs(cent) <= 5
                col = P["emerald"] if gut else (P["gold"] if abs(cent) <= 20 else P["rose"])
                cv.create_text(cx, cy - 40, text=f"{helfer.NOTEN[w['note']]}{w.get('oktave', '')}",
                               font=(self.f_huge[0], self.f_huge[1] * 3), fill=col)
                # Nadel
                bx0, bx1, by = W * 0.12, W * 0.88, cy + 50
                cv.create_line(bx0, by, bx1, by, fill=P["line"], width=3)
                for c in (-50, -25, 0, 25, 50):
                    xx = cx + (bx1 - bx0) / 2 * c / 50
                    cv.create_line(xx, by - 10, xx, by + 10, fill=P["gold_dim"] if c else P["gold"], width=2)
                xx = cx + (bx1 - bx0) / 2 * max(-50, min(50, cent)) / 50
                cv.create_oval(xx - 12, by - 12, xx + 12, by + 12, fill=col, outline="")
                cv.create_text(cx, by + 34, font=self.f_small, fill=P["champ"],
                               text=f"{'+' if cent > 0 else ''}{cent} Cent  ·  {w.get('hz')} Hz" +
                                    ("   ✓ sauber" if gut else ("   zu hoch" if cent > 0 else "   zu tief")))
                if leiter is not None:
                    drin = w["note"] in leiter
                    cv.create_text(cx, by + 62, font=self.f_tiny, fill=P["gold"] if drin else P["rose"],
                                   text=("gehört zu " if drin else "nicht in ") + helfer.tonart_name(self.settings.get("tonart")))
            # Eingang wählen
            cv.create_text(18, H - 36, anchor="w", text="EINGANG", font=self.f_tiny, fill=P["gold"])
            for k in range(1, t.get("n_in", 2) + 1):
                on = k == t.get("eingang")
                x0 = 100 + (k - 1) * 64
                self._tbtn(x0, H - 58, x0 + 56, H - 14, str(k), "t_in", k, fill=P["gold"] if on else P["bg"],
                           fg=P["black"] if on else P["champ"], font=self.f_small)
            if leiter is None:
                cv.create_text(W - 18, H - 36, anchor="e", font=self.f_tiny, fill=P["tx2"],
                               text="Tipp: Tonart in den Einstellungen setzen")
        elif art == "looper":
            t["n"] += 1
            if t["n"] % 8 == 1:
                try:
                    r = self.bridge.action(t["chain"], "hf_looper")
                    t["loop"], t["takt"] = r["tasten"], r.get("takt")
                except Exception as e:
                    t["fehler"] = str(e)
            tasten = [x_ for x_ in t["loop"] if x_["key"] != "_state"]
            st_ = next((x_["label"] for x_ in t["loop"] if x_["key"] == "_state"), "")
            tk = t.get("takt") or {}
            gy0 = 96
            if tk.get("kann_takt"):
                from . import helfer
                # Länge: frei oder im Takt (1/2/4 Takte) · Loops: wählen, ＋ = weiterer Loop
                yy0, yy1 = 62, 104
                cv.create_text(18, (yy0 + yy1) / 2, anchor="w", text="LÄNGE", font=self.f_tiny, fill=P["gold"])
                bx = 18 + int(self.f_tiny[1] * 5.5)
                cw = max(60, int(W * 0.09))
                for n_, txt in helfer.LOOP_LAENGEN:
                    on = tk.get("takte") == n_
                    self._tbtn(bx, yy0, bx + cw, yy1, txt, "t_takt", n_, fill=P["gold"] if on else None,
                               fg=P["black"] if on else P["champ"], font=self.f_tiny)
                    bx += cw + 6
                bx += 18
                cv.create_text(bx, (yy0 + yy1) / 2, anchor="w", text="LOOP", font=self.f_tiny, fill=P["gold"])
                bx += int(self.f_tiny[1] * 4.5)
                lw = max(44, int(W * 0.055))
                for k_ in range(1, tk.get("loops", 1) + 1):
                    on = tk.get("gewaehlt") == k_
                    self._tbtn(bx, yy0, bx + lw, yy1, str(k_), "t_wahl", k_, fill=P["emerald"] if on else None,
                               fg=P["black"] if on else P["champ"], font=self.f_small)
                    bx += lw + 6
                if tk.get("loops", 1) < min(4, tk.get("max_loops", 1)) and bx + lw < W - 10:
                    self._tbtn(bx, yy0, bx + lw, yy1, "＋", "t_loops", tk.get("loops", 1) + 1, font=self.f_small)
                info = ("im Takt: Aufnahme startet und endet auf der Eins · Tempo vom Zynthian" if tk.get("takte")
                        else "frei: Aufnahme so lang, wie du drückst")
                cv.create_text(W / 2, yy1 + 14, text=info + (f"  ·  {st_}" if st_ else ""), font=self.f_tiny, fill=P["tx2"])
                gy0 = yy1 + 30
            elif st_:
                cv.create_text(W / 2, 74, text=f"Zustand: {st_}", font=self.f_small, fill=P["tx2"])
            cols = 3
            rows = max(1, math.ceil(len(tasten) / cols))
            gy1 = H - 20
            gw, gh = (W - 24) / cols, (gy1 - gy0) / rows
            for k, b_ in enumerate(tasten):
                x0, y0 = 12 + (k % cols) * gw, gy0 + (k // cols) * gh
                on = b_.get("on")
                rot = b_["key"] == "record"
                self._tbtn(x0 + 5, y0 + 5, x0 + gw - 5, y0 + gh - 5, b_["label"], "t_loop", b_["key"],
                           fill=(P["rose"] if rot else P["gold"]) if on else None,
                           fg=("#ffffff" if rot else P["black"]) if on else (P["rose"] if rot else None),
                           font=self.f_big)
            if not tasten:
                cv.create_text(W / 2, H / 2, text="Dieser Looper bietet keine Tasten an", font=self.f_mid, fill=P["tx2"])

    def tool_press(self, ev):
        h = None
        for hh in reversed(getattr(self, "trk_hits", [])):
            if hh[0] <= ev.x <= hh[2] and hh[1] <= ev.y <= hh[3]:
                h = hh
                break
        if not h:
            return
        art, extra = h[4], h[5]
        try:
            if art == "t_close":
                return self.close_tool()
            if art == "t_again":
                self.bridge.action(self.tool["chain"], "hf_autogain", {"sek": 10})
            elif art == "t_in" and self.tuner:
                self.tool["eingang"] = extra
                self.tuner.start(extra)
            elif art in ("t_loop", "t_takt", "t_wahl", "t_loops"):
                wert = extra if art == "t_loop" else f"{ {'t_takt': 'takt', 't_wahl': 'wahl', 't_loops': 'loops'}[art] }:{extra}"
                r = self.bridge.action(self.tool["chain"], "hf_looper", wert)
                self.tool["loop"], self.tool["takt"] = r["tasten"], r.get("takt")
        except Exception as e:
            self._flash(str(e))
        self.draw_tool()
