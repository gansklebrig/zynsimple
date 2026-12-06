# -*- coding: utf-8 -*-
"""
ZynSimple – 📲 Update übers Handy: Die Zentrale-App lädt Programm-Updates vor, solange das Handy Internet hat (WLAN oder
Mobilfunk), und schickt sie am Testort über das eigene WLAN des Zynthian ans Gerät. Der Zynthian braucht kein Internet.

Ablauf (alles hinter PIN und Heimnetz-Schutz der Zentrale, nie über den Fernzugriff):
  GET  /api/update/handy                      → installierte Versionen, Repo und Zweig je Programm, was gerade läuft
  POST /api/update/handy/vergleich            {app, commit, baum:[{pfad, sha, groesse, modus}]}
                                              → {"fehlt": [sha …], "gross_fehlt": [pfad …]} – welche Dateien der Zynthian
                                                noch braucht (alles andere hat er schon in genau dieser Fassung)
  PUT  /api/update/handy/datei?app=…&sha=…    eine Datei; der Zynthian rechnet die git-Prüfsumme nach (falsch = abgelehnt).
                                                Jede Datei für sich – ein Abbruch kostet nur die eine (fortsetzbar).
  POST /api/update/handy/installieren         {app, version, zweig, commit, baum} → prüft alles, baut die Quelle auf der
                                                Karte zusammen und installiert sie auf demselben Weg wie das normale Update
                                                (install.sh, SCHRITT-Zeilen, .vorher, Neustart des Programms).

Prüfungen: nur bekannte Programme, nie eine ältere oder gleiche Version, nicht im Auftritts-Modus, nicht während einer
Installation, Pfade ohne „..“/absolute Pfade, je Datei höchstens 20 MB, alles zusammen höchstens 400 MB, genug Platz
auf der Karte, jede Datei passt zur git-Prüfsumme aus der Liste (die das Handy über https von api.github.com geholt hat),
VERSION in der Liste = angekündigte Version, install.sh und Hauptdatei sind dabei.
Große Klang-Dateien (Ton-Formate, über 8 MB) schickt das Handy nie – sie bleiben, wie sie auf dem Zynthian liegen.
"""
import hashlib
import ipaddress
import os
import re
import shutil
import threading
import time

ABLAGE = os.environ.get("ZS_HANDY_ABLAGE", "/zynthian/zynthian-my-data/.handy-update")
AUSLASSEN = ("tests/", ".github/", "android/")          # braucht das Gerät nicht (install.sh räumt sie ohnehin weg)
TON = (".wav", ".mp3", ".flac", ".ogg", ".opus", ".aif", ".aiff", ".m4a", ".sf2", ".sfz")
GROSS_AB = 8 * 1024 * 1024                              # ab dieser Größe: nie übers Handy
DATEI_MAX = 20 * 1024 * 1024
PAKET_MAX = 400 * 1024 * 1024
ABLAGE_ALTER_S = 7 * 86400

_sperre = threading.Lock()
_lauf = {}                                              # app → Text, solange installiert wird; app + "/fehler"
_sha_merker = {}                                        # (pfad, groesse, mtime) → sha


class Fehler(ValueError):
    pass


def git_sha(daten):
    """Prüfsumme einer Datei wie git sie bildet (Blob) – dieselbe, die api.github.com in der Dateiliste nennt."""
    return hashlib.sha1(b"blob %d\0" % len(daten) + daten).hexdigest()


def datei_sha(pfad):
    try:
        st = os.stat(pfad)
    except OSError:
        return None
    k = (pfad, st.st_size, st.st_mtime_ns)
    if k not in _sha_merker:
        h = hashlib.sha1(b"blob %d\0" % st.st_size)
        with open(pfad, "rb") as f:
            for teil in iter(lambda: f.read(1 << 20), b""):
                h.update(teil)
        _sha_merker[k] = h.hexdigest()
    return _sha_merker[k]


def ist_gross(e):
    return e["pfad"].lower().endswith(TON) or int(e.get("groesse") or 0) > GROSS_AB


def ausgelassen(pfad):
    return pfad.startswith(AUSLASSEN)


def lokal(adresse):
    """Nur aus dem eigenen Netz (privat, Verbindungs-lokal oder das Gerät selbst)."""
    try:
        a = ipaddress.ip_address(str(adresse).split("%")[0])
    except ValueError:
        return False
    if getattr(a, "ipv4_mapped", None):
        a = a.ipv4_mapped
    return a.is_private or a.is_loopback or a.is_link_local


def _sha_ok(s):
    return bool(re.fullmatch(r"[0-9a-f]{40}", str(s or "")))


def baum_pruefen(baum):
    """Liste vom Handy prüfen → saubere Einträge [{pfad, sha, groesse, modus}]"""
    if not isinstance(baum, list) or not baum or len(baum) > 20000:
        raise Fehler("Dateiliste fehlt oder ist zu lang")
    erg, summe, gesehen = [], 0, set()
    for e in baum:
        if not isinstance(e, dict):
            raise Fehler("Dateiliste kaputt")
        p = str(e.get("pfad", ""))
        teile = p.split("/")
        if (not p or p.startswith("/") or "\\" in p or "\0" in p or any(t in ("", ".", "..") for t in teile)
                or p in gesehen or len(p) > 400):
            raise Fehler(f"Ungültiger Pfad in der Dateiliste: {p[:80]!r}")
        if not _sha_ok(e.get("sha")):
            raise Fehler(f"Ungültige Prüfsumme für {p[:80]}")
        try:
            g = int(e.get("groesse") or 0)
        except (TypeError, ValueError):
            raise Fehler(f"Ungültige Größe für {p[:80]}")
        if g < 0:
            raise Fehler(f"Ungültige Größe für {p[:80]}")
        gesehen.add(p)
        x = {"pfad": p, "sha": e["sha"], "groesse": g, "modus": "100755" if str(e.get("modus")) == "100755" else "100644"}
        if not ausgelassen(p):
            summe += g
            erg.append(x)
    if summe > PAKET_MAX:
        raise Fehler(f"Paket zu groß ({summe / 1e6:.0f} MB)")
    return erg


