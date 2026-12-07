#!/usr/bin/env python3
"""Lesbarkeits-Prüfung für alle Seiten, die auf einen Tk-Canvas zeichnen (Mischpult, DJ-Menü …).

Die Tests zeichnen auf die Attrappe (tests/canvas_attrappe.py). Wie groß ein Text wirklich wird, weiß nur das echte
Tk – das misst ein Hilfsprozess (tests/lesbar_mess.py) unter Xvfb mit 96 dpi und den echten Schriften (Audiowide wie
am Zynthian, DejaVu Sans). Gefunden wird:
  • Text überlappt Text (sichtbar, nicht verdeckt, kein gewollter Schatten)
  • Text ragt aus seinem Feld (der kleinsten gefüllten Fläche, in der er steht)
  • Text ragt aus dem Bild
Ohne Tk/Xvfb (z. B. auf GitHub ohne Pakete) meldet verfuegbar() False – dann wird die Prüfung übersprungen.
"""
import atexit
import json
import os
import shutil
import subprocess
import sys
import time

HIER = os.path.dirname(os.path.abspath(__file__))
_mess = {"proz": None, "xvfb": None, "cache": {}}
TOLERANZ = 2          # Pixel: so viel darf ein Text über sein Feld hinaus, ohne dass es auffällt


