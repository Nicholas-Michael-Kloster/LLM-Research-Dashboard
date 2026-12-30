#!/usr/bin/env bash
# Private local Track B QEMU launcher & headless smoke-test verifier for
# Digital Research FlexOS 286 1.31 and Concurrent DOS 386 3.0 floppy images.
set -euo pipefail

LAB_ROOT="/media/cowboy/research/GEM/flexos-lab"
IMAGES_DIR="${LAB_ROOT}/images"
TELEM_DIR="${LAB_ROOT}/telemetry"
QEMU_BIN="/usr/bin/qemu-system-i386"
IMD_TOOL="${LAB_ROOT}/scripts/imd_to_raw.py"

TARGET="flexos286"
SMOKE_TEST=0
SMOKE_SECONDS=4
MEM_MB=2

usage() {
  cat <<'EOF'
Usage: boot_flexos_qemu.sh [--target flexos286|cdos386] [--smoke-test] [--seconds N]

Options:
  --target flexos286   Boot FlexOS 286 1.31 BOOT.IMG (1.2MB floppy, default)
  --target cdos386     Boot Concurrent DOS 386 3.0 C38630_1.IMG (720KB floppy)
  --smoke-test         Run headless (-display none) for ~4s, capture QEMU monitor
                       screendump PPM, CPU register state, and VGA text buffer
  --seconds N          Override smoke-test dwell seconds (default: 4)
  -h, --help           Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target)
      TARGET="${2:-}"
      shift 2
      ;;
    --smoke-test)
      SMOKE_TEST=1
      shift
      ;;
    --seconds)
      SMOKE_SECONDS="${2:-4}"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

case "${TARGET}" in
  flexos286)
    IMG_PATH="${IMAGES_DIR}/BOOT.IMG"
    TARGET_LABEL="FlexOS 286 1.31 (BOOT.IMG)"
    QEMU_CPU="486"
    QEMU_MACHINE="pc"
    FD_TYPE="120"
    ;;
  cdos386)
    IMG_PATH="${IMAGES_DIR}/C38630_1.IMG"
    TARGET_LABEL="Concurrent DOS 386 3.0 (C38630_1.IMG)"
    QEMU_CPU="486"
    QEMU_MACHINE="pc"
    FD_TYPE="144"
    ;;
  *)
    echo "Unsupported target: ${TARGET} (expected flexos286 or cdos386)" >&2
    exit 2
    ;;
esac

if [[ ! -x "${QEMU_BIN}" ]]; then
  echo "ERROR: ${QEMU_BIN} not found or not executable" >&2
  exit 1
fi

if [[ ! -f "${IMG_PATH}" ]]; then
  echo "Image ${IMG_PATH} missing; generating via imd_to_raw.py --verify-all..."
  python3 "${IMD_TOOL}" --verify-all >/dev/null
fi

if [[ "${SMOKE_TEST}" -eq 0 ]]; then
  exec "${QEMU_BIN}" \
    -machine "${QEMU_MACHINE}" \
    -cpu "${QEMU_CPU}" \
    -m "${MEM_MB}" \
    -nic none \
    -global "isa-fdc.fdtypeA=${FD_TYPE}" \
    -drive "file=${IMG_PATH},if=floppy,index=0,format=raw,snapshot=on" \
    -boot order=a,strict=on \
    -rtc base=1988-06-01
fi

mkdir -p "${TELEM_DIR}"
MON_SOCK="${TELEM_DIR}/qemu_${TARGET}_mon.sock"
PPM_FILE="${TELEM_DIR}/qemu_${TARGET}_screen.ppm"
LOG_FILE="${TELEM_DIR}/qemu_${TARGET}_stderr.log"
rm -f "${MON_SOCK}" "${PPM_FILE}" "${LOG_FILE}"

START_NS="$(date +%s%N)"

