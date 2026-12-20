# -*- coding: utf-8 -*-
"""
ZynSimple – Ruhebild „Teich“: Mond, Hügel, Schilf, Seerosen und eine Ente, die gemächlich hin und her schwimmt.

Flüssig und sparsam (seit 11.02):
- Jede Figur wird einmal angelegt und danach nur per coords/itemconfig nachgeführt – nie gelöscht und neu gebaut.
  Koordinaten auf ganze Pixel: eine Bewegung unter einem Pixel lässt Tk nichts neu zeichnen.
- Die Bewegung kommt aus der echten Zeit (time.monotonic), nicht aus der Zahl der Bilder. Kommt ein Bild zu spät
  (Hänger, Last), springt nichts: pro Bild rückt die Zeit höchstens SCHRITT_MAX vor, der Rest wird weich mit höchstens
  1,5-facher Geschwindigkeit nachgeholt; sehr viel Rückstand wird verworfen.
- Tk zeichnet je Bild das Rechteck neu, das alle Änderungen umschließt (samt allem, was darin liegt). Deshalb bewegt
  sich jedes Bild nur, was nah beieinander liegt (Ente, Bugwelle, Hall-Ringe); die langsamen Dinge (Schilf, Seerosen,
  Wellen, Glut, Funken, Modulation) rücken in eigenen Takten weiter, gegeneinander versetzt, damit nie alles im selben
  Bild neu gezeichnet wird. Bis 11.01 wurde jedes Bild der ganze Schirm neu gezeichnet; am Gerät kam der X-Server
  (Xorg, wartet in dma_fence_default_wait) dabei immer wieder 2 s nicht nach – die Ente sprang zentimeterweit.
- Läuft Musik, hat der Ton Vorrang: dann nur 15 statt 25 Bilder pro Sekunde (die Geschwindigkeit bleibt gleich).
- Ruhig = Stille, Bewegung = Musik (seit 11.74): Ohne Musik läuft die Szene nur mit RUHE_TEMPO (die Ente treibt kaum
  merklich, das Schilf steht fast), Effekt-Bilder (Hall-Ringe, Delay-Pulse, Modulation, Funken) gibt es nur, wenn
  etwas klingt. Kommt Musik, wird alles in gut einer Sekunde wieder lebendig – so sieht man auf einen Blick, ob Ton läuft.

Reine Rechnung (ohne Tk) für Tests: Uhr, ente().
"""
import math
import random

from .zeichen import P, _mix

BILD_S = 0.040            # 25 Bilder/s im Übergang (Musik kommt oder geht, die Glut klingt aus)
BILD_S_STILL = 0.083      # 12 Bilder/s, wenn es ganz still ist und die Szene nur sacht treibt (läuft auf 0,15facher
                          # Geschwindigkeit – 12 Bilder davon sind so fein wie 80 mit Musik). Die Wache maß im Leerlauf
                          # ~18 % eines Kerns fürs Mischpult, fast alles Ruhebild bei 25 Bildern/s (Dez. 2026)
BILD_S_TON = 0.066        # 15 Bilder/s, wenn Musik läuft – der Ton hat Vorrang
SCHRITT_MAX = 0.08        # so viel Animationszeit darf ein Bild höchstens vorrücken (s)
NACHHOL = 1.5             # verpasste Zeit wird mit höchstens dieser Geschwindigkeit nachgeholt
NACHHOL_MAX = 4.0         # mehr Rückstand wird nicht nachgeholt (Bild war weg, langer Hänger)

RUHE_TEMPO = 0.15         # so schnell läuft die Szene ohne Musik (1 = mit Musik)
TEMPO_WEICH = 1.2         # Zeitkonstante (s) für den Übergang still ↔ Musik
WASSER = "#122019"


