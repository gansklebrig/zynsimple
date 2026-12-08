# -*- coding: utf-8 -*-
"""
zyngemeinsam.buehne – Grundlage für einen späteren „Bühnen-Check“: echte Prüfungen statt Vermutungen.

  midi_von(quelle, sekunden)     kam in den letzten N s MIDI von dieser Quelle („din“, „usb:…“)? (über den Verteiler)
  noten_von(quelle, sekunden)    … und war ein „Note an“ dabei?
  testnote(ziel, note, kanal)    eine kurze Testnote an einen Ausgang („din“, „usb:…“, „zynthian“) – nur über den
                                 Verteiler (der sendet nie an einen Ausgang, an dem nichts hängt)
  clock_da(sekunden)             kommt eine MIDI-Clock an? → (quelle, bpm) oder None
  xruns()                        Ton-Aussetzer seit Start (Zähler der Wache bzw. jack), cpu(), speicher_frei_mb(), waerme()
  updates_sperren(stunden)       „Updates für heute sperren“: Datei mit Ablaufzeit; ALLE Updater fragen updates_gesperrt()
  updates_gesperrt()             → (True, „bis 23:59“) / (False, "") – auch der Auftritts-Modus sperrt
  check()                        alles auf einmal als Liste (Zeichen ✓/⚠/✗, Name, Satz) – für Menüzeilen (API 1)

Seit API 2: der ganze Bühnen-Check als Ablauf – BuehnenCheck(app, senden=…, testton=…, …)
  starten()                      (PLAY = nochmal) – läuft in einem eigenen Faden, die Oberfläche wartet nie
  antwort(klingt)                F1 = klingt / F2 = nicht – ein Messschritt, kein Dialog; ohne Antwort nach 20 s gelb
  note_gesehen(anschluss, m), takt_tick()   wenn die App MIDI selbst liest (sonst schaut der Check in den MIDI-Weg)
  punkte()                       Liste der Prüfpunkte {"id", "zeichen", "stufe", "titel", "satz", "was_tun", "rgb"}
  urteil()                       {"stufe": gruen|rot|laeuft, "titel", "satz", "was_tun"} – ein Satz zum ersten roten Punkt
Prüfpunkte: Handpan kommt an · Testnote Streichfett · Takt · Ton raus · Eingang · USB-Geräte · Rechner (CPU, °C,
Unterspannung) · Speicher (Stunden Mitschnitt) · Auftritts-Modus (am Ende eingeschaltet).

Nichts davon wartet länger als ~1 s; aus der Oberfläche trotzdem im Hintergrund-Faden aufrufen (testnote, xruns).
"""
import os
import threading
import time

from . import DATEN, auftritt_an
from . import einstellungen as _e
from . import midi

SPERRE = os.environ.get("ZG_UPDATESPERRE", os.path.join(DATEN, "updates-gesperrt.json"))
AUSSETZER_LOG = os.environ.get("ZG_AUSSETZER_LOG", "/zynthian/zynthian-my-data/zynsimple/wache.log")


def _quelle(quelle):
    s = midi.stand_lesen()
    if not s:
        return None
    q = s.get("quellen", {}).get(quelle)
    if q is None and quelle.endswith("*"):
        alle = [v for k, v in s.get("quellen", {}).items() if k.startswith(quelle[:-1])]
        if alle:
            q = max(alle, key=lambda v: v.get("zuletzt") or 0)
    return q


def midi_von(quelle, sekunden=10.0):
    q = _quelle(quelle)
    return bool(q and q.get("zuletzt") and time.time() - q["zuletzt"] <= sekunden)


def noten_von(quelle, sekunden=10.0):
    q = _quelle(quelle)
    return bool(q and q.get("noten") and time.time() - q["noten"] <= sekunden)


def clock_da(sekunden=2.0):
    s = midi.stand_lesen()
    if not s:
        return None
    jetzt = time.time()
    beste = None
    for n, q in s.get("quellen", {}).items():
        if q.get("clock") and jetzt - q["clock"] <= sekunden and (beste is None or q["clock"] > beste[2]):
            beste = (n, q.get("bpm", 0), q["clock"])
    return (beste[0], beste[1]) if beste else None


