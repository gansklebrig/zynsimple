# -*- coding: utf-8 -*-
"""
ZynSimple – Seite „MIDI-Weg“ (PAD-Taste; nochmal PAD = Bühnen-Check)

Ein Bild statt Listen, dieselbe Einstellung in jedem Programm (zyngemeinsam.midiweg, Datei midi-weg.json):
oben der große Takt-Schalter (TR-8S gibt den Takt · Zynthian gibt den Takt · aus), darunter Geräte links (Handpan, Keytar,
TR-8S, erkannte USB-Geräte – nur die aktiven) mit Kanal und Lämpchen, die App vorne in der Mitte („hört mit“), Ziele
rechts (Streichfett am DIN-Ausgang, Zynthian), dazwischen Linien: Glut = geht weiter (Thru), Violett = spielt mit,
Gelb = Takt. Unter der Mitte die Diagnose (Eingang · Thru · Ausgang).

Antippen: Gerät = Kanal weiter (alle → erkennen → 1 … 16) · Ziel = Kanal raus weiter · Linie = an/aus ·
Takt-Schalter = diese Stellung (NUR hier, nie per Taste) · „alle Geräte zeigen / nur aktive“.
Halten (0,6 s Touch, SEL halten): Gerät oder Ziel → Auswahlblatt mit großem Kanal-Raster („alle“, 1–16, „erkennen“ bzw.
„wie gekommen“, 1–16), dazu Eingang (Handpan/Keytar: DIN oder USB-Gerät), anpinnen, verbergen. Im Blatt: ein Tipp wählt
und schließt, Regler 1 oder Pfeile bewegen, SEL wählt, BACK schließt.
Tasten: Regler/Pfeile wählen, SEL tippt an, Regler 1 = Thru-Kanal rein, Regler 2 = Streichfett-Kanal raus,
PAD = Bühnen-Check, BACK = zurück. Gespeichert wird sofort (im Hintergrund).
Das Mischpult spiegelt die Thru-Werte zusätzlich in seine eigenen Einstellungen (din_thru, thru_kanal_ein/aus), damit
sein bisheriger MIDI-Weg unverändert weiterläuft; eine bewusste Zuordnung von Handpan/Keytar auch nach
handpan_geraet/_kanal bzw. keytar_geraet/_kanal (Klangteppich, Ton-Anzeige).

Gezeichnet wird flüssig (glatt.Zeichnung): ein Tipp ändert nur, was sich ändert.

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt MidiWegBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren (Lesen/Schreiben über hintergrund.ausfuehren).
"""

import logging
import time

from . import glatt
from . import hintergrund
from .zeichen import P

log = logging.getLogger("zynsimple")

HALTEN_MS = 600                 # so lange Gerät/Ziel gedrückt halten → Auswahlblatt
SPALTEN = 6                     # Kanal-Raster im Auswahlblatt


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(x))) for x in rgb[:3])


