# -*- coding: utf-8 -*-
"""
zyngemeinsam.midi_alsa – USB-MIDI-Geräte über den ALSA-Sequencer mithören und beschicken (für den MIDI-Verteiler).

Warum ALSA und nicht ein JACK-Client: ein Python-Client im JACK-Ton-Graphen muss jeden Block pünktlich antworten,
sonst gibt es für ALLE Programme einen Aussetzer. Der Sequencer ist ein ganz normaler Dateideskriptor, den der
Verteiler in seiner select-Schleife mitliest – kein Echtzeit-Rückruf, keine Gefahr für den Ton. Ein Port darf beliebig
viele Abonnenten haben: Zynthian (über a2j) bekommt alles wie bisher.

Nie an einen Ausgang senden, an dem nichts hängt: Ziele sind nur echte Geräte, nie die USB-Buchse „Zynthian als
MIDI-Gerät am Rechner“ (f_midi/gadget) – das ließ früher den Ton-Server nach 699 s stehen.
"""
import ctypes
import re
import subprocess

AUSSCHLUSS = re.compile(r"through|ttymidi|zyn|a2j|jack|pipewire|imres|barden|bard ?hero|tekk|zyngemeinsam|f.midi|gadget|"
                        r"virmidi|virtual|system|announce|timer|mixxx", re.I)

NOTE_AUS, NOTE_AN, DRUCK_TASTE, REGLER, PROGRAMM, DRUCK_KANAL, PITCH = 7, 6, 8, 10, 11, 12, 13
START, WEITER, STOP, CLOCK = 30, 31, 32, 36
_ART_ZU_STATUS = {NOTE_AUS: 0x80, NOTE_AN: 0x90, DRUCK_TASTE: 0xA0, REGLER: 0xB0, PROGRAMM: 0xC0, DRUCK_KANAL: 0xD0,
                  PITCH: 0xE0}
_ECHTZEIT = {START: 0xFA, WEITER: 0xFB, STOP: 0xFC, CLOCK: 0xF8}


class Ereignis(ctypes.Structure):
    # snd_seq_event_t (28 Byte)
    _fields_ = [("type", ctypes.c_ubyte), ("flags", ctypes.c_ubyte), ("tag", ctypes.c_ubyte), ("queue", ctypes.c_ubyte),
                ("tick", ctypes.c_uint), ("nsec", ctypes.c_uint),
                ("src_client", ctypes.c_ubyte), ("src_port", ctypes.c_ubyte), ("dst_client", ctypes.c_ubyte),
                ("dst_port", ctypes.c_ubyte), ("data", ctypes.c_ubyte * 12)]


class PollFd(ctypes.Structure):
    _fields_ = [("fd", ctypes.c_int), ("events", ctypes.c_short), ("revents", ctypes.c_short)]


def schluessel(name):
    """„Arturia BeatStep Pro“ → „arturia-beatstep-pro“ (dieselbe Schreibweise für Eingang und Ausgang)"""
    n = re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")
    return n or "geraet"


def ereignis_zu_bytes(e):
    """snd_seq_event_t → MIDI-Bytes (oder None, wenn die Art hier nicht gebraucht wird)"""
    t = e.type
    if t in _ECHTZEIT:
        return bytes([_ECHTZEIT[t]])
    st = _ART_ZU_STATUS.get(t)
    if st is None:
        return None
    d = bytes(e.data)
    k = d[0] & 0x0F
    if t in (NOTE_AN, NOTE_AUS, DRUCK_TASTE):
        return bytes([st | k, d[1] & 0x7F, d[2] & 0x7F])
    param = int.from_bytes(d[4:8], "little")
    wert = int.from_bytes(d[8:12], "little", signed=True)
    if t == REGLER:
        return bytes([st | k, param & 0x7F, wert & 0x7F])
    if t in (PROGRAMM, DRUCK_KANAL):
        return bytes([st | k, wert & 0x7F])
    if t == PITCH:
        w = max(0, min(16383, wert + 8192))
        return bytes([st | k, w & 0x7F, w >> 7])
    return None


def bytes_zu_ereignis(b, e=None):
    """MIDI-Nachricht (mit Statusbyte) → snd_seq_event_t (oder None)"""
    if not b:
        return None
    e = e or Ereignis()
    s = b[0]
    for art, st in _ECHTZEIT.items():
        if s == st:
            e.type = art
            return e
    typ, k = s & 0xF0, s & 0x0F
    art = {v: a for a, v in _ART_ZU_STATUS.items()}.get(typ)
    if art is None:
        return None
    e.type = art
    e.data[0] = k
    if art in (NOTE_AN, NOTE_AUS, DRUCK_TASTE):
        if len(b) < 3:
            return None
        e.data[1], e.data[2] = b[1] & 0x7F, b[2] & 0x7F
        return e
    if art == REGLER:
        if len(b) < 3:
            return None
        param, wert = b[1], b[2]
    elif art == PITCH:
        if len(b) < 3:
            return None
        param, wert = 0, (b[1] | (b[2] << 7)) - 8192
    else:
        if len(b) < 2:
            return None
        param, wert = 0, b[1]
    ctypes.memmove(ctypes.addressof(e.data) + 4, ctypes.byref(ctypes.c_uint(param)), 4)
    ctypes.memmove(ctypes.addressof(e.data) + 8, ctypes.byref(ctypes.c_int(wert)), 4)
    return e


