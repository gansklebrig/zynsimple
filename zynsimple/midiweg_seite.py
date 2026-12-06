# -*- coding: utf-8 -*-
"""
ZynSimple – Seite „MIDI-Weg“ (PAD-Taste; nochmal PAD = Bühnen-Check)

Ein Bild statt Listen, dieselbe Einstellung in jedem Programm (zyngemeinsam.midiweg, Datei midi-weg.json):
Geräte links (Handpan, Keytar, BeatStep Pro, TR-8S, erkannte USB-Geräte) mit Kanal und Lämpchen (letzte Note, Takt,
still), die App vorne in der Mitte („hört mit“), Ziele rechts (Streichfett am DIN-Ausgang, Zynthian), dazwischen
Linien: Glut = geht weiter (Thru), Violett = spielt mit, Gelb = Takt.

Antippen: Gerät = Kanal weiter (alle → erkennen → 1 … 16) · Ziel = Kanal raus weiter · Linie = an/aus ·
Takt-Feld = Takt-Quelle (extern → App führt → aus – NUR hier, nie per Taste).
Tasten: Regler/Pfeile wählen, SEL tippt an, Regler 1 = Thru-Kanal rein, Regler 2 = Streichfett-Kanal raus,
PAD = Bühnen-Check, BACK = zurück. Gespeichert wird sofort (im Hintergrund).
Das Mischpult spiegelt die Thru-Werte zusätzlich in seine eigenen Einstellungen (din_thru, thru_kanal_ein/aus), damit
sein bisheriger MIDI-Weg unverändert weiterläuft.

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt MidiWegBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren (Schreiben über hintergrund.ausfuehren).
"""

import logging
import time

from . import hintergrund
from .zeichen import P

log = logging.getLogger("zynsimple")


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(x))) for x in rgb[:3])


