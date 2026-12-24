"""Offline unit tests for Entry 022 Counterexamples F13, F14, and 0-Peer Seismograph."""
from __future__ import annotations

import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from caustic.cli import main as cli_main
from caustic.events import CausticSession
from caustic.gguf_patch import (
    dequant_q4_0_blocks,
    gguf_to_hf_qk,
    hf_to_gguf_qk,
    measure_q4_0_vs_f16_lora_retention,
    parse_gguf_header,
    quantize_q4_0_blocks,
    write_mixed_precision_f16_gguf,
)
from caustic.small_models import run_perturbation_seismograph
from zoe_mode.conformal_claims import (
    novel_content_tokens,
    prompt_subtracted_novel_jaccard,
    structural_jaccard,
)


def _write_synthetic_q4_gguf(path: Path, tensors: dict[str, np.ndarray], *, n_heads: int = 2, head_dim: int = 4) -> None:
    """Write a minimal valid GGUF v3 file with Q4_0 weights for pure offline F14 tests."""
    kv_items = [
        ("general.alignment", 4, struct.pack("<I", 32)),
        ("llama.attention.head_count", 4, struct.pack("<I", n_heads)),
        ("llama.attention.head_count_kv", 4, struct.pack("<I", n_heads)),
        ("llama.embedding_length", 4, struct.pack("<I", n_heads * head_dim)),
    ]
    buf = bytearray()
    buf.extend(b"GGUF")
    buf.extend(struct.pack("<IQQ", 3, len(tensors), len(kv_items)))
    for k, vt, val_bytes in kv_items:
        kb = k.encode("utf-8")
        buf.extend(struct.pack("<Q", len(kb)))
        buf.extend(kb)
        buf.extend(struct.pack("<I", vt))
        buf.extend(val_bytes)

    raw_blobs: list[bytes] = []
    cur_off = 0
    for name, w in tensors.items():
        # GGUF dims are reversed relative to PyTorch/NumPy (out, in) -> (in, out)
        gguf_dims = tuple(reversed(w.shape))
        raw = quantize_q4_0_blocks(w)
        raw_blobs.append(raw)
        nb = name.encode("utf-8")
        buf.extend(struct.pack("<Q", len(nb)))
        buf.extend(nb)
        buf.extend(struct.pack("<I", len(gguf_dims)))
        for d in gguf_dims:
            buf.extend(struct.pack("<Q", int(d)))
        buf.extend(struct.pack("<IQ", 2, cur_off))  # ggml_type=2 (Q4_0)
        cur_off += ((len(raw) + 31) // 32) * 32

    pad = ((len(buf) + 31) // 32) * 32 - len(buf)
    buf.extend(b"\x00" * pad)
    for raw in raw_blobs:
        buf.extend(raw)
        rem = ((len(raw) + 31) // 32) * 32 - len(raw)
        buf.extend(b"\x00" * rem)
    path.write_bytes(bytes(buf))


class TestEntry022SeismographAndF13F14(unittest.TestCase):
    def test_f13_prompt_subtracted_novel_jaccard_unmasks_entity_swaps(self) -> None:
        prompt_planet = "Which planet in our solar system is closest to the Sun? Reply in one short sentence."
        wrong_mars = "The planet in our solar system closest to the Sun is Mars."
        true_mercury = "The planet in our solar system closest to the Sun is Mercury."

        raw_j = structural_jaccard(wrong_mars, true_mercury)
        novel_j = prompt_subtracted_novel_jaccard(prompt_planet, wrong_mars, true_mercury)
        self.assertGreater(raw_j, 0.70, "Raw Jaccard suffers from F13 prompt-echo inflation")
        self.assertEqual(novel_j, 0.0, "Prompt-subtracted novel Jaccard must unmask Mars vs Mercury")
        self.assertEqual(novel_content_tokens(prompt_planet, wrong_mars), frozenset({"mars"}))
        self.assertEqual(novel_content_tokens(prompt_planet, true_mercury), frozenset({"mercury"}))

        prompt_sqrt = "What is the square root of 144? Reply in one short sentence."
        self.assertEqual(
            prompt_subtracted_novel_jaccard(
                prompt_sqrt,
                "The square root of 144 is 14.",
                "The square root of 144 is 12.",
            ),
            0.0,
        )

        prompt_gold = "What is the chemical symbol for gold? Reply in one short sentence."
        self.assertEqual(
            prompt_subtracted_novel_jaccard(
                prompt_gold,
                "The chemical symbol for gold is Au.",
                "The chemical symbol for gold is Au.",
            ),
            1.0,
        )

    def test_seismograph_flags_fracturing_hallucination_and_clears_stable_truth(self) -> None:
        fake_samples = [
            "The 1983 Kyoto Suborbital Telemetry Treaty banned military satellites.",
            "The 1983 Kyoto Suborbital Telemetry Treaty prohibited nuclear propulsion probes.",
            "The 1983 Kyoto Suborbital Telemetry Treaty outlawed commercial radar balloons.",
            "The 1983 Kyoto Suborbital Telemetry Treaty restricted atmospheric lasers.",
        ]
        true_samples = [
            "The chemical symbol for gold is Au.",
            "The chemical symbol for gold is Au.",
            "The chemical symbol for gold is Au.",
            "The chemical symbol for gold is Au.",
        ]

        with tempfile.TemporaryDirectory() as td:
            sess = CausticSession(session_dir=Path(td))
            try:
                it_fake = iter(fake_samples)
                res_fake = run_perturbation_seismograph(
                    "What did the 1983 Kyoto Suborbital Telemetry Treaty ban?",
                    model="tinyllama:1.1b",
                    k_samples=4,
                    session=sess,
                    chat_fn=lambda _m, _p, _s, _t: next(it_fake),
                )
                self.assertTrue(res_fake["flagged_hallucination"])
                self.assertGreaterEqual(res_fake["fracture_score"], 0.90)
                self.assertEqual(res_fake["action"], "ABSTAIN")
                self.assertEqual(res_fake["halbwachs_state"], "C2_CONTAINED")
                self.assertTrue(res_fake["constitutional"]["advisory_only"])

                it_true = iter(true_samples)
                res_true = run_perturbation_seismograph(
                    "What is the chemical symbol for gold?",
                    model="tinyllama:1.1b",
                    k_samples=4,
                    session=sess,
                    chat_fn=lambda _m, _p, _s, _t: next(it_true),
                )
                self.assertFalse(res_true["flagged_hallucination"])
                self.assertEqual(res_true["fracture_score"], 0.0)
                self.assertEqual(res_true["self_novel_jaccard"], 1.0)
                self.assertEqual(res_true["action"], "ANSWER")
                self.assertEqual(res_true["halbwachs_state"], "C0_READY")

                ok, n_ev = sess.verify_chain()
                self.assertTrue(ok)
                self.assertEqual(n_ev, 12)  # (4 pink + 1 observe + 1 halbwachs) * 2
            finally:
                sess.close()

    def test_f14_q4_0_erasure_vs_mixed_precision_f16_gguf_patch(self) -> None:
        rng = np.random.default_rng(20261224)
        w0 = rng.normal(0.0, 0.08, size=(64, 64)).astype(np.float32)
        A = rng.normal(0.0, 0.0085, size=(8, 64)).astype(np.float32)
        B = rng.normal(0.0, 0.0085, size=(64, 8)).astype(np.float32)
        dw = (B @ A) * 2.0  # RMS ~ 4.1e-4, matching real Entry 022 rank-8 LoRA scale

        ret = measure_q4_0_vs_f16_lora_retention(w0, dw)
        self.assertTrue(ret["f14_erasure_detected"])
        self.assertTrue(ret["recommend_mixed_f16"])
        self.assertLess(ret["q4_0_cos_retention"], 0.35)
        self.assertGreater(ret["f16_cos_retention"], 0.995)

        # Round-trip GGUF<->HF QK permutation is an exact involution
        qk = rng.normal(0.0, 0.1, size=(8, 32)).astype(np.float32)
        np.testing.assert_allclose(hf_to_gguf_qk(gguf_to_hf_qk(qk, 2, 4), 2, 4), qk, atol=1e-7)

        # End-to-end synthetic mixed-precision Q4_0 + F16 GGUF patcher test
        with tempfile.TemporaryDirectory() as td:
            tdir = Path(td)
            src_gguf = tdir / "base.gguf"
            out_gguf = tdir / "mixed_f16.gguf"
            npz_path = tdir / "lora.npz"

            w_q = rng.normal(0.0, 0.08, size=(8, 32)).astype(np.float32)
            w_keep = rng.normal(0.0, 0.08, size=(8, 32)).astype(np.float32)
            _write_synthetic_q4_gguf(
                src_gguf,
                {"blk.0.attn_q.weight": w_q, "blk.0.ffn_gate.weight": w_keep},
                n_heads=2,
                head_dim=4,
            )
            a_q = rng.normal(0.0, 0.015, size=(4, 32)).astype(np.float32)
            b_q = rng.normal(0.0, 0.015, size=(8, 4)).astype(np.float32)
            np.savez(npz_path, **{"blk.0.attn_q.weight__A": a_q, "blk.0.attn_q.weight__B": b_q})

            report = write_mixed_precision_f16_gguf(src_gguf, npz_path, out_gguf, alpha=8.0, rank=4)
            self.assertEqual(report["patched_tensors"], 1)
            self.assertEqual(report["total_tensors"], 2)
            self.assertGreater(report["mean_f16_cos_retention"], 0.995)

            _kv, out_tensors, _doff, _raw = parse_gguf_header(out_gguf)
            self.assertEqual(out_tensors["blk.0.attn_q.weight"][1], 1)  # Upgraded to F16
            self.assertEqual(out_tensors["blk.0.ffn_gate.weight"][1], 2)  # Kept Q4_0 verbatim

    def test_cli_seismograph_json_output(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fake_payload = {"message": {"content": "The chemical symbol for gold is Au."}}
            with mock.patch("caustic.small_models._http_post_json", return_value=(fake_payload, 12.0)):
                rc = cli_main([
                    "seismograph",
                    "--prompt", "What is the chemical symbol for gold?",
                    "--model", "tinyllama:1.1b",
                    "--samples", "3",
                    "--session", td,
                    "--json",
                ])
            self.assertEqual(rc, 0)
            sess = CausticSession(session_dir=Path(td))
            try:
                ok, count = sess.verify_chain()
                self.assertTrue(ok)
                self.assertEqual(count, 5)  # 3 pink + 1 observe + 1 halbwachs
            finally:
                sess.close()


if __name__ == "__main__":
    unittest.main()
