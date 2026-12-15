#!/usr/bin/env python3
"""Hänger im Mischpult: der Wächter erkennt einen stehenden Tk-Faden und schreibt den Stapel nach haenger.log,
startet nach langem Hänger nur die Oberfläche neu (höchstens 3× in 30 min), und die umgebauten Stellen warten nicht
mehr, wenn das Werkzeug dahinter hängt (Ersatz, der 10 s schläft → der Oberflächen-Takt läuft weiter).

Aufruf (im Repo): python3 tests/haenger_mischpult_test.py   → Rückgabe 1, wenn etwas schiefging"""
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import types

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
TMP = tempfile.mkdtemp()
os.environ["ZS_DATEN"] = TMP
os.environ["ZS_HAENGER_LOG"] = os.path.join(TMP, "haenger.log")
os.environ["ZS_HAENGER_NEUSTART_S"] = "1.0"
os.environ["ZS_AUFTRITT"] = os.path.join(TMP, "auftritt-modus")
os.environ.setdefault("ZS_STEMS_LISTE", os.path.join(TMP, "stems-liste.json"))
sys.path[:0] = [REPO, os.path.join(HIER, "stub")]

from zynsimple import hintergrund, waechter  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok or not info else f"  ({info})"))
    fehler += 0 if ok else 1


class TkErsatz:
    """Ein eigener Faden mit after()-Warteschlange – so wie der Tk-Hauptfaden der Zynthian-Oberfläche."""

    def __init__(self):
        self.jobs = []
        self.lock = threading.Lock()
        self.lauf = True
        self.schlaege = 0
        self.faden = threading.Thread(target=self._schleife, name="tk-ersatz", daemon=True)
        self.faden.start()

    def after(self, ms, fn=None, *args):
        with self.lock:
            self.jobs.append((time.monotonic() + ms / 1000.0, fn, args))
        return "after#x"

    def _schleife(self):
        while self.lauf:
            jetzt = time.monotonic()
            with self.lock:
                faellig = [j for j in self.jobs if j[0] <= jetzt]
                self.jobs = [j for j in self.jobs if j[0] > jetzt]
            for _, fn, args in sorted(faellig, key=lambda j: j[0]):
                try:
                    fn(*args)
                except Exception as e:
                    print("Tk-Ersatz: Fehler im Job:", e)
            time.sleep(0.01)

    def im_tk(self, fn, warten=15):
        """fn im Tk-Faden ausführen und das Ergebnis zurückgeben."""
        q = queue.Queue()
        self.after(0, lambda: q.put(fn()))
        return q.get(timeout=warten)


def blockierende_funktion_im_mischpult():
    time.sleep(3.0)                     # „hängt“ den Tk-Faden 3 s lang


# ---------------------------------------------------------------------------------------------------------------
# (a) Wächter erkennt einen 3 s blockierten Tk-Faden und schreibt den Stapel mit der richtigen Funktion
# ---------------------------------------------------------------------------------------------------------------
tk = TkErsatz()
log_a = os.path.join(TMP, "a", "haenger.log")
w = tk.im_tk(lambda: waechter.Waechter(tk, datei=log_a, settings={"haenger_neustart": False}, neustart_s=99).starten())
time.sleep(1.2)
pruef("Wächter: ohne Hänger keine Meldung", w.anzahl == 0 and not os.path.exists(log_a))
tk.after(0, blockierende_funktion_im_mischpult)
time.sleep(4.5)
inhalt = open(log_a, encoding="utf-8").read() if os.path.exists(log_a) else ""
pruef("Wächter: Hänger erkannt (genau einmal)", w.anzahl == 1, w.anzahl)
kopf = inhalt.splitlines()[0] if inhalt else ""
pruef("haenger.log: Kopfzeile mit Zeit, HÄNGER und Funktion",
      kopf[:4].isdigit() and "HÄNGER" in kopf and "blockierende_funktion_im_mischpult" in kopf, kopf)
