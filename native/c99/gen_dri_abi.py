#!/usr/bin/env python3
"""Zero-dependency single-source YAML -> C99 + Python ABI generator for dri_kernel.

Clean-room synthesis inspired by CERN FELIX/Wupper regmap codegen (`wuppercodegen`):
- Validates all 7 non-clinical constitutional invariants at build time.
- Validates strict bitfield monotonicity (`hi >= lo`), 32-bit bounds (`0 <= lo <= hi <= 31`),
  and zero bitfield overlap per register (catching HCC bit-26-style collisions).
- Validates zero duplicate error codes or enum values.
- Emits deterministic C99 header (`dri_kernel_abi.h`) and Python mirror (`dri_abi_generated.py`)
  pinned to the SHA-256 digest of `dri_abi.yaml`.
- Supports `--check` CI drift verification, `--diff <old.yaml>` breaking-change auditing,
  and `--self-test` negative validation proofs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

CONSTITUTIONAL_REQUIRED: dict[str, int] = {
    "DRI_ADVISORY_ONLY": 1,
    "DRI_CLINICAL_ACTION_AUTHORIZED": 0,
    "DRI_CURE_CLAIM": 0,
    "DRI_WET_LAB_REQUIRED": 1,
    "DRI_SENTIENCE_CLAIMED": 0,
    "DRI_CLONE_CLAIMED": 0,
    "DRI_L5_AGI_QUALIFIED": 0,
}


def _parse_scalar(raw: str) -> Any:
    s = raw.strip()
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        return s[1:-1]
    if s.lower().startswith("0x"):
        return int(s, 16)
    try:
        return int(s, 10)
    except ValueError:
        return s


def parse_simple_yaml(text: str) -> dict[str, Any]:
    """Pure-stdlib parser for deterministic 3-level key/value ABI YAML manifests."""
    root: dict[str, Any] = {}
    stack: list[tuple[int, dict[str, Any]]] = [(-1, root)]

    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        # Strip inline comments outside quotes
        in_sq = False
        in_dq = False
        cleaned_chars: list[str] = []
        for ch in raw_line:
            if ch == "'" and not in_dq:
                in_sq = not in_sq
            elif ch == '"' and not in_sq:
                in_dq = not in_dq
            elif ch == "#" and not in_sq and not in_dq:
                break
            cleaned_chars.append(ch)
        line = "".join(cleaned_chars).rstrip()
        if not line.strip():
            continue

        indent = len(line) - len(line.lstrip(" "))
        if "\t" in line[:indent]:
            raise ValueError(f"Line {lineno}: tabs are forbidden in YAML indentation")
        if ":" not in line:
            raise ValueError(f"Line {lineno}: expected 'key: value', got {line!r}")

        key, rest = line.strip().split(":", 1)
        key = key.strip()
        rest = rest.strip()

        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]

        if key in parent:
            raise ValueError(f"Line {lineno}: duplicate YAML key {key!r}")

        if rest == "":
            child: dict[str, Any] = {}
            parent[key] = child
            stack.append((indent, child))
        else:
            parent[key] = _parse_scalar(rest)

    return root


def _parse_bit_range(spec: str, reg_name: str, field_name: str) -> tuple[int, int]:
    if not isinstance(spec, str) or ":" not in spec:
        raise ValueError(f"{reg_name}.{field_name}: invalid bit range {spec!r} (expected 'hi:lo')")
    parts = spec.split(":")
    if len(parts) != 2:
        raise ValueError(f"{reg_name}.{field_name}: invalid bit range {spec!r}")
    hi = int(parts[0].strip(), 10)
    lo = int(parts[1].strip(), 10)
    if hi < lo:
        raise ValueError(
            f"{reg_name}.{field_name}: non-monotonic bit range {hi}:{lo} (hi must be >= lo)"
        )
    if lo < 0 or hi > 31:
        raise ValueError(
            f"{reg_name}.{field_name}: bit range {hi}:{lo} out of 32-bit register bounds [0..31]"
        )
    return hi, lo


def validate_manifest(data: dict[str, Any]) -> list[str]:
    """Validate ABI manifest; returns list of errors (empty list == valid)."""
    errors: list[str] = []

    for section in ("abi_version", "constitutional", "limits", "errors", "enums", "registers"):
        if section not in data:
            errors.append(f"Missing required top-level section: {section}")
    if errors:
        return errors

    # 1. Constitutional invariants (hard build gate)
    const_map = data["constitutional"]
    for k, expected in CONSTITUTIONAL_REQUIRED.items():
        if k not in const_map:
            errors.append(f"Missing constitutional invariant: {k}")
        elif const_map[k] != expected:
            errors.append(
                f"Constitutional invariant violation: {k}={const_map[k]!r} (expected {expected})"
            )

    # 2. Limits must be non-negative integers
    for k, v in data["limits"].items():
        if not isinstance(v, int) or v < 0:
            errors.append(f"Limit {k} must be a non-negative integer, got {v!r}")

    # 3. Error codes must be unique integers (DRI_OK == 0, errors < 0)
    seen_err_vals: dict[int, str] = {}
    for k, v in data["errors"].items():
        if not isinstance(v, int):
            errors.append(f"Error code {k} must be int, got {v!r}")
            continue
        if v in seen_err_vals:
            errors.append(f"Duplicate error value {v}: {seen_err_vals[v]} and {k}")
        seen_err_vals[v] = k
        if k == "DRI_OK" and v != 0:
            errors.append(f"DRI_OK must equal 0, got {v}")
        if k != "DRI_OK" and v >= 0:
            errors.append(f"Error code {k} must be negative, got {v}")

    # 4. Enums: unique integer values within each enum; lock hierarchy strictly ascending
    for enum_name, members in data["enums"].items():
        seen_vals: dict[int, str] = {}
        for m_name, m_val in members.items():
            if not isinstance(m_val, int) or m_val < 0:
                errors.append(f"Enum {enum_name}.{m_name} must be non-negative int, got {m_val!r}")
                continue
            if m_val in seen_vals:
                errors.append(
                    f"Duplicate enum value {m_val} in {enum_name}: {seen_vals[m_val]} and {m_name}"
                )
            seen_vals[m_val] = m_name

    lock_enum = data["enums"].get("dri_lock_level_t", {})
    expected_lock_order = [
        ("DRI_LOCK_NONE", 0),
        ("DRI_LOCK_CLI", 1),
        ("DRI_LOCK_QUEUE", 2),
        ("DRI_LOCK_MEM", 3),
        ("DRI_LOCK_THREAD", 4),
    ]
    for name, val in expected_lock_order:
        if lock_enum.get(name) != val:
            errors.append(f"Lock hierarchy invariant violated: {name} must equal {val}")

    # 5. Register bitfields: strict monotonicity, [0..31] bounds, and zero bit collisions
    for reg_name, fields in data["registers"].items():
        claimed_bits: dict[int, str] = {}
        for f_name, f_spec in fields.items():
            try:
                hi, lo = _parse_bit_range(f_spec, reg_name, f_name)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            for bit in range(lo, hi + 1):
                if bit in claimed_bits:
                    errors.append(
                        f"Bitfield collision in {reg_name} at bit {bit}: "
                        f"{claimed_bits[bit]} overlaps {f_name}"
                    )
                else:
                    claimed_bits[bit] = f_name

    return errors


def diff_manifests(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """Detect breaking ABI regressions between old and new manifests."""
    breaking: list[str] = []

    for section in ("constitutional", "limits", "errors"):
        old_sec = old.get(section, {})
        new_sec = new.get(section, {})
        for k, old_v in old_sec.items():
            if k not in new_sec:
                breaking.append(f"REMOVED {section}.{k} (was {old_v})")
            elif new_sec[k] != old_v:
                breaking.append(f"CHANGED {section}.{k}: {old_v} -> {new_sec[k]}")

    for enum_name, old_members in old.get("enums", {}).items():
        new_members = new.get("enums", {}).get(enum_name)
        if new_members is None:
            breaking.append(f"REMOVED enum {enum_name}")
            continue
        for m_name, old_v in old_members.items():
            if m_name not in new_members:
                breaking.append(f"REMOVED enum member {enum_name}.{m_name} (was {old_v})")
            elif new_members[m_name] != old_v:
                breaking.append(
                    f"CHANGED enum member {enum_name}.{m_name}: {old_v} -> {new_members[m_name]}"
                )

    for reg_name, old_fields in old.get("registers", {}).items():
        new_fields = new.get("registers", {}).get(reg_name)
        if new_fields is None:
            breaking.append(f"REMOVED register {reg_name}")
            continue
        for f_name, old_spec in old_fields.items():
            if f_name not in new_fields:
                breaking.append(f"REMOVED bitfield {reg_name}.{f_name} (was {old_spec})")
            elif new_fields[f_name] != old_spec:
                breaking.append(
                    f"CHANGED bitfield {reg_name}.{f_name}: {old_spec} -> {new_fields[f_name]}"
                )

    return breaking


def render_c_header(data: dict[str, Any], yaml_sha256: str) -> str:
    lines: list[str] = [
        "/* AUTO-GENERATED FILE - DO NOT EDIT DIRECTLY.",
        " * Source: dri_abi.yaml",
        f" * Source SHA-256: {yaml_sha256}",
        f" * ABI Version: {data['abi_version']}",
        " * Generator: gen_dri_abi.py (zero-dependency single-source ABI codegen)",
        " */",
        "#ifndef ZOE_DRI_KERNEL_ABI_H",
        "#define ZOE_DRI_KERNEL_ABI_H",
        "",
        "#include <stdint.h>",
        "",
        f'#define DRI_ABI_VERSION_STR "{data["abi_version"]}"',
        f'#define DRI_ABI_SOURCE_SHA256 "{yaml_sha256}"',
        "",
        "/* Constitutional invariants (non-clinical computational research). */",
    ]
    for k, v in data["constitutional"].items():
        lines.append(f"#define {k} {v}")

    lines.append("")
    lines.append("/* Zero-heap fixed capacity limits & cache-line geometry. */")
    for k, v in data["limits"].items():
        if v >= 0x10000:
            lines.append(f"#define {k} 0x{v:08X}u")
        else:
            lines.append(f"#define {k} {v}u")

    lines.append("")
    lines.append("/* Error codes (0 = OK, negative = error). */")
    for k, v in data["errors"].items():
        lines.append(f"#define {k} ({v})")

    lines.append("")
    lines.append("/* Enumerated constants (mirrored identically in Python). */")
    for enum_name, members in data["enums"].items():
        lines.append(f"/* {enum_name} */")
        for m_name, m_val in members.items():
            lines.append(f"#define {m_name}_VAL ({m_val}u)")

    lines.append("")
    lines.append("/* Register bitfield shifts and masks (overlap-checked at build time). */")
    for reg_name, fields in data["registers"].items():
        lines.append(f"/* Register: {reg_name} */")
        for f_name, f_spec in fields.items():
            hi, lo = _parse_bit_range(f_spec, reg_name, f_name)
            width = hi - lo + 1
            raw_mask = ((1 << width) - 1) << lo
            prefix = f"{reg_name}_{f_name}"
            lines.append(f"#define {prefix}_SHIFT ({lo}u)")
            lines.append(f"#define {prefix}_WIDTH ({width}u)")
            lines.append(f"#define {prefix}_MASK  (0x{raw_mask:08X}u)")

    lines.append("")
    lines.append("#endif /* ZOE_DRI_KERNEL_ABI_H */")
    lines.append("")
    return "\n".join(lines)


def render_python_mirror(data: dict[str, Any], yaml_sha256: str) -> str:
    lines: list[str] = [
        '"""AUTO-GENERATED FILE - DO NOT EDIT DIRECTLY.',
        "",
        f"Source: dri_abi.yaml (SHA-256: {yaml_sha256})",
        f"ABI Version: {data['abi_version']}",
        'Generator: gen_dri_abi.py (zero-dependency single-source ABI codegen)',
        '"""',
        "",
        "from enum import IntEnum",
        "",
        f'DRI_ABI_VERSION_STR = "{data["abi_version"]}"',
        f'DRI_ABI_SOURCE_SHA256 = "{yaml_sha256}"',
        "",
        "# Constitutional invariants (non-clinical computational research)",
    ]
    for k, v in data["constitutional"].items():
        lines.append(f"{k} = {v}")

    lines.append("")
    lines.append("# Zero-heap fixed capacity limits & cache-line geometry")
    for k, v in data["limits"].items():
        if v >= 0x10000:
            lines.append(f"{k} = 0x{v:08X}")
        else:
            lines.append(f"{k} = {v}")

    lines.append("")
    lines.append("# Error codes (0 = OK, negative = error)")
    for k, v in data["errors"].items():
        lines.append(f"{k} = {v}")

    lines.append("")
    lines.append("# Enumerations")
    for enum_name, members in data["enums"].items():
        cls_name = "".join(part.capitalize() for part in enum_name.removesuffix("_t").split("_"))
        lines.append("")
        lines.append(f"class {cls_name}(IntEnum):")
        for m_name, m_val in members.items():
            lines.append(f"    {m_name} = {m_val}")

    lines.append("")
    lines.append("# Register bitfield shifts, widths, and masks")
    for reg_name, fields in data["registers"].items():
        for f_name, f_spec in fields.items():
            hi, lo = _parse_bit_range(f_spec, reg_name, f_name)
            width = hi - lo + 1
            raw_mask = ((1 << width) - 1) << lo
            prefix = f"{reg_name}_{f_name}"
            lines.append(f"{prefix}_SHIFT = {lo}")
            lines.append(f"{prefix}_WIDTH = {width}")
            lines.append(f"{prefix}_MASK = 0x{raw_mask:08X}")

    lines.append("")
    return "\n".join(lines)


