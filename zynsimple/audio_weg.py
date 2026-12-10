# -*- coding: utf-8 -*-
"""
ZynSimple – der echte Audio-Weg einer Eingangs-Spur, Kabel für Kabel in JACK nachgesehen:

    Buchse (system:capture_N) → Eingang der Spur (zynmixer_chan:input_KKa/b bzw. erster Effekt) → … → Summe

handpan_kanal prüft Soundkarte, Pegel, Mute und Fader. Am 06.12. kam der Ton an der Buchse an, die Spur hörte auf
den richtigen Eingang – und trotzdem war nichts zu hören. Was dazwischen fehlt, sieht man nur in den JACK-Verbindungen.
Darum:
  • pruefen(b, jc, kette) → Liste von Befunden (fehlende Verbindung, Solo auf einer anderen Spur …)
  • reparieren(b, jc, kette) verbindet Fehlendes direkt (Zynthians Autoconnect entfernt nur Verbindungen, die es selbst
    gesetzt hat – die von hier bleiben) und schaltet ein fremdes Solo aus.
  • protokoll(...) schreibt alles nach audio-weg.log (die Diagnose „alles“ nimmt es mit).
Nie im Tk-Faden aufrufen (JACK kann warten).
"""
import logging
import os
import re
import time

from . import jack_sicher

log = logging.getLogger("zynsimple")

LOG_NAME = "audio-weg.log"
LOG_MAX = 120_000


def _ports(jc, muster, **kw):
    try:
        return jack_sicher.namen(jc, muster, is_audio=True, **kw)
    except Exception:
        return []


def _verb(jc, port):
    try:
        return jack_sicher.verbindungen(jc, port)
    except Exception:
        return []


def capture_ports(jc):
    """Wie Zynthians get_audio_capture_ports(): physische system-Ausgänge (= Buchsen), dann zynain."""
    try:
        ps = jack_sicher.namen(jc, "system", is_output=True, is_audio=True, is_physical=True)
        if not ps:
            raise LookupError("keine physischen Eingänge gemeldet")
    except Exception:
        ps = _ports(jc, "^system:capture_", is_output=True)
    return ps + _ports(jc, "^zynain", is_output=True)


def eingang_ports(jc, chain):
    """Die Eingangs-Ports der Spur: erster Audio-Effekt bzw. ihr Mischer-Kanal (ohne Sidechain)."""
    try:
        slots = getattr(chain, "audio_slots", None) or []
        if not slots or not slots[0]:
            return []
        proc = slots[0][0]
        j = proc.get_jackname()
        if j.startswith("zynmixer"):
            muster = "^" + re.escape(f"{j}:input_{int(proc.mixer_chan):02d}")
        else:
            muster = "^" + re.escape(j) + ":"
        try:
            import zynautoconnect as za
            seiten = set(getattr(za, "sidechain_ports", None) or [])
        except Exception:
            seiten = set()
        return [p for p in _ports(jc, muster, is_input=True) if p not in seiten][:2]
    except Exception as e:
        log.debug(f"Audio-Weg Eingang: {e}")
        return []


def soll_quellen(jc, chain):
    """Welche Buchsen-Ports laut Spur-Einstellung (audio_in) in die Spur gehören."""
    cap = capture_ports(jc)
    ins = [i for i in (getattr(chain, "audio_in", None) or []) if isinstance(i, int)]
    return [cap[i - 1] for i in ins if 1 <= i <= len(cap)]


