#!/usr/bin/env python3
"""Nuclide Research ||| - GEM Core-47 (C47) Commodore64 (iPhone 15 A16) Packager.

Builds and SHA-384-seals the complete multi-tier GEM Core-47 silicon bundle for
Commodore64 (Apple iPhone 15, iPhone15,4, t8120 Apple A16 Bionic arm64e):

  1. core47_c64.wasm (< 64 KiB, C47 < C64): All 12 zero-heap Digital Research
     C99 kernels compiled via clang-18 --target=wasm32 -Oz -flto + wasm-ld-18
     with 0 imports and 0 B heap.
  2. GEM47-Core47-Commodore64.html: Self-contained, zero-CDN, strict-CSP iPhone
     15 OLED cockpit embedding core47_c64.wasm with live CRC-32C + SHA-384
     self-attestation, 12/12 BIST matrix, Halbwachs 4-state Comms v2 diagram,
     100k-op Apple A16 Bionic silicon benchmark, Entry 025 Audio VPIN live mic
     (or synthetic fallback on HTTP), Kloster Q15 gate, Band 14 CRC-32C, and
     interactive CORE47> shell.
  3. GEM-Core47.utm / GEM-Core47.utm.zip: Ready-to-boot bare-metal x86 QEMU VM
     for official App Store UTM SE carrying core47_x86_bios.img (47.8 KB flat
     zero-Linux Hot Pink VGA kernel).
  4. core47_c99_kit/: Portable clean-room C99 sources + CLI runner for a-Shell.
  5. Companion bare-metal binaries: core47_x86.elf, core47_x86.bin,
     core47_x86_bios.img, core47_arm64.elf, core47_arm64.bin.
  6. SHA384SUMS.commodore64 & bundle_manifest.json.

Constitutional scope: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import argparse
import base64
import datetime
import hashlib
import json
import pathlib
import plistlib
import shutil
import struct
import subprocess
import sys
import uuid
import zipfile
import zlib
from typing import Any

CONSTITUTIONAL: dict[str, Any] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
WASM_DIR = REPO_ROOT / "native" / "baremetal_wasm"
X86_DIR = REPO_ROOT / "native" / "baremetal_x86"
ARM64_DIR = REPO_ROOT / "native" / "baremetal_arm64"
C99_DIR = REPO_ROOT / "native" / "c99"

C64_RAM_BYTES = 65536


def _sha384_bytes(data: bytes) -> str:
    return hashlib.sha384(data).hexdigest()


def _sha384_file(path: pathlib.Path) -> str:
    h = hashlib.sha384()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _crc32c_bytes(data: bytes) -> int:
    crc = 0xFFFFFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ (0x82F63B78 if (crc & 1) else 0)
    return (~crc) & 0xFFFFFFFF


def _make_icon_png(size: int = 180) -> bytes:
    """Generate a crisp zero-dependency Obsidian + Blue/White/Pink ||| PNG icon."""
    width = height = size
    rows = bytearray()
    cx = width // 2
    cy = height // 2
    bar_w = max(8, width // 12)
    bar_h = int(height * 0.50)
    bar_gap = max(8, width // 11)
    y0 = cy - bar_h // 2
    y1 = cy + bar_h // 2
    x_mid = cx
    x_left = cx - bar_w - bar_gap
    x_right = cx + bar_w + bar_gap
    border = max(4, width // 30)

    for y in range(height):
        rows.append(0)  # PNG filter type 0
        for x in range(width):
            r, g, b, a = 11, 11, 13, 255  # Obsidian #0B0B0D
            if x < border or x >= width - border or y < border or y >= height - border:
                r, g, b = 236, 72, 153  # Hot Pink #EC4899 frame
            elif y0 <= y < y1:
                if abs(x - x_left) <= bar_w // 2:
                    r, g, b = 96, 165, 250  # Electric Blue #60A5FA
                elif abs(x - x_mid) <= bar_w // 2:
                    r, g, b = 248, 249, 250  # Crisp White #F8F9FA
                elif abs(x - x_right) <= bar_w // 2:
                    r, g, b = 236, 72, 153  # Hot Pink #EC4899
            rows.extend((r, g, b, a))

    def chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(rows), level=9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _build_utm_config_plist(img_filename: str) -> bytes:
    """Create a clean UTM SE v4 config.plist booting core47_x86_bios.img (Zero Linux)."""
    cfg = {
        "Backend": "QEMU",
        "ConfigurationVersion": 4,
        "Display": [
            {
                "DownscalingFilter": "Linear",
                "DynamicResolution": False,
                "Hardware": "VGA",
                "NativeResolution": False,
                "UpscalingFilter": "Nearest",
            }
        ],
        "Drive": [
            {
                "Identifier": str(uuid.uuid4()).upper(),
                "ImageName": img_filename,
                "ImageType": "Disk",
                "Interface": "IDE",
                "InterfaceVersion": 2,
                "ReadOnly": True,
            }
        ],
        "Information": {
            "Icon": "computer",
            "IconCustom": False,
            "Name": "GEM Core-47 (C47)",
            "Notes": (
                "Nuclide Research ||| GEM Core-47 (C47) Bare-Metal x86 Silicon Kernel "
                "(47.8 KB, Zero Linux, Zero Heap, 12/12 BIST). "
                "Advisory computational research only."
            ),
            "UUID": str(uuid.uuid4()).upper(),
        },
        "Input": {
            "MaximumUsbShare": 0,
            "UsbBusSupport": "Disabled",
            "UsbSharing": False,
        },
        "Network": [],
        "QEMU": {
            "AdditionalArguments": [
                {"Argument": "-boot"},
                {"Argument": "a"},
            ],
            "BalloonDevice": False,
            "DebugLog": False,
            "Hypervisor": False,
            "PS2Controller": True,
            "RNGDevice": False,
            "RTCLocalTime": False,
            "TPMDevice": False,
            "TSO": False,
            "UEFIBoot": False,
        },
        "Serial": [
            {
                "Mode": "BuiltIn",
                "Target": "AutoDevice",
                "Terminal": {
                    "BackgroundColor": "#0B0B0D",
                    "CursorBlink": True,
                    "Font": "Menlo",
                    "FontSize": 13,
                    "ForegroundColor": "#F472B6",
                    "ResizeCommand": "",
                },
            }
        ],
        "Sharing": {
            "ClipboardSharing": True,
            "DirectoryShareMode": "None",
            "DirectoryShareReadOnly": True,
        },
        "Sound": [],
        "System": {
            "Architecture": "i386",
            "CPU": "default",
            "CPUCount": 1,
            "CPUFlagsAdd": [],
            "CPUFlagsRemove": [],
            "ForceMulticore": False,
            "JITCacheSize": 0,
            "MemorySize": 16,
            "Target": "pc",
        },
    }
    return plistlib.dumps(cfg, fmt=plistlib.FMT_XML)


def _render_iphone_cockpit_html(
    wasm_bytes: bytes,
    wasm_sha384: str,
    wasm_crc32c: int,
    x86_bytes: int,
    arm64_bytes: int,
    icon_b64: str,
) -> str:
    """Render the zero-CDN, strict-CSP, offline iPhone 15 OLED Cockpit HTML."""
    wasm_b64 = base64.b64encode(wasm_bytes).decode("ascii")
    wasm_len = len(wasm_bytes)
    wasm_spare = C64_RAM_BYTES - wasm_len
    wasm_crc_hex = f"0x{wasm_crc32c:08X}"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="apple-mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
  <meta name="apple-mobile-web-app-title" content="GEM Core-47">
  <meta name="theme-color" content="#0B0B0D">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline' 'wasm-unsafe-eval'; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; media-src 'self';">
  <link rel="apple-touch-icon" href="data:image/png;base64,{icon_b64}">
  <link rel="icon" type="image/png" href="data:image/png;base64,{icon_b64}">
  <title>Nuclide Research ||| GEM Core-47 · Commodore64</title>
  <style>
    :root {{
      --bg: #0B0B0D;
      --panel: #131419;
      --panel-hi: #1A1C24;
      --border: #2A2D39;
      --pink: #EC4899;
      --pink-hi: #F472B6;
      --rose: #F9A8D4;
      --blue: #60A5FA;
      --blue-deep: #1D4ED8;
      --white: #F8F9FA;
      --muted: #A1A7B5;
      --mono: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
      --sans: -apple-system, BlinkMacSystemFont, "SF Pro Text", system-ui, sans-serif;
    }}
    * {{ box-sizing: border-box; -webkit-tap-highlight-color: transparent; }}
    html, body {{
      margin: 0;
      padding: 0;
      background: var(--bg);
      color: var(--white);
      font-family: var(--sans);
      line-height: 1.45;
      min-height: 100vh;
    }}
    .shell {{
      max-width: 560px;
      margin: 0 auto;
      padding: calc(env(safe-area-inset-top, 12px) + 10px) 14px calc(env(safe-area-inset-bottom, 16px) + 18px) 14px;
    }}
    .topbar {{
      background: var(--pink);
      color: #FFFFFF;
      border-radius: 12px;
      padding: 12px 14px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      margin-bottom: 12px;
    }}
    .brand {{
      font-weight: 800;
      font-size: 15px;
      letter-spacing: 0.02em;
    }}
    .bars {{ font-family: var(--mono); font-weight: 900; }}
    .bar-b {{ color: #DBEAFE; }}
    .bar-w {{ color: #FFFFFF; }}
    .bar-p {{ color: #FCE7F3; }}
    .badge {{
      font-family: var(--mono);
      font-size: 11px;
      font-weight: 700;
      padding: 4px 8px;
      border-radius: 8px;
      background: #0B0B0D;
      color: var(--pink-hi);
      border: 1px solid rgba(255,255,255,0.22);
      white-space: nowrap;
    }}
    .card {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 12px;
      margin-bottom: 10px;
    }}
    .card-head {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      margin-bottom: 8px;
    }}
    .card-title {{
      font-family: var(--mono);
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--rose);
    }}
    .pill {{
      font-family: var(--mono);
      font-size: 11px;
      font-weight: 700;
      padding: 2px 7px;
      border-radius: 6px;
      background: rgba(96, 165, 250, 0.14);
      color: var(--blue);
      border: 1px solid rgba(96, 165, 250, 0.35);
    }}
    .pill.pink {{
      background: rgba(236, 72, 153, 0.16);
      color: var(--pink-hi);
      border-color: rgba(236, 72, 153, 0.45);
    }}
    .metrics {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 8px;
    }}
    .metric {{
      background: var(--panel-hi);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 8px;
    }}
    .metric-k {{
      font-family: var(--mono);
      font-size: 10px;
      color: var(--muted);
      text-transform: uppercase;
    }}
    .metric-v {{
      font-family: var(--mono);
      font-size: 14px;
      font-weight: 800;
      color: var(--white);
      margin-top: 2px;
    }}
    .metric-v.pink {{ color: var(--pink-hi); }}
    .metric-v.blue {{ color: var(--blue); }}
    .bist-grid {{
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 6px;
    }}
    .bist-cell {{
      font-family: var(--mono);
      font-size: 11px;
      font-weight: 700;
      text-align: center;
      padding: 6px 4px;
      border-radius: 7px;
      background: var(--panel-hi);
      border: 1px solid var(--border);
      color: var(--muted);
    }}
    .bist-cell.ok {{
      border-color: rgba(244, 114, 182, 0.55);
      color: var(--pink-hi);
      background: rgba(236, 72, 153, 0.10);
    }}
    .fsm-row {{
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 6px;
      margin-bottom: 8px;
    }}
    .fsm-node {{
      font-family: var(--mono);
      font-size: 11px;
      font-weight: 700;
      text-align: center;
      padding: 7px 4px;
      border-radius: 8px;
      background: var(--panel-hi);
      border: 1px solid var(--border);
      color: var(--blue);
    }}
    .fsm-node.active {{
      background: var(--pink);
      border-color: var(--pink-hi);
      color: #FFFFFF;
    }}
    .kv-line {{
      font-family: var(--mono);
      font-size: 11px;
      color: var(--muted);
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
    }}
    .kv-line strong {{ color: var(--white); }}
    .actions {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 7px;
      margin-bottom: 8px;
    }}
    button {{
      font-family: var(--mono);
      font-size: 12px;
      font-weight: 700;
      min-height: 44px;
      padding: 8px 6px;
      border-radius: 9px;
      border: 1px solid var(--border);
      background: var(--panel-hi);
      color: var(--white);
      cursor: pointer;
    }}
    button.primary {{
      background: var(--pink);
      border-color: var(--pink-hi);
      color: #FFFFFF;
    }}
    button.blue {{
      background: rgba(29, 78, 216, 0.35);
      border-color: rgba(96, 165, 250, 0.65);
      color: var(--white);
    }}
    button:active {{ transform: scale(0.98); }}
    .cmd-form {{
      display: flex;
      gap: 7px;
      margin-bottom: 8px;
    }}
    .cmd-input {{
      flex: 1;
      min-height: 44px;
      padding: 8px 10px;
      border-radius: 9px;
      border: 1px solid var(--border);
      background: #08090B;
      color: var(--white);
      font-family: var(--mono);
      font-size: 13px;
    }}
    .term {{
      background: #060709;
      border: 1px solid var(--border);
      border-radius: 9px;
      padding: 10px;
      font-family: var(--mono);
      font-size: 11.5px;
      line-height: 1.4;
      color: var(--rose);
      max-height: 240px;
      overflow-y: auto;
      white-space: pre-wrap;
      word-break: break-word;
    }}
    .seal {{
      font-family: var(--mono);
      font-size: 10.5px;
      color: var(--muted);
      word-break: break-all;
    }}
    .foot {{
      margin-top: 10px;
      padding: 9px 11px;
      border-radius: 9px;
      background: rgba(236, 72, 153, 0.14);
      border: 1px solid rgba(236, 72, 153, 0.38);
      font-family: var(--mono);
      font-size: 10px;
      color: var(--rose);
      text-align: center;
    }}
  </style>
</head>
<body>
  <div class="shell">
    <header class="topbar">
      <div class="brand">
        Nuclide Research <span class="bars"><span class="bar-b">|</span><span class="bar-w">|</span><span class="bar-p">|</span></span>
        GEM Core-47
      </div>
      <span class="badge" id="attest-badge">BOOTING...</span>
    </header>

    <section class="card">
      <div class="card-head">
        <span class="card-title">Commodore64 Silicon Telemetry (C47 &lt; C64)</span>
        <span class="pill pink" id="bist-pill">0/12 BIST</span>
      </div>
      <div class="metrics">
        <div class="metric">
          <div class="metric-k">WASM Core-47</div>
          <div class="metric-v pink" id="m-wasm">{wasm_len:,} B</div>
        </div>
        <div class="metric">
          <div class="metric-k">C64 64KB Spare</div>
          <div class="metric-v blue" id="m-spare">{wasm_spare / 1024:.1f} KB</div>
        </div>
        <div class="metric">
          <div class="metric-k">Heap / Imports</div>
          <div class="metric-v">0 B / 0</div>
        </div>
        <div class="metric">
          <div class="metric-k">A16 100k Bench</div>
          <div class="metric-v pink" id="m-bench">TAP BENCH</div>
        </div>
        <div class="metric">
          <div class="metric-k">x86 / ARM64</div>
          <div class="metric-v blue">{x86_bytes / 1024:.1f}K / {arm64_bytes / 1024:.1f}K</div>
        </div>
        <div class="metric">
          <div class="metric-k">Ledger CRC32C</div>
          <div class="metric-v" id="m-chain">0x00000000</div>
        </div>
      </div>
    </section>

    <section class="card">
      <div class="card-head">
        <span class="card-title">12-Subsystem Digital Research C99 BIST</span>
        <span class="pill" id="mask-pill">0x00000000</span>
      </div>
      <div class="bist-grid" id="bist-grid">
        <div class="bist-cell" data-bit="0">SCHED</div>
        <div class="bist-cell" data-bit="1">CRC32C</div>
        <div class="bist-cell" data-bit="2">ASYNC</div>
        <div class="bist-cell" data-bit="3">NETISO</div>
        <div class="bist-cell" data-bit="4">BUS0</div>
        <div class="bist-cell" data-bit="5">BUS1</div>
        <div class="bist-cell" data-bit="6">RING0</div>
        <div class="bist-cell" data-bit="7">VMM</div>
        <div class="bist-cell" data-bit="8">INDEX</div>
        <div class="bist-cell" data-bit="9">BCD64</div>
        <div class="bist-cell" data-bit="10">AUDIT</div>
        <div class="bist-cell" data-bit="11">COMMS</div>
      </div>
    </section>

    <section class="card">
      <div class="card-head">
        <span class="card-title">Halbwachs Comms v2 Automaton + Entry 025 VPIN</span>
        <span class="pill pink" id="gate-pill">ANSWER</span>
      </div>
      <div class="fsm-row">
        <div class="fsm-node" id="fsm-S0_IDLE">S0 IDLE</div>
        <div class="fsm-node" id="fsm-S1_LISTEN">S1 LISTEN</div>
        <div class="fsm-node" id="fsm-S2_THINK">S2 THINK</div>
        <div class="fsm-node" id="fsm-S3_SPEAK">S3 SPEAK</div>
      </div>
      <div class="kv-line">
        <span>pre=<strong id="kv-pre">S0_IDLE</strong></span>
        <span>A_tau=<strong id="kv-atau">1</strong></span>
        <span>Phi4_Q15=<strong id="kv-phi4">29490</strong></span>
        <span>DEAD_MIC=<strong id="kv-vpin">PASS</strong></span>
        <span>PREEMPTS=<strong id="kv-preempt">0</strong></span>
        <span>BAND14=<strong id="kv-b14">1</strong></span>
      </div>
    </section>

    <section class="card">
      <div class="card-head">
        <span class="card-title">Direct C99 Silicon Controls</span>
        <span class="pill" id="mic-pill">MIC IDLE</span>
      </div>
      <div class="actions">
        <button type="button" class="primary" id="btn-bench">A16 100k BENCH</button>
        <button type="button" class="blue" id="btn-mic">LIVE MIC VPIN</button>
        <button type="button" class="primary" id="btn-preempt">O(1) PREEMPT</button>
        <button type="button" data-cmd="BIST">RUN BIST</button>
        <button type="button" data-cmd="VPIN DEAD">VPIN DEAD</button>
        <button type="button" data-cmd="VPIN LIVE">VPIN LIVE</button>
        <button type="button" data-cmd="GATE SHARP">GATE SHARP</button>
        <button type="button" data-cmd="GATE SPLIT">GATE SPLIT</button>
        <button type="button" data-cmd="GATE FLAT">GATE FLAT</button>
        <button type="button" data-cmd="COMMS MIC">COMMS MIC</button>
        <button type="button" data-cmd="BAND14 COMMODORE64_A16">BAND14 TX</button>
        <button type="button" data-cmd="AIJSON">AIJSON</button>
      </div>
      <form class="cmd-form" id="cmd-form">
        <input class="cmd-input" id="cmd-input" type="text" autocomplete="off" autocorrect="off" autocapitalize="characters" spellcheck="false" placeholder="CORE47> HELP | VER | PROCS | BAND14 ...">
        <button type="submit" class="blue">RUN</button>
      </form>
      <div class="term" id="term">Initializing freestanding zero-heap C99 Core-47 WASM kernel...</div>
    </section>

    <section class="card">
      <div class="card-head">
        <span class="card-title">Cryptographic Kernel Attestation</span>
        <span class="pill" id="ctx-pill">OFFLINE READY</span>
      </div>
      <div class="seal" id="seal-text">
        WASM CRC-32C: {wasm_crc_hex} | Size: {wasm_len} B | Expected SHA-384: {wasm_sha384[:48]}...
      </div>
    </section>

    <footer class="foot">
      CONSTITUTION: advisory_only=1 clinical_action_authorized=0 cure_claim=0 wet_lab_required=1 sentience=0 zero-heap C47&lt;C64
    </footer>
  </div>

  <script>
  (function () {{
    "use strict";
    const WASM_B64 = "{wasm_b64}";
    const EXPECTED_SHA384 = "{wasm_sha384}";
    const EXPECTED_CRC32C = {wasm_crc32c} >>> 0;
    const EXPECTED_LEN = {wasm_len};

    const $ = (id) => document.getElementById(id);
    const term = $("term");
    let ex = null;
    let mem = null;
    let micStream = null;
    let micCtx = null;
    let micTimer = null;
    const dec = new TextDecoder();
    const enc = new TextEncoder();

    function logLine(text) {{
      term.textContent += (term.textContent ? "\\n" : "") + text;
      term.scrollTop = term.scrollHeight;
    }}

    function b64ToBytes(b64) {{
      const bin = atob(b64);
      const out = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
      return out;
    }}

    function crc32c(bytes) {{
      let crc = 0xFFFFFFFF;
      for (let i = 0; i < bytes.length; i++) {{
        crc ^= bytes[i];
        for (let b = 0; b < 8; b++) {{
          crc = (crc >>> 1) ^ ((crc & 1) ? 0x82F63B78 : 0);
        }}
      }}
      return (~crc) >>> 0;
    }}

    function toHex(buf) {{
      return Array.from(new Uint8Array(buf)).map((b) => b.toString(16).padStart(2, "0")).join("");
    }}

    function readOut() {{
      const p = ex.core47_out_buf();
      const n = ex.core47_out_len();
      return dec.decode(mem.subarray(p, p + n)).trim();
    }}

    function readState() {{
      const p = ex.core47_json_buf();
      const n = ex.core47_json_len();
      return JSON.parse(dec.decode(mem.subarray(p, p + n)));
    }}

    function syncUI() {{
      const st = readState();
      $("bist-pill").textContent = st.bist_passed + "/" + st.bist_total + " BIST";
      $("mask-pill").textContent = "0x" + (st.bist_mask >>> 0).toString(16).toUpperCase().padStart(8, "0");
      $("m-chain").textContent = st.ledger_chain_crc32c;
      $("gate-pill").textContent = st.comms_gate;
      $("kv-pre").textContent = st.comms_pre_state;
      $("kv-atau").textContent = String(st.a_tau);
      $("kv-phi4").textContent = String(st.phi4_q15);
      $("kv-vpin").textContent = st.dead_mic_veto ? "VETO" : "PASS";
      $("kv-preempt").textContent = String(st.preempt_count);
      $("kv-b14").textContent = String(st.band14_tx);

      document.querySelectorAll("#bist-grid .bist-cell").forEach((el) => {{
        const bit = Number(el.getAttribute("data-bit"));
        el.classList.toggle("ok", ((st.bist_mask >>> bit) & 1) === 1);
      }});
      ["S0_IDLE", "S1_LISTEN", "S2_THINK", "S3_SPEAK"].forEach((name) => {{
        const node = $("fsm-" + name);
        if (node) node.classList.toggle("active", st.comms_state === name);
      }});
    }}

    function execCmd(cmd) {{
      if (!ex) return;
      const bytes = enc.encode(cmd);
      const inPtr = ex.core47_in_buf();
      mem.set(bytes.subarray(0, 250), inPtr);
      ex.core47_exec_cmd(Math.min(bytes.length, 250));
      logLine("CORE47> " + cmd);
      const out = readOut();
      if (out) logLine(out);
      syncUI();
    }}

    function runBench() {{
      if (!ex) return;
      const t0 = performance.now();
      const crc = ex.core47_bench_100k() >>> 0;
      const dt = performance.now() - t0;
      const nsPerOp = (dt * 1e6) / 100000.0;
      $("m-bench").textContent = nsPerOp.toFixed(1) + " ns/op";
      logLine("A16 BENCH> 100,000 A_tau+CRC32C ops in " + dt.toFixed(2) + " ms (" + nsPerOp.toFixed(1) + " ns/op) crc=0x" + crc.toString(16).toUpperCase().padStart(8, "0"));
      syncUI();
    }}

    async function toggleMicVpin() {{
      if (!ex) return;
      if (micTimer) {{
        clearInterval(micTimer);
        micTimer = null;
        if (micStream) micStream.getTracks().forEach((t) => t.stop());
        if (micCtx) await micCtx.close();
        micStream = null;
        micCtx = null;
        $("mic-pill").textContent = "MIC IDLE";
        logLine("MIC> stopped");
        return;
      }}
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {{
        logLine("MIC> Hardware microphone API requires HTTPS/localhost; running C99 live PCM test via core47_eval_live_pcm() instead.");
        const pcmPtr = ex.core47_pcm_buf();
        const pcmView = new Int16Array(ex.memory.buffer, pcmPtr, 256);
        pcmView.fill(0);
        ex.core47_eval_live_pcm(256);
        logLine("DEAD_PCM> " + readOut());
        for (let i = 0; i < 256; i++) pcmView[i] = ((i & 1) ? 1 : -1) * (4096 + i * 24);
        ex.core47_eval_live_pcm(256);
        logLine("LIVE_PCM> " + readOut());
        syncUI();
        return;
      }}
      try {{
        micStream = await navigator.mediaDevices.getUserMedia({{ audio: true, video: false }});
        const AC = window.AudioContext || window.webkitAudioContext;
        micCtx = new AC();
        const src = micCtx.createMediaStreamSource(micStream);
        const analyser = micCtx.createAnalyser();
        analyser.fftSize = 512;
        src.connect(analyser);
        const f32 = new Float32Array(256);
        $("mic-pill").textContent = "MIC LIVE";
        logLine("MIC> streaming real iPhone PCM into C99 dri_comms_eval_audio_vpin()...");
        micTimer = setInterval(() => {{
          analyser.getFloatTimeDomainData(f32);
          const pcmPtr = ex.core47_pcm_buf();
          const pcmView = new Int16Array(ex.memory.buffer, pcmPtr, 256);
          for (let i = 0; i < 256; i++) {{
            const v = Math.max(-1, Math.min(1, f32[i]));
            pcmView[i] = Math.round(v * 32767);
          }}
          const rc = ex.core47_eval_live_pcm(256);
          $("mic-pill").textContent = rc === 0 ? "VOICE PASS" : "DEAD-MIC VETO";
          syncUI();
        }}, 250);
      }} catch (err) {{
        logLine("MIC ERR> " + String(err));
      }}
    }}

    async function boot() {{
      try {{
        const bytes = b64ToBytes(WASM_B64);
        const gotCrc = crc32c(bytes);
        if (bytes.length !== EXPECTED_LEN || gotCrc !== EXPECTED_CRC32C) {{
          throw new Error("WASM integrity mismatch");
        }}
        let shaStatus = "CRC-32C VERIFIED";
        if (window.crypto && window.crypto.subtle) {{
          const dig = await window.crypto.subtle.digest("SHA-384", bytes);
          const hex = toHex(dig);
          if (hex !== EXPECTED_SHA384) throw new Error("SHA-384 mismatch");
          shaStatus = "SHA-384 SEALED";
          $("seal-text").textContent = "VERIFIED SHA-384: " + hex + " | CRC-32C: 0x" + gotCrc.toString(16).toUpperCase().padStart(8, "0");
        }}
        const mod = await WebAssembly.compile(bytes);
        if (WebAssembly.Module.imports(mod).length !== 0) {{
          throw new Error("Unexpected non-zero WASM imports");
        }}
        const inst = await WebAssembly.instantiate(mod, {{}});
        ex = inst.exports;
        mem = new Uint8Array(ex.memory.buffer);
        const passed = ex.core47_init();
        term.textContent = readOut();
        syncUI();
        $("attest-badge").textContent = passed === 12 ? shaStatus : "BIST FAIL";
        $("ctx-pill").textContent = window.isSecureContext ? "SECURE + OFFLINE" : "LAN / FILE READY";
      }} catch (err) {{
        $("attest-badge").textContent = "BOOT ERROR";
        term.textContent = "BOOT FAILED: " + String(err);
      }}
    }}

    $("btn-bench").addEventListener("click", runBench);
    $("btn-mic").addEventListener("click", () => {{ toggleMicVpin(); }});
    $("btn-preempt").addEventListener("click", () => execCmd("PREEMPT"));
    document.querySelectorAll("button[data-cmd]").forEach((btn) => {{
      btn.addEventListener("click", () => execCmd(btn.getAttribute("data-cmd")));
    }});
    $("cmd-form").addEventListener("submit", (ev) => {{
      ev.preventDefault();
      const val = $("cmd-input").value.trim();
      if (val) {{
        execCmd(val);
        $("cmd-input").value = "";
      }}
    }});

    boot();
  }})();
  </script>
</body>
</html>
"""


