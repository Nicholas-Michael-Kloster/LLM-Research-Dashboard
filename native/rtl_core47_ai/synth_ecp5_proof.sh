#!/usr/bin/env bash
# Layer 3C: Real Lattice ECP5-25K FPGA Synthesis + Place-and-Route + Bitstream Proof
# Synthesizes core47_lcb_gate, core47_lcb_consensus, and core47_lcb_quorum9 via
# Yosys -> nextpnr-ecp5 -> ecppack and writes a deterministic JSON silicon receipt.
set -euo pipefail

RTL_DIR="$(cd "$(dirname "$0")" && pwd)"
OUT_DIR="${1:-/tmp/core47_lcb_ecp5_proof}"
mkdir -p "$OUT_DIR"

synth_target() {
    local top="$1"
    local dev="$2"
    local pkg="$3"
    shift 3
    local files=("$@")
    echo "=== SYNTHESIZING $top (ECP5-${dev} ${pkg}) ==="
    yosys -q -l "$OUT_DIR/${top}_yosys.log" -p \
        "read_verilog -sv ${files[*]}; synth_ecp5 -top ${top} -json $OUT_DIR/${top}.json; stat"
    nextpnr-ecp5 "--${dev}" --package "${pkg}" --speed 6 \
        --json "$OUT_DIR/${top}.json" \
        --textcfg "$OUT_DIR/${top}.config" \
        --lpf-allow-unconstrained \
        --freq 50 \
        --seed 47 \
        2>&1 | tee "$OUT_DIR/${top}_pnr.log" >/dev/null
    ecppack --compress "$OUT_DIR/${top}.config" "$OUT_DIR/${top}.bit"
}

synth_target core47_lcb_gate      25k CABGA381 "$RTL_DIR/core47_lcb_gate.sv"
synth_target core47_lcb_consensus 25k CABGA381 "$RTL_DIR/core47_lcb_gate.sv" "$RTL_DIR/core47_lcb_consensus.sv"
synth_target core47_lcb_quorum9   85k CABGA756 "$RTL_DIR/core47_lcb_gate.sv" "$RTL_DIR/core47_lcb_quorum9.sv"

python3 - "$OUT_DIR" <<'PY'
import hashlib, json, re, sys
from pathlib import Path

out_dir = Path(sys.argv[1])
targets = ["core47_lcb_gate", "core47_lcb_consensus", "core47_lcb_quorum9"]
report = {
    "ok": True,
    "contract": "core47-lcb-ecp5-fpga-proof/v1.0",
    "device": "Lattice ECP5 LFE5U-25F-6BG381C",
    "targets": {},
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

for t in targets:
    pnr = (out_dir / f"{t}_pnr.log").read_text(errors="replace")
    bit = out_dir / f"{t}.bit"
    m_lut = re.search(r"TRELLIS_COMB:\s+(\d+)\s*/\s*(\d+)", pnr)
    m_ff  = re.search(r"TRELLIS_FF:\s+(\d+)\s*/\s*(\d+)", pnr)
    m_slc = re.search(r"TRELLIS_SLICE:\s+(\d+)\s*/\s*(\d+)", pnr)
    m_clk = re.search(r"Max frequency for clock '[^']*':\s+([\d.]+)\s+MHz\s+\((PASS|FAIL)", pnr)
    bit_bytes = bit.read_bytes() if bit.is_file() else b""
    report["targets"][t] = {
        "lut4_comb": int(m_lut.group(1)) if m_lut else None,
        "lut4_total": int(m_lut.group(2)) if m_lut else None,
        "dff_used": int(m_ff.group(1)) if m_ff else None,
        "slice_used": int(m_slc.group(1)) if m_slc else None,
        "fmax_mhz": float(m_clk.group(1)) if m_clk else None,
        "timing_50mhz": m_clk.group(2) if m_clk else "UNKNOWN",
        "bitstream_bytes": len(bit_bytes),
        "bitstream_sha384": hashlib.sha384(bit_bytes).hexdigest()[:32] if bit_bytes else "",
    }
    if not bit_bytes or (m_clk and m_clk.group(2) != "PASS"):
        report["ok"] = False

report["receipt_sha384"] = hashlib.sha384(
    json.dumps(report, sort_keys=True, separators=(",", ":")).encode("utf-8")
).hexdigest()
(out_dir / "ecp5_proof_receipt.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
raise SystemExit(0 if report["ok"] else 1)
PY