tk_teil = inhalt.split("--- Faden")[0]
pruef("haenger.log: Stapel des Tk-Fadens enthält die blockierende Funktion",
      "Tk-Hauptfaden" in tk_teil and "blockierende_funktion_im_mischpult" in tk_teil and "time.sleep(3.0)" in tk_teil)
pruef("haenger.log: auch die anderen Fäden stehen drin", "--- Faden" in inhalt)
pruef("haenger.log: Dauer nachgetragen (vorbei nach … s, nicht mit Zeitstempel am Zeilenanfang)",
      "vorbei nach" in inhalt and not any(z.startswith(tuple("0123456789")) and "vorbei" in z for z in inhalt.splitlines()))
dauer = [z for z in inhalt.splitlines() if "vorbei nach" in z]
try:
    d = float(dauer[0].split("vorbei nach ")[1].split(" s")[0].replace(",", "."))
except Exception:
    d = -1
pruef("haenger.log: Dauer stimmt ungefähr (≈ 3 s)", 2.0 <= d <= 4.0, d)
pruef("Wächter: Herzschlag läuft danach weiter", (lambda a: (time.sleep(1.2), w.letzter > a)[1])(w.letzter))

# Datei bleibt klein: auf über 200 KB aufblasen → beim nächsten Schreiben nur noch das Ende
with open(log_a, "a", encoding="utf-8") as f:
    f.write(("x" * 99 + "\n") * 2500)
w._schreiben("2026-01-01 00:00:00 HÄNGER Test\n")
gr = os.path.getsize(log_a)
pruef("haenger.log: auf die letzten 200 KB gekürzt", gr <= waechter.MAX_BYTES and
      open(log_a, encoding="utf-8").read().endswith("HÄNGER Test\n"), gr)
w.stoppen()

# ---------------------------------------------------------------------------------------------------------------
# (a2) Neustart nach langem Hänger: nur einmal je Hänger, höchstens 3× in 30 min, abschaltbar, Meldung danach
# ---------------------------------------------------------------------------------------------------------------
log_b = os.path.join(TMP, "b", "haenger.log")
js_b = os.path.join(TMP, "b", "haenger-neustart.json")
einst = {"haenger_neustart": True}
w2 = tk.im_tk(lambda: waechter.Waechter(tk, datei=log_b, settings=einst, grenze=0.4, takt=0.1, ruhig_s=0.3).starten())
pruef("Neustart-Grenze aus der Umgebungsvariable (ZS_HAENGER_NEUSTART_S)", w2.neustart_s == 1.0, w2.neustart_s)
neustarts = []
w2.neustart_ausfuehren = lambda: neustarts.append(time.time())        # Neustart-Befehl gemockt


def lang_haengen():
    time.sleep(1.6)


def kurz_haengen():
    time.sleep(0.7)


time.sleep(0.8)
tk.after(0, kurz_haengen)
time.sleep(1.5)
pruef("kurzer Hänger (unter der Neustart-Grenze): kein Neustart", w2.anzahl == 1 and not neustarts, (w2.anzahl, neustarts))
for i in range(4):
    tk.after(0, lang_haengen)
    time.sleep(2.4)
pruef("langer Hänger: Oberfläche neu gestartet – nach 4 Hängern nur 3 Neustarts (Schutz vor Schleife)",
      len(neustarts) == 3, len(neustarts))
txt = open(log_b, encoding="utf-8").read()
pruef("haenger.log: Neustart steht drin", txt.count("Oberfläche wird neu gestartet") == 3)
pruef("haenger.log: vierter Hänger nur protokolliert", "KEIN Neustart" in txt)
try:
    eintraege = json.load(open(js_b, encoding="utf-8"))
except Exception:
    eintraege = []
pruef("haenger-neustart.json: 3 Einträge mit Zeit und Grund",
      len(eintraege) == 3 and all(e.get("t") and e.get("grund") and "lang_haengen" in e["grund"] for e in eintraege), eintraege[:1])
