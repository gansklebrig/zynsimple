# -*- coding: utf-8 -*-
"""
ZynSimple – Klangteppich-Seite (Hintergrundklänge zur Handpan)

Vier Seiten, jede mit eigener Taste unten (ZS3 schaltet weiter):
  Auswahl   links die Richtungen (Farbe = Richtung), rechts ihre 8 Klänge groß – auf der Bühne mit einem Blick lesbar
  Würfel    neuer Vibe auf Knopfdruck, Schichten sichtbar, merken
  Morph     vier Ecken, die Handpan lenkt den Punkt (oder Finger/Pfeile)
  Gesten    welche Handpan-Geste was auslöst – antippen und vorspielen (anlernen)

Tasten hier: F1–F4 / ALT+F1–F4 = je nach Seite (Klang 1–8 · Würfeln … · Ecken · Steuerung), PAD = würfeln,
REC = Halten, PLAY = Klangteppich an/aus, ZS3 = nächste Seite, Pfeile/SEL/Regler = wählen, BACK/MIXER = Mischpult.
Regler 3 = Lautstärke, Regler 4 = Hall auf jeder Seite; Regler 1/2 je Seite.

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt KlangSeiteBaustein; die Methoden laufen im
Tk-Hauptfaden und dürfen nicht blockieren (der Klangteppich selbst arbeitet in seinem eigenen Faden).
"""
import logging
import os
import time

from .zeichen import P, _mix

log = logging.getLogger("zynsimple")

WAEHLEN = {"eintrag": ("Klang", "◀ ▶ wählen"), "richtung": ("Richtung", "▲ ▼ wählen"), "zeile": ("Zeile", "▲ ▼ wählen")}


def regler_name(was):
    from .klangteppich import EINSTELLUNGEN
    if was in WAEHLEN:
        return WAEHLEN[was][0]
    return EINSTELLUNGEN.get(was, {}).get("titel", was)
ART_ZEICHEN = {"instrument": "♪", "vibe": "≈", "geraeusch": "∿"}


def _rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


