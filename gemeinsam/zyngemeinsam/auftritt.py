# -*- coding: utf-8 -*-
"""
zyngemeinsam.auftritt – der Auftritts-Modus: EIN Begriff, EIN Schalter fürs ganze Gerät, in jedem Programm gleich.

Er ersetzt die alten Begriffe „Bühnen-Sperre“ (Barden Beats, MENU 3 s) und „Mischpult-Sperre“ (🔒 im Mischpult): es gibt
nur noch den Auftritts-Modus mit dem Schloss in der „Was spielt gerade“-Leiste.

Solange die Datei /zynthian/zynthian-my-data/auftritt-modus existiert (Umgebung ZS_AUFTRITT; übersteht Neustarts):
  • keine Update-Suche, keine Updates (update.gesperrt() fragt hier)
  • nichts im Hintergrund (Analyse, Stems, Diagnose-Upload, Downloads) – Protokolle schreiben geht weiter
  • jede App zeigt weit oben im Menü „Auftritts-Modus ist an – ausschalten“ (zeile())
In der Datei steht als JSON, seit wann und von wo er eingeschaltet wurde.

Dazu die beiden anderen Verträge, die jede App kennen muss:
  Dauertest  läuft, solange /run/zynsimple-dauertest.laeuft jünger als 90 s ist (dauertest_laeuft()); währenddessen
             nichts öffnen, was die App verlässt oder Dauerhaftes ändert (dauertest_sperrt()). BACK lange halten beendet
             ihn: dauertest_stoppen().
  spielt     wer gerade Musik macht, meldet das (spielt_melden(), höchstens alle 10 s wirksam); Hintergrund-Arbeit in
             allen Programmen ruht dann bis 3 Minuten danach (spielt_gerade()).

Für Apps:
  an() · setzen(wert, von) · umschalten(von) · info() · zeile()
  updates_gesperrt() → (bool, Grund) · darf_hintergrund() → bool
  dauertest_laeuft() · dauertest_sperrt(was) · dauertest_stoppen()
  spielt_melden() · spielt_gerade(ruhe_s=180)
Schreiben passiert nie im Oberflächen-Faden: setzen() kehrt sofort zurück, an() kennt den neuen Stand sofort.
"""
import json
import os
import threading
import time

from . import AUFTRITT as DATEI
from . import DAUERTEST
from . import einstellungen as _e

STOPP = os.environ.get("ZS_DT_STOPP", "/run/zynsimple-dauertest.stopp")
SPIELT = os.environ.get("ZS_SPIELT", "/run/zynsimple-spielt")
SPIELT_RUHE = 180
NAME = "Auftritts-Modus"
_schreib = {"soll": None, "faden": None, "sperre": threading.Lock(), "spielt": 0.0}
soll_quelle = None          # eine App mit eigenem Schreiber (Mischpult) meldet hier ihren gerade gewünschten Stand


# Vorerst abgeschaltet (7.12.2026: „geht andauernd aus Versehen an und ist super nervig“): Einschalten tut nichts,
# eine vorhandene Datei wird beim Nachsehen entfernt (alle Programme fragen nur, ob sie da ist). Wieder an: False.
ABGESCHALTET = True


def _aufraeumen():
    try:
        os.remove(DATEI)
    except OSError:
        pass


def an():
    """Ist der Auftritts-Modus an? (gerade umgeschaltet → der neue Wert, auch bevor die Datei geschrieben ist)"""
    soll = _schreib["soll"]
    if ABGESCHALTET:
        if os.path.exists(DATEI):
            _aufraeumen()
        return False
    if soll is None and soll_quelle is not None:
        try:
            soll = soll_quelle()
        except Exception:
            soll = None
    if soll is not None:
        return soll
    return os.path.exists(DATEI)


def _schreiben(wert, von):
    try:
        if wert:
            _e.schreiben(DATEI, {"an": True, "seit": time.strftime("%Y-%m-%d %H:%M:%S"), "seit_t": int(time.time()),
                                 "von": von}, sichern=False)
        else:
            try:
                os.remove(DATEI)
            except FileNotFoundError:
                pass
    except OSError:
        pass


