#!/usr/bin/env python3
"""Live-Fehler 06.12.2026 (ZynSimple 11.03–11.07): „Der Ton der Handpan kommt über das Klinkenkabel nicht an“ und
„wenn ich eine Note tippe, blinkt oben rechts ein M, aber ich kann den Kanal nicht entmuten“.

Das „M“ oben rechts ist Zynthians MIDI-Lämpchen (zynthian_gui_base status_midi, Text „m“), kein Mute. Der Audio-Weg
hat vier Stellen, an denen er zu sein kann – alle mit Attrappen nachgestellt:
  1. Soundkarte (V5 ADAC = HiFiBerry DAC+ADC Pro): „ADC Left Input = No Select“ / Capture aus / Pegel 0
     → zyngemeinsam.soundkarte erkennt „zu“, schlägt VINL1[SE] / 50 % vor, setzt per amixer und speichert (alsactl)
  2. Buchse: Eingangsmesser misst roh an system:capture_1/2 → „Audio Handpan: −xx dB“
  3. Spur: keine Spur hört auf den Eingang / Spur stumm / Fader unten → handpan_kanal.reparieren macht sie hörbar
  4. Automatik: ein angelernter „Stumm“-Fußschalter, dessen CC die Handpan zu jeder Note sendet, schaltet die Spur
     ständig stumm → Flatter-Schutz lässt ihn ruhen und macht die Spur laut; ein Tipp auf M wirkt danach wieder
  dazu: Bühnen-Check Punkt „Eingang“ meldet die zugedrehte Soundkarte rot."""
import os
import stat
import sys
import tempfile
import time
import types

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
T = tempfile.mkdtemp(prefix="handpan-audio-")
AMIXER_LOG = os.path.join(T, "amixer.log")
AMIXER_STAND = os.path.join(T, "scontents.txt")

# --- Attrappen für amixer / alsactl / aplay ---
SCONTENTS = """Simple mixer control 'Digital',0
  Capabilities: pvolume pswitch
  Playback channels: Front Left - Front Right
  Limits: Playback 0 - 207
  Front Left: Playback 207 [100%] [0.00dB] [on]
  Front Right: Playback 207 [100%] [0.00dB] [on]
Simple mixer control 'ADC',0
  Capabilities: cvolume
  Capture channels: Front Left - Front Right
  Limits: Capture 0 - 104
  Front Left: Capture 0 [0%] [-12.00dB]
  Front Right: Capture 0 [0%] [-12.00dB]
Simple mixer control 'ADC Left Input',0
  Capabilities: enum
  Items: 'No Select' 'VINL1[SE]' 'VINL2[SE]' 'VINL2[SE] + VINL1[SE]' '{VIN1P, VIN1M}[DIFF]'
  Item0: 'No Select'
Simple mixer control 'ADC Right Input',0
  Capabilities: enum
  Items: 'No Select' 'VINR1[SE]' 'VINR2[SE]' 'VINR2[SE] + VINR1[SE]' '{VIN2P, VIN2M}[DIFF]'
  Item0: 'VINR1[SE]'
Simple mixer control 'ADC Mic Bias',0
  Capabilities: enum
  Items: 'Mic Bias off' 'Mic Bias on'
  Item0: 'Mic Bias off'
Simple mixer control 'Line',0
  Capabilities: cswitch
  Capture channels: Front Left - Front Right
  Front Left: Capture [off]
  Front Right: Capture [off]
"""
with open(AMIXER_STAND, "w") as f:
    f.write(SCONTENTS)


def skript(name, inhalt):
    p = os.path.join(T, name)
    with open(p, "w") as f:
        f.write(inhalt)
    os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
    return p


AMIXER = skript("amixer", f"""#!/bin/sh
echo "$@" >> {AMIXER_LOG}
case "$*" in *scontents*) cat {AMIXER_STAND} ;; esac
exit 0
""")
ALSACTL = skript("alsactl", f"#!/bin/sh\necho alsactl \"$@\" >> {AMIXER_LOG}\n")
APLAY = skript("aplay", "#!/bin/sh\necho 'card 0: vc4hdmi0 [vc4-hdmi-0], device 0: MAI PCM'\n"
                        "echo 'card 1: sndrpihifiberry [snd_rpi_hifiberry_dacplusadcpro], device 0: x'\n")
