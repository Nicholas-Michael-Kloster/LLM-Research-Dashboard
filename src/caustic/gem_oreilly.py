"""GEM O'Reilly Dojo: Native Desktop App, gem://oreilly Portal, Zero-CDP Folio Engine,
Live Sandbox xterm.js PTY Bridge, and Certification Practice Exam Runner.

Operates strictly over GEM Browser's loopback `gem-browser-control/v1` contract and
persistent WebKit2GTK profile (`~/.local/share/caustic/gem-browser-profile`) with
zero Chrome/Brave `:9222` CDP dependency, zero cross-browser cookie scraping, zero
external CDNs, and full constitutional guardrails.
"""
from __future__ import annotations

import html as _html
from html.parser import HTMLParser
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any, Mapping

from .gem_browser_control import (
    CONSTITUTIONAL_INVARIANTS,
    GemBrowserControlClient,
)

OREILLY_APP_ID = "com.nuclide.gem.oreilly"
GEM_OREILLY_URI = "gem://oreilly"
OREILLY_ORIGIN = "https://learning.oreilly.com"
OREILLY_SIGNUP_URL = "https://www.oreilly.com/online-learning/"
OREILLY_HOME_URL = "https://learning.oreilly.com/home2/"
OREILLY_CERTS_URL = "https://learning.oreilly.com/certifications/"

FORBIDDEN_OUT_PREFIXES: tuple[Path, ...] = (
    Path("/home/cowboy/research").resolve(),
    Path("/media/cowboy/research").resolve(),
)

SANDBOX_PRESETS: dict[str, dict[str, str]] = {
    "kali": {
        "title": "Kali Linux Sandbox",
        "isbn": "9781098152192",
        "url": "https://learning.oreilly.com/interactive-lab/kali-linux-sandbox/9781098152192/",
        "summary": "Debian-based digital forensics, binwalk firmware analysis, and security tooling.",
    },
    "kubernetes": {
        "title": "Kubernetes Sandbox",
        "isbn": "9781492062820",
        "url": "https://learning.oreilly.com/scenarios/-/9781492062820/",
        "summary": "Live cluster control plane, kubectl orchestration, pods, and network policies.",
    },
    "k8s": {
        "title": "Kubernetes Sandbox",
        "isbn": "9781492062820",
        "url": "https://learning.oreilly.com/scenarios/-/9781492062820/",
        "summary": "Live cluster control plane, kubectl orchestration, pods, and network policies.",
    },
    "pytorch": {
        "title": "PyTorch Sandbox",
        "isbn": "9781098119270",
        "url": "https://learning.oreilly.com/scenarios/-/9781098119270/",
        "summary": "Interactive tensor autograd, neural module prototyping, and training loops.",
    },
    "tensorflow": {
        "title": "TensorFlow Sandbox",
        "isbn": "9781492062851",
        "url": "https://learning.oreilly.com/scenarios/-/9781492062851/",
        "summary": "Live TensorFlow and Keras graph execution environment.",
    },
    "sklearn": {
        "title": "Scikit-Learn Sandbox",
        "isbn": "9781098119294",
        "url": "https://learning.oreilly.com/scenarios/-/9781098119294/",
        "summary": "Classical ML estimators, calibration curves, and cross-validation pipelines.",
    },
}

CERT_PRESETS: dict[str, dict[str, str]] = {
    "security+": {
        "title": "CompTIA Security+ (SY0-701)",
        "guide_url": "https://learning.oreilly.com/certifications/guides/636920558217/",
        "practice_url": "https://learning.oreilly.com/certifications/9780135311332/",
    },
    "cissp": {
        "title": "Certified Information Systems Security Professional (CISSP)",
        "guide_url": "https://learning.oreilly.com/certifications/guides/0636920427896/",
        "practice_url": "https://learning.oreilly.com/certifications/guides/0636920427896/",
    },
    "aws-saa": {
        "title": "AWS Certified Solutions Architect - Associate (SAA-C03)",
        "guide_url": "https://learning.oreilly.com/certifications/guides/0636920406556/",
        "practice_url": "https://learning.oreilly.com/certifications/guides/0636920406556/",
    },
    "azure-ai": {
        "title": "Microsoft Azure AI Engineer Associate (AI-102)",
        "guide_url": "https://learning.oreilly.com/library/view/-/9781098169251/",
        "practice_url": "https://learning.oreilly.com/library/view/-/9781098169251/",
    },
    "ccna": {
        "title": "Cisco CCNA (200-301)",
        "guide_url": "https://learning.oreilly.com/certifications/guides/0636920440413/",
        "practice_url": "https://learning.oreilly.com/certifications/guides/0636920440413/",
    },
    "agentic-coding": {
        "title": "Agentic Coding Skill Plan (48 Competencies)",
        "guide_url": "https://learning.oreilly.com/skill/agentic-coding/0642572305673",
        "practice_url": "https://learning.oreilly.com/skill/agentic-coding/0642572305673",
    },
    "ai-agents": {
        "title": "AI Agents Skill Plan (59 Competencies)",
        "guide_url": "https://learning.oreilly.com/skill/ai-agents/0642572295110",
        "practice_url": "https://learning.oreilly.com/skill/ai-agents/0642572295110",
    },
    "ai-engineering": {
        "title": "AI Engineering Skill Plan (66 Competencies)",
        "guide_url": "https://learning.oreilly.com/skill/ai-engineering/0642572346362",
        "practice_url": "https://learning.oreilly.com/skill/ai-engineering/0642572346362",
    },
}


# ---------------------------------------------------------------------------
# Copyright & Output Directory Guardrail
# ---------------------------------------------------------------------------


def validate_private_out_dir(out_dir: Path | str) -> Path:
    """Refuse writing O'Reilly book captures inside any public git repository tree."""
    resolved = Path(out_dir).expanduser().resolve()
    for forbidden in FORBIDDEN_OUT_PREFIXES:
        if resolved == forbidden or forbidden in resolved.parents:
            raise ValueError(
                f"Refusing to write O'Reilly capture inside public repository tree: {resolved}. "
                "Use a private scratch or /tmp directory instead."
            )
    return resolved


# ---------------------------------------------------------------------------
# Clean HTML -> Structured Markdown Chapter Extractor
# ---------------------------------------------------------------------------


class _ChapterTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in ("script", "style", "nav", "svg", "noscript"):
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        if t == "h1":
            self._parts.append("\n# ")
        elif t == "h2":
            self._parts.append("\n## ")
        elif t == "h3":
            self._parts.append("\n### ")
        elif t in ("h4", "p", "li", "blockquote", "pre", "tr", "div"):
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style", "nav", "svg", "noscript") and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._parts.append(data)

    def text(self) -> str:
        raw = "".join(self._parts)
        raw = re.sub(r"[ \t]+", " ", raw)
        raw = re.sub(r"\n[ \t]+", "\n", raw)
        raw = re.sub(r"\n{3,}", "\n\n", raw)
        return raw.strip()


def extract_chapter_text(path: Path) -> str:
    parser = _ChapterTextExtractor()
    parser.feed(path.read_text(encoding="utf-8", errors="ignore"))
    return parser.text()


