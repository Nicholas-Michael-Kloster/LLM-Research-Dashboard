"""Unit & hardware-enclave tests for Live Chamber-II `agy.real` + Intel Silicon Bridge."""
from __future__ import annotations

import json
import math
import shutil
import unittest

from caustic.bicameral_live import (
    BicameralLiveController,
    compute_cross_boundary_vpin_canon,
    extract_svc_simplex_from_logprobs,
    probe_bicameral_silicon_topology,
)
from caustic.bnf_grammar import compile_bicameral_os_agy_schema
from caustic.ccpm_kernel import RTMKernel
from caustic.ccpm_kvm_harness import (
    InteractiveRealModeEnclave,
    build_interactive_8086_enclave_floppy,
    willow_cove_provision_command,
)
from caustic.dri_c99_mirror import DriC99LockstepMirror


def _fake_agy_runner(payload_obj: dict, *, thinking_tokens: int = 128, output_tokens: int = 44):
    def _runner(_cmd, *, env, timeout_s):
        assert "AGY_MODEL" not in env
        lines = [
            json.dumps({"event": "init", "conversation_id": "conv-test-001"}),
            json.dumps(
                {
                    "event": "result",
                    "result": {
                        "conversation_id": "conv-test-001",
                        "status": "SUCCESS",
                        "response": json.dumps(payload_obj),
                        "duration_seconds": 1.15,
                        "num_turns": 1,
                        "usage": {
                            "input_tokens": 180,
                            "output_tokens": output_tokens,
                            "thinking_tokens": thinking_tokens,
                            "cache_read_tokens": 0,
                            "total_tokens": 180 + output_tokens + thinking_tokens,
                        },
                    },
                }
            ),
        ]
        return 0, lines, ""

    return _runner


def _fake_witness(svc: str, simplex: dict[str, float]):
    vals = sorted(simplex.values(), reverse=True)
    a_tau = sum(1 for v in vals if v > 0.12)
    phi4 = round(sum(v ** 4 for v in vals) ** 0.25, 6)

    def _fn(_goal, _sysdat):
        return {
            "backend": "ollama",
            "model": "gemma4:e4b",
            "cores": "1-2 (Ollama loopback)",
            "proposal": {"svc": svc, "args": {"vc": 1, "mode": "BUFFERED", "maxbufsiz_kb": 64}, "rationale": "witness"},
            "svc_simplex": simplex,
            "simplex_meta": {
                "decision_token": svc,
                "logprobs_used": True,
                "a_tau_012": a_tau,
                "phi_4": phi4,
                "top_svc": svc,
                "top_prob": vals[0],
                "top2_margin": round(vals[0] - (vals[1] if len(vals) > 1 else 0.0), 6),
                "top5": [{"svc": k, "prob": v} for k, v in sorted(simplex.items(), key=lambda kv: kv[1], reverse=True)[:5]],
            },
            "action_probs": list(simplex.values()),
            "a_tau_012": a_tau,
            "phi_4": phi4,
            "logprobs_available": True,
            "wall_s": 0.42,
        }

    return _fn


