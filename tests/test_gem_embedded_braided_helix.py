"""Tests for the 7-Tier Embedded Braided Trillion Helix (C99 ASan/UBSan + SymPy + VDI/PT/AES)."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from caustic.gem_embedded_braided_helix import (
    GEM_EBH_TIERS,
    GEM_EBH_TOTAL_VDI_OPS,
    HYPER59_EXACT_CONFIGS,
    run_embedded_braided_trillion_helix,
    run_hyper59_embedded_braided_helix,
)


class TestEmbeddedBraidedTrillionHelix(unittest.TestCase):
    def test_c99_asan_ubsan_zero_warnings_and_all_checks(self) -> None:
        gcc = shutil.which("gcc")
        if not gcc:
            self.skipTest("gcc not available")
        with tempfile.TemporaryDirectory(prefix="test_ebh_asan_") as td:
            bin_path = Path(td) / "test_ebh"
            comp = subprocess.run(
                [
                    gcc,
                    "-O2",
                    "-std=c99",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-fsanitize=address,undefined",
                    str(REPO_ROOT / "native" / "c99" / "gem_embedded_braided_helix.c"),
                    str(REPO_ROOT / "native" / "c99" / "test_gem_embedded_braided_helix.c"),
                    "-o",
                    str(bin_path),
                    "-lm",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(comp.returncode, 0, f"C99 ASan/UBSan build failed:\n{comp.stderr}")
            self.assertEqual(comp.stderr.strip(), "")
            run = subprocess.run([str(bin_path)], capture_output=True, text=True, check=False)
            self.assertEqual(run.returncode, 0, f"C99 ASan/UBSan test failed:\n{run.stderr}\n{run.stdout}")
            self.assertIn("configs=100000000000000", run.stdout)
            self.assertIn("bytes=1433600", run.stdout)

    def test_sympy_h7_theorems_proved(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "proofs" / "verify_embedded_braided_helix_theorems.py")],
            capture_output=True,
            text=True,
            check=True,
        )
        rep = json.loads(proc.stdout)
        self.assertTrue(rep["all_proved"])
        self.assertEqual(rep["passed"], 6)

    def test_ctypes_bridge_surpass_vdi_pt_and_fail_closed_fault(self) -> None:
        rep = run_embedded_braided_trillion_helix()
        self.assertTrue(rep["passed"])
        self.assertTrue(rep["motto_b2_verified"])
        self.assertTrue(rep["surpass_achieved"])
        self.assertEqual(rep["final_b2_state"], "surpass")
        self.assertEqual(rep["tiers_executed"], GEM_EBH_TIERS)
        self.assertEqual(rep["virtual_braid_configs"], 100_000_000_000_000)
        self.assertEqual(rep["physical_bytes"], 1_433_600)
        self.assertAlmostEqual(rep["homeostasis_ratio"], 1.0, places=4)
        self.assertLess(rep["dense_oracle_max_abs_err"], 1e-4)
        self.assertEqual(rep["vdi_op_count"], GEM_EBH_TOTAL_VDI_OPS)
        self.assertEqual(rep["pt_slides_projected"], GEM_EBH_TIERS)
        self.assertGreater(rep["gem_metafile_bytes"], 28)
        self.assertEqual(len(rep["receipt_sha384"]), 96)

        # Fault injection at tier 6 must fail closed (surpass_achieved=False, final_b2=idle)
        rep_fault = run_embedded_braided_trillion_helix(inject_fault_tier=6)
        self.assertTrue(rep_fault["passed"])
        self.assertFalse(rep_fault["surpass_achieved"])
        self.assertEqual(rep_fault["final_b2_state"], "idle")

    def test_hyper59_nested_braid_196bit_coord_and_f59a_bound(self) -> None:
        rep = run_hyper59_embedded_braided_helix()
        self.assertTrue(rep["passed"])
        self.assertTrue(rep["surpass_achieved"])
        self.assertEqual(rep["stages_executed"], 29)
        self.assertEqual(rep["helices_executed"], 4)
        self.assertEqual(rep["virtual_braid_configs_str"], str(HYPER59_EXACT_CONFIGS))
        self.assertEqual(len(rep["virtual_braid_configs_str"]), 60)  # '1' followed by 59 zeros
        self.assertTrue(rep["coordinate_parity_ok"])
        self.assertEqual(rep["physical_bytes"], 5_990_400)
        self.assertEqual(rep["total_vdi_ops"], 112)
        self.assertEqual(rep["total_pt_slides"], 28)
        self.assertEqual(rep["honest_bound_F59a"]["lie_manifold_dim"], 2016)
        self.assertAlmostEqual(rep["homeostasis_ratio"], 1.0, places=4)
        self.assertLess(rep["dense_oracle_max_abs_err"], 1e-4)

        rep_fault = run_hyper59_embedded_braided_helix(inject_fault_helix=3)
        self.assertTrue(rep_fault["passed"])
        self.assertFalse(rep_fault["surpass_achieved"])
        self.assertEqual(rep_fault["final_b2_state"], "idle")

    def test_fast_sweep_zero_oracle_throughput_and_homeostasis(self) -> None:
        from caustic.gem_embedded_braided_helix import benchmark_embedded_braided_helix

        bench = benchmark_embedded_braided_helix(
            iters_7tier=4,
            iters_hyper59=2,
            fast_iters_7tier=500,
            fast_iters_hyper59=200,
        )
        self.assertEqual(bench["contract"], "gem-ebh-hardware-benchmark/v1.1")
        f7 = bench["tier7_100t"]["fast_sweep"]
        f59 = bench["hyper59_29stage"]["fast_sweep"]
        self.assertGreater(f7["stages_per_sec"], 1000.0)
        self.assertGreater(f59["stages_per_sec"], 1000.0)
        self.assertAlmostEqual(f7["min_homeostasis"], 1.0, places=4)
        self.assertAlmostEqual(f7["max_homeostasis"], 1.0, places=4)
        self.assertAlmostEqual(f59["min_homeostasis"], 1.0, places=4)
        self.assertAlmostEqual(f59["max_homeostasis"], 1.0, places=4)
        self.assertTrue(f7["checksum_crc32c"].startswith("0x"))
        self.assertTrue(f59["checksum_crc32c"].startswith("0x"))

    def test_zero_em_dashes_in_embedded_helix_files(self) -> None:
        for rel in (
            "native/c99/gem_embedded_braided_helix.h",
            "native/c99/gem_embedded_braided_helix.c",
            "native/c99/test_gem_embedded_braided_helix.c",
            "src/caustic/gem_embedded_braided_helix.py",
            "proofs/verify_embedded_braided_helix_theorems.py",
            "tests/test_gem_embedded_braided_helix.py",
        ):
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("\u2014", txt, f"Found U+2014 em dash in {rel}")


if __name__ == "__main__":
    unittest.main()
