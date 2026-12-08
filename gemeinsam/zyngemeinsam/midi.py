# -*- coding: utf-8 -*-
"""
zyngemeinsam.midi – EIN MIDI-Verteiler für alle Apps.

Bisher las jede App die DIN-Buchse (/dev/ttyAMA0) selbst und machte ihr eigenes Thru; ZynSimple hielt dafür
ttymidi an und startete es wieder (dj/zynsimple-din.sh). Mehrere Leser an derselben seriellen Buchse teilen sich die
Bytes zufällig – die Handpan-Noten kamen zerstückelt an. Der Verteiler löst das ab:

  Dienst zyngemeinsam-midi  besitzt die DIN-Buchse (als EINZIGER Leser) und hört USB-Geräte über den ALSA-Sequencer mit.
                            MIDI-Thru (DIN → DIN, weitere Wege aus kanaele.thru_regeln) passiert sofort im Lese-Faden,
                            ohne Umweg über einen Ton-Block.
  Zynthian                  bekommt die DIN-Buchse weiter über ttymidi – derselbe ttymidi mit denselben Optionen wie
                            mod-ttymidi, nur liest er statt /dev/ttyAMA0 eine Pseudo-Buchse (pty), die der Verteiler
                            füttert. Für die Zynthian-Oberfläche ändert sich nichts (JACK-Ports ttymidi:MIDI_in/_out).
  Apps                      melden sich über einen Unix-Datagramm-Socket an (Anmeldung, siehe unten) und bekommen nur,
                            was sie wollen (Quelle, Kanal, Art). Senden geht genauso („din“, „usb:<gerät>“, „zynthian“).

Warum Unix-Datagramme und keine benannten JACK-MIDI-Ports: sie liegen nicht im Ton-Graphen (ein hängender
Python-Client kann dort den Ton aller Programme reißen), kommen in Bruchteilen einer Millisekunde an statt erst im
nächsten JACK-Block, gehen nie verloren-und-hängen (voller Puffer = Nachricht verworfen und gezählt, nie warten),
und funktionieren auch, wenn JACK gerade neu startet.

Übergabe (Phase 1): Läuft eine App, die die Buchse noch selbst öffnet (Tekk-Maschine, Barden Beats, DJ-Pult), gibt der
Verteiler die Buchse frei – wie früher zynsimple-din.sh ttymidi anhielt. Apps, die sich mit „uebernimmt_din“ anmelden,
verhindern das. Öffnet trotzdem ein anderes Programm die Buchse, tritt der Verteiler sofort zurück (nie zwei Leser).

DIN-Buchse für eine App, die selbst liest (Verteiler aus): DinLeser (ein Leser mit Thru, Takt, Wiederöffnen, Absprache)
und die Bausteine din_baud_einstellen, Zerleger, thru_umschreiben, tty_benutzer/ttymidi_liest.

Für Apps:
    from zyngemeinsam import midi
    a = midi.Anmeldung("tekk", quellen=["din"], arten=["kanal", "takt"], kanaele=None)
    for quelle, zeit, daten in a.holen(): …        # nie blockierend; a.fd() für select
    a.senden("din", bytes([0x90, 60, 100]))

Befehle:  python3 -m zyngemeinsam.midi dienst | stand | schalten an|aus | senden ZIEL HEX | lauschen
"""
import errno
import json
import os
import re
import select
import shlex
import signal
import socket
import subprocess
import sys
import threading
import time

from . import kanaele

DIN = os.environ.get("ZG_DIN", "/dev/ttyAMA0")
SOCK = os.environ.get("ZG_MIDI_SOCK", "/tmp/zyngemeinsam-midi.sock")
STAND = os.environ.get("ZG_MIDI_STAND", "/tmp/zyngemeinsam-midi.json")
BOOT_KONFIG = os.environ.get("ZG_BOOT_KONFIG", "/boot/firmware/config.txt")
DIENST_ORDNER = os.environ.get("ZG_DIENST_ORDNER", "/sys/fs/cgroup/system.slice")
UEBERGABE = os.environ.get("ZG_DIN_APPS", "tekk-maschine imres-buehne zynsimple-dj").split()
TTYMIDI = os.environ.get("ZG_TTYMIDI", "")          # leer = Befehl aus mod-ttymidi.service übernehmen
SYSTEMCTL = os.environ.get("ZS_SYSTEMCTL", "systemctl")
RUECKFALL = os.environ.get("ZG_MIDI_RUECKFALL", "/run/zyngemeinsam-midi.rueckfall")
DIENST = "zyngemeinsam-midi.service"
ALTE_DIENSTE = ("mod-ttymidi.service", "zynsimple-din.service")

_LAENGE = {0x80: 2, 0x90: 2, 0xA0: 2, 0xB0: 2, 0xC0: 1, 0xD0: 1, 0xE0: 2}
TAKT_BYTES = (0xF8, 0xFA, 0xFB, 0xFC)


def log(*a):
    print(time.strftime("%F %T"), "MIDI-Verteiler:", *a, file=sys.stderr, flush=True)


# ---------------------------------------------------------------------------------------------------------
# Bausteine (auch einzeln für Apps)
# ---------------------------------------------------------------------------------------------------------
class Zerleger:
    """Rohe MIDI-Bytes → ganze Nachrichten. Echtzeit-Bytes (Clock, Start, Stop) kommen sofort einzeln heraus, auch
    mitten in einer Nachricht. Running Status wird aufgelöst: jede Nachricht kommt mit ihrem Statusbyte. SysEx und
    System-Common (Song-Position, MTC …) heben den Running Status auf und werden verworfen."""

    SYSTEM = {0xF1: 1, 0xF2: 2, 0xF3: 1}

    def __init__(self):
        self.status = 0
        self.daten = []
        self.sysex = False
        self.ueberspringen = 0

    def futter(self, roh):
        raus = []
        for b in roh:
            if b >= 0xF8:
                raus.append(bytes([b]))
            elif b & 0x80:
                self.sysex = b == 0xF0
                self.daten = []
                if b < 0xF0:
                    self.status, self.ueberspringen = b, 0
                else:
                    self.status, self.ueberspringen = 0, self.SYSTEM.get(b, 0)
            elif self.sysex:
                continue
            elif self.ueberspringen:
                self.ueberspringen -= 1
            elif self.status:
                self.daten.append(b)
                if len(self.daten) == _LAENGE[self.status & 0xF0]:
                    raus.append(bytes([self.status] + self.daten))
                    self.daten = []
        return raus


