# zyngemeinsam – die gemeinsame Bibliothek aller Zynthian-Apps

Eine Stelle für alles, was jede App braucht: MIDI (DIN-Buchse, USB, Thru, Kanäle), Bluetooth, Tasten und LEDs,
Updates, Einstellungen und den Bühnen-Check. Ein Fix hier wirkt sofort in jeder App.

Installiert wird sie von ZynSimple (`install.sh`) nach `/usr/local/lib/zyngemeinsam`; je eine Datei
`zyngemeinsam.pth` in den site-packages von **System-Python** (`/usr/bin/python3`) und **Zynthian-venv** macht
`import zyngemeinsam` überall möglich. Die Version steht in `zyngemeinsam/VERSION` (= ZynSimple-Version),
die Schnittstelle hat eine eigene Nummer: `zyngemeinsam.API_VERSION` (heute 1).

| Modul | Wofür |
|---|---|
| `einstellungen` | JSON atomar lesen/schreiben (`.bak`, Sperre), `Einstellungen(pfad, standard, migration)` |
| `kanaele` | MIDI-Kanal-Einstellungen für alle Apps (`midi.json`): Thru an/aus, Kanal rein/raus, Eingang je Quelle; `zeilen()` = fertige Menüzeilen |
| `midi` | `Anmeldung` beim MIDI-Verteiler, `Zerleger`, `thru_umschreiben`, `din_baud_einstellen` (die **eine** Stelle für die DIN-Geschwindigkeit), Dienst `zyngemeinsam-midi` |
| `bluetooth` | Musik zusätzlich über Bluetooth: `stand()`, `suchen()`, `verbinden(mac)`, `im_hintergrund(fertig, befehl …)` |
| `tasten` | Tasten-Helfer (`python3 -m zyngemeinsam.tasten --app … --led …`), `Licht` (LEDs aus `karte()`), Farben `GLUT`, `GOLD`, `GRUEN` … |
| `update` | Updater-Kern: `App(…)`, `pruefen`, `Updater`, `bestand`, `aufraeumen` |
| `buehne` | Bühnen-Check: `midi_von`, `testnote`, `clock_da`, `xruns`, `cpu`, `updates_sperren` / `updates_gesperrt` |

## Neue App an zyngemeinsam anschließen (Kurz-Anleitung)

1. **Rückfall zuerst** – die App muss auch ohne Bibliothek laufen:
   ```python
   try:
       import zyngemeinsam
       if not zyngemeinsam.passt(1):
           raise ImportError
       from zyngemeinsam import midi, kanaele, tasten, update
   except ImportError:
       zyngemeinsam = None          # → eigene, bisherige Logik
   ```
2. **Tasten-Helfer** im `sitzung.sh` starten (Python der Zynthian-Oberfläche):
   `python3 -m zyngemeinsam.tasten --app /tmp/<app>-ui.sock --led /tmp/<app>-tasten.sock --name <app> --dienst <dienst>`
   – die App bekommt `T NAME 1|0 zeit`, `D nr schritte`, `T BACK_LANG 1`; BACK 10 s = Notausgang.
3. **LEDs** nur aus `karte()`: `licht = tasten.Licht(LED_SOCK)` und in jeder Runde `licht.karte(karte())`.
   Blau wird nie gesendet; Helligkeit `licht.hell`.
4. **MIDI** über den Verteiler: `a = midi.Anmeldung("<app>", quellen=["din", "usb:*"], arten=["kanal", "takt"])`,
   dann `a.holen()` (nie blockierend, `a.fd()` für select) und `a.senden("din", bytes)`.
   Liest die App die DIN-Buchse **nicht mehr selbst**, mit `uebernimmt_din=True` anmelden – dann behält der Verteiler sie.
   Ist der Verteiler aus (`midi.stand_lesen()` ist None), den eigenen Weg nehmen – und für die Buchse
   `midi.din_baud_einstellen(fd)` benutzen (nie selbst stty/38400).
5. **Menü**: `kanaele.zeilen()` 1:1 in die flache Liste übernehmen, antippen/drehen = `kanaele.weiter(schluessel, ±1)`.
6. **Update**: `update.App(name, repo, hier, daten, hauptdatei, dienst)`, `update.pruefen(app)` im Hintergrund,
   `update.Updater(app).starten(version)`. Auftritts-Modus und „Updates für heute sperren“ gelten von selbst.
7. **Einstellungen**: `einstellungen.Einstellungen(<daten>/einstellungen.json, STANDARD, migration={...})`.

Ein lauffähiges Gerüst mit allem: `beispiel_app.py` (`python3 beispiel_app.py --headless 2` läuft ohne Bildschirm).

## Der MIDI-Verteiler

- Dienst `zyngemeinsam-midi.service` (`python3 -m zyngemeinsam.midi dienst`), Standard **aus**; an/aus in
  ZynSimple → Einstellungen → Geräte → „Gemeinsamer MIDI-Verteiler“ oder in der Zentrale → Stabilität.
- Er ist der **einzige Leser** der DIN-Buchse. Zynthian bekommt sie über denselben `ttymidi` wie bisher, nur an einer
  Pseudo-Buchse. Thru (DIN → DIN und weitere Regeln aus `midi.json`) passiert sofort beim Lesen.
- Läuft eine App, die die Buchse noch selbst liest (Tekk-Maschine, Barden Beats, DJ-Pult), gibt er sie frei.
  Öffnet irgendein anderes Programm die Buchse, tritt er sofort zurück. Nie zwei Leser.
- Fällt er aus: `ExecStopPost` startet ttymidi wieder, und die Wache schaltet nach 20 s ganz auf den alten Weg zurück
  (`/run/zyngemeinsam-midi.rueckfall`).
- Stand jede Sekunde in `/tmp/zyngemeinsam-midi.json` (`midi.stand_lesen()`), Befehle:
  `python3 -m zyngemeinsam.midi stand | schalten an|aus | senden din 903c64 | lauschen`.
- Transport: Unix-Datagramme (`/tmp/zyngemeinsam-midi.sock`), Nachricht `M <quelle> <zeit> <hex>`. Gemessen mit
  einer Attrappen-Buchse: unter 0,3 ms im Median von der Buchse bis in die App.