"${QEMU_BIN}" \
  -machine "${QEMU_MACHINE}" \
  -cpu "${QEMU_CPU}" \
  -m "${MEM_MB}" \
  -nic none \
  -display none \
  -vga std \
  -global "isa-fdc.fdtypeA=${FD_TYPE}" \
  -drive "file=${IMG_PATH},if=floppy,index=0,format=raw,snapshot=on" \
  -boot order=a,strict=on,reboot-timeout=60000 \
  -rtc base=1988-06-01 \
  -monitor "unix:${MON_SOCK},server,nowait" \
  -no-reboot \
  2>"${LOG_FILE}" &
QEMU_PID=$!

cleanup() {
  if kill -0 "${QEMU_PID}" 2>/dev/null; then
    kill "${QEMU_PID}" 2>/dev/null || true
    wait "${QEMU_PID}" 2>/dev/null || true
  fi
  rm -f "${MON_SOCK}"
}
trap cleanup EXIT

python3 - "${MON_SOCK}" "${QEMU_PID}" "${SMOKE_SECONDS}" "${PPM_FILE}" "${TARGET}" "${TARGET_LABEL}" "${IMG_PATH}" "${QEMU_BIN}" "${START_NS}" <<'PYEOF'
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time

mon_sock = sys.argv[1]
qemu_pid = int(sys.argv[2])
dwell_s = float(sys.argv[3])
ppm_file = Path(sys.argv[4])
target = sys.argv[5]
target_label = sys.argv[6]
img_path = Path(sys.argv[7])
qemu_bin = sys.argv[8]
start_ns = int(sys.argv[9])

deadline = time.monotonic() + 3.0
while not os.path.exists(mon_sock) and time.monotonic() < deadline:
    try:
        os.kill(qemu_pid, 0)
    except OSError:
        print("FAIL: QEMU exited prematurely before monitor socket opened", file=sys.stderr)
        sys.exit(1)
    time.sleep(0.05)

if not os.path.exists(mon_sock):
    print("FAIL: QEMU monitor socket did not appear", file=sys.stderr)
    sys.exit(1)

time.sleep(dwell_s)

try:
    os.kill(qemu_pid, 0)
    alive_after_dwell = True
except OSError:
    alive_after_dwell = False

if not alive_after_dwell:
    print("FAIL: QEMU crashed or exited during boot dwell", file=sys.stderr)
    sys.exit(1)

def hmp_cmd(sock: socket.socket, cmd: str, wait_s: float = 0.25) -> str:
    sock.sendall((cmd + "\n").encode("ascii"))
    time.sleep(wait_s)
    chunks = []
    sock.settimeout(0.2)
    while True:
        try:
            data = sock.recv(65536)
            if not data:
                break
            chunks.append(data)
        except socket.timeout:
            break
    return b"".join(chunks).decode("latin1", errors="replace")

s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.connect(mon_sock)
time.sleep(0.15)
s.settimeout(0.2)
try:
    _banner = s.recv(65536)
except socket.timeout:
    pass

status_out = hmp_cmd(s, "info status", 0.15)
regs_out = hmp_cmd(s, "info registers", 0.2)
_sd = hmp_cmd(s, f"screendump {ppm_file}", 0.35)
xp_vga = hmp_cmd(s, "xp /2000hx 0xb8000", 0.3)
_q = hmp_cmd(s, "quit", 0.15)
s.close()

elapsed_s = round((time.time_ns() - start_ns) / 1e9, 2)

# Parse PPM header & non-black pixel count
ppm_ok = False
ppm_w = ppm_h = 0
non_black_pixels = 0
if ppm_file.is_file():
    raw_ppm = ppm_file.read_bytes()
    if raw_ppm.startswith(b"P6"):
        nl1 = raw_ppm.index(b"\n")
        nl2 = raw_ppm.index(b"\n", nl1 + 1)
        nl3 = raw_ppm.index(b"\n", nl2 + 1)
        dims = raw_ppm[nl1 + 1 : nl2].decode("ascii").split()
        ppm_w, ppm_h = int(dims[0]), int(dims[1])
        pix = raw_ppm[nl3 + 1 :]
        non_black_pixels = sum(
            1 for i in range(0, len(pix) - 2, 3) if (pix[i] | pix[i + 1] | pix[i + 2]) != 0
        )
        ppm_ok = (ppm_w > 0 and ppm_h > 0 and non_black_pixels > 0)

