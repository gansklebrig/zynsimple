#!/usr/bin/env python3
"""ZynSimple – Duplikate auf dem Zynthian finden und aufräumen (für die Zentrale) und die DJ-Bibliothek pflegen.

Gefunden wird:
  • gleiche Datei an zwei Stellen   – dieselbe Datei (Verknüpfung), z. B. alte Einträge in „Stems erzeugen“.
                                      Löschen kostet keinen Ton und gibt keinen Platz frei, nimmt aber den Doppel-Eintrag weg.
  • gleicher Inhalt                 – zwei Dateien mit exakt denselben Bytes (Prüfsumme). Eine bleibt, die anderen gehen.
  • Einträge ohne Datei             – stehen in der DJ-Bibliothek, die Datei gibt es nicht mehr („nicht gefunden“).
  • ähnliche Titel (nur Hinweis)    – gleicher Künstler und Titel, gleiche Länge, aber andere Datei (z. B. MP3 und FLAC).
                                      Werden nie von selbst gelöscht, nur wenn man sie einzeln ankreuzt.
  • Titel und Stem-Fassung          – ein Titel und seine Stem-Datei („Titel [Stems]“). Die Stem-Datei enthält das ganze
                                      Lied plus vier Spuren. Man wählt, was bleibt: die Stem-Fassung (das Original geht,
                                      wenig Platz gespart) oder das Original (die Stem-Datei geht, viel Platz gespart).

Behalten wird jeweils die „beste“ Fassung: nicht im Eingangsordner, im Ordner Künstler/Album, ohne „(2)“ im Namen,
mit den meisten Angaben in der Bibliothek (Tempo, Tonart, Sterne, gespielt). Playlists und Kisten zeigen nach dem
Aufräumen auf die behaltene Fassung.

Aufgeräumt wird nur, solange das DJ-Pult (Mixxx) nicht läuft – sonst könnte es eine Datei verlieren, die gerade im
Deck liegt."""
import hashlib
import json
import os
import sys
import re
import sqlite3
import subprocess
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sicher_schreiben as sicher  # noqa: E402   gemeinsame Dateien atomar, mit .bak und Sperre

DATEN = os.environ.get("ZS_DJ_DATEN", "/zynthian/zynthian-my-data/dj")
MUSIK = os.path.join(DATEN, "MUSIK gekauft")
STEMS = os.path.join(MUSIK, "Stems")
EINGANG = os.path.join(MUSIK, "Stems erzeugen")
DB = os.path.join(DATEN, ".mixxx", "mixxxdb.sqlite")
ERGEBNIS = os.path.join(DATEN, ".duplikate.json")
# Löschen, während das DJ-Pult läuft: vormerken – beim kurzen Neustart des DJ-Pults (Mixxx ist dann aus) wird aufgeräumt
VORGEMERKT = os.path.join(DATEN, ".duplikate-vorgemerkt.json")
VORGEMERKT_STAND = os.path.join(DATEN, ".duplikate-vorgemerkt-stand.json")
ENDUNGEN = (".mp3", ".flac", ".wav", ".ogg", ".m4a", ".aac", ".aif", ".aiff", ".opus", ".wv", ".alac", ".mp4")
STEM_MARKE = " [Stems]"


class Fehler(ValueError):
    pass


def mixxx_laeuft():
    return sicher.mixxx_laeuft()                     # eine Stelle für alle; im Zweifel: läuft (nicht anfassen)


def _rel(p):
    return os.path.relpath(p, MUSIK)


def _ist_stem(p):
    return p.lower().endswith((".stem.mp4", ".stem.m4a"))


def _im(ordner, p):
    o = os.path.realpath(ordner)
    return os.path.realpath(p).startswith(o + os.sep)


def norm(t):
    return re.sub(r"[\W_]+", "", str(t or "").lower(), flags=re.UNICODE)


