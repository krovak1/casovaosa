#!/bin/bash
# Spustí Časovou osu přímo z této složky, bez instalace.
cd "$(dirname "$0")"
if ! python3 -c "import PyQt6.QtWebEngineWidgets, PyQt6.QtSvg" 2>/dev/null; then
  echo "Chybí PyQt6 WebEngine, doinstaluji ho…"
  if command -v dnf >/dev/null; then sudo dnf install -y python3-pyqt6 python3-pyqt6-webengine qt6-qtsvg
  elif command -v apt >/dev/null; then sudo apt install -y python3-pyqt6 python3-pyqt6.qtwebengine python3-pyqt6.qtsvg
  elif command -v pacman >/dev/null; then sudo pacman -S --needed python-pyqt6 python-pyqt6-webengine qt6-svg
  else echo "Nainstalujte PyQt6 a PyQt6-WebEngine ručně."; exit 1; fi
fi
exec python3 casova-osa.py "$@"