# alte Neustarts (älter als 30 min) zählen nicht mehr
for e in eintraege:
    e["t"] -= 31 * 60
json.dump(eintraege, open(js_b, "w", encoding="utf-8"))
tk.after(0, lang_haengen)
time.sleep(2.4)
pruef("nach 30 min darf wieder neu gestartet werden", len(neustarts) == 4, len(neustarts))
# abschaltbar
einst["haenger_neustart"] = False
os.remove(js_b)
tk.after(0, lang_haengen)
time.sleep(2.4)
pruef("Einstellung „haenger_neustart“ aus: kein Neustart, nur Eintrag",
      len(neustarts) == 4 and "Neustart ist ausgeschaltet" in open(log_b, encoding="utf-8").read())
w2.stoppen()

# ---------------------------------------------------------------------------------------------------------------
# (a3) Auftritt: erst nach der Auftritts-Grenze neu starten; erst scharf nach ruhigem Lauf; Snapshot-Laden = Schonzeit;
#      Neustarts beim Snapshot-Laden zählen beim Update-Rückfall nicht
# ---------------------------------------------------------------------------------------------------------------
pruef("Vorgaben: Auftritt 90 s, außerhalb 20 s, scharf nach 60 s ruhig",
      waechter.AUFTRITT_S == 90 and waechter.RUHIG_S == 60 and float(os.environ.get("ZS_HAENGER_NEUSTART_S")) == 1.0)
_w0 = waechter.Waechter(tk, datei=os.path.join(TMP, "g", "haenger.log"), settings={}, neustart_s=20, auftritt=lambda: True)
pruef("Grenze: im Auftritt 90 s, außerhalb 20 s, „nie“ = kein Neustart",
      _w0.neustart_grenze() == (90.0, True)
      and waechter.Waechter(tk, settings={}, neustart_s=20, auftritt=lambda: False).neustart_grenze() == (20.0, False)
      and waechter.Waechter(tk, settings={"haenger_auftritt_s": 0}, neustart_s=20, auftritt=lambda: True).neustart_grenze() == (None, True))


def neuer_waechter(name, **kw):
    ns = []
    ww = tk.im_tk(lambda: waechter.Waechter(tk, datei=os.path.join(TMP, name, "haenger.log"), grenze=0.4, takt=0.1, **kw).starten())
    ww.neustart_ausfuehren = lambda: ns.append(time.time())
    return ww, ns, os.path.join(TMP, name, "haenger.log"), os.path.join(TMP, name, "haenger-neustart.json")


def haengen(sek):
    def tu():
        time.sleep(sek)
    return tu


auftritt = {"an": True}
w4, ns4, log4, js4 = neuer_waechter("auftritt", settings={"haenger_neustart": True, "haenger_auftritt_s": 3}, ruhig_s=0.3,
                                    auftritt=lambda: auftritt["an"])
time.sleep(0.8)
tk.after(0, haengen(2.2))                     # über 1 s (normale Grenze), unter 3 s (Auftritt)
time.sleep(3.0)
pruef("Auftritt: Hänger über der normalen Grenze → KEIN Neustart, nur protokolliert", not ns4 and
      "Auftritts-Modus: Neustart erst nach 3 s" in open(log4, encoding="utf-8").read(), ns4)
tk.after(0, haengen(4.0))
time.sleep(4.8)
pruef("Auftritt: Hänger über der Auftritts-Grenze → Neustart", len(ns4) == 1, ns4)
e4 = json.load(open(js4, encoding="utf-8"))
pruef("haenger-neustart.json: Auftritt vermerkt, kein Snapshot", e4[-1].get("auftritt") is True and e4[-1].get("snapshot") is False, e4)
auftritt["an"] = False
tk.after(0, haengen(1.6))
time.sleep(2.4)
pruef("außerhalb Auftritt: wieder nach der normalen Grenze", len(ns4) == 2, ns4)
w4.stoppen()

