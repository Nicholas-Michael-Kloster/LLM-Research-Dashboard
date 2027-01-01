"""GEM-N VTG Phone QR Controller: Local Wi-Fi WebSocket + HTTP Mobile Flight Pad.

Allows anyone on the same local Wi-Fi network to scan an on-screen QR code with
their smartphone camera and immediately fly the GEM-N VTG OpenGL 4.6 Planetary
Cockpit & Orbital 3D Earth with zero app installs and zero external CDNs:

  - Dual-protocol single-port Python stdlib server (RFC 6455 WebSocket + HTTP
    JSON fallback on one LAN port, default 8795..8810).
  - Cryptographic 96-bit per-session bearer token (`secrets.token_urlsafe(12)`)
    validated via constant-time `hmac.compare_digest` on every route/upgrade.
  - Compact Version-3 QR matrix via `qrcode` (29x29 modules) rendered cleanly in
    PyCairo on the desktop HUD and optionally in ASCII in the terminal.
  - Self-contained Aurora Chill mobile HTML5/CSS3/JS Glass-Cockpit controller:
      * Left thumb: analog virtual flight stick (Pitch/Roll or Orbital Earth pan)
      * Right thumb: vertical afterburner throttle / orbit zoom + Yaw L/R + Level
      * Live 10 Hz VTG telemetry HUD streamed back to the phone screen
      * Action Deck: Flight Deck, Orbital Earth, Cloud Dive, Autopilot, Lock Sister,
        AI Probe, Lighting, Audio Mute, Core-3 Engage, Invert-Y
  - Deadman safety auto-release: if phone disconnects or goes quiet > 0.65s,
    analog axes decay cleanly back to neutral.
  - Strictly bounded advisory flight controls only (zero shell/FS access).

Constitutional invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import base64
from collections import deque
from datetime import datetime, timezone
import hashlib
import hmac
import json
import math
import secrets
import select
import shutil
import socket
import struct
import subprocess
import threading
import time
from typing import Any, Callable, Mapping
from urllib.parse import parse_qs, urlsplit

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_aerospace_math import compute_vr_stereo_projection, quat_normalize

VTG_PHONE_CONTRACT: str = "gem-vtg-phone-controller/v1.0"
VTG_VR_HEADSET_CONTRACT: str = "gem-vtg-phone-vr-mig-hud/v9.1"
_WS_GUID: str = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

_ALLOWED_PHONE_ACTIONS: frozenset[str] = frozenset(
    {
        "set_mode",
        "cycle_beacon",
        "focus_beacon",
        "probe_ai",
        "cycle_time",
        "cycle_quality",
        "toggle_audio",
        "toggle_drs",
        "engage_core3",
        "level_wings",
        "mars_stage_flip",
        "mars_cycle_track",
        "mars_warp",
        "solar_next",
        "solar_jump",
        "solar_cruise",
        "solar_toggle_cern",
        "solar_toggle_shelter",
        "chat",
        "toggle_walk",
        "hangout_emote",
        "studio_preset",
        "studio_build",
        "studio_ring",
        "toggle_tour",
        "toggle_follow",
        "toggle_gather",
        "cycle_site",
        "photo_snap",
        "cycle_aircraft",
        "select_aircraft",
        "toggle_helmet_visor",
        "fire_sim",
        "cycle_weapon",
        "toggle_palantir",
        "cycle_fbw",
        "unified_action",
        "toggle_odyssey",
        "toggle_allone",
        "vr_recenter",
        "vr_hms_lock",
        "vr_fire_hms",
        "toggle_vr_sync",
        "toggle_dogfight",
        "dogfight_guns",
        "dogfight_fox2",
        "dogfight_flare",
        "cycle_pilot",
        "cycle_nasa_mission",
        "toggle_minimal_hud",
        "select_ag_x1",
        "select_helios",
        "brach_launch",
        "dock_station",
        "autodock_toggle",
        "cycle_formation",
        "porkchop_toggle",
        "select_v5_carrier",
        "toggle_friends",
        "invite_sisters",
        "cycle_world",
        "openworld_visit",
        "openworld_eva",
        "openworld_colonize",
        "openworld_meet",
    }
)


def detect_lan_ipv4() -> str:
    """Detect the active local Wi-Fi/Ethernet IPv4 address for smartphone QR pairing."""
    # Prefer routing-table local interface probe (UDP connect sends zero packets)
    for target in (("192.168.1.1", 80), ("10.0.0.1", 80), ("8.8.8.8", 80)):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(target)
            ip = str(sock.getsockname()[0] or "")
            if ip and not ip.startswith("127."):
                return ip
        except OSError:
            pass
        finally:
            try:
                sock.close()
            except OSError:
                pass
    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    return "127.0.0.1"


# Pure-Python ISO/IEC 18004 QR Code Encoder (Versions 1..6, Byte Mode, ECC Level M)
# Zero external dependencies so /usr/bin/python3 GTK3 works everywhere out-of-the-box.
_QR_GF_EXP: list[int] = [0] * 512
_QR_GF_LOG: list[int] = [0] * 256
_x_gf = 1
for _i_gf in range(255):
    _QR_GF_EXP[_i_gf] = _x_gf
    _QR_GF_LOG[_x_gf] = _i_gf
    _x_gf <<= 1
    if _x_gf & 0x100:
        _x_gf ^= 0x11D
for _i_gf in range(255, 512):
    _QR_GF_EXP[_i_gf] = _QR_GF_EXP[_i_gf - 255]

# (version, size, total_data_cw, num_blocks, ec_per_block, align_coords) for ECC-M
_QR_ECC_M_SPECS: tuple[tuple[int, int, int, int, int, tuple[int, ...]], ...] = (
    (1, 21, 16, 1, 10, ()),
    (2, 25, 28, 1, 16, (6, 18)),
    (3, 29, 44, 1, 26, (6, 22)),
    (4, 33, 64, 2, 18, (6, 26)),
    (5, 37, 86, 2, 24, (6, 30)),
    (6, 41, 108, 4, 16, (6, 34)),
)


def _qr_gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _QR_GF_EXP[_QR_GF_LOG[a] + _QR_GF_LOG[b]]


def _qr_rs_ecc(data: list[int], ec_len: int) -> list[int]:
    gen = [1]
    for i in range(ec_len):
        factor = [1, _QR_GF_EXP[i]]
        nxt = [0] * (len(gen) + 1)
        for j, gj in enumerate(gen):
            nxt[j] ^= _qr_gf_mul(gj, factor[0])
            nxt[j + 1] ^= _qr_gf_mul(gj, factor[1])
        gen = nxt
    rem = [0] * ec_len
    for b in data:
        lead = b ^ rem[0]
        rem = rem[1:] + [0]
        if lead != 0:
            for j in range(ec_len):
                rem[j] ^= _qr_gf_mul(gen[j + 1], lead)
    return rem


def _qr_format_bits(mask: int) -> int:
    # ECC Level M indicator is binary 00
    data = (0b00 << 3) | (mask & 0x7)
    d = data << 10
    for shift in range(4, -1, -1):
        if d & (1 << (shift + 10)):
            d ^= 0x537 << shift
    return ((data << 10) | d) ^ 0x5412


def _qr_mask_cond(mask: int, r: int, c: int) -> bool:
    if mask == 0:
        return (r + c) % 2 == 0
    if mask == 1:
        return r % 2 == 0
    if mask == 2:
        return c % 3 == 0
    if mask == 3:
        return (r + c) % 3 == 0
    if mask == 4:
        return ((r // 2) + (c // 3)) % 2 == 0
    if mask == 5:
        return ((r * c) % 2) + ((r * c) % 3) == 0
    if mask == 6:
        return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
    return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0


def _qr_penalty(mat: list[list[bool]]) -> int:
    n = len(mat)
    pen = 0
    # Rule 1: 5+ same-color runs in rows and cols
    for r in range(n):
        run = 1
        for c in range(1, n):
            if mat[r][c] == mat[r][c - 1]:
                run += 1
            else:
                if run >= 5:
                    pen += 3 + (run - 5)
                run = 1
        if run >= 5:
            pen += 3 + (run - 5)
    for c in range(n):
        run = 1
        for r in range(1, n):
            if mat[r][c] == mat[r - 1][c]:
                run += 1
            else:
                if run >= 5:
                    pen += 3 + (run - 5)
                run = 1
        if run >= 5:
            pen += 3 + (run - 5)
    # Rule 2: 2x2 same-color blocks
    for r in range(n - 1):
        for c in range(n - 1):
            v = mat[r][c]
            if v == mat[r][c + 1] == mat[r + 1][c] == mat[r + 1][c + 1]:
                pen += 3
    # Rule 3: finder-like 1:1:3:1:1 patterns
    p1 = [True, False, True, True, True, False, True, False, False, False, False]
    p2 = [False, False, False, False, True, False, True, True, True, False, True]
    for r in range(n):
        row = mat[r]
        for c in range(n - 10):
            seg = row[c : c + 11]
            if seg == p1 or seg == p2:
                pen += 40
    for c in range(n):
        col = [mat[r][c] for r in range(n)]
        for r in range(n - 10):
            seg = col[r : r + 11]
            if seg == p1 or seg == p2:
                pen += 40
    # Rule 4: dark ratio deviation from 50%
    dark = sum(1 for r in range(n) for c in range(n) if mat[r][c])
    pct = (dark * 100) / float(n * n)
    pen += int(abs(pct - 50.0) // 5) * 10
    return pen


def encode_qr_pure_python(data: str, *, border: int = 2) -> list[list[bool]]:
    """Pure-Python ISO/IEC 18004 Byte-mode ECC-M QR encoder (Versions 1..6, zero deps)."""
    raw = str(data).encode("utf-8")
    spec = None
    for s in _QR_ECC_M_SPECS:
        # 4-bit mode + 8-bit length = 1.5 bytes -> max payload = total_data_cw - 2
        if len(raw) <= (s[2] - 2):
            spec = s
            break
    if spec is None:
        raise ValueError(f"QR payload too long ({len(raw)} bytes > 106 bytes for V6-M)")

    _ver, n, total_data_cw, num_blocks, ec_len, align = spec

    # Build bit stream: Byte mode (0100), 8-bit len, data bytes, terminator, pad bytes
    bits: list[int] = []
    for shift in (3, 2, 1, 0):
        bits.append((0b0100 >> shift) & 1)
    for shift in range(7, -1, -1):
        bits.append((len(raw) >> shift) & 1)
    for byte in raw:
        for shift in range(7, -1, -1):
            bits.append((byte >> shift) & 1)
    max_bits = total_data_cw * 8
    bits.extend([0] * min(4, max_bits - len(bits)))
    while len(bits) % 8 != 0:
        bits.append(0)
    cw: list[int] = []
    for i in range(0, len(bits), 8):
        v = 0
        for b in bits[i : i + 8]:
            v = (v << 1) | b
        cw.append(v)
    pad_toggle = 0
    while len(cw) < total_data_cw:
        cw.append(0xEC if pad_toggle == 0 else 0x11)
        pad_toggle ^= 1

    # Split into equal blocks & interleave data + Reed-Solomon ECC codewords
    blk_sz = total_data_cw // num_blocks
    data_blocks = [cw[i * blk_sz : (i + 1) * blk_sz] for i in range(num_blocks)]
    ecc_blocks = [_qr_rs_ecc(b, ec_len) for b in data_blocks]
    codewords: list[int] = []
    for i in range(blk_sz):
        for b in data_blocks:
            codewords.append(b[i])
    for i in range(ec_len):
        for eb in ecc_blocks:
            codewords.append(eb[i])

    # Place function patterns on n x n grid
    mod: list[list[bool]] = [[False] * n for _ in range(n)]
    func: list[list[bool]] = [[False] * n for _ in range(n)]

    def _set_func(r: int, c: int, val: bool) -> None:
        if 0 <= r < n and 0 <= c < n:
            mod[r][c] = val
            func[r][c] = True

    # Three 7x7 finder patterns + 1-module white separators
    for fr, fc in ((0, 0), (0, n - 7), (n - 7, 0)):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = fr + dr, fc + dc
                if 0 <= r < n and 0 <= c < n:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    on_border = dr in (0, 6) or dc in (0, 6)
                    in_core = 2 <= dr <= 4 and 2 <= dc <= 4
                    _set_func(r, c, in_outer and (on_border or in_core))

    # Timing patterns (row 6, col 6)
    for i in range(8, n - 8):
        _set_func(6, i, (i % 2) == 0)
        _set_func(i, 6, (i % 2) == 0)

    # Alignment patterns
    for ar in align:
        for ac in align:
            if func[ar][ac]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    val = max(abs(dr), abs(dc)) != 1
                    _set_func(ar + dr, ac + dc, val)

    # Reserve format info strips + fixed dark module
    for i in range(9):
        if i != 6:
            _set_func(8, i, False)
            _set_func(i, 8, False)
    for i in range(8):
        _set_func(8, n - 1 - i, False)
        _set_func(n - 1 - i, 8, False)
    _set_func(n - 8, 8, True)

    # Place data + ECC bits in standard zig-zag order
    bit_idx = 0
    total_bits = len(codewords) * 8
    up = True
    col = n - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(n - 1, -1, -1) if up else range(n)
        for r in rows:
            for c in (col, col - 1):
                if not func[r][c]:
                    bit = 0
                    if bit_idx < total_bits:
                        bit = (codewords[bit_idx >> 3] >> (7 - (bit_idx & 7))) & 1
                        bit_idx += 1
                    mod[r][c] = bool(bit)
        up = not up
        col -= 2

    def _apply_format(grid: list[list[bool]], fmt: int) -> None:
        # Standard bit 14 -> (8,0) .. bit 0 -> (0,8) and split across right/bottom
        for i in range(6):
            b = bool((fmt >> (14 - i)) & 1)
            grid[8][i] = b
        grid[8][7] = bool((fmt >> 8) & 1)
        grid[8][8] = bool((fmt >> 7) & 1)
        grid[7][8] = bool((fmt >> 6) & 1)
        for i in range(6):
            grid[5 - i][8] = bool((fmt >> (5 - i)) & 1)
        for i in range(7):
            grid[n - 1 - i][8] = bool((fmt >> (14 - i)) & 1)
        for i in range(8):
            grid[8][n - 8 + i] = bool((fmt >> (7 - i)) & 1)

    best_mat: list[list[bool]] | None = None
    best_pen = 10**9
    for mask in range(8):
        cand = [
            [(mod[r][c] ^ _qr_mask_cond(mask, r, c)) if not func[r][c] else mod[r][c] for c in range(n)]
            for r in range(n)
        ]
        _apply_format(cand, _qr_format_bits(mask))
        pen = _qr_penalty(cand)
        if pen < best_pen:
            best_pen = pen
            best_mat = cand

    assert best_mat is not None
    b = max(0, int(border))
    full_w = n + 2 * b
    out: list[list[bool]] = [[False] * full_w for _ in range(b)]
    for row in best_mat:
        out.append([False] * b + row + [False] * b)
    out.extend([[False] * full_w for _ in range(b)])
    return out


def build_qr_matrix(data: str) -> list[list[bool]]:
    """Build a compact boolean QR code module matrix (True=dark module) with zero hard deps."""
    try:
        import qrcode
        from qrcode.constants import ERROR_CORRECT_M

        qr = qrcode.QRCode(
            version=None,
            error_correction=ERROR_CORRECT_M,
            box_size=1,
            border=2,
        )
        qr.add_data(str(data))
        qr.make(fit=True)
        return [[bool(cell) for cell in row] for row in qr.get_matrix()]
    except ImportError:
        return encode_qr_pure_python(data, border=2)


def _find_adb_bin(adb_bin: str | None = None) -> str | None:
    if adb_bin:
        return shutil.which(adb_bin)
    for cand in ("adb", "/usr/local/bin/adb", "/usr/bin/adb"):
        found = shutil.which(cand)
        if found:
            return found
    return None


def list_adb_devices(*, adb_bin: str | None = None, timeout: float = 4.0) -> list[dict[str, str]]:
    """List USB-attached Android / GrapheneOS phones reported by `adb devices -l`."""
    exe = _find_adb_bin(adb_bin)
    if not exe:
        return []
    try:
        proc = subprocess.run(
            [exe, "devices", "-l"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    devices: list[dict[str, str]] = []
    for raw_ln in (proc.stdout or "").splitlines():
        ln = raw_ln.strip()
        if not ln or ln.startswith("List of devices") or ln.startswith("*"):
            continue
        parts = ln.split()
        if len(parts) < 2:
            continue
        info: dict[str, str] = {"serial": parts[0], "state": parts[1], "model": "", "product": "", "device": ""}
        for tok in parts[2:]:
            if ":" in tok:
                k, _, v = tok.partition(":")
                if k in ("model", "product", "device"):
                    info[k] = v
        devices.append(info)
    return devices


def pair_usb_adb_phone(
    port: int,
    token: str,
    *,
    serial: str | None = None,
    launch_browser: bool = True,
    adb_bin: str | None = None,
    timeout: float = 6.0,
) -> dict[str, Any]:
    """Bridge a USB-C Android / GrapheneOS phone to the VTG server via `adb reverse`.

    Tunneling `tcp:<port> -> tcp:<port>` gives the phone a W3C Secure Context at
    `http://127.0.0.1:<port>/c/<token>` (< 1 ms USB-C latency, works offline/airplane mode,
    and unlocks hardware Gyroscope / Tilt steering in GrapheneOS Vanadium & Chrome).
    Strictly fail-closed: never bypasses USB debugging authorization prompts.
    """
    exe = _find_adb_bin(adb_bin)
    if not exe:
        return {
            "ok": False,
            "contract": VTG_PHONE_CONTRACT,
            "status": "adb_missing",
            "error": "ADB binary not found. Install android-tools-adb or scan the QR code.",
            **constitutional_metadata(),
        }
    if int(port) <= 0 or not str(token).strip():
        return {
            "ok": False,
            "contract": VTG_PHONE_CONTRACT,
            "status": "server_not_ready",
            "error": "VTG phone controller server is not running yet.",
            **constitutional_metadata(),
        }

    devs = list_adb_devices(adb_bin=exe, timeout=min(4.0, timeout))
    if not devs:
        return {
            "ok": False,
            "contract": VTG_PHONE_CONTRACT,
            "status": "no_device",
            "devices": [],
            "error": "No USB phone detected. Plug in USB-C cable and enable USB Debugging (or use Camera QR mode).",
            **constitutional_metadata(),
        }

    ready = [d for d in devs if d.get("state") == "device"]
    if serial:
        ready = [d for d in ready if d.get("serial") == serial]
    if not ready:
        unauth = [d for d in devs if d.get("state") == "unauthorized"]
        if unauth:
            return {
                "ok": False,
                "contract": VTG_PHONE_CONTRACT,
                "status": "unauthorized",
                "devices": devs,
                "error": "Phone plugged in over USB but waiting for authorization: tap Allow USB Debugging on your phone.",
                **constitutional_metadata(),
            }
        return {
            "ok": False,
            "contract": VTG_PHONE_CONTRACT,
            "status": "offline",
            "devices": devs,
            "error": "USB phone detected but offline/unavailable. Unlock phone and reconnect USB-C.",
            **constitutional_metadata(),
        }

    target = ready[0]
    ser = target["serial"]
    model = target.get("model") or target.get("device") or "Android"
    usb_url = f"http://127.0.0.1:{int(port)}/c/{str(token).strip()}"

    try:
        rev = subprocess.run(
            [exe, "-s", ser, "reverse", f"tcp:{int(port)}", f"tcp:{int(port)}"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {
            "ok": False,
            "contract": VTG_PHONE_CONTRACT,
            "status": "reverse_failed",
            "serial": ser,
            "model": model,
            "error": f"adb reverse failed: {exc}",
            **constitutional_metadata(),
        }
    if rev.returncode != 0:
        return {
            "ok": False,
            "contract": VTG_PHONE_CONTRACT,
            "status": "reverse_failed",
            "serial": ser,
            "model": model,
            "error": (rev.stderr or rev.stdout or "adb reverse returned non-zero").strip(),
            **constitutional_metadata(),
        }

    launched = False
    launch_detail = ""
    if launch_browser:
        try:
            am = subprocess.run(
                [exe, "-s", ser, "shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", usb_url],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            launched = am.returncode == 0
            launch_detail = (am.stdout or am.stderr or "").strip()
        except (OSError, subprocess.SubprocessError) as exc:
            launch_detail = str(exc)

    payload: dict[str, Any] = {
        "ok": True,
        "contract": VTG_PHONE_CONTRACT,
        "status": "paired_usb_adb",
        "serial": ser,
        "model": model,
        "port": int(port),
        "usb_url": usb_url,
        "secure_context": True,
        "launched": launched,
        "launch_detail": launch_detail,
        **constitutional_metadata(),
    }
    payload["sha384"] = canonical_sha384(payload)
    return payload


def render_qr_ascii(matrix: list[list[bool]]) -> str:
    """Render a QR matrix compactly using half-block UTF-8 characters for terminal display."""
    if not matrix:
        return ""
    rows = len(matrix)
    cols = len(matrix[0])
    lines: list[str] = []
    for r in range(0, rows, 2):
        line_chars: list[str] = []
        top = matrix[r]
        bot = matrix[r + 1] if (r + 1) < rows else [False] * cols
        for c in range(cols):
            t, b = top[c], bot[c]
            if t and b:
                line_chars.append("\u2588")
            elif t and not b:
                line_chars.append("\u2580")
            elif not t and b:
                line_chars.append("\u2584")
            else:
                line_chars.append(" ")
        lines.append("".join(line_chars))
    return "\n".join(lines)


def _clamp(v: Any, lo: float = -1.0, hi: float = 1.0) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(f):
        return 0.0
    return max(lo, min(hi, f))


# ---------------------------------------------------------------------------
# Minimal Zero-Dependency RFC 6455 WebSocket Frame Codec
# ---------------------------------------------------------------------------

def ws_compute_accept(sec_key: str) -> str:
    digest = hashlib.sha1((sec_key.strip() + _WS_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def ws_encode_frame(payload: bytes, *, opcode: int = 0x1) -> bytes:
    """Encode an unmasked server->client WebSocket frame (RFC 6455)."""
    n = len(payload)
    hdr = bytearray([0x80 | (opcode & 0x0F)])
    if n < 126:
        hdr.append(n)
    elif n < 65536:
        hdr.append(126)
        hdr.extend(struct.pack("!H", n))
    else:
        hdr.append(127)
        hdr.extend(struct.pack("!Q", n))
    return bytes(hdr) + payload


def ws_try_decode_frame(buf: bytearray) -> tuple[int, bytes, int] | None:
    """Try decoding one RFC 6455 frame from buf. Returns (opcode, payload, consumed_bytes) or None."""
    if len(buf) < 2:
        return None
    b0, b1 = buf[0], buf[1]
    opcode = b0 & 0x0F
    masked = bool(b1 & 0x80)
    length = b1 & 0x7F
    idx = 2
    if length == 126:
        if len(buf) < 4:
            return None
        length = struct.unpack("!H", buf[2:4])[0]
        idx = 4
    elif length == 127:
        if len(buf) < 10:
            return None
        length = struct.unpack("!Q", buf[2:10])[0]
        idx = 10
    if length > 65536:
        # Reject oversized frames immediately
        return (0x8, b"", len(buf))
    mask_len = 4 if masked else 0
    total = idx + mask_len + length
    if len(buf) < total:
        return None
    if masked:
        mask = buf[idx : idx + 4]
        raw = buf[idx + 4 : total]
        data = bytes(raw[i] ^ mask[i & 3] for i in range(length))
    else:
        data = bytes(buf[idx:total])
    return (opcode, data, total)


# ---------------------------------------------------------------------------
# Self-Contained Zero-CDN Mobile Aurora Chill Glass-Cockpit Controller Page
# ---------------------------------------------------------------------------

def render_phone_controller_html(token: str, *, initial_view: str = "pad") -> str:
    """Generate the self-contained mobile controller + Stereoscopic 3D VR MiG-41 ZSh-10X Headset HUD HTML5 UI."""
    safe_tok = json.dumps(str(token))
    iv = str(initial_view or "pad").strip().lower()
    if iv not in ("pad", "mig_hud", "vr_sbs"):
        iv = "pad"
    safe_view = json.dumps(iv)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="theme-color" content="#000000">
<title>Nuclide Research ||| · GEM-N VTG MiG-41 3D VR Headset &amp; Pad</title>
<style>
*{{box-sizing:border-box;-webkit-tap-highlight-color:transparent;user-select:none;-webkit-user-select:none;touch-action:none}}
html,body{{margin:0;padding:0;width:100%;height:100%;overflow:hidden;background:#000000;color:#F8FAFC;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif}}
.triad{{height:2px;width:100%;background:linear-gradient(90deg,#1D4ED8 0%,#60A5FA 28%,rgba(229,231,235,.55) 50%,#F472B6 72%,#EC4899 100%)}}
.wrap{{display:flex;flex-direction:column;height:calc(100% - 2px);padding:env(safe-area-inset-top,6px) 10px env(safe-area-inset-bottom,8px) 10px;gap:7px;background:radial-gradient(circle at 50% 0%,#0E1422 0%,#000000 70%)}}
.top{{display:flex;align-items:center;justify-content:space-between;background:#0A0D14;border:1px solid rgba(255,255,255,.12);border-radius:12px;padding:6px 11px;gap:8px}}
.brand{{font-weight:700;font-size:12px;letter-spacing:.3px;color:#FFFFFF;white-space:nowrap}}
.brand b{{color:#60A5FA}} .brand s{{color:#E5E7EB;text-decoration:none}} .brand i{{color:#F472B6;font-style:normal}}
.pill{{font-size:10.5px;font-weight:700;padding:3px 9px;border-radius:999px;background:rgba(29,78,216,.22);border:1px solid rgba(96,165,250,.55);color:#93C5FD;white-space:nowrap}}
.pill.warn{{background:rgba(236,72,153,.16);border-color:rgba(244,114,182,.6);color:#F9A8D4}}
.vr-switch{{display:grid;grid-template-columns:1fr 1.15fr 1.3fr;gap:5px}}
.btn.vr-mig{{background:rgba(16,185,129,.18);border-color:rgba(50,246,158,.58);color:#6EE7B7;font-weight:700}}
.btn.vr-sbs{{background:linear-gradient(90deg,rgba(29,78,216,.36),rgba(16,185,129,.26),rgba(236,72,153,.32));border-color:#32F69E;color:#FFFFFF;font-weight:800;letter-spacing:.3px}}
.vr-overlay{{position:fixed;inset:0;z-index:999;background:#000000;display:none;flex-direction:column}}
.vr-overlay.active{{display:flex}}
#vrCanvas{{position:absolute;inset:0;width:100%;height:100%;display:block;background:#000000}}
.vr-bar{{position:relative;z-index:10;display:flex;align-items:center;justify-content:space-between;gap:4px;padding:4px 8px;background:rgba(6,10,16,.78);border-bottom:1px solid rgba(50,246,158,.32);flex-wrap:wrap;transition:opacity .25s ease}}
.vr-bar.dim{{opacity:.16}}
.vr-bar:hover,.vr-bar:active{{opacity:1}}
.vr-btn{{background:rgba(12,18,28,.88);border:1px solid rgba(50,246,158,.45);border-radius:999px;color:#A7F3D0;font-size:10px;font-weight:700;padding:4px 8px;cursor:pointer;white-space:nowrap}}
.vr-btn.on{{background:rgba(50,246,158,.24);border-color:#32F69E;color:#FFFFFF}}
.vr-btn.fire{{background:rgba(236,72,153,.28);border-color:#F472B6;color:#FFFFFF}}
.vr-btn.blue{{background:rgba(37,99,235,.28);border-color:#60A5FA;color:#E0F2FE}}
.vr-read{{font-size:10px;font-weight:700;color:#32F69E;font-family:monospace;padding:0 4px;white-space:nowrap}}
.telem{{display:grid;grid-template-columns:repeat(4,1fr);gap:5px}}
.kpi{{background:#0A0D14;border:1px solid rgba(255,255,255,.10);border-radius:10px;padding:4px 6px;text-align:center}}
.kpi .k{{font-size:8.5px;color:#8E96A4;letter-spacing:.6px;text-transform:uppercase}}
.kpi .v{{font-size:12.5px;font-weight:700;color:#FFFFFF;margin-top:1px;font-variant-numeric:tabular-nums}}
.modes{{display:grid;grid-template-columns:repeat(4,1fr);gap:5px}}
.btn{{background:#0F131E;border:1px solid rgba(255,255,255,.13);border-radius:999px;color:#C8CDD6;font-size:10.5px;font-weight:600;padding:7px 4px;text-align:center;cursor:pointer}}
.btn:active,.btn.on{{background:rgba(29,78,216,.32);border-color:#60A5FA;color:#FFFFFF}}
.btn.mint{{border-color:rgba(96,165,250,.45);color:#93C5FD;background:rgba(29,78,216,.16)}}
.btn.lav{{border-color:rgba(255,255,255,.22);color:#FFFFFF;background:#151A28}}
.btn.mars{{border-color:rgba(244,114,182,.42);color:#F9A8D4;background:rgba(236,72,153,.14)}}
.btn.mars.on,.btn.mars:active{{background:rgba(236,72,153,.36);border-color:#F472B6;color:#FFFFFF}}
.btn.cta{{background:#FFFFFF;border-color:#FFFFFF;color:#000000;font-weight:700}}
.chat-row{{display:flex;gap:6px;align-items:center}}
.chat-in{{flex:1;min-width:0;background:#0F131E;border:1px solid rgba(255,255,255,.16);border-radius:999px;color:#FFFFFF;font-size:12px;padding:7px 12px;outline:none;user-select:text;-webkit-user-select:text;touch-action:auto}}
.chat-in:focus{{border-color:#60A5FA}}
.deck{{flex:1;display:grid;grid-template-columns:1.35fr 1fr;gap:8px;min-height:0;align-items:stretch}}
.pad-box{{position:relative;background:#0A0D14;border:1px solid rgba(255,255,255,.12);border-radius:16px;display:flex;align-items:center;justify-content:center;overflow:hidden}}
.pad-lbl{{position:absolute;top:7px;left:11px;font-size:9.5px;font-weight:700;color:#60A5FA;letter-spacing:.7px;opacity:.92;pointer-events:none}}
.pad-sub{{position:absolute;bottom:7px;left:0;right:0;text-align:center;font-size:9.5px;color:#8E96A4;pointer-events:none}}
.ring{{position:relative;width:min(52vw,205px);height:min(52vw,205px);max-height:82%;aspect-ratio:1/1;border-radius:50%;border:1.5px solid rgba(96,165,250,.45);background:radial-gradient(circle,rgba(59,130,246,.12) 0%,rgba(8,11,17,.92) 72%);box-shadow:inset 0 0 24px rgba(236,72,153,.12)}}
.cross-h,.cross-v{{position:absolute;background:rgba(255,255,255,.14);pointer-events:none}}
.cross-h{{left:10%;right:10%;top:50%;height:1px}}
.cross-v{{top:10%;bottom:10%;left:50%;width:1px}}
.knob{{position:absolute;left:50%;top:50%;width:60px;height:60px;margin:-30px 0 0 -30px;border-radius:50%;background:radial-gradient(circle at 35% 30%,#60A5FA,#1D4ED8 74%);border:2px solid #FFFFFF;box-shadow:0 0 20px rgba(96,165,250,.55);pointer-events:none;transition:transform 40ms linear}}
.right-col{{display:flex;flex-direction:column;gap:7px;min-height:0}}
.thr-box{{flex:1;position:relative;background:#0A0D14;border:1px solid rgba(255,255,255,.12);border-radius:16px;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:22px 10px 14px 10px}}
.thr-track{{position:relative;width:42px;height:100%;min-height:80px;border-radius:999px;background:#0F131E;border:1px solid rgba(255,255,255,.16);overflow:hidden}}
.thr-fill{{position:absolute;left:0;right:0;bottom:0;height:50%;background:linear-gradient(0deg,#1D4ED8,#60A5FA,#F472B6);opacity:.82;pointer-events:none}}
.thr-thumb{{position:absolute;left:4px;right:4px;height:16px;border-radius:999px;background:#FFFFFF;top:50%;margin-top:-8px;box-shadow:0 0 12px rgba(96,165,250,.75);pointer-events:none}}
.yaw-row{{display:grid;grid-template-columns:1fr 1fr;gap:5px}}
.yaw-btn{{padding:9px 4px;font-size:11px}}
.actions{{display:grid;grid-template-columns:repeat(4,1fr);gap:5px}}
.actions .btn{{min-height:36px;display:flex;align-items:center;justify-content:center}}
@media (orientation:landscape) and (max-height:520px){{
  .wrap{{gap:4px;padding:5px 10px}}
  .kpi{{padding:3px 5px}} .kpi .v{{font-size:11.5px}}
  .btn{{padding:5px 3px;font-size:10px}}
  .actions .btn{{min-height:30px}}
  .ring{{width:min(36vh,165px);height:min(36vh,165px)}}
  .knob{{width:48px;height:48px;margin:-24px 0 0 -24px}}
}}
</style>
</head>
<body>
<div class="triad"></div>
<div class="wrap">
  <div class="top">
    <div class="brand">Nuclide Research <b>|</b><s>|</s><i>|</i> · VTG PAD</div>
    <div id="linkPill" class="pill warn">LINKING...</div>
  </div>

  <div class="vr-switch">
    <button id="btnViewPad" class="btn on">Touch Pad</button>
    <button id="btnViewMigHud" class="btn vr-mig">MiG-41 HUD</button>
    <button id="btnViewVrSbs" class="btn vr-sbs">3D VR Headset</button>
  </div>

  <div class="telem">
    <div class="kpi"><div class="k">HDG / MODE</div><div id="kHdg" class="v">---</div></div>
    <div class="kpi"><div class="k">SPEED / ALT</div><div id="kAlt" class="v">---</div></div>
    <div class="kpi"><div class="k">A_tau / Phi_4</div><div id="kOm" class="v">---</div></div>
    <div class="kpi"><div class="k">LOCK / SRV</div><div id="kSrv" class="v">---</div></div>
  </div>

  <div class="modes">
    <button class="btn mars" data-mode="hangout_walk">Walk Hangout</button>
    <button class="btn mint" data-mode="space_station">Station Ring</button>
    <button class="btn lav" data-mode="planetary_landing">Land Colony</button>
    <button class="btn" data-mode="solar_flight">Solar Space</button>
  </div>

  <div class="modes">
    <button class="btn mars" data-preset="midnight_obsidian">Midnight</button>
    <button class="btn mars" data-preset="cyber_aurora">Cyber Aurora</button>
    <button class="btn lav" data-ring="obsidian_spire">4x Spire Ring</button>
    <button class="btn lav" data-build="bio_dome">+ Bio-Dome</button>
  </div>

  <div class="modes">
    <button class="btn" data-mode="mars_launch">Mars Launch</button>
    <button class="btn" data-mode="mars_edl">Mars EDL</button>
    <button class="btn mint" data-act="mars_stage_flip">Stage / Flip</button>
    <button class="btn mint" data-act="solar_next">Next Planet</button>
  </div>

  <div class="chat-row">
    <input id="chatInput" class="chat-in" type="text" placeholder="Chat with Antigravity / Zoe or type /build spire, /gemn violet..." autocomplete="off">
    <button id="chatSend" class="btn cta" style="padding:7px 14px">Send</button>
  </div>

  <div class="deck">
    <div id="stickBox" class="pad-box">
      <div id="stickLbl" class="pad-lbl">FLIGHT / WALK STICK</div>
      <div id="stickRing" class="ring">
        <div class="cross-h"></div>
        <div class="cross-v"></div>
        <div id="stickKnob" class="knob"></div>
      </div>
      <div id="stickSub" class="pad-sub">Touch &amp; drag · Release to center</div>
    </div>

    <div class="right-col">
      <div id="thrBox" class="thr-box">
        <div id="thrLbl" class="pad-lbl">THROTTLE</div>
        <div id="thrTrack" class="thr-track">
          <div id="thrFill" class="thr-fill"></div>
          <div id="thrThumb" class="thr-thumb"></div>
        </div>
        <div id="thrVal" class="pad-sub">NEUTRAL</div>
      </div>
      <div class="yaw-row">
        <button id="yawL" class="btn yaw-btn">TURN L</button>
        <button id="yawR" class="btn yaw-btn">TURN R</button>
      </div>
      <div class="yaw-row">
        <button id="btnLevel" class="btn mint">LEVEL</button>
        <button class="btn lav" data-act="toggle_tour">TOUR</button>
      </div>
    </div>
  </div>

  <div class="actions">
    <button class="btn lav" data-emote="wave">Wave</button>
    <button class="btn lav" data-act="toggle_follow">Follow Me</button>
    <button class="btn lav" data-act="toggle_gather">Gather Squad</button>
    <button class="btn mint" data-act="solar_cruise">Super-Cruise</button>
    <button class="btn mint" data-act="cycle_aircraft">Next Jet</button>
    <button class="btn mint" data-act="toggle_helmet_visor">Helmet AR</button>
  </div>

  <div class="actions">
    <button class="btn cyan" data-act="unified_action">Seamless [E]</button>
    <button class="btn lav" data-act="toggle_odyssey">Grand Odyssey</button>
    <button class="btn mint" data-act="toggle_allone">All-One</button>
    <button class="btn mars" data-act="toggle_dogfight">Dogfight</button>
    <button class="btn rose" data-act="dogfight_guns">20mm Guns</button>
    <button class="btn rose" data-act="fire_sim">Fox-2/APN</button>
    <button class="btn mint" data-act="dogfight_flare">Flares</button>
    <button class="btn lav" data-act="cycle_pilot">Valkyrie</button>
  </div>
  <div class="actions">
    <button class="btn cyan" data-act="cycle_weapon">Next Weap</button>
    <button class="btn cyan" data-act="toggle_palantir">Palantir Geo</button>
    <button class="btn lav" data-act="cycle_fbw">FBW Law</button>
    <button class="btn mint" data-act="vr_recenter">VR Zero</button>
    <button class="btn rose" data-act="select_ag_x1">AG-X1</button>
    <button class="btn cyan" data-act="select_helios">Helios</button>
    <button class="btn mars" data-act="brach_launch">1g Flip-Burn</button>
    <button class="btn mint" data-act="cycle_nasa_mission">NASA DSN</button>
    <button class="btn cyan" data-act="dock_station">3D Dock</button>
    <button class="btn rose" data-act="cycle_formation">4-Ship Wing</button>
    <button class="btn lav" data-act="porkchop_toggle">Porkchop</button>
    <button class="btn rose" data-act="select_v5_carrier">AG-V5</button>
    <button class="btn rose" data-act="toggle_friends">AI Friends</button>
    <button class="btn cyan" data-act="cycle_world">Zoe World</button>
    <button class="btn" data-act="toggle_minimal_hud">Min HUD</button>
  </div>

  <div class="actions">
    <button id="btnTilt" class="btn mint">Tilt: Off</button>
    <button class="btn lav" data-act="cycle_site">Next World</button>
    <button class="btn mint" data-act="photo_snap">Snap Photo</button>
    <button class="btn" data-act="solar_toggle_cern">CERN RAD</button>
    <button class="btn" data-act="toggle_audio">Audio</button>
    <button class="btn lav" data-mode="black_hole">Black Hole</button>
  </div>
</div>

<!-- Full-Screen Phone MiG-41 ZSh-10X HUD & Stereoscopic 3D VR Headset Overlay -->
<div id="vrOverlay" class="vr-overlay">
  <canvas id="vrCanvas"></canvas>
  <div id="vrBar" class="vr-bar">
    <div style="display:flex;gap:4px;align-items:center;flex-wrap:wrap">
      <button id="vrExit" class="vr-btn">PAD</button>
      <button id="vrToggleSbs" class="vr-btn on">3D SBS</button>
      <button id="vrSelectMig" class="vr-btn on">MiG-41</button>
      <button id="vrGyroBtn" class="vr-btn blue">GYRO</button>
      <button id="vrRecenter" class="vr-btn blue">RECENTER</button>
      <button id="vrIpdDown" class="vr-btn">IPD-</button>
      <span id="vrIpdLbl" class="vr-read">64mm</span>
      <button id="vrIpdUp" class="vr-btn">IPD+</button>
      <button id="vrLensBtn" class="vr-btn on">LENS</button>
      <button id="vrFullBtn" class="vr-btn">FULL</button>
      <button id="vrDogfightBtn" class="vr-btn fire">DOGFIGHT</button>
      <button id="vrGunsBtn" class="vr-btn fire">GUNS</button>
      <button id="vrFireBtn" class="vr-btn fire">FOX-2</button>
      <button id="vrFlareBtn" class="vr-btn blue">FLARE</button>
    </div>
    <span id="vrSyncBadge" class="vr-read">VR SYNC · ZSh-10X</span>
  </div>
</div>

<script>
(function(){{
  const TOKEN = {safe_tok};
  const INITIAL_VIEW = {safe_view};
  const IS_USB = (location.hostname === '127.0.0.1' || location.hostname === 'localhost');
  const LINK_PREFIX = IS_USB ? 'USB <1ms · ' : 'WIFI · ';
  const pill = document.getElementById('linkPill');
  const kHdg = document.getElementById('kHdg');
  const kAlt = document.getElementById('kAlt');
  const kOm  = document.getElementById('kOm');
  const kSrv = document.getElementById('kSrv');
  const stickBox = document.getElementById('stickBox');
  const stickRing = document.getElementById('stickRing');
  const stickKnob = document.getElementById('stickKnob');
  const stickLbl = document.getElementById('stickLbl');
  const stickSub = document.getElementById('stickSub');
  const thrBox = document.getElementById('thrBox');
  const thrTrack = document.getElementById('thrTrack');
  const thrFill = document.getElementById('thrFill');
  const thrThumb = document.getElementById('thrThumb');
  const thrLbl = document.getElementById('thrLbl');
  const thrVal = document.getElementById('thrVal');
  const btnTilt = document.getElementById('btnTilt');
  const btnInv = document.getElementById('btnInv') || {{addEventListener:function(){{}},textContent:'',classList:{{toggle:function(){{}}}}}};

  const st = {{pitch:0, roll:0, yaw:0, throttle:0, level:0, invertY:false, active:false, mode:'orbit'}};
  let ws = null;
  let wsOk = false;
  let stickTid = null;
  let thrTid = null;
  let tiltOn = false;
  let tiltZero = null;
  let tiltEvents = 0;
  let tiltRoll = 0;
  let tiltPitch = 0;

  function vib(ms){{ try{{ if(navigator.vibrate) navigator.vibrate(ms); }}catch(_e){{}} }}

  function setStatus(txt, ok){{
    pill.textContent = txt;
    pill.className = ok ? 'pill' : 'pill warn';
  }}

  function connectWS(){{
    const proto = (location.protocol === 'https:') ? 'wss:' : 'ws:';
    const url = proto + '//' + location.host + '/ws?token=' + encodeURIComponent(TOKEN);
    try{{
      ws = new WebSocket(url);
      ws.onopen = function(){{ wsOk = true; setStatus(LINK_PREFIX + 'WS LIVE', true); sendPacket(); }};
      ws.onclose = function(){{ wsOk = false; setStatus(LINK_PREFIX + 'HTTP', false); setTimeout(connectWS, 1800); }};
      ws.onerror = function(){{ wsOk = false; }};
      ws.onmessage = function(ev){{
        try{{
          const msg = JSON.parse(ev.data);
          applyTelemetry(msg);
        }}catch(_e){{}}
      }};
    }}catch(_e){{
      wsOk = false;
      setStatus(LINK_PREFIX + 'HTTP', false);
    }}
  }}

  // Latest full jet telemetry snapshot synced live from desktop VTG simulator
  let jetTelem = {{
    mode: 'cockpit',
    aircraft_id: 'mig41',
    aircraft_short: 'MiG-41',
    aircraft_name: 'MiG-41 PAK DP (Izdeliye 41)',
    aircraft_gen: 'Gen 6+',
    helmet_name: 'ZSh-10X AR',
    is_mig41: true,
    hdg_deg: 270,
    pitch_deg: 2.0,
    roll_deg: 0.0,
    mach: 4.30,
    alt_km: 42.5,
    agl_km: 42.5,
    speed_kms: 1.28,
    vsi_fpm: 0,
    gz: 1.0,
    gx: 0.4,
    skin_temp_k: 940,
    rcs_dbsm: -24.0,
    plasma_stealth_on: true,
    propulsion_stage: 'PULSE-DET HYPERSONIC',
    radar_range_km: 600,
    radar_sweep_deg: 0,
    radar_tracks: [
      {{id:'HGV-01', az_deg:-16, el_deg:9.5, range_km:182, alt_km:46.5, mach:8.2, weapon_rec:'R-37M', zone:'IN_NEZ', cep_50_m:1.8, pk_pct:94, locked:true}},
      {{id:'TBM-04', az_deg:19, el_deg:13.0, range_km:124, alt_km:31.0, mach:4.8, weapon_rec:'R-37M', zone:'IN_NEZ', cep_50_m:2.1, pk_pct:91, locked:false}},
      {{id:'STRATO-B7', az_deg:-3, el_deg:2.5, range_km:265, alt_km:19.2, mach:2.4, weapon_rec:'R-37M', zone:'IN_WEZ', cep_50_m:2.9, pk_pct:82, locked:false}}
    ],
    weapon_name: 'R-37M PAK-DP',
    wez_zone: 'IN_NEZ',
    cep_50_m: 1.8,
    pk_pct: 94.0,
    a_tau: 1,
    phi4: 0.94,
    lyapunov_v: 0.012,
    crlb_gdop_m: 3.4,
    unified_stage: 'Earth Flight',
    vr_hms_locked_id: ''
  }};

  function applyTelemetry(m){{
    if(!m || typeof m !== 'object') return;
    Object.assign(jetTelem, m);
    if(m.mode){{
      st.mode = m.mode;
      const isOrb = (m.mode === 'orbit' || m.mode === 'mars_orbit' || m.mode === 'mars_transfer');
      stickLbl.textContent = (m.mode === 'solar_flight') ? '6-DOF SPACECRAFT · PITCH / ROLL' : (isOrb ? 'ORBITAL CAMERA · PAN / TILT' : ((m.mode === 'mars_launch' || m.mode === 'mars_edl') ? 'STARSHIP GNC · PITCH / BANK' : 'FLIGHT STICK · PITCH / ROLL'));
      thrLbl.textContent = (m.mode === 'solar_flight') ? 'WARP DRIVE' : (isOrb ? 'ORBIT ZOOM' : 'RAPTOR THR');
      document.querySelectorAll('[data-mode]').forEach(function(b){{
        b.classList.toggle('on', b.getAttribute('data-mode') === m.mode);
      }});
    }}
    if(m.solar_active){{
      kHdg.textContent = String(m.dominant_name || 'EARTH').toUpperCase();
      kAlt.textContent = ((m.speed_kms || 0) >= 1000 ? ((m.speed_kms/1000).toFixed(1) + 'Mm/s') : ((m.speed_kms || 0).toFixed(1) + 'km/s'));
      const d = Number(m.dose_rate_msv_day || 0);
      kOm.textContent = (d >= 100 ? Math.round(d) : d.toFixed(2)) + 'mSv/d';
      kSrv.textContent = (m.light_delay_min || 0).toFixed(1) + 'm LT';
      return;
    }}
    if(m.mars_active){{
      if(m.mode === 'mars_transfer'){{
        kHdg.textContent = 'DAY ' + Math.round(m.transit_days || 0) + '/' + Math.round(m.tof_days || 259);
        kAlt.textContent = (m.light_delay_min || 0).toFixed(1) + 'm LT';
        kOm.textContent = (m.time_warp || 1).toFixed(1) + 'x WARP';
        kSrv.textContent = 'JPL ORRERY';
      }}else{{
        kHdg.textContent = 'T+' + Math.round(m.met_s || 0) + 's S' + (m.stage || 1);
        kAlt.textContent = Math.round(m.vel_m_s || 0) + 'm/s ' + (m.alt_km || 0).toFixed(1) + 'k';
        kOm.textContent = (m.mode === 'mars_edl') ? (Math.round(m.t_tile_k || 0) + 'K TPS') : ((m.q_kpa || 0).toFixed(1) + 'kPa Q');
        kSrv.textContent = 'PROP ' + Math.round(m.prop_pct || 0) + '%';
      }}
      return;
    }}
    if(typeof m.hdg_deg === 'number') kHdg.textContent = String(Math.round(m.hdg_deg)).padStart(3,'0') + '° ' + (m.mode || '').slice(0,3).toUpperCase();
    if(typeof m.mach === 'number' && typeof m.alt_km === 'number'){{
      kAlt.textContent = (m.mode === 'orbit') ? (m.alt_km.toFixed(0) + 'km') : ('M' + m.mach.toFixed(2) + ' ' + m.alt_km.toFixed(1) + 'k');
    }}
    if(typeof m.a_tau === 'number' && typeof m.phi4 === 'number'){{
      kOm.textContent = 'A' + m.a_tau + ' · ' + m.phi4.toFixed(2);
    }}
    if(m.focus_beacon !== undefined){{
      const srv = (m.srv_up !== undefined) ? (m.srv_up + '/' + m.srv_tot) : '12/12';
      kSrv.textContent = String(m.focus_beacon || 'ALL').toUpperCase().slice(0,5) + ' ' + srv;
    }}
  }}

  function sendPacket(action, params){{
    const pkt = {{
      type: action ? 'action' : 'axes',
      pitch: Number((st.invertY ? -st.pitch : st.pitch).toFixed(3)),
      roll: Number(st.roll.toFixed(3)),
      yaw: Number(st.yaw.toFixed(3)),
      throttle: Number(st.throttle.toFixed(3)),
      level: st.level ? 1 : 0,
      t_ms: Date.now()
    }};
    if(action){{ pkt.action = action; pkt.params = params || {{}}; }}
    const body = JSON.stringify(pkt);
    if(wsOk && ws && ws.readyState === 1){{
      ws.send(body);
    }}else{{
      fetch('/api/input?token=' + encodeURIComponent(TOKEN), {{
        method: 'POST',
        headers: {{'Content-Type': 'application/json'}},
        body: body
      }}).then(function(r){{ return r.ok ? r.json() : null; }}).then(function(d){{
        if(d && d.telemetry) applyTelemetry(d.telemetry);
        if(d && d.ok && !wsOk) setStatus('HTTP LINKED', true);
      }}).catch(function(){{}});
    }}
  }}

  // Virtual Analog Flight Stick (multi-touch safe)
  function updateStick(clientX, clientY){{
    const r = stickRing.getBoundingClientRect();
    const cx = r.left + r.width * 0.5;
    const cy = r.top + r.height * 0.5;
    const maxR = Math.max(24, r.width * 0.44);
    let dx = (clientX - cx) / maxR;
    let dy = (clientY - cy) / maxR;
    const mag = Math.hypot(dx, dy);
    if(mag > 1.0){{ dx /= mag; dy /= mag; }}
    st.roll = (Math.abs(dx) < 0.06) ? 0 : dx;
    st.pitch = (Math.abs(dy) < 0.06) ? 0 : dy;
    stickKnob.style.transform = 'translate(' + (dx * maxR * 0.78).toFixed(1) + 'px,' + (dy * maxR * 0.78).toFixed(1) + 'px)';
  }}
  function resetStick(){{
    st.roll = 0; st.pitch = 0;
    stickKnob.style.transform = 'translate(0px,0px)';
  }}
  stickBox.addEventListener('pointerdown', function(e){{
    e.preventDefault(); stickBox.setPointerCapture(e.pointerId);
    stickTid = e.pointerId; updateStick(e.clientX, e.clientY); vib(8);
  }});
  stickBox.addEventListener('pointermove', function(e){{
    if(e.pointerId !== stickTid) return;
    e.preventDefault(); updateStick(e.clientX, e.clientY);
  }});
  function endStick(e){{
    if(e.pointerId !== stickTid) return;
    stickTid = null; resetStick(); sendPacket();
  }}
  stickBox.addEventListener('pointerup', endStick);
  stickBox.addEventListener('pointercancel', endStick);

  // Vertical Throttle / Orbit Zoom Slider
  function updateThr(clientY){{
    const r = thrTrack.getBoundingClientRect();
    const frac = Math.max(0, Math.min(1, 1.0 - (clientY - r.top) / Math.max(1, r.height)));
    const val = (frac - 0.5) * 2.0; // -1..+1
    st.throttle = (Math.abs(val) < 0.08) ? 0 : val;
    thrFill.style.height = (frac * 100).toFixed(1) + '%';
    thrThumb.style.top = ((1.0 - frac) * 100).toFixed(1) + '%';
    thrVal.textContent = (st.throttle > 0.08) ? ('+' + Math.round(st.throttle * 100) + '%') : ((st.throttle < -0.08) ? (Math.round(st.throttle * 100) + '%') : 'NEUTRAL');
  }}
  function resetThr(){{
    st.throttle = 0; thrFill.style.height = '50%'; thrThumb.style.top = '50%'; thrVal.textContent = 'NEUTRAL';
  }}
  thrBox.addEventListener('pointerdown', function(e){{
    e.preventDefault(); thrBox.setPointerCapture(e.pointerId);
    thrTid = e.pointerId; updateThr(e.clientY); vib(6);
  }});
  thrBox.addEventListener('pointermove', function(e){{
    if(e.pointerId !== thrTid) return;
    e.preventDefault(); updateThr(e.clientY);
  }});
  function endThr(e){{
    if(e.pointerId !== thrTid) return;
    thrTid = null; resetThr(); sendPacket();
  }}
  thrBox.addEventListener('pointerup', endThr);
  thrBox.addEventListener('pointercancel', endThr);

  function bindHold(el, onDown, onUp){{
    el.addEventListener('pointerdown', function(e){{ e.preventDefault(); el.classList.add('on'); vib(7); onDown(); sendPacket(); }});
    const rel = function(){{ el.classList.remove('on'); onUp(); sendPacket(); }};
    el.addEventListener('pointerup', rel);
    el.addEventListener('pointercancel', rel);
    el.addEventListener('pointerleave', rel);
  }}
  bindHold(document.getElementById('yawL'), function(){{ st.yaw = -1; }}, function(){{ st.yaw = 0; }});
  bindHold(document.getElementById('yawR'), function(){{ st.yaw = 1; }}, function(){{ st.yaw = 0; }});
  bindHold(document.getElementById('btnLevel'), function(){{ st.level = 1; if(tiltOn) tiltZero = null; }}, function(){{ st.level = 0; }});

  // Hardware Gyroscope / Tilt Steering (W3C Secure Context over USB 127.0.0.1 or HTTPS)
  function onDeviceOrient(ev){{
    if(!tiltOn) return;
    if(typeof ev.beta !== 'number' || typeof ev.gamma !== 'number') return;
    tiltEvents++;
    const ang = (screen.orientation && typeof screen.orientation.angle === 'number') ? screen.orientation.angle : (window.orientation || 0);
    let rRaw = ev.gamma, pRaw = ev.beta;
    if(ang === 90){{ rRaw = ev.beta; pRaw = -ev.gamma; }}
    else if(ang === 270 || ang === -90){{ rRaw = -ev.beta; pRaw = ev.gamma; }}
    if(tiltZero === null){{
      tiltZero = {{r: rRaw, p: pRaw}};
      stickSub.textContent = 'GYRO TILT LIVE · Tap LEVEL WINGS to re-zero';
    }}
    let dr = (rRaw - tiltZero.r) / 30.0;
    let dp = (pRaw - tiltZero.p) / 26.0;
    dr = Math.max(-1, Math.min(1, dr));
    dp = Math.max(-1, Math.min(1, dp));
    if(Math.abs(dr) < 0.08) dr = 0;
    if(Math.abs(dp) < 0.08) dp = 0;
    tiltRoll = tiltRoll * 0.72 + dr * 0.28;
    tiltPitch = tiltPitch * 0.72 + dp * 0.28;
    if(stickTid === null){{
      st.roll = Math.abs(tiltRoll) < 0.05 ? 0 : tiltRoll;
      st.pitch = Math.abs(tiltPitch) < 0.05 ? 0 : tiltPitch;
      const r = stickRing.getBoundingClientRect();
      const maxR = Math.max(24, r.width * 0.44);
      stickKnob.style.transform = 'translate(' + (st.roll * maxR * 0.78).toFixed(1) + 'px,' + (st.pitch * maxR * 0.78).toFixed(1) + 'px)';
    }}
  }}
  function enableTilt(){{
    tiltOn = true;
    tiltZero = null;
    tiltEvents = 0;
    tiltRoll = 0;
    tiltPitch = 0;
    btnTilt.textContent = 'Tilt: On';
    btnTilt.classList.add('on');
    stickSub.textContent = 'Calibrating gyro neutral... hold steady';
    window.addEventListener('deviceorientation', onDeviceOrient, true);
    setTimeout(function(){{
      if(tiltOn && tiltEvents === 0){{
        stickSub.textContent = 'No gyro sensor event (enable Sensors in browser) · Touch stick ready';
      }}
    }}, 1600);
  }}
  function disableTilt(){{
    tiltOn = false;
    tiltZero = null;
    tiltRoll = 0;
    tiltPitch = 0;
    window.removeEventListener('deviceorientation', onDeviceOrient, true);
    btnTilt.textContent = 'Tilt: Off';
    btnTilt.classList.remove('on');
    if(stickTid === null) resetStick();
    stickSub.textContent = 'Touch & drag to fly · Release to center';
    sendPacket();
  }}
  btnTilt.addEventListener('click', function(){{
    vib(10);
    if(tiltOn){{ disableTilt(); return; }}
    if(typeof DeviceOrientationEvent !== 'undefined' && typeof DeviceOrientationEvent.requestPermission === 'function'){{
      DeviceOrientationEvent.requestPermission().then(function(res){{
        if(res === 'granted') enableTilt();
        else stickSub.textContent = 'Motion sensor permission denied · Touch stick ready';
      }}).catch(function(){{ stickSub.textContent = 'Motion sensor unavailable · Touch stick ready'; }});
    }}else{{
      enableTilt();
    }}
  }});

  document.querySelectorAll('[data-mode]').forEach(function(b){{
    b.addEventListener('click', function(){{
      vib(10);
      sendPacket('set_mode', {{mode: b.getAttribute('data-mode')}});
    }});
  }});
  document.querySelectorAll('[data-act]').forEach(function(b){{
    b.addEventListener('click', function(){{
      vib(10);
      sendPacket(b.getAttribute('data-act'), {{}});
    }});
  }});
  document.querySelectorAll('[data-preset]').forEach(function(b){{
    b.addEventListener('click', function(){{
      vib(12);
      sendPacket('studio_preset', {{preset: b.getAttribute('data-preset')}});
    }});
  }});
  document.querySelectorAll('[data-build]').forEach(function(b){{
    b.addEventListener('click', function(){{
      vib(12);
      sendPacket('studio_build', {{kind: b.getAttribute('data-build')}});
    }});
  }});
  document.querySelectorAll('[data-ring]').forEach(function(b){{
    b.addEventListener('click', function(){{
      vib(14);
      sendPacket('studio_ring', {{kind: b.getAttribute('data-ring'), count: 4}});
    }});
  }});
  document.querySelectorAll('[data-emote]').forEach(function(b){{
    b.addEventListener('click', function(){{
      vib(10);
      sendPacket('hangout_emote', {{emote: b.getAttribute('data-emote')}});
    }});
  }});
  const chatIn = document.getElementById('chatInput');
  const chatBtn = document.getElementById('chatSend');
  function submitPhoneChat(){{
    if(!chatIn) return;
    const msg = String(chatIn.value || '').trim();
    if(!msg) return;
    chatIn.value = '';
    vib(10);
    sendPacket('chat', {{text: msg}});
  }}
  if(chatBtn) chatBtn.addEventListener('click', submitPhoneChat);
  if(chatIn) chatIn.addEventListener('keydown', function(ev){{ if(ev.key === 'Enter'){{ ev.preventDefault(); submitPhoneChat(); }} }});
  btnInv.addEventListener('click', function(){{
    st.invertY = !st.invertY;
    btnInv.textContent = st.invertY ? 'Inv-Y: On' : 'Inv-Y: Off';
    btnInv.classList.toggle('on', st.invertY);
    vib(8);
  }});

  // -------------------------------------------------------------------------
  // Stereoscopic 3D VR Headset & MiG-41 ZSh-10X Canvas HUD + 30 Hz Sync
  // -------------------------------------------------------------------------
  const vrOverlay = document.getElementById('vrOverlay');
  const vrCanvas = document.getElementById('vrCanvas');
  const vrBar = document.getElementById('vrBar');
  const vrSyncBadge = document.getElementById('vrSyncBadge');
  const vrIpdLbl = document.getElementById('vrIpdLbl');
  const vrToggleSbs = document.getElementById('vrToggleSbs');
  const vrGyroBtn = document.getElementById('vrGyroBtn');
  const vrLensBtn = document.getElementById('vrLensBtn');
  const vrCtx = vrCanvas ? vrCanvas.getContext('2d') : null;

  const vr = {{
    active: false,
    sbs3d: true,
    hudMode: 'pad',
    ipdMm: 64.0,
    lensOn: true,
    lensK1: 0.18,
    fovDeg: 92.0,
    gyroOn: false,
    syncEnabled: true,
    rawQuat: [1, 0, 0, 0],
    tareQuat: [1, 0, 0, 0],
    relQuat: [1, 0, 0, 0],
    headYawDeg: 0.0,
    headPitchDeg: 0.0,
    headRollDeg: 0.0,
    gyroDps: [0.0, 0.0, 0.0],
    hmsLockId: '',
    dragActive: false,
    dragLastX: 0,
    dragLastY: 0,
    barTimer: null,
    wakeLock: null,
    lastSendMs: 0,
    rafId: 0
  }};

  function qNorm(q){{
    const n = Math.hypot(q[0], q[1], q[2], q[3]) || 1.0;
    return [q[0]/n, q[1]/n, q[2]/n, q[3]/n];
  }}
  function qConj(q){{ return [q[0], -q[1], -q[2], -q[3]]; }}
  function qMul(a, b){{
    return [
      a[0]*b[0] - a[1]*b[1] - a[2]*b[2] - a[3]*b[3],
      a[0]*b[1] + a[1]*b[0] + a[2]*b[3] - a[3]*b[2],
      a[0]*b[2] - a[1]*b[3] + a[2]*b[0] + a[3]*b[1],
      a[0]*b[3] + a[1]*b[2] - a[2]*b[1] + a[3]*b[0]
    ];
  }}
  function qFromDeviceZXY(alphaDeg, betaDeg, gammaDeg, screenAngle){{
    const d2r = Math.PI / 180.0;
    const z = (alphaDeg || 0) * d2r;
    const x = (betaDeg || 0) * d2r;
    const y = (gammaDeg || 0) * d2r;
    const c1 = Math.cos(x*0.5), s1 = Math.sin(x*0.5);
    const c2 = Math.cos(y*0.5), s2 = Math.sin(y*0.5);
    const c3 = Math.cos(z*0.5), s3 = Math.sin(z*0.5);
    // W3C DeviceOrientation intrinsic Z-X'-Y'' quaternion
    let q = [
      c1*c2*c3 - s1*s2*s3,
      s1*c2*c3 - c1*s2*s3,
      c1*s2*c3 + s1*c2*s3,
      c1*c2*s3 + s1*s2*c3
    ];
    // Rotate to camera view (-90 deg about X) and adjust for landscape headset orientation
    const qCam = [Math.SQRT1_2, -Math.SQRT1_2, 0, 0];
    q = qMul(q, qCam);
    const sRad = -(screenAngle || 0) * d2r * 0.5;
    q = qMul(q, [Math.cos(sRad), 0, 0, Math.sin(sRad)]);
    return qNorm(q);
  }}
  function eulerFromRelQuat(q){{
    // Forward = -Z, Up = +Y, Right = +X -> exact yaw/pitch/roll without gimbal lock
    const w=q[0], x=q[1], y=q[2], z=q[3];
    const yaw = Math.atan2(2*(w*y + x*z), 1 - 2*(y*y + x*x));
    const sp = Math.max(-1, Math.min(1, 2*(w*x - z*y)));
    const pitch = Math.asin(sp);
    const roll = Math.atan2(2*(w*z + x*y), 1 - 2*(x*x + z*z));
    return [yaw * 180 / Math.PI, pitch * 180 / Math.PI, roll * 180 / Math.PI];
  }}

  function vrRecenterPose(){{
    vr.tareQuat = vr.rawQuat.slice();
    vr.relQuat = [1, 0, 0, 0];
    vr.headYawDeg = 0;
    vr.headPitchDeg = 0;
    vr.headRollDeg = 0;
    sendPacket('vr_recenter', {{}});
    vib(12);
  }}

  function onVrOrient(ev){{
    if(!vr.active || !vr.gyroOn) return;
    if(typeof ev.alpha !== 'number' || typeof ev.beta !== 'number' || typeof ev.gamma !== 'number') return;
    const sAng = (screen.orientation && typeof screen.orientation.angle === 'number') ? screen.orientation.angle : (window.orientation || 0);
    vr.rawQuat = qFromDeviceZXY(ev.alpha, ev.beta, ev.gamma, sAng);
    if(vr.tareQuat[0] === 1 && vr.tareQuat[1] === 0 && vr.tareQuat[2] === 0 && vr.tareQuat[3] === 0){{
      vr.tareQuat = vr.rawQuat.slice();
    }}
    vr.relQuat = qNorm(qMul(qConj(vr.tareQuat), vr.rawQuat));
    const eul = eulerFromRelQuat(vr.relQuat);
    vr.headYawDeg = Math.max(-120, Math.min(120, vr.headYawDeg * 0.35 + (-eul[0]) * 0.65));
    vr.headPitchDeg = Math.max(-70, Math.min(70, vr.headPitchDeg * 0.35 + eul[1] * 0.65));
    vr.headRollDeg = Math.max(-55, Math.min(55, vr.headRollDeg * 0.35 + (-eul[2]) * 0.65));
  }}
  function onVrMotion(ev){{
    if(!vr.active || !vr.gyroOn || !ev.rotationRate) return;
    vr.gyroDps = [
      Number((ev.rotationRate.alpha || 0).toFixed(2)),
      Number((ev.rotationRate.beta || 0).toFixed(2)),
      Number((ev.rotationRate.gamma || 0).toFixed(2))
    ];
  }}

  function enableVrGyro(){{
    const startListen = function(){{
      vr.gyroOn = true;
      vr.tareQuat = [1, 0, 0, 0];
      vrGyroBtn.classList.add('on');
      vrGyroBtn.textContent = 'GYRO ON';
      window.addEventListener('deviceorientation', onVrOrient, true);
      window.addEventListener('devicemotion', onVrMotion, true);
    }};
    if(typeof DeviceOrientationEvent !== 'undefined' && typeof DeviceOrientationEvent.requestPermission === 'function'){{
      DeviceOrientationEvent.requestPermission().then(function(r){{ if(r === 'granted') startListen(); }}).catch(function(){{}});
    }}else{{
      startListen();
    }}
  }}

  function requestVrFullscreen(){{
    try{{
      const el = vrOverlay || document.documentElement;
      if(el.requestFullscreen) el.requestFullscreen().catch(function(){{}});
      else if(el.webkitRequestFullscreen) el.webkitRequestFullscreen();
      if(screen.orientation && screen.orientation.lock) screen.orientation.lock('landscape').catch(function(){{}});
      if(navigator.wakeLock && navigator.wakeLock.request){{
        navigator.wakeLock.request('screen').then(function(wl){{ vr.wakeLock = wl; }}).catch(function(){{}});
      }}
    }}catch(_e){{}}
  }}

  function sendVrTelemetry(){{
    if(!vr.active) return;
    const pkt = {{
      type: 'vr_telemetry',
      vr_active: true,
      sbs_3d: vr.sbs3d,
      hud_mode: vr.hudMode,
      head_yaw_deg: Number(vr.headYawDeg.toFixed(2)),
      head_pitch_deg: Number(vr.headPitchDeg.toFixed(2)),
      head_roll_deg: Number(vr.headRollDeg.toFixed(2)),
      head_quat: vr.relQuat.map(function(v){{ return Number(v.toFixed(5)); }}),
      gyro_dps: vr.gyroDps,
      ipd_mm: Number(vr.ipdMm.toFixed(1)),
      lens_k1: Number((vr.lensOn ? vr.lensK1 : 0.0).toFixed(3)),
      fov_deg: vr.fovDeg,
      hms_lock_id: vr.hmsLockId,
      sync_enabled: vr.syncEnabled,
      t_ms: Date.now()
    }};
    const body = JSON.stringify(pkt);
    if(wsOk && ws && ws.readyState === 1){{
      ws.send(body);
    }}else{{
      fetch('/api/vr_telemetry?token=' + encodeURIComponent(TOKEN), {{
        method: 'POST',
        headers: {{'Content-Type': 'application/json'}},
        body: body
      }}).then(function(r){{ return r.ok ? r.json() : null; }}).then(function(d){{
        if(d && d.telemetry) applyTelemetry(d.telemetry);
      }}).catch(function(){{}});
    }}
  }}

  // Deterministic 3D Starfield at Optical Infinity (Z = inf -> 0 stereo eye strain)
  const VR_STARS = [];
  for(let i = 0; i < 64; i++){{
    const a = ((i * 137.508) % 360) - 180;
    const e = ((i * 53.17) % 140) - 70;
    VR_STARS.push([a, e, 0.45 + (i % 5) * 0.14]);
  }}

  function drawVrEye(ctx, eyeIdx, x0, y0, ew, eh, is3D){{
    const cx = x0 + ew * 0.5;
    const cy = y0 + eh * 0.5;
    const minD = Math.min(ew, eh);
    const focalPx = minD * 0.72;
    const ipdM = vr.ipdMm * 0.001;
    // Exact SymPy M25 Stereoscopic Binocular Parallax Shift: shift = eyeIdx * 0.5 * (f * IPD / Z)
    function sx(depthM){{
      if(!is3D || depthM >= 1e4) return 0.0;
      return eyeIdx * 0.5 * (focalPx * ipdM / Math.max(0.6, depthM));
    }}

    const isMig = Boolean(jetTelem.is_mig41 || String(jetTelem.aircraft_id || '').toLowerCase() === 'mig41');
    const COL_MAIN = isMig ? '#32F69E' : '#60A5FA';
    const COL_DIM  = isMig ? 'rgba(50,246,158,0.45)' : 'rgba(96,165,250,0.45)';
    const COL_AMB  = '#FBBF24';
    const COL_ROSE = '#F472B6';
    const COL_WHT  = '#F8FAFC';

    ctx.save();
    ctx.beginPath();
    if(is3D && vr.lensOn){{
      // Regular phone VR headset circular aspheric lens viewport mask
      ctx.ellipse(cx, cy, ew * 0.485, eh * 0.485, 0, 0, Math.PI * 2);
    }}else{{
      ctx.rect(x0, y0, ew, eh);
    }}
    ctx.clip();

    // Obsidian Aerospace Cockpit Optical Background
    const bg = ctx.createRadialGradient(cx, cy, minD * 0.05, cx, cy, minD * 0.62);
    bg.addColorStop(0, isMig ? '#041410' : '#06101F');
    bg.addColorStop(0.7, '#02060B');
    bg.addColorStop(1, '#000000');
    ctx.fillStyle = bg;
    ctx.fillRect(x0, y0, ew, eh);

    const jetPitch = Number(jetTelem.pitch_deg || 0);
    const jetRoll  = Number(jetTelem.roll_deg || 0);
    const jetHdg   = Number(jetTelem.hdg_deg || 270);
    const totYaw   = jetHdg + vr.headYawDeg;
    const totPitch = jetPitch + vr.headPitchDeg;
    const totRoll  = jetRoll + vr.headRollDeg;
    const pxPerDeg = minD / 56.0;

    // -----------------------------------------------------------------------
    // LAYER 0: OPTICAL INFINITY (Z = inf, disparity = 0) - Stars + Collimated Pitch Ladder
    // -----------------------------------------------------------------------
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(-totRoll * Math.PI / 180.0);
    for(let i = 0; i < VR_STARS.length; i++){{
      const stA = VR_STARS[i];
      let dAz = ((stA[0] - totYaw + 540) % 360) - 180;
      let dEl = stA[1] - totPitch;
      if(Math.abs(dAz) < 48 && Math.abs(dEl) < 38){{
        ctx.fillStyle = 'rgba(200,235,255,' + stA[2].toFixed(2) + ')';
        ctx.fillRect(dAz * pxPerDeg, -dEl * pxPerDeg, 1.5, 1.5);
      }}
    }}

    // Collimated Artificial Horizon & Pitch Ladder
    ctx.strokeStyle = COL_MAIN;
    ctx.fillStyle = COL_MAIN;
    ctx.font = 'bold ' + Math.max(8, Math.round(minD * 0.025)) + 'px monospace';
    ctx.textAlign = 'center';
    for(let deg = -40; deg <= 40; deg += 5){{
      const dy = (totPitch - deg) * pxPerDeg;
      if(Math.abs(dy) > eh * 0.36) continue;
      ctx.beginPath();
      if(deg === 0){{
        ctx.lineWidth = 1.8;
        ctx.setLineDash([]);
        ctx.moveTo(-ew * 0.25, dy); ctx.lineTo(-minD * 0.06, dy);
        ctx.moveTo(minD * 0.06, dy); ctx.lineTo(ew * 0.25, dy);
        ctx.stroke();
      }}else{{
        const half = (deg % 10 === 0) ? minD * 0.13 : minD * 0.08;
        const tick = (deg > 0) ? 5 : -5;
        ctx.lineWidth = 1.2;
        ctx.setLineDash(deg < 0 ? [5, 4] : []);
        ctx.moveTo(-half, dy); ctx.lineTo(-minD * 0.045, dy); ctx.lineTo(-minD * 0.045, dy + tick);
        ctx.moveTo(minD * 0.045, dy + tick); ctx.lineTo(minD * 0.045, dy); ctx.lineTo(half, dy);
        ctx.stroke();
        if(deg % 10 === 0){{
          ctx.fillText(String(Math.abs(deg)), -half - 12, dy + 3);
          ctx.fillText(String(Math.abs(deg)), half + 12, dy + 3);
        }}
      }}
    }}
    ctx.setLineDash([]);
    ctx.restore();

    // Collimated Center Boresight Waterline (-v-) & FPM Velocity Vector (Optical Infinity)
    ctx.strokeStyle = COL_MAIN;
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.moveTo(cx - 14, cy); ctx.lineTo(cx - 5, cy); ctx.lineTo(cx - 2.5, cy + 4);
    ctx.lineTo(cx, cy); ctx.lineTo(cx + 2.5, cy + 4); ctx.lineTo(cx + 5, cy); ctx.lineTo(cx + 14, cy);
    ctx.stroke();
    // FPM shifts smoothly opposite head look to show true jet flight path
    const fpmX = cx - Math.max(-ew*0.28, Math.min(ew*0.28, vr.headYawDeg * pxPerDeg * 0.55));
    const fpmY = cy + Math.max(-eh*0.22, Math.min(eh*0.22, vr.headPitchDeg * pxPerDeg * 0.55));
    ctx.beginPath();
    ctx.arc(fpmX, fpmY, 6.5, 0, Math.PI * 2);
    ctx.moveTo(fpmX - 15, fpmY); ctx.lineTo(fpmX - 6.5, fpmY);
    ctx.moveTo(fpmX + 6.5, fpmY); ctx.lineTo(fpmX + 15, fpmY);
    ctx.moveTo(fpmX, fpmY - 12); ctx.lineTo(fpmX, fpmY - 6.5);
    ctx.stroke();

    // -----------------------------------------------------------------------
    // LAYER 1: FAR 3D TACTICAL SPACE (Z = 14m) - Off-Boresight HMS Target Lock!
    // -----------------------------------------------------------------------
    const sFar = sx(14.0);
    const tracks = Array.isArray(jetTelem.radar_tracks) ? jetTelem.radar_tracks : [];
    let bestHms = '';
    let bestAng = 15.0;
    for(let i = 0; i < tracks.length; i++){{
      const tk = tracks[i];
      const relAz = Number(tk.az_deg || 0) - vr.headYawDeg;
      const relEl = Number(tk.el_deg || 0) - vr.headPitchDeg;
      const angDist = Math.hypot(relAz, relEl);
      if(angDist < bestAng){{ bestAng = angDist; bestHms = String(tk.id || ''); }}
      if(Math.abs(relAz) < 42 && Math.abs(relEl) < 32){{
        const tx = cx + sFar + relAz * pxPerDeg * 0.95;
        const ty = cy - relEl * pxPerDeg * 0.95;
        const isLocked = (bestHms === String(tk.id || '')) || (String(jetTelem.vr_hms_locked_id || '') === String(tk.id || ''));
        const tCol = isLocked ? COL_AMB : COL_ROSE;
        const br = isLocked ? 14 : 9;
        ctx.strokeStyle = tCol;
        ctx.lineWidth = isLocked ? 1.8 : 1.1;
        ctx.beginPath();
        // Corner target lock brackets
        ctx.moveTo(tx - br, ty - br + 5); ctx.lineTo(tx - br, ty - br); ctx.lineTo(tx - br + 5, ty - br);
        ctx.moveTo(tx + br - 5, ty - br); ctx.lineTo(tx + br, ty - br); ctx.lineTo(tx + br, ty - br + 5);
        ctx.moveTo(tx - br, ty + br - 5); ctx.lineTo(tx - br, ty + br); ctx.lineTo(tx - br + 5, ty + br);
        ctx.moveTo(tx + br - 5, ty + br); ctx.lineTo(tx + br, ty + br); ctx.lineTo(tx + br, ty + br - 5);
        ctx.stroke();
        if(isLocked){{
          ctx.setLineDash([3, 3]);
          ctx.beginPath(); ctx.moveTo(cx + sFar, cy); ctx.lineTo(tx, ty); ctx.stroke();
          ctx.setLineDash([]);
        }}
        ctx.fillStyle = tCol;
        ctx.font = 'bold ' + Math.max(8, Math.round(minD * 0.023)) + 'px monospace';
        ctx.textAlign = 'center';
        const tag = (isMig ? 'ЗАХВАТ ' : 'LOCK ') + String(tk.id || 'TGT') + ' ' + Number(tk.range_km || 0).toFixed(1) + 'k';
        ctx.fillText(tag, tx, ty - br - 5);
        ctx.fillStyle = COL_WHT;
        ctx.font = Math.max(7, Math.round(minD * 0.020)) + 'px monospace';
        ctx.fillText('M' + Number(tk.mach || tk.vc_mach || 2.0).toFixed(1) + ' · Pk ' + Math.round(Number(tk.pk_pct || 88)) + '%', tx, ty + br + 10);
      }}
    }}
    if(eyeIdx <= 0) vr.hmsLockId = bestHms;

    // -----------------------------------------------------------------------
    // LAYER 2: MID-DEPTH HOLOGRAPHIC HUD (Z = 4.2m) - Tapes, Zaslon-X Radar & Math
    // -----------------------------------------------------------------------
    const sMid = sx(4.2);
    const fSm = Math.max(8, Math.round(minD * 0.025));
    const fMd = Math.max(10, Math.round(minD * 0.032));

    // Top Heading Tape (inset cleanly inside circular Cardboard lens sweet spot!)
    const tapeW = ew * (is3D && vr.lensOn ? 0.42 : 0.48);
    const tapeX = cx + sMid - tapeW * 0.5;
    const tapeY = y0 + eh * (is3D && vr.lensOn ? 0.165 : 0.125);
    ctx.fillStyle = 'rgba(4,12,18,0.68)';
    ctx.strokeStyle = COL_DIM;
    ctx.lineWidth = 1.0;
    ctx.fillRect(tapeX, tapeY, tapeW, 22);
    ctx.strokeRect(tapeX, tapeY, tapeW, 22);
    ctx.save();
    ctx.beginPath(); ctx.rect(tapeX + 2, tapeY, tapeW - 4, 22); ctx.clip();
    const hPx = tapeW / 60.0;
    const hStart = Math.floor(totYaw - 32);
    const cards = {{0:'N', 90:'E', 180:'S', 270:'W'}};
    ctx.fillStyle = COL_MAIN;
    ctx.font = 'bold ' + fSm + 'px monospace';
    ctx.textAlign = 'center';
    for(let d = hStart; d <= hStart + 64; d++){{
      if(d % 5 !== 0) continue;
      const nd = ((d % 360) + 360) % 360;
      const hx = cx + sMid + (d - totYaw) * hPx;
      ctx.beginPath();
      ctx.moveTo(hx, tapeY + 22); ctx.lineTo(hx, tapeY + (nd % 15 === 0 ? 15 : 18));
      ctx.strokeStyle = COL_MAIN; ctx.stroke();
      if(cards[nd]) ctx.fillText(cards[nd], hx, tapeY + 12);
      else if(nd % 30 === 0) ctx.fillText(String(nd).padStart(3, '0'), hx, tapeY + 12);
    }}
    ctx.restore();
    // Heading Caret Box
    const hDisp = ((Math.round(totYaw) % 360) + 360) % 360;
    ctx.fillStyle = 'rgba(2,10,16,0.92)';
    ctx.strokeStyle = COL_MAIN;
    ctx.fillRect(cx + sMid - 20, tapeY + 19, 40, 14);
    ctx.strokeRect(cx + sMid - 20, tapeY + 19, 40, 14);
    ctx.fillStyle = COL_WHT;
    ctx.font = 'bold ' + fSm + 'px monospace';
    ctx.textAlign = 'center';
    ctx.fillText(String(hDisp).padStart(3, '0') + '°', cx + sMid, tapeY + 29);

    // Left Airspeed / Mach / G / Skin Temp Box
    const lBoxX = x0 + ew * 0.08 + sMid;
    const lBoxY = cy - eh * 0.16;
    const boxW  = ew * 0.21;
    const boxH  = eh * 0.30;
    ctx.fillStyle = 'rgba(4,12,18,0.62)';
    ctx.strokeStyle = COL_DIM;
    ctx.fillRect(lBoxX, lBoxY, boxW, boxH);
    ctx.strokeRect(lBoxX, lBoxY, boxW, boxH);
    ctx.textAlign = 'left';
    ctx.fillStyle = COL_MAIN;
    ctx.font = 'bold ' + fSm + 'px monospace';
    ctx.fillText('MACH', lBoxX + 6, lBoxY + 14);
    ctx.fillStyle = COL_WHT;
    ctx.font = 'bold ' + fMd + 'px monospace';
    ctx.fillText('M ' + Number(jetTelem.mach || 4.3).toFixed(2), lBoxX + 6, lBoxY + 29);
    ctx.fillStyle = (Number(jetTelem.gz || 1) > 6.5) ? COL_ROSE : COL_MAIN;
    ctx.font = 'bold ' + fSm + 'px monospace';
    ctx.fillText('G ' + Number(jetTelem.gz || 1.0).toFixed(1), lBoxX + 6, lBoxY + 45);
    ctx.fillStyle = (Number(jetTelem.skin_temp_k || 300) > 750) ? COL_AMB : '#93C5FD';
    ctx.fillText('T ' + Math.round(Number(jetTelem.skin_temp_k || 940)) + 'K', lBoxX + 6, lBoxY + 59);
    ctx.fillStyle = COL_DIM;
    ctx.fillText('RCS ' + Number(jetTelem.rcs_dbsm || -24).toFixed(0) + 'dB', lBoxX + 6, lBoxY + 73);

    // Right Altitude / WEZ / Pk Box
    const rBoxX = x0 + ew * 0.71 + sMid;
    ctx.fillStyle = 'rgba(4,12,18,0.62)';
    ctx.strokeStyle = COL_DIM;
    ctx.fillRect(rBoxX, lBoxY, boxW, boxH);
    ctx.strokeRect(rBoxX, lBoxY, boxW, boxH);
    ctx.fillStyle = COL_MAIN;
    ctx.font = 'bold ' + fSm + 'px monospace';
    ctx.fillText('ALT KM', rBoxX + 6, lBoxY + 14);
    ctx.fillStyle = COL_WHT;
    ctx.font = 'bold ' + fMd + 'px monospace';
    ctx.fillText(Number(jetTelem.alt_km || 42.5).toFixed(1), rBoxX + 6, lBoxY + 29);
    ctx.fillStyle = (jetTelem.wez_zone === 'IN_NEZ') ? COL_MAIN : COL_AMB;
    ctx.font = 'bold ' + fSm + 'px monospace';
    ctx.fillText(String(jetTelem.wez_zone || 'IN_NEZ').slice(0, 8), rBoxX + 6, lBoxY + 45);
    ctx.fillStyle = COL_WHT;
    ctx.fillText('Pk ' + Math.round(Number(jetTelem.pk_pct || 94)) + '%', rBoxX + 6, lBoxY + 59);
    ctx.fillStyle = '#93C5FD';
    ctx.fillText('CEP ' + Number(jetTelem.cep_50_m || 1.8).toFixed(1) + 'm', rBoxX + 6, lBoxY + 73);

    // Bottom-Right Live Zaslon-X 600km Phased-Array Radar Scope (centered cleanly inside lens aperture!)
    const radR = Math.min(ew * (is3D && vr.lensOn ? 0.12 : 0.14), eh * (is3D && vr.lensOn ? 0.145 : 0.17));
    const radCx = x0 + ew * (is3D && vr.lensOn ? 0.71 : 0.79) + sMid;
    const radCy = y0 + eh * (is3D && vr.lensOn ? 0.80 : 0.87);
    ctx.save();
    ctx.strokeStyle = COL_DIM;
    ctx.lineWidth = 0.9;
    for(let rf = 0.35; rf <= 1.01; rf += 0.325){{
      ctx.beginPath();
      ctx.arc(radCx, radCy, radR * rf, -Math.PI * 0.86, -Math.PI * 0.14);
      ctx.stroke();
    }}
    // Pilot VR Head Gaze Cone inside Radar Scope!
    const hRad = (vr.headYawDeg * Math.PI / 180.0) - Math.PI * 0.5;
    ctx.strokeStyle = 'rgba(251,191,36,0.45)';
    ctx.beginPath();
    ctx.moveTo(radCx, radCy); ctx.lineTo(radCx + Math.cos(hRad - 0.18)*radR, radCy + Math.sin(hRad - 0.18)*radR);
    ctx.moveTo(radCx, radCy); ctx.lineTo(radCx + Math.cos(hRad + 0.18)*radR, radCy + Math.sin(hRad + 0.18)*radR);
    ctx.stroke();
    // Sweep Beam
    const swRad = (Number(jetTelem.radar_sweep_deg || 0) * Math.PI / 180.0) - Math.PI * 0.5;
    ctx.strokeStyle = COL_MAIN;
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    ctx.moveTo(radCx, radCy); ctx.lineTo(radCx + Math.cos(swRad) * radR, radCy + Math.sin(swRad) * radR);
    ctx.stroke();
    const rMax = Math.max(100, Number(jetTelem.radar_range_km || 600));
    for(let i = 0; i < tracks.length; i++){{
      const tk = tracks[i];
      const ta = (Number(tk.az_deg || 0) * Math.PI / 180.0) - Math.PI * 0.5;
      const td = Math.min(0.96, Math.max(0.15, Number(tk.range_km || 180) / rMax));
      ctx.fillStyle = (String(tk.id) === vr.hmsLockId) ? COL_AMB : '#60A5FA';
      ctx.fillRect(radCx + Math.cos(ta)*radR*td - 2, radCy + Math.sin(ta)*radR*td - 2, 4, 4);
    }}
    ctx.fillStyle = COL_MAIN;
    ctx.font = 'bold ' + Math.max(7, fSm - 1) + 'px monospace';
    ctx.textAlign = 'center';
    ctx.fillText((isMig ? 'ZASLON-X ' : 'AESA ') + Math.round(rMax) + 'km', radCx, radCy + 10);
    ctx.restore();

    // Bottom-Left VR Telemetry & VTG v9.2 Exact Math / Valkyrie Wing Block (safe inside lens circle!)
    const bLx = x0 + ew * (is3D && vr.lensOn ? 0.195 : 0.08) + sMid;
    const bLy = y0 + eh * (is3D && vr.lensOn ? 0.71 : 0.74);
    const fVr = is3D && vr.lensOn ? Math.max(7, fSm - 2) : fSm;
    ctx.textAlign = 'left';
    ctx.fillStyle = COL_MAIN;
    ctx.font = 'bold ' + fVr + 'px monospace';
    const pCall = String(jetTelem.pilot_callsign || 'VALKYRIE-1');
    ctx.fillText((isMig ? 'МиГ-41 · ' : (String(jetTelem.aircraft_short || 'F-35X') + ' · ')) + pCall, bLx, bLy);
    ctx.fillStyle = COL_WHT;
    ctx.font = Math.max(7, fVr - 1) + 'px monospace';
    ctx.fillText('VR Y:' + vr.headYawDeg.toFixed(0) + '° P:' + vr.headPitchDeg.toFixed(0) + '° R:' + vr.headRollDeg.toFixed(0) + '°', bLx, bLy + 11);
    ctx.fillStyle = '#93C5FD';
    if(jetTelem.dogfight_active){{
      ctx.fillText('BFM W' + (jetTelem.dogfight_wave||1) + ' K:' + (jetTelem.dogfight_kills||0) + ' Ps:' + Number(jetTelem.boyd_ps_ms||0).toFixed(0) + ' P4:' + Number(jetTelem.intuition_phi4||0.94).toFixed(2), bLx, bLy + 22);
    }}else{{
      ctx.fillText('V(x):' + Number(jetTelem.lyapunov_v || 0.01).toFixed(3) + ' GDOP:' + Number(jetTelem.crlb_gdop_m || 3.4).toFixed(1) + 'm', bLx, bLy + 22);
    }}
    ctx.fillStyle = jetTelem.dogfight_incoming ? COL_ROSE : (vr.hmsLockId ? COL_AMB : COL_DIM);
    ctx.fillText(jetTelem.dogfight_incoming ? '!! MISSILE · FLARE !!' : (vr.hmsLockId ? ('HMS: ' + vr.hmsLockId + ' [FOX-2]') : ('IPD ' + vr.ipdMm.toFixed(0) + 'mm · ' + (is3D ? '3D SBS' : 'MONO'))), bLx, bLy + 33);

    // -----------------------------------------------------------------------
    // LAYER 3: NEAR VISOR ARMOR FRAME (Z = 1.6m, bold foreground 3D stereo depth!)
    // -----------------------------------------------------------------------
    const sNear = sx(1.6);
    const browH = eh * 0.085;
    ctx.beginPath();
    ctx.moveTo(x0, y0); ctx.lineTo(x0 + ew, y0);
    ctx.lineTo(x0 + ew, y0 + browH * 1.45);
    ctx.quadraticCurveTo(cx + sNear, y0 + browH * 0.42, x0, y0 + browH * 1.45);
    ctx.closePath();
    ctx.fillStyle = 'rgba(4,8,14,0.86)';
    ctx.fill();
    ctx.beginPath();
    ctx.moveTo(x0, y0 + browH * 1.45);
    ctx.quadraticCurveTo(cx + sNear, y0 + browH * 0.42, x0 + ew, y0 + browH * 1.45);
    ctx.strokeStyle = COL_MAIN;
    ctx.lineWidth = 1.6;
    ctx.stroke();

    // Subtle Stereo Lens Rim Outline
    if(is3D && vr.lensOn){{
      ctx.beginPath();
      ctx.ellipse(cx, cy, ew * 0.483, eh * 0.483, 0, 0, Math.PI * 2);
      ctx.strokeStyle = 'rgba(50,246,158,0.28)';
      ctx.lineWidth = 1.5;
      ctx.stroke();
    }}
    ctx.restore();
  }}

  function renderVrFrame(ts){{
    if(!vr.active) return;
    if(vrCanvas && vrCtx){{
      const dpr = Math.min(2.0, window.devicePixelRatio || 1.0);
      const cw = Math.max(320, Math.round(vrCanvas.clientWidth * dpr));
      const ch = Math.max(180, Math.round(vrCanvas.clientHeight * dpr));
      if(vrCanvas.width !== cw || vrCanvas.height !== ch){{
        vrCanvas.width = cw; vrCanvas.height = ch;
      }}
      vrCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const W = vrCanvas.clientWidth || 640;
      const H = vrCanvas.clientHeight || 360;
      vrCtx.fillStyle = '#000000';
      vrCtx.fillRect(0, 0, W, H);
      if(vr.sbs3d){{
        const halfW = W * 0.5;
        drawVrEye(vrCtx, -1, 0, 0, halfW, H, true);
        drawVrEye(vrCtx, +1, halfW, 0, halfW, H, true);
        // Center VR septum divider line (exact binocular optical split)
        vrCtx.strokeStyle = 'rgba(255,255,255,0.18)';
        vrCtx.lineWidth = 1.5;
        vrCtx.beginPath(); vrCtx.moveTo(halfW, 0); vrCtx.lineTo(halfW, H); vrCtx.stroke();
      }}else{{
        drawVrEye(vrCtx, 0, 0, 0, W, H, false);
      }}
    }}
    if(!vr.lastSendMs || (ts - vr.lastSendMs) >= 33){{
      vr.lastSendMs = ts;
      sendVrTelemetry();
      if(vrSyncBadge){{
        vrSyncBadge.textContent = (vr.sbs3d ? '3D SBS' : 'MONO') + ' · Y' + vr.headYawDeg.toFixed(0) + '° P' + vr.headPitchDeg.toFixed(0) + '° · ' + (vr.gyroOn ? 'GYRO' : 'DRAG');
      }}
    }}
    vr.rafId = requestAnimationFrame(renderVrFrame);
  }}

  function openVrView(mode){{
    vr.active = true;
    vr.sbs3d = (mode === 'vr_sbs');
    vr.hudMode = mode;
    vrOverlay.classList.add('active');
    vrToggleSbs.textContent = vr.sbs3d ? '3D SBS' : 'MONO';
    vrToggleSbs.classList.toggle('on', vr.sbs3d);
    vrIpdLbl.textContent = vr.ipdMm.toFixed(0) + 'mm';
    enableVrGyro();
    sendVrTelemetry();
    if(vr.barTimer) clearTimeout(vr.barTimer);
    vrBar.classList.remove('dim');
    vr.barTimer = setTimeout(function(){{ vrBar.classList.add('dim'); }}, 4500);
    if(!vr.rafId) vr.rafId = requestAnimationFrame(renderVrFrame);
  }}

  function closeVrView(){{
    vr.active = false;
    vr.hudMode = 'pad';
    vrOverlay.classList.remove('active');
    if(vr.rafId){{ cancelAnimationFrame(vr.rafId); vr.rafId = 0; }}
    window.removeEventListener('deviceorientation', onVrOrient, true);
    window.removeEventListener('devicemotion', onVrMotion, true);
    // Notify desktop cleanly that VR headset disengaged
    const offPkt = JSON.stringify({{type:'vr_telemetry', vr_active:false, sbs_3d:false, hud_mode:'pad', t_ms:Date.now()}});
    if(wsOk && ws && ws.readyState === 1) ws.send(offPkt);
  }}

  // Touch-drag fallback on VR canvas so desktop & non-gyro phones can still look around + tap-to-fire HMS!
  if(vrCanvas){{
    let tapStartT = 0;
    vrCanvas.addEventListener('pointerdown', function(e){{
      vr.dragActive = true;
      vr.dragLastX = e.clientX;
      vr.dragLastY = e.clientY;
      tapStartT = Date.now();
      vrBar.classList.remove('dim');
    }});
    vrCanvas.addEventListener('pointermove', function(e){{
      if(!vr.dragActive) return;
      const dx = e.clientX - vr.dragLastX;
      const dy = e.clientY - vr.dragLastY;
      vr.dragLastX = e.clientX;
      vr.dragLastY = e.clientY;
      vr.headYawDeg = Math.max(-120, Math.min(120, vr.headYawDeg + dx * 0.25));
      vr.headPitchDeg = Math.max(-70, Math.min(70, vr.headPitchDeg - dy * 0.22));
    }});
    vrCanvas.addEventListener('pointerup', function(){{
      vr.dragActive = false;
      // Quick Cardboard single-tap when HMS target locked -> fire APN!
      if((Date.now() - tapStartT) < 220 && vr.hmsLockId){{
        sendPacket('vr_fire_hms', {{target_id: vr.hmsLockId}});
        vib(18);
      }}
      if(vr.barTimer) clearTimeout(vr.barTimer);
      vr.barTimer = setTimeout(function(){{ vrBar.classList.add('dim'); }}, 4500);
    }});
  }}

  document.getElementById('btnViewMigHud').addEventListener('click', function(){{ vib(12); openVrView('mig_hud'); }});
  document.getElementById('btnViewVrSbs').addEventListener('click', function(){{ vib(14); openVrView('vr_sbs'); requestVrFullscreen(); }});
  document.getElementById('vrExit').addEventListener('click', function(){{ vib(10); closeVrView(); }});
  document.getElementById('vrToggleSbs').addEventListener('click', function(){{
    vr.sbs3d = !vr.sbs3d;
    vr.hudMode = vr.sbs3d ? 'vr_sbs' : 'mig_hud';
    vrToggleSbs.textContent = vr.sbs3d ? '3D SBS' : 'MONO';
    vrToggleSbs.classList.toggle('on', vr.sbs3d);
    vib(10);
  }});
  document.getElementById('vrSelectMig').addEventListener('click', function(){{
    vib(12);
    sendPacket('select_aircraft', {{aircraft: 'mig41'}});
    sendPacket('toggle_helmet_visor', {{on: true}});
  }});
  vrGyroBtn.addEventListener('click', function(){{ vib(10); enableVrGyro(); }});
  document.getElementById('vrRecenter').addEventListener('click', vrRecenterPose);
  document.getElementById('vrIpdDown').addEventListener('click', function(){{
    vr.ipdMm = Math.max(54, vr.ipdMm - 1); vrIpdLbl.textContent = vr.ipdMm.toFixed(0) + 'mm'; vib(6);
  }});
  document.getElementById('vrIpdUp').addEventListener('click', function(){{
    vr.ipdMm = Math.min(76, vr.ipdMm + 1); vrIpdLbl.textContent = vr.ipdMm.toFixed(0) + 'mm'; vib(6);
  }});
  vrLensBtn.addEventListener('click', function(){{
    vr.lensOn = !vr.lensOn; vrLensBtn.classList.toggle('on', vr.lensOn); vib(8);
  }});
  document.getElementById('vrFullBtn').addEventListener('click', function(){{ vib(10); requestVrFullscreen(); }});
  document.getElementById('vrDogfightBtn').addEventListener('click', function(){{ vib(14); sendPacket('toggle_dogfight', {{}}); }});
  document.getElementById('vrGunsBtn').addEventListener('click', function(){{ vib(12); sendPacket('dogfight_guns', {{}}); }});
  document.getElementById('vrFlareBtn').addEventListener('click', function(){{ vib(14); sendPacket('dogfight_flare', {{}}); }});
  document.getElementById('vrFireBtn').addEventListener('click', function(){{
    vib(18);
    sendPacket(vr.hmsLockId ? 'vr_fire_hms' : 'fire_sim', {{target_id: vr.hmsLockId || ''}});
  }});

  // 30 Hz smooth stick transmission (60 Hz bursts on motion, 4 Hz keepalive heartbeat)
  let idleTick = 0;
  setInterval(function(){{
    if(vr.active) return;
    const moving = (st.pitch !== 0 || st.roll !== 0 || st.yaw !== 0 || st.throttle !== 0 || st.level !== 0);
    idleTick++;
    if(moving || idleTick >= 8){{
      idleTick = 0;
      sendPacket();
    }}
  }}, 33);

  connectWS();
  if(INITIAL_VIEW === 'vr_sbs' || INITIAL_VIEW === 'mig_hud'){{
    setTimeout(function(){{ openVrView(INITIAL_VIEW); }}, 120);
  }}
}})();
</script>
</body>
</html>"""


