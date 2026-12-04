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


class ZeichenBaustein:
    """Zeichen-Helfer und Farben."""

    def rrect(self, x0, y0, x1, y1, r=8, **kw):
        r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
        pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1,
               x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
        return self.canvas.create_polygon(pts, smooth=True, **kw)

    def _button(self, x, y, w, h, text, enabled, art, cid, extra, fill=None, fg=None, font=None, outline=None, r=8):
        self.rrect(x, y, x + w, y + h, r, fill=fill or P["card2"], outline=outline or "", width=1)
        self.canvas.create_text(x + w / 2, y + h / 2, text=text, font=font or self.f_mid,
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
        t = cv.create_text(0, 0, text=text, font=self.f_small, fill=P["champ"], width=w - 28, anchor="nw")
        bb = cv.bbox(t) or (0, 0, w - 28, 40)
        h = (bb[3] - bb[1]) + 22
        x0 = max(10, min(W - w - 10, x - w / 2))
        y0 = y - h - 24 if y - h - 24 > 10 else min(H - h - 10, y + 24)
        box = self.rrect(x0, y0, x0 + w, y0 + h, 12, fill="#2a2014", outline=P["gold"], width=2)
        cv.coords(t, x0 + 14, y0 + 11)
        cv.tag_raise(t)
        self.tip_items = [box, t]
        self.canvas.after(ms, lambda items=list(self.tip_items): [cv.delete(i) for i in items])

    def _clip_text(self, text, width, font):
        mc = max(3, int(width / (font[1] * 0.78)))
        return text if len(text) <= mc else text[:mc - 1] + "…"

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
        if sub:
            t = cv.create_text((x0 + x1) / 2, 0, text=sub, font=self.f_tiny, width=x1 - x0 - 14, justify="center",
                               anchor="n", fill=P["tx2"])
            bb = cv.bbox(t)
            sub_h = (bb[3] - bb[1]) if bb else self.f_tiny[1] * 1.4
            total = f[1] * 1.5 + 6 + sub_h
            ty = (y0 + y1) / 2 - total / 2
            cv.create_text((x0 + x1) / 2, ty + f[1] * 0.75, text=label, font=f, width=x1 - x0 - 12, justify="center",
                           fill=(fg or P["champ"]) if on else P["tx2"])
            cv.coords(t, (x0 + x1) / 2, ty + f[1] * 1.5 + 6)
            if fg == "#ffffff":
                cv.itemconfig(t, fill="#ffe9ec")
        else:
            cv.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=label, font=f, width=x1 - x0 - 12, justify="center",
                           fill=(fg or P["champ"]) if on else P["tx2"])
        if on:
            self.trk_hits.append((x0, y0, x1, y1, art, extra))
