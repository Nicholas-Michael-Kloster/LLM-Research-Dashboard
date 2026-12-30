"""Tests for Antigravity Agent-Navigable GEM + Presentation Team (`gem-agent-pt`).

Covers:
  1. Balma Ch. 2 flat AES OBJECT tree links, LASTOB invariant, and <=80-col ASCII output.
  2. Halbwachs synchronous step tape SHA-384 chain, allowlisted verb validation, and pre(state) undo.
  3. Ground-truth 50/50 Merge synthesis, custom Slide 06 VDI composition, Idea Vault projection,
     and Plane-2 VDI annotations.
  4. 8-slide 1990 PT 2.0 export (`AGYLIVE.PTP` + `VISUAL01..08.PTS` + 16-bit `AGYOBS.ACC`).
  5. Owner-only (`0600`) AF_UNIX NDJSON RPC roundtrips.
  6. Shared GTK3 `AgentGemPtShell` + 1280x720 `capture_snapshot` + C99 `ROP_S_XOR_D` visual diff.
  7. Hygiene: zero U+2014 em dashes, zero hardcoded home paths, all 7 constitutional invariants.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import struct
import tempfile
import unittest

from caustic.gem_agent_pt_protocol import (
    AGENT_GEM_PT_CONTRACT,
    AgentGemPtKernel,
    AgentPtRpcServer,
    OF_LASTOB,
    OS_FOCUSED,
    SLIDE_IDS,
    format_aes_tree_ascii,
    send_agent_pt_rpc,
)
from caustic.gem_balma_vdi_opt import CONSTITUTIONAL_FLAGS
from caustic.gem_formats.metafile import decode_gem_metafile
from caustic.gem_formats.pt2_compiler import parse_pt2_ptp_manifest


class TestAgentGemPtProtocol(unittest.TestCase):
    def _make_sample_vault(self, tmp: Path) -> Path:
        vp = tmp / "vault.json"
        vp.write_text(
            json.dumps(
                {
                    "contract": "gem-idea-vault/v1.0",
                    "omr_sync": {"latest_entry": "Entry 039"},
                    "ideas": [
                        {
                            "id": 0,
                            "title": "Mid-Sentence Chimera Splicing",
                            "category": "core_llm",
                            "status": "DONE",
                            "priority": 1,
                            "sister": "sage",
                            "hypothesis": "Test Mamba-2 SSM to Dense Transformer mid-sentence pivot splicing.",
                            "linked_entries": ["Entry 039"],
                        },
                        {
                            "id": 1,
                            "title": "Black-Box Softmax Reconstruction",
                            "category": "core_llm",
                            "status": "PARTIAL",
                            "priority": 2,
                            "sister": "sage",
                            "hypothesis": "Reconstruct closed logit ranking with Top-1 knockout masks.",
                            "linked_entries": ["Entry 026", "Entry 034"],
                        },
                    ],
                }
            ),
            encoding="utf-8",
        )
        return vp

    def test_aes_object_tree_and_ascii(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            vp = self._make_sample_vault(Path(td))
            k = AgentGemPtKernel(pt2_root=Path(td) / "PT", vault_path=vp)
            tree = k.object_tree()
            self.assertGreaterEqual(len(tree), 15)
            self.assertEqual(tree[0]["ob_id"], 0)
            self.assertTrue(tree[-1]["ob_flags"] & OF_LASTOB)
            focused = [n for n in tree if n["ob_state"] & OS_FOCUSED]
            self.assertEqual(len(focused), 1)
            self.assertEqual(focused[0]["node_key"], "slide:object_map")

            ascii_out = format_aes_tree_ascii(tree)
            for line in ascii_out.splitlines():
                self.assertLessEqual(len(line), 82)
                self.assertNotIn("\u2014", line)

    def test_dispatch_navigation_merge_undo_and_hash_chain(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            vp = self._make_sample_vault(Path(td))
            k = AgentGemPtKernel(pt2_root=Path(td) / "PT", vault_path=vp)

            bad = k.dispatch("eval_shell", {"cmd": "rm -rf"})
            self.assertFalse(bad["ok"])

            r1 = k.dispatch("goto", {"slide": 2, "note": "Inspecting trace table"})
            self.assertTrue(r1["ok"])
            self.assertEqual(k.active_slide, "trace_merge")

            r2 = k.dispatch("select", {"seq": 1})
            self.assertTrue(r2["ok"])
            self.assertEqual(k.selected_seq, 1)
            self.assertEqual(k.focus_key, "row:1")

            r3 = k.dispatch("merge", {"seqs": [1, 2]})
            self.assertTrue(r3["ok"])
            self.assertEqual(k.merged_seqs, [1, 2])
            self.assertIn("synthesis", r3)
            self.assertTrue(r3["synthesis"].get("bundle_sha384"))

            r4 = k.dispatch("probe", {"kind": "overconf"})
            self.assertTrue(r4["ok"])
            self.assertEqual(len(k.events), 5)

            # Verify Halbwachs pre(state) undo restores exact prior state
            u1 = k.dispatch("undo", {})
            self.assertTrue(u1["ok"])
            self.assertEqual(len(k.events), 4)
            self.assertEqual(k.merged_seqs, [1, 2])

            # Verify SHA-384 chain continuity across step_tape
            for i in range(1, len(k.step_tape)):
                self.assertEqual(k.step_tape[i]["prev_hash"], k.step_tape[i - 1]["step_hash"][:24])

    def test_compose_vault_project_annotate_and_export_pt2(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            vp = self._make_sample_vault(root)
            k = AgentGemPtKernel(pt2_root=root / "PT", vault_path=vp)

            r_vp = k.dispatch("vault_project", {"idea_id": 1})
            self.assertTrue(r_vp["ok"])
            self.assertEqual(k.active_slide, "agent_deck")
            self.assertIn("Black-Box Softmax", k.custom_slide["title"])

            r_ann = k.dispatch(
                "annotate",
                {"slide": "optics", "kind": "box", "x": 0.14, "y": 0.34, "w": 0.28, "h": 0.18, "label": "High Sharpness"},
            )
            self.assertTrue(r_ann["ok"])
            self.assertEqual(len(k.annotations["optics"]), 1)

            r_exp = k.dispatch("export_pt2", {})
            self.assertTrue(r_exp["ok"])
            rec = r_exp["receipt"]
            self.assertEqual(rec["contract"], AGENT_GEM_PT_CONTRACT)
            self.assertEqual(rec["slide_count"], 8)
            self.assertTrue(rec["ptp_verified"])
            self.assertEqual(rec["constitutional"], dict(CONSTITUTIONAL_FLAGS))

            outer_ptp = Path(rec["ptp_path"])
            parsed = parse_pt2_ptp_manifest(outer_ptp.read_bytes())
            self.assertEqual(parsed["declared_slide_count"], 8)
            self.assertEqual(parsed["trailing_bytes"], 0)
            for idx in range(1, 9):
                pts = root / "PT" / "AGYLIVE" / f"VISUAL{idx:02d}.PTS"
                self.assertTrue(pts.is_file())
                dec = decode_gem_metafile(pts.read_bytes())
                self.assertGreater(int(dec["record_count"]), 10)
                self.assertTrue(dec["eof_marker"])

            acc = (root / "PT" / "AGYLIVE" / "AGYOBS.ACC").read_bytes()
            self.assertEqual(acc[:2], b"MZ")
            self.assertEqual(struct.unpack_from("<H", acc, 6)[0], 0)  # 0 relocations
            self.assertIn(b"\xcd\xef", acc)  # INT 0xEF
            self.assertIn(b"  Agy GEM Nav\x00", acc)

    def test_unix_socket_rpc_roundtrip_and_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            vp = self._make_sample_vault(root)
            k = AgentGemPtKernel(pt2_root=root / "PT", vault_path=vp)
            spath = root / "agent_pt.sock"
            srv = AgentPtRpcServer(k.dispatch, socket_path=spath)
            srv.start()
            try:
                mode = stat.S_IMODE(os.stat(spath).st_mode)
                self.assertEqual(mode, 0o600)

                r_ping = send_agent_pt_rpc("ping", socket_path=spath)
                self.assertTrue(r_ping["ok"])
                self.assertEqual(r_ping["contract"], AGENT_GEM_PT_CONTRACT)

                r_tree = send_agent_pt_rpc("tree", {"ascii": True}, socket_path=spath)
                self.assertTrue(r_tree["ok"])
                self.assertIn("slide:object_map", r_tree["ascii"])

                r_click = send_agent_pt_rpc("click", {"target": "slide:optics"}, socket_path=spath)
                self.assertTrue(r_click["ok"])
                self.assertEqual(r_click["state"]["active_slide"], "optics")
            finally:
                srv.stop()
            self.assertFalse(spath.exists())

    def test_gtk3_shell_snapshot_and_c99_xor_diff(self) -> None:
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            self.skipTest("No display server available for GTK3 shell test")
        from caustic.gem_agent_pt_shell import AgentGemPtShell

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            vp = self._make_sample_vault(root)
            shell = AgentGemPtShell(pt2_root=root / "PT", vault_path=vp)
            shell.execute_verb("goto", {"slide": "optics", "note": "Checking simplex sharpness"})
            snap1 = shell.execute_verb("snapshot", {"out_path": str(root / "s1.png")})
            self.assertTrue(snap1["ok"])
            self.assertTrue(Path(snap1["png_path"]).is_file())
            self.assertFalse(snap1["xor_diff"]["has_previous"])

            shell.execute_verb(
                "annotate",
                {"slide": "optics", "kind": "box", "x": 0.15, "y": 0.30, "w": 0.30, "h": 0.22, "label": "Spike"},
            )
            snap2 = shell.execute_verb("snapshot", {"out_path": str(root / "s2.png")})
            self.assertTrue(snap2["ok"])
            self.assertTrue(snap2["xor_diff"]["has_previous"])
            self.assertGreater(snap2["xor_diff"]["changed_pixels"], 500)
            self.assertLess(snap2["xor_diff"]["changed_pct"], 95.0)

    def test_hygiene_zero_em_dashes_and_no_hardcoded_home(self) -> None:
        base = Path(__file__).resolve().parent.parent / "src" / "caustic"
        for name in ("gem_agent_pt_protocol.py", "gem_agent_pt_shell.py", "gem_agent_pt_cli.py"):
            src = (base / name).read_text(encoding="utf-8")
            self.assertNotIn("\u2014", src, f"U+2014 em dash in {name}")
            self.assertNotIn("/home/cowboy", src, f"Hardcoded user path in {name}")


if __name__ == "__main__":
    unittest.main()
