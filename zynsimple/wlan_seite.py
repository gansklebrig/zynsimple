# -*- coding: utf-8 -*-
"""
ZynSimple – 📶 WLAN am Gerät (Einstellungen → System → 📶 WLAN)

Zwei Ansichten, beide über dem laufenden Ton (Mischpult und Effekte spielen ungestört weiter):
  "wlan"    Stand (Netz, Signal, IP groß), ↻ Suchen, Netze in der Nähe – antippen: gespeichert/offen = verbinden,
            geschützt = Passwort. Bedienung wie jede Einstellungs-Seite: Regler/Pfeile wählen, SEL tippt, BACK zurück.
  "wlanpw"  Bildschirm-Tastatur (QWERTZ, dj/bildtastatur.py): Touch; Regler/Pfeile wählen die Taste, SEL oder Regler
            drücken tippt sie, BACK = zurück zur Liste.
Alle nmcli-Arbeit macht der Verwalter aus dj/wlan.py in einem Hintergrund-Faden (Zeitgrenzen, Rückfall aufs alte
Netz) – hier wird nur gezeichnet und angestoßen. Das Passwort steht nie im Protokoll.

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt WlanBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren.
"""

import logging

from .zeichen import P

log = logging.getLogger("zynsimple")

WLAN_FARBEN = {"bg": P["bg"], "karte": P["card"], "karte2": P["card2"], "linie": P["line"], "gold": P["gold"],
               "gold2": P["gold2"], "champ": P["champ"], "tx2": P["tx2"], "rot": P["rose"], "gruen": P["emerald"],
               "orange": "#ff9000"}
WLAN_ZEILEN = 5                    # Netze je Seite


