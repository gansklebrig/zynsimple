#!/usr/bin/env python3
"""zyngemeinsam.netz – WLAN (und LAN über netz_lan) verwalten, für ALLE Apps (seit API 2; vorher dj/wlan.py in ZynSimple,
Kopien netz.py in Tekk-Maschine und Bard Hero). dj/wlan.py und dj/lan.py leiten nur noch hierher weiter.

Für eine App (pygame/Tk/HTML zeichnen nur, alles andere passiert hier im Hintergrund-Faden):
    from zyngemeinsam import netz
    v = netz.Verwalter(protokoll=log)       # einer je App
    v.auffrischen()                         # Stand holen (höchstens alle 15 s wirksam) – v.stand, v.kurz(), v.ip()
    v.suchen()                              # Netze in der Nähe → v.naehe   · v.verbinden(ssid, passwort, sicherheit)
    v.nr                                    # zählt jede Änderung → neu zeichnen
    v.fuer_handy()                          # alles für eine Fernbedienungs-Seite (JSON)
    netz.Passwort(ssid)                     # Zeichenwahl ohne Tastatur
Für die Tekk-/Bard-Hero-Fassung gleichwertig: auffrischen(hoechstens_alle=…), suchen(neu=…), verbunden(), fuer_handy().
Das Sichern der Profile über Neustarts (ZynSimple dj/wlan_speicher.py) hängt sich über SPEICHER ein – ohne geht alles,
nur „gesichert“ bleibt 0.

Herkunft (ZynSimple – WLAN verwalten, für die Zynthian-Zentrale):

Der Zynthian merkt sich Netze über den NetworkManager (nmcli) – dasselbe Werkzeug nutzt die Zynthian-Verwaltungsseite.
Hier: gespeicherte Netze zeigen, Netze in der Nähe suchen, ein Netz (auch den Handy-Hotspot) vorab eintragen, die
Reihenfolge festlegen, wechseln, löschen – und „hartnäckig verbinden“: der Zynthian gibt nach ein paar Fehlversuchen
nicht mehr auf, sondern versucht es immer wieder.

Sicherheit: Das Netz, über das der Zynthian gerade verbunden ist, lässt sich nicht löschen (sonst sperrt man sich
aus). Wechseln geschieht mit 2 s Verzögerung, damit die Zentrale die Antwort noch zeigen kann.

Am Gerät (Mischpult: Einstellungen → System → 📶 WLAN, DJ-Pult: ☰ → SYSTEM → 📶 WLAN) nutzen beide Oberflächen
dieselbe Logik von hier – sie zeichnen nur:
  Verwalter       hält den letzten Stand (Netz, Signal, IP, Netze in der Nähe) und erledigt ALLE nmcli-Arbeit in
                  EINEM Hintergrund-Faden mit Zeitgrenzen – die Oberfläche liest nur und wartet nie.
  neu_verbinden   mit einem Netz verbinden (gespeichert, offen oder mit neuem Passwort); klappt es nicht, geht es
                  zurück aufs vorige Netz, ein eben angelegtes Profil wird wieder entfernt.
  Passwort        Zeichenwahl ohne Tastatur (Regler 1 Zeichen, Regler 2 Zeichensatz, anhängen, löschen).
Passwörter landen nie im Protokoll und nie in einer Meldung (Fehlertexte werden davon gereinigt).
Für Tests: ZS_NMCLI (nmcli-Attrappe), ZS_WLAN_ZEIT (Sekunden fürs Verbinden), ZS_WLAN_PUFFER."""
import os
import re
import shutil
import socket
import subprocess
import threading
import time

try:
    from . import netz_lan as lan
except ImportError:                 # als einzelne Datei geladen (ZynSimple-Weiterleitung ohne installierte Bibliothek)
    import lan

SPEICHER = None                     # Modul mit stand() / vergessen(uuid, ssid) – ZynSimple setzt dj/wlan_speicher ein


def _speicher():
    global SPEICHER
    if SPEICHER is None:
        try:
            import wlan_speicher as _ws
            SPEICHER = _ws
        except ImportError:
            SPEICHER = False
    return SPEICHER or None

