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
                nb = self._textbreite(name, self.f_mid)
                cv.create_text(sx0 + 42 + nb + 12, yy + 15, anchor="w",
                               text=self._clip_text(d["detail"], W - sx0 - 70 - nb, self.f_tiny),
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
                if not isinstance(st, dict):          # Datei mit etwas anderem als einem Wörterbuch: wie „noch nichts“
                    st = {}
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
                    stems = _j.load(f)
                st["_stems"] = stems if isinstance(stems, dict) else {}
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
        """Ruhebild „Teich“ (teich.py): jede Figur einmal angelegt, danach nur verschoben; Bewegung aus der echten Zeit,
        je Bild nur ein kleiner Bereich neu. Bis 10.98 wurde 20× pro Sekunde alles gelöscht und neu gebaut, 10.99–11.01
        bauten nicht mehr neu, ließen aber jedes Bild den ganzen Schirm neu zeichnen – am Gerät kam der X-Server dabei
        immer wieder 2 s nicht nach, und die Ente sprang zentimeterweit."""
        a = self.anim
        if a is None:
            return
        from . import teich
        W, H = self._geom()
        jetzt = time.monotonic()
        tb = a.get("teich")
        if tb is None or (tb.W, tb.H) != (W, H):
            self.canvas.delete("all")
            tb = a["teich"] = teich.Teich(W, H)
        main = next((s for s in self.strips if s["kind"] == "main"), None)
        lvl = 0.0
        if main and main.get("meter"):
            lvl = max(0.0, min(1.0, (max(main["meter"][0], main["meter"][1]) - FLOOR) / -FLOOR))
        kinds, names, frozen, tiefe = self._active()
        # Tempo und „spielt gerade“ nur einmal pro Sekunde fragen (beides ändert sich selten)
        if jetzt - a.get("_gefragt", -9) > 1.0:
            a["_gefragt"] = jetzt
            try:
                a["_bpm"] = self.x.tempo() if self.x is not None else None
            except Exception:
                a["_bpm"] = None
            a["_spielt"] = os.path.exists(self.SPIELT)
        bpm = a.get("_bpm")
        sc = self.data.get("last_scene")
        info = "   ·   ".join(v for v in (f"Szene {sc}" if sc else "", f"{bpm:g} BPM" if bpm else "",
                                          "FREEZE" if frozen else "") if v)
        tb.bild(self.canvas, jetzt, lvl=lvl, kinds=kinds, names=names, frozen=frozen, tiefe=tiefe, info=info,
                fonts={"small": self.f_small, "tiny": self.f_tiny}, tempo=bpm, musik=bool(a.get("_spielt")) or lvl > 0.03)
        a["glow"] = tb.glow
        a["ente_x"] = tb.ente_x
        # Läuft Musik, hat der Ton Vorrang: weniger Bilder pro Sekunde (die Bewegung bleibt gleich schnell)
        a["takt_s"] = tb.takt_s(a.get("_spielt") or lvl > 0.05)
        # Stockte die Oberfläche in den letzten 10 min, schont das Ruhebild den Bildschirm: Am Gerät wartete der X-Server
        # bei jedem Hänger auf die Grafik (dma_fence_default_wait) – auch mit kleinen Bildbereichen noch alle 20–40 s
        # (6.12., 11.06/11.09). Weniger Bilder = weniger Aufträge an die Grafik. 1 Hänger: 4 Bilder/s, ab 3: 1 Bild/s.
        try:
            from .waechter import haenger_zuletzt
            n = haenger_zuletzt(600.0, jetzt)
        except Exception:
            n = 0
        if n >= 3:
            a["takt_s"] = max(a["takt_s"], 1.0)
        elif n:
            a["takt_s"] = max(a["takt_s"], 0.25)
        a["schonen"] = n

    SPIELT = os.environ.get("ZS_SPIELT", "/run/zynsimple-spielt")
