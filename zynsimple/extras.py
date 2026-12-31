# -*- coding: utf-8 -*-
"""
ZynSimple Extras:
  - Automatisches Speichern (last_state.zss, wird beim Start geladen)
  - Effekt-Regler (alle Parameter eines Effekts)
  - Delay im Takt (Tempo vom Zynthian / TR-8S-Clock)
  - Freeze (lange, schwebende Hallfahne)
  - Fußschalter (MIDI-CC lernen und Aktionen auslösen)
  - Handpan-Vorlage (Audio-Kette mit Low-Cut, Kompressor, Delay, Hall)
"""

import json
import logging
import os
import re
import threading
import time
from . import sperre

log = logging.getLogger("zynsimple")

HOME_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE_FILE = os.path.join(HOME_DIR, "zynsimple_state.json")

DIVISIONS = {"1/2": 2.0, "1/4.": 1.5, "1/4": 1.0, "1/8.": 0.75, "1/8": 0.5, "1/8T": 1 / 3, "1/16": 0.25}

# Bevorzugte Plugins für die Handpan-Vorlage (erstes vorhandenes wird genommen)
HANDPAN_CHAIN = [
    ("lowcut", ["JV/HighPassFilter", "JV/Invada High Pass Filter (mono)",
                "JV/x42-eq - Parametric Equalizer Mono", "JV/Glame Highpass Filter"]),
    ("comp", ["JV/Calf Compressor", "JV/Calf Mono Compressor", "JV/Dyson compressor"]),
    ("delay", ["JV/Bollie Delay", "JV/Gxdigital_delay_st", "JV/GxEcho-Stereo", "JV/Calf Vintage Delay"]),
    ("reverb", ["JV/Dragonfly Hall Reverb", "JV/Dragonfly Plate Reverb", "JV/Calf Reverb", "JV/GVerb"]),
]

# Vorlagen für neue Spuren: Rollen in Signalreihenfolge
TRACK_TEMPLATES = {
    "handpan": HANDPAN_CHAIN,
    "vocal": [
        ("lowcut", HANDPAN_CHAIN[0][1]),
        ("comp", HANDPAN_CHAIN[1][1]),
        ("reverb", ["JV/Dragonfly Plate Reverb", "JV/Dragonfly Room Reverb", "JV/Calf Reverb", "JV/GVerb"]),
    ],
    "instrument": [
        ("lowcut", HANDPAN_CHAIN[0][1]),
        ("reverb", ["JV/Dragonfly Room Reverb", "JV/Dragonfly Plate Reverb", "JV/Calf Reverb", "JV/GVerb"]),
    ],
    "audio": [],
    "looper": [("looper", ["SL", "JV/SooperLooper", "AP/SooperLooper"])],
}

# Effekt-Auswahl: (Gruppe, Name, Symbol, [Plugins in Wunschreihenfolge])
FX_TILES = [
    ("Hall", "Großer Hall", "🏛", ["JV/Dragonfly Hall Reverb"]),
    ("Hall", "Platte", "✨", ["JV/Dragonfly Plate Reverb"]),
    ("Hall", "Raum", "🚪", ["JV/Dragonfly Room Reverb"]),
    ("Hall", "Wolken-Hall", "☁", ["JV/Aether", "JV/CloudReverb"]),
    ("Hall", "Shimmer", "🌟", ["JV/Shiroverb", "JV/Gxshimmizita"]),
    ("Hall", "Weicher Hall", "🌫", ["JV/MVerb", "JV/DuskVerb", "JV/GxReverb-Stereo"]),
    ("Echo", "Delay", "🔁", ["JV/Bollie Delay"]),
    ("Echo", "Echo", "〰", ["JV/GxEcho-Stereo"]),
    ("Echo", "Röhren-Echo", "📼", ["JV/GxTubeDelay", "JV/Calf Vintage Delay"]),
    ("Echo", "Digital-Delay", "⏱", ["JV/Gxdigital_delay_st"]),
    ("Echo", "Rückwärts", "⏪", ["JV/Calf Reverse Delay"]),
    ("Echo", "Pingpong", "↔", ["JV/Ping Pong Pan"]),
    ("Textur", "Granular", "🌾", ["JV/Granulator"]),
    ("Textur", "Glitzer-Körner", "💫", ["JV/Argotlunar2"]),
    ("Textur", "Harmonizer", "🎶", ["JV/Harmonizer", "JV/Harmonizer2"]),
    ("Textur", "Tonhöhe", "🎚", ["JV/MDA RePsycho!", "JV/Super Capo", "JV/Capo"]),
    ("Bewegung", "Chorus", "🌊", ["JV/Calf Multi Chorus", "JV/GxChorus-Stereo"]),
    ("Bewegung", "Flanger", "🌀", ["JV/Calf Flanger"]),
    ("Bewegung", "Phaser", "🌗", ["JV/Calf Phaser"]),
    ("Bewegung", "Tremolo", "💓", ["JV/Calf Pulsator"]),
    ("Bewegung", "Auto-Pan", "🎧", ["JV/TAP AutoPanner"]),
    ("Bewegung", "Rotor", "🎡", ["JV/Calf Rotary Speaker"]),
    ("Farbe", "Filter", "🎛", ["JV/Calf Filter"]),
    ("Farbe", "Wah / Hüllkurve", "👄", ["JV/Calf Envelope Filter"]),
    ("Farbe", "Sättigung", "🔥", ["JV/Calf Saturator"]),
    ("Farbe", "Tonband", "🎞", ["JV/CHOWTapeModel", "JV/Calf Tape Simulator"]),
    ("Farbe", "Vinyl", "💿", ["JV/Calf Vinyl"]),
    ("Farbe", "Bitcrusher", "👾", ["JV/Calf Crusher"]),
    ("Farbe", "Ringmodulator", "🔔", ["JV/Calf Ring Modulator"]),
    ("Farbe", "Stereo-Breite", "↹", ["JV/Calf Multi Spread"]),
    ("Dynamik", "Kompressor", "🗜", ["JV/Calf Compressor", "JV/Calf Mono Compressor"]),
]