def kanal_nachricht(d):
    """Note an/aus, Aftertouch, CC, Programmwechsel, Pitchbend – was MIDI-Thru weitergibt"""
    return bool(d) and 0x80 <= d[0] <= 0xEF


def thru_umschreiben(d, rein=0, raus=0, offen=None):
    """Kanal-Filter und -Umschreiben. rein 0 = alle, 1–16 = nur dieser; raus 0 = wie gekommen, 1–16 = umschreiben.
    offen: {(kanal, note): kanal_raus} – das „Note aus“ nimmt denselben Weg wie sein „Note an“, auch wenn die Kanäle
    dazwischen umgestellt wurden (sonst hinge der Ton am Synth). → Nachricht oder None."""
    if not kanal_nachricht(d):
        return None
    st = d[0]
    typ, k = st & 0xF0, st & 0x0F
    note = typ in (0x80, 0x90) and len(d) >= 3
    if offen is not None and note and (typ == 0x80 or not d[2]):
        z = offen.pop((k, d[1]), None)
        if z is not None:
            return bytes(d) if z == k else bytes([typ | z]) + bytes(d[1:])
    if rein and k != rein - 1:
        return None
    z = raus - 1 if raus else k
    if offen is not None and note and typ == 0x90 and d[2]:
        if len(offen) > 512:
            offen.clear()
        offen[(k, d[1])] = z
    return bytes(d) if z == k else bytes([typ | z]) + bytes(d[1:])


def overlay_midi_uart(pfad=None):
    """Overlay midi-uart aktiv? True/False – None, wenn keine config.txt lesbar ist."""
    for p in ([pfad] if pfad else [BOOT_KONFIG, "/boot/config.txt"]):
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                return re.search(r"^\s*dtoverlay\s*=\s*midi-uart", f.read(), re.M) is not None
        except OSError:
            continue
    return None


def baud_31250(fd):
    """31250 Baud über termios2/BOTHER (stty und termios kennen die Zahl nicht) und nachlesen. → True nur, wenn die
    Schnittstelle danach wirklich 31250 meldet."""
    import fcntl
    import struct
    TCGETS2, TCSETS2, CBAUD, BOTHER = 0x802C542A, 0x402C542B, 0o010017, 0o010000
    st = struct.Struct("<4I B 19s 2I")
    try:
        roh = bytearray(st.size)
        fcntl.ioctl(fd, TCGETS2, roh)
        i, o, c, l_, line, cc, _, _ = st.unpack(bytes(roh))
        c = (c & ~CBAUD & ~(CBAUD << 16)) | BOTHER | (BOTHER << 16)
        fcntl.ioctl(fd, TCSETS2, st.pack(i, o, c, l_, line, cc, 31250, 31250))
        roh = bytearray(st.size)
        fcntl.ioctl(fd, TCGETS2, roh)
        w = st.unpack(bytes(roh))
        return w[6] == 31250 and w[7] == 31250
    except (OSError, struct.error):
        return False


def din_baud_einstellen(fd, konfig=None):
    """DIE eine Stelle für die Geschwindigkeit der DIN-Buchse (alle Apps sollen sie nutzen):
      • Overlay midi-uart in /boot/firmware/config.txt → 38400 einstellen (der Treiber macht daraus 31250 an der Buchse)
      • sonst echte 31250 über termios2/BOTHER – und nachlesen. Klappt das nicht, NIE still auf 38400 zurückfallen
        (ohne Overlay käme am Synth nur Kauderwelsch an): ok = False und ein Satz, der es sagt.
    Stellt außerdem roh/ohne Echo. → {"ok", "overlay", "baud", "text"}"""
    import termios
    import tty
    overlay = overlay_midi_uart(konfig)
    unbekannt = overlay is None
    if unbekannt:
        overlay = True                 # wie das Zynthian-Abbild (setzt das Overlay) – steht aber im Text
    try:
        tty.setraw(fd)
    except (termios.error, OSError):
        return {"ok": False, "overlay": overlay, "baud": "", "text": "keine serielle Schnittstelle"}
    if overlay:
        try:
            a = termios.tcgetattr(fd)
            a[4] = a[5] = termios.B38400
            termios.tcsetattr(fd, termios.TCSANOW, a)
            ok = termios.tcgetattr(fd)[4] == termios.B38400
        except (termios.error, OSError):
            ok = False
        text = "31250 Baud (Overlay midi-uart, eingestellt 38400)" if ok else "38400 ließ sich nicht einstellen!"
        if unbekannt:
            text += " · config.txt nicht lesbar – Overlay angenommen"
        return {"ok": ok, "overlay": True, "baud": "31250" if ok else "", "text": text}
    if baud_31250(fd):
        return {"ok": True, "overlay": False, "baud": "31250", "text": "31250 Baud (termios2)"}
    return {"ok": False, "overlay": False, "baud": "",
            "text": "FALSCHE Geschwindigkeit: 31250 Baud ließ sich nicht setzen (kein Overlay midi-uart) – MIDI an der "
                    "Buchse wäre Kauderwelsch"}


def buchse_einstellen(fd):
    """→ Text für die Anzeige (siehe din_baud_einstellen)"""
    return din_baud_einstellen(fd)["text"]


def tty_benutzer(pfad, ich=None, ausser=()):
    """Welche anderen Programme haben die Buchse offen? → [(pid, name)]"""
    ich = os.getpid() if ich is None else ich
    try:
        ziel = os.path.realpath(pfad)
    except OSError:
        return []
    erg = []
    try:
        pids = [int(p) for p in os.listdir("/proc") if p.isdigit()]
    except OSError:
        return []
    for pid in pids:
        if pid == ich or pid in ausser:
            continue
        try:
            for fd in os.listdir(f"/proc/{pid}/fd"):
                try:
                    if os.readlink(f"/proc/{pid}/fd/{fd}") == ziel:
                        with open(f"/proc/{pid}/comm", encoding="utf-8", errors="replace") as f:
                            erg.append((pid, f.read().strip() or str(pid)))
                        break
                except OSError:
                    continue
        except OSError:
            continue
    return erg


def dienst_aktiv(name):
    """Läuft ein systemd-Dienst? Billig: sein cgroup-Ordner existiert nur, solange er läuft (kein Prozess-Start)."""
    if not name.endswith(".service"):
        name += ".service"
    return os.path.isdir(os.path.join(DIENST_ORDNER, name))


