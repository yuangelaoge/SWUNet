#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
VERSION="${1:-v1.0.0}"
OUT_DIR="${SCRIPT_DIR}/dist"
APP_BUNDLE="${OUT_DIR}/SWUNet.app"

rm -rf "${OUT_DIR}"
mkdir -p "${APP_BUNDLE}/Contents/MacOS" "${APP_BUNDLE}/Contents/Resources"

cp "${SCRIPT_DIR}/Info.plist" "${APP_BUNDLE}/Contents/Info.plist"
cp "${SCRIPT_DIR}/AppIcon.icns" "${APP_BUNDLE}/Contents/Resources/AppIcon.icns"
cp "${SCRIPT_DIR}/swunet.py" "${APP_BUNDLE}/Contents/Resources/swunet.py"
chmod +x "${APP_BUNDLE}/Contents/Resources/swunet.py"

echo "[1/4] 编译 SWUNet.app..."
swiftc -O -target arm64-apple-macos12.0 -framework Cocoa -framework Network \
    "${SCRIPT_DIR}/SWUNetMenuBar.swift" -o "${OUT_DIR}/SWUNet_arm64"

ARCH_LABEL="arm64"
if swiftc -O -target x86_64-apple-macos12.0 -framework Cocoa -framework Network \
    "${SCRIPT_DIR}/SWUNetMenuBar.swift" -o "${OUT_DIR}/SWUNet_x86_64" 2>/dev/null; then
    lipo -create -output "${APP_BUNDLE}/Contents/MacOS/SWUNet" \
        "${OUT_DIR}/SWUNet_arm64" "${OUT_DIR}/SWUNet_x86_64"
    ARCH_LABEL="Universal"
else
    cp "${OUT_DIR}/SWUNet_arm64" "${APP_BUNDLE}/Contents/MacOS/SWUNet"
fi
rm -f "${OUT_DIR}/SWUNet_arm64" "${OUT_DIR}/SWUNet_x86_64"
chmod +x "${APP_BUNDLE}/Contents/MacOS/SWUNet"

echo "[2/4] Ad-hoc 签名..."
xattr -cr "${APP_BUNDLE}" 2>/dev/null || true
codesign --force --deep --sign - "${APP_BUNDLE}"
codesign --verify --deep --strict "${APP_BUNDLE}"

echo "[3/4] 打包 ZIP..."
ZIP_PATH="${OUT_DIR}/SWUNet-${VERSION}-macOS-${ARCH_LABEL}.zip"
ditto -c -k --sequesterRsrc --keepParent "${APP_BUNDLE}" "${ZIP_PATH}"

echo "[4/4] 打包 DMG..."
DMG_STAGE="${OUT_DIR}/dmg_stage"
DMG_PATH="${OUT_DIR}/SWUNet-${VERSION}-macOS-${ARCH_LABEL}.dmg"
mkdir -p "${DMG_STAGE}"
cp -R "${APP_BUNDLE}" "${DMG_STAGE}/"
ln -s /Applications "${DMG_STAGE}/Applications"
hdiutil create -volname "SWUNet ${VERSION}" -srcfolder "${DMG_STAGE}" -ov -format UDZO "${DMG_PATH}" >/dev/null
rm -rf "${DMG_STAGE}"

echo "构建完成："
ls -lh "${ZIP_PATH}" "${DMG_PATH}"
