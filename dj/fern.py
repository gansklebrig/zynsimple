#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZynSimple – Fernzugriff auf die Zynthian-Zentrale von unterwegs (über Tailscale Funnel), mit Anmeldung.

Aufbau
  • Die Zentrale hört wie bisher im Heimnetz auf Port 8091 (dort ändert sich nichts).
  • Für draußen gibt es einen zweiten Eingang nur auf 127.0.0.1:8092. Den reicht Tailscale Funnel als
    https://<gerät>.<tailnet>.ts.net ins Internet weiter – der Zynthian baut die Verbindung selbst nach außen auf,
    darum geht das an jedem LAN/WLAN, ohne Router-Einstellungen. Sonst ist von außen nichts offen (kein SSH, kein 8091).
  • Draußen geht nichts ohne Anmeldung (E-Mail + Passwort). Die Konten liegen nur auf diesem Zynthian
    (PBKDF2-SHA256, Datei nur für root lesbar) – kein fremder Server, keine fremden Daten.
  • Was etwas verändert (Knöpfe, Löschen, Updates, Hochladen, Sicherung laden …), verlangt draußen das Passwort
    nochmal, wenn die letzte Eingabe länger als 15 Minuten her ist.
  • Bremsen gegen Passwort-Raten: 5 Fehlversuche je Adresse in 15 min → 15 min gesperrt; 20 Fehlversuche insgesamt in
    einer Stunde → Anmeldung 30 min für alle zu. Jede Anmeldung (auch misslungen) steht im Protokoll.
  • Konten anlegen und löschen geht nur im Heimnetz – nie von draußen.
  • Im Auftritts-Modus ist der Fernzugriff zu (abschaltbar: „auch im Auftritt“).

Tailscale wird auf Knopfdruck aus der Zentrale eingerichtet (offizielles Installationsskript), die Anmeldung beim
eigenen Tailscale-Konto geht über einen Link/QR-Code. Jeder Besitzer eines Zynthian nutzt sein eigenes Konto.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time

MEIN = os.environ.get("ZS_MEIN", "/zynthian/zynthian-my-data")
DATEI = os.environ.get("ZS_FERN_DATEI", os.path.join(MEIN, "zynsimple", "fern.json"))
LOG = os.environ.get("ZS_FERN_LOG", os.path.join(MEIN, "zynsimple", "fern.log"))
EINRICHT_LOG = os.environ.get("ZS_FERN_EINRICHT_LOG", os.path.join(MEIN, "zynsimple", "fern-einrichten.log"))
AUFTRITT = os.environ.get("ZS_AUFTRITT", os.path.join(MEIN, "auftritt-modus"))
TS = os.environ.get("ZS_TAILSCALE", "tailscale")
PORT_AUSSEN = int(os.environ.get("ZS_FERN_PORT", "8092"))

ITERATIONEN = 240_000            # ~0,3 s auf dem Pi 5 je Prüfung – bremst Raten zusätzlich
SITZUNG_TAGE = 30
UNTAETIG_TAGE = 14
# Ohne Eingabe (Tippen, Klicken, Tasten – nicht das selbsttätige Nachladen der Seite) so lange angemeldet bleiben:
UNTAETIG_SEK = int(float(os.environ.get("ZS_FERN_UNTAETIG_MIN", "90")) * 60)
_eingabe = {}                    # Sitzungs-Schlüssel → Zeit der letzten Eingabe (im Speicher, Karte nur alle 5 min)
FRISCH_SEK = 15 * 60
SPERRE_JE_ADRESSE = (5, 15 * 60, 15 * 60)        # Fehlversuche, Zeitfenster, Sperrdauer
SPERRE_GESAMT = (20, 3600, 30 * 60)
COOKIE = "zs_fern"


class Fehler(Exception):
    pass


_lock = threading.RLock()
_fehl_ip = {}                    # Adresse → [Zeitpunkte]
_fehl_alle = []
_gesperrt_bis = {"alle": 0.0}


