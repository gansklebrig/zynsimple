# -*- coding: utf-8 -*-
"""
ZynSimple – „Probe mitschreiben“ und die Seite „Probe-Bericht“ (PAD dreimal, ⇄ Apps, Knopf im MIDI-Weg und im Bühnen-Check)

Bei einer echten Probe schreibt das Gerät mit, was gespielt und was weitergeleitet wird (zyngemeinsam.probe): MIDI je
Quelle, Thru-Stand und Verbindungen, Pegel roh am Eingang / der Handpan-Spur / der Summe, Soundkarte, Bedienung,
Aussetzer, Last, Wärme. Danach zeigt diese Seite – ohne Internet – je Kettenglied ein Urteil im Klartext und EINEN Satz
„Wahrscheinliche Ursache / Was tun“. Der ganze Bericht geht mit „Alle Meldungen senden“ ins Diagnose-Repository.

Bedienung der Seite:
  PLAY      Probe an / aus (wie der große Knopf)         F1 / F2   älterer / neuerer Bericht
  PAD       weiter zum MIDI-Weg                           BACK      zurück zum Mischer
  Regler 1 / Pfeile wählen, SEL tippt an (wie auf jeder Seite)

Das Mischpult liefert dem Mitschreiber alle 2 s seinen Zustand (_probe_zustand, läuft im Faden des Mitschreibers –
nie im Tk-Faden, nie im Ton-Faden): Seite, Thru-Verbindungen, Handpan-Spur, drei Pegel, zwei Zähler.
"""
import logging
import time

from .zeichen import FLOOR, P

log = logging.getLogger("zynsimple")
PROBE_FARBE = {"gruen": P["emerald"], "gelb": "#f5d90a", "rot": P["rose"], "offen": P["tx2"]}
PROBE_GRUND = {"gruen": "#16241b", "gelb": "#2c2a10", "rot": "#3a1218", "offen": P["card"]}


