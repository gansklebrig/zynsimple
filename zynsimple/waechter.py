# -*- coding: utf-8 -*-
"""ZynSimple – Hänger-Wächter im Mischpult.

Der Tk-Hauptfaden schlägt alle 0,5 s einen Herzschlag (per after). Ein eigener Daemon-Faden schaut zu: bleibt der
Herzschlag länger als 2 s aus, steht die Oberfläche. Dann schreibt er einmal je Hänger den Stapel des Tk-Fadens (wo
er gerade hängt) und aller anderen Fäden nach haenger.log im ZynSimple-Datenordner; sobald der Herzschlag wiederkommt,
trägt er die Dauer nach. Die Datei bleibt klein (nur die letzten 200 KB).

Der Wächter selbst blockiert nie die Oberfläche: der Herzschlag setzt nur eine Zahl (keine Sperre, keine Datei),
alles andere – Stapel lesen, Datei schreiben, kürzen – passiert im Wächter-Faden.

Dauert ein Hänger länger als 20 s (ZS_HAENGER_NEUSTART_S), startet der Wächter – nachdem der Stapel in haenger.log
steht – nur die Zynthian-Oberfläche neu (systemctl restart zynthian, losgelöst per systemd-run). Speichern ist im
Hänger nicht möglich; nach dem Neustart lädt der Zynthian den zuletzt automatisch gesicherten Stand. JACK läuft
weiter, die Klangerzeuger (Synths, Effekte) sind aber Kind-Prozesse der Oberfläche und starten mit ihr neu – der
Ton setzt dabei einige Sekunden aus. Darum nur bei echten, langen Hängern, und höchstens 3× in 30 Minuten (danach nur
noch protokollieren). Jeder Neustart steht mit Zeit und Grund in haenger.log und haenger-neustart.json; nach dem
Neustart zeigt das Mischpult kurz, was passiert ist. Abschaltbar: Einstellung „haenger_neustart“.

Auftrittssicher:
  • Im Auftritts-Modus (Datei auftritt-modus) erst nach AUFTRITT_S = 90 s Hänger neu starten (Einstellung
    „haenger_auftritt_s“: 60/90/180 s oder nie) – vorher nur protokollieren. Ein Neustart der Oberfläche stoppt auch die
    Klangerzeuger; ein kurzer Hänger mit weiterlaufendem Ton ist auf der Bühne das kleinere Übel.
  • Scharf (für Neustarts) erst, wenn die Oberfläche nach dem Start RUHIG_S = 60 s ohne Hänger lief – beim Hochfahren
    lädt der Zynthian den letzten Stand, das hält den Tk-Faden lange fest.
  • Lädt der Zynthian gerade einen Snapshot (Stapel des Tk-Fadens steht in …snapshot…/state_manager, oder sm.is_busy()),
    gilt Schonzeit: kein Neustart, solange er lädt – erst nach SNAPSHOT_MAX_S = 5 min. Ein solcher Neustart steht mit
    „snapshot“: true in haenger-neustart.json und zählt beim Update-Rückfall (dj/update_rueckfall.py) nicht mit.

Herzschlag nach außen: solange die Oberfläche flüssig läuft, schreibt der Wächter-Faden alle HERZ_NACH_AUSSEN_S
Sekunden „Zeit PID Version“ nach /run/zynsimple-herzschlag (Arbeitsspeicher, nicht die Karte). Daran sieht der
Update-Rückfall (dj/update_rueckfall.py, läuft in der Wache), dass eine neue Version wirklich hochgekommen ist.

Beim Beenden still: Beendet sich die Oberfläche (Programmwechsel, Ausschalten, Neustart), schlägt das Herz nicht mehr –
das ist kein Hänger. Der Wächter schweigt dann und startet nichts neu, sobald eins davon gilt:
  • beenden() wurde gerufen (zyngui.exit, SIGTERM, atexit – siehe __init__._waechter und signal_einhaengen()),
  • der Tk-Faden steckt in threading._shutdown (Python wartet beim Programmende auf die übrigen Fäden), der
    Interpreter fährt herunter (sys.is_finalizing) oder den Tk-Faden gibt es nicht mehr,
  • der Wechsel-Merker /run/zynsimple-wechsel (dj/merker.py) ist gültig – ein gewollter Programmwechsel läuft. Der
    Merker unterdrückt nur, solange er gilt; hängt die Oberfläche danach noch, wird es gemeldet.
Das erste und zweite ist endgültig (der Wächter hört auf), der Merker nur vorübergehend.

Umstellbar (für Tests): ZS_DATEN (Datenordner), ZS_HAENGER_LOG (die Datei selbst), ZS_HAENGER_NEUSTART_S,
ZS_HERZSCHLAG (Herzschlag-Datei), ZS_AUFTRITT (Auftritts-Datei), ZS_HAENGER_RUHIG_S, ZS_HAENGER_AUFTRITT_S,
ZS_WECHSEL_MERKER (Wechsel-Merker).
"""
import atexit
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback

log = logging.getLogger("zynsimple")

DATEN = os.environ.get("ZS_DATEN", "/zynthian/zynthian-my-data/zynsimple")
DATEI = os.environ.get("ZS_HAENGER_LOG", os.path.join(DATEN, "haenger.log"))
TAKT_S = 0.5            # so oft schlägt das Herz im Tk-Faden
GRENZE_S = 2.0          # so lange darf es ausbleiben, dann gilt es als Hänger
MAX_BYTES = 200 * 1024  # haenger.log: nur das Ende behalten
TIEFE = 30              # Rahmen je Faden
NEUSTART_S = float(os.environ.get("ZS_HAENGER_NEUSTART_S", "20"))   # so lange Hänger → Oberfläche neu starten
NEUSTART_JSON = os.path.join(os.path.dirname(DATEI) or ".", "haenger-neustart.json")
NEUSTART_MAX, NEUSTART_FENSTER_S = 3, 30 * 60                       # Schutz vor einer Neustart-Schleife
HERZ_DATEI = os.environ.get("ZS_HERZSCHLAG", "/run/zynsimple-herzschlag")
AUFTRITT_DATEI = os.environ.get("ZS_AUFTRITT", "/zynthian/zynthian-my-data/auftritt-modus")
AUFTRITT_S = float(os.environ.get("ZS_HAENGER_AUFTRITT_S", "90"))   # Vorgabe für „haenger_auftritt_s“
RUHIG_S = float(os.environ.get("ZS_HAENGER_RUHIG_S", "60"))         # erst scharf, wenn die Oberfläche so lange ruhig lief
SNAPSHOT_MAX_S = 300.0                                              # Schonzeit beim Snapshot-Laden höchstens so lange
# Woran man im Stapel des Tk-Fadens erkennt, dass der Zynthian gerade einen Snapshot / Zustand lädt: eine Funktion mit
# „snapshot“ im Namen, oder im state_manager eine dieser Funktionen
STATE_MANAGER_FUNKTIONEN = ("load", "restore", "set_state")
HERZ_NACH_AUSSEN_S = 10.0
# Woher der Wächter beim Hänger Strom/Drossel und Kernel-Meldungen liest (für Tests umlenkbar)
DROSSEL_DATEI = os.environ.get("ZS_DROSSEL", "/sys/devices/platform/soc/soc:firmware/get_throttled")
TAKT_DATEI = os.environ.get("ZS_CPU_TAKT", "/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq")
KMSG = os.environ.get("ZS_KMSG", "/dev/kmsg")
# Kernel-Meldungen, die bei einem stockenden Bild zählen: Grafik (drm, v3d, vc4, Fence, Flip), Strom, Karte, USB
KERNEL_MUSTER = re.compile(r"\b(drm|v3d|vc4|fence|flip|vblank|gpu|hang|hung|timeout|timed out|undervoltage|voltage|"
                           r"throttl\w*|mmc\d*|usb|error|fail\w*|reset)\b", re.I)
DROSSEL_BITS = ((0x1, "Unterspannung JETZT"), (0x2, "Takt begrenzt JETZT"), (0x4, "gedrosselt JETZT"),
                (0x8, "Temperaturgrenze JETZT"), (0x10000, "seit Start Unterspannung gewesen"),
                (0x20000, "seit Start Takt begrenzt gewesen"), (0x40000, "seit Start gedrosselt gewesen"),
                (0x80000, "seit Start Temperaturgrenze gewesen"))
WECHSEL_MERKER = os.environ.get("ZS_WECHSEL_MERKER", "/run/zynsimple-wechsel")   # dj/merker.py: „<bis> <wer>“
# Lief gerade ein Update? Nach dem 15.12.2026 kam die Frage im Bericht nicht mehr weiter: in der Wache stand Last 9,99
# während der Installation (11.68 → 11.71), im haenger.log stand davon nichts. Darum liest der Wächter bei jedem Hänger
# auch diese drei Dateien (nur Dateien lesen, kein Prozessstart, kein Warten) und schreibt eine Zeile „Lage“ dazu.
INST_MERKER = os.environ.get("ZS_INST_MERKER", "/run/zynsimple-installation")    # install.sh: „<bis> <pid> <wer>“
PROBE_DATEI = os.environ.get("ZS_UPDATE_PROBE", os.path.join(DATEN, "update-probe.json"))
INSTALL_LOG = os.environ.get("ZS_UPDATE_INSTALL_LOG", os.path.join(DATEN, "update-install.log"))
LASTDATEI = os.environ.get("ZS_LOADAVG", "/proc/loadavg")
SPEICHERDATEI = os.environ.get("ZS_MEMINFO", "/proc/meminfo")


