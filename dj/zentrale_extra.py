# -*- coding: utf-8 -*-
"""
Zynthian-Zentrale – Erweiterungen:
  • Tasten: Hotkeys aller Programme ansehen und belegen (dj/kombis.py)
  • Sichern: alle Einstellungen, Belegungen, Szenen und die DJ-Bibliothek (Sterne, BPM, Tonart, Playlists) als eine
    ZIP-Datei – herunterladen, zurückspielen (mit Rückgängig), dazu täglich eine automatische Sicherung auf dem Gerät
    und täglich eine Kopie nur der Mixxx-Bibliothek (nur wenn heil, die letzten 3; dj/.bibliothek-sicherungen auf der
    Karte – von dort holt die Selbstheilung beim Start eine kaputte Bibliothek zurück)
  • Protokoll: Abstürze, Hänger, Aussetzer, Wechsel, Unterspannung als Zeitleiste – und eine Übersicht je Tag
  • Dauertest: starten, beenden, Stand und Berichte
  • Alles prüfen: Gesundheits-Check des ganzen Geräts als Ampel (dj/gesundheit.py, GET /api/gesundheit)
Keine Musik in der Sicherung (die liegt ohnehin auf der Karte bzw. dem Stick).
"""
import glob
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import threading
import time
import zipfile
from urllib.parse import parse_qs, urlparse

HIER = os.path.dirname(os.path.abspath(__file__))
MEIN = os.environ.get("ZS_MEIN", "/zynthian/zynthian-my-data")
ZS = os.path.join(MEIN, "zynsimple")
SICHERUNGEN = os.environ.get("ZS_SICHERUNGEN", os.path.join(MEIN, "sicherungen"))
AUTO_BEHALTEN = 5
MIXXX_DB = os.environ.get("ZS_MIXXX_DB", os.path.join(MEIN, "dj", ".mixxx", "mixxxdb.sqlite"))
# Bibliotheks-Sicherungen bewusst auf der Karte (nicht in sicherungen/, die auf dem USB-Speicher liegen können und beim
# Start noch nicht eingehängt sind) – derselbe Pfad wie in selbstheilung.py
BIB_SICHERUNGEN = os.environ.get("ZS_BIB_SICHERUNGEN", os.path.join(MEIN, "dj", ".bibliothek-sicherungen"))
BIB_BEHALTEN = 3
SPIELT = os.environ.get("ZS_SPIELT", "/run/zynsimple-spielt")
AUFTRITT = os.environ.get("ZS_AUFTRITT", os.path.join(MEIN, "auftritt-modus"))
VORHER_BEHALTEN = 3


def _modul(name, datei):
    import sys
    m = sys.modules.get(name)
    if m is None:
        spec = importlib.util.spec_from_file_location(name, os.path.join(HIER, datei))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        sys.modules[name] = m
    return m


def kombis():
    return _modul("zs_dj_kombis", "kombis.py")


def gesundheit():
    return _modul("zs_dj_gesundheit", "gesundheit.py")


def dauertest():
    return _modul("zs_dj_dauertest", "dauertest.py")


def _aktiv(dienst):
    try:
        return subprocess.run(["systemctl", "is-active", "--quiet", dienst], timeout=5).returncode == 0
    except Exception:
        return False


def _setze(d, schluessel, wert):
    d = d if isinstance(d, dict) else {}
    d[schluessel] = wert
    return d


def waehrend_test(pfad, aendern=None):
    """Läuft ein Dauertest, gilt eine Änderung aus der Zentrale als dein neuer Stand: sie wandert auch in die Sicherung,
    die der Test am Ende zurückspielt (dauertest.uebernehmen). Nie ein Fehler nach außen. → True, wenn übernommen."""
    try:
        return bool(dauertest().uebernehmen(pfad, aendern))
    except Exception as e:
        print("Dauertest-Sicherung anpassen:", e, flush=True)
        return False


# =============================================================================================================
# Tasten (Hotkeys)
# =============================================================================================================
def tasten_stand():
    k = kombis()
    tb = _modul("zs_dj_tasten", "tastenbelegung.py")
    progs = {}
    for p, name in k.PROGRAMME.items():
        progs[p] = {"name": name, "katalog": k.katalog(p), "kombis": k.laden(p), "standard": k.STANDARD.get(p, {})}
    return {"programme": progs, "layout": tb.LAYOUT, "anzeige": tb.ANZEIGE, "fest": list(k.FEST), "ebene": list(k.EBENE),
            "symbol": k.SYMBOL, "max": k.MAX_TASTEN,
            "halten_programme": list(getattr(k, "HALTEN_PROGRAMME", ())),
            "halten_zeiten": [0.5, 1.0, 1.5, 2.0, 3.0, 5.0]}


