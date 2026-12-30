"""Clean-Room GEM 1st Word Plus + MiniPaint Companion (Pillar 14: 1989 Suite).

Provides a 100% headless-testable pure-Python + PyCairo multi-window word
processor, Access Manager mail-merge engine, 0-token frontier-lab hygiene
linter, and bundled pixel sketch pad modeled on Digital Research 1st Word Plus:

  - `FirstWordBuffer`: document buffer with title, text, cursor/scroll state,
    live telemetry interpolation, and embedded figure tags (`{{graph:...}}`,
    `{{draw:...}}`, `{{scan:...}}`).
  - `FirstWordWorkspace`: enforces up to 4 simultaneous document windows
    (`MAX_WINDOWS = 4`) with side-by-side split-diff comparison
    (`diff_windows(a, b)`).
  - Access Manager Mail-Merge (`mail_merge_records(template_text, records)`):
    deterministically renders batch Markdown/text documents from record dicts
    (or `AccessManagerStore` record objects) sealed with a SHA-384 bundle receipt.
  - 0-Token Craft & Frontier-Lab Hygiene Linter (`lint_document_text(text)`):
    detects literal `U+2014` em dashes (via escape `"\\u2014"`), informal house
    slang (`Bluffing`, `Phantom Bluff`, `Safety Stop`, `GEM Dashboard`,
    `Flip Autopsy`, `Shootout`), and hype words (`revolutionary`,
    `game-changing`, `groundbreaking`, `seamlessly`) with exact line/column
    coordinates and frontier-lab replacement suggestions.
  - `MiniPaintCanvas`: `32x32` or `64x64` pixel sketch pad with `set_pixel`,
    `draw_line`, `flood_fill`, `clear`, `to_cairo_surface`, and `to_png`.
  - `GemFirstWordView`: theme-neutral GTK3 4-window editor with live lint bar,
    mail-merge trigger, and collapsible MiniPaint drawer (zero
    `background-color` and zero hardcoded surface hexes in CSS).

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass, field
import datetime
import difflib
import hashlib
import json
from pathlib import Path
import re
import struct
from typing import Any, Callable, Iterator, Mapping, Sequence
import zlib

import cairo

# ---------------------------------------------------------------------------
# Constitutional Flags & Theme-Neutral GTK3 CSS
# ---------------------------------------------------------------------------

CONSTITUTIONAL_FLAGS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

FIRST_WORD_CSS: str = """
.gem-fw-bar {
    padding: 4px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.14);
}
.gem-fw-tabs {
    padding: 3px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.10);
    background: alpha(@theme_fg_color, 0.03);
}
.gem-fw-btn {
    padding: 3px 8px;
    border-radius: 6px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 11px;
}
.gem-fw-btn:hover {
    background: alpha(@theme_fg_color, 0.11);
    border-color: alpha(@theme_fg_color, 0.30);
}
.gem-fw-btn-active {
    border-color: @theme_selected_bg_color;
    background: alpha(@theme_selected_bg_color, 0.22);
    font-weight: 700;
}
.gem-fw-lint-bar {
    padding: 4px 10px;
    border-top: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.04);
    font-size: 11px;
}
.gem-fw-paint-drawer {
    padding: 8px;
    border-left: 1px solid alpha(@theme_fg_color, 0.14);
}
.gem-fw-sec-hdr {
    font-size: 10px;
    font-weight: 700;
    opacity: 0.72;
}
"""

MAX_WINDOWS: int = 4

_FIGURE_TAG_RE = re.compile(r"\{\{\s*(graph|draw|scan)\s*:\s*([^}]+?)\s*\}\}")
_MERGE_FIELD_RE = re.compile(r"\{\{\s*([A-Za-z0-9_.-]+)\s*\}\}")
_PNG_SIG: bytes = b"\x89PNG\r\n\x1a\n"


def _sha384_bytes(data: bytes) -> str:
    return hashlib.sha384(data).hexdigest()


def _sha384_text(text: str) -> str:
    return _sha384_bytes(text.encode("utf-8"))


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _norm_rgba(rgba: tuple[int, ...] | int) -> tuple[int, int, int, int]:
    if isinstance(rgba, int):
        v = max(0, min(255, rgba))
        return (v, v, v, 255)
    vals = [max(0, min(255, int(c))) for c in rgba]
    if len(vals) == 3:
        return (vals[0], vals[1], vals[2], 255)
    if len(vals) >= 4:
        return (vals[0], vals[1], vals[2], vals[3])
    raise ValueError(f"Expected 3-tuple RGB, 4-tuple RGBA, or grayscale int; got {rgba!r}")


# ---------------------------------------------------------------------------
# 0-Token Craft & Frontier-Lab Hygiene Linter
# ---------------------------------------------------------------------------

# Note: U+2014 is encoded strictly via Python Unicode escape `"\u2014"`.
_EM_DASH_CHAR: str = "\u2014"

_SLANG_RULES: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (
        re.compile(r"\bphantom\s+bluff(?:s|ing)?\b", re.IGNORECASE),
        "Null-Input Hallucination / Sensory Hallucination",
        "Informal house slang; use frontier-lab calibration terminology.",
    ),
    (
        re.compile(r"\bconfident\s+bluff(?:s|ing)?\b", re.IGNORECASE),
        "Overconfident Error / Calibration Failure",
        "Informal house slang; use frontier-lab calibration terminology.",
    ),
    (
        re.compile(r"\bbluffing\b", re.IGNORECASE),
        "Overconfident Error / Calibration Failure",
        "Informal house slang; use frontier-lab calibration terminology.",
    ),
    (
        re.compile(r"\bsafety\s+stop\b", re.IGNORECASE),
        "Selective Abstention (ABSTAIN / DEFER)",
        "Informal house slang; use selective abstention terminology.",
    ),
    (
        re.compile(r"\bgem\s+dashboard\b", re.IGNORECASE),
        "GEM Workbench",
        "Deprecated product naming; use GEM Workbench.",
    ),
    (
        re.compile(r"\bflip\s+autopsy\b", re.IGNORECASE),
        "Cross-Family Discordance",
        "Informal house slang; use Cross-Family Discordance.",
    ),
    (
        re.compile(r"\bshootout\b", re.IGNORECASE),
        "Cross-Model Eval / Benchmark Evaluation",
        "Informal house slang; use Cross-Model Eval or Benchmark Evaluation.",
    ),
)

_HYPE_RULES: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (
        re.compile(r"\brevolutionary\b", re.IGNORECASE),
        "remove hype adjective and state the measured delta",
        "Hype superlative violates measured-confidence writing standard.",
    ),
    (
        re.compile(r"\bgame[\s-]changing\b", re.IGNORECASE),
        "remove hype phrase and state the concrete mechanism",
        "Hype superlative violates measured-confidence writing standard.",
    ),
    (
        re.compile(r"\bgroundbreaking\b", re.IGNORECASE),
        "remove hype adjective and cite empirical evidence",
        "Hype superlative violates measured-confidence writing standard.",
    ),
    (
        re.compile(r"\bseamlessly\b", re.IGNORECASE),
        "remove filler adverb and describe the integration path directly",
        "Hype buzzword violates active technical prose standard.",
    ),
)


@dataclass
class LintFinding:
    """Single 0-token craft or frontier-lab terminology finding."""

    line: int
    column: int
    category: str  # em_dash | house_slang | hype_word
    matched: str
    suggestion: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class LintReport:
    """Structured lint report supporting both attribute and dict-style access."""

    clean: bool
    violation_count: int
    em_dash_count: int
    slang_count: int
    hype_count: int
    findings: list[LintFinding] = field(default_factory=list)
    constitutional_flags: dict[str, bool] = field(default_factory=lambda: dict(CONSTITUTIONAL_FLAGS))

    def to_dict(self) -> dict[str, Any]:
        return {
            "clean": self.clean,
            "violation_count": self.violation_count,
            "em_dash_count": self.em_dash_count,
            "slang_count": self.slang_count,
            "hype_count": self.hype_count,
            "findings": [f.to_dict() for f in self.findings],
            "constitutional_flags": dict(self.constitutional_flags),
        }

    def __getitem__(self, key: str) -> Any:
        return self.to_dict()[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self.to_dict().get(key, default)


def lint_document_text(text: str) -> LintReport:
    """Run deterministic 0-token craft & frontier-lab hygiene linting on text."""
    findings: list[LintFinding] = []
    em_dash_count = 0
    slang_count = 0
    hype_count = 0

    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        # 1. Literal U+2014 em dashes
        col_search = 0
        while True:
            idx = raw_line.find(_EM_DASH_CHAR, col_search)
            if idx == -1:
                break
            em_dash_count += 1
            findings.append(
                LintFinding(
                    line=line_no,
                    column=idx + 1,
                    category="em_dash",
                    matched=_EM_DASH_CHAR,
                    suggestion=" - (ASCII hyphen, colon, or comma)",
                    message="Literal U+2014 em dash prohibited by workspace hygiene standard.",
                )
            )
            col_search = idx + 1

        # 2. Informal house slang (track matched spans so compound phrases do not double-fire)
        claimed_spans: list[tuple[int, int]] = []
        for pattern, suggestion, msg in _SLANG_RULES:
            for m in pattern.finditer(raw_line):
                s, e = m.span()
                if any(not (e <= cs or s >= ce) for cs, ce in claimed_spans):
                    continue
                claimed_spans.append((s, e))
                slang_count += 1
                findings.append(
                    LintFinding(
                        line=line_no,
                        column=s + 1,
                        category="house_slang",
                        matched=m.group(0),
                        suggestion=suggestion,
                        message=msg,
                    )
                )

        # 3. Hype words
        for pattern, suggestion, msg in _HYPE_RULES:
            for m in pattern.finditer(raw_line):
                hype_count += 1
                findings.append(
                    LintFinding(
                        line=line_no,
                        column=m.start() + 1,
                        category="hype_word",
                        matched=m.group(0),
                        suggestion=suggestion,
                        message=msg,
                    )
                )

    findings.sort(key=lambda f: (f.line, f.column, f.category))
    total = len(findings)
    return LintReport(
        clean=(total == 0),
        violation_count=total,
        em_dash_count=em_dash_count,
        slang_count=slang_count,
        hype_count=hype_count,
        findings=findings,
    )


# ---------------------------------------------------------------------------
# FirstWordBuffer & 4-Window Workspace with Split-Diff Comparison
# ---------------------------------------------------------------------------


@dataclass
class FirstWordBuffer:
    """Single GEM 1st Word Plus document buffer."""

    title: str = "Untitled.doc"
    text: str = ""
    doc_id: str = "win_1"
    cursor_line: int = 0
    cursor_col: int = 0
    scroll_y: float = 0.0
    modified: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def embedded_figures(self) -> list[dict[str, str]]:
        """Extract `{{graph:...}}`, `{{draw:...}}`, and `{{scan:...}}` tags."""
        out: list[dict[str, str]] = []
        for m in _FIGURE_TAG_RE.finditer(self.text):
            out.append({"kind": m.group(1), "ref": m.group(2).strip(), "tag": m.group(0)})
        return out

    def bind_telemetry(self, summary: Mapping[str, Any]) -> FirstWordBuffer:
        """Interpolate live GEM telemetry tokens without disturbing figure tags."""
        snap = dict(summary or {})

        def _repl(m: re.Match[str]) -> str:
            key = m.group(1)
            return str(snap[key]) if key in snap else m.group(0)

        self.text = _MERGE_FIELD_RE.sub(_repl, self.text)
        self.metadata["telemetry"] = snap
        return self

    def lint(self) -> LintReport:
        return lint_document_text(self.text)

    def sha384(self) -> str:
        return _sha384_text(self.text)

    def to_dict(self) -> dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "title": self.title,
            "text": self.text,
            "cursor_line": self.cursor_line,
            "cursor_col": self.cursor_col,
            "scroll_y": self.scroll_y,
            "modified": self.modified,
            "embedded_figures": self.embedded_figures(),
            "metadata": dict(self.metadata),
            "sha384": self.sha384(),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> FirstWordBuffer:
        return cls(
            doc_id=str(data.get("doc_id", "win_1")),
            title=str(data.get("title", "Untitled.doc")),
            text=str(data.get("text", "")),
            cursor_line=int(data.get("cursor_line", 0)),
            cursor_col=int(data.get("cursor_col", 0)),
            scroll_y=float(data.get("scroll_y", 0.0)),
            modified=bool(data.get("modified", False)),
            metadata=dict(data.get("metadata", {})),
        )


class FirstWordWorkspace:
    """GEM 1st Word Plus workspace enforcing up to 4 simultaneous windows."""

    MAX_WINDOWS: int = MAX_WINDOWS

    def __init__(self, initial_buffers: Sequence[FirstWordBuffer] | None = None) -> None:
        self.windows: list[FirstWordBuffer] = []
        self._next_seq: int = 1
        self.active_idx: int = 0
        if initial_buffers:
            for buf in initial_buffers:
                self.open_window(buf)

    def open_window(
        self,
        buf_or_title: FirstWordBuffer | str = "Untitled.doc",
        text: str = "",
    ) -> FirstWordBuffer:
        if len(self.windows) >= self.MAX_WINDOWS:
            raise ValueError(
                f"FirstWordWorkspace allows at most {self.MAX_WINDOWS} simultaneous document windows"
            )
        if isinstance(buf_or_title, FirstWordBuffer):
            buf = buf_or_title
            if not buf.doc_id or any(w.doc_id == buf.doc_id for w in self.windows):
                buf.doc_id = f"win_{self._next_seq}"
        else:
            buf = FirstWordBuffer(
                doc_id=f"win_{self._next_seq}",
                title=str(buf_or_title),
                text=str(text),
            )
        self._next_seq += 1
        self.windows.append(buf)
        self.active_idx = len(self.windows) - 1
        return buf

    def _resolve_window(self, ref: int | str | FirstWordBuffer) -> FirstWordBuffer:
        if isinstance(ref, FirstWordBuffer):
            return ref
        if isinstance(ref, int):
            return self.windows[ref]
        for w in self.windows:
            if w.doc_id == ref or w.title == ref:
                return w
        raise KeyError(f"Window {ref!r} not found in FirstWordWorkspace")

    def get_window(self, ref: int | str) -> FirstWordBuffer:
        return self._resolve_window(ref)

    def active_window(self) -> FirstWordBuffer | None:
        if 0 <= self.active_idx < len(self.windows):
            return self.windows[self.active_idx]
        return None

    def select_window(self, ref: int | str) -> FirstWordBuffer:
        target = self._resolve_window(ref)
        self.active_idx = self.windows.index(target)
        return target

    def close_window(self, ref: int | str) -> FirstWordBuffer:
        target = self._resolve_window(ref)
        idx = self.windows.index(target)
        removed = self.windows.pop(idx)
        self.active_idx = max(0, min(self.active_idx, len(self.windows) - 1))
        return removed

    def diff_windows(
        self,
        a: int | str | FirstWordBuffer,
        b: int | str | FirstWordBuffer,
    ) -> dict[str, Any]:
        """Compute deterministic split-diff and unified diff between two buffers."""
        buf_a = self._resolve_window(a)
        buf_b = self._resolve_window(b)
        lines_a = buf_a.text.splitlines()
        lines_b = buf_b.text.splitlines()
        matcher = difflib.SequenceMatcher(a=lines_a, b=lines_b)

        rows: list[dict[str, Any]] = []
        added = 0
        removed = 0
        replaced = 0
        equal = 0

        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == "equal":
                for la, lb in zip(lines_a[i1:i2], lines_b[j1:j2]):
                    equal += 1
                    rows.append({"op": "equal", "left": la, "right": lb})
            elif tag == "replace":
                span = max(i2 - i1, j2 - j1)
                for k in range(span):
                    la = lines_a[i1 + k] if (i1 + k) < i2 else ""
                    lb = lines_b[j1 + k] if (j1 + k) < j2 else ""
                    replaced += 1
                    rows.append({"op": "replace", "left": la, "right": lb})
            elif tag == "delete":
                for la in lines_a[i1:i2]:
                    removed += 1
                    rows.append({"op": "delete", "left": la, "right": ""})
            elif tag == "insert":
                for lb in lines_b[j1:j2]:
                    added += 1
                    rows.append({"op": "insert", "left": "", "right": lb})

        unified = "\n".join(
            difflib.unified_diff(
                lines_a,
                lines_b,
                fromfile=buf_a.title,
                tofile=buf_b.title,
                lineterm="",
            )
        )
        return {
            "left_title": buf_a.title,
            "right_title": buf_b.title,
            "left_sha384": buf_a.sha384(),
            "right_sha384": buf_b.sha384(),
            "identical": (buf_a.text == buf_b.text),
            "counts": {
                "equal": equal,
                "added": added,
                "removed": removed,
                "replaced": replaced,
            },
            "rows": rows,
            "unified_diff": unified,
            "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
        }

    def export_workspace_json(self, out_path: str | Path) -> dict[str, Any]:
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema": "gem.first_word.workspace.v1",
            "saved_utc": _utc_now_iso(),
            "max_windows": self.MAX_WINDOWS,
            "active_idx": self.active_idx,
            "windows": [w.to_dict() for w in self.windows],
            "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
        }
        raw = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
        out.write_bytes(raw)
        return {
            "path": str(out),
            "format": "json",
            "bytes": len(raw),
            "sha384": _sha384_bytes(raw),
            "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
        }


# ---------------------------------------------------------------------------
# Access Manager Mail-Merge Engine
# ---------------------------------------------------------------------------


def _record_to_mapping(record: Any) -> dict[str, Any]:
    if isinstance(record, Mapping):
        return dict(record)
    if hasattr(record, "to_dict") and callable(record.to_dict):
        res = record.to_dict()
        if isinstance(res, Mapping):
            return dict(res)
    for attr in ("fields", "data", "payload"):
        val = getattr(record, attr, None)
        if isinstance(val, Mapping):
            return dict(val)
    raise TypeError(f"Unsupported mail-merge record type {type(record).__name__}")


def _lookup_record_key(rec: Mapping[str, Any], key: str) -> tuple[bool, Any]:
    if key in rec:
        return True, rec[key]
    cur: Any = rec
    for part in key.split("."):
        if isinstance(cur, Mapping) and part in cur:
            cur = cur[part]
        else:
            return False, None
    return True, cur


def mail_merge_records(
    template_text: str,
    records: Sequence[Mapping[str, Any] | Any],
    *,
    out_dir: str | Path | None = None,
    filename_field: str | None = None,
) -> dict[str, Any]:
    """Render deterministic batch Markdown/text documents from Access Manager records."""
    rendered_docs: list[dict[str, Any]] = []
    out_root = Path(out_dir) if out_dir is not None else None
    if out_root is not None:
        out_root.mkdir(parents=True, exist_ok=True)

    for idx, raw_rec in enumerate(records):
        rec = _record_to_mapping(raw_rec)

        def _repl(m: re.Match[str]) -> str:
            key = m.group(1)
            found, val = _lookup_record_key(rec, key)
            return str(val) if found else m.group(0)

        merged_text = _MERGE_FIELD_RE.sub(_repl, template_text)
        doc_sha = _sha384_text(merged_text)
        entry: dict[str, Any] = {
            "index": idx,
            "record": rec,
            "text": merged_text,
            "sha384": doc_sha,
        }
        if out_root is not None:
            stem_raw = str(rec.get(filename_field, f"record_{idx + 1:04d}")) if filename_field else f"record_{idx + 1:04d}"
            safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem_raw).strip("_") or f"record_{idx + 1:04d}"
            target = out_root / f"{safe_stem}.md"
            target.write_text(merged_text, encoding="utf-8")
            entry["path"] = str(target)
        rendered_docs.append(entry)

    bundle_manifest = [
        {"index": d["index"], "sha384": d["sha384"]} for d in rendered_docs
    ]
    bundle_sha384 = _sha384_text(
        json.dumps(
            {
                "template_sha384": _sha384_text(template_text),
                "documents": bundle_manifest,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )

    result: dict[str, Any] = {
        "schema": "gem.first_word.mail_merge.v1",
        "generated_utc": _utc_now_iso(),
        "count": len(rendered_docs),
        "template_sha384": _sha384_text(template_text),
        "bundle_sha384": bundle_sha384,
        "documents": rendered_docs,
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }
    if out_root is not None:
        receipt_path = out_root / "mail_merge_receipt.sha384.json"
        receipt_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        result["receipt_path"] = str(receipt_path)
    return result


# ---------------------------------------------------------------------------
# Document PDF & Markdown Export
# ---------------------------------------------------------------------------


def export_document_markdown(buf: FirstWordBuffer, out_path: str | Path) -> dict[str, Any]:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    raw = buf.text.encode("utf-8")
    out.write_bytes(raw)
    return {
        "path": str(out),
        "format": "md",
        "bytes": len(raw),
        "sha384": _sha384_bytes(raw),
        "lint_clean": buf.lint().clean,
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }


def export_document_pdf(buf: FirstWordBuffer, out_path: str | Path) -> dict[str, Any]:
    """Export a FirstWordBuffer to a clean PyCairo vector PDF with SHA-384 receipt."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    w, h = 612.0, 792.0
    pdf = cairo.PDFSurface(str(out), w, h)
    pdf.set_metadata(cairo.PDFMetadata.TITLE, buf.title)
    pdf.set_metadata(cairo.PDFMetadata.CREATOR, "GEM 1st Word Plus")
    cr = cairo.Context(pdf)

    def _begin_page() -> float:
        cr.set_source_rgb(1.0, 1.0, 1.0)
        cr.rectangle(0.0, 0.0, w, h)
        cr.fill()
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(14.0)
        cr.set_source_rgb(0.08, 0.09, 0.12)
        cr.move_to(54.0, 56.0)
        cr.show_text(buf.title)
        cr.set_line_width(0.8)
        cr.move_to(54.0, 66.0)
        cr.line_to(w - 54.0, 66.0)
        cr.stroke()
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(9.5)
        return 88.0

    y = _begin_page()
    for line in buf.text.splitlines() or [""]:
        if y > h - 64.0:
            pdf.show_page()
            y = _begin_page()
        cr.set_source_rgb(0.10, 0.11, 0.13)
        cr.move_to(54.0, y)
        cr.show_text(line[:94])
        y += 14.0

    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(7.5)
    cr.set_source_rgb(0.35, 0.39, 0.46)
    cr.move_to(54.0, h - 32.0)
    cr.show_text(f"GEM 1st Word Plus | advisory_only=true | sha384:{buf.sha384()[:16]}")
    pdf.show_page()
    pdf.finish()

    raw = out.read_bytes()
    return {
        "path": str(out),
        "format": "pdf",
        "bytes": len(raw),
        "sha384": _sha384_bytes(raw),
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }


