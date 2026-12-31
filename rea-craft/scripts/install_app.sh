#!/bin/sh
# Build the desktop app and install it as /Applications/Blood REA Craft.app.
# dist/ is left alone: the weekly upstream agent runs from there.
set -eu
cd "$(dirname "$0")/.."
BLOOD=${BLOOD:-$HOME/Projects/ruddir-blood/lab/toolchains/blood-0.0.26/blood}
DEST="/Applications/Blood REA Craft.app"
work=$(mktemp -d)
app="$work/Blood REA Craft.app"
cp -R dist/blood-rea-craft.app "$app"
rm -rf "$app/Contents/Library" "$app/Contents/_CodeSignature"
cp -R dist/blood-rea-craft.app/Contents/Library "$app/Contents/Library"
"$BLOOD" build desktop.main -o "$app/Contents/MacOS/blood-rea-craft"
mkdir "$work/AppIcon.iconset"
swift packaging/icon.swift "$work/icon.png"
for s in 16 32 128 256 512; do
  sips -z $s $s "$work/icon.png" --out "$work/AppIcon.iconset/icon_${s}x${s}.png" >/dev/null
  sips -z $((s * 2)) $((s * 2)) "$work/icon.png" --out "$work/AppIcon.iconset/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$work/AppIcon.iconset" -o "$app/Contents/Resources/AppIcon.icns"
plist="$app/Contents/Info.plist"
plutil -replace CFBundleName -string "Blood REA Craft" "$plist"
plutil -replace CFBundleDisplayName -string "Blood REA Craft" "$plist"
plutil -replace CFBundleIconFile -string AppIcon "$plist"
plutil -replace LSApplicationCategoryType -string public.app-category.developer-tools "$plist"
identity=$(security find-identity -v -p codesigning | sed -n 's/.*"\(Developer ID Application:[^"]*\)".*/\1/p' | head -1)
codesign --force --sign "${identity:--}" "$app/Contents/Resources/blood-rea-craft-upstream-helper"
codesign --force --sign "${identity:--}" "$app"
codesign --verify --deep --strict "$app"
if [ -e "$DEST" ]; then mv "$DEST" "$work/previous.app"; fi
mv "$app" "$DEST"
echo "installed $DEST (previous copy, if any: $work/previous.app)"