NMCLI = os.environ.get("ZG_NMCLI") or os.environ.get("ZS_NMCLI", "nmcli")
# Regel (Dezember 2026): Solange eine Verbindung besteht (WLAN oder LAN), sucht und verbindet ZynSimple NIE von selbst –
# kein „dev wifi list“, kein Rescan, kein „con up“ im Hintergrund. Nur von Hand (↻ Suchen, Netz antippen) oder wenn
# keine Verbindung da ist. Den Stand liefern „nmcli -t … dev status“, „con show“, /proc/net/wireless und /sys.
PROC_WIRELESS = os.environ.get("ZS_PROC_WIRELESS", "/proc/net/wireless")
PRIO_MAX = 90
ZEIT = int(float(os.environ.get("ZS_WLAN_ZEIT", "40")))          # so lange darf das Verbinden dauern (Sekunden)
PUFFER = float(os.environ.get("ZS_WLAN_PUFFER", "8"))            # dazu: Luft, bis nmcli selbst abgebrochen wird
RUECKFALL_ZEIT = 30                                               # so lange darf der Weg zurück aufs alte Netz dauern
GRUENDE = {"passwort": "Passwort falsch", "weg": "Netz nicht erreichbar", "zeit": "keine Antwort (Zeit überschritten)",
           "fehlt": "WLAN-Verwaltung (nmcli) fehlt auf diesem Gerät", "kurz": "Passwort braucht 8 bis 63 Zeichen",
           "firma": "Firmen-Netz mit Anmeldung (802.1X) – geht hier nicht", "wep": "altes WEP-Netz – wird nicht unterstützt",
           "sonst": "Verbinden ging nicht"}


class Fehler(ValueError):
    pass


def _nm(*args, zeit=20):
    """nmcli aufrufen → (Rückgabewert, Ausgabe). Kein nmcli → (127, …)."""
    try:
        r = subprocess.run([NMCLI] + [str(a) for a in args], capture_output=True, text=True, timeout=zeit,
                           env=dict(os.environ, LC_ALL="C", LANG="C"), stdin=subprocess.DEVNULL)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except FileNotFoundError:
        return 127, "nmcli fehlt"
    except subprocess.TimeoutExpired:
        return 124, "keine Antwort vom NetworkManager"
    except OSError as e:
        return 126, str(e)


def _felder(zeile):
    """Eine Zeile aus „nmcli -t“ zerlegen (Trenner „:“, im Text als „\\:“ geschützt)."""
    erg, akt, i = [], "", 0
    while i < len(zeile):
        c = zeile[i]
        if c == "\\" and i + 1 < len(zeile):
            akt += zeile[i + 1]
            i += 2
            continue
        if c == ":":
            erg.append(akt)
            akt = ""
        else:
            akt += c
        i += 1
    erg.append(akt)
    return erg


def da():
    return bool(shutil.which(NMCLI)) or os.path.isfile(NMCLI)


def gespeichert():
    """Alle gespeicherten WLAN-Netze, das bevorzugte zuerst."""
    rc, aus = _nm("-t", "-f", "NAME,UUID,TYPE,AUTOCONNECT,AUTOCONNECT-PRIORITY,ACTIVE", "con", "show")
    if rc != 0:
        raise Fehler(aus.strip() or "nmcli antwortet nicht")
    netze = []
    for z in aus.splitlines():
        f = _felder(z)
        if len(f) < 6 or f[2] != "802-11-wireless":
            continue
        n = {"name": f[0], "uuid": f[1], "auto": f[3] == "yes", "prio": int(f[4] or 0) if f[4].lstrip("-").isdigit() else 0,
             "aktiv": f[5] == "yes", "ssid": f[0], "hartnaeckig": False, "art": "netz"}
        rc2, aus2 = _nm("-g", "802-11-wireless.ssid,802-11-wireless.mode,connection.autoconnect-retries", "con", "show", f[1])
        if rc2 == 0:
            w = aus2.splitlines() + ["", "", ""]
            n["ssid"] = w[0].replace("\\:", ":") or f[0]
            if w[1].strip() == "ap":
                n["art"] = "eigener-hotspot"            # der Zynthian spannt selbst ein Netz auf
            n["hartnaeckig"] = w[2].strip() == "0"
        netze.append(n)
    netze.sort(key=lambda n: (-n["aktiv"], -n["prio"], n["name"].lower()))
    return netze


def sicherheit_art(sicherheit):
    """SECURITY-Feld von nmcli → offen · wpa · wpa3 · firma · wep"""
    s = (sicherheit or "").strip().upper()
    if s in ("", "--"):
        return "offen"
    if "802.1X" in s or "EAP" in s:
        return "firma"
    if "WPA3" in s and "WPA2" not in s and "WPA1" not in s:
        return "wpa3"
    if "WPA" in s or "SAE" in s or "PSK" in s:
        return "wpa"
    if "WEP" in s:
        return "wep"
    return "wpa"


