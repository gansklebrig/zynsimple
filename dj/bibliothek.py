# -*- coding: utf-8 -*-
"""
ZynSimple DJ-Pult – Musik am Handy suchen und ins Deck laden.

Gesucht wird direkt in der Mixxx-Bibliothek (nur lesend, Mixxx darf dabei laufen).
Laden: der Titel wird in Mixxx' Suchfeld getippt und dann über das Mapping „Zynthian V5 (ZynSimple)“
ins Deck geladen (CC 112 = Bereich wählen, CC 113 = Deck 1/2). Genutzt von dj-web.py (DJ-Modus).
"""
import os
import re
import sqlite3
import subprocess
import time

DATEN = "/zynthian/zynthian-my-data/dj"
DB = os.path.join(DATEN, ".mixxx", "mixxxdb.sqlite")
TONARTEN = ["", "C", "D♭", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "H",
            "Cm", "C♯m", "Dm", "E♭m", "Em", "Fm", "F♯m", "Gm", "G♯m", "Am", "B♭m", "Hm"]


def _db():
    if not os.path.exists(DB):
        raise RuntimeError("Noch keine Bibliothek – das DJ-Pult einmal starten, dann ist sie da")
    return sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=3)


def woerter(text):
    """Suchwörter ohne Zeichen, die Mixxx' Suche anders versteht (- am Anfang, „:“, Anführungszeichen)."""
    return [w for w in re.findall(r"[^\W_]+(?:'[^\W_]+)?", str(text or ""), re.U) if w][:8]


def suche(q="", favoriten=False, limit=60, sortierung="sterne", buchstabe=None, start=0):
    """sortierung: „sterne“ (Favoriten zuerst), „neu“ (zuletzt dazugekommen), „az“ (Künstler A–Z).
    buchstabe: nur Künstler (bzw. Titel ohne Künstler), die mit diesem Buchstaben beginnen („#“ = Ziffern/Zeichen)."""
    w = woerter(q)
    wo = " WHERE l.mixxx_deleted = 0 AND IFNULL(t.fs_deleted, 0) = 0"
    args = []
    for x in w:
        wo += (" AND (IFNULL(l.artist,'') || ' ' || IFNULL(l.title,'') || ' ' || IFNULL(l.album,'') || ' ' || "
               "IFNULL(t.filename,'')) LIKE ?")
        args.append(f"%{x}%")
    if favoriten:
        wo += " AND l.rating >= 4"
    name = "UPPER(COALESCE(NULLIF(TRIM(l.artist),''), NULLIF(TRIM(l.title),''), t.filename))"
    if buchstabe == "#":
        wo += f" AND SUBSTR({name}, 1, 1) NOT BETWEEN 'A' AND 'Z'"
    elif buchstabe:
        wo += f" AND SUBSTR({name}, 1, 1) = ?"
        args.append(str(buchstabe)[:1].upper())
    ordnung = {"neu": "l.datetime_added DESC, l.id DESC",
               "az": f"{name}, l.album COLLATE NOCASE, l.tracknumber, l.title COLLATE NOCASE"}.get(
        sortierung, "l.rating DESC, l.artist COLLATE NOCASE, l.title COLLATE NOCASE")
    von = " FROM library l JOIN track_locations t ON l.location = t.id"
    sql = ("SELECT l.id, l.artist, l.title, l.bpm, l.key_id, l.key, l.rating, l.duration, t.filename" + von + wo +
           f" ORDER BY {ordnung} LIMIT ? OFFSET ?")
    con = _db()
    try:
        try:
            rows = con.execute(sql, args + [int(limit), int(start)]).fetchall()
        except sqlite3.OperationalError:          # ältere Bibliothek ohne Spalte (tracknumber/datetime_added)
            sql = sql.replace(", l.tracknumber", "").replace("l.datetime_added DESC, ", "")
            rows = con.execute(sql, args + [int(limit), int(start)]).fetchall()
        treffer = con.execute("SELECT COUNT(*)" + von + wo, args).fetchone()[0]
        gesamt = con.execute("SELECT COUNT(*) FROM library WHERE mixxx_deleted = 0").fetchone()[0]
    finally:
        con.close()
    out = []
    for tid, artist, title, bpm, key_id, key, rating, dauer, datei in rows:
        if not title:
            title = os.path.splitext(datei or "")[0]
        ton = TONARTEN[key_id] if isinstance(key_id, int) and 0 < key_id < len(TONARTEN) else (key or "")
        out.append({"id": tid, "artist": artist or "", "title": title or "", "bpm": round(bpm or 0, 1),
                    "tonart": ton, "key_id": key_id if isinstance(key_id, int) else 0,
                    "sterne": int(rating or 0), "dauer": int(dauer or 0)})
    return {"titel": out, "gesamt": gesamt, "treffer": treffer}