class Uhr:
    """Animationszeit aus der echten Zeit – ohne Sprünge, wenn ein Bild zu spät kommt."""

    def __init__(self, jetzt):
        self.echt0 = jetzt
        self.letzt = jetzt
        self.ta = 0.0
        self.dt = 0.0

    def schritt(self, jetzt):
        dt = max(0.0, jetzt - self.letzt)
        self.letzt = jetzt
        rueck = (jetzt - self.echt0) - self.ta
        if rueck > NACHHOL_MAX:                       # zu viel verpasst: nicht im Zeitraffer nachholen, einfach weiter
            self.echt0 = jetzt - self.ta - min(dt, SCHRITT_MAX)
            rueck = min(dt, SCHRITT_MAX)
        s = max(0.0, min(rueck, SCHRITT_MAX, dt * NACHHOL))
        self.ta += s
        self.dt = s
        return self.ta


def ente(ta, W, H):
    """Lage der Ente zur Animationszeit ta: (x, y, wendung −1…1). Wendung läuft weich durch 0 (die Ente dreht sich)."""
    tx, ty, trx, try_ = W / 2, H * 0.72, W * 0.40, H * 0.13
    x = tx + math.sin(ta * 0.11) * trx * 0.62
    y = ty - try_ * 0.05 + 2 * math.sin(ta * 1.7)
    k = max(-1.0, min(1.0, math.cos(ta * 0.11) * 5))
    return x, y, k