def update_laeuft(jetzt=None):
    """Läuft gerade ein Update? → kurzer Text („Installation (SCHRITT 5/6 …)“, „Probe“) oder ""."""
    teile = []
    try:
        with open(INST_MERKER, encoding="utf-8") as f:
            bis = f.read().split(" ", 1)[0]
        if float(bis) > (time.time() if jetzt is None else jetzt):
            schritt = ""
            try:
                with open(INSTALL_LOG, encoding="utf-8", errors="replace") as f:
                    for zeile in f.read().splitlines():
                        if zeile.startswith("SCHRITT "):
                            schritt = zeile.strip()
            except OSError:
                pass
            teile.append("Installation" + (f" ({schritt})" if schritt else ""))
    except (OSError, ValueError, IndexError):
        pass
    if os.path.exists(PROBE_DATEI):
        teile.append("Probe (die ersten Minuten nach einem Update)")
    return " + ".join(teile)
# Daran erkennt man im Stapel des Tk-Fadens, dass sich Python gerade beendet (wartet auf die übrigen Fäden)
ENDE_FUNKTIONEN = (("threading.py", "_shutdown"),)

_laufend = {"w": None}


# Zeitpunkte (monotonic) der letzten Hänger – das Ruhebild schaltet danach auf wenige Bilder pro Sekunde (ruhebild.py)
HAENGER_ZEITEN = []


def haenger_zuletzt(fenster_s=600.0, jetzt=None):
    """Wie viele Hänger in den letzten fenster_s Sekunden?"""
    jetzt = time.monotonic() if jetzt is None else jetzt
    return sum(1 for t in HAENGER_ZEITEN if jetzt - t < fenster_s)