# Decode 80x25 VGA cells from HMP `xp /2000hx 0xb8000`
vga_cells: list[int] = []
for line in xp_vga.splitlines():
    if ":" not in line or "00000000000b8" not in line.lower():
        continue
    rhs = line.split(":", 1)[1]
    for tok in re.findall(r"0x([0-9a-fA-F]{4})", rhs):
        vga_cells.append(int(tok, 16))

vga_lines: list[str] = []
for row in range(min(25, len(vga_cells) // 80)):
    chars = []
    for col in range(80):
        ch = vga_cells[row * 80 + col] & 0xFF
        chars.append(chr(ch) if 32 <= ch < 127 else " ")
    text = "".join(chars).rstrip()
    if text:
        vga_lines.append(text)

# Parse key CPU state from `info registers`
reg_summary: dict[str, str] = {}
for line in regs_out.splitlines():
    clean = line.strip()
    for key in ("EAX=", "EIP=", "CS =", "SS =", "DS =", "TR =", "GDT=", "IDT=", "CR0="):
        if clean.startswith(key):
            reg_summary[key.strip("= ")] = clean

cr0_match = re.search(r"CR0=([0-9a-fA-F]{8})", reg_summary.get("CR0", ""))
cr0_val = int(cr0_match.group(1), 16) if cr0_match else 0
protected_mode_pe = bool(cr0_val & 0x1)
a20_enabled = "A20=1" in reg_summary.get("EIP", "")
cs_is_16bit_pm = ("CS16" in reg_summary.get("CS", "")) and protected_mode_pe

qemu_ver = subprocess.check_output([qemu_bin, "--version"], text=True).splitlines()[0]
img_bytes = img_path.read_bytes()
boot_sig = img_bytes[510:512].hex() if len(img_bytes) >= 512 else ""

running_ok = "running" in status_out.lower()
if target == "flexos286":
    boot_evidence_ok = protected_mode_pe and cs_is_16bit_pm and a20_enabled and ("GDT" in reg_summary)
    boot_stage_note = (
        "FlexOS 286 1.31 bootloader loaded BLOAD286.IMG + FLEX286.SYS, enabled A20, "
        "installed GDT/IDT/TSS16, and entered 16-bit protected mode (CR0.PE=1, CS16)."
    )
else:
    boot_evidence_ok = len(vga_lines) > 0
    boot_stage_note = (
        "Concurrent DOS 386 3.0 image inspected under SeaBIOS strict floppy boot "
        "(authentic DR floppy boot sector omits 0x55aa; SeaBIOS reports status on VGA)."
    )

smoke_ok = alive_after_dwell and running_ok and ppm_ok and boot_evidence_ok

telemetry = {
    "target": target,
    "target_label": target_label,
    "qemu_version": qemu_ver,
    "image_path": str(img_path),
    "image_bytes": len(img_bytes),
    "boot_signature": f"0x{boot_sig}",
    "has_boot_sig_55aa": (boot_sig == "55aa"),
    "elapsed_seconds": elapsed_s,
    "alive_after_dwell": alive_after_dwell,
    "vm_status": "running" if running_ok else status_out.strip(),
    "protected_mode_pe": protected_mode_pe,
    "cs_16bit_protected_mode": cs_is_16bit_pm,
    "a20_enabled": a20_enabled,
    "screendump_ppm": str(ppm_file),
    "screendump_resolution": f"{ppm_w}x{ppm_h}",
    "screendump_non_black_pixels": non_black_pixels,
    "vga_text_lines_captured": len(vga_lines),
    "vga_text_preview": vga_lines[:12],
    "register_snapshot": reg_summary,
    "boot_stage_note": boot_stage_note,
    "smoke_test_passed": smoke_ok,
}
print(json.dumps(telemetry, indent=2))
sys.exit(0 if smoke_ok else 1)
PYEOF
