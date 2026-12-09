# Aufbau des Ordners `zynsimple/`

Die Mischpult-Oberfläche ist **eine** Klasse, `zynsimple_screen` in `screen.py`. Sie erbt ihre Seiten und die
Tasten-Bedienung aus **Bausteinen** (Mixins), je Zuständigkeit ein Modul. Jede Methode bekommt `self` = die
Oberfläche, alle teilen denselben Zustand (`self.mode`, `self.canvas`, `self.hits` …) und laufen im Tk-Hauptfaden:
nichts darin darf blockieren (Langes über `hintergrund.ausfuehren`, geprüft von `tests/blockier_pruefung.py`).

Neue Seite: eigenes Modul mit einer Klasse `…Baustein`, in `screen.py` importieren und in die Basisklassen von
`zynsimple_screen` eintragen (vor `zynthian_gui_base`). Namen bleiben eindeutig – zwei Bausteine dürfen keine
Methode gleichen Namens haben.

## Oberfläche (Bausteine von `zynsimple_screen`)

| Datei | Inhalt |
|---|---|
| `screen.py` | Aufbau (`__init__`), Lebenszyklus (`show`, `hide`, `build_view`), der Takt `tick`, Grundlagen (`_geom`, `_sel_strip` …), Fokus-Rahmen nach dem Zeichnen (`_mit_fokus`) |
| `zeichen.py` | Farben `P` (Glut, ohne Blau), `KIND_COL`, `FLOOR`, `_mix`; Zeichen-Helfer `rrect`, `_button`, `_tbtn`, `_anchor`, `_show_tip`, `_clip_text`, `_flash` |
| `mischer.py` | Hauptansicht: Kanalzüge, LIVE-Leiste, untere Leiste, Ton-Anzeige, Systemlast, Signaturen/Teil-Neuzeichnen, `update_dynamic` |
| `beruehrung.py` | Touch: `on_press`, langer Druck, `on_release`, Ziehen, Tap-Tempo |
| `tasten_eingabe.py` | Zynthian-Tasten und Drehregler: `zynpot_cb`, Kombis/Hotkeys (`kombi_aktion`, `kombi_drehen`), `switch`/`_switch_roh`, CTRL, BACK kurz/3 s, SEL, Pfeile, CUIA |
| `rec_halten.py` | REC 5 s halten = Aufnahme an/aus (Taste REC, ● REC-Knopf, Hotkey „Aufnahme“): `rec_halten_start/los/andere`, Fortschrittsring, `rec_led` – Logik aus `zyngemeinsam.tasten.HalteTaste` |
| `gesang_seite.py` | Seite „🎤 Gesang“ (Effekte · Tonart & Mikro), Tasten, Licht; die Logik (Tonart, Werte, Spur „Stimme“, Vorlagen) in `gesang.py`, der Ton in `klang/gesangkern.c` (eigenes JACK-Programm neben dem Klangkern) |
| `menue_weiche.py` | „Der Beat bleibt in der Hand“: in Menüs (`MENUE_MODI`) wirken Hotkeys und Regler 2–4 wie auf der letzten Seite (Mischer/Klangteppich) – `_menue_taste`, `_menue_regler`, `karte_menue()`, Tastenkarte im Bild, Tasten-Echo |
| `tastenlicht.py` | Tastenlicht: Rolle und LED-Nummer je Taste, `_hook_leds`, `paint_leds` (einzige Stelle, die die LEDs setzt), Ruhe-Licht |
| `fokus.py` | Bedienung der Seiten mit Regler/Pfeilen: Fokus-Rahmen, Blättern, beschleunigtes Rollen |
| `effekte.py` | XY-Feld, große Effekt-Ansicht, Effekt-/Synth-Auswahl, Effekt-Regler/Pegel-Seite, Tempo-Sync |
| `spuren.py` | Spur-Seite, „＋ Neue Spur“, Umbenennen, `_run_track` |
| `werkzeuge.py` | Auto-Gain, Stimmgerät, Looper |
| `leiste.py` | „Was spielt gerade“-Leiste oben im Mischer (Daten: `zyngemeinsam.zustand`), Schloss = Auftritts-Modus |
| `midiweg_seite.py` | Seite „MIDI-Weg“ (PAD): Geräte, Ziele, Linien, Lämpchen aus `zyngemeinsam.midiweg.bild_daten`; spiegelt Thru/Takt in die Mischpult-Einstellungen |
| `buehnencheck_seite.py` | Seite „Bühnen-Check“ (PAD zweimal): `zyngemeinsam.buehne.BuehnenCheck` mit dem DIN-Ausgang des Mischpults |
| `mehr.py` | ⋯-Seite, „⇄ Apps“ (Programmwechsel, Auftritts-Modus, Dauertest), „Neues Instrument eingesteckt“ |
| `wlan_seite.py` | 📶 WLAN (Einstellungen → System): Liste der Netze, Bildschirm-Tastatur fürs Passwort, Tastenlicht dort; die Logik liegt in `dj/wlan.py` (Verwalter im Hintergrund-Faden), die Tastatur in `dj/bildtastatur.py` (gemeinsam mit dem DJ-Pult, `dj/wlan_dj.py`) |
| `einstellungen.py` | Einstellungs-Seiten (`SET_PAGES`, `_set_action`, Auswahl-Liste), `_hinten` |
| `stick.py` | Stick-Browser (USB-Stick/SD-Karte) und 💾 Speicher-Seite |
| `playlists.py` | ♫ Playlist abspielen: Übergabe ans DJ-Pult (Auto-DJ) |
| `tastenseiten.py` | Keytar anlernen, Tasten belegen, Hotkeys |
| `hilfe.py` | Hilfe-Ansicht und Tastenbild |
| `ruhebild.py` | Start-Logo, Update-/Fortschritts-Bild, Ruhebild mit Teich, Nacht-Analyse |