os.environ.update(ZG_AMIXER=AMIXER, ZG_ALSACTL=ALSACTL, ZG_APLAY=APLAY, ZG_DATEN=os.path.join(T, "zg"),
                  ZS_DT_MARKE=os.path.join(T, "dt.laeuft"), ZS_DT_STOPP=os.path.join(T, "dt.stopp"),
                  ZS_AUFTRITT=os.path.join(T, "auftritt-modus"), ZG_CHECK_LOG=os.path.join(T, "check.log"))
os.makedirs(os.path.join(T, "zg"))
sys.path[:0] = [REPO, os.path.join(HIER, "stub"), os.path.join(REPO, "gemeinsam")]
from zyngemeinsam import soundkarte as sk  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"), flush=True)
    fehler += 0 if ok else 1


def log_lesen():
    try:
        with open(AMIXER_LOG) as f:
            return f.read()
    except OSError:
        return ""


# ---------------- 1. Soundkarte ----------------
pruef("Karte: HDMI übersprungen, Hifiberry = Karte 1", sk.karte() == ("1", "snd_rpi_hifiberry_dacplusadcpro"), sk.karte())
st = sk.eingang_stand()
namen = {(e["name"], e["art"]): e for e in st}
pruef("Eingangsregler gefunden (ADC, Eingangswahl L/R, Line-Schalter), Ausgang und Mic Bias nicht",
      set(namen) == {("ADC", "pegel"), ("ADC Left Input", "quelle"), ("ADC Right Input", "quelle"), ("Line", "schalter")},
      sorted(namen))
pruef("„No Select“ = zu", namen[("ADC Left Input", "quelle")]["zu"] and not namen[("ADC Right Input", "quelle")]["zu"])
pruef("ADC 0 % = zu", namen[("ADC", "pegel")]["zu"] and namen[("ADC", "pegel")]["prozent"] == 0)
pruef("Line-Capture aus = zu", namen[("Line", "schalter")]["zu"])
p = sk.pruefen(st)
pruef("Prüfung: zu, Satz nennt die Eingangswahl", p["zu"] and "No Select" in p["satz"], p)
pruef("Vorschlag Eingangswahl links = VINL1[SE] (Klinke, unsymmetrisch)", sk.vorschlag(namen[("ADC Left Input", "quelle")]) == "VINL1[SE]")
pruef("Vorschlag Pegel = 50 %", sk.vorschlag(namen[("ADC", "pegel")]) == 50)
pruef("offene Einträge: kein Vorschlag (nie ungefragt lauter)", sk.vorschlag(namen[("ADC Right Input", "quelle")]) is None)
pruef("antippen = nächste Auswahl", sk.naechste_quelle(namen[("ADC Left Input", "quelle")]) == "VINL1[SE]")
z = sk.zeilen(st)
pruef("flache Zeilen „Soundkarte Eingang: …“", all(x["text"].startswith("Soundkarte Eingang: ") for x in z) and len(z) == 4)
open(AMIXER_LOG, "w").close()
g = sk.oeffnen(st)
lg = log_lesen()
pruef("öffnen: Eingangswahl auf VINL1[SE] gesetzt", "-c 1 sset ADC Left Input VINL1[SE]" in lg, lg)
pruef("öffnen: ADC auf 50 % (capture)", "-c 1 sset ADC capture 50%" in lg, lg)
pruef("öffnen: Line-Capture an", "-c 1 sset Line cap" in lg, lg)
pruef("öffnen: rechte Eingangswahl unverändert", "ADC Right Input" not in lg, lg)
pruef("öffnen: einmal alsactl store (übersteht Neustart)", lg.count("alsactl store") == 1, lg)
pruef("öffnen meldet die Änderungen", len(g) == 3, g)
pruef("Karte ohne Eingangsregler: nicht zu", not sk.pruefen([])["zu"])
open(AMIXER_LOG, "w").close()
sk.setzen("ADC", "pegel", 55)
pruef("Pegel setzen + speichern", "sset ADC capture 55%" in log_lesen() and "alsactl store" in log_lesen())

# ---------------- 2. Eingangsmesser (Attrappe JACK) ----------------
from zynsimple import eingang_messer as em  # noqa: E402


class _Port:
    def __init__(self, name):
        self.name = name
        self.buf = b"\0" * 512

    def get_buffer(self):
        return self.buf


class _Ports(list):
    def register(self, n):
        p = _Port("zynsimple_eingang:" + n)
        self.append(p)
        return p


