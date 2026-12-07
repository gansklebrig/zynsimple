# -*- coding: utf-8 -*-
"""
ZynSimple – Zeichen-Helfer und Farben

Die Glut-Farben (P, ohne Blau), Farbmischung und die kleinen Zeichen-Helfer, die alle Seiten benutzen:
abgerundete Rechtecke, Knöpfe, Hilfe-Anker, Erklär-Blasen, Text kürzen, Kachel-Knöpfe und die kurze Meldung oben.

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt ZeichenBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren.
"""

FLOOR = -60.0

# Glamouröse Palette: tiefes Schwarz, Champagner, Gold, Rosé – kein Blau
P = {
    "bg": "#0b0908", "card": "#16120f", "card2": "#1f1915", "line": "#2e261f",
    "gold": "#e8b04a", "gold2": "#ffd98a", "gold_dim": "#7a5a26", "champ": "#f3e9d8", "tx2": "#a69a8a",
    "rose": "#e0445e", "solo": "#f5d48a", "emerald": "#34c78a", "ice": "#f4efe6", "purple": "#a855c9",
    "black": "#000000",
}
KIND_COL = {"reverb": "#e8b04a", "delay": "#ffcf5a", "comp": "#c9a27a", "eq": "#d98b5f", "other": "#a855c9"}


def _mix(c1, c2, f):
    f = max(0.0, min(1.0, f))
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a[k] + (b[k] - a[k]) * f) for k in range(3))


_SCHMAL = set("iIjl1.,:;!·'|")
_HALB = set(" ()[]-–+frt*\"")
_BREIT = set("mwMW0%★→▶■●✓⇄")


def _schaetzen(text, font):
    """Breite ohne Tk schätzen (Audiowide bei 96 dpi, je Punkt: schmal 0,35 · halb 0,7 · klein 0,9 · groß 1,1 · breit 1,3)."""
    pt = abs(font[1]) if font and len(font) > 1 else 10
    if font and "DejaVu" in str(font[0]):
        pt *= 0.88                                     # DejaVu ist schmaler als Audiowide
    b = 0.0
    for c in text:
        b += 1.8 if ord(c) >= 0x1F000 else 0.35 if c in _SCHMAL else 0.7 if c in _HALB else 1.3 if c in _BREIT else 1.1 if (c.isupper() or c.isdigit() or ord(c) > 0x2000) else 0.9
    return b * pt