# erst scharf, wenn die Oberfläche ruhig lief
w5, ns5, log5, js5 = neuer_waechter("start", settings={"haenger_neustart": True}, ruhig_s=4, auftritt=lambda: False)
time.sleep(0.5)
tk.after(0, haengen(1.8))                     # gleich nach dem Start (Hochfahren, Stand laden)
time.sleep(2.6)
pruef("gleich nach dem Start: langer Hänger → kein Neustart, nur protokolliert", not ns5 and not w5.neustart_scharf
      and "noch keine 4 s ruhig" in open(log5, encoding="utf-8").read(), ns5)
time.sleep(4.5)
pruef("nach ruhigem Lauf: scharf", w5.neustart_scharf)
tk.after(0, haengen(1.6))
time.sleep(2.4)
pruef("danach: langer Hänger → Neustart", len(ns5) == 1, ns5)
w5.stoppen()

# Snapshot laden: Schonzeit (Stapel des Tk-Fadens oder sm.is_busy())
w6, ns6, log6, js6 = neuer_waechter("snapshot", settings={"haenger_neustart": True}, ruhig_s=0.3, auftritt=lambda: False)
time.sleep(0.8)


def load_snapshot():                          # so heißt es im zynthian_state_manager
    time.sleep(2.0)


tk.after(0, load_snapshot)
time.sleep(2.8)
pruef("Snapshot laden (im Stapel erkannt): kein Neustart, Schonzeit protokolliert", not ns6
      and "lädt einen Snapshot – Schonzeit" in open(log6, encoding="utf-8").read(), ns6)
busy = {"an": True}
w6.beschaeftigt = lambda: busy["an"]
tk.after(0, haengen(2.0))
time.sleep(2.8)
pruef("state_manager.is_busy(): ebenfalls Schonzeit", not ns6, ns6)
w6.beschaeftigt = None
_max = waechter.SNAPSHOT_MAX_S
waechter.SNAPSHOT_MAX_S = 1.5                 # Schonzeit ist begrenzt
tk.after(0, load_snapshot)
time.sleep(2.8)
waechter.SNAPSHOT_MAX_S = _max
e6 = json.load(open(js6, encoding="utf-8")) if os.path.exists(js6) else []
pruef("Schonzeit vorbei, hängt weiter → Neustart, vermerkt „snapshot“", len(ns6) == 1 and e6 and e6[-1]["snapshot"] is True
      and "Snapshot-Laden" in e6[-1]["grund"], e6)
w6.stoppen()

# Update-Rückfall zählt Wächter-Neustarts beim Snapshot-Laden nicht
sys.path.insert(0, os.path.join(REPO, "dj"))
import update_rueckfall  # noqa: E402
_hn = update_rueckfall.HAENGER_NEUSTART
update_rueckfall.HAENGER_NEUSTART = os.path.join(TMP, "rf-neustarts.json")
jetzt = time.time()
json.dump([{"t": jetzt - 10, "snapshot": True}, {"t": jetzt - 5, "snapshot": False}, {"t": jetzt - 3},
           {"t": jetzt - 999, "snapshot": False}], open(update_rueckfall.HAENGER_NEUSTART, "w"))
pruef("Update-Rückfall: zählt nur Neustarts, die nicht beim Snapshot-Laden passierten", update_rueckfall.haenger_neustarts(jetzt - 60) == 2,
      update_rueckfall.haenger_neustarts(jetzt - 60))
update_rueckfall.HAENGER_NEUSTART = _hn

# Meldung nach dem Neustart: einmal, dann nicht mehr
json.dump([{"t": int(time.time()) - 5, "dauer": 25.2, "grund": "x", "gezeigt": False}], open(js_b, "w", encoding="utf-8"))
m1 = waechter.neustart_meldung(js_b)
m2 = waechter.neustart_meldung(js_b)
pruef("Mischpult zeigt nach dem Neustart „Oberfläche hing 25 s – neu gestartet, Bericht gespeichert“ (einmal)",
      m1 == "Oberfläche hing 25 s – neu gestartet, Bericht gespeichert" and m2 is None, (m1, m2))
