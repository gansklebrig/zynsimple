# -*- coding: utf-8 -*-
"""zyngemeinsam.bluetooth – Musik zusätzlich über Bluetooth (Anlage, Lautsprecher, Kopfhörer). Gilt für ALLE Programme.

NUR FÜR ZUHAUSE UND UNTERWEGS – NIE FÜR DIE BÜHNE: Bluetooth hinkt immer hinterher (je nach Gerät und Codec etwa
0,1–0,3 s). Zum Anhören und für die Anlage gut, zum Mitspielen zu langsam – auf der Bühne den Kabelausgang nehmen.

Wie es geht: Alles, was ein Programm an den Ausgang des Zynthian schickt (JACK „system:playback_1/2“), bekommt eine
Brücke zusätzlich auf das Bluetooth-Gerät („bluetooth:playback_1/2“ → bluez-alsa → A2DP) bzw. auf einen
Bluetooth-Sender am USB (meldet sich als USB-Soundkarte). Kein Programm muss dafür etwas umbauen; der Dienst
zynsimple-bluetooth spiegelt die Anschlüsse alle 2 s. Die Brücke ist ein eigener Prozess – hängt Bluetooth, hängt nie JACK.

  Latenz „sicher“ (Standard) oder „knapp“: kleinere Puffer der Brücke. Gibt es in „knapp“ Aussetzer, geht der Dienst
  von selbst eine Stufe sicherer (knapp → mittel → sicher) und sagt das.
  Codec: der beste, den Gerät und das installierte bluez-alsa können (zur Laufzeit erkannt) – Reihenfolge je nach Latenz-Wahl.
  Geräte: Kopfhörer, Ohrhörer (True Wireless), Lautsprecher, Autoradio, Empfänger-Adapter, Soundbar/Streamer (z. B. WiiM),
  USB-Sender; Koppeln ohne PIN („Just Works“), sonst mit 0000 / 1234; nur A2DP (Telefonprofil wird gemieden);
  vertrauen (trust), damit es von selbst wieder verbindet; zuletzt benutztes Gerät zuerst; Lautstärke am Gerät (AVRCP),
  sonst in Software.

Befehle (für alle Oberflächen); jede Antwort ist EINE Zeile JSON, Fehler stehen in „fehler“. Alles mit Zeitgrenzen:
  bluetooth.py stand                 Stand: {"da", "eingerichtet", "an", "ziel", "verbunden", "bruecke", "codec",
                                     "verzoegerung_ms", "verzoegerung_text", "latenz", "stufe", "geraete": [...]}
  bluetooth.py suchen [sekunden]     8 s suchen (Vorgabe), dann wie „stand“
  bluetooth.py verbinden MAC|usb:KARTE   koppeln, vertrauen, verbinden; wird das Ziel, Musik an
  bluetooth.py trennen | vergessen MAC | an | aus
  bluetooth.py latenz knapp|sicher   Puffer der Brücke
  bluetooth.py lauter | leiser | lautstaerke PROZENT
  bluetooth.py einrichten            fehlende Pakete holen (bluez-alsa-utils, zita-ajbridge) – einmalig, braucht Internet
  bluetooth.py dienst                der Dienst (zynsimple-bluetooth.service)

Gemerkt in /zynthian/zynthian-my-data/zynsimple/bluetooth.json: {"an", "ziel", "name", "latenz", "zuletzt": {mac: zeit}}.
Für Tests: ZS_BT_CTL (bluetoothctl), ZS_BT_ALSA_CLI (bluealsa-cli), ZS_BT_ALSA_BIN (bluealsa), ZS_BT_APLAY (aplay),
ZS_BT_ASOUND (/proc/asound), ZS_BT_DROPIN, ZS_BT_BRUECKE (Brücken-Programm), ZS_BT_JACK_*, ZS_BT_KONF, ZS_BT_STAND.
"""
import collections
import json
import os
import re
import select
import shutil
import subprocess
import sys
import threading
import time

from . import einstellungen as _einst

