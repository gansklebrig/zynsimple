# -*- coding: utf-8 -*-
"""
ZynSimple – Seite „⇄ Ein- & Ausgänge“: was ist angeschlossen, was ist es, wohin geht es?

Links die Eingänge (MIDI · DIN, MIDI · USB, Audio 1/2) – benannt nach dem Anschluss, darunter, was daran hängt
(erkannt oder von Hand gewählt, anschluesse.py), ein Lämpchen/Pegel und wohin es geht. Rechts die Ausgänge und ein Satz,
wie erkannt wird. Bewusst NICHT auf der Startseite als großer Knopf: erreichbar über ⋯ Mehr, Einstellungen und
die kleine Ecke der Startseite (halten), damit man beim Spielen nicht versehentlich hineintippt.

Antippen eines Eingangs → Auswahlblatt: Typ (Automatisch, Handpan / Tonpercussion, Keyboard …) und die Rollen
„≈ lenkt den Klangteppich“ und „🎹 Ton-Anzeige“. Ein Tipp wählt und schließt; BACK schließt.
Tasten: Pfeile/Regler wählen, SEL tippt an, BACK zurück. Gezeichnet wird flüssig (glatt.Zeichnung), alle 0,5 s nur die
Lämpchen und Pegel; nichts hier blockiert (Speichern über settings.save im Hintergrund).
"""
import logging
import time

from . import glatt
from .zeichen import P

log = logging.getLogger("zynsimple")

ZEILEN = 5