class WlanBaustein:
    """📶 WLAN: Liste der Netze und Passwort-Tastatur."""

    # ------------------------------------------------------------------
    # Verwalter (einer für die ganze Oberfläche)
    # ------------------------------------------------------------------
    def _wlan_v(self):
        v = getattr(self, "_wlan_verwalter", None)
        if v is None:
            from . import dj
            v = self._wlan_verwalter = dj.wlan_modul().Verwalter(protokoll=lambda t: log.info("ZynSimple: " + t))
        return v

    def _wlan_kurz(self):
        """Wert der Zeile in den Einstellungen: Netz · Signal · IP (frischt im Hintergrund auf, wartet nie)."""
        try:
            v = self._wlan_v()
            v.auffrischen()
            return v.kurz()
        except Exception as e:
            return f"nicht verfügbar ({e})"

    def _wlan_nr(self):
        v = getattr(self, "_wlan_verwalter", None)
        return v.nr if v is not None else 0

    # ------------------------------------------------------------------
    # Liste
    # ------------------------------------------------------------------
    def open_wlan(self, suchen=True):
        from . import dauertest
        if dauertest.gesperrt("WLAN"):
            return
        v = self._wlan_v()
        if suchen:
            v.suchen_wenn_getrennt()                  # verbunden: keine Suche von selbst, nur ↻ Suchen
        self.wl = {"seite": 0, "nr": -1, "tast": None}
        self.mode = "wlan"
        self.fokus_i = 0
        self.draw_wlan()

    def tick_wlan(self):
        v = self._wlan_v()
        wl = getattr(self, "wl", None) or {}
        if self.mode == "wlan":
            v.auffrischen()
        else:
            t = wl.get("tast")
            erg = t.nachsehen() if t is not None else ""
            if erg == "ok":
                e = v.ergebnis or {}
                self._flash(f"📶 {e.get('text', 'verbunden')}")
                wl["tast"] = None
                self.mode = "wlan"
                self.fokus_i = 0
                return self.draw_wlan()
            if erg == "fehler":
                return self.draw_wlanpw()
        if self.mode == "wlan" and v.lan_schluessel() != wl.get("lan"):     # Kabel gesteckt/gezogen (nur /sys, wartet nie)
            return self.draw_wlan()
        if self.mode == "wlan" and self._wlan_ap_sig() != wl.get("ap_sig"):     # 📡 Wache meldete etwas Neues
            return self.draw_wlan()
        if v.nr != wl.get("nr"):
            self.draw_wlan() if self.mode == "wlan" else self.draw_wlanpw()

    def draw_wlan(self):
        """Flüssig (glatt.Zeichnung): ein Tipp ändert nur, was sich ändert – die QR-Codes bleiben einfach stehen."""
        from . import glatt
        self.trk_hits = []
        with glatt.Zeichnung(self, "wlan"):
            self._wlan_inhalt()

    def _wlan_ap(self):
        """📡 eigenes WLAN: Einstellung (Datei) und was die Wache zuletzt meldete – nur kleine Dateien, kein nmcli."""
        try:
            from . import dj
            m = dj.wlan_ap_modul()
            return m, m.lesen(), m.stand_lesen()
        except Exception as e:
            log.debug(f"Eigenes WLAN: {e}")
            return None, {}, {}

    def _wlan_qr(self, x0, y0, groesse, text, titel):
        """QR-Code als wenige Rechtecke (je dunkles Stück einer Zeile eins) auf hellem Grund, Titel darunter."""
        cv = self.canvas
        from .qr import qr_matrix, qr_streifen
        try:
            m = qr_matrix(text)
        except ValueError:
            return
        n = len(m) + 4                                       # Ruhezone 2 Module je Seite
        s = max(2, int(groesse // n))
        b = s * n
        xa, ya = x0 + (groesse - b) / 2, y0
        cv.create_rectangle(xa, ya, xa + b, ya + b, fill=P["champ"], outline="")
        for zeile, von, bis in qr_streifen(m):
            cv.create_rectangle(xa + (von + 2) * s, ya + (zeile + 2) * s, xa + (bis + 2) * s, ya + (zeile + 3) * s,
                                fill=P["bg"], outline="")
        cv.create_text(x0 + groesse / 2, ya + b + 9, text=titel, font=self.f_tiny, fill=P["tx2"])

    def _wlan_inhalt(self):
        cv = self.canvas
        W, H = self._geom()
        v = self._wlan_v()
        wl = self.wl
        wl["nr"] = v.nr
        st = v.stand
        apm, ape, aps = self._wlan_ap()
        wl["ap_sig"] = self._wlan_ap_sig()
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        cv.create_text(16, 24, anchor="w", text="📶 WLAN", font=self.f_big, fill=P["gold"])
        self._tbtn(W - 150, 6, W - 8, 44, "← Zurück", "w_zurueck", font=self.f_small)
        # LAN (Kabel) oben daneben: verbunden · IP … oder kein Kabel – liest nur /sys
        wl["lan"] = v.lan_schluessel()
        ls = v.lan()
        cv.create_text(150, 24, anchor="w", text=self._clip_text(v.lan_zeile(), W - 320, self.f_small), font=self.f_small,
                       fill=P["emerald"] if ls.get("verbunden") else (P["gold"] if ls.get("kabel") else P["tx2"]))
        # Stand: Netz + Signal, alle Adressen, Adresse für Handy-Seite und Zentrale
        w, k = st.get("wlan"), st.get("kabel")
        ap_an = bool(aps.get("aktiv"))
        if st.get("da") is None:
            zeile, farbe = "schaut, wie der Zynthian verbunden ist …", P["tx2"]
        elif st.get("da") is False:
            zeile, farbe = st.get("grund") or "WLAN-Verwaltung fehlt", P["rose"]
        elif ap_an and (not w or w.get("hotspot")):
            zeile, farbe = f"📡 Eigenes WLAN „{ape.get('ssid', 'Zynthian')}“ ist an", P["emerald"]
        elif w and w.get("hotspot"):
            zeile, farbe = f"Eigener Hotspot „{w['ssid']}“ – das Handy kann sich damit verbinden", P["emerald"]
        elif w:
            zeile, farbe = f"Verbunden mit „{w['ssid']}“ · Signal {w.get('signal', 0)} %", P["emerald"]
        elif k:
            zeile, farbe = "Verbunden über Kabel", P["emerald"]
        else:
            zeile, farbe = "Nicht verbunden", P["rose"]
        ips = []
        for ip, wo in (((apm.ADRESSE if apm and ap_an else ""), "eigenes WLAN"), ((k or {}).get("ip") or ls.get("ip") or "", "LAN"),
                       ((w or {}).get("ip") or "", "WLAN"), (st.get("ip") or "", "")):
            if ip and ip not in [i for i, _ in ips]:
                ips.append((ip, wo))
        beste = ips[0][0] if ips else ""
        qr_b = min(122, max(96, (W - 30) // 6))
        rx = W - 2 * qr_b - 24                                # rechts davon: zwei QR-Codes
        y0, y1 = 50, 50 + qr_b + 18
        self.rrect(10, y0, rx, y1, 12, fill=P["card"], outline=P["line"])
        tb = rx - 34
        cv.create_text(24, y0 + 16, anchor="w", text=self._clip_text(zeile, tb, self.f_small), font=self.f_small, fill=farbe)
        cv.create_text(24, y0 + 46, anchor="w", text=f"IP  {beste}" if beste else "IP: noch keine",
                       font=self.f_big if beste else self.f_small, fill=P["gold2"] if beste else P["tx2"])
        if beste:
            cv.create_text(24, y0 + 78, anchor="w", text=self._clip_text(f"Zentrale  http://{beste}:8091", tb, self.f_small),
                           font=self.f_small, fill=P["champ"])
            cv.create_text(24, y0 + 100, anchor="w", text=self._clip_text(f"Handy-Seite  http://{beste}:8090", tb, self.f_small),
                           font=self.f_small, fill=P["champ"])
        if len(ips) > 1:
            cv.create_text(24, y0 + 120, anchor="w", font=self.f_tiny, fill=P["tx2"],
                           text=self._clip_text("auch: " + " · ".join(f"{i} ({wo})" if wo else i for i, wo in ips[1:]), tb, self.f_tiny))
        if apm:
            self._wlan_qr(rx + 8, y0, qr_b, apm.wlan_qr_text(ape), "① ins WLAN „%s“" % ape.get("ssid", "Zynthian"))
        if beste:
            self._wlan_qr(rx + 16 + qr_b, y0, qr_b, f"http://{beste}:8091/", "② Zentrale öffnen")
        # 📡 Eigenes WLAN: Schalter (antippen = nächste Stellung), Name, Passwort, was gerade läuft und warum
        y = y1 + 8
        if apm:
            # Selbstdiagnose der Wache (11.70): an? wie viele Geräte? kommt das Handy bei der Zentrale an? – und was zu tun ist
            try:
                diag = apm.diagnose(aps) if aps and hasattr(apm, "diagnose") else {}
            except Exception:
                diag = {}
            rat = diag.get("rat_kurz", "") if ap_an else ""
            ya1 = y + (68 if rat else 50)
            self.rrect(10, y, W - 10, ya1, 12, fill=P["card"], outline=P["gold_dim"] if ap_an else P["line"])
            cv.create_text(24, y + 14, anchor="w", font=self.f_small, fill=P["gold2"],
                           text=self._clip_text(f"📡 Eigenes WLAN „{ape.get('ssid', '')}“ · Passwort {ape.get('passwort', '')}",
                                                W - 300, self.f_small))
            warum = aps.get("grund") or aps.get("text") or "Wache startet …"
            if aps.get("fehler"):
                warum += " · " + aps["fehler"]
            if ap_an and diag.get("kurz"):
                warum = diag["kurz"]
            cv.create_text(24, y + 36, anchor="w", font=self.f_tiny,
                           fill=P["rose"] if ap_an and diag.get("ok") is False else (P["emerald"] if ap_an else P["tx2"]),
                           text=self._clip_text(("● an · " if ap_an else "") + warum, W - 300, self.f_tiny))
            if rat:
                cv.create_text(24, y + 54, anchor="w", font=self.f_tiny, fill=P["gold2"],
                               text=self._clip_text(rat, W - 300, self.f_tiny))
            self._tbtn(W - 270, y + 6, W - 18, y + 44, "Schalter: " + apm.MODUS_TEXT.get(ape.get("modus"), "?") + " ▸", "w_ap",
                       fill=P["card2"], fg=P["gold"], outline=P["gold_dim"], font=self.f_small)
            y = ya1 + 6
        # Ergebnis des letzten Verbindens
        e = v.ergebnis_frisch()
        if v.arbeit == "verbindet" or v.vorgemerkt():
            cv.create_text(16, y + 12, anchor="w", text=f"verbindet mit „{v.ziel or '…'}“ … der Ton läuft weiter",
                           font=self.f_small, fill=P["gold"])
            y += 26
        elif e:
            neu_pw = e.get("grund") == "passwort"
            text = e["text"] + (" – antippen: neues Passwort" if neu_pw else "")
            if neu_pw:
                self._tbtn(10, y, W - 10, y + 30, text, "w_pw", e.get("ssid"), fill=P["card"], fg=P["rose"], font=self.f_tiny)
            else:
                cv.create_text(16, y + 12, anchor="w", text=self._clip_text(text, W - 30, self.f_small), font=self.f_small,
                               fill=P["emerald"] if e.get("ok") else P["rose"])
            y += 34
        # Netze in der Nähe
        cv.create_text(16, y + 14, anchor="w", text="NETZE IN DER NÄHE · antippen = verbinden", font=self.f_tiny, fill=P["tx2"])
        such = "sucht …" if v.arbeit == "sucht" else "↻ Suchen"
        self._tbtn(W - 150, y, W - 10, y + 28, such, "w_suchen", fill=P["card2"], fg=P["gold"], outline=P["gold_dim"], font=self.f_small)
        y += 32
        netze = list(v.naehe)
        if v.such_fehler:
            cv.create_text(16, y + 16, anchor="w", text=self._clip_text(v.such_fehler, W - 30, self.f_small), font=self.f_small, fill=P["rose"])
        elif not netze:
            cv.create_text(16, y + 16, anchor="w", text="sucht …" if v.arbeit == "sucht" else "noch nichts gefunden – ↻ Suchen",
                           font=self.f_small, fill=P["tx2"])
        zeilen = max(1, min(WLAN_ZEILEN, int((H - y - 4) // 36)))
        wl["zeilen"] = zeilen
        seiten = max(1, -(-len(netze) // zeilen))
        wl["seite"] = max(0, min(wl.get("seite", 0), seiten - 1))
        rh = max(32, min(52, (H - y - 4) / zeilen))
        from . import dj
        wm = dj.wlan_modul()
        for j, n in enumerate(netze[wl["seite"] * zeilen:(wl["seite"] + 1) * zeilen]):
            i = wl["seite"] * zeilen + j
            yy0, yy1 = y + j * rh, y + (j + 1) * rh - 4
            art = wm.tipp_art(n)
            f = P["emerald"] if art == "verbunden" else (P["gold2"] if n.get("bekannt") else (P["tx2"] if art == "geht-nicht" else P["champ"]))
            self.rrect(10, yy0, W - (70 if seiten > 1 else 10), yy1, 10, fill=P["card2"], outline=P["line"])
            for b in range(4):                                   # Signal: vier Balken
                hb = (yy1 - yy0 - 14) * (b + 1) / 4
                an = n.get("staerke", 0) >= 20 + b * 22
                cv.create_rectangle(22 + b * 7, yy1 - 7 - hb, 27 + b * 7, yy1 - 7, fill=f if an else P["line"], outline="")
            cv.create_text(60, (yy0 + yy1) / 2, anchor="w", text=self._clip_text(n["ssid"], W * 0.45, self.f_mid), font=self.f_mid, fill=f)
            rx2 = W - (84 if seiten > 1 else 24)
            cv.create_text(rx2, (yy0 + yy1) / 2, anchor="e", text=f"{n.get('staerke', 0)} %   {wm.netz_wert(n)}", font=self.f_small,
                           fill=f if art == "verbunden" else P["tx2"])
            self.trk_hits.append((10, yy0, W - (70 if seiten > 1 else 10), yy1, "w_netz", i))
        if seiten > 1:
            hh = zeilen * rh
            self._tbtn(W - 64, y, W - 10, y + hh / 2 - 4, "▲", "w_seite", -1, font=self.f_mid, on=wl["seite"] > 0)
            self._tbtn(W - 64, y + hh / 2 + 14, W - 10, y + hh - 4, "▼", "w_seite", 1, font=self.f_mid, on=wl["seite"] < seiten - 1)
            cv.create_text(W - 37, y + hh / 2 + 5, text=f"{wl['seite'] + 1}/{seiten}", font=self.f_tiny, fill=P["tx2"])

    def _wlan_blaettern(self, schritt):
        v = self._wlan_v()
        seiten = max(1, -(-len(v.naehe) // max(1, self.wl.get("zeilen", WLAN_ZEILEN))))
        alt = self.wl.get("seite", 0)
        self.wl["seite"] = max(0, min(seiten - 1, alt + schritt))
        if self.wl["seite"] != alt:
            self.draw_wlan()
            return True
        return False

    def _wlan_hit(self, ev):
        for h in reversed(getattr(self, "trk_hits", [])):
            if h[0] <= ev.x <= h[2] and h[1] <= ev.y <= h[3]:
                return h
        return None

    def wlan_press(self, ev):
        h = self._wlan_hit(ev)
        if not h:
            return
        art, extra = h[4], h[5]
        v = self._wlan_v()
        if art == "w_zurueck":
            return self.wlan_zurueck()
        if art == "w_suchen":
            if not v.suchen():
                self._flash("Moment – es läuft noch etwas")
        elif art == "w_seite":
            self._wlan_blaettern(extra)
            return
        elif art == "w_ap":
            from . import dauertest
            if dauertest.gesperrt("Eigenes WLAN"):
                return
            m, e, _ = self._wlan_ap()
            if m is None:
                return
            neu = m.modus_weiter(e.get("modus"))
            import threading
            threading.Thread(target=self._wlan_ap_setzen, args=(m, neu), daemon=True, name="zs-eigenes-wlan").start()
            self._flash(f"📡 Eigenes WLAN: {m.MODUS_TEXT[neu]} – der Ton läuft weiter")
        elif art == "w_pw":
            n = next((x for x in v.naehe if x["ssid"] == extra), {"ssid": extra, "sicherheit": ""})
            return self.open_wlanpw(n)
        elif art == "w_netz":
            netze = list(v.naehe)
            if not 0 <= extra < len(netze):
                return
            n = netze[extra]
            from . import dj
            wm = dj.wlan_modul()
            a = wm.tipp_art(n)
            if a == "verbunden":
                self._flash(f"📶 Schon verbunden · IP {v.ip() or '–'}")
            elif a == "geht-nicht":
                self._flash(wm.GRUENDE[n["art"]])
            elif a == "direkt":
                from . import dauertest
                if dauertest.gesperrt("WLAN verbinden"):
                    return
                v.verbinden(n["ssid"], None, n.get("sicherheit", ""))
                self._flash(f"📶 verbindet mit „{n['ssid']}“ … der Ton läuft weiter")
            else:
                return self.open_wlanpw(n)
        self.draw_wlan()

    def _wlan_ap_setzen(self, m, modus):
        """Im Hintergrund-Faden: Schalter speichern (kleine Datei); die Wache im Dienst der Zentrale schaltet."""
        try:
            m.modus_setzen(modus)
        except Exception as e:
            log.warning(f"ZynSimple: Eigenes WLAN – {e}")

    def _wlan_ap_sig(self):
        """Ändert sich, wenn der Schalter umgestellt wurde oder die Wache etwas meldet (nur zwei Dateizeiten)."""
        import os
        try:
            from . import dj
            m = dj.wlan_ap_modul()
        except Exception:
            return None
        sig = []
        for pfad in (m.DATEI, m.STAND):
            try:
                sig.append(os.path.getmtime(pfad))
            except OSError:
                sig.append(None)
        return tuple(sig)

    def wlan_zurueck(self):
        """BACK in der Liste: zurück in die Einstellungen (Reiter System)."""
        self.wl = {}
        self.set_page = "system"
        self.open_settings()

    # ------------------------------------------------------------------
    # Passwort: Bildschirm-Tastatur
    # ------------------------------------------------------------------
    def open_wlanpw(self, n):
        from . import dauertest, dj
        if dauertest.gesperrt("WLAN-Passwort"):
            return
        bt = dj.bildtastatur_modul()
        if not getattr(self, "wl", None):
            self.wl = {"seite": 0, "nr": -1}
        self.wl["tast"] = bt.Tastatur(n["ssid"], n.get("sicherheit", ""), self._wlan_v())
        self.mode = "wlanpw"
        self.draw_wlanpw()

    def draw_wlanpw(self):
        t = self.wl.get("tast")
        if t is None:
            return self.open_wlan(suchen=False)
        cv = self.canvas
        cv.delete("all")
        W, H = self._geom()
        self.wl["nr"] = self._wlan_v().nr
        hits = t.zeichnen(cv, self.rrect, W, H, WLAN_FARBEN, self.f_small[0])
        self.trk_hits = [(x0, y0, x1, y1, "w_taste", k) for x0, y0, x1, y1, k in hits]

    def _wlanpw_ergebnis(self, erg):
        if erg == "zurueck":
            self.wl["tast"] = None
            self.mode = "wlan"
            self.fokus_i = 0
            return self.draw_wlan()
        self.draw_wlanpw()

    def wlanpw_press(self, ev):
        h = self._wlan_hit(ev)
        t = self.wl.get("tast")
        if not h or t is None:
            return
        ids = [k for _, k in t.tasten()]
        if h[5] in ids:
            t.fokus = ids.index(h[5])
        self._wlanpw_ergebnis(t.tippen(h[5]))

    def wlanpw_taste(self, art, wert=None):
        """Tasten und Regler in der Tastatur: art = dreh (wert = Schritte) · pfeil (wert = UP/DOWN/LEFT/RIGHT) ·
        tippen (SEL, Regler drücken) · zurueck (BACK)."""
        t = self.wl.get("tast") if getattr(self, "wl", None) else None
        if t is None:
            return self.open_wlan(suchen=False)
        if art == "dreh":
            t.fokus_linear(wert)
        elif art == "pfeil":
            t.fokus_richtung(wert)
        elif art == "tippen":
            return self._wlanpw_ergebnis(t.fokus_tippen())
        elif art == "zurueck":
            return self._wlanpw_ergebnis(t.tippen("zurueck"))
        self.draw_wlanpw()

    # ------------------------------------------------------------------
    # Tastenlicht (aus paint_leds)
    # ------------------------------------------------------------------
    def _wlan_leds(self, ws, col):
        """In den WLAN-Ansichten (und 🎧 Bluetooth) leuchten nur die Tasten, die dort etwas tun."""
        for i in range(min(20, ws.num_leds)):
            ws.wsleds[i] = col(0, 0, 0)
        gold, matt = col(150, 100, 20), col(40, 26, 4)
        for k in ("UP", "DOWN", "LEFT", "RIGHT"):
            ws.wsleds[self._led(k)] = gold
        ws.wsleds[13] = col(0, 140, 40) if self.mode != "wlanpw" else col(120, 110, 90)   # SEL: antippen
        ws.wsleds[15] = col(160, 10, 10)                                                 # BACK: zurück
        ws.wsleds[self._led("STOP")] = col(90, 0, 10)                                    # Panik wirkt überall
        for n in (0, 1, 2):                                                              # MENU, MIXER, CTRL
            ws.wsleds[n] = matt
        t = (getattr(self, "wl", None) or {}).get("tast")
        if self.mode == "wlanpw" and t is not None and t.pw.wartet:
            ws.wsleds[13] = col(150, 100, 20)
