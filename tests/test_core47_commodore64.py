"""End-to-end verification suite for GEM Core-47 (C47) Commodore64 (iPhone 15 A16) build.

Verifies:
  1. Freestanding wasm32 Core-47 kernel compiles cleanly from all 12 Digital Research
     C99 kernels with 0 imports, 0 B heap, and strict C47 < C64 size (< 65,536 B).
  2. Live Node.js WebAssembly execution passes 12/12 BIST (mask 0xFFF), Entry 025
     Audio VPIN dead-mic veto vs live voice, Kloster Q15 SHARP/SPLIT/FLAT gates,
     Band 14 FlexNet CRC-32C roundtrip, O(1) PREEMPT, live PCM evaluation, and
     100,000-op deterministic Castagnoli CRC-32C benchmark parity.
  3. Complete Commodore64 bundle builds cleanly with valid UTM SE config.plist,
     bootable 0x55AA core47_x86_bios.img, zero-CDN/zero-em-dash OLED cockpit HTML,
     all 7 constitutional invariants, and tamper-sensitive SHA384SUMS.commodore64.
"""
from __future__ import annotations

import json
import pathlib
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from build_core47_commodore64 import build_commodore64_bundle  # noqa: E402
from push_core47_commodore64 import verify_local_bundle  # noqa: E402


def _has_wasm_toolchain() -> bool:
    return bool(shutil.which("clang-18") and shutil.which("wasm-ld-18") and shutil.which("node"))


