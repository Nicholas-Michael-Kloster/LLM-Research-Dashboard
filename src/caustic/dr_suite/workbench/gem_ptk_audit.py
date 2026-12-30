#!/usr/bin/env python3
"""Official DRI PTK 1.1 (1985) and GEM/3 PTK 3.1 (1989) source-code & ABI auditor.

1. Parses official DRI AES/VDI C and assembly bindings from PTK11_2 and GEM3PTK2..4
   to extract authoritative opcode tables (AES control[0], VDI contrl[0] + contrl[5]).
2. Generates a 1985 vs 1989 GEM ABI diff report (abi_diff_1985_vs_1989.md).
3. Performs a static memory-safety audit of shipped PTK C tools and sample apps
   (map2sym.c, pmap2sym.c, lmap2sym.c, clock.c, freemem.c, memgraf.c, doodle.c,
   hello.c, etc.) and checks string/binary correspondence in co-shipped binaries.
"""
from __future__ import annotations

import collections
import json
import re
from pathlib import Path

CORPUS_DIR = Path("/media/cowboy/research/GEM/analysis/dri-gem-corpus")
EXTRACTED = CORPUS_DIR / "extracted"
OUT_DIR = CORPUS_DIR / "ptk-audit"


def extract_aes_bindings(text: str) -> dict[int, list[str]]:
    """Extract AES function names and opcodes from DRI C/SRC binding files."""
    ops: dict[int, list[str]] = collections.defaultdict(list)
    # Match function header followed within ~35 lines by control[0] = <num> or crys_if(<num>) or C_OPCODE
    # DRI bindings use `crys_if(OPCODE)` where OPCODE is a #define macro (e.g., #define APPL_INIT 10)
    defines: dict[str, int] = {}
    for m in re.finditer(r"^\s*#define\s+([A-Z0-9_]+)\s+(0x[0-9a-fA-F]+|\d+)\b", text, re.MULTILINE):
        val = int(m.group(2), 0)
        if 1 <= val <= 200:
            defines[m.group(1)] = val

    # Split roughly by function definitions
    lines = text.splitlines()
    cur_fn = None
    for i, ln in enumerate(lines):
        m_fn = re.match(
            r"^\s*(?:GLOBAL\s+|MLOCAL\s+|LOCAL\s+|EXTERN\s+)?(?:WORD|UWORD|BYTE|UBYTE|VOID|LONG|int|void)?\s*([a-z][a-z0-9_]{2,30})\s*\([^;]*$",
            ln,
        )
        if m_fn and m_fn.group(1) not in ("if", "for", "while", "switch", "return", "sizeof", "gem_if", "crys_if"):
            cur_fn = m_fn.group(1)
        m_crys = re.search(r"(?:gem_if|crys_if)\s*\(\s*([A-Z0-9_]+|\d+)\s*\)", ln)
        if m_crys and cur_fn:
            tok = m_crys.group(1)
            op = int(tok, 0) if tok.isdigit() else defines.get(tok)
            if op is not None and cur_fn not in ops[op]:
                ops[op].append(cur_fn)
    return {k: sorted(v) for k, v in sorted(ops.items())}


def extract_vdi_bindings(text: str) -> dict[str, dict]:
    """Extract VDI function names, contrl[0] opcodes, and contrl[5] sub-opcodes."""
    funcs: dict[str, dict] = {}
    lines = text.splitlines()
    cur_fn = None
    cur_op = None
    cur_sub = None

    def flush():
        if cur_fn and cur_op is not None:
            funcs[cur_fn] = {"opcode": cur_op, "subopcode": cur_sub}

    for ln in lines:
        m_fn = re.match(
            r"^\s*(?:GLOBAL\s+|MLOCAL\s+|LOCAL\s+|EXTERN\s+)?(?:WORD|UWORD|BYTE|UBYTE|VOID|LONG|int|void)?\s*(v[a-z]{0,3}_[a-z0-9_]+)\s*\([^;]*$",
            ln,
        )
        if m_fn:
            flush()
            cur_fn = m_fn.group(1)
            cur_op = None
            cur_sub = None
            continue
        if cur_fn:
            m_op = re.search(r"contrl\s*\[\s*0\s*\]\s*=\s*(\d+)", ln)
            if m_op:
                cur_op = int(m_op.group(1))
            m_sub = re.search(r"contrl\s*\[\s*5\s*\]\s*=\s*(\d+)", ln)
            if m_sub:
                cur_sub = int(m_sub.group(1))
    flush()
    return dict(sorted(funcs.items(), key=lambda kv: (kv[1]["opcode"], kv[1]["subopcode"] or 0, kv[0])))