class MidiWegBaustein:
    """MIDI-Weg: Takt-Schalter, Geräte links, Ziele rechts, Linien, Lämpchen, Auswahlblatt."""

    def open_midiweg(self, fokus=None):
        from . import dauertest
        if dauertest.gesperrt("MIDI-Weg"):
            return
        mw = self._zg2("midiweg")
        if mw is None:
            return self._flash("MIDI-Weg braucht die gemeinsame Bibliothek (zyngemeinsam 2) – Einstellungen → Geräte")
        self.mw = {"daten": None, "nr": None, "zeit": 0.0, "laedt": True, "sig": None, "blatt": None, "druck": None,
                   "fokus_auf": fokus}
        g_ = getattr(self.bridge, "geraete", None)
        if g_ is not None:                  # Lämpchen brauchen den Mithörer – auch wenn Thru gerade aus ist
            try:
                g_.start()
            except Exception:
                pass
        self.mode = "midiweg"
        self.fokus_i = 0
        self.fokus_aktiv = False
        glatt.vergessen(self, "midiweg")
        self._mw_laden()
        self.draw_midiweg()

    def _mw_laden(self):
        mw = self._zg2("midiweg")

        def fertig(ok, wert):
            if not ok or getattr(self, "mw", None) is None:
                return
            self.mw.update(daten=wert[0], bild=wert[1], laedt=False, zeit=time.monotonic())
            if self.mode == "midiweg":
                self.draw_midiweg()
        hintergrund.ausfuehren(lambda: (mw.lesen(), mw.bild_daten("Mischpult")), fertig, name="zs-midiweg")

    def tick_midiweg(self):
        """Alle ~0,5 s: Lämpchen auffrischen (Datei lesen im Hintergrund), neu zeichnen nur bei Änderung."""
        m = getattr(self, "mw", None)
        if self.mode == "midiweg" and m is not None and not m.get("blatt"):
            try:                                   # „Audio Handpan: −23 dB“ roh an der Buchse (eingang_messer, 11.08)
                W, _ = self._geom()
                links = 16 + self._textbreite("MIDI-Weg", self.f_big) + 14 + self._textbreite("gilt in jedem Programm", self.f_tiny) + 14
                self._audio_hp_text(W - 338, 22, tag="mw_audio_hp", font=self.f_tiny, kurz=True, breite=W - 338 - links)
            except Exception as e:
                log.debug(f"MIDI-Weg Audio-Anzeige: {e}")
        if self.mode != "midiweg" or m is None or m.get("laedt"):
            return
        if time.monotonic() - m.get("zeit", 0) > 0.8:
            m["laedt"] = True
            self._mw_laden()

    def _mw_sig(self, b):
        bl = (self.mw or {}).get("blatt") or {}
        return repr(([(x["id"], x["kanal_text"], x["lampe"], x["aktiv"], x.get("anzeige")) for x in b["links"] + b["rechts"]],
                     [(li["text"], li["an"]) for li in b["linien"]], [(s["text"], s["unter"], s["an"], s["farbe"])
                                                                     for s in b.get("takt_schalter", [])],
                     b.get("alle_zeigen"), len(b.get("verborgen", [])), self._mw_diagnose(),
                     self.probe_an() if hasattr(self, "probe_an") else None,
                     (bl.get("ref"), bl.get("i"), repr(bl.get("daten")))))

    def _mw_diagnose(self):
        """Eingang · Thru · Ausgang des Mischpults (geraete.py) – drei Zeilen, nur Speicher."""
        g_ = getattr(getattr(self, "bridge", None), "geraete", None)
        if g_ is None:
            return ["Eingang: MIDI-Geräte nicht verfügbar"]
        try:
            return g_.diagnose_zeilen()
        except Exception as e:
            return [f"Diagnose: {e}"]

    # ------------------------------------------------------------------
    # Zeichnen
    # ------------------------------------------------------------------
    def draw_midiweg(self):
        cv = self.canvas
        m = getattr(self, "mw", None) or {}
        b = m.get("bild")
        if b is not None:
            sig = self._mw_sig(b)
            if sig == m.get("sig") and self._mw_bild_steht():
                return
            m["sig"] = sig
        self.trk_hits = []
        with glatt.Zeichnung(self, "midiweg"):
            self._mw_inhalt(b)
        if b is not None and m.get("fokus_auf") and not m.get("blatt"):
            self._mw_fokus_setzen(m.pop("fokus_auf"))
        if not m.get("blatt"):
            self._fokus_zeichnen()
        else:
            cv.delete("fokusrahmen")

    def _mw_bild_steht(self):
        """Steht das zuletzt gezeichnete Bild noch auf dem Canvas (nicht von einer anderen Seite weggeräumt)?"""
        g = (getattr(self, "_glatt", None) or {}).get("midiweg")
        try:
            return bool(g) and self.canvas.type(g[0][0]) is not None
        except Exception:
            return False

    def _mw_fokus_setzen(self, was):
        """Fokus auf ein Element legen (Takt-Feld der Leiste → Takt-Schalter, aktive Stellung)."""
        m = self.mw or {}
        b = m.get("bild") or {}
        ziel = None
        if was == "takt":
            modus = next((s["modus"] for s in b.get("takt_schalter", []) if s["an"]), "extern")
            ziel = next((h[:4] for h in self.trk_hits if h[4] == "mw_takt" and h[5] == modus), None)
        if ziel is None:
            return
        z = self._fokus_ziele()
        for i, r in enumerate(z):
            if tuple(r) == tuple(ziel):
                self.fokus_aktiv, self.fokus_i = True, i
                return

    def _mw_inhalt(self, b):
        cv = self.canvas
        W, H = self._geom()
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        cv.create_text(16, 22, anchor="w", text="MIDI-Weg", font=self.f_big, fill=P["gold"])
        cv.create_text(16 + self._textbreite("MIDI-Weg", self.f_big) + 14, 24, anchor="w", text="gilt in jedem Programm",
                       font=self.f_tiny, fill=P["tx2"])
        self._tbtn(W - 130, 4, W - 8, 40, "← Zurück", "mw_zurueck", font=self.f_small)
        if b is None:
            cv.create_text(W / 2, H / 2, text="lädt …", font=self.f_mid, fill=P["tx2"])
            return
        nv = len(b.get("verborgen", []))
        alle = b.get("alle_zeigen")
        self._tbtn(W - 330, 4, W - 138, 40, ("nur aktive zeigen" if alle else
                                              f"alle Geräte zeigen ({nv})" if nv else "alle Geräte zeigen"),
                   "mw_alle", font=self.f_small, fg=P["gold"] if alle else P["tx2"],
                   outline=P["gold"] if alle else None)
        self._mw_takt_schalter(b, 8, 46, W - 8, 100)
        top, unten = 112, H - 40
        lx0, lx1 = 10, W * 0.31
        mx0, mx1 = W * 0.39, W * 0.62
        rx0, rx1 = W * 0.69, W - 10
        links, rechts = b["links"], b["rechts"]
        n = max(1, len(links))
        gap = 6
        kh = min(74, (unten - top - gap * (n - 1)) / n)
        pos = {}

        def karte(x0, y0, x1, y1, e):
            hh = y1 - y0
            self.rrect(x0, y0, x1, y1, 12, fill=P["card"], outline=P["gold"] if e["lampe"] == "gruen" else P["line"],
                       width=2 if e["lampe"] == "gruen" else 1)
            lr = max(5, hh * 0.09)
            cv.create_oval(x0 + 10, y0 + 12 - lr, x0 + 10 + 2 * lr, y0 + 12 + lr,
                           fill=_hex(e["rgb"]) if e["lampe"] != "aus" else "#3a2e24", outline="")
            name = e["name"] + ("  ◆" if e.get("anzeige") == "angepinnt" else "")
            cv.create_text(x0 + 16 + 2 * lr, y0 + 12, anchor="w", text=self._clip_text(name, x1 - x0 - 40, self.f_mid),
                           font=self.f_mid, fill=P["champ"])
            if hh > 48:
                cv.create_text(x0 + 10, y0 + hh * 0.5, anchor="w", text=self._clip_text(e["sub"], x1 - x0 - 20, self.f_tiny),
                               font=self.f_tiny, fill=P["tx2"])
            cv.create_text(x0 + 10, y1 - 10, anchor="w", text=e["kanal_text"], font=self.f_small, fill=P["gold2"])
            cv.create_text(x1 - 8, y1 - 10, anchor="e", text=self._clip_text(e["aktiv"], (x1 - x0) * 0.4, self.f_tiny),
                           font=self.f_tiny, fill=P["emerald"] if e["lampe"] == "gruen" else P["tx2"])
            self.trk_hits.append((x0, y0, x1, y1, "mw_zeile", e["schluessel"]))

        for i, e in enumerate(links):
            y0 = top + i * (kh + gap)
            karte(lx0, y0, lx1, y0 + kh, e)
            pos[e["id"]] = (lx1, y0 + kh / 2)
        if not links:
            cv.create_text((lx0 + lx1) / 2, top + 30, text="kein Gerät aktiv", font=self.f_small, fill=P["tx2"])
        nr = max(1, len(rechts))
        rh = min(80, (unten - top - 18 * (nr - 1)) / nr)
        ry = top + max(0, (unten - top - nr * rh - 18 * (nr - 1)) / 2)
        for i, e in enumerate(rechts):
            y0 = ry + i * (rh + 18)
            karte(rx0, y0, rx1, y0 + rh, e)
            pos[e["id"]] = (rx0, y0 + rh / 2)
        # Mitte: die App vorne
        my0, my1 = top + (unten - top) * 0.30, top + (unten - top) * 0.66
        self.rrect(mx0, my0, mx1, my1, 16, fill="#2a2014", outline=P["gold"], width=2)
        cv.create_text((mx0 + mx1) / 2, my0 + 18, text=b["mitte"]["name"], font=self.f_mid, fill=P["champ"])
        for k, z in enumerate(b["mitte"]["zeilen"]):
            cv.create_text((mx0 + mx1) / 2, my0 + 38 + k * (self.f_tiny[1] * 1.6), font=self.f_tiny,
                           text=self._clip_text(z, mx1 - mx0 - 12, self.f_tiny), fill=P["gold"] if k == 1 else P["tx2"])
        pos["app"] = (mx0, (my0 + my1) / 2)
        # Diagnose unter der Mitte: Eingang · Thru · Ausgang (ohne Internet ablesbar, seit 11.05)
        zh = self.f_tiny[1] * 1.5
        for k, z in enumerate(self._mw_diagnose()):
            farbe = P["rose"] if ("NICHT" in z or "AUS" in z or "kein DIN" in z) else P["tx2"]
            cv.create_text(mx0 - 4, my1 + 6 + k * zh, anchor="nw", text=self._clip_text(z, rx0 - mx0 + 2, self.f_tiny),
                           font=self.f_tiny, fill=farbe)

        def strecke(punkte, farbe, an):
            for (xa, ya), (xb, yb) in zip(punkte, punkte[1:]):
                cv.create_line(xa, ya, xb, yb, fill=farbe, width=3 if an else 1, dash=() if an else (4, 4))
        n_app = 0
        for li in b["linien"]:
            if li["von"] not in pos or li["nach"] not in pos:
                continue
            (x0, y0), (x1, y1) = pos[li["von"]], pos[li["nach"]]
            farbe = _hex(li["rgb"]) if li["an"] else "#3a2e24"
            if li["nach"] == "app":
                ya = min(my1 - 10, my0 + 14 + n_app * 12)
                xm = lx1 + (mx0 - lx1) * 0.35 + n_app * 7
                n_app += 1
                strecke([(x0, y0), (xm, y0), (xm, ya), (mx0, ya)], farbe, li["an"])
                self.trk_hits.append((xm - 9, min(y0, ya) - 4, xm + 9, max(y0, ya) + 4, "mw_zeile", li["schluessel"]))
            else:
                xm = rx0 - 18
                strecke([(x0, y0), (xm, y0), (xm, y1), (x1, y1)], farbe, li["an"])
                tx, ty = (mx0 + mx1) / 2, y0 - 10
                cv.create_text(tx, ty, text=li["text"], font=self.f_small, fill=farbe if li["an"] else P["tx2"])
                self.trk_hits.append((tx - 80, ty - 11, tx + 80, ty + 11, "mw_zeile", li["schluessel"]))
        # unten: Legende, Hinweis, Bühnen-Check
        lx = 12
        for e in b["legende"]:
            cv.create_line(lx, unten + 20, lx + 20, unten + 20, fill=_hex(e["rgb"]), width=3)
            cv.create_text(lx + 24, unten + 20, anchor="w", text=e["text"], font=self.f_tiny, fill=P["tx2"])
            lx += 24 + self._textbreite(e["text"], self.f_tiny) + 16       # gemessen: die Einträge berühren sich nie
        hx = max(W * 0.5, lx)
        pk = self.probe_knopf() if hasattr(self, "probe_knopf") else None
        if pk is None or (self.mw or {}).get("blatt"):   # (unter dem offenen Auswahlblatt liegt kein Knopf)
            cv.create_text(hx, unten + 20, anchor="w", font=self.f_tiny, fill=P["gold_dim"],
                           text=self._clip_text("halten = Kanal-Raster", W * 0.78 - hx - 8, self.f_tiny))
        else:                                       # „Probe mitschreiben“: gut sichtbar dort, wo man den Weg einstellt
            self._tbtn(hx, unten + 3, W * 0.78 - 6, H - 5, "● Probe läuft" if pk[1] else "○ Probe mitschreiben", "mw_probe",
                       font=self.f_small, fg=P["rose"] if pk[1] else P["emerald"], outline=P["rose"] if pk[1] else None)
        self._tbtn(W * 0.78, unten + 3, W - 10, H - 5, "Bühnen-Check ▸", "mw_check", font=self.f_small, fg=P["gold"])
        if (self.mw or {}).get("blatt"):
            self._mw_blatt_zeichnen(W, H)

    def _mw_takt_schalter(self, b, x0, y0, x1, y1):
        """Der große Schalter: TR-8S gibt den Takt · Zynthian gibt den Takt · aus – die Stellung leuchtet."""
        cv = self.canvas
        st = b.get("takt_schalter") or []
        if not st:
            return
        cv.create_text(x0 + 4, (y0 + y1) / 2, anchor="w", text="Takt", font=self.f_small, fill=P["gold"])
        xa = x0 + self.f_small[1] * 4
        bw = (x1 - xa) / len(st)
        farben = {"gruen": P["emerald"], "rot": P["rose"], "gold": P["gold"]}
        for k, s in enumerate(st):
            a, e = xa + k * bw + 3, xa + (k + 1) * bw - 3
            f = farben.get(s["farbe"], P["champ"]) if s["an"] else P["tx2"]
            self.rrect(a, y0, e, y1, 14, fill="#2a2014" if s["an"] else P["card"], outline=f if s["an"] else P["line"],
                       width=3 if s["an"] else 1)
            cv.create_text((a + e) / 2, y0 + (y1 - y0) * 0.36, text=("● " if s["an"] else "") + s["text"],
                           font=self.f_mid, fill=f if s["an"] else P["champ"])
            cv.create_text((a + e) / 2, y0 + (y1 - y0) * 0.74, text=self._clip_text(s["unter"], e - a - 10, self.f_tiny),
                           font=self.f_tiny, fill=f if s["an"] else P["tx2"])
            self.trk_hits.append((a, y0, e, y1, "mw_takt", s["modus"]))

    def _mw_blatt_eintraege(self):
        """Alle wählbaren Einträge des Blatts der Reihe nach: [("opt", wert, text) …, ("zusatz", schluessel, text) …]"""
        bl = (self.mw or {}).get("blatt") or {}
        d = bl.get("daten")
        if not d:
            return []
        return [("opt", o["wert"], o["text"]) for o in d["optionen"]] + \
            [("zusatz", z["schluessel"], z) for z in d["zusatz"]]

    def _mw_blatt_zeichnen(self, W, H):
        cv = self.canvas
        bl = self.mw["blatt"]
        d = bl.get("daten")
        self.trk_hits = [(0, 0, W, H, "mw_blatt_aussen", None)]     # daneben tippen = schließen
        cv.create_rectangle(0, 0, W, H, fill="#000000", outline="", stipple="gray50")
        x0, y0, x1, y1 = 40, 30, W - 40, H - 22
        self.rrect(x0, y0, x1, y1, 18, fill=P["card"], outline=P["gold"], width=2)
        self.trk_hits.append((x0, y0, x1, y1, "mw_blatt_innen", None))
        titel = d["titel"] if d else "lädt …"
        # eigene Titelleiste (in Blattfarbe, unsichtbar): sonst liegt der große Titel über einer Karte der Seite darunter
        # und ragt 4 px über deren Kante (Lesbarkeits-Prüfung, „Zynthian · Kanal raus“ über dem Mischer)
        cv.create_rectangle(x0 + 8, y0 + 4, x1 - 140, y0 + 46, fill=P["card"], outline="")
        cv.create_text(x0 + 18, y0 + 24, anchor="w", text=self._clip_text(titel, x1 - 150 - (x0 + 18), self.f_big),
                       font=self.f_big, fill=P["gold"])
        self._tbtn(x1 - 130, y0 + 8, x1 - 10, y0 + 42, "✕ schließen", "mw_blatt_zu", font=self.f_small)
        if not d:
            return
        ein = self._mw_blatt_eintraege()
        cur = bl.get("i", 0)
        opt = [e for e in ein if e[0] == "opt"]
        reihen = (len(opt) + SPALTEN - 1) // SPALTEN
        gx0, gy0, gx1 = x0 + 14, y0 + 54, x1 - 14
        zusatz = d["zusatz"]
        gy1 = y1 - (70 if zusatz else 28)
        cw, ch = (gx1 - gx0) / SPALTEN, min(84, (gy1 - gy0) / max(1, reihen))
        for k, (_, wert, text) in enumerate(opt):
            r, c = divmod(k, SPALTEN)
            a, o = gx0 + c * cw + 4, gy0 + r * ch + 4
            e, u = a + cw - 8, o + ch - 8
            gewaehlt = wert == d["wert"]
            fokus = k == cur
            self.rrect(a, o, e, u, 12, fill="#2a2014" if gewaehlt else P["card2"],
                       outline=P["gold2"] if fokus else (P["gold"] if gewaehlt else P["line"]),
                       width=4 if fokus else (2 if gewaehlt else 1))
            # so groß wie es passt (Zahlen groß, „wie gekommen“ kleiner), notfalls auf zwei Zeilen
            fo = next((f for f in ((self.f_big,) if len(text) <= 4 else ()) + (self.f_mid, self.f_small)
                       if self._textbreite(text, f) <= e - a - 10), self.f_small)
            cv.create_text((a + e) / 2, (o + u) / 2, text=self._passend(text, e - a - 10, fo, 2), font=fo, justify="center",
                           fill=P["gold"] if gewaehlt else P["champ"])
            self.trk_hits.append((a, o, e, u, "mw_blatt_opt", wert))
        if zusatz:
            zy0, zy1 = y1 - 62, y1 - 22
            zw = (gx1 - gx0) / len(zusatz)
            for k, z in enumerate(zusatz):
                a, e = gx0 + k * zw + 4, gx0 + (k + 1) * zw - 4
                fokus = len(opt) + k == cur
                if z["schluessel"] == "eingang":
                    text, an = f"Eingang: {z['wert']} ▸", False
                else:
                    text, an = ("◆ " if z["schluessel"] == "anpinnen" else "") + z["text"] + (" ✓" if z["an"] else ""), z["an"]
                self.rrect(a, zy0, e, zy1, 12, fill="#2a2014" if an else P["card2"],
                           outline=P["gold2"] if fokus else (P["gold"] if an else P["line"]), width=4 if fokus else 1)
                cv.create_text((a + e) / 2, (zy0 + zy1) / 2, text=self._clip_text(text, e - a - 10, self.f_small),
                               font=self.f_small, fill=P["gold"] if an else P["champ"])
                self.trk_hits.append((a, zy0, e, zy1, "mw_blatt_zusatz", z["schluessel"]))
        cv.create_text((x0 + x1) / 2, y1 - 10, font=self.f_tiny, fill=P["tx2"],
                       text=self._clip_text("Tipp wählt · Regler 1 / Pfeile bewegen · SEL wählt · BACK schließt", x1 - x0 - 30,
                                            self.f_tiny))

    # ------------------------------------------------------------------
    # Touch
    # ------------------------------------------------------------------
    def midiweg_press(self, ev):
        h = None
        for x in reversed(getattr(self, "trk_hits", [])):
            if x[0] <= ev.x <= x[2] and x[1] <= ev.y <= x[3]:
                h = x
                break
        if not h:
            return
        art, extra = h[4], h[5]
        m = getattr(self, "mw", None) or {}
        if m.get("blatt"):
            if art == "mw_blatt_opt":
                return self._mw_blatt_waehlen(("opt", extra))
            if art == "mw_blatt_zusatz":
                return self._mw_blatt_waehlen(("zusatz", extra))
            if art in ("mw_blatt_zu", "mw_blatt_aussen"):
                return self.midiweg_blatt_zu()
            return
        if art == "mw_zurueck":
            return self.midiweg_zurueck()
        if art == "mw_check":
            return self.open_buehnencheck()
        if art == "mw_probe":
            self.probe_umschalten()
            return self.draw_midiweg()
        if art == "mw_alle":
            return self._mw_aufgabe(lambda mw: ("alle Geräte im Bild" if mw.alle_zeigen() else "nur aktive Geräte im Bild"))
        if art == "mw_takt":
            return self._mw_aufgabe(lambda mw: mw.weiter("takt:" + extra))
        if art == "mw_zeile" and extra:
            if extra.startswith(("quelle:", "ziel:")) and getattr(self, "mw", None) is not None:
                # kurz = wie bisher (beim Loslassen) · halten = Auswahlblatt
                self._mw_druck_weg()
                job = self.canvas.after(HALTEN_MS, lambda s=extra: self._mw_halten(s))
                self.mw["druck"] = {"schl": extra, "job": job, "lang": False}
                return
            self._mw_weiter(extra, 1)

    def midiweg_release(self, ev):
        m = getattr(self, "mw", None)
        if m is None:
            return
        d = self._mw_druck_weg()
        if d and not d["lang"]:
            self._mw_weiter(d["schl"], 1)

    def _mw_druck_weg(self):
        m = getattr(self, "mw", None) or {}
        d = m.get("druck")
        m["druck"] = None
        if d and d.get("job"):
            try:
                self.canvas.after_cancel(d["job"])
            except Exception:
                pass
        return d

    def _mw_halten(self, schluessel):
        m = getattr(self, "mw", None)
        if m is None or self.mode != "midiweg":
            return
        d = m.get("druck")
        if d:
            d["lang"], d["job"] = True, None
        self.midiweg_blatt_auf(schluessel)

    # ------------------------------------------------------------------
    # Auswahlblatt
    # ------------------------------------------------------------------
    def midiweg_blatt_auf(self, schluessel):
        """Auswahlblatt für ein Gerät oder Ziel öffnen (Halten, SEL halten). Daten im Hintergrund."""
        m = getattr(self, "mw", None)
        mw = self._zg2("midiweg")
        if m is None or mw is None or not hasattr(mw, "kanal_auswahl"):
            return
        ref = ":".join(str(schluessel).split(":")[:2])
        m["blatt"] = {"ref": ref, "daten": None, "i": 0}
        self._mw_blatt_laden(waehle_aktuell=True)
        self.draw_midiweg()

    def _mw_blatt_laden(self, waehle_aktuell=False):
        mw = self._zg2("midiweg")
        bl = (getattr(self, "mw", None) or {}).get("blatt")
        if bl is None:
            return
        ref = bl["ref"]

        def fertig(ok, d):
            b2 = (getattr(self, "mw", None) or {}).get("blatt")
            if b2 is None or b2["ref"] != ref:
                return
            if not ok:
                self.mw["blatt"] = None
                self._flash(f"MIDI-Weg: {d}")
            else:
                b2["daten"] = d
                if waehle_aktuell:
                    b2["i"] = next((k for k, o in enumerate(d["optionen"]) if o["wert"] == d["wert"]), 0)
            if self.mode == "midiweg":
                self.draw_midiweg()
        hintergrund.ausfuehren(lambda: mw.kanal_auswahl(ref), fertig, name="zs-midiweg-blatt")

    def midiweg_blatt_zu(self):
        m = getattr(self, "mw", None)
        if m is not None and m.get("blatt"):
            m["blatt"] = None
            if self.mode == "midiweg":
                self.draw_midiweg()

    def midiweg_blatt_bewegen(self, schritt):
        """Regler 1 (±1) oder Pfeile (◀ ▶ ±1, ▲ ▼ eine Reihe) im Blatt."""
        bl = (getattr(self, "mw", None) or {}).get("blatt")
        ein = self._mw_blatt_eintraege()
        if not bl or not ein:
            return
        n_opt = sum(1 for e in ein if e[0] == "opt")
        i = bl.get("i", 0)
        if schritt in ("UP", "DOWN"):
            if schritt == "DOWN":
                i = i + SPALTEN if i + SPALTEN < n_opt else (n_opt if i < n_opt and n_opt < len(ein) else i)
            else:
                i = i - SPALTEN if n_opt > i >= SPALTEN else (max(0, n_opt - SPALTEN) if i >= n_opt else i)
        elif schritt in ("LEFT", "RIGHT"):
            i += 1 if schritt == "RIGHT" else -1
        else:
            i += 1 if schritt > 0 else -1
        bl["i"] = max(0, min(len(ein) - 1, i))
        self.draw_midiweg()

    def _mw_blatt_waehlen(self, eintrag=None):
        """Eine Option wählen (Kanal → speichern und Blatt zu) oder eine Zusatzzeile umschalten (Blatt bleibt offen)."""
        from . import dauertest
        bl = (getattr(self, "mw", None) or {}).get("blatt")
        mw = self._zg2("midiweg")
        if not bl or mw is None or not bl.get("daten"):
            return
        if eintrag is None:
            ein = self._mw_blatt_eintraege()
            if not ein:
                return
            e = ein[min(bl.get("i", 0), len(ein) - 1)]
            eintrag = (e[0], e[1])
        if dauertest.gesperrt("MIDI-Weg ändern"):
            return
        ref, art, wert = bl["ref"], eintrag[0], eintrag[1]
        if art == "opt":
            self.mw["blatt"] = None
            self._mw_aufgabe(lambda m_: f"{bl['daten']['name']}: {m_.kanal_setzen(ref, wert)}", zuordnung=ref)
        else:
            self._mw_aufgabe(lambda m_: m_.zusatz_setzen(ref, wert), blatt_neu=True, zuordnung=ref)

    def midiweg_sel(self, t):
        """SEL / Regler drücken auf der Seite. Blatt offen: wählen. SEL halten auf Gerät/Ziel: Blatt auf.
        → True, wenn erledigt (sonst wie überall: Fokus antippen)."""
        m = getattr(self, "mw", None)
        if m is None or self.mode != "midiweg":
            return False
        if m.get("blatt"):
            self._mw_blatt_waehlen()
            return True
        if t in ("B", "L"):
            h = self._mw_fokus_treffer()
            if h is not None and h[4] == "mw_zeile" and str(h[5]).startswith(("quelle:", "ziel:")):
                self.midiweg_blatt_auf(h[5])
            else:
                self.fokus_ausloesen()          # SEL etwas länger auf etwas anderem = wie antippen (nicht zurück)
            return True
        return False

    def _mw_fokus_treffer(self):
        if not getattr(self, "fokus_aktiv", False):
            return None
        z = self._fokus_ziele()
        if not z:
            return None
        r = tuple(z[min(getattr(self, "fokus_i", 0), len(z) - 1)])
        return next((h for h in reversed(self.trk_hits) if tuple(h[:4]) == r), None)

    # ------------------------------------------------------------------
    # Umstellen
    # ------------------------------------------------------------------
    def _mw_aufgabe(self, arbeit_mw, blatt_neu=False, zuordnung=None):
        """Eine Änderung am MIDI-Weg im Hintergrund, danach spiegeln, Bild auffrischen, kurz melden."""
        from . import dauertest
        if dauertest.gesperrt("MIDI-Weg ändern"):
            return
        mw = self._zg2("midiweg")
        if mw is None:
            return

        def arbeit():
            wert = arbeit_mw(mw)
            alt = mw.alt_ansicht()
            alt["takt_modus"] = mw.takt()["modus"]
            return wert, alt, mw.lesen(), mw.bild_daten("Mischpult")

        def fertig(ok, w):
            if not ok:
                return self._flash(f"MIDI-Weg: {w}")
            wert, alt, d, b = w
            self._mw_spiegeln(alt)
            if zuordnung:
                self._mw_zuordnung_spiegeln(d, zuordnung)
            self._flash(wert if str(wert).startswith(("MIDI-Weg", "Takt")) else f"MIDI-Weg: {wert}")
            m = getattr(self, "mw", None)
            if m is not None:
                m.update(daten=d, bild=b, zeit=time.monotonic(), laedt=False)
                if blatt_neu and m.get("blatt"):
                    self._mw_blatt_laden()
                if self.mode == "midiweg":
                    self.draw_midiweg()
        hintergrund.ausfuehren(arbeit, fertig, name="zs-midiweg-weiter")

    def _mw_weiter(self, schluessel, richtung):
        self._mw_aufgabe(lambda mw: mw.weiter(schluessel, richtung))

    def _mw_zuordnung_spiegeln(self, d, ref):
        """Handpan/Keytar bewusst zugeordnet (Eingang + Kanal 1–16) → auch in die Mischpult-Einstellungen
        (handpan_geraet/_kanal, keytar_geraet/_kanal: Klangteppich, Ton-Anzeige, mehrere Kanäle)."""
        gid = str(ref).split(":")[1] if ":" in str(ref) else str(ref)
        if gid not in ("handpan", "keytar"):
            return
        q = next((x for x in d.get("quellen", []) if x["id"] == gid), None)
        g_ = getattr(self.bridge, "geraete", None)
        if q is None or not q.get("kanal") or g_ is None:
            return
        try:
            port = next((p for p in list(getattr(g_, "ports", {})) if g_._anschluss(p) == q["anschluss"]
                         or (q["anschluss"].startswith("usb:") and g_._anschluss(p).startswith(q["anschluss"]))), None)
            if port is None:
                return
            neu = {f"{gid}_geraet": port, f"{gid}_kanal": int(q["kanal"]) - 1}
            if all(self.settings.get(k) == v for k, v in neu.items()):
                return
            from . import settings as st_
            st_.save(self.settings, neu)
            log.info(f"ZynSimple: MIDI-Weg-Zuordnung übernommen: {neu}")
        except Exception as e:
            log.warning(f"ZynSimple: Zuordnung spiegeln: {e}")

    def _mw_spiegeln(self, alt):
        """Die Thru-Werte in die Mischpult-Einstellungen (sein bisheriger MIDI-Weg liest sie dort) und neu verbinden."""
        try:
            from . import settings as st_
            neu = {k: alt[k] for k in ("din_thru", "thru_kanal_ein", "thru_kanal_aus")
                   if k in alt and self.settings.get(k, True if k == "din_thru" else 0) != alt[k]}
            takt = {"app": "senden", "extern": "folgen", "aus": "aus"}.get(alt.get("takt_modus"))
            if takt and takt != self.settings.get("takt"):
                neu["takt"] = takt
            if neu:
                for k, v in neu.items():
                    if k == "takt":
                        st_.save(self.settings, {k: v})
                    else:
                        st_.save_intern(self.settings, k, v)          # Thru-Werte stehen nicht in der Einstellungs-Liste
                if "takt" in neu:
                    try:
                        st_.apply_live(self.bridge, "takt")
                    except Exception as e:
                        log.warning(f"ZynSimple: Takt anwenden: {e}")
                log.info(f"ZynSimple: MIDI-Weg übernommen: {neu}")
            g_ = getattr(self.bridge, "geraete", None)
            if g_ is not None and (set(neu) - {"takt"} or self.settings.get("din_thru", True)):
                (g_.anstossen if hasattr(g_, "anstossen") else g_.start)()     # sofort neu verbinden, ohne Neustart
        except Exception as e:
            log.warning(f"ZynSimple: MIDI-Weg spiegeln: {e}")

    def midiweg_regler(self, nr, d):
        """Blatt offen: Regler 1 bewegt die Auswahl (die anderen tun nichts). Sonst Regler 1 = Thru-Kanal rein ·
        2 = Streichfett-Kanal raus; 3, 4 = Fokus."""
        m = getattr(self, "mw", None) or {}
        if m.get("blatt"):
            if nr == 0:
                self.midiweg_blatt_bewegen(d)
            return True
        daten = m.get("daten")
        if daten is None:
            return False
        if nr == 0:
            i = next((k for k, w in enumerate(daten["wege"]) if w["art"] == "thru"), None)
            if i is not None:
                self._mw_weiter(f"weg:{i}:kanal_rein", d)
                return True
        if nr == 1:
            z = next((z for z in daten["ziele"] if z["anschluss"] == "din"), None)
            if z:
                self._mw_weiter(f"ziel:{z['id']}:kanal", d)
                return True
        return False

    def midiweg_pfeil(self, rolle):
        """Pfeile: im Blatt bewegen sie das Raster (→ True), sonst den Fokus der Seite (→ False)."""
        if (getattr(self, "mw", None) or {}).get("blatt"):
            self.midiweg_blatt_bewegen(rolle)
            return True
        return False

    def midiweg_abgleichen(self):
        """Hat jemand anderes (andere App, Zentrale) den MIDI-Weg umgestellt? Dann die Werte ins Mischpult übernehmen.
        Billig: nur die Änderungszeit der Datei; gelesen wird im Hintergrund."""
        mw = self._zg2("midiweg")
        if mw is None:
            return
        nr = mw.stand_nr()
        if nr == getattr(self, "_mw_abgleich_nr", None):
            return
        self._mw_abgleich_nr = nr

        def arbeit():
            alt = mw.alt_ansicht()
            alt["takt_modus"] = mw.takt()["modus"]
            return alt
        hintergrund.ausfuehren(arbeit, lambda ok, alt: ok and self._mw_spiegeln(alt), name="zs-midiweg-abgleich")

    def midiweg_zurueck(self):
        m = getattr(self, "mw", None)
        if m is not None and m.get("blatt"):
            return self.midiweg_blatt_zu()          # BACK schließt zuerst das Auswahlblatt
        if m is not None:
            self._mw_druck_weg()
        self.mw = None
        self.mode = "mix"
        self.sig = None
        glatt.vergessen(self, "midiweg")