class _Client:
    letzter = None

    def __init__(self, name, no_start_server=True):
        self.inports = _Ports()
        self.verb = []
        self.cb = None
        _Client.letzter = self

    def set_process_callback(self, fn):
        self.cb = fn
        return fn

    def activate(self):
        pass

    def deactivate(self):
        pass

    def close(self):
        pass

    def get_ports(self, **kw):
        return [_Port("system:capture_1"), _Port("system:capture_2")]

    def connect(self, a, b):
        self.verb.append((a.name, b.name))


jack_attrappe = types.SimpleNamespace(Client=_Client)
m = em.EingangMesser(jack_modul=jack_attrappe)
pruef("vor dem Start: „misst …“", em.text(m.pegel(), m.fehler) == "Audio Handpan: misst …")
m.anstossen()
for _ in range(50):
    if m.laeuft():
        break
    time.sleep(0.02)
c = _Client.letzter
pruef("Messer verbindet system:capture_1/2", [v[0] for v in c.verb] == ["system:capture_1", "system:capture_2"], c.verb)
import array  # noqa: E402
c.inports[0].buf = array.array("f", [0.0] * 100 + [0.1] + [0.0] * 27).tobytes()     # −20 dB an Eingang 1
c.cb(128)
w = m.pegel()
pruef("Pegel Eingang 1 ≈ −20 dB, Eingang 2 still", abs(w[0] + 20) < 0.5 and w[1] <= em.STILL_DB, w)
t = em.text(w)
pruef("Anzeige „Audio Handpan: −20 dB“", t.startswith("Audio Handpan: −20 dB"), t)
pruef("Stufe grün", em.stufe(w) == "gruen")
pruef("still → gelb + Satz", em.stufe([-120.0, -120.0]) == "gelb" and "still" in em.text([-120.0, -120.0]))
pruef("übersteuert → rot", em.stufe([-0.2]) == "rot")
m.stop()
pruef("Stopp", not m.laeuft())

# ---------------- 3. Spur der Handpan ----------------
from zynsimple import handpan_kanal as hk  # noqa: E402


class _Z:
    def __init__(self, v, vmin=0):
        self.value, self.value_min = v, vmin


class _Chain:
    def __init__(self, cid, title, audio_in, mute=1, level=0.8):
        self.chain_id, self.title, self.audio_in = cid, title, audio_in
        self.z = {"mute": _Z(mute), "level": _Z(level)}


class _Extras:
    def __init__(self, b):
        self.b = b
        self.angelegt = []
        self.geruht = []

    def available_inputs(self):
        return 2

    def create_handpan(self, inputs, title="Handpan", template="handpan", wait=False):
        cid = 10 + len(self.angelegt)
        self.angelegt.append((inputs, title))
        self.b.chains.append(_Chain(cid, title, list(inputs), mute=0))
        return cid

    def mute_fuss_ruhen(self, cid):
        self.geruht.append(cid)
        return 1


class _Tracks:
    def __init__(self, b):
        self.b = b

    def set_inputs(self, cid, ins):
        self.b._chain(cid).audio_in = list(ins)
        return ins


class _Bridge:
    def __init__(self, chains):
        self.chains = [_Chain(0, "Summe", [])] + chains
        self.extras = _Extras(self)
        self.tracks = _Tracks(self)

    def _chains(self):
        return list(self.chains)

    def _kind(self, c):
        return "main" if c.chain_id == 0 else "audio"

    def _name(self, c):
        return c.title

    def _ctrl(self, c, sym):
        return c.z.get(sym)

    def _chain(self, cid):
        return next(c for c in self.chains if c.chain_id == cid)

    def set_toggle(self, c, sym, value=None):
        z = c.z[sym]
        z.value = (0 if z.value else 1) if value is None else (1 if value else 0)

    def set_level(self, c, v):
        c.z["level"].value = v


