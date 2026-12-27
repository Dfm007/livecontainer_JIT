#!/usr/bin/env bash
set -euo pipefail

# Packages a LiveContainer 3.8.15 archive + built-in StikDebug 3.3.0 into
# LiveContainer-JIT.ipa. This edition intentionally does NOT embed SideStore:
# no SideStoreApp.framework, no sidestore:// URL scheme, no RefreshAll
# intents, no LiveWidgetExtension. Install/refresh is handled by an external
# SideStore/AltStore or a signing certificate.
#
# Usage: package_edition.sh <archive_path> <output_ipa> <dylibify_bin> <lc_repo_dir> <stikdebug_ipa>

ARCHIVE_PATH="$1"
OUTPUT_IPA="$2"
DYLIBIFY_BIN="$3"
LC_REPO_DIR="$4"
STIKDEBUG_IPA="$5"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

echo "==> Packaging LiveContainer-JIT into $OUTPUT_IPA"
mkdir -p "$WORK_DIR/Payload"
cp -R "$ARCHIVE_PATH/Products/Applications/LiveContainer.app" "$WORK_DIR/Payload/LiveContainer.app"

APP_DIR="$WORK_DIR/Payload/LiveContainer.app"
PLIST="$APP_DIR/Info.plist"

# Stamp LCVersionInfo preserving 3.8.15 base provenance.
GIT_SHORT="$(git -C "$REPO_ROOT" rev-parse --short HEAD 2>/dev/null || echo local)"
VERSION_TAG="Release (3.8.15-jit/5e25b29+${GIT_SHORT})"
/usr/libexec/PlistBuddy -c "Set :LCVersionInfo $VERSION_TAG" "$PLIST" 2>/dev/null || \
  /usr/libexec/PlistBuddy -c "Add :LCVersionInfo string $VERSION_TAG" "$PLIST"

# The stock Info.plist has exactly one CFBundleURLTypes entry (index 0,
# the livecontainer scheme). Drop anything beyond it, then register
# stikdebug:// and stikjit:// at indices 1 and 2. No sidestore scheme is
# registered, so sidestore:// links go to an external SideStore app.
for i in 4 3 2 1; do
  /usr/libexec/PlistBuddy -c "Delete :CFBundleURLTypes:$i" "$PLIST" 2>/dev/null || true
done

# Embed full StikDebug 3.3.0 as StikDebugApp.framework (0 extra App IDs).
echo "==> Embedding StikDebug 3.3.0 as StikDebugApp.framework"
mkdir -p "$WORK_DIR/sd_unpack"
unzip -q "$STIKDEBUG_IPA" -d "$WORK_DIR/sd_unpack"
mv "$WORK_DIR/sd_unpack/Payload/StikDebug.app" "$APP_DIR/Frameworks/StikDebugApp.framework"
# Strip KeepAliveWidget.appex bundled in StikDebug 3.3.0+ to guarantee 0 extra App IDs
rm -rf "$APP_DIR/Frameworks/StikDebugApp.framework/PlugIns"

"$DYLIBIFY_BIN" \
  "$APP_DIR/Frameworks/StikDebugApp.framework/StikDebug" \
  "$APP_DIR/Frameworks/StikDebugApp.framework/StikDebug.dylib"
rm -f "$APP_DIR/Frameworks/StikDebugApp.framework/StikDebug"
mv "$APP_DIR/Frameworks/StikDebugApp.framework/StikDebug.dylib" \
   "$APP_DIR/Frameworks/StikDebugApp.framework/StikDebug"
ldid -S"" "$APP_DIR/Frameworks/StikDebugApp.framework/StikDebug"
cp "$LC_REPO_DIR/.github/stikdebug/LCAppInfo.plist" "$APP_DIR/Frameworks/StikDebugApp.framework/"

STIKDEBUG_DIR="$APP_DIR/Frameworks/StikDebugApp.framework"
for strings_file in "$REPO_ROOT/StikDebugPatches/"*/Localizable.strings; do
  locale="$(basename "$(dirname "$strings_file")")"
  mkdir -p "$STIKDEBUG_DIR/$locale.lproj"
  plutil -lint "$strings_file"
  plutil -convert binary1 -o "$STIKDEBUG_DIR/$locale.lproj/Localizable.strings" "$strings_file"
done

# Register stikdebug:// and stikjit:// URL schemes on host LiveContainer so
# external apps can invoke the built-in StikDebug directly.
/usr/libexec/PlistBuddy -c "Add :CFBundleURLTypes:1 dict" "$PLIST"
/usr/libexec/PlistBuddy -c "Add :CFBundleURLTypes:1:CFBundleURLName string com.kdt.livecontainer.stikdebugurlscheme" "$PLIST"
/usr/libexec/PlistBuddy -c "Add :CFBundleURLTypes:1:CFBundleURLSchemes array" "$PLIST"
/usr/libexec/PlistBuddy -c "Add :CFBundleURLTypes:1:CFBundleURLSchemes:0 string stikdebug" "$PLIST"
/usr/libexec/PlistBuddy -c "Add :CFBundleURLTypes:2 dict" "$PLIST"
/usr/libexec/PlistBuddy -c "Add :CFBundleURLTypes:2:CFBundleURLName string com.kdt.livecontainer.stikjiturlscheme" "$PLIST"
/usr/libexec/PlistBuddy -c "Add :CFBundleURLTypes:2:CFBundleURLSchemes array" "$PLIST"
/usr/libexec/PlistBuddy -c "Add :CFBundleURLTypes:2:CFBundleURLSchemes:0 string stikjit" "$PLIST"

# Embed Official Offline DDI (Cryptex for iOS 26.4+/27 & Personalized for iOS 17.4-26.3).
if [ -n "${BUNDLED_DDI_DIR:-}" ] && [ -d "$BUNDLED_DDI_DIR" ]; then
  echo "==> Embedding Offline BundledDDI (Cryptex + Personalized)"
  rm -rf "$APP_DIR/BundledDDI"
  mkdir -p "$APP_DIR/BundledDDI"
  cp -R "$BUNDLED_DDI_DIR/Xcode_iOS_DDI_Cryptex" "$APP_DIR/BundledDDI/Xcode_iOS_DDI_Cryptex"
  cp -R "$BUNDLED_DDI_DIR/Xcode_iOS_DDI_Personalized" "$APP_DIR/BundledDDI/Xcode_iOS_DDI_Personalized"
else
  echo "ERROR: BUNDLED_DDI_DIR is required" >&2
  exit 1
fi

# Package final IPA.
mkdir -p "$(dirname "$OUTPUT_IPA")"
ABS_OUT="$(cd "$(dirname "$OUTPUT_IPA")" && pwd)/$(basename "$OUTPUT_IPA")"
rm -f "$ABS_OUT"
(cd "$WORK_DIR" && zip -qr "$ABS_OUT" Payload -x "._*" -x ".DS_Store" -x "__MACOSX")
echo "==> Created $ABS_OUT ($(du -h "$ABS_OUT" | awk '{print $1}'))"
