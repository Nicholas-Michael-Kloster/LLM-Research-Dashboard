"""Tests for Digital Research CB-80 EBNF/GBNF, zero-heap C99 BCD/bit-15 lockstep, Halbwachs transfer, and Core-0 KVM proof."""
from __future__ import annotations

import os
import shutil
import unittest

from caustic.bnf_grammar import (
    compile_cb80_ebnf,
    compile_cb80_gbnf,
    verify_cb80_source_bnf,
)
from caustic.cb80_transfer import (
    Bit15BorrowObserver,
    CB80C99Mirror,
    GSXLockBridge,
    OverlayStateObserver,
    run_cb80_full_audit,
    run_cb86_kvm_proof,
    verify_bcd_c99_lockstep,
)


class TestCB80TransferAndLockstep(unittest.TestCase):
    def test_cb80_ebnf_gbnf_and_closure_verifier(self) -> None:
        ebnf = compile_cb80_ebnf()
        gbnf = compile_cb80_gbnf()
        self.assertIn("gsx_stmt", ebnf)
        self.assertIn("root ::=", gbnf)

        good = verify_cb80_source_bnf("FOR I% = 1 TO 5\nNEXT I%\nGRAPHIC OPEN 1\nGRAPHIC CLOSE\nEND\n")
        self.assertTrue(good["bnf_valid"])

        bad = verify_cb80_source_bnf("FOR I% = 1 TO 5\nGRAPHIC OPEN 1\nOPEN \"../etc/passwd\" AS 1\nEND\n")
        self.assertFalse(bad["bnf_valid"])
        self.assertGreaterEqual(bad["violation_count"], 3)

    def test_c99_bcd_and_bit15_zero_divergence_lockstep(self) -> None:
        mirror = CB80C99Mirror()
        self.assertTrue(mirror.active, "gcc C99 mirror should compile cleanly on this host")
        rep = verify_bcd_c99_lockstep(mirror)
        self.assertEqual(rep["divergences"], 0)
        self.assertEqual(rep["vectors_checked"], 4)

        obs = Bit15BorrowObserver(mirror=mirror)
        h_own = obs.alloc(10, owned=True)
        h_bor = obs.alloc(10, owned=False)
        self.assertTrue(obs.mutate(h_own, 14))
        self.assertFalse(obs.mutate(h_bor, 4))
        self.assertFalse(obs.release(h_bor))
        self.assertTrue(obs.release(h_own))
        self.assertFalse(obs.release(h_own))
        r = obs.report()
        self.assertEqual(r["violation_count"], 3)
        self.assertEqual(r["c99_divergences"], 0)

    def test_overlay_differential_and_gsx_bdos_bridge(self) -> None:
        o80 = OverlayStateObserver(mode="cb80", root_name="MAIN")
        o80.seal_common({"X": 1})
        o80.chain("OV1.OVL")
        self.assertTrue(o80.chain("MAIN.COM")["common_preserved"])
        self.assertTrue(o80.report()["safe"])

        o86 = OverlayStateObserver(mode="cb86", root_name="MAIN")
        o86.seal_common({"X": 1})
        o86.chain("OV1.OVR")
        self.assertFalse(o86.chain("MAIN.EXE")["common_preserved"])
        self.assertFalse(o86.report()["safe"])

        br = GSXLockBridge()
        lk = br.lock_record("LEDGER.DAT", 1, pid=1)
        self.assertTrue(lk["bnf_valid"] and lk["locked"])
        un = br.unlock_record("LEDGER.DAT", 1, pid=1)
        self.assertTrue(un["bnf_valid"] and un["unlocked"])
        self.assertTrue(br.verify_gsx_ndc_bounds((0.0, 1.0, 0.0, 1.0), (0.1, 0.9, 0.1, 0.9))["ndc_valid"])

    def test_full_audit_and_live_core0_kvm_8086_proof(self) -> None:
        with_kvm = bool(shutil.which("qemu-system-i386") and os.access("/dev/kvm", os.R_OK | os.W_OK))
        audit = run_cb80_full_audit(with_c99=True, with_kvm=with_kvm)
        self.assertTrue(audit["ok"], f"CB-80 audit failed: {audit}")
        if with_kvm:
            kvm = audit["kvm_8086_proof"]
            self.assertTrue(kvm["executed"])
            self.assertTrue(kvm["serial_matched"], f"Serial mismatch: {kvm}")
            self.assertTrue(kvm["host_boot_unchanged"])
            self.assertIn("CB86-KVM:OK AX=0037 BCD=4200000000503412", kvm["serial_output"])


if __name__ == "__main__":
    unittest.main()
