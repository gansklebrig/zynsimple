# zyngemeinsam – die gemeinsame Bibliothek aller Zynthian-Apps

Eine Stelle für alles, was jede App braucht: MIDI-Weg (DIN-Buchse, USB, Thru, Kanäle, Takt-Quelle), „Was spielt
gerade“-Leiste, Auftritts-Modus, Bühnen-Check, Tasten mit Grund-Karte und LEDs, Updates, WLAN/LAN, Bluetooth,
Einstellungen. Ein Fix hier wirkt sofort in jeder App. **Nur Logik und Daten – gezeichnet wird in der App**
(pygame, Tk oder HTML), immer aus denselben Daten.

Installiert wird sie von ZynSimple (`install.sh`) nach `/usr/local/lib/zyngemeinsam`; je eine `zyngemeinsam.pth` in
System-Python und Zynthian-venv macht `import zyngemeinsam` überall möglich. Version: `zyngemeinsam/VERSION`
(= ZynSimple-Version). Schnittstelle: `zyngemeinsam.API_VERSION` = **2** (abwärtskompatibel zu 1: alles aus 1 gibt es
unverändert weiter), `API_UNTERVERSION` = **15** (2.15: `tasten` – Helfer fragt nur beim Bedienen alle 4 ms ab, sonst alle 10 ms (`tasten.abfrage_s`); 2.13: `probe` – je weiterem Programm eine Zeile im Bericht, `probe.HAT_PROGRAMM_ZEILEN`; 2.12: `probe` – „Probe mitschreiben“, prüfen mit `getattr(zyngemeinsam, "HAT_PROBE", False)`; 2.1: `tasten.HalteTaste` für „REC 5 s halten“ – rein ergänzend; prüfen mit
`getattr(tasten, "HAT_HALTETASTE", False)`; 2.2: `tasten.MenueWeiche` / `menue_durchreichen` / `menue_karte` – „Hotkeys
gelten auch in Menüs“, prüfen mit `getattr(tasten, "HAT_MENUE_DURCHREICHEN", False)`; 2.3: Thru nur vom Nutzer aus;
2.4: MIDI-Weg-Auswahlblatt, Entschlacken, Zuordnung Handpan/Keytar, Takt-Schalter – prüfen mit
`getattr(midiweg, "HAT_AUSWAHLBLATT", False)`).

## Laden – immer die neuere Fassung (Ersatzkopie)

Jede App bringt eine Ersatzkopie mit (`<app>/zyngemeinsam_ersatz/zyngemeinsam/` – beim Bauen aus diesem Ordner kopieren
und die ZynSimple-`VERSION` als `zyngemeinsam/VERSION` dazulegen). `zg_laden.py` wählt die neuere der beiden
(installiert oder Ersatz), die mindestens die gewünschte API kann, und lädt sie – ohne vorher etwas auszuführen:

```python
import importlib.util, os
ERSATZ = os.path.join(HIER, "zyngemeinsam_ersatz")

def _zg_laden(mindest_api):
    for p in ("/usr/local/lib/zyngemeinsam/zyngemeinsam/zg_laden.py", os.path.join(ERSATZ, "zyngemeinsam", "zg_laden.py")):
        try:
            spec = importlib.util.spec_from_file_location("zg_laden", p)
            m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
            return m.laden(mindest_api, ERSATZ)
        except Exception:
            continue
    return None

zg = _zg_laden(2)          # None → eigener, bisheriger Weg (Rückfall)
```

Die Bibliothek aktualisiert sich **vor** den Apps: Zentrale → „Alles aktualisieren“ holt zuerst nur
`gemeinsam/zyngemeinsam` (sparsam, atomar – `update.bibliothek_aktualisieren()`), dann die Apps, ZynSimple zuletzt.

## Module und ihre API (was Apps aufrufen)

