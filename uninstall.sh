#!/bin/bash
# ZynSimple – Entfernen. Der Zynthian-Code selbst wurde nie verändert.
DEST="${ZS_DIR:-/zynthian/zynthian-my-data/zynsimple}"

echo "== ZynSimple wird entfernt =="
for PY in /zynthian/venv/bin/python3 python3 python3.11 python3.12 python3.13; do
    command -v "$PY" >/dev/null 2>&1 || [ -x "$PY" ] || continue
    SITE=$("$PY" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])' 2>/dev/null) || continue
    if [ -f "$SITE/zynsimple.pth" ]; then
        rm -f "$SITE/zynsimple.pth" && echo "Entfernt: $SITE/zynsimple.pth"
    fi
done

# Stem-Dienst entfernen (das Werkzeug unter /opt/zynsimple-stems und Mixxx 2.6 unter /opt/mixxx-2.6 bleiben;
# mit „rm -rf /opt/zynsimple-stems /opt/mixxx-2.6“ lassen sie sich von Hand löschen)
if [ -f /etc/systemd/system/zynsimple-analyse.service ]; then
    systemctl disable --now zynsimple-analyse 2>/dev/null
    rm -f /etc/systemd/system/zynsimple-analyse.service
fi
if [ -f /etc/systemd/system/zynsimple-stems.service ]; then
    systemctl disable --now zynsimple-stems 2>/dev/null
    rm -f /etc/systemd/system/zynsimple-stems.service
fi

# DJ-Pult entfernen (Mixxx selbst bleibt installiert: sudo apt remove mixxx)
if [ -f /etc/systemd/system/zynsimple-dj.service ]; then
    systemctl stop zynsimple-dj 2>/dev/null
    rm -f /etc/systemd/system/zynsimple-dj.service /usr/local/bin/zynsimple-dj /etc/samba/zynsimple-dj.conf
    rm -rf /usr/share/mixxx/skins/ZynSimple-Glut
    sed -i '/zynsimple-dj.conf/d' /etc/samba/smb.conf 2>/dev/null
    systemctl daemon-reload 2>/dev/null
    echo "DJ-Pult entfernt"
fi

# Alte, in ZynSimple eingebaute Bard-Hero-Fassung entfernen (die eigene App hat ihr eigenes uninstall.sh)
if [ -f /etc/systemd/system/zynsimple-spiel.service ]; then
    systemctl stop zynsimple-spiel 2>/dev/null
    rm -f /etc/systemd/system/zynsimple-spiel.service /usr/local/bin/bard-hero
    systemctl daemon-reload 2>/dev/null
    echo "Bard Hero entfernt"
fi

if [ "$1" == "--alles" ]; then
    rm -rf "$DEST" && echo "Ordner $DEST gelöscht"
else
    echo "Der Ordner $DEST bleibt (mit '--alles' wird auch er gelöscht)."
fi

if command -v systemctl >/dev/null && systemctl list-units --type=service 2>/dev/null | grep -q zynthian.service; then
    systemctl restart zynthian
fi
echo "Fertig."
systemctl disable --now zynsimple-wache.service >/dev/null 2>&1; rm -f /etc/systemd/system/zynsimple-wache.service
systemctl disable --now zynsimple-zentrale.service >/dev/null 2>&1; rm -f /etc/systemd/system/zynsimple-zentrale.service
systemctl disable zynsimple-leistung.service >/dev/null 2>&1; rm -f /etc/systemd/system/zynsimple-leistung.service /etc/NetworkManager/conf.d/zynsimple-wlan.conf
systemctl disable --now zynsimple-knopf.service >/dev/null 2>&1; rm -f /etc/systemd/system/zynsimple-knopf.service
# Startbild des Zynthian zurück (Gans → Original)
for B in /zynthian/config/img/fb_zynthian_boot.jpg /zynthian/config/img/fb_zynthian_error.jpg; do
    [ -f "$B.zynthian" ] && mv -f "$B.zynthian" "$B"
done
# Lade-Animation zurück (nur wenn sie umgestellt war)
if [ -d /usr/share/plymouth/themes/zynloganim.zynthian ]; then
    bash "$(dirname "$0")/zynsimple/plymouth-gans.sh" aus || true
fi
