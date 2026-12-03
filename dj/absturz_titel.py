#!/usr/bin/env python3
"""
Titel, bei denen Mixxx abstürzt.

Die Dauertests zeigten: Mixxx 2.6 stürzte immer wieder genau dann ab, wenn es einen bestimmten Titel analysierte
(„AnalyzerThread - Dequeued next track 441“ bzw. „Analyzing "…/Marvellous Clouds.mp3"“). Weil der Titel dadurch nie
fertig analysiert wurde, kam er beim nächsten Start wieder dran – und Mixxx stürzte wieder ab.

  merken <bericht>   nach einem Absturz (dj-sitzung.sh): steht im Log-Ende, dass gerade ein Titel analysiert wurde,
                     zählt er hier einen Absturz mehr.
  pflegen            vor jedem Start von Mixxx (Mixxx läuft dann nicht):
                       2 Abstürze → die Datei wird ohne Neukodieren neu geschrieben (ffmpeg, Ton bleibt bitgleich;
                                    kaputte MP3-Rahmen fallen dabei weg). Das Original geht in den Ordner „papierkorb“.
                       danach nochmal 2 Abstürze → der Titel wird in Mixxx ausgeblendet und kommt in die Kiste
                                    „⚠ Absturz-Titel“ – so kann er Mixxx nicht mehr umwerfen.
  liste              als JSON (für die Zentrale)

Alles bleibt sichtbar: Kiste in Mixxx, Liste in der Zentrale, Zeile im Absturz-Bericht.
"""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sicher_schreiben as sicher  # noqa: E402   Mixxx-DB mit Zeitgrenze, nie schreiben, solange Mixxx läuft

DATEN = os.environ.get("ZS_DJ_DATEN", "/zynthian/zynthian-my-data/dj")
DB = os.environ.get("ZS_MIXXX_DB", os.path.join(DATEN, ".mixxx", "mixxxdb.sqlite"))
LISTE = os.environ.get("ZS_ABSTURZ_TITEL", os.path.join(DATEN, ".absturz-titel.json"))
PAPIERKORB = os.path.join(DATEN, "papierkorb")                    # außerhalb der Musik: Mixxx liest ihn nicht ein
KISTE = "⚠ Absturz-Titel"
GRENZE = 2

ANALYSE_ID = re.compile(r"AnalyzerThread - Dequeued next track (\d+)")
ANALYSE_PFAD = re.compile(r'AnalyzerThread - Analyzing "(.+)"')
FERTIG = re.compile(r"AnalyzerThread - (Finished|Analysis of track|Skipping|Track .* already analyzed)|Analysis took")


