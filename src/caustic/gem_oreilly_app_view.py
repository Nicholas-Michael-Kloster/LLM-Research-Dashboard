"""Native Embedded GEM O'Reilly Dojo Compartment & AI Verification Ledger for GEM.

Integrates **GEM O'Reilly** (`com.nuclide.gem.oreilly` / `gem://oreilly`)
natively inside GEM's Spatial Shell (`CausticWindow.bp_stack` page
`"oreilly_learn"`), making it effortless for users to sign up or sign in to
O'Reilly Learning so their AI assistant can take courses, deep-read books, run
live container labs, pass practice certification exams, and record SHA-384
competency receipts inside GEM:

  1. **Dojo Portal (`dojo`)**: Lazy O(0)-boot WebKit2GTK viewport sharing GEM
     Browser's signed-in persistent profile
     (`~/.local/share/caustic/gem-browser-profile`) with 1-click **Sign Up for
     O'Reilly** (`https://www.oreilly.com/online-learning/`), **Sign In**, and
     the built-in Obsidian `gem://oreilly` launchpad, plus a pure-GTK3 fallback.
  2. **AI Verification (`verify`)**: O'Reilly onboarding hero, live SHA-384
     AI Assistant Competency & Course Transcript (`OReillyVerificationLedger`),
     and 1-click AI assistant coursework / sandbox / practice-exam missions
     dispatched straight into GEM's active AI terminal.
  3. **Search & Folio (`folio`)**: Authenticated O'Reilly multi-format search
     via `GemOReillyClient` off the GTK main thread, 1-click Zero-CDP Folio
     EPUB fetching strictly into private scratch storage
     (`~/.local/share/gem-oreilly-folio/`, refusing public git repositories),
     and a built-in 0-token local book chapter browser + keyword grep reader.
  4. **Sandboxes (`sandboxes`)**: 1-click launchers for all canonical O'Reilly
     container sandboxes (Kali Linux, Kubernetes, PyTorch, TensorFlow,
     Scikit-Learn) plus a live `xterm.js` PTY command runner wired to
     `GemOReillyClient.sandbox_exec` and automatic SHA-384 receipt logging.
  5. **Cert Exams (`exams`)**: 1-click launchers for all canonical certification
     practice arenas & competency plans plus a live structured Question/Answer
     runner wired to `GemOReillyClient.exam_question` / `exam_answer` and
     automatic SHA-384 verification receipt logging.

Honest Scope Boundary:
  Personal AI-assistant coursework, sandbox execution, and practice-exam
  competency verification on the user's own O'Reilly Learning membership.
  Strict human-in-the-loop sign-in (`ABSTAIN_HUMAN_REQUIRED` on login, 2FA,
  CAPTCHA, and proctored gates).

Strict theme-neutral GTK3 CSS (zero `background-color`, zero U+2014 em dashes).
Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import urlparse

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_browser_control import default_webkit_profile_dir
from .gem_oreilly import (
    CERT_PRESETS,
    GEM_OREILLY_URI,
    OREILLY_APP_ID,
    OREILLY_CERTS_URL,
    OREILLY_HOME_URL,
    OREILLY_SIGNUP_URL,
    SANDBOX_PRESETS,
    GemOReillyClient,
    build_gem_oreilly_html,
    validate_private_out_dir,
)

GEM_OREILLY_APP_CONTRACT: str = "gem-oreilly-app-compartment/v1.1"
OREILLY_LEDGER_CONTRACT: str = "gem-oreilly-ai-verification-ledger/v1.0"
DEFAULT_FOLIO_LIBRARY_DIR: Path = Path.home() / ".local" / "share" / "gem-oreilly-folio"
DEFAULT_LEDGER_FILENAME: str = "verification_ledger.json"
_INTERNAL_BASE: str = "http://gem.local/"

_ALLOWED_OREILLY_HOSTS: tuple[str, ...] = (
    "learning.oreilly.com",
    "oreilly.com",
    "oreillystatic.com",
    "pearsontestprep.com",
    "katacoda.com",
    "okta.com",
    "oktacdn.com",
    "auth0.com",
    "accounts.google.com",
    "login.microsoftonline.com",
)

AI_VERIFICATION_MISSIONS: tuple[dict[str, str], ...] = (
    {
        "id": "security_plus_kali",
        "badge": "SECURITY + LAB",
        "title": "Security+ Practice Exam & Kali Container Lab",
        "summary": "Boot the live Kali Linux container, run baseline forensic checks, and launch CompTIA Security+ practice questions.",
        "command": 'gem-oreilly sandbox open kali && gem-oreilly sandbox exec "uname -a && id" && gem-oreilly exam open security+ && gem-oreilly exam question --json',
        "open_url": CERT_PRESETS["security+"]["practice_url"],
    },
    {
        "id": "ai_engineering_skills",
        "badge": "AI COMPETENCY",
        "title": "AI Engineering & Agentic Coding Skill Plan",
        "summary": "Launch the 66-competency AI Engineering skill assessment so your AI assistant can study modules and verify mastery.",
        "command": "gem-oreilly exam open ai-engineering && gem-oreilly exam question --json",
        "open_url": CERT_PRESETS["ai-engineering"]["practice_url"],
    },
    {
        "id": "folio_systems_deep_read",
        "badge": "ZERO-CDP FOLIO",
        "title": "Deep-Read Designing Data-Intensive Applications",
        "summary": "Fetch the full EPUB spine into private scratch via Zero-CDP Folio and index chapters for 0-token citation lookups.",
        "command": 'gem-oreilly fetch "Designing Data-Intensive Applications" --out ~/.local/share/gem-oreilly-folio/ddia --json && gem-oreilly read ~/.local/share/gem-oreilly-folio/ddia --list',
        "open_url": OREILLY_HOME_URL,
    },
    {
        "id": "k8s_cloud_architect",
        "badge": "CLOUD + K8S",
        "title": "Kubernetes Live Cluster & AWS SAA-C03 Practice",
        "summary": "Start the interactive Kubernetes sandbox, verify cluster health via kubectl, and open AWS Solutions Architect practice prep.",
        "command": 'gem-oreilly sandbox open kubernetes && gem-oreilly sandbox exec "kubectl version --client" && gem-oreilly exam open aws-saa',
        "open_url": SANDBOX_PRESETS["kubernetes"]["url"],
    },
)

# Strict theme-neutral CSS (zero `background-color`, zero forbidden dark hexes)
OREILLY_APP_CSS: str = """
.gem-orly-toolbar {
    padding: 5px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.11);
}
.gem-orly-nav {
    padding: 4px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.09);
}
.gem-orly-pill {
    border-radius: 6px;
    padding: 3px 10px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
}
.gem-orly-pill:hover {
    border-color: alpha(#60A5FA, 0.60);
    background: alpha(#3B82F6, 0.14);
}
.gem-orly-pill-active {
    border-color: alpha(#EC4899, 0.78);
    background: alpha(#EC4899, 0.19);
    font-weight: 700;
}
.gem-orly-pill-primary {
    border-color: alpha(#60A5FA, 0.72);
    background: alpha(#3B82F6, 0.18);
    font-weight: 700;
}
.gem-orly-pill-signup {
    border-color: alpha(#EC4899, 0.80);
    background: alpha(#EC4899, 0.22);
    font-weight: 700;
}
.gem-orly-pill-pink:hover {
    border-color: alpha(#EC4899, 0.70);
    background: alpha(#EC4899, 0.16);
}
.gem-orly-hero {
    border-radius: 12px;
    padding: 14px 16px;
    border: 1px solid alpha(#EC4899, 0.40);
    background: linear-gradient(135deg, alpha(#3B82F6, 0.11), alpha(#EC4899, 0.11));
}
.gem-orly-card {
    border-radius: 10px;
    padding: 12px 14px;
    border: 1px solid alpha(@theme_fg_color, 0.13);
    background: alpha(@theme_fg_color, 0.032);
}
.gem-orly-card:hover {
    border-color: alpha(#60A5FA, 0.45);
    background: alpha(@theme_fg_color, 0.052);
}
.gem-orly-kpi {
    border-radius: 10px;
    padding: 10px 12px;
    border: 1px solid alpha(@theme_fg_color, 0.13);
    background: alpha(@theme_fg_color, 0.036);
}
.gem-orly-badge {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.20);
}
.gem-orly-badge-blue {
    border-color: alpha(#60A5FA, 0.60);
    color: #60A5FA;
}
.gem-orly-badge-pink {
    border-color: alpha(#EC4899, 0.60);
    color: #F472B6;
}
.gem-orly-mono {
    font-family: monospace;
    font-size: 12px;
}
"""


def _in_test_runner() -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_oreilly_allowed_url(url: str) -> bool:
    """Return True if ``url`` is a permitted internal Dojo or O'Reilly learning/signup/SSO URL."""
    raw = str(url or "").strip()
    if not raw:
        return False
    low = raw.lower()
    if low in (GEM_OREILLY_URI, "about:blank"):
        return True
    try:
        parsed = urlparse(raw)
    except ValueError:
        return False
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    if scheme == "http" and host == "gem.local":
        return True
    if scheme != "https" or not host:
        return False
    for suffix in _ALLOWED_OREILLY_HOSTS:
        if host == suffix or host.endswith("." + suffix):
            return True
    return False


def slugify_folio_dir_name(target: str) -> str:
    """Convert a book title, URL, or ISBN into a safe local private-scratch directory slug."""
    s = re.sub(r"[^A-Za-z0-9]+", "_", str(target or "").strip().lower()).strip("_")
    return (s[:48] or "oreilly_book")


def unique_sandbox_presets() -> list[tuple[str, dict[str, str]]]:
    """Return de-duplicated canonical sandbox presets (hiding alias duplicates like k8s)."""
    out: list[tuple[str, dict[str, str]]] = []
    seen_isbns: set[str] = set()
    for slug, info in SANDBOX_PRESETS.items():
        isbn = str(info.get("isbn") or slug)
        if isbn in seen_isbns:
            continue
        seen_isbns.add(isbn)
        out.append((slug, dict(info)))
    return out


def find_oreilly_launcher() -> Path | None:
    """Locate the standalone GEM O'Reilly executable (`/home/cowboy/bin/gem-oreilly`)."""
    cand = Path.home() / "bin" / "gem-oreilly"
    if cand.is_file() and os.access(cand, os.X_OK):
        return cand
    found = shutil.which("gem-oreilly")
    if found:
        return Path(found)
    dash = Path.home() / "bin" / "gem-dashboard"
    if dash.is_file() and os.access(dash, os.X_OK):
        return dash
    dash_path = shutil.which("gem-dashboard")
    return Path(dash_path) if dash_path else None


def launch_standalone_oreilly(url: str = "") -> tuple[bool, str]:
    """Launch or focus the standalone GEM O'Reilly window (`com.nuclide.gem.oreilly`), test-guarded."""
    if _in_test_runner():
        return False, "Skipped external GEM O'Reilly launch under test runner."
    launcher = find_oreilly_launcher()
    if launcher is None:
        return False, "Standalone gem-oreilly launcher not found on this host."
    clean_url = str(url or "").strip()
    if launcher.name == "gem-oreilly":
        cmd = [str(launcher), "app", clean_url] if clean_url else [str(launcher)]
    else:
        cmd = [str(launcher), "oreilly-window", clean_url] if clean_url else [str(launcher), "oreilly-window"]
    try:
        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True, f"Launched standalone GEM O'Reilly ({launcher.name})."
    except Exception as exc:
        return False, f"Failed to launch GEM O'Reilly: {exc}"


def list_local_folio_books(
    library_dir: Path | str | None = None,
    *,
    extra_roots: Sequence[Path | str] | None = None,
) -> list[dict[str, Any]]:
    """Scan private scratch directories for locally fetched Zero-CDP Folio books."""
    roots: list[Path] = []
    primary = Path(library_dir).expanduser() if library_dir is not None else DEFAULT_FOLIO_LIBRARY_DIR
    roots.append(primary)
    for r in (extra_roots or ()):
        roots.append(Path(r).expanduser())

    books: list[dict[str, Any]] = []
    seen_dirs: set[Path] = set()
    for root in roots:
        if not root.is_dir():
            continue
        try:
            validate_private_out_dir(root)
        except ValueError:
            continue
        candidates = [root] + sorted(p for p in root.iterdir() if p.is_dir())
        for cand in candidates:
            resolved = cand.resolve()
            if resolved in seen_dirs:
                continue
            html_files = sorted(list(resolved.glob("*.html")) + list(resolved.glob("*.xhtml")))
            mpath = resolved / "manifest.json"
            if not html_files and not mpath.is_file():
                continue
            seen_dirs.add(resolved)
            meta: dict[str, Any] = {}
            if mpath.is_file():
                try:
                    raw = json.loads(mpath.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        meta = raw
                except Exception:
                    meta = {}
            books.append(
                {
                    "book_dir": str(resolved),
                    "slug": resolved.name,
                    "title": str(meta.get("title") or resolved.name),
                    "isbn": str(meta.get("isbn") or ""),
                    "authors": list(meta.get("authors") or []),
                    "issued": str(meta.get("issued") or ""),
                    "chapter_count": len(html_files),
                    "url": str(meta.get("url") or ""),
                }
            )
    books.sort(key=lambda b: (b["title"].lower(), b["slug"].lower()))
    return books


# ---------------------------------------------------------------------------
# SHA-384 AI Assistant Course, Lab & Practice Exam Verification Ledger
# ---------------------------------------------------------------------------


class OReillyVerificationLedger:
    """Atomic, SHA-384-sealed transcript of an AI assistant's O'Reilly coursework & exam checks."""

    def __init__(self, ledger_path: Path | str | None = None) -> None:
        raw_path = (
            Path(ledger_path).expanduser()
            if ledger_path is not None
            else (DEFAULT_FOLIO_LIBRARY_DIR / DEFAULT_LEDGER_FILENAME)
        )
        self.path: Path = validate_private_out_dir(raw_path.parent) / raw_path.name
        self.entries: list[dict[str, Any]] = []
        self.chain_sha384: str = ""
        self.load()

    def _compute_seal(self, entries: Sequence[Mapping[str, Any]]) -> str:
        payload = {
            "contract": OREILLY_LEDGER_CONTRACT,
            "entries": list(entries),
        }
        return canonical_sha384(payload)

    def load(self) -> None:
        self.entries = []
        self.chain_sha384 = ""
        if not self.path.is_file():
            self.chain_sha384 = self._compute_seal(self.entries)
            return
        try:
            doc = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(doc, dict) and isinstance(doc.get("entries"), list):
                self.entries = [e for e in doc["entries"] if isinstance(e, dict)]
                self.chain_sha384 = str(doc.get("chain_sha384") or "")
        except Exception:
            self.entries = []
            self.chain_sha384 = ""

    def save(self) -> str:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.chain_sha384 = self._compute_seal(self.entries)
        envelope = {
            "contract": OREILLY_LEDGER_CONTRACT,
            "updated_at": _utc_now_iso(),
            "entry_count": len(self.entries),
            "entries": self.entries,
            "chain_sha384": self.chain_sha384,
            "constitutional": constitutional_metadata(),
        }
        fd, tmp_name = tempfile.mkstemp(prefix=".orly_ledger_", suffix=".json", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(envelope, fh, indent=2, ensure_ascii=True)
            os.chmod(tmp_name, 0o600)
            os.replace(tmp_name, self.path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        return self.chain_sha384

    def verify_integrity(self) -> dict[str, Any]:
        if not self.path.is_file():
            expected = self._compute_seal(self.entries)
            return {
                "ok": True,
                "persisted": False,
                "entry_count": len(self.entries),
                "chain_sha384": expected,
                "constitutional": constitutional_metadata(),
            }
        try:
            doc = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception as exc:
            return {"ok": False, "error": f"Corrupt ledger JSON: {exc}", "constitutional": constitutional_metadata()}
        stored = str(doc.get("chain_sha384") or "")
        raw_entries = doc.get("entries")
        if not isinstance(raw_entries, list):
            return {"ok": False, "error": "Missing entries list", "constitutional": constitutional_metadata()}
        expected = self._compute_seal(raw_entries)
        ok = bool(stored) and stored == expected
        return {
            "ok": ok,
            "persisted": True,
            "entry_count": len(raw_entries),
            "stored_sha384": stored,
            "expected_sha384": expected,
            "constitutional": constitutional_metadata(),
        }

    def _append_entry(self, kind: str, data: dict[str, Any]) -> dict[str, Any]:
        prev = self.entries[-1]["receipt_sha384"] if self.entries else "0" * 96
        entry_body = {
            "seq": len(self.entries) + 1,
            "kind": kind,
            "timestamp": _utc_now_iso(),
            "prev_sha384": prev,
            **data,
        }
        receipt = canonical_sha384(entry_body)
        entry = {**entry_body, "receipt_sha384": receipt}
        self.entries.append(entry)
        self.save()
        return entry

    def record_book_study(
        self,
        *,
        title: str,
        isbn: str = "",
        chapters: int = 0,
        out_dir: str = "",
    ) -> dict[str, Any]:
        return self._append_entry(
            "book_study",
            {
                "title": str(title or "Untitled"),
                "isbn": str(isbn or ""),
                "chapters": max(0, int(chapters)),
                "out_dir": str(out_dir or ""),
            },
        )

    def record_sandbox_run(
        self,
        *,
        sandbox: str,
        command: str,
        output_preview: str = "",
    ) -> dict[str, Any]:
        out_digest = hashlib.sha384(str(output_preview or "").encode("utf-8", errors="ignore")).hexdigest()[:24]
        return self._append_entry(
            "sandbox_run",
            {
                "sandbox": str(sandbox or "oreilly-sandbox"),
                "command": str(command or "")[:240],
                "output_sha384_prefix": out_digest,
                "output_chars": len(str(output_preview or "")),
            },
        )

    def record_exam_result(
        self,
        *,
        cert_slug: str = "",
        question_id: str = "",
        selected_index: int | None = None,
        verified_correct: bool | None = None,
        a_tau: int = 1,
        phi_4: float = 1.0,
    ) -> dict[str, Any]:
        return self._append_entry(
            "exam_check",
            {
                "cert_slug": str(cert_slug or "practice-exam"),
                "question_id": str(question_id or ""),
                "selected_index": selected_index,
                "verified_correct": verified_correct,
                "a_tau": int(a_tau),
                "phi_4": round(float(phi_4), 4),
            },
        )

    def summary(self, *, local_book_count: int = 0) -> dict[str, Any]:
        book_entries = [e for e in self.entries if e.get("kind") == "book_study"]
        sb_entries = [e for e in self.entries if e.get("kind") == "sandbox_run"]
        ex_entries = [e for e in self.entries if e.get("kind") == "exam_check"]
        ex_correct = sum(1 for e in ex_entries if e.get("verified_correct") is True)
        ex_graded = sum(1 for e in ex_entries if e.get("verified_correct") in (True, False))
        books_total = max(len(book_entries), int(local_book_count))
        acc = (ex_correct / ex_graded) if ex_graded > 0 else None

        if ex_correct >= 3 and len(sb_entries) >= 1 and books_total >= 1:
            level = "Course, Lab & Exam Verified"
        elif ex_correct >= 1:
            level = "Practice Exam Verified"
        elif len(sb_entries) >= 1 or books_total >= 1:
            level = "Course & Lab Active"
        else:
            level = "Ready to Onboard"

        integ = self.verify_integrity()
        return {
            "contract": OREILLY_LEDGER_CONTRACT,
            "books_studied": books_total,
            "book_receipts": len(book_entries),
            "sandbox_runs": len(sb_entries),
            "exam_questions_answered": len(ex_entries),
            "exam_questions_graded": ex_graded,
            "exam_questions_verified_correct": ex_correct,
            "exam_accuracy": round(acc, 4) if acc is not None else None,
            "verification_level": level,
            "integrity_ok": bool(integ.get("ok")),
            "chain_sha384": self.chain_sha384 or str(integ.get("chain_sha384") or ""),
            "ledger_path": str(self.path),
            "constitutional": constitutional_metadata(),
        }


def oreilly_compartment_status(library_dir: Path | str | None = None) -> dict[str, Any]:
    """Return structured 0-token status metadata for the native GEM O'Reilly compartment."""
    launcher = find_oreilly_launcher()
    lib_dir = Path(library_dir).expanduser() if library_dir is not None else DEFAULT_FOLIO_LIBRARY_DIR
    books = list_local_folio_books(library_dir=lib_dir)
    ledger = OReillyVerificationLedger(lib_dir / DEFAULT_LEDGER_FILENAME)
    profile_dir = default_webkit_profile_dir()
    return {
        "contract": GEM_OREILLY_APP_CONTRACT,
        "app_id": OREILLY_APP_ID,
        "uri": GEM_OREILLY_URI,
        "signup_url": OREILLY_SIGNUP_URL,
        "launcher_installed": launcher is not None,
        "launcher_path": str(launcher) if launcher is not None else "",
        "shared_profile_dir": str(profile_dir),
        "shared_profile_exists": profile_dir.is_dir(),
        "folio_library_dir": str(lib_dir),
        "local_folio_books": len(books),
        "sandbox_preset_count": len(unique_sandbox_presets()),
        "cert_preset_count": len(CERT_PRESETS),
        "verification": ledger.summary(local_book_count=len(books)),
        "constitutional": constitutional_metadata(),
    }


class GemOReillyAppView:
    """Native GTK3 + lazy WebKit2GTK compartment for GEM O'Reilly inside GEM."""

    MODES: tuple[tuple[str, str], ...] = (
        ("dojo", "Dojo Portal"),
        ("verify", "AI Verification"),
        ("folio", "Search & Folio"),
        ("sandboxes", "Sandboxes"),
        ("exams", "Cert Exams"),
    )

    def __init__(
        self,
        *,
        session_id: str = "default",
        library_dir: Path | str | None = None,
        client_factory: Callable[[], GemOReillyClient] | None = None,
        on_open_external_url: Callable[[str], None] | None = None,
        on_run_in_terminal: Callable[[str], None] | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk

        self._Gtk = Gtk
        self._GLib = GLib
        self.session_id = str(session_id or "default")
        self.library_dir = Path(library_dir).expanduser() if library_dir is not None else DEFAULT_FOLIO_LIBRARY_DIR
        self.ledger = OReillyVerificationLedger(self.library_dir / DEFAULT_LEDGER_FILENAME)
        self._client_factory = client_factory or (lambda: GemOReillyClient(auto_launch=False))
        self._on_open_external_url = on_open_external_url
        self._on_run_in_terminal = on_run_in_terminal
        self._on_status = on_status

        self._active_mode: str = "dojo"
        self._current_url: str = GEM_OREILLY_URI
        self._webview: Any = None
        self._webkit_loaded: bool = False
        self._destroyed: bool = False
        self._selected_book_dir: Path | None = None
        self._selected_chapter_files: list[str] = []
        self._last_exam_question: dict[str, Any] = {}
        self._active_sandbox_slug: str = "kali"
        self._active_cert_slug: str = "security+"

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_hexpand(True)
        root.set_vexpand(True)
        root.connect("destroy", lambda *_: self.stop())
        self.widget = root

        # ---- Top Toolbar ----
        tbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tbar.get_style_context().add_class("gem-orly-toolbar")

        title_lbl = Gtk.Label(xalign=0.0)
        title_lbl.set_markup(
            "<b>GEM O'Reilly</b>  <span alpha='65%'>AI Courses, Sandboxes &amp; Verification</span>"
        )
        tbar.pack_start(title_lbl, False, False, 4)

        self._mode_buttons: dict[str, Any] = {}
        for mid, mlabel in self.MODES:
            btn = Gtk.Button(label=mlabel)
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.get_style_context().add_class("gem-orly-pill")
            btn.connect("clicked", lambda _b, m=mid: self.set_mode(m))
            tbar.pack_start(btn, False, False, 0)
            self._mode_buttons[mid] = btn

        self._status_lbl = Gtk.Label(label="Dojo Ready", xalign=1.0)
        self._status_lbl.set_opacity(0.76)
        tbar.pack_end(self._status_lbl, False, False, 6)

        b_standalone = Gtk.Button(label="Open Standalone")
        b_standalone.set_relief(Gtk.ReliefStyle.NONE)
        b_standalone.get_style_context().add_class("gem-orly-pill")
        b_standalone.get_style_context().add_class("gem-orly-pill-primary")
        b_standalone.connect("clicked", lambda *_: self.open_standalone())
        tbar.pack_end(b_standalone, False, False, 0)

        b_signup_top = Gtk.Button(label="Sign Up for O'Reilly")
        b_signup_top.set_relief(Gtk.ReliefStyle.NONE)
        b_signup_top.get_style_context().add_class("gem-orly-pill")
        b_signup_top.get_style_context().add_class("gem-orly-pill-signup")
        b_signup_top.connect("clicked", lambda *_: self.open_url(OREILLY_SIGNUP_URL))
        tbar.pack_end(b_signup_top, False, False, 0)

        root.pack_start(tbar, False, False, 0)

        # ---- 5-Mode Stack ----
        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self._stack.set_hexpand(True)
        self._stack.set_vexpand(True)

        self._stack.add_named(self._build_dojo_page(), "dojo")
        self._stack.add_named(self._build_verify_page(), "verify")
        self._stack.add_named(self._build_folio_page(), "folio")
        self._stack.add_named(self._build_sandboxes_page(), "sandboxes")
        self._stack.add_named(self._build_exams_page(), "exams")

        root.pack_start(self._stack, True, True, 0)
        self._sync_mode_pills()
        self.refresh_local_folio_books()
        self.refresh_verification_view()

    # ------------------------------------------------------------------
    # Mode 1: Dojo Portal (Embedded WebKit2GTK + Pure-GTK3 Onboarding Fallback)
    # ------------------------------------------------------------------

    def _build_dojo_page(self) -> Any:
        Gtk = self._Gtk
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        nav = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        nav.get_style_context().add_class("gem-orly-nav")

        for lbl, cb in (
            ("<", self._web_back),
            (">", self._web_forward),
            ("Reload", self._web_reload),
            ("Dojo Home", lambda: self.open_url(GEM_OREILLY_URI)),
            ("Sign In", lambda: self.open_url(OREILLY_HOME_URL)),
        ):
            b = Gtk.Button(label=lbl)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.get_style_context().add_class("gem-orly-pill")
            b.connect("clicked", lambda _btn, fn=cb: fn())
            nav.pack_start(b, False, False, 0)

        self._url_entry = Gtk.Entry()
        self._url_entry.set_text(GEM_OREILLY_URI)
        self._url_entry.set_placeholder_text("gem://oreilly, https://www.oreilly.com/online-learning/, or https://learning.oreilly.com/...")
        self._url_entry.connect("activate", lambda *_: self.open_url(self._url_entry.get_text()))
        nav.pack_start(self._url_entry, True, True, 4)

        b_go = Gtk.Button(label="Go")
        b_go.set_relief(Gtk.ReliefStyle.NONE)
        b_go.get_style_context().add_class("gem-orly-pill")
        b_go.connect("clicked", lambda *_: self.open_url(self._url_entry.get_text()))
        nav.pack_start(b_go, False, False, 0)

        page.pack_start(nav, False, False, 0)

        self._dojo_stack = Gtk.Stack()
        self._dojo_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._dojo_stack.set_transition_duration(110)
        self._dojo_stack.set_hexpand(True)
        self._dojo_stack.set_vexpand(True)

        self._dojo_stack.add_named(self._build_dojo_fallback(), "fallback")

        self._web_host = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._web_host.set_hexpand(True)
        self._web_host.set_vexpand(True)
        self._dojo_stack.add_named(self._web_host, "live")
        self._dojo_stack.set_visible_child_name("fallback")

        page.pack_start(self._dojo_stack, True, True, 0)
        return page

    def _build_dojo_fallback(self) -> Any:
        Gtk = self._Gtk
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_border_width(16)
        outer.set_halign(Gtk.Align.CENTER)
        outer.set_valign(Gtk.Align.START)

        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        hero.get_style_context().add_class("gem-orly-hero")
        hero.set_size_request(780, -1)

        t = Gtk.Label(xalign=0.0)
        t.set_markup("<big><b>Train &amp; Verify Your AI Assistant on O'Reilly</b></big>")
        d = Gtk.Label(
            label=(
                "Sign up or sign in once with your own O'Reilly Learning membership inside GEM. "
                "Your AI assistant gets direct Zero-CDP access to 60,000+ books, courses, live "
                "xterm.js container labs (Kali, Kubernetes, PyTorch), and certification practice "
                "exams with tamper-evident SHA-384 competency receipts."
            ),
            xalign=0.0,
        )
        d.set_line_wrap(True)
        d.set_max_width_chars(86)
        d.set_opacity(0.86)
        hero.pack_start(t, False, False, 0)
        hero.pack_start(d, False, False, 0)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        for lbl, cb, cls in (
            ("Sign Up for O'Reilly", lambda: self.open_url(OREILLY_SIGNUP_URL), "gem-orly-pill-signup"),
            ("Sign In / Open Dojo", lambda: self._mount_webkit_and_load(GEM_OREILLY_URI), "gem-orly-pill-primary"),
            ("AI Verification Transcript", lambda: self.set_mode("verify"), ""),
            ("Search & Folio Books", lambda: self.set_mode("folio"), ""),
            ("Live Sandboxes", lambda: self.set_mode("sandboxes"), ""),
        ):
            b = Gtk.Button(label=lbl)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.get_style_context().add_class("gem-orly-pill")
            if cls:
                b.get_style_context().add_class(cls)
            b.connect("clicked", lambda _btn, fn=cb: fn())
            row.pack_start(b, False, False, 0)
        hero.pack_start(row, False, False, 4)
        outer.pack_start(hero, False, False, 0)

        # Quick summary strip for Sandboxes + Certs
        grid = Gtk.FlowBox()
        grid.set_selection_mode(Gtk.SelectionMode.NONE)
        grid.set_homogeneous(True)
        grid.set_max_children_per_line(3)
        grid.set_min_children_per_line(1)
        grid.set_column_spacing(10)
        grid.set_row_spacing(10)

        for slug, info in unique_sandbox_presets()[:3]:
            c = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            c.get_style_context().add_class("gem-orly-card")
            b_lbl = Gtk.Label(label=f"SANDBOX · {slug.upper()}", xalign=0.0)
            b_lbl.get_style_context().add_class("gem-orly-badge-blue")
            ct = Gtk.Label(xalign=0.0)
            ct.set_markup(f"<b>{self._GLib.markup_escape_text(info['title'])}</b>")
            cd = Gtk.Label(label=info["summary"], xalign=0.0)
            cd.set_line_wrap(True)
            cd.set_max_width_chars(30)
            cd.set_opacity(0.75)
            go_btn = Gtk.Button(label="Launch Sandbox")
            go_btn.set_relief(Gtk.ReliefStyle.NONE)
            go_btn.get_style_context().add_class("gem-orly-pill")
            go_btn.connect("clicked", lambda _b, u=info["url"]: self.open_url(u))
            c.pack_start(b_lbl, False, False, 0)
            c.pack_start(ct, False, False, 0)
            c.pack_start(cd, False, False, 0)
            c.pack_end(go_btn, False, False, 2)
            grid.add(c)

        outer.pack_start(grid, False, False, 0)
        sc.add(outer)
        return sc

    # ------------------------------------------------------------------
    # Mode 2: AI Assistant Coursework & Competency Verification Tab
    # ------------------------------------------------------------------

    def _build_verify_page(self) -> Any:
        Gtk = self._Gtk
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_border_width(14)

        # Onboarding + Sign-Up Hero
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        hero.get_style_context().add_class("gem-orly-hero")
        hl = Gtk.Label(xalign=0.0)
        hl.set_markup(
            "<big><b>AI Assistant Coursework &amp; Competency Verification</b></big>  "
            "<span alpha='68%'>SHA-384 Sealed Transcript</span>"
        )
        hd = Gtk.Label(
            label=(
                "Connect an O'Reilly Learning account so your AI assistant can study courses, "
                "read technical books locally via Zero-CDP Folio, execute live container labs, "
                "and answer practice certification exams. Every completed step seals a verifiable "
                "SHA-384 receipt into your local GEM transcript."
            ),
            xalign=0.0,
        )
        hd.set_line_wrap(True)
        hd.set_max_width_chars(92)
        hd.set_opacity(0.85)
        hero.pack_start(hl, False, False, 0)
        hero.pack_start(hd, False, False, 0)

        hbtns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        for lbl, cb, cls in (
            ("Sign Up for O'Reilly Learning", lambda: self.open_url(OREILLY_SIGNUP_URL), "gem-orly-pill-signup"),
            ("Sign In to Existing Account", lambda: self.open_url(OREILLY_HOME_URL), "gem-orly-pill-primary"),
            ("Verify SHA-384 Seal", self.verify_transcript_seal, ""),
            ("Refresh Transcript", self.refresh_verification_view, ""),
        ):
            b = Gtk.Button(label=lbl)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.get_style_context().add_class("gem-orly-pill")
            if cls:
                b.get_style_context().add_class(cls)
            b.connect("clicked", lambda _btn, fn=cb: fn())
            hbtns.pack_start(b, False, False, 0)
        hero.pack_start(hbtns, False, False, 2)
        outer.pack_start(hero, False, False, 0)

        # 4 Grounded Competency KPI Cards
        kpi_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        kpi_row.set_homogeneous(True)
        self._kpi_labels: dict[str, Any] = {}
        for key, title in (
            ("books", "Books & Courses"),
            ("sandboxes", "Live Sandbox Runs"),
            ("exams", "Practice Exams Verified"),
            ("seal", "Verification Status"),
        ):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            card.get_style_context().add_class("gem-orly-kpi")
            kl = Gtk.Label(label=title, xalign=0.0)
            kl.set_opacity(0.72)
            val = Gtk.Label(label="0", xalign=0.0)
            card.pack_start(kl, False, False, 0)
            card.pack_start(val, False, False, 0)
            kpi_row.pack_start(card, True, True, 0)
            self._kpi_labels[key] = val
        outer.pack_start(kpi_row, False, False, 0)

        # 1-Click AI Verification Missions
        mh = Gtk.Label(xalign=0.0)
        mh.set_markup(
            "<b>1-Click AI Assistant Verification Missions</b>  "
            "<span alpha='68%'>Dispatch straight into GEM's active AI terminal or open in Dojo</span>"
        )
        outer.pack_start(mh, False, False, 0)

        mflow = Gtk.FlowBox()
        mflow.set_selection_mode(Gtk.SelectionMode.NONE)
        mflow.set_homogeneous(True)
        mflow.set_max_children_per_line(2)
        mflow.set_min_children_per_line(1)
        mflow.set_column_spacing(10)
        mflow.set_row_spacing(10)

        for mission in AI_VERIFICATION_MISSIONS:
            mc = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            mc.get_style_context().add_class("gem-orly-card")
            mb = Gtk.Label(label=mission["badge"], xalign=0.0)
            mb.get_style_context().add_class("gem-orly-badge-pink")
            mt = Gtk.Label(xalign=0.0)
            mt.set_markup(f"<b>{self._GLib.markup_escape_text(mission['title'])}</b>")
            md = Gtk.Label(label=mission["summary"], xalign=0.0)
            md.set_line_wrap(True)
            md.set_max_width_chars(46)
            md.set_opacity(0.78)

            mrow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            b_run = Gtk.Button(label="Run with AI Assistant")
            b_run.set_relief(Gtk.ReliefStyle.NONE)
            b_run.get_style_context().add_class("gem-orly-pill")
            b_run.get_style_context().add_class("gem-orly-pill-primary")
            b_run.connect("clicked", lambda _b, m=mission: self.dispatch_ai_mission(m["id"]))
            mrow.pack_start(b_run, False, False, 0)

            b_open = Gtk.Button(label="Open in Dojo")
            b_open.set_relief(Gtk.ReliefStyle.NONE)
            b_open.get_style_context().add_class("gem-orly-pill")
            b_open.connect("clicked", lambda _b, u=mission["open_url"]: self.open_url(u))
            mrow.pack_start(b_open, False, False, 0)

            mc.pack_start(mb, False, False, 0)
            mc.pack_start(mt, False, False, 0)
            mc.pack_start(md, False, False, 0)
            mc.pack_end(mrow, False, False, 2)
            mflow.add(mc)

        outer.pack_start(mflow, False, False, 0)

        # Receipt Log
        lh = Gtk.Label(xalign=0.0)
        lh.set_markup("<b>SHA-384 Verification Receipt Log</b>  <span alpha='68%'>Tamper-evident local transcript</span>")
        outer.pack_start(lh, False, False, 0)

        lsc = Gtk.ScrolledWindow()
        lsc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        lsc.set_size_request(-1, 170)
        self._verify_log_tv = Gtk.TextView()
        self._verify_log_tv.set_editable(False)
        self._verify_log_tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._verify_log_tv.get_style_context().add_class("gem-orly-mono")
        lsc.add(self._verify_log_tv)
        outer.pack_start(lsc, True, True, 0)

        note = Gtk.Label(
            label=(
                "Scope: Personal AI-assistant coursework, sandbox execution, and practice-exam benchmarking "
                "on your own O'Reilly Learning account. Human sign-in required (ABSTAIN_HUMAN_REQUIRED on "
                "login, 2FA, CAPTCHA, and proctored gates)."
            ),
            xalign=0.0,
        )
        note.set_line_wrap(True)
        note.set_opacity(0.64)
        outer.pack_start(note, False, False, 0)

        sc.add(outer)
        return sc

    def refresh_verification_view(self) -> dict[str, Any]:
        self.ledger.load()
        books = list_local_folio_books(library_dir=self.library_dir)
        s = self.ledger.summary(local_book_count=len(books))

        self._kpi_labels["books"].set_markup(f"<big><b>{s['books_studied']}</b></big>")
        self._kpi_labels["sandboxes"].set_markup(f"<big><b>{s['sandbox_runs']}</b></big>")
        if s["exam_questions_graded"] > 0:
            pct = int(round((s["exam_accuracy"] or 0.0) * 100))
            ex_txt = f"{s['exam_questions_verified_correct']}/{s['exam_questions_graded']} ({pct}%)"
        else:
            ex_txt = f"{s['exam_questions_answered']} answered"
        self._kpi_labels["exams"].set_markup(f"<big><b>{self._GLib.markup_escape_text(ex_txt)}</b></big>")

        seal_short = str(s.get("chain_sha384") or "")[:16]
        seal_state = "OK" if s.get("integrity_ok") else "MISMATCH"
        self._kpi_labels["seal"].set_markup(
            f"<b>{self._GLib.markup_escape_text(s['verification_level'])}</b>\n"
            f"<span alpha='68%' font_family='monospace'>{seal_state} · {seal_short}</span>"
        )

        lines: list[str] = [
            f"Ledger: {s['ledger_path']} | Integrity: {seal_state} | Chain SHA-384: {s['chain_sha384'][:32]}...",
        ]
        if not self.ledger.entries:
            lines.append(
                "\nNo receipts recorded yet. Sign up or sign in to O'Reilly Learning, then fetch a Folio book, "
                "run a live sandbox command, or answer a practice exam question to mint your first SHA-384 receipt."
            )
        else:
            lines.append("")
            for ent in reversed(self.ledger.entries[-30:]):
                seq = ent.get("seq")
                ts = ent.get("timestamp", "")
                kind = ent.get("kind", "")
                rcpt = str(ent.get("receipt_sha384") or "")[:14]
                if kind == "book_study":
                    detail = f"BOOK  {ent.get('title')} ({ent.get('chapters', 0)} ch, ISBN {ent.get('isbn') or 'n/a'})"
                elif kind == "sandbox_run":
                    detail = f"LAB   [{ent.get('sandbox')}] $ {ent.get('command')}"
                elif kind == "exam_check":
                    vc = ent.get("verified_correct")
                    tag = "PASS" if vc is True else ("MISS" if vc is False else "LOG")
                    detail = (
                        f"EXAM  [{ent.get('cert_slug')}] {tag} Q={ent.get('question_id') or '-'} "
                        f"choice={ent.get('selected_index')} A_tau={ent.get('a_tau')} Phi4={ent.get('phi_4')}"
                    )
                else:
                    detail = f"{kind.upper()}"
                lines.append(f"#{seq:03d} {ts} | {detail} | sha384:{rcpt}")
        self._verify_log_tv.get_buffer().set_text("\n".join(lines))
        return s

    def verify_transcript_seal(self) -> dict[str, Any]:
        res = self.ledger.verify_integrity()
        self.refresh_verification_view()
        if res.get("ok"):
            self._emit_status(f"SHA-384 transcript verified ({res.get('entry_count', 0)} receipts intact).")
        else:
            self._emit_status(f"Transcript verification warning: {res.get('error', 'seal mismatch')}")
        return res

    def dispatch_ai_mission(self, mission_id: str) -> dict[str, Any]:
        mission = next((m for m in AI_VERIFICATION_MISSIONS if m["id"] == mission_id), None)
        if mission is None:
            return {"ok": False, "error": f"Unknown mission: {mission_id}"}
        cmd = mission["command"]
        if _in_test_runner():
            self._emit_status(f"AI mission ready (test mode): {mission['title']}")
            return {"ok": True, "dispatched": False, "mission": mission}
        if self._on_run_in_terminal is not None:
            try:
                self._on_run_in_terminal(cmd)
                self._emit_status(f"Sent '{mission['title']}' to GEM AI Terminal.")
                return {"ok": True, "dispatched": True, "mission": mission}
            except Exception as exc:
                self._emit_status(f"Terminal dispatch failed: {exc}")
                return {"ok": False, "error": str(exc), "mission": mission}
        self._emit_status(f"Run in terminal: {cmd}")
        return {"ok": True, "dispatched": False, "mission": mission}

    # ------------------------------------------------------------------
    # WebKit2GTK Helpers (Shared Signed-In Profile)
    # ------------------------------------------------------------------

    def _ensure_webkit(self) -> Any:
        if self._webview is not None:
            return self._webview
        if _in_test_runner():
            return None
        try:
            import gi

            wk_mod = None
            for ver in ("4.1", "4.0"):
                try:
                    gi.require_version("WebKit2", ver)
                    from gi.repository import WebKit2 as _WK

                    wk_mod = _WK
                    break
                except Exception:
                    continue
            if wk_mod is None:
                return None

            prof_dir = default_webkit_profile_dir()
            data_dir = prof_dir / "data"
            cache_dir = prof_dir / "cache"
            data_dir.mkdir(parents=True, exist_ok=True)
            cache_dir.mkdir(parents=True, exist_ok=True)
            try:
                wdm = wk_mod.WebsiteDataManager(
                    base_data_directory=str(data_dir),
                    base_cache_directory=str(cache_dir),
                )
                ctx = wk_mod.WebContext.new_with_website_data_manager(wdm)
                cm = ctx.get_cookie_manager()
                if cm is not None and hasattr(cm, "set_persistent_storage"):
                    cm.set_persistent_storage(
                        str(prof_dir / "cookies.sqlite"),
                        wk_mod.CookiePersistentStorage.SQLITE,
                    )
            except Exception:
                ctx = wk_mod.WebContext.new_ephemeral()

            wv = wk_mod.WebView.new_with_context(ctx)
            wv.set_hexpand(True)
            wv.set_vexpand(True)
            wv.connect("decide-policy", self._on_decide_policy)
            wv.connect("notify::uri", self._on_uri_changed)

            for child in list(self._web_host.get_children()):
                self._web_host.remove(child)
            self._web_host.pack_start(wv, True, True, 0)
            wv.show_all()
            self._webview = wv
            return wv
        except Exception as exc:
            self._emit_status(f"WebKit2GTK fallback active ({exc})")
            return None

    def _on_decide_policy(self, _webview: Any, decision: Any, decision_type: Any) -> bool:
        try:
            nav_type = int(decision_type)
            if nav_type not in (0, 1):
                return False
            req = decision.get_request() if hasattr(decision, "get_request") else None
            uri = str(req.get_uri() if req is not None else "")
            if not uri:
                return False
            parsed = urlparse(uri)
            if parsed.scheme == "http" and (parsed.hostname or "").lower() == "gem.local":
                if parsed.path in ("", "/", "/oreilly"):
                    decision.ignore()
                    self._GLib.idle_add(self._load_dojo_html)
                    return True
                if parsed.path == "/session":
                    decision.ignore()
                    if self._on_open_external_url is not None:
                        self._on_open_external_url("gem://session")
                    return True
            if is_oreilly_allowed_url(uri):
                return False
            decision.ignore()
            if self._on_open_external_url is not None and uri.startswith(("http://", "https://")):
                self._on_open_external_url(uri)
                self._emit_status(f"Routed external link to GEM Browser: {uri[:64]}")
            return True
        except Exception:
            return False

    def _on_uri_changed(self, wv: Any, *_args: Any) -> None:
        try:
            u = str(wv.get_uri() or "")
            if u.startswith(_INTERNAL_BASE):
                self._current_url = GEM_OREILLY_URI
            elif u:
                self._current_url = u
            self._url_entry.set_text(self._current_url)
        except Exception:
            pass

    def _load_dojo_html(self) -> bool:
        wv = self._ensure_webkit()
        if wv is None:
            return False
        self._current_url = GEM_OREILLY_URI
        self._url_entry.set_text(GEM_OREILLY_URI)
        wv.load_html(build_gem_oreilly_html(self.session_id), _INTERNAL_BASE)
        self._dojo_stack.set_visible_child_name("live")
        self._webkit_loaded = True
        self._emit_status("GEM O'Reilly Dojo loaded (shared WebKit profile)")
        return False

    def _mount_webkit_and_load(self, url: str) -> None:
        target = str(url or GEM_OREILLY_URI).strip() or GEM_OREILLY_URI
        if _in_test_runner():
            self._current_url = target
            self._url_entry.set_text(target)
            self._emit_status(f"Dojo target ready: {target}")
            return
        wv = self._ensure_webkit()
        if wv is None:
            self._dojo_stack.set_visible_child_name("fallback")
            self._emit_status("WebKit2GTK unavailable; use Open Standalone or native tabs.")
            return
        if target.lower() in (GEM_OREILLY_URI, "http://gem.local/oreilly", "http://gem.local/"):
            self._load_dojo_html()
            return
        if not is_oreilly_allowed_url(target):
            if self._on_open_external_url is not None and target.startswith(("http://", "https://")):
                self._on_open_external_url(target)
                self._emit_status(f"Opened non-O'Reilly URL in GEM Browser: {target[:60]}")
            else:
                self._emit_status("Blocked non-O'Reilly URL inside Dojo compartment.")
            return
        self._current_url = target
        self._url_entry.set_text(target)
        wv.load_uri(target)
        self._dojo_stack.set_visible_child_name("live")
        self._webkit_loaded = True
        self._emit_status(f"Loading {target[:70]}")

    def _web_back(self) -> None:
        if self._webview is not None and self._webview.can_go_back():
            self._webview.go_back()

    def _web_forward(self) -> None:
        if self._webview is not None and self._webview.can_go_forward():
            self._webview.go_forward()

    def _web_reload(self) -> None:
        if self._webview is not None:
            if self._current_url == GEM_OREILLY_URI:
                self._load_dojo_html()
            else:
                self._webview.reload()
        else:
            self._mount_webkit_and_load(self._current_url)

    # ------------------------------------------------------------------
    # Mode 3: Search & Zero-CDP Folio Local Library Reader
    # ------------------------------------------------------------------

    def _build_folio_page(self) -> Any:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.set_border_width(10)

        sbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._search_entry = Gtk.Entry()
        self._search_entry.set_placeholder_text("Search O'Reilly books, courses, sandboxes, labs, or certifications...")
        self._search_entry.connect("activate", lambda *_: self.run_search())
        sbar.pack_start(self._search_entry, True, True, 0)

        self._format_combo = Gtk.ComboBoxText()
        for fid, flbl in (
            ("all", "All Formats"),
            ("book", "Books (Folio)"),
            ("certification", "Certifications"),
            ("sandbox", "Sandboxes"),
            ("lab", "Interactive Labs"),
            ("video", "Courses"),
        ):
            self._format_combo.append(fid, flbl)
        self._format_combo.set_active_id("book")
        sbar.pack_start(self._format_combo, False, False, 0)

        b_search = Gtk.Button(label="Search O'Reilly")
        b_search.set_relief(Gtk.ReliefStyle.NONE)
        b_search.get_style_context().add_class("gem-orly-pill")
        b_search.get_style_context().add_class("gem-orly-pill-primary")
        b_search.connect("clicked", lambda *_: self.run_search())
        sbar.pack_start(b_search, False, False, 0)

        outer.pack_start(sbar, False, False, 0)

        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_position(410)

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        res_hdr = Gtk.Label(xalign=0.0)
        res_hdr.set_markup("<b>Live Search Results</b>  <span alpha='65%'>Zero-CDP Folio</span>")
        left.pack_start(res_hdr, False, False, 0)

        res_sc = Gtk.ScrolledWindow()
        res_sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        res_sc.set_size_request(-1, 200)
        self._search_results_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        hint_lbl = Gtk.Label(
            label="Enter a query to search O'Reilly via the live GEM Browser / GEM O'Reilly bridge.",
            xalign=0.0,
        )
        hint_lbl.set_line_wrap(True)
        hint_lbl.set_opacity(0.68)
        self._search_results_box.pack_start(hint_lbl, False, False, 2)
        res_sc.add(self._search_results_box)
        left.pack_start(res_sc, True, True, 0)

        lib_hdr_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        lib_hdr = Gtk.Label(xalign=0.0)
        lib_hdr.set_markup(
            f"<b>Local Folio Library</b>  <span alpha='65%'>{self._GLib.markup_escape_text(str(self.library_dir))}</span>"
        )
        lib_hdr_row.pack_start(lib_hdr, True, True, 0)

        b_ref_lib = Gtk.Button(label="Refresh")
        b_ref_lib.set_relief(Gtk.ReliefStyle.NONE)
        b_ref_lib.get_style_context().add_class("gem-orly-pill")
        b_ref_lib.connect("clicked", lambda *_: self.refresh_local_folio_books())
        lib_hdr_row.pack_end(b_ref_lib, False, False, 0)
        left.pack_start(lib_hdr_row, False, False, 0)

        lib_sc = Gtk.ScrolledWindow()
        lib_sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._folio_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        lib_sc.add(self._folio_list_box)
        left.pack_start(lib_sc, True, True, 0)

        paned.pack1(left, True, False)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        r_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)

        self._reader_title_lbl = Gtk.Label(label="Select a local Folio book to read chapters (0 tokens)", xalign=0.0)
        self._reader_title_lbl.set_ellipsize(3)
        r_bar.pack_start(self._reader_title_lbl, True, True, 0)

        self._chapter_combo = Gtk.ComboBoxText()
        self._chapter_combo.connect("changed", self._on_chapter_selected)
        r_bar.pack_start(self._chapter_combo, False, False, 0)
        right.pack_start(r_bar, False, False, 0)

        g_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._grep_entry = Gtk.Entry()
        self._grep_entry.set_placeholder_text("Grep keyword across all chapters of active book...")
        self._grep_entry.connect("activate", lambda *_: self.grep_selected_book())
        g_bar.pack_start(self._grep_entry, True, True, 0)

        b_grep = Gtk.Button(label="Grep")
        b_grep.set_relief(Gtk.ReliefStyle.NONE)
        b_grep.get_style_context().add_class("gem-orly-pill")
        b_grep.connect("clicked", lambda *_: self.grep_selected_book())
        g_bar.pack_start(b_grep, False, False, 0)
        right.pack_start(g_bar, False, False, 0)

        r_sc = Gtk.ScrolledWindow()
        r_sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._reader_tv = Gtk.TextView()
        self._reader_tv.set_editable(False)
        self._reader_tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._reader_tv.set_left_margin(10)
        self._reader_tv.set_right_margin(10)
        self._reader_tv.set_top_margin(8)
        self._reader_tv.set_bottom_margin(8)
        r_sc.add(self._reader_tv)
        right.pack_start(r_sc, True, True, 0)

        paned.pack2(right, True, True)
        outer.pack_start(paned, True, True, 0)
        return outer

    def refresh_local_folio_books(self) -> list[dict[str, Any]]:
        Gtk = self._Gtk
        books = list_local_folio_books(library_dir=self.library_dir)
        for child in list(self._folio_list_box.get_children()):
            self._folio_list_box.remove(child)
        if not books:
            empty = Gtk.Label(
                label=(
                    "No locally fetched Folio books yet. Sign in to O'Reilly, search above and click 'Fetch Folio', "
                    "or run `gem-oreilly fetch \"<title>\" --out ~/.local/share/gem-oreilly-folio/<slug>`."
                ),
                xalign=0.0,
            )
            empty.set_line_wrap(True)
            empty.set_opacity(0.68)
            self._folio_list_box.pack_start(empty, False, False, 4)
        else:
            for b in books:
                card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                card.get_style_context().add_class("gem-orly-card")
                col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                tl = Gtk.Label(xalign=0.0)
                tl.set_markup(f"<b>{self._GLib.markup_escape_text(b['title'])}</b>")
                tl.set_ellipsize(3)
                sub = Gtk.Label(
                    label=f"{b['chapter_count']} chapters" + (f" · ISBN {b['isbn']}" if b.get("isbn") else ""),
                    xalign=0.0,
                )
                sub.set_opacity(0.72)
                col.pack_start(tl, False, False, 0)
                col.pack_start(sub, False, False, 0)
                card.pack_start(col, True, True, 0)

                open_btn = Gtk.Button(label="Read")
                open_btn.set_relief(Gtk.ReliefStyle.NONE)
                open_btn.get_style_context().add_class("gem-orly-pill")
                open_btn.connect("clicked", lambda _btn, p=Path(b["book_dir"]): self.open_local_book(p))
                card.pack_end(open_btn, False, False, 0)
                self._folio_list_box.pack_start(card, False, False, 0)
        self._folio_list_box.show_all()
        return books

    def open_local_book(self, book_dir: Path | str) -> dict[str, Any]:
        bdir = Path(book_dir).expanduser().resolve()
        listed = GemOReillyClient.read_book(bdir, list_only=True)
        if not listed.get("ok"):
            self._emit_status(str(listed.get("error") or "Unable to read local book"))
            return listed
        self._selected_book_dir = bdir
        self._reader_title_lbl.set_text(
            f"{listed.get('title', bdir.name)} ({listed.get('chapter_count', 0)} chapters)"
        )
        self._chapter_combo.remove_all()
        self._selected_chapter_files = []
        for ch in listed.get("chapters") or []:
            idx = int(ch.get("index", 0))
            heading = str(ch.get("heading") or ch.get("file") or f"Chapter {idx}")[:42]
            self._chapter_combo.append(str(idx), f"{idx:02d}: {heading}")
            self._selected_chapter_files.append(str(ch.get("file") or ""))
        if self._selected_chapter_files:
            self._chapter_combo.set_active(0)
        res = GemOReillyClient.read_book(bdir, max_chars=16000)
        self._set_reader_text(str(res.get("text") or res.get("error") or ""))
        self._emit_status(f"Opened local Folio book: {listed.get('title', bdir.name)}")
        return listed

    def _on_chapter_selected(self, combo: Any) -> None:
        if self._selected_book_dir is None:
            return
        cid = combo.get_active_id()
        if cid is None:
            return
        res = GemOReillyClient.read_book(self._selected_book_dir, chapter=str(cid), max_chars=24000)
        self._set_reader_text(str(res.get("text") or res.get("error") or ""))

    def grep_selected_book(self, keyword: str | None = None) -> dict[str, Any]:
        kw = str(keyword if keyword is not None else self._grep_entry.get_text()).strip()
        if not kw or self._selected_book_dir is None:
            return {"ok": False, "error": "Select a local book and enter a keyword first."}
        res = GemOReillyClient.read_book(self._selected_book_dir, grep=kw)
        if not res.get("ok"):
            self._set_reader_text(str(res.get("error") or "Grep failed."))
            return res
        lines = [f"Grep '{kw}' in {res.get('title')}: {res.get('match_count', 0)} matching chapter(s)\n"]
        for m in res.get("matches") or []:
            lines.append(f"[{m.get('index', 0):02d}] {m.get('file')}\n  {m.get('snippet')}\n")
        self._set_reader_text("\n".join(lines))
        self._emit_status(f"Found {res.get('match_count', 0)} chapter match(es) for '{kw}'")
        return res

    def _set_reader_text(self, text: str) -> None:
        self._reader_tv.get_buffer().set_text(str(text or ""))

    def run_search(self, query: str | None = None, fmt: str | None = None) -> None:
        q = str(query if query is not None else self._search_entry.get_text()).strip()
        if not q:
            self._emit_status("Enter an O'Reilly search query first.")
            return
        sel_fmt = str(fmt if fmt is not None else (self._format_combo.get_active_id() or "all")).strip()
        formats = None if sel_fmt in ("", "all") else [sel_fmt]
        if _in_test_runner():
            self._emit_status(f"Search queued (test mode): {q} [{sel_fmt}]")
            return
        self._emit_status(f"Searching O'Reilly for '{q}'...")

        def _worker() -> None:
            try:
                res = self._client_factory().search(q, formats=formats, limit=12)
            except Exception as exc:
                res = {"ok": False, "error": str(exc)}
            if not self._destroyed:
                self._GLib.idle_add(self._apply_search_results, res)

        threading.Thread(target=_worker, daemon=True, name="gem-oreilly-search").start()

    def _apply_search_results(self, res: dict[str, Any]) -> bool:
        if self._destroyed:
            return False
        Gtk = self._Gtk
        for child in list(self._search_results_box.get_children()):
            self._search_results_box.remove(child)
        if not res.get("ok"):
            err = Gtk.Label(
                label=str(res.get("error") or "O'Reilly bridge offline. Click 'Sign Up for O'Reilly' or 'Open Standalone' to sign in."),
                xalign=0.0,
            )
            err.set_line_wrap(True)
            self._search_results_box.pack_start(err, False, False, 4)
            self._search_results_box.show_all()
            self._emit_status("Search paused: sign in to O'Reilly inside GEM O'Reilly.")
            return False

        items = res.get("results") or []
        if not items:
            none_lbl = Gtk.Label(label="No O'Reilly results matched your query.", xalign=0.0)
            self._search_results_box.pack_start(none_lbl, False, False, 4)
        for item in items:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            card.get_style_context().add_class("gem-orly-card")
            title = str(item.get("title") or "Untitled")
            fmt = str(item.get("format") or "resource").upper()
            isbn = str(item.get("archive_id") or "")
            url = str(item.get("url") or "")

            tl = Gtk.Label(xalign=0.0)
            tl.set_markup(
                f"<b>{self._GLib.markup_escape_text(title)}</b>  "
                f"<span alpha='65%'>[{self._GLib.markup_escape_text(fmt)}]</span>"
            )
            tl.set_line_wrap(True)
            card.pack_start(tl, False, False, 0)

            authors = ", ".join(str(a) for a in (item.get("authors") or [])[:3])
            meta_txt = " · ".join(x for x in (authors, item.get("issued") or "", f"ISBN {isbn}" if isbn else "") if x)
            if meta_txt:
                ml = Gtk.Label(label=meta_txt, xalign=0.0)
                ml.set_opacity(0.72)
                card.pack_start(ml, False, False, 0)

            arow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            if url:
                b_open = Gtk.Button(label="Open in Dojo")
                b_open.set_relief(Gtk.ReliefStyle.NONE)
                b_open.get_style_context().add_class("gem-orly-pill")
                b_open.connect("clicked", lambda _b, u=url: self.open_url(u))
                arow.pack_start(b_open, False, False, 0)
            if isbn or url:
                b_fetch = Gtk.Button(label="Fetch Folio")
                b_fetch.set_relief(Gtk.ReliefStyle.NONE)
                b_fetch.get_style_context().add_class("gem-orly-pill")
                b_fetch.get_style_context().add_class("gem-orly-pill-primary")
                b_fetch.connect(
                    "clicked",
                    lambda _b, tgt=(isbn or url), nm=title: self.fetch_folio_book(tgt, nm),
                )
                arow.pack_start(b_fetch, False, False, 0)
            card.pack_start(arow, False, False, 2)
            self._search_results_box.pack_start(card, False, False, 0)

        self._search_results_box.show_all()
        self._emit_status(f"Found {len(items)} O'Reilly result(s).")
        return False

    def fetch_folio_book(self, target: str, label: str = "") -> None:
        slug = slugify_folio_dir_name(label or target)
        out_dir = validate_private_out_dir(self.library_dir / slug)
        if _in_test_runner():
            self._emit_status(f"Folio fetch ready (test mode): {out_dir}")
            return
        self._emit_status(f"Fetching Zero-CDP Folio '{label or target}'...")

        def _worker() -> None:
            try:
                res = self._client_factory().fetch_book(target, out_dir)
            except Exception as exc:
                res = {"ok": False, "error": str(exc)}
            if not self._destroyed:
                self._GLib.idle_add(self._on_fetch_done, res)

        threading.Thread(target=_worker, daemon=True, name="gem-oreilly-fetch").start()

    def _on_fetch_done(self, res: dict[str, Any]) -> bool:
        if self._destroyed:
            return False
        if res.get("ok"):
            self.ledger.record_book_study(
                title=str(res.get("title") or "O'Reilly Book"),
                isbn=str(res.get("isbn") or ""),
                chapters=int(res.get("fetched", 0)) + int(res.get("skipped", 0)),
                out_dir=str(res.get("out_dir") or ""),
            )
            self.refresh_local_folio_books()
            self.refresh_verification_view()
            out_dir = res.get("out_dir")
            if out_dir:
                self.open_local_book(Path(out_dir))
            self._emit_status(
                f"Fetched {res.get('fetched', 0)} chapters & sealed SHA-384 receipt ({res.get('elapsed_sec', 0)}s)."
            )
        else:
            self._emit_status(str(res.get("error") or "Folio fetch failed."))
        return False

    # ------------------------------------------------------------------
    # Mode 4: Live Container Sandboxes & xterm.js PTY Runner
    # ------------------------------------------------------------------

    def _build_sandboxes_page(self) -> Any:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.set_border_width(12)

        hdr = Gtk.Label(xalign=0.0)
        hdr.set_markup(
            "<b>Live Container Sandboxes</b>  "
            "<span alpha='68%'>5 canonical interactive Linux, Kubernetes &amp; ML environments (SHA-384 verified PTY runs)</span>"
        )
        outer.pack_start(hdr, False, False, 0)

        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_homogeneous(True)
        flow.set_max_children_per_line(3)
        flow.set_min_children_per_line(1)
        flow.set_column_spacing(10)
        flow.set_row_spacing(10)

        for slug, info in unique_sandbox_presets():
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            card.get_style_context().add_class("gem-orly-card")
            badge = Gtk.Label(label=f"SANDBOX · {slug.upper()} · ISBN {info['isbn']}", xalign=0.0)
            badge.get_style_context().add_class("gem-orly-badge-blue")
            tl = Gtk.Label(xalign=0.0)
            tl.set_markup(f"<b>{self._GLib.markup_escape_text(info['title'])}</b>")
            desc = Gtk.Label(label=info["summary"], xalign=0.0)
            desc.set_line_wrap(True)
            desc.set_max_width_chars(34)
            desc.set_opacity(0.76)

            btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            b_dojo = Gtk.Button(label="Open in Dojo")
            b_dojo.set_relief(Gtk.ReliefStyle.NONE)
            b_dojo.get_style_context().add_class("gem-orly-pill")
            b_dojo.get_style_context().add_class("gem-orly-pill-primary")
            b_dojo.connect("clicked", lambda _b, u=info["url"], s=slug: self._open_sandbox_in_dojo(s, u))

            b_pty = Gtk.Button(label="Boot via PTY Bridge")
            b_pty.set_relief(Gtk.ReliefStyle.NONE)
            b_pty.get_style_context().add_class("gem-orly-pill")
            b_pty.connect("clicked", lambda _b, s=slug: self.boot_sandbox(s))

            btns.pack_start(b_dojo, False, False, 0)
            btns.pack_start(b_pty, False, False, 0)

            card.pack_start(badge, False, False, 0)
            card.pack_start(tl, False, False, 0)
            card.pack_start(desc, False, False, 0)
            card.pack_end(btns, False, False, 2)
            flow.add(card)

        outer.pack_start(flow, False, False, 0)

        cmd_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._sandbox_cmd_entry = Gtk.Entry()
        self._sandbox_cmd_entry.set_placeholder_text("Run command inside active O'Reilly xterm.js sandbox (e.g. uname -a && id)...")
        self._sandbox_cmd_entry.connect("activate", lambda *_: self.exec_sandbox_command())
        cmd_row.pack_start(self._sandbox_cmd_entry, True, True, 0)

        b_exec = Gtk.Button(label="Run in Sandbox PTY")
        b_exec.set_relief(Gtk.ReliefStyle.NONE)
        b_exec.get_style_context().add_class("gem-orly-pill")
        b_exec.get_style_context().add_class("gem-orly-pill-primary")
        b_exec.connect("clicked", lambda *_: self.exec_sandbox_command())
        cmd_row.pack_start(b_exec, False, False, 0)
        outer.pack_start(cmd_row, False, False, 0)

        out_sc = Gtk.ScrolledWindow()
        out_sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._sandbox_tv = Gtk.TextView()
        self._sandbox_tv.set_editable(False)
        self._sandbox_tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._sandbox_tv.get_style_context().add_class("gem-orly-mono")
        self._sandbox_tv.get_buffer().set_text(
            "PTY bridge ready. Open any sandbox above or run `gem-oreilly sandbox open kali`."
        )
        out_sc.add(self._sandbox_tv)
        outer.pack_start(out_sc, True, True, 0)
        return outer

    def _open_sandbox_in_dojo(self, slug: str, url: str) -> None:
        self._active_sandbox_slug = slug
        self.open_url(url)

    def boot_sandbox(self, slug: str) -> None:
        self._active_sandbox_slug = slug
        if _in_test_runner():
            self._emit_status(f"Sandbox preset ready (test mode): {slug}")
            return
        self._emit_status(f"Booting O'Reilly sandbox '{slug}' via loopback bridge...")

        def _worker() -> None:
            try:
                res = self._client_factory().sandbox_open(slug, start=True)
            except Exception as exc:
                res = {"ok": False, "error": str(exc)}
            if not self._destroyed:
                self._GLib.idle_add(self._on_sandbox_result, res, "")

        threading.Thread(target=_worker, daemon=True, name="gem-oreilly-sandbox").start()

    def exec_sandbox_command(self, command: str | None = None) -> None:
        cmd = str(command if command is not None else self._sandbox_cmd_entry.get_text()).strip()
        if not cmd:
            return
        if _in_test_runner():
            self._emit_status(f"Sandbox PTY command queued (test mode): {cmd}")
            return
        self._emit_status(f"Dispatching to xterm.js PTY: {cmd[:48]}")

        def _worker() -> None:
            try:
                res = self._client_factory().sandbox_exec(cmd, wait_sec=2.0)
            except Exception as exc:
                res = {"ok": False, "error": str(exc)}
            if not self._destroyed:
                self._GLib.idle_add(self._on_sandbox_result, res, cmd)

        threading.Thread(target=_worker, daemon=True, name="gem-oreilly-pty").start()

    def _on_sandbox_result(self, res: dict[str, Any], cmd: str = "") -> bool:
        if self._destroyed:
            return False
        if res.get("ok"):
            txt = str(res.get("output") or f"Sandbox active: {res.get('title') or res.get('url') or 'ready'}")
            self._sandbox_tv.get_buffer().set_text(txt)
            if cmd:
                self.ledger.record_sandbox_run(
                    sandbox=self._active_sandbox_slug,
                    command=cmd,
                    output_preview=txt[:400],
                )
                self.refresh_verification_view()
                self._emit_status("Sandbox PTY command verified & sealed in SHA-384 ledger.")
            else:
                self._emit_status("Sandbox bridge responded.")
        else:
            err = str(res.get("error") or "Sandbox bridge unavailable.")
            self._sandbox_tv.get_buffer().set_text(err)
            self._emit_status(err[:80])
        return False

    # ------------------------------------------------------------------
    # Mode 5: Certification Simulators & Practice Exam Arena
    # ------------------------------------------------------------------

    def _build_exams_page(self) -> Any:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.set_border_width(12)

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        hdr = Gtk.Label(xalign=0.0)
        hdr.set_markup(
            "<b>Certification Simulators &amp; Competency Plans</b>  "
            "<span alpha='68%'>8 presets + 999 O'Reilly certifications (SHA-384 verified answers)</span>"
        )
        top.pack_start(hdr, True, True, 0)

        b_all = Gtk.Button(label="Browse All Certifications")
        b_all.set_relief(Gtk.ReliefStyle.NONE)
        b_all.get_style_context().add_class("gem-orly-pill")
        b_all.connect("clicked", lambda *_: self.open_url(OREILLY_CERTS_URL))
        top.pack_end(b_all, False, False, 0)
        outer.pack_start(top, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_size_request(-1, 220)

        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_homogeneous(True)
        flow.set_max_children_per_line(4)
        flow.set_min_children_per_line(1)
        flow.set_column_spacing(8)
        flow.set_row_spacing(8)

        for slug, info in CERT_PRESETS.items():
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            card.get_style_context().add_class("gem-orly-card")
            badge = Gtk.Label(label=f"CERT · {slug.upper()}", xalign=0.0)
            badge.get_style_context().add_class("gem-orly-badge-pink")
            tl = Gtk.Label(xalign=0.0)
            tl.set_markup(f"<b>{self._GLib.markup_escape_text(info['title'])}</b>")
            tl.set_line_wrap(True)
            tl.set_max_width_chars(28)

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
            b_prac = Gtk.Button(label="Practice")
            b_prac.set_relief(Gtk.ReliefStyle.NONE)
            b_prac.get_style_context().add_class("gem-orly-pill")
            b_prac.get_style_context().add_class("gem-orly-pill-pink")
            b_prac.connect("clicked", lambda _b, s=slug, u=info["practice_url"]: self._open_cert_in_dojo(s, u))
            row.pack_start(b_prac, False, False, 0)

            b_guide = Gtk.Button(label="Guide")
            b_guide.set_relief(Gtk.ReliefStyle.NONE)
            b_guide.get_style_context().add_class("gem-orly-pill")
            b_guide.connect("clicked", lambda _b, s=slug, u=info["guide_url"]: self._open_cert_in_dojo(s, u))
            row.pack_start(b_guide, False, False, 0)

            card.pack_start(badge, False, False, 0)
            card.pack_start(tl, False, False, 0)
            card.pack_end(row, False, False, 2)
            flow.add(card)

        sc.add(flow)
        outer.pack_start(sc, False, False, 0)

        ebar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        b_read_q = Gtk.Button(label="Read Current Question")
        b_read_q.set_relief(Gtk.ReliefStyle.NONE)
        b_read_q.get_style_context().add_class("gem-orly-pill")
        b_read_q.get_style_context().add_class("gem-orly-pill-primary")
        b_read_q.connect("clicked", lambda *_: self.read_active_exam_question())
        ebar.pack_start(b_read_q, False, False, 0)

        for idx in (1, 2, 3, 4):
            bc = Gtk.Button(label=f"Answer {idx}")
            bc.set_relief(Gtk.ReliefStyle.NONE)
            bc.get_style_context().add_class("gem-orly-pill")
            bc.connect("clicked", lambda _b, c=idx: self.submit_exam_choice(c))
            ebar.pack_start(bc, False, False, 0)
        outer.pack_start(ebar, False, False, 0)

        q_sc = Gtk.ScrolledWindow()
        q_sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._exam_tv = Gtk.TextView()
        self._exam_tv.set_editable(False)
        self._exam_tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._exam_tv.get_buffer().set_text(
            "Open any certification simulator above, then click 'Read Current Question' to inspect structured options, verify answers, and seal SHA-384 competency receipts."
        )
        q_sc.add(self._exam_tv)
        outer.pack_start(q_sc, True, True, 0)
        return outer

    def _open_cert_in_dojo(self, slug: str, url: str) -> None:
        self._active_cert_slug = slug
        self.open_url(url)

    def read_active_exam_question(self) -> None:
        if _in_test_runner():
            self._emit_status("Exam reader ready (test mode).")
            return
        self._emit_status("Reading active exam question over loopback bridge...")

        def _worker() -> None:
            try:
                res = self._client_factory().exam_question()
            except Exception as exc:
                res = {"ok": False, "error": str(exc)}
            if not self._destroyed:
                self._GLib.idle_add(self._apply_exam_question, res)

        threading.Thread(target=_worker, daemon=True, name="gem-oreilly-exam-q").start()

    def _apply_exam_question(self, res: dict[str, Any]) -> bool:
        if self._destroyed:
            return False
        self._last_exam_question = dict(res)
        if not res.get("ok"):
            self._exam_tv.get_buffer().set_text(str(res.get("error") or "No active exam tab."))
            self._emit_status("Open an exam tab in GEM O'Reilly first.")
            return False
        lines = []
        if res.get("question_number"):
            lines.append(f"Question {res.get('question_number')} / {res.get('total_questions') or '?'}")
        if res.get("question_id"):
            lines.append(f"ID: {res['question_id']}")
        lines.append("")
        lines.append(str(res.get("prompt") or ""))
        lines.append("")
        for o in res.get("options") or []:
            mark = "[x]" if o.get("checked") else "[ ]"
            lines.append(f"  {o.get('index')}. {mark} {o.get('text')}")
        self._exam_tv.get_buffer().set_text("\n".join(lines))
        self._emit_status("Loaded active practice exam question.")
        return False

    def submit_exam_choice(self, choice: int | str) -> None:
        if _in_test_runner():
            self._emit_status(f"Exam answer queued (test mode): choice {choice}")
            return
        self._emit_status(f"Submitting choice {choice} and revealing rationale...")

        def _worker() -> None:
            try:
                res = self._client_factory().exam_answer(choice, reveal=True, advance=False)
            except Exception as exc:
                res = {"ok": False, "error": str(exc)}
            if not self._destroyed:
                self._GLib.idle_add(self._apply_exam_answer, res)

        threading.Thread(target=_worker, daemon=True, name="gem-oreilly-exam-a").start()

    def _apply_exam_answer(self, res: dict[str, Any]) -> bool:
        if self._destroyed:
            return False
        if not res.get("ok"):
            self._exam_tv.get_buffer().set_text(str(res.get("error") or "Exam answer failed."))
            self._emit_status("Unable to submit answer.")
            return False
        self.ledger.record_exam_result(
            cert_slug=self._active_cert_slug,
            question_id=str(res.get("question_id") or ""),
            selected_index=res.get("selected_index"),
            verified_correct=res.get("verified_correct"),
            a_tau=int(res.get("a_tau", 1)),
            phi_4=float(res.get("phi_4", 1.0)),
        )
        self.refresh_verification_view()
        verdict = (
            "VERIFIED CORRECT"
            if res.get("verified_correct") is True
            else ("INCORRECT" if res.get("verified_correct") is False else "SUBMITTED")
        )
        lines = [
            f"Result: {verdict} (Choice {res.get('selected_index')}: {res.get('selected_text', '')})",
            "",
            str(res.get("explanation") or ""),
        ]
        self._exam_tv.get_buffer().set_text("\n".join(lines).strip())
        self._emit_status(f"Exam choice {res.get('selected_index')}: {verdict} (SHA-384 sealed)")
        return False

    # ------------------------------------------------------------------
    # Public Lifecycle & Navigation API
    # ------------------------------------------------------------------

    def _emit_status(self, msg: str) -> None:
        if self._destroyed:
            return
        self._status_lbl.set_text(str(msg or ""))
        if self._on_status is not None:
            try:
                self._on_status(str(msg or ""))
            except Exception:
                pass

    def _sync_mode_pills(self) -> None:
        for mid, btn in self._mode_buttons.items():
            sc = btn.get_style_context()
            if mid == self._active_mode:
                sc.add_class("gem-orly-pill-active")
            else:
                sc.remove_class("gem-orly-pill-active")

    def set_mode(self, mode: str) -> str:
        clean = str(mode or "dojo").strip().lower()
        if clean not in self._mode_buttons:
            clean = "dojo"
        self._active_mode = clean
        self._stack.set_visible_child_name(clean)
        self._sync_mode_pills()
        if clean == "dojo" and not self._webkit_loaded and not _in_test_runner():
            self._mount_webkit_and_load(self._current_url)
        elif clean == "folio":
            self.refresh_local_folio_books()
        elif clean == "verify":
            self.refresh_verification_view()
        return clean

    def open_url(self, url: str) -> None:
        self.set_mode("dojo")
        self._mount_webkit_and_load(url)

    def open_standalone(self, url: str = "") -> tuple[bool, str]:
        ok, msg = launch_standalone_oreilly(url or self._current_url)
        self._emit_status(msg)
        return ok, msg

    def refresh(self) -> None:
        self.refresh_local_folio_books()
        self.refresh_verification_view()
        if self._active_mode == "dojo" and not self._webkit_loaded and not _in_test_runner():
            self._mount_webkit_and_load(self._current_url)
        elif _in_test_runner():
            self._emit_status("GEM O'Reilly Dojo ready")

    def stop(self) -> None:
        self._destroyed = True
        self._webview = None
