# ZynSimple

Einfache Mischer-Ansicht für den **Zynthian** (V5, ZynthianOS Oram & Vangelis) – auf dem Touchscreen und am Handy.

- Großer Mischer mit Pegelanzeige, Mute/Solo, Presets, Effekte an/aus
- Effekt-Regler, Delay im Takt (TR-8S-Clock), Freeze, Fußschalter
- Handpan-Vorlage per Knopfdruck, automatisches Speichern
- 🎤 Gesang: Mikrofon live mit Autotune (0–100 %), Harmonie passend zur Tonart, Talk Box, Vocoder und 11 weiteren Effekten; die Tonart kommt von der Handpan oder wird fest gewählt; läuft gleichzeitig mit Klangteppich, Handpan und Synths
- Klangteppich (ZS3 oder ≈ KLANG): Hintergrundklänge zur Handpan – 64 Instrumente (meist echte Aufnahmen), Vibes und Geräusche in 8 Richtungen, Würfel, Morph-Feld, das die Handpan lenkt, Steuerung nur mit Handpan-Gesten; folgt dem Takt der TR-8S, dem getippten oder dem aus dem Handpan-Spiel erkannten Tempo (Raster bis 16 Takte)
- Tasten-LEDs ohne Blau, Barden Beats direkt erreichbar
- Hilfe auf Knopfdruck (?), leerer Start mit Vorschlägen, Auto-Gain, Stimmgerät, Looper, Set-Aufnahme, Sicherung
- DJ-Pult: Mixxx im Vollbild mit dem DDJ-200 und den Zynthian-Reglern, TR-8S im Takt, Musik per WLAN („MUSIK gekauft“), alle Titel gleich laut (EBU R128) mit Pegel-Schutz
- Hauptspeicher: ein Stick, eine Festplatte oder SSD als Speicher-Erweiterung (Musik, Stems, Aufnahmen, Sicherungen) – einrichten, auf ein anderes Laufwerk umziehen, Sticks übernehmen und formatieren in der Zentrale
- Fernzugriff: die Zentrale auch von unterwegs (Tailscale Funnel), mit eigener Anmeldung (E-Mail + Passwort) – einrichten in der Zentrale → Fernzugriff
- DJ + Instrumente: Mixxx als Kanal im Mischer, Instrumente und Looper laufen daneben; gemeinsamer Takt (auch mit der TR-8S als Taktgeber)
- Looper im Takt (1/2/4 Takte, mehrere Loops), Auftritts-Stand, Startmodus, Strom-Warnung, Musik am Handy suchen und laden
- Bard Hero: Rhythmusspiel mit der Keytar – 13 eigene Lieder, zu zweit, Mikrofon, Beamer
- Musik zusätzlich über Bluetooth (Lautsprecher, Anlage) – am Gerät unter 🎧 Bluetooth (Mischpult: Einstellungen → System, DJ-Pult: ☰ → SYSTEM) und in der Zentrale
- „Was spielt gerade“-Leiste oben (Takt-Quelle, Handpan → Streichfett, Ton, CPU, Auftritts-Modus), MIDI-Weg als Bild (PAD) und Bühnen-Check, der die ganze Kette echt prüft (PAD zweimal) – auch in der Zentrale
- **Probe mitschreiben** (MIDI-Weg, ⇄ Apps, PAD dreimal, Zentrale): schreibt bei einer echten Probe mit, was gespielt und weitergeleitet wird, und zeigt danach ohne Internet je Kettenglied ein Urteil mit „Wahrscheinliche Ursache / Was tun“; der Bericht `probe-<Datum>.txt` geht mit „Alle Meldungen senden“ ins Diagnose-Repository; seit 11.65 mit einer Klartext-Zeile je weiterem Programm (Tekk-Maschine ab 1.36, Barden Beats ab 1.27 schreiben mit)
- Handpan-Audio sichtbar: „Audio Handpan: −xx dB“ roh an der Buchse (MIDI-Weg, Bühnen-Check), Seite „Eingang Handpan“ mit Soundkarten-Eingang (Eingangswahl, Capture, Pegel) und einem Tipp „Eingang öffnen“
- 📲 Updates übers Handy: die Zentrale-App lädt vor (WLAN oder Mobilfunk) und bringt sie übers eigene WLAN aufs Gerät – der Zynthian braucht kein Internet
- 📡 Eigenes WLAN „Zynthian“ (10.42.0.1) für Orte ohne WLAN/Internet: aus · automatisch · immer an · + Internet teilen, USB-WLAN-Stick für beides zugleich, QR-Codes und Adressen im Mischpult, Zentrale sucht den Zynthian am Handy selbst
- Gemeinsame Bibliothek „zyngemeinsam“ (API 2) für alle eigenen Zynthian-Apps: ein MIDI-Weg (`midi-weg.json`), Leiste, Auftritts-Modus, Bühnen-Check, Grund-Karte der Tasten, Updates (ZIP, sparsam, Git), WLAN/LAN, Bluetooth, MIDI-Verteiler – siehe [gemeinsam/LIESMICH.md](gemeinsam/LIESMICH.md)
- **ADMIN + REC** = Aufnahme nur nach **5 s Halten** (Mischpult, DJ-Pult, Handy-Seite; Antippen im Mischpult = Freeze) – gemeinsame Regel aller Apps (`tasten.HalteTaste`, Bibliothek 2.1)
- Der Beat bleibt in der Hand: ist ein Menü offen, wirken alle Hotkeys und Regler 2–4 wie auf der letzten Seite – nur Pfeile, SEL, BACK, MENU und Regler 1 bedienen das Menü (Mischpult und DJ-Pult; `tasten.MenueWeiche`, Bibliothek 2.2). Im DJ-Menü oben die „Was spielt gerade“-Leiste und je laufendem Deck ein Balken mit Restzeit, der kurz vor dem Ende rot blinkt
- Updates mit einem Tipp – direkt von hier

## Installieren (per SSH auf dem Zynthian, mit Internet)

```
curl -sL https://github.com/gansklebrig/zynsimple/archive/refs/heads/main.tar.gz | tar xz -C /root && bash /root/zynsimple-main/install.sh
```

Danach am Handy: `http://<IP-des-Zynthian>:8090`

Ausführliche Anleitung: [ANLEITUNG.md](ANLEITUNG.md)

Der Zynthian-Code selbst wird nicht verändert. Entfernen: `bash /zynthian/zynthian-my-data/zynsimple/uninstall.sh`
