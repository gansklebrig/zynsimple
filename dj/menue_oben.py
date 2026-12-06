# -*- coding: utf-8 -*-
"""
DJ-Pult: oben im DJ-Menü (☰ und alle seine Seiten – dort sind keine Tracks zu sehen) die gemeinsame
„Was spielt gerade“-Leiste aus zyngemeinsam.zustand und darunter je laufendem Deck ein Fortschrittsbalken:

    [▶] [128] [TR-8S · Takt kommt] [Handpan → Streichfett] [Ton] [23 % 52 °C] [🔓]        F1: Pad-Effekt 1 …
    A  Interpret – Titel  ▰▰▰▰▰▰▰▱▱▱  −1:23        B  Interpret – Titel  ▰▰▱▱▱▱▱▱▱▱  −4:10

- Kurz vor dem Ende (Einstellung „Lied-Ende blinkt rot“, Standard 30 s) blinkt der Balken rot.
- In der Trackansicht (Mixxx ohne Menü) bleibt alles wie bisher – dieses Bild gibt es nur im Menü.
- Daten wie beim DJ-Helfer: das Mixxx-Mapping meldet jede Sekunde Länge, Stelle, Play und Tempo beider Decks
  (/run/zynsimple-decks.json, schreibt der DJ-Helfer); dazwischen läuft die Stelle im Bild weiter. Den Titel sucht ein
  Hintergrund-Faden einmal je Lied in der Mixxx-Bibliothek (über Länge und Tempo, nur lesen) – nie im Tk-Faden.
- Flüssig: alle Elemente entstehen einmal; danach ändern sich nur Text, Farbe und Länge (itemconfig/coords).
- Rechts oben das Tasten-Echo: was eine Taste im Menü gerade in Mixxx ausgelöst hat (gut 1 s).
Farben: Glut (Gold, Grün, Rot …) – kein Blau.
"""
import json
import os
import threading
import time

try:
    import textpassen                     # Texte gemessen kürzen (liegt daneben im dj-Ordner)
except Exception:                         # pragma: no cover
    textpassen = None

DECKS = os.environ.get("ZS_DECKS", "/run/zynsimple-decks.json")
DB = os.environ.get("ZS_DJ_DB", "/zynthian/zynthian-my-data/dj/.mixxx/mixxxdb.sqlite")
ENDE_STANDARD = 30
LEISTE_H = 52               # bei 480 px Bildhöhe (wie zyngemeinsam.zustand.HOEHE)
DECK_H = 28
ECHO_S = 1.3

BG, KARTE, LINIE, GOLD, GOLD2, CHAMP, TX2 = "#0b0908", "#1f1915", "#3a2e22", "#e8b04a", "#ffd98a", "#f3e9d8", "#a69a8a"
ROT, ROT_DUNKEL, GRUEN, GELB, VIOLETT = "#e5484d", "#4a1416", "#3dd68c", "#f5d90a", "#b04ad0"
FARBE = {"gruen": GRUEN, "rot": ROT, "gelb": GELB, "gold": GOLD, "violett": VIOLETT, "matt": TX2, "text": CHAMP,
         "glut": "#f2a33a", "orange": "#ff9000", "aus": "#3a2e24"}


def hoehe(bild_h):
    """Platz, den das Bild oben braucht (Leiste + Deck-Zeile), auf die Bildhöhe umgerechnet."""
    return int(round((LEISTE_H + DECK_H) * max(1.0, bild_h / 480.0)))


def zeit_text(sek):
    sek = max(0, int(round(sek)))
    return f"−{sek // 60}:{sek % 60:02d}"


