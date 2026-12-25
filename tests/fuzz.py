"""Fuzz-Test für ZynSimple: drückt zufällig alle Tasten, Regler und Bildschirm-Knöpfe in allen Ansichten.

Prüft: keine Abstürze (auch nicht im Log), und aus jeder Ansicht führt BACK zurück ins Mischpult.
Aufruf (im Repo):  python3 tests/fuzz.py [schritte] [seed]      → Rückgabe 1, wenn etwas schiefging
Läuft automatisch bei jedem Hochladen (GitHub Actions, .github/workflows/test.yml)."""
import os as _os_ul
import tempfile as _tf_ul
_os_ul.environ.setdefault("ZS_UPDATE_PROTOKOLL", _os_ul.path.join(_tf_ul.mkdtemp(), "update.log"))   # nie ins Repo schreiben
import collections
import html
import logging
import os
import random
import sys
import tempfile
os.environ.setdefault("ZS_STEMS_LISTE", os.path.join(tempfile.mkdtemp(), "stems-liste.json"))   # nie die echte Liste
import threading
import time
import traceback

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
sys.path[:0] = [REPO, os.path.join(HIER, "stub"), os.path.join(REPO, "dj"), HIER]
SCHRITTE = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 1
random.seed(SEED)
os.environ["ZS_AUFTRITT"] = os.path.join(tempfile.mkdtemp(), "auftritt-modus")   # nie die echte Datei anfassen
import zynsimple.auftritt as _au_vorerst  # noqa: E402
_au_vorerst.ABGESCHALTET = False     # Auftritts-Modus ist vorerst abgeschaltet – hier wird sein Verhalten weiter geprüft
_zg_tmp = tempfile.mkdtemp()                                                       # gemeinsame Bibliothek: nie die echten Dateien
os.environ.update(ZG_DATEN=_zg_tmp, ZG_MIDI_WEG=os.path.join(_zg_tmp, "midi-weg.json"),
                  ZG_MIDI_AKTIV=os.path.join(_zg_tmp, "aktiv.json"), ZG_CHECK_LOG=os.path.join(_zg_tmp, "check.log"))
# Klangteppich: Übungsordner, nie bauen oder starten (der Klangkern hat eigene Tests: tests/klangteppich_test.py)
_kl_tmp = tempfile.mkdtemp()
os.environ.update(ZS_KLANG_DATEI=os.path.join(_kl_tmp, "klangteppich.json"), ZS_BEGLEITUNG=os.path.join(_kl_tmp, "begleitung.json"), ZS_GESANG_DATEI=os.path.join(_kl_tmp, "gesang.json"), ZS_KLANG_KEIN_KERN="1",
                  ZS_KLANG_KERN_ORDNER=os.path.join(_kl_tmp, "kern"), ZS_KLANG_SOCK=os.path.join(_kl_tmp, "k.sock"),
                  ZS_KLANG_ANTWORT=os.path.join(_kl_tmp, "a.sock"))
# Datenordner, den es nicht gibt: „⇄ Apps“ lädt dann nichts von GitHub und legt nichts unter /zynthian an
os.environ["ZS_MEIN"] = os.path.join(tempfile.mkdtemp(), "kein-zynthian")
_ap_tmp = tempfile.mkdtemp()                                                     # 📡 eigenes WLAN: nie die echten Dateien
os.environ.update(ZG_EIGENES_WLAN=os.path.join(_ap_tmp, "eigenes-wlan.json"), ZG_EIGENES_WLAN_STAND=os.path.join(_ap_tmp, "stand.json"))
with open(os.path.join(_ap_tmp, "stand.json"), "w", encoding="utf-8") as _f:    # eigenes WLAN an, Handy verbunden, aber noch keine
    __import__("json").dump({"modus": "an", "modus_text": "immer an", "gleichzeitig": False, "ssid": "Zynthian", "aktiv": True,   # Anfrage: die
               "geraet": "wlan0", "adresse": "10.42.0.1", "text": "an · „Zynthian“ · 10.42.0.1", "grund": "auf dem eingebauten Chip",
               "fehler": "", "letzte": "", "teilen": "kein Internet für Handys (gesperrt)", "funke": [], "zeit": time.time() + 1e6,
               "pruefung": {"gaeste": 1, "gaeste_ips": ["10.42.0.57"], "port": 8091, "dnsmasq": True, "adresse_da": True,
                            "zentrale_ok": True, "zentrale_text": "antwortet auf 10.42.0.1:8091 (3 ms)", "firewall": ""},
               "anfragen": {"zeit": 0, "ip": "", "pfad": "", "anzahl": 0, "ips": []}, "gaeste": 1}, _f)   # Karte mit Rat (3 Zeilen)
os.environ.setdefault("HOME", tempfile.mkdtemp())
# Hotkeys: Übungsdatei mit Kombinationen (2–3 Tasten, Tasten + Regler, einzelne Taste) – so läuft der Erkenner mit
os.environ["ZS_KOMBIS"] = os.path.join(tempfile.mkdtemp(), "tasten-kombis.json")
import json as _json  # noqa: E402
with open(os.environ["ZS_KOMBIS"], "w", encoding="utf-8") as _f:
    _json.dump({"mischer": [{"tasten": ["F2", "F1"], "aktion": "kanal_rechts"}, {"tasten": ["F3", "F4"], "aktion": "tap"},
                            {"tasten": ["F2", "F3", "F4"], "aktion": "stumm"}, {"tasten": ["F1", "DREH1"], "aktion": "d_laut"},
                            {"tasten": ["UP", "F1"], "aktion": "freeze"}, {"tasten": ["ZS3"], "aktion": "kanal_links"},
                            {"tasten": ["REC", "PLAY"], "aktion": "fx2"}, {"tasten": ["F4", "DREH3"], "aktion": "d_tempo"},
                            {"tasten": ["ALT", "UP"], "aktion": "szene_zurueck"}, {"tasten": ["DOWN", "DREH4"], "aktion": "d_summe"}]}, _f)
_KOMBIS_TEXT = open(os.environ["ZS_KOMBIS"], encoding="utf-8").read()

# ---------- Canvas-Ersatz ----------
from canvas_attrappe import C  # noqa: E402

# ---------- Speicher: Übungs-Ordner statt der echten Zynthian-Daten ----------
import importlib.util as _ilu  # noqa: E402
_SP_TMP = tempfile.mkdtemp()
_spec = _ilu.spec_from_file_location("zs_dj_speicher", os.path.join(REPO, "dj", "speicher.py"))
_SP = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_SP)
sys.modules["zs_dj_speicher"] = _SP
_SP.DATEN = _SP_TMP
_SP.DJ = os.path.join(_SP_TMP, "dj")
_SP.MUSIK = os.path.join(_SP.DJ, "MUSIK gekauft")
_SP.STEMS = os.path.join(_SP.MUSIK, "Stems")
_SP.DB = os.path.join(_SP.DJ, ".mixxx", "mixxxdb.sqlite")
_SP.AUFNAHMEN = os.path.join(_SP_TMP, "capture")
_SP.IMRES = os.path.join(_SP_TMP, "imres")
_SP._EIGEN = {os.path.realpath(_SP.STEMS)}
_SP.SYSTEM_BEFEHLE = []
_SP._system_reste = lambda: 50 << 20


def speicher_fuellen():
    for rel in ["Künstler A/Album 1/01 Lied.mp3", "Künstler A/Album 1/02 Lied.flac", "Künstler B/Album/x.mp3", "lose.mp3",
                "Stems/x.stem.mp4"]:
        q = os.path.join(_SP.MUSIK, rel)
        os.makedirs(os.path.dirname(q), exist_ok=True)
        if not os.path.exists(q):
            with open(q, "wb") as f:
                f.write(b"\0" * 70000)
    for rel in ["capture/auftritt-1.wav", "imres/seite.alt-20260101-1/a.txt", "imres/seite.alt-20260102-1/a.txt"]:
        q = os.path.join(_SP_TMP, rel)
        os.makedirs(os.path.dirname(q), exist_ok=True)
        if not os.path.exists(q):
            with open(q, "wb") as f:
                f.write(b"\0" * 2000000)


speicher_fuellen()
JOBS = []          # (fällig, id, fn)
JOB_N = [0]
UHR = [0.0]


class Canvas(C):  # noqa: F821
    def __init__(s, *a, **k):
        C.__init__(s, 800, 440)  # noqa: F821

    def bind(s, *a, **k): pass
    def grid(s, *a, **k): pass
    def config(s, *a, **k): pass
    configure = config
    def tag_bind(s, *a, **k): pass
    def lift(s, *a): pass
    def tag_lower(s, *a): pass
    def focus_set(s): pass
    def winfo_toplevel(s): return s
    def move(s, *a): pass
    # Texte mit Tag wiederfinden wie das echte Tk (bis 11.57 immer „nichts“: die Live-Zeile „Audio Handpan: …“ wurde im
    # Test bei jedem Takt neu angelegt statt umgeschrieben – je nach Zeitpunkt lagen zwei verschiedene Texte übereinander
    # und die Lesbarkeits-Prüfung war zufällig rot; am Gerät gab es das nicht)
    def create_text(s, *a, **k):
        i = C.create_text(s, *a, **{kk: v for kk, v in k.items() if kk != "tags"})
        tags = k.get("tags")
        if tags:
            if not hasattr(s, "_tags"):
                s._tags = {}
            for t in ((tags,) if isinstance(tags, str) else tuple(tags)):
                s._tags.setdefault(t, []).append(i)
        return i

    def find_withtag(s, t):
        ids = [i for i in getattr(s, "_tags", {}).get(t, ()) if i in s.items]
        if hasattr(s, "_tags") and t in s._tags:
            s._tags[t] = ids
        return tuple(ids)
    def gettags(s, i): return ()
    def cget(s, k): return ""
    def create_image(s, *a, **k): return s._add("")
    def create_window(s, *a, **k): return s._add("")
    def update_idletasks(s): pass
    def after(s, ms=0, fn=None, *args):
        if fn is None:
            return None
        JOB_N[0] += 1
        JOBS.append((UHR[0] + ms / 1000.0, JOB_N[0], lambda: fn(*args)))
        return f"after#{JOB_N[0]}"

    def after_cancel(s, jid):
        try:
            n = int(str(jid).split("#")[1])
        except Exception:
            return
        JOBS[:] = [j for j in JOBS if j[1] != n]

    def after_idle(s, fn, *a):
        return s.after(0, fn, *a)


import tkinter  # stub
tkinter.Canvas = Canvas
tkinter.PhotoImage = type("PhotoImage", (), {"__init__": lambda s, *a, **k: None})

FEHLER = collections.OrderedDict()


class Fang(logging.Handler):
    def emit(self, rec):
        if rec.levelno >= logging.ERROR:
            tb = "".join(traceback.format_exception(*rec.exc_info)) if rec.exc_info else rec.getMessage()
            schluessel = tb.strip().splitlines()[-1][:160] + " @ " + (
                [z for z in tb.splitlines() if "zynsimple" in z and "File" in z] or ["?"])[-1].strip()[:160]
            FEHLER.setdefault(schluessel, (tb, list(VERLAUF)[-12:]))


logging.getLogger().addHandler(Fang())
logging.getLogger().setLevel(logging.WARNING)


def _faden_fehler(a):
    """Ausnahme in einem Hintergrund-Faden (bis 11.58 sah der Test sie nicht – sie stand nur auf der Fehlerausgabe)."""
    tb = "".join(traceback.format_exception(a.exc_type, a.exc_value, a.exc_traceback))
    if "zynsimple" not in tb and "zyngemeinsam" not in tb and "/dj/" not in tb:
        return                                         # Fäden der Attrappen selbst
    FEHLER.setdefault(f"Faden „{a.thread.name if a.thread else '?'}“: " + tb.strip().splitlines()[-1][:160], (tb, list(VERLAUF)[-12:]))


threading.excepthook = _faden_fehler

from zynsimple import DEFAULTS  # noqa: E402
import zynsimple.screen as scr  # noqa: E402
import zynsimple.dj as dj_  # noqa: E402

VERLAUF = collections.deque(maxlen=40)


