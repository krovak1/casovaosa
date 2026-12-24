#!/bin/bash
set -e
[ "$(id -u)" -eq 0 ] || { echo "Spusťte jako root (sudo ./install.sh)"; exit 1; }
bash "$(dirname "$0")/packaging/install-files.sh" ""
gtk-update-icon-cache -q /usr/share/icons/hicolor 2>/dev/null || true
update-desktop-database -q 2>/dev/null || true
echo "Časová osa nainstalován. Spusťte: casova-osa"
