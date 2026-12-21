# -*- coding: utf-8 -*-
"""
zyngemeinsam – die gemeinsame Bibliothek aller eigenen Zynthian-Apps (ZynSimple/DJ-Pult, Tekk-Maschine, Bard Hero,
Barden Beats und jede künftige App).

Ein Fix hier wirkt sofort überall. Installiert wird das Paket von ZynSimples install.sh nach
/usr/local/lib/zyngemeinsam (eine .pth-Datei in den site-packages von System-Python UND Zynthian-venv) – jede App
kann also einfach `import zyngemeinsam` schreiben.

Module (alle nur Standardbibliothek, nichts davon blockiert eine Oberfläche):
  einstellungen  JSON atomar lesen/schreiben, Standardwerte, Migration
  kanaele        gemeinsame MIDI-Kanal-Einstellungen (Eingang je Quelle, Thru rein/raus) + fertige Menüzeilen
  midi           MIDI-Verteiler (ein Dienst besitzt alle Eingänge, Apps melden sich an) + Zerleger, Thru, DIN-Buchse
  bluetooth      Musik zusätzlich über Bluetooth (Stand, Suchen, Verbinden, Spiegeln)
  netzton        Musik übers WLAN an WiiM & andere LinkPlay-Lautsprecher (finden, abspielen, Strom-Server)
  tasten         Tasten-/Regler-/LED-Helfer (libzyncore), Farbtabelle „Glut“, feste LED-Farben, LED-Sender
  update         Updater-Kern (VERSION, Kanäle stabil/main, ZIP .teil, Prüfung, install.sh losgelöst, Fortsetzen, Aufräumen)
  buehne         Bühnen-Check: BuehnenCheck (ganze Kette als Prüfpunkte) + Einzelmessungen (MIDI kam? Clock, CPU …)
  -- seit API 2 --
  midiweg        EIN MIDI-Weg für alle Programme (midi-weg.json): Geräte, Ziele, Thru/spielt mit/Takt, Takt-Quelle,
                 Kanal-Selbsterkennung, Menüzeilen, Bild-Daten, Lämpchen
  zustand        Daten für die „Was spielt gerade“-Leiste (Felder mit Text, Farbe, Wichtigkeit); Apps melden(feld, wert)
  auftritt       Auftritts-Modus (EIN Begriff), Update-Sperre, Dauertest-Vertrag, „spielt gerade“
  netz           WLAN/LAN-Verwalter (nmcli, Hintergrund-Faden) – vorher dj/wlan.py in ZynSimple; netz_lan: Kabel
  soundkarte     Audio-EINGANG der Soundkarte (ALSA): Eingangswahl, Capture-Schalter, Pegel – Prüfung „zu“, öffnen
  netz_ap        eigenes WLAN des Zynthian (Zugangspunkt, feste Adresse 10.42.0.1), Wache im Dienst der Zentrale
  probe          „Probe mitschreiben“: was gespielt und weitergeleitet wird, Urteil je Kettenglied (ohne Internet)
  zg_laden       installierte Bibliothek oder Ersatzkopie der App laden – immer die neuere (laden())

Regel für Apps (Rückfall): siehe zg_laden.py (Ersatzkopie, immer die neuere) oder kurz:
    try:
        import zyngemeinsam
        if not zyngemeinsam.passt(2): raise ImportError
    except ImportError:
        zyngemeinsam = None          # → eigene, bisherige Logik
"""
import os