# ---------- Zynthian-Ersatz ----------
class ZG:
    def __init__(s):
        s.zynpot_pr_state = [0, 0, 0, 0]
        s.zynswitch_autolong_disabled = False
        class GS:
            def setup(self, *a, **k): VERLAUF.append(("grid_sel", a[:1]))
        s.screens = {"grid_sel": GS()}
        s._zs_modus = "simple"
        s._zs_settings = dict(DEFAULTS)
        s._zs_bridge = None
        s.alt = False
        s.current_screen = "zynsimple"
        s.chain_manager = None
        s.state_manager = None

    def get_alt_mode(s): return s.alt
    def show_screen(s, *a, **k): VERLAUF.append(("zyngui.show_screen", a))
    def show_screen_reset(s, *a, **k): VERLAUF.append(("zyngui.show_screen_reset", a))
    def close_screen(s, *a, **k): pass
    def show_keyboard(s, cb, text="", *a, **k): VERLAUF.append(("tastatur", text))
    def cuia_toggle_alt_mode(s, *a): s.alt = not s.alt
    def __getattr__(s, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return lambda *a, **k: None


def strip(i, name, kind="audio"):
    return {"id": i, "name": name, "kind": kind, "level": 0.7, "gain": 0 if kind != "main" else None, "mute": False,
            "solo": False if kind != "main" else None, "meter": [-12, -14, -6, -8], "preset": None,
            "fx": [] if kind == "main" else [{"i": 0, "name": "Kompressor", "on": True, "kind": "comp"},
                                             {"i": 1, "name": "Delay", "on": False, "kind": "delay", "sync": "1/4."},
                                             {"i": 2, "name": "Hall", "on": True, "kind": "reverb"}],
            "freeze": False if kind != "main" else None, "throw": False}


class Hy:
    vorne = False
    phase = None
    fehler = None
    mixxx_spielt = False
    def laeuft(s): return random.random() < 0.5
    def status(s): return {"an": False, "moeglich": True, "fehler": None, "phase": None}
    def decks(s): return [{"geladen": 1, "laeuft": 1, "titel": "A", "kuenstler": "B", "bpm": 120.0, "pos": .3, "rest": 100,
                           "key_id": 22, "tonart": "Am"}, {}]
    def laden(s, *a): time.sleep(0.01); return "ok"
    def play(s, *a): pass
    def zeigen(s): pass
    def verstecken(s): pass
    def starten(s): return "startet"
    def stoppen(s): return "stopp"


class PF:
    def live_slots(s, c): return [0, 1, 2, 3]
    def slot_info(s, c, sl): return {"name": ["Tiefe", "Hall", "Echo", "Filter"][sl], "kind": "x", "value": 0.4, "text": "40 %"}
    def __getattr__(s, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return lambda *a, **k: None


class Tracks:
    def info(s, cid):
        return {"id": cid, "name": "Handpan", "title": "", "kind": "audio", "can_delete": True, "left": False, "right": True,
                "n_inputs": 2, "inputs": [1], "midi_chan": None, "fx": ["Low-Cut", "Kompressor", "Delay", "Hall"],
                "can_dup": True, "can_undo": True, "used": {}}
    def __getattr__(s, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return lambda *a, **k: 5


LOOP = {"tasten": [{"key": "record", "label": "● Aufnehmen", "on": True}, {"key": "overdub", "label": "＋", "on": False},
                   {"key": "trigger", "label": "▶", "on": False}, {"key": "mute", "label": "◼", "on": False},
                   {"key": "undo", "label": "↶", "on": False}, {"key": "clear", "label": "✕", "on": False},
                   {"key": "_state", "label": "Aufnahme"}],
        "takt": {"takte": 2, "loops": 2, "max_loops": 6, "gewaehlt": 2, "kann_takt": True}}


class Bridge:
    perform = PF()
    extras = None
    vangelis = True
    geraete = None
    tracks = Tracks()
    hybrid = Hy()
    cm = None

    def snapshot(s, *a, **k):
        st = [strip(1, "Handpan"), strip(2, "Didgeridoo"), strip(3, "Gesang"), strip(4, "Synth", "midi"), strip(0, "Summe", "main")]
        if random.random() < 0.1:
            st = [strip(0, "Summe", "main")]
        return {"strips": st, "scenes": {"1": 1, "2": 1}, "last_scene": "1", "morph_beats": 4, "tempo": 96,
                "sys": {"dsp": 23, "cpu": 31, "temp": 52},
                "szene_undo": {"n": "2", "left": 7, "leer": False} if random.random() < 0.3 else None}

    def _chain(s, cid): return type("Ch", (), {"chain_id": cid, "title": "x", "audio_slots": [], "midi_chan": 0})()
    def _name(s, c): return "Handpan"
    def _ctrl(s, *a, **k): return None
    def _fx_procs(s, *a, **k): return []

    def action(s, cid, op, v=None):
        VERLAUF.append(("action", cid, op, v))
        if op == "hf_autogain_info":
            return {"phase": random.choice(["hoeren", "fertig", "fehler"]), "rest": 6.2, "peak": -14, "text": "x"}
        if op == "scene_undo":
            return {"n": "2"}
        if op == "hf_looper":
            return LOOP
        if op in ("presets", "browse", "fx_list", "hf_presets"):
            return {"items": [{"name": "A", "id": 1}], "liste": []}
        return {}


# ---------- Bildschirm bauen ----------
import zyngui.zynthian_gui_config as cfg  # noqa: E402
# Pfeiltasten wie am V5 belegen (nur hier im Test): ▲ ◀ ▼ ▶ auf den Tasten 17, 20, 21, 22 – so drückt (und hält) der Zufall sie auch
cfg.custom_switch_ui_actions = list(cfg.custom_switch_ui_actions)
for _i, _a in ((17, "ARROW_UP"), (20, "ARROW_LEFT"), (21, "ARROW_DOWN"), (22, "ARROW_RIGHT")):
    cfg.custom_switch_ui_actions[_i - 4] = {"S": _a, "B": _a, "L": ""}
TASTE_HOCH, TASTE_RUNTER = 17, 21
if os.environ.get("ZS_LESBAR"):
    cfg.font_family = "Audiowide"          # die Schrift am Gerät – nur sie zeigt, ob Texte wirklich passen
    C.formen_bewegen = True                # Formen verschieben wie das echte Tk, sonst stimmen die Felder nicht
import builtins
builtins._ZG = ZG()
HOTKEYS = collections.Counter()           # welche Hotkey-Aktionen der Zufall ausgelöst hat
_ka, _kd = scr.zynsimple_screen.kombi_aktion, scr.zynsimple_screen.kombi_drehen
scr.zynsimple_screen.kombi_aktion = lambda self, a, an: (HOTKEYS.update(["A:" + a]), _ka(self, a, an))[1]
scr.zynsimple_screen.kombi_drehen = lambda self, a, d: (HOTKEYS.update(["D:" + a]), _kd(self, a, d))[1]
o = scr.zynsimple_screen(Bridge(), dict(DEFAULTS))
o.settings["splash"] = False
o.splash_done = True
o.set_addr = {"url": "http://x:8090", "ip": "1.2.3.4"}
import zynsimple.settings as st_  # noqa: E402
st_.save_intern = lambda *a, **k: None
st_.save = lambda *a, **k: None
try:
    import zynsimple.updater as up
    up.status.update(current="6.8", latest="6.8", available=False)
except Exception:
    pass


class BM:
    def suche(s, **k):
        t = [{"id": i, "artist": "Künstler", "title": f"Titel {i}", "bpm": 120 + i, "tonart": "Am", "key_id": 22, "sterne": i % 5,
              "dauer": 200} for i in range(random.choice([0, 3, 12]))]
        return {"titel": t[:k.get("limit", 60)], "gesamt": len(t), "treffer": len(t)}


dj_.bibliothek_modul = lambda: BM()
# 📶 WLAN: nachgestellter NetworkManager (nie das echte nmcli), Verbinden dauert kurz (die Oberfläche wartet nie)
from nmcli_attrappe import NmAttrappe  # noqa: E402
_wl = dj_.wlan_modul()
NM = NmAttrappe()
_wl._nm = NM
_wl.da = lambda: True
_wl.lan.SYS_NET = os.path.join(tempfile.mkdtemp(), "net")      # LAN nachgebaut: Kabel steckt (nie das des Testrechners)
for _n, _w in (("type", "1"), ("carrier", "1"), ("speed", "100"), ("ip4", "10.0.0.9")):
    os.makedirs(os.path.join(_wl.lan.SYS_NET, "eth0"), exist_ok=True)
    open(os.path.join(_wl.lan.SYS_NET, "eth0", _n), "w").write(_w + "\n")
# 🎧 Bluetooth: Attrappe statt bluetooth.py (nie das echte bluetoothctl oder apt), Befehle dauern kurz
from bt_attrappe import BtAttrappe  # noqa: E402
_btv = dj_.bluetooth_verwalter_modul()
BT = BtAttrappe(eingerichtet=False, langsam=0.01)
_btv.befehl_ausfuehren = BT
_btv.DAUERTEST = os.path.join(tempfile.mkdtemp(), "dauertest.laeuft")
_tb = dj_.tasten_modul()
_tb.DATEI = os.path.join(tempfile.mkdtemp(), "tasten.json")   # nie die echte Datei anfassen
o.data = Bridge().snapshot()
o.strips = o.data["strips"]
try:
    o.show()
except Exception:
    FEHLER.setdefault("show()", (traceback.format_exc(), []))
o.mode = "mix"
o.draw()


# ---------- Eingaben ----------
class Ev:
    def __init__(s, x, y): s.x, s.y = x, y


def alle_hits():
    out = []
    for n in dir(o):
        if n.endswith("hits"):
            v = getattr(o, n, None)
            if isinstance(v, list):
                for h in v:
                    if isinstance(h, (tuple, list)) and len(h) >= 4 and all(isinstance(z, (int, float)) for z in h[:4]):
                        out.append(h)
    return out


TASTEN = list(range(4, 36))
MODI = collections.Counter()


def schritt():
    MODI[o.mode] += 1
    r = random.random()
    if r < 0.40:
        hs = alle_hits()
        if hs and random.random() < 0.85:
            h = random.choice(hs)
            x, y = (h[0] + h[2]) / 2, (h[1] + h[3]) / 2
        else:
            x, y = random.uniform(0, 800), random.uniform(0, 440)
        VERLAUF.append(("tap", o.mode, round(x), round(y)))
        o.on_press(Ev(x, y))
        if random.random() < 0.15:
            o.on_motion(Ev(x + random.uniform(-80, 80), y + random.uniform(-80, 80)))
        if random.random() < 0.1:
            zeit(random.choice([0.6, 1.2, 2.5]))
        o.on_release(Ev(x, y))
    elif r < 0.55:
        # mehrere Tasten zusammen (Hotkeys) – mit Wartezeit dazwischen und manchmal einem Regler
        tasten = random.sample([t_ for t_ in TASTEN if t_ >= 4][:20], random.choice([2, 2, 3]))
        for i in tasten:
            VERLAUF.append(("taste", o.mode, i, "P"))
            o.switch(i, "P")
            if random.random() < 0.3:
                zeit(random.choice([0.1, 0.6]))
        if random.random() < 0.4:
            d = random.choice([-3, 1, 2])
            VERLAUF.append(("regler", o.mode, 0, d))
            o.zynpot_cb(random.randrange(4), d)
        for i in reversed(tasten):
            t = random.choice("SSBL")
            VERLAUF.append(("taste", o.mode, i, t))
            o.switch(i, t)
    elif r < 0.70:
        i = random.choice(TASTEN)
        seq = random.choice([["P", "S"], ["P", "B"], ["P", "L"], ["S"], ["P"], ["B"], ["L"]])
        for t in seq:
            VERLAUF.append(("taste", o.mode, i, t))
            o.switch(i, t)
            if t == "P" and random.random() < 0.3:
                zeit(random.choice([0.5, 1.6, 3.2]))
    elif r < 0.82:
        i = random.randrange(4)
        d = random.choice([-5, -1, 1, 1, 3, 12])
        VERLAUF.append(("dreh", o.mode, i, d))
        o.zynpot_cb(i, d)
    elif r < 0.88:
        p = (random.randrange(4), random.choice("SBL"))
        VERLAUF.append(("drueck", o.mode, p))
        o.cuia_v5_zynpot_switch([p[0], p[1]] if random.random() < 0.5 else f"{p[0]},{p[1]}")
    elif r < 0.92:
        t = random.choice(["S", "B", "L"])
        VERLAUF.append(("sel", o.mode, t))
        o.switch_select(t)
    elif r < 0.94:
        VERLAUF.append(("back_action", o.mode))
        o.back_action()
    elif r < 0.96:
        o.zyngui.alt = not o.zyngui.alt
        VERLAUF.append(("alt", o.zyngui.alt))
    elif r < 0.97:
        zeit(random.choice([0.1, 1.0, 5.0, 40.0]))
    else:
        # direkt in einen Modus springen (damit alle Seiten oft genug drankommen)
        ziel = random.choice(["track", "newtrack", "settings", "tool_autogain", "tool_tuner", "tool_looper", "xy", "fxview",
                              "help", "more", "tasten", "hotkeys", "hklernen", "editor", "lernen", "geraetneu", "speicher", "speicher_musik",
                              "playlists", "wlan", "wlanpw", "bluetooth", "klang", "klang_morph", "klang_gesten",
                              "klang_toene", "klang_rhythmus", "klang_bearbeiten", "begleitung", "gesang", "gesang_ton",
                              "midiweg", "buehnencheck", "anschluesse", "apps", "update_laeuft", "update_fertig", "wechsel"])
        VERLAUF.append(("springe", ziel))
        if ziel == "track": o.open_track(1)
        elif ziel == "newtrack": o.open_newtrack()
        elif ziel == "settings": o.open_settings()
        elif ziel.startswith("tool_"): o.open_tool(ziel[5:], 1)
        elif ziel == "xy": o.open_xy(1)
        elif ziel == "fxview": o.open_fxview()
        elif ziel == "help": o.open_help()
        elif ziel == "more": o.open_more()
        elif ziel == "tasten": o.open_tasten(random.choice(["mischer", "dj", "barden"]))
        elif ziel == "hotkeys": o.open_hotkeys(random.choice(["mischer", "dj", "barden", "tekk"]))
        elif ziel == "hklernen": o.open_hotkeys(random.choice(["mischer", "dj"])); o._hk_lernen(random.choice(["tap", "d_laut", "playA", "d_lautA", "stumm"]))
        elif ziel == "editor": o.open_editor(1, random.randrange(3))
        elif ziel == "browser": o.open_browser(1)
        elif ziel == "synth": o.open_synth_browser()
        elif ziel == "lernen": o.open_lernen()
        elif ziel == "geraetneu": o.mode = "mix"; o.neues_geraet(random.choice(["Keytar", "Arturia BeatStep Pro"]))
        elif ziel == "speicher": speicher_fuellen(); o.open_speicher()
        elif ziel == "playlists": o.open_playlists()
        elif ziel == "klang": o.open_klang(random.choice(["auswahl", "wuerfel"]))
        elif ziel == "klang_morph": o.open_klang("morph")
        elif ziel == "klang_gesten": o.open_klang("steuerung")
        elif ziel == "klang_toene": o.open_klang("toene")
        elif ziel == "klang_rhythmus": o.open_klang("rhythmus")
        elif ziel == "klang_bearbeiten":
            o.open_klang("auswahl")
            if o.kl is not None:
                o.kl.waehlen(0, 0)
                o._kl_aktion("bearbeiten", None)
                o._kl_neu()
        elif ziel == "begleitung": o.open_begleitung()
        elif ziel == "midiweg": o.open_midiweg()
        elif ziel == "buehnencheck": o.open_buehnencheck(starten=random.random() < 0.3)
        elif ziel == "anschluesse": o.open_anschluesse()
        elif ziel == "apps": o.open_apps()
        # „… startet …“ / „… wird geladen …“ (anderes Programm oder Update im Gang) und die fertige Meldung: nie eine Sackgasse
        elif ziel == "update_laeuft": o.show_update("DJ-Pult startet …", "Zurück: BACK 3 s halten")
        elif ziel == "update_fertig": o.show_update("Kein Update gefunden", "Antippen zum Schließen", error=random.random() < 0.5, done=True)
        elif ziel == "wechsel": o._wechsel_schirm("Barden Beats startet …", "dauert etwa 20–30 Sekunden")
        elif ziel == "gesang": o.open_gesang("effekte")
        elif ziel == "gesang_ton": o.open_gesang("ton")
        elif ziel == "wlan": o.open_wlan()
        elif ziel == "bluetooth": o.open_bluetooth()
        elif ziel == "wlanpw": o.open_wlan(suchen=False); o.open_wlanpw({"ssid": "Proberaum", "sicherheit": "WPA2"})
        elif ziel == "speicher_musik": o.open_stick(None, bereich=random.choice(["musik", "aufnahmen"]))



KAPUTT = collections.Counter()
SCHRITT_NR = [0]


def datei_kaputt():
    """Eine der Dateien, die das Mischpult liest, ist plötzlich halb, leer, Müll oder etwas anderes als erwartet
    (Strom weg beim Schreiben, Karte voll, ein anderes Programm schrieb Unsinn): nie eine Ausnahme, nie eine Sackgasse."""
    kandidaten = [os.environ["ZG_MIDI_WEG"], os.environ["ZG_MIDI_AKTIV"], os.environ["ZS_KOMBIS"], _tb.DATEI,
                  os.environ["ZS_KLANG_DATEI"], os.environ["ZS_BEGLEITUNG"], os.environ["ZG_EIGENES_WLAN"],
                  os.environ["ZG_EIGENES_WLAN_STAND"]]
    if SCHRITT_NR[0] < SCHRITTE * 0.7:                 # die Übungs-Hotkeys erst gegen Ende (sonst löst der Zufall keine mehr aus)
        kandidaten.remove(os.environ["ZS_KOMBIS"])
    pfad = random.choice([k for k in kandidaten if k])
    if random.random() < 0.3:
        pfad += ".bak"
    art = random.choice(["leer", "halb", "muell", "liste", "zahl", "null", "nullen", "weg", "falsche_typen"])
    try:
        alt = open(pfad, "rb").read()
    except OSError:
        alt = b'{"a": 1}'
    try:
        if art == "weg":
            os.remove(pfad)
        else:
            inhalt = {"leer": b"", "halb": alt[:max(1, len(alt) // 2)], "muell": b"\xff\xfe{]kaputt", "liste": b"[1, 2, 3]",
                      "zahl": b"7", "null": b"null", "nullen": b"\0" * max(8, len(alt)),
                      "falsche_typen": b'{"mischer": 5, "quellen": "x", "ziele": null, "wege": {"a": 1}, "takt": [], '
                                       b'"ansicht": 3, "an": "ja", "modus": 9, "ssid": 4, "passwort": [], "stil": {}, '
                                       b'"klang": 1, "schichten": "x", "gesten": 2, "rhythmus": 7, "zeit": "x", "dj": [1], "barden": "x", '
                                       b'"tekk": [{"tasten": ["F1", ["x"]], "aktion": "tap"}, {"tasten": 5}, 7]}'}[art]
            if art == "falsche_typen" and random.random() < 0.5:
                inhalt = b'{"mischer": [{"tasten": ["F1", {"a": 1}], "aktion": "tap"}, {"tasten": "F1", "aktion": 3}, null, ' \
                         b'{"tasten": ["F2", "F3"], "aktion": "tap", "halten": [1]}], "dj": {"F1": ["x"], "F2": 5, "ZZ": "F1"}}'
            with open(pfad, "wb") as f_:
                f_.write(inhalt)
    except OSError:
        return
    KAPUTT[art] += 1
    VERLAUF.append(("datei_kaputt", os.path.basename(pfad), art))


def zeit(sek):
    VERLAUF.append(("zeit", sek))
    UHR[0] += sek
    for _ in range(200):
        faellig = sorted([j for j in JOBS if j[0] <= UHR[0]], key=lambda j: j[0])
        if not faellig:
            break
        j = faellig[0]
        JOBS.remove(j)
        try:
            j[2]()
        except Exception:
            FEHLER.setdefault("after: " + traceback.format_exc().strip().splitlines()[-1],
                              (traceback.format_exc(), list(VERLAUF)[-12:]))


SACKGASSE = collections.Counter()
# Bühnen-Check im Zufallsteil: kurze Zeiten, damit kein Check-Faden in die festen Abläufe hineinläuft
try:
    _bc0 = o._bc()
    if _bc0 is not None:
        _bc0.warten_s, _bc0.clock_s = 0.6, 0.2
except Exception:
    pass

_LESBAR = None
if os.environ.get("ZS_LESBAR"):                        # Lesbarkeit prüfen: ZS_LESBAR=bericht.json python3 tests/fuzz.py
    import lesbar as _lesbar_mod
    _LESBAR = _lesbar_mod.Sammler()


def _lesbar_name():
    m = str(o.mode)
    teile = [m]
    if m == "settings":
        teile.append(str(getattr(o, "set_page", "")))
    if m == "help":
        teile.append(f"seite{getattr(o, 'help_page', 0)}")
    if getattr(o, "tip_items", None):
        teile.append("+Tipps")
    if getattr(o, "help_mode", None):
        teile.append("+Hilfe")
    return " ".join(teile)


for n in range(SCHRITTE):
    if _LESBAR is not None:
        try:
            _LESBAR.bild(o.canvas, _lesbar_name())
            _bl = getattr(o, "_hilfe_blasen", None) if o.mode == "help" else None
            for _i, _a in enumerate(_bl or []):
                for _b in (_bl or [])[_i + 1:]:
                    if min(_a[2], _b[2]) - max(_a[0], _b[0]) > 6 and min(_a[3], _b[3]) - max(_a[1], _b[1]) > 6:
                        _LESBAR.probleme[("Blase über Blase", "help", str(_a))] = ("Blase über Blase", "help", str(_a), str(_b))
        except Exception as _e:
            print("Lesbarkeit:", _e)
    SCHRITT_NR[0] = n
    try:
        if random.random() < 0.012:
            datei_kaputt()
        schritt()
    except Exception:
        tb = traceback.format_exc()
        letzte = [z for z in tb.splitlines() if "zynsimple" in z and "File" in z]
        k = tb.strip().splitlines()[-1][:160] + " @ " + (letzte[-1].strip()[:160] if letzte else "?")
        FEHLER.setdefault(k, (tb, list(VERLAUF)[-12:]))
    # kommt man aus jedem Modus mit BACK wieder in den Mischer?
    if n % 50 == 49:
        m0 = o.mode
        for _ in range(6):
            if o.mode == "mix":
                break
            try:
                o.switch(16, "P"); o.switch(16, "S")   # BACK
            except Exception:
                FEHLER.setdefault("BACK: " + traceback.format_exc().strip().splitlines()[-1], (traceback.format_exc(), list(VERLAUF)[-12:]))
                break
        if o.mode != "mix":
            SACKGASSE[(m0, o.mode)] += 1

# Nacht-Analyse: das Nacht-Bild (Gans) zeichnet sich in allen Zuständen ohne Fehler
try:
    _nd = tempfile.mkdtemp()
    o.NACHT, o.ANALYSE_STAND = os.path.join(_nd, "nacht"), os.path.join(_nd, "stand.json")
    open(o.NACHT, "w").close()
    for _st in ({"aktuell": "Künstler - Ein sehr langer Titel mit Überlänge.mp3", "offen": 300, "fertig": 12},
                {"pause": True, "grund": "Mixxx läuft", "offen": 3, "fertig": 1}, {}, {"offen": 0, "fertig": 5}):
        with open(o.ANALYSE_STAND, "w") as _f:
            _json.dump(_st, _f)
        o._nacht_cache = None
        o.mode = "mix"; o.last_input = 0; o.start_idle()
        for _ in range(5):
            o.draw_nacht()
            zeit(0.2)
    o.STEMS_STAND = os.path.join(_nd, "stems.json"); o.NACHT_WAHL = os.path.join(_nd, "wahl"); o.NACHT_AUS = os.path.join(_nd, "aus")
    open(o.NACHT_WAHL, "w").write("alles")
    with open(o.STEMS_STAND, "w") as _f:
        _json.dump({"aktuell": "Titel.mp3", "prozent": 40, "warteschlange": 7}, _f)
    with open(o.ANALYSE_STAND, "w") as _f:
        _json.dump({"offen": 0, "fertig": 9}, _f)
    o._nacht_cache = None; o.draw_nacht()
    open(o.NACHT_AUS, "w").write(str(time.time() + 100)); o._nacht_cache = None; o.draw_nacht()
    o.paint_leds(type("WS", (), {"wsleds": [0] * 20, "num_leds": 20, "create_color": staticmethod(lambda r, g, b: (r, g, b))})())
    o.stop_idle()
    # Ruhebild ohne Nacht-Analyse: Teich mit Ente, die Tasten-LEDs wandern (die hellste Taste wechselt mit der Zeit)
    os.remove(o.NACHT); o._nacht_cache = None
    o.mode = "mix"; o.last_input = 0; o.start_idle()
    _ws = type("WS", (), {"wsleds": [0] * 20, "num_leds": 20, "create_color": staticmethod(lambda r, g, b: (r, g, b))})()
    _hellste = set()
    for _k in range(6):
        o.anim["t0"] -= 7
        o.draw_idle()
        o.paint_leds(_ws)
        _hellste.add(max(range(20), key=lambda i: sum(_ws.wsleds[i])))
    if len(_hellste) < 3:
        raise AssertionError(f"Ruhebild: die hellste Taste wechselt nicht {_hellste}")
    if "ente_x" not in o.anim:
        raise AssertionError("Ruhebild: keine Ente")
    # flüssig: nach dem ersten Bild wird nur verschoben/umgefärbt, nicht alles neu gebaut (bis 10.98: ~250 neue Elemente
    # je Bild, 20× pro Sekunde – der X-Server kam nicht nach, das Mischpult „stand“ im Ruhebild alle paar Sekunden)
    o.draw_idle()
    _n0, _da0 = o.canvas.n, len(o.canvas.find_all())
    for _k in range(10):
        o.anim["t0"] -= 0.066
        o.draw_idle()
    _neu = o.canvas.n - _n0
    if _neu > 10 * 20:
        raise AssertionError(f"Ruhebild nicht flüssig: {_neu} neue Elemente in 10 Bildern (bei {_da0} Elementen)")
    print(f"Ruhebild flüssig: {_neu} neue Elemente in 10 Bildern (von {_da0})")
    # nach Hängern schont das Ruhebild die Grafik: 1 Hänger → höchstens 4 Bilder/s, ab 3 → 1 Bild/s; ohne → normal
    from zynsimple import waechter as _wae
    _wae.HAENGER_ZEITEN[:] = []
    o.draw_idle()
    _t0 = o.anim["takt_s"]
    _wae.HAENGER_ZEITEN.append(time.monotonic())
    o.draw_idle()
    _t1 = o.anim["takt_s"]
    _wae.HAENGER_ZEITEN.extend([time.monotonic()] * 2)
    o.draw_idle()
    _t3 = o.anim["takt_s"]
    _wae.HAENGER_ZEITEN[:] = [time.monotonic() - 700] * 3
    o.draw_idle()
    _t_alt = o.anim["takt_s"]
    _wae.HAENGER_ZEITEN[:] = []
    if not (_t0 < 0.1 and _t1 >= 0.25 and _t3 >= 1.0 and _t_alt < 0.1):
        raise AssertionError(f"Ruhebild schont nicht nach Hängern: {_t0}, {_t1}, {_t3}, nach 10 min {_t_alt}")
    print(f"Ruhebild nach Hängern: {1 / _t0:.0f} → {1 / _t1:.0f} → {1 / _t3:.0f} Bilder/s, nach 10 min wieder {1 / _t_alt:.0f}")
    o.stop_idle()
    open(o.NACHT, "w").close(); o._nacht_cache = None
    if os.path.exists(o.NACHT_AUS):
        FEHLER.setdefault("Nacht-Bild: antippen bricht das Ausschalten nicht ab", ("", []))
    o.start_idle()
    os.remove(o.NACHT); o._nacht_cache = (0, {"offen": 2}); o._nacht_stand(); o.draw_nacht()
    o.stop_idle()
    # Abbrechen: Tipp neben den Knopf = nur Mischpult (läuft weiter); Tipp auf den Knopf = Nacht-Modus, Wahl und Countdown weg
    _E = type("E", (), {})
    open(o.NACHT, "w").close(); open(o.NACHT_WAHL, "w").write("bpm"); open(o.NACHT_AUS, "w").write(str(time.time() + 100))
    o._nacht_cache = None; o.mode = "mix"; o.last_input = 0; o.start_idle(); o.draw_nacht()
    _k = o._nacht_knopf
    _e = _E(); _e.x, _e.y = 5, 5
    o.on_press(_e)
    if not os.path.exists(o.NACHT) or o.mode != "mix":
        FEHLER.setdefault("Nacht-Bild: Tipp neben den Knopf beendet die Analyse", ("", []))
    o._nacht_cache = None; o.start_idle(); o.draw_nacht()
    _e = _E(); _e.x, _e.y = (o._nacht_knopf[0] + o._nacht_knopf[2]) / 2, (o._nacht_knopf[1] + o._nacht_knopf[3]) / 2
    o.on_press(_e)
    if any(os.path.exists(x) for x in (o.NACHT, o.NACHT_WAHL, o.NACHT_AUS)) or o._nacht_stand() is not None or o.mode != "mix":
        FEHLER.setdefault("Nacht-Bild: Knopf „beenden“ beendet nicht alles", ("", []))
    # dasselbe über ⇄ Apps (für die Tasten: CTRL → Eintrag → SEL)
    open(o.NACHT, "w").close(); o._nacht_cache = None
    o.open_apps()
    _h = [h for h in o.more_hits if h[4] == "nachtende"]
    if not _h:
        FEHLER.setdefault("⇄ Apps: kein Eintrag „Nacht-Analyse beenden“, solange sie läuft", ("", []))
    else:
        _e = _E(); _e.x, _e.y = (_h[0][0] + _h[0][2]) / 2, (_h[0][1] + _h[0][3]) / 2
        o.more_press(_e)
        if os.path.exists(o.NACHT):
            FEHLER.setdefault("⇄ Apps: „Nacht-Analyse beenden“ wirkt nicht", ("", []))
    o.open_apps()
    if any(h[4] == "nachtende" for h in o.more_hits):
        FEHLER.setdefault("⇄ Apps: Eintrag bleibt nach dem Beenden stehen", ("", []))
    o.mode = "mix"
except Exception:
    FEHLER.setdefault("Nacht-Bild: " + traceback.format_exc().strip().splitlines()[-1], (traceback.format_exc(), []))

# Dauertest am Gerät (zynsimple/dauertest.py): drückt dieselben Dinge, bleibt aber in den erlaubten Ansichten und
# darf nichts Gefährliches auslösen (Programmwechsel, Update, Aufnahme, System-Menü)
import zynsimple.dauertest as dt_  # noqa: E402
dt_.MARKE = os.path.join(tempfile.mkdtemp(), "marke")
dt_.FEHLER_LOG = dt_.MARKE + ".log"
open(dt_.MARKE, "w").close()
o.zyngui.current_screen = "zynsimple"
o.mode = "mix"
VERLAUF.clear()
for n in range(600):
    if n == 300:
        o.open_settings()                       # verbotene Ansicht → der nächste Schritt muss sie verlassen
    dt_.schritt(o, o.zyngui)
    if n == 300 and o.mode == "settings":
        FEHLER.setdefault("Dauertest: verlässt die Einstellungen nicht", ("", []))
    if n % 20 == 0:
        zeit(1.0)
verboten = [v for v in VERLAUF if v[0] == "zyngui.show_screen" and v[1][:1] in (("admin",), ("main_menu",))]
if verboten:
    FEHLER.setdefault("Dauertest: öffnet Zynthian-Seiten " + str(verboten[:3]), ("", []))
if os.path.exists(dt_.FEHLER_LOG):
    FEHLER.setdefault("Dauertest: Ausnahme beim Drücken", (open(dt_.FEHLER_LOG, encoding="utf-8").read(), []))
if not dt_.gesperrt("Probe") or dt_._zustand["schritte"] < 600:
    FEHLER.setdefault("Dauertest: Sperre/Schritte stimmen nicht", ("", []))
os.remove(dt_.MARKE)
if dt_.gesperrt("Probe"):
    FEHLER.setdefault("Dauertest: Sperre bleibt ohne Marke", ("", []))

def ruhe(hoechstens=20.0, mindestens=0.0):
    """Warten, bis die Hintergrund-Arbeit der Oberfläche fertig und ausgeliefert ist (hintergrund.ausfuehren →
    abholen) – statt einer festen Wartezeit. Feste Zeiten (1 s) reichten auf einem ausgelasteten Rechner nicht: sechs
    Läufe zugleich → „Tipp im Raster wählt nicht“, „SEL im Blatt wählt nicht“ (Dezember 2026). → True, wenn Ruhe ist."""
    from zynsimple import hintergrund as _hgr
    anfang = time.monotonic()
    ende = anfang + hoechstens
    still = 0
    while time.monotonic() < ende:
        _hgr.abholen()
        arbeitet = [t for t in threading.enumerate() if t.is_alive() and t.name.startswith(("zs-midiweg", "zs-arbeit", "zs-eingang-auf"))]
        if not arbeitet and _hgr._post.empty() and time.monotonic() - anfang >= mindestens:
            still += 1
            if still >= 3:                     # dreimal hintereinander nichts: auch Folge-Aufträge sind durch
                return True
        else:
            still = 0
        time.sleep(0.004)
    return False


def grundstellung():
    """Vor jedem festen Ablauf: was der Zufallsteil (oder ein Ablauf davor) verstellt haben kann, zurück – eigene
    Tastenbelegung, angelernte Hotkeys (Datei UND der 1-s-Zwischenspeicher in dj/kombis.py), der Kombi-Erkenner mit
    „gehaltenen“ Tasten, die Menü-Weiche, ALT, gehaltenes ADMIN, REC-Halten. Sonst hängt das Ergebnis davon ab, welche
    Seiten der Zufall erreicht hat – so entstanden die Wackler „more: PLAY wirkt nicht wie im Mischer“ (der Zufall hatte
    PLAY als Hotkey angelernt; die Übungsdatei wurde zwar zurückgeschrieben, der Zwischenspeicher galt aber noch 1 s)
    und der REC-Wackler (Erkenner nach dem Anlernen neu angelegt → wartete mit echter Uhr auf eine Kombination)."""
    try:
        _tb.zuruecksetzen("mischer")
    except Exception:
        pass
    try:
        os.remove(_tb.DATEI)
    except OSError:
        pass
    _tb._cache.update(mt=None, d={}, karten={}, t=0.0)
    with open(os.environ["ZS_KOMBIS"], "w", encoding="utf-8") as _fk:
        _fk.write(_KOMBIS_TEXT)
    dj_.kombis_modul()._cache.update(mt=None, d={}, t=0.0)
    o._erk = None
    o._erk_benutzt = set()
    _w = getattr(o, "_weiche", None)
    if _w is not None:
        _w.zuruecksetzen(alles=True)
    o._weiche_im_menue = False
    o._tastenkarte_weg()
    o.zyngui.alt = False
    o.zyngui.zynpot_pr_state = [0, 0, 0, 0]
    o._admin_unten = o._admin_benutzt = False
    _ht = getattr(o, "_rec_ht", None)
    if _ht is not None and _ht.gedrueckt():
        _ht.los()
    o._back_abbrechen()
    o._rollen_stopp()
    o.locked = False
    ruhe(5.0)


# Ab hier feste Abläufe: was der Zufall verstellt hat (eigene Tastenbelegung, Auftritts-Modus mit Schutz, ein noch
# laufender Bühnen-Check), zurücksetzen – sonst hängt das Ergebnis davon ab, welche Seiten der Zufall erreicht hat
try:
    os.remove(_tb.DATEI)
except OSError:
    pass
_tb._cache.update(mt=None, d={}, karten={}, t=0.0)
# … und die Dateien, die der Zufallsteil absichtlich kaputt gemacht hat (datei_kaputt): frisch anfangen
for _k in ("ZG_MIDI_WEG", "ZG_MIDI_AKTIV", "ZG_EIGENES_WLAN", "ZG_EIGENES_WLAN_STAND"):
    for _endung in ("", ".bak"):
        try:
            os.remove(os.environ[_k] + _endung)
        except OSError:
            pass
try:
    from zyngemeinsam import midiweg as _mw_auf
    _mw_auf._cache.update(mtime=None, daten=None)
    _mw_auf.lesen()
except Exception:
    FEHLER.setdefault("MIDI-Weg nach kaputten Dateien nicht lesbar: " + traceback.format_exc().strip().splitlines()[-1],
                      (traceback.format_exc(), []))
try:
    if getattr(o, "_bc_check", None) is not None:
        o._bc_check.warten(15)
    from zynsimple import auftritt as _au0, hintergrund as _hg0
    _au0.setzen(False, warten=True)
    o.settings["auftritt_schutz"] = False
    o._au_zeit, o.locked = -9.0, False
    for _ in range(50):
        _hg0.abholen()
        time.sleep(0.01)
    # noch fällige Aufträge des Zufallsteils (z. B. „Willkommen“-Hilfe 600 ms nach einer neuen Spur) jetzt erledigen –
    # sonst öffnen sie mitten in einem festen Ablauf eine andere Seite
    o.settings["help_seen_v6"] = True
    zeit(2.0)
    for _ in range(8):
        if o.mode == "mix":
            break
        o.switch(16, "P"); o.switch(16, "S")
except Exception:
    FEHLER.setdefault("Aufräumen vor den festen Abläufen: " + traceback.format_exc().strip().splitlines()[-1],
                      (traceback.format_exc(), []))

# Der Mischer baut sich bei einem Tastendruck nicht komplett neu auf: wandert die Kanal-Wahl auf derselben Seite, werden nur die
# beiden Kanäle und die LIVE-Spalte neu gezeichnet – und das Bild ist danach dasselbe wie nach einem vollständigen Neuaufbau.
try:
    for _ in range(8):
        if o.mode == "mix":
            break
        o.switch(16, "P"); o.switch(16, "S")
    import copy
    fest = copy.deepcopy(o.bridge.snapshot())
    vorlage = next((s_ for s_ in fest["strips"] if s_["kind"] != "main"), fest["strips"][0])
    haupt = [s_ for s_ in fest["strips"] if s_["kind"] == "main"]
    fest["strips"] = [dict(copy.deepcopy(vorlage), name=f"Spur {i_ + 1}") for i_ in range(3)] + haupt      # ein fester Stand: drei Spuren + Summe
    fest["undo"] = fest["szene_undo"] = None
    echt_snapshot = o.bridge.snapshot
    o.bridge.snapshot = lambda *a, **k: copy.deepcopy(fest)
    o.mode, o.sig, o.last_input = "mix", None, time.monotonic()
    o.settings["idle_seconds"] = 0
    o.settings["help_seen_v6"] = True
    o.selected = 0
    o.tick()
    if len(o.strips) >= 2 and getattr(o, "per_page", 1) >= 2 and o._gez:
        voll = [0]
        echt_draw = o.draw

        def gezaehlt():
            voll[0] += 1
            return echt_draw()
        o.draw = gezaehlt
        vorher = len(o.canvas.find_all())
        # Bis zu drei Anläufe: trifft gerade in diesem Moment ein Messwert aus einem Hintergrund-Faden ein (Auftritts-
        # Modus, Klangteppich, „hört auf“ – alle 2 s bzw. wenn fertig), darf sich das Bild einmal ganz neu aufbauen. Ein
        # echter Rückschritt baut jedes Mal neu auf. (Auf einem ausgelasteten Rechner war das sonst zufällig rot.)
        for _anlauf in range(3):
            ruhe(3.0)
            o.selected = 0
            o.sig = None
            o.tick()
            o.tick()
            voll[0] = 0
            o.selected = 1
            o.tick()
            teil = sorted(repr(o.canvas.items[i]) for i in o.canvas.find_all())
            voll_wahl = voll[0]
            o.sig = None
            o.tick()
            if not voll[0]:
                break
        if voll_wahl:
            FEHLER.setdefault("Mischer: Kanal-Wahl auf derselben Seite baut das ganze Bild neu auf", ("", []))
        if voll[0]:
            FEHLER.setdefault("Mischer: ein Tastendruck ohne Änderung baut das ganze Bild neu auf", ("", []))
        o.draw = echt_draw
        o.draw()
        o.update_dynamic()
        ganz = sorted(repr(o.canvas.items[i]) for i in o.canvas.find_all())
        fest_ = lambda liste: [x for x in liste if " dB'" not in x and ", ''," not in x and " %'," not in x]   # noqa: E731 – (Pegel/Last füllt erst der nächste Takt)
        teil, ganz = fest_(teil), fest_(ganz)
        if teil != ganz and not C.formen_bewegen:     # mit bewegten Formen (Lesbarkeits-Lauf) wandern die Pegel mit
            unter = [x for x in teil if x not in ganz][:2] + [x for x in ganz if x not in teil][:2]
            FEHLER.setdefault(f"Mischer: Teil-Neuzeichnen weicht vom vollen Bild ab ({len(teil)} gegen {len(ganz)} Teile, vorher {vorher})", ("\n".join(unter), []))
        print("Mischer: Kanal-Wahl zeichnet nur die betroffenen Kanäle und die LIVE-Spalte neu – Bild gleich dem vollen Neuaufbau:", teil == ganz)
    else:
        print("Mischer: Teil-Neuzeichnen nicht geprüft (zu wenige Kanäle)", len(o.strips), getattr(o, "per_page", None), bool(o._gez))
    o.bridge.snapshot = echt_snapshot
    # Menü: der Fokus-Rahmen wandert, ohne dass die Seite neu aufgebaut wird
    o.mode = "more"
    o.draw_more()
    n_more = [0]
    echt_more = o.draw_more

    def more_gezaehlt():
        n_more[0] += 1
        return echt_more()
    o.draw_more = more_gezaehlt
    for _ in range(5):
        o.fokus_linear(1)
    o.fokus_richtung("DOWN")
    o.draw_more = echt_more
    if n_more[0]:
        FEHLER.setdefault(f"Menü: der Fokus baut die Seite bei jedem Schritt neu auf ({n_more[0]}×)", ("", []))
    print("Menü: sechs Schritte mit dem Fokus, Seite neu aufgebaut:", n_more[0], "×")
    o.mode, o.sig = "mix", None
except Exception:
    FEHLER.setdefault("Teil-Neuzeichnen: " + traceback.format_exc().strip().splitlines()[-1], (traceback.format_exc(), []))

# ▲ ▼ gedrückt halten: rollt in Stufen immer schneller; loslassen (oder jede andere Taste) hält sofort an; am Listenende Schluss
def zeit_fein(sek):
    """Uhr in kleinen Schritten vorstellen, damit der 55-ms-Takt wie am Gerät läuft."""
    for _ in range(int(round(sek / 0.005))):
        zeit(0.005)


try:
    echt_uhr = o._rollen_uhr
    o._rollen_uhr = lambda: UHR[0]
    for _ in range(8):
        if o.mode == "mix":
            break
        o.switch(16, "P"); o.switch(16, "S")
    if o._pad_role(TASTE_RUNTER) != "DOWN" or o._pad_role(TASTE_HOCH) != "UP":
        raise AssertionError(f"Pfeiltasten im Test falsch belegt: {o._pad_role(TASTE_HOCH)} {o._pad_role(TASTE_RUNTER)}")
    # 1) Tempo: eine endlose Liste, jeder Schritt wird gezählt (mit Zeitpunkt)
    o.open_settings()
    o.fokus_aktiv, o.fokus_i = True, 0
    schritte = []
    echt_schritt = o._rollen_schritt
    o._rollen_schritt = lambda r, n: (schritte.extend([UHR[0]] * n), True)[1]
    t0 = UHR[0]
    o.switch(TASTE_RUNTER, "P")                     # der erste Schritt passiert sofort (über fokus_richtung)
    zeit_fein(0.35)
    if schritte:
        FEHLER.setdefault(f"Rollen: rollt schon vor 0,4 s ({len(schritte)} Schritte)", ("", []))
    zeit_fein(6.2 - 0.35)

    def rate(a, b):
        return sum(1 for x in schritte if t0 + a <= x < t0 + b) / (b - a)
    stufen = [rate(0.5, 1.4), rate(1.6, 2.9), rate(3.1, 4.9), rate(5.1, 6.1)]
    print("Rollen: Einträge je Sekunde in den Stufen", [round(x) for x in stufen])
    for (soll_min, soll_max), ist, name in zip(((7, 11), (15, 21), (45, 65), (150, 200)), stufen, ("0,4 s", "1,5 s", "3 s", "5 s")):
        if not soll_min <= ist <= soll_max:
            FEHLER.setdefault(f"Rollen: Stufe ab {name} rollt {ist:.0f}/s statt {soll_min}–{soll_max}/s", ("", []))
    if not all(a < b for a, b in zip(stufen, stufen[1:])):
        FEHLER.setdefault(f"Rollen: wird nicht immer schneller {stufen}", ("", []))
    o.switch(TASTE_RUNTER, "S")                     # loslassen
    n_los = len(schritte)
    zeit_fein(1.0)
    if len(schritte) != n_los or o._rollen is not None:
        FEHLER.setdefault(f"Rollen: loslassen hält nicht an ({len(schritte) - n_los} Schritte danach)", ("", []))
    # jede andere Taste hält ebenfalls an (hier: ein Regler und SEL)
    o.switch(TASTE_HOCH, "P")
    zeit_fein(0.8)
    o.zynpot_cb(0, 1)
    n_los = len(schritte)
    zeit_fein(1.0)
    if len(schritte) != n_los:
        FEHLER.setdefault("Rollen: ein Regler hält das Rollen nicht an", ("", []))
    o._rollen_schritt = echt_schritt
    # 2) echte Liste: am Ende stehen bleiben, die Seite wird dabei nicht bei jedem Schritt neu aufgebaut
    o.mode = "more"
    o.draw_more()
    o.fokus_aktiv, o.fokus_i = True, 0
    n_ziele = len(o._fokus_ziele())
    n_more = [0]
    echt_more = o.draw_more

    def more_gezaehlt():
        n_more[0] += 1
        return echt_more()
    o.draw_more = more_gezaehlt
    o.switch(TASTE_RUNTER, "P")
    zeit_fein(8.0)
    o.draw_more = echt_more
    if o._rollen is not None:
        FEHLER.setdefault("Rollen: läuft am Listenende weiter", ("", []))
    if o.mode != "more" or n_ziele < 3 or o.fokus_i == 0:
        FEHLER.setdefault(f"Rollen: Menü – Fokus bewegt sich nicht ({o.mode}, {o.fokus_i}/{n_ziele})", ("", []))
    if n_more[0]:
        FEHLER.setdefault(f"Rollen: Menü wird beim Rollen {n_more[0]}× neu aufgebaut", ("", []))
    o.switch(TASTE_RUNTER, "S")
    print(f"Rollen: Menü bis zum Ende gerollt – Fokus {o.fokus_i + 1} von {n_ziele}, Seite neu aufgebaut: {n_more[0]}×")
    o._rollen_uhr = echt_uhr
    o.mode, o.sig = "mix", None
except Exception:
    FEHLER.setdefault("Rollen: " + traceback.format_exc().strip().splitlines()[-1], (traceback.format_exc(), []))

# 📶 WLAN: Einstellungen → System → WLAN → Netz mit Passwort → Tastatur mit Regler/SEL bedienen → verbunden;
# das Tastenlicht zeigt nur, was dort etwas tut; BACK führt zurück in die Einstellungen
try:
    o.mode, o.sig = "mix", None
    NM.aktiv, NM.langsam = "u-heim", 0
    _wv = getattr(o, "_wlan_verwalter", None)
    if _wv is not None:                      # was der Zufall vorher gesucht hat, zählt hier nicht
        for _ in range(100):
            if not _wv.beschaeftigt():
                break
            time.sleep(0.02)
        _wv.naehe = []
    del NM.aufrufe[:]
    o.set_page = "system"
    o.open_settings()
    if not any(h[4] == "s_wlan" for h in o.trk_hits):
        raise AssertionError("Einstellungen → System: keine Zeile „📶 WLAN“")
    _h = next(h for h in o.trk_hits if h[4] == "s_wlan")
    o.settings_press(Ev((_h[0] + _h[2]) / 2, (_h[1] + _h[3]) / 2))
    if o.mode != "wlan":
        raise AssertionError(f"WLAN-Zeile öffnet die Liste nicht ({o.mode})")
    v_ = o._wlan_v()
    for _ in range(100):
        if not v_.beschaeftigt():
            break
        time.sleep(0.02)
    o.tick_wlan()
    o.draw_wlan()
    if "🔌 LAN: verbunden · IP 10.0.0.9" not in o.canvas.svg():
        raise AssertionError("WLAN-Seite: oben fehlt die LAN-Zeile")
    # Regel: verbunden → beim Öffnen keine Suche von selbst; erst ↻ Suchen (von Hand) sucht
    if any("wifi" in a and "list" in a for a in NM.aufrufe[-40:]) and v_.naehe:
        raise AssertionError("WLAN-Seite: sucht beim Öffnen, obwohl verbunden")
    _s = next(h for h in o.trk_hits if h[4] == "w_suchen")
    o.wlan_press(Ev((_s[0] + _s[2]) / 2, (_s[1] + _s[3]) / 2))
    for _ in range(100):
        if not v_.beschaeftigt():
            break
        time.sleep(0.02)
    o.tick_wlan()
    o.draw_wlan()
    _i = next(i for i, n in enumerate(v_.naehe) if n["ssid"] == "Proberaum")
    o.wl["seite"] = _i // max(1, o.wl.get("zeilen", 5))          # Netz steht evtl. auf einer weiteren Seite
    o.draw_wlan()
    _netz = [h for h in o.trk_hits if h[4] == "w_netz"]
    _h = next(h for h in _netz if h[5] == _i)
    o.wlan_press(Ev((_h[0] + _h[2]) / 2, (_h[1] + _h[3]) / 2))
    if o.mode != "wlanpw":
        raise AssertionError(f"Netz mit Passwort öffnet die Tastatur nicht ({o.mode})")
    if os.environ.get("ZS_FUZZ_BILDER"):                # zum Anschauen: ZS_FUZZ_BILDER=ordner python3 tests/fuzz.py
        o.draw_wlanpw()
        open(os.path.join(os.environ["ZS_FUZZ_BILDER"], "mischpult-wlan-tastatur.svg"), "w").write(o.canvas.svg())
    _ws = type("WS", (), {"wsleds": [9] * 20, "num_leds": 20, "create_color": staticmethod(lambda r, g, b: (r, g, b))})()
    o.paint_leds(_ws)
    if _ws.wsleds[13] == (0, 0, 0) or _ws.wsleds[15] != (160, 10, 10) or _ws.wsleds[o._led("F1")] != (0, 0, 0) \
            or any(c[2] > c[0] for c in _ws.wsleds):
        raise AssertionError(f"Tastenlicht in der Tastatur falsch: {_ws.wsleds}")
    _t = o.wl["tast"]
    for z in "probe1234":                              # mit Regler 1 zur Taste drehen, SEL tippt sie
        if z.isdigit() and _t.ebene != "123":
            while _t.fokus_id() != "ebene:123":
                o.zynpot_cb(0, 1)
            o.switch_select("S")
        while _t.fokus_id() != z:
            o.zynpot_cb(0, 1)
        o.switch_select("S")
    if _t.pw.text() != "probe1234":
        raise AssertionError(f"Tastatur per Regler: {_t.pw.laenge} Zeichen statt 9")
    while _t.fokus_id() != "verbinden":
        o.zynpot_cb(0, -1)
    o.cuia_v5_zynpot_switch([3, "S"])                # Regler drücken = tippen
    for _ in range(100):
        o.tick_wlan()
        if o.mode == "wlan":
            break
        time.sleep(0.02)
    if o.mode != "wlan" or NM.profile[NM.aktiv]["ssid"] != "Proberaum":
        raise AssertionError(f"Verbinden über die Tastatur klappt nicht ({o.mode}, {NM.profile.get(NM.aktiv)})")
    if os.environ.get("ZS_FUZZ_BILDER"):
        o.draw_wlan()
        open(os.path.join(os.environ["ZS_FUZZ_BILDER"], "mischpult-wlan-liste.svg"), "w").write(o.canvas.svg())
        o.set_page = "system"; o.open_settings()
        open(os.path.join(os.environ["ZS_FUZZ_BILDER"], "mischpult-einstellungen-system.svg"), "w").write(o.canvas.svg())
        o.open_wlan(suchen=False)
    o.paint_leds(_ws)
    if _ws.wsleds[13] != (0, 140, 40):
        raise AssertionError("Tastenlicht in der WLAN-Liste: SEL nicht grün")
    o.switch(16, "P"); o.switch(16, "S")              # BACK
    if o.mode != "settings":
        raise AssertionError(f"BACK aus der WLAN-Liste führt nicht in die Einstellungen ({o.mode})")
    print("WLAN: Liste → Passwort per Regler/SEL → verbunden mit „Proberaum“ → BACK in die Einstellungen ✓")
    o.mode, o.sig = "mix", None
except Exception:
    FEHLER.setdefault("WLAN: " + traceback.format_exc().strip().splitlines()[-1], (traceback.format_exc(), []))

# 🎧 Bluetooth: Einstellungen → System → Bluetooth → suchen → Gerät per Regler/SEL verbinden → ✕ zweimal = vergessen;
# nichts wartet (Befehle im Hintergrund), Tastenlicht wie in Listen, Dauertest sperrt, BACK führt in die Einstellungen
try:
    def _bt_warten():
        for _ in range(300):
            if not o._bt_v().beschaeftigt():
                break
            time.sleep(0.01)
        o.tick_bluetooth()
        o.draw_bluetooth()

    def _bt_tipp(art, extra=None):
        _h = next(h for h in o.trk_hits if h[4] == art and (extra is None or h[5] == extra))
        o.bluetooth_press(Ev((_h[0] + _h[2]) / 2, (_h[1] + _h[3]) / 2))

    o.mode, o.sig = "mix", None
    _bt_warten()
    BT.__init__(eingerichtet=False, langsam=0.3)       # die Zufallseingaben vorher können verbunden/eingerichtet haben
    o.set_page = "system"
    o.open_settings()
    if not any(h[4] == "s_bluetooth" for h in o.trk_hits):
        raise AssertionError("Einstellungen → System: keine Zeile „🎧 Bluetooth“")
    import zynsimple.dauertest as _zdt
    _dt_alt = _zdt.MARKE
    _zdt.MARKE = _btv.DAUERTEST                        # Dauertest läuft (Marke frisch) – nie die echte unter /run
    open(_btv.DAUERTEST, "w").close()
    o.open_bluetooth()
    if o.mode != "settings":
        raise AssertionError(f"Dauertest: Bluetooth-Seite öffnet trotzdem ({o.mode})")
    os.remove(_btv.DAUERTEST)
    _zdt.MARKE = _dt_alt
    _h = next(h for h in o.trk_hits if h[4] == "s_bluetooth")
    _t0 = time.monotonic()
    o.settings_press(Ev((_h[0] + _h[2]) / 2, (_h[1] + _h[3]) / 2))
    if o.mode != "bluetooth" or time.monotonic() - _t0 > 0.2:
        raise AssertionError(f"Bluetooth-Zeile öffnet die Seite nicht sofort ({o.mode}, {time.monotonic() - _t0:.2f} s)")
    _bt_warten()
    _svg = o.canvas.svg()
    if "noch nicht eingerichtet" not in _svg or "Bluetooth-Ton einrichten" not in _svg or "Geräte suchen" not in _svg:
        raise AssertionError("Bluetooth-Seite: Stand oder Knöpfe fehlen")
    _t0 = time.monotonic()
    _bt_tipp("b_knopf", "suchen")
    if time.monotonic() - _t0 > 0.2 or "sucht" not in o.canvas.svg():
        raise AssertionError("Geräte suchen: Oberfläche wartet oder zeigt nicht „sucht …“")
    _bt_warten()
    _i = next(i for i, g in enumerate(o._bt_v().geraete()) if g["name"] == "Boombox")
    # per Regler zum Gerät, SEL tippt
    o.fokus_aktiv, o.fokus_i = False, 0
    o.zynpot_cb(0, 1)
    _ziel = next(h for h in o.trk_hits if h[4] == "b_geraet" and h[5] == _i)
    for _ in range(40):
        _z = o._fokus_ziele()[o.fokus_i]
        if tuple(_z) == tuple(_ziel[:4]):
            break
        o.zynpot_cb(0, 1)
    else:
        raise AssertionError("Regler erreicht das Gerät „Boombox“ nicht")
    o.switch_select("S")
    if o._bt_v().arbeit != "verbindet":
        raise AssertionError(f"SEL auf dem Gerät verbindet nicht ({o._bt_v().arbeit!r})")
    _bt_warten()
    if not (BT.an and BT.ziel == "AA:BB:CC:00:00:02") or "■ Trennen" not in o.canvas.svg():
        raise AssertionError("Verbinden per Regler/SEL klappt nicht")
    if os.environ.get("ZS_FUZZ_BILDER"):
        open(os.path.join(os.environ["ZS_FUZZ_BILDER"], "mischpult-bluetooth.svg"), "w").write(o.canvas.svg())
    _ws = type("WS", (), {"wsleds": [9] * 20, "num_leds": 20, "create_color": staticmethod(lambda r, g, b: (r, g, b))})()
    o.paint_leds(_ws)
    # F1 gehört nicht der Liste: es wirkt (und leuchtet) wie auf der letzten Seite (Der Beat bleibt in der Hand, 11.01)
    if _ws.wsleds[13] != (0, 140, 40) or _ws.wsleds[15] != (160, 10, 10) \
            or _ws.wsleds[o._led("F1")] != tuple(o.karte_mischer()["F1"][1]) \
            or any(c[2] > c[0] and c[2] > c[1] for c in _ws.wsleds):          # nie Blau
        raise AssertionError(f"Tastenlicht auf der Bluetooth-Seite falsch: {_ws.wsleds}")
    _i = next(i for i, g in enumerate(o._bt_v().geraete()) if g["name"] == "Boombox")
    _bt_tipp("b_vergessen", _i)
    if "Nochmal tippen" not in o.canvas.svg() or o._bt_v().arbeit:        # (im schmalen Knopf auf zwei Zeilen)
        raise AssertionError("✕ vergessen einmal getippt: kein „Nochmal tippen“ oder schon gestartet")
    _bt_tipp("b_vergessen", _i)
    _bt_warten()
    if BT.ziel or "AA:BB:CC:00:00:02" in BT.geraete:
        raise AssertionError("✕ vergessen zweimal: Gerät noch da")
    BT.langsam = 0.01
    o.switch(16, "P"); o.switch(16, "S")              # BACK
    if o.mode != "settings":
        raise AssertionError(f"BACK aus Bluetooth führt nicht in die Einstellungen ({o.mode})")
    print("Bluetooth: suchen → per Regler/SEL verbunden mit „Boombox“ → zweimal vergessen → BACK in die Einstellungen ✓")
    o.mode, o.sig = "mix", None
except Exception:
    FEHLER.setdefault("Bluetooth: " + traceback.format_exc().strip().splitlines()[-1], (traceback.format_exc(), []))

# Klangteppich: alle vier Seiten mit Inhalt, ZS3 schaltet weiter, BACK führt zurück, die Lern-Tafel geht mit BACK zu
try:
    o.canvas.formen_bewegen = True                        # wie Tk: coords/itemconfig wirken (flüssiges Zeichnen)
    o.mode = "mix"
    o.switch(4 + 3, "S")                                  # ZS3 im Mischer → Klangteppich (Fuzz-Belegung: Hotkey kanal_links)
    o.open_klang("auswahl")
    kl_ = o.kl
    kl_.waehlen(0, 7)
    for _n in (50, 57, 58, 60, 62, 64, 65, 67, 69) * 2:
        kl_.st["noten"][str(_n)] = kl_.st["noten"].get(str(_n), 0) + 1
    o.kl_sig = None; o.draw_klang()
    _svg = o.canvas.svg()
    if "Nebelwald" not in _svg or "Streicher" not in _svg or "Natur" not in _svg:
        raise AssertionError("Auswahl zeigt die Richtungen/Einträge nicht")
    _bilder = {"klang-auswahl": None}
    o.switch(4 + 3, "S")                                  # ZS3 = nächste Seite
    if kl_.st["seite"] != "wuerfel":
        raise AssertionError(f"ZS3 in der Klangteppich-Seite schaltet nicht weiter ({kl_.st['seite']})")
    kl_.wuerfeln(); kl_.wuerfeln(); o.kl_sig = None; o.draw_klang()
    _bilder["klang-wuerfel"] = o.canvas.svg()
    o._kl_weiter(1); kl_.morph_um(True); kl_.lenker.note(0.9, 120, time.monotonic()); kl_.lenker.schritt(2.0, "lenken", 1.0, 0.3, time.monotonic())
    o.kl_sig = None; o.draw_klang()
    _bilder["klang-morph"] = o.canvas.svg()
    if "Morph AN" not in _bilder["klang-morph"]:
        raise AssertionError("Morph-Seite zeigt „Morph AN“ nicht")
    o._kl_weiter(1); o.kl_sig = None; o.draw_klang()
    _bilder["klang-gesten"] = o.canvas.svg()
    kl_.geste_lernen("wuerfeln"); o.kl_sig = None; o.draw_klang()
    _bilder["klang-gesten-lernen"] = o.canvas.svg()
    o.switch(16, "P"); o.switch(16, "S")                  # BACK: erst die Lern-Tafel zu
    if o.mode != "klang" or kl_.lern_aktion:
        raise AssertionError("BACK beim Anlernen bricht nicht nur das Anlernen ab")
    o.kl_sig = None; o.draw_klang()
    o.switch(16, "P"); o.switch(16, "S")
    if o.mode != "mix":
        raise AssertionError(f"BACK aus dem Klangteppich führt nicht ins Mischpult ({o.mode})")
    kl_.seite("auswahl"); kl_.morph_um(False)
    o.open_klang(); _bilder["klang-auswahl"] = o.canvas.svg()
    # flüssig: ein Tipp auf einen anderen Klang ändert nur wenige Elemente, statt alles neu zu bauen
    o.open_klang("auswahl")
    _vorher = set(o.canvas.find_all())
    kl_.waehlen(1, 2)
    o.kl_sig = None; o.draw_klang()
    _neu = set(o.canvas.find_all()) - _vorher
    if len(_neu) > 12:
        raise AssertionError(f"Klangteppich zeichnet bei einem Tipp {len(_neu)} Elemente neu (soll: nur Geändertes)")
    _glatt_bild = o.canvas.svg()
    from zynsimple import glatt as _gl
    _gl.vergessen(o)
    o.kl_sig = None; o.draw_klang()
    if o.canvas.svg() != _glatt_bild:
        raise AssertionError("Klangteppich: flüssig gezeichnetes Bild weicht vom ganz neu gezeichneten ab (Reihenfolge/Inhalt)")
    # mehrere Wechsel hintereinander (Seiten, Richtungen, Würfel) – das Bild bleibt gleich dem Neuaufbau
    for _schritt in range(12):
        random.choice([lambda: kl_.waehlen(random.randrange(8), random.randrange(8)), lambda: kl_.wuerfeln(),
                       lambda: o._kl_weiter(1), lambda: o.klang_taste("DOWN", 0, "P"), lambda: o.klang_taste("RIGHT", 0, "P")])()
        o.kl_sig = None; o.draw_klang()
        _a = o.canvas.svg()
        _gl.vergessen(o); o.kl_sig = None; o.draw_klang()
        if o.canvas.svg() != _a:
            raise AssertionError(f"Klangteppich: nach Schritt {_schritt} weicht das flüssige Bild vom Neuaufbau ab")
    # Regler: gedrückt drehen = Belegung wechseln (Loslassen ändert dann nichts) · kurz drücken = Grundwert
    o.open_klang("auswahl")
    _pr_alt = getattr(o.zyngui, "zynpot_pr_state", None)
    o.zyngui.zynpot_pr_state = [0, 0, 1, 0]
    o.klang_dreh(2, 1)
    _bel = kl_.regler_belegung("auswahl")[2]
    if _bel == "lautstaerke" or not kl_.regler_umbelegt("auswahl", 2):
        raise AssertionError(f"Regler 3 gedrückt drehen belegt nicht um ({_bel})")
    o.zyngui.zynpot_pr_state = [0, 0, 0, 0]
    kl_.regler(_bel, 1); kl_.regler(_bel, 1)
    _vor = kl_.regler_text(_bel)
    o.cuia_v5_zynpot_switch([2, "S"])
    from zynsimple.klangteppich import EINSTELLUNGEN as _EI
    if kl_._wert(_bel) != _EI[_bel]["grund"]:
        raise AssertionError(f"Regler drücken setzt {_bel} nicht auf den Grundwert ({_vor} → {kl_.regler_text(_bel)})")
    kl_.st["regler"] = {}
    if _pr_alt is None:
        del o.zyngui.zynpot_pr_state
    else:
        o.zyngui.zynpot_pr_state = _pr_alt
    print(f"Klangteppich Regler: gedrückt drehen → {_bel}, drücken → Grundwert ✓")
    print(f"Klangteppich flüssig: ein Tipp legt {len(_neu)} Elemente neu an (von {len(_vorher)}), Bild = Neuaufbau ✓")
    o.mode, o.sig = "mix", None
    o.canvas.formen_bewegen = False
    o.draw()
    _bilder["mischpult-mit-klangknopf"] = o.canvas.svg()
    if "K\nL\nA\nN\nG" not in repr(o.canvas.items) and "KLANG" not in o.canvas.svg().replace("\n", ""):
        pass
    if os.environ.get("ZS_FUZZ_BILDER"):
        for _k, _v in _bilder.items():
            open(os.path.join(os.environ["ZS_FUZZ_BILDER"], f"{_k}.svg"), "w").write(_v)
    print("Klangteppich: Auswahl → ZS3 Würfel → Morph → Gesten (Anlernen, BACK) → Mischpult ✓")
    # ---- Klangteppich in drei Aufbauten (11.11): jede Seite zeichnet, ZS3 läuft durch alle Reiter, keine Überlappung
    from zynsimple.klangteppich import reiter as _reiter
    _bilder3 = {}
    o.canvas.formen_bewegen = True
    for _auf in ("a", "b", "c"):
        o.settings["klang_aufbau"] = _auf
        o.open_klang(_reiter(_auf)[0][2][0])
        _gesehen = []
        for _k in range(len(_reiter(_auf)) + 1):
            _s = kl_.st["seite"]
            _gesehen.append(_s)
            o.kl_sig = None; o.draw_klang()
            _bilder3[f"klang-{_auf}-{_s}"] = o.canvas.svg()
            o.switch(4 + 3, "S")                               # ZS3 = nächster Reiter
        _erwartet = [t[2][0] for t in _reiter(_auf)]
        if _gesehen[:len(_erwartet)] != _erwartet or _gesehen[-1] != _erwartet[0]:
            raise AssertionError(f"Klangteppich {_auf}: ZS3 läuft nicht durch die Reiter ({_gesehen})")
        for _t in _reiter(_auf):                              # Reiter antippen, nochmal = zweite Seite des Reiters
            o._kl_aktion("tab", _t[0])
            if kl_.st["seite"] != _t[2][0] and len(_t[2]) == 1:
                raise AssertionError(f"Klangteppich {_auf}: Reiter {_t[0]} öffnet {kl_.st['seite']}")
            if len(_t[2]) > 1:
                o._kl_aktion("tab", _t[0])
                o.kl_sig = None; o.draw_klang()
                _bilder3[f"klang-{_auf}-{kl_.st['seite']}"] = o.canvas.svg()
        o.switch(16, "P"); o.switch(16, "S")
    if "Auf welchen Eingang" not in _bilder3["klang-b-eingang"] or "Halten" not in _bilder3["klang-b-ausgang"]:
        raise AssertionError("Klangteppich B: Eingang/Ausgang-Seite unvollständig")
    if "Übersicht" not in _bilder3["klang-c-uebersicht"] or "Gesten" not in _bilder3["klang-c-uebersicht"]:
        raise AssertionError("Klangteppich C: Übersicht unvollständig")
    o.settings["klang_aufbau"] = "a"
    kl_.seite("auswahl")
    o.mode, o.sig = "mix", None
    o.canvas.formen_bewegen = False
    if os.environ.get("ZS_FUZZ_BILDER"):
        for _k, _v in _bilder3.items():
            open(os.path.join(os.environ["ZS_FUZZ_BILDER"], f"{_k}.svg"), "w").write(_v)
    print("Klangteppich A/B/C: alle Seiten, ZS3 durch die Reiter, Reiter-Tasten ✓")
    # ---- Startseite (11.11) und Ein- & Ausgänge ----
    _alt_strips, _alt_ans = o.strips, o.settings.get("mix_ansicht")
    _sp = [strip(0, "Summe", "main"), strip(1, "Instrument"), strip(2, "Handpan-Synth", "synth"), strip(3, "Mikro"),
           strip(4, "Klangteppich")]
    for _s_, _q in zip(_sp, ("Summe", "🎤 Audio 1+2", "🎹 MIDI · Kanal 1", "🎤 Audio 3", "≈ Klangteppich")):
        _s_["quelle"] = _q
    o.strips = o.data["strips"] = _sp
    o.selected = 1
    o.settings["mix_ansicht"] = "start"
    o.mode, o.sig = "mix", None
    o.canvas.formen_bewegen = True
    o.draw()
    _svg = o.canvas.svg()
    for _w in ("Klangteppich", "Szenen", "Aufnehmen", "Live-Effekte", "Hört auf", "Ein- &amp; Ausgänge", "Audio 1+2", "Alle Spuren"):
        if _w not in _svg:
            raise AssertionError(f"Startseite: „{_w}“ fehlt")
    if "⇄ Apps" in _svg:
        raise AssertionError("Startseite: Apps gehören unter ⋯, nicht als großer Knopf")
    _bilder2 = {"mischpult-startseite": _svg}
    # Mute auf der Startseite: nur dieser Kanalzug wird neu gezeichnet
    o.update_dynamic()
    _vor = set(o.canvas.find_all())
    o.strips[2]["mute"] = True
    o.sig = None
    _sig = o._signature()
    o.sig = _sig
    if not o._teil_neu():
        raise AssertionError("Startseite: Mute zeichnet alles neu statt nur den Kanalzug")
    _neu_ids = set(o.canvas.find_all()) - _vor
    if len(_neu_ids) > 40:
        raise AssertionError(f"Startseite: Mute legt {len(_neu_ids)} Elemente neu an")
    # MIXER: Startseite → alle Spuren → Effekte → Startseite
    o.mix_ansicht_setzen("spuren"); o.draw()
    if "Live-Effekte" in o.canvas.svg() or o.startseite_an():
        raise AssertionError(f"MIXER/Alle Spuren: zeigt noch die Startseite ({o.settings.get('mix_ansicht')}, "
                             f"{'Live-Effekte' in o.canvas.svg()})")
    _bilder2["mischpult-alle-spuren"] = o.canvas.svg()
    # Live-Mischer: hin und her tippen / Tasten – nichts darf verschwinden (6.12.: „die Anzeigen verschwinden manchmal“).
    # Ursache war: „das letzte Element“ wurde nach Stapelfolge bestimmt – nach tag_raise (Warnung, Tipp) war das ein altes,
    # und beim nächsten Teil-Neuzeichnen löschte ein Kanalzug die LIVE-Spalte mit.
    def _alles_da(wo):
        cv_ = o.canvas
        for _sid, _it in o.items.items():
            for _k in ("name", "fill", "cap", "val"):
                if _k in _it and cv_.type(_it[_k]) is None:
                    raise AssertionError(f"Live-Mischer: {wo}: Kanalzug {_sid} hat „{_k}“ verloren")
        if not o.live_items or any(cv_.type(_li[1]) is None for _li in o.live_items):
            raise AssertionError(f"Live-Mischer: {wo}: LIVE-Regler fehlen ({len(o.live_items)})")
        if o._live_geo and any(cv_.type(_i) is None for _i in o._live_geo["ids"]):
            raise AssertionError(f"Live-Mischer: {wo}: Teile der LIVE-Spalte gelöscht")
    o.sig = o._signature()
    o.update_dynamic(); _alles_da("nach dem Zeichnen")
    _n_voll = 0
    _draw_alt = o.draw

    def _draw_zaehlen():
        global _n_voll
        _n_voll += 1
        _draw_alt()
    o.draw = _draw_zaehlen
    # eine vom Zufall davor gehaltene REC-Taste würde hier alle 5 s die Aufnahme umschalten (Leiste neu) – hier nicht prüfen
    _rht = getattr(o, "_rec_ht", None)
    _rec_fertig_alt = getattr(_rht, "bei_fertig", None)
    if _rht is not None:
        _rht.bei_fertig = lambda: None
    for _schritt in range(24):
        _wahl = random.choice(["mute", "solo", "select", "warn", "frz"])
        _i = random.randrange(1, len(o.strips))
        if _wahl in ("mute", "solo"):
            o.strips[_i][_wahl] = not o.strips[_i][_wahl]
        elif _wahl == "select":
            # Spurwahl auf derselben Seite (ein Kanal auf einer anderen Seite blättert um – dann ist alles neu richtig)
            _pp = max(1, getattr(o, "per_page", 1) or 1)
            _seite = [k for k in range(1, len(o.strips)) if k // _pp == o.selected // _pp]
            o.selected = random.choice(_seite) if _seite else o.selected
        elif _wahl == "frz":
            o.strips[o.selected]["freeze"] = not o.strips[o.selected]["freeze"]
        else:
            o._warn("Testwarnung"); o.update_dynamic()
        _s2 = o._signature()
        if _s2 != o.sig:
            o.sig = _s2
            if not o._teil_neu():
                o.draw()
        o.update_dynamic()
        _alles_da(f"Schritt {_schritt} ({_wahl})")
    o.draw = _draw_alt
    if _rht is not None:
        _rht.bei_fertig = _rec_fertig_alt
    if _n_voll > 2:
        raise AssertionError(f"Live-Mischer: {_n_voll}× alles neu gezeichnet bei Mute/Solo/Spurwahl (soll: nur Teile)")
    print(f"Live-Mischer: 24 Tipps/Tasten, nichts verschwindet, {_n_voll}× ganz neu gezeichnet ✓")
    o.mix_ansicht_setzen("start")
    # Ein- & Ausgänge: nachgebaute Geräte
    class _G:
        lauf = True
        ports = {"ttymidi MIDI_in": 1, "Neotone": 2}
        ein_zahl = {"Neotone": 30}
        stat = {"Neotone": {"kanaele": {0: 30}, "n": 30, "lo": 50, "hi": 69, "anschlaege": {3, 5, 8, 9, 12},
                            "zeit": time.time() - 1},
                "ttymidi MIDI_in": {"kanaele": {0: 4, 9: 8}, "n": 12, "lo": 36, "hi": 70, "anschlaege": set(),
                                    "zeit": time.time() - 4, "takt": time.time() - 1}}

        def ausgaenge(self):
            return ["ttymidi MIDI_out", "Streichfett"]

        def start(self):
            pass

        def anstossen(self):
            pass
    _g_alt = getattr(o.bridge, "geraete", None)
    o.bridge.geraete = _G()
    o.settings["handpan_geraet"] = "Neotone"
    o.open_anschluesse()
    _svg = o.canvas.svg()
    for _w in ("MIDI · DIN-Buchse", "MIDI · USB", "Tonpercussion", "Sequencer", "Audio 1", "lenkt den Klangteppich"):
        if _w not in _svg:
            raise AssertionError(f"Ein- &amp; Ausgänge: „{_w}“ fehlt")
    _bilder2["mischpult-ein-ausgaenge"] = _svg
    _zeile = next(h for h in o.trk_hits if h[4] == "an_ein")

    class _E:
        pass
    _e = _E(); _e.x, _e.y = (_zeile[0] + _zeile[2]) / 2, (_zeile[1] + _zeile[3]) / 2
    o.anschluesse_press(_e)
    _bilder2["mischpult-ein-ausgaenge-blatt"] = o.canvas.svg()
    _wahl = next(h for h in o.trk_hits if h[4] == "an_wahl" and h[5] == ("typ", "drums"))
    _e.x, _e.y = (_wahl[0] + _wahl[2]) / 2, (_wahl[1] + _wahl[3]) / 2
    o.anschluesse_press(_e)
    if (o.settings.get("anschluss_typ") or {}).get("midi:" + o.an_st["liste"]["ein"][0]["name"]) != "drums":
        raise AssertionError(f"Ein- & Ausgänge: Typ von Hand nicht gemerkt ({o.settings.get('anschluss_typ')})")
    o.switch(16, "P"); o.switch(16, "S")              # BACK
    if o.mode != "mix":
        raise AssertionError(f"Ein- & Ausgänge: BACK führt nicht zurück ({o.mode})")
    o.bridge.geraete = _g_alt
    o.settings.pop("anschluss_typ", None)
    o.strips = o.data["strips"] = _alt_strips
    o.settings["mix_ansicht"] = _alt_ans or "start"
    o.canvas.formen_bewegen = False
    o.mode, o.sig = "mix", None
    if os.environ.get("ZS_FUZZ_BILDER"):
        for _k, _v in _bilder2.items():
            open(os.path.join(os.environ["ZS_FUZZ_BILDER"], f"{_k}.svg"), "w").write(_v)
    print("Startseite: Kacheln, Hört auf, Mute nur ein Kanalzug, MIXER → alle Spuren · Ein- & Ausgänge: erkannt, Typ wählen, BACK ✓")
except Exception:
    FEHLER.setdefault("Klangteppich: " + traceback.format_exc().strip().splitlines()[-1], (traceback.format_exc(), []))

def _mw_tests():
    """MIDI-Weg seit 11.07: Takt-Schalter, Auswahlblatt (Touch halten, SEL halten, Regler, Pfeile, BACK), Ausblenden,
    Anpinnen, BeatStep bei Aktivität, Zuordnung Eingang/Kanal, Einstellungszeile „Takt: …“."""
    from zyngemeinsam import midiweg as _mwm

    def _abh(sek=1.0):
        # nicht mehr „eine Sekunde warten“, sondern bis die Hintergrund-Arbeit der Seite wirklich fertig ist
        ruhe(max(20.0, sek), mindestens=0.05)

    def _mitte(h):
        return Ev((h[0] + h[2]) / 2, (h[1] + h[3]) / 2)

    def _hit(art, extra):
        return next(h for h in reversed(o.trk_hits) if h[4] == art and h[5] == extra)

    def _tippen(h):
        o.on_press(_mitte(h))
        o.on_release(_mitte(h))
        _abh()

    def _ids():
        return [x["id"] for x in o.mw["bild"]["links"]]

    def _foto(name, hoehe=None):
        """Bildschirmfoto: Formen wie im echten Tk (coords/itemconfig wirken), ohne Fokusrahmen (die Attrappe kann ihn
        nicht per Tag löschen) · hoehe=480: so groß wie das Display."""
        alt_f, alt_h = o.fokus_aktiv, o.canvas.H
        o.fokus_aktiv = False
        if hoehe:
            o.canvas.H = hoehe
        glatt_.vergessen(o, "midiweg")
        o.mw["sig"] = None
        o.canvas.delete("all")
        o.draw_midiweg()
        _BILDER_MW[name] = o.canvas.svg()
        o.fokus_aktiv, o.canvas.H = alt_f, alt_h
        glatt_.vergessen(o, "midiweg")
        o.mw["sig"] = None
        o.canvas.delete("all")
        o.draw_midiweg()
    from zynsimple import glatt as glatt_
    o.canvas.formen_bewegen = True

    # Ausgangslage festlegen: der Zufallsteil davor hat womöglich angepinnt, verborgen, „alle zeigen“ getippt, Eingänge
    # umgestellt oder BeatStep-Töne gemeldet – das soll diese Prüfungen nicht verfälschen
    def _grund(d):
        for q in d["quellen"]:
            q["anzeige"] = "auto"
            if q["id"] in ("handpan", "keytar"):
                q["anschluss"], q["kanal"], q["erkennen"] = "din", 0, False
        d["ansicht"]["alle"] = False
        d["takt"] = {"modus": "extern", "geraet": "tr8s"}
        return d
    _mwm.aendern(_grund)
    _mwm.kanal_setzen("ziel:streichfett", 5)
    for _a in [a for a in _mwm._akt["quellen"] if a.startswith("usb:")]:
        _mwm._akt["quellen"].pop(_a, None)
    try:
        os.remove(os.environ["ZG_MIDI_AKTIV"])
    except OSError:
        pass
    o._mw_laden()
    _abh()
    # 1) Takt-Schalter: drei Stellungen, jede direkt; Mischpult-Einstellung und Einstellungszeile ziehen mit
    from zynsimple import settings as _st_mw
    _save_alt = _st_mw.save
    _st_mw.save = lambda s_, ch: s_.update(ch)            # hier wirklich übernehmen (sonst Attrappe ohne Wirkung)
    for _mod, _zs in (("app", "senden"), ("aus", "aus"), ("extern", "folgen")):
        _tippen(_hit("mw_takt", _mod))
        if _mwm.takt()["modus"] != _mod or o.settings.get("takt") != _zs:
            raise AssertionError(f"Takt-Schalter {_mod}: MIDI-Weg {_mwm.takt()['modus']}, Mischpult {o.settings.get('takt')}")
        _zeile = o._set_action("s_takt", time.monotonic())[0]
        if _zeile != "Takt: " + _mwm.takt_wort(_mod):
            raise AssertionError(f"Einstellungszeile „Takt: …“ zeigt nicht denselben Wert: {_zeile}")
        if _mod == "app":
            _foto("mischpult-midiweg-takt-zynthian")
    _st_mw.save = _save_alt
    if "Takt: TR-8S gibt den Takt" != o._set_action("s_takt", time.monotonic())[0]:
        raise AssertionError("Einstellungszeile „Takt: TR-8S gibt den Takt“ fehlt")
    # 2) Auswahlblatt per Touch halten: Raster, ein Tipp wählt und schließt
    _h = _hit("mw_zeile", "quelle:keytar:kanal")
    o.on_press(_mitte(_h))
    zeit(0.7)
    o.on_release(_mitte(_h))
    _abh()
    _bl = o.mw.get("blatt") or {}
    if not _bl.get("daten") or _bl["daten"]["id"] != "keytar" or len(_bl["daten"]["optionen"]) != 18:
        raise AssertionError(f"Halten öffnet das Auswahlblatt nicht: {_bl}")
    _svg = o.canvas.svg()
    for _w in ("Keytar · Kanal", "alle", "16", "erkennen", "Eingang: DIN", "anpinnen", "verbergen", "BACK schließt"):
        if _w not in _svg:
            raise AssertionError(f"Auswahlblatt: „{_w}“ fehlt")
    _foto("mischpult-midiweg-blatt")
    _foto("mischpult-midiweg-blatt-480", 480)
    _tippen(_hit("mw_blatt_opt", 7))
    if o.mw.get("blatt") or _mwm.eingang_kanal("keytar") != 7:
        raise AssertionError(f"Tipp im Raster wählt nicht oder schließt nicht ({_mwm.eingang_kanal('keytar')})")
    # kurzes Tippen bleibt wie heute: Kanal weiter
    _tippen(_hit("mw_zeile", "quelle:keytar:kanal"))
    if _mwm.eingang_kanal("keytar") != 8 or o.mw.get("blatt"):
        raise AssertionError(f"Kurzes Tippen: Kanal weiter (7 → 8) – ist {_mwm.eingang_kanal('keytar')}")
    # 3) SEL halten auf dem Ziel → Blatt („wie gekommen“), Regler 1 bewegt, SEL wählt
    _h = _hit("mw_zeile", "ziel:streichfett:kanal")
    _z = o._fokus_ziele()
    o.fokus_aktiv, o.fokus_i = True, next(i for i, r in enumerate(_z) if tuple(r) == tuple(_h[:4]))
    o.switch_select("B")
    _abh()
    _bl = o.mw.get("blatt") or {}
    if not _bl.get("daten") or _bl["daten"]["optionen"][0]["text"] != "wie gekommen":
        raise AssertionError(f"SEL halten auf dem Ziel öffnet kein Blatt mit „wie gekommen“: {_bl}")
    _i0 = _bl["i"]
    for _ in range(3):
        o.zynpot_cb(0, 1)
    if o.mw["blatt"]["i"] != _i0 + 3:
        raise AssertionError("Regler 1 bewegt die Auswahl im Blatt nicht")
    _soll = _bl["daten"]["optionen"][_i0 + 3]["wert"]
    o.switch_select("S")
    _abh()
    if o.mw.get("blatt") or _mwm.lesen()["ziele"][0]["kanal"] != _soll:
        raise AssertionError(f"SEL im Blatt wählt nicht ({_mwm.lesen()['ziele'][0]['kanal']} statt {_soll})")
    _mwm.kanal_setzen("ziel:streichfett", 5)
    # Pfeile im Blatt, BACK schließt nur das Blatt
    o.midiweg_blatt_auf("quelle:handpan:kanal")
    _abh()
    _rechts = next(i for i in range(4, 40) if o._pad_role(i) == "RIGHT")
    _unten = next(i for i in range(4, 40) if o._pad_role(i) == "DOWN")
    _i0 = o.mw["blatt"]["i"]
    o.switch(_rechts, "P"); o.switch(_rechts, "S")
    o.switch(_unten, "P"); o.switch(_unten, "S")
    if o.mw["blatt"]["i"] != _i0 + 7:
        raise AssertionError(f"Pfeile im Blatt: ▶ und ▼ ergeben {o.mw['blatt']['i']} statt {_i0 + 7}")
    o.back_action()
    if o.mode != "midiweg" or o.mw.get("blatt"):
        raise AssertionError("BACK schließt das Blatt nicht (oder verlässt gleich die Seite)")
    # 4) Zuordnung: Eingang der Handpan wählen (DIN → USB-Gerät → … → DIN), dann Kanal
    o.midiweg_blatt_auf("quelle:handpan")
    _abh()
    _tippen(_hit("mw_blatt_zusatz", "eingang"))
    _a = _mwm._quelle(_mwm.lesen(), "handpan")["anschluss"]
    if not _a.startswith("usb:") or not o.mw.get("blatt") or "USB" not in o.mw["blatt"]["daten"]["zusatz"][0]["wert"]:
        raise AssertionError(f"Eingang der Handpan wechselt nicht auf ein USB-Gerät ({_a}, {o.mw.get('blatt')})")
    for _ in range(6):
        if _mwm._quelle(_mwm.lesen(), "handpan")["anschluss"] == "din":
            break
        _tippen(_hit("mw_blatt_zusatz", "eingang"))
    if _mwm._quelle(_mwm.lesen(), "handpan")["anschluss"] != "din":
        raise AssertionError("Eingang der Handpan kommt nicht zurück auf DIN")
    _tippen(_hit("mw_blatt_opt", 2))
    if _mwm.eingang_kanal("handpan") != 2 or _mwm.geraet_fuer("din", 2)["id"] != "handpan":
        raise AssertionError("Zuordnung Handpan DIN Kanal 2 greift nicht")
    _mwm.kanal_setzen("quelle:handpan", 0)
    # 5) Entschlacken: BeatStep erst bei Aktivität, verbergen, alle zeigen, anpinnen
    o._mw_laden()
    _abh()
    if "beatstep" in _ids():
        raise AssertionError(f"BeatStep steht ohne Aktivität im Bild: {_ids()}")
    _mwm.aktivitaet("usb:arturia-beatstep-pro", bytes([0x90, 60, 100]))
    _mwm.aktivitaet_schreiben(app="Mischpult", erzwingen=True)
    o._mw_laden()
    _abh()
    if "beatstep" not in _ids():
        raise AssertionError(f"BeatStep erscheint nicht, obwohl er eben gesendet hat: {_ids()}")
    o.midiweg_blatt_auf("quelle:keytar")
    _abh()
    _tippen(_hit("mw_blatt_zusatz", "verbergen"))
    o.back_action()
    _abh()
    if "keytar" in _ids() or not any(h[4] == "mw_alle" for h in o.trk_hits):
        raise AssertionError(f"Verborgene Keytar steht noch im Bild: {_ids()}")
    _foto("mischpult-midiweg-entschlackt")
    _tippen(_hit("mw_alle", None))
    if "keytar" not in _ids() or "tr8s" not in _ids():
        raise AssertionError(f"„alle Geräte zeigen“ zeigt nicht alle: {_ids()}")
    _foto("mischpult-midiweg-alle-480", 480)
    _tippen(_hit("mw_alle", None))
    _mwm.anzeige_setzen("keytar", "auto")
    _mwm.anzeige_setzen("tr8s", "angepinnt")
    _mwm.takt_setzen("app")
    o._mw_laden()
    _abh()
    if "tr8s" not in _ids():
        raise AssertionError("Angepinnte TR-8S verschwindet")
    _mwm.anzeige_setzen("tr8s", "auto")
    _mwm.takt_setzen("extern")
    _mwm.kanal_setzen("quelle:keytar", 0)
    o._mw_laden()
    _abh()
    _foto("mischpult-midiweg")
    _foto("mischpult-midiweg-480", 480)
    # Tastenlicht: im Blatt Pfeile/SEL an
    o.midiweg_blatt_auf("quelle:keytar")
    _abh()
    _k = o.karte_seite()
    if _k.get("SEL", ("", None))[0] != "wählen" or "UP" not in _k:
        raise AssertionError(f"karte() im Auswahlblatt: SEL/Pfeile fehlen ({_k.get('SEL')})")
    o.back_action()
    o.canvas.formen_bewegen = False
    print("MIDI-Weg: Takt-Schalter (3 Stellungen, Einstellungszeile), Auswahlblatt (Touch halten, SEL halten, Regler, "
          "Pfeile, BACK), Zuordnung Eingang/Kanal, Ausblenden/Anpinnen/alle zeigen, BeatStep bei Aktivität ✓")


_BILDER_MW = {}


# ---- „Was spielt gerade“-Leiste, MIDI-Weg und Bühnen-Check (gemeinsame Bibliothek, API 2) ----
try:
    from zynsimple import hintergrund as _hg

    def _abholen(sek=2.0):
        _e = time.monotonic() + sek
        while time.monotonic() < _e:
            _hg.abholen()
            time.sleep(0.02)

    o.mode, o.sig, o.locked = "mix", None, False
    o.draw()
    _svg = o.canvas.svg()
    if o._leiste_h() < 40 or "Handpan" not in _svg or "MIDI OUT" not in _svg or "Ton" not in _svg:
        raise AssertionError("Leiste fehlt im Mischpult (Handpan → MIDI OUT, Ton)")
    _hl = [h for h in o.hits if h[4] == "leiste"]
    if not any(h[6] == "takt" for h in _hl) or not any(h[4] == "lock" and h[6] == "leiste" for h in o.hits):
        raise AssertionError("Leiste: Takt-Feld oder Schloss nicht antippbar")
    if any(h[1] < o._leiste_h() - 2 for h in o.hits if h[4] in ("fader", "mute")):
        raise AssertionError("Kanalzüge liegen unter der Leiste")
    _bilder_neu = {"mischpult-leiste": _svg}
    _t0 = time.monotonic()
    _h = next(h for h in _hl if h[6] == "takt")
    o.on_press(Ev((_h[0] + _h[2]) / 2, (_h[1] + _h[3]) / 2))
    o.on_release(Ev((_h[0] + _h[2]) / 2, (_h[1] + _h[3]) / 2))
    if o.mode != "midiweg" or time.monotonic() - _t0 > 0.3:
        raise AssertionError(f"Takt-Feld öffnet den MIDI-Weg nicht sofort ({o.mode})")
    _abholen()
    _ft = o._mw_fokus_treffer()
    if not _ft or _ft[4] != "mw_takt":
        raise AssertionError(f"Takt-Feld der Leiste: Fokus liegt nicht auf dem Takt-Schalter ({_ft})")
    _svg = o.canvas.svg()
    for _w in ("MIDI-Weg", "Handpan", "Keytar", "TR-8S", "MIDI OUT", "Mischpult", "Thru", "Takt", "gibt den Takt"):
        if _w not in _svg:
            raise AssertionError(f"MIDI-Weg-Seite: „{_w}“ fehlt")
    _bilder_neu["mischpult-midiweg"] = _svg
    from zyngemeinsam import midiweg as _mwm
    _vor = _mwm.lesen()["ziele"][0]["kanal"]
    o.zynpot_cb(1, 1)                                     # Regler 2 = Streichfett-Kanal raus
    _abholen()
    if _mwm.lesen()["ziele"][0]["kanal"] != (_vor + 1) % 17:                # (save_intern ist hier eine Attrappe)
        raise AssertionError(f"Regler 2 stellt den Streichfett-Kanal nicht um (oder nicht ins Mischpult gespiegelt): "
                             f"{_vor} → {_mwm.lesen()['ziele'][0]['kanal']}, Mischpult {o.settings.get('thru_kanal_aus')}, "
                             f"Modus {o.mode}, Daten {bool((o.mw or {}).get('daten'))}")
    o.zynpot_cb(1, -1)
    _abholen()
    _mw_tests()
    _ws = type("WS", (), {"wsleds": [9] * 20, "num_leds": 20, "create_color": staticmethod(lambda r, g, b: (r, g, b))})()
    o.paint_leds(_ws)
    from zyngemeinsam import tasten as _tg
    if any(_tg.ohne_blau(c) != tuple(c) for c in _ws.wsleds) or _ws.wsleds[o._led("STOP")] == (0, 0, 0):
        raise AssertionError(f"Tastenlicht MIDI-Weg (Grund-Karte) falsch – Blau oder STOP aus: {_ws.wsleds}")
    # PAD nochmal = Bühnen-Check
    o.open_buehnencheck(starten=False)
    _c = o._bc()
    for _n, _m in list(sys.modules.items()):           # Auftritts-Modus vorerst abgeschaltet – hier sein Verhalten prüfen
        if _n.endswith("auftritt") and hasattr(_m, "ABGESCHALTET"):
            _m.ABGESCHALTET = False
    _c.warten_s, _c.clock_s = 1.0, 0.2
    o.buehnencheck_taste("PLAY", "S")
    time.sleep(0.6)
    o.tick_buehnencheck()
    _svg = o.canvas.svg()
    if "Bühnen-Check" not in _svg or "Handpan" not in _svg or "WAS TUN" not in _svg:
        raise AssertionError("Bühnen-Check-Seite unvollständig")
    _bilder_neu["mischpult-buehnencheck-laeuft"] = _svg
    _c.warten(10)
    o.tick_buehnencheck()
    if _c.urteil()["stufe"] not in ("gruen", "rot"):
        raise AssertionError(f"Bühnen-Check endet nicht ({_c.urteil()})")
    _bilder_neu["mischpult-buehnencheck"] = o.canvas.svg()
    from zynsimple import auftritt as _au_zs
    if getattr(_au_zs, "ABGESCHALTET", False):          # vorerst abgeschaltet (7.12.2026): darf nie angehen
        if _au_zs.an() or os.path.exists(os.environ["ZS_AUFTRITT"]):
            raise AssertionError("Bühnen-Check schaltet den abgeschalteten Auftritts-Modus ein")
    elif not _au_zs.an():
        raise AssertionError("Bühnen-Check schaltet am Ende den Auftritts-Modus nicht ein")
    o.back_action()
    if o.mode != "mix":
        raise AssertionError("BACK aus dem Bühnen-Check landet nicht im Mischer")
    # PAD dreimal = Probe-Bericht · PLAY = Probe mitschreiben an/aus · Bericht mit Urteil je Kettenglied
    from zyngemeinsam import probe as _pr
    from zyngemeinsam import midiweg as _prmw
    o.open_midiweg()
    o.open_buehnencheck(starten=False)
    if _pr.an():                                        # (die Zufallstasten haben evtl. schon eine Probe gestartet)
        _pr.beenden("Test", warten=True)
    _pr.abschliessen(sofort=True)
    time.sleep(1.1)
    o.open_probe()
    _abholen(0.4)
    if "Probe-Bericht" not in o.canvas.svg() or "Probe mitschreiben" not in o.canvas.svg():
        raise AssertionError("Seite Probe-Bericht unvollständig (leer)")
    _bilder_neu["mischpult-probe-leer"] = o.canvas.svg()
    o.probe_taste("PLAY", "S")
    if not _pr.an() or not o.probe_an():
        raise AssertionError("PLAY auf der Seite Probe-Bericht schaltet das Mitschreiben nicht ein")
    for _k in range(30):
        _prmw.aktivitaet("din", bytes([0x90, 62 + _k % 5, 80]))
    o._probe_ms.schritt()
    o.paint_leds(_ws)
    if any(_tg.ohne_blau(c) != tuple(c) for c in _ws.wsleds) or _ws.wsleds[o._led("PLAY")] == (0, 0, 0):
        raise AssertionError(f"Tastenlicht Probe-Bericht falsch – Blau oder PLAY aus: {_ws.wsleds}")
    time.sleep(1.3)
    o.probe_taste("PLAY", "S")
    if _pr.an():
        raise AssertionError("PLAY schaltet das Mitschreiben nicht wieder aus")
    time.sleep(0.4)
    o._probe_ms.schritt()
    _pr.abschliessen(sofort=True)
    _e = time.monotonic() + 8
    while time.monotonic() < _e and not [x for x in _pr.liste() if not x["laeuft"]]:
        time.sleep(0.1)                                 # (der Mitschreiber schreibt den Bericht evtl. gerade selbst)
    if not [x for x in _pr.liste() if not x["laeuft"]]:
        raise AssertionError("Probe beendet, aber kein Bericht entstanden")
    o._probe_laedt = False
    o._probe_holen()
    time.sleep(0.4)
    _abholen()
    o.tick_probe()
    _svg = o.canvas.svg()
    if "Wahrscheinliche Ursache" not in _svg or "Handpan-MIDI kam an" not in _svg or "30 Noten" not in _svg:
        raise AssertionError("Probe-Bericht zeigt das Urteil nicht (30 Noten der Handpan): "
                             f"{_pr.liste()} · {_pr.bericht_text()[:1500]} · Seite: {getattr(o, '_probe_daten', None)}")
    _bilder_neu["mischpult-probe-bericht"] = _svg
    o.probe_taste("F1", "S")
    o.probe_taste("F2", "S")
    o.back_action()
    if o.mode != "mix":
        raise AssertionError("BACK aus dem Probe-Bericht landet nicht im Mischer")
    o.draw()
    _h = next(h for h in o.hits if h[4] == "lock" and h[6] == "leiste")
    o.press = ["lock", None, "leiste", None, time.monotonic(), False]
    o._long_press()                                       # lang drücken = Auftritts-Modus aus
    _au_zs.warten()
    if _au_zs.an() or o.locked:
        raise AssertionError("Schloss lang drücken schaltet den Auftritts-Modus nicht aus")
    # kurz tippen ändert nichts (aus Versehen) – nur 3 s halten schaltet an
    o.press = ["lock", None, "leiste", None, time.monotonic(), False]
    o.on_release(type("E", (), {"x": _h[0] + 2, "y": _h[1] + 2})())
    _au_zs.warten()
    if _au_zs.an():
        raise AssertionError("Schloss kurz antippen schaltet den Auftritts-Modus ein (soll nur nach 3 s Halten)")
    o.press = ["lock", None, "leiste", None, time.monotonic(), False]
    o._long_press()
    _au_zs.warten()
    if not _au_zs.an():
        raise AssertionError("Schloss 3 s halten schaltet den Auftritts-Modus nicht ein")
    o.press = ["lock", None, "leiste", None, time.monotonic(), False]
    o._long_press()
    _au_zs.warten()
    if _au_zs.an():
        raise AssertionError("Schloss 3 s halten schaltet den Auftritts-Modus nicht wieder aus")
    _bilder_neu.update(_BILDER_MW)
    if os.environ.get("ZS_FUZZ_BILDER"):
        for _k, _v in _bilder_neu.items():
            open(os.path.join(os.environ["ZS_FUZZ_BILDER"], f"{_k}.svg"), "w").write(_v)
    print("Leiste, MIDI-Weg (Regler, Takt-Feld, Grund-Karte) und Bühnen-Check (PLAY, Urteil, Auftritts-Modus) ✓")
except Exception:
    FEHLER.setdefault("MIDI-Weg/Bühnen-Check: " + traceback.format_exc().strip().splitlines()[-1], (traceback.format_exc(), []))
    o.mode, o.sig = "mix", None

# REC = globale Regel: antippen = ❄ Freeze (im Mischer), 5 s halten = Aufnahme an/aus; früher loslassen oder eine andere
# Taste bricht ab; ● REC-Knopf und Hotkey ebenso; REC-Licht füllt sich, blinkt beim Auslösen, pulsiert bei Aufnahme
try:
    for _ in range(8):
        if o.mode == "mix":
            break
        o.switch(16, "P"); o.switch(16, "S")
    o.mode, o.sig, o.locked = "mix", None, False
    o.settings["auftritt_schutz"] = False
    o.draw()

    class _X:
        def __init__(s): s.frz = False
        def is_frozen(s, c): return s.frz
        def set_freeze(s, c, on=None): s.frz = (not s.frz) if on is None else bool(on)
    _x_vorher = o.bridge.extras
    o.bridge.extras = _XX = _X()
    _snap_vorher = o.bridge.snapshot          # fester Stand: der Zufalls-Snapshot liefert manchmal nur die Summe (kein Kanal → kein Freeze)
    _fest_rec = _snap_vorher()
    _fest_rec["strips"] = [strip(1, "Handpan"), strip(2, "Didgeridoo"), strip(0, "Summe", "main")]
    o.bridge.snapshot = lambda *a, **k: _fest_rec
    o.data, o.strips, o.selected = _fest_rec, _fest_rec["strips"], 0
    _echt_uhr = o._halte_uhr
    o._halte_uhr = lambda: UHR[0]
    o._rec_ht = None                                  # neu anlegen – mit der simulierten Uhr
    grundstellung()                                   # Tastenbelegung, Hotkeys, „gehaltene“ Tasten des Zufallsteils: zurück
    # Erkenner JETZT anlegen und ohne eigene Hotkeys betreiben: er wartet mit echter Uhr (REC beginnt eine Übungs-
    # Kombination), die Prüfung hier läuft mit simulierter. Bis 11.56 geschah das nur, wenn es den Erkenner schon gab –
    # hatte der Zufall zuletzt einen Hotkey angelernt (danach wird der Erkenner neu angelegt), entstand er erst beim
    # ersten REC-Druck, mit Übungs-Hotkeys: „REC antippen: Freeze False“ (zufällig rot).
    o._kombi_erk()._fest = []
    o._erk._baue()
    REC_I = next(i_ for i_ in range(4, 36) if o._pad_role(i_) == "REC")
    o._admin_unten = False                            # (der Zufallsteil drückt Tasten ohne Loslassen – am Gerät gibt es das nicht)
    _REC_N = [0]
    _echt_action = o.bridge.action

    def _zaehl_action(cid, op, v=None):
        if op == "hf_rec":
            _REC_N[0] += 1
            return {"text": "ok", "on": _REC_N[0] % 2 == 1}
        return _echt_action(cid, op, v)
    o.bridge.action = _zaehl_action
    _recs = lambda: _REC_N[0]   # noqa: E731
    o.rec_on = False
    n0 = _recs()
    # 1) Antippen = Freeze, keine Aufnahme
    o.switch(REC_I, "P"); zeit(0.15); o.switch(REC_I, "S")
    if not _XX.frz or _recs() != n0:
        raise AssertionError(f"REC antippen: Freeze {_XX.frz}, Aufnahmen {_recs() - n0} (soll: Freeze an, keine Aufnahme)")
    o.switch(REC_I, "P"); zeit(0.15); o.switch(REC_I, "S")
    if _XX.frz:
        raise AssertionError("REC nochmal antippen schaltet Freeze nicht aus")
    # 1b) REC ALLEIN 6 s: keine Aufnahme – nur ADMIN + REC (seit 11.21), Hinweis im Bild
    o.switch(REC_I, "P")
    for _ in range(4):
        zeit(0.5)
    _svg_allein = o.canvas.svg()
    for _ in range(8):
        zeit(0.5)
    o.switch(REC_I, "L")
    if _recs() != n0 or _XX.frz:
        raise AssertionError(f"REC allein 6 s gehalten: Aufnahmen {_recs() - n0}, Freeze {_XX.frz} (soll: nichts)")
    if "ADMIN + REC" not in _svg_allein:
        raise AssertionError("REC allein gehalten: kein Hinweis „ADMIN + REC 5 s halten“")
    ADMIN_I = next(i_ for i_ in range(4, 36) if o._ist_admin(i_))
    o.switch(ADMIN_I, "P")                                # ab hier hält ADMIN (bis zum Ende dieses Teils)
    # 2) 4,9 s halten: nichts (kein Freeze, keine Aufnahme), Ring und Licht zeigen den Fortschritt
    _ws = type("WS", (), {"wsleds": [0] * 20, "num_leds": 20, "create_color": staticmethod(lambda r, g, b: (r, g, b))})()
    o.switch(REC_I, "P")
    leds_ = []
    for _ in range(9):
        zeit(0.5)
        o.paint_leds(_ws)
        leds_.append(_ws.wsleds[o._led("REC")])
    zeit(0.4)
    _svg = o.canvas.svg()
    if "weiter halten" not in _svg or "Aufnahme starten (1 s)" not in _svg:
        raise AssertionError("REC halten: kein Fortschrittsring/Text „weiter halten → Aufnahme starten (1 s)“ im Bild")
    _bilder_rec = _svg
    o.switch(REC_I, "B")
    if _recs() != n0 or _XX.frz:
        raise AssertionError(f"REC 4,9 s gehalten löst etwas aus (Aufnahmen {_recs() - n0}, Freeze {_XX.frz})")
    rot = [c[0] for c in leds_[1:]]
    if not all(b > a for a, b in zip(rot, rot[1:])) or any(c[2] > c[0] for c in leds_):
        raise AssertionError(f"REC-Licht füllt sich nicht stetig rot (ohne Blau): {leds_}")
    if "weiter halten" in o.canvas.svg():
        raise AssertionError("Ring bleibt nach dem Loslassen stehen")
    # 3) 5 s halten = Aufnahme an (genau einmal), Licht blinkt; Loslassen danach tut nichts mehr
    o.switch(REC_I, "P")
    for _ in range(10):
        zeit(0.5)
    zeit(0.06)
    if _recs() != n0 + 1:
        raise AssertionError(f"REC 5 s gehalten: Aufnahme {_recs() - n0}× umgeschaltet (soll 1×)")
    blink = []
    for _ in range(6):
        zeit(0.05)
        o.paint_leds(_ws)
        blink.append(_ws.wsleds[o._led("REC")])
    zeit(2.0)
    o.switch(REC_I, "L")
    if _recs() != n0 + 1 or _XX.frz or not o.rec_on:
        raise AssertionError(f"Nach dem Auslösen: Aufnahmen {_recs() - n0}, Freeze {_XX.frz}, rec_on {o.rec_on}")
    if (0, 0, 0) not in blink or not any(c[0] > 200 for c in blink):
        raise AssertionError(f"REC blinkt beim Auslösen nicht: {blink}")
    puls = set()
    for _ in range(12):
        zeit(0.1)
        o.paint_leds(_ws)
        puls.add(_ws.wsleds[o._led("REC")])
    if len(puls) < 4 or any(c[2] > c[0] for c in puls):
        raise AssertionError(f"REC pulsiert bei laufender Aufnahme nicht rot: {puls}")
    # 4) andere Taste während des Haltens bricht ab (auch nach 5 s nichts)
    o.switch(REC_I, "P")
    zeit(2.0)
    o.switch(REC_I + 2, "P"); o.switch(REC_I + 2, "S")          # PLAY (Echo-Wurf) dazwischen
    zeit(4.0)
    o.switch(REC_I, "L")
    if _recs() != n0 + 1 or _XX.frz:
        raise AssertionError("Andere Taste während REC gehalten wird bricht nicht ab")
    # 5) Regler dazwischen bricht ebenfalls ab
    o.switch(REC_I, "P"); zeit(1.0); o.zynpot_cb(0, 1); zeit(5.0); o.switch(REC_I, "L")
    if _recs() != n0 + 1:
        raise AssertionError("Regler während REC gehalten wird bricht nicht ab")
    # 6) ● REC-Knopf: antippen = nur Hinweis, 5 s Finger drauf = Aufnahme aus
    o.mode, o.sig = "mix", None
    o.draw()
    _h = next(h for h in o.hits if h[4] == "rec")
    o.on_press(Ev((_h[0] + _h[2]) / 2, (_h[1] + _h[3]) / 2)); zeit(0.1); o.on_release(Ev(0, 0))
    if _recs() != n0 + 1:
        raise AssertionError("● REC-Knopf antippen schaltet die Aufnahme um")
    o.on_press(Ev((_h[0] + _h[2]) / 2, (_h[1] + _h[3]) / 2))
    for _ in range(11):
        zeit(0.5)
    o.on_release(Ev(0, 0))
    if _recs() != n0 + 2 or o.rec_on:
        raise AssertionError(f"● REC-Knopf 5 s gehalten: Aufnahmen {_recs() - n0}, rec_on {o.rec_on}")
    # 7) Hotkey „Aufnahme an/aus“: auch nur nach 5 s
    o.kombi_aktion("aufnahme", True); zeit(0.2); o.kombi_aktion("aufnahme", False)
    o.kombi_aktion("aufnahme", True)
    for _ in range(11):
        zeit(0.5)
    o.kombi_aktion("aufnahme", False)
    if _recs() != n0 + 3:
        raise AssertionError(f"Hotkey Aufnahme: {_recs() - n0 - 2}× statt 1× (antippen darf nie aufnehmen)")
    # 8) Zufall: 400 wilde REC-Folgen – nie eine Aufnahme ohne 5 s am Stück, nie ein Hänger
    rnd = random.Random(7)
    erwartet = _recs()
    for _ in range(400):
        o.mode = "mix"
        dauer = rnd.choice([0.05, 0.2, 0.44, 1.0, 3.0, 4.9, 5.0, 5.6])
        andere = rnd.random() < 0.3 and dauer > 0.5
        o.switch(ADMIN_I, "S")                            # ADMIN je Versuch neu drücken – wie am Gerät
        o.switch(ADMIN_I, "P")
        o.switch(REC_I, "P")
        if andere:
            zeit(0.3)
            o.switch(REC_I + 1, "P"); o.switch(REC_I + 1, "S")       # STOP
            zeit(dauer - 0.3)
        else:
            zeit(dauer)
        o.switch(REC_I, rnd.choice("SBL"))
        if dauer >= 5.0 and not andere:
            erwartet += 1
        if _recs() != erwartet:
            raise AssertionError(f"Zufall REC: {dauer} s, andere Taste {andere}: {_recs()} Aufnahmen statt {erwartet}")
    o.switch(ADMIN_I, "S")                                # ADMIN los: war Teil von ADMIN + REC → kein Menü
    if o.mode != "mix" or o._admin_gehalten():
        raise AssertionError(f"ADMIN nach ADMIN + REC losgelassen öffnet etwas ({o.mode})")
    o._halte_uhr = _echt_uhr
    o.bridge.action = _echt_action
    o._rec_ht = None
    o.bridge.extras = _x_vorher
    o.bridge.snapshot = _snap_vorher
    o.rec_on = False
    if getattr(o, "_erk", None) is not None:
        o._erk._fest = None
    if os.environ.get("ZS_FUZZ_BILDER"):
        open(os.path.join(os.environ["ZS_FUZZ_BILDER"], "mischpult-rec-halten.svg"), "w").write(_bilder_rec)
    print("REC: antippen = Freeze, 4,9 s nichts, 5 s = Aufnahme (Ring, Licht füllt/blinkt/pulsiert), andere Taste/Regler "
          "bricht ab, ● REC-Knopf und Hotkey ebenso, 400 Zufallsfolgen ✓")
except Exception:
    FEHLER.setdefault("REC 5 s halten: " + traceback.format_exc().strip().splitlines()[-1], (traceback.format_exc(), []))
    o.mode, o.sig = "mix", None

# ---- Gesang: beide Seiten, jeder Knopf, Wischen, langer Druck, Tasten, Regler, Weg zurück; Knopf im Mischer und auf der Startseite
try:
    o.mode, o.sig = "mix", None
    o.open_gesang("effekte")
    _gs = o.gs
    for _seite, _worte in (("effekte", ("Autotune", "Harmonie", "Vocoder", "Roboter", "Höher", "Klar", "ganze Stimme")),
                           ("ton", ("Nur Handpan", "Phrygisch", "einmessen", "Eingang: Audio"))):
        o.open_gesang(_seite)
        _svg = o.canvas.svg()
        for _w in _worte:
            if _w not in _svg:
                raise AssertionError(f"Gesang {_seite}: „{_w}“ fehlt")
        if os.environ.get("ZS_FUZZ_BILDER"):                  # fürs Bild einmal ganz neu (die Attrappe verschiebt keine Flächen)
            if _seite == "effekte":
                _gs.vorlage_laden(2)
                _gs.st["an"] = True
            from zynsimple import glatt as _gl_g
            _gs.kern_status = lambda: "laeuft"
            _gs.stat = {"ein": -14.0, "stimmhaft": True, "note": 57.31, "ziel": 57.0}
            _gs.mithoerer = [{"name": "Handpan", "id": 1, "inputs": [1, 2]}] if _seite == "ton" else []
            _gl_g.vergessen(o, "gesang")
            o.canvas.delete("all")
            o.draw_gesang()
            open(os.path.join(os.environ["ZS_FUZZ_BILDER"], f"gesang-{_seite}.svg"), "w").write(o.canvas.svg())
            del _gs.kern_status
        for _h in list(o.gs_hits):
            if _h[4] in ("zurueck", "seite"):
                continue
            o.open_gesang(_seite)
            _p = Ev((_h[0] + _h[2]) / 2, (_h[1] + _h[3]) / 2)
            o.on_press(_p)
            o.on_release(_p)
        for _r in ("PLAY", "F1", "F2", "F3", "F4", "UP", "RIGHT", "DOWN", "LEFT", "PLAY"):
            o.gesang_taste(_r, "P")
        o.gesang_sel("S")
        for _i in range(4):
            o.gesang_dreh(_i, 1)
            o.gesang_dreh(_i, -1)
            o.gesang_regler_druck(_i)
        if not {"F1", "F2", "F3", "F4", "PLAY", "ZS3", "BACK", "SEL", "DREH1"} <= set(o.gesang_karte()):
            raise AssertionError("Gesang: Tastenkarte unvollständig")
    # Wischen auf einer Kachel stellt die Stärke und schaltet nicht um
    o.open_gesang("effekte")
    _h = next(h for h in o.gs_hits if h[4] == "fx" and h[5] == "chorus")
    _vor, _y = _gs.st["fx"]["chorus"], (_h[1] + _h[3]) / 2
    _gs.st["staerke"]["chorus"] = 0.5
    o.on_press(Ev(_h[0] + 20, _y)); o.on_motion(Ev(_h[0] + 70, _y)); o.on_release(Ev(_h[0] + 70, _y))
    if _gs.st["staerke"]["chorus"] <= 0.6 or not _gs.st["fx"]["chorus"]:
        raise AssertionError("Gesang: Wischen stellt die Stärke nicht (oder schaltet nicht ein)")
    # an, aber nicht gewählt: erster Tipp wählt nur (Regler 3), zweiter schaltet aus
    _gs.st["fx"]["chorus"], _gs.st["wahl"] = True, "tune"
    o.on_press(Ev(_h[0] + 20, _y)); o.on_release(Ev(_h[0] + 20, _y))
    _erst = (_gs.st["fx"]["chorus"], _gs.st["wahl"])
    o.on_press(Ev(_h[0] + 20, _y)); o.on_release(Ev(_h[0] + 20, _y))
    if _erst != (True, "chorus") or _gs.st["fx"]["chorus"]:
        raise AssertionError(f"Gesang: Tippen auf angeschaltete Kachel – erst wählen, dann aus ({_erst}, {_gs.st['fx']['chorus']})")
    # aus + Vorlage gewählt = Gesang an
    _gs.an_aus(False)
    o.open_gesang("effekte")
    _v = next(h for h in o.gs_hits if h[4] == "vorlage" and h[5] == 3)
    o.on_press(Ev(_v[0] + 5, _v[1] + 5)); o.on_release(Ev(_v[0] + 5, _v[1] + 5))
    if not _gs.ist_an():
        raise AssertionError("Gesang: Vorlage gewählt, Gesang blieb aus")
    o.open_gesang("effekte")
    o.gesang_fremd("ZS3", "S")
    if _gs.st["seite"] != "ton":
        raise AssertionError("Gesang: ZS3 wechselt die Seite nicht")
    _gs.an_aus(False)
    o.back_action()
    if o.mode != "mix":
        raise AssertionError(f"BACK aus dem Gesang landet in {o.mode}")
    _ans_alt = o.settings.get("mix_ansicht")
    for _ans in ("start", "spuren"):
        o.settings["mix_ansicht"] = _ans
        o.sig = None
        o.draw()
        if not any(h[4] == "gesang" for h in o.hits):
            raise AssertionError(f"Mischer-Ansicht „{_ans}“: kein Knopf 🎤 Gesang")
        if os.environ.get("ZS_FUZZ_BILDER"):
            open(os.path.join(os.environ["ZS_FUZZ_BILDER"], f"gesang-mischer-{_ans}.svg"), "w").write(o.canvas.svg())
    o.settings["mix_ansicht"] = _ans_alt
    o.canvas.delete("all")
    print("Gesang (zwei Seiten, alle Knöpfe, Wischen, Tasten, Regler, Knöpfe im Mischer) ✓")
except Exception:
    FEHLER.setdefault("Gesang: " + traceback.format_exc().strip().splitlines()[-1], (traceback.format_exc(), []))
o.mode, o.sig = "mix", None

# ---- Begleitung: Seite zeichnen, jeder Knopf, Tasten, Regler; Klangteppich: Töne- und Bearbeiten-Seite ----
try:
    o.mode, o.sig = "mix", None
    o.open_begleitung()
    _bg = o.bg
    _t = time.monotonic()
    for _k, _n in enumerate([50, 57, 58, 60, 62, 64, 65, 67, 69, 62, 57, 50]):
        _bg.hoerer.ton(_t - 6 + _k * 0.5, _n, 70 + (_k % 4 == 0) * 40)
        _bg.zeiten.append((_t - 6 + _k * 0.5, _n, 70 + (_k % 4 == 0) * 40))
    _bg.ana = _bg.hoerer.auswerten(_t, 20)
    o.draw_begleitung()
    _svg_bg = o.canvas.svg()
    if "Was ich höre" not in _svg_bg or "Antworten" not in _svg_bg or "BPM" not in _svg_bg:
        raise AssertionError("Begleitung: Seite unvollständig (Was ich höre / Begleiter / Tempo)")
    for _h in list(o.bg_hits):
        if o.mode != "begleitung":
            o.open_begleitung()
        if _h[4] == "zurueck":
            continue
        o.begleitung_press(Ev((_h[0] + _h[2]) / 2, (_h[1] + _h[3]) / 2))
    for _r in ("PLAY", "F1", "F2", "F3", "F4", "PLAY"):
        o.begleitung_taste(_r, "P")
    for _i in range(4):
        o.begleitung_dreh(_i, 1)
        o.begleitung_regler_druck(_i)
    _bg.st["an"] = False
    _bg.alles_aus()
    o.back_action()
    if o.mode != "mix":
        raise AssertionError(f"BACK aus der Begleitung landet in {o.mode}")
    o.open_klang("toene")
    o.draw_klang()
    # Rhythmus: Tasten, Tippen auf Schritte, Regler – danach wieder „Jeder Ton“
    o.open_klang("rhythmus")
    o.draw_klang()
    if "Rhythmus" not in o.canvas.svg():
        raise AssertionError("Seite Rhythmus geht nicht auf")
    for _r in ("F2", "F2", "F3", "F4", "F1", "F3", "F4"):
        o.klang_taste(_r, 0, "P")
    for _h in [h for h in o.kl_hits if h[4] in ("m_tipp", "m_laenge", "m_wahl", "schritt")][:12]:
        o._kl_aktion(_h[4], _h[5])
        o._kl_neu()
    for _i in range(4):
        o.klang_dreh(_i, 1)
    from zynsimple import glatt as _gl_r
    _gl_r.vergessen(o, "klang")
    o.canvas.delete("all")
    o.draw_klang()
    if "Atempause" not in o.canvas.svg():
        raise AssertionError("Rhythmus-Seite neu gezeichnet: Feinheiten fehlen")
    if "Tempo aus der Handpan" not in o.canvas.svg():
        raise AssertionError("Rhythmus-Seite: Schalter „Tempo aus der Handpan“ fehlt")
    # Ausgangslage festlegen: die Zufalls-Eingaben davor können „Im Takt“ ausgeschaltet oder eine Clock hinterlassen haben –
    # dann steht dort zu Recht etwas anderes (25.12.2026, Saat 6 im CI)
    o.kl.st["takt_an"] = 1
    _takte_vor = {_n: _s.pop("takt") for _n, _s in (getattr(getattr(o.kl.b, "geraete", None), "stat", None) or {}).items() if "takt" in _s}
    for _v in range(5):      # der Klangteppich-Faden setzt kern_stat selbst zurück – fällt das genau dazwischen, nochmal
        o.kl.kern_stat = dict(o.kl.kern_stat or {}, bpm=97.0)
        o.kl.kern_zeit = time.monotonic()
        _gl_r.vergessen(o, "klang")
        o.canvas.delete("all")
        o.draw_klang()
        if "97 BPM aus deinem Handpan-Spiel" in o.canvas.svg():
            break
        time.sleep(0.05)
    if "97 BPM aus deinem Handpan-Spiel" not in o.canvas.svg():
        raise AssertionError("Rhythmus-Seite: erkanntes Handpan-Tempo wird nicht gezeigt – "
                             f"{o.kl.takt_quelle()} im Takt {o.kl._wert('takt_an')} {o.kl.kern_stat}")
    for _n, _t in _takte_vor.items():
        o.kl.b.geraete.stat[_n]["takt"] = _t
    o.kl.kern_stat = {}
    if os.environ.get("ZS_FUZZ_BILDER"):
        open(os.path.join(os.environ["ZS_FUZZ_BILDER"], "klang-rhythmus.svg"), "w").write(o.canvas.svg())
    for _k in ("muster_nr", "lebendig", "atem", "tupfer", "nur_neue", "takt_an", "takt_auto", "raster", "weiter", "echo_takt"):
        o.kl.regler_grundwert(_k)
    o.open_klang("auswahl")
    o.kl.waehlen(0, 0)
    o._kl_aktion("bearbeiten", None)
    o._kl_neu()
    if o.kl.st["seite"] != "bearbeiten" or "Original" not in o.canvas.svg():
        raise AssertionError("Klang bearbeiten: Seite geht nicht auf")
    _svg_kb = o.canvas.svg()
    from zynsimple import glatt as _gl
    _gl.vergessen(o, "klang")
    o.canvas.delete("all")
    o.draw_klang()
    _svg_kb2 = o.canvas.svg()
    if os.environ.get("ZS_FUZZ_BILDER"):
        open(os.path.join(os.environ["ZS_FUZZ_BILDER"], "klang-bearbeiten-voll.svg"), "w").write(_svg_kb2)
    for _r in ("F2", "DOWN", "RIGHT", "F4", "F4", "LEFT"):
        o.klang_taste(_r, 0, "P")
    o.klang_dreh(0, 1)
    o.back_action()
    if o.kl.st["seite"] == "bearbeiten":
        raise AssertionError("BACK beim Bearbeiten bleibt hängen")
    if os.environ.get("ZS_FUZZ_BILDER"):
        open(os.path.join(os.environ["ZS_FUZZ_BILDER"], "mischpult-begleitung.svg"), "w").write(_svg_bg)
        open(os.path.join(os.environ["ZS_FUZZ_BILDER"], "klang-bearbeiten.svg"), "w").write(_svg_kb)
    o.mode, o.sig = "mix", None
    print("Begleitung (Seite, Knöpfe, Tasten, Regler) und Klang bearbeiten ✓")
except Exception:
    FEHLER.setdefault("Begleitung/Bearbeiten: " + traceback.format_exc().strip().splitlines()[-1], (traceback.format_exc(), []))
    o.mode, o.sig = "mix", None

# ---- „Der Beat bleibt in der Hand“: Menü offen → Hotkeys und Regler 2–4 wirken wie auf der letzten Seite (11.01) ----
try:
    # der Zufallsteil darf Tasten umbelegen und Hotkeys anlernen (z. B. F1 allein = Tap) – hier gilt wieder die Übungsbelegung
    grundstellung()
    _aktionen = []
    _echt_action2, _fx_vorher = o.bridge.action, o.bridge._fx_procs
    o.bridge.action = lambda cid, op, v=None: (_aktionen.append((cid, op, v)), _echt_action2(cid, op, v))[1]
    o.bridge._fx_procs = lambda *a, **k: [1, 2, 3, 4]
    _nudge = []
    _pf_vorher = PF.__getattr__
    o.pf.nudge_slot = lambda c, sl, d: _nudge.append((sl, d))
    o.zyngui.alt = False
    o.mode, o.sig = "mix", None
    o.draw()
    o.switch(14, "P"); o.switch(14, "S")                  # einmal eine Taste auf dem Mischer: letzte Seite = Mischer
    for menue in ("more", "settings", "track", "playlists"):
        {"more": o.open_more, "settings": o.open_settings, "track": lambda: o.open_track(1),
         "playlists": o.open_playlists}[menue]()
        if o.mode != menue:
            raise AssertionError(f"{menue} geht nicht auf ({o.mode})")
        _aktionen.clear(); _nudge.clear()
        o.switch(11, "P"); o.switch(11, "S")              # F1 = Effekt 1 des Kanals an/aus
        if not any(a[1] == "fx" and a[2] == 0 for a in _aktionen) or o.mode != menue:
            raise AssertionError(f"{menue}: F1 wirkt nicht wie im Mischer ({_aktionen}, {o.mode})")
        _aktionen.clear()
        o.switch(14, "P")                                 # PLAY = Echo-Wurf (solange gehalten)
        o.switch(14, "S")
        if [a[1:] for a in _aktionen if a[1] == "throw"] != [("throw", True), ("throw", False)] or o.mode != menue:
            raise AssertionError(f"{menue}: PLAY wirkt nicht wie im Mischer ({_aktionen})")
        _aktionen.clear()
        o.switch(13, "P"); o.switch(13, "S")              # STOP = Panik
        if not any(a[1] == "panic" for a in _aktionen):
            raise AssertionError(f"{menue}: STOP ist keine Panik")
        o.zynpot_cb(2, 3)                                 # Regler 3 = dritter Live-Regler des Kanals
        if _nudge != [(2, 3)] or o.mode != menue:
            raise AssertionError(f"{menue}: Regler 3 wirkt nicht wie im Mischer ({_nudge}, {o.mode})")
        _nudge.clear()
        _f0 = (getattr(o, "fokus_i", 0), getattr(o, "fokus_aktiv", False))
        o.zynpot_cb(0, 1)                                 # Regler 1 = Menü (wählen), nicht der Mischer
        if _nudge:
            raise AssertionError(f"{menue}: Regler 1 geht an den Mischer statt ans Menü")
        o.switch(TASTE_RUNTER, "P"); o.switch(TASTE_RUNTER, "S")
        if _nudge or o.mode != menue:
            raise AssertionError(f"{menue}: ▼ bedient nicht das Menü ({_nudge})")
        for fenster in (5, 7, 10):                        # MIXER, ZS3, PAD nur antippen: kein Fensterwechsel
            o.switch(fenster, "P"); o.switch(fenster, "S")
            if o.mode != menue:
                raise AssertionError(f"{menue}: Fenster-Taste {fenster} angetippt wechselt das Fenster ({o.mode})")
        _ws = type("WS", (), {"wsleds": [9] * 20, "num_leds": 20, "create_color": staticmethod(lambda r, g, b: (r, g, b))})()
        o.paint_leds(_ws)
        _k = o.karte_menue()
        if _ws.wsleds[o._led("F1")] != tuple(o.karte_mischer()["F1"][1]) or _ws.wsleds[15] != (140, 60, 20) \
                or _k["SEL"][1] != (120, 110, 90) or _k["UP"][1] != (150, 100, 20) or "Echo" not in _k["PLAY"][0] \
                or any(c[2] > c[0] and c[2] > c[1] for c in _ws.wsleds):
            raise AssertionError(f"{menue}: Licht im Menü ist nicht Menü + Mischer: {_ws.wsleds}")
        o.switch(16, "P"); o.switch(16, "S")              # BACK bedient das Menü
        if menue == "more" and o.mode != "mix":
            raise AssertionError(f"BACK schließt ⋯ nicht ({o.mode})")
        o.mode, o.sig = "mix", None
    # Fenster-Taste gehalten + F2 → beide an den Mischer (Hotkey), Tastenkarte im Bild, Loslassen ohne Antippen
    o.open_more()
    o.switch(10, "P")                                     # PAD halten
    zeit(0.3)
    if "PAD gehalten" not in o.canvas.svg() or "Szene" not in o.canvas.svg() and "Effekt" not in o.canvas.svg():
        raise AssertionError("Tastenkarte erscheint nicht beim Halten im Menü")
    _karte_h = o.karte_menue()
    if _karte_h.get("PAD", ("", None))[1] != (120, 110, 90):
        raise AssertionError(f"Gehaltene Fenster-Taste leuchtet nicht warmweiß: {_karte_h.get('PAD')}")
    _aktionen.clear()
    o.switch(15, "P"); o.switch(15, "S")
    # PAD ist weiter gehalten: die Ebene gilt weiter (bis 11.56 vergaß die Weiche sie nach der ersten Taste – die
    # Tastenkarte verschwand, und PAD + ▲ ging ans Menü statt an die Seite)
    if o._menue_weiche().ebene_gehalten() != "PAD" or "PAD gehalten" not in o.canvas.svg():
        raise AssertionError(f"PAD gehalten + F2: danach gilt PAD nicht mehr als gehalten ({o._menue_weiche().ebene_gehalten()})")
    if o.karte_menue().get("PAD", ("", None))[1] != (120, 110, 90):
        raise AssertionError("PAD gehalten + F2: PAD leuchtet danach nicht mehr warmweiß")
    _nudge.clear()
    _fok0 = (getattr(o, "fokus_aktiv", False), getattr(o, "fokus_i", None))
    o.switch(TASTE_HOCH, "P"); o.switch(TASTE_HOCH, "S")
    if _nudge != [(0, 3)] or (getattr(o, "fokus_aktiv", False), getattr(o, "fokus_i", None)) != _fok0 or o.mode != "more":
        raise AssertionError(f"PAD gehalten + F2, dann ▲: geht ans Menü statt an die Seite ({_nudge}, {o.mode})")
    o.zynpot_cb(0, 2)                                     # auch Regler 1 gehört bei gehaltener Ebene weiter der Seite
    if _nudge != [(0, 3), (0, 2)]:
        raise AssertionError(f"PAD gehalten, zweite Eingabe Regler 1: geht ans Menü statt an die Seite ({_nudge})")
    _nudge.clear()
    o.switch(10, "S")
    if o.mode != "more" or "PAD gehalten" in o.canvas.svg() or o._menue_weiche().ebene_gehalten() is not None:
        raise AssertionError(f"PAD + F2 im Menü wechselt das Fenster oder die Tastenkarte bleibt ({o.mode})")
    o.switch(TASTE_HOCH, "P"); o.switch(TASTE_HOCH, "S")  # PAD los: ▲ gehört wieder dem Menü
    if _nudge:
        raise AssertionError(f"nach dem Loslassen von PAD geht ▲ weiter an die Seite ({_nudge})")
    if os.environ.get("ZS_FUZZ_BILDER"):
        o.switch(10, "P"); zeit(0.3)
        open(os.path.join(os.environ["ZS_FUZZ_BILDER"], "mischpult-menue-tastenkarte.svg"), "w").write(o.canvas.svg())
        o.switch(10, "S")
    # MENU schließt das Menü
    o.switch(4, "P"); o.switch(4, "S")
    if o.mode != "mix":
        raise AssertionError(f"MENU schließt ⋯ nicht ({o.mode})")
    # Klangteppich als letzte Seite: PLAY im Menü schaltet den Klangteppich, das Menü bleibt
    o.open_klang("auswahl")
    _an0 = o.kl.ist_an()
    o.switch(8, "P"); o.switch(8, "S")                    # ALT gehört dem Zynthian (nicht der Weiche)
    o.open_more()
    o.switch(14, "P"); o.switch(14, "S")
    if o.mode != "more" or o.kl.ist_an() == _an0:
        raise AssertionError(f"Klangteppich: PLAY im Menü wirkt nicht wie auf dem Klangteppich ({o.mode}, {o.kl.ist_an()})")
    o.switch(4, "P"); o.switch(4, "S")
    if o.mode != "klang":
        raise AssertionError(f"MENU aus dem Menü führt nicht zurück auf den Klangteppich ({o.mode})")
    if o.kl.ist_an() != _an0:
        o.switch(14, "P"); o.switch(14, "S")
    o.mode, o.sig = "mix", None
    o.bridge.action, o.bridge._fx_procs = _echt_action2, _fx_vorher
    del o.pf.nudge_slot
    print("Menü offen: F1/PLAY/STOP/Regler 3 wie im Mischer, Regler 1/▼/BACK/MENU fürs Menü, Fenster-Tasten antippen "
          "wechseln nicht, Licht = Menü + letzte Seite, Klangteppich als letzte Seite ✓")
except Exception:
    FEHLER.setdefault("Menü durchreichen: " + traceback.format_exc().strip().splitlines()[-1], (traceback.format_exc(), []))
    o.mode, o.sig = "mix", None

# ---- „… startet …“ ist nie eine Sackgasse: BACK und (beim Wechsel-Bild) ein Tipp führen zurück, kein Tipp fällt auf die
#      unsichtbaren Mischer-Knöpfe darunter durch; startet das andere Programm nicht, steht es nach der Wartezeit da ----
try:
    grundstellung()
    import zynsimple as _zs_start
    o.mode, o.sig = "mix", None
    o.draw()
    _akt_s = []
    _echt_action3 = o.bridge.action
    o.bridge.action = lambda cid, op, v=None: (_akt_s.append((cid, op, v)), _echt_action3(cid, op, v))[1]
    _alle_hits = [h for h in alle_hits() if h[2] - h[0] < 400]
    for _name, _auf in (("update", lambda: o.show_update("DJ-Pult startet …", "x")),
                        ("wechsel", lambda: o._wechsel_schirm("Barden Beats startet …", "x"))):
        o.mode, o.sig = "mix", None
        o.draw()
        _auf()
        if o.mode != _name:
            raise AssertionError(f"{_name}-Bild geht nicht auf ({o.mode})")
        _akt_s.clear()
        for _h in _alle_hits:                              # überall hintippen, wo im Mischer ein Knopf lag
            if o.mode != _name:
                _auf()
            o.on_press(Ev((_h[0] + _h[2]) / 2, (_h[1] + _h[3]) / 2))
            o.on_release(Ev((_h[0] + _h[2]) / 2, (_h[1] + _h[3]) / 2))
            if o.mode not in (_name, "mix"):
                raise AssertionError(f"{_name}-Bild: ein Tipp öffnet „{o.mode}“ (unsichtbarer Knopf des Mischers darunter)")
        if _akt_s:
            raise AssertionError(f"{_name}-Bild: Tipps lösen Mischer-Aktionen aus: {_akt_s[:4]}")
        _auf()
        o.switch(16, "P"); o.switch(16, "S")              # BACK
        if o.mode != "mix":
            raise AssertionError(f"{_name}-Bild: BACK führt nicht zurück ins Mischpult ({o.mode})")
    # fertige/gescheiterte Meldung: BACK schließt wie Antippen (und räumt den Fortschritt ab)
    import zynsimple.fortschritt as _fs_s
    _fs_s.start("Probe", [("eins", 1)])
    _fs_s.fehler("ging nicht")
    o.show_update("Probe ging nicht", "Antippen zum Schließen", error=True)
    o.switch(16, "P"); o.switch(16, "S")
    if o.mode != "mix" or _fs_s.STAND.get("aktiv"):
        raise AssertionError(f"Fehler-Meldung: BACK schließt nicht oder der Fortschritt bleibt stehen ({o.mode})")
    # Start überwachen: steht nach der Wartezeit noch „… startet …“ da → Fehler-Meldung, die man schließen kann
    o.show_update("DJ-Pult startet …", "x")
    _zs_start._start_abwarten_hintergrund(o, "DJ-Pult startet …", "Das DJ-Pult", nach=0.01)
    if o.mode != "update" or not o.upd.get("error") or "nicht gestartet" not in o.upd.get("text", ""):
        raise AssertionError(f"Start, der nicht übernimmt: keine Meldung ({o.mode}, {getattr(o, 'upd', None)})")
    o.on_press(Ev(10, 10)); o.on_release(Ev(10, 10))
    if o.mode != "mix":
        raise AssertionError("Meldung „nicht gestartet“ lässt sich nicht wegtippen")
    # … und meldet nichts, wenn inzwischen etwas anderes zu sehen ist
    o.show_update("Etwas anderes", "x")
    _zs_start._start_abwarten_hintergrund(o, "DJ-Pult startet …", "Das DJ-Pult", nach=0.01)
    if o.upd.get("error"):
        raise AssertionError("Start-Überwachung überschreibt eine andere Anzeige")
    o.bridge.action = _echt_action3
    o.mode, o.sig = "mix", None
    print("Start-/Wechsel-Bild: BACK führt zurück, kein Tipp fällt durch, gescheiterter Start wird gemeldet ✓")
except Exception:
    FEHLER.setdefault("Start-/Wechsel-Bild: " + traceback.format_exc().strip().splitlines()[-1], (traceback.format_exc(), []))
    o.mode, o.sig = "mix", None

# ---- Scheitert der Takt einer Seite (Fehler beim Zeichnen), bleibt sie nicht für immer stehen und füllt nicht das
#      Protokoll: nach ≈ 2 s zurück ins Mischpult; kaputte Stand-Dateien der Nacht-Analyse legen den Mischer nicht lahm ----
try:
    grundstellung()
    FEHLER_VOR = len(FEHLER)
    _n_log = [0]

    class _Zaehl(logging.Handler):
        def emit(self, rec):
            if "ZynSimple Bildschirm" in rec.getMessage():
                _n_log[0] += 1
    _zh = _Zaehl()
    _fang = [h for h in logging.getLogger().handlers if isinstance(h, Fang)]
    for _h in _fang:
        logging.getLogger().removeHandler(_h)            # diese Fehler sind hier gewollt
    logging.getLogger().addHandler(_zh)
    o.open_settings()
    _echt_ts = o.tick_settings
    o.edit_tick = 0

    def _kaputt():
        raise RuntimeError("Probe: Seite kaputt")
    o.tick_settings = _kaputt
    _uhr_echt = scr.time.monotonic
    _uhr = [_uhr_echt()]
    scr.time.monotonic = lambda: _uhr[0]                 # der Takt alle 80 ms – mit gestellter Uhr
    for _ in range(12 * 6):
        _uhr[0] += 0.08
        o.tick()
    o.tick_settings = _echt_ts
    if o.mode != "mix":
        raise AssertionError(f"Seite mit Fehler im Takt bleibt stehen ({o.mode})")
    if not 1 <= _n_log[0] <= 3:
        raise AssertionError(f"Fehler im Takt: {_n_log[0]} Protokoll-Einträge (soll: einer, nicht bei jedem Takt)")
    # Mischer selbst scheitert vorübergehend: danach baut er sich wieder ganz auf
    _echt_sig = o._signature
    o._signature = _kaputt
    _uhr[0] += 10
    o.mode, o.sig = "mix", None
    for _ in range(12 * 5):
        _uhr[0] += 0.08
        o.tick()
    o._signature = _echt_sig
    _uhr[0] += 0.08
    _n_vor = _n_log[0]
    o.tick()
    scr.time.monotonic = _uhr_echt
    if o.mode != "mix" or len(o.canvas.find_all()) < 20 or _n_log[0] != _n_vor:
        raise AssertionError(f"Mischer erholt sich nach einem Fehler im Takt nicht ({o.mode}, {len(o.canvas.find_all())} Teile)")
    _n_log[0] = 1
    # Stand-Dateien der Nacht-Analyse mit falschem Inhalt (Liste, Zahl, Müll): der Mischer zeichnet weiter
    _nd2 = tempfile.mkdtemp()
    _alt_pf = (o.NACHT, o.ANALYSE_STAND, o.STEMS_STAND)
    o.NACHT, o.ANALYSE_STAND, o.STEMS_STAND = os.path.join(_nd2, "nacht"), os.path.join(_nd2, "a.json"), os.path.join(_nd2, "s.json")
    open(o.NACHT, "w").close()
    for _inhalt in ("[1, 2]", "7", "null", '"x"', "{halb", ""):
        for _pf in (o.ANALYSE_STAND, o.STEMS_STAND):
            open(_pf, "w").write(_inhalt)
        o._nacht_cache = None
        _n_log[0] = 0
        o.mode, o.sig = "mix", None
        o.tick()
        if o.mode == "idle":
            o.draw_nacht()
            o.stop_idle()
        if _n_log[0]:
            raise AssertionError(f"Nacht-Stand „{_inhalt}“ lässt den Takt scheitern")
    os.remove(o.NACHT)
    o.NACHT, o.ANALYSE_STAND, o.STEMS_STAND = _alt_pf
    o._nacht_cache = None
    o._nacht_gezeigt = False
    logging.getLogger().removeHandler(_zh)
    for _h in _fang:
        logging.getLogger().addHandler(_h)
    o.mode, o.sig = "mix", None
    print("Fehler im Takt: einmal protokolliert, nach 3 s zurück ins Mischpult, Mischer erholt sich; kaputter Nacht-Stand stört nicht ✓")
except Exception:
    FEHLER.setdefault("Fehler im Takt: " + traceback.format_exc().strip().splitlines()[-1], (traceback.format_exc(), []))
    o.mode, o.sig = "mix", None
    for _h in [h for h in logging.getLogger().handlers if h.__class__.__name__ == "_Zaehl"]:
        logging.getLogger().removeHandler(_h)
    if not any(isinstance(h, Fang) for h in logging.getLogger().handlers):
        logging.getLogger().addHandler(Fang())
    try:
        scr.time.monotonic = _uhr_echt
    except NameError:
        pass

print("Modi besucht:", dict(MODI))
print("Hotkeys ausgelöst:", dict(HOTKEYS))
if SCHRITTE >= 2000 and sum(HOTKEYS.values()) < 5:
    FEHLER.setdefault("Hotkeys: der Zufall löst (fast) keine Kombinationen aus – Erkenner kaputt?", ("", []))
print("Dateien kaputt gemacht:", dict(KAPUTT))
print("Sackgassen (Modus nach 6× BACK nicht Mischer):", dict(SACKGASSE))
print(f"{len(FEHLER)} verschiedene Fehler")
if _LESBAR is not None:
    _l = _LESBAR.bericht(os.environ["ZS_LESBAR"])
    if os.environ.get("ZS_LESBAR_BILDER"):
        _LESBAR.bilder_speichern(os.environ["ZS_LESBAR_BILDER"])
    print(f"Lesbarkeit: {len(_l)} Stellen → {os.environ['ZS_LESBAR']}")
for k, (tb, verl) in FEHLER.items():
    print("=" * 100)
    print(k)
    print(tb[-1800:])
    print("Verlauf:", verl)
sys.stdout.flush()
# os._exit statt sys.exit: Hintergrund-Threads der Attrappe (Stick, Stimmgerät …) können beim normalen
# Aufräumen von Python abstürzen – das ist kein Fehler des Programms, würde den Test aber rot machen.
os._exit(1 if FEHLER or SACKGASSE else 0)