class Teich:
    """Hält alle Figuren des Ruhebilds auf dem Canvas und führt sie nach."""

    # Takte der langsamen Gruppen: (Periode s, Versatz s) – versetzt, damit nie alle im selben Bild dran sind
    TAKTE = {"glut": (0.5, 0.0), "spiegel": (0.25, 0.042), "rosen": (0.5, 0.083), "schilf_l": (0.25, 0.125),
             "schilf_r": (0.25, 0.167), "mod": (0.25, 0.104), "funken": (0.083, 0.02)}

    def __init__(self, W, H, saat=7):
        self.W, self.H = W, H
        self.ids, self.stand, self.gruppen = {}, {}, {}
        self.uhr = None
        self.glow = 0.0
        self.g_bild = 0.0                             # Glut, wie sie gerade gezeichnet ist (in Stufen)
        self.ringe, self.pulse, self.funken, self.bugwellen = {}, {}, {}, {}    # Platz → Teilchen (…, geboren)
        self.kristall = 0.0
        self.letzter_ring = self.letzter_puls = self.letzte_welle = -99.0
        self.puls_n = 0
        self.ente_x = W / 2
        self.lauf = RUHE_TEMPO                        # wie schnell die Szene gerade läuft (RUHE_TEMPO … 1)
        self.ts = 0.0                                 # Szenen-Zeit: läuft ohne Musik langsamer (aus der Animationszeit)
        self.ops = 0                                  # Tk-Aufrufe (für Messungen und Tests)
        self.zufall = random.Random()
        rnd = random.Random(saat)
        self.blaetter = [(rnd.uniform(-0.85, 0.85), rnd.uniform(-0.55, 0.55), rnd.uniform(0.7, 1.25), rnd.uniform(0, 6.28),
                          i == 1) for i in range(6)]

    # ---------------- Figuren anlegen / nachführen ----------------

    def _f(self, cv, k, art, pts, **opt):
        pts = tuple(int(round(v)) for v in pts)
        i = self.ids.get(k)
        if i is None:
            self.ids[k] = getattr(cv, "create_" + art)(*pts, **opt)
            self.stand[k] = (pts, dict(opt))
            self.ops += 1
            return
        alt_p, alt_o = self.stand[k]
        if pts != alt_p:
            cv.coords(i, *pts)
            self.ops += 1
        diff = {s: v for s, v in opt.items() if alt_o.get(s) != v}
        if diff:
            cv.itemconfig(i, **diff)
            alt_o.update(diff)
            self.ops += 1
        self.stand[k] = (pts, alt_o)

    def _weg(self, cv, k, art, n=4, **opt):
        """Figur verstecken (Pool-Platz frei). Gibt es sie noch nicht, wird sie versteckt angelegt (Stapelfolge)."""
        i = self.ids.get(k)
        if i is None:
            return self._f(cv, k, art, (0,) * n, state="hidden", **opt)
        if self.stand[k][1].get("state") != "hidden":
            cv.itemconfig(i, state="hidden")
            self.stand[k][1]["state"] = "hidden"
            self.ops += 1

    @staticmethod
    def _platz(pool, n, eintrag):
        """Neues Teilchen auf einen freien, festen Platz legen (der älteste weicht, wenn alles voll ist). Feste Plätze:
        ein Teilchen behält seine Figur, solange es lebt – nichts springt von Platz zu Platz."""
        frei = [i for i in range(n) if i not in pool]
        if not frei:
            alt = min(pool, key=lambda i: pool[i][-1])
            frei = [alt]
        pool[frei[0]] = eintrag

    def _dran(self, name, ta):
        """Ist die langsame Gruppe in diesem Bild dran? → ihre (gerasterte) Zeit, sonst None."""
        per, vers = self.TAKTE[name]
        tq = math.floor((ta + vers) / per) * per - vers
        if self.gruppen.get(name) == tq:
            return None
        self.gruppen[name] = tq
        return tq

    def gueltig(self, cv):
        """Wurde der Canvas zwischendurch geleert (andere Seite)? Dann alles neu anlegen."""
        if not self.ids:
            return True
        try:
            return cv.type(next(iter(self.ids.values()))) is not None
        except Exception:
            return False

    # ---------------- ein Bild ----------------

    def bild(self, cv, jetzt, lvl=0.0, kinds=(), names=(), frozen=False, tiefe=0.0, info="", fonts=None, tempo=None, musik=None):
        """Ein Bild: rückt die Zeit vor und führt nur nach, was sich bewegt. Gibt die Animationszeit zurück.
        musik: läuft gerade Musik? (None = aus der Lautstärke lvl) – ohne Musik bewegt sich die Szene nur ganz sacht."""
        if not self.gueltig(cv):
            self.ids, self.stand, self.gruppen = {}, {}, {}
        if self.uhr is None:
            self.uhr = Uhr(jetzt)
        ta = self.uhr.schritt(jetzt)
        dt = self.uhr.dt
        W, H = self.W, self.H
        cx, cy = W / 2, H * 0.47
        tx, ty, trx, try_ = W / 2, H * 0.72, W * 0.40, H * 0.13
        self.glow += (lvl - self.glow) * (1 - math.exp(-dt / 0.35)) if dt > 0 else 0.0
        if self.glow < 0.004:
            self.glow = 0.0
        neu = not self.ids
        if musik is None:
            musik = lvl > 0.03
        ziel_lauf = 1.0 if musik else RUHE_TEMPO
        self.lauf += (ziel_lauf - self.lauf) * (1 - math.exp(-dt / TEMPO_WEICH)) if dt > 0 else 0.0
        if neu and not self.ts:
            self.lauf = ziel_lauf
        self.ts += dt * self.lauf
        ts = self.ts
        klingt = bool(musik) or self.glow > 0.02            # Effekt-Bilder nur, wenn etwas klingt

        # Glut im Hintergrund – atmet mit der Lautstärke (in Stufen, 2× pro Sekunde: sie füllt fast den ganzen Schirm)
        if self._dran("glut", ta) is not None or neu:
            # je Takt höchstens eine Stufe (0,05) – so wächst und schrumpft die Glut weich (≤ 3 px je Schritt)
            ziel = round(self.glow * 20) / 20
            self.g_bild = round(max(self.g_bild - 0.05, min(self.g_bild + 0.05, ziel)), 2)
            g = self.g_bild
            self._f(cv, "grund", "rectangle", (0, 0, W, H), fill=P["bg"], outline="")
            R = min(W, H) * (0.38 + 0.06 * g)
            for k in range(7, 0, -1):
                f = k / 7
                r = R * f
                self._f(cv, f"glut{k}", "oval", (cx - r * 1.4, cy - r, cx + r * 1.4, cy + r),
                        fill=_mix(P["bg"], "#5a2a0c", (1 - f) * (0.4 + 0.6 * g)), outline="")
        if neu:
            self._landschaft(cv, W, H, tx, ty, trx, try_)
        self._teich(cv, ts, W, H, tx, ty, trx, try_, neu)
        self._ringe(cv, ts, klingt and "reverb" in kinds, tiefe, ty, trx)
        self._pulse(cv, ts, klingt and "delay" in kinds, tempo, cx, cy)
        self._mod(cv, ts, klingt and "mod" in kinds, W, H, cy, neu)
        self._funken(cv, ts, dt * self.lauf, klingt and ("grain" in kinds or "other" in kinds), W, H, ty, neu)
        self._kristalle(cv, ta, dt, frozen, W, H, cx, cy, neu)
        # Schrift
        f = fonts or {}
        if info:
            self._f(cv, "info", "text", (W / 2, 30), text=info, font=f.get("small"), fill=P["gold"], state="normal")
        else:
            self._weg(cv, "info", "text", 2)
        nm = "  ·  ".join(dict.fromkeys(names))[:90]
        if nm:
            self._f(cv, "namen", "text", (W / 2, H - 46), text=nm, font=f.get("small"), fill=P["champ"], state="normal")
        else:
            self._weg(cv, "namen", "text", 2)
        self._f(cv, "hinweis", "text", (W / 2, H - 20), text="antippen oder Knopf drehen, um zurückzukehren",
                font=f.get("tiny"), fill=P["tx2"])
        return ta

    def takt_s(self, spielt):
        if spielt:
            return BILD_S_TON
        # ganz still: Tempo hat sich auf die Ruhe eingependelt und die Glut ist aus → seltener zeichnen
        if self.glow == 0.0 and abs(self.lauf - RUHE_TEMPO) < 0.01:
            return BILD_S_STILL
        return BILD_S

    # ---------------- Teile ----------------

    def _landschaft(self, cv, W, H, tx, ty, trx, try_):
        """Was still steht: Mond, Hügel, Wasser – einmal angelegt, nie wieder angefasst."""
        mx, my = W * 0.80, H * 0.18
        for k in range(5, 0, -1):
            self._f(cv, f"hof{k}", "oval", (mx - 18 - k * 9, my - 18 - k * 9, mx + 18 + k * 9, my + 18 + k * 9),
                    fill=_mix(P["bg"], "#3a3020", 0.10 * (6 - k)), outline="")
        self._f(cv, "mond", "oval", (mx - 18, my - 18, mx + 18, my + 18), fill="#e9dcb4", outline="")
        self._f(cv, "mond2", "oval", (mx - 6, my - 11, mx + 2, my - 3), fill="#d8c99c", outline="")
        for n, (farbe, hoehe, wellen, phase) in enumerate((("#1a1510", 0.50, 2.3, 0.4), ("#14110d", 0.56, 3.1, 1.7))):
            pts = [0, H]
            for xx in range(0, W + 40, 40):
                pts += [xx, H * hoehe - 26 * math.sin(xx / W * math.pi * wellen + phase) - 10 * math.sin(xx / 57.0)]
            pts += [W, H]
            self._f(cv, f"huegel{n}", "polygon", pts, fill=farbe, outline="")
        self._f(cv, "ufer", "oval", (tx - trx - 8, ty - try_ - 5, tx + trx + 8, ty + try_ + 5), fill="#1b1a12", outline="")
        self._f(cv, "wasser", "oval", (tx - trx, ty - try_, tx + trx, ty + try_), fill=WASSER, outline="")

    def _teich(self, cv, ta, W, H, tx, ty, trx, try_, neu):
        mx = W * 0.80
        t = self._dran("spiegel", ta)
        if t is not None or neu:
            t = ta if t is None else t
            self._f(cv, "mondspiegel", "oval", (mx - W * 0.5 + tx - 14, ty - try_ * 0.55, mx - W * 0.5 + tx + 14, ty - try_ * 0.55 + 6),
                    fill=_mix(WASSER, "#e9dcb4", round(0.35 + 0.1 * math.sin(t * 0.8), 2)), outline="")
            for k in range(4):                                       # leise Wellenlinien
                yy = ty - try_ * 0.3 + k * try_ * 0.22
                x0 = tx - trx * (0.55 - 0.08 * k) + 12 * math.sin(t * 0.4 + k)
                self._f(cv, f"welle{k}", "line", (x0, yy, x0 + trx * 0.35, yy), fill=_mix(WASSER, "#5a6a46", 0.35), width=1)
        t = self._dran("rosen", ta)
        if t is not None or neu:                                     # Seerosenblätter (eins mit Blüte), treiben ganz langsam
            t = ta if t is None else t
            for n, (bx, by, gr, ph, bluete) in enumerate(self.blaetter):
                x = tx + bx * trx * 0.9 + 6 * math.sin(t * 0.07 + ph)
                y = ty + by * try_ * 0.8 + 1.5 * math.sin(t * 0.3 + ph)
                rx, ry = 15 * gr, 6 * gr
                self._f(cv, f"blatt{n}", "oval", (x - rx, y - ry, x + rx, y + ry), fill="#2c4224", outline="#3a5530")
                self._f(cv, f"kerbe{n}", "polygon", (x, y, x + rx, y - ry * 0.5, x + rx, y + ry * 0.2), fill=WASSER, outline="")
                if bluete:
                    for w_ in range(5):
                        ang = w_ * 1.256 + t * 0.05
                        self._f(cv, f"bluete{n}_{w_}", "oval", (x - 4 + math.cos(ang) * 4, y - 6 + math.sin(ang) * 2,
                                                                 x + 4 + math.cos(ang) * 4, y + math.sin(ang) * 2),
                                fill="#e7a3b4", outline="")
                    self._f(cv, f"stempel{n}", "oval", (x - 2, y - 5, x + 2, y - 1), fill="#f0d070", outline="")
        for seite, name in ((-1, "schilf_l"), (1, "schilf_r")):    # Schilf links und rechts, wiegt sich
            t = self._dran(name, ta)
            if t is None and not neu:
                continue
            t = ta if t is None else t
            for k in range(7):
                bx = tx + seite * (trx - 10 + k * 7)
                wiegen = 4 * math.sin(t * 0.9 + k * 0.7 + seite)
                hoch = 46 + 14 * ((k * 37) % 5)
                self._f(cv, f"{name}{k}", "line", (bx, ty + 6, bx + wiegen, ty - hoch), fill="#4a4426", width=2)
                if k % 2 == 0:
                    self._f(cv, f"{name}k{k}", "oval", (bx + wiegen - 3, ty - hoch - 5, bx + wiegen + 3, ty - hoch + 12),
                            fill="#5a3a1c", outline="")
        # Die Ente: jedes Bild, aus der Animationszeit; wendet weich (dreht sich durch), wippt
        ex, ey, k_ = ente(ta, W, H)
        self.ente_x = ex
        ex, ey = round(ex), round(ey)                # ein gemeinsamer Ankerpunkt: die Teile zittern nicht gegeneinander
        # Bugwelle: alle 0,35 s ein kleines V an der Stelle hinter der Ente, das 3 s lang aufgeht und verblasst
        if ta - self.letzte_welle > 0.35:
            self.letzte_welle = ta
            self._platz(self.bugwellen, 10, (ex - k_ * 24, ey + 6, ta))
        self.bugwellen = {n: b for n, b in self.bugwellen.items() if ta - b[2] < 3.0}
        for n in range(10):
            if n in self.bugwellen:
                px, py, tt_ = self.bugwellen[n]
                alt_ = (ta - tt_) / 3.0
                br = 6 + alt_ * 26
                self._f(cv, f"bug{n}", "line", (px - br, py + alt_ * 3, px, py, px + br, py + alt_ * 3),
                        fill=_mix("#5a6a46", WASSER, round(alt_ * 12) / 12), width=1, state="normal")
            else:
                self._weg(cv, f"bug{n}", "line", 6, fill="", width=1)
        hx, hy = ex + k_ * 16, ey - 22 + 1.5 * math.sin(ta * 0.9)
        self._f(cv, "e_spiegel", "oval", (ex - 24, ey + 4, ex + 24, ey + 10), fill="#0e1813", outline="")
        self._f(cv, "e_koerper", "oval", (ex - 22, ey - 14, ex + 20, ey + 8), fill="#e8dcbc", outline="")
        self._f(cv, "e_schwanz", "polygon", (ex - k_ * 22, ey - 6, ex - k_ * 30, ey - 14, ex - k_ * 18, ey - 2), fill="#e8dcbc", outline="")
        self._f(cv, "e_fluegel", "oval", (ex - k_ * 6 - 8, ey - 10, ex - k_ * 6 + 10, ey - 1), fill="#d6c79f", outline="")
        self._f(cv, "e_kopf", "oval", (hx - 9, hy - 9, hx + 9, hy + 9), fill="#e8dcbc", outline="")
        self._f(cv, "e_schnabel", "polygon", (hx + k_ * 7, hy - 1, hx + k_ * 17, hy + 2, hx + k_ * 7, hy + 4), fill="#e79a3a", outline="")
        self._f(cv, "e_auge", "oval", (hx + k_ * 3 - 1.6, hy - 4, hx + k_ * 3 + 1.6, hy - 1), fill="#1a1410", outline="")

    def _ringe(self, cv, ta, an, tiefe, ty, trx):
        """Hall: Kreise auf dem Wasser, dort, wo die Ente schwimmt (bleiben nah bei ihr)."""
        if an:
            if ta - self.letzter_ring > 1.6 - 0.9 * tiefe:
                self.letzter_ring = ta
                self._platz(self.ringe, 10, (0.6 + 0.8 * tiefe, self.ente_x, ta))
        self.ringe = {n: r for n, r in self.ringe.items() if (ta - r[2]) / (4.0 * r[0]) < 1}
        for n in range(10):
            if n in self.ringe:
                life, x, born = self.ringe[n]
                age = (ta - born) / (4.0 * life)
                r = 10 + age * trx * 0.3 * life
                self._f(cv, f"ring{n}", "oval", (x - r, ty - r * 0.28, x + r, ty + r * 0.28),
                        outline=_mix("#8a7a4a", "#16211a", round(age * 16) / 16), width=1, state="normal")
            else:
                self._weg(cv, f"ring{n}", "oval", outline="", width=1)

    def _pulse(self, cv, ta, an, tempo, cx, cy):
        """Delay: Lichtpulse im Takt, die verblassen."""
        beat = 60.0 / (tempo or 100)
        if an and ta - self.letzter_puls > beat:
            self.letzter_puls = ta
            self.puls_n += 1
            self._platz(self.pulse, 3, (self.puls_n, ta))
        self.pulse = {n: p for n, p in self.pulse.items() if ta - p[1] < beat * 3}
        for n in range(3):
            for e in range(4):
                k = f"puls{n}_{e}"
                if n in self.pulse:
                    nr, born = self.pulse[n]
                    age = (ta - born - e * beat * 0.5) / (beat * 0.9)
                    if 0 <= age < 1:
                        side = -1 if (nr + e) % 2 else 1
                        px = cx + side * (60 + e * 70)
                        r = 6 + age * 20
                        self._f(cv, k, "oval", (px - r, cy - r, px + r, cy + r),
                                outline=_mix(P["gold2"], P["bg"], round((age * 0.6 + e * 0.12) * 16) / 16), width=2, state="normal")
                        continue
                self._weg(cv, k, "oval", outline="", width=2)

    def _mod(self, cv, ta, an, W, H, cy, neu):
        """Modulation: drei langsam schwingende Linien über dem Teich (eigener Takt, 4× pro Sekunde, ≤ 3 px je Schritt)."""
        t = self._dran("mod", ta)
        if t is None and not neu:
            return
        for k in range(3):
            if not an:
                self._weg(cv, f"mod{k}", "line", 4, fill="", width=2, smooth=True)
                continue
            pts = []
            amp = 18 + 10 * k
            for xx in range(int(W * 0.12), int(W * 0.88) + 1, 40):
                pts += [xx, cy + H * 0.28 + math.sin(xx / 70.0 + t * (0.18 + 0.05 * k) + k) * amp]
            self._f(cv, f"mod{k}", "line", pts, fill=_mix(P["purple"], P["bg"], 0.3 + 0.2 * k), width=2, smooth=True, state="normal")

    FUNKEN_MAX = 24

    def _funken(self, cv, ta, dt, an, W, H, ty, neu):
        """Granular / Textur: Funken steigen rund um die Ente aus dem Teich auf (Zeit-basiert, eigener Takt 12× pro
        Sekunde; nah bei der Ente, damit Tk nicht jedes Mal den halben Schirm neu zeichnen muss)."""
        if an:
            rate = 2.0 + 6.0 * self.glow
            if self.zufall.random() < rate * dt and len(self.funken) < self.FUNKEN_MAX:
                self._platz(self.funken, self.FUNKEN_MAX,
                            (self.ente_x + self.zufall.uniform(-W * 0.14, W * 0.14), ty + self.zufall.uniform(-10, 10),
                             self.zufall.uniform(-4, 4), self.zufall.uniform(12, 22), self.zufall.uniform(3.5, 6.0),
                             self.zufall.uniform(0, 6.28), ta))
        t = self._dran("funken", ta)
        if t is None and not neu:
            return
        t = ta if t is None else t
        self.funken = {n: f for n, f in self.funken.items() if t - f[6] < f[4]}
        for n in range(self.FUNKEN_MAX):
            k = f"funke{n}"
            if n in self.funken:
                x0, y0, vx, vy, leben, ph, born = self.funken[n]
                age = max(0.0, t - born)
                x = x0 + vx * age + 5 * math.sin(age * 1.3 + ph)
                y = y0 - vy * age
                hell = max(0.0, 1 - age / leben)
                self._f(cv, k, "oval", (x - 2, y - 2, x + 2, y + 2), fill=_mix(P["bg"], "#ffb347", round(hell * 12) / 12),
                        outline="", state="normal")
            else:
                self._weg(cv, k, "oval", fill="", outline="")

    def _kristalle(self, cv, ta, dt, frozen, W, H, cx, cy, neu):
        """Freeze: Kristalle wachsen aus den Ecken (Zeit-basiert, in gut 6 s, jedes Bild ein Stück)."""
        self.kristall = min(1.0, self.kristall + 0.15 * dt) if frozen else max(0.0, self.kristall - 0.15 * dt)
        L = round(self.kristall, 3)
        if L == getattr(self, "_kristall_bild", None) and not neu:     # steht still (ganz da oder ganz weg): nichts tun
            return
        self._kristall_bild = L
        for e, (ox, oy) in enumerate(((0, 0), (W, 0), (0, H), (W, H))):
            base = math.atan2(cy - oy, cx - ox)
            for k in range(7):
                schl = f"kr{e}_{k}"
                if L <= 0:
                    for s in ("", "a", "b"):
                        self._weg(cv, schl + s, "line", fill="", width=1)
                    continue
                ang = base + (k - 3) * 0.16
                ln = (60 + 24 * (k % 3)) * L * 2.2
                ex, ey = ox + math.cos(ang) * ln, oy + math.sin(ang) * ln
                col = _mix(P["bg"], P["ice"], 0.18 + 0.32 * L)
                self._f(cv, schl, "line", (ox, oy, ex, ey), fill=col, width=2, state="normal")
                mx, my = ox + math.cos(ang) * ln * 0.6, oy + math.sin(ang) * ln * 0.6
                for s, s2 in (("a", -0.6), ("b", 0.6)):
                    self._f(cv, schl + s, "line", (mx, my, mx + math.cos(ang + s2) * ln * 0.25, my + math.sin(ang + s2) * ln * 0.25),
                            fill=col, width=1, state="normal")