class ZeichenBaustein:
    """Zeichen-Helfer und Farben."""

    def rrect(self, x0, y0, x1, y1, r=8, **kw):
        r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
        pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1,
               x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
        return self.canvas.create_polygon(pts, smooth=True, **kw)

    def _button(self, x, y, w, h, text, enabled, art, cid, extra, fill=None, fg=None, font=None, outline=None, r=8):
        self.rrect(x, y, x + w, y + h, r, fill=fill or P["card2"], outline=outline or "", width=1)
        f = font or self.f_mid
        text = str(text).strip()
        if text and "\n" not in text and self._textbreite(text, f) > w - 8:
            # passt nicht: erst kleinere Schrift, dann „…“ (schmale Knöpfe unten, Emoji sind je nach Schrift breiter)
            kleiner = [g for g in (self.f_small, self.f_tiny) if abs(g[1]) < abs(f[1])]
            f = next((g for g in kleiner if self._textbreite(text, g) <= w - 8), kleiner[-1] if kleiner else f)
            text = self._clip_text(text, w - 8, f)
        self.canvas.create_text(x + w / 2, y + h / 2, text=text, font=f, justify="center",
                                fill=(fg or P["champ"]) if enabled else P["tx2"])
        if enabled:
            self.hits.append((x, y, x + w, y + h, art, cid, extra))

    def _anchor(self, x0, y0, x1, y1, text, side="in"):
        """Merkt sich ein Bedienelement für die Hilfe-Ansicht (?)."""
        self.help_anchors.append((x0, y0, x1, y1, text, side))

    def _show_tip(self, x, y, text, ms=4200):
        """Kleine Erklärung neben dem Finger (für langen Druck)."""
        cv = self.canvas
        for it in self.tip_items:
            cv.delete(it)
        W, H = self._geom()
        w = min(360, W - 20)
        text = self._passend(text, w - 28, self.f_small, 8)
        t = cv.create_text(0, 0, text=text, font=self.f_small, fill=P["champ"], anchor="nw")
        h = (text.count("\n") + 1) * self._zeilenhoehe(self.f_small) + 22
        x0 = max(10, min(W - w - 10, x - w / 2))
        y0 = y - h - 24 if y - h - 24 > 10 else min(H - h - 10, y + 24)
        box = self.rrect(x0, y0, x0 + w, y0 + h, 12, fill="#2a2014", outline=P["gold"], width=2)
        cv.coords(t, x0 + 14, y0 + 11)
        cv.tag_raise(t)
        self.tip_items = [box, t]
        self.canvas.after(ms, lambda items=list(self.tip_items): [cv.delete(i) for i in items])

    def _clip_text(self, text, width, font):
        """Text auf eine Zeile der Breite kürzen (mit …)."""
        return self._passend(text, width, font, 1)

    def _textbreite(self, text, font):
        """Breite in Pixeln – mit dem echten Tk gemessen, ohne Tk (Tests) geschätzt."""
        fc = self.__dict__.setdefault("_schriften", {})
        if fc.get("kaputt") is None:
            try:
                import tkinter.font as _tf
                f = fc.get(font)
                if f is None:
                    f = fc[font] = _tf.Font(root=self.canvas, font=font)
                return f.measure(text)
            except Exception:
                fc["kaputt"] = True
        return _schaetzen(text, font)

    def _passend(self, text, breite, font, zeilen=1):
        """Text in eine Fläche bringen: umbrechen auf höchstens `zeilen` Zeilen, sonst am Ende mit … kürzen.
        Gibt den Text mit Zeilenumbrüchen zurück (create_text braucht dann kein width=)."""
        text = str(text or "")
        if not text or breite <= 0:
            return text
        font = tuple(font) if isinstance(font, list) else font
        cache = self.__dict__.setdefault("_passend_cache", {})
        k = (text, int(breite), font, zeilen)
        if k in cache:
            return cache[k]
        mess = lambda s: self._textbreite(s, font)
        aus = []
        absaetze = text.split("\n")
        rest = False
        for ai, absatz in enumerate(absaetze):
            woerter = absatz.split(" ")
            zeile = ""
            wi = 0
            while wi < len(woerter):
                w = woerter[wi]
                probe = (zeile + " " + w) if zeile else w
                if mess(probe) <= breite:
                    zeile = probe
                    wi += 1
                    continue
                if not zeile:                     # ein Wort ist allein zu breit: mit Trennstrich teilen
                    n = len(w) - 1
                    while n > 1 and mess(w[:n] + "-") > breite:
                        n -= 1
                    zeile, woerter[wi] = (w[:n] + "-", w[n:]) if n > 2 else (w[:max(1, n)], w[max(1, n):])
                aus.append(zeile)
                zeile = ""
                if len(aus) >= zeilen:
                    rest = True
                    break
            if rest:
                break
            aus.append(zeile)
            if len(aus) >= zeilen and ai < len(absaetze) - 1:
                rest = True
                break
        if rest:
            letzte = aus[zeilen - 1].rstrip(" ,;:–-·")
            while letzte and mess(letzte + "…") > breite:
                letzte = letzte[:-1].rstrip(" ,;:–-·")
            aus = aus[:zeilen - 1] + [letzte + "…"]
        out = "\n".join(aus)
        if len(cache) > 3000:
            cache.clear()
        cache[k] = out
        return out

    def _zeilenhoehe(self, font):
        """Zeilenabstand in Pixeln (Audiowide ≈ 1,8 × Punktgröße bei 96 dpi)."""
        font = tuple(font) if isinstance(font, list) else font
        fc = self.__dict__.setdefault("_schriften", {})
        if fc.get("kaputt") is None:
            try:
                self._textbreite("", font)
                return fc[font].metrics("linespace")
            except Exception:
                pass
        return int(abs(font[1]) * 1.85 + 1)

    def _flash(self, text):
        try:
            self.set_title(text, timeout=2.5)
        except TypeError:
            try:
                self.set_title(text)
            except Exception:
                pass
        except Exception:
            pass

    def _tbtn(self, x0, y0, x1, y1, label, art, extra=None, sub=None, fill=None, fg=None, outline=None, on=True,
              font=None):
        cv = self.canvas
        self.rrect(x0, y0, x1, y1, 14, fill=fill or P["card2"], outline=outline or P["line"],
                   width=2 if outline else 1)
        f = font or self.f_mid
        # gemessen einpassen: Beschriftung höchstens 2 Zeilen, Unterzeile den Rest – nie Text über Text, nie über den Rand
        bh = y1 - y0 - 6
        lh_l, lh_s = self._zeilenhoehe(f), self._zeilenhoehe(self.f_tiny)
        nl = max(1, min(2 if sub else 3, int((bh - (lh_s if sub else 0)) // lh_l)))
        lab = self._passend(label, x1 - x0 - 12, f, nl)
        lab_h = (lab.count("\n") + 1) * lh_l
        st = ""
        if sub:
            ns = max(0, min(3, int((bh - lab_h - 2) // lh_s)))
            st = self._passend(sub, x1 - x0 - 14, self.f_tiny, ns) if ns else ""
        sub_h = (st.count("\n") + 1) * lh_s + 2 if st else 0
        ty = (y0 + y1) / 2 - (lab_h + sub_h) / 2
        cv.create_text((x0 + x1) / 2, ty, anchor="n", text=lab, font=f, justify="center",
                       fill=(fg or P["champ"]) if on else P["tx2"])
        if st:
            cv.create_text((x0 + x1) / 2, ty + lab_h + 2, anchor="n", text=st, font=self.f_tiny, justify="center",
                           fill="#ffe9ec" if fg == "#ffffff" else P["tx2"])
        if on:
            self.trk_hits.append((x0, y0, x1, y1, art, extra))
