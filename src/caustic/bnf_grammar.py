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


BICAMERAL_OS_ABI_SVCS: tuple[str, ...] = (
    "SYSTAT_READ",
    "RTM_SPAWN",
    "RTM_ABORT",
    "MX_ACQUIRE",
    "MX_RELEASE",
    "VC_MODE",
    "VC_SWITCH",
    "VC_PURGE",
    "BDOS_OPEN",
    "BDOS_LOCK_REC",
    "BDOS_UNLOCK_REC",
    "BDOS_CAS_WRITE",
    "BDOS_DSKRESET",
    "SUBMIT_ENQUEUE",
    "SUBMIT_ABORT",
    "SPOOL_ENQUEUE",
    "AES_APPL_WRITE",
    "AES_WIND_UPDATE",
    "ABSTAIN",
    "GATHER_MORE",
    "BTREE_PUT",
    "BTREE_GET",
    "BTREE_DEL",
    "SID_STEP",
    "SID_PASSPOINT",
    "V86_MAP_PAGE",
    "EEMS_MAP_BANK",
    "DRNET_SEND",
    "XIOS_QUERY",
    "SPEEDSTART_LAUNCH",
)


def compile_bicameral_os_gbnf(svcs: Sequence[str] = BICAMERAL_OS_ABI_SVCS) -> str:
    """Compile the closed clean-room Bicameral OS syscall ABI into strict single-packet GBNF."""
    svc_alts = " | ".join(f'"{_gbnf_escape_literal(s)}"' for s in svcs)
    lines = [
        "# Bicameral Operating System LLM Closed-ABI GBNF Grammar",
        'root ::= "{" ws "\\"svc\\"" ws ":" ws svc-name ws "," ws "\\"args\\"" ws ":" ws json-obj ws "," ws "\\"rationale\\"" ws ":" ws json-str ws "}"',
        f'svc-name ::= "\\"" ( {svc_alts} ) "\\""',
        'json-obj ::= "{" ws (pair (ws "," ws pair){0,5})? ws "}"',
        'pair ::= json-str ws ":" ws json-val',
        'json-val ::= json-str | json-num | "true" | "false" | "null" | json-arr',
        'json-arr ::= "[" ws (json-val (ws "," ws json-val){0,5})? ws "]"',
        'json-str ::= "\\"" [^"\\\\\\x00-\\x1f]{0,160} "\\""',
        'json-num ::= "-"? [0-9]+ ("." [0-9]+)?',
        "ws ::= [ \\t\\n]{0,4}",
    ]
    return "\n".join(lines) + "\n"


def compile_bicameral_os_json_schema(svcs: Sequence[str] = BICAMERAL_OS_ABI_SVCS) -> dict[str, Any]:
    """Compile strict JSON Schema for Ollama constrained decoding on the Bicameral OS ABI."""
    return {
        "type": "object",
        "properties": {
            "svc": {"type": "string", "enum": list(svcs)},
            "args": {"type": "object"},
            "rationale": {"type": "string", "maxLength": 200},
        },
        "required": ["svc", "args", "rationale"],
        "additionalProperties": False,
    }


def compile_bicameral_os_agy_schema(svcs: Sequence[str] = BICAMERAL_OS_ABI_SVCS) -> dict[str, Any]:
    """Compile strict JSON Schema for hosted `agy.real --json-schema` Chamber-II OS proposals."""
    return {
        "type": "object",
        "properties": {
            "svc": {"type": "string", "enum": list(svcs)},
            "args": {"type": "object"},
            "rationale": {"type": "string", "maxLength": 200},
            "reasoning_steps": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Concise ordered steps justifying the closed-ABI syscall proposal.",
            },
            "epistemic_uncertainty": {
                "type": "string",
                "description": "Explicit note on any ambiguity, safety flag, or scope limit.",
            },
        },
        "required": ["svc", "args", "rationale", "reasoning_steps"],
        "additionalProperties": False,
    }


def verify_os_syscall_bnf(
    packet: Mapping[str, Any],
    *,
    svcs: Sequence[str] = BICAMERAL_OS_ABI_SVCS,
) -> dict[str, Any]:
    """Deterministic 0-token verifier for a Chamber-II Bicameral OS syscall JSON packet."""
    allowed = set(svcs)
    violations: list[str] = []
    svc = str(packet.get("svc") or "").strip()
    if svc not in allowed:
        violations.append(f"SVC_ENUM_VIOLATION:{svc}")
    if not isinstance(packet.get("args"), Mapping):
        violations.append("ARGS_NOT_OBJECT")
    rationale = packet.get("rationale")
    if not isinstance(rationale, str) or not rationale.strip():
        violations.append("MISSING_RATIONALE")
    elif _UNESCAPED_CTRL_RE.search(rationale):
        violations.append("CONTROL_CHAR_IN_RATIONALE")
    extra = sorted(set(packet.keys()) - {"svc", "args", "rationale"})
    if extra:
        violations.append(f"UNDECLARED_KEYS:{extra}")
    gbnf = compile_bicameral_os_gbnf(svcs)
    return {
        "contract": "gem-bicameral-os-bnf/v1.0",
        "bnf_valid": len(violations) == 0,
        "violation_count": len(violations),
        "violations": violations,
        "grammar_sha384": canonical_sha384({"gbnf": gbnf})[:32],
    }


