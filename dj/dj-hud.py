#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZynSimple DJ-Pult: Hinweisleiste unten am Bildschirm – zeigt immer, was die 4 Zynthian-Regler und F1–F4 gerade tun.

  - links die Ebene (MIXER schaltet weiter): MISCHEN gold · DECK A/B gelb · HANDPAN rot · EFFEKTE grün (CTRL gehalten)
  - daneben die 4 Regler wie am Gerät: Name, Wert-Balken (mit Mitte-Strich), was Drücken tut, was ALT daraus macht
  - darunter F1–F4 und was gerade gehalten wird (ALT, CTRL mit Fortschritt „→ Mischpult“)
  - bei jeder Bedienung eine kurze Einblendung darüber („Filter A: dumpf 30 %“ …)
  - steht etwas dem Ton im Weg (alles stumm, Filter zu …), bleibt eine rote Warnung darüber stehen

Nachrichten kommen vom Mixxx-Mapping über den DJ-Helfer (Socket /tmp/zynsimple-dj-hud.sock):
  B|<ANSICHT>|<alt 0/1>|<ctrl 0/1/2>|<name~drücken~mitte~alt>×4|<F-Text>    V|<w1>|<w2>|<w3>|<w4>  (0…1 oder -)
  W|<Warnung oder leer>     T|<Text für die Einblendung>
