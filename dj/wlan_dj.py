# -*- coding: utf-8 -*-
"""DJ-Pult – 📶 WLAN im ☰-Menü (dj-menue.py): ☰ → SYSTEM → 📶 WLAN.

Dünne Oberfläche über dj/wlan.py (Verwalter: alle nmcli-Arbeit in einem Hintergrund-Faden) und dj/bildtastatur.py
(QWERTZ-Bildschirm-Tastatur). Das Menü ist ein eigenes Fenster über Mixxx – Mixxx spielt dabei ungestört weiter.
  Seite "wlan"    Stand (Netz, Signal, IP groß), ↻ Suchen, Netze in der Nähe; Regler/Pfeile wählen, SEL tippt
  Seite "wlanpw"  Tastatur: Touch; Regler/Pfeile wählen die Taste, SEL oder Regler drücken tippt; BACK = Liste
Menue erbt WlanSeite; alles läuft im Tk-Faden und wartet nie.
"""
import os
import sys
import time

import bildtastatur
import wlan

ZEILEN = 5
TAKT_MS = 300
FARBEN = {"bg": "#0b0908", "karte": "#1f1915", "karte2": "#2a2014", "linie": "#5a4524", "gold": "#e8b04a", "gold2": "#ffd98a",
          "champ": "#f3e9d8", "tx2": "#a69a8a", "rot": "#e0445e", "gruen": "#34c78a", "orange": "#ff9000"}
DAUERTEST = os.environ.get("ZS_DT_MARKE", "/run/zynsimple-dauertest.laeuft")


def dauertest_laeuft():
    try:
        return time.time() - os.path.getmtime(DAUERTEST) < 90
    except OSError:
        return False


