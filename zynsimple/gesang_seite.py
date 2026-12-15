# -*- coding: utf-8 -*-
"""
ZynSimple – Seite „🎤 Gesang“ (gesang.py): alles, was mit der Stimme am Mikro passiert

Effekte          oben an/aus, gesungener Ton mit Pegel, Tonart · Harmonie-Knöpfe Tiefer … Höher · ganze Stimme höher/tiefer ·
                 16 Kacheln (Lage wie am Zoom V3) · 8 Vorlagen
Tonart & Mikro   woher die Tonart kommt, Grundton und Leiter · Eingang, Pegel einmessen, wer das Mikro roh mithört

Kacheln: antippen = an/aus und für Regler 3 („Stärke“) gewählt · seitlich wischen = Stärke · lang drücken = Erklärung.
Tasten: PLAY an/aus · ZS3 andere Seite · PAD nächste Vorlage · BACK zurück
  Effekte         F1 Autotune · F2 Harmonie · F3 Vocoder · F4 nur Stimme · ALT + F1–F4 Vorlagen 1–4 · Pfeile/SEL Kachel
  Tonart & Mikro  F1 Quelle · F2 Eingang · F3 einmessen · F4 trennen / Vocoder-Töne · ◀ ▶ Grundton · ▲ ▼ Leiter · SEL Handpan/fest
Regler: drehen = Wert · drücken = Grundwert (Autotune: an/aus) · gedrückt halten + drehen = umbelegen (je Seite gemerkt).

Baustein der Mischpult-Oberfläche (screen.py); läuft im Tk-Faden, wartet nie. Gezeichnet wird flüssig (glatt.Zeichnung).
"""
import logging
import time

from . import glatt
from .zeichen import P

log = logging.getLogger("zynsimple")

WISCHEN_PX = 14               # ab so viel seitlicher Bewegung ist es ein Wischen (Stärke), kein Antippen
LANG_MS = 650
ART_FARBE = {"harmonie": "emerald", "oktave": "emerald", "unison": "emerald", "tune": "gold", "chrom": "gold",
             "verzerrer": "rose", "telefon": "rose", "beatbox": "rose", "chorus": "rose"}