def setzen(wert, von="app", warten=False):
    """Ein-/Ausschalten. Kehrt sofort zurück (Schreiben im eigenen Faden); warten=True für Dienste und Tests."""
    wert = bool(wert)
    if ABGESCHALTET:
        wert = False

    def lauf():
        with _schreib["sperre"]:
            w = _schreib["soll"]
            if w is None:
                return
            _schreiben(w, von)
            if _schreib["soll"] == w:
                _schreib["soll"] = None
    _schreib["soll"] = wert
    t = threading.Thread(target=lauf, name="auftritt-schreiben", daemon=True)
    _schreib["faden"] = t
    t.start()
    if warten:
        t.join(5)
    return wert


def umschalten(von="app"):
    return setzen(not an(), von)


def warten(zeit=5.0):
    t = _schreib["faden"]
    if t is not None:
        t.join(zeit)


def info():
    """→ {"an", "seit", "von"}"""
    if not an():
        return {"an": False, "seit": "", "von": ""}
    try:
        with open(DATEI, encoding="utf-8") as f:
            roh = f.read(4096).strip()
    except OSError:
        roh = ""
    try:
        d = json.loads(roh)
        return {"an": True, "seit": str(d.get("seit", "")), "von": str(d.get("von", ""))}
    except ValueError:
        return {"an": True, "seit": roh[:19], "von": ""}


def zeile():
    """Die Menüzeile, die jede App weit oben zeigt (None, wenn aus): {"schluessel": "auftritt_aus", "text", "wert", "art"}"""
    if not an():
        return None
    i = info()
    return {"schluessel": "auftritt_aus", "text": "Auftritts-Modus ist an – ausschalten", "art": "ok",
            "wert": ("seit " + i["seit"][11:16]) if len(i["seit"]) >= 16 else "an",
            "hinweis": "keine Updates, nichts im Hintergrund · antippen = aus"}


# ---------------------------------------------------------------------------------------------------------
# Updates und Hintergrund
# ---------------------------------------------------------------------------------------------------------
def updates_gesperrt():
    """→ (gesperrt, Grund) – Auftritts-Modus ODER „Updates für heute sperren“ (buehne.updates_sperren)."""
    from .buehne import updates_gesperrt as g
    return g()


def darf_hintergrund():
    """Darf jetzt Hintergrund-Arbeit laufen (Analyse, Downloads, Upload)? Nein im Auftritts-Modus, im Dauertest
    nur, was der Test selbst will, und nicht, solange gespielt wird."""
    return not an() and not spielt_gerade()


# ---------------------------------------------------------------------------------------------------------
# Dauertest-Vertrag
# ---------------------------------------------------------------------------------------------------------
def dauertest_laeuft(jetzt=None):
    jetzt = time.time() if jetzt is None else jetzt
    try:
        return jetzt - os.path.getmtime(DAUERTEST) < 90
    except OSError:
        return False


def dauertest_sperrt(was=""):
    """True = jetzt nicht erlaubt (Programmwechsel, Update, Einstellungen, Löschen, Aufnahme …), weil der Dauertest läuft."""
    return dauertest_laeuft()


def dauertest_stoppen():
    """BACK lange gehalten: den Dauertest beenden (er räumt auf und spielt den Stand zurück)."""
    try:
        with open(STOPP, "w", encoding="utf-8") as f:
            f.write(str(int(time.time())))
        return True
    except OSError:
        return False


# ---------------------------------------------------------------------------------------------------------
# „spielt gerade“
# ---------------------------------------------------------------------------------------------------------
def spielt_melden():
    """Musik läuft (aus der Oberfläche aufrufen, so oft man will – wirksam höchstens alle 10 s, Datei im RAM)."""
    jetzt = time.monotonic()
    if jetzt - _schreib["spielt"] < 10:
        return
    _schreib["spielt"] = jetzt
    try:
        with open(SPIELT, "a", encoding="utf-8"):
            pass
        os.utime(SPIELT, None)
    except OSError:
        pass


def spielt_gerade(ruhe_s=SPIELT_RUHE):
    try:
        return time.time() - os.path.getmtime(SPIELT) < ruhe_s
    except OSError:
        return False
