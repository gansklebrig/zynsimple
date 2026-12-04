#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gemeinsam genutzte Dateien sicher lesen und schreiben.

Mehrere Prozesse (Zentrale, DJ-Helfer, DJ-Einrichtung, Arbeiter, Mischpult …) lesen und schreiben dieselben
Einstellungs-Dateien (zynsimple.json, tasten-kombis.json, dj/pads.json, dj/regler.json …) und die Mixxx-Bibliothek.
Damit dabei nichts kaputtgeht oder hängt:

  json_lesen(pfad, vorgabe)     liest; ist die Datei halb oder kaputt (Strom weg beim Schreiben), gilt die letzte
                                gute Fassung <pfad>.bak, sonst die Vorgabe. Fehlt die Datei: Vorgabe. Wirft nie.
  json_schreiben(pfad, daten)   atomar: Zwischendatei im selben Ordner + fsync + os.replace; die vorige (gute)
                                Fassung bleibt als <pfad>.bak. Rechte der alten Datei bleiben erhalten.
  datei_schreiben(pfad, inhalt) dasselbe für beliebigen Text/Bytes (Szenen, mixxx.cfg, zurückgespielte Sicherungen).
  json_aendern(pfad, funktion)  lesen → ändern → schreiben unter einer Sperre (<pfad>.sperre, fcntl.flock), damit
                                zwei Prozesse sich nicht gegenseitig Änderungen überschreiben. Die Sperre wartet
                                höchstens `zeitgrenze` Sekunden – danach wird trotzdem geschrieben (wie früher ohne
                                Sperre): eine Einstellung zu verlieren ist schlimmer als ein seltenes Überschreiben,
                                und hängen darf nie etwas.
  db_verbinden(pfad, schreiben) Verbindung zur Mixxx-Bibliothek mit Zeitgrenze (timeout + PRAGMA busy_timeout);
                                lesend immer nur lesend geöffnet.
  mixxx_laeuft()                DIE eine Stelle für „Mixxx läuft → Bibliothek nicht schreiben“: db_verbinden(…,
                                schreiben=True) verweigert dann mit MixxxLaeuft.