class GesangSeiteBaustein:
    @property
    def gs(self):
        from . import gesang
        return gesang.holen(self.bridge, self.settings)

    def open_gesang(self, seite=None):
        gs = self.gs
        if gs is None:
            return self._flash("Gesang ließ sich nicht laden – Protokoll ansehen")
        if seite:
            gs.seite(seite)
        gs.starten()
        self.mode = "gesang"
        self.sig = None
        self.gs_griff = None
        self.draw_gesang()
        self._gs_empf_lesen()

    def _gesang_sig(self):
        """Für Mischer und Startseite: None (nie benutzt) oder (an, Name der Vorlage) – nie anlegen, nur nachsehen."""
        gs = getattr(self.bridge, "gesang", None)
        return None if gs is None else (gs.ist_an(), gs.vorlage(gs.st["vorlage"])["name"])

    def tick_gesang(self):
        gs = self.gs
        if gs is None:
            return
        s = gs.stat
        sig = (gs.kern_status(), gs.st["an"], gs.tonart["name"], gs.tonart["woher"], gs.bau.get("text"), gs.messen is not None,
               len(gs.mithoerer), round(s.get("ein", -99) / 2), self._gs_mess_rest(gs), gs.st.get("eingemessen"), s.get("stimmhaft"), round(s.get("note", 0), 1), s.get("ziel"))
        if sig != getattr(self, "_gs_tick_sig", None):
            self._gs_tick_sig = sig
            self.draw_gesang()

    @staticmethod
    def _gs_mess_rest(gs):
        return None if gs.messen is None else max(0, int(gs.messen["bis"] - time.monotonic() + 0.99))

    # ---- Zeichnen ---------------------------------------------------------------------------------------------------
    def draw_gesang(self):
        if getattr(self, "_durchreichen", False):
            return                                        # Taste im Menü wirkt auf den Gesang – das Menü bleibt stehen
        with glatt.Zeichnung(self, "gesang"):
            self._gs_zeichnen()

    def _gs_schrift(self, text, breite, font):
        """Passt der Text nicht, erst die kleinere Schrift (gekürzt wird nur, wenn auch das nicht reicht)."""
        return font if self._textbreite(text, font) <= breite else self.f_tiny

    def _gs_knopf(self, x0, y0, x1, y1, text, art, extra=None, fill=None, fg=None, font=None, outline=None, dick=1):
        font = self._gs_schrift(text, x1 - x0 - 8, font or self.f_small)
        self.rrect(x0, y0, x1, y1, 8, fill=fill or P["card2"], outline=outline or P["line"], width=dick)
        self.canvas.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=self._clip_text(text, x1 - x0 - 8, font), font=font,
                                fill=fg or P["champ"])
        self.gs_hits.append((x0, y0, x1, y1, art, extra))

    def _gs_zeichnen(self):
        cv = self.canvas
        self.gs_hits = []
        W, H = self._geom()
        gs = self.gs
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        if gs is None:
            return
        BH, RW, HILFE = 46, 146, 20
        self._gs_kopf(gs, W)
        x1, y0, y1 = W - RW - 8, 60, H - BH - HILFE - 4
        self._gs_regler(gs, W - RW, y0 - 2, RW, y1 - y0 + 4)
        if gs.st["seite"] == "ton":
            self._gs_ton(gs, 8, y0, x1, y1)
            hilfe = "💡 Grundton antippen = Tonart fest · „Handpan“ = sie folgt deinem Spiel · Regler halten + drehen = umbelegen"
        else:
            self._gs_effekte(gs, 8, y0, x1, y1)
            hilfe = "💡 antippen = an/aus · seitlich wischen = Stärke · ③ = auf Regler 3 · Vorlage lang = speichern"
        cv.create_text(10, H - BH - HILFE / 2 - 1, anchor="w", font=self.f_tiny, fill=P["tx2"],
                       text=self._clip_text(hilfe, W - 20, self.f_tiny))
        # ---- Leiste: die zwei Seiten, nur Stimme, zurück
        from .gesang import SEITEN, SEITEN_TEXT
        y = H - BH
        cv.create_line(8, y + 1, W - 8, y + 1, fill=P["gold_dim"])
        bw = (W - 16 - 18 - 136) / 3
        for i, s in enumerate(SEITEN):
            an = gs.st["seite"] == s
            self._gs_knopf(8 + i * (bw + 6), y + 5, 8 + i * (bw + 6) + bw, H - 4, SEITEN_TEXT[s], "seite", s,
                           fill=P["gold"] if an else P["card2"], fg=P["black"] if an else P["champ"])
        x = 8 + 2 * (bw + 6)
        self._gs_knopf(x, y + 5, x + bw, H - 4, "Nur Stimme · F4" if gs.st["seite"] == "effekte" else "Nur Stimme", "trocken")
        self._gs_knopf(W - 8 - 136, y + 5, W - 8, H - 4, "⇠ Mischpult  BACK", "zurueck", fill=P["bg"], fg=P["gold"],
                       font=self.f_tiny, outline=P["gold_dim"])

    def _gs_kopf(self, gs, W):
        """an/aus · was gesungen wird (Ton, Abweichung, Pegel) · Tonart"""
        cv = self.canvas
        from .gesang import NOTEN
        an, kern, s = gs.ist_an(), gs.kern_status(), gs.stat
        self._gs_knopf(8, 8, 158, 52, "🎤 Gesang " + ("AN" if an else "AUS") + "  PLAY", "an_aus",
                       fill=P["emerald"] if an else P["card2"], fg=P["black"] if an else P["champ"])
        x0, x1 = 166, W - 210
        self.rrect(x0, 8, x1, 52, 8, fill=P["card"], outline=P["line"])
        ein = s.get("ein", -99.0) if an and kern == "laeuft" else -99.0
        # Pegel: unten ein schmaler Balken, grün bis −6 dB, darüber rot
        px0, px1 = x0 + 10, x1 - 10
        cv.create_rectangle(px0, 42, px1, 47, fill=P["black"], outline="")
        if ein > -60:
            cv.create_rectangle(px0, 42, px0 + (px1 - px0) * min(1.0, (ein + 60) / 60), 47,
                                fill=P["rose"] if ein > -3 else P["gold"] if ein > -8 else P["emerald"], outline="")
        stimmhaft = an and kern == "laeuft" and gs.messen is None and s.get("stimmhaft")
        if not an:
            text, farbe = "aus – PLAY oder hier links antippen", P["tx2"]
        elif kern != "laeuft":
            text, farbe = {"baut": gs.bau["text"], "fehler": "⚠ " + str(gs.bau.get("fehler"))}.get(kern, "startet …"), P["gold"]
        elif gs.messen is not None:
            text, farbe = f"🎤 Jetzt so laut singen wie beim Auftritt … {self._gs_mess_rest(gs)} s", P["gold2"]
        elif ein > -3:
            text, farbe = "⚠ zu laut – Mikro-Pegel runter oder „Pegel einmessen“", P["rose"]
        elif stimmhaft:
            n, z = s["note"], s["ziel"]
            m = int(round(n))
            text = f"{NOTEN[m % 12]}{m // 12 - 1}"
            if abs(z - n) > 0.04:
                mz = int(round(z))
                text += f" → {NOTEN[mz % 12]}{mz // 12 - 1}"
            if ein < -38:
                text += " · leise – Pegel einmessen"
            farbe = P["champ"]
        elif not gs.st.get("eingemessen"):
            text, farbe = "Erst einmal: hier antippen und 5 s singen (Pegel einmessen)", P["gold2"]
            self.gs_hits.append((x0, 8, x1, 52, "messen", None))
        else:
            text, farbe = ("höre …" if ein > -55 else "sing ins Mikro · Audio %d" % gs.eingang_nr()), P["tx2"]
        tw = x1 - x0 - 20 - (118 if stimmhaft else 0)
        cv.create_text(x0 + 10, 24, anchor="w", text=self._clip_text(text, tw, self.f_small), font=self.f_small, fill=farbe)
        if stimmhaft:                                     # Stimmgerät: ±50 Cent, Mitte = genau getroffen
            ab = (s["note"] - round(s["note"])) * 100
            sx0, sx1, sy = x1 - 118, x1 - 10, 24
            cv.create_line(sx0, sy, sx1, sy, fill=P["line"], width=2)
            sm = (sx0 + sx1) / 2
            cv.create_line(sm, sy - 9, sm, sy + 9, fill=P["gold_dim"], width=1)
            px = sm + (sx1 - sx0) / 2 * max(-1.0, min(1.0, ab / 50))
            ok = abs(ab) < 12
            cv.create_oval(px - 6, sy - 6, px + 6, sy + 6, fill=P["emerald"] if ok else P["gold"], outline="")
        t = gs.tonart
        self.rrect(W - 202, 8, W - 8, 52, 8, fill="#2a2014", outline=P["gold"])
        cv.create_text(W - 192, 22, anchor="w", text=self._clip_text("♯ " + t["name"], 176, self.f_small), font=self.f_small,
                       fill=P["gold2"])
        cv.create_text(W - 192, 41, anchor="w", text=self._clip_text(t["woher"], 176, self.f_tiny), font=self.f_tiny, fill=P["tx2"])
        self.gs_hits.append((W - 202, 8, W - 8, 52, "seite", "ton"))

    def _gs_regler(self, gs, x0, y0, w, h):
        """Rechts die vier Drehregler mit dem, was sie gerade stellen (− / + auch mit dem Finger)."""
        cv = self.canvas
        seite, zh = gs.st["seite"], h / 4
        for i, was in enumerate(gs.regler_belegung(seite)):
            ya = y0 + i * zh
            hell = getattr(self, "gs_regler_gedrueckt", None) == i
            self.rrect(x0, ya + 2, x0 + w - 8, ya + zh - 4, 8, fill="#2a2014" if hell else P["card"],
                       outline=P["gold"] if hell else P["line"], width=2 if hell else 1)
            b = w - 8
            cv.create_text(x0 + 10, ya + 15, anchor="w", text=self._clip_text(f"{i + 1}  {gs.regler_titel(was)}", b - 30, self.f_tiny),
                           font=self.f_tiny, fill=P["champ"])
            cv.create_text(x0 + 10, ya + 32, anchor="w", text=self._clip_text("drehen = Belegung" if hell else gs.regler_text(was), b - 16,
                                                                              self.f_tiny), font=self.f_tiny, fill=P["gold"])
            cv.create_rectangle(x0 + 8, ya + 42, x0 + b - 8, ya + 46, fill=P["black"], outline="")
            cv.create_rectangle(x0 + 8, ya + 42, x0 + 8 + (b - 16) * gs.regler_anteil(was), ya + 46, fill=P["gold"], outline="")
            if gs.regler_umbelegt(seite, i):
                cv.create_oval(x0 + b - 14, ya + 9, x0 + b - 6, ya + 17, fill=P["gold"], outline="")
            ky0, ky1 = ya + 50, ya + zh - 7
            if ky1 - ky0 > 16:
                for k, (zeichen, d) in enumerate((("−", -1), ("+", 1))):
                    kx = x0 + 6 + k * (b - 12) / 2
                    self._gs_knopf(kx + 1, ky0, kx + (b - 12) / 2 - 1, ky1, zeichen, "dreh", (i, d), fill=P["bg"])

    def _gs_effekte(self, gs, x0, y0, x1, y1):
        from .gesang import EFFEKTE, STIMMEN, VORLAGEN
        cv = self.canvas
        st = gs.st
        # ---- Harmonie-Stimmen und die ganze Stimme höher/tiefer
        harm = st["fx"]["harmonie"]
        b5 = 74
        for i, (_, name, schritt) in enumerate(STIMMEN):
            an = harm and schritt in st["stimmen"]
            self._gs_knopf(x0 + i * (b5 + 5), y0, x0 + i * (b5 + 5) + b5, y0 + 40, name, "stimme", schritt,
                           fill=P["emerald"] if an else P["card"], fg=P["black"] if an else P["champ"], font=self.f_small)
        sx = x0 + 5 * (b5 + 5) + 8
        self._gs_knopf(sx, y0, sx + 44, y0 + 40, "▼", "schritte", -1, outline=P["gold_dim"])
        self._gs_knopf(x1 - 44, y0, x1, y0 + 40, "▲", "schritte", 1, outline=P["gold_dim"])
        mx = (sx + 44 + x1 - 44) / 2
        cv.create_text(mx, y0 + 12, text=self._clip_text("ganze Stimme", x1 - sx - 96, self.f_tiny), font=self.f_tiny, fill=P["tx2"])
        cv.create_text(mx, y0 + 28, text=self._clip_text(gs.regler_text("schritte"), x1 - sx - 96, self.f_small), font=self.f_small,
                       fill=P["gold2"] if st["schritte"] else P["champ"])
        # ---- 16 Kacheln
        vy = y1 - 40                                       # Vorlagen unten
        ky, g = y0 + 46, 5
        kw, kh = (x1 - x0 - 3 * g) / 4, (vy - 6 - ky - 3 * g) / 4
        for i, (k, name, *_) in enumerate(EFFEKTE):
            kx0, ky0 = x0 + (i % 4) * (kw + g), ky + (i // 4) * (kh + g)
            an, wahl = st["fx"][k], st["wahl"] == k
            farbe = P[ART_FARBE.get(k, "gold2")]
            self.rrect(kx0, ky0, kx0 + kw, ky0 + kh, 10, fill=farbe if an else P["card"],
                       outline=P["champ"] if wahl else (farbe if an else P["line"]), width=2 if wahl else 1)
            zeilen = name.split("\n")
            f = next((x for x in (self.f_small, self.f_tiny) if all(self._textbreite(z, x) <= kw - 10 for z in zeilen)), self.f_tiny)
            for zi, z in enumerate(zeilen):
                cv.create_text(kx0 + kw / 2, ky0 + (kh - 8) / 2 + (zi - (len(zeilen) - 1) / 2) * 17,
                               text=self._clip_text(z, kw - 10, f), font=f, fill=P["black"] if an else P["champ"])
            # Stärke als Strich unten (Mitte = neutral bei Oktave und Charakter)
            s = st["staerke"][k]
            bx0, bx1, by = kx0 + 10, kx0 + kw - 10, ky0 + kh - 7
            cv.create_line(bx0, by, bx1, by, fill="#000000", width=3)
            von = 0.5 if k in ("oktave", "charakter") else 0.0
            cv.create_line(bx0 + (bx1 - bx0) * min(von, s), by, bx0 + (bx1 - bx0) * max(von, s) + 1, by,
                           fill=P["champ"] if an else P["gold_dim"], width=3)
            if wahl:                                      # kleines ③: diese Kachel stellt Regler 3
                cv.create_oval(kx0 + kw - 21, ky0 + 4, kx0 + kw - 5, ky0 + 20, fill=P["champ"], outline="")
                cv.create_text(kx0 + kw - 13, ky0 + 12, text="3", font=self.f_tiny, fill=P["black"])
            self.gs_hits.append((kx0, ky0, kx0 + kw, ky0 + kh, "fx", k))
        # ---- Vorlagen
        n = len(VORLAGEN)
        vw = (x1 - x0 - (n - 1) * 4) / n
        for i in range(n):
            an = st["vorlage"] == i
            vx = x0 + i * (vw + 4)
            self.rrect(vx, vy, vx + vw, y1, 8, fill="#2a2014" if an else P["card2"], outline=P["gold"] if an else P["line"],
                       width=2 if an else 1)
            cv.create_text(vx + vw / 2, (vy + y1) / 2, text=self._passend(gs.vorlage(i)["name"], vw - 6, self.f_tiny, 2),
                           font=self.f_tiny, fill=P["gold2"] if an else P["champ"], justify="center")
            self.gs_hits.append((vx, vy, vx + vw, y1, "vorlage", i))

    def _gs_ton(self, gs, x0, y0, x1, y1):
        from .gesang import QUELLEN, NOTEN, LEITERN
        cv = self.canvas
        st, t = gs.st, gs.tonart
        b = (x1 - x0 - 3 * 6) / 4
        for i, (k, name) in enumerate(QUELLEN):
            an = st["quelle"] == k
            self._gs_knopf(x0 + i * (b + 6), y0, x0 + i * (b + 6) + b, y0 + 40, name, "quelle", k, fill=P["gold"] if an else P["card"],
                           fg=P["black"] if an else P["champ"])
        # Grundton: Gold = Grundton, umrandet = gehört zur Tonart
        y = y0 + 46
        b = (x1 - x0 - 11 * 4) / 12
        for n in range(12):
            g, drin = n == t["grund"], n in t["toene"]
            self._gs_knopf(x0 + n * (b + 4), y, x0 + n * (b + 4) + b, y + 44, NOTEN[n], "grund", n,
                           fill=P["gold"] if g else ("#2a2014" if drin else P["card"]), fg=P["black"] if g else (P["gold2"] if drin else P["tx2"]),
                           outline=P["gold_dim"] if drin else P["line"])
        y += 50
        b = (x1 - x0 - 4 * 5) / 5
        for i, (k, name, _) in enumerate(LEITERN):
            an = t.get("leiter") == k
            lx, ly = x0 + (i % 5) * (b + 5), y + (i // 5) * 45
            self._gs_knopf(lx, ly, lx + b, ly + 40, name, "leiter", k, fill="#2a2014" if an else P["card"],
                           fg=P["gold2"] if an else P["champ"], outline=P["gold"] if an else P["line"])
        # ---- Mikro
        y += 94
        self.rrect(x0, y, x1, y1, 10, fill=P["card"], outline=P["line"])
        nr = gs.eingang_nr()
        ky, kh = y + 8, 42
        b = (x1 - x0 - 16 - 18) / 4
        felder = [(f"Eingang: Audio {nr}", "eingang", None), (self._gs_empf_text(nr), "empf", None),
                  ("misst – sing!" if gs.messen is not None else "Pegel einmessen", "messen", None),
                  ("Vocoder: " + ("Handpan" if st["traeger"] == "handpan" else "Akkord"), "traeger", None)]
        for i, (text, art, _) in enumerate(felder):
            kx = x0 + 8 + i * (b + 6)
            hell = art == "messen" and gs.messen is not None
            self._gs_knopf(kx, ky, kx + b, ky + kh, text, art, fill=P["gold"] if hell else P["card2"], fg=P["black"] if hell else None,
                           font=self.f_tiny, outline=P["gold_dim"])
        ty = ky + kh + 8
        eigen = [s for s in gs.mithoerer if s["inputs"] == [nr]]      # Audio nr ist ihr einziger Eingang = ihr Instrument
        if eigen:
            self._gs_knopf(x1 - 8 - 150, ty, x1 - 8, ty + 40, "anderer Eingang", "eingang", fill=P["gold"], fg=P["black"])
            text = (f"⚠ Audio {nr} ist der Eingang von „{eigen[0]['name']}“. Steckt das Mikro in einem anderen Eingang? "
                    f"Dann den hier wählen – „{eigen[0]['name']}“ bleibt, wie sie ist.")
            breite = x1 - x0 - 16 - 162
        elif gs.mithoerer:
            namen = " und ".join(f"„{s['name']}“" for s in gs.mithoerer[:2])
            self._gs_knopf(x1 - 8 - 110, ty, x1 - 8, ty + 40, "trennen", "trennen", fill=P["rose"], fg="#ffffff")
            text = f"⚠ Die Spur {namen} hört Audio {nr} auch – deine Stimme käme dort noch einmal ohne Effekte."
            breite = x1 - x0 - 16 - 122
        else:
            text = ("Das Mikro braucht 48 V (Kondensator-Mikro)? Die liefert der Zynthian nicht – dann über ein Vorgerät oder USB."
                    if gs.stat.get("ein", -99) < -65 and gs.ist_an() and gs.kern_status() == "laeuft" else
                    "Die bearbeitete Stimme kommt in die Spur „Stimme“ im Mischpult – dort Fader, Stumm und weitere Effekte.")
            breite = x1 - x0 - 20
        nz = max(1, int((y1 - ty - 4) // self._zeilenhoehe(self.f_tiny)))
        cv.create_text(x0 + 10, ty, anchor="nw", text=self._passend(text, breite, self.f_tiny, nz), font=self.f_tiny, fill=P["tx2"])

    def _gs_empf_text(self, nr):
        stufe = (self.__dict__.get("_an_empf") or {}).get(nr)
        sk = self._zg2("soundkarte")
        name = next((t for k, t, _p in getattr(sk, "EMPFINDLICHKEIT", []) if k == stufe), None) if sk is not None else None
        return name.split(" /")[0] if name else "Empfindlichkeit"

    # ---- Bedienung --------------------------------------------------------------------------------------------------
    def _gs_aktion(self, art, extra=None):
        gs = self.gs
        if gs is None:
            return True
        from . import gesang as G
        if art == "an_aus":
            self._flash("🎤 Gesang an – sing los" if gs.an_aus() else "Gesang aus – Echo und Hall klingen aus")
        elif art == "fx_wahl":                            # angeschaltete Kachel, noch nicht gewählt: erst wählen
            gs.st["wahl"] = extra
            gs.merken()
            self._flash(f"{G.FX_NAME[extra]} gewählt – Regler 3 = {G.FX_STAERKE[extra]} · nochmal tippen = aus")
        elif art == "fx":
            an = gs.fx_um(extra)
            self._flash(f"{G.FX_NAME[extra]} " + (f"an · Regler 3 oder wischen = {G.FX_STAERKE[extra]}" if an else "aus")
                        + self._gs_einschalten(an))
        elif art == "stimme":
            name = next(n for _, n, s in G.STIMMEN if s == extra)
            an = gs.stimme_um(extra)
            weg = next((n for _, n, s in G.STIMMEN if s == getattr(gs, "weg_stimme", None)), None)
            self._flash(f"Harmonie {name} " + ("an" if an else "aus") + (f" · {weg} weg (höchstens zwei)" if weg else "")
                        + self._gs_einschalten(an))
        elif art == "schritte":
            gs.drehen("schritte", extra)
            self._flash(f"Ganze Stimme: {gs.regler_text('schritte')} in {gs.tonart['name']}")
        elif art == "trocken":
            self._flash("Nur Stimme – nochmal = wie vorher" if gs.alles_aus() else "Effekte wie vorher")
        elif art == "vorlage":
            self._flash("🎤 " + gs.vorlage_laden(extra) + self._gs_einschalten(True))
        elif art == "vorlage_weiter":
            self._flash("🎤 " + gs.vorlage_laden(gs.st["vorlage"] + extra) + self._gs_einschalten(True))
        elif art == "seite":
            gs.seite(extra)
            self._gs_empf_lesen()
        elif art == "quelle":
            gs.quelle_setzen(extra)
            self._flash(f"Tonart: {G.QUELLE_TEXT[extra]} – {gs.tonart['name']}")
        elif art == "quelle_weiter":
            reihe = [k for k, _ in G.QUELLEN]
            return self._gs_aktion("quelle", reihe[(reihe.index(gs.st["quelle"]) + 1) % len(reihe)])
        elif art == "grund":
            gs.grund_setzen(extra)
            self._flash(f"Tonart fest: {gs.tonart['name']}")
        elif art == "leiter":
            gs.leiter_setzen(extra)
            self._flash(f"Tonart fest: {gs.tonart['name']}")
        elif art == "eingang":
            self._flash("Mikro an " + gs.eingang_weiter())
            self._gs_empf_lesen()
        elif art == "empf":
            self._gs_empf_weiter()
        elif art == "messen":
            if gs.einmessen():
                self._flash("🎤 Sing 5 Sekunden so laut wie beim Auftritt")
        elif art == "trennen":
            self._flash(gs.trennen())
        elif art == "traeger":
            self._flash("Vocoder singt " + ("die Handpan-Töne" if gs.traeger_um() == "handpan" else "Akkorde zur Tonart"))
        elif art == "dreh":
            i, d = extra
            was = gs.regler_belegung(gs.st["seite"])[i]
            gs.drehen(was, d)
            self._flash(f"{gs.regler_titel(was)}: {gs.regler_text(was)}")
        elif art == "zurueck":
            return self.gesang_zurueck()
        return self._gs_neu()

    def _gs_einschalten(self, gewollt):
        """Wer einen Klang wählt, will ihn hören: ist der Gesang aus, geht er mit an. → Zusatz für die Meldung"""
        gs = self.gs
        if gewollt and not gs.ist_an():
            gs.an_aus(True)
            return " · 🎤 Gesang an"
        return ""

    def _gs_neu(self):
        if self.mode == "gesang":
            self.draw_gesang()
        return True

    # Empfindlichkeit der Soundkarte (amixer): lesen und setzen nur im Hintergrund
    def _gs_empf_lesen(self):
        gs = self.gs
        if gs is not None and gs.st["seite"] == "ton" and gs.eingang_nr() <= 2:
            self._gs_empf(lambda sk, nr: (sk.empfindlichkeit(nr) or {}).get("stufe"), None)

    def _gs_empf_weiter(self):
        gs = self.gs
        if gs.eingang_nr() > 2:
            return self._flash("USB-Mikro: den Pegel mit „Pegel einmessen“ stellen")

        def weiter(sk, nr):
            namen = [s[0] for s in sk.EMPFINDLICHKEIT]
            ist = (sk.empfindlichkeit(nr) or {}).get("stufe")
            if ist is None:
                return None
            neu = namen[(namen.index(ist) + 1) % len(namen)]
            return neu if sk.empfindlichkeit_setzen(neu, nr) else None
        self._gs_empf(weiter, "Eingang: Empfindlichkeit „{}“")

    def _gs_empf(self, fn, satz):
        sk, nr = self._zg2("soundkarte"), self.gs.eingang_nr()
        if sk is None or not hasattr(sk, "empfindlichkeit"):
            return
        from . import hintergrund

        def fertig(ok, stufe):
            if ok and stufe:
                self.__dict__.setdefault("_an_empf", {})[nr] = stufe
                if satz:
                    self._flash(satz.format(self._gs_empf_text(nr)))
            elif satz:
                self._flash("Die Soundkarte hat hier keinen Eingangspegel zum Stellen")
            self._gs_neu()
        hintergrund.ausfuehren(lambda: fn(sk, nr), fertig, name="zs-empfindlichkeit")

    # ---- Finger
    def gesang_press(self, ev):
        self.gs_griff = None
        for h in reversed(getattr(self, "gs_hits", [])):
            if h[0] <= ev.x <= h[2] and h[1] <= ev.y <= h[3]:
                art, extra = h[4], h[5]
                if art in ("fx", "vorlage"):              # erst beim Loslassen: Wischen und langer Druck bedeuten anderes
                    gs = self.gs
                    self.gs_griff = {"art": art, "extra": extra, "x": ev.x, "breite": h[2] - h[0], "wischt": False,
                                     "start": gs.st["staerke"].get(extra, 0.0) if art == "fx" else 0.0,
                                     "uhr": self.canvas.after(LANG_MS, self._gs_lang)}
                    return True
                return self._gs_aktion(art, extra)
        return True

    def _gs_uhr_aus(self):
        g = self.gs_griff
        if g and g.get("uhr"):
            try:
                self.canvas.after_cancel(g["uhr"])
            except Exception:
                pass
            g["uhr"] = None

    def _gs_lang(self):
        g, self.gs_griff = self.gs_griff, None
        if not g or self.mode != "gesang":
            return
        from . import gesang as G
        if g["art"] == "vorlage":
            text = self.gs.vorlage_speichern(g["extra"])
            if text:
                self._flash("🎤 " + text)
            self._gs_neu()
        else:
            k = g["extra"]
            self._flash(f"{G.FX_NAME[k]}: {G.FX_ERKL[k]} · Stärke = {G.FX_STAERKE[k]}")

    def gesang_motion(self, ev):
        g = getattr(self, "gs_griff", None)
        if not g or g["art"] != "fx":
            return
        dx = ev.x - g["x"]
        if not g["wischt"] and abs(dx) < WISCHEN_PX:
            return
        g["wischt"] = True
        self._gs_uhr_aus()
        gs = self.gs
        gs.st["wahl"] = g["extra"]
        war = gs.st["fx"][g["extra"]]
        gs.setzen("staerke", g["start"] + dx / max(60.0, g["breite"]))
        self._flash(f"{gs.regler_titel('staerke')}: {gs.regler_text('staerke')}"
                    + self._gs_einschalten(gs.st["fx"][g["extra"]] and not war))
        self._gs_neu()

    def gesang_release(self, ev):
        g = getattr(self, "gs_griff", None)
        if not g:
            return
        self._gs_uhr_aus()
        self.gs_griff = None
        if not g["wischt"]:
            art, k = g["art"], g["extra"]
            if art == "fx" and self.gs.st["fx"][k] and self.gs.st["wahl"] != k:
                art = "fx_wahl"
            self._gs_aktion(art, k)

    # ---- Tasten
    def _gs_alt(self):
        try:
            return bool(self.zyngui.get_alt_mode())
        except Exception:
            return False

    def gesang_taste(self, role, t):
        if t != "P":
            return True
        gs = self.gs
        if gs is None:
            return True
        self._touch()
        effekte = gs.st["seite"] == "effekte"
        if role == "PLAY":
            return self._gs_aktion("an_aus")
        if role.startswith("F"):
            n = int(role[1:]) - 1
            if self._gs_alt():
                return self._gs_aktion("vorlage", n)
            if effekte:
                if n == 0:
                    return self._gs_aktion("fx", gs._tune_fx())
                return self._gs_aktion(*[("fx", "harmonie"), ("fx", "vocoder"), ("trocken", None)][n - 1])
            trennbar = any(s["inputs"] != [gs.eingang_nr()] for s in gs.mithoerer)
            return self._gs_aktion(["quelle_weiter", "eingang", "messen", "trennen" if trennbar else "traeger"][n])
        from . import gesang as G
        if effekte:
            i = G.FX_REIHE.index(gs.st["wahl"])
            z, s = divmod(i, 4)
            z, s = (z + {"UP": -1, "DOWN": 1}.get(role, 0)) % 4, (s + {"LEFT": -1, "RIGHT": 1}.get(role, 0)) % 4
            gs.st["wahl"] = G.FX_REIHE[z * 4 + s]
            gs.merken()
        elif role in ("LEFT", "RIGHT"):
            return self._gs_aktion("grund", (gs.tonart["grund"] + (1 if role == "RIGHT" else -1)) % 12)
        elif role in ("UP", "DOWN"):
            namen = [k for k, *_ in G.LEITERN]
            ist = gs.tonart.get("leiter") or gs.st["leiter"]
            return self._gs_aktion("leiter", namen[(namen.index(ist) + (1 if role == "DOWN" else -1)) % len(namen)])
        return self._gs_neu()

    def gesang_sel(self, t="S"):
        gs = self.gs
        if gs is None or t not in ("S", "B"):
            return True
        if gs.st["seite"] == "effekte":
            return self._gs_aktion("fx", gs.st["wahl"])
        return self._gs_aktion("quelle", "fest" if gs.st["quelle"] != "fest" else "handpan")

    def gesang_fremd(self, name, t):
        if t == "S" and name == "ZS3":
            self._gs_aktion("seite", None)
        elif t == "S" and name == "PAD":
            self._gs_aktion("vorlage_weiter", 1)
        return True

    def gesang_dreh(self, i, dval):
        gs = self.gs
        if gs is None:
            return True
        i, d, seite = max(0, min(3, i)), 1 if dval > 0 else -1, gs.st["seite"]
        try:                                              # gedrückt gedreht: umbelegen (Loslassen löst dann nichts aus)
            pr = self.zyngui.zynpot_pr_state
            if pr[i] > 0:
                pr[i] += 1
                neu = gs.regler_umbelegen(seite, i, d)
                self.gs_regler_gedrueckt = i
                self._gs_belegt = time.monotonic()
                self._flash(f"Regler {i + 1} → {gs.regler_titel(neu)}")
                self.canvas.after(1500, self._gs_regler_los)
                return self._gs_neu()
        except (AttributeError, IndexError, TypeError):
            pass
        return self._gs_aktion("dreh", (i, d))

    def _gs_regler_los(self):
        if getattr(self, "gs_regler_gedrueckt", None) is not None and time.monotonic() - self._gs_belegt >= 1.4:
            self.gs_regler_gedrueckt = None
            self._gs_neu()

    def gesang_regler_druck(self, i, t="S"):
        gs = self.gs
        if gs is None:
            return True
        was = gs.regler_belegung(gs.st["seite"])[max(0, min(3, i))]
        gs.grundwert(was)
        self._flash(f"{gs.regler_titel(was)}: {gs.regler_text(was)}")
        return self._gs_neu()

    def gesang_zurueck(self):
        self._gs_uhr_aus()
        self.gs_griff = None
        glatt.vergessen(self, "gesang")
        self.mode = "mix"
        self.sig = None
        return True

    # ---- Licht ------------------------------------------------------------------------------------------------------
    def gesang_karte(self):
        """karte() der Seite: {TASTE: (Beschriftung, rgb)} – eine Quelle für LEDs, Tastenkarte und Echo."""
        gs = self.gs
        if gs is None:
            return {}
        gold, gruen, rot, violett, weiss = (150, 100, 20), (0, 140, 40), (160, 10, 10), (110, 20, 140), (120, 110, 90)
        st, alt, k = gs.st, self._gs_alt(), {}

        def setz(name, text, rgb, f=1.0):
            k[name] = (text, tuple(int(x * f) for x in rgb))
        if alt:
            for n in range(4):
                setz(f"F{n + 1}", gs.vorlage(n)["name"], violett, 1.0 if st["vorlage"] == n else 0.35)
        elif st["seite"] == "effekte":
            fx = st["fx"]
            for name, text, an, rgb in (("F1", "Autotune an/aus", fx["tune"] or fx["chrom"], gold), ("F2", "Harmonie an/aus", fx["harmonie"], gruen),
                                        ("F3", "Vocoder an/aus", fx["vocoder"], gold), ("F4", "nur Stimme", False, (160, 60, 0))):
                setz(name, text, rgb, 1.0 if an else 0.25)
        else:
            setz("F1", "Tonart: Quelle", gold)
            setz("F2", "Mikro-Eingang", gold, 0.5)
            setz("F3", "Pegel einmessen", gruen if gs.messen is not None else gold, 0.6)
            if any(s["inputs"] != [gs.eingang_nr()] for s in gs.mithoerer):
                setz("F4", "Mikro trennen", rot)
            else:
                setz("F4", "Vocoder-Töne", gold, 0.4)
        an = gs.ist_an()
        setz("PLAY", "Gesang an/aus", gruen if an else rot, 1.0 if an else 0.3)
        setz("STOP", "Panik", (90, 0, 10))
        setz("ZS3", "andere Seite", gold)
        setz("PAD", "nächste Vorlage", violett, 0.7)
        setz("SEL", "an/aus" if st["seite"] == "effekte" else "Handpan ⇄ fest", weiss)
        setz("BACK", "zurück", (150, 60, 20), 0.7)
        setz("ALT", "Vorlagen auf F1–F4", violett, 1.0 if alt else 0.3)
        setz("TEMPO", "Tap-Tempo (Echo)", (140, 120, 0), 0.35)
        texte = {"UP": "▲", "DOWN": "▼", "LEFT": "◀", "RIGHT": "▶"} if st["seite"] == "effekte" else \
            {"UP": "Leiter ▲", "DOWN": "Leiter ▼", "LEFT": "Grundton ◀", "RIGHT": "Grundton ▶"}
        for t_, text in texte.items():
            setz(t_, text, gold, 0.6)
        for i, was in enumerate(gs.regler_belegung(st["seite"])):
            setz(f"DREH{i + 1}", gs.regler_titel(was), gold)
        return k

    def gesang_leds(self, ws, col):
        k = self.gesang_karte()
        self._karte_malen(ws, col, k, nur=set(k))
