#!/bin/bash
# Sestaví balíčky Časová osa: tar.gz + DEB (+ RPM a Arch/Manjaro, pokud jsou k dispozici nástroje)
set -e
cd "$(dirname "$0")"
VER=$(python3 -c "import re;print(re.search(r'VERSION = \"([^\"]+)\"', open('casova_osa_app/config.py').read()).group(1))")
DIST="$PWD/dist"; rm -rf "$DIST"; mkdir -p "$DIST"
echo "== Časová osa $VER =="

TMP=$(mktemp -d)
mkdir "$TMP/casova-osa-$VER"
cp -r casova-osa.py casova_osa_app data packaging README.md CHANGELOG.md LICENSE install.sh uninstall.sh "$TMP/casova-osa-$VER/"
find "$TMP" -name "__pycache__" -type d -prune -exec rm -rf {} +
tar -C "$TMP" -czf "$DIST/casova-osa-$VER.tar.gz" "casova-osa-$VER"
echo "✔ $DIST/casova-osa-$VER.tar.gz"

# DEB
if command -v dpkg-deb >/dev/null; then
  R="$TMP/deb"; mkdir -p "$R/DEBIAN"
  bash packaging/install-files.sh "$R"
  sed "s/@VERSION@/$VER/" packaging/debian/control.in > "$R/DEBIAN/control"
  install -m 0755 packaging/debian/postinst packaging/debian/prerm "$R/DEBIAN/"
  dpkg-deb --root-owner-group --build "$R" "$DIST/casova-osa_${VER}_all.deb" >/dev/null
  echo "✔ $DIST/casova-osa_${VER}_all.deb"
fi

# RPM (Fedora, openSUSE…)
if command -v rpmbuild >/dev/null; then
  RB="$TMP/rpmbuild"; mkdir -p "$RB"/{SOURCES,SPECS,BUILD,RPMS,SRPMS}
  cp "$DIST/casova-osa-$VER.tar.gz" "$RB/SOURCES/"
  sed "s/^Version:.*/Version:        $VER/" packaging/casova-osa.spec > "$RB/SPECS/casova-osa.spec"
  rpmbuild --define "_topdir $RB" -bb "$RB/SPECS/casova-osa.spec" >/dev/null
  cp "$RB"/RPMS/noarch/*.rpm "$DIST/"
  echo "✔ RPM: $(ls "$DIST"/*.rpm)"
fi

# Arch / Manjaro
if command -v makepkg >/dev/null && [ "$(id -u)" -ne 0 ]; then
  A="$TMP/arch"; mkdir -p "$A"
  sed "s/^pkgver=.*/pkgver=$VER/" packaging/PKGBUILD > "$A/PKGBUILD"
  cp "$DIST/casova-osa-$VER.tar.gz" "$A/"
  (cd "$A" && makepkg -f --nodeps >/dev/null)
  cp "$A"/*.pkg.tar.zst "$DIST/"
  echo "✔ Arch/Manjaro: $(ls "$DIST"/*.pkg.tar.zst)"
fi
rm -rf "$TMP"
echo "Hotovo → $DIST"
