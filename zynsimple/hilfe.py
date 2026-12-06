# -*- coding: utf-8 -*-
"""
ZynSimple – Hilfe und Tastenbild

Hilfe-Ansicht (?) mit den Erklär-Ankern der aktuellen Seite und das Tastenbild mit der aktuellen Belegung
(TASTEN_FEST = Tasten, die man im Mischer nicht umbelegen kann).

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt HilfeBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren.
"""

from .zeichen import P


class HilfeBaustein:
    """Hilfe und Tastenbild."""

    def open_help(self, willkommen=False):
        self.mode = "help"
        self.help_page = 0
        self.help_welcome = willkommen
        self.sig = None
        self.draw()

    def close_help(self):
        self.mode = "mix"
        self.sig = None
        if not self.settings.get("help_seen_v6"):
            try:
                from . import settings as st
                st.save_intern(self.settings, "help_seen_v6", True)
            except Exception:
                pass

    def draw_help(self):
        cv = self.canvas
        W, H = self._geom()
        if self.help_page == 0:
            # Bildschirm abdunkeln, Bedienelemente golden umranden und beschriften
            cv.create_rectangle(0, 0, W, H, fill="#000000", stipple="gray50", outline="")
            for x0, y0, x1, y1, text, side in self.help_anchors:
                cv.create_rectangle(x0, y0, x1, y1, outline=P["gold"], width=2, dash=(5, 3))
            stufe = 0
            for x0, y0, x1, y1, text, side in sorted(self.help_anchors, key=lambda a: (a[5] != "up", a[0])):
                bw = max(130, min(230, (x1 - x0) + 30)) if side in ("up", "down", "in") else 200
                t = cv.create_text(0, 0, text=text, font=self.f_tiny, fill=P["champ"], width=bw - 16, anchor="nw")
                bb = cv.bbox(t) or (0, 0, bw - 16, 20)
                bh = bb[3] - bb[1] + 12
                cx = (x0 + x1) / 2
                if side == "up":
                    # Beschriftungen der Leiste abwechselnd in zwei Reihen, damit nichts überlappt
                    bx, by = cx - bw / 2, y0 - bh - 6 - (stufe % 2) * (bh + 26)
                    stufe += 1
                elif side == "down":
                    bx, by = cx - bw / 2, y1 + 6
                elif side == "left":
                    bx, by = x0 - bw - 6, (y0 + y1) / 2 - bh / 2
                else:
                    bx, by = cx - bw / 2, (y0 + y1) / 2 - bh / 2
                bx = max(4, min(W - bw - 4, bx))
                by = max(4, min(H - bh - 4, by))
                self.rrect(bx, by, bx + bw, by + bh, 8, fill="#2a2014", outline=P["gold"])
                cv.coords(t, bx + 8, by + 6)
                cv.tag_raise(t)
            titel = "Willkommen im Mischpult!" if getattr(self, "help_welcome", False) else "So funktioniert das Mischpult"
            tw = min(W - 40, 560)
            y0 = H * 0.30
            self.rrect((W - tw) / 2, y0, (W + tw) / 2, y0 + 150, 14, fill=P["card"], outline=P["gold"], width=2)
            cv.create_text(W / 2, y0 + 24, text=titel, font=self.f_big, fill=P["gold"])
            for k, (taste, was) in enumerate((("CTRL", "⇄ Apps: DJ-Pult, Barden Beats … · MIXER: Startseite → Spuren → Effekte"),
                                              ("MENU", "⋯ Menü · Barden Beats: Einstellungen → System"),
                                              ("BACK · STOP", "überall: zurück · Panik"))):
                yy = y0 + 56 + k * 24
                cv.create_text((W - tw) / 2 + 24, yy, anchor="w", text=taste, font=self.f_small, fill=P["gold2"])
                cv.create_text((W - tw) / 2 + 110, yy, anchor="w", text=was, font=self.f_small, fill=P["champ"])
            cv.create_text(W / 2, y0 + 134, font=self.f_tiny, fill=P["tx2"],
                           text="Antippen: weiter zu allen Tasten · langer Druck auf M, S, ❄ … erklärt sie auch")
        else:
            self.draw_tastenbild()

    # Tasten, die man im Mischer nicht umbelegen kann (der Rest kommt aus der Tastenbelegung)
    TASTEN_FEST = {
        "MENU": ("⋯ Menü · im Menü: schließt es", "", ""),
        "MIXER": ("Startseite → alle Spuren → alle Effekte · im Menü: nur halten + Taste", "", ""),
        "CTRL": ("⇄ Apps (Programme wählen)", "", ""),
        "ZS3": ("≈ Klangteppich (Hintergrundklänge)", "", ""),
        "PAD": ("MIDI-Weg · nochmal: Bühnen-Check", "", ""),
        "ALT": ("halten: F1–F4 = Szenen", "", ""),
        "BACK": ("eine Ebene zurück", "", "3 s: System-Menü"),
        "SEL": ("Kanal stumm · doppelt tippen: Solo", "", ""),
    }

    def draw_tastenbild(self):
        """Alle Tasten so angeordnet wie am Gerät – mit dem, was sie im Mischer tun."""
        cv = self.canvas
        W, H = self._geom()
        cv.delete("all")
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        cv.create_text(18, 24, anchor="w", text="Tasten im Mischpult", font=self.f_big, fill=P["gold"])
        cv.create_text(W - 18, 24, anchor="e", text="so sitzen sie am Gerät · antippen schließt", font=self.f_tiny, fill=P["tx2"])
        try:
            from . import dj
            tb = dj.tasten_modul()
            layout, anzeige = tb.LAYOUT, tb.ANZEIGE
            belegt = {r["taste"]: r for r in tb.liste("mischer")}
        except Exception:
            layout = [["MENU", "MIXER", "CTRL", "ZS3"], ["ALT", "TEMPO", "PAD", "F1"], ["REC", "STOP", "PLAY", "F2"],
                      ["BACK", "UP", "SEL", "F3"], ["LEFT", "DOWN", "RIGHT", "F4"]]
            anzeige, belegt = {}, {}
        gx0, gy0, gx1, gy1 = 10, 44, W - 10, H - 22
        cw, ch = (gx1 - gx0) / 4, (gy1 - gy0) / 5
        for zi, zeile in enumerate(layout):
            for si, phys in enumerate(zeile):
                x0, y0 = gx0 + si * cw, gy0 + zi * ch
                r = belegt.get(phys)
                kurz, alt_, halten = (r["kurz"], r["alt"], r["halten"]) if r else self.TASTEN_FEST.get(phys, ("", "", ""))
                farbe = P["rose"] if phys in ("STOP", "BACK") else (P["gold"] if phys in ("CTRL", "MENU", "MIXER", "ALT") else P["line"])
                leer = kurz in ("", "–")
                self.rrect(x0 + 3, y0 + 3, x0 + cw - 3, y0 + ch - 3, 10, fill=P["bg"] if leer else P["card2"], outline=farbe,
                           width=2 if farbe != P["line"] else 1)
                cv.create_text(x0 + 12, y0 + 14, anchor="w", text=anzeige.get(phys, phys), font=self.f_small, fill=P["gold2"])
                cv.create_text(x0 + 12, y0 + 30, anchor="nw", text=kurz, font=self.f_tiny, fill=P["champ"] if not leer else P["tx2"],
                               width=cw - 22)
                mehr = " · ".join(x for x in ((f"ALT: {alt_}" if alt_ else ""), (f"halten: {halten}" if halten else "")) if x)
                if mehr:
                    cv.create_text(x0 + 12, y0 + ch - 14, anchor="w", text=mehr, font=self.f_tiny, fill=P["tx2"], width=cw - 22)
        cv.create_text(W / 2, H - 10, font=self.f_tiny, fill=P["tx2"],
                       text="Überall gleich: BACK zurück · STOP Panik · MENU Menü · Programme: ⇄ Apps")
