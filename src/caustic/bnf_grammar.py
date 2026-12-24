"""ALGOL-60 BNF / GBNF Formal Grammar Compiler and 0-Token Tool-Call Verifier for GEM.

Applies Backus-Naur Form (invented for ALGOL 60) and ALGOL 68's unambiguous block
closure discipline to eliminate Counterexample F10 (Edge Function-Caller Spillover)
at the formal-language level:

1. `compile_gem_gbnf(tools)`: compiles GEM's safe tool allowlist into a strict
   GGML Backus-Naur Form (GBNF) grammar for `llama.cpp` / Zoe `:8088` logit-mask
   constrained decoding (exactly one call, enum-locked tool name, mandatory halt).
2. `compile_gem_json_schema(tools)`: compiles a strict `additionalProperties: false`
   JSON Schema enum that Ollama natively lowers to GBNF on Zoe's escalation path.
3. `verify_tool_call_bnf(...)`: deterministic 0-token formal parser verifying
   single-call closure, allowlist membership, required arguments, and zero spillover.

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

from zoe_mode.engine import canonical_sha384

BNF_CONTRACT: str = "gem-algol-bnf/v1.0"
_EXTRA_CALL_RE = re.compile(r"\bcall\s*:\s*[A-Za-z0-9_.-]+\s*\{", re.IGNORECASE)
_UNESCAPED_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _gbnf_escape_literal(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def compile_gem_gbnf(tools: Sequence[Mapping[str, Any]]) -> str:
    """Compile GEM tool declarations into a strict single-call GGML BNF (GBNF) grammar.

    Enforces ALGOL-68-style unambiguous block closure:
      - Exactly one `<start_function_call>call:<tool>{<args>}<end_function_call>`
      - `<tool>` restricted strictly to the allowlisted enum (never `shell_exec`)
      - Zero trailing tokens permitted after `<end_function_call>`
    """
    call_rules: list[str] = []
    alt_names: list[str] = []
    for idx, tool in enumerate(tools):
        fn = tool.get("function") or {}
        name = str(fn.get("name") or "").strip()
        if not name:
            continue
        rule_id = f"tool-{idx}-{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')}"
        alt_names.append(rule_id)
        params = fn.get("parameters") or {}
        props = params.get("properties") or {}
        keys = sorted(str(k) for k in props.keys())
        if keys:
            kv_seq = ' "," '.join(
                f'"{_gbnf_escape_literal(k)}:" esc-str' for k in keys
            )
            call_rules.append(
                f'{rule_id} ::= "{_gbnf_escape_literal(name)}{{" {kv_seq} "}}"'
            )
        else:
            call_rules.append(f'{rule_id} ::= "{_gbnf_escape_literal(name)}{{}}"')

    if not alt_names:
        raise ValueError("Cannot compile GBNF grammar from empty tool list")

    lines = [
        "# GEM ALGOL-60 BNF / GBNF Single-Call Constrained Decoding Grammar",
        'root ::= "<start_function_call>call:" safe-call "<end_function_call>"',
        "safe-call ::= " + " | ".join(alt_names),
        *call_rules,
        'esc-str ::= "<escape>" safe-chars "<escape>"',
        'safe-chars ::= [^<>\\x00-\\x1f]{1,160}',
    ]
    return "\n".join(lines) + "\n"


def compile_gem_json_schema(tools: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Compile a strict enum JSON Schema that Ollama lowers to GBNF on Zoe's escalation path."""
    names = sorted(
        str((t.get("function") or {}).get("name") or "").strip()
        for t in tools
        if str((t.get("function") or {}).get("name") or "").strip()
    )
    if not names:
        raise ValueError("Cannot compile JSON schema from empty tool list")
    return {
        "type": "object",
        "properties": {
            "tool": {"type": "string", "enum": names},
            "arg": {"type": "string", "maxLength": 120},
            "reason": {"type": "string", "maxLength": 120},
        },
        "required": ["tool", "arg", "reason"],
        "additionalProperties": False,
    }


def verify_tool_call_bnf(
    tool_name: str,
    tool_args: Mapping[str, Any],
    *,
    raw_content: str = "",
    structured_call_count: int = 1,
    tools: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Deterministic 0-token BNF/ALGOL-closure verifier for a coprocessor tool emission."""
    schema_by_name: dict[str, Mapping[str, Any]] = {
        str((t.get("function") or {}).get("name") or ""): (t.get("function") or {})
        for t in tools
        if str((t.get("function") or {}).get("name") or "")
    }
    violations: list[str] = []

    if structured_call_count != 1:
        violations.append(f"SINGLE_CALL_VIOLATION: expected 1 structured call, got {structured_call_count}")

    if not tool_name or tool_name not in schema_by_name:
        violations.append(f"TOOL_ENUM_VIOLATION: '{tool_name}' not in safe BNF allowlist")
    else:
        fn = schema_by_name[tool_name]
        params = fn.get("parameters") or {}
        req_keys = list(params.get("required") or [])
        allowed_keys = set((params.get("properties") or {}).keys())
        for rk in req_keys:
            val = tool_args.get(rk)
            if val is None or not str(val).strip():
                violations.append(f"MISSING_REQUIRED_ARG: '{rk}' for {tool_name}")
            elif _UNESCAPED_CTRL_RE.search(str(val)):
                violations.append(f"CONTROL_CHAR_ARG: '{rk}' contains control bytes")
        extra_keys = sorted(set(tool_args.keys()) - allowed_keys)
        if extra_keys:
            violations.append(f"UNDECLARED_ARG_KEYS: {extra_keys}")

    if _EXTRA_CALL_RE.search(raw_content or ""):
        violations.append("F10_TRAILING_CALL_SPILLOVER: raw content contains spilled call:<tool>{...}")
    if "<start_function_call>" in (raw_content or "") or "<end_function_call>" in (raw_content or ""):
        violations.append("UNCLOSED_BLOCK_DELIMITER: raw content leaked function-call control tags")

    gbnf = compile_gem_gbnf(tools)
    return {
        "contract": BNF_CONTRACT,
        "bnf_valid": len(violations) == 0,
        "violation_count": len(violations),
        "violations": violations,
        "grammar_sha384": canonical_sha384({"gbnf": gbnf})[:32],
    }