@pytest.mark.skipif(not _has_wasm_toolchain(), reason="Requires clang-18, wasm-ld-18, and node")
def test_commodore64_bundle_wasm_parity_utm_and_sha384_tamper() -> None:
    with tempfile.TemporaryDirectory(prefix="gem_c64_test_") as td:
        out_dir = pathlib.Path(td) / "bundle"
        manifest = build_commodore64_bundle(out_dir)

        # 1. C47 < C64 size & constitutional checks
        assert 16384 < manifest["wasm_bytes"] <= 65536
        assert manifest["wasm_c64_spare_bytes"] > 10000
        assert 16384 < manifest["x86_bytes"] <= 65536
        assert manifest["constitutional"]["advisory_only"] is True
        assert manifest["constitutional"]["clinical_action_authorized"] is False
        assert manifest["constitutional"]["cure_claim"] is False
        assert manifest["constitutional"]["wet_lab_validation_required"] is True
        assert manifest["constitutional"]["sentience_claimed"] is False
        assert manifest["constitutional"]["zoe_clone_claimed"] is False
        assert manifest["constitutional"]["l5_agi_qualified"] is False

        # 2. Live Node.js WASM execution & zero-import check
        wasm_path = out_dir / "core47_c64.wasm"
        node_script = """
const fs = require("fs");
const bytes = fs.readFileSync(process.argv[1]);
(async () => {
  const mod = await WebAssembly.compile(bytes);
  const imports = WebAssembly.Module.imports(mod);
  if (imports.length !== 0) throw new Error("Non-zero imports: " + imports.length);
  const inst = await WebAssembly.instantiate(mod, {});
  const ex = inst.exports;
  const mem = new Uint8Array(ex.memory.buffer);
  const dec = new TextDecoder();
  const enc = new TextEncoder();
  const readOut = () => dec.decode(mem.subarray(ex.core47_out_buf(), ex.core47_out_buf() + ex.core47_out_len())).trim();
  const readJson = () => JSON.parse(dec.decode(mem.subarray(ex.core47_json_buf(), ex.core47_json_buf() + ex.core47_json_len())));
  const execCmd = (s) => {
    const b = enc.encode(s);
    mem.set(b, ex.core47_in_buf());
    ex.core47_exec_cmd(b.length);
    return readOut();
  };
  const passed = ex.core47_init();
  const deadOut = execCmd("VPIN DEAD");
  const liveOut = execCmd("VPIN LIVE");
  const sharpOut = execCmd("GATE SHARP");
  const splitOut = execCmd("GATE SPLIT");
  const flatOut = execCmd("GATE FLAT");
  const b14Out = execCmd("BAND14 TEST_C64_A16");
  const preOut = execCmd("PREEMPT");

  // Live PCM buffer path (dead silence -> -71, live speech -> 0)
  const pcmPtr = ex.core47_pcm_buf();
  const pcm = new Int16Array(ex.memory.buffer, pcmPtr, 64);
  pcm.fill(0);
  const rcPcmDead = ex.core47_eval_live_pcm(64);
  for (let i = 0; i < 64; i++) pcm[i] = ((i & 1) ? 1 : -1) * (4000 + i * 64);
  const rcPcmLive = ex.core47_eval_live_pcm(64);

  const benchCrc = ex.core47_bench_100k() >>> 0;
  const st = readJson();
  console.log(JSON.stringify({
    imports: imports.length,
    passed,
    mask: ex.core47_bist_mask(),
    deadOut,
    liveOut,
    sharpOut,
    splitOut,
    flatOut,
    b14Out,
    preOut,
    rcPcmDead,
    rcPcmLive,
    benchCrcHex: "0x" + benchCrc.toString(16).toUpperCase().padStart(8, "0"),
    state: st,
  }));
})();
"""
        proc = subprocess.run(
            ["node", "-e", node_script, str(wasm_path)],
            capture_output=True,
            text=True,
            check=True,
        )
        res = json.loads(proc.stdout.strip())
        assert res["imports"] == 0
        assert res["passed"] == 12
        assert res["mask"] == 0xFFF
        assert "veto=1 rc=-71" in res["deadOut"]
        assert "veto=0 rc=0" in res["liveOut"]
        assert "A_tau=1" in res["sharpOut"] and "verdict=ANSWER" in res["sharpOut"]
        assert "A_tau=2" in res["splitOut"] and "verdict=GATHER_MORE" in res["splitOut"]
        assert "A_tau=0" in res["flatOut"] and "verdict=ABSTAIN" in res["flatOut"]
        assert "TX->FLEXNET->RX OK" in res["b14Out"]
        assert "O(1) PREEMPT -> S0_IDLE" in res["preOut"]
        assert res["rcPcmDead"] == -71
        assert res["rcPcmLive"] == 0
        assert res["benchCrcHex"] == "0x1DD23977"
        assert res["state"]["heap_bytes"] == 0
        assert res["state"]["advisory_only"] is True

        # 3. Validate UTM SE bare-metal VM bundle
        utm_plist = out_dir / "GEM-Core47.utm" / "config.plist"
        utm_img = out_dir / "GEM-Core47.utm" / "Data" / "core47_x86_bios.img"
        assert utm_plist.is_file() and utm_img.is_file()
        cfg = plistlib.loads(utm_plist.read_bytes())
        assert cfg["Backend"] == "QEMU"
        assert cfg["ConfigurationVersion"] == 4
        assert cfg["System"]["Architecture"] == "i386"
        assert cfg["System"]["MemorySize"] == 16
        assert utm_img.read_bytes()[510:512] == b"\x55\xAA"

        # 4. Validate zero-CDN, zero-em-dash OLED Cockpit HTML
        html_txt = (out_dir / "GEM47-Core47-Commodore64.html").read_text(encoding="utf-8")
        assert "\u2014" not in html_txt
        assert not re.search(r'https?://', html_txt)
        assert "Nuclide Research" in html_txt
        assert "advisory_only=1" in html_txt

        # 5. Verify SHA384SUMS.commodore64 passes & detects 1-byte tamper
        entries = verify_local_bundle(out_dir)
        assert len(entries) >= 25
        buf = bytearray(wasm_path.read_bytes())
        buf[10] ^= 0x01
        wasm_path.write_bytes(bytes(buf))
        with pytest.raises(ValueError, match="tamper"):
            verify_local_bundle(out_dir)