# ------------------------------------------------------------------ Datei
def _laden():
    try:
        with open(DATEI, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            d.setdefault("konten", {})
            d.setdefault("sitzungen", {})
            d.setdefault("einstellung", {})
            return d
    except (OSError, ValueError):
        pass
    return {"konten": {}, "sitzungen": {}, "einstellung": {}}


def _speichern(d):
    os.makedirs(os.path.dirname(DATEI), exist_ok=True)
    neu = DATEI + ".neu"
    fd = os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(neu, DATEI)
    try:
        os.chmod(DATEI, 0o600)
    except OSError:
        pass


def protokoll(text):
    try:
        alt = []
        if os.path.exists(LOG):
            with open(LOG, encoding="utf-8", errors="replace") as f:
                alt = f.read().splitlines()[-299:]
        alt.append(time.strftime("%Y-%m-%d %H:%M:%S ") + text)
        with open(LOG, "w", encoding="utf-8") as f:
            f.write("\n".join(alt) + "\n")
    except OSError:
        pass


def protokoll_lesen(n=40):
    try:
        with open(LOG, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()[-n:][::-1]
    except OSError:
        return []


# ------------------------------------------------------------------ Konten
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s.]{2,24}$")


def _hash(pw, salz, it=None):
    return base64.b64encode(hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salz, it or ITERATIONEN)).decode()


def konten():
    with _lock:
        return sorted(_laden()["konten"].keys())


def konto_anlegen(email, pw):
    email = (email or "").strip().lower()
    if not EMAIL.match(email):
        raise Fehler("Das sieht nicht wie eine E-Mail-Adresse aus")
    if len(pw or "") < 10:
        raise Fehler("Das Passwort braucht mindestens 10 Zeichen")
    if pw.lower() in (email, email.split("@")[0]) or len(set(pw)) < 5:
        raise Fehler("Das Passwort ist zu einfach")
    salz = secrets.token_bytes(16)
    with _lock:
        d = _laden()
        neu = email not in d["konten"]
        d["konten"][email] = {"salz": base64.b64encode(salz).decode(), "hash": _hash(pw, salz), "it": ITERATIONEN,
                              "seit": int(time.time())}
        if not neu:                                    # Passwort geändert: alle Sitzungen dieses Kontos beenden
            d["sitzungen"] = {k: v for k, v in d["sitzungen"].items() if v.get("email") != email}
        _speichern(d)
    protokoll(("Konto angelegt: " if neu else "Passwort geändert: ") + email + " (im Heimnetz)")
    return "✓ Konto angelegt" if neu else "✓ Passwort geändert – überall abgemeldet"


def konto_loeschen(email):
    email = (email or "").strip().lower()
    with _lock:
        d = _laden()
        if d["konten"].pop(email, None) is None:
            raise Fehler("Dieses Konto gibt es nicht")
        d["sitzungen"] = {k: v for k, v in d["sitzungen"].items() if v.get("email") != email}
        _speichern(d)
    protokoll("Konto gelöscht: " + email + " (im Heimnetz)")
    return "✓ Konto gelöscht"


def _passwort_stimmt(d, email, pw):
    k = d["konten"].get(email)
    if not k:
        _hash(pw or "", b"x" * 16)                     # gleiche Rechenzeit wie bei einem echten Konto
        return False
    try:
        salz = base64.b64decode(k["salz"])
    except Exception:
        return False
    return hmac.compare_digest(_hash(pw or "", salz, int(k.get("it") or ITERATIONEN)), k["hash"])


# ------------------------------------------------------------------ Bremsen gegen Raten
def _gesperrt(ip, jetzt=None):
    """Wartezeit in Sekunden oder 0"""
    jetzt = jetzt or time.time()
    if _gesperrt_bis["alle"] > jetzt:
        return int(_gesperrt_bis["alle"] - jetzt) + 1
    n, fenster, dauer = SPERRE_JE_ADRESSE
    liste = [t for t in _fehl_ip.get(ip, []) if jetzt - t < max(fenster, dauer)]
    _fehl_ip[ip] = liste
    if len(liste) >= n and jetzt - liste[-1] < dauer:
        return int(dauer - (jetzt - liste[-1])) + 1
    return 0