# echter Befehl: losgelöst und ohne zu warten
aufrufe = []
_popen = subprocess.Popen
subprocess.Popen = lambda args, **k: aufrufe.append((args, k)) or types.SimpleNamespace()
try:
    waechter.Waechter(tk).neustart_ausfuehren()
finally:
    subprocess.Popen = _popen
pruef("Neustart-Befehl: systemctl restart zynthian, losgelöst (systemd-run/setsid, eigene Sitzung)",
      aufrufe and "systemctl restart zynthian" in " ".join(aufrufe[0][0]) and aufrufe[0][1].get("start_new_session"), aufrufe)

# ---------------------------------------------------------------------------------------------------------------
# (a4) Beenden ist kein Hänger: Programmende (threading._shutdown), beenden(), Signal, Wechsel-Merker → still, kein Neustart
#      (Nacht-Dauertest 2026-12-04: 14 Fehlalarme „HÄNGER … in threading.py:1542 _shutdown“ bei jedem Wechsel ins DJ-Pult)
# ---------------------------------------------------------------------------------------------------------------
import importlib.util  # noqa: E402
_ende_dir = os.path.join(TMP, "ende")
os.makedirs(_ende_dir, exist_ok=True)
with open(os.path.join(_ende_dir, "threading.py"), "w", encoding="utf-8") as _f:     # heißt wie Pythons threading.py
    _f.write("import time\n\ndef _shutdown(sek=1.6):\n    time.sleep(sek)\n")
_spec = importlib.util.spec_from_file_location("zs_ende_threading", os.path.join(_ende_dir, "threading.py"))
ende_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ende_mod)
merker_datei = os.path.join(TMP, "zynsimple-wechsel")


def ende_waechter(name):
    ww, ns, lg, _ = neuer_waechter(name, settings={"haenger_neustart": True}, ruhig_s=0.2, auftritt=lambda: False)
    ww.wechsel_merker = merker_datei
    time.sleep(0.6)
    return ww, ns, lg


w7, ns7, log7 = ende_waechter("ende1")
tk.after(0, ende_mod._shutdown)
time.sleep(2.6)
pruef("Programmende (Tk-Faden in threading._shutdown): kein HÄNGER-Eintrag, kein Neustart, Wächter hört auf",
      w7.anzahl == 0 and not ns7 and not os.path.exists(log7) and not w7.lauf and "Programmende" in (w7.ende or ""),
      (w7.anzahl, ns7, w7.ende))

w8, ns8, log8 = ende_waechter("ende2")
w8.beenden("Test: zyngui.exit")
tk.after(0, haengen(1.6))
time.sleep(2.4)
pruef("beenden() gerufen (zyngui.exit/Signal): danach stehender Herzschlag ist kein Hänger", w8.anzahl == 0 and not ns8
      and not os.path.exists(log8), (w8.anzahl, ns8))

w9, ns9, log9 = ende_waechter("ende3")
with open(merker_datei, "w") as _f:
    _f.write(f"{time.time() + 60:.0f} dauertest\n")
tk.after(0, haengen(1.6))
time.sleep(2.4)
pruef("Wechsel-Merker gültig: still, kein Neustart", w9.anzahl == 0 and not ns9 and not os.path.exists(log9), (w9.anzahl, ns9))
pruef("Wechsel-Merker: nur vorübergehend – Wächter läuft weiter", w9.lauf and not w9.ende)
with open(merker_datei, "w") as _f:
    _f.write(f"{time.time() - 5:.0f} dauertest\n")                   # abgelaufen
tk.after(0, haengen(0.9))
time.sleep(1.6)
pruef("Wechsel-Merker abgelaufen: ein echter Hänger wird wieder gemeldet", w9.anzahl == 1 and os.path.exists(log9), w9.anzahl)
w9.stoppen()
os.remove(merker_datei)