API_VERSION = 2          # 2: midiweg, zustand, auftritt, netz, BuehnenCheck, Grund-Karte, Teil-/Git-Update – alles aus 1 bleibt
API_UNTERVERSION = 15    # 2.15: tasten – Helfer fragt nur beim Bedienen alle 4 ms ab, sonst alle 10 ms (abfrage_s, spart ~⅔ seiner Last) · 2.14: netz_ap – Selbstdiagnose (diagnose, anfrage_merken, selbsttest), Protokoll auf der Karte (LOG), Sicherung der Einstellung (.bak), seltenere Versuche · 2.13: probe – der Bericht zeigt je weiterem Programm (Tekk-Maschine, Barden Beats …) eine Zeile im Klartext (bericht()["programme"], probe.HAT_PROGRAMM_ZEILEN) · 2.12: probe – „Probe mitschreiben“ (an/starten/beenden, mitschreiber, ereignis, bericht; prüfen mit getattr(zyngemeinsam, "HAT_PROBE", False)) · 2.11: Takt durchreichen (midiweg.takt_durch, DinLeser reicht Clock/Start/Stop an OUT) · 2.10: MIDI-Weg-Ziel „MIDI OUT“, Thru einmal wieder an (thru_stand 3) · 2.9: Auftritts-Modus vorerst abgeschaltet (auftritt.ABGESCHALTET) · 2.8: netzton.asoundrc_mit_spiegel, loopback_laden(takt) – Bluetooth/WLAN für Programme ohne JACK · 2.7: ADMIN + REC (tasten.HAT_PARTNER) · 2.1: tasten.HalteTaste / REC_HALTEN_S · 2.3: MIDI-Weg Thru nur vom Nutzer aus, Dauertest ändert ihn nicht – rein ergänzend
                         # 2.5: soundkarte (Eingang der Soundkarte: Stand, Prüfung „zu“, öffnen, Menüzeilen),
                         #      BuehnenCheck(eingang_weg=…) und Soundkarten-Prüfung im Punkt „Eingang“ –
                         #      prüfen mit getattr(zyngemeinsam, "HAT_SOUNDKARTE", False)
                         # 2.4: midiweg Auswahlblatt (kanal_auswahl/kanal_setzen/zusatz_setzen), Entschlacken (sichtbar,
                         #      alle_zeigen, anpinnen/verbergen), Zuordnung Handpan/Keytar (eingang_setzen), Takt-Schalter
                         #      (takt_stellungen) – prüfen mit getattr(zyngemeinsam.midiweg, "HAT_AUSWAHLBLATT", False)
                         #      getattr(zyngemeinsam.tasten, "HAT_HALTETASTE", False)
                         # 2.6: netz_ap – eigenes WLAN (Zugangspunkt 10.42.0.1): aus/auto/an/teilen, USB-Stick, Versuch uap0
                         # 2.2: tasten.MenueWeiche / menue_durchreichen / menue_karte (Hotkeys gelten auch in Menüs) –
                         #      prüfen mit getattr(zyngemeinsam.tasten, "HAT_MENUE_DURCHREICHEN", False)
HAT_SOUNDKARTE = True    # 2.5
HAT_PROBE = True         # 2.12
HIER = os.path.dirname(os.path.abspath(__file__))


def version():
    """Version des installierten Pakets (Datei VERSION daneben, sonst die von ZynSimple)."""
    for p in (os.path.join(HIER, "VERSION"), os.path.join(os.path.dirname(os.path.dirname(HIER)), "VERSION")):
        try:
            with open(p, encoding="utf-8") as f:
                return f.read().strip() or "?"
        except OSError:
            continue
    return "?"


def passt(mindestens=1):
    """Kann eine App die API in dieser Fassung nutzen?"""
    return API_VERSION >= int(mindestens)


DATEN = os.environ.get("ZG_DATEN", "/zynthian/zynthian-my-data/zyngemeinsam")
AUFTRITT = os.environ.get("ZS_AUFTRITT", "/zynthian/zynthian-my-data/auftritt-modus")
DAUERTEST = os.environ.get("ZS_DT_MARKE", "/run/zynsimple-dauertest.laeuft")


def auftritt_an():
    """Auftritts-Modus fürs ganze Gerät (Datei existiert) – dann keine Updates, nichts im Hintergrund.
    (Seit API 2 die Kurzform von zyngemeinsam.auftritt.an() – kennt auch einen eben umgeschalteten Stand.)"""
    try:
        from .auftritt import an
        return an()
    except Exception:
        return os.path.exists(AUFTRITT)


def laden(mindest_api=1, ersatz_pfad=None):
    """Siehe zg_laden.laden – hier nur der Vollständigkeit halber (ist das Paket schon geladen, gibt es sich selbst)."""
    from .zg_laden import laden as _l
    return _l(mindest_api, ersatz_pfad)


def dauertest_laeuft():
    import time
    try:
        return time.time() - os.path.getmtime(DAUERTEST) < 90
    except OSError:
        return False