def tasten_speichern(programm, liste):
    k = kombis()
    if programm not in k.PROGRAMME:
        raise ValueError("Unbekanntes Programm")
    gespeichert, fehler = k.speichern(programm, liste)
    hinweis = "Gilt im DJ-Pult beim nächsten Start" if programm == "dj" else "Gilt sofort"
    if waehrend_test(k.DATEI, lambda d: _setze(d, programm, gespeichert)):
        hinweis += " · bleibt auch nach dem Dauertest"
    return {"kombis": gespeichert, "fehler": fehler, "text": f"✓ gespeichert · {hinweis}" if not fehler else
            f"{len(fehler)} Eintrag/Einträge nicht übernommen: " + "; ".join(f["fehler"] for f in fehler[:3])}


# =============================================================================================================
# Sichern und Zurückspielen
# =============================================================================================================
def _sicherungs_liste():
    """Was in eine Sicherung gehört (Pfade unter /zynthian/zynthian-my-data). Dateien oder Ordner."""
    liste = []
    try:                                  # Auftritts-Modus gehört nicht in eine Sicherung (sonst sperrte eine alte die Updates)
        liste += [p for p in dauertest().SICHERN if os.path.basename(p) != "auftritt-modus"]
    except Exception:
        pass
    liste += [os.path.join(MEIN, x) for x in (
        "tasten.json", "tasten-kombis.json",
        "zynsimple/zynsimple.json", "zynsimple/settings.json", "zynsimple/zynsimple_state.json", "zynsimple/szenen",
        "dj/pads.json", "dj/regler.json", "dj/uebergang.json", "dj/.mixxx/mixxxdb.sqlite", "dj/.mixxx/mixxx.cfg",
        "imres/einstellungen.sh", "imres/optionen.json",
        "bardhero/einstellungen.json", "bardhero/rekorde.json",
        "tekkmaschine/einstellungen.json", "tekkmaschine/setliste.json", "tekkmaschine/projekte",
        "snapshots")]
    erg = []
    for p in liste:
        p = os.path.normpath(p)
        if p.startswith(MEIN + os.sep) and p not in erg:
            erg.append(p)
    return erg


def _erlaubt(rel):
    """Darf dieser Eintrag einer ZIP zurückgespielt werden? (nur was auch gesichert wird – nie Programme)"""
    if not rel or rel.startswith("/") or ".." in rel.split("/"):
        return False
    ziel = os.path.normpath(os.path.join(MEIN, rel))
    for p in _sicherungs_liste():
        if ziel == p or ziel.startswith(p + os.sep):
            return True
    return False


def sicherung_bauen(ziel=None):
    """ZIP mit allem aus _sicherungs_liste(). ziel=None → Bytes zurück, sonst in diese Datei."""
    puffer = io.BytesIO() if ziel is None else None
    tmp = None if ziel is None else ziel + ".teil"
    n, ohne_db = 0, False
    with zipfile.ZipFile(puffer if ziel is None else tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for p in _sicherungs_liste():
            if os.path.isfile(p):
                pfade = [p]
            elif os.path.isdir(p):
                pfade = [os.path.join(w, f) for w, _, fs in os.walk(p) for f in fs]
            else:
                continue
            for q in pfade:
                try:
                    if os.path.getsize(q) > 200 * 1024 * 1024:
                        continue
                    if q.endswith("mixxxdb.sqlite"):
                        roh = _sqlite_kopie(q)
                        if roh is None:                # beschädigt → nicht mitsichern (verdrängte sonst heile Sicherungen)
                            ohne_db = True
                            continue
                        z.writestr(os.path.relpath(q, MEIN), roh)
                    else:
                        z.write(q, os.path.relpath(q, MEIN))
                    n += 1
                except OSError:
                    pass
        z.writestr("SICHERUNG.txt", f"Zynthian-Sicherung vom {time.strftime('%d.%m.%Y %H:%M')} · {n} Dateien\n"
                                    "Zurückspielen: Zynthian-Zentrale → Sichern → „Sicherung zurückspielen“.\n"
                                    + ("Die Mixxx-Bibliothek fehlt: sie war beim Sichern beschädigt (🩺 Alles prüfen → "
                                       "„Bibliothek reparieren“).\n" if ohne_db else ""))
    if ziel is None:
        return puffer.getvalue()
    os.replace(tmp, ziel)
    return ziel


def _db_heil(pfad, zeitgrenze=60):
    """quick_check = ok und eine Tabelle library? (mit Zeitgrenze – hängt nie)"""
    import sqlite3
    try:
        con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True, timeout=2)
        ende = time.monotonic() + zeitgrenze
        con.set_progress_handler(lambda: 1 if time.monotonic() > ende else 0, 20000)
        try:
            if [r[0] for r in con.execute("PRAGMA quick_check").fetchmany(2)] != ["ok"]:
                return False
            return con.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name='library'").fetchone()[0] == 1
        finally:
            con.close()
    except sqlite3.Error:
        return False


