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
    if str(was).startswith("b:"):
        from . import klang_bearbeiten as KB
        for tab in (KB.SCHICHT, KB.ATMO, KB.RAUM):
            if was[2:] in tab:
                return tab[was[2:]]["titel"]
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
        """ZS3: nächster Reiter des gewählten Aufbaus (jeweils seine erste Seite)."""
        from .klangteppich import reiter, reiter_von
        kl = self.kl
        tabs = reiter(self._kl_aufbau())
        i = (reiter_von(self._kl_aufbau(), kl.st["seite"]) + d) % len(tabs)
        kl.seite(tabs[i][2][0])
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

    def _kl_aufbau(self):
        a = self.settings.get("klang_aufbau", "a")
        return a if a in ("a", "b", "c") else "a"

    def _kl_quelle(self):
        """Wer lenkt den Klangteppich? – höchstens alle 2 s neu bestimmen (für Kopf und Signalweg)."""
        jetzt = time.monotonic()
        if jetzt - getattr(self, "_klq_zeit", -9.0) > 2.0:
            self._klq_zeit = jetzt
            try:
                from . import anschluesse
                lst = anschluesse.liste(self.bridge, self.settings)
                self._klq = (anschluesse.klang_quelle(lst, self.settings), lst)
            except Exception as e:
                log.debug(f"Klangteppich-Quelle: {e}")
                self._klq = getattr(self, "_klq", ("", {"ein": [], "aus": []}))
        return getattr(self, "_klq", ("", {"ein": [], "aus": []}))

    def _draw_klang_inhalt(self, kl):
        cv = self.canvas
        self.kl_hits = []
        W, H = self._geom()
        st = kl.stand()
        self._kl_stand = st
        aufbau = self._kl_aufbau()
        from .klangteppich import reiter_von
        if reiter_von(aufbau, st["seite"]) < 0 and st["seite"] != "bearbeiten":   # nicht in diesem Aufbau: erste Seite
            from .klangteppich import reiter
            kl.seite(reiter(aufbau)[0][2][0])
            st = kl.stand()
            self._kl_stand = st
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        BH, RW, HILFE = 46, 146, 20
        TH = 92 if aufbau == "b" else 62
        if aufbau == "b":
            self._kl_signalweg(st, W, TH)
        else:
            self._kl_kopf(st, W, TH)
        self._kl_regler(st, W - RW, TH + 4, RW, H - TH - BH - HILFE - 8)
        self._kl_leiste(st, W, H - BH, BH)
        cv.create_text(10, H - BH - HILFE / 2 - 2, anchor="w", font=self.f_tiny, fill=P["tx2"],
                       text=self._clip_text(self._kl_hilfe(st["seite"]), W - 20, self.f_tiny))
        seite = st["seite"]
        x0, y0, x1, y1 = 8, TH + 6, W - RW - 8, H - BH - HILFE - 6
        if seite == "auswahl":
            self._kl_auswahl(st, x0, y0, x1, y1)
        elif seite == "wuerfel":
            self._kl_wuerfel(st, x0, y0, x1, y1)
        elif seite == "morph":
            self._kl_morph(st, x0, y0, x1, y1)
        elif seite == "uebersicht":
            self._kl_uebersicht(st, x0, y0, x1, y1)
        elif seite == "eingang":
            self._kl_eingang(st, x0, y0, x1, y1)
        elif seite == "ausgang":
            self._kl_ausgang(st, x0, y0, x1, y1)
        elif seite == "toene":
            self._kl_toene(st, x0, y0, x1, y1)
        elif seite == "rhythmus":
            self._kl_rhythmus(st, x0, y0, x1, y1)
        elif seite == "bearbeiten":
            self._kl_bearbeiten(st, x0, y0, x1, y1)
        else:
            self._kl_gesten(st, x0, y0, x1, y1)

    def _kl_hilfe(self, seite):
        return {"auswahl": "💡 Klang antippen = spielen · 1 s halten = live bearbeiten · Richtung oben wählen",
                "wuerfel": "💡 Würfeln baut einen neuen Klang · ★ Merken legt ihn unter „Eigene“",
                "morph": "💡 Dein Spiel schiebt den Punkt · Ecke antippen = nächster Klang",
                "steuerung": "💡 Zeile antippen, dann die Geste vorspielen",
                "uebersicht": "💡 Karte antippen oder F1–F4 · ZS3 blättert",
                "eingang": "💡 Eingang antippen = er lenkt den Klangteppich",
                "ausgang": "💡 Spielt in die Spur „Klangteppich“ im Mischpult",
                "toene": "💡 Ton antippen = er spielt den Teppich nicht mehr an (nochmal = wieder an)",
                "rhythmus": "💡 F1/F2 Rhythmus · Schritt antippen ändert ihn · F3 nur neue Töne · F4 Tupfer",
                "bearbeiten": "💡 F1–F3 Schicht · F4 Geräusch/Raum · ▲▼ Zeile · ◀▶ Wert · klingt sofort · BACK = fertig",
                }.get(seite, "") + "   ·   Regler drücken = Grundwert · halten + drehen = umbelegen"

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

    def _kl_name_unter(self, st):
        v = st.get("aktuell") or {}
        if st["quelle"] == "morph":
            return "Morph", MORPH_UNTER.get(st["morph"]["modus"], "")
        if v:
            ref = v.get("ref")
            rs = self.kl.richtungen()
            unter = (rs[ref[0]]["name"] if ref and ref[0] < len(rs) else ("gewürfelt" if v.get("gewuerfelt") else "")) \
                + " · " + {"instrument": "Instrument", "vibe": "Vibe", "geraeusch": "Geräusch"}.get(v.get("art"), "")
            return v.get("name", "?"), unter
        return "Klangteppich", "Hintergrundklänge zu deinem Spiel"

    def _kl_kern_text(self, st):
        kern = st["kern"]
        stat = st.get("stat") or {}
        if st.get("proben") and kern != "baut":
            return st["proben"], P["gold"]              # „Echte Aufnahmen: 12/45“ – während sie vorbereitet werden
        if kern == "baut":
            return st["bau"].get("text") or "baut …", P["gold"]
        if kern == "fehler":
            return "Klangkern: Fehler", P["rose"]
        if kern == "laeuft":
            return f"Last {stat.get('last', 0):.0f} % · {stat.get('stimmen', 0)} Stimmen", P["tx2"]
        if kern == "startet":
            return "startet …", P["gold"]
        return "", P["tx2"]

    def _kl_an_halten(self, st, rechts, y0, y1):
        """Rechts oben: ❄ Halten (REC) und ● AN (PLAY) – mit der Taste darunter. Gibt die linke Kante zurück."""
        an = st["aktiv"]
        w_an, w_h = 84, 84
        self._kl_knopf(rechts - w_an, y0, rechts, y1, "● AN" if an else "○ AUS", "an_aus", None,
                       fill=P["emerald"] if an else P["card2"], fg=P["black"] if an else P["tx2"], font=self.f_small,
                       sub="PLAY")
        x = rechts - w_an - 6
        self._kl_knopf(x - w_h, y0, x, y1, "❄ Halten", "halten", None,
                       fill="#efe3c8" if st["halten"] else P["card2"], fg=P["black"] if st["halten"] else P["champ"],
                       font=self.f_small, sub="REC")
        return x - w_h - 8

    def _kl_kopf(self, st, W, TH):
        """Kopf (Aufbau A und C): links groß, was spielt und woher es hört · rechts Halten und AN."""
        cv = self.canvas
        an = st["aktiv"]
        farbe = self._kl_farbe(st) if an else P["tx2"]
        name, unter = self._kl_name_unter(st)
        links = self._kl_an_halten(st, W - 8, 6, TH - 4)
        self.rrect(8, 6, links, TH - 4, 10, fill=P["card"], outline=P["line"])
        cv.create_rectangle(8, 10, 13, TH - 8, fill=farbe, outline="")
        cv.create_oval(22, TH / 2 - 7, 36, TH / 2 + 7, fill=farbe, outline="")
        tw = (links - 50) * 0.55
        cv.create_text(46, TH / 2 - 9, anchor="w", text=self._clip_text(name, tw, self.f_big), font=self.f_big,
                       fill=farbe if an else P["tx2"])
        ktxt, kfarbe = self._kl_kern_text(st)
        cv.create_text(46, TH / 2 + 13, anchor="w", text=self._clip_text(unter + (f" · {ktxt}" if ktxt else ""), tw,
                                                                         self.f_tiny),
                       font=self.f_tiny, fill=kfarbe if st["kern"] in ("fehler", "baut") else P["tx2"])
        q = self._kl_quelle()[0]
        rx = links - 12
        cv.create_text(rx, TH / 2 - 9, anchor="e", text="hört auf", font=self.f_tiny, fill=P["tx2"])
        cv.create_text(rx, TH / 2 + 8, anchor="e", text=self._clip_text("🎹 " + q, (links - 50) * 0.42, self.f_small),
                       font=self.f_small, fill=P["champ"])
        self.kl_hits.append((46 + tw, 6, links, TH - 4, "quelle", None))

    def _kl_signalweg(self, st, W, TH):
        """Kopf (Aufbau B): ① Eingang → ② Klang → ③ Bewegung → ④ Ausgang – jede Stufe antippbar."""
        from .klangteppich import reiter, reiter_von
        cv = self.canvas
        aktiv = reiter_von("b", st["seite"])
        name, unter = self._kl_name_unter(st)
        q = self._kl_quelle()[0]
        m = st["morph"]
        morph_an = st["quelle"] == "morph" and st["aktiv"]
        gesten = (self.kl.st.get("gesten_an"))
        stufen = [
            ("① EINGANG", "🎹 " + q.split(" (")[0], ("erkannt: " + q.split("(", 1)[1].rstrip(")")) if "(" in q else "antippen = wählen"),
            ("② KLANG", name, unter),
            ("③ BEWEGUNG", ("Morph: " + MORPH_TEXT_KURZ.get(m["modus"], "")) if morph_an else "Morph: aus",
             "Gesten an" if gesten else "Gesten aus"),
            ("④ AUSGANG", ("● spielt" if st["aktiv"] else "○ aus") + (" · ❄ hält" if st["halten"] else ""),
             "Spur „Klangteppich“"),
        ]
        pf = 20
        sw = (W - 16 - 3 * pf) / 4
        tabs = reiter("b")
        for i, (t1, t2, t3) in enumerate(stufen):
            x0 = 8 + i * (sw + pf)
            gew = i == aktiv
            fill = "#2e2414" if gew else P["card"]
            self.rrect(x0, 6, x0 + sw, TH - 4, 10, fill=fill, outline=P["gold"] if gew else P["line"], width=2 if gew else 1)
            cv.create_text(x0 + 10, 18, anchor="w", text=t1, font=self.f_tiny, fill=P["gold"] if gew else P["tx2"])
            farbe = (P["emerald"] if st["aktiv"] else P["tx2"]) if i == 3 else (self._kl_farbe(st) if i == 1 and st["aktiv"]
                                                                                else P["champ"])
            cv.create_text(x0 + 10, 42, anchor="w", text=self._clip_text(t2, sw - 18, self.f_mid), font=self.f_mid, fill=farbe)
            cv.create_text(x0 + 10, 66, anchor="w", text=self._clip_text(t3, sw - 18, self.f_tiny), font=self.f_tiny,
                           fill=P["tx2"])
            self.kl_hits.append((x0, 6, x0 + sw, TH - 4, "tab", tabs[i][0]))
            if i < 3:
                cv.create_text(x0 + sw + pf / 2, TH / 2, text="➜", font=self.f_small, fill=P["gold_dim"])

    def _kl_knopf(self, x0, y0, x1, y1, text, art, extra, fill=None, fg=None, font=None, outline=None, r=8, sub=None):
        cv = self.canvas
        self.rrect(x0, y0, x1, y1, r, fill=fill or P["card2"], outline=outline or "", width=2 if outline else 1)
        if sub:
            cv.create_text((x0 + x1) / 2, (y0 + y1) / 2 - 7, text=text, font=font or self.f_mid, fill=fg or P["champ"],
                           width=max(20, x1 - x0 - 10), justify="center")
            cv.create_text((x0 + x1) / 2, y1 - 9, text=sub, font=self.f_tiny,
                           fill=P["black"] if fill in (P["gold"], P["emerald"], "#efe3c8") else P["tx2"])
        else:
            cv.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=text, font=font or self.f_mid, fill=fg or P["champ"],
                           width=max(20, x1 - x0 - 10), justify="center")
        self.kl_hits.append((x0, y0, x1, y1, art, extra))

    def _kl_regler(self, st, x0, y0, w, h):
        cv = self.canvas
        kl = self.kl
        namen = kl.regler_belegung(st["seite"])
        zh = h / 4
        gedrueckt = getattr(self, "kl_regler_gedrueckt", None)
        for i, was in enumerate(namen):
            ya = y0 + i * zh
            umbelegen = gedrueckt == i
            self.rrect(x0, ya + 2, x0 + w - 8, ya + zh - 4, 8, fill="#2a2014" if umbelegen else P["card"],
                       outline=P["gold"] if umbelegen else P["line"], width=2 if umbelegen else 1)
            cx, cy, r = x0 + 22, ya + zh / 2 - 1, min(16, zh / 2 - 10)
            if was in WAEHLEN:
                wert, txt = 0.0, WAEHLEN[was][1]
            else:
                wert, txt = kl.regler_wert(was), kl.regler_text(was)
            cv.create_arc(cx - r, cy - r, cx + r, cy + r, start=-45, extent=270, style="arc", outline=P["line"], width=4)
            if was not in WAEHLEN:
                cv.create_arc(cx - r, cy - r, cx + r, cy + r, start=225, extent=-270 * max(0.0, min(1.0, wert)),
                              style="arc", outline=P["gold"], width=4)
            cv.create_text(cx, cy, text=str(i + 1), font=self.f_tiny, fill=P["tx2"])
            cv.create_text(x0 + 46, cy - 8, anchor="w", text=self._clip_text(regler_name(was), w - 62, self.f_small),
                           font=self.f_small, fill=P["gold2"] if umbelegen else P["champ"])
            cv.create_text(x0 + 46, cy + 9, anchor="w", text="drehen = Belegung" if umbelegen else
                           self._clip_text(txt, w - 62, self.f_tiny), font=self.f_tiny, fill=P["tx2"])
            if kl.regler_umbelegt(st["seite"], i):          # goldener Punkt: hier liegt etwas anderes als ab Werk
                cv.create_oval(x0 + w - 22, ya + 7, x0 + w - 14, ya + 15, fill=P["gold"], outline="")

    def _kl_leiste(self, st, W, y, h):
        """Reiter des gewählten Aufbaus (ZS3 = nächster, nochmal = zweite Seite des Reiters) und ⇠ Mischpult."""
        from .klangteppich import reiter, reiter_von
        cv = self.canvas
        tabs = reiter(self._kl_aufbau())
        aktiv = reiter_von(self._kl_aufbau(), st["seite"])
        cv.create_line(8, y + 1, W - 8, y + 1, fill=P["gold_dim"])
        zw = 128
        bw = (W - 16 - 6 * len(tabs) - zw) / len(tabs)
        x = 8
        for i, (key, text, seiten) in enumerate(tabs):
            an = aktiv >= 0 and i == aktiv                 # (Bearbeiten gehört zu keinem Reiter)
            label = text
            if an and len(seiten) > 1:                      # zwei Seiten in einem Reiter: kleine Striche zeigen, wo man ist
                k = seiten.index(st["seite"])
                label += "  " + "".join("▮" if j == k else "▯" for j in range(len(seiten)))
            self._kl_knopf(x, y + 6, x + bw, y + h - 6, label, "tab", key, fill=P["gold"] if an else P["card2"],
                           fg=P["black"] if an else P["champ"], font=self.f_small if len(tabs) > 4 else self.f_mid)
            if an and len(tabs) <= 4:
                self.rrect(x + bw - 34, y + 10, x + bw - 6, y + 24, 4, fill=P["black"], outline="")
                cv.create_text(x + bw - 20, y + 17, text="ZS3", font=self.f_tiny, fill=P["gold"])
            x += bw + 6
        self._kl_knopf(W - 8 - zw, y + 6, W - 8, y + h - 6, "⇠ Mischpult  BACK", "zurueck", None, fill=P["bg"], fg=P["gold"],
                       outline=P["gold_dim"], font=self.f_tiny)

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
        """Richtungen als Reihe oben (Farbe = Richtung), darunter die 8 Klänge der Richtung als Kacheln 4 × 2."""
        cv = self.canvas
        kl = self.kl
        rs = kl.richtungen()
        cur = self._kl_cur()
        akt = st.get("aktuell") or {}
        ref = akt.get("ref") if st["quelle"] == "einzeln" else None
        eigen_name = akt.get("name") if st["quelle"] == "einzeln" and not ref else None
        # Richtungen als Reihe
        ch = 30
        n = len(rs)
        cw = (x1 - x0 - (n - 1) * 4) / max(1, n)
        for i, r in enumerate(rs):
            cx0 = x0 + i * (cw + 4)
            gew = i == cur["r"]
            spielt = (ref and ref[0] == i) or (eigen_name and r["key"] == "eigene"
                                                 and any(e.get("name") == eigen_name for e in r["eintraege"]))
            self.rrect(cx0, y0, cx0 + cw, y0 + ch, 14, fill=_mix(P["bg"], r["farbe"], 0.38) if gew else P["card"],
                       outline=r["farbe"] if (gew or spielt) else P["line"], width=2 if gew else 1)
            cv.create_text(cx0 + cw / 2, y0 + ch / 2, text=self._clip_text(("● " if spielt else "") + r["name"], cw - 6,
                                                                            self.f_tiny),
                           font=self.f_tiny, fill=P["champ"] if gew else _mix(P["tx2"], r["farbe"], 0.35))
            self.kl_hits.append((cx0, y0, cx0 + cw, y0 + ch, "richtung", i))
        # Klänge: 4 × 2
        r = rs[cur["r"]]
        ein = r["eintraege"]
        seite0 = (cur["e"] // 8) * 8
        gy0 = y0 + ch + 6
        extra_zeile = 34 if self._kl_aufbau() == "b" else 0
        gy1 = y1 - extra_zeile
        cols, rows = 4, 2
        gw, gh = (x1 - x0) / cols, (gy1 - gy0) / rows
        try:
            alt = bool(self.zyngui.get_alt_mode())
        except Exception:
            alt = False
        if not ein:
            cv.create_text((x0 + x1) / 2, (gy0 + gy1) / 2, text="Noch nichts gemerkt – auf der Würfel-Seite ★ Merken",
                           font=self.f_mid, fill=P["tx2"], width=x1 - x0 - 20, justify="center")
        for k in range(8):
            ei = seite0 + k
            if ei >= len(ein):
                break
            e = ein[ei]
            cx, cy = x0 + (k % cols) * gw, gy0 + (k // cols) * gh
            spielt = (ref and ref[0] == cur["r"] and ref[1] == ei) or (r["key"] == "eigene" and e.get("name") == eigen_name)
            fokus = ei == cur["e"]
            fill = _mix(P["bg"], r["farbe"], 0.42) if spielt else P["card2"]
            ol = P["gold2"] if fokus else (r["farbe"] if spielt else P["line"])
            self.rrect(cx + 3, cy + 3, cx + gw - 3, cy + gh - 3, 10, fill=fill, outline=ol, width=3 if (fokus or spielt) else 1)
            taste = f"ALT F{k - 3}" if k >= 4 else f"F{k + 1}"
            hell = (k >= 4) == alt
            tw = 12 + len(taste) * 6
            self.rrect(cx + gw - 8 - tw, cy + 8, cx + gw - 8, cy + 23, 4, fill="#2d2418", outline="")
            cv.create_text(cx + gw - 8 - tw / 2, cy + 15, text=taste, font=self.f_tiny, fill=r["farbe"] if hell else P["tx2"])
            cv.create_text(cx + 12, cy + 16, anchor="w", text=self._clip_text(e.get("name", "?"), gw - tw - 26, self.f_small),
                           font=self.f_small, fill=P["champ"])
            cv.create_text(cx + 12, cy + gh * 0.62, anchor="w",
                           text=("▶ spielt" if spielt else
                                 ART_ZEICHEN.get(e.get("art"), "≈") + "  " + self._clip_text(e.get("kurz", ""), gw - 40, self.f_tiny)),
                           font=self.f_tiny if not spielt else self.f_small, fill=P["champ"] if spielt else P["tx2"])
            if r["key"] == "eigene":
                self._kl_knopf(cx + gw - 32, cy + gh - 28, cx + gw - 9, cy + gh - 8, "✕", "eigen_weg", ei,
                               fill=P["bg"], fg=P["rose"], font=self.f_tiny, r=6)
            self.kl_hits.append((cx, cy, cx + gw, cy + gh, "eintrag", ei))
        if len(ein) > 8:
            seiten = (len(ein) + 7) // 8
            cv.create_text(x1 - 6, gy1 + 2, anchor="ne", text=f"Seite {cur['e'] // 8 + 1}/{seiten} · ◀ ▶", font=self.f_tiny,
                           fill=P["tx2"])
        if extra_zeile:                                      # Aufbau B: Würfeln und Merken gleich hier
            yb = y1 - extra_zeile + 4
            hw = (x1 - x0 - 6) / 2
            self._kl_knopf(x0, yb, x0 + hw, y1, "⚄ Zufälligen Klang bauen  PAD", "wuerfeln", None, fill=P["bg"],
                           outline=P["gold_dim"], fg=P["champ"], font=self.f_small)
            self._kl_knopf(x0 + hw + 6, yb, x1, y1, "★ diesen merken", "merken", None, fill=P["bg"], outline=P["gold_dim"],
                           fg=P["emerald"], font=self.f_small)

    # -- Übersicht (Aufbau C) ------------------------------------------------------------------------------------------
    def _kl_uebersicht(self, st, x0, y0, x1, y1):
        cv = self.canvas
        kl = self.kl
        name, unter = self._kl_name_unter(st)
        morph_an = st["quelle"] == "morph" and st["aktiv"]
        ver = list(kl.st["verlauf"])
        ng = sum(1 for g in (kl.st.get("gesten") or {}).values() if g)
        n_klaenge = sum(len(r["eintraege"]) for r in kl.richtungen())
        karten = [
            ("≈", "Klänge", f"{n_klaenge} fertige Klänge in {len(kl.richtungen())} Richtungen. Einen antippen – er blendet weich über.",
             ("▶ " + name + (" · " + unter.split(" · ")[0] if unter else "")) if st["aktiv"] and not morph_an else "aus",
             P["emerald"] if st["aktiv"] and not morph_an else P["tx2"], "auswahl", "F1"),
            ("⚄", "Würfeln", "Baut einen neuen Klang aus Fläche, Stütze, Funke und Atmosphäre. Gute merken.",
             ("zuletzt: " + ver[-1].get("name", "")) if ver else "noch nichts gewürfelt", P["tx2"], "wuerfel", "F2"),
            ("✥", "Morph", "Vier Klänge in den Ecken – dein Spiel schiebt den Punkt: hoch/tief, laut/leise.",
             ("an · " + MORPH_UNTER.get(st["morph"]["modus"], "")) if morph_an else "aus",
             P["emerald"] if morph_an else P["tx2"], "morph", "F3"),
            ("✋", "Gesten", "Mit dem Instrument steuern: Ton halten, 2× tippen, zwei Töne zusammen.",
             (f"an · {ng} belegt" if kl.st.get("gesten_an") else f"aus · {ng} belegt"),
             P["emerald"] if kl.st.get("gesten_an") else P["tx2"], "steuerung", "F4"),
        ]
        g = 8
        kw, kh = (x1 - x0 - g) / 2, (y1 - y0 - g) / 2
        for i, (sym, titel, was, stand, sfarbe, seite, taste) in enumerate(karten):
            cx, cy = x0 + (i % 2) * (kw + g), y0 + (i // 2) * (kh + g)
            self.rrect(cx, cy, cx + kw, cy + kh, 12, fill=P["card"], outline=P["line"])
            cv.create_text(cx + 14, cy + 22, anchor="w", text=sym, font=self.f_big, fill=P["gold"])
            cv.create_text(cx + 14, cy + 50, anchor="w", text=titel, font=self.f_mid, fill=P["champ"])
            cv.create_text(cx + 14, cy + 66, anchor="nw", text=was, font=self.f_tiny, fill=P["tx2"], width=kw - 28)
            cv.create_text(cx + 14, cy + kh - 14, anchor="w", text=self._clip_text(stand, kw - 28, self.f_tiny),
                           font=self.f_tiny, fill=sfarbe)
            self.rrect(cx + kw - 40, cy + 10, cx + kw - 10, cy + 26, 4, fill="#2d2418", outline=P["gold_dim"])
            cv.create_text(cx + kw - 25, cy + 18, text=taste, font=self.f_tiny, fill=P["gold"])
            self.kl_hits.append((cx, cy, cx + kw, cy + kh, "seite", seite))

    # -- Eingang (Aufbau B) --------------------------------------------------------------------------------------------
    def _kl_eingang(self, st, x0, y0, x1, y1):
        cv = self.canvas
        lst = self._kl_quelle()[1]
        ein = [e for e in lst.get("ein", []) if e["art"] == "midi"]
        cv.create_text(x0 + 4, y0 + 10, anchor="w", font=self.f_small, fill=P["champ"],
                       text="Auf welchen Eingang hört der Klangteppich?")
        cv.create_text(x0 + 4, y0 + 28, anchor="w", font=self.f_tiny, fill=P["tx2"], width=x1 - x0 - 8,
                       text="Seine Töne lenken Morph und Gesten. Was dranhängt, wird erkannt (oder unter Ein- & Ausgänge gewählt).")
        ya = y0 + 44
        rh = 46
        if not ein:
            cv.create_text((x0 + x1) / 2, ya + 40, text="Noch kein MIDI-Eingang – Instrument einstecken und einen Ton spielen",
                           font=self.f_small, fill=P["tx2"], width=x1 - x0 - 20, justify="center")
        for e in ein[:max(1, int((y1 - ya - 40) // (rh + 4)))]:
            lenkt = "klang" in e["rollen"]
            self.rrect(x0, ya, x1, ya + rh, 10, fill="#2e2414" if lenkt else P["card"], outline=P["gold"] if lenkt else P["line"],
                       width=2 if lenkt else 1)
            cv.create_text(x0 + 14, ya + rh / 2, text="🎹", font=self.f_mid, fill=P["champ"] if e["aktiv"] else P["tx2"])
            cv.create_text(x0 + 34, ya + 15, anchor="w", text=self._clip_text(e["anschluss"] + (f" · {e['geraet']}" if e["geraet"] else ""),
                                                                              (x1 - x0) * 0.5, self.f_small),
                           font=self.f_small, fill=P["champ"])
            cv.create_text(x0 + 34, ya + 32, anchor="w", font=self.f_tiny, fill=P["tx2"],
                           text=self._clip_text(f"{e['typ_text']} · {e['grund']}" + (f" · {e['info']}" if e["info"] else ""),
                                                (x1 - x0) * 0.62, self.f_tiny))
            cv.create_text(x1 - 12, ya + rh / 2, anchor="e", text="≈ lenkt den Klangteppich" if lenkt else "antippen = lenkt",
                           font=self.f_tiny, fill=P["gold"] if lenkt else P["tx2"])
            self.kl_hits.append((x0, ya, x1, ya + rh, "lenker", e["name"]))
            ya += rh + 4
        self._kl_knopf(x0, y1 - 34, x0 + 260, y1, "⇄ alle Ein- & Ausgänge", "anschluesse", None, fill=P["bg"],
                       outline=P["gold_dim"], fg=P["gold"], font=self.f_small)

    # -- Töne: welche Handpan-Töne den Teppich anspielen ----------------------------------------------------------------
    def _kl_toene(self, st, x0, y0, x1, y1):
        from .klangteppich import notenname
        cv = self.canvas
        kl = self.kl
        cv.create_text(x0 + 4, y0 + 10, anchor="w", font=self.f_small, fill=P["champ"],
                       text="Welche Töne der Handpan spielen den Teppich an?")
        cv.create_text(x0 + 4, y0 + 28, anchor="w", font=self.f_tiny, fill=P["tx2"], width=x1 - x0 - 8,
                       text="Antippen = dieser Ton lässt den Teppich in Ruhe. Die Handpan selbst klingt immer.")
        noten = kl.gelernte_noten()
        aus = set(kl.st.get("aus_noten") or [])
        for n in sorted(aus):                         # ausgenommene immer zeigen, auch wenn gerade nicht gelernt
            if n not in noten:
                noten.append(n)
        noten.sort()
        ya = y0 + 46
        if not noten:
            cv.create_text((x0 + x1) / 2, ya + 40, text="Spiel ein paar Töne auf der Handpan – sie erscheinen hier",
                           font=self.f_small, fill=P["tx2"], width=x1 - x0 - 20, justify="center")
        cols = 6
        cw = (x1 - x0 - (cols - 1) * 6) / cols
        ch = 40
        for k, n in enumerate(noten[:18]):
            cx, cy = x0 + (k % cols) * (cw + 6), ya + (k // cols) * (ch + 6)
            weg = n in aus
            self.rrect(cx, cy, cx + cw, cy + ch, 10, fill=P["card"] if weg else "#2e2414",
                       outline=P["line"] if weg else P["gold"], width=1 if weg else 2)
            cv.create_text(cx + cw / 2, cy + ch / 2, text=("✕ " if weg else "") + notenname(n), font=self.f_mid,
                           fill=P["tx2"] if weg else P["champ"])
            self.kl_hits.append((cx, cy, cx + cw, cy + ch, "ton_aus", n))
        # Ausdünnen gut sichtbar zum Antippen
        yb = y1 - 2 * 38
        for i, was in enumerate(("jeder", "anschlag")):
            yy = yb + i * 38
            cv.create_text(x0 + 4, yy + 16, anchor="w", text=regler_name(was), font=self.f_small, fill=P["champ"])
            cv.create_text(x0 + 200, yy + 16, anchor="w", text=kl.regler_text(was), font=self.f_small, fill=P["gold"])
            self._kl_knopf(x1 - 96, yy + 2, x1 - 52, yy + 32, "−", "schritt", (was, -1), fill=P["card2"], font=self.f_mid, r=6)
            self._kl_knopf(x1 - 46, yy + 2, x1 - 2, yy + 32, "+", "schritt", (was, 1), fill=P["card2"], font=self.f_mid, r=6)

    # -- Rhythmus: welcher Anschlag den Teppich anspielt (Muster, Lebendig, Atempause, Tupfer) ------------------------
    def _kl_rhythmus(self, st, x0, y0, x1, y1):
        from .klangteppich import muster_text, muster_name
        cv = self.canvas
        kl = self.kl
        m = muster_text(kl.st.get("muster"))
        from .klangteppich import RASTER
        cv.create_text(x0 + 4, y0 + 9, anchor="w", font=self.f_small, fill=P["champ"],
                       text="Rhythmus: wann spielt der Teppich mit?")
        # Takt-Zeile: kommt MIDI-Clock (TR-8S …)? Dann zählt das Muster Schritte im Takt, sonst die Anschläge
        quelle, bpm = kl.takt_quelle()
        im_takt = bool(kl._wert("takt_an")) and quelle
        schritte = RASTER[int(kl._wert('raster')) % len(RASTER)][0]
        if im_takt and quelle == "Handpan":
            txt = f"♩ {bpm:.0f} BPM aus deinem Handpan-Spiel · Schritte in {schritte} – schnelle Wirbel stoßen nichts an"
        elif im_takt and quelle == "getippt":
            txt = f"♩ {bpm:.0f} BPM getippt (ALT + METRONOM, jeder Tipp = die Eins) · Schritte in " \
                f"{RASTER[int(kl._wert('raster')) % len(RASTER)][0]}"
        elif im_takt:
            txt = (f"♩ {bpm:.0f} BPM von „{quelle}“ · " if bpm else f"♩ Takt von „{quelle}“ · ") + \
                f"Schritte in {RASTER[int(kl._wert('raster')) % len(RASTER)][0]} – der Teppich landet auf dem Schlag"
        elif quelle:
            txt = f"♩ Takt von „{quelle}“ ist da – „Im Takt“ ist aus: das Muster zählt deine Anschläge"
        elif kl._wert("takt_an") and kl._wert("takt_auto"):
            txt = "Hört auf dein Tempo – spiel ein paar Takte im Puls (oder ALT + METRONOM tippen) · bis dahin zählt das Muster"
        else:
            txt = "Kein Takt – ALT + METRONOM im Takt tippen (oder MIDI-Clock) · sonst zählt das Muster deine Anschläge"
        cv.create_text(x0 + 4, y0 + 26, anchor="w", font=self.f_tiny, fill=P["gold"] if im_takt else P["tx2"],
                       text=self._clip_text(txt, x1 - x0 - 8, self.f_tiny))
        # Wahl: ◀ Name ▶
        ya = y0 + 36
        self._kl_knopf(x0, ya, x0 + 44, ya + 34, "◀", "m_wahl", -1, fill=P["card2"], font=self.f_mid, r=8)
        self._kl_knopf(x1 - 44, ya, x1, ya + 34, "▶", "m_wahl", 1, fill=P["card2"], font=self.f_mid, r=8)
        cv.create_text((x0 + x1) / 2, ya + 17, text=self._clip_text(muster_name(m), x1 - x0 - 110, self.f_mid),
                       font=self.f_mid, fill=P["gold"])
        # Schritte
        yb = ya + 40
        n = len(m)
        gap = 4
        cw = min(64.0, (x1 - x0 - (max(n, 8) - 1) * gap) / max(n, 8))
        ch = 44
        farbe = {"●": (P["gold"], "#3a2a10", P["gold2"]), "·": (P["gold_dim"], "#221a10", P["gold"]),
                 "?": ("#d9822b", "#2a1a0c", "#ffb26b"), "–": (P["line"], P["card"], P["tx2"])}
        for k, c in enumerate(m):
            cx = x0 + k * (cw + gap)
            rand, fuell, schrift = farbe[c]
            self.rrect(cx, yb, cx + cw, yb + ch, 8, fill=fuell, outline=rand, width=2 if c in "●?" else 1)
            cv.create_text(cx + cw / 2, yb + ch / 2 - 4, text={"●": "●", "·": "•", "?": "?", "–": "–"}[c],
                           font=self.f_mid if c != "·" else self.f_small, fill=schrift)
            cv.create_text(cx + cw / 2, yb + ch - 8, text=str(k + 1), font=self.f_tiny, fill=P["tx2"])
            self.kl_hits.append((cx, yb, cx + cw, yb + ch, "m_tipp", k))
        yc = yb + ch + 4
        cv.create_text(x0 + 4, yc + 13, anchor="w", font=self.f_tiny, fill=P["tx2"],
                       text=f"{n} Schritt{'e' if n != 1 else ''} · antippen: ● voll → • leise → ? vielleicht → – Pause")
        self._kl_knopf(x1 - 96, yc, x1 - 52, yc + 26, "−", "m_laenge", -1, fill=P["card2"], font=self.f_mid, r=6)
        self._kl_knopf(x1 - 46, yc, x1 - 2, yc + 26, "+", "m_laenge", 1, fill=P["card2"], font=self.f_mid, r=6)
        # Feinheiten: zwei Spalten, links der Takt, rechts das Ausdünnen
        yd = yc + 31
        sw = (x1 - x0 - 10) / 2
        zh = 33
        # (Nur neue Töne liegt auf F3 und auf den Reglern – hier sitzt dafür „Tempo aus der Handpan“)
        for i, was in enumerate(("takt_an", "lebendig", "takt_auto", "atem", "raster", "tupfer", "weiter", "echo_takt")):
            sx, sy = x0 + (i % 2) * (sw + 10), yd + (i // 2) * (zh + 4)
            if sy + zh > y1 + 2:
                break
            takt_teil = was in ("takt_an", "takt_auto", "raster", "weiter", "echo_takt")
            self.rrect(sx, sy, sx + sw, sy + zh, 8, fill=P["card"], outline=P["gold_dim"] if takt_teil and im_takt else P["line"])
            cv.create_text(sx + 8, sy + 9, anchor="w", text=regler_name(was), font=self.f_tiny, fill=P["tx2"])
            cv.create_text(sx + 8, sy + 23, anchor="w", text=self._clip_text(kl.regler_text(was), sw - 90, self.f_small),
                           font=self.f_small, fill=P["gold"] if kl._wert(was) else P["champ"])
            self._kl_knopf(sx + sw - 74, sy + 3, sx + sw - 40, sy + zh - 3, "−", "schritt", (was, -1), fill=P["card2"],
                           font=self.f_small, r=6)
            self._kl_knopf(sx + sw - 36, sy + 3, sx + sw - 2, sy + zh - 3, "+", "schritt", (was, 1), fill=P["card2"],
                           font=self.f_small, r=6)

    # -- Bearbeiten: einen Klang live nachstellen -----------------------------------------------------------------------
    def _kl_bearbeiten(self, st, x0, y0, x1, y1):
        from . import klang_bearbeiten as KB
        cv = self.canvas
        kl = self.kl
        v = kl.st.get("aktuell") if isinstance(kl.st.get("aktuell"), dict) else {}
        ziel = kl.bearb().get("ziel", "s0")
        # Ziele: Schicht 1–3, Geräusch, Raum
        n = len(KB.ZIELE)
        tw = (x1 - x0 - (n - 1) * 4) / n
        tasten = ["F1", "F2", "F3", "F4", "F4"]
        for i, z in enumerate(KB.ZIELE):
            tx = x0 + i * (tw + 4)
            an = z == ziel
            nm = KB.ziel_name(v, z)
            kurz = nm.split(" · ")
            self.rrect(tx, y0, tx + tw, y0 + 42, 8, fill=P["gold"] if an else P["card2"], outline=P["gold"] if an else P["line"])
            cv.create_text(tx + tw / 2, y0 + 13, text=kurz[0] + "  " + tasten[i], font=self.f_tiny,
                           fill=P["black"] if an else P["tx2"])
            cv.create_text(tx + tw / 2, y0 + 30, text=self._clip_text(kurz[-1] if len(kurz) > 1 else "", tw - 8, self.f_tiny),
                           font=self.f_tiny, fill=P["black"] if an else P["champ"])
            self.kl_hits.append((tx, y0, tx + tw, y0 + 42, "b_ziel", z))
        # Werte: zwei Spalten
        keys = KB.schluessel(ziel)
        zeile = getattr(self, "kl_b_zeile", 0) % len(keys)
        ya = y0 + 50
        unten = 38
        rows = (len(keys) + 1) // 2
        rh = min(40, (y1 - unten - ya) / max(1, rows))
        cw = (x1 - x0 - 8) / 2
        for k, key in enumerate(keys):
            cx = x0 + (k // rows) * (cw + 8)
            cy = ya + (k % rows) * rh
            fokus = k == zeile
            self.rrect(cx, cy + 1, cx + cw, cy + rh - 2, 6, fill=P["card2"] if fokus else P["card"],
                       outline=P["gold2"] if fokus else P["line"], width=2 if fokus else 1)
            e = KB.tabelle(ziel)[key]
            cv.create_text(cx + 8, cy + rh * 0.32, anchor="w", text=self._clip_text(e["titel"], cw * 0.5, self.f_tiny),
                           font=self.f_tiny, fill=P["champ"])
            cv.create_text(cx + 8, cy + rh * 0.70, anchor="w", text=self._clip_text(KB.text(v, ziel, key), cw - 80, self.f_tiny),
                           font=self.f_tiny, fill=P["gold"])
            bx0, bx1 = cx + cw * 0.5, cx + cw - 70
            by = cy + rh * 0.32
            cv.create_rectangle(bx0, by - 2, bx1, by + 2, fill=P["black"], outline="")
            cv.create_rectangle(bx0, by - 2, bx0 + (bx1 - bx0) * KB.anteil(v, ziel, key), by + 2, fill=P["gold"], outline="")
            self._kl_knopf(cx + cw - 64, cy + 4, cx + cw - 34, cy + rh - 6, "−", "b_schritt", (key, -1), fill=P["bg"],
                           font=self.f_small, r=6)
            self._kl_knopf(cx + cw - 30, cy + 4, cx + cw - 2, cy + rh - 6, "+", "b_schritt", (key, 1), fill=P["bg"],
                           font=self.f_small, r=6)
            self.kl_hits.append((cx, cy, cx + cw - 66, cy + rh, "b_zeile", k))
        # unten: Original · Speichern · Fertig
        yb = y1 - unten + 6
        bw = (x1 - x0 - 12) / 3
        self._kl_knopf(x0, yb, x0 + bw, y1, "↶ Original", "b_original", None, fill=P["bg"], outline=P["gold_dim"],
                       fg=P["gold"], font=self.f_small)
        self._kl_knopf(x0 + bw + 6, yb, x0 + 2 * bw + 6, y1, "★ Speichern (Eigene)", "b_speichern", None, fill=P["bg"],
                       outline=P["gold_dim"], fg=P["emerald"], font=self.f_small)
        self._kl_knopf(x0 + 2 * bw + 12, yb, x1, y1, "✓ Fertig  BACK", "b_fertig", None, fill=P["gold"], fg=P["black"],
                       font=self.f_small)

    # -- Ausgang (Aufbau B) --------------------------------------------------------------------------------------------
    def _kl_ausgang(self, st, x0, y0, x1, y1):
        cv = self.canvas
        kl = self.kl
        an = st["aktiv"]
        hw = (x1 - x0 - 8) / 2
        self._kl_knopf(x0, y0, x0 + hw, y0 + 64, "● Klangteppich spielt" if an else "○ Klangteppich ist aus", "an_aus", None,
                       fill=P["emerald"] if an else P["card2"], fg=P["black"] if an else P["champ"], font=self.f_mid, sub="PLAY")
        self._kl_knopf(x0 + hw + 8, y0, x1, y0 + 64, "❄ Halten: " + ("an – alles klingt weiter" if st["halten"] else "aus"),
                       "halten", None, fill="#efe3c8" if st["halten"] else P["card2"],
                       fg=P["black"] if st["halten"] else P["champ"], font=self.f_mid, sub="REC")
        ya = y0 + 76
        werte = ["lautstaerke", "hall", "echo", "raum"]
        zh = min(40, (y1 - ya - 40) / len(werte))
        for i, was in enumerate(werte):
            yy = ya + i * zh
            cv.create_text(x0 + 4, yy + zh / 2, anchor="w", text=regler_name(was), font=self.f_small, fill=P["champ"])
            bx0, bx1 = x0 + 130, x1 - 120
            v = kl.regler_wert(was)
            self.rrect(bx0, yy + zh / 2 - 5, bx1, yy + zh / 2 + 5, 5, fill=P["black"], outline=P["line"])
            cv.create_rectangle(bx0 + 1, yy + zh / 2 - 4, bx0 + 1 + (bx1 - bx0 - 2) * max(0.0, min(1.0, v)), yy + zh / 2 + 4,
                                fill=P["gold"], outline="")
            cv.create_text(bx1 + 8, yy + zh / 2, anchor="w", text=kl.regler_text(was), font=self.f_tiny, fill=P["tx2"])
            self._kl_knopf(x1 - 66, yy + 4, x1 - 36, yy + zh - 4, "−", "schritt", (was, -1), fill=P["card2"], font=self.f_small, r=6)
            self._kl_knopf(x1 - 32, yy + 4, x1 - 2, yy + zh - 4, "+", "schritt", (was, 1), fill=P["card2"], font=self.f_small, r=6)
        self._kl_knopf(x0, y1 - 34, x0 + 300, y1, "🎛 Spur „Klangteppich“ im Mischpult", "zur_spur", None, fill=P["bg"],
                       outline=P["gold_dim"], fg=P["gold"], font=self.f_small)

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
        # (fy1 − 52 statt − 40: ein langer Eck-Name unten rechts wie „Streicher-Teppich“ reichte sonst in das Wort hinein)
        cv.create_text((fx0 + fx1) / 2 + 6, fy1 - 52, anchor="w", text="tief", font=self.f_tiny, fill=P["tx2"])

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
        hinweis = (f"Halten ab {sek(st['schwelle'])}" if not st["kein_loslassen"] else
                   "⚠ Deine Handpan meldet das Loslassen nicht – Halten geht nicht, nimm Tippen oder Zusammen")
        lh = self._zeilenhoehe(self.f_tiny)
        nz = max(1, int(44 // lh))                     # Zeilen neben dem Knopf (Info + Hinweis teilen sie sich)
        hw = self._passend(hinweis, x1 - x0 - 270, self.f_tiny, max(1, nz - 1))
        it = self._passend(info, x1 - x0 - 270, self.f_tiny, max(1, nz - hw.count("\n") - 1))
        cv.create_text(x0 + 262, y0 - 2, anchor="nw", text=it, font=self.f_tiny, fill=P["tx2"])
        cv.create_text(x0 + 262, y0 - 2 + (it.count("\n") + 1) * lh, anchor="nw", text=hw, font=self.f_tiny,
                       fill=P["rose"] if st["kein_loslassen"] else P["tx2"])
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
               st.get("proben_n"), getattr(self, "kl_regler_gedrueckt", None), str(kl.st.get("regler")),
               self._kl_aufbau(), self._kl_quelle()[0], getattr(self, "_klq_zeit", 0) if st["seite"] == "eingang" else 0)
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
            if art == "eintrag":                       # 1 s halten = diesen Klang bearbeiten (live)
                self._kl_halten_stopp()
                self.kl_halte_timer = self.canvas.after(1000, self._kl_halten_fertig)
        except Exception as e:
            log.warning(f"Klangteppich Touch {art}: {e}")
            self._flash(f"Klangteppich: {e}")
        if self.mode != "klang":                   # die Aktion hat eine andere Seite geöffnet
            return
        self.kl_sig = None
        self.draw_klang()

    def klang_motion(self, ev):
        if getattr(self, "kl_drag", None) == "feld":
            self._kl_feld_setzen(ev.x, ev.y)

    def klang_release(self, ev):
        self.kl_drag = None
        self._kl_halten_stopp()

    def _kl_halten_stopp(self):
        t, self.kl_halte_timer = getattr(self, "kl_halte_timer", None), None
        if t is not None:
            try:
                self.canvas.after_cancel(t)
            except Exception:
                pass

    def _kl_halten_fertig(self):
        self.kl_halte_timer = None
        if self.mode != "klang" or self.kl is None:
            return
        self._kl_aktion("bearbeiten", None)
        self._kl_neu()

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
        elif art == "tab":                             # Reiter: antippen = seine erste Seite · nochmal = nächste Seite
            from .klangteppich import reiter
            seiten = next((t[2] for t in reiter(self._kl_aufbau()) if t[0] == extra), None)
            if seiten:
                s_ = kl.st["seite"]
                kl.seite(seiten[(seiten.index(s_) + 1) % len(seiten)] if s_ in seiten else seiten[0])
                if kl.lern_aktion:
                    kl.geste_lernen_abbrechen()
        elif art == "quelle":
            if self._kl_aufbau() == "b":
                kl.seite("eingang")
            else:
                return self.open_anschluesse(zurueck="klang")
        elif art == "anschluesse":
            return self.open_anschluesse(zurueck="klang")
        elif art == "lenker":
            from . import settings as st_
            neu = {"handpan_geraet": extra, "handpan_kanal": None}
            self.settings.update(neu)
            st_.save(self.settings, neu)
            self._klq_zeit = -9.0
            try:
                self.bridge.geraete.anstossen()
            except Exception:
                pass
            self._flash(f"≈ Der Klangteppich hört jetzt auf „{extra}“")
        elif art == "schritt":
            was, d = extra
            kl.regler(was, d)
            self._flash(f"{regler_name(was)}: {kl.regler_text(was)}")
        elif art == "m_wahl":
            self._flash(f"Rhythmus: {kl.muster_waehlen(extra)}")
        elif art == "m_tipp":
            from .klangteppich import muster_text
            m = kl.muster_schritt_tippen(extra)
            c = muster_text(m)[extra] if extra < len(m) else ""
            self._flash(f"Schritt {extra + 1}: " + {"●": "voll", "·": "leise", "?": "vielleicht", "–": "Pause"}.get(c, ""))
        elif art == "m_laenge":
            m = kl.muster_laenge(extra)
            self._flash(f"Rhythmus: {len(m)} Schritt{'e' if len(m) != 1 else ''}")
        elif art == "zur_spur":
            self.mode = "mix"
            try:
                self.selected = next(i for i, s_ in enumerate(self.strips) if s_["name"] == "Klangteppich")
            except StopIteration:
                pass
            self.mix_ansicht_setzen("spuren")
            return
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
        elif art == "ton_aus":
            from .klangteppich import notenname
            weg = kl.note_ausnehmen(extra)
            self._flash(f"{notenname(extra)}: spielt den Teppich " + ("nicht mehr an" if weg else "wieder an"))
        elif art == "bearbeiten":
            n = kl.bearb_start()
            self._flash(f"✎ „{n}“ bearbeiten – alles klingt sofort" if n else "Erst einen Klang spielen (nicht im Morph)")
        elif art == "b_ziel":
            kl.bearb_ziel(extra)
            self.kl_b_zeile = 0
        elif art == "b_zeile":
            self.kl_b_zeile = extra
        elif art == "b_schritt":
            from . import klang_bearbeiten as KB
            key, d = extra
            keys = KB.schluessel(kl.bearb().get("ziel", "s0"))
            if key in keys:
                self.kl_b_zeile = keys.index(key)
            t = kl.bearb_drehen(key, d)
            if t is not None:
                self._flash(f"{KB.tabelle(kl.bearb().get('ziel', 's0'))[key]['titel']}: {t}")
        elif art == "b_original":
            n = kl.bearb_original()
            self._flash(f"↶ wieder wie vorher: „{n}“" if n else "Kein Original")
        elif art == "b_speichern":
            n = kl.bearb_speichern()
            self._flash(f"★ „{n}“ gespeichert – Auswahl → Eigene" if n else "Nichts zum Speichern")
        elif art == "b_fertig":
            kl.bearb_ende()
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
                elif seite == "uebersicht":
                    self._kl_aktion("seite", ["auswahl", "wuerfel", "morph", "steuerung"][n])
                elif seite == "rhythmus":
                    if n < 2:
                        self._kl_aktion("m_wahl", -1 if n == 0 else 1)
                    elif n == 2:
                        kl.regler("nur_neue", -1 if kl._wert("nur_neue") else 1)
                        self._flash(f"Nur neue Töne: {kl.regler_text('nur_neue')}")
                    else:
                        kl._setzen("tupfer", 0.0 if kl._wert("tupfer") else 0.25)
                        self._flash(f"Tupfer: {kl.regler_text('tupfer')}")
                elif seite in ("eingang", "ausgang", "toene"):
                    pass
                elif seite == "bearbeiten":
                    if n < 3:
                        kl.bearb_ziel("s%d" % n)
                    else:
                        kl.bearb_ziel("raum" if kl.bearb().get("ziel") == "atmo" else "atmo")
                    self.kl_b_zeile = 0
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
                elif seite == "bearbeiten":
                    from . import klang_bearbeiten as KB
                    keys = KB.schluessel(kl.bearb().get("ziel", "s0"))
                    z_ = getattr(self, "kl_b_zeile", 0) % len(keys)
                    if role in ("UP", "DOWN"):
                        self.kl_b_zeile = (z_ + d) % len(keys)
                    else:
                        self._kl_aktion("b_schritt", (keys[z_], d))
                return self._kl_neu()
        except Exception as e:
            log.warning(f"Klangteppich Taste {role}: {e}")
            self._flash(f"Klangteppich: {e}")
        return True

    def _kl_neu(self):
        if self.mode != "klang":
            return True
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
        elif seite == "uebersicht":
            self._kl_aktion("seite", "auswahl")
        elif seite == "ausgang":
            self._kl_aktion("an_aus", None)
        elif seite == "eingang":
            return self.open_anschluesse(zurueck="klang")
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
        if kl is not None and kl.st.get("seite") == "bearbeiten":     # BACK beim Bearbeiten = fertig, zurück zur Auswahl
            kl.bearb_ende()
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
            elif seite == "uebersicht":
                setz(name, ["≈ Klänge", "⚄ Würfeln", "✥ Morph", "✋ Gesten"][n], gold, 0.6)
            elif seite == "rhythmus":
                an_ = [True, True, bool(kl._wert("nur_neue")), bool(kl._wert("tupfer"))][n]
                setz(name, ["◀ Rhythmus", "Rhythmus ▶", "nur neue Töne", "Tupfer kurz"][n], gold, 0.8 if an_ else 0.25)
            elif seite in ("eingang", "ausgang", "toene"):
                setz(name, "", aus)
            elif seite == "bearbeiten":
                z_ = kl.bearb().get("ziel", "s0")
                an_ = (z_ == "s%d" % n) if n < 3 else z_ in ("atmo", "raum")
                setz(name, ["Schicht 1", "Schicht 2", "Schicht 3", "Geräusch / Raum"][n], gold, 1.0 if an_ else 0.3)
            else:
                setz(name, ["Gesten an/aus", "Geste löschen", "anlernen", "Standard"][n],
                     [gruen if st.get("gesten_an") else rot, rot, gold, gold][n], 0.8 if n == 0 else 0.45)
        setz("REC", "❄ Halten", (120, 110, 90), 1.0 if kl.halten else 0.12)
        setz("PLAY", "Klangteppich an/aus", gruen if kl.ist_an() else rot, 1.0 if kl.ist_an() else 0.25)
        setz("STOP", "Panik", (90, 0, 10))
        setz("ZS3", "nächster Reiter", gold)
        setz("PAD", "⚄ würfeln", orange, 0.8)
        setz("SEL", "antippen", (120, 110, 90))
        setz("BACK", "zurück", (150, 60, 20), 0.7)
        setz("ALT", "zweite Belegung", violett, 1.0 if alt else 0.3)
        pf = 0.6 if seite in ("auswahl", "morph", "steuerung", "bearbeiten") else 0.25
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


MORPH_TEXT_KURZ = {"lenken": "lenkt", "treiben": "treibt", "fest": "fest"}
MORPH_UNTER = {"lenken": "dein Spiel lenkt", "treiben": "treibt von selbst", "fest": "steht fest"}
MORPH_ERKL = {"lenken": "Hohe Töne ziehen nach oben, tiefe nach unten, kräftige Schläge nach rechts, leise nach links. "
                        "Der Punkt gleitet mit der Trägheit hinterher.",
              "treiben": "Wandert langsam von selbst; dein Spiel lenkt mit. Spielst du nicht, übernimmt der Bogen.",
              "fest": "Bleibt, wo du ihn hinsetzt – mit dem Finger oder den Pfeilen."}