| Modul | Aufrufe | Wofür |
|---|---|---|
| `midiweg` | `lesen()`, `beobachten(rueckruf)`, `stand_nr()`, `thru(quelle_anschluss, ziel_anschluss)`, `eingang_kanal(id)`, `hoert_mit(anschluss, kanal)`, `takt()`, `takt_zustand(clock_zeit)`, `zeilen()`, `weiter(schluessel, ±1)`, `bild_daten(app_name)`, `aktivitaet(anschluss, bytes)`, `gesendet(ziel, bytes)`, `takt_melden(anschluss, bpm)`, `aktivitaet_schreiben(app)`, `erkennen(id)`, `geraete_erkennen()`, `alt_ansicht()`; seit 2.4 `kanal_auswahl(ref)`, `kanal_setzen(ref, wert)`, `zusatz_setzen(ref, schl)`, `anzeige_setzen`, `alle_zeigen()`, `sichtbar(q)`, `eingaenge()`, `eingang_setzen(id, anschluss)`, `takt_stellungen(app)`, `takt_wort(modus)`, `usb_angeschlossen()` | EIN MIDI-Weg (Datei `/zynthian/zynthian-my-data/midi-weg.json`) |
| `zustand` | `zustand(app)` → Felder, `melden(feld, wert, dauer)`, `HOEHE` (52) | „Was spielt gerade“-Leiste |
| `auftritt` | `an()`, `setzen(wert, von)`, `umschalten()`, `info()`, `zeile()`, `updates_gesperrt()`, `darf_hintergrund()`, `dauertest_laeuft()`, `dauertest_sperrt(was)`, `dauertest_stoppen()`, `spielt_melden()`, `spielt_gerade()` | Auftritts-Modus = EIN Begriff (statt Bühnen-/Mischpult-Sperre) |
| `buehne` | `BuehnenCheck(app, senden=, testton=, ton_pegel=, eingang_pegel=)` → `.starten()`, `.antwort(klingt)`, `.note_gesehen()`, `.takt_tick()`, `.punkte()`, `.urteil()`, `.wartet_auf_antwort()`, `.als_text()`; dazu (API 1) `midi_von`, `clock_da`, `testnote`, `cpu`, `waerme`, `updates_sperren/gesperrt`, `check()` | Bühnen-Check |
| `tasten` | `MenueWeiche()`, `menue_durchreichen(karte_letzte_seite, menue_tasten)`, `menue_karte()`, `gehoert_menue()`, `HAT_MENUE_DURCHREICHEN`, `HalteTaste(name, sekunden, bei_fertig)`, `REC_HALTEN_S`, `HAT_HALTETASTE`, `rec_led(…)`, `grund_karte(fenster, aktiv, zustand)`, `karte_erben(eigene, fenster, aktiv, zustand, ausnahmen)`, `abweichungen(belegung)`, `Licht(led_sock).karte(k)`, Tasten-Helfer `python3 -m zyngemeinsam.tasten …`, Farben `GOLD GRUEN ROT ORANGE VIOLETT GELB ROSA WARMWEISS MATT KUPFER`, `GLUT` | Tasten, LEDs, Grund-Karte (`tasten-grund.json`) |
| `update` | `App(…)`, `pruefen(app)`, `Updater(app, teilweise=True).starten(v)`, `bestand`, `aufraeumen`, `GitWeg(ordner, repo, zweig).aktualisieren()/.zurueck()`, `bibliothek_aktualisieren()`, `dateiliste`, `sparsam_holen`, `blob_sha` | Updates: ZIP, sparsam, Git-Weg, Bibliothek zuerst |
| `midi` | `DinLeser(…)`, `Anmeldung(…)`, `Zerleger`, `thru_umschreiben`, `din_baud_einstellen`, `tty_benutzer`, `ttymidi_liest`, `stand_lesen`, `verteiler_schalten` | DIN-Buchse und Verteiler |
| `netz` / `netz_lan` | `Verwalter(protokoll)` → `.auffrischen()`, `.suchen()`, `.verbinden(ssid, pw, sicherheit)`, `.kurz()`, `.ip()`, `.verbunden()`, `.fuer_handy()`, `.nr`; `Passwort(ssid)`; `netz_lan.stand()/.text()` | WLAN/LAN (vorher `dj/wlan.py`, Kopien in Tekk/Bard Hero) |
| `bluetooth` | `stand()`, `suchen()`, `verbinden(mac)`, `im_hintergrund(…)` | Musik zusätzlich über Bluetooth; `doktor()` prüft und repariert jede Schicht |
| `netz_ap` | `lesen()`, `modus_setzen(aus·auto·an·teilen)`, `gleichzeitig_setzen()`, `stand_lesen()`, `wlan_qr_text()`, `adressen()`, `Wache().schritt()` / `wache_starten()` | 📡 eigenes WLAN „Zynthian“ (10.42.0.1); die Wache läuft im Dienst der Zentrale, Apps lesen nur (ab API 2.6) |
| `netzton` | `suchen()`, `abspielen(ip)`, `lautstaerke(ip, …)`, `kopplungs_modus(ip)`, `server()` | Musik übers WLAN an WiiM & Co. (in der Bluetooth-Geräteliste als „wlan:…“) |
| `kanaele` | wie API 1 (`laden`, `speichern`, `zeilen`, `weiter`, `thru_regeln`) – jetzt eine Sicht auf den MIDI-Weg | für Apps mit den alten Namen |
| `einstellungen` | `lesen`, `schreiben`, `aendern`, `Einstellungen(pfad, standard, migration)` | JSON atomar |
| `probe` | `an()`, `starten(von)`, `beenden(von)`, `umschalten(von)`, `stand()`, `knopf_text()`, `mitschreiber(app, zustand=fn)`, `ereignis(art, text)`, `liste()`, `bericht(name)`, `bericht_text(name)`; `HAT_PROBE` | „Probe mitschreiben“ – was gespielt und weitergeleitet wird, Urteil je Kettenglied (ab API 2.12) |
| `zg_laden` | `laden(mindest_api, ersatz_pfad)`, `wahl(…)` | neuere Fassung laden |