def _sqlite_sichern(pfad, ziel):
    """Stimmige Kopie der Bibliothek nach <ziel>, auch wenn gerade jemand liest (SQLite-Backup statt Datei kopieren).
    → True nur, wenn die Kopie heil ist. Nie die Datei roh kopieren: mitten im Schreiben von Mixxx wäre die Kopie kaputt."""
    import sqlite3
    try:
        os.remove(ziel)
    except OSError:
        pass
    try:
        import sicher_schreiben
        q = sicher_schreiben.db_verbinden(pfad, zeitgrenze=10)
        try:
            z = sqlite3.connect(ziel)
            try:
                q.backup(z)
            finally:
                z.close()
        finally:
            q.close()
    except Exception:
        return False
    return _db_heil(ziel)


def _sqlite_kopie(pfad):
    """Bytes einer heilen Kopie der Bibliothek – None, wenn sie beschädigt ist (dann gehört sie in keine Sicherung)."""
    import tempfile
    fd, tmp = tempfile.mkstemp(suffix=".sqlite", dir=os.path.dirname(pfad))
    os.close(fd)
    try:
        if not _sqlite_sichern(pfad, tmp):
            return None
        with open(tmp, "rb") as f:
            return f.read()
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def bibliothek_sichern(jetzt=False):
    """Einmal am Tag eine Kopie nur der Mixxx-Bibliothek (Sterne, BPM, Tonart, Hotcues, Playlists) – nur wenn heil,
    die letzten 3 bleiben. → Pfad der neuen Sicherung, None (heute schon / nichts zu tun) oder "beschaedigt"."""
    if not os.path.isfile(MIXXX_DB):
        return None
    os.makedirs(BIB_SICHERUNGEN, exist_ok=True)
    ziel = os.path.join(BIB_SICHERUNGEN, f"mixxxdb-{time.strftime('%Y-%m-%d')}.sqlite")
    if os.path.exists(ziel) and not jetzt:
        return None
    if not jetzt:                                # während gespielt wird oder im Auftritts-Modus ruht das (nächste Stunde wieder)
        try:
            if os.path.exists(AUFTRITT) or time.time() - os.path.getmtime(SPIELT) < 180:
                return None
        except OSError:
            pass
    try:
        if shutil.disk_usage(BIB_SICHERUNGEN).free < 2 * os.path.getsize(MIXXX_DB) + 300 * 1024 * 1024:
            return None
    except OSError:
        return None
    teil = ziel + ".teil"
    if not _sqlite_sichern(MIXXX_DB, teil):
        try:
            os.remove(teil)
        except OSError:
            pass
        return "beschaedigt"                     # eine kaputte Bibliothek verdrängt nie eine heile Sicherung
    try:
        fd = os.open(teil, os.O_RDONLY)
        os.fsync(fd)
        os.close(fd)
    except OSError:
        pass
    os.replace(teil, ziel)
    alte = sorted(glob.glob(os.path.join(BIB_SICHERUNGEN, "mixxxdb-*.sqlite")), key=os.path.getmtime, reverse=True)
    for p in alte[BIB_BEHALTEN:]:
        try:
            os.remove(p)
        except OSError:
            pass
    return ziel


def bibliothek_sicherungen():
    try:
        return [{"name": os.path.basename(p), "t": int(os.path.getmtime(p)), "groesse": os.path.getsize(p)}
                for p in sorted(glob.glob(os.path.join(BIB_SICHERUNGEN, "mixxxdb-*.sqlite")), key=os.path.getmtime, reverse=True)]
    except OSError:
        return []


