# -*- coding: utf-8 -*-
"""DJ-Pult – 🎧 Bluetooth im ☰-Menü (dj-menue.py): ☰ → SYSTEM → 🎧 Bluetooth.

Dünne Oberfläche über dj/bluetooth_verwalter.py (alle Arbeit in einem Hintergrund-Faden, bluetooth.py als eigener
Prozess mit Zeitgrenze). Das Menü ist ein eigenes Fenster über Mixxx – Mixxx spielt dabei ungestört weiter.
  Seite "bluetooth"  Stand (Gerät, verbunden, Musik über Bluetooth an/aus, „noch nicht eingerichtet“),
                     🔍 Geräte suchen · ▶ Musik auch über Bluetooth / ■ Trennen · ⚙ Bluetooth-Ton einrichten,
                     Geräteliste: antippen = verbinden, „✕ vergessen“ zweimal tippen = vergessen.
Regler/Pfeile wählen, SEL tippt, BACK zurück. Dauertest: Seite öffnet nicht, nichts wird geändert.
Menue erbt BluetoothSeite; alles läuft im Tk-Faden und wartet nie.
"""
import sys
import time

import bluetooth_verwalter as btv

ZEILEN = 4
TAKT_MS = 400
SCHARF_S = 4.0
FARBEN = {"bg": "#0b0908", "karte": "#1f1915", "karte2": "#2a2014", "linie": "#5a4524", "gold": "#e8b04a", "gold2": "#ffd98a",
          "champ": "#f3e9d8", "tx2": "#a69a8a", "rot": "#e0445e", "gruen": "#34c78a", "orange": "#ff9000"}