def _fehlversuch(ip, jetzt=None):
    jetzt = jetzt or time.time()
    _fehl_ip.setdefault(ip, []).append(jetzt)
    n, fenster, dauer = SPERRE_GESAMT
    _fehl_alle[:] = [t for t in _fehl_alle if jetzt - t < fenster] + [jetzt]
    if len(_fehl_alle) >= n:
        _gesperrt_bis["alle"] = jetzt + dauer
        _fehl_alle.clear()
        protokoll(f"ACHTUNG: {n} Fehlversuche in einer Stunde – Anmeldung {dauer // 60} min für alle gesperrt")


# ------------------------------------------------------------------ Sitzungen
def _schluessel(token):
    return hashlib.sha256((token or "").encode()).hexdigest()


def anmelden(email, pw, ip):
    """→ Token. Fehler mit verständlichem Text."""
    email = (email or "").strip().lower()
    with _lock:
        warte = _gesperrt(ip)
        if warte:
            protokoll(f"Anmeldung abgewiesen (gesperrt) · {ip} · {email[:80]}")
            raise Fehler(f"Zu viele Fehlversuche – bitte in {max(1, warte // 60)} Minuten nochmal")
        d = _laden()
        if not d["konten"]:
            raise Fehler("Der Fernzugriff hat noch kein Konto – im Heimnetz in der Zentrale unter „Fernzugriff“ anlegen")
        if not _passwort_stimmt(d, email, pw):
            _fehlversuch(ip)
            protokoll(f"Anmeldung FALSCH · {ip} · {email[:80]}")
            time.sleep(0.8)
            raise Fehler("E-Mail oder Passwort stimmt nicht")
        _fehl_ip.pop(ip, None)
        token = secrets.token_urlsafe(32)
        jetzt = int(time.time())
        # alte Sitzungen aufräumen
        d["sitzungen"] = {k: v for k, v in d["sitzungen"].items()
                          if jetzt - v.get("seit", 0) < SITZUNG_TAGE * 86400 and jetzt - v.get("zuletzt", 0) < UNTAETIG_TAGE * 86400}
        d["sitzungen"][_schluessel(token)] = {"email": email, "seit": jetzt, "zuletzt": jetzt, "frisch": jetzt, "ip": ip,
                                              "eingabe": jetzt}
        _eingabe[_schluessel(token)] = jetzt
        _speichern(d)
    protokoll(f"Anmeldung ok · {ip} · {email}")
    return token


def sitzung(token, eingabe=False):
    """→ {email, frisch: bool} oder None. eingabe=True: der Mensch hat gerade etwas getan (hält die Sitzung wach);
    selbsttätiges Nachladen der Seite zählt nicht – nach UNTAETIG_SEK ohne Eingabe muss man sich neu anmelden."""
    if not token:
        return None
    with _lock:
        d = _laden()
        k = _schluessel(token)
        s = d["sitzungen"].get(k)
        if not s:
            return None
        jetzt = int(time.time())
        zuletzt_eingabe = max(_eingabe.get(k, 0), s.get("eingabe", s.get("seit", 0)))
        if jetzt - s.get("seit", 0) > SITZUNG_TAGE * 86400 or jetzt - s.get("zuletzt", 0) > UNTAETIG_TAGE * 86400 \
                or jetzt - zuletzt_eingabe > UNTAETIG_SEK or s.get("email") not in d["konten"]:
            d["sitzungen"].pop(k, None)
            _eingabe.pop(k, None)
            _speichern(d)
            if jetzt - zuletzt_eingabe > UNTAETIG_SEK:
                protokoll(f"Abgemeldet nach {UNTAETIG_SEK // 60} min ohne Eingabe · {s.get('email', '')}")
            return None
        schreiben = jetzt - s.get("zuletzt", 0) > 3600           # nicht bei jedem Aufruf auf die Karte schreiben
        if eingabe:
            _eingabe[k] = jetzt
            if jetzt - s.get("eingabe", 0) > 300:
                s["eingabe"] = jetzt
                schreiben = True
        if schreiben:
            s["zuletzt"] = jetzt
            _speichern(d)
        return {"email": s["email"], "frisch": jetzt - s.get("frisch", 0) < FRISCH_SEK}