### midiweg – EIN MIDI-Weg

```
quellen  Handpan (din), Keytar (din), BeatStep Pro (usb:arturia-beatstep-pro), TR-8S (usb:tr-8s), erkannte USB-Geräte
         {"id", "name", "sub", "anschluss", "kanal": 0 = alle | 1–16, "erkennen": erster Ton legt den Kanal fest, "erkannt"}
ziele    Streichfett (din, DIN-Ausgang), App vorne (app), Zynthian (zynthian) – {"kanal": 0 = wie gekommen | 1–16}
wege     {"von", "nach", "art": thru | spielt_mit | takt, "an", "kanal_rein" (nur Thru)}
takt     {"modus": extern | app | aus, "geraet": "tr8s"} – NUR über midiweg.weiter("takt") / takt_setzen, nie per Taste
```

- **Einmalige Übernahme** beim ersten `lesen()`: `midi.json` der Bibliothek (jüngste) > `zynsimple.json`
  (`din_thru`, `thru_kanal_ein/aus`, `takt`, `keytar_kanal`, `handpan_kanal`) > Tekk (`midi_thru`, `thru_rein`,
  `thru_raus`) > Barden Beats (`optionen.json`: `midiThru`, `thruKanalEin/Aus`, `takt` aus/slave/master → Takt-Modus aus/extern/app); Bard Hero gibt `midi_kanal` als Keytar-Kanal. Die alten Dateien
  bleiben unangetastet; was übernommen wurde, steht in `uebernommen`.
- **Spiegel für den Altbestand**: jede Änderung schreibt `midi.json` (ganze alte Sicht – install.sh, Verteiler-Wache)
  und die geänderten Thru-/Takt-Schlüssel in `zynsimple.json` (Mischpult und DJ-Pult lesen sie dort).
- **Thru für eine App**: `t = midiweg.thru("din", "din")` → `{"an", "kanal_rein", "kanal_raus"}` – „Note aus“ nimmt
  immer den Weg seines „Note an“ (`midi.thru_umschreiben(…, offen)` bzw. der `DinLeser`).
- **Eigenes WLAN – Selbstdiagnose (2.14)**: `netz_ap.diagnose()` → `{"ok", "kurz", "zeilen", "rat", "rat_kurz"}` aus dem
  Stand der Wache (an? Adresse? dnsmasq? Zentrale erreichbar? wie viele Geräte? letzte Anfrage aus 10.42.0.x?);
  ein Webserver meldet Anfragen mit `netz_ap.anfrage_merken(ip, pfad)`. Protokoll: `netz_ap.LOG`.
- **Takt durchreichen (2.11)**: `midiweg.takt_durch()` – True, solange die Zeile „Takt durchreichen“ an ist und nicht
  die App selbst den Takt gibt. Der `DinLeser` reicht dann Clock/Start/Stop/Weiter vom Eingang sofort an den Ausgang
  (`_schreiben`, zählt nicht als gesendete Note, `takt_n`); der Verteiler bekommt eine eigene Regel `nur_takt`. Eine App,
  die die Buchse anders liest, fragt `takt_durch()` und gibt die vier Echtzeit-Bytes selbst weiter. **Regel für jede
  App: IN = Noten + Takt · THRU = Noten (mit Kanälen) + Takt · OUT = eigene Noten + eigener Takt (nur im Modus „app“).**
- **Selbsterkennung**: Gerät auf „erkennen“ → der erste Ton (an seinem Anschluss, auf einem noch freien Kanal) legt den
  Kanal fest; von selbst nur, wenn eindeutig. `erkennen("handpan")` = gezielt (Bühnen-Check „schlag die Handpan an“).
- **Lämpchen**: die App gibt alles Gesehene an `aktivitaet(anschluss, bytes)` (nur Speicher, darf aus dem MIDI-Faden)
  und ruft aus der Oberfläche `aktivitaet_schreiben(app)` (höchstens 1×/s, `/tmp`) – so sehen auch Zentrale und andere
  Programme die Lämpchen. Läuft der Verteiler, kommen seine Werte dazu.
- **Menü**: `for z in midiweg.zeilen(): …` – Zeilen `{"schluessel", "text", "wert", "art": "titel"|"ok"|"dreh", "hinweis"}`;
  antippen = `weiter(schluessel, 1)`, Regler = `weiter(schluessel, ±1)`. Speichert sofort.
- **Bild**: `b = midiweg.bild_daten("Tekk-Maschine")` → `links` (Geräte), `rechts` (Ziele), `mitte`, `linien`
  (`von`, `nach` = Ziel-ID oder „app“, `rgb`, `text`, `an`, `schluessel`), `legende`, `takt` (Wort + Farbe), `hinweis`.
  Jedes Element trägt seinen Menü-`schluessel` – antippen = `weiter(schluessel)`.