def render_sv_package(data: dict[str, Any], yaml_sha256: str) -> str:
    """Emit deterministic IEEE 1800-2017 SystemVerilog package pinned to dri_abi.yaml SHA-256."""
    lines: list[str] = [
        "// AUTO-GENERATED FILE - DO NOT EDIT DIRECTLY.",
        "// Source: dri_abi.yaml",
        f"// Source SHA-256: {yaml_sha256}",
        f"// ABI Version: {data['abi_version']}",
        "// Generator: gen_dri_abi.py (zero-dependency single-source ABI codegen)",
        "",
        "package gem_core47_ai_abi_pkg;",
        "",
        "  // Constitutional invariants (hard-locked non-clinical computational research)",
    ]
    for k, v in data["constitutional"].items():
        lines.append(f"  localparam logic {k} = 1'b{1 if v else 0};")

    lines.append("")
    lines.append("  // Zero-heap fixed capacity limits & geometry")
    for k, v in data["limits"].items():
        lines.append(f"  localparam int unsigned {k} = 32'h{v:08X};")

    lines.append("")
    lines.append("  // Error codes (0 = OK, negative = error)")
    for k, v in data["errors"].items():
        lines.append(f"  localparam int signed {k} = {v};")

    lines.append("")
    lines.append("  // Enumerated constants (3-way lockstep with C99 and Python)")
    for enum_name, members in data["enums"].items():
        lines.append(f"  // {enum_name}")
        for m_name, m_val in members.items():
            lines.append(f"  localparam int unsigned {m_name}_VAL = 32'd{m_val};")

    lines.append("")
    lines.append("  // Register bitfield bounds, shifts, widths, and masks (zero overlap verified)")
    for reg_name, fields in data["registers"].items():
        lines.append(f"  // Register: {reg_name}")
        for f_name, f_spec in fields.items():
            hi, lo = _parse_bit_range(f_spec, reg_name, f_name)
            width = hi - lo + 1
            raw_mask = ((1 << width) - 1) << lo
            prefix = f"{reg_name}_{f_name}"
            lines.append(f"  localparam int unsigned {prefix}_HI    = {hi};")
            lines.append(f"  localparam int unsigned {prefix}_LO    = {lo};")
            lines.append(f"  localparam int unsigned {prefix}_WIDTH = {width};")
            lines.append(f"  localparam logic [31:0] {prefix}_MASK  = 32'h{raw_mask:08X};")

    lines.append("")
    lines.append("endpackage : gem_core47_ai_abi_pkg")
    lines.append("")
    return "\n".join(lines)


