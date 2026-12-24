#!/usr/bin/env bash
set -euo pipefail

REPO="Nicholas-Michael-Kloster/LLM-Research-Dashboard"
DMG_NAME="GEM-LLM-Research-Dashboard-macOS-Universal.dmg"
SUMS_NAME="SHA384SUMS.release.txt"
BASE_URL="https://github.com/${REPO}/releases/latest/download"

TMP_DIR="$(mktemp -d /tmp/gem_macos_install_XXXXXX)"
MOUNT_DIR=""
cleanup() {
    if [ -n "${MOUNT_DIR}" ] && [ -d "${MOUNT_DIR}" ]; then
        hdiutil detach "${MOUNT_DIR}" -quiet || true
    fi
    rm -rf "${TMP_DIR}"
}
trap cleanup EXIT

echo "[GEM macOS Installer] Downloading ${DMG_NAME} and ${SUMS_NAME}..."
curl -fL --progress-bar "${BASE_URL}/${DMG_NAME}" -o "${TMP_DIR}/${DMG_NAME}"
curl -fsSL "${BASE_URL}/${SUMS_NAME}" -o "${TMP_DIR}/${SUMS_NAME}"

echo "[GEM macOS Installer] Verifying SHA-384 checksum..."
EXPECTED="$(grep "  ${DMG_NAME}\$" "${TMP_DIR}/${SUMS_NAME}" | awk '{print $1}')"
ACTUAL="$(shasum -a 384 "${TMP_DIR}/${DMG_NAME}" | awk '{print $1}')"
if [ -z "${EXPECTED}" ] || [ "${EXPECTED}" != "${ACTUAL}" ]; then
    echo "ERROR: SHA-384 mismatch for ${DMG_NAME}!"
    echo "  expected: ${EXPECTED}"
    echo "  actual  : ${ACTUAL}"
    exit 1
fi
echo "[GEM macOS Installer] SHA-384 OK (${ACTUAL:0:24}...)"

MOUNT_DIR="${TMP_DIR}/mnt"
mkdir -p "${MOUNT_DIR}"
hdiutil attach "${TMP_DIR}/${DMG_NAME}" -nobrowse -quiet -mountpoint "${MOUNT_DIR}"

DEST_DIR="/Applications"
if [ ! -w "${DEST_DIR}" ]; then
    DEST_DIR="${HOME}/Applications"
    mkdir -p "${DEST_DIR}"
fi
rm -rf "${DEST_DIR}/GEM.app"
cp -R "${MOUNT_DIR}/GEM.app" "${DEST_DIR}/GEM.app"

# Clear macOS Gatekeeper quarantine attribute on the verified open-source app
xattr -dr com.apple.quarantine "${DEST_DIR}/GEM.app" 2>/dev/null || true

echo "[GEM macOS Installer] Running native self-test..."
"${DEST_DIR}/GEM.app/Contents/MacOS/GEM" --self-test

echo ""
echo "Installed GEM natively to ${DEST_DIR}/GEM.app"
echo "Launch with: open -a GEM"
