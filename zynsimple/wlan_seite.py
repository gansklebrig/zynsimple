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
        if v.nr != wl.get("nr"):
            self.draw_wlan() if self.mode == "wlan" else self.draw_wlanpw()

    def draw_wlan(self):
        cv = self.canvas
        cv.delete("all")
        self.trk_hits = []
        W, H = self._geom()
        v = self._wlan_v()
        wl = self.wl
        wl["nr"] = v.nr
        st = v.stand
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        cv.create_text(16, 24, anchor="w", text="📶 WLAN", font=self.f_big, fill=P["gold"])
        self._tbtn(W - 150, 6, W - 8, 44, "← Zurück", "w_zurueck", font=self.f_small)
        # LAN (Kabel) oben daneben: verbunden · IP … oder kein Kabel – liest nur /sys
        wl["lan"] = v.lan_schluessel()
        ls = v.lan()
        cv.create_text(150, 24, anchor="w", text=self._clip_text(v.lan_zeile(), W - 320, self.f_small), font=self.f_small,
                       fill=P["emerald"] if ls.get("verbunden") else (P["gold"] if ls.get("kabel") else P["tx2"]))
        # Stand: Netz + Signal, IP groß
        w, k = st.get("wlan"), st.get("kabel")
        if st.get("da") is None:
            zeile, farbe = "schaut, wie der Zynthian verbunden ist …", P["tx2"]
        elif st.get("da") is False:
            zeile, farbe = st.get("grund") or "WLAN-Verwaltung fehlt", P["rose"]
        elif w and w.get("hotspot"):
            zeile, farbe = f"Eigener Hotspot „{w['ssid']}“ – das Handy kann sich damit verbinden", P["emerald"]
        elif w:
            zeile, farbe = f"Verbunden mit „{w['ssid']}“ · Signal {w.get('signal', 0)} %", P["emerald"]
        elif k:
            zeile, farbe = "Verbunden über Kabel", P["emerald"]
        else:
            zeile, farbe = "Nicht verbunden", P["rose"]
        y0, y1 = 50, 128
        self.rrect(10, y0, W - 170, y1, 12, fill=P["card"], outline=P["line"])
        cv.create_text(24, y0 + 18, anchor="w", text=self._clip_text(zeile, W - 210, self.f_small), font=self.f_small, fill=farbe)
        ip = st.get("ip") or ""
        lan_ip = ip and ip == (st.get("lan") or {}).get("ip")
        cv.create_text(24, y0 + 50, anchor="w", text=(f"IP  {ip}" + ("  (LAN)" if lan_ip else "")) if ip else "IP: noch keine", font=self.f_big if ip else self.f_small,
                       fill=P["gold2"] if ip else P["tx2"])
        if ip:
            cv.create_text(W - 184, y0 + 52, anchor="e", text="Handy :8090 · PC :8091", font=self.f_tiny, fill=P["tx2"])
        such = "sucht …" if v.arbeit == "sucht" else "↻ Suchen"
        self._tbtn(W - 160, y0, W - 10, y1, such, "w_suchen", fill=P["card2"], fg=P["gold"], outline=P["gold_dim"], font=self.f_mid)
        # Ergebnis des letzten Verbindens
        y = y1 + 6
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
        cv.create_text(16, y + 10, anchor="w", text="NETZE IN DER NÄHE · antippen = verbinden", font=self.f_tiny, fill=P["tx2"])
        y += 22
        netze = list(v.naehe)
        if v.such_fehler:
            cv.create_text(16, y + 16, anchor="w", text=self._clip_text(v.such_fehler, W - 30, self.f_small), font=self.f_small, fill=P["rose"])
        elif not netze:
            cv.create_text(16, y + 16, anchor="w", text="sucht …" if v.arbeit == "sucht" else "noch nichts gefunden – ↻ Suchen",
                           font=self.f_small, fill=P["tx2"])
        seiten = max(1, -(-len(netze) // WLAN_ZEILEN))
        wl["seite"] = max(0, min(wl.get("seite", 0), seiten - 1))
        rh = max(36, min(52, (H - y - 8) / WLAN_ZEILEN))
        from . import dj
        wm = dj.wlan_modul()
        for j, n in enumerate(netze[wl["seite"] * WLAN_ZEILEN:(wl["seite"] + 1) * WLAN_ZEILEN]):
            i = wl["seite"] * WLAN_ZEILEN + j
            yy0, yy1 = y + j * rh, y + (j + 1) * rh - 4
            art = wm.tipp_art(n)
            f = P["emerald"] if art == "verbunden" else (P["gold2"] if n.get("bekannt") else (P["tx2"] if art == "geht-nicht" else P["champ"]))
            self.rrect(10, yy0, W - (70 if seiten > 1 else 10), yy1, 10, fill=P["card2"], outline=P["line"])
            for b in range(4):                                   # Signal: vier Balken
                hb = (yy1 - yy0 - 14) * (b + 1) / 4
                an = n.get("staerke", 0) >= 20 + b * 22
                cv.create_rectangle(22 + b * 7, yy1 - 7 - hb, 27 + b * 7, yy1 - 7, fill=f if an else P["line"], outline="")
            cv.create_text(60, (yy0 + yy1) / 2, anchor="w", text=self._clip_text(n["ssid"], W * 0.45, self.f_mid), font=self.f_mid, fill=f)
            rx = W - (84 if seiten > 1 else 24)
            cv.create_text(rx, (yy0 + yy1) / 2, anchor="e", text=f"{n.get('staerke', 0)} %   {wm.netz_wert(n)}", font=self.f_small,
                           fill=f if art == "verbunden" else P["tx2"])
            self.trk_hits.append((10, yy0, W - (70 if seiten > 1 else 10), yy1, "w_netz", i))
        if seiten > 1:
            self._tbtn(W - 64, y, W - 10, y + 2 * rh - 4, "▲", "w_seite", -1, font=self.f_mid, on=wl["seite"] > 0)
            self._tbtn(W - 64, y + 3 * rh, W - 10, y + 5 * rh - 4, "▼", "w_seite", 1, font=self.f_mid, on=wl["seite"] < seiten - 1)
            cv.create_text(W - 37, y + 2.5 * rh, text=f"{wl['seite'] + 1}/{seiten}", font=self.f_tiny, fill=P["tx2"])

    def _wlan_blaettern(self, schritt):
        v = self._wlan_v()
        seiten = max(1, -(-len(v.naehe) // WLAN_ZEILEN))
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