# ---------------------------------------------------------------------------
# EPUB OPF / NCX Spine Parsers
# ---------------------------------------------------------------------------


def parse_opf_spine(xml_text: str, base_url: str = "") -> list[dict[str, str]]:
    """Parse EPUB 2/3 content.opf XML into ordered reading spine entries."""
    root = ET.fromstring(xml_text)
    manifest: dict[str, str] = {}
    media_types: dict[str, str] = {}
    for item in root.iter():
        if item.tag.endswith("item"):
            iid = item.get("id") or ""
            href = item.get("href") or ""
            if iid and href:
                manifest[iid] = href
                media_types[iid] = item.get("media-type") or ""
    spine: list[dict[str, str]] = []
    seen: set[str] = set()
    for itemref in root.iter():
        if itemref.tag.endswith("itemref"):
            idref = itemref.get("idref") or ""
            href = manifest.get(idref, "").split("#", 1)[0]
            if not href or href in seen:
                continue
            mtype = media_types.get(idref, "")
            if mtype and "html" not in mtype and "xml" not in mtype:
                continue
            seen.add(href)
            stem = href.rsplit("/", 1)[-1].replace(".xhtml", "").replace(".html", "")
            spine.append({"href": href, "stem": stem, "url": (base_url + href) if base_url else href})
    return spine


def parse_ncx_spine(ncx_text: str, base_url: str = "") -> list[dict[str, str]]:
    """Fallback EPUB 2 toc.ncx spine parser."""
    root = ET.fromstring(ncx_text)
    spine: list[dict[str, str]] = []
    seen: set[str] = set()
    for elem in root.iter():
        if elem.tag.endswith("content"):
            src = (elem.get("src") or "").split("#", 1)[0]
            if not src or src in seen:
                continue
            seen.add(src)
            stem = src.rsplit("/", 1)[-1].replace(".xhtml", "").replace(".html", "")
            spine.append({"href": src, "stem": stem, "url": (base_url + src) if base_url else src})
    return spine


def parse_isbn_from_target(target: str) -> str | None:
    """Extract numeric/alphanumeric O'Reilly archive_id (ISBN) from URL or raw ID."""
    s = (target or "").strip()
    if re.fullmatch(r"[0-9]{12,14}[0-9Xx]?", s):
        return s
    m = re.search(r"/(?:library/view|videos|scenarios|interactive-lab|certifications(?:/guides)?)/[^/]*/([0-9]{10,14})/?", s)
    if m:
        return m.group(1)
    m2 = re.search(r"/([0-9]{12,14})(?:/|$|\?)", s)
    if m2:
        return m2.group(1)
    return None


# ---------------------------------------------------------------------------
# Cairo Vector Icon Renderer + SVG for Ubuntu Dock (`com.nuclide.gem.oreilly`)
# ---------------------------------------------------------------------------


def build_gem_oreilly_icon_svg() -> str:
    """Deterministic Nuclide Blue | Black | Pink Obsidian Dojo SVG icon."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 180" width="180" height="180">\n'
        '  <defs>\n'
        '    <clipPath id="sq">\n'
        '      <rect x="12" y="12" width="156" height="156" rx="46" ry="46"/>\n'
        '    </clipPath>\n'
        '  </defs>\n'
        '  <g clip-path="url(#sq)">\n'
        '    <rect x="12" y="12" width="156" height="156" fill="#141418"/>\n'
        '    <rect x="12" y="12" width="52.5" height="14" fill="#2563EB"/>\n'
        '    <rect x="64" y="12" width="52.5" height="14" fill="#111827"/>\n'
        '    <rect x="116" y="12" width="52.5" height="14" fill="#EC4899"/>\n'
        '  </g>\n'
        '  <rect x="12" y="12" width="156" height="156" rx="46" ry="46" fill="none" stroke="#87BCCA" stroke-opacity="0.38" stroke-width="4.5"/>\n'
        '  <circle cx="90" cy="96" r="41" fill="none" stroke="#FCFDFF" stroke-width="15.5"/>\n'
        '  <circle cx="123" cy="61" r="8.5" fill="#EC4899"/>\n'
        '  <rect x="78" y="89" width="24" height="14" rx="4" fill="#2563EB"/>\n'
        '</svg>\n'
    )


def render_gem_oreilly_icon_surface(size: int = 256) -> Any:
    """Render the GEM O'Reilly Dojo icon onto a Cairo ARGB32 surface."""
    import cairo

    from .browser_icon import (
        BLACK_RGB,
        BLUE_RGB,
        MINERAL_RIM_RGBA,
        PANEL_RGB,
        PINK_RGB,
        WHITE_RGB,
        _round_rect,
    )

    s = float(max(16, int(size)))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(s), int(s))
    cr = cairo.Context(surf)
    cr.set_antialias(cairo.ANTIALIAS_BEST)

    pad = s * (12.0 / 180.0)
    w = s - 2.0 * pad
    rad = s * (46.0 / 180.0)

    cr.save()
    _round_rect(cr, pad, pad, w, w, rad)
    cr.set_source_rgb(*PANEL_RGB)
    cr.fill_preserve()
    cr.clip()

    bar_h = s * (14.0 / 180.0)
    third = w / 3.0
    for idx, col in enumerate((BLUE_RGB, BLACK_RGB, PINK_RGB)):
        cr.rectangle(pad + idx * third, pad, third + 0.5, bar_h)
        cr.set_source_rgb(*col)
        cr.fill()
    cr.restore()

    _round_rect(cr, pad, pad, w, w, rad)
    cr.set_source_rgba(*MINERAL_RIM_RGBA)
    cr.set_line_width(max(1.2, s * (4.5 / 180.0)))
    cr.stroke()

    cx = s * 0.50
    cy = s * (96.0 / 180.0)
    o_rad = s * (41.0 / 180.0)
    lw = s * (15.5 / 180.0)

    cr.set_line_width(lw)
    cr.set_source_rgb(*WHITE_RGB)
    cr.new_sub_path()
    cr.arc(cx, cy, o_rad, 0.0, 2.0 * math.pi)
    cr.stroke()

    # Pink Dojo spark accent at upper-right shoulder of the O
    cr.set_source_rgb(*PINK_RGB)
    cr.new_sub_path()
    cr.arc(s * (123.0 / 180.0), s * (61.0 / 180.0), s * (8.5 / 180.0), 0.0, 2.0 * math.pi)
    cr.fill()

    # Blue Folio core bookmark bar centered inside the O
    bw = s * (24.0 / 180.0)
    bh = s * (14.0 / 180.0)
    _round_rect(cr, cx - bw * 0.5, cy - bh * 0.5, bw, bh, s * (4.0 / 180.0))
    cr.set_source_rgb(*BLUE_RGB)
    cr.fill()

    return surf


def render_gem_oreilly_icon_png_bytes(size: int = 256) -> bytes:
    surf = render_gem_oreilly_icon_surface(size)
    buf = io.BytesIO()
    surf.write_to_png(buf)
    return buf.getvalue()


def render_gem_oreilly_icon_png(size: int, dst: Path) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(render_gem_oreilly_icon_png_bytes(size))
    return dst