CTL = os.environ.get("ZS_BT_CTL", "bluetoothctl")
KONF = os.environ.get("ZS_BT_KONF", "/zynthian/zynthian-my-data/zynsimple/bluetooth.json")
STAND = os.environ.get("ZS_BT_STAND", "/run/zynsimple-bluetooth.json")      # was der Dienst gerade sieht
JACK_LSP = os.environ.get("ZS_BT_JACK_LSP", "jack_lsp")
JACK_CONNECT = os.environ.get("ZS_BT_JACK_CONNECT", "jack_connect")
JACK_DISCONNECT = os.environ.get("ZS_BT_JACK_DISCONNECT", "jack_disconnect")
APLAY = os.environ.get("ZS_BT_APLAY", "aplay")
SYSTEMCTL = os.environ.get("ZS_SYSTEMCTL", "systemctl")
ASOUND = os.environ.get("ZS_BT_ASOUND", "/proc/asound")
JACK_NAME = "bluetooth"
MAC = re.compile(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$")
# Audio-Geräte erkennt man am Symbol (audio-card, audio-headset, audio-headphones …) oder am Dienst „Audio Sink“
AUDIO_UUID = "0000110b"
A2DP_SINK = "0000110b-0000-1000-8000-00805f9b34fb"
TELEFON_UUIDS = ("0000111e", "0000111f", "00001108", "00001112")      # HFP / HSP
AVRCP_UUIDS = ("0000110c", "0000110e")
PAKETE = ("bluez-alsa-utils", "zita-ajbridge")
PINS = ("0000", "1234")
HINWEIS_BUEHNE = "Bluetooth ist für zuhause und unterwegs – nie für die Bühne (es hinkt immer hinterher)"

# ---- Latenz: Puffer der Brücke (Periode, Anzahl) ----
STUFEN = {"knapp": (256, 2), "mittel": (512, 2), "sicher": (1024, 3)}
STUFEN_REIHE = ("knapp", "mittel", "sicher")
UNTERLAUF = re.compile(r"(?i)x-?run|underrun|unterlauf|excessive timing|starting synchroni|resync")
UNTERLAUF_GRENZE = 3            # so viele Aussetzer in 60 s → eine Stufe sicherer

# ---- Codecs: Anzeige, Erfahrungswert der Verzögerung auf Geräteseite (ms), Reihenfolge ----
CODEC_NAME = {"APTXLL": "aptX LL", "APTXAD": "aptX Adaptive", "APTXADAPTIVE": "aptX Adaptive", "LDAC": "LDAC",
              "APTXHD": "aptX HD", "APTX": "aptX", "AAC": "AAC", "FASTSTREAM": "FastStream", "SBC": "SBC", "SBCXQ": "SBC-XQ",
              "LC3PLUS": "LC3plus", "MPEG": "MP3", "MP3": "MP3", "MSBC": "mSBC", "CVSD": "CVSD"}
CODEC_MS = {"APTXLL": 40, "APTXAD": 80, "APTXADAPTIVE": 80, "FASTSTREAM": 60, "APTX": 120, "APTXHD": 150, "SBC": 170,
            "SBCXQ": 170, "AAC": 200, "LDAC": 250, "LC3PLUS": 100, "MPEG": 250, "MP3": 250}
REIHE_SICHER = ("APTXLL", "APTXAD", "APTXADAPTIVE", "LDAC", "APTXHD", "APTX", "AAC", "FASTSTREAM", "LC3PLUS", "SBC")
REIHE_KNAPP = ("APTXLL", "APTXAD", "APTXADAPTIVE", "FASTSTREAM", "APTX", "LC3PLUS", "APTXHD", "SBC", "AAC", "LDAC")


class Fehler(Exception):
    pass


def codec_kurz(name):
    return re.sub(r"[^A-Z0-9]", "", str(name).upper())


def codec_anzeige(name, sbc_xq=False):
    k = codec_kurz(name)
    if k == "SBC" and sbc_xq:
        return "SBC-XQ"
    return CODEC_NAME.get(k, str(name))


def bester_codec(verfuegbar, latenz="sicher"):
    """aus den Codecs, die Gerät UND bluez-alsa können, den besten für die Latenz-Wahl"""
    da = {codec_kurz(c): c for c in verfuegbar}
    for k in (REIHE_KNAPP if latenz == "knapp" else REIHE_SICHER):
        if k in da:
            return da[k]
    return next(iter(verfuegbar), None)


def puffer_ms(stufe):
    p, n = STUFEN.get(stufe, STUFEN["sicher"])
    return round(p * n / 48.0)


def verzoegerung(stufe, codec=None, geraet_ms=None):
    """Schätzung in ms: Puffer der Brücke + Verzögerung von bluez-alsa/Gerät (gemeldet) oder Erfahrungswert des Codecs"""
    g = geraet_ms if geraet_ms else CODEC_MS.get(codec_kurz(codec or "SBC"), 170)
    return int(round(puffer_ms(stufe) + g + 10))           # + 10 ms für bluez-alsa selbst


def verzoegerung_text(ms):
    if ms < 40:
        urteil = "zum Mitspielen gerade noch"
    elif ms < 80:
        urteil = "zum Anhören gut, zum Mitspielen knapp"
    else:
        urteil = "zum Anhören gut, zum Mitspielen zu langsam"
    return f"ca. {ms} ms – {urteil}"


# ---------------------------------------------------------------------------------------------------------
# Werkzeug
# ---------------------------------------------------------------------------------------------------------
def _lauf(args, zeit=10):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=zeit, stdin=subprocess.DEVNULL)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired as e:
        return 124, (e.stdout or "") if isinstance(e.stdout, str) else ""
    except OSError as e:
        return 127, str(e)


def _ctl(*args, zeit=10):
    return _lauf([CTL] + [str(a) for a in args], zeit)


def werkzeug_da():
    return shutil.which(CTL) is not None or os.path.isfile(CTL)


def bruecken_programm():
    """zita-j2a (bevorzugt: puffert selbst, stört JACK nicht) oder alsa_out. → (Pfad, Art) oder (None, None)"""
    if os.environ.get("ZS_BT_BRUECKE"):
        return os.environ["ZS_BT_BRUECKE"], "zita"
    for name, art in (("zita-j2a", "zita"), ("alsa_out", "alsa_out")):
        p = shutil.which(name)
        if p:
            return p, art
    return None, None


def alsa_cli():
    """bluealsactl (ab bluez-alsa 4.2) oder bluealsa-cli (4.0/4.1, Debian bookworm)"""
    if os.environ.get("ZS_BT_ALSA_CLI") is not None:
        return os.environ["ZS_BT_ALSA_CLI"] or None
    return shutil.which("bluealsactl") or shutil.which("bluealsa-cli")


def alsa_programm():
    if os.environ.get("ZS_BT_ALSA_BIN") is not None:
        return os.environ["ZS_BT_ALSA_BIN"] or None
    return shutil.which("bluealsad") or shutil.which("bluealsa")


def eingerichtet():
    """bluez-alsa da (Dienst oder Programm) und ein Brücken-Programm?"""
    alsa = alsa_programm() or os.path.exists("/usr/share/alsa/alsa.conf.d/20-bluealsa.conf") \
        or os.path.exists("/etc/alsa/conf.d/20-bluealsa.conf")
    return bool(alsa) and bruecken_programm()[0] is not None


def konf():
    d = _einst.lesen(KONF, {})
    return d if isinstance(d, dict) else {}


def konf_setzen(**werte):
    def aendern(d):
        d = d if isinstance(d, dict) else {}
        d.update(werte)
        return d
    return _einst.aendern(KONF, aendern, vorgabe=dict)


def latenz_wahl(k=None):
    w = (k or konf()).get("latenz", "sicher")
    return w if w in ("knapp", "sicher") else "sicher"


# ---------------------------------------------------------------------------------------------------------
# bluez-alsa: Optionen (nur A2DP, alle Codecs, SBC-XQ, Lautstärke am Gerät) und Codec je Gerät
# ---------------------------------------------------------------------------------------------------------
def alsa_hilfe():
    prog = alsa_programm()
    if not prog:
        return ""
    return _lauf([prog, "--help"], 5)[1]


def alsa_codecs(hilfe):
    """Welche A2DP-Codecs kann das installierte bluez-alsa senden? (aus „Available BT audio codecs: a2dp-source: …“)"""
    m = re.search(r"a2dp-source:\s*([^\n]+)", hilfe or "")
    return [c.strip() for c in m.group(1).split(",") if c.strip()] if m else ["SBC"]


