#!/usr/bin/env python3
"""ZynSimple – Stems in denselben Ordnern wie ihre Originale.

Früher lagen alle Stem-Dateien flach in „MUSIK gekauft/Stems“ (eine lange Liste). Jetzt bekommt jede Stem-Datei den
Unterordner ihres Originals, relativ zum Musik-Ordner (auch auf dem USB-Speicher, der an derselben Stelle eingehängt
wird):   MUSIK gekauft/Künstler/Album/03 Titel.mp3  →  MUSIK gekauft/Stems/Künstler/Album/03 Titel.stem.mp4

  unterordner(quelle, …)   Unterordner des Originals (Windows-tauglich, ohne „..“)
  ziel(quelle, …)          wohin die Stem-Datei eines Titels gehört
  vorhanden(quelle, …)     gibt es sie schon (neuer Platz, alter flacher Platz oder „_unsortiert“)?
  sortieren(…)             vorhandene flache Stems in die Ordner verschieben, Pfade in der DJ-Bibliothek mitziehen
  vormerken() / vorgemerkt_ausfuehren()   läuft das DJ-Pult, wird erst beim nächsten Start sortiert

Nichts wird gelöscht. Was sich keinem Original zuordnen lässt, kommt nach „Stems/_unsortiert“.
Gemeinsam benutzt vom Stem-Dienst, von „Stems am PC“ (dj/stems_pc.py), vom Speicher und von der Zentrale."""
import json
import os
import re
import sqlite3
import sys
import time

HIER = os.path.dirname(os.path.abspath(__file__))
for _p in (HIER, os.path.join(HIER, "pc")):
    if _p not in sys.path:
        sys.path.append(_p)
import sicher_schreiben as sicher  # noqa: E402
import stemdatei  # noqa: E402   Prüfen und Säubern der Ordnernamen – dasselbe wie im PC-Programm
from stemdatei import UNSORTIERT, PfadFehler  # noqa: E402,F401

DATEN = os.environ.get("ZS_DJ_DATEN", "/zynthian/zynthian-my-data/dj")
MUSIK = os.path.join(DATEN, "MUSIK gekauft")
STEMS = os.path.join(MUSIK, "Stems")
EINGANG = os.path.join(MUSIK, "Stems erzeugen")
DB = os.path.join(DATEN, ".mixxx", "mixxxdb.sqlite")
GEMERKT = os.environ.get("ZS_STEMS_GEMERKT", os.path.join(DATEN, ".stems-erledigt.json"))
VORGEMERKT_NAME = ".stems-sortieren-vorgemerkt.json"     # liegt neben GEMERKT (im DJ-Datenordner)
STAND_NAME = ".stems-sortieren-stand.json"
ENDUNGEN = (".mp3", ".flac", ".wav", ".ogg", ".m4a", ".aac", ".aif", ".aiff", ".opus", ".wv", ".alac", ".mp4")
STEM_ENDUNGEN = (".stem.mp4", ".stem.m4a")
STEM_MARKE = " [Stems]"


def _ist_stem(p):
    return p.lower().endswith(STEM_ENDUNGEN)


def _basis(name):
    n = os.path.basename(name)
    for e in STEM_ENDUNGEN:
        if n.lower().endswith(e):
            return n[:-len(e)]
    return os.path.splitext(n)[0]


def _unter(p, wurzel):
    """Liegt p in wurzel? → relativer Ordner (Text mit os.sep) oder None"""
    for a, b in ((os.path.abspath(p), os.path.abspath(wurzel)), (os.path.realpath(p), os.path.realpath(wurzel))):
        if a.startswith(b + os.sep):
            return os.path.relpath(os.path.dirname(a), b)
    return None


def unterordner(quelle, musik=None, eingang=None):
    """Unterordner des Originals relativ zum Musik-Ordner, als „Künstler/Album“ ("" = direkt im Musik-Ordner).
    Selbst in „Stems erzeugen“ hineingelegte Dateien: relativ zu diesem Ordner. Außerhalb: ""."""
    musik, eingang = musik or MUSIK, eingang or EINGANG
    for wurzel in (eingang, musik):
        rel = _unter(quelle, wurzel)
        if rel is not None:
            if rel in (".", ""):
                return ""
            try:
                return stemdatei.unterordner_sauber(rel.replace(os.sep, "/"))
            except PfadFehler:
                return ""
    return ""


def pfad(stems, rel, name):
    return os.path.join(stems, *[t for t in rel.split("/") if t], name)


