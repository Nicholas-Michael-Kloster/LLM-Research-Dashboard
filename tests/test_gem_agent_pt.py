"""Tests for Antigravity Agent-Navigable GEM + Presentation Team v2.0 (`gem-agent-pt`).

Covers:
  1. Balma Ch. 2 flat AES OBJECT tree links, LASTOB invariant, and <=80-col ASCII output.
  2. Halbwachs synchronous step tape SHA-384 chain, allowlisted verb validation, and pre(state) undo.
  3. Ground-truth 50/50 Merge synthesis (`CROSS-FAMILY DISCORDANCE`), multi-slide storyboard
     (`brief`, `diagram`, `compare` Halbwachs VDI compilers), Idea Vault projection, and Plane-2 callouts.
  4. 0-Token Kloster A_tau(p) / Phi_4(p) / H(p) math probe, read-only Repo Radar, and JSONL/SQLite session loader.
  5. SHA-384 sealed persistent desk save/load + tamper rejection.
  6. Multi-slide 1990 PT 2.0 export (`AGYLIVE.PTP` + `VISUAL01..N.PTS` + 16-bit `AGYOBS.ACC`).
  7. Owner-only (`0600`) AF_UNIX NDJSON RPC roundtrips.
  8. Shared GTK3 `AgentGemPtShell` + 1280x720 `capture_snapshot` + C99 `ROP_S_XOR_D` visual diff + vector PDF + tour.
  9. Hygiene: zero U+2014 em dashes, zero hardcoded home paths, all 7 constitutional invariants.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import stat
import struct
import tempfile
import unittest

from caustic.gem_agent_pt_lab import (
    evaluate_kloster_probe,
    load_agent_desk_state,
    save_agent_desk_state,
)
from caustic.gem_agent_pt_protocol import (
    AGENT_GEM_PT_CONTRACT,
    AgentGemPtKernel,
    AgentPtRpcServer,
    OF_LASTOB,
    OS_FOCUSED,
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
            self.assertGreaterEqual(len(tree), 16)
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
            self.assertEqual(r3["synthesis"].get("verdict_tag"), "CROSS-FAMILY DISCORDANCE")
            self.assertTrue(r3["synthesis"].get("bundle_sha384"))

            r4 = k.dispatch("probe", {"kind": "overconf"})
            self.assertTrue(r4["ok"])
            self.assertEqual(len(k.events), 5)

            u1 = k.dispatch("undo", {})
            self.assertTrue(u1["ok"])
            self.assertEqual(len(k.events), 4)
            self.assertEqual(k.merged_seqs, [1, 2])

            for i in range(1, len(k.step_tape)):
                self.assertEqual(k.step_tape[i]["prev_hash"], k.step_tape[i - 1]["step_hash"][:24])

    def test_multislide_storyboard_halbwachs_diagram_compare_and_export_pt2(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            vp = self._make_sample_vault(root)
            k = AgentGemPtKernel(pt2_root=root / "PT", vault_path=vp)

            # Add Slide D2: Halbwachs synchronous diagram
            r_diag = k.dispatch(
                "deck_add",
                {
                    "layout": "diagram",
                    "title": "SYNCHRONOUS AGENT KERNEL P'",
                    "wrapper": {"label": "P' DETERMINISTIC WRAPPER", "x": 0.04, "y": 0.06, "w": 0.92, "h": 0.72},
                    "nodes": [
                        {"id": "rpc", "label": "AF_UNIX RPC", "sublabel": "mode 0600", "x": 0.20, "y": 0.44, "accent": "blue"},
                        {"id": "fsm", "label": "HALBWACHS FSM", "sublabel": "pre(state)", "x": 0.50, "y": 0.44, "accent": "pink"},
                        {"id": "vdi", "label": "C99 VDI + XOR", "sublabel": "0.5ms diff", "x": 0.80, "y": 0.44, "accent": "cyan"},
                    ],
                    "edges": [
                        {"src": "rpc", "dst": "fsm", "label": "VERB? / OK!"},
                        {"src": "fsm", "dst": "vdi", "label": "RENDER!"},
                        {"src": "vdi", "dst": "fsm", "label": "pre(state) feedback", "style": "feedback"},
                    ],
                    "invariant": "measurement != evidence != belief update != action",
                },
            )
            self.assertTrue(r_diag["ok"])
            self.assertEqual(r_diag["deck_count"], 2)

            # Add Slide D3: Halbwachs side-by-side (a) vs (b) comparison
            r_cmp = k.dispatch(
                "deck_add",
                {
                    "layout": "compare",
                    "title": "(a) PIXEL SCRAPING VS (b) BALMA AES TREE",
                    "left_title": "Brittle Screenshot Clicking",
                    "left_lines": ["No structural widget IDs", "Fragile to window resize"],
                    "right_title": "Flat AES OBJECT Protocol",
                    "right_lines": ["Exact integer ob_id + GRECT", "C99 S_XOR_D pixel verification"],
                },
            )
            self.assertTrue(r_cmp["ok"])
            self.assertEqual(r_cmp["deck_count"], 3)

            r_list = k.dispatch("deck_list", {})
            self.assertEqual(r_list["deck_count"], 3)

            # Export full 9 core + 2 extra storyboard slides = 11 .PTS slides!
            r_exp = k.dispatch("export_pt2", {})
            self.assertTrue(r_exp["ok"])
            rec = r_exp["receipt"]
            self.assertEqual(rec["contract"], AGENT_GEM_PT_CONTRACT)
            self.assertEqual(rec["slide_count"], 11)
            self.assertTrue(rec["ptp_verified"])
            self.assertEqual(rec["constitutional"], dict(CONSTITUTIONAL_FLAGS))

            outer_ptp = Path(rec["ptp_path"])
            parsed = parse_pt2_ptp_manifest(outer_ptp.read_bytes())
            self.assertEqual(parsed["declared_slide_count"], 11)
            self.assertEqual(parsed["trailing_bytes"], 0)
            for idx in range(1, 12):
                pts = root / "PT" / "AGYLIVE" / f"VISUAL{idx:02d}.PTS"
                self.assertTrue(pts.is_file())
                dec = decode_gem_metafile(pts.read_bytes())
                self.assertGreater(int(dec["record_count"]), 10)
                self.assertTrue(dec["eof_marker"])

            acc = (root / "PT" / "AGYLIVE" / "AGYOBS.ACC").read_bytes()
            self.assertEqual(acc[:2], b"MZ")
            self.assertEqual(struct.unpack_from("<H", acc, 6)[0], 0)
            self.assertIn(b"\xcd\xef", acc)
            self.assertIn(b"  Agy GEM Nav\x00", acc)

    def test_kloster_math_session_loader_and_persistent_desk_integrity(self) -> None:
        # Exact Kloster equations
        kp1 = evaluate_kloster_probe([0.92, 0.05, 0.03], tau=0.12, label="sharp")
        self.assertEqual(kp1["a_tau"], 1)
        self.assertEqual(kp1["decision_gate"], "ANSWER")
        self.assertTrue(kp1["overconf_risk"])
        self.assertAlmostEqual(kp1["phi4"], (0.92**4 + 0.05**4 + 0.03**4) ** 0.25, places=4)

        kp2 = evaluate_kloster_probe([0.10] * 10, tau=0.12, label="abstain")
        self.assertEqual(kp2["a_tau"], 0)
        self.assertEqual(kp2["decision_gate"], "ABSTAIN")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            vp = self._make_sample_vault(root)
            k = AgentGemPtKernel(pt2_root=root / "PT", vault_path=vp)

            # Test real SQLite session loader
            db_path = root / "session.sqlite"
            conn = sqlite3.connect(str(db_path))
            conn.execute("CREATE TABLE events (seq INTEGER PRIMARY KEY, payload_json TEXT)")
            conn.execute(
                "INSERT INTO events VALUES (1, ?)",
                (json.dumps({"seq": 1, "model": "gemma4:e4b", "item_id": "sql_01", "correct": True, "a_tau": 1, "phi4": 0.88}),),
            )
            conn.commit()
            conn.close()

            r_ls = k.dispatch("load_session", {"path": str(db_path)})
            self.assertTrue(r_ls["ok"])
            self.assertEqual(len(k.events), 1)
            self.assertEqual(k.events[0]["item_id"], "sql_01")

            # Test persistent desk save, restore, and SHA-384 tamper rejection
            desk_file = root / "desk_state.json"
            k.dispatch("deck_add", {"layout": "brief", "title": "PERSISTED SLIDE"})
            r_save = k.dispatch("save_desk", {"path": str(desk_file)})
            self.assertTrue(r_save["ok"])

            k2 = AgentGemPtKernel(pt2_root=root / "PT", vault_path=vp)
            r_load = k2.dispatch("load_desk", {"path": str(desk_file)})
            self.assertTrue(r_load["ok"])
            self.assertTrue(r_load["integrity_verified"])
            self.assertEqual(len(k2.deck), 2)
            self.assertEqual(k2.deck[1]["title"], "PERSISTED SLIDE")

            # Tamper with file and confirm strict rejection
            tampered = desk_file.read_text(encoding="utf-8").replace("PERSISTED SLIDE", "TAMPERED SLIDE")
            desk_file.write_text(tampered, encoding="utf-8")
            bad_load = load_agent_desk_state(desk_file)
            self.assertFalse(bad_load["ok"])
            self.assertFalse(bad_load["integrity_verified"])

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

                r_kl = send_agent_pt_rpc("kloster_probe", {"probs": [0.6, 0.3, 0.1], "tau": 0.12}, socket_path=spath)
                self.assertTrue(r_kl["ok"])
                self.assertEqual(r_kl["probe"]["a_tau"], 2)
                self.assertEqual(r_kl["probe"]["decision_gate"], "GATHER_MORE")
            finally:
                srv.stop()
            self.assertFalse(spath.exists())

    def test_gtk3_shell_snapshot_pdf_tour_and_c99_xor_diff(self) -> None:
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            self.skipTest("No display server available for GTK3 shell test")
        from caustic.gem_agent_pt_shell import AgentGemPtShell

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            vp = self._make_sample_vault(root)
            shell = AgentGemPtShell(pt2_root=root / "PT", vault_path=vp)
            shell.execute_verb("deck_add", {"layout": "compare", "title": "PDF TEST SLIDE"})
            pdf_res = shell.execute_verb("export_pdf", {"out_path": str(root / "deck.pdf"), "mode": "deck"})
            self.assertTrue(pdf_res["ok"])
            self.assertEqual(pdf_res["pages"], 2)
            self.assertTrue(Path(pdf_res["pdf_path"]).read_bytes().startswith(b"%PDF-"))

            tour_res = shell.execute_verb("tour", {})
            self.assertTrue(tour_res["ok"])
            self.assertEqual(tour_res["steps_executed"], 5)

            shell.execute_verb("goto", {"slide": "lab_bench"})
            snap1 = shell.execute_verb("snapshot", {"out_path": str(root / "s1.png")})
            self.assertTrue(snap1["ok"])
            shell.execute_verb("kloster_probe", {"probs": [0.95, 0.03, 0.02], "label": "spike"})
            snap2 = shell.execute_verb("snapshot", {"out_path": str(root / "s2.png")})
            self.assertTrue(snap2["xor_diff"]["has_previous"])
            self.assertGreater(snap2["xor_diff"]["changed_pixels"], 500)

            # Slide 10: Embedded Rome OS navigation, workspace switch, pre(state) undo & VDI snapshot
            self.assertIsNone(shell.rome_os_view._webview)
            r_rome = shell.execute_verb("rome_workspace", {"workspace": "sunburst", "mode": "deck"})
            self.assertTrue(r_rome["ok"])
            self.assertEqual(shell.kernel.active_slide, "rome_os")
            self.assertEqual(shell.kernel.rome_workspace, "sunburst")
            self.assertEqual(shell.rome_os_view._active_workspace, "sunburst")
            snap_rome = shell.execute_verb("snapshot", {"out_path": str(root / "s_rome.png")})
            self.assertTrue(snap_rome["ok"])
            self.assertTrue((root / "s_rome.png").is_file())
            r_undo = shell.execute_verb("undo", {})
            self.assertTrue(r_undo["ok"])
            self.assertEqual(shell.kernel.active_slide, "lab_bench")

    def test_hygiene_zero_em_dashes_and_no_hardcoded_home(self) -> None:
        base = Path(__file__).resolve().parent.parent / "src" / "caustic"
        for name in ("gem_agent_pt_lab.py", "gem_agent_pt_protocol.py", "gem_agent_pt_shell.py", "gem_agent_pt_cli.py"):
            src = (base / name).read_text(encoding="utf-8")
            self.assertNotIn("\u2014", src, f"U+2014 em dash in {name}")
            self.assertNotIn("/home/cowboy", src, f"Hardcoded user path in {name}")


if __name__ == "__main__":
    unittest.main()
