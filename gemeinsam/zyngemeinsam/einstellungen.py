# -*- coding: utf-8 -*-
"""
zyngemeinsam.einstellungen – Einstellungs-Dateien sicher lesen und schreiben (für alle Apps gleich).

  lesen(pfad, vorgabe)            liest JSON; halbe/kaputte Datei (Strom weg) → letzte gute <pfad>.bak → vorgabe. Wirft nie.
  schreiben(pfad, daten)          atomar: Zwischendatei im selben Ordner + fsync + os.replace; vorige gute Fassung = .bak
  aendern(pfad, funktion)         lesen → ändern → schreiben unter einer Sperre (<pfad>.sperre, höchstens `zeitgrenze` s
                                  warten, danach trotzdem – hängen darf nie etwas)
  Einstellungen(pfad, standard, migration)
                                  Wörterbuch mit Standardwerten: .get(), .setzen(**werte) (sofort gespeichert),
                                  Migration alter Schlüssel beim Laden (z. B. {"alt": "neu"} oder eine Funktion)

Dasselbe Verfahren wie dj/sicher_schreiben.py in ZynSimple (dort seit Monaten im Einsatz) – nur Standardbibliothek.
"""
import fcntl
import json
import os
import tempfile
import time


def _laden(pfad):
    with open(pfad, encoding="utf-8") as f:
        return json.load(f)


def lesen(pfad, vorgabe=None):
    try:
        return _laden(pfad)
    except FileNotFoundError:
        return vorgabe
    except (OSError, ValueError):
        pass
    try:
        return _laden(pfad + ".bak")
    except (OSError, ValueError):
        return vorgabe


def _gueltig(pfad):
    try:
        _laden(pfad)
        return True
    except (OSError, ValueError):
        return False


def datei_schreiben(pfad, inhalt, rechte=None, sichern=True):
    if isinstance(inhalt, str):
        inhalt = inhalt.encode("utf-8")
    ordner = os.path.dirname(os.path.abspath(pfad))
    os.makedirs(ordner, exist_ok=True)
    if rechte is None:
        try:
            rechte = os.stat(pfad).st_mode & 0o7777
        except OSError:
            rechte = 0o644
    fd, tmp = tempfile.mkstemp(prefix="." + os.path.basename(pfad) + ".", suffix=".neu", dir=ordner)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(inhalt)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, rechte)
        if sichern and _gueltig(pfad):
            try:
                zw = pfad + ".bak.neu"
                try:
                    os.remove(zw)
                except FileNotFoundError:
                    pass
                os.link(pfad, zw)
                os.replace(zw, pfad + ".bak")
            except OSError:
                pass
        os.replace(tmp, pfad)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    try:
        dfd = os.open(ordner, os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    except OSError:
        pass


def schreiben(pfad, daten, einrueckung=1, sichern=True):
    datei_schreiben(pfad, json.dumps(daten, ensure_ascii=False, indent=einrueckung), sichern=sichern)
    return daten


class _Sperre:
    def __init__(self, pfad, zeitgrenze):
        self.pfad, self.zeitgrenze, self.fd, self.gesperrt = pfad + ".sperre", zeitgrenze, None, False

    def __enter__(self):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.pfad)), exist_ok=True)
            self.fd = os.open(self.pfad, os.O_RDWR | os.O_CREAT, 0o644)
        except OSError:
            return self
        ende = time.monotonic() + max(0.0, float(self.zeitgrenze))
        while True:
            try:
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.gesperrt = True
                return self
            except BlockingIOError:
                if time.monotonic() >= ende:
                    return self
                time.sleep(0.02)
            except OSError:
                return self

    def __exit__(self, *a):
        if self.fd is not None:
            try:
                if self.gesperrt:
                    fcntl.flock(self.fd, fcntl.LOCK_UN)
            finally:
                os.close(self.fd)
        return False


def sperre(pfad, zeitgrenze=3.0):
    return _Sperre(pfad, zeitgrenze)


def aendern(pfad, funktion, vorgabe=None, zeitgrenze=3.0):
    with _Sperre(pfad, zeitgrenze):
        daten = lesen(pfad, vorgabe() if callable(vorgabe) else vorgabe)
        neu = funktion(daten)
        if neu is not None:
            daten = neu
        schreiben(pfad, daten)
        return daten


class Einstellungen:
    """Einstellungen einer App (oder der gemeinsamen MIDI-Einstellungen) mit Standardwerten und Migration.

        e = Einstellungen("/…/einstellungen.json", {"led_hell": 1.0}, migration={"alte_hell": "led_hell"})
        e.get("led_hell");  e.setzen(led_hell=0.5)
    migration: {alter_schluessel: neuer_schluessel} und/oder eine Funktion fn(dict) → dict (läuft beim Laden)."""

    def __init__(self, pfad, standard=None, migration=None):
        self.pfad = pfad
        self.standard = dict(standard or {})
        self.migration = migration
        self.daten = {}
        self.laden()

    def _migrieren(self, d):
        m = self.migration
        if isinstance(m, dict):
            for alt, neu in m.items():
                if alt in d and neu not in d:
                    d[neu] = d.pop(alt)
        elif callable(m):
            try:
                d = m(d) or d
            except Exception:
                pass
        return d

    def laden(self):
        d = lesen(self.pfad, {})
        if not isinstance(d, dict):
            d = {}
        self.daten = self._migrieren(dict(d))
        return self

    def get(self, schluessel, vorgabe=None):
        if schluessel in self.daten:
            return self.daten[schluessel]
        return self.standard.get(schluessel, vorgabe)

    def __getitem__(self, schluessel):
        return self.get(schluessel)

    def alle(self):
        return dict(self.standard, **self.daten)

    def setzen(self, **werte):
        def f(d):
            d = self._migrieren(d if isinstance(d, dict) else {})
            d.update(werte)
            return d
        self.daten = aendern(self.pfad, f, vorgabe=dict)
        return self.daten
