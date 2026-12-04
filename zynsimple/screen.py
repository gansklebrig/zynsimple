# -*- coding: utf-8 -*-
"""
ZynSimple – Live-Mischer für den Zynthian-Touchscreen.

Aufbau (800 × 440):
  links   Kanalzüge (Name → Pegel-Seite, Gain/Preset, Fader, Effekte, M/S/❄)
  rechts  LIVE-Leiste: die 4 Drehknöpfe (Tiefe + ★) und Halte-Tasten (Freeze, Echo-Wurf, Panik, XY)
  unten   Seiten · Szenen 1–4 · Überblenden · Sperre · ⋯
Überlagerungen: Effekt-Regler, Effekt-Auswahl, XY-Feld, ⋯-Seite, Bühnenbild (Ruhe-Animation).
"""

import logging
import math
import json
import os
import random
import re
import threading
import time
import tkinter

from zyngui import zynthian_gui_config as cfg
from zyngui.zynthian_gui_base import zynthian_gui_base
from . import hintergrund
from .zeichen import P, KIND_COL, FLOOR, _mix  # noqa: F401  (früher hier; bleiben unter screen.* erreichbar)
# Bausteine der Oberfläche (je Zuständigkeit ein Modul, siehe AUFBAU.md):
from .ruhebild import RuhebildBaustein
from .einstellungen import EinstellungenBaustein
from .spuren import SpurenBaustein
from .effekte import EffekteBaustein
from .mehr import MehrBaustein
from .beruehrung import BeruehrungBaustein
from .mischer import MischerBaustein
from .werkzeuge import WerkzeugBaustein
from .hilfe import HilfeBaustein
from .tastenseiten import TastenSeitenBaustein
from .stick import StickBaustein
from .playlists import PlaylistBaustein
from .fokus import FokusBaustein
from .zeichen import ZeichenBaustein

log = logging.getLogger("zynsimple")


