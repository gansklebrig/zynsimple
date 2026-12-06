# -*- coding: utf-8 -*-
"""
Schutz für den gespeicherten Stand (last_state.zss).

Zeigt der Zynthian beim Start „ERROR: Invalid snapshot“, fing er bisher mit dem Vorgabe-Stand (oder leer) an – und
das automatische Speichern überschrieb danach den eigenen Aufbau. Darum:

  • Lädt last_state.zss fehlerfrei, bleibt eine Kopie als  last_state.gut.zss  (im ZynSimple-Datenordner).
  • Scheitert ein Snapshot, landet der vollständige Fehler (Python-Stapel, Datei, Version) in  snapshot-fehler.log
    – die Diagnose „alles“ nimmt ihn mit. Die kaputte Datei wird nach  papierkorb/  kopiert (die letzten 3).
  • War es last_state.zss und gibt es einen guten Stand, wird dieser sofort nachgeladen und wieder als
    last_state.zss abgelegt; oben erscheint ein kurzer Hinweis.

Der Zynthian-Code bleibt unverändert: nur die Methoden der laufenden Instanz werden umhüllt. Wirft nie.
"""

import json
import logging
import os
import shutil
import threading
import time
import traceback

log = logging.getLogger("zynsimple")

GUT_NAME = "last_state.gut.zss"
FEHLER_LOG = "snapshot-fehler.log"
LOG_MAX = 200_000                 # Bytes, danach wird die ältere Hälfte verworfen
KAPUTT_BEHALTEN = 3

# für die Oberfläche: screen.tick holt „hinweis“ ab
zustand = {"hinweis": None, "fehler": 0, "ersatz_geladen": False, "letzter_fehler": None}
_sperre = threading.Lock()