def testnote(ziel="din", note=60, kanal=1, staerke=90, dauer=0.25, anmeldung=None):
    """Note an, kurz warten, Note aus – über den Verteiler. → True, wenn der Verteiler läuft und es abgeschickt ist."""
    if midi.stand_lesen() is None:
        return False
    a = anmeldung or midi.Anmeldung("testnote")
    try:
        k = max(1, min(16, int(kanal))) - 1
        ok = a.senden(ziel, bytes([0x90 | k, note & 0x7F, staerke & 0x7F]))
        time.sleep(max(0.0, min(1.0, dauer)))
        a.senden(ziel, bytes([0x80 | k, note & 0x7F, 0]))
        return ok
    finally:
        if anmeldung is None:
            a.ende()


def xruns():
    """Ton-Aussetzer laut Wache (Zeilen AUSSETZER … „seit Start N“) → Zahl oder None"""
    import re
    try:
        with open(AUSSETZER_LOG, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 200_000))
            text = f.read().decode("utf-8", "replace")
    except OSError:
        return None
    m = re.findall(r"AUSSETZER \d+ \(seit Start (\d+)\)", text)
    return int(m[-1]) if m else 0


def cpu(abstand=0.2):
    """Auslastung aller Kerne in Prozent (zwei Blicke in /proc/stat)"""
    def lesen():
        with open("/proc/stat", encoding="ascii") as f:
            w = [int(x) for x in f.readline().split()[1:]]
        return sum(w), w[3] + (w[4] if len(w) > 4 else 0)
    try:
        g1, l1 = lesen()
        time.sleep(abstand)
        g2, l2 = lesen()
        return round(100.0 * (1 - (l2 - l1) / max(1, g2 - g1)), 1)
    except (OSError, ValueError, IndexError):
        return None


def speicher_frei_mb():
    try:
        with open("/proc/meminfo", encoding="ascii") as f:
            for z in f:
                if z.startswith("MemAvailable:"):
                    return int(z.split()[1]) // 1024
    except (OSError, ValueError):
        pass
    return None


def waerme():
    try:
        with open("/sys/class/thermal/thermal_zone0/temp", encoding="ascii") as f:
            return round(int(f.read().strip()) / 1000, 1)
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------------------------------------------------
# Updates für heute sperren
# ---------------------------------------------------------------------------------------------------------
def updates_sperren(stunden=None, grund="Auftritt"):
    """Sperrt alle Updates bis Mitternacht (oder für N Stunden). Übersteht Neustarts."""
    jetzt = time.time()
    if stunden is None:
        lt = time.localtime(jetzt)
        bis = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 23, 59, 59, 0, 0, -1))
    else:
        bis = jetzt + float(stunden) * 3600
    _e.schreiben(SPERRE, {"bis": bis, "grund": grund, "seit": jetzt}, sichern=False)
    return bis


def updates_freigeben():
    try:
        os.remove(SPERRE)
    except OSError:
        pass


def updates_gesperrt():
    """→ (gesperrt, Text). Abgelaufene Sperren räumen sich selbst weg."""
    if auftritt_an():
        return True, "Auftritts-Modus ist an"
    d = _e.lesen(SPERRE, None)
    if not isinstance(d, dict):
        return False, ""
    try:
        bis = float(d.get("bis", 0))
    except (TypeError, ValueError):
        bis = 0
    if bis <= time.time():
        updates_freigeben()
        return False, ""
    return True, "Updates gesperrt bis " + time.strftime("%H:%M", time.localtime(bis))


