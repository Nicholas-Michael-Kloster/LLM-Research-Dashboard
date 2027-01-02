#!/usr/bin/env python3
"""Offline SHA-384 and internal-consistency verifier for OMR Entry 057."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


def main() -> int:
    sums_path = HERE / "SHA384SUMS.txt"
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        expected, fname = line.split(None, 1)
        fpath = HERE / fname.strip()
        actual = hashlib.sha384(fpath.read_bytes()).hexdigest()
        if actual != expected:
            print(f"FAIL SHA-384 mismatch for {fname}: got {actual}, expected {expected}", file=sys.stderr)
            return 1
        print(f"OK {fname}")

    rep = json.loads((HERE / "report.json").read_text(encoding="utf-8"))
    assert rep["contract"] == "omr-entry057-live-kband-creativity-sampler/v1.0"
    assert rep["sympy_proofs"]["all_proved"] is True
    assert rep["creative_aggregate"]["k_band_static"]["max_tail_leak"] == 0.0
    assert rep["creative_aggregate"]["k_band_annealed"]["max_tail_leak"] == 0.0
    assert rep["creative_aggregate"]["k_band_static"]["mean_k_band"] > rep["creative_aggregate"]["top_p"]["mean_k_band"]
    assert rep["creative_aggregate"]["k_band_annealed"]["mean_k_band"] > rep["creative_aggregate"]["top_p"]["mean_k_band"]
    c = rep["constitutional"]
    assert c["advisory_only"] is True and c["clinical_action_authorized"] is False and c["sentience_claimed"] is False
    for fn in ("README.md", "report.json", "verify_entry057.py"):
        assert "\u2014" not in (HERE / fn).read_text(encoding="utf-8"), f"em dash in {fn}"
    print(f"PASS Entry 057 verified (metrics_sha384={rep['metrics_sha384'][:16]}...)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
