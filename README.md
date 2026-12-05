# ZynSimple

Einfache Mischer-Ansicht für den **Zynthian** (V5, ZynthianOS Oram & Vangelis) – auf dem Touchscreen und am Handy.

- Großer Mischer mit Pegelanzeige, Mute/Solo, Presets, Effekte an/aus
- Effekt-Regler, Delay im Takt (TR-8S-Clock), Freeze, Fußschalter
- Handpan-Vorlage per Knopfdruck, automatisches Speichern
- Klangteppich (ZS3 oder ≈ KLANG): Hintergrundklänge zur Handpan – 64 Instrumente (meist echte Aufnahmen), Vibes und Geräusche in 8 Richtungen, Würfel, Morph-Feld, das die Handpan lenkt, Steuerung nur mit Handpan-Gesten
- Tasten-LEDs ohne Blau, Barden Beats direkt erreichbar
- Hilfe auf Knopfdruck (?), leerer Start mit Vorschlägen, Auto-Gain, Stimmgerät, Looper, Set-Aufnahme, Sicherung
- DJ-Pult: Mixxx im Vollbild mit dem DDJ-200 und den Zynthian-Reglern, TR-8S im Takt, Musik per WLAN („MUSIK gekauft“), alle Titel gleich laut (EBU R128) mit Pegel-Schutz
- Hauptspeicher: ein Stick, eine Festplatte oder SSD als Speicher-Erweiterung (Musik, Stems, Aufnahmen, Sicherungen) – einrichten, auf ein anderes Laufwerk umziehen, Sticks übernehmen und formatieren in der Zentrale
- Fernzugriff: die Zentrale auch von unterwegs (Tailscale Funnel), mit eigener Anmeldung (E-Mail + Passwort) – einrichten in der Zentrale → Fernzugriff
- DJ + Instrumente: Mixxx als Kanal im Mischer, Instrumente und Looper laufen daneben; gemeinsamer Takt (auch mit der TR-8S als Taktgeber)
- Looper im Takt (1/2/4 Takte, mehrere Loops), Auftritts-Stand, Startmodus, Strom-Warnung, Musik am Handy suchen und laden
- Bard Hero: Rhythmusspiel mit der Keytar – 13 eigene Lieder, zu zweit, Mikrofon, Beamer
- Musik zusätzlich über Bluetooth (Lautsprecher, Anlage) – am Gerät unter 🎧 Bluetooth (Mischpult: Einstellungen → System, DJ-Pult: ☰ → SYSTEM) und in der Zentrale
- Gemeinsame Bibliothek „zyngemeinsam“ für alle eigenen Zynthian-Apps (MIDI-Verteiler, Kanäle, Bluetooth, Tasten/LEDs, Updates, Bühnen-Check) – siehe [gemeinsam/LIESMICH.md](gemeinsam/LIESMICH.md)
- Updates mit einem Tipp – direkt von hier

## Installieren (per SSH auf dem Zynthian, mit Internet)

```
curl -sL https://github.com/gansklebrig/zynsimple/archive/refs/heads/main.tar.gz | tar xz -C /root && bash /root/zynsimple-main/install.sh
```

Danach am Handy: `http://<IP-des-Zynthian>:8090`

Ausführliche Anleitung: [ANLEITUNG.md](ANLEITUNG.md)

Der Zynthian-Code selbst wird nicht verändert. Entfernen: `bash /zynthian/zynthian-my-data/zynsimple/uninstall.sh`