def _zeit(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


def _sek(s):
    return f"{s:.1f}".replace(".", ",")


def wechsel_gilt(pfad=None, jetzt=None):
    """Ist der Wechsel-Merker gültig (gewollter Programmwechsel läuft)? Gleiche Regel wie dj/merker.gueltig():
    „<bis> …“ mit bis in der Zukunft, höchstens 1 h. → Text („Programmwechsel (dj)“) oder "" """
    jetzt = time.time() if jetzt is None else jetzt
    try:
        with open(pfad or WECHSEL_MERKER, encoding="utf-8") as f:
            teile = f.read(200).split()
        bis = float(teile[0])
    except (OSError, ValueError, IndexError):
        return ""
    if jetzt < bis <= jetzt + 3600:
        return "Programmwechsel" + (f" ({teile[1]})" if len(teile) > 1 else "")
    return ""


class Waechter:
    def __init__(self, top, datei=None, grenze=GRENZE_S, takt=TAKT_S, name="Mischpult", settings=None,
                 neustart_s=None, neustart_json=None, ruhig_s=None, beschaeftigt=None, auftritt=None):
        self.top = top
        self.ruhig_s = RUHIG_S if ruhig_s is None else float(ruhig_s)
        self.beschaeftigt = beschaeftigt          # z. B. lambda: zyngui.state_manager.is_busy() – im Wächter-Faden gefragt
        self.auftritt = auftritt or (lambda: os.path.exists(AUFTRITT_DATEI))
        self.erster_schlag = None                 # monotonic des ersten Herzschlags
        self.ruhig_ab = None                      # seit wann die Oberfläche ohne Hänger läuft (bis zum ersten Mal scharf)
        self.neustart_scharf = False              # erst nach RUHIG_S ruhigem Lauf
        self.datei = datei or DATEI
        self.settings = settings if settings is not None else {}
        self.neustart_s = NEUSTART_S if neustart_s is None else float(neustart_s)
        self.neustart_json = neustart_json or (NEUSTART_JSON if datei is None else
                                               os.path.join(os.path.dirname(self.datei) or ".", "haenger-neustart.json"))
        self.grenze = float(grenze)
        self.takt = float(takt)
        self.name = name
        self.letzter = time.monotonic()
        self.scharf = False             # erst nach dem ersten Herzschlag (vorher läuft die Oberfläche noch gar nicht)
        self.tk_faden = None
        self.lauf = False
        self.haenger = None             # {"seit": monotonic, "wand": time}, solange einer läuft
        self.anzahl = 0
        self.ende = None                # Grund, sobald sich die Oberfläche beendet (dann schweigt der Wächter)
        self.still = 0                  # so oft hat er geschwiegen (Beenden/Wechsel statt Hänger)
        self.wechsel_merker = None      # Pfad (None = WECHSEL_MERKER)

    # ---------------- im Tk-Faden ----------------
    def starten(self):
        """Im Tk-Faden aufrufen."""
        self.tk_faden = threading.get_ident()
        self.lauf = True
        self.top.after(int(self.takt * 1000), self._schlag)
        threading.Thread(target=self._wache, name="zs-haenger-waechter", daemon=True).start()
        return self

    def _schlag(self):
        # nur eine Zahl setzen – das darf nie warten
        self.letzter = time.monotonic()
        self.tk_faden = threading.get_ident()
        self.scharf = True
        if self.ruhig_ab is None:
            self.ruhig_ab = self.letzter
        try:
            from . import hintergrund
            hintergrund.abholen()
        except Exception:
            pass
        if self.lauf:
            try:
                self.top.after(int(self.takt * 1000), self._schlag)
            except Exception:
                pass

    def stoppen(self):
        self.lauf = False

    def beenden(self, grund="Programmende"):
        """Die Oberfläche beendet sich gewollt: ab jetzt kein Hänger-Bericht und kein Neustart mehr.
        Aus jedem Faden rufbar (setzt nur Werte)."""
        if self.ende is None:
            self.ende = str(grund or "Programmende")

    # ---------------- im Wächter-Faden ----------------
    def _wache(self):
        naechster_herz = 0.0
        while self.lauf:
            time.sleep(self.takt / 2)
            try:
                self._pruefen()
                jetzt = time.monotonic()
                if jetzt >= naechster_herz and self.scharf and self.haenger is None and jetzt - self.letzter < self.grenze:
                    naechster_herz = jetzt + HERZ_NACH_AUSSEN_S
                    self.herz_nach_aussen()
            except Exception as e:             # der Wächter darf nie sterben
                log.debug(f"ZynSimple: Hänger-Wächter: {e}")

    def herz_nach_aussen(self):
        """„Zeit PID Version“ nach HERZ_DATEI – im Wächter-Faden, nie im Tk-Faden."""
        try:
            from . import VERSION
        except Exception:
            VERSION = "?"
        try:
            tmp = f"{HERZ_DATEI}.{os.getpid()}"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(f"{time.time():.0f} {os.getpid()} {VERSION}\n")
            os.replace(tmp, HERZ_DATEI)
        except Exception as e:
            log.debug(f"ZynSimple: Herzschlag-Datei: {e}")

    def im_auftritt(self):
        try:
            return bool(self.auftritt())
        except Exception:
            return False

    def neustart_grenze(self):
        """→ (Sekunden, Auftritt?) – ab wann ein Hänger die Oberfläche neu startet (None = nie)"""
        if self.im_auftritt():
            try:
                a = float(self.settings.get("haenger_auftritt_s", AUFTRITT_S))
            except (TypeError, ValueError):
                a = AUFTRITT_S
            return (max(a, self.neustart_s) if a > 0 else None), True
        return self.neustart_s, False

    def snapshot_laedt(self):
        """Lädt der Zynthian gerade einen Snapshot / Zustand? (Stapel des Tk-Fadens oder state_manager.is_busy())"""
        try:
            if self.beschaeftigt is not None and self.beschaeftigt():
                return True
        except Exception:
            pass
        try:
            fr = sys._current_frames().get(self.tk_faden)
            while fr is not None:
                name = fr.f_code.co_name.lower()
                datei = os.path.basename(fr.f_code.co_filename).lower()
                if "snapshot" in name or ("state_manager" in datei and name.startswith(STATE_MANAGER_FUNKTIONEN)):
                    return True
                fr = fr.f_back
        except Exception:
            pass
        return False

    def endet(self):
        """→ Grund, wenn sich die Oberfläche gerade beendet (endgültig), sonst "" (im Wächter-Faden)."""
        if self.ende:
            return self.ende
        try:
            if sys.is_finalizing():
                return "Python fährt herunter"
        except Exception:
            pass
        try:
            if self.tk_faden is not None and not any(t.ident == self.tk_faden for t in threading.enumerate()):
                return "Tk-Faden beendet"
            fr = sys._current_frames().get(self.tk_faden)
            tiefe = 0
            while fr is not None and tiefe < 6:              # nur die innersten Rahmen
                datei = os.path.basename(fr.f_code.co_filename)
                if (datei, fr.f_code.co_name) in ENDE_FUNKTIONEN:
                    return "Programmende (Python wartet auf die übrigen Fäden)"
                fr = fr.f_back
                tiefe += 1
        except Exception:
            pass
        return ""

    def schweigen_grund(self):
        """→ (Grund, endgültig?) – warum ein stehender Herzschlag gerade kein Hänger ist; ("", False) = doch einer."""
        g = self.endet()
        if g:
            return g, True
        g = wechsel_gilt(self.wechsel_merker)
        if g:
            return g, False
        return "", False

    def _pruefen(self):
        if not self.scharf or self.ende:
            return
        letzter = self.letzter
        jetzt = time.monotonic()
        ruhe = jetzt - letzter
        if ruhe > self.grenze:
            grund, endgueltig = self.schweigen_grund()
            if grund:
                if endgueltig:
                    self.beenden(grund)
                    self.lauf = False                       # die Oberfläche geht – der Wächter auch
                    if self.haenger is not None:            # ein laufender Hänger endet mit dem Programm: kein Neustart
                        self._schreiben(f"    → Oberfläche beendet sich ({grund}) – kein Neustart\n\n")
                        self.haenger = None
                if self.haenger is None and not getattr(self, "_still_gemerkt", False):
                    self._still_gemerkt = True
                    self.still += 1
                    log.info(f"ZynSimple: {self.name}: Herzschlag steht – {grund}, kein Hänger")
                return
        self._still_gemerkt = False
        if self.haenger is None:
            if not self.neustart_scharf and self.ruhig_ab is not None and jetzt - self.ruhig_ab >= self.ruhig_s:
                self.neustart_scharf = True                 # ab jetzt dürfen lange Hänger neu starten
            if ruhe > self.grenze:
                self.haenger = {"seit": letzter, "wand": time.time() - ruhe, "neustart": False, "hinweis": False,
                                "snapshot": self.snapshot_laedt(), "scharf": self.neustart_scharf}
                self.anzahl += 1
                self._melden(ruhe)
            return
        if letzter <= self.haenger["seit"]:                 # hängt noch
            if self.haenger["neustart"]:
                return                                      # je Hänger nur einmal entscheiden
            laedt = self.snapshot_laedt()
            if laedt:
                self.haenger["snapshot"] = True             # der Hänger gehört zu einem Snapshot-Ladevorgang
                self.haenger["snapshot_zuletzt"] = jetzt
            grenze, auftritt = self.neustart_grenze()
            if ruhe <= self.neustart_s:
                return
            if not self.haenger["scharf"] and ruhe <= SNAPSHOT_MAX_S:
                if not self.haenger.get("hinweis_start"):
                    self.haenger["hinweis_start"] = True
                    self._schreiben(f"    → steht seit {_sek(ruhe)} s · noch kein Neustart: die Oberfläche lief seit dem Start noch keine "
                                    f"{int(self.ruhig_s)} s ruhig (Hochfahren / Stand laden) · nur protokolliert "
                                    f"(höchstens {int(SNAPSHOT_MAX_S)} s)\n")
                return
            if self.haenger["snapshot"] and laedt and ruhe <= SNAPSHOT_MAX_S:
                if not self.haenger.get("hinweis_snapshot"):
                    self.haenger["hinweis_snapshot"] = True
                    self._schreiben(f"    → steht seit {_sek(ruhe)} s · der Zynthian lädt einen Snapshot – Schonzeit, kein Neustart "
                                    f"(höchstens {int(SNAPSHOT_MAX_S)} s)\n")
                return
            if self.haenger["snapshot"] and not laedt and grenze is not None:
                # Snapshot fertig geladen, die Oberfläche hat sich aber noch nicht gemeldet: die Grenze zählt erst ab jetzt
                if jetzt - self.haenger.get("snapshot_zuletzt", letzter) <= grenze:
                    return
            if grenze is None or ruhe <= grenze:
                if auftritt and not self.haenger["hinweis"]:
                    self.haenger["hinweis"] = True
                    self._schreiben(f"    → steht seit {_sek(ruhe)} s · Auftritts-Modus: "
                                    + ("kein Neustart (Einstellung „nie“)" if grenze is None else
                                       f"Neustart erst nach {int(grenze)} s (der Ton läuft weiter)") + " · nur protokolliert\n")
                return
            self.haenger["neustart"] = True
            self._neustart_pruefen(ruhe)
        elif letzter > self.haenger["seit"]:          # der Herzschlag ist wieder da
            dauer = max(0.0, letzter - self.haenger["seit"] - self.takt)
            self._schreiben(f"    → vorbei nach {_sek(dauer)} s (wieder bedienbar ab {_zeit(time.time())[11:]})\n\n")
            log.warning(f"ZynSimple: {self.name} hing {_sek(dauer)} s")
            self.haenger = None
            if not self.neustart_scharf:
                self.ruhig_ab = letzter                     # noch nicht scharf: die ruhigen 60 s beginnen von vorn

    def stapel(self):
        """(Text, wo) – Stapel des Tk-Fadens und aller anderen Fäden."""
        rahmen = sys._current_frames()
        namen = {t.ident: t.name for t in threading.enumerate()}
        teile, wo = [], "?"
        tk = rahmen.get(self.tk_faden)
        if tk is not None:
            st = traceback.extract_stack(tk)[-TIEFE:]
            eigen = [f for f in st if "zynsimple" in f.filename.replace("\\", "/")]
            f = (eigen or st)[-1] if st else None
            if f is not None:
                wo = f"{os.path.basename(f.filename)}:{f.lineno} {f.name}"
            teile.append("  --- Tk-Hauptfaden (hängt hier, innerster Aufruf unten) ---\n")
            teile.append("".join("    " + z for z in traceback.format_list(st)))
        else:
            teile.append("  --- Tk-Hauptfaden: kein Stapel lesbar ---\n")
        for ident, fr in rahmen.items():
            if ident in (self.tk_faden, threading.get_ident()):
                continue
            st = traceback.extract_stack(fr)[-12:]
            teile.append(f"  --- Faden „{namen.get(ident, ident)}“ ---\n")
            teile.append("".join("    " + z for z in traceback.format_list(st)))
        return "".join(teile), wo

    # ---------------- Neustart der Oberfläche ----------------
    def _neustarts_lesen(self):
        try:
            with open(self.neustart_json, encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, list) else []
        except Exception:
            return []

    def _neustart_pruefen(self, ruhe):
        if not self.settings.get("haenger_neustart", True):
            self._schreiben(f"    → steht seit {_sek(ruhe)} s · Neustart ist ausgeschaltet (Einstellung „haenger_neustart“)\n")
            return
        jetzt = time.time()
        alle = self._neustarts_lesen()
        neu = [e for e in alle if jetzt - float(e.get("t", 0)) < NEUSTART_FENSTER_S]
        if len(neu) >= NEUSTART_MAX:
            self._schreiben(f"    → steht seit {_sek(ruhe)} s · KEIN Neustart: schon {len(neu)} in den letzten 30 min "
                            "(Schutz vor einer Neustart-Schleife) · nur protokolliert\n")
            return
        try:
            _, wo = self.stapel()
        except Exception:
            wo = "?"
        snap = bool(self.haenger and self.haenger.get("snapshot"))
        eintrag = {"t": int(jetzt), "zeit": _zeit(jetzt), "dauer": round(ruhe, 1), "grund": f"Oberfläche stand in {wo}"
                   + (" (beim Snapshot-Laden)" if snap else ""), "gezeigt": False, "snapshot": snap,
                   "auftritt": self.im_auftritt()}
        try:
            tmp = self.neustart_json + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump((alle + [eintrag])[-20:], f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.neustart_json)
        except Exception as e:
            log.debug(f"ZynSimple: haenger-neustart.json: {e}")
        self._schreiben(f"    → steht seit {_sek(ruhe)} s · Oberfläche wird neu gestartet (Neustart {len(neu) + 1} von "
                        f"höchstens {NEUSTART_MAX} in 30 min) · gesichert ist der letzte automatisch gespeicherte Stand\n\n")
        log.warning(f"ZynSimple: {self.name} steht seit {_sek(ruhe)} s – Oberfläche wird neu gestartet")
        try:
            self.neustart_ausfuehren()
        except Exception as e:
            self._schreiben(f"    → Neustart ging nicht: {e}\n")

    def neustart_ausfuehren(self):
        """Nur die Oberfläche neu starten – losgelöst (systemd-run), damit der Befehl den eigenen Neustart überlebt.
        Wartet nicht (Popen)."""
        cmd = "sleep 1; systemctl restart zynthian"
        if shutil.which("systemd-run"):
            args = ["systemd-run", "--no-block", "--collect", "--quiet", "/bin/sh", "-c", cmd]
        else:
            args = ["setsid", "/bin/sh", "-c", cmd]
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

    @staticmethod
    def drossel_jetzt():
        """Strom/Drossel und CPU-Takt in diesem Moment – eine Zeile, oder "" wenn nicht lesbar (kein Pi)."""
        teile = []
        try:
            with open(DROSSEL_DATEI) as f:
                wert = int(f.read().strip() or "0", 16)
            text = ", ".join(t for b, t in DROSSEL_BITS if wert & b) or "alles gut"
            teile.append(f"Strom 0x{wert:x}: {text}")
        except (OSError, ValueError):
            pass
        try:
            with open(TAKT_DATEI) as f:
                teile.append(f"CPU-Takt {int(f.read().strip()) // 1000} MHz")
        except (OSError, ValueError):
            pass
        return ("  --- Strom/Takt: " + " · ".join(teile) + " ---\n") if teile else ""

    @staticmethod
    def lage():
        """Last, freier Speicher und ob gerade ein Update läuft – damit der nächste Bericht nicht wieder raten muss,
        ob der Hänger zu einer Installation gehört (15.12.2026: Last 9,99 während 11.68 → 11.71)."""
        teile = []
        try:
            with open(LASTDATEI) as f:
                teile.append("Last " + " ".join(f.read().split()[:3]))
        except (OSError, IndexError):
            pass
        try:
            with open(SPEICHERDATEI) as f:
                for zeile in f:
                    if zeile.startswith("MemAvailable:"):
                        teile.append(f"frei {int(zeile.split()[1]) // 1024} MB")
                        break
        except (OSError, IndexError, ValueError):
            pass
        u = update_laeuft()
        teile.append(f"Update: {u}" if u else "kein Update")
        return "  --- Lage: " + " · ".join(teile) + " ---\n"

    @staticmethod
    def kernel_meldungen(sek=30.0, hoechstens=15):
        """Kernel-Meldungen der letzten `sek` Sekunden, die zu einem stockenden Bild passen (Grafiktreiber, Strom,
        Karte, USB). Liest /dev/kmsg ohne zu warten; nie mehr als `hoechstens` Zeilen."""
        try:
            fd = os.open(KMSG, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            return ""
        ab_us = (time.monotonic() - sek) * 1e6
        zeilen = []
        try:
            for _ in range(20000):                  # der Puffer ist endlich – aber nie ewig lesen
                try:
                    roh = os.read(fd, 8192)
                except BlockingIOError:
                    break
                except OSError:                     # EPIPE: Eintrag wurde überschrieben – weiterlesen
                    continue
                if not roh:
                    break
                kopf, _, text = roh.decode("utf-8", "replace").partition(";")
                try:
                    us = int(kopf.split(",")[2])
                except (IndexError, ValueError):
                    continue
                text = text.split("\n", 1)[0].strip()
                if us >= ab_us and KERNEL_MUSTER.search(text):
                    zeilen.append(f"    [{us / 1e6:.1f}] {text[:200]}")
        finally:
            os.close(fd)
        if not zeilen:
            return f"  --- Kernel: keine Meldung zu Grafik/Strom/Karte/USB in den letzten {sek:.0f} s ---\n"
        return (f"  --- Kernel: Meldungen der letzten {sek:.0f} s (Grafik/Strom/Karte/USB) ---\n"
                + "\n".join(zeilen[-hoechstens:]) + "\n")

    def zusatz(self):
        """Mehr Hinweise für Hänger mitten in Tcl/Tk (Stapel nur „mainloop“): was der X-Server gerade tut, Strom/Drossel
        und CPU-Takt in diesem Moment, Kernel-Meldungen zu Grafik/Strom der letzten 30 s und welche Eingaben der
        Dauertest kurz davor machte. Nur /proc, /sys und /dev/kmsg lesen (ohne Warten) – im Wächter-Faden."""
        teile = []
        try:
            for pid in os.listdir("/proc"):
                if not pid.isdigit():
                    continue
                try:
                    with open(f"/proc/{pid}/comm") as f:
                        if f.read().strip() != "Xorg":
                            continue
                    with open(f"/proc/{pid}/stat") as f:
                        st = f.read().rsplit(")", 1)[1].split()
                    with open(f"/proc/{pid}/wchan") as f:
                        wchan = f.read().strip() or "-"
                    tick = os.sysconf("SC_CLK_TCK")
                    teile.append(f"  --- X-Server: Xorg {pid} Zustand {st[0]} wartet in {wchan} · CPU bisher "
                                 f"{(int(st[11]) + int(st[12])) / tick:.0f} s ---\n")
                except (OSError, IndexError, ValueError):
                    continue
        except OSError:
            pass
        for teil in (self.lage, self.drossel_jetzt, self.kernel_meldungen):
            try:
                teile.append(teil())
            except Exception:
                pass
        try:
            from . import dauertest
            ein = dauertest.letzte_eingaben()
            if ein:
                teile.append("  --- Dauertest: letzte Eingaben vor dem Hänger ---\n"
                             + "".join(f"    {z}\n" for z in ein))
        except Exception:
            pass
        return "".join(teile)

    def _melden(self, ruhe):
        try:
            text, wo = self.stapel()
        except Exception as e:
            text, wo = f"  (Stapel nicht lesbar: {e})\n", "?"
        try:
            text += self.zusatz()
        except Exception:
            pass
        # Läuft gerade ein Update, steht das schon in der Kopfzeile: danach wird als Erstes gesucht (15.12.2026)
        try:
            u = update_laeuft()
        except Exception:
            u = ""
        kopf = (f"{_zeit(self.haenger['wand'])} HÄNGER {self.name}: Oberfläche steht seit {_sek(ruhe)} s · in {wo}"
                + (f" · Update läuft: {u.split(' (')[0]}" if u else "") + "\n")
        HAENGER_ZEITEN.append(time.monotonic())
        del HAENGER_ZEITEN[:-20]
        log.warning(f"ZynSimple: {kopf.strip()}")
        self._schreiben(kopf + text)

    def _schreiben(self, text):
        try:
            os.makedirs(os.path.dirname(self.datei) or ".", exist_ok=True)
            with open(self.datei, "a", encoding="utf-8") as f:
                f.write(text)
            if os.path.getsize(self.datei) > MAX_BYTES:
                self._kuerzen()
        except Exception as e:
            log.debug(f"ZynSimple: haenger.log: {e}")

    def _kuerzen(self):
        with open(self.datei, "rb") as f:
            f.seek(-MAX_BYTES, os.SEEK_END)
            rest = f.read()
        nl = rest.find(b"\n")
        rest = rest[nl + 1:] if nl >= 0 else rest
        tmp = self.datei + ".tmp"
        with open(tmp, "wb") as f:
            f.write(rest)
        os.replace(tmp, self.datei)


def neustart_meldung(neustart_json=None, max_alter=900):
    """Nach einem Neustart durch den Wächter: einmal den Satz für die Anzeige (sonst None) – merkt sich, dass er
    gezeigt wurde."""
    p = neustart_json or NEUSTART_JSON
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        e = d[-1] if isinstance(d, list) and d else None
        if not e or e.get("gezeigt") or time.time() - float(e.get("t", 0)) > max_alter:
            return None
        e["gezeigt"] = True
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, p)
        return f"Oberfläche hing {int(round(float(e.get('dauer', 0))))} s – neu gestartet, Bericht gespeichert"
    except Exception:
        return None


def beenden(grund="Programmende"):
    """Die Oberfläche beendet sich gewollt (Wechsel, Ausschalten): der Wächter meldet nichts mehr und startet nichts neu."""
    w = _laufend["w"]
    if w is not None:
        w.beenden(grund)


def signal_einhaengen(signale=None):
    """SIGTERM/SIGINT: erst dem Wächter Bescheid sagen, dann den bisherigen Handler (Zynthian) wie gewohnt rufen.
    Nur im Hauptfaden möglich; sonst passiert nichts (dann greift die Erkennung über den Stapel)."""
    import signal as _sig
    if threading.current_thread() is not threading.main_thread():
        return False
    for nr in (signale or (_sig.SIGTERM, _sig.SIGINT)):
        try:
            vorher = _sig.getsignal(nr)
            if getattr(vorher, "_zs_waechter", False):
                continue

            def handler(signum, frame, vorher=vorher):
                beenden(f"Signal {signum}")
                if callable(vorher):
                    return vorher(signum, frame)
                if vorher == _sig.SIG_IGN:
                    return None
                if signum == _sig.SIGINT:                   # Vorgabe von Python
                    raise KeyboardInterrupt
                _sig.signal(signum, _sig.SIG_DFL)          # Vorgabe: beenden wie ohne uns
                os.kill(os.getpid(), signum)
            handler._zs_waechter = True
            _sig.signal(nr, handler)
        except Exception as e:
            log.debug(f"ZynSimple: Wächter-Signal {nr}: {e}")
    return True


def starten(top, **kw):
    """Den Wächter einmal je Prozess starten (im Tk-Faden aufrufen)."""
    if _laufend["w"] is not None:
        return _laufend["w"]
    try:
        _laufend["w"] = Waechter(top, **kw).starten()
        log.info(f"ZynSimple: Hänger-Wächter läuft ({_laufend['w'].datei})")
        atexit.register(beenden, "Programmende (atexit)")
    except Exception as e:
        log.warning(f"ZynSimple: Hänger-Wächter nicht gestartet ({e})")
    return _laufend["w"]