def alsa_optionen(hilfe=None):
    """Kommandozeile für bluez-alsa: nur das, was die installierte Fassung kennt. → (argumente, codecs)"""
    h = alsa_hilfe() if hilfe is None else hilfe
    codecs = alsa_codecs(h)
    a = []
    if "--profile" in h or re.search(r"(?m)^\s*-p", h):
        a += ["-p", "a2dp-source"]                  # nur Musik – das Telefonprofil (HFP/HSP) bietet der Zynthian gar nicht an
    if "--codec" in h:
        for c in codecs:
            if codec_kurz(c) != "SBC":
                a.append(f"--codec={c}")
    if "--sbc-quality" in h:
        a.append("--sbc-quality=xq")                # SBC-XQ: deutlich besser, gleiche Verzögerung
    if "--ldac-abr" in h:
        a.append("--ldac-abr")                      # LDAC passt die Datenrate an den Funk an (weniger Abrisse)
    if "--ldac-quality" in h:
        a.append("--ldac-quality=sq")
    if "--a2dp-volume" in h:
        a.append("--a2dp-volume")                   # Lautstärke am Gerät (AVRCP), wo es geht
    if "--keep-alive" in h:
        a.append("--keep-alive=5")                  # Verbindung bleibt kurz stehen, wenn die Brücke neu startet
    return a, codecs


def alsa_einstellen(neu_starten=True):
    """Drop-in für den bluez-alsa-Dienst schreiben (nur wenn sich etwas ändert). → Satz"""
    prog = alsa_programm()
    if not prog:
        return "bluez-alsa fehlt"
    args, codecs = alsa_optionen()
    dienst = os.path.basename(prog) + ".service"
    pfad = os.environ.get("ZS_BT_DROPIN", f"/etc/systemd/system/{dienst}.d/zynsimple.conf")
    inhalt = ("# ZynSimple: nur A2DP, alle Codecs dieser Fassung, SBC-XQ, Lautstärke am Gerät\n[Service]\nExecStart=\n"
              f"ExecStart={prog} {' '.join(args)}\n")
    try:
        with open(pfad, encoding="utf-8") as f:
            if f.read() == inhalt:
                return "bluez-alsa ist schon eingestellt (" + ", ".join(codecs) + ")"
    except OSError:
        pass
    try:
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        with open(pfad, "w", encoding="utf-8") as f:
            f.write(inhalt)
    except OSError as e:
        return f"bluez-alsa-Einstellung nicht schreibbar: {e}"
    if neu_starten:
        _lauf([SYSTEMCTL, "daemon-reload"], 20)
        _lauf([SYSTEMCTL, "restart", dienst], 20)
    return "bluez-alsa eingestellt: " + ", ".join(codecs)


def pcm_pfad(mac):
    """D-Bus-Pfad der A2DP-Wiedergabe zu einem Gerät (oder None) – nur mit bluealsa-cli/bluealsactl"""
    cli = alsa_cli()
    if not cli:
        return None
    c, t = _lauf([cli, "list-pcms"], 5)
    teil = "dev_" + mac.replace(":", "_")
    for z in t.splitlines():
        z = z.strip()
        if teil in z and "a2dp" in z.lower() and z.endswith("sink"):
            return z
    return None


def pcm_info(pfad):
    cli = alsa_cli()
    d = {"codecs": [], "codec": None, "delay_ms": None, "softvolume": None, "volume": None}
    if not cli or not pfad:
        return d
    c, t = _lauf([cli, "info", pfad], 5)
    for z in t.splitlines():
        m = re.match(r"\s*(?:Available codecs|Codecs):\s*(.*)$", z, re.I)
        if m:
            d["codecs"] = [x for x in re.split(r"[\s,]+", m.group(1).strip()) if x]
        m = re.match(r"\s*(?:Selected codec|Codec):\s*(\S+)", z, re.I)
        if m:
            d["codec"] = m.group(1)
        m = re.match(r"\s*Delay:\s*([\d.]+)\s*ms", z, re.I)
        if m:
            d["delay_ms"] = float(m.group(1))
        m = re.match(r"\s*Soft\s*volume:\s*(\S+)", z, re.I)
        if m:
            d["softvolume"] = m.group(1).lower() in ("true", "yes", "on", "1")
        m = re.match(r"\s*Volume:\s*L?:?\s*(\d+)", z, re.I)
        if m:
            d["volume"] = int(m.group(1))
    return d


def codec_aushandeln(mac, latenz="sicher"):
    """Den besten Codec für dieses Gerät wählen. → {"codec", "delay_ms", "gewechselt", "softvolume"} (codec None = unbekannt)"""
    pfad = pcm_pfad(mac)
    i = pcm_info(pfad)
    erg = {"codec": i["codec"], "delay_ms": i["delay_ms"], "gewechselt": False, "softvolume": i["softvolume"], "pfad": pfad}
    if not pfad or not i["codecs"]:
        return erg
    best = bester_codec(i["codecs"], latenz)
    if best and codec_kurz(best) != codec_kurz(i["codec"] or ""):
        c, t = _lauf([alsa_cli(), "codec", pfad, best], 10)
        if c == 0:
            i2 = pcm_info(pfad)
            erg.update(codec=i2["codec"] or best, delay_ms=i2["delay_ms"], gewechselt=True)
    return erg


# ---------------------------------------------------------------------------------------------------------
# USB-Bluetooth-Sender (melden sich als USB-Soundkarte; manche können aptX LL)
# ---------------------------------------------------------------------------------------------------------
USB_SENDER = re.compile(r"(?i)bluetooth|\bbt\b|bt-?w\d|aptx|transmit|sender|\btx\b|avantree|1mii|ugreen|ldac|fiio bta")


def usb_sender(text=None):
    """→ [{"karte", "name", "nr"}] der Bluetooth-Sender, die als USB-Soundkarte stecken (aplay -l + /proc/asound/cardN/usbid)"""
    if text is None:
        c, text = _lauf([APLAY, "-l"], 5)
    erg, gesehen = [], set()
    for z in text.splitlines():
        m = re.match(r"(?:card|Karte)\s+(\d+):\s*(\S+)\s*\[([^\]]*)\]", z)
        if not m:
            continue
        nr, karte, name = int(m.group(1)), m.group(2), m.group(3).strip()
        if karte in gesehen or not USB_SENDER.search(name + " " + karte):
            continue
        if not os.path.exists(os.path.join(ASOUND, f"card{nr}", "usbid")):
            continue
        gesehen.add(karte)
        erg.append({"karte": karte, "name": name, "nr": nr})
    return erg
# ---------------------------------------------------------------------------------------------------------
# Geräte
# ---------------------------------------------------------------------------------------------------------
ARTEN = {
    "ohrhoerer": ("🎧", "Ohrhörer (True Wireless)"), "kopfhoerer": ("🎧", "Kopfhörer"), "lautsprecher": ("🔊", "Lautsprecher"),
    "auto": ("🚗", "Autoradio"), "empfaenger": ("📻", "Bluetooth-Empfänger"), "soundbar": ("📺", "Soundbar / Streamer"),
    "usb": ("🔌", "Bluetooth-Sender (USB)"), "audio": ("🔈", "Audio-Gerät"), "anderes": ("•", "kein Audio-Gerät"),
}
_N_OHR = re.compile(r"(?i)buds|pods|earbud|\btws\b|in-?ear|\bear\b|freebuds|galaxy buds|wf-|jabra elite|soundcore (life|liberty)")
_N_AUTO = re.compile(r"(?i)\bcar\b|auto|radio|kfz|my ?car|vw|volkswagen|bmw|audi|mercedes|ford|opel|skoda|seat|toyota|"
                     r"mazda|kia|hyundai|renault|peugeot|citro|fiat|volvo|kenwood|alpine|jvc|xav|pioneer avh|sync")