w10, ns10, log10 = ende_waechter("ende4")


def haengt_dann_ende():
    time.sleep(0.7)                       # echter Hänger (gemeldet) …
    ende_mod._shutdown(1.4)               # … dann beendet sich das Programm: kein Neustart


tk.after(0, haengt_dann_ende)
time.sleep(2.8)
t10 = open(log10, encoding="utf-8").read() if os.path.exists(log10) else ""
pruef("Hänger und dann Programmende: kein Neustart, „beendet sich“ vermerkt", w10.anzahl == 1 and not ns10
      and "beendet sich" in t10, (w10.anzahl, ns10, t10[-200:]))

# Signal: erst dem Wächter Bescheid, dann der bisherige Handler (Zynthian)
import signal as _signal  # noqa: E402
gerufen = []
_alt = _signal.getsignal(_signal.SIGTERM)
_signal.signal(_signal.SIGTERM, lambda n, f: gerufen.append(n))
w11, ns11, log11 = ende_waechter("ende5")
_vorher_w = waechter._laufend["w"]
waechter._laufend["w"] = w11
waechter.signal_einhaengen((_signal.SIGTERM,))
os.kill(os.getpid(), _signal.SIGTERM)
time.sleep(0.3)
pruef("SIGTERM: Wächter weiß Bescheid, Zynthians Handler läuft trotzdem", gerufen == [_signal.SIGTERM]
      and (w11.ende or "").startswith("Signal"), (gerufen, w11.ende))
_signal.signal(_signal.SIGTERM, _alt)
waechter._laufend["w"] = _vorher_w
w11.stoppen()
pruef("wechsel_gilt(): Format „<bis> <wer>“ wie dj/merker.py, Unsinn (> 1 h) zählt nicht",
      waechter.wechsel_gilt(merker_datei) == "" and (open(merker_datei, "w").write(f"{time.time() + 30:.0f} dj\n") and
      waechter.wechsel_gilt(merker_datei) == "Programmwechsel (dj)") and
      (open(merker_datei, "w").write(f"{time.time() + 7200:.0f} dj\n") and waechter.wechsel_gilt(merker_datei) == ""))
os.remove(merker_datei)

# ---------------------------------------------------------------------------------------------------------------
# (b) Umgebaute Stellen blockieren nicht mehr, wenn das Werkzeug dahinter 10 s hängt
# ---------------------------------------------------------------------------------------------------------------
from zynsimple import helfer, dj, extras, geraete  # noqa: E402


def haengt(*a, **k):
    time.sleep(10)
    raise subprocess.TimeoutExpired("ersatz", 10)


log_c = os.path.join(TMP, "c", "haenger.log")
w3 = tk.im_tk(lambda: waechter.Waechter(tk, datei=log_c, settings={"haenger_neustart": False}).starten())
time.sleep(0.8)
_run, _call = subprocess.run, subprocess.call
subprocess.run = haengt
subprocess.call = haengt
_sticks = dj.stick_modul().sticks
dj.stick_modul().sticks = lambda *a, **k: (time.sleep(10), [])[1]

# Autosave: fsync hängt 10 s
_fsync = os.fsync
os.fsync = lambda fd: time.sleep(10)


class SM:
    last_state_snapshot_fpath = os.path.join(TMP, "last_state.zss")
    def is_busy(self): return False
    def get_state(self): return {"chains": {"1": {}, "2": {}}}


x = object.__new__(extras.Extras)
x.b = types.SimpleNamespace(sm=SM(), cm=types.SimpleNamespace(chains={0: 1, 1: 2}))
x.autosave_info = {"enabled": True, "last": None, "error": None}
x._boot, x._last_hash, x.state = time.monotonic() - 100, None, {"sync": {}}
extras.STATE_FILE = os.path.join(TMP, "zynsimple_state.json")

# Geräte: JACK-Anmeldung hängt 10 s
jack_ersatz = types.ModuleType("jack")
jack_ersatz.Client = lambda *a, **k: (time.sleep(10), None)[1]
sys.modules["jack"] = jack_ersatz
g = geraete.Geraete(types.SimpleNamespace(), {})