def sicherungen():
    os.makedirs(SICHERUNGEN, exist_ok=True)
    out = []
    for p in sorted(glob.glob(os.path.join(SICHERUNGEN, "*.zip")), key=os.path.getmtime, reverse=True):
        n = os.path.basename(p)
        out.append({"name": n, "t": int(os.path.getmtime(p)), "groesse": os.path.getsize(p),
                    "art": "auto" if n.startswith("auto-") else ("vorher" if n.startswith("vor-") else "eigen")})
    return out


def _aufraeumen(praefix, behalten):
    alte = sorted(glob.glob(os.path.join(SICHERUNGEN, praefix + "*.zip")), key=os.path.getmtime, reverse=True)
    for p in alte[behalten:]:
        try:
            os.remove(p)
        except OSError:
            pass


def auto_sicherung():
    """Einmal am Tag eine Sicherung auf dem Gerät (die letzten 5 bleiben) – und eine Kopie nur der Bibliothek."""
    try:
        bibliothek_sichern()
    except Exception:
        pass
    os.makedirs(SICHERUNGEN, exist_ok=True)
    heute = os.path.join(SICHERUNGEN, f"auto-{time.strftime('%Y-%m-%d')}.zip")
    if os.path.exists(heute):
        return None
    if shutil.disk_usage(SICHERUNGEN).free < 800 * 1024 * 1024:
        return None
    sicherung_bauen(heute)
    _aufraeumen("auto-", AUTO_BEHALTEN)
    return heute


def auto_sicherung_faden():
    def lauf():
        time.sleep(120)                          # erst nach dem Start in Ruhe
        while True:
            try:
                auto_sicherung()
            except Exception:
                pass
            time.sleep(3600)
    threading.Thread(target=lauf, name="zentrale-sicherung", daemon=True).start()


_zurueck = {"laeuft": False, "text": "", "fehler": ""}
PROGRAMME_DIENSTE = {"zynsimple-dj": "DJ-Pult", "imres-buehne": "Barden Beats", "bard-hero": "Bard Hero",
                     "tekk-maschine": "Tekk-Maschine"}


def zurueck_stand():
    return dict(_zurueck)


def zurueckspielen(zip_bytes=None, name=None):
    """Sicherung zurückspielen: aus hochgeladenen Bytes oder einer Sicherung auf dem Gerät (name).
    Vorher wird der jetzige Stand als „vor-…“ gesichert (= Rückgängig)."""
    if _zurueck["laeuft"]:
        raise ValueError("Es wird gerade schon zurückgespielt")
    for d, n in PROGRAMME_DIENSTE.items():
        if _aktiv(d):
            raise ValueError(f"{n} läuft gerade – erst ins Mischpult wechseln (es speichert beim Beenden und würde die "
                             "Sicherung sonst gleich wieder überschreiben)")
    if name:
        p = os.path.join(SICHERUNGEN, os.path.basename(name))
        if not os.path.isfile(p):
            raise ValueError("Diese Sicherung gibt es nicht mehr")
        with open(p, "rb") as f:
            zip_bytes = f.read()
    try:
        z = zipfile.ZipFile(io.BytesIO(zip_bytes))
        if z.testzip() is not None:
            raise ValueError("Die ZIP-Datei ist beschädigt")
        eintraege = [i for i in z.infolist() if not i.is_dir() and _erlaubt(i.filename)]
    except zipfile.BadZipFile:
        raise ValueError("Das ist keine Sicherung (keine ZIP-Datei)")
    if not eintraege:
        raise ValueError("In dieser Datei ist nichts, was zurückgespielt werden kann")
    os.makedirs(SICHERUNGEN, exist_ok=True)
    vorher = os.path.join(SICHERUNGEN, f"vor-zurueckspielen-{time.strftime('%Y-%m-%d_%H%M%S')}.zip")
    sicherung_bauen(vorher)
    _aufraeumen("vor-", VORHER_BEHALTEN)
    _zurueck.update(laeuft=True, text="Mischpult wird beendet …", fehler="")

    def lauf():
        try:
            mischpult = _aktiv("zynthian")
            if mischpult:
                subprocess.run(["systemctl", "stop", "zynthian"], timeout=90)
            _zurueck["text"] = f"Spiele {len(eintraege)} Dateien zurück …"
            behalten = []
            for i in eintraege:
                ziel = os.path.normpath(os.path.join(MEIN, i.filename))
                os.makedirs(os.path.dirname(ziel), exist_ok=True)
                with z.open(i) as q:
                    daten = q.read()
                if ziel.endswith(".json"):
                    daten, k = nur_nutzer_einstellungen(daten, ziel)
                    behalten += k
                with open(ziel + ".neu", "wb") as f:
                    f.write(daten)
                os.replace(ziel + ".neu", ziel)
            try:                                       # veraltete Update-Einträge sicher richtigstellen
                _modul("zs_update_kanal", "update_kanal.py").aufraeumen(os.path.join(ZS, "zynsimple.json"),
                                                                        os.path.join(ZS, "update.log"))
            except Exception:
                pass
            if behalten:
                _zurueck["behalten"] = sorted(set(behalten))
            if mischpult:
                _zurueck["text"] = "Mischpult startet wieder …"
                subprocess.run(["systemctl", "start", "--no-block", "zynthian"], timeout=30)
            _zurueck["text"] = (f"✓ {len(eintraege)} Dateien zurückgespielt · vorheriger Stand: {os.path.basename(vorher)}"
                                + (f" · Update-/interne Einstellungen blieben wie sie waren ({', '.join(sorted(set(behalten)))})"
                                   if behalten else ""))
        except Exception as e:
            _zurueck["fehler"] = str(e)
            try:
                subprocess.run(["systemctl", "start", "--no-block", "zynthian"], timeout=30)
            except Exception:
                pass
        finally:
            _zurueck["laeuft"] = False
    threading.Thread(target=lauf, name="zentrale-zurueck", daemon=True).start()
    return f"Wird zurückgespielt ({len(eintraege)} Dateien) – der jetzige Stand liegt als „{os.path.basename(vorher)}“ bereit"


