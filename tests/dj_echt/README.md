# Prüfstand: DJ-Pult mit echtem Mixxx, ohne Zynthian

`start.sh <Musik-Ordner> [ddj]` startet die richtige Sitzung (Helfer, Leiste, Knopf, Menü, Mixxx 2.6) auf einem nachgestellten
800 × 480-Bildschirm mit JACK-Dummy, falschen Tasten und falschem MIDI. `bedienen.py` drückt Tasten, dreht Regler, liest und setzt
jeden Mixxx-Wert, macht Bildschirmfotos und nimmt den Ton auf. `musik.py` erzeugt Testmusik (Stems, lange Namen, Umlaute, kaputte
Dateien). `stopp.sh` beendet Mixxx mit demselben `mixxx_quit` wie das Gerät. Nur in einem Wegwerf-Rechner benutzen.

    from bedienen import *
    tipp("PLAY"); halt("ALT"); dreh(3, 5); los("ALT"); print(w("[Channel1]", "bpm")); bild("a"); aufnehmen("ton", 3)

Umgebung: `ZSECHT_TON_AB=20` (Soundkarte kommt erst nach 20 s) · `ZSECHT_HANDPAN=1` (Handpan-Eingang an).

## Was der Prüfstand über Mixxx gezeigt hat (steht in keiner Anleitung)

- `loaded_effect` lädt erst im Oberflächen-Faden und setzt dabei alle Parameter zurück (Echo/Hall: Send = 0). Erst danach einstellen.
- Effekt-Einheiten starten eingeschaltet mit Mix 1,0.
- `[ChannelN],orientation` merkt sich Mixxx. Stehen Deck 1 und 2 auf „Mitte“, nimmt der Auto-DJ die Decks 3 und 4.
- `[AuxiliaryN],input_configured` wird erst nach `init()` der Belegung 1 → darauf verbinden, nicht einmal nachsehen.
- `rate` läuft ab Werk andersherum (`rate_dir` = −1): positiv = langsamer.
- `bpm_tap` überschreibt das Tempo in der Bibliothek, `tempo_tap` nur das gespielte.
- soundconfig.xml: Der Hauptausgang heißt „Master“. Mixxx schreibt die Datei nach jedem Start neu.
- Das Suchfeld ergänzt aus dem Verlauf; Escape verlässt es und rechnet die Suche sofort. `[Library],focused_widget` wird erst gesetzt,
  wenn der Bereich wirklich die Tastatur hat.
- `header_state_pb`: Es zählt die Reihenfolge der Einträge, nicht Feld 4. Fehlende Spalten zeigt Mixxx immer.
- Neben dem Hauptfenster gibt es winzige Fenster mit demselben Namen (6 × 110). Das Hauptfenster heißt beim Spielen nach dem Titel.
- Beenden mit laufendem Deck fragt nach, vorgewählt ist „Nein“.