def run_self_tests() -> None:
    """Negative validation tests proving collision, non-monotonic, and diff checks fail loud."""
    base = {
        "abi_version": "1.0.0",
        "constitutional": dict(CONSTITUTIONAL_REQUIRED),
        "limits": {"DRI_MAX_PROCS": 32},
        "errors": {"DRI_OK": 0, "DRI_ERR_INVALID": -1},
        "enums": {
            "dri_lock_level_t": {
                "DRI_LOCK_NONE": 0,
                "DRI_LOCK_CLI": 1,
                "DRI_LOCK_QUEUE": 2,
                "DRI_LOCK_MEM": 3,
                "DRI_LOCK_THREAD": 4,
            }
        },
        "registers": {"R0": {"A": "26:26", "B": "27:27"}},
    }
    assert validate_manifest(base) == [], "Baseline manifest should pass"

    # Negative test 1: HCC bit-26 style register collision
    colliding = json.loads(json.dumps(base))
    colliding["registers"]["R0"]["B"] = "26:26"
    errs = validate_manifest(colliding)
    assert any("collision" in e.lower() and "26" in e for e in errs), f"Missed bit-26 collision: {errs}"

    # Negative test 2: Non-monotonic bit range (lo > hi)
    swapped = json.loads(json.dumps(base))
    swapped["registers"]["R0"]["A"] = "3:7"
    errs = validate_manifest(swapped)
    assert any("non-monotonic" in e.lower() for e in errs), f"Missed non-monotonic range: {errs}"

    # Negative test 3: Constitutional weakening rejected
    weak_const = json.loads(json.dumps(base))
    weak_const["constitutional"]["DRI_CLINICAL_ACTION_AUTHORIZED"] = 1
    errs = validate_manifest(weak_const)
    assert any("constitutional" in e.lower() for e in errs), f"Missed constitutional violation: {errs}"

    # Negative test 4: Breaking-change diff detection
    mutated = json.loads(json.dumps(base))
    mutated["errors"]["DRI_ERR_INVALID"] = -99
    mutated["registers"]["R0"]["A"] = "25:25"
    breaks = diff_manifests(base, mutated)
    assert len(breaks) == 2, f"Expected 2 breaking changes, got {breaks}"


