#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DJ-Pult: 🎯 Passt als Nächstes – zum laufenden Titel passende Titel aus der Bibliothek (für alle, die unsicher sind).

Bezug: der laufende Titel (laufen beide Decks, das mit mehr Restzeit – das neue nach einem Übergang). Erkannt über
Länge und Tempo aus /run/zynsimple-decks.json (wie die Wiederaufnahme nach einem Absturz, dj-wiederauf.py).
Passt:
  · Tonart nach dem Camelot-Rad: gleich · Nachbar (±1, gleicher Buchstabe) · Dur/Moll (gleiche Zahl)
  · Tempo höchstens ±6 % weg – auch halbes oder doppeltes Tempo
  · noch nicht gespielt geht vor (Mixxx' „played“ dieser Sitzung), gute Bewertung hilft ein wenig
Sparsam: gerechnet wird nur beim Öffnen der Seite – eine einzige Abfrage, die die Datenbank schon auf passende Tonarten
und Tempi eingrenzt –, danach 60 s aus dem Zwischenspeicher. Nichts läuft im Hintergrund.
"""
import json
import os
import sqlite3
import time

DATEN = os.environ.get("ZS_DJ_DATEN", "/zynthian/zynthian-my-data/dj")
DB = os.path.join(DATEN, ".mixxx", "mixxxdb.sqlite")
DECKS = os.environ.get("ZS_DJ_DECKS", "/run/zynsimple-decks.json")
TEMPO_SPIEL = 0.06            # ±6 %: so weit lässt sich ein Titel unauffällig angleichen
HALTBAR_S = 60.0
HOECHSTENS = 40
# Mixxx' key_id (1–12 Dur C…B, 13–24 Moll c…b) → (Zahl, Buchstabe) im Camelot-Rad
CAMELOT = {1: (8, "B"), 2: (3, "B"), 3: (10, "B"), 4: (5, "B"), 5: (12, "B"), 6: (7, "B"), 7: (2, "B"), 8: (9, "B"),
           9: (4, "B"), 10: (11, "B"), 11: (6, "B"), 12: (1, "B"), 13: (5, "A"), 14: (12, "A"), 15: (7, "A"), 16: (2, "A"),
           17: (9, "A"), 18: (4, "A"), 19: (11, "A"), 20: (6, "A"), 21: (1, "A"), 22: (8, "A"), 23: (3, "A"), 24: (10, "A")}
ZU_ID = {v: k for k, v in CAMELOT.items()}
_speicher = {}


def camelot_text(key_id):
    c = CAMELOT.get(key_id)
    return f"{c[0]}{c[1]}" if c else "–"


def passende_tonarten(key_id):
    """→ {key_id: (Punkte, Text)} für alle Tonarten, die zu key_id passen"""
    c = CAMELOT.get(key_id)
    if not c:
        return {}
    n, b = c
    raus = {ZU_ID[(n, b)]: (3.0, "gleiche Tonart")}
    for d in (-1, 1):
        raus[ZU_ID[((n - 1 + d) % 12 + 1, b)]] = (2.0, "Nachbar")
    raus[ZU_ID[(n, "A" if b == "B" else "B")]] = (2.0, "Dur/Moll")
    return raus


def tempo_abstand(bpm, bezug):
    """→ (Abstand als Anteil, Faktor 1 / 2 / 0.5) – kleinster Abstand, auch halb/doppelt"""
    if not bpm or not bezug:
        return None, None
    return min((abs(bpm * f / bezug - 1.0), f) for f in (1.0, 2.0, 0.5))


def decks_lesen(pfad=None):
    try:
        with open(pfad or DECKS, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def bezug_deck(decks, jetzt=None):
    """das Deck, auf das der nächste Titel passen soll → {"dauer", "bpm" (des Titels), "tempo" (gerade gespielt), "deck"} oder None.
    Läuft gerade nichts, zählt das geladene Deck, das schon am weitesten gespielt ist."""
    if not isinstance(decks, dict):
        return None
    jetzt = time.time() if jetzt is None else jetzt
    if jetzt - float(decks.get("zeit", 0) or 0) > 30:
        return None
    laeuft, steht = [], []
    for nr in (1, 2):
        x = decks.get(f"d{nr}")
        if isinstance(x, dict) and float(x.get("dauer", 0) or 0) > 0:
            pos = float(x.get("pos", 0) or 0)
            if x.get("play"):
                laeuft.append((float(x["dauer"]) * (1.0 - pos), nr, x))
            else:
                steht.append((pos, nr, x))
    if not laeuft and not steht:
        return None
    _, nr, x = max(laeuft or steht)
    bpm = float(x.get("bpm", 0) or 0)
    return {"deck": nr, "dauer": float(x["dauer"]), "bpm": bpm, "tempo": float(x.get("tempo", 0) or 0) or bpm}


def _spalten(con):
    return {r[1] for r in con.execute("PRAGMA table_info(library)")}


def _abfrage(db, bezug):
    """eine Abfrage: Bezugstitel finden, dann nur Titel mit passender Tonart und passendem Tempo holen"""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=3)
    try:
        sp = _spalten(con)
        gespielt = "IFNULL(l.played, 0)" if "played" in sp else "0"
        bewertung = "IFNULL(l.rating, 0)" if "rating" in sp else "0"
        rows = con.execute("SELECT l.id, l.artist, l.title, l.bpm, l.key_id FROM library l JOIN track_locations t "
                           "ON l.location = t.id WHERE l.mixxx_deleted = 0 AND IFNULL(t.fs_deleted, 0) = 0 "
                           "AND ABS(l.duration - ?) < 0.3 ORDER BY ABS(l.duration - ?)", (bezug["dauer"], bezug["dauer"])).fetchall()
        if not rows:
            return None, []
        rows.sort(key=lambda r: round(abs((r[3] or 0) - bezug["bpm"]), 1))      # gleich gut: der mit der genaueren Länge
        b = rows[0]
        bpm_b = bezug.get("tempo") or bezug["bpm"] or (b[3] or 0)                # so schnell läuft er gerade (nach Sync anders)
        tonarten = passende_tonarten(b[4] or 0)
        if not tonarten or not bpm_b:
            return {"id": b[0], "artist": b[1] or "", "titel": b[2] or "", "bpm": b[3] or 0, "key_id": b[4] or 0}, None
        bereiche = []
        for f in (1.0, 2.0, 0.5):
            mitte = bpm_b / f
            bereiche.append((mitte * (1 - TEMPO_SPIEL), mitte * (1 + TEMPO_SPIEL)))
        wo = " OR ".join("(l.bpm BETWEEN ? AND ?)" for _ in bereiche)
        werte = [x for b_ in bereiche for x in b_]
        marken = ",".join("?" * len(tonarten))
        kandidaten = con.execute(
            f"SELECT l.id, l.artist, l.title, l.bpm, l.key_id, {gespielt}, {bewertung} FROM library l JOIN track_locations t "
            f"ON l.location = t.id WHERE l.mixxx_deleted = 0 AND IFNULL(t.fs_deleted, 0) = 0 AND l.id != ? "
            f"AND l.key_id IN ({marken}) AND ({wo})", [b[0]] + list(tonarten) + werte).fetchall()
    finally:
        con.close()
    return {"id": b[0], "artist": b[1] or "", "titel": b[2] or "", "bpm": b[3] or 0, "key_id": b[4] or 0}, kandidaten


def liste(decks=None, jetzt=None, db=None):
    """→ {"bezug": {...} | None, "titel": [{"id", "artist", "titel", "bpm", "key_id", "tonart", "grund", "punkte"}], "grund": Hinweis}"""
    jetzt = time.time() if jetzt is None else jetzt
    decks = decks_lesen() if decks is None else decks
    bz = bezug_deck(decks, jetzt)
    if bz is None:
        return {"bezug": None, "titel": [], "grund": "Erst einen Titel laden – dann steht hier, was gut dazu passt."}
    schluessel = (db or DB, round(bz["dauer"], 1), round(bz["bpm"], 1), round(bz["tempo"]))
    alt = _speicher.get(schluessel)
    if alt and jetzt - alt[0] < HALTBAR_S:
        return alt[1]
    try:
        bezug, kandidaten = _abfrage(db or DB, bz)
    except sqlite3.Error as e:
        return {"bezug": None, "titel": [], "grund": f"Bibliothek gerade nicht lesbar ({e})"}
    if bezug is None:
        erg = {"bezug": None, "titel": [], "grund": "Der laufende Titel ist nicht in der Bibliothek."}
    elif kandidaten is None:
        erg = {"bezug": bezug, "titel": [], "grund": "Für den laufenden Titel fehlen Tonart oder Tempo (☰ → 🌙 Nacht-Analyse)."}
    else:
        tonarten = passende_tonarten(bezug["key_id"])
        bpm_b = bz["tempo"] or bz["bpm"] or bezug["bpm"]
        titel = []
        for tid, artist, name, bpm, key_id, gespielt, bewertung in kandidaten:
            abst, f = tempo_abstand(bpm or 0, bpm_b)
            if abst is None or abst > TEMPO_SPIEL:
                continue
            k_punkte, k_text = tonarten.get(key_id, (0.0, ""))
            # halbes/doppeltes Tempo passt, ist aber schwerer zu mischen: etwas nach hinten
            punkte = (k_punkte + 1.5 * (1 - abst / TEMPO_SPIEL) - (0.5 if f != 1.0 else 0.0) + 0.1 * min(5, bewertung or 0)
                      - (3.0 if gespielt else 0.0))
            pct = round(((bpm or 0) * f / bpm_b - 1) * 100)
            tempo = ("doppeltes Tempo" if f == 0.5 else "halbes Tempo" if f == 2.0 else "") or (
                "gleiches Tempo" if pct == 0 else f"Tempo {pct:+d} %".replace("-", "−"))
            grund = f"{camelot_text(key_id)} {k_text} · {tempo}" + (" · schon gespielt" if gespielt else "")
            titel.append({"id": tid, "artist": artist or "", "titel": name or "", "bpm": bpm or 0, "key_id": key_id,
                          "tonart": camelot_text(key_id), "grund": grund, "punkte": round(punkte, 3)})
        titel.sort(key=lambda t: -t["punkte"])
        erg = {"bezug": bezug, "titel": titel[:HOECHSTENS],
               "grund": "" if titel else "Nichts in der Bibliothek passt gerade gut – Tonart oder Tempo liegen weit weg."}
    _speicher.clear()                       # nur die letzte Lage merken
    _speicher[schluessel] = (jetzt, erg)
    return erg
