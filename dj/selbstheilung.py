#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZynSimple – Selbstheilung beim Start.

Läuft beim Hochfahren einmal kurz (systemd oneshot „zynsimple-selbstheilung“), VOR der Zynthian-Oberfläche und den
ZynSimple-Diensten – also bevor irgendjemand die Dateien liest. Harte Zeitgrenze für alles zusammen (ZEITGRENZE, unter
15 s); bei jedem Fehler wird einfach beendet: sie darf den Start nie verhindern (Rückgabe immer 0).

Prüft und repariert:
  1. Einstellungen (*.json im ZynSimple-Datenordner, in dj/ und tasten*.json): leer/kaputt → letzte gute .bak;
     gibt es keine gute .bak → beiseitelegen als <name>.kaputt-<zeit>, das Programm nimmt dann seine Vorgaben.
  2. Reste: *.tmp / *.neu / *.teil älter als 1 h (in den Datenordnern und /tmp), alte Sperr-Merker in /run, die niemand
     mehr hält, Lock-Dateien von Mixxx, wenn Mixxx nicht läuft. (*.sperre bleiben: flock-Sperren sind ohne Halter harmlos.)
  3. Mixxx-Konfiguration mixxx.cfg: leer/kaputt → .bak, sonst beiseitelegen (das DJ-Pult baut sie beim Start neu
     aus seinen Vorgaben, dj-einrichten.py). Ist sie gut, wird sie als .bak aufgehoben.
  4. Mixxx-Bibliothek: PRAGMA quick_check (mit Zeitgrenze). Kaputt → Kopie beiseitelegen, dann der Reihe nach:
     REINDEX (oft ist nur ein Index kaputt) · .recover (sqlite3-Werkzeug, fehlt auf dem Zynthian) · VACUUM INTO ·
     Python-Rettung ohne Zusatzwerkzeug (neue leere Bibliothek mit demselben Schema, Tabelle für Tabelle alle lesbaren
     Zeilen, um kaputte Seiten herum über rowid-Bereiche) – eingesetzt wird nur, was quick_check = ok hat und die
     meisten Titel enthält. Daneben die neueste heile Sicherung: die tägliche Bibliotheks-Sicherung der Zentrale
     (dj/.bibliothek-sicherungen/*.sqlite, auf der Karte) und die ZIP-Sicherungen (sicherungen/*.zip); hat sie mehr
     Titel, kommt sie zurück. Liegen gebliebene WAL/SHM-Dateien werden sauber eingearbeitet (Checkpoint) statt gelöscht.

Ergebnis: selbstheilung.log (Datenordner), selbstheilung.json (für „🩺 Alles prüfen“ in der Zentrale), bei Reparaturen
eine Zeile im Wache-Protokoll und ein kurzer Bericht im Diagnose-Ordner (geht mit dem Diagnose-Upload hoch) und der
Merker .selbstheilung-meldung, den das Mischpult einmal kurz anzeigt.

Aufruf:  selbstheilung.py            prüfen und reparieren
         selbstheilung.py --nur-pruefen   nichts ändern, nur berichten
         selbstheilung.py --bibliothek    nur die Mixxx-Bibliothek, mit viel Zeit und Fortschritt (Zentrale: „Bibliothek
                                          reparieren“ in 🩺 Alles prüfen und 🛟 Notfall); Rückgabe 1 = nicht repariert
Alle Pfade über Umgebungsvariablen umstellbar (tests/selbstheilung_test.py).
"""
import glob
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
import zipfile

HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.append(HIER)
import sicher_schreiben as sicher  # noqa: E402

MEIN = os.environ.get("ZS_MEIN", "/zynthian/zynthian-my-data")
DATEN = os.environ.get("ZS_SH_DATEN", os.path.join(MEIN, "zynsimple"))
DJ = os.environ.get("ZS_SH_DJ", os.path.join(MEIN, "dj"))
MIXXX = os.environ.get("ZS_SH_MIXXX", os.path.join(DJ, ".mixxx"))
SICHERUNGEN = os.environ.get("ZS_SICHERUNGEN", os.path.join(MEIN, "sicherungen"))
# tägliche Sicherung nur der Bibliothek (zentrale_extra.bibliothek_sichern) – bewusst auf der Karte, nicht in sicherungen/:
# die können auf dem USB-Speicher liegen und sind beim Start (vor zynsimple-usbspeicher) noch nicht eingehängt
BIB_SICHERUNGEN = os.environ.get("ZS_BIB_SICHERUNGEN", os.path.join(DJ, ".bibliothek-sicherungen"))
RUN = os.environ.get("ZS_SH_RUN", "/run")
TMP = os.environ.get("ZS_SH_TMP", "/tmp")
DIAG = os.environ.get("ZS_DIAG_ORDNER", os.path.join(DJ, "MUSIK gekauft", "_Diagnose"))
WACHE = os.environ.get("ZS_GH_WACHE", os.path.join(DATEN, "wache.log"))
BIBLIOTHEK = "--bibliothek" in sys.argv          # nur die Bibliothek, mit viel Zeit (aus der Zentrale)
UEBERNEHMEN = "--uebernehmen" in sys.argv        # alte (weggelegte) Bibliothek retten und in die jetzige übernehmen
VOR_MIXXX = "--vor-mixxx" in sys.argv            # vor jedem Mixxx-Start (dj-einrichten): nie still eine leere Bibliothek
NUR_BIB = BIBLIOTHEK or UEBERNEHMEN or VOR_MIXXX
if VOR_MIXXX:
    ZEITGRENZE = float(os.environ.get("ZS_SH_ZEITGRENZE_VOR_MIXXX", "20"))
elif BIBLIOTHEK or UEBERNEHMEN:
    ZEITGRENZE = float(os.environ.get("ZS_SH_ZEITGRENZE_BIBLIOTHEK", "900"))
else:
    ZEITGRENZE = float(os.environ.get("ZS_SH_ZEITGRENZE", "12"))
# zuletzt gezählte Titel einer heilen Bibliothek – daran merkt die Selbstheilung, wenn sie plötzlich leer/klein ist
BIB_STAND = os.environ.get("ZS_BIB_STAND", os.path.join(DJ, ".bibliothek-stand.json"))
PROTOKOLL = os.path.join(DATEN, "selbstheilung.log")
STAND = os.path.join(DATEN, "selbstheilung.json")
MELDUNG = os.path.join(DATEN, ".selbstheilung-meldung")       # liest das Mischpult einmal und löscht ihn
REST_ALTER = 3600                       # Zwischendateien älter als 1 h sind Reste eines abgebrochenen Schreibens
KAPUTT_BEHALTEN = 3                     # je Datei so viele beiseitegelegte kaputte Fassungen
MAX_JSON = 8 * 1024 * 1024              # größere „Einstellungen“ gibt es nicht – nicht lesen
PROTOKOLL_MAX = 256 * 1024


class Zeitgrenze(BaseException):
    """Die Zeit ist um – wird von keinem „except Exception“ verschluckt."""


_ende = [0.0]
_ergebnis = {"repariert": [], "probleme": [], "hinweise": []}
NUR_PRUEFEN = "--nur-pruefen" in sys.argv


def rest():
    return _ende[0] - time.monotonic()


def _knapp(mindestens=0.2):
    if rest() < mindestens:
        raise Zeitgrenze()


def repariert(text):
    _ergebnis["repariert"].append(text)


def problem(text, laut=False):
    _ergebnis["probleme"].append(text)
    if laut:                                   # auch als Meldung im Mischpult, nicht nur in „Alles prüfen“
        _ergebnis.setdefault("laut", []).append(text)


def hinweis(text):
    _ergebnis["hinweise"].append(text)


def fortschritt(text):
    """Fortschritt für die Zentrale (Ausgabe des Notfall-Ablaufs „Bibliothek reparieren“). Beim Start geht sie ins Leere."""
    try:
        print(text, flush=True)
    except (OSError, ValueError):
        pass


def _zeitstempel():
    return time.strftime("%Y%m%d-%H%M%S")


def _rel(p):
    try:
        r = os.path.relpath(p, MEIN)
        return p if r.startswith("..") else r
    except ValueError:
        return p


def _lesen(pfad, n=MAX_JSON):
    with open(pfad, "rb") as f:
        return f.read(n + 1)


def _beiseite(pfad):
    """<pfad>.kaputt-<zeit> (umbenennen: kostet nichts); ältere kaputte Fassungen über KAPUTT_BEHALTEN weg."""
    ziel = f"{pfad}.kaputt-{_zeitstempel()}"
    os.replace(pfad, ziel)
    alte = sorted(glob.glob(glob.escape(pfad) + ".kaputt-*"), reverse=True)
    for p in alte[KAPUTT_BEHALTEN:]:
        try:
            if os.path.isdir(p):
                shutil.rmtree(p, ignore_errors=True)
            else:
                os.remove(p)
        except OSError:
            pass
    return ziel


# =============================================================================================================
# 1. Einstellungen (JSON)
# =============================================================================================================
def json_dateien():
    erg = []
    for muster in (os.path.join(MEIN, "tasten*.json"), os.path.join(DATEN, "*.json"), os.path.join(DATEN, ".*.json"),
                   os.path.join(DJ, "*.json"), os.path.join(DJ, ".*.json")):
        for p in sorted(glob.glob(muster)):
            if os.path.isfile(p) and not os.path.islink(p) and p not in erg and os.path.abspath(p) != os.path.abspath(STAND):
                erg.append(p)
    return erg


def pruefe_json(pfad):
    _knapp()
    try:
        inhalt = _lesen(pfad)
    except OSError as e:
        problem(f"{_rel(pfad)}: nicht lesbar ({e.strerror or e})")
        return
    if len(inhalt) > MAX_JSON or sicher.json_gueltig(inhalt):
        return
    bak = pfad + ".bak"
    try:
        bak_inhalt = _lesen(bak) if os.path.isfile(bak) else b""
    except OSError:
        bak_inhalt = b""
    gut = len(bak_inhalt) <= MAX_JSON and sicher.json_gueltig(bak_inhalt)
    art = "leer" if not inhalt.strip() else "kaputt"
    if NUR_PRUEFEN:
        problem(f"{_rel(pfad)}: {art}" + (" (gute .bak da)" if gut else ""))
        return
    with sicher.sperre(pfad, min(1.0, max(0.0, rest() - 0.5))):
        rechte = os.stat(pfad).st_mode & 0o7777            # Geheimes (diagnose.json: 0600) bleibt geheim
        ziel = _beiseite(pfad)
        if gut:
            sicher.datei_schreiben(pfad, bak_inhalt, rechte=rechte, sichern=False)
            repariert(f"{_rel(pfad)} war {art} → letzte gute Fassung (.bak) zurück · kaputte als {os.path.basename(ziel)}")
        else:
            repariert(f"{_rel(pfad)} war {art}, keine gute .bak → beiseitegelegt ({os.path.basename(ziel)}), "
                      "das Programm nimmt seine Vorgaben")


# =============================================================================================================
# 2. Reste
# =============================================================================================================
REST_ENDUNGEN = (".tmp", ".neu", ".teil")


def _alt(pfad, alter=REST_ALTER):
    try:
        return time.time() - os.lstat(pfad).st_mtime > alter
    except OSError:
        return False


def _weg(pfad, grund):
    if NUR_PRUEFEN:
        hinweis(f"Rest: {_rel(pfad)} ({grund})")
        return
    try:
        os.remove(pfad)
        _ergebnis.setdefault("reste", []).append(_rel(pfad))
    except OSError:
        pass


def _gehalten(pfad):
    """Hält jemand eine flock-Sperre auf dieser Datei? Im Zweifel ja (dann bleibt sie)."""
    import fcntl
    try:
        fd = os.open(pfad, os.O_RDONLY | os.O_NONBLOCK)
    except OSError:
        return True
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(fd, fcntl.LOCK_UN)
        return False
    except OSError:
        return True
    finally:
        os.close(fd)


def mixxx_laeuft():
    t = os.environ.get("ZS_SH_MIXXX_LAEUFT")
    if t is not None:
        return t == "1"
    return sicher.mixxx_laeuft()


def reste_aufraeumen():
    # Zwischendateien abgebrochener Schreibvorgänge (sicher_schreiben: .<name>.xxx.neu, hintergrund: .zs.tmp, Downloads .teil)
    # – nur Dateien, nur direkt in den Ordnern (die Update-Ordner räumt der Updater selbst auf: „Installation fortsetzen“)
    for ordner in (MEIN, DATEN, DJ, MIXXX):
        _knapp()
        try:
            namen = os.listdir(ordner)
        except OSError:
            continue
        for n in namen:
            p = os.path.join(ordner, n)
            if n.endswith(REST_ENDUNGEN) and os.path.isfile(p) and not os.path.islink(p) and _alt(p):
                _weg(p, "Zwischendatei älter als 1 h")
    # /tmp: nur eigene Reste (zynsimple-…, zs-…)
    _knapp()
    try:
        for n in os.listdir(TMP):
            p = os.path.join(TMP, n)
            if n.startswith(("zynsimple-", "zs-")) and n.endswith(REST_ENDUNGEN) and os.path.isfile(p) and _alt(p):
                _weg(p, "Zwischendatei älter als 1 h")
    except OSError:
        pass
    # /run: Sperr-Merker abgestürzter Prozesse (niemand hält sie mehr) und abgelaufene Merker
    _knapp()
    for p in glob.glob(os.path.join(RUN, "zynsimple-*.lock")):
        if os.path.isfile(p) and _alt(p) and not _gehalten(p):
            _weg(p, "Sperr-Merker ohne Halter")
    p = os.path.join(RUN, "zynsimple-dauertest.laeuft")
    if os.path.isfile(p) and _alt(p, 90):
        _weg(p, "Dauertest-Merker abgelaufen")
    # Mixxx: Lock-Dateien, wenn Mixxx nicht läuft
    _knapp()
    locks = [p for m in ("*.lck", "*.lock", "*.pid") for p in glob.glob(os.path.join(MIXXX, m)) if os.path.isfile(p)]
    if locks and not mixxx_laeuft():
        for p in locks:
            _weg(p, "Mixxx-Lock, Mixxx läuft nicht")
    n = len(_ergebnis.get("reste", []))
    if n:
        repariert(f"{n} Reste aufgeräumt ({', '.join(_ergebnis['reste'][:4])}{' …' if n > 4 else ''})")


# =============================================================================================================
# 3. mixxx.cfg
# =============================================================================================================
def cfg_gueltig(inhalt):
    if not inhalt or not inhalt.strip() or b"\0" in inhalt:
        return False
    text = inhalt.decode("utf-8", errors="replace")
    return any(z.strip().startswith("[") and z.strip().endswith("]") and len(z.strip()) > 2 for z in text.splitlines())


def pruefe_mixxx_cfg():
    _knapp()
    pfad = os.path.join(MIXXX, "mixxx.cfg")
    if not os.path.isfile(pfad):
        return
    try:
        inhalt = _lesen(pfad, 4 * 1024 * 1024)
    except OSError as e:
        return problem(f"mixxx.cfg nicht lesbar ({e})")
    bak = pfad + ".bak"
    if cfg_gueltig(inhalt):
        if NUR_PRUEFEN:
            return
        try:                                           # die gute Fassung aufheben (nur wenn sie sich geändert hat)
            alt = _lesen(bak, 4 * 1024 * 1024) if os.path.isfile(bak) else None
        except OSError:
            alt = None
        if alt != inhalt:
            try:
                sicher.datei_schreiben(bak, inhalt, sichern=False)
            except OSError:
                pass
        return
    try:
        bak_inhalt = _lesen(bak, 4 * 1024 * 1024) if os.path.isfile(bak) else b""
    except OSError:
        bak_inhalt = b""
    if NUR_PRUEFEN:
        return problem("mixxx.cfg kaputt" + (" (gute .bak da)" if cfg_gueltig(bak_inhalt) else ""))
    if mixxx_laeuft():
        return problem("mixxx.cfg kaputt, Mixxx läuft – nicht angefasst")
    ziel = _beiseite(pfad)
    if cfg_gueltig(bak_inhalt):
        sicher.datei_schreiben(pfad, bak_inhalt, sichern=False)
        repariert(f"mixxx.cfg war kaputt → letzte gute Fassung zurück · kaputte als {os.path.basename(ziel)}")
    else:
        repariert(f"mixxx.cfg war kaputt, keine gute .bak → beiseitegelegt ({os.path.basename(ziel)}); "
                  "das DJ-Pult legt sie beim Start neu an")


# =============================================================================================================
# 4. Mixxx-Bibliothek
# =============================================================================================================
def _verbinden(pfad, nur_lesen=False):
    if nur_lesen:
        con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True, timeout=1.0)
    else:
        con = sqlite3.connect(pfad, timeout=1.0)
    grenze = time.monotonic() + max(0.1, rest() - 0.3)
    con.set_progress_handler(lambda: 1 if time.monotonic() > grenze else 0, 20000)   # bricht lange Abfragen ab
    return con


def db_pruefen(pfad, nur_lesen=False):
    """→ "ok" · "kaputt: …" · "zeit" (nicht fertig geworden – kein Urteil)"""
    try:
        con = _verbinden(pfad, nur_lesen)
        try:
            zeilen = con.execute("PRAGMA quick_check").fetchall()
            if not any(r[0] == "library" for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")):
                return "kaputt: keine Tabelle library"
        finally:
            con.close()
    except sqlite3.DatabaseError as e:
        # Nur was nachweislich KAPUTT heißt, löst eine Reparatur (und damit evtl. das Einspielen einer Sicherung) aus.
        # Gesperrt, beschäftigt, Zeitgrenze, nicht zu öffnen (Rechte, Laufwerk weg), Ein-/Ausgabefehler: kein Urteil –
        # beim nächsten Start wieder. Nie eine Sicherung zurück, nur weil etwas kurz gesperrt oder langsam war.
        t = str(e).lower()
        if any(w in t for w in ("malformed", "not a database", "corrupt", "file is encrypted")):
            return f"kaputt: {e}"
        return "zeit"
    text = "; ".join(str(r[0]) for r in zeilen[:3])
    return "ok" if text == "ok" else f"kaputt: {text[:200]}"


def _db_dateien(pfad):
    return [pfad + e for e in ("-wal", "-shm", "-journal")]


def _wal_aufraeumen(pfad):
    """WAL/SHM-Reste: Checkpoint (Inhalt wandert in die Bibliothek), danach leere WAL und verwaiste SHM weg."""
    wal, shm = pfad + "-wal", pfad + "-shm"
    if not (os.path.exists(wal) or os.path.exists(shm)) or NUR_PRUEFEN:
        return
    try:
        con = _verbinden(pfad)
        try:
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            con.close()
    except sqlite3.Error as e:
        return hinweis(f"Bibliothek: WAL nicht eingearbeitet ({e})")
    weg = []
    try:
        if os.path.exists(wal) and os.path.getsize(wal) == 0:
            os.remove(wal)
            weg.append("WAL")
        if os.path.exists(shm) and not os.path.exists(wal):
            os.remove(shm)
            weg.append("SHM")
    except OSError:
        pass
    if weg:
        hinweis("Bibliothek: " + "/".join(weg) + "-Reste aufgeräumt")


def _einsetzen(pfad, neu):
    """Geprüfte neue Bibliothek an die Stelle der kaputten (deren Begleitdateien gehören zur kaputten Fassung)."""
    _fsync(neu)
    for p in _db_dateien(pfad):
        try:
            os.remove(p)
        except OSError:
            pass
    os.replace(neu, pfad)


def _neu_weg(neu):
    for p in [neu] + _db_dateien(neu):
        try:
            os.remove(p)
        except OSError:
            pass


def _kopieren_mit_wal(quelle, ziel):
    """Datei samt WAL/Journal kopieren (die Kopie der kaputten Fassung bleibt dabei unangetastet)."""
    _neu_weg(ziel)
    shutil.copyfile(quelle, ziel)
    for p in _db_dateien(quelle):
        if os.path.exists(p):
            shutil.copyfile(p, ziel + p[len(quelle):])


def _versuch_reindex(kopie, neu):
    """„Rowid out of order“, „wrong # of entries in index“ – oft ist nur ein Index kaputt: REINDEX auf einer Arbeitskopie."""
    if rest() < 1:
        return False
    try:
        _kopieren_mit_wal(kopie, neu)
        con = _verbinden(neu)
        try:
            con.execute("REINDEX")
            con.commit()
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            con.close()
    except sqlite3.OperationalError as e:
        _zeit_vorbei(e)
        return False
    except (sqlite3.Error, OSError):
        return False
    return db_pruefen(neu) == "ok"


def _versuch_recover(kopie, neu):
    werkzeug = os.environ.get("ZS_SH_SQLITE3", shutil.which("sqlite3") or "")    # "" = so tun, als fehlte es (Tests)
    if not werkzeug or not os.path.isfile(werkzeug) or rest() < 1:
        return False
    _neu_weg(neu)
    a = None
    try:
        a = subprocess.Popen([werkzeug, kopie, ".recover"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             stdin=subprocess.DEVNULL)
        b = subprocess.run([werkzeug, neu], stdin=a.stdout, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=max(0.5, rest() - 0.5))
        a.stdout.close()
        try:
            a.wait(timeout=1)
        except subprocess.TimeoutExpired:
            a.kill()
        return b.returncode == 0 and os.path.isfile(neu) and db_pruefen(neu) == "ok"
    except (OSError, subprocess.SubprocessError):
        try:
            a.kill()
        except Exception:
            pass
        return False


def _versuch_vacuum(kopie, neu):
    if rest() < 0.5:
        return False
    _neu_weg(neu)
    try:
        con = _verbinden(kopie)
        try:
            con.execute("VACUUM INTO ?", (neu,))
        finally:
            con.close()
    except sqlite3.OperationalError as e:
        _zeit_vorbei(e)
        return False
    except sqlite3.Error:
        return False
    return os.path.isfile(neu) and db_pruefen(neu) == "ok"


# ---------------------------------------------------------------------------------------------------- Python-Rettung
def _zeit_vorbei(e):
    """Hat der Fortschritts-Wächter (_verbinden) die Abfrage abgebrochen? Dann ist die Zeit um – nicht „kaputt“."""
    if "interrupt" in str(e).lower() and rest() < 0.5:
        raise Zeitgrenze()


def _n(name):
    return '"' + str(name).replace('"', '""') + '"'


def _quelle_oeffnen(pfad):
    """Kaputte Bibliothek nur lesend öffnen; writable_schema nur, wenn das Schema sonst nicht lesbar ist."""
    con = _verbinden(pfad, nur_lesen=True)
    try:
        con.execute("SELECT count(*) FROM sqlite_master").fetchone()
        return con
    except sqlite3.OperationalError as e:
        _zeit_vorbei(e)
    except sqlite3.DatabaseError:
        pass
    try:
        con.execute("PRAGMA writable_schema = ON")          # „malformed database schema“: Einträge roh lesen
    except sqlite3.Error:
        pass
    return con


def _schema(con):
    """Einträge aus sqlite_master (type, name, tbl_name, sql) – so viele wie lesbar, auch um kaputte Seiten herum."""
    stat = {"fehler": 0}
    erg = [w for _, w in _zeilen(con, "sqlite_master", ("type", "name", "tbl_name", "sql"), False, stat)]
    return [r for r in erg if isinstance(r[3], str) and r[3].strip() and not str(r[1]).startswith("sqlite_")]


def _schema_vorlage():
    """Schema aus einer Bibliotheks-Sicherung – ergänzt Tabellen und Indizes, deren Eintrag in der kaputten Bibliothek
    nicht mehr lesbar ist (sie bleiben leer, aber Mixxx findet alle Tabellen, die es erwartet). Eine eigene Vorlage gibt
    es nicht: Mixxx legt sein Schema selbst an, wenn die Bibliothek fehlt (res/schema.xml), dj-einrichten hat keins."""
    for pfad in _bib_sicherungen():
        try:
            con = _verbinden(pfad, nur_lesen=True)
            try:
                sch = _schema(con)
            finally:
                con.close()
            if any(r[0] == "table" and r[1] == "library" for r in sch):
                return sch, os.path.basename(pfad)
        except sqlite3.Error:
            pass
    return [], ""


def _rowid_alias(spalten_info):
    """Ist eine Spalte INTEGER PRIMARY KEY (= rowid)? Dann wird die rowid über sie mitgenommen."""
    pk = [r for r in spalten_info if r[5]]
    return len(pk) == 1 and str(pk[0][2]).strip().upper() == "INTEGER"


def _zeilen(src, tabelle, spalten, ohne_rowid, stat):
    """Alle lesbaren Zeilen: (rowid, werte). Bei „database disk image is malformed“ hinter der letzten guten rowid in
    wachsenden Sprüngen weiterlesen, danach von oben rückwärts bis zur kaputten Stelle (fängt, was ein Sprung übersprang)."""
    q, cols = _n(tabelle), ", ".join(_n(c) for c in spalten)
    if ohne_rowid:
        try:
            for r in src.execute(f"SELECT {cols} FROM {q}"):
                yield None, r
        except sqlite3.OperationalError as e:
            _zeit_vorbei(e)
            stat["fehler"] += 1
        except sqlite3.DatabaseError:
            stat["fehler"] += 1
        return
    unten, sprung, versuche, grenze = None, 0, 0, 2 ** 63 - 1
    while versuche < 4000:
        versuche += 1
        if unten is not None and unten + sprung >= grenze:
            break
        try:
            if unten is None:
                cur = src.execute(f"SELECT rowid, {cols} FROM {q} ORDER BY rowid")
            else:
                cur = src.execute(f"SELECT rowid, {cols} FROM {q} WHERE rowid > ? ORDER BY rowid", (unten + sprung,))
            for r in cur:
                if unten is None or r[0] > unten:
                    unten = r[0]
                sprung = 0
                yield r[0], r[1:]
            break                                                  # bis zum Ende gelesen
        except sqlite3.OperationalError as e:
            _zeit_vorbei(e)
        except sqlite3.DatabaseError:
            pass
        stat["fehler"] += 1                                        # nur nach einem Lesefehler kommt man hierher
        if unten is None:
            unten = -(2 ** 63)
        sprung = 1 if sprung == 0 else sprung * 2
    if not stat["fehler"]:
        return
    try:                                                           # rückwärts von oben bis zur kaputten Stelle
        for r in src.execute(f"SELECT rowid, {cols} FROM {q} ORDER BY rowid DESC"):
            if unten is not None and r[0] <= unten:
                break
            yield r[0], r[1:]
    except sqlite3.OperationalError as e:
        _zeit_vorbei(e)
    except sqlite3.DatabaseError:
        pass


def _versuch_python(kopie, neu, vorlage_erlaubt=True):
    """Rettung ohne Zusatzwerkzeug: neue Bibliothek mit demselben Schema, Tabelle für Tabelle alle lesbaren Zeilen.
    → (ok, text). ok nur, wenn die neue Bibliothek quick_check = ok hat."""
    if rest() < 1:
        return False, ""
    _neu_weg(neu)
    try:
        src = _quelle_oeffnen(kopie)
    except sqlite3.Error as e:
        return False, f"nicht zu öffnen ({e})"
    try:
        schema, woher = _schema(src), ""
        if vorlage_erlaubt:
            vorlage, quelle = _schema_vorlage()
            da = {r[1] for r in schema}
            fehlt = [r for r in vorlage if r[1] not in da]
            if fehlt:
                schema += fehlt
                woher = f"{len(fehlt)} fehlende Einträge aus {quelle}, bleiben leer"
        tabellen = [r for r in schema if r[0] == "table"]
        if not tabellen:
            return False, "kein lesbares Schema (sqlite_master zerstört, keine Sicherung als Vorlage)"
        fortschritt(f"  Schema: {len(tabellen)} Tabellen" + (f" ({woher})" if woher else ""))
        dst = sqlite3.connect(neu, timeout=1.0, isolation_level=None)
        grenze = time.monotonic() + max(0.1, rest() - 0.3)
        dst.set_progress_handler(lambda: 1 if time.monotonic() > grenze else 0, 20000)
        stat_alle, check_aus = {}, False
        try:
            dst.execute("PRAGMA journal_mode = MEMORY")
            dst.execute("PRAGMA synchronous = OFF")
            for pragma in ("user_version", "application_id"):      # Mixxx führt seine Schema-Version selbst, sicher ist sicher
                try:
                    v = int(src.execute(f"PRAGMA {pragma}").fetchone()[0])
                    if v:
                        dst.execute(f"PRAGMA {pragma} = {v}")
                except (sqlite3.Error, TypeError, ValueError):
                    pass
            dst.execute("BEGIN")
            for r in tabellen:                                    # 1. Tabellen
                try:
                    dst.execute(r[3])
                except sqlite3.Error as e:
                    fortschritt(f"  Tabelle {r[1]} lässt sich nicht anlegen: {e}")
            for r in schema:                                      # 2. Indizes gleich mit (UNIQUE hält Doppeltes draußen)
                if r[0] == "index":
                    try:
                        dst.execute(r[3])
                    except sqlite3.Error as e:
                        fortschritt(f"  Index {r[1]} lässt sich nicht anlegen: {e}")
            for r in tabellen:                                    # 3. Zeilen
                name = r[1]
                info = dst.execute(f"PRAGMA table_info({_n(name)})").fetchall()
                if not info:
                    continue
                spalten = [i[1] for i in info]
                ohne_rowid = "WITHOUT ROWID" in r[3].upper()
                mit_rowid = not ohne_rowid and not _rowid_alias(info)
                ziel = ([] if not mit_rowid else ["rowid"]) + spalten
                sql = f"INSERT INTO {_n(name)} ({', '.join(_n(c) for c in ziel)}) VALUES ({', '.join('?' * len(ziel))})"
                stat = {"gelesen": 0, "kopiert": 0, "fehler": 0, "doppelt": 0}
                for rowid, werte in _zeilen(src, name, spalten, ohne_rowid, stat):
                    stat["gelesen"] += 1
                    werte = ([rowid] if mit_rowid else []) + list(werte)
                    for _ in range(2):
                        try:
                            dst.execute(sql, werte)
                            stat["kopiert"] += 1
                        except sqlite3.IntegrityError as e:
                            if "CHECK" in str(e).upper() and not check_aus:
                                dst.execute("PRAGMA ignore_check_constraints = ON")   # nur wenn nötig
                                check_aus = True
                                continue
                            stat["doppelt"] += 1
                        except sqlite3.InterfaceError:
                            stat["doppelt"] += 1
                        break
                    if stat["gelesen"] % 5000 == 0:
                        fortschritt(f"  {name}: {stat['gelesen']} Zeilen …")
                stat_alle[name] = stat
                fortschritt(f"  {name}: {stat['kopiert']} Zeilen übernommen"
                            + (f", {stat['fehler']} Lesefehler" if stat["fehler"] else "")
                            + (f", {stat['doppelt']} doppelt/ungültig" if stat["doppelt"] else ""))
            try:                                                  # 4. AUTOINCREMENT-Zähler: nie unter die höchste id
                seq = src.execute("SELECT name, seq FROM sqlite_sequence").fetchall()
            except sqlite3.Error:
                seq = []
            try:
                for name, wert in seq:
                    if name in stat_alle:
                        dst.execute("UPDATE sqlite_sequence SET seq = max(seq, ?) WHERE name = ?", (wert, name))
                        dst.execute("INSERT INTO sqlite_sequence (name, seq) SELECT ?, ? WHERE NOT EXISTS "
                                    "(SELECT 1 FROM sqlite_sequence WHERE name = ?)", (name, wert, name))
            except sqlite3.Error:
                pass
            for r in schema:                                      # 5. Trigger und Ansichten erst jetzt (feuern nicht)
                if r[0] in ("trigger", "view"):
                    try:
                        dst.execute(r[3])
                    except sqlite3.Error:
                        pass
            dst.execute("COMMIT")
            if check_aus:
                dst.execute("PRAGMA ignore_check_constraints = OFF")
            dst.execute("PRAGMA journal_mode = DELETE")
        finally:
            dst.close()
    except sqlite3.OperationalError as e:
        _zeit_vorbei(e)
        return False, f"Fehler beim Schreiben ({e})"
    except sqlite3.Error as e:
        return False, f"Fehler ({e})"
    finally:
        src.close()
    _fsync(neu)
    befund = db_pruefen(neu)
    if befund != "ok":
        return False, f"neue Bibliothek nicht heil ({befund})"
    fehler = sum(x["fehler"] for x in stat_alle.values())
    return True, (f"{sum(x['kopiert'] for x in stat_alle.values())} Zeilen in {len(stat_alle)} Tabellen"
                  + (f", {fehler} Lesefehler umgangen" if fehler else ""))


def _fsync(pfad):
    try:
        fd = os.open(pfad, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass


# ---------------------------------------------------------------------------------------------------- Sicherungen
def _bib_sicherungen():
    """Bibliotheks-Sicherungen (tägliche Kopie der Zentrale, auf der Karte), neueste zuerst."""
    try:
        return sorted(glob.glob(os.path.join(BIB_SICHERUNGEN, "mixxxdb-*.sqlite")), key=os.path.getmtime, reverse=True)
    except OSError:
        return []


def _versuch_sicherung(neu, stat=None):
    """Neueste heile Bibliothek aus einer Sicherung: erst die täglichen Bibliotheks-Sicherungen, dann die ZIPs der
    Zentrale (sicherungen/*.zip, Eintrag dj/.mixxx/mixxxdb.sqlite). stat zählt, was es gab (für eine klare Meldung)."""
    stat = stat if stat is not None else {}
    stat.update(bib=0, zips=0, mit=0, kaputt=0)
    for p in _bib_sicherungen():
        stat["bib"] += 1
        if rest() < 1:
            return None
        try:
            _neu_weg(neu)
            shutil.copyfile(p, neu)
            if db_pruefen(neu) == "ok" and _titel_zahl(neu) > 0:
                return os.path.basename(p)
            stat["kaputt"] += 1
        except OSError:
            pass
    name = os.path.relpath(os.path.join(MIXXX, "mixxxdb.sqlite"), MEIN).replace(os.sep, "/")
    try:
        zips = sorted(glob.glob(os.path.join(SICHERUNGEN, "*.zip")), key=lambda p: os.path.getmtime(p), reverse=True)
    except OSError:
        zips = []
    for z in zips:
        stat["zips"] += 1
        if rest() < 1:
            return None
        try:
            with zipfile.ZipFile(z) as zf:
                if name not in zf.namelist():
                    continue
                stat["mit"] += 1
                _neu_weg(neu)
                with zf.open(name) as q, open(neu, "wb") as f:
                    shutil.copyfileobj(q, f, 1 << 20)
            if db_pruefen(neu) == "ok":
                return os.path.basename(z)
            stat["kaputt"] += 1
        except (OSError, zipfile.BadZipFile, RuntimeError, ValueError):
            pass
    return None


def _sicherungs_text(stat):
    """Klartext, warum keine Sicherung half."""
    if not stat:
        return "keine Sicherung geprüft"
    teile = []
    if not stat.get("bib") and not stat.get("zips"):
        return (f"keine Sicherung da (weder {_rel(BIB_SICHERUNGEN)} noch {_rel(SICHERUNGEN)}/*.zip"
                + (" – liegen die Sicherungen auf dem USB-Speicher, ist er beim Start noch nicht eingehängt" if
                   os.path.isfile(os.path.join(DATEN, "usbspeicher.json")) else "") + ")")
    if stat.get("bib"):
        teile.append(f"{stat['bib']} Bibliotheks-Sicherung(en)")
    if stat.get("zips"):
        teile.append(f"{stat['zips']} ZIP-Sicherung(en), {stat.get('mit', 0)} mit Bibliothek")
    if stat.get("kaputt"):
        teile.append(f"{stat['kaputt']} davon ebenfalls beschädigt")
    return "keine heile Sicherung: " + ", ".join(teile)


def _titel_zahl(pfad):
    """Wie viele Titel stehen in der Bibliothek? -1 = nicht lesbar / keine Titel-Tabelle."""
    try:
        con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True, timeout=1)
        try:
            return con.execute("SELECT COUNT(*) FROM library").fetchone()[0]
        finally:
            con.close()
    except sqlite3.Error:
        return -1


def _titel_erwartet(pfad):
    """Wie viele Titel hatte die kaputte Bibliothek ungefähr? Zählen über die Tabelle und über jeden ihrer Indizes
    (ein Index kann heil sein, wenn Tabellenseiten kaputt sind). -1 = unbekannt."""
    zahlen = []
    try:
        con = _quelle_oeffnen(pfad)
    except sqlite3.Error:
        return -1
    try:
        try:
            zahlen.append(con.execute("SELECT COUNT(*) FROM library").fetchone()[0])
        except sqlite3.OperationalError as e:
            _zeit_vorbei(e)
        except sqlite3.DatabaseError:
            pass
        try:
            indizes = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='library'")]
        except sqlite3.DatabaseError:
            indizes = []
        for i in indizes:
            try:
                zahlen.append(con.execute(f"SELECT COUNT(*) FROM library INDEXED BY {_n(i)}").fetchone()[0])
            except sqlite3.OperationalError as e:
                _zeit_vorbei(e)
            except sqlite3.DatabaseError:
                pass
    finally:
        con.close()
    return max(zahlen) if zahlen else -1


def _genug(gerettet, erwartet):
    """„Die meisten Titel“: mindestens die Hälfte dessen, was die kaputte Bibliothek noch erkennen lässt."""
    return gerettet > 0 and (erwartet <= 0 or gerettet * 2 >= erwartet)


# ---------------------------------------------------------------------------------------------------- leer / kleiner
def _stand_lesen():
    try:
        with open(BIB_STAND, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _kaputte_kopien(pfad, alle=False):
    """Beiseitegelegte kaputte Fassungen, neueste zuerst – ohne alle=True nur die noch nicht übernommenen."""
    erg = sorted(glob.glob(glob.escape(pfad) + ".kaputt-*[0-9]"), reverse=True)
    return erg if alle else [p for p in erg if not os.path.exists(p + ".uebernommen")]


def _kennung(pfad):
    """Größe + Änderungszeit der Bibliothek (samt WAL): gleich = seit der letzten heilen Prüfung nicht angefasst."""
    try:
        return [[os.stat(p).st_size, os.stat(p).st_mtime_ns] for p in [pfad] + _db_dateien(pfad) if os.path.exists(p)]
    except OSError:
        return None


def _stand_pruefen(pfad):
    """Titel zählen und mit dem letzten Stand vergleichen: ist die Bibliothek plötzlich leer oder viel kleiner (Mixxx hat
    eine neue angelegt, eine kaputte wurde ersetzt), wird das deutlich gemeldet – nie still hingenommen."""
    n = _titel_zahl(pfad)
    if n < 0:
        return
    st = _stand_lesen()
    vorher = int(st.get("titel", 0) or 0)
    if vorher >= 20 and n * 2 < vorher:
        kopien = _kaputte_kopien(pfad)
        problem(f"Mixxx-Bibliothek ist viel kleiner als zuletzt: {n} statt {vorher} Titel (gezählt "
                f"{time.strftime('%d.%m. %H:%M', time.localtime(st.get('zeit', 0)))})"
                + (f" – die weggelegte Fassung {os.path.basename(kopien[0])} lässt sich übernehmen: Zentrale → "
                   "🩺 Alles prüfen → „Alte Bibliothek retten und übernehmen“" if kopien else
                   " – keine weggelegte Fassung da; Zentrale → 🛟 Sichern → Sicherung zurückspielen"), laut=True)
        if kopien:
            return                                         # Stand bleibt, bis übernommen ist – die Meldung bleibt sichtbar
    kennung = _kennung(pfad)
    if n == vorher and st.get("zeit") and st.get("kennung") == kennung:
        return                                             # unverändert: nichts schreiben
    try:
        sicher.json_schreiben(BIB_STAND, {"titel": n, "zeit": int(time.time()), "kennung": kennung}, sichern=False)
    except OSError:
        pass


def _fehlt(pfad):
    """Die Bibliothek fehlt. Gab es vorher eine mit Titeln, nie still eine leere entstehen lassen: aus der weggelegten
    kaputten Fassung retten oder aus einer Sicherung zurückholen (was mehr Titel hat) – sonst deutlich melden."""
    vorher = int(_stand_lesen().get("titel", 0) or 0)
    kopien = _kaputte_kopien(pfad)
    if vorher <= 0 and not kopien:
        if BIBLIOTHEK:
            hinweis("Mixxx-Bibliothek: gibt es noch nicht – entsteht beim ersten Start des DJ-Pults")
        return
    fortschritt(f"Mixxx-Bibliothek fehlt (zuletzt {vorher} Titel) – suche, was sich zurückholen lässt …")
    neu, aus_sich = pfad + ".heil.neu", pfad + ".sicherung.neu"
    try:
        gerettet, quelle_k = -1, ""
        for k in kopien[:1]:
            ok, text = _versuch_python(k, neu)
            if ok:
                gerettet, quelle_k = _titel_zahl(neu), os.path.basename(k)
        sstat = {}
        quelle = _versuch_sicherung(aus_sich, sstat)
        n_sich = _titel_zahl(aus_sich) if quelle else -1
        if mixxx_laeuft():
            return problem("Mixxx-Bibliothek fehlt – Mixxx wurde inzwischen gestartet, nichts zurückgeholt", laut=True)
        if quelle and n_sich > max(gerettet, 0):
            _einsetzen(pfad, aus_sich)
            return _laut_repariert(f"Mixxx-Bibliothek fehlte (zuletzt {vorher} Titel) → aus der Sicherung {quelle} "
                                   f"zurückgeholt, {n_sich} Titel")
        if gerettet > 0:
            _einsetzen(pfad, neu)
            return _laut_repariert(f"Mixxx-Bibliothek fehlte (zuletzt {vorher} Titel) → aus der weggelegten Fassung "
                                   f"{quelle_k} gerettet, {gerettet} Titel")
        problem(f"Mixxx-Bibliothek fehlt (zuletzt {vorher} Titel) und nichts ließ sich zurückholen "
                f"({_sicherungs_text(sstat)}) – Mixxx legt eine neue, leere an und liest die Musik neu ein; Sterne, "
                "Playlists, Kisten und Hotcues fehlen dann. Zentrale → 🛟 Sichern", laut=True)
    finally:
        for p in [neu, aus_sich] + _db_dateien(neu) + _db_dateien(aus_sich):
            try:
                os.remove(p)
            except OSError:
                pass


def _laut_repariert(text):
    repariert(text)
    _ergebnis.setdefault("laut", []).append(text)


# ---------------------------------------------------------------------------------------------------- übernehmen
def uebernahme(pfad):
    """„Alte Bibliothek retten und übernehmen“: die neueste weggelegte kaputte Fassung (oder die als Argument genannte)
    retten und Titel, Werte, Hotcues, Kisten und Playlists in die jetzige Bibliothek übernehmen (bibliothek_uebernahme)."""
    if mixxx_laeuft():
        return problem("Mixxx-Bibliothek: nichts übernommen – Mixxx läuft. Erst ins Mischpult wechseln, dann nochmal")
    argument = [a for a in sys.argv[sys.argv.index("--uebernehmen") + 1:] if not a.startswith("--")]
    if argument:
        kopie = os.path.join(MIXXX, os.path.basename(argument[0]))       # nur aus dem Bibliotheks-Ordner
    else:
        kopien = _kaputte_kopien(pfad)
        kopie = kopien[0] if kopien else ""
    if not kopie or not os.path.isfile(kopie):
        return problem("Mixxx-Bibliothek: keine weggelegte alte Fassung (mixxxdb.sqlite.kaputt-…) zum Übernehmen da")
    fortschritt(f"SCHRITT 1/4 Rette die alte Fassung {os.path.basename(kopie)} …")
    alt = pfad + ".alt.neu"
    arbeit = pfad + ".uebernahme.neu"
    try:
        if db_pruefen(kopie, nur_lesen=True) == "ok":
            _neu_weg(alt)
            shutil.copyfile(kopie, alt)
        else:
            ok, text = _versuch_python(kopie, alt)
            fortschritt(f"  {text}")
            if not ok:
                return problem(f"Mixxx-Bibliothek: die alte Fassung {os.path.basename(kopie)} ließ sich nicht retten ({text})")
        n_alt = _titel_zahl(alt)
        fortschritt(f"  gerettet: {n_alt} Titel")
        if not os.path.isfile(pfad):
            fortschritt("SCHRITT 4/4 Keine jetzige Bibliothek – die gerettete wird eingesetzt …")
            _einsetzen(pfad, alt)
            _markieren(kopie)
            return repariert(f"Mixxx-Bibliothek: alte Fassung {os.path.basename(kopie)} gerettet und eingesetzt, {n_alt} Titel")
        fortschritt("SCHRITT 2/4 Prüfe die jetzige Bibliothek …")
        befund = db_pruefen(pfad)
        if befund != "ok":
            return problem(f"Mixxx-Bibliothek: die jetzige ist selbst beschädigt ({befund[:80]}) – erst „Bibliothek reparieren“")
        n_vorher = _titel_zahl(pfad)
        fortschritt(f"  jetzt: {n_vorher} Titel")
        fortschritt("SCHRITT 3/4 Übernehme Titel, Sterne, BPM, Tonart, Hotcues, Kisten und Playlists …")
        _neu_weg(arbeit)
        q = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True, timeout=5)
        z_ = sqlite3.connect(arbeit)
        try:
            q.backup(z_)
        finally:
            z_.close()
            q.close()
        import bibliothek_uebernahme
        a = sqlite3.connect(f"file:{alt}?mode=ro", uri=True, timeout=5)
        n = sqlite3.connect(arbeit, timeout=5)
        try:
            zahl = bibliothek_uebernahme.uebernehmen(a, n, fortschritt=fortschritt)
            n.commit()
        except (sqlite3.Error, ValueError) as e:
            n.rollback()
            return problem(f"Mixxx-Bibliothek: Übernehmen ging nicht ({e}) – nichts geändert")
        finally:
            a.close()
            n.close()
        fortschritt("SCHRITT 4/4 Prüfe das Ergebnis und setze es ein …")
        if db_pruefen(arbeit) != "ok":
            return problem("Mixxx-Bibliothek: das Ergebnis war nicht heil – nichts geändert")
        if mixxx_laeuft():
            return problem("Mixxx-Bibliothek: Mixxx wurde inzwischen gestartet – nichts geändert")
        vorher = f"{pfad}.vor-uebernahme-{_zeitstempel()}"
        shutil.copyfile(pfad, vorher)                     # Rückweg: die jetzige Fassung bleibt liegen
        for alte in sorted(glob.glob(glob.escape(pfad) + ".vor-uebernahme-*"), reverse=True)[KAPUTT_BEHALTEN:]:
            try:
                os.remove(alte)
            except OSError:
                pass
        _einsetzen(pfad, arbeit)
        _markieren(kopie)
        n_nach = _titel_zahl(pfad)
        try:
            sicher.json_schreiben(BIB_STAND, {"titel": n_nach, "zeit": int(time.time())}, sichern=False)
        except OSError:
            pass
        repariert(f"Mixxx-Bibliothek: alte Fassung {os.path.basename(kopie)} übernommen – {n_vorher} → {n_nach} Titel, "
                  f"Werte bei {zahl['werte']} Titeln ergänzt, {zahl['cues']} Cues, {zahl['kisten_titel']} Kisten-Einträge, "
                  f"{zahl['playlists']} Playlists · vorher: {os.path.basename(vorher)}")
    finally:
        for p in [alt, arbeit] + _db_dateien(alt) + _db_dateien(arbeit):
            try:
                os.remove(p)
            except OSError:
                pass


def _markieren(kopie):
    try:
        with open(kopie + ".uebernommen", "w", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S\n"))
    except OSError:
        pass


def pruefe_mixxx_db():
    _knapp(0.5)
    pfad = os.path.join(MIXXX, "mixxxdb.sqlite")
    if UEBERNEHMEN:
        return uebernahme(pfad)
    if mixxx_laeuft():
        if BIBLIOTHEK:
            return problem("Mixxx-Bibliothek nicht repariert – Mixxx läuft. Erst ins Mischpult wechseln, dann nochmal")
        return hinweis("Bibliothek nicht geprüft – Mixxx läuft")
    if not os.path.isfile(pfad):
        if not NUR_PRUEFEN:
            return _fehlt(pfad)
        return
    if VOR_MIXXX and _kennung(pfad) and _stand_lesen().get("kennung") == _kennung(pfad):
        return _stand_pruefen(pfad)                        # seit der letzten heilen Prüfung unverändert: Mixxx startet gleich
    fortschritt("SCHRITT 1/6 Prüfe die Bibliothek (quick_check) …")
    befund = db_pruefen(pfad, nur_lesen=NUR_PRUEFEN)
    if befund == "zeit":
        return hinweis("Bibliothek: keine sichere Aussage (gesperrt, Zeitgrenze oder nicht lesbar) – nichts geändert, beim nächsten Start wieder")
    if befund == "ok":
        if BIBLIOTHEK:
            hinweis(f"Mixxx-Bibliothek ist unversehrt ({max(_titel_zahl(pfad), 0)} Titel) – nichts zu tun")
        _wal_aufraeumen(pfad)
        if not NUR_PRUEFEN:
            _stand_pruefen(pfad)
        return
    if NUR_PRUEFEN:
        return problem(f"Mixxx-Bibliothek {befund}")
    fortschritt(f"  Befund: {befund[8:300]}")
    # kaputt: erst eine Kopie (samt WAL) beiseite, dann reparieren
    try:
        frei = shutil.disk_usage(MIXXX).free
        groesse = os.path.getsize(pfad)
    except OSError:
        frei, groesse = 0, 1
    if frei < 3 * groesse + (50 << 20):
        return problem(f"Mixxx-Bibliothek {befund} – zu wenig Platz für eine Reparatur")
    kopie = f"{pfad}.kaputt-{_zeitstempel()}"
    shutil.copyfile(pfad, kopie)
    for p in _db_dateien(pfad):
        if os.path.exists(p):
            shutil.copyfile(p, kopie + p[len(pfad):])
    for alt in sorted(glob.glob(glob.escape(pfad) + ".kaputt-*[0-9]"), reverse=True)[KAPUTT_BEHALTEN:]:
        for p in [alt] + _db_dateien(alt):
            try:
                os.remove(p)
            except OSError:
                pass
    neu = pfad + ".heil.neu"
    aus_sich = pfad + ".sicherung.neu"
    kurz = " ".join(befund[8:].replace("*** in database main ***", "").split())[:80]
    try:
        erwartet = _titel_erwartet(kopie)
        fortschritt(f"  Kopie der kaputten Fassung: {os.path.basename(kopie)} · erkennbar: "
                    + (f"{erwartet} Titel" if erwartet >= 0 else "Titelzahl unbekannt"))
        # Rettung zählt nur, wenn danach wirklich (die meisten) Titel drinstehen – und nicht weniger als in der Sicherung
        gerettet, wie, versucht = -1, "", []
        for nr, (name, versuch) in enumerate((("REINDEX (Indizes neu aufbauen)", _versuch_reindex),
                                              (".recover (sqlite3-Werkzeug)", _versuch_recover),
                                              ("VACUUM INTO", _versuch_vacuum),
                                              ("Python-Rettung (Zeile für Zeile)", None)), 2):
            fortschritt(f"SCHRITT {nr}/6 {name} …")
            if versuch is None:
                ok, text = _versuch_python(kopie, neu)
                fortschritt(f"  {text}" if text else "  –")
            else:
                ok, text = versuch(kopie, neu), ""
            if not ok:
                if name.startswith(".recover") and not os.environ.get("ZS_SH_SQLITE3", shutil.which("sqlite3") or ""):
                    fortschritt("  sqlite3-Werkzeug fehlt – übersprungen")
                    continue
                fortschritt("  hat nicht gereicht")
                versucht.append(name.split(" ")[0])
                continue
            n = _titel_zahl(neu)
            if not _genug(n, erwartet):
                fortschritt(f"  neue Bibliothek heil, aber nur {n} von {erwartet} Titeln – nicht genug")
                versucht.append(name.split(" ")[0])
                continue
            gerettet = n
            wie = {"REINDEX": "Indizes neu aufgebaut (REINDEX)", ".recover": "gerettet (.recover)",
                   "VACUUM": "neu geschrieben (VACUUM)"}.get(name.split(" ")[0], f"Zeile für Zeile gerettet ({text})")
            fortschritt(f"  ✓ heil, {n} Titel" + (f" von {erwartet}" if erwartet > 0 else ""))
            break
        fortschritt("SCHRITT 6/6 Sicherungen vergleichen …")
        sstat = {}
        quelle = _versuch_sicherung(aus_sich, sstat)
        n_sich = _titel_zahl(aus_sich) if quelle else -1
        if mixxx_laeuft():                                        # inzwischen gestartet? Dann nichts unter ihm austauschen
            return problem(f"Mixxx-Bibliothek {befund[:80]} – Mixxx wurde während der Reparatur gestartet, nichts "
                           f"ausgetauscht. Kopie: {os.path.basename(kopie)}")
        if quelle and n_sich > max(gerettet, 0):
            _einsetzen(pfad, aus_sich)
            fortschritt(f"  ✓ Sicherung {quelle} hat mehr Titel ({n_sich}) – sie kommt zurück")
            return repariert(f"Mixxx-Bibliothek war beschädigt ({kurz}) → aus der Sicherung {quelle} zurück, {n_sich} Titel · "
                             f"Kopie: {os.path.basename(kopie)}")
        if gerettet > 0:
            _einsetzen(pfad, neu)
            von = f" von {erwartet}" if erwartet > gerettet else ""
            return repariert(f"Mixxx-Bibliothek war beschädigt ({kurz}) → {wie}, {gerettet}{von} Titel · "
                             f"Kopie: {os.path.basename(kopie)}")
        problem(f"Mixxx-Bibliothek {befund} – nicht zu retten ({', '.join(versucht)} reichten nicht; "
                f"{_sicherungs_text(sstat)}). Bibliothek unverändert, Kopie: {os.path.basename(kopie)}. "
                "Zentrale → 🛟 Sichern → Sicherung zurückspielen")
    except Zeitgrenze:
        if not BIBLIOTHEK:
            problem(f"Mixxx-Bibliothek {befund[:80]} – Reparatur braucht länger als beim Start erlaubt, nichts geändert. "
                    "Zentrale → 🩺 Alles prüfen → „Bibliothek reparieren“")
        raise
    finally:
        for p in [neu, aus_sich] + _db_dateien(neu) + _db_dateien(aus_sich):
            try:
                os.remove(p)
            except OSError:
                pass


# =============================================================================================================
# Ablauf
# =============================================================================================================
def pruefe_update_eintraege():
    """Veraltete Update-Einträge in zynsimple.json (alter Zweig, ungültiges Repo – z. B. aus einer alten Sicherung)
    richtigstellen, damit Mischpult und Zentrale denselben Kanal fragen (dj/update_kanal.py). Protokolliert in update.log."""
    _knapp()
    if NUR_PRUEFEN:
        return
    try:
        import update_kanal
        geaendert = update_kanal.aufraeumen(os.path.join(DATEN, "zynsimple.json"), os.path.join(DATEN, "update.log"))
    except Exception as e:
        return hinweis(f"Update-Einträge nicht geprüft ({e})")
    if geaendert:
        repariert("Update-Einstellungen richtiggestellt: " + "; ".join(geaendert)[:200])


SCHRITTE = [("Einstellungen", lambda: [pruefe_json(p) for p in json_dateien()]),
            ("Update-Einträge", pruefe_update_eintraege),
            ("Reste", reste_aufraeumen),
            ("mixxx.cfg", pruefe_mixxx_cfg),
            ("Mixxx-Bibliothek", pruefe_mixxx_db)]


def _bei_alarm(*_):
    raise Zeitgrenze()


def _anhaengen(pfad, text):
    try:
        if os.path.getsize(pfad) > PROTOKOLL_MAX:          # klein halten: nur die jüngere Hälfte bleibt
            with open(pfad, "rb") as f:
                f.seek(-PROTOKOLL_MAX // 2, 2)
                rest_ = f.read()
            sicher.datei_schreiben(pfad, rest_[rest_.find(b"\n") + 1:], sichern=False)
    except OSError:
        pass
    with open(pfad, "a", encoding="utf-8") as f:
        f.write(text)


def melden(erg):
    jetzt = time.strftime("%Y-%m-%d %H:%M:%S")
    art = (" (Bibliothek reparieren)" if BIBLIOTHEK else " (alte Bibliothek übernehmen)" if UEBERNEHMEN else
           " (vor dem Mixxx-Start)" if VOR_MIXXX else "")
    zeilen = [f"{jetzt} Selbstheilung{art} ({erg['dauer']:.1f} s): " +
              ("alles heil" if not (erg["repariert"] or erg["probleme"] or erg["zeitgrenze"]) else
               f"{len(erg['repariert'])} repariert, {len(erg['probleme'])} Probleme" +
               (" · ZEITGRENZE erreicht" if erg["zeitgrenze"] else ""))]
    zeilen += [f"    ✓ {t}" for t in erg["repariert"]] + [f"    ✗ {t}" for t in erg["probleme"]]
    zeilen += [f"    · {t}" for t in erg["hinweise"]]
    if erg.get("fehler"):
        zeilen.append(f"    ! {erg['fehler']}")
    text = "\n".join(zeilen) + "\n"
    try:
        os.makedirs(DATEN, exist_ok=True)
        _anhaengen(PROTOKOLL, text)
    except OSError:
        pass
    if NUR_PRUEFEN:
        print(text, end="")
        return
    stand = erg
    if NUR_BIB:                                            # nur den Bibliotheks-Teil des letzten Ergebnisses ersetzen
        print(text, end="", flush=True)
        try:
            with open(STAND, encoding="utf-8") as f:
                alt = json.load(f)
            if not isinstance(alt, dict):
                alt = {}
        except (OSError, ValueError):
            alt = {}
        stand = dict(alt, zeit=erg["zeit"], art="vor-mixxx" if VOR_MIXXX else "bibliothek", zeitgrenze=bool(alt.get("zeitgrenze")) and not erg["repariert"])
        stand["laut"] = erg.get("laut", [])
        for k in ("repariert", "probleme", "hinweise"):
            stand[k] = [t for t in alt.get(k, []) if not str(t).startswith(("Mixxx-Bibliothek", "Bibliothek"))] + erg[k]
    try:
        sicher.json_schreiben(STAND, stand, einrueckung=1, sichern=False)
    except OSError:
        pass
    if not (erg["repariert"] or erg["probleme"] or erg["zeitgrenze"]):
        return
    kurz = "; ".join((erg["repariert"] + erg["probleme"])[:3])[:300] or "Zeitgrenze erreicht"
    try:                                                   # Zeile im Wache-Protokoll (kommt in jeden Fehlerbericht)
        with open(WACHE, "a", encoding="utf-8") as f:
            f.write(f"{jetzt} SELBSTHEILUNG {kurz}\n")
    except OSError:
        pass
    try:                                                   # kurzer Bericht für den Diagnose-Upload
        if os.path.isdir(os.path.dirname(DIAG)):
            os.makedirs(DIAG, exist_ok=True)
            with open(os.path.join(DIAG, f"selbstheilung-{time.strftime('%Y-%m-%d_%H%M%S')}.txt"), "w", encoding="utf-8") as f:
                f.write(text)
    except OSError:
        pass
    if erg.get("laut"):                                    # Bibliothek leer/kleiner/zurückgeholt: deutlich im Mischpult
        try:
            sicher.json_schreiben(MELDUNG, {"t": int(time.time()), "text": "⚠ " + erg["laut"][0][:160]}, sichern=False)
        except OSError:
            pass
    elif erg["repariert"] and not (BIBLIOTHEK or UEBERNEHMEN):
        n = len(erg["repariert"])
        try:
            sicher.json_schreiben(MELDUNG, {"t": int(time.time()), "text": f"🩺 Beim Start repariert: {erg['repariert'][0][:90]}"
                                            + (f" (+{n - 1})" if n > 1 else "")}, sichern=False)
        except OSError:
            pass


def main():
    t0 = time.monotonic()
    _ende[0] = t0 + ZEITGRENZE
    zeitgrenze, fehler = False, ""
    try:
        signal.signal(signal.SIGALRM, _bei_alarm)
        signal.setitimer(signal.ITIMER_REAL, ZEITGRENZE + 0.5)      # Rückhalt, falls etwas außerhalb von SQLite hängt
    except (ValueError, OSError, AttributeError):
        pass
    try:
        warten = float(os.environ.get("ZS_SH_TEST_HAENGEN", "0") or 0)   # nur für den Test: eine hängende Prüfung
        for name, schritt in SCHRITTE:
            if NUR_BIB and name != "Mixxx-Bibliothek":
                continue
            if warten and name == "Mixxx-Bibliothek":
                time.sleep(warten)
            try:
                schritt()
            except Zeitgrenze:
                raise
            except Exception as e:                                   # ein Schritt stört die anderen nie
                fehler += f"{name}: {type(e).__name__}: {e}; "
    except Zeitgrenze:
        zeitgrenze = True
    finally:
        try:
            signal.setitimer(signal.ITIMER_REAL, 0)
        except Exception:
            pass
    erg = dict(_ergebnis, zeit=int(time.time()), dauer=round(time.monotonic() - t0, 2), zeitgrenze=zeitgrenze,
               fehler=fehler.strip("; "))
    erg.pop("reste", None)
    try:
        melden(erg)
    except BaseException:
        pass
    return erg


if __name__ == "__main__":
    try:
        erg = main()
    except BaseException:
        erg = None
    if BIBLIOTHEK or UEBERNEHMEN:                                    # Zentrale: ✓ nur, wenn die Bibliothek jetzt heil ist
        sys.exit(0 if erg and not erg["probleme"] and not erg["zeitgrenze"] and not erg.get("fehler") else 1)
    sys.exit(0)                                                      # nie den Start verhindern