def main(argv: list[str] | None = None) -> int:
    here = Path(__file__).resolve().parent
    default_sv = here.parent / "rtl_core47_ai" / "rtl" / "gem_core47_ai_abi_pkg.sv"
    parser = argparse.ArgumentParser(description="Single-source YAML -> C99 + Python + SystemVerilog ABI generator")
    parser.add_argument("--yaml", type=Path, default=here / "dri_abi.yaml")
    parser.add_argument("--c-out", type=Path, default=here / "dri_kernel_abi.h")
    parser.add_argument("--py-out", type=Path, default=here / "dri_abi_generated.py")
    parser.add_argument("--sv-out", type=Path, default=default_sv)
    parser.add_argument("--no-sv", action="store_true", help="Skip SystemVerilog package output/check")
    parser.add_argument("--check", action="store_true", help="Verify generated files match YAML")
    parser.add_argument("--diff", type=Path, default=None, help="Check breaking changes vs old YAML")
    parser.add_argument("--self-test", action="store_true", help="Run built-in negative validator tests")
    args = parser.parse_args(argv)

    if args.self_test:
        run_self_tests()
        print("gen_dri_abi.py: self-tests PASSED (4/4 negative & baseline checks)")
        if not args.check and args.diff is None:
            return 0

    raw_bytes = args.yaml.read_bytes()
    yaml_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    manifest = parse_simple_yaml(raw_bytes.decode("utf-8"))
    errs = validate_manifest(manifest)
    if errs:
        for e in errs:
            print(f"ABI VALIDATION ERROR: {e}", file=sys.stderr)
        return 2

    if args.diff is not None:
        old_manifest = parse_simple_yaml(args.diff.read_text(encoding="utf-8"))
        breaking = diff_manifests(old_manifest, manifest)
        if breaking:
            for b in breaking:
                print(f"ABI BREAKING CHANGE: {b}", file=sys.stderr)
            return 3
        print(f"gen_dri_abi.py: 0 breaking ABI changes vs {args.diff}")

    c_text = render_c_header(manifest, yaml_sha256)
    py_text = render_python_mirror(manifest, yaml_sha256)
    sv_text = render_sv_package(manifest, yaml_sha256)

    targets: list[tuple[Path, str]] = [(args.c_out, c_text), (args.py_out, py_text)]
    if not args.no_sv:
        targets.append((args.sv_out, sv_text))

    if args.check:
        mismatches: list[str] = []
        for path, expected in targets:
            if not path.exists():
                mismatches.append(f"Missing generated file: {path}")
            elif path.read_text(encoding="utf-8") != expected:
                mismatches.append(f"Drift detected in generated file: {path}")
        if mismatches:
            for m in mismatches:
                print(f"ABI CHECK FAILED: {m}", file=sys.stderr)
            return 1
        print(f"gen_dri_abi.py: ABI CHECK OK ({len(targets)}-way, sha256={yaml_sha256[:16]}..., 0 drift)")
        return 0

    for path, content in targets:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    names = ", ".join(p.name for p, _ in targets)
    print(f"gen_dri_abi.py: generated {names} (sha256={yaml_sha256[:16]}...)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