_N_EMPF = re.compile(r"(?i)receiver|empf[aä]nger|adapter|\brx\b|bt-?r|audio ?link|mpow|august|belkin|logitech bluetooth audio")
_N_BAR = re.compile(r"(?i)soundbar|\bbar\b|wiim|streamer|sonos|heos|denon|marantz|yamaha|onkyo|harman|bose smart|"
                    r"bluesound|arylic|up2stream|\bavr\b|chromecast|tv")
_N_BOX = re.compile(r"(?i)speaker|lautsprecher|\bbox\b|boom|jbl|\bue\b|flip|charge|xtreme|soundlink|soundcore|marshall|"
                    r"bose|sony srs|tribit|anker|teufel|bang|b&o|beosound|partybox")
_N_KOPF = re.compile(r"(?i)headphone|kopfh|headset|\bwh-|qc ?\d|quietcomfort|momentum|sennheiser|beyerdynamic|akg|airpods max")


def art_erkennen(g):
    """Gerätetyp aus Symbol (Icon), Geräteklasse (Class of Device) und Name. → Schlüssel aus ARTEN"""
    if str(g.get("mac", "")).startswith("usb:"):
        return "usb"
    name, icon = g.get("name", ""), str(g.get("icon", ""))
    kl = g.get("klasse") or 0
    haupt, neben = (kl >> 8) & 0x1F, (kl >> 2) & 0x3F
    if not g.get("audio") and haupt != 4 and "audio" not in icon:
        return "anderes"
    if _N_OHR.search(name):
        return "ohrhoerer"
    if haupt == 4 and neben == 8 or _N_AUTO.search(name):
        return "auto"
    if _N_BAR.search(name) or (haupt == 4 and neben in (9, 10, 11, 12, 15)):
        return "soundbar"
    if _N_EMPF.search(name):
        return "empfaenger"
    if "headphone" in icon or (haupt == 4 and neben == 6) or _N_KOPF.search(name):
        return "kopfhoerer"
    if "headset" in icon or (haupt == 4 and neben in (1, 2)):
        return "ohrhoerer" if _N_OHR.search(name) else "kopfhoerer"
    if _N_BOX.search(name) or (haupt == 4 and neben in (5, 7)) or "speaker" in icon:
        return "lautsprecher"
    return "audio"


def _art_setzen(g):
    a = art_erkennen(g)
    g["art"], g["symbol"], g["art_text"] = a, ARTEN[a][0], ARTEN[a][1]
    return g


def _info(mac):
    c, t = _ctl("info", mac, zeit=5)
    d = {"mac": mac, "name": mac, "gekoppelt": False, "verbunden": False, "vertraut": False, "audio": False,
         "icon": "", "klasse": 0, "uuids": []}
    for z in t.splitlines():
        z = z.strip()
        if z.startswith("Name:"):
            d["name"] = z.split(":", 1)[1].strip() or mac
        elif z.startswith("Alias:") and d["name"] == mac:
            d["name"] = z.split(":", 1)[1].strip() or mac
        elif z.startswith("Paired:"):
            d["gekoppelt"] = z.endswith("yes")
        elif z.startswith("Connected:"):
            d["verbunden"] = z.endswith("yes")
        elif z.startswith("Trusted:"):
            d["vertraut"] = z.endswith("yes")
        elif z.startswith("Icon:"):
            d["icon"] = z.split(":", 1)[1].strip()
            if "audio" in d["icon"]:
                d["audio"] = True
        elif z.startswith("Class:"):
            try:
                d["klasse"] = int(z.split(":", 1)[1].strip().split()[0], 16)
            except (ValueError, IndexError):
                pass
            if (d["klasse"] >> 8) & 0x1F == 4:
                d["audio"] = True
        elif z.startswith("UUID:"):
            m = re.search(r"\(([0-9a-fA-F-]{8,36})\)", z)
            if m:
                d["uuids"].append(m.group(1).lower())
            if AUDIO_UUID in z.lower() or "Audio Sink" in z:
                d["audio"] = True
    d["nur_telefon"] = bool(d["uuids"]) and not any(u.startswith(AUDIO_UUID) for u in d["uuids"]) and \
        any(u.startswith(TELEFON_UUIDS) for u in d["uuids"])
    d["avrcp"] = any(u.startswith(AVRCP_UUIDS) for u in d["uuids"])
    return _art_setzen(d)


def geraete(mit_usb=True):
    """Alle bekannten Geräte (gefundene und gekoppelte) + USB-Sender. Verbundene zuerst, dann das zuletzt benutzte,
    dann Audio, dann gekoppelte, dann nach Name."""
    c, t = _ctl("devices", zeit=5)
    zuletzt = konf().get("zuletzt") or {}
    erg = []
    for z in t.splitlines():
        m = re.match(r"^\s*Device\s+([0-9A-Fa-f:]{17})\s*(.*)$", z)
        if m:
            erg.append(_info(m.group(1).upper()))
    if mit_usb:
        for u in usb_sender():
            erg.append(_art_setzen({"mac": "usb:" + u["karte"], "name": u["name"], "gekoppelt": True, "verbunden": True,
                                    "vertraut": True, "audio": True, "usb": True}))
    erg.sort(key=lambda d: (not d["verbunden"], -float(zuletzt.get(d["mac"], 0)), not d["audio"], not d["gekoppelt"],
                            d["name"].lower()))
    return erg


