#!/usr/bin/env bash
# Wraps a packaged FaceGate-linux-x64 folder into a .deb with a menu icon.
# Usage: bash bundle/build-deb.sh <app dir> <version> <AllInOne|Standalone>
set -euo pipefail
APP="$1"; VERSION="$2"; EDITION="$3"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PKG="$(echo "facegate-$EDITION" | tr '[:upper:]' '[:lower:]')"
STAGE="${TMPDIR:-/tmp}/facegate-deb-$EDITION"
rm -rf "$STAGE"
mkdir -p "$STAGE/DEBIAN" "$STAGE/opt/facegate" "$STAGE/usr/share/applications" "$STAGE/usr/bin" "$STAGE/etc/xdg/autostart"
cp -r "$APP"/. "$STAGE/opt/facegate/"
rm -f "$STAGE/opt/facegate/install.sh"
SIZE=$(du -sk "$STAGE/opt" | cut -f1)
cat > "$STAGE/DEBIAN/control" <<EOF
Package: $PKG
Version: $VERSION
Section: misc
Priority: optional
Architecture: amd64
Maintainer: ConnextED <support@connexted.app>
Installed-Size: $SIZE
Depends: libgtk-3-0, libnss3, libasound2 | libasound2t64
Description: FaceGate $EDITION - school face attendance kiosk
 Face recognition attendance kiosk with offline runtime and models.
EOF
cat > "$STAGE/usr/bin/facegate" <<'EOF'
#!/bin/sh
exec /opt/facegate/FaceGate --no-sandbox "$@"
EOF
chmod 755 "$STAGE/usr/bin/facegate"
DESKTOP="[Desktop Entry]
Type=Application
Name=FaceGate
Comment=FaceGate $EDITION
Exec=/usr/bin/facegate
Icon=/opt/facegate/resources/app/public/favicon.ico
Terminal=false
Categories=Education;Office;"
echo "$DESKTOP" > "$STAGE/usr/share/applications/facegate.desktop"
echo "$DESKTOP" > "$STAGE/etc/xdg/autostart/facegate.desktop"
mkdir -p "$ROOT/bundle/dist"
OUTFILE="$ROOT/bundle/dist/FaceGate-$EDITION-linux-amd64.deb"
dpkg-deb --build --root-owner-group "$STAGE" "$OUTFILE"
echo "done -> $OUTFILE"
