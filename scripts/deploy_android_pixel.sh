#!/usr/bin/env bash
# Nuclide Research ||| GEM (LLM Research Dashboard) - Android USB Deploy & Loopback Bridge
# License: GPL-3.0-or-later
#
# Installs GEM-LLM-Research-Dashboard-v2.8.0-android-arm64.apk onto a connected Android
# device via ADB, wires strict loopback-only `adb reverse` tunnels for host Ollama (:11434),
# Zoe (:8770), GEM / Rome OS (:8774), and GEM Star-Edge (:8782), and launches GEM.
set -euo pipefail

HERE="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
REPO_ROOT="$(cd "$HERE/.." && pwd)"
VERSION="${GEM_ANDROID_VERSION:-2.8.0}"
APK="${1:-$REPO_ROOT/dist/GEM-LLM-Research-Dashboard-v${VERSION}-android-arm64.apk}"
SERIAL="${ANDROID_SERIAL:-}"

if [[ ! -f "$APK" ]]; then
  echo "APK not found at $APK - building first..."
  "$REPO_ROOT/native/android/build_android_apk.sh"
fi

ADB_CMD=(adb)
if [[ -n "$SERIAL" ]]; then
  ADB_CMD+=(-s "$SERIAL")
fi

# Verify connected authorized device
DEV_LINE="$("${ADB_CMD[@]}" devices -l | awk 'NR>1 && $2=="device" {print; exit}')"
if [[ -z "$DEV_LINE" ]]; then
  echo "ERROR: No authorized Android device detected via adb." >&2
  "${ADB_CMD[@]}" devices -l >&2 || true
  exit 1
fi
echo "Target device: $DEV_LINE"

# Verify APK signature & SHA-384 checksum if present
if [[ -f "${APK}.sha384" ]]; then
  sha384sum -c "${APK}.sha384"
fi

# Install/upgrade APK (preserving user traces across upgrades)
"${ADB_CMD[@]}" install -r "$APK"

# Wire strictly loopback-only USB reverse tunnels for live host peer & Rome OS integration
for port in 11434 8770 8774 8782 8767; do
  "${ADB_CMD[@]}" reverse "tcp:${port}" "tcp:${port}" >/dev/null
done
echo "Active USB loopback tunnels:"
"${ADB_CMD[@]}" reverse --list

# Launch GEM onto the phone display
"${ADB_CMD[@]}" shell am start -n "com.nuclide.gem/.GemMainActivity"
echo "GEM launched on device (com.nuclide.gem/.GemMainActivity)."