def decks_lesen(pfad=DECKS):
    """Der letzte Stand der Decks (kleine Datei in /run) – None, wenn es keinen gibt."""
    try:
        with open(pfad, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def deck_stand(d, jetzt=None, ende_s=ENDE_STANDARD, titel=None):
    """Aus dem Stand der Decks die Balken: [{"deck": "A"|"B", "nr", "titel", "anteil" 0…1, "rest" s, "rest_text",
    "spielt", "ende"}] – nur Decks, die gerade laufen. Die Stelle läuft seit der letzten Meldung weiter (höchstens 5 s).
    titel: Funktion (dauer, bpm) → Text oder None."""
    if not d:
        return []
    jetzt = time.time() if jetzt is None else jetzt
    alter = jetzt - float(d.get("zeit", 0) or 0)
    if alter > 30:                                   # Mixxx meldet nichts mehr: nichts behaupten
        return []
    erg = []
    for nr, name in ((1, "A"), (2, "B")):
        x = d.get(f"d{nr}")
        if not isinstance(x, dict) or not x.get("play"):
            continue
        dauer = float(x.get("dauer") or 0)
        if dauer <= 0:
            continue
        pos = float(x.get("pos") or 0) + max(0.0, min(5.0, alter)) / dauer
        pos = max(0.0, min(1.0, pos))
        rest = dauer * (1.0 - pos)
        t = titel(dauer, float(x.get("bpm") or 0)) if titel else None
        erg.append({"deck": name, "nr": nr, "titel": t or f"Deck {name}", "anteil": pos, "rest": rest,
                    "rest_text": zeit_text(rest), "spielt": True, "ende": bool(ende_s) and rest <= float(ende_s)})
    return erg


def blink_an(jetzt=None):
    """Blinktakt (2 × je Sekunde) für den roten Balken in der Endphase."""
    jetzt = time.monotonic() if jetzt is None else jetzt
    return int(jetzt * 4) % 2 == 0


class TitelSucher:
    """Titel zu (Länge, Tempo) aus der Mixxx-Bibliothek – im Hintergrund, einmal je Lied, nie wartend."""

    def __init__(self, db=DB):
        self.db = db
        self.bekannt = {}           # (dauer auf 0,1 s) → Text oder ""
        self.laeuft = False

    def __call__(self, dauer, bpm):
        k = round(float(dauer), 1)
        if k in self.bekannt:
            return self.bekannt[k] or None
        if not self.laeuft:
            self.laeuft = True
            threading.Thread(target=self._suchen_faden, args=(k, dauer, bpm), daemon=True).start()
        return None

    def _suchen_faden(self, k, dauer, bpm):
        text = ""
        try:
            import sqlite3
            con = sqlite3.connect(f"file:{self.db}?mode=ro", uri=True, timeout=2)
            try:
                rows = con.execute("SELECT artist, title, bpm FROM library WHERE mixxx_deleted = 0 AND ABS(duration - ?) < 0.3",
                                   (float(dauer),)).fetchall()
            finally:
                con.close()
            if rows:
                rows.sort(key=lambda r: abs((r[2] or 0) - (bpm or 0)))
                a, t = (rows[0][0] or "").strip(), (rows[0][1] or "").strip()
                text = f"{a} – {t}" if a and t else (t or a)
        except Exception:
            text = ""
        self.bekannt[k] = text
        if len(self.bekannt) > 200:
            self.bekannt.pop(next(iter(self.bekannt)))
        self.laeuft = False


def _kurz(text, n):
    text = str(text or "")
    return text if len(text) <= n else text[:max(1, n - 1)] + "…"


class Oben:
    """Leiste + Deck-Balken auf einer eigenen Leinwand (cv) oben über dem Menü."""

    FELDER = ("start", "tempo", "takt", "midi", "ton", "last", "schloss")
    BREITE = {"start": 0.06, "tempo": 0.08, "takt": 0.16, "midi": 0.22, "ton": 0.08, "last": 0.09, "schloss": 0.05}

    def __init__(self, cv, W, H_bild, zustand=None, decks=decks_lesen, titel=None, ende_s=None, uhr=None, wanduhr=None):
        self.cv, self.W = cv, W
        self.f = max(1.0, H_bild / 480.0)
        self.lh = int(round(LEISTE_H * self.f))
        self.dh = int(round(DECK_H * self.f))
        self.zustand = zustand            # zyngemeinsam.zustand oder None (dann nur die Decks)
        self.decks = decks
        self.titel = titel if titel is not None else TitelSucher()
        self.ende_s = ende_s or (lambda: ENDE_STANDARD)
        self.uhr = uhr or time.monotonic
        self.wanduhr = wanduhr or time.time
        self.stand = {}                   # Element → zuletzt gesetzte Werte (nur Änderungen gehen an Tk)
        self.echo_bis = 0.0
        self.letzt_leiste = -99.0
        self.letzt_decks = -99.0
        self._d = None
        self._ende = (ENDE_STANDARD, -99.0)
        self._bauen()

    # ---- einmal anlegen ----
    def _bauen(self):
        cv, W, lh = self.cv, self.W, self.lh
        s = int(11 * self.f)
        self.el = {}
        self.schrift = {}
        cv.create_rectangle(0, 0, W, lh + self.dh, fill=BG, outline="")
        cv.create_line(6, lh + self.dh - 1, W - 6, lh + self.dh - 1, fill=LINIE)
        x, pad = 4, 4
        y1, y2 = pad, lh - pad
        ym = (y1 + y2) / 2
        for name in self.FELDER:
            w = W * self.BREITE[name]
            r = cv.create_rectangle(x, y1, x + w - pad, y2, fill=KARTE, outline=LINIE)
            t = cv.create_text(x + (w - pad) / 2, ym - (lh * 0.13 if name in ("takt", "last") else 0), text="",
                               font=("DejaVu Sans", s + (5 if name in ("start", "tempo") else 0), "bold"), fill=CHAMP)
            u = cv.create_text(x + (w - pad) / 2, ym + lh * 0.2, text="", font=("DejaVu Sans", max(7, s - 3)), fill=TX2)
            self.el[name] = (r, t, u, w - pad)
            self.schrift[t] = ("DejaVu Sans", s + (5 if name in ("start", "tempo") else 0), "bold")
            self.schrift[u] = ("DejaVu Sans", max(7, s - 3))
            x += w
        # Tasten-Echo rechts oben
        self.echo_r = cv.create_rectangle(x, y1, W - pad, y2, fill=BG, outline=BG)
        self.echo_t = cv.create_text((x + W - pad) / 2, ym, text="", font=("DejaVu Sans", max(8, s - 1)), fill=GOLD2,
                                     width=W - pad - x - 8)
        self.echo_x = (x, W - pad)
        self.schrift[self.echo_t] = ("DejaVu Sans", max(8, s - 1))
        # Deck-Zeile: je Deck Kennbuchstabe, Titel, Balken, Restzeit
        yd0, yd1 = lh + 3, lh + self.dh - 4
        self.decks_el = []
        halb = W / 2
        for k in range(2):
            x0 = 8 + k * halb
            kb = cv.create_text(x0, (yd0 + yd1) / 2, anchor="w", text="", font=("DejaVu Sans", s + 1, "bold"), fill=GELB)
            ti = cv.create_text(x0 + 18 * self.f, (yd0 + yd1) / 2, anchor="w", text="", font=("DejaVu Sans", max(8, s - 2)),
                                fill=CHAMP)
            bx0, bx1 = x0 + halb * 0.47, x0 + halb * 0.82
            bg = cv.create_rectangle(bx0, yd0 + 4, bx1, yd1 - 4, fill="", outline="")
            fi = cv.create_rectangle(bx0, yd0 + 4, bx0, yd1 - 4, fill="", outline="")
            re = cv.create_text(x0 + halb - 14, (yd0 + yd1) / 2, anchor="e", text="", font=("DejaVu Sans", s, "bold"),
                                fill=CHAMP)
            self.decks_el.append({"kb": kb, "ti": ti, "bg": bg, "fi": fi, "re": re, "bx": (bx0, bx1, yd0 + 4, yd1 - 4),
                                  "titel_n": int((bx0 - x0 - 22 * self.f) / (6.2 * self.f)),
                                  "titel_b": bx0 - (x0 + 18 * self.f) - 8})
            self.schrift[ti] = ("DejaVu Sans", max(8, s - 2))
        self.leer = cv.create_text(W / 2, (yd0 + yd1) / 2, text="", font=("DejaVu Sans", max(8, s - 2)), fill=TX2)

    # ---- nur Änderungen ----
    def _passt(self, item, text, breite, zeilen=1):
        """Text gemessen auf die Breite kürzen (None = ohne Messung, dann zählt die alte Schätzung)."""
        if textpassen is None or not text or item not in self.schrift:
            return None
        try:
            return textpassen.passend(self.cv, text, breite, self.schrift[item], zeilen)
        except Exception:
            return None

    def _cfg(self, item, **kw):
        alt = self.stand.get(item)
        if alt == kw:
            return False
        self.stand[item] = dict(kw)
        self.cv.itemconfig(item, **kw)
        return True

    def _coords(self, item, *p):
        p = tuple(round(float(x), 1) for x in p)
        if self.stand.get(("c", item)) == p:
            return False
        self.stand[("c", item)] = p
        self.cv.coords(item, *p)
        return True

    def echo(self, text):
        """Tasten-Echo: kurz oben rechts, was die Taste gerade ausgelöst hat."""
        self.echo_bis = self.uhr() + ECHO_S
        self._cfg(self.echo_t, text=self._passt(self.echo_t, text, self.echo_x[1] - self.echo_x[0] - 8, 2) or _kurz(text, 60))
        self._cfg(self.echo_r, fill="#2a2014", outline=GOLD)

    def ende_sekunden(self):
        wert, t = self._ende
        if self.uhr() - t > 5:
            try:
                wert = int(self.ende_s())
            except Exception:
                wert = ENDE_STANDARD
            self._ende = (wert, self.uhr())
        return wert

    def takt(self):
        """Im Tk-Takt (~4 × je Sekunde) aufrufen. Liest höchstens 1 × je Sekunde Dateien."""
        j = self.uhr()
        if j - self.letzt_decks >= 1.0:
            self.letzt_decks = j
            self._d = self.decks()
        stand = deck_stand(self._d, self.wanduhr(), self.ende_sekunden(), self.titel)
        if self.zustand is not None and j - self.letzt_leiste >= 1.0:
            self.letzt_leiste = j
            self._leiste(stand)
        self._decks_zeichnen(stand, j)
        if self.echo_bis and j > self.echo_bis:
            self.echo_bis = 0.0
            self._cfg(self.echo_t, text="")
            self._cfg(self.echo_r, fill=BG, outline=BG)
        return stand

    def _leiste(self, stand):
        z = self.zustand
        try:
            z.melden("spielt", bool(stand))
            bpm = next((float(self._d.get(f"d{s['nr']}", {}).get("bpm") or 0) for s in stand), 0.0) if self._d else 0.0
            z.melden("tempo", bpm or None)
            felder = {f["feld"]: f for f in z.zustand("DJ-Pult")}
        except Exception:
            return
        for name in self.FELDER:
            r, t, u, w = self.el[name]
            f = felder.get(name)
            if f is None:
                self._cfg(t, text="")
                self._cfg(u, text="")
                continue
            farbe = FARBE.get(f.get("farbe"), CHAMP)
            text, unter = f.get("text", ""), f.get("unter", "")
            if name == "start":
                text = "▶" if f.get("wert") else "■"
            n = max(3, int(w / (7.5 * self.f)))
            self._cfg(t, text=self._passt(t, text, w - 6) or _kurz(text, n), fill=farbe if name != "tempo" else GOLD2)
            self._cfg(u, text=self._passt(u, unter, w - 6) or _kurz(unter, n + 4))
            rot = f.get("wichtig", 0) >= 3
            self._cfg(r, fill=ROT_DUNKEL if rot else KARTE, outline=ROT if rot else (GRUEN if name == "start" and f.get("wert")
                                                                                  else LINIE))

    def _decks_zeichnen(self, stand, j):
        blink = blink_an(j)
        for k, el in enumerate(self.decks_el):
            s = next((x for x in stand if x["nr"] == k + 1), None)
            bx0, bx1, by0, by1 = el["bx"]
            if s is None:
                for key in ("kb", "ti", "re"):
                    self._cfg(el[key], text="")
                self._cfg(el["bg"], fill="", outline="")
                self._cfg(el["fi"], fill="", outline="")
                continue
            farbe = (ROT if blink else ROT_DUNKEL) if s["ende"] else GOLD
            self._cfg(el["kb"], text=s["deck"], fill=ROT if s["ende"] else GELB)
            self._cfg(el["ti"], text=self._passt(el["ti"], s["titel"], el["titel_b"]) or _kurz(s["titel"], el["titel_n"]))
            self._cfg(el["re"], text=s["rest_text"], fill=ROT if s["ende"] else CHAMP)
            self._cfg(el["bg"], fill=KARTE, outline=ROT if s["ende"] else LINIE)
            self._coords(el["fi"], bx0, by0, bx0 + (bx1 - bx0) * s["anteil"], by1)
            self._cfg(el["fi"], fill=farbe, outline="")
        self._cfg(self.leer, text="" if stand else "kein Deck läuft – die Decks stehen in Mixxx")
