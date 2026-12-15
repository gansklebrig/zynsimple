# -*- coding: utf-8 -*-
"""ZynSimple – Arbeit, die warten kann, gehört nie in den Tk-Hauptfaden.

ZynSimple läuft im Prozess der Zynthian-Oberfläche. Alles, was im Tk-Faden wartet (ein Befehl wie systemctl oder
vcgencmd, ein USB-Stick, der nicht antwortet, eine Datei, die auf die Karte gezwungen wird), friert die ganze
Oberfläche ein. Darum:

  gepuffert(name, fn, max_alter, vorgabe)   letzter fertiger Wert sofort; ist er älter als max_alter, rechnet ein
                                            Hintergrund-Faden nach. Solange es noch keinen gibt: vorgabe („…“).
  ausfuehren(fn, fertig)                    fn im Hintergrund; fertig(ok, wert) läuft danach im Tk-Faden
  ausfuehren_kurz(fn, fertig, warten)       wie ausfuehren(), wartet aber kurz (0,25 s) – meist ist es dann schon fertig
  abholen()                                 (nur im Tk-Faden) erledigte Rückmeldungen ausliefern – rufen der
                                            Bildschirm-Takt und der Herzschlag des Hänger-Wächters auf
  schreiben(pfad, daten, fsync)             Datei im Hintergrund schreiben (der neueste Stand gewinnt); daten darf auch
                                            eine Funktion sein, die selbst schreibt (z. B. sicher.json_aendern)
  schreiber_warten(zeit)                    höchstens zeit Sekunden warten, bis alles geschrieben ist

Aus den Hintergrund-Fäden heraus wird nie Tk aufgerufen (auch kein after()): die Ergebnisse liegen in einer
Warteschlange, die der Tk-Faden selbst leert.
"""
import collections
import logging
import os
import queue
import threading
import time

log = logging.getLogger("zynsimple")

WARTET = "…"                      # Anzeige, solange ein Wert noch gemessen wird

_sperre = threading.Lock()
_stand = {}                       # name → {"wert", "zeit", "da", "laeuft"}
_post = queue.Queue()             # (fertig, ok, wert) → im Tk-Faden ausliefern
_nr = [0]                         # zählt hoch, sobald sich ein zwischengespeicherter Wert ändert


# ---------------------------------------------------------------------------
# Zwischengespeicherte Werte
# ---------------------------------------------------------------------------

def gepuffert(name, fn, max_alter=5.0, vorgabe=WARTET):
    """Letzter fertiger Wert von fn() – wartet nie. Ist er älter als max_alter Sekunden, wird im Hintergrund neu
    gerechnet (nie zwei Fäden für denselben Namen; hängt fn, bleibt einfach der alte Wert stehen)."""
    jetzt = time.monotonic()
    with _sperre:
        e = _stand.get(name)
        if e is None:
            e = _stand[name] = {"wert": None, "zeit": -1e9, "da": False, "laeuft": False}
        if jetzt - e["zeit"] > max_alter and not e["laeuft"]:
            e["laeuft"] = True
            try:
                threading.Thread(target=_rechnen, args=(name, fn), name=f"zs-hinten-{name}", daemon=True).start()
            except Exception as ex:          # zu viele Fäden o. Ä. – dann eben beim nächsten Mal
                e["laeuft"] = False
                log.debug(f"ZynSimple: Hintergrund {name}: {ex}")
        return e["wert"] if e["da"] else vorgabe


def _rechnen(name, fn):
    try:
        wert, ok = fn(), True
    except Exception as ex:
        wert, ok = None, False
        log.debug(f"ZynSimple: Hintergrund {name}: {ex}")
    with _sperre:
        e = _stand[name]
        if ok:
            if not e["da"] or e["wert"] != wert:
                _nr[0] += 1
            e["wert"], e["da"] = wert, True
        e["zeit"] = time.monotonic()
        e["laeuft"] = False


def veraltet(name):
    """Beim nächsten Abruf neu rechnen (z. B. nachdem man etwas umgeschaltet hat)."""
    with _sperre:
        e = _stand.get(name)
        if e is not None:
            e["zeit"] = -1e9


def stand_nr():
    """Ändert sich, sobald ein zwischengespeicherter Wert neu ist – die Anzeige zeichnet dann neu."""
    return _nr[0]


def vorhanden(name):
    """Gibt es schon einen fertigen Wert?"""
    with _sperre:
        e = _stand.get(name)
        return bool(e and e["da"])


# ---------------------------------------------------------------------------
# Einmalige Arbeit mit Rückmeldung im Tk-Faden
# ---------------------------------------------------------------------------

def ausfuehren(fn, fertig=None, name="zs-arbeit"):
    """fn() in einem eigenen Faden. fertig(ok, wert) – wert ist das Ergebnis oder der Fehler – läuft danach im
    Tk-Faden (sobald abholen() dort aufgerufen wird)."""
    def lauf():
        try:
            w, ok = fn(), True
        except Exception as ex:
            w, ok = ex, False
        if fertig is not None:
            _post.put((fertig, ok, w))
    t = threading.Thread(target=lauf, name=name, daemon=True)
    t.start()
    return t