def _blob(app, sha):
    return os.path.join(ABLAGE, app, sha)


def vergleich(app, ordner, baum):
    """Was braucht der Zynthian noch? → {"fehlt": [sha], "gross_fehlt": [pfad]}"""
    baum = baum_pruefen(baum)
    fehlt, gross_fehlt = [], []
    for e in baum:
        ziel = os.path.join(ordner, e["pfad"])
        if ist_gross(e):
            if not os.path.isfile(ziel):
                gross_fehlt.append(e["pfad"])
            continue
        if os.path.isfile(_blob(app, e["sha"])):
            continue
        try:
            gleich = os.path.getsize(ziel) == e["groesse"] and datei_sha(ziel) == e["sha"]
        except OSError:
            gleich = False
        if not gleich and e["sha"] not in fehlt:
            fehlt.append(e["sha"])
    return {"fehlt": fehlt, "gross_fehlt": gross_fehlt}


def datei_annehmen(app, sha, daten):
    """Eine Datei vom Handy: nur wenn sie zur Prüfsumme passt. Gleich da = fertig (fortsetzbar)."""
    if not _sha_ok(sha):
        raise Fehler("Ungültige Prüfsumme")
    if len(daten) > DATEI_MAX:
        raise Fehler("Datei zu groß")
    if git_sha(daten) != sha:
        raise Fehler("Prüfsumme passt nicht – Datei abgelehnt")
    ziel = _blob(app, sha)
    if os.path.isfile(ziel):
        return "schon da"
    os.makedirs(os.path.dirname(ziel), exist_ok=True)
    frei = shutil.disk_usage(os.path.dirname(ziel)).free
    if frei < len(daten) + 100_000_000:
        raise Fehler(f"Zu wenig Platz auf der Karte ({frei / 1e6:.0f} MB frei)")
    tmp = ziel + ".teil"
    with open(tmp, "wb") as f:
        f.write(daten)
    os.replace(tmp, ziel)
    return "ok"


def version_tupel(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v or "0"))) or (0,)


def quelle_bauen(app, ordner, baum, version, haupt, ziel):
    """Aus abgelegten Dateien und schon vorhandenen (gleiche Prüfsumme) die vollständige Quelle bauen."""
    baum = baum_pruefen(baum)
    pfade = {e["pfad"] for e in baum}
    for muss in ("install.sh", "VERSION", haupt):
        if muss not in pfade:
            raise Fehler(f"Im Paket fehlt {muss}")
    os.makedirs(ziel, exist_ok=True)
    for e in baum:
        z = os.path.join(ziel, e["pfad"])
        os.makedirs(os.path.dirname(z), exist_ok=True)
        vorhanden = os.path.join(ordner, e["pfad"])
        if ist_gross(e):
            if not os.path.isfile(vorhanden):
                raise Fehler(f"Große Datei {e['pfad']} fehlt auf dem Zynthian – dieses Update braucht Internet am Zynthian")
            shutil.copyfile(vorhanden, z)
        elif os.path.isfile(_blob(app, e["sha"])):
            shutil.copyfile(_blob(app, e["sha"]), z)
        elif os.path.isfile(vorhanden) and datei_sha(vorhanden) == e["sha"]:
            shutil.copyfile(vorhanden, z)
        else:
            raise Fehler(f"Datei fehlt noch: {e['pfad']} – bitte nochmal übertragen")
        if datei_sha(z) != e["sha"] and not ist_gross(e):
            raise Fehler(f"Prüfsumme stimmt nicht: {e['pfad']}")
        os.chmod(z, 0o755 if e["modus"] == "100755" else 0o644)
    with open(os.path.join(ziel, "VERSION"), encoding="utf-8") as f:
        drin = f.read().strip()
    if drin != str(version).strip():
        raise Fehler(f"VERSION im Paket ({drin}) passt nicht zur angekündigten ({version})")
    return ziel


def aufraeumen(app=None, alter_s=ABLAGE_ALTER_S):
    """Abgelegtes weg: ein Programm ganz (nach der Installation) oder alles, was älter als eine Woche ist."""
    if app:
        shutil.rmtree(os.path.join(ABLAGE, app), ignore_errors=True)
        return
    jetzt = time.time()
    for wurzel, _, dateien in os.walk(ABLAGE):
        for d in dateien:
            p = os.path.join(wurzel, d)
            try:
                if jetzt - os.path.getmtime(p) > alter_s or (d.endswith(".teil") and jetzt - os.path.getmtime(p) > 3600):
                    os.remove(p)
            except OSError:
                pass


def ablage_groesse():
    n = 0
    for wurzel, _, dateien in os.walk(ABLAGE):
        for d in dateien:
            try:
                n += os.path.getsize(os.path.join(wurzel, d))
            except OSError:
                pass
    return n
