# -*- coding: utf-8 -*-
"""
ZynSimple – der Audio-Weg der Handpan: Buchse → Soundkarte → Kanal im Mischpult → Summe.

Die Neotone gibt ihren Ton als Audio über ein Klinkenkabel in den Eingang des Zynthian. Kommt nichts an, kann es an
vier Stellen hängen – hier wird jede geprüft und ein Satz „Was tun“ daraus gemacht:
  1. Soundkarte: Eingangswahl „No Select“, Capture-Schalter aus, Pegel 0   (zyngemeinsam.soundkarte)
  2. Buchse: kommt roh am Eingang etwas an?                                (eingang_messer)
  3. Kanal: gibt es eine Spur, die auf diesen Eingang hört?                (Spur mit audio_in)
  4. Kanal stumm oder Fader ganz unten?
reparieren() macht auf EINEN Tipp alles hörbar, was sicher ist: Kanal laut (Mute aus), Fader hoch, wenn er ganz unten
steht, fehlende Spur „Handpan“ (Eingang 1+2) anlegen, Soundkarten-Eingang öffnen. Nie im Tk-Faden aufrufen.
"""
import logging

log = logging.getLogger("zynsimple")

SIGNAL_DB = -45.0                      # Spitze darüber: hier kommt ein Instrument an (Rauschen eines leeren Eingangs liegt drunter)
KLANGTEPPICH = "Klangteppich"          # eigene Spur des Klangteppichs (hört absichtlich auf keinen Eingang)


def kanaele(b):
    """→ Liste der Audio-Spuren mit Eingang: [{"id", "name", "inputs", "mute", "level"}] – nie blockierend."""
    erg = []
    try:
        for c in list(b._chains()):
            if getattr(c, "chain_id", 0) == 0:
                continue
            ins = [i for i in (getattr(c, "audio_in", None) or []) if isinstance(i, int)]
            if not ins or b._kind(c) not in ("audio", "other"):
                continue
            name = b._name(c)
            if name == KLANGTEPPICH:
                continue
            m = b._ctrl(c, "mute")
            lv = b._ctrl(c, "level")
            erg.append({"id": c.chain_id, "name": name, "inputs": ins,
                        "mute": bool(getattr(m, "value", 0)) if m is not None else False,
                        "level": float(getattr(lv, "value", 1.0)) if lv is not None else None})
    except Exception as e:
        log.debug(f"Handpan-Kanal: {e}")
    erg.sort(key=lambda k: (0 if "handpan" in k["name"].lower() else 1, k["id"]))
    return erg


def diagnose(spuren, roh=None, sk=None):
    """→ (stufe, satz, was_tun). spuren = kanaele(b); roh = [dB je Eingang] oder None; sk = soundkarte.pruefen()."""
    from .eingang_messer import STILL_DB
    if sk and sk.get("zu"):
        return "rot", sk.get("satz", "Soundkarten-Eingang ist zu"), "„Eingang öffnen“ antippen (Soundkarte)"
    if not spuren:
        return ("rot", "keine Spur hört auf den Eingang",
                "„Eingang öffnen“ antippen – legt die Spur „Handpan“ (Eingang 1+2) an")
    hp = spuren[0]
    if hp["mute"]:
        return "rot", f"Spur „{hp['name']}“ ist stumm (M)", "„Eingang öffnen“ antippen oder M an der Spur antippen"
    if hp["level"] is not None and hp["level"] < 0.05:
        return "rot", f"Fader von „{hp['name']}“ ganz unten", "„Eingang öffnen“ antippen oder Fader hochziehen"
    if roh is not None:
        an = [k + 1 for k, w in enumerate(roh) if w > STILL_DB]
        if not an:
            return ("gelb", "an der Buchse kommt nichts an",
                    "Klinkenkabel in Eingang 1 · Lautstärke/Ausgang an der Neotone · sonst Soundkarte-Zeilen prüfen")
        if not set(an) & set(hp["inputs"]):
            return ("rot", f"Ton kommt an Eingang {'+'.join(map(str, an))}, die Spur hört auf {'+'.join(map(str, hp['inputs']))}",
                    "„Eingang öffnen“ antippen – stellt die Spur auf den Eingang mit Ton")
        ton = [k + 1 for k, w in enumerate(roh) if w > SIGNAL_DB]
        leer = [i for i in hp["inputs"] if i not in ton and i <= len(roh)]
        if ton and leer:                    # ein Eingang ohne Instrument hört mit: er bringt nur Rauschen
            return ("gelb", f"Eingang {'+'.join(map(str, leer))} hört mit, ohne Instrument – rauscht nur",
                    "„Eingang öffnen“ antippen (während du spielst) – die Spur hört dann nur auf Eingang "
                    + "+".join(map(str, ton)))
    return "gruen", f"Spur „{hp['name']}“ hört auf Eingang {'+'.join(map(str, hp['inputs']))}", ""