def nur_nutzer_einstellungen(daten, ziel):
    """Aus einer Sicherung nur Nutzer-Einstellungen übernehmen: Update-, Kanal-, Versions- und interne Merker
    (update_kanal.INTERNE_SCHLUESSEL) bleiben so, wie sie JETZT sind – eine alte Sicherung darf nie das Update auf einen
    alten Zweig lenken oder Updates abschalten. → (Bytes, [behaltene Schlüssel])"""
    try:
        alt = json.loads(daten.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return daten, []
    if not isinstance(alt, dict):
        return daten, []
    try:
        with open(ziel, encoding="utf-8") as f:
            jetzt = json.load(f)
        if not isinstance(jetzt, dict):
            jetzt = {}
    except (OSError, ValueError):
        jetzt = {}
    intern = _modul("zs_update_kanal", "update_kanal.py").INTERNE_SCHLUESSEL
    neu, behalten = dict(alt), []
    for k in intern:
        if k in alt or k in jetzt:
            if alt.get(k) != jetzt.get(k):
                behalten.append(k)
            if k in jetzt:
                neu[k] = jetzt[k]
            else:
                neu.pop(k, None)
    return json.dumps(neu, ensure_ascii=False, indent=2).encode("utf-8"), behalten


def sicherung_datei(name):
    p = os.path.join(SICHERUNGEN, os.path.basename(name))
    if not os.path.isfile(p) or not p.endswith(".zip"):
        raise ValueError("Diese Sicherung gibt es nicht")
    return p


def sicherung_loeschen(name):
    os.remove(sicherung_datei(name))
    return "✓ gelöscht"


# =============================================================================================================
# Protokoll: alles, was schiefging oder auffiel, als Zeitleiste
# =============================================================================================================
DIAG = os.environ.get("ZS_DIAG_ORDNER", os.path.join(MEIN, "dj", "MUSIK gekauft", "_Diagnose"))
WACHE = os.path.join(ZS, "wache.log")
HAENGER = os.path.join(ZS, "haenger.log")
ARTEN = {
    "absturz": ("💥", "Absturz"), "haenger": ("⏸", "Hänger"), "aussetzer": ("〰", "Aussetzer (Knackser)"),
    "wechsel": ("⇄", "Ungeplanter Wechsel"), "strom": ("⚡", "Unterspannung"), "start": ("⏻", "Gerät gestartet"),
    "dauertest": ("🧪", "Dauertest"), "bericht": ("📄", "Bericht"), "warm": ("🌡", "Zu warm"),
}
_ZEIT = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})")


