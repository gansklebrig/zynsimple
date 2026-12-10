# -*- coding: utf-8 -*-
"""
ZynSimple – Touch-Bedienung des Mischers

Antippen, langer Druck (Erklärung), Loslassen, Ziehen (Fader/Regler) und Tap-Tempo auf der Hauptansicht und
den Überlagerungen; verteilt die Treffer an die jeweilige Seite.

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt BeruehrungBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren.
"""

import logging
import time

from .zeichen import P

log = logging.getLogger("zynsimple")



AUFTRITT_HALTEN_S = 3.0            # Auftritts-Modus-Knopf: so lange halten zum Ein-/Ausschalten

# Beim allerersten Antippen ein Satz, was das ist (Bedien-Test 7.12.2026: Neue verstehen Klangteppich, Freeze & Co.
# nicht sofort). Danach nie wieder – gemerkt in der Einstellung „erklaert“. Lang drücken erklärt weiterhin jederzeit.
ERST_ERKLAERUNG = {
    "klang": "≈ Klangteppich: Hintergrund-Klänge, die dein Spiel tragen – die Handpan lenkt sie. Taste ZS3.",
    "begleitung": "♫ Begleitung: hört dir zu und spielt passend dazu (Teppich, Bass, Antworten in Pausen).",
    "gesang": "🎤 Gesang: Mikro mit Autotune, Harmonie und Effekten – die Tonart kommt von der Handpan.",
    "scene": "▦ Szenen: tippen = gespeicherten Stand laden · lang drücken = jetzigen Stand hier speichern.",
    "rec": "● Aufnehmen: ADMIN-Taste halten und den Finger 5 s hier lassen = Aufnahme an/aus.",
    "p_freeze": "❄ Freeze: hält den Klang der Spur fest, solange du drückst – loslassen = weiter wie vorher.",
    "p_throw": "↯ Echo-Wurf: schickt das, was gerade klingt, in ein Echo, das langsam ausklingt.",
    "xy": "XY-Feld: mit einem Finger zwei Effekte zugleich steuern (links/rechts und oben/unten).",
    "start_anschl": "⇄ Ein- & Ausgänge: welches Gerät wo angesteckt ist und wohin der Ton geht.",
}


