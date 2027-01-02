#!/usr/bin/env bash
# Fail-closed Linux release verifier and installer for GEM (LLM Research Dashboard).
# Verifies pinned Ed25519 signature (nuclide-release-2027-v1) over SHA384SUMS.release.txt
# using pure-stdlib Python RFC 8032 (or cryptography when installed) and exact SHA-384
# digests BEFORE installing any binary. Zero third-party Python packages or Go required.
set -euo pipefail

REPO_SLUG="Nicholas-Michael-Kloster/LLM-Research-Dashboard"
VERSION="v2.10.0"
ARTIFACT="appimage"
LOCAL_DIR=""
INSTALL_DIR="${HOME}/.local/bin"
VERIFY_ONLY=0
PINNED_KEY_ID="nuclide-release-2027-v1"
PINNED_PUBKEY_B64="R5ApHBXGyUqVyTRLujsvVYqMUeSVhwknjqGAgM6zaZc="

usage() {
    cat <<'EOF'
Usage: install_gem_linux.sh [options]

Options:
  --artifact <appimage|static|deb>  Artifact to verify and install (default: appimage)
  --version <tag>                   GitHub release tag (default: v2.10.0)
  --local-dir <dir>                 Verify and install offline from a local release dir
  --install-dir <dir>               Destination bin dir for appimage/static (default: ~/.local/bin)
  --verify-only                     Verify Ed25519 signature + SHA-384 digest without installing
  -h, --help                        Show this help
EOF
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --artifact)
            ARTIFACT="${2:?--artifact requires a value}"
            shift 2
            ;;
        --version)
            VERSION="${2:?--version requires a value}"
            shift 2
            ;;
        --local-dir)
            LOCAL_DIR="${2:?--local-dir requires a path}"
            shift 2
            ;;
        --install-dir)
            INSTALL_DIR="${2:?--install-dir requires a path}"
            shift 2
            ;;
        --verify-only)
            VERIFY_ONLY=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "ERROR: Unknown option: $1" >&2
            usage >&2
            exit 2
            ;;
    esac
done

VER_NUM="${VERSION#v}"
ARCH="$(uname -m)"
case "$ARCH" in
    x86_64|amd64)
        APPIMAGE_ARCH="x86_64"
        DEB_ARCH="amd64"
        ;;
    aarch64|arm64)
        APPIMAGE_ARCH="aarch64"
        DEB_ARCH="arm64"
        ;;
    *)
        echo "ERROR: Unsupported Linux architecture: $ARCH" >&2
        exit 1
        ;;
esac

case "$ARTIFACT" in
    appimage)
        TARGETS=("GEM-${VER_NUM}-${APPIMAGE_ARCH}.AppImage")
        ;;
    static)
        TARGETS=("gem-dashboard-linux-${APPIMAGE_ARCH}" "gem-store-linux-${APPIMAGE_ARCH}")
        ;;
    deb)
        TARGETS=("llm-research-dashboard_${VER_NUM}_${DEB_ARCH}.deb")
        ;;
    *)
        echo "ERROR: Invalid --artifact '${ARTIFACT}' (expected appimage, static, or deb)" >&2
        exit 2
        ;;
esac

command -v python3 >/dev/null 2>&1 || { echo "ERROR: python3 is required for RFC 8032 Ed25519 verification" >&2; exit 1; }

WORK_DIR=""
cleanup() {
    if [ -n "$WORK_DIR" ] && [ -d "$WORK_DIR" ]; then
        rm -rf "$WORK_DIR"
    fi
}
trap cleanup EXIT

if [ -n "$LOCAL_DIR" ]; then
    SRC_DIR="$LOCAL_DIR"
else
    command -v curl >/dev/null 2>&1 || { echo "ERROR: curl is required for online download (or use --local-dir)" >&2; exit 1; }
    WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/gem_release_install.XXXXXX")"
    SRC_DIR="$WORK_DIR"
    BASE_URL="https://github.com/${REPO_SLUG}/releases/download/${VERSION}"
    echo "[gem-install] Downloading signed release manifest for ${VERSION}..."
    curl -fsSL --proto '=https' --tlsv1.2 "${BASE_URL}/SHA384SUMS.release.txt" -o "${SRC_DIR}/SHA384SUMS.release.txt"
    curl -fsSL --proto '=https' --tlsv1.2 "${BASE_URL}/SHA384SUMS.release.txt.sig" -o "${SRC_DIR}/SHA384SUMS.release.txt.sig"
    for item in "${TARGETS[@]}"; do
        echo "[gem-install] Downloading ${item}..."
        curl -fsSL --proto '=https' --tlsv1.2 "${BASE_URL}/${item}" -o "${SRC_DIR}/${item}"
    done