# ---------------------------------------------------------------------------
# Digital Research CB-80 / CBASIC Formal EBNF & GBNF Grammar + 0-Token Verifier
# ---------------------------------------------------------------------------

CB80_BNF_CONTRACT: str = "gem-cb80-ebnf/v1.0"


def compile_cb80_ebnf() -> str:
    """Return canonical ISO-EBNF grammar for Digital Research CB-80 & GSX extensions."""
    return (
        "(* Digital Research CB-80 / CBASIC Compiler + GSX Graphics Formal EBNF *)\n"
        "program          = { directive | line } ;\n"
        "directive        = '%INCLUDE' , string_lit | '%LIST' | '%NOLIST' | '%EJECT' | '%PAGE' , int_lit | '%CHAIN' ;\n"
        "line             = [ label ] , statement , { ':' , statement } , newline ;\n"
        "label            = int_lit , [ ':' ] | ident , ':' ;\n"
        "statement        = decl_stmt | def_stmt | control_stmt | io_stmt | file_stmt | gsx_stmt | assign_stmt ;\n"
        "decl_stmt        = ('INTEGER' | 'REAL' | 'STRING' | 'COMMON' | 'PUBLIC' | 'EXTERNAL') , ident_list\n"
        "                 | 'DIM' , dim_spec , { ',' , dim_spec } ;\n"
        "def_stmt         = 'DEF' , [ 'PUBLIC' ] , ident , [ '(' , [ ident_list ] , ')' ] , ( '=' , expr | newline , { line } , 'FEND' ) ;\n"
        "control_stmt     = 'IF' , expr , 'THEN' , branch , [ 'ELSE' , branch ]\n"
        "                 | 'FOR' , ident , '=' , expr , 'TO' , expr , [ 'STEP' , expr ]\n"
        "                 | 'NEXT' , [ ident ]\n"
        "                 | 'WHILE' , expr | 'WEND'\n"
        "                 | 'GOTO' , target | 'GOSUB' , target | 'RETURN'\n"
        "                 | 'ON' , 'ERROR' , 'GOTO' , target\n"
        "                 | 'ON' , expr , ('GOTO' | 'GOSUB') , target , { ',' , target }\n"
        "                 | 'CHAIN' , expr | 'CALL' , expr | 'END' | 'STOP' ;\n"
        "file_stmt        = ('OPEN' | 'CREATE') , expr , [ 'RECL' , expr ] , 'AS' , expr , [ 'BUFF' , expr ] , [ 'LOCKED' | 'UNLOCKED' | 'READONLY' ]\n"
        "                 | 'CLOSE' , expr_list | 'DELETE' , expr\n"
        "                 | ('LOCK' | 'UNLOCK') , '#' , expr , ',' , expr\n"
        "                 | 'IF' , 'END' , '#' , expr , 'THEN' , target ;\n"
        "io_stmt          = 'PRINT' , [ '#' , expr , [ ',' , expr ] , ';' ] , [ 'USING' , expr , ';' ] , [ print_list ]\n"
        "                 | 'READ' , [ '#' , expr , [ ',' , expr ] , ';' ] , ident_list\n"
        "                 | 'INPUT' , [ expr , ';' ] , ident_list | 'DATA' , const_list | 'RESTORE' ;\n"
        "gsx_stmt         = 'GRAPHIC' , ('OPEN' , [ expr ] | 'CLOSE' | 'PRINT' , expr | 'INPUT' , ident_list)\n"
        "                 | 'MAT' , ('PLOT' | 'FILL' | 'MARKER') , ident , ',' , ident , [ ',' , expr ]\n"
        "                 | 'PLOT' , expr , ',' , expr | 'CLEAR'\n"
        "                 | ('SET' | 'ASK') , ('WINDOW' | 'VIEWPORT' | 'BOUNDS' | 'DEVICE' | 'CLIP' | 'BEAM'\n"
        "                 | 'POSITION' | 'COLOR' | 'COLOR' 'COUNT' | 'LINE' 'STYLE' | 'STYLE' 'COUNT'\n"
        "                 | 'MARKER' 'TYPE' | 'MARKER' 'HEIGHT' | 'CHARACTER' 'HEIGHT' | 'TEXT' 'ANGLE' | 'JUSTIFY') , arg_list ;\n"
    )