def reparieren(b, roh=None, soundkarte=None):
    """Ein Tipp: alles hörbar machen, was sicher geht. → Satz, was getan wurde. (Hintergrund-Faden!)"""
    from .eingang_messer import STILL_DB
    getan = []
    if soundkarte is not None:
        try:
            g = soundkarte.oeffnen()
            if g:
                getan.append("Soundkarte: " + ", ".join(g))
        except Exception as e:
            log.warning(f"Handpan-Kanal: Soundkarte öffnen: {e}")
    spuren = kanaele(b)
    if not spuren:
        try:
            n = b.extras.available_inputs() if getattr(b, "extras", None) else 2
            cid = b.extras.create_handpan([1, 2] if n >= 2 else [1], "Handpan", wait=True)
            getan.append("Spur „Handpan“ angelegt (Eingang 1+2)")
            log.info(f"Handpan-Kanal: Spur {cid} angelegt")
        except Exception as e:
            return f"Spur „Handpan“ ließ sich nicht anlegen: {e}"
        spuren = kanaele(b)
        if not spuren:
            return "; ".join(getan) or "keine Spur gefunden"
    hp = spuren[0]
    chain = b._chain(hp["id"])
    if hp["mute"]:
        b.set_toggle(chain, "mute", 0)
        getan.append(f"„{hp['name']}“ laut (Mute aus)")
    if hp["level"] is not None and hp["level"] < 0.05:
        b.set_level(chain, 0.8)
        getan.append(f"Fader „{hp['name']}“ hoch")
    if roh is not None and getattr(b, "tracks", None) is not None:
        an = [k + 1 for k, w in enumerate(roh) if w > STILL_DB]
        ton = [k + 1 for k, w in enumerate(roh) if w > SIGNAL_DB]
        if ton and sorted(ton) != sorted(hp["inputs"]):
            # Während gespielt wird: nur die Eingänge, an denen wirklich ein Instrument ankommt. Ein leerer Eingang
            # bringt nur Rauschen (06.12.: dauerndes Rauschen, Spur hörte auf 1+2, Kabel nur in 1).
            try:
                b.tracks.set_inputs(hp["id"], sorted(ton))
                getan.append(f"„{hp['name']}“ hört jetzt nur auf Eingang {'+'.join(map(str, ton))} (der Rest rauschte nur)")
            except Exception as e:
                getan.append(f"Eingang umstellen ging nicht: {e}")
        elif an and not set(an) & set(hp["inputs"]):
            try:
                b.tracks.set_inputs(hp["id"], sorted(set(hp["inputs"]) | set(an)))
                getan.append(f"„{hp['name']}“ hört jetzt auch auf Eingang {'+'.join(map(str, an))}")
            except Exception as e:
                getan.append(f"Eingang umstellen ging nicht: {e}")
    # Der echte Weg in JACK: Buchse → Spur-Eingang verbunden? Solo auf einer anderen Spur? (audio_weg) – mit Protokoll
    try:
        from . import audio_weg
        from .extras import HOME_DIR
        jc = audio_weg.jack_client(b)
        vorher = audio_weg.bild(b, jc)
        neu_chain = b._chain(hp["id"])
        befunde, _ = audio_weg.pruefen(b, jc, neu_chain)
        weg = audio_weg.reparieren(b, jc, neu_chain)
        getan += weg
        audio_weg.protokoll(HOME_DIR, f"Eingang öffnen · Spur „{hp['name']}“ · Pegel {roh} · Befunde: "
                                      f"{'; '.join(befunde) or 'keine'} · getan: {'; '.join(getan) or 'nichts'}",
                            vorher + ("\n  --- danach ---\n" + audio_weg.bild(b, jc) if weg else ""))
    except Exception as e:
        log.warning(f"Handpan-Kanal: Audio-Weg prüfen: {e}")
    # Fußschalter, die diese Spur stumm schalten, ruhen lassen, bis sie neu angelernt werden
    try:
        n = b.extras.mute_fuss_ruhen(hp["id"]) if getattr(b, "extras", None) else 0
        if n:
            getan.append(f"{n} Fußschalter für Stumm ruht")
    except Exception:
        pass
    log.info("Handpan-Kanal repariert: " + ("; ".join(getan) or "nichts nötig"))
    return "; ".join(getan) or "Alles war schon offen – kommt nichts an: Kabel/Neotone-Lautstärke prüfen"
