#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ZynSimple – Bildschirm-Tastatur (QWERTZ) für das WLAN-Passwort, gemeinsam für Mischpult und DJ-Pult.

Beide Oberflächen zeichnen mit Tk auf eine Leinwand; dieses Modul kennt Belegung, Lage und Zustand der Tastatur
und zeichnet sie selbst (es bekommt nur die Leinwand, eine rrect-Funktion, Farben und Schrift). Die Oberfläche leitet
Touch, Tasten und Drehregler hierher und tut nur noch, was zurückkommt („zurueck“ = zur WLAN-Liste, „ok“ = verbunden).

Bedienung:
  Touch      Taste antippen (groß genug für den Finger: 10 Spalten × 4 Reihen auf 800 × 480)
  ⇧          einmal = nächster Buchstabe groß, zweimal = Feststellen · 123 / #+= / abc = Zahlen, Sonderzeichen, Buchstaben
  ⌫          löschen · 👁 zeigen/verbergen · ✓ Verbinden
  Drehregler wählt die Taste (goldener Rahmen), Pfeile ebenso nach Lage, SEL oder Regler drücken tippt sie
  BACK       zurück zur WLAN-Liste (das Eingetippte wird vergessen)
Nur ASCII-Zeichen – WPA-Passwörter dürfen nichts anderes enthalten. Nichts hier wartet: das Verbinden erledigt der
Verwalter aus dj/wlan.py im Hintergrund.
"""
import wlan

REIHEN = {
    "abc": [list("qwertzuiop"), list("asdfghjkl") + ["-"], ["shift"] + list("yxcvbnm") + ["loeschen"],
            ["ebene:123", "auge", "leer", ".", "verbinden"]],
    "123": [list("1234567890"), list("-/:;()&@\"_"), ["ebene:sym"] + list(".,?!'*+") + ["loeschen"],
            ["ebene:abc", "auge", "leer", "=", "verbinden"]],
    "sym": [list("[]{}#%^*+="), list("_\\|~<>$`'\""), ["ebene:123"] + list(".,?!;:@") + ["loeschen"],
            ["ebene:abc", "auge", "leer", "/", "verbinden"]],
}
# Breite in Einheiten (eine Buchstabentaste = 1); jede Reihe ist 10 Einheiten breit
BREITE = {"shift": 1.5, "loeschen": 1.5, "ebene:123": 1.5, "ebene:abc": 1.5, "ebene:sym": 1.5, "auge": 1.5, "leer": 3.5,
          "verbinden": 2.5}
BESCHRIFTUNG = {"shift": "⇧", "loeschen": "⌫", "ebene:123": "123", "ebene:abc": "abc", "ebene:sym": "#+=", "leer": "Leer",
                "verbinden": "✓ Verbinden"}
HANDY = "Leichter: in der Zynthian-Zentrale am PC (📶 WLAN) – geht, wenn der PC schon im selben Netz ist"


class Tastatur:
    def __init__(self, ssid, sicherheit="", verwalter=None):
        self.pw = wlan.Passwort(ssid, sicherheit)
        self.verwalter = verwalter
        self.ebene = "abc"
        self.gross = 0                    # 0 klein · 1 nächster Buchstabe groß · 2 Feststellen
        self.fokus = 0
        self._lage = []                   # [(x0, y0, x1, y1, id)] der zuletzt gezeichneten Tasten

    @property
    def ssid(self):
        return self.pw.ssid

    # ---- Belegung ----
    def tasten(self):
        """Alle Tasten der aktuellen Ebene der Reihe nach: [(reihe, id)]"""
        return [(r, k) for r, reihe in enumerate(REIHEN[self.ebene]) for k in reihe]

    def zeichen_von(self, k):
        if k == "leer":
            return " "
        if len(k) == 1:
            return k.upper() if self.gross and k.isalpha() else k
        return ""

    def beschriftung(self, k):
        if k == "auge":
            return "verbergen" if self.pw.zeigen else "zeigen"
        if k == "shift":
            return "⇪" if self.gross == 2 else "⇧"
        return BESCHRIFTUNG.get(k) or self.zeichen_von(k)

    # ---- Bedienung ----
    def tippen(self, k):
        """Taste k ausführen. → "zurueck", "verbindet" oder "" """
        p = self.pw
        if k == "zurueck":
            p.vergessen()
            return "zurueck"
        if k == "shift":
            self.gross = (self.gross + 1) % 3
        elif k.startswith("ebene:"):
            self.ebene, self.gross = k[6:], 0
            self.fokus = min(self.fokus, len(self.tasten()) - 1)
        elif k == "loeschen":
            p.loeschen()
        elif k == "auge":
            p.auge()
        elif k == "verbinden":
            if self.verwalter is not None and p.verbinden(self.verwalter):
                return "verbindet"
        else:
            z = self.zeichen_von(k)
            if z:
                p.anhaengen(z)
                if self.gross == 1:
                    self.gross = 0
        return ""

    def fokus_id(self):
        t = self.tasten()
        self.fokus = max(0, min(self.fokus, len(t) - 1))
        return t[self.fokus][1]

    def fokus_linear(self, d):
        n = len(self.tasten())
        self.fokus = (self.fokus + (1 if d > 0 else -1)) % n

    def fokus_richtung(self, richtung):
        """Pfeile: zur nächsten Taste in dieser Richtung (nach Lage im Bild)."""
        lage = [l_ for l_ in self._lage if not l_[4].startswith("_")]
        ids = [k for _, k in self.tasten()]
        if not lage:
            return self.fokus_linear(1 if richtung in ("DOWN", "RIGHT") else -1)
        akt = next((l_ for l_ in lage if l_[4] == self.fokus_id()), lage[0])
        cx, cy = (akt[0] + akt[2]) / 2, (akt[1] + akt[3]) / 2
        dx, dy = {"UP": (0, -1), "DOWN": (0, 1), "LEFT": (-1, 0), "RIGHT": (1, 0)}[richtung]
        best, ziel = None, None
        for x0, y0, x1, y1, k in lage:
            if k not in ids:
                continue
            mx, my = (x0 + x1) / 2 - cx, (y0 + y1) / 2 - cy
            vor = mx * dx + my * dy
            if vor <= 4 or (dx and not (y0 < akt[3] and y1 > akt[1])):
                continue
            wert = vor + (abs(mx * dy) + abs(my * dx)) * 2.5
            if best is None or wert < best:
                best, ziel = wert, k
        if ziel is not None:
            self.fokus = ids.index(ziel)

    def fokus_tippen(self):
        return self.tippen(self.fokus_id())

    def nachsehen(self):
        """Ergebnis des Verbindens abholen: "ok" (zurück zur Liste), "fehler" oder "" (läuft noch / nichts)."""
        return self.pw.nachsehen(self.verwalter) if self.verwalter is not None else ""

    # ---- Bild ----
    def zeichnen(self, cv, rrect, W, H, f, schrift, oben=0):
        """Ganze Seite zeichnen. f = Farben (bg, karte, karte2, linie, gold, gold2, champ, tx2, rot, gruen, orange).
        → Treffer [(x0, y0, x1, y1, id)] (id wie bei tippen; „zurueck“ für den Knopf oben rechts)."""
        p = self.pw
        hits = []
        cv.create_rectangle(0, 0, W, H, fill=f["bg"], outline="")
        y = oben
        cv.create_text(14, y + 22, anchor="w", text=f"🔒 Passwort für „{p.ssid}“", font=(schrift, 15, "bold"), fill=f["gold"],
                       width=W - 180)
        rrect(W - 150, y + 6, W - 10, y + 40, 10, fill=f["karte2"], outline=f["gold"], width=2)
        cv.create_text(W - 80, y + 23, text="← Zurück", font=(schrift, 12, "bold"), fill=f["gold"])
        hits.append((W - 150, y + 6, W - 10, y + 40, "zurueck"))
        # Feld
        fy0, fy1 = y + 46, y + 92
        rrect(10, fy0, W - 10, fy1, 10, fill=f["karte2"], outline=f["linie"] if p.wartet else f["gold"], width=2)
        if p.laenge:
            cv.create_text(24, (fy0 + fy1) / 2, anchor="w", text=p.sicht() + ("" if p.wartet else "▏"), font=(schrift, 17),
                           fill=f["champ"], width=W - 140)
        else:
            cv.create_text(24, (fy0 + fy1) / 2, anchor="w", text="Passwort eintippen …", font=(schrift, 13), fill=f["tx2"])
        cv.create_text(W - 24, (fy0 + fy1) / 2, anchor="e", text=f"{p.laenge} Zeichen", font=(schrift, 10),
                       fill=f["gold2"] if p.laenge >= 8 else f["tx2"])
        text, farbe = p.meldung
        cv.create_text(14, fy1 + 12, anchor="w", text=text or HANDY, font=(schrift, 9 if not text else 10, "bold" if text else ""),
                       fill=f.get(farbe, f["tx2"]) if text else f["tx2"], width=W - 28)
        # Tasten: 4 Reihen × 10 Einheiten
        ky0, ky1 = fy1 + 26, H - 6
        rh = (ky1 - ky0) / 4
        einheit = (W - 12) / 10
        self._lage = []
        akt = self.fokus_id()
        for r, reihe in enumerate(REIHEN[self.ebene]):
            breiten = [BREITE.get(k, 1.0) for k in reihe]
            x = 6 + (10 - sum(breiten)) * einheit / 2
            yy0, yy1 = ky0 + r * rh + 3, ky0 + (r + 1) * rh - 3
            for k, b in zip(reihe, breiten):
                x0, x1 = x + 3, x + b * einheit - 3
                x += b * einheit
                an = (k == "shift" and self.gross) or (k == "auge" and p.zeigen)
                if k == "verbinden":
                    fill, fg = (f["gruen"] if p.bereit() else f["karte"]), (f["bg"] if p.bereit() else f["tx2"])
                    if p.wartet:
                        fill, fg = f["karte"], f["gold"]
                elif k == "loeschen":
                    fill, fg = f["karte2"], f["orange"]
                elif len(k) > 1 and k != "leer":
                    fill, fg = (f["gold"] if an else f["karte2"]), (f["bg"] if an else f["gold"])
                else:
                    fill, fg = f["karte"], f["champ"]
                gewaehlt = k == akt
                rrect(x0, yy0, x1, yy1, 9, fill=fill, outline=f["gold2"] if gewaehlt else f["linie"], width=4 if gewaehlt else 1)
                lab = "verbindet …" if (k == "verbinden" and p.wartet) else self.beschriftung(k)
                gr = 18 if len(lab) == 1 else (12 if len(lab) > 4 else 14)
                cv.create_text((x0 + x1) / 2, (yy0 + yy1) / 2, text=lab, font=(schrift, gr, "bold"), fill=fg)
                self._lage.append((x0, yy0, x1, yy1, k))
                hits.append((x0, yy0, x1, yy1, k))
        return hits