fi

MANIFEST="${SRC_DIR}/SHA384SUMS.release.txt"
SIGFILE="${SRC_DIR}/SHA384SUMS.release.txt.sig"

[ -f "$MANIFEST" ] || { echo "ERROR: Missing SHA384SUMS.release.txt in ${SRC_DIR}" >&2; exit 1; }
[ -f "$SIGFILE" ] || { echo "ERROR: Missing detached Ed25519 signature SHA384SUMS.release.txt.sig in ${SRC_DIR}" >&2; exit 1; }

# Fail-closed Ed25519 signature + SHA-384 artifact verification (pure stdlib RFC 8032 fallback)
python3 - "$MANIFEST" "$SIGFILE" "$PINNED_PUBKEY_B64" "$PINNED_KEY_ID" "$SRC_DIR" "${TARGETS[@]}" <<'PY'
import base64
import hashlib
import json
import sys
from pathlib import Path

manifest_path = Path(sys.argv[1])
sig_path = Path(sys.argv[2])
pinned_pub_b64 = sys.argv[3]
pinned_key_id = sys.argv[4]
src_dir = Path(sys.argv[5])
targets = sys.argv[6:]

payload = manifest_path.read_bytes()
actual_sha384 = hashlib.sha384(payload).hexdigest()

try:
    env = json.loads(sig_path.read_text(encoding="utf-8"))
except Exception as exc:
    sys.stderr.write(f"ERROR: Corrupted signature envelope: {exc}\n")
    raise SystemExit(1)

if not isinstance(env, dict):
    sys.stderr.write("ERROR: Signature envelope must be a JSON object\n")
    raise SystemExit(1)
if env.get("contract") != "gem-detached-ed25519-sig/v1":
    sys.stderr.write(f"ERROR: Unexpected signature contract: {env.get('contract')!r}\n")
    raise SystemExit(1)
if env.get("algorithm") != "Ed25519":
    sys.stderr.write(f"ERROR: Unexpected algorithm: {env.get('algorithm')!r}\n")
    raise SystemExit(1)
if env.get("key_id") != pinned_key_id:
    sys.stderr.write(f"ERROR: Unpinned key_id {env.get('key_id')!r} != {pinned_key_id!r}\n")
    raise SystemExit(1)
if env.get("payload_sha384") != actual_sha384:
    sys.stderr.write("ERROR: SHA384SUMS.release.txt digest mismatch against signature envelope\n")
    raise SystemExit(1)

pub_bytes = base64.b64decode(pinned_pub_b64.encode("ascii"), validate=True)
sig_bytes = base64.b64decode(str(env.get("signature_b64", "")).encode("ascii"), validate=True)
if len(pub_bytes) != 32 or len(sig_bytes) != 64:
    sys.stderr.write("ERROR: Invalid Ed25519 key or signature length\n")
    raise SystemExit(1)

