# -*- coding: utf-8 -*-
"""zyngemeinsam.netzton – Musik übers WLAN an Netz-Lautsprecher (WiiM und andere LinkPlay-Geräte: Arylic, Audio Pro …).

Warum: Viele Anlagen hängen ohnehin im WLAN. Statt Bluetooth (kurze Reichweite, teilt sich das Funkteil mit dem WLAN,
Kopplung klemmt gern) holt sich der Netz-Lautsprecher die Musik selbst vom Zynthian – in voller Qualität (MP3 320 kbit/s),
ohne Koppeln. Verzögerung etwa 1–2 s: zum Anhören, nie zum Mitspielen. NIE FÜR DIE BÜHNE.

Wie es geht (alles ohne neue Pakete):
  JACK „bluetooth:playback_1/2“ (dieselbe Spiegelung wie bei Bluetooth) → zita-j2a → ALSA-Loopback „ZynStrom“
  → ffmpeg (MP3) → kleiner HTTP-Server http://<zynthian>:8095/zynthian.mp3 → der WiiM spielt diese Adresse ab.
  Gesteuert wird der WiiM über seine HTTP-API (https://<ip>/httpapi.asp?command=…): Abspielen, Lautstärke, Stopp,
  Eingang wechseln (z. B. für das Bluetooth-Koppeln: „switchmode:wifi“ → „switchmode:bluetooth“ = Kopplungs-Modus).
  Gefunden werden die Geräte per SSDP (UPnP, wie jede Musik-App) und bestätigt über „getStatusEx“.

  python3 -m zyngemeinsam.netzton suchen            → JSON-Liste der Netz-Lautsprecher
  python3 -m zyngemeinsam.netzton strom [PORT] [GERÄT]   der Strom-Server (startet der Bluetooth-Dienst selbst)
Für Tests: ZS_NETZ_HTTPS=0 (http statt https), ZS_NETZ_FFMPEG, ZS_NETZ_QUELLE (ffmpeg-Eingang statt ALSA).
"""
import json
import os
import queue
import re
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("ZS_NETZ_PORT", "8095"))
PFAD = "/zynthian.mp3"
LOOP_ID = "ZynStrom"                     # Name der ALSA-Loopback-Karte (snd-aloop)
SCHREIBEN = f"hw:{LOOP_ID},0,0"          # hier schreibt die Brücke (zita-j2a) hinein …
LESEN = f"plughw:{LOOP_ID},1,0"          # … und hier liest ffmpeg heraus
FFMPEG = os.environ.get("ZS_NETZ_FFMPEG", "ffmpeg")
HTTPS = os.environ.get("ZS_NETZ_HTTPS", "1") != "0"
VERZOEGERUNG_TEXT = "ca. 1–2 s über WLAN – zum Anhören gut, zum Mitspielen zu langsam"


class Fehler(Exception):
    pass


# ---------------------------------------------------------------------------------------------------------
# WiiM / LinkPlay: HTTP-API
# ---------------------------------------------------------------------------------------------------------
def _kontext():
    k = ssl.create_default_context()
    k.check_hostname = False                 # die Geräte haben ein selbst ausgestelltes Zertifikat – nur im Heimnetz
    k.verify_mode = ssl.CERT_NONE
    return k


def heimnetz(ip):
    """Nur Adressen im eigenen Netz ansprechen."""
    return bool(re.match(r"^(192\.168|10\.\d{1,3}|172\.(1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}$", str(ip or "")))


def befehl(ip, kommando, zeit=4.0):
    """Befehl an einen WiiM/LinkPlay schicken → Antwort (dict bei JSON, sonst Text). Fehler → Fehler."""
    if not heimnetz(ip) and ip not in ("127.0.0.1",):
        raise Fehler("Nur Geräte im Heimnetz")
    host = ip + (":" + os.environ["ZS_NETZ_GERAET_PORT"] if os.environ.get("ZS_NETZ_GERAET_PORT") else "")   # Tests
    url = ("https" if HTTPS else "http") + f"://{host}/httpapi.asp?command=" + urllib.parse.quote(kommando, safe=":/._-?=&")
    try:
        with urllib.request.urlopen(url, timeout=zeit, context=_kontext() if HTTPS else None) as r:
            roh = r.read(65536).decode("utf-8", "replace").strip()
    except Exception as e:
        raise Fehler(f"{ip} antwortet nicht ({getattr(e, 'reason', e)})")
    try:
        return json.loads(roh)
    except ValueError:
        return roh


