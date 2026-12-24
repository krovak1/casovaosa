#!/bin/bash
[ "$(id -u)" -eq 0 ] || { echo "Spusťte jako root"; exit 1; }
rm -rf /usr/share/casova-osa /usr/bin/casova-osa /usr/share/applications/casova-osa.desktop /usr/share/icons/hicolor/scalable/apps/casova-osa.svg
echo "Odinstalováno. Vaše data zůstala v ~/.local/share/casova-osa."
