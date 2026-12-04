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
  4. Mixxx-Bibliothek: PRAGMA quick_check (mit Zeitgrenze). Kaputt → Kopie beiseitelegen, dann .recover (sqlite3-Werkzeug)
     oder VACUUM INTO versuchen, sonst die Bibliothek aus der neuesten Sicherung der Zentrale (sicherungen/*.zip).
     Liegen gebliebene WAL/SHM-Dateien werden sauber eingearbeitet (Checkpoint) statt gelöscht.

Ergebnis: selbstheilung.log (Datenordner), selbstheilung.json (für „🩺 Alles prüfen“ in der Zentrale), bei Reparaturen
eine Zeile im Wache-Protokoll und ein kurzer Bericht im Diagnose-Ordner (geht mit dem Diagnose-Upload hoch) und der
Merker .selbstheilung-meldung, den das Mischpult einmal kurz anzeigt.

Aufruf:  selbstheilung.py            prüfen und reparieren
         selbstheilung.py --nur-pruefen   nichts ändern, nur berichten
Alle Pfade über Umgebungsvariablen umstellbar (tests/selbstheilung_test.py).
"""
import glob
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
RUN = os.environ.get("ZS_SH_RUN", "/run")
TMP = os.environ.get("ZS_SH_TMP", "/tmp")
DIAG = os.environ.get("ZS_DIAG_ORDNER", os.path.join(DJ, "MUSIK gekauft", "_Diagnose"))
WACHE = os.environ.get("ZS_GH_WACHE", os.path.join(DATEN, "wache.log"))
ZEITGRENZE = float(os.environ.get("ZS_SH_ZEITGRENZE", "12"))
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


def problem(text):
    _ergebnis["probleme"].append(text)


def hinweis(text):
    _ergebnis["hinweise"].append(text)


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
    for p in _db_dateien(pfad):
        try:
            os.remove(p)
        except OSError:
            pass
    os.replace(neu, pfad)


def _versuch_recover(kopie, neu):
    werkzeug = shutil.which("sqlite3")
    if not werkzeug or rest() < 1:
        return False
    try:
        os.remove(neu)
    except OSError:
        pass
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
    try:
        os.remove(neu)
    except OSError:
        pass
    try:
        con = _verbinden(kopie)
        try:
            con.execute("VACUUM INTO ?", (neu,))
        finally:
            con.close()
    except sqlite3.Error:
        return False
    return os.path.isfile(neu) and db_pruefen(neu) == "ok"


def _versuch_sicherung(neu):
    """Bibliothek aus der neuesten Sicherung der Zentrale (sicherungen/*.zip, Eintrag dj/.mixxx/mixxxdb.sqlite)."""
    name = os.path.relpath(os.path.join(MIXXX, "mixxxdb.sqlite"), MEIN).replace(os.sep, "/")
    zips = sorted(glob.glob(os.path.join(SICHERUNGEN, "*.zip")), key=lambda p: os.path.getmtime(p), reverse=True)
    for z in zips:
        if rest() < 1:
            return None
        try:
            with zipfile.ZipFile(z) as zf:
                if name not in zf.namelist():
                    continue
                with zf.open(name) as q, open(neu, "wb") as f:
                    shutil.copyfileobj(q, f, 1 << 20)
            if db_pruefen(neu) == "ok":
                return os.path.basename(z)
        except (OSError, zipfile.BadZipFile, RuntimeError, ValueError):
            pass
    return None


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


def pruefe_mixxx_db():
    _knapp(0.5)
    pfad = os.path.join(MIXXX, "mixxxdb.sqlite")
    if not os.path.isfile(pfad):
        return
    if mixxx_laeuft():
        return hinweis("Bibliothek nicht geprüft – Mixxx läuft")
    befund = db_pruefen(pfad, nur_lesen=NUR_PRUEFEN)
    if befund == "zeit":
        return hinweis("Bibliothek: keine sichere Aussage (gesperrt, Zeitgrenze oder nicht lesbar) – nichts geändert, beim nächsten Start wieder")
    if befund == "ok":
        return _wal_aufraeumen(pfad)
    if NUR_PRUEFEN:
        return problem(f"Mixxx-Bibliothek {befund}")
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
    try:
        # Rettung zählt nur, wenn danach wirklich Titel drinstehen – und nicht weniger als in der Sicherung
        gerettet, wie = -1, ""
        if _versuch_recover(kopie, neu):
            gerettet, wie = _titel_zahl(neu), "gerettet (.recover)"
        if gerettet <= 0 and _versuch_vacuum(kopie, neu):
            gerettet, wie = _titel_zahl(neu), "neu geschrieben (VACUUM)"
        quelle = _versuch_sicherung(aus_sich)
        if quelle and _titel_zahl(aus_sich) > max(gerettet, 0):
            _einsetzen(pfad, aus_sich)
            return repariert(f"Mixxx-Bibliothek war beschädigt ({befund[8:80]}) → aus der Sicherung {quelle} zurück · "
                             f"Kopie: {os.path.basename(kopie)}")
        if gerettet > 0:
            _einsetzen(pfad, neu)
            return repariert(f"Mixxx-Bibliothek war beschädigt ({befund[8:80]}) → {wie}, {gerettet} Titel · "
                             f"Kopie: {os.path.basename(kopie)}")
        problem(f"Mixxx-Bibliothek {befund} – nicht zu retten, keine Sicherung mit Bibliothek. Kopie: "
                f"{os.path.basename(kopie)}. Zentrale → 🛟 Sichern, oder Bibliothek neu einlesen lassen")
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
    zeilen = [f"{jetzt} Selbstheilung ({erg['dauer']:.1f} s): " +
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
    try:
        sicher.json_schreiben(STAND, erg, einrueckung=1, sichern=False)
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
    if erg["repariert"]:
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
        main()
    except BaseException:
        pass
    sys.exit(0)                                                      # nie den Start verhindern