def geraet_info(ip):
    """getStatusEx → {"ip", "name", "uuid", "modell"} oder None (kein LinkPlay-Gerät)."""
    try:
        d = befehl(ip, "getStatusEx", 3.0)
    except Fehler:
        return None
    if not isinstance(d, dict) or not (d.get("DeviceName") or d.get("ssid")):
        return None
    uuid = re.sub(r"[^0-9A-Za-z]", "", str(d.get("uuid") or d.get("MAC") or ip))[-12:] or ip.replace(".", "")
    return {"ip": ip, "name": str(d.get("DeviceName") or d.get("ssid"))[:60], "uuid": uuid.lower(),
            "modell": str(d.get("project") or d.get("hardware") or "")[:40]}


def ssdp_ips(sek=2.5):
    """UPnP-Suche (SSDP) nach Musik-Abspielern → IP-Adressen."""
    anfrage = ("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 2\r\n"
               "ST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n\r\n").encode()
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        s.settimeout(0.4)
        for _ in range(2):
            s.sendto(anfrage, ("239.255.255.250", 1900))
        ende = time.monotonic() + sek
        while time.monotonic() < ende:
            try:
                _, (ip, _p) = s.recvfrom(4096)
                if heimnetz(ip):
                    ips.add(ip)
            except socket.timeout:
                continue
        s.close()
    except OSError:
        pass
    return sorted(ips)


def suchen(sek=2.5, bekannt=()):
    """Netz-Lautsprecher finden: SSDP + die schon bekannten Adressen nachprüfen → [info]."""
    ips = set(ssdp_ips(sek)) | {i for i in bekannt if heimnetz(i)}
    erg, faeden, sperre = [], [], threading.Lock()

    def pruefen(ip):
        i = geraet_info(ip)
        if i:
            with sperre:
                erg.append(i)
    for ip in ips:
        t = threading.Thread(target=pruefen, args=(ip,), daemon=True)
        t.start()
        faeden.append(t)
    for t in faeden:
        t.join(5)
    return sorted(erg, key=lambda d: d["name"].lower())


