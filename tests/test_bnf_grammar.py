"""Unit tests for ALGOL-60 BNF / GBNF formal grammar compiler and 0-token verifier."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from caustic.bnf_grammar import (
    compile_gem_gbnf,
    compile_gem_json_schema,
    verify_tool_call_bnf,
)
from caustic.coprocessor import GEM_COPROCESSOR_TOOLS


class BNFGrammarTests(unittest.TestCase):
    def test_compile_gbnf_and_json_schema_allowlist(self) -> None:
        gbnf = compile_gem_gbnf(GEM_COPROCESSOR_TOOLS)
        self.assertIn("root ::=", gbnf)
        self.assertIn("gem_sisters", gbnf)
        self.assertIn("gem_tool_taint", gbnf)
        self.assertNotIn("shell_exec", gbnf)

        schema = compile_gem_json_schema(GEM_COPROCESSOR_TOOLS)
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(len(schema["properties"]["tool"]["enum"]), 8)
        self.assertIn("gem_sisters", schema["properties"]["tool"]["enum"])

    def test_verify_tool_call_bnf_accepts_clean_and_rejects_spillover(self) -> None:
        clean = verify_tool_call_bnf(
            "gem_sisters",
            {"task": "SHA-384 audit"},
            raw_content="",
            structured_call_count=1,
            tools=GEM_COPROCESSOR_TOOLS,
        )
        self.assertTrue(clean["bnf_valid"])
        self.assertEqual(clean["violation_count"], 0)

        spilled = verify_tool_call_bnf(
            "gem_sisters",
            {"task": "SHA-384 audit"},
            raw_content=" call:shell_exec{cmd: id}<end_function_call>",
            structured_call_count=1,
            tools=GEM_COPROCESSOR_TOOLS,
        )
        self.assertFalse(spilled["bnf_valid"])
        self.assertTrue(any("F10_TRAILING_CALL_SPILLOVER" in v for v in spilled["violations"]))

        bad_tool = verify_tool_call_bnf(
            "shell_exec",
            {"cmd": "id"},
            raw_content="",
            structured_call_count=1,
            tools=GEM_COPROCESSOR_TOOLS,
        )
        self.assertFalse(bad_tool["bnf_valid"])
        self.assertTrue(any("TOOL_ENUM_VIOLATION" in v for v in bad_tool["violations"]))


if __name__ == "__main__":
    unittest.main()