class ProbeBaustein:
    """Probe mitschreiben: Schalter, Zustand fürs Mitschreiben, Seite „Probe-Bericht“."""

    # ---- Mitschreiben ----
    def probe_starten_faden(self):
        """Einmal beim Aufbau der Oberfläche: der Mitschreiber (ein Faden; ohne Probe ein Dateiblick alle 5 s)."""
        pr = self._zg2("probe")
        if pr is None or getattr(self, "_probe_ms", None) is not None:
            return
        try:
            self._probe_ms = pr.mitschreiber("Mischpult", zustand=self._probe_zustand)
        except Exception as e:
            log.warning(f"ZynSimple: Probe-Mitschreiber startet nicht ({e})")

    def _probe_zustand(self):  # hintergrund (läuft im Faden des Mitschreibers)
        """→ {"fest", "mess", "zaehler"} – nur lesen, nichts verstellen."""
        from . import eingang_messer, handpan_kanal
        fest, mess, zaehler = {"seite": self.mode}, {}, {}
        g = getattr(self.bridge, "geraete", None)
        if g is not None:
            fest["mithoerer"] = "ja" if g.lauf else "nein"
            fest["hoert"] = ", ".join(sorted(g.ports)) or "nichts"
            fest["handpan_geraet"] = g._hp or "–"
            k_ein, k_aus = g._thru_kanaele
            fest["thru_kanaele"] = f"rein {k_ein or 'alle'} → raus {k_aus or 'wie gekommen'}"
            nach = []
            try:
                if g.thru is not None and g.jc is not None:
                    from . import jack_sicher            # nur Namen – rechnet mit verschwindenden Ports
                    nach = jack_sicher.verbindungen(g.jc, g.thru)
            except Exception:
                pass
            fest["thru_ausgang"] = "da" if g.thru is not None else "fehlt"
            fest["thru_nach"] = ", ".join(sorted(nach)) or "nichts"
            fest["thru_direkt"] = ", ".join(f"{q} → {z}" for q, z in sorted(g._direkt)) or "nein"
            fest["takt_durch"] = "an" if g._takt_durch else "aus"
            from .geraete import RX_DIN
            zaehler["ein_din"] = sum(n for name, n in list(g.ein_zahl.items()) if RX_DIN.search(name))
            zaehler["ein_alle"] = sum(g.ein_zahl.values())
            zaehler["thru_n"] = g.thru_n
        spuren = handpan_kanal.kanaele(self.bridge)
        hp = spuren[0] if spuren else None
        if hp is None:
            fest["spur"] = "keine"
        else:
            fest["spur"] = hp["name"]
            fest["spur_eingaenge"] = ", ".join(str(i) for i in hp["inputs"])
            fest["spur_stumm"] = "ja" if hp["mute"] else "nein"
            lv = hp["level"]
            fest["spur_fader"] = f"{round(lv * 100)} %" if lv is not None else "?"
            fest["spur_fader_unten"] = "ja" if (lv is not None and lv < 0.05) else "nein"
        m = eingang_messer.messer()               # roh an der Buchse: läuft, solange die Probe mitschreibt
        m.anstossen()
        w = m.pegel()
        if w:
            mess["eingang_roh_db"] = round(max(w), 1)
            for k, v in enumerate(w[:2]):
                mess[f"eingang_{k + 1}_db"] = round(v, 1)
        elif m.fehler:
            fest["eingang_messer"] = str(m.fehler)[:60]
        if getattr(self, "shown", False):         # Pegel der Spuren gibt es nur, solange das Mischpult vorne ist
            for s in list(self.strips):
                me = s.get("meter")
                if not me:
                    continue
                v = round(max(me[0], me[1], FLOOR), 1)
                if s.get("kind") == "main":
                    mess["summe_db"] = v
                elif hp is not None and s.get("id") == hp["id"]:
                    mess["spur_db"] = v
        return {"fest": fest, "mess": mess, "zaehler": zaehler}

    def probe_an(self):
        pr = self._zg2("probe")
        return bool(pr is not None and pr.an())

    def probe_umschalten(self):
        """Der Schalter „Probe mitschreiben“ – von jeder Seite aus. Kehrt sofort zurück."""
        pr = self._zg2("probe")
        if pr is None:
            return self._flash("Probe mitschreiben braucht die gemeinsame Bibliothek (zyngemeinsam 2.12)")
        from . import dauertest
        if dauertest.gesperrt("Probe mitschreiben"):
            return
        self.probe_starten_faden()
        if pr.umschalten("Mischpult"):
            self._flash("● Probe wird mitgeschrieben – spielt einfach. Ausschalten: hier nochmal (endet sonst nach 2 Stunden)")
        else:
            self._flash("■ Probe beendet – der Bericht steht gleich hier (PAD dreimal)")
            self._probe_nr = 0
        self._probe_alt = 0.0
        if self.mode == "probe":
            self.draw_probe()

    def probe_knopf(self):
        """(Text, läuft) für kleine Knöpfe auf anderen Seiten."""
        pr = self._zg2("probe")
        if pr is None:
            return None
        try:
            return pr.knopf_text()
        except Exception:
            return None

    # ---- Seite „Probe-Bericht“ ----
    def _probe_holen(self):
        """Bericht im Hintergrund lesen (Dateien) – die Seite zeichnet nur, was schon da ist."""
        from . import hintergrund
        pr = self._zg2("probe")
        if pr is None or getattr(self, "_probe_laedt", False):
            return
        nr = getattr(self, "_probe_nr", 0)
        self._probe_laedt = True
        self._probe_alt = time.monotonic()

        def lesen():
            l = pr.liste()
            if not l:
                return [], None, 0
            i = max(0, min(len(l) - 1, nr))
            return l, pr.bericht(l[i]["name"]), i

        def fertig(ok, wert):
            self._probe_laedt = False
            if ok and wert:
                self._probe_liste, self._probe_daten, self._probe_nr = wert
            self._probe_da = True
            if self.mode == "probe":
                self.draw_probe()
        hintergrund.ausfuehren(lesen, fertig, name="zs-probe-bericht")

    def open_probe(self):
        if self._zg2("probe") is None:
            return self._flash("Probe-Bericht braucht die gemeinsame Bibliothek (zyngemeinsam 2.12)")
        self.probe_starten_faden()
        self.mode = "probe"
        self.fokus_i = 0
        self._probe_nr = 0
        self._probe_sig = None
        from . import glatt
        glatt.vergessen(self, "probe")
        self._probe_holen()
        self.draw_probe()

    def tick_probe(self):
        if self.mode != "probe":
            return
        an = self.probe_an()
        if time.monotonic() - getattr(self, "_probe_alt", 0.0) > (4.0 if an else 30.0):
            self._probe_holen()
        if self._probe_signatur() != getattr(self, "_probe_sig", None):
            self.draw_probe()

    def _probe_signatur(self):
        k = self.probe_knopf()
        d = getattr(self, "_probe_daten", None) or {}
        return repr((k, getattr(self, "_probe_nr", 0), len(getattr(self, "_probe_liste", []) or []), d.get("name"),
                     d.get("ursache"), [(x["stufe"], x["satz"]) for x in d.get("glieder", []) + (d.get("programme") or [])],
                     d.get("kopf")))

    def draw_probe(self):
        from . import glatt
        W, H = self._geom()
        self.trk_hits = []
        self._probe_sig = self._probe_signatur()
        d = getattr(self, "_probe_daten", None)
        liste = getattr(self, "_probe_liste", []) or []
        nr = getattr(self, "_probe_nr", 0)
        knopf = self.probe_knopf() or ("○ Probe mitschreiben", False)
        with glatt.Zeichnung(self, "probe"):
            cv = self.canvas
            cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
            cv.create_text(16, 22, anchor="w", text="Probe-Bericht", font=self.f_big, fill=P["gold"])
            x = 16 + self._textbreite("Probe-Bericht", self.f_big) + 14
            kopf = (d or {}).get("kopf") or ("lese …" if not getattr(self, "_probe_da", False) else "noch keine Probe mitgeschrieben")
            cv.create_text(x, 24, anchor="w", font=self.f_tiny, fill=P["tx2"],
                           text=self._clip_text(kopf, W - 160 - x, self.f_tiny))
            self._tbtn(W - 150, 4, W - 8, 40, "← Zurück", "pr_zurueck", font=self.f_small)
            # Schalter + Blättern
            y = 46
            an = knopf[1]
            bw = 96
            self._tbtn(10, y, W - 20 - 2 * bw, y + 48, knopf[0] + (" · antippen = beenden" if an else ""), "pr_schalter",
                       sub="PLAY · schreibt mit, was gespielt und weitergeleitet wird (kein Ton-Mitschnitt)" if not an else
                           "PLAY · der Bericht unten wächst mit – endet von selbst nach 2 Stunden",
                       fill="#3a1218" if an else "#16301f", fg=P["rose"] if an else P["emerald"],
                       outline=P["rose"] if an else P["emerald"], font=self.f_small)
            self._tbtn(W - 14 - 2 * bw, y, W - 12 - bw, y + 48, "‹ älter", "pr_aelter", sub="F1", font=self.f_small,
                       on=nr < len(liste) - 1)
            self._tbtn(W - 10 - bw, y, W - 10, y + 48, "neuer ›", "pr_neuer", sub="F2", font=self.f_small, on=nr > 0)
            y += 54
            if not d:
                cv.create_text(W / 2, (y + H) / 2 - 20, font=self.f_small, fill=P["champ"], width=W - 80, justify="center",
                               text="Noch kein Bericht.\n\nVor der Probe „Probe mitschreiben“ antippen, spielen, danach wieder "
                                    "antippen – dann steht hier, welches Glied der Kette hakt.")
            else:
                # Urteil: wahrscheinliche Ursache + was tun
                fa = PROBE_FARBE.get(d.get("stufe"), P["tx2"])
                zs, zt = self._zeilenhoehe(self.f_small), self._zeilenhoehe(self.f_tiny)
                uh = 2 * zs + 2 * zt + 16
                self.rrect(10, y, W - 10, y + uh, 12, fill=PROBE_GRUND.get(d.get("stufe"), P["card"]), outline=fa, width=3)
                cv.create_text(22, y + 6, anchor="nw", font=self.f_small, fill=P["champ"],
                               text=self._passend("Wahrscheinliche Ursache: " + (d.get("ursache") or "–"), W - 44, self.f_small, 2))
                cv.create_text(22, y + 10 + 2 * zs, anchor="nw", font=self.f_tiny, fill=P["gold"],
                               text=self._passend("Was tun: " + (d.get("was_tun") or "–"), W - 44, self.f_tiny, 2))
                y += uh + 6
                # Weitere Programme (Tekk-Maschine, Barden Beats …): je eine Zeile im Klartext – antippen = ganz lesen
                for k, x_ in enumerate((d.get("programme") or [])[:2]):
                    fa = PROBE_FARBE.get(x_["stufe"], P["tx2"])
                    ph = max(40, 2 * zt + 8)
                    self.rrect(10, y, W - 10, y + ph, 10, fill=PROBE_GRUND.get(x_["stufe"], P["card"]), outline=fa, width=2)
                    cv.create_text(26, y + ph / 2, text=x_["zeichen"], font=self.f_small, fill=fa)
                    cv.create_text(42, y + 4, anchor="nw", font=self.f_tiny, fill=P["champ"],
                                   text=self._passend(f"{x_['titel']}: {x_['satz']}", W - 62, self.f_tiny, 2))
                    self.trk_hits.append((10, y, W - 10, y + ph, "pr_programm", k))
                    y += ph + 5
                # Kettenglieder: zwei Spalten
                glieder = d.get("glieder", [])[:8]
                zeilen = max(1, (len(glieder) + 1) // 2)
                fuss = 22
                rh = max(40, (H - fuss - y) / zeilen)
                gw = (W - 20) / 2
                for k, x_ in enumerate(glieder):
                    x0, y0 = 10 + (k % 2) * gw, y + (k // 2) * rh
                    x1, y1 = x0 + gw - 6, y0 + rh - 5
                    fa = PROBE_FARBE.get(x_["stufe"], P["tx2"])
                    self.rrect(x0, y0, x1, y1, 10, fill=PROBE_GRUND.get(x_["stufe"], P["card"]), outline=fa, width=2)
                    cv.create_text(x0 + 16, (y0 + y1) / 2, text=x_["zeichen"], font=self.f_small, fill=fa)
                    cv.create_text(x0 + 32, y0 + 4, anchor="nw", font=self.f_tiny, fill=P["gold"],
                                   text=self._clip_text(x_["titel"], x1 - x0 - 40, self.f_tiny))
                    nz = max(1, int((y1 - y0 - 8 - self._zeilenhoehe(self.f_tiny)) // self._zeilenhoehe(self.f_tiny)))
                    cv.create_text(x0 + 32, y0 + 4 + self._zeilenhoehe(self.f_tiny), anchor="nw", font=self.f_tiny,
                                   fill=P["champ"], text=self._passend(x_["satz"], x1 - x0 - 40, self.f_tiny, min(3, nz)))
                    self.trk_hits.append((x0, y0, x1, y1, "pr_glied", k))
                cv.create_text(W / 2, H - 4, anchor="s", font=self.f_tiny, fill=P["tx2"],
                               text=self._clip_text(f"Bericht {nr + 1}/{max(1, len(liste))} · ganz lesen/aufs Handy: Zentrale → "
                                                    "MIDI-Weg → Probe · senden: „Alle Meldungen senden“", W - 20, self.f_tiny))
        self._dyn_vergessen()
        self._fokus_zeichnen()

    def probe_blaettern(self, richtung):
        liste = getattr(self, "_probe_liste", []) or []
        neu = max(0, min(len(liste) - 1, getattr(self, "_probe_nr", 0) + richtung))
        if neu == getattr(self, "_probe_nr", 0):
            return self._flash("kein älterer Bericht" if richtung > 0 else "das ist der neueste Bericht")
        self._probe_nr = neu
        self._probe_laedt = False
        self._probe_holen()

    def probe_press(self, ev):
        h = None
        for x in reversed(getattr(self, "trk_hits", [])):
            if x[0] <= ev.x <= x[2] and x[1] <= ev.y <= x[3]:
                h = x
                break
        if not h:
            return
        art, extra = h[4], h[5]
        if art == "pr_zurueck":
            return self.probe_zurueck()
        if art == "pr_schalter":
            return self.probe_umschalten()
        if art == "pr_aelter":
            return self.probe_blaettern(1)
        if art == "pr_neuer":
            return self.probe_blaettern(-1)
        if art in ("pr_glied", "pr_programm"):
            d = getattr(self, "_probe_daten", None) or {}
            try:
                x_ = d["glieder" if art == "pr_glied" else "programme"][extra]
            except (KeyError, IndexError, TypeError):
                return
            self._flash(f"{x_['titel']}: {x_['satz']}" + (f" → {x_['was_tun']}" if x_.get("was_tun") else ""))

    def probe_taste(self, role, t):
        """PLAY = Probe an/aus · F1 älterer · F2 neuerer Bericht. → True, wenn verbraucht."""
        if role not in ("PLAY", "F1", "F2"):
            return False
        if t not in ("S", "B"):
            return True
        if role == "PLAY":
            self.probe_umschalten()
        else:
            self.probe_blaettern(1 if role == "F1" else -1)
        return True

    def probe_zurueck(self):
        self.mode = "mix"
        self.sig = None