# Synths zum Dazuschalten (spielen über den MIDI-Eingang mit)
SYNTH_TILES = [
    ("Fläche", "Pad-Synth", "", ["JV/padthv1"]),
    ("Fläche", "Surge XT", "", ["JV/Surge XT"]),
    ("Fläche", "Vaporizer", "", ["JV/Vaporizer2"]),
    ("Fläche", "String-Machine", "", ["JV/String machine"]),
    ("Fläche", "ZynAddSubFX", "", ["ZY"]),
    ("Analog", "OB-Xd", "", ["JV/Obxd"]),
    ("Analog", "Odin 2", "", ["JV/Odin2"]),
    ("Analog", "Helm", "", ["JV/Helm"]),
    ("Analog", "KR-106", "", ["JV/Ultramaster KR-106"]),
    ("Analog", "Monique", "", ["JV/Monique"]),
    ("Bass", "JC303 Acid", "", ["JV/JC303"]),
    ("Bass", "Triceratops", "", ["JV/Triceratops"]),
    ("FM & Glocken", "Dexed (DX7)", "", ["JV/Dexed"]),
    ("FM & Glocken", "Resonator", "", ["JV/RipplerX"]),
    ("FM & Glocken", "Gezupft", "", ["JV/Kars"]),
    ("Tasten", "E-Piano", "", ["JV/MDA ePiano"]),
    ("Tasten", "Klavier", "", ["PT", "JV/SO-kl5 Piano Synthesizer"]),
    ("Tasten", "Orgel", "", ["BF", "JV/Foo YC20 Organ"]),
    ("Tasten", "General-MIDI", "", ["JV/FluidGM", "FS"]),
]

RE_FREEZE = re.compile(r"freez|infinit|\bhold\b", re.I)
RE_DECAY = re.compile(r"decay|size|rt60|reverb.?time|length", re.I)
RE_FEEDBACK = re.compile(r"feed.?back|\bfb\b|repeat|regen", re.I)
RE_BPM = re.compile(r"bpm|tempo", re.I)
RE_TIME = re.compile(r"delay|time", re.I)
RE_NOT_TIME = re.compile(r"mode|sync|div|feed|mix|mod|rate|depth|wet|dry|level|gain|predelay|pre.?delay|width", re.I)
RE_HP_FREQ = re.compile(r"freq|cutoff|hpf|f0", re.I)


def _label(z):
    return str(getattr(z, "short_name", None) or getattr(z, "name", None) or z.symbol)


def _text(z):
    return f"{z.symbol} {getattr(z, 'name', '')}"


# Hall/Echo zahm einsetzen: Plugins kommen mit ihren eigenen Grundwerten – manche Halls (Dragonfly, Shiroverb, GVerb …)
# liegen mit vollem Effekt-Anteil und Trockensignal zusammen deutlich über dem Eingang, mit der Handpan und dem
# Klangteppich davor war die Summe schnell übersteuert (06.12.). Gilt nur beim Einsetzen – danach regelt man selbst.
RE_FX_NASS = re.compile(r"\bwet\b|late.?level|early.?level|tail|reverb.?level|\bamount\b|\bmix\b|effect.?level|blend|"
                        r"\bfeedback\b|\bfb\b|repeats", re.I)
RE_FX_TROCKEN = re.compile(r"\bdry\b", re.I)
RE_FX_RUECK = re.compile(r"feedback|\bfb\b|repeats", re.I)
FX_NASS_ANTEIL = 0.35          # Effekt-Anteil höchstens 35 % des Bereichs (dB-Regler: höchstens −6 dB)
FX_RUECK_ANTEIL = 0.45         # Echo-Rückkopplung höchstens 45 %
FX_TROCKEN_ANTEIL = 0.8        # Trockensignal höchstens 80 % (dB-Regler: höchstens 0 dB)


def fx_zaehmen(proc):
    """Hall/Echo nach dem Einsetzen auf sichere Werte (nur senken, nie anheben). → Liste „Regler: alt → neu“."""
    geaendert = []
    for z in list(getattr(proc, "controllers_dict", {}).values()):
        try:
            txt = _text(z)
            lo, hi, v = float(z.value_min), float(z.value_max), float(z.value)
            if hi <= lo or getattr(z, "is_toggle", False) or getattr(z, "is_integer", False) and hi - lo < 3:
                continue
            db = lo < 0 and "db" in (txt + " " + str(getattr(z, "unit", ""))).lower()
            if RE_FX_TROCKEN.search(txt):
                grenze = 0.0 if db else lo + FX_TROCKEN_ANTEIL * (hi - lo)
            elif RE_FX_NASS.search(txt):
                anteil = FX_RUECK_ANTEIL if RE_FX_RUECK.search(txt) else FX_NASS_ANTEIL
                grenze = min(hi, -6.0) if db else lo + anteil * (hi - lo)
            else:
                continue
            if v > grenze:
                z.set_value(grenze)
                geaendert.append(f"{_label(z)}: {v:g} → {grenze:g}")
        except Exception:
            continue
    return geaendert


def ist_raum_fx(eng):
    """Hall/Echo/Delay (die mit Effekt-Anteil) – an Namen erkannt."""
    return bool(re.search(r"reverb|verb|hall|delay|echo|shimmer|cloud|aether|ping.?pong|plate|room", str(eng), re.I))