def geraete_liste(richtung):
    """[(client, port, name)] echter MIDI-Geräte. richtung „i“ = lesbar (Eingänge), „o“ = beschreibbar (Ausgänge).
    Läuft im Such-Faden (ruft aconnect, höchstens 3 s)."""
    try:
        r = subprocess.run(["aconnect", "-" + richtung], capture_output=True, text=True, timeout=3)
    except Exception:
        return []
    erg, client, cname = [], None, ""
    for z in r.stdout.splitlines():
        m = re.match(r"client (\d+): '([^']*)'", z)
        if m:
            client, cname = int(m.group(1)), m.group(2).strip()
            continue
        m = re.match(r"\s+(\d+) '([^']*)'", z)
        if m and client is not None and client not in (0, 14) and not AUSSCHLUSS.search(cname + " " + m.group(2)):
            erg.append((client, int(m.group(1)), cname))
    return erg


class AlsaSeq:
    """Ein Sequencer-Client „zyngemeinsam“ mit einem Eingang (abonniert alle Geräte) und einem Ausgang.
    Nicht blockierend: fds() für select, lesen() holt alles Anstehende."""

    def __init__(self):
        self.lib = ctypes.CDLL("libasound.so.2")
        seq = ctypes.c_void_p()
        if self.lib.snd_seq_open(ctypes.byref(seq), b"default", 3, 1) < 0:          # DUPLEX, NONBLOCK
            raise OSError("ALSA-Sequencer lässt sich nicht öffnen")
        self.seq = seq
        self.lib.snd_seq_set_client_name(seq, b"zyngemeinsam")
        # Eingang: WRITE|SUBS_WRITE, Ausgang: READ|SUBS_READ · Art: MIDI_GENERIC|APPLICATION
        self.ein = self.lib.snd_seq_create_simple_port(seq, b"Verteiler ein", 2 | 64, 2 | (1 << 20))
        self.aus = self.lib.snd_seq_create_simple_port(seq, b"Verteiler aus", 1 | 32, 2 | (1 << 20))
        self.ich = self.lib.snd_seq_client_id(seq)
        self.abonniert = {}           # (client, port) → name
        self.ziele = {}               # schlüssel → (client, port)
        self.quelle_von = {}          # client → schlüssel

    def fds(self):
        n = self.lib.snd_seq_poll_descriptors_count(self.seq, 1)            # POLLIN
        arr = (PollFd * max(1, n))()
        n = self.lib.snd_seq_poll_descriptors(self.seq, arr, n, 1)
        return [arr[i].fd for i in range(max(0, n))]

    def abgleichen(self, eingaenge, ausgaenge):
        """Liste aus geraete_liste() anwenden: neue Eingänge abonnieren, Ausgänge merken (schnell, kein Prozess)."""
        da = set()
        for c, p, name in eingaenge:
            if c == self.ich:
                continue
            da.add((c, p))
            self.quelle_von[c] = "usb:" + schluessel(name)
            if (c, p) not in self.abonniert:
                if self.lib.snd_seq_connect_from(self.seq, self.ein, c, p) >= 0:
                    self.abonniert[(c, p)] = name
        for k in [k for k in self.abonniert if k not in da]:
            self.abonniert.pop(k, None)                                      # abgezogen: ALSA löst das Abo selbst
        self.ziele = {"usb:" + schluessel(n): (c, p) for c, p, n in ausgaenge if c != self.ich}

    def lesen(self):
        """→ [(quelle, bytes)] aller anstehenden Ereignisse"""
        erg = []
        zeiger = ctypes.POINTER(Ereignis)()
        for _ in range(512):
            r = self.lib.snd_seq_event_input(self.seq, ctypes.byref(zeiger))
            if r < 0 or not zeiger:
                break
            e = zeiger.contents
            b = ereignis_zu_bytes(e)
            if b is not None:
                erg.append((self.quelle_von.get(e.src_client, f"usb:{e.src_client}"), b))
        return erg

    def senden(self, ziel, b):
        adr = self.ziele.get(ziel)
        if adr is None:
            return False                   # nie an einen Ausgang, an dem nichts hängt
        e = bytes_zu_ereignis(b)
        if e is None:
            return False
        e.flags, e.queue = 0, 253          # SND_SEQ_QUEUE_DIRECT
        e.src_port, e.dst_client, e.dst_port = self.aus, adr[0], adr[1]
        return self.lib.snd_seq_event_output_direct(self.seq, ctypes.byref(e)) >= 0

    def schliessen(self):
        try:
            self.lib.snd_seq_close(self.seq)
        except Exception:
            pass
