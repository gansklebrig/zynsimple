# -*- coding: utf-8 -*-
"""
ZynSimple – Speicher: sehen, was Platz braucht, und mit wenigen Tipps Platz schaffen.

  platte()                 frei / gesamt auf der Datenpartition
  bereiche()               was wie viel braucht (DJ-Musik, Stems, Aufnahmen, alte Barden-Beats-Versionen, System-Reste)
  liste(bereich, pfad)     Ordner und Dateien zum Durchsehen (gleiches Format wie stick.liste)
  summe(bereich, pfade)    Titel/Bytes einer Auswahl
  loeschen(bereich, pfade) Auswahl löschen (Musik: samt Stems und Eintrag in der Mixxx-Bibliothek)
  leeren(bereich)          einen ganzen Bereich leeren (Stems, alte Versionen, System-Reste)

Genutzt vom Zynthian-Display (⋯ → 💾 Speicher) und von der Handy-Seite (/speicher).
"""
import glob
import os
import shutil
import subprocess
import sys
import threading
import time

_HIER = os.path.dirname(os.path.abspath(__file__))
if _HIER not in sys.path:
    sys.path.append(_HIER)          # auch wenn das Mischpult dieses Modul per Dateipfad lädt (hinten anhängen: verdrängt nichts)
import sicher_schreiben as sicher  # noqa: E402   gemeinsame Dateien atomar, mit .bak und Sperre

DATEN = "/zynthian/zynthian-my-data"
DJ = os.path.join(DATEN, "dj")
MUSIK = os.path.join(DJ, "MUSIK gekauft")
STEMS = os.path.join(MUSIK, "Stems")
DB = os.path.join(DJ, ".mixxx", "mixxxdb.sqlite")
AUFNAHMEN = os.path.join(DATEN, "capture")
IMRES = os.path.join(DATEN, "imres")
AUDIO = {".mp3", ".flac", ".wav", ".aif", ".aiff", ".m4a", ".mp4", ".aac", ".ogg", ".oga", ".opus", ".wma", ".alac", ".wv"}

# Ordner, die beim Durchsehen eigene Bereiche sind (nicht doppelt unter „DJ-Musik“ zeigen)
_EIGEN = {os.path.realpath(STEMS)}
SYSTEM_BEFEHLE = [["apt-get", "clean"], ["journalctl", "--vacuum-size=64M"]]
_lock = threading.Lock()
_cache = {"t": 0.0, "daten": None}


def groesse(b):
    if b >= 2 ** 30:
        return f"{b / 2 ** 30:.1f} GB".replace(".", ",")
    if b >= 2 ** 20:
        return f"{b / 2 ** 20:.0f} MB"
    return f"{max(1, b // 1024)} kB" if b else "0 MB"


def platte():
    try:
        d = shutil.disk_usage(DATEN if os.path.isdir(DATEN) else "/")
        return {"frei": d.free, "gesamt": d.total, "belegt": d.total - d.free}
    except OSError:
        return {"frei": 0, "gesamt": 0, "belegt": 0}


def _ist_audio(name):
    n = name.lower()
    return not n.startswith("._") and os.path.splitext(n)[1] in AUDIO


def _groesse_von(pfad, nur_eigene=False, ohne=()):
    """Bytes unter pfad. nur_eigene: Dateien, die per Hardlink mit anderer Stelle geteilt sind, nicht zählen
    (so viel wird beim Löschen wirklich frei)."""
    s = n = 0
    if os.path.isfile(pfad):
        try:
            st = os.lstat(pfad)
            return (st.st_size, 1) if not (nur_eigene and st.st_nlink > 1) else (0, 1)
        except OSError:
            return 0, 0
    for wurzel, ordner, dateien in os.walk(pfad):
        ordner[:] = [o for o in ordner if os.path.realpath(os.path.join(wurzel, o)) not in ohne]
        for f in dateien:
            try:
                st = os.lstat(os.path.join(wurzel, f))
            except OSError:
                continue
            if nur_eigene and st.st_nlink > 1:
                continue
            s += st.st_size
            n += 1
    return s, n


def _titel_von(pfad):
    if os.path.isfile(pfad):
        return 1 if _ist_audio(pfad) else 0
    n = 0
    for wurzel, ordner, dateien in os.walk(pfad):
        ordner[:] = [o for o in ordner if os.path.realpath(os.path.join(wurzel, o)) not in _EIGEN]
        n += sum(1 for f in dateien if _ist_audio(f))
    return n


def _alte_versionen():
    return sorted(glob.glob(os.path.join(IMRES, "seite.alt-*")) + glob.glob(os.path.join(IMRES, "seite.verworfen-*")))