def ziel(quelle, musik=None, stems=None, eingang=None):
    """Wohin die Stem-Datei dieses Titels gehört."""
    return pfad(stems or STEMS, unterordner(quelle, musik, eingang), _basis(quelle) + ".stem.mp4")


def vorhanden(quelle, musik=None, stems=None, eingang=None):
    """Pfad der vorhandenen Stem-Datei dieses Titels – am neuen Platz, am alten flachen Platz oder in „_unsortiert“ –
    sonst None. (Alte flache Stems zählen weiter als fertig, damit nichts neu gerechnet wird.)"""
    stems = stems or STEMS
    name = _basis(quelle) + ".stem.mp4"
    for p in (ziel(quelle, musik, stems, eingang), os.path.join(stems, name), os.path.join(stems, UNSORTIERT, name)):
        if os.path.isfile(p):
            return p
    return None


def alle_stems(stems=None):
    """Alle Stem-Dateien im Stems-Ordner, mit Unterordnern. → [(pfad, relativer Pfad mit „/“)]"""
    stems = stems or STEMS
    out = []
    for wurzel, ordner, dateien in os.walk(stems):
        ordner[:] = sorted(d for d in ordner if not d.startswith("."))
        for f in sorted(dateien, key=str.lower):
            if _ist_stem(f) and not f.startswith("."):
                p = os.path.join(wurzel, f)
                out.append((p, os.path.relpath(p, stems).replace(os.sep, "/")))
    return out


def originale(musik=None, stems=None, eingang=None):
    """Alle Originale nach Dateiname (ohne Endung, klein) → ({name: [pfade]}, {name: [pfade in „Stems erzeugen“]})"""
    musik, stems, eingang = musik or MUSIK, stems or STEMS, eingang or EINGANG
    ohne = {os.path.realpath(stems), os.path.realpath(eingang)}
    aussen, drin = {}, {}
    for wurzel_, ziel_ in ((musik, aussen), (eingang, drin)):
        for wurzel, ordner, dateien in os.walk(wurzel_):
            ordner[:] = [d for d in ordner if not d.startswith(".") and d != "_Diagnose"
                         and os.path.realpath(os.path.join(wurzel, d)) not in ohne]
            for f in dateien:
                if f.startswith(".") or _ist_stem(f) or not f.lower().endswith(ENDUNGEN):
                    continue
                ziel_.setdefault(_basis(f).lower(), []).append(os.path.join(wurzel, f))
    return aussen, drin


def norm(t):
    return re.sub(r"[\W_]+", "", str(t or "").lower(), flags=re.UNICODE)


def _bibliothek(db):
    """{pfad: (künstler, titel)} aus der DJ-Bibliothek (nur lesen)."""
    if not db or not os.path.exists(db):
        return {}
    try:
        con = sicher.db_verbinden(db, zeitgrenze=3)
        try:
            rows = con.execute("SELECT t.location, IFNULL(l.artist, ''), IFNULL(l.title, '') FROM library l "
                               "JOIN track_locations t ON l.location = t.id WHERE l.mixxx_deleted = 0").fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return {}
    return {loc: (a, t) for loc, a, t in rows if loc}


def _eindeutig(pfade):
    """Verknüpfungen derselben Datei zählen als eine."""
    seen = {}
    for p in pfade:
        try:
            st = os.stat(p)
            seen.setdefault((st.st_dev, st.st_ino), p)
        except OSError:
            pass
    return list(seen.values())


def zuordnen(stem, aussen, drin, bib, gem_ziele, kt_index):
    """Das Original zu einer Stem-Datei finden. → Pfad oder None
    1) der Stem-Dienst hat es sich gemerkt  2) gleicher Dateiname (bei mehreren: Künstler und Titel aus der Bibliothek)
    3) gleicher Künstler und Titel in der Bibliothek."""
    q = gem_ziele.get(os.path.realpath(stem))
    if q and os.path.isfile(q):
        return q
    basis = _basis(stem).lower()
    a_s, t_s = bib.get(stem, ("", ""))
    t_s = norm(re.sub(r"\s*\[stems?\]\s*$", "", t_s, flags=re.I))
    a_s = norm(a_s)
    for quelle in (aussen, drin):
        kand = _eindeutig(quelle.get(basis, []))
        if len(kand) > 1 and t_s:
            gleich = [o for o in kand if norm(bib.get(o, ("", ""))[1]) == t_s and (not a_s or norm(bib.get(o, ("", ""))[0]) == a_s)]
            kand = gleich if len(gleich) == 1 else kand
        if len(kand) == 1:
            return kand[0]
        if kand:
            return None                                     # mehrdeutig → lieber nicht raten
    if t_s:
        kand = _eindeutig(kt_index.get((a_s, t_s), []))
        if len(kand) == 1:
            return kand[0]
    return None