def eigene_ip(ziel_ip):
    """Mit welcher Adresse erreicht der Lautsprecher den Zynthian? (Route zum Gerät, nichts wird gesendet)"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect((ziel_ip, 9))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return None


def strom_url(ziel_ip):
    ip = eigene_ip(ziel_ip)
    return f"http://{ip}:{PORT}{PFAD}" if ip else None


def abspielen(ip):
    url = strom_url(ip)
    if not url:
        raise Fehler("Keine Netzverbindung zum Lautsprecher")
    befehl(ip, "setPlayerCmd:play:" + url, 6.0)
    return url


def stoppen(ip):
    befehl(ip, "setPlayerCmd:stop")


def lautstaerke(ip, wert=None, schritt=0):
    alt = 50
    try:
        d = befehl(ip, "getPlayerStatus")
        alt = int(d.get("vol", 50)) if isinstance(d, dict) else 50
    except (Fehler, ValueError):
        pass
    neu = max(0, min(100, int(wert) if wert is not None else alt + int(schritt)))
    befehl(ip, f"setPlayerCmd:vol:{neu}")
    return neu


def status(ip):
    d = befehl(ip, "getPlayerStatus", 3.0)
    return d if isinstance(d, dict) else {}


def spielt_uns(ip):
    """Spielt der Lautsprecher gerade unseren Strom? (LinkPlay meldet die Adresse hex-kodiert in „uri“/„iuri“)"""
    try:
        d = status(ip)
    except Fehler:
        return None
    roh = str(d.get("iuri") or d.get("uri") or "")
    try:
        roh = bytes.fromhex(roh).decode("utf-8", "replace") if re.fullmatch(r"[0-9A-Fa-f]+", roh or "x") else roh
    except ValueError:
        pass
    return PFAD in roh and str(d.get("status", "")) in ("play", "loading", "load")


def kopplungs_modus(ip):
    """WiiM in den Bluetooth-Kopplungs-Modus bringen: Eingang kurz auf WLAN, dann auf Bluetooth (so empfiehlt es WiiM,
    wenn der Verstärker noch an einem Handy hängt). Wechselt den Eingang – nur auf ausdrücklichen Wunsch."""
    befehl(ip, "setPlayerCmd:switchmode:wifi")
    time.sleep(1.5)
    befehl(ip, "setPlayerCmd:switchmode:bluetooth")


# ---------------------------------------------------------------------------------------------------------
# ALSA-Loopback (für die Brücke JACK → ffmpeg)
# ---------------------------------------------------------------------------------------------------------
def loopback_da():
    try:
        with open("/proc/asound/cards", encoding="utf-8") as f:
            return f"[{LOOP_ID}" in f.read().replace(" ", "")
    except OSError:
        return False


ALOOP_TIMER = os.environ.get("ZS_NETZ_ALOOP_TIMER", "/sys/module/snd_aloop/parameters/timer_source")


def _modprobe(*args):
    try:
        return subprocess.run(["modprobe"] + list(args), capture_output=True, timeout=15).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def loopback_laden(takt=None):
    """Die Ton-Schleife „ZynStrom“ (snd-aloop) laden. takt = Soundkarte, nach deren Uhr die Schleife läuft
    (z. B. „hw:sndrpihifiberry,0“ – für das DJ-Pult: Mixxx schreibt zugleich auf die Karte und in die Schleife; laufen
    beide nach derselben Uhr, gibt es kein Auseinanderlaufen und damit keine Aussetzer). Ist die Schleife schon mit
    der Systemuhr geladen und gerade unbenutzt, wird sie mit dem Kartentakt neu geladen; benutzt = so lassen."""
    if loopback_da():
        if not takt or takt in _takt_roh():
            return True
        if not _modprobe("-r", "snd-aloop"):
            return True                                      # in Benutzung – geht trotzdem (Systemuhr)
        for _ in range(20):
            if not loopback_da():
                break
            time.sleep(0.1)
    basis = ["snd-aloop", f"id={LOOP_ID}", "pcm_substreams=1", "index=9"]
    if not (takt and _modprobe(*basis, f"timer_source={takt}")):
        _modprobe(*basis)
    for _ in range(20):
        if loopback_da():
            return True
        time.sleep(0.1)
    return False


def _takt_roh():
    try:
        with open(ALOOP_TIMER, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def asoundrc_mit_spiegel(alt):
    """Für Programme OHNE JACK (DJ-Pult und jedes künftige): ihre .asoundrc-Zeilen um einen Ausgang in die Ton-Schleife
    „ZynStrom“ erweitern – Kanal 1/2 geht zusätzlich dorthin, und Bluetooth / Netz-Lautsprecher holen sich den Ton dort
    ab (zyngemeinsam.bluetooth, ohne JACK). Erwartet: „pcm.zs_haupt“ (die Karte), „pcm.zs_aus“ (was das Programm
    benutzt, plug auf zs_haupt oder auf ein „pcm.zs_multi“) und „pcm.!default“ als letzte Zeile.
    Vorher netzton.loopback_laden("hw:<karte>,0") aufrufen (Takt der Karte = keine Aussetzer). Programme MIT JACK
    brauchen nichts: alles, was an system:playback geht, wird von selbst gespiegelt."""
    zeilen = [z for z in alt if not z.startswith("pcm.!default")]
    zeilen.append('pcm.zs_spiegel { type plug; slave.pcm "hw:ZynStrom,0,0" }')
    i = next(j for j, z in enumerate(zeilen) if z.startswith("pcm.zs_aus"))
    aus = zeilen[i]
    if "zs_multi" not in aus:                                   # nur die Haupt-Karte: neues multi aus Karte + Schleife
        zeilen[i:i + 1] = [
            "pcm.zs_multi {", "  type multi",
            '  slaves.a.pcm "zs_haupt"', "  slaves.a.channels 2",
            '  slaves.s.pcm "zs_spiegel"', "  slaves.s.channels 2",
            "  bindings.0 { slave a; channel 0 }", "  bindings.1 { slave a; channel 1 }",
            "  bindings.2 { slave s; channel 0 }", "  bindings.3 { slave s; channel 1 }",
            "}",
            'pcm.zs_aus { type plug; slave.pcm "zs_multi"; slave.channels 4; ttable.0.0 1; ttable.1.1 1; ttable.0.2 1; ttable.1.3 1 }',
        ]
    else:                                                       # multi gibt es schon: zwei Kanäle mehr
        m_ende = next(j for j, z in enumerate(zeilen) if z == "}" and j > zeilen.index("pcm.zs_multi {"))
        n = sum(1 for z in zeilen[:m_ende] if z.strip().startswith("bindings."))
        zeilen[m_ende:m_ende] = ['  slaves.s.pcm "zs_spiegel"', "  slaves.s.channels 2",
                                 f"  bindings.{n} {{ slave s; channel 0 }}", f"  bindings.{n + 1} {{ slave s; channel 1 }}"]
        i = next(j for j, z in enumerate(zeilen) if z.startswith("pcm.zs_aus"))
        aus = re.sub(r"; slave\.channels \d+", "", zeilen[i]).rstrip(" }")
        zeilen[i] = aus + f"; slave.channels {n + 2}; ttable.0.{n} 1; ttable.1.{n + 1} 1 }}"
    zeilen.append('pcm.!default { type asym; playback.pcm "zs_aus"; capture.pcm "plug:zs_haupt" }')
    return zeilen


# ---------------------------------------------------------------------------------------------------------
# Strom-Server: ffmpeg (MP3 320 kbit/s) → alle verbundenen Hörer
# ---------------------------------------------------------------------------------------------------------
class Strom:
    def __init__(self, geraet=LESEN):
        self.geraet = geraet
        self.hoerer = set()
        self.sperre = threading.Lock()
        self.proz = None

    def ffmpeg_befehl(self):
        quelle = os.environ.get("ZS_NETZ_QUELLE")
        ein = quelle.split() if quelle else ["-f", "alsa", "-ac", "2", "-ar", "48000", "-i", self.geraet]
        return [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-fflags", "nobuffer"] + ein + \
            ["-c:a", "libmp3lame", "-b:a", "320k", "-ar", "48000", "-f", "mp3", "-flush_packets", "1", "-"]

    def lauf(self):
        while True:
            try:
                self.proz = subprocess.Popen(self.ffmpeg_befehl(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                             stdin=subprocess.DEVNULL)
            except OSError as e:
                print(f"ffmpeg startet nicht: {e}", flush=True)
                time.sleep(10)
                continue
            while True:
                stueck = self.proz.stdout.read1(16384) if hasattr(self.proz.stdout, "read1") else self.proz.stdout.read(4096)
                if not stueck:
                    break
                with self.sperre:
                    hoerer = list(self.hoerer)
                for q in hoerer:
                    try:
                        q.put_nowait(stueck)
                    except queue.Full:              # zu langsamer Hörer: Altes wegwerfen statt alles aufzuhalten
                        try:
                            q.get_nowait()
                            q.put_nowait(stueck)
                        except (queue.Empty, queue.Full):
                            pass
            self.proz.wait()
            print("ffmpeg beendet – neuer Start in 2 s", flush=True)
            time.sleep(2)


def server(port=PORT, geraet=LESEN):
    st = Strom(geraet)
    threading.Thread(target=st.lauf, daemon=True, name="ffmpeg").start()

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"

        def log_message(self, *a):
            pass

        def do_HEAD(self):
            self._kopf()

        def _kopf(self):
            if urllib.parse.urlparse(self.path).path != PFAD:
                self.send_response(404)
                self.end_headers()
                return False
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Cache-Control", "no-store")
            self.send_header("icy-name", "Zynthian")
            self.end_headers()
            return True

        def do_GET(self):
            if not self._kopf():
                return
            q = queue.Queue(maxsize=64)
            with st.sperre:
                st.hoerer.add(q)
            try:
                while True:
                    try:
                        stueck = q.get(timeout=10)
                    except queue.Empty:
                        break
                    self.wfile.write(stueck)
            except (OSError, ValueError):
                pass
            finally:
                with st.sperre:
                    st.hoerer.discard(q)

    srv = ThreadingHTTPServer(("0.0.0.0", port), H)
    srv.daemon_threads = True
    print(f"Strom bereit: http://<zynthian>:{port}{PFAD}", flush=True)
    srv.serve_forever()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    was = argv[0] if argv else "suchen"
    if was == "strom":
        server(int(argv[1]) if len(argv) > 1 else PORT, argv[2] if len(argv) > 2 else LESEN)
    elif was == "suchen":
        print(json.dumps(suchen(), ensure_ascii=False))
    else:
        print(json.dumps({"fehler": "Unbekannter Befehl"}))


if __name__ == "__main__":
    main()
