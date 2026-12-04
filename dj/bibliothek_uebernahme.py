# -*- coding: utf-8 -*-
"""
Alte Mixxx-Bibliothek in die jetzige übernehmen („Alte Bibliothek retten und übernehmen“, selbstheilung.py --uebernehmen).

Fall: Die Bibliothek war beschädigt und wurde beiseitegelegt (mixxxdb.sqlite.kaputt-<zeit>); seitdem läuft Mixxx mit einer
neuen oder kleineren. Aus der (vorher geretteten, heilen) alten Fassung kommt in die jetzige, was dort fehlt:
  • Titel – abgeglichen über den Dateipfad (track_locations.location). Fehlt ein Titel in der jetzigen Bibliothek und liegt
    die Datei noch da, wird er angelegt; sonst übersprungen.
  • je Titel: Sterne, BPM und Beatgrid, Tonart, ReplayGain, Farbe, Kommentar … – nur wo die jetzige Bibliothek nichts hat
    (leer/0). Gespielt-Zähler und „zuletzt gespielt“: der größere Wert. Nichts Vorhandenes wird überschrieben.
  • Hotcues und Cue-Punkte: nur, wo der Titel an dieser Stelle (Art + Hotcue-Nummer) noch keinen hat.
  • Kisten: über den Namen; fehlende Kisten werden angelegt, fehlende Titel kommen dazu (nie entfernt).
  • Playlists (auch Auto-DJ und Verlauf): über Name + Art; fehlt sie oder ist sie leer, kommt die alte Reihenfolge,
    eine gefüllte bleibt, wie sie ist.
  • Musik-Ordner (directories).
Analyse-Wellenformen (track_analysis) nicht – Mixxx rechnet sie bei Bedarf neu, BPM/Tonart stehen im Titel selbst.
Nur Spalten, die es in beiden Bibliotheken gibt (verschiedene Mixxx-Versionen). Nur Standardbibliothek.
"""
import os

LEER = (None, "", 0, 0.0, b"")
NIE = {"id", "location", "mixxx_deleted", "datetime_added", "fs_deleted", "needs_verification"}
GROESSER = {"timesplayed", "last_played_at", "played"}


def _n(name):
    return '"' + str(name).replace('"', '""') + '"'


def _spalten(con, tabelle):
    try:
        return [r[1] for r in con.execute(f"PRAGMA table_info({_n(tabelle)})")]
    except Exception:
        return []


def _orte(con):
    """{Dateipfad: library.id}"""
    if not _spalten(con, "track_locations"):
        return {}
    return {r[1]: r[0] for r in con.execute(
        "SELECT l.id, tl.location FROM library l JOIN track_locations tl ON l.location = tl.id") if r[1]}