def pruefen(b, jc, chain):
    """→ (befunde, fehlend) · befunde = Sätze; fehlend = [(quelle, ziel)] Verbindungen, die da sein müssten."""
    befunde, fehlend = [], []
    ziele = eingang_ports(jc, chain)
    quellen = soll_quellen(jc, chain)
    if not ziele:
        befunde.append("Spur hat keinen Eingangs-Port in JACK")
    if not quellen:
        befunde.append("Spur hört auf keine vorhandene Buchse")
    if ziele and quellen:
        # Zynthian: Mono-Quelle auf beide Seiten, Stereo 1:1
        n = min(2, max(len(quellen), len(ziele)))
        for i in range(n):
            q = quellen[min(i, len(quellen) - 1)]
            z = ziele[min(i, len(ziele) - 1)]
            if q not in _verb(jc, z):
                fehlend.append((q, z))
        if fehlend:
            befunde.append("nicht verbunden: " + ", ".join(f"{q} → {z}" for q, z in fehlend))
    # Solo einer anderen Spur macht alle anderen stumm
    try:
        for c in list(b._chains()):
            if c is chain or getattr(c, "chain_id", 0) == 0:
                continue
            s = b._ctrl(c, "solo")
            if s is not None and getattr(s, "value", 0):
                befunde.append(f"Solo an bei „{b._name(c)}“ – alle anderen Spuren sind still")
    except Exception:
        pass
    return befunde, fehlend


def reparieren(b, jc, chain):
    """Fehlende Verbindungen setzen, fremdes Solo aus. → Liste, was getan wurde."""
    getan = []
    befunde, fehlend = pruefen(b, jc, chain)
    for q, z in fehlend:
        try:
            jc.connect(q, z)
            getan.append(f"{q} → {z} verbunden")
        except Exception as e:
            getan.append(f"{q} → {z} ging nicht ({e})")
    try:
        for c in list(b._chains()):
            if c is chain or getattr(c, "chain_id", 0) == 0:
                continue
            s = b._ctrl(c, "solo")
            if s is not None and getattr(s, "value", 0):
                b.set_toggle(c, "solo", 0)
                getan.append(f"Solo bei „{b._name(c)}“ aus")
    except Exception as e:
        log.debug(f"Audio-Weg Solo: {e}")
    return getan


def bild(b, jc):
    """Text: alle Spuren mit Eingängen/Ausgang, Mute/Solo/Fader und die JACK-Verbindungen der Buchsen und Spur-Eingänge."""
    z = []
    try:
        for c in list(b._chains()):
            def wert(sym):
                k = b._ctrl(c, sym)
                return getattr(k, "value", None) if k is not None else None
            try:
                slots = [[p.get_jackname() for p in s] for s in (getattr(c, "audio_slots", None) or [])]
            except Exception:
                slots = "?"
            z.append(f"  Spur {getattr(c, 'chain_id', '?')} „{b._name(c)}“ ({b._kind(c)}) audio_in={getattr(c, 'audio_in', None)}"
                     f" audio_out={getattr(c, 'audio_out', None)} mute={wert('mute')} solo={wert('solo')}"
                     f" level={wert('level')} slots={slots}")
            for p in eingang_ports(jc, c):
                z.append(f"      {p} ← {_verb(jc, p) or '–'}")
    except Exception as e:
        z.append(f"  Spuren: {e}")
    for p in capture_ports(jc):
        z.append(f"  Buchse {p} → {_verb(jc, p) or '–'}")
    return "\n".join(z)


def protokoll(ordner, titel, text):
    pfad = os.path.join(ordner, LOG_NAME)
    try:
        if os.path.getsize(pfad) > LOG_MAX:
            with open(pfad, "rb") as f:
                rest = f.read()[-LOG_MAX // 2:]
            with open(pfad, "wb") as f:
                f.write(rest)
    except OSError:
        pass
    try:
        with open(pfad, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {titel}\n{text.rstrip()}\n\n")
    except OSError as e:
        log.debug(f"{LOG_NAME}: {e}")


def jack_client(b):
    g = getattr(b, "geraete", None)
    jc = getattr(g, "jc", None) if g is not None else None
    if jc is not None:
        return jc
    import zynautoconnect as za
    jc = getattr(za, "jclient", None)
    if jc is None:
        raise RuntimeError("kein JACK-Client")
    return jc
