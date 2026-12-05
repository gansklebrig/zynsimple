# -*- coding: utf-8 -*-
"""
ZynSimple – 🎧 Bluetooth am Gerät (Einstellungen → System → 🎧 Bluetooth)

Eine Ansicht „bluetooth“ über dem laufenden Ton (Mischpult und Effekte spielen ungestört weiter):
  oben der Stand (Gerät, verbunden ja/nein, Musik über Bluetooth an/aus, „noch nicht eingerichtet“),
  darunter 🔍 Geräte suchen · ▶ Musik auch über Bluetooth bzw. ■ Trennen · ⚙ Bluetooth-Ton einrichten (nur wenn nötig),
  dann die Geräteliste: antippen = verbinden; „✕ vergessen“ rechts daneben – nochmal tippen = vergessen.
Bedienung wie jede Einstellungs-Seite: Regler/Pfeile wählen, SEL tippt, BACK zurück.
Alle Arbeit macht der Verwalter aus dj/bluetooth_verwalter.py in einem Hintergrund-Faden (eigener Prozess
„bluetooth.py <befehl>“ mit Zeitgrenze) – hier wird nur gezeichnet und angestoßen.
Dauertest: die Seite öffnet nicht und ändert nichts. Auftritts-Modus: „einrichten“ startet nicht.

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt BluetoothBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren.
"""

import logging
import time

from .zeichen import P

log = logging.getLogger("zynsimple")

BT_ZEILEN = 4                      # Geräte je Seite
BT_SCHARF_S = 4.0                  # „Nochmal tippen = vergessen“ gilt so lange


