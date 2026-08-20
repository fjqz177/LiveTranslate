#!/usr/bin/env bash
# Linux packaging (plan §4.9): onedir -> AppImage (with zsync update info)
# -> deb/rpm via fpm. Runs on ubuntu-22.04 runners.
# Honest annotation: appimagetool + fpm run in CI; update application via
# AppImageUpdate/zsync requires a real AppImageUpdate install to verify.
set -euo pipefail
cd "$(dirname "$0")/.."

VERSION="${VERSION:-0.1.0}"
VERSION="${VERSION#v}"  # align with the Windows leg (release.yml strips the tag's v prefix)

uv run pyinstaller packaging/livetranslate.spec --noconfirm

# --- AppImage ---
APPDIR="dist/appimage/AppDir"
rm -rf "$APPDIR"
mkdir -p "$APPDIR"
cp -r dist/LiveTranslate/. "$APPDIR/"
cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/LiveTranslate" "$@"
EOF
chmod +x "$APPDIR/AppRun"
cp assets/icons/app_256.png "$APPDIR/livetranslate.png"
cat > "$APPDIR/livetranslate.desktop" <<'EOF'
[Desktop Entry]
Name=LiveTranslate
Exec=LiveTranslate
Icon=livetranslate
Type=Application
Categories=AudioVideo;Utility;
EOF

TOOL="$(command -v appimagetool || true)"
if [ -z "$TOOL" ]; then
  wget -q https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage -O /tmp/appimagetool
  chmod +x /tmp/appimagetool
  TOOL=/tmp/appimagetool
fi
cd dist/appimage
ARCH=x86_64 "$TOOL" AppDir "../LiveTranslate-${VERSION}-x86_64.AppImage" \
  --updateinformation "gh-releases-zsync|fjqz177|LiveTranslate|latest|LiveTranslate-*x86_64.AppImage.zsync"
cd ../..

# --- deb / rpm (fpm) ---
if ! command -v fpm >/dev/null; then
  gem install --no-document fpm
fi
rm -rf dist/pkg
mkdir -p dist/pkg/usr/bin dist/pkg/usr/lib/livetranslate
cp -r dist/LiveTranslate/. dist/pkg/usr/lib/livetranslate/
ln -s ../lib/livetranslate/LiveTranslate dist/pkg/usr/bin/livetranslate
fpm -s dir -t deb -n livetranslate -v "$VERSION" -C dist/pkg usr
fpm -s dir -t rpm -n livetranslate -v "$VERSION" -C dist/pkg usr

echo "built dist/LiveTranslate-${VERSION}-x86_64.AppImage and deb/rpm"

