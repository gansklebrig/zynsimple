# -*- coding: utf-8 -*-
"""
ZynSimple – Ruhebild (Teich), Start-Logo, Update- und Fortschritts-Bild

Start-Logo (TheAlmightyGoose), Update-Anzeige und gemeinsamer Fortschritt, das Bühnenbild/Ruhebild mit dem
Teich und die Nacht-Analyse-Anzeige; die erste Eingabe holt nur den Mischer zurück.

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt RuhebildBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren.
"""

import logging
import math
import os
import random
import time
import tkinter

from .zeichen import P, FLOOR, _mix

log = logging.getLogger("zynsimple")


class RuhebildBaustein:
    """Ruhebild (Teich), Start-Logo, Update- und Fortschritts-Bild."""

    # ------------------------------------------------------------------
    # Start-Logo: TheAlmightyGoose aus dem Heldensturm
    # ------------------------------------------------------------------

    SPLASH_SECONDS = 3.2

    def start_splash(self):
        self.splash_done = True
        W, H = self._geom()
        img = None
        try:
            import os
            d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "img")
            for h in (380, 300, 220):
                if h <= H * 0.66 or h == 220:
                    img = tkinter.PhotoImage(file=os.path.join(d, f"gans_{h}.png"))
                    break
        except Exception as e:
            log.warning(f"ZynSimple: Logo nicht ladbar ({e})")
        self.splash = {"t0": time.monotonic(), "img": img, "items": None}
        self.mode = "splash"
        self.draw_splash()

    def stop_splash(self):
        if self.mode != "splash":
            return
        self.mode = "mix"
        self.splash = None
        self._touch()
        self.sig = None
        self.canvas.delete("all")

    def draw_splash(self):
        sp = getattr(self, "splash", None)
        if not sp:
            return
        cv = self.canvas
        W, H = self._geom()
        t = time.monotonic() - sp["t0"]
        if t >= self.SPLASH_SECONDS:
            return self.stop_splash()
        img = sp["img"]
        ih = img.height() if img else 0
        text_h = self.f_huge[1] * 2 + self.f_small[1] * 2.2
        top = max(6, (H - ih - text_h) / 2)
        cx, cy = W / 2, top + ih * 0.5
        if sp["items"] is None:
            cv.delete("all")
            cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
            glow = [cv.create_oval(0, 0, 0, 0, fill=P["bg"], outline="") for _ in range(4)]
            rings = [cv.create_oval(0, 0, 0, 0, outline=P["bg"], width=3) for _ in range(4)]
            pic = cv.create_image(cx, cy + 30, image=img) if img else None
            name = cv.create_text(cx, top + ih + self.f_huge[1] * 1.0, text="ZynSimple", font=self.f_huge, fill=P["bg"])
            try:
                from . import VERSION
            except Exception:
                VERSION = "?"
            ver = cv.create_text(cx, top + ih + self.f_huge[1] * 1.9 + self.f_small[1], font=self.f_small,
                                 fill=P["bg"], text=f"Version {VERSION}  ·  TheAlmightyGoose")
            sp["items"] = {"rings": rings, "glow": glow, "pic": pic, "name": name, "ver": ver}
        it = sp["items"]
        ease = lambda x: 1 - (1 - max(0.0, min(1.0, x))) ** 3
        # Gans gleitet sanft nach oben
        if it["pic"]:
            cv.coords(it["pic"], cx, cy + 30 * (1 - ease(t / 0.7)))
        # warmes Glühen hinter der Gans
        R = max(ih, 120) * 0.42
        for k, g in enumerate(it["glow"]):
            r = R * (1.5 - k * 0.25) * (1 + 0.03 * math.sin(t * 3 + k))
            cv.coords(g, cx - r, cy - r, cx + r, cy + r)
            cv.itemconfig(g, fill=_mix(P["bg"], "#3a2410", ease(t / 0.8) * (0.25 + 0.18 * k)))
        # goldene Ringe laufen nach außen
        for k, rg in enumerate(it["rings"]):
            ph = (t * 0.55 + k / 4) % 1
            r = R * (0.9 + ph * 1.6)
            cv.coords(rg, cx - r, cy - r, cx + r, cy + r)
            cv.itemconfig(rg, outline=_mix(P["bg"], P["gold"], (1 - ph) * 0.55 * ease(t / 0.6)))
        # Schrift blendet ein, am Ende alles aus
        out = ease((t - (self.SPLASH_SECONDS - 0.5)) / 0.5) if t > self.SPLASH_SECONDS - 0.5 else 0
        cv.itemconfig(it["name"], fill=_mix(_mix(P["bg"], P["gold"], ease((t - 0.35) / 0.6)), P["bg"], out))
        cv.itemconfig(it["ver"], fill=_mix(_mix(P["bg"], P["champ"], ease((t - 0.7) / 0.6)), P["bg"], out))

    # ------------------------------------------------------------------
    # Update-Anzeige
    # ------------------------------------------------------------------

    def show_update(self, text, sub="", done=False, error=False, abbrechbar=False):
        """Zeigt groß und animiert an, dass gerade ein Update läuft (abbrechbar: antippen schließt die Anzeige)."""
        if self.mode != "update":
            self.upd_t0 = time.monotonic()
        self.mode = "update"
        self.upd = {"text": text, "sub": sub, "done": done, "error": error, "abbrechbar": abbrechbar}

    def draw_update(self):
        from . import fortschritt as fs
        if fs.STAND.get("aktiv"):
            return self.draw_fortschritt(fs)
        cv = self.canvas
        cv.delete("all")
        W, H = self._geom()
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        u = getattr(self, "upd", {"text": "", "sub": ""})
        t = time.monotonic() - getattr(self, "upd_t0", time.monotonic())
        cx, cy, R = W / 2, H * 0.42, min(W, H) * 0.2
        col = P["rose"] if u.get("error") else (P["emerald"] if u.get("done") else P["gold"])
        # Glut
        for k in range(5, 0, -1):
            r = R * (1.2 + k * 0.25) * (1 + 0.04 * math.sin(t * 2))
            cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=_mix(P["bg"], "#3a2410", 0.15 * (6 - k)), outline="")
        if u.get("done") or u.get("error"):
            cv.create_oval(cx - R, cy - R, cx + R, cy + R, outline=col, width=6)
            cv.create_text(cx, cy, text="✓" if u.get("done") else "!", font=self.f_huge, fill=col)
        else:
            # drei kreisende Bögen + pulsierender Kern
            for k, (spd, ext, wid) in enumerate(((180, 100, 6), (-120, 60, 4), (260, 40, 3))):
                rr = R * (1 - k * 0.18)
                start = (t * spd) % 360
                cv.create_arc(cx - rr, cy - rr, cx + rr, cy + rr, start=start, extent=ext, style="arc",
                              outline=_mix(col, P["gold2"], k * 0.4), width=wid)
            pr = R * 0.28 * (1 + 0.15 * math.sin(t * 5))
            cv.create_oval(cx - pr, cy - pr, cx + pr, cy + pr, fill=P["gold2"], outline="")
            # Fortschritts-Punkte
            n = int(t * 3) % 4
            for k in range(3):
                dx = (k - 1) * 22
                cv.create_oval(cx + dx - 5, H * 0.78 - 5, cx + dx + 5, H * 0.78 + 5,
                               fill=P["gold"] if k < n else P["line"], outline="")
        cv.create_text(cx, H * 0.67, text=u.get("text", ""), font=self.f_big, fill=P["champ"])
        if u.get("sub"):
            cv.create_text(cx, H * 0.87, text=u["sub"], font=self.f_small, fill=P["tx2"], width=W - 60, justify="center")

    def draw_fortschritt(self, fs):
        """Echter Fortschritt: Ring mit Prozent, Schritte mit Haken, Daten (MB, Tempo, Restzeit), letzte Meldung."""
        cv = self.canvas
        cv.delete("all")
        W, H = self._geom()
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        d = fs.als_dict()
        u = getattr(self, "upd", {})
        t = time.monotonic() - getattr(self, "upd_t0", time.monotonic())
        fehler = d.get("fehler") or (u.get("error") and u.get("sub"))
        fertig = d.get("fertig") or u.get("done")
        p = 100.0 if fertig else d.get("prozent", 0.0)
        col = P["rose"] if fehler else (P["emerald"] if fertig else P["gold"])
        # Ring links
        R = min(W * 0.17, H * 0.27)
        cx, cy = 26 + R + 10, 66 + R + 14
        for k in range(4, 0, -1):
            rr = R * (1.02 + k * 0.06) * (1 + (0.02 * math.sin(t * 2.4) if not (fertig or fehler) else 0))
            cv.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, fill=_mix(P["bg"], "#3a2410", 0.14 * (5 - k)), outline="")
        cv.create_oval(cx - R, cy - R, cx + R, cy + R, outline=P["line"], width=10)
        if p > 0.2:
            cv.create_arc(cx - R, cy - R, cx + R, cy + R, start=90, extent=-min(359.9, 3.6 * p), style="arc",
                          outline=col, width=10)
        if not (fertig or fehler):
            # kleiner Lichtpunkt an der Spitze des Rings – bewegt sich nur mit dem echten Fortschritt
            a = math.radians(90 - 3.6 * p)
            px, py = cx + R * math.cos(a), cy - R * math.sin(a)
            gl = 7 + 2 * math.sin(t * 6)
            cv.create_oval(px - gl, py - gl, px + gl, py + gl, fill=P["gold2"], outline="")
        cv.create_text(cx, cy - 6, text="✓" if fertig else ("!" if fehler else f"{int(p)} %"),
                       font=(self.f_huge[0], int(self.f_huge[1] * (1.6 if (fertig or fehler) else 1.15))), fill=col)
        if not (fertig or fehler) and not d.get("hintergrund"):
            cv.create_text(cx, cy + self.f_huge[1] * 0.95, text=f"{d.get('dauer', 0)} s", font=self.f_tiny, fill=P["tx2"])
        # Schritte rechts
        sx0, sy = cx + R + 40, 70
        schritte = d.get("schritte", [])
        sh = min(44, (H * 0.62 - sy) / max(1, len(schritte)) + 10)
        for k, name in enumerate(schritte):
            yy = sy + k * sh
            erledigt = fertig or k < d.get("schritt", 0)
            jetzt = not fertig and k == d.get("schritt", 0)
            farbe = P["emerald"] if erledigt else (col if jetzt else P["line"])
            self.rrect(sx0, yy, sx0 + 30, yy + 30, 99, fill=farbe if erledigt else P["bg"], outline=farbe, width=2)
            cv.create_text(sx0 + 15, yy + 15, text="✓" if erledigt else str(k + 1), font=self.f_small,
                           fill=P["black"] if erledigt else (col if jetzt else P["tx2"]))
            cv.create_text(sx0 + 42, yy + 15, anchor="w", text=name, font=self.f_mid if jetzt else self.f_small,
                           fill=P["champ"] if (jetzt or erledigt) else P["tx2"])
            if jetzt and d.get("detail"):
                cv.create_text(sx0 + 42 + len(name) * self.f_mid[1] * 0.75 + 12, yy + 15, anchor="w",
                               text=self._clip_text(d["detail"], W - sx0 - 70 - len(name) * self.f_mid[1] * 0.75, self.f_tiny),
                               font=self.f_tiny, fill=P["tx2"])
        # Balken unten
        bx0, bx1, by = 20, W - 20, H - 86
        self.rrect(bx0, by, bx1, by + 18, 9, fill=P["black"], outline=P["line"])
        if p > 0.5:
            fx = bx0 + 2 + (bx1 - bx0 - 4) * p / 100
            self.rrect(bx0 + 2, by + 2, max(bx0 + 16, fx), by + 16, 7, fill=col, outline="")
            if not (fertig or fehler):
                gx = bx0 + ((t * 140) % max(1, fx - bx0 + 30)) - 15
                cv.create_rectangle(max(bx0 + 4, gx), by + 4, min(fx - 2, gx + 24), by + 7, fill=P["gold2"], outline="")
        # Daten und letzte Meldung
        if fehler:
            info = str(fehler)
        elif fertig:
            info = d.get("detail") or "Fertig"
        else:
            info = d.get("daten") or d.get("detail") or ""
        cv.create_text(20, by + 38, anchor="w", text=self._clip_text(info, W - 40, self.f_small), font=self.f_small,
                       fill=P["rose"] if fehler else P["champ"])
        if d.get("zeile") and not fertig:
            cv.create_text(20, by + 62, anchor="w", text=self._clip_text(d["zeile"], W - 40, self.f_tiny), font=self.f_tiny,
                           fill=P["tx2"])
        if fertig or fehler or d.get("hintergrund"):
            cv.create_text(W - 20, by + 62, anchor="e", font=self.f_tiny, fill=P["tx2"],
                           text="Antippen zum Schließen" if (fertig or fehler) else "Antippen schließt die Anzeige · läuft im Hintergrund weiter")
        # Kopf zuletzt, damit nichts darüber liegt
        cv.create_rectangle(0, 0, W, 50, fill=P["bg"], outline="")
        cv.create_text(20, 28, anchor="w", text=d.get("titel", "Update"), font=self.f_big, fill=P["gold"])
        if not fertig and not fehler and not d.get("hintergrund"):
            cv.create_text(W - 20, 28, anchor="e", text="bitte nicht ausschalten", font=self.f_tiny, fill=P["rose"])

    # ------------------------------------------------------------------
    # Bühnenbild (Ruhe-Animation)
    # ------------------------------------------------------------------

    def start_idle(self):
        self.mode = "idle"
        W, H = self._geom()
        self.anim = {"t0": time.monotonic(), "rings": [], "pulses": [], "sparks": [], "last_ring": 0,
                     "last_beat": 0, "beat_n": 0, "crystal": 0.0, "glow": 0.0}
        self.canvas.delete("all")
        from . import glatt
        glatt.vergessen(self, "ruhebild")

    NACHT = "/zynthian/zynthian-my-data/dj/.nacht-analyse"
    ANALYSE_STAND = "/tmp/zynsimple-analyse.json"

    def _nacht_stand(self):
        """Läuft die Nacht-Analyse? Dann ihr Stand (alle 2 s frisch gelesen), sonst None."""
        jetzt = time.monotonic()
        c = getattr(self, "_nacht_cache", None)
        if c and jetzt - c[0] < 2.0:
            return c[1]
        st = None
        if os.path.exists(self.NACHT):
            try:
                import json as _j
                with open(self.ANALYSE_STAND, encoding="utf-8") as f:
                    st = _j.load(f)
            except Exception:
                st = {}
        elif c and c[1] and not c[1].get("_fertig_seit"):
            st = dict(c[1], _fertig_seit=jetzt, offen=0, aktuell="")      # gerade fertig geworden: kurz zeigen
        elif c and c[1] and jetzt - c[1]["_fertig_seit"] < 600:
            st = c[1]
        if st is not None:
            try:
                import json as _j
                with open(self.STEMS_STAND, encoding="utf-8") as f:
                    st["_stems"] = _j.load(f)
            except Exception:
                pass
            try:
                with open(self.NACHT_WAHL, encoding="utf-8") as f:
                    st["_wahl"] = f.read().strip()
            except OSError:
                pass
        try:
            with open(self.NACHT_AUS, encoding="utf-8") as f:
                aus = float(f.read().strip() or 0)
            st = dict(st or {}, _aus_um=aus)
        except (OSError, ValueError):
            pass
        self._nacht_cache = (jetzt, st)
        return st

    NACHT_AUS = "/run/zynsimple-nacht-aus"
    NACHT_WAHL = "/zynthian/zynthian-my-data/dj/.nacht-ausschalten"
    STEMS_STAND = "/tmp/zynsimple-stems.json"

    def _nacht_beenden(self):
        """Nacht-Analyse abbrechen: Nacht-Modus aus, „danach ausschalten“ und ein laufender Countdown abgesagt.
        Danach gilt wieder das Übliche – Tempo/Tonart werden nur ermittelt, wenn nichts gespielt wird."""
        weg = False
        for p_ in (self.NACHT, self.NACHT_WAHL, self.NACHT_AUS):
            try:
                os.remove(p_)
                weg = True
            except OSError:
                pass
        self._nacht_cache = (time.monotonic(), None)        # sofort weg – kein „gerade fertig geworden“-Bild
        self._nacht_gezeigt = False
        return weg

    def draw_nacht(self):
        from . import gans
        st = self._nacht_stand() or {}
        cv = self.canvas
        cv.delete("all")
        W, H = self._geom()
        t = time.monotonic() - (self.anim or {}).get("t0", 0)
        offen, fertig = int(st.get("offen") or 0), int(st.get("fertig") or 0)
        bpm_fertig = bool(st.get("_fertig_seit")) or (st and not offen and not st.get("aktuell"))
        stems = st.get("_stems") or {}
        stems_dran = bpm_fertig and not st.get("_fertig_seit") and (stems.get("aktuell") or stems.get("warteschlange"))
        aus_um = st.get("_aus_um")
        arbeitet = (not bpm_fertig or bool(stems_dran)) and not st.get("pause") and not aus_um
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        x0, xw = W * 0.6, W * 0.37
        cv.create_text(x0, H * 0.13, anchor="w", text="🌙 Nacht-Analyse", font=self.f_mid, fill=P["gold"])
        if aus_um:
            rest = max(0, int(aus_um - time.time()))
            haupt, unter, anteil = "Alles fertig ✓  Gute Nacht!", f"Schaltet in {rest // 60}:{rest % 60:02d} aus · antippen = anlassen", 1.0
        elif stems_dran:
            name = os.path.splitext(str(stems.get("aktuell") or ""))[0].replace(".stem", "")
            n = int(stems.get("warteschlange") or 0)
            haupt = ("Stems: " + name) if name else "Stems"
            unter = f"Spuren trennen · noch {n} Titel" + (f" · {int(stems.get('prozent') or 0)} %" if name else "")
            anteil = float(stems.get("prozent") or 0) / 100.0
        elif bpm_fertig:
            haupt, unter, anteil = "Alles analysiert ✓", "Tempo und Tonart sind eingetragen – die Gans macht Feierabend.", 1.0
        elif st.get("pause"):
            haupt, unter = "pausiert", str(st.get("grund") or "")
            anteil = fertig / max(1, fertig + offen)
        else:
            name = os.path.splitext(str(st.get("aktuell") or ""))[0] or "…"
            haupt, unter = name, f"Titel {fertig + 1} von {fertig + offen}"
            anteil = fertig / max(1, fertig + offen)
        gans.zeichnen(cv, 0, H * 0.04, W * 0.6, H * 0.94, t, arbeitet=arbeitet, anteil=anteil)   # der Stapel schrumpft mit
        cv.create_text(x0, H * 0.27, anchor="nw", text=haupt, font=self.f_small, fill=P["champ"], width=xw)
        cv.create_text(x0, H * 0.56, anchor="w", text=unter, font=self.f_tiny, fill=P["tx2"], width=xw)
        by = H * 0.63
        self.rrect(x0, by, x0 + xw, by + 10, 5, fill=P["card2"], outline="")
        if anteil > 0:
            self.rrect(x0, by, x0 + max(10, xw * min(1.0, anteil)), by + 10, 5, fill=P["gold"], outline="")
        wahl = st.get("_wahl") or ""
        danach = {"bpm": "danach: ausschalten", "alles": "danach: Stems, dann ausschalten"}.get(wahl, "danach: bleibt an")
        cv.create_text(x0, H * 0.72, anchor="w", font=self.f_tiny, fill=P["gold"] if wahl else P["tx2"], text=danach)
        # Abbrechen: eigener Knopf (alles andere antippen = nur zurück ins Mischpult, die Analyse läuft weiter)
        kx0, ky0, kx1, ky1 = x0, H * 0.79, x0 + min(xw, 230), H * 0.79 + 40
        self._nacht_knopf = (kx0 - 6, ky0 - 6, kx1 + 6, ky1 + 6)
        self.rrect(kx0, ky0, kx1, ky1, 10, fill=P["card2"], outline=P["rose"], width=2)
        cv.create_text((kx0 + kx1) / 2, (ky0 + ky1) / 2, text="■ Nacht-Analyse beenden", font=self.f_tiny, fill=P["champ"])
        cv.create_text(x0, H * 0.94, anchor="w", font=self.f_tiny, fill=P["tx2"], width=xw,
                       text="sonst antippen = Mischpult (die Analyse läuft weiter)")

    def stop_idle(self):
        if os.path.exists(self.NACHT_AUS):
            try:
                os.remove(self.NACHT_AUS)
                self._nacht_cache = None
                self._flash("Bleibt an – Ausschalten abgebrochen")
            except OSError:
                pass
        self.mode = "mix"
        self.anim = None
        self.sig = None
        self.draw()

    def _active(self):
        """Welche Effekte klingen gerade (in nicht stummen Kanälen)?"""
        kinds, names, frozen, tiefe = set(), [], False, 0.0
        for s in self.strips:
            if s["kind"] == "main" or s.get("mute"):
                continue
            for f in s["fx"]:
                if f.get("on"):
                    k = f.get("kind") or "other"
                    n = f["name"].lower()
                    if any(w in n for w in ("granul", "argot", "grain")):
                        k = "grain"
                    if any(w in n for w in ("chorus", "phaser", "flanger", "pulsator", "tremolo", "rotary", "pan")):
                        k = "mod"
                    kinds.add(k)
                    names.append(f["name"])
            frozen = frozen or bool(s.get("freeze"))
            if s.get("tiefe") is not None:
                tiefe = max(tiefe, s["tiefe"])
        return kinds, names, frozen, tiefe

    def draw_idle(self):
        """Ruhebild flüssig: gezeichnet wird wie gewohnt, auf dem Bildschirm ändert sich aber nur, was sich bewegt
        (glatt.Zeichnung). Bis 10.98 wurde 20× pro Sekunde alles gelöscht und neu gebaut – das legte den X-Server
        lahm, und das Mischpult „stand“ im Ruhebild alle paar Sekunden für 2 s (Diagnose vom 6.12.: die ganze Nacht)."""
        if self.anim is None:
            return
        from . import glatt
        with glatt.Zeichnung(self, "ruhebild"):
            self._ruhebild_zeichnen()

    def _ruhebild_zeichnen(self):
        a = self.anim
        cv = self.canvas
        W, H = self._geom()
        now = time.monotonic()
        t = now - a["t0"]
        cx, cy = W / 2, H * 0.47
        main = next((s for s in self.strips if s["kind"] == "main"), None)
        lvl = 0.0
        if main and main.get("meter"):
            lvl = max(0.0, min(1.0, (max(main["meter"][0], main["meter"][1]) - FLOOR) / -FLOOR))
        a["glow"] += (lvl - a["glow"]) * 0.15
        if a["glow"] < 0.004:
            a["glow"] = 0.0
        g = round(a["glow"], 2)              # in Stufen: in der Stille bleibt die Glut ganz stehen (keine Neufärbung)
        kinds, names, frozen, tiefe = self._active()

        # Glut im Hintergrund – atmet mit der Lautstärke
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        R = min(W, H) * (0.35 + 0.35 * g)
        for k in range(7, 0, -1):
            f = k / 7
            col = _mix(P["bg"], "#5a2a0c", (1 - f) * (0.4 + 0.6 * g))
            r = R * f
            cv.create_oval(cx - r * 1.4, cy - r, cx + r * 1.4, cy + r, fill=col, outline="")

        # Der Teich: Mond, Hügel, Schilf, Seerosenblätter und eine Ente, die gemächlich hin und her schwimmt
        tx, ty, trx, try_ = self._teich(cv, W, H, t, g)

        # Hall: Ringe wie auf Wasser
        if "reverb" in kinds:
            every = 1.6 - 0.9 * tiefe
            if now - a["last_ring"] > every:
                a["last_ring"] = now
                a["rings"].append([now, 0.6 + 0.8 * tiefe])
            keep = []
            for born, life in a["rings"]:
                age = (now - born) / (4.0 * life)
                if age < 1:
                    keep.append([born, life])
                    r = 14 + age * trx * 0.9 * life           # Hall: Kreise auf dem Wasser, dort, wo die Ente schwimmt
                    col = _mix("#8a7a4a", "#16211a", age)
                    ex_ = a.get("ente_x", tx)
                    cv.create_oval(ex_ - r, ty - r * 0.28, ex_ + r, ty + r * 0.28, outline=col, width=1)
            a["rings"] = keep

        # Delay: Lichtpulse im Takt, die verblassen
        if "delay" in kinds:
            bpm = self.x.tempo() or 100
            beat = 60.0 / bpm
            if now - a["last_beat"] > beat:
                a["last_beat"] = now
                a["beat_n"] += 1
                a["pulses"].append([now, a["beat_n"]])
            keep = []
            for born, n in a["pulses"]:
                for e in range(4):
                    age = (now - born - e * beat * 0.5) / (beat * 0.9)
                    if 0 <= age < 1:
                        side = -1 if (n + e) % 2 else 1
                        px = cx + side * (60 + e * 70)
                        r = 6 + age * 26
                        col = _mix(P["gold2"], P["bg"], age * 0.6 + e * 0.12)
                        cv.create_oval(px - r, cy - r, px + r, cy + r, outline=col, width=2)
                if now - born < beat * 3:
                    keep.append([born, n])
            a["pulses"] = keep

        # Modulation: schwingende Linien
        if "mod" in kinds:
            for k in range(3):
                pts = []
                amp = 18 + 10 * k
                for xx in range(0, W + 20, 20):
                    pts += [xx, cy + H * 0.28 + math.sin(xx / 70.0 + t * (1.2 + 0.4 * k) + k) * amp]
                cv.create_line(*pts, fill=_mix(P["purple"], P["bg"], 0.3 + 0.2 * k), width=2, smooth=True)

        # Granular / Textur: aufsteigende Funken
        if "grain" in kinds or "other" in kinds or not kinds:
            n_new = 1 + int(4 * g) if kinds else (1 if random.random() < 0.3 else 0)
            for _ in range(n_new):
                a["sparks"].append([random.uniform(W * 0.15, W * 0.85), H + 5, random.uniform(-0.6, 0.6),
                                    random.uniform(1.0, 2.6), random.uniform(0.7, 1.0)])
            keep = []
            for sp in a["sparks"]:
                sp[0] += sp[2] + math.sin(t * 2 + sp[1] / 40) * 0.4
                sp[1] -= sp[3]
                sp[4] -= 0.008
                if sp[1] > -5 and sp[4] > 0:
                    keep.append(sp)
                    col = _mix(P["bg"], "#ffb347", sp[4])
                    cv.create_oval(sp[0] - 2, sp[1] - 2, sp[0] + 2, sp[1] + 2, fill=col, outline="")
            a["sparks"] = keep[-160:]

        # Freeze: Kristalle wachsen
        a["crystal"] = min(1.0, a["crystal"] + 0.02) if frozen else max(0.0, a["crystal"] - 0.04)
        if a["crystal"] > 0:
            L = a["crystal"]
            for (ox, oy) in ((0, 0), (W, 0), (0, H), (W, H)):
                base = math.atan2(cy - oy, cx - ox)
                for k in range(7):
                    ang = base + (k - 3) * 0.16
                    ln = (60 + 24 * (k % 3)) * L * 2.2
                    ex, ey = ox + math.cos(ang) * ln, oy + math.sin(ang) * ln
                    col = _mix(P["bg"], P["ice"], 0.18 + 0.32 * L)
                    cv.create_line(ox, oy, ex, ey, fill=col, width=2)
                    mx, my = ox + math.cos(ang) * ln * 0.6, oy + math.sin(ang) * ln * 0.6
                    for s2 in (-0.6, 0.6):
                        cv.create_line(mx, my, mx + math.cos(ang + s2) * ln * 0.25, my + math.sin(ang + s2) * ln * 0.25,
                                       fill=col, width=1)

        # Schrift
        sc = self.data.get("last_scene")
        try:
            bpm = self.x.tempo() if self.x is not None else None
        except Exception:
            bpm = None
        info = "   ·   ".join(v for v in (f"Szene {sc}" if sc else "", f"{bpm:g} BPM" if bpm else "",
                                          "FREEZE" if frozen else "") if v)
        if info:
            cv.create_text(W / 2, 30, text=info, font=self.f_small, fill=P["gold"])
        if names:
            cv.create_text(W / 2, H - 46, text="  ·  ".join(dict.fromkeys(names))[:90], font=self.f_small, fill=P["champ"])
        cv.create_text(W / 2, H - 20, text="antippen oder Knopf drehen, um zurückzukehren", font=self.f_tiny, fill=P["tx2"])

    # Teich im Ruhebild – dezente, warme Nachtfarben (kein Blau: das Wasser ist dunkles Moosgrün)
    def _teich(self, cv, W, H, t, g):
        a = self.anim
        if "blaetter" not in a:
            rnd = random.Random(7)
            a["blaetter"] = [(rnd.uniform(-0.85, 0.85), rnd.uniform(-0.55, 0.55), rnd.uniform(0.7, 1.25), rnd.uniform(0, 6.28),
                              i == 1) for i in range(6)]
            a["spur"] = []
        # Mond mit Hof
        mx, my = W * 0.80, H * 0.18
        for k in range(5, 0, -1):
            cv.create_oval(mx - 18 - k * 9, my - 18 - k * 9, mx + 18 + k * 9, my + 18 + k * 9, fill=_mix(P["bg"], "#3a3020", 0.10 * (6 - k)), outline="")
        cv.create_oval(mx - 18, my - 18, mx + 18, my + 18, fill="#e9dcb4", outline="")
        cv.create_oval(mx - 6, my - 11, mx + 2, my - 3, fill="#d8c99c", outline="")
        # zwei Hügelketten
        for farbe, hoehe, wellen, phase in (("#1a1510", 0.50, 2.3, 0.4), ("#14110d", 0.56, 3.1, 1.7)):
            pts = [0, H]
            for xx in range(0, W + 40, 40):
                pts += [xx, H * hoehe - 26 * math.sin(xx / W * math.pi * wellen + phase) - 10 * math.sin(xx / 57.0)]
            pts += [W, H]
            cv.create_polygon(*pts, fill=farbe, outline="")
        # Wasser
        tx, ty, trx, try_ = W / 2, H * 0.72, W * 0.40, H * 0.13
        cv.create_oval(tx - trx - 8, ty - try_ - 5, tx + trx + 8, ty + try_ + 5, fill="#1b1a12", outline="")
        cv.create_oval(tx - trx, ty - try_, tx + trx, ty + try_, fill="#122019", outline="")
        cv.create_oval(mx - W * 0.5 + tx - 14, ty - try_ * 0.55, mx - W * 0.5 + tx + 14, ty - try_ * 0.55 + 6,
                       fill=_mix("#122019", "#e9dcb4", 0.35 + 0.1 * math.sin(t * 0.8)), outline="")   # Mond im Wasser
        for k in range(4):                                       # leise Wellenlinien
            yy = ty - try_ * 0.3 + k * try_ * 0.22
            x0 = tx - trx * (0.55 - 0.08 * k) + 12 * math.sin(t * 0.4 + k)
            cv.create_line(x0, yy, x0 + trx * 0.35, yy, fill=_mix("#122019", "#5a6a46", 0.35), width=1)
        # Seerosenblätter (eins mit Blüte), treiben ganz langsam
        for bx, by, gr, ph, bluete in a["blaetter"]:
            x = tx + bx * trx * 0.9 + 6 * math.sin(t * 0.07 + ph)
            y = ty + by * try_ * 0.8 + 1.5 * math.sin(t * 0.3 + ph)
            rx, ry = 15 * gr, 6 * gr
            cv.create_oval(x - rx, y - ry, x + rx, y + ry, fill="#2c4224", outline="#3a5530")
            cv.create_polygon(x, y, x + rx, y - ry * 0.5, x + rx, y + ry * 0.2, fill="#122019", outline="")
            if bluete:
                for w_ in range(5):
                    ang = w_ * 1.256 + t * 0.05
                    cv.create_oval(x - 4 + math.cos(ang) * 4, y - 6 + math.sin(ang) * 2, x + 4 + math.cos(ang) * 4, y + math.sin(ang) * 2,
                                   fill="#e7a3b4", outline="")
                cv.create_oval(x - 2, y - 5, x + 2, y - 1, fill="#f0d070", outline="")
        # Schilf links und rechts, wiegt sich
        for seite in (-1, 1):
            for k in range(7):
                bx = tx + seite * (trx - 10 + k * 7)
                wiegen = 4 * math.sin(t * 0.9 + k * 0.7 + seite)
                hoch = 46 + 14 * ((k * 37) % 5)
                cv.create_line(bx, ty + 6, bx + wiegen, ty - hoch, fill="#4a4426", width=2)
                if k % 2 == 0:
                    cv.create_oval(bx + wiegen - 3, ty - hoch - 5, bx + wiegen + 3, ty - hoch + 12, fill="#5a3a1c", outline="")
        # Die Ente: schwimmt hin und her, wendet weich, wippt
        lauf = math.sin(t * 0.11)
        ex = tx + lauf * trx * 0.62
        richtung = 1 if math.cos(t * 0.11) >= 0 else -1
        ey = ty - try_ * 0.05 + 2 * math.sin(t * 1.7)
        a["ente_x"] = ex
        a["spur"].append((ex - richtung * 24, ey + 6, time.monotonic()))
        a["spur"] = [p_ for p_ in a["spur"] if time.monotonic() - p_[2] < 3.0][-60:]
        for px, py, tt_ in a["spur"][::6]:                       # Bugwelle: kleines V, das verblasst
            alt_ = (time.monotonic() - tt_) / 3.0
            br = 6 + alt_ * 26
            cv.create_line(px - br, py + alt_ * 3, px, py, px + br, py + alt_ * 3, fill=_mix("#5a6a46", "#122019", alt_), width=1)
        k_ = richtung
        cv.create_oval(ex - 24, ey + 4, ex + 24, ey + 10, fill="#0e1813", outline="")                    # Spiegelung
        cv.create_oval(ex - 22, ey - 14, ex + 20, ey + 8, fill="#e8dcbc", outline="")                     # Körper
        cv.create_polygon(ex - k_ * 22, ey - 6, ex - k_ * 30, ey - 14, ex - k_ * 18, ey - 2, fill="#e8dcbc", outline="")  # Schwanz
        cv.create_oval(ex - k_ * 6 - 8, ey - 10, ex - k_ * 6 + 10, ey - 1, fill="#d6c79f", outline="")    # Flügel
        hx, hy = ex + k_ * 16, ey - 22 + 1.5 * math.sin(t * 0.9)
        cv.create_oval(hx - 9, hy - 9, hx + 9, hy + 9, fill="#e8dcbc", outline="")                         # Kopf
        cv.create_polygon(hx + k_ * 7, hy - 1, hx + k_ * 17, hy + 2, hx + k_ * 7, hy + 4, fill="#e79a3a", outline="")  # Schnabel
        cv.create_oval(hx + k_ * 3 - 1.6, hy - 4, hx + k_ * 3 + 1.6, hy - 1, fill="#1a1410", outline="")  # Auge
        return tx, ty, trx, try_
