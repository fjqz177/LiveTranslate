#!/usr/bin/env bash
# macOS packaging (plan §4.9): onedir -> codesign (optional identity) ->
# DMG -> notarize + staple (secrets-gated). Runs on macos-14 runners.
# Honest annotation: real signing/notarization requires the Apple secrets
# (APPLE_SIGN_IDENTITY / APPLE_API_KEY_*); without them the DMG is unsigned
# and Gatekeeper will warn — fine for CI smoke, not for release.
set -euo pipefail
cd "$(dirname "$0")/.."

VERSION="${VERSION:-0.1.0}"
VERSION="${VERSION#v}"  # align with the Windows leg (release.yml strips the tag's v prefix)

uv run pyinstaller packaging/livetranslate.spec --noconfirm

APP_BUNDLE="dist/LiveTranslate"
IDENTITY="${APPLE_SIGN_IDENTITY:-}"
if [ -n "$IDENTITY" ]; then
  codesign --deep --force --options runtime --sign "$IDENTITY" "$APP_BUNDLE"
fi

DMG="dist/LiveTranslate-${VERSION}-macos.dmg"
hdiutil create -volname "LiveTranslate" -srcfolder "$APP_BUNDLE" -ov -format UDZO "$DMG"

if [ -n "${APPLE_API_KEY_ID:-}" ]; then
  if [ -n "$IDENTITY" ]; then
    codesign --deep --force --options runtime --sign "$IDENTITY" "$DMG"
  fi
  xcrun notarytool submit "$DMG" --wait --key-id "$APPLE_API_KEY_ID" \
    --issuer "$APPLE_API_KEY_ISSUER" --key-path "$APPLE_API_KEY_PATH"
  xcrun stapler staple "$DMG"
fi

shasum -a 256 "$DMG" > "$DMG.sha256"
echo "built $DMG"