Farben: Gold, Glut, Rot, Grün, Gelb – kein Blau.
"""
import os
import re
import socket
import subprocess
import time
import tkinter

SOCK = "/tmp/zynsimple-dj-hud.sock"
MENUE_SOCK = "/tmp/zynsimple-dj-menue.sock"
AUFTRITT = os.environ.get("ZS_AUFTRITT", "/zynthian/zynthian-my-data/auftritt-modus")   # 🎤 Auftritts-Modus (ganzes Gerät)
BG, KARTE, LINIE, GOLD, GOLD2, CHAMP, TX2, ROT, GRUEN, GELB = (
    "#0b0908", "#1f1915", "#3a2e22", "#e8b04a", "#ffd98a", "#f3e9d8", "#a69a8a", "#e0445e", "#34c78a", "#e8d24a")
HOEHE = 60
SCHRIFT = "DejaVu Sans"
FARBE = {"MISCHEN": GOLD, "EFFEKTE": GRUEN, "HANDPAN": ROT, "DECK A": GELB, "DECK B": GELB}
NAME = {"MISCHEN": "MISCHEN", "EFFEKTE": "EFFEKTE", "HANDPAN": "HANDPAN", "DECK A": "DECK A", "DECK B": "DECK B"}

# Bis die erste Meldung von Mixxx kommt
START = ["Titel wählen~laden~0~ALT: Titel schnell (10er)", "Überblenden A ⇄ B~Mitte~1~ALT: Gesamtlautstärke",
         "Filter A~aus~1~ALT: Tempo A", "Filter B~aus~1~ALT: Tempo B"]


def mixxx_da():
    try:
        ids = subprocess.run(["xdotool", "search", "--onlyvisible", "--class", "mixxx"], capture_output=True,
                             text=True, timeout=2).stdout.split()
        for wid in ids:
            g = subprocess.run(["xdotool", "getwindowgeometry", wid], capture_output=True, text=True, timeout=2).stdout
            m = re.search(r"Geometry:\s*(\d+)x(\d+)", g)
            if m and int(m.group(1)) >= 600:
                return True
    except Exception:
        pass
    return False


def regler_lesen(teil):
    t = (teil.split("~") + ["", "", "0", ""])[:4]
    return {"name": t[0], "druck": t[1], "mitte": t[2] == "1", "alt": t[3]}


class Leiste:
    def __init__(self, root=None, test=False):
        self.test = test
        self.root = root or tkinter.Tk()
        if not test:
            self.root.overrideredirect(True)
        self.W = 800 if test else self.root.winfo_screenwidth()
        self.H = 480 if test else self.root.winfo_screenheight()
        self.root.geometry(f"{self.W}x{HOEHE}+0+{self.H - HOEHE}")
        self.root.configure(bg=BG, cursor="none")
        self.cv = tkinter.Canvas(self.root, width=self.W, height=HOEHE, bg=BG, highlightthickness=0, bd=0)
        self.cv.pack()
        # Einblendung und Warnung: eigene Fenster über der Leiste
        self.tw, self.tcv = self._fenster(440, 58)
        self.ww, self.wcv = self._fenster(self.W, 26)
        self.toast_bis = 0
        self.ansicht, self.alt, self.ctrl = "MISCHEN", False, 0
        self.ctrl_seit = 0.0
        self.regler = [regler_lesen(t) for t in START]
        self.werte = [None] * 4
        self.f_text = "F1–F4 Pad-Effekte (halten) · ALT: 4 weitere"
        self.warnung = ""
        self.sichtbar = test
        self.n = 0
        self.auftritt = os.path.exists(AUFTRITT)
        if not test:
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            try:
                os.remove(SOCK)
            except OSError:
                pass
            self.sock.bind(SOCK)
            self.sock.setblocking(False)
        self.zeichnen()
        if not test:
            self.root.withdraw()
            self.root.after(1500, self.pruefen)
            self.root.after(40, self.lesen)

    def _fenster(self, b, h):
        w = tkinter.Toplevel(self.root)
        if not self.test:
            w.overrideredirect(True)
        w.configure(bg=BG, cursor="none")
        c = tkinter.Canvas(w, width=b, height=h, bg=BG, highlightthickness=0, bd=0)
        c.pack()
        w.withdraw()
        return w, c

    # ------------------------------------------------------------------
    def zeichnen(self):
        cv, W = self.cv, self.W
        cv.delete("all")
        cv.create_rectangle(0, 0, W, HOEHE, fill=BG, outline="")
        cv.create_line(0, 0, W, 0, fill=LINIE)
        farbe = FARBE.get(self.ansicht, GOLD)
        # Ebene
        lb = 96
        cv.create_rectangle(3, 3, lb, 42, fill=KARTE, outline=farbe, width=2)
        cv.create_text(lb / 2 + 1, 15, text=NAME.get(self.ansicht, self.ansicht), font=(SCHRIFT, 10, "bold"), fill=farbe)
        if self.ctrl:
            unter = "CTRL gehalten"
        elif self.alt:
            unter = "ALT gehalten"
        else:
            unter = "MIXER ▸ weiter"
        cv.create_text(lb / 2 + 1, 32, text=unter, font=(SCHRIFT, 7, "bold" if (self.ctrl or self.alt) else ""),
                       fill=GOLD2 if (self.ctrl or self.alt) else TX2)
        # 4 Regler, angeordnet wie am Gerät
        x0, breite = lb + 4, (W - lb - 7) / 4
        for i, r in enumerate(self.regler):
            x = x0 + i * breite
            a, c = x + 2, x + breite - 2
            cv.create_rectangle(a, 3, c, 42, fill=KARTE, outline=LINIE)
            cv.create_text(a + 6, 12, anchor="w", text=f"R{i + 1}", font=(SCHRIFT, 8, "bold"), fill=farbe)
            cv.create_text(a + 24, 12, anchor="w", text=self._kuerzen(r["name"], breite - 30, 9), font=(SCHRIFT, 9, "bold"), fill=CHAMP)
            # Balken
            w = self.werte[i] if i < len(self.werte) else None
            ba, bc, by = a + 6, c - 6, 24
            if w is not None:
                cv.create_rectangle(ba, by - 3, bc, by + 3, fill="#2a2119", outline="")
                if r["mitte"]:
                    m = (ba + bc) / 2
                    xw = ba + (bc - ba) * w
                    cv.create_rectangle(min(m, xw), by - 3, max(m, xw), by + 3, fill=farbe if abs(w - 0.5) > 0.004 else TX2, outline="")
                    cv.create_line(m, by - 6, m, by + 6, fill=TX2, width=2)
                else:
                    cv.create_rectangle(ba, by - 3, ba + (bc - ba) * w, by + 3, fill=farbe, outline="")
            else:
                cv.create_text((ba + bc) / 2, by, text="◂ drehen ▸", font=(SCHRIFT, 7), fill=TX2)
            unten = "⏎ " + r["druck"] if r["druck"] else ""
            anteil = 0.42 if r["alt"] else 0.95
            cv.create_text(a + 6, 35, anchor="w", text=self._kuerzen(unten, breite * anteil, 7), font=(SCHRIFT, 7), fill=TX2)
            if r["alt"]:
                cv.create_text(c - 5, 35, anchor="e", text=self._kuerzen(r["alt"], breite * 0.52, 7), font=(SCHRIFT, 7),
                               fill=GOLD2 if not self.alt else TX2)
        # untere Zeile: F1–F4 bzw. CTRL-Hinweis
        if self.ctrl == 1:
            text = "CTRL gehalten: Regler = Effekte  ·  loslassen = zurück zur Ebene"
            cv.create_text(x0 + 4, 52, anchor="w", text=text, font=(SCHRIFT, 8), fill=CHAMP)
        else:
            cv.create_text(x0 + 4, 52, anchor="w", text=self.f_text, font=(SCHRIFT, 9), fill=CHAMP)
            cv.create_text(W - 8, 52, anchor="e", text="Regler halten + drehen = umbelegen · ☰ Hilfe",
                           font=(SCHRIFT, 7), fill=TX2)
        if self.auftritt:                      # Auftritts-Modus: keine Updates, nichts im Hintergrund
            cv.create_text(lb / 2 + 1, 52, text="🎤 Auftritt", font=(SCHRIFT, 8, "bold"), fill=GOLD)
        else:
            cv.create_text(lb / 2 + 1, 52, text="ALT · CTRL = mehr", font=(SCHRIFT, 7), fill=TX2)

    def _kuerzen(self, text, breite, groesse):
        maxz = max(4, int(breite / (groesse * 0.68)))
        return text if len(text) <= maxz else text[:maxz - 1] + "…"

    def warnung_zeigen(self):
        w = self.wcv
        w.delete("all")
        if not self.warnung:
            self.ww.withdraw()
            return
        w.create_rectangle(0, 0, self.W, 26, fill="#4a0f18", outline=ROT, width=2)
        w.create_text(self.W / 2, 13, text=self.warnung, font=(SCHRIFT, 10, "bold"), fill="#ffffff")
        self.ww.geometry(f"{self.W}x26+0+{self.H - HOEHE - 26}")
        if self.sichtbar:
            self.ww.deiconify()
            self.ww.lift()
            if not self.test:
                self.ww.attributes("-topmost", True)

    def toast(self, text):
        t = self.tcv
        t.delete("all")
        farbe = FARBE.get(self.ansicht, GOLD)
        t.create_rectangle(1, 1, 439, 57, fill="#2a2014", outline=farbe, width=2)
        t.create_text(220, 29, text=text, font=(SCHRIFT, 12, "bold"), fill=CHAMP, width=420, justify="center")
        oben = self.H - HOEHE - 66 - (26 if self.warnung else 0)
        self.tw.geometry(f"440x58+{(self.W - 440) // 2}+{oben}")
        if self.sichtbar:
            self.tw.deiconify()
            self.tw.lift()
            if not self.test:
                self.tw.attributes("-topmost", True)
        self.toast_bis = time.monotonic() + 1.8

    def nachricht(self, msg):
        teile = msg.split("|")
        art = teile[0]
        if art == "B" and len(teile) >= 8:
            ctrl = int(teile[3]) if teile[3].isdigit() else 0
            if ctrl == 1 and self.ctrl != 1:
                self.ctrl_seit = time.monotonic()
            self.ansicht, self.alt, self.ctrl = teile[1], teile[2] == "1", ctrl
            self.regler = [regler_lesen(t) for t in teile[4:8]]
            self.f_text = "|".join(teile[8:]) or self.f_text
            self.zeichnen()
        elif art == "V" and len(teile) >= 5:
            neu = []
            for t in teile[1:5]:
                try:
                    neu.append(max(0.0, min(1.0, float(t))))
                except ValueError:
                    neu.append(None)
            if neu != self.werte:
                self.werte = neu
                self.zeichnen()
        elif art == "W":
            text = "|".join(teile[1:])
            if text != self.warnung:
                self.warnung = text
                self.warnung_zeigen()
        elif art == "T" and len(teile) >= 2:
            self.toast("|".join(teile[1:]))
        elif art == "E" and len(teile) >= 4:          # ältere Mappings
            self.ansicht, self.alt = teile[1], teile[2] == "1"
            self.zeichnen()

    def lesen(self):
        while True:
            try:
                msg = self.sock.recv(2048).decode("utf-8", "replace")
            except (BlockingIOError, OSError):
                break
            self.nachricht(msg)
        if self.toast_bis and time.monotonic() > self.toast_bis:
            self.toast_bis = 0
            self.tw.withdraw()
        if self.ctrl == 1:
            self.zeichnen()                 # Fortschritt „→ Mischpult“
        self.root.after(40, self.lesen)

    def pruefen(self):
        """Nur zeigen, wenn Mixxx da ist und kein Menü offen ist."""
        self.n += 1
        menue = os.path.exists(MENUE_SOCK)
        au = os.path.exists(AUFTRITT)
        if au != self.auftritt:
            self.auftritt = au
            self.zeichnen()
        da = self.sichtbar if self.n % 4 else mixxx_da()
        soll = da and not menue
        if soll and not self.sichtbar:
            self.root.deiconify()
        elif not soll and self.sichtbar:
            self.root.withdraw()
            self.tw.withdraw()
            self.ww.withdraw()
        war = self.sichtbar
        self.sichtbar = soll
        if soll:
            if not war:
                self.warnung_zeigen()
            try:
                self.root.lift()
                self.root.attributes("-topmost", True)
                if self.warnung:
                    self.ww.lift()
            except Exception:
                pass
        self.root.after(700, self.pruefen)


if __name__ == "__main__":
    try:
        Leiste().root.mainloop()
    except Exception as e:
        print("DJ-Hinweisleiste:", e)