STELLEN = [
    ("helfer.strom_gepuffert (vcgencmd)", helfer.strom_gepuffert),
    ("dj.samba_an (systemctl is-active smbd)", dj.samba_an),
    ("dj.stems_status_gepuffert (systemctl is-active zynsimple-stems)", dj.stems_status_gepuffert),
    ("dj.musik_stick_gepuffert (lsblk/Stick)", dj.musik_stick_gepuffert),
    ("dj.sticks_anzahl_gepuffert (Stick-Liste im Stick-Fenster)", dj.sticks_anzahl_gepuffert),
    ("Extras.autosave (fsync auf die Karte)", lambda: x.autosave(force=True)),
    ("Extras._save (Zustand)", x._save),
    ("Geraete.start (JACK-Anmeldung)", g.start),
    ("helfer.auftritt_stick über aufnahme_umschalten (os.walk /media)",
     lambda: hintergrund.gepuffert("auftritt_stick", lambda: time.sleep(10), 10.0, None)),
]
for name, fn in STELLEN:
    zeiten = []
    for _ in range(3):              # mehrmals hintereinander – auch der zweite Aufruf wartet nicht
        def mess(fn=fn):
            t0 = time.monotonic()
            try:
                fn()
            except Exception as e:
                return ("fehler", e)
            return time.monotonic() - t0
        zeiten.append(tk.im_tk(mess))
    ok = all(isinstance(z, float) and z < 0.3 for z in zeiten)
    pruef(f"wartet nicht: {name}", ok, zeiten)

schlaege_vorher = w3.letzter
time.sleep(1.5)
pruef("Oberflächen-Takt läuft weiter, während die Werkzeuge hängen", w3.letzter > schlaege_vorher and w3.anzahl == 0,
      (w3.anzahl, open(log_c, encoding="utf-8").read()[:400] if os.path.exists(log_c) else ""))
pruef("solange nichts gemessen ist: „…“ statt eines Werts", helfer.strom_gepuffert() == hintergrund.WARTET)

# Rückmeldungen aus dem Hintergrund kommen im Tk-Faden an (nie Tk aus einem anderen Faden)
faeden = []
hintergrund.ausfuehren(lambda: "fertig", lambda ok, wert: faeden.append((ok, wert, threading.current_thread().name)))
time.sleep(1.2)                     # der Herzschlag des Wächters holt sie ab
pruef("ausfuehren(): Rückmeldung läuft im Tk-Faden", faeden == [(True, "fertig", "tk-ersatz")], faeden)

subprocess.run, subprocess.call, os.fsync = _run, _call, _fsync
dj.stick_modul().sticks = _sticks
pruef("Schreiber: Zustand landet trotzdem auf der Karte, sobald fsync wieder geht",
      hintergrund.schreiber_warten(15) and os.path.exists(extras.STATE_FILE) and os.path.exists(SM.last_state_snapshot_fpath))

# Gepufferter Wert kommt an, sobald das Werkzeug antwortet
hintergrund.veraltet("strom")
subprocess.run = lambda *a, **k: types.SimpleNamespace(stdout="throttled=0x50000\n")
helfer.strom_gepuffert()
time.sleep(0.5)
st = helfer.strom_gepuffert()
subprocess.run = _run
pruef("gepuffert(): neuer Messwert ist da, sobald das Werkzeug antwortet", isinstance(st, dict) and st["seit_start"], st)

# Beim Hänger zusätzlich Strom/Drossel, CPU-Takt und passende Kernel-Meldungen (nie wartend)
_dr = os.path.join(TMP, "get_throttled")
with open(_dr, "w") as _f:
    _f.write("0x50005\n")
waechter.DROSSEL_DATEI = _dr
_tk = os.path.join(TMP, "scaling_cur_freq")
with open(_tk, "w") as _f:
    _f.write("1500000\n")