def check(quellen=("din",)):
    """→ [(zeichen, name, satz)] – für eine Menüliste. Nur Lesen, < 0,3 s."""
    erg = []
    s = midi.stand_lesen()
    if s is None:
        erg.append(("⚠", "MIDI-Verteiler", "läuft nicht – die Apps lesen MIDI selbst (bisheriger Weg)"))
    else:
        erg.append(("✓", "MIDI-Verteiler", f"DIN: {s.get('din')} · {len(s.get('apps', []))} Apps angemeldet"))
        if s.get("baud"):
            erg.append(("✓" if s.get("baud_ok") else "✗", "DIN-Geschwindigkeit", s["baud"]))
        for q in quellen:
            if midi_von(q, 30):
                erg.append(("✓", f"MIDI von {q}", "kam in den letzten 30 s an"))
            else:
                erg.append(("⚠", f"MIDI von {q}", "seit 30 s nichts – einen Ton spielen, Kabel prüfen"))
    if s is None or not s.get("baud"):
        o = midi.overlay_midi_uart()
        erg.append(("✓" if o is not None else "⚠", "DIN-Geschwindigkeit",
                    "Overlay midi-uart an: 38400 = 31250 an der Buchse" if o else
                    ("kein Overlay: Apps müssen 31250 über termios2 setzen (zyngemeinsam.midi.din_baud_einstellen)"
                     if o is False else "config.txt nicht lesbar")))
    c = clock_da()
    erg.append(("✓", "Takt", f"Clock von {c[0]} · {c[1]:.0f} BPM") if c else ("⚠", "Takt", "keine MIDI-Clock (TR-8S an?)"))
    x = xruns()
    if x is not None:
        erg.append(("✓" if x == 0 else "⚠", "Ton-Aussetzer", f"{x} seit dem Start"))
    m = speicher_frei_mb()
    if m is not None:
        erg.append(("✓" if m > 400 else ("⚠" if m > 150 else "✗"), "Arbeitsspeicher", f"{m} MB frei"))
    w = waerme()
    if w is not None:
        erg.append(("✓" if w < 70 else ("⚠" if w < 80 else "✗"), "Wärme", f"{w:.0f} °C"))
    g, t = updates_gesperrt()
    erg.append(("✓" if g else "⚠", "Updates", t if g else "nicht gesperrt – für den Abend sperren?"))
    return erg


# ---------------------------------------------------------------------------------------------------------
# Der Bühnen-Check (API 2): prüft die ganze Kette echt am Gerät, in dem Programm, das gerade vorne ist
# ---------------------------------------------------------------------------------------------------------
STUFEN = {"gruen": ("✓", (61, 214, 140)), "gelb": ("?", (245, 217, 10)), "rot": ("✗", (229, 72, 77)),
          "wartet": ("?", (245, 217, 10)), "laeuft": ("…", (232, 176, 74)), "offen": ("·", (166, 154, 138))}
WARTEN_S = 20.0              # so lange wartet ein Schritt auf dich (anschlagen, hinhören) – danach gelb, sperrt nichts
CLOCK_S = 3.0
MITSCHNITT_BPS = 48000 * 2 * 3      # WAV 48 kHz, Stereo, 24 Bit
CHECK_LOG = os.environ.get("ZG_CHECK_LOG", os.path.join(DATEN, "buehnen-check.log"))
DATEN_ORDNER = os.environ.get("ZG_PLATZ_ORDNER", "/zynthian/zynthian-my-data")
PUNKTE = [("handpan", "Handpan kommt an"), ("testnote", "Testnote Streichfett"), ("takt", "Takt"),
          ("ton", "Ton raus"), ("eingang", "Eingang Audio"), ("usb", "USB-Geräte"), ("rechner", "Rechner"),
          ("speicher", "Speicher"), ("auftritt", "Updates gesperrt")]


def _unterspannung():
    """→ (stufe, satz) aus vcgencmd get_throttled (höchstens 3 s, nur im Faden)"""
    import re
    import subprocess
    try:
        t = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=3).stdout
    except Exception:
        return None, "Strom nicht messbar"
    m = re.search(r"0x([0-9a-fA-F]+)", t)
    if not m:
        return None, "Strom nicht messbar"
    v = int(m.group(1), 16)
    if v & 0x1:
        return "rot", "Unterspannung JETZT"
    if v & 0x10000:
        import os
        if os.path.exists(os.environ.get("ZS_STROM_BETRIEB", "/run/zynsimple-unterspannung-betrieb")):
            return "gelb", "Unterspannung im Betrieb gewesen"
        return "gruen", "Strom gut (nur kurz beim Einschalten)"
    return "gruen", "Strom gut"