- **Seit 2.4 – so soll jede Seite „MIDI-Weg“ aussehen** (Mischpult: `zynsimple/midiweg_seite.py`, Zentrale: `mwSvg`/`mwBlatt`):
  - **Takt-Schalter** groß oben: `b["takt_schalter"]` = drei Stellungen `{"modus", "text", "unter", "an", "farbe", "rgb",
    "schluessel": "takt:<modus>"}` („TR-8S gibt den Takt“ · „Zynthian gibt den Takt“ · „aus“); antippen =
    `weiter("takt:app")` usw. Menüzeile „Takt“ und jede Einstellungszeile zeigen `takt_wort(modus)` – derselbe Wert.
  - **Entschlacken**: `b["links"]` enthält nur sichtbare Geräte (`sichtbar()`: angepinnt immer, verborgen nie, DIN-Geräte
    immer, BeatStep nur ≤ 5 min nach seinem letzten MIDI, Takt-Gerät solange es den Takt gibt, USB wenn es steckt –
    `/proc/asound/cards`, kein Unterprozess – oder eben gesendet hat); `b["verborgen"]` mit Grund; `b["alle_zeigen"]`
    und `alle_zeigen()` (Knopf „alle Geräte zeigen / nur aktive“).
  - **Auswahlblatt** (Gerät/Ziel 0,5–1 s halten, SEL halten): `a = kanal_auswahl(e["ref"])` → `titel`, `optionen`
    (`{"wert", "text"}`: Gerät „alle“ 0, 1–16, „erkennen“ -1 · Ziel „wie gekommen“ 0, 1–16), `wert` (aktuell), `zusatz`
    (`eingang` nur Handpan/Keytar, `anpinnen`, `verbergen`). Ein Tipp: `kanal_setzen(ref, wert)` und zu; Zusatzzeile:
    `zusatz_setzen(ref, schl)`, Blatt bleibt offen. Regler 1/Pfeile bewegen, SEL wählt, BACK schließt. Kurz tippen bleibt
    `weiter(schluessel)`.
  - **Zuordnung**: `eingaenge()` (DIN, bekannte und steckende USB-Geräte), `eingang_setzen("handpan", "usb:…")` – dazu der
    Kanal; `geraet_fuer(anschluss, kanal)` folgt dem. Ohne eigenen Kanal gehört ein Ton weiter der Handpan (11.06).

### zustand – die Leiste

`zustand.zustand(app)` → Liste von Feldern `{"feld", "text", "unter", "farbe", "rgb", "wichtig" 0–3, "wert"}` in
dieser Reihenfolge: `start` ▶/■ · `tempo` · `takt` („TR-8S“ + „Takt kommt“ grün / „TR-8S?“ + „kein Takt!“ rot /
„App führt“ gold) · `midi` (Handpan → Streichfett, `wert` = zwei Lämpchen) · `tonart` (nur, wenn gemeldet) · `ton`
(Pegel 0…1; `melden("ton", False)` → „KEIN TON“, Wichtigkeit 3 = ganzes Feld rot und groß) · `last` (CPU %, °C) ·
`schloss` (Auftritts-Modus) · `meldung` (eigener Platz, überdeckt nichts). Die App meldet nur, was nur sie weiß:

```python
zustand.melden("spielt", True); zustand.melden("tempo", 128.0); zustand.melden("tonart", "D Moll")
zustand.melden("pegel", 0.4)            # Summe 0…1    ·  zustand.melden("ton", False) wenn der Ton weg ist
zustand.melden("clock", time.time())    # liest die App die Clock selbst (sonst kommt sie aus dem MIDI-Weg)
zustand.melden("meldung", "gespeichert", dauer=3)
```

Höhe 52 px bei 800 × 480 (mit der Skalier-Funktion der App umrechnen). Wichtigkeit ≥ 3 groß und rot zeichnen.

### auftritt – EIN Begriff

Datei `/zynthian/zynthian-my-data/auftritt-modus` (übersteht Neustarts). `auftritt.setzen(True, von="tekk")` kehrt
sofort zurück (schreibt im Faden). Jede App: `auftritt.zeile()` weit oben ins Menü (None = aus), keine Update-Suche
wenn `auftritt.updates_gesperrt()[0]`, Hintergrund-Arbeit nur wenn `auftritt.darf_hintergrund()`, `spielt_melden()`
solange Musik läuft. Dauertest-Vertrag: `dauertest_sperrt("Update")` vor allem, was die App verlässt oder Dauerhaftes
ändert; BACK lange = `dauertest_stoppen()`.

### buehne.BuehnenCheck – die ganze Kette

```python
c = buehne.BuehnenCheck("Tekk-Maschine", senden=din_leser.senden, ton_pegel=lambda: summe_db, eingang_pegel=…,
                        testton=lambda sek: kern_testton(sek))    # alles optional
c.starten()                    # PLAY = nochmal; läuft im eigenen Faden
c.antwort(True / False)        # F1 klingt / F2 nicht – nur solange c.wartet_auf_antwort()
c.punkte(); c.urteil()         # zeichnen: 3 × 3 Karten + Urteil oben + „Was tun“ unten
```

