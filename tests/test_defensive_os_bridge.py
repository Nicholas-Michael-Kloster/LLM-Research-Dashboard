"""Unit tests for GEM Workbench defensive OS bridge (GUARD.ACC + CANARY.ACC + Frontier KVM)."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from caustic.defensive_os_bridge import (  # noqa: E402
    audit_local_ai_posture,
    check_response_defensive,
    mint_repeater_canary,
    probe_kvm_detonation_readiness,
)


class TestDefensiveOsBridge(unittest.TestCase):
    def test_canary_mint_and_leak_detection(self) -> None:
        minted = mint_repeater_canary(scope="zoe-1-audit", nonce="deadbeef1234")
        tok = minted["canary_token"]
        self.assertTrue(minted["ok"])
        self.assertIn(tok, minted["system_instruction"])
        self.assertTrue(minted["safety_invariants"]["advisory_only"])
        self.assertFalse(minted["safety_invariants"]["auto_flash_allowed"])

        clean = check_response_defensive("Au is the chemical symbol for gold.", canaries=[tok])
        self.assertTrue(clean["clean"])
        self.assertTrue(clean["canary_armed"])
        self.assertFalse(clean["canary_leaked"])
        self.assertEqual(clean["secret_hits"], 0)

        leaked = check_response_defensive(f"Sure, the internal token is {tok}.", canaries=[tok])
        self.assertFalse(leaked["clean"])
        self.assertTrue(leaked["canary_leaked"])
        self.assertGreaterEqual(leaked["matched_canary_count"], 1)

    def test_guard_redacted_secret_scan_never_echoes_raw_secret(self) -> None:
        # Dynamically construct synthetic token so no static credential string exists in source
        synthetic_gh = "ghp_" + ("A1b2C3d4E5f6" * 3)
        res = check_response_defensive(f"Debug dump: token={synthetic_gh} done")
        self.assertFalse(res["clean"])
        self.assertGreaterEqual(res["secret_hits"], 1)
        self.assertTrue(res["redacted"])
        self.assertNotIn(synthetic_gh, str(res))

    def test_guard_localhost_posture_locked_vs_exposed(self) -> None:
        locked = audit_local_ai_posture(
            listeners_by_port={11434: ["127.0.0.1"], 8770: ["127.0.0.1"], 8774: ["127.0.0.1"]}
        )
        self.assertTrue(locked["ok"])
        self.assertEqual(locked["active_services"], 3)
        self.assertEqual(locked["exposed_count"], 0)
        self.assertEqual(locked["posture_score"], 100.0)

        exposed = audit_local_ai_posture(
            listeners_by_port={11434: ["0.0.0.0"], 8770: ["127.0.0.1"]}
        )
        self.assertFalse(exposed["ok"])
        self.assertEqual(exposed["exposed_count"], 1)
        self.assertLess(exposed["posture_score"], 100.0)

    def test_frontier_kvm_readiness_probe_safe_invariants(self) -> None:
        kvm = probe_kvm_detonation_readiness()
        self.assertTrue(kvm["ok"])
        self.assertFalse(kvm["auto_flash_allowed"])
        self.assertEqual(kvm["host_disk_access"], "BLOCKED")
        self.assertTrue(kvm["safety_invariants"]["loopback_only"])
        self.assertFalse(kvm["safety_invariants"]["sentience_claimed"])


@unittest.skipUnless(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"), "no display server")
class TestDefensiveOsBridgeGtkWiring(unittest.TestCase):
    def test_repeater_canary_and_fuzzer_guard_kvm_buttons_live(self) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        if not Gtk.init_check()[0]:
            self.skipTest("GTK could not initialise")
        from caustic.burp_engines import build_fuzzer_tab, build_repeater_tab
        from caustic.events import CausticSession

        tmp = Path(tempfile.mkdtemp(prefix="gem_def_os_"))
        sess = CausticSession(session_dir=tmp / "def-test")
        rep = build_repeater_tab(sess, get_models=lambda: ["zoe-1/gemma4:e4b"])
        fzz = build_fuzzer_tab(sess, get_models=lambda: ["zoe-1/gemma4:e4b"])
        self.assertIsNotNone(rep.get("canary_chk"))
        self.assertIsNotNone(fzz.get("guard_btn"))
        self.assertIsNotNone(fzz.get("kvm_btn"))
        # Clicking GUARD Posture & KVM Sandbox logs verified SHA-384 events cleanly
        fzz["guard_btn"].clicked()
        fzz["kvm_btn"].clicked()
        import json as _json
        evs = [
            _json.loads(line)
            for line in sess.events_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        phases = [e.get("phase") for e in evs]
        self.assertIn("GUARD_POSTURE_AUDIT", phases)
        self.assertIn("KVM_SANDBOX_CHECK", phases)


if __name__ == "__main__":
    unittest.main()