def _frei(p):
    """Freier Name, falls p schon belegt ist: „Name (2).stem.mp4“ …"""
    if not os.path.exists(p):
        return p
    d, n = os.path.split(p)
    b = _basis(n)
    endung = n[len(b):]
    for i in range(2, 1000):
        q = os.path.join(d, f"{b} ({i}){endung}")
        if not os.path.exists(q):
            return q
    raise OSError("kein freier Name")


def _pfad_umschreiben(con, alt, neu):
    """Pfad eines Titels in der DJ-Bibliothek ändern (track_locations). Die Titel-Nummer bleibt – Playlists, Kisten,
    Auto-DJ, Cues und Analyse hängen daran und bleiben heil. → Zahl der geänderten Einträge"""
    besetzt = con.execute("SELECT id FROM track_locations WHERE location = ?", (neu,)).fetchone()
    if besetzt:                                            # alter Eintrag ohne Datei an der Zielstelle: beiseite
        con.execute("UPDATE track_locations SET location = location || ?, fs_deleted = 1 WHERE id = ?",
                    (f".verwaist-{besetzt[0]}", besetzt[0]))
    spalten = {r[1] for r in con.execute("PRAGMA table_info(track_locations)")}
    setzen, werte = ["location = ?"], [neu]
    if "filename" in spalten:
        setzen.append("filename = ?")
        werte.append(os.path.basename(neu))
    if "directory" in spalten:
        setzen.append("directory = ?")
        werte.append(os.path.dirname(neu))
    if "fs_deleted" in spalten:
        setzen.append("fs_deleted = 0")
    return con.execute(f"UPDATE track_locations SET {', '.join(setzen)} WHERE location = ?", werte + [alt]).rowcount


def sortieren(musik=None, stems=None, eingang=None, db=None, gemerkt=None, laeuft=None):
    """Flache Stem-Dateien (direkt in „Stems“ und in „_unsortiert“) in die Ordner ihrer Originale verschieben.
    Läuft das DJ-Pult, wird nichts angefasst, sondern vorgemerkt. Nichts wird gelöscht.
    → {"sortiert", "unsortiert", "schon", "bibliothek", "vorgemerkt", "text"}"""
    musik, stems, eingang = musik or MUSIK, stems or STEMS, eingang or EINGANG
    db, gemerkt = db or DB, gemerkt or GEMERKT
    laeuft = laeuft or sicher.mixxx_laeuft
    erg = {"sortiert": 0, "unsortiert": 0, "schon": 0, "bibliothek": 0, "vorgemerkt": False}
    kandidaten = []
    for ordner in (stems, os.path.join(stems, UNSORTIERT)):
        try:
            for f in sorted(os.listdir(ordner), key=str.lower):
                p = os.path.join(ordner, f)
                if _ist_stem(f) and not f.startswith(".") and os.path.isfile(p):
                    kandidaten.append(p)
        except OSError:
            pass
    if not kandidaten:
        erg["text"] = "Alle Stems liegen schon in ihren Ordnern"
        return erg
    if os.path.exists(db) and laeuft():
        vormerken(dict(musik=musik, stems=stems, eingang=eingang, db=db, gemerkt=gemerkt))
        erg["vorgemerkt"] = True
        erg["text"] = ("Das DJ-Pult läuft gerade – vorgemerkt: die Stems werden beim nächsten Start des DJ-Pults "
                       "sortiert (Playlists und Kisten bleiben heil)")
        return erg
    aussen, drin = originale(musik, stems, eingang)
    bib = _bibliothek(db)
    kt_index = {}
    st_real = os.path.realpath(stems) + os.sep
    for loc, (a, t) in bib.items():
        if t and not _ist_stem(loc) and not os.path.realpath(loc).startswith(st_real) and os.path.isfile(loc):
            kt_index.setdefault((norm(a), norm(t)), []).append(loc)
    gem = sicher.json_lesen(gemerkt, {}) or {}
    gem_ziele = {}
    for k, v in gem.items():
        if isinstance(v, dict) and v.get("ziel"):
            gem_ziele[os.path.realpath(v["ziel"])] = k.split("|")[0]
    zuege = []                                             # (alt, neu)
    for p in kandidaten:
        q = zuordnen(p, aussen, drin, bib, gem_ziele, kt_index)
        if q:
            neu = pfad(stems, unterordner(q, musik, eingang), os.path.basename(p))
        else:
            neu = os.path.join(stems, UNSORTIERT, os.path.basename(p))
        if os.path.abspath(neu) == os.path.abspath(p):
            erg["schon" if q else "unsortiert"] += 1
            continue
        if os.path.exists(neu):                            # dort liegt schon eine (gleich benannte) Stem-Datei
            if os.path.dirname(os.path.abspath(p)) == os.path.abspath(os.path.join(stems, UNSORTIERT)):
                erg["unsortiert"] += 1                     # bleibt, wo es ist
                continue
            neu, q = _frei(os.path.join(stems, UNSORTIERT, os.path.basename(p))), None
        zuege.append((p, neu, bool(q)))
    if not zuege:
        erg["text"] = _text(erg)
        return erg
    con = sicher.db_verbinden(db, schreiben=True, mixxx_pruefen=laeuft) if os.path.exists(db) else None
    erledigt = []
    try:
        for alt, neu, zugeordnet in zuege:
            try:
                os.makedirs(os.path.dirname(neu), exist_ok=True)
                if os.path.exists(neu):
                    continue
                os.rename(alt, neu)
            except OSError:
                continue
            erledigt.append((alt, neu))
            erg["sortiert" if zugeordnet else "unsortiert"] += 1
            if con is not None:
                erg["bibliothek"] += _pfad_umschreiben(con, alt, neu)
        if con is not None:
            con.commit()
    except Exception:
        for alt, neu in reversed(erledigt):                # Bibliothek ging nicht → Dateien zurück an ihren Platz
            try:
                os.rename(neu, alt)
            except OSError:
                pass
        raise
    finally:
        if con is not None:
            con.close()
    if erledigt:                                           # der Stem-Dienst merkt sich, wo seine Dateien liegen
        weg = {os.path.realpath(a): n for a, n in erledigt}
        try:
            with sicher.sperre(gemerkt):
                gem = sicher.json_lesen(gemerkt, {}) or {}
                geaendert = False
                for v in gem.values():
                    if isinstance(v, dict) and v.get("ziel") and os.path.realpath(v["ziel"]) in weg:
                        v["ziel"] = weg[os.path.realpath(v["ziel"])]
                        geaendert = True
                if geaendert:
                    sicher.json_schreiben(gemerkt, gem, einrueckung=1)
        except Exception:
            pass
    erg["text"] = _text(erg)
    return erg