Prüfpunkte: Handpan kommt an (aktiv: „schlag die Handpan an“, erkennt dabei den Kanal) · Testnote C3 an den
Streichfett-Kanal (F1/F2, ohne Antwort nach 20 s gelb – kein Dialog, sperrt nichts) · Takt 3 s zählen (BPM, wackelt?) ·
Ton raus (Testton 1 s leise + Pegel, sonst Pegel der Summe) · Eingang · USB-Geräte · Rechner (CPU, °C, Unterspannung)
· Speicher (Stunden Mitschnitt) · am Ende Auftritts-Modus an. `senden` gibt `None` zurück, wenn die App keinen
DIN-Ausgang hat – dann wird nie ins Leere geschickt. Ergebnis ins Protokoll und nach `buehnen-check.log`.

### probe – „Probe mitschreiben“ (seit 2.12)

Bei einer echten Probe schreibt das Gerät mit; danach steht ohne Internet da, wo die Kette hakt. Eine Marke
(`zyngemeinsam/probe/laeuft.json`) gilt fürs ganze Gerät – sie übersteht Programmwechsel und Neustart und endet nach
höchstens 2 Stunden von selbst. Jedes Programm schreibt in dieselbe Mitschrift; der Bericht `probe-<Datum>.txt` entsteht
am Ende von selbst (die letzten 8 bleiben). Prüfen mit `getattr(zyngemeinsam, "HAT_PROBE", False)`.

**Was eine App tun muss (Tekk-Maschine, Barden Beats, Bard Hero, jede neue):**

```python
probe = zg.probe                                  # zyngemeinsam.probe
# 1. EINMAL beim Start: der Mitschreiber (ein Faden; ohne Probe ein Dateiblick alle 5 s, mit Probe ein Takt alle 2 s)
probe.mitschreiber("Tekk-Maschine", zustand=lambda: {
    "fest":    {"seite": fenster, "spielt": "ja" if spielt else "nein", "eingang": eingang_name},   # nur Änderungen landen im Bericht
    "mess":    {"summe_db": summe_db, "eingang_roh_db": eingang_db},     # je Minute kleinst/mittel/größt
    "zaehler": {"thru_n": din_leser.stand().get("thru_n", 0)}})          # laufende Zähler
# 2. MIDI: nichts – wer midiweg.aktivitaet(anschluss, bytes) / midiweg.gesendet(ziel, bytes) / takt_melden(…) aufruft
#    (der DinLeser und die Anmeldung der Bibliothek tun das schon), wird mitgezählt. Nur Speicher, darf aus dem MIDI-Faden.
# 3. Bedienung, wenn sie hilft (gedrosselt: „taste“ höchstens 40 je Minute):
if probe.an(): probe.ereignis("taste", f"{name} ({fenster})")
# 4. Schalter im Menü (weit oben, ein Tipp – kein Dialog) und Anzeige:
text, laeuft = probe.knopf_text()                 # „● Probe läuft 12:40“ / „○ Probe mitschreiben“
probe.umschalten("Tekk-Maschine")                 # kehrt sofort zurück
# 5. Seite „Probe-Bericht“ (optional – das Mischpult und die Zentrale zeigen ihn ohnehin):
u = probe.bericht()                               # {"glieder": [{"titel", "stufe" gruen|gelb|rot|offen, "satz", "was_tun", "zeichen"}],
                                                  #  "ursache", "was_tun", "stufe", "kopf", "ablauf", "aufwand", "laeuft"}
```

- **Namen, die die Auswertung kennt** (alle freiwillig; was fehlt, heißt im Bericht „nicht gemessen“):
  `fest`: `seite`, `mithoerer` ja/nein, `thru_nach` („nichts“ = Ausgang nicht verbunden), `thru_direkt`, `spur` (Name
  oder „keine“), `spur_stumm` ja/nein, `spur_fader`, `spur_fader_unten` ja/nein · `mess`: `eingang_roh_db`, `spur_db`,
  `summe_db` (dB) · `zaehler`: `ein_din`, `thru_n`. Alles andere steht unverändert im Verlauf.
- **Eine Zeile je weiterem Programm (seit 2.13):** Alles, was nicht Mischpult, DJ-Pult, Zentrale oder Gerät heißt,
  bekommt im Bericht eine Zeile im Klartext (`bericht()["programme"]`, im Text der Abschnitt `PROGRAMME`, gebaut von
  `probe.programm_zeile`): „Tekk: Handpan-Noten kamen an: 212 auf Kanal 1 · Clock von TR-8S: ja, 124 BPM · weitergegeben
  an DIN: 212 Noten · Ton: JACK da, 0 Lücken, Spitze −6 dB“. Gelesen werden dafür (alle freiwillig): das mitgezählte MIDI
  des Programms · `fest`: `ton` (Text; beginnt er mit „weg“, gilt der Ton als weg → rot), `takt_von` (Name der
  Takt-Quelle) · `mess`: `summe_db`, `tempo_bpm` · `zaehler`: `luecken`, `thru_n` · Ereignisse der Art `fehler` (→ gelb).
  Hat ein Programm mehrere Prozesse, heißt der zweite `"<Name>/<Teil>"` (z. B. „Tekk-Maschine/Ton“) – sie zählen zusammen.
  Ein Programm, das immer läuft (die Brücke von Barden Beats), schreibt nur mit, solange es vorne ist.
  Seit 2.13 schreibt jeder Mitschreiber beim Einstieg einmal den Stand seiner Zähler („Zähler beim Einstieg“), damit in
  der Differenz (Lücken, Thru) auch die erste Minute zählt.