def bestaetigen(token, pw, ip):
    """Passwort nochmal eingeben → für 15 min sind Änderungen erlaubt"""
    with _lock:
        warte = _gesperrt(ip)
        if warte:
            raise Fehler(f"Zu viele Fehlversuche – bitte in {max(1, warte // 60)} Minuten nochmal")
        d = _laden()
        s = d["sitzungen"].get(_schluessel(token))
        if not s:
            raise Fehler("Abgemeldet – bitte neu anmelden")
        if not _passwort_stimmt(d, s["email"], pw):
            _fehlversuch(ip)
            protokoll(f"Bestätigung FALSCH · {ip} · {s['email']}")
            time.sleep(0.8)
            raise Fehler("Passwort stimmt nicht")
        s["frisch"] = s["zuletzt"] = s["eingabe"] = int(time.time())
        _eingabe[_schluessel(token)] = s["eingabe"]
        _speichern(d)
    return "✓ Bestätigt – 15 Minuten lang geht alles ohne neue Eingabe"


def abmelden(token):
    with _lock:
        d = _laden()
        if d["sitzungen"].pop(_schluessel(token), None) is not None:
            _speichern(d)


def alle_abmelden():
    with _lock:
        d = _laden()
        n = len(d["sitzungen"])
        d["sitzungen"] = {}
        _speichern(d)
    protokoll(f"Alle abgemeldet ({n} Sitzungen) – im Heimnetz")
    return f"✓ {n} Sitzung{'' if n == 1 else 'en'} beendet"


def sitzungen():
    with _lock:
        return sorted(({"email": v.get("email"), "seit": v.get("seit"), "zuletzt": v.get("zuletzt"), "ip": v.get("ip")}
                       for v in _laden()["sitzungen"].values()), key=lambda x: -(x["zuletzt"] or 0))


# ------------------------------------------------------------------ Einstellung
def einstellung():
    e = _laden()["einstellung"]
    return {"an": bool(e.get("an", True)), "auftritt": bool(e.get("auftritt", False))}


def einstellen(**kw):
    with _lock:
        d = _laden()
        for k in ("an", "auftritt"):
            if k in kw:
                d["einstellung"][k] = bool(kw[k])
        _speichern(d)
    _soll_anwenden_bald()
    return einstellung()


def soll_offen():
    """Soll der Fernzugriff gerade offen sein?"""
    e = einstellung()
    if not e["an"] or not konten():
        return False
    if os.path.exists(AUFTRITT) and not e["auftritt"]:
        return False
    return True


# ------------------------------------------------------------------ Tailscale
_ts = {"einrichten": False, "schritt": "", "fehler": "", "anmelde_url": "", "freischalt_url": "", "proz": None,
       "funnel_proz": None, "funnel_ausgabe": []}


def _lauf(befehl, zeit=10):
    try:
        r = subprocess.run(befehl, capture_output=True, text=True, timeout=zeit)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except FileNotFoundError:
        return 127, "fehlt"
    except subprocess.TimeoutExpired:
        return 124, "Zeit abgelaufen"
    except Exception as e:
        return 1, str(e)


def installiert():
    return shutil.which(TS) is not None


def _ts_json():
    c, t = _lauf([TS, "status", "--json"], 8)
    try:
        return json.loads(t[t.index("{"):]) if "{" in t else {}
    except ValueError:
        return {}


# Port für den Fernzugriff von außen. NICHT 443: dort will die Zynthian-Webconf (seit Zynthian 2610) selbst HTTPS
# anbieten – hielt Tailscale 443 belegt, stürzte sie alle 10–20 s mit „Address already in use“ ab (NRestarts 2913 am
# 04.12.) und jeder Neustart kostete Ton-Aussetzer. Funnel erlaubt 443, 8443 und 10000.
FUNNEL_PORT = int(os.environ.get("ZS_FUNNEL_PORT", "8443"))


