#!/bin/bash
# Copyright (C) 2026 Codancre (@itswinancher) · SPDX-License-Identifier: GPL-3.0-or-later
# Reconstruit « Décalque.app ». Usage : construire.sh [chemin de l'app]
set -euo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"; APP="${1:-$HOME/Applications/Décalque.app}"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
B="$T/Décalque.app/Contents"; mkdir -p "$B/MacOS" "$B/Resources"
swiftc -O ${OPTIONS:-} -swift-version 5 -parse-as-library -target arm64-apple-macosx15.0 "$ICI"/*.swift -o "$B/MacOS/Decalque"
cp -R "$ICI/logo.icns" "$ICI/en.lproj" "$ICI/fr.lproj" "$ICI/../LICENSE" "$ICI/../CREDITS.md" "$B/Resources/"
cat > "$B/Info.plist" <<'P'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>io.github.codancre.decalque</string>
<key>CFBundleName</key><string>Décalque</string>
<key>CFBundleExecutable</key><string>Decalque</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>3.0</string>
<key>CFBundleVersion</key><string>3</string>
<key>CFBundleIconFile</key><string>logo</string>
<key>CFBundleDevelopmentRegion</key><string>fr</string>
<key>CFBundleLocalizations</key><array><string>fr</string><string>en</string></array>
<key>LSMinimumSystemVersion</key><string>15.0</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSDocumentsFolderUsageDescription</key><string>Pour lire tes documents et ranger le résultat à côté.</string>
<key>NSDesktopFolderUsageDescription</key><string>Pour lire tes documents et ranger le résultat à côté.</string>
<key>NSDownloadsFolderUsageDescription</key><string>Pour lire tes documents et ranger le résultat à côté.</string>
<key>CFBundleDocumentTypes</key><array><dict>
<key>CFBundleTypeName</key><string>Document à lire</string>
<key>CFBundleTypeRole</key><string>Viewer</string>
<key>LSHandlerRank</key><string>None</string>
<key>LSItemContentTypes</key><array><string>com.adobe.pdf</string><string>public.image</string></array>
</dict></array>
</dict></plist>
P
plutil -lint -s "$B/Info.plist"
codesign --force --sign - "$T/Décalque.app"
rm -rf "$APP"; mv "$T/Décalque.app" "$APP"; echo "Construite : $APP"