def _render_landing_index_html(manifest: dict[str, Any]) -> str:
    """Render local transfer landing page for Commodore64 Safari/Files."""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="theme-color" content="#0B0B0D">
  <title>Nuclide Research ||| GEM Core-47 Transfer for Commodore64</title>
  <style>
    body {{ margin:0; padding:20px; background:#0B0B0D; color:#F8F9FA; font-family:-apple-system,system-ui,sans-serif; }}
    .wrap {{ max-width:500px; margin:0 auto; }}
    h1 {{ font-size:20px; margin:0 0 8px; color:#F472B6; }}
    p {{ color:#A1A7B5; font-size:14px; line-height:1.5; }}
    .btn {{ display:block; text-align:center; text-decoration:none; padding:14px 16px; border-radius:12px;
            font-weight:700; font-size:15px; margin:12px 0; }}
    .pink {{ background:#EC4899; color:#FFFFFF; }}
    .blue {{ background:#1D4ED8; color:#FFFFFF; }}
    .dark {{ background:#161822; color:#F8F9FA; border:1px solid #2A2D39; }}
    code {{ font-family:ui-monospace,Menlo,monospace; font-size:12px; color:#F9A8D4; }}
  </style>
</head>
<body>
  <div class="wrap">
    <h1>Nuclide Research ||| GEM Core-47</h1>
    <p>Target: <strong>Commodore64</strong> (iPhone 15, Apple A16 Bionic). Zero Linux, Zero Heap, C47 &lt; C64.</p>
    <a class="btn pink" href="/GEM47-Core47-Commodore64.html">1. Launch Live GEM Core-47 Silicon Cockpit</a>
    <a class="btn blue" href="/GEM47-Core47-Commodore64.html" download="GEM47-Core47-Commodore64.html">2. Save Offline HTML Cockpit to iPhone Files ({manifest['cockpit_html_bytes']:,} B)</a>
    <a class="btn dark" href="/GEM-Core47.utm.zip" download="GEM-Core47.utm.zip">3. Download Bare-Metal x86 VM for UTM SE ({manifest['utm_zip_bytes']:,} B)</a>
    <a class="btn dark" href="/SHA384SUMS.commodore64">4. Inspect SHA384SUMS.commodore64 Manifest</a>
    <p>Tip: Open Step 1 in Safari, tap <strong>Share -&gt; Add to Home Screen</strong> to pin GEM Core-47, or save Step 2 into <strong>Files</strong> for permanent Airplane-Mode offline use.</p>
    <p><code>WASM: {manifest['wasm_bytes']:,} B ({manifest['wasm_c64_spare_bytes']:,} B spare &lt; 64 KB) | x86: {manifest['x86_bytes']:,} B | ARM64: {manifest['arm64_bytes']:,} B</code></p>
  </div>
</body>
</html>
"""


def _write_ashell_c99_kit(kit_dir: pathlib.Path) -> list[str]:
    """Stage portable clean-room C99 sources + CLI runner for App Store a-Shell."""
    kit_dir.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    for pat in ("dri_*.c", "dri_*.h"):
        for src in sorted(C99_DIR.glob(pat)):
            shutil.copy2(src, kit_dir / src.name)
            copied.append(src.name)
    shutil.copy2(X86_DIR / "mpm_bridge.c", kit_dir / "mpm_bridge.c")
    copied.append("mpm_bridge.c")
    shutil.copy2(ARM64_DIR / "pixel7_shell_main.c", kit_dir / "core47_cli.c")
    copied.append("core47_cli.c")

    run_sh = kit_dir / "run_ashell.sh"
    run_sh.write_text(
        "#!/bin/sh\n"
        "set -e\n"
        "clang -O2 -std=c99 -I. -Ddri_fftv_init=dri_kernel_fftv_init "
        "-Ddri_fftv_observe=dri_kernel_fftv_observe -c dri_kernel.c -o dri_kernel.o\n"
        "clang -O2 -std=c99 -I. core47_cli.c mpm_bridge.c dri_kernel.o "
        "dri_cern_primitives.c dri_flexos_async.c dri_flexos_net_v86.c "
        "dri_ccpm20_xios.c dri_ccpm31_xios.c dri_cdos386.c dri_cdos_vmm.c "
        "dri_access_btree.c dri_cb80_bcd.c dri_sid_debug.c dri_comms_v2.c "
        "-o core47_ashell\n"
        "./core47_ashell\n",
        encoding="utf-8",
    )
    copied.append("run_ashell.sh")
    return copied


def build_commodore64_bundle(out_dir: pathlib.Path) -> dict[str, Any]:
    """Compile all Core-47 silicon artifacts and seal the Commodore64 deployment bundle."""
    out_dir = out_dir.resolve()
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    wasm_build = out_dir / "_build_wasm"
    x86_build = out_dir / "_build_x86"
    arm_build = out_dir / "_build_arm64"

    # 1. Build freestanding <64 KB wasm32 Core-47 kernel
    subprocess.run(
        ["make", "-s", "-C", str(WASM_DIR), f"BUILD_DIR={wasm_build}", "all"],
        check=True,
    )
    wasm_src = wasm_build / "core47_c64.wasm"
    wasm_bytes = wasm_src.read_bytes()
    if len(wasm_bytes) > C64_RAM_BYTES:
        raise RuntimeError(f"core47_c64.wasm {len(wasm_bytes)} B exceeds 64 KB C64 RAM ceiling")

    # 2. Build freestanding <64 KB x86 Core-47 bare-metal kernel & 1.44 MiB BIOS image
    subprocess.run(
        [
            "make",
            "-s",
            "-C",
            str(X86_DIR),
            f"BUILD_DIR={x86_build}",
            "EXTRA_CFLAGS=-DGEM_CORE47_PUBLIC=1",
            "all",
        ],
        check=True,
    )
    x86_flat = x86_build / "gem_flexos_flat.bin"
    x86_elf = x86_build / "gem_flexos.elf"
    x86_bios = x86_build / "gem_flexos_bios.img"
    x86_bytes = x86_flat.stat().st_size
    if x86_bytes > C64_RAM_BYTES:
        raise RuntimeError(f"core47_x86.bin {x86_bytes} B exceeds 64 KB C64 RAM ceiling")

    # 3. Build freestanding <64 KB ARM64 Core-47 EL1 kernel (when aarch64 gcc present)
    arm64_bytes = 0
    has_arm64 = shutil.which("aarch64-linux-gnu-gcc") is not None
    if has_arm64:
        subprocess.run(
            ["make", "-s", "-C", str(ARM64_DIR), f"BUILD_DIR={arm_build}", "baremetal"],
            check=True,
        )
        arm64_bytes = (arm_build / "gem_flexos_arm64.bin").stat().st_size
        if arm64_bytes > C64_RAM_BYTES:
            raise RuntimeError(f"core47_arm64.bin {arm64_bytes} B exceeds 64 KB C64 RAM ceiling")

    # Stage clean final artifacts into out_dir
    bins_dir = out_dir / "binaries"
    bins_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(wasm_src, out_dir / "core47_c64.wasm")
    shutil.copy2(x86_flat, bins_dir / "core47_x86.bin")
    shutil.copy2(x86_elf, bins_dir / "core47_x86.elf")
    shutil.copy2(x86_bios, bins_dir / "core47_x86_bios.img")
    if has_arm64:
        shutil.copy2(arm_build / "gem_flexos_arm64.bin", bins_dir / "core47_arm64.bin")
        shutil.copy2(arm_build / "gem_flexos_arm64.elf", bins_dir / "core47_arm64.elf")

    # 4. Build ready-to-boot UTM SE bare-metal VM bundle (GEM-Core47.utm + .zip)
    utm_dir = out_dir / "GEM-Core47.utm"
    (utm_dir / "Data").mkdir(parents=True, exist_ok=True)
    shutil.copy2(x86_bios, utm_dir / "Data" / "core47_x86_bios.img")
    (utm_dir / "config.plist").write_bytes(_build_utm_config_plist("core47_x86_bios.img"))

    utm_zip = out_dir / "GEM-Core47.utm.zip"
    with zipfile.ZipFile(utm_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for fp in sorted(utm_dir.rglob("*")):
            if fp.is_file():
                zf.write(fp, fp.relative_to(out_dir).as_posix())

    # 5. Stage a-Shell portable C99 kit
    kit_files = _write_ashell_c99_kit(out_dir / "core47_c99_kit")

    # 6. Render iPhone 15 OLED Cockpit HTML + Apple icon
    icon_png = _make_icon_png(180)
    (out_dir / "apple-touch-icon.png").write_bytes(icon_png)
    icon_b64 = base64.b64encode(icon_png).decode("ascii")
    wasm_sha384 = _sha384_bytes(wasm_bytes)
    wasm_crc32c = _crc32c_bytes(wasm_bytes)

    cockpit_html = _render_iphone_cockpit_html(
        wasm_bytes=wasm_bytes,
        wasm_sha384=wasm_sha384,
        wasm_crc32c=wasm_crc32c,
        x86_bytes=x86_bytes,
        arm64_bytes=arm64_bytes,
        icon_b64=icon_b64,
    )
    cockpit_path = out_dir / "GEM47-Core47-Commodore64.html"
    cockpit_path.write_text(cockpit_html, encoding="utf-8")

    # Clean intermediate build directories before sealing SHA384SUMS
    shutil.rmtree(wasm_build, ignore_errors=True)
    shutil.rmtree(x86_build, ignore_errors=True)
    shutil.rmtree(arm_build, ignore_errors=True)

    manifest: dict[str, Any] = {
        "contract": "gem-core47-commodore64-bundle/v1.0",
        "brand": "Nuclide Research |||",
        "target_device": "Commodore64 (Apple iPhone 15, iPhone15,4, t8120 A16 Bionic)",
        "built_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "wasm_bytes": len(wasm_bytes),
        "wasm_c64_spare_bytes": C64_RAM_BYTES - len(wasm_bytes),
        "wasm_sha384": wasm_sha384,
        "wasm_crc32c": f"0x{wasm_crc32c:08X}",
        "x86_bytes": x86_bytes,
        "x86_c64_spare_bytes": C64_RAM_BYTES - x86_bytes,
        "arm64_bytes": arm64_bytes,
        "arm64_c64_spare_bytes": (C64_RAM_BYTES - arm64_bytes) if has_arm64 else None,
        "cockpit_html_bytes": cockpit_path.stat().st_size,
        "utm_zip_bytes": utm_zip.stat().st_size,
        "ashell_kit_files": len(kit_files),
        "constitutional": CONSTITUTIONAL,
    }

    (out_dir / "index.html").write_text(_render_landing_index_html(manifest), encoding="utf-8")
    (out_dir / "README-COMMODORE64.txt").write_text(
        "Nuclide Research ||| - GEM Core-47 (C47) Bundle for Commodore64 (iPhone 15 A16)\n"
        "===============================================================================\n"
        f"WASM Core-47 : {len(wasm_bytes)} bytes ({C64_RAM_BYTES - len(wasm_bytes)} B spare < 64 KB C64 RAM)\n"
        f"x86 Core-47  : {x86_bytes} bytes ({C64_RAM_BYTES - x86_bytes} B spare < 64 KB C64 RAM)\n"
        f"ARM64 Core-47: {arm64_bytes} bytes\n"
        "Zero Linux | Zero Libc | Zero Heap | 12/12 Digital Research C99 Subsystems\n\n"
        "Contents:\n"
        "  - GEM47-Core47-Commodore64.html : Self-contained offline iPhone 15 OLED cockpit\n"
        "  - core47_c64.wasm               : Raw freestanding 0-import wasm32 silicon kernel\n"
        "  - GEM-Core47.utm / .utm.zip     : Bare-metal x86 VM for official App Store UTM SE\n"
        "  - core47_c99_kit/               : Clean-room C99 sources + build script for a-Shell\n"
        "  - binaries/                     : x86 + ARM64 freestanding bare-metal binaries\n"
        "  - SHA384SUMS.commodore64        : Complete SHA-384 integrity manifest\n\n"
        "Constitutional Scope: advisory_only=True, clinical_action_authorized=False,\n"
        "cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,\n"
        "zoe_clone_claimed=False, l5_agi_qualified=False.\n",
        encoding="utf-8",
    )

    manifest_path = out_dir / "bundle_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # Seal every file in SHA384SUMS.commodore64
    sum_lines: list[str] = []
    for p in sorted(out_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(out_dir).as_posix()
        if rel == "SHA384SUMS.commodore64":
            continue
        sum_lines.append(f"{_sha384_file(p)}  {rel}")
    (out_dir / "SHA384SUMS.commodore64").write_text("\n".join(sum_lines) + "\n", encoding="utf-8")

    manifest["sealed_files"] = len(sum_lines)
    manifest["sums_sha384"] = _sha384_file(out_dir / "SHA384SUMS.commodore64")
    return manifest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build SHA-384-sealed GEM Core-47 bundle for Commodore64 (iPhone 15).")
    ap.add_argument("--out", default="/tmp/gem_core47_commodore64", help="Output bundle directory")
    ap.add_argument("--json", action="store_true", help="Emit JSON summary")
    args = ap.parse_args(argv)

    res = build_commodore64_bundle(pathlib.Path(args.out))
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Built Commodore64 GEM Core-47 bundle -> {args.out}")
        print(f"  core47_c64.wasm : {res['wasm_bytes']:,} B ({res['wasm_c64_spare_bytes']:,} B spare < 64 KB)")
        print(f"  core47_x86.bin  : {res['x86_bytes']:,} B ({res['x86_c64_spare_bytes']:,} B spare < 64 KB)")
        print(f"  core47_arm64.bin: {res['arm64_bytes']:,} B")
        print(f"  Sealed files    : {res['sealed_files']} (SHA384SUMS.commodore64)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