def _python():
    """Ein Python mit tkinter (das System-Python hat es meist, ein eigenes in /usr/local oft nicht)."""
    for p in (sys.executable, "/usr/bin/python3", "/usr/bin/python3.12", "/usr/bin/python3.11"):
        if p and subprocess.call([p, "-I", "-c", "import tkinter"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
            return p
    return sys.executable


def verfuegbar():
    return bool(shutil.which("Xvfb")) and subprocess.call([_python(), "-I", "-c", "import tkinter"],
                                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0


def _schrift_einrichten():
    """Audiowide (die Schrift am Zynthian) liegt in tests/schriften – fehlt sie dem System (z. B. auf GitHub),
    wird sie für den Benutzer eingetragen, damit Tk wirklich mit ihr misst."""
    try:
        if b"Audiowide" in subprocess.run(["fc-list"], capture_output=True, timeout=20).stdout:
            return
        ziel = os.path.expanduser("~/.local/share/fonts")
        os.makedirs(ziel, exist_ok=True)
        shutil.copy(os.path.join(HIER, "schriften", "Audiowide-Regular.ttf"), ziel)
        subprocess.run(["fc-cache", "-f", ziel], capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        pass


def _starten():
    if _mess["proz"] and _mess["proz"].poll() is None:
        return
    _schrift_einrichten()
    anzeige = ":97"
    _mess["xvfb"] = subprocess.Popen(["Xvfb", anzeige, "-screen", "0", "1280x800x24", "-dpi", "96", "-nolisten", "tcp"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.8)
    _mess["proz"] = subprocess.Popen([_python(), "-I", os.path.join(HIER, "lesbar_mess.py")],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                     env=dict(os.environ, DISPLAY=anzeige))


def _stoppen():
    for k in ("proz", "xvfb"):
        p = _mess.get(k)
        if p and p.poll() is None:
            p.kill()


atexit.register(_stoppen)        # beim Laden anmelden: läuft so nach den Berichten, die sich später anmelden


def messen(texte, W, H):
    """bbox für [(x, y, text, font, anchor, width)] – mit Zwischenspeicher."""
    _starten()
    offen = [t for t in texte if json.dumps(t, default=str) not in _mess["cache"]]
    if offen:
        _mess["proz"].stdin.write(json.dumps({"W": W, "H": H, "texte": offen}, default=str) + "\n")
        _mess["proz"].stdin.flush()
        antwort = json.loads(_mess["proz"].stdout.readline())
        if isinstance(antwort, dict):
            raise RuntimeError(antwort.get("fehler"))
        for t, b in zip(offen, antwort):
            _mess["cache"][json.dumps(t, default=str)] = b
    return [_mess["cache"][json.dumps(t, default=str)] for t in texte]


def _flaeche_bbox(art, p):
    if art in ("rect", "oval"):
        x0, y0, x1, y1 = p
        return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)
    if art == "poly":
        xs, ys = p[0::2], p[1::2]
        return min(xs), min(ys), max(xs), max(ys)
    return None


def _gefuellt(kw):
    f = kw.get("fill")
    return bool(f) and f not in ("", "none") and kw.get("state") != "hidden" and not kw.get("stipple")


def pruefen(cv, name=""):
    """Liste der Probleme auf dem Canvas: (art, name, text, detail)."""
    W, H = cv.W, cv.H
    elemente = []                                  # (reihenfolge, art, daten)
    texte = []
    for rang, i in enumerate(cv.order):
        t = cv.items.get(i)
        if isinstance(t, tuple):
            _, x, y, text, font, fill, anchor, width, state = t
            if state == "hidden" or not str(text).strip() or fill in ("", "none"):
                continue
            texte.append((rang, (x, y, str(text), list(font) if isinstance(font, tuple) else font, anchor, width), fill))
        elif isinstance(t, list) and t[0] == "S":
            b = _flaeche_bbox(t[1], t[2])
            if b and _gefuellt(t[3]):
                elemente.append((rang, b))
    if not texte:
        return []
    boxen = messen([t[1] for t in texte], W, H)
    probleme = []
    sichtbar = []
    for (rang, (x, y, text, font, anchor, width), fill), b in zip(texte, boxen):
        if not b:
            continue
        x0, y0, x1, y1 = b
        # Tk' bbox hat 1–2 px Rand; Unterlängen/Oberlängen sind drin
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        # verdeckt? (eine später gezeichnete gefüllte Fläche liegt über der Textmitte)
        spaeter = [f for r, f in elemente if r > rang and f[0] < x1 - 2 and f[2] > x0 + 2 and f[1] < y1 - 2 and f[3] > y0 + 2]
        if any(f[0] <= x0 + 2 and f[1] <= y0 + 2 and f[2] >= x1 - 2 and f[3] >= y1 - 2 for f in spaeter):
            continue                                # ganz verdeckt (z. B. unter einem Fenster) – sieht man nicht

        kurz = text.replace("\n", " ⏎ ")[:60]
        if x0 < -TOLERANZ or y0 < -TOLERANZ or x1 > W + TOLERANZ or y1 > H + TOLERANZ:
            probleme.append(("aus dem Bild", name, kurz, f"bbox {b}"))
        # Feld: die oberste gefüllte Fläche direkt unter dem Text (zuletzt davor gezeichnet, enthält die Textmitte,
        # nicht das ganze Bild, nicht kleiner als der halbe Text – Balken/Striche im Feld zählen nicht)
        tf = max(1, (x1 - x0) * (y1 - y0))
        felder = [(r, f) for r, f in elemente if r < rang and f[0] <= mx <= f[2] and f[1] <= my <= f[3]
                  and (f[2] - f[0]) * (f[3] - f[1]) < W * H * 0.6 and (f[2] - f[0]) * (f[3] - f[1]) >= tf * 0.5 and (f[3] - f[1]) >= (y1 - y0) * 0.8]
        if felder:
            f = max(felder)[1]
            raus = max(f[0] - x0, x1 - f[2], f[1] - y0, y1 - f[3])
            if raus > TOLERANZ + 1:
                probleme.append(("ragt aus dem Feld", name, kurz, f"{raus:.0f} px · Feld {tuple(round(v) for v in f)}"))
        sichtbar.append((text, b, x, y, rang))
    for i in range(len(sichtbar)):
        t1, b1, xa, ya, ra = sichtbar[i]
        for j in range(i + 1, len(sichtbar)):
            t2, b2, xb, yb, rb = sichtbar[j]
            if t1 == t2 and abs(xa - xb) < 4 and abs(ya - yb) < 4:
                continue                            # Schatten/Glanz: derselbe Text fast an derselben Stelle
            w = min(b1[2], b2[2]) - max(b1[0], b2[0]) - 2      # bbox hat je 1 px Rand
            h = min(b1[3], b2[3]) - max(b1[1], b2[1]) - 2
            if w > 2 and h > 1:
                # liegt zwischen beiden eine gefüllte Fläche über der Überschneidung, ist der untere Text dort verdeckt
                ux0, uy0 = max(b1[0], b2[0]) + 1, max(b1[1], b2[1]) + 1
                ux1, uy1 = min(b1[2], b2[2]) - 1, min(b1[3], b2[3]) - 1
                lo, hi = min(ra, rb), max(ra, rb)
                if any(lo < r < hi and f[0] <= ux0 and f[1] <= uy0 and f[2] >= ux1 and f[3] >= uy1 for r, f in elemente):
                    continue
                probleme.append(("Text über Text", name, t1.replace("\n", " ⏎ ")[:40] + "  ✕  " + t2.replace("\n", " ⏎ ")[:40],
                                 f"{w:.0f}×{h:.0f} px"))
    return probleme


def schnappschuss(cv):
    """Alle sichtbaren Elemente des Canvas in Zeichen-Reihenfolge (für zeichnen())."""
    out = []
    for i in cv.order:
        t = cv.items.get(i)
        if isinstance(t, tuple):
            if t[8] != "hidden":
                out.append(["T", t[1], t[2], str(t[3]), list(t[4]) if isinstance(t[4], tuple) else t[4], t[5], t[6], t[7]])
        elif isinstance(t, list) and t[0] == "S" and t[3].get("state") != "hidden":
            out.append(["S", t[1], list(t[2]), {k: v for k, v in t[3].items() if isinstance(v, (str, int, float, list, tuple))}])
    return out


def zeichnen(elemente, W, H, pfad):
    """Ein Bild mit dem echten Tk nachzeichnen und als PNG speichern."""
    _starten()
    _mess["proz"].stdin.write(json.dumps({"bild": pfad, "W": W, "H": H, "elemente": elemente}, default=str) + "\n")
    _mess["proz"].stdin.flush()
    return json.loads(_mess["proz"].stdout.readline()) == "ok"


class Sammler:
    """Probleme über viele Bilder sammeln, gleiche nur einmal – je Seite ein Bild zum Anschauen."""

    def __init__(self):
        self.probleme = {}
        self.gesehen = set()
        self.bilder = {}

    def bild(self, cv, name):
        sig = (name, hash(tuple(sorted(str(v) for v in cv.items.values() if isinstance(v, tuple)))))
        if sig in self.gesehen:
            return
        self.gesehen.add(sig)
        if os.environ.get("ZS_LESBAR_ALLE"):            # je Seite ein Bild, auch ohne Fund (zum Anschauen)
            self.bilder.setdefault(name, (schnappschuss(cv), cv.W, cv.H))
        for p in pruefen(cv, name):
            if (p[0], p[1], p[2]) not in self.probleme:
                self.probleme[(p[0], p[1], p[2])] = p
                self.bilder.setdefault(name, (schnappschuss(cv), cv.W, cv.H))

    def bilder_speichern(self, ordner):
        os.makedirs(ordner, exist_ok=True)
        for name, (el, W, H) in self.bilder.items():
            zeichnen(el, W, H, os.path.join(ordner, "".join(c if c.isalnum() or c in "-_=" else "_" for c in name)[:80] + ".png"))

    def bericht(self, datei=None):
        liste = sorted(self.probleme.values(), key=lambda p: (p[1], p[0], p[2]))
        if datei:
            with open(datei, "w", encoding="utf-8") as f:
                json.dump(liste, f, ensure_ascii=False, indent=1)
        return liste


def menue_einhaengen(modul):
    """Für die DJ-Menü-Tests: mit ZS_LESBAR=bericht.json wird jedes gezeichnete Bild des Menüs geprüft
    (ZS_LESBAR_BILDER=ordner speichert je Seite ein Bild). Der Bericht entsteht beim Beenden."""
    if not os.environ.get("ZS_LESBAR") or not verfuegbar():
        return None
    s = Sammler()
    alt = modul.Menue.zeichnen

    def zeichnen(self):
        alt(self)
        try:
            s.bild(self.cv, "dj " + str(self.seite))
        except Exception as e:
            print("Lesbarkeit:", e)
    modul.Menue.zeichnen = zeichnen

    def ende():
        liste = s.bericht(os.environ["ZS_LESBAR"])
        if os.environ.get("ZS_LESBAR_BILDER"):
            s.bilder_speichern(os.environ["ZS_LESBAR_BILDER"])
        print(f"Lesbarkeit: {len(liste)} Stellen → {os.environ['ZS_LESBAR']}")
    atexit.register(ende)
    return s