b = _Bridge([_Chain(3, "Klangteppich", [1]), _Chain(5, "Handpan", [1, 2], mute=1)])
sp = hk.kanaele(b)
pruef("Spur „Handpan“ erkannt, Klangteppich nicht", [s["name"] for s in sp] == ["Handpan"], sp)
d = hk.diagnose(sp, [-20.0, -120.0], None)
pruef("Diagnose: Spur stumm → rot", d[0] == "rot" and "stumm" in d[1], d)
d = hk.diagnose(sp, None, {"zu": True, "satz": "Soundkarten-Eingang ist zu: ADC Left Input = No Select"})
pruef("Diagnose: Soundkarte zu hat Vorrang", d[0] == "rot" and "Soundkarte" in d[1], d)
satz = hk.reparieren(b, [-20.0, -120.0], None)
pruef("reparieren: Spur wieder laut", b._chain(5).z["mute"].value == 0, satz)
pruef("reparieren: Stumm-Fußschalter dieser Spur ruhen", b.extras.geruht == [5], b.extras.geruht)
pruef("Diagnose danach grün", hk.diagnose(hk.kanaele(b), [-20.0, -120.0])[0] == "gruen")
# Tipp auf M wirkt immer (keine Automatik dazwischen)
b.set_toggle(b._chain(5), "mute")
b.set_toggle(b._chain(5), "mute")
pruef("Tipp auf M: stumm und wieder laut", b._chain(5).z["mute"].value == 0)
# Fader ganz unten + falscher Eingang
b._chain(5).z["level"].value = 0.0
b._chain(5).audio_in = [2]
pruef("Diagnose: Fader unten", "Fader" in hk.diagnose(hk.kanaele(b), [-20.0, -120.0])[1])
hk.reparieren(b, [-20.0, -120.0], None)
pruef("reparieren: Fader hoch", b._chain(5).z["level"].value >= 0.5)
pruef("reparieren: Spur hört auf Eingang 1 (dort ist Ton) – nicht mehr auf den leeren", b._chain(5).audio_in == [1], b._chain(5).audio_in)
# leerer Eingang hört mit → gelb, reparieren hängt ihn ab (dauerndes Rauschen, 06.12.)
b._chain(5).audio_in = [1, 2]
d = hk.diagnose(hk.kanaele(b), [-20.0, -62.0])
pruef("Diagnose: Eingang 2 ohne Instrument hört mit → gelb (rauscht)", d[0] == "gelb" and "rauscht" in d[1], d)
hk.reparieren(b, [-20.0, -62.0], None)
pruef("reparieren: nur noch Eingang 1", b._chain(5).audio_in == [1], b._chain(5).audio_in)
hk.reparieren(b, [-120.0, -120.0], None)
pruef("reparieren ohne Spiel ändert die Eingänge nicht", b._chain(5).audio_in == [1], b._chain(5).audio_in)
# keine Spur
b2 = _Bridge([_Chain(3, "Klangteppich", [1])])
pruef("Diagnose: keine Spur → rot", hk.diagnose(hk.kanaele(b2), None)[0] == "rot")
hk.reparieren(b2, None, None)
pruef("reparieren: Spur „Handpan“ Eingang 1+2 angelegt", b2.extras.angelegt == [([1, 2], "Handpan")], b2.extras.angelegt)
# Soundkarte über reparieren
with open(AMIXER_STAND, "w") as f:
    f.write(SCONTENTS)
open(AMIXER_LOG, "w").close()
satz = hk.reparieren(_Bridge([_Chain(5, "Handpan", [1, 2], mute=0)]), None, sk)
pruef("reparieren öffnet auch die Soundkarte", "ADC Left Input VINL1[SE]" in log_lesen() and "Soundkarte" in satz, satz)

# ---------------- 4. Flatter-Schutz für Stumm-Fußschalter ----------------
from zynsimple import extras as ex  # noqa: E402
x = ex.Extras.__new__(ex.Extras)
import threading  # noqa: E402
x.lock = threading.RLock()
x.state = {"sync": {}, "foot": [{"action": "mute", "chain": 5, "chain_name": "Handpan", "fx": None, "mode": "hold",
                                 "cc": 74, "midi_chan": None}]}
x.learn = None
x.last_learn = None
x.foot_held = {}
x._save = lambda: None
bf = _Bridge([_Chain(5, "Handpan", [1, 2], mute=0)])
x.b = bf
x._resolve_chain = lambda mm: bf._chain(5)
# Die Neotone sendet zu jeder Note CC74 hoch/runter (hold-Modus → stumm/laut im Takt der Noten = „M blinkt“)
for n in range(12):
    x._handle_cc(0, 74, 100)
    x._handle_cc(0, 74, 0)