## Übriges

| Datei | Inhalt |
|---|---|
| `__init__.py` | Einhängen in die Zynthian-Oberfläche (über `zynsimple_boot.py`), Start, Umleitung auf das Mischpult |
| `core.py` | Brücke zwischen Oberfläche/Handy und Zynthian (Zustand, Aktionen) |
| `perform.py` | Live-Funktionen: Tiefe-Makro, Live-Regler, Szenen mit Überblenden, Echo-Wurf, Panik, XY |
| `extras.py` | Auto-Speichern, Effekt-Regler, Delay im Takt, Freeze, Fußschalter, Handpan-/Synth-Vorlagen |
| `tracks.py` | Spuren anlegen, löschen (mit Rückgängig), verdoppeln |
| `helfer.py` | Auto-Gain, Limiter, Tonart/Stimmgerät, Set-Aufnahme, Looper, Sicherung |
| `settings.py` | Einstellungs-Liste für Touchscreen und Handy |
| `theme.py`, `leds.py` | Farbschema „Glut“ für die Zynthian-Oberfläche und die Grundfarben der Tasten-LEDs |
| `takt.py` | gemeinsamer Takt (MIDI-Clock) |
| `geraete.py` | MIDI-Geräte (BeatStep Pro, Keytar …) und Ton-Anzeige |
| `auftritt.py` | Auftritts-Modus (Schalter fürs ganze Gerät) und Check |
| `dauertest.py` | Dauertest-Vertrag im Mischpult |
| `waechter.py` | Hänger-Wächter |
| `hintergrund.py` | Arbeit außerhalb des Tk-Fadens (`ausfuehren`) |
| `fortschritt.py` | gemeinsamer Fortschritt für Updates, Installationen, Import |
| `updater.py` | Updates von GitHub |
| `dj.py`, `spiel.py`, `imres.py` | DJ-Pult, eigene Apps (Bard Hero, Tekk-Maschine), Barden Beats |
| `gans.py`, `bootbild.py` | Nacht-Bild (Gans) und Startbild |
| `sicher.py` | Weiterleitung auf `dj/sicher_schreiben.py` |
| `web.py` | Handy-Seite (Port 8090) |

`install.sh` kopiert den ganzen Ordner (`cp -r zynsimple`) und übersetzt ihn vorab (`compileall`); neue Module
brauchen dort keinen Eintrag.