def _t(text):
    try:
        return int(time.mktime(time.strptime(text, "%Y-%m-%d %H:%M:%S")))
    except ValueError:
        return 0


def _datei_art(name):
    n = name.lower()
    if "absturz" in n or "crash" in n:
        return "absturz"
    if "haenger" in n or "hänger" in n:
        return "haenger"
    if n.startswith("wechsel"):
        return "wechsel"
    if n.startswith("dauertest"):
        return "dauertest"
    if n.startswith("wache"):
        return None                               # Rohprotokoll – die Ereignisse daraus kommen einzeln
    return "bericht"


def _wache_zeilen():
    """Zeilen aus wache.log und den gespeicherten Abschnitten (wache-bis-…) – ohne Doppelte."""
    pfade = sorted(glob.glob(os.path.join(DIAG, "wache-bis-*.txt")), key=os.path.getmtime) + [WACHE]
    gesehen = set()
    for p in pfade:
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                for z in f:
                    z = z.rstrip("\n")
                    if z in gesehen:
                        continue
                    gesehen.add(z)
                    yield z
        except OSError:
            pass


def protokoll(tage=14):
    seit = time.time() - tage * 86400
    ev = []
    strom_alt, temp_warn = None, 0
    for z in _wache_zeilen():
        if z.startswith("=== Start "):
            m = re.search(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", z)
            if m:
                ev.append({"t": _t(m.group(1)), "art": "start", "text": "Zynthian gestartet"})
            continue
        m = _ZEIT.match(z)
        if not m:
            if "Undervoltage" in z or "Unterspannung" in z:
                ev.append({"t": 0, "art": "strom", "text": z[-120:]})
            continue
        t = _t(m.group(1))
        if " AUSSETZER " in z:
            n = re.search(r"AUSSETZER (\d+)", z)
            ev.append({"t": t, "art": "aussetzer", "n": int(n.group(1)) if n else 1, "text": z[20:160]})
        elif " WECHSEL ungeplant" in z:
            ev.append({"t": t, "art": "wechsel", "text": z[20:140]})
        elif " strom=" in z:
            s = re.search(r"strom=(0x[0-9a-f]+)", z)
            if s:
                wert = int(s.group(1), 16)
                if wert & 0x1 and strom_alt is not None and not (strom_alt & 0x1):
                    ev.append({"t": t, "art": "strom", "text": "Unterspannung gerade jetzt (Netzteil zu schwach?)"})
                elif wert & 0x10000 and (strom_alt is None or not (strom_alt & 0x10000)):
                    ev.append({"t": t, "art": "strom", "text": "Seit dem Start gab es Unterspannung (Netzteil/Kabel prüfen)"})
                strom_alt = wert
            w = re.search(r"temp=([\d.]+)", z)
            if w and float(w.group(1)) >= 75 and t - temp_warn > 600:
                temp_warn = t
                ev.append({"t": t, "art": "warm", "text": f"{w.group(1)} °C"})
    try:
        with open(HAENGER, encoding="utf-8", errors="replace") as f:
            for z in f:
                m = _ZEIT.match(z)
                if m:
                    ev.append({"t": _t(m.group(1)), "art": "haenger", "text": z[20:180].strip()})
    except OSError:
        pass
    for p in glob.glob(os.path.join(DIAG, "*.txt")):
        art = _datei_art(os.path.basename(p))
        if art:
            ev.append({"t": int(os.path.getmtime(p)), "art": art, "text": os.path.basename(p), "datei": os.path.basename(p)})
    # Wechsel-Berichte und die Zeile in der Wache sind dasselbe Ereignis
    dateien_t = [e["t"] for e in ev if e.get("datei") and e["art"] == "wechsel"]
    ev = [e for e in ev if not (e["art"] == "wechsel" and not e.get("datei") and any(abs(e["t"] - x) < 120 for x in dateien_t))]
    ev = [e for e in ev if e["t"] == 0 or e["t"] >= seit]
    ev.sort(key=lambda e: e["t"], reverse=True)
    # Übersicht je Tag
    tage_ = {}
    for e in ev:
        if not e["t"]:
            continue
        tag = time.strftime("%Y-%m-%d", time.localtime(e["t"]))
        d = tage_.setdefault(tag, {k: 0 for k in ARTEN})
        d[e["art"]] += e.get("n", 1) if e["art"] == "aussetzer" else 1
    return {"ereignisse": ev[:400], "tage": [dict(tag=k, **v) for k, v in sorted(tage_.items(), reverse=True)],
            "arten": {k: {"symbol": s, "name": n} for k, (s, n) in ARTEN.items()}}


# =============================================================================================================
# Dauertest
# =============================================================================================================
def dauertest_stand():
    dt = dauertest()
    d = dt.stand_lesen()
    d["berichte"] = [{"name": os.path.basename(p), "t": int(os.path.getmtime(p))}
                     for p in sorted(glob.glob(os.path.join(DIAG, "dauertest-*.txt")), key=os.path.getmtime, reverse=True)[:10]]
    return d


def dauertest_befehl(was, stunden=6, minuten=5, nur=None):
    dt = dauertest()
    if was == "start":
        stunden = max(0.1, min(24.0, float(stunden)))
        minuten = max(1.0, min(60.0, float(minuten)))
        # nur: ein Schlüssel ("tekk"), eine Liste (["tekk", "dj"]) oder "alle" – leer/alle = jedes eingerichtete Programm
        if isinstance(nur, str):
            nur = [x for x in nur.split(",") if x.strip()]
        nur = [str(x).strip() for x in (nur or []) if str(x).strip() and str(x).strip() != "alle"] or None
        return dt.start(stunden, minuten, nur)
    if was == "abendprobe":
        # 🌙 Abendprobe: eine halbe Stunde nur das Mischpult, alle 3 Minuten beendet und neu gestartet
        text = dt.start(ABENDPROBE["stunden"], ABENDPROBE["minuten"], list(ABENDPROBE["nur"]))
        return ("🌙 Abendprobe läuft: 30 Minuten nur das Mischpult, alle 3 Minuten neu gestartet"
                if str(text).startswith("Stresstest läuft") else text)
    if was == "stopp":
        return dt.stopp()
    raise ValueError("Unbekannter Befehl")


ABENDPROBE = {"stunden": 0.5, "minuten": 3, "nur": ("zynthian",)}


# =============================================================================================================
# Zusätzliche Endpunkte – ohne dj/zentrale.py anzufassen
# =============================================================================================================
_ZENTRALE = {}                  # das Modul der Zentrale (für die gemerkte Update-Suche), sobald sein Handler entsteht


def _update_merker():
    """Was die Zentrale zuletzt bei GitHub gefunden hat (ohne selbst ins Netz zu gehen) – oder None"""
    m = _ZENTRALE.get("modul")
    u = getattr(m, "_update", None) or {}
    return u.get("daten") if u.get("t") and time.time() - u["t"] < 12 * 3600 else None


def _gesundheit_get(handler, q):
    return gesundheit().pruefe_alles(_update_merker)


ZUSATZ_GET = {"/api/gesundheit": _gesundheit_get}


def einhaengen(klasse, modul=None):
    """Hängt die Endpunkte aus ZUSATZ_GET vor das do_GET der Zentrale. Gleiche Regeln wie dort: PIN bzw. Anmeldung
    (erlaubt()), Antwort als JSON, Fehler als {"fehler": …}. Mehrfach aufrufen schadet nicht.
    dj/zentrale.py ruft das direkt nach „class Handler“ auf (der Eingang für draußen erbt davon).
    modul: das Modul der Zentrale (für die gemerkte Update-Suche); Vorgabe: das Modul, in dem die Klasse steht."""
    import sys
    _ZENTRALE["modul"] = modul or sys.modules.get(klasse.__module__)
    if klasse.__dict__.get("_zusatz_eingehaengt"):
        return klasse
    vorher = klasse.do_GET

    def do_GET(self):
        p = urlparse(self.path).path
        tu = ZUSATZ_GET.get(p)
        if tu is None:
            return vorher(self)
        if not self.erlaubt():
            return self.antwort(401, {"fehler": "pin"})
        try:
            return self.antwort(200, tu(self, parse_qs(urlparse(self.path).query)))
        except (ValueError, RuntimeError) as e:
            return self.antwort(400, {"fehler": str(e)})
        except Exception as e:
            return self.antwort(500, {"fehler": f"{type(e).__name__}: {e}"})

    klasse.do_GET = do_GET
    klasse._zusatz_eingehaengt = True
    return klasse