def _hash(p, fortschritt=None):
    h = hashlib.blake2b(digest_size=20)
    with open(p, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def _dateien():
    """Alle Musikdateien im Musik-Ordner (auch Stems und Eingang), ohne versteckte Ordner. → {pfad: stat}"""
    out = {}
    for wurzel, ordner, dateien in os.walk(MUSIK):
        ordner[:] = [d for d in ordner if not d.startswith(".") and d != "_Diagnose"]
        for f in dateien:
            if f.startswith(".") or not f.lower().endswith(ENDUNGEN):
                continue
            p = os.path.join(wurzel, f)
            try:
                out[p] = os.stat(p)
            except OSError:
                pass
    return out


def _bibliothek():
    """Einträge der DJ-Bibliothek → {pfad: {id, artist, title, dauer, punkte, deleted, fs_deleted}}"""
    if not os.path.exists(DB):
        return {}
    try:
        con = sicher.db_verbinden(DB)
    except sqlite3.Error:
        return {}
    try:
        try:
            rows = con.execute(
                "SELECT l.id, t.location, l.artist, l.title, l.duration, l.bpm, l.key_id, l.rating, IFNULL(l.timesplayed, 0), "
                "l.mixxx_deleted, IFNULL(t.fs_deleted, 0) FROM library l JOIN track_locations t ON l.location = t.id").fetchall()
        except sqlite3.OperationalError:
            rows = con.execute(
                "SELECT l.id, t.location, l.artist, l.title, l.duration, l.bpm, l.key_id, l.rating, 0, "
                "l.mixxx_deleted, IFNULL(t.fs_deleted, 0) FROM library l JOIN track_locations t ON l.location = t.id").fetchall()
    finally:
        con.close()
    out = {}
    for i, loc, art, tit, dauer, bpm, key, rating, gespielt, deleted, fs_deleted in rows:
        if not loc:
            continue
        punkte = (1 if bpm else 0) + (1 if key else 0) + (rating or 0) + min(gespielt or 0, 5)
        alt = out.get(loc)
        if alt and not alt["deleted"] and deleted:
            continue                                  # derselbe Pfad doppelt: den lebenden Eintrag nehmen
        out[loc] = {"id": i, "artist": art or "", "title": tit or "", "dauer": dauer or 0, "punkte": punkte,
                    "deleted": bool(deleted), "fs_deleted": bool(fs_deleted)}
    return out


def _wertung(p, st, bib):
    """Je höher, desto eher wird diese Fassung behalten."""
    w = 0
    if _im(EINGANG, p):
        w -= 1000
    name = os.path.splitext(os.path.basename(p))[0]
    if re.search(r"\(\d+\)$|[ _-]kopie$|[ _-]copy$|\bkopie\b", name, re.I):
        w -= 200
    tiefe = _rel(p).count(os.sep)
    w += 50 if tiefe >= 2 else (20 if tiefe == 1 else 0)      # Künstler/Album/Titel ist der übliche Platz
    e = bib.get(p)
    if e and not e["deleted"]:
        w += 30 + e["punkte"] * 5
    w -= min(len(p), 300) / 1000                              # bei Gleichstand: der kürzere Pfad
    w -= (st.st_mtime / 1e10)                                  # … und die ältere Datei
    return w


def vormerken(auswahl, stem_behalten):
    with open(VORGEMERKT + ".neu", "w", encoding="utf-8") as f:
        json.dump({"auswahl": auswahl, "stem_behalten": stem_behalten, "zeit": int(time.time())}, f, ensure_ascii=False)
    os.replace(VORGEMERKT + ".neu", VORGEMERKT)


def vorgemerkt_ausfuehren():
    """Beim Start des DJ-Pults (vor Mixxx): ein vorgemerktes Aufräumen erledigen. → Ergebnis oder None"""
    try:
        with open(VORGEMERKT, encoding="utf-8") as f:
            v = json.load(f)
    except (OSError, ValueError):
        return None
    try:
        os.remove(VORGEMERKT)
    except OSError:
        pass
    try:
        r = aufraeumen(v.get("auswahl"), laeuft=lambda: False, stem_behalten=v.get("stem_behalten"))
        bibliothek_pflegen(laeuft=lambda: False)
        r = dict(r, fertig=int(time.time()))
    except Exception as e:
        r = {"fehler": str(e), "fertig": int(time.time())}
    with open(VORGEMERKT_STAND, "w", encoding="utf-8") as f:
        json.dump(r, f)
    return r


def suchen(fortschritt=None):
    """Den ganzen Musik-Ordner und die DJ-Bibliothek durchsuchen. Ergebnis wird auch in ERGEBNIS gemerkt."""
    melden = fortschritt or (lambda **k: None)
    t0 = time.time()
    melden(schritt="Dateien zählen …", prozent=2)
    dateien = _dateien()
    bib = _bibliothek()
    melden(schritt=f"{len(dateien)} Dateien gefunden – vergleiche …", prozent=10)

    # 1) dieselbe Datei an mehreren Stellen (Verknüpfungen)
    nach_inode = {}
    for p, st in dateien.items():
        nach_inode.setdefault((st.st_dev, st.st_ino), []).append(p)
    gruppen = []
    vertreter = {}                                    # Inode → ein Pfad (für den Inhaltsvergleich)
    for k, pfade in nach_inode.items():
        if len(pfade) > 1:
            pfade = sorted(pfade, key=lambda p: -_wertung(p, dateien[p], bib))
            gruppen.append({"art": "link", "behalten": _rel(pfade[0]), "weg": [_rel(p) for p in pfade[1:]],
                            "bytes": 0, "groesse": dateien[pfade[0]].st_size})
        vertreter[k] = sorted(pfade, key=lambda p: -_wertung(p, dateien[p], bib))[0]

    # 2) gleicher Inhalt: erst nach Größe, dann Prüfsumme – nur wo die Größe übereinstimmt
    nach_groesse = {}
    for k, p in vertreter.items():
        nach_groesse.setdefault(dateien[p].st_size, []).append(p)
    zu_pruefen = [g for s, g in nach_groesse.items() if len(g) > 1 and s > 0]
    gesamt = sum(len(g) for g in zu_pruefen) or 1
    erledigt = 0
    summen = {}
    for g in zu_pruefen:
        nach_hash = {}
        for p in g:
            try:
                h = _hash(p)
            except OSError:
                continue
            summen[p] = h
            nach_hash.setdefault(h, []).append(p)
            erledigt += 1
            melden(schritt=f"vergleiche Inhalte … {erledigt} von {gesamt}", prozent=10 + 75 * erledigt / gesamt)
        for h, pfade in nach_hash.items():
            if len(pfade) < 2:
                continue
            pfade = sorted(pfade, key=lambda p: -_wertung(p, dateien[p], bib))
            gruppen.append({"art": "gleich", "behalten": _rel(pfade[0]), "weg": [_rel(p) for p in pfade[1:]],
                            "bytes": sum(dateien[p].st_size for p in pfade[1:]), "groesse": dateien[pfade[0]].st_size,
                            "summe": h})
    doppelt = {os.path.join(MUSIK, w) for g in gruppen for w in g["weg"]}

    # 3) Einträge ohne Datei (nur im Musik-Ordner – ein abgezogener USB-Stick ist kein Fehler)
    melden(schritt="prüfe die DJ-Bibliothek …", prozent=88)
    geister = []
    for loc, e in bib.items():
        if e["deleted"] or e["fs_deleted"] or not _im(MUSIK, loc) or os.path.exists(loc):
            continue
        geister.append({"id": e["id"], "pfad": _rel(loc), "titel": " – ".join(x for x in (e["artist"], e["title"]) if x)
                        or os.path.basename(loc), "eingang": _im(EINGANG, loc)})

    # 4) ähnliche Titel (gleicher Künstler + Titel, Länge ± 2 s) in verschiedenen Dateien – nur als Hinweis
    nach_name = {}
    for loc, e in bib.items():
        if e["deleted"] or loc not in dateien or loc in doppelt or _ist_stem(loc) or not norm(e["title"]):
            continue
        nach_name.setdefault((norm(e["artist"]), norm(e["title"])), []).append(loc)
    aehnlich = []
    for (a, t), pfade in nach_name.items():
        inodes = {(dateien[p].st_dev, dateien[p].st_ino) for p in pfade}
        if len(inodes) < 2:
            continue
        pfade = sorted({vertreter[(dateien[p].st_dev, dateien[p].st_ino)] for p in pfade},
                       key=lambda p: -_wertung(p, dateien[p], bib))
        d0 = bib[pfade[0]]["dauer"] if pfade[0] in bib else 0
        andere = [p for p in pfade[1:] if not d0 or abs((bib.get(p, {}).get("dauer") or d0) - d0) <= 2]
        if andere:
            e = bib[pfade[0]]
            aehnlich.append({"titel": " – ".join(x for x in (e["artist"], e["title"]) if x), "behalten": _rel(pfade[0]),
                             "andere": [{"pfad": _rel(p), "groesse": dateien[p].st_size} for p in andere]})

    # 5) Titel und Stem-Fassung: die Stem-Datei heißt wie das Original (Dateiname), Länge passt (± 3 s, wenn bekannt)
    melden(schritt="suche Titel mit Stem-Fassung …", prozent=94)
    # Bis 7.3 zählten nur Originale außerhalb von „Stems erzeugen“ – lag ein Lied nur dort (hineinkopiert statt verknüpft),
    # standen Titel und Stem-Fassung doppelt im DJ-Pult, ohne dass das Aufräumen sie fand. Jetzt: erst außerhalb suchen,
    # sonst auch dort; mehrere Kandidaten mit derselben Datei (Verknüpfungen) zählen als einer, sonst entscheiden
    # Künstler und Titel aus der Bibliothek.
    originale, im_eingang = {}, {}
    for p, st in dateien.items():
        if _ist_stem(p) or p in doppelt:
            continue
        ziel_ = im_eingang if _im(EINGANG, p) else originale
        ziel_.setdefault(os.path.splitext(os.path.basename(p))[0].lower(), []).append(p)
    stem_paare = []
    for p, st in dateien.items():
        if not _ist_stem(p) or p in doppelt:
            continue
        name = os.path.basename(p)
        basis = name[:-len(".stem.mp4")] if name.lower().endswith(".stem.mp4") else name[:-len(".stem.m4a")]
        ds = (bib.get(p) or {}).get("dauer") or 0
        passend = []
        for quelle_ in (originale, im_eingang):
            kandidaten = quelle_.get(basis.lower(), [])
            passend = [o for o in kandidaten if not ds or not (bib.get(o) or {}).get("dauer") or abs(bib[o]["dauer"] - ds) <= 3]
            eindeutig = {}
            for o in passend:                                # Verknüpfungen derselben Datei sind ein Kandidat
                eindeutig.setdefault((dateien[o].st_dev, dateien[o].st_ino), o)
            passend = list(eindeutig.values())
            if len(passend) > 1:                             # gleicher Dateiname in zwei Alben: Künstler + Titel entscheiden
                es_ = bib.get(p) or {}
                t_s = norm(re.sub(r"\s*\[stems?\]\s*$", "", es_.get("title") or "", flags=re.I))
                a_s = norm(es_.get("artist") or "")
                gleich_ = [o for o in passend if t_s and norm((bib.get(o) or {}).get("title") or "") == t_s
                           and (not a_s or norm((bib.get(o) or {}).get("artist") or "") == a_s)]
                passend = gleich_ if len(gleich_) == 1 else passend
            if passend:
                break
        if len(passend) != 1:
            continue                                      # keins oder weiter mehrdeutig → lieber nichts
        o = passend[0]
        eo, es = bib.get(o) or {}, bib.get(p) or {}
        stem_paare.append({"original": _rel(o), "stem": _rel(p), "groesse_original": dateien[o].st_size,
                           "groesse_stem": st.st_size, "titel": " – ".join(x for x in (eo.get("artist") or es.get("artist"),
                                                                                       eo.get("title") or os.path.splitext(os.path.basename(o))[0]) if x)})
    stem_paare.sort(key=lambda x: x["titel"].lower())

    gruppen.sort(key=lambda g: (g["art"] != "link", g["behalten"].lower()))
    aehnlich.sort(key=lambda g: g["titel"].lower())
    erg = {"zeit": int(time.time()), "dauer_s": round(time.time() - t0, 1), "dateien": len(dateien),
           "gruppen": gruppen, "geister": geister, "aehnlich": aehnlich, "stem_paare": stem_paare,
           "weg_dateien": sum(len(g["weg"]) for g in gruppen), "frei_bytes": sum(g["bytes"] for g in gruppen),
           "stem_titel": stem_titel_offen(bib)}
    tmp = ERGEBNIS + ".neu"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(erg, f, ensure_ascii=False)
    os.replace(tmp, ERGEBNIS)
    melden(schritt="fertig", prozent=100)
    return erg


def letztes():
    try:
        with open(ERGEBNIS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _umhaengen(con, alt_id, neu_id):
    """Playlists und Kisten vom gelöschten Eintrag auf den behaltenen zeigen lassen."""
    if neu_id and neu_id != alt_id:
        con.execute("UPDATE PlaylistTracks SET track_id = ? WHERE track_id = ?", (neu_id, alt_id))
        con.execute("UPDATE OR IGNORE crate_tracks SET track_id = ? WHERE track_id = ?", (neu_id, alt_id))
    con.execute("DELETE FROM crate_tracks WHERE track_id = ?", (alt_id,))


def _austragen(con, loc, neu_id=None, endgueltig=True):
    ids = [r[0] for r in con.execute("SELECT l.id FROM library l JOIN track_locations t ON l.location = t.id "
                                     "WHERE t.location = ?", (loc,))]
    for i in ids:
        if i != neu_id:
            _umhaengen(con, i, neu_id)
            if endgueltig:
                con.execute("UPDATE library SET mixxx_deleted = 1 WHERE id = ?", (i,))
    con.execute("UPDATE track_locations SET fs_deleted = 1 WHERE location = ?", (loc,))
    return len(ids)


def aufraeumen(auswahl=None, laeuft=mixxx_laeuft, stem_behalten=None):
    """Aus dem letzten Suchergebnis löschen. auswahl=None: alle Duplikate (Verknüpfungen + gleicher Inhalt) und alle
    Einträge ohne Datei. Sonst {"pfade": [...], "geister": [ids], "stem_paare": [Original-Pfade]}.
    stem_behalten = "stem" (Original geht) oder "original" (Stem-Datei geht) gilt für die Paare Titel/Stem-Fassung –
    bei auswahl=None für alle Paare; ohne stem_behalten bleiben die Paare unangetastet (es muss gewählt werden).
    Jede Datei wird vorher noch einmal geprüft: ist die behaltene Fassung noch da und (bei gleichem Inhalt) noch gleich?"""
    if laeuft():
        raise Fehler("Erst das DJ-Pult schließen – sonst könnte eine Datei verschwinden, die gerade im Deck liegt")
    erg = letztes()
    if not erg:
        raise Fehler("Erst nach Duplikaten suchen")
    weg, frei, geprueft_anders = [], 0, 0
    paare = []                                       # (weg-Pfad, behalten-Pfad, Summe oder None)
    for g in erg["gruppen"]:
        for w in g["weg"]:
            if auswahl is None or w in (auswahl.get("pfade") or []):
                paare.append((os.path.join(MUSIK, w), os.path.join(MUSIK, g["behalten"]), g.get("summe"), g["art"]))
    for a in erg.get("aehnlich", []):
        for x in a["andere"]:
            if auswahl is not None and x["pfad"] in (auswahl.get("pfade") or []):
                paare.append((os.path.join(MUSIK, x["pfad"]), os.path.join(MUSIK, a["behalten"]), None, "aehnlich"))
    if stem_behalten in ("stem", "original"):
        gewaehlt = None if auswahl is None else set(auswahl.get("stem_paare") or [])
        for sp_ in erg.get("stem_paare", []):
            if gewaehlt is None or sp_["original"] in gewaehlt:
                o, s_ = os.path.join(MUSIK, sp_["original"]), os.path.join(MUSIK, sp_["stem"])
                paare.append((o, s_, None, "stem") if stem_behalten == "stem" else (s_, o, None, "stem"))
    elif stem_behalten is not None:
        raise Fehler("Bitte wählen, was bei Titel und Stem-Fassung bleiben soll")
    geister = [g for g in erg["geister"] if auswahl is None or g["id"] in (auswahl.get("geister") or [])]
    bib = _bibliothek()
    con = sicher.db_verbinden(DB, schreiben=True, mixxx_pruefen=laeuft) if os.path.exists(DB) else None
    stems_nachholen = []
    stems_weg = []
    n_geister = 0
    try:
        for p, behalten, summe, art in paare:
            try:
                st = os.stat(p)
                stb = os.stat(behalten)
            except OSError:
                geprueft_anders += 1
                continue
            if os.path.realpath(p) == os.path.realpath(behalten):
                continue
            if art == "link" and (st.st_dev, st.st_ino) != (stb.st_dev, stb.st_ino):
                geprueft_anders += 1
                continue
            if art == "gleich" and (st.st_size != stb.st_size or _hash(p) != summe or _hash(behalten) != summe):
                geprueft_anders += 1
                continue
            if art == "stem":
                st_datei = behalten if _ist_stem(behalten) else p
                try:
                    with open(st_datei, "rb") as f_:
                        echt = f_.read(12)[4:8] == b"ftyp"
                except OSError:
                    echt = False
                if not echt or _ist_stem(p) == _ist_stem(behalten):
                    geprueft_anders += 1                  # die Stem-Datei muss heil sein, sonst wird nichts gelöscht
                    continue
            elif _ist_stem(p) != _ist_stem(behalten):
                geprueft_anders += 1                      # sonst ist eine Stem-Datei nie das Duplikat ihres Originals
                continue
            os.remove(p)
            if art != "link":
                frei += st.st_size
            weg.append(p)
            if art == "stem" and _ist_stem(p):
                stems_weg.append(behalten)             # Stems bewusst gelöscht → das Original nicht wieder einreihen
            if _im(EINGANG, p) and not _ist_stem(p) and art != "stem":
                stems_nachholen.append(behalten)       # war zum Stem-Machen eingereiht → mit dem Original weiter
            if con is not None:
                neu = bib.get(behalten)
                _austragen(con, p, neu["id"] if neu and not neu["deleted"] else None)
        if con is not None:
            for g in geister:
                loc = os.path.join(MUSIK, g["pfad"])
                if os.path.exists(loc):
                    continue
                # aus „Stems erzeugen“: war nur eine Verknüpfung → endgültig weg; sonst nur „fehlt“ (wie es Mixxx selbst
                # macht) – taucht die Datei woanders wieder auf, findet Mixxx sie samt Cues wieder
                n_geister += _austragen(con, loc, None, endgueltig=bool(g.get("eingang")))
            con.commit()
    finally:
        if con is not None:
            con.close()
    for p in weg:                                    # leer gewordene Ordner mitnehmen (nicht die festen)
        d = os.path.dirname(p)
        while _im(MUSIK, d) and d not in (STEMS, EINGANG) and os.path.isdir(d) and not os.listdir(d):
            try:
                os.rmdir(d)
            except OSError:
                break
            d = os.path.dirname(d)
    if stems_nachholen:
        try:
            import stems_liste
            stems_liste.dazu(stems_nachholen)
        except Exception:
            pass
    if stems_weg:
        try:
            import stems_liste
            stems_liste.weg(stems_weg)
        except Exception:
            pass
        if os.path.exists(DB):
            con = sicher.db_verbinden(DB, schreiben=True, mixxx_pruefen=laeuft)
            try:
                kid = con.execute("SELECT id FROM crates WHERE name = 'Stems vorbereiten'").fetchone()
                if kid:
                    for o in stems_weg:
                        con.execute("DELETE FROM crate_tracks WHERE crate_id = ? AND track_id IN (SELECT l.id FROM library l "
                                    "JOIN track_locations t ON l.location = t.id WHERE t.location = ?)", (kid[0], o))
                    con.commit()
            finally:
                con.close()
    try:
        os.remove(ERGEBNIS)                          # veraltet – beim nächsten Mal frisch suchen
    except OSError:
        pass
    return {"dateien": len(weg), "bytes": frei, "geister": n_geister, "uebersprungen": geprueft_anders,
            "stem_paare": sum(1 for p, b, s, a in paare if a == "stem" and p in weg)}


def stem_titel_offen(bib=None):
    bib = _bibliothek() if bib is None else bib
    return sum(1 for loc, e in bib.items() if _im(STEMS, loc) and not e["deleted"] and not e["title"].endswith(STEM_MARKE))


def _musik_vollstaendig():
    """Nur aufräumen, wenn die Musik wirklich da ist: ist ein USB-Speicher eingerichtet, muss er eingebunden sein
    (sonst sähe jeder Titel „ohne Datei“ aus)."""
    if not os.path.isdir(MUSIK):
        return False
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import usbspeicher
        k = usbspeicher.konf()
        if k.get("umzug"):
            return False
        if k.get("uuid") and not os.path.ismount(MUSIK):
            return False
    except Exception:
        return False
    return True


def _leichen_austragen(con):
    """Einträge ohne Datei, zu denen es denselben Titel noch mit Datei gibt (gleicher Interpret, Titel, Länge) – die
    Reste der doppelten Titel vom 1.12.2026 (am 3.12. zeigte Mixxx 1138 „Fehlende Titel“ und suchte bei jedem Start
    nach Ersatz). Playlists und Kisten zeigen danach auf die vorhandene Fassung. Einzelne verschobene Titel ohne
    Gegenstück bleiben stehen – die findet Mixxx beim Einlesen mit Cue-Punkten wieder. Nur, wenn der USB-Speicher
    (falls eingerichtet) eingebunden ist."""
    if not _musik_vollstaendig():
        return 0
    zeilen = con.execute("SELECT l.id, t.location, LOWER(IFNULL(l.artist, '')), LOWER(IFNULL(l.title, '')), "
                         "CAST(ROUND(IFNULL(l.duration, 0)) AS INTEGER) FROM library l JOIN track_locations t "
                         "ON l.location = t.id WHERE l.mixxx_deleted = 0").fetchall()
    da, weg = {}, []
    for i, loc, art, tit, dauer in zeilen:
        if not loc or not tit:
            continue
        schluessel = (art, tit.replace(STEM_MARKE.lower(), "").strip(), dauer)
        if os.path.exists(loc):
            da.setdefault(schluessel, i)
        else:
            weg.append((loc, schluessel))
    n = 0
    for loc, schluessel in weg:
        ziel = da.get(schluessel)
        if ziel is not None:
            n += _austragen(con, loc, ziel, endgueltig=True)
    return n


def bibliothek_pflegen(laeuft=mixxx_laeuft):
    """Vor dem Start des DJ-Pults (und in der Zentrale): Stem-Dateien bekommen „[Stems]“ hinter den Titel (sonst sehen
    sie aus wie ein Duplikat des Originals), und Einträge aus „Stems erzeugen“ ohne Datei verschwinden.
    → (markierte Stems, ausgetragene Einträge)"""
    if laeuft() or not os.path.exists(DB):
        return 0, 0
    con = sicher.db_verbinden(DB, schreiben=True, mixxx_pruefen=laeuft)
    try:
        st = os.path.realpath(STEMS) + os.sep
        ein = os.path.realpath(EINGANG) + os.sep
        n_stem = n_weg = 0
        for i, loc, titel in con.execute(
                "SELECT l.id, t.location, IFNULL(l.title, '') FROM library l JOIN track_locations t ON l.location = t.id "
                "WHERE l.mixxx_deleted = 0").fetchall():
            if not loc:
                continue
            if os.path.realpath(loc).startswith(st) and _ist_stem(loc) and not titel.endswith(STEM_MARKE):
                basis = titel.strip() or os.path.basename(loc)[:-len(".stem.mp4")]
                con.execute("UPDATE library SET title = ? WHERE id = ?", (basis + STEM_MARKE, i))
                n_stem += 1
            elif os.path.realpath(loc).startswith(ein) and not os.path.exists(loc):
                n_weg += _austragen(con, loc, None, endgueltig=True)
        n_weg += _leichen_austragen(con)
        con.commit()
        return n_stem, n_weg
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Für das DJ-Pult (☰ → ⚙ Einstellungen → Doppelte Titel):
#   duplikate.py suchen  STAND-DATEI           – sucht (geht auch, während Mixxx läuft), Fortschritt als JSON in STAND-DATEI
#   duplikate.py auftrag AUFTRAG-DATEI         – räumt auf; ruft dj-sitzung.sh auf, während Mixxx kurz zu ist
#        Auftrag: {"stem": null | "stem" | "original"}  ·  Ergebnis: eine Zeile Text auf stdout
def _stand_schreiben(pfad, **k):
    try:
        with open(pfad + ".neu", "w", encoding="utf-8") as f:
            json.dump(dict(k, t=int(time.time())), f, ensure_ascii=False)
        os.replace(pfad + ".neu", pfad)
    except OSError:
        pass


def auftrag_ausfuehren(pfad, laeuft=lambda: False):
    try:
        with open(pfad, encoding="utf-8") as f:
            a = json.load(f)
    except (OSError, ValueError):
        return "Kein Auftrag"
    finally:
        try:
            os.remove(pfad)                          # nur einmal – nie beim nächsten Start nochmal löschen
        except OSError:
            pass
    stem = a.get("stem") if a.get("stem") in ("stem", "original") else None
    try:
        r = aufraeumen(None, laeuft=laeuft, stem_behalten=stem)
    except Fehler as e:
        return "✕ " + str(e)
    try:
        bibliothek_pflegen(laeuft=laeuft)
    except Exception:
        pass
    teile = [f"{r['dateien']} Dateien gelöscht"]
    if r["bytes"]:
        teile.append(f"{r['bytes'] / 1e6:.0f} MB frei")
    if r["geister"]:
        teile.append(f"{r['geister']} Einträge ohne Datei entfernt")
    if r["stem_paare"]:
        teile.append(f"{r['stem_paare']} Titel/Stem-Paare zusammengelegt")
    if r["uebersprungen"]:
        teile.append(f"{r['uebersprungen']} übersprungen (Datei hatte sich geändert)")
    return "✓ " + " · ".join(teile)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "suchen":
        ziel = sys.argv[2]
        _stand_schreiben(ziel, laeuft=True, schritt="startet …", prozent=0)
        try:
            e = suchen(lambda **k: _stand_schreiben(ziel, laeuft=True, **k))
            _stand_schreiben(ziel, laeuft=False, schritt="fertig", prozent=100, dateien=e["dateien"])
        except Exception as ex:
            _stand_schreiben(ziel, laeuft=False, fehler=str(ex))
    elif len(sys.argv) == 3 and sys.argv[1] == "auftrag":
        print(auftrag_ausfuehren(sys.argv[2]))
    else:
        print("Aufruf: duplikate.py suchen STAND-DATEI | auftrag AUFTRAG-DATEI", file=sys.stderr)
        sys.exit(2)