class Extras:

    def __init__(self, bridge, settings):
        self.b = bridge
        self.settings = settings
        self.lock = threading.RLock()
        self.state = {"sync": {}, "foot": []}
        self._load()
        self.frozen = {}            # chain_id -> [(zctrl, alter Wert)]
        self.learn = None           # {"action":..., "chain":..., "fx":..., "mode":..., "ts":...}
        self.last_learn = None
        self.foot_held = {}         # (cc, chan) -> bool
        self.autosave_info = {"enabled": bool(settings.get("autosave", True)), "last": None, "error": None}
        self._last_hash = None
        self._boot = time.monotonic()
        self._dirty = None          # Zeitpunkt der letzten Änderung (noch nicht gespeichert)
        threading.Thread(target=self._sync_loop, name="zynsimple-sync", daemon=True).start()
        self._register_midi()

    # ------------------------------------------------------------------
    # Dauerhafter Zustand
    # ------------------------------------------------------------------

    def _load(self):
        try:
            from . import sicher                       # halbe/kaputte Datei → letzte gute .bak
            d = sicher.json_lesen(STATE_FILE, None)
            if d is None:
                if os.path.exists(STATE_FILE):
                    log.warning(f"ZynSimple: {STATE_FILE} fehlerhaft (auch keine gute .bak)")
                return
            for k, v in d.items():
                if k not in ("sync", "foot", "inputs"):
                    self.state[k] = v
            self.state["sync"] = dict(d.get("sync", {}))
            self.state["foot"] = list(d.get("foot", []))
            self.state["inputs"] = dict(d.get("inputs", {}))
        except FileNotFoundError:
            pass
        except Exception as e:
            log.warning(f"ZynSimple: {STATE_FILE} fehlerhaft ({e})")

    def _save(self):
        # Hier nur den Stand festhalten; geschrieben wird im Hintergrund (eine Karte, die gerade viel schreibt,
        # ließ sonst den Tk-Faden warten)
        try:
            from . import hintergrund, sicher
            text, pfad = json.dumps(self.state, ensure_ascii=False, indent=1), STATE_FILE
            # atomar, die vorige gute Fassung bleibt als .bak (dj/sicher_schreiben.py) – im Schreib-Faden
            hintergrund.schreiben(pfad, lambda: sicher.datei_schreiben(pfad, text))
        except Exception as e:
            log.warning(f"ZynSimple: Zustand nicht gespeichert ({e})")

    # ------------------------------------------------------------------
    # Hilfen
    # ------------------------------------------------------------------

    def fx_kind(self, proc):
        cat = ""
        try:
            cat = str(self.b.cm.engine_info.get(proc.eng_code, {}).get("CAT", ""))
        except Exception:
            pass
        name = f"{cat} {proc.get_name()} {proc.eng_code}".lower()
        if "reverb" in name or "verb" in name or "hall" in name:
            return "reverb"
        if "delay" in name or "echo" in name:
            return "delay"
        if "dynamic" in name or "compress" in name:
            return "comp"
        if "filter" in name or "eq" in name or "pass" in name:
            return "eq"
        return "other"

    @staticmethod
    def params(proc):
        """Alle Regler eines Effekts, nach Seiten gruppiert."""
        pages, seen = [], set()
        try:
            screens = proc.get_ctrl_screens() or {}
        except Exception:
            screens = {}
        for title, zctrls in screens.items():
            items = []
            for z in zctrls or []:
                if z is None or id(z) in seen or getattr(z, "not_on_gui", False):
                    continue
                if getattr(z, "is_bypass", False) or z.symbol in ("bypass", ":bypass"):
                    continue
                seen.add(id(z))
                items.append(z)
            if items:
                pages.append((str(title), items))
        if not pages:
            items = [z for z in getattr(proc, "controllers_dict", {}).values()
                     if not getattr(z, "not_on_gui", False) and not getattr(z, "is_bypass", False)]
            if items:
                pages.append(("Regler", items))
        return pages

    @staticmethod
    def zctrl_info(z):
        d = {"sym": z.symbol, "name": _label(z)}
        try:
            d["min"] = float(z.value_min)
            d["max"] = float(z.value_max)
            d["value"] = float(z.value) if not isinstance(z.value, str) else z.value
        except Exception:
            d["value"] = z.value
        if getattr(z, "labels", None):
            d["labels"] = [str(x) for x in z.labels]
        try:
            d["text"] = str(z.get_value2label())
        except Exception:
            d["text"] = str(z.value)
        d["toggle"] = bool(getattr(z, "is_toggle", False))
        d["int"] = bool(getattr(z, "is_integer", False))
        return d

    def find_fx(self, chain, index):
        procs = self.b._fx_procs(chain)
        if not 0 <= index < len(procs):
            raise KeyError("Effekt nicht gefunden")
        return procs[index]

    # ------------------------------------------------------------------
    # Effekt-Regler
    # ------------------------------------------------------------------

    def fx_detail(self, chain, index):
        proc = self.find_fx(chain, index)
        out = {"name": str(proc.get_name()), "kind": self.fx_kind(proc), "pages": [],
               "sync": self.state["sync"].get(str(proc.id)), "syncable": False,
               "divisions": list(DIVISIONS)}
        pins = set()
        pf = getattr(self.b, "perform", None)
        if pf:
            pins = {sym for eng, sym in pf.pinned(chain) if eng == proc.eng_code}
        for title, items in self.params(proc):
            ps = []
            for z in items:
                d = self.zctrl_info(z)
                d["pin"] = z.symbol in pins
                ps.append(d)
            out["pages"].append({"title": title, "params": ps})
        out["syncable"] = out["kind"] == "delay" and self._sync_target(proc) is not None
        out["tempo"] = self.tempo()
        out["trial"] = self.is_trial(chain, index)
        return out

    def set_param(self, chain, index, sym, value):
        proc = self.find_fx(chain, index)
        z = proc.controllers_dict.get(sym)
        if z is None:
            raise KeyError(f"Regler {sym} nicht gefunden")
        if getattr(z, "labels", None) and isinstance(value, str):
            z.set_value(z.get_label2value(value))
            return
        v = float(value)
        v = max(float(z.value_min), min(float(z.value_max), v))
        if getattr(z, "is_integer", False) or getattr(z, "is_toggle", False):
            v = int(round(v))
        z.set_value(v)
        # Wer den Delay-Zeitregler von Hand dreht, schaltet „im Takt“ ab
        if self.state["sync"].get(str(proc.id)) and z is self._sync_target(proc)[0]:
            self.set_sync(chain, index, None)

    def mark_dirty(self):
        self._dirty = time.monotonic()

    def nudge_param(self, proc, z, steps):
        self.mark_dirty()
        tgt = self._sync_target(proc) if proc is not None and self.state["sync"].get(str(proc.id)) else None
        if tgt and z is tgt[0]:
            with self.lock:
                self.state["sync"].pop(str(proc.id), None)
                self._save()
        try:
            if getattr(z, "labels", None) or getattr(z, "is_integer", False) or getattr(z, "is_toggle", False):
                z.nudge(1 if steps > 0 else -1)
            else:
                rng = float(z.value_max) - float(z.value_min)
                v = float(z.value) + steps * rng / 100.0
                z.set_value(max(float(z.value_min), min(float(z.value_max), v)))
        except Exception as e:
            log.debug(f"nudge: {e}")

    # ------------------------------------------------------------------
    # Effekt-Auswahl („Probier-Platz“: neuer Effekt ersetzt den letzten Versuch)
    # ------------------------------------------------------------------

    def synth_tiles(self):
        info = getattr(self.b.cm, "engine_info", None) or {}
        out = []
        for group, label, icon, engs in SYNTH_TILES:
            eng = next((e for e in engs if e in info), None)
            if eng:
                out.append({"group": group, "label": label, "icon": icon, "eng": eng})
        return out

    def all_synths(self):
        info = getattr(self.b.cm, "engine_info", None) or {}
        cats = {}
        for k, v in info.items():
            if v.get("TYPE") != "MIDI Synth":
                continue
            cats.setdefault(str(v.get("CAT") or "Andere"), []).append(
                {"eng": k, "name": str(v.get("TITLE") or v.get("NAME") or k.replace("JV/", "")), "on": bool(v.get("ENABLED"))})
        return [{"cat": c, "items": sorted(items, key=lambda x: (not x["on"], x["name"].lower()))}
                for c, items in sorted(cats.items())]

    def create_beatstep(self, drums=False):
        """BeatStep Pro: Bass (Kanal 1), Melodie (Kanal 2) und auf Wunsch Drums (Kanal 10) auf einmal."""
        from .geraete import BSP_SPUREN
        info = getattr(self.b.cm, "engine_info", None) or {}
        neu = []
        for key, titel, kanal, engs in BSP_SPUREN:
            if key == "drums" and not drums:
                continue
            eng = next((e for e in engs if e in info), None)
            if eng is None:
                log.warning(f"ZynSimple: kein Synth für {titel}")
                continue
            neu.append(self.create_synth(eng, kanal, titel))
        if not neu:
            raise RuntimeError("Keiner der passenden Synths ist auf diesem Zynthian")
        return neu[0]

    def create_synth(self, eng, midi_chan=0, title=None):
        """Neuer Kanal mit einem Synth, der über den MIDI-Eingang mitspielt."""
        info = getattr(self.b.cm, "engine_info", None) or {}
        if eng not in info:
            raise ValueError("Diesen Synth gibt es auf diesem Zynthian nicht")
        if not title:
            title = next((t["label"] for t in self.synth_tiles() if t["eng"] == eng), None) or \
                str(info[eng].get("TITLE") or eng.replace("JV/", ""))
        midi_chan = max(0, min(15, int(midi_chan)))
        done = {}
        ev = threading.Event()

        def run():
            import zynautoconnect
            cm, sm = self.b.cm, self.b.sm
            self.b.start_abwarten()
            try:
                sm.start_busy("zynsimple_synth", "Synth wird geladen")
            except Exception:
                pass
            try:
                cid = cm.add_chain(None, midi_chan, False, False, None, fast_refresh=True)
                if cid is None:
                    raise RuntimeError("Kanal konnte nicht angelegt werden")
                proc = cm.add_processor(cid, eng)
                if proc is None:
                    raise RuntimeError("Synth konnte nicht geladen werden")
                cm.add_processor(cid, "MI")
                try:
                    cm.set_chain_title(cid, title)
                except Exception:
                    cm.chains[cid].title = title
                try:
                    cm.rebuild_optimisation_cache()
                except Exception:
                    pass
                sperre.verbinden(audio=True, midi=True)
                # Ersten Klang laden, damit sofort etwas zu hören ist
                try:
                    banks = proc.get_bank_list() or []
                    bi = next((i for i, b in enumerate(banks) if b and b[0] not in ("*FAVS*", None, "")), None)
                    if bi is not None:
                        proc.set_bank(bi)
                    proc.load_preset_list()
                    pi = next((i for i, p in enumerate(proc.preset_list or []) if len(p) > 2 and p[2]), None)
                    if pi is not None:
                        proc.set_preset(pi)
                except Exception as e:
                    log.info(f"ZynSimple: Startklang nicht gesetzt ({e})")
                done["chain"] = cid
                log.info(f"ZynSimple: Synth {eng} als Kanal {cid} auf MIDI-Kanal {midi_chan + 1}")
            except Exception as e:
                done["error"] = str(e)
                log.exception(f"ZynSimple: Synth fehlgeschlagen: {e}")
            finally:
                try:
                    sm.end_busy("zynsimple_synth")
                except Exception:
                    pass
                ev.set()
                self.mark_dirty()

        threading.Thread(target=run, name="zynsimple-synth", daemon=True).start()
        ev.wait(25)
        if "error" in done:
            raise RuntimeError(done["error"])
        return done.get("chain")

    def mute_kind(self, kind, mute=None):
        """Alle Synth-Kanäle (oder Audio-Kanäle) auf einmal stumm / laut."""
        chains = [c for c in self.b._chains() if self.b._kind(c) == kind]
        if mute is None:
            mute = not all(bool(getattr(self.b._ctrl(c, "mute"), "value", 0)) for c in chains)
        for c in chains:
            self.b.set_toggle(c, "mute", 1 if mute else 0)
        return mute

    def fx_tiles(self):
        info = getattr(self.b.cm, "engine_info", None) or {}
        out = []
        for group, label, icon, engs in FX_TILES:
            eng = next((e for e in engs if e in info), None)
            if eng:
                out.append({"group": group, "label": label, "icon": icon, "eng": eng})
        return out

    def all_fx(self):
        info = getattr(self.b.cm, "engine_info", None) or {}
        cats = {}
        for k, v in info.items():
            if v.get("TYPE") != "Audio Effect" or k in ("MI", "MR") or not str(k).startswith("JV/"):
                continue
            cats.setdefault(str(v.get("CAT") or "Andere"), []).append(
                {"eng": k, "name": str(v.get("TITLE") or v.get("NAME") or k[3:]), "on": bool(v.get("ENABLED"))})
        return [{"cat": c, "items": sorted(items, key=lambda x: (not x["on"], x["name"].lower()))}
                for c, items in sorted(cats.items())]

    def _trial(self, chain):
        if not hasattr(self, "trials"):
            self.trials = {}
        pid = self.trials.get(chain.chain_id)
        for p in self.b._fx_procs(chain):
            if p.id == pid:
                return p
        return None

    def try_fx(self, chain, eng, keep=False):
        """Setzt einen Effekt in den Kanal. Gibt den Index des neuen Effekts zurück."""
        import zynautoconnect
        cm, sm = self.b.cm, self.b.sm
        info = getattr(cm, "engine_info", None) or {}
        if eng not in info:
            raise ValueError("Diesen Effekt gibt es auf diesem Zynthian nicht")
        if not hasattr(self, "trials"):
            self.trials = {}
        old = None if keep else self._trial(chain)
        from . import sperre
        sperre.pruefen(warte=5.0, was="Effekt laden")   # Hintergrund-Faden: nicht ewig auf eine liegengebliebene Sperre warten
        try:
            sm.start_busy("zynsimple_fx", "Effekt wird geladen")
        except Exception:
            pass
        try:
            if old is not None:
                new = cm.add_processor(chain.chain_id, eng, chain.get_slot(old))
                if new:
                    cm.remove_processor(chain.chain_id, old)
            else:
                slot = None
                for i, sl in enumerate(getattr(chain, "audio_slots", []) or []):
                    if sl and getattr(sl[0], "eng_code", None) in ("MI", "MR"):
                        slot = i
                        break
                new = cm.add_processor(chain.chain_id, eng, slot)
            if not new:
                raise RuntimeError("Effekt konnte nicht geladen werden")
            if ist_raum_fx(eng):
                g = fx_zaehmen(new)
                if g:
                    log.info(f"ZynSimple: {eng} zahm eingesetzt ({'; '.join(g)})")
            self._neu_im_takt(new)
            try:
                chain.rebuild_graph()
            except Exception:
                pass
            try:
                zynautoconnect.autoconnect()
            except Exception:
                sperre.verbinden(audio=True)
            if keep:
                self.trials.pop(chain.chain_id, None)
            else:
                self.trials[chain.chain_id] = new.id
        finally:
            try:
                sm.end_busy("zynsimple_fx")
            except Exception:
                pass
        procs = self.b._fx_procs(chain)
        return procs.index(new) if new in procs else len(procs) - 1

    def keep_fx(self, chain):
        if hasattr(self, "trials"):
            self.trials.pop(chain.chain_id, None)
        self.autosave(force=True)

    def remove_fx(self, chain, index):
        import zynautoconnect
        from . import sperre
        proc = self.find_fx(chain, index)
        sperre.pruefen(was="Effekt entfernen")        # läuft im Tk-Faden: nie auf die Autoconnect-Sperre warten
        self.b.cm.remove_processor(chain.chain_id, proc)
        try:
            chain.rebuild_graph()
        except Exception:
            pass
        sperre.verbinden(audio=True)
        if hasattr(self, "trials") and self.trials.get(chain.chain_id) == proc.id:
            self.trials.pop(chain.chain_id, None)
        self.state["sync"].pop(str(proc.id), None)
        self._save()

    def is_trial(self, chain, index):
        p = self._trial(chain)
        try:
            return p is not None and self.find_fx(chain, index) is p
        except Exception:
            return False

    # ------------------------------------------------------------------
    # Eingangspegel der Soundkarte (vor allem anderen – gegen Übersteuern)
    # ------------------------------------------------------------------

    def _input_ctrls(self):
        if getattr(self, "_inp", None) is not None:
            return self._inp
        self._inp = {}
        try:
            from zyngine.zynthian_controller import zynthian_controller
            proc = self.b.sm.alsa_mixer_processor
            eng = proc.engine
            cfgs = eng.get_mixer_zctrls(eng.device_name, None)
            for sym, cfg in cfgs.items():
                gp = cfg.get("graph_path")
                if isinstance(gp, list) and len(gp) > 3 and gp[3] == "capture_level" and not cfg.get("is_toggle"):
                    self._inp[sym] = zynthian_controller(eng, sym, cfg)
        except Exception as e:
            log.info(f"ZynSimple: Eingangspegel nicht lesbar ({e})")
        return self._inp

    def input_levels(self):
        out = []
        for sym, z in self._input_ctrls().items():
            d = self.zctrl_info(z)
            out.append(d)
        return out

    def set_input_level(self, sym, value):
        z = self._input_ctrls().get(sym)
        if z is None:
            raise KeyError("Eingangsregler nicht gefunden")
        if isinstance(value, dict):
            value = float(z.value) + float(value.get("step", 0))
        v = int(round(max(float(z.value_min), min(float(z.value_max), float(value)))))
        z.set_value(v)
        with self.lock:
            self.state.setdefault("inputs", {})[sym] = v
            self._save()

    def remember_inputs(self):
        """Aktuelle Eingangspegel der Soundkarte merken (auch wenn sie woanders verstellt wurden)."""
        try:
            proc = self.b.sm.alsa_mixer_processor
            eng = proc.engine
            cfgs = eng.get_mixer_zctrls(eng.device_name, None)
            inputs = {}
            for sym, cfg in cfgs.items():
                gp = cfg.get("graph_path")
                if isinstance(gp, list) and len(gp) > 3 and gp[3] == "capture_level" and not cfg.get("is_toggle"):
                    inputs[sym] = int(cfg.get("value"))
                    if sym in self._input_ctrls():
                        self._inp[sym].value = inputs[sym]
            if inputs:
                with self.lock:
                    self.state["inputs"] = inputs
                    self._save()
        except Exception as e:
            log.debug(f"Eingangspegel merken: {e}")

    def restore_inputs(self):
        saved = self.state.get("inputs") or {}
        for sym, v in saved.items():
            z = self._input_ctrls().get(sym)
            if z is not None:
                try:
                    if float(v) <= float(z.value_min):
                        # nie einen ZUGEDREHTEN Eingang wiederherstellen (11.08: Eingang stumm nach jedem Start)
                        log.info(f"ZynSimple: Eingangspegel {sym} war gemerkt auf Minimum – nicht wiederhergestellt")
                        continue
                except (TypeError, ValueError):
                    pass
                try:
                    z.set_value(int(v))
                except Exception as e:
                    log.debug(f"Eingangspegel {sym}: {e}")
        if saved:
            log.info(f"ZynSimple: {len(saved)} Eingangspegel wiederhergestellt")

    def save_now(self, reason="", warten=False):
        """Sofort speichern (beim Verlassen von Menüs und beim Herunterfahren). warten=True (nur beim Beenden):
        höchstens 3 s warten, bis alles auf der Karte ist."""
        try:
            self.remember_inputs()
            self.autosave(force=True, warten=warten)
            self._dirty = None
            log.info(f"ZynSimple: gespeichert ({reason})")
        except Exception as e:
            self.autosave_info["error"] = str(e)
            log.warning(f"ZynSimple: Speichern fehlgeschlagen ({e})")

    # ------------------------------------------------------------------
    # Delay im Takt
    # ------------------------------------------------------------------

    def tempo(self):
        """Tempo für „Delay im Takt“: kommt gerade MIDI-Clock (TR-8S …), deren gemessenes Tempo – das stimmt auch, wenn
        der Zynthian selbst nicht auf externe Clock gestellt ist (08.12.) –, sonst das Tempo des Zynthian."""
        t = self.clock_tempo()
        if t:
            return t
        try:
            t = float(self.b.sm.zynseq.get_tempo())
            if 20 <= t <= 400:
                return round(t, 1)
        except Exception:
            pass
        return None

    def clock_tempo(self):
        g = getattr(self.b, "geraete", None)
        jetzt, beste = time.time(), (0.0, None)
        for st in list((getattr(g, "stat", None) or {}).values()):
            t, bpm = st.get("takt") or 0.0, st.get("bpm") or 0.0
            if jetzt - t < 3.0 and 20 <= bpm <= 400 and t > beste[0]:
                beste = (t, round(bpm, 1))
        return beste[1]

    def _neu_im_takt(self, proc):
        """Ein neu eingesetztes Delay läuft gleich im Takt (Einstellung „delay_im_takt“, Grund 1/8 punktiert)."""
        div = self.settings.get("delay_im_takt", "1/8.")
        if not div or div not in DIVISIONS:
            return
        try:
            if self.fx_kind(proc) != "delay" or self._sync_target(proc) is None:
                return
            with self.lock:
                self.state["sync"][str(proc.id)] = div
                self._save()
            self._apply_sync(proc)
        except Exception as e:
            log.debug(f"Delay im Takt: {e}")

    def _sync_target(self, proc):
        """(zctrl, art) mit art = 'bpm' | 'ms' | 's' – oder None."""
        cands = list(getattr(proc, "controllers_dict", {}).values())
        for z in cands:
            t = _text(z)
            if RE_BPM.search(t) and not RE_NOT_TIME.search(t) and float(z.value_max) >= 120:
                return z, "bpm"
        for z in cands:
            t = _text(z)
            if RE_TIME.search(t) and not RE_NOT_TIME.search(t) and not getattr(z, "is_toggle", False):
                mx = float(z.value_max)
                if mx > 20:
                    return z, "ms"
                if mx > 0.2:
                    return z, "s"
        return None

    def set_sync(self, chain, index, division):
        proc = self.find_fx(chain, index)
        with self.lock:
            if division:
                if division not in DIVISIONS:
                    raise ValueError("Unbekannte Notenlänge")
                if self._sync_target(proc) is None:
                    raise ValueError("Dieses Delay hat keinen Zeitregler, den ZynSimple erkennt")
                self.state["sync"][str(proc.id)] = division
            else:
                self.state["sync"].pop(str(proc.id), None)
            self._save()
        self._apply_sync(proc)

    def _apply_sync(self, proc, bpm=None):
        div = self.state["sync"].get(str(proc.id))
        bpm = bpm or self.tempo()
        if not div or not bpm:
            return
        tgt = self._sync_target(proc)
        if not tgt:
            return
        z, art = tgt
        beat = 60.0 / bpm * DIVISIONS[div]
        if art == "bpm":
            v = bpm / DIVISIONS[div]
        elif art == "ms":
            v = beat * 1000.0
        else:
            v = beat
        v = max(float(z.value_min), min(float(z.value_max), v))
        if abs(float(z.value) - v) > 0.0005 * max(1.0, abs(v)):
            z.set_value(v)

    def _sync_loop(self):
        while True:
            time.sleep(0.5)
            try:
                if not self.state["sync"]:
                    continue
                for proc in list(self.b.cm.processors.values()):
                    if str(proc.id) in self.state["sync"]:
                        self._apply_sync(proc)
            except Exception as e:
                log.debug(f"Sync: {e}")

    # ------------------------------------------------------------------
    # Freeze
    # ------------------------------------------------------------------

    def freeze_available(self, chain):
        return any(self.fx_kind(p) in ("reverb", "delay") or
                   any(RE_FREEZE.search(_text(z)) for z in p.controllers_dict.values())
                   for p in self.b._fx_procs(chain))

    def is_frozen(self, chain):
        return chain.chain_id in self.frozen

    def set_freeze(self, chain, on=None):
        with self.lock:
            if on is None:
                on = not self.is_frozen(chain)
            if not on:
                for z, old in reversed(self.frozen.pop(chain.chain_id, [])):
                    try:
                        z.set_value(old)
                    except Exception:
                        pass
                return False
            if self.is_frozen(chain):
                return True
            saved = []
            for p in self.b._fx_procs(chain):
                ctrls = list(p.controllers_dict.values())
                real = [z for z in ctrls if RE_FREEZE.search(_text(z))]
                if real:
                    for z in real:
                        saved.append((z, z.value))
                        z.set_value(z.value_max)
                    continue
                kind = self.fx_kind(p)
                if kind == "reverb":
                    for z in ctrls:
                        if RE_DECAY.search(_text(z)) and not RE_NOT_TIME.search(_text(z)):
                            saved.append((z, z.value))
                            z.set_value(z.value_max)
                elif kind == "delay":
                    for z in ctrls:
                        if RE_FEEDBACK.search(_text(z)):
                            saved.append((z, z.value))
                            lo, hi = float(z.value_min), float(z.value_max)
                            z.set_value(lo + (hi - lo) * 0.92)
            self.frozen[chain.chain_id] = saved
            log.info(f"ZynSimple: Freeze an ({len(saved)} Regler)")
            return True

    # ------------------------------------------------------------------
    # Fußschalter
    # ------------------------------------------------------------------

    def _register_midi(self):
        try:
            from zyngine.zynthian_signal_manager import zynsigman
            zynsigman.register(zynsigman.S_MIDI, zynsigman.SS_MIDI_CC, self._midi_cc)
            log.info("ZynSimple: Fußschalter-Empfang aktiv")
        except Exception as e:
            log.warning(f"ZynSimple: MIDI-CC nicht verfügbar ({e})")

    def _midi_cc(self, izmip=None, chan=None, num=None, val=None, **kw):
        try:
            self.b._jobs.put((self._handle_cc, (chan, num, val)))
        except Exception:
            pass

    def start_learn(self, action, chain_id, fx=None, mode="toggle"):
        if action not in ("freeze", "fx", "mute"):
            raise ValueError("Unbekannte Fußschalter-Aktion")
        chain = self.b._chain(chain_id)
        self.learn = {"action": action, "chain": chain.chain_id, "chain_name": self.b._name(chain),
                      "fx": fx, "mode": "hold" if mode == "hold" else "toggle", "ts": time.time()}
        self.last_learn = None

    def cancel_learn(self):
        self.learn = None

    def delete_foot(self, index):
        with self.lock:
            if 0 <= index < len(self.state["foot"]):
                self.state["foot"].pop(index)
                self._save()

    def _resolve_chain(self, m):
        cm = self.b.cm
        c = cm.chains.get(m.get("chain"))
        if c is not None and self.b._name(c) == m.get("chain_name"):
            return c
        for c2 in cm.chains.values():
            if self.b._has_strip(c2) and self.b._name(c2) == m.get("chain_name"):
                return c2
        return c

    def _handle_cc(self, chan, num, val):
        if num is None:
            return
        pressed = (val or 0) >= 64
        if self.learn and pressed:
            if time.time() - self.learn["ts"] > 60:
                self.learn = None
            else:
                m = dict(self.learn)
                m.pop("ts", None)
                m["cc"], m["midi_chan"] = int(num), int(chan) if chan is not None else None
                with self.lock:
                    self.state["foot"] = [f for f in self.state["foot"]
                                          if not (f["cc"] == m["cc"] and f.get("midi_chan") == m["midi_chan"])]
                    self.state["foot"].append(m)
                    self._save()
                self.last_learn = m
                self.learn = None
                self.foot_held[(m["cc"], m["midi_chan"])] = True
                log.info(f"ZynSimple: Fußschalter CC{num} → {m['action']}")
                return
        for m in list(self.state["foot"]):
            if m.get("cc") != num or (m.get("midi_chan") is not None and m.get("midi_chan") != chan):
                continue
            if m.get("ruht"):
                continue                  # ruht (Flatter-Schutz oder „Eingang öffnen“) – bis zum neuen Anlernen
            key = (num, m.get("midi_chan"))
            was = self.foot_held.get(key, False)
            self.foot_held[key] = pressed
            if pressed == was:
                continue
            chain = self._resolve_chain(m)
            if chain is None:
                continue
            if m.get("action") == "mute" and self._flattert(m, key, chain):
                continue
            if m.get("mode") == "hold":
                self._do_foot(m, chain, pressed)
            elif pressed:
                self._do_foot(m, chain, None)

    FLATTER_N, FLATTER_S = 5, 3.0         # so oft in so kurzer Zeit tritt kein Fuß – das ist ein Instrument

    def _flattert(self, m, key, chain):
        """Flatter-Schutz: Schaltet ein angelernter „Stumm“-Fußschalter in 3 s öfter als 5-mal, kommt der CC nicht vom
        Fuß, sondern von einem Instrument (die Neotone-Handpan sendet zu jeder Note Controller). Dann ruht die
        Zuordnung, und die Spur wird wieder laut – nie bleibt ein Kanal so stumm, dass ein Tipp auf M nichts hilft
        (Live-Fehler 2026-12-06: „ich kann den Kanal nicht entmuten“). → True = nicht ausführen."""
        jetzt = time.monotonic()
        zeiten = [t for t in self.__dict__.setdefault("_fuss_zeiten", {}).get(key, []) if jetzt - t < self.FLATTER_S]
        zeiten.append(jetzt)
        self._fuss_zeiten[key] = zeiten
        if len(zeiten) < self.FLATTER_N:
            return False
        with self.lock:
            for f in self.state["foot"]:
                if f.get("cc") == m.get("cc") and f.get("midi_chan") == m.get("midi_chan") and f.get("action") == "mute":
                    f["ruht"] = True
            self._save()
        try:
            self.b.set_toggle(chain, "mute", 0)
        except Exception:
            pass
        self.fuss_meldung = (f"Fußschalter CC{m.get('cc')} schaltete ständig stumm (kommt von einem Instrument) – "
                             "ruht jetzt, Spur wieder laut")
        log.warning("ZynSimple: " + self.fuss_meldung)
        return True

    def mute_fuss_ruhen(self, chain_id):
        """Alle „Stumm“-Fußschalter dieser Spur ruhen lassen (bis zum neuen Anlernen). → Anzahl"""
        n = 0
        with self.lock:
            for f in self.state["foot"]:
                if f.get("action") == "mute" and f.get("chain") == chain_id and not f.get("ruht"):
                    f["ruht"] = True
                    n += 1
            if n:
                self._save()
        return n

    def _do_foot(self, m, chain, state):
        a = m.get("action")
        if a == "freeze":
            self.set_freeze(chain, state)
        elif a == "mute":
            self.b.set_toggle(chain, "mute", None if state is None else (1 if state else 0))
        elif a == "fx":
            procs = self.b._fx_procs(chain)
            i = int(m.get("fx") or 0)
            if 0 <= i < len(procs):
                on = self.b._fx_on(procs[i])
                if state is None or bool(state) != bool(on):
                    self.b._toggle_fx(chain, i)

    def foot_info(self):
        return {"mappings": self.state["foot"],
                "learning": ({k: v for k, v in self.learn.items() if k != "ts"} if self.learn else None),
                "last_learn": self.last_learn}

    # ------------------------------------------------------------------
    # Handpan-Vorlage
    # ------------------------------------------------------------------

    def available_inputs(self):
        try:
            import zynautoconnect
            return max(2, len(zynautoconnect.get_audio_capture_ports()))
        except Exception:
            return 2

    def plan_handpan(self, template="handpan"):
        info = getattr(self.b.cm, "engine_info", None) or {}
        plan = []
        for role, names in TRACK_TEMPLATES.get(template, HANDPAN_CHAIN):
            found = next((n for n in names if n in info), None)
            if found:
                plan.append((role, found))
        return plan

    def create_handpan(self, inputs, title="Handpan", template="handpan", wait=False):
        plan = self.plan_handpan(template)
        if not plan and template == "handpan":
            raise RuntimeError("Keine passenden Effekte auf diesem Zynthian gefunden")
        if not plan and template == "looper":
            raise RuntimeError("Kein Looper (SooperLooper) auf diesem Zynthian gefunden")
        inputs = [int(i) for i in inputs if 1 <= int(i) <= 32] or [1]
        done = {"ev": threading.Event()}
        self.b._jobs.put((self._create_handpan, (plan, inputs, title, done)))
        if wait:
            done["ev"].wait(30)
            if done.get("error"):
                raise RuntimeError(done["error"])
            return done.get("chain")
        return [n[3:] for _, n in plan]

    def _create_handpan(self, plan, inputs, title, done=None):
        import zynautoconnect
        cm, sm = self.b.cm, self.b.sm
        done = done if done is not None else {"ev": threading.Event()}
        self.b.start_abwarten()
        sm.start_busy("zynsimple_handpan", f"{title} wird angelegt")
        try:
            chain_id = cm.add_chain(None, None, False, True, None, fast_refresh=True)
            if chain_id is None:
                raise RuntimeError("Kette konnte nicht angelegt werden")
            procs = {}
            for role, eng in plan:
                p = cm.add_processor(chain_id, eng)
                if p:
                    procs[role] = p
            cm.add_processor(chain_id, "MI")
            try:
                cm.set_chain_title(chain_id, title)
            except Exception:
                cm.chains[chain_id].title = title
            try:
                cm.set_chain_audio_inputs(chain_id, inputs)
            except Exception as e:
                from . import sperre
                log.warning(f"Handpan-Spur: set_chain_audio_inputs ging nicht ({e!r}) – Umbau im Hintergrund")
                sperre.nach_fehler_freigeben(e)
                cm.chains[chain_id].audio_in = inputs
                sperre.im_hintergrund(cm.chains[chain_id].rebuild_audio_graph, was="Handpan-Eingänge umbauen")
            try:
                cm.rebuild_optimisation_cache()
            except Exception:
                pass
            sperre.verbinden(audio=True, midi=True)
            # Sinnvolle Startwerte
            for rolle_ in ("delay", "reverb"):
                if procs.get(rolle_):
                    fx_zaehmen(procs[rolle_])
            hp = procs.get("lowcut")
            if hp:
                for z in hp.controllers_dict.values():
                    if RE_HP_FREQ.search(_text(z)) and float(z.value_min) <= 90 <= float(z.value_max):
                        z.set_value(90)
                        break
            dl = procs.get("delay")
            if dl and self._sync_target(dl):
                self.state["sync"][str(dl.id)] = "1/4."
                self._save()
                self._apply_sync(dl)
            if procs.get("looper"):
                try:
                    from . import helfer
                    helfer.looper_takt(self.b, cm.chains[chain_id], takte=2)   # neu: im Takt, 2 Takte lang
                except Exception as e:
                    log.warning(f"ZynSimple: Looper im Takt: {e}")
            log.info(f"ZynSimple: Spur {chain_id} „{title}“ angelegt ({', '.join(e for _, e in plan) or 'ohne Effekte'})")
            done["chain"] = chain_id
            self.autosave(force=True)
        except Exception as e:
            done["error"] = str(e)
            log.exception(f"ZynSimple: Spur-Vorlage fehlgeschlagen: {e}")
        finally:
            sm.end_busy("zynsimple_handpan")
            done["ev"].set()

    # ------------------------------------------------------------------
    # Automatisches Speichern
    # ------------------------------------------------------------------

    def start_autosave(self, tk_root):
        if not self.autosave_info["enabled"]:
            return
        # Damit der Zynthian den gespeicherten Stand beim Start lädt
        try:
            from zyngui import zynthian_gui_config
            import zynconf
            if not zynthian_gui_config.restore_last_state:
                zynthian_gui_config.restore_last_state = 1
                zynconf.save_config({"ZYNTHIAN_UI_RESTORE_LAST_STATE": "1"})
                log.info("ZynSimple: „Letzten Stand beim Start laden“ eingeschaltet")
        except Exception as e:
            log.warning(f"ZynSimple: Start-Wiederherstellung nicht einstellbar ({e})")
        interval = max(10, int(self.settings.get("autosave_seconds", 20)))
        state = {"last_full": time.monotonic()}

        def loop():
            try:
                now = time.monotonic()
                # Änderung über ZynSimple: 2 Sekunden nach der letzten Bewegung speichern
                if self._dirty and now - self._dirty >= 2 and now - self._boot > 15:
                    self._dirty = None
                    self.autosave(force=True)
                # Alles andere (Änderungen in den Zynthian-Menüs): regelmäßig prüfen
                elif now - state["last_full"] >= interval:
                    state["last_full"] = now
                    self.autosave()
            except Exception as e:
                self.autosave_info["error"] = str(e)
            tk_root.after(1000, loop)

        tk_root.after(1000, loop)
        # Eingangspegel der Soundkarte nach dem Start wiederherstellen
        tk_root.after(8000, self.restore_inputs)

    def autosave(self, force=False, warten=False):
        if not self.autosave_info["enabled"]:
            return
        sm = self.b.sm
        if not force and time.monotonic() - self._boot < 30:
            return
        try:
            if sm.is_busy() and not force:
                return
        except Exception:
            pass
        try:
            if len(self.b.cm.chains) <= 1:
                return   # leerer Zustand (z. B. beim Hoch-/Runterfahren) – nichts überschreiben
        except Exception:
            pass
        try:
            if force and sm.is_busy():
                busy = getattr(sm, "busy", set())
                if any(b in busy for b in ("load snapshot", "ui startup", "remove_chain", "clean all")):
                    return
        except Exception:
            pass
        state = sm.get_state()
        data = json.JSONEncoder().encode(state)
        h = hash(data)
        if h == self._last_hash and not force:
            return
        path = sm.last_state_snapshot_fpath
        # Stand hier (im Tk-Faden) festhalten, schreiben + fsync im Hintergrund – fsync wartete auf einer vollen
        # Karte mehrere Sekunden und hielt dabei das ganze Mischpult an
        from . import hintergrund

        def fertig(ok, fehler):
            if ok:
                self.autosave_info["last"] = time.time()
                self.autosave_info["error"] = None
            else:
                self.autosave_info["error"] = str(fehler)
        hintergrund.schreiben(path, data, fsync=True, fertig=fertig)
        self._last_hash = h
        if warten and not hintergrund.schreiber_warten(3.0):
            log.warning("ZynSimple: Speichern dauert länger als 3 s – läuft im Hintergrund weiter")
        log.debug("ZynSimple: automatisch gespeichert")