def ttymidi_befehl(pty):
    """Den Befehl von mod-ttymidi übernehmen und nur die Buchse austauschen (gleiche Optionen, gleicher JACK-Name)."""
    if TTYMIDI:
        return [w.replace("{pty}", pty) for w in shlex.split(TTYMIDI)]
    argv = None
    try:
        r = subprocess.run([SYSTEMCTL, "show", "-p", "ExecStart", "--value", "mod-ttymidi.service"], capture_output=True,
                           text=True, timeout=5)
        m = re.search(r"argv\[\]=([^;]+)", r.stdout)
        if m:
            argv = shlex.split(m.group(1).strip())
    except Exception:
        pass
    if not argv:
        argv = ["ttymidi", "-s", "/dev/ttyAMA0", "-b", "38400"]
    raus, ersetzt = [], False
    for w in argv:
        if w.startswith("/dev/tty") or w.startswith("/dev/serial"):
            raus.append(pty)
            ersetzt = True
        else:
            raus.append(w)
    if not ersetzt:
        raus += ["-s", pty]
    return raus


def ttymidi_liest(pfad=None, ich=None):
    """Liest ein ANDERES Programm (meist ttymidi für die Zynthian-Oberfläche) die Buchse? → [(pid, name)] (leer = frei)"""
    return tty_benutzer(pfad or DIN, ich=ich)