waechter.TAKT_DATEI = _tk
_z = waechter.Waechter.drossel_jetzt()
pruef("Hänger-Zusatz: Strom jetzt (Unterspannung/gedrosselt) und CPU-Takt stehen drin",
      "Unterspannung JETZT" in _z and "gedrosselt JETZT" in _z and "seit Start Unterspannung" in _z and "1500 MHz" in _z, _z)
waechter.DROSSEL_DATEI = os.path.join(TMP, "gibt-es-nicht")
waechter.TAKT_DATEI = os.path.join(TMP, "gibt-es-nicht")
pruef("Hänger-Zusatz: ohne Pi (keine Dateien) einfach nichts", waechter.Waechter.drossel_jetzt() == "")
waechter.KMSG = os.path.join(TMP, "gibt-es-nicht")
pruef("Hänger-Zusatz: Kernel-Meldungen ohne /dev/kmsg → nichts, kein Fehler", waechter.Waechter.kernel_meldungen() == "")
pruef("Kernel-Muster: Grafik-/Strom-Meldungen ja, „capacity change“ nicht",
      bool(waechter.KERNEL_MUSTER.search("v3d 1002000000.v3d: MMU error from client CLE"))
      and bool(waechter.KERNEL_MUSTER.search("hwmon hwmon2: Undervoltage detected!"))
      and bool(waechter.KERNEL_MUSTER.search("[drm:vc4_crtc] *ERROR* flip_done timed out"))
      and not waechter.KERNEL_MUSTER.search("vdb: detected capacity change from 1 to 2"))

# ---------------------------------------------------------------------------------------------------------------
# 11.70: Tasten tauschen / Hotkey anlernen schreiben (Sperre + fsync) nicht mehr im Tk-Faden – steht die Karte, geht
# die Oberfläche nach 0,25 s weiter und die Meldung kommt nach (hintergrund.ausfuehren_kurz).
# ---------------------------------------------------------------------------------------------------------------
_erg = []
_t0 = time.time()
_sofort = hintergrund.ausfuehren_kurz(lambda: 7, lambda ok, w: _erg.append((ok, w)))
pruef("kurze Arbeit: sofort fertig, Rückmeldung gleich (alles wie bisher)", _sofort is True and _erg == [(True, 7)] and time.time() - _t0 < 0.2, _erg)
_erg.clear()
_t0 = time.time()
_sofort = hintergrund.ausfuehren_kurz(lambda: (time.sleep(1.2), "spät")[1], lambda ok, w: _erg.append((ok, w)))
_dauer = time.time() - _t0
pruef("Karte steht (Schreiben braucht 1,2 s): der Tk-Faden wartet höchstens 0,25 s", _sofort is False and _dauer < 0.6 and not _erg, f"{_dauer:.2f} s {_erg}")
time.sleep(1.4)
hintergrund.abholen()
pruef("… die Rückmeldung kommt nach, genau einmal", _erg == [(True, "spät")], _erg)
_erg.clear()
hintergrund.ausfuehren_kurz(lambda: 1 / 0, lambda ok, w: _erg.append((ok, type(w).__name__)))
pruef("Fehler beim Schreiben landet in der Rückmeldung, nicht im Tk-Faden", _erg == [(False, "ZeroDivisionError")], _erg)
with open(os.path.join(REPO, "zynsimple", "tastenseiten.py"), encoding="utf-8") as _f:
    _ts = _f.read().splitlines()
_direkt = [z.strip() for z in _ts if any(k in z for k in ("tb.tauschen(", "tb.zuruecksetzen(", "km.setzen(", "km.speichern(", "km.entfernen("))
           and "lambda" not in z]
pruef("Tasten-Seiten: kein Schreiben mehr direkt im Tk-Faden (Tauschen, Zurücksetzen, Anlernen, Rückgängig, Löschen)", not _direkt, _direkt)

tk.lauf = False
print("\nHänger-Test:", "alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