def render_gem_oreilly_icon_pixbuf(size: int = 48) -> Any:
    import gi

    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf

    loader = GdkPixbuf.PixbufLoader.new_with_type("png")
    loader.write(render_gem_oreilly_icon_png_bytes(size))
    loader.close()
    return loader.get_pixbuf()


# ---------------------------------------------------------------------------
# Built-in `gem://oreilly` Obsidian Launchpad HTML
# ---------------------------------------------------------------------------


def build_gem_oreilly_html(session_id: str = "default") -> str:
    """Render zero-CDN Obsidian Dark `gem://oreilly` launchpad for GEM Browser."""
    esc_sid = _html.escape(session_id or "default")
    sandbox_cards: list[str] = []
    seen_isbns: set[str] = set()
    for slug, info in SANDBOX_PRESETS.items():
        if info["isbn"] in seen_isbns:
            continue
        seen_isbns.add(info["isbn"])
        sandbox_cards.append(
            f'<a class="card sb-card" href="{_html.escape(info["url"])}">'
            f'<div class="badge sb-badge">LIVE SANDBOX &middot; {_html.escape(slug.upper())}</div>'
            f'<div class="c-title">{_html.escape(info["title"])}</div>'
            f'<div class="c-desc">{_html.escape(info["summary"])}</div>'
            f"</a>"
        )

    cert_cards: list[str] = []
    for slug, info in CERT_PRESETS.items():
        cert_cards.append(
            f'<a class="card cert-card" href="{_html.escape(info["practice_url"])}">'
            f'<div class="badge cert-badge">CERT &amp; SKILL DOJO &middot; {_html.escape(slug.upper())}</div>'
            f'<div class="c-title">{_html.escape(info["title"])}</div>'
            f"</a>"
        )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>GEM O'Reilly Dojo</title>
