# -*- coding: utf-8 -*-
"""
ZynSimple – die gemeinsame „Was spielt gerade“-Leiste oben im Mischpult (52 px bei 800 × 480, wie in jeder App)

Felder (Daten aus zyngemeinsam.zustand, hier nur gezeichnet):
  ▶/■ · Tempo · Takt-Quelle als Wort und Farbe („TR-8S · Takt kommt“ / rot „TR-8S? · kein Takt!“) ·
  Handpan → Streichfett (zwei Lämpchen) · Tonart · Ton-Pegel (fällt der Ton aus: das ganze Feld rot „KEIN TON“) ·
  CPU/°C · Schloss (Auftritts-Modus) · ⋯
Antippen: Takt oder Handpan → MIDI-Weg · Ton/CPU → Bühnen-Check · Schloss = Auftritts-Modus (wie bisher „🔒“:
tippen = an, lang drücken = aus) · ⋯ = Mehr.
Ohne gemeinsame Bibliothek (API 2) bleibt die Leiste weg – das Mischpult sieht dann aus wie vorher.

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt LeisteBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche. Nichts hier wartet: zustand() liest nur Speicher und kleine Dateien.
"""

import logging
import time

from .zeichen import FLOOR, P

log = logging.getLogger("zynsimple")

FARBE = {"gruen": P["emerald"], "rot": P["rose"], "gelb": "#f5d90a", "gold": P["gold"], "violett": P["purple"],
         "matt": P["tx2"], "text": P["champ"], "glut": P["gold"], "orange": "#ff9000", "aus": "#3a2e24"}
GRUND = {"gruen": "#16301f", "rot": "#3a1218", "gelb": "#33300c", "gold": "#2a2014", "violett": "#2a1630", "matt": P["card"],
         "text": P["card"]}


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(x))) for x in rgb[:3])