class BluetoothSeite:
    def bt_v(self):
        v = getattr(self, "_bt_verwalter", None)
        if v is None:
            v = self._bt_verwalter = btv.Verwalter(protokoll=lambda t: print("DJ-Menü:", t, file=sys.stderr))
        return v

    def bt_kurz(self):
        """Untertitel der Kachel: fragt nur beim ersten Mal im Hintergrund nach (wartet nie)."""
        v = self.bt_v()
        if v.stand is None:
            v.auffrischen()
        return v.kurz()

    def bt_beschaeftigt(self):
        """Solange Bluetooth arbeitet und die Seite offen ist, schließt sich das Menü nicht von selbst."""
        v = getattr(self, "_bt_verwalter", None)
        return v is not None and self.seite == "bluetooth" and bool(v.arbeit)

    # ---- öffnen, Takt ----
    def bt_oeffnen(self):
        if btv.dauertest_laeuft():                    # Dauertest: keine Ton-/Netz-Einstellungen
            return
        self.bt_v().auffrischen(sofort=True)
        self.seite = "bluetooth"
        self.bt_seite, self.bt_nr, self.bt_scharf = 0, -1, {}
        self.fokus = 0
        self.zeichnen()
        if not getattr(self, "_bt_takt", False):
            self._bt_takt = True
            self.root.after(TAKT_MS, self.bt_takt)

    def bt_takt(self):
        if self.seite != "bluetooth":
            self._bt_takt = False
            return
        v = self.bt_v()
        v.auffrischen()
        jetzt = time.monotonic()
        alt = [m for m, t in self.bt_scharf.items() if t <= jetzt]
        for m in alt:
            self.bt_scharf.pop(m, None)
        if v.nr != getattr(self, "bt_nr", -1) or alt or (getattr(self, "bt_erg", False) and not v.ergebnis_frisch()):
            self.zeichnen()
        self.root.after(TAKT_MS, self.bt_takt)

    # ---- Seite ----
    def zeichnen_bluetooth(self):
        cv, W, H = self.cv, self.W, self.H
        v = self.bt_v()
        self.bt_nr = v.nr
        st = v.stand or {}
        f = FARBEN
        cv.create_text(18, 26, anchor="w", text="🎧 Bluetooth", font=("DejaVu Sans", 18, "bold"), fill=f["gold"])
        cv.create_text(190, 26, anchor="w", text="Mixxx spielt weiter · der Kabelausgang auch", font=("DejaVu Sans", 9), fill=f["tx2"])
        self.kachel(W - 170, 8, W - 12, 46, "bt-zurueck", "← Zurück", None, f["gold"])
        farben = {"gut": f["gruen"], "warn": f["gold"], "schlecht": f["rot"], "still": f["tx2"]}
        zeilen = btv.stand_zeilen(v)
        y0, zh = 54, 21
        y1 = y0 + 12 + zh * len(zeilen)
        self.rrect(12, y0, W - 12, y1, 12, fill=f["karte"], outline=f["linie"], width=1)
        for j, (text, art) in enumerate(zeilen):
            cv.create_text(26, y0 + 6 + zh * j + zh / 2, anchor="w", text=text, font=("DejaVu Sans", 11, "bold" if j == 0 else "normal"),
                           fill=farben.get(art, f["champ"]), width=W - 60)
        y = y1 + 6
        kn = btv.knoepfe(v)
        kw = (W - 24) / max(2, len(kn))
        for j, (k, text, aktiv) in enumerate(kn):
            farbe = f["rot"] if k == "trennen" else (f["gruen"] if k == "an" else f["gold"])
            self.kachel(12 + j * kw + (0 if j == 0 else 4), y, 12 + (j + 1) * kw - (0 if j == len(kn) - 1 else 4), y + 44,
                        "bt-k:" + k, text, None, farbe if aktiv else None)
        y += 50
        aw = btv.arbeit_zeile(v)
        e = v.ergebnis_frisch()
        self.bt_erg = bool(e)
        if aw:
            cv.create_text(18, y + 10, anchor="w", text=aw, font=("DejaVu Sans", 11, "bold"), fill=f["gold"], width=W - 36)
            y += 26
        elif e:
            cv.create_text(18, y + 10, anchor="w", text=e["text"], font=("DejaVu Sans", 11, "bold"),
                           fill=f["gruen"] if e.get("ok") else f["rot"], width=W - 36)
            y += 26
        cv.create_text(16, y + 9, anchor="w", text="GERÄTE · antippen = verbinden · ✕ zweimal = vergessen",
                       font=("DejaVu Sans", 8, "bold"), fill=f["tx2"])
        y += 20
        geraete = v.geraete()
        if not geraete:
            cv.create_text(18, y + 16, anchor="w", font=("DejaVu Sans", 11), fill=f["tx2"],
                           text="sucht …" if v.arbeit == "sucht" else "noch nichts gefunden – 🔍 Geräte suchen")
        seiten = max(1, -(-len(geraete) // ZEILEN))
        self.bt_seite = max(0, min(getattr(self, "bt_seite", 0), seiten - 1))
        rh = max(34, min(52, (H - y - 22) / ZEILEN))
        rechts = W - (74 if seiten > 1 else 12)
        jetzt = time.monotonic()
        for j, g in enumerate(geraete[self.bt_seite * ZEILEN:(self.bt_seite + 1) * ZEILEN]):
            i = self.bt_seite * ZEILEN + j
            yy0, yy1 = y + j * rh, y + (j + 1) * rh - 4
            vergessbar = bool(g.get("gekoppelt") or g.get("mac") == st.get("ziel"))
            zr = rechts - (150 if vergessbar else 0)
            farbe = f["gruen"] if g.get("verbunden") else (f["gold2"] if g.get("gekoppelt") else (f["champ"] if g.get("audio") else f["tx2"]))
            self.rrect(12, yy0, zr, yy1, 10, fill=f["karte2"], outline=f["gold"] if g.get("mac") == st.get("ziel") else f["linie"], width=1)
            cv.create_text(26, (yy0 + yy1) / 2, anchor="w", text=btv.geraet_symbol(g) + " " + btv.geraet_name(g), font=("DejaVu Sans", 13, "bold"),
                           fill=farbe, width=(zr - 12) * 0.6)
            cv.create_text(zr - 14, (yy0 + yy1) / 2, anchor="e", text=btv.geraet_wert(g, st.get("ziel", "")),
                           font=("DejaVu Sans", 10), fill=farbe if g.get("verbunden") else f["tx2"])
            self.hits.append((12, yy0, zr, yy1, f"bt-g:{i}"))
            if vergessbar:
                scharf = self.bt_scharf.get(g.get("mac"), 0) > jetzt
                self.rrect(zr + 6, yy0, rechts, yy1, 10, fill=f["rot"] if scharf else f["karte"], outline=f["rot"], width=1)
                cv.create_text((zr + 6 + rechts) / 2, (yy0 + yy1) / 2, text="Nochmal tippen = vergessen" if scharf else "✕ vergessen",
                               font=("DejaVu Sans", 9, "bold"), fill="#ffffff" if scharf else f["rot"], width=rechts - zr - 14,
                               justify="center")
                self.hits.append((zr + 6, yy0, rechts, yy1, f"bt-v:{i}"))
        if seiten > 1:
            self.kachel(W - 66, y, W - 12, y + 2 * rh - 4, "bt-seite:-1", "▲", None, f["gold"] if self.bt_seite > 0 else None)
            self.kachel(W - 66, y + 2 * rh, W - 12, y + 4 * rh - 4, "bt-seite:1", "▼", None,
                        f["gold"] if self.bt_seite < seiten - 1 else None)

    # ---- antippen ----
    def bt_ausloesen(self, key):
        """→ True, wenn key zur Bluetooth-Seite gehört (und erledigt ist)."""
        if key == "bluetooth":
            self.bt_oeffnen()
            return True
        if not key.startswith("bt-"):
            return False
        v = self.bt_v()
        if key == "bt-zurueck":
            self.zurueck()
            return True
        if key.startswith("bt-seite:"):
            self.bt_seite = getattr(self, "bt_seite", 0) + int(key.split(":")[1])
        elif btv.dauertest_laeuft():                  # Dauertest: nichts ändern
            pass
        elif key.startswith("bt-k:"):
            btv.knopf(v, key[5:])
        elif key.startswith("bt-g:") or key.startswith("bt-v:"):
            geraete = v.geraete()
            i = int(key[5:])
            if 0 <= i < len(geraete):
                g = geraete[i]
                if key.startswith("bt-g:"):
                    ok, text = btv.antippen(v, g)
                    if not ok and text:
                        v._melden(False, text)
                else:
                    mac, jetzt = g.get("mac"), time.monotonic()
                    if self.bt_scharf.get(mac, 0) > jetzt:
                        self.bt_scharf.pop(mac, None)
                        v.vergessen(mac, btv.geraet_name(g))
                    else:
                        self.bt_scharf = {mac: jetzt + SCHARF_S}
        self.zeichnen()
        return True
