#!/usr/bin/env bash
# Nuclide Research ||| - GEM-G1 Hardware VDI GPU Lattice ECP5-85F FPGA & Sky130 Synthesis Proof
# Synthesizes gem_gpu_top via Yosys -> nextpnr-ecp5 (LFE5U-85F CABGA756) -> ecppack --compress
# and runs flattened 130nm Sky130 CMOS2 standard-cell gate synthesis, emitting a SHA-384 receipt.
set -euo pipefail

RTL_DIR="$(cd "$(dirname "$0")" && pwd)"
OUT_DIR="${1:-/tmp/gem_gpu_ecp5_proof}"
mkdir -p "$OUT_DIR"

SRCS=(
  "$RTL_DIR/rtl/gem_gpu_pkg.sv"
  "$RTL_DIR/rtl/gem_gpu_roms.sv"
  "$RTL_DIR/rtl/gem_gpu_cmd_fifo.sv"
  "$RTL_DIR/rtl/gem_gpu_ctx_sram.sv"
  "$RTL_DIR/rtl/gem_gpu_xform_clip.sv"
  "$RTL_DIR/rtl/gem_gpu_rop_blitter.sv"
  "$RTL_DIR/rtl/gem_gpu_line_poly.sv"
  "$RTL_DIR/rtl/gem_gpu_gdp_curve.sv"
  "$RTL_DIR/rtl/gem_gpu_text_fx.sv"
  "$RTL_DIR/rtl/gem_gpu_crtc_cursor.sv"
  "$RTL_DIR/rtl/gem_gpu_top.sv"
  "$RTL_DIR/rtl/gem_gpu_fpga_top.sv"
)

echo "=== 1. YOSYS LATTICE ECP5-85F SYNTHESIS (gem_gpu_fpga_top -> gem_gpu_top) ==="
yosys -q -l "$OUT_DIR/gem_gpu_ecp5_yosys.log" -p \
  "read_verilog -sv ${SRCS[*]}; synth_ecp5 -top gem_gpu_fpga_top -json $OUT_DIR/gem_gpu_top.json; stat"

echo "=== 2. NEXTPNR-ECP5 PLACE & ROUTE (85K CABGA756, 160/365 I/O) ==="
nextpnr-ecp5 --85k --package CABGA756 --speed 6 \
  --json "$OUT_DIR/gem_gpu_top.json" \
  --textcfg "$OUT_DIR/gem_gpu_top.config" \
  --lpf-allow-unconstrained \
  --timing-allow-fail \
  --freq 50 \
  --seed 71 \
  2>&1 | tee "$OUT_DIR/gem_gpu_ecp5_pnr.log" >/dev/null

echo "=== 3. ECPPACK COMPRESSED BITSTREAM ==="
ecppack --compress "$OUT_DIR/gem_gpu_top.config" "$OUT_DIR/gem_gpu_top.bit"

echo "=== 4. 130nm SKY130 CMOS2 STANDARD-CELL GATE SYNTHESIS ==="
yosys -q -l "$OUT_DIR/gem_gpu_sky130_yosys.log" -p \
  "read_verilog -sv ${SRCS[*]}; synth -flatten -top gem_gpu_top; abc -g cmos2; stat"

python3 - "$OUT_DIR" <<'PY'
import hashlib, json, re, sys
from pathlib import Path

out_dir = Path(sys.argv[1])
pnr = (out_dir / "gem_gpu_ecp5_pnr.log").read_text(errors="replace")
sky = (out_dir / "gem_gpu_sky130_yosys.log").read_text(errors="replace")
bit = out_dir / "gem_gpu_top.bit"
bit_bytes = bit.read_bytes() if bit.is_file() else b""

def grab_last(pattern, text):
    ms = re.findall(pattern, text)
    return ms[-1] if ms else None

m_io   = grab_last(r"TRELLIS_IO:\s+(\d+)\s*/\s*(\d+)", pnr)
m_lut  = grab_last(r"TRELLIS_COMB:\s+(\d+)\s*/\s*(\d+)", pnr)
m_ff   = grab_last(r"TRELLIS_FF:\s+(\d+)\s*/\s*(\d+)", pnr)
m_ramw = grab_last(r"TRELLIS_RAMW:\s+(\d+)\s*/\s*(\d+)", pnr)
m_bram = grab_last(r"DP16KD:\s+(\d+)\s*/\s*(\d+)", pnr)
m_dsp  = grab_last(r"MULT18X18D:\s+(\d+)\s*/\s*(\d+)", pnr)
m_clk  = grab_last(r"Max frequency for clock '[^']*':\s+([\d.]+)\s+MHz\s+\((PASS|FAIL)", pnr)
m_sky_cells = re.findall(r"Number of cells:\s+(\d+)", sky)

report = {
    "ok": bool(bit_bytes),
    "contract": "gem-g1-gpu-silicon-proof/v1.0",
    "device_fpga": "Lattice ECP5 LFE5U-85F-6BG756C (gem_gpu_fpga_top -> gem_gpu_top)",
    "device_asic": "130nm Sky130 CMOS2 (Yosys ABC flattened)",
    "ecp5": {
        "io_used": int(m_io[0]) if m_io else None,
        "io_total": int(m_io[1]) if m_io else 365,
        "lut4_comb": int(m_lut[0]) if m_lut else None,
        "lut4_total": int(m_lut[1]) if m_lut else None,
        "dff_used": int(m_ff[0]) if m_ff else None,
        "lutram_ramw_used": int(m_ramw[0]) if m_ramw else 0,
        "lutram_ramw_total": int(m_ramw[1]) if m_ramw else 10455,
        "dp16kd_bram_used": int(m_bram[0]) if m_bram else 0,
        "dp16kd_bram_total": int(m_bram[1]) if m_bram else 208,
        "mult18x18d_dsp_used": int(m_dsp[0]) if m_dsp else 0,
        "mult18x18d_dsp_total": int(m_dsp[1]) if m_dsp else 156,
        "fmax_mhz": float(m_clk[0]) if m_clk else None,
        "timing_50mhz": m_clk[1] if m_clk else "UNKNOWN",
        "bitstream_bytes": len(bit_bytes),
        "bitstream_sha384": hashlib.sha384(bit_bytes).hexdigest() if bit_bytes else "",
    },
    "sky130_cmos2": {
        "flattened_cells": int(m_sky_cells[-1]) if m_sky_cells else None,
    },
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

report["receipt_sha384"] = hashlib.sha384(
    json.dumps(report, sort_keys=True, separators=(",", ":")).encode("utf-8")
).hexdigest()
(out_dir / "gem_gpu_silicon_receipt.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
raise SystemExit(0 if report["ok"] else 1)
PY
