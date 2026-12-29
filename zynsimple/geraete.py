# -*- coding: utf-8 -*-
"""
ZynSimple – MIDI-Geräte: BeatStep Pro, Keytar (oder jeder andere Controller) und die Ton-Anzeige.

  Mithören     eigener JACK-MIDI-Eingang je Gerät (liest nur mit, ändert nichts am Weg zu den Synths)
  Anlernen     „Taste auf der Keytar drücken“ → Gerät und MIDI-Kanal stehen fest
  Mehrkanal    Geräte mit mehreren Spuren (BeatStep Pro, Keytar am DIN) werden im Zynthian auf
               „mehrere Kanäle gleichzeitig“ (MULTI) gestellt – jede Spur hört nur ihren Kanal
  Ton-Anzeige  welche Töne gerade gespielt werden (für die Keytar ohne Display), grün = passt zur Tonart
  Weitergeben  alles von der angelernten Handpan (z. B. Neotone) zusätzlich an einen MIDI-Ausgang
               (z. B. Streichfett) – so spielen Zynthian-Synth und externer Synth gleichzeitig
"""
import collections
import logging
import os
import re
import threading
import time

from . import jack_sicher

log = logging.getLogger("zynsimple")
# Eine Zeile je Zustandswechsel des MIDI-Thru (landet mit „Alle Meldungen senden“ im Fehlerbericht: *.log im Datenordner)
THRU_LOG = os.environ.get("ZS_MIDI_THRU_LOG", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                                            "midi-thru.log"))

RX_BSP = re.compile(r"beat\s*step\s*pro|beatsteppro|\bBSP\b", re.I)
RX_DDJ = re.compile(r"DDJ-?(FLX\d+|[A-Z]{0,3}\d+)", re.I)     # Pioneer DDJ-200, -400, -FLX4 …
RX_DIN = re.compile(r"ttymidi|\bDIN\b|serial|uart", re.I)      # die DIN-Buchse des Zynthian (ttymidi)
RX_NICHT = re.compile(r"zynsimple|ZynMidiRouter|VirMIDI|Virtual Raw|Midi Through|zynseq|zynmidi", re.I)

# BeatStep Pro ab Werk: SEQ 1 = Kanal 1, SEQ 2 = Kanal 2, Drums = Kanal 10
BSP_SPUREN = [
    ("bass", "BSP 1 · Bass", 0, ["JV/JC303", "JV/Triceratops", "JV/Surge XT", "JV/Helm", "ZY"]),
    ("melodie", "BSP 2 · Melodie", 1, ["JV/Surge XT", "JV/Obxd", "JV/padthv1", "JV/Helm", "ZY"]),
    ("drums", "BSP Drums", 9, ["JV/FluidGM", "FS"]),
]


def notenname(n):
    from .helfer import NOTEN
    return f"{NOTEN[n % 12]}{n // 12 - 1}"


