#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
DIST_DIR="${REPO_ROOT}/dist"
APP_DIR="${DIST_DIR}/GEM.app"
DMG_PATH="${DIST_DIR}/GEM-LLM-Research-Dashboard-macOS-Universal.dmg"

mkdir -p "${DIST_DIR}"
rm -rf "${APP_DIR}" "${DIST_DIR}/dmg_stage" "${DMG_PATH}"

cd "${SCRIPT_DIR}"

echo "[macos-native] Building Universal Swift binary (arm64 + x86_64)..."
if swift build -c release --arch arm64 --arch x86_64; then
    BIN_PATH="$(swift build -c release --arch arm64 --arch x86_64 --show-bin-path)/GEM"
else
    echo "[macos-native] Universal build unavailable on runner; building host architecture..."
    swift build -c release
    BIN_PATH="$(swift build -c release --show-bin-path)/GEM"
fi

echo "[macos-native] Running live native --self-test..."
"${BIN_PATH}" --self-test

echo "[macos-native] Assembling GEM.app bundle..."
mkdir -p "${APP_DIR}/Contents/MacOS" "${APP_DIR}/Contents/Resources"
cp "${BIN_PATH}" "${APP_DIR}/Contents/MacOS/GEM"
chmod +x "${APP_DIR}/Contents/MacOS/GEM"

cp "${REPO_ROOT}/src/caustic/icons/gem-icon.icns" "${APP_DIR}/Contents/Resources/gem-icon.icns"
cp -R "${REPO_ROOT}/benchmarks" "${APP_DIR}/Contents/Resources/benchmarks"
cp -R "${REPO_ROOT}/proofs" "${APP_DIR}/Contents/Resources/proofs"
for f in LICENSE NOTICE INSTALL_PROMPT.md README.md; do
    if [ -f "${REPO_ROOT}/${f}" ]; then
        cp "${REPO_ROOT}/${f}" "${APP_DIR}/Contents/Resources/${f}"
    fi
done

cat > "${APP_DIR}/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleDevelopmentRegion</key>
    <string>en</string>
    <key>CFBundleExecutable</key>
    <string>GEM</string>
    <key>CFBundleIconFile</key>
    <string>gem-icon</string>
    <key>CFBundleIdentifier</key>
    <string>com.nuclide.gem</string>
    <key>CFBundleInfoDictionaryVersion</key>
    <string>6.0</string>
    <key>CFBundleName</key>
    <string>GEM</string>
    <key>CFBundleDisplayName</key>
    <string>GEM: LLM Research Dashboard</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleShortVersionString</key>
    <string>2.0.0</string>
    <key>CFBundleVersion</key>
    <string>2.0.0</string>
    <key>LSMinimumSystemVersion</key>
    <string>13.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
</dict>
</plist>
PLIST

# Ad-hoc sign so macOS Apple Silicon allows local execution cleanly
if command -v codesign >/dev/null 2>&1; then
    codesign --force --deep --sign - "${APP_DIR}" || true
fi

echo "[macos-native] Creating DMG..."
mkdir -p "${DIST_DIR}/dmg_stage"
cp -R "${APP_DIR}" "${DIST_DIR}/dmg_stage/GEM.app"
ln -s /Applications "${DIST_DIR}/dmg_stage/Applications"
hdiutil create -volname "GEM LLM Research Dashboard" \
    -srcfolder "${DIST_DIR}/dmg_stage" \
    -ov -format UDZO \
    "${DMG_PATH}"

ls -lh "${DMG_PATH}"