def _x_env():
    env = dict(os.environ)
    env.setdefault("DISPLAY", ":0")
    xa = os.path.join(DATEN, ".Xauthority")
    if "XAUTHORITY" not in env and os.path.exists(xa):
        env["XAUTHORITY"] = xa
    return env


def _x_fokus():
    """Mixxx' Hauptfenster bekommt die Tastatur. Mixxx öffnet daneben winzige eigene Fenster (Pegelanzeigen, 6 × 110 Pixel) – bis
    11.81 nahmen wir „das zuletzt angelegte“, also so eins: dann landete der Suchtext nicht im Suchfeld, sondern als
    Tastenkürzel in Mixxx, und es wurde ein falscher Titel geladen. Darum: das größte (x11.haupt_aus)."""
    import x11
    f = x11.mixxx_haupt()
    if f:
        x11.x11().fokus_setzen(f["id"])
    return f


def _xdo(*args):
    try:
        return subprocess.call(["xdotool"] + list(args), env=_x_env(), stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=4)
    except subprocess.TimeoutExpired:
        return 1


# ---------------------------------------------------------------------------------------------
# Laden über Mixxx' Suchfeld – EIN Weg für 📁 Ordner, 🎯 Passt als Nächstes, Playlists und das Handy
# ---------------------------------------------------------------------------------------------
DECKS = "/run/zynsimple-decks.json"            # schreibt der DJ-Helfer: was in den Decks liegt (Länge, Stelle, Play)
SUCH_SPERRE = "/run/zynsimple-dj-suche.lock"   # nie zwei zugleich tippen (Handy und Menü)
FOKUS = "/run/zynsimple-dj-fokus"              # schreibt der DJ-Helfer: „1 <Zeit>“ Suchfeld, „3 <Zeit>“ Titelliste hat die Tastatur


class Sperre:
    def __enter__(self):
        self.f = None
        try:
            import fcntl
            self.f = open(SUCH_SPERRE, "w")
            for _ in range(80):
                try:
                    fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    time.sleep(0.1)
        except OSError:
            pass
        return self

    def __exit__(self, *_):
        if self.f:
            self.f.close()
        return False


def _fokus_warten(wert, ab, sek, schlaf, notfalls):
    """Warten, bis Mixxx meldet, dass Bereich `wert` die Tastatur hat (seit `ab`). Meldet es gar nichts, reicht `notfalls`."""
    if not os.path.exists(FOKUS):
        schlaf(notfalls)
        return False
    ende = time.monotonic() + sek
    while time.monotonic() < ende:
        try:
            with open(FOKUS) as f:
                w, t = f.read().split()
            if int(float(w)) == wert and float(t) >= ab - 0.002:
                return True
        except (OSError, ValueError):
            pass
        schlaf(0.01)
    return False


def suchen(text, senden, schlaf=time.sleep, xdo=None):
    """Text in Mixxx' Suchfeld tippen ("" = leeren), danach hat die Titelliste die Tastatur – und die Suche ist gerechnet.
    Kein festes Warten: Mixxx meldet selbst, wann das Suchfeld bereit ist und wann die Liste. Bis 11.81 warteten wir geschätzte
    Zeiten; war Mixxx gerade beschäftigt (große Bibliothek, Titel lädt), fehlte der Anfang des Suchtexts."""
    xdo = xdo or _xdo
    _x_fokus()
    schlaf(0.03)
    t0 = time.time()
    senden(112, 1)
    _fokus_warten(1, t0, 3.0, schlaf, 0.3)
    if text:
        xdo("key", "--clearmodifiers", "ctrl+a")
        ok = xdo("type", "--delay", "4", text) == 0
        xdo("key", "--clearmodifiers", "Delete")     # Mixxx ergänzt aus dem Suchverlauf („id:12“ → „id:12 | id:4“): weg damit
    else:
        ok = xdo("key", "--clearmodifiers", "ctrl+a", "BackSpace") == 0
    t0 = time.time()
    xdo("key", "--clearmodifiers", "Escape")     # verlässt das Suchfeld – Mixxx rechnet die Suche dabei sofort (sonst erst nach 0,3 s)
    if not _fokus_warten(3, t0, 8.0, schlaf, 0.6):
        senden(112, 3)
    return ok