class DinLeser(threading.Thread):
    """Die DIN-Buchse für eine App, die sie (bei ausgeschaltetem Verteiler) selbst liest – EIN Leser, alles drin:
      • Geschwindigkeit über din_baud_einstellen (Overlay → 38400 = 31250, sonst termios2 31250, nie still falsch)
      • ttymidi-Absprache: solange ein anderes Programm die Buchse offen hat (ttymidi des Mischpults), wird gewartet –
        nie zwei Leser (ZynSimple hält ttymidi an, sobald die App vorne ist)
      • Zerleger mit Running Status; Echtzeit-Bytes (Clock, Start, Stop) kommen sofort, auch mitten in einer Nachricht
      • Thru (DIN rein → DIN raus) mit Kanal-Filter und -Umschreiben, „Note aus“ nimmt immer den Weg seines „Note an“
      • Wiederöffnen: nach einem Lese-/Schreibfehler alle 2 s neu
      • Thru-Werte aus dem MIDI-Weg (midiweg.thru("din", "din")), neu gelesen, sobald sich die Datei ändert
        (oder fest: thru=(an, kanal_rein, kanal_raus))
    Rückrufe laufen im Lese-Faden (kurz halten!): bei_nachricht(m, t) für Kanal-Nachrichten, bei_takt(byte, t) für
    F8/FA/FB/FC. senden(bytes) aus jedem Faden (ganze Nachrichten, höchstens 20 ms Warten, nie in ein Thru hinein).
        leser = midi.DinLeser(bei_nachricht=…, bei_takt=…, melden=log); leser.start(); … leser.stop()"""

    def __init__(self, pfad=None, bei_nachricht=None, bei_takt=None, melden=None, thru=None, warten_auf_frei=True,
                 neu_oeffnen_s=2.0):
        super().__init__(daemon=True, name="din-leser")
        self.pfad = pfad or DIN
        self.bei_nachricht, self.bei_takt = bei_nachricht, bei_takt
        self.melden = melden or (lambda *a: None)
        self.thru_fest = thru
        self.warten_auf_frei = warten_auf_frei
        self.neu_oeffnen_s = neu_oeffnen_s
        self.lauf = True
        self.fd = None
        self.baud = {}
        self.zustand = "noch nicht offen"
        self.thru_n = self.rein_n = self.raus_n = self.verloren = 0
        self.zuletzt_thru = 0.0
        self._offen = {}                    # (kanal, note) → kanal raus  (Note aus folgt Note an)
        self._sperre = threading.Lock()
        self._weg_nr = None
        self._thru = (True, 0, 0)
        self._takt_durch = bool(thru[3]) if thru is not None and len(thru) > 3 else False   # aus dem MIDI-Weg (thru_werte)
        self.takt_n = 0                     # durchgereichte Takt-Bytes

    # ---- Thru-Werte ----
    def thru_werte(self):
        if self.thru_fest is not None:
            return tuple(self.thru_fest)[:3]
        try:
            from . import midiweg
            n = midiweg.stand_nr()
            if n != self._weg_nr:
                self._weg_nr = n
                t = midiweg.thru("din", "din")
                self._thru = (t["an"], t["kanal_rein"], t["kanal_raus"])
                self._takt_durch = bool(midiweg.takt_durch())
        except Exception:
            pass
        return self._thru

    # ---- Buchse ----
    def oeffnen(self):
        if self.warten_auf_frei and self.pfad.startswith("/dev/"):
            andere = ttymidi_liest(self.pfad)
            if andere:
                self.zustand = "wartet (liest gerade: " + ", ".join(n for _, n in andere) + ")"
                return False
        try:
            fd = os.open(self.pfad, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        except OSError as e:
            self.zustand = f"geht nicht ({e.strerror})"
            return False
        self.baud = din_baud_einstellen(fd)
        if not self.baud["ok"]:
            self.melden("DIN-Buchse: " + self.baud["text"])
        self.fd = fd
        self.zustand = "offen · " + self.baud.get("text", "")
        self.melden(f"DIN-Buchse offen: {self.pfad} ({self.baud.get('text', '')})")
        return True

    def schliessen(self, grund=""):
        fd, self.fd = self.fd, None
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
            if grund:
                self.melden(f"DIN-Buchse zu: {grund}")
        self.zustand = grund or "zu"

    def senden(self, b):
        """Eine ganze Nachricht an den DIN-Ausgang (aus jedem Faden). → True, wenn geschrieben."""
        if not self._schreiben(b):
            return False
        self.raus_n += 1
        try:
            from . import midiweg
            midiweg.gesendet("din", b)
        except Exception:
            pass
        return True

    def _schreiben(self, b):
        """Bytes unter der Sperre an die Buchse – ohne Zähler und Lämpchen (auch für den durchgereichten Takt, 24 Bytes
        je Viertel; Apps überschreiben senden() zum Mitzählen, darum hier getrennt)."""
        fd = self.fd
        if fd is None or not b:
            return False
        with self._sperre:
            rest, frist = memoryview(bytes(b)), time.monotonic() + 0.02
            try:
                while rest:
                    try:
                        n = os.write(fd, rest)
                        rest = rest[n:]
                    except BlockingIOError:
                        if time.monotonic() > frist:
                            self.verloren += 1
                            return False
                        time.sleep(0.0003)
            except OSError as e:
                self.schliessen(f"Schreibfehler ({e}) – wird neu geöffnet")
                return False
        return True

    # ---- Lesen ----
    def verarbeiten(self, roh, t=None, zerleger=None):
        """Rohe Bytes → Rückrufe + Thru (auch für Tests ohne Buchse)."""
        t = time.time() if t is None else t
        z = zerleger or self._zerleger
        an, rein, raus = self.thru_werte()
        try:
            from . import midiweg
        except Exception:
            midiweg = None
        for m in z.futter(roh):
            s = m[0]
            if s >= 0xF8:
                if midiweg is not None:
                    midiweg.aktivitaet("din", m, t)
                if self._takt_durch and s in TAKT_BYTES and self._schreiben(m):
                    self.takt_n += 1            # Takt durchreichen: wie eine Thru-Buchse (midiweg.takt_durch)
                if self.bei_takt:
                    try:
                        self.bei_takt(s, t)
                    except Exception:
                        pass
                continue
            self.rein_n += 1
            if midiweg is not None:
                midiweg.aktivitaet("din", m, t)
            if an:
                w = thru_umschreiben(m, rein, raus, self._offen)
                if w is not None and self.senden(w):
                    self.thru_n += 1
                    self.zuletzt_thru = t
            if self.bei_nachricht:
                try:
                    self.bei_nachricht(m, t)
                except Exception:
                    pass

    def run(self):
        self._zerleger = Zerleger()
        while self.lauf:
            if self.fd is None:
                if not self.oeffnen():
                    time.sleep(self.neu_oeffnen_s)
                    continue
                self._zerleger = Zerleger()
            try:
                r, _, _ = select.select([self.fd], [], [], 0.5)
                if not r:
                    continue
                roh = os.read(self.fd, 512)
            except BlockingIOError:
                continue
            except (OSError, ValueError, TypeError) as e:
                if self.lauf:
                    self.schliessen(f"Lesefehler ({e}) – wird neu geöffnet")
                    time.sleep(self.neu_oeffnen_s)
                continue
            if roh:
                self.verarbeiten(roh)

    def stop(self):
        self.lauf = False
        self.schliessen("beendet")

    def stand(self):
        return {"zustand": self.zustand, "offen": self.fd is not None, "baud": self.baud.get("text", ""),
                "thru": self.thru_werte(), "thru_n": self.thru_n, "rein_n": self.rein_n, "raus_n": self.raus_n,
                "verloren": self.verloren, "zuletzt_thru": self.zuletzt_thru}


# ---------------------------------------------------------------------------------------------------------
# Der Verteiler (Dienst)
# ---------------------------------------------------------------------------------------------------------
class Abo:
    """eine angemeldete App"""
    __slots__ = ("pfad", "name", "quellen", "arten", "kanaele", "uebernimmt_din", "n", "verloren", "seit")

    def __init__(self, pfad, d):
        self.pfad = pfad
        self.name = str(d.get("name") or os.path.basename(pfad))[:40]
        q = d.get("quellen")
        self.quellen = None if not q else [str(x) for x in q]
        a = d.get("arten")
        self.arten = set(a) if a else {"kanal", "takt"}
        k = d.get("kanaele")
        self.kanaele = k if k == "einstellung" else (None if not k else {int(x) for x in k if 1 <= int(x) <= 16})
        self.uebernimmt_din = bool(d.get("uebernimmt_din"))
        self.n = self.verloren = 0
        self.seit = time.time()

    def will_quelle(self, quelle):
        if self.quellen is None:
            return True
        for q in self.quellen:
            if q == quelle or (q.endswith("*") and quelle.startswith(q[:-1])):
                return True
        return False

    def will(self, quelle, m, eingang_kanal):
        if not self.will_quelle(quelle):
            return False
        s = m[0]
        if s >= 0xF8:
            return "takt" in self.arten and s in TAKT_BYTES
        if s >= 0xF0:
            return "system" in self.arten
        if "kanal" not in self.arten:
            return False
        if self.kanaele is None:
            return True
        if self.kanaele == "einstellung":
            k = eingang_kanal(quelle)
            return not k or (s & 0x0F) == k - 1
        return (s & 0x0F) + 1 in self.kanaele


class Verteiler:
    def __init__(self, din=None, sock=None, stand=None, dienste=None, ttymidi=True, alsa=None, bericht=log):
        self.din_pfad = din or DIN
        self.sock_pfad = sock or SOCK
        self.stand_pfad = stand or STAND
        self.dienste = UEBERGABE if dienste is None else list(dienste)
        self.mit_ttymidi = ttymidi
        self.mit_alsa = alsa if alsa is not None else os.environ.get("ZG_ALSA", "1") != "0"
        self.melden = bericht
        self.laeuft = True
        self.din_fd = None
        self.din_status = "noch nicht geöffnet"
        self.din_baud = ""
        self.din_baud_ok = None
        self.abgegeben_an = ""
        self.pty_master = self.pty_slave = None
        self.pty_name = ""
        self.tty_proc = None
        self.tty_naechst = 0.0
        self.tty_pause = 2.0
        self.alsa = None
        self.alsa_fds = []
        self.alsa_liste = None
        self.alsa_suche = 0.0
        self.abos = {}
        self.zerleger = {}
        self.pty_zerleger = Zerleger()
        self.regeln = []
        self.offen = []
        self.konf = {}
        self.konf_zeit = None
        self.quellen = {}               # quelle → {"zuletzt", "noten", "n", "clock_zuletzt", "bpm"}
        self.clock_vorher = {}
        self.thru_n = 0
        self.din_aus_n = 0
        self.verloren = 0
        self.fehler = ""
        self.stand_alt = None
        self.stand_zeit = 0.0
        self.pruef_zeit = 0.0
        self.benutzer_zeit = 0.0
        self.ttymidi_stopp_zeit = 0.0
        self.s = None

    # ---- Konfiguration ----
    def konf_laden(self, erzwingen=False):
        from . import midiweg
        mt = midiweg.stand_nr()
        if not erzwingen and mt == self.konf_zeit:
            return
        self.konf_zeit = mt
        self.konf = kanaele.laden()
        self.regeln = kanaele.thru_regeln(self.konf)
        try:
            from . import midiweg
            self.weg = midiweg.lesen()
        except Exception:
            self.weg = None
        self.offen = [{} for _ in self.regeln]
        self.melden("Thru-Wege: " + (", ".join(f"{r['von']}→{r['nach']} (Kanal {r['kanal_rein'] or 'alle'}→"
                                                 f"{r['kanal_raus'] or 'wie gekommen'})" for r in self.regeln) or "keine"))

    def eingang_kanal(self, quelle):
        try:
            k = int(self.konf.get("eingang", {}).get(quelle, 0) or 0)
        except (TypeError, ValueError):
            return 0
        return k if 1 <= k <= 16 else 0

    # ---- DIN-Buchse ----
    def din_oeffnen(self):
        if not os.path.exists(self.din_pfad):
            self.din_status = "keine Buchse"
            return False
        andere = tty_benutzer(self.din_pfad, ausser=self._eigene_pids())
        if andere:
            self._fremde_behandeln(andere)
            return False
        try:
            fd = os.open(self.din_pfad, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        except OSError as e:
            self.din_status = "belegt" if e.errno == errno.EBUSY else f"geht nicht ({e.strerror})"
            return False
        b = din_baud_einstellen(fd)
        self.din_baud, self.din_baud_ok = b["text"], b["ok"]
        if not b["ok"]:
            self.fehler = b["text"]
        try:
            import fcntl
            import termios
            fcntl.ioctl(fd, termios.TIOCEXCL)        # weitere Öffner (ohne Root-Rechte) bekommen „belegt“
        except Exception:
            pass
        self.din_fd = fd
        self.zerleger["din"] = Zerleger()
        self.din_status = "direkt"
        self.abgegeben_an = ""
        self.melden(f"DIN-Buchse geöffnet: {self.din_pfad}, {self.din_baud}")
        if self.mit_ttymidi:
            self.ttymidi_starten()
        return True

    def din_schliessen(self, grund):
        fd, self.din_fd = self.din_fd, None
        if fd is not None:
            try:
                import fcntl
                import termios
                fcntl.ioctl(fd, termios.TIOCNXCL)    # „exklusiv“ wieder lösen – sonst bekäme auch die App vorne „belegt“
            except Exception:
                pass
            try:
                os.close(fd)
            except OSError:
                pass
            self.melden(f"DIN-Buchse freigegeben: {grund}")
        self.ttymidi_stoppen()
        self.din_status = grund

    def din_senden(self, b):
        """eine ganze Nachricht an den DIN-Ausgang; nie länger als 20 ms warten (31250 Baud = 3 Byte in 1 ms)"""
        fd = self.din_fd
        if fd is None:
            return False
        rest, frist = memoryview(bytes(b)), time.monotonic() + 0.02
        try:
            while rest:
                try:
                    n = os.write(fd, rest)
                    rest = rest[n:]
                except BlockingIOError:
                    if time.monotonic() > frist:
                        self.verloren += 1
                        return False
                    time.sleep(0.0003)
        except OSError as e:
            self.fehler = f"Schreibfehler DIN: {e}"
            self.din_schliessen("geht nicht (Schreibfehler)")
            return False
        self.din_aus_n += 1
        return True

    def _eigene_pids(self):
        p = self.tty_proc
        return (p.pid,) if p is not None and p.poll() is None else ()

    def _fremde_behandeln(self, andere):
        namen = ", ".join(n for _, n in andere)
        if all(n == "ttymidi" for _, n in andere) and not self._uebergabe_wer():
            # der Zynthian-Dienst wurde (von irgendwem) wieder gestartet: anhalten – die Buchse gehört dem Verteiler
            if time.monotonic() - self.ttymidi_stopp_zeit > 10:
                self.ttymidi_stopp_zeit = time.monotonic()
                self.melden("mod-ttymidi liest die Buchse – wird angehalten (der Verteiler gibt sie an ttymidi weiter)")
                try:
                    subprocess.Popen([SYSTEMCTL, "stop", "--no-block", "mod-ttymidi.service"], stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
                except OSError:
                    pass
        if self.din_fd is not None:
            self.din_schliessen(f"abgegeben (liest gerade: {namen})")
        self.din_status = f"abgegeben (liest gerade: {namen})"
        self.abgegeben_an = namen

    # ---- ttymidi an der Pseudo-Buchse: Zynthian bekommt DIN wie bisher ----
    def ttymidi_starten(self):
        if self.tty_proc is not None and self.tty_proc.poll() is None:
            return
        if time.monotonic() < self.tty_naechst:
            return
        if self.pty_master is None:
            import tty
            m, s = os.openpty()
            tty.setraw(s)
            os.set_blocking(m, False)
            self.pty_master, self.pty_slave, self.pty_name = m, s, os.ttyname(s)
        befehl = ttymidi_befehl(self.pty_name)
        try:
            self.tty_proc = subprocess.Popen(befehl, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                             stderr=subprocess.DEVNULL, start_new_session=True)
            self.melden("ttymidi für Zynthian: " + " ".join(befehl))
        except OSError as e:
            self.tty_proc = None
            self.fehler = f"ttymidi startet nicht: {e}"
            self.tty_naechst = time.monotonic() + self.tty_pause
            self.tty_pause = min(30.0, self.tty_pause * 2)

    def ttymidi_stoppen(self):
        p, self.tty_proc = self.tty_proc, None
        if p is not None and p.poll() is None:
            try:
                p.terminate()
                p.wait(timeout=2)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass

    def _ttymidi_pflegen(self):
        p = self.tty_proc
        if self.din_fd is None or not self.mit_ttymidi:
            return
        if p is not None and p.poll() is not None:
            self.melden(f"ttymidi beendet (Rückgabe {p.returncode}) – startet neu")
            self.tty_proc = None
            self.tty_naechst = time.monotonic() + self.tty_pause
            self.tty_pause = min(30.0, self.tty_pause * 2)
        elif p is not None:
            self.tty_pause = 2.0
        if self.tty_proc is None:
            self.ttymidi_starten()

    # ---- Übergabe an Apps, die die Buchse noch selbst öffnen ----
    def _uebergabe_wer(self):
        if any(a.uebernimmt_din for a in self.abos.values()):
            return ""
        for d in self.dienste:
            if dienst_aktiv(d):
                return d
        return ""

    def pruefen(self):
        jetzt = time.monotonic()
        self.konf_laden()
        wer = self._uebergabe_wer()
        if wer:
            if self.din_fd is not None:
                self.din_schliessen(f"abgegeben an {wer}")
            self.din_status, self.abgegeben_an = f"abgegeben an {wer}", wer
            # wie früher zynsimple-din.sh: solange die App vorne die Buchse selbst liest, darf ttymidi nicht mitlesen
            if dienst_aktiv("mod-ttymidi") and jetzt - self.ttymidi_stopp_zeit > 10:
                self.ttymidi_stopp_zeit = jetzt
                self.melden(f"mod-ttymidi wird angehalten – die Buchse gehört gerade {wer}")
                try:
                    subprocess.Popen([SYSTEMCTL, "stop", "--no-block", "mod-ttymidi.service"], stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
                except OSError:
                    pass
        elif self.din_fd is None:
            if jetzt - self.benutzer_zeit > 1.0 or not self.abgegeben_an:
                self.benutzer_zeit = jetzt
                self.din_oeffnen()
        elif jetzt - self.benutzer_zeit > 2.0:
            self.benutzer_zeit = jetzt
            andere = tty_benutzer(self.din_pfad, ausser=self._eigene_pids())
            if andere:
                self._fremde_behandeln(andere)
        self._ttymidi_pflegen()
        self._alsa_pflegen()

    # ---- USB (ALSA) – nur, solange es jemand braucht ----
    def _usb_gebraucht(self):
        if any(r["von"].startswith("usb") or r["nach"].startswith("usb") for r in self.regeln):
            return True
        return any(a.quellen is None or any(q.startswith("usb") for q in a.quellen) for a in self.abos.values())

    def _alsa_pflegen(self):
        if not self.mit_alsa:
            return
        if not self._usb_gebraucht():
            if self.alsa is not None:
                self.alsa.schliessen()
                self.alsa, self.alsa_fds = None, []
                self.melden("USB-Mithören aus (niemand braucht es)")
            return
        if self.alsa is None:
            try:
                from .midi_alsa import AlsaSeq
                self.alsa = AlsaSeq()
                self.alsa_fds = self.alsa.fds()
                self.melden("USB-Mithören an (ALSA-Sequencer)")
            except Exception as e:
                self.mit_alsa = False
                self.fehler = f"USB über ALSA geht nicht: {e}"
                self.melden(self.fehler)
                return
        if self.alsa_liste is not None:
            ein, aus = self.alsa_liste
            self.alsa_liste = None
            try:
                self.alsa.abgleichen(ein, aus)
            except Exception as e:
                self.fehler = f"USB: {e}"
        if time.monotonic() - self.alsa_suche > 5:
            self.alsa_suche = time.monotonic()

            def suchen():
                from .midi_alsa import geraete_liste
                self.alsa_liste = (geraete_liste("i"), geraete_liste("o"))
            threading.Thread(target=suchen, daemon=True, name="usb-suche").start()

    # ---- Nachrichten ----
    def ereignis(self, quelle, m, t=None):
        t = time.time() if t is None else t
        q = self.quellen.get(quelle)
        if q is None:
            q = self.quellen[quelle] = {"zuletzt": 0.0, "noten": 0.0, "n": 0, "clock_zuletzt": 0.0, "bpm": 0.0}
        s = m[0]
        if s == 0xF8:
            vor = self.clock_vorher.get(quelle)
            self.clock_vorher[quelle] = t
            q["clock_zuletzt"] = t
            if vor and 0.004 < t - vor < 0.2:
                bpm = 60.0 / ((t - vor) * 24)
                q["bpm"] = bpm if not q["bpm"] else q["bpm"] * 0.9 + bpm * 0.1
        else:
            q["zuletzt"] = t
            q["n"] += 1
            if s & 0xF0 == 0x90 and len(m) > 2 and m[2]:
                q["noten"] = t
        for i, r in enumerate(self.regeln):
            if r["von"] != quelle and not (r["von"].endswith("*") and quelle.startswith(r["von"][:-1])):
                continue
            if s >= 0xF8:
                w = m if r.get("takt") and s in TAKT_BYTES else None
            elif r.get("nur_takt"):
                w = None
            else:
                w = thru_umschreiben(m, r["kanal_rein"], r["kanal_raus"], self.offen[i])
            if w is not None and self.senden(r["nach"], w):
                self.thru_n += 1
        if self.abos:
            text = f"M {quelle} {t:.6f} {m.hex()}".encode()
            for pfad, a in list(self.abos.items()):
                if a.will(quelle, m, self.eingang_kanal):
                    self._an_app(a, text)

    def _an_app(self, a, text):
        try:
            self.s.sendto(text, a.pfad)
            a.n += 1
        except BlockingIOError:
            a.verloren += 1
            self.verloren += 1
        except (FileNotFoundError, ConnectionRefusedError):
            self.abos.pop(a.pfad, None)
            self.melden(f"App „{a.name}“ ist weg – abgemeldet")
        except OSError:
            a.verloren += 1

    def senden(self, ziel, b):
        if ziel == "din":
            return self.din_senden(b)
        if ziel == "zynthian":
            if self.pty_master is None or self.tty_proc is None:
                return False
            try:
                os.write(self.pty_master, b)
                return True
            except OSError:
                return False
        if ziel.startswith("usb:") and self.alsa is not None:
            try:
                return self.alsa.senden(ziel, b)
            except Exception:
                return False
        return False

    def befehl(self, roh):
        try:
            text = roh.decode("utf-8", "replace").strip()
        except Exception:
            return
        teile = text.split(" ", 2)
        art = teile[0]
        if art == "ANMELDEN" and len(teile) >= 2:
            try:
                d = json.loads(teile[2]) if len(teile) > 2 else {}
            except ValueError:
                d = {}
            neu = teile[1] not in self.abos
            self.abos[teile[1]] = Abo(teile[1], d)
            if neu:
                self.melden(f"App „{self.abos[teile[1]].name}“ angemeldet")
            self.pruef_zeit = 0.0
        elif art == "ABMELDEN" and len(teile) >= 2:
            a = self.abos.pop(teile[1], None)
            if a:
                self.melden(f"App „{a.name}“ abgemeldet")
        elif art == "SENDEN" and len(teile) == 3:
            try:
                b = bytes.fromhex(teile[2])
            except ValueError:
                return
            for m in Zerleger().futter(b):
                self.senden(teile[1], m)
        elif art == "STAND" and len(teile) >= 2:
            try:
                self.s.sendto(json.dumps(self.stand()).encode(), teile[1])
            except OSError:
                pass
        elif art == "NEU":
            self.konf_laden(erzwingen=True)

    def stand(self):
        jetzt = time.time()
        takt = self.konf.get("takt_quelle", "auto") if self.konf else "auto"
        if takt in ("auto", "", None):
            mit = [(q["clock_zuletzt"], n) for n, q in self.quellen.items() if jetzt - q["clock_zuletzt"] < 2]
            takt = max(mit)[1] if mit else ""
        q_ = {n: {"zuletzt": q["zuletzt"], "noten": q["noten"], "clock": q["clock_zuletzt"],
                  "vor": round(jetzt - q["zuletzt"], 2) if q["zuletzt"] else None,
                  "noten_vor": round(jetzt - q["noten"], 2) if q["noten"] else None, "n": q["n"],
                  "clock_vor": round(jetzt - q["clock_zuletzt"], 2) if q["clock_zuletzt"] else None,
                  "bpm": round(q["bpm"], 1)} for n, q in self.quellen.items()}
        return {"pid": os.getpid(), "zeit": jetzt, "din": self.din_status, "din_offen": self.din_fd is not None,
                "baud": self.din_baud, "baud_ok": self.din_baud_ok, "ttymidi": self.tty_proc is not None and self.tty_proc.poll() is None,
                "pty": self.pty_name, "usb": self.alsa is not None, "quellen": q_, "takt_quelle": takt,
                "bpm": q_.get(takt, {}).get("bpm", 0) if takt else 0,
                "apps": [{"name": a.name, "n": a.n, "verloren": a.verloren, "uebernimmt_din": a.uebernimmt_din}
                         for a in self.abos.values()],
                "thru_n": self.thru_n, "din_aus_n": self.din_aus_n, "verloren": self.verloren, "fehler": self.fehler,
                "regeln": self.regeln, "api": 1}

    def stand_schreiben(self, erzwingen=False):
        jetzt = time.monotonic()
        if not erzwingen and jetzt - self.stand_zeit < 1.0:
            return
        s = self.stand()
        kern = {k: v for k, v in s.items() if k != "zeit"}
        kern["quellen"] = {n: (q["zuletzt"], q["noten"], q["clock"], q["n"]) for n, q in s["quellen"].items()}
        if not erzwingen and kern == self.stand_alt and jetzt - self.stand_zeit < 5.0:
            return
        self.stand_alt, self.stand_zeit = kern, jetzt
        try:
            tmp = self.stand_pfad + ".neu"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(s, f)
            os.replace(tmp, self.stand_pfad)
        except OSError:
            pass

    # ---- Hauptschleife: ein Faden, select über alles ----
    def lauf(self):
        try:
            os.remove(self.sock_pfad)
        except OSError:
            pass
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.s.bind(self.sock_pfad)
        os.chmod(self.sock_pfad, 0o666)
        self.s.setblocking(False)
        self.konf_laden(erzwingen=True)
        self.melden(f"läuft (Socket {self.sock_pfad}, Buchse {self.din_pfad})")
        try:
            while self.laeuft:
                if time.monotonic() - self.pruef_zeit > 0.5:
                    self.pruef_zeit = time.monotonic()
                    self.pruefen()
                fds = [self.s]
                if self.din_fd is not None:
                    fds.append(self.din_fd)
                if self.pty_master is not None:
                    fds.append(self.pty_master)
                fds += self.alsa_fds if self.alsa is not None else []
                try:
                    r, _, _ = select.select(fds, [], [], 0.25)
                except (OSError, ValueError):
                    time.sleep(0.05)
                    continue
                for fd in r:
                    if fd is self.s:
                        for _ in range(64):
                            try:
                                self.befehl(self.s.recv(4096))
                            except (BlockingIOError, InterruptedError):
                                break
                            except OSError:
                                break
                    elif fd == self.din_fd:
                        self._din_lesen()
                    elif fd == self.pty_master:
                        self._pty_lesen()
                    elif self.alsa is not None:
                        t = time.time()
                        try:
                            for quelle, m in self.alsa.lesen():
                                self.ereignis(quelle, m, t)
                        except Exception as e:
                            self.fehler = f"USB lesen: {e}"
                self.stand_schreiben()
        finally:
            self.ende()

    def _din_lesen(self):
        try:
            roh = os.read(self.din_fd, 512)
        except BlockingIOError:
            return
        except OSError as e:
            self.fehler = f"Lesefehler DIN: {e}"
            self.din_schliessen("geht nicht (Lesefehler) – wird neu geöffnet")
            return
        if not roh:
            return
        t = time.time()
        if self.pty_master is not None and self.tty_proc is not None:
            try:
                os.write(self.pty_master, roh)          # Zynthian (ttymidi) bekommt die Bytes unverändert
            except OSError:
                pass
        for m in self.zerleger["din"].futter(roh):
            self.ereignis("din", m, t)

    def _pty_lesen(self):
        """was Zynthian über ttymidi an den DIN-Ausgang schickt – nur ganze Nachrichten (nie mitten in ein Thru)"""
        try:
            roh = os.read(self.pty_master, 512)
        except (BlockingIOError, OSError):
            return
        for m in self.pty_zerleger.futter(roh):
            self.din_senden(m)

    def ende(self):
        self.laeuft = False
        self.ttymidi_stoppen()
        if self.din_fd is not None:
            self.din_schliessen("Verteiler beendet")
        if self.alsa is not None:
            self.alsa.schliessen()
            self.alsa = None
        for fd in (self.pty_master, self.pty_slave):
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
        self.pty_master = self.pty_slave = None
        try:
            os.remove(self.sock_pfad)
        except OSError:
            pass
        try:
            self.stand_schreiben(erzwingen=True)
        except Exception:
            pass


# ---------------------------------------------------------------------------------------------------------
# Für Apps: anmelden, empfangen, senden
# ---------------------------------------------------------------------------------------------------------
class Anmeldung:
    """Anmeldung einer App beim Verteiler. Nie blockierend: holen() liefert, was da ist; fd() für select.
      quellen  None = alle · ["din", "usb:*", "usb:arturia-beatstep-pro"]
      arten    {"kanal", "takt", "system"} (Vorgabe kanal + takt)
      kanaele  None = alle · [1, 5] · "einstellung" (Eingangs-Kanal je Quelle aus kanaele)
      uebernimmt_din  True = die App liest die DIN-Buchse NICHT selbst (Verteiler behält sie)
    Läuft der Verteiler nicht, passiert nichts (da() = False) – die App nimmt dann ihren eigenen Weg."""

    def __init__(self, name, quellen=None, arten=None, kanaele=None, uebernimmt_din=False, sock=None, eigen=None):
        self.ziel = sock or SOCK
        self.pfad = eigen or f"/tmp/zyngemeinsam-{re.sub(r'[^a-z0-9]+', '-', name.lower())}-{os.getpid()}.sock"
        self.wunsch = {"name": name, "quellen": quellen, "arten": sorted(arten) if arten else None, "kanaele": kanaele,
                       "uebernimmt_din": uebernimmt_din}
        try:
            os.remove(self.pfad)
        except OSError:
            pass
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.s.bind(self.pfad)
        self.s.setblocking(False)
        try:
            self.s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 18)
        except OSError:
            pass
        self.angemeldet = 0.0
        self.anmelden()

    def _an(self, text):
        try:
            self.s.sendto(text.encode(), self.ziel)
            return True
        except OSError:
            return False

    def anmelden(self):
        """(erneut) anmelden – nach einem Neustart des Verteilers einfach nochmal aufrufen (holen() tut das alle 5 s)"""
        ok = self._an(f"ANMELDEN {self.pfad} {json.dumps(self.wunsch)}")
        self.angemeldet = time.monotonic()
        return ok

    def da(self):
        return os.path.exists(self.ziel)

    def fd(self):
        return self.s.fileno()

    def holen(self, hoechstens=512):
        """→ [(quelle, zeit, bytes)] – zeit = time.time() beim Eintreffen am Verteiler"""
        if time.monotonic() - self.angemeldet > 5:
            self.anmelden()
        erg = []
        for _ in range(hoechstens):
            try:
                d = self.s.recv(2048)
            except (BlockingIOError, InterruptedError):
                break
            except OSError:
                break
            t = d.split(b" ")
            if len(t) == 4 and t[0] == b"M":
                try:
                    erg.append((t[1].decode(), float(t[2]), bytes.fromhex(t[3].decode())))
                except ValueError:
                    pass
        return erg

    def senden(self, ziel, daten):
        return self._an(f"SENDEN {ziel} {bytes(daten).hex()}")

    def stand(self, warten=0.5):
        """Stand des Verteilers (dict) oder None. Wartet höchstens `warten` s – nur aus Hintergrund-Fäden aufrufen;
        die Oberfläche liest besser stand_lesen() (Datei)."""
        alt = []
        if not self._an(f"STAND {self.pfad}"):
            return None
        ende = time.monotonic() + warten
        while time.monotonic() < ende:
            r, _, _ = select.select([self.s], [], [], max(0.0, ende - time.monotonic()))
            if not r:
                break
            try:
                d = self.s.recv(65536)
            except OSError:
                break
            if d[:1] == b"{":
                try:
                    return json.loads(d)
                except ValueError:
                    return None
            alt.append(d)
        return None

    def ende(self):
        self._an(f"ABMELDEN {self.pfad}")
        try:
            self.s.close()
        except OSError:
            pass
        try:
            os.remove(self.pfad)
        except OSError:
            pass


def stand_lesen(pfad=None, alter=10.0):
    """Stand aus der Datei, die der Verteiler jede Sekunde schreibt (nie blockierend). None = läuft nicht."""
    try:
        with open(pfad or STAND, encoding="utf-8") as f:
            s = json.load(f)
    except (OSError, ValueError):
        return None
    if time.time() - float(s.get("zeit", 0)) > alter:
        return None
    return s


def verteiler_an():
    """Ist der Verteiler eingeschaltet (Einstellung) UND läuft er (Stand frisch)?"""
    return bool(kanaele.laden().get("midi_verteiler")) and stand_lesen() is not None


def rueckfall_aktiv():
    try:
        with open(RUECKFALL, encoding="utf-8") as f:
            return f.read().strip() or "Rückfall"
    except OSError:
        return ""


def verteiler_schalten(an):
    """Verteiler ein/aus: Einstellung speichern und Dienste umstellen. Läuft Sekunden – nur im Hintergrund aufrufen.
    an:  zynsimple-din + mod-ttymidi anhalten (der Verteiler startet ttymidi an der Pseudo-Buchse selbst), Verteiler an.
    aus: Verteiler aus, alter Weg (mod-ttymidi + zynsimple-din) wieder an.  → Satz für die Anzeige"""
    kanaele.speichern(midi_verteiler=bool(an))
    try:
        os.remove(RUECKFALL)
    except OSError:
        pass

    def sc(*args):
        try:
            return subprocess.run([SYSTEMCTL] + list(args), capture_output=True, timeout=20).returncode
        except Exception:
            return 1
    if an:
        sc("disable", "zynsimple-din.service")
        sc("stop", *ALTE_DIENSTE)
        sc("enable", DIENST)
        ok = sc("restart", DIENST) == 0
        return "Gemeinsamer MIDI-Verteiler ist an" if ok else "MIDI-Verteiler startet nicht – alter Weg bleibt"
    sc("disable", DIENST)
    sc("stop", DIENST)
    sc("enable", "zynsimple-din.service")
    sc("start", *ALTE_DIENSTE)
    return "MIDI-Verteiler aus – bisheriger Weg (ttymidi + DIN-Thru) ist wieder an"


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    befehl = argv[0] if argv else "stand"
    if befehl == "dienst":
        v = Verteiler()

        def stopp(*_):
            v.laeuft = False
        signal.signal(signal.SIGTERM, stopp)
        signal.signal(signal.SIGINT, stopp)
        try:
            import ctypes
            ctypes.CDLL(None).prctl(15, b"zg-midi", 0, 0, 0)      # Prozessname für ps/Wache
        except Exception:
            pass
        v.lauf()
        return 0
    if befehl == "stand":
        print(json.dumps(stand_lesen() or {"laeuft": False}, ensure_ascii=False))
        return 0
    if befehl == "schalten" and len(argv) > 1:
        print(verteiler_schalten(argv[1] in ("an", "1", "true", "ein")))
        return 0
    if befehl == "senden" and len(argv) > 2:
        a = Anmeldung("senden")
        a.senden(argv[1], bytes.fromhex(argv[2]))
        a.ende()
        return 0
    if befehl == "lauschen":
        a = Anmeldung("lauschen", quellen=None, arten=["kanal", "takt"])
        try:
            while True:
                select.select([a.fd()], [], [], 1.0)
                for q, t, d in a.holen():
                    print(f"{t:.3f} {q} {d.hex()}", flush=True)
        except KeyboardInterrupt:
            a.ende()
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