def in_der_naehe(rescan="auto"):
    """Netze, die der Zynthian gerade sieht (stärkstes zuerst, jeder Name einmal). rescan: auto · yes · no"""
    rc, aus = _nm("-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "dev", "wifi", "list", "--rescan", rescan, zeit=30)
    if rc != 0:
        raise Fehler(aus.strip()[-200:] or "Suche fehlgeschlagen")
    beste = {}
    for z in aus.splitlines():
        f = _felder(z)
        if len(f) < 4 or not f[1]:
            continue                                     # versteckte Netze (ohne Namen) zeigen wir nicht
        e = {"ssid": f[1], "staerke": int(f[2]) if f[2].isdigit() else 0, "sicherheit": f[3].strip(),
             "art": sicherheit_art(f[3]), "verbunden": f[0].strip() == "*"}
        e["offen"] = e["art"] == "offen"
        alt = beste.get(f[1])
        if alt is None or e["verbunden"] or (e["staerke"] > alt["staerke"] and not alt["verbunden"]):
            beste[f[1]] = e
    return sorted(beste.values(), key=lambda e: -e["staerke"])


def _lan_dazu(d):
    """LAN-Stand (Kabel, IP, Geschwindigkeit) und das Ergebnis der letzten LAN-Einrichtung (dj/lan.py) anhängen."""
    try:
        d["lan"] = lan.stand()
        d["lan"]["text"] = lan.text(d["lan"])
        d["lan_einrichtung"] = lan.letzte_einrichtung()
    except Exception as e:
        d["lan"] = {"da": False, "text": f"unbekannt ({e})"}
    return d


def stand(suchen=False):
    if not da():
        return _lan_dazu({"da": False, "netze": [], "naehe": [], "grund": "Der NetworkManager (nmcli) fehlt auf diesem Gerät"})
    d = {"da": True, "naehe": []}
    _lan_dazu(d)
    try:
        d["netze"] = gespeichert()
    except Fehler as e:
        return _lan_dazu({"da": False, "netze": [], "naehe": [], "grund": str(e)})
    rc, aus = _nm("-t", "radio", "wifi")
    d["funk"] = aus.strip() != "disabled"
    if suchen:
        try:
            d["naehe"] = in_der_naehe()
        except Fehler as e:
            d["suche_fehler"] = str(e)
    try:
        d["gesichert"] = _speicher().stand()["anzahl"] if _speicher() else 0
    except OSError:
        d["gesichert"] = 0
    bekannt = {n["ssid"] for n in d["netze"]}
    for e in d["naehe"]:
        e["bekannt"] = e["ssid"] in bekannt
    return d


def _finden(uuid):
    for n in gespeichert():
        if n["uuid"] == uuid:
            return n
    raise Fehler("Dieses Netz gibt es nicht (mehr)")


def eintragen(ssid, passwort=""):
    """Netz vorab speichern (es muss gerade nicht in Reichweite sein). Gibt es den Namen schon, wird nur das
    Passwort ersetzt. Die bestehende Verbindung bleibt, wie sie ist."""
    ssid = str(ssid or "").strip()
    passwort = str(passwort or "")
    if not ssid or len(ssid.encode()) > 32:
        raise Fehler("Der Netzname muss 1 bis 32 Zeichen haben")
    if passwort and not 8 <= len(passwort) <= 63:
        raise Fehler("Das Passwort muss 8 bis 63 Zeichen haben (leer lassen für ein offenes Netz)")
    netze = gespeichert()
    vorhanden = next((n for n in netze if n["ssid"] == ssid and n["art"] == "netz"), None)
    schutz = ["wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", passwort] if passwort else []
    if vorhanden:
        if not passwort:
            raise Fehler("Dieses Netz ist schon gespeichert")
        rc, aus = _nm("con", "modify", vorhanden["uuid"], *schutz)
        if rc != 0:
            raise Fehler("Passwort ließ sich nicht ändern: " + aus.strip()[-200:])
        return f"✓ Passwort für „{ssid}“ ersetzt"
    prio = min(PRIO_MAX, max([n["prio"] for n in netze if n["art"] == "netz"] + [0]) + 1)
    rc, aus = _nm("con", "add", "type", "wifi", "ifname", "*", "con-name", ssid, "ssid", ssid, *schutz,
                  "connection.autoconnect", "yes", "connection.autoconnect-priority", str(prio),
                  "connection.autoconnect-retries", "0")
    if rc != 0:
        raise Fehler("Netz ließ sich nicht eintragen: " + aus.strip()[-200:])
    return f"✓ „{ssid}“ gespeichert – der Zynthian verbindet sich von selbst, sobald es in Reichweite ist"


def bevorzugen(uuid):
    """Dieses Netz gewinnt, wenn mehrere bekannte in Reichweite sind."""
    n = _finden(uuid)
    netze = [x for x in gespeichert() if x["art"] == "netz"]
    hoch = max([x["prio"] for x in netze if x["uuid"] != uuid] + [0])
    if hoch >= PRIO_MAX:                              # Platz schaffen: alle anderen der Reihe nach neu nummerieren
        for i, x in enumerate(sorted((x for x in netze if x["uuid"] != uuid), key=lambda x: x["prio"]), 1):
            _nm("con", "modify", x["uuid"], "connection.autoconnect-priority", str(i))
        hoch = len(netze) - 1
    rc, aus = _nm("con", "modify", uuid, "connection.autoconnect", "yes", "connection.autoconnect-priority", str(hoch + 1))
    if rc != 0:
        raise Fehler(aus.strip()[-200:])
    return f"✓ „{n['name']}“ wird bevorzugt"


def hartnaeckig():
    """Alle gespeicherten Netze: von selbst verbinden und nach Fehlversuchen nie aufgeben."""
    n = 0
    for x in gespeichert():
        if x["art"] != "netz":
            continue
        rc, _ = _nm("con", "modify", x["uuid"], "connection.autoconnect", "yes", "connection.autoconnect-retries", "0")
        n += rc == 0
    return f"✓ {n} Netz(e): der Zynthian versucht es jetzt immer wieder, statt aufzugeben"


def loeschen(uuid):
    n = _finden(uuid)
    if n["aktiv"]:
        raise Fehler("Über dieses Netz ist der Zynthian gerade verbunden – erst mit einem anderen verbinden, dann löschen")
    rc, aus = _nm("con", "delete", uuid)
    if rc != 0:
        raise Fehler(aus.strip()[-200:])
    try:
        if _speicher():
            _speicher().vergessen(uuid, n["ssid"])       # bewusst gelöscht → kommt nach dem Neustart nicht zurück
    except OSError:
        pass
    return f"„{n['name']}“ gelöscht"


def verbinden(uuid, start=None):
    """Zu diesem Netz wechseln – verzögert und losgelöst, damit die Antwort noch ankommt."""
    n = _finden(uuid)
    if n["aktiv"]:
        return f"Mit „{n['name']}“ ist der Zynthian schon verbunden"
    befehl = ["sh", "-c", 'sleep 2; exec "$0" con up "$1"', NMCLI, uuid]
    (start or (lambda b: subprocess.Popen(b, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)))(befehl)
    return (f"Wechsle zu „{n['name']}“ … Die Zentrale ist danach nur noch aus diesem Netz erreichbar, "
            "eventuell unter einer neuen Adresse (steht am Zynthian im Menü)")


# ---------------------------------------------------------------------------------------------------------
# Am Gerät: Stand, neu verbinden mit Rückfall, Verwalter (Hintergrund-Faden), Passwort-Zeichenwahl
# ---------------------------------------------------------------------------------------------------------
def ip_schnell():
    """Die eigene IP-Adresse ohne nmcli und ohne etwas zu senden (UDP-„Verbindung“ wählt nur die Route)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.settimeout(0.2)
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
        finally:
            s.close()
        return "" if ip.startswith("127.") or ip == "0.0.0.0" else ip
    except OSError:
        return ""


def _ip_von(geraet):
    rc, aus = _nm("-g", "IP4.ADDRESS", "dev", "show", geraet)
    if rc != 0:
        return ""
    for teil in aus.replace("|", "\n").split():
        teil = teil.strip()
        if re.match(r"^\d+\.\d+\.\d+\.\d+(/\d+)?$", teil):
            return teil.split("/")[0]
    return ""


def geraete():
    """WLAN- und Kabel-Anschlüsse: [{geraet, art (wifi/ethernet), verbunden, profil}]"""
    rc, aus = _nm("-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "dev", "status")
    if rc != 0:
        raise Fehler(aus.strip()[-200:] or "nmcli antwortet nicht")
    erg = []
    for z in aus.splitlines():
        f = _felder(z)
        if len(f) < 4 or f[1] not in ("wifi", "ethernet"):
            continue
        st = f[2].strip()
        erg.append({"geraet": f[0], "art": f[1], "verbunden": st == "connected" or st.startswith("connected "), "profil": f[3]})
    return erg


def wlan_geraet():
    try:
        return next((g["geraet"] for g in geraete() if g["art"] == "wifi"), "")
    except Fehler:
        return ""


def _lan_stand():
    try:
        return lan.stand()
    except Exception:
        return {"da": False, "kabel": False, "ip": "", "mbit": 0, "verbunden": False}


def verbindung():
    """Wie ist der Zynthian gerade verbunden? → {da, wlan: {ssid, signal, ip, hotspot} | None, kabel, lan, ip}
    ip = die Adresse fürs Handy/den PC: LAN zuerst, sonst WLAN. Mehrere nmcli-Aufrufe – nur aus einem Hintergrund-Faden."""
    ls = _lan_stand()
    if not da():
        return {"da": False, "wlan": None, "kabel": None, "lan": ls, "ip": ls.get("ip") or ip_schnell(), "grund": GRUENDE["fehlt"]}
    try:
        gs = geraete()
    except Fehler as e:
        return {"da": False, "wlan": None, "kabel": None, "lan": ls, "ip": ls.get("ip") or ip_schnell(), "grund": str(e)}
    d = {"da": True, "wlan": None, "kabel": None, "lan": ls, "ip": ""}
    for g in gs:
        if not g["verbunden"]:
            continue
        ip = _ip_von(g["geraet"])
        if g["art"] == "ethernet" and d["kabel"] is None:
            d["kabel"] = {"ip": ip, "geraet": g["geraet"]}
        elif g["art"] == "wifi" and d["wlan"] is None:
            d["wlan"] = {"ssid": g["profil"], "signal": 0, "ip": ip, "geraet": g["geraet"], "hotspot": False}
    if d["wlan"]:
        try:
            for n in gespeichert():
                if n["aktiv"]:
                    d["wlan"]["ssid"] = n["ssid"]
                    d["wlan"]["hotspot"] = n["art"] == "eigener-hotspot"
                    break
        except Fehler:
            pass
        d["wlan"]["signal"] = signal(d["wlan"]["geraet"])     # aus /proc – nie „dev wifi list“ (Regel oben)
    d["ip"] = (d["kabel"] or {}).get("ip") or ls.get("ip") or (d["wlan"] or {}).get("ip") or ip_schnell()
    return d


def signal(geraet="", pfad=None):
    """WLAN-Signal in % aus /proc/net/wireless (Link-Qualität von 70) – ohne nmcli, ohne Suche. 0 = unbekannt."""
    try:
        with open(pfad or PROC_WIRELESS, encoding="utf-8") as f:
            zeilen = f.read().splitlines()[2:]
    except OSError:
        return 0
    for z in zeilen:
        teile = z.split()
        if len(teile) >= 3 and (not geraet or teile[0].rstrip(":") == geraet):
            try:
                return max(0, min(100, int(round(float(teile[2].rstrip(".")) * 100 / 70))))
            except ValueError:
                return 0
    return 0


def verbunden(st):
    """Besteht gerade eine Verbindung (WLAN oder LAN)? st = verbindung()"""
    st = st or {}
    return bool(st.get("wlan") or st.get("kabel") or (st.get("lan") or {}).get("verbunden"))


def _wlan_ip(v):
    """Für Meldungen nach dem WLAN-Verbinden: die WLAN-Adresse (nicht die bevorzugte LAN-Adresse)."""
    return (v.get("wlan") or {}).get("ip") or v.get("ip", "")


def kurz_text(st, arbeit="", ziel=""):
    """Eine Zeile für das Menü: Netz · Signal · IP."""
    if arbeit == "verbindet":
        return f"verbindet mit „{ziel}“ …"
    if not st or st.get("da") is None:
        return "schaut …"
    ls = st.get("lan") or {}
    lan_ip = (st.get("kabel") or {}).get("ip") or ls.get("ip") or ""
    lan_teil = f"🔌 LAN {lan_ip}" if lan_ip else ("🔌 LAN wartet auf Adresse" if ls.get("kabel") else "")
    if st.get("da") is False:
        return lan_teil or "nicht verfügbar"
    w = st.get("wlan")
    if w:
        if w.get("hotspot"):
            t = f"eigener Hotspot „{w['ssid']}“ · {w.get('ip') or '–'}"
        else:
            t = f"{w['ssid']} · {w.get('signal', 0)} % · {w.get('ip') or 'noch ohne IP'}"
        return f"{lan_teil} · 📶 {t}" if lan_teil else t
    if lan_teil:
        return lan_teil
    if st.get("kabel"):
        return "Kabel · noch ohne IP"
    return "nicht verbunden"


def _bevorzugen_still(uuid):
    """Nach erfolgreichem Verbinden: von selbst verbinden, höchste Priorität, nie aufgeben."""
    netze = [x for x in gespeichert() if x["art"] == "netz"]
    hoch = max([x["prio"] for x in netze if x["uuid"] != uuid] + [0])
    if hoch >= PRIO_MAX:
        for i, x in enumerate(sorted((x for x in netze if x["uuid"] != uuid), key=lambda x: x["prio"]), 1):
            _nm("con", "modify", x["uuid"], "connection.autoconnect-priority", str(i))
        hoch = len(netze) - 1
    _nm("con", "modify", uuid, "connection.autoconnect", "yes", "connection.autoconnect-priority", str(min(PRIO_MAX, hoch + 1)),
        "connection.autoconnect-retries", "0")


def _grund(rc, aus):
    a = aus.lower()
    if rc == 124 or "timeout" in a or "timed out" in a:
        return "zeit"
    if "secrets were required" in a or "psk" in a or "password" in a or "4-way" in a or "(7)" in a:
        return "passwort"
    if "could not be found" in a or "no network with ssid" in a or "not found" in a or "ssid-not-found" in a or "no suitable" in a:
        return "weg"
    if rc == 127:
        return "fehlt"
    return "sonst"


def _sauber(text, passwort):
    text = str(text or "")
    if passwort:
        text = text.replace(passwort, "•••")
    return text.strip()[-160:]


def neu_verbinden(ssid, passwort=None, sicherheit="", zeit=None):
    """Mit dem Netz „ssid“ verbinden – wartet bis zu zeit+PUFFER Sekunden, also nur aus einem Hintergrund-Faden.
    passwort=None: gespeichertes Profil (oder offenes Netz). Mit Passwort: neues Profil; erst wenn es klappt, ersetzt
    es ältere desselben Namens. Klappt es nicht: zurück aufs vorige Netz. → {"ok", "text", "grund", "ip", "ssid"}"""
    zeit = ZEIT if zeit is None else zeit
    ssid = str(ssid or "")
    if not da():
        return {"ok": False, "grund": "fehlt", "text": GRUENDE["fehlt"], "ssid": ssid}
    if not ssid or len(ssid.encode()) > 32:
        return {"ok": False, "grund": "sonst", "text": "Ungültiger Netzname", "ssid": ssid}
    art = sicherheit_art(sicherheit) if sicherheit else ("wpa" if passwort else "offen")
    if art in ("firma", "wep"):
        return {"ok": False, "grund": art, "text": GRUENDE[art], "ssid": ssid}
    if passwort is not None and not (8 <= len(passwort) <= 63 or re.fullmatch(r"[0-9a-fA-F]{64}", passwort)):
        return {"ok": False, "grund": "kurz", "text": GRUENDE["kurz"], "ssid": ssid}
    try:
        netze = gespeichert()
    except Fehler as e:
        return {"ok": False, "grund": "sonst", "text": f"WLAN-Verwaltung antwortet nicht: {e}", "ssid": ssid}
    vorher = next((n for n in netze if n["aktiv"]), None)
    if vorher and vorher["ssid"] == ssid and passwort is None:
        return {"ok": True, "grund": "", "text": f"schon verbunden mit „{ssid}“", "ip": _wlan_ip(verbindung()), "ssid": ssid}
    bekannt = [n for n in netze if n["ssid"] == ssid and n["art"] == "netz"]
    neu = None
    if passwort is None and bekannt:
        uuid = bekannt[0]["uuid"]
    else:
        schutz = []
        if passwort is not None:
            schutz = ["wifi-sec.key-mgmt", "sae" if art == "wpa3" else "wpa-psk", "wifi-sec.psk", passwort]
        rc, aus = _nm("con", "add", "type", "wifi", "ifname", wlan_geraet() or "*", "con-name", ssid, "ssid", ssid, *schutz,
                      "connection.autoconnect", "no")
        m = re.search(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", aus)
        if rc != 0 or not m:
            g = "passwort" if "psk" in aus.lower() else "sonst"
            return {"ok": False, "grund": g, "text": GRUENDE[g] + (": " + _sauber(aus, passwort) if g == "sonst" else ""), "ssid": ssid}
        uuid = neu = m.group(0)
    rc, aus = _nm("-w", str(zeit), "con", "up", uuid, zeit=zeit + PUFFER)
    if rc == 0:
        try:
            _bevorzugen_still(uuid)
            if neu:                                      # alte Profile desselben Namens (altes Passwort) weg – nie das aktive
                for n in gespeichert():
                    if n["ssid"] == ssid and n["uuid"] != uuid and not n["aktiv"] and n["art"] == "netz" \
                            and (not vorher or n["uuid"] != vorher["uuid"]):
                        _nm("con", "delete", n["uuid"])
        except Fehler:
            pass
        ip = _wlan_ip(verbindung())
        return {"ok": True, "grund": "", "text": f"verbunden ✓ IP {ip}" if ip else "verbunden ✓", "ip": ip, "ssid": ssid}
    grund = _grund(rc, aus)
    if neu and (not vorher or neu != vorher["uuid"]):
        _nm("con", "delete", neu)                        # das eben angelegte Profil – nie das gerade genutzte
    text = GRUENDE.get(grund, GRUENDE["sonst"])
    if grund == "sonst":
        text += ": " + _sauber(aus, passwort)
    if vorher and vorher["uuid"] != uuid:
        rc2, _ = _nm("-w", str(RUECKFALL_ZEIT), "con", "up", vorher["uuid"], zeit=RUECKFALL_ZEIT + PUFFER)
        text += f" – zurück bei „{vorher['ssid']}“" if rc2 == 0 else f" – „{vorher['ssid']}“ wird wieder versucht"
    return {"ok": False, "grund": grund, "text": text, "ssid": ssid, "bekannt": bool(bekannt)}


def tipp_art(n):
    """Was passiert, wenn man dieses Netz antippt? verbunden · geht-nicht · direkt · passwort"""
    if n.get("verbunden"):
        return "verbunden"
    if n.get("art") in ("firma", "wep"):
        return "geht-nicht"
    if n.get("bekannt") or n.get("art") == "offen":
        return "direkt"
    return "passwort"


def netz_wert(n):
    """Kurzer Zustand eines Netzes in der Liste."""
    return {"verbunden": "● verbunden", "geht-nicht": "geht hier nicht", "direkt": "✓ gespeichert" if n.get("bekannt") else "offen",
            "passwort": "🔒 Passwort"}[tipp_art(n)]


class Verwalter:
    """Hält den letzten Stand und erledigt alle nmcli-Arbeit in EINEM Hintergrund-Faden. Die Oberfläche liest nur
    (jederzeit, ohne Warten; Werte werden immer als Ganzes ersetzt) und erkennt an `nr`, dass sich etwas geändert hat.
    Ist der Faden beschäftigt, wird ein Verbinden vorgemerkt und gleich danach im selben Faden erledigt."""

    AUFFRISCHEN_S = 15.0

    def __init__(self, protokoll=None):
        self.stand = {"da": None, "wlan": None, "kabel": None, "ip": ""}
        self.stand_zeit = -1e9
        self.naehe = []
        self.such_zeit = 0.0
        self.such_fehler = ""
        self.arbeit = ""                 # "" · "schaut" · "sucht" · "verbindet"
        self.ziel = ""
        self.ergebnis = None             # {"ok", "text", "grund", "ssid", "zeit"}
        self.nr = 0
        self._faden = None
        self._danach = None
        self._sperre = threading.Lock()
        self.protokoll = protokoll or (lambda t: None)

    def beschaeftigt(self):
        return self._faden is not None and self._faden.is_alive()

    def _starten(self, art, ziel, arbeit, vormerken=False):
        with self._sperre:
            if self.beschaeftigt():
                if vormerken:
                    self._danach = (art, ziel, arbeit)
                    self.nr += 1
                    return True
                return False
            self.arbeit, self.ziel = art, ziel
            self.nr += 1
            self._faden = threading.Thread(target=self._lauf, args=(arbeit,), daemon=True, name="zs-wlan-" + art)
            self._faden.start()
        return True

    def _lauf(self, arbeit):
        while arbeit is not None:
            try:
                arbeit()
            except Exception as e:                        # nie die Oberfläche mitreißen
                self.ergebnis = {"ok": False, "grund": "sonst", "text": f"WLAN: {e!r}"[:160], "ssid": self.ziel,
                                 "zeit": time.monotonic()}
            with self._sperre:
                danach, self._danach = self._danach, None
                if danach:
                    self.arbeit, self.ziel, arbeit = danach
                else:
                    self.arbeit, arbeit = "", None
                self.nr += 1

    def vorgemerkt(self):
        return self._danach is not None

    def _stand_holen(self):
        self.stand = verbindung()
        self.stand_zeit = time.monotonic()
        self.nr += 1

    def auffrischen(self, nur_wenn_alt=True, hoechstens_alle=None):
        """Nur den Stand (Netz, Signal, IP) holen – leicht, für Menüzeile und Liste.
        hoechstens_alle (Sekunden, wie in der Tekk-Fassung): ist der gemerkte Stand jünger, passiert nichts."""
        grenze = self.AUFFRISCHEN_S if hoechstens_alle is None else float(hoechstens_alle)
        if (nur_wenn_alt or hoechstens_alle) and time.monotonic() - self.stand_zeit < grenze:
            return False
        return self._starten("schaut", "", self._stand_holen)

    def suchen_wenn_getrennt(self):
        """Beim Öffnen der WLAN-Seite: nur suchen, wenn KEINE Verbindung besteht (Regel oben) – sonst nur den Stand
        holen und die zuletzt gefundene Liste zeigen; ↻ Suchen sucht immer."""
        return self.suchen(nur_wenn_getrennt=True)

    def suchen(self, nur_wenn_getrennt=False, neu=True):
        """Netze in der Nähe holen. neu=False: nur die Liste, die NetworkManager schon kennt (kein Funk-Scan – der kostet
        auf dem Pi Ton-Zeit)."""
        def lauf():
            self._stand_holen()
            if nur_wenn_getrennt and verbunden(self.stand):
                return
            if not self.stand.get("da"):
                self.naehe, self.such_fehler = [], self.stand.get("grund", "")
                return
            try:
                naehe = in_der_naehe("yes" if neu else "no")
                self.such_fehler = ""
            except Fehler as e:
                naehe, self.such_fehler = [], str(e)
            try:
                bekannt = {n["ssid"] for n in gespeichert() if n["art"] == "netz"}
            except Fehler:
                bekannt = set()
            for e in naehe:
                e["bekannt"] = e["ssid"] in bekannt
            naehe.sort(key=lambda e: (not e["verbunden"], not e["bekannt"], -e["staerke"], e["ssid"].lower()))
            self.naehe = naehe
            self.such_zeit = time.monotonic()
        return self._starten("sucht", "", lauf)

    def verbinden(self, ssid, passwort=None, sicherheit=""):
        """Im Hintergrund verbinden (läuft schon etwas: gleich danach). Das Passwort lebt nur in diesem Auftrag."""
        def lauf():
            self.ergebnis = None
            self.protokoll(f"WLAN: verbinde mit „{ssid}“" + (" (neues Passwort)" if passwort is not None else ""))
            erg = neu_verbinden(ssid, passwort, sicherheit)
            erg["zeit"] = time.monotonic()
            self.ergebnis = erg
            self.protokoll(f"WLAN: „{ssid}“ – {erg['text']}")
            self._stand_holen()
            for e in self.naehe:                          # Liste sofort richtig zeigen, ohne neu zu suchen
                e["verbunden"] = bool(erg["ok"]) and e["ssid"] == ssid
                if erg["ok"] and e["ssid"] == ssid:
                    e["bekannt"] = True
        return self._starten("verbindet", ssid, lauf, vormerken=True)

    def ip(self):
        return self.stand.get("ip") or ""

    def verbunden(self):
        """Besteht gerade eine Verbindung (WLAN oder LAN)? Nur aus dem gemerkten Stand und /sys – kein nmcli."""
        if verbunden(self.stand):
            return True
        try:
            return bool(self.lan().get("ip"))
        except Exception:
            return False

    def fuer_handy(self):
        """Für eine Fernbedienungs-Seite (läuft im Faden des Webservers – liest nur)."""
        e = self.ergebnis
        return {"da": self.stand.get("da"), "arbeit": self.arbeit, "ziel": self.ziel, "wlan": self.stand.get("wlan"),
                "kabel": self.stand.get("kabel"), "ip": self.stand.get("ip") or "",
                "fehler": self.such_fehler or self.stand.get("grund", ""),
                "ergebnis": ({k: e.get(k) for k in ("ok", "text", "grund", "ssid")} | {"vor": round(time.monotonic() - e["zeit"])})
                if e else None,
                "netze": [{k: n.get(k) for k in ("ssid", "staerke", "art", "verbunden", "bekannt")} for n in list(self.naehe)]}

    def lan(self):
        """LAN-Stand frisch aus /sys (kein nmcli, wartet nie) – höchstens 1 s alt."""
        jetzt = time.monotonic()
        if jetzt - getattr(self, "_lan_zeit", -9.0) >= 1.0:
            self._lan_zeit = jetzt
            self._lan = _lan_stand()
        return self._lan

    def lan_zeile(self):
        return lan.zeile(self.lan())

    def lan_schluessel(self):
        """Ändert sich, sobald ein Kabel gesteckt/gezogen wird oder die Adresse kommt – dann neu zeichnen."""
        st = self.lan()
        return (st.get("kabel"), st.get("ip"))

    def kurz(self):
        return kurz_text(self.stand, self.arbeit, self.ziel)

    def ergebnis_frisch(self, sek=30.0):
        e = self.ergebnis
        return e if e and time.monotonic() - e["zeit"] < sek else None


PW_MAX = 63


class Passwort:
    """Das Passwort, das gerade eingegeben wird (über die Bildschirm-Tastatur, dj/bildtastatur.py): anhängen, löschen,
    zeigen/verbergen, verbinden. Nur Zustand – nie protokolliert, nie in einer Meldung."""

    def __init__(self, ssid, sicherheit=""):
        self.ssid, self.sicherheit = ssid, sicherheit
        self._pw = ""
        self.zeigen = False
        self.wartet = False
        self.meldung = ("", "tx2")                        # (Text, Farbname: tx2 · rot · gold · gruen)

    @property
    def laenge(self):
        return len(self._pw)

    def text(self):
        return self._pw

    def sicht(self):
        return self._pw if self.zeigen else "•" * len(self._pw)

    def bereit(self):
        return 8 <= len(self._pw) <= PW_MAX and not self.wartet

    def anhaengen(self, zeichen):
        if self.wartet or not zeichen:
            return
        if len(self._pw) >= PW_MAX:
            self.meldung = (f"Höchstens {PW_MAX} Zeichen", "rot")
            return
        self._pw += str(zeichen)[0]
        self.meldung = ("", "tx2")

    def loeschen(self):
        if not self.wartet:
            self._pw = self._pw[:-1]

    def auge(self):
        self.zeigen = not self.zeigen

    def vergessen(self):
        self._pw = ""

    def verbinden(self, verwalter):
        """→ True, wenn der Auftrag an den Verwalter ging."""
        if self.wartet:
            return False
        if not 8 <= len(self._pw) <= PW_MAX:
            self.meldung = ("Das Passwort braucht 8 bis 63 Zeichen", "rot")
            return False
        verwalter.verbinden(self.ssid, self._pw, self.sicherheit)
        self.wartet = True
        self.meldung = (f"verbindet mit „{self.ssid}“ …", "gold")
        return True

    def nachsehen(self, verwalter):
        """Läuft eine Verbindung: Ergebnis abholen. → "ok" (zurück zur Liste), "fehler" (bleibt zum Ändern) oder ""."""
        if not self.wartet or verwalter.beschaeftigt() or verwalter.vorgemerkt():
            return ""
        e = verwalter.ergebnis
        self.wartet = False
        if e and e.get("ok") and e.get("ssid") == self.ssid:
            self._pw = ""
            return "ok"
        self.meldung = ((e["text"] if e and e.get("ssid") == self.ssid else "Nicht verbunden – → versucht es nochmal"), "rot")
        return "fehler"