def _funnel_ports(j=None):
    """Auf welchen Ports leitet Funnel gerade auf unseren Eingang? (tailscale funnel status --json) → Menge"""
    if j is None:
        c, t = _lauf([TS, "funnel", "status", "--json"], 8)
        if c != 0 or "{" not in t:
            return set()
        try:
            j = json.loads(t[t.index("{"):])
        except ValueError:
            return set()
    erlaubt = {k for k, v in (j.get("AllowFunnel") or {}).items() if v}
    ports = set()
    for k, v in (j.get("Web") or {}).items():
        roh = json.dumps(v)
        if k in erlaubt and (f"127.0.0.1:{PORT_AUSSEN}" in roh or f"localhost:{PORT_AUSSEN}" in roh):
            try:
                ports.add(int(k.rsplit(":", 1)[1]))
            except (IndexError, ValueError):
                pass
    return ports


def _funnel_an_dran():
    """Leitet Funnel gerade (auf dem richtigen Port) auf unseren Eingang?"""
    return FUNNEL_PORT in _funnel_ports()


def port_443_freigeben():
    """Alte Fassungen legten den Fernzugriff auf 443 – das gibt den Port für die Zynthian-Webconf frei.
    → True, wenn etwas umgestellt wurde (der Fernzugriff öffnet danach auf FUNNEL_PORT neu)."""
    if FUNNEL_PORT == 443 or not installiert() or 443 not in _funnel_ports():
        return False
    _lauf([TS, "funnel", "--https=443", "off"], 15)
    protokoll(f"Fernzugriff zieht von Port 443 auf {FUNNEL_PORT} um (443 braucht die Zynthian-Einstellungsseite)")
    _lauf(["systemctl", "reset-failed", "zynthian-webconf.service"], 10)
    _lauf(["systemctl", "start", "--no-block", "zynthian-webconf.service"], 10)
    return True


def stand():
    """Alles für die Seite „Fernzugriff“"""
    d = {"installiert": installiert(), "einstellung": einstellung(), "konten": konten(), "sitzungen": sitzungen(),
         "protokoll": protokoll_lesen(), "auftritt": os.path.exists(AUFTRITT), "einrichten": _ts["einrichten"],
         "schritt": _ts["schritt"], "fehler": _ts["fehler"], "freischalt_url": _ts["freischalt_url"],
         "anmelde_url": "", "zustand": "fehlt", "adresse": "", "offen": False, "soll_offen": soll_offen(),
         "ausgabe": list(_ausgabe[-12:]) if _ts["fehler"] else [],
         "funnel_ausgabe": list(_ts["funnel_ausgabe"][-6:]), "funnel_wartet": _funnel_lauf_aktiv()}
    if d["installiert"]:
        j = _ts_json()
        zustand = j.get("BackendState", "") or "aus"
        d["zustand"] = zustand                                       # NeedsLogin, Running, Stopped, Starting …
        d["anmelde_url"] = j.get("AuthURL", "") or _ts["anmelde_url"]
        name = ((j.get("Self") or {}).get("DNSName") or "").rstrip(".")
        if name:
            d["adresse"] = "https://" + name + ("" if FUNNEL_PORT == 443 else f":{FUNNEL_PORT}")
        if zustand == "Running":
            d["offen"] = _funnel_an_dran()
            _ts["anmelde_url"] = ""
            if d["offen"]:
                d["freischalt_url"] = _ts["freischalt_url"] = ""
                d["funnel_ausgabe"] = []
    return d