- **Der Gerätezustand** (MIDI-Weg mit jeder Änderung, Soundkarte, wer die DIN-Buchse hält, Baudrate/Overlay,
  JACK-MIDI-Verbindungen, Netz, Versionen, Aussetzer, Last, Wärme, Strom) kommt von der Bibliothek selbst – ein Programm
  schreibt ihn (wer zuerst da ist, meist die Zentrale), die anderen lassen es.
- **Regeln:** nichts im Ton-Faden; `zustand()` läuft im Faden des Mitschreibers und darf nichts verstellen und nicht
  warten; im Auftritts-Modus erlaubt (schreibt nur); im Dauertest den Schalter mit `auftritt.dauertest_sperrt("Probe")`
  sperren. Die Rechenzeit jedes Mitschreibers steht im Bericht („Last des Mitschreibens“).
- **Urteile:** Handpan-MIDI kam an · weitergeleitet an DIN-Out · Takt · Soundkarten-Eingang · Audio am Eingang (roh) ·
  Handpan-Spur · Summe · Gerät – dazu „Wahrscheinliche Ursache / Was tun“ (der erste rote Punkt der MIDI- und der
  Audio-Kette). `probe.auswerten(zeilen)` ist reine Rechnung (Tests: `tests/probe_test.py`).
- **Upload:** `dj/diagnose-hochladen.py` schickt fertige Berichte nach `<gerät>/probe/probe-<Datum>.txt` – von selbst,
  sobald Internet da ist, und mit „Alle gespeicherten Meldungen senden“.
- Umgesetzt im Mischpult (`zynsimple/probe_seite.py`: Schalter, Zustand, Seite „Probe-Bericht“), im DJ-Pult
  (`dj/dj-helfer.py` → `_probe_anbinden`) und in der Zentrale (`/api/probe`, `/api/probe/text`, Karte im MIDI-Weg).
  Seit Tekk-Maschine 1.36 (`mitschrift.py`, zwei Prozesse) und Barden Beats 1.27 (`imres-bruecke.py`, `/zyn/probe`) auch dort.

### tasten – Grund-Karte

| Taste | Bedeutung in jeder App |
|---|---|
| PLAY | Start/Stop |
| STOP | Panik (nie Ausschalten) |
| REC | **5 s halten: Aufnahme an/aus** (nie mit einem Druck – siehe unten) |
| TEMPO | Tap |
| BACK | kurz zurück · 3 s System-Menü · 10 s Notausgang ins Mischpult |
| MENU | Menü |
| ALT | Schnellgriffe (halten) |
| F1–F4 | Halte-Effekte |
| PAD · CTRL · MIXER · ZS3 | die vier Fenster der App (nochmal = zweite Seite) |
| — | die Takt-Quelle liegt nie auf einer Taste |

```python
def karte(self):
    return tasten.karte_erben({"F1": ("Drums weg", tasten.ORANGE), …},
                              fenster={"PAD": "Raster", "CTRL": "Klang", "MIXER": "Mischer", "ZS3": "Spielen"},
                              aktiv=self.fenster_taste, zustand={"spielt": self.spielt, "aufnahme": self.rec},
                              ausnahmen={"PLAY": "im Spiel = Saite"})   # nur mit Grund, steht dann im Bild
```

### update – drei Wege, eine Sperre

- ZIP wie bisher: `update.Updater(app)`; sparsam: `update.Updater(app, teilweise=True)` (Dateiliste + Git-Prüfsummen,
  Unverändertes als Hardlink, sonst von selbst das ganze ZIP).
- Git (Barden Beats): `update.GitWeg(ordner, "gansklebrig/Imres-tales-Public", "main").aktualisieren(melden)` – neue
  Fassung daneben, vollständig erst tauschen, `.alt-<Datum>` (letzte 5), halber Tausch repariert sich, Sperrdatei.
- Bibliothek: `update.bibliothek_aktualisieren(zweig)`.
- Alles respektiert `update.gesperrt()` (Auftritts-Modus / „Updates für heute sperren“).

### midi.DinLeser – die DIN-Buchse für eine App, die selbst liest

```python
leser = midi.DinLeser(bei_nachricht=lambda m, t: …, bei_takt=lambda b, t: …, melden=log)   # Thru aus dem MIDI-Weg
leser.start(); leser.senden(bytes([0x90, 60, 100])); leser.stand(); leser.stop()
```

