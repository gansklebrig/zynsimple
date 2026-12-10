# -*- coding: utf-8 -*-
"""
ZynSimple – Zynthian-Tasten und Drehregler

Drehregler (zynpot_cb/zynpot_abs), Tasten-Kombis und Hotkeys (kombi_aktion/kombi_drehen), die rohe Tasten-
Auswertung (switch, _switch_roh: antippen = was draufsteht, halten = Ebene), CTRL → ⇄ Apps, BACK kurz/3 s, SEL,
Pfeile und die CUIA-Einsprünge der Zynthian-Oberfläche.

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt TastenEingabeBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren.
"""

import logging
import math
import re
import time

from zyngui import zynthian_gui_config as cfg

log = logging.getLogger("zynsimple")


class TastenEingabeBaustein:
    """Zynthian-Tasten und Drehregler."""

    # ------------------------------------------------------------------
    # Drehgeber
    # ------------------------------------------------------------------

    def zynpot_cb(self, i, dval):
        self._rollen_stopp()
        self.rec_halten_andere()                              # Regler während REC gehalten wird: Aufnahme-Halten bricht ab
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
        self._seite_merken()
        if self.mode in self.MENUE_MODI:
            # Menü offen: Regler 1 blättert im Menü, Regler 2–4 wirken wie auf der letzten Seite (menue_weiche.py)
            r = self._menue_regler(i, role, dval)
            if r is not None:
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
        if self.mode == "wlanpw":
            self.wlanpw_taste("dreh", 1 if dval > 0 else -1)
            return True
        if self.mode == "klang":
            return self.klang_dreh(role, dval)
        if self.mode == "begleitung":
            return self.begleitung_dreh(role, dval)
        if self.mode == "gesang":
            return self.gesang_dreh(role, dval)
        if self.mode == "midiweg" and self.midiweg_regler(role, 1 if dval > 0 else -1):
            return True                               # Regler 1 = Thru-Kanal rein · 2 = Streichfett-Kanal raus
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

    def _ist_admin(self, i):
        """Ist Taste i die Taste oben links (Aufdruck „OPT / ADMIN“, Funktion MENU)?"""
        try:
            from . import dj
            return dj.kombis_modul().NUMMER.get(i - 3) == "MENU"
        except Exception:
            return False

    def switch(self, i, t):
        self._rollen_stopp()                                  # loslassen oder jede andere Taste: Rollen hält an
        if i >= 4 and self._ist_admin(i):                     # ADMIN + REC = Aufnahme (rec_halten.py)
            if t == "P":
                self._admin_unten, self._admin_benutzt = True, False
                self._admin_seit = self._halte_uhr()
            else:
                self._admin_unten = False
                if getattr(self, "_admin_benutzt", False):    # war Teil von ADMIN + REC: kein Menü öffnen
                    self._admin_benutzt = False
                    self.rec_halten_los()
                    return True
        if t == "P":
            self.rec_halten_andere(i)                         # andere Taste, während REC gehalten wird: abbrechen
        if self.mode == "hklernen" and i >= 4:
            return self._hk_taste(i, t)
        self._seite_merken()
        if i >= 4 and self.mode in self.MENUE_MODI:
            # Menü offen: nur Pfeile, SEL, BACK, MENU gehören dem Menü – alles andere wirkt wie auf der letzten Seite
            if not (self.mode == "more" and getattr(self, "mehr_apps", False) and self._weiche_name(i) == "CTRL"):
                r = self._menue_taste(i, t)          # (CTRL in „⇄ Apps“: nochmal CTRL = zu, wie bisher)
                if r is not None:
                    return r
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
        if aid == "aufnahme":                                 # auch als eigener Hotkey: erst nach 5 s Halten
            if not an:
                self.rec_halten_los()
            elif self.locked:
                self._flash("🔒 Auftritts-Modus mit Schutz – nur Panik, Szenen und Kanalwahl")
            else:
                self.rec_halten_start("hotkey")
            return
        if not an:
            return
        self._touch()
        if self.locked and aid not in ("panik", "kanal_links", "kanal_rechts") and not aid.startswith("szene"):
            self._flash("🔒 Auftritts-Modus mit Schutz – nur Panik, Szenen und Kanalwahl")
            return
        if aid == "panik":
            b.action(None, "panic")
            return self._flash("Panik – alles beruhigt")
        if aid == "tap":
            return self.do_tap()
        if aid == "auftritt":
            from . import auftritt, dauertest
            if dauertest.gesperrt("Auftritts-Modus per Hotkey"):
                return
            if getattr(auftritt, "ABGESCHALTET", False):
                return self._flash("Auftritts-Modus ist vorerst abgeschaltet")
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
        if aid == "klangteppich":
            return self.open_klang()
        if aid == "gesang":
            return self.open_gesang()
        if aid.startswith("gesang_"):
            if self.gs is not None:
                self._gs_aktion(*{"gesang_an": ("an_aus",), "gesang_tune": ("fx", self.gs._tune_fx()), "gesang_harmonie": ("fx", "harmonie"),
                                  "gesang_trocken": ("trocken",), "gesang_vorlage": ("vorlage_weiter", 1)}[aid])
            return
        if aid in ("klang_wuerfeln", "klang_an"):
            kl_ = self.kl
            if kl_ is not None:
                self._flash(kl_.ausfuehren("wuerfeln" if aid == "klang_wuerfeln" else "stumm"))
            return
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
        if aid in ("d_gesang_tune", "d_gesang_hoehe"):
            gs = self.gs
            if gs is not None:
                was = "autotune" if aid == "d_gesang_tune" else "schritte"
                gs.drehen(was, 1 if d > 0 else -1)
                self._flash(f"🎤 {gs.regler_titel(was)}: {gs.regler_text(was)}")
            return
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
        if t != "P" and getattr(self, "_probe_ms", None) is not None:
            try:                                      # „Probe mitschreiben“: Taste + Seite notieren (nur Speicher, gedrosselt)
                pr = self._zg2("probe")
                if pr._st["an"]:
                    pr.ereignis("taste", f"{role} ({self.mode})")
            except Exception:
                pass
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
        if self.mode == "wlanpw":
            # Bildschirm-Tastatur: Pfeile wählen die Taste, alles andere tut hier nichts (der Ton läuft weiter)
            if role in ("UP", "DOWN", "LEFT", "RIGHT") and t == "P":
                self.wlanpw_taste("pfeil", role)
            return True
        if self.mode == "midiweg" and role in ("UP", "DOWN", "LEFT", "RIGHT") and (getattr(self, "mw", None) or {}).get("blatt"):
            if t == "P":
                self.midiweg_pfeil(role)                 # Auswahlblatt offen: Pfeile bewegen das Kanal-Raster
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
        if self.mode == "klang":
            return self.klang_taste(role, i, t)
        if self.mode == "begleitung" and (role in ("PLAY", "F1", "F2", "F3", "F4") or str(role).startswith("F")):
            return self.begleitung_taste(role, t)
        if self.mode == "gesang" and (role in ("PLAY", "UP", "DOWN", "LEFT", "RIGHT") or str(role).startswith("F")):
            return self.gesang_taste(role, t)         # (REC, TEMPO, STOP, BACK wirken wie auf jeder Seite)
        if self.mode == "buehnencheck" and self.buehnencheck_taste(role, t):
            return True                               # PLAY = nochmal · F1 klingt · F2 nicht
        if self.mode == "probe" and self.probe_taste(role, t):
            return True                               # PLAY = Probe an/aus · F1 älterer · F2 neuerer Bericht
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
            if role == "REC":
                # REC 5 s halten = Aufnahme an/aus – auf jeder Seite (antippen tut hier nichts)
                if t == "P":
                    self.rec_halten_start("taste", i)
                elif self.rec_halten_los() == "antippen":
                    self._flash("● " + self._rec_satz() + " · ❄ Freeze wirkt im Mischer")
                return True
            if role == "TAP":                             # Tap-Tempo (METRONOM, auch mit ALT) wirkt auf jeder Seite
                if t == "P":
                    self.do_tap()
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
                self._flash("🔒 Auftritts-Modus mit Schutz – nur Panik, Szenen (ALT+F) und Kanalwahl")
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
            elif role == "REC":
                # antippen (< 0,45 s) = ❄ Freeze an/aus · 5 s halten = Aufnahme an/aus (globale Regel, rec_halten.py).
                # Freeze schaltet beim Loslassen um – so friert ein langer Druck für die Aufnahme nichts ein.
                if t == "P":
                    self.rec_halten_start("taste", i)
                elif self.rec_halten_los() == "antippen" and chain is not None:
                    an_ = not self.x.is_frozen(chain)
                    self.x.set_freeze(chain, an_)
                    self._flash("❄ Freeze an · " + self._rec_satz() if an_ else "❄ Freeze aus")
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
        try:
            from . import dj as dj_
            kname = dj_.kombis_modul().NUMMER.get(i - 3)
        except Exception:
            kname = None
        if kname in ("ZS3", "PAD") and self.mode == "klang":
            self._touch()
            return self.klang_fremd(kname, "S" if t == "B" else t)
        if kname == "ZS3" and self.mode == "begleitung":
            self._touch()
            return self.begleitung_fremd(kname, "S" if t == "B" else t)
        if kname in ("ZS3", "PAD") and self.mode == "gesang":
            self._touch()
            return self.gesang_fremd(kname, "S" if t == "B" else t)
        if kname == "PAD" and self.mode in ("mix", "more", "fxview", "midiweg", "buehnencheck", "probe"):
            # PAD = MIDI-Weg · nochmal PAD = Bühnen-Check · nochmal = Probe-Bericht · nochmal = MIDI-Weg
            if t in ("S", "B"):
                self._touch()
                if self.mode == "midiweg":
                    self.open_buehnencheck(starten=False)
                elif self.mode == "buehnencheck" and self._zg2("probe") is not None:
                    self.open_probe()
                else:
                    self.open_midiweg()
            return True
        if kname == "ZS3" and self.mode in ("mix", "more", "fxview"):
            # ZS3 = Klangteppich – auch etwas länger gedrückt („bold“), sonst wirkte nur ganz kurzes Tippen
            if t in ("S", "B"):
                self._touch()
                self.open_klang()
            return True
        if t != "S":
            return True
        self._touch()
        if re.search(r"(^|\s)MENU(\s|$)", txt):
            if self.mode in self.MENUE_MODI:
                self._menue_schliessen()             # MENU schließt jedes Menü – zurück auf die letzte Seite
            else:
                self.mode = "more"
                self.fokus_i = 0
                self.draw_more()
            return True
        if re.search(r"SCREEN_AUDIO_MIXER|MIXER", txt):
            # MIXER: zurück zum Mischpult (von überall) · dort weiter: Startseite → alle Spuren → alle Effekte → Startseite
            if self.mode == "mix" and self.startseite_an():
                self.mix_ansicht_setzen("spuren")
            elif self.mode == "mix":
                self.open_fxview()
            else:
                if self.mode == "fxview":
                    self.mix_ansicht_setzen("start")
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

    ANSICHT_HINWEIS = "CTRL = ⇄ Apps · MIXER = Startseite → Spuren → Effekte · PAD = MIDI-Weg · ADMIN = ⋯ · Tastenbild: ⋯ → ? Hilfe"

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
        self._seite_merken()
        if self.mode in self.MENUE_MODI and self._menue_regler_druck(i, params) is not None:
            return True                                   # Regler 2–4 drücken im Menü: wie auf der letzten Seite
        if self.mode == "splash":
            self.stop_splash()
        elif self.mode == "idle":
            self.stop_idle()
        elif self.mode == "wlanpw":
            self.wlanpw_taste("tippen")                   # Regler drücken = die gewählte Taste tippen
        elif self.mode == "klang":
            self.klang_regler_druck(i, t)
        elif self.mode == "begleitung":
            self.begleitung_regler_druck(i, t)
        elif self.mode == "gesang":
            self.gesang_regler_druck(i, t)
        elif self.mode == "midiweg" and self.midiweg_sel("S"):
            pass                                          # Auswahlblatt offen: Regler drücken = wählen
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

    def _menue_schliessen(self):
        """Menü zu, zurück auf die zuletzt benutzte normale Seite (Mischer oder Klangteppich)."""
        if self.letzte_seite() == "klang":
            self.mode = "klang"
            self.kl_sig = None
            try:
                self.draw_klang()
            except Exception as e:
                log.debug(f"Klangteppich: {e}")
                self.mode = "mix"
        elif self.letzte_seite() == "gesang":
            self.open_gesang()
        else:
            self.mode = "mix"
        self.sig = None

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
        if self.mode == "wlanpw":
            if t in ("S", "B"):
                self.wlanpw_taste("tippen")
            else:
                self.wlanpw_taste("zurueck")
            return True
        if self.mode == "klang":
            return self.klang_sel(t)
        if self.mode == "gesang":
            return self.gesang_sel(t)
        if self.mode == "midiweg" and self.midiweg_sel(t):
            return True                               # SEL halten = Kanal-Raster · im Raster: SEL = wählen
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
        elif self.mode == "klang":
            self.klang_zurueck()
        elif self.mode == "begleitung":
            self.begleitung_zurueck()
        elif self.mode == "gesang":
            self.gesang_zurueck()
        elif self.mode == "wlanpw":
            self.wlanpw_taste("zurueck")
        elif self.mode == "wlan":
            self.wlan_zurueck()
        elif self.mode == "bluetooth":
            self.bluetooth_zurueck()
        elif self.mode == "anschluesse":
            self.anschluesse_zurueck()
        elif self.mode == "midiweg":
            self.midiweg_zurueck()
        elif self.mode == "buehnencheck":
            self.buehnencheck_zurueck()
        elif self.mode == "probe":
            self.probe_zurueck()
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
        elif self.mode in ("update", "wechsel"):
            # „… startet …“ / „… wird geladen …“: BACK blendet die Anzeige aus – die Arbeit läuft im Hintergrund weiter
            # und meldet sich, wenn sie fertig ist oder scheitert. Bis 11.56 tat BACK hier nichts: startete das andere
            # Programm nicht, blieb „DJ-Pult startet …“ für immer stehen (Sackgasse – nur ADMIN führte heraus).
            fertig = False
            if self.mode == "update":
                try:
                    from . import fortschritt as fs
                    u = getattr(self, "upd", {})
                    fertig = bool(u.get("done") or u.get("error") or fs.STAND.get("fertig") or fs.STAND.get("fehler"))
                    if fertig or u.get("abbrechbar") or fs.STAND.get("hintergrund"):
                        fs.ende()                      # wie beim Antippen: eine abgeschlossene Anzeige ist damit erledigt
                        fertig = True
                except Exception as e:
                    log.debug(f"BACK im Update-Bild: {e}")
            self.mode = "mix"
            self.sig = None
            if not fertig:
                self._flash("Anzeige ausgeblendet – läuft im Hintergrund weiter")
        return True

    def toggle_midi_learn(self, *a, **k):
        pass

    def midi_learn_options(self, *a, **k):
        pass

    def midi_unlearn_action(self, *a, **k):
        pass