def uebernehmen(alt, neu, datei_da=os.path.isfile, fortschritt=print):
    """alt: sqlite3-Verbindung zur geretteten alten Bibliothek (nur lesen), neu: zur jetzigen (schreibbar, Transaktion
    macht der Aufrufer). → Zählung je Art."""
    z = {"titel_gleich": 0, "titel_neu": 0, "titel_fehlt": 0, "werte": 0, "cues": 0, "kisten_neu": 0, "kisten_titel": 0,
         "playlists": 0, "playlist_titel": 0, "ordner": 0}
    if not _spalten(alt, "library") or not _spalten(neu, "library"):
        raise ValueError("Eine der beiden Bibliotheken hat keine Titel-Tabelle")
    # ---------------------------------------------------------------- Titel über den Pfad zuordnen
    lib_alt, lib_neu = _spalten(alt, "library"), set(_spalten(neu, "library"))
    gemeinsam = [c for c in lib_alt if c in lib_neu]
    tl_alt, tl_neu = _spalten(alt, "track_locations"), set(_spalten(neu, "track_locations"))
    tl_gem = [c for c in tl_alt if c in tl_neu and c != "id"]
    orte_neu = _orte(neu)
    zuordnung = {}                                      # alte library.id → neue library.id
    for ort, alt_id in _orte(alt).items():
        if ort in orte_neu:
            zuordnung[alt_id] = orte_neu[ort]
            z["titel_gleich"] += 1
            continue
        if not datei_da(ort):
            z["titel_fehlt"] += 1
            continue
        r = alt.execute(f"SELECT {', '.join(_n(c) for c in tl_gem)} FROM track_locations WHERE location = ?", (ort,)).fetchone()
        neu.execute(f"INSERT OR IGNORE INTO track_locations ({', '.join(_n(c) for c in tl_gem)}) VALUES "
                    f"({', '.join('?' * len(tl_gem))})", r)
        ort_id = neu.execute("SELECT id FROM track_locations WHERE location = ?", (ort,)).fetchone()[0]
        spalten = [c for c in gemeinsam if c != "id"]
        werte = list(alt.execute(f"SELECT {', '.join(_n(c) for c in spalten)} FROM library WHERE id = ?", (alt_id,)).fetchone())
        werte[spalten.index("location")] = ort_id
        cur = neu.execute(f"INSERT INTO library ({', '.join(_n(c) for c in spalten)}) VALUES ({', '.join('?' * len(spalten))})",
                          werte)
        zuordnung[alt_id] = cur.lastrowid
        z["titel_neu"] += 1
    fortschritt(f"  Titel: {z['titel_gleich']} gleich, {z['titel_neu']} wieder angelegt, {z['titel_fehlt']} ohne Datei übersprungen")
    # ---------------------------------------------------------------- Werte je Titel: nur Lücken füllen
    fuellen = [c for c in gemeinsam if c not in NIE]
    if fuellen:
        sel = ", ".join(_n(c) for c in fuellen)
        for alt_id, neu_id in zuordnung.items():
            a = alt.execute(f"SELECT {sel} FROM library WHERE id = ?", (alt_id,)).fetchone()
            n = neu.execute(f"SELECT {sel} FROM library WHERE id = ?", (neu_id,)).fetchone()
            if a is None or n is None:
                continue
            setzen = {}
            for c, va, vn in zip(fuellen, a, n):
                if va in LEER:
                    continue
                if c in GROESSER:
                    try:
                        if vn in LEER or va > vn:
                            setzen[c] = va
                    except TypeError:
                        pass
                elif vn in LEER:
                    setzen[c] = va
            if setzen:
                neu.execute(f"UPDATE library SET {', '.join(_n(c) + ' = ?' for c in setzen)} WHERE id = ?",
                            list(setzen.values()) + [neu_id])
                z["werte"] += 1
    fortschritt(f"  Werte (Sterne, BPM, Tonart …) ergänzt bei {z['werte']} Titeln")
    # ---------------------------------------------------------------- Cues / Hotcues
    c_alt, c_neu = _spalten(alt, "cues"), set(_spalten(neu, "cues"))
    if c_alt and c_neu:
        c_gem = [c for c in c_alt if c in c_neu and c != "id"]
        hat_hotcue = "hotcue" in c_gem and "type" in c_gem
        for r in alt.execute(f"SELECT {', '.join(_n(c) for c in c_gem)} FROM cues"):
            d = dict(zip(c_gem, r))
            if d.get("track_id") not in zuordnung:
                continue
            d["track_id"] = zuordnung[d["track_id"]]
            if hat_hotcue:
                da = neu.execute("SELECT 1 FROM cues WHERE track_id = ? AND type = ? AND hotcue IS ?",
                                 (d["track_id"], d["type"], d["hotcue"])).fetchone()
            else:
                da = neu.execute("SELECT 1 FROM cues WHERE track_id = ? AND position IS ?",
                                 (d["track_id"], d.get("position"))).fetchone()
            if da:
                continue
            neu.execute(f"INSERT INTO cues ({', '.join(_n(c) for c in d)}) VALUES ({', '.join('?' * len(d))})", list(d.values()))
            z["cues"] += 1
    fortschritt(f"  Cue-Punkte und Hotcues: {z['cues']} übernommen")
    # ---------------------------------------------------------------- Kisten
    k_alt, k_neu = _spalten(alt, "crates"), set(_spalten(neu, "crates"))
    if k_alt and k_neu and _spalten(neu, "crate_tracks"):
        k_gem = [c for c in k_alt if c in k_neu and c != "id"]
        for r in alt.execute(f"SELECT id, {', '.join(_n(c) for c in k_gem)} FROM crates"):
            d = dict(zip(k_gem, r[1:]))
            x = neu.execute("SELECT id FROM crates WHERE name = ?", (d.get("name"),)).fetchone()
            if x:
                kid = x[0]
            else:
                kid = neu.execute(f"INSERT INTO crates ({', '.join(_n(c) for c in d)}) VALUES ({', '.join('?' * len(d))})",
                                  list(d.values())).lastrowid
                z["kisten_neu"] += 1
            for (tid,) in alt.execute("SELECT track_id FROM crate_tracks WHERE crate_id = ?", (r[0],)).fetchall():
                if tid in zuordnung:
                    cur = neu.execute("INSERT OR IGNORE INTO crate_tracks (crate_id, track_id) VALUES (?, ?)", (kid, zuordnung[tid]))
                    z["kisten_titel"] += cur.rowcount
    fortschritt(f"  Kisten: {z['kisten_neu']} neu angelegt, {z['kisten_titel']} Titel hineingelegt")
    # ---------------------------------------------------------------- Playlists
    p_alt, p_neu = _spalten(alt, "Playlists"), set(_spalten(neu, "Playlists"))
    pt_alt, pt_neu = _spalten(alt, "PlaylistTracks"), set(_spalten(neu, "PlaylistTracks"))
    if p_alt and p_neu and pt_alt and pt_neu:
        p_gem = [c for c in p_alt if c in p_neu and c != "id"]
        pt_gem = [c for c in pt_alt if c in pt_neu and c not in ("id", "playlist_id", "track_id")]
        for r in alt.execute(f"SELECT id, {', '.join(_n(c) for c in p_gem)} FROM Playlists"):
            d = dict(zip(p_gem, r[1:]))
            x = neu.execute("SELECT id FROM Playlists WHERE name = ? AND hidden IS ?", (d.get("name"), d.get("hidden"))).fetchone()
            if x:
                pid = x[0]
                if neu.execute("SELECT 1 FROM PlaylistTracks WHERE playlist_id = ? LIMIT 1", (pid,)).fetchone():
                    continue                                  # gefüllt = jetziger Stand gilt
            else:
                pid = neu.execute(f"INSERT INTO Playlists ({', '.join(_n(c) for c in d)}) VALUES ({', '.join('?' * len(d))})",
                                  list(d.values())).lastrowid
            z["playlists"] += 1
            sel = ", ".join(["track_id"] + [_n(c) for c in pt_gem])
            ordnung = " ORDER BY position" if "position" in pt_gem else ""
            for t in alt.execute(f"SELECT {sel} FROM PlaylistTracks WHERE playlist_id = ?{ordnung}", (r[0],)).fetchall():
                if t[0] not in zuordnung:
                    continue
                spalten = ["playlist_id", "track_id"] + pt_gem
                neu.execute(f"INSERT INTO PlaylistTracks ({', '.join(_n(c) for c in spalten)}) VALUES "
                            f"({', '.join('?' * len(spalten))})", [pid, zuordnung[t[0]]] + list(t[1:]))
                z["playlist_titel"] += 1
    fortschritt(f"  Playlists: {z['playlists']} gefüllt, {z['playlist_titel']} Einträge")
    # ---------------------------------------------------------------- Musik-Ordner
    if _spalten(alt, "directories") and _spalten(neu, "directories"):
        for (d,) in alt.execute("SELECT directory FROM directories").fetchall():
            if not neu.execute("SELECT 1 FROM directories WHERE directory = ?", (d,)).fetchone():
                neu.execute("INSERT INTO directories (directory) VALUES (?)", (d,))
                z["ordner"] += 1
    return z