def _notenname(n):
    return ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "H"][n % 12] + str(n // 12 - 1)


def _name(port):
    try:
        al = list(port.aliases or [])
        return str(al[1] if len(al) > 1 else (al[0] if al else port.name))
    except Exception:
        return str(port)


def _text(port):
    try:
        return " ".join([port.name] + [str(a) for a in (port.aliases or [])])
    except Exception:
        return str(port)


class Geraete:
    def __init__(self, bridge, settings):
        self.b = bridge
        self.settings = settings
        self.jc = None
        self.ports = {}                     # Name des Geräte-Ports → eigener Eingang
        self.q = collections.deque(maxlen=512)
        self.aktiv = {}                     # (gerät, kanal) → {note: zeit}
        self.zuletzt = {}                   # (gerät, kanal) → zeit des letzten Tons
        self.lernen_cb = None
        self._letzte = {}
        self.lauf = False
        self._lock = threading.Lock()
        self.ddj_namen = set()        # DJ-Controller: seine Tasten sind keine gespielten Töne
        self._neuer_kanal = {}        # Keytar spielt plötzlich auf anderem Kanal: kanal → [zeiten]
        self.hinweis = None           # Text für den Bildschirm (holt screen.tick ab)
        from .eingang_auto import EingangAuto
        # spielt die Handpan, prüft das kurz, ob ein Eingang ihrer Spur nur rauscht – und schaltet ihn ab (einmal je Start)
        self.eingang_auto = EingangAuto(bridge, settings, melden=lambda t: setattr(self, "hinweis", t))
        self.hp_kanal = None          # zuletzt gespielter MIDI-Kanal der Handpan
        self._begleit = {}            # Begleitung: rolle → MIDI-Ausgang
        self._begleit_q = {}          # rolle → deque der zu schreibenden Ereignisse
        self.thru = None              # eigener MIDI-Ausgang: Handpan → externer Synth
        self._thru_kanaele = (0, 0)   # (nur dieser Kanal rein, Kanal raus) – 0 = alle / wie gekommen; aus den Einstellungen
        self._hp = None               # Name des Handpan-Geräts, solange weitergegeben wird
        self._kern = None             # tonhelfer.Mithoerer: der Ton-Takt läuft in C (None = alter Weg, _process in Python)
        self._extra = collections.deque(maxlen=16)   # Bühnen-Check: Testnote an den DIN-Ausgang (über den Thru-Ausgang)
        self._clock = {}              # Gerät → Zeit der letzten MIDI-Clock (für Leiste und MIDI-Weg)
        self._mw = None               # zyngemeinsam.midiweg (Lämpchen, Selbsterkennung) – None = ohne Bibliothek
        self._wecker = threading.Event()   # MIDI-Weg umgestellt → sofort neu verbinden (nicht erst nach 3 s)
        self.thru_n = 0               # so viele Nachrichten gingen an den Thru-Ausgang (nur zählen, im Echtzeit-Faden)
        self.ein_zahl = {}            # Gerät → so viele Nachrichten kamen an (ohne Clock) – Diagnose im MIDI-Weg
        self._direkt = set()          # eigene direkte JACK-Verbindungen DIN-Eingang → DIN-Ausgang (ttymidi:MIDI_in → _out)
        self._direkt_an = False       # True: JACK leitet selbst weiter, _process gibt dann nichts doppelt weiter
        self._takt_durch = False      # MIDI-Weg „Takt durchreichen“: Clock/Start/Stop des Eingangs an den Thru-Ausgang
        self.letzte_note = None       # (gerät, kanal 1–16, note, zeit) – für Protokoll und Bericht
        # Was schickt jedes Gerät? (für „Ein- & Ausgänge“: Typ erkennen – anschluesse.erkennen)
        # gerät → {"kanaele": {kanal: anzahl}, "lo", "hi", "n", "anschlaege": set(Stufen), "zeit", "takt"}
        self.stat = {}
        self._proto = {"zeile": None, "zeit": 0.0, "n": -1}

    # ------------------------------------------------------------------
    def start(self):
        """Mithören starten. Das Anmelden bei JACK wartet, wenn der Ton-Server klemmt – darum im eigenen Faden;
        die Oberfläche kehrt sofort zurück."""
        if self.lauf or getattr(self, "_startet", False):
            return
        self._startet, self._gestoppt = True, False
        threading.Thread(target=self._starten, name="zs-midi-start", daemon=True).start()

    def _starten(self):
        try:
            import jack
            jc = jack.Client("zynsimple_midi", no_start_server=True)
            from . import tonhelfer
            if tonhelfer.moeglich(jc):                     # nie Python im Ton-Takt: das hielt den Ton des ganzen Geräts an
                self._kern = tonhelfer.Mithoerer(jc)
            else:
                self._kern = None
                jc.set_process_callback(self._process)
            jc.activate()
            if getattr(self, "_gestoppt", False):          # inzwischen beendet (Oberfläche geht zu)
                jc.deactivate()
                jc.close()
                return
            self.jc = jc
            self.lauf = True
            threading.Thread(target=self._pflege, daemon=True).start()
            threading.Thread(target=self._auswerten, daemon=True).start()
        except Exception as e:
            log.warning(f"ZynSimple: MIDI mithören geht nicht ({e})")
            try:
                with open(THRU_LOG, "a", encoding="utf-8") as f:
                    f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + f"MIDI-Thru: Mithörer startet nicht – JACK: {e}\n")
            except OSError:
                pass
        finally:
            self._startet = False

    def stop(self):
        """Mithören beenden (beim Beenden der Oberfläche): den JACK-Anschluss sauber schließen, solange Python
        noch läuft – ein offener Anschluss mit Rückruf kann das Beenden sonst aufhalten. Wartet höchstens 1,5 s."""
        self._gestoppt = True
        self.lauf = False
        self._direkt_weg(self.jc)
        jc, self.jc = self.jc, None
        self.ports, self.thru, self._hp = {}, None, None
        self._begleit, self._begleit_q = {}, {}
        self._kern = None                                  # (gibt der Ton-Faden erst mit deactivate frei – der Speicher bleibt)
        if jc is None:
            return

        def zu():
            try:
                jc.deactivate()
                jc.close()
            except Exception:
                pass

        t = threading.Thread(target=zu, daemon=True)
        t.start()
        t.join(1.5)

    # ---- Begleitung (begleitung.py): je Begleiter ein eigener MIDI-Ausgang, geschrieben im Echtzeit-Rückruf ----
    def _kern_abgleich(self):
        """Eingänge, Ausgänge und Weitergabe an den C-Teil melden (nur, was sich geändert hat)"""
        k = self._kern
        if k is None:
            return
        for name, port in list(self.ports.items()):
            k.ein(name, port, name in self.ddj_namen)
        k.aus(0, self.thru)
        for i, port in enumerate(list(self._begleit.values())[:k.AUS - 1]):
            k.aus(i + 1, port)
        k.stellen(self._hp, *self._thru_kanaele, self._direkt_an, self._takt_durch)

    def _kern_abholen(self):
        k = self._kern
        if k is None:
            return
        self.q.extend(k.noten())
        zahl, takt, self.thru_n = k.zaehler()
        self.ein_zahl.update(zahl)
        for name, n in takt.items():
            self._clock[name] = self._clock.get(name, 0) + n

    def begleit_senden(self, rolle, daten):
        k = self._kern
        if k is not None:
            if rolle in self._begleit:
                k.senden(list(self._begleit).index(rolle) + 1, daten)
            return
        q = self._begleit_q.get(rolle)
        if q is not None:
            q.append(daten)

    def begleit_verbinden(self, rolle, soll):
        """Ausgang des Begleiters anlegen (bei Bedarf) und genau mit `soll` verbinden. Läuft im Faden der Begleitung."""
        jc = self.jc
        if jc is None:
            return
        port = self._begleit.get(rolle)
        if port is None:
            if not soll:
                return
            port = jc.midi_outports.register(f"begleitung_{rolle}")
            self._begleit_q[rolle] = collections.deque(maxlen=512)
            self._begleit[rolle] = port
            self._kern_abgleich()
        try:
            ist = jack_sicher.verbindungen(jc, port)
            for n in ist:
                if n not in soll:
                    jc.disconnect(port, n)
            for n in soll:
                if n not in ist:
                    jc.connect(port, n)
                    log.info(f"ZynSimple: Begleitung {rolle} → {n}")
        except Exception as e:
            log.debug(f"Begleitung verbinden: {e}")

    def _process(self, frames):
        # Echtzeit: nur kopieren, nichts auswerten
        for rolle, port in list(self._begleit.items()):
            try:
                port.clear_buffer()
                q = self._begleit_q.get(rolle)
                while q:
                    port.write_midi_event(0, q.popleft())
            except Exception:
                pass
        out, hp = self.thru, self._hp
        k_ein, k_aus = self._thru_kanaele
        if out is not None:
            out.clear_buffer()
            while self._extra:                  # Bühnen-Check: Testnote (nur, wenn der Thru-Ausgang verbunden ist)
                try:
                    out.write_midi_event(0, self._extra.popleft())
                except Exception:
                    break
        for name, p in list(self.ports.items()):
            ddj = name in self.ddj_namen
            for t, data in p.incoming_midi_events():
                data = bytes(data)          # (kommt als cffi-Puffer: data[0] wäre dort b"\x90" statt 0x90 → TypeError, Mithörer tot)
                if len(data) == 1 and data[0] >= 0xF8:
                    if data[0] == 0xF8:
                        self._clock[name] = self._clock.get(name, 0) + 1    # nur zählen – Tempo rechnet der Auswerte-Faden
                    # Takt durchreichen wie eine Thru-Buchse (bei „direkt in JACK“ geht er schon mit hinüber)
                    if out is not None and name == hp and self._takt_durch and not self._direkt_an \
                            and data[0] in (0xF8, 0xFA, 0xFB, 0xFC):
                        try:
                            out.write_midi_event(t, bytes(data))
                        except Exception:
                            pass
                    continue
                else:
                    self.ein_zahl[name] = self.ein_zahl.get(name, 0) + 1
                if out is not None and name == hp and len(data) >= 2 and 0x80 <= data[0] < 0xF0 \
                        and (not k_ein or (data[0] & 0x0F) == k_ein - 1):
                    if self._direkt_an:             # JACK verbindet DIN-Eingang und -Ausgang direkt: nur zählen
                        self.thru_n += 1            # (kein „continue“: der Ton muss unten trotzdem zu Begleitung,
                    else:                           #  Gesten und Morph – bis 11.45 kam dort nie etwas an)
                        try:
                            if k_aus:                       # Kanal umschreiben (z. B. Handpan 1 → Streichfett 5)
                                d = bytearray(data)
                                d[0] = (d[0] & 0xF0) | (k_aus - 1)
                                out.write_midi_event(t, bytes(d))
                            else:
                                out.write_midi_event(t, bytes(data))
                            self.thru_n += 1
                        except Exception:
                            pass
                if len(data) < 3 or ddj:
                    continue
                if 0x80 <= data[0] < 0xA0:
                    self.q.append((name, bytes(data[:3])))

    def _pflege(self):
        """Neue Geräte (eingesteckt) mithören, abgezogene vergessen."""
        while self.lauf:
            try:
                import zynautoconnect as za
                da = {}
                for p in list(za.devices_in):
                    if p is not None and not RX_NICHT.search(_text(p)):
                        da[p.name] = _name(p)
                for pname, anzeige in da.items():
                    if RX_DDJ.search(anzeige) or RX_DDJ.search(pname):
                        self.ddj_namen.add(anzeige)
                    if anzeige not in self.ports:
                        nr = len(self.ports)
                        port = self.jc.midi_inports.register(f"in_{nr}")
                        self.jc.connect(pname, port)
                        self.ports[anzeige] = port
                        log.info(f"ZynSimple: höre MIDI von „{anzeige}“ mit")
                        self._kern_abgleich()
                    else:
                        port = self.ports[anzeige]
                        if pname not in jack_sicher.verbindungen(self.jc, port):
                            self.jc.connect(pname, port)
                self._multi_pflegen()
                self._thru_pflegen()
                self._kern_abgleich()
                self._audio_weg_pflegen()
            except Exception as e:
                log.debug(f"ZynSimple: MIDI-Geräte: {e}")
            self._protokollieren()
            self._wecker.wait(3)
            self._wecker.clear()

    def _audio_weg_pflegen(self):
        """Alle 10 s: hängt jede Eingangs-Spur wirklich an ihrer Buchse? Fehlt ein Kabel in JACK, wird es gesetzt und
        ins audio-weg.log geschrieben (06.12.: Ton an der Buchse, Spur auf dem richtigen Eingang – und doch still)."""
        jetzt = time.monotonic()
        if jetzt - getattr(self, "_aw_zeit", -99.0) < 10.0:
            return
        self._aw_zeit = jetzt
        b = self.b
        try:
            if not b.zynthian_bereit():
                return
        except Exception:
            pass
        from . import audio_weg, handpan_kanal
        from .extras import HOME_DIR
        for k in handpan_kanal.kanaele(b):
            chain = b._chain(k["id"])
            if chain is None:
                continue
            _, fehlend = audio_weg.pruefen(b, self.jc, chain)
            if not fehlend:
                continue
            vorher = audio_weg.bild(b, self.jc)
            getan = []
            for q, z in fehlend:
                try:
                    self.jc.connect(q, z)
                    getan.append(f"{q} → {z}")
                except Exception as e:
                    getan.append(f"{q} → {z} ging nicht ({e})")
            log.warning(f"ZynSimple: Eingang von „{k['name']}“ war nicht verbunden – " + ", ".join(getan))
            audio_weg.protokoll(HOME_DIR, f"Selbst verbunden · Spur „{k['name']}“ · " + ", ".join(getan), vorher)
            n = getattr(self, "_aw_gemeldet", 0)
            if n < 3:
                self._aw_gemeldet = n + 1
                self.hinweis = f"🔌 Eingang von „{k['name']}“ war nicht angeschlossen – neu verbunden"

    def anstossen(self):
        """MIDI-Weg wurde umgestellt: Mithörer starten (falls nicht) und sofort neu verbinden – kein Neustart nötig."""
        self.start()
        self._wecker.set()

    def thru_zustand(self):
        """→ eine Zeile: „MIDI-Thru: an · Mithörer läuft: ja · verbunden von … nach … · letzte Note …“"""
        an = bool(self.settings.get("din_thru", True))
        k_ein, k_aus = self._thru_kanaele
        nach = []
        try:
            if self.thru is not None and self.jc is not None:
                nach = jack_sicher.verbindungen(self.jc, self.thru)
        except Exception:
            pass
        von = "–"
        if self._hp:
            try:
                p = self.ports.get(self._hp)
                ein = jack_sicher.verbindungen(self.jc, p) if p is not None and self.jc is not None else []
                von = f"{self._hp} ({', '.join(ein) or 'nicht verbunden'})"
            except Exception:
                von = self._hp
        ln = self.letzte_note
        note = f"Kanal {ln[1]} Note {ln[2]} von {ln[0]} um {time.strftime('%H:%M:%S', time.localtime(ln[3]))}" if ln else "keine"
        return (f"MIDI-Thru: {'an' if an else 'aus'} · Kanal rein {k_ein or 'alle'} → raus {k_aus or 'wie gekommen'} · "
                f"Mithörer läuft: {'ja' if self.lauf else 'nein'} · hört: {', '.join(self.ports) or 'nichts'} · "
                f"verbunden von {von} nach {', '.join(nach) or 'nichts'}{self._thru_direkt()} · weitergegeben {self.thru_n} · "
                f"letzte Note {note}{self._thru_verteiler()}")

    # „verbunden … nach nichts“ allein ließ offen, ob gar nichts durchging oder ob JACK direkt verbindet bzw. der gemeinsame
    # MIDI-Verteiler das Thru macht (midi-thru.log 8.12.2026). Die Zähler stehen hinter „weitergegeben“, damit sie nicht
    # bei jeder Note eine neue Zeile im Protokoll auslösen.
    def _thru_direkt(self):
        try:
            if self._direkt:
                return " · direkt in JACK " + ", ".join(f"{q} → {z}" for q, z in sorted(self._direkt))
        except Exception:
            pass
        return ""

    def _thru_verteiler(self):
        try:
            from . import zg
            m = zg.modul("midi")
            st = m.stand_lesen() if m is not None else None
            if st:
                return (f" · MIDI-Verteiler: DIN {'offen' if st.get('din_offen') else 'zu'}"
                        f"{' (' + str(st.get('din')) + ')' if st.get('din') else ''} · Thru dort {st.get('thru_n', 0)}"
                        f" · an DIN raus {st.get('din_aus_n', 0)}")
        except Exception:
            pass
        return ""

    def diagnose_zeilen(self):
        """Drei kurze Zeilen fürs Bild (MIDI-Weg), ohne Internet ablesbar: Eingang · Thru · Ausgang. Nur Speicher.
        Ausführlich steht dasselbe in midi-thru.log (thru_zustand)."""
        din = next((n for n in self.ports if RX_DIN.search(n)), None) or self._hp
        ln = self.letzte_note
        if not self.lauf:
            ein = "Eingang: Mithörer läuft NICHT"
        elif not din:
            ein = "Eingang: kein DIN gefunden"
        else:
            ein = f"Eingang: {self.ein_zahl.get(din, 0)}"
            if ln:
                ein += f" · {_notenname(ln[2])} K{ln[1]} vor {max(0, int(time.time() - ln[3]))} s"
        an = bool(self.settings.get("din_thru", True)) or bool(self.settings.get("thru_ziel"))
        nach = von = []
        try:
            if self.thru is not None and self.jc is not None:
                nach = [n.split(":")[-1] for n in jack_sicher.verbindungen(self.jc, self.thru)]
            p = self.ports.get(self._hp) if self._hp else None
            if p is not None and self.jc is not None:
                von = [n.split(":")[-1] for n in jack_sicher.verbindungen(self.jc, p)]
        except Exception:
            pass
        if not an:
            th = "Thru: AUS – Linie antippen"
        elif not nach:
            th = "Thru: an, NICHT verbunden"
        else:
            th = f"Thru: {'/'.join(von) or '?'} → {'/'.join(nach)}"
            if self._direkt_an:
                th = "Thru: " + " · ".join(f"{q.split(':')[-1]} → {z.split(':')[-1]}" for q, z in sorted(self._direkt)) + " (direkt)"
        return [ein, th, f"Ausgang: {self.thru_n} gesendet"]

    def _protokollieren(self, erzwingen=False):
        """Bei jedem Wechsel (und höchstens 1×/min, wenn seither etwas weitergegeben wurde) eine Zeile nach THRU_LOG."""
        try:
            z = self.thru_zustand()
        except Exception as e:
            z = f"MIDI-Thru: Zustand nicht lesbar ({e})"
        kern = z.split(" · weitergegeben")[0]
        jetzt = time.time()
        p = self._proto
        if not erzwingen and kern == p["zeile"] and (self.thru_n == p["n"] or jetzt - p["zeit"] < 60):
            return
        p.update(zeile=kern, zeit=jetzt, n=self.thru_n)
        if kern != p.get("geloggt"):
            p["geloggt"] = kern
            log.info(f"ZynSimple: {z}")
        try:
            if os.path.exists(THRU_LOG) and os.path.getsize(THRU_LOG) > 200_000:
                with open(THRU_LOG, "rb") as f:
                    f.seek(-100_000, 2)
                    rest = f.read()
                with open(THRU_LOG, "wb") as f:
                    f.write(rest[rest.find(b"\n") + 1:])
            with open(THRU_LOG, "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + z + "\n")
        except OSError:
            pass

    def _anschluss(self, geraet):
        """Gerätename (JACK) → Anschluss im MIDI-Weg: „din“ oder „usb:<schlüssel>“"""
        if RX_DIN.search(geraet or ""):
            return "din"
        try:
            from zyngemeinsam.midi_alsa import schluessel
            return "usb:" + schluessel(geraet)
        except Exception:
            return "usb:" + (geraet or "").lower()

    def _mw_melden(self, geraet, daten):
        """MIDI gesehen → zyngemeinsam.midiweg (Lämpchen in Leiste und MIDI-Weg, Kanal-Selbsterkennung, Bühnen-Check)."""
        if self._mw is None:
            try:
                from . import zg
                self._mw = zg.modul("midiweg", 2) or False
            except Exception:
                self._mw = False
        if not self._mw:
            return
        try:
            a = self._anschluss(geraet)
            self._mw.aktivitaet(a, daten)
            k_ein, k_aus = self._thru_kanaele
            if self.thru is not None and geraet == self._hp and (not k_ein or (daten[0] & 0x0F) == k_ein - 1):
                self._mw.gesendet("din", bytes([(daten[0] & 0xF0) | (k_aus - 1)]) + bytes(daten[1:]) if k_aus else daten)
        except Exception:
            pass

    def senden_din(self, daten):
        """Eine Nachricht an den DIN-Ausgang (Bühnen-Check). → True eingereiht · None = kein DIN-Ausgang verbunden
        (dann nie ins Leere senden)."""
        if self.thru is None or not self.lauf:
            return None
        try:
            if not jack_sicher.verbindungen(self.jc, self.thru):
                return None
        except Exception:
            return None
        if self._kern is not None:
            return self._kern.senden(0, daten) or None
        self._extra.append(bytes(daten))
        return True

    def _auswerten(self):
        while self.lauf:
            self._kern_abholen()
            if self._clock:
                jetzt = time.time()
                fenster = self.__dict__.setdefault("_clock_fenster", {})
                for name in list(self._clock):
                    n = self._clock.pop(name, 0)
                    if n:
                        self._stat(name)["takt"] = jetzt
                    t0, z = fenster.get(name, (jetzt, 0))
                    z += n
                    bpm = None
                    if jetzt - t0 >= 1.0:
                        bpm = z / 24.0 / ((jetzt - t0) / 60.0)
                        t0, z = jetzt, 0
                        if 20 <= bpm <= 400:            # für den Klangteppich (Anzeige „im Takt von …“)
                            alt = self._stat(name).get("bpm") or 0.0
                            self._stat(name)["bpm"] = bpm if not alt or abs(alt - bpm) > 8 else alt * 0.7 + bpm * 0.3
                    fenster[name] = (t0, z)
                    if self._mw:
                        try:
                            self._mw.takt_melden(self._anschluss(name), bpm, jetzt)
                        except Exception:
                            pass
            if not self.q:
                time.sleep(0.01)
                continue
            geraet, (st, note, vel) = self.q.popleft()
            self._mw_melden(geraet, bytes([st, note, vel]))
            kanal = st & 0x0F
            an = (st & 0xF0) == 0x90 and vel > 0
            if an:
                self.letzte_note = (geraet, kanal + 1, note, time.time())
                st_ = self._stat(geraet)
                st_["kanaele"][kanal] = st_["kanaele"].get(kanal, 0) + 1
                st_["lo"], st_["hi"] = min(st_["lo"], note), max(st_["hi"], note)
                st_["n"] += 1
                st_["zeit"] = time.time()
                if len(st_["anschlaege"]) < 16:
                    st_["anschlaege"].add(vel // 8)
            k = (geraet, kanal)
            with self._lock:
                d = self.aktiv.setdefault(k, {})
                if an:
                    d[note] = time.monotonic()
                    self.zuletzt[k] = time.monotonic()
                else:
                    d.pop(note, None)
            kl = getattr(self.b, "klang", None)
            if kl is not None and not self.lernen_cb:
                try:
                    kl.midi(geraet, kanal, st, note, vel)          # nur einreihen – ausgewertet im Faden des Klangteppichs
                except Exception:
                    pass
            bg = getattr(self.b, "begleitung", None)
            if bg is not None and not self.lernen_cb:
                try:
                    bg.midi(geraet, kanal, st, note, vel)          # nur einreihen – ausgewertet im Faden der Begleitung
                except Exception:
                    pass
            gs = getattr(self.b, "gesang", None)
            if gs is not None and not self.lernen_cb:
                try:
                    gs.midi(geraet, kanal, st, note, vel)          # nur einreihen – der Gesang liest daraus die Tonart
                except Exception:
                    pass
            if an and not self.lernen_cb:
                self._kanal_folgen(geraet, kanal)
                self._handpan_pruefen(geraet, kanal)
                if geraet == self.settings.get("handpan_geraet"):
                    self.eingang_auto.ton()
            if an and self.lernen_cb:
                cb, self.lernen_cb = self.lernen_cb, None
                try:
                    cb(geraet, kanal)
                except Exception as e:
                    log.warning(f"ZynSimple: Anlernen: {e}")

    def _stat(self, geraet):
        return self.stat.setdefault(geraet, {"kanaele": {}, "lo": 127, "hi": 0, "n": 0, "anschlaege": set(),
                                             "zeit": 0.0, "takt": 0.0})

    def ausgaenge(self):
        """MIDI-Ausgänge, an die die Handpan weitergeben kann (DIN-Buchse, USB-Synths)."""
        try:
            import zynautoconnect as za
            return [_name(p) for p in list(za.devices_out)
                    if p is not None and not RX_NICHT.search(_text(p)) and not RX_DDJ.search(_text(p))]
        except Exception:
            return []

    def _din_thru(self):
        """MIDI-Thru an der DIN-Buchse (Standard an): Quelle = DIN-Eingang, Ziel = DIN-Ausgang. → (quelle, [ziel-ports]) oder None"""
        if not self.settings.get("din_thru", True):
            return None
        try:                                # der gemeinsame MIDI-Verteiler hat die Buchse und macht das Thru selbst –
            from . import zg                # hier nochmal wäre jede Note doppelt am Streichfett
            m = zg.modul("midi")
            st = m.stand_lesen() if m is not None else None
            if st and st.get("din_offen"):
                return None
        except Exception:
            pass
        try:
            import zynautoconnect as za
            quelle = next((a for a in self.ports if RX_DIN.search(a)), None)
            if quelle is None:
                for p in list(za.devices_in):
                    if p is not None and RX_DIN.search(_text(p)):
                        quelle = _name(p) if _name(p) in self.ports else None
                        break
            ziele = [p.name for p in list(za.devices_out) if p is not None and RX_DIN.search(_text(p))]
        except Exception:
            return None
        return (quelle, ziele) if quelle and ziele else None

    def _eigenes_ziel_da(self, ziel, hp):
        """Gibt es das eingestellte „Handpan-Töne weitergeben an“-Ziel und das Handpan-Gerät gerade? Sonst blieb der
        Thru-Ausgang früher still mit nichts verbunden, und das DIN-Thru war trotzdem abgeschaltet."""
        try:
            import zynautoconnect as za
            raus = any(p is not None and _name(p) == ziel for p in list(za.devices_out))
            rein = hp in self.ports or any(p is not None and _name(p) == hp for p in list(za.devices_in))
            return raus and rein
        except Exception:
            return True

    def _direkt_pflegen(self, hp, soll):
        """Wie in 10.7, nur robuster: bei „alle Kanäle rein, wie gekommen raus“ verbindet JACK den DIN-Eingang
        (ttymidi:MIDI_in) direkt mit dem DIN-Ausgang – das läuft im Ton-Server selbst, ohne dass unser Mithörer jede Note
        anfassen muss. Mit Kanal-Filter oder -Umschreiben geht es über den eigenen Thru-Ausgang (_process)."""
        k_ein, k_aus = self._thru_kanaele
        quellen = []
        if not k_ein and not k_aus:
            try:
                import zynautoconnect as za
                quellen = [p.name for p in list(za.devices_in) if p is not None and _name(p) == hp and RX_DIN.search(_text(p))]
            except Exception:
                quellen = []
        neu = {(q, z) for q in quellen for z in soll}
        for v in list(self._direkt - neu):
            try:
                self.jc.disconnect(*v)
            except Exception:
                pass
            self._direkt.discard(v)
        for v in neu - self._direkt:
            try:
                if v[1] in jack_sicher.verbindungen(self.jc, v[0]):
                    self._direkt.add(v)
                    continue
                self.jc.connect(*v)
                self._direkt.add(v)
                log.info(f"ZynSimple: MIDI-Thru direkt in JACK: {v[0]} → {v[1]}")
            except Exception as e:
                if "already" in str(e).lower() or "exist" in str(e).lower():
                    self._direkt.add(v)
                else:
                    log.warning(f"ZynSimple: MIDI-Thru direkt geht nicht ({v[0]} → {v[1]}): {e}")
        self._direkt_an = bool(self._direkt)

    def _direkt_weg(self, jc=None):
        jc = jc or self.jc
        for v in list(self._direkt):
            try:
                if jc is not None:
                    jc.disconnect(*v)
            except Exception:
                pass
        self._direkt = set()
        self._direkt_an = False

    def _thru_pflegen(self):
        try:                                # „Takt durchreichen“ aus dem MIDI-Weg (eine Einstellung für alle Programme)
            from . import zg
            mw = zg.modul("midiweg", 2)
            self._takt_durch = bool(mw and getattr(mw, "takt_durch", None) and mw.takt_durch())
        except Exception:
            self._takt_durch = False
        try:
            self._thru_kanaele = (max(0, min(16, int(self.settings.get("thru_kanal_ein", 0) or 0))),
                                  max(0, min(16, int(self.settings.get("thru_kanal_aus", 0) or 0))))
        except (TypeError, ValueError):
            self._thru_kanaele = (0, 0)
        ziel, hp = self.settings.get("thru_ziel") or "", self.settings.get("handpan_geraet")
        if ziel and hp and not self._eigenes_ziel_da(ziel, hp):
            ziel = ""                       # eigenes Ziel/Gerät gerade nicht da (umbenannt, abgezogen) → nie stumm: DIN-Thru
        din = None if (ziel and hp) else self._din_thru()
        if din is not None:                 # nichts Eigenes eingestellt: DIN-Eingang → DIN-Ausgang
            if self.thru is None:
                self.thru = self.jc.midi_outports.register("thru_out")
            hp, soll = din
            self._direkt_pflegen(hp, soll)
            ist = jack_sicher.verbindungen(self.jc, self.thru)
            for n in ist:
                if n not in soll:
                    self.jc.disconnect(self.thru, n)
            for n in soll:
                if n not in ist:
                    self.jc.connect(self.thru, n)
                    log.info(f"ZynSimple: MIDI-Thru DIN-Eingang „{hp}“ → DIN-Ausgang")
            self._hp = hp
            return
        self._direkt_weg(self.jc)
        if not ziel or not hp:
            self._hp = None
            if self.thru is not None:
                for c in jack_sicher.verbindungen(self.jc, self.thru):
                    self.jc.disconnect(self.thru, c)
            return
        if self.thru is None:
            self.thru = self.jc.midi_outports.register("thru_out")
        import zynautoconnect as za
        soll = [p.name for p in list(za.devices_out) if p is not None and _name(p) == ziel]
        ist = jack_sicher.verbindungen(self.jc, self.thru)
        for n in ist:
            if n not in soll:
                self.jc.disconnect(self.thru, n)
        for n in soll:
            if n not in ist:
                self.jc.connect(self.thru, n)
                log.info(f"ZynSimple: Handpan „{hp}“ → „{ziel}“")
        self._hp = hp

    def _kanal_folgen(self, geraet, kanal):
        """Keytar nie mehr neu einstellen: spielt das angelernte Gerät dauerhaft auf einem anderen Kanal
        (3 Töne in 6 s, auf dem alten seit 20 s nichts), zieht ZynSimple Einstellung und Spuren mit.
        Kanal 10 bleibt außen vor – dort schicken Drumcomputer (TR-8S) gern ihre Töne."""
        kg, kk = self.settings.get("keytar_geraet"), self.settings.get("keytar_kanal")
        if not kg or kk is None or geraet != kg or kanal == int(kk) or kanal == 9:
            return
        jetzt = time.monotonic()
        if jetzt - self.zuletzt.get((geraet, int(kk)), 0) < 20:
            return
        z = [t for t in self._neuer_kanal.get(kanal, []) if jetzt - t < 6] + [jetzt]
        self._neuer_kanal[kanal] = z
        if len(z) < 3:
            return
        self._neuer_kanal = {}
        alt = int(kk)
        try:
            from . import settings as st
            st.save(self.settings, {"keytar_kanal": kanal})
            for cid, chain in list(self.b.cm.chains.items()):
                if getattr(chain, "midi_chan", None) == alt and getattr(chain, "synth_slots", True):
                    self.b.tracks.set_midi(cid, kanal)
            log.info(f"ZynSimple: Keytar spielt jetzt auf Kanal {kanal + 1} (vorher {alt + 1}) – mitgezogen")
            self.hinweis = f"🎸 Keytar spielt jetzt auf Kanal {kanal + 1} – Klang zieht mit"
        except Exception as e:
            log.warning(f"ZynSimple: Keytar-Kanal mitziehen: {e}")

    # ------------------------------------------------------------------
    # Anlernen und Anzeige
    # ------------------------------------------------------------------
    def lernen(self, cb):
        """Nächster gespielter Ton (egal von welchem Gerät) → cb(gerät, kanal)."""
        self.start()
        self.lernen_cb = cb

    def lernen_abbrechen(self):
        self.lernen_cb = None

    def gespielt(self):
        """Für die Ton-Anzeige: (gerät, kanal, [noten]) der zuletzt gespielten Quelle oder None.
        Töne bleiben nach dem Loslassen noch kurz stehen (zum Ablesen)."""
        modus = self.settings.get("ton_anzeige", "aus")
        if modus == "aus":
            return None
        kt = (self.settings.get("keytar_geraet"), self.settings.get("keytar_kanal"))
        jetzt = time.monotonic()
        with self._lock:
            kandidaten = [(t, k) for k, t in self.zuletzt.items()
                          if (modus == "alle" or k == kt) and jetzt - t < 2.5]
            if not kandidaten:
                return None
            _, k = max(kandidaten)
            noten = sorted(self.aktiv.get(k, {}))
            if not noten:
                # losgelassen: den letzten Ton noch zeigen
                noten = [] if jetzt - self.zuletzt[k] > 2.5 else self._letzte.get(k, [])
            else:
                self._letzte[k] = noten
        return k[0], k[1], noten

    # ------------------------------------------------------------------
    # Mehrere Kanäle gleichzeitig (MULTI) für BeatStep Pro und Keytar
    # ------------------------------------------------------------------
    def _multi_pflegen(self):
        """Mehrere Kanäle gleichzeitig (jede Spur hört nur ihren Kanal) nur für Geräte, die wirklich mehrere Spuren
        spielen: BeatStep Pro und Keytar. Die Handpan NICHT: sie ist EIN Instrument und spielt wie immer die gewählte
        Spur. Bis 11.15 wurde auch ihr Eingang umgestellt – seit die Zuordnung „Handpan = dieses Gerät“ wirklich
        gespeichert wird (11.11), kam dadurch kein Ton mehr an, wenn keine Spur genau auf dem Kanal der Neotone hörte
        (das kleine M oben blinkte, aber nichts klang). Steht ihr Eingang deshalb noch auf „mehrere Kanäle“, wird er
        zurückgestellt – außer die Keytar oder der BeatStep teilen sich denselben Eingang."""
        namen = set()
        if self.settings.get("bsp_an"):
            namen.add("__bsp__")
        if self.settings.get("keytar_geraet") and self.settings.get("keytar_kanal") is not None:
            namen.add(self.settings["keytar_geraet"])          # Keytar auf „alle“ braucht keine eigenen Kanäle
        if namen:
            self.multi_setzen(namen)
        hp = self.settings.get("handpan_geraet")
        if hp and hp not in namen:
            self.aktive_spur_setzen(hp)

    def aktive_spur_setzen(self, name):
        """Eingang dieses Geräts wieder auf „spielt die gewählte Spur“ (Zynthian-Standard)."""
        try:
            import zynautoconnect as za
            from zyncoder.zyncore import lib_zyncore
        except Exception:
            return
        for idev, p in enumerate(list(za.devices_in)):
            if p is None or _name(p) != name:
                continue
            if not za.get_midi_in_dev_mode(idev):
                lib_zyncore.zmip_set_flag_active_chain(idev, True)
                za.update_midi_in_dev_mode(idev)
                log.info(f"ZynSimple: {name} → spielt wieder die gewählte Spur (Handpan)")

    def _handpan_pruefen(self, geraet, kanal):
        """Teilt die Handpan ihren Eingang mit der Keytar (mehrere Kanäle), klingt ein Ton nur, wenn eine Spur auf ihrem
        Kanal hört. Fehlt die, sagt es der Bildschirm (höchstens alle 60 s) – statt stumm zu bleiben."""
        if geraet == self.settings.get("handpan_geraet"):
            self.hp_kanal = kanal                     # neue Synth-Spuren hören auf diesen Kanal (spielen mit der Handpan)
        if geraet != self.settings.get("handpan_geraet") or geraet != self.settings.get("keytar_geraet") \
                or self.settings.get("keytar_kanal") is None:
            return
        jetzt = time.monotonic()
        if jetzt - getattr(self, "_hp_hinweis_t", -999.0) < 60:
            return
        try:
            hoert = any(getattr(c, "midi_chan", None) == kanal and getattr(c, "synth_slots", None)
                        for c in list(self.b.cm.chains.values()))
        except Exception:
            return
        if not hoert:
            self._hp_hinweis_t = jetzt
            self.hinweis = (f"◍ Handpan spielt auf Kanal {kanal + 1} – keine Spur hört darauf. Spur antippen → MIDI-Kanal "
                            f"{kanal + 1} (die Keytar teilt sich den Eingang)")

    def multi_setzen(self, namen):
        try:
            import zynautoconnect as za
            from zyncoder.zyncore import lib_zyncore
        except Exception:
            return
        for idev, p in enumerate(list(za.devices_in)):
            if p is None:
                continue
            treffer = _name(p) in namen or ("__bsp__" in namen and RX_BSP.search(_text(p)))
            if treffer and za.get_midi_in_dev_mode(idev):
                lib_zyncore.zmip_set_flag_active_chain(idev, False)
                za.update_midi_in_dev_mode(idev)
                log.info(f"ZynSimple: {_name(p)} → mehrere Kanäle gleichzeitig")

    def bsp_da(self):
        try:
            import zynautoconnect as za
            return next((_name(p) for p in za.devices_in if p is not None and RX_BSP.search(_text(p))), None)
        except Exception:
            return None