def _decks():
    try:
        import json
        with open(DECKS, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def titel_laden(tid, code, senden, schlaf=time.sleep, xdo=None):
    """Titel tid laden. code wie CC 113: 1/2 = Deck A/B, 11/12/13 = A/B/freies Deck, aber nie in ein laufendes. Danach wird
    nachgesehen, ob wirklich dieser Titel im Deck liegt (Länge) – wenn nicht, ein zweites Mal. → True/False"""
    soll = None
    try:
        con = _db()
        try:
            r = con.execute("SELECT duration FROM library WHERE id = ?", (int(tid),)).fetchone()
            soll = float(r[0]) if r and r[0] else None
        finally:
            con.close()
    except Exception:
        pass
    ziele = {1: ("d1",), 2: ("d2",)}.get(int(code) % 10, ("d1", "d2"))
    vorher = _decks()
    spielt = [z for z in ziele if (vorher.get(z) or {}).get("play")]
    pruefen = soll is not None and vorher and len(spielt) < len(ziele)
    for _ in range(2):
        if not suchen(f"id:{int(tid)}", senden, schlaf, xdo):
            return False
        t0 = time.time()
        senden(113, int(code))
        if not pruefen:
            schlaf(0.8)
            return True
        for _ in range(28):
            schlaf(0.1)
            d = _decks()
            if d.get("zeit", 0) > t0 + 0.25 and any(abs((d.get(z) or {}).get("dauer", -9) - soll) < 0.3 for z in ziele):
                return True
    return False


def ddj_neu():
    """Hängt ein DDJ dran, den Mixxx beim Start noch nicht gesehen hat? Den erkennt es nur mit einem Neustart."""
    try:
        with open("/run/zynsimple-dj-ddj-start", encoding="utf-8") as f:
            if f.read().strip() == "1":
                return False
        return "DDJ" in subprocess.run(["amidi", "-l"], capture_output=True, text=True, timeout=4).stdout.upper()
    except Exception:
        return False


def live_moeglich():
    """„USB-Stick neu einlesen“ ohne Mixxx-Neustart? Ja, sobald in einem Deck ein Titel liegt – dann darf nichts abbrechen."""
    d = _decks()
    return time.time() - d.get("zeit", 0) < 30 and any((d.get(k) or {}).get("dauer") for k in ("d1", "d2")) and not ddj_neu()


def neu_einlesen():
    """Mixxx liest seine Musik-Ordner neu ein, ohne Neustart – was läuft, läuft weiter (Kürzel des Mixxx-Menüs)."""
    with Sperre():
        return bool(_x_fokus()) and _xdo("key", "--clearmodifiers", "ctrl+shift+l") == 0


def quelle_zeigen(kiste, senden):
    """Titelliste auf eine Kiste beschränken (z. B. „♫ Abend“ = Playlist aus Bandcamp) – über das Suchfeld von Mixxx:
    crate:"Name". kiste = "" zeigt wieder alle Titel."""
    if subprocess.call(["which", "xdotool"], stdout=subprocess.DEVNULL) != 0:
        raise RuntimeError("xdotool fehlt – DJ-Pult einmal über die Einstellungen neu einrichten")
    with Sperre():
        suchen('crate:"' + kiste.replace('"', "") + '"' if kiste else "", senden)
    senden(112, 3)                     # zurück in die Liste: ▲ ▼ wählen darin
    return f"Titelliste: {kiste}" if kiste else "Titelliste: alle Titel"


def laden(track_id, deck, senden, fenster_zeigen=True):
    """Titel ins Deck 1 (A) oder 2 (B) laden. senden(cc, wert) schickt einen Befehl an das Mixxx-Mapping."""
    deck = 2 if int(deck) == 2 else 1
    con = _db()
    try:
        r = con.execute("SELECT l.artist, l.title, t.filename FROM library l JOIN track_locations t "
                        "ON l.location = t.id WHERE l.id = ?", (int(track_id),)).fetchone()
    finally:
        con.close()
    if not r:
        raise RuntimeError("Titel nicht (mehr) in der Bibliothek")
    artist, title, datei = r
    if subprocess.call(["which", "xdotool"], stdout=subprocess.DEVNULL) != 0:
        raise RuntimeError("xdotool fehlt – DJ-Pult einmal über die Einstellungen neu einrichten")
    with Sperre():                         # über die Nummer des Titels – mit „Interpret Titel“ kam bei Dubletten der falsche
        ok = titel_laden(track_id, deck, senden)
        suchen("", senden)                 # Suche wieder leeren, damit die Bibliothek wie vorher aussieht
        senden(112, 3)
    if not ok:
        raise RuntimeError("Mixxx hat den Titel nicht geladen – bitte noch einmal")
    name = f"{artist} – {title}" if artist else (title or datei)
    return f"„{name}“ → Deck {'A' if deck == 1 else 'B'}"