class AnschlussBaustein:
    def open_anschluesse(self, zurueck="mix"):
        self.an_st = {"seite": 0, "blatt": None, "zurueck": zurueck, "t": 0.0}
        self.mode = "anschluesse"
        self.fokus_i = 0
        try:
            g = getattr(self.bridge, "geraete", None)
            if g is not None and not g.lauf:
                g.start()
        except Exception:
            pass
        self._an_messer()
        self.draw_anschluesse()

    def _an_messer(self):
        try:
            from . import eingang_messer
            m = eingang_messer.messer()
            m.anstossen()
            return m.pegel()
        except Exception:
            return None

    def _an_liste(self):
        from . import anschluesse
        return anschluesse.liste(self.bridge, self.settings, pegel=self._an_messer())

    def tick_anschluesse(self):
        if self.mode != "anschluesse":
            return
        st = self.an_st
        if time.monotonic() - st.get("t", 0) >= 0.5:
            self.draw_anschluesse()

    def draw_anschluesse(self):
        with glatt.Zeichnung(self, "anschluesse"):
            self._an_zeichnen()
        self._fokus_zeichnen()

    def _an_zeichnen(self):
        from . import anschluesse as A
        cv = self.canvas
        self.trk_hits = []
        st = self.an_st
        st["t"] = time.monotonic()
        W, H = self._geom()
        lst = self._an_liste()
        st["liste"] = lst
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        cv.create_text(14, 24, anchor="w", text="⇄ Ein- & Ausgänge", font=self.f_big, fill=P["gold"])
        cv.create_text(W - 14, 24, anchor="e", text="was ist angeschlossen – und wohin geht es?", font=self.f_tiny,
                       fill=P["tx2"])
        # ---- Eingänge
        lw = int(W * 0.655)
        bar = 46
        y0 = 50
        cv.create_text(16, y0 + 6, anchor="w", text="EINGÄNGE · antippen = was ist es?", font=self.f_tiny, fill=P["tx2"])
        ein = lst["ein"]
        seiten = max(1, -(-len(ein) // ZEILEN))
        st["seite"] = max(0, min(st["seite"], seiten - 1))
        rh = (H - bar - y0 - 22) / ZEILEN
        rechts = lw - (44 if seiten > 1 else 0)
        for j, e in enumerate(ein[st["seite"] * ZEILEN:(st["seite"] + 1) * ZEILEN]):
            i = st["seite"] * ZEILEN + j
            ya, yb = y0 + 16 + j * rh, y0 + 16 + (j + 1) * rh - 5
            self._an_zeile(e, i, 8, ya, rechts, yb)
        if seiten > 1:
            self._tbtn(rechts + 6, y0 + 16, lw, y0 + 16 + 2 * rh - 5, "▲", "an_seite", -1, font=self.f_mid, on=st["seite"] > 0)
            self._tbtn(rechts + 6, y0 + 16 + 2 * rh, lw, y0 + 16 + 4 * rh - 5, "▼", "an_seite", 1, font=self.f_mid,
                       on=st["seite"] < seiten - 1)
        # ---- Ausgänge
        x0 = lw + 10
        cv.create_text(x0 + 6, y0 + 6, anchor="w", text="AUSGÄNGE", font=self.f_tiny, fill=P["tx2"])
        ya = y0 + 16
        ah = 48
        zeilen = [("🔊", "Haupt-Ausgang", "Summe · Klinke 1+2", False)]
        zeilen += [("🎹", a["anschluss"], a["geraet"] or ("bekommt die Töne weitergegeben" if a["ziel"] else ""), a["ziel"])
                   for a in lst["aus"][:3]]
        for sym, name, unter, ziel in zeilen:
            self.rrect(x0, ya, W - 8, ya + ah - 5, 10, fill=P["card"], outline=P["gold_dim"] if ziel else P["line"])
            cv.create_text(x0 + 12, ya + (ah - 5) / 2, text=sym, font=self.f_mid, fill=P["champ"])
            cv.create_text(x0 + 32, ya + 14, anchor="w", text=self._clip_text(name, W - x0 - 50, self.f_small),
                           font=self.f_small, fill=P["champ"])
            cv.create_text(x0 + 32, ya + 31, anchor="w", text=self._clip_text(unter, W - x0 - 50, self.f_tiny),
                           font=self.f_tiny, fill=P["gold"] if ziel else P["tx2"])
            ya += ah
        self.rrect(x0, ya + 2, W - 8, H - bar - 6, 10, fill=P["card2"], outline=P["line"])
        cv.create_text(x0 + 10, ya + 10, anchor="nw", width=W - x0 - 28, font=self.f_tiny, fill=P["tx2"],
                       text="So wird erkannt: am Gerätenamen (USB) und an dem, was ankommt – Takt, Drums auf Kanal 10, "
                            "Tonumfang, Anschlag, Pegel am Audio-Eingang. Falsch? Eingang antippen und von Hand wählen.")
        # ---- Leiste
        y = H - bar
        cv.create_line(8, y, W - 8, y, fill=P["gold_dim"])
        bw = (W - 16 - 3 * 6) / 4
        for k, (text, art) in enumerate((("🎛 MIDI-Weg (Kanäle, Takt)", "an_midiweg"), ("🩺 Prüfen", "an_pruefen"),
                                        ("＋ Spur anlegen", "an_spur"), ("⇠ Zurück  BACK", "an_zurueck"))):
            bx = 8 + k * (bw + 6)
            self._tbtn(bx, y + 6, bx + bw, H - 6, text, art, None, font=self.f_small,
                       fg=P["gold"] if art == "an_zurueck" else None)
        if st.get("blatt") is not None:
            self._an_blatt(W, H)

    def _an_zeile(self, e, i, x0, y0, x1, y1):
        cv = self.canvas
        rolle_klang = "klang" in e["rollen"]
        self.rrect(x0, y0, x1, y1, 10, fill=P["card"], outline=P["gold"] if rolle_klang else P["line"],
                   width=2 if rolle_klang else 1)
        my = (y0 + y1) / 2
        cv.create_text(x0 + 18, my, text="🎹" if e["art"] == "midi" else "🎤", font=self.f_mid,
                       fill=P["champ"] if e["aktiv"] else P["tx2"])
        sp = (x1 - x0)
        cv.create_text(x0 + 38, my - 9, anchor="w", text=self._clip_text(e["anschluss"], sp * 0.27, self.f_small),
                       font=self.f_small, fill=P["champ"] if e["aktiv"] else P["tx2"])
        cv.create_text(x0 + 38, my + 9, anchor="w", text=self._clip_text(e["geraet"] or e["info"], sp * 0.27, self.f_tiny),
                       font=self.f_tiny, fill=P["tx2"])
        tx = x0 + 38 + sp * 0.29
        auto = e["auto"] and e["typ"] != "unbekannt"
        cv.create_text(tx, my - 11, anchor="w", font=self.f_tiny,
                       text="ERKANNT" if auto else ("VON HAND" if not e["auto"] else "NOCH UNBEKANNT"),
                       fill=P["emerald"] if auto else (P["gold"] if not e["auto"] else P["tx2"]))
        tb = (x1 - 118 - 8) - tx                       # bis kurz vor Lämpchen/Pegel
        cv.create_text(tx, my + 4, anchor="w", text=self._clip_text(e["typ_text"], tb, self.f_small),
                       font=self.f_small, fill=P["champ"])
        unter = e["grund"]
        if rolle_klang:
            unter = "≈ lenkt den Klangteppich"
        elif "anzeige" in e["rollen"]:
            unter = "Ton-Anzeige"
        cv.create_text(tx, my + 18, anchor="w", text=self._clip_text(unter, tb, self.f_tiny), font=self.f_tiny,
                       fill=P["gold"] if rolle_klang else P["tx2"])
        # Lämpchen / Pegel
        lx = x1 - 118
        if e["art"] == "audio":
            db = e.get("db")
            frac = 0.0 if db is None else max(0.0, min(1.0, (db + 60) / 60))
            self.rrect(lx, my - 4, lx + 40, my + 4, 4, fill="#2d2418", outline="")
            if frac > 0.02:
                cv.create_rectangle(lx, my - 4, lx + 40 * frac, my + 4, fill=P["emerald"] if (db or -99) < -6 else P["rose"],
                                    outline="")
        else:
            frisch = e.get("zuletzt") and time.time() - e["zuletzt"] < 2.0
            cv.create_oval(lx + 14, my - 6, lx + 26, my + 6, outline="",
                           fill=P["emerald"] if frisch else (P["gold_dim"] if e["aktiv"] else "#2d2418"))
        info = e["info"] if e["art"] == "audio" else (e["info"] if e["geraet"] else "")
        cv.create_text(x1 - 8, my, anchor="e", text=self._clip_text(info, 70, self.f_tiny), font=self.f_tiny,
                       fill=P["tx2"], width=74, justify="right")
        self.trk_hits.append((x0, y0, x1, y1, "an_ein", i))

    def _an_blatt_eintraege(self, e):
        from . import anschluesse as A
        typen = A.TYPEN_MIDI if e["art"] == "midi" else A.TYPEN_AUDIO
        wahl = A.gewaehlt(self.settings, e["schluessel"])
        erg = [("typ", k, ("✓ " if k == wahl else "") + (f"{t} (jetzt: {e['typ_text']})" if k == "auto" and e["auto"] else t))
               for k, t in typen]
        if e["art"] == "midi":
            erg.append(("rolle", "klang", ("✓ " if "klang" in e["rollen"] else "") + "≈ lenkt den Klangteppich"))
            erg.append(("rolle", "anzeige", ("✓ " if "anzeige" in e["rollen"] else "") + "🎹 Ton-Anzeige (welcher Ton spielt)"))
        else:                               # Audio: Empfindlichkeit der Soundkarte für diesen Eingang (schwaches Mikrofon)
            sk = self._zg2("soundkarte")
            if sk is not None and hasattr(sk, "EMPFINDLICHKEIT"):
                ist = (getattr(self, "_an_empf", None) or {}).get(self._an_eingang_nr(e))
                for k, t, _p in sk.EMPFINDLICHKEIT:
                    erg.append(("empf", k, ("✓ " if k == ist else "") + "🎚 Empfindlichkeit: " + t))
        return erg

    @staticmethod
    def _an_eingang_nr(e):
        try:
            return int(str(e["schluessel"]).split(":")[1])
        except (IndexError, ValueError):
            return None

    def _an_empf_lesen(self, e):
        """Stufe dieses Eingangs im Hintergrund lesen (amixer) – das Blatt zeigt danach das Häkchen."""
        sk, nr = self._zg2("soundkarte"), self._an_eingang_nr(e)
        if sk is None or nr is None or not hasattr(sk, "empfindlichkeit"):
            return
        from . import hintergrund

        def fertig(ok, wert):
            if ok and wert:
                self.__dict__.setdefault("_an_empf", {})[nr] = wert["stufe"]
                if self.mode == "anschluesse" and self.an_st.get("blatt") is not None:
                    self.draw_anschluesse()
        hintergrund.ausfuehren(lambda: sk.empfindlichkeit(nr), fertig, name="zs-empfindlichkeit")

    def _an_empf_setzen(self, e, stufe):
        sk, nr = self._zg2("soundkarte"), self._an_eingang_nr(e)
        if sk is None or nr is None:
            return
        from . import hintergrund
        text = next((t for k, t, _p in sk.EMPFINDLICHKEIT if k == stufe), stufe)

        def fertig(ok, wert):
            if ok and wert:
                self.__dict__.setdefault("_an_empf", {})[nr] = stufe
                self._flash(f"{e['anschluss']}: Empfindlichkeit „{text}“ – bleibt nach dem Neustart")
            else:
                self._flash("Die Soundkarte hat hier keinen Eingangspegel zum Stellen")
        hintergrund.ausfuehren(lambda: sk.empfindlichkeit_setzen(stufe, nr), fertig, name="zs-empfindlichkeit")

    def _an_blatt(self, W, H):
        cv = self.canvas
        st = self.an_st
        ein = st["liste"]["ein"]
        i = st["blatt"]
        if not 0 <= i < len(ein):
            st["blatt"] = None
            return
        e = ein[i]
        self.trk_hits = []                    # solange das Blatt offen ist, zählt nur das Blatt
        cv.create_rectangle(0, 0, W, H, fill="#000000", stipple="gray50", outline="")
        eintr = self._an_blatt_eintraege(e)
        bw, zh = 360, 30
        bh = 44 + zh * len(eintr) + 10
        bx, by = (W - bw) / 2, max(8, (H - bh) / 2)
        self.rrect(bx, by, bx + bw, by + bh, 14, fill=P["card2"], outline=P["gold"], width=2)
        cv.create_text(bx + 16, by + 22, anchor="w", font=self.f_small, fill=P["champ"],
                       text=self._clip_text(f"Was ist an {e['anschluss']}?", bw - 32, self.f_small))
        for k, (art, wert, text) in enumerate(eintr):
            ya = by + 40 + k * zh
            if art in ("rolle", "empf") and k and eintr[k - 1][0] == "typ":
                cv.create_line(bx + 14, ya - 2, bx + bw - 14, ya - 2, fill=P["line"])
            an = text.startswith("✓")
            self.rrect(bx + 10, ya, bx + bw - 10, ya + zh - 3, 7, fill="#2e2414" if an else P["card"], outline="")
            cv.create_text(bx + 20, ya + (zh - 3) / 2, anchor="w", text=self._clip_text(text, bw - 40, self.f_small),
                           font=self.f_small, fill=P["gold"] if an else P["champ"])
            self.trk_hits.append((bx + 10, ya, bx + bw - 10, ya + zh - 3, "an_wahl", (art, wert)))

    def anschluesse_press(self, ev):
        h = None
        for x in reversed(getattr(self, "trk_hits", [])):
            if x[0] <= ev.x <= x[2] and x[1] <= ev.y <= x[3]:
                h = x
                break
        st = self.an_st
        if not h:
            if st.get("blatt") is not None:            # daneben getippt: Blatt zu
                st["blatt"] = None
                self.draw_anschluesse()
            return
        art, extra = h[4], h[5]
        if art == "an_zurueck":
            return self.anschluesse_zurueck()
        if art == "an_seite":
            st["seite"] += extra
        elif art == "an_ein":
            st["blatt"] = extra
            self.fokus_i = 0
            try:
                e_ = st["liste"]["ein"][extra]
                if e_["art"] == "audio":
                    self._an_empf_lesen(e_)
            except Exception:
                pass
        elif art == "an_wahl":
            self._an_waehlen(*extra)
            st["blatt"] = None
        elif art == "an_midiweg":
            return self.open_midiweg()
        elif art == "an_pruefen":
            return self.open_buehnencheck()
        elif art == "an_spur":
            return self.open_newtrack()
        self.draw_anschluesse()

    def _an_waehlen(self, art, wert):
        from . import anschluesse as A, settings as st_
        st = self.an_st
        e = st["liste"]["ein"][st["blatt"]]
        try:
            if art == "empf":
                return self._an_empf_setzen(e, wert)
            if art == "typ":
                neu = A.typ_setzen(self.settings, e["schluessel"], wert)
                # Tonpercussion gewählt und noch lenkt nichts den Klangteppich → dieses Gerät übernimmt
                if wert == "tonperc" and e["art"] == "midi" and not self.settings.get("handpan_geraet"):
                    neu.update({"handpan_geraet": e["name"], "handpan_kanal": None})
                if wert == "tasten" and e["art"] == "midi" and not self.settings.get("keytar_geraet"):
                    neu.update({"keytar_geraet": e["name"], "keytar_kanal": self._an_hauptkanal(e["name"], 0)})
                self.settings.update(neu)
                st_.save(self.settings, neu)
                self._flash(f"{e['anschluss']}: {A.TYP_TEXT.get(wert, wert)}")
            elif art == "rolle":
                k = "handpan" if wert == "klang" else "keytar"
                weg = (wert in e["rollen"])
                kanal = None if (weg or k == "handpan") else self._an_hauptkanal(e["name"], 0)   # Handpan: jeder Kanal
                neu = {f"{k}_geraet": None if weg else e["name"], f"{k}_kanal": kanal}
                self.settings.update(neu)
                st_.save(self.settings, neu)
                self._flash(("nicht mehr: " if weg else "") + ("≈ lenkt den Klangteppich" if wert == "klang" else "Ton-Anzeige")
                            + f" · {e['anschluss']}")
            try:
                self.bridge.geraete.anstossen()
            except Exception:
                pass
        except Exception as ex:
            log.warning(f"ZynSimple: Ein- & Ausgänge: {ex}")
            self._flash(f"Ging nicht: {ex}")

    def _an_hauptkanal(self, name, sonst=None):
        """Der Kanal, auf dem dieses Gerät am meisten gespielt hat (0–15) – für die Ton-Anzeige."""
        try:
            k = (self.bridge.geraete.stat.get(name) or {}).get("kanaele") or {}
            return max(k, key=k.get) if k else sonst
        except Exception:
            return sonst

    def anschluesse_zurueck(self):
        st = getattr(self, "an_st", None) or {}
        if st.get("blatt") is not None:
            st["blatt"] = None
            self.fokus_i = 0
            return self.draw_anschluesse()
        glatt.vergessen(self, "anschluesse")
        if st.get("zurueck") == "klang":
            return self.open_klang()
        if st.get("zurueck") == "settings":
            self.set_page = "geraete"
            return self.open_settings()
        self.mode = "mix"
        self.sig = None

    def _an_blaettern(self, schritt):
        st = getattr(self, "an_st", None) or {}
        if st.get("blatt") is not None:
            return False
        alt = st.get("seite", 0)
        n = len((st.get("liste") or {}).get("ein", []))
        st["seite"] = max(0, min(max(0, -(-n // ZEILEN) - 1), alt + schritt))
        if st["seite"] != alt:
            self.draw_anschluesse()
            return True
        return False