class MidiWegBaustein:
    """MIDI-Weg: Geräte links, Ziele rechts, Linien, Lämpchen."""

    def open_midiweg(self):
        from . import dauertest
        if dauertest.gesperrt("MIDI-Weg"):
            return
        mw = self._zg2("midiweg")
        if mw is None:
            return self._flash("MIDI-Weg braucht die gemeinsame Bibliothek (zyngemeinsam 2) – Einstellungen → Geräte")
        self.mw = {"daten": None, "nr": None, "zeit": 0.0, "laedt": True, "sig": None}
        g_ = getattr(self.bridge, "geraete", None)
        if g_ is not None:                  # Lämpchen brauchen den Mithörer – auch wenn Thru gerade aus ist
            try:
                g_.start()
            except Exception:
                pass
        self.mode = "midiweg"
        self.fokus_i = 0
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
        if self.mode != "midiweg" or m is None or m.get("laedt"):
            return
        if time.monotonic() - m.get("zeit", 0) > 0.8:
            m["laedt"] = True
            self._mw_laden()

    def _mw_sig(self, b):
        return repr(([(x["id"], x["kanal_text"], x["lampe"], x["aktiv"]) for x in b["links"] + b["rechts"]],
                     [(li["text"], li["an"]) for li in b["linien"]], b["takt"]["wort"], b["takt"]["farbe"], self._mw_diagnose()))

    def _mw_diagnose(self):
        """Eingang · Thru · Ausgang des Mischpults (geraete.py) – drei Zeilen, nur Speicher."""
        g_ = getattr(getattr(self, "bridge", None), "geraete", None)
        if g_ is None:
            return ["Eingang: MIDI-Geräte nicht verfügbar"]
        try:
            return g_.diagnose_zeilen()
        except Exception as e:
            return [f"Diagnose: {e}"]

    def draw_midiweg(self):
        cv = self.canvas
        m = getattr(self, "mw", None) or {}
        b = m.get("bild")
        if b is not None:
            sig = self._mw_sig(b)
            if sig == m.get("sig") and cv.find_withtag("midiweg"):
                return
            m["sig"] = sig
        cv.delete("all")
        self.trk_hits = []
        W, H = self._geom()
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="", tags="midiweg")
        cv.create_text(16, 22, anchor="w", text="MIDI-Weg", font=self.f_big, fill=P["gold"])
        cv.create_text(16 + self.f_big[1] * 6.2, 24, anchor="w", text="gilt in jedem Programm · eine Einstellung für alle",
                       font=self.f_tiny, fill=P["tx2"])
        self._tbtn(W - 150, 4, W - 8, 40, "← Zurück", "mw_zurueck", font=self.f_small)
        if b is None:
            cv.create_text(W / 2, H / 2, text="lädt …", font=self.f_mid, fill=P["tx2"])
            return
        top, unten = 50, H - 44
        # Spalten
        lx0, lx1 = 10, W * 0.31
        mx0, mx1 = W * 0.39, W * 0.62
        rx0, rx1 = W * 0.69, W - 10
        links, rechts = b["links"], b["rechts"]
        n = max(1, len(links))
        gap = 6
        kh = min(78, (unten - top - gap * (n - 1)) / n)
        pos = {}

        def karte(x0, y0, x1, y1, e, art):
            rgb = e["rgb"]
            self.rrect(x0, y0, x1, y1, 12, fill=P["card"], outline=P["gold"] if e["lampe"] == "gruen" else P["line"],
                       width=2 if e["lampe"] == "gruen" else 1)
            lr = max(5, kh * 0.09)
            cv.create_oval(x0 + 10, y0 + 12 - lr, x0 + 10 + 2 * lr, y0 + 12 + lr,
                           fill=_hex(rgb) if e["lampe"] != "aus" else "#3a2e24", outline="")
            cv.create_text(x0 + 16 + 2 * lr, y0 + 12, anchor="w", text=self._clip_text(e["name"], x1 - x0 - 40, self.f_mid),
                           font=self.f_mid, fill=P["champ"])
            if kh > 48:
                cv.create_text(x0 + 10, y0 + kh * 0.5, anchor="w", text=self._clip_text(e["sub"], x1 - x0 - 20, self.f_tiny),
                               font=self.f_tiny, fill=P["tx2"])
            cv.create_text(x0 + 10, y1 - 10, anchor="w", text=e["kanal_text"], font=self.f_small, fill=P["gold2"])
            cv.create_text(x1 - 8, y1 - 10, anchor="e", text=self._clip_text(e["aktiv"], (x1 - x0) * 0.4, self.f_tiny),
                           font=self.f_tiny, fill=P["emerald"] if e["lampe"] == "gruen" else P["tx2"])
            self.trk_hits.append((x0, y0, x1, y1, art, e["schluessel"]))

        for i, e in enumerate(links):
            y0 = top + i * (kh + gap)
            karte(lx0, y0, lx1, y0 + kh, e, "mw_zeile")
            pos[e["id"]] = (lx1, y0 + kh / 2)
        nr = max(1, len(rechts))
        rh = min(84, (unten - top - 20 * (nr - 1)) / nr)
        ry = top + max(0, (unten - top - nr * rh - 20 * (nr - 1)) / 2)
        for i, e in enumerate(rechts):
            y0 = ry + i * (rh + 20)
            kh_alt, kh = kh, rh
            karte(rx0, y0, rx1, y0 + rh, e, "mw_zeile")
            kh = kh_alt
            pos[e["id"]] = (rx0, y0 + rh / 2)
        # Mitte: die App vorne
        my0, my1 = top + (unten - top) * 0.34, top + (unten - top) * 0.74
        self.rrect(mx0, my0, mx1, my1, 16, fill="#2a2014", outline=P["gold"], width=2)
        cv.create_text((mx0 + mx1) / 2, my0 + 20, text=b["mitte"]["name"], font=self.f_mid, fill=P["champ"])
        for k, z in enumerate(b["mitte"]["zeilen"]):
            cv.create_text((mx0 + mx1) / 2, my0 + 44 + k * (self.f_tiny[1] * 1.6), font=self.f_tiny,
                           text=self._clip_text(z, mx1 - mx0 - 12, self.f_tiny), fill=P["gold"] if k == 1 else P["tx2"])
        pos["app"] = (mx0, (my0 + my1) / 2)
        # Diagnose unten über die ganze Breite: Eingang · Thru · Ausgang (ohne Internet ablesbar)
        dz = self._mw_diagnose()
        zh = self.f_tiny[1] * 1.5
        for k, z in enumerate(dz):
            farbe = P["rose"] if ("NICHT" in z or "AUS" in z or "kein DIN" in z) else P["tx2"]
            cv.create_text(mx0 - 4, my1 + 8 + k * zh, anchor="nw", text=self._clip_text(z, rx0 - mx0 + 2, self.f_tiny),
                           font=self.f_tiny, fill=farbe)
        # Linien: Thru läuft über der Mitte hinweg nach rechts, „spielt mit“ und Takt münden links in die App.
        # (Einzelne Strecken statt einer Polylinie – dann sieht es auch in der Test-Attrappe richtig aus.)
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
                ya = min(my1 - 10, my0 + 16 + n_app * 14)
                xm = lx1 + (mx0 - lx1) * 0.35 + n_app * 7
                n_app += 1
                strecke([(x0, y0), (xm, y0), (xm, ya), (mx0, ya)], farbe, li["an"])
                self.trk_hits.append((xm - 9, min(y0, ya) - 4, xm + 9, max(y0, ya) + 4, "mw_zeile", li["schluessel"]))
            else:
                xm = rx0 - 18
                strecke([(x0, y0), (xm, y0), (xm, y1), (x1, y1)], farbe, li["an"])
                tx, ty = (mx0 + mx1) / 2, y0 - 11
                cv.create_text(tx, ty, text=li["text"], font=self.f_small, fill=farbe if li["an"] else P["tx2"])
                self.trk_hits.append((tx - 80, ty - 12, tx + 80, ty + 12, "mw_zeile", li["schluessel"]))
        # unten: Takt-Quelle, Legende, Bühnen-Check
        tk = b["takt"]
        f_tk = {"gruen": P["emerald"], "rot": P["rose"], "gold": P["gold"]}.get(tk["farbe"], P["tx2"])
        self._tbtn(10, unten + 4, W * 0.3, H - 6, f"Takt: {tk['wort']} · {tk['unter']}".rstrip(" ·"), "mw_zeile", "takt",
                   fg=f_tk, outline=f_tk, font=self.f_small)
        lx = W * 0.32
        for e in b["legende"]:
            cv.create_line(lx, unten + 22, lx + 22, unten + 22, fill=_hex(e["rgb"]), width=3)
            cv.create_text(lx + 26, unten + 22, anchor="w", text=e["text"], font=self.f_tiny, fill=P["tx2"])
            lx += W * 0.15
        self._tbtn(W * 0.78, unten + 4, W - 10, H - 6, "Bühnen-Check ▸", "mw_check", font=self.f_small, fg=P["gold"])
        self._fokus_zeichnen()

    def midiweg_press(self, ev):
        h = None
        for x in reversed(getattr(self, "trk_hits", [])):
            if x[0] <= ev.x <= x[2] and x[1] <= ev.y <= x[3]:
                h = x
                break
        if not h:
            return
        art, extra = h[4], h[5]
        if art == "mw_zurueck":
            return self.midiweg_zurueck()
        if art == "mw_check":
            return self.open_buehnencheck()
        if art == "mw_zeile" and extra:
            self._mw_weiter(extra, 1)

    def _mw_weiter(self, schluessel, richtung):
        from . import dauertest
        if dauertest.gesperrt("MIDI-Weg ändern"):
            return
        mw = self._zg2("midiweg")
        if mw is None:
            return

        def arbeit():
            wert = mw.weiter(schluessel, richtung)
            alt = mw.alt_ansicht()
            alt["takt_modus"] = mw.takt()["modus"]
            return wert, alt, mw.lesen(), mw.bild_daten("Mischpult")

        def fertig(ok, w):
            if not ok:
                return self._flash(f"MIDI-Weg: {w}")
            wert, alt, d, b = w
            self._mw_spiegeln(alt)
            self._flash(f"MIDI-Weg: {wert}")
            m = getattr(self, "mw", None)
            if m is not None:
                m.update(daten=d, bild=b, zeit=time.monotonic(), laedt=False)
                if self.mode == "midiweg":
                    self.draw_midiweg()
        hintergrund.ausfuehren(arbeit, fertig, name="zs-midiweg-weiter")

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
        """Regler 1 = Thru-Kanal rein · 2 = Streichfett-Kanal raus (wie im Entwurf); 3, 4 = Fokus."""
        m = getattr(self, "mw", None) or {}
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
        self.mw = None
        self.mode = "mix"
        self.sig = None
