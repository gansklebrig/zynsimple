#!/usr/bin/env python3
"""ZynSimple – Warteschlange für Stems als Liste (statt Verknüpfungen im Musik-Ordner).

Früher wurde jeder Titel für die Stems als Verknüpfung in „MUSIK gekauft/Stems erzeugen“ gelegt. Diesen Ordner liest
aber auch das DJ-Pult ein – so stand jeder eingereihte Titel zweimal in der Bibliothek, und nach dem Rechnen (die
Verknüpfung wird gelöscht) blieb ein Eintrag ohne Datei zurück („nicht gefunden“ beim Löschen).

Jetzt stehen die Titel in einer Liste außerhalb des Musik-Ordners. Den Ordner „Stems erzeugen“ gibt es weiter für
Dateien, die man selbst per WLAN hineinlegt. Gemeinsam benutzt von der Zentrale (einreihen) und dem Stem-Dienst
(abarbeiten); Zugriffe sind gegeneinander gesperrt."""
import contextlib
import fcntl
import json
import os

DATEN = os.environ.get("ZS_DJ_DATEN", "/zynthian/zynthian-my-data/dj")
LISTE = os.environ.get("ZS_STEMS_LISTE", os.path.join(DATEN, ".stems-warteschlange.json"))


@contextlib.contextmanager
def _gesperrt():
    os.makedirs(os.path.dirname(LISTE), exist_ok=True)
    with open(LISTE + ".sperre", "a") as s:
        fcntl.flock(s, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(s, fcntl.LOCK_UN)


def _lesen():
    try:
        with open(LISTE, encoding="utf-8") as f:
            d = json.load(f)
        return [p for p in d if isinstance(p, str)] if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def _schreiben(liste):
    with open(LISTE + ".neu", "w", encoding="utf-8") as f:
        json.dump(liste, f, ensure_ascii=False)
    os.replace(LISTE + ".neu", LISTE)


def lesen():
    return _lesen()


def dazu(pfade):
    """Pfade anhängen (doppelte werden übersprungen). → Zahl der neuen"""
    with _gesperrt():
        liste = _lesen()
        drin = set(liste)
        neu = [p for p in dict.fromkeys(pfade) if p not in drin]
        if neu:
            _schreiben(liste + neu)
        return len(neu)


def weg(pfade):
    """Erledigte (oder verschwundene) Titel austragen."""
    raus = set(pfade)
    with _gesperrt():
        liste = _lesen()
        rest = [p for p in liste if p not in raus]
        if len(rest) != len(liste):
            _schreiben(rest)
        return len(liste) - len(rest)


def leeren():
    with _gesperrt():
        n = len(_lesen())
        _schreiben([])
        return n


def links_umziehen(musik, eingang):
    """Alte Verknüpfungen aus „Stems erzeugen“ in die Liste umziehen: Liegt dieselbe Datei (gleiche Inode) auch sonst
    im Musik-Ordner, kommt dieser Pfad in die Liste und die Verknüpfung wird gelöscht – sie kostete keinen Platz, stand
    aber doppelt in der Bibliothek. Selbst hineingelegte Dateien (nur einmal vorhanden) bleiben liegen.
    → Liste der gelöschten Verknüpfungen"""
    try:
        kandidaten = {}
        for wurzel, _, dateien in os.walk(eingang):
            for f in dateien:
                p = os.path.join(wurzel, f)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                if st.st_nlink > 1:
                    kandidaten[(st.st_dev, st.st_ino)] = p
    except OSError:
        return []
    if not kandidaten:
        return []
    ein = os.path.realpath(eingang)
    original = {}
    for wurzel, ordner, dateien in os.walk(musik):
        ordner[:] = [d for d in ordner if not d.startswith(".") and os.path.realpath(os.path.join(wurzel, d)) != ein]
        for f in dateien:
            p = os.path.join(wurzel, f)
            try:
                st = os.stat(p)
            except OSError:
                continue
            k = (st.st_dev, st.st_ino)
            if k in kandidaten and k not in original:
                original[k] = p
    weg_ = []
    if original:
        dazu([original[k] for k in kandidaten if k in original])
    for k, link in kandidaten.items():
        if k in original:
            try:
                os.remove(link)
                weg_.append(link)
            except OSError:
                pass
    return weg_