class BeruehrungBaustein:
    """Touch-Bedienung des Mischers."""

    def _erst_erklaeren(self, art):
        """Beim ersten Antippen eines Fachbegriffs kurz erklären (einmal je Begriff, nie im Auftritts-Modus)."""
        text = ERST_ERKLAERUNG.get(art)
        if not text or not self.settings.get("erst_erklaerung", True):
            return
        schon = self.settings.get("erklaert") or []
        if art in schon:
            return
        try:
            from . import auftritt as _au
            if _au.an():
                return
        except Exception:
            pass
        neu = list(schon) + [art]
        self.settings["erklaert"] = neu
        try:
            from . import settings as st
            st.save_intern(self.settings, "erklaert", neu)
        except Exception as e:
            log.debug(f"Erklärung merken: {e}")
        try:
            self.set_title(text, timeout=6)              # länger als ein normaler Hinweis (2,5 s): ein ganzer Satz
        except Exception:
            self._flash(text)

    # ------------------------------------------------------------------
    # Touch
    # ------------------------------------------------------------------

    def _hit(self, hits, x, y):
        for h in reversed(hits):
            if h[0] <= x <= h[2] and h[1] <= y <= h[3]:
                return h
        return None

    def on_press(self, ev):
        if not getattr(self, "_fokus_tippen", False):
            self.fokus_aktiv = False
            self._rollen_stopp()
        if self.mode == "splash":
            return self.stop_splash()
        if self.mode == "geraetneu":
            return self.geraetneu_press(ev)
        if self.mode == "update":
            u = getattr(self, "upd", {})
            from . import fortschritt as fs
            if u.get("done") or u.get("error") or u.get("abbrechbar") or fs.STAND.get("fertig") \
                    or fs.STAND.get("fehler") or fs.STAND.get("hintergrund"):
                fs.ende()
                self.mode = "mix"
                self.sig = None
            return
        if self.mode == "wechsel":
            # „… startet …“ (bleibt stehen, bis das andere Programm übernimmt): ein Tipp führt zurück ins Mischpult.
            # Bis 11.56 fiel der Tipp auf die unsichtbaren Knöpfe des Mischers darunter durch (Mute, Szene, Klangteppich …).
            self._touch()
            self.mode = "mix"
            self.sig = None
            return
        was_idle = self.mode == "idle"
        self._touch()
        if was_idle:
            k = getattr(self, "_nacht_knopf", None)
            beenden = k and self._nacht_stand() is not None and k[0] <= ev.x <= k[2] and k[1] <= ev.y <= k[3]
            if beenden:
                self._nacht_beenden()
            self._nacht_knopf = None
            self.stop_idle()
            if beenden:
                self._flash("🌙 Nacht-Analyse beendet – Tempo/Tonart wieder nur, wenn nichts gespielt wird")
            return
        if self.mode == "browse":
            return self.browser_press(ev)
        if self.mode == "edit":
            return self.editor_press(ev)
        if self.mode == "more":
            return self.more_press(ev)
        if self.mode == "xy":
            return self.xy_press(ev)
        if self.mode == "fxview":
            return self.fxview_press(ev)
        if self.mode in ("track", "newtrack"):
            return self.track_press(ev)
        if self.mode == "settings":
            return self.settings_press(ev)
        if self.mode == "stick":
            return self.stick_press(ev)
        if self.mode == "speicher":
            return self.speicher_press(ev)
        if self.mode == "playlists":
            return self.playlists_press(ev)
        if self.mode == "lernen":
            return self.lern_press(ev)
        if self.mode == "wlan":
            return self.wlan_press(ev)
        if self.mode == "wlanpw":
            return self.wlanpw_press(ev)
        if self.mode == "bluetooth":
            return self.bluetooth_press(ev)
        if self.mode == "anschluesse":
            return self.anschluesse_press(ev)
        if self.mode == "tasten":
            return self.tasten_press(ev)
        if self.mode in ("hotkeys", "hklernen"):
            return self.hotkeys_press(ev)
        if self.mode == "help":
            if self.help_page == 0 and getattr(self, "help_welcome", False):
                self.help_welcome = False             # Willkommen → Erklärungen zu jedem Element
                self.sig = None
                self.draw()
            elif self.help_page == 0:
                self.help_page = 1
                self.draw_help()
            else:
                self.close_help()
            return
        if self.mode in ("autogain", "tuner", "looper"):
            return self.tool_press(ev)
        if self.mode == "klang":
            return self.klang_press(ev)
        if self.mode == "begleitung":
            return self.begleitung_press(ev)
        if self.mode == "gesang":
            return self.gesang_press(ev)
        if self.mode == "midiweg":
            return self.midiweg_press(ev)
        if self.mode == "buehnencheck":
            return self.buehnencheck_press(ev)
        if self.mode == "probe":
            return self.probe_press(ev)
        h = self._hit(self.hits, ev.x, ev.y)
        if not h:
            return
        art, cid, extra = h[4], h[5], h[6]
        if self.locked and art not in ("lock", "select", "fader", "scene", "szene_undo", "panic", "mute", "help", "rec",
                                                 "start_seite", "start_spur", "start_spuren"):
            self._flash("🔒 Auftritts-Modus mit Schutz: nur Fader, Mute, Szenen und Panik – „🔒“ 3 s halten = aus")
            return
        self._erst_erklaeren(art)
        if art == "leiste":
            return self.leiste_tippen(extra)
        if art in self.DEFER:
            # kurz tippen = wie immer (beim Loslassen) · lang drücken = Erklärung
            aid = self.canvas.after(650, lambda: self._long_press())
            self.press = [art, cid, extra, aid, time.monotonic(), False, (ev.x, ev.y)]
            if cid is not None:
                idx = self._index_of(cid)
                if idx is not None and idx != self.selected:
                    self.selected = idx
            return
        if cid is not None and art != "panic":
            idx = self._index_of(cid)
            if idx is not None and idx != self.selected:
                self.selected = idx
                self.sig = None
        b = self.bridge
        try:
            if art == "fader":
                self.drag = ["fader", cid, extra[0], extra[1], None]
                self._drag_to(ev.x, ev.y)
            elif art == "slot":
                self.drag = ["slot", cid, extra[1], extra[2], extra[0]]
                self._drag_to(ev.x, ev.y)
            elif art in ("mute", "solo"):
                b.action(cid, art)
            elif art == "preset":
                b.action(cid, "preset_next" if extra > 0 else "preset_prev")
            elif art in ("fx", "scene", "lock", "p_freeze", "start_anschl"):
                # kurz/lang unterscheiden
                delay = {"fx": 550, "scene": 800, "lock": int(AUFTRITT_HALTEN_S * 1000), "p_freeze": 350,
                         "start_anschl": 600}[art]
                aid = self.canvas.after(delay, lambda: self._long_press())
                self.press = [art, cid, extra, aid, time.monotonic(), False]
                if art == "lock":                      # Auftritts-Modus nur nach 3 s Halten – sonst aus Versehen an/aus
                    self._lock_anzeige(0)
                if art == "p_freeze":
                    chain = b._chain(cid)
                    self.press.append(self.x.is_frozen(chain))
                    self.x.set_freeze(chain, True)
                return
            elif art == "p_throw":
                b.action(cid, "throw", True)
                self.press = ["p_throw", cid, None, None, time.monotonic(), False]
                return
            elif art == "freeze":
                b.action(cid, "freeze")
            elif art == "gain":
                b.action(cid, "gain", {"step": extra})
            elif art == "gain0":
                b.action(cid, "gain", 0)
            elif art == "chanedit":
                self.open_track(cid)
                return
            elif art == "newtrack":
                self.open_newtrack()
                return
            elif art == "undo":
                self._run_track(lambda: b.action(None, "track_undo"), "Spur ist zurück")
                return
            elif art == "szene_undo":
                try:
                    n = b.action(None, "scene_undo")["n"]
                    self._flash(f"Szene {n} wie vorher")
                except Exception as e:
                    self._flash(str(e).strip("'\""))
                self.sig = None
                return
            elif art == "browse":
                self.open_browser(cid)
                return
            elif art == "page":
                self.selected = max(0, min(len(self.strips) - 1, (self.page + extra) * self.per_page))
            elif art == "morph":
                order = [0, 2, 4, 8, 16]
                cur = int(self.data.get("morph_beats", 4) or 0)
                b.action(None, "morph_beats", order[(order.index(cur) + 1) % len(order)] if cur in order else 4)
            elif art == "more":
                self.open_more()
                return
            elif art == "xy":
                self.open_xy(cid)
                return
            elif art == "panic":
                b.action(None, "panic")
                self._flash("Panik – alles beruhigt")
            elif art == "sysinfo":
                v = self.data.get("sys") or {}
                self._flash(f"DSP {v.get('dsp', '?')} % (Audio-Last) · CPU {v.get('cpu', '?')} % · "
                            f"{v.get('temp', '?')} °C" + (" · Aussetzer!" if v.get("xrun") else ""))
                return
            elif art == "tap":
                self.do_tap()
                return
            elif art == "fxview":
                self.open_fxview()
                return
            elif art == "apps":
                self.open_apps()
                return
            elif art == "klang":
                self.open_klang()
                return
            elif art == "begleitung":
                self.open_begleitung()
                return
            elif art == "gesang":
                self.open_gesang()
                return
            elif art == "start_spur":                      # Startseite: Name antippen = alle Spuren, diese gewählt
                self.mix_ansicht_setzen("spuren")
                return
            elif art == "start_spuren":
                self.mix_ansicht_setzen("spuren")
                return
            elif art == "start_seite":
                self._start_seite = getattr(self, "_start_seite", 0) + extra
                spuren = [s_ for s_ in self.strips if s_["kind"] != "main"]
                if spuren:
                    k = max(0, min(len(spuren) - 1, self._start_seite * 4))
                    self.selected = self.strips.index(spuren[k])
            elif art == "help":
                self.open_help()
                return
            elif art == "rec":
                # ● REC: Finger 5 s drauf lassen = Aufnahme an/aus (ein versehentliches Antippen nimmt nie auf)
                self.rec_halten_start("touch")
                self.press = ["rec", None, None, None, time.monotonic(), False]
                return
            elif art == "empty_tpl":
                if extra == "synth":
                    self.open_synth_browser()
                    return
                tp = b.action(None, "track_templates")
                ins = [tp.get("free", 1)]
                title = {"handpan": "Handpan", "vocal": "Gesang", "instrument": "Instrument", "looper": "Looper",
                         "audio": "Eingang"}.get(extra, "Spur")

                def fertig(res, t=title):
                    self.mode = "mix"
                    self.sig = None
                    if "e" not in res and not self.settings.get("help_seen_v6"):
                        self.canvas.after(600, lambda: self.open_help(willkommen=True))
                self.mode = "newtrack"
                self.ntrk = {"tpl": tp, "inputs": ins}
                self._run_track(lambda: b.action(None, "track_add", {"template": extra, "inputs": ins}),
                                f"{title} ist da", fertig)
                self.draw_newtrack()
                return
        except Exception as e:
            log.warning(f"ZynSimple Touch: {e}")
            self._flash(str(e))
        self.sig = None

    def _long_press(self):
        if not self.press:
            return
        art, cid, extra = self.press[0], self.press[1], self.press[2]
        self.press[5] = True
        try:
            if art in self.EXPLAIN:
                xy = self.press[6] if len(self.press) > 6 else (200, 200)
                self._show_tip(xy[0], xy[1], self.EXPLAIN[art])
                return
            if art in ("fx", "vfx"):
                self.press = None
                self.open_editor(cid, extra)
            elif art == "scene":
                self.press = None
                self.bridge.action(None, "scene_save", extra)
                self._flash(f"Szene {extra} gespeichert")
            elif art == "start_anschl":                # Startseite: erst gehalten öffnen
                self.press = None
                self.open_anschluesse()
                return
            elif art == "lock":                        # 3 s gehalten = Auftritts-Modus an bzw. aus
                self.press = None
                self._lock_anzeige_stopp()
                from . import auftritt as _au, dauertest
                if _au.an():
                    _au.setzen(False)
                    self._au_zeit = -9.0
                    self._auftritt_sig()
                    self._flash("Auftritts-Modus aus – Updates wieder möglich, alles bedienbar")
                elif not dauertest.gesperrt("Auftritts-Modus"):
                    _au.setzen(True)
                    self._au_zeit = -9.0
                    self._auftritt_sig()
                    self._flash("🔒 Auftritts-Modus an: keine Updates, nichts im Hintergrund" +
                                (" · Mischpult geschützt (nur Fader, Mute, Szenen, Panik)" if self.locked else "") +
                                " · 3 s halten = aus")
        except Exception as e:
            self._flash(str(e))
        self.sig = None

    def _lock_anzeige(self, s):
        """Während des Haltens: Restzeit zeigen (jede Sekunde)."""
        from . import auftritt as _au
        rest = AUFTRITT_HALTEN_S - s
        if rest <= 0 or not self.press or self.press[0] != "lock":
            return
        self._flash(f"🔒 weiter halten → Auftritts-Modus {'aus' if _au.an() else 'an'} ({rest:.0f} s)")
        self._lock_takt = self.canvas.after(1000, lambda: self._lock_anzeige(s + 1))

    def _lock_anzeige_stopp(self):
        t, self._lock_takt = getattr(self, "_lock_takt", None), None
        if t is not None:
            try:
                self.canvas.after_cancel(t)
            except Exception:
                pass

    def on_release(self, ev):
        if self.mode == "klang":
            return self.klang_release(ev)
        if self.mode == "gesang":
            return self.gesang_release(ev)
        if self.mode == "midiweg":
            return self.midiweg_release(ev)          # kurz = weiter · gehalten = Auswahlblatt (schon offen)
        if self.mode == "xy":
            self.xy_release()
        if self.mode == "fxview" and self.press and self.press[0] == "vfx":
            p, self.press = self.press, None
            try:
                self.canvas.after_cancel(p[3])
            except Exception:
                pass
            if not p[5]:
                try:
                    self.bridge.action(p[1], "fx", p[2])
                except Exception as e:
                    self._flash(str(e))
            self.fx_sig = None
            return
        self.drag = None
        self.edit_drag = None
        p, self.press = self.press, None
        if not p:
            return
        art, cid, extra, aid, t0, long_done = p[:6]
        if aid:
            try:
                self.canvas.after_cancel(aid)
            except Exception:
                pass
        try:
            if art in self.DEFER:
                if not long_done:
                    self._simple_action(art, cid, extra)
            elif art == "fx" and not long_done:
                self.bridge.action(cid, "fx", extra)
            elif art == "scene" and not long_done:
                try:
                    self.bridge.action(None, "scene_load", extra)
                except KeyError:
                    self._flash(f"Szene {extra} ist leer – lang drücken speichert")
            elif art == "lock" and not long_done:      # zu kurz: nichts ändern (aus Versehen getippt)
                self._lock_anzeige_stopp()
                from . import auftritt as _au
                self._flash(("🔒 Auftritts-Modus bleibt an" if _au.an() else "Auftritts-Modus bleibt aus") +
                            f" · zum Umschalten {AUFTRITT_HALTEN_S:.0f} s gedrückt halten")
            elif art == "start_anschl" and not long_done:
                # Antippen öffnet (Bedien-Test 7.12.2026: nur gehalten war für Tipper eine Hürde) – nur im
                # Auftritts-Modus bleibt es beim Halten, damit beim Spielen nichts versehentlich aufgeht
                from . import auftritt as _au
                if _au.an():
                    self._flash("🔒 Auftritts-Modus: ⇄ Ein- & Ausgänge gedrückt halten (oder ⋯ → Ein- & Ausgänge)")
                else:
                    self.open_anschluesse()
            elif art == "rec":
                self.rec_halten_los()                      # zu kurz: Hinweis „5 s gedrückt halten“, sonst nichts
            elif art == "p_throw":
                self.bridge.action(cid, "throw", False)
            elif art == "p_freeze":
                was = p[6] if len(p) > 6 else False
                chain = self.bridge._chain(cid)
                held = time.monotonic() - t0 > 0.35
                # halten = nur solange gedrückt · kurz tippen = umschalten
                if held or was:
                    self.x.set_freeze(chain, False)
        except Exception as e:
            self._flash(str(e))
        self.sig = None

    def _simple_action(self, art, cid, extra):
        b = self.bridge
        if art in ("mute", "solo"):
            b.action(cid, art)
        elif art == "preset":
            b.action(cid, "preset_next" if extra > 0 else "preset_prev")
        elif art == "freeze":
            b.action(cid, "freeze")
        elif art == "gain":
            b.action(cid, "gain", {"step": extra})
        elif art == "gain0":
            b.action(cid, "gain", 0)
        elif art == "morph":
            order = [0, 2, 4, 8, 16]
            cur = int(self.data.get("morph_beats", 4) or 0)
            b.action(None, "morph_beats", order[(order.index(cur) + 1) % len(order)] if cur in order else 4)
        self.sig = None

    def _drag_to(self, x, y):
        d = self.drag
        if not d:
            return
        try:
            if d[0] == "fader":
                v = max(0.0, min(1.0, (d[3] - y) / max(1, (d[3] - d[2]))))
                d[4] = v
                self.bridge.action(d[1], "level", v)
            elif d[0] == "slot":
                v = max(0.0, min(1.0, (x - d[2]) / max(1, (d[3] - d[2]))))
                self.bridge.action(d[1], "slot", {"i": d[4], "frac": v})
        except Exception as e:
            log.debug(f"Ziehen: {e}")
        self.update_dynamic()

    def on_motion(self, ev):
        self._touch()
        if self.mode == "edit":
            return self.editor_motion(ev)
        if self.mode == "xy":
            return self.xy_motion(ev)
        if self.mode == "klang":
            return self.klang_motion(ev)
        if self.mode == "gesang":
            return self.gesang_motion(ev)
        if self.drag:
            self._drag_to(ev.x, ev.y)

    def do_tap(self):
        s = self._sel_strip()
        r = self.bridge.action(s["id"] if s else None, "tap") or {}
        if r.get("taps", 0) >= 2:
            self._flash(f"Tempo {r['bpm']:g} BPM – weiter tippen verfeinert")
        else:
            self._flash("Im Takt weiter tippen …")
        # sichtbares Blinken der TAP-Taste
        try:
            x, y, w, h = self.tap_btn
            fl = self.rrect(x, y, x + w, y + h, 8, fill=P["gold"], outline="")
            tx = self.canvas.create_text(x + w / 2, y + h / 2, text=f"TAP {r.get('bpm') or ''}", font=self.f_small, fill=P["black"])
            self.canvas.after(120, lambda: (self.canvas.delete(fl), self.canvas.delete(tx)))
        except Exception:
            pass
        self.sig = None