termios2 31250 bzw. Overlay 38400 (`din_baud_einstellen`) · wartet, solange ttymidi o. a. die Buchse offen hat (nie zwei
Leser) · Running Status · Echtzeit-Bytes sofort · Thru mit Kanal-Filter/-Umschreiben, Note aus folgt Note an ·
Wiederöffnen nach Fehlern · Aktivität für die Lämpchen. Läuft der Verteiler (`midi.stand_lesen()` nicht None), statt
dessen `midi.Anmeldung(…)` nehmen.

### tasten.HalteTaste – REC 5 s halten (globale Regel, seit 2.1)

Ein versehentlicher Druck auf REC darf nie eine Aufnahme starten oder beenden. Jede App wertet REC deshalb so aus:

```python
rec = tasten.HalteTaste("REC", tasten.REC_HALTEN_S, bei_fertig=aufnahme_umschalten)   # uhr=… für Tests
# Tasten:  REC gedrückt → rec.druck() · REC los → erg = rec.los()  ("fertig" | "antippen" | "abgebrochen" | "")
#          jede ANDERE Taste / jeder Regler → rec.andere_taste()    (bricht ab, auch das Loslassen löst nichts aus)
# Takt (50–100 ms, nur solange rec.gedrueckt() oder rec.blinkt()):  rec.tick()   → ruft bei_fertig genau einmal
# Bild:    if rec.zeigt(): Ring/Balken mit rec.fortschritt() (0..1) und rec.text(laeuft) „weiter halten → Aufnahme starten (3 s)“
# LED:     rec.led(laeuft) → füllt sich matt → hellrot, blinkt beim Auslösen, pulsiert bei laufender Aufnahme; None = eigene Farbe
# karte(): tasten.karte_erben(…, zustand={"aufnahme": laeuft, "rec_halte": rec})
```

- Antippen (< `ANTIPPEN_S` = 0,45 s) bleibt frei für eine eigene Funktion (Mischpult: ❄ Freeze; dann REC in `ausnahmen`
  – `karte_erben` hängt „· 5 s halten: Aufnahme“ an die Beschriftung, solange `rec_halte` im Zustand steht).
- Fortschritt erst nach dem Vorlauf zeigen (`zeigt()`), damit ein Antippen nichts aufblitzen lässt.
- Ohne Grafik (Hinweisleiste): `rec.balken()` → „▰▰▰▱▱▱▱▱▱▱“.
- `bei_fertig` wird gefangen (`rec.fehler`), ein Fehler darin bricht nie die Tasten-Auswertung ab. Dauertest: in
  `bei_fertig` selbst `auftritt.dauertest_sperrt("Aufnahme")` prüfen.
- Ältere installierte Bibliothek ohne `HAT_HALTETASTE`: die Ersatzkopie der App laden (zg_laden wählt ohnehin die neuere).
- Umgesetzt in ZynSimple (`zynsimple/rec_halten.py`: Taste, ● REC-Knopf, Hotkey), DJ-Pult (`dj/rec_halten.py`) und auf
  der Handy-Seite (Halte-Knopf mit Balken). Tests: `tests/gemeinsam2_test.py` (7b), `tests/dj_rec_test.py`, `tests/fuzz.py`.

### tasten.MenueWeiche – „Der Beat bleibt in der Hand“ (globale Regel, seit 2.2)

Ist ein Menü, eine Liste oder eine Einstellungsseite offen, wirken alle Tasten und Regler wie auf der **zuletzt benutzten
normalen Seite**. Dem Menü gehören nur `MENUE_TASTEN` (▲ ▼ ◀ ▶, SEL, BACK, MENU) und `MENUE_REGLER` (Regler 1: drehen =
wählen, drücken = antippen). BACK bleibt überall BACK (kurz zurück, 3 s System, 10 s Notausgang), MENU schließt das Menü.
Ebenen-/Fenster-Tasten (`EBENEN_TASTEN`: ALT, PAD, CTRL, MIXER, ZS3) nur antippen tut im Menü **nichts** (kein
Fensterwechsel); gehalten + eine andere Taste oder ein Regler wirken sie wie auf der Seite (dann auch Pfeile/SEL als
Nummern-Tasten und Regler 1).