class LeisteBaustein:
    """„Was spielt gerade“-Leiste über dem Mischer."""

    def _zg2(self, name):
        try:
            from . import zg
            return zg.modul(name, 2)
        except Exception:
            return None

    def _leiste_h(self):
        """Höhe der Leiste (0 = keine: Bibliothek fehlt)."""
        if self._zg2("zustand") is None:
            return 0
        _, H = self._geom()
        return max(40, int(round(H * 52 / 480)))

    def _leiste_melden(self):
        """Was nur das Mischpult weiß, an die Leiste melden (Tempo, Tonart, Pegel der Summe, spielt)."""
        zs = self._zg2("zustand")
        if zs is None:
            return
        d = self.data or {}
        zs.melden("tempo", d.get("tempo") or None)
        try:
            from . import helfer
            ta = self.settings.get("tonart")
            zs.melden("tonart", helfer.tonart_name(ta) if ta not in (None, "", "aus") else None)
        except Exception:
            zs.melden("tonart", None)
        main = next((s for s in self.strips if s.get("kind") == "main"), None)
        m = (main or {}).get("meter") or [FLOOR] * 4
        db = max(m[0], m[1])
        zs.melden("pegel", max(0.0, min(1.0, (db - FLOOR) / -FLOOR)))
        zs.melden("spielt", db > -50)
        sys_ = d.get("sys") or {}
        zs.melden("ton", False if sys_.get("jack") is False or d.get("ton_weg") else True)
        self._eingang_wache(zs)

    def _eingang_wache(self, zs):
        """Soundkarten-Eingang zu (Eingangswahl „No Select“, Capture aus, Pegel 0)? Ab 20 s nach dem Start, dann alle
        5 min nachsehen (amixer im Faden, nie hier) – Meldung in der Leiste, antippen = Bühnen-Check → Eingang.
        Dreht nie selbst auf. Dazu: Fußschalter, der wegen Flattern ruht (extras._flattert), einmal melden."""
        import time as _t
        x = getattr(self.bridge, "extras", None)
        fm = getattr(x, "fuss_meldung", None) if x is not None else None
        if fm:
            x.fuss_meldung = None
            self._flash(fm)
        jetzt = _t.monotonic()
        start = self.__dict__.setdefault("_ew_start", jetzt)
        if jetzt - start < 20 or jetzt - self.__dict__.get("_ew_zeit", -999.0) < 300:
            st = self.__dict__.get("_ew_stand")
            if st is not None:
                self._ew_stand = None
                if st.get("zu"):
                    self._ew_zu = True
                    zs.melden("meldung", "Soundkarten-Eingang zu – antippen", dauer=310)
                    log.warning("ZynSimple: " + st.get("satz", "Soundkarten-Eingang zu"))
                elif getattr(self, "_ew_zu", False):
                    self._ew_zu = False
                    zs.vergessen("meldung")
            return
        self._ew_zeit = jetzt
        from . import dauertest
        sk = self._zg2("soundkarte")
        if sk is None or dauertest.aktiv():
            return

        def arbeit():
            try:
                self._ew_stand = sk.pruefen(sk.eingang_stand())
            except Exception as e:
                log.debug(f"Soundkarten-Wache: {e}")
        import threading
        threading.Thread(target=arbeit, name="zs-eingang-wache", daemon=True).start()

    def _leiste_felder(self):
        zs = self._zg2("zustand")
        if zs is None:
            return []
        try:
            self._leiste_melden()
            return zs.zustand("Mischpult")
        except Exception as e:
            log.debug(f"Leiste: {e}")
            return []

    def _leiste_sig(self, felder):
        teile = []
        for f in felder:
            w = f.get("wert")
            if f["feld"] == "ton" and isinstance(w, float):
                w = round(w * 10)
            elif f["feld"] == "takt":
                w = None
            teile.append((f["feld"], f["text"], f["unter"], f["farbe"], f["wichtig"], repr(w)))
        return tuple(teile)

    def draw_leiste(self, y0=0):
        """Die Leiste zeichnen (Tag „leiste“) und ihre Knöpfe in self.hits eintragen."""
        cv = self.canvas
        h = self._leiste_h()
        if not h:
            return
        cv.delete("leiste")
        self.hits = [x for x in self.hits if x[4] not in ("leiste", "lock") or x[6] == "unten"]
        felder = self._leiste_felder()
        self._leiste_stand = (self._leiste_sig(felder), time.monotonic())
        if not felder:
            return
        W, _ = self._geom()
        f = {x["feld"]: x for x in felder}
        tg = ("leiste",)
        cv.create_rectangle(0, y0, W, y0 + h, fill="#0f0c0a", outline="", tags=tg)
        cv.create_line(6, y0 + h - 1, W - 6, y0 + h - 1, fill=P["line"], tags=tg)
        pad = 4
        y1, y2 = y0 + pad, y0 + h - pad - 1
        ym = (y1 + y2) / 2
        breiten = {"start": 0.065, "tempo": 0.085, "takt": 0.14, "midi": 0.27, "tonart": 0.10, "ton": 0.12,
                   "last": 0.075, "schloss": 0.06, "mehr": 0.05}
        x = pad

        def platz(name):
            nonlocal x
            w = W * breiten[name]
            r = (x, y1, x + w - pad, y2)
            x += w
            return r

        def hit(r, feld, art="leiste"):
            self.hits.append((r[0], r[1], r[2], r[3], art, None, feld))

        # ▶ / ■
        r = platz("start")
        s = f.get("start", {})
        an = bool(s.get("wert"))
        self.rrect(*r, 10, fill=GRUND["gruen"] if an else P["card"], outline=P["emerald"] if an else P["line"], width=2, tags=tg)
        cv.create_text((r[0] + r[2]) / 2, ym, text="▶" if an else "■", font=self.f_big,
                       fill=P["emerald"] if an else P["tx2"], tags=tg)
        # Tempo
        r = platz("tempo")
        t = f.get("tempo", {})
        cv.create_text((r[0] + r[2]) / 2, ym, text=t.get("text", "–"), font=self.f_big, fill=P["gold2"], tags=tg)
        hit(r, "tempo")
        # Takt-Quelle
        r = platz("takt")
        tk = f.get("takt", {})
        fa = tk.get("farbe", "matt")
        self.rrect(*r, 10, fill=GRUND.get(fa, P["card"]), outline=FARBE.get(fa, P["line"]), width=2, tags=tg)
        cv.create_text((r[0] + r[2]) / 2, ym - h * 0.14, text=self._clip_text(tk.get("text", ""), r[2] - r[0] - 6, self.f_small),
                       font=self.f_small, fill=FARBE.get(fa, P["champ"]), tags=tg)
        cv.create_text((r[0] + r[2]) / 2, ym + h * 0.2, text=self._clip_text(tk.get("unter", ""), r[2] - r[0] - 6, self.f_tiny),
                       font=self.f_tiny,
                       fill=FARBE.get(fa, P["tx2"]) if fa == "rot" else P["champ"], tags=tg)
        hit(r, "takt")
        # Handpan → Streichfett
        r = platz("midi")
        m = f.get("midi")
        self.rrect(*r, 10, fill=P["card"], outline=P["line"], tags=tg)
        if m and isinstance(m.get("wert"), dict):
            (qn, qf, qrgb), (zn, zf, zrgb) = m["wert"]["quelle"], m["wert"]["ziel"]
            w = r[2] - r[0]
            lr = max(4, h * 0.13)
            for k, (name, farbe, rgb) in enumerate(((qn, qf, qrgb), (zn, zf, zrgb))):
                cx = r[0] + 10 + lr + k * w * 0.55
                cv.create_oval(cx - lr, ym - lr, cx + lr, ym + lr, fill=_hex(rgb) if farbe != "aus" else FARBE["aus"],
                               outline="", tags=tg)
                ende = (r[0] + w * 0.5 - 10) if k == 0 else (r[2] - 6)      # bis zum Pfeil bzw. bis zum Rand
                platz_n = ende - (cx + lr + 4)
                fn = self.f_small if self._textbreite(name, self.f_small) <= platz_n else self.f_tiny   # lange Namen kleiner
                cv.create_text(cx + lr + 4, ym, anchor="w", text=self._clip_text(name, platz_n, fn),
                               font=fn,
                               fill=P["rose"] if farbe == "rot" else P["champ"], tags=tg)
            cv.create_text(r[0] + w * 0.5, ym, text="→", font=self.f_small, fill=P["gold"], tags=tg)
        hit(r, "midi")
        # Tonart (+ Meldung auf eigenem Platz darunter)
        r = platz("tonart")
        ta = f.get("tonart")
        me = f.get("meldung")
        if ta:
            cv.create_text((r[0] + r[2]) / 2, ym - (h * 0.14 if me else 0), text=self._clip_text(ta["text"], r[2] - r[0], self.f_mid),
                           font=self.f_mid, fill=P["champ"], tags=tg)
        if me:
            cv.create_text((r[0] + r[2]) / 2, ym + h * 0.22, text=self._clip_text(me["text"], r[2] - r[0], self.f_tiny),
                           font=self.f_tiny, fill=P["gold"], tags=tg)
            if getattr(self, "_ew_zu", False):
                hit(r, "eingang")
        # Ton (bei Ausfall zusammen mit CPU ein großes rotes Feld)
        r_ton = platz("ton")
        r_last = platz("last")
        to = f.get("ton", {})
        if to.get("text") == "KEIN TON":
            r = (r_ton[0], r_ton[1], r_last[2], r_ton[3])
            self.rrect(*r, 10, fill=P["rose"], outline=P["gold2"], width=2, tags=tg)
            cv.create_text((r[0] + r[2]) / 2, ym, text="KEIN TON", font=self.f_big, fill="#ffffff", tags=tg)
            hit(r, "ton")
        else:
            r = r_ton
            self.rrect(*r, 10, fill=P["card"], outline=P["line"], tags=tg)
            p = to.get("wert")
            n = 8
            bw = (r[2] - r[0] - 50) / n
            for k in range(n):
                hk = (r[3] - r[1] - 12) * (0.35 + 0.65 * (k + 1) / n)
                an = isinstance(p, float) and p >= (k + 1) / n
                farbe = (P["emerald"] if k < 6 else "#f5d90a") if an else "#3a2e24"
                bx = r[0] + 6 + k * bw
                cv.create_rectangle(bx, r[3] - 6 - hk, bx + bw - 2, r[3] - 6, fill=farbe, outline="", tags=tg)
            cv.create_text(r[2] - 6, ym, anchor="e", text="Ton", font=self.f_small, fill=P["champ"], tags=tg)
            hit(r, "ton")
            la = f.get("last", {})
            r = r_last
            cv.create_text((r[0] + r[2]) / 2, ym - h * 0.14, text=self._clip_text(la.get("text", ""), r[2] - r[0] - 4, self.f_small),
                           font=self.f_small,
                           fill=FARBE.get(la.get("farbe"), P["champ"]), tags=tg)
            cv.create_text((r[0] + r[2]) / 2, ym + h * 0.2, text=self._clip_text(la.get("unter", ""), r[2] - r[0] - 4, self.f_tiny),
                           font=self.f_tiny, fill=P["tx2"], tags=tg)
            hit(r, "last")
        # Schloss = Auftritts-Modus (tippen = an, lang = aus – derselbe Knopf wie unten)
        r = platz("schloss")
        sc = f.get("schloss", {})
        an = bool(sc.get("wert"))
        self.rrect(*r, 10, fill=P["purple"] if an else P["card"], outline=P["purple"], width=2, tags=tg)
        cv.create_text((r[0] + r[2]) / 2, ym, text="🔒" if an else "🔓", font=self.f_mid, fill="#ffffff" if an else P["purple"],
                       tags=tg)
        self.hits.append((r[0], r[1], r[2], r[3], "lock", None, "leiste"))
        self._anchor(r[0], r[1], r[2], r[3], "🔒 Auftritts-Modus: tippen = an (keine Updates, nichts im Hintergrund) · lang = aus", "down")
        # ⋯
        r = platz("mehr")
        cv.create_text((r[0] + r[2]) / 2, ym, text="⋯", font=self.f_big, fill=P["gold"], tags=tg)
        hit(r, "mehr")
        self._anchor(0, y0, W * 0.5, y0 + h, "Was spielt gerade: Takt-Quelle, Handpan → Streichfett (antippen = MIDI-Weg), "
                     "Ton, Rechner (antippen = Bühnen-Check)", "down")

    def _leiste_pflegen(self):
        """Aus update_dynamic: höchstens 1×/s nachsehen und nur neu zeichnen, wenn sich etwas geändert hat."""
        if self.mode != "mix" or not self._leiste_h():
            return
        alt = getattr(self, "_leiste_stand", None)
        jetzt = time.monotonic()
        if alt and jetzt - alt[1] < 1.0:
            return
        felder = self._leiste_felder()
        sig = self._leiste_sig(felder)
        mw = self._zg2("midiweg")
        if mw is not None:
            try:
                mw.aktivitaet_schreiben(app="Mischpult")
                self.midiweg_abgleichen()
            except Exception:
                pass
        if alt and sig == alt[0]:
            self._leiste_stand = (sig, jetzt)
            return
        try:
            self.draw_leiste(0)
            for it in tuple(getattr(self, "warn_items", ()) or ()) + tuple(self.tip_items):
                self.canvas.tag_raise(it)
        except Exception as e:
            log.debug(f"Leiste zeichnen: {e}")

    def leiste_tippen(self, feld):
        if feld == "takt":
            return self.open_midiweg(fokus="takt")       # gleich auf dem großen Takt-Schalter
        if feld == "midi":
            return self.open_midiweg()
        if feld in ("ton", "last"):
            return self.open_buehnencheck()
        if feld == "eingang":                            # „Soundkarten-Eingang zu – antippen“
            self.open_buehnencheck(starten=False)
            return self.bc_eingang_druck("bc_eingang", None) if self.mode == "buehnencheck" else None
        if feld == "tempo":
            return self._flash("Tempo: TEMPO-Taste oder TAP unten tippen · Takt-Quelle: Takt-Feld antippen → Takt-Schalter")
        if feld == "mehr":
            return self.open_more()