def laden():
    try:
        with open(LISTE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def speichern(d):
    os.makedirs(os.path.dirname(LISTE) or ".", exist_ok=True)
    neu = LISTE + ".neu"
    with open(neu, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(neu, LISTE)


def im_log(text):
    """Welcher Titel wurde beim Absturz gerade analysiert? → ("id", "441") / ("pfad", "…") / None.
    Nur wenn die Analyse unter den letzten Zeilen steht und danach nicht als fertig gemeldet wurde."""
    zeilen = [z for z in text.splitlines() if z.strip()][-15:]
    for z in reversed(zeilen):
        if FERTIG.search(z):
            return None
        m = ANALYSE_PFAD.search(z)
        if m:
            return ("pfad", m.group(1))
        m = ANALYSE_ID.search(z)
        if m:
            return ("id", m.group(1))
    return None


def _pfad_zu(con, art, wert):
    if art == "pfad":
        return wert
    r = con.execute("SELECT t.location FROM library l JOIN track_locations t ON l.location = t.id WHERE l.id = ?",
                    (int(wert),)).fetchone()
    return r[0] if r else ""


def merken(bericht):
    try:
        with open(bericht, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return ""
    log = text.split("--- mixxx.log (Ende) ---", 1)[-1]
    fund = im_log(log)
    if not fund:
        return ""
    pfad = fund[1]
    if fund[0] == "id" and os.path.exists(DB):
        try:
            con = sicher.db_verbinden(DB)            # nur lesen
            pfad = _pfad_zu(con, *fund) or f"Titel {fund[1]}"
            con.close()
        except sqlite3.Error:
            pfad = f"Titel {fund[1]}"
    d = laden()
    e = d.setdefault(pfad, {"abstuerze": 0, "repariert": False, "ausgeblendet": False})
    e["abstuerze"] += 1
    e["zuletzt"] = time.strftime("%F %T")
    speichern(d)
    zeile = f"Beim Absturz analysierte Mixxx gerade: {pfad} ({e['abstuerze']}. Absturz mit diesem Titel)"
    try:
        with open(bericht, "a", encoding="utf-8") as f:
            f.write("\n--- Absturz-Titel ---\n" + zeile + "\n")
    except OSError:
        pass
    return zeile


def reparieren(pfad):
    """Ohne Neukodieren neu schreiben (Ton bitgleich, Tags bleiben). → True, wenn die neue Datei gut ist."""
    if not os.path.isfile(pfad) or not shutil.which("ffmpeg"):
        return False
    stamm, endung = os.path.splitext(pfad)
    neu = stamm + ".repariert" + endung
    try:
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-err_detect", "ignore_err", "-i", pfad, "-map", "0:a:0",
                            "-map", "0:v?", "-c", "copy", "-map_metadata", "0", "-id3v2_version", "3", neu],
                           capture_output=True, timeout=300)
        ok = r.returncode == 0 and os.path.getsize(neu) > 0.5 * os.path.getsize(pfad)
    except (OSError, subprocess.TimeoutExpired):
        ok = False
    if not ok:
        try:
            os.remove(neu)
        except OSError:
            pass
        return False
    os.makedirs(PAPIERKORB, exist_ok=True)
    ziel = os.path.join(PAPIERKORB, os.path.basename(pfad))
    if os.path.exists(ziel):
        ziel = os.path.join(PAPIERKORB, time.strftime("%Y%m%d-%H%M%S-") + os.path.basename(pfad))
    shutil.copy2(pfad, ziel)
    os.replace(neu, pfad)                   # gleicher Pfad: Mixxx behält Titel, Kisten, Cues, Bewertung
    return True


def _ausblenden(con, pfad):
    ids = [r[0] for r in con.execute("SELECT l.id FROM library l JOIN track_locations t ON l.location = t.id "
                                     "WHERE t.location = ?", (pfad,))]
    if not ids:
        return 0
    row = con.execute("SELECT id FROM crates WHERE name = ?", (KISTE,)).fetchone()
    kid = row[0] if row else con.execute(
        "INSERT INTO crates (name, count, show, locked, autodj_source) VALUES (?, 0, 1, 0, 0)", (KISTE,)).lastrowid
    for i in ids:
        con.execute("INSERT OR IGNORE INTO crate_tracks (crate_id, track_id) VALUES (?, ?)", (kid, i))
        con.execute("UPDATE library SET mixxx_deleted = 1 WHERE id = ?", (i,))
    n = con.execute("SELECT COUNT(*) FROM crate_tracks WHERE crate_id = ?", (kid,)).fetchone()[0]
    con.execute("UPDATE crates SET count = ? WHERE id = ?", (n, kid))
    return len(ids)


def pflegen():
    d = laden()
    getan = []
    for pfad, e in d.items():
        if e.get("ausgeblendet") or e.get("abstuerze", 0) < GRENZE or not pfad.startswith("/"):
            continue
        if not e.get("repariert"):
            e["repariert"] = True
            e["abstuerze"] = 0
            ok = reparieren(pfad)
            e["reparatur"] = "neu geschrieben" if ok else "ließ sich nicht neu schreiben"
            getan.append(f"{os.path.basename(pfad)}: {e['reparatur']}")
            if ok:
                continue
        if os.path.exists(DB):
            try:
                con = sicher.db_verbinden(DB, schreiben=True)
                _ausblenden(con, pfad)
                con.commit()
                con.close()
                e["ausgeblendet"] = True
                getan.append(f"{os.path.basename(pfad)}: in Mixxx ausgeblendet (Kiste „{KISTE}“)")
            except (sqlite3.Error, sicher.MixxxLaeuft) as x:
                getan.append(f"{os.path.basename(pfad)}: ausblenden ging nicht ({x})")
    if getan:
        speichern(d)
    return getan


def main(a):
    if a[:1] == ["merken"] and len(a) > 1:
        z = merken(a[1])
        if z:
            print(z)
    elif a[:1] == ["pflegen"]:
        for z in pflegen():
            print("DJ-Pult: Absturz-Titel – " + z)
    elif a[:1] == ["liste"]:
        print(json.dumps(laden(), ensure_ascii=False))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