def _version(ordner):
    try:
        with open(os.path.join(ordner, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "?"


def _log_schreiben(ordner, eintrag):
    pfad = os.path.join(ordner, FEHLER_LOG)
    try:
        if os.path.getsize(pfad) > LOG_MAX:
            with open(pfad, "rb") as f:
                rest = f.read()[-LOG_MAX // 2:]
            with open(pfad, "wb") as f:
                f.write(rest)
    except OSError:
        pass
    try:
        with open(pfad, "a", encoding="utf-8") as f:
            f.write(eintrag.rstrip() + "\n\n")
    except OSError as e:
        log.warning(f"ZynSimple: {FEHLER_LOG} nicht schreibbar ({e})")


def _kopieren(quelle, ziel):
    tmp = ziel + ".zs.tmp"
    shutil.copyfile(quelle, tmp)
    os.replace(tmp, ziel)


def _kaputt_beiseite(ordner, fpath):
    korb = os.path.join(ordner, "papierkorb")
    try:
        os.makedirs(korb, exist_ok=True)
        stamm = os.path.splitext(os.path.basename(fpath))[0]
        ziel = os.path.join(korb, f"{stamm}.kaputt-{time.strftime('%Y-%m-%d_%H%M%S')}.zss")
        shutil.copyfile(fpath, ziel)
        alte = sorted(n for n in os.listdir(korb) if n.startswith(stamm + ".kaputt-"))
        for n in alte[:-KAPUTT_BEHALTEN]:
            try:
                os.remove(os.path.join(korb, n))
            except OSError:
                pass
        return ziel
    except OSError as e:
        log.warning(f"ZynSimple: kaputten Snapshot nicht beiseitegelegt ({e})")
        return None


def _gleich(a, b):
    try:
        with open(a, "rb") as fa, open(b, "rb") as fb:
            return fa.read() == fb.read()
    except OSError:
        return False


def _gueltig(pfad):
    """Nur prüfen, ob die Datei überhaupt JSON mit Spuren ist (der Rest zeigt sich beim Laden)."""
    try:
        with open(pfad, encoding="utf-8") as f:
            d = json.load(f)
        return isinstance(d, dict) and bool(d.get("chains"))
    except (OSError, ValueError):
        return False


def einhaengen(sm, ordner):
    """sm = state_manager der laufenden Zynthian-Oberfläche, ordner = ZynSimple-Datenordner."""
    if getattr(sm, "_zs_snapschutz", False):
        return
    orig_laden = sm.load_snapshot
    orig_fehler = sm.set_busy_error
    letzter = {}

    def set_busy_error(message, details=None):
        try:
            if "snapshot" in str(message).lower() and not letzter:
                letzter.update(meldung=str(message), details=str(details), stapel=traceback.format_exc(),
                               zuletzt=str(getattr(sm, "busy_details", "") or ""))
        except Exception:
            pass
        return orig_fehler(message, details)

    def laden_mit_pruefung(fpath, *a, **kw):
        letzter.clear()
        erg = orig_laden(fpath, *a, **kw)
        fehler = dict(letzter)
        letzter.clear()
        return erg, fehler

    def load_snapshot(fpath, *a, **kw):
        erg, fehler = laden_mit_pruefung(fpath, *a, **kw)
        try:
            erg = _danach(sm, laden_mit_pruefung, fpath, a, kw, erg, fehler, ordner)
        except Exception:
            log.exception("ZynSimple: Snapshot-Schutz")
        return erg

    sm.set_busy_error = set_busy_error
    sm.load_snapshot = load_snapshot
    sm._zs_snapschutz = True


def _ist_last_state(sm, fpath):
    try:
        return os.path.abspath(fpath) == os.path.abspath(sm.last_state_snapshot_fpath)
    except Exception:
        return os.path.basename(str(fpath)) == "last_state.zss"


def _danach(sm, laden, fpath, a, kw, erg, fehler, ordner):
    last = _ist_last_state(sm, fpath)
    gut = os.path.join(ordner, GUT_NAME)
    if not fehler:
        if erg is not None and last:                # sauber geladen → als guten Stand aufheben
            try:
                with _sperre:
                    if not _gleich(fpath, gut):
                        _kopieren(fpath, gut)
            except OSError as e:
                log.warning(f"ZynSimple: guter Stand nicht gesichert ({e})")
        return erg

    zustand["fehler"] += 1
    zustand["letzter_fehler"] = time.time()
    beiseite = _kaputt_beiseite(ordner, fpath) if os.path.isfile(fpath) else None
    kopf = (f"{time.strftime('%Y-%m-%d %H:%M:%S')} SNAPSHOT-FEHLER · ZynSimple {_version(ordner)} · {fpath}"
            f" · Argumente {a} {kw}\n  Meldung: {fehler.get('meldung')} · {fehler.get('details')}\n"
            f"  Zuletzt angezeigt: {fehler.get('zuletzt', '')}\n"
            f"  Kopie: {beiseite or '–'}\n")
    _log_schreiben(ordner, kopf + fehler.get("stapel", ""))
    log.error(f"ZynSimple: Snapshot {fpath} ließ sich nicht laden: {fehler.get('details')}")

    if not last or kw.get("merge") or (len(a) >= 3 and a[2]):
        zustand["hinweis"] = "⚠ Snapshot ließ sich nicht laden – Fehler für die Diagnose gesichert"
        return erg
    if not os.path.isfile(gut) or _gleich(fpath, gut) or not _gueltig(gut):
        zustand["hinweis"] = ("⚠ Gespeicherter Stand ließ sich nicht laden – kein älterer guter Stand da. "
                              "Fehler gesichert (Diagnose schicken)")
        return erg

    log.warning(f"ZynSimple: lade den letzten guten Stand {gut}")
    erg2, fehler2 = laden(gut, *a, **kw)
    if fehler2 or erg2 is None:
        _log_schreiben(ordner, f"{time.strftime('%Y-%m-%d %H:%M:%S')} AUCH DER GUTE STAND SCHEITERTE · {gut}\n"
                               f"  Meldung: {fehler2.get('meldung')} · {fehler2.get('details')}\n"
                               + fehler2.get("stapel", ""))
        zustand["hinweis"] = "⚠ Gespeicherter Stand ließ sich nicht laden – Fehler gesichert (Diagnose schicken)"
        return erg
    try:
        with _sperre:
            _kopieren(gut, fpath)                   # nächster Start nimmt gleich den guten Stand
    except OSError as e:
        log.warning(f"ZynSimple: guter Stand nicht zurückgelegt ({e})")
    zustand["ersatz_geladen"] = True
    zustand["hinweis"] = "↺ Letzter Stand war fehlerhaft – vorigen guten Stand geladen (Fehler gesichert)"
    return erg2