def _text(erg):
    t = [f"⇅ {erg['sortiert']} Stems in Ordner sortiert"]
    if erg["unsortiert"]:
        t.append(f"{erg['unsortiert']} ohne passendes Original in „Stems/{UNSORTIERT}“")
    if erg["schon"]:
        t.append(f"{erg['schon']} lag{'en' if erg['schon'] != 1 else ''} schon richtig")
    if erg["bibliothek"]:
        t.append(f"DJ-Bibliothek: {erg['bibliothek']} Pfade nachgezogen (Playlists und Kisten bleiben)")
    return " · ".join(t)


def _vorgemerkt_datei(gemerkt=None):
    return os.path.join(os.path.dirname(gemerkt or GEMERKT), VORGEMERKT_NAME)


def vormerken(ordner):
    """Sortieren für später merken – mit den Ordnern, die gemeint waren."""
    sicher.json_schreiben(_vorgemerkt_datei(ordner.get("gemerkt")), dict(ordner, zeit=int(time.time())), sichern=False)


def ist_vorgemerkt(gemerkt=None):
    return os.path.exists(_vorgemerkt_datei(gemerkt))


def vorgemerkt_ausfuehren(gemerkt=None, laeuft=None):
    """Beim Start des DJ-Pults (vor Mixxx) oder wenn die Zentrale merkt, dass Mixxx zu ist: vorgemerktes Sortieren
    erledigen. → Ergebnis oder None"""
    datei = _vorgemerkt_datei(gemerkt)
    if not os.path.exists(datei):
        return None
    laeuft = laeuft or sicher.mixxx_laeuft
    if laeuft():
        return None
    v = sicher.json_lesen(datei, {}) or {}
    try:
        os.remove(datei)
    except OSError:
        pass
    try:
        r = sortieren(v.get("musik"), v.get("stems"), v.get("eingang"), v.get("db"), v.get("gemerkt") or gemerkt, laeuft=laeuft)
        r = dict(r, fertig=int(time.time()))
    except Exception as e:
        r = {"fehler": str(e), "fertig": int(time.time())}
    try:
        with open(os.path.join(os.path.dirname(datei), STAND_NAME), "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False)
    except OSError:
        pass
    return r


if __name__ == "__main__":
    print(json.dumps(sortieren(), ensure_ascii=False))
