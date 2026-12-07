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
            # Bildschirm abdunkeln, Bedienelemente golden umranden
            cv.create_rectangle(0, 0, W, H, fill="#000000", stipple="gray50", outline="")
            for x0, y0, x1, y1, text, side in self.help_anchors:
                cv.create_rectangle(x0, y0, x1, y1, outline=P["gold"], width=2, dash=(5, 3))
            if getattr(self, "help_welcome", False):
                self._hilfe_willkommen(W, H)          # beim ersten Start: erst nur die drei wichtigsten Tasten
            else:
                self._hilfe_blasen_zeichnen(W, H)     # danach (und über ?): zu jedem Element eine Erklärung
        else:
            self.draw_tastenbild()

    def _hilfe_willkommen(self, W, H):
        cv = self.canvas
        self._hilfe_blasen = []
        tw = min(W - 40, 560)
        y0 = H * 0.30
        self.rrect((W - tw) / 2, y0, (W + tw) / 2, y0 + 150, 14, fill=P["card"], outline=P["gold"], width=2)
        cv.create_text(W / 2, y0 + 24, text="Willkommen im Mischpult!", font=self.f_big, fill=P["gold"])
        sp = max(self._textbreite(t, self.f_small) for t in ("CTRL", "ADMIN", "BACK · STOP")) + 16
        for k, (taste, was) in enumerate((("CTRL", "⇄ Apps: DJ-Pult, Barden Beats … · MIXER: Startseite → Spuren → Effekte"),
                                          ("ADMIN", "⋯ Menü · Barden Beats: Einstellungen → System"),
                                          ("BACK · STOP", "überall: zurück · Panik"))):
            yy = y0 + 56 + k * 24
            cv.create_text((W - tw) / 2 + 24, yy, anchor="w", text=taste, font=self.f_small, fill=P["gold2"])
            cv.create_text((W - tw) / 2 + 24 + sp, yy, anchor="w", text=self._clip_text(was, tw - 48 - sp, self.f_small),
                           font=self.f_small, fill=P["champ"])
        cv.create_text(W / 2, y0 + 134, font=self.f_tiny, fill=P["tx2"],
                       text=self._clip_text("Antippen: weiter zu den Erklärungen · langer Druck auf M, S, ❄ … erklärt sie auch",
                                            tw - 20, self.f_tiny))

    def _hilfe_blasen_zeichnen(self, W, H):
        """Zu jedem Bedienelement eine Blase – so gelegt, dass keine eine andere verdeckt."""
        cv = self.canvas
        belegt = []
        lh = self._zeilenhoehe(self.f_tiny)

        def ueberlapp(r):
            return sum(max(0, min(r[2], q[2]) - max(r[0], q[0])) * max(0, min(r[3], q[3]) - max(r[1], q[1]))
                       for q in belegt)

        schon = set()
        for x0, y0, x1, y1, text, side in sorted(self.help_anchors, key=lambda a: (a[5] != "up", a[0])):
            kopf = text.split(":")[0][:24]
            if kopf in schon:                     # dasselbe zweimal (z. B. Schloss oben und unten): nur einmal erklären
                continue
            schon.add(kopf)
            bw = max(150, min(230, (x1 - x0) + 30)) if side in ("up", "down", "in") else 210
            zeilen = self._passend(text, bw - 16, self.f_tiny, 3)
            bh = (zeilen.count("\n") + 1) * lh + 12
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            oben = [(cx - bw / 2, y0 - bh - 6 - k * (bh + 4)) for k in range(4)]
            unten = [(cx - bw / 2, y1 + 6 + k * (bh + 4)) for k in range(3)]
            links = [(x0 - bw - 6, cy - bh / 2), (x1 + 6, cy - bh / 2)]
            mitte = [(cx - bw / 2, cy - bh / 2)]
            folge = {"up": oben + unten, "down": unten + oben, "left": links + oben + unten,
                     "in": mitte + unten + oben + links}.get(side, mitte + unten + oben)
            kand = []
            for bx, by in folge:
                for dx in (0, -bw * 0.6, bw * 0.6):
                    bx2 = max(4, min(W - bw - 4, bx + dx))
                    by2 = max(4, min(H - bh - 4, by))
                    kand.append((bx2, by2, bx2 + bw, by2 + bh))
            r = min(kand, key=lambda q: (ueberlapp(q) > 0, ueberlapp(q), kand.index(q)))
            if ueberlapp(r):
                # kein freier Platz nahebei: den nächsten freien Platz im ganzen Bild nehmen (mit Strich zum Element)
                frei = [(bx, by, bx + bw, by + bh) for by in range(4, int(H - bh - 3), 6)
                        for bx in range(4, int(W - bw - 3), 10)]
                frei = [q for q in frei if not ueberlapp(q)]
                if not frei:                      # notfalls kürzer (eine Zeile) – lang drücken erklärt den Rest
                    zeilen = self._passend(text, bw - 16, self.f_tiny, 1)
                    bh = lh + 12
                    frei = [(bx, by, bx + bw, by + bh) for by in range(4, int(H - bh - 3), 6)
                            for bx in range(4, int(W - bw - 3), 10)]
                    frei = [q for q in frei if not ueberlapp(q)]
                if frei:
                    r = min(frei, key=lambda q: ((q[0] + q[2]) / 2 - cx) ** 2 + ((q[1] + q[3]) / 2 - cy) ** 2)
                else:
                    continue                      # wirklich kein Platz: lieber keine Blase als eine verdeckte
            if not (r[0] <= cx <= r[2] or r[1] <= cy <= r[3]) or r[1] > y1 + 40 or r[3] < y0 - 40:
                zx = max(x0, min(x1, (r[0] + r[2]) / 2))
                zy = max(y0, min(y1, (r[1] + r[3]) / 2))
                cv.create_line((r[0] + r[2]) / 2, (r[1] + r[3]) / 2, zx, zy, fill=P["gold"], width=1, dash=(2, 3))
            belegt.append((r[0] - 3, r[1] - 3, r[2] + 3, r[3] + 3))
            self.rrect(r[0], r[1], r[2], r[3], 8, fill="#2a2014", outline=P["gold"])
            cv.create_text(r[0] + 8, r[1] + 6, text=zeilen, font=self.f_tiny, fill=P["champ"], anchor="nw")
        self._hilfe_blasen = belegt               # für die Tests: keine Blase darf eine andere verdecken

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
        cv.create_text(W - 18, 24, anchor="e", text=self._clip_text("so sitzen sie am Gerät · antippen schließt",
                                                                     W * 0.42, self.f_tiny), font=self.f_tiny, fill=P["tx2"])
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
                mehr = " · ".join(x for x in ((f"ALT: {alt_}" if alt_ else ""), (f"halten: {halten}" if halten else "")) if x)
                lh = self._zeilenhoehe(self.f_tiny)
                frei = int((ch - 6 - 24 - 4) // lh)          # Zeilen unter dem Tastennamen
                nm = min(1, max(0, frei - 1)) if mehr else 0
                kz = self._passend(kurz, cw - 22, self.f_tiny, max(1, frei - nm))
                cv.create_text(x0 + 12, y0 + 24, anchor="nw", text=kz, font=self.f_tiny, fill=P["champ"] if not leer else P["tx2"])
                if nm:
                    cv.create_text(x0 + 12, y0 + ch - 6, anchor="sw", text=self._clip_text(mehr, cw - 22, self.f_tiny),
                                   font=self.f_tiny, fill=P["tx2"])
        cv.create_text(W / 2, H - 10, font=self.f_tiny, fill=P["tx2"],
                       text=self._clip_text("Überall gleich: BACK zurück · STOP Panik · ADMIN Menü · Programme: ⇄ Apps",
                                            W - 20, self.f_tiny))