class zynsimple_screen(RuhebildBaustein, EinstellungenBaustein, SpurenBaustein, EffekteBaustein, MehrBaustein, BeruehrungBaustein, MischerBaustein, WerkzeugBaustein, HilfeBaustein, TastenSeitenBaustein, StickBaustein, PlaylistBaustein, FokusBaustein, ZeichenBaustein, zynthian_gui_base):

    buttonbar_config = []  # Oram erwartet dieses Attribut

    # Langer Druck auf diese Bedienelemente erklärt sie (kurz tippen wirkt wie gewohnt)
    EXPLAIN = {
        "mute": "M = stumm schalten. Die Spur ist nicht mehr zu hören, ihre Einstellungen bleiben.",
        "solo": "S = Solo: nur diese Spur hören (alle anderen werden still). Nochmal tippen beendet es.",
        "freeze": "❄ Freeze: der Hall wird „eingefroren“ und schwebt endlos weiter. Nochmal tippen löst ihn.",
        "preset": "‹ › blättert durch die Klänge (Presets) dieses Synths.",
        "gain": "Gain = Vorverstärkung des Eingangs. Wird der Name rot, ist es zu laut: hier runter (−).",
        "gain0": "Antippen setzt den Gain auf 0 dB zurück. Tipp: Auto-Gain auf der Spur-Seite stellt ihn selbst ein.",
        "morph": "Überblenden: wie lange (in Schlägen) der Wechsel zu einer anderen Szene dauert. „hart“ = sofort.",
    }
    DEFER = set(EXPLAIN)

    def __init__(self, bridge, settings):
        zynthian_gui_base.__init__(self)
        self.bridge = bridge
        self.settings = settings
        self.tts_title = "Mischpult"
        self.selected = 0
        self.page = 0
        self.per_page = 1
        self.strips = []
        self.data = {}
        self.sig = None
        self.items = {}
        self.live_items = []
        self.hits = []
        self.drag = None
        self.timer = None
        self.mode = "mix"          # mix | edit | browse | more | xy | idle
        self.fxedit = None
        self.browser = None
        self.press = None          # (art, cid, extra, after-id, t0) für langes Drücken
        self.edit_hits = []
        self.edit_tick = 0
        self.edit_drag = None
        self.locked = False
        self.last_input = time.monotonic()
        self.clip_t = {}
        self.pad_t = {}
        self.anim = None
        self.splash_done = not settings.get("splash", True)
        try:
            from . import imres
            self.imres_installed = imres.installed()
        except Exception:
            self.imres_installed = False
        try:
            from . import dj
            self.dj_installed = dj.eingerichtet()
        except Exception:
            self.dj_installed = False
        try:
            from . import spiel
            self.spiel_installed = spiel.eingerichtet()
            self.tekk_installed = spiel.eingerichtet("tekk")
        except Exception:
            self.spiel_installed = False
            self.tekk_installed = False
        self.help_anchors = []
        self.help_page = 0
        self.warn = None
        self.warn_items = None
        self.rec_on = False
        self.tip_items = []
        self.tuner = None
        self.autogain = None
        self.set_armed = {}
        self.set_page = "buehne"
        self.set_pick = None

        family = getattr(cfg, "font_family", None) or "Audiowide"
        h = max(320, int(self.height))
        self.f_big = (family, max(10, h // 30))
        self.f_mid = (family, max(9, h // 38))
        self.f_small = (family, max(8, h // 48))
        self.f_tiny = (family, max(7, h // 58))
        self.f_huge = (family, max(14, h // 16))

        self.canvas = tkinter.Canvas(self.main_frame, width=self.width, height=self.height,
                                     bg=P["bg"], bd=0, highlightthickness=0)
        self.canvas.grid(row=0, column=0, sticky="news")
        self.main_frame.rowconfigure(0, weight=1)
        self.main_frame.columnconfigure(0, weight=1)
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_motion)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self._hook_leds()

    # ------------------------------------------------------------------
    # Grundlagen
    # ------------------------------------------------------------------

    @property
    def pf(self):
        return self.bridge.perform

    @property
    def x(self):
        return self.bridge.extras

    def _geom(self):
        W = self.canvas.winfo_width() if self.canvas.winfo_width() > 1 else int(self.width)
        H = self.canvas.winfo_height() if self.canvas.winfo_height() > 1 else int(self.height)
        return max(200, W), max(200, H)

    def _touch(self):
        self.last_input = time.monotonic()

    def _save_soon(self):
        try:
            self.x.mark_dirty()
        except Exception:
            pass

    def _sel_strip(self):
        if 0 <= self.selected < len(self.strips):
            return self.strips[self.selected]
        return None

    def _sel_chain(self):
        s = self._sel_strip()
        if s:
            try:
                return self.bridge._chain(s["id"])
            except Exception:
                return None
        return None

    def _index_of(self, cid):
        for i, s in enumerate(self.strips):
            if s["id"] == cid:
                return i
        return None

    def _redraw(self):
        self.sig = None
        if self.mode == "geraetneu":
            self.draw_geraetneu()
        elif self.mode == "edit":
            self.draw_editor()
        elif self.mode == "browse":
            self.draw_browser()
        elif self.mode == "more":
            self.draw_more()
        elif self.mode == "xy":
            self.draw_xy()
        elif self.mode == "fxview":
            self.draw_fxview()
        elif self.mode == "track":
            self.draw_track()
        elif self.mode == "newtrack":
            self.draw_newtrack()
        elif self.mode == "settings":
            self.draw_settings()
        elif self.mode == "stick":
            self.draw_stick()
        elif self.mode == "speicher":
            self.draw_speicher()
        elif self.mode == "playlists":
            self.draw_playlists()
        elif self.mode == "lernen":
            self.draw_lernen()
        elif self.mode == "tasten":
            self.draw_tasten()
        elif self.mode == "hotkeys":
            self.draw_hotkeys()
        elif self.mode == "hklernen":
            self.draw_hklernen()
        elif self.mode in ("autogain", "tuner", "looper"):
            self.draw_tool()

    # ------------------------------------------------------------------
    # Lebenszyklus
    # ------------------------------------------------------------------

    def build_view(self):
        self.sig = None
        return True

    BACK_HALTEN_S = 3.0      # BACK so lange halten → System-Menü

    def show(self):
        super().show()
        try:
            self.zyngui._zs_modus = "simple"
        except Exception:
            pass
        # Lange Drücke selbst messen (BACK 3 s), statt dass der Zynthian nach 2 s von sich aus „lang“ meldet
        try:
            self._autolong_vorher = getattr(self.zyngui, "zynswitch_autolong_disabled", False)
            self.zyngui.zynswitch_autolong_disabled = True
        except Exception:
            pass
        try:
            self.set_title("Live-Mischer")
        except Exception:
            pass
        self._touch()
        self.sig = None
        if not self.splash_done:
            self.start_splash()
        if self.timer is None:
            self.tick()

    def hide(self):
        try:
            self.zyngui.zynswitch_autolong_disabled = getattr(self, "_autolong_vorher", False)
        except Exception:
            pass
        self._back_abbrechen()
        self._rollen_stopp()
        if self.shown:
            self._save_soon()
        if self.timer:
            try:
                self.canvas.after_cancel(self.timer)
            except Exception:
                pass
            self.timer = None
        if self.mode == "idle":
            self.mode = "mix"
        super().hide()

    def tick(self):
        self.timer = None
        if not self.shown:
            return
        delay = 80
        try:
            hintergrund.abholen()                   # Ergebnisse aus Hintergrund-Fäden (nur hier, im Tk-Faden)
        except Exception:
            pass
        try:
            if self.mode != "idle":
                self.data = self.bridge.snapshot()
                self.strips = self.data["strips"]
                if self.strips:
                    self.selected = max(0, min(self.selected, len(self.strips) - 1))
            self.edit_tick2 = getattr(self, "edit_tick2", 0) + 1
            if getattr(self, "spaet_meldung", None):       # Meldung aus einem Hintergrund-Faden (Speicher)
                m_, self.spaet_meldung = self.spaet_meldung, None
                self._flash(m_)
            g_ = getattr(self.bridge, "geraete", None)
            if g_ is not None and getattr(g_, "hinweis", None):
                txt_, g_.hinweis = g_.hinweis, None
                self._flash(txt_)
            if self.edit_tick2 % 15 == 1:
                try:
                    from . import helfer
                    r = helfer.aufnahme_laeuft(self.bridge)
                    if r != self.rec_on:
                        self.rec_on = r
                        self.sig = None
                except Exception:
                    pass
            if self.mode == "mix" and not self.settings.get("help_seen_v6") and self.splash_done \
                    and any(s_["kind"] != "main" for s_ in self.strips) and time.monotonic() - self.last_input > 1.5:
                self.open_help(willkommen=True)
            if self.mode == "mix":
                idle_s = float(self.settings.get("idle_seconds", 45) or 0)
                nacht = self._nacht_stand() is not None
                if nacht:
                    # Nacht-Analyse: beim ersten Mal sofort das Nacht-Bild (nicht erst das Mischpult zeigen), sonst nach 8 s
                    idle_s = -1 if not getattr(self, "_nacht_gezeigt", False) else 8
                else:
                    self._nacht_gezeigt = False
                if idle_s and time.monotonic() - self.last_input > idle_s and not self.drag:
                    if nacht:
                        self._nacht_gezeigt = True
                    self.start_idle()
                else:
                    sig = self._signature()
                    if sig != self.sig:
                        self.sig = sig
                        self._ton_sig = None
                        if not self._teil_neu():
                            self.draw()
                    self.update_dynamic()
                    self._ton_anzeige()
            elif self.mode == "edit":
                self.edit_tick += 1
                if self.edit_tick % 3 == 1:
                    self.refresh_editor()
            elif self.mode == "xy":
                self.edit_tick += 1
                if self.edit_tick % 4 == 1 and not self.edit_drag:
                    try:
                        self._xy_move(*self.pf.xy_pos(self.bridge._chain(self.xy_chain)))
                    except Exception:
                        pass
            elif self.mode == "fxview":
                sig = self._signature()
                if sig != getattr(self, "fx_sig", None):
                    self.fx_sig = sig
                    self.draw_fxview()
            elif self.mode in ("track", "newtrack"):
                self.edit_tick += 1
                if self.edit_tick % 6 == 1:
                    self.tick_track()
            elif self.mode == "splash":
                self.draw_splash()
                delay = 33
            elif self.mode == "settings":
                self.edit_tick += 1
                if self.edit_tick % 12 == 1:
                    self.tick_settings()
            elif self.mode == "lernen":
                self.tick_lernen()
            elif self.mode == "playlists":
                if getattr(self, "pl", {}).get("neu"):
                    self.pl["neu"] = False
                    self.draw_playlists()
            elif self.mode == "stick":
                fr = self.stick.get("frage")
                if fr and time.monotonic() > fr:        # „Wirklich löschen?“ ist abgelaufen
                    self.stick["frage"] = None
                    self.stick["neu"] = True
                if self.stick.get("neu"):
                    self.stick["neu"] = False
                    self.draw_stick()
            elif self.mode == "speicher":
                sp = getattr(self, "speicher", {})
                if sp.get("neu") or (sp.get("frage") and time.monotonic() > sp["frage"][1]):
                    sp["neu"] = False
                    if sp.get("frage") and time.monotonic() > sp["frage"][1]:
                        sp["frage"] = None
                    self.draw_speicher()
            elif self.mode == "update":
                self.draw_update()
                delay = 40
            elif self.mode in ("autogain", "tuner", "looper"):
                self.draw_tool()
                delay = 60
            elif self.mode == "idle" and self._nacht_stand() is not None:
                self.draw_nacht()               # Nacht-Analyse: Gans und Fortschritt, nur 8 Bilder pro Sekunde
                delay = 125
            elif self.mode == "idle":
                self.data = self.bridge.snapshot()
                self.strips = self.data["strips"]
                self.draw_idle()
                delay = 50
        except Exception as e:
            log.exception(f"ZynSimple Bildschirm: {e}")
        self.timer = self.canvas.after(delay, self.tick)

    # ------------------------------------------------------------------
    # Drehgeber
    # ------------------------------------------------------------------

    def zynpot_cb(self, i, dval):
        self._rollen_stopp()
        # Drücken + Drehen: das Loslassen danach darf nichts auslösen (kein Ansichtswechsel, kein Klick)
        try:
            if self.zyngui.zynpot_pr_state[i] > 0:
                self.zyngui.zynpot_pr_state[i] += 1
        except Exception:
            pass
        if self.mode == "splash":
            self.stop_splash()
            return True
        was_idle = self.mode == "idle"
        self._touch()
        if was_idle:
            self.stop_idle()
            return True
        try:
            role = list(cfg.layout["ctrl_order"]).index(i)
        except Exception:
            role = i
        if self.mode == "hklernen":
            self.hk["lerner"].regler(role + 1)
            self._hk_pruefen()
            return True
        erk = getattr(self, "_erk", None)
        if self.mode == "mix" and erk is not None and erk.gehalten:
            ev = erk.drehen(role + 1, dval)
            if any(e[0] == "drehen" for e in ev):
                self._kombi_ausgeben(ev)
                return True
            self._kombi_ausgeben([e for e in ev if e[0] != "regler"])
        if self.mode == "browse":
            if not self.browser["busy"]:
                self.browser["page"] += 1 if dval > 0 else -1
                self.draw_browser()
            return True
        if self.mode == "edit":
            try:
                x, chain, proc, _ = self._editor_params()
                if role < len(self.edit_shown):
                    x.nudge_param(proc, self.edit_shown[role], dval)
                    self.refresh_editor()
            except Exception as e:
                log.debug(f"Regler: {e}")
            return True
        if self.mode in self.FOKUS_MODES:
            self.fokus_linear(1 if dval > 0 else -1)
            return True
        if self.mode in ("xy", "fxview", "update", "help"):
            return True
        if self.locked:
            return True
        chain = self._sel_chain()
        if chain is None:
            return True
        try:
            # Die vier Knöpfe = die vier Live-Regler rechts
            self.pf.nudge_slot(chain, role, dval)
            self.update_dynamic()
        except Exception as e:
            log.warning(f"ZynSimple Drehgeber: {e}")
        return True

    def zynpot_abs(self, i, val):
        return True

    # ------------------------------------------------------------------
    # Tasten: die 20 Pads des V5 (und die klassischen 4 Tasten)
    # ------------------------------------------------------------------

    def _pad_role_roh(self, i):
        try:
            acts = cfg.custom_switch_ui_actions[i - 4]
        except Exception:
            return None
        if not acts:
            return None
        txt = " ".join(str(v) for v in acts.values() if v).upper()
        m = re.search(r"PROGRAM_CHANGE\s+(\d)", txt)
        if m:
            return f"F{m.group(1)}"
        if re.search(r"(^|\s)TEMPO(\s|$)", txt):
            return "TAP"
        for key, role in (("TOGGLE_RECORD", "REC"), ("TOGGLE_PLAY", "PLAY"), ("ARROW_UP", "UP"),
                          ("ARROW_DOWN", "DOWN"), ("ARROW_LEFT", "LEFT"), ("ARROW_RIGHT", "RIGHT")):
            if key in txt:
                return role
        if re.search(r"(^|\s)STOP(\s|$)", txt):
            return "STOP"
        if str(acts.get("S") or "").strip().upper().split(" ")[0] == "BACK":
            return "BACK"
        return None

    def _pad_role(self, i):
        """Rolle der Taste – mit eigener Tastenbelegung (Einstellungen → Bedienung → Tasten belegen)."""
        r = self._pad_role_roh(i)
        if r is None or r == "BACK":
            return r
        try:
            from . import dj
            f = dj.tasten_modul().funktion("mischer", "TEMPO" if r == "TAP" else r)
            return "TAP" if f == "TEMPO" else f
        except Exception:
            return r

    def _led(self, rolle):
        """LED der Taste, auf der die Funktion gerade liegt."""
        try:
            from . import dj
            tb = dj.tasten_modul()
            return tb.LED_NR[tb.taste("mischer", rolle)]
        except Exception:
            return self.LED_INDEX[rolle]

    # ------------------------------------------------------------------
    # Eigene Hotkeys (dj/kombis.py): 1–3 Tasten zusammen, Tasten + Drehregler – Einstellungen → Hotkeys
    # ------------------------------------------------------------------
    def _kombi_erk(self):
        e = getattr(self, "_erk", None)
        if e is None:
            from . import dj
            km = dj.kombis_modul()
            e = self._erk = km.Erkenner("mischer")
            self._erk_benutzt = set()
        return e

    def _alt_abgleichen(self, erk):
        """ALT wertet der Zynthian selbst aus – gehalten zählt, wenn sein ALT-Modus an ist."""
        try:
            alt = bool(self.zyngui.get_alt_mode())
        except Exception:
            return
        da = any(g.name == "ALT" for g in erk.gehalten)
        if alt and not da:
            erk.druck("ALT", True)
        elif not alt and da:
            erk.druck("ALT", False)

    def switch(self, i, t):
        self._rollen_stopp()                                  # loslassen oder jede andere Taste: Rollen hält an
        if self.mode == "hklernen" and i >= 4:
            return self._hk_taste(i, t)
        if i < 4 or self.mode != "mix":
            return self._switch_roh(i, t)
        try:
            from . import dj
            km = dj.kombis_modul()
            name = km.NUMMER.get(i - 3)
            erk = self._kombi_erk()
            if not name or name in km.FEST or not erk.aktiv():
                return self._switch_roh(i, t)
            self._alt_abgleichen(erk)
            ev = erk.druck(name, t == "P")
        except Exception as e:
            log.debug(f"Hotkeys: {e}")
            return self._switch_roh(i, t)
        erg = self._kombi_ausgeben(ev, eigen=(name, i, t))
        if erk.wartet():
            self.canvas.after(80, self._kombi_tick)
        return True if erg is None else erg

    def _kombi_tick(self):
        erk = getattr(self, "_erk", None)
        if erk is None or not erk.wartet():
            return
        self._kombi_ausgeben(erk.tick())
        if erk.wartet():
            self.canvas.after(80, self._kombi_tick)

    def _kombi_ausgeben(self, ereignisse, eigen=None):
        """Ereignisse des Erkenners ausführen. Gibt das Ergebnis der Originalbehandlung der eigenen Taste zurück."""
        from . import dj
        km = dj.kombis_modul()
        nummer = {v: k + 3 for k, v in km.NUMMER.items()}
        erg = None
        for e in ereignisse:
            try:
                if e[0] == "taste":
                    n, an = e[1], e[2]
                    idx = nummer.get(n)
                    if idx is None:
                        continue
                    if an:
                        r = self._switch_roh(idx, "P")
                    else:
                        tt = eigen[2] if eigen and eigen[0] == n and eigen[2] != "P" else "S"
                        if n in self._erk_benutzt:
                            self._erk_benutzt.discard(n)
                            # war Teil einer Kombination: nur „Halten“-Tasten sauber beenden, kein Antippen auslösen
                            r = self._switch_roh(idx, "L") if self._pad_role(idx) in ("REC", "PLAY") else True
                        else:
                            r = self._switch_roh(idx, tt)
                    if eigen and eigen[0] == n:
                        erg = r
                elif e[0] == "benutzt":
                    self._erk_benutzt.add(e[1])
                elif e[0] == "aktion":
                    self.kombi_aktion(e[1], e[2])
                elif e[0] == "drehen":
                    self.kombi_drehen(e[1], e[2])
            except Exception as ex:
                log.warning(f"Hotkey {e}: {ex}")
        self.sig = None
        return erg

    def kombi_aktion(self, aid, an):
        """Eine Hotkey-Aktion des Mischpults (Liste: KATALOG["mischer"] in dj/kombis.py)."""
        b = self.bridge
        chain = self._sel_chain()
        cid = chain.chain_id if chain is not None else None
        if aid == "freeze":
            if chain is not None:
                self.x.set_freeze(chain, bool(an))
            return
        if aid == "echowurf":
            if cid is not None:
                b.action(cid, "throw", bool(an))
            return
        if not an:
            return
        self._touch()
        if self.locked and aid not in ("panik", "kanal_links", "kanal_rechts") and not aid.startswith("szene"):
            self._flash("Auftritts-Modus – nur Panik, Szenen und Kanalwahl")
            return
        if aid == "panik":
            b.action(None, "panic")
            return self._flash("Panik – alles beruhigt")
        if aid == "tap":
            return self.do_tap()
        if aid == "aufnahme":
            r = b.action(None, "hf_rec") or {}
            return self._flash(r.get("text", "Aufnahme"))
        if aid == "auftritt":
            from . import auftritt, dauertest
            if dauertest.gesperrt("Auftritts-Modus per Hotkey"):
                return
            return self._flash("🎤 Auftritts-Modus an" if auftritt.setzen(not auftritt.an()) else "Auftritts-Modus aus")
        if aid in ("kanal_links", "kanal_rechts"):
            if self.strips:
                self.selected = max(0, min(len(self.strips) - 1, self.selected + (-1 if aid == "kanal_links" else 1)))
            return
        if aid.startswith("szene"):
            if aid == "szene_zurueck":
                b.action(None, "scene_undo")
                return self._flash("Szene rückgängig")
            n = int(aid[5])
            if aid.endswith("_sp"):
                b.action(None, "scene_save", n)
                return self._flash(f"Szene {n} gespeichert")
            try:
                b.action(None, "scene_load", n)
            except KeyError:
                self._flash(f"Szene {n} ist leer")
            return
        if aid == "effekte":
            return self.open_fxview()
        if aid == "apps":
            return self.open_apps()
        if aid == "menue":
            self.mode = "more"
            self.fokus_i = 0
            return self.draw_more()
        if aid == "prog_dj":
            return self._ctrl_lang()
        if aid.startswith("prog_"):
            import threading
            from . import start_spiel
            if aid == "prog_barden":
                from . import imres
                threading.Thread(target=imres.system, args=("imres",), daemon=True).start()
            else:
                start_spiel(self.zyngui, wer="tekk" if aid == "prog_tekk" else "bardhero")
            return
        if chain is None:
            return
        if aid in ("stumm", "solo"):
            b.action(cid, "mute" if aid == "stumm" else "solo", None)
        elif aid in ("preset_vor", "preset_zurueck"):
            b.action(cid, "preset_next" if aid == "preset_vor" else "preset_prev")
        elif aid.startswith("fx") and aid[2:].isdigit():
            b.action(cid, "fx", int(aid[2:]) - 1)
        elif aid == "freeze_um":
            self.x.set_freeze(chain, not self.x.is_frozen(chain))
        elif aid in ("tiefe_hoch", "tiefe_runter"):
            self.pf.nudge_slot(chain, 0, 3 if aid == "tiefe_hoch" else -3)

    def kombi_drehen(self, aid, d):
        b = self.bridge
        if self.locked:
            return
        if aid == "d_kanal":
            if self.strips:
                self.selected = max(0, min(len(self.strips) - 1, self.selected + (1 if d > 0 else -1)))
            return
        if aid == "d_tempo":
            bpm = max(40.0, min(240.0, float(self.x.tempo() or 120) + d))
            try:
                if hasattr(b.sm, "set_tempo"):
                    b.sm.set_tempo(bpm)
                else:
                    b.sm.zynseq.set_tempo(bpm)
            except Exception:
                pass
            return self._flash(f"Tempo {bpm:.0f} BPM")
        if aid == "d_summe":
            return b.nudge_level(b._chain(0), d)
        chain = self._sel_chain()
        if chain is None:
            return
        if aid == "d_laut":
            b.nudge_level(chain, d)
        elif aid == "d_tiefe":
            self.pf.nudge_slot(chain, 0, d)
        elif aid == "d_preset":
            b.action(chain.chain_id, "preset_next" if d > 0 else "preset_prev")
        self.update_dynamic()

    def _switch_roh(self, i, t):
        if self.mode == "splash":
            if t == "P":
                self.stop_splash()
            return True
        if i < 4:
            if self.mode == "idle":
                self._touch()
                self.stop_idle()
                return True
            return False
        role = self._pad_role(i)
        if role is None:
            return self._fremde_taste(i, t)
        if role == "BACK":
            # BACK: kurz = eine Ebene zurück (überall), 3 s halten = System-Menü
            if t == "P":
                self._back_abbrechen()
                self._back_timer = self.canvas.after(int(self.BACK_HALTEN_S * 1000), self._back_lang)
                return True
            war_lang = getattr(self, "_back_lang_erledigt", False)
            self._back_abbrechen()
            if war_lang:
                return True
            self._touch()
            if self.mode == "splash":
                return False
            if self.mode == "mix":
                # im Mischpult nicht ins Zynthian-Menü fallen – zeigen, wie man wechselt
                self._flash(self.ANSICHT_HINWEIS)
                return True
            self.back_action()
            return True
        if role == "STOP" and self.mode not in ("mix", "splash"):
            # Panik wirkt überall gleich – auch in Menüs, Einstellungen und Werkzeugen
            if t == "S":
                self._touch()
                try:
                    self.bridge.action(None, "panic")
                    self._flash("Panik – alles beruhigt")
                except Exception as e:
                    self._flash(f"Panik: {e}")
            return True
        if self.mode == "idle":
            if t == "P":
                self._touch()
                self.stop_idle()
            return True
        if self.mode in self.FOKUS_MODES and role in ("UP", "DOWN", "LEFT", "RIGHT"):
            if t == "P":
                self.fokus_richtung(role)
                if role in ("UP", "DOWN"):
                    self._rollen_start(i, role)          # gedrückt halten = immer schneller weiter
            return True
        if self.mode == "help" and t == "P":
            self.on_press(type("E", (), {"x": 0, "y": 0})())
            return True
        if self.mode != "mix":
            # In den Unterseiten bleiben die Pfeile normale Navigation
            if role in ("LEFT", "RIGHT") and self.mode == "browse" and t == "P":
                self.browser["page"] += -1 if role == "LEFT" else 1
                self.draw_browser()
                return True
            if role in ("UP", "DOWN") and self.mode == "browse":
                # ▲ ▼ blättern die Klang-Auswahl seitenweise · halten = immer schneller
                if t == "P" and self._rollen_schritt(role, 1):
                    self._rollen_start(i, role)
                return True
            if role in ("LEFT", "RIGHT") and self.mode == "edit" and t == "P":
                self.fxedit["page"] += -1 if role == "LEFT" else 1
                self.draw_editor()
                return True
            if role in ("TAP", "REC", "PLAY") or role.startswith("F"):
                # Nie an den Zynthian weiterreichen: der würde sonst eigene Ansichten öffnen (Tempo, Pads …)
                if t == "S":
                    self._flash("Diese Taste wirkt im Mischer · zurück: BACK")
                return True
            return False
        self._touch()
        chain = self._sel_chain()
        b = self.bridge
        try:
            alt = bool(self.zyngui.get_alt_mode())
        except Exception:
            alt = False
        if self.locked and not (role == "STOP" or role in ("LEFT", "RIGHT") or (alt and role.startswith("F"))):
            if t == "S":
                self._flash("Auftritts-Modus – nur Panik, Szenen (ALT+F) und Kanalwahl")
            return True
        try:
            if role.startswith("F"):
                n = int(role[1:])
                if alt:                                   # ALT + F1–F4 = Szenen
                    if t == "P":
                        self.pad_t[i] = time.monotonic()
                    elif t in ("B", "L"):
                        b.action(None, "scene_save", n)
                        self._flash(f"Szene {n} gespeichert")
                    elif t == "S":
                        try:
                            b.action(None, "scene_load", n)
                        except KeyError:
                            self._flash(f"Szene {n} ist leer – ALT + F{n} lang drücken speichert")
                elif chain is not None:                   # F1–F4 = Effekte 1–4 des Kanals
                    idx = n - 1
                    if idx < len(b._fx_procs(chain)):
                        if t == "S":
                            b.action(chain.chain_id, "fx", idx)
                            try:
                                fxs = b.snapshot(meters=False)
                                st_ = next(x_ for x_ in fxs["strips"] if x_["id"] == chain.chain_id)["fx"][idx]
                                self._flash(f"F{n}: {st_['name']} {'an' if st_['on'] else 'aus'}  ·  lang drücken = Regler")
                            except Exception:
                                pass
                        elif t in ("B", "L"):
                            self.open_editor(chain.chain_id, idx)
                    elif t == "S":
                        self.open_browser(chain.chain_id)
            elif role == "REC" and chain is not None:     # ❄ Freeze: tippen = an/aus, halten = solange gedrückt
                if t == "P":
                    self.pad_t[i] = (time.monotonic(), self.x.is_frozen(chain))
                    self.x.set_freeze(chain, True)
                else:
                    t0, was = self.pad_t.pop(i, (time.monotonic(), False))
                    if was or time.monotonic() - t0 > 0.35:
                        self.x.set_freeze(chain, False)
            elif role == "PLAY" and chain is not None:    # ↯ Echo-Wurf: solange gedrückt
                b.action(chain.chain_id, "throw", t == "P")
            elif role == "TAP":                           # Tap-Tempo auf der METRONOM-Taste
                if t == "P":
                    self.do_tap()
            elif role == "STOP":                          # Panik
                if t == "S":
                    b.action(None, "panic")
                    self._flash("Panik – alles beruhigt")
            elif role in ("LEFT", "RIGHT"):
                if t == "P" and self.strips:
                    self.selected = max(0, min(len(self.strips) - 1, self.selected + (-1 if role == "LEFT" else 1)))
            elif role in ("UP", "DOWN") and chain is not None:
                if t == "P":
                    self.pf.nudge_slot(chain, 0, 3 if role == "UP" else -3)   # Tiefe
        except Exception as e:
            self._flash(str(e))
        self.sig = None
        return True

    def _fremde_taste(self, i, t):
        """Tasten, die sonst die Zynthian-Oberfläche bedient (MENU, MIXER, CTRL, ZS3, PAD): in ZynSimple
        wechseln sie nicht mehr die Ansicht. MENU öffnet ⋯ – nur von dort geht es in andere Ansichten.
        ALT und die Drehknöpfe bleiben beim Zynthian."""
        try:
            acts = cfg.custom_switch_ui_actions[i - 4] or {}
        except Exception:
            return False
        txt = " ".join(str(v) for v in acts.values() if v).upper()
        if not txt or "ALT" in txt or "ZYNPOT" in txt:
            return False
        if re.search(r"CHAIN_CONTROL|CONTROL", txt):
            # CTRL wechselt nie selbst das Programm (auch nicht gehalten) – nur beim Loslassen auswerten
            if t != "S":
                return True
        if t != "S":
            return True
        self._touch()
        if re.search(r"(^|\s)MENU(\s|$)", txt):
            if self.mode == "more":
                self.mode = "mix"
                self.sig = None
            else:
                self.mode = "more"
                self.fokus_i = 0
                self.draw_more()
            return True
        if re.search(r"SCREEN_AUDIO_MIXER|MIXER", txt):
            # MIXER: zurück zum Mischer (von überall) · im Mischer: Mischer ⇄ Effekte
            if self.mode == "mix":
                self.open_fxview()
            else:
                self.mode = "mix"
                self.sig = None
            return True
        if re.search(r"CHAIN_CONTROL|CONTROL", txt):
            # CTRL: Übersicht ⇄ Apps auf/zu – gestartet wird dort erst mit Tipp oder SEL
            if self.mode == "more" and getattr(self, "mehr_apps", False):
                self.mode = "mix"
                self.sig = None
            else:
                self.open_apps()
            return True
        self._flash(self.ANSICHT_HINWEIS)
        return True

    def _ctrl_lang(self):
        if not getattr(self, "dj_installed", False):
            self._flash("DJ-Pult ist noch nicht eingerichtet · Einstellungen → DJ-Pult")
            return
        self._wechsel_schirm("♪ DJ-Pult startet …", "Mixxx im Vollbild mit dem DDJ · zurück: BACK 3 s halten → Mischpult")
        try:
            from . import start_dj
            start_dj(self.zyngui)
        except Exception as e:
            self.mode = "mix"
            self.sig = None
            self._flash(f"DJ-Pult: {e}")

    ANSICHT_HINWEIS = "CTRL = ⇄ Apps · MIXER = alle Effekte · MENU = ⋯ · Tastenbild: ⋯ → ? Hilfe"

    def cuia_v5_zynpot_switch(self, params):
        """Drehknopf drücken (V5). In ZynSimple nur Funktionen der aktuellen Seite – nie eine andere Ansicht
        (der Zynthian würde sonst z. B. bei langem Drücken das XY-Feld oder den Profi-Mischer öffnen)."""
        self._rollen_stopp()
        try:
            i, t = int(params[0]), str(params[1]).upper()
        except Exception:
            return True
        self._touch()
        if t not in ("S", "B"):
            return True                                   # lang gedrückt: bewusst nichts
        if self.mode == "splash":
            self.stop_splash()
        elif self.mode == "idle":
            self.stop_idle()
        elif self.mode in self.FOKUS_MODES:
            self.fokus_ausloesen()                        # wie SEL: das Ausgewählte antippen
        elif self.mode in ("edit", "help", "update", "browse", "xy", "fxview"):
            if i == 3:
                self.switch_select(t)
        elif self.mode == "mix":
            ch = self._sel_chain()
            if ch is not None:
                try:
                    sl = self.pf.slot_info(ch, self.pf.live_slots(ch)[i])
                    self._flash(f"Regler {i + 1}: {sl['name']} {sl.get('text', '')}".strip())
                except Exception:
                    pass
        return True

    def _back_lang(self):
        self._back_timer = None
        self._back_lang_erledigt = True
        from . import system_menue
        system_menue(self.zyngui)

    def _back_abbrechen(self):
        tm = getattr(self, "_back_timer", None)
        if tm:
            try:
                self.canvas.after_cancel(tm)
            except Exception:
                pass
        self._back_timer = None
        self._back_lang_erledigt = False

    def switch_select(self, t="S"):
        self._rollen_stopp()
        self._touch()
        if self.mode == "geraetneu":
            if t == "S":
                self.geraetneu_ja()
            return True
        if self.mode == "idle":
            self.stop_idle()
            return True
        if self.mode == "edit":
            if t == "S":
                self.fxedit["page"] += 1
                pages = max(1, math.ceil(len(self._editor_params()[3]) / 4))
                if self.fxedit["page"] >= pages:
                    self.fxedit["page"] = 0
                self.draw_editor()
            else:
                self.close_editor()
            return True
        if self.mode == "help":
            if t == "S":
                self.on_press(type("E", (), {"x": 0, "y": 0})())
            else:
                self.close_help()
            return True
        if self.mode in self.FOKUS_MODES:
            if t == "S":
                self.fokus_ausloesen()
            else:
                self.back_action()
            return True
        if self.mode == "update":
            self.on_press(type("E", (), {"x": 0, "y": 0})())
            return True
        if self.mode in ("browse", "xy"):
            self.mode = "mix"
            self.browser = None
            self.sig = None
            return True
        s = self._sel_strip()
        if not s or self.locked:
            return True
        if t == "S":
            self.bridge.action(s["id"], "mute")
        elif t == "B":
            if s["solo"] is not None:
                self.bridge.action(s["id"], "solo")
        elif t == "L":
            self._flash(self.ANSICHT_HINWEIS)
        return True

    def select(self, index=None):
        if index is not None and self.strips:
            self.selected = max(0, min(len(self.strips) - 1, int(index)))

    def arrow_left(self):
        self.selected = max(0, self.selected - 1)

    def arrow_right(self):
        self.selected = min(max(0, len(self.strips) - 1), self.selected + 1)

    def arrow_up(self, nudge=1):
        c = self._sel_chain()
        if c is not None:
            self.pf.nudge_slot(c, 0, 3)

    def arrow_down(self, nudge=-1):
        c = self._sel_chain()
        if c is not None:
            self.pf.nudge_slot(c, 0, -3)

    def back_action(self):
        self._touch()
        if self.mode == "geraetneu":
            self.mode = "mix"
            self.sig = None
        elif self.mode == "splash":
            self.stop_splash()
        elif self.mode == "idle":
            self.stop_idle()
        elif self.mode == "browse":
            self.close_browser()
        elif self.mode == "edit":
            self.close_editor()
        elif self.mode == "help":
            self.close_help()
        elif self.mode in ("autogain", "tuner", "looper"):
            self.close_tool()
        elif self.mode == "stick":
            self._stick_hoch()
        elif self.mode == "speicher":
            self.close_speicher()
        elif self.mode == "playlists":
            self.mode, self.sig = "mix", None
        elif self.mode == "lernen":
            self.lern_ab()
        elif self.mode == "hklernen":
            self._hk_ende()
            self.mode = "hotkeys"
            self.draw_hotkeys()
        elif self.mode == "hotkeys":
            self.mode = "settings"
            self.draw_settings()
        elif self.mode == "tasten":
            if self.tst.get("wahl"):
                self.tst["wahl"] = None
                self.draw_tasten()
            else:
                self.mode = "settings"
                self.draw_settings()
        elif self.mode in ("more", "xy", "fxview", "track", "newtrack", "settings"):
            self.mode = "mix"
            self.sig = None
        return True

    def toggle_midi_learn(self, *a, **k):
        pass

    def midi_learn_options(self, *a, **k):
        pass

    def midi_unlearn_action(self, *a, **k):
        pass

    # ------------------------------------------------------------------
    # LEDs der Pads (solange dieser Bildschirm offen ist)
    # ------------------------------------------------------------------

    LED_INDEX = {"F1": 4, "F2": 11, "F3": 12, "F4": 19, "REC": 8, "STOP": 9, "PLAY": 10,
                 "UP": 14, "LEFT": 16, "DOWN": 17, "RIGHT": 18}

    # Tasten im Ruhebild: ein weiches Licht wandert wie die Ente über die 20 Tasten, die Nachbarn glimmen mit
    GITTER = ((0, 1, 2, 3), (7, 6, 5, 4), (8, 9, 10, 11), (15, 14, 13, 12), (16, 17, 18, 19))   # Lage auf dem V5 → LED-Nummer

    def _ruhe_leds(self, ws, col, t, g):
        sx = 1.5 + 1.5 * math.sin(t * 0.23)                       # wandernder Lichtpunkt (Spalte 0–3, Reihe 0–4)
        sy = 2.0 + 2.0 * math.sin(t * 0.17 + 1.1)
        farben = ((210, 140, 30), (200, 90, 20), (190, 60, 70))   # Gold, Glut, Rosa – je nach Zeit sanft gemischt
        m = (math.sin(t * 0.05) + 1) / 2
        c0, c1 = farben[int(t / 40) % 3], farben[(int(t / 40) + 1) % 3]
        basis = tuple(c0[i] + (c1[i] - c0[i]) * ((t / 40) % 1) for i in range(3))
        for zi, reihe in enumerate(self.GITTER):
            for si, led in enumerate(reihe):
                if led >= ws.num_leds:
                    continue
                d2 = (si - sx) ** 2 + (zi - sy) ** 2
                f = 0.05 + 0.85 * math.exp(-d2 / 0.9) + 0.25 * g * math.exp(-d2 / 3.0) + 0.03 * m
                f = max(0.03, min(1.0, f))
                ws.wsleds[led] = col(int(basis[0] * f), int(basis[1] * f), int(basis[2] * f))

    def _hook_leds(self):
        ws = getattr(self.zyngui, "wsleds", None)
        if ws is None or getattr(ws, "_zs_leds", False) or not hasattr(ws, "update_wsleds"):
            return
        orig = ws.update_wsleds
        screen = self

        def update_wsleds(*a, **k):
            orig(*a, **k)
            try:
                if screen.shown and screen.zyngui.current_screen == "zynsimple":
                    screen.paint_leds(ws)
            except Exception as e:
                log.debug(f"LEDs: {e}")

        ws.update_wsleds = update_wsleds
        ws._zs_leds = True

    def paint_leds(self, ws):
        if not getattr(ws, "wsleds", None) or getattr(ws, "num_leds", 0) < 20:
            return
        col = lambda r, g, b: ws.create_color(r, g, b)
        if self.mode == "idle" and self._nacht_stand() is not None:
            # Nacht-Bild: ganz ruhiges, leicht waberndes Muster in den Farben des Bildes (Gold, Glut, Rubin, Samt);
            # ab und zu glimmt eine Taste etwas heller auf
            t = time.monotonic()
            farben = ((150, 100, 20), (160, 60, 0), (150, 25, 35), (100, 25, 120), (150, 100, 20), (120, 80, 30))
            funke = int(t / 2.7) % 20
            for i in range(min(20, ws.num_leds)):
                c = farben[(i * 7) % len(farben)]
                f = 0.14 + 0.09 * math.sin(t * 0.5 + i * 0.83) + 0.05 * math.sin(t * 0.21 + i * 2.1)
                if i == funke:
                    f += 0.30 * math.sin(((t % 2.7) / 2.7) * math.pi)
                f = max(0.03, min(0.6, f))
                ws.wsleds[i] = col(int(c[0] * f), int(c[1] * f), int(c[2] * f))
            return
        dim = col(28, 12, 2)
        try:
            alt = bool(self.zyngui.get_alt_mode())
        except Exception:
            alt = False
        s = self._sel_strip()
        kinds_rgb = {"reverb": (200, 120, 10), "delay": (220, 170, 10), "comp": (150, 90, 40), "eq": (170, 70, 20),
                     "other": (120, 0, 120)}
        for n in range(1, 5):
            led = self._led(f"F{n}")
            if alt:
                sc = (self.data.get("scenes") or {}).get(str(n + 0))
                if self.data.get("last_scene") == str(n):
                    ws.wsleds[led] = col(230, 150, 20)
                elif sc:
                    ws.wsleds[led] = col(110, 0, 110)
                else:
                    ws.wsleds[led] = dim
            elif s and n - 1 < len(s["fx"]):
                f = s["fx"][n - 1]
                rgb = kinds_rgb.get(f.get("kind"), (0, 160, 60))
                ws.wsleds[led] = col(*rgb) if f.get("on") else col(rgb[0] // 8, rgb[1] // 8, rgb[2] // 8)
            else:
                ws.wsleds[led] = dim
        ws.wsleds[self._led("REC")] = col(170, 150, 120) if s and s.get("freeze") else col(40, 30, 20)
        ws.wsleds[self._led("PLAY")] = col(230, 170, 20) if s and s.get("throw") else col(40, 26, 4)
        ws.wsleds[self._led("STOP")] = col(90, 0, 10)
        for k in ("UP", "DOWN", "LEFT", "RIGHT"):
            ws.wsleds[self._led(k)] = col(60, 35, 5)
        if self.mode == "idle" and self.anim:
            # Im Ruhebild wandert ein weiches Licht über die Tasten (die Nachbarn glimmen mit), heller, wenn es laut ist
            self._ruhe_leds(ws, col, time.monotonic() - self.anim.get("t0", 0), self.anim.get("glow", 0))


# Fokus-Rahmen nach jedem Zeichnen der Seiten, die sich mit den Zynthian-Tasten bedienen lassen
def _mit_fokus(name):
    orig = getattr(zynsimple_screen, name)

    def neu(self, *a, **k):
        r = orig(self, *a, **k)
        try:
            self._fokus_zeichnen()
        except Exception:
            pass
        return r
    neu.__name__ = name
    setattr(zynsimple_screen, name, neu)


for _n in ("draw_more", "draw_track", "draw_newtrack", "draw_tool", "draw_settings", "draw_stick", "draw_lernen", "draw_tasten"):
    _mit_fokus(_n)