Nur Standardbibliothek – wird auch vom Mischpult (per Dateipfad) und von allen Diensten geladen.
"""
import fcntl
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import time


class MixxxLaeuft(ValueError):
    """Die Mixxx-Bibliothek darf gerade nicht geschrieben werden (das DJ-Pult läuft)."""

    def __init__(self, text="Das DJ-Pult läuft gerade – die Bibliothek wird erst danach geändert"):
        super().__init__(text)


# ---------------------------------------------------------------------------------------------------------
# JSON
# ---------------------------------------------------------------------------------------------------------
def _laden(pfad):
    with open(pfad, encoding="utf-8") as f:
        return json.load(f)


def json_lesen(pfad, vorgabe=None):
    """Inhalt der Datei; bei halber/kaputter Datei die letzte gute .bak; fehlt beides: `vorgabe`."""
    try:
        return _laden(pfad)
    except FileNotFoundError:
        return vorgabe                                # fehlt = nie gespeichert oder absichtlich gelöscht → keine .bak
    except (OSError, ValueError):
        pass
    try:
        return _laden(pfad + ".bak")
    except (OSError, ValueError):
        return vorgabe


def _umask():
    """Die umask lesen, ohne sie umzustellen: os.umask(0) gälte kurz für den GANZEN Prozess – ein anderer Faden
    (Zentrale, Mischpult) legte in dem Moment Dateien für alle beschreibbar an. Darum aus /proc (Linux ab 4.7)."""
    try:
        with open("/proc/self/status", encoding="ascii", errors="replace") as f:
            for z in f:
                if z.startswith("Umask:"):
                    return int(z.split()[1], 8)
    except (OSError, ValueError, IndexError):
        pass
    alt = os.umask(0o077)                             # Notweg: kurz die strengste Maske statt 0 (nie zu offen)
    os.umask(alt)
    return alt


def json_schreiben(pfad, daten, einrueckung=None, ascii=False, rechte=None, sichern=True):
    """Atomar schreiben. Die vorige Fassung (nur wenn sie selbst lesbar war) bleibt als <pfad>.bak.
    rechte: z. B. 0o600 für Dateien mit Geheimnissen; sonst bleiben die Rechte der alten Datei (neu: wie open())."""
    datei_schreiben(pfad, json.dumps(daten, ensure_ascii=ascii, indent=einrueckung), rechte=rechte, sichern=sichern)
    return daten


def datei_schreiben(pfad, inhalt, rechte=None, sichern=True, pruefen=None):
    """Beliebigen Inhalt (str oder bytes) atomar schreiben: Zwischendatei im selben Ordner + fsync + os.replace.
    sichern: die vorige Fassung bleibt als <pfad>.bak – aber nur, wenn pruefen(alter_inhalt_bytes) sie für gut hält
    (Vorgabe: gültiges JSON). Für Nicht-JSON (Szenen, mixxx.cfg …) eine eigene Prüfung mitgeben, z. B. lambda b: bool(b)."""
    if isinstance(inhalt, str):
        inhalt = inhalt.encode("utf-8")
    ordner = os.path.dirname(os.path.abspath(pfad))
    os.makedirs(ordner, exist_ok=True)
    if rechte is None:
        try:
            rechte = os.stat(pfad).st_mode & 0o7777
        except OSError:
            rechte = 0o666 & ~_umask()
    fd, tmp = tempfile.mkstemp(prefix="." + os.path.basename(pfad) + ".", suffix=".neu", dir=ordner)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(inhalt)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, rechte)
        if sichern:
            bak_anlegen(pfad, pruefen)
        os.replace(tmp, pfad)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    try:                                              # auch den Ordner-Eintrag auf die Karte bringen
        dfd = os.open(ordner, os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    except OSError:
        pass


def json_gueltig(inhalt):
    """Ist das (bytes) gültiges JSON? Leer = nein."""
    try:
        json.loads(inhalt.decode("utf-8"))
        return True
    except (ValueError, UnicodeDecodeError, AttributeError):
        return False


def bak_anlegen(pfad, pruefen=None):
    """Die jetzige Fassung als .bak behalten – aber nur, wenn sie gut ist (eine kaputte .bak hilft niemandem).
    pruefen(bytes) → bool; Vorgabe: gültiges JSON."""
    try:
        with open(pfad, "rb") as f:
            if not (pruefen or json_gueltig)(f.read()):
                return
    except OSError:
        return
    bak = pfad + ".bak"
    zwischen = bak + ".neu"
    try:
        try:
            os.remove(zwischen)
        except FileNotFoundError:
            pass
        try:
            os.link(pfad, zwischen)                   # harter Link: kostet nichts, os.replace legt danach eine neue Datei an
        except OSError:
            shutil.copyfile(pfad, zwischen)           # FAT-Stick o. Ä. kennt keine Links
            os.chmod(zwischen, os.stat(pfad).st_mode & 0o7777)   # Geheimes (0600) bleibt geheim
        os.replace(zwischen, bak)
    except OSError:
        pass


_bak_anlegen = bak_anlegen                            # alter Name (Tests, ältere Aufrufer)


class _Sperre:
    """fcntl.flock auf <pfad>.sperre mit Zeitgrenze. Gibt nach der Zeitgrenze auf (dann ohne Sperre weiter)."""

    def __init__(self, pfad, zeitgrenze):
        self.pfad, self.zeitgrenze, self.fd, self.gesperrt = pfad + ".sperre", zeitgrenze, None, False

    def __enter__(self):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.pfad)), exist_ok=True)
            self.fd = os.open(self.pfad, os.O_RDWR | os.O_CREAT, 0o666 & ~_umask())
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
    """with sperre(pfad): … – dieselbe Sperre wie json_aendern, für eigene Lese-Ändern-Schreiben-Abläufe."""
    return _Sperre(pfad, zeitgrenze)


def json_aendern(pfad, funktion, vorgabe=None, zeitgrenze=3.0, **schreib_optionen):
    """Lesen → funktion(daten) → schreiben, unter der Sperre <pfad>.sperre. funktion darf die Daten an Ort und Stelle
    ändern (gibt None zurück) oder neue Daten zurückgeben. Gibt die geschriebenen Daten zurück."""
    with _Sperre(pfad, zeitgrenze):
        daten = json_lesen(pfad, vorgabe() if callable(vorgabe) else vorgabe)
        neu = funktion(daten)
        if neu is not None:
            daten = neu
        json_schreiben(pfad, daten, **schreib_optionen)
        return daten


# ---------------------------------------------------------------------------------------------------------
# Mixxx-Bibliothek
# ---------------------------------------------------------------------------------------------------------
def mixxx_laeuft():
    """Läuft Mixxx? Dann gehört ihm die Bibliothek. Im Zweifel (pgrep geht nicht) ja – lieber nicht schreiben."""
    try:
        return subprocess.run(["pgrep", "-x", "mixxx"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=3).returncode == 0
    except Exception:
        return True


def db_verbinden(pfad, schreiben=False, zeitgrenze=5.0, mixxx_pruefen=None, fabrik=sqlite3.Connection):
    """sqlite3-Verbindung mit Zeitgrenze. Lesend: nur lesend geöffnet. Schreibend: verweigert (MixxxLaeuft), solange
    Mixxx läuft. mixxx_pruefen: eigene Prüf-Funktion (z. B. in Tests umgestellt); Vorgabe mixxx_laeuft().
    fabrik: eigene Unterklasse von sqlite3.Connection (z. B. um „gesperrt“ mitzuzählen)."""
    if schreiben:
        if (mixxx_pruefen or mixxx_laeuft)():
            raise MixxxLaeuft()
        con = sqlite3.connect(pfad, timeout=zeitgrenze, factory=fabrik)
    else:
        con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True, timeout=zeitgrenze, factory=fabrik)
    try:
        con.execute(f"PRAGMA busy_timeout = {int(max(0.0, float(zeitgrenze)) * 1000)}")
    except sqlite3.Error:
        pass
    return con