class KlangSeiteBaustein:
    """Klangteppich: Auswahl, Würfel, Morph, Gesten."""

    # ------------------------------------------------------------------------------------------------------------------
    @property
    def kl(self):
        from . import klangteppich
        return klangteppich.holen(self.bridge, self.settings)

    def open_klang(self, seite=None):
        from . import klangteppich as kl_mod
        kl = self.kl
        if kl is None:
            self._flash("Klangteppich ließ sich nicht laden – Protokoll ansehen")
            return
        if seite:
            kl.seite(seite)
        if not os.path.exists(kl_mod.DATEI):
            kl.merken()                                  # ab jetzt „in Gebrauch“: nach dem Neustart wieder da
        kl.starten()
        self.mode = "klang"
        self.kl_cur = getattr(self, "kl_cur", None) or {"r": kl.st["richtung"], "e": kl.st["eintrag"], "z": 0}
        self.kl_sig = None
        self.kl_drag = None
        self.draw_klang()

    def _klang_sig(self):
        """Für den Mischer: ist der Klangteppich an? (Knopf leuchtet grün) – nie anlegen, nur nachsehen."""
        kl = getattr(self.bridge, "klang", None)
        return bool(kl is not None and kl.ist_an())

    def _kl_seite(self):
        kl = self.kl
        return kl.st["seite"] if kl is not None else "auswahl"

    def _kl_weiter(self, d=1):
        from .klangteppich import SEITEN
        kl = self.kl
        i = (SEITEN.index(kl.st["seite"]) + d) % len(SEITEN)
        kl.seite(SEITEN[i])
        if kl.lern_aktion:
            kl.geste_lernen_abbrechen()
        self.kl_sig = None
        self.draw_klang()

    # ------------------------------------------------------------------------------------------------------------------
    # Zeichnen
    def draw_klang(self):
        """Flüssig: es wird wie immer alles „gezeichnet“, aber glatt.py ändert auf dem Bildschirm nur, was anders ist."""
        if getattr(self, "_durchreichen", False):
            return                      # Taste im Menü wirkt auf den Klangteppich – das Menü bleibt stehen
        kl = self.kl
        if kl is None:
            self.mode = "mix"
            self.sig = None
            return
        from . import glatt
        with glatt.Zeichnung(self, "klang"):
            self._draw_klang_inhalt(kl)

    def _draw_klang_inhalt(self, kl):
        cv = self.canvas
        self.kl_hits = []
        W, H = self._geom()
        st = kl.stand()
        self._kl_stand = st
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        TH, BH, RW = 46, 46, 150
        self._kl_kopf(st, W, TH)
        self._kl_regler(st, W - RW, TH, RW, H - TH - BH)
        self._kl_leiste(st, W, H - BH, BH)
        seite = st["seite"]
        x0, y0, x1, y1 = 8, TH + 6, W - RW - 8, H - BH - 6
        if seite == "auswahl":
            self._kl_auswahl(st, x0, y0, x1, y1)
        elif seite == "wuerfel":
            self._kl_wuerfel(st, x0, y0, x1, y1)
        elif seite == "morph":
            self._kl_morph(st, x0, y0, x1, y1)
        else:
            self._kl_gesten(st, x0, y0, x1, y1)

    def _kl_farbe(self, st=None):
        st = st or getattr(self, "_kl_stand", None) or {}
        v = st.get("aktuell") or {}
        if st.get("quelle") == "morph":
            return P["gold2"]
        ref = v.get("ref")
        rs = self.kl.richtungen()
        if ref and ref[0] < len(rs):
            return rs[ref[0]]["farbe"]
        return P["champ"] if v.get("gewuerfelt") else P["gold"]

    def _kl_kopf(self, st, W, TH):
        cv = self.canvas
        an = st["aktiv"]
        farbe = self._kl_farbe(st) if an else P["tx2"]
        v = st.get("aktuell") or {}
        if st["quelle"] == "morph":
            name, unter = "Morph", MORPH_UNTER.get(st["morph"]["modus"], "")
        elif v:
            name = v.get("name", "?")
            ref = v.get("ref")
            rs = self.kl.richtungen()
            unter = (rs[ref[0]]["name"] if ref and ref[0] < len(rs) else ("gewürfelt" if v.get("gewuerfelt") else "")) \
                + " · " + {"instrument": "Instrument", "vibe": "Vibe", "geraeusch": "Geräusch"}.get(v.get("art"), "")
        else:
            name, unter = "Klangteppich", "Hintergrundklänge zur Handpan"
        cv.create_oval(12, TH / 2 - 7, 26, TH / 2 + 7, fill=farbe, outline="")
        cv.create_text(36, TH / 2 - 1, anchor="w", text=self._clip_text(name, W * 0.42, self.f_big), font=self.f_big,
                       fill=farbe if an else P["tx2"])
        cv.create_text(W * 0.47 + 26, TH / 2, anchor="w", text=self._clip_text(unter, W * 0.2, self.f_tiny),
                       font=self.f_tiny, fill=P["tx2"])
        # rechts: an/aus (PLAY), Halten (REC), Kern
        bx = W - 8
        kern = st["kern"]
        stat = st.get("stat") or {}
        if kern == "baut":
            ktxt, kfarbe = st["bau"].get("text") or "baut …", P["gold"]
        elif kern == "fehler":
            ktxt, kfarbe = "Klangkern: Fehler", P["rose"]
        elif kern == "laeuft":
            ktxt, kfarbe = f"Last {stat.get('last', 0):.0f} % · {stat.get('stimmen', 0)} St.", P["tx2"]
        elif kern == "startet":
            ktxt, kfarbe = "startet …", P["gold"]
        else:
            ktxt, kfarbe = "", P["tx2"]
        if st.get("proben") and kern != "baut":
            ktxt, kfarbe = st["proben"], P["gold"]          # „Echte Aufnahmen: 12/45“ – während sie vorbereitet werden
        w_an = 92
        self._kl_knopf(bx - w_an, 7, bx, TH - 7, "● AN" if an else "○ AUS", "an_aus", None,
                       fill=P["emerald"] if an else P["card2"], fg=P["black"] if an else P["tx2"], font=self.f_small)
        bx -= w_an + 6
        w_h = 82
        self._kl_knopf(bx - w_h, 7, bx, TH - 7, "❄ Halten", "halten", None,
                       fill="#efe3c8" if st["halten"] else P["card2"], fg=P["black"] if st["halten"] else P["tx2"],
                       font=self.f_tiny)
        bx -= w_h + 8
        if ktxt:
            cv.create_text(bx, TH / 2, anchor="e", text=ktxt, font=self.f_tiny, fill=kfarbe)
        cv.create_line(8, TH, W - 8, TH, fill=P["gold_dim"])

    def _kl_knopf(self, x0, y0, x1, y1, text, art, extra, fill=None, fg=None, font=None, outline=None, r=8, sub=None):
        cv = self.canvas
        self.rrect(x0, y0, x1, y1, r, fill=fill or P["card2"], outline=outline or "", width=2 if outline else 1)
        if sub:
            cv.create_text((x0 + x1) / 2, (y0 + y1) / 2 - 8, text=text, font=font or self.f_mid, fill=fg or P["champ"],
                           width=max(20, x1 - x0 - 10), justify="center")
            cv.create_text((x0 + x1) / 2, y1 - 11, text=sub, font=self.f_tiny, fill=P["tx2"])
        else:
            cv.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=text, font=font or self.f_mid, fill=fg or P["champ"],
                           width=max(20, x1 - x0 - 10), justify="center")
        self.kl_hits.append((x0, y0, x1, y1, art, extra))

    def _kl_regler(self, st, x0, y0, w, h):
        cv = self.canvas
        kl = self.kl
        cv.create_line(x0, y0 + 6, x0, y0 + h - 6, fill=P["line"])
        namen = kl.regler_belegung(st["seite"])
        zh = (h - 34) / 4
        gedrueckt = getattr(self, "kl_regler_gedrueckt", None)
        for i, was in enumerate(namen):
            ya = y0 + 6 + i * zh
            umbelegen = gedrueckt == i
            self.rrect(x0 + 8, ya + 3, x0 + w - 8, ya + zh - 3, 8, fill="#2a2014" if umbelegen else P["card"],
                       outline=P["gold"] if umbelegen else P["line"], width=2 if umbelegen else 1)
            cx, cy, r = x0 + 30, ya + zh / 2, min(17, zh / 2 - 8)
            if was in WAEHLEN:
                wert, txt = 0.0, WAEHLEN[was][1]
            else:
                wert, txt = kl.regler_wert(was), kl.regler_text(was)
            cv.create_arc(cx - r, cy - r, cx + r, cy + r, start=-45, extent=270, style="arc", outline=P["line"], width=4)
            if was not in WAEHLEN:
                cv.create_arc(cx - r, cy - r, cx + r, cy + r, start=225, extent=-270 * max(0.0, min(1.0, wert)),
                              style="arc", outline=P["gold"], width=4)
            cv.create_text(cx, cy, text=str(i + 1), font=self.f_tiny, fill=P["tx2"])
            cv.create_text(x0 + 54, cy - 8, anchor="w", text=self._clip_text(regler_name(was), w - 66, self.f_small),
                           font=self.f_small, fill=P["gold2"] if umbelegen else P["champ"])
            cv.create_text(x0 + 54, cy + 9, anchor="w", text="drehen = Belegung" if umbelegen else txt, font=self.f_tiny,
                           fill=P["tx2"])
            if kl.regler_umbelegt(st["seite"], i):          # goldener Punkt: hier liegt etwas anderes als ab Werk
                cv.create_oval(x0 + w - 20, ya + 8, x0 + w - 12, ya + 16, fill=P["gold"], outline="")
        cv.create_text(x0 + w / 2, y0 + h - 26, anchor="n", text="drücken = Grundwert · halten+drehen = belegen",
                       font=self.f_tiny, fill=P["tx2"], width=w - 8, justify="center")

    def _kl_leiste(self, st, W, y, h):
        from .klangteppich import SEITEN, SEITEN_TEXT
        cv = self.canvas
        cv.create_line(8, y + 1, W - 8, y + 1, fill=P["gold_dim"])
        bw = (W - 16 - 6 * 4 - 120) / 4
        x = 8
        for s in SEITEN:
            an = st["seite"] == s
            self._kl_knopf(x, y + 6, x + bw, y + h - 6, SEITEN_TEXT[s], "seite", s, fill=P["gold"] if an else P["card2"],
                           fg=P["black"] if an else P["champ"], font=self.f_mid)
            x += bw + 6
        self._kl_knopf(W - 8 - 120, y + 6, W - 8, y + h - 6, "⇠ Mischpult", "zurueck", None, fill=P["bg"], fg=P["gold"],
                       outline=P["gold_dim"], font=self.f_small)
        cv.create_text(x + 4, y + h / 2, anchor="w", text="ZS3", font=self.f_tiny, fill=P["tx2"])

    # -- Auswahl ------------------------------------------------------------------------------------------------------
    def _kl_cur(self):
        c = getattr(self, "kl_cur", None)
        if c is None:
            kl = self.kl
            c = self.kl_cur = {"r": kl.st["richtung"], "e": kl.st["eintrag"], "z": 0}
        rs = self.kl.richtungen()
        c["r"] = max(0, min(len(rs) - 1, c["r"]))
        c["e"] = max(0, min(max(0, len(rs[c["r"]]["eintraege"]) - 1), c["e"]))
        return c

    def _kl_auswahl(self, st, x0, y0, x1, y1):
        cv = self.canvas
        kl = self.kl
        rs = kl.richtungen()
        cur = self._kl_cur()
        akt = st.get("aktuell") or {}
        ref = akt.get("ref") if st["quelle"] == "einzeln" else None
        eigen_name = akt.get("name") if st["quelle"] == "einzeln" and not ref else None
        # Richtungen links
        lw = 148
        n = len(rs)
        rh = (y1 - y0) / n
        for i, r in enumerate(rs):
            ya = y0 + i * rh
            gew = i == cur["r"]
            spielt = (ref and ref[0] == i) or (eigen_name and r["key"] == "eigene"
                                                 and any(e.get("name") == eigen_name for e in r["eintraege"]))
            fill = _mix(P["bg"], r["farbe"], 0.38) if gew else P["card"]
            self.rrect(x0, ya + 2, x0 + lw, ya + rh - 2, 8, fill=fill, outline=r["farbe"] if gew else P["line"],
                       width=2 if gew else 1)
            cv.create_rectangle(x0 + 4, ya + 7, x0 + 10, ya + rh - 7, fill=r["farbe"], outline="")
            cv.create_text(x0 + 18, ya + rh / 2, anchor="w", text=r["name"], font=self.f_mid if rh > 34 else self.f_small,
                           fill=P["champ"] if gew else _mix(P["tx2"], r["farbe"], 0.35))
            if spielt:
                cv.create_oval(x0 + lw - 20, ya + rh / 2 - 6, x0 + lw - 8, ya + rh / 2 + 6, fill=r["farbe"], outline="")
            self.kl_hits.append((x0, ya, x0 + lw, ya + rh, "richtung", i))
        # Einträge rechts (8 je Seite)
        r = rs[cur["r"]]
        ein = r["eintraege"]
        seite0 = (cur["e"] // 8) * 8
        gx0 = x0 + lw + 10
        cols, rows = 2, 4
        gw, gh = (x1 - gx0) / cols, (y1 - y0) / rows
        try:
            alt = bool(self.zyngui.get_alt_mode())
        except Exception:
            alt = False
        if not ein:
            cv.create_text((gx0 + x1) / 2, (y0 + y1) / 2, text="Noch nichts gemerkt – auf der Würfel-Seite F4",
                           font=self.f_mid, fill=P["tx2"], width=x1 - gx0 - 20, justify="center")
        for k in range(8):
            ei = seite0 + k
            if ei >= len(ein):
                break
            e = ein[ei]
            cx, cy = gx0 + (k % cols) * gw, y0 + (k // cols) * gh
            spielt = (ref and ref[0] == cur["r"] and ref[1] == ei) or (r["key"] == "eigene" and e.get("name") == eigen_name)
            fokus = ei == cur["e"]
            fill = _mix(P["bg"], r["farbe"], 0.42) if spielt else P["card2"]
            ol = P["gold2"] if fokus else (r["farbe"] if spielt else P["line"])
            self.rrect(cx + 4, cy + 4, cx + gw - 4, cy + gh - 4, 12, fill=fill, outline=ol, width=3 if (fokus or spielt) else 1)
            taste = f"ALT F{k - 3}" if k >= 4 else f"F{k + 1}"
            hell = (k >= 4) == alt
            cv.create_text(cx + gw - 12, cy + 14, anchor="e", text=taste, font=self.f_tiny,
                           fill=r["farbe"] if hell else P["tx2"])
            cv.create_text(cx + 16, cy + gh * 0.40, anchor="w", text=self._clip_text(e.get("name", "?"), gw - 70, self.f_mid),
                           font=self.f_mid, fill=P["champ"])
            cv.create_text(cx + 16, cy + gh * 0.70, anchor="w",
                           text=ART_ZEICHEN.get(e.get("art"), "≈") + "  " + self._clip_text(e.get("kurz", ""), gw - 50, self.f_tiny),
                           font=self.f_tiny, fill=P["tx2"])
            if r["key"] == "eigene":
                self._kl_knopf(cx + gw - 34, cy + gh - 30, cx + gw - 10, cy + gh - 8, "✕", "eigen_weg", ei,
                               fill=P["bg"], fg=P["rose"], font=self.f_tiny, r=6)
            self.kl_hits.append((cx, cy, cx + gw, cy + gh, "eintrag", ei))
        if len(ein) > 8:
            seiten = (len(ein) + 7) // 8
            cv.create_text(x1 - 6, y1 - 2, anchor="se", text=f"Seite {cur['e'] // 8 + 1}/{seiten} · ◀ ▶", font=self.f_tiny,
                           fill=P["tx2"])

    # -- Würfel -------------------------------------------------------------------------------------------------------
    def _kl_wuerfel(self, st, x0, y0, x1, y1):
        from . import klang_katalog as K
        cv = self.canvas
        kl = self.kl
        akt = st.get("aktuell") or {}
        w = x1 - x0
        # Knöpfe oben
        kh = 62
        bw = (w - 3 * 8) / 4
        wr = getattr(self, "kl_wuerfel_r", None)
        rs = kl.richtungen()
        rname = rs[wr]["name"] if wr is not None and wr < len(K.RICHTUNGEN) else "alle"
        knoepfe = [("⚄ Würfeln", "F1 · PAD", "wuerfeln", P["gold"], P["black"]),
                   ("◀ Zurück", "F2", "w_zurueck", P["card2"], P["champ"]),
                   (f"Richtung: {rname}", "F3", "w_richtung", P["card2"], P["champ"]),
                   ("★ Merken", "F4", "merken", P["card2"], P["emerald"])]
        for k, (t, sub, art, f, fg) in enumerate(knoepfe):
            bx = x0 + k * (bw + 8)
            self._kl_knopf(bx, y0, bx + bw, y0 + kh, t, art, None, fill=f, fg=fg, font=self.f_mid if k != 2 else self.f_small,
                           sub=sub)
        # Was gerade spielt
        yy = y0 + kh + 12
        if st["quelle"] == "morph":
            cv.create_text(x0 + 4, yy + 12, anchor="w", text="Gerade spielt das Morph-Feld · F1 würfelt einen neuen Vibe",
                           font=self.f_small, fill=P["tx2"])
            zeilen, atmo, name = [], None, ""
        else:
            zeilen, atmo = K.beschreibung(akt, kl.proben_bereit)
            name = akt.get("name", "")
        if name:
            cv.create_text(x0 + 4, yy + 14, anchor="w", text=name, font=self.f_big, fill=self._kl_farbe(st))
            cv.create_text(x1 - 4, yy + 14, anchor="e", text="gewürfelt" if akt.get("gewuerfelt") else "aus dem Sortiment",
                           font=self.f_tiny, fill=P["tx2"])
        yy += 36
        rolle = [P["gold"], P["rose"], P["gold2"]]
        zh = 38
        for i, (klang, art, pegel, okt, echt) in enumerate(zeilen[:3]):
            ya = yy + i * (zh + 6)
            self.rrect(x0, ya, x1, ya + zh, 8, fill=P["card"], outline=P["line"])
            cv.create_rectangle(x0 + 5, ya + 6, x0 + 10, ya + zh - 6, fill=rolle[i % 3], outline="")
            cv.create_text(x0 + 20, ya + zh / 2, anchor="w", text=klang + (f"  {okt:+d} Okt." if okt else ""),
                           font=self.f_mid, fill=P["champ"])
            cv.create_text(x0 + w * 0.45, ya + zh / 2, anchor="w", text=art, font=self.f_small, fill=P["tx2"])
            if echt:                                       # spielt die echte Aufnahme (sonst die gerechnete Fassung)
                cv.create_text(x1 - 118, ya + zh / 2, anchor="e", text="● Aufnahme", font=self.f_tiny, fill=P["emerald"])
            bx0 = x1 - 110
            cv.create_rectangle(bx0, ya + zh / 2 - 3, bx0 + 96, ya + zh / 2 + 3, fill=P["line"], outline="")
            cv.create_rectangle(bx0, ya + zh / 2 - 3, bx0 + 96 * max(0.05, min(1.0, pegel)), ya + zh / 2 + 3,
                                fill=rolle[i % 3], outline="")
        if atmo:
            ya = yy + len(zeilen[:3]) * (zh + 6)
            cv.create_text(x0 + 6, ya + 12, anchor="w", text=f"Atmosphäre: {atmo}", font=self.f_small, fill=P["tx2"])
        # Verlauf
        ver = list(kl.st["verlauf"])[-5:]
        if ver:
            vy = y1 - 34
            cv.create_text(x0 + 2, vy + 15, anchor="w", text="Zuletzt:", font=self.f_tiny, fill=P["tx2"])
            vx = x0 + 70
            vw = (x1 - vx - 4 * 6) / 5
            for k, v in enumerate(reversed(ver)):
                an = v.get("name") == akt.get("name")
                self._kl_knopf(vx, vy, vx + vw, vy + 30, self._clip_text(v.get("name", "?"), vw - 8, self.f_tiny), "verlauf",
                               v.get("name"), fill=P["gold_dim"] if an else P["card2"], fg=P["champ"], font=self.f_tiny, r=6)
                vx += vw + 6

    # -- Morph --------------------------------------------------------------------------------------------------------
    def _kl_morph(self, st, x0, y0, x1, y1):
        cv = self.canvas
        kl = self.kl
        rs = kl.richtungen()
        m = st["morph"]
        an = st["quelle"] == "morph" and st["aktiv"]
        S = min(y1 - y0, (x1 - x0) * 0.6)
        fx0, fy0 = x0, y0
        fx1, fy1 = fx0 + S, fy0 + S
        self.kl_feld = (fx0, fy0, fx1, fy1)
        self.rrect(fx0, fy0, fx1, fy1, 12, fill="#1a1410" if an else P["card"], outline=P["gold_dim"] if an else P["line"],
                   width=2)
        cv.create_line((fx0 + fx1) / 2, fy0 + 30, (fx0 + fx1) / 2, fy1 - 30, fill=P["line"])
        cv.create_line(fx0 + 12, (fy0 + fy1) / 2, fx1 - 12, (fy0 + fy1) / 2, fill=P["line"])
        from .klangteppich import morph_gewichte
        gew = morph_gewichte(*m["pos"])
        lage = [(fx0 + 10, fy0 + 8, "nw"), (fx1 - 10, fy0 + 8, "ne"), (fx0 + 10, fy1 - 8, "sw"), (fx1 - 10, fy1 - 8, "se")]
        for i in range(4):
            e = kl.ecke(i) or {}
            ref = e.get("ref")
            farbe = rs[ref[0]]["farbe"] if ref and ref[0] < len(rs) else P["champ"]
            hell = _mix(P["tx2"], farbe, 0.35 + 0.65 * (gew[i] if an else 0.0))
            x, y, anc = lage[i]
            oben = anc.startswith("n")
            t1 = cv.create_text(x, y if oben else y - 16, anchor=anc, text=self._clip_text(e.get("name", "?"), S * 0.45, self.f_small),
                                font=self.f_small, fill=hell)
            cv.create_text(x, (y + 18) if oben else y, anchor=anc, text=f"F{i + 1}" + (" · " + rs[ref[0]]["name"] if ref else
                                                                                       " · gewürfelt"),
                           font=self.f_tiny, fill=P["tx2"])
            del t1
            ex0 = fx0 if anc.endswith("w") else fx1 - S * 0.45
            ey0 = fy0 if oben else fy1 - 44
            self.kl_hits.append((ex0, ey0, ex0 + S * 0.45, ey0 + 44, "ecke", i))
        cv.create_text(fx0 + 6, (fy0 + fy1) / 2 - 10, anchor="w", text="leise", font=self.f_tiny, fill=P["tx2"])
        cv.create_text(fx1 - 6, (fy0 + fy1) / 2 - 10, anchor="e", text="kräftig", font=self.f_tiny, fill=P["tx2"])
        cv.create_text((fx0 + fx1) / 2 + 6, fy0 + 40, anchor="w", text="hoch", font=self.f_tiny, fill=P["tx2"])
        cv.create_text((fx0 + fx1) / 2 + 6, fy1 - 40, anchor="w", text="tief", font=self.f_tiny, fill=P["tx2"])

        def lage_p(p):
            return fx0 + 14 + (S - 28) * p[0], fy1 - 14 - (S - 28) * p[1]
        spur = m.get("spur") or []
        for k, p in enumerate(spur):
            px, py = lage_p(p)
            rr = 2 + 3 * k / max(1, len(spur))
            cv.create_oval(px - rr, py - rr, px + rr, py + rr, fill=_mix(P["card"], P["gold"], 0.25 + 0.5 * k / max(1, len(spur))),
                           outline="")
        if m["modus"] != "fest":
            zx, zy = lage_p(m["ziel"])
            cv.create_oval(zx - 9, zy - 9, zx + 9, zy + 9, fill="", outline=P["gold_dim"], width=2)
        px, py = lage_p(m["pos"])
        cv.create_oval(px - 15, py - 15, px + 15, py + 15, fill=P["gold2"] if an else P["tx2"], outline=P["gold"], width=3)
        self.kl_hits.append((fx0, fy0, fx1, fy1, "feld", None))
        # rechts daneben: an/aus, Modus, Erklärung
        rx0, rx1 = fx1 + 12, x1
        self._kl_knopf(rx0, y0, rx1, y0 + 54, "Morph AN" if an else "Morph starten", "morph_um", None,
                       fill=P["gold"] if an else P["card2"], fg=P["black"] if an else P["champ"], font=self.f_mid, sub="SEL")
        from .klangteppich import MORPH_MODI, MORPH_TEXT
        mh = 38
        for k, mo in enumerate(MORPH_MODI):
            ya = y0 + 64 + k * (mh + 6)
            aktiv = m["modus"] == mo
            self._kl_knopf(rx0, ya, rx1, ya + mh, MORPH_TEXT[mo], "morph_modus", mo,
                           fill=_mix(P["bg"], P["gold"], 0.45) if aktiv else P["card2"], fg=P["champ"] if aktiv else P["tx2"],
                           outline=P["gold"] if aktiv else None, font=self.f_small)
        txt = MORPH_ERKL.get(m["modus"], "")
        cv.create_text(rx0 + 2, y0 + 64 + 3 * (mh + 6) + 4, anchor="nw", text=txt + "\n\nF1–F4: Ecke neu würfeln\nALT+F1–F4: "
                       "jetzigen Klang in die Ecke\nEcke antippen: nächster Klang", font=self.f_tiny, fill=P["tx2"],
                       width=rx1 - rx0 - 4)

    # -- Gesten -------------------------------------------------------------------------------------------------------
    def _kl_gesten(self, st, x0, y0, x1, y1):
        from .klangteppich import AKTIONEN, geste_text, notenname, sek
        cv = self.canvas
        kl = self.kl
        an = kl.st.get("gesten_an")
        self._kl_knopf(x0, y0, x0 + 250, y0 + 40, "✋ Handpan-Steuerung: " + ("AN" if an else "AUS"), "gesten_an", None,
                       fill=P["emerald"] if an else P["card2"], fg=P["black"] if an else P["tx2"], font=self.f_small)
        b = st["bekannte"]
        info = (f"{len(b)} Töne erkannt · tiefster {notenname(b[0])} · höchster {notenname(b[-1])}" if len(b) >= 3
                else "Spiel ein paar Töne – dann kennt der Zynthian deine Handpan")
        if not self.settings.get("handpan_geraet"):
            info = "Handpan noch nicht angelernt (Einstellungen → Geräte) – hört solange auf die DIN-Buchse"
        cv.create_text(x0 + 262, y0 + 11, anchor="w", text=info, font=self.f_tiny, fill=P["tx2"], width=x1 - x0 - 270)
        hinweis = (f"Halten ab {sek(st['schwelle'])}" if not st["kein_loslassen"] else
                   "⚠ Deine Handpan meldet das Loslassen nicht – Halten geht nicht, nimm Tippen oder Zusammen")
        cv.create_text(x0 + 262, y0 + 30, anchor="w", text=hinweis, font=self.f_tiny,
                       fill=P["rose"] if st["kein_loslassen"] else P["tx2"], width=x1 - x0 - 270)
        zy0 = y0 + 50
        n = len(AKTIONEN)
        zh = (y1 - zy0 - 36) / n
        zeile = getattr(self, "kl_zeile", 0) % n
        for i, (a, text) in enumerate(AKTIONEN):
            ya = zy0 + i * zh
            fokus = i == zeile
            lernt = st["lernen"] == a
            self.rrect(x0, ya + 1, x1, ya + zh - 1, 6, fill="#2a2014" if lernt else (P["card2"] if fokus else P["card"]),
                       outline=P["gold2"] if fokus else P["line"], width=2 if fokus else 1)
            cv.create_text(x0 + 12, ya + zh / 2, anchor="w", text=text, font=self.f_small, fill=P["champ"])
            g = (kl.st.get("gesten") or {}).get(a)
            cv.create_text(x0 + (x1 - x0) * 0.42, ya + zh / 2, anchor="w",
                           text="spiel jetzt die Geste …" if lernt else geste_text(g), font=self.f_small,
                           fill=P["gold2"] if lernt else (P["gold"] if g else P["tx2"]))
            self._kl_knopf(x1 - 150, ya + 4, x1 - 44, ya + zh - 4, "Abbrechen" if lernt else "Anlernen", "lernen", a,
                           fill=P["gold"] if lernt else P["card"], fg=P["black"] if lernt else P["gold"], font=self.f_tiny, r=6)
            if g:
                self._kl_knopf(x1 - 38, ya + 4, x1 - 6, ya + zh - 4, "✕", "geste_weg", a, fill=P["bg"], fg=P["rose"],
                               font=self.f_tiny, r=6)
            self.kl_hits.append((x0, ya, x1 - 156, ya + zh, "zeile", i))
        fy = y1 - 30
        vorher = getattr(self, "kl_gesten_vorher", None)
        if vorher and time.monotonic() - vorher[1] < 8:
            self._kl_knopf(x0, fy, x0 + 200, fy + 28, "↶ Rückgängig", "gesten_undo", None, fill=P["card2"],
                           fg=P["gold"], font=self.f_tiny, r=6)
        else:
            self._kl_knopf(x0, fy, x0 + 200, fy + 28, "Standard-Gesten", "gesten_std", None, fill=P["card"],
                           fg=P["tx2"], font=self.f_tiny, r=6)
        cv.create_text(x0 + 212, fy + 14, anchor="w", text="SEL / antippen: anlernen · F1 an/aus · F2 Geste löschen",
                       font=self.f_tiny, fill=P["tx2"])
        if st["lernen"]:
            self._kl_lern_tafel(st, x0, y0, x1, y1)

    def _kl_lern_tafel(self, st, x0, y0, x1, y1):
        from .klangteppich import AKTION_TEXT, sek
        cv = self.canvas
        mx0, my0, mx1, my1 = x0 + 40, y0 + 60, x1 - 40, y0 + 230
        self.rrect(mx0, my0, mx1, my1, 16, fill="#2a2014", outline=P["gold"], width=3)
        cv.create_text((mx0 + mx1) / 2, my0 + 30, text=f"Spiel jetzt die Geste für „{AKTION_TEXT.get(st['lernen'], '')}“",
                       font=self.f_mid, fill=P["gold2"], width=mx1 - mx0 - 30, justify="center")
        cv.create_text((mx0 + mx1) / 2, my0 + 92, text=f"einen Ton {sek(st['schwelle'])} halten  ·  einen Ton 2× oder 3× schnell "
                       "tippen  ·  zwei Töne zusammen", font=self.f_small, fill=P["champ"], width=mx1 - mx0 - 40,
                       justify="center")
        cv.create_text((mx0 + mx1) / 2, my1 - 22, text="BACK oder antippen = abbrechen", font=self.f_tiny, fill=P["tx2"])
        self.kl_hits.append((mx0, my0, mx1, my1, "lernen", st["lernen"]))

    # ------------------------------------------------------------------------------------------------------------------
    # Takt (aus screen.tick)
    def tick_klang(self):
        kl = self.kl
        if kl is None:
            return
        st = kl.stand()
        m = st["morph"]
        sig = (st["seite"], st["aktiv"], st["quelle"], (st.get("aktuell") or {}).get("name"), st["halten"], st["kern"],
               st["lernen"], st["bau"].get("text"), m["modus"], round(m["pos"][0], 2), round(m["pos"][1], 2),
               round(st.get("stat", {}).get("last", 0) / 5), st.get("stat", {}).get("stimmen", 0) // 4,
               len(kl.st["verlauf"]), len(kl.st["eigene"]), len(st["bekannte"]), st["kein_loslassen"],
               getattr(self, "kl_zeile", 0), str(kl.st.get("gesten")), kl.st.get("gesten_an"), st.get("proben"),
               st.get("proben_n"), getattr(self, "kl_regler_gedrueckt", None), str(kl.st.get("regler")))
        if sig != getattr(self, "kl_sig", None):
            self.kl_sig = sig
            self.draw_klang()

    # ------------------------------------------------------------------------------------------------------------------
    # Touch
    def klang_press(self, ev):
        h = None
        for hit in reversed(getattr(self, "kl_hits", [])):
            if hit[0] <= ev.x <= hit[2] and hit[1] <= ev.y <= hit[3]:
                h = hit
                break
        if not h:
            return
        art, extra = h[4], h[5]
        kl = self.kl
        if kl is None:
            return
        try:
            if art == "feld":
                self.kl_drag = "feld"
                self._kl_feld_setzen(ev.x, ev.y)
                return
            self._kl_aktion(art, extra)
        except Exception as e:
            log.warning(f"Klangteppich Touch {art}: {e}")
            self._flash(f"Klangteppich: {e}")
        self.kl_sig = None
        self.draw_klang()

    def klang_motion(self, ev):
        if getattr(self, "kl_drag", None) == "feld":
            self._kl_feld_setzen(ev.x, ev.y)

    def klang_release(self, ev):
        self.kl_drag = None

    def _kl_feld_setzen(self, x, y):
        f = getattr(self, "kl_feld", None)
        if not f:
            return
        S = f[2] - f[0]
        px = (x - f[0] - 14) / max(1.0, S - 28)
        py = (f[3] - 14 - y) / max(1.0, S - 28)
        self.kl.morph_pos(max(0.0, min(1.0, px)), max(0.0, min(1.0, py)))

    def _kl_aktion(self, art, extra):
        kl = self.kl
        cur = self._kl_cur()
        if art == "an_aus":
            self._flash("Klangteppich an" if kl.an_aus() else "Klangteppich aus")
        elif art == "halten":
            self._flash("❄ Halten: alles klingt weiter" if kl.halten_um() else "Halten aus")
        elif art == "seite":
            kl.seite(extra)
            if kl.lern_aktion:
                kl.geste_lernen_abbrechen()
        elif art == "zurueck":
            self.mode = "mix"
            self.sig = None
        elif art == "richtung":
            cur["r"], cur["e"] = extra, 0
        elif art == "eintrag":
            cur["e"] = extra
            name = kl.waehlen(cur["r"], extra)
            if name:
                self._flash(f"▶ {name}")
        elif art == "eigen_weg":
            name = kl.eigen_loeschen(extra)
            if name:
                self._flash(f"„{name}“ gelöscht – liegt im Papierkorb")
        elif art == "wuerfeln":
            self._flash("⚄ " + kl.wuerfeln(getattr(self, "kl_wuerfel_r", None)))
        elif art == "w_zurueck":
            n = kl.wuerfel_zurueck()
            self._flash(f"◀ {n}" if n else "Weiter zurück geht es nicht")
        elif art == "w_richtung":
            from . import klang_katalog as K
            r = getattr(self, "kl_wuerfel_r", None)
            r = 0 if r is None else (r + 1 if r + 1 < len(K.RICHTUNGEN) else None)
            self.kl_wuerfel_r = r
        elif art == "merken":
            n = kl.merken_eigen()
            self._flash(f"★ „{n}“ gemerkt – unter Auswahl → Eigene" if n else "Nichts zum Merken")
        elif art == "verlauf":
            import copy
            v = next((x for x in kl.st["verlauf"] if x.get("name") == extra), None)
            if v:
                kl._einzeln_spielen(copy.deepcopy(v))
        elif art == "morph_um":
            self._flash("Morph an – die Handpan lenkt" if kl.morph_um() else "Morph aus")
        elif art == "morph_modus":
            kl.morph_modus(extra)
        elif art == "ecke":
            self._flash(f"Ecke {extra + 1}: {kl.ecke_naechster(extra)}")
        elif art == "gesten_an":
            self._flash("✋ Handpan-Steuerung an" if kl.gesten_an_aus() else "Handpan-Steuerung aus")
        elif art == "zeile":
            self.kl_zeile = extra
        elif art == "lernen":
            if kl.lern_aktion == extra:
                kl.geste_lernen_abbrechen()
            elif kl.geste_lernen(extra):
                from .klangteppich import AKTIONEN
                self.kl_zeile = [a for a, _ in AKTIONEN].index(extra)
        elif art == "geste_weg":
            import copy
            self.kl_gesten_vorher = (copy.deepcopy(kl.st.get("gesten")), time.monotonic())
            kl.geste_loeschen(extra)
        elif art == "gesten_std":
            import copy
            self.kl_gesten_vorher = (copy.deepcopy(kl.st.get("gesten")), time.monotonic())
            kl.gesten_zuruecksetzen()
            self._flash("Standard-Gesten gesetzt · ↶ Rückgängig für 8 s")
        elif art == "gesten_undo":
            v = getattr(self, "kl_gesten_vorher", None)
            if v:
                kl.st["gesten"] = v[0]
                kl._gesten_stellen()
                kl.merken()
                self.kl_gesten_vorher = None

    # ------------------------------------------------------------------------------------------------------------------
    # Tasten und Regler
    def klang_taste(self, role, i, t):
        """Taste in der Klangteppich-Seite (STOP und BACK erledigt _switch_roh vorher)."""
        if t != "P":
            return True
        kl = self.kl
        if kl is None:
            return True
        self._touch()
        seite = kl.st["seite"]
        cur = self._kl_cur()
        try:
            alt = bool(self.zyngui.get_alt_mode())
        except Exception:
            alt = False
        try:
            if role == "REC":
                return self._kl_aktion("halten", None) or self._kl_neu()
            if role == "PLAY":
                return self._kl_aktion("an_aus", None) or self._kl_neu()
            if role == "TAP":
                self.do_tap()
                return True
            if role.startswith("F"):
                n = int(role[1:]) - 1
                if seite == "auswahl":
                    rs = kl.richtungen()
                    ei = (cur["e"] // 8) * 8 + n + (4 if alt else 0)
                    if ei < len(rs[cur["r"]]["eintraege"]):
                        self._kl_aktion("eintrag", ei)
                elif seite == "wuerfel":
                    self._kl_aktion(["wuerfeln", "w_zurueck", "w_richtung", "merken"][n], None)
                elif seite == "morph":
                    if alt:
                        v = kl.aktuell()
                        if v:
                            self._flash(f"Ecke {n + 1}: {kl.ecke_setzen(n, v)}")
                    else:
                        self._flash(f"Ecke {n + 1}: ⚄ {kl.ecke_wuerfeln(n)}")
                else:
                    from .klangteppich import AKTIONEN
                    a = AKTIONEN[getattr(self, "kl_zeile", 0) % len(AKTIONEN)][0]
                    if n == 0:
                        self._kl_aktion("gesten_an", None)
                    elif n == 1:
                        self._kl_aktion("geste_weg", a)
                    elif n == 2:
                        self._kl_aktion("lernen", a)
                    else:
                        self._kl_aktion("gesten_std", None)
                return self._kl_neu()
            if role in ("UP", "DOWN", "LEFT", "RIGHT"):
                d = -1 if role in ("UP", "LEFT") else 1
                if seite == "auswahl":
                    rs = kl.richtungen()
                    if role in ("UP", "DOWN"):
                        cur["r"] = (cur["r"] + d) % len(rs)
                        cur["e"] = 0
                    else:
                        n = len(rs[cur["r"]]["eintraege"]) or 1
                        cur["e"] = (cur["e"] + d) % n
                elif seite == "morph":
                    x, y = kl.lenker.pos
                    if role in ("LEFT", "RIGHT"):
                        x += 0.1 * d
                    else:
                        y -= 0.1 * d
                    kl.morph_pos(max(0.0, min(1.0, x)), max(0.0, min(1.0, y)))
                elif seite == "steuerung" and role in ("UP", "DOWN"):
                    from .klangteppich import AKTIONEN
                    self.kl_zeile = (getattr(self, "kl_zeile", 0) + d) % len(AKTIONEN)
                elif seite == "wuerfel" and role in ("LEFT", "RIGHT"):
                    self._kl_aktion("w_zurueck" if d < 0 else "wuerfeln", None)
                return self._kl_neu()
        except Exception as e:
            log.warning(f"Klangteppich Taste {role}: {e}")
            self._flash(f"Klangteppich: {e}")
        return True

    def _kl_neu(self):
        self.kl_sig = None
        self.draw_klang()
        return True

    def klang_sel(self, t="S"):
        kl = self.kl
        if kl is None or t not in ("S", "B"):
            return True
        seite = kl.st["seite"]
        cur = self._kl_cur()
        if seite == "auswahl":
            self._kl_aktion("eintrag", cur["e"])
        elif seite == "wuerfel":
            self._kl_aktion("wuerfeln", None)
        elif seite == "morph":
            self._kl_aktion("morph_um", None)
        else:
            from .klangteppich import AKTIONEN
            self._kl_aktion("lernen", AKTIONEN[getattr(self, "kl_zeile", 0) % len(AKTIONEN)][0])
        return self._kl_neu()

    def klang_fremd(self, name, t):
        """ZS3 / PAD in der Klangteppich-Seite."""
        if t != "S":
            return True
        if name == "ZS3":
            self._kl_weiter(1)
        elif name == "PAD":
            self._kl_aktion("wuerfeln", None)
            self._kl_neu()
        return True

    def klang_dreh(self, role, dval):
        kl = self.kl
        if kl is None:
            return True
        i = max(0, min(3, role))
        d = 1 if dval > 0 else -1
        # Regler gedrückt halten und drehen = was er einstellt durchschalten (wie in den anderen Apps).
        # Der Zynthian zählt das Drehen beim Drücken mit – dann löst das Loslassen nichts aus (kein Grundwert).
        try:
            pr = self.zyngui.zynpot_pr_state
            if pr[i] > 0:
                pr[i] += 1
                neu = kl.regler_umbelegen(kl.st["seite"], i, d)
                self.kl_regler_gedrueckt = i
                self._flash(f"Regler {i + 1} → {regler_name(neu)}")
                self.canvas.after(1500, self._kl_regler_los)
                return self._kl_neu()
        except (AttributeError, IndexError, TypeError):
            pass
        was = kl.regler_belegung(kl.st["seite"])[i]
        cur = self._kl_cur()
        if was == "eintrag":
            n = len(kl.richtungen()[cur["r"]]["eintraege"]) or 1
            cur["e"] = (cur["e"] + d) % n
        elif was == "richtung":
            cur["r"] = (cur["r"] + d) % len(kl.richtungen())
            cur["e"] = 0
        elif was == "zeile":
            from .klangteppich import AKTIONEN
            self.kl_zeile = (getattr(self, "kl_zeile", 0) + d) % len(AKTIONEN)
        else:
            kl.regler(was, dval)
            self._flash(f"{regler_name(was)}: {kl.regler_text(was)}")
        return self._kl_neu()

    def _kl_regler_los(self):
        """Umbelegen beendet (Regler losgelassen oder 1,5 s Ruhe): Markierung weg."""
        try:
            pr = self.zyngui.zynpot_pr_state
            i = getattr(self, "kl_regler_gedrueckt", None)
            if i is not None and pr[i] > 0:
                self.canvas.after(500, self._kl_regler_los)
                return
        except (AttributeError, IndexError, TypeError):
            pass
        if getattr(self, "kl_regler_gedrueckt", None) is not None:
            self.kl_regler_gedrueckt = None
            if self.mode == "klang":
                self._kl_neu()

    def klang_regler_druck(self, i, t):
        """Regler kurz drücken: Wähl-Regler = antippen; sonst zurück auf den Grundwert."""
        kl = self.kl
        if kl is None:
            return True
        i = max(0, min(3, i))
        was = kl.regler_belegung(kl.st["seite"])[i]
        if was in WAEHLEN:
            return self.klang_sel(t)
        kl.regler_grundwert(was)
        self._flash(f"{regler_name(was)}: zurück auf {kl.regler_text(was)}")
        return self._kl_neu()

    def klang_zurueck(self):
        kl = self.kl
        if kl is not None and kl.lern_aktion:
            kl.geste_lernen_abbrechen()
            return self._kl_neu()
        self.mode = "mix"
        self.sig = None
        return True

    # ------------------------------------------------------------------------------------------------------------------
    # Tastenlicht – eine Quelle: was die Tasten hier tun
    def klang_leds(self, ws, col):
        """LEDs der Klangteppich-Seite – aus klang_karte() (dieselbe Quelle wie Tastenkarte und Menü-Licht)."""
        if self.kl is None:
            return
        k = self.klang_karte()
        self._karte_malen(ws, col, k, nur=set(k))

    def klang_karte(self):
        """karte() der Klangteppich-Seite: {TASTE: (beschriftung, rgb)} plus DREH1–DREH4."""
        kl = self.kl
        if kl is None:
            return {}
        try:
            alt = bool(self.zyngui.get_alt_mode())
        except Exception:
            alt = False
        k = {}

        def setz(name, text, rgb, f=1.0):
            k[name] = (text, (int(rgb[0] * f), int(rgb[1] * f), int(rgb[2] * f)))
        aus = (10, 6, 2)
        gold, gruen, rot, orange, violett = (150, 100, 20), (0, 140, 40), (160, 10, 10), (160, 60, 0), (110, 20, 140)
        st = kl.st
        seite = st["seite"]
        akt = st.get("aktuell") or {}
        ref = akt.get("ref") if st["quelle"] == "einzeln" else None
        rs = kl.richtungen()
        cur = self._kl_cur()
        for n in range(4):
            name = f"F{n + 1}"
            if seite == "auswahl":
                ei = (cur["e"] // 8) * 8 + n + (4 if alt else 0)
                r = rs[cur["r"]]
                if ei < len(r["eintraege"]):
                    spielt = ref and ref[0] == cur["r"] and ref[1] == ei
                    e_ = r["eintraege"][ei]
                    setz(name, str(e_.get("name", e_) if isinstance(e_, dict) else e_), r["led"], 1.0 if spielt else 0.18)
                else:
                    setz(name, "", aus)
            elif seite == "wuerfel":
                setz(name, ["⚄ würfeln", "◀ zurück", "Richtung", "★ merken"][n], [orange, gold, gold, gruen][n],
                     1.0 if n == 0 else 0.5)
            elif seite == "morph":
                e = kl.ecke(n) or {}
                rr = e.get("ref")
                from .klangteppich import morph_gewichte
                g = morph_gewichte(*kl.lenker.pos)[n] if st["quelle"] == "morph" else 0.0
                setz(name, f"Ecke {n + 1}" + (" · ALT: setzen" if alt else " · würfeln"),
                     rs[rr[0]]["led"] if rr and rr[0] < len(rs) else (120, 110, 90), 0.15 + 0.85 * g)
            else:
                setz(name, ["Gesten an/aus", "Geste löschen", "anlernen", "Standard"][n],
                     [gruen if st.get("gesten_an") else rot, rot, gold, gold][n], 0.8 if n == 0 else 0.45)
        setz("REC", "❄ Halten", (120, 110, 90), 1.0 if kl.halten else 0.12)
        setz("PLAY", "Klangteppich an/aus", gruen if kl.ist_an() else rot, 1.0 if kl.ist_an() else 0.25)
        setz("STOP", "Panik", (90, 0, 10))
        setz("ZS3", "Seite weiter", gold)
        setz("PAD", "⚄ würfeln", orange, 0.8)
        setz("SEL", "antippen", (120, 110, 90))
        setz("BACK", "zurück", (150, 60, 20), 0.7)
        setz("ALT", "zweite Belegung", violett, 1.0 if alt else 0.3)
        pf = 0.6 if seite in ("auswahl", "morph", "steuerung") else 0.25
        for t_ in ("UP", "DOWN", "LEFT", "RIGHT"):
            setz(t_, {"UP": "▲", "DOWN": "▼", "LEFT": "◀", "RIGHT": "▶"}[t_], gold, pf)
        setz("TEMPO", "Tap-Tempo", (140, 120, 0), 0.35)
        try:
            bel = kl.regler_belegung(seite)
            for i in range(4):
                k[f"DREH{i + 1}"] = (regler_name(bel[i]), gold)
        except Exception:
            pass
        return k


MORPH_UNTER = {"lenken": "die Handpan lenkt", "treiben": "treibt von selbst", "fest": "steht fest"}
MORPH_ERKL = {"lenken": "Hohe Töne ziehen nach oben, tiefe nach unten, kräftige Schläge nach rechts, leise nach links. "
                        "Der Punkt gleitet mit der Trägheit hinterher.",
              "treiben": "Wandert langsam von selbst; dein Spiel lenkt mit. Spielst du nicht, übernimmt der Bogen.",
              "fest": "Bleibt, wo du ihn hinsetzt – mit dem Finger oder den Pfeilen."}