class WlanSeite:
    WLAN_SEITEN = ("wlan", "wlanpw")

    def wlan_v(self):
        v = getattr(self, "_wlan_verwalter", None)
        if v is None:
            v = self._wlan_verwalter = wlan.Verwalter(protokoll=lambda t: print("DJ-Menü:", t, file=sys.stderr))
        return v

    def wlan_kurz(self):
        v = self.wlan_v()
        v.auffrischen()
        return v.kurz()

    def wlan_beschaeftigt(self):
        """Solange verbunden wird, schließt sich das Menü nicht von selbst."""
        v = getattr(self, "_wlan_verwalter", None)
        return v is not None and self.seite in self.WLAN_SEITEN and (v.arbeit == "verbindet" or v.vorgemerkt())

    # ---- öffnen, Takt ----
    def wlan_oeffnen(self, suchen=True):
        if dauertest_laeuft():                       # Dauertest: keine Netz-Einstellungen
            return
        v = self.wlan_v()
        if suchen:
            v.suchen_wenn_getrennt()                  # verbunden: keine Suche von selbst, nur ↻ Suchen
        self.seite = "wlan"
        self.wl_seite, self.wl_nr, self.wl_tast = 0, -1, None
        self.fokus = 0
        self.zeichnen()
        if not getattr(self, "_wl_takt", False):
            self._wl_takt = True
            self.root.after(TAKT_MS, self.wlan_takt)

    def wlan_takt(self):
        if self.seite not in self.WLAN_SEITEN:
            self._wl_takt = False
            return
        v = self.wlan_v()
        if self.seite == "wlanpw" and self.wl_tast is not None:
            erg = self.wl_tast.nachsehen()
            if erg == "ok":
                self.wl_tast = None
                self.seite, self.fokus = "wlan", 0
                self.zeichnen()
            elif erg == "fehler":
                self.zeichnen()
        elif self.seite == "wlan":
            v.auffrischen()
            if v.lan_schluessel() != getattr(self, "wl_lan", None):      # Kabel gesteckt/gezogen (nur /sys, wartet nie)
                self.zeichnen()
        if v.nr != getattr(self, "wl_nr", -1):
            self.zeichnen()
        self.root.after(TAKT_MS, self.wlan_takt)

    # ---- Liste ----
    def zeichnen_wlan(self):
        cv, W, H = self.cv, self.W, self.H
        v = self.wlan_v()
        self.wl_nr = v.nr
        st = v.stand
        f = FARBEN
        cv.create_text(18, 26, anchor="w", text="📶 WLAN", font=("DejaVu Sans", 18, "bold"), fill=f["gold"])
        cv.create_text(150, 17, anchor="w", text="Mixxx spielt weiter", font=("DejaVu Sans", 9), fill=f["tx2"])
        self.wl_lan = v.lan_schluessel()
        ls = v.lan()
        cv.create_text(150, 36, anchor="w", text=v.lan_zeile(), font=("DejaVu Sans", 9, "bold"), width=W - 340,
                       fill=f["gruen"] if ls.get("verbunden") else (f["gold"] if ls.get("kabel") else f["tx2"]))
        self.kachel(W - 170, 8, W - 12, 46, "wlan-zurueck", "← Zurück", None, f["gold"])
        w, k = st.get("wlan"), st.get("kabel")
        if st.get("da") is None:
            zeile, farbe = "schaut, wie der Zynthian verbunden ist …", f["tx2"]
        elif st.get("da") is False:
            zeile, farbe = st.get("grund") or wlan.GRUENDE["fehlt"], f["rot"]
        elif w and w.get("hotspot"):
            zeile, farbe = f"Eigener Hotspot „{w['ssid']}“", f["gruen"]
        elif w:
            zeile, farbe = f"Verbunden mit „{w['ssid']}“ · Signal {w.get('signal', 0)} %", f["gruen"]
        elif k:
            zeile, farbe = "Verbunden über Kabel", f["gruen"]
        else:
            zeile, farbe = "Nicht verbunden", f["rot"]
        y0, y1 = 54, 128
        self.rrect(12, y0, W - 182, y1, 12, fill=f["karte"], outline=f["linie"], width=1)
        cv.create_text(26, y0 + 18, anchor="w", text=zeile, font=("DejaVu Sans", 11, "bold"), fill=farbe, width=W - 220)
        ip = st.get("ip") or ""
        lan_ip = ip and ip == (st.get("lan") or {}).get("ip")
        cv.create_text(26, y0 + 50, anchor="w", text=(f"IP  {ip}" + ("  (LAN)" if lan_ip else "")) if ip else "IP: noch keine",
                       font=("DejaVu Sans", 18 if ip else 11, "bold"), fill=f["gold2"] if ip else f["tx2"])
        if ip:
            cv.create_text(W - 196, y0 + 52, anchor="e", text="Zentrale am PC :8091", font=("DejaVu Sans", 8), fill=f["tx2"])
        self.kachel(W - 172, y0, W - 12, y1, "wlan-suchen", "sucht …" if v.arbeit == "sucht" else "↻ Suchen", None, f["gold"])
        y = y1 + 6
        e = v.ergebnis_frisch()
        if v.arbeit == "verbindet" or v.vorgemerkt():
            cv.create_text(18, y + 12, anchor="w", text=f"verbindet mit „{v.ziel or '…'}“ … Mixxx spielt weiter",
                           font=("DejaVu Sans", 11, "bold"), fill=f["gold"])
            y += 28
        elif e:
            if e.get("grund") == "passwort":
                self.kachel(12, y, W - 12, y + 30, "wlan-pw:" + e.get("ssid", ""), e["text"] + " – antippen: neues Passwort", None, f["rot"])
            else:
                cv.create_text(18, y + 12, anchor="w", text=e["text"], font=("DejaVu Sans", 11, "bold"),
                               fill=f["gruen"] if e.get("ok") else f["rot"], width=W - 36)
            y += 36
        cv.create_text(16, y + 9, anchor="w", text="NETZE IN DER NÄHE · antippen = verbinden", font=("DejaVu Sans", 8, "bold"), fill=f["tx2"])
        y += 20
        netze = list(v.naehe)
        if v.such_fehler:
            cv.create_text(18, y + 16, anchor="w", text=v.such_fehler, font=("DejaVu Sans", 11), fill=f["rot"], width=W - 36)
        elif not netze:
            cv.create_text(18, y + 16, anchor="w", text="sucht …" if v.arbeit == "sucht" else "noch nichts gefunden – ↻ Suchen",
                           font=("DejaVu Sans", 11), fill=f["tx2"])
        seiten = max(1, -(-len(netze) // ZEILEN))
        self.wl_seite = max(0, min(getattr(self, "wl_seite", 0), seiten - 1))
        rh = max(34, min(52, (H - y - 22) / ZEILEN))
        rechts = W - (74 if seiten > 1 else 12)
        for j, n in enumerate(netze[self.wl_seite * ZEILEN:(self.wl_seite + 1) * ZEILEN]):
            i = self.wl_seite * ZEILEN + j
            yy0, yy1 = y + j * rh, y + (j + 1) * rh - 4
            art = wlan.tipp_art(n)
            farbe = f["gruen"] if art == "verbunden" else (f["gold2"] if n.get("bekannt") else (f["tx2"] if art == "geht-nicht" else f["champ"]))
            self.rrect(12, yy0, rechts, yy1, 10, fill=f["karte2"], outline=f["linie"], width=1)
            for b in range(4):
                hb = (yy1 - yy0 - 14) * (b + 1) / 4
                an = n.get("staerke", 0) >= 20 + b * 22
                cv.create_rectangle(24 + b * 7, yy1 - 7 - hb, 29 + b * 7, yy1 - 7, fill=farbe if an else f["linie"], outline="")
            cv.create_text(62, (yy0 + yy1) / 2, anchor="w", text=n["ssid"], font=("DejaVu Sans", 13, "bold"), fill=farbe,
                           width=W * 0.5)
            cv.create_text(rechts - 14, (yy0 + yy1) / 2, anchor="e", text=f"{n.get('staerke', 0)} %   {wlan.netz_wert(n)}",
                           font=("DejaVu Sans", 10), fill=farbe if art == "verbunden" else f["tx2"])
            self.hits.append((12, yy0, rechts, yy1, f"wn:{i}"))
        if seiten > 1:
            self.kachel(W - 66, y, W - 12, y + 2 * rh - 4, "wlan-seite:-1", "▲", None, f["gold"] if self.wl_seite > 0 else None)
            self.kachel(W - 66, y + 3 * rh, W - 12, y + 5 * rh - 4, "wlan-seite:1", "▼", None,
                        f["gold"] if self.wl_seite < seiten - 1 else None)

    # ---- Tastatur ----
    def wlan_pw_oeffnen(self, n):
        if dauertest_laeuft():
            return
        self.wl_tast = bildtastatur.Tastatur(n["ssid"], n.get("sicherheit", ""), self.wlan_v())
        self.seite = "wlanpw"
        self.zeichnen()

    def zeichnen_wlanpw(self):
        t = getattr(self, "wl_tast", None)
        if t is None:
            self.seite = "wlan"
            return self.zeichnen_wlan()
        self.wl_nr = self.wlan_v().nr
        for x0, y0, x1, y1, k in t.zeichnen(self.cv, self.rrect, self.W, self.H, FARBEN, "DejaVu Sans"):
            self.hits.append((x0, y0, x1, y1, "wt:" + k))

    def wlan_pw_ergebnis(self, erg):
        if erg == "zurueck":
            self.wl_tast = None
            self.seite, self.fokus = "wlan", 0
        self.zeichnen()

    def wlan_pw_taste(self, ev):
        """Tasten/Regler aus dem DJ-Helfer auf der Tastatur-Seite."""
        t = self.wl_tast
        if t is None:
            return
        if ev.startswith("DREH:"):
            try:
                t.fokus_linear(int(ev[5:]))
            except ValueError:
                return
        elif ev in ("UP", "DOWN", "LEFT", "RIGHT"):
            t.fokus_richtung(ev)
        elif ev == "SEL":
            return self.wlan_pw_ergebnis(t.fokus_tippen())
        elif ev == "BACK":
            return self.wlan_pw_ergebnis(t.tippen("zurueck"))
        else:
            return
        self.zeichnen()

    # ---- antippen ----
    def wlan_ausloesen(self, key):
        """→ True, wenn key zur WLAN-Seite gehört (und erledigt ist)."""
        v = self.wlan_v()
        if key == "wlan":
            self.wlan_oeffnen()
        elif key == "wlan-zurueck":
            self.zurueck()
        elif key == "wlan-suchen":
            v.suchen()
            self.zeichnen()
        elif key.startswith("wlan-seite:"):
            self.wl_seite = getattr(self, "wl_seite", 0) + int(key.split(":")[1])
            self.zeichnen()
        elif key.startswith("wlan-pw:"):
            ssid = key[8:]
            self.wlan_pw_oeffnen(next((n for n in v.naehe if n["ssid"] == ssid), {"ssid": ssid}))
        elif key.startswith("wn:"):
            netze = list(v.naehe)
            i = int(key[3:])
            if not 0 <= i < len(netze):
                return True
            n = netze[i]
            art = wlan.tipp_art(n)
            if art == "direkt" and not dauertest_laeuft():
                v.verbinden(n["ssid"], None, n.get("sicherheit", ""))
            elif art == "passwort":
                return self.wlan_pw_oeffnen(n) or True
            elif art == "geht-nicht":
                v.ergebnis = {"ok": False, "grund": n["art"], "text": f"„{n['ssid']}“: " + wlan.GRUENDE[n["art"]], "ssid": n["ssid"],
                              "zeit": time.monotonic()}
                v.nr += 1
            self.zeichnen()
        elif key.startswith("wt:"):
            t = self.wl_tast
            if t is not None:
                ids = [k for _, k in t.tasten()]
                if key[3:] in ids:
                    t.fokus = ids.index(key[3:])
                self.wlan_pw_ergebnis(t.tippen(key[3:]))
        else:
            return False
        return True