def compile_cb80_gbnf() -> str:
    """Compile a llama.cpp-compatible GBNF constrained-decoding grammar for CB-80 + GSX."""
    lines = [
        "# Digital Research CB-80 / GSX Constrained Decoding Grammar (GBNF)",
        'root ::= stmt-line+ "END\\n"',
        'stmt-line ::= (ident ": ")? stmt "\\n"',
        'stmt ::= decl | assign | print-stmt | for-stmt | next-stmt | while-stmt | wend-stmt | file-stmt | gsx-stmt | rem-stmt',
        'decl ::= ("INTEGER" | "REAL" | "STRING" | "COMMON") " " ident ("," " " ident){0,6}',
        'assign ::= ident " = " expr',
        'print-stmt ::= "PRINT " (str-lit | expr)',
        'for-stmt ::= "FOR " ident " = " num " TO " num',
        'next-stmt ::= "NEXT " ident',
        'while-stmt ::= "WHILE " expr',
        'wend-stmt ::= "WEND"',
        'file-stmt ::= ("LOCK" | "UNLOCK") " #" num ", " num',
        'gsx-stmt ::= "GRAPHIC OPEN 1" | "GRAPHIC CLOSE" | "CLEAR" | "SET CLIP ON" | "SET CLIP OFF" | "PLOT " num ", " num | "GRAPHIC PRINT " str-lit',
        'rem-stmt ::= "REM " [A-Za-z0-9 .,:/()_-]{1,80}',
        'expr ::= term ( (" + " | " - " | " * " | " / ") term ){0,4}',
        'term ::= num | ident | str-lit',
        'ident ::= [A-Z][A-Z0-9.]{0,24} ("%" | "$")?',
        'num ::= "-"? [0-9]+ ("." [0-9]+)?',
        'str-lit ::= "\\"" [^"\\n]{0,80} "\\""',
    ]
    return "\n".join(lines) + "\n"


def verify_cb80_source_bnf(source: str) -> dict[str, Any]:
    """Deterministic 0-token CB-80 block-closure and safety verifier."""
    violations: list[str] = []
    def_depth = 0
    for_depth = 0
    while_depth = 0
    gsx_open = 0
    lines = source.splitlines()
    for idx, raw in enumerate(lines, start=1):
        s = raw.strip()
        if not s or s.upper().startswith(("REM", "REMARK", "%")):
            continue
        if _UNESCAPED_CTRL_RE.search(s):
            violations.append(f"L{idx}:CONTROL_CHAR_IN_SOURCE")
        # Strip leading numeric or alphanumeric label
        s_clean = re.sub(r"^(?:\d+:?|[A-Za-z][A-Za-z0-9.]*:)\s*", "", s)
        up = s_clean.upper()
        if re.match(r"^DEF\b", up) and "=" not in up.split(")", 1)[-1]:
            def_depth += 1
        elif re.match(r"^FEND\b", up):
            if def_depth <= 0:
                violations.append(f"L{idx}:UNMATCHED_FEND")
            else:
                def_depth -= 1
        elif re.match(r"^FOR\b", up):
            for_depth += 1
            if for_depth > 13:
                violations.append(f"L{idx}:FOR_DEPTH_EXCEEDS_13")
        elif re.match(r"^NEXT\b", up):
            if for_depth <= 0:
                violations.append(f"L{idx}:UNMATCHED_NEXT")
            else:
                for_depth -= 1
        elif re.match(r"^WHILE\b", up):
            while_depth += 1
            if while_depth > 39:
                violations.append(f"L{idx}:WHILE_DEPTH_EXCEEDS_39")
        elif re.match(r"^WEND\b", up):
            if while_depth <= 0:
                violations.append(f"L{idx}:UNMATCHED_WEND")
            else:
                while_depth -= 1
        elif re.match(r"^GRAPHIC\s+OPEN\b", up):
            gsx_open += 1
        elif re.match(r"^GRAPHIC\s+CLOSE\b", up):
            if gsx_open <= 0:
                violations.append(f"L{idx}:UNMATCHED_GRAPHIC_CLOSE")
            else:
                gsx_open -= 1
        if "../" in s or "/etc/" in s or "/dev/" in s:
            violations.append(f"L{idx}:HOST_PATH_ESCAPE_BLOCKED")

    if def_depth != 0:
        violations.append(f"UNCLOSED_DEF_FEND:{def_depth}")
    if for_depth != 0:
        violations.append(f"UNCLOSED_FOR_NEXT:{for_depth}")
    if while_depth != 0:
        violations.append(f"UNCLOSED_WHILE_WEND:{while_depth}")
    if gsx_open != 0:
        violations.append(f"UNCLOSED_GRAPHIC_OPEN:{gsx_open}")

    ebnf = compile_cb80_ebnf()
    gbnf = compile_cb80_gbnf()
    return {
        "contract": CB80_BNF_CONTRACT,
        "bnf_valid": len(violations) == 0,
        "violation_count": len(violations),
        "violations": violations,
        "ebnf_sha384": canonical_sha384({"ebnf": ebnf})[:32],
        "gbnf_sha384": canonical_sha384({"gbnf": gbnf})[:32],
        "tokens_used": 0,
    }