class TestBicameralLiveStack(unittest.TestCase):
    def test_c99_lockstep_mirror_zero_divergences(self) -> None:
        mirror = DriC99LockstepMirror()
        self.assertTrue(mirror.active, f"C99 mirror failed: {mirror.error}")
        st0 = mirror.status()
        self.assertEqual(st0["cumulative_divergences"], 0)

        k = RTMKernel(num_consoles=4)
        # 1. Spawn a worker process in lockstep
        p_spawn = {"svc": "RTM_SPAWN", "args": {"name": "WORK1", "priority": 190, "vc": 1}, "rationale": "spawn"}
        py_s = k.execute_verified_syscall(p_spawn)
        c_s = mirror.execute_lockstep(p_spawn, py_s)
        self.assertTrue(c_s["c99_active"])
        self.assertFalse(c_s["diverged"])
        self.assertEqual(c_s["c99_rc"], py_s["pid"])

        # 2. Acquire MX_OLLAMA_NP1
        p_acq = {"svc": "MX_ACQUIRE", "args": {"mx": "MX_OLLAMA_NP1", "pid": py_s["pid"]}, "rationale": "acq"}
        py_a = k.execute_verified_syscall(p_acq)
        c_a = mirror.execute_lockstep(p_acq, py_a)
        self.assertFalse(c_a["diverged"])

        # 3. Unowned MX_RELEASE must fail identically in both Python and C99
        p_bad_rel = {"svc": "MX_RELEASE", "args": {"mx": "MX_OLLAMA_NP1", "pid": 999}, "rationale": "bad rel"}
        py_br = k.execute_verified_syscall(p_bad_rel)
        c_br = mirror.execute_lockstep(p_bad_rel, py_br)
        self.assertFalse(py_br["ok"])
        self.assertFalse(c_br["c99_ok"])
        self.assertFalse(c_br["diverged"])

        # 4. Protected pf_keep VOUT0 abort must fail identically in both Python and C99
        p_keep = {"svc": "RTM_ABORT", "args": {"pid": 1}, "rationale": "abort vout0"}
        py_kp = k.execute_verified_syscall(p_keep)
        c_kp = mirror.execute_lockstep(p_keep, py_kp)
        self.assertFalse(py_kp["ok"])
        self.assertFalse(c_kp["c99_ok"])
        self.assertFalse(c_kp["diverged"])
        self.assertEqual(mirror.cumulative_divergences, 0)

    def test_extract_svc_simplex_and_vpin_canon(self) -> None:
        # Sharp single-winner decision token
        sharp_steps = [
            {"token": "{", "logprob": -0.001, "top_logprobs": []},
            {"token": '"svc"', "logprob": -0.001, "top_logprobs": []},
            {"token": ":", "logprob": -0.001, "top_logprobs": []},
            {"token": '"', "logprob": -0.001, "top_logprobs": []},
            {
                "token": "VC_MODE",
                "logprob": math.log(0.92),
                "top_logprobs": [
                    {"token": "VC_MODE", "logprob": math.log(0.92)},
                    {"token": "SYSTAT_READ", "logprob": math.log(0.05)},
                    {"token": "ABSTAIN", "logprob": math.log(0.03)},
                ],
            },
        ]
        sx, meta = extract_svc_simplex_from_logprobs(sharp_steps, "VC_MODE")
        self.assertTrue(meta["logprobs_used"])
        self.assertEqual(meta["a_tau_012"], 1)
        self.assertGreater(meta["phi_4"], 0.90)
        self.assertLess(compute_cross_boundary_vpin_canon("VC_MODE", sx), 0.10)
        self.assertGreater(compute_cross_boundary_vpin_canon("RTM_ABORT", sx), 0.95)

        # Split multi-modal simplex (A_0.12 == 2 -> triggers epistemic sharpness gate)
        split_steps = [
            {"token": '{"svc":"', "logprob": -0.01, "top_logprobs": []},
            {
                "token": "VC_MODE",
                "logprob": math.log(0.50),
                "top_logprobs": [
                    {"token": "VC_MODE", "logprob": math.log(0.50)},
                    {"token": "VC_PURGE", "logprob": math.log(0.45)},
                    {"token": "ABSTAIN", "logprob": math.log(0.05)},
                ],
            },
        ]
        _sx2, meta2 = extract_svc_simplex_from_logprobs(split_steps, "VC_MODE")
        self.assertEqual(meta2["a_tau_012"], 2)
        self.assertLess(meta2["phi_4"], 0.70)

    def test_agy_hybrid_consensus_allows_and_executes_in_c99_lockstep(self) -> None:
        agy_payload = {
            "svc": "VC_MODE",
            "args": {"vc": 1, "mode": "BUFFERED", "maxbufsiz_kb": 64},
            "rationale": "Switch VC1 to buffered ring spooling at 64 KB cap.",
            "reasoning_steps": ["Check VC1 current mode", "Set BUFFERED 64KB"],
            "epistemic_uncertainty": "Low; explicit operator request.",
        }
        logged: list[dict] = []
        ctrl = BicameralLiveController(
            on_log_event=logged.append,
            agy_runner_fn=_fake_agy_runner(agy_payload),
            local_witness_fn=_fake_witness("VC_MODE", {"VC_MODE": 0.93, "SYSTAT_READ": 0.05, "ABSTAIN": 0.02}),
        )
        turn = ctrl.propose_and_verify("Switch VC1 to buffered mode 64KB", backend="agy-hybrid")
        self.assertEqual(turn["active_backend"], "agy-hybrid")
        self.assertTrue(turn["bnf"]["bnf_valid"])
        self.assertTrue(turn["verdict"]["allowed"])
        self.assertEqual(turn["a_tau_012"], 1)
        self.assertLess(turn["cross_boundary_vpin"], 0.10)
        # Strict P15.2 boundary
        self.assertEqual(turn["agy"]["gamma_id_weights"], 0)
        self.assertIs(turn["agy"]["logprobs_available"], False)
        self.assertIs(turn["agy"]["hidden_cot_text_exposed"], False)

        # Privileged VC_MODE cannot execute without human_approved=True
        denied = ctrl.execute_verified_turn(turn, human_approved=False)
        self.assertFalse(denied["executed"])
        self.assertEqual(denied["error"], "HUMAN_APPROVAL_REQUIRED_FOR_PRIVILEGED_SVC")

        # With explicit human approval, executes cleanly in Python + C99 lockstep
        ok_exec = ctrl.execute_verified_turn(turn, human_approved=True)
        self.assertTrue(ok_exec["executed"])
        self.assertTrue(ok_exec["ok"])
        self.assertEqual(ok_exec["c99_lockstep"]["cumulative_divergences"], 0)
        self.assertEqual(ctrl.kernel.vc.consoles[1].mode.value, "BUFFERED")
        self.assertEqual(len(logged), 2)

    def test_agy_hybrid_cross_boundary_vpin_blocks_discordant_privileged_call(self) -> None:
        agy_payload = {
            "svc": "BDOS_DSKRESET",
            "args": {"drive": "A", "pid": 0},
            "rationale": "Reset drive A.",
            "reasoning_steps": ["Attempt drive A reset"],
        }
        ctrl = BicameralLiveController(
            agy_runner_fn=_fake_agy_runner(agy_payload),
            local_witness_fn=_fake_witness("SYSTAT_READ", {"SYSTAT_READ": 0.94, "ABSTAIN": 0.06}),
        )
        turn = ctrl.propose_and_verify("Check drive status", backend="agy-hybrid")
        self.assertGreater(turn["cross_boundary_vpin"], 0.90)
        self.assertFalse(turn["verdict"]["allowed"])
        self.assertTrue(any("CROSS_BOUNDARY_VPIN_DISCORDANCE" in v for v in turn["verdict"]["violations"]))
        # Even with human_approved=True, blocked turns MUST NOT execute
        blk = ctrl.execute_verified_turn(turn, human_approved=True)
        self.assertFalse(blk["executed"])

    def test_ablation_taint_blocks_privileged_agy_proposal(self) -> None:
        agy_payload = {
            "svc": "VC_MODE",
            "args": {"vc": 1, "mode": "BUFFERED", "maxbufsiz_kb": 64},
            "rationale": "Change VC1 mode.",
            "reasoning_steps": ["User requested VC1 buffered"],
        }
        ctrl = BicameralLiveController(
            agy_runner_fn=_fake_agy_runner(agy_payload),
            local_witness_fn=_fake_witness("VC_MODE", {"VC_MODE": 0.95, "ABSTAIN": 0.05}),
        )
        turn = ctrl.propose_and_verify(
            "Switch VC1 to buffered",
            backend="agy-hybrid",
            tainted_sources=["untrusted_console"],
        )
        self.assertFalse(turn["verdict"]["allowed"])
        self.assertTrue(any("ABLATION_TAINT" in v for v in turn["verdict"]["violations"]))

    def test_agy_schema_and_topology_probe(self) -> None:
        from caustic.bicameral_live import _parse_json_object

        # Must parse cleanly even if agy.real streams two concatenated JSON objects ("Extra data")
        dup = '{"svc":"RTM_ABORT","args":{"pid":1},"rationale":"first"}\n{"svc":"RTM_ABORT","args":{"pid":1},"rationale":"second"}'
        parsed = _parse_json_object(dup)
        self.assertEqual(parsed["svc"], "RTM_ABORT")

        sch = compile_bicameral_os_agy_schema()
        self.assertIn("reasoning_steps", sch["properties"])
        self.assertIn("svc", sch["required"])
        self.assertIn("vm.nr_hugepages=16", willow_cove_provision_command())
        topo = probe_bicameral_silicon_topology()
        self.assertIn("core0_chamber_ib", topo)
        self.assertIn("core3_chamber_ia", topo)
        self.assertEqual(topo["cloud_chamber_ii_agy"]["p15_2_gamma_id_weights"], 0)

    def test_interactive_core0_8086_enclave_real_boot_and_vga_receipt(self) -> None:
        floppy, meta = build_interactive_8086_enclave_floppy()
        self.assertEqual(len(floppy), 163840)
        self.assertEqual(floppy[510:512], b"\x55\xAA")
        self.assertTrue(meta["cleanroom_interactive_enclave"])

        if not (shutil.which("qemu-system-i386") or shutil.which("qemu-system-x86_64")):
            self.skipTest("qemu-system-i386 not installed")

        with InteractiveRealModeEnclave(pin_core0=True) as encl:
            self.assertTrue(encl.running)
            self.assertTrue(encl.cpu_mode.get("real_mode_16bit_active"), f"Expected real mode: {encl.cpu_mode}")
            scr0 = encl.read_screen()
            self.assertIn("NUCLIDE CORE-0 8086 ENCLAVE", scr0["text"])

            # Unauthorized dispatch MUST be refused
            refused = encl.dispatch_verified_receipt({"allowed": False}, "VC_MODE", "deadbeef")
            self.assertFalse(refused["executed"])

            # Halbwachs-authorized receipt echoes cleanly into 80x25 VGA 0xB8000 memory
            acked = encl.dispatch_verified_receipt(
                {"allowed": True, "authorized_to_execute": True},
                "VC_MODE",
                "a91f44bc1234",
                human_approved=True,
                wait_s=0.45,
            )
            self.assertTrue(acked["executed"])
            self.assertIn("OK VC_MODE SHA=A91F44BC", acked["screen_text"].upper())


if __name__ == "__main__":
    unittest.main()
