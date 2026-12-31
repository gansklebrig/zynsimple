# ZynSimple – einfacher Mischer für den Zynthian

ZynSimple legt über den Zynthian eine aufgeräumte Mischer-Ansicht:

- **auf dem Zynthian-Touchscreen** als neuer Startbildschirm
- **auf Handy oder Tablet** im Browser (gleiches WLAN)

Pro Instrument (jede Kette im Zynthian) siehst du:

| Element | Funktion |
|---|---|
| Name | Name der Kette, z. B. „Audio In 1+2“ |
| ‹ Preset › | Sound weiterschalten (nur bei Synth-Ketten im Zynthian) |
| Pegelanzeige | Grün = gut, Gelb = laut, Rot = zu laut |
| Fader | Lautstärke, oben = 0 dB (Web: Doppeltippen springt auf 0 dB) |
| Effekt-Tasten | Hall, Delay usw. an/aus (grün = an) |
| M / S | Stumm / Solo |

Ganz rechts steht immer **Summe** (Hauptausgang).

Der Zynthian-Code wird **nicht verändert**. Updates überschreiben also nichts,
und mit dem Deinstallieren ist alles wieder wie vorher.

---

## Installation (einmalig, ca. 2 Minuten)

Du brauchst einen Rechner im selben Netz wie der Zynthian.

1. **Dateien auf den Zynthian kopieren** (am Rechner, im Ordner mit der ZIP-Datei):

   ```
   scp zynsimple.zip root@zynthian.local:/root/
   ```
   Passwort: `opensynth` (falls du es nicht geändert hast)

2. **Per SSH anmelden und installieren:**

   ```
   ssh root@zynthian.local
   cd /root && unzip -o zynsimple.zip && bash zynsimple/install.sh
   ```

3. Die Zynthian-Oberfläche startet neu. Danach siehst du den einfachen Mischer.
   Am Ende zeigt das Skript die Adresse für Handy/Tablet an, z. B.
   **http://zynthian.local:8090**

> Tipp: Auf dem Handy die Seite „Zum Startbildschirm hinzufügen“ – dann
> öffnet sie sich wie eine App im Vollbild.

---

## Bedienung am Zynthian

**Oben: die „Was spielt gerade“-Leiste** (in jedem Programm gleich): ▶/■ · Tempo · Takt-Quelle als Wort und Farbe
(„TR-8S · Takt kommt“ grün, „TR-8S? · kein Takt!“ rot, „App führt“) · Handpan → Streichfett als zwei Lämpchen · Tonart ·
Ton-Pegel (fällt der Ton aus: das ganze Feld rot „KEIN TON“) · CPU/°C · 🔒 Auftritts-Modus · ⋯.
Antippen: Takt oder Handpan → **MIDI-Weg** · Ton oder CPU → **Bühnen-Check** · 🔒 = Auftritts-Modus · ⋯ = Mehr.

**Touch:** Fader ziehen, Tasten tippen, langer Druck auf M, S, ❄ … erklärt sie. Unten: ◀ ▶ blättern (mehr Kanäle als
aufs Display passen), Szenen 1–4 (tippen = laden, lang = speichern), Überblenden, TAP (Tempo), ● REC (Set aufnehmen: **ADMIN-Taste halten und den Finger 5 s auf ● REC lassen**),
**⇄ Apps** (DJ-Pult, Barden Beats, Bard Hero, Tekk-Maschine, Auftritts-Modus, Bühnen-Check, **Probe mitschreiben**), 🔒 Auftritt, ⋯ Mehr.

**Tasten** (so sitzen sie am V5; das Tastenbild steht unter ⋯ → ? Hilfe):

| Taste | im Mischpult |
|---|---|
| MENU (Aufdruck „OPT / ADMIN“, oben links) | ⋯ Mehr (Einstellungen, Speicher, Hilfe …) · in Menüs: schließt das Menü · mit REC zusammen 5 s halten = Aufnahme |
| MIXER | alle Effekte · in Menüs: nur halten + Taste (antippen tut dort nichts) |
| CTRL | ⇄ Apps (Programme wählen; gestartet wird erst mit Tipp oder SEL) |
| ZS3 | ≈ Klangteppich |
| PAD | **MIDI-Weg** · nochmal PAD = **Bühnen-Check** · nochmal PAD = **Probe-Bericht** (PLAY = Probe mitschreiben an/aus) |
| ALT halten | F1–F4 = Szenen |
| F1–F4 | Effekte des gewählten Kanals an/aus |
| TEMPO | Tap-Tempo |
| STOP | Panik (überall, auch in Menüs) |
| REC | antippen = ❄ Freeze an/aus · **ADMIN + REC zusammen 5 s halten = Aufnahme an/aus** (Ring im Bild, REC-Licht füllt sich); REC allein nimmt nie auf |
| PLAY | ↯ Echo-Wurf (auf dem gewählten Kanal – siehe „Gemeinsame Grund-Karte“) |
| ◀ ▶ | Kanal wählen · ▲ ▼ Tiefe des gewählten Kanals |
| SEL | Kanal stumm · doppelt tippen = Solo |
| Drehregler 1–4 | die vier LIVE-Regler rechts |
| BACK | eine Ebene zurück · 3 s halten = System-Menü · 10 s halten = Notausgang ins Mischpult |

In Menüs, Listen und Einstellungen: **Regler 1** oder Pfeile wählen, SEL oder Regler 1 drücken tippt an, BACK zurück, MENU
schließt – **alle anderen Tasten und Regler 2–4 wirken weiter wie auf der letzten Seite** (siehe „Neu in Version 11.01“). Die frühere Belegung mit
SELECT/SNAPSHOT/LAYER und der „Profi-Mischer“ gibt es nicht mehr – die klassische Zynthian-Oberfläche bleibt ausgeblendet,
„Menü“ öffnet ⋯ Mehr statt des Zynthian-Hauptmenüs.

## Neu in Version 11.88 – der Ton steht nicht mehr sekundenlang

Aus den Dauertests vom 30. und 31. Dezember mit 11.87 (zusammen 14,4 Stunden): 16-mal stand der Ton, vorher 23-mal in 14,5 Stunden.
11.87 hatte also nur einen Teil behoben.

- **Fehler im Sequencer des Zynthian abgefangen:** Er kann seine eigene Sperre festhalten und wartet dann im Ton-Takt auf sich selbst.
  ZynSimple merkt das jetzt nach 0,3 Sekunden und löst sie – ohne Neustart. Im Nachbau mit dem echten Sequencer sah der Stillstand genauso
  aus wie im Protokoll. Ob das am Gerät jedes Mal der Grund war, zeigt der nächste Dauertest: Dort steht dann „TON hing im Sequencer“.
- **Mischpult manchmal ohne Spuren:** Der Klangteppich konnte seine Spur anlegen, während der Zynthian noch den letzten Stand lud. Das Laden
  brach dann ab. Eigene Spuren warten jetzt, bis er fertig ist, und Spuren entstehen immer nacheinander.
- **Ton-Wache:** nennt jetzt den genauen Ton-Anschluss, der hängt (vorher nannte sie einen Unbeteiligten), sieht nach einem Eingriff schon
  nach 20 Sekunden wieder nach und macht nach vielen Eingriffen nur noch 10 Minuten Pause statt einer Stunde.

## Neu in Version 11.87 – das Mischpult hält den Ton nicht mehr an

Aus den Dauertests vom 26. und 29. Dezember (zusammen 14,5 Stunden): 23-mal stand der Ton, fast immer in den ersten Sekunden nach dem
Start des Mischpults. Die Ton-Wache startete es dann neu, dreimal kam es danach nicht mehr hoch.

- **Ursache gefunden:** Der MIDI-Mithörer des Mischpults arbeitete in Python mitten im Ton-Takt. Hatte das Mischpult beim Hochfahren viel zu
  tun, wartete der Ton-Server auf ihn – und mit ihm der Ton des ganzen Geräts. Dieser Teil läuft jetzt in C und wartet auf niemanden.
- **Handpan und Keytar werden im Mischpult wieder gehört:** Derselbe Mithörer fiel bei der ersten MIDI-Nachricht aus. Davon hingen ab:
  Klangteppich und Begleitung nach der Handpan, Tonart für den Gesang, Kanal anlernen, die MIDI-Lämpchen und „Handpan-Töne weitergeben an“.
- **Stimmgerät:** bekam bei der üblichen Einstellung zu wenig Ton zum Messen und zeigte nichts an. Es misst wieder.
- **Ton-Wache:** startet das Mischpult erst, wenn der Ton wirklich läuft, und schreibt auf, welches Programm hing.
- **Aussetzer werden wieder gezählt:** Für das Mischpult stand im Protokoll immer 0. Im nächsten Dauertest können dort also Zahlen stehen,
  ohne dass etwas schlechter geworden ist.

## Neu in Version 11.86 – kommt der Ton nicht von selbst zurück, holt ihn die Wache

Dauertest 25./26. Dezember, 8 Stunden: kein Absturz mehr. Einmal blieb aber die Soundkarte nach einem Aussetzer ganz stehen –
Barden Beats war rund eine Minute ohne sauberen Ton, die Tekk-Maschine danach 16 Sekunden stumm.

- **Ton-Wache:** Läuft die Soundkarte 5 Sekunden lang gar nicht, startet das Gerät den Ton-Server selbst neu. Bei einzelnen
  Aussetzern passiert nichts. Die Tekk-Maschine spielt danach von selbst weiter, in Barden Beats lädt die Seite neu, das
  Mischpult sichert vorher seinen Stand und startet neu. Im Protokoll der Wache steht dann „TON steht …“.

## Neu in Version 11.85 – kein Neustart des Mischpults mehr aus heiterem Himmel, DJ-Pult startet gleichmäßiger

Aus dem Dauertest vom 25. Dezember:

- **Absturz des Mischpults behoben.** Mehrere Programmteile fragten den Ton-Server gleichzeitig über dieselbe Leitung und
  bekamen die Antwort des anderen. Jetzt stellen sie sich an. (Die Abstürze, die 11.84 beheben sollte, hatten diese Ursache.)
- **DJ-Pult:** Beim Start wird nur noch geschrieben, was sich geändert hat (Kisten, Belegungen, Ansicht). Ist die
  Speicherkarte gerade zäh, dauerte die Einrichtung sonst bis zu 22 s statt unter 1 s.
- **Protokoll:** Schreibt die Speicherkarte zäh, steht in der Wache `karte_zaeh=…ms`. Das `stau=…` aus 11.84 blieb am Gerät leer.

## Neu in Version 11.84 – Mischpult hängt nicht mehr, Wechsel ins DJ-Pult schneller

Aus den Dauertests vom 22. bis 24. Dezember:

- **Hänger beim Umbenennen einer Spur (und anderen Fenstern) behoben.** Zwei Programmteile warteten gegenseitig aufeinander.
- **Gespeicherter Stand galt einmal als kaputt**, obwohl er in Ordnung war: Zwei Programmteile lasen ihn gleichzeitig.
- **Effekt oder Synth laden bleibt nicht mehr stecken.** Nach einem Fehler beim Verkabeln blieb eine Sperre liegen – ab da
  blieben neue Klänge stumm, und das Mischpult ließ sich nur noch hart beenden.
- **Wechsel ins DJ-Pult:** kein Warten mehr auf einen hängenden Ton-Server (war zweimal rund 100 s) und auf übrig gebliebene
  Klangerzeuger (war fünfmal 25 s).
- **Dauertest:** „Ton kam an: nein“ war oft ein Fehler des Tests, nicht des Mischpults – die Töne gingen an den falschen Anschluss.
- **Protokoll:** Wartet das Gerät spürbar auf die Speicherkarte, steht in der Wache jetzt `stau=…s`.

## Neu in Version 11.83 – DJ-Pult: Handpan sofort im Mix, Tempo-Regler richtig herum

- **Handpan-Eingang:** Ist er in ☰ „AN“, hört man die Handpan jetzt gleich nach dem Start. Bisher blieb sie stumm, bis man in der
  Handpan-Ebene F1 drückte – das Pult schaute nach dem Eingang, bevor Mixxx die Soundkarte geöffnet hatte.
- **Tempo-Regler (ALT + Regler 3/4): rechts = schneller.** Er lief andersherum. Der Schieber am DDJ bleibt, wie er ist.
- Titelliste: Die Tonart im gewählten Titel ist nicht mehr halb verdeckt, gespielte Titel sind etwas heller.

## Neu in Version 11.82 – DJ-Pult: große Prüfung im echten Mixxx, viele Fehler weg

Das DJ-Pult lief dafür komplett mit dem echten Mixxx 2.6: jede Taste, jeder Regler, der Ton mitgeschnitten und nachgemessen.

**Was vorher nicht ging und jetzt geht**
- **Pad-Effekte sind zu hören.** Echo, Hall, Eis, Weltraum, Wolke und Dub-Echo waren stumm (Mixxx stellt einen frisch
  geladenen Effekt auf null, wir drehten zu früh auf). Jetzt wirken alle 24 Pads deutlich, und zwei Klang-Pads gehen zugleich.
  „Gate“ hackt jetzt in Achteln, „Gate hart“ in Sechzehnteln, der Stotter läuft in Achteln, „Stotter schnell“ in
  Sechzehnteln, der Wirbel wird von Achteln an schneller.
- **Auto-DJ und Überblenden:** Nach einem Tipp auf „Kein Ton?“ tat Regler 2 „Überblenden A ⇄ B“ für immer nichts mehr, und der
  Auto-DJ spielte auf unsichtbaren Decks – man hörte Musik, sah sie nicht und konnte sie nicht anhalten. Behoben, auch für
  bestehende Einstellungen.
- **📁 Ordner, 🎯 Passt als Nächstes, Handy:** Es kommt immer der gewählte Titel ins Deck, auch bei einer riesigen Bibliothek und
  während Musik läuft – und das in 1–2 statt 4 Sekunden. Vorher ergänzte Mixxx das Suchfeld manchmal selbst (falscher Titel)
  oder nahm den Suchtext als Tastenkürzel (Deck B änderte sein Tempo, die Liste sprang auf „groß“).
- **Tempo tippen** ändert nur noch, wie schnell das Deck gerade läuft. Vorher überschrieb es das Tempo des Titels in der Bibliothek
  dauerhaft. Es zählt mit: „3 von 4“.
- **Eigene Ton-Einstellungen:** Handpan-Eingang und Bluetooth-Schalter wirken jetzt auch, wenn du in Mixxx schon einmal selbst die
  Soundkarte eingestellt hattest (vorher taten beide Schalter im DJ-Pult dann nichts).
- **Beenden, Neustart, Update:** Lief noch Musik, blieb Mixxx an einer unsichtbaren Rückfrage hängen und wurde nach 6 s hart
  beendet – Einstellungen und eine laufende Aufnahme gingen verloren. Jetzt endet es sauber in unter 1 s, die Aufnahme ist ganz.
- **ADMIN + REC:** Beim Loslassen geht kein Menü mehr auf.
- **STOP** beendet auch Pads, die über einen Hotkey gehalten werden. Effekte starten beim Einschalten immer aus.

**Neu**
- **USB-Stick neu einlesen, während Musik läuft:** Liegt in einem Deck ein Titel, liest Mixxx die neue Musik nebenbei ein, nichts
  bricht ab (geprüft mit 30 000 Titeln: keine Lücke im Ton). Nur wenn die Decks leer sind oder ein DDJ neu eingesteckt
  wurde, startet Mixxx dafür neu. Gilt auch am Handy und in der Zentrale.
- **Übergang auf der Eins:** MIXER wartet kurz, damit Takt auf Takt liegt. ⚙ Einstellungen → Mischen → „Übergang beginnt …“:
  sofort · auf der Eins · auf der Phrase. Endet der Titel bald, wird der Übergang kürzer.
- **Tonart zur Handpan:** Hotkeys „Deck A/B: Tonart zur Handpan ⇄ original“ und Regler-Belegung „Tonart A/B“ (Halbtöne).
- **● REC mit Zeit** steht links unten, solange aufgenommen wird.
- **Fenster von Mixxx** („Titel konnte nicht geladen werden“, „Soundkarte belegt“ …) sperren das Pult nicht mehr: Die Leiste sagt,
  was los ist, nach 3 s schließen sie sich selbst. Echte Fragen: ◀ ▶ wählen, SEL drücken, BACK = weg.
- **In ein laufendes Deck laden:** ◀ bzw. ▶ zweimal drücken.
- **Nach einem Absturz** läuft es auch mit dem verstellten Tempo weiter – zwei angeglichene Decks bleiben im Takt.
- **ALT + SEL** = 🎯 Passt als Nächstes. Die Liste rechnet mit dem Tempo, das gerade läuft, und geht auch bei stehendem Deck.

**Lesbarkeit und Tempo**
- Titelliste: Titel · Interpret · Tonart · BPM · Dauer · Bewertung – wirklich in dieser Reihenfolge, alles ohne Schieben sichtbar,
  Überschriften nicht mehr abgeschnitten, gespielte Titel gedämpft statt fast unsichtbar, keine blauen Tonart-Streifen.
- Hinweisleiste, 📁 Ordner, Bluetooth, Playlist: kein Text mehr über Text oder über dem Rand.
- 📁 ☰ flackern nicht mehr ins offene Menü. Beim Drehen bewegen sich nur die Balken.
- Das Pult fragt den Bildschirm direkt ab statt ständig kleine Programme zu starten – weniger Last, während Musik läuft.
- „Kein Ton?“ warnt nur noch, wenn wirklich nichts zu hören ist – nicht mehr mitten im Übergang.

## Neu in Version 11.81 – Zentrale: App fürs Handy mit einem Tipp laden

- **Zentrale → Übersicht → 📱 Am Handy → „📲 App laden (APK)“:** Am Android-Handy startet der Download sofort, darunter stehen
  die drei Schritte zum Installieren. Am PC erscheint ein QR-Code – mit dem Handy scannen, fertig.
- Die App kommt direkt vom Zynthian: er lädt die neueste Fassung (rund 50 KB) vor, sobald er Internet hat, und prüft sie.
  So geht das Installieren auch im eigenen WLAN „Zynthian“ ohne Internet. Er behält zwei Fassungen, ältere löscht er.
- Direkt aufrufen: `http://<Adresse des Zynthian>:8091/app`. Im Auftritts-Modus wird nichts nachgeladen.

## Neu in Version 11.80 – Hintergrund-Helfer rechnen weniger, ohne dass man etwas merkt

- **Tasten-Helfer** (gemeinsame Bibliothek, gilt für Tekk-Maschine und alle Programme, die ihn nutzen): fragt Tasten und
  Regler nur noch alle 4 ms ab, solange bedient wird (und ½ s danach), sonst alle 10 ms. Vorher immer 4 ms – die Wache maß
  dafür ~4–5 % eines Kerns, auch wenn niemand etwas anfasst. Ein erster Tastendruck kommt höchstens 6 ms später an;
  Reglerschritte zählt der Zynthian-Kern selbst mit, es geht keiner verloren. Das Tastenlicht bleibt bei ~60 Bildern/s.
- **DJ-Pult, Tasten:** dasselbe Prinzip (8 ms beim Bedienen, sonst 12 ms).
- **DJ-Pult, MIDI-Clock an TR-8S/DIN:** schläft bis zum nächsten Tick statt alle 2 ms nachzusehen – ein Drittel der
  Rechenzeit und sogar gleichmäßiger (gemessen: Streuung 0,12 statt 0,27 ms, größte Abweichung 0,9 statt 2,6 ms).
- **USB-Speicher-Wächter (Zentrale):** startet `lsblk` nur noch, wenn ein Laufwerk gesteckt/gezogen wird (dann 20 s lang
  bei jedem Blick) und sonst einmal je Minute – vorher alle 5 s ein eigener Prozess.

## Neu in Version 11.79 – Ruhebild spart im Leerlauf · Absturz-Stapel wird sicher mitgeschrieben

- **Weniger Last im Leerlauf:** Ist es ganz still und treibt das Ruhebild „Teich“ nur noch sacht, zeichnet es 12 statt
  25 Bilder pro Sekunde (bei 0,15facher Geschwindigkeit sind das immer noch unter ½ Pixel Bewegung je Bild). Sobald Musik
  kommt oder die Glut nachklingt, sind es wie bisher 25 (Übergang) bzw. 15 (Musik). Die Wache maß fürs Mischpult im
  Leerlauf rund 18 % eines Kerns, fast alles Ruhebild.
- **Absturz-Stapel:** Beim Absturz im Dauertest vom 19.12. (JACK: „jack_port_flags called an incorrect port“) stand kein
  Stapel in `absturz-stapel.log` – vermutlich hatte etwas, das beim Start nach ZynSimple geladen wird, den Abfänger ersetzt.
  20 s nach dem Start schaltet ZynSimple ihn jetzt noch einmal ein. Kommt der Fehler wieder, steht im Bericht, welcher
  Faden die JACK-Abfrage machte.

## Neu in Version 11.78 – Zynthian-Stems rechnet auch für den Taschen-DJ

- Läuft am PC **Zynthian-Stems** mit „Titel analysieren“, sucht es alle 2 Minuten im WLAN nach dem **Taschen-DJ**
  (Anbernic, ab Taschen-DJ 0.3). Findet es ihn, rechnet es seine Titel mit – Tempo, erster Schlag, Tonart, Lautheit –
  mit demselben Programm wie für den Zynthian. Der Handheld spart sich dabei die eigene, langsame Analyse.
- Unter „Titel analysieren“ steht eine eigene Zeile „Taschen-DJ …“ mit dem Stand. Der Haken „Titel analysieren“
  schaltet beides an und aus.
- Zynthian-Stems holt sich die neue Fassung beim nächsten Start von selbst.

## Neu in Version 11.77 – Musik für den Taschen-DJ (Anbernic-Handheld)

- **Die Zentrale gibt Musik an den Taschen-DJ** (eigene Android-App für den Anbernic RG353V, Auflegen nur mit dem Handheld):
  Im Menü der App „Zynthian“ wählen – sie findet den Zynthian im selben WLAN (auch im eigenen WLAN des Zynthian, 10.42.0.1)
  und zeigt die Playlists und Alben aus der Mixxx-Bibliothek. Gewählte Titel lädt sie samt BPM und Tonart herunter.
- Neue Adressen `/api/handheld/…` (hallo, listen, titel, datei mit Fortsetzen, bericht). **Nur aus dem Heimnetz** und nie über den
  Eingang für draußen; nur lesend. Ohne PIN, weil das Handheld keine Texteingabe hat.
- Fehlerberichte der App landen im Diagnose-Ordner unter `handheld/` und gehen mit den anderen Meldungen an GitHub.
- Test: `tests/handheld_test.py`.

## Neu in Version 11.76 – Wechsel ins DJ-Pult 3–7 s schneller: das Beenden hängt nicht mehr

- **Der Dauertest der Nacht (15./16.12., 2,3 h, 44 Wechsel) zeigte:** Bei jedem zweiten Wechsel aus dem Mischpult hing
  das Beenden, bis die Notbremse nach 3,1–6,5 s zog – 6-mal in dieser Nacht, 6-mal in der Nacht davor. Jeder Wechsel ins
  DJ-Pult dauerte dadurch 3–7 s länger („vorige App beenden 7,3 s“). Die Stapel im Protokoll nannten zwei Ursachen.
- **Zynthians Titel-Zeitgeber schrieb in ein totes Fenster** (3 von 6): Zynthian stellt den Seitentitel mit einem
  Zeitgeber zurück; lief der ab, nachdem die Oberfläche schon zu war, wartete er für immer – und Python wartete beim
  Programmende auf ihn. Jetzt tut dieser Zeitgeber nichts mehr, sobald das Beenden angefangen hat, und alle noch
  wartenden Zeitgeber werden beim Beenden abbestellt. Zynthians Code bleibt dabei unverändert.
- **Zynthians Mischer-Baustein kam nicht zurück** (3 von 6, `removeStrip` in dessen C-Bibliothek): Daran lässt sich
  nichts ändern. Darum kostet es jetzt nichts mehr: Nach dem Sichern wartet das Mischpult nur noch 2 s auf Zynthians
  eigenen Abbau (vorher galten 6,5 s fürs Ganze) und geht dann. Gespeichert ist zu dem Zeitpunkt schon alles. Beim
  Ausschalten und Neustarten bleiben es 7 s, damit Zynthian dort sauber fertig wird.
- **Kein Klangerzeuger bleibt zurück:** Beim Beenden räumt das Mischpult jetzt *alle* Klangerzeuger-Prozesse ab (vorher
  nur die LV2-Klangerzeuger „jalv“) – erst höflich, nach 0,4 s hart. Wird Zynthians Abbau unterwegs abgeschnitten, hält
  so kein vergessener Synth mehr JACK-Anschlüsse oder die Tonkarte fest.
- **Im Dauertest-Bericht** steht in der letzten Zeile jetzt „–“ statt „Last 0.00/0.00 0.0 °C frei 0 MB“, wenn beim
  Abbruch gar nicht mehr gemessen wurde – nicht gemessen ist nicht dasselbe wie null.

## Neu in Version 11.75 – Programmwechsel aus dem Mischpult wieder flott

- **Der Dauertest der Nacht (15./16.12.) zeigte:** Beim Wechsel aus dem Mischpult (z. B. ins DJ-Pult) hing das Beenden
  in 9 von 28 Fällen, bis die Notbremse zog – 6-mal, weil Zynthian seine LV2-Klangerzeuger (jalv) nacheinander beendet und
  auf jeden bis zu 5 s wartet. Ein Wechsel dauerte so bis zu 25 s, und einmal lief ein alter Klangerzeuger noch mit 91 %
  Rechenzeit, als die Tekk-Maschine schon startete – das gab dort einen hörbaren Aussetzer.
- **Jetzt:** Eine Sekunde nach dem Beenden-Befehl (der Stand ist dann schon gesichert) beendet ZynSimple alle noch
  laufenden jalv-Klangerzeuger selbst und gleichzeitig (erst höflich, nach 0,4 s hart). Andere Klangerzeuger und
  Zynthians eigener Code bleiben unberührt. Im Test: drei trödelnde Klangerzeuger in 0,7 s statt bis zu 15 s.

## Neu in Version 11.74 – Ruhebild „Teich“: ruhig = Stille, Bewegung = Musik

- **Ohne Musik** steht der Teich fast still: die Ente treibt nur ganz sacht, das Schilf wiegt sich kaum, Seerosen und
  Wellen ruhen. Effekt-Bilder (Hall-Ringe, Delay-Pulse, Modulations-Linien, Funken) erscheinen nur, wenn wirklich etwas
  klingt – ein eingeschalteter Effekt ohne Ton zeigt nichts.
- **Läuft Musik** (oder klingt ein Eingang), wird die Szene in gut einer Sekunde wieder lebendig, ganz ohne Sprung. So sieht
  man auf einen Blick, ob gerade Ton läuft – wie im Ruhebild der Tekk-Maschine (ab 1.50) und den Klangwelten von Barden Beats.
- Nebenbei sparsamer: in der Stille rücken die langsamen Teile seltener nach, der Schirm hat weniger zu tun.

## Neu in Version 11.73 – nur die Beschreibung richtiggestellt

Kein neues Verhalten: In 11.72 stand, die fünf alten Fassungen von Barden Beats trügen je eine volle Kopie der
Git-Verwaltung und damit „über 1 GB“. Das stimmt so nicht – `imres-modus` räumt die Git-Verwaltung der alten
Fassungen schon gleich nach jedem Update weg. Die volle Kopie entsteht nur währenddessen (am 15.12. 620 MB auf
einen Schlag, in der Spitze 1,6 GB weniger Platz auf der Karte).

## Neu in Version 11.72 – Nach jedem Update wird von selbst aufgeräumt (und Updates nehmen der Musik nicht mehr den Takt)

Wunsch vom 16.12.: alte Installationsdateien sollen von selbst verschwinden, „abgesehen von den letzten beiden
Versionen“. Bisher gab es dafür nur den Menüpunkt „Aufräumen“, den man antippen musste.

- **Nach JEDEM Update wird aufgeräumt**, in jedem Programm (Mischpult, DJ-Pult, Zentrale, Barden Beats, Tekk-Maschine
  und jede neue App): ZIPs installierter und überholter Versionen, abgebrochene Downloads (`.teil`), beschädigte ZIPs,
  Entpack-Reste in `/tmp` und auf der Karte, der apt-Zwischenspeicher und ältere Fassungen.
- **Behalten wird die laufende und EINE vorige Fassung** (`.vorher` bzw. `seite.alt-…`) – „Vorherige Version
  wiederherstellen“ und „Zurück zu …“ in der Zentrale gehen weiter wie bisher. Barden Beats hob bisher fünf alte
  Fassungen auf (die Git-Verwaltung darin räumt `imres-modus` schon seit Längerem gleich nach dem Update weg, die
  Seiten selbst blieben aber liegen).
- **Vor dem Entpacken** wird geprüft, ob der Platz reicht, und notfalls erst aufgeräumt (auch wenn der Schalter aus
  ist – ein halbes Update ist schlimmer). Reicht es dann immer noch nicht, kommt eine klare Meldung statt eines
  abgebrochenen Updates.
- **Ein Schalter für alles:** Einstellungen → System → „Nach Updates aufräumen“ (Grundwert an) bzw. in der Zentrale
  unter Updates → Aufräumen. Die Einstellung liegt einmal in der gemeinsamen Bibliothek und gilt für alle Programme;
  „aus“ ist genau das Verhalten von vorher.
- **Anzeige „zuletzt aufgeräumt: … · X MB frei geworden“** in der Zentrale und in der Einstellungs-Zeile.
- **Aufräumen läuft nie in der Oberfläche**, sondern in einem eigenen Faden (Löschen auf der Karte kann Sekunden
  dauern). Bei ZynSimple selbst passiert es erst, wenn das Update als gesund gilt (in der Wache) – die Installation
  startet ja Zentrale und Oberfläche neu.
- **Nebenbei gefunden und behoben:** Zwei Updates in derselben Sekunde bekamen fast denselben Namen für die alte
  Fassung. Danach entschied die Namensreihenfolge falsch – „Zurück zur vorherigen Version“ hätte die vorletzte
  Fassung zurückgeholt und das Aufräumen die neueste weggeworfen. Jetzt zählt die Änderungszeit.

### Dazu in 11.72: Updates nehmen der Musik nicht mehr den Takt, und die Wache misst auch währenddessen weiter

Aus dem Fehlerbericht vom 16.12. („es hat sich ein paar Mal aufgehangen“). Am Abend des 15.12. liefen um 23:29 Uhr alle
Updates hintereinander (Tekk-Maschine 1.47, Barden Beats, ZynSimple 11.68 → 11.71). Dabei stieg die Last von 1,0 auf
**9,99**, und ausgerechnet in diesen Minuten maß die Wache nicht mehr alle 10 s, sondern mit Lücken von 46 und 51 s –
also fehlte hinterher genau das, was die Frage beantwortet hätte. Ein echter Hänger der Oberfläche (Herzschlag länger
als 2 s weg) steht für den 15.12. in keinem Protokoll; was man sah, waren die beiden Neustarts der Oberfläche
(23:34:41 gehört zum Update, 23:49:21 war die JACK-Reparatur der Wache).

- **Update leise auf der Karte.** Der Git-Weg (Barden Beats und die gemeinsame Bibliothek) kopiert `.git`, lädt und
  tauscht jetzt mit kleiner Priorität auf Rechenzeit *und* Karte (`nice`/`ionice`, wie `install.sh` das seit dem 04.12. für
  die ganze Installation macht) und kopiert `.git` nicht mehr im eigenen Prozess, sondern mit `cp -a`. Vorher stieg die
  Last allein durch dieses Update von 1,6 auf 6,4, und die Karte verlor kurz 1,6 GB. Kann ein Gerät kein `ionice`,
  läuft das Update unverändert weiter – lieber langsam als gar nicht.
- **Die Wache misst auch während eines Updates weiter.** Prüfungen, die einen Python starten (Update-Rückfall,
  „Nie ohne Oberfläche“), laufen nicht mehr mitten in der Mess-Schleife, sondern nebenher, mit kleiner Priorität und
  höchstens einmal gleichzeitig. Vorher hielten sie die Messung bis zu 41 s auf – während einer Installation jedes Mal.
- **Jede Messzeile sagt, ob ein Update läuft:** `update=Installation`, `update=Probe` oder beides.
- **„WACHE spät“:** Liegen zwischen zwei Messungen 20 s oder mehr, steht das als eigene Zeile im Protokoll, mit Last und
  Update-Lage. So ist später zu sehen, wann das Gerät überlastet war – und nicht nur, dass Messwerte fehlen.
- **„ZEIT gestellt“:** Der Zynthian hat keine Batterie-Uhr. Am 15.12. lief er ab 22:14 Uhr über eine Stunde mit dem
  Datum vom 13.12., bis das LAN-Kabel kam – die ersten 34 Zeilen des Protokolls tragen deshalb ein falsches Datum.
  Springt die Uhr, schreibt die Wache das jetzt hin, mit dem Hinweis, dass alle Zeiten davor falsch sind.
- **haenger.log beantwortet die Update-Frage selbst:** Bei jedem Hänger stehen jetzt Last, freier Speicher und, ob
  gerade eine Installation oder eine Update-Probe läuft (mit dem Schritt, bei dem sie ist) im Eintrag; läuft ein
  Update, steht das schon in der Kopfzeile.

## Neu in Version 11.71 – Klangteppich hört dein Tempo: Takt aus der Handpan, Raster bis 16 Takte

Wunsch vom 15.12.: schnelle Tipper auf der Handpan (viermal mit einem Finger) sollen den Teppich nicht jedes Mal
anstoßen – lieber das gespielte Tempo erkennen und im Takt, alle 1, 2, 3, 4, 8 oder 16 Takte, dazuspielen.

- **Tempo aus der Handpan** (Seite Rhythmus, neuer Schalter, Grundwert an): kommt keine MIDI-Clock, hört der Klangteppich
  auf dein Spiel. Nach etwa 5–10 s Spiel im Puls steht das Tempo (70–170 BPM), die zweite Zeile zeigt
  „♩ 104 BPM aus deinem Handpan-Spiel“. Ab da läuft der Teppich in diesem Takt – genau wie mit der TR-8S oder getippt.
- **Die Eins** ist der Schlag, auf dem du am kräftigsten spielst. Der Takt zieht sanft nach, wenn du schneller oder
  langsamer wirst; einen echten Tempowechsel übernimmt er nach einigen Sekunden.
- **Schnelle Wirbel zählen kaum:** Schläge kurz hintereinander (unter 0,11 s) zählen für das Tempo nur wenig. Für den
  Teppich landen sie im selben Rasterschritt – mehr Teppich-Töne gibt es dadurch nicht.
- **Raster bis 16 Takte:** zu 1/16 … 1/2 kommen 1, 2, 3, 4, 8 und 16 Takte dazu (Regler „Raster“ weiter aufdrehen). Bei
  „4 Takte“ setzt der Teppich nur alle vier Takte auf der Eins ein, mit den Tönen, die du zuletzt gespielt hast
  (höchstens die der letzten 4 Takte).
- **Freies Spiel ohne Puls** rastet nicht ein: dann zählt das Muster wie bisher deine Anschläge. Hört der Puls auf
  (etwa 6 s), lässt der Teppich das Tempo wieder los.
- **Reihenfolge:** MIDI-Clock (TR-8S) vor Handpan-Tempo. Wenn du mit ALT + METRONOM tippst, setzt das Tempo sofort
  und hilft der Erkennung (doppelt oder halb so schnell wird dann nicht verwechselt); danach führt dein Spiel weiter.
- Das Echo vom 🎤 Gesang läuft ohne Clock ebenfalls im erkannten Tempo.
- Aus: „Tempo aus der Handpan“ ausschalten – dann gilt nur Clock oder Getipptes. Der Schalter „Nur neue Töne“ ist von
  der Rhythmus-Seite auf F3 und die Regler gewandert (Platz für den neuen Schalter).

Was gemessen wurde (ohne Gerät, mit künstlichem Handpan-Spiel): 24 Grooves zwischen 72 und 165 BPM mit Wirbeln und
etwas Wackeln – 21 rasten richtig ein, ohne Verwechslung von doppeltem/halbem Tempo; nur Spiel mit sehr dichten, lauten
Wirbeln oder viel Wackeln blieb ohne Takt (dann zählt das Muster wie früher). Freies Spiel ohne Puls rastete in 1 von 24 Fällen ein.
Die Rechnung läuft in einem eigenen Faden neben dem Ton (bis 1–2 ms alle 0,25 s), der Ton-Faden wartet nie darauf.

| Einstellung | Grundwert | Bereich | Wirkung |
|---|---|---|---|
| Tempo aus der Handpan | an | an/aus | ohne MIDI-Clock das Tempo aus dem Handpan-Spiel erkennen (braucht „Im Takt“) |
| Raster | 1/8 | 1/16 · 1/8 · 1/4 · 1/8 Triole · 1/2 · 1 · 2 · 3 · 4 · 8 · 16 Takte | wie lang ein Schritt des Musters ist |

## Neu in Version 11.70 – Eigenes WLAN sagt selbst, was los ist · Zentrale wartet nie auf das Internet · Hänger bei „⇄ Apps“ behoben

Ausgewertet: die Meldungen vom 13.12.2026 (Hänger im Mischpult 11:11, Wache, Alle Meldungen).

- **Hänger im Mischpult (13.12., 10,8 s) behoben.** Direkt nach dem Update auf 11.68 tippte „⇄ Apps“ – das Bild wollte
  nur die Adresse der Zentrale zeigen, lud dafür im Bild-Faden zum ersten Mal ein Modul aus `dj/`, und Python schrieb
  dessen übersetzte Fassung auf die (gerade beschäftigte) Karte. Jetzt: `install.sh` übersetzt `dj/` gleich mit, die
  Oberfläche lädt diese Module beim Start im Hintergrund vor (Faden „zs-vorladen“), und Anzeigen warten nie mehr auf
  das erste Laden.
- **📡 Eigenes WLAN – Selbstdiagnose.** Am Gerät (Einstellungen → 📶 WLAN, in der Karte „Eigenes WLAN“), in der Zentrale
  (📶 WLAN) und in jedem Fehlerbericht steht jetzt im Klartext: ist es an · liegt die Adresse 10.42.0.1 an · läuft der
  Adress-Verteiler · antwortet die Zentrale auf 10.42.0.1:8091 (der Zynthian fragt sich selbst) · wie viele Geräte sind
  verbunden · wann kam die letzte Anfrage aus dem eigenen WLAN bei der Zentrale an. Typischer Fall „Handy ist verbunden,
  aber die Zentrale lädt nicht“ heißt dann: **„1 Gerät verbunden, aber noch keine Anfrage angekommen → am Handy: App
  „Zentrale“ nehmen oder mobile Daten kurz aus“** – Android schickt bei einem WLAN ohne Internet alles über den Mobilfunk.
- **Protokoll auf der Karte:** `zynsimple/eigenes-wlan.log` (Schalten, Fehler, erste Anfrage je Handy, Diagnose bei
  jeder Änderung; ohne Passwort). Es geht mit jedem Bericht und mit „Alle Meldungen senden“ mit – bisher stand davon
  nichts in den Berichten.
- **„10.42.0.1“ ohne Port** zeigt weiterhin die Weboberfläche des Zynthian selbst (sie belegt Port 80); die Zentrale ist
  **http://10.42.0.1:8091** – der QR-Code ② führt genau dorthin.
- **Zentrale ohne Internet:** Die Update-Suche läuft jetzt im Hintergrund. Vorher wartete „System & Updates“ ohne
  Internet auf GitHub (die Namensauflösung kennt keine Zeitgrenze) – im eigenen WLAN der Normalfall. Geprüft: jeder
  Abruf der Zentrale antwortet auch dann in unter 3 s.
- **Eigenes WLAN robuster:** Einstellung unlesbar (Stromausfall) → die Sicherung `eigenes-wlan.json.bak` gilt, das
  Passwort bleibt (bisher: neues Zufalls-Passwort). Geht das eigene WLAN nicht an, wird immer seltener versucht (1, 2,
  5, 15, 30 min statt alle 60 s – jeder Versuch kappte eine bestehende WLAN-Verbindung). Findet die Probe „ist ein
  bekanntes WLAN da?“ nichts, kommt sie erst nach 30, dann 60 min wieder (statt alle 15 min das eigene WLAN für 45 s
  zu schließen). Ohne WLAN-Funk: klare Auskunft statt Stille.
- **Zentrale:** Verbindungen haben eine Zeitgrenze (180 s ohne Fortschritt) – ein Handy, das mitten im Hochladen
  verschwindet, lässt keinen hängenden Auftrag und keine halbe Datei mehr zurück. Ein Datei-Abruf ohne Namen bekommt
  eine saubere Absage. Geprüft: kein Abruf-Weg gibt mit „..“ etwas von außerhalb heraus.
- **Dauertest zählt ehrlicher:** JACK-Aussetzer, die die Bühne (Barden Beats) meldet, zählen jetzt als Ton-Aussetzer.
  In der Nacht zum 13.12. meldete sie um 01:36 118 Stück, eine Minute später nahm JACK die Tekk-Maschine nicht an –
  oben im Bericht stand trotzdem „0 Ton-Aussetzer“, weil die Wache nur das Journal von JACK liest.
- **Tasten tauschen / Hotkey anlernen** schreiben nicht mehr im Bild-Faden (steht die Karte, läuft das Bild weiter,
  die Meldung kommt nach).
- **App „Zentrale“ (Android) 1.4:** bindet sich immer an das WLAN, in dem der Zynthian antwortet (bisher nur, solange
  Android das WLAN als „ohne Internet“ führte – mit „Internet teilen“ oder einem VPN am Handy ging die Seite dann doch
  über den Standardweg des Handys); sucht nach einem Neuaufbau neu (Android hatte die App im Hintergrund beendet: die
  alte Seite wurde ohne Bindung wiederhergestellt und lud über den Mobilfunk – endlos); die Adresse 10.42.0.1 bekommt
  mehr Geduld (1,5 s statt 0,7 s) und einen zweiten Versuch; lädt die Zentrale 15 s lang nicht, kommt eine klare
  Meldung mit dem Grund statt endlosem Laden; das App-Update geht über ein Netz mit Internet.

**Am Gerät prüfen (bitte einmal):** Schalter „Eigenes WLAN“ auf „immer an“ → Handy verbinden → am Zynthian
Einstellungen → 📶 WLAN ansehen: Steht dort „1 Gerät verbunden · Zentrale erreicht vor … s“, ist alles gut. Steht
dort „verbunden, aber noch keine Anfrage“, liegt es am Handy (Mobilfunk/VPN) – dann die App 1.4 nehmen. Steht dort
„kein Gerät verbunden“, hat das Handy das WLAN wieder verlassen. Danach in der Zentrale „Fehlerbericht senden“.
## Neu in Version 11.69 – 🎤 Gesang: einfacher und sicherer zu bedienen

- **Kachel wählen statt aus Versehen ausschalten:** Ist ein Effekt schon an, wählt der erste Tipp ihn nur für Regler 3
  (kleines ③ in der Ecke). Erst ein zweiter Tipp schaltet ihn aus.
- **Aufdrehen schaltet ein:** Regler 3 oder Wischen auf einer Kachel, die aus ist, schaltet sie ein; ganz auf 0 schaltet sie
  aus (wie beim Autotune-Regler). Bei Oktave und Charakter klingt jede Stellung, dort schaltet Drehen nur ein.
- **Wer einen Klang wählt, hört ihn:** Vorlage, Effekt oder Harmonie-Stimme wählen schaltet den Gesang mit an.
- **Stimmgerät oben:** ein Punkt zeigt, wie genau du triffst (Mitte und grün = getroffen). Daneben steht „zu laut“ oder
  „leise – Pegel einmessen“, wenn es nötig ist, und beim Einmessen zählen die Sekunden mit.
- **Erstes Mal:** Ist das Mikro noch nie eingemessen, steht oben „hier antippen und 5 s singen“ – antippen misst gleich.
- **Dritte Harmonie-Stimme** sagt, welche dafür gehen musste (höchstens zwei).
- **„trennen“ nimmt keiner Spur ihren einzigen Eingang:** Steht der Gesang auf dem Eingang der Handpan, steht dort
  „anderer Eingang“ statt „trennen“ – die Handpan bleibt, wie sie ist.
- **Spur „Stimme“ im Mischer:** Die Eingangs-Knöpfe der Spur stellen jetzt das Mikro des Gesangs (vorher stand dort rot
  „kein Eingang – stumm“, und ein Tipp hätte das Mikro ohne Effekte dazugeschaltet).
- Die Empfindlichkeit des Eingangs wird beim Öffnen gleich gelesen, nicht erst beim Seitenwechsel.

## Neu in Version 11.68 – Programmwechsel: das Mischpult geht schneller

Der Nacht-Dauertest vom 12./13.12.2026 lief 8 h ohne Absturz und ohne Ton-Aussetzer – aber beim Wechsel vom Mischpult
ins DJ-Pult griff oft die Notbremse (6,5 s). In 3 von 7 Fällen war ZynSimple längst fertig: ein Zeitgeber von Zynthian
selbst (`on_title_timeout`) wollte nach dem Ende der Bildschirm-Schleife noch die Titelzeile setzen und wartete darauf
für immer – und Python wartete auf ihn. Jetzt erkennt die Notbremse diesen Zustand (Hauptfaden steht nur noch in
`threading._shutdown`) und beendet den Prozess nach 1 s statt nach 6,5 s. Der Stand ist da schon gesichert. Steht im
Protokoll weiter als NOTBREMSE mit der Stelle `_shutdown`. Test: `tests/abgang_test.py`.

## Neu in Version 11.67 – USB-Stick-Fenster: kein Absturz bei leerer Liste

- Im Fenster „USB-Stick“ konnte bei ganz leerer Liste ein Druck auf → und danach ein Drehregler einen Fehler auslösen.
  Die Auswahl bleibt jetzt immer im gültigen Bereich.

## Neu in Version 11.66 – Zentrale: MIDI-Verteiler hat eine eigene Seite

- Der Teil „🎹 MIDI für alle Programme“ steht nicht mehr unter 📈 Stabilität, sondern auf einer eigenen Seite
  **🎹 MIDI-Verteiler** (in der Leiste direkt vor Stabilität; am Handy unter Gerät). Dort: Verteiler ein/aus, alle
  MIDI-Zeilen, „Updates für heute sperren“ und der Check – alles wie bisher.
- Stabilität zeigt jetzt nur noch Dauertest, die letzten Tage und das Protokoll.

## Neu in Version 11.65 – Probe-Bericht: Tekk-Maschine und Barden Beats schreiben mit

Bisher schrieben nur Mischpult, DJ-Pult und Zentrale mit. Ab **Tekk-Maschine 1.36** und **Barden Beats 1.27** schreiben
auch diese beiden mit, solange eine Probe läuft (ohne Probe tun sie nichts zusätzlich). Der **Probe-Bericht** (PAD dreimal)
und die **Zentrale** (MIDI-Weg → Probe) zeigen dafür unter „Wahrscheinliche Ursache“ je weiterem Programm **eine Zeile im
Klartext**, zum Beispiel:

- ✓ Tekk: Handpan-Noten kamen an: 212 auf Kanal 1 · Clock von TR-8S: ja, 124 BPM · weitergegeben an DIN: 212 Noten ·
  Ton: JACK da, 0 Lücken, Spitze −6 dB
- ✗ Barden Beats: keine Noten angekommen · Clock: nein · Ton: weg – Seite antwortet nicht · 1 Fehler: …

Grün = es kam etwas an und der Ton lief; gelb = Lücken, ein abgefangener Fehler oder der Ton war zwischendurch weg; rot =
der Ton war am Ende weg. Antippen zeigt die ganze Zeile. Im ganzen Bericht (Zentrale → „ganzen Bericht zeigen“) steht der
neue Abschnitt **PROGRAMME** zwischen Kette und Ablauf; im Verlauf darunter steht vor jeder Zeile, welches Programm sie
geschrieben hat (`[Tekk-Maschine] taste: PLAY · Start`). Die acht Kettenglieder und das Urteil bleiben, wie sie waren –
Noten, die die Tekk-Maschine oder Barden Beats am Eingang sehen, zählen dort wie bisher mit.

Schalten lässt sich die Probe jetzt auch dort: Tekk-Maschine → Menü → „Takt und MIDI“ → **Probe mitschreiben**; Barden
Beats → System-Menü → **Probe mitschreiben**. Es ist überall derselbe Schalter.

Technik: `zyngemeinsam` API **2.13** (`probe.programm_zeile`, `bericht()["programme"]`, `probe.HAT_PROGRAMM_ZEILEN`);
Namen, die die Zeile liest, stehen in `gemeinsam/LIESMICH.md`. Test: `tests/probe_test.py` (Abschnitt 15).

## Neu in Version 11.64 – Gesang: nach einem Neustart des Gesangskerns sofort wieder da

- Stürzte der Gesangskern ab, hielt das Mischpult den neuen manchmal zu früh für bereit und verband das Mikro mit dem
  alten – bis zu 3 s Stille. Jetzt ist die Stimme nach gut einer Sekunde wieder da. (Der neue 🎤 Gesang: siehe 11.59.)

## Neu in Version 11.63 – Prüfung wieder grün (eine Zeile)

- Die Seite „Probe mitschreiben“ (11.61) fragte die Thru-Verbindungen noch auf dem alten JACK-Weg ab; die neue Prüfung
  aus 11.62 schlug deshalb an. Jetzt auch dort über `jack_sicher`.

## Neu in Version 11.62 – JACK-Abfragen des Mischpults rechnen mit verschwindenden Ports

Zum harten Abbruch der Oberfläche im Dauertest (9.12., 18:22: „jack_port_flags called an incorrect port 65534“, danach
Assertion in JACK):
- Die Python-Bibliothek für JACK holt erst die Namen der Ports und schlägt dann jeden einzeln nach. Verschwindet ein
  Port dazwischen (der Klangkern endet, ein Synth wird entladen, ein USB-Gerät geht), arbeitet sie mit einem Port, den
  es nicht mehr gibt. Klangteppich, MIDI-Thru/Mithören, Audio-Wege und Begleitung fragen jetzt nur noch **Namen** ab
  (`zynsimple/jack_sicher.py`), bauen nie Port-Objekte fremder Ports, geben den Merker „kein Port“ (65534) nie an JACK
  weiter und laufen nacheinander statt aus mehreren Fäden zugleich.
- Geprüft an einem echten JACK-Server: ein Client mit acht Ports kommt und geht immer wieder, drei Fäden fragen
  zehntausende Male – keine Ausnahme, kein Abbruch (der alte Weg warf dabei regelmäßig „Port not available“).
- **Ehrlich:** nachstellen ließ sich der Abbruch selbst nicht – ob er aus diesen Abfragen kam oder aus Zynthians
  eigenem Code im selben Prozess, zeigt beim nächsten Mal `absturz-stapel.log` (seit 11.56). Die neue Gesang-Seite
  (`gesang.py`) fragt noch auf dem alten Weg und wird nachgezogen.

## Neu in Version 11.61 – Probe mitschreiben: das Gerät sagt nach der Probe selbst, wo die Kette hakt

Handpan → Zynthian → Streichfett hat bei Proben mehrfach nicht funktioniert, obwohl alle Tests grün waren – und am
Probenort gibt es oft kein Internet. Jetzt schreibt der Zynthian bei einer echten Probe mit und wertet danach **am Gerät**
aus. Niemand muss mehr beschreiben, was passiert ist.

**So geht es (3 Schritte):**

1. **Vor der Probe einschalten:** „○ Probe mitschreiben“ antippen – im **MIDI-Weg** (PAD, Knopf unten), in **⇄ Apps**
   (CTRL), auf der Seite **Probe-Bericht** (PAD dreimal, dort auch mit **PLAY**) oder in der **Zentrale** (MIDI-Weg →
   „Probe mitschreiben“). Dann einfach spielen. Die Probe läuft, bis man sie ausschaltet – höchstens 2 Stunden – und
   übersteht jeden Programmwechsel (Mischpult, DJ-Pult, Tekk-Maschine …) und einen Neustart.
2. **Nach der Probe ausschalten** (derselbe Knopf, jetzt „● Probe läuft 47:12“). Vergessen? Sie endet von selbst.
3. **Probe-Bericht ansehen** (PAD dreimal oder ⇄ Apps): oben EIN Satz „Wahrscheinliche Ursache / Was tun“, darunter je
   Kettenglied ein Urteil im Klartext, zum Beispiel:
   - ✓ Handpan-MIDI kam an: ja, 412 Noten auf Kanal 1 (erste D3 um 19:02:11, letzte A4 um 19:40:03)
   - ✗ weitergeleitet an DIN-Out: nein – Thru war aus → MIDI-Weg: die Linie Handpan → Streichfett antippen
   - ! Audio am Eingang (roh): nur −58 dB – eher Rauschen als ein Instrument
   - ✓ Handpan-Spur: Spur „Handpan“ – stumm: nein · Fader 80 % · Pegel bis −20 dB
   - dazu Takt (MIDI-Clock), Soundkarten-Eingang, Summe, Gerät (Ton-Aussetzer, Last, Wärme, Strom).
   Ein Kettenglied antippen zeigt den ganzen Satz. F1 / F2 blättern zu älteren Berichten (die letzten 8 bleiben liegen).

**Was mitgeschrieben wird** (kompakt, mit Uhrzeit – **kein Ton-Mitschnitt**):
- **MIDI-Eingang je Quelle:** Noten, Note-aus, CC, anderes, Clock – je Minute zusammengefasst (Anzahl, Kanäle, erste/letzte
  Note, Tempo) und die Rohbytes der ersten 12 Nachrichten je Minute.
- **Weiterleitung:** was an den DIN-Ausgang ging (Anzahl, Kanal), Thru an/aus, Kanal rein/raus, womit der Thru-Ausgang
  verbunden ist (JACK, direkt, Verteiler), alle MIDI-Verbindungen in JACK, Baudrate/Overlay, wer die DIN-Buchse hält.
- **Audio:** Pegel roh an der Eingangsbuchse (vor Mute und Fader), Pegel der Handpan-Spur, Pegel der Summe – je Minute
  kleinster/mittlerer/größter Wert; alle Soundkarten-Regler (Eingangswahl, Pegel, Schalter); Spur stumm, Fader.
- **Bedienung:** Seitenwechsel, Tasten (höchstens 40 je Minute, der Rest wird nur gezählt), Programmwechsel, alle
  Einstellungen des MIDI-Wegs und jede Änderung daran mit Uhrzeit.
- **Zustand:** Ton-Aussetzer, Rechenlast, Wärme, Strom, freier Speicher, WLAN/LAN, Versionen aller Programme.

**Ohne Internet** bleibt der Bericht auf dem Gerät (`zyngemeinsam/probe/probe-<Datum>.txt`). Ganz lesen und aufs Handy
holen: Zentrale → MIDI-Weg → „Probe mitschreiben“ → Bericht wählen → „ganzen Bericht zeigen“ oder „als Datei sichern“ (geht auch
im eigenen WLAN des Zynthian, also ganz ohne Internet). **Mit Internet** geht jeder Bericht von selbst und mit „Alle gespeicherten Meldungen senden“ ins
Diagnose-Repository, in einen eigenen Ordner: `<gerät>/probe/probe-<Datum>.txt`.

**Kostet kaum etwas:** Es wird nur gezählt, was die Programme ohnehin schon sehen – nichts Neues im Ton-Faden. Ein
Faden je Programm schreibt alle 2 Sekunden höchstens eine kleine Zeile, je Minute eine Zusammenfassung; ist keine Probe
an, schaut er alle 5 Sekunden auf eine Datei. Gemessen im Test (PC, nicht am Zynthian): je MIDI-Nachricht rund 3 µs
Mehraufwand, ein Takt des Mitschreibers rund 0,2 ms alle 2 s. **Die echte Rechenzeit am Gerät steht in jedem Bericht**
(Zeile „Last des Mitschreibens“, je Programm). Einzige Dauerlast während der Probe: der kleine Pegelmesser an der
Eingangsbuchse (derselbe wie im MIDI-Weg und im Bühnen-Check) bleibt im Mischpult an. Im Auftritts-Modus ist das
Mitschreiben erlaubt (es schreibt nur, gesendet wird dann nichts); im Dauertest bleibt der Schalter gesperrt.

**Für die anderen Programme** (Tekk-Maschine, Barden Beats, Bard Hero): Die Bibliothek bringt alles mit
(`zyngemeinsam.probe`, API 2.12) – wer MIDI schon an den MIDI-Weg meldet, braucht nur eine Zeile beim Start; siehe
`gemeinsam/LIESMICH.md`. Das DJ-Pult schreibt bereits mit (DIN-Eingang und Thru).

Geprüft mit `tests/probe_test.py` (MIDI kommt/kommt nicht, Thru an/aus/falscher Kanal/nicht verbunden, Audio da/leise/weg,
Soundkarte zu, Spur stumm, Programmwechsel in einem zweiten Prozess, Ende nach 2 Stunden, Größen-Grenzen, Zufallsdaten),
im Tasten-Zufallstest und im Zentrale-Test. **Ohne Gerät nicht prüfbar** und deshalb offen: wie viel Rechenzeit es am
Zynthian wirklich kostet (steht dann im ersten Bericht) und ob die Urteile bei der nächsten echten Probe treffen.
## Neu in Version 11.60 – Fehlersuche im Mischpult, Teil 2: eine Seite mit Fehler bleibt nicht stehen · kaputte Dateien · Update-Sperren für jeden Weg

- **Fehler im Takt einer Seite:** scheiterte das Zeichnen einer Seite, stand sie für immer (das Bild lebte, zeigte aber
  nichts Neues), und der ganze Fehler landete 12× je Sekunde im Protokoll. Jetzt: einmal protokolliert, und scheitert
  dieselbe Seite 3 s lang immer wieder, geht es mit einem Hinweis zurück ins Mischpult. Der Ton war davon nie berührt.
- **Dateien mit falschem Inhalt** (gültig geschrieben, aber Unsinn darin – z. B. von einem anderen Programm):
  `tasten-kombis.json` ließ im Mischer **jeden Tastendruck und jede Reglerdrehung** scheitern, `tasten.json` die Seite
  „Tasten belegen“, der Stand der Nacht-Analyse den ganzen Mischer. Jetzt gilt in allen drei Fällen der Standard.
  (Halb geschriebene Dateien waren schon abgesichert: letzte gute `.bak`.)
- **Update vom Handy (ZIP hochladen) und vom USB-Stick** halten sich jetzt an dieselben Sperren wie das Update von
  GitHub: nicht während der Dauertest läuft, nicht bei „Updates für heute sperren“, nicht im Auftritts-Modus.
- **Zufallstest schärfer:** sechs Saaten mit je 4000 Eingaben; er macht dabei zufällig die Dateien kaputt, die das
  Mischpult liest (leer, halb, Müll, falsche Typen, gelöscht), sieht jetzt auch Ausnahmen in Hintergrund-Fäden und
  besucht zusätzlich MIDI-Weg, Bühnen-Check, Ein- & Ausgänge, ⇄ Apps und die Start-/Update-Bilder direkt.
## Neu in Version 11.59 – 🎤 Gesang: Mikrofon mit Autotune, Harmonie und Effekten

Auf der Startseite unten links, in „Alle Spuren“ rechts unter dem Klangteppich und unter ⋯: **🎤 Gesang**. Vorbild ist der
Zoom V3, nur lassen sich die Effekte stapeln. Der Gesang läuft **gleichzeitig** mit Klangteppich, Handpan, Begleitung und
dem Synth am MIDI-Ausgang; er ist ein eigenes Programm – fiele er aus, spielt der Rest weiter und er startet neu.

**Einmal einrichten:**
1. Mikro anstecken (am Zynthian: 6,3-mm-Klinke, am besten Eingang 2 – die Handpan bleibt in 1).
   **Der Zynthian liefert keine 48 V:** ein dynamisches Mikro geht direkt, ein Kondensator-Mikro braucht ein Vorgerät oder USB.
2. 🎤 Gesang → **PLAY** (an) → **Tonart & Mikro** → Eingang prüfen → **Pegel einmessen** und 5 s so laut singen wie beim
   Auftritt. Ist das Mikro sehr leise, wird der Eingang von selbst empfindlicher gestellt und noch einmal gemessen.
3. Steht dort „⚠ Die Spur … hört das Mikro auch“: **trennen** antippen – sonst käme die Stimme doppelt, einmal ohne Effekte.

Die fertige Stimme kommt in die neue Spur **„Stimme“** im Mischer (Fader, Stumm, Solo, weitere Effekte wie jede Spur).

**Seite Effekte**
- **Tiefer · Tief · Fest · Hoch · Höher:** Harmonie-Stimmen dazu, höchstens zwei, immer passend zur Tonart.
- **▼ ganze Stimme ▲:** die eigene Stimme in Schritten der Tonleiter höher oder tiefer.
- **16 Kacheln:** antippen = an/aus · **seitlich wischen = Stärke** · lang drücken = Erklärung. Talk Box, Vocoder, Pfeifen,
  Roboter, Tiefe Stimme und Kinderstimme lösen einander ab, alles andere geht zusammen.
- **8 Vorlagen:** antippen = laden · lang drücken = jetzigen Klang dort speichern (gleich nochmal lang = wieder wie ab Werk).
- Oben: der gesungene Ton, wie schief er ist, und wohin er gezogen wird; darunter der Pegel.

**Seite Tonart & Mikro**
- **Handpan:** die Tonart folgt deinem Spiel (aus den letzten Tönen; wechselst du die Skala, wechselt sie mit).
  **Nur Handpan-Töne:** die Stimme landet nur auf Tönen, die du spielst. **Band-Tonart** oder **fest:** Grundton und Leiter antippen.
- **Vocoder: Akkord / Handpan** – singt Akkorde der Tonart oder genau die zuletzt gespielten Handpan-Töne.

| Taste | Effekte | Tonart & Mikro |
|---|---|---|
| PLAY | Gesang an/aus | Gesang an/aus |
| F1 · F2 · F3 · F4 | Autotune · Harmonie · Vocoder · nur Stimme (nochmal = wie vorher) | Quelle · Eingang · einmessen · trennen / Vocoder-Töne |
| ALT + F1–F4 | Vorlage 1–4 | Vorlage 1–4 |
| PAD · ZS3 | nächste Vorlage · andere Seite | ebenso |
| Pfeile · SEL | Kachel wählen · an/aus | ◀ ▶ Grundton, ▲ ▼ Leiter · Handpan ⇄ fest |
| Regler 1–4 | Autotune % · höher/tiefer · Stärke der gewählten Kachel · Hall | Mikro-Pegel · Rausch-Tor · Autotune-Tempo · Echo-Zeit |

Regler drücken = Grundwert (Autotune: an/aus) · gedrückt halten + drehen = anderes darauflegen, auch Echo, Kompressor, Glanz,
Raumgröße, beide Harmonie-Stimmen, Low-Cut. Das Echo läuft im Takt (TR-8S oder getippt). Als Hotkeys wählbar: Gesang öffnen,
an/aus, Autotune, Harmonie, nur Stimme, nächste Vorlage, dazu Autotune % und höher/tiefer auf einem Regler.

**Gut zu wissen:** Ohne Tonhöhen-Effekt kommt keine Verzögerung dazu, mit Autotune etwa 6–8 ms (im Test gemessen). STOP (Panik)
löscht Echo und Hall, das Mikro bleibt offen – PLAY schaltet es aus. Pfeift es (Rückkopplung): Mikro weg von den Boxen, Hall
und Kompressor kleiner.

Außerdem: Stand ein Fader fast ganz oben, verdeckte sein Knopf die dB-Zahl – sie weicht jetzt aus.

## Neu in Version 11.58 – Prüfung „Lesbarkeit“ wieder grün (nur Tests)

- 11.57 wurde nicht verteilt: die Lesbarkeits-Prüfung meldete im Bühnen-Check „Audio Handpan: misst …“ über „… nicht
  messbar“. Das war die Test-Attrappe (sie fand Texte nicht per Tag wieder und legte die Live-Zeile bei jedem Takt neu
  an), nicht das Gerät – die Attrappe findet sie jetzt wie das echte Tk. Am Programm ändert sich nichts.

## Neu in Version 11.57 – Fehlersuche im Mischpult: Schutz vor dem 44-s-Hänger greift jetzt wirklich · „… startet …“ ist keine Sackgasse mehr

Aus einer gründlichen Durchsicht des Mischpults (Code, Zufallstests mit mehr Saaten):
- **Bildschirm-Sperre (Hänger bis 44 s beim Seitenwechsel, 7.12.):** der Schutz aus 11.3x holte Zynthians Tk-Wurzel über
  einen Modulnamen, den es am Gerät nicht gibt – er scheiterte still, und der Tk-Faden wartete doch wieder ohne Grenze.
  Der Test stellte genau dieses falsche Modul bereit und war deshalb grün. Jetzt wird die Wurzel aus dem schon
  geladenen `zyngui.zynthian_gui_config` genommen; der Test baut es wie am Gerät nach.
- **„DJ-Pult startet …“ / „Tekk-Maschine startet …“ / „Barden Beats startet …“:** startete das andere Programm nicht,
  blieb das Bild für immer stehen – BACK und Antippen taten nichts (nur ADMIN führte heraus). Jetzt: **BACK blendet die
  Anzeige aus** (was läuft, läuft im Hintergrund weiter), und nach 90 s ohne Übernahme steht da „… ist nicht gestartet –
  noch einmal versuchen“ (Antippen oder BACK schließt).
- **Wechsel-Bild („Barden Beats startet …“):** ein Tipp fiel auf die unsichtbaren Knöpfe des Mischers darunter durch
  (Mute, Szene laden, Klangteppich …). Jetzt führt ein Tipp nur zurück ins Mischpult.
- **Menü offen, Fenster-Taste gehalten:** nach der ersten Taste galt die gehaltene Taste (z. B. PAD) als losgelassen –
  die Tastenkarte verschwand, und die zweite Pfeil-/SEL-Taste ging ans Menü statt an die Seite. Jetzt gilt die Ebene,
  bis die Taste wirklich losgelassen wird.
- **Zufallstest:** die Wackler „more: PLAY wirkt nicht wie im Mischer“ und der REC-Test waren Testfehler, kein Wettlauf
  im Programm (ein vom Zufall angelernter Hotkey galt dank 1-s-Zwischenspeicher noch; der Erkenner entstand manchmal
  erst im Test mit echter Uhr). Feste Abläufe beginnen jetzt aus einer Grundstellung und warten auf Ruhe statt 1 s.

## Neu in Version 11.56 – Programmwechsel nie mehr 13 s · Abstürze und Hänger nennen ihre Stelle

Aus dem Dauertest vom 9.12. (5½ h, ZynSimple 11.55):
- **„Mischpult ging selbst nach 7,3 s“ war die Notbremse.** Hängt Zynthians eigenes Beenden, beendet ZynSimple die
  Oberfläche nach einer festen Zeit selbst – 0,3 s bis zum Aufruf + 7 s ergab die vielen 7,3/7,7 s. Gespannt wurde sie
  aber erst nach dem Sichern; dauerte das, kam ihr das Stopp-Skript zuvor (5× „abgeschossen nach 13 s“). Jetzt ist sie
  beim Programmwechsel sofort gespannt (6,5 s für alles), das Stopp-Skript wartet nach der Uhr (statt 8 s wurden es
  11–12 s), und **vor** dem harten Ende steht in `beenden-haenger.log`, wo das Beenden hing (Stapel aller Fäden). Im
  Dauertest heißt es dann „Mischpult-Beenden hing, Notbremse nach x s – hing in …“.
- **Harter Abbruch der Oberfläche** (18:22: „jack_port_flags called an incorrect port 65534“ → Assertion in JACK →
  Oberfläche weg): Python schreibt jetzt bei jedem solchen Abbruch die Stapel aller Fäden nach `absturz-stapel.log`, der
  Dauertest-Bericht zeigt sie unter „Fehler im Einzelnen“. Damit sieht man beim nächsten Mal, welche JACK-Abfrage es war.
- **Prüf-Synth nicht doppelt:** nach dem Neustart legte der Test „Dauertest-Synth 2“ an (blieb stumm), weil der erste
  noch lud. Jetzt nie, solange der Zynthian lädt oder es die Spur schon gibt; die Töne gehen immer an den Prüf-Synth.
- **Barden Beats:** dreimal „Seite schwieg ? s“ – das „?“ heißt, die Brücke war neu angelaufen. Der Bericht zählt jetzt
  Neustarts der Brücke je Abschnitt und zeigt ihr Protokoll (`journalctl -u imres-bruecke`).
- **Karte hängt:** meldet der Kernel „task … blocked for more than … seconds“ (17:02: `sync` hing über 4 min), schreibt
  die Wache dazu, wer gerade auf die Karte wartet, wer den Prozess gestartet hat und wie viel noch zu schreiben ist.
- **„Alle Meldungen senden“** schickt Dateien mit gleichem Inhalt nur einmal (die Wache-Sicherung lag doppelt dabei,
  je fast 1 MB).

## Neu in Version 11.55 – Takt tippen: ALT + METRONOM gibt dem Klangteppich den Takt

- **Takt tippen:** METRONOM im Takt antippen (mit oder ohne gehaltenes ALT, auch der TAP-Knopf im Bild) – ab dem zweiten
  Tipp steht das Tempo. Neu: der **Klangteppich läuft dann in diesem Takt**, auch ohne Drum-Machine: Rhythmus im
  Raster, „auf dem Schlag“, Weiterpulsen und Echo im Takt arbeiten genau wie mit MIDI-Clock.
- **Jeder Tipp ist die Eins** – so lässt sich der Takt jederzeit neu ansetzen oder nachziehen.
- **MIDI-Clock hat Vorrang:** läuft die TR-8S, gilt ihr Takt; das getippte Tempo übernimmt erst wieder, wenn keine Clock
  mehr kommt. Die Seite „Rhythmus“ zeigt, woher der Takt kommt („♩ 96 BPM getippt …“ oder „… von „TR-8S““).
- Tippen wirkt jetzt **auf jeder Seite** des Mischpults (bisher nur im Mischer und im Klangteppich).
- Aus: „Im Takt“ auf der Seite Rhythmus ausschalten – dann zählt das Muster wieder die Anschläge.

## Neu in Version 11.54 – MIDI wie bei einem Hardware-Gerät: Takt geht durch · schwaches Mikrofon wird hörbar

**MIDI IN, OUT und THRU – eine Regel für alle Programme** (Mischpult, DJ-Pult, Tekk-Maschine, Bard Hero, Barden Beats;
steckt in der gemeinsamen Bibliothek 2.11, jedes künftige Programm bekommt sie mit):

| Buchse | Was sie tut |
|---|---|
| **IN** | liest Noten **und** Takt zugleich: Noten gehen an das Programm (je Gerät mit Kanal), Clock/Start/Stop an den Takt – beides von derselben Buchse, eine stört die andere nicht |
| **THRU** (IN → OUT) | Noten gehen sofort weiter (Schalter und Kanäle wie bisher im MIDI-Weg). **Neu: auch der Takt geht durch** – Clock, Start, Stop, Weiter – wie an der Thru-Buchse eines Synths |
| **OUT** | sendet, was das Programm spielt, und den Takt des Zynthian, wenn im MIDI-Weg „Zynthian gibt den Takt“ steht |

- Neue Zeile im MIDI-Weg: **„Takt durchreichen (IN → OUT)“**, Grundwert an. Gibt der Zynthian selbst den Takt, geht ein
  fremder Takt nie zusätzlich hinaus (zwei Takte auf einer Leitung gäbe Durcheinander) – die Zeile zeigt das an.
- Bisher gingen am Thru nur Noten weiter, die Clock blieb im Zynthian hängen (außer im Mischpult ohne Kanal-Filter).
  Ein Gerät hinter dem Zynthian (Streichfett, weiterer Synth mit Arpeggiator/Delay) bekommt jetzt denselben Takt.
- Im Mischpult geht der Takt zusammen mit dem DIN-Thru hinaus; im DJ-Pult auch dann, wenn das Noten-Thru aus ist.

**Schwaches Mikrofon.** Ein leises Mikrofon ging bisher nur über viel Gain im Mischer – das verstärkt das Rauschen mit.
Jetzt lässt sich die **Soundkarte je Eingang empfindlicher** stellen (Verstärkung vor dem Wandler):

- **Ein- & Ausgänge → Audio 1 / Audio 2 antippen → 🎚 Empfindlichkeit:** Line / Instrument (Grundwert, richtig für
  die Handpan) · Mikrofon · Mikrofon schwach. Gilt nur für diesen Eingang – die Handpan am anderen Eingang
  übersteuert dadurch nicht. Bleibt nach dem Neustart.
- **Auto-Gain** (Spur → Werkzeuge) merkt ein schwaches Signal selbst: es stellt erst die Soundkarte eine oder zwei Stufen
  empfindlicher, hört nochmal und regelt dann den Rest im Mischer. Ist gar nichts angeschlossen, wird nichts
  aufgedreht („Nichts gehört“).

Außerdem: ein seltener Ladefehler beim WLAN-Modul (zwei Fäden gleichzeitig) ist abgesichert.

## Neu in Version 11.53 – Klangteppich im Takt der TR-8S · Delays im Tempo · größerer Klangteppich-Knopf

**Der Klangteppich folgt dem Takt.** Kommt MIDI-Clock (z. B. von der TR-8S), zählt der Rhythmus nicht mehr deine
Anschläge, sondern Schritte im Takt – ab „Start“ der Drum-Machine, Schritt 1 = die Eins. Ein Handpan-Ton wartet auf den
nächsten Schritt, der im Muster klingt, und landet so **auf dem Schlag** – die Handpan selbst bleibt frei und kann
dazwischen grooven. Kommt keine Clock, ist alles wie bisher (der Teppich antwortet sofort).

Auf der Seite **Rhythmus** zeigt die zweite Zeile, ob Takt kommt („♩ 122 BPM von „TR-8S“ …“). Neue Einstellungen
(links, mit − / +, auch auf die Regler legbar):

| Einstellung | Grundwert | Bereich | Wirkung |
|---|---|---|---|
| Im Takt | an | an/aus | Rhythmus nach MIDI-Clock (aus = Anschläge zählen) |
| Raster | 1/8 | 1/16 · 1/8 · 1/4 · 1/8 Triole · 1/2 · (seit 11.71) 1–16 Takte | wie lang ein Schritt des Musters ist (Regler 2) |
| Weiterpulsen | aus | aus – 8 Takte | ohne neue Töne spielt der Teppich die letzten im Muster weiter |
| Echo im Takt | 1/8 punktiert | frei · 1/4 · 1/8 punktiert · 1/8 · 1/16 · 1/4 Triole · 1/2 | Echo des Teppichs (und seine Echo-Stimmen) im Tempo |

Beispiel: „Puls (1 von 4)“ mit Raster 1/16 = der Teppich antwortet nur auf den Vierteln; „Clave“ mit 1/16 und
Weiterpulsen 2 Takte = ein Clave-Muster aus deinen letzten Tönen, auch wenn du kurz nicht spielst.

**Delays im Tempo.** „Delay im Takt“ nimmt jetzt das Tempo der MIDI-Clock (TR-8S), auch wenn der Zynthian selbst
nicht auf externe Clock gestellt ist. Jedes **neu eingesetzte** Delay/Echo läuft sofort im Takt – Einstellung
„Neue Delays im Takt“ (Einstellungen → Spielen, Grundwert 1/8 punktiert, „aus – frei“ schaltet das ab). Je Effekt
bleibt es wie gewohnt umstellbar.

**Klangteppich-Knopf im Mischer** (Ansicht „alle Spuren“) ist jetzt deutlich größer: die rechte Spalte ist breiter,
„＋ Spur“ oben klein, darunter der Klangteppich groß mit ≈-Feld, Namen und Zustand – grün, wenn er spielt.

## Neu in Version 11.52 – Klangteppich mit Rhythmus: nicht jeder Ton, sondern ein Muster

Der Klangteppich kann jetzt einem **Rhythmus** folgen statt jeden Handpan-Ton mitzuspielen. Neue Seite **Rhythmus**:
im Klangteppich auf „✋ Gesten“ (Aufbau A/C) bzw. „① Eingang“ (Aufbau B) so oft tippen, bis „Rhythmus“ kommt.

- **Fertige Rhythmen** (◀ ▶ oder F1/F2, Regler 1): Jeder Ton · 2 mit · 1 nicht · 1 mit · 1 nicht · 1 mit · 2 nicht ·
  Betont auf 1 · Welle · Puls (1 von 4) · 3 + 3 + 2 · Frage · Antwort · Clave · Tresillo leise · Selten (1 von 8) ·
  Halb-halb (Zufall).
- **Eigener Rhythmus:** jeden Schritt antippen – ● voll → • leise → ? vielleicht (50 %) → – Pause. Mit − / + wird das
  Muster kürzer oder länger (1–16 Schritte). Gezählt werden die Anschläge der Handpan; die Handpan selbst klingt immer.
- **Nach 2,5 s Spielpause beginnt der Rhythmus wieder bei Schritt 1** – jede neue Phrase startet auf der Eins.
- **Lebendig** (Regler 2, 0–100 %): lockert das Muster – ein voller Schritt fällt manchmal aus, eine Pause klingt
  manchmal leise. 0 % = genau nach Muster.
- **Atempause** (Regler 3, aus – 4 s): nach einem Teppich-Ton kommt so lange kein weiterer. Spielst du schnell, wird der
  Teppich von selbst ruhiger, bei langsamem Spiel antwortet er auf jeden Ton.
- **Tupfer** (Regler 4, F4 = an/aus): der Teppich spielt nur kurze Akzente statt gehaltener Flächen (z. B. 0,25 s).
- **Nur neue Töne** (F3): spielst du denselben Ton mehrmals, antwortet der Teppich nur auf den ersten.
- Alles lässt sich mit „Jeder x-te Ton“, „Nur ab Anschlag“ und den ausgenommenen Tönen kombinieren und wirkt direkt
  im Klangkern (ohne Verzögerung). Die Regler lassen sich wie überall auf jede Seite legen (halten + drehen),
  drücken = zurück auf den Grundwert („Jeder Ton“, aus).

## Neu in Version 11.51 – Dauertest bemerkt, wenn das Mischpult zwischendurch neu anläuft

- Am 8.12. um 15:05 lief die Mischpult-Oberfläche 25 s nach dem Start noch einmal neu an – ohne Hänger-Meldung, im Bericht
  stand nichts (nur die Wache zeigte einen neuen Prozess; danach fehlte im Mischpult der DIN-Eingang). Der Dauertest sieht
  jetzt alle 10 s nach, ob es noch derselbe Prozess ist, und schreibt „Oberfläche lief zwischendurch neu an“ mit Wache und
  Protokoll der Oberfläche aus dieser Zeit unter „Fehler im Einzelnen“.
- Die Prüfung der Zentrale für „Alle Meldungen senden“ erwartet jetzt die ganze Datei (11.50 wurde deshalb nicht verteilt).

## Neu in Version 11.50 – Eigenes WLAN geht wieder an · Dauertest prüft den Ton ehrlich · keine Meldungen gehen verloren

Aus den Dauertests vom 7./8.12.2026:

- **📡 Eigenes WLAN ging gar nicht an.** Beim Start meldete NetworkManager „'0' is not a valid channel“: Für „Kanal
  automatisch“ wurde die Zahl 0 eingetragen, die nmcli zusammen mit dem Band ablehnt. Jetzt bleibt der Kanal leer
  (= automatisch); ein altes Profil, das sich nicht mehr ändern lässt, wird neu angelegt.
- **Dauertest: Ton-Prüfung im Mischpult.** In etwa der Hälfte der Abschnitte stand „Ton-Prüfung übersprungen (keine Spur
  mit Klangerzeuger)“. Das war kein Fehler im Mischpult: Deine Aufstellung hat nur Eingänge (Handpan, Didgeridoo …) und
  keinen Synth – geprüft wurde nur, wenn die Zufallstasten gerade selbst einen Synth angelegt hatten. Und „Ton kam an: ja“
  hieß bisher nur „irgendetwas im Mischpult klang“ (auch Rauschen eines offenen Eingangs).
  - Fehlt ein Synth, legt der Test sich einen leichten **„Dauertest-Synth“** an (wie „＋ Neue Spur → Synth“, im
    Hintergrund, höchstens einmal je Minute). Er verschwindet mit dem Zurückspielen deines Stands nach dem Test.
  - „Ton kam an: ja“ gilt nur noch, wenn **genau diese Spur** Pegel hatte – mit Spitzenwert im Bericht. Ohne Synth steht
    „übersprungen“ mit Grund und den vorhandenen Spuren, nie mehr „ja“.
  - Während das Lade-Bild des Zynthian steht, drückt der Test nichts.
- **„Alle Meldungen senden“ verliert nichts mehr.** Von großen Protokollen kam bisher nur das Ende mit – und danach wurde
  die Datei auf dem Gerät geleert. So fehlten am 8.12. dreieinhalb Stunden Wache-Protokoll (11:29–15:02). Jetzt wird jede
  Datei ganz geschickt, auf mehrere Stücke verteilt („Stück 1/2“ im Inhalt). Nur über 8 MB zählt das Ende, und eine solche
  Datei bleibt auf dem Gerät liegen.
- **Bericht erweitert:**
  - DJ-Start: bei „vorige App beenden“ steht, ob das Mischpult **selbst** ging, erst nach TERM oder abgeschossen werden
    musste (im Dauertest stand dort sehr oft genau 7,7 s).
  - `midi-thru.log` nennt auch direkte JACK-Verbindungen und den Stand des MIDI-Verteilers (DIN offen, wie viele Töne er
    weitergab) – „verbunden … nach nichts“ allein ließ offen, ob die Handpan überhaupt durchkam.

## Neu in Version 11.49 – Rauschender Eingang schaltet sich selbst ab · Handpan auch an MIDI OUT

- **Leerer Eingang automatisch aus.** Spielt die Handpan (ihre MIDI-Töne), misst das Mischpult ein paar Sekunden an den
  Buchsen. Hat ein Eingang ihrer Spur klaren Ton und ein anderer nur Rauschen, hört die Spur nur noch auf den Eingang
  mit Ton – mit Hinweis oben im Bild. Bisher ging das nur mit „Eingang öffnen“ von Hand (so verschwand am 7.12. das
  Rauschen „von selbst“).
  - Nie ohne Beweis: erst nach mehreren gespielten Tönen; nichts, wenn beide Eingänge Ton haben (Stereo), wenn gar nichts
    ankommt, oder wenn der Ton an einem Eingang liegt, auf den die Spur nicht hört. Einmal je Start.
- **Handpan auch an MIDI OUT.** Die THRU-Buchse ist fest mit IN verdrahtet und gibt immer alles weiter (dort hängt der
  Streichfett). An die OUT-Buchse geht der Weg im MIDI-Weg – er heißt jetzt ehrlich „MIDI OUT“ (vorher
  „Streichfett · DIN-Ausgang“) und ist nach dem Update einmal wieder an. Aus- und anschalten: im MIDI-Weg die Linie
  Handpan → MIDI OUT antippen.
- Behoben: Das WLAN-Blatt konnte selten mit einem Fehler aufgehen, wenn im Hintergrund gerade dasselbe Modul geladen
  wurde (zwei Fäden gleichzeitig).

## Neu in Version 11.48 – „Unterspannung“ nur noch, wenn sie im Betrieb auftritt

Die Wache meldete seit Tagen bei fast jedem Start „seit dem Einschalten Unterspannung“ (`throttled=0x50000`), und
Gesundheits-, Auftritts- und Bühnen-Check warnten gelb, mit Tipps für das USB-C-Netzteil eines gewöhnlichen Pi 5.
Die Protokolle zeigen: Der Wert steht immer schon in der **ersten Sekunde nach dem Start** und ändert sich danach nie,
„Unterspannung gerade jetzt“ (Bit 0) kam in keinem Bericht vor. Das ist der Einschaltmoment der Stromversorgung auf der
V5-Platine – harmlos. Das Netzteil (24 V / 1,5 A am Hohlstecker) ist das vom Zynthian-Team empfohlene.

- Die Wache merkt sich den Wert gleich nach dem Start. **Gewarnt wird nur noch, wenn danach im Betrieb Unterspannung
  dazukommt** (oder gerade jetzt besteht) – dann steht „STROM im Betrieb“ im Protokoll.
- Gesundheit, Auftritts-Check und Bühnen-Check zeigen „nur kurz beim Einschalten“ grün.
- Die Tipps sprechen vom Netzteil am Hohlstecker (V5: 12–48 V, empfohlen 24 V / 1,5 A), Stecker und Kabel.

## Neu in Version 11.47 – Update bricht nicht mehr wegen der Lade-Animation ab

Fehlerbild 07.12. (Update 11.43 → 11.45): Die Installation blieb bei Schritt 3/6 stehen, das Gerät reagierte 13 min
kaum (auch die Wache schrieb nichts mehr), danach griff der Rückfall; der zweite Versuch klappte.

Was gleichzeitig lief (Hänger-Bericht 22:26): Beim Start der Oberfläche baute ZynSimple die Startdateien des Systems neu
(`update-initramfs`, weil die Lade-Animation „aus“ sollte) – viel Schreibarbeit auf der Karte, genau während das Update
Dateien kopierte, dazu Unterspannung. Außerdem lief dieses Neubauen im Dienst der Oberfläche: jeder Neustart der
Oberfläche (z. B. am Ende eines Updates) brach es ab, und beim nächsten Start begann es von vorn.

- **Startdateien werden nie mehr beim Start der Oberfläche gebaut.** Ein eigener, losgelöster Ablauf übernimmt das
  (übersteht Neustarts der Oberfläche), mit niedrigster Priorität für Rechnen und Schreiben, erst 5 min nach dem
  Einschalten und nie, solange ein Update installiert wird oder der Auftritts-Modus an ist. Scheitert er, gibt es
  höchstens einen neuen Versuch am Tag.
- **Ein Update wartet** (höchstens 10 min, mit Anzeige), wenn die Startdateien gerade neu gebaut werden.
- Hinweis aus demselben Bericht: Der Zynthian meldet seit dem Einschalten **Unterspannung**. Das macht Karte und USB
  langsam und unzuverlässig – vor allem mit einer USB-Festplatte ohne eigenes Netzteil.

## Neu in Version 11.46 – Handpan-Töne kommen wieder überall an · Auftritts-Modus vorerst aus

- **Fehler behoben: Anlernen, Begleitung, Gesten und Morph bekamen keinen Handpan-Ton.** Ist MIDI-Thru direkt in JACK
  verbunden (alle Kanäle, Standard), wurde der Ton nur gezählt und übersprungen – der Streichfett hörte ihn, der
  Klangteppich klang (sein Klangkern hört die Buchse selbst), aber im Mischpult kam nichts an: „Handpan anlernen“
  erkannte keinen Ton, die Begleitung blieb taub. Jetzt bekommt jeder Ton auch das Mischpult.
- **Auftritts-Modus vorerst abgeschaltet** (ging ständig aus Versehen an) – in allen Programmen: Einschalten tut nichts,
  ein schon eingeschalteter wird beim nächsten Nachsehen ausgeschaltet, das 🎤 Auftritt im DJ-Menü ist ausgeblendet,
  der Bühnen-Check schaltet ihn am Ende nicht mehr ein. Updates und Hintergrund-Arbeit laufen wie ohne ihn.
  - Wieder einschalten (später): in zynsimple/auftritt.py und gemeinsam/zyngemeinsam/auftritt.py ABGESCHALTET = False.

## Neu in Version 11.45 – Begleitung hört immer zu · kein Stillstand beim Lade-Bild · 🎯 Passt als Nächstes

- **♫ Begleitung erkennt die Handpan auch, wenn sie aus ist.** Bisher hörte sie erst nach PLAY (an) zu – vorher stand
  auf ihrer Seite „noch keine Töne“, obwohl die Handpan im Klangteppich klang. Jetzt siehst du Tonart, Tempo und die
  Anschläge sofort; gespielt wird weiterhin nur, wenn sie an ist.
- **Kein Stillstand mehr beim Schließen des Lade-Bilds.** Ein Teil des Zynthian hielt die Bildschirm-Sperre und wartete
  dabei selbst auf die Oberfläche – die wartete auf die Sperre (Hänger-Berichte 7.12.: bis 44 s). Jetzt wartet die
  Oberfläche nie darauf: ist die Sperre belegt, kommt der Wechsel einen Augenblick später.
- **Große Übertragungen bremsen die Live-Programme nicht.** Holt der PC Titel (Analyse) oder schickt Stems zurück,
  läuft das mit niedrigster Festplatten- und Rechen-Priorität, wird in kleinen Häppchen auf den Speicher geschrieben
  und belegt den Arbeitsspeicher nicht mehr. Anlass: im Dauertest vom 7.12. ruckelte Barden Beats währenddessen deutlich
  öfter. Gilt auch für „Musik hochladen“ und Klang-Packs.
- **DJ-Pult: ☰ → 🎯 Passt als Nächstes.** Zum laufenden Titel passende Titel aus deiner Bibliothek: Tonart nach dem
  Camelot-Rad (gleich, Nachbar, Dur/Moll) und Tempo höchstens ±6 % weg (auch halbes/doppeltes Tempo); noch nicht
  gespielte zuerst. Je Zeile steht, warum er passt.
  - ▲▼ oder Regler wählen · SEL = ins freie Deck · ◀ A / B ▶ antippen = in Deck A/B · BACK zurück.
  - Sparsam: gerechnet wird nur beim Öffnen (eine Abfrage, wenige Millisekunden), danach 60 s aus dem Zwischenspeicher.
- **Dauertest-Bericht:** Steht bei Barden Beats die Bedienung, steht die Ursache jetzt direkt am Ruckler (ab Barden Beats 1.22).

## Neu in Version 11.44 – Effekt zuschalten/entfernen und Spur löschen „rechnen“ nicht mehr endlos

Fehlerbild: Beim Zuschalten oder Entfernen eines Effekts oder beim Löschen einer Spur blieb das Arbeits-Bild des
Zynthian stehen und kam immer wieder (BACK schloss es nur kurz); danach fasste das Mischpult keine Spur mehr an.

Ursache (im Code des Zynthian, Vangelis): add_processor, remove_processor, add_chain und remove_chain setzen einen
„beschäftigt“-Merker und nehmen ihn am Ende wieder weg – aber nicht, wenn unterwegs ein Fehler auftritt. Dann bleibt
der Merker für immer stehen. Der Lade-Bild-Wächter aus 11.0x griff da nicht, weil der Zynthian ja „beschäftigt“ meldete.

- **Verwaiste Merker werden erkannt und entfernt:** Steht nur so ein Umbau-Merker, und steckt seit 4 s kein Faden mehr
  in diesem Umbau (geprüft an den Stapeln aller Fäden), wird er weggenommen – das Bild schließt, das Mischpult arbeitet
  weiter. Echte, lange Umbauten und das Laden eines Snapshots werden nie angefasst.
- **Hängt ein Umbau wirklich** (ein Faden steckt über 30 s darin), schreibt ZynSimple einmal die Stapel aller Fäden in
  `ladebild.log` – das kommt mit der Diagnose mit, damit man sieht, worauf er wartet.
- Jeder Fall steht in `ladebild.log`.

## Neu in Version 11.43 – Bluetooth & WiiM: kein endgültiges Aufgeben mehr · gilt für alle Programme

- **Nach 6 Fehlstarts gab der Dienst bisher für immer auf** – erst Trennen und neu Verbinden half. Wer im DJ-Pult
  scheiterte (siehe 11.42), bekam danach auch in der Tekk-Maschine keinen Ton mehr zum WiiM bzw. Bluetooth-Gerät.
  Jetzt: **bei jedem Programmwechsel sofort neu**, sonst nach einer Minute Pause von vorn. Die Meldung sagt, wann.
- **Für alle Programme, auch künftige:**
  - Programme **mit JACK** (Mischpult, Tekk-Maschine, Bard Hero, Barden Beats und jedes neue) brauchen nichts – alles,
    was an den Ausgang des Zynthian geht, wird mitgeschickt.
  - Programme **ohne JACK** (bisher nur das DJ-Pult): erkannt wird das jetzt allgemein daran, dass JACK nicht läuft.
    Der Baustein für ihre Ton-Einstellung liegt in der gemeinsamen Bibliothek (`zyngemeinsam.netzton.asoundrc_mit_spiegel`
    und `loopback_laden(takt)`, Bibliothek 2.8). Ob ein Programm in die Ton-Schleife spielt, sieht der Dienst
    direkt an der Schleife – nicht mehr nur an der Datei des DJ-Pults.

## Neu in Version 11.42 – WiiM & Bluetooth spielen auch im DJ-Pult mit

Im DJ-Pult kam beim WiiM (übers WLAN) und beim Bluetooth-Gerät nichts an: Die Zentrale zeigte „verbunden“, dann „Die
Bluetooth-Brücke startet nicht“. Grund: Die Weiterleitung greift den Ton an JACK ab – das DJ-Pult schaltet JACK aber ab,
Mixxx spielt direkt auf die Soundkarte. Der Hinweis „auch das DJ-Pult spielt mit“ stimmte also nie.

- **Ist Bluetooth/WLAN an, schreibt Mixxx jetzt zusätzlich in eine Ton-Schleife** („ZynStrom“), im Takt der
  Soundkarte (kein Auseinanderlaufen, keine Aussetzer). Daraus holt sich der WiiM übers WLAN den Ton direkt (ohne
  Zwischenschritt); für Bluetooth und den USB-Sender reicht alsaloop ihn weiter.
- **Erst beim Start des DJ-Pults** öffnet Mixxx seine Ausgänge. Wird der WiiM erst *während* das DJ-Pult läuft
  eingeschaltet, sagt die Zentrale das jetzt klar: einmal ins Mischpult und zurück, dann spielt es mit.
- Der Kabelausgang geht immer vor: Lässt sich die Schleife nicht öffnen, spielt das DJ-Pult wie bisher ohne. Im
  **Auftritts-Modus** wird die Schleife nie eingerichtet.
- Startet der Ton zum Gerät nicht, steht der Grund jetzt in der Meldung. **„Prüfen & reparieren“** schreibt zusätzlich
  das Protokoll des Bluetooth-/WLAN-Dienstes und den Zustand der Ton-Schleife in den Bericht.
- Im Mischpult und den anderen Programmen (mit JACK) bleibt der Weg wie bisher.

## Neu in Version 11.41 – Zynthian-Stems am PC findet den Zynthian selbst

Bisher musste nach dem Start vom Desktop oft erst in der Zentrale „🖥 Stems am PC rechnen“ gedrückt werden: der PC kannte
nur die zuletzt gemerkte Adresse, und hatte der Zynthian im Heimnetz inzwischen eine andere IP bekommen (und geht
„zynthian.local“ am PC nicht), fand er ihn nicht. Erst der Knopf brachte die neue Adresse mit.

- **Der PC sucht jetzt selbst:** antwortet die gemerkte Adresse nicht, probiert er „zynthian.local“ und fragt dann im
  eigenen Heimnetz jede Adresse kurz, ob dort eine Zynthian-Zentrale ist (dauert wenige Sekunden). Gefunden = verbunden,
  und die neue Adresse wird gemerkt – auch für den Starter auf dem Desktop.
- **Ist der Zynthian noch aus**, sucht der PC leise weiter (erst alle 10 s, dann seltener, höchstens jede Minute) und
  verbindet sich, sobald er da ist – ohne Klick.
- Gesucht wird nur in privaten Heimnetzen (192.168.x.x, 10.x.x.x, 172.16–31.x.x), gefragt wird nur „/api/ping“
  (ohne PIN, verrät nichts Geheimes).
- Läuft das Fenster schon und wird in der Zentrale trotzdem der Knopf gedrückt, nimmt das offene Fenster die Adresse
  daraus und verbindet sich neu.
- Zynthian-Stems 10 kommt am PC von selbst.

## Neu in Version 11.40 – kein 🎤 mehr zwischen REC und ⇄ Apps

Das kleine 🎤 neben „⇄ Apps“ (Auftritts-Modus an) stand je nach Schrift halb über dem REC-Knopf. Den Auftritts-Modus zeigt
ohnehin der 🔒-Knopf (lila, „AUFTRITT“) – das 🎤 ist weg. Der Hinweis „Update … → ⋯“ an derselben Stelle nimmt nur noch
den freien Platz zwischen REC und ⇄ Apps (notfalls zweizeilig).

## Neu in Version 11.39 – Knöpfe passen ihre Beschriftung ein

Alle Knöpfe im Mischpult (Leiste unten, Szenen, TAP, REC, 🔒 Auftritt …) messen jetzt ihre Beschriftung: passt sie nicht,
wird die Schrift kleiner, erst dann kommt „…“. Emoji wie 🎤 oder 🔒 sind je nach Schrift verschieden breit – auch dann
ragt nichts mehr aus dem Knopf. Gefunden hat das die neue Lesbarkeits-Prüfung auf GitHub (11.37).

## Neu in Version 11.38 – Stems am PC: weniger Warten zwischen den Titeln

Das Trennen auf der Grafikkarte dauerte nur etwa 8 s – das Drumherum aber länger, und die Grafikkarte wartete darauf:
ein einziger Faden baute die Stem-Datei und schickte sie danach zurück, und beim Bauen wurden die fünf Spuren
nacheinander auf *einem* Prozessorkern nach AAC gewandelt (gemessen an einem 5-min-Titel: 42 s auf 2 Kernen).

- **Alle fünf Spuren werden zugleich gewandelt** (je Spur ein ffmpeg) und danach ohne neues Kodieren zusammengesetzt.
  Der Ton in der Stem-Datei ist **bitgenau derselbe** wie vorher (der Test vergleicht jede Spur Paket für Paket).
- **Das Original wird schon gewandelt, während die Grafikkarte trennt** – es hängt ja nicht vom Trennen ab.
- **Bauen und Schicken laufen getrennt nebeneinander:** während eine Stem-Datei zum Zynthian geht, wird die nächste
  schon gebaut und die übernächste getrennt.
- Hochladen in 1-MB-Blöcken statt 8 KB.
- **Jede Zeile im PC-Fenster sagt jetzt, wo die Zeit bleibt:** „getrennt 8 s · gebaut 3 s · 40 MB geschickt in 4 s
  (10 MB/s) · geholt in 1 s“. Ist „geschickt“ dann immer noch langsam (unter etwa 5 MB/s), liegt es am Netz zwischen PC
  und Zynthian (z. B. PC im WLAN) – nicht mehr am Programm.
- Am PC kommt die neue Fassung (Zynthian-Stems 9) von selbst: das Programm merkt die neue Version und holt sie sich.
- Der Zynthian selbst baut weiterhin auf dem sparsamen Weg (ein Prozess) – dort ändert sich nichts.

## Neu in Version 11.37 – Hänger-Berichte mit Strom und Grafiktreiber · Lesbarkeit bei jedem Update geprüft

- **Hänger-Berichte:** steht die Oberfläche, steht jetzt zusätzlich im Bericht, ob der Pi *in diesem Moment* zu wenig
  Strom hat oder gedrosselt läuft (vorher nur „seit dem Einschalten“), der CPU-Takt und die Meldungen des Kernels zu
  Grafik, Strom, Karte und USB aus den letzten 30 s. So zeigt der nächste Hänger im Ruhebild, ob der Grafikchip hängt
  oder ob es am Netzteil liegt. Alles wird nur gelesen, ohne zu warten – im Wächter-Faden, nie in der Oberfläche.
- **Startseite:** die halben Kacheln „Klangteppich“ und „Begleitung“ zeigten nur „Klangt…“/„Begleit…“ – der Titel wird
  jetzt kleiner statt abgeschnitten, der Satz darunter läuft nicht mehr in die Zeile „aus“/„● spielt“.
- **MIDI-Weg-Blatt:** Auswahlfelder wie „wie gekommen“ passen in ihr Feld, lange Titel kürzen sich vor „✕ schließen“.
- **Bei jedem Update geprüft:** die Lesbarkeits-Prüfung (Text über Text, Text aus dem Feld/Bild, gemessen mit der
  Gerät-Schrift Audiowide) läuft jetzt auf GitHub mit (`tests/lesbar_test.py`). Steht irgendwo Text übereinander,
  kommt die Version nicht auf „Stabil“. Die Schrift liegt dafür unter `tests/schriften` (frei, SIL Open Font License).

Zum Ruhebild: dass es nach Hängern weniger Bilder zeichnet (4 bzw. 1 Bild/s für 10 min), gibt es schon seit 11.15.

## Neu in Version 11.36 – DJ-Pult startet schneller · der Dauertest zeigt, wo die Zeit hingeht

- **Weniger Warten beim Start des DJ-Pults.** Was sicher ging, ist schneller:
  - Die Bibliothek wird jetzt schon geprüft, *während* das Mischpult (oder eine andere App) noch beendet wird – vorher
    kam die Prüfung erst danach. Der Dienst startet erst, wenn sie fertig ist; es laufen nie zwei Prüfungen zugleich.
  - Das feste „1 s warten“ vor dem Einrichten ist weg: der virtuelle MIDI-Anschluss steht fast immer schon; fehlt er,
    wird kurz nachgesehen (alle 0,1 s, höchstens 2 s).
  - Die Ton-Probe mit DJ-Controller (geht die Kopfhörer-Buchse auf?) spielt 0,1 s statt 1 s Stille.
  - Die Stick-Übersicht fürs DJ-Menü (läuft alle Ordner der Sticks durch) entsteht im Hintergrund, Mixxx wartet nicht.
  - Mixxx-Programm und Bibliothek werden während des Wechsels mit niedrigster Priorität vorgelesen – der erste Start
    nach dem Einschalten geht so schneller.
  - Erwartet: etwa 2–4 s weniger je Start (ohne die Zeit, die das vorige Programm zum Beenden braucht).
- **Unverändert:** drei Versuche, Sperre (nie zwei Mixxx), Rückfall ins Mischpult, „Wer startete/beendete“-Protokoll,
  deine Mixxx-Einstellungen, Bibliothek und Playlists. Neu eingelesen wird die Musik wie bisher nur, wenn sich in den
  Musik-Ordnern etwas geändert hat. Das Mischpult bekommt beim Beenden weiter seine Zeit zum Sichern.
- **Dauertest-Bericht: „DJ-Start: x s (davon …)“.** Unter jedem Abschnitt des DJ-Pults steht jetzt, wie lange der Start bis
  zum sichtbaren Mixxx-Fenster dauerte und wofür: vorige App beenden · Dienst/JACK · X-Start · Bild/Helfer · Einrichten
  (mit den längsten Schritten) · bis Mixxx-Aufruf · Mixxx bis Fenster. Oben unter „Je Programm“ steht der Schnitt.
  Hinweis: Im Dauertest läuft Mixxx zur Fehlersuche unter gdb – das kostet dort ein paar Sekunden, im normalen Betrieb nicht.
  Die Zeitmarken stehen im Start-Protokoll `/tmp/zynsimple-dj-start.log` (Zeilen `MARKE`, `ZEIT`, `TEILE`).

## Neu in Version 11.35 – Spur-Eingang antippen hält das Mischpult nicht mehr an · Wache misst die Rechenzeit von jetzt

- **Kein 2-s-Stocken mehr beim Umschalten eines Spur-Eingangs.** Im Dauertest vom 7.12. stand das Mischpult zweimal
  2,2 s (13:10 und 14:13 Uhr): Der Eingang wurde angetippt, die Prüfung sah die Audio-Wege frei, doch im selben Augenblick
  baute ein Hintergrund-Faden (Effekt tauschen) um – und der Zynthian wartete im Bild-Faden darauf. Jetzt zeigt die Spur
  den neuen Eingang sofort, umgebaut wird im Hintergrund (sobald die Audio-Wege frei sind, höchstens 30 s Geduld).
  Scheitert ein Umbau mitten drin, gibt ZynSimple die liegengebliebene Sperre wieder frei.
- **Wache: „top“ zeigt die Rechenzeit der letzten 10 s.** Bisher stand dort der Schnitt seit dem Start des Programms –
  so erschien „zynsimple-stems 103 %“ stundenlang ganz oben, obwohl die Stems längst Pause machten, und wer plötzlich viel
  rechnete, ging unter. Neu gestartete Helfer zählen mit. Kostet nicht mehr als vorher (ein Blick in /proc je Messung).
- **Dauertest-Bericht: Ruckler von Barden Beats einzeln.** Unter jedem Abschnitt steht jetzt jeder Ruckler mit Uhrzeit,
  Art (Bedienung stand · Ton im Browser stockte · JACK-Aussetzer), Länge in ms, vollstem Prozessorkern und Wärme – statt
  nur „ton 1“. So sieht man, ob er beim Start der Seite oder mitten im Spielen kam.

## Neu in Version 11.34 – Zentrale: „🎙 Sätze & Stimme“ für Barden Beats

- Barden Beats hört jetzt zu (Barden Beats 1.20): Sätze wie „Wir schlagen das Lager auf“ schalten Ort, Wetter, Tageszeit
  und Geräusche auf einmal. In der Zentrale gibt es dafür die Seite **🎙 Sätze & Stimme** (am Handy unter „Spielen“):
  eigene Sätze eintippen, mit Aktionen versehen, am Gerät testen, löschen (rückgängig möglich) und sehen, was die Bühne
  zuletzt gehört hat. Es ist dieselbe Seite wie auf der Fernbedienung der Bühne (Port 8790) – nur im Heimnetz.
- Stimme anlernen (Einhör-Runde) geht am Gerät: in Barden Beats MENU → 🎙 Zuhören.

## Neu in Version 11.33 – Zentrale am Handy: nichts liegt mehr übereinander

- Der runde ⇄-Knopf der Handy-App (Verbindung/anderen Zynthian suchen) schwebte unten rechts über Kacheln und der
  Fächer-Leiste. Er sitzt jetzt oben in der Kopfzeile neben „Fächer“/„Kacheln“ (am Tablet quer: oben im Menü als
  „⇄ Verbindung“). Das „⬇ App-Update“ erscheint als Leiste oben im Inhalt statt unten links. Gilt auch mit der
  bisherigen App-Version – kein neues App-Update nötig.
- MIDI-Weg: die drei Takt-Schalter stehen untereinander statt als drei schmale Säulen; bei den Einstellungen steht
  der Name oben, darunter ◂ und der Wert in einer Zeile.
- Stabilität → Dauertest: Häkchen und Programmname bleiben beisammen („Bard Hero“ lag über dem Text darunter),
  doppelte Beschriftung „je Abschnitt“ entfernt. Häkchen mit Text überall mit größerer Tipp-Fläche.
- Fernzugriff: Passwortfelder je eine Zeile (der Hinweis „mind. 10 Zeichen“ war abgeschnitten).
- Neuer Test prüft jede Seite in beiden Handy-Ansichten auf zwei Handy-Größen, mit und ohne App-Knöpfe: nichts
  verdeckt, nichts ragt seitlich heraus, Knöpfe groß genug.

## Neu in Version 11.32 – ADMIN + REC: kein „hängendes“ ADMIN mehr

- Gefunden im großen Zufallstest: Ging das Loslassen von ADMIN verloren (z. B. beim Seitenwechsel), galt ADMIN als
  weiter gehalten. Dann hätte REC allein irgendwann doch aufgenommen.
- Jetzt zählt ADMIN höchstens 2 Minuten nach dem Drücken als gehalten. Danach braucht es einen neuen Druck.
## Neu in Version 11.31 – leichter zu bedienen · Fehler aus dem Nacht-Dauertest behoben

**Fehler aus dem Dauertest (Nacht zum 7.12.)**
- **Die Oberfläche hing 20 s, wenn man auf der Spur-Seite einen Eingang umschaltete.** Das passierte, wenn der
  Zynthian gerade die Audio-Wege umbaute. Danach startete der Wächter die Oberfläche neu. Das Neu-Verbinden läuft jetzt
  im Hintergrund, und die Oberfläche wartet nie darauf. Das gilt auch beim Hinzufügen und Entfernen von Effekten.
- Der Dauertest selbst konnte die Oberfläche 44 s anhalten, als er ins Mischpult zurückwollte. Das tut er nicht mehr.
- **Dauertest-Bericht:** Startet der Wächter die hängende Oberfläche neu, läuft der Test jetzt weiter. Bisher endete er
  mit „von Hand das Programm gewechselt“. Hänger der Oberfläche stehen jetzt im Bericht: kurze nur im Verlauf, lange
  (ab 6 s oder mit Neustart) als Fehler. Bisher stand dort „0 Hänger“, obwohl die Oberfläche gehangen hatte.

**Startseite des Mischpults**
- **Größere Knöpfe:** M und S, die Szenen 1–8, ⋯, „⇄ Ein- & Ausgänge“ sowie Freeze, Echo und XY sind jetzt etwa 40 Pixel
  hoch statt 24–28. Damit trifft man sie auch mit dem Finger.
- **„⇄ Ein- & Ausgänge“ öffnet schon beim Antippen.** Nur im Auftritts-Modus muss man es weiterhin halten.
- **Erklärung beim ersten Mal:** Tippst du zum ersten Mal auf Klangteppich, Begleitung, Szenen, Aufnehmen, Freeze, Echo,
  XY-Feld oder Ein- & Ausgänge, steht oben ein Satz, was das ist. Das passiert nur einmal und nie im Auftritts-Modus.
  Lang drücken erklärt weiterhin jederzeit.

**Für alle**
- **Die Taste oben links heißt im Bild jetzt überall ADMIN**, so wie sie beschriftet ist. Das gilt für das Tastenbild,
  die Tastenkarte und die Hinweise. In den Tabellen dieser Anleitung heißt sie noch MENU, gemeint ist dieselbe Taste.
- **Takt-Anzeige oben:** „TR-8S? · kein Takt!“ leuchtet nur noch rot, wenn gerade etwas läuft oder in den letzten
  10 Minuten Takt kam, er also wirklich weggefallen ist. Ist die TR-8S einfach aus und nichts läuft, steht dort ruhig in
  Grau „TR-8S · kein Takt“. Das gilt in allen Programmen.

**Zentrale**
- **Das Mischpult ist jetzt in der Zentrale.** Die Handy-Seite (Port 8090) öffnet sich als Seite „🎛 Mischpult“ direkt
  in der Zentrale. Am Handy liegt sie unter Start → Mischpult. Du brauchst also nur noch eine Adresse. „In eigenem
  Fenster ↗“ öffnet sie wie bisher allein. Über den Fernzugriff geht das Mischpult weiterhin nicht, nur im Heimnetz.

## Neu in Version 11.30 – Zentrale am Handy: größere Tipp-Flächen · Anleitung zur Aufnahme berichtigt

- Am Handy sind die Häkchen, ▶ (Anhören) und ⇩ (Herunterladen) in Titeln und Aufnahmen größer und treffen sich leichter.
- Die Übersicht oben in dieser Anleitung sagte noch „REC 5 s halten“ und „Finger 5 s auf ● REC“. Seit 11.21 gilt
  aber: **ADMIN und REC zusammen 5 s halten**, auch beim ● REC-Knopf im Bild. Die Tabelle ist jetzt richtig.
  ADMIN ist die Taste oben links (Aufdruck „OPT / ADMIN“), in den Tabellen heißt sie MENU.

## Neu in Version 11.29 – Hall und Echo übersteuern nicht mehr so leicht

- Zugeschaltete Effekte kamen mit den Grundwerten des Plugins. Manche Halls (Dragonfly, Shiroverb, GVerb …) setzen
  Effekt- und Trockenanteil so, dass zusammen deutlich mehr herauskommt, als hineingeht. Mit Handpan und
  Klangteppich davor übersteuerte die Summe leicht.
- **Jetzt** wird Hall/Echo beim Einsetzen zahm gestellt. Das gilt auch für die Vorlagen Handpan/Gesang/Instrument.
  Es wird nur gesenkt, nie angehoben, und danach regelst du selbst:
  - Effekt-Anteil höchstens 35 % (dB-Regler höchstens −6 dB),
  - Echo-Rückkopplung höchstens 45 %,
  - Trockenanteil höchstens 80 % (dB-Regler höchstens 0 dB).
- **Übersteuerungs-Warnung:** Steht die Summe mehrmals in 5 s am Anschlag, erscheint höchstens alle 30 s
  „⚠ Summe übersteuert – am lautesten: …“. ZynSimple verstellt dabei selbst nichts.

## Neu in Version 11.28 – Zentrale am Handy: zwei Ansichten zum Umschalten

Am Handy steht nicht mehr alles in einer langen Leiste oben, durch die man seitlich wischen musste. Oben rechts
wechselst du zwischen zwei Ansichten. Das Handy merkt sich deine Wahl.

- **Fächer:** Unten liegen fünf Bereiche: **Start, Musik, Spielen, Netz, Gerät**. Oben stehen die Seiten des Bereichs als
  Knöpfe, die in die nächste Zeile umbrechen. Wechselst du den Bereich, öffnet sich die Seite, die du dort zuletzt hattest.
  - Start: Übersicht, Handy-Seite, Auftritt
  - Musik: Titel, Bandcamp, Hochladen, Aufnahmen
  - Spielen: Tasten, MIDI-Weg
  - Netz: WLAN, Bluetooth, Fernzugriff
  - Gerät: Updates, Speicher, Sichern, Stabilität, MIDI-Verteiler, Prüfen, Notfall
- **Kacheln:** Die Startseite zeigt alle Seiten als Kacheln, nach denselben Bereichen sortiert. ‹ oben links bringt dich
  zurück zu den Kacheln. Die Zurück-Taste des Handys geht auch.
- **Titel und Aufnahmen** stehen am Handy als Liste mit zwei Zeilen statt als breite Tabelle: Titel und Interpret links,
  BPM, Tonart und Dauer rechts. Nichts muss mehr seitlich gewischt werden.
- Am Computer bleibt alles, wie es war.

## Neu in Version 11.27 – ♫ Begleitung: hört dir zu und spielt dazu

Auf der Startseite neben dem Klangteppich: **♫ Begleitung**. Sie hört die letzten 10, 20 oder 30 Anschläge der
Handpan mit – welche Töne, wie laut und die **Abstände dazwischen** – und spielt passend dazu. Sie spielt nicht
einfach dieselben Töne nach; das geht weiter wie bisher über eine Synth-Spur.

**Was sie heraushört** (links auf der Seite):
- Grundton und Tonart (Dur/Moll), die Leiter und den Akkord, den du gerade betonst.
- Tempo (oder „freies Tempo“, wenn du frei spielst), wie dicht du spielst, deine betonten Achtel.
- Die letzten Anschläge als Punkte: waagerecht die Zeit (man sieht die Abstände), senkrecht die Tonhöhe, groß =
  kräftig.

**Vier Begleiter** (rechts; antippen = an/aus, Ziel antippen = wohin):
- **Teppich folgt der Harmonie:** Bordun und Akkord-Schichten des Klangteppichs wandern mit deinem Akkord.
- **Bass im Groove:** Grundton/Quinte auf deinen betonten Schlägen, im erkannten Tempo. Ohne festes Tempo: tiefe,
  lange Töne auf deinen kräftigen Schlägen. Hörst du auf, hört er nach einem Takt auch auf.
- **Antworten:** In deinen Pausen spielt ein Synth deine letzte Phrase verändert zurück (verschoben, gespiegelt,
  rückwärts oder gedehnt, immer in der Leiter). Spielst du weiter, verstummt die Antwort sofort.
- **Muster / Arpeggio:** Akkordtöne im Tempo, auf den Schlägen, die du frei lässt.
- Ziele: automatisch, Klangteppich, Streichfett (DIN), eine deiner Synth-Spuren, aus. „Automatisch“ heißt: Bass →
  erste Synth-Spur, Antworten → letzte Synth-Spur, sonst der Klangteppich.

**Stile** (oben): Schwebe · Dialog · Puls · Ruhig · Voll. **⟳ Wechsel** wechselt den Stil von selbst (alle drei
Minuten oder nach einer langen Pause), damit es nicht immer gleich klingt.

**Tasten:** F1 Stil weiter (ALT+F1 zurück) · F2 Harmonie festhalten · F3 Antworten an/aus · F4 Bass an/aus ·
PLAY an/aus · ZS3 Wechsel · STOP Panik (alle Begleit-Töne aus) · BACK zurück.
**Regler:** 1 Stärke · 2 Fenster (10/20/30 Anschläge) · 3 Dichte · 4 Abenteuer (wie frei die Antworten werden);
drücken = Grundwert.

## Neu in Version 11.26 – Kein Rauschen mehr vom leeren Eingang

- **Fehler:** Dauerndes Rauschen, auch ohne Anschlag. Die Spur „Handpan“ hörte auf Eingang 1 **und** 2, das Kabel
  steckt aber nur in einem. Der leere Eingang brachte nur Rauschen. Seit 11.19 ist der Eingang wirklich angeschlossen,
  darum war es jetzt zu hören.
- **Jetzt:**
  - Der Bühnen-Check meldet gelb: „Eingang 2 hört mit, ohne Instrument – rauscht nur“.
  - **„Eingang öffnen“ antippen, während du spielst**: Die Spur hört dann nur noch auf den Eingang, an dem wirklich
    ein Instrument ankommt.
  - Als „Instrument da“ gilt jetzt eine Spitze über −45 dB. Rauschen liegt darunter und zählt nicht mehr als Ton.
- Von Hand geht es auch: Spur antippen → bei „Eingang“ nur die 1 gewählt lassen.

## Neu in Version 11.25 – Klang live bearbeiten · Töne ausnehmen · weniger Rauschen

- **Klang 1 s halten = live bearbeiten.** In der Auswahl einen Klang 1 s gedrückt halten: Er spielt, und die Seite
  „Bearbeiten“ geht auf.
  - **F1–F3** wählen Schicht 1–3, **F4** schaltet zwischen Geräusch und Raum.
  - Je Schicht: Lautstärke, Oktave, Spielweise (folgen, Bordun, funkeln, Akkord …), Helligkeit, Einschwingen,
    Ausklang, Haltezeit, Hall, Echo, Vibrato, Breite.
  - Geräusch: Art, Lautstärke, Farbe, Bewegung, wie stark es auf Schläge reagiert.
  - Raum: Hall, Größe, Dämpfung, Echo, Echo-Zeit, Wiederholung, Stereo-Breite.
  - So stellst du ein:
    - ▲▼ wählt die Zeile, ◀▶ oder − / + ändert sie.
    - Die vier Regler liegen auf den ersten Werten (gedrückt halten + drehen = umbelegen).
    - Regler drücken = Wert wie im Original.
  - Alles klingt sofort.
  - **↶ Original** holt den Stand von vorher zurück. **★ Speichern** legt den Klang unter Auswahl → Eigene ab, ein
    gleicher Name wird ersetzt.
  - **BACK / ✓ Fertig** führt zurück zur Auswahl.
- **Töne ausnehmen:** Neue Seite „Töne“, zweite Seite des Reiters „✋ Gesten“ bzw. „① Eingang“ (ZS3 nochmal).
  - Dort stehen die Töne, die deine Handpan spielt. Einen antippen = dieser Ton lässt den Teppich in Ruhe, nochmal
    antippen = wieder an.
  - Darunter stehen „Jeder x-te Ton“ und „Nur ab Anschlag“ zum Antippen.
- **Rauschen:** Echte Instrument-Aufnahmen wurden bis zum 6-Fachen lauter gezogen, damit sie so laut sind wie die
  anderen. Bei leisen Aufnahmen (Sitar, Didgeridoo, Bass-Bordun …) kam ihr Grundrauschen mit. Jetzt höchstens das
  Doppelte. Manche Klänge sind dadurch etwas leiser; nachregeln geht mit „Lautstärke“ oder beim Bearbeiten.
- Die Einstellungen „Jeder x-te Ton“ und „Nur ab Anschlag“ bleiben jetzt auch nach einem Neustart erhalten.

## Neu in Version 11.24 – Klangteppich ausdünnen: nicht mehr jeder Ton

- Viele Klangteppiche wurden zum Brei, weil jeder Handpan-Ton neue Stimmen anstößt. Zwei neue Einstellungen
  (Drehregler):
  - **Jeder x-te Ton** (1–8): nur jeder 2., 3. … Handpan-Ton spielt den Teppich an. Die Handpan selbst klingt immer
    ganz.
  - **Nur ab Anschlag** (0–120): leise Töne lassen den Teppich in Ruhe, nur kräftige Schläge spielen ihn an.
- Wo die Regler liegen:
  - **Übersicht**: Regler 4 = Jeder x-te Ton.
  - **Eingang**: Regler 2 = Jeder x-te Ton, Regler 3 = Nur ab Anschlag.
  - Auf jeder anderen Seite: einen Regler gedrückt halten und drehen, dann sind beide wählbar.
  - Drücken = zurück auf „jeder Ton“ bzw. „alle“.
- Das Ausdünnen passiert im Klangkern selbst, also ohne Verzögerung.
- Kleinigkeit: Der REC-Ring bzw. der Hinweis „ADMIN + REC“ verschwindet nicht mehr kurz, wenn das Mischpult neu
  gezeichnet wird.

## Neu in Version 11.23 – Lade-Bild bleibt nicht mehr stehen

- **Fehler:** Das Lade-Bild des Zynthian blieb stehen, obwohl längst alles geladen war. Das betraf „Starting User
  Interface“ beim Start, „Effekt wird geladen“ und „Synth wird geladen“. Erst BACK holte das Mischpult zurück.
- **Jetzt:** ZynSimple schaut jede halbe Sekunde nach. Zeigt der Zynthian das Lade-Bild, obwohl er seit 2 s fertig
  ist, wird es geschlossen, genauso wie der Zynthian es selbst tun sollte.
- Jeder Fall steht in `ladebild.log` und kommt mit der Diagnose mit. So sehe ich, wie oft es passiert.

## Neu in Version 11.22 – Diagnose kommt auch im Auftritts-Modus an

- Eine Diagnose, die du selbst schickst („Diagnose senden“ / „alles“), geht jetzt auch im Auftritts-Modus sofort raus.
  Bisher blieb sie liegen, bis der Auftritts-Modus aus war. Darum kam die Diagnose vom eingefrorenen Bild nie an.
- Die automatischen Berichte der Wache warten im Auftritts-Modus weiter (nichts im Hintergrund).

## Neu in Version 11.21 – Aufnahme nur mit ADMIN + REC

- **Eine Aufnahme startet oder stoppt nur noch, wenn ADMIN und REC zusammen 5 Sekunden gehalten werden.** ADMIN ist
  die Taste oben links (Aufdruck „OPT / ADMIN“).
  - So geht es: erst ADMIN halten, dann REC dazu, beide 5 s halten. Der Ring füllt sich wie bisher.
  - REC allein nimmt nie auf. Hältst du REC ohne ADMIN, steht kurz „ADMIN + REC 5 s halten = Aufnahme starten“.
  - REC kurz antippen bleibt im Mischer ❄ Freeze.
  - ADMIN öffnet nach ADMIN + REC beim Loslassen nicht das Menü.
- Das gilt im Mischpult, im DJ-Pult (gemeinsame Bibliothek 2.7) und für den ● REC-Knopf und den Hotkey „Aufnahme“.

## Neu in Version 11.20 – Synths klingen mit der Handpan

- **„🎹 Synth“** bei „+ Spur“ legt einen Synth **im Zynthian** an. Er klingt am normalen Ausgang (Klinke), die
  Handpan oder ein Keyboard spielt ihn. Er schickt nichts per MIDI hinaus. Die Beschreibung sagte bisher
  missverständlich „spielt über MIDI mit“.
- **Die gewählte Synth-Spur ist jetzt auch die, die die Handpan spielt.** Der Zynthian schickt die Töne an seine
  „aktive“ Spur. Die Auswahl im Mischpult hat die bisher nie umgestellt.
  - Tippst du eine Synth-Spur an, spielt die Handpan genau diese.
  - Wählst du eine Audio-Spur, z. B. den Handpan-Eingang, um Effekte zu ändern, spielt der zuletzt gewählte Synth
    weiter.
- **Ein neuer Synth hört auf den Kanal der Handpan.** Er klingt also auch dann mit, wenn sich Keytar und Handpan
  denselben DIN-Eingang teilen. In dem Fall hört jede Spur nur auf ihren eigenen Kanal.

## Neu in Version 11.19 – Handpan-Eingang: der Weg in JACK wird geprüft und repariert

- **Fehler:** Der Ton der Neotone kam an der Buchse an, die Spur hörte auf den richtigen Eingang – und trotzdem war
  nichts zu hören. Bisher prüfte ZynSimple Soundkarte, Pegel, Mute und Fader, aber nicht das eigentliche Kabel in
  JACK zwischen Buchse und Spur.
- **Jetzt gilt:**
  - Alle 10 s prüft ZynSimple bei jeder Spur mit Eingang, ob die Buchse wirklich mit ihr verbunden ist. Fehlt die
    Verbindung, wird sie gesetzt. Oben steht dann kurz „🔌 Eingang von … war nicht angeschlossen – neu verbunden“.
  - **Bühnen-Check → „Eingang öffnen“** macht dasselbe sofort. Zusätzlich schaltet es ein Solo auf einer anderen Spur
    aus, denn ein Solo macht alle anderen Spuren still.
  - Was gefunden und getan wurde, steht mit allen Verbindungen in `audio-weg.log`. Die Diagnose „alles“ nimmt es mit.

## Neu in Version 11.18 – Auftritts-Modus nur nach 3 s Halten

- **🔒 Auftritt** (unten im Mischpult, auf der Startseite und oben in der Leiste) schaltet den Auftritts-Modus nur noch
  nach **3 Sekunden Halten** an oder aus. Während des Haltens zählt oben die Restzeit herunter. Kurz antippen ändert
  nichts, es erscheint nur der Hinweis „zum Umschalten 3 s gedrückt halten“. So geht er nicht mehr aus Versehen an
  oder aus.
- **Start hing / „ERROR: Invalid snapshot“ – Ursache gefunden:**
  - Laut den Hänger-Berichten vom 06.12. hat der Klangteppich alle 3 s seine Spur geprüft und umgebaut, auch während
    der Zynthian beim Start noch den gespeicherten Stand lud. Beide warteten dann auf dieselbe Sperre.
  - Folge: Das Laden hing über 25 Minuten, die Oberfläche stockte immer wieder. Oder der Stand scheiterte mitten im
    Aufbau von Spur 1 („adding MI to chain 1“).
  - Jetzt fasst ZynSimple keine Spur an, solange der Zynthian startet oder einen Snapshot lädt. Danach wartet es noch
    10 s.
- Die Spur **Klangteppich** zeigt in ihren Spur-Optionen nicht mehr rot „kein Eingang – stumm“. Sie braucht keinen
  Eingang, denn der Klangteppich spielt direkt hinein. Dort steht jetzt „Klangteppich spielt direkt hinein“.

## Neu in Version 11.17 – Gespeicherter Stand übersteht „Invalid snapshot“

- **Fehler:** Beim Start stand rot „ERROR: Invalid snapshot“ (darunter „adding MI to chain 1“). Dann ließ sich der
  gespeicherte Aufbau nicht laden. Der Zynthian fing mit dem Vorgabe-Stand an, und das automatische Speichern
  überschrieb danach den eigenen Aufbau. Die eigentliche Fehlermeldung zeigt der Zynthian dabei nicht.
- **Jetzt gilt:**
  - Lädt der Stand beim Start fehlerfrei, hebt ZynSimple ihn als `last_state.gut.zss` auf.
  - Scheitert er, lädt ZynSimple sofort diesen letzten guten Stand und legt ihn für den nächsten Start zurück. Oben
    steht kurz „↺ Letzter Stand war fehlerhaft – vorigen guten Stand geladen“.
  - Die kaputte Datei landet in `papierkorb/` (die letzten 3), der vollständige Fehler in `snapshot-fehler.log`.
    Die Diagnose „alles“ nimmt ihn mit. So lässt sich die Ursache finden.
  - Scheitert ein anderer Snapshot (z. B. der Auftritts-Stand), wird nur der Fehler gesichert und ein Hinweis gezeigt.

## Neu in Version 11.16 – Handpan klingt wieder im Zynthian

- **Fehler:** Die Handpan am DIN-Eingang ließ oben rechts das kleine **M** blinken. Das ist die MIDI-Anzeige des
  Zynthian; die Töne kamen also an, aber keine Spur spielte sie.
- **Ursache:**
  - ZynSimple stellte den Eingang des als Handpan zugeordneten Geräts auf „mehrere Kanäle gleichzeitig“. Dann spielt eine
    Note nur die Spur, die genau auf dem Kanal der Neotone hört.
  - Bis 11.10 fiel das nicht auf, weil die Zuordnung „Handpan = dieses Gerät“ nie gespeichert wurde. Seit 11.11 (Fehler
    beim Speichern behoben) griff die Umstellung wirklich.
- **Jetzt gilt:**
  - Die Handpan ist ein Instrument und spielt wie früher die **gewählte Spur**. Steht ihr Eingang noch auf „mehrere
    Kanäle“, stellt ZynSimple ihn von selbst zurück.
  - „Mehrere Kanäle“ bekommen nur noch der BeatStep Pro und eine Keytar mit eigenem Kanal. Eine Keytar auf „alle“ braucht
    sie nicht.
  - Teilen sich Handpan und eine Keytar mit eigenem Kanal denselben DIN-Eingang, geht das nicht anders. Hört dann keine
    Spur auf dem Kanal der Handpan, sagt der Bildschirm das, statt stumm zu bleiben: „Handpan spielt auf Kanal … – keine
    Spur hört darauf“.
- **Der eigene Klang der Neotone über das Audiokabel** ist ein eigener Weg. Bühnen-Check → Kachel „Eingang“ zeigt den Pegel
  an der Buchse, „Eingang öffnen“ dreht Soundkarte, Spur und Fader auf.

## Neu in Version 11.15 – aus der Diagnose vom 6.12. abends

- **Ruhebild schont nach Hängern die Grafik.** Auch der neue Teich (11.02) ließ das Mischpult im Ruhebild noch alle
  20–40 s für 2 s stehen (16:28–16:32 und 18:37–18:42). Dabei wartete jedes Mal der X-Server auf die Grafikeinheit,
  bei kaum Last.
  - Nach einem Hänger zeigt das Ruhebild jetzt 10 Minuten lang nur 4 Bilder pro Sekunde, ab drei Hängern 1 Bild pro
    Sekunde.
  - Bleibt es ruhig, läuft es danach wieder normal.
- **Dauertest: keine falsche Rettung mehr beim Start.** Der Merker „Dauertest läuft“ kam erst nach dem Sichern. In den
  ~30 s davor hielt die Wache das für einen Absturz und startete mitten hinein das Mischpult („RETTUNG: keine Oberfläche
  seit 28 s“). Jetzt steht der Merker vom ersten Moment an und bleibt frisch, solange Beenden und Sichern dauern.
- **Mischpult nach der Tekk-Maschine schneller da.** JACK nahm die Oberfläche einmal nicht an. Die Selbstheilung aus 10.99
  hat gegriffen (52 s statt 3 min), greift jetzt aber schon nach 2 statt 3 Fehlversuchen.

## Neu in Version 11.14 – Texte überlappen nicht mehr (Mischpult und DJ-Pult)

In einigen Menüs und Einstellungen standen Texte übereinander oder ragten aus ihren Kacheln, weil ihre Breite nur grob
nach der Zahl der Buchstaben geschätzt wurde. Jetzt wird jeder Text mit der echten Schrift gemessen (Tk), auf die
vorhandenen Zeilen umgebrochen und notfalls mit „…“ gekürzt; ist eine Kachel schmal, wird die Schrift etwas kleiner.

- **Einstellungen:** der Hinweis unter jedem Eintrag bekommt nur so viele Zeilen, wie in die Karte passen – er läuft nicht
  mehr in die nächste Reihe (z. B. „Auftritts-Modus“ über „Bühnen-Check“).
- **Hilfe (?):** die Erklär-Blasen werden so gelegt, dass keine eine andere verdeckt; findet sich daneben kein Platz,
  steht die Blase an der nächsten freien Stelle mit einem gestrichelten Strich zum Element. Beim ersten Start kommt erst
  der Willkommens-Kasten allein, ein Tipp zeigt dann die Blasen. Das Tastenbild kürzt lange Belegungen.
- **Mischpult:** Leiste oben (lange Gerätenamen wie „Streichfett“ werden kleiner statt abgeschnitten), Knöpfe und Kacheln
  (⇄ Apps, Mehr), Gain-Anzeige, Ein- & Ausgänge, Klangteppich-Kopf und Handpan-Steuerung, MIDI-Weg (Legende,
  Pegel-Anzeige), Bühnen-Check-Kopf.
- **DJ-Pult ☰:** alle Kacheln (Startseite, Pads, Apps, Nacht-Analyse …) passen Titel und Unterzeile ein; „Tasten belegen“
  ist eine ruhige Liste (Taste → Funktion, darunter ALT/halten); Einstellungen, Hotkeys, Drehregler-Seite, Tastenbild
  und die Leiste oben kürzen gemessen. Die Zeile „Regler 1/Pfeile …“ unten erscheint nur, wenn sie nichts verdeckt.

Für Entwickler: `ZS_LESBAR=bericht.json python3 tests/fuzz.py 3000 2` (und genauso `tests/dj_einstellungen_test.py`,
`tests/ordner_test.py`) prüft jedes Bild mit dem echten Tk unter Xvfb (Audiowide, 96 dpi) auf Text über Text, Text aus
dem Feld und Text aus dem Bild; `ZS_LESBAR_BILDER=ordner` speichert die Seiten als PNG. Braucht `python3-tk` und `Xvfb`.

## Neu in Version 11.13 – Analyse am PC: so viele Titel zugleich, wie wirklich schneller ist

- **Warum 10.96 sich langsamer anfühlen konnte:** Das PC-Programm (Fassung 2) rechnete so viele Titel zugleich, wie der PC
  logische Kerne hat, minus einen. Jeder Titel braucht aber ffmpeg UND das Analyse-Programm, also schon gut einen ganzen
  Kern. Bei Hyperthreading (zwei logische Kerne je echtem) und nebenher drei Downloads lief der PC damit über.
  - Jeder einzelne Titel brauchte deutlich länger.
  - Insgesamt wurde kaum mehr geschafft.
  - Liefen die Stems am Prozessor (ohne passende Grafikkarte), wurden auch die Stems langsamer.
- **Fassung 3 stellt sich selbst ein:**
  - Sie beginnt mit „echte Kerne − 1“ Titeln zugleich.
  - Sie misst laufend die Titel pro Minute und probiert einen mehr bzw. weniger.
  - Behalten wird, was wirklich schneller ist.
  - Rechnet das Programm gerade Stems am Prozessor, bekommt die Analyse höchstens die Hälfte der Kerne.
  - Im Fenster steht „⌀ X Titel/min mit Y zugleich“.
- **Nachprüfbar:** Jedes Ergebnis nennt dem Zynthian seine Zeiten (laden, warten, rechnen, wie viele zugleich, Kerne). Sie
  stehen in `dj/analyse-pc.log` und kommen mit der Gesamt-Diagnose mit. So sieht man schwarz auf weiß, ob es schneller ist.
- Beide PC-Programme holen sich die neue Fassung beim nächsten Start selbst (Analyse Fassung 3, Stems Fassung 8).

## Neu in Version 11.12 – Live-Mischer: beim Hin- und Hertippen verschwindet nichts mehr

- Wer zwischen den Spuren hin- und hertippte oder mit Tasten und Reglern die Spur wechselte, sah manchmal leere Stellen:
  Die LIVE-Regler rechts oder Teile eines Kanalzugs (Name, Fader) waren verschwunden, bis das Bild einmal ganz neu kam.
  Der Fehler steckte schon länger drin (auch in 11.09).
- Ursache: Beim Neuzeichnen nur der geänderten Teile wurde nach dem „zuletzt gezeichneten“ Element gesucht. Nach einer
  Warnung oder einem Tipp-Hinweis stand dort aber ein altes Element. Dadurch zählte das Mischpult fremde Teile, etwa die
  LIVE-Spalte, zum Kanalzug und löschte sie beim nächsten Tipp mit.
- Jetzt bleibt immer das ganze Bild stehen. Ein Tipp oder eine Taste ändert nur den alten und den neuen Kanalzug und die
  LIVE-Spalte, ohne sichtbares Neuladen. Gilt auch für die kleinen Kanalzüge der Startseite.

## Neu in Version 11.11 – Startseite, Ein- & Ausgänge, Klangteppich in drei Varianten

**Mischpult: Startseite mit Funktionen** (Einstellungen → Anzeige → „Mischpult: Ansicht“, Standard: Startseite)
- Links ein kleiner Mischer: je Spur Name, woher der Ton kommt („🎤 Audio 1+2“, „🎹 MIDI · Kanal 3“, „≈ Klangteppich“),
  Fader mit Pegel, M und S. Namen antippen öffnet alle Spuren mit dieser Spur gewählt.
- Rechts vier Kacheln, jede mit einem Satz, was sie tut:
  - **≈ Klangteppich** (ZS3)
  - **▦ Szenen** (1–8 direkt in der Kachel: tippen = laden, lang = speichern)
  - **● Aufnehmen** (5 s halten)
  - **✥ Live-Effekte** (Freeze, Echo-Wurf, XY-Feld auf der gewählten Spur)
- Oben eine Zeile „Hört auf: …“, also was gerade angeschlossen ist und spielt.
- Unten: alle Spuren, TAP, Panik, Auftritt.
- Die Programme (DJ-Pult, Barden Beats, Tekk, Bard Hero) liegen nicht mehr als großer Knopf hier, sondern unter **⋯** und auf
  **CTRL**.
- **MIXER** schaltet jetzt durch: Startseite → alle Spuren → alle Effekte → Startseite.

**⇄ Ein- & Ausgänge – keine festen Instrumente mehr**
- Eingänge heißen nach ihrem Anschluss (MIDI · DIN-Buchse, MIDI · USB, Audio 1, Audio 2). Darunter steht, was daran hängt.
- Was daran hängt, wird **erkannt**:
  - am Gerätenamen, z. B. Neotone → Handpan/Tonpercussion, BeatStep → Sequencer, KeyStep → Keyboard
  - oder an dem, was ankommt: Takt + mehrere Kanäle = Sequencer, nur Kanal 10 = Drums, großer Tonumfang = Keyboard,
    wenige Töne mit wechselndem Anschlag = Tonpercussion, Pegel am Audio-Eingang = Instrument
- Stimmt etwas nicht: Eingang antippen und von Hand wählen. Im selben Blatt legt man fest, wer **den Klangteppich lenkt**
  und wer die **Ton-Anzeige** bekommt.
- Erreichbar über ⋯ → Ein- & Ausgänge, Einstellungen → Geräte, im Klangteppich über „hört auf“ und auf der Startseite
  über den kleinen Knopf oben rechts. Den muss man **gedrückt halten**, damit man beim Spielen nicht versehentlich
  hineintippt.
- Behoben: Die Zuordnung „Handpan = dieses Gerät“ (Anlernen und MIDI-Weg) wurde bisher gar nicht gespeichert, weil die
  Einstellung als „unbekannt“ abgelehnt wurde. Jetzt bleibt sie.

**Klangteppich: drei Aufbauten zum Vergleichen** (Einstellungen → Anzeige → „Klangteppich: Aufbau“)
- **A · Klar & ruhig** (Standard):
  - Oben steht groß, was spielt und auf welchen Eingang er hört, daneben ❄ Halten (REC) und ● AN (PLAY).
  - Darunter die Richtungen als Reihe und die 8 Klänge als Kacheln mit ihrer Taste (F1–F4, ALT F1–F4).
  - Eine Hilfezeile sagt, was man hier tun kann.
- **B · Signalweg**:
  - Oben Eingang → Klang → Bewegung → Ausgang, jede Stufe antippbar.
  - Eigene Seiten für den Eingang (wer lenkt) und den Ausgang (an/aus, Halten, Lautstärke, Hall, Echo, Raum).
  - Würfeln und Merken gleich auf der Klang-Seite.
- **C · Übersicht zuerst**: Der Klangteppich startet mit vier erklärten Karten (Klänge, Würfeln, Morph, Gesten), F1–F4
  öffnen sie.
- In allen dreien schaltet ZS3 zum nächsten Reiter. Dieselbe Reiter-Taste nochmal zeigt die zweite Seite des Reiters,
  kleine Striche zeigen, wo man ist.
- Keine überlappenden Texte mehr: Die Regler-Erklärung steht in der Hilfezeile statt zweizeilig unter den Reglern.

## Neu in Version 11.10 – 📲 Updates übers Handy: der Zynthian braucht kein Internet mehr für Updates

Die **Zentrale-App für Android (ab 1.3)** lädt Programm-Updates vor, sobald das Handy Internet hat – WLAN oder Mobilfunk –
und bringt sie am Testort über das eigene WLAN „Zynthian“ aufs Gerät. Nur Programm-Updates (ZynSimple, Tekk-Maschine,
Bard Hero), nie Musik oder große Klang-Dateien.

**Zuhause (oder irgendwo mit Internet):**
1. Zentrale-App öffnen – sie lädt von selbst vor („automatisch vorladen“, Standard an; höchstens alle 3 Stunden),
   oder „⬇ Updates jetzt vorladen“ tippen.
2. Warten, bis dort steht „bereit zum Übertragen: ZynSimple 11.10, Tekk 1.24 … (x MB)“.
3. Fertig – das Handy hat alles, was der Zynthian braucht.

**Am Testort (ohne Internet am Zynthian):**
1. Handy mit dem WLAN „Zynthian“ verbinden (QR-Code am Zynthian: Einstellungen → 📶 WLAN).
2. Zentrale-App öffnen → Übersicht → Karte „📲 Updates übers Handy“ → **„📲 An Zynthian übertragen“**.
3. Zuschauen: Tekk-Maschine, Bard Hero, ZynSimple (immer zuletzt) werden übertragen und installiert; danach sind die
   Dateien vom Handy gelöscht. Die Musik spielt weiter (wie beim normalen Update).

**Sparsam:** Die App holt von GitHub nur die Dateiliste mit Prüfsummen (api.github.com) und dann nur die Dateien, die der
Zynthian noch nicht hat (beim letzten Kontakt gefragt; kannte sie ihn noch nicht: alle, ohne Tests und Klänge – bei
ZynSimple etwa 5 MB, sonst meist ein paar Kilobyte). Jede Datei einzeln über raw.githubusercontent.com am festen Commit,
mit Prüfsumme; reißt die Verbindung ab, geht es mit dem Rest der Datei weiter. Bei sehr schwachem Netz (17 kB/s) lädt sie
geduldig weiter, hängt aber nie (Zeitgrenzen, Wiederholen mit Pause, beim nächsten Mal weiter).
(ZIP-Pakete von codeload.github.com erlauben Browsern keinen Zugriff – darum der Weg über einzelne Dateien.)

**Prüfungen am Zynthian:** nur aus dem eigenen Netz (nie über den Fernzugriff), PIN wie immer, nur bekannte Programme,
nie eine ältere oder gleiche Version, nicht im Auftritts-Modus, nicht während einer Installation, keine „..“-Pfade, jede
Datei passt zur Prüfsumme aus der GitHub-Dateiliste, VERSION passt, install.sh und Hauptdatei dabei, genug Platz. Dann
derselbe Weg wie das normale Update (install.sh, SCHRITT-Zeilen, `.vorher`, Neustart des Programms).
Barden Beats kommt per git – sein Update braucht weiter Internet am Zynthian (die App zeigt nur die Version).

**Das Handy müllt nicht voll:** je Programm nur die neueste vorgeladene Fassung; installierte und überholte Fassungen
werden gelöscht; halbe Downloads nach 2 Tagen; höchstens 100 MB (Ältestes zuerst); Sicherungen und Protokolle, die die App
vom Zynthian holt, nur die letzten 3 im Ordner „Download“. Aufgeräumt wird beim Start der App und nach jeder Übertragung,
dazu der Knopf „🧹 Jetzt aufräumen“; angezeigt wird „belegt auf dem Handy: x MB“. Der Speicher liegt im App-Ordner – den
räumt Android nicht von selbst weg (darum braucht es kein „persist()“ wie bei Web-Seiten).

Für Fachleute: Zynthian `dj/handy_update.py` (`/api/update/handy`, `…/vergleich`, `PUT …/datei`, `…/installieren`),
App `Bote.java` (ohne Android-Teile, Test `tests/handy_update_test.py` mit nachgestelltem GitHub und Zynthian).

## Neu in Version 11.09 – Eigenes WLAN des Zynthian: Zentrale und Handy-Seite ohne Internet

Für Orte ohne WLAN und ohne Internet (Proberaum): Der Zynthian spannt sein eigenes WLAN **„Zynthian“** auf und ist darin
immer unter **10.42.0.1** erreichbar – Zentrale `http://10.42.0.1:8091`, Handy-Seite `http://10.42.0.1:8090`.
Kein Handy-Hotspot, kein `zynthian.local`, keine wechselnde Adresse.

**So geht es am Testort (3 Schritte):**
1. Zynthian einschalten. Findet er etwa 60 s lang kein bekanntes WLAN, geht sein eigenes WLAN von selbst auf
   (Schalter „automatisch“, Standard).
2. Am Zynthian: Einstellungen → 📶 WLAN → QR-Code ① mit der Handy-Kamera scannen (oder WLAN „Zynthian“ wählen, Passwort
   steht daneben). Fragt das Handy „Kein Internet – verbunden bleiben?“: **Ja**.
3. Zentrale-App öffnen (findet ihn von selbst) oder QR-Code ② scannen bzw. `10.42.0.1:8091` im Browser.

**Der Schalter** (Mischpult: Einstellungen → 📶 WLAN → „Schalter: …“ antippen, reihum; Zentrale: 📶 WLAN → 📡 Eigenes WLAN):

| Stellung | Was passiert |
|---|---|
| aus | nie ein eigenes WLAN |
| automatisch (Standard) | nur, wenn kein bekanntes WLAN verbunden ist (≈ 60 s nach dem Start bzw. nachdem das Netz weg ist). Ein LAN-Kabel stört nicht – dann läuft es neben dem LAN. Alle 15 min (nur wenn kein Handy dranhängt, keine Musik läuft und der Auftritts-Modus aus ist) schaut er bis zu 45 s, ob ein bekanntes WLAN da ist. |
| immer an | immer. Neben LAN immer; neben einer WLAN-Verbindung nur mit USB-WLAN-Stick – ohne Stick übernimmt das eigene WLAN den eingebauten Chip, die WLAN-Verbindung (z. B. Handy-Hotspot) endet. |
| immer an + Internet teilen | wie „immer an“, dazu kommen Handys über LAN/WLAN des Zynthian ins Internet. Sonst sperrt er das Weiterleiten (Handys nutzen ihr Mobilnetz). |

Dazu in der Zentrale **„Ein Chip für beides (Versuch)“** (Standard aus): eigenes WLAN *und* WLAN-Verbindung auf dem eingebauten
Chip über eine zweite Schnittstelle `uap0`, nur auf dem Kanal des verbundenen Netzes. Klappt es nicht, geht er von selbst
auf den sicheren Weg zurück und versucht es 30 Minuten nicht wieder. **USB-WLAN-Stick:** Steckt einer, der einen
Zugangspunkt kann, macht der Stick das eigene WLAN und der eingebaute Chip bleibt im WLAN – beides gleichzeitig, sicher.
Im Bild steht immer, was gerade läuft und **warum** (z. B. „aus – mit dem bekannten WLAN ‚Handy-Hotspot‘ verbunden“ oder
„übernimmt den eingebauten Chip – ‚Handy-Hotspot‘ endet, weil kein USB-WLAN-Stick steckt“).

**Neu im Mischpult (Einstellungen → 📶 WLAN):** oben alle Adressen des Zynthian groß (eigenes WLAN, LAN, WLAN), die Adressen
für Zentrale und Handy-Seite, QR-Code ① „ins WLAN“ und ② „Zentrale öffnen“, darunter die Zeile 📡 mit Name, Passwort,
Zustand und Grund und dem Schalter. Die Seite zeichnet jetzt flüssig (nur Geändertes). Bedienung wie bisher: Regler/Pfeile
wählen, SEL tippt, BACK zurück.

**Neu in der Zentrale:** Leiste oben „verbunden mit Zynthian 10.42.0.1“; antwortet er nicht mehr, sucht die Seite ihn
selbst (zuletzt bekannte Adressen, 10.42.0.1, das eigene Netz, Hotspot-Netze 192.168.43.x / 172.20.10.x / 10.42.0.x über
`/api/ping`) und wechselt hin – sonst steht dort „nicht gefunden – mit WLAN ‚Zynthian‘ verbinden (Passwort …)“. Am Handy
schmal mit großen Knöpfen; Übersicht mit „📱 Am Handy“ (Mischpult-Fernbedienung :8090, MIDI-Weg, Bühnen-Check, eigenes WLAN),
im Menü „📱 Handy-Seite“. Alles kommt vom Zynthian selbst, nichts aus dem Internet. Manifest + Service Worker sind dabei;
Browser erlauben das Offline-Zwischenspeichern aber nur über https (Fernzugriff) – im eigenen Netz über http ist die
**Zentrale-App für Android** der Weg, der ohne Internet startet.

**Zentrale-App (Android) 1.2:** findet den Zynthian jetzt auch im eigenen WLAN „Zynthian“ (fragt gezielt über das WLAN, auch
wenn Android es mangels Internet links liegen lässt, und bindet sich daran) und im Hotspot dieses Handys (der Hotspot steht
bei Android nicht unter den Netzen – darum fand sie ihn dort bisher nicht). Neuer Knopf „📡 Mit 10.42.0.1 verbinden“.

**Ton:** Das Umschalten macht nur der Funk (NetworkManager, eigener Prozess mit nice 10, ein Hintergrund-Faden im Dienst der
Zentrale). Am Ton-Weg (JACK, ALSA, Soundkarte) ändert sich nichts; im Leerlauf schaut die Wache alle 2 s auf eine Datei und
/sys, nmcli höchstens alle 30 s. Während des Dauertests ändert die Zentrale den Schalter nicht.

Für Fachleute: `zyngemeinsam.netz_ap` (API 2.6), Einstellung `/zynthian/zynthian-my-data/eigenes-wlan.json`, Stand der
Wache `/run/zynsimple-eigenes-wlan.json`, NetworkManager-Profil „Zynthian-WLAN“ (ipv4 shared, 10.42.0.1/24, WPA2), Sperre
fürs Weiterleiten in der nft-Tabelle `zynthian_ap`. Test: `tests/eigenes_wlan_test.py`.
## Neu in Version 11.08 – Handpan-Audio kommt an: Eingang prüfen und mit einem Tipp öffnen

**Das blinkende „M“ oben rechts ist kein Stumm.** Es ist Zynthians MIDI-Lämpchen: Es leuchtet bei jeder MIDI-Note auf,
also auch bei jeder Note der Neotone. Stumm ist ein Kanal nur, wenn unten an seinem Kanalzug das Feld **M** rosa ist.
Ein Tipp darauf schaltet ihn wieder laut.

Der Ton der Handpan über das Klinkenkabel läuft so: **Buchse → Soundkarte → Spur im Mischpult → Summe.** Hängt er
an einer dieser Stellen, zeigt das Gerät jetzt ohne Internet, wo:

- **„Audio Handpan: −23 dB“** steht live im **MIDI-Weg** (oben) und im **Bühnen-Check** (oben). Gemessen wird roh an
  der Eingangsbuchse, vor Kanal, Mute und Fader. Steht dort „still“, kommt an der Buchse nichts an: Kabel, Lautstärke
  der Neotone oder die Soundkarte (siehe unten).
- **Bühnen-Check → Kachel „Eingang“ antippen** öffnet die Seite **Eingang Handpan**:
  - **🔓 Eingang öffnen – alles hörbar machen** (ein Tipp): öffnet die Soundkarte (Eingangswahl auf `VINL1[SE]` =
    Klinke, Pegel auf 50 %, wenn er auf 0 stand, Capture an), schaltet die Handpan-Spur laut und zieht ihren Fader
    hoch, wenn er ganz unten steht. Fehlt die Spur, legt der Tipp „Handpan“ auf Eingang 1+2 an. Hat nur ein anderer
    Eingang Ton, hört die Spur ab dann auch dort. Stumm-Fußschalter dieser Spur ruhen (neu anlernen weckt sie).
  - Eine Zeile sagt in einem Satz, woran es hängt, z. B. „Spur „Handpan“ ist stumm (M)“ oder
    „Soundkarten-Eingang ist zu: ADC Left Input = No Select“.
  - Darunter flache Zeilen **„Soundkarte Eingang: …“**: Pegel mit − / + (5 %), Schalter und Eingangswahl antippen =
    weiter. Jede Änderung wird mit `alsactl store` gespeichert und übersteht den Neustart. Sie gilt für alle
    Programme (Barden Beats, Tekk-Maschine …).
  - BACK = zurück zum Bühnen-Check, nochmal BACK = Mischpult.
- **Soundkarte zu?** Etwa 20 s nach dem Start und dann alle 5 Minuten prüft das Mischpult den Eingang der Soundkarte
  (V5/V5.1: „V5 ADAC“ = HiFiBerry DAC+ADC Pro). Steht die Eingangswahl auf „No Select“, Capture auf aus oder der
  Pegel auf 0, erscheint in der Leiste **„Soundkarten-Eingang zu – antippen“**. Antippen führt direkt zur Seite
  Eingang Handpan. Von selbst aufgedreht wird nie.
- **Kein Automatismus hält die Spur stumm:** Schaltet ein angelernter Stumm-Fußschalter in 3 s öfter als 5-mal, kommt
  der Controller von einem Instrument (die Neotone sendet zu jeder Note Controller) und nicht vom Fuß. Dann ruht diese
  Zuordnung, die Spur wird wieder laut, und eine Meldung sagt es. Ein gemerkter Eingangspegel „ganz zu“ wird beim
  Start nicht mehr wiederhergestellt.
- Der Bühnen-Check-Punkt **Eingang** heißt jetzt „Audio Handpan: −xx dB“ und wird rot, wenn die Soundkarte zu ist oder
  keine laute Spur auf den Eingang hört. Das prüft die Bibliothek `zyngemeinsam.soundkarte` (API 2.5) und gilt
  damit auch in den anderen Apps.

Per SSH, falls nötig: `amixer -c 0 sset 'ADC Left Input' 'VINL1[SE]'`, `amixer -c 0 sset 'ADC Right Input' 'VINR1[SE]'`,
`alsactl store` (Kartennummer mit `aplay -l` prüfen).

## Neu in Version 11.07 – MIDI-Weg aufgeräumt: Kanal-Raster, großer Takt-Schalter, nur aktive Geräte, Handpan/Keytar zuordnen

Gilt im Mischpult und in der Zentrale; die Logik steckt in der gemeinsamen Bibliothek (`zyngemeinsam.midiweg`, API 2.4),
damit Tekk-Maschine, Bard Hero und Barden Beats dieselbe Seite bekommen.

- **Takt-Schalter oben, groß, drei Stellungen:** „**TR-8S gibt den Takt**“ (der Zynthian folgt ihrer Clock) ·
  „**Zynthian gibt den Takt**“ (Master, schickt Clock an DIN-Out) · „**aus**“. Die gewählte Stellung leuchtet (grün mit
  BPM, wenn der Takt kommt, rot „kein Takt!“, wenn nicht). Ein Tipp wählt die Stellung direkt – kein Durchschalten mehr.
  Das Takt-Feld der Leiste oben öffnet den MIDI-Weg gleich mit dem Fokus auf diesem Schalter; in den Einstellungen
  (Spielen) steht dieselbe Zeile „**Takt: …**“ mit demselben Wert. Per Taste lässt sich der Takt weiterhin nie umstellen.
- **Kanal ohne Durchtippen:** Gerät oder Ziel **0,6 s gedrückt halten** (oder mit dem Fokus darauf **SEL halten**) öffnet
  ein Auswahlblatt mit großem Raster: „alle“, 1–16, „erkennen“ – beim Ziel „wie gekommen“, 1–16. Ein Tipp wählt und
  schließt; Regler 1 oder die Pfeile bewegen, SEL (oder Regler 1 drücken) wählt, BACK schließt nur das Blatt.
  Kurz tippen bleibt wie bisher (Kanal eins weiter).
- **Nur aktive Geräte im Bild:** Handpan und Keytar (DIN) stehen immer da; die TR-8S, solange sie den Takt gibt oder
  steckt; andere USB-Geräte nur, wenn sie stecken oder eben gesendet haben. Der **BeatStep erscheint nur, wenn er in den
  letzten 5 Minuten gesendet hat** (oder angepinnt ist). Oben rechts „**alle Geräte zeigen (n)**“ / „**nur aktive zeigen**“.
  Im Auswahlblatt jedes Geräts: **◆ anpinnen** (bleibt immer da) und **verbergen** (bleibt weg, bis „alle Geräte zeigen“).
- **Handpan und Keytar zuordnen:** Im Auswahlblatt von Handpan bzw. Keytar gibt es die Zeile „**Eingang: DIN / USB: …**“
  (antippen = nächster Eingang: DIN, dann jedes bekannte oder steckende USB-Gerät mit Namen); dazu den Kanal im Raster.
  So legst du bewusst fest, welcher Eingang und Kanal die Handpan ist und welcher die Keytar. Das Mischpult übernimmt eine
  feste Zuordnung (Kanal 1–16, Gerät gefunden) auch für Klangteppich und Ton-Anzeige. Unverändert seit 11.06: Töne ohne
  eigenen Kanal gehören der Handpan, die Selbsterkennung wirft keine Zuordnung um. Hinweis: Das Thru zum Streichfett macht
  das Mischpult wie bisher vom DIN-Eingang aus; hängt die Handpan an USB, geht Thru nur über den gemeinsamen MIDI-Verteiler.
- Die Diagnose-Zeilen aus 11.05 (Eingang · Thru · Ausgang) stehen weiter unter der Mitte.
- Die Seite zeichnet flüssig (nur Geändertes), auch das Blatt.
- **Zentrale → MIDI-Weg:** derselbe Takt-Schalter als drei große Knöpfe, „alle Geräte zeigen“, ausgeblendete Geräte mit
  Grund; Gerät/Ziel **halten oder Rechtsklick** = dasselbe Kanal-Raster mit Eingang, anpinnen, verbergen (Pfeiltasten,
  Enter, Esc).

## Neu in Version 11.06 – Handpan und Keytar werden nicht mehr verwechselt

- Hängen Handpan und Keytar beide am DIN-Eingang, gehört jeder Ton, der keinem Gerät mit eigenem Kanal zugeordnet ist,
  **der Handpan** (Lämpchen im MIDI-Weg, Bühnen-Check, „spielt mit“). Die Keytar zählt nur auf ihrem eigenen Kanal.
- Die **Selbsterkennung wirft keine Zuordnung mehr um:** Teilen sich Geräte einen Anschluss, legt nur ein
  ausdrücklicher Wunsch den Kanal fest (im MIDI-Weg die Keytar auf „erkennen“ tippen, dann die Keytar anschlagen, oder
  der Bühnen-Check). Früher nahm die Keytar beim ersten Handpan-Ton deren Kanal, und das Handpan-Lämpchen blieb dunkel.
- Neue Keytar-Einträge starten auf „alle“ statt „erkennen“.

## Neu in Version 11.05 – MIDI-Weg zeigt, wo es hängt · Thru direkt in JACK

- **Drei Diagnose-Zeilen im MIDI-Weg** (unter dem Mischpult-Kasten in der Mitte, ohne Internet ablesbar):
  - „Eingang: 37 · D4 K1 vor 2 s“ – so viele Nachrichten kamen vom DIN-Eingang, die letzte Note mit Kanal.
    Rot „Mithörer läuft NICHT“ bzw. „kein DIN gefunden“ = das Mischpult hört die Buchse gar nicht.
  - „Thru: MIDI_in → MIDI_out (direkt)“ – der Weg zum Streichfett. Rot „AUS – Linie antippen“ oder „an, NICHT verbunden“.
  - „Ausgang: 37 gesendet“ – so viel ging an den Streichfett.
- **Thru direkt in JACK:** Bei „alle Kanäle rein, wie gekommen raus“ (Standard) verbindet das Mischpult den DIN-Eingang
  (ttymidi:MIDI_in) direkt mit dem DIN-Ausgang (ttymidi:MIDI_out), wie früher. Das läuft im Ton-Server selbst, ohne
  dass der Mithörer jede Note anfasst. Mit Kanal-Filter oder Umschreiben (z. B. Streichfett Kanal 5) geht es wie bisher
  über den eigenen Thru-Ausgang des Mischpults. Doppelte Noten gibt es nicht: Bei direkter Verbindung zählt der
  Mithörer nur noch mit.
- Kommt am Streichfett trotzdem nichts an und die Zeilen sagen „Eingang: … · Thru: … (direkt) · Ausgang: …“, dann
  schreibt ttymidi nicht auf die Buchse. In dem Fall hilft der gemeinsame MIDI-Verteiler (Einstellungen → Geräte →
  „⇶ Gemeinsamer MIDI-Verteiler“), der die Buchse selbst liest und schreibt wie die Tekk-Maschine.

## Neu in Version 11.04 – Handpan → Streichfett geht wieder (MIDI-Thru)

**Was war:** Die Handpan kam am Zynthian an (das „M“ blinkte), aber am Streichfett kam nichts an, auch nicht mit allen
Kanälen. Im MIDI-Weg stand die Linie Handpan → Streichfett auf **aus**, ohne dass du sie ausgeschaltet hattest:
- Der Dauertest drückt in Tekk-Maschine und Barden Beats wahllos Tasten. Deren Menüzeile „MIDI-Thru“ gilt seit 10.89 für
  alle Programme (eine Datei `midi-weg.json`), und genau diese Datei hat der Dauertest danach nicht zurückgespielt.
- Bei der ersten Übernahme der alten Einstellungen konnte ein „Thru aus“ aus Barden Beats oder der Tekk-Maschine
  gewinnen, weil das Mischpult seinen Schalter vorher gar nicht gespeichert hatte.
- Bei ausgeschaltetem Thru startete das Mischpult seinen MIDI-Mithörer gar nicht, darum blieb auch das Handpan-Lämpchen
  im MIDI-Weg dunkel. Kanal rein/raus durchschalten konnte daran nichts ändern.

**Jetzt:**
- **Thru ist immer an, außer du schaltest es selbst aus** (Linie im MIDI-Weg antippen). Beim ersten Start von 11.04
  geht ein Thru, das auf „aus“ stand, **einmal von selbst wieder an**; deine Kanäle bleiben, wie sie sind.
- Die Übernahme alter Einstellungen schaltet Thru nie mehr aus.
- **Während des Dauertests ändert niemand den MIDI-Weg** (nur erkannte Kanäle werden gemerkt), und der Dauertest sichert
  `midi-weg.json` vorher und spielt sie danach zurück.
- Linie oder Kanal im MIDI-Weg umgestellt → das Mischpult verbindet **sofort** neu, ohne Neustart. Beim Öffnen der Seite
  MIDI-Weg läuft der Mithörer immer, damit die Lämpchen stimmen.
- Ein verwaistes „Handpan-Töne weitergeben an“ (das Gerät gibt es nicht mehr) macht das Thru nicht mehr stumm, das
  DIN-Thru springt ein.
- Neues Protokoll `zynsimple/midi-thru.log` (kommt mit „Alle gespeicherten Meldungen senden“): eine Zeile je Änderung,
  z. B. „MIDI-Thru: an · Kanal rein alle → raus wie gekommen · Mithörer läuft: ja · verbunden von DIN-5 MIDI
  (ttymidi:MIDI_in) nach ttymidi:MIDI_out · weitergegeben 128 · letzte Note Kanal 1 Note 62 …“.

**Wenn es trotzdem still bleibt:** PAD → MIDI-Weg: Ist die Linie Handpan → Streichfett glutfarben (an)? Steht beim
Streichfett „wie gekommen“ oder der Kanal, auf den er hört? Leuchtet bei „Handpan“ (auf „alle“ gestellt) das Lämpchen,
wenn du anschlägst? Dann in der Zentrale „Alle gespeicherten Meldungen senden“: `midi-thru.log` zeigt, wo es hängt.

## Neu in Version 11.03 – Das Ruhebild bleibt für immer an

**Fehler:** Nach einer Weile ohne Eingabe wurde das Bild schwarz – der Zynthian wirkte wie im Standby. **Ursache**
(Hänger-Berichte vom 6.12., 12:31 und 12:49, im Diagnose-Repo): Der Zynthian hat ein eigenes **Energiesparen**
(`ZYNTHIAN_UI_POWER_SAVE_MINUTES`, am V5 ab Werk 10 Minuten). Kommt so lange keine Eingabe und ist der Ausgang leise,
schaltet er per `powersave_control.sh` den Bildschirm (DPMS) und das Hintergrundlicht aus und stellt den Prozessor auf
Sparflamme. Das Mischpult-Ruhebild lief dahinter ins Schwarze weiter. Zusätzlich hat der X-Server der Zynthian-Oberfläche
ab Werk einen eigenen Bildschirmschoner/DPMS, den bisher niemand abgeschaltet hat.

Jetzt (der Zynthian-Code bleibt unverändert, nur Einstellungen):
- **Mischpult:** beim Start stellt ZynSimple das Energiesparen des Zynthian sofort auf „aus“ (läuft es gerade, wird es
  beendet – Bild, Licht und Prozessor wieder an) und speichert `ZYNTHIAN_UI_POWER_SAVE_MINUTES=0` in den
  Zynthian-Einstellungen; dazu `xset s off -dpms s noblank` in der Mischpult-Sitzung (`zynsimple/bild_an.py`).
- **Vor jedem Start der Zynthian-Oberfläche** wird das Hintergrundlicht eingeschaltet (falls es aus dem Energiesparen
  heraus aus geblieben ist); das DJ-Pult tut das in seiner Sitzung ebenso.
- **Die Wache prüft jede Minute** in jedem Programm (Mischpult, DJ-Pult, Tekk-Maschine, Bard Hero, Barden Beats), ob
  Bildschirmschoner oder DPMS wieder an sind, das Bild aus ist, das Hintergrundlicht aus oder die Helligkeit 0, oder der
  Prozessor auf Sparflamme steht – und schaltet alles wieder an. Im Protokoll (`wache.log`, kommt mit jedem
  Fehlerbericht) steht dann eine Zeile `BILD war aus oder drohte auszugehen: …` mit dem Grund. Kostet ein `xset q` je
  Minute.
- **systemd-logind** tut bei Untätigkeit nie etwas (`/etc/systemd/logind.conf.d/zynsimple-bild.conf`, IdleAction=ignore).
- **Neue Einstellung** ⋯ Mehr → Einstellungen → Anzeige → **„Bild aus nach“: nie** (Standard) · 10 min · 30 min · 1 h.
  Wer Strom oder Wärme sparen will, wählt eine Zeit – dann schaltet der Zynthian im Mischpult nach so langer Ruhe Bild,
  Tastenlicht und Prozessor herunter, und die Wache lässt das Bild in allen Programmen in Ruhe (Marke
  `zynsimple/.bild-darf-aus`). Achtung: Die Sparflamme des Prozessors kann Ton-Aussetzer bringen – auf der Bühne „nie“.

Nicht geändert: das Konsolen-Abdunkeln (`consoleblank`) betrifft nur die Textkonsole, nicht die Programme unter X.

Tests: `tests/bild_an_test.py` (Standard „nie“, Zynthian-Energiesparen sofort und dauerhaft aus, gewählte Zeit, Marke,
Sitzungs-Skript, kein Programmteil schaltet das Bild ab) und `tests/bild_wache_test.sh` (Wache mit Attrappen für xset,
X-Server, Hintergrundlicht und Prozessor).

## Neu in Version 11.02 – Ruhebild: die Ente schwimmt wieder flüssig

**Fehler:** Im Ruhebild des Mischpults sprang die Ente zentimeterweit, das Bild ruckelte. **Ursache:** Tk zeichnet je Bild
das Rechteck neu, das alle Änderungen umschließt – samt allem, was darin liegt. Auch nach 10.99 (nur noch verschieben statt
neu bauen) bewegten sich in jedem Bild Dinge in allen Ecken (Funken über den ganzen Schirm, Schilf links *und* rechts,
Modulations-Linien über die volle Breite, die Glut), also wurde jedes Bild fast der ganze Schirm neu gezeichnet. Am Gerät
kommt der X-Server dabei immer wieder ~2 s nicht nach (Hänger-Berichte: Xorg wartet in `dma_fence_default_wait`). Und weil
die Ente streng nach der Uhr lief, stand sie nach so einem Hänger 45–50 px (über 1 cm) weiter.

Neu gebaut (`zynsimple/teich.py`):
- **Jede Figur wird einmal angelegt und danach nur verschoben** (coords/itemconfig), auf ganze Pixel – eine Bewegung unter
  einem Pixel zeichnet nichts neu. Teilchen (Bugwelle, Hall-Ringe, Echo-Pulse, Funken) haben feste Plätze.
- **Je Bild bewegt sich nur, was nah beieinander liegt:** Ente, Bugwelle, Hall-Ringe. Schilf, Seerosen, Wellen, Glut,
  Funken und Modulation rücken in eigenen, gegeneinander versetzten Takten weiter (2–12× pro Sekunde, je ≤ 3 px).
  Funken steigen jetzt rund um die Ente auf, die Modulations-Linien schwingen über dem Teich.
- **Bewegung aus der echten Zeit, ohne Sprünge:** kommt ein Bild zu spät, rückt die Animation höchstens 0,08 s vor
  (Ente ≤ 3 px); die verpasste Zeit wird weich mit höchstens 1,5-facher Geschwindigkeit nachgeholt, mehr als 4 s Rückstand
  wird verworfen. Auch die Wende der Ente ist jetzt weich (sie dreht sich durch, statt umzuklappen).
- **25 Bilder pro Sekunde** in gleichmäßigem Takt (die Rechenzeit des Bildes geht von der Pause ab). **Läuft Musik,
  hat der Ton Vorrang:** dann 15 Bilder pro Sekunde, gleiche Geschwindigkeit. Pegel und Effekte werden im Ruhebild nur
  noch 5× pro Sekunde abgefragt.

Gemessen (Tk mit Xvfb, 800 x 480, PC; am Pi entsprechend mehr):

| | 10.98 | 11.01 | 11.02 |
|---|---|---|---|
| Bilder pro Sekunde | 16 | 14 | 25 (15 bei Musik) |
| Ente: Sprung je Bild (normal) | ≤ 1,6 px | ≤ 1,9 px | ≤ 1 px |
| Ente: Sprung nach 2 s Hänger (1280 x 720) | 51 px | 46 px | 3 px |
| neu gezeichnete Fläche je Bild (Mittel) | 100 % | 46–61 % | 6 % still · 25 % alle Effekte |
| Rechenzeit je Bild (Mittel) | 10–16 ms | 4–9 ms | 1,4–2,7 ms |
| CPU Mischpult + X-Server im Ruhebild | 16–23 % | 6–11 % | 4–7 % (bei fast doppelter Bildrate) |

Test: `tests/ruhebild_test.py` (simulierte Uhr mit verspäteten Bildern von 0,3/2/6 s: keine Figur springt mehr als 4 px,
gleichmäßiger Vorschub, nichts wird neu angelegt; Last je Bild: Tk-Aufrufe, neu zu zeichnende Fläche, Rechenzeit).

## Neu in Version 11.01 – Der Beat bleibt in der Hand: Hotkeys gelten auch in Menüs · DJ-Menü zeigt, was läuft

**Hotkeys auch in Menüs (Mischpult und DJ-Pult).** Ist ein Menü, eine Liste oder eine Einstellungsseite offen, wirken die
Tasten und Regler so wie auf der zuletzt benutzten normalen Seite (Mischpult: Mischer oder Klangteppich; DJ-Pult: Mixxx).
Dem Menü gehören nur die Tasten, die es selbst braucht:

| Taste im Menü | wirkt auf |
|---|---|
| ▲ ▼ ◀ ▶ | das Menü (wählen) |
| SEL | das Menü (antippen) |
| Regler 1 drehen / drücken | das Menü (wählen / antippen) |
| BACK | kurz zurück · 3 s System-Menü · 10 s Notausgang – wie immer |
| MENU | schließt das Menü (zurück auf die letzte Seite) |
| **alles andere**: F1–F4, ALT + …, PLAY, STOP, TEMPO, REC (5 s halten = Aufnahme), Regler 2–4 (drehen und drücken) | wie auf der letzten Seite |
| MIXER, CTRL, ZS3, PAD (Fenster-/Ebenen-Tasten) | nur **antippen tut nichts** (kein Fensterwechsel); **halten + Taste** wirkt wie auf der Seite – dann auch Pfeile/SEL als Nummern-Tasten und Regler 1 |

- Beispiele: im ⋯-Menü F1 = Effekt 1 an/aus, PLAY = Echo-Wurf, Regler 3 = dritter Live-Regler; im DJ-Menü PLAY = Deck A
  ▶/❚❚ (früher: PLAY = SEL), F1–F4 = Pad-Effekte, CTRL halten + Regler = Effekte.
- **Licht:** im Menü leuchten genau diese Tasten – Pfeile gold, SEL warmweiß, BACK kupfer, der Rest wie auf der letzten
  Seite; Fenster-Tasten matt. Alles aus *einer* Karte (Mischpult: `karte_mischer()`, `klang_karte()`, `karte_menue()`).
- **Tastenkarte im Bild:** eine Fenster-Taste im Menü länger als 0,22 s halten zeigt alle Tasten mit ihrer Wirkung.
- **Tasten-Echo:** was eine Taste im Menü auslöst, steht kurz oben (Mischpult: in der Titelzeile, DJ-Pult: oben rechts).
- In „⇄ Apps“ schließt CTRL wie bisher (nochmal CTRL = zu). Bildschirm-Tastatur, Hotkey anlernen, Effekt-Regler, MIDI-Weg
  und Bühnen-Check bleiben wie sie sind (dort brauchen die Tasten ihre eigene Bedeutung).
- Für alle Apps in der gemeinsamen Bibliothek (API 2.2): `tasten.MenueWeiche`, `tasten.menue_durchreichen`,
  `tasten.menue_karte` – Tekk-Maschine, Barden Beats und Bard Hero können dieselbe Regel übernehmen
  (siehe `gemeinsam/LIESMICH.md`).

**DJ-Pult: im ☰-Menü sieht man, was läuft.** Über allen Seiten des DJ-Menüs (dort sind keine Tracks zu sehen) steht jetzt
oben die „Was spielt gerade“-Leiste (▶, Tempo, Takt-Quelle, Handpan → Streichfett, Ton, CPU/°C, Auftritts-Modus) und
darunter **je laufendem Deck ein Fortschrittsbalken** mit Titel (kurz) und Restzeit „−1:23“.
- **Kurz vor dem Ende blinkt der Balken rot** – Standard die letzten 30 s, einstellbar unter ☰ → ⚙ Einstellungen →
  Ansicht → „Lied-Ende im Menü rot blinken“ (aus · 10 · 20 · 30 · 45 · 60 s).
- In der Trackansicht (Mixxx) bleibt alles wie bisher.
- Die Daten kommen wie beim DJ-Helfer aus Mixxx (Länge, Stelle, Play jede Sekunde); dazwischen läuft die Zeit im Bild weiter.
  Den Titel sucht ein Hintergrund-Faden einmal je Lied in der Bibliothek – nichts wartet.

## Neu in Version 11.00 – zweiter Dauertest vom 6.12. (9:25–11:08): 10.99 kommt jetzt wirklich aufs Gerät

- **10.99 war nie auf dem Gerät.** Der neue Test des DJ-Starts lief im GitHub-Test ohne Root-Rechte und scheiterte
  dort, darum blieb „Stabil“ auf 10.98 – der zweite Dauertest zeigte deshalb wieder Ruhebild-Hänger und ein DJ-Pult,
  das 3-mal gar nicht und 4-mal erst im zweiten Anlauf kam. Jetzt weicht der Start auf eine Sperre in `/tmp` aus, wenn
  `/run` nicht beschreibbar ist (nie mehr still aussteigen), und der Test läuft auch ohne Root.
- **Bühnen-Check schaltet im Dauertest den Auftritts-Modus nicht mehr an.** Die Zufallstasten öffneten in der
  Tekk-Maschine zweimal den Check, und der schaltete am Ende den Auftritts-Modus ein (Updates gesperrt, Diagnose-Upload
  ruhte). Im Dauertest bleibt er aus; der Punkt sagt „Dauertest läuft – Auftritts-Modus bleibt aus“.
- **Dauertest-Bericht genauer:**
  - Kommt ein Programm nicht oder erst im zweiten Anlauf, steht dabei, wer in der Zeit welches Programm gestartet oder
    beendet hat (Journal aller Programme und JACK, offene systemd-Aufträge). Auch „erst im zweiten Anlauf“ bekommt
    jetzt den ganzen Kontext samt Start-Protokoll.
  - Die Ruckler-Arten von Barden Beats zählen nur noch diesen Abschnitt. Bisher standen dort die letzten 120 Einträge
    der Bühne („xrun 116“), obwohl es je Runde 1–7 echte Ruckler waren.

## Neu in Version 10.99 – Fehler aus dem Dauertest vom 6.12. behoben

- **Ruhebild im Mischpult flüssig.** Das Ruhebild (Teich mit Ente) hat bisher 20-mal pro Sekunde das ganze Bild gelöscht
  und neu gebaut. Der Bildschirm kam nicht hinterher, und das Mischpult „stand“ die ganze Nacht alle paar Sekunden für 2 s
  (über 400 Hänger-Meldungen). Jetzt bewegt es nur noch, was sich bewegt (Ente, Schilf, Funken), mit 15 Bildern pro Sekunde.
- **DJ-Pult startet nach dem Mischpult wieder.** Im Dauertest kam das DJ-Pult siebenmal nach 3 min nicht. Der Start wartete,
  bis das Mischpult weg war, und das konnte ewig dauern. Jetzt gilt:
  - Der Start beendet das vorige Programm selbst, nach 25 s notfalls hart.
  - Er kann nicht mehr still abgebrochen werden und versucht es bis zu dreimal.
  - Jeder Schritt steht in `/tmp/zynsimple-dj-start.log`, und der Dauertest-Bericht zeigt diese Zeilen.
  - Ruft eine App den Start auf, läuft er losgelöst von ihr, damit er beim Beenden der App nicht mitstirbt.
- **Mischpult hängt nicht mehr in der Start-Schleife.** Nimmt JACK die Oberfläche nicht an („Failed to initialise
  zynmidirouter“, die Oberfläche startet dann alle 10 s neu), startet die Wache nach 2 solchen Meldungen JACK und das
  Mischpult neu. Das passiert höchstens alle 3 min und steht im Wache-Protokoll.
- **Im Dauertest rechnet der Zynthian keine Stems.** Demucs brauchte während des Tests ständig fast zwei Kerne. Das
  verfälschte die Messung und bremste die Wechsel. Nach dem Test geht es von selbst weiter, der PC darf im Test weiterrechnen.
- Der Dauertest-Bericht nennt bei einem Programm, das nicht startet, auch den Zustand der anderen Programme.
  „deactivating“ heißt: Das Programm hängt beim Beenden. Der zweite Anlauf (10.98) beendet auch solche Programme.

## Neu in Version 10.98 – Dauertest mit Prüfer: ein hängendes Programm reißt die anderen nicht mehr mit

- **Prüfer während jedes Programms:** Alle 10 s schaut der Dauertest nicht nur, ob das Programm läuft, sondern ob es noch
  bedienbar ist (Mischpult: die Oberfläche antwortet; DJ-Pult: Mixxx ist da; Barden Beats: die Seite meldet sich noch –
  zeigt Chromium „Da ist etwas schiefgelaufen“, schweigt sie). Zweimal hintereinander nicht bedienbar → im Bericht
  „HÄNGT … läuft, aber nicht mehr bedienbar“ mit Begründung, und das Programm wird hart beendet. Der Test geht dann
  gleich mit dem nächsten Programm weiter.
- **Prüfer vor jedem Wechsel:** Bevor das nächste Programm drankommt, wird das vordere noch einmal geprüft. Hängt es, wird es
  hart beendet (erst freundlich, nach 15 s mit KILL), und sein Abschnitt im Bericht bekommt den Vermerk.
- **Zweiter Anlauf:** Kommt ein Programm nach 90 s nicht, weil das alte noch festhängt, beendet der Test das alte hart und
  startet das neue noch einmal („erst im zweiten Anlauf gestartet“). Bisher wartete er 3 min, und danach luden oft auch die
  folgenden Programme nicht mehr.
- Dazu passt Barden Beats 1.12: dort startet die Brücke Chromium von selbst neu, wenn die Seite 40 s schweigt – auch
  außerhalb des Dauertests.

## Neu in Version 10.97 – 📁 Ordner im DJ-Pult: Interpret ▸ Album ▸ Titel

Die Titelliste ist lang – jetzt gibt es sie auch als Ordner:

- **Öffnen:** 📁 oben rechts (links neben ☰), **ALT + ZS3**, oder ☰ → ⚙ Einstellungen → Bibliothek → 📁 Ordner.
  Als Hotkey frei belegbar („📁 Ordner“ unter Titel).
- **Ordner sind zu:** Du siehst nur die Interpreten (A–Z, „The“ und Groß/Klein egal), rollst zum gesuchten,
  öffnest ihn, dann das Album, dann wählst du den Titel. Rechts die Buchstaben A–Z zum Hinspringen per Finger.
  Ein Interpret mit nur einem Album öffnet das Album gleich mit. Sampler stehen unter dem Album-Interpreten
  („Various“), beim Titel steht, wer singt. Titel ohne Album stehen im Ordner ihres Dateiordners.
- **Oben „▾ Alle aufklappen“** zeigt alles offen (die lange Liste), „▸ Alle zuklappen“ wieder nur die Interpreten.
- **Tasten:** Regler oder ▲ ▼ wählen (halten rollt immer schneller) · ▶ oder SEL öffnet einen Ordner · ◀ schließt ihn ·
  BACK geht eine Ebene hoch und schließt, ganz oben schließt BACK die Ordner.
  **Auf einem Titel: ◀ = Deck A, ▶ = Deck B, SEL = freies Deck** – wie in der Liste. Per Finger: „◀ A“ / „B ▶“ in
  der Zeile, oder den gewählten Titel nochmal antippen = freies Deck.
- Bei jedem Titel stehen BPM und Tonart (Schreibweise wie unter ⚙ Einstellungen → Tonart schreiben als).
- **Nach dem Laden** zeigt die Titelliste das ganze Album; **„▤ Ganze Liste“** in den Ordnern (oder ✕ im Suchfeld)
  zeigt wieder alle Titel. In ein Deck, das gerade spielt, wird aus den Ordnern nie geladen – dann steht der
  Titel oben in der Liste, ◀/▶ zweimal lädt ihn trotzdem.
- Beim nächsten Öffnen bist du wieder dort, wo du zuletzt warst (offene Ordner, gewählter Titel).

## Neu in Version 10.96 – Analyse am PC schneller, Mischpult stockt nicht mehr beim Stems-Rechnen

- **Der PC wartet nicht mehr aufs WLAN.** Laden und Rechnen sind jetzt getrennt: drei Titel kommen gleichzeitig übers
  WLAN, und der PC hält ein paar fertig geladene Titel auf Vorrat. Jeder Rechenkern bekommt sofort den nächsten Titel,
  statt erst auf die Übertragung zu warten. Das PC-Programm (Fassung 2) holt sich die Neuerung beim nächsten Start selbst.
- **Der Zynthian schickt Dateien direkt aus dem Kernel** (sendfile): schneller und fast ohne Rechenlast – das Mischpult
  merkt davon nichts.
- Im PC-Fenster steht jetzt, wie viele Titel gerade rechnen, laden oder bereitliegen, und wie schnell das WLAN liefert.
- **Rechnet der Zynthian Stems selbst (kein PC da) und das Mischpult stockt, macht das Trennen 10 Minuten Platz.** In der
  Diagnose vom 6.12. stand das Bild alle 17 s für gut 2 s, genau solange Demucs lief. Jetzt hält der Stems-Dienst an, sobald
  der Hänger-Wächter etwas meldet, und macht danach von selbst weiter. In der Zentrale steht dann „die Oberfläche stockte –
  10 min Rücksicht“.

## Neu in Version 10.95 – Stems am PC auch während des Dauertests

- Der PC baut die fertige Stem-Datei schon selbst zusammen und schickt nur diese eine Datei – der Zynthian legt sie bloß
  ab. Darum rechnet der PC jetzt auch während des Dauertests Stems weiter (wie die Analyse seit 10.94). Nur vier lose
  Spuren von einer alten PC-Fassung würde der Zynthian selbst zusammenbauen – die warten bis nach dem Test.
- Der Dauertest-Bericht nennt jetzt auch, ob nebenher Stems vom PC kamen.

## Neu in Version 10.94 – Analyse am PC läuft auch während des Dauertests

- **Der PC analysiert weiter, während der Dauertest läuft.** Bisher hieß es „am Zynthian wird gerade gespielt“, weil der Test
  die Programme spielen lässt. Im Dauertest verteilt der Zynthian jetzt trotzdem Titel an den PC und nimmt die Ergebnisse an –
  das ist nur Dateien schicken und empfangen. Die DJ-Bibliothek liest er dabei ohne Sperre, damit Mixxx (DJ-Pult im Test)
  nie auf ihn warten muss. Außerhalb des Tests gilt weiter: wird gespielt, ruht die Analyse.
- **Nichts geht verloren, nichts wird zurückgesetzt:** Was der PC während des Tests liefert, wird nur vorgemerkt. Am Ende
  spielt der Test erst seinen Stand von vorher zurück (Sterne, Tempo, Hotcues …) und nimmt erst danach seine Sperre weg – dann
  trägt der Zynthian die vorgemerkten Ergebnisse ein. Titel, die während des Tests neu in die Bibliothek kamen, fasst das
  Zurückspielen ohnehin nicht an.
- **Vormerken für tausende Titel:** Jedes vorgemerkte Ergebnis ist jetzt eine eigene kleine Datei (statt einer großen
  Sammeldatei, die bei jedem Titel komplett neu geschrieben wurde) – schont die Karte bei einer ganzen Nacht Analyse. Eine
  alte Sammeldatei wird beim nächsten Einspielen übernommen.
- Der Dauertest-Bericht sagt, ob nebenher ein PC analysiert hat (wichtig, falls es Aussetzer gab).

## Neu in Version 10.93 – Bluetooth: Doktor, sichtbarer Zynthian, WiiM übers WLAN

- **🩺 Prüfen & reparieren** (Bluetooth-Seite am Gerät, in der Zentrale und im DJ-Pult-Menü) geht jede Schicht von unten
  durch und repariert, was gefahrlos geht: Funkchip da? Funk gesperrt (rfkill) → entsperren. BlueZ da? Dienst läuft → sonst
  starten. Hat der Funkchip nur die Platzhalter-Adresse 43:45:C0:00:1F:AC (dann benutzt ihn BlueZ gar nicht) → eine feste
  Adresse setzen (aus der Firmware, sonst WLAN-Adresse + 1; nach jedem Neustart wieder). Einstellungen von BlueZ: klassisches
  Bluetooth *und* LE („dual“ – nur „le“ findet keine Lautsprecher), schnelles Verbinden, Koppeln ohne PIN. Eingeschaltet,
  sichtbar als „Zynthian“, Musik-Profil (A2DP) angemeldet? Am Ende ein Bericht im Diagnose-Ordner (geht mit den
  Fehlerberichten hoch). Im Auftritts-Modus wird nur geprüft. „Bluetooth-Ton einrichten“ ruft den Doktor danach von selbst auf
  und holt, wenn nötig, auch BlueZ selbst.
- **Suchen** dauert jetzt 12 s, und der Zynthian ist dabei 5 Minuten lang selbst sichtbar („wird auch nicht selbst erkannt“).
- **📶 Netz-Lautsprecher:** Die Suche findet WiiM (und andere LinkPlay-Geräte wie Arylic, Audio Pro) auch im WLAN. Antippen =
  die Musik geht übers WLAN hin – ohne Koppeln, in voller Qualität (MP3 320 kbit/s), ca. 1–2 s Verzögerung, also nur zum
  Anhören. Lautstärke ± regelt den WiiM selbst, Trennen stoppt ihn. Technisch: Ausgang → zita-j2a → ALSA-Loopback → ffmpeg →
  `http://<zynthian>:8095/zynthian.mp3`, der WiiM holt sich das ab.
- **WiiM per Bluetooth koppeln:** Der WiiM bleibt an seinem zuletzt gekoppelten Handy hängen und ist dann für andere unsichtbar.
  In der Zentrale schaltet „🎧 koppeln“ neben dem WiiM ihn selbst in den Kopplungs-Modus (Eingang kurz WLAN, dann
  Bluetooth) und sucht. Vorher am Handy Bluetooth aus. Ohne Zentrale: WiiM-App → Eingang Bluetooth → „Enter Pairing Mode“.
- Der Bluetooth-Dienst fragt im Leerlauf nur noch alle 20 s nach (vorher alle 5 s) – spart Rechenzeit.

## Neu in Version 10.92 – MIDI-Weg: Einstellungen aus Barden Beats richtig übernommen

- Die einmalige Übernahme alter Einstellungen in den gemeinsamen MIDI-Weg las bei Barden Beats den falschen Schlüssel
  fürs MIDI-Thru (`thru` statt `midiThru`) – ein dort ausgeschaltetes Thru kam als „an“ an. Behoben.
- Der Takt aus Barden Beats (`takt` in `imres/optionen.json`: Slave / Master / aus) wird jetzt mit übernommen
  (Slave → Takt kommt von außen, Master → App führt). Stand in ZynSimple schon ein Takt, gilt weiter der.
- Wirkt nur, wenn der MIDI-Weg noch nie angelegt wurde (`midi-weg.json` fehlt); ein bestehender MIDI-Weg bleibt, wie er ist.

## Neu in Version 10.91 – REC: Aufnahme nur noch mit 5 s Halten (in allen Programmen)

**Neue Regel für das ganze Gerät:** REC startet oder stoppt eine Aufnahme **nur, wenn du die Taste 5 Sekunden am Stück
hältst.** Ein versehentlicher Druck nimmt nie mehr etwas auf und beendet nie eine laufende Aufnahme.

- **So sieht es aus:** Nach einem kurzen Moment erscheint ein Ring „● REC – weiter halten → Aufnahme starten (3 s)“, der
  sich füllt; das REC-Licht füllt sich dabei von matt zu hellem Rot und **blinkt kurz**, wenn die Aufnahme umschaltet.
  **Läuft eine Aufnahme, pulsiert REC rot.**
- **Abbrechen:** vor den 5 s loslassen oder **eine andere Taste / einen Regler** benutzen – dann passiert nichts.
- **Mischpult:** REC **antippen** (kürzer als knapp eine halbe Sekunde) = **❄ Freeze an/aus** wie bisher – Freeze schaltet
  jetzt beim Loslassen um, damit ein langer Druck für die Aufnahme nichts einfriert. **REC 5 s halten = Set-Aufnahme
  an/aus** (die gleiche Aufnahme wie der ● REC-Knopf unten). „Freeze, solange gedrückt“ liegt nicht mehr auf REC – dafür
  gibt es den ❄-Knopf in der LIVE-Spalte (halten = nur solange gedrückt) oder einen eigenen Hotkey (Einstellungen → Hotkeys).
- **● REC-Knopf** unten im Mischpult: Finger 5 s drauf lassen. Kurz antippen zeigt nur den Hinweis.
- **Auf den anderen Seiten des Mischpults** (MIDI-Weg, Bühnen-Check, Einstellungen …) gilt REC 5 s halten ebenso;
  im Klangteppich bleibt REC „Halten“ (dort wird nichts aufgenommen).
- **DJ-Pult:** REC 5 s halten = Set aufnehmen an/aus (gespeichert unter DJ-Sets); die Hinweisleiste zeigt einen Balken
  „▰▰▰▱▱ weiter halten → Aufnahme starten (3 s)“.
- **Eigener Hotkey „Aufnahme an/aus“** (Mischpult und DJ-Pult): löst ebenfalls erst nach 5 s Halten aus.
- **Handy-Seite (Port 8090) → ⏺ Aufnahmen:** neuer Knopf **„● REC – 5 s gedrückt halten“** mit Balken, der sich füllt
  (Finger wegnehmen oder wegwischen = abbrechen; am Ende kurz Vibration). Er zeigt, ob gerade aufgenommen wird.
  Bewusst kein Schiebe-Knopf: dieselbe Bewegung wie am Gerät, und Scrollen kann nichts auslösen.
- **Auto-Aufnahme** des ganzen Auftritts (Einstellungen → Spielen) startet weiter von selbst; beenden: REC 5 s halten.
- **Für alle Apps** (Tekk-Maschine, Bard Hero, Barden Beats …): die gemeinsame Bibliothek bringt die Regel mit –
  `tasten-grund.json` (REC = „5 s halten: Aufnahme an/aus“), `tasten.REC_HALTEN_S = 5.0` und die Hilfsklasse
  `tasten.HalteTaste` (Fortschritt, Text, LED). API bleibt 2 (nur ergänzt), Unterversion 2.1 – Apps prüfen
  `tasten.HAT_HALTETASTE`. Beschreibung: `gemeinsam/LIESMICH.md`.

## Neu in Version 10.90 – Zynthian-Stems am PC: einmal einrichten, nie mehr herunterladen

- **Einmal einrichten:** In der Zentrale „🖥 Stems am PC rechnen – einrichten“ (oder „Am PC analysieren lassen“) laden und
  doppelklicken. Der Einrichter legt das Programm fest nach `%LOCALAPPDATA%\ZynStems`, setzt **„Zynthian-Stems“ auf den Desktop
  und ins Startmenü**, startet es – und **löscht sich danach selbst**. Dabei räumt er auch alle früheren Kopien weg
  („Zynthian-Stems (1).bat“, „(2)“ … im Download-Ordner). Wer noch einen alten Einrichter hat: einmal starten genügt, er
  rüstet das Gleiche nach.
- **Danach nichts mehr herunterladen:** Sobald der PC sich einmal gemeldet hat, heißt der Knopf in der Zentrale
  **„▶ Stems am PC rechnen“** und startet das Programm direkt (Link `zynstems://…`; der Browser fragt beim ersten Mal, ob er
  „Zynthian-Stems“ öffnen darf – „immer erlauben“ anhaken). Läuft es schon, kommt das offene Fenster nach vorn – es gibt nie
  zwei. „neu einrichten“ daneben lädt den Einrichter noch einmal, falls etwas klemmt.
- **Updates kommen weiter von selbst:** Bei jedem Start holt das Programm seine neueste Fassung vom Zynthian (wie bisher),
  inzwischen auch den Starter selbst.
- **Neue IP-Adresse?** Das Programm versucht die gemerkte Adresse, dann `zynthian.local:8091`; der Knopf in der Zentrale
  bringt die aktuelle Adresse mit.
- **„Mit Windows starten“** (im Programm unter Sicherung): startet unauffällig mit Windows, klein in der Taskleiste. Dann
  laufen Stems, Analyse und die tägliche Sicherung von selbst, sobald der Zynthian im WLAN ist – ohne dass du etwas startest.
  Ist der Zynthian nicht da, wartet es still. Im Auftritts-Modus und während gespielt wird, gibt der Zynthian ihm nichts.
- **Sicherheit:** Am PC wird kein Port nach außen geöffnet – das Programm fragt nur selbst beim Zynthian nach. Die Absprache
  „läuft schon?“ geht über 127.0.0.1 (nur dieser PC). Eine Adresse aus dem `zynstems://`-Link übernimmt es nur, wenn sie im
  Heimnetz liegt (192.168.…, 10.…, 172.16–31.…, Tailscale 100.64–127.…, …local), und sie landet nie ungeprüft in einem Befehl.

## Neu in Version 10.89 – Mischpult: „Was spielt gerade“-Leiste, MIDI-Weg als Bild, Bühnen-Check, Auftritts-Modus statt Sperre

**Wichtig für heute:** Der MIDI-Weg Handpan → Streichfett läuft genau wie bisher (ttymidi + MIDI-Thru im Mischpult, der
gemeinsame Verteiler bleibt aus). Neu ist nur, dass du ihn siehst und an EINER Stelle einstellst.

- **Leiste oben im Mischpult** (52 px): siehe „Bedienung am Zynthian“. Die Kanalzüge rücken dafür ein Stück nach unten.
  Ein roter Takt („TR-8S? · kein Takt!“) heißt: Takt-Quelle ist „TR-8S führt“, aber es kommt keine Clock an.
- **MIDI-Weg (PAD oder Takt-/Handpan-Feld antippen):** links die Geräte (Handpan, Keytar, BeatStep Pro, TR-8S, erkannte
  USB-Geräte) mit Kanal und Lämpchen (letzte Note, Takt, still), in der Mitte das Mischpult („hört mit“), rechts die Ziele
  (Streichfett am DIN-Ausgang, Zynthian). Linien: Glut = geht weiter (Thru), Violett = spielt mit, Gelb = Takt.
  - Gerät antippen = Kanal weiter: alle → **erkennen** (der erste Ton legt den Kanal fest) → 1 … 16.
  - Ziel antippen = Kanal raus weiter (z. B. Streichfett Kanal 5). Linie antippen = an/aus.
  - **Takt-Schalter oben = Takt-Quelle** (TR-8S gibt den Takt · Zynthian gibt den Takt · aus, seit 11.07). Nur hier (und
    in der Zentrale) umstellbar, nie per Taste; die Einstellung „Takt: …“ führt hierher.
  - Regler 1 = Thru-Kanal rein, Regler 2 = Streichfett-Kanal raus, SEL tippt an, BACK zurück, PAD = Bühnen-Check.
  - Gilt für alle Programme (eine Datei `midi-weg.json`); stellt ein anderes Programm oder die Zentrale um, übernimmt
    das Mischpult es von selbst.
- **Bühnen-Check (PAD zweimal, ⇄ Apps → ✓ Bühnen-Check, Einstellungen → Spielen/Auftritt):** prüft echt am Gerät:
  1. Handpan kommt an – **schlag die Handpan an** (ihr Kanal wird dabei erkannt),
  2. Testnote C3 an den Streichfett-Kanal – **F1 klingt / F2 nicht** (kein Dialog: ohne Antwort nach 20 s gelb),
  3. Takt der TR-8S 3 s zählen, 4. Pegel am Ausgang, 5. Eingang, USB-Geräte, CPU/°C/Strom, Platz (Stunden Mitschnitt),
  6. am Ende ist der **Auftritts-Modus an**.
  Oben ein großes Urteil (grün „Bereit“ / rot „Noch nicht bereit“), unten EIN Satz „Was tun“ zum ersten roten Punkt.
  PLAY = nochmal prüfen. Das Ergebnis steht im Protokoll (für den Fehlerbericht).
- **Auftritts-Modus ist jetzt der EINE Begriff** – die „🔒 Sperre“ unten heißt jetzt „🔒 Auftritt“: tippen = Auftritts-Modus
  an (keine Updates, nichts im Hintergrund), **lang drücken = aus**. Die frühere Bedien-Sperre (nur Fader, Mute, Szenen,
  Panik) gibt es weiter als Einstellung **„Auftritts-Modus schützt das Mischpult“** (Einstellungen → Auftritt, Standard aus).
  „Updates für heute sperren“ (Zentrale) hält jetzt auch die Update-Suche des Mischpults an.
- **Behoben:** Einstellungen → Geräte → „MIDI-Thru: Kanal rein/raus“ und „MIDI-Thru an der DIN-Buchse“ meldeten
  „Unbekannte Einstellung“ und speicherten nichts – jetzt wirken sie (und landen im MIDI-Weg).
- **Zentrale:** neue Seite **🎹 MIDI-Weg** – dasselbe Bild zum Antippen, alle Einstellungen als Liste und der
  Bühnen-Check (die Testnote schickt dort nur der gemeinsame Verteiler – sonst im Mischpult prüfen). „Alles aktualisieren“
  holt jetzt zuerst die gemeinsame Bibliothek, dann die Programme, ZynSimple zuletzt.
- **Gemeinsame Grund-Karte der Tasten** (gilt künftig in jeder App): PLAY Start/Stop · STOP Panik · REC Aufnahme ·
  TEMPO Tap · BACK kurz zurück / 3 s System / 10 s Notausgang · MENU Menü · ALT Schnellgriffe · F1–F4 Halte-Effekte ·
  PAD/CTRL/MIXER/ZS3 = die vier Fenster der App. Im Mischpult angeglichen: **PAD** ist jetzt ein Fenster (MIDI-Weg).
  Bewusst noch nicht angeglichen, um nichts zu brechen, was du live benutzt: REC = ❄ Freeze und PLAY = ↯ Echo-Wurf im
  Mischpult (das Mischpult hat keinen eigenen Transport; Set-Aufnahme bleibt der ● REC-Knopf unten).

## Neu in Version 10.88 – gemeinsame Bibliothek 2: ein MIDI-Weg, Leiste, Bühnen-Check, Auftritts-Modus für alle

**Für dich am Gerät ändert sich mit dieser Version noch nichts Sichtbares** – sie legt das Fundament, das alle Programme
(Mischpult, DJ-Pult, Tekk-Maschine, Bard Hero, Barden Beats) gleich bedienen soll. Der bisherige MIDI-Weg (ttymidi,
MIDI-Thru Handpan → Streichfett) bleibt genau wie er ist; der gemeinsame MIDI-Verteiler bleibt aus.

- **Ein MIDI-Weg für alle Programme:** Thru, Kanäle, Geräte und Takt-Quelle stehen jetzt in EINER Datei
  (`/zynthian/zynthian-my-data/midi-weg.json`). Beim ersten Start werden deine bisherigen Einstellungen einmal übernommen
  (Mischpult, gemeinsame MIDI-Einstellungen, Tekk-Maschine, Barden Beats, Bard Hero) – die alten Dateien bleiben liegen.
  Was im Mischpult unter Einstellungen → Geräte steht (Thru an/aus, Kanal rein, Kanal raus), gilt weiter und landet im
  MIDI-Weg.
- **DJ-Pult: nur noch EIN Leser an der DIN-Buchse.** Folgte das DJ-Pult dem Takt von außen („TR-8S führt“), öffnete es
  die DIN-Buchse zusätzlich zum MIDI-Thru – zwei Leser teilen sich die Bytes zufällig (die Handpan-Noten kamen dann
  zerstückelt beim Streichfett an). Jetzt reicht das MIDI-Thru die Takt-Bytes an den Takt-Folger weiter.
- **WLAN/LAN** steckt jetzt in der gemeinsamen Bibliothek (`zyngemeinsam.netz`), damit Tekk-Maschine und Bard Hero
  dieselbe, erprobte Fassung bekommen. Bedienung unverändert.
- Für Entwickler: `gemeinsam/LIESMICH.md` (API je Modul: `midiweg`, `zustand`, `auftritt`, `buehne.BuehnenCheck`,
  Grund-Karte in `tasten`, Teil-/Git-Update und „Bibliothek zuerst“ in `update`, `netz`, `midi.DinLeser`, `zg_laden`),
  `gemeinsam/beispiel_app.py` (Leiste, MIDI-Weg-Seite, Bühnen-Check, Grund-Karte). API-Version 2, alles aus 1 bleibt.
## Neu in Version 10.87 – Gesamtfortschritt bei Bandcamp, Analyse und Stems

- **Bandcamp-Download:** über dem Balken des aktuellen Kaufs steht jetzt ein Gesamtbalken für alles, was geladen werden soll, dazu „Gesamt 43 % · Kauf 3 von 7“. Der laufende Kauf zählt anteilig mit (Download und Auspacken). Kommen unterwegs Käufe dazu, rechnet die Anzeige sie mit ein.
- **BPM/Tonart-Analyse und Stems:** in der Zentrale unter „Hintergrund“ steht „Gesamt 37 % · Titel 12 von 31 · noch ~1 h 20 min“.
  - Die Restzeit wird aus der gemessenen Dauer der schon fertigen Titel geschätzt, darum erst nach ein paar Titeln.
  - Ist alles erledigt, beginnt der nächste Schwung wieder bei 0 %.
- Das kostet keine Leistung: Es werden nur Zahlen verrechnet, die ohnehin da sind.

## Neu in Version 10.86 – Bandcamp: gekaufte Alben werden zuverlässiger erkannt

- Alben, die du **als Platte, Kassette oder CD mit Download** gekauft hast, galten in Playlists als „nicht in deiner Sammlung“, weil Bandcamp dafür eine andere Nummer meldet. Jetzt wird auch über die Album-Nummer und notfalls über Künstler + Album bzw. Künstler + Titel abgeglichen.
- **Versteckte Käufe** (in deiner Bandcamp-Sammlung ausgeblendet) werden jetzt mitgeholt.
- Ist etwas gekauft, aber ohne Download, steht dort jetzt „gekauft, aber ohne Download“ statt „nicht in deiner Sammlung“.
- Damit es wirkt: in der Zentrale unter Bandcamp einmal **„↻ Sammlung neu holen“** tippen.

## Neu in Version 10.85 – Bandcamp: Bereich mit Shift wählen

- In der Zynthian-Zentrale (Bandcamp) kannst du jetzt **Shift halten und einen Haken klicken**: Alle Lieder vom zuletzt geklickten Haken bis zu diesem werden mit angehakt. Ist der geklickte Haken danach aus, werden alle dazwischen abgehakt.
- Gilt für die Sammlung und für die Titel einer Playlist. Lieder ohne Download oder solche, die gerade geladen werden, bleiben ausgelassen.

## Neu in Version 10.84 – Klangteppich: echte Aufnahmen, flüssig, Regler, Knopf im Mischer

- **Echte Aufnahmen:** Die meisten Instrumente spielen jetzt echte Aufnahmen – Cello, Geige, Bratsche, Kontrabass,
  Chor, Flöte, Shakuhachi, Okarina, Panflöte, Englischhorn, Orgel, Akkordeon, Kalimba, Mbira, Celesta, Marimba,
  Glockenspiel, Harfe, Hackbrett, Koto, Sitar, Weingläser, Didgeridoo … Die Geräusche (Wind, Regen, Wellen, Feuer,
  Tropfsteinhöhle, Klangschale, Tempel) ebenso. Sie kommen aus der Klangsammlung von **Barden Beats** auf dem Gerät
  (sonst einzeln aus dem Netz) und werden einmal im Hintergrund vorbereitet (oben steht „Echte Aufnahmen: 12/45“,
  rund 80 MB). Während gespielt wird und im Auftritts-Modus ruht das. Bis eine Aufnahme bereit ist, spielt die
  gerechnete Fassung. Auf der Würfel-Seite zeigt „● Aufnahme“, was echt klingt. Neu im Sortiment: Harfe, Mbira,
  Marimba, Koto, Shakuhachi, Englischhorn, Akkordeon, Renaissance-Orgel, Kontrabass; neu im Würfel auch Zither,
  Psalter, Streichpsalter, Handglocken, Röhrenglocken, Cello Tremolo, Klarinette, Horn. Herkunft und Lizenzen:
  `zynsimple/klang/LIZENZ-AUFNAHMEN.txt`.
- **Flüssig:** Beim Klicken wird nur noch geändert, was sich ändert – das Bild baut sich nicht mehr bei jedem Tipp neu
  auf (`zynsimple/glatt.py`, für alle neuen Seiten gedacht).
- **Knopf im Mischpult:** rechts neben den Spuren, unter „＋ Spur“, steht jetzt **≈ KLANG** – grün, wenn der
  Klangteppich spielt. Die Taste **ZS3** leuchtet ebenso (grün = spielt) und öffnet ihn jetzt auch, wenn man sie etwas
  länger drückt (vorher wirkte nur ganz kurzes Tippen).
- **Drehregler:** kurz **drücken** = zurück auf den Grundwert (Hall 100 %, Lautstärke 80 % …). **Gedrückt halten und
  drehen** = was der Regler einstellt durchschalten, gemerkt je Seite (goldener Punkt = umbelegt). Neue Einstellungen
  dafür: Helligkeit, Oktave, Geräusche (Lautstärke der Atmosphäre), Raumgröße, Stereo-Breite, Echo-Zeit – dazu
  Lautstärke, Hall, Echo, Überblenden, Wildheit, Trägheit, Drift, Haltezeit. Auf der Auswahl- und der Gesten-Seite
  bleiben Regler 1/2 Wähl-Regler (drücken = antippen).

## Neu in Version 10.83 – Hauptspeicher wechseln, Sticks übernehmen, formatieren

Die Karte in der Zentrale heißt jetzt **Hauptspeicher (USB-Stick, Festplatte, SSD)**. Bisher hatte jedes weitere
Laufwerk keine Knöpfe mehr, sobald schon ein Stick als Speicher eingerichtet war. Jetzt gibt es bei jedem Laufwerk:

- **★ Als Hauptspeicher – alles von „…“ hierher umziehen**: Die neue Festplatte oder SSD wird Hauptspeicher. Ist sie
  leer oder fabrikneu, bekommt sie vorher das Zynthian-Format. Alles vom bisherigen Speicher (Musik, Stems, Aufnahmen,
  Sicherungen) zieht mit Fortschritt um. Bis zum Umschalten spielt alles wie gewohnt vom alten Stick, erst ganz am Ende
  wird umgeschaltet; die Pfade bleiben dieselben. Auf dem alten Stick bleibt alles als Kopie. Dafür müssen beide
  eingesteckt sein.
- **Bricht der Umzug ab** (Strom weg, Laufwerk gezogen): Der alte Stick bleibt einfach Hauptspeicher. Stecken wieder
  beide, geht es von selbst dort weiter, wo es stand (oder **▶ Weitermachen**). **✕ Umzug abbrechen** verwirft ihn.
- **⇢ Inhalt auf den Hauptspeicher übernehmen**: kopiert, was auf einem Stick liegt. Bei einem früheren
  Zynthian-Speicher kommen alle Ordner an ihre Stelle. Sonst kommt die ganze Musik mit Covern in „MUSIK gekauft“, mit
  denselben Ordnern wie auf dem Stick. Schon Vorhandenes wird übersprungen. Gleicher Name mit anderem Inhalt bleibt als
  „… (Stick)“ daneben. Auf dem Stick wird nichts gelöscht.
- **Formatieren**: löscht alles auf dem Laufwerk und legt das Zynthian-Format an. Dafür zweimal tippen. Der
  Hauptspeicher selbst lässt sich nie formatieren.
- **SSDs an NVMe oder SATA** werden jetzt auch gefunden (bisher nur USB). Das Laufwerk, von dem der Zynthian startet,
  taucht nie auf.
- Im Auftritts-Modus gibt es keine Umzüge und kein Formatieren. Während eines Umzugs ruhen Analyse und Stems.

Also für den Wechsel vom Stick auf die neue Platte: Platte einstecken → ↻ Neu suchen → „★ Als Hauptspeicher – alles …
hierher umziehen“. Danach kann der Stick ab oder mit „Formatieren“ wieder frei gemacht werden.

## Neu in Version 10.82 – Klangteppich: Hintergrundklänge zur Handpan

Mehr Klangvielfalt auf der Bühne, nur mit der Handpan gespielt. **ZS3** im Mischpult öffnet den Klangteppich
(auch ⋯ → „≈ Klangteppich“ und der Knopf ≈ KLANG neben den Spuren). Er spielt in eine eigene Spur „Klangteppich“ im Mischpult (Fader, Mute, Effekte wie
jede Spur; sie wird beim ersten Einschalten angelegt). Die Handpan hört er direkt – angelernt unter Einstellungen →
Geräte → „Handpan (MIDI) anlernen“, sonst die DIN-Buchse. Der Streichfett kann wie bisher daneben mitspielen.

Vier Seiten, unten je ein Knopf, **ZS3** schaltet weiter, **BACK** oder **MIXER** führt ins Mischpult:

- **Auswahl** – das feste Sortiment, auf einen Blick lesbar: links 8 Richtungen in ihrer Farbe (Streicher, Stimmen,
  Glanz, Erde, Luft, Tasten, Tiefe, Natur), rechts ihre 8 Klänge groß. Instrumente (♪, z. B. Cello, Kalimba, Tanpura,
  Bansuri, Rhodes), Vibes (≈, z. B. Nebelwald, Tempel, Sternenstaub, Gewitter) und Geräusche (∿, Regen, Meer, Wind,
  Feuer, Höhlentropfen, Donner). Antippen oder **F1–F4** / **ALT + F1–F4** spielt sofort, weich überblendet.
  ▲ ▼ = Richtung, ◀ ▶ = Klang, **SEL** = spielen. Gemerktes steht unter „Eigene“ (✕ legt es in den Papierkorb).
- **Würfel** – **F1** (oder **PAD**, auf jeder Seite) baut einen neuen Vibe aus Fläche, Stütze und Funke, oft mit
  Atmosphäre, und gibt ihm einen Namen. Die Schichten stehen da (was spielt, wie es auf deine Töne reagiert).
  **F2** zurück, **F3** Richtung fürs Würfeln, **F4** merken. Regler 1 = Wildheit.
- **Morph** – vier Ecken (Instrumente oder Vibes). Die Handpan lenkt: hohe Töne ziehen nach oben, tiefe nach unten,
  kräftige Schläge nach rechts, leise nach links – gemessen an deinem eigenen Spiel, die Tonhöhe an den Tönen deiner
  Handpan. Der Punkt gleitet mit der **Trägheit** (Regler 1) hinterher. **Treiben** wandert zusätzlich von selbst
  (Drift, Regler 2), **Fest** bleibt, wo du ihn hinsetzt (Finger, Pfeile). **F1–F4** würfeln eine Ecke neu,
  **ALT + F1–F4** legen den jetzigen Klang hinein, eine Ecke antippen = ihr nächster Klang. **SEL** = Morph an/aus.
- **Gesten** – steuern nur mit der Handpan: einen Ton **halten**, **2×** oder **3× tippen** oder **zwei Töne
  zusammen**. Zeile antippen (oder **SEL**) und die Geste vorspielen – fertig. Ab Werk: tiefsten Ton halten = nächster
  Klang, höchsten Ton halten = würfeln. Der Zynthian misst, wie lange deine Handpan Töne „gedrückt“ meldet, und
  verlangt fürs Halten deutlich länger – normales Spielen löst nichts aus. Meldet sie das Loslassen gar nicht, steht
  das da (dann Tippen oder Zusammen nehmen). Regler 2 = Haltezeit. Gesten wirken auch, wenn die Seite nicht offen ist.

Überall: **PLAY** = Klangteppich an/aus, **REC** = Halten (alles klingt weiter), **STOP** = Panik (auch hier),
Regler 3 = Lautstärke, Regler 4 = Hall. Die Tasten leuchten in der Farbe der Richtung; was gerade spielt, hell.
Grundton und Tonleiter (für Bordun, Akkorde, Tropfen) nimmt er von den Tönen deiner Handpan, sonst von der Band-Tonart.

Technik: Der Ton entsteht im kleinen Klangkern (`zynsimple/klang/klangkern.c`, eigenes JACK-Programm). Er wird beim
Update übersetzt (sonst beim ersten Einschalten; fehlen gcc/JACK-Kopfdateien, werden sie geholt – nicht im
Auftritts-Modus). Wird es eng, spielt er mit weniger Stimmen statt auszusetzen; ohne Lebenszeichen der Oberfläche
blendet er nach 30 s aus und beendet sich. Zustand in `klangteppich.json` (übersteht Neustart und Dauertest).
Lautstärken der Einträge sind gemessen und angeglichen (`klang/lautheit_messen.py`).

## Neu in Version 10.81 – Bluetooth besser (für zuhause und unterwegs)

**Wichtig vorweg: Bluetooth ist nur für zuhause und unterwegs – nie für die Bühne.** Es hinkt immer hinterher; auf der Bühne
spielt der Kabelausgang. Das steht jetzt auch auf jeder Bluetooth-Seite.

- **Latenz „sicher“ oder „knapp“** (🎧 Bluetooth → Knopf „Latenz“, Zentrale → Bluetooth): „knapp“ nimmt kleinere Puffer
  (spart gut 50 ms). Gibt es dabei Aussetzer, geht der Zynthian von selbst eine Stufe sicherer (knapp → mittel → sicher) und
  sagt das. Standard: „sicher“.
- **Codec von selbst:** Der beste, den Gerät und Zynthian beide können, wird gewählt und angezeigt (z. B. „Codec LDAC“).
  Was das installierte bluez-alsa kann, wird am Gerät erkannt. Mit dem Debian-Paket (bookworm) sind das **SBC (als SBC-XQ)
  und LDAC** – aptX, aptX HD und FastStream erst mit einer neueren Fassung, AAC und aptX LL/Adaptive gar nicht.
  Bei „sicher“ zählt die Klangqualität (LDAC vor SBC), bei „knapp“ die Verzögerung (SBC vor LDAC).
- **Verzögerung wird angezeigt**, z. B. „ca. 230 ms – zum Anhören gut, zum Mitspielen zu langsam“ (Puffer + was bluez-alsa
  meldet bzw. Erfahrungswert des Codecs).
- **Alle Arten von Geräten:** Kopfhörer, Ohrhörer (True Wireless), Lautsprecher, Autoradio, Bluetooth-Empfänger, Soundbar
  und Streamer (z. B. WiiM) – jedes mit eigenem Symbol. Koppeln geht ohne PIN, sonst probiert der Zynthian 0000 und 1234.
  Es wird nur das Musikprofil (A2DP) benutzt, nie das Telefonprofil. Gekoppelte Geräte gelten als „vertraut“ und verbinden
  sich von selbst wieder. Ist das gewählte Gerät nicht da, aber ein früher benutztes verbunden, spielt es dort.
- **Bluetooth-Sender am USB** (z. B. aptX-LL-Sticks, die sich als USB-Soundkarte melden) erscheinen als „🔌 Bluetooth-Sender (USB)“
  in der Geräteliste – antippen wie ein Bluetooth-Gerät. Damit sind auch aptX LL und unter 100 ms möglich.
- **Lautstärke** am Gerät (AVRCP), wo es geht, sonst in Software (Zentrale: „+ lauter / − leiser“).
- **Abriss:** Die Brücke wird sauber abgebaut, der Zynthian verbindet mit Pausen neu (30 s, 1, 2, 5 min) – der Ton im
  Zynthian läuft dabei immer weiter.

## Neu in Version 10.8 – gemeinsame Bibliothek für alle Apps

**Was du davon hast:** Mischpult, DJ-Pult, Tekk-Maschine, Bard Hero, Barden Beats (und jede künftige App) bekommen eine
gemeinsame Bibliothek „zyngemeinsam“. Was bisher jede App für sich gebaut hat – DIN-Buchse und MIDI-Thru, MIDI-Kanäle,
Bluetooth, Tasten und LEDs, Updates, Einstellungen – liegt jetzt an EINER Stelle. Ein Fix wirkt dann sofort überall
(der Handpan-Fix musste bisher dreimal gebaut werden). Die anderen Apps werden in den nächsten Versionen Schritt für Schritt
umgestellt; bis dahin arbeiten sie wie bisher.

- **MIDI-Kanäle gelten für alle Apps:** Einstellungen → Geräte („MIDI-Thru an der DIN-Buchse“, „Kanal rein“, „Kanal raus“)
  stehen jetzt in einer gemeinsamen Datei; dieselben Zeilen gibt es in der Zentrale → 🎹 MIDI-Verteiler.
- **DIN-Geschwindigkeit richtig an jeder Stelle:** Mit dem Overlay „midi-uart“ wird wie bisher 38400 eingestellt (= 31250 an
  der Buchse), ohne Overlay jetzt echte 31250 – auch im DJ-Pult (MIDI-Thru und Takt an der DIN-Buchse). Geht das nicht,
  steht es laut im Protokoll statt still falsch zu laufen.
- **Neu, Standard AUS: der gemeinsame MIDI-Verteiler.** Ein Dienst liest die DIN-Buchse als einziger und verteilt an alle
  Programme (Zynthian bekommt sie über denselben „ttymidi“ wie bisher). MIDI-Thru Handpan → Streichfett macht er direkt
  beim Lesen. Nie mehr zwei Leser an der Buchse. Solange Tekk-Maschine, Barden Beats oder DJ-Pult vorne sind, gibt er die
  Buchse an sie ab (wie bisher).
  - **Einschalten:** Einstellungen → Geräte → „⇶ Gemeinsamer MIDI-Verteiler“ → „Einschalten“, zweimal tippen
    (oder Zentrale → 🎹 MIDI-Verteiler → „Gemeinsamen MIDI-Verteiler einschalten“, zweimal tippen).
  - **Zurückschalten:** dieselbe Zeile → „Ausschalten“ (zweimal tippen) – dann gilt wieder genau der bisherige Weg.
  - **Fällt er aus,** startet sofort wieder ttymidi, und nach 20 s schaltet die Wache ganz auf den bisherigen Weg zurück
    (Zeile zeigt „RÜCKFALL“). Erst nach dem Gerätetest mit Handpan → Streichfett ausprobieren.
- **Updates für heute sperren:** Zentrale → 🎹 MIDI-Verteiler → „Updates für heute sperren“ – bis Mitternacht sucht und installiert
  kein Programm, das die gemeinsame Bibliothek nutzt, ein Update (der Auftritts-Modus sperrt wie bisher auch).
- **Bluetooth** kommt jetzt aus der gemeinsamen Bibliothek – Bedienung unverändert.
- Für Entwickler: `gemeinsam/LIESMICH.md` (neue App anschließen) und `gemeinsam/beispiel_app.py`.

## Neu in Version 10.7 – MIDI-Kanäle frei wählbar

- Einstellungen → Geräte:
  - **„⇥ MIDI-Thru: Kanal rein“** – alle Kanäle oder nur Kanal 1–16 werden weitergegeben.
  - **„↦ MIDI-Thru: Kanal raus“** – wie gekommen, oder alles auf Kanal 1–16 umschreiben. Beispiel: die Handpan sendet auf
    Kanal 1, der Streichfett hört auf Kanal 5 → „Kanal raus: 5“.
  - Antippen schaltet weiter (alle → 1 → 2 … → 16 → alle).
- Gilt im Mischpult und im DJ-Pult (dort ab dem nächsten Start des DJ-Pults). Tekk-Maschine und Barden Beats haben dieselben
  Einstellungen in ihren eigenen Menüs.

## Neu in Version 10.6 – die DIN-Buchse gehört dem Programm vorne

- **Ursache der Handpan-Probleme am 5.12.:** Auf dem Zynthian liest der Dienst „ttymidi“ die DIN-MIDI-Buchse immer mit – für
  das Mischpult. Tekk-Maschine, Barden Beats und DJ-Pult lesen die Buchse selbst. Zwei Leser an einer Buchse teilen sich die
  Bytes zufällig: Noten der Handpan kamen zerstückelt an, und zum Streichfett ging nichts sauber hinaus.
- **Jetzt:** Ist Tekk-Maschine, Barden Beats oder das DJ-Pult vorne, hält ZynSimple „ttymidi“ an – die Buchse gehört dann
  allein diesem Programm (mit seinem MIDI-Thru zum Streichfett). Ist das Mischpult vorne, läuft „ttymidi“ wie gewohnt.
  Der Wechsel dauert höchstens 2 s.
- Abschalten (nur für Sonderfälle): in `zynsimple.json` `"din_uebernahme": false`.

## Neu in Version 10.5 – MIDI-Thru an der DIN-Buchse

- **Was am DIN-Eingang ankommt (Handpan, Keytar), geht jetzt von selbst an den DIN-Ausgang** – z. B. an den Streichfett.
  Bisher ging das nur, wenn man unter Einstellungen → Geräte eine Handpan angelernt und ein Ziel gewählt hatte; ohne das kam
  am Streichfett nichts an.
- Gilt im **Mischpult** und im **DJ-Pult**. Die Tekk-Maschine und Barden Beats haben ihr eigenes MIDI-Thru bekommen
  (Tekk-Maschine 1.04, Barden Beats 1.8).
- Weitergegeben werden nur Noten, Regler, Programmwechsel, Pitchbend und Aftertouch – keine Clock, kein SysEx.
- Abschalten: Einstellungen → Geräte → „⇄ MIDI-Thru an der DIN-Buchse“. Ist dort „Handpan-Töne weitergeben an“ eingestellt,
  gilt das eigene Ziel.

## Neu in Version 10.4 – Updates leise

- Ein Update installiert sich jetzt mit der niedrigsten Priorität beim Schreiben auf die Karte und bei der Rechenzeit.
  Läuft dabei Musik (Tekk-Maschine, DJ-Pult …), müssen deren Speicherstände nicht mehr warten.

## Neu in Version 10.3 – nie auf die SD-Karte warten

- Gleich nach dem Start lädt ein Hintergrund-Faden alles, was das Mischpult erst später braucht (Seiten, Programmwechsel,
  Update, Ruhebild …). Vorher wurde das beim ersten Gebrauch im Bedien-Faden von der Karte gelesen – ist die Karte gerade
  langsam (ein Update schreibt, 4.12.: 27 s für eine kleine Datei), hätte die Oberfläche stehen können. In der
  Tekk-Maschine ist genau das passiert (behoben in Tekk 1.03).
- Dauertest-Bericht: Ist im Mischpult keine Spur mit Klangerzeuger geladen, steht dort jetzt „Ton-Prüfung übersprungen“
  statt „Ton kam an: nein“ – das war kein Fehler.

## Neu in Version 10.2 – Ursache der Webconf-Abstürze behoben, Fernzugriff auf Port 8443

- **Die Ton-Aussetzer sind weg:** Die Dauertests am 4.12. nach 9.8 liefen über 3 Stunden mit **0 Aussetzern** in Tekk-Maschine,
  DJ-Pult und Barden Beats.
- **Ursache gefunden:** Die Zynthian-Einstellungsseite (Webconf) will seit Zynthian 2610 zusätzlich HTTPS auf Port 443
  anbieten. Dort saß aber schon der **Fernzugriff** (Tailscale Funnel) – die Webconf brach mit „Address already in use“
  ab und startete 2900× neu. 9.8 hat sie nur angehalten; jetzt ist der Grund weg.
- **Der Fernzugriff zieht auf Port 8443 um** – von selbst, beim nächsten Abgleich (spätestens nach einer Minute). Die
  Adresse ist jetzt `https://zynthian.<dein-tailnet>.ts.net:8443` – die Zentrale zeigt sie unter „Fernzugriff“. Ein altes
  Lesezeichen ohne `:8443` bitte ersetzen; die Zentrale-App übernimmt die neue Adresse von selbst.
- Danach startet die Zynthian-Einstellungsseite wieder normal (unter `http://zynthian.local`).
- Wache: zählt ihre eigene Messung (`ps`) nicht mehr bei den rechenstärksten Prozessen mit; das Webconf-Protokoll zeigt auch Port 443.

## Neu in Version 10.1 – Bluetooth am Gerät

- **Mischpult:** Einstellungen → System → **🎧 Bluetooth** (gleich unter 📶 WLAN). **DJ-Pult:** ☰ → SYSTEM → **🎧 Bluetooth**
  (neben 📶 WLAN). Beide Seiten sehen gleich aus und laufen über dem Ton – Mischpult, Effekte und Mixxx spielen weiter.
- **Oben der Stand:** welches Gerät, verbunden ja/nein, „Musik über Bluetooth“ an/aus – und rot „noch nicht eingerichtet“,
  solange die Pakete fehlen.
- **Knöpfe:** „🔍 Geräte suchen“ (etwa 10 s; das Gerät vorher in den Kopplungs-Modus bringen) · „▶ Musik auch über
  Bluetooth“ bzw. „■ Trennen“ · „⚙ Bluetooth-Ton einrichten“ (nur solange nicht eingerichtet; einmalig, braucht Internet,
  dauert einige Minuten).
- **Geräteliste:** Gerät antippen = koppeln und verbinden (bis zu einer Minute, oben steht „verbindet mit …“). Rechts neben
  gekoppelten Geräten „✕ vergessen“ – **nochmal tippen = vergessen** (springt nach 4 s zurück), keine Rückfrage.
- **Bedienung:** Drehregler/Pfeile wählen, SEL oder Regler drücken tippt, BACK zurück; Touch geht überall. Tastenlicht wie in
  jeder Liste: Pfeile gold, SEL grün, BACK rot, STOP bleibt Panik.
- **Nie warten:** Suchen, Verbinden und Einrichten laufen im Hintergrund (eigener Prozess `dj/bluetooth.py` mit Zeitgrenze,
  gemeinsamer Verwalter `dj/bluetooth_verwalter.py`); die Oberfläche bleibt bedienbar, auch wenn Bluetooth hängt.
- **Sperren:** Während eines Dauertests öffnet die Seite nicht und ändert nichts. Im Auftritts-Modus wird nichts
  installiert („einrichten“ sagt dann, warum nicht) – Verbinden und Trennen gehen weiter.

## Neu in Version 10.0 – Musik auch über Bluetooth

- **Zentrale → 🎧 Bluetooth:** Lautsprecher oder Anlage in den Kopplungs-Modus bringen, „Geräte suchen“, Gerät antippen –
  fertig. Alles, was der Zynthian spielt (Mischpult, DJ-Pult, Tekk-Maschine, Barden Beats, Bard Hero), geht dann
  **zusätzlich** an das Bluetooth-Gerät; der Kabelausgang spielt weiter. „■ Trennen“ / „▶ Musik auch über Bluetooth“
  schaltet um, ✕ vergisst ein Gerät. Reißt die Verbindung ab, verbindet der Zynthian von selbst neu (mit Pausen).
- **Einmalig:** „⚙ Bluetooth-Ton einrichten“ holt zwei Pakete (bluez-alsa, zita-ajbridge; Internet nötig). Würden dabei
  andere Pakete entfernt, bricht es lieber ab.
- **Verzögerung:** Bluetooth hinkt etwa 0,2 s hinterher – zum Hören und für die Anlage gut, zum Live-Spielen über den
  Bluetooth-Lautsprecher besser den Kabelausgang nehmen.
- Am Gerät: Mischpult und DJ-Pult ab 10.1 (siehe oben); die anderen Programme folgen in ihren Updates.
- Per SSH: `python3 /zynthian/zynthian-my-data/zynsimple/dj/bluetooth.py stand | suchen | verbinden MAC | trennen`.

## Neu in Version 9.9 – Belegungen speichern, Änderungen im Dauertest bleiben

- **📚 Belegungen** (Zentrale → Hotkeys, ganz unten): die komplette Steuerung unter einem Namen speichern – Hotkeys aller
  Programme, Tastenbelegung, Pads, Regler und Übergänge des DJ-Pults – und mit einem Tipp wieder laden. So lassen sich
  Varianten ausprobieren. Vor jedem Laden wird der jetzige Stand gemerkt: „↶ Zurück zur Belegung vor dem Laden“ holt ihn.
  Überschreiben und Löschen: nochmal tippen. Bis zu 40 Belegungen, abgelegt in `steuerungen/`.
- **Während eines Dauertests von Hand Geändertes bleibt:** Hotkeys, die PIN und geladene Belegungen aus der Zentrale gelten als
  dein neuer Stand und werden am Ende des Tests nicht mehr zurückgesetzt. Zurückgesetzt wird nur, was die Zufalls-Eingaben
  verstellt haben. Speicherst du im Test eine Belegung, wird dein echter Stand gespeichert (ohne die Test-Hotkeys).

## Neu in Version 9.8 – Ursache der Ton-Aussetzer gefunden

- **Die Zynthian-Webconf (die Einstellungsseite auf Port 80) startete seit dem Einschalten am 4.12. alle 10–20 s neu.** Jeder Start rechnet etwa eine Sekunde mit voller Kraft und braucht bis zu 220 MB – genau in diesem Takt kamen die Aussetzer der Tekk-Maschine und die Ton-Ruckler in Barden Beats. Die Tekk-Maschine selbst war dabei kaum gefordert (Block ≤ 15 %, Einstieg immer pünktlich).
- **Die Wache erkennt das jetzt:** Startet die Webconf 4× in 3 Minuten neu, hält sie sie bis zum nächsten Einschalten an und legt ihr Protokoll als `webconf-….txt` in den Diagnose-Ordner (geht mit den Berichten raus). Eine ruhig laufende Webconf bleibt unangetastet; der Zynthian-Code wird nicht verändert. Für ZynSimple wird sie nicht gebraucht – alles geht über die Zentrale (Port 8091).

## Neu in Version 9.7 – Ton-Aussetzer besser zuordnen

- **Wache nennt Ross und Reiter:** Im Protokoll steht bei den drei rechenstärksten Prozessen jetzt auch das Skript und der Dienst (z. B. `python3(analyse-arbeiter.py)@zynsimple-analyse`), und bei jedem hörbaren Aussetzer, welche Programme in den 15 s davor frisch gestartet sind. Im Dauertest vom 4.12. startete alle 20 s ein kurzlebiges Python-Programm (≈ 220 MB) – genau im Takt der Aussetzer der Tekk-Maschine. Der nächste Test zeigt, wer es ist.
- **Dauertest-Bericht:** nennt oben die Fassungen aller Programme (ZynSimple, Tekk-Maschine, Barden Beats, Bard Hero) – so ist klar, ob ein Update schon drauf war. Bei Barden Beats (ab 1.6) zählen nur echte Ruckler; dahinter steht die Zählung je Art.
- **Weniger Last nach einem Update:** Während ein Dauertest läuft, prüft die Wache das frische Update nur noch jede Minute statt alle 10 s.

## Neu in Version 9.6 – Ergebnisse des Nacht-Dauertests

- **Spur-Eingang umschalten konnte das Mischpult 20 s einfrieren** (Zynthian-Sperre blieb nach einem Fehler belegt). Jetzt: nur vorhandene Eingänge, Sperre nie länger als ¼ s im Bild abwarten, Umbau im Hintergrund, liegengebliebene Sperre wird freigegeben – sonst kurz „Audio-Wege gerade belegt – gleich nochmal“. Dasselbe beim Entfernen/Ausprobieren von Effekten und beim Handpan-Rückfall.
- **Hänger-Wächter:** Programmwechsel und Ausschalten gelten nicht mehr als Hänger (kein Eintrag, kein Neustart); Hänger-Berichte gehen nur noch mit neuen Einträgen und höchstens alle 30 min ins Diagnose-Repository.
- **Weniger Last:** Das Mischpult zeichnet Fader und Pegel nur noch neu, wenn sich etwas bewegt (vorher ~1200 Zeichenbefehle je Sekunde im Stillstand).
- **WLAN:** Solange eine Verbindung besteht (WLAN oder LAN), sucht und verbindet ZynSimple nichts von selbst – nur mit ↻ Suchen oder Netz antippen; die Signalstärke kommt ohne Suche aus dem System. (Ständiges Suchen kann auf dem Pi Ton-Aussetzer verursachen.)
- **Dauertest:** macht vor den Tönen eine Spur mit Synth klangbereit und schreibt, warum kein Ton ankam.
- **Bandcamp-Playlists:** Titel werden auch in verschachtelt abgelegten Seitendaten gefunden; fehlen sie trotzdem, zeigt der Bericht den Aufbau der Seite.

## Neu in Version 9.5 – auftrittssicherer, PIN, keine Rückfragen mehr

- **Auftritt:** Hängt das Bild, startet das Mischpult erst nach 90 s neu (einstellbar unter Einstellungen → Erweitert „Hänger im Auftritt: neu starten nach“), beim Laden eines Snapshots gar nicht – der Ton läuft weiter. Außerhalb des Auftritts bleibt es bei 20 s.
- **PIN der Zentrale:** Zentrale → System & Updates → „🔒 PIN der Zentrale“ setzen. Ohne PIN bleibt das Terminal gesperrt; die Notfall-Knöpfe gehen weiter. Alle ändernden Aktionen der Zentrale sind jetzt gegen fremde Webseiten geschützt.
- **Updates bei voller Karte:** Platz wird vorher geprüft, und erst nach vollständigem Kopieren wird getauscht – sonst „Zu wenig Platz – nichts geändert“, die alte Version bleibt.
- Der Update-Kanal (Stabil/Test) entscheidet allein; ein alter Eintrag wird entfernt. Rückfrage-Fenster gibt es nirgends mehr – wichtige Knöpfe zweimal tippen, Playlist-Namen direkt in der Zeile ändern.

## Neu in Version 9.4 – DJ-Bibliothek reparieren, Stems in Ordnern, mehr Sicherheit

- **Kaputte DJ-Bibliothek:** Die Selbstheilung repariert sie jetzt auch ohne Zusatzwerkzeug (Indizes neu aufbauen oder alles Lesbare Zeile für Zeile retten). Geht das beim Start nicht, in der Zentrale unter 🩺 Alles prüfen oder 🛟 Notfall „🔧 Bibliothek reparieren“ tippen (DJ-Pult vorher beenden). Die kaputte Fassung bleibt als Kopie liegen.
- Vor jedem Start des DJ-Pults wird die Bibliothek geprüft. Fehlt sie oder ist sie plötzlich viel kleiner, gibt es eine deutliche Meldung. **„♻ Alte Bibliothek retten und übernehmen“** holt Titel, Sterne, BPM, Tonart, Hotcues, Kisten und Playlists aus der alten Fassung zurück, ohne Neueres zu überschreiben.
- Die Zentrale sichert die Bibliothek jetzt täglich einzeln auf der Karte (nur eine heile, die letzten 3). Eine beschädigte kommt in keine Sicherung mehr.
- **Stems in Ordnern:** Stems liegen jetzt im selben Ordner wie ihr Song: `Stems/Künstler/Album/03 Titel.stem.mp4`, am PC genauso unter `Vom Zynthian/Künstler/Album/`. Ältere, flach abgelegte Stems sortiert Zentrale → Stems → „⇅ Stems nach Ordnern sortieren“ (Playlists und Kisten bleiben; läuft das DJ-Pult, beim nächsten Start). Das PC-Programm sortiert seine Sicherung beim Start von selbst. Stems ohne passenden Song kommen nach `Stems/_unsortiert`.
- **🔌 LAN:** Steckt ein Netzwerkkabel, verbindet sich der Zynthian von selbst (Profil „LAN“ wird bei Bedarf angelegt). LAN hat dann Vorrang, das WLAN bleibt trotzdem verbunden. Der LAN-Stand („verbunden · IP …“ oder „kein Kabel“) steht oben auf den WLAN-Seiten von Mischpult und DJ-Pult, in der Zentrale (WLAN → Karte „🔌 LAN“) und in „🩺 Alles prüfen“; Handy- und PC-Adressen zeigen dann die LAN-IP. Bedient ein anderer Dienst (dhcpcd/ifupdown) den Anschluss, lässt ZynSimple ihn in Ruhe und zeigt nur einen Hinweis.
- **Sicherheit:** Das Terminal geht nur mit gesetzter PIN der Zentrale. Die Zentrale erkennt das Heimnetz strenger, und die Sperre gegen Passwort-Raten von unterwegs lässt sich nicht mehr mit erfundenen Adressen umgehen. Das Terminal-Protokoll schwärzt auch WLAN-Passwörter und Zugangs-Schlüssel. „Automatisches Hochladen ausschalten“ braucht jetzt zweimal Tippen statt eines Rückfrage-Fensters.

## Neu in Version 9.3 – Analyse am PC und Dauertest vertragen sich

- Läuft ein Dauertest, schreibt die Analyse am PC nichts in die DJ-Bibliothek, sondern merkt die Ergebnisse vor und trägt sie danach ein.
- Beim Aufräumen nach dem Dauertest bleiben Tempo, Beatgrid und Tonart erhalten, die während des Tests neu dazugekommen sind; nur Sterne, gespielt-Zähler und Hotcues kommen auf den Stand von vorher.

## Neu in Version 9.2 – WLAN in jedem Programm, Mixxx-Absturz behoben, Updates kommen immer an

- 📶 **WLAN am Gerät, auch mitten im Auftritt:** Mischpult → Einstellungen → System → „WLAN“, DJ-Pult → ☰ → SYSTEM → „📶 WLAN“. Netz antippen: gespeicherte und offene verbinden sofort, sonst öffnet sich eine Tastatur auf dem Bildschirm (Regler/Pfeile wählen die Taste, SEL tippt). Ton und Mixxx laufen weiter. Klappt es nicht, verbindet sich der Zynthian wieder mit dem vorigen Netz und sagt, warum.
- **DJ-Pult: Absturz beim ersten Titel behoben.** Die HiFiBerry lief bei „44100 Hz“ in Wahrheit mit 42666 Hz; der Filter-Effekt lag damit über der halben Abtastrate, und eine Filter-Bibliothek beendete Mixxx. Mixxx 2.6 enthält dafür jetzt Korrektur 02 (wird nach dem Update von selbst geladen, sobald das DJ-Pult zu ist und nichts spielt), und das DJ-Pult stellt eine krumme Rate auf 48000 Hz um – alle anderen Ton-Einstellungen bleiben.
- **Nie ohne Oberfläche:** Läuft länger als 25 s nichts (kein Mischpult, kein DJ-Pult, keine App), holt das Gerät von selbst das Mischpult zurück und sagt kurz warum. Hängt ein Update 10 min, wird es abgebrochen: einfach nochmal „Update“ tippen.
- **Update nach dem Dauertest:** Direkt nach dem Beenden wartet das Update von selbst, bis der Test aufgeräumt hat; danach geht es ins Mischpult (bzw. dorthin, wo du vorher warst).
- **Updates kommen immer an:** Die Zentrale holt ZynSimple-Updates jetzt selbst (mit Fortschritt) und zeigt jeden Grund an, wenn etwas nicht geht – nichts bricht mehr still ab. Protokoll: `zynsimple/update.log` (geht mit „Alle Meldungen senden“ mit).
- 🛟 **Notfall** (Zentrale, gleich unter der Übersicht): feste Rettungs-Knöpfe – ZynSimple neu installieren (Stabil/Test), vorige Version, Mischpult/DJ-Pult/JACK/Zynthian neu starten, Merker aufräumen, Selbstheilung, Fehlermeldungen senden, Tekk-Maschine/Bard Hero/Barden Beats neu installieren. Einmal tippen, nochmal tippen = los; die Ausgabe läuft live mit, am Ende grün oder rot – auch wenn Mischpult oder Zentrale dabei neu starten.
- ⌨ **Terminal** darunter: Befehl eingeben, Enter; Zeitgrenze, Abbrechen, ↑↓ = Verlauf. Nur im Heimnetz und mit der PIN; jede Sitzung und jeder Befehl stehen in terminal.log (ohne Passwörter), nach 15 min ohne Eingabe schließt es. Von unterwegs gehen die Notfall-Knöpfe mit frisch bestätigtem Passwort; das Terminal nur, wenn im Heimnetz „Terminal auch von unterwegs“ eingeschaltet ist.
- **Kein Zurücksetzen aus Versehen:** Ein Update nimmt nie eine ältere Version (auch nicht ohne WLAN vom Stick). Eine zurückgespielte Sicherung ändert keine Update-Einstellungen mehr; veraltete Einträge räumt die Selbstheilung beim Start auf. Zurück geht nur ausdrücklich über „Zurück zu …“.

## Neu in Version 9.1 – Titel-Analyse am PC (viel schneller)

- **Am PC analysieren:** Zentrale → Übersicht → Karte „Im Hintergrund“ → „🖥 Am PC analysieren lassen (schneller)“ lädt Zynthian-Stems (dasselbe Programm wie für die Stems); am Windows-PC starten, fertig. Im Fenster gibt es die Karte „Titel analysieren“.
- Der PC rechnet Tempo, Beatgrid, Tonart und Lautheit auf genau demselben Weg wie der Zynthian, nur viele Titel zugleich. Liegt die Musik auch am PC (Ordner „Musik am PC“ im Fenster wählen), wird nichts übers WLAN geladen – dann etwa 20- bis 50-mal schneller, sonst etwa 2- bis 4-mal.
- Titel, die der PC gerade rechnet, überspringt der Zynthian. Läuft das DJ-Pult oder ist Auftritts-Modus, werden die Werte vorgemerkt und danach eingetragen. Nur im Heimnetz.

## Neu in Version 9.0 – Mischpult aufgeräumt, „🔒 Sperre“

- Der Knopf unten rechts im Mischpult heißt jetzt **„🔒 Sperre“** (vorher „Auftritt“): Er sperrt wie bisher alles außer Fader, Mute, Szenen und Panik; lang drücken hebt die Sperre auf. Der 🎤 Auftritts-Modus fürs ganze Gerät ist etwas anderes und bleibt unter ⇄ Apps.
- Intern ist das Mischpult in übersichtliche Teile zerlegt (`zynsimple/AUFBAU.md`) – die Bedienung ist unverändert. Sollte trotzdem etwas haken, holt „Update mit Rückfall“ von selbst die vorige Version zurück.

## Neu in Version 8.9 – Bandcamp-Playlists: Titel werden zuverlässiger erkannt

- Die Titel einer Bandcamp-Playlist werden jetzt auch gefunden, wenn Bandcamp den Aufbau der Playlist-Seite ändert (vorher kam dann eine leere Titelliste an – „0 von 0 Titeln“).
- Bitte einmal **„↻ Playlists holen“** tippen. Fehlen danach bei einer Playlist immer noch die Titel, steht das als Hinweis da und ein kurzer Bericht `bandcamp-playlists-….txt` geht mit den Fehlermeldungen mit.
- Eine Playlist ohne bekannte Titel wird nicht mehr als „0 von 0“ ins DJ-Pult übernommen, sondern meldet klar, was zu tun ist.

## Neu in Version 8.8 – Dauertest unübersehbar

- Läuft der Dauertest, steht in der Zentrale oben auf jeder Seite ein pulsierendes oranges Band „🧪 Dauertest läuft“ mit dem gerade getesteten Programm und dem Ende, dazu „Ansehen“ und „■ Beenden“ (zweimal tippen). Der Menüpunkt „Stabilität“ leuchtet orange, und der Browser-Reiter zeigt 🧪.

## Neu in Version 8.7 – „Zurück zu …“ bleibt eine echte Vorversion

- Wird dieselbe Version nochmal installiert (z. B. weil ein Update hängen blieb), überschreibt das nicht mehr die gesicherte Vorversion. So führt „Zurück zu …“ immer wirklich auf eine ältere Version.

## Neu in Version 8.6 – Fernzugriff: nach 1½ Stunden ohne Eingabe neu anmelden

- Von unterwegs (Tailscale) bleibt man angemeldet, solange man etwas tut. Nach **1½ Stunden ohne Eingabe** (Tippen, Klicken, Tasten – das selbsttätige Nachladen der Seite zählt nicht) muss man das Passwort neu eingeben. Unten links steht das als Hinweis.
- Behoben: Das Update auf 8.4/8.5 kam nicht im Kanal „Stabil“ an (ein Installationsschritt für den WLAN-Speicher brach in der Test-Umgebung ab, dadurch blieben die Tests rot).
- Selbstheilung: Eine „gerettete“ DJ-Bibliothek wird nur genommen, wenn wirklich Titel drinstehen und nicht weniger als in der letzten Sicherung.

## Neu in Version 8.5 – Selbstheilung beim Start, Bandcamp-Playlists als Filter

**🩺 Selbstheilung beim Start:** Vor dem Mischpult prüft das Gerät höchstens 15 s lang Einstellungen, mixxx.cfg und die Mixxx-Bibliothek; Kaputtes kommt aus der letzten guten Fassung (`.bak`) oder der Sicherung zurück. Was nicht zu retten ist, wird als „<name>.kaputt-<zeit>“ beiseitegelegt, das Programm startet mit Grundeinstellungen; liegen gebliebene Reste (alte Zwischendateien, Sperr-Merker, Mixxx-Locks) räumt sie mit weg. Wurde etwas repariert, steht es nach dem Start kurz oben im Mischpult und unter „🩺 Alles prüfen → Selbstheilung“. Sie hält den Start nie auf.

**Mischpult speichert sicher:** Einstellungen werden atomar mit `.bak` geschrieben – eine halb geschriebene Datei (z. B. Strom weg) kostet keine Einstellungen mehr.

**Bandcamp – Filter „♫ Playlists“:** In der Titel-/Album-Liste der Zentrale gibt es neben „fehlt auf dem Zynthian“, „alle Käufe“ usw. den Filter „♫ Playlists“. Darunter wählst du eine deiner Bandcamp-Playlists und siehst nur ihre Titel, mit „✓ auf dem Zynthian“ oder „fehlt“. Gewählte Titel lädst du wie gewohnt; sie kommen im DJ-Pult in die gleichnamige Playlist. „⬇ Ganze Playlist holen + als Playlist anlegen“ nimmt alle auf einmal. Die Playlists verschwinden nach einem Klick nicht mehr und bleiben auch nach einem Neustart; Filter und gewählte Playlist merkt sich die Seite.

## Neu in Version 8.4 – WLAN bleibt gespeichert, Auftritts-Modus, Update mit Rückfall, „Alles prüfen“

**WLAN-Speicher – Passwörter überstehen jedes Update.** Alle gespeicherten WLAN-Netze werden im ZynSimple-Datenordner gesichert – aber nur, wenn sich daran etwas ändert (ein systemd-Wächter merkt das, es wird nichts ständig abgefragt). Fehlt beim Hochfahren oder nach einem Update ein gesichertes Netz, trägt der Zynthian es von selbst wieder ein. Nur ein Netz, das du in der Zentrale bewusst löschst, verschwindet auch aus dem Speicher. Zentrale → WLAN zeigt, wie viele Netze gesichert sind.

**🎤 Auftritts-Modus:** Einstellungen → Spielen (erste Zeile), im DJ-Pult ☰ → „🎤 Auftritt“ oder in der Zentrale der Knopf „🎤 Auftritt“. Er gilt für alle Programme und bleibt an, bis man ihn ausschaltet – auch nach einem Neustart. Solange er an ist: keine Update-Suche und keine Updates, Analyse, Stems und Bandcamp ruhen (angefangene Arbeit geht danach weiter), Diagnose-Berichte werden später hochgeladen, kein Dauertest. Zu sehen am 🎤 in der Statusleiste von Mischpult und DJ-Pult.

**Update mit Rückfall:** Nach einem ZynSimple-Update prüft das Gerät einige Minuten lang selbst, ob die neue Version läuft (Oberfläche meldet sich, kein Absturz-Kreislauf, Zentrale antwortet). Geht das schief, holt es von selbst die vorige Version zurück und zeigt „Update auf X ging schief – zurück auf Y, Bericht gespeichert“. Diese Version wird danach nicht mehr angeboten.

**🩺 Alles prüfen** (Zentrale, auch in der Übersicht unter „Gerät“): prüft in wenigen Sekunden Speicher, Strom, Wärme, Ton (JACK, Aussetzer, Dienste), MIDI- und Audio-Geräte, WLAN, Internet, Fernzugriff, Versionen und Updates, die letzten Hänger und Abstürze, den letzten Dauertest, die Einstellungsdateien und die Mixxx-Bibliothek – ohne etwas zu ändern. Grün = gut, Gelb = ansehen, Rot = vor dem Auftritt beheben, Grau = ließ sich nicht feststellen. „📋 Kopieren“ legt alles als Text für einen Fehlerbericht in die Zwischenablage.

**Zentrale hängt nicht mehr:** Klemmen systemctl, WLAN- oder Tailscale-Werkzeuge oder ist die DJ-Bibliothek belegt, antwortet die Zentrale trotzdem nach wenigen Sekunden (mit dem letzten bekannten Stand). Das Mischpult speichert seine Einstellungen jetzt ebenfalls atomar mit `.bak`.

**Mixxx-Abstürze:** Der Absturzbericht zeigt den abgestürzten Faden zuerst und mit Funktionsnamen – damit lässt sich die Ursache im DJ-Pult gezielt finden.

## Neu in Version 8.3 – Hotkeys: Taste halten statt antippen

- In der Zentrale unter **Tasten** gibt es beim Belegen jetzt die Zeile **„Auslösen – die letzte Taste …“**: *antippen* (wie bisher) oder *0,5 / 1 / 1,5 / 2 / 3 / 5 s halten*.
- Mit Halten löst der Hotkey erst aus, wenn die letzte Taste so lange gedrückt bleibt. Lässt du früher los, tut die Taste das Übliche (ihre normale Funktion oder die Antipp-Belegung derselben Tasten).
- So passen auf dieselben Tasten zwei Funktionen, z. B. im DJ-Pult **ALT + METRONOM antippen = Sync Deck A**, **ALT + METRONOM 1 s halten = Sync Deck B**.
- Gilt für Mischpult und DJ-Pult (DJ-Pult: ab dem nächsten Start). Tekk-Maschine und Barden Beats bekommen es mit ihrem nächsten Update; bis dahin ist die Auswahl dort ausgegraut.
- Am Gerät (☰ → Hotkeys) steht die Haltezeit mit dabei („ALT + METRONOM 1 s halten“). Neu belegen am Gerät macht eine normale (Antipp-)Belegung; die Haltezeit stellst du in der Zentrale ein.
- Drehregler-Funktionen haben kein Halten.

---

## Neu in Version 8.2 – Mischpult hängt nicht mehr fest, Stresstest sagt warum

- Das Mischpult wartet nie mehr auf langsame Dinge (USB-Stick, Speichern auf die Karte, Strom-Messung, Dienste): das läuft im Hintergrund, solange steht „…“.
- Hänger-Wächter: steht das Bild länger als 2 s, schreibt ZynSimple nach `haenger.log`, wo es hing (geht mit dem Diagnose-Upload mit).
- Steht es länger als 20 s, startet nur die Oberfläche neu (höchstens 3× in 30 min) – danach steht kurz „Oberfläche hing … s – neu gestartet“. Abschalten: Einstellungen → Erweitert → „Hängt das Bild: neu starten“.
- Achtung: beim Neustart der Oberfläche starten auch Synths und Effekte neu – der Ton setzt dabei einige Sekunden aus; geladen wird der zuletzt automatisch gesicherte Stand.
- Einstellungen werden jetzt atomar gespeichert (nie halb geschrieben, letzte gute Kopie als `.bak`), mehrere Programme überschreiben sich nicht mehr gegenseitig.
- Dauertest-Bericht: zu jedem Absturz, Hänger und „nicht bedienbar“ steht unter „Fehler im Einzelnen“, was davor geschah – letzte 20 Tasten/Wechsel mit Uhrzeit, welche Prüfung scheiterte, Prozesse (CPU, worauf sie warten), Speicher, Last, Wache, `haenger.log`, System-Protokoll; im DJ-Pult der passende Mixxx-Absturzbericht.
- Zentrale → Stabilität → „🌙 Abendprobe Mischpult (30 min)“: eine halbe Stunde nur das Mischpult, alle 3 Minuten neu gestartet, dazwischen Töne und wahllose Tasten.
- Die Töne im Dauertest kommen jetzt über einen eigenen MIDI-Anschluss „Dauertest“ (ALSA-Sequencer) – der alte virtuelle Anschluss war immer vom Ton-Server belegt. „Ton kam an: nein“ im Bericht heißt: keine Spur hört auf MIDI-Eingänge.

## Neu in Version 8.1 – Fernzugriff: Freischalten geht von selbst weiter

- **Bisher:** Beim ersten Öffnen zeigt Tailscale einen Link zum Freischalten von „Funnel“. Der Zynthian wartete nur
  20 Sekunden darauf und brach dann ab; danach musste man „Jetzt öffnen“ tippen, und jedes Mal kam wieder nur
  „Freischalten nötig“ ins Protokoll – ohne zu sagen, was Tailscale wirklich meldet.
- **Jetzt** wartet der Zynthian bis zu 15 Minuten im Hintergrund. Sobald du den Link im Browser bestätigt hast, geht
  der Fernzugriff von selbst auf („Fernzugriff geöffnet (nach dem Freischalten)“ im Protokoll). Unter dem Link steht,
  was Tailscale gerade sagt, und im Protokoll die echte Meldung, falls es trotzdem nicht klappt.
- Wichtig beim Freischalten: im Browser mit **demselben Tailscale-Konto** angemeldet sein, mit dem der Zynthian
  verbunden ist (sonst landet die Freigabe im falschen Tailnet und der Zynthian wartet weiter).

## Neu in Version 8.0 – Decks bleiben gleich breit

- **Fehler behoben:** Lag auf einem Deck ein Stem-Titel und auf dem anderen ein normaler, wurde das Deck mit Stems
  (wegen seiner vier Spur-Knöpfe) breiter und das andere schrumpfte zusammen – auch ein langer Titel konnte so ein
  Deck aufblähen. Jetzt sind beide Decks immer gleich breit, in der Pult- und in der Listen-Ansicht, egal was geladen
  ist. Die Spur-Knöpfe haben in beiden Decks immer Platz.
- Der Test von 7.9 lief in der Zentrale-Prüfung noch mit einer alten Annahme (Lautheits-Test) – angepasst; die
  BPM-/Tonart-Analyse von 7.9 kommt mit diesem Update aufs Gerät.

## Neu in Version 7.9 – BPM und Tonart genau wie im DJ-Pult (nichts springt mehr beim Laden)

- **Bisher:** Die Hintergrund-/Nacht-Analyse schätzte das Tempo aus 90 Sekunden in der Mitte und trug nur die Zahl
  ein. Mixxx verwarf sie beim Laden und rechnete selbst – daher der Sprung (124,6 → 125, manchmal halbes/doppeltes
  Tempo). Die geschätzte Tonart übernahm Mixxx dagegen ungeprüft, sie konnte also falsch bleiben.
- **Jetzt** rechnet die Analyse mit genau den Verfahren, die Mixxx 2.6 beim Laden benutzt (Queen-Mary-Beattracker
  und -Tonart, dieselbe Beatgrid-Glättung, ganzer Titel, Stem-Dateien als Summe der Spuren wie in Mixxx) und schreibt
  Beatgrid und Tonart in Mixxx' eigenem Format. Die Liste zeigt dadurch schon vorher dieselben Werte wie nach dem
  Laden, und Mixxx muss beim Laden nichts mehr nachrechnen (Titel sind sofort bereit).
- Alle Titel mit einer alten Schätzung werden dabei neu analysiert. Titel, die Mixxx schon selbst analysiert hat,
  und Tonarten aus den Dateiangaben bleiben unverändert – die behält Mixxx ja auch.
- Das kleine Rechenprogramm wird beim ersten Mal auf dem Zynthian gebaut (etwa eine Minute; der Übersetzer g++ wird
  bei Bedarf installiert, das braucht einmal Internet). Die Zentrale zeigt das unter „Im Hintergrund“ an.
- Stehen in Mixxx andere Analyse-Einstellungen (Schnell-Analyse, KeyFinder, kein festes Tempo), schreibt die Analyse
  nichts – dann rechnet Mixxx beim Laden wie gewohnt selbst. Lieber kein Wert als ein falscher.

## Neu in Version 7.8 – Regler bleiben, wie du sie belegt hast

- **Fehler behoben:** ALT + ◀ ▶ wechselte die Regler-Ebene. Wer einen Titel „mit ALT“ nach B lud, hatte danach
  unbemerkt die Ebene **Deck B** auf den Reglern: Ohne ALT steuerten sie plötzlich Deck B, und die eigene Belegung
  (Regler halten + drehen) schien weg, weil sie zur Ebene Mischen gehört. Jetzt laden ◀ ▶ immer – mit und ohne ALT –
  und die Ebene wechselt nur noch mit **ALT + MIXER**.
- Belegst du einen Regler in einer anderen Ebene als Mischen, steht die Ebene jetzt in der Meldung dabei
  („Ebene Deck B · R1 steuert jetzt …“).
- Pad-Belegungen verstellen sich seit 7.6 nicht mehr nebenbei: Pad halten + Regler drehen tut wieder, was der Regler
  tut; eingestellt wird nur mit PAD halten.

## Neu in Version 7.7 – Hotkey für Drehregler bleibt gespeichert

- **Fehler behoben:** Belegte man im DJ-Pult (☰ → Hotkeys) eine Regler-Funktion – besonders von der zweiten
  Katalog-Seite –, stand die Auswahl danach noch an der alten Stelle, oft auf „↶ Rückgängig“. Ein Druck auf den
  Drehregler (= auswählen) machte die neue Belegung sofort wieder rückgängig. Jetzt steht die Auswahl nach dem Belegen
  auf „✓ Fertig“, und ein Druck in der ersten Sekunde danach löst gar nichts aus. Beim Start des Belegens steht sie auf
  „← Abbrechen“, nie auf „Belegung löschen“.

## Neu in Version 7.6 – Pads einstellen mit PAD, Effekte auf einzelne Spuren, Flächen und harte Breaks

- **Pad halten + Drehregler = der Regler tut ganz normal seine Arbeit.** Vorher schaltete jeder Regler, solange ein
  Pad gehalten wurde, den Effekt des Pads durch – jetzt kann man z. B. bei gehaltenem Wirbel den Filter drehen.
- **Pads einstellen: PAD halten**, dazu ein Pad (F1–F4) halten – mit ALT dazu die Pads ALT + F1–F4.
  **Regler 1 = Effekt, Regler 2 = Spur.** Dabei klingt nichts; Pad loslassen = gespeichert.
  **PAD kurz** = nächste Pad-Seite wie bisher, **ALT + PAD kurz** = Auto-DJ (nur noch beim kurzen Tippen – mit PAD
  als Griff schaltet sich Auto-DJ nie aus Versehen ein).
- **Effekte nur auf eine Spur** (bei Stem-Titeln): Jedes Pad kann auf den ganzen Titel oder nur auf Drums, Bass,
  Melodie oder Gesang wirken – z. B. Hall nur auf den Gesang, Echo-Ausstieg nur mit den Drums, Tauchen nur auf die
  Melodie. „Weg“-Effekte (Bass weg, Break, Stille) schalten dann genau diese Spur stumm. Ist der Titel kein
  Stem-Titel, wirkt das Pad auf den ganzen Titel. Stotter, Wirbel, Bremse, Spinback und Rückwärts gehen immer aufs
  ganze Deck. Auch im Menü: ☰ → Pad-Effekte → Pad antippen → oben „Spur: …“.
- **Neue Flächen** (Seite 2): **Eis** friert den letzten Schlag als Hall-Fläche ein, der Titel ist weg, solange du
  hältst · **Weltraum** langes Echo in großem Hall · **Wolke** großer Hall durch einen langsamen Phaser. Dazu Ferne,
  Dub-Echo, Gate, Strudel, Phaser.
- **Neue harte Breaks** (Seite 3): **Stille** – sofort alles weg, beim Loslassen genau auf dem nächsten Schlag wieder
  da · **Bass-Schnitt** – dasselbe nur mit dem Bass · **Gate hart** im Sechzehntel-Takt. Dazu Echo-Ausstieg, Aufbau,
  Break, Rückwärts, Spinback.
- Die Pad-Seiten heißen jetzt **Live · Flächen · Breaks**. Eigene Belegungen bleiben; „↺ Standard“ unter
  ☰ → Pad-Effekte holt die neue Werks-Belegung.

## Neu in Version 7.5 – Playlist als Titelliste (Set-Auswahl)

Im DJ-Pult: ☰ → **♫ Playlist wählen**. Oben schaltest du zwischen
- **als Titelliste**: die Liste im DJ-Pult zeigt nur noch die Titel dieser Playlist (z. B. deine Bandcamp-Playlist
  „Abend“) – ▲ ▼ und SEL wie gewohnt, kein Neustart. „☰ Alle Titel“ hebt die Beschränkung wieder auf.
- **Auto-DJ spielt**: wie bisher – Mixxx startet kurz neu und spielt die Playlist selbst (wahlweise zufällig).
Dafür gibt es zu jeder Playlist eine Kiste „♫ Name“ (wird bei jedem Start des DJ-Pults frisch gefüllt).

## Neu in Version 7.4 – Titel und Stem-Fassung: Aufräumen findet jetzt alle

- Lag ein Lied nur im Ordner „Stems erzeugen“ (hineinkopiert statt verknüpft), fand „Duplikate suchen“ das Paar aus
  Titel und Stem-Fassung nicht – beide blieben im DJ-Pult. Jetzt wird auch dort gesucht; gibt es denselben Dateinamen
  in zwei Alben, entscheiden Künstler und Titel.
- Löschen geht auch, während das DJ-Pult läuft: es startet dafür kurz neu und räumt dabei auf (vorher war der Knopf
  gesperrt). Deine Wahl „Stem-Fassung behalten / Original behalten“ merkt sich der Browser.

## Neu in Version 7.3 – DJ-Pult: Lautstärke angleichen und Pegel-Schutz

Leise und laute Titel spielen jetzt **gleich laut** – du musst nicht mehr bei jedem Titel nachregeln.

- **Lautstärke angleichen** (☰ → ⚙ Einstellungen → Ton, ab Werk **an**, wirkt sofort): Mixxx misst jeden Titel nach
  EBU R128 (ReplayGain 2) und bringt ihn auf denselben Pegel. Gemessen wird beim ersten Laden ins Deck (der Titel
  blendet dann in einer Sekunde auf den richtigen Pegel) – und vorher schon im Hintergrund: die Analyse, die BPM und
  Tonart ermittelt, misst jetzt auch die Lautheit aller Titel, solange das DJ-Pult zu ist. Titel ohne Messung spielen
  unverändert (0 dB). Bestehende Installationen werden einmal umgestellt; was du danach im ☰ wählst, bleibt.
- **Zielpegel: leiser · normal · lauter** (−16 · −14 · −12 LUFS). „normal“ entspricht dem Pegel von Spotify/YouTube:
  laute Clubtitel werden etwa 5–8 dB leiser und lassen Platz für zwei Decks im Übergang, leise Ambient-Titel kommen
  hoch. Ist es dir insgesamt zu leise, nimm „lauter“ oder Regler 2 (Gesamtlautstärke).
- **Pegel-Schutz (Limiter)** (ab Werk **an**, wirkt nach ↻ Übernehmen): Mixxx 2.6 hat keinen eigenen Limiter, darum
  liegt am Hauptausgang (Mixxx-Platz „Main EQ“) der eingebaute Kompressor als Begrenzer – Schwelle −1 dBFS,
  1000 : 1, sofortiger Einsatz, 200 ms Rückkehr. Er sitzt hinter der Gesamtlautstärke; die Effekte 1–4 (Effekt 1/2,
  Handpan, Pads) bleiben unberührt, die Set-Aufnahme bleibt unbegrenzt. Hast du in Mixxx selbst einen Haupt-EQ
  gewählt, bleibt der. Beim allerersten Start des DJ-Pults kommt der Schutz erst ab dem zweiten Start.
- Der bisherige **Übersteuerungs-Schutz** (nimmt die Gesamtlautstärke zurück, wenn es trotzdem übersteuert) bleibt als
  zweite Sicherung.

## Halten = schneller rollen, überall (ab 7.2)

In allen Listen des Mischpults (Menü, Einstellungen, Hotkeys, Tasten, USB-Stick, Speicher, Playlists) und im ☰-Menü
des DJ-Pults ▲ / ▼ gedrückt halten: es rollt in Stufen immer schneller – kurz getippt ein Eintrag, ab 0,4 s etwa 9 pro
Sekunde, ab 1,5 s 18, ab 3 s 55, ab 5 s 180. Loslassen oder jede andere Taste hält sofort an, am Listenende bleibt es
stehen. In der Klang-Auswahl blättern ▲ / ▼ seitenweise (halten = schneller).

## Neu in Version 7.2 – Pad-Effekte: nichts bleibt mehr hängen, Echo und Hall klingen aus, neue Effekte

- **Fehler behoben:** Hielt man ein Pad und drehte über Wirbel oder Stotter hinweg, lief der Stotter weiter – oft erst
  weit hinten in der Liste war er wieder weg. Jetzt endet jede Wirkung beim Weiterdrehen sofort, und beim Loslassen
  werden alle Schleifen gelöst. Außerdem springt ein Effekt beim Durchdrehen erst an, wenn man kurz (0,3 s) stehen
  bleibt – schnelles Drehen spielt nicht mehr jeden Effekt unterwegs an.
- **Echo und Hall klingen besser:** Der Titel bleibt dabei voll laut (vorher wurde er leiser, sobald das Echo kam).
  Das Echo läuft im Takt (punktierte Achtel). Beim Loslassen kommt nichts Neues mehr hinein, das Vorhandene klingt
  aus – wie an einem DJ-Mischpult – statt hart abzureißen.
- **Neue Effekte**, passend für Techno und Ambient:
  - **Dub-Echo** – langes Echo (1½ Schläge) mit viel Rückkopplung und Ping-Pong, hallt lange nach.
  - **Echo-Ausstieg** – erst ins Echo, nach einem Schlag ist der Titel weg und nur das Echo klingt; loslassen = Titel wieder da.
  - **Ferne** – der Titel rückt weit weg: dumpf und ganz viel Hall, klingt lange nach.
  - **Aufbau** – Rauschen und Hochpass steigen über vier Takte; loslassen = der Drop.
  - **Gate** – hackt den Klang im Achtel-Takt an und aus.
- **Neue Werks-Belegung** der Seiten 2 und 3 (Seite 1 bleibt): **2 Klang** Strudel, Phaser, Gate, Ferne · ALT: Dub-Echo,
  Zerre, Bitcrusher, Autopan. **3 Band** Echo-Ausstieg, Aufbau, Break, Rückwärts · ALT: Schleife 1 Schlag, Stotter schnell,
  Spinback, Tremolo. Wer seine Pads schon selbst belegt hat, behält seine Belegung – „↺ Standard“ unter ☰ → Pad-Effekte
  holt die neue.

## Neu in Version 7.1 – Tempo angleichen, lesbare BPM, Dauertest räumt alles auf

- **TEMPO 1 s halten** (Metronom-Taste) im DJ-Pult: Deck A bekommt das Tempo von Deck B – aber nur, wenn A gerade
  nicht läuft. **ALT + TEMPO 1 s halten**: Deck B bekommt das Tempo von A (nur, wenn B steht). Kurz tippen wie bisher
  (Tempo tippen; ALT + kurz = vorderes Deck in den Takt).
- **BPM lesbar:** An den Decks hat die Tempo-Zahl festen Platz, die Tonart ist kleiner und nicht mehr fett. In der
  Titelliste ist die BPM-Spalte breiter, die Tonart-Spalte schmaler (einmalig angepasst, deine Spalten-Reihenfolge bleibt).
- **Dauertest stellt alles zurück** – auch wenn er früher beendet oder von außen abgebrochen wird: zusätzlich die
  DJ-Einstellungen (☰ → ⚙), Mixxx-Einstellungen, Regler-, Pad- und Übergangs-Belegung; an den Titeln Sterne,
  gespielt-Zähler, Tempo und Hotcues. Dateien, die es vor dem Test nicht gab (z. B. Test-Hotkeys, wenn du noch keine
  eigenen hattest), sind danach wieder weg.

## Neu in Version 7.0 – ▲ ▼ halten rollt immer schneller durch die Titel

Im DJ-Pult: ▲ oder ▼ **gedrückt halten** rollt durch die Titelliste – in Stufen immer schneller:
kurz getippt = ein Titel · nach 0,4 s ~9 Titel pro Sekunde · ab 1,5 s ~18 · ab 3 s ~55 · ab 5 s ~180.
Loslassen hält sofort an (eine andere Taste auch). ALT + ▲ ▼ vergibt weiterhin Sterne.

## Neu in Version 6.99 – Bandcamp-Playlists immer sichtbar

- Die Karte „Deine Bandcamp-Playlists“ steht jetzt immer da, sobald du angemeldet bist – mit Stand („3 Playlists ·
  geholt …“) und dem Knopf **„↻ Playlists holen“** (holt nur die Playlists, ohne die ganze Sammlung).
- Wurden die Playlists noch nie geholt (Sammlung stammt von vor 6.78), holt die Zentrale sie beim Öffnen einmal von selbst.
- Findet Bandcamp keine, steht dort ein Hinweis warum, statt dass die Karte einfach fehlt.
## Neu in Version 6.98 – Einstellungen im DJ-Pult

Im DJ-Pult gibt es jetzt **☰ → ⚙ Einstellungen** (an der Stelle der alten Kachel „▦ Pult / Liste“). Eine Liste mit
Überschriften, die man mit dem Drehregler oder ↑ ↓ durchgeht; **◀ ▶** ändert den Wert, **SEL** oder Antippen schaltet
weiter, **BACK** geht zurück. Unten rechts ▲ ▼ blättern per Finger.

| Abschnitt | Einstellungen |
|---|---|
| Ansicht | Bildschirm Pult / Liste · Tonart schreiben als (Camelot, Noten, Open Key) · Zeit an den Decks (Restzeit, gespielt, beides) |
| Tempo & Tonart | Tempo-Bereich ±6 … ±50 % · Tonhöhe halten (Keylock) · was Keylock hält · Auf den Takt einrasten (Quantize) |
| Titel laden | Wo ein neuer Titel startet (Cue, Anfang, erster Ton, Intro) · In ein laufendes Deck laden (nie / Deck hält an / spielt weiter) |
| Mischen | Übergang auf MIXER 4–32 Takte · Auto-DJ-Art und -Überblendzeit |
| Ton | Lautstärke beim Start · Übersteuerungs-Schutz · Handpan-Eingang · Set automatisch aufnehmen |
| Bibliothek | **Doppelte Titel finden und löschen** · Analyse und Stems im Hintergrund |
| Bedienung | Hotkeys · Pad-Effekte · Tasten tauschen · So geht's |

- Ansicht, Keylock, Quantize und Übergang wirken **sofort**. Der Rest braucht ein Neuladen von Mixxx: Solche Zeilen
  bekommen ein rotes ↻, und ganz oben erscheint **„↻ Übernehmen – DJ-Pult neu laden“** (etwa 20 s, die Musik wird dabei
  nicht neu eingelesen; geht nicht, solange Musik läuft).
- „In ein laufendes Deck laden“ steht von Haus aus auf **nie** – so ersetzt man beim Auftritt nicht aus Versehen den
  spielenden Titel.
- **Doppelte Titel** (Detail-Seite): „🔍 Neu suchen“ läuft im Hintergrund, auch während Musik spielt, und zeigt den
  Fortschritt. Danach steht da, wie viele doppelte Dateien, Einträge ohne Datei und Titel mit Stem-Fassung es gibt.
  „Titel + Stems“ wählt, was bei Paaren bleibt (nicht anfassen / Stem-Fassung / Original). **„🗑 Doppelte löschen“**
  zweimal tippen: Mixxx geht dafür kurz zu, damit keine Datei verschwindet, die im Deck liegt; danach steht das Ergebnis
  oben auf der Seite und auf der Startseite des Menüs. Ähnliche Titel (z. B. MP3 und FLAC) bleiben – die wählt man
  einzeln am PC in der Zentrale.
- Alle Werte landen in den ZynSimple-Einstellungen und kommen auch mit der Sicherung aus der Zentrale mit.

## Neu in Version 6.97 – Bandcamp-Playlists Titel für Titel

Zentrale → Bandcamp → „Deine Bandcamp-Playlists“: bei jeder Playlist **„Titel wählen ▸“** klappt ihre Titelliste auf.
Jeder Titel zeigt, ob er schon da ist (✓), fehlt oder in deiner Sammlung keinen Download hat. Häkchen setzen
(„alle“, „keine“, „nur die fehlenden“) und **„⬇ Auswahl laden + als Playlist“**: Der Zynthian lädt nur, was für diese
Titel fehlt, und legt die Playlist im DJ-Pult mit genau diesen Titeln an – in der Reihenfolge aus Bandcamp. Wählst du
später weitere Titel derselben Playlist, kommen sie dazu. „⬇ ganze Playlist“ nimmt wie bisher alles.

## Neu in Version 6.96 – Ruhebild mit Teich

- Das Ruhebild des Mischpults (nach einer Weile ohne Bedienung) zeigt jetzt einen nächtlichen Teich: Mond, Hügel, Schilf,
  Seerosenblätter (eins blüht) und eine Ente, die gemächlich hin und her schwimmt. Hall zeichnet Kreise ums Wasser,
  die übrigen Effekte wie bisher. Warme, dezente Farben – das Wasser ist dunkles Moosgrün.
- Die Tasten-LEDs: ein weiches Licht wandert langsam über alle 20 Tasten, die Nachbarn glimmen mit; die Farbe wechselt
  sanft zwischen Gold, Glut und Rosa, bei Musik wird es etwas heller.

## Neu in Version 6.95 – Programme entfernen, Dauertest mit Auswahl

- **Programme entfernen:** Zentrale → System → Updates: unter jedem installierten Programm (Tekk-Maschine, Bard Hero)
  „… entfernen“ – zweimal tippen. Das Programm ist weg, deine Daten (Projekte, Einstellungen, Klänge, Aufnahmen)
  bleiben; „installieren“ holt es jederzeit zurück, alles wie vorher.
- **Dauertest nur für bestimmte Programme:** Zentrale → Stabilität: Häkchen bei den Programmen, die mitmachen sollen.
  Was nicht angehakt ist, bleibt außen vor. Nur eins angehakt = gezielter Stresstest für dieses Programm.
  Die Auswahl merkt sich der Browser.

## Neu in Version 6.94 – Tailscale-Einrichtung repariert, Mixxx-Abstürze beim Analysieren

**Fernzugriff:** „Tailscale einrichten“ scheiterte, wenn gerade ein anderes Programm Pakete installierte (z. B. das
Mixxx-Paket): „Paketverwaltung belegt“ → „Installation gescheitert“, und es kam nie ein Anmelde-Link. Jetzt wartet die
Einrichtung, bis die Paketverwaltung frei ist (bis 20 min), liest den Anmelde-Link direkt aus der Ausgabe von Tailscale
und zeigt bei einem Fehler die letzten Zeilen von Tailscale auf der Seite. Die Seite schaut von selbst wieder nach,
bis die Anmeldung durch ist. → Einfach nochmal **„Tailscale einrichten“** tippen.

**Mixxx-Abstürze:** Im Dauertest stürzte Mixxx bei fast jedem Start ab, und zwar immer, während es einen Titel
analysierte – meist denselben („Marvellous Clouds“). Weil die Analyse nie fertig wurde, kam der Titel beim nächsten
Start wieder dran. Jetzt:
- Nach einem Absturz wird der gerade analysierte Titel gezählt (steht auch im Absturz-Bericht).
- Nach 2 Abstürzen wird die Datei **ohne Neukodieren** neu geschrieben (Ton bitgleich, Tags bleiben, kaputte
  MP3-Rahmen fallen weg); das Original liegt im Ordner `dj/papierkorb`.
- Stürzt es danach nochmal 2× ab, wird der Titel in Mixxx **ausgeblendet** und kommt in die Kiste **„⚠ Absturz-Titel“**.
- Bessere Absturz-Berichte: Mixxx schreibt sein Protokoll sofort (bisher fehlten die letzten Sekunden), und das
  Speicherabbild landet dort, wo genug Platz ist (bisher war es abgeschnitten – die Aufrufliste blieb leer).

## Neu in Version 6.93 – Zentrale von unterwegs (Fernzugriff mit Anmeldung)

Die Zentrale geht jetzt auch von unterwegs – egal, wo der Zynthian am Internet hängt (Heim-WLAN, LAN-Kabel im
Proberaum …), ohne Router-Einstellungen. Der Zynthian baut die Verbindung selbst nach außen auf (Tailscale Funnel).

**Einmal einrichten (im Heimnetz, Zentrale → 🌐 Fernzugriff):**
1. „Tailscale einrichten“ – lädt und installiert Tailscale (1–3 Minuten, braucht Internet).
2. Den Link (oder QR-Code) öffnen und beim **eigenen** Tailscale-Konto anmelden – kostenlos für private Nutzung,
   z. B. mit Google, Apple oder GitHub. Jeder Zynthian-Besitzer nimmt sein eigenes Konto.
3. Ein Konto für die Zentrale anlegen: E-Mail + Passwort (mind. 10 Zeichen).
4. Beim ersten Öffnen zeigt Tailscale evtl. einmal einen Link „Funnel erlauben“ – öffnen, bestätigen, „Jetzt öffnen“.
5. Die Adresse (z. B. `https://zynthian.xyz.ts.net:8443`) als Lesezeichen aufs Handy – sie bleibt immer gleich.

**Schutz:**
- Von außen gibt es nur die Zentrale – kein SSH, keine anderen Dienste. Ohne Anmeldung sieht man nur die Anmeldeseite.
- Die Konten liegen nur auf diesem Zynthian (Passwort nur als Prüfsumme, PBKDF2). Anlegen und löschen geht nur im Heimnetz.
- Alles, was etwas verändert (Knöpfe, Löschen, Updates, Hochladen, ganze Sicherung laden), fragt unterwegs alle
  15 Minuten nochmal nach dem Passwort.
- Passwort-Raten wird gebremst: 5 Fehlversuche je Adresse → 15 min gesperrt, 20 Fehlversuche insgesamt in einer
  Stunde → Anmeldung 30 min für alle zu. Jede Anmeldung steht im Protokoll auf der Seite „Fernzugriff“.
- Sitzungen laufen nach 30 Tagen (oder 14 Tagen ohne Nutzung) ab. „Alle abmelden“ beendet sofort alle.
  Passwort ändern meldet das Konto überall ab.
- Im **Auftritts-Modus ist der Fernzugriff zu** (Schalter „auch im Auftritts-Modus“, falls gewünscht).
- **Handy-App „Zynthian-Zentrale“ (ab App 1.1):** Einmal im WLAN verbunden, merkt sich die App die Adresse für unterwegs.
  Findet sie den Zynthian dann nicht im WLAN, verbindet sie sich von selbst über den Fernzugriff (Karte „🌍 Von unterwegs“
  auf der Startseite; die https-Adresse lässt sich auch von Hand eintragen).
- Das Programm „Stems am PC“ und seine Schnittstelle gehen weiter nur im Heimnetz.

Im Heimnetz ändert sich nichts: `http://zynthian.local:8091` bzw. die IP-Adresse wie bisher.

## Neu in Version 6.92 – DJ-Pult stürzt nicht mehr bei Stem-Titeln ab · Dauertest zählt Mixxx-Abstürze · Speicher-Reste finden

- **Absturz beim Laden (Ursache gefunden):** Mixxx 2.6 stürzte ab, sobald ein Stem-Titel lief und das Tempo-Halten
  (Keylock, RubberBand) ihn auf mehrere Rechenkerne verteilte. Der Ton-Faden legte dafür selbst Hilfs-Fäden an und
  räumte sie wieder ab – das verträgt Qt nicht („Timers cannot be stopped from another thread“, dann Absturz).
  Im Dauertest passierte das bei *jedem* Besuch im DJ-Pult, nach etwa 25 Sekunden.
  Kein Zurück auf eine ältere Mixxx-Version: Unser Mixxx-2.6-Paket bekommt eine Korrektur (`dj/mixxx/korrekturen/`):
  feste Hilfs-Fäden, die einmal beim Start entstehen; der Ton-Faden gibt ihnen nur noch Arbeit.
- **Von selbst:** Sobald GitHub das korrigierte Paket gebaut hat (ca. 2 Stunden nach dem Update), holt die Zentrale es
  von selbst – nur wenn das DJ-Pult zu ist, nichts spielt und der Auftritts-Modus aus ist. Stand: Zentrale → Stems →
  „Mixxx 2.6“ (mit Knopf „Korrektur jetzt holen“).
- **Bis dahin** hält SoundTouch statt RubberBand das Tempo. Das umgeht den Absturz, kann auch Stems und braucht weniger
  Rechenzeit; bei großen Tempo-Sprüngen klingt es etwas rauer. Danach kommt die vorige Einstellung von selbst zurück.
- **Die Titel-Analyse hast du nicht gestartet:** Mixxx analysiert jeden Titel beim ersten Laden ins Deck selbst
  (Wellenform, Beatgrid) – das stand nur zufällig im Absturz-Protokoll und war nicht die Ursache.
- **Absturz-Schleife verhindert:** Stürzt Mixxx gleich nach der Wiederaufnahme mit denselben Titeln wieder ab, startet
  es diesmal mit leeren Decks.
- **Bessere Absturz-Berichte:** mit Paket-Stand, Keylock, Titeln in den Decks, Strom – und, sobald das neue Paket da ist,
  der Aufrufliste (gdb), damit die Stelle im Code sofort feststeht. Das Speicherabbild bleibt nur kurz im Arbeitsspeicher.
- **Dauertest:** Mixxx startet nach einem Absturz von selbst neu, darum stand im Bericht bisher „Fehler 0“. Jetzt zählt
  jeder Absturz. Im Mischpult sucht der Test einen freien virtuellen MIDI-Anschluss, statt ohne Töne zu proben.
- **Speicher:** Zentrale → Speicher zeigt jetzt auch „Vergessene Reste unter dem USB-Speicher“ (Dateien, die beim Umzug
  auf der SD-Karte liegen blieben und unter dem USB-Speicher unsichtbar sind – ein Tipp schiebt sie hinüber) und
  „Mixxx-Bau-Reste“ (Quellcode, Download, alte Fassung – oft mehrere GB).
- **Bibliothek:** Einträge ohne Datei, zu denen es denselben Titel mit Datei gibt (Reste der doppelten Titel vom 1.12.,
  am 3.12. waren es 1138), räumt das DJ-Pult beim Start von selbst weg; Playlists zeigen dann auf die vorhandene Fassung.
  Einzelne verschobene Titel bleiben – die findet Mixxx mit Cue-Punkten wieder.
- **Wache:** schreibt jetzt auch den freien Platz auf der SD-Karte mit (`karte=`) und meldet Strom-Probleme in Worten,
  sobald sie sich ändern (z. B. „seit dem Einschalten Unterspannung gewesen“).

## Neu in Version 6.91 – USB-Umzug geht nach einem Abbruch dort weiter, wo er stand

- Bricht das Umziehen auf den USB-Speicher (oder zurück auf die SD-Karte) ab – Strom weg, Stick gezogen, Neustart –,
  merkt sich der Zynthian das. Beim nächsten Einstecken bzw. Start geht es von selbst weiter, sonst mit **▶ Weitermachen**
  in der Karte. Fertig kopierte Dateien werden übersprungen, eine halb kopierte große Datei wird an ihrem Ende
  weitergeschrieben (die letzten 64 KB werden zur Sicherheit neu geschrieben).
- Solange der Umzug nicht fertig ist, bleibt alles auf der SD-Karte in Gebrauch – nichts fehlt zwischendurch.

## Neu in Version 6.90 – Dauertest-Bericht mit den Fehlerberichten der Programme

- Legt ein Programm während des Dauertests einen Fehlerbericht an (z. B. die Tekk-Maschine bei einem Absturz oder
  Hänger), steht er jetzt auch im Dauertest-Bericht: welcher, wann, die ersten Zeilen, und ob er schon hochgeladen ist.

## Neu in Version 6.89 – „Neu suchen“ versucht wirklich alles nochmal

- „↻ Neu suchen“ in der Karte USB-Speicher versucht jetzt auch Sticks neu einzuhängen, bei denen es vorher schon zweimal
  nicht geklappt hat (bisher ging das nur durch Abziehen und Einstecken). Taucht ein Stick gar nicht auf, hat der Pi das
  Einstecken nicht bemerkt: dann hilft nur Umstecken.

## Neu in Version 6.88 – USB-Stick oder Festplatte als Speicher-Erweiterung

In der Zentrale (Übersicht) gibt es die Karte **USB-Speicher**. Sie zeigt jedes eingesteckte USB-Laufwerk, auch fabrikneue
ohne Format, leere und solche, die der Zynthian nicht lesen kann. **↻ Neu suchen** liest alles neu ein. Vorher am PC
formatieren ist nicht nötig.

- **Als Zynthian-Speicher einrichten** gibt es bei leeren oder unformatierten Laufwerken. Das Laufwerk bekommt das
  Zynthian-Format (ext4: Dateinamen mit Sonderzeichen gehen, und ein Stromausfall schadet ihm kaum). Danach ziehen Musik
  (mit Bandcamp-Käufen und Stems), Aufnahmen und Sicherungen um, mit Fortschritt. Auf der SD-Karte bleiben nur die
  Software und die Einstellungen. Am Windows-PC lässt sich ein so eingerichtetes Laufwerk nicht direkt öffnen; alles geht
  über die Zentrale.
- **Als Speicher nutzen (Dateien bleiben)** gibt es bei Laufwerken mit Dateien. Darauf entsteht ein Ordner „Zynthian“,
  nichts wird gelöscht. Laufwerke mit Daten werden nie formatiert, Mac-Laufwerke werden nicht angefasst.
- Alles funktioniert wie vorher: DJ-Pult, Analyse, Stems, Bandcamp-Abgleich, Aufnahmen und Sicherungen schreiben
  automatisch auf den USB-Speicher, die Pfade bleiben dieselben.
- **Abgezogen?** Neue Musik landet solange auf der SD-Karte. Beim nächsten Einstecken zieht sie von selbst um.
- **⏏ Sicher abziehen** vor dem Herausziehen tippen. **Zurück auf die SD-Karte** kopiert alles zurück (wenn der Platz
  reicht) und meldet den Speicher ab. Die Dateien auf dem USB-Speicher bleiben als Kopie.
- Später auf eine größere Festplatte oder SSD wechseln: seit Version 10.83 direkt mit „★ Als Hauptspeicher – alles
  hierher umziehen“ beim neuen Laufwerk.
- Festplatten ohne eigenes Netzteil brauchen oft mehr Strom, als der Pi liefert. Am besten eine mit Netzteil oder einen
  aktiven USB-Hub nehmen und die blauen USB-3-Anschlüsse benutzen.

## Neu in Version 6.87 – Duplikat-Suche erkennt Titel mit Stem-Fassung

Nach den Stems stand jeder Titel zweimal in der Liste: das Original (mit dem Kästchen „STEMS“) und die Stem-Datei
(„Titel [Stems]“, etwa viermal so groß). Die Duplikat-Suche hat Stem-Dateien bisher absichtlich nicht mitgezählt –
darum meldete sie „keine Duplikate“.

- **Zentrale → Speicher → Duplikate** zeigt jetzt den Abschnitt **„Titel und Stem-Fassung“** mit allen Paaren.
- **Du wählst, was bleibt:**
  - **Stem-Fassung behalten – die Originale gehen.** Die Stem-Datei enthält das ganze Lied plus die vier Spuren und
    spielt im DJ-Pult wie ein normaler Titel. Spart wenig Platz (die Originale), Cues, Playlists und Kisten wandern
    auf die Stem-Fassung. Der Klang ist minimal neu kodiert (AAC 256 kbit/s).
  - **Original behalten – die Stem-Dateien gehen.** Spart viel Platz, aber die Stems sind weg (am PC gesicherte lassen
    sich mit Zynthian-Stems zurückspielen). Diese Titel werden nicht wieder von selbst für Stems eingereiht.
- Ohne Wahl wird bei den Paaren nichts gelöscht. Einzelne Paare lassen sich abwählen.
- Sicher: Ist die Stem-Datei kaputt, bleibt das Original. Heißen zwei Titel aus verschiedenen Alben gleich
  (z. B. „01 Intro“), wird das Paar lieber nicht angeboten.
- Häkchen in der Zentrale sind jetzt gold statt blau.

## Neu in Version 6.86 – Sicherung am PC · Stresstest für ein einzelnes Programm

**Zynthian-Stems sichert jetzt auch die Arbeit, die man nicht neu laden kann** (Fenster → „Sicherung des Zynthian“):

- **Einmal am Tag von selbst** (solange das Programm läuft) holt es die Sicherung des Zynthian auf den PC: Einstellungen,
  DJ-Bibliothek mit Cues, Tempo, Tonart und Sternen, Playlists, Kisten, Tekk-Projekte, Bard-Hero-Rekorde, Szenen.
  Sie liegen in `Ablage\Sicherungen`, die letzten 30 bleiben. Nicht im Auftritt, nicht während gespielt wird.
- **„Jetzt sichern“** geht jederzeit.
- **„Sicherung zurückspielen …“** schickt eine gewählte Sicherung zum Zynthian. Vorher legt der Zynthian selbst den
  jetzigen Stand als „vor-…“ ab (Zentrale → Sichern) – so lässt es sich rückgängig machen. Dafür müssen DJ-Pult,
  Barden Beats, Tekk-Maschine und Bard Hero zu sein (Mischpult ist in Ordnung).
- Musik und Stems sind darin nicht enthalten: Musik gibt es bei Bandcamp, Stems sichert dasselbe Programm getrennt.

**Stresstest für ein einzelnes Programm** (Zentrale → Stabilität → Dauertest → „Programme“):

- **„nur Tekk-Maschine“** (oder nur Mischpult, DJ-Pult, Barden Beats, Bard Hero) testet gezielt dieses eine Programm:
  wahllos Tasten und Regler, und nach jedem Abschnitt wird es ganz beendet und neu gestartet – so werden auch Start
  und Ende geprüft. „je Abschnitt“ legt fest, wie lange es dazwischen läuft.
- Der Bericht heißt „Dauertest · nur Tekk-Maschine“ und landet wie gewohnt in der Diagnose.
- Die Tekk-Maschine kennt den Dauertest und den Auftritts-Modus schon seit ihrer Version 0.45; im bisher einzigen
  echten Lauf (30.11., 3 Minuten) kam sie nur nicht an die Reihe.

## Neu in Version 6.85 – Stems am PC: eigenes Fenster, Backup und eigene Musik

Das PC-Programm „Zynthian-Stems“ hat jetzt ein Fenster (bisher nur ein Text-Fenster). Es kommt mit diesem Update von
selbst – einfach `Zynthian-Stems.bat` wie gewohnt starten.

- **Zynthian:** Adresse steht schon drin, „Verbinden“. Wie bisher holt es Titel aus der Warteschlange und rechnet sie.
  Abschaltbar mit „Stems für den Zynthian rechnen“ (dann rechnet der Zynthian nach gut zwei Minuten wieder selbst).
- **Backup:** „Jede fertige Stem-Datei auch hier am PC sichern“ (an) legt jede gerechnete Stem-Datei zusätzlich in den
  Ablage-Ordner (Standard: `Musik\Zynthian-Stems\Vom Zynthian`).
  **„⇩ Alle Stems vom Zynthian sichern“** holt alle, die dort noch fehlen (schon vorhandene werden übersprungen).
  **„⇧ Gesicherte Stems zum Zynthian zurückspielen“** schickt alle, die dem Zynthian fehlen, zurück – ohne neu zu
  rechnen. Vorhandene werden nie überschrieben; ist der Zynthian fast voll, hört es auf.
- **Eigene Musik:** „Dateien wählen …“ oder „Ordner wählen …“ (mit Unterordnern) – dann „▶ Umwandeln“. Die Stem-Dateien
  kommen in `Ablage\Eigene Musik` (Ordner-Aufbau bleibt) oder, wenn angekreuzt, direkt neben die Originale. Schon
  umgewandelte werden übersprungen. Wahlweise auch auf den Zynthian schicken. Geht auch, wenn der Zynthian aus ist.
- „■ Anhalten“ hält nach dem laufenden Titel an. Unten steht, was gerade passiert.
- Die Grafikkarte rechnet immer nur einen Titel zugleich – eigene Musik und Zynthian-Titel wechseln sich ab.
- Das Fenster schließen beendet alles; ein Zynthian-Titel, der gerade beim PC war, geht nach spätestens 45 Minuten
  wieder an den Zynthian zurück.
- Ohne Fenster-Unterstützung (oder mit `--konsole`) läuft das Programm wie bisher im Text-Fenster.

## Neu in Version 6.84 – Doppelte Titel nach „Ganze Bibliothek in Stems“ behoben · Duplikat-Suche · Platzgrenze

**Was in der Nacht zum 1.12. passiert ist** (aus den Berichten des Zynthian):

- **Doppelte Titel:** „Stems erzeugen“ legte jeden eingereihten Titel als Verknüpfung in den Ordner
  „MUSIK gekauft/Stems erzeugen“. Diesen Ordner liest aber auch das DJ-Pult ein – so stand jeder eingereihte Titel
  zweimal in der Bibliothek. Die Verknüpfungen kosteten keinen Platz, aber nach „Ganze Bibliothek“ war fast alles doppelt.
- **„Nicht gefunden“ beim Löschen:** Nach dem Rechnen wird die Verknüpfung gelöscht – der Eintrag in der Bibliothek blieb,
  ohne Datei. Wählte man ihn zum Löschen mit aus, brach das ganze Löschen ab.
- **Stems „doppelt“:** Eine Stem-Datei bekam dieselben Angaben (Künstler, Titel) wie ihr Original und sah in der Liste
  aus wie ein Duplikat.
- **Karte voll:** Eine Stem-Datei ist etwa viermal so groß wie ein MP3 mit 320 kbit/s (fünf Tonspuren). Um 22:48 Uhr waren
  noch 7 GB frei, um 1:51 Uhr nichts mehr – danach scheiterte alles, was schreiben wollte.

**Was jetzt anders ist:**

- **Warteschlange als Liste** außerhalb des Musik-Ordners – nichts landet mehr doppelt in der Bibliothek. Alte
  Verknüpfungen in „Stems erzeugen“ zieht der Stem-Dienst beim Start von selbst um (die Originale bleiben unberührt).
  Selbst hineingelegte Dateien in „Stems erzeugen“ gehen weiter wie bisher.
- **Platzgrenze:** Sind weniger als 4 GB frei, hält der Stem-Dienst an („Speicher fast voll – Stems angehalten“), der PC
  bekommt keine Titel mehr, Lieferungen werden abgelehnt. „Stems erzeugen“ und „Ganze Bibliothek“ sagen vorher, wie viel
  Platz es ungefähr braucht und ob es passt.
- **Stem-Dateien heißen „Titel [Stems]“** – neue von Anfang an, vorhandene ab dem nächsten Start des DJ-Pults.
- **Löschen** klappt auch, wenn ein Eintrag keine Datei mehr hat: er wird dann aus der Bibliothek genommen.
  Löschen eines Duplikats nimmt nicht mehr die Stem-Datei gleichen Namens mit.
- **Einträge ohne Datei** werden in der Musik-Liste der Zentrale nicht mehr gezeigt.
- Zwischenordner abgebrochener Läufe räumt der Stem-Dienst beim Start weg.

**⧉ Duplikate** (Zentrale → Speicher):

- **„Ganzen Zynthian nach Duplikaten durchsuchen“** prüft den ganzen Musik-Ordner (auch Stems) und die DJ-Bibliothek:
  gleiche Datei an zwei Stellen, Dateien mit exakt gleichem Inhalt (Prüfsumme), Einträge ohne Datei.
- Die Liste zeigt je Duplikat, welche Fassung bleibt (✓) und welche geht (✕). **„Alle Duplikate löschen“** (zweimal
  tippen) räumt alles auf einmal auf. Behalten wird die beste Fassung: im Ordner Künstler/Album, ohne „(2)“ im Namen, mit
  den meisten Angaben (Tempo, Tonart, Sterne). Playlists und Kisten zeigen danach auf sie.
- **Ähnliche Titel** (gleicher Künstler, Titel und Länge, aber andere Datei – z. B. MP3 und FLAC) stehen nur als
  Hinweis da und werden nur gelöscht, wenn man sie ankreuzt.
- Vor dem Löschen wird jede Datei noch einmal geprüft; hat sie sich seit der Suche geändert, bleibt sie.
- Gelöscht wird nur, wenn das DJ-Pult zu ist.

**Wenn die Karte gerade voll ist:** Ein Update braucht etwas Platz. Erst unter Zentrale → Speicher ein paar große
Dateien löschen (z. B. einige Stems), dann aktualisieren, dann die Duplikat-Suche.

## Neu in Version 6.83 – Zynthian rechnet nicht mehr doppelt, wenn der PC übernimmt

- **Fehler:** Hatte der Zynthian einen Titel schon angefangen, als sich das PC-Programm meldete, hat er ihn trotzdem zu Ende
  gerechnet – 10–20 Minuten mit allen Rechenkernen, während der PC parallel die übrigen Titel trennte. Der Zynthian
  wirkte in der Zeit sehr träge.
- **Jetzt:** Sobald sich der PC meldet, bricht der Zynthian seinen laufenden Titel innerhalb einer Sekunde ab. Der Titel
  bleibt in der Warteschlange (nicht als gescheitert vermerkt), und der PC holt ihn sich. In „Im Hintergrund“ steht
  dann „↷ … an den PC abgegeben“.
- Solange der PC rechnet, zählt der Zynthian die Warteschlange nur noch alle 2 Minuten statt alle 20 Sekunden (bei
  großen Bibliotheken spürbar).
- Unabhängig davon läuft weiter die **BPM/Tonart-Analyse** im Hintergrund, wenn nichts gespielt wird – sie ist deutlich
  leichter, kostet aber auch Rechenzeit. Soll gar nichts laufen: Zentrale → „❚❚ Pausieren“ (hält beides an; der PC
  bekommt dann ebenfalls keine Titel).

## Neu in Version 6.82 – Nacht-Analyse abbrechen

Bisher ging die Nacht-Analyse nur in der Zentrale wieder aus; am Gerät führte jedes Antippen bloß ins Mischpult, und
nach 8 Sekunden war die Gans wieder da. Jetzt lässt sie sich überall beenden:

- **Am Nacht-Bild:** Knopf **„■ Nacht-Analyse beenden“** unten rechts. Antippen anderswo führt wie bisher nur ins
  Mischpult, die Analyse läuft dann weiter.
- **Mit den Tasten:** CTRL → ⇄ Apps → **„■ Nacht-Analyse beenden“** (erscheint nur, solange sie läuft) → SEL.
- **In der Zentrale** (PC und Handy): Übersicht → „Im Hintergrund“ – der Knopf heißt, solange sie läuft,
  **„■ Nacht-Analyse beenden“**.

Beenden heißt: Der Nacht-Modus ist aus, ein gewähltes „danach ausschalten“ ist abgesagt, ein schon laufender
Ausschalt-Countdown ebenfalls. Ohne Rückfrage – neu starten geht jederzeit wieder (DJ-Pult ☰ oder Zentrale).
Tempo und Tonart werden danach wie gewohnt weiter ermittelt, aber nur, wenn nichts gespielt wird. Soll auch das ruhen:
Zentrale → „❚❚ Pausieren“.

## Neu in Version 6.81 – Stems am PC: deutlich weniger Leerlauf

- **Im Voraus holen:** Das PC-Programm lädt bis zu drei Titel vor, damit die Grafikkarte nie auf das WLAN wartet.
- **Fertige Datei statt vier Spuren:** Der PC baut die Stem-Datei jetzt selbst (mit demselben Bauplan wie der Zynthian,
  `dj/pc/stemdatei.py`) und schickt nur noch **eine** Datei zurück – etwa ein Drittel der bisherigen Datenmenge.
- **Alles gleichzeitig:** Während die Grafikkarte den nächsten Titel trennt, wird der vorige am Prozessor gepackt und
  hochgeladen.
- **Der Zynthian tut fast nichts mehr:** Er legt die fertige Datei nur noch in den Stems-Ordner. Das frühere Zusammenbauen
  (fünf Tonspuren kodieren) entfällt bei Lieferungen vom PC.
- Das laufende PC-Programm erneuert sich von selbst, sobald der Zynthian 6.81 hat (einmal neu starten schadet nicht).
- **Nebenbei behoben:** Manche ffmpeg-Fassungen schreiben das Inhaltsverzeichnis der MP4 an den Dateianfang; dann
  scheiterte das Anhängen des Stem-Verzeichnisses („moov steht nicht am Dateiende“). Jetzt klappt beides – am PC und
  am Zynthian.

## Neu in Version 6.80 – Stems am PC rechnen (Windows)

Das Trennen eines Titels dauert auf dem Zynthian 10–20 Minuten. Ein PC – am besten mit NVIDIA-Grafikkarte – schafft
das viel schneller. Dafür gibt es jetzt ein kleines Programm für Windows.

- **Holen:** Zentrale → Übersicht → Karte „Stems“ → **„🖥 Stems am PC rechnen (Windows)“**. Es lädt die Datei
  `Zynthian-Stems.bat`. Irgendwo ablegen (z. B. Desktop) und doppelklicken. Fragt Windows nach („Der Computer wurde
  durch Windows geschützt“): „Weitere Informationen“ → „Trotzdem ausführen“.
- **Erster Start:** Das Programm richtet sich selbst ein – Python, PyTorch für die Grafikkarte, Demucs. Das sind mehrere
  GB und dauert 5–20 Minuten. Bricht es ab, einfach noch einmal starten: es geht dort weiter. Die geladenen
  Installationsdateien räumt es danach selbst weg. Alles liegt in `%LOCALAPPDATA%\ZynStems` (zum Entfernen: Ordner löschen).
- **Danach:** Fenster offen lassen. Es holt Titel aus der Stems-Warteschlange (Zentrale → Musik → „≋ Stems erzeugen“
  oder „Ganze Bibliothek in Stems zerlegen“), trennt sie und schickt vier Spuren zurück. Der Zynthian baut daraus
  dieselbe Stem-Datei wie sonst. Ist nichts zu tun, wartet es.
- **Der Zynthian schont sich:** Solange der PC sich meldet, rechnet der Zynthian selbst keine Stems („der PC rechnet die
  Stems“). Ist der PC aus, macht er nach gut zwei Minuten wie gewohnt allein weiter. Das Stem-Werkzeug auf dem Zynthian
  braucht man dafür nicht einmal.
- **Rücksicht wie überall:** Im Auftritts-Modus, bei „❚❚ Pausieren“ und solange am Zynthian gespielt wird, bekommt der PC
  keine Titel; fertige Lieferungen baut der Zynthian zusammen, sobald Ruhe ist.
- **Updates von selbst:** Der Starter holt das Programm bei jedem Start frisch vom Zynthian. Kommt mit einem
  Zynthian-Update eine neue Fassung, erneuert sich das laufende Programm selbst.
- **Ohne NVIDIA-Karte** rechnet es am Prozessor – geht, dauert länger. Reicht der Grafikspeicher für einen sehr langen
  Titel nicht, rechnet es diesen einen am Prozessor.
- Hat der Zynthian eine neue Adresse, fragt das Programm danach und merkt sie sich. Ist in der Zentrale eine PIN
  gesetzt, fragt es einmal danach.

## Neu in Version 6.79 – Die Gans arbeitet einen Stapel ab

- **Links neben der Gans liegt ein Stapel Alben.** Jedes Mal nimmt sie das oberste, reicht es in die andere Hand, legt die
  Platte auf den Plattenspieler, hört zu und stellt das Album dann in die Vitrine.
- **Der Stapel ist die Fortschrittsanzeige:** Er schrumpft mit dem Prozentwert – je weniger Alben übrig sind, desto
  weiter ist die Arbeit. Bei 100 % ist die Kiste leer.
- **Zufälliges Fach:** Die Hand schiebt jedes Album in ein anderes, zufällig gewähltes Fach (nie zweimal hintereinander dasselbe).
- Weiterhin sparsam: 146 Zeichenteile, 8 Bilder pro Sekunde.

## Neu in Version 6.78 – Bandcamp-Playlists im Ganzen holen · die Gans legt jetzt Platten auf

**Bandcamp-Playlists** (Zentrale → ◈ Bandcamp → „Deine Bandcamp-Playlists“)

- Die Playlists aus der Bandcamp-App erscheinen mit: wie viele Titel, aus wie vielen Käufen, was davon auf dem Zynthian fehlt.
- **„⬇ Playlist laden“** holt alles, was dafür fehlt, im gewählten Format – wahlweise **nur die Titel der Playlist**
  (Standard, spart Platz) oder **ganze Alben** (Häkchen). Ist schon alles da, heißt der Knopf „♪ Ins DJ-Pult übernehmen“.
- **Im DJ-Pult** entsteht eine Playlist gleichen Namens, in der Reihenfolge von Bandcamp. Sie füllt sich, sobald das
  DJ-Pult die neuen Titel einmal eingelesen hat (also nach dem nächsten Start des DJ-Pults; solange steht „vorgemerkt“ da).
- Liegt von einem Album nur ein Teil da, steht in der Liste „x Titel da (Playlist)“. Lädst du später das ganze Album im
  selben Format, ersetzt es den Teil im selben Ordner.
- Titel, die nicht (mehr) als Kauf mit Download in deiner Sammlung sind, werden gezählt und übersprungen.
- Wie der ganze Abgleich: ohne offizielle Schnittstelle. Die Playlist-Abfrage ist bei Bandcamp noch jung – klappt sie
  nicht, steht der Grund in der Karte, und die Sammlung funktioniert trotzdem.

**Die Gans** (Bild bei Analyse und Stems)

- Sie legt die Platte jetzt auf einen **Plattenspieler**, dahinter stehen **zwei große Boxen**, die im Takt pumpen; danach
  stellt sie das Album in die Vitrine. Der Kopfhörer ist weg.
- Die Fächer heißen **Darkpsy, Hiphop, Downtempo, Bands, Jazz, Tekk**.
- Schnabel ohne die beiden dunklen Punkte; beim Zuhören sind die Augen genießerisch zu, sonst offen – mit Blinzeln.
- Kostet nicht mehr Rechenzeit als vorher (150 statt rund 170 Zeichenteile, weiter 8 Bilder pro Sekunde).

## Neu in Version 6.77 – Die Gans trägt den Kopfhörer richtig

- Im Bild, in dem die Gans die Alben ins Regal sortiert (Nacht-Analyse und Stems), saß die zweite Kopfhörer-Muschel
  vorn auf dem Auge. Jetzt läuft der Bügel über den Scheitel und verschwindet hinter dem Kopf; zu sehen ist nur die
  Muschel am Ohr, das Auge bleibt frei. Die langen Arme bleiben, wie sie sind.

## Neu in Version 6.76 – Zentrale: Bandcamp-Abgleich und WLAN verwalten

**◈ Bandcamp** (neue Seite in der Zentrale, am PC und am Handy)

- **Verbinden:** einmal den Anmelde-Keks „identity“ aus dem Browser einfügen (die Seite erklärt, wo er steht). Ein Passwort
  wird nie abgefragt. Der Keks liegt nur auf dem Zynthian, nicht in Sicherungen und nicht in Berichten; „Abmelden“ löscht ihn.
- **Sammlung durchsuchen:** alle Käufe mit Cover, Suche nach Künstler oder Album, Filter „fehlt auf dem Zynthian“ ·
  „alle“ · „schon da“ · „meine Auswahl“, sortiert nach Kaufdatum oder Künstler.
- **Abgleich:** Als „✓ auf dem Zynthian“ gilt, was als Ordner („Künstler/Album“ oder „Künstler - Album“) oder mit passenden
  Tags in der DJ-Bibliothek da ist. Kleine Abweichungen im Namen können ein Album fälschlich als „fehlt“ zeigen.
- **Einzeln auswählen und laden:** Häkchen setzen, **Format wählen** (MP3 320, MP3 V0, FLAC, AAC, Ogg, ALAC, WAV, AIFF –
  das zuletzt gewählte wird gemerkt), „⬇ laden“. Es wird nie von selbst alles geladen.
- **Wohin:** Alben nach „MUSIK gekauft/Künstler/Album“, Einzeltitel nach „MUSIK gekauft/Künstler“. Gibt es das Album
  schon in einem anderen Format, landet das neue daneben („Album (flac)“). Neue Titel erscheinen beim nächsten Start des DJ-Pults.
- **Rücksicht:** Geladen wird nacheinander, mit Platzprüfung vorher. Solange gespielt wird, wartet der Lader; im
  Auftritts-Modus lädt er gar nicht. Die Auswahl bleibt gemerkt und wird nach einem Neustart oder Abbruch fortgesetzt
  („▶ Weiterladen“).
- **Ehrlich gesagt:** Bandcamp bietet dafür keine offizielle Schnittstelle. Der Zynthian nutzt dieselben Wege wie die
  Bandcamp-Seite. Weist Bandcamp ihn als Automaten ab, richtet er einmal ein Hilfspaket ein (curl_cffi, braucht Internet)
  und versucht es noch einmal. Ändert Bandcamp seine Seite, kann der Abgleich ausfallen, bis ein Update kommt.
- **Noch nicht dabei:** Playlists aus der Bandcamp-App.

**📶 WLAN** (neue Seite in der Zentrale)

- **Gespeicherte Netze** sehen, eines **bevorzugen** (gewinnt, wenn mehrere in Reichweite sind), **wechseln** und
  **löschen** (zweimal tippen). Das Netz, über das der Zynthian gerade verbunden ist, lässt sich nicht löschen.
- **Netz eintragen – auch im Voraus:** z. B. den Handy-Hotspot oder das WLAN im Proberaum; es muss nicht in Reichweite
  sein. „Netze in der Nähe suchen“ zeigt, was der Zynthian gerade sieht.
- **„∞ Hartnäckig verbinden“:** Der Zynthian gibt nach ein paar Fehlversuchen nicht mehr auf, sondern versucht es immer
  wieder. Das kann helfen, wenn er das WLAN „vergisst“. Neu eingetragene Netze sind von selbst hartnäckig.
- Nach einem Wechsel ist die Zentrale nur noch aus dem neuen Netz erreichbar, eventuell unter einer neuen Adresse.

## Neu in Version 6.75 – Analyse und Stems pausieren (Zentrale, am PC und am Handy)

- **Zentrale → Übersicht → „Im Hintergrund“ → „❚❚ Pausieren“** hält die BPM/Tonart-Analyse und das Stem-Trennen an –
  wahlweise **bis du weitermachst**, für **1, 3 oder 8 Stunden**. Eine Pause auf Zeit endet von selbst.
- **„▶ Weitermachen“** (derselbe Knopf) lässt beides sofort wieder laufen.
- **Nichts geht verloren:** Ein angefangener Stem-Titel bleibt stehen und läuft danach an derselben Stelle weiter; die
  Analyse rechnet den gerade laufenden Titel noch zu Ende (wenige Sekunden) und ruht dann.
- **Überall sichtbar:** In der Übersicht steht „von dir pausiert (bis 14:30)“, ebenso auf der Handy-Seite, im
  Stems-Fenster am Gerät und im Nacht-Bild.
- Die Pause übersteht einen Neustart. Sie gilt zusätzlich zu den Pausen, die es schon gab (es wird gespielt, DJ-Pult
  offen, Auftritts-Modus) – die macht der Zynthian weiterhin von selbst.

## Neu in Version 6.74 – Stems: „jeder Titel scheitert“ behoben, Werkzeug repariert sich selbst

- **Was los war:** Dem Stem-Werkzeug fehlte sein wichtigster Teil (Demucs). Die Zentrale zeigte trotzdem
  „eingerichtet ✓“, weil sie nur nachsah, ob es den Ordner gibt – und der Dienst hakte Titel für Titel als gescheitert ab.
- **„Eingerichtet ✓“ stimmt jetzt:** Es steht nur noch da, wenn Demucs und PyTorch wirklich vorhanden sind. Sonst
  erscheint wieder der Knopf „≋ Stem-Werkzeug einrichten“.
- **Repariert sich selbst:** Merkt der Dienst, dass das Werkzeug unvollständig ist, richtet er es einmal von selbst neu
  ein (≈ 1 GB, braucht Internet; nicht im Auftritts-Modus) und macht danach weiter. In der Übersicht steht solange
  „Stem-Werkzeug ist unvollständig – wird von selbst neu eingerichtet“.
- **Nichts geht verloren:** Titel, die nur wegen des Werkzeugs gescheitert waren, kommen von selbst noch einmal dran.
  Liegt es am Werkzeug, wird kein Titel mehr als gescheitert abgehakt.
- **Besserer Bericht:** Der Fehlerbericht nennt jetzt, welches Python die Umgebung benutzt, was in ihr liegt und wie
  die Einrichtung endete.

## Neu in Version 6.73 – Mixxx 2.6 kommt fertig gebaut von GitHub

- **Kein stundenlanges Bauen mehr.** „Mixxx 2.6 einbauen“ (Zentrale → Stems, Handy-Seite oder am Zynthian unter
  Einstellungen → DJ-Pult) lädt jetzt ein fertiges Paket von GitHub, prüft es, packt es aus und startet es einmal zur
  Probe. Das dauert wenige Minuten statt 1–2 Stunden; nötig sind Internet und rund 1 GB freier Platz.
- **Warum der Bau bisher mit „Bau abgebrochen“ endete:** Ein mitgelieferter Baustein von Mixxx (Export für
  Denon-Geräte) lässt sich mit dem Compiler dieses Systems nicht übersetzen. Er ist jetzt abgeschaltet – am DJ-Pult
  fehlt dadurch nichts.
- **Abgebrochen? Einfach nochmal tippen.** Ein halber Download wird fortgesetzt, ein beschädigtes Paket neu geladen.
  Das bisherige Mixxx bleibt stehen, bis das neue geprüft ist.
- **Aufgeräumt wird von selbst:** Nach dem Einbau verschwinden die Installationsdatei und der Quellcode vom früheren
  Bauversuch (mehrere GB).
- **Fehler sind sichtbar:** Der Grund steht direkt neben „Fehler: …“, das Protokoll liegt auf der Karte (übersteht den
  Neustart), und ein Bericht `mixxx26-fehler-…` geht mit den anderen Meldungen an die Diagnose.
- Im **Auftritts-Modus** wird nichts geladen.
- Nur wenn es für das System kein fertiges Paket gibt, baut der Zynthian wie früher selbst.
- Das Paket baut GitHub selbst (Action „Mixxx 2.6 bauen“) und probiert es vor dem Ablegen auf einem frischen System aus.

## Neu in Version 6.72 – Neue Gans, Nacht-Bild sofort, danach ausschalten, ♪-Knopf weg

- **Die Gans** steht jetzt groß im **schwarzen Anzug** da – lange Arme und Beine, schwere Goldketten mit Medaillon,
  Kopfhörer. Sie hört jedes **Album** an (Hülle mit Cover, die Schallplatte schaut heraus), nickt im Takt und schiebt es ins
  passende Fach im Regal; darüber ein kleiner Equalizer, aus dem Kopfhörer steigen Noten.
- **Nacht-Bild sofort:** Nach dem Wechsel aus dem DJ-Pult erscheint gleich die Gans – nicht erst kurz das Mischpult.
- **Tastenlicht im Nacht-Bild:** ganz ruhig, leicht wabernd, in Gold, Glut, Rubin und Samt; ab und zu glimmt eine Taste auf.
- **Nach der Nacht-Analyse ausschalten (einstellbar):** im DJ-Pult unter ☰ → 🌙 Nacht-Analyse („Analysieren“ ·
  „… dann ausschalten“ · „… mit Stems, dann aus“) oder in der Zentrale unter „Im Hintergrund“. Vor dem Ausschalten zählt das
  Nacht-Bild 2 Minuten herunter – antippen = anlassen. Läuft dann gerade ein Programm, bleibt er an. Die Wahl gilt für eine Nacht.
- **Der ♪-Knopf oben rechts (und der ♫-Knopf von Barden Beats) ist weg** – er fragte alle paar Sekunden nach, ob er sich zeigen
  soll. Wechseln geht wie gewohnt über BACK 3 s, CTRL (⇄ Apps) oder die Menüs. Das Update schaltet die alten Dienste ab.

## Neu in Version 6.71 – Die Gans räumt ins Regal

- Im Nacht-Bild schiebt die Gans jeden angehörten Titel jetzt in ein **Regal mit sechs Fächern** (Tonart, Tempo, Stimmung);
  das Fach, in das gerade etwas kommt, leuchtet kurz auf.

## Neu in Version 6.70 – Stems: „0 Titel eingereiht“ behoben, ganze Bibliothek mit einem Tipp

- **Fehler behoben:** Titel aus früheren Versuchen lagen noch im Ordner „Stems erzeugen“ – nochmal einreihen zählte sie als „schon da“
  und meldete „0 Titel eingereiht“. Und ein Titel, der einmal gescheitert war, wurde danach still für immer übersprungen.
  Jetzt sagt die Meldung genau, was passiert: „✓ 12 neu eingereiht · 280 warten schon · 8 waren gescheitert und kommen noch einmal
  dran · 5 haben schon Stems“. Gescheiterte Titel kommen beim erneuten Einreihen wieder dran.
- **Zentrale → Übersicht → Stems: „≋ Ganze Bibliothek in Stems zerlegen“** – reiht alles aus „MUSIK gekauft“ ein (außer
  Titeln, die schon Stems haben). Das dauert auf dem Pi pro Titel etwa 10–20 Minuten und läuft im Hintergrund; während das
  DJ-Pult läuft, pausiert es.
- **„Im Hintergrund“** zeigt jetzt die echte Warteschlange, wie viele Titel gescheitert sind und den letzten Fehlergrund.
  Jeder neue Fehlergrund geht außerdem als Bericht an die Diagnose.

## Die Zentrale als Android-App

Die App **Zynthian-Zentrale** sucht den Zynthian im WLAN von selbst (zuletzt benutzte Adresse → zynthian.local → das ganze
Netz) und zeigt dann seine Zentrale – handytauglich, mit allem: Musik, Hochladen (Dateiauswahl des Handys), Aufnahmen,
Speicher, Hotkeys, Sichern, Stabilität, Updates. Heruntergeladenes (Sicherungen, Aufnahmen, Berichte) landet im Ordner
„Download“. Rechts unten ⇄ = zurück zur Suche (z. B. neu verbinden).

- **Installieren (seit 11.81 am einfachsten):** Zentrale → Übersicht → „📲 App laden (APK)“. Oder auf GitHub unter gansklebrig/zynsimple → Releases → „Zynthian-Zentrale (Android)“ → `Zynthian-Zentrale.apk`,
  oder in **Obtainium** das Repository `gansklebrig/zynsimple` eintragen.
- **Updates:** sucht die App selbst alle 6 Stunden, lädt im WLAN vor; „⬇ App-Update“ unten links = ein Tipp.
  Abgebrochene Downloads gehen an derselben Stelle weiter, alte Installationsdateien räumt sie selbst weg.
- Nur Android. Der Code liegt im Ordner `android/` und wird bei jeder Änderung von GitHub gebaut.

## Neu in Version 6.69 – Zentrale: Tasten, Sichern, Stabilität · Nacht-Bild · Stem-Werkzeug repariert

- **Zentrale → ⌨ Tasten:** alle Hotkeys von Mischpult, DJ-Pult, Barden Beats und Tekk-Maschine auf einen Blick. Funktion wählen
  (Gruppen links, Suche oben), dann im Tastenbild die Tasten in der Reihenfolge antippen, wie du sie drücken willst – die letzte
  löst aus. Funktionen mit ↻ gehören auf einen Drehregler. „liegt schon auf … – wird ersetzt“ und **↶ Rückgängig** statt Nachfragen.
- **Zentrale → 🛟 Sichern:** alle Einstellungen, Hotkeys, Pads, Szenen und die DJ-Bibliothek (Sterne, BPM, Tonart, Playlists)
  als **eine ZIP-Datei** herunterladen – und wieder zurückspielen (der jetzige Stand wird vorher gesichert = Rückgängig).
  Jeden Tag entsteht von selbst eine Sicherung auf dem Zynthian (die letzten 5 bleiben). Keine Musik in der Sicherung.
- **Zentrale → 📈 Stabilität:** Dauertest starten/beenden und mitverfolgen, Berichte öffnen; dazu eine Übersicht der letzten Tage
  (Abstürze, Hänger, Aussetzer, ungeplante Wechsel, Unterspannung, Wärme) und das Protokoll zum Filtern.
- **Musik → Tags bearbeiten:** jetzt auch **BPM und Tonart** (mit Camelot-Angabe) von Hand korrigieren.
- **Nacht-Analyse:** Im Mischpult erscheint nach ein paar Sekunden das **Nacht-Bild** – eine Gans mit Krone, Goldkette und
  Kopfhörer hört jeden Titel an und räumt ihn in die Kisten; daneben schlicht der Titel, „Titel 37 von 412“ und ein Balken.
  Antippen oder eine Taste = zurück ins Mischpult, die Analyse läuft weiter. Nur 8 Bilder pro Sekunde, kostet kaum Leistung.
- **Stem-Werkzeug einrichten (Fehler behoben):** Zwischendateien liegen jetzt auf der Karte statt im zu kleinen Arbeitsspeicher-/tmp,
  Bau-Werkzeug für Pakete ohne fertige Pi-Fassung wird mitinstalliert, PyTorch wird notfalls in einer älteren Fassung geholt, und
  Fehler von pip gehen nicht mehr verloren. Schlägt es fehl, steht der Grund in der Zentrale und ein Bericht geht automatisch an die
  Diagnose. Das Protokoll liegt in `zynsimple/stems-install.log`.
- **Wache:** Ein bestellter Wechsel aus dem DJ-Pult wurde manchmal als „ungeplanter Wechsel“ gemeldet (der Merker war schon weg,
  wenn die Wache nachsah). Behoben – die Fehlerberichte enthalten nur noch echte Überraschungen.

## Neu in Version 6.68 – Hotkeys: eigene Tasten-Kombinationen (bis zu 3 Tasten, auch Tasten + Drehregler)

Jede Funktion lässt sich auf eine eigene Tasten-Kombination legen – ohne Computer, direkt am Gerät:

- **Mischpult:** Einstellungen → Bedienung → **Hotkeys**. Oben wählst du das Programm (Mischpult, DJ-Pult,
  Barden Beats, Tekk-Maschine), links die Gruppe, rechts die Funktion.
- **DJ-Pult:** ☰ → **⌨ Hotkeys**.
- **So geht's:** Funktion antippen → „Jetzt die Tasten drücken“. Du drückst die Tasten so, wie du sie später drücken
  willst – bis zu drei zusammen. Die **zuletzt gedrückte löst aus**, die anderen hältst du vorher. Sobald alles
  losgelassen ist, ist es gespeichert. Die gedrückten Tasten leuchten im Tastenbild mit.
- **Drehregler:** Funktionen mit „Tasten + Regler“ (Lautstärke, Filter, Tempo, Crossfader …): Tasten halten und dabei
  den gewünschten Regler drehen – z. B. „REC + Regler 1“ = Lautstärke Deck A.
- Lag die Kombination schon auf einer anderen Funktion, steht „ersetzt: …“ da – **↶ Rückgängig** stellt alles wie vorher.
  „✕ Belegung löschen“ = wieder der Standard. Jede Zeile zeigt, was gerade gilt („Standard: PLAY“ oder „⌨ REC + PLAY“).
- **Fest:** BACK (zurück, 3 s = System-Menü) und STOP (Panik) lassen sich nie belegen. ALT und CTRL sind Ebenen-Tasten
  und können nur gehalten werden (an den Anfang einer Kombination).
- Tasten, mit denen eine Kombination beginnt, warten einen Augenblick (bis 0,45 s oder bis zur nächsten Taste) –
  kommt keine Kombination, tun sie danach ganz normal das Übliche. Alle anderen Tasten wirken sofort wie immer.
- Im DJ-Pult gelten neue Hotkeys beim nächsten Start des DJ-Pults, im Mischpult sofort.
- **Dauertest:** drückt jetzt auch mehrere Tasten zusammen und Tasten + Regler. Damit die Hotkey-Erkennung mitgeprüft
  wird, gelten während des Tests ein paar harmlose Test-Hotkeys (nur in Programmen ohne eigene Hotkeys). Deine Hotkeys
  werden vorher gesichert und danach zurückgespielt; Aufnahme und Auftritts-Modus lösen im Test nie aus.

## Neu in Version 6.67 – Zentrale: Analyse repariert, Stems einrichten

- **Fehler gefunden: „alles analysiert“, obwohl BPM und Tonart fehlten.** Zum Dekodieren braucht die Analyse
  das Programm ffmpeg – das kam bisher nur mit dem Stem-Werkzeug auf den Zynthian. Ohne es scheiterte jeder
  Titel sofort, wurde als „nicht bestimmbar“ abgehakt, und die Zentrale zählte nur die noch nicht versuchten
  Titel (also 0). Jetzt installiert die Analyse ffmpeg selbst (einmal pro Stunde versucht, braucht Internet),
  und solange es fehlt, bleibt jeder Titel offen.
- **Zentrale → Übersicht → „Im Hintergrund“** zeigt jetzt die echte Zahl: „X von Y Titeln ohne BPM/Tonart“,
  welcher Titel gerade dran ist, warum die Analyse pausiert und wie viele sich wirklich nicht bestimmen ließen.
- **„Fehlende neu versuchen“** vergisst alle Fehlschläge und fängt von vorn an. **„Nacht-Analyse“** arbeitet
  durch, auch wenn im Mischpult Ton läuft (endet von selbst, wenn alles fertig ist).
- **Neue Karte „Stems“ in der Zentrale:** Stem-Werkzeug einrichten (≈ 1 GB) und Mixxx 2.6 bauen – mit
  Fortschrittsbalken, ohne ans Gerät zu müssen. Darunter der Weg zu „Stems erzeugen“ für einzelne Titel.

## Neu in Version 6.66 – Mischpult baut sich bei Tastendrücken nicht mehr komplett neu auf

- **Menüs und Einstellungen:** wandert die Auswahl mit Pfeilen oder Drehregler, bewegt sich nur noch der goldene Rahmen.
  Bisher wurde bei jedem Schritt die ganze Seite neu gezeichnet.
- **Mischer:** wechselt der gewählte Kanal (◀ ▶ oder Antippen) auf derselben Seite, werden nur die beiden betroffenen Kanäle und
  die LIVE-Spalte neu gezeichnet. Mute, Solo und Effekt an/aus zeichnen wie bisher nur den einen Kanal.
- Komplett neu aufgebaut wird nur noch, wenn sich wirklich das ganze Bild ändert: andere Seite, Spur dazu oder weg, Szene.
## Neu in Version 6.65 – DJ-Pult: Fenster füllt den Bildschirm, Pad-Seiten, Stems auf den Reglern, bessere Analyse

- **Leerer Rand rechts und unten behoben:** Ohne Fensterverwaltung öffnete Mixxx sein Fenster manchmal kleiner als
  der Bildschirm. Der DJ-Helfer zieht es jetzt alle paar Sekunden auf die volle Größe (nur das Hauptfenster, nie
  einen Dialog).
- **PAD = Pad-Seite.** Drei Seiten zu je 8 Pads (F1–F4, ALT + F1–F4): **1 Live** (Stotter, Echo, Hall, Bandbremse,
  Wirbel, Tauchen, Steigen, Bass weg) · **2 Klang** (Strudel, Phaser, Gate, Ferne, Dub-Echo, Zerre, Bitcrusher,
  Autopan) · **3 Band** (Echo-Ausstieg, Aufbau, Break, Rückwärts, Schleife 1 Schlag, Stotter schnell, Spinback, Tremolo). Die PAD-Taste leuchtet in der Farbe der Seite (rot · gold · gelb), die Leiste zeigt die Belegung.
  ALT + PAD bleibt Auto-DJ; „Handpan im Mix“ liegt in der Ebene Handpan auf F1.
- **Alle 24 Pads frei belegbar:** ☰ → „◉ Pads“ → Seite wählen → Pad antippen → Effekt antippen. Oder direkt am Gerät:
  Pad halten und einen Regler drehen. Eine alte Belegung (8 Pads) wird zu Seite 1.
- **Stem-Titel: Höhen, Mitten, Tiefen regeln die Spuren.** Ist ein Titel in Spuren zerlegt, steuern die Regler
  Höhen → **Gesang**, Mitten → **Melodie**, Tiefen → **Bass** (drücken: Spur voll bzw. Bass aus/an), statt dem Gesang
  die Höhen oder dem Bass die Tiefen wegzunehmen. Für die Drums gibt es den Regler „Drums“ (Regler halten + drehen,
  um ihn auf einen Drehregler zu legen). Im Bild zeigen die Regler-Spalten dann Gesang · Melodie · Bass · Drums.
  Ohne Spuren bleibt alles beim Equalizer. (Stems gibt es nur mit Mixxx 2.6.)
- **Analyse von Tempo und Tonart:**
  - Ein offener Eingang im Mischpult (leises Rauschen) zählte schon als „es wird gespielt“ und hielt die Analyse an –
    jetzt erst ab -42 dB statt -50 dB.
  - Titel, bei denen früher nichts herauskam, werden mit dieser Fassung noch einmal versucht.
  - Der Status nennt den Grund, wenn sie ruht (DJ-Pult offen, Auftritts-Modus, im Mischpult wird gespielt …).
  - Am schnellsten geht es über Nacht: ☰ → „🌙 Nacht-Analyse“.

## Neu in Version 6.64 – „Alle gespeicherten Meldungen senden“ räumt danach auf

- Ist **alles** auf GitHub angekommen, werden die gesendeten Meldungen auf dem Gerät gelöscht: Berichte und alte Protokolle
  verschwinden, laufende Protokolle (`*.log`) werden nur geleert, damit die Programme weiter hineinschreiben können.
- Bricht das Senden ab (kein Internet, Schlüssel falsch), bleibt alles liegen. Was sich während des Sendens verändert hat,
  bleibt ebenfalls – es kommt beim nächsten Mal mit.
- Die Meldung am Knopf sagt, was aufgeräumt wurde und wie viel Platz frei geworden ist. Einstellungen und Schlüssel bleiben.

## Neu in Version 6.63 – DJ-Pult: neue Ansicht, Übergang auf MIXER, Tonart in der Liste, Nacht-Analyse

**Ansicht:** Höhen, Mitten, Tiefen und Filter stehen jetzt immer außen – Deck A links, Deck B rechts, untereinander.
Dazwischen wahlweise:
- **Pult** – große Decks (Titel, Restzeit, Tempo, Tonart, SYNC, Übersicht), dazwischen Lautstärken und Überblender;
- **Liste** – schmale Deckzeilen mit Überblender, darunter die Übersicht beider Titel und viel Platz für die Titelliste;
  die Lautstärken stehen dann unten in den Regler-Spalten.

Umschalten: **☰ → ⚙ Einstellungen → Bildschirm** (sofort, ohne Neustart) oder Einstellungen → DJ-Pult → „DJ-Pult: Ansicht“.
**ZS3** macht die Titelliste groß (die Regler bleiben stehen) und wieder klein. Die frühere Umschaltung „≡ Liste / ▦ Pult“
gibt es nicht mehr – die Liste ist immer zu sehen.

**Titelliste:** Das DJ-Pult stellt die Spalten einmal ein: **Interpret · Titel · Bewertung · Tonart · BPM · Dauer**
(vorher lagen Titel und Tonart rechts außerhalb des Bildes). Was du danach in Mixxx selbst umstellst, bleibt.

**MIXER = Übergang.** Antippen: Das andere Deck startet auf der nächsten Eins (einstellbar, siehe 11.82) und im Tempo des laufenden (Sync), kommt
über **8 Takte** herein, in der Mitte werden die **Bässe getauscht** (nie zwei Bassläufe übereinander), das alte Deck wird
in der zweiten Hälfte leicht ausgedünnt und hält am Ende an – Bass, Filter und Lautstärke stehen dann wieder auf normal
für den nächsten Titel. Läuft der Überblender gerade auf der Seite des alten Decks, fährt er hinüber; steht er in der
Mitte, geht es über die Lautstärken.
- **MIXER nochmal** während des Übergangs = zurück, das alte Deck spielt weiter wie vorher. STOP nimmt ihn auch zurück.
- **MIXER halten + Regler drehen** = Länge: 4 · 8 · 16 · 32 Takte (wird gemerkt).
- Passen die Tonarten nicht zusammen (Camelot-Rad) oder liegen die Tempi weit auseinander, steht das als Hinweis in
  der Leiste – der Übergang läuft trotzdem.
- Ebene wechseln: **ALT + MIXER** (ALT + ◀ ▶ lädt seit 7.8 wie ◀ ▶ einen Titel).

**Nacht-Analyse:** Tonart und Tempo ermittelt der Zynthian ohnehin im Hintergrund, sobald nichts gespielt wird und das
DJ-Pult zu ist. Neu: **☰ → „🌙 Nacht-Analyse“** zeigt, wie viele Titel noch fehlen, schließt das DJ-Pult und lässt den
Zynthian im Mischpult rechnen (etwa 1–2 Minuten je Titel) – dabei stört auch ein offener Eingang im Mischpult nicht mehr.
Ist alles erledigt, endet die Nacht-Analyse von selbst. Mixxx verfeinert das Tempo beim Laden ins Deck noch.

## Neu in Version 6.62 – Dauertest drückt auch in der Tekk-Maschine

- Der **Dauertest** drückt jetzt auch in der **Tekk-Maschine** wahllos Tasten und dreht an den Reglern (braucht die
  Tekk-Maschine ab 0.45; eine ältere Fassung wird wie bisher nur gestartet und beobachtet). **BACK lange halten** beendet
  ihn auch dort.
- Vorher gesichert und danach zurückgespielt werden jetzt auch ihre Einstellungen, der laufende Track und die Set-Liste.
- Der **Auftritts-Modus** gilt ab Tekk-Maschine 0.45 auch dort (keine Updates, nichts von selbst ins Netz) und lässt sich
  in ihrem Menü ganz oben ausschalten.

---

## Neu in Version 6.61 – DJ-Pult: Titel mit ◀ ▶ laden, Handpan-Eingang schaltbar

- **◀ = gewählten Titel in Deck A, ▶ = in Deck B.** Spielt das Deck gerade, kommt erst ein Hinweis – **nochmal dieselbe
  Richtung (innerhalb von 3 s) = trotzdem laden.** So brauchst du keinen Drehregler mehr zum Laden: ZS3 öffnet die
  Titelliste, ▲ ▼ wählen, ◀ / ▶ laden. SEL lädt weiter ins freie Deck. (Seitenleiste und Liste wechseln geht per Antippen.)
- **Handpan-Eingang ist jetzt aus, bis du ihn brauchst:** ☰ → „◎ Handpan-Eingang“ schaltet ihn an/aus (dieselbe
  Einstellung wie im Mischpult unter Einstellungen → DJ-Pult). Aus = Mixxx rechnet den Eingang gar nicht erst mit, die
  Handpan-Ebene und die Handpan-Regler verschwinden, PAD sagt, wo man ihn einschaltet. Umschalten startet Mixxx kurz
  neu – läuft gerade Musik, gilt es erst beim nächsten Start (nichts wird unterbrochen).

## Neu in Version 6.60 – Pad-Effekte im DJ-Pult (F1–F4, ALT + F1–F4)

In der Ebene **Mischen** sind F1–F4 und ALT + F1–F4 jetzt **acht Live-Effekte** – wie die PAD-FX-Tasten eines
DJ-Controllers oder die Live-Tasten der Tekk-Maschine: **halten = an, loslassen = aus.** Sie wirken auf die Decks, die
gerade laufen (beide, wenn beide laufen). Vorher lagen dort die Sampler, die meist leer waren („Sampler ist leer“).

- **Ab Werk:** F1 Stotter · F2 Echo · F3 Hall · F4 Bandbremse · ALT + F1 Wirbel (Stotter, der jede Zählzeit schneller
  wird) · ALT + F2 Tauchen (Filter geht zu) · ALT + F3 Steigen (wird dünn) · ALT + F4 Bass weg.
- **Zur Auswahl:** Stotter, Stotter schnell, Wirbel, Schleife 1 Schlag, Echo, Dub-Echo, Echo-Ausstieg, Hall, Ferne,
  Aufbau, Tauchen, Steigen, Bass weg, Break (nur noch Höhen), Gate, Strudel (Flanger), Phaser, Zerre, Bitcrusher,
  Tremolo, Autopan, Rückwärts, Bandbremse, Spinback.
- **Umbelegen, ohne das Pult zu verlassen:** PAD halten, Pad halten und Regler 1 drehen (Regler 2 = Spur),
  loslassen = gespeichert. Oder **☰ → „Pad-Effekte“**: die acht Pads wie am Gerät angeordnet, antippen = Effekt wählen,
  „↺ Standard“ setzt alles zurück. Gilt sofort, ohne Neustart.
- **Tastenlicht:** Stotter/Bremse rot, Klang-Effekte gold, Filter/Bass gelb, gehaltenes Pad grün, freies Pad aus.
- **Spuren (Stems)** schaltest du weiter mit F1–F4 in den Ebenen Deck A / Deck B. STOP schaltet auch alle Pads aus.

## Neu in Version 6.59 – Sauberer Start: keine doppelten Starts, kein „anderes DJ-Pult“

- **♪-Knopf nur, wenn das Mischpult wirklich bereit ist.** Bisher erschien er schon beim Hochfahren über dem Startbild –
  auch wenn das Gerät gleich in ein anderes Programm wollte oder die Oberfläche noch hing. Wer ihn dann hielt, startete
  das DJ-Pult an allem vorbei, und kurz darauf kam der zweite Start hinterher. Jetzt zeigt er sich erst, wenn das
  Mischpult vorne steht und bedienbar ist, und verschwindet, sobald ein Wechsel ansteht oder die Oberfläche hängt.
- **Start ins zuletzt offene Programm wird angekündigt:** „Gleich: DJ-Pult“ (o. ä.) – **antippen oder eine Taste =
  im Mischpult bleiben.** Läuft schon ein anderes Programm (z. B. über ⇄ Apps gestartet), wird nichts mehr hinterher
  gestartet. Das DJ-Pult selbst startet auch bei mehreren Aufrufen zugleich genau einmal.
- **Kein dauerhafter Wechsel auf die Standard-Ansicht mehr:** Ging Mixxx in den ersten 20 Sekunden zu (z. B. ein Absturz
  beim ersten Tastendruck), schaltete das DJ-Pult bis zum nächsten Update fest auf die Mixxx-Ansicht „LateNight“ um –
  das sah aus wie ein ganz anderes DJ-Pult. Jetzt: das erste Mal normal neu starten; nur wenn es gleich nochmal passiert,
  für diese eine Sitzung LateNight. Die alte Merkdatei wird beim Update gelöscht.
- **DDJ beim Einschalten:** Das DJ-Pult wartet kurz nach dem Hochfahren auf den DDJ, wenn er beim letzten Mal dran war.
  Mixxx wird nur noch neu gestartet („DJ-Pult lädt neu …“), wenn der DDJ beim Start wirklich fehlte und später dazukommt.
- **Alter ♫-Knopf von Barden Beats entfernt:** Er konnte noch unter dem ♪-Knopf liegen (zwei Knöpfe, zwei Starts).
  Ihn räumen jetzt ZynSimple und Barden Beats beim Update ganz weg.

## Neu in Version 6.58 – Zentrale: alle Programme auf einen Blick aktualisieren, zurückholen, aufräumen

**Zentrale → ⚙ System & Updates:**
- **Barden Beats** zeigt jetzt Version und Stand und ob es bei GitHub **Neues** gibt. Das Update läuft sichtbar mit
  („Schritt 3 von 6 …“); geht etwas schief, steht der Grund daneben.
- **Alles aktualisieren:** ein Knopf holt nacheinander alles, wofür es etwas Neues gibt – Tekk-Maschine, Bard Hero,
  Barden Beats und zuletzt ZynSimple (dessen Update startet die Zentrale neu). Nicht Installiertes bleibt unberührt.
- **Vorige Version:** Tekk-Maschine, Bard Hero und Barden Beats lassen sich auf die Fassung vor dem letzten Update
  zurückstellen – zweimal tippen. Projekte, Einstellungen und Klänge bleiben. (ZynSimple selbst wie bisher am
  Zynthian: Einstellungen → System.)
- **Aufräumen:** zeigt, was von Updates liegen geblieben ist und wie viel Platz es belegt – abgebrochene Downloads,
  schon installierte Update-Dateien, Entpack-Reste, verworfene Fassungen von Barden Beats, der Paket-Zwischenspeicher –
  und löscht genau das. Eine fertig geladene neuere Version bleibt liegen, damit eine abgebrochene Installation ohne
  neuen Download weitergeht.

---

## Neu in Version 6.57 – Klang-Pack vom Rechner, ohne GitHub

In der Zentrale (am Rechner öffnen → System & Updates → **Klang-Pack der Tekk-Maschine**):

- **Pack-Ordner wählen und Klänge holen** – wähle den Ordner mit deinen gekauften Packs. Die Seite liest nur die Stellen,
  die die Tekk-Maschine braucht (rund 115 MB), und schickt sie im eigenen WLAN an den Zynthian. Die Packs bleiben auf
  deinem Rechner, nichts geht ins Internet.
- **Pack neu vermessen** – schickt die Dateien nacheinander ganz zum Zynthian; der schneidet daraus Klänge, schreibt auf,
  was er gefunden hat (ohne Ton, in den Diagnose-Ordner), und löscht jede Datei sofort wieder. Für neue Packs oder neue Regeln.
- Der alte Weg über ein privates GitHub-Repository steht zugeklappt darunter und wird nicht mehr gebraucht.
  Braucht die Tekk-Maschine ab 0.38.

---

## Neu in Version 6.56 – Startet im zuletzt offenen Programm, Notausgang BACK 10 s

- **Nach dem Einschalten** kommt der Zynthian jetzt in dem Programm hoch, das zuletzt offen war – Mischpult, DJ-Pult,
  Barden Beats, Bard Hero oder Tekk-Maschine. Gemerkt wird ein Programm, sobald es etwa 20 Sekunden läuft; kurze
  Zwischenstationen beim Wechseln oder Ausschalten zählen nicht. Wer lieber immer mit demselben Programm startet:
  Einstellungen → Spielen → ⏻ „Nach dem Einschalten“ (dort steht jetzt zuerst „zuletzt offenes Programm“).
- **Notausgang:** In jeder App **BACK 10 Sekunden am Stück halten** → zurück ins Mischpult – auch wenn die App hängt.
  (Nach 3 Sekunden geht wie immer das System-Menü auf; einfach weiter halten.) Das Mischpult gilt danach als zuletzt
  offen, damit der nächste Start nicht wieder in der hängenden App landet. Das steht auch im Protokoll der Wache.

---

## Neu in Version 6.55 – Klang-Pack: das Repository ist schon eingetragen

In der Zentrale (System & Updates → Klang-Pack der Tekk-Maschine) steht `gansklebrig/tekk-soundpacks` jetzt ab Werk im Feld.
Es fehlt nur noch der Schlüssel (`github_pat_…`): einfügen, „Speichern und prüfen“, dann „Klänge holen“. Der Schlüssel
bleibt auf dem Gerät und steht in keinem Repository.

---

## Neu in Version 6.54 – Auftritts-Modus; der Dauertest gilt jetzt für alle Programme

**Auftritts-Modus: ⇄ Apps → 🎤 Auftritts-Modus → Einschalten.** Ein Schalter für das ganze Gerät, er übersteht Neustarts:

- **keine Update-Suche, keine Updates** – in ZynSimple, DJ-Pult, Zentrale, Barden Beats und Bard Hero,
- **nichts im Hintergrund:** Titel-Analyse, Stems und Diagnose-Upload ruhen (die Wache schreibt weiter mit),
- **nach einem Neustart** – auch durch den Wachhund – kommt das Gerät **im zuletzt benutzten Programm** zurück.
- **Check auf derselben Seite:** Strom (Unterspannung?), Wärme, Speicher, Ton (Aussetzer in den letzten 10 Minuten),
  angesteckte USB-Geräte, Wachhund – mit ✓ / ⚠ / ✗ und einem Satz, was zu tun ist. Er sperrt nichts.
- **Ausschalten geht in jedem Programm:** Mischpult ⇄ Apps → 🎤 · DJ-Pult ☰ → „Auftritts-Modus ist an“ ·
  Barden Beats System-Menü (ganz oben) · Bard Hero Titelmenü. In der Tekk-Maschine folgt der Eintrag.

**Dauertest:** drückt jetzt auch in **Bard Hero** wahllos Tasten (ab Bard Hero 1.4), und BACK lange halten beendet
ihn auch dort. Für die anderen Programme gilt ein gemeinsamer Vertrag (Marke `/run/zynsimple-dauertest.laeuft`):
Wahllos gedrückt wird nur in Programmen, die ihn kennen – eine ältere Fassung wird nur gestartet und beobachtet.

## Neu in Version 6.53 – Dauertest (das Gerät probt allein)

**Einstellungen → System → Dauertest → zweimal tippen.** Vorher die **Boxen leise oder aus** – es wird wahllos gedrückt,
auch an Lautstärken.

- **Was er tut:** 6 Stunden lang wechselt er alle 5 Minuten das Programm (DJ-Pult → Barden Beats → Tekk-Maschine →
  Bard Hero → Mischpult → von vorn; nur was eingerichtet ist). Im DJ-Pult lädt und startet er Titel, in Barden Beats
  drückt er PLAY, im Mischpult spielt er Töne über einen virtuellen MIDI-Anschluss.
- **Wahllose Tasten:** Im Mischpult, im DJ-Pult und in Barden Beats drückt er dazu zufällig Tasten, dreht Regler und
  tippt aufs Bild – um Kombinationen zu finden, die einen Fehler auslösen. In Tekk-Maschine und Bard Hero läuft das
  Programm nur (dort drückt er noch nichts).
- **Beenden:** **BACK lange halten** (wie sonst fürs System-Menü). In Tekk-Maschine und Bard Hero: dort von Hand das
  Programm wechseln. Danach landet man im Mischpult.
- **Nichts geht kaputt:** Solange der Test läuft, sind Programmwechsel per Taste, Ausschalten, Updates, Aufnahmen,
  Löschen und Ton-/Netz-Einstellungen gesperrt; Einstellungen, Speicher, USB-Stick und „Tasten belegen“ betritt er
  nicht. Spuren, Szenen, Einstellungen, Tastenbelegung und die Favoriten von Barden Beats werden vorher gesichert und
  am Ende zurückgespielt – auch wenn das Gerät mittendrin ausgeht (dann beim nächsten Start).
- **Ergebnis:** Kurzfassung in derselben Zeile der Einstellungen („letzter: …“), der ganze Bericht als
  `dauertest-….txt` im Ordner „MUSIK gekauft/_Diagnose“ (wird mit hochgeladen, falls eingerichtet): Wechselzeiten,
  Abstürze und Hänger, Ton-Aussetzer, Last, Wärme, Speicher, Kernel-Meldungen, Ruckler der Bühne und jeder Fehler,
  den das Mischpult beim Drücken gemeldet hat.

## Neu in Version 6.52 – Ton-Aussetzer zählen, Wachhund

- **Ton-Aussetzer werden mitgeschrieben:** Die Wache zählt alle 10 s, wie oft der Ton-Server gemeldet hat, dass die
  Rechenzeit nicht gereicht hat (im Protokoll `aussetzer=…` und eine Zeile `AUSSETZER`). So steht nach jeder Probe fest,
  wann es geruckelt hat und was das Gerät in dem Moment tat. Gilt für Mischpult, Barden Beats, Tekk-Maschine und Bard Hero;
  im DJ-Pult spielt Mixxx ohne diesen Ton-Server, dort gibt es die Zählung nicht.
- **Wachhund:** Friert das ganze Gerät ein, startet es nach etwa 15 s von selbst neu (bisher half nur Strom ziehen).
  Das macht ein Zähler im Chip des Raspberry Pi – es kostet keine Rechenzeit. Gilt ab dem nächsten Aus- und Einschalten;
  das Wache-Protokoll zeigt in der Zeile `WACHHUND`, ob er scharf ist.

## Neu in Version 6.51 – Bühne und Mischpult ganz getrennt

- Die alte Betriebsart „Barden Beats im Hintergrund neben dem Mischpult“ ist entfernt (Dienst, Befehle, Verweise). Bühne und
  Mischpult spielen nie zusammen – also tauschen sie auch keine MIDI-Befehle mehr.
- Barden Beats hört MIDI nur noch mit, solange die Bühne läuft. Bisher las seine Brücke auch im Mischpult und im DJ-Pult
  jede MIDI-Clock der TR-8S mit – das kostete dort dauerhaft Rechenzeit. (Kommt mit dem Update von Barden Beats.)

## Neu in Version 6.50 – Schneller wechseln, alte Reste entfernt

Grundlage waren die Diagnose-Meldungen vom Gerät – dort stand, warum der Wechsel zwischen den Programmen so lange dauert.

- **Wechsel weg vom Mischpult:** Die Zynthian-Oberfläche blieb beim Beenden oft hängen; systemd wartete dann zweimal 20 s,
  bevor es weiterging (im Schnitt 37 s bis zum DJ-Pult). Jetzt: Stand wird gesichert, 8 s Zeit zum Beenden, dann wird
  beendet – spätestens nach rund 12 s ist das nächste Programm dran. Der gesicherte Stand geht dabei nicht verloren.
- **Zurück ins Mischpult:** Die Oberfläche startete manchmal, bevor der Ton-Server bereit war. Zynthian hielt das für einen
  Absturz, zeigte das Fehlerbild, **verwarf den letzten Stand** und wartete 10 s. Jetzt wartet der Start, bis der Ton-Server
  antwortet.
- **Analyse und Stems pausieren überall, wo gespielt wird** – bisher nur im DJ-Pult und in Barden Beats, jetzt auch in der
  Tekk-Maschine, in Bard Hero und im Mischpult, sobald dort Ton anliegt oder MIDI gespielt wird (bis 3 Minuten danach).
- **Schnellerer Start:** Der Code wird beim Update vorbereitet (übersetzt) statt beim ersten Start danach; die Dienste werden
  in einem Zug eingerichtet.
- **Alte Reste entfernt** – am Gerät bei jedem Update: der Dienst der früher eingebauten Bard-Hero-Fassung, Belegungen und
  Ton-Einstellungen von „DJ + Instrumente“ (gibt es seit 6.11 nicht mehr), halbe Sicherungen abgebrochener Updates, doppelte
  Startdateien. Im Code: der Zweit-Tipp-Weg zum DJ-Pult, der Weg in den Zynthian-Profi-Mischer und ins Zynthian-Hauptmenü,
  Reste der alten „CTRL halten“-Uhr, die Titel-Erkennung für den Hybrid-Modus, der Befehl `hybrid`.
- Die Wache schreibt jetzt auch mit, wenn Tekk-Maschine oder Bard Hero laufen.

## Neu in Version 6.49 – Klang-Pack der Tekk-Maschine

Zentrale → System & Updates → **Klang-Pack der Tekk-Maschine**: Repository und Schlüssel deines privaten GitHub-Repositorys mit
den gekauften Soundpacks eintragen. Die Tekk-Maschine holt daraus nur die benötigten Stücke und baut sie auf dem Gerät zu
einzelnen Klängen zusammen (für Dark Psy und Psycore). Der Fortschritt steht auf der Karte; abgebrochenes Holen wird fortgesetzt.

## Neu in Version 6.48 – Alle gespeicherten Meldungen auf einmal senden

- **Zentrale → System & Updates → Diagnose → „Alle gespeicherten Meldungen senden“:** schickt alles, was auf dem
  Gerät an Protokollen und Berichten liegt, in einem Rutsch ins Diagnose-Repository – auch alte Meldungen aus der Zeit
  **vor** der Einrichtung und solche, die schon einmal gesendet wurden (ZynSimple, DJ-Pult, Tekk-Maschine, Bard Hero,
  Barden Beats, Wache, Update-Protokolle).
- Gebündelt in wenige große Textdateien in einem eigenen Ordner `alles-<Datum>_<Zeit>` (mit `inhalt.txt`, das jede
  Datei nennt) – so lässt sich alles auf einmal durchsuchen. Von riesigen Protokollen zählt das Ende.
- Läuft im Hintergrund mit Fortschritt; neben dem Knopf steht, wie viel gespeichert ist. (Ab 6.64 wird danach aufgeräumt, siehe oben.)

## Neu in Version 6.44 – CTRL wechselt nie mehr das Programm

- **CTRL gehalten schließt nichts mehr.** Im DJ-Pult heißt CTRL halten nur noch: Regler = Effekte – so lange
  du willst. Ins Mischpult geht es über **BACK 3 s → Zum Mischpult** (oder ☰).
- **Im Mischpult** öffnet CTRL die Übersicht **⇄ Apps** (noch einmal CTRL = zu). Gestartet wird erst mit Tipp/SEL.
- **Höhen, Mitten, Tiefen auch mit DDJ an den Zynthian-Reglern:** im DJ-Pult mit **MIXER** durchschalten –
  Mischen → **Deck A** (Tiefen · Mitten · Höhen · Filter) → **Deck B** (dasselbe) → Handpan → Mischen.
  Regler drücken = zurück auf normal (Tiefen: Bass weg).

## Neu in Version 6.38 – Playlists: zusammenstellen am PC, abspielen am Zynthian

- **Zentrale → ♪ Musik:** Titel wählen → **＋ In Playlist** (neu oder vorhanden). Oben „Alle Titel ▾“ eine Playlist wählen:
  **▶ Abspielen**, **🔀 Zufällig abspielen**, **✎ Umbenennen**, **🗑 Löschen**; mit **↑ ↓** die Reihenfolge ändern,
  **− Aus Playlist** entfernt. (Statt der Kisten aus 6.35 – Playlists haben eine Reihenfolge und lassen sich abspielen.)
- **Abspielen** startet das DJ-Pult (läuft es schon, startet Mixxx kurz neu) und **Auto-DJ** spielt die Playlist der Reihe
  nach und blendet über. Auto-DJ aus: im DJ-Pult **ALT + PAD**.
- **Am Zynthian:** Mischpult **⋯ → ♫ Playlist abspielen**, DJ-Pult **☰ → ♫ Playlist abspielen** (beide mit „zufällig“).
- **Sortieren:** nach **Größe**, **selten gespielt**, **oft gespielt** (neben Interpret, Titel, Album, BPM, ★, zuletzt dazu);
  neue Spalte „Größe“. In der Zentrale unter 💾 Speicher führen zwei Knöpfe direkt zur Musik nach Größe bzw. selten gespielt.
- Die Tekk-Maschine steht in der Zentrale unter Übersicht → „Was läuft“ (ab 6.37).

## Neu in Version 6.37 – Versionsanzeige stimmt, Tekk-Maschine überall, Speicher flüssig

- **Die Versionsnummer stimmt wieder.** Seit 6.30 stand im Mischpult immer „6.29“, obwohl die neuen Versionen
  installiert waren – deshalb sah es so aus, als würde das Update zurückspringen. Die Nummer kommt jetzt aus einer Stelle.
- **♬ Tekk-Maschine** startet aus allen Programmen: Mischpult (⋯ und ⇄ Apps), DJ-Pult (☰ → ⇄ Programme),
  Barden Beats (System-Menü) und der Zentrale. Beim ersten Mal wird sie von GitHub geladen und eingerichtet (mit Anzeige).
  Auch als „Nach dem Einschalten“ wählbar.
- **DJ-Menü:** neue Seite ⇄ Programme (Mischpult, Barden Beats, Bard Hero, Tekk-Maschine).
- **Speicher → Durchsehen / Musik übernehmen:** Mit Regler oder ▲▼ wandert nur noch der Rahmen, die Liste rollt
  zeilenweise mit (kein Neuaufbau der ganzen Seite). ▶ öffnet einen Ordner, ◀ geht zurück – der Cursor steht dann
  wieder auf dem Ordner, aus dem man kam. SEL oder Regler drücken = an-/abwählen. Die Größe der Auswahl wird im
  Hintergrund gezählt, die Bedienung hängt dabei nicht mehr.
- **Handy-Seite → Extras:** „🖥 Zentrale öffnen“ und „⇩ Für Windows (Starter)“.

## Neu in Version 6.36 – Zentrale überall auffindbar

- Die Adresse der Zynthian-Zentrale steht jetzt auch im DJ-Menü oben („Am PC: …:8091“) und am Zynthian unter ⋯ → ? Hilfe.
- In der Zentrale führt im Mischpult-Modus ein Link direkt zur Mischer-Seite (Kanäle, Effekte).

## Neu in Version 6.35 – Kisten in der Zentrale

- **Zentrale → Musik → ＋ In Kiste:** Titel für ein Set sammeln (z. B. „Feuerinsel Donnerstag“). In Mixxx stehen sie links
  unter „Plattenkisten“ – auch als Quelle für Auto-DJ. Oben „Alle Titel ▾“ zeigt nur eine Kiste; dort gibt es „− Aus Kiste“
  und „Kiste löschen“ (die Titel bleiben). Läuft gerade das DJ-Pult, wird die Änderung beim nächsten Start übernommen.

## Neu in Version 6.34 – Fehler behoben (mit echtem Mixxx geprüft)

- **Übersteuerungs-Schutz im DJ-Pult** hat nie ausgelöst: er hörte auf einen Mixxx-Regler, den es nicht gibt. Jetzt richtig.
- **Nach einem Mixxx-Absturz** wartet das DJ-Pult, bis die Soundkarte wieder frei ist, bevor Mixxx neu startet –
  sonst konnte das neue Mixxx kein Ausgabegerät öffnen und alles blieb stumm.
- Alle Regler, die die Zynthian-Tasten in Mixxx ansprechen, und die neue Pult-Ansicht wurden mit einem echten Mixxx 2.4 geprüft.

## Neu in Version 6.33 – Aufgeräumt: Tastenbild, keine versehentlichen Untermenüs

- **⋯ → ? Hilfe → antippen** zeigt jetzt ein **Tastenbild**: alle Tasten so angeordnet wie am Gerät, mit dem, was sie im
  Mischpult tun (auch mit ALT und beim Halten). Im DJ-Pult gibt es dasselbe unter ☰ → ? So geht's.
- **CTRL kurz** öffnet im Mischpult keine Effekt-Ansicht mehr (wer 1,5 s halten wollte und zu früh losließ, landete dort).
  Beim Halten steht „weiter halten → DJ-Pult …“. Alle Effekte auf einen Blick: **MIXER**.
- Im ⋯-Menü ist „Einstellungen“ kein zweiter Update-Knopf mehr. Updates: ⋯ → Aktualisieren, ⇄ Apps oder Einstellungen.
- Überall gleich: **BACK** zurück (3 s: System-Menü) · **STOP** Panik · **CTRL 1,5 s** Mischpult ⇄ DJ-Pult · **MENU** Menü.

## Neu in Version 6.32 – Zynthian-Zentrale (Programm für den Computer)

Am PC (gleiches WLAN) im Browser **http://zynthian.local:8091** öffnen – die Adresse steht auch am Zynthian unter ⋯ → ? Hilfe.
In Chrome/Edge oben in der Adressleiste **„App installieren“** → die Zentrale wird ein eigenes Programm mit Symbol.
(Unter System gibt es außerdem Starter-Dateien für Windows, Mac und Linux.) Läuft immer – im Mischpult, im DJ-Pult und in Barden Beats.

- **Übersicht:** was gerade läuft, umschalten (Mischpult · DJ-Pult · Barden Beats), DJ-Fernbedienung (▶/❚❚ Deck A/B, Panik,
  „Alles auf normal“), Decks mit Fortschritt, Speicher, Stems-/Analyse-Warteschlange, Temperatur, Strom.
- **Musik:** alle Titel auf dem Zynthian – suchen, nach Ordner filtern, sortieren, **anhören**, **Sterne** per Klick,
  **Tags ändern** (Doppelklick; bei mehreren Titeln nur die ausgefüllten Felder, z. B. allen dasselbe Genre),
  **Stems erzeugen**, **neu analysieren** (BPM/Tonart), **in Ordner verschieben**, **herunterladen**, **löschen**,
  im DJ-Pult direkt **→ Deck A/B**. Shift-Klick wählt einen Bereich. NEU = noch nicht in Mixxx eingelesen, STEMS = Stem-Datei da.
- **Hochladen:** Dateien oder ganze Ordner ins Fenster ziehen – der Ordner-Aufbau bleibt. Doppelte werden übersprungen.
  Läuft das DJ-Pult, holt „In Mixxx übernehmen“ die neuen Titel sofort rein.
- **Aufnahmen:** Mitschnitte und DJ-Sets anhören, herunterladen, löschen. **Speicher:** Platz schaffen.
- **System:** Updates prüfen und installieren (ZynSimple, Barden Beats), Neustart, Ausschalten, Diagnose-Protokolle herunterladen.
- Tags, die geändert werden, während das DJ-Pult läuft, übernimmt Mixxx beim nächsten Start (Mixxx überschreibt sonst die Bibliothek).
- Geschützt mit derselben PIN wie die Handy-Seite, falls eine gesetzt ist.

## Neu in Version 6.31 – DJ-Pult: CTRL = Effekte, Pult-Ansicht, Höhen/Mitten/Tiefen

**Am Zynthian (auch ohne DDJ gut bedienbar):**

| Ebene (MIXER schaltet weiter, ALT + MIXER zurück) | R1 | R2 | R3 | R4 | F1–F4 |
| --- | --- | --- | --- | --- | --- |
| MISCHEN (gold) | Titel wählen · ⏎ laden | ohne DDJ: Überblenden A⇄B · ⏎ Mitte (mit DDJ: Gesamtlautstärke) | Filter A · ⏎ aus | Filter B · ⏎ aus | Pad-Effekte halten (ALT: 4 weitere) |
| DECK A, DECK B (gelb, nur ohne DDJ) | Tiefen · ⏎ Bass weg/zurück | Mitten · ⏎ normal | Höhen · ⏎ normal | Lautstärke · ⏎ 100 % | Spuren dieses Decks |
| HANDPAN (rot) | Handpan laut | Handpan-Effekt · ⏎ an/aus | Gesamtlautstärke | Effekt wählen (mit Kopfhörer: Kopfhörer) | Handpan · Effekt · nächster · Durchsage |
| **CTRL halten** = EFFEKTE (grün) | Effekt 1 Stärke (links = aus) · ⏎ an/aus | Effekt 1 wählen (Echo, Hall, Flanger …) · ⏎ wirkt auf A+B/A/B | Effekt 2 Stärke | Effekt 2 wählen | Loop 4 · 8 · 16 · aus |

- **ALT halten** gibt jedem Regler eine zweite Aufgabe (z. B. Tempo, Vorverstärkung, Takt anschieben, Effekt-Charakter) –
  die Leiste unten zeigt sie in Gold an („ALT: Tempo A“).
- **Regler gedrückt halten und drehen** = anderen Inhalt für diesen Regler wählen (aus allen Funktionen); wird gespeichert.
  Ganz vorne in der Liste steht „Standard“.
- **CTRL kurz** = Vorhören (nur mit Kopfhörer am DDJ). **CTRL 1,5 s halten, ohne zu drehen** = zurück ins Mischpult.
- **Effekte** haben jetzt Namen, und schnelles Durchdrehen lädt nur noch EINEN Effekt (vorher dutzende – das konnte Mixxx abstürzen lassen).
- **Kein Ton?** Unten erscheint dann eine rote Zeile mit dem Grund (z. B. „Deck A: alle Spuren stumm“, „Filter ganz zu“).
  **STOP** stellt Effekte, Filter, Loops und Spuren zurück, **☰ → ⚠ Kein Ton?** stellt alles auf normal.
- **Pult-Ansicht wie am CDJ:** große Decks (Restzeit, BPM, Tonart, SYNC), dazwischen ein Mischpult mit Höhen/Mitten/Tiefen,
  Filter, Lautstärke, Pegel und Crossfader. **ZS3** oder der Knopf **≡ Liste / ▦ Pult** wechselt zur Titelliste. Wer im Pult
  am Titel-Regler dreht, sieht kurz die Liste – nach dem Laden geht es von selbst zurück ins Pult.
- **☰ → ? So geht's** zeigt alle Tasten so, wie sie am Gerät sitzen, und die Regler je Ebene.

## Neu in Version 6.29 – Update-Knopf

- **⇄ Apps → „⬇ ZynSimple aktualisieren“** (und ganz vorne unter ⋯): ein Tipp sucht das neueste Update und
  installiert es mit Fortschrittsanzeige – kein Terminal mehr nötig. Braucht WLAN mit Internet.
  Ohne Internet: Update-Datei (zynsimple….zip) auf einen USB-Stick legen, dann denselben Knopf drücken.

## Neu in Version 6.28 – ⇄ Apps

- Das **Mischpult** ist der Startbildschirm des Zynthian (Instrumente, Effekte, Looper). Unten rechts gibt es jetzt
  den goldenen Knopf **„⇄ Apps“**: ein Tipp zeigt alle Programme groß – **🎧 DJ-Pult · ♫ Barden Beats · 🎸 Bard Hero**
  – noch ein Tipp startet. (Ersetzt den Knopf „♪ DJ“.)

## Neu in Version 6.27 – Wechseln am Handy

- Handy-Seite: der alte Reiter „♫ Bühne“ heißt jetzt **„⇄ Wechseln“** und hat drei Knöpfe:
  **◼ Mischpult · 🎧 DJ-Pult · ♫ Barden Beats** (vorher noch „Imres / Zusammen / Nur Zynthian“).
- Im DJ-Pult heißt der Handy-Knopf jetzt **„◼ Zum Mischpult“**.

## Neu in Version 6.26 – Auftrittssicher

**DJ-Pult**
- **Nach einem Absturz geht es weiter:** Das DJ-Pult merkt sich jede Sekunde, welcher Titel in welchem Deck an
  welcher Stelle läuft. Stürzt Mixxx ab, lädt es die Titel wieder, springt an die Stelle und spielt weiter.
- **Übersteuerungs-Schutz:** Übersteuert der Ausgang, nimmt das DJ-Pult die Gesamtlautstärke selbst etwas zurück
  (Einstellungen → DJ-Pult, an).

**Mischpult**
- **Keytar-Kanal zieht mit:** Spielt die Keytar plötzlich auf einem anderen MIDI-Kanal, merkt das der Zynthian nach
  drei Tönen und stellt Einstellung und Klang um. Kein Umstellen an der Keytar mehr nötig.
- **Handpan (MIDI) – z. B. Neotone:** Einstellungen → Geräte → „Handpan anlernen“: einen Ton spielen, dann einen
  Klang wählen, der mitspielt. „Handpan-Töne weitergeben an“ schickt dieselben Töne zusätzlich an einen
  MIDI-Ausgang – z. B. den Streichfett. Zynthian-Synth und Streichfett spielen dann gleichzeitig.
- **Auftritt automatisch aufnehmen:** Einstellungen → Spielen. Nimmt ab dem Einschalten den ganzen Mix auf; REC
  5 s halten beendet. Steckt ein USB-Stick, landet eine Kopie dort im Ordner „Auftritte“ (gilt auch für REC von Hand).

**Gerät**
- **Volle Leistung:** CPU taktet nicht mehr herunter (weniger Knackser bei Effekten), **WLAN-Stromsparen aus**
  (der Zynthian verliert das WLAN seltener).
- **Diagnose einrichten in 2 Minuten:** am Handy → ⚙ Extras → 🩺 – der Link zu GitHub füllt fast alles aus.

## Neu in Version 6.25 – Aufgeräumt

- Reste vom alten „DJ + Instrumente“-Versuch entfernt.
- Zwei Schalter weniger in „Erweitert“: „Einfache Ansicht statt Zynthian-Start“ und „Tasten-Farben ohne Blau“ sind
  jetzt immer an (die klassische Oberfläche braucht es nicht, Blau nie).

## Neu in Version 6.24 – Vorhören erklärt sich selbst

- Der Zynthian hat nur **einen** Ausgang – zum Vorhören braucht es den **Kopfhörer am DDJ** (Buchse PHONES).
  Ohne DDJ-Soundkarte sagt CTRL (Vorhören) das jetzt direkt, statt scheinbar nichts zu tun.

## Neu in Version 6.23 – PAD FX am DDJ-400

Die Pad-Modi **PAD FX 1** und **PAD FX 2** (SHIFT + HOT CUE / SHIFT + SAMPLER … je nach DDJ) sind jetzt belegt –
auf beiden Decks gleich. Pad **halten** = Effekt an, **loslassen** = aus:

| Pad | PAD FX 1 | PAD FX 2 |
|---|---|---|
| 1 | Echo | Bitcrusher |
| 2 | Flanger | Tremolo |
| 3 | Hall | Autopan |
| 4 | Phaser | Verzerrung |
| 5 | Roll ¼ Schlag („Quick Repeat“) | Hochpass |
| 6 | Roll ⅛ | Tiefpass |
| 7 | Roll 1/16 | Rückwärts |
| 8 | Bremse | Spinback |

Die Effekte auf Pad 1–4 kommen nach dem **zweiten** Start des DJ-Pults (Mixxx muss seine Effektliste einmal
angelegt haben); Roll, Filter, Bremse, Rückwärts und Spinback gehen sofort.

## Neu in Version 6.22 – Lautstärke und BEAT FX im DJ-Pult

- **DJ-Lautstärke am Zynthian-Ausgang:** im DJ-Pult mit **Regler 2** (Ebene MISCHEN) und als Startwert unter
  Einstellungen → DJ-Pult → „DJ-Lautstärke“. Der **MASTER-Regler am DDJ** ist reine Hardware und regelt nur die
  MASTER-Buchsen hinten am DDJ – hängen die Boxen dort, geht er wie gewohnt.
- **BEAT FX am DDJ geht:** ON/OFF schaltet Effekt 1 (vorher war kein Effekt „gewählt“, darum passierte nichts),
  LEVEL/DEPTH regelt die Stärke, CH SELECT bestimmt Deck 1, 2 oder Master, BEAT ◀ ▶ wechselt den Platz,
  FX SELECT den Effekt. ZynSimple überschreibt die CH-SELECT-Einstellung nicht mehr.

## Neu in Version 6.21 – DJ-Pult startet nie mehr mitten im Set neu

- **Kein automatischer Neustart mehr, sobald in der Sitzung Musik lief.** Wird der DDJ dann neu erkannt,
  kommt nur ein Hinweis (☰ → „USB neu einlesen“). Automatisch neu geladen wird nur, solange noch nichts lief.
- **Mixxx nutzt nur noch seine eigenen, erprobten Effekte** – die vielen LV2-Effekte des Zynthian bleiben
  im DJ-Pult aus (einige davon können Mixxx zum Absturz bringen).
- **Wird der Speicher knapp, trifft es zuerst andere Programme, nicht Mixxx.**
- `zynsimple-dj pruefen` zeigt den letzten Mixxx-Absturz (Uhrzeit und Fehlermeldung) mit an.

## Neu in Version 6.20 – Bard Hero ist jetzt eine eigene App

- Bard Hero wohnt jetzt in einem eigenen Repo: **github.com/gansklebrig/Bard-Hero** – mit eigener Anleitung
  und **eigenen Updates im Spiel** (Einstellungen → Updates: suchen, installieren, abgebrochene Installation
  fortsetzen, alte Dateien aufräumen).
- Dieses ZynSimple-Update holt die eigene App beim Installieren automatisch (wenn Internet da ist) und räumt die
  alte, eingebaute Fassung weg. Spielstände, Einstellungen und vorbereitete Lieder bleiben erhalten.
- Ohne installierte App lädt ⋯ → „🎸 Bard Hero“ sie beim ersten Antippen von GitHub.

## Neu in Version 6.19 – DDJ nach dem Einstecken wieder da

- **DDJ erst nach dem Start (oder neu) eingesteckt?** Mixxx erkennt Controller nur beim Starten. Jetzt merkt
  das DJ-Pult das selbst und lädt Mixxx kurz neu („🎛 DDJ erkannt – DJ-Pult lädt neu …“). Läuft gerade Musik,
  kommt nur ein Hinweis – dann ☰ → „USB neu einlesen“.
- „USB neu einlesen“ und „Zum Mischpult“ beenden Mixxx jetzt zuverlässig (vorher klappte das ohne
  Fenstermanager manchmal nicht).
- Die DDJ-Belegung wird beim Start als Erstes eingetragen – geht später etwas schief, steuert der DDJ trotzdem.
- `zynsimple-dj pruefen` (Terminal) zeigt jetzt auch, welche Controller Mixxx eingetragen hat.

## Neu in Version 6.18 – Bard Hero: MIDI prüfen, MIDI-Kanal, Lautstärke-Drehregler

- **MIDI prüfen** (Einstellungen → MIDI prüfen …): zeigt, welche MIDI-Eingänge gefunden wurden (JACK, USB,
  DIN-Buchse) und jede ankommende Taste mit Gerät, **Kanal** und Note. „Dein Controller sendet auf Kanal X“ –
  mit ✓ (SEL/Enter) wird genau dieser Kanal fest eingestellt. Kommt gar nichts an, liegt es nicht am Kanal,
  sondern an Kabel/Buchse.
- **MIDI-Kanal (Eingang):** „alle“ (Standard) oder nur Kanal 1–16 – andere Kanäle werden dann ignoriert.
- **DIN-Buchse:** Bard Hero liest sie jetzt robuster (auch neben JACK) und stellt die Baudrate selbst richtig,
  wenn nur Datensalat ankommt.
- **Lautstärke:** Drehregler 1 am Zynthian ist überall die Gesamtlautstärke (mit Anzeige), auch mitten im Lied.
  Welcher Regler: Einstellungen → Lautstärke-Drehregler. Am Computer: + / −.

## Neu in Version 6.17 – Bard Hero mit jedem Gitarren-Controller

- **Controller einrichten:** Nach „drück eine Taste auf deinem Instrument“ zeigt Bard Hero den erkannten Controller
  als kleine Zeichnung. Mit ✓ auf „Controller“ wählst du die Bauform und drückst die Tasten einmal der Reihe nach:
  - *Keytar / Keyboard* – C D E F G (Standard, nichts anzulernen)
  - *5 Tasten in einer Reihe* – klassische Guitar-Hero- und Rock-Band-Gitarren
  - *6 Tasten: 3 oben, 3 unten* – wie Guitar Hero Live
  - *6 Tasten in einer Reihe*
- **3 oben + 3 unten:** Die Notenbahn hat dann 3 Bahnen; jede Note ist ein Plektrum – hell = untere Taste,
  dunkel mit Glutrand = obere Taste. Auf *Leicht* nur die untere Reihe.
- **Gitarren mit Anschlag-Leiste** (USB-Gitarren als Gamepad): Beim Einrichten einmal anschlagen – dann gilt wie im
  Original: Bund greifen und anschlagen. Ohne Anschlag-Leiste zählt jeder Tastendruck sofort.
- USB-Gitarren werden am Namen erkannt („Guitar Hero Live“ → 3 + 3) und die Bauform schon vorgeschlagen.
- Einrichten geht auch unter Einstellungen → „Controller einrichten“. Jedes Gerät merkt sich seine Belegung.

## Neu in Version 6.16 – Bard Hero: Rhythmusspiel mit der Keytar

Die dritte App neben Mischpult und DJ-Pult: **Bard Hero**, ein Guitar-Hero-artiges Spiel. Du spielst die Melodie
eines Liedes, die Band spielt den Rest. Greifst du daneben, verstummt die Melodie, bis du wieder triffst.

- **Starten:** ⋯ → „🎸 Bard Hero“, oder Einstellungen → System → Bard Hero, oder BACK 3 s → System-Menü.
  Beim allerersten Start werden einmalig die Spiel-Bausteine installiert (braucht Internet, einige Minuten) und die
  Lieder vorbereitet (ein paar Minuten, nur einmal; man kann schon spielen, sobald das erste Lied fertig ist).
- **13 eigene Lieder** in ganz verschiedenen Stimmungen: Lagerfeuer am Isarufer (gemütlich), Zur Krummen Gans
  (Tavernen-Polka), Funkenflug (Funk/Disco), Glut des Drachen (epischer Power Metal), Neonnebel (Synthwave),
  Die Hexe vom Moor (Folk-Jig im 6/8-Takt), Galopp der Goblins (Ska-Punk), Mondwalzer (Walzer),
  Sturm über Thalgard (Speed Metal), Handpan-Traum (Ambient Techno in D-Kurd), Ritt des Kraken (Surf-Rock),
  Laut und Ehrlich (Pop-Punk) und Die Feuerinsel (Tribal-Finale). Jedes Lied hat einen eigenen bewegten Hintergrund.
- **Spielarten:** *Hero* – die Tasten deines Controllers (Keytar C D E F G, jede Oktave), *Barde* – die echten Töne auf einer Klaviatur.
  Stufen Leicht, Mittel, Schwer, Meister.
- **Zu zweit:** *Duell* (beide die Melodie, wer hat mehr Punkte?) und *Duett* (Spieler 1 Melodie, Spieler 2 Bass).
  Jeder drückt am Anfang eine Taste auf seinem Gerät: Keytar, BeatStep, ein anderes MIDI-Gerät, die Zynthian-Tasten
  (F1–F4 + PLAY), eine Tastatur (1–5) oder ein Gamepad. Andere Tasten: Einstellungen → Tasten anlernen.
- **Inspiration:** goldene Notenfolgen fehlerfrei spielen füllt die Leiste; voll zündet sie selbst (oder per C+G
  gleichzeitig, Pedal oder Modulationsrad) – doppelte Punkte und Feuer.
- **Ton & Mikrofon:** Mikro an Zynthian-Eingang 1 oder 2 – Pegel, Hall und „Musik leiser beim Sprechen“ für
  Kommentatoren. Alle Pegel mit Anzeige, im Spiel jederzeit über die Pause erreichbar.
- **Beamer:** HDMI-Beamer anstecken – das Bild kommt automatisch auf Display und Beamer
  (Einstellungen → Bild: automatisch · Zynthian-Display · Beamer · beide).
- **Grafik:** Ruhig · Mittel · Prächtig – wenn das Bild ruckelt, eine Stufe runter. Verzögerung (z. B. am Beamer)
  misst „Verzögerung messen …“ selbst.
- **Menüs mit der Keytar:** C ▲ · D ▼ · E ◀ · F ▶ · G ✓ · A zurück. Am Zynthian: Pfeile, SEL, BACK, Drehregler.
  Zurück zum Mischpult: Titel → „Zum Mischpult“ oder BACK 3 s halten.
- Kein Blau – auch nicht im Spiel.

## Neu in Version 6.16 – Jede Musik vom Stick

- **Musik übernehmen findet jetzt jede Musikdatei auf dem USB-Stick** (mp3, flac, wav, m4a, aiff, ogg …),
  egal in welchem Ordner – kein Ordner „MUSIK gekauft“ mehr nötig. Gilt für „⇩ Musik auf den Zynthian“
  im DJ-Menü und am Handy. Die Ordner vom Stick bleiben auf dem Zynthian erhalten, nur Neues wird kopiert.
- Im Mischpult (⋯ → ⇩ Musik übernehmen) kannst du wie bisher einzelne Alben/Titel oder **„Alle“** wählen.

## Neu in Version 6.15 – BROWSE-Knopf bleibt bei der Titelliste

- **Der BROWSE-Knopf am DDJ scrollt wieder zuverlässig.** Ohne Fenstermanager ging die Eingabe an das Fenster
  unter dem Finger – nach einem Tipp auf ☰ oder die Leiste bekam Mixxx nichts mehr. Jetzt holt das DJ-Pult
  den Fokus jede Sekunde zu Mixxx zurück.

## Neu in Version 6.14 – Kopfhörer am DDJ, lesbarere Titelliste

- **Vorhören mit Kopfhörer am DDJ-400 / DDJ-FLX4:** Kopfhörer vorne in die PHONES-Buchse des DDJ stecken,
  CUE am Deck drücken. Der Mix kommt weiter aus dem Zynthian – und zusätzlich aus den MASTER-Buchsen des DDJ.
  Geht die DDJ-Soundkarte nicht auf, spielt das DJ-Pult wie bisher nur über den Zynthian.
- **Titelliste leichter lesbar:** deutlich wechselnde Zeilenfarben, mehr Abstand, keine Gitterlinien, fette
  Spaltenköpfe – die Schrift bleibt gleich groß.
- **„⤢ groß“ / „⤡ klein“ sitzt jetzt links** neben der Suche – vorher lag bei großer Liste der ☰-Menü-Knopf darüber.

## Neu in Version 6.13 – ♪-Knopf kommt jetzt von ZynSimple

- Der Knopf oben rechts im Mischpult (halten oder doppelt tippen) gehört jetzt zu ZynSimple und startet
  **das DJ-Pult** – auch ohne Barden-Beats-Update. Der alte ♫-Knopf von Barden Beats wird abgeschaltet.

## Neu in Version 6.12 – Aufgeräumt, Stabil/Test, Rückgängig, ♪ = DJ-Pult

- **Mischpult und DJ-Pult sind getrennt – und aufgeräumt.** Der alte Versuch „DJ im Mischpult“ ist komplett raus
  (rund 1.800 Zeilen weniger). Ins DJ-Pult: **CTRL 1,5 s halten** – dort wieder 1,5 s = zurück.
- **Neues Instrument eingesteckt?** Steckt man ein USB-Instrument an, fragt das Mischpult: „＋ Spur anlegen?“
  SEL = ja, BACK = nein (BeatStep Pro: gleich passende Spuren). Abschaltbar: Einstellungen → Geräte.
- **Szene aus Versehen überschrieben?** Nach dem Speichern 10 Sekunden lang **„↶ Rückgängig“**.
- **Tasten überall gleich:** BACK = zurück (3 s = System), STOP = Panik, CTRL halten = Mischpult ⇄ DJ-Pult,
  MENU = Menü. Alle Tasten: **?** oben in der LIVE-Spalte → antippen.
- **♪ oben rechts im Mischpult** (halten oder doppelt tippen) führt jetzt **zum DJ-Pult**.
- **Barden Beats** gibt es nur noch über **Einstellungen → System → Barden Beats**. In Barden Beats selbst
  stehen im System-Menü nur noch: Zum Mischpult · Zum DJ-Pult · ZynSimple aktualisieren · Barden Beats aktualisieren.
- **Einstellungen neu sortiert:** Spielen · Geräte · DJ-Pult · Anzeige · System · Erweitert. Selten Gebrauchtes
  steckt in „Erweitert“.
- **Update-Kanal:** Einstellungen → System. **Stabil** bekommt nur Versionen, die vorher automatisch getestet
  wurden. **Test** bekommt alles sofort.
- **Vorherige Version:** Einstellungen → System → „Zurück zu …“ (doppelt tippen), falls ein Update Ärger macht.
- **Flüssiger:** Mute, Solo und Effekt an/aus zeichnen nur noch den einen Kanal neu.
- **DJ-Pult startet schneller:** Die Musik wird nur noch neu eingelesen, wenn wirklich etwas dazugekommen ist.
  Die Mixxx-Version wird gemerkt statt jedes Mal abgefragt.
- **Automatischer Test:** Vor jedem Update drückt ein Test tausende Male zufällig auf Tasten und Knöpfe.
  Erst wenn nichts abstürzt und keine Sackgasse entsteht, geht die Version an „Stabil“.

## Neu in Version 6.10 – Nachfrage im DJ-Pult

- Läuft gerade Musik, fragt das DJ-Pult nach, bevor **MENU 1,5 s halten** (Barden Beats) oder
  **CTRL 1,5 s halten** (Mischpult) wechselt: In der Hinweisleiste steht „⚠ Musik läuft! …“.
  Noch einmal 1,5 s halten (innerhalb von 8 Sekunden) = wirklich wechseln. Sonst einfach weiterspielen.
- Ist keine Musik an, wechselt es wie bisher sofort.

## Neu in Version 6.9 – Bugtest

Automatischer Test: 40 000 zufällige Eingaben (alle Tasten kurz/lang, alle Drehregler, Drücken, Antippen überall)
in allen Ansichten. Behoben:

- **STOP = Panik wirkt jetzt überall** (vorher nur im Mischer – in Menüs ging die Taste an den Zynthian).
- **♪ DJ-Knopf braucht zwei Tipps** („Sicher?“) – ein versehentlicher Tipp hätte alle Instrumente verstummen lassen.
  CTRL 1,5 s halten wechselt weiterhin direkt.
- Einstellungen öffneten in seltenen Fällen nicht (Seite unbekannt) – behoben.
- Bildschirmschoner stürzte ab, wenn das Tempo nicht lesbar war – behoben.
- Aus jeder Ansicht führt BACK in höchstens ein paar Schritten zurück ins Mischpult (geprüft).

## Neu in Version 6.8

- Behoben: Das automatische Entfernen des Kanals „DJ-Pult“ hing („Removing the mixer channel …“).
  Es passiert nicht mehr von selbst – den Kanal bei Bedarf über seinen Namen → Löschen entfernen.

## Neu in Version 6.7 – aufgeräumt: Mischpult für Instrumente, DJ-Pult für den DJ

- Der DJ-Teil im Mischpult (Kanal „DJ-Pult“, Decks & Titel, Mixxx im Hintergrund) ist wieder **raus** –
  ohne eigene Anzeige für den DDJ war er nicht bedienbar. Der leere Kanal „DJ-Pult“ verschwindet von selbst.
- **DJ = das DJ-Pult**: großer goldener **♪ DJ**-Knopf unten, **CTRL 1,5 s halten** oder ⋯ → ♪ DJ-Pult.
  Zurück ins Mischpult: im DJ-Pult **CTRL 1,5 s halten**.
- MIXER oder CTRL kurz: Mischer ⇄ alle Effekte.

## Neu in Version 6.6 – CTRL halten = DJ-Pult

- **CTRL 1,5 Sekunden halten** (im Mischpult) öffnet das **DJ-Pult**: Mixxx im Vollbild mit dem DDJ.
- **Im DJ-Pult CTRL 1,5 Sekunden halten** = zurück ins Mischpult.
- CTRL kurz bleibt: im Mischpult Mischer ⇄ Effekte, im DJ-Pult Vorhören A → B → aus.

## Neu in Version 6.5

- Die DJ-Ansicht öffnet jetzt **immer** (♫ DJ-Knopf, Kanal „DJ-Pult“, MIXER-Taste). Läuft Mixxx noch nicht,
  steht oben groß, warum („Mixxx startet …“ oder die Fehlermeldung) – statt zurück in den Mischer zu springen.

## Neu in Version 6.4 – kein Profi-Mischer, Mixxx bleibt unsichtbar

- **Der klassische Zynthian-Mischer („Profi-Mischer“) ist weg** – es gibt nur noch das Mischpult.
  Auch Zynthian-Aufrufe seines Mischers landen im Mischpult. (Admin/WLAN: Einstellungen → System.)
- **CTRL** = Mischer ⇄ alle Effekte. **MIXER** = Mischer ⇄ DJ.
- **Mixxx bleibt immer unsichtbar** – schiebt es sich ins Bild, holt ZynSimple sofort wieder den Mischer nach vorne.
  („Mixxx groß“ gibt es nicht mehr.)
- **Laden wird geprüft:** Kommt der Titel nicht im Deck an, steht da, warum („Mixxx antwortet nicht“ oder
  „Suche ohne Treffer“) statt nur „wird geladen“.

## Neu in Version 6.3 – leichter zu verstehen

- **Großer goldener „♫ DJ“-Knopf** unten im Mischpult (statt „Effekte“ – die liegen jetzt unter ⋯ → „Alle Effekte“).
  Solange Mixxx noch startet, steht dort „DJ ⏳“.
- **Willkommens-Seite** beim ersten Öffnen: erklärt MIXER, CTRL und MENU.
- **Mixxx-Rückfragen** (z. B. „Es ist kein Eingabegerät für diesen Aux ausgewählt“) kommen nicht mehr bzw. werden
  automatisch geschlossen – sie ließen sich am Zynthian nicht wegtippen.
- **Wechsel zu Barden Beats** zeigt groß „Barden Beats startet …“, statt scheinbar nichts zu tun.
- Startbild sagt „Mischpult startet … einen Moment“.
- Behoben: Bildschirmschoner, Update-Anzeige, Stimmgerät/Looper und Stick-Ansicht aktualisierten sich seit 5.x nicht mehr.

## Neu in Version 6.2

- Selbsttest der DJ-Verbindung: Antwortet Mixxx 30 s nach dem Start nicht, steht das am Bildschirm, und
  „MUSIK gekauft/_Diagnose/dj-verbindung.txt“ zeigt, woran es liegt.
- Alte Controller-Zuordnungen früherer Versionen werden aufgeräumt; Mixxx schreibt nicht mehr zehnmal pro Sekunde
  Warnungen ins Protokoll.

## Neu in Version 6.1

- DJ startet im Mischpult jetzt zuverlässig von selbst – auch wenn vorher Barden Beats oder das alte DJ-Pult lief.

## Neu in Version 6.0 – eine Oberfläche: das Mischpult (Instrumente & DJ)

Es gibt keine getrennten Modi mehr („Einfacher Mischer“, „DJ-Pult“, „DJ + Instrumente“). Alles ist **ein Mischpult**,
in dem Instrumente und DJ gleichzeitig laufen. Gewechselt wird nur die **Ansicht** – nichts lädt neu, nichts stoppt:

| Taste | wechselt |
|---|---|
| **MIXER** | Mischer ⇄ **DJ** (Decks A/B, Tempo, Tonart, Titelliste) |
| **CTRL** | einfach ⇄ ausführlich: Mischer ⇄ **Profi-Mischer** · DJ ⇄ **Mixxx groß** (Wellenform) |
| **MENU** | ⋯ – Barden Beats, Einstellungen, Hilfe |

- **Mixxx startet von selbst** unsichtbar im Hintergrund und spielt im Kanal „DJ-Pult“. Der Kanal zeigt
  „♫ DJ · MIXER“ – oder „DJ startet …“, solange Mixxx noch hochfährt.
- Der DJ-Controller (DDJ-200/400/FLX4) spielt und mischt die Decks; BROWSE wählt, LOAD lädt.
- **Nur Barden Beats bleibt eigenständig** – über ⋯ (unten rechts) erreichbar, zurück über dessen System-Menü
  „Zum Mischpult“.
- BACK im Mischpult fällt nicht mehr ins Zynthian-Menü, sondern zeigt kurz, welche Taste wohin wechselt.
- Abschalten (spart Rechenleistung): Einstellungen → Bühne → „DJ im Mischpult“.
- Beim Einschalten startet das zuletzt offene Programm (oder ein festes: Einstellungen → Spielen → ⏻).

## Neu in Version 5.12 – DDJ-400 (und FLX4) statt nur DDJ-200

- **Der DDJ-400 wird jetzt erkannt und belegt** – bisher war alles nur auf den DDJ-200 eingestellt, deshalb kam kein
  einziger Tastendruck an. ZynSimple nimmt jetzt automatisch die passende Mixxx-Belegung für das angeschlossene Modell
  (DDJ-200, DDJ-400, DDJ-FLX4 …) – im reinen DJ-Pult und bei „DJ + Instrumente“.
- **Titel wählen und laden mit dem DDJ-400:** **BROWSE**-Drehknopf = Titel in „♫ Decks & Titel“ wählen,
  **LOAD** links/rechts = in Deck A/B laden. (DDJ-200: SHIFT + Jog / SHIFT + Kopfhörer.)

## Neu in Version 5.11 – kein Bild-im-Bild mehr, Tasten öffnen keine Zynthian-Ansichten

- **Mixxx erscheint nicht mehr als kleines Fenster über dem Mischer.** Bei „DJ + Instrumente“ läuft Mixxx
  unsichtbar. Beim Titel-Laden bekommt es kurz die Tastatur, bleibt aber außerhalb des Bildes.
  „Mixxx zeigen“ holt es über den **ganzen** Bildschirm, MENU wieder weg.
- **METRONOM, REC, PLAY und F1–F4 öffnen außerhalb des Mischers keine Zynthian-Ansichten mehr**
  (vorher sprang z. B. METRONOM im ⋯-Menü in die Tempo-Seite des Zynthian). Dort steht jetzt nur ein kurzer Hinweis.

## Neu in Version 5.10 – „Keine Verbindung zu Mixxx“ behoben, Liste flackert nicht mehr

- **Laden ging nicht: Keine Verbindung zu Mixxx** – behoben. ZynSimple spricht mit Mixxx jetzt über eigene
  MIDI-Anschlüsse („ZynSimple Mixxx“ und „ZynSimple DDJ-200“) statt über den virtuellen Anschluss, den der
  Zynthian manchmal für sich belegt hat. Das gilt auch für den durchgereichten DDJ-200.
- **„Decks & Titel“ flackert nicht mehr:** Nur die Deck-Karten werden jede Sekunde neu gezeichnet, die Liste bleibt stehen.
- **In „Decks & Titel“:** PLAY = Deck A ▶/❚❚ (ALT + PLAY = Deck B), SEL = gewählten Titel ins freie Deck.

## Neu in Version 5.9 – Tempo und Tonart werden selbst ermittelt

- **Automatische Analyse:** Der Zynthian hört sich im Hintergrund jeden Titel ohne BPM oder Tonart an
  (90 Sekunden aus der Mitte) und trägt beides in die Bibliothek ein. Werte, die schon in den Dateien stehen,
  bleiben unangetastet. Mixxx verfeinert das Tempo beim ersten Laden ins Deck noch.
- Läuft nur, **solange Mixxx aus ist** (also nicht beim Auflegen), mit niedrigster Priorität – am schnellsten
  im normalen Mischer oder über Nacht.
- **Abschalten:** Einstellungen → DJ-Pult → „Titel automatisch analysieren“. Stand am Handy unter Extras.

## Neu in Version 5.8 – keine Mixxx-Menüleisten-Frage mehr

- Die Rückfrage von Mixxx „Darf Mixxx die Menüleiste ausblenden?“ kommt nicht mehr – auch nicht nach Updates.
  Die Menüleiste bleibt einfach ausgeblendet (am Zynthian gibt es ohnehin keine Tastatur dafür).

## Neu in Version 5.7 – Tempo und Tonart groß

- **„♫ Decks & Titel“ zeigt Tempo (BPM) und Tonart** – in den Deck-Karten oben und in jeder Zeile der Titelliste.
- **Grün = passt zur Tonart der Band** (Einstellung „Tonart der Band“; passend sind dieselbe Tonart, eine Quinte
  daneben und die Paralleltonart). In der Liste steht dann „· passt“ dahinter.
- Die Tonart kommt aus der Analyse von Mixxx. Steht „–“ da, ist der Titel noch nicht analysiert – Mixxx holt das
  beim ersten Laden nach.

## Neu in Version 5.6 – DDJ-200 auch bei „DJ + Instrumente“, Diagnose lädt sich selbst hoch

- **DDJ-200 bei „DJ + Instrumente“ geht jetzt wirklich.** Bisher kam kein einziger Tastendruck bei Mixxx an:
  Der Zynthian (JACK) belegt alle USB-MIDI-Geräte für sich. Jetzt hört ZynSimple den DDJ mit und reicht alles über
  einen eigenen virtuellen Anschluss an Mixxx weiter – auch die LEDs zurück.
  **Einmal den Zynthian neu starten** (damit es genug virtuelle Anschlüsse gibt), dann den DDJ einstecken und
  „DJ + Instrumente“ starten. Reines DJ-Pult: dort klappt der DDJ auch, wenn er erst nach dem Einrichten steckt.
- **Diagnose automatisch hochladen:** Handy → Extras → „🩺 Diagnose automatisch hochladen“ einrichten
  (privates GitHub-Repository + Token, Anleitung steht dort). Danach landen Absturz-Berichte, Protokolle vor
  einem Einfrieren und **ungeplante Wechsel** (DJ-Pult plötzlich weg) innerhalb einer Minute dort – Claude liest sie direkt.
- Die Wache erkennt jetzt selbst, wenn das DJ-Pult ungeplant endet, und schreibt einen Bericht
  (`wechsel-….txt` in „MUSIK gekauft/_Diagnose“).

## Neu in Version 5.5 – DJ-Controller bei „DJ + Instrumente“, PLAY spielt Deck A

- **DDJ-200 bei „DJ + Instrumente“ voll nutzbar.** Mischen ging schon immer (Play, Cue, EQ, Crossfader,
  Jog, Pads). Jetzt auch **Titel wählen und laden – ohne Zynthian-Tasten:**
  - **SHIFT halten + Jog drehen** → öffnet „♫ Decks & Titel“ am Zynthian und wählt den Titel (Zeile leuchtet gold)
  - **SHIFT + Kopfhörer-Taste** links = in **Deck A** laden, rechts = in **Deck B**
  - Weiter zurück: BACK oder ✕. Die Deck-Karten oben zeigen Titel, Tempo und Restzeit.
- **Reines DJ-Pult: PLAY (die ▶-Taste über SEL) startet/stoppt jetzt Deck A**, ALT + PLAY Deck B.
  Auto-DJ liegt jetzt auf **ALT + PAD**. Die PLAY-LED leuchtet, solange ein Deck läuft.
- **Mixxx-Absturz:** Statt zurück zum Zynthian-Startbild zu fallen, startet Mixxx von selbst neu
  (im reinen DJ-Pult und bei „DJ + Instrumente“). Ein Protokoll liegt dann in „MUSIK gekauft/_Diagnose“
  (`mixxx-absturz-….txt`) – bitte schicken, dann lässt sich die Ursache finden.
- „Decks & Titel“: Die Auswahl bleibt sichtbar, auch wenn ein Deck spielt (vorher sprang der Rahmen jede Sekunde weg).

## Neu in Version 5.4 – Drehen wechselt nie die Ansicht

- **Drehregler und Tasten wechseln nie mehr die Ansicht.** Ist Mixxx vorne, wirken sie weiter auf den Mischer
  (Regler, Effekte, Freeze …), aber das Bild bleibt, wie es ist.
- **Zurück aus Mixxx: nur die Taste MENU** (öffnet ⋯ im Mischer).
- **Profi-Mischer**: Wer ihn über ⋯ öffnet, bleibt dort. ZynSimple springt nicht mehr von selbst zurück –
  zurück zu ZynSimple geht über das Zynthian-Menü („Einfacher Mischer“) oder BACK 3 s → System-Menü.

## Neu in Version 5.3 – Startbild schöner, Gans auch als Lade-Animation

- Startbild neu gestaltet: alles untereinander – Gans im goldenen Ring, darunter „zynthian“, darunter
  „ZynSimple · Barden Beats · DJ-Pult“. Nichts schneidet mehr in den Ring.
- **Gans auch als Lade-Animation** (Einstellungen → Anzeige, aus ab Werk): ersetzt das drehende Zynthian-Logo
  ganz am Anfang durch die Gans mit umlaufendem Goldring.
  - Dafür werden einmal die Startdateien des Systems (initramfs) neu gebaut – dauert etwa eine Minute im
    Hintergrund. **In dieser Minute nicht ausschalten.**
  - Sicherheitsnetz: vorher wird geprüft, ob genug Platz ist, die bisherigen Startdateien werden gesichert und
    nach dem Bauen geprüft; geht etwas schief, kommen automatisch die alten zurück. Protokoll: /tmp/zynsimple-plymouth.log
  - Wieder ausschalten stellt das Zynthian-Logo zurück (baut die Startdateien ebenfalls neu).
  - Nach einem Zynthian-Update kann das Logo zurückkommen – ZynSimple setzt die Gans dann beim nächsten Start wieder.

## Neu in Version 5.2 – Die Gans beim Hochfahren

- Beim Start zeigt der Zynthian jetzt die Gans (goldener Ring, warmer Hintergrund) statt des Vangelis-Bildes;
  bei Fehlermeldungen dieselbe Gans mit rotem Ring. Wirkt ab dem nächsten Neustart.
- Abschalten: Einstellungen → Anzeige → **Gans beim Start** (das Original-Bild kommt zurück).
- Erzeugt der Zynthian sein Bild nach einem Update neu, setzt ZynSimple die Gans beim nächsten Start wieder drauf.
- Die kurze Logo-Animation ganz am Anfang (vor dem Bild) gehört zum System und bleibt.

## Neu in Version 5.1 – Wache gegen Hänger

- **Wache**: schreibt alle 10 Sekunden mit, wie es dem Zynthian geht (Strom, Temperatur, Last, freier Speicher,
  welche Programme am meisten rechnen) und was der Kernel Auffälliges meldet (Tasten-Chip/I2C, Unterspannung,
  Speicher voll, hängende Prozesse). Friert das Gerät ein, steht nach dem Neustart drin, was davor los war.
- Abholen: am Handy unter Extras → Bühne → **⇩ Protokoll laden**, oder am PC per WLAN im Ordner
  „MUSIK gekauft/_Diagnose“ (die letzten 10 Starts).
- **Stems** rechnen jetzt nur noch, wenn weder DJ-Pult, DJ + Instrumente noch die Barden-Beats-Bühne laufen –
  damit sie beim Spielen keine Rechenzeit und keinen Speicher wegnehmen.

## Neu in Version 5.0 – Decks sichtbar, keine Hänger mehr

- **♫ Decks & Titel** (Kanal „DJ-Pult“, MIXER oder ALT + PLAY): oben stehen jetzt **Deck A und Deck B** –
  welcher Titel, läuft er (▶) oder steht er (❚❚), Tempo, Restzeit und Fortschritt. **Deck antippen = Start/Stopp.**
  Auch Titel, die am DDJ-200 geladen wurden, werden erkannt (über Länge und Tempo aus der Bibliothek).
- **Hänger behoben:** Das Suchen und Einhängen von USB-Sticks lief bisher alle paar Sekunden im Vordergrund und
  konnte die Oberfläche bis zu 20 s blockieren. Jetzt läuft es im Hintergrund. Auch das Umschalten zwischen
  Mixxx und Mischer blockiert die Tasten nicht mehr.
- **Titel laden:** „Keine Verbindung“ – der Weg zu Mixxx wird jetzt neu aufgebaut, wenn er weg ist, und es wird
  jeder freie virtuelle MIDI-Anschluss probiert. Mixxx wird zum Laden ohne „Fenster aktivieren“ nach vorne geholt
  (ohne Fenstermanager blieb das hängen).
- **Auswahlrahmen:** Beim Blättern mit Drehregler/Pfeilen blieben alte Rahmen stehen (alle A/B-Knöpfe sahen
  ausgewählt aus) – behoben, auch im Stick-Browser und bei „Tasten belegen“.

## Neu in Version 4.9 – Tasten wechseln nie mehr von selbst die Ansicht

- **Ansicht wechseln geht nur noch über ⋯** (oder die Taste **MENU**, die ⋯ öffnet): DJ-Pult, DJ + Instrumente,
  Mixxx zeigen, Barden Beats, Profi-Mischer, Zynthian-Menü, Einstellungen.
- **Drehregler drücken + drehen** löst beim Loslassen nichts mehr aus. Langes Drücken eines Drehreglers öffnet
  nicht mehr das XY-Feld oder den Profi-Mischer.
- **Drehregler kurz drücken**: in Listen = antippen (wie SEL), im Mischer = zeigt, was der Regler gerade steuert.
- **SEL lang** öffnet nicht mehr den Profi-Mischer.
- **MIXER, CTRL, ZS3, PAD** springen nicht mehr in Zynthian-Seiten. Bei DJ + Instrumente ist **MIXER = ♫ Titel laden**.

## Neu in Version 4.8 – Ton bei DJ + Instrumente

- Mixxx meldete im Modus DJ + Instrumente „ohne Tonausgabegeräte konfiguriert“: ZynSimple hatte den
  JACK-Gerätenamen selbst eingetragen, und der passte nicht. Jetzt wählt Mixxx JACK und das Gerät selbst;
  wohin der Ton geht (Kanal „DJ-Pult“), legt weiterhin ZynSimple fest.
- Kann Mixxx auf dem System gar nicht über JACK spielen, sagt ZynSimple das jetzt klar, statt Mixxx starten zu lassen.
- Reste der Hybrid-Einstellung werden vor dem reinen DJ-Pult entfernt.

## Neu in Version 4.7 – Tasten-Grundregeln, die überall gelten

**Überall gleich:**
- **BACK kurz** = eine Ebene zurück – in jeder Seite (Titel laden, Stick, Tasten belegen, Keytar, Einstellungen …).
  Etwas länger gedrückt wirft dich nicht mehr aus ZynSimple heraus.
- **BACK 3 s halten** = System-Menü (Update, Neustart, Ausschalten, DJ-Pult, Barden Beats) – in ZynSimple,
  im DJ-Pult und in Barden Beats. (In den Original-Zynthian-Seiten bleiben es 2 s.)
- **Drehregler oder Pfeile** = Auswahl bewegen; am Ende einer Liste blättert es von selbst auf die nächste Seite.
- **SEL** = das Ausgewählte antippen.
- Ist Mixxx vorne, holt nur MENU den Mischer zurück.

**DJ + Instrumente – so spielt man damit:**
1. **ALT + PLAY** (oder der goldene Knopf „♫ Titel laden“ im Kanal DJ-Pult) öffnet die Musik.
2. Mit dem Drehregler einen Titel wählen, **F1 = in Deck A**, **F2 = in Deck B**. **F3 / F4** wechseln zwischen
   „Neu dazu“, „★ Favoriten“ und „A – Z“. **BACK** = zurück zum Mischer.
3. Abspielen, überblenden, EQ, Hot Cues: am **DDJ-200**. Lautstärke, Effekte, Freeze, Szenen der Musik und der
   Instrumente: am **Zynthian** (die Musik ist der Kanal „DJ-Pult“ – wie jede andere Spur).
4. Suchen per Text: am Handy (…:8090/bibliothek).

**Ausschalten:** STOP gedrückt halten schaltet im DJ-Pult nicht mehr aus (STOP ist nur noch Panik). Zum
Ausschalten am besten **BACK 3 s → Ausschalten** und erst danach den Netzschalter – so ist alles gespeichert.
Wird einfach der Strom gezogen, prüft der Zynthian die Karte beim nächsten Start (das richtet die Version 4.0 ein),
aber Einstellungen der letzten Sekunden können fehlen.

## Neu in Version 4.6 – Titel laden bei DJ + Instrumente

- Im Mischer hat der Kanal **„DJ-Pult“** jetzt oben einen goldenen Knopf **♫ Titel laden** (auch im ⋯-Menü).
- Reiter **Neu dazu** (zuletzt übernommene Musik zuerst), **★ Favoriten** und **A – Z** (mit Buchstaben-Leiste
  nach Künstler). **A** oder **B** antippen = Titel landet in Deck A oder B. Mixxx blitzt dabei kurz auf
  (der Titel wird dort gesucht), danach ist der Mischer wieder vorne.
- Mit Drehregler/Pfeilen bedienbar; ▲ ▼ unten blättern. Suchen per Texteingabe geht am Handy: …:8090/bibliothek.
- Frisch übernommene Musik erscheint, sobald Mixxx sie eingelesen hat (passiert automatisch, sobald kein Deck spielt).

## Neu in Version 4.5 – USB-Stick wird zuverlässiger gefunden

- Sticks und Karten werden jetzt über das Gerät selbst erkannt (nicht nur über den Ordner /media) und, falls
  das System sie nicht von selbst geöffnet hat, von ZynSimple eingehängt – auch NTFS.
- Findet der Zynthian keine Musik, sagt er jetzt **warum** (im Stick-Browser, am Handy unter …:8090/import und
  im DJ-Menü): z. B. „Mac-Format – nicht lesbar“, „erkannt, ließ sich nicht öffnen“ oder „0 Musikdateien“.
- **Format**: am besten **exFAT** (auch für große Dateien und Sticks über 32 GB) oder **FAT32**; NTFS geht auch.
  Mac-Formate (APFS, Mac OS Extended) kann der Zynthian nicht lesen.

## Neu in Version 4.4 – Tasten selbst belegen

- **Einstellungen → Bedienung → ⌨ Tasten belegen** listet jede Funktion (kurz, mit ALT, gehalten) und auf
  welcher Taste sie liegt – mit Reitern für **Mischer**, **DJ-Pult** und **Barden Beats**.
- Zeile antippen → die neue Taste wählen (so angeordnet wie am Gerät). Die zwei Tasten **tauschen** ihre
  Aufgabe, so bleibt jede Funktion genau einmal erreichbar. ALT- und Halten-Belegung und die LEDs wandern mit.
- **↺ Standard** stellt den gewählten Bereich wie ab Werk. **BACK** bleibt immer BACK (Rückweg und System-Menü).
- Auch direkt im DJ-Pult (☰ → ? So geht's → ⌨ Tasten belegen) und in Barden Beats
  (MENU → ❔ Tastenbelegung → ⌨ Tasten tauschen). Alle drei lesen dieselbe Einstellung.
- Im Mischer lassen sich F1–F4, die Pfeile, REC, PLAY, STOP und METRONOM tauschen; MENU, MIXER, CTRL, ZS3, ALT,
  PAD und SEL gehören dort der Zynthian-Oberfläche selbst.

## Neu in Version 4.3 – BeatStep Pro, Keytar und Ton-Anzeige

Alles unter **Einstellungen → Geräte** (oder ⋯ → Neue Spur).

**🎛 BeatStep Pro** – „Spuren anlegen“ legt auf einmal an:
- **BSP 1 · Bass** auf MIDI-Kanal 1 (SEQ 1) und **BSP 2 · Melodie** auf Kanal 2 (SEQ 2),
- auf Wunsch **BSP Drums** auf Kanal 10 (Schalter „BeatStep-Drums im Zynthian“ – aus, wenn die TR-8S trommelt).
- Den Klang jeder Spur wählst du wie immer über die Spur. Der BeatStep Pro wird im Zynthian automatisch auf
  „mehrere Kanäle gleichzeitig“ gestellt, damit jede Spur nur ihren Kanal hört.
- Im Takt: am BeatStep Pro die Clock auf USB bzw. MIDI stellen – er folgt dann dem Zynthian bzw. der TR-8S.

**🎸 Keytar** (MIDI-Kabel an den DIN-Eingang)
- „Keytar anlernen“ → **eine Taste auf der Keytar drücken**. Der Zynthian erkennt Buchse und MIDI-Kanal selbst,
  danach wählst du den Klang. Den Kanal musst du nicht kennen; stellst du ihn an der Keytar um, einfach neu anlernen.

**♪ Ton-Anzeige**
- Sobald du spielst, steht oben groß, **welche Töne gerade klingen** (z. B. A3 · C♯4 · E4), nach dem Loslassen
  noch kurz zum Ablesen. Ist eine Tonart eingestellt, sind passende Töne **grün**, nicht passende **rot**.
- Einstellung „Ton-Anzeige“: nur Keytar, alle MIDI-Geräte oder aus.

## Neu in Version 4.2 – Stick durchblättern, Alben und Titel auswählen

- **⇩ Musik übernehmen** zeigt jetzt den **ganzen Inhalt** von USB-Stick oder SD-Karte (im Kartenleser) –
  nicht mehr nur „MUSIK gekauft“. Zu finden: ⋯-Menü (sobald etwas steckt), Einstellungen → Bühne oder
  DJ-Pult, am Handy unter **…:8090/import** (auch im DJ-Modus).
- **Kästchen ☐ antippen** = Album/Ordner oder einzelnen Titel auswählen, **Name/›** = Ordner öffnen.
  Ein gewählter Ordner nimmt alles darin mit; einen Teil darin abwählen geht trotzdem.
- Unten steht, wie viel es ist (Titel, MB, wie viel davon neu). **⇩ Übernehmen** kopiert alles gesammelt,
  mit Fortschritt. Was schon auf dem Zynthian ist, zeigt ein grünes „✓ schon auf dem Zynthian“ und wird
  nicht nochmal kopiert. Liegt etwas in „MUSIK gekauft“ auf dem Stick, landet es ohne diesen Ordnernamen
  in der Bibliothek – sonst mit derselben Ordnerstruktur wie auf dem Stick.
- Im DJ-Modus (Handy): die neuen Titel erscheinen in Mixxx nach ☰ → *USB-Stick neu einlesen*.

## Neu in Version 4.1 – Musik übernehmen in jedem Modus

- **⇩ Musik übernehmen** gibt es jetzt auch auf der Seite **Einstellungen → Bühne** (neben *DJ + Instrumente*)
  und im **⋯-Menü**, sobald ein USB-Stick oder eine SD-Karte (im USB-Kartenleser) mit Ordner
  **„MUSIK gekauft“** steckt. Beim Einstecken erscheint ein Hinweis.
- Im Modus **DJ + Instrumente** liest Mixxx die neuen Titel danach von selbst ein: Mixxx startet kurz neu
  (ca. 20 s), aber erst, wenn gerade kein Deck spielt – ein laufendes Set reißt nicht ab.

## Neu in Version 4.0 – DJ + Instrumente, gemeinsamer Takt, Looper im Takt, Bühne

**♫ DJ + Instrumente (Hybrid-Modus)** – Mixxx läuft *neben* dem Zynthian statt an seiner Stelle.
- Start: am Zynthian **⋯ → ♫ DJ + Instrumente**, **Einstellungen → Bühne**, **BACK 2 s → System-Menü**, im DJ-Menü
  (☰) unter WECHSELN, in Barden Beats im System-Menü oder am Handy (Extras → DJ + Instrumente).
- Die Musik kommt als eigener Kanal **„DJ-Pult“** in den einfachen Mischer: Fader, Mute, Zynthian-Effekte, Freeze,
  Szenen und der Limiter wirken auch auf die Musik. Handpan, Mikro, Synths und Looper laufen wie immer daneben.
- Der DDJ-200 steuert nur Mixxx (er wird aus den Zynthian-Spuren herausgenommen, damit keine Synths mitspielen).
- Bildschirm: **⋯ → ♫ Mixxx zeigen** holt Mixxx nach vorne, **jede Zynthian-Taste oder jeder Regler** bringt den
  Mischer zurück. Titel suchen und laden geht am bequemsten am Handy (siehe unten).
- Kein Kopfhörer-Vorhören in diesem Modus – dafür ist das reine DJ-Pult da (Vorhören über den DDJ-200).
- Beenden: ⋯ → *DJ + Instr. beenden* (die Spuren bleiben, der Kanal „DJ-Pult“ wird still).

**⏱ Gemeinsamer Takt** – *Einstellungen → Bühne → Wer gibt den Takt vor?* (gilt für alle Modi)
- **Zynthian führt**: Der Zynthian schickt MIDI-Clock an die TR-8S (USB) und die DIN-Buchse. Im DJ-Pult gibt
  der laufende Track das Tempo vor, bei *DJ + Instrumente* führt Mixxx und das Zynthian-Tempo folgt automatisch
  (Delays im Takt, Looper, Sequenzer).
- **TR-8S führt**: Der Zynthian läuft als **Slave** – er hört auf die Clock der TR-8S (USB, sonst DIN-Eingang).
  Delays, Looper und Sequenzer folgen ihr; im DJ-Pult und bei *DJ + Instrumente* folgt auch Mixxx: neu geladene
  Titel laufen sofort mit SYNC im Takt der TR-8S.
- **aus**: ZynSimple lässt die Clock-Einstellungen des Zynthian in Ruhe (selbst im Zynthian-Menü einstellen).

**⟳ Looper im Takt** – Spur ⟳ Looper öffnen:
- **LÄNGE frei / 1 / 2 / 4 Takte**: Im Takt startet und endet die Aufnahme auf der Eins und hat genau die
  gewählte Länge (4/4). Das Tempo kommt vom Zynthian – also von TAP, von Mixxx oder von der TR-8S.
- **LOOP 1, 2, …, ＋**: mehrere Loops in einem Looper; die Tasten wirken auf den grün markierten.
- Neue Looper-Spuren starten gleich im Takt mit 2 Takten.

**🎤 Bühne** – *Einstellungen → Bühne*
- **Auftritts-Stand merken / zurückholen**: vor dem Auftritt merken – ist mitten im Set etwas verstellt, holt
  „Zurückholen“ Spuren, Effekte und Szenen genau so zurück. (Auch am Handy.)
- **Nach dem Einschalten**: Mischer, *DJ + Instrumente* oder DJ-Pult – womit der Zynthian startet.
- **Strom**: Bei Unterspannung (schwaches Netzteil, leerer Akku) warnt der Zynthian sofort und sichert alles
  auf die Karte; im DJ-Pult erscheint der Hinweis in der Leiste. Einen Akkustand in % kann der Pi ohne
  Akku-Aufsatz (UPS-HAT) nicht messen.
- **Speicherkarte**: Nach einem Stromausfall wird die Karte beim nächsten Start automatisch geprüft und repariert
  (`fsck.repair=yes`, richtet das Update einmalig ein).

**🔎 Vorbereitung**
- **Musik am Handy suchen**: `http://zynthian.local:8090/bibliothek` (im DJ-Pult direkt `…:8090`). Künstler,
  Titel oder Album tippen, **A** oder **B** antippen – der Titel landet im Deck. Filter **★ Favoriten**.
- **Sterne**: am Zynthian **ALT + ▲ / ▼** gibt dem gerade laufenden Titel einen Stern mehr/weniger.
  Alles ab ★★★★ steht beim nächsten Start in der Mixxx-Kiste **„★ Favoriten“**.
- **Hot Cues**: die acht Pads am DDJ-200 (Modus HOT CUE): leeres Pad = Cue setzen, Pad = hinspringen,
  SHIFT + Pad = löschen. Mixxx merkt sie sich pro Titel – also zu Hause vorbereiten, auf der Bühne nur drücken.

## Neu in Version 3.8 – DJ-Pult: Ebenen, Hinweisleiste, Effekte

**Hinweisleiste unten am Bildschirm:** zeigt immer, was die 4 Zynthian-Regler (drehen / ⏎ drücken) und F1–F4 gerade tun.
Bei jeder Bedienung erscheint kurz darüber, was passiert ist („Filter A: 62 %“, „Loop 8 Schläge auf Deck A“ …).

**Ebenen – ALT + MIXER wechselt. Die MIXER-LED zeigt die Ebene:**

| Ebene | R1 | R2 | R3 | R4 | F1–F4 |
| --- | --- | --- | --- | --- | --- |
| MISCHEN (gold) | Titel wählen · ⏎ Deck A | Kopfhörer Vorhören↔Mix · ⏎ Deck B | Filter A · ⏎ Mitte | Filter B · ⏎ Mitte | Stems Drums/Bass/Melodie/Vocals (ALT: Deck B) – sonst Sampler |
| EFFEKTE (grün) | Effekt 1 Stärke · ⏎ an/aus | Effekt 1 wählen · ⏎ Ziel A → B → A+B | Effekt 2 Stärke · ⏎ an/aus | Effekt 2 wählen · ⏎ Ziel | Loop 4 · 8 · 16 · Loop aus |
| HANDPAN (rot) | Handpan-Lautstärke | Handpan-Effekt · ⏎ an/aus | Master | Kopfhörer | Handpan an/aus · Effekt an/aus · nächster Effekt · Durchsage |

**Immer gleich:** SEL lädt den gewählten Titel ins **freie** Deck · ▲▼ Titel · ◀▶ Bereich · PLAY Deck A ▶/❚❚ (ALT: Deck B) · ALT+PAD Auto-DJ · REC 5 s halten = Aufnahme ·
PAD Handpan an/aus · TEMPO tippen (ALT + TEMPO: Sync) · CTRL Vorhören A → B → aus · ZS3 große Liste ·
STOP kurz: Panik (alle Effekte und Filter aus), 3 s: ausschalten · ALT halten: fein drehen, Regler 1 springt seitenweise.

**Effekte:** Im DJ-Pult laufen die Effekte von Mixxx (Echo, Hall, Filter, Flanger …) – die Zynthian-Effekte sind in dem Modus
aus, weil der Zynthian-Ton pausiert. Die Namen stehen über der Bibliothek, FX1/FX2 leuchten grün, wenn sie an sind.
Die Handpan hat eine eigene Effekt-Einheit (Effekt 3).

## Neu in Version 3.7 – Menüs mit den Zynthian-Tasten bedienen

Alle Menüs gehen jetzt auch ohne Touchscreen – Einstellungen, Mehr, Spur-Seite, Neue Spur, Auto-Gain/Stimmgerät/Looper,
Hilfe, Update-Anzeige und das DJ-Menü:

| Taste | im Menü |
| --- | --- |
| Drehregler | nächste / vorige Kachel |
| ▲ ▼ ◀ ▶ | Kachel in diese Richtung |
| SEL (oder Regler drücken im DJ-Menü) | auslösen |
| BACK | zurück / schließen |
| MENU kurz (im DJ-Pult) | DJ-Menü auf/zu |

Die gewählte Kachel hat einen hellgoldenen Rahmen. Sobald man den Bildschirm antippt, verschwindet er wieder.

## Neu in Version 3.6 – DJ-Pult: Start-Menü und USB-Stick

- **☰ Menü** oben rechts im DJ-Pult (immer sichtbar) – oder **BACK 2 s halten**. Das Menü zeigt oben, wie viele Titel in der
  Bibliothek sind und was auf dem USB-Stick liegt, und darunter große Kacheln:
  - **Musik:** ▶ Auflegen · ⟳ USB-Stick neu einlesen · ⇩ Musik auf den Zynthian
  - **Wechseln:** Zum Zynthian · Barden Beats · **? So geht's** (alle Tasten und Regler erklärt)
  - **System:** Updates · Neu starten · Ausschalten
- Ist noch keine Musik da, öffnet sich das Menü **von selbst** und sagt, was zu tun ist.
- **USB-Stick:** Hat er keinen Ordner „MUSIK gekauft“, wird jetzt der **ganze Stick** eingelesen.
- **USB-Stick neu einlesen:** nach dem Einstecken antippen – Mixxx startet kurz neu und zeigt die Musik.
- Mixxx auf **Deutsch**, aufgeräumte Seitenleiste (ohne iTunes, Rekordbox, Serato …), größere Schrift, kein Blau mehr im Hintergrund.

## Neu in Version 3.5 – Stems im DJ-Pult

**Was Stems sind:** Ein Track wird in vier Spuren zerlegt – **Drums, Bass, Melodie (alles andere, auch Synths) und Vocals**.
Beim Auflegen lässt sich jede Spur einzeln stumm schalten, z. B. nur Drums und Bass unter die Handpan legen.

**Einmal einrichten** (Einstellungen → DJ-Pult, oder am Handy unter Extras):
1. **Mixxx 2.6 mit Stems → Einbauen.** Lädt das bei GitHub fertig gebaute Mixxx 2.6 (seit 6.73): wenige Minuten,
   Internet und rund 1 GB freier Platz nötig. Fortschritt mit echten Werten („30 von 60 MB“).
2. **Stems vorbereiten → Einrichten.** Lädt das KI-Werkzeug Demucs (ca. 1 GB).

**Stems erzeugen:** Tracks in Mixxx in die Kiste **„Stems vorbereiten“** ziehen – oder per WLAN in den Ordner
`MUSIK gekauft\Stems erzeugen` legen. Der Zynthian zerlegt sie im Hintergrund, mit niedrigster Priorität, und **pausiert,
solange das DJ-Pult läuft**. Die fertigen Dateien (`.stem.mp4`) landen in `MUSIK gekauft\Stems`. Auf dem Pi dauert ein Track
eine Weile (mehrere Minuten); Status und Restzeit stehen in den Einstellungen. Stems vom PC (z. B. mit Demucs oder NI Stem Creator
erzeugt) einfach in den Ordner `MUSIK gekauft` legen.

**Beim Auflegen** (Track mit Stems auf Deck A geladen):
- **F1–F4** = Drums · Bass · Melodie · Vocals stumm/an. **ALT halten** + F1–F4 = dasselbe für Deck B.
- LEDs: Drums rot, Bass gold, Melodie grün, Vocals gelb – glimmt nur = stumm.
- In der Ansicht erscheinen unter jedem Deck vier farbige Stem-Knöpfe (antippbar).
- Ohne Stem-Track spielen F1–F4 wie bisher die Sampler.

## Neu in Version 3.4 – Fortschritt, der wirklich etwas zeigt

Updates, die Mixxx-Installation und der Musik-Import zeigen jetzt echte Werte statt eines Timers:
- **Ring mit Prozent** – bewegt sich nur, wenn tatsächlich geladen, ausgepackt oder installiert wird.
- **Schritte mit Haken:** z. B. Prüfen → Herunterladen → Entpacken → Installieren → Neustart; beim aktuellen Schritt steht, was gerade passiert.
- **Daten:** „268 kB von 412 kB · 134 kB/s · noch ca. 2 s“, bei Mixxx die echten MB aus dem Paketmanager und welches Paket gerade ausgepackt/eingerichtet wird, beim Import Dateien und MB.
- **Nach dem Neustart** zeigt ZynSimple kurz „Update auf 3.4 fertig ✓“.
- Am Handy dasselbe: Prozent, Balken, Schritte, Daten.
- Barden Beats: Der Update-Balken zeigt jetzt Prozent, geladene MB, Tempo und die Schritte statt Sekunden.

## Neu in Version 3.3 – System-Menü: BACK 2 Sekunden halten

In **allen** Apps – Zynthian/ZynSimple, DJ-Pult und Barden Beats – öffnet **BACK 2 s halten** dasselbe System-Menü:

| Knopf | Was passiert |
| --- | --- |
| Abbrechen · Ausschalten · Neu starten | wie das bekannte Zynthian-Power-Menü (im DJ-Pult speichert Mixxx vorher) |
| ZynSimple aktualisieren | sucht das Update (GitHub, sonst USB-Stick) |
| Zynthian aktualisieren | das offizielle Zynthian-System-Update |
| Barden Beats aktualisieren | läuft im Hintergrund |
| DJ-Pult · Barden Beats · Einfacher Mischer | direkt wechseln |

Aus dem DJ-Pult oder Barden Beats wechselt ein Update erst zum Zynthian und startet dort von selbst.
Auch das normale Zynthian-Power-Menü zeigt jetzt diese erweiterte Auswahl.

## Neu in Version 3.2 – WLAN-Ordner „MUSIK gekauft“ zuverlässig

- Der Ordner wird direkt nach dem Update eingerichtet (beim ersten Mal wird Samba installiert – Internet nötig, 1–2 Minuten), nicht erst beim ersten DJ-Start.
- **Windows:** Der Zynthian erscheint unter „Netzwerk“. Sonst im Explorer oben in die Adresszeile `\\zynthian\MUSIK gekauft` oder `\\<IP>\MUSIK gekauft` tippen.
- **Anmeldung:** Benutzer `musik`, Passwort `gekauft` (Windows 10/11 lassen ohne Anmeldung nicht hinein).
- **Mac:** Finder → Gehe zu → Mit Server verbinden → `smb://zynthian.local/MUSIK gekauft`.
- Status und „Einrichten“-Knopf: Einstellungen → DJ-Pult → Musik per WLAN (oder am Handy unter Extras).

## Neu in Version 3.1 – Startbildschirm fürs DJ-Pult

Während Mixxx lädt, erscheint die Gans mit goldenen Ringen und darunter ein Ladebalken, der sagt, was gerade passiert
(Ton einrichten, Controller verbinden, Bibliothek lesen, Ansicht aufbauen). Der Balken merkt sich, wie lange der Start
beim letzten Mal gedauert hat, und blendet sich aus, sobald Mixxx bereit ist.

## Neu in Version 3.0 – leichter für alle, DJ-Pult komplett

### Für alle, die ZynSimple zum ersten Mal sehen
- **Leerer Start:** Gibt es noch keine Spur, fragt der Bildschirm „Was schließt du an?“ – Handpan, Mikro/Gesang, Instrument, Synth, Looper oder leerer Eingang. Antippen, fertig.
- **? oben neben LIVE:** legt Erklärungen über alle Bedienelemente; nochmal tippen zeigt, was die Tasten und Regler am Zynthian tun. Beim allerersten Start erscheint das von selbst.
- **Langer Druck erklärt:** M, S, ❄, Gain, ‹ › und Überblenden erklären sich, wenn man sie gedrückt hält. Kurz tippen wirkt wie immer.
- **Warnungen in Klartext** oben im Mischer: zu laut, Aussetzer, zu warm, zu wenig Strom – jeweils mit dem, was hilft.
- **F1–F4** sagen beim Drücken, welchen Effekt sie gerade schalten.

### Leichter bedienen
- **Auto-Gain** (Spur-Name antippen → Auto-Gain): 10 Sekunden so laut spielen wie beim Auftritt – der Gain stellt sich selbst ein.
- **Schutz vor Übersteuern** (Einstellungen → Bedienung): Limiter am Hauptausgang.
- **Auftritt** (statt „Sperre“): nur noch Fader, Mute, Szenen und Panik bedienbar. Lang drücken beendet. Am Zynthian gehen dann nur Panik, Szenen (ALT+F) und Kanalwahl.
- **Tonart der Band** (Einstellungen → Bedienung) und **Stimmgerät** (Spur-Seite): zeigt Ton, Cent und ob der Ton zur Tonart passt.
- **● REC** in der unteren Leiste: nimmt alles auf, was rauskommt – Finger 5 s drauf lassen (startet und beendet). Herunterladen am Handy unter Extras → Aufnahmen.
- **Looper** als neue Spur: Aufnehmen, Darüber, Abspielen, Stumm, Zurück, Löschen (Spur-Name antippen → Looper).
- **Sicherung:** am Handy (Extras → Sicherung) herunterladen/einspielen oder am Zynthian auf/vom USB-Stick (Einstellungen → System).

### DJ-Pult
- **Fertig eingerichtet:** Ton, DDJ-200, Bibliothek, Aufnahmen und Ansicht stellt ZynSimple vor jedem Start selbst ein. Mit USB-Soundkarte: Kopfhörer automatisch auf der USB-Karte.
- **Zynthian als Zusatz-Controller:** Regler 1 Bibliothek blättern (drücken: in Deck A laden) · Regler 2 Bereich wechseln (drücken: in Deck B) · Regler 3/4 Effekt 1/2 (drücken: an/aus) · F1–F4 Sampler · PLAY Deck A ▶/❚❚ (ALT: Deck B) · ALT+PAD Auto-DJ · REC 5 s halten = Aufnahme · TEMPO Tempo tippen · PAD Handpan im Mix an/aus · MIXER/CTRL Vorhören Deck A/B · ZS3 große Bibliothek · ▲▼◀▶ SEL in der Bibliothek. Die LEDs zeigen, was läuft.
- **BACK 2 s halten** → System-Menü · **MENU halten** → Barden Beats · **STOP 3 s halten** → speichern und ausschalten.
- **Eigene Ansicht „ZynSimple Glut“** für das 5-Zoll-Display: Wellenformen Bässe rot, Mitten gold, Höhen grün – kein Blau. Startet sie nicht, nimmt Mixxx automatisch LateNight.
- **Handpan/Mikro im Mix:** Zynthian-Eingänge 1+2 laufen in Mixxx mit (Effekt-Einheit 2 = Regler 4).
- **Kiste „Passt zur Handpan (…)“:** alle Tracks in Tonarten, die zur eingestellten Tonart passen.
- **TR-8S im Takt:** MIDI-Clock im Tempo des Tracks, der gerade vorne läuft – per USB an der TR-8S und an MIDI-OUT. An der TR-8S Sync auf extern stellen.
- **Musik per WLAN:** am PC `\\zynthian\MUSIK gekauft` öffnen (oder mit der IP) und Dateien hineinziehen.
- **USB-Stick:** Ordner **MUSIK gekauft** auf dem Stick wird automatisch eingelesen. **Musik vom USB-Stick übernehmen** (Einstellungen → DJ-Pult oder Handy) kopiert ihn auf den Zynthian – danach geht es ohne Stick.
- **Set automatisch aufnehmen** (Einstellungen → DJ-Pult): landet im Ordner DJ-Sets auf dem Stick.

**USB-Stick-Format:** exFAT ist am besten (geht an Windows, Mac und Zynthian, keine Größengrenze). FAT32 geht auch (einzelne Dateien bis 4 GB), NTFS meist ebenfalls.

## Neu in Version 2.7 – Einstellungen neu geordnet

Die Einstellungen (Zynthian-Hauptmenü → *Einstellungen & Update*) sind jetzt so aufgebaut wie das System-Menü von Barden Beats:

- **Update ganz oben**, immer sichtbar: „Nach Updates suchen“ bzw. „Jetzt aktualisieren“, wenn eine neue Version da ist.
- Drei Reiter: **Anzeige** (Startbildschirm, Logo, Bühnenbild, Kanalbreite, Farben) · **Bedienung** (Speichern, XY-Feld, MIDI-Kanal) · **System & Modi** (DJ-Pult, Barden Beats, Handy-Adresse, Zynthian-Admin).
- Jede Zeile erklärt in einem Satz, was sie tut. Antippen schaltet um, „Fertig“ oben rechts schließt.

## Neu in Version 2.6 – DJ-Pult (Mixxx mit dem DDJ-200)

Der Zynthian wird auf Knopfdruck zum DJ-Pult: Mixxx läuft im Vollbild, der Pioneer DDJ-200 steuert alles per USB.
Kein zweites Betriebssystem nötig – Zynthian, Barden Beats und DJ-Pult wechseln sich auf derselben SD-Karte ab.

**Starten:** Zynthian-Hauptmenü → *DJ-Pult* · oder ZynSimple → *Mehr* → *🎧 DJ-Pult* · oder Barden Beats → MENU halten → *System* → *🎧 DJ-Pult* · oder am Handy (Extras bzw. Bühne).

**Beim ersten Start** wird Mixxx einmalig installiert. Dafür braucht der Zynthian Internet, das dauert einige Minuten. Das Display zeigt den Fortschritt.
Tipp: Vorher ein Backup der SD-Karte machen (Raspberry Pi Imager oder Win32DiskImager).

**Zurück:**
- Mixxx beenden → automatisch zurück zum Zynthian
- **BACK** 1,5 s halten → Zynthian · **MENU** 1,5 s halten → Barden Beats (die beiden Tasten leuchten im DJ-Modus)
- am Handy über die Barden-Beats-Fernbedienung (`:8790`), die läuft auch im DJ-Modus weiter

**Einmal einrichten in Mixxx** (Optionen → Einstellungen):
1. *Sound-Hardware:* ALSA, Main = Zynthian-Soundkarte, Kopfhörer = USB-Soundkarte (falls vorhanden). Der Kopfhörerausgang des V5 ist nur eine Kopie des Main-Outs.
2. *Controller:* „Pioneer DDJ-200“ wählen, *Aktiviert* anhaken.
3. *Bibliothek:* USB-Stick mit der Musik hinzufügen (er erscheint unter `/media/root/…`), einmal alles analysieren lassen.
4. Danach Mixxx einmal regulär beenden, damit alles gespeichert ist.

Einstellungen und Bibliothek von Mixxx liegen in `/zynthian/zynthian-my-data/dj` und werden mit dem Zynthian-Backup gesichert.
Bildschirm verkehrt herum? In `/zynthian/zynthian-my-data/dj/einstellungen.sh` z. B. `DJ_DREHEN=normal` eintragen.
Diagnose per SSH: `zynsimple-dj pruefen`

## Neu in Version 2.5 – Einstellungen im Hauptmenü

- Im Zynthian-Hauptmenü gibt es jetzt **„Einstellungen & Update“** (ersetzt „Handpan anlegen“ und „ZynSimple Update“ – die Handpan steckt jetzt in „＋ Neue Spur“).
- Oben: Version, **Update suchen / Jetzt installieren** (GitHub, sonst USB-Stick) und die Adresse fürs Handy.
- Kacheln antippen schaltet weiter: Startbildschirm, Start-Logo, Bühnenbild nach …, Automatisch speichern, Kanalbreite, XY-Feld federt zurück, MIDI-Kanal für neue Synths, Tasten-Farben, Update-Suche beim Start.
- Unten: Design „Glut“ an/aus (zweimal tippen, Oberfläche startet neu), Zynthian-Admin, Jetzt speichern.
- Dieselben Einstellungen am Handy unter „⚙ Extras“.

## Neu in Version 2.4 – Start-Logo

- Beim Hochfahren erscheint gut drei Sekunden lang **TheAlmightyGoose** aus dem Heldensturm, darunter „ZynSimple“ und die Versionsnummer. Antippen oder eine Taste überspringt es. Abschalten: in `zynsimple.json` `"splash": false` setzen.

## Neu in Version 2.3 – Spuren in Sekunden anlegen und löschen

- **＋ Neue Spur**: rechts neben den Kanälen (Touchscreen) bzw. als letzte Kachel im Mischer (Handy). Eingang wählen (für Stereo zwei), dann eine Kachel tippen – **Audio-Eingang** (leer), **Handpan**, **Gesang**, **Instrument** oder **Synth**. Die Spur ist sofort da, mit Fader, Mute und Effekten. Hört schon eine andere Spur auf diesen Eingang, steht das als Hinweis da.
- **Namen einer Spur antippen** öffnet die Spur-Seite: umbenennen, Eingänge an/aus, MIDI-Kanal (Synths), nach links/rechts schieben, verdoppeln, Gain, Effekte hinzufügen/entfernen, Zynthian-Optionen – und **Spur löschen** (zweimal tippen).
- **Versehentlich gelöscht?** 20 Sekunden lang erscheint „↶ Zurückholen“ – die Spur kommt mit allen Effekten an ihre alte Stelle zurück.
- Im Effekt-Regler gibt es jetzt **Entfernen** (zweimal tippen).
- **Auslastung** klein oben: am Touchscreen rechts oben im LIVE-Feld, am Handy in der Kopfzeile. *DSP* ist die Audio-Last – ab ca. 80 % drohen Knackser; dazu CPU und Temperatur. Rot = Aussetzer oder zu heiß. Antippen zeigt Details.
- Behoben: Effekt-Regler und XY-Feld flackern beim Drehen nicht mehr.

## Neu in Version 2.1 – Synths dazuschalten & große Effekt-Ansicht

- **＋ Synth dazuschalten:** am Gerät **⋯ → „＋ Synth dazuschalten“** oder in der Effekt-Ansicht,
  am Handy **„＋ Synth“** oben. Kacheln: Fläche (Pad-Synth, Surge XT …), Analog (OB-Xd, Odin 2 …),
  Bass, FM & Glocken, Tasten – dahinter alle Synths des Zynthian. Der Synth bekommt einen
  **eigenen Kanal mit Fader, Mute, Effekten** und spielt über den **MIDI-Eingang mit**
  (Handy: MIDI-Kanal wählbar; Gerät: `"synth_midi_chan": 0` in `zynsimple.json` = Kanal 1).
- **Große Effekt-Ansicht:** am Gerät unten **„Effekte“**, am Handy Reiter **„✦ Effekte“**.
  Pro Kanal eine Zeile: links eine große **MUTE**-Taste, daneben jeder Effekt als große Kachel
  (tippen = an/aus, lang = Regler) und **＋ Effekt**. Mehrere Effekte pro Kanal gleichzeitig.
- **Alle Synths stumm:** eine Taste schaltet alle dazugeschalteten Synths auf einmal stumm –
  und wieder laut.
- **Größere Effekt-Tasten** im Mischer.
- **Update mit Animation:** Beim Update zeigt das Gerät eine große goldene Animation
  (Suchen → Laden → Installieren), am Handy mit den Schritten Laden · Installieren ·
  Neustart · Fertig – danach lädt die Seite von selbst mit der neuen Version.

## Version 2.0 – Live-Modus (so bedienst du ZynSimple jetzt)

### Der Bildschirm am Gerät
- **Links die Kanäle:** Name antippen = Gain & Eingangspegel · Fader ziehen ·
  Effekt **kurz** = an/aus, **lang** = seine Regler · **＋ Effekt** = durchprobieren ·
  M / S / ❄ unten.
- **Rechts die LIVE-Leiste** für den gewählten Kanal (goldener Rahmen) – sie zeigt, was die
  **vier Drehknöpfe** gerade tun:
  1. **Tiefe** – ein Regler für alles: von trocken bis weit & schwebend (Hall + Echos zusammen)
  2.–3. deine **★ Lieblingsregler** (im Effekt-Fenster den Stern antippen) – sonst Hall und Echos
  4. Lautstärke
  Darunter: **❄ Freeze** (tippen = an/aus, halten = nur solange gedrückt), **↯ Echo**
  (halten = Echo-Wurf), **XY-Feld**, **Panik**.
- **Unten:** Seiten ◀ ▶ · **Szenen 1–4** (tippen = laden, lang drücken = speichern) ·
  **↝** Überblenden (hart / 2 / 4 / 8 / 16 Schläge) · **TAP** (Tempo tippen) · **Sperre** · **⋯**
  (Zynthian-Menü, Profi-Mischer, Imres, Handpan, Bühnenbild, Update).

### Die Pads
| Pad | im Live-Mischer |
|---|---|
| **F1–F4** | Effekt 1–4 des gewählten Kanals an/aus · lang = seine Regler · Licht = Effektfarbe |
| **ALT + F1–F4** | Szenen 1–4 (bzw. 5–8 auf dem Bildschirm): tippen = laden, lang = speichern |
| **REC** | ❄ Freeze (antippen = an/aus) · 5 s halten = Aufnahme an/aus |
| **PLAY** | ↯ Echo-Wurf, solange gedrückt |
| **STOP** | Panik: Freeze und Echo-Würfe aus, Echos gezähmt |
| **METRONOM** | Tap-Tempo |
| **◀ ▶** | Kanal wählen · **▲ ▼** Tiefe |
Alle anderen Pads (MENU, MIX, ALT …) machen weiter das Gewohnte.

### Tap-Tempo
**TAP** im Takt tippen (am Gerät auch die Metronom-Taste) – ab dem 2. Tippen läuft das Tempo,
weiteres Tippen verfeinert es. Delays im Kanal schalten dabei automatisch auf „im Takt“.
Hinweis: Schickt die TR-8S ihre Clock an den Zynthian, bestimmt sie das Tempo.

### Szenen
Ein Klangbild speichern (Pegel, Mute, Effekte an/aus, alle Effekt-Regler, Tiefe) und später
mit einem Tipp zurückholen – **weich überblendet** über die eingestellte Zahl Schläge.

### Sperre
Einmal tippen sperrt die Bedienung (gegen versehentliches Verrutschen). Entsperren: **lang drücken**.

### Bühnenbild
Nach **45 Sekunden** ohne Eingabe erscheint eine Animation, die zeigt, was gerade klingt:
Ringe = Hall · Lichtpulse im Takt = Delay · schwingende Linien = Modulation ·
Funken = Textur · Eiskristalle = Freeze · die Glut atmet mit der Lautstärke. Die Pads glimmen mit.
Antippen oder Knopf drehen holt den Mischer zurück (ohne etwas auszulösen).
Zeit ändern: `"idle_seconds": 45` in `zynsimple.json` (0 = nie).

### Am Handy
Oben die Live-Leiste: **Szenen 1–8**, Überblenden, **TAP**, **Panik**. In jedem Kanal:
**TIEFE**-Regler und **XY**, **↯ Echo** (halten) und **❄ Freeze**. Im Effekt-Fenster: **★** legt
einen Regler auf die Live-Knöpfe am Gerät.

## Neu in Version 1.7 – Alles bleibt nach dem Neustart erhalten

- **Sofort gespeichert:** Jede Änderung im einfachen Mischer (Gain, Lautstärke, Mute,
  Effekte, Effekt-Regler, Eingangspegel …) wird **2 Sekunden** nach der letzten Bewegung
  gespeichert – auch beim Schließen eines Regler- oder Effekt-Fensters.
- **Beim Herunterfahren** (Ausschalten über das Menü, Neustart, Update) wird vorher noch
  einmal alles gespeichert.
- **Eingangspegel der Soundkarte** merkt sich ZynSimple extra und stellt sie nach dem
  Start wieder ein – der Zynthian selbst tut das sonst nicht.
- Änderungen in den normalen Zynthian-Menüs werden alle 20 Sekunden mitgespeichert.
- Tipp: Strom einfach ziehen geht – nur Änderungen der letzten 2 Sekunden wären weg.

## Neu in Version 1.6 – Effekte durchprobieren & neues Design

**＋ Effekt – viele Effekte durchschalten**
- Handy: in jedem Kanal **„＋ Effekt“** tippen. Gerät: **„＋ Effekt“** im Kanal (wenn Platz ist)
  oder Kanalnamen antippen → **„＋ Effekte“**.
- Es erscheinen Kacheln nach Gruppen: Hall, Echo, Textur, Bewegung, Farbe, Dynamik
  (am Gerät 9 pro Seite, blättern mit ◀ ▶ oder Drehknopf). Dahinter: **alle** Effekte des Zynthian.
- **Antippen setzt den Effekt sofort in den Kanal** und öffnet direkt seine Regler.
- Wählst du danach einen anderen, **ersetzt** er den letzten Versuch – so schaltest du
  schnell durch, ohne dass sich Effekte stapeln. **✓ Behalten** macht ihn fest; der
  nächste kommt dann dazu. **🗑 Entfernen** (Handy) nimmt ihn wieder raus.

**🎨 Design der ganzen Zynthian-Oberfläche**
- Handy → ⚙ Extras → „Design der Zynthian-Oberfläche“ → **Design übernehmen**.
  Färbt alle Zynthian-Menüs warm im Stil des einfachen Mischers – ohne Blau.
  Optional andere Schrift. **Altes Design zurück** stellt alles wieder her.

## Neu in Version 1.5 – Gain & Eingangspegel (gegen Übersteuern)

- **CLIP-Warnung:** Übersteuert ein Kanal, leuchtet am Handy ein rotes **CLIP**, am Gerät wird
  der Kanalname rot (2,5 Sekunden lang).
- **Gain pro Kanal** (−40 … +40 dB): Handy: **− / +** unter dem Namen, auf den Wert tippen = 0 dB.
  Gerät: **− / +** in der zweiten Zeile (bei Audio-Kanälen) – oder den **Kanalnamen antippen**.
- **Eingangspegel der Soundkarte:** Gerät: Kanalnamen antippen → Knopf 2 und 3.
  Handy: ⚙ Extras → „Eingangspegel der Soundkarte“.

**Was hilft gegen Übersteuern?** Zuerst den **Eingangspegel der Soundkarte** runter – der wirkt,
bevor der Ton digital wird. Leuchtet CLIP trotzdem noch, den **Gain** im Mischer runter.
Steht der Gain schon im Minus und CLIP leuchtet weiter, ist das Mikro-Signal für den Eingang
zu stark (Mikro weiter weg, oder Vorverstärker/Pad am Mikro).

## Neu in Version 1.4 – Updates aus dem Internet

ZynSimple liegt jetzt auf GitHub: **github.com/gansklebrig/zynsimple**.
Hat der Zynthian Internet, holt er neue Versionen selbst:

- **Handy:** ⚙ Extras → **Nach Updates suchen** → **Jetzt installieren**.
  Gibt es eine neue Version, steht oben rechts **„Update 1.x ●“** – antippen genügt.
- **Gerät:** **Menü → „ZynSimple Update“**. Ist eine neue Version da, steht sie unten
  im einfachen Mischer („Update 1.x: Menü“).
- Geprüft wird automatisch kurz nach dem Start und dann alle 6 Stunden. Installiert
  wird **nie von selbst** – erst wenn du tippst (also nie mitten im Auftritt).
- Ohne Internet funktionieren Datei-Upload und USB-Stick wie bisher.

**Neu einrichten auf einem frischen Zynthian** (per SSH, mit Internet):
```
curl -sL https://github.com/gansklebrig/zynsimple/archive/refs/heads/main.tar.gz | tar xz -C /root && bash /root/zynsimple-main/install.sh
```

## Neu in Version 1.3 – Handpan als Effektgerät

- **🪘 Handpan anlegen:** Handy → Reiter **⚙ Extras** (Eingang wählen) oder am Gerät
  **Menü → „Handpan anlegen“** (nimmt Eingang 1, änderbar in `zynsimple.json`:
  `"handpan_inputs": [1, 2]`). Ergebnis: Kanal „Handpan“ mit Low-Cut → Kompressor →
  Delay (im Takt, 1/4 punktiert) → Hall.
- **Effekt-Regler:** Handy: **⚙** neben einem Effekt tippen. Gerät: Effekt-Taste
  **lang drücken** (0,6 s). Die vier Drehknöpfe regeln dann die vier angezeigten Werte,
  SELECT blättert zur nächsten Seite, BACK schließt. Kurz tippen schaltet wie bisher an/aus.
- **♩ Delay im Takt:** im Effekt-Regler eines Delays die Notenlänge wählen (1/4, 1/8 …).
  Das Tempo kommt vom Zynthian – schickt die TR-8S ihre Clock, folgt das Delay ihr.
  Wer die Delay-Zeit von Hand verstellt, schaltet „im Takt“ ab.
- **❄ Freeze:** Taste neben M/S. Hall wird maximal lang, Delay-Echos stehen fast endlos –
  eine schwebende Fläche, über die du weiterspielst. Nochmal tippen = alles wie vorher.
- **🦶 Fußschalter:** ⚙ Extras → Aktion (Freeze, Effekt an/aus, Stumm), Kanal, Modus
  (umschalten oder nur solange gedrückt) → **Lernen** → einmal auf den MIDI-Fußtaster treten.
- **💾 Automatisch speichern:** Alle 20 Sekunden wird geprüft, ob sich etwas geändert hat,
  und dann gespeichert. Beim Einschalten lädt der Zynthian genau diesen Stand – auch
  wenn einfach der Strom gezogen wurde.
- **⬇ Update:** Handy → oben rechts **Update** oder ⚙ Extras → „Datei wählen“.
  Ohne Handy: ZIP auf einen USB-Stick, Stick in den Zynthian, **Menü → „ZynSimple Update“**.

## Neu in Version 1.2 – Imres eingebaut

Ist Imres auf dem Zynthian installiert, gibt es jetzt drei Wege dorthin – ganz ohne Handy:

- **Touchscreen:** goldene Taste **„♫ Imres“** unten im einfachen Mischer
- **Zynthian-Hauptmenü:** Eintrag **„Imres Bühne“** (neben „Einfacher Mischer“)
- **Zurück:** in Imres MENU lang → System → „Zurück zum Zynthian“ – du landest
  wieder im einfachen Mischer

**Eine Fernbedienung für alles** (Plan B, und zum schnellen Aufbauen am Anfang):
`http://zynthian.local:8090` – oben **Mischer** und **♫ Imres**. Im Imres-Reiter
die komplette Imres-Fernbedienung plus drei Knöpfe: Imres-Bühne (Vollbild),
Zusammen mit Zynthian, Nur Zynthian. Direkt öffnen: `http://zynthian.local:8090/#imres`

Hinweis: Während die Imres-Bühne im Vollbild läuft, pausiert die Zynthian-Oberfläche –
dann zeigt der Mischer-Reiter „Zynthian pausiert“, der Imres-Reiter läuft weiter.

## Neu in Version 1.1

- **Tasten-LEDs ohne Blau:** Die 20 Tasten leuchten jetzt in warmem Bernstein
  statt Blau (Lila, Grün, Goldgelb und Rot für die Zustände). Eigene Farben gehen
  in `zynsimple.json`, z. B. `"led_colors": {"default": [150, 45, 0]}`.
  Ausschalten: `"led_recolor": false`.
- **Hauptmenü-Eintrag:** Im Zynthian-Hauptmenü steht oben links
  **„Einfacher Mischer“** – so kommst du ganz ohne Handy hin.
- **Update-Knopf:** In der Handy-/Browser-Ansicht oben rechts **„Update“** tippen,
  neue `zynsimple.zip` auswählen – fertig. Kein SSH mehr nötig.

## Einstellungen

Datei: `/zynthian/zynthian-my-data/zynsimple/zynsimple.json`

```json
{
  "web_enabled": true,      // Handy/Tablet-Ansicht an/aus
  "web_port": 8090,         // Adresse http://zynthian.local:8090
  "pin": "",                // z. B. "1234" – dann fragt das Handy einmal nach der PIN
  "screen_enabled": true,   // Touchscreen-Ansicht an/aus
  "replace_home": true,     // false = Original-Mischer bleibt Startbildschirm
  "strip_min_width": 130    // kleinere Zahl = mehr Kanäle nebeneinander
}
```
(Die Kommentare mit `//` nicht in die Datei schreiben.)

Nach einer Änderung: `systemctl restart zynthian`

**PIN-Tipp für Auftritte:** Wenn der Zynthian in einem fremden WLAN hängt,
setz eine PIN, sonst kann jeder im Netz deinen Mix verändern.

---

## Wenn etwas nicht klappt

- **Zynthian startet nicht mehr richtig?** Notbremse per SSH:
  ```
  touch /zynthian/zynthian-my-data/zynsimple/zynsimple.disabled
  systemctl restart zynthian
  ```
  Wieder einschalten: `bash /zynthian/zynthian-my-data/zynsimple/install.sh`
- **Nach einem großen Zynthian-Update** ist ZynSimple evtl. weg →
  einfach `bash /zynthian/zynthian-my-data/zynsimple/install.sh` erneut ausführen.
- **Meldungen ansehen:** `journalctl -u zynthian -n 200 | grep -i zynsimple`
- **Effekt-Taste grau?** Der Effekt hat keinen Bypass-Schalter, den ZynSimple
  erkennt. Ein-/Ausschalten geht dann nur im Profi-Mischer.
- **Kein Preset-Schalter bei deinen Synths?** Richtig so: Bei Synths, die per
  Audiokabel reinkommen, gibt es im Zynthian kein Preset. Die Presets
  schaltest du am Synth selbst.

## Deinstallieren

```
bash /zynthian/zynthian-my-data/zynsimple/uninstall.sh          # abschalten
bash /zynthian/zynthian-my-data/zynsimple/uninstall.sh --alles  # komplett löschen
```

---

Funktioniert mit ZynthianOS **Oram** und **Vangelis**.