def _system_reste():
    """apt-Downloads und das System-Protokoll (beides wird nicht gebraucht)"""
    apt, _ = _groesse_von("/var/cache/apt/archives")
    # Größe des System-Protokolls direkt aus seinen Ordnern (wie „journalctl --disk-usage“, aber ohne auf
    # ein Programm zu warten, das hängen kann)
    journal = sum(_groesse_von(p)[0] for p in ("/var/log/journal", "/run/log/journal") if os.path.isdir(p))
    # vom Protokoll bleiben 64 MB stehen
    return apt + max(0, journal - (64 << 20))


def _bau_reste():
    """Reste vom Einbau/Selbstbau von Mixxx 2.6 und Zwischenspeicher, die nichts mehr tun (oft mehrere GB).
    Nicht, solange gerade eingebaut wird (Sperrdatei belegt)."""
    try:                                  # wie „flock -n“, nur ohne fremdes Programm (kann nicht hängen)
        import fcntl
        fd = os.open("/run/zynsimple-mixxx26.lock", os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            return []
        finally:
            os.close(fd)
    except OSError:
        pass
    kandidaten = [os.path.join(DJ, ".mixxx-quelle"), os.path.join(DJ, ".mixxx26-paket"), "/opt/mixxx-2.6.alt",
                  "/opt/mixxx-2.6.neu", "/root/.cache/pip"]
    return [p for p in kandidaten if os.path.exists(p)]


_verdeckt = {"t": -1e9, "liste": []}


def _usb():
    import sys
    hier = os.path.dirname(os.path.abspath(__file__))
    if hier not in sys.path:
        sys.path.insert(0, hier)
    import usbspeicher
    return usbspeicher


def _verdeckte():
    """Dateien auf der SD-Karte, die unter dem USB-Speicher verdeckt liegen (alle 10 min neu geschaut)."""
    if time.monotonic() - _verdeckt["t"] > 600:
        try:
            _verdeckt["liste"] = _usb().verdeckt()
        except Exception:
            _verdeckt["liste"] = []
        _verdeckt["t"] = time.monotonic()
    return _verdeckt["liste"]


def bereiche(frisch=False):
    """[{id, name, bytes, text, art: "durchsehen"|"leeren", leer: bool}] – höchstens 20 s alt."""
    with _lock:
        if not frisch and _cache["daten"] is not None and time.monotonic() - _cache["t"] < 20:
            return [dict(x) for x in _cache["daten"]]
    out = []
    if os.path.isdir(MUSIK):
        b, _ = _groesse_von(MUSIK, ohne=_EIGEN)
        t = _titel_von(MUSIK)
        out.append({"id": "musik", "name": "♪ DJ-Musik", "bytes": b, "art": "durchsehen",
                    "text": f"{t} Titel · Alben oder Titel auswählen und löschen"})
    sb = _groesse_von(STEMS)[0] if os.path.isdir(STEMS) else 0
    if sb:
        out.append({"id": "stems", "name": "≋ Stems", "bytes": sb, "art": "leeren",
                    "text": "zerlegte Spuren fürs DJ-Pult · lassen sich neu erzeugen"})
    if os.path.isdir(AUFNAHMEN):
        b, n = _groesse_von(AUFNAHMEN)
        if b:
            out.append({"id": "aufnahmen", "name": "● Aufnahmen", "bytes": b, "art": "durchsehen",
                        "text": f"{n} {'Datei' if n == 1 else 'Dateien'} · aufgenommene Auftritte, einzeln löschen"})
    alte = _alte_versionen()
    if len(alte) > 1:
        b = sum(_groesse_von(p, nur_eigene=True)[0] for p in alte[:-1])
        out.append({"id": "barden", "name": "♫ Alte Barden-Beats-Versionen", "bytes": b, "art": "leeren",
                    "text": f"{len(alte) - 1} {'ältere Sicherung' if len(alte) == 2 else 'ältere Sicherungen'} · die letzte bleibt zum Zurückgehen"})
    vd = _verdeckte()
    if vd:
        b = sum(x["bytes"] for x in vd)
        out.append({"id": "verdeckt", "name": "⚠ Vergessene Reste unter dem USB-Speicher", "bytes": b, "art": "leeren",
                    "text": f"{sum(x['dateien'] for x in vd)} Dateien liegen noch auf der SD-Karte, unsichtbar unter "
                            "dem USB-Speicher · ziehen auf den USB-Speicher um"})
    reste = _bau_reste()
    if reste:
        b = sum(_groesse_von(p)[0] for p in reste)
        if b > (16 << 20):
            out.append({"id": "reste", "name": "⚙ Mixxx-Bau-Reste", "bytes": b, "art": "leeren",
                        "text": "Quellcode, Download und alte Fassung vom Mixxx-Einbau · werden nicht mehr gebraucht"})
    r = _system_reste()
    if r > (16 << 20):
        out.append({"id": "system", "name": "⚙ System-Reste", "bytes": r, "art": "leeren",
                    "text": "heruntergeladene Installationsdateien und altes Protokoll"})
    for x in out:
        x["leer"] = x["bytes"] < (1 << 20)
    with _lock:
        _cache["daten"], _cache["t"] = out, time.monotonic()
    return [dict(x) for x in out]


def _wurzel(bereich):
    if bereich == "musik":
        return MUSIK
    if bereich == "aufnahmen":
        return AUFNAHMEN
    raise ValueError("Diesen Bereich kann man nicht durchsehen")


def _erlaubt(bereich, pfad):
    """Nur innerhalb des Bereichs, nie der Bereich selbst."""
    w = os.path.realpath(_wurzel(bereich))
    p = os.path.realpath(pfad or "")
    return p != w and p.startswith(w + os.sep) and os.path.lexists(p)


def _eintrag(bereich, pfad, name):
    ordner = os.path.isdir(pfad)
    b, n = _groesse_von(pfad)
    titel = _titel_von(pfad) if bereich == "musik" else n
    return {"name": name, "pfad": pfad, "ordner": ordner, "titel": titel, "bytes": b, "da": 0}


def liste(bereich, pfad=None):
    w = os.path.realpath(_wurzel(bereich))
    rp = os.path.realpath(pfad) if pfad else w
    if rp != w and not rp.startswith(w + os.sep):
        raise RuntimeError("Dieser Ordner gehört nicht dazu")
    # gerade gelöscht (oder leer geworden und weggeräumt)? → der nächste Ordner darüber, den es noch gibt
    while rp != w and not os.path.isdir(rp):
        rp = os.path.dirname(rp)
    if not os.path.isdir(rp):
        return {"pfad": rp, "name": "", "eltern": None, "eintraege": []}
    eintraege = []
    with os.scandir(rp) as it:
        roh = sorted(it, key=lambda e: (not e.is_dir(), e.name.lower()))
    for e in roh:
        if e.name.startswith(".") or os.path.realpath(e.path) in _EIGEN:
            continue
        if e.is_dir() or (_ist_audio(e.name) if bereich == "musik" else e.is_file()):
            x = _eintrag(bereich, e.path, e.name)
            if x["bytes"] or not x["ordner"]:
                eintraege.append(x)
    titel = {"musik": "DJ-Musik", "aufnahmen": "Aufnahmen"}[bereich]
    name = titel + ("" if rp == w else " › " + os.path.relpath(rp, w).replace(os.sep, " › "))
    return {"pfad": rp, "name": name, "eltern": None if rp == w else os.path.dirname(rp), "eintraege": eintraege}


def _bereinigt(bereich, pfade):
    ps = sorted({os.path.realpath(p) for p in pfade if _erlaubt(bereich, p)})
    out = []
    for p in ps:
        if not any(p == o or p.startswith(o + os.sep) for o in out):
            out.append(p)
    return out


def summe(bereich, pfade):
    titel = b = 0
    for p in _bereinigt(bereich, pfade):
        x = _eintrag(bereich, p, "")
        titel += x["titel"]
        b += x["bytes"]
    return {"titel": titel, "bytes": b, "da": 0, "neu": titel}


def waehlen(wahl, pfad):
    wahl = {w for w in wahl if not w.startswith(pfad + os.sep)}
    wahl.add(pfad)
    return sorted(wahl)


def abwaehlen(bereich, wahl, pfad):
    """Wie beim Stick: ist ein Ordner darüber gewählt, bleibt alles darin gewählt – nur dieser Teil nicht."""
    wahl = set(wahl)
    if pfad in wahl:
        wahl.discard(pfad)
        return sorted(wahl)
    oben = next((w for w in wahl if pfad.startswith(w + os.sep)), None)
    if oben is None:
        return sorted(wahl)
    wahl.discard(oben)
    unter, eltern = pfad, os.path.dirname(pfad)
    while True:
        for e in liste(bereich, eltern)["eintraege"]:
            if e["pfad"] != unter:
                wahl.add(e["pfad"])
        if eltern == oben:
            break
        unter, eltern = eltern, os.path.dirname(eltern)
    return sorted(wahl)


def _mixxx_laeuft():
    return sicher.mixxx_laeuft()    # eine Stelle für alle (dj/sicher_schreiben.py); im Zweifel: läuft


def _bibliothek_austragen(dateien):
    """Gelöschte Titel in der Mixxx-Bibliothek als gelöscht markieren (nur wenn Mixxx gerade nicht läuft –
    sonst räumt Mixxx sie beim nächsten Einlesen selbst auf)."""
    if not dateien or not os.path.exists(DB) or _mixxx_laeuft():
        return
    try:
        con = sicher.db_verbinden(DB, schreiben=True, mixxx_pruefen=_mixxx_laeuft)
        try:
            for f in dateien:
                con.execute("UPDATE track_locations SET fs_deleted = 1 WHERE location = ?", (f,))
                con.execute("UPDATE library SET mixxx_deleted = 1 WHERE location IN "
                            "(SELECT id FROM track_locations WHERE location = ?)", (f,))
            con.commit()
        finally:
            con.close()
    except Exception:
        pass


def loeschen(bereich, pfade):
    """Auswahl löschen. Rückgabe {"titel", "bytes", "text"}."""
    auswahl = _bereinigt(bereich, pfade)
    if not auswahl:
        raise RuntimeError("Nichts ausgewählt – erst Alben oder Titel antippen")
    frei = sum(_groesse_von(p, nur_eigene=True)[0] for p in auswahl)     # so viel wird wirklich frei
    musik_dateien, n = [], 0
    for p in auswahl:
        if os.path.isdir(p) and not os.path.islink(p):
            for wurzel, _, dateien in os.walk(p):
                for f in dateien:
                    if _ist_audio(f):
                        musik_dateien.append(os.path.join(wurzel, f))
            n += _titel_von(p) if bereich == "musik" else _groesse_von(p)[1]
            shutil.rmtree(p, ignore_errors=True)
        else:
            if _ist_audio(p):
                musik_dateien.append(p)
            n += 1
            try:
                os.remove(p)
            except OSError:
                pass
    # leer gewordene Ordner (Künstler ohne Alben) mit wegräumen – bis zur Wurzel des Bereichs
    w = os.path.realpath(_wurzel(bereich))
    for p in auswahl:
        d = os.path.dirname(p)
        while d.startswith(w + os.sep) and os.path.isdir(d) and not os.listdir(d):
            try:
                os.rmdir(d)
            except OSError:
                break
            d = os.path.dirname(d)
    if bereich == "musik":
        # dazugehörige Stems gleich mit (gleicher Name, .stem.mp4 – im Ordner des Originals oder noch flach)
        import stems_ordner
        for f in musik_dateien:
            s = stems_ordner.vorhanden(f, MUSIK, STEMS, os.path.join(MUSIK, "Stems erzeugen"))
            if not s:
                continue
            try:
                frei += os.path.getsize(s)
                os.remove(s)
            except OSError:
                pass
        _bibliothek_austragen(musik_dateien)
    _cache["daten"] = None
    was = "Titel" if bereich == "musik" else ("Datei" if n == 1 else "Dateien")
    return {"titel": n, "bytes": frei, "text": f"🗑 {n} {was} gelöscht · {groesse(frei)} frei geworden"}


def leeren(bereich):
    vorher = platte()["frei"]
    frei = None
    if bereich == "stems":
        frei = _groesse_von(STEMS, nur_eigene=True)[0] if os.path.isdir(STEMS) else 0
        if os.path.isdir(STEMS):
            for e in os.listdir(STEMS):
                q = os.path.join(STEMS, e)
                try:
                    shutil.rmtree(q, ignore_errors=True) if os.path.isdir(q) else os.remove(q)
                except OSError:
                    pass
        try:
            os.remove(os.path.join(DJ, ".stems-erledigt.json"))       # sonst hält der Stem-Dienst sie für fertig
        except OSError:
            pass
    elif bereich == "barden":
        frei = sum(_groesse_von(p, nur_eigene=True)[0] for p in _alte_versionen()[:-1])
        for p in _alte_versionen()[:-1]:
            shutil.rmtree(p, ignore_errors=True)
    elif bereich == "verdeckt":
        frei = _usb().verdeckt_nachziehen()
        _verdeckt["t"] = -1e9
    elif bereich == "reste":
        for p in _bau_reste():
            shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
    elif bereich == "system":
        for befehl in SYSTEM_BEFEHLE:
            try:
                subprocess.run(befehl, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            except Exception:
                pass
    else:
        raise ValueError("Diesen Bereich kann man nicht leeren")
    _cache["daten"] = None
    if frei is None:                      # System-Reste: nachmessen
        frei = max(0, platte()["frei"] - vorher)
    return {"bytes": frei, "text": f"✓ {groesse(frei)} frei geworden"}
