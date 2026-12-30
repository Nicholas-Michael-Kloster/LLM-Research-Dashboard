#!/usr/bin/env bash
# Nuclide Research ||| GEM (LLM Research Dashboard) - Native Android ARM64 APK Builder
# License: GPL-3.0-or-later
#
# Builds a signed native Android APK (com.nuclide.gem) linking the unmodified freestanding
# C99 kernels from native/c99/ into a zero-heap, zero-libc, 16KB-aligned arm64-v8a JNI
# library (libgem_android_jni.so) with the official Blue/Black/Pink GEM launcher icon.
set -euo pipefail

HERE="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
REPO_ROOT="$(cd "$HERE/../.." && pwd)"
C99_DIR="$REPO_ROOT/native/c99"
OUT_DIR="${1:-$REPO_ROOT/dist}"
VERSION="${GEM_ANDROID_VERSION:-2.8.0}"
OUT_APK="$OUT_DIR/GEM-LLM-Research-Dashboard-v${VERSION}-android-arm64.apk"

mkdir -p "$OUT_DIR"

# Auto-discover Android SDK & build-tools (no hardcoded developer home path)
SDK="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-}}"
if [[ -z "$SDK" ]]; then
  for cand in \
    "$HOME/Android/Sdk" \
    "$HOME/_temp/zoe-android-sdk" \
    "/usr/lib/android-sdk" \
    "/opt/android-sdk"; do
    if [[ -d "$cand/platforms" ]]; then
      SDK="$cand"
      break
    fi
  done
fi

if [[ -z "$SDK" || ! -d "$SDK/platforms" ]]; then
  echo "ERROR: Android SDK not found. Set ANDROID_SDK_ROOT or ANDROID_HOME." >&2
  exit 1
fi

ANDROID_JAR=""
for api in 36 35 34 33 31; do
  if [[ -f "$SDK/platforms/android-${api}/android.jar" ]]; then
    ANDROID_JAR="$SDK/platforms/android-${api}/android.jar"
    break
  fi
done
if [[ -z "$ANDROID_JAR" ]]; then
  echo "ERROR: No android.jar (API 31..36) found under $SDK/platforms" >&2
  exit 1
fi

BT="$(ls -d "$SDK"/build-tools/* 2>/dev/null | sort -V | tail -n 1 || true)"
AAPT2="${BT:+$BT/aapt2}"
D8="${BT:+$BT/d8}"
ZIPALIGN="${BT:+$BT/zipalign}"
APKSIGNER="${BT:+$BT/apksigner}"
[[ -x "${AAPT2:-}" ]] || AAPT2="$(command -v aapt2)"
[[ -x "${D8:-}" ]] || D8="$(command -v d8)"
[[ -x "${ZIPALIGN:-}" ]] || ZIPALIGN="$(command -v zipalign)"
[[ -x "${APKSIGNER:-}" ]] || APKSIGNER="$(command -v apksigner)"

# Auto-discover JDK include directory for jni.h
JDK_HOME="${JAVA_HOME:-}"
if [[ -z "$JDK_HOME" ]]; then
  JAVAC_REAL="$(readlink -f "$(command -v javac)")"
  JDK_HOME="$(dirname "$(dirname "$JAVAC_REAL")")"
fi
JNI_INC="$JDK_HOME/include"
JNI_MD_INC="$JDK_HOME/include/linux"

for tool in javac keytool zip aarch64-linux-gnu-gcc aarch64-linux-gnu-nm rsvg-convert; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "ERROR: Missing required build tool: $tool" >&2
    exit 1
  fi
done

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

mkdir -p "$WORK/res" "$WORK/classes" "$WORK/dex" "$WORK/apk_stage/lib/arm64-v8a"

# 1. Render official GEM three-bar icon onto Obsidian rounded-square mipmaps
ICON_SVG="$WORK/gem_launcher_icon.svg"
cat > "$ICON_SVG" << 'EOF'
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 180" width="180" height="180">
  <rect x="0" y="0" width="180" height="180" rx="38" fill="#0B0B0D"/>
  <rect x="4" y="4" width="172" height="172" rx="34" fill="none" stroke="#2B3140" stroke-width="3"/>
  <rect x="28" y="32" width="32" height="116" rx="8" fill="#3B82F6"/>
  <rect x="74" y="32" width="32" height="116" rx="8" fill="#F8F9FA"/>
  <rect x="120" y="32" width="32" height="116" rx="8" fill="#EC4899"/>
</svg>
EOF