<style>
  :root {{
    --bg: #0B0B0D;
    --panel: #131419;
    --panel-hover: #1A1C24;
    --border: rgba(135, 188, 202, 0.18);
    --blue: #2563EB;
    --pink: #EC4899;
    --ink: #F8FAFC;
    --muted: #94A3B8;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 32px 36px 48px;
    background: var(--bg);
    color: var(--ink);
    font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    line-height: 1.55;
  }}
  .wrap {{ max-width: 1180px; margin: 0 auto; }}
  .triad {{
    display: flex;
    height: 4px;
    width: 108px;
    border-radius: 3px;
    overflow: hidden;
    margin-bottom: 16px;
  }}
  .triad span {{ flex: 1; }}
  .t-b {{ background: var(--blue); }}
  .t-k {{ background: #F8FAFC; }}
  .t-p {{ background: var(--pink); }}
  .top-row {{
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    gap: 16px;
    flex-wrap: wrap;
    margin-bottom: 24px;
  }}
  h1 {{ margin: 0; font-size: 28px; letter-spacing: -0.02em; }}
  .sub {{ color: var(--muted); font-size: 14px; margin-top: 4px; }}
  .quick-links {{ display: flex; gap: 10px; flex-wrap: wrap; }}
  .pill {{
    display: inline-block;
    padding: 8px 14px;
    border-radius: 8px;
    background: var(--panel);
    border: 1px solid var(--border);
    color: var(--ink);
    text-decoration: none;
    font-size: 13px;
    font-weight: 600;
  }}
  .pill-primary {{ background: var(--blue); border-color: var(--blue); }}
  .pill-signup {{ background: var(--pink); border-color: var(--pink); color: #FFFFFF; }}
  .pill:hover {{ background: var(--panel-hover); border-color: var(--pink); }}
  .onboard-hero {{
    background: linear-gradient(135deg, rgba(37, 99, 235, 0.14), rgba(236, 72, 153, 0.14));
    border: 1px solid rgba(236, 72, 153, 0.36);
    border-radius: 14px;
    padding: 20px 22px;
    margin-bottom: 24px;
  }}
  .onboard-hero h2 {{
    margin: 0 0 6px;
    font-size: 18px;
    text-transform: none;
    letter-spacing: -0.01em;
    color: var(--ink);
  }}
  .onboard-steps {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 12px;
    margin: 14px 0 16px;
  }}
  .onboard-step {{
    background: rgba(11, 11, 13, 0.72);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px 14px;
  }}
  .onboard-step strong {{ display: block; font-size: 13px; margin-bottom: 4px; color: var(--ink); }}
  .onboard-step span {{ font-size: 12.5px; color: var(--muted); }}
  .search-bar {{
    display: flex;
    gap: 10px;
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 12px;
    margin-bottom: 28px;
  }}
  .search-bar input {{
    flex: 1;
    background: #0B0B0D;
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 10px 14px;
    color: var(--ink);
    font-size: 15px;
  }}
  .search-bar select, .search-bar button {{
    background: #0B0B0D;
    color: var(--ink);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 10px 14px;
    font-size: 14px;
    font-weight: 600;
    cursor: pointer;
  }}
  .search-bar button {{
    background: var(--blue);
    border-color: var(--blue);
  }}
  h2 {{
    font-size: 14px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--muted);
    margin: 26px 0 12px;
  }}
  .grid {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
    gap: 14px;
  }}
  .card {{
    display: block;
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 16px;
    text-decoration: none;
    color: var(--ink);
    transition: border-color 0.14s ease, background 0.14s ease;
  }}
  .card:hover {{
    background: var(--panel-hover);
    border-color: var(--blue);
  }}
  .cert-card:hover {{ border-color: var(--pink); }}
  .badge {{
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.06em;
    margin-bottom: 6px;
  }}
  .sb-badge {{ color: #60A5FA; }}
  .cert-badge {{ color: #F472B6; }}
  .c-title {{ font-size: 16px; font-weight: 700; margin-bottom: 6px; }}
  .c-desc {{ font-size: 13px; color: var(--muted); }}
  .cli-box {{
    margin-top: 28px;
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 16px 20px;
  }}
  pre {{
    margin: 10px 0 0;
    padding: 12px;
    background: #0B0B0D;
    border-radius: 8px;
    border: 1px solid var(--border);
    color: #E2E8F0;
    font-size: 12.5px;
    overflow-x: auto;
  }}
</style>
</head>
<body>
<div class="wrap">
  <div class="triad"><span class="t-b"></span><span class="t-k"></span><span class="t-p"></span></div>
  <div class="top-row">
    <div>
      <h1>GEM O'Reilly Dojo</h1>
      <div class="sub">Connect O'Reilly Learning so your AI assistant can study courses, run live container labs, and earn SHA-384 practice verification receipts &middot; Session <code>{esc_sid}</code></div>
    </div>
    <div class="quick-links">
      <a class="pill pill-signup" href="{OREILLY_SIGNUP_URL}">Sign Up for O'Reilly</a>
      <a class="pill pill-primary" href="https://learning.oreilly.com/home2/">Sign In / Home</a>
      <a class="pill" href="https://learning.oreilly.com/certifications/">All 999 Certifications</a>
      <a class="pill" href="https://learning.oreilly.com/search/?q=*&amp;type=sandbox">All Sandboxes</a>
      <a class="pill" href="https://learning.oreilly.com/search/?q=*&amp;type=lab">Interactive Labs</a>
      <a class="pill" href="http://gem.local/session">$GEM_SESSION</a>
    </div>
  </div>

  <div class="onboard-hero">
    <div class="badge cert-badge">AI ASSISTANT COURSEWORK &amp; COMPETENCY VERIFICATION</div>
    <h2>Give your AI assistant an O'Reilly Learning membership inside GEM</h2>
    <div class="c-desc">Sign up or sign in once with your own O'Reilly Learning account. GEM's isolated WebKit profile lets your AI assistant take courses, study 60,000+ technical books, execute real container labs, and benchmark itself on practice certification exams with tamper-evident SHA-384 receipts.</div>
    <div class="onboard-steps">
      <div class="onboard-step">
        <strong>1. Sign Up or Sign In Once</strong>
        <span>Create an O'Reilly Learning account or sign in directly in GEM. Human-in-the-loop sign-in only (zero password scraping).</span>
      </div>
      <div class="onboard-step">
        <strong>2. AI Studies Courses &amp; Live Labs</strong>
        <span>Your AI assistant reads books via Zero-CDP Folio and executes real commands inside live Kali, Kubernetes, and PyTorch sandboxes.</span>
      </div>
      <div class="onboard-step">
        <strong>3. Verify Competency with Receipts</strong>
        <span>Run Security+, CISSP, AWS, Azure, CCNA, and AI Engineering practice exams with verified scores sealed into GEM's SHA-384 ledger.</span>
      </div>
    </div>
    <div class="quick-links">
      <a class="pill pill-signup" href="{OREILLY_SIGNUP_URL}">Start O'Reilly Membership</a>
      <a class="pill pill-primary" href="https://learning.oreilly.com/home2/">Already a Member? Sign In</a>
      <a class="pill" href="https://learning.oreilly.com/certifications/">Explore Cert Practice Exams</a>
    </div>
  </div>

  <form class="search-bar" action="https://learning.oreilly.com/search/" method="get">
    <input type="text" name="q" placeholder="Search 60,000+ O'Reilly books, sandboxes, interactive labs, or certification exams..." required>
    <select name="type">
      <option value="">All Formats</option>
      <option value="book">Books (Folio Ready)</option>
      <option value="certification">Certifications &amp; Practice Exams</option>
      <option value="sandbox">Live Sandboxes</option>
      <option value="lab">Interactive Labs</option>
      <option value="video">Courses &amp; Videos</option>
    </select>
    <button type="submit">Search O'Reilly</button>
  </form>

  <h2>1-Click Live Container Sandboxes (xterm.js PTY Ready)</h2>
  <div class="grid">
    {"".join(sandbox_cards)}
  </div>

  <h2>1-Click Certification Simulators &amp; Competency Plans</h2>
  <div class="grid">
    {"".join(cert_cards)}
  </div>

  <div class="cli-box">
    <div class="badge sb-badge">ZERO-CDP AGENT &amp; TERMINAL BRIDGE (gem-oreilly / gem-dashboard oreilly)</div>
    <div class="c-desc">Every command reuses this signed-in WebKit2GTK GEM Browser profile over loopback with SHA-384 event streaming and Co-Pilot Glass:</div>
    <pre>gem-oreilly search "Designing Data-Intensive Applications" --format book
gem-oreilly fetch "Designing Data-Intensive Applications" --out /tmp/oreilly_ddia
gem-oreilly read /tmp/oreilly_ddia --list
gem-oreilly sandbox open kali &amp;&amp; gem-oreilly sandbox exec "uname -a &amp;&amp; binwalk --help"
gem-oreilly exam open security+ &amp;&amp; gem-oreilly exam question
gem-oreilly exam answer 2 --reveal --next</pre>
  </div>
</div>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Live Loopback Client Driving GEM Browser (`GemOReillyClient`)
# ---------------------------------------------------------------------------


class GemOReillyClient:
    """High-level O'Reilly Learning controller backed by GEM Browser's signed-in profile."""

    def __init__(self, control: GemBrowserControlClient | None = None, *, auto_launch: bool = True) -> None:
        self.control = control or GemBrowserControlClient()
        self.auto_launch = auto_launch

    def ensure_browser_live(self, *, timeout: float = 10.0) -> dict[str, Any]:
        """Verify GEM Browser loopback server is reachable, auto-spawning GEM O'Reilly if needed."""
        st = self.control.status(timeout=1.5)
        if st.get("ok") and st.get("live"):
            return st
        if not self.auto_launch:
            return {
                "ok": False,
                "error": "GEM Browser is not running. Launch `gem-oreilly app` or `gem-dashboard oreilly-window` first.",
            }
        has_display = bool(os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))
        if not has_display:
            return {
                "ok": False,
                "error": "No desktop display ($WAYLAND_DISPLAY / $DISPLAY) available to auto-launch GEM O'Reilly.",
            }
        exe = shutil.which("gem-dashboard") or str(Path.home() / "bin" / "gem-dashboard")
        cmd = [exe, "oreilly-window"] if Path(exe).exists() else [sys.executable, "-m", "caustic.cli", "oreilly-window"]
        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        deadline = time.time() + max(2.0, timeout)
        while time.time() < deadline:
            time.sleep(0.35)
            self.control = GemBrowserControlClient()
            st = self.control.status(timeout=1.2)
            if st.get("ok") and st.get("live"):
                return st
        return {"ok": False, "error": "Timed out waiting for GEM O'Reilly window to start on loopback."}

    def ensure_oreilly_api_tab(self) -> dict[str, Any]:
        """Return `{ok: True, tab_id: int}` for a same-origin `learning.oreilly.com` tab.

        Prefers a non-sandbox `learning.oreilly.com` tab so background XHR calls never
        disturb an active interactive terminal or Pearson exam tab.
        """
        st = self.ensure_browser_live()
        if not st.get("ok"):
            return st
        tabs_res = self.control.tabs()
        tabs = tabs_res.get("tabs") or []
        best_tab: dict[str, Any] | None = None
        fallback_tab: dict[str, Any] | None = None
        for t in tabs:
            u = str(t.get("url") or "")
            if u.startswith("https://learning.oreilly.com/"):
                if "/interactive-lab/" not in u and "/scenarios/" not in u:
                    best_tab = t
                    break
                if fallback_tab is None:
                    fallback_tab = t
        chosen = best_tab or fallback_tab
        if chosen is not None:
            return {"ok": True, "tab_id": int(chosen["id"]), "url": chosen.get("url", "")}

        opened = self.control.action("open_tab", {"url": OREILLY_HOME_URL}, timeout=12.0)
        if not opened.get("ok"):
            return opened
        tab_id = int(opened.get("tab_id", 0))
        deadline = time.time() + 10.0
        while time.time() < deadline:
            time.sleep(0.4)
            t_now = self.control.tabs().get("tabs") or []
            match = next((x for x in t_now if int(x.get("id", -1)) == tab_id), None)
            if match and not match.get("loading") and str(match.get("url") or "").startswith("https://"):
                u = str(match.get("url") or "")
                if "oreilly.com/member/login" in u or "/sign-in" in u:
                    return {
                        "ok": False,
                        "verdict": "ABSTAIN_HUMAN_REQUIRED",
                        "error": "O'Reilly session is signed out in GEM Browser. Please sign in once inside the GEM O'Reilly window.",
                    }
                return {"ok": True, "tab_id": tab_id, "url": u}
        return {"ok": True, "tab_id": tab_id, "url": OREILLY_HOME_URL}

    def _eval_on_tab(self, tab_id: int, script: str, *, timeout: float = 25.0) -> dict[str, Any]:
        clean_script = script.strip()
        while clean_script.endswith(";"):
            clean_script = clean_script[:-1].rstrip()
        res = self.control.action("eval_js", {"tab_id": tab_id, "script": clean_script}, timeout=timeout)
        if not res.get("ok"):
            return res
        val = res.get("value")
        if isinstance(val, str):
            try:
                parsed = json.loads(val)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                pass
        if isinstance(val, dict):
            return val
        return {"ok": True, "value": val}

    # 1. Multi-format Authenticated Search ------------------------------------

    def search(
        self,
        query: str,
        *,
        formats: list[str] | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Search O'Reilly Learning `/api/v2/search/` across books, labs, sandboxes, certs, and courses."""
        tab_info = self.ensure_oreilly_api_tab()
        if not tab_info.get("ok"):
            return tab_info
        tab_id = int(tab_info["tab_id"])
        clean_limit = max(1, min(int(limit), 50))
        fmt_params = ""
        if formats:
            valid = [f.strip().lower() for f in formats if f.strip() and f.strip().lower() != "all"]
            if valid:
                fmt_params = "".join(f"&formats={urllib.parse.quote(f)}" for f in valid)

        q_json = json.dumps(query)
        fmt_json = json.dumps(fmt_params)
        script = f"""
(function() {{
  try {{
    var url = '/api/v2/search/?query=' + encodeURIComponent({q_json}) + {fmt_json} + '&limit={clean_limit}';
    var xhr = new XMLHttpRequest();
    xhr.open('GET', url, false);
    xhr.send(null);
    if (xhr.status === 401 || xhr.status === 403) {{
      return JSON.stringify({{ok: false, verdict: 'ABSTAIN_HUMAN_REQUIRED', status: xhr.status, error: 'O\\'Reilly session requires sign-in inside GEM Browser.'}});
    }}
    if (xhr.status < 200 || xhr.status >= 300) {{
      return JSON.stringify({{ok: false, status: xhr.status, error: 'HTTP ' + xhr.status}});
    }}
    var d = JSON.parse(xhr.responseText || '{{}}');
    var items = (d.results || []).slice(0, {clean_limit}).map(function(x) {{
      var wu = x.web_url || '';
      var full = wu ? (wu.indexOf('http') === 0 ? wu : ('https://learning.oreilly.com' + wu)) : '';
      return {{
        title: x.title || '',
        format: x.format || x.content_format || '',
        archive_id: x.archive_id || x.isbn || '',
        authors: x.authors || [],
        publishers: x.publishers || [],
        issued: (x.issued || '').slice(0, 10),
        url: full,
        description: (x.description || '').replace(/<[^>]+>/g, ' ').replace(/\\s+/g, ' ').trim().slice(0, 220)
      }};
    }});
    return JSON.stringify({{ok: true, query: {q_json}, total: d.total || items.length, count: items.length, results: items}});
  }} catch (err) {{
    return JSON.stringify({{ok: false, error: String(err)}});
  }}
}})();
"""
        out = self._eval_on_tab(tab_id, script, timeout=20.0)
        out["constitutional"] = dict(CONSTITUTIONAL_INVARIANTS)
        return out

    # 2. Zero-CDP Folio Book Engine -------------------------------------------

    def resolve_book_target(self, target: str) -> dict[str, Any]:
        """Resolve a book URL, raw ISBN, or plain-text book title into `{isbn, title, url}`."""
        isbn = parse_isbn_from_target(target)
        if isbn:
            return {
                "ok": True,
                "isbn": isbn,
                "title": target,
                "url": f"{OREILLY_ORIGIN}/library/view/-/{isbn}/",
            }
        sr = self.search(target, formats=["book"], limit=5)
        if not sr.get("ok"):
            return sr
        results = sr.get("results") or []
        if not results:
            return {"ok": False, "error": f"No O'Reilly book matched query: {target!r}"}
        top = results[0]
        resolved_isbn = str(top.get("archive_id") or "") or (parse_isbn_from_target(str(top.get("url") or "")) or "")
        if not resolved_isbn:
            return {"ok": False, "error": f"Top match {top.get('title')!r} did not expose an archive_id/ISBN."}
        return {
            "ok": True,
            "isbn": resolved_isbn,
            "title": str(top.get("title") or target),
            "authors": top.get("authors") or [],
            "issued": top.get("issued") or "",
            "url": str(top.get("url") or f"{OREILLY_ORIGIN}/library/view/-/{resolved_isbn}/"),
        }

    def fetch_book(
        self,
        target: str,
        out_dir: Path | str,
        *,
        max_chapters: int = 0,
        batch_size: int = 6,
    ) -> dict[str, Any]:
        """Zero-CDP Folio EPUB chapter fetcher over GEM Browser's signed-in WebKit2GTK tab.

        Accepts a book URL, raw ISBN, or book title search string. Enforces strict
        private-scratch directory checks so copyrighted book files never enter public repos.
        """
        dest = validate_private_out_dir(out_dir)
        resolved = self.resolve_book_target(target)
        if not resolved.get("ok"):
            return resolved
        isbn = str(resolved["isbn"])

        tab_info = self.ensure_oreilly_api_tab()
        if not tab_info.get("ok"):
            return tab_info
        tab_id = int(tab_info["tab_id"])

        api_base = f"/api/v2/epubs/urn:orm:book:{isbn}/files/"
        meta_js = f"""
(function() {{
  function get(p) {{
    var x = new XMLHttpRequest();
    x.open('GET', p, false);
    x.send(null);
    return {{status: x.status, text: (x.status >= 200 && x.status < 300) ? x.responseText : ''}};
  }}
  var base = {json.dumps(api_base)};
  var r1 = get(base + 'content.opf');
  if (r1.status === 200 && r1.text) {{
    return JSON.stringify({{ok: true, kind: 'opf', pkg_dir: '', xml: r1.text}});
  }}
  var rc = get(base + 'META-INF/container.xml');
  if (rc.status === 200 && rc.text) {{
    var m = rc.text.match(/full-path=["']([^"']+)["']/i);
    if (m && m[1]) {{
      var full = m[1];
      var rp = get(base + full);
      if (rp.status === 200 && rp.text) {{
        var dir = full.indexOf('/') !== -1 ? (full.slice(0, full.lastIndexOf('/') + 1)) : '';
        var kind = full.toLowerCase().endsWith('.opf') ? 'opf' : 'ncx';
        return JSON.stringify({{ok: true, kind: kind, pkg_dir: dir, xml: rp.text}});
      }}
    }}
  }}
  var rn = get(base + 'toc.ncx');
  if (rn.status === 200 && rn.text) {{
    return JSON.stringify({{ok: true, kind: 'ncx', pkg_dir: '', xml: rn.text}});
  }}
  return JSON.stringify({{ok: false, status: r1.status, error: 'Could not locate EPUB OPF/NCX manifest for ISBN ' + {json.dumps(isbn)}}});
}})();
"""
        t0 = time.time()
        pkg = self._eval_on_tab(tab_id, meta_js, timeout=25.0)
        if not pkg.get("ok"):
            return pkg

        pkg_dir = str(pkg.get("pkg_dir") or "")
        xml_text = str(pkg.get("xml") or "")
        base_url = f"{OREILLY_ORIGIN}/library/view/-/{isbn}/"
        spine = parse_opf_spine(xml_text, base_url) if pkg.get("kind") == "opf" else parse_ncx_spine(xml_text, base_url)
        if not spine:
            return {"ok": False, "isbn": isbn, "error": "Parsed EPUB manifest contained 0 readable spine chapters."}

        for entry in spine:
            href = entry["href"]
            if pkg_dir and not href.startswith(("http", "/")) and not href.startswith(pkg_dir):
                entry["href"] = pkg_dir + href

        selected = spine[: int(max_chapters)] if int(max_chapters) > 0 else spine
        dest.mkdir(parents=True, exist_ok=True)

        fetched = 0
        skipped = 0
        failed = 0
        saved_files: list[str] = []

        todo: list[tuple[int, dict[str, str], Path]] = []
        for idx, entry in enumerate(selected):
            safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", entry["stem"]).strip("_") or f"ch{idx:03d}"
            out_file = dest / f"{idx:03d}_{safe_stem}.html"
            saved_files.append(out_file.name)
            if out_file.exists() and out_file.stat().st_size > 0:
                skipped += 1
            else:
                todo.append((idx, entry, out_file))

        step = max(1, min(int(batch_size), 12))
        for start in range(0, len(todo), step):
            chunk = todo[start : start + step]
            paths = [api_base + item[1]["href"].lstrip("/") for item in chunk]
            batch_js = f"""
(function() {{
  var urls = {json.dumps(paths)};
  var out = [];
  for (var i = 0; i < urls.length; i++) {{
    try {{
      var x = new XMLHttpRequest();
      x.open('GET', urls[i], false);
      x.send(null);
      out.push({{status: x.status, body: (x.status >= 200 && x.status < 300) ? x.responseText : ''}});
    }} catch (e) {{
      out.push({{status: 0, error: String(e), body: ''}});
    }}
  }}
  return JSON.stringify({{ok: true, items: out}});
}})();
"""
            bres = self._eval_on_tab(tab_id, batch_js, timeout=35.0)
            items = bres.get("items") if isinstance(bres, dict) else None
            if not isinstance(items, list):
                failed += len(chunk)
                continue
            for (_, _, out_file), payload in zip(chunk, items):
                body = str((payload or {}).get("body") or "")
                if body:
                    out_file.write_text(body, encoding="utf-8")
                    fetched += 1
                else:
                    failed += 1

        manifest_data = {
            "isbn": isbn,
            "title": resolved.get("title") or isbn,
            "authors": resolved.get("authors") or [],
            "issued": resolved.get("issued") or "",
            "url": resolved.get("url") or base_url,
            "total_spine_chapters": len(spine),
            "captured_chapters": len(selected),
            "fetched": fetched,
            "skipped": skipped,
            "failed": failed,
            "files": saved_files,
            "engine": "gem-oreilly-zero-cdp/v1",
        }
        (dest / "manifest.json").write_text(json.dumps(manifest_data, indent=2), encoding="utf-8")
        elapsed = round(time.time() - t0, 2)
        return {
            "ok": (fetched + skipped) > 0,
            "isbn": isbn,
            "title": manifest_data["title"],
            "authors": manifest_data["authors"],
            "issued": manifest_data["issued"],
            "out_dir": str(dest),
            "total_spine_chapters": len(spine),
            "fetched": fetched,
            "skipped": skipped,
            "failed": failed,
            "elapsed_sec": elapsed,
            "files": saved_files,
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }

    # 3. Local Book Reader & Keyword Grep (0 Cloud Tokens) --------------------

    @staticmethod
    def read_book(
        book_dir: Path | str,
        *,
        list_only: bool = False,
        chapter: str | None = None,
        grep: str | None = None,
        max_chars: int = 8000,
    ) -> dict[str, Any]:
        """List, search, or extract clean prose from a fetched O'Reilly scratch book."""
        bdir = Path(book_dir).expanduser().resolve()
        files = sorted(list(bdir.glob("*.html")) + list(bdir.glob("*.xhtml")))
        if not files:
            return {"ok": False, "error": f"No chapter HTML files found in {bdir}"}

        manifest: dict[str, Any] = {}
        mpath = bdir / "manifest.json"
        if mpath.is_file():
            try:
                manifest = json.loads(mpath.read_text(encoding="utf-8"))
            except Exception:
                manifest = {}

        if list_only:
            idx_path = bdir / ".chapter_index.json"
            file_sig = [[f.name, f.stat().st_size, f.stat().st_mtime_ns] for f in files]
            chapters_meta: list[dict[str, Any]] | None = None
            if idx_path.is_file():
                try:
                    cached = json.loads(idx_path.read_text(encoding="utf-8"))
                    if cached.get("sig") == file_sig and isinstance(cached.get("chapters"), list):
                        chapters_meta = cached["chapters"]
                except Exception:
                    chapters_meta = None
            if chapters_meta is None:
                chapters_meta = []
                for idx, f in enumerate(files):
                    txt = extract_chapter_text(f)
                    first_heading = ""
                    for line in txt.splitlines():
                        s = line.lstrip("# ").strip()
                        if len(s) >= 3:
                            first_heading = s[:90]
                            break
                    chapters_meta.append(
                        {
                            "index": idx,
                            "file": f.name,
                            "chars": len(txt),
                            "heading": first_heading,
                        }
                    )
                try:
                    idx_path.write_text(
                        json.dumps({"sig": file_sig, "chapters": chapters_meta}, ensure_ascii=True),
                        encoding="utf-8",
                    )
                except OSError:
                    pass
            return {
                "ok": True,
                "title": manifest.get("title") or bdir.name,
                "isbn": manifest.get("isbn") or "",
                "book_dir": str(bdir),
                "chapter_count": len(files),
                "chapters": chapters_meta,
            }

        if grep:
            pat = re.compile(re.escape(grep), re.IGNORECASE)
            hits: list[dict[str, Any]] = []
            for idx, f in enumerate(files):
                txt = extract_chapter_text(f)
                m = pat.search(txt)
                if m:
                    s0 = max(0, m.start() - 140)
                    s1 = min(len(txt), m.end() + 220)
                    hits.append(
                        {
                            "index": idx,
                            "file": f.name,
                            "snippet": txt[s0:s1].replace("\n", " ").strip(),
                        }
                    )
            return {
                "ok": True,
                "title": manifest.get("title") or bdir.name,
                "grep": grep,
                "match_count": len(hits),
                "matches": hits[:25],
            }

        target_files = files
        if chapter is not None and str(chapter).strip() != "":
            q = str(chapter).strip()
            if q.isdigit() and 0 <= int(q) < len(files):
                target_files = [files[int(q)]]
            else:
                ql = q.lower()
                by_name = [f for f in files if ql in f.name.lower()]
                if by_name:
                    target_files = by_name[:2]
                else:
                    by_heading = []
                    for f in files:
                        txt = extract_chapter_text(f)
                        if ql in txt[:1200].lower():
                            by_heading.append(f)
                    if by_heading:
                        target_files = by_heading[:2]
                    else:
                        return {"ok": False, "error": f"No chapter matched {chapter!r} in {bdir}"}
        else:
            # Default: skip tiny cover/copyright frontmatter files and return first substantive chapter
            substantive = [f for f in files if f.stat().st_size >= 2500]
            target_files = (substantive or files)[:2]

        chunks: list[str] = []
        used_files: list[str] = []
        for f in target_files:
            txt = extract_chapter_text(f)
            if txt:
                chunks.append(f"=== {f.name} ===\n{txt}")
                used_files.append(f.name)
        combined = "\n\n".join(chunks)[: max(500, int(max_chars))]
        return {
            "ok": True,
            "title": manifest.get("title") or bdir.name,
            "isbn": manifest.get("isbn") or "",
            "files": used_files,
            "chars": len(combined),
            "text": combined,
        }

    # 4. Live Sandbox Launcher & xterm.js PTY Bridge --------------------------

    def find_sandbox_tab(self) -> int | None:
        tabs = self.control.tabs().get("tabs") or []
        for t in tabs:
            u = str(t.get("url") or "")
            if "/interactive-lab/" in u or "/scenarios/" in u:
                return int(t["id"])
        return None

    def sandbox_open(self, preset_or_url: str = "kali", *, start: bool = True) -> dict[str, Any]:
        """Open an O'Reilly live sandbox/interactive lab and optionally boot the container."""
        st = self.ensure_browser_live()
        if not st.get("ok"):
            return st
        key = (preset_or_url or "kali").strip().lower()
        if key in SANDBOX_PRESETS:
            url = SANDBOX_PRESETS[key]["url"]
            label = SANDBOX_PRESETS[key]["title"]
        elif preset_or_url.startswith(("http://", "https://")):
            url = preset_or_url
            label = preset_or_url
        else:
            sr = self.search(preset_or_url, formats=["scenario", "sandbox", "lab"], limit=3)
            results = (sr.get("results") or []) if sr.get("ok") else []
            if not results:
                return {"ok": False, "error": f"No O'Reilly sandbox or lab matched {preset_or_url!r}"}
            url = str(results[0]["url"])
            label = str(results[0]["title"])

        existing = self.find_sandbox_tab()
        if existing is not None:
            tabs = self.control.tabs().get("tabs") or []
            cur_u = next((str(x.get("url") or "") for x in tabs if int(x.get("id", -1)) == existing), "")
            isbn = parse_isbn_from_target(url) or ""
            if isbn and isbn in cur_u:
                self.control.action("activate_tab", {"tab_id": existing})
                tab_id = existing
            else:
                opened = self.control.action("open_tab", {"url": url}, timeout=15.0)
                tab_id = int(opened.get("tab_id", 0))
        else:
            opened = self.control.action("open_tab", {"url": url}, timeout=15.0)
            tab_id = int(opened.get("tab_id", 0))

        if start:
            deadline = time.time() + 18.0
            clicked_start = False
            while time.time() < deadline:
                chk = self._eval_on_tab(
                    tab_id,
                    """(function(){
                        var xt = document.querySelector('textarea.xterm-helper-textarea');
                        var rows = document.querySelector('.xterm-rows');
                        if (xt && rows && (rows.innerText || '').trim().length > 0) {
                            return JSON.stringify({ready: true, url: location.href});
                        }
                        var btn = document.querySelector('button[aria-label="start lab"]');
                        return JSON.stringify({ready: false, has_start: !!btn, url: location.href});
                    })();""",
                    timeout=8.0,
                )
                if chk.get("ready"):
                    return {"ok": True, "tab_id": tab_id, "title": label, "ready": True, "url": chk.get("url", url)}
                if chk.get("has_start") and not clicked_start:
                    self.control.action(
                        "click",
                        {"tab_id": tab_id, "selector": 'button[aria-label="start lab"]'},
                        timeout=8.0,
                    )
                    clicked_start = True
                time.sleep(1.0)
        return {"ok": True, "tab_id": tab_id, "title": label, "url": url}

    def sandbox_exec(self, command: str, *, wait_sec: float = 2.5, tab_id: int | None = None) -> dict[str, Any]:
        """Dispatch a shell/REPL command into the live O'Reilly xterm.js container PTY and return output."""
        st = self.ensure_browser_live()
        if not st.get("ok"):
            return st
        tid = tab_id if tab_id is not None else self.find_sandbox_tab()
        if tid is None:
            return {"ok": False, "error": "No active O'Reilly sandbox/lab tab open. Run `gem-oreilly sandbox open kali` first."}
        self.control.action("activate_tab", {"tab_id": tid})

        typed = self.control.action(
            "type",
            {
                "tab_id": tid,
                "selector": "textarea.xterm-helper-textarea",
                "text": command,
                "clear": False,
                "submit": True,
            },
            timeout=10.0,
        )
        if not typed.get("ok"):
            return typed
        if not typed.get("xterm_pty"):
            # Fallback for already-running GEM Browser instances started before xterm_pty upgrade
            cmd_json = json.dumps(str(command))
            self._eval_on_tab(
                tid,
                f"""(function(){{
                    var el = document.querySelector('textarea.xterm-helper-textarea');
                    if (!el) return JSON.stringify({{ok: false}});
                    el.focus();
                    var dt = new DataTransfer();
                    dt.setData('text/plain', {cmd_json});
                    el.dispatchEvent(new ClipboardEvent('paste', {{bubbles: true, cancelable: true, clipboardData: dt}}));
                    ['keydown', 'keypress', 'keyup'].forEach(function(evType) {{
                        el.dispatchEvent(new KeyboardEvent(evType, {{key: 'Enter', code: 'Enter', keyCode: 13, charCode: 13, which: 13, bubbles: true, cancelable: true}}));
                    }});
                    return JSON.stringify({{ok: true, xterm_pty_fallback: true}});
                }})();""",
                timeout=8.0,
            )

        time.sleep(max(0.4, float(wait_sec)))
        read_res = self._eval_on_tab(
            tid,
            """(function(){
                var rows = document.querySelector('.xterm-rows');
                var txt = rows ? (rows.innerText || '') : (document.body.innerText || '');
                var lines = txt.split('\\n').map(function(l){ return l.replace(/\\s+$/,''); }).filter(Boolean);
                return JSON.stringify({ok: true, tail: lines.slice(-32).join('\\n'), url: location.href});
            })();""",
            timeout=8.0,
        )
        return {
            "ok": True,
            "tab_id": tid,
            "command": command,
            "xterm_pty": bool(typed.get("xterm_pty", True)),
            "output": read_res.get("tail", ""),
            "url": read_res.get("url", ""),
        }

    # 5. Certification & Pearson Practice Exam Runner -------------------------

    def find_exam_tab(self) -> int | None:
        tabs = self.control.tabs().get("tabs") or []
        for t in tabs:
            u = str(t.get("url") or "")
            if "pearsontestprep.com" in u or "/skill-assessment/" in u:
                return int(t["id"])
        for t in tabs:
            u = str(t.get("url") or "")
            if "/certifications/" in u:
                return int(t["id"])
        return None

    def exam_open(self, preset_or_query: str = "security+") -> dict[str, Any]:
        """Open a certification guide, Pearson practice test, or O'Reilly skill assessment."""
        st = self.ensure_browser_live()
        if not st.get("ok"):
            return st
        key = (preset_or_query or "security+").strip().lower()
        if key in CERT_PRESETS:
            url = CERT_PRESETS[key]["practice_url"]
            title = CERT_PRESETS[key]["title"]
        elif preset_or_query.startswith(("http://", "https://")):
            url = preset_or_query
            title = preset_or_query
        else:
            sr = self.search(preset_or_query, formats=["certification"], limit=5)
            results = (sr.get("results") or []) if sr.get("ok") else []
            if not results:
                sr = self.search(preset_or_query + " practice test", limit=5)
                results = (sr.get("results") or []) if sr.get("ok") else []
            if not results:
                return {"ok": False, "error": f"No O'Reilly certification matched {preset_or_query!r}"}
            url = str(results[0]["url"])
            title = str(results[0]["title"])

        opened = self.control.action("open_tab", {"url": url}, timeout=15.0)
        return {"ok": opened.get("ok", False), "tab_id": opened.get("tab_id"), "title": title, "url": url}

    def exam_question(self, *, tab_id: int | None = None) -> dict[str, Any]:
        """Extract structured question prompt, Question ID, and 1-indexed choices from Pearson or O'Reilly assessment."""
        st = self.ensure_browser_live()
        if not st.get("ok"):
            return st
        tid = tab_id if tab_id is not None else self.find_exam_tab()
        if tid is None:
            return {"ok": False, "error": "No active exam tab found. Run `gem-oreilly exam open security+` first."}
        self.control.action("activate_tab", {"tab_id": tid})
        script = """
(function(){
  var body = (document.body && document.body.innerText) || '';
  var qidMatch = body.match(/Question\\s*Id\\s*:\\s*([A-Za-z0-9._-]+)/i);
  var qNumMatch = body.match(/Question\\s+(\\d+)\\s+of\\s+(\\d+)/i);
  var labels = Array.from(document.querySelectorAll('label.MuiFormControlLabel-root, [role="radio"], label[for*="option"], label[for*="choice"]'));
  var options = labels.map(function(el, idx){
    var inp = el.querySelector('input');
    return {
      index: idx + 1,
      text: (el.innerText || '').replace(/\\s+/g, ' ').trim(),
      checked: !!(inp && inp.checked) || el.getAttribute('aria-checked') === 'true'
    };
  }).filter(function(o){ return o.text.length > 0; });

  var prompt = '';
  if (qidMatch) {
    var after = body.split(qidMatch[0])[1] || '';
    if (options.length > 0 && after.indexOf(options[0].text) !== -1) {
      prompt = after.slice(0, after.indexOf(options[0].text)).trim();
    } else {
      prompt = after.slice(0, 600).trim();
    }
  } else {
    prompt = body.slice(0, 900).trim();
  }
  return JSON.stringify({
    ok: true,
    url: location.href,
    title: document.title || '',
    question_number: qNumMatch ? parseInt(qNumMatch[1], 10) : null,
    total_questions: qNumMatch ? parseInt(qNumMatch[2], 10) : null,
    question_id: qidMatch ? qidMatch[1] : '',
    prompt: prompt,
    options: options
  });
})();
"""
        return self._eval_on_tab(tid, script, timeout=10.0)

    def exam_answer(
        self,
        choice: str | int,
        *,
        reveal: bool = True,
        advance: bool = False,
        tab_id: int | None = None,
    ) -> dict[str, Any]:
        """Select an answer choice (`1..N` or text), optionally reveal rationale, and optionally advance."""
        q = self.exam_question(tab_id=tab_id)
        if not q.get("ok"):
            return q
        tid = tab_id if tab_id is not None else self.find_exam_tab()
        assert tid is not None
        opts = q.get("options") or []
        chosen_idx: int | None = None
        s_choice = str(choice).strip()
        if s_choice.isdigit():
            idx_val = int(s_choice)
            if 1 <= idx_val <= len(opts):
                chosen_idx = idx_val
        elif len(s_choice) == 1 and s_choice.upper() in ("A", "B", "C", "D", "E", "F"):
            idx_val = ord(s_choice.upper()) - ord("A") + 1
            if 1 <= idx_val <= len(opts):
                chosen_idx = idx_val
        else:
            low = s_choice.lower()
            for o in opts:
                if low in str(o.get("text") or "").lower():
                    chosen_idx = int(o["index"])
                    break

        if chosen_idx is None:
            return {"ok": False, "error": f"Choice {choice!r} did not match available options 1..{len(opts)}."}

        sel = f"label.MuiFormControlLabel-root:nth-of-type({chosen_idx})"
        click_res = self.control.action("click", {"tab_id": tid, "selector": sel}, timeout=8.0)
        if not click_res.get("ok"):
            # Fallback to text match for non-MUI assessment surfaces
            opt_txt = str(opts[chosen_idx - 1].get("text") or "")
            click_res = self.control.action("click", {"tab_id": tid, "text": opt_txt}, timeout=8.0)
            if not click_res.get("ok"):
                return click_res

        verified_correct: bool | None = None
        explanation = ""
        if reveal:
            time.sleep(0.35)
            self.control.action("click", {"tab_id": tid, "text": "View Answer"}, timeout=8.0)
            time.sleep(0.55)
            ver = self._eval_on_tab(
                tid,
                """(function(){
                    var b = (document.body && document.body.innerText) || '';
                    var correct = b.indexOf('You answered this question correctly.') !== -1;
                    var incorrect = b.indexOf('You answered this question incorrectly.') !== -1 || b.indexOf('incorrect') !== -1 && !correct;
                    var exp = '';
                    var idx = b.indexOf('Explanation:');
                    if (idx !== -1) {
                        exp = b.slice(idx, idx + 700).split('View Answer')[0].replace(/\\s+/g, ' ').trim();
                    }
                    return JSON.stringify({ok: true, correct: correct, incorrect: incorrect, explanation: exp});
                })();""",
                timeout=8.0,
            )
            if ver.get("correct"):
                verified_correct = True
            elif ver.get("incorrect"):
                verified_correct = False
            explanation = str(ver.get("explanation") or "")

        if advance:
            time.sleep(0.35)
            self.control.action("click", {"tab_id": tid, "text": "Next Question"}, timeout=8.0)

        return {
            "ok": True,
            "question_id": q.get("question_id", ""),
            "question_number": q.get("question_number"),
            "selected_index": chosen_idx,
            "selected_text": opts[chosen_idx - 1].get("text", ""),
            "verified_correct": verified_correct,
            "explanation": explanation,
            "advanced": advance,
            "a_tau": click_res.get("a_tau", 1),
            "phi_4": click_res.get("phi_4", 1.0),
        }
