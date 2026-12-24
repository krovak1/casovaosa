#!/bin/bash
# Nainstaluje soubory Časové osy do DESTDIR (používají ho DEB, RPM, Arch i install.sh)
set -e
SRC="$(cd "$(dirname "$0")/.." && pwd)"
D="${1:-}"
install -d "$D/usr/share/casova-osa" "$D/usr/bin"
cp -r "$SRC/casova_osa_app" "$D/usr/share/casova-osa/"
find "$D/usr/share/casova-osa" -name "__pycache__" -type d -prune -exec rm -rf {} +
install -m 0755 "$SRC/casova-osa.py" "$D/usr/share/casova-osa/casova-osa.py"
install -m 0755 "$SRC/data/casova-osa.sh" "$D/usr/bin/casova-osa"
install -Dm 0644 "$SRC/data/casova-osa.desktop" "$D/usr/share/applications/casova-osa.desktop"
install -Dm 0644 "$SRC/casova_osa_app/web/icon.svg" "$D/usr/share/icons/hicolor/scalable/apps/casova-osa.svg"
