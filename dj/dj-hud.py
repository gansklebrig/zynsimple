#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZynSimple DJ-Pult: Hinweisleiste unten am Bildschirm – zeigt immer, was die 4 Zynthian-Regler und F1–F4 gerade tun.

  - links die Ebene (ALT + MIXER schaltet weiter): MISCHEN gold · DECK A/B gelb · HANDPAN rot · EFFEKTE grün (CTRL gehalten)
  - daneben die 4 Regler wie am Gerät: Name, Wert-Balken (mit Mitte-Strich), was Drücken tut, was ALT daraus macht
  - darunter, was F1–F4 gerade tun (Pads, Spuren, bei gehaltenem CTRL Loops)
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
import time
import sys
import tkinter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mixxx_fenster  # noqa: E402
import textpassen  # noqa: E402   Texte messen und kürzen – nie Text über Text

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


def regler_lesen(teil):
    t = (teil.split("~") + ["", "", "0", ""])[:4]
    return {"name": t[0], "druck": t[1], "mitte": t[2] == "1", "alt": t[3]}


class Leiste:
    aufnahme, rec_id = 0.0, None              # seit wann eine Aufnahme läuft (0 = keine) und ihr Text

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
            self.wache = mixxx_fenster.MixxxWache()
            self.wache.start()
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
    # Alle Texte werden gemessen (textpassen.py): nie Text über Text, nie über den Rand. Beim Drehen ändern sich nur die
    # Balken – die Leiste wird dafür nicht neu aufgebaut.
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
            unter = "ALT+MIXER ▸"                 # MIXER allein ist der Übergang (seit 7.8)
        cv.create_text(lb / 2 + 1, 32, text=unter, font=(SCHRIFT, 7, "bold" if (self.ctrl or self.alt) else ""),
                       fill=GOLD2 if (self.ctrl or self.alt) else TX2)
        # 4 Regler, angeordnet wie am Gerät
        x0, breite = lb + 4, (W - lb - 7) / 4
        fn, fk = (SCHRIFT, 9, "bold"), (SCHRIFT, 7)
        self.balken_ids = []
        for i, r in enumerate(self.regler):
            x = x0 + i * breite
            a, c = x + 2, x + breite - 2
            cv.create_rectangle(a, 3, c, 42, fill=KARTE, outline=LINIE)
            cv.create_text(a + 6, 12, anchor="w", text=f"R{i + 1}", font=(SCHRIFT, 8, "bold"), fill=farbe)
            cv.create_text(a + 26, 12, anchor="w", text=textpassen.knapp(cv, r["name"], c - a - 30, fn), font=fn, fill=CHAMP)
            # Balken (Lage setzt balken()) – ohne Wert steht dort „drehen“
            ba, bc, by = a + 6, c - 6, 24
            ids = {"von": ba, "bis": bc, "y": by, "mitte": r["mitte"], "farbe": farbe}
            ids["bahn"] = cv.create_rectangle(ba, by - 3, bc, by + 3, fill="#2a2119", outline="")
            ids["wert"] = cv.create_rectangle(ba, by - 3, ba, by + 3, fill=farbe, outline="")
            ids["strich"] = cv.create_line((ba + bc) / 2, by - 5, (ba + bc) / 2, by + 5, fill=TX2, width=2) if r["mitte"] else None
            ids["ohne"] = cv.create_text((ba + bc) / 2, by, text="◂ drehen ▸", font=fk, fill=TX2)
            self.balken_ids.append(ids)
            # unten: links was Drücken tut, rechts was ALT daraus macht – der Druck-Text bekommt, was er braucht (bis zur Hälfte)
            platz = c - a - 11
            unten = "⏎ " + r["druck"] if r["druck"] else ""
            tu = textpassen.knapp(cv, unten, platz * (0.45 if r["alt"] else 1.0), fk) if unten else ""
            cv.create_text(a + 6, 35, anchor="w", text=tu, font=fk, fill=TX2)
            if r["alt"]:
                rest = platz - (textpassen.breite(cv, tu, fk) + 8 if tu else 0)
                cv.create_text(c - 5, 35, anchor="e", text=textpassen.knapp(cv, r["alt"], rest, fk), font=fk,
                               fill=GOLD2 if not self.alt else TX2)
        self.balken()
        # untere Zeile: was F1–F4 gerade tun (auch bei gehaltenem CTRL: Loops); rechts der Hinweis, wenn noch Platz ist
        ende = self.f_zeile(x0 + 4, W - 8)
        for hinweis in ("Regler halten + drehen = umbelegen · ☰ Hilfe", "Regler halten + drehen = umbelegen", "☰ Hilfe"):
            if ende + 18 + textpassen.breite(cv, hinweis, fk) <= W - 8:
                cv.create_text(W - 8, 52, anchor="e", text=hinweis, font=fk, fill=TX2)
                break
        self.rec_id = None
        if self.aufnahme:                      # läuft eine Aufnahme, steht das immer da – mit der Zeit seit dem Start
            self.rec_id = cv.create_text(lb / 2 + 1, 52, text=self.rec_text(), font=(SCHRIFT, 8, "bold"), fill=ROT)
        elif self.auftritt:                    # Auftritts-Modus: keine Updates, nichts im Hintergrund
            cv.create_text(lb / 2 + 1, 52, text="🎤 Auftritt", font=(SCHRIFT, 8, "bold"), fill=GOLD)
        else:
            cv.create_text(lb / 2 + 1, 52, text="ALT · CTRL = mehr", font=(SCHRIFT, 7), fill=TX2)

    def rec_text(self):
        s = int(time.monotonic() - self.aufnahme)
        return f"● REC {s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"● REC {s // 60}:{s % 60:02d}"

    def f_zeile(self, x, xe):
        """„S1 Live: F1 Stotter · F2 Echo …“ Stück für Stück, Tasten gold. Was nicht mehr passt, fällt hinten weg.
        → rechtes Ende"""
        cv, f = self.cv, (SCHRIFT, 9)
        teile = self.f_text.split(" · ")
        lz = textpassen.breite(cv, "  ", f) + 4
        while len(teile) > 1 and sum(textpassen.breite(cv, t, f) + 2 for t in teile) + lz * (len(teile) - 1) > xe - x:
            teile.pop()
        for n, t in enumerate(teile):
            t = textpassen.knapp(cv, t, xe - x, f)
            m = re.match(r"^(.*?)\b(F\d(?:–F\d)?|ALT|PAD)\b(.*)$", t)
            stuecke = [(m.group(1), TX2), (m.group(2), GOLD), (m.group(3), CHAMP)] if m else [(t, CHAMP)]
            for text, farbe in stuecke:
                if text:
                    cv.create_text(x, 52, anchor="w", text=text, font=f, fill=farbe)
                    x += textpassen.breite(cv, text, f)
            x += lz if n < len(teile) - 1 else 0
        return x

    def balken(self):
        """Nur die Werte-Balken nachziehen."""
        cv = self.cv
        for i, k in enumerate(getattr(self, "balken_ids", None) or []):
            w = self.werte[i] if i < len(self.werte) else None
            da = w is not None
            for was in ("bahn", "wert", "strich"):
                if k[was] is not None:
                    cv.itemconfigure(k[was], state="normal" if da else "hidden")
            cv.itemconfigure(k["ohne"], state="hidden" if da else "normal")
            if not da:
                continue
            ba, bc, by = k["von"], k["bis"], k["y"]
            xw, farbe = ba + (bc - ba) * w, k["farbe"]
            links = ba
            if k["mitte"]:
                m = (ba + bc) / 2
                links, xw = min(m, xw), max(m, xw)
                farbe = farbe if abs(w - 0.5) > 0.004 else TX2
            cv.coords(k["wert"], links, by - 3, xw, by + 3)
            cv.itemconfigure(k["wert"], fill=farbe)

    def warnung_zeigen(self):
        w = self.wcv
        w.delete("all")
        if not self.warnung:
            self.ww.withdraw()
            return
        w.create_rectangle(0, 0, self.W, 26, fill="#4a0f18", outline=ROT, width=2)
        fw = (SCHRIFT, 10, "bold")
        w.create_text(self.W / 2, 13, text=textpassen.knapp(w, self.warnung, self.W - 16, fw), font=fw, fill="#ffffff")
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
        ft, tt, _ = textpassen.einpassen(t, text, 422, 52, (SCHRIFT, 12, "bold"), kleinste=8, max_zeilen=3)
        t.create_text(220, 29, text=tt, font=ft, fill=CHAMP, justify="center")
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
                self.balken()
        elif art == "W":
            text = "|".join(teile[1:])
            if text != self.warnung:
                self.warnung = text
                self.warnung_zeigen()
        elif art == "R" and len(teile) >= 2:
            an = teile[1] == "1"
            if an != bool(self.aufnahme):
                self.aufnahme = time.monotonic() if an else 0.0
                self.zeichnen()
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
        self.root.after(40, self.lesen)

    def pruefen(self):
        """Nur zeigen, wenn Mixxx da ist und kein Menü offen ist."""
        self.n += 1
        menue = os.path.exists(MENUE_SOCK)
        au = os.path.exists(AUFTRITT)
        if au != self.auftritt:
            self.auftritt = au
            self.zeichnen()
        if self.rec_id is not None and self.aufnahme:
            self.cv.itemconfigure(self.rec_id, text=self.rec_text())
        w = getattr(self, "wache", None)
        da = bool(w and w.da)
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