def ausfuehren_kurz(fn, fertig=None, warten=0.25, name="zs-arbeit"):
    """Nur im Tk-Faden aufrufen. Wie ausfuehren(), wartet aber bis zu `warten` Sekunden auf das Ergebnis: Im Normalfall
    (kleine Datei, Karte frei) ist fn() dann fertig und fertig(ok, wert) läuft sofort – alles wie bisher. Steht die
    Karte (fsync wartet), geht die Oberfläche weiter, und fertig() kommt später über abholen(). Für kleine Schreibarbeiten
    aus Einstellungs-Seiten (Tasten tauschen, Hotkey anlernen), die bis 11.68 im Tk-Faden mit fsync schrieben.
    → True = war sofort fertig"""
    zustand = {"da": False, "spaet": False, "erg": None}
    sperre = threading.Lock()

    def lauf():
        try:
            w, ok = fn(), True
        except Exception as ex:
            w, ok = ex, False
        with sperre:
            zustand.update(da=True, erg=(ok, w))
            spaet = zustand["spaet"]
        if spaet and fertig is not None:
            _post.put((fertig, ok, w))

    t = threading.Thread(target=lauf, name=name, daemon=True)
    t.start()
    t.join(warten)
    with sperre:
        if not zustand["da"]:
            zustand["spaet"] = True
            return False
        ok, w = zustand["erg"]
    if fertig is not None:
        fertig(ok, w)
    return True


def abholen(hoechstens=20):
    """Nur im Tk-Faden aufrufen: erledigte Rückmeldungen ausliefern (höchstens so viele auf einmal)."""
    for _ in range(hoechstens):
        try:
            fertig, ok, w = _post.get_nowait()
        except queue.Empty:
            return
        try:
            fertig(ok, w)
        except Exception as ex:
            log.warning(f"ZynSimple: Rückmeldung aus dem Hintergrund: {ex}")


# ---------------------------------------------------------------------------
# Dateien im Hintergrund schreiben
# ---------------------------------------------------------------------------

_auftraege = collections.OrderedDict()      # pfad → (daten, fsync, fertig)
_schreib_cv = threading.Condition()
_schreiber = {"faden": None, "beschaeftigt": False}


def schreiben(pfad, daten, fsync=False, fertig=None):
    """Datei sicher ersetzen (erst .tmp, dann umbenennen) – im Hintergrund. Liegt für denselben Pfad noch ein
    älterer Auftrag, gilt nur der neue. fertig(ok, fehler) läuft danach im Schreib-Faden (kein Tk!).
    daten als Funktion: wird im Schreib-Faden aufgerufen und schreibt selbst (atomar mit .bak und Sperre über sicher.py)."""
    if isinstance(daten, str):
        daten = daten.encode("utf-8")
    with _schreib_cv:
        _auftraege.pop(pfad, None)
        _auftraege[pfad] = (daten, fsync, fertig)
        f = _schreiber["faden"]
        if f is None or not f.is_alive():
            _schreiber["faden"] = threading.Thread(target=_schreib_schleife, name="zs-schreiber", daemon=True)
            _schreiber["faden"].start()
        _schreib_cv.notify_all()


def datei_ersetzen(pfad, daten, fsync=False):
    """Sofort und hier schreiben (für den Schreib-Faden und für das Beenden)."""
    tmp = pfad + ".zs.tmp"
    with open(tmp, "wb") as f:
        f.write(daten)
        if fsync:
            f.flush()
            os.fsync(f.fileno())
    os.replace(tmp, pfad)


def _schreib_schleife():
    while True:
        with _schreib_cv:
            while not _auftraege:
                _schreiber["beschaeftigt"] = False
                _schreib_cv.notify_all()
                _schreib_cv.wait(30)
            pfad, (daten, fsync, fertig) = _auftraege.popitem(last=False)
            _schreiber["beschaeftigt"] = True
        fehler = None
        try:
            if callable(daten):
                daten()
            else:
                datei_ersetzen(pfad, daten, fsync)
        except Exception as ex:
            fehler = ex
            log.warning(f"ZynSimple: {os.path.basename(pfad)} nicht geschrieben ({ex})")
        if fertig is not None:
            try:
                fertig(fehler is None, fehler)
            except Exception:
                pass


def schreiber_warten(zeit=1.0):
    """Höchstens zeit Sekunden warten, bis alle Aufträge geschrieben sind. → True, wenn alles draußen ist."""
    ende = time.monotonic() + zeit
    with _schreib_cv:
        while _auftraege or _schreiber["beschaeftigt"]:
            rest = ende - time.monotonic()
            if rest <= 0:
                return False
            _schreib_cv.wait(rest)          # darf-warten: höchstens zeit Sekunden, nur beim Beenden
    return True