pruef("Flatter-Schutz: Zuordnung ruht", x.state["foot"][0].get("ruht") is True, x.state["foot"])
pruef("Flatter-Schutz: Spur laut", bf._chain(5).z["mute"].value == 0)
pruef("Flatter-Schutz: Meldung für die Oberfläche", "ruht" in (getattr(x, "fuss_meldung", "") or ""))
x._handle_cc(0, 74, 100)
pruef("ruhende Zuordnung schaltet nicht mehr", bf._chain(5).z["mute"].value == 0)
# ein echter Fuß (selten) wirkt weiter
x.state["foot"] = [{"action": "mute", "chain": 5, "chain_name": "Handpan", "fx": None, "mode": "toggle", "cc": 80,
                    "midi_chan": None}]
x._handle_cc(0, 80, 127)
x._handle_cc(0, 80, 0)
pruef("echter Fußschalter: einmal treten = stumm", bf._chain(5).z["mute"].value == 1)
x._handle_cc(0, 80, 127)
x._handle_cc(0, 80, 0)
pruef("echter Fußschalter: nochmal = laut", bf._chain(5).z["mute"].value == 0)
pruef("mute_fuss_ruhen", x.mute_fuss_ruhen(5) == 1 and x.state["foot"][0]["ruht"])

# ---------------- 5. Bühnen-Check: Punkt „Eingang“ ----------------
with open(AMIXER_STAND, "w") as f:
    f.write(SCONTENTS)
from zyngemeinsam import buehne  # noqa: E402
c = buehne.BuehnenCheck("Test", eingang_pegel=lambda: -20.0, warten_s=0.2, clock_s=0.1, auftritt_am_ende=False,
                        eingang_weg=lambda: ("rot", "Spur „Handpan“ ist stumm (M)", "M antippen"))
c.starten()
for _ in range(200):
    if not c.laeuft:
        break
    time.sleep(0.05)
e = next(p for p in c.punkte() if p["id"] == "eingang")
pruef("Bühnen-Check: Soundkarte zu → Eingang rot", e["stufe"] == "rot" and "Soundkarten-Eingang ist zu" in e["satz"], e)
pruef("Bühnen-Check: Titel „Audio Handpan: −20 dB“", e["titel"] == "Audio Handpan: −20 dB", e["titel"])
with open(AMIXER_STAND, "w") as f:
    f.write(SCONTENTS.replace("Item0: 'No Select'", "Item0: 'VINL1[SE]'").replace("[0%]", "[50%]")
            .replace("Capture [off]", "Capture [on]"))
c.starten()
for _ in range(200):
    if not c.laeuft:
        break
    time.sleep(0.05)
e = next(p for p in c.punkte() if p["id"] == "eingang")
pruef("Bühnen-Check: Soundkarte offen, Spur stumm → rot mit Satz der App", e["stufe"] == "rot" and "stumm" in e["satz"], e)

# ---------------- Empfindlichkeit je Eingang (schwaches Mikrofon) ----------------
ST50 = SCONTENTS.replace("Front Left: Capture 0 [0%] [-12.00dB]", "Front Left: Capture 52 [50%] [14.00dB]") \
                .replace("Front Right: Capture 0 [0%] [-12.00dB]", "Front Right: Capture 52 [50%] [14.00dB]")
st50 = sk.eingang_stand(ST50)
pruef("Empfindlichkeit: 50 % = Line / Instrument", sk.empfindlichkeit(1, st50)["stufe"] == "line", sk.empfindlichkeit(1, st50))
open(AMIXER_LOG, "w").close()
g = sk.empfindlichkeit_setzen("mikro_schwach", 2, st50)
pruef("Mikrofon schwach an Eingang 2: nur der rechte Kanal auf 100 %, links bleibt (Handpan übersteuert nicht)",
      "sset ADC capture 50%,100%" in log_lesen() and "alsactl store" in log_lesen() and g, log_lesen())
open(AMIXER_LOG, "w").close()
pruef("eine Stufe hinauf (Auto-Gain): Line → Mikrofon an Eingang 1", sk.empfindlicher(1, st50) == "mikro"
      and "sset ADC capture 75%,50%" in log_lesen(), log_lesen())
ST100 = ST50.replace("Capture 52 [50%] [14.00dB]", "Capture 104 [100%] [40.00dB]")
pruef("ganz oben: nichts mehr zu holen", sk.empfindlicher(1, sk.eingang_stand(ST100)) is None)
pruef("Karte ohne Eingangspegel: None, kein Fehler", sk.empfindlichkeit(1, []) is None and sk.empfindlichkeit_setzen("mikro", 1, []) == [])

print(f"\n{'ALLES OK' if not fehler else f'{fehler} FEHLER'}")
sys.exit(1 if fehler else 0)
