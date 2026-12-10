# -*- coding: utf-8 -*-
"""
ZynSimple – Tastenlicht (LED-Karte der Zynthian-Tasten)

Rolle und LED-Nummer jeder Taste (_pad_role, _led, LED_INDEX, GITTER), das Einhängen in die LED-Steuerung des
Zynthian (_hook_leds) und paint_leds – die einzige Stelle, an der das Mischpult die Tasten-LEDs setzt (samt
wanderndem Licht im Ruhebild).

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt TastenlichtBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren.
"""

import logging
import math
import re
import time

from zyngui import zynthian_gui_config as cfg

log = logging.getLogger("zynsimple")


class TastenlichtBaustein:
    """Tastenlicht (LED-Karte der Zynthian-Tasten)."""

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

    def karte_seite(self):
        """karte() für MIDI-Weg und Bühnen-Check: die gemeinsame Grund-Karte (zyngemeinsam.tasten) + was hier anders ist.
        → {TASTE: (beschriftung, rgb)} – daraus entstehen die LEDs (und künftig die Tastenkarte im Bild)."""
        tg = self._zg2("tasten")
        if tg is None or not hasattr(tg, "karte_erben"):
            return {}
        fenster = {"PAD": {"buehnencheck": "Bühnen-Check", "probe": "Probe-Bericht"}.get(self.mode, "MIDI-Weg"), "CTRL": "⇄ Apps",
                   "MIXER": "Mischer", "ZS3": "Klangteppich"}
        eigene = {"TEMPO": None, "ALT": None, "F1": None, "F2": None, "F3": None, "F4": None}   # REC: Grund (5 s = Aufnahme)
        if self.mode == "buehnencheck":
            c = getattr(self, "_bc_check", None)
            warte = c is not None and c.wartet_auf_antwort()
            eigene.update({"F1": ("klingt", tg.GRUEN if warte else tg.matt(tg.GRUEN, 0.2)),
                           "F2": ("nicht", tg.ROT if warte else tg.matt(tg.ROT, 0.2))})
            ausnahmen = {"PLAY": "Bühnen-Check: PLAY = nochmal prüfen"}
            eigene["PLAY"] = ("nochmal", tg.GRUEN if not (c and c.laeuft) else tg.matt(tg.GRUEN, 0.3))
        elif self.mode == "probe":
            an = self.probe_an()
            liste, nr = getattr(self, "_probe_liste", []) or [], getattr(self, "_probe_nr", 0)
            ausnahmen = {"PLAY": "Probe-Bericht: PLAY = Probe mitschreiben an/aus"}
            eigene["PLAY"] = ("Probe aus" if an else "Probe an", tg.ROT if an else tg.GRUEN)
            eigene["F1"] = ("älter", tg.GOLD if nr < len(liste) - 1 else tg.matt(tg.GOLD, 0.2))
            eigene["F2"] = ("neuer", tg.GOLD if nr > 0 else tg.matt(tg.GOLD, 0.2))
        else:
            ausnahmen = {"PLAY": "keine Musik-Steuerung auf dieser Seite"}
            eigene["PLAY"] = None
            if (getattr(self, "mw", None) or {}).get("blatt"):
                # Auswahlblatt offen: Pfeile bewegen das Raster, SEL wählt, BACK schließt – sonst nichts Neues
                eigene.update({r: ("Kanal wählen", tg.GOLD) for r in ("UP", "DOWN", "LEFT", "RIGHT")})
                eigene["SEL"] = ("wählen", tg.WARMWEISS)
            else:
                eigene["SEL"] = ("antippen · halten = Kanal-Raster", tg.GOLD)
        return tg.karte_erben(eigene, fenster=fenster, aktiv="PAD", ausnahmen=ausnahmen,
                              zustand={"aufnahme": bool(self.rec_on), "rec_halte": self.rec_ht()})

    # Tasten, deren Licht der Mischer selbst setzt (die anderen zeigt der Zynthian wie gewohnt)
    MISCHER_LEDS = {"F1", "F2", "F3", "F4", "REC", "PLAY", "STOP", "UP", "DOWN", "LEFT", "RIGHT", "ZS3"}

    def karte_mischer(self):
        """karte() des Mischers: {TASTE: (beschriftung, rgb)} plus DREH1–DREH4 – Quelle für Licht, Tastenkarte, Echo und
        für das Licht in Menüs (dort gelten die Hotkeys des Mischers weiter)."""
        k = {}
        dim = (28, 12, 2)
        try:
            alt = bool(self.zyngui.get_alt_mode())
        except Exception:
            alt = False
        s = self._sel_strip()
        kinds_rgb = {"reverb": (200, 120, 10), "delay": (220, 170, 10), "comp": (150, 90, 40), "eq": (170, 70, 20),
                     "other": (120, 0, 120)}
        for n in range(1, 5):
            name = f"F{n}"
            if alt:
                sc = (self.data.get("scenes") or {}).get(str(n + 0))
                if self.data.get("last_scene") == str(n):
                    k[name] = (f"Szene {n} (zuletzt)", (230, 150, 20))
                elif sc:
                    k[name] = (f"Szene {n} laden · lang = speichern", (110, 0, 110))
                else:
                    k[name] = (f"Szene {n} leer · lang = speichern", dim)
            elif s and n - 1 < len(s["fx"]):
                f = s["fx"][n - 1]
                rgb = kinds_rgb.get(f.get("kind"), (0, 160, 60))
                k[name] = (f"{f.get('name', 'Effekt')} {'an' if f.get('on') else 'aus'} · lang = Regler",
                           rgb if f.get("on") else (rgb[0] // 8, rgb[1] // 8, rgb[2] // 8))
            else:
                k[name] = ("Effekt wählen", dim)
        k["REC"] = ("❄ Freeze · mit ADMIN 5 s: Aufnahme", (170, 150, 120) if s and s.get("freeze") else (40, 30, 20))
        k["PLAY"] = ("↯ Echo-Wurf (halten)", (230, 170, 20) if s and s.get("throw") else (40, 26, 4))
        k["STOP"] = ("Panik", (90, 0, 10))
        for t_, text in (("UP", "Tiefe +"), ("DOWN", "Tiefe −"), ("LEFT", "Kanal ◀"), ("RIGHT", "Kanal ▶")):
            k[t_] = (text, (60, 35, 5))
        k["ZS3"] = ("≈ Klangteppich", (0, 140, 40) if self._klang_sig() else (90, 60, 12))
        k["TEMPO"] = ("Tap-Tempo", (49, 42, 0))
        k["MIXER"] = ("alle Effekte", (45, 30, 6))
        k["CTRL"] = ("⇄ Apps", (45, 30, 6))
        k["PAD"] = ("MIDI-Weg", (45, 30, 6))
        k["ALT"] = ("Szenen auf F1–F4", (110, 20, 100) if alt else (33, 6, 30))
        k["SEL"] = ("stumm · doppelt = Solo", (120, 110, 90))
        k["BACK"] = ("zurück · 3 s System", (140, 60, 20))
        k["MENU"] = ("⋯ Mehr", (150, 100, 20))
        ch = self._sel_chain()
        if ch is not None:
            try:
                for i, sl in enumerate(self.pf.live_slots(ch)[:4]):
                    inf = self.pf.slot_info(ch, sl)
                    k[f"DREH{i + 1}"] = (f"{inf.get('name', '')} {inf.get('text', '')}".strip(), (150, 100, 20))
            except Exception:
                pass
        return k

    def _grund_leds(self, ws, col):
        k = self.karte_seite()
        try:
            from . import dj as dj_
            nr = dj_.tasten_modul().LED_NR
        except Exception:
            tg = self._zg2("tasten")
            nr = tg.LED_NR if tg is not None else {}
        for name, i in nr.items():
            if i >= ws.num_leds:
                continue
            e = k.get(name)
            rgb = e[1] if e else (0, 0, 0)
            ws.wsleds[i] = col(*rgb)

    def paint_leds(self, ws):
        if not getattr(ws, "wsleds", None) or getattr(ws, "num_leds", 0) < 20:
            return
        self._paint_leds_seite(ws)
        # REC 5 s halten = Aufnahme: Fortschritt (matt → hellrot), Blinken beim Auslösen, Puls bei laufender Aufnahme –
        # gilt auf jeder Seite außer Ruhebild und Klangteppich (dort ist REC „Halten“ und zeigt seinen eigenen Stand)
        if self.mode not in ("idle", "klang", "splash"):
            rgb = self.rec_led()
            if rgb is not None:
                nr = self._led("REC")
                if nr < ws.num_leds:
                    ws.wsleds[nr] = ws.create_color(*rgb)

    def _paint_leds_seite(self, ws):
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
        if self.mode in ("wlan", "wlanpw", "bluetooth", "anschluesse"):          # 🎧 Bluetooth: dieselbe Listen-Beleuchtung wie WLAN
            self._wlan_leds(ws, col)
            if self.mode != "wlanpw" and self._menue_weiche() is not None:
                # Liste offen: die Tasten, die nicht der Liste gehören, wirken (und leuchten) wie auf der letzten Seite
                tg = self._zg2("tasten")
                k = self.karte_menue()
                self._karte_malen(ws, col, k, nur={t for t in k if not tg.gehoert_menue(t)} - {"MENU"})
            return
        if self.mode == "klang":                                   # Klangteppich: eigene Karte (klang_seite.py)
            return self.klang_leds(ws, col)
        if self.mode == "begleitung":                              # Begleitung: eigene Karte (begleit_seite.py)
            return self.begleitung_leds(ws, col)
        if self.mode == "gesang":                                  # Gesang: eigene Karte (gesang_seite.py)
            return self.gesang_leds(ws, col)
        if self.mode in ("midiweg", "buehnencheck", "probe"):     # Grund-Karte der Bibliothek (gleich in jeder App)
            return self._grund_leds(ws, col)
        if self.mode in self.MENUE_MODI and self._menue_weiche() is not None:
            # Menü offen: Menü-Tasten + alles andere wie auf der letzten Seite – EINE Karte (menue_weiche.py)
            return self._karte_malen(ws, col, self.karte_menue())
        self._karte_malen(ws, col, self.karte_mischer(), nur=self.MISCHER_LEDS)
        if self.mode == "idle" and self.anim:
            # Im Ruhebild wandert ein weiches Licht über die Tasten (die Nachbarn glimmen mit), heller, wenn es laut ist
            self._ruhe_leds(ws, col, time.monotonic() - self.anim.get("t0", 0), self.anim.get("glow", 0))