for pair in "mdpi:48" "hdpi:72" "xhdpi:96" "xxhdpi:144" "xxxhdpi:192"; do
  dens="${pair%%:*}"
  px="${pair##*:}"
  mkdir -p "$WORK/res/mipmap-${dens}"
  rsvg-convert -w "$px" -h "$px" "$ICON_SVG" -o "$WORK/res/mipmap-${dens}/ic_launcher.png"
done

# 2. Compile resources & link manifest with aapt2
"$AAPT2" compile --dir "$WORK/res" -o "$WORK/resources.zip"
"$AAPT2" link -o "$WORK/base.apk" \
  -I "$ANDROID_JAR" \
  --manifest "$HERE/AndroidManifest.xml" \
  "$WORK/resources.zip" \
  --min-sdk-version 31 --target-sdk-version 36

# 3. Compile Java sources -> bytecode -> DEX
javac --release 11 -Xlint:deprecation -cp "$ANDROID_JAR" -d "$WORK/classes" \
  "$HERE/src/com/nuclide/gem/"*.java
"$D8" --min-api 31 --lib "$ANDROID_JAR" --output "$WORK/dex" \
  $(find "$WORK/classes" -name '*.class')

# 4. Cross-compile zero-heap, zero-libc freestanding C99 ARM64 JNI shared library
SO_OUT="$WORK/apk_stage/lib/arm64-v8a/libgem_android_jni.so"
aarch64-linux-gnu-gcc -O2 -shared -fPIC -nostdlib -ffreestanding -fno-builtin -fno-stack-protector \
  -Wall -Wextra -Werror \
  -Wl,-soname,libgem_android_jni.so \
  -Wl,-z,max-page-size=16384 \
  -I"$JNI_INC" -I"$JNI_MD_INC" -I"$C99_DIR" \
  "$HERE/jni/gem_android_jni.c" \
  "$C99_DIR/dri_lcb_8b6b.c" \
  "$C99_DIR/dri_cern_primitives.c" \
  "$C99_DIR/dri_comms_v2.c" \
  "$C99_DIR/dri_ai_intuitive.c" \
  -o "$SO_OUT"
chmod 755 "$SO_OUT"

# Hard gate: confirm ZERO undefined external libc symbols (nm -u == 0)
UNDEF="$(aarch64-linux-gnu-nm -u "$SO_OUT" | tr -d '[:space:]')"
if [[ -n "$UNDEF" ]]; then
  echo "ERROR: libgem_android_jni.so has undefined symbols: $UNDEF" >&2
  exit 1
fi

# 5. Package DEX + uncompressed 16KB-aligned native .so + zipalign + APK v2/v3 signing
cp "$WORK/base.apk" "$WORK/unaligned.apk"
cp "$WORK/dex/classes.dex" "$WORK/apk_stage/classes.dex"
(cd "$WORK/apk_stage" && zip -q -u "$WORK/unaligned.apk" classes.dex && zip -q -0 -u "$WORK/unaligned.apk" lib/arm64-v8a/libgem_android_jni.so)
"$ZIPALIGN" -f -p 4 "$WORK/unaligned.apk" "$WORK/aligned.apk"

KEYSTORE="${GEM_ANDROID_KEYSTORE:-$HOME/.config/nuclide-gem/android-release.jks}"
KEY_PASS="${GEM_ANDROID_KEYPASS:-nuclide-gem-android}"
KEY_ALIAS="${GEM_ANDROID_ALIAS:-nuclide-gem}"
mkdir -p "$(dirname "$KEYSTORE")"
chmod 700 "$(dirname "$KEYSTORE")"
if [[ ! -f "$KEYSTORE" ]]; then
  keytool -genkeypair -noprompt \
    -keystore "$KEYSTORE" -storepass "$KEY_PASS" -keypass "$KEY_PASS" \
    -alias "$KEY_ALIAS" -keyalg RSA -keysize 4096 -validity 10000 \
    -dname "CN=Nuclide Research GEM Android, O=Nuclide Research, C=US" >/dev/null 2>&1
  chmod 600 "$KEYSTORE"
fi

"$APKSIGNER" sign \
  --ks "$KEYSTORE" --ks-key-alias "$KEY_ALIAS" \
  --ks-pass "pass:$KEY_PASS" --key-pass "pass:$KEY_PASS" \
  --v2-signing-enabled true --v3-signing-enabled true \
  --out "$OUT_APK" "$WORK/aligned.apk"

"$APKSIGNER" verify --verbose "$OUT_APK" | head -n 10
sha384sum "$OUT_APK" > "${OUT_APK}.sha384"
echo "Built & verified native ARM64 Android APK:"
ls -lh "$OUT_APK"
cat "${OUT_APK}.sha384"