def _einricht_log(text):
    _ts["schritt"] = text
    try:
        with open(EINRICHT_LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%F %T ") + text + "\n")
    except OSError:
        pass


def einrichten():
    """Im Hintergrund: Tailscale installieren (falls nötig), starten, Anmelde-Link holen."""
    if os.path.exists(AUFTRITT):
        raise Fehler("Auftritts-Modus ist an – erst ausschalten")
    with _lock:
        if _ts["einrichten"]:
            return "Läuft schon"
        _ts.update(einrichten=True, fehler="", schritt="Wird vorbereitet …")
        _ausgabe.clear()
    threading.Thread(target=_einrichten_lauf, daemon=True, name="fern-einrichten").start()
    return "Tailscale wird eingerichtet – das dauert 1–3 Minuten"


SPERRE = "Could not get lock"
INSTALL_BEFEHL = ["bash", "-c", "curl -fsSL --retry 3 https://tailscale.com/install.sh | sh"]


def _installieren(versuche=40, pause=15, schlaf=time.sleep):
    """Offizielles Skript von tailscale.com. Installiert gerade etwas anderes Pakete (Update, Stem-Werkzeug, Mixxx-Paket),
    ist die Paketverwaltung gesperrt – dann warten (apt selbst bis 10 min, danach bis zu 10 min neu versuchen) statt
    mit „Installation gescheitert“ aufzugeben."""
    apt = os.path.join(os.path.dirname(EINRICHT_LOG) or "/tmp", "fern-apt.conf")
    try:
        with open(apt, "w", encoding="utf-8") as f:
            f.write('DPkg::Lock::Timeout "600";\n')
    except OSError:
        apt = ""
    umg = dict(os.environ, **({"APT_CONFIG": apt} if apt else {}))
    for nr in range(versuche):
        _einricht_log("Tailscale wird geladen und installiert (offizielles Skript von tailscale.com) …" if nr == 0 else
                      f"Paketverwaltung war belegt – neuer Versuch ({nr + 1}) …")
        try:
            r = subprocess.run(INSTALL_BEFEHL,
                               capture_output=True, text=True, timeout=1500, env=umg)
            c, t = r.returncode, (r.stdout or "") + (r.stderr or "")
        except subprocess.TimeoutExpired:
            c, t = 124, "Zeit abgelaufen"
        except OSError as e:
            c, t = 1, str(e)
        with open(EINRICHT_LOG, "a", encoding="utf-8") as f:
            f.write(t[-4000:] + "\n")
        if c == 0 and installiert():
            return
        _ausgabe[:] = [z for z in t.splitlines() if z.strip()][-12:]
        if SPERRE in t:
            _einricht_log("Warte, bis ein anderes Programm mit dem Installieren fertig ist (Update o. ä.) …")
            schlaf(pause)
            continue
        if "curl" in t and ("Could not resolve" in t or "Failed to connect" in t):
            raise Fehler("Kein Internet – tailscale.com nicht erreichbar")
        raise Fehler("Installation gescheitert – die letzten Zeilen stehen unten")
    raise Fehler("Die Paketverwaltung blieb über 20 Minuten belegt – später „Tailscale einrichten“ nochmal tippen")


def _einrichten_lauf():
    try:
        if not installiert():
            _installieren()
        _einricht_log("Tailscale-Dienst wird gestartet …")
        _lauf(["systemctl", "enable", "--now", "tailscaled"], 60)
        for _ in range(20):
            if _ts_json():
                break
            time.sleep(1)
        j = _ts_json()
        if j.get("BackendState") != "Running":
            _einricht_log("Anmelde-Link wird geholt …")
            _anmelde_link_holen()
        else:
            _einricht_log("Fertig – Tailscale ist schon verbunden")
        _soll_anwenden_bald()
    except Fehler as e:
        _ts["fehler"] = str(e)
        _einricht_log("FEHLER " + str(e))
    except Exception as e:
        _ts["fehler"] = f"{type(e).__name__}: {e}"
        _einricht_log("FEHLER " + _ts["fehler"])
    finally:
        _ts["einrichten"] = False


LINK = re.compile(r"https://login\.tailscale\.com/[A-Za-z0-9/_?=&.-]+")
_ausgabe = []                                                     # letzte Zeilen von „tailscale up“ (für die Seite)


def _anmelde_link_holen(warte=90):
    """„tailscale up“ starten und den Anmelde-Link finden – aus seiner Ausgabe (dort steht er zuerst) oder aus
    „tailscale status --json“ (AuthURL). Die Ausgabe wird laufend gelesen, sonst bliebe der Prozess an einer vollen
    Leitung hängen. Der Prozess selbst wartet bis zu 10 min auf die Anmeldung und endet dann von allein."""
    alt = _ts.get("proz")
    if alt is not None and alt.poll() is None:
        try:
            alt.terminate()
        except OSError:
            pass
    del _ausgabe[:]
    # --accept-dns=false: der Zynthian behält seine Namensauflösung; --hostname: Adresse zynthian.<tailnet>.ts.net
    # --reset: frühere, halb fertige Einstellungen stören nicht („changing settings requires mentioning all …“)
    proz = subprocess.Popen([TS, "up", "--reset", "--hostname=zynthian", "--accept-dns=false", "--timeout=600s"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    _ts["proz"] = proz

    def lesen():
        for zeile in proz.stdout:
            zeile = zeile.rstrip()
            if not zeile:
                continue
            _ausgabe.append(zeile)
            del _ausgabe[:-30]
            try:
                with open(EINRICHT_LOG, "a", encoding="utf-8") as f:
                    f.write(time.strftime("%F %T ") + "tailscale: " + zeile + "\n")
            except OSError:
                pass
            m = LINK.search(zeile)
            if m and "/f/funnel" not in m.group(0):
                _ts["anmelde_url"] = m.group(0).rstrip(".")
    threading.Thread(target=lesen, daemon=True, name="fern-up-lesen").start()
    ende = time.time() + warte
    while time.time() < ende:
        if _ts["anmelde_url"]:
            break
        j = _ts_json()
        if j.get("AuthURL"):
            _ts["anmelde_url"] = j["AuthURL"]
            break
        if j.get("BackendState") == "Running":
            _einricht_log("Fertig – Tailscale ist verbunden")
            return
        if proz.poll() is not None:
            time.sleep(0.5)                                           # letzte Zeilen noch lesen lassen
            if not _ts["anmelde_url"]:
                raise Fehler("„tailscale up“ hat sich beendet, ohne Anmelde-Link – Ausgabe siehe unten")
            break
        time.sleep(1)
    if not _ts["anmelde_url"]:
        raise Fehler(f"Nach {warte} s noch kein Anmelde-Link von Tailscale (Internet?) – „Neu verbinden“ versucht es nochmal")
    _einricht_log("Fertig – jetzt beim eigenen Tailscale-Konto anmelden (Link/QR-Code)")


FUNNEL_ERSTE_WARTE = 20       # so lange wartet „Jetzt öffnen“ selbst auf Tailscale
FREISCHALT_WARTEN = 900        # so lange wartet „tailscale funnel“ im Hintergrund auf das Freischalten im Browser


def _funnel_lauf_aktiv():
    p = _ts.get("funnel_proz")
    return p is not None and p.poll() is None


def funnel_an():
    """Funnel auf unseren Eingang legen. Ist Funnel im Tailnet noch nicht erlaubt, gibt Tailscale einen Link zum
    Freischalten aus (einmalig) – der steht dann in der Zentrale. Bis zu 15 Minuten wartet der Befehl im Hintergrund
    weiter: wer den Link im Browser bestätigt, hat den Fernzugriff danach von selbst offen (vorher wurde nach 20 s
    abgebrochen, und „Jetzt öffnen“ fing jedes Mal von vorn an). Was Tailscale dazu sagt, steht in der Zentrale."""
    if _funnel_lauf_aktiv():                       # wartet schon auf das Freischalten – nicht noch einen starten
        return _funnel_an_dran()

    def starten(extra):
        proz = subprocess.Popen([TS, "funnel", "--bg"] + extra + [f"--https={FUNNEL_PORT}", f"http://127.0.0.1:{PORT_AUSSEN}"],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        zeilen = []

        def lesen():
            for zeile in proz.stdout:
                if zeile.strip():
                    zeilen.append(zeile.rstrip())
                    del zeilen[:-20]
                    m_ = re.search(r"https://login\.tailscale\.com/\S+", zeile)
                    if m_:
                        _ts["freischalt_url"] = m_.group(0).rstrip(".")
        leser = threading.Thread(target=lesen, daemon=True, name="funnel-lesen")
        leser.start()
        try:
            proz.wait(timeout=FUNNEL_ERSTE_WARTE)
        except subprocess.TimeoutExpired:
            pass
        leser.join(timeout=1)
        return proz, zeilen
    _ts["freischalt_url"] = ""
    proz, zeilen = starten(["--yes"])
    if any("flag provided but not defined" in z for z in zeilen):     # ältere Tailscale-Fassung ohne --yes
        proz, zeilen = starten([])
    _ts["funnel_proz"] = proz
    _ts["funnel_ausgabe"] = zeilen
    if proz.poll() is None:                        # wartet auf das Freischalten → im Hintergrund weiter warten
        protokoll("Fernzugriff wartet aufs Freischalten im Browser (Link in der Zentrale) – " + (zeilen[-1] if zeilen else ""))

        def warten():
            try:
                proz.wait(timeout=FREISCHALT_WARTEN)
            except subprocess.TimeoutExpired:
                proz.kill()
                protokoll("Freischalten kam nicht innerhalb von 15 Minuten – „Jetzt öffnen“ versucht es nochmal")
                return
            time.sleep(2)
            if _funnel_an_dran():
                _ts["freischalt_url"] = ""
                protokoll("Fernzugriff geöffnet (nach dem Freischalten)")
            else:
                protokoll("Fernzugriff ließ sich nicht öffnen – Tailscale: " + " · ".join(zeilen[-3:])[-300:])
        threading.Thread(target=warten, daemon=True, name="funnel-warten").start()
        return False
    ok = _funnel_an_dran()
    if ok:
        _ts["freischalt_url"] = ""
    protokoll("Fernzugriff geöffnet" if ok else "Fernzugriff ließ sich nicht öffnen – Tailscale: " + " · ".join(zeilen[-3:])[-300:])
    return ok


def funnel_aus():
    if _funnel_lauf_aktiv():                       # wartete noch aufs Freischalten
        _ts["funnel_proz"].kill()
    c, t = _lauf([TS, "funnel", f"--https={FUNNEL_PORT}", "off"], 15)
    if c != 0:
        _lauf([TS, "funnel", "reset"], 15)
    protokoll("Fernzugriff geschlossen")


def geraet_abmelden():
    if installiert():
        funnel_aus()
        _lauf([TS, "logout"], 30)
    protokoll("Zynthian vom Tailscale-Konto abgemeldet")
    return "✓ Vom Tailscale-Konto abgemeldet"


_wache = {"bald": threading.Event()}


def _soll_anwenden_bald():
    _wache["bald"].set()


def soll_anwenden():
    """Funnel an oder aus, je nach Einstellung, Konten und Auftritts-Modus. Rückgabe: was getan wurde."""
    if not installiert():
        return ""
    if _ts_json().get("BackendState") != "Running":
        return ""
    port_443_freigeben()
    offen = _funnel_an_dran()
    soll = soll_offen()
    if soll and not offen:
        return "an" if funnel_an() else "an-fehler"
    if offen and not soll:
        funnel_aus()
        return "aus"
    return ""


def wache_starten(takt=60):
    """Für die Zentrale: einmal je Minute (oder sofort nach einer Änderung) den Soll-Zustand herstellen.
    Kostet fast nichts: zwei kurze tailscale-Abfragen. Ohne Tailscale tut sie gar nichts."""
    def lauf():
        time.sleep(20)
        while True:
            try:
                soll_anwenden()
            except Exception as e:
                print("Fernzugriff:", e, flush=True)
            _wache["bald"].wait(takt)
            _wache["bald"].clear()
    t = threading.Thread(target=lauf, daemon=True, name="fern-wache")
    t.start()
    return t