# ---------------------------------------------------------------------------
# Bundled MiniPaintCanvas Companion (32x32 or 64x64 Pixel Sketch Pad)
# ---------------------------------------------------------------------------


def _encode_png_rgba(width: int, height: int, pixels: bytearray) -> bytes:
    def _chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    stride = width * 4
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        off = y * stride
        rows.extend(pixels[off : off + stride])
    idat = zlib.compress(bytes(rows), level=6)
    return _PNG_SIG + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


class MiniPaintCanvas:
    """32x32 or 64x64 pixel sketch pad bundled with GEM 1st Word Plus."""

    VALID_SIZES: tuple[int, ...] = (32, 64)

    def __init__(
        self,
        size: int = 32,
        *,
        bg_rgba: tuple[int, ...] = (255, 255, 255, 255),
    ) -> None:
        if int(size) not in self.VALID_SIZES:
            raise ValueError(
                f"MiniPaintCanvas size must be one of {self.VALID_SIZES}; got {size!r}"
            )
        self.width: int = int(size)
        self.height: int = int(size)
        self.pixels: bytearray = bytearray(self.width * self.height * 4)
        self.clear(bg_rgba)

    def clear(self, rgba: tuple[int, ...] | int = (255, 255, 255, 255)) -> None:
        r, g, b, a = _norm_rgba(rgba)
        self.pixels[:] = bytes((r, g, b, a)) * (self.width * self.height)

    def get_pixel(self, x: int, y: int) -> tuple[int, int, int, int]:
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise IndexError(f"Pixel ({x}, {y}) out of bounds for {self.width}x{self.height}")
        o = (y * self.width + x) * 4
        return (self.pixels[o], self.pixels[o + 1], self.pixels[o + 2], self.pixels[o + 3])

    def set_pixel(self, x: int, y: int, rgba: tuple[int, ...] | int) -> None:
        if not (0 <= x < self.width and 0 <= y < self.height):
            return
        r, g, b, a = _norm_rgba(rgba)
        o = (y * self.width + x) * 4
        self.pixels[o] = r
        self.pixels[o + 1] = g
        self.pixels[o + 2] = b
        self.pixels[o + 3] = a

    def draw_line(
        self,
        x0: int,
        y0: int,
        x1: int,
        y1: int,
        rgba: tuple[int, ...] | int = (17, 17, 17, 255),
    ) -> None:
        """Draw a 1px crisp integer line using Bresenham's algorithm."""
        ix0, iy0, ix1, iy1 = int(x0), int(y0), int(x1), int(y1)
        dx = abs(ix1 - ix0)
        dy = -abs(iy1 - iy0)
        sx = 1 if ix0 < ix1 else -1
        sy = 1 if iy0 < iy1 else -1
        err = dx + dy
        while True:
            self.set_pixel(ix0, iy0, rgba)
            if ix0 == ix1 and iy0 == iy1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                ix0 += sx
            if e2 <= dx:
                err += dx
                iy0 += sy

    def flood_fill(
        self,
        x: int,
        y: int,
        rgba: tuple[int, ...] | int,
    ) -> int:
        """4-connected iterative BFS flood fill; returns count of filled pixels."""
        ix, iy = int(x), int(y)
        if not (0 <= ix < self.width and 0 <= iy < self.height):
            return 0
        target = self.get_pixel(ix, iy)
        replacement = _norm_rgba(rgba)
        if target == replacement:
            return 0
        queue: deque[tuple[int, int]] = deque([(ix, iy)])
        visited: set[tuple[int, int]] = {(ix, iy)}
        filled = 0
        while queue:
            cx, cy = queue.popleft()
            if self.get_pixel(cx, cy) != target:
                continue
            self.set_pixel(cx, cy, replacement)
            filled += 1
            for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                if 0 <= nx < self.width and 0 <= ny < self.height and (nx, ny) not in visited:
                    if self.get_pixel(nx, ny) == target:
                        visited.add((nx, ny))
                        queue.append((nx, ny))
        return filled

    def to_cairo_surface(self, scale: int = 1) -> cairo.ImageSurface:
        """Render the sketch pad onto a PyCairo ImageSurface at integer pixel scale."""
        sc = max(1, int(scale))
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, self.width * sc, self.height * sc)
        cr = cairo.Context(surf)
        for y in range(self.height):
            for x in range(self.width):
                r, g, b, a = self.get_pixel(x, y)
                cr.set_source_rgba(r / 255.0, g / 255.0, b / 255.0, a / 255.0)
                cr.rectangle(x * sc, y * sc, sc, sc)
                cr.fill()
        surf.flush()
        return surf

    def to_png(self, out_path: str | Path | None = None) -> bytes:
        raw = _encode_png_rgba(self.width, self.height, self.pixels)
        if out_path is not None:
            p = Path(out_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(raw)
        return raw

    def sha384(self) -> str:
        return _sha384_bytes(self.to_png())


# ---------------------------------------------------------------------------
# Theme-Neutral GTK3 1st Word Plus + MiniPaint View (Lazy GTK Import)
# ---------------------------------------------------------------------------


def _import_gtk() -> tuple[Any, Any]:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, Gtk

    return Gtk, Gdk


class GemFirstWordView:
    """Theme-neutral GTK3 4-window document editor with live lint & MiniPaint drawer."""

    def __init__(
        self,
        workspace: FirstWordWorkspace | None = None,
        *,
        on_mail_merge: Callable[[FirstWordBuffer], Any] | None = None,
    ) -> None:
        Gtk, Gdk = _import_gtk()
        self._Gtk = Gtk
        self._Gdk = Gdk
        self._on_mail_merge = on_mail_merge
        self._workspace: FirstWordWorkspace = workspace or FirstWordWorkspace(
            [
                FirstWordBuffer(
                    doc_id="win_1",
                    title="Notes_01.md",
                    text=(
                        "# Operational Metacognition Notes\n"
                        "Measurement is distinct from belief update and action.\n"
                        "{{graph:models_accuracy}}\n"
                    ),
                )
            ]
        )
        self._paint = MiniPaintCanvas(size=32)
        self._paint_rgba: tuple[int, int, int, int] = (17, 17, 17, 255)
        self._paint_mode: str = "draw"
        self._syncing: bool = False

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._build_ui()

    def _build_ui(self) -> None:
        Gtk = self._Gtk
        Gdk = self._Gdk

        # Row 1: Action Bar
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-fw-bar")

        self.new_win_btn = Gtk.Button(label="+ Window (max 4)")
        self.new_win_btn.get_style_context().add_class("gem-fw-btn")
        self.new_win_btn.connect("clicked", lambda *_: self.add_window())
        bar.pack_start(self.new_win_btn, False, False, 0)

        self.diff_btn = Gtk.Button(label="Split Diff")
        self.diff_btn.get_style_context().add_class("gem-fw-btn")
        self.diff_btn.connect("clicked", lambda *_: self._show_diff_summary())
        bar.pack_start(self.diff_btn, False, False, 0)

        self.merge_btn = Gtk.Button(label="Mail Merge")
        self.merge_btn.get_style_context().add_class("gem-fw-btn")
        self.merge_btn.connect("clicked", lambda *_: self._trigger_mail_merge())
        bar.pack_start(self.merge_btn, False, False, 0)

        self.export_1stdoc_btn = Gtk.Button(label="Export .DOC (1stWord)")
        self.export_1stdoc_btn.get_style_context().add_class("gem-fw-btn")
        self.export_1stdoc_btn.set_tooltip_text("Export authentic 0x1F ruler GEM 1st Word Plus .DOC via caustic.gem_formats")
        self.export_1stdoc_btn.connect("clicked", lambda *_: self.export_active_1stword_doc())
        bar.pack_end(self.export_1stdoc_btn, False, False, 0)

        self.paint_toggle = Gtk.ToggleButton(label="MiniPaint Drawer")
        self.paint_toggle.get_style_context().add_class("gem-fw-btn")
        self.paint_toggle.connect("toggled", self._on_paint_drawer_toggled)
        bar.pack_end(self.paint_toggle, False, False, 0)

        self.widget.pack_start(bar, False, False, 0)

        # Row 2: 4-Window Switcher Bar
        self.tabs_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.tabs_box.get_style_context().add_class("gem-fw-tabs")
        self.widget.pack_start(self.tabs_box, False, False, 0)

        # Body: Editor + Collapsible MiniPaint Drawer
        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)

        self.text_view = Gtk.TextView()
        self.text_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.text_view.set_monospace(True)
        self.text_view.get_buffer().connect("changed", self._on_text_changed)
        sw = Gtk.ScrolledWindow()
        sw.add(self.text_view)
        body.pack_start(sw, True, True, 0)

        self.paint_drawer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.paint_drawer.set_size_request(210, -1)
        self.paint_drawer.get_style_context().add_class("gem-fw-paint-drawer")
        phdr = Gtk.Label(label="MINIPAINT (32x32)", xalign=0)
        phdr.get_style_context().add_class("gem-fw-sec-hdr")
        self.paint_drawer.pack_start(phdr, False, False, 0)

        self.paint_area = Gtk.DrawingArea()
        self.paint_area.set_size_request(192, 192)
        self.paint_area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.paint_area.connect("draw", self._on_draw_paint)
        self.paint_area.connect("button-press-event", self._on_click_paint)
        self.paint_drawer.pack_start(self.paint_area, False, False, 0)

        ptools = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        for lbl, mode in (("Pixel", "draw"), ("Fill", "fill")):
            b = Gtk.Button(label=lbl)
            b.get_style_context().add_class("gem-fw-btn")
            b.connect("clicked", lambda _b, m=mode: setattr(self, "_paint_mode", m))
            ptools.pack_start(b, True, True, 0)
        clr = Gtk.Button(label="Clear")
        clr.get_style_context().add_class("gem-fw-btn")
        clr.connect("clicked", lambda *_: (self._paint.clear(), self.paint_area.queue_draw()))
        ptools.pack_start(clr, True, True, 0)
        self.paint_drawer.pack_start(ptools, False, False, 0)
        self.paint_drawer.set_no_show_all(True)
        self.paint_drawer.hide()

        body.pack_end(self.paint_drawer, False, False, 0)
        self.widget.pack_start(body, True, True, 0)

        # Bottom Live Lint Status Bar
        self.lint_lbl = Gtk.Label(label="", xalign=0)
        self.lint_lbl.get_style_context().add_class("gem-fw-lint-bar")
        self.widget.pack_end(self.lint_lbl, False, False, 0)

        self._rebuild_tabs()
        self._load_active_buffer()

    def workspace(self) -> FirstWordWorkspace:
        return self._workspace

    def paint_canvas(self) -> MiniPaintCanvas:
        return self._paint

    def add_window(self, title: str = "", text: str = "") -> FirstWordBuffer | None:
        if len(self._workspace.windows) >= MAX_WINDOWS:
            self.lint_lbl.set_text(f"Window limit reached ({MAX_WINDOWS}/{MAX_WINDOWS}).")
            return None
        idx = len(self._workspace.windows) + 1
        buf = self._workspace.open_window(title or f"Doc_{idx:02d}.md", text=text)
        self._rebuild_tabs()
        self._load_active_buffer()
        return buf

    def _rebuild_tabs(self) -> None:
        Gtk = self._Gtk
        for child in list(self.tabs_box.get_children()):
            self.tabs_box.remove(child)
        for idx, win in enumerate(self._workspace.windows):
            b = Gtk.Button(label=f"{idx + 1}: {win.title}")
            b.get_style_context().add_class("gem-fw-btn")
            if idx == self._workspace.active_idx:
                b.get_style_context().add_class("gem-fw-btn-active")
            b.connect("clicked", lambda _b, i=idx: self._select_tab(i))
            self.tabs_box.pack_start(b, False, False, 0)
        self.tabs_box.show_all()

    def _select_tab(self, idx: int) -> None:
        self._workspace.select_window(idx)
        self._rebuild_tabs()
        self._load_active_buffer()

    def _load_active_buffer(self) -> None:
        buf = self._workspace.active_window()
        self._syncing = True
        try:
            self.text_view.get_buffer().set_text(buf.text if buf else "")
        finally:
            self._syncing = False
        self._refresh_lint_bar()

    def _on_text_changed(self, text_buf: Any) -> None:
        if self._syncing:
            return
        cur = self._workspace.active_window()
        if cur is not None:
            cur.text = text_buf.get_text(text_buf.get_start_iter(), text_buf.get_end_iter(), False)
            cur.modified = True
            self._refresh_lint_bar()

    def _refresh_lint_bar(self) -> None:
        cur = self._workspace.active_window()
        if cur is None:
            self.lint_lbl.set_text("No active window")
            return
        rep = cur.lint()
        figs = len(cur.embedded_figures())
        if rep.clean:
            self.lint_lbl.set_text(
                f"Lint CLEAN (0 violations) | Figures: {figs} | Windows: {len(self._workspace.windows)}/{MAX_WINDOWS}"
            )
        else:
            first = rep.findings[0]
            self.lint_lbl.set_text(
                f"Lint: {rep.violation_count} issue(s) | L{first.line}:C{first.column} "
                f"[{first.category}] -> {first.suggestion}"
            )

    def _show_diff_summary(self) -> None:
        if len(self._workspace.windows) < 2:
            self.lint_lbl.set_text("Open at least 2 windows to run Split Diff.")
            return
        res = self._workspace.diff_windows(0, 1)
        c = res["counts"]
        self.lint_lbl.set_text(
            f"Diff ({res['left_title']} vs {res['right_title']}): "
            f"+{c['added']} -{c['removed']} ~{c['replaced']} ={c['equal']}"
        )

    def _trigger_mail_merge(self) -> None:
        cur = self._workspace.active_window()
        if cur is not None and self._on_mail_merge is not None:
            self._on_mail_merge(cur)

    def export_active_1stword_doc(self, out_path: Path | None = None) -> dict[str, Any]:
        from .gem_formats import export_firstword_1stdoc

        buf = self._ws.active_buffer()
        dest = out_path or (Path.home() / ".local" / "share" / "gem-exports" / "first_word" / f"{buf.title.replace(' ', '_')[:24]}.DOC")
        return export_firstword_1stdoc(buf, dest)

    def _on_paint_drawer_toggled(self, btn: Any) -> None:
        if btn.get_active():
            self.paint_drawer.show_all()
        else:
            self.paint_drawer.hide()

    def _on_draw_paint(self, _w: Any, cr: cairo.Context) -> bool:
        scale = 6 if self._paint.width == 32 else 3
        surf = self._paint.to_cairo_surface(scale=scale)
        cr.set_source_surface(surf, 0.0, 0.0)
        cr.paint()
        return True

    def _on_click_paint(self, _w: Any, ev: Any) -> bool:
        scale = 6 if self._paint.width == 32 else 3
        px = int(ev.x // scale)
        py = int(ev.y // scale)
        if self._paint_mode == "fill":
            self._paint.flood_fill(px, py, self._paint_rgba)
        else:
            self._paint.set_pixel(px, py, self._paint_rgba)
        self.paint_area.queue_draw()
        return True


__all__ = [
    "CONSTITUTIONAL_FLAGS",
    "FIRST_WORD_CSS",
    "MAX_WINDOWS",
    "FirstWordBuffer",
    "FirstWordWorkspace",
    "GemFirstWordView",
    "LintFinding",
    "LintReport",
    "MiniPaintCanvas",
    "export_document_markdown",
    "export_document_pdf",
    "lint_document_text",
    "mail_merge_records",
]
