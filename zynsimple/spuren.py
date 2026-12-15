# -*- coding: utf-8 -*-
"""
ZynSimple – Spur-Seite und „＋ Neue Spur“

Spur-Seite (Klang, Eingang, Umbenennen, Löschen …) und das Anlegen neuer Spuren; Änderungen an den Spuren laufen
über _run_track im Hintergrund und melden sich danach im Tk-Faden.

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt SpurenBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren.
"""

import math
import threading
import time

from .zeichen import P


class SpurenBaustein:
    """Spur-Seite und „＋ Neue Spur“."""

    # ------------------------------------------------------------------
    # Spuren: Spur-Seite und „＋ Neue Spur“
    # ------------------------------------------------------------------

    def _run_track(self, fn, ok_text, then=None):
        """Spur-Aktion im Hintergrund (Zynthian braucht dafür ein paar Sekunden)."""
        if getattr(self, "track_busy", None):
            return
        self.track_busy = ok_text
        res = {}

        def run():
            try:
                res["r"] = fn()
            except Exception as e:
                res["e"] = str(e)

        def wait(t):
            if t.is_alive():
                self.canvas.after(150, lambda: wait(t))
                return
            self.track_busy = None
            if "e" in res:
                self._flash(f"Ging nicht: {res['e']}")
            else:
                self._flash(ok_text)
            try:
                self.data = self.bridge.snapshot()
                self.strips = self.data["strips"]
            except Exception:
                pass
            r = res.get("r")
            new = r.get("chain") if isinstance(r, dict) else None
            if new is not None:
                idx = self._index_of(new)
                if idx is not None:
                    self.selected = idx
            if then:
                then(res)
            self.sig = None
            self._redraw()

        t = threading.Thread(target=run, daemon=True)
        t.start()
        self.canvas.after(150, lambda: wait(t))
        self._redraw()

    def open_track(self, cid):
        idx = self._index_of(cid)
        if idx is not None:
            self.selected = idx
        self.mode = "track"
        self.trk = {"chain": cid, "armed": 0}
        self.edit_tick = 0
        self.draw_track()

    def open_newtrack(self):
        self.mode = "newtrack"
        try:
            tp = self.bridge.action(None, "track_templates")
        except Exception as e:
            self._flash(str(e))
            self.mode = "mix"
            return
        self.ntrk = {"tpl": tp, "inputs": [tp.get("free", 1)]}
        self.draw_newtrack()

    def tick_track(self):
        # Spur weg (z. B. vom Handy gelöscht)? Dann zurück zum Mischer.
        if self.mode == "track":
            try:
                self.bridge._chain(self.trk["chain"])
            except Exception:
                if not getattr(self, "track_busy", None):
                    self.mode = "mix"
                    self.sig = None
                return
            sig = repr(self.bridge.tracks.info(self.trk["chain"]))
            if sig != getattr(self, "trk_sig", None):
                self.draw_track()

    def draw_track(self):
        cv = self.canvas
        try:
            info = self.bridge.tracks.info(self.trk["chain"])
        except Exception:
            self.mode = "mix"
            self.sig = None
            return
        self.trk_sig = repr(info)
        cv.delete("all")
        self.trk_hits = []
        W, H = self._geom()
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        busy = getattr(self, "track_busy", None)
        kind = {"audio": "Audio-Eingang", "synth": "Synth", "bus": "Bus", "main": "Summe"}.get(info["kind"], "Spur")
        # Kopf: Name groß, antippen = umbenennen
        cv.create_text(18, 30, anchor="w", text=self._clip_text(info["name"], W * 0.62, self.f_huge),
                       font=self.f_huge, fill=P["gold"])
        cv.create_text(20, 62, anchor="w", text=kind.upper() + ("   · " + ", ".join(info["fx"]) if info["fx"] else ""),
                       font=self.f_tiny, fill=P["tx2"])
        if info["kind"] != "main":
            self._tbtn(W - 190, 10, W - 12, 58, "✎ Umbenennen", "rename", font=self.f_small)
            self.trk_hits.append((0, 0, W - 200, 60, "rename", None))
        y = 82
        # Eingänge oder MIDI-Kanal
        if info.get("inputs") is not None:
            cv.create_text(18, y + 22, anchor="w", text="EINGANG", font=self.f_tiny, fill=P["gold"])
            n = max(2, info["n_inputs"])
            cw = min(76, (W - 130 - 8 * n) / n)
            gs_ = getattr(self.bridge, "gesang", None) if info["name"] == "Stimme" else None
            for k in range(1, n + 1):
                on = k == gs_.eingang_nr() if gs_ is not None else k in info["inputs"]
                x0 = 110 + (k - 1) * (cw + 8)
                self._tbtn(x0, y, x0 + cw, y + 46, str(k), "inp", k, fill=P["gold"] if on else P["bg"],
                           fg=P["black"] if on else P["champ"], outline=None if on else P["line"])
            if gs_ is not None:                                         # Stimme: das Mikro geht über den Gesangskern
                cv.create_text(W - 18, y + 23, anchor="e", text="🎤 Mikro über den Gesang (Effekte)", font=self.f_tiny,
                               fill=P["gold2"])
            elif not info["inputs"] and info["name"] == "Klangteppich":    # der Klangkern spielt direkt hinein
                cv.create_text(W - 18, y + 23, anchor="e", text="Klangteppich spielt direkt hinein", font=self.f_tiny,
                               fill=P["gold2"])
            elif not info["inputs"]:
                cv.create_text(W - 18, y + 23, anchor="e", text="kein Eingang – stumm", font=self.f_tiny, fill=P["rose"])
            else:
                dup = [f"{i} auch bei „{', '.join(info['used'][str(i)])}“" for i in info["inputs"] if str(i) in info.get("used", {})]
                if dup:
                    cv.create_text(W - 18, y + 23, anchor="e", font=self.f_tiny, fill=P["gold2"], width=W * 0.42,
                                   text=self._clip_text("Eingang " + "; ".join(dup), W * 0.8, self.f_tiny))
            y += 62
        elif info.get("midi_chan") is not None or info.get("midi_all"):
            cv.create_text(18, y + 22, anchor="w", text="MIDI-KANAL", font=self.f_tiny, fill=P["gold"])
            mc = info.get("midi_chan")
            self._tbtn(130, y, 190, y + 46, "‹", "midi", -1, font=self.f_big)
            cv.create_text(240, y + 23, text="alle" if mc is None else str(mc + 1), font=self.f_big, fill=P["champ"])
            self._tbtn(290, y, 350, y + 46, "›", "midi", 1, font=self.f_big)
            cv.create_text(370, y + 23, anchor="w", text="Keyboard auf denselben Kanal stellen", font=self.f_tiny,
                           fill=P["tx2"])
            y += 62
        # Kacheln
        bar_h = max(40, H // 10)
        gy0, gy1 = y, H - bar_h - 10
        gh = (gy1 - gy0) / 2
        gw = (W - 24) / 5
        main = info["kind"] == "main"
        armed = self.trk.get("armed", 0) > time.monotonic()
        try:
            from . import helfer
            has_loop = helfer.looper_proc(self.bridge, self.bridge._chain(self.trk["chain"])) is not None
        except Exception:
            has_loop = False
        has_gain = any(s_["id"] == self.trk["chain"] and s_.get("gain") is not None for s_ in self.strips)
        tiles = [
            ("⟳ Looper", "looper", None, "Aufnehmen · Darüber", True) if has_loop else
            ("Auto-Gain", "autogain", None, "10 s spielen → Pegel passt", has_gain and not main),
            ("Stimmgerät", "tuner", None, "für diesen Eingang", bool(info.get("inputs"))),
            ("◀ nach links", "move", -1, "Reihenfolge", info["left"] and not main),
            ("nach rechts ▶", "move", 1, "Reihenfolge", info["right"] and not main),
            ("⧉ Verdoppeln", "dup", None, "gleiche Effekte", info["can_dup"] and not main),
            ("Gain & Pegel", "gain", None, "Übersteuern? hier", True),
            ("＋ Effekt", "addfx", None, "Hall, Echo, …", not main),
            ("Effekte", "fxlist", None, f"{len(info['fx'])} in dieser Spur", bool(info["fx"])),
            ("Zynthian-Optionen", "options", None, "alles Weitere", True),
            ("Wirklich löschen?" if armed else "Spur löschen", "delete", None,
             "nochmal tippen" if armed else ("20 s rückgängig" if info.get("can_undo") else "endgültig!"), info["can_delete"]),
        ]
        for k, (label, art, extra, sub, on) in enumerate(tiles):
            x0, y0 = 12 + (k % 5) * gw, gy0 + (k // 5) * gh
            dele = art == "delete"
            self._tbtn(x0 + 4, y0 + 4, x0 + gw - 4, y0 + gh - 4, label, art, extra, sub=sub, on=on and not busy,
                       fill=(P["rose"] if armed else P["bg"]) if dele and on else None,
                       fg=("#ffffff" if armed else P["rose"]) if dele else None,
                       outline=P["rose"] if dele and on else None, font=self.f_small)
        # Leiste
        yb = H - bar_h
        cv.create_line(8, yb + 1, W - 8, yb + 1, fill=P["gold_dim"])
        if busy:
            cv.create_text(16, (yb + H) / 2, anchor="w", text=busy.replace("ist da", "…") + " – bitte warten",
                           font=self.f_small, fill=P["gold2"])
        self._tbtn(W - 170, yb + 4, W - 6, H - 4, "Fertig", "close", fill=P["gold"], fg=P["black"])

    def draw_newtrack(self):
        cv = self.canvas
        cv.delete("all")
        self.trk_hits = []
        W, H = self._geom()
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        tp = self.ntrk["tpl"]
        busy = getattr(self, "track_busy", None)
        cv.create_text(18, 30, anchor="w", text="＋ Neue Spur", font=self.f_huge, fill=P["gold"])
        cv.create_text(W - 18, 30, anchor="e", text="eigener Fader, Mute und Effekte", font=self.f_tiny, fill=P["tx2"])
        y = 66
        cv.create_text(18, y + 22, anchor="w", text="EINGANG", font=self.f_tiny, fill=P["gold"])
        n = max(2, tp.get("n_inputs", 2))
        cw = min(76, (W - 130 - 8 * n) / n)
        for k in range(1, n + 1):
            on = k in self.ntrk["inputs"]
            x0 = 110 + (k - 1) * (cw + 8)
            self._tbtn(x0, y, x0 + cw, y + 46, str(k), "ninp", k, fill=P["gold"] if on else P["bg"],
                       fg=P["black"] if on else P["champ"], outline=None if on else P["line"])
        used = tp.get("used") or {}
        dup = [f"{i} hört schon „{', '.join(used[str(i)])}“" for i in self.ntrk["inputs"] if str(i) in used]
        cv.create_text(W - 18, y + 23, anchor="e", font=self.f_tiny, width=W * 0.42,
                       fill=P["gold2"] if dup else P["tx2"],
                       text=self._clip_text("Eingang " + "; ".join(dup), W * 0.8, self.f_tiny) if dup
                       else "Stereo: zwei Eingänge wählen")
        bar_h = max(40, H // 10)
        gy0, gy1 = y + 62, H - bar_h - 10
        items = tp.get("templates", [])
        cols = 3 if len(items) > 4 else len(items) or 1
        rows = math.ceil(len(items) / cols) or 1
        gw, gh = (W - 24) / cols, (gy1 - gy0) / rows
        for k, t in enumerate(items):
            x0, y0 = 12 + (k % cols) * gw, gy0 + (k // cols) * gh
            sub = t["sub"]
            if t.get("plugins"):
                sub += "\n" + " · ".join(t["plugins"])
            hot = busy and busy.startswith(t["title"])
            self._tbtn(x0 + 4, y0 + 4, x0 + gw - 4, y0 + gh - 4, t["title"], "tpl", t["key"], sub=sub,
                       fill="#2a2014" if hot else None, outline=P["gold"] if hot or t["key"] == "audio" else None,
                       on=not busy, font=self.f_mid)
        yb = H - bar_h
        cv.create_line(8, yb + 1, W - 8, yb + 1, fill=P["gold_dim"])
        if busy:
            cv.create_text(16, (yb + H) / 2, anchor="w", text=busy.replace("ist da", "wird angelegt …"),
                           font=self.f_small, fill=P["gold2"])
        else:
            cv.create_text(16, (yb + H) / 2, anchor="w", text="Kachel antippen = Spur ist sofort da",
                           font=self.f_tiny, fill=P["tx2"])
        self._tbtn(W - 170, yb + 4, W - 6, H - 4, "Zurück", "close")

    def track_press(self, ev):
        h = None
        for hh in reversed(getattr(self, "trk_hits", [])):
            if hh[0] <= ev.x <= hh[2] and hh[1] <= ev.y <= hh[3]:
                h = hh
                break
        if not h:
            return
        art, extra = h[4], h[5]
        b = self.bridge
        if art == "close":
            self.mode = "mix"
            self.sig = None
            return
        if self.mode == "newtrack":
            if art == "ninp":
                cur = self.ntrk["inputs"]
                if extra in cur:
                    if len(cur) > 1:
                        cur.remove(extra)
                else:
                    cur.append(extra)
                    if len(cur) > 2:
                        cur.pop(0)
                cur.sort()
                self.draw_newtrack()
            elif art == "tpl":
                if extra == "synth":
                    self.open_synth_browser()
                    return
                if extra == "keytar":
                    self.open_lernen()
                    return
                if extra == "beatstep":
                    from . import settings as st
                    st.save(self.settings, {"bsp_an": True})
                    try:
                        self.bridge.geraete.start()
                    except Exception:
                        pass
                    drums = bool(self.settings.get("bsp_drums"))

                    def fertig(res):
                        if "e" not in res:
                            self.mode = "mix"
                            self.sig = None
                    self._run_track(lambda: {"chain": self.x.create_beatstep(drums)},
                                    "BeatStep Pro ist da: Bass auf Kanal 1, Melodie auf Kanal 2" +
                                    (", Drums auf Kanal 10" if drums else ""), fertig)
                    return
                title = next((t["title"] for t in self.ntrk["tpl"]["templates"] if t["key"] == extra), "Spur")
                ins = list(self.ntrk["inputs"])

                def done(res):
                    if "e" not in res:
                        self.mode = "mix"
                        self.sig = None
                self._run_track(lambda: b.action(None, "track_add", {"template": extra, "inputs": ins}),
                                f"{title} ist da", done)
            return
        cid = self.trk["chain"]
        try:
            if art in ("autogain", "tuner", "looper"):
                self.open_tool(art, cid)
                return
            gs_ = getattr(b, "gesang", None)
            if art == "inp" and gs_ is not None and (b.tracks.info(cid) or {}).get("name") == "Stimme":
                gs_.st["eingang"] = int(extra)                         # Mikro-Eingang des Gesangs, nicht roh in die Spur
                gs_.merken()
                self._flash(f"🎤 Gesang hört jetzt auf Audio {extra}")
                self.draw_track()
            elif art == "inp":
                b.action(cid, "track_inputs", {"toggle": extra})
                self.draw_track()
            elif art == "midi":
                info = b.tracks.info(cid)
                cur = info.get("midi_chan") or 0
                b.action(cid, "track_midi", {"chan": (cur + extra) % 16})
                self.draw_track()
            elif art == "move":
                b.action(cid, "track_move", {"dir": extra})
                self.data = b.snapshot()
                self.strips = self.data["strips"]
                idx = self._index_of(cid)
                if idx is not None:
                    self.selected = idx
                self.draw_track()
            elif art == "rename":
                self._rename(cid)
            elif art == "dup":
                self._run_track(lambda: b.action(cid, "track_dup"), "Verdoppelt", lambda r: self._after_new(r))
            elif art == "gain":
                self.open_editor(cid, "chan")
            elif art == "addfx":
                self.open_browser(cid)
            elif art == "fxlist":
                self.open_fxview()
                chans = [s_ for s_ in self.strips if s_["kind"] != "main"]
                idx = next((k for k, s_ in enumerate(chans) if s_["id"] == cid), 0)
                self.fx_page = idx // 4
                self.draw_fxview()
            elif art == "options":
                self._zyn_options(cid)
            elif art == "delete":
                if self.trk.get("armed", 0) > time.monotonic():
                    self.trk["armed"] = 0

                    def gone(res):
                        if "e" not in res:
                            self.mode = "mix"
                            self.sig = None
                    self._run_track(lambda: b.action(cid, "track_remove"), "Spur gelöscht – unten zurückholen", gone)
                else:
                    self.trk["armed"] = time.monotonic() + 3
                    self.draw_track()
                    self.canvas.after(3100, lambda: self.mode == "track" and self.draw_track())
        except Exception as e:
            self._flash(str(e))

    def _after_new(self, res):
        r = res.get("r")
        if isinstance(r, dict) and r.get("chain") is not None and self.mode == "track":
            self.trk = {"chain": r["chain"], "armed": 0}

    def _rename(self, cid):
        cur = ""
        try:
            cur = self.bridge.tracks.info(cid)["title"] or self.bridge.tracks.info(cid)["name"]
        except Exception:
            pass

        def done(title):
            try:
                self.bridge.action(cid, "track_rename", {"title": title})
            except Exception as e:
                self._flash(str(e))
            self.zyngui.show_screen("zynsimple")
            self.open_track(cid)
        try:
            self.zyngui.show_keyboard(done, cur, 32)
        except TypeError:
            self.zyngui.show_keyboard(done, cur)
        except Exception as e:
            self._flash(f"Tastatur geht nicht: {e}")

    def _zyn_options(self, cid):
        try:
            self.zyngui._zs_allow_home = True
            if cid != 0:
                self.zyngui.chain_manager.set_active_chain_by_id(cid)
            self.zyngui.screens["chain_options"].setup(cid)
            self.zyngui.show_screen("chain_options")
            self.mode = "mix"
        except Exception as e:
            self._flash(f"Zynthian-Optionen: {e}")