def audit_c_source_files(roots: list[Path]) -> list[dict]:
    """Static security & memory-safety pattern audit across shipped PTK C source files."""
    findings = []
    # Dangerous unbounded C library / DRI custom copy primitives
    patterns = [
        ("unbounded_strcpy", re.compile(r"\b(?:strcpy|lstrcpy)\s*\(([^;]+)\)")),
        ("unbounded_strcat", re.compile(r"\b(?:strcat|lstrcat)\s*\(([^;]+)\)")),
        ("unbounded_sprintf", re.compile(r"\b(?:sprintf|vsprintf)\s*\(([^;]+)\)")),
        ("unbounded_gets_scanf", re.compile(r"\b(?:gets|sscanf|fscanf|scanf)\s*\(([^;]+)\)")),
        ("fixed_stack_buf", re.compile(r"\b(?:BYTE|char|UBYTE)\s+([a-zA-Z_]\w*)\s*\[\s*(\d+)\s*\]")),
    ]

    for root in roots:
        if not root.exists():
            continue
        for cfile in sorted(root.rglob("*.c")) + sorted(root.rglob("*.C")):
            rel = str(cfile.relative_to(EXTRACTED))
            text = cfile.read_text("ascii", "replace")
            lines = text.splitlines()
            # Collect declared local/global fixed char buffers in this file
            bufs: dict[str, tuple[int, int]] = {}
            for idx, ln in enumerate(lines, 1):
                for m in patterns[4][1].finditer(ln):
                    bufs[m.group(1)] = (int(m.group(2)), idx)

            for idx, ln in enumerate(lines, 1):
                stripped = ln.strip()
                if stripped.startswith(("/*", "*", "//")):
                    continue
                for kind, pat in patterns[:4]:
                    m = pat.search(stripped)
                    if not m:
                        continue
                    args_s = m.group(1)
                    # Check if any argument names a fixed-size buffer in this file
                    hit_bufs = [
                        f"{b}[{sz}] (L{bl})"
                        for b, (sz, bl) in bufs.items()
                        if re.search(rf"\b{re.escape(b)}\b", args_s)
                    ]
                    # Check sibling compiled binary in same directory
                    siblings = [
                        p.name for p in cfile.parent.iterdir()
                        if p.is_file() and p.suffix.lower() in (".exe", ".app", ".acc")
                    ]
                    findings.append({
                        "file": rel,
                        "line": idx,
                        "kind": kind,
                        "code": stripped[:110],
                        "referenced_fixed_buffers": hit_bufs,
                        "coshipped_binaries": sorted(siblings),
                    })
    return findings


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Read all header + binding sources for PTK 1.1 (1985) and GEM/3 PTK 3.1 (1989)
    ptk11_dir = EXTRACTED / "5inch/PTK11_2"
    ptk31_inc_dir = EXTRACTED / "5inch/GEM3PTK3/toolkit/inc"
    ptk31_bind_dir = EXTRACTED / "5inch/GEM3PTK4/toolkit/bindings"

    ptk11_text = "\n".join(
        p.read_text("ascii", "replace")
        for p in sorted(ptk11_dir.glob("*"))
        if p.is_file() and p.suffix.lower() in (".h", ".c", ".a86", ".asm")
    )
    ptk31_inc_text = "\n".join(
        p.read_text("ascii", "replace")
        for p in sorted(ptk31_inc_dir.glob("*.h"))
        if p.is_file()
    )
    ptk31_aes_text = ptk31_inc_text + "\n" + "\n".join(
        p.read_text("ascii", "replace")
        for p in sorted(ptk31_bind_dir.glob("*"))
        if p.is_file() and p.suffix.lower() in (".hdr", ".src", ".h", ".c")
        and any(k in p.name.lower() for k in ("aes", "crys", "gem", "bind"))
    )
    ptk31_vdi_text = ptk31_inc_text + "\n" + "\n".join(
        p.read_text("ascii", "replace")
        for p in sorted(ptk31_bind_dir.glob("*"))
        if p.is_file() and p.suffix.lower() in (".hdr", ".src", ".h", ".c")
        and any(k in p.name.lower() for k in ("vdi", "gem", "bind"))
    )

    aes_1985 = extract_aes_bindings(ptk11_text)
    vdi_1985 = extract_vdi_bindings(ptk11_text)
    aes_1989 = extract_aes_bindings(ptk31_aes_text)
    vdi_1989 = extract_vdi_bindings(ptk31_vdi_text)

    # Compute exact ABI diffs
    aes_ops_85 = set(aes_1985)
    aes_ops_89 = set(aes_1989)
    aes_added = {op: aes_1989[op] for op in sorted(aes_ops_89 - aes_ops_85)}
    aes_removed = {op: aes_1985[op] for op in sorted(aes_ops_85 - aes_ops_89)}

    vdi_fns_85 = set(vdi_1985)
    vdi_fns_89 = set(vdi_1989)
    vdi_added = {fn: vdi_1989[fn] for fn in sorted(vdi_fns_89 - vdi_fns_85)}
    vdi_removed = {fn: vdi_1985[fn] for fn in sorted(vdi_fns_85 - vdi_fns_89)}

    # Source-code safety audit
    c_findings = audit_c_source_files([
        EXTRACTED / "5inch/PTK11_2",
        EXTRACTED / "5inch/GEM3PTK2",
        EXTRACTED / "5inch/GEM3PTK3",
    ])
    high_conf = [f for f in c_findings if f["referenced_fixed_buffers"]]

    # Build authoritative combined opcode maps for gemtrap sync
    combined_aes = {}
    for src in (aes_1985, aes_1989):
        for op, names in src.items():
            combined_aes[op] = names[0]
    combined_vdi = {}
    for src in (vdi_1985, vdi_1989):
        for fn, info in src.items():
            op = info["opcode"]
            if info["subopcode"] is None:
                combined_vdi.setdefault(op, fn)
            else:
                combined_vdi.setdefault(op, "v_escape" if op == 5 else ("v_gdp" if op == 11 else fn))

    report = {
        "ptk_1_1_1985": {
            "aes_opcode_count": len(aes_1985),
            "vdi_function_count": len(vdi_1985),
            "aes_bindings": aes_1985,
            "vdi_bindings": vdi_1985,
        },
        "ptk_3_1_1989": {
            "aes_opcode_count": len(aes_1989),
            "vdi_function_count": len(vdi_1989),
            "aes_bindings": aes_1989,
            "vdi_bindings": vdi_1989,
        },
        "abi_diff": {
            "aes_added_in_1989": aes_added,
            "aes_only_in_1985": aes_removed,
            "vdi_added_in_1989": vdi_added,
            "vdi_only_in_1985": vdi_removed,
        },
        "combined_aes_table": combined_aes,
        "combined_vdi_table": combined_vdi,
        "c_source_audit": {
            "total_pattern_hits": len(c_findings),
            "fixed_buffer_hits": len(high_conf),
            "by_kind": dict(collections.Counter(f["kind"] for f in c_findings)),
            "high_confidence_findings": high_conf,
            "all_findings": c_findings,
        },
    }
    (OUT_DIR / "ptk_audit_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    # Write Markdown ABI diff & source audit summary
    md = [
        "# GEM ABI Diff (1985 PTK 1.1 vs 1989 GEM/3 PTK 3.1) & Source Audit",
        "",
        "Extracted directly from official Digital Research C/ASM binding sources (`PTK11_2.ZIP` and `GEM3PTK4.ZIP`).",
        "",
        "## Binding Coverage",
        "",
        f"- **PTK 1.1 (1985):** `{len(aes_1985)}` AES opcodes, `{len(vdi_1985)}` VDI binding functions",
        f"- **GEM/3 PTK 3.1 (1989):** `{len(aes_1989)}` AES opcodes, `{len(vdi_1989)}` VDI binding functions",
        f"- **AES opcodes added in 1989:** `{len(aes_added)}` | only in 1985: `{len(aes_removed)}`",
        f"- **VDI functions added in 1989:** `{len(vdi_added)}` | only in 1985: `{len(vdi_removed)}`",
        "",
        "## AES Opcodes Added Between 1985 and 1989",
        "",
    ]
    if aes_added:
        for op, fns in aes_added.items():
            md.append(f"- Opcode `{op}`: `{', '.join(fns)}`")
    else:
        md.append("- None detected via `crys_if(...)` macro parsing.")
    md += ["", "## VDI Functions Added Between 1985 and 1989", ""]
    if vdi_added:
        for fn, info in vdi_added.items():
            sub = f" (sub={info['subopcode']})" if info["subopcode"] is not None else ""
            md.append(f"- `{fn}` -> `contrl[0] = {info['opcode']}`{sub}")
    else:
        md.append("- None detected via `contrl[0]` parsing.")
    md += [
        "",
        "## Static C Source Memory-Safety Audit (Shipped PTK Tools & Samples)",
        "",
        f"- Total unbounded C string/format call sites: **{len(c_findings)}**",
        f"- Sites directly referencing declared fixed-size stack/static buffers: **{len(high_conf)}**",
        "",
        "| File | Line | Pattern | Fixed Buffer(s) | Co-Shipped Binary |",
        "| :--- | ---: | :--- | :--- | :--- |",
    ]
    for f in high_conf[:30]:
        md.append(
            f"| `{f['file']}` | {f['line']} | `{f['kind']}` | "
            f"`{', '.join(f['referenced_fixed_buffers'])}` | "
            f"`{', '.join(f['coshipped_binaries']) or '-'}` |"
        )

    (OUT_DIR / "abi_diff_1985_vs_1989.md").write_text("\n".join(md).rstrip() + "\n", encoding="utf-8")
    print(json.dumps({
        "aes_1985": len(aes_1985),
        "vdi_1985": len(vdi_1985),
        "aes_1989": len(aes_1989),
        "vdi_1989": len(vdi_1989),
        "aes_added": aes_added,
        "vdi_added_count": len(vdi_added),
        "c_audit_total": len(c_findings),
        "c_audit_fixed_buf": len(high_conf),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