```python
weiche = tasten.MenueWeiche()                      # eine je App; uhr=… für Tests
# solange das Menü offen ist – jede Taste/jeder Regler:
for ziel, name, an in weiche.druck("F1"):          # Taste gedrückt (Namen wie in tasten.LAGE, Regler-Tasten "DREH1"…)
    if ziel == "menue": menue_bedienen(name)       #   Pfeile, SEL, BACK, MENU, DREH1
    else:               seite_taste(name, an)      #   "seite": wie auf der letzten Seite (auch nachgeholter Ebenen-Druck)
for ziel, name, an in weiche.los("F1"): …          # losgelassen: geht immer dorthin, wo der Druck hinging;
                                                   #   "angetippt" = Ebenen-Taste nur angetippt → nichts (höchstens Echo)
for ziel, name, _ in weiche.drehen(3): …           # Regler: "menue" (Regler 1) oder "seite" ("DREH3")
weiche.ebene_gehalten()                            # gehaltene Ebenen-Taste → Tastenkarte nach 0,22 s zeigen
weiche.zuruecksetzen(alles=True)                   # wenn das Menü auf- oder zugeht

# EINE Karte für LEDs, Tastenkarte und Echo im Menü:
karte = tasten.menue_durchreichen(karte_letzte_seite(), tasten.menue_karte({"SEL": "öffnen"}),
                                  gehalten=weiche.ebene_gehalten())
licht.karte(karte)
```

- `karte_letzte_seite` ist die normale `karte()` der Seite – gern mit `"DREH1"`…`"DREH4"` für die Regler-Beschriftungen.
- Menü-Tasten leuchten: Pfeile gold, SEL warmweiß, BACK kupfer, MENU gold; Ebenen-Tasten matt mit „(halten + Taste)“;
  mit gehaltener Ebene gilt die ganze Seite, die gehaltene Taste warmweiß.
- Ein verlorenes Loslassen heilt sich nach 20 s (`VERFALL_S`).
- Umgesetzt in ZynSimple (`zynsimple/menue_weiche.py`: Mischer und Klangteppich als letzte Seite) und im DJ-Pult
  (`dj/dj-helfer.py` → `MenueWeg`, Licht aus `Leds.karte()`). Tests: `tests/menue_weiche_test.py`, `tests/fuzz.py`.
- Für Tekk-Maschine, Barden Beats, Bard Hero: im Tasten-Eingang vor die Menü-Bedienung setzen, „seite“ an die
  Hotkey-Auswertung der zuletzt offenen Hauptansicht geben, ohne deren Bild neu zu zeichnen.

## Beispiele je Oberfläche

- **pygame**: `beispiel_app.py` – `leiste_zeichnen`, `midiweg_zeichnen`, `check_zeichnen`, `karte()` mit Grund-Karte,
  Menü mit Auftritts-Zeile und MIDI-Weg-Zeilen (`python3 beispiel_app.py --headless 2` läuft ohne Bildschirm).
- **Tk**: ZynSimple `zynsimple/leiste.py` (Leiste), `zynsimple/midiweg_seite.py` (MIDI-Weg),
  `zynsimple/buehnencheck_seite.py` (Bühnen-Check), `zynsimple/tastenlicht.py` → `karte_seite()` (Grund-Karte).
  Regel: Daten im Hintergrund holen (`hintergrund.ausfuehren`), im Tk-Takt nur zeichnen, wenn sich die Signatur ändert.
- **HTML** (Barden Beats, Zentrale): Python-Seite liefert JSON (`midiweg.bild_daten`, `midiweg.zeilen`,
  `BuehnenCheck.punkte/urteil`), die Seite zeichnet daraus ein SVG – Vorlage: Zentrale `dj/zentrale.py`
  (`midiweg_stand`, `midiweg_befehl`, `/api/midiweg`) und `dj/www/zentrale.html` (`mwSvg`, `mwLaden`).

## Der MIDI-Verteiler (unverändert, Standard AUS)

- Dienst `zyngemeinsam-midi.service` (`python3 -m zyngemeinsam.midi dienst`); an/aus in ZynSimple → Einstellungen →
  Geräte → „Gemeinsamer MIDI-Verteiler“ oder Zentrale → 🎹 MIDI-Verteiler. Er liest seine Thru-Wege jetzt aus dem MIDI-Weg.
- Er ist der **einzige Leser** der DIN-Buchse; Zynthian bekommt sie über denselben `ttymidi` an einer Pseudo-Buchse.
  Läuft eine App, die die Buchse selbst liest, gibt er sie frei; öffnet ein anderes Programm sie, tritt er zurück.
- Fällt er aus: `ExecStopPost` startet ttymidi wieder, die Wache schaltet nach 20 s ganz auf den alten Weg zurück.
- Stand jede Sekunde in `/tmp/zyngemeinsam-midi.json` (`midi.stand_lesen()`), Befehle:
  `python3 -m zyngemeinsam.midi stand | schalten an|aus | senden din 903c64 | lauschen`.

## Tests

`tests/gemeinsam_test.py` (Installation in zwei Python-Welten, API 1), `tests/gemeinsam_midi_test.py` (Verteiler),
`tests/probe_test.py` (Probe mitschreiben: Urteile mit Attrappen, Grenzen, Zufallsdaten),
`tests/gemeinsam2_test.py` (API 2: MIDI-Weg, Leiste, Auftritt, Bühnen-Check, Grund-Karte, Teil-/Git-/Bibliotheks-Update,
zg_laden, DinLeser, DJ-Pult ein Leser). Die Tests einer App können `gemeinsam2_test.py` aus ihrer Ersatzkopie mitlaufen lassen.