def _usb_namen():
    import re
    namen = []
    try:
        with open("/proc/asound/cards", encoding="utf-8", errors="replace") as f:
            for z in f:
                m = re.match(r"\s*\d+\s+\[[^\]]*\]:\s+(\S+)\s+-\s+(.*)", z)
                if m and m.group(1).startswith("USB"):
                    namen.append(m.group(2).strip()[:22])
    except OSError:
        pass
    return namen


class BuehnenCheck:
    """Ein Tipp prüft die ganze Kette. Die App gibt mit, was nur sie kann (alles optional):
      senden(ziel, bytes) → bool      wie die App an den DIN-Ausgang schickt (ihr DinLeser.senden, sonst der Verteiler)
      testton(dauer_s)    → dB|None   1 s leiser Testton am Ausgang, gemessener Pegel (None = kann die App nicht)
      ton_pegel()         → dB|None   Pegel am Ausgang (Summe) gerade jetzt
      eingang_pegel()     → dB|None   lautester Audio-Eingang gerade jetzt (am besten roh an der Buchse)
      eingang_weg()       → (stufe, satz, was_tun)|None   hört eine Spur auf den Eingang, ist sie laut? (seit 2.5)
      protokoll(text)                 Zeile ins Protokoll der App
    Alles läuft in einem eigenen Faden; punkte()/urteil() liest die Oberfläche jederzeit ohne Warten."""

    def __init__(self, app="App", senden=None, testton=None, ton_pegel=None, eingang_pegel=None, protokoll=None,
                 auftritt_am_ende=True, warten_s=WARTEN_S, clock_s=CLOCK_S, eingang_weg=None):
        self.app = app
        self.eingang_weg_fn = eingang_weg        # → (stufe, satz, was_tun) | None: Weg im Programm (seit 2.5)
        self.senden_fn, self.testton_fn, self.ton_fn, self.eingang_fn = senden, testton, ton_pegel, eingang_pegel
        self.protokoll = protokoll or (lambda t: None)
        self.auftritt_am_ende = auftritt_am_ende
        self.warten_s, self.clock_s = warten_s, clock_s
        self.lauf_nr = 0
        self.laeuft = False
        self.zeit = ""
        self._p = {}
        self._antwort = None
        self._noten = []                      # (zeit, anschluss, kanal, note) – von der App gemeldet
        self._ticks = []
        self._faden = None
        self._zuruecksetzen()

    # ---- von der App ----
    def note_gesehen(self, anschluss, m, t=None):
        if m and m[0] & 0xF0 == 0x90 and len(m) > 2 and m[2]:
            self._noten.append((time.time() if t is None else t, anschluss, (m[0] & 0x0F) + 1, m[1]))
            del self._noten[:-32]

    def takt_tick(self, t=None):
        self._ticks.append(time.time() if t is None else t)
        del self._ticks[:-400]

    def antwort(self, klingt):
        """F1 = klingt (True) · F2 = nicht (False). Nur wirksam, solange die Testnote auf Antwort wartet."""
        if self._p.get("testnote", {}).get("stufe") == "wartet":
            self._antwort = bool(klingt)
            return True
        return False

    def wartet_auf_antwort(self):
        return self._p.get("testnote", {}).get("stufe") == "wartet"

    # ---- Ergebnis ----
    def _zuruecksetzen(self):
        self._p = {pid: {"id": pid, "titel": t, "stufe": "offen", "satz": "", "was_tun": ""} for pid, t in PUNKTE}

    def _setzen(self, pid, stufe, satz="", was_tun="", titel=None):
        p = dict(self._p[pid])
        p.update(stufe=stufe, satz=satz, was_tun=was_tun)
        if titel:
            p["titel"] = titel
        self._p[pid] = p

    def punkte(self):
        erg = []
        for pid, _ in PUNKTE:
            p = dict(self._p[pid])
            z, rgb = STUFEN[p["stufe"]]
            p["zeichen"], p["rgb"] = z, rgb
            erg.append(p)
        return erg

    def urteil(self):
        ps = self.punkte()
        rot = [p for p in ps if p["stufe"] == "rot"]
        gelb = [p for p in ps if p["stufe"] in ("gelb", "wartet")]
        wartet = [p for p in ps if p["stufe"] == "wartet"]
        if self.laeuft and not rot:
            satz = ("wartet auf dich: " + " · ".join(p["satz"] for p in wartet)) if wartet else "prüft …"
            return {"stufe": "laeuft", "titel": "Prüft …", "satz": satz, "was_tun": "", "rot_n": 0, "gelb_n": len(gelb),
                    "rgb": STUFEN["laeuft"][1]}
        if rot:
            nur_gelb = [p for p in gelb if p["stufe"] == "gelb"]
            teile = [f"{len(rot)} Punkt{'e' if len(rot) > 1 else ''} rot"] + ([f"{len(wartet)} wartet auf dich"] if wartet else []) \
                + ([f"{len(nur_gelb)} gelb"] if nur_gelb else [])
            return {"stufe": "rot", "titel": "Noch nicht bereit", "satz": " · ".join(teile) + " – unten steht, was zu tun ist",
                    "was_tun": f"{rot[0]['titel']}: {rot[0]['was_tun'] or rot[0]['satz']}", "rot_n": len(rot),
                    "gelb_n": len(gelb), "rgb": STUFEN["rot"][1]}
        if not any(p["stufe"] != "offen" for p in ps):
            return {"stufe": "offen", "titel": "Bühnen-Check", "satz": "PLAY = prüfen", "was_tun": "", "rot_n": 0,
                    "gelb_n": 0, "rgb": STUFEN["offen"][1]}
        satz = "alles geprüft" + (f" · {len(gelb)} nicht bestätigt" if gelb else "")
        return {"stufe": "gruen", "titel": "Bereit", "satz": satz,
                "was_tun": (f"{gelb[0]['titel']}: {gelb[0]['was_tun'] or gelb[0]['satz']}") if gelb else "",
                "rot_n": 0, "gelb_n": len(gelb), "rgb": STUFEN["gruen"][1]}

    def als_text(self):
        u = self.urteil()
        zeilen = [f"Bühnen-Check {self.zeit} ({self.app}): {u['titel']} – {u['satz']}"]
        for p in self.punkte():
            zeilen.append(f"  {p['zeichen']} {p['titel']}: {p['satz']}" + (f" → {p['was_tun']}" if p["was_tun"] and
                                                                          p["stufe"] in ("rot", "gelb") else ""))
        return "\n".join(zeilen)

    # ---- Ablauf ----
    def starten(self):
        """(Neu) prüfen – PLAY. Kehrt sofort zurück."""
        if self.laeuft:
            return False
        self.lauf_nr += 1
        self.laeuft = True
        self._antwort = None
        self._noten, self._ticks = [], []
        self._zuruecksetzen()
        self.zeit = time.strftime("%H:%M")
        self._faden = threading.Thread(target=self._lauf, args=(self.lauf_nr,), daemon=True, name="buehnen-check")
        self._faden.start()
        return True

    def warten(self, zeit=60.0):
        f = self._faden
        if f is not None:
            f.join(zeit)

    def _lauf(self, nr):
        try:
            self._ablauf()
        except Exception as e:
            self.protokoll(f"Bühnen-Check: Fehler {e!r}")
        finally:
            self.laeuft = False
            try:
                text = self.als_text()
                self.protokoll(text)
                os.makedirs(os.path.dirname(CHECK_LOG), exist_ok=True)
                with open(CHECK_LOG, "a", encoding="utf-8") as f:
                    f.write(time.strftime("%Y-%m-%d ") + text + "\n")
            except OSError:
                pass

    def _senden(self, ziel, b):
        if self.senden_fn is not None:
            try:
                r = self.senden_fn(ziel, b)
            except Exception:
                return False
            return None if r is None else bool(r)         # None = die App hat keinen Weg dorthin (nie ins Leere)
        if midi.stand_lesen() is None:
            return None                       # niemand kann senden
        a = midi.Anmeldung("buehnen-check")
        try:
            return a.senden(ziel, b)
        finally:
            a.ende()

    def _ablauf(self):
        from . import midiweg
        from . import auftritt as au
        t0 = time.time()
        weg = midiweg.lesen()
        hp = midiweg._quelle(weg, "handpan") or next((q for q in weg["quellen"] if q["anschluss"] == "din"), None)
        sf = midiweg._ziel(weg, "streichfett") or midiweg._thru_ziel(weg)
        # 1) Handpan: aktiv warten („schlag die Handpan an“), ihr Kanal wird dabei erkannt
        if hp:
            midiweg.erkennen(hp["id"])
            self._setzen("handpan", "wartet", "schlag die Handpan an", titel=f"{hp['name']} kommt an")
        else:
            self._setzen("handpan", "gelb", "kein DIN-Gerät im MIDI-Weg eingetragen")
        # 2) Testnote an den Streichfett-Kanal – dann F1 klingt / F2 nicht
        k = (sf or {}).get("kanal") or (hp or {}).get("kanal") or 1
        note = 48
        name = (sf or {}).get("name", "Streichfett")
        titel = f"Testnote {name}"
        if self.senden_fn is None and midi.stand_lesen() is None:
            an = None                         # niemand kann senden – nie ins Leere
        else:
            self._setzen("testnote", "wartet", f"{midiweg.notenname(note)} an Kanal {k} – hörst du sie? F1 klingt · F2 nicht",
                         titel=titel)
            an = self._senden("din", bytes([0x90 | (k - 1), note, 80]))
            time.sleep(0.4)
            if an:
                self._senden("din", bytes([0x80 | (k - 1), note, 0]))
        t_note = time.time()
        if an is None:
            self._setzen("testnote", "gelb", f"{midiweg.notenname(note)} an Kanal {k}: kein DIN-Ausgang in diesem Programm",
                         "MIDI-Thru an der DIN-Buchse einschalten (MIDI-Weg) oder im Programm prüfen, das die Buchse hat",
                         titel=titel)
        elif an is False:
            self._antwort = None
            self._setzen("testnote", "rot", f"{midiweg.notenname(note)} an Kanal {k} ging nicht raus",
                         "DIN-Buchse belegt oder nicht da – BACK 3 s → Neu starten", titel=titel)
        # 3) Clock 3 s zählen
        self._setzen("takt", "laeuft", f"zählt {self.clock_s:.0f} s …")
        t = midiweg.takt(weg)
        tc = time.time()
        while time.time() - tc < self.clock_s:
            self._warte_schritte(t0, t_note, hp)
            time.sleep(0.1)
        ticks = [x for x in self._ticks if x >= tc]
        tz = midiweg.takt_zustand(clock_zeit=ticks[-1] if ticks else None, d=weg)
        if t["modus"] == "aus":
            self._setzen("takt", "gruen", "Takt ist aus (MIDI-Weg)")
        elif t["modus"] == "app":
            self._setzen("takt", "gruen", "die App führt und schickt den Takt")
        elif len(ticks) >= 12:
            iv = [b - a for a, b in zip(ticks, ticks[1:])]
            mittel = sum(iv) / len(iv)
            bpm = 60.0 / (mittel * 24) if mittel > 0 else 0
            wackel = max(abs(x - mittel) for x in iv) / mittel if mittel > 0 else 0
            self._setzen("takt", "gruen" if wackel < 0.5 else "gelb",
                         f"{t['name']}: {bpm:.0f} BPM · " + ("gleichmäßig" if wackel < 0.5 else f"wackelt ±{wackel * 100:.0f} %"),
                         "" if wackel < 0.5 else "USB-Kabel oder Hub prüfen", titel=f"Takt von der {t['name']}")
        elif tz["gut"]:
            self._setzen("takt", "gruen", f"{t['name']}: Takt kommt" + (f" · {tz.get('bpm', 0):.0f} BPM" if tz.get("bpm") else ""),
                         titel=f"Takt von der {t['name']}")
        else:
            self._setzen("takt", "rot", f"seit {self.clock_s:.0f} s nichts, extern erwartet",
                         f"Kabel {t['name']} → Zynthian prüfen und an der {t['name']} die MIDI-Clock-Ausgabe einschalten "
                         "– oder im MIDI-Weg „Takt: App führt“", titel=f"Takt von der {t['name']}")
        # 4) Testton 1 s leise + Pegel
        self._setzen("ton", "laeuft", "Testton 1 s …")
        db = None
        if self.testton_fn is not None:
            try:
                db = self.testton_fn(1.0)
            except Exception:
                db = None
        elif self.ton_fn is not None:
            werte = []
            tt = time.time()
            while time.time() - tt < 1.0:
                try:
                    v = self.ton_fn()
                except Exception:
                    v = None
                if v is not None:
                    werte.append(v)
                self._warte_schritte(t0, t_note, hp)
                time.sleep(0.1)
            db = max(werte) if werte else None
        if db is None:
            self._setzen("ton", "gelb", "in diesem Programm nicht messbar", "einen Ton spielen und hinhören")
        elif db <= -70:
            self._setzen("ton", "gelb" if self.testton_fn is None else "rot",
                         "am Ausgang ist es still" + ("" if self.testton_fn else " – spiel etwas, PLAY prüft nochmal"),
                         "Ton-Server prüfen (BACK 3 s → Neu starten)" if self.testton_fn else "")
        else:
            self._setzen("ton", "gruen" if db < -1 else "gelb", f"{'Testton' if self.testton_fn else 'Pegel'} {db:.0f} dB am Ausgang",
                         "" if db < -1 else "zu laut – Summe leiser")
        # 5) Eingang, USB, Rechner, Speicher
        e = None
        if self.eingang_fn is not None:
            try:
                e = self.eingang_fn()
            except Exception:
                e = None
        titel = f"Audio Handpan: {e:.0f} dB".replace("-", "−") if e is not None and e > -70 else \
            ("Audio Handpan: still" if e is not None else None)
        if e is None:
            self._setzen("eingang", "gelb", "nicht messbar in diesem Programm")
        elif e >= -1:
            self._setzen("eingang", "rot", f"{e:.0f} dB · übersteuert", "Gain am Eingang zurückdrehen", titel=titel)
        elif e <= -70:
            self._setzen("eingang", "gelb", "still – nichts am Eingang?", "Handpan/Mikro anschlagen, Kabel prüfen", titel=titel)
        else:
            self._setzen("eingang", "gruen", f"{e:.0f} dB · nicht übersteuert", titel=titel)
        # Soundkarte (gilt vor ALLEN Programmen): Eingangswahl „No Select“, Capture aus, Pegel 0 → nichts kommt an
        try:
            from . import soundkarte
            sk = soundkarte.pruefen(soundkarte.eingang_stand())
            if sk["zu"]:
                self._setzen("eingang", "rot", sk["satz"], "Soundkarten-Eingang öffnen (Mischpult → Bühnen-Check → "
                             "Kachel „Eingang“ antippen)", titel=titel)
        except Exception as ex:
            self.protokoll(f"Bühnen-Check: Soundkarte nicht lesbar ({ex})")
        # Weg im Programm (z. B. Mischpult: Spur hört auf den Eingang, nicht stumm) – nur, wenn bisher nichts rot ist
        if self.eingang_weg_fn is not None and self._p["eingang"]["stufe"] != "rot":
            try:
                w = self.eingang_weg_fn()
                if w and w[0] in ("rot", "gelb") and not (w[0] == "gelb" and self._p["eingang"]["stufe"] == "gelb"):
                    self._setzen("eingang", w[0], w[1], w[2], titel=titel)
            except Exception as ex:
                self.protokoll(f"Bühnen-Check: Eingangs-Weg ({ex})")
        namen = _usb_namen()
        self._setzen("usb", "gruen" if namen else "gelb", " · ".join(namen[:4]) if namen else "kein USB-Gerät erkannt",
                     "" if namen else "USB-Kabel TR-8S / BeatStep / DDJ prüfen")
        c, w = cpu(), waerme()
        su, st = _unterspannung()
        stufe = "gruen"
        if (c or 0) >= 85 or (w or 0) >= 80 or su == "rot":
            stufe = "rot"
        elif (c or 0) >= 70 or (w or 0) >= 70 or su == "gelb":
            stufe = "gelb"
        teile = ([f"CPU {c:.0f} %"] if c is not None else []) + ([f"{w:.0f} °C"] if w is not None else []) + [st]
        self._setzen("rechner", stufe, " · ".join(teile),
                     {"rot": "Netzteil prüfen (5 V, 5 A, kurzes Kabel), Luft schaffen, weniger Spuren",
                      "gelb": "im Auge behalten: Netzteil, Lüftung"}.get(stufe, ""))
        try:
            import shutil
            frei = shutil.disk_usage(DATEN_ORDNER if os.path.isdir(DATEN_ORDNER) else "/").free
        except OSError:
            frei = 0
        h = frei / MITSCHNITT_BPS / 3600
        self._setzen("speicher", "gruen" if h >= 3 else ("gelb" if h >= 1 else "rot"),
                     f"{frei / 1e9:.1f} GB frei · {h:.0f} h Mitschnitt".replace(".", ","),
                     "" if h >= 3 else "⇄ Apps → 💾 Speicher: Platz schaffen")
        # warten, bis Handpan und Testnote beantwortet sind (oder 20 s um)
        while self._warte_schritte(t0, t_note, hp):
            time.sleep(0.1)
        # 6) am Ende: Auftritts-Modus an – nur nicht im Dauertest: der Vertrag verbietet dort Dauerhaftes, und die
        # Zufallstasten öffneten den Check immer wieder (Dauertest 6.12.: Tekk-Maschine schaltete ihn 10:12 und 10:27 an)
        im_test = au.dauertest_laeuft()
        if self.auftritt_am_ende and not au.an() and not im_test:
            au.setzen(True, von=f"buehnen-check:{self.app}", warten=True)
        g, grund = updates_gesperrt()
        if getattr(au, "ABGESCHALTET", False):          # vorerst abgeschaltet: kein gelber Punkt, kein Rat dazu
            self._setzen("auftritt", "gruen", "Auftritts-Modus vorerst abgeschaltet", "")
            return
        self._setzen("auftritt", "gruen" if g else "gelb",
                     ("Auftritts-Modus an" + (f" seit {au.info()['seit'][11:16]}" if au.an() else "")) if g
                     else ("Dauertest läuft – Auftritts-Modus bleibt aus" if im_test else "Updates sind frei"),
                     "" if g or im_test else "⇄ Apps → Auftritts-Modus einschalten")

    def _warte_schritte(self, t0, t_note, hp):
        """Handpan- und Testnote-Schritt nachsehen. → True, solange noch einer wartet."""
        from . import midiweg
        weiter = False
        p = self._p["handpan"]
        if p["stufe"] == "wartet" and hp:
            treffer = [n for n in self._noten if n[0] >= t0 and n[1] == "din"]
            a = midiweg._aktiv_alle()["quellen"].get(hp["anschluss"]) or {}
            if treffer:
                tt, _, kanal, note = treffer[-1]
            elif (a.get("noten") or 0) >= t0:
                tt, kanal, note = a["noten"], a.get("kanal"), a.get("note")
            else:
                tt = None
            if tt:
                q = midiweg._quelle(midiweg.lesen(), hp["id"]) or hp
                k = kanal or q.get("kanal")
                self._setzen("handpan", "gruen", "DIN-Eingang" + (f" · {midiweg.notenname(note)}" if isinstance(note, int) else "")
                             + (f" · Kanal {k}" if k else ""))
            elif time.time() - t0 > self.warten_s:
                self._setzen("handpan", "gelb", f"in {self.warten_s:.0f} s nichts angeschlagen",
                             "Handpan anschlagen – kommt nichts: Kabel Handpan → MIDI IN, MIDI-Ausgang der Neotone an?")
                midiweg.erkennen(hp["id"], False)
            else:
                weiter = True
        p = self._p["testnote"]
        if p["stufe"] == "wartet":
            if self._antwort is True:
                self._setzen("testnote", "gruen", p["satz"].split(" – ")[0] + " · klingt")
            elif self._antwort is False:
                self._setzen("testnote", "rot", p["satz"].split(" – ")[0] + " · klingt nicht",
                             "MIDI-Kabel DIN OUT → Streichfett MIDI IN, Kanal am Streichfett, Lautstärke am Synth und Mischer")
            elif time.time() - t_note > self.warten_s:
                self._setzen("testnote", "gelb", p["satz"].split(" – ")[0] + " · nicht bestätigt",
                             "PLAY prüft nochmal – dann F1 klingt / F2 nicht")
            else:
                weiter = True
        return weiter
