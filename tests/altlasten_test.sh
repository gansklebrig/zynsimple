#!/bin/bash
# Prüft dj/altlasten.sh in einem Übungs-Ordner: Reste alter Versionen verschwinden, alles Aktuelle bleibt.
HIER="$(cd "$(dirname "$0")/.." && pwd)"
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT
FEHLER=0
pruef() { if eval "$2"; then echo "ok   $1"; else echo "FEHLER $1"; FEHLER=1; fi; }
D="$W/zynthian/zynthian-my-data/zynsimple"; DJ="$W/zynthian/zynthian-my-data/dj"
mkdir -p "$D/dj" "$D/.vorher" "$D/.vorher.neu" "$DJ/.mixxx/controllers" "$W/etc/systemd/system" "$W/tmp/zs" "$W/tmp/zs-update-neu" \
         "$W/usr/lib/python3.11/site-packages" "$W/venv/site-packages"
touch "$W/etc/systemd/system/imres-hintergrund.service" "$W/etc/systemd/system/imres-buehne.service" "$W/etc/systemd/system/zynsimple-spiel.service" "$W/etc/systemd/system/zynsimple-dj.service" \
      "$DJ/.mixxx/controllers/Zynthian-V5-ZynSimple-Hybrid.midi.xml" "$DJ/.mixxx/controllers/Zynthian-V5-ZynSimple.midi.xml" \
      "$DJ/.mixxx/controllers/ZynSimple-DDJ-PadFX.js" "$DJ/.mixxx/.soundconfig.hybrid" "$DJ/.asoundrc.hybrid" "$DJ/.asoundrc" \
      "$DJ/.mixxx/soundconfig.xml" "$W/usr/lib/python3.11/site-packages/zynsimple.pth" "$W/venv/site-packages/zynsimple.pth"
touch -d "3 hours ago" "$W/tmp/zs"
mkdir -p "$W/etc/systemd/system/zynthian.service.wants"
touch "$W/etc/systemd/system/imres-knopf.service" "$W/etc/systemd/system/zynsimple-knopf.service" \
      "$W/etc/systemd/system/zynthian.service.wants/imres-knopf.service" "$DJ/.skin-kaputt"
ZS_WURZEL="$W" ZS_PTH="$W/venv/site-packages/zynsimple.pth" bash "$HIER/dj/altlasten.sh" "$D" > "$W/aus.txt" 2>&1
pruef "läuft ohne Fehler durch" "[ $? -eq 0 ]"
pruef "alter Bard-Hero-Dienst weg" "[ ! -e '$W/etc/systemd/system/zynsimple-spiel.service' ]"
pruef "Bühne-im-Hintergrund-Dienst weg, Bühne bleibt" "[ ! -e '$W/etc/systemd/system/imres-hintergrund.service' ] && [ -e '$W/etc/systemd/system/imres-buehne.service' ]"
pruef "alter ♫-Knopf von Barden Beats weg, ♪-Knopf bleibt" "[ ! -e '$W/etc/systemd/system/imres-knopf.service' ] && [ ! -e '$W/etc/systemd/system/zynthian.service.wants/imres-knopf.service' ] && [ -e '$W/etc/systemd/system/zynsimple-knopf.service' ]"
pruef "dauerhafte LateNight-Merkdatei weg" "[ ! -e '$DJ/.skin-kaputt' ]"
pruef "DJ-Dienst bleibt" "[ -e '$W/etc/systemd/system/zynsimple-dj.service' ]"
pruef "Hybrid-Belegung weg" "[ ! -e '$DJ/.mixxx/controllers/Zynthian-V5-ZynSimple-Hybrid.midi.xml' ]"
pruef "aktuelle Belegung bleibt" "[ -e '$DJ/.mixxx/controllers/Zynthian-V5-ZynSimple.midi.xml' ] && [ -e '$DJ/.mixxx/controllers/ZynSimple-DDJ-PadFX.js' ]"
pruef "Hybrid-Tonkonfiguration weg" "[ ! -e '$DJ/.mixxx/.soundconfig.hybrid' ] && [ ! -e '$DJ/.asoundrc.hybrid' ]"
pruef "aktuelle Tonkonfiguration bleibt" "[ -e '$DJ/.asoundrc' ] && [ -e '$DJ/.mixxx/soundconfig.xml' ]"
pruef "halbe Sicherung weg, vorige Version bleibt" "[ ! -e '$D/.vorher.neu' ] && [ -d '$D/.vorher' ]"
pruef "alter Entpack-Ordner weg, frischer bleibt" "[ ! -e '$W/tmp/zs' ] && [ -d '$W/tmp/zs-update-neu' ]"
pruef "doppelte Startdatei weg, richtige bleibt" "[ ! -e '$W/usr/lib/python3.11/site-packages/zynsimple.pth' ] && [ -e '$W/venv/site-packages/zynsimple.pth' ]"
# zweiter Lauf: nichts mehr zu tun, nichts geht kaputt
ZS_WURZEL="$W" ZS_PTH="$W/venv/site-packages/zynsimple.pth" bash "$HIER/dj/altlasten.sh" "$D" > "$W/aus2.txt" 2>&1
pruef "zweiter Lauf meldet nichts" "[ ! -s '$W/aus2.txt' ]"
# Bard Hero noch eingebaut (ganz alte Version)? Dann bleibt der Dienst.
mkdir -p "$D/spiel"; touch "$W/etc/systemd/system/zynsimple-spiel.service"
ZS_WURZEL="$W" bash "$HIER/dj/altlasten.sh" "$D" >/dev/null 2>&1
pruef "Dienst bleibt, solange spiel/ da ist" "[ -e '$W/etc/systemd/system/zynsimple-spiel.service' ]"
[ $FEHLER -eq 0 ] && echo "Altlasten-Test: alles in Ordnung" || { cat "$W/aus.txt"; exit 1; }