def _dienst_stand():
    try:
        with open(STAND, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and time.time() - float(d.get("t", 0)) < 15 else {}
    except (OSError, ValueError):
        return {}


def stand(mit_geraeten=True):
    k = konf()
    d = {"da": werkzeug_da(), "eingerichtet": eingerichtet(), "an": bool(k.get("an")), "ziel": k.get("ziel") or "",
         "name": k.get("name") or "", "verbunden": False, "bruecke": False, "geraete": [], "latenz": latenz_wahl(k),
         "hinweis": HINWEIS_BUEHNE}
    stufe = k.get("stufe_ist") or d["latenz"]
    d["stufe"] = stufe
    usb = d["ziel"].startswith("usb:")
    if not d["da"] and not usb:
        d["grund"] = "Bluetooth-Werkzeug (bluetoothctl) fehlt"
        if mit_geraeten:
            d["geraete"] = [g for g in geraete() if g.get("usb")] if usb_sender() else []
        return d
    if mit_geraeten:
        d["geraete"] = geraete()
        z = next((g for g in d["geraete"] if g["mac"] == d["ziel"]), None)
        d["verbunden"] = bool(z and z["verbunden"])
    elif usb:
        d["verbunden"] = any("usb:" + u["karte"] == d["ziel"] for u in usb_sender())
    else:
        d["verbunden"] = _info(d["ziel"])["verbunden"] if d["ziel"] else False
    ds = _dienst_stand()
    d["bruecke"] = bool(ds.get("bruecke"))
    for f in ("codec", "lautstaerke_art", "lautstaerke"):
        if ds.get(f) is not None:
            d[f] = ds[f]
    if ds.get("stufe"):
        d["stufe"] = ds["stufe"]
    ms = ds.get("verzoegerung_ms") or (verzoegerung(d["stufe"], ds.get("codec") or ("USB" if usb else "SBC"),
                                                    40 if usb else None) if d["ziel"] else None)
    if ms:
        d["verzoegerung_ms"], d["verzoegerung_text"] = ms, verzoegerung_text(ms)
    if ds.get("meldung"):
        d["meldung"] = ds["meldung"]
    return d


def _mac(mac):
    mac = str(mac or "").strip()
    if mac.lower().startswith("usb:") and len(mac) > 4:
        return "usb:" + mac[4:]
    mac = mac.upper()
    if not MAC.match(mac):
        raise Fehler("Ungültige Geräte-Adresse")
    return mac


def einschalten():
    _lauf(["rfkill", "unblock", "bluetooth"], 5)
    _ctl("power", "on", zeit=5)


def suchen(sek=8):
    einschalten()
    sek = max(3, min(20, int(sek)))
    _ctl("--timeout", sek, "scan", "on", zeit=sek + 5)
    return stand()


def mit_pin_koppeln(mac, pin, zeit=25):
    """bluetoothctl im Dialog: Agent anmelden, koppeln, nach PIN gefragt → PIN; „Passkey bestätigen?“ → yes.
    Nie länger als `zeit` s. → True, wenn „Pairing successful“ kam."""
    try:
        p = subprocess.Popen([CTL], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0)
    except OSError:
        return False
    puffer, ende, pin_gesendet, ok = "", time.monotonic() + zeit, False, False
    try:
        p.stdin.write(f"agent KeyboardDisplay\ndefault-agent\npair {mac}\n".encode())
        p.stdin.flush()
        while time.monotonic() < ende:
            r, _, _ = select.select([p.stdout], [], [], 0.3)
            if not r:
                if p.poll() is not None:
                    break
                continue
            stueck = os.read(p.stdout.fileno(), 4096)
            if not stueck:
                break
            puffer += stueck.decode("utf-8", "replace")
            if not pin_gesendet and re.search(r"(?i)enter pin|pin ?code|passkey \(", puffer):
                p.stdin.write((pin + "\n").encode())
                pin_gesendet = True
            if re.search(r"(?i)confirm passkey|\(yes/no\)", puffer[-200:]):
                p.stdin.write(b"yes\n")
                puffer += "\n"
            if "Pairing successful" in puffer:
                ok = True
                break
            if re.search(r"(?i)failed to pair|AuthenticationFailed|not available", puffer):
                break
    except (OSError, BrokenPipeError):
        pass
    finally:
        try:
            p.stdin.write(b"quit\n")
        except (OSError, BrokenPipeError):
            pass
        try:
            p.terminate()
            p.wait(3)
        except Exception:
            try:
                p.kill()
            except Exception:
                pass
    return ok


def _rest(bis, hoechstens):
    return max(3, min(hoechstens, int(bis - time.monotonic()))) if bis else hoechstens


def koppeln(mac, bis=None):
    """Erst „Just Works“ (kein PIN), dann die üblichen PINs 0000 und 1234. → Art, wie es klappte, oder Fehler.
    bis: Uhrzeit (monotonic), bis zu der alles fertig sein muss (die Apps warten höchstens ~70 s auf „verbinden“)."""
    _ctl("--agent", "NoInputNoOutput", "pair", mac, zeit=_rest(bis, 20))
    if _info(mac)["gekoppelt"]:
        return "ohne PIN"
    for pin in PINS:
        if bis and bis - time.monotonic() < 8:
            break
        if mit_pin_koppeln(mac, pin, zeit=_rest(bis, 12)) or _info(mac)["gekoppelt"]:
            return f"PIN {pin}"
    raise Fehler("Koppeln ging nicht – ist das Gerät im Kopplungs-Modus (meist Bluetooth-Taste lange drücken)? "
                 "Ohne PIN, mit 0000 und 1234 versucht")


def _a2dp_verbinden(mac, bis=None):
    """Nur das Musikprofil: erst gezielt A2DP, sonst allgemein. Bietet das Gerät zuerst das Telefonprofil an und kommt
    keine A2DP-Wiedergabe zustande, einmal trennen und gezielt A2DP verbinden."""
    c, t = _ctl("connect", mac, A2DP_SINK, zeit=_rest(bis, 20))
    if not _info(mac)["verbunden"]:
        _ctl("connect", mac, zeit=_rest(bis, 20))
    i = _info(mac)
    if i["verbunden"] and alsa_cli():
        for _ in range(6):
            if pcm_pfad(mac):
                return i
            time.sleep(0.5)
        if not bis or bis - time.monotonic() > 10:
            _ctl("disconnect", mac, zeit=5)
            _ctl("connect", mac, A2DP_SINK, zeit=_rest(bis, 20))
            i = _info(mac)
    return i


def verbinden(mac):
    mac = _mac(mac)
    k = konf()
    zuletzt = dict(k.get("zuletzt") or {})
    if mac.startswith("usb:"):
        u = next((x for x in usb_sender() if "usb:" + x["karte"] == mac), None)
        if u is None:
            raise Fehler("Der Bluetooth-Sender am USB ist nicht (mehr) da – einstecken, dann nochmal")
        zuletzt[mac] = time.time()
        konf_setzen(an=True, ziel=mac, name=u["name"], zuletzt=zuletzt)
        return f"✓ Bluetooth-Sender (USB) „{u['name']}“ – die Musik kommt in ein paar Sekunden auch dort"
    einschalten()
    bis = time.monotonic() + 60
    i = _info(mac)
    if not i["gekoppelt"]:
        koppeln(mac, bis)
    _ctl("trust", mac, zeit=5)                      # vertrauen: verbindet sich danach von selbst wieder
    i = _a2dp_verbinden(mac, bis)
    if not i["verbunden"]:
        raise Fehler("Verbinden ging nicht – Gerät eingeschaltet und in der Nähe? Ist es noch mit einem Handy verbunden?")
    zuletzt[mac] = time.time()
    konf_setzen(an=True, ziel=mac, name=i["name"], zuletzt=zuletzt)
    return f"✓ Verbunden mit „{i['name']}“ ({i['art_text']}) – die Musik kommt in ein paar Sekunden auch dort"


def trennen():
    k = konf()
    if k.get("ziel") and not k["ziel"].startswith("usb:"):
        _ctl("disconnect", k["ziel"], zeit=10)
    konf_setzen(an=False)
    return "✓ Bluetooth getrennt – Musik nur noch über den Kabelausgang"


def vergessen(mac):
    mac = _mac(mac)
    if not mac.startswith("usb:"):
        _ctl("remove", mac, zeit=10)
    k = konf()
    z = dict(k.get("zuletzt") or {})
    z.pop(mac, None)
    if k.get("ziel") == mac:
        konf_setzen(an=False, ziel="", name="", zuletzt=z)
    else:
        konf_setzen(zuletzt=z)
    return "✓ Gerät vergessen"


def schalten(an):
    k = konf()
    if an and not k.get("ziel"):
        raise Fehler("Erst ein Gerät suchen und antippen")
    konf_setzen(an=bool(an))
    return "✓ Musik auch über Bluetooth" if an else "✓ Musik nur noch über den Kabelausgang"


def latenz_setzen(wahl):
    if wahl not in ("knapp", "sicher"):
        raise Fehler("Latenz: knapp oder sicher")
    konf_setzen(latenz=wahl, stufe_ist="")
    ms = verzoegerung(wahl, _dienst_stand().get("codec") or "SBC")
    return f"✓ Latenz „{wahl}“ – {verzoegerung_text(ms)}" + (" · gibt es Aussetzer, geht es von selbst sicherer" if wahl == "knapp" else "")


def lautstaerke(wert=None, schritt=0):
    """Lautstärke am Gerät (AVRCP über bluez-alsa), sonst in Software (bluez-alsa „soft-volume“). wert 0–100 oder schritt ±."""
    k = konf()
    mac = k.get("ziel") or ""
    if not mac or mac.startswith("usb:"):
        raise Fehler("Lautstärke geht nur bei einem verbundenen Bluetooth-Gerät")
    cli, pfad = alsa_cli(), pcm_pfad(mac)
    if not cli or not pfad:
        raise Fehler("Lautstärke: bluez-alsa-Steuerung fehlt oder Gerät nicht verbunden")
    i = pcm_info(pfad)
    alt = round((i["volume"] if i["volume"] is not None else 100) * 100 / 127)
    neu = max(0, min(100, int(wert) if wert is not None else alt + int(schritt)))
    if _info(mac).get("avrcp"):
        _lauf([cli, "soft-volume", pfad, "off"], 5)
    _lauf([cli, "volume", pfad, str(round(neu * 127 / 100))], 5)
    art = "Software" if pcm_info(pfad)["softvolume"] else "am Gerät (AVRCP)"
    konf_setzen(lautstaerke=neu)
    return f"✓ Lautstärke {neu} % ({art})"


def _alsa_dienst():
    """bluez-alsa starten (der Dienst heißt je nach Fassung bluealsa oder bluealsad)."""
    for d in ("bluealsa.service", "bluealsad.service"):
        if _lauf([SYSTEMCTL, "enable", "--now", d], 20)[0] == 0:
            return d
    return ""


def einrichten():
    """Fehlende Pakete holen. Erst probeweise (apt-get -s): würde etwas entfernt (z. B. das Bluetooth des Zynthian),
    bricht es ab, statt etwas kaputtzumachen. Danach bluez-alsa passend einstellen (nur A2DP, Codecs, SBC-XQ)."""
    fehlen = [p for p in PAKETE if _lauf(["dpkg", "-s", p], 10)[0] != 0]
    if not fehlen:
        _alsa_dienst()
        return "✓ Bluetooth-Ton ist eingerichtet · " + alsa_einstellen()
    _lauf(["apt-get", "update", "-q"], 300)
    c, t = _lauf(["apt-get", "-s", "-y", "--no-install-recommends", "install"] + fehlen, 120)
    if c != 0:
        raise Fehler("Pakete nicht gefunden – Internet da? (" + t.strip().splitlines()[-1][:120] + ")" if t.strip() else "Pakete nicht gefunden")
    weg = [z.split()[1] for z in t.splitlines() if z.startswith("Remv ")]
    if weg:
        raise Fehler("Abgebrochen: die Pakete würden " + ", ".join(weg[:5]) + " entfernen – lieber nichts kaputtmachen")
    c, t = _lauf(["apt-get", "-y", "-q", "--no-install-recommends", "install"] + fehlen, 900)
    if c != 0:
        raise Fehler("Installieren ging nicht: " + (t.strip().splitlines() or ["?"])[-1][:160])
    _alsa_dienst()
    return "✓ Bluetooth-Ton eingerichtet (" + ", ".join(fehlen) + ") · " + alsa_einstellen()


# ---------------------------------------------------------------------------------------------------------
# Dienst: Brücke halten und Anschlüsse spiegeln
# ---------------------------------------------------------------------------------------------------------
def jack_anschluesse(text=None):
    """jack_lsp -c → {Port: [verbundene Ports]}"""
    if text is None:
        c, text = _lauf([JACK_LSP, "-c"], 5)
        if c != 0:
            return {}
    erg, port = {}, None
    for z in text.splitlines():
        if not z.strip():
            continue
        if z[0] in " \t":
            if port is not None:
                erg[port].append(z.strip())
        else:
            port = z.strip()
            erg.setdefault(port, [])
    return erg


def spiegel_plan(ans, ziel=JACK_NAME):
    """Was muss an die Bluetooth-Brücke? → (verbinden [(quelle, ziel)], trennen [(quelle, ziel)])"""
    rein, raus = [], []
    for kanal in (1, 2):
        sys_p, bt_p = f"system:playback_{kanal}", f"{ziel}:playback_{kanal}"
        if bt_p not in ans:
            continue
        soll = {q for q in ans.get(sys_p, []) if not q.startswith(ziel + ":")}
        ist = set(ans.get(bt_p, []))
        rein += [(q, bt_p) for q in sorted(soll - ist)]
        raus += [(q, bt_p) for q in sorted(ist - soll)]
    return rein, raus


def spiegeln(ans=None):
    ans = jack_anschluesse() if ans is None else ans
    rein, raus = spiegel_plan(ans)
    for q, z in rein:
        _lauf([JACK_CONNECT, q, z], 5)
    for q, z in raus:
        _lauf([JACK_DISCONNECT, q, z], 5)
    return len(rein), len(raus)


def _stand_schreiben(**d):
    d["t"] = time.time()
    try:
        with open(STAND + ".neu", "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(STAND + ".neu", STAND)
    except OSError:
        pass


def _protokoll(text):
    print(time.strftime("%F %T ") + text, flush=True)


def bruecken_befehl(prog, art, geraet, stufe):
    p, n = STUFEN.get(stufe, STUFEN["sicher"])
    cmd = [prog, "-j", JACK_NAME, "-d", geraet, "-r", "48000", "-p", str(p), "-n", str(n), "-c", "2"]
    return cmd + (["-q", "1"] if art == "alsa_out" else [])


class Dienst:
    """Ein Schritt je Aufruf (alle 2–5 s): verbinden (mit Abstand neu), Codec aushandeln, Brücke halten, spiegeln,
    bei Aussetzern in „knapp“ eine Stufe sicherer. Die Brücke ist ein eigener Prozess: Bluetooth kann JACK nie aufhalten."""

    PAUSEN = (30, 60, 120, 300)

    def __init__(self, uhr=time.time):
        self.uhr = uhr
        self.proz, self.art, self.ziel_vorher, self.stufe_vorher = None, None, None, None
        self.naechster, self.versuche, self.start_fehler = 0.0, 0, 0
        self.unterlaeufe = collections.deque(maxlen=50)
        self.bruecke_seit = 0.0
        self.codec = None
        self.codec_fuer = None
        self.geraet_ms = None
        self.lautstaerke_art = None
        self.meldung_dauer, self.meldung_bis = "", 0.0
        self.alsa_geprueft = False

    def _stderr_lesen(self, proz):
        try:
            for z in iter(proz.stderr.readline, b""):
                if UNTERLAUF.search(z.decode("utf-8", "replace")) and self.uhr() - self.bruecke_seit > 10:
                    self.unterlaeufe.append(self.uhr())
        except (OSError, ValueError):
            pass

    def bruecke_stoppen(self, grund=""):
        p, self.proz = self.proz, None
        if p is None:
            return
        if grund:
            _protokoll(f"Brücke abgebaut: {grund}")
        try:
            p.terminate()
            p.wait(5)
        except Exception:
            try:
                p.kill()
            except Exception:
                pass

    def _hinweis(self, text, sek=60):
        self.meldung_dauer, self.meldung_bis = text, self.uhr() + sek
        _protokoll(text)

    def _verbunden_bt(self, k, ziel):
        """verbunden? sonst mit Abstand neu verbinden; ein anderes, früher benutztes Gerät, das sich selbst verbunden hat,
        wird übernommen (zuletzt benutztes zuerst)"""
        i = _info(ziel)
        if i["verbunden"]:
            self.versuche, self.naechster = 0, 0.0
            if not i["vertraut"]:
                _ctl("trust", ziel, zeit=5)
            return True, ""
        if self.uhr() < self.naechster:
            return False, ""
        einschalten()
        if not i["vertraut"] and i["gekoppelt"]:
            _ctl("trust", ziel, zeit=5)
        if _a2dp_verbinden(ziel)["verbunden"]:
            self.versuche, self.naechster = 0, 0.0
            self._hinweis(f"„{k.get('name') or ziel}“ wieder verbunden")
            return True, ""
        self.naechster = self.uhr() + self.PAUSEN[min(self.versuche, len(self.PAUSEN) - 1)]
        self.versuche += 1
        zuletzt = k.get("zuletzt") or {}
        for g in sorted((m for m in zuletzt if m != ziel and not m.startswith("usb:")), key=lambda m: -float(zuletzt[m])):
            gi = _info(g)
            if gi["verbunden"] and gi["audio"]:
                z = dict(zuletzt)
                z[g] = time.time()
                konf_setzen(ziel=g, name=gi["name"], zuletzt=z)
                self._hinweis(f"„{k.get('name') or ziel}“ nicht da – „{gi['name']}“ ist verbunden und spielt jetzt")
                return False, ""
        return False, f"„{k.get('name') or ziel}“ nicht erreichbar – neuer Versuch in {self.PAUSEN[min(self.versuche - 1, 3)]} s"

    def schritt(self):
        k = konf()
        an, ziel = bool(k.get("an")), k.get("ziel") or ""
        usb = ziel.startswith("usb:")
        wahl = latenz_wahl(k)
        stufe = k.get("stufe_ist") or wahl
        if stufe not in STUFEN:
            stufe = wahl
        meldung = ""
        if not self.alsa_geprueft and alsa_programm() and not usb:
            self.alsa_geprueft = True
            try:
                t = alsa_einstellen()
                if not t.startswith("bluez-alsa ist schon"):
                    _protokoll(t)
            except Exception as e:
                _protokoll(f"bluez-alsa einstellen: {e}")
        verbunden = False
        if an and ziel:
            if usb:
                verbunden = any("usb:" + u["karte"] == ziel for u in usb_sender())
                if not verbunden:
                    meldung = "Der Bluetooth-Sender am USB ist nicht eingesteckt"
            else:
                verbunden, meldung = self._verbunden_bt(k, ziel)
                k = konf()
                ziel = k.get("ziel") or ziel
        soll = an and verbunden
        # Codec aushandeln (einmal je Verbindung und Latenz-Wahl)
        if soll and not usb and (self.codec_fuer != (ziel, wahl)):
            try:
                c = codec_aushandeln(ziel, wahl)
                self.codec, self.geraet_ms, self.codec_fuer = c["codec"], c["delay_ms"], (ziel, wahl)
                sbc_xq = "--sbc-quality=xq" in alsa_optionen()[0] if alsa_programm() else False
                if c["codec"]:
                    _protokoll(f"Codec {codec_anzeige(c['codec'], sbc_xq)}" + (" (umgestellt)" if c["gewechselt"] else ""))
                    self.codec = codec_anzeige(c["codec"], sbc_xq)
                self.lautstaerke_art = None if c["softvolume"] is None else ("Software" if c["softvolume"] else "am Gerät (AVRCP)")
            except Exception as e:
                _protokoll(f"Codec: {e}")
                self.codec_fuer = (ziel, wahl)
        if not soll:
            self.codec_fuer = None
        # Aussetzer in „knapp“/„mittel“: eine Stufe sicherer
        jetzt = self.uhr()
        frisch = [t for t in self.unterlaeufe if jetzt - t < 60]
        if self.proz is not None and len(frisch) >= UNTERLAUF_GRENZE and stufe != "sicher":
            neu = STUFEN_REIHE[STUFEN_REIHE.index(stufe) + 1]
            konf_setzen(stufe_ist=neu)
            self.unterlaeufe.clear()
            self._hinweis(f"Bluetooth hatte Aussetzer – eine Stufe sicherer: „{neu}“ ({verzoegerung_text(verzoegerung(neu, self.codec, self.geraet_ms))})", 120)
            self.bruecke_stoppen(f"Aussetzer in „{stufe}“")
            stufe = neu
        # Brücke ab- oder neu aufbauen
        if self.proz is not None and (not soll or self.proz.poll() is not None or ziel != self.ziel_vorher or stufe != self.stufe_vorher):
            if self.proz.poll() is not None and soll:
                self.start_fehler += 1
                _protokoll(f"Brücke ({self.art}) beendet (Code {self.proz.returncode})")
            self.bruecke_stoppen("" if soll else "Verbindung weg oder aus")
        if soll and self.proz is None and self.start_fehler < 6:
            prog, self.art = bruecken_programm()
            if prog is None:
                meldung = "Bluetooth-Ton ist noch nicht eingerichtet (Einstellungen → System → 🎧 Bluetooth oder Zentrale → Einrichten)"
            else:
                if usb:
                    geraet = f"hw:CARD={ziel[4:]},DEV=0"
                else:
                    geraet = f"bluealsa:DEV={ziel},PROFILE=a2dp"
                cmd = bruecken_befehl(prog, self.art, geraet, stufe)
                try:
                    self.proz = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                    self.bruecke_seit = self.uhr()
                    threading.Thread(target=self._stderr_lesen, args=(self.proz,), daemon=True, name="bt-stderr").start()
                    self.ziel_vorher, self.stufe_vorher = ziel, stufe
                    _protokoll(f"Brücke ({self.art}, „{stufe}“) zu {k.get('name') or ziel} gestartet")
                except OSError as e:
                    meldung = f"Brücke startet nicht: {e}"
                    self.start_fehler += 1
        if not soll:
            self.start_fehler = 0
        if self.proz is not None and self.proz.poll() is None:
            try:
                spiegeln()
            except Exception as e:
                _protokoll(f"Spiegeln: {e}")
        elif self.start_fehler >= 6:
            meldung = "Die Bluetooth-Brücke startet nicht – Gerät aus- und einschalten, dann neu verbinden"
        if not meldung and self.meldung_bis > self.uhr():
            meldung = self.meldung_dauer
        ms = verzoegerung(stufe, self.codec or ("FASTSTREAM" if usb else "SBC"), 40 if usb else self.geraet_ms) if ziel else None
        d = dict(an=an, ziel=ziel, verbunden=verbunden, bruecke=self.proz is not None and self.proz.poll() is None,
                 art=self.art or "", meldung=meldung, stufe=stufe, latenz=wahl, codec=(self.codec or ("USB-Sender" if usb else None)),
                 lautstaerke_art=self.lautstaerke_art, verzoegerung_ms=ms, verzoegerung_text=verzoegerung_text(ms) if ms else "")
        _stand_schreiben(**d)
        return d


def dienst():
    """Hält die Brücke, solange „an“ und das Gerät verbunden ist; verbindet nach einem Abriss mit Pausen neu
    (30 s, 1, 2, 5 min) – nie dauernd, das Funkteil teilt sich der Bluetooth mit dem WLAN."""
    d = Dienst()
    while True:
        try:
            st = d.schritt()
        except Exception as e:
            _protokoll(f"Dienst: {type(e).__name__}: {e}")
            st = {}
        time.sleep(2 if st.get("an") and st.get("verbunden") else 5)


# ---------------------------------------------------------------------------------------------------------
def befehl(args):
    was = args[0] if args else "stand"
    try:
        if was == "stand":
            return stand()
        if was == "suchen":
            return suchen(int(args[1]) if len(args) > 1 else 8)
        if was == "verbinden":
            return {"ok": True, "text": verbinden(args[1] if len(args) > 1 else "")}
        if was == "trennen":
            return {"ok": True, "text": trennen()}
        if was == "vergessen":
            return {"ok": True, "text": vergessen(args[1] if len(args) > 1 else "")}
        if was in ("an", "aus"):
            return {"ok": True, "text": schalten(was == "an")}
        if was == "latenz":
            return {"ok": True, "text": latenz_setzen(args[1] if len(args) > 1 else "")}
        if was in ("lauter", "leiser"):
            return {"ok": True, "text": lautstaerke(schritt=10 if was == "lauter" else -10)}
        if was == "lautstaerke":
            return {"ok": True, "text": lautstaerke(int(args[1]) if len(args) > 1 else None)}
        if was == "einrichten":
            return {"ok": True, "text": einrichten()}
        return {"fehler": "Unbekannter Befehl"}
    except Fehler as e:
        return {"fehler": str(e)}
    except Exception as e:
        return {"fehler": f"{type(e).__name__}: {e}"}


def im_hintergrund(fertig, *args, zeit=60):
    """Für Oberflächen: einen Befehl als eigenen Prozess im Faden ausführen (nie blockierend) → fertig(dict).
    So lädt die Oberfläche weder bluetoothctl noch apt, und eine hängende Bluetooth-Antwort hält nichts auf."""
    import threading

    def lauf():
        try:
            r = subprocess.run([sys.executable, "-m", "zyngemeinsam.bluetooth"] + [str(a) for a in args],
                               capture_output=True, text=True, timeout=zeit, stdin=subprocess.DEVNULL,
                               env=dict(os.environ, PYTHONPATH=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
            z = [x for x in (r.stdout or "").splitlines() if x.strip()]
            d = json.loads(z[-1]) if z else {"fehler": "keine Antwort"}
        except subprocess.TimeoutExpired:
            d = {"fehler": "Bluetooth antwortet nicht (Zeitgrenze)"}
        except Exception as e:
            d = {"fehler": str(e)}
        try:
            fertig(d)
        except Exception:
            pass
    t = threading.Thread(target=lauf, daemon=True, name="bluetooth")
    t.start()
    return t


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["dienst"]:
        dienst()
    else:
        print(json.dumps(befehl(argv), ensure_ascii=False))


if __name__ == "__main__":
    main()