# ---------------------------------------------------------------------------
# Dual-Protocol LAN WebSocket + HTTP Server for Live Phone Flight Controllers
# ---------------------------------------------------------------------------

class VtgPhoneControllerServer:
    """Zero-dependency LAN WebSocket + HTTP smartphone flight controller server."""

    def __init__(
        self,
        *,
        bind_host: str = "0.0.0.0",
        preferred_port: int = 8795,
        on_action: Callable[[str, dict[str, Any]], None] | None = None,
        on_client_change: Callable[[int], None] | None = None,
        get_telemetry: Callable[[], Mapping[str, Any]] | None = None,
        multiplayer_hub: Any = None,
        skymesh_node: Any = None,
        open_world: Any = None,
    ) -> None:
        self._bind_host = str(bind_host)
        self._preferred_port = int(preferred_port)
        self._on_action = on_action
        self._on_client_change = on_client_change
        self._get_telemetry = get_telemetry
        self._mp_hub = multiplayer_hub
        self._skymesh = skymesh_node
        self._open_world = open_world

        self._token: str = secrets.token_urlsafe(12)
        self._lan_ip: str = detect_lan_ipv4()
        self._port: int = 0
        self._url: str = ""
        self._vr_url: str = ""
        self._play_url: str = ""
        self._qr_matrix: list[list[bool]] = []
        self._html_bytes: bytes = b""
        self._vr_html_bytes: bytes = b""
        self._hud_html_bytes: bytes = b""
        self._play_html_bytes: bytes = b""

        self._lock = threading.Lock()
        self._sock: socket.socket | None = None
        self._running: bool = False
        self._accept_thread: threading.Thread | None = None
        self._push_thread: threading.Thread | None = None
        self._ws_clients: set[socket.socket] = set()
        self._http_clients: dict[str, float] = {}  # peer_ip -> last_seen_mono

        # Live analog control state (auto-decays to neutral after 0.65s deadman timeout)
        self._pitch: float = 0.0
        self._roll: float = 0.0
        self._yaw: float = 0.0
        self._throttle: float = 0.0
        self._level: int = 0
        self._last_input_mono: float = 0.0
        self._packets_rx: int = 0
        self._pending_actions: deque[tuple[str, dict[str, Any]]] = deque(maxlen=32)

        # Live Bidirectional Phone 3D VR Headset Telemetry (MiG-41 ZSh-10X / HMDS Sync)
        self._vr_active: bool = False
        self._vr_sbs_3d: bool = False
        self._vr_hud_mode: str = "pad"
        self._vr_head_yaw_deg: float = 0.0
        self._vr_head_pitch_deg: float = 0.0
        self._vr_head_roll_deg: float = 0.0
        self._vr_head_quat: tuple[float, float, float, float] = (1.0, 0.0, 0.0, 0.0)
        self._vr_gyro_dps: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self._vr_ipd_mm: float = 64.0
        self._vr_lens_k1: float = 0.18
        self._vr_fov_deg: float = 92.0
        self._vr_hms_lock_id: str = ""
        self._vr_sync_enabled: bool = True
        self._vr_last_mono: float = 0.0
        self._vr_packets_rx: int = 0

    def attach_open_world(self, open_world: Any) -> None:
        self._open_world = open_world

    @property
    def token(self) -> str:
        return self._token

    @property
    def port(self) -> int:
        return self._port

    @property
    def url(self) -> str:
        return self._url

    @property
    def vr_url(self) -> str:
        return self._vr_url

    @property
    def qr_matrix(self) -> list[list[bool]]:
        return self._qr_matrix

    def _token_ok(self, candidate: str) -> bool:
        return bool(candidate) and hmac.compare_digest(str(candidate), self._token)

    def connected_count(self) -> int:
        now = time.monotonic()
        with self._lock:
            stale = [ip for ip, t in self._http_clients.items() if (now - t) > 5.0]
            for ip in stale:
                self._http_clients.pop(ip, None)
            return len(self._ws_clients) + len(self._http_clients)

    def status(self) -> dict[str, Any]:
        cnt = self.connected_count()
        now = time.monotonic()
        with self._lock:
            rx = self._packets_rx
            active = (now - self._last_input_mono) < 0.65
            vr_live = self._vr_active and ((now - self._vr_last_mono) <= 1.6)
            vr_sbs = self._vr_sbs_3d
            vr_mode = self._vr_hud_mode if vr_live else "pad"
            vr_ipd = self._vr_ipd_mm
            vr_yaw = self._vr_head_yaw_deg
            vr_pit = self._vr_head_pitch_deg
            vr_rx = self._vr_packets_rx
        res: dict[str, Any] = {
            "ok": self._running and self._port > 0,
            "contract": VTG_PHONE_CONTRACT,
            "vr_contract": VTG_VR_HEADSET_CONTRACT,
            "running": self._running,
            "lan_ip": self._lan_ip,
            "port": self._port,
            "url": self._url,
            "vr_url": self._vr_url,
            "play_url": self._play_url,
            "short_host": f"{self._lan_ip}:{self._port}" if self._port else "",
            "connected_phones": cnt,
            "input_active": active,
            "packets_rx": rx,
            "vr_active": vr_live,
            "vr_sbs_3d": vr_sbs if vr_live else False,
            "vr_hud_mode": vr_mode,
            "vr_ipd_mm": round(vr_ipd, 1),
            "vr_head_yaw_deg": round(vr_yaw, 2) if vr_live else 0.0,
            "vr_head_pitch_deg": round(vr_pit, 2) if vr_live else 0.0,
            "vr_packets_rx": vr_rx,
            "qr_size": len(self._qr_matrix),
            **constitutional_metadata(),
        }
        return res

    def read_vr_telemetry(self) -> dict[str, Any]:
        """Return live synced Phone 3D VR Headset pose, quaternion & stereo optics (1.6s deadman)."""
        now = time.monotonic()
        with self._lock:
            fresh = self._vr_active and ((now - self._vr_last_mono) <= 1.6)
            if not fresh:
                return {
                    "contract": VTG_VR_HEADSET_CONTRACT,
                    "active": False,
                    "vr_active": False,
                    "sbs_3d": False,
                    "hud_mode": "pad",
                    "head_yaw_deg": 0.0,
                    "head_pitch_deg": 0.0,
                    "head_roll_deg": 0.0,
                    "head_quat": [1.0, 0.0, 0.0, 0.0],
                    "gyro_dps": [0.0, 0.0, 0.0],
                    "ipd_mm": self._vr_ipd_mm,
                    "lens_k1": self._vr_lens_k1,
                    "fov_deg": self._vr_fov_deg,
                    "hms_lock_id": "",
                    "sync_enabled": self._vr_sync_enabled,
                    "vr_packets_rx": self._vr_packets_rx,
                }
            ipd = self._vr_ipd_mm
            k1 = self._vr_lens_k1
            st_mid = compute_vr_stereo_projection(ipd_mm=ipd, depth_m=4.2, lens_k1=k1)
            st_near = compute_vr_stereo_projection(ipd_mm=ipd, depth_m=1.6, lens_k1=k1)
            return {
                "contract": VTG_VR_HEADSET_CONTRACT,
                "active": True,
                "vr_active": True,
                "sbs_3d": bool(self._vr_sbs_3d),
                "hud_mode": self._vr_hud_mode,
                "head_yaw_deg": round(self._vr_head_yaw_deg, 2),
                "head_pitch_deg": round(self._vr_head_pitch_deg, 2),
                "head_roll_deg": round(self._vr_head_roll_deg, 2),
                "head_quat": [round(c, 5) for c in self._vr_head_quat],
                "gyro_dps": [round(c, 2) for c in self._vr_gyro_dps],
                "ipd_mm": round(ipd, 1),
                "lens_k1": round(k1, 3),
                "fov_deg": round(self._vr_fov_deg, 1),
                "hms_lock_id": self._vr_hms_lock_id,
                "sync_enabled": bool(self._vr_sync_enabled),
                "vr_packets_rx": self._vr_packets_rx,
                "stereo_mid_disparity_px": st_mid["disparity_px"],
                "stereo_near_disparity_px": st_near["disparity_px"],
            }

    def apply_vr_telemetry(self, msg: Mapping[str, Any], *, peer_ip: str = "", via_http: bool = False) -> None:
        """Ingest live 3D VR headset orientation/quaternion/IPD telemetry from the paired phone."""
        now = time.monotonic()
        prev_cnt = self.connected_count()
        hq_raw = msg.get("head_quat")
        if isinstance(hq_raw, (list, tuple)) and len(hq_raw) == 4:
            hq = quat_normalize((_clamp(hq_raw[0], -2.0, 2.0), _clamp(hq_raw[1], -2.0, 2.0), _clamp(hq_raw[2], -2.0, 2.0), _clamp(hq_raw[3], -2.0, 2.0)))
        else:
            hq = (1.0, 0.0, 0.0, 0.0)
        gd_raw = msg.get("gyro_dps")
        if isinstance(gd_raw, (list, tuple)) and len(gd_raw) == 3:
            gd = (_clamp(gd_raw[0], -720.0, 720.0), _clamp(gd_raw[1], -720.0, 720.0), _clamp(gd_raw[2], -720.0, 720.0))
        else:
            gd = (0.0, 0.0, 0.0)

        with self._lock:
            self._vr_active = bool(msg.get("vr_active", True))
            self._vr_sbs_3d = bool(msg.get("sbs_3d", self._vr_sbs_3d))
            hm = str(msg.get("hud_mode") or ("vr_sbs" if self._vr_sbs_3d else "mig_hud")).strip().lower()
            self._vr_hud_mode = hm if hm in ("pad", "mig_hud", "vr_sbs") else "vr_sbs"
            self._vr_head_yaw_deg = _clamp(msg.get("head_yaw_deg", 0.0), -120.0, 120.0)
            self._vr_head_pitch_deg = _clamp(msg.get("head_pitch_deg", 0.0), -75.0, 75.0)
            self._vr_head_roll_deg = _clamp(msg.get("head_roll_deg", 0.0), -60.0, 60.0)
            self._vr_head_quat = hq
            self._vr_gyro_dps = gd
            if "ipd_mm" in msg:
                self._vr_ipd_mm = _clamp(msg.get("ipd_mm", 64.0), 54.0, 76.0)
            if "lens_k1" in msg:
                self._vr_lens_k1 = _clamp(msg.get("lens_k1", 0.18), 0.0, 0.45)
            if "fov_deg" in msg:
                self._vr_fov_deg = _clamp(msg.get("fov_deg", 92.0), 65.0, 120.0)
            if "hms_lock_id" in msg:
                self._vr_hms_lock_id = str(msg.get("hms_lock_id") or "")[:24]
            if "sync_enabled" in msg:
                self._vr_sync_enabled = bool(msg.get("sync_enabled"))
            self._vr_last_mono = now
            self._vr_packets_rx += 1
            if via_http and peer_ip:
                self._http_clients[peer_ip] = now
        new_cnt = self.connected_count()
        if new_cnt != prev_cnt and self._on_client_change is not None:
            try:
                self._on_client_change(new_cnt)
            except Exception:
                pass

    def read_axes(self) -> dict[str, Any]:
        """Return current clamped analog axes (neutralized after 0.65s deadman timeout)."""
        now = time.monotonic()
        with self._lock:
            fresh = (now - self._last_input_mono) <= 0.65
            if not fresh:
                return {"active": False, "pitch": 0.0, "roll": 0.0, "yaw": 0.0, "throttle": 0.0, "level": 0}
            has_motion = (
                abs(self._pitch) > 0.01
                or abs(self._roll) > 0.01
                or abs(self._yaw) > 0.01
                or abs(self._throttle) > 0.01
                or self._level != 0
            )
            return {
                "active": has_motion,
                "pitch": self._pitch,
                "roll": self._roll,
                "yaw": self._yaw,
                "throttle": self._throttle,
                "level": self._level,
            }

    def pop_actions(self) -> list[tuple[str, dict[str, Any]]]:
        with self._lock:
            items = list(self._pending_actions)
            self._pending_actions.clear()
            return items

    def _apply_packet(self, msg: Mapping[str, Any], *, peer_ip: str = "", via_http: bool = False) -> None:
        if str(msg.get("type") or "").strip().lower() == "vr_telemetry":
            self.apply_vr_telemetry(msg, peer_ip=peer_ip, via_http=via_http)
            return
        if isinstance(msg.get("vr"), Mapping):
            self.apply_vr_telemetry(msg["vr"], peer_ip=peer_ip, via_http=via_http)
        now = time.monotonic()
        prev_cnt = self.connected_count()
        with self._lock:
            self._pitch = _clamp(msg.get("pitch", 0.0))
            self._roll = _clamp(msg.get("roll", 0.0))
            self._yaw = _clamp(msg.get("yaw", 0.0))
            self._throttle = _clamp(msg.get("throttle", 0.0))
            self._level = 1 if int(msg.get("level") or 0) else 0
            self._last_input_mono = now
            self._packets_rx += 1
            if via_http and peer_ip:
                self._http_clients[peer_ip] = now
            act = str(msg.get("action") or "").strip().lower()
            if act in _ALLOWED_PHONE_ACTIONS:
                params = msg.get("params") if isinstance(msg.get("params"), Mapping) else {}
                self._pending_actions.append((act, dict(params)))
                if self._on_action is not None:
                    cb = self._on_action
                    p_copy = dict(params)
                else:
                    cb = None
                    p_copy = {}
            else:
                cb = None
                p_copy = {}
        new_cnt = self.connected_count()
        if new_cnt != prev_cnt and self._on_client_change is not None:
            try:
                self._on_client_change(new_cnt)
            except Exception:
                pass
        if cb is not None:
            try:
                cb(act, p_copy)
            except Exception:
                pass

    def start(self) -> dict[str, Any]:
        if self._running:
            return self.status()

        srv: socket.socket | None = None
        chosen_port = 0
        candidates = list(range(self._preferred_port, self._preferred_port + 16)) + [0]
        for port in candidates:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((self._bind_host, port))
                s.listen(16)
                s.settimeout(0.5)
                chosen_port = int(s.getsockname()[1])
                srv = s
                break
            except OSError:
                try:
                    s.close()
                except OSError:
                    pass
        if srv is None:
            return {"ok": False, "error": "Unable to bind LAN port for VTG phone controller"}

        self._sock = srv
        self._port = chosen_port
        self._lan_ip = detect_lan_ipv4()
        self._url = f"http://{self._lan_ip}:{self._port}/c/{self._token}"
        self._vr_url = f"http://{self._lan_ip}:{self._port}/vr/{self._token}"
        self._play_url = f"http://{self._lan_ip}:{self._port}/play/{self._token}"
        self._qr_matrix = build_qr_matrix(self._url)
        self._html_bytes = render_phone_controller_html(self._token, initial_view="pad").encode("utf-8")
        self._vr_html_bytes = render_phone_controller_html(self._token, initial_view="vr_sbs").encode("utf-8")
        self._hud_html_bytes = render_phone_controller_html(self._token, initial_view="mig_hud").encode("utf-8")
        from .gem_multiplayer_engine import render_multiplayer_browser_html
        self._play_html_bytes = render_multiplayer_browser_html(self._token).encode("utf-8")
        self._running = True

        self._accept_thread = threading.Thread(target=self._accept_loop, daemon=True, name="gem-vtg-phone-srv")
        self._accept_thread.start()
        self._push_thread = threading.Thread(target=self._telemetry_push_loop, daemon=True, name="gem-vtg-phone-push")
        self._push_thread.start()
        return self.status()

    def stop(self) -> None:
        self._running = False
        srv = self._sock
        self._sock = None
        if srv is not None:
            try:
                srv.close()
            except OSError:
                pass
        with self._lock:
            clients = list(self._ws_clients)
            self._ws_clients.clear()
            self._http_clients.clear()
        for c in clients:
            try:
                c.close()
            except OSError:
                pass

    def _accept_loop(self) -> None:
        while self._running and self._sock is not None:
            try:
                conn, addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            peer_ip = str(addr[0]) if addr else ""
            threading.Thread(
                target=self._handle_conn,
                args=(conn, peer_ip),
                daemon=True,
                name="gem-vtg-phone-conn",
            ).start()

    def _telemetry_push_loop(self) -> None:
        while self._running:
            with self._lock:
                clients = list(self._ws_clients)
                vr_fast = self._vr_active and ((time.monotonic() - self._vr_last_mono) <= 2.0)
            time.sleep(0.033 if vr_fast else 0.10)
            if not clients or self._get_telemetry is None:
                continue
            try:
                payload = json.dumps(dict(self._get_telemetry()), ensure_ascii=True).encode("utf-8")
                frame = ws_encode_frame(payload, opcode=0x1)
            except Exception:
                continue
            dead: list[socket.socket] = []
            for c in clients:
                try:
                    c.sendall(frame)
                except OSError:
                    dead.append(c)
            if dead:
                self._remove_ws_clients(dead)

    def _remove_ws_clients(self, dead: list[socket.socket]) -> None:
        changed = False
        with self._lock:
            for c in dead:
                if c in self._ws_clients:
                    self._ws_clients.discard(c)
                    changed = True
                try:
                    c.close()
                except OSError:
                    pass
        if changed and self._on_client_change is not None:
            try:
                self._on_client_change(self.connected_count())
            except Exception:
                pass

    def _send_http(
        self,
        conn: socket.socket,
        status: str,
        body: bytes,
        *,
        content_type: str = "text/plain; charset=utf-8",
        extra_headers: list[str] | None = None,
    ) -> None:
        hdrs = [
            f"HTTP/1.1 {status}",
            f"Content-Type: {content_type}",
            f"Content-Length: {len(body)}",
            "Cache-Control: no-store",
            "X-Content-Type-Options: nosniff",
            "Connection: close",
        ]
        if extra_headers:
            hdrs.extend(extra_headers)
        raw = ("\r\n".join(hdrs) + "\r\n\r\n").encode("ascii") + body
        try:
            conn.sendall(raw)
        except OSError:
            pass

    def _handle_conn(self, conn: socket.socket, peer_ip: str) -> None:
        conn.settimeout(3.0)
        try:
            req_buf = bytearray()
            while b"\r\n\r\n" not in req_buf and len(req_buf) < 16384:
                chunk = conn.recv(4096)
                if not chunk:
                    return
                req_buf.extend(chunk)
            sep = req_buf.find(b"\r\n\r\n")
            if sep < 0:
                return
            head = req_buf[:sep].decode("iso-8859-1", errors="replace")
            rest = bytes(req_buf[sep + 4 :])
            lines = head.split("\r\n")
            if not lines:
                return
            parts = lines[0].split(" ")
            if len(parts) < 2:
                return
            method, target = parts[0].upper(), parts[1]
            headers: dict[str, str] = {}
            for ln in lines[1:]:
                k, _, v = ln.partition(":")
                if k:
                    headers[k.strip().lower()] = v.strip()

            parsed = urlsplit(target)
            path = parsed.path
            qs = parse_qs(parsed.query)
            q_tok = (qs.get("token") or [""])[0]

            # 1. Serve mobile controller UI (/c/<token>), Direct 3D VR (/vr/<token>), Mono MiG HUD (/hud/<token>), or Shared Multiplayer Browser Cockpit (/play/<token>)
            if method == "GET" and (path.startswith("/c/") or path.startswith("/vr/") or path.startswith("/hud/") or path.startswith("/play/")):
                prefix, _, rest_tok = path[1:].partition("/")
                url_tok = rest_tok.strip("/")
                if not self._token_ok(url_tok):
                    self._send_http(conn, "403 Forbidden", b"Invalid or expired VTG session token.")
                    return
                view_q = (qs.get("view") or [""])[0].strip().lower()
                if prefix == "play":
                    page_bytes = self._play_html_bytes
                elif prefix == "vr" or view_q == "vr":
                    page_bytes = self._vr_html_bytes
                elif prefix == "hud" or view_q == "hud":
                    page_bytes = self._hud_html_bytes
                else:
                    page_bytes = self._html_bytes
                self._send_http(
                    conn,
                    "200 OK",
                    page_bytes,
                    content_type="text/html; charset=utf-8",
                    extra_headers=[
                        "Content-Security-Policy: default-src 'self' 'unsafe-inline'; connect-src 'self' ws: wss:; img-src 'self' data:;"
                    ],
                )
                return

            # 2. RFC 6455 WebSocket upgrade at /ws?token=<token>
            if method == "GET" and path == "/ws" and headers.get("upgrade", "").lower() == "websocket":
                if not self._token_ok(q_tok):
                    self._send_http(conn, "403 Forbidden", b"Forbidden")
                    return
                sec_key = headers.get("sec-websocket-key", "")
                if not sec_key:
                    self._send_http(conn, "400 Bad Request", b"Missing Sec-WebSocket-Key")
                    return
                accept = ws_compute_accept(sec_key)
                resp = (
                    "HTTP/1.1 101 Switching Protocols\r\n"
                    "Upgrade: websocket\r\n"
                    "Connection: Upgrade\r\n"
                    f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
                ).encode("ascii")
                conn.sendall(resp)
                self._serve_websocket(conn, peer_ip, initial_bytes=rest)
                return

            # 3. HTTP POST fallback at /api/input?token=<token>
            if method == "POST" and path == "/api/input":
                if not self._token_ok(q_tok):
                    self._send_http(conn, "403 Forbidden", b'{"ok":false,"error":"forbidden"}', content_type="application/json")
                    return
                clen = min(16384, max(0, int(headers.get("content-length") or 0)))
                body_b = bytearray(rest)
                while len(body_b) < clen:
                    ch = conn.recv(min(4096, clen - len(body_b)))
                    if not ch:
                        break
                    body_b.extend(ch)
                try:
                    msg = json.loads(bytes(body_b[:clen]).decode("utf-8", errors="replace"))
                    if isinstance(msg, Mapping):
                        self._apply_packet(msg, peer_ip=peer_ip, via_http=True)
                except Exception:
                    pass
                telem = dict(self._get_telemetry()) if self._get_telemetry is not None else {}
                out = json.dumps({"ok": True, "telemetry": telem}, ensure_ascii=True).encode("utf-8")
                self._send_http(conn, "200 OK", out, content_type="application/json")
                return

            # 3B. Dedicated Phone 3D VR Headset Telemetry Sync endpoint at /api/vr_telemetry?token=<token>
            if method == "POST" and path == "/api/vr_telemetry":
                if not self._token_ok(q_tok):
                    self._send_http(conn, "403 Forbidden", b'{"ok":false,"error":"forbidden"}', content_type="application/json")
                    return
                clen = min(16384, max(0, int(headers.get("content-length") or 0)))
                body_b = bytearray(rest)
                while len(body_b) < clen:
                    ch = conn.recv(min(4096, clen - len(body_b)))
                    if not ch:
                        break
                    body_b.extend(ch)
                try:
                    msg = json.loads(bytes(body_b[:clen]).decode("utf-8", errors="replace"))
                    if isinstance(msg, Mapping):
                        self.apply_vr_telemetry(msg, peer_ip=peer_ip, via_http=True)
                except Exception:
                    pass
                telem = dict(self._get_telemetry()) if self._get_telemetry is not None else {}
                out = json.dumps({"ok": True, "vr": self.read_vr_telemetry(), "telemetry": telem}, ensure_ascii=True).encode("utf-8")
                self._send_http(conn, "200 OK", out, content_type="application/json")
                return

            # 3C. VTG v12.0 Fail-Closed Shared Human + AI Multiplayer Co-Presence & Custom World API (/api/mp/*)
            if path.startswith("/api/mp/"):
                if not self._token_ok(q_tok):
                    self._send_http(conn, "403 Forbidden", b'{"ok":false,"error":"forbidden"}', content_type="application/json")
                    return
                if self._mp_hub is None:
                    self._send_http(conn, "503 Service Unavailable", b'{"ok":false,"error":"mp_hub_disabled"}', content_type="application/json")
                    return
                if method == "GET" and path == "/api/mp/snapshot":
                    out = json.dumps({"ok": True, "snapshot": self._mp_hub.snapshot()}, ensure_ascii=True).encode("utf-8")
                    self._send_http(conn, "200 OK", out, content_type="application/json")
                    return
                if method == "POST":
                    clen = min(16384, max(0, int(headers.get("content-length") or 0)))
                    body_b = bytearray(rest)
                    while len(body_b) < clen:
                        ch = conn.recv(min(4096, clen - len(body_b)))
                        if not ch:
                            break
                        body_b.extend(ch)
                    try:
                        msg = json.loads(bytes(body_b[:clen]).decode("utf-8", errors="replace"))
                        if not isinstance(msg, Mapping):
                            msg = {}
                    except Exception:
                        msg = {}
                    if path == "/api/mp/join":
                        res_mp = self._mp_hub.join_peer(msg, peer_ip=peer_ip)
                    elif path == "/api/mp/state":
                        res_mp = self._mp_hub.update_peer_state(msg, peer_ip=peer_ip)
                    elif path == "/api/mp/build":
                        res_mp = self._mp_hub.place_shared_build(msg, peer_ip=peer_ip)
                    elif path == "/api/mp/world":
                        res_mp = self._mp_hub.switch_or_create_world(msg, peer_ip=peer_ip)
                    elif path == "/api/mp/chat":
                        res_mp = self._mp_hub.post_chat(msg, peer_ip=peer_ip)
                    elif path == "/api/mp/leave":
                        res_mp = self._mp_hub.leave_peer(str(msg.get("peer_id") or ""))
                    else:
                        res_mp = {"ok": False, "error": "unknown_mp_endpoint"}
                    code_s = "200 OK" if res_mp.get("ok") else ("429 Too Many Requests" if res_mp.get("error") == "rate_limited" else "400 Bad Request")
                    out = json.dumps(res_mp, ensure_ascii=True).encode("utf-8")
                    self._send_http(conn, code_s, out, content_type="application/json")
                    return

            # 3D. VTG v15.0 Fail-Closed GEM-N SkyMesh Self-Strengthening P2P Mesh API (/api/mesh/*)
            if path.startswith("/api/mesh/"):
                if not self._token_ok(q_tok):
                    self._send_http(conn, "403 Forbidden", b'{"ok":false,"error":"forbidden"}', content_type="application/json")
                    return
                sm = self._skymesh if self._skymesh is not None else getattr(self._mp_hub, "skymesh", None)
                if sm is None:
                    self._send_http(conn, "503 Service Unavailable", b'{"ok":false,"error":"skymesh_disabled"}', content_type="application/json")
                    return
                if method == "GET" and path == "/api/mesh/status":
                    out = json.dumps({"ok": True, "mesh": sm.status()}, ensure_ascii=True).encode("utf-8")
                    self._send_http(conn, "200 OK", out, content_type="application/json")
                    return
                if method == "GET" and path == "/api/mesh/peers":
                    peers = sm.dht.all_peers()
                    out = json.dumps({"ok": True, "peer_count": len(peers), "peers": peers}, ensure_ascii=True).encode("utf-8")
                    self._send_http(conn, "200 OK", out, content_type="application/json")
                    return
                if method == "GET" and path == "/api/mesh/worlds":
                    out = json.dumps({"ok": True, "worlds": sm.swarm.list_worlds()}, ensure_ascii=True).encode("utf-8")
                    self._send_http(conn, "200 OK", out, content_type="application/json")
                    return
                if method == "POST":
                    clen = min(16384, max(0, int(headers.get("content-length") or 0)))
                    body_b = bytearray(rest)
                    while len(body_b) < clen:
                        ch = conn.recv(min(4096, clen - len(body_b)))
                        if not ch:
                            break
                        body_b.extend(ch)
                    try:
                        msg = json.loads(bytes(body_b[:clen]).decode("utf-8", errors="replace"))
                        if not isinstance(msg, Mapping):
                            msg = {}
                    except Exception:
                        msg = {}
                    if path == "/api/mesh/connect":
                        tgt = str(msg.get("target") or msg.get("uri") or "")
                        if not tgt and msg.get("host"):
                            tgt = f"{msg['host']}:{int(msg.get('port') or 47895)}"
                        res_m = sm.connect_uri(tgt)
                    elif path == "/api/mesh/mode":
                        res_m = sm.set_mode(str(msg.get("mode") or "lan"))
                    elif path == "/api/mesh/seed":
                        if msg.get("content_id"):
                            res_m = sm.request_world(str(msg["content_id"]))
                        elif isinstance(msg.get("world"), Mapping):
                            res_m = sm.publish_and_announce_world(msg["world"])
                        elif self._mp_hub is not None:
                            wid = str(msg.get("world_id") or self._mp_hub.active_world_id)
                            wobj = getattr(self._mp_hub, "_worlds", {}).get(wid)
                            res_m = sm.publish_and_announce_world(wobj) if wobj else {"ok": False, "error": "world_not_found"}
                        else:
                            res_m = {"ok": False, "error": "missing_world"}
                    else:
                        res_m = {"ok": False, "error": "unknown_mesh_endpoint"}
                    code_s = "200 OK" if res_m.get("ok") else "400 Bad Request"
                    out = json.dumps(res_m, ensure_ascii=True).encode("utf-8")
                    self._send_http(conn, code_s, out, content_type="application/json")
                    return

            # 3E. VTG v16.0 Fail-Closed Open-World Universe API (/api/openworld/*)
            if path.startswith("/api/openworld/"):
                if not self._token_ok(q_tok):
                    self._send_http(conn, "403 Forbidden", b'{"ok":false,"error":"forbidden"}', content_type="application/json")
                    return
                ow = self._open_world if self._open_world is not None else getattr(self._mp_hub, "open_world", None)
                if ow is None:
                    self._send_http(conn, "503 Service Unavailable", b'{"ok":false,"error":"openworld_disabled"}', content_type="application/json")
                    return
                if method == "GET" and path == "/api/openworld/status":
                    st_ow = ow.status() if hasattr(ow, "status") else ow.get_status()
                    if isinstance(st_ow, Mapping) and "ok" not in st_ow:
                        st_ow = {"ok": True, **dict(st_ow)}
                    out = json.dumps(st_ow, ensure_ascii=True).encode("utf-8")
                    self._send_http(conn, "200 OK", out, content_type="application/json")
                    return
                if method == "GET" and path == "/api/openworld/bodies":
                    q_s = (qs.get("q") or [""])[0]
                    sc_raw = (qs.get("scale") or [""])[0].strip()
                    sc_i = int(sc_raw) if sc_raw.lstrip("-").isdigit() else None
                    lim_raw = (qs.get("limit") or ["24"])[0].strip()
                    lim_i = max(1, min(100, int(lim_raw) if lim_raw.isdigit() else 24))
                    bodies = ow.search_bodies(q_s, scale=sc_i, limit=lim_i) if hasattr(ow, "search_bodies") else []
                    out = json.dumps({"ok": True, "count": len(bodies), "bodies": bodies}, ensure_ascii=True).encode("utf-8")
                    self._send_http(conn, "200 OK", out, content_type="application/json")
                    return
                if method == "GET" and path == "/api/openworld/colonies":
                    b_filt = (qs.get("body") or [""])[0].strip() or None
                    cols = ow.list_colonies(body_id=b_filt) if hasattr(ow, "list_colonies") else []
                    out = json.dumps({"ok": True, "count": len(cols), "colonies": cols}, ensure_ascii=True).encode("utf-8")
                    self._send_http(conn, "200 OK", out, content_type="application/json")
                    return
                if method == "GET" and path == "/api/openworld/players":
                    pls = ow.list_players() if hasattr(ow, "list_players") else []
                    out = json.dumps({"ok": True, "count": len(pls), "players": pls}, ensure_ascii=True).encode("utf-8")
                    self._send_http(conn, "200 OK", out, content_type="application/json")
                    return
                if method == "POST":
                    try:
                        raw_cl = headers.get("content-length")
                        clen = int(raw_cl) if raw_cl is not None else 0
                    except (TypeError, ValueError):
                        self._send_http(conn, "400 Bad Request", b'{"ok":false,"error":"invalid_content_length"}', content_type="application/json")
                        return
                    if clen < 0 or clen > 65536:
                        self._send_http(conn, "400 Bad Request", b'{"ok":false,"error":"invalid_content_length"}', content_type="application/json")
                        return
                    body_b = bytearray(rest)
                    while len(body_b) < clen:
                        ch = conn.recv(min(4096, clen - len(body_b)))
                        if not ch:
                            break
                        body_b.extend(ch)
                    if len(body_b) < clen:
                        self._send_http(conn, "400 Bad Request", b'{"ok":false,"error":"incomplete_body"}', content_type="application/json")
                        return
                    try:
                        def _reject_nan(tok_nan: str) -> Any:
                            raise ValueError(f"non_finite:{tok_nan}")

                        msg = json.loads(
                            bytes(body_b[:clen]).decode("utf-8", errors="strict"),
                            parse_constant=_reject_nan,
                        )
                        if not isinstance(msg, dict):
                            raise ValueError("json_not_object")
                    except Exception:
                        self._send_http(conn, "400 Bad Request", b'{"ok":false,"error":"invalid_json"}', content_type="application/json")
                        return

                    def _parse_opt_float(val: Any) -> tuple[bool, float | None]:
                        if val is None:
                            return (True, None)
                        if isinstance(val, bool) or not isinstance(val, (int, float)):
                            try:
                                if isinstance(val, str):
                                    fval = float(val)
                                else:
                                    return (False, None)
                            except (TypeError, ValueError):
                                return (False, None)
                        else:
                            fval = float(val)
                        if not math.isfinite(fval):
                            return (False, None)
                        return (True, fval)

                    sm = self._skymesh if self._skymesh is not None else getattr(self._mp_hub, "skymesh", None)
                    if path == "/api/openworld/visit":
                        tgt = str(msg.get("body") or msg.get("body_id") or msg.get("target") or "").strip()
                        res_ow = ow.visit_body(tgt) if hasattr(ow, "visit_body") else {"ok": False, "error": "unsupported"}
                    elif path == "/api/openworld/eva":
                        act_e = str(msg.get("action") or "disembark").strip().lower()
                        if hasattr(ow, "handle_eva_http"):
                            res_ow = ow.handle_eva_http(msg)
                        elif act_e in ("board", "embark"):
                            res_ow = ow.board() if hasattr(ow, "board") else {"ok": False, "error": "unsupported"}
                        elif act_e in ("disembark", "exit"):
                            ac_id = str(msg.get("aircraft_id") or "").strip() or None
                            res_ow = ow.disembark(aircraft_id=ac_id) if hasattr(ow, "disembark") else {"ok": False, "error": "unsupported"}
                        elif act_e == "emote" and hasattr(ow, "set_eva_state"):
                            res_ow = ow.set_eva_state(emote=str(msg.get("emote") or "wave"))
                        elif act_e == "jump" and hasattr(ow, "set_eva_state"):
                            res_ow = ow.set_eva_state(jump=True)
                        elif act_e == "move" and hasattr(ow, "set_eva_state"):
                            ok_x, fx = _parse_opt_float(msg.get("x", 0.0))
                            ok_y, fy = _parse_opt_float(msg.get("y", 0.0))
                            ok_z, fz = _parse_opt_float(msg.get("z", 0.0))
                            ok_w, fw = _parse_opt_float(msg.get("yaw", 0.0))
                            if not (ok_x and ok_y and ok_z and ok_w) or fx is None or fy is None or fz is None or fw is None:
                                self._send_http(conn, "400 Bad Request", b'{"ok":false,"error":"invalid_number"}', content_type="application/json")
                                return
                            res_ow = ow.set_eva_state(x=fx, y=fy, z=fz, yaw=fw)
                        else:
                            res_ow = {"ok": False, "error": "unknown_eva_action"}
                        if res_ow.get("ok") and sm is not None and hasattr(sm, "broadcast_eva_pose"):
                            eva_d = res_ow.get("eva")
                            if not isinstance(eva_d, Mapping):
                                ep_obj = getattr(ow, "eva_pose", None)
                                eva_d = ep_obj.to_dict() if hasattr(ep_obj, "to_dict") else {}
                            try:
                                sm.broadcast_eva_pose(
                                    x=float(eva_d.get("x", 0.0)),
                                    y=float(eva_d.get("y", 0.0)),
                                    z=float(eva_d.get("z", 0.0)),
                                    yaw=float(eva_d.get("yaw", 0.0)),
                                    pitch=float(eva_d.get("pitch", 0.0)),
                                    on_foot=bool(eva_d.get("on_foot", False)),
                                    body_id=str(eva_d.get("body_id") or getattr(getattr(ow, "active_body", None), "body_id", "")),
                                    aircraft_id=str(eva_d.get("aircraft_id") or "f35x"),
                                    emote=str(eva_d.get("emote") or "idle"),
                                )
                            except Exception:
                                pass
                    elif path == "/api/openworld/colonize":
                        b_arg = str(msg.get("body") or msg.get("body_id") or "").strip() or None
                        n_arg = str(msg.get("name") or "").strip() or None
                        m_arg = str(msg.get("module") or msg.get("kind") or "habitat_dome").strip()
                        bld_arg = str(msg.get("builder") or "").strip() or None
                        ok_x, x_arg = _parse_opt_float(msg["x"]) if "x" in msg else (True, None)
                        ok_z, z_arg = _parse_opt_float(msg["z"]) if "z" in msg else (True, None)
                        if not (ok_x and ok_z):
                            self._send_http(conn, "400 Bad Request", b'{"ok":false,"error":"invalid_number"}', content_type="application/json")
                            return
                        res_ow = ow.colonize_body(
                            body=b_arg,
                            name=n_arg,
                            module=m_arg,
                            x=x_arg,
                            z=z_arg,
                            builder=bld_arg,
                        ) if hasattr(ow, "colonize_body") else {"ok": False, "error": "unsupported"}
                        if res_ow.get("ok") and sm is not None:
                            try:
                                if res_ow.get("colony") and hasattr(sm, "send_colony_sync"):
                                    sm.send_colony_sync(res_ow["colony"])
                                crdt_fn = getattr(sm, "send_crdt_build", None) or getattr(sm, "broadcast_crdt_build", None)
                                if res_ow.get("module") and callable(crdt_fn):
                                    mod_d = dict(res_ow["module"])
                                    if res_ow.get("colony"):
                                        mod_d.setdefault("colony_id", res_ow["colony"].get("colony_id", ""))
                                        mod_d.setdefault("body_id", res_ow["colony"].get("body_id", ""))
                                    crdt_fn(mod_d)
                            except Exception:
                                pass
                    elif path == "/api/openworld/meet":
                        cs = str(msg.get("callsign") or msg.get("pilot") or msg.get("peer_id") or "").strip()
                        res_ow = ow.meet_pilot(cs) if hasattr(ow, "meet_pilot") else {"ok": False, "error": "unsupported"}
                        if res_ow.get("ok") and sm is not None and hasattr(sm, "broadcast_eva_pose"):
                            eva_d = res_ow.get("eva")
                            if isinstance(eva_d, Mapping):
                                try:
                                    sm.broadcast_eva_pose(
                                        x=float(eva_d.get("x", 0.0)),
                                        y=float(eva_d.get("y", 0.0)),
                                        z=float(eva_d.get("z", 0.0)),
                                        yaw=float(eva_d.get("yaw", 0.0)),
                                        pitch=float(eva_d.get("pitch", 0.0)),
                                        on_foot=bool(eva_d.get("on_foot", True)),
                                        body_id=str(eva_d.get("body_id") or ""),
                                        aircraft_id=str(eva_d.get("aircraft_id") or "f35x"),
                                        emote=str(eva_d.get("emote") or "idle"),
                                    )
                                except Exception:
                                    pass
                    else:
                        res_ow = {"ok": False, "error": "unknown_openworld_endpoint"}
                    code_s = "200 OK" if res_ow.get("ok") else "400 Bad Request"
                    out = json.dumps(res_ow, ensure_ascii=True, allow_nan=False).encode("utf-8")
                    self._send_http(conn, code_s, out, content_type="application/json")
                    return

            # 4. Health ping & live telemetry snapshot (token-gated)
            if method == "GET" and path == "/api/state":
                if not self._token_ok(q_tok):
                    self._send_http(conn, "403 Forbidden", b'{"ok":false}', content_type="application/json")
                    return
                telem = dict(self._get_telemetry()) if self._get_telemetry is not None else {}
                out = json.dumps({"ok": True, "vr": self.read_vr_telemetry(), "telemetry": telem}, ensure_ascii=True).encode("utf-8")
                self._send_http(conn, "200 OK", out, content_type="application/json")
                return

            self._send_http(conn, "403 Forbidden", b"GEM-N VTG Phone Controller: scan QR code on desktop.")
        except OSError:
            pass
        finally:
            with self._lock:
                is_ws = conn in self._ws_clients
            if not is_ws:
                try:
                    conn.close()
                except OSError:
                    pass

    def _serve_websocket(self, conn: socket.socket, peer_ip: str, *, initial_bytes: bytes = b"") -> None:
        conn.setblocking(False)
        with self._lock:
            self._ws_clients.add(conn)
            cnt = len(self._ws_clients) + len(self._http_clients)
        if self._on_client_change is not None:
            try:
                self._on_client_change(cnt)
            except Exception:
                pass
        # Send immediate telemetry snapshot upon connect
        if self._get_telemetry is not None:
            try:
                init_p = json.dumps(dict(self._get_telemetry()), ensure_ascii=True).encode("utf-8")
                conn.sendall(ws_encode_frame(init_p, opcode=0x1))
            except OSError:
                pass

        buf = bytearray(initial_bytes)
        try:
            while self._running:
                r, _, _ = select.select([conn], [], [], 0.25)
                if not r:
                    continue
                try:
                    chunk = conn.recv(4096)
                except BlockingIOError:
                    continue
                if not chunk:
                    break
                buf.extend(chunk)
                while True:
                    decoded = ws_try_decode_frame(buf)
                    if decoded is None:
                        break
                    opcode, payload, consumed = decoded
                    del buf[:consumed]
                    if opcode == 0x8:  # Close
                        return
                    if opcode == 0x9:  # Ping -> Pong
                        try:
                            conn.sendall(ws_encode_frame(payload, opcode=0xA))
                        except OSError:
                            return
                    elif opcode == 0x1:  # Text JSON input
                        try:
                            msg = json.loads(payload.decode("utf-8", errors="replace"))
                            if isinstance(msg, Mapping):
                                self._apply_packet(msg, peer_ip=peer_ip, via_http=False)
                        except Exception:
                            pass
        except OSError:
            pass
        finally:
            self._remove_ws_clients([conn])