class BluetoothBaustein:
    """🎧 Bluetooth: Stand, Suchen, Verbinden, Trennen, Vergessen, Einrichten."""

    # ------------------------------------------------------------------
    # Verwalter (einer für die ganze Oberfläche)
    # ------------------------------------------------------------------
    def _bt_modul(self):
        from . import dj
        return dj.bluetooth_verwalter_modul()

    def _bt_v(self):
        v = getattr(self, "_bt_verwalter", None)
        if v is None:
            v = self._bt_verwalter = self._bt_modul().Verwalter(protokoll=lambda t: log.info("ZynSimple: " + t))
        return v

    def _bt_kurz(self):
        """Wert der Zeile in den Einstellungen (fragt nur beim ersten Mal im Hintergrund nach, wartet nie)."""
        try:
            v = self._bt_v()
            if v.stand is None:
                v.auffrischen()
            return v.kurz()
        except Exception as e:
            return f"nicht verfügbar ({e})"

    def _bt_nr(self):
        v = getattr(self, "_bt_verwalter", None)
        return v.nr if v is not None else 0

    # ------------------------------------------------------------------
    # Seite
    # ------------------------------------------------------------------
    def open_bluetooth(self):
        from . import dauertest
        if dauertest.gesperrt("Bluetooth"):
            return
        v = self._bt_v()
        v.auffrischen(sofort=True)
        self.bt = {"seite": 0, "nr": -1, "scharf": {}}
        self.mode = "bluetooth"
        self.fokus_i = 0
        self.draw_bluetooth()

    def tick_bluetooth(self):
        if self.mode != "bluetooth":
            return
        v = self._bt_v()
        b = getattr(self, "bt", None) or {}
        v.auffrischen()
        jetzt = time.monotonic()
        abgelaufen = [m for m, t in b.get("scharf", {}).items() if t <= jetzt]
        for m in abgelaufen:
            b["scharf"].pop(m, None)
        if v.nr != b.get("nr") or abgelaufen or (v.ergebnis and b.get("erg_frisch") and not v.ergebnis_frisch()):
            self.draw_bluetooth()

    def draw_bluetooth(self):
        vm = self._bt_modul()
        cv = self.canvas
        cv.delete("all")
        self.trk_hits = []
        W, H = self._geom()
        v = self._bt_v()
        b = getattr(self, "bt", None) or {}
        b.setdefault("seite", 0)
        b.setdefault("scharf", {})
        self.bt = b
        b["nr"] = v.nr
        st = v.stand or {}
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        cv.create_text(16, 24, anchor="w", text="🎧 Bluetooth", font=self.f_big, fill=P["gold"])
        cv.create_text(W - 162, 24, anchor="e", text="Kabelausgang spielt immer weiter", font=self.f_tiny, fill=P["tx2"])
        self._tbtn(W - 150, 6, W - 8, 44, "← Zurück", "b_zurueck", font=self.f_small)
        # Stand
        farben = {"gut": P["emerald"], "warn": P["gold"], "schlecht": P["rose"], "still": P["tx2"]}
        zeilen = vm.stand_zeilen(v)
        y0 = 50
        zh = 22
        y1 = y0 + 12 + zh * len(zeilen)
        self.rrect(10, y0, W - 10, y1, 12, fill=P["card"], outline=P["line"])
        for j, (text, art) in enumerate(zeilen):
            cv.create_text(24, y0 + 6 + zh * j + zh / 2, anchor="w", text=self._clip_text(text, W - 50, self.f_small),
                           font=self.f_small, fill=farben.get(art, P["champ"]))
        # Knöpfe
        y = y1 + 6
        kn = vm.knoepfe(v)
        kw = (W - 20) / max(2, len(kn))
        for j, (k, text, aktiv) in enumerate(kn):
            x0 = 10 + j * kw
            fg = P["rose"] if k == "trennen" else (P["emerald"] if k == "an" else P["gold"])
            self._tbtn(x0 + (0 if j == 0 else 4), y, x0 + kw - (0 if j == len(kn) - 1 else 4), y + 42, text, "b_knopf", k,
                       fill=P["card2"], fg=fg, outline=P["gold_dim"] if aktiv else None, font=self.f_small, on=aktiv)
        y += 48
        # Was gerade läuft / letzte Meldung
        aw = vm.arbeit_zeile(v)
        e = v.ergebnis_frisch()
        b["erg_frisch"] = bool(e)
        if aw:
            cv.create_text(16, y + 10, anchor="w", text=self._clip_text(aw, W - 30, self.f_small), font=self.f_small, fill=P["gold"])
            y += 24
        elif e:
            cv.create_text(16, y + 10, anchor="w", text=self._clip_text(e["text"], W - 30, self.f_small), font=self.f_small,
                           fill=P["emerald"] if e.get("ok") else P["rose"])
            y += 24
        # Geräte
        cv.create_text(16, y + 9, anchor="w", text="GERÄTE · antippen = verbinden · ✕ zweimal = vergessen", font=self.f_tiny, fill=P["tx2"])
        y += 20
        geraete = v.geraete()
        if not geraete:
            cv.create_text(16, y + 16, anchor="w", font=self.f_small, fill=P["tx2"],
                           text="sucht …" if v.arbeit == "sucht" else "noch nichts gefunden – 🔍 Geräte suchen")
        seiten = max(1, -(-len(geraete) // BT_ZEILEN))
        b["seite"] = max(0, min(b.get("seite", 0), seiten - 1))
        rh = max(36, min(52, (H - y - 8) / BT_ZEILEN))
        rechts = W - (70 if seiten > 1 else 10)
        jetzt = time.monotonic()
        for j, g in enumerate(geraete[b["seite"] * BT_ZEILEN:(b["seite"] + 1) * BT_ZEILEN]):
            i = b["seite"] * BT_ZEILEN + j
            yy0, yy1 = y + j * rh, y + (j + 1) * rh - 4
            vergessbar = bool(g.get("gekoppelt") or g.get("mac") == st.get("ziel"))
            zr = rechts - (138 if vergessbar else 0)
            f = P["emerald"] if g.get("verbunden") else (P["gold2"] if g.get("gekoppelt") else (P["champ"] if g.get("audio") else P["tx2"]))
            self.rrect(10, yy0, zr, yy1, 10, fill=P["card2"], outline=P["gold"] if g.get("mac") == st.get("ziel") else P["line"])
            cv.create_text(24, (yy0 + yy1) / 2, anchor="w", text=self._clip_text(vm.geraet_symbol(g) + " " + vm.geraet_name(g), (zr - 10) * 0.62, self.f_mid),
                           font=self.f_mid, fill=f)
            cv.create_text(zr - 14, (yy0 + yy1) / 2, anchor="e", text=vm.geraet_wert(g, st.get("ziel", "")), font=self.f_small,
                           fill=f if g.get("verbunden") else P["tx2"])
            self.trk_hits.append((10, yy0, zr, yy1, "b_geraet", i))
            if vergessbar:
                scharf = b["scharf"].get(g.get("mac"), 0) > jetzt
                self._tbtn(zr + 6, yy0, rechts, yy1, "Nochmal tippen = vergessen" if scharf else "✕ vergessen", "b_vergessen", i,
                           fill=P["rose"] if scharf else P["card"], fg="#ffffff" if scharf else P["rose"], font=self.f_tiny)
        if seiten > 1:
            self._tbtn(W - 64, y, W - 10, y + 2 * rh - 4, "▲", "b_seite", -1, font=self.f_mid, on=b["seite"] > 0)
            self._tbtn(W - 64, y + 2 * rh, W - 10, y + 4 * rh - 4, "▼", "b_seite", 1, font=self.f_mid, on=b["seite"] < seiten - 1)
        self._fokus_zeichnen()

    def _bt_blaettern(self, schritt):
        v = self._bt_v()
        seiten = max(1, -(-len(v.geraete()) // BT_ZEILEN))
        self.bt = getattr(self, "bt", None) or {"seite": 0, "scharf": {}}
        alt = self.bt.get("seite", 0)
        self.bt["seite"] = max(0, min(seiten - 1, alt + schritt))
        if self.bt["seite"] != alt:
            self.draw_bluetooth()
            return True
        return False

    def bluetooth_press(self, ev):
        h = None
        for x in reversed(getattr(self, "trk_hits", [])):
            if x[0] <= ev.x <= x[2] and x[1] <= ev.y <= x[3]:
                h = x
                break
        if not h:
            return
        art, extra = h[4], h[5]
        vm = self._bt_modul()
        v = self._bt_v()
        if art == "b_zurueck":
            return self.bluetooth_zurueck()
        if art == "b_seite":
            self._bt_blaettern(extra)
            return
        from . import dauertest
        if dauertest.gesperrt("Bluetooth ändern"):
            return
        if art == "b_knopf":
            ok, text = vm.knopf(v, extra)
            if text:
                self._flash(text if ok else ((v.ergebnis or {}).get("text") or text))
        elif art in ("b_geraet", "b_vergessen"):
            geraete = v.geraete()
            if not 0 <= extra < len(geraete):
                return
            g = geraete[extra]
            if art == "b_geraet":
                ok, text = vm.antippen(v, g)
                if text:
                    self._flash(text)
            else:
                mac = g.get("mac")
                jetzt = time.monotonic()
                if self.bt.setdefault("scharf", {}).get(mac, 0) > jetzt:              # zweites Tippen: wirklich vergessen
                    self.bt["scharf"].pop(mac, None)
                    if v.vergessen(mac, vm.geraet_name(g)):
                        self._flash(f"🎧 vergisst „{vm.geraet_name(g)}“ …")
                else:
                    self.bt["scharf"] = {mac: jetzt + BT_SCHARF_S}
        self.draw_bluetooth()

    def bluetooth_zurueck(self):
        """BACK: zurück in die Einstellungen (Reiter System). Laufende Arbeit geht im Hintergrund weiter."""
        self.bt = {}
        self.set_page = "system"
        self.open_settings()