def verify_ed25519_rfc8032(pk: bytes, msg: bytes, sig: bytes) -> bool:
    p = (1 << 255) - 19
    l = (1 << 252) + 27742317777372353535851937790883648493
    d = (-121665 * pow(121666, p - 2, p)) % p
    I = pow(2, (p - 1) // 4, p)

    def xrecover(y: int) -> int:
        xx = (y * y - 1) * pow(d * y * y + 1, p - 2, p) % p
        x = pow(xx, (p + 3) // 8, p)
        if (x * x - xx) % p != 0:
            x = (x * I) % p
        if (x * x - xx) % p != 0:
            raise ValueError("not on curve")
        if x % 2 != 0:
            x = p - x
        return x

    By = 4 * pow(5, p - 2, p) % p
    Bx = xrecover(By)
    B = (Bx % p, By % p, 1, (Bx * By) % p)

    def edwards_add(P, Q):
        X1, Y1, Z1, T1 = P
        X2, Y2, Z2, T2 = Q
        A = ((Y1 - X1) * (Y2 - X2)) % p
        Bp = ((Y1 + X1) * (Y2 + X2)) % p
        C = (2 * T1 * T2 * d) % p
        D = (2 * Z1 * Z2) % p
        E = (Bp - A) % p
        F = (D - C) % p
        G = (D + C) % p
        H = (Bp + A) % p
        return ((E * F) % p, (G * H) % p, (F * G) % p, (E * H) % p)

    def scalarmult(P, e: int):
        Q = (0, 1, 1, 0)
        while e > 0:
            if e & 1:
                Q = edwards_add(Q, P)
            P = edwards_add(P, P)
            e >>= 1
        return Q

    def decodepoint(s: bytes):
        unclamped = int.from_bytes(s, "little")
        sign = (unclamped >> 255) & 1
        y = unclamped & ((1 << 255) - 1)
        if y >= p:
            raise ValueError("y >= p")
        x = xrecover(y)
        if (x & 1) != sign:
            x = p - x
        return (x % p, y % p, 1, (x * y) % p)

    def point_equal(P, Q) -> bool:
        X1, Y1, Z1, _ = P
        X2, Y2, Z2, _ = Q
        return ((X1 * Z2 - X2 * Z1) % p == 0) and ((Y1 * Z2 - Y2 * Z1) % p == 0)

    try:
        A = decodepoint(pk)
        R = decodepoint(sig[:32])
    except ValueError:
        return False
    S = int.from_bytes(sig[32:], "little")
    if S >= l:
        return False
    h = int.from_bytes(hashlib.sha512(sig[:32] + pk + msg).digest(), "little") % l
    lhs = scalarmult(B, S)
    rhs = edwards_add(R, scalarmult(A, h))
    return point_equal(lhs, rhs)

verified = False
backend = "stdlib-rfc8032-ed25519"
try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from cryptography.exceptions import InvalidSignature
    try:
        Ed25519PublicKey.from_public_bytes(pub_bytes).verify(sig_bytes, payload)
        verified = True
        backend = "cryptography-ed25519"
    except InvalidSignature:
        verified = False
except ImportError:
    verified = verify_ed25519_rfc8032(pub_bytes, payload, sig_bytes)

if not verified:
    sys.stderr.write("ERROR: Ed25519 signature verification FAILED against pinned key\n")
    raise SystemExit(1)

expected_map = {}
for raw_line in payload.decode("utf-8").splitlines():
    line = raw_line.strip()
    if not line:
        continue
    parts = line.split(None, 1)
    if len(parts) == 2:
        digest, fname = parts[0].strip(), parts[1].strip().lstrip("*")
        expected_map[fname] = digest

for item in targets:
    fpath = src_dir / item
    if not fpath.is_file():
        sys.stderr.write(f"ERROR: Missing artifact file: {fpath}\n")
        raise SystemExit(1)
    exp = expected_map.get(item)
    if not exp:
        sys.stderr.write(f"ERROR: Artifact {item!r} not listed in signed SHA384SUMS.release.txt\n")
        raise SystemExit(1)
    h = hashlib.sha384()
    with fpath.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    got = h.hexdigest()
    if got != exp:
        sys.stderr.write(f"ERROR: SHA-384 mismatch for {item}: got {got}, expected {exp}\n")
        raise SystemExit(1)
    print(f"[gem-install] VERIFIED {item} (Ed25519:{backend}, SHA-384:{got[:16]}...)")
PY

if [ "$VERIFY_ONLY" -eq 1 ]; then
    echo "[gem-install] Verification succeeded (--verify-only)."
    exit 0
fi

case "$ARTIFACT" in
    appimage)
        mkdir -p "$INSTALL_DIR"
        SRC_APP="${SRC_DIR}/${TARGETS[0]}"
        DST_APP="${INSTALL_DIR}/${TARGETS[0]}"
        cp -f "$SRC_APP" "$DST_APP"
        chmod 0755 "$DST_APP"
        ln -sf "$DST_APP" "${INSTALL_DIR}/gem-appimage"
        echo "[gem-install] Installed ${DST_APP} (symlink: ${INSTALL_DIR}/gem-appimage)"
        ;;
    static)
        mkdir -p "$INSTALL_DIR"
        cp -f "${SRC_DIR}/gem-dashboard-linux-${APPIMAGE_ARCH}" "${INSTALL_DIR}/gem-dashboard"
        cp -f "${SRC_DIR}/gem-store-linux-${APPIMAGE_ARCH}" "${INSTALL_DIR}/gem-store"
        chmod 0755 "${INSTALL_DIR}/gem-dashboard" "${INSTALL_DIR}/gem-store"
        echo "[gem-install] Installed static ELF64 binaries into ${INSTALL_DIR}"
        ;;
    deb)
        DEB_PATH="${SRC_DIR}/${TARGETS[0]}"
        if [ "$(id -u)" -eq 0 ]; then
            dpkg -i "$DEB_PATH"
        elif command -v sudo >/dev/null 2>&1; then
            sudo dpkg -i "$DEB_PATH"
        else
            echo "ERROR: Root or sudo required to run dpkg -i ${DEB_PATH}" >&2
            exit 1
        fi
        echo "[gem-install] Installed ${DEB_PATH}"
        ;;
esac
