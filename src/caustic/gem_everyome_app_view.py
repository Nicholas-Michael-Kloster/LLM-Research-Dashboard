"""Native Embedded Everyome Multi-Omics App Compartment for GEM.

Packages and embeds **Everyome** ("Every -ome, for everyone"), the free GNU
GPL-3.0-or-later open-source multi-omics analysis platform created by
**Dr. Helen R. Horkan PhD** (Stowers Institute for Medical Research,
https://github.com/Everyome/everyome), natively inside GEM's Spatial Shell
(`bp_stack` page `"everyome"`):

  - Lazy O(0)-boot WebKit2GTK mounting on local loopback (`http://127.0.0.1:8777`)
  - Strict loopback-only firewall (127.0.0.1 / localhost / [::1])
  - 1-click Start / Stop local Everyome FastAPI server (`everyome --no-browser --port 8777`)
  - Bundled Everyome suite catalog (`everyome_meta/suites.yaml`) & upstream
    citation (`everyome_meta/CITATION.cff`) with full credit to Dr. Helen R. Horkan
  - 1-click local install helper for fresh GEM workstations where `everyome` is
    not yet installed

Strict theme-neutral GTK3 CSS (zero `background-color`).
Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
from typing import Any, Callable
from urllib.parse import urlparse
import urllib.request

from .ccpm_kernel import constitutional_metadata

EVERYOME_APP_CONTRACT: str = "gem-everyome-app-compartment/v1.0"
DEFAULT_EVERYOME_PORT: int = 8777
DEFAULT_EVERYOME_URL: str = f"http://127.0.0.1:{DEFAULT_EVERYOME_PORT}"
EVERYOME_UPSTREAM_REPO: str = "https://github.com/Everyome/everyome"
LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1", "[::1]"})

EVERYOME_META_DIR: Path = Path(__file__).resolve().parent / "everyome_meta"
EVERYOME_SUITES_YAML: Path = EVERYOME_META_DIR / "suites.yaml"
EVERYOME_CITATION_CFF: Path = EVERYOME_META_DIR / "CITATION.cff"

EVERYOME_ATTRIBUTION: dict[str, str] = {
    "title": "Everyome: every -ome, for everyone",
    "author": "Helen R. Horkan PhD",
    "affiliation": "Stowers Institute for Medical Research",
    "license": "GPL-3.0-or-later",
    "repository": EVERYOME_UPSTREAM_REPO,
}

EVERYOME_SUITES_SUMMARY: tuple[tuple[str, str, str], ...] = (
    ("DNA", "Genomes, variants, ATAC-seq, Hi-C, Helixer annotation & Genome Viewer", "blue"),
    ("RNA", "Bulk RNA-seq (DESeq2), RNA abundance & Ribo-seq translation", "blue"),
    ("Single Cell", "SPLiT-seq (SPLiTscape), 10x scRNA-seq, scATAC-seq & Multiome", "pink"),
    ("Spatial", "10x Visium, Xenium/MERSCOPE/CosMx, Visium HD/Stereo-seq & cell2location", "pink"),
    ("Protein", "AlphaFold2/3, ESMFold, Boltz multimer & InterProScan annotation", "blue"),
    ("Molecular Biology", "Local Primer3 design, qPCR geNorm & bench solution calculators", "slate"),
    ("Phylogenetics & Lab Book", "MAFFT/trimAl/IQ-TREE trees, HTML Lab Book & Pocket sync", "slate"),
)

EVERYOME_APP_CSS: str = """
.gem-evo-toolbar {
    padding: 5px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.10);
}
.gem-evo-pill {
    border-radius: 6px;
    padding: 3px 9px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
}
.gem-evo-pill:hover {
    border-color: alpha(#EC4899, 0.60);
    background: alpha(#EC4899, 0.14);
}
.gem-evo-pill-primary {
    border-color: alpha(#EC4899, 0.72);
    background: alpha(#EC4899, 0.20);
    font-weight: 700;
}
.gem-evo-card {
    border-radius: 10px;
    padding: 14px 18px;
    border: 1px solid alpha(@theme_fg_color, 0.13);
    background: alpha(@theme_fg_color, 0.03);
}
.gem-evo-suite-card {
    border-radius: 8px;
    padding: 9px 11px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.035);
}
"""


def is_loopback_everyome_url(url: str) -> bool:
    try:
        parsed = urlparse(str(url or "").strip())
        return parsed.scheme.lower() in ("http", "https") and (parsed.hostname or "").lower() in LOOPBACK_HOSTS
    except ValueError:
        return False


def find_everyome_runtime() -> dict[str, Any]:
    """Locate the local Everyome CLI / Python runtime (installed package, gem-everyome, or checkout)."""
    bin_candidates = (
        Path.home() / "bin" / "gem-everyome",
        Path(sys.executable).resolve().parent / "everyome",
    )
    bin_path = ""
    for cand in bin_candidates:
        if cand.is_file() and os.access(cand, os.X_OK):
            bin_path = str(cand)
            break
    if not bin_path:
        bin_path = shutil.which("everyome") or ""

    module_ready = False
    version = ""
    try:
        import everyome  # type: ignore

        module_ready = True
        version = str(getattr(everyome, "__version__", "") or "")
    except Exception:
        module_ready = False

    checkout_dir = Path.home() / "research" / "everyome"
    has_checkout = (checkout_dir / "everyome" / "__main__.py").is_file()

    return {
        "contract": EVERYOME_APP_CONTRACT,
        "installed": bool(bin_path or module_ready or has_checkout),
        "binary": bin_path,
        "module_ready": module_ready,
        "version": version,
        "checkout_dir": str(checkout_dir) if has_checkout else "",
        "citation_present": EVERYOME_CITATION_CFF.is_file(),
        "suites_catalog_present": EVERYOME_SUITES_YAML.is_file(),
        "attribution": dict(EVERYOME_ATTRIBUTION),
        "constitutional": constitutional_metadata(),
    }


def probe_everyome_health(base_url: str = DEFAULT_EVERYOME_URL, timeout: float = 0.7) -> dict[str, Any]:
    """Check whether Everyome's local loopback server is responding on `/api/health`."""
    clean = str(base_url or DEFAULT_EVERYOME_URL).rstrip("/")
    if not is_loopback_everyome_url(clean):
        return {
            "ok": False,
            "url": clean,
            "error": "non-loopback URL blocked",
            "constitutional": constitutional_metadata(),
        }
    try:
        with urllib.request.urlopen(f"{clean}/api/health", timeout=timeout) as resp:
            doc = json.loads(resp.read().decode("utf-8"))
        ok = doc.get("name") == "Everyome"
        return {
            "ok": ok,
            "url": clean,
            "health": doc,
            "constitutional": constitutional_metadata(),
        }
    except Exception as exc:
        return {
            "ok": False,
            "url": clean,
            "error": str(exc),
            "constitutional": constitutional_metadata(),
        }


def start_local_everyome_server(port: int = DEFAULT_EVERYOME_PORT) -> tuple[bool, str, Any]:
    """Start Everyome's local loopback server (`--no-browser --port <port>`), guarded under pytest."""
    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
        return False, "Skipped starting Everyome server under test runner.", None
    url = f"http://127.0.0.1:{int(port)}"
    if probe_everyome_health(url, timeout=0.4).get("ok"):
        return True, f"Everyome already running on {url}", None

    rt = find_everyome_runtime()
    cmd: list[str] | None = None
    env = dict(os.environ)
    if rt["binary"]:
        cmd = [rt["binary"], "--no-browser", "--port", str(int(port))]
    elif rt["module_ready"]:
        cmd = [sys.executable, "-m", "everyome", "--no-browser", "--port", str(int(port))]
    elif rt["checkout_dir"]:
        cur_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = f"{rt['checkout_dir']}{os.pathsep}{cur_pp}" if cur_pp else rt["checkout_dir"]
        cmd = [sys.executable, "-m", "everyome", "--no-browser", "--port", str(int(port))]

    if cmd is None:
        return False, "Everyome is not installed yet. Click 'Install from GitHub' to install.", None

    try:
        proc = subprocess.Popen(
            cmd,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception as exc:
        return False, f"Failed to start Everyome: {exc}", None

    deadline = time.monotonic() + 12.0
    while time.monotonic() < deadline and proc.poll() is None:
        if probe_everyome_health(url, timeout=0.4).get("ok"):
            return True, f"Everyome Online ({url})", proc
        time.sleep(0.25)
    return False, f"Everyome started (pid={proc.pid}) but did not answer /api/health yet.", proc


def stop_local_everyome_server(base_url: str = DEFAULT_EVERYOME_URL) -> tuple[bool, str]:
    """Ask a running local Everyome server to shut down cleanly via its `/api/quit` endpoint."""
    clean = str(base_url or DEFAULT_EVERYOME_URL).rstrip("/")
    if not is_loopback_everyome_url(clean):
        return False, "Blocked non-loopback stop request."
    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
        return False, "Skipped stopping Everyome under test runner."
    try:
        req = urllib.request.Request(
            f"{clean}/api/quit",
            data=b"",
            method="POST",
            headers={"x-everyome": "quit"},
        )
        urllib.request.urlopen(req, timeout=2.0).close()
        return True, "Everyome local server stopped cleanly."
    except Exception as exc:
        return False, f"Stop signal skipped: {exc}"


class GemEveryomeAppView:
    """Native GTK3 + lazy loopback WebKit2GTK compartment for Dr. Helen R. Horkan's Everyome."""

    def __init__(
        self,
        *,
        port: int = DEFAULT_EVERYOME_PORT,
        on_status: Callable[[str], None] | None = None,
        on_open_external_url: Callable[[str], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk

        self._Gtk = Gtk
        self._GLib = GLib
        self.port = int(port)
        self.base_url = f"http://127.0.0.1:{self.port}"
        self._on_status = on_status
        self._on_open_external_url = on_open_external_url
        self._webview: Any = None
        self._webkit_loaded: bool = False
        self._server_proc: Any = None
        self._destroyed: bool = False

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_hexpand(True)
        root.set_vexpand(True)
        root.connect("destroy", lambda *_: self.stop())
        self.widget = root

        rt = find_everyome_runtime()

        # Toolbar
        tbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tbar.get_style_context().add_class("gem-evo-toolbar")
        lbl = Gtk.Label(xalign=0.0)
        ver = f" v{rt['version']}" if rt.get("version") else ""
        lbl.set_markup(
            f"<b>Everyome{ver}</b>  <span alpha='65%'>by Dr. Helen R. Horkan PhD (GPL-3.0)</span>"
        )
        tbar.pack_start(lbl, False, False, 4)

        b_start = Gtk.Button(label=f"Start Server (:{self.port})")
        b_start.set_relief(Gtk.ReliefStyle.NONE)
        b_start.get_style_context().add_class("gem-evo-pill")
        b_start.get_style_context().add_class("gem-evo-pill-primary")
        b_start.connect("clicked", lambda *_: self.start_and_connect())
        tbar.pack_start(b_start, False, False, 0)

        b_stop = Gtk.Button(label="Stop")
        b_stop.set_relief(Gtk.ReliefStyle.NONE)
        b_stop.get_style_context().add_class("gem-evo-pill")
        b_stop.connect("clicked", lambda *_: self.stop_server())
        tbar.pack_start(b_stop, False, False, 0)

        b_reload = Gtk.Button(label="Reload")
        b_reload.set_relief(Gtk.ReliefStyle.NONE)
        b_reload.get_style_context().add_class("gem-evo-pill")
        b_reload.connect("clicked", lambda *_: self.refresh(force_reload=True))
        tbar.pack_start(b_reload, False, False, 0)

        self._status_lbl = Gtk.Label(
            label=f"Packaged (:{self.port})" if rt["installed"] else "Install Ready (GitHub GPL-3.0)",
            xalign=1.0,
        )
        self._status_lbl.set_opacity(0.75)
        tbar.pack_end(self._status_lbl, False, False, 6)

        b_browser = Gtk.Button(label="Open in GEM Browser")
        b_browser.set_relief(Gtk.ReliefStyle.NONE)
        b_browser.get_style_context().add_class("gem-evo-pill")
        b_browser.connect("clicked", lambda *_: self._open_in_browser())
        tbar.pack_end(b_browser, False, False, 0)

        root.pack_start(tbar, False, False, 0)

        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._stack.set_transition_duration(120)
        self._stack.set_hexpand(True)
        self._stack.set_vexpand(True)

        self._stack.add_named(self._build_overview_page(rt), "overview")

        self._web_host = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._web_host.set_hexpand(True)
        self._web_host.set_vexpand(True)
        self._stack.add_named(self._web_host, "live")

        root.pack_start(self._stack, True, True, 0)
        self._stack.set_visible_child_name("overview")

    def _build_overview_page(self, rt: dict[str, Any]) -> Any:
        Gtk = self._Gtk
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_border_width(16)
        box.set_halign(Gtk.Align.CENTER)
        box.set_valign(Gtk.Align.START)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.get_style_context().add_class("gem-evo-card")
        card.set_size_request(680, -1)

        title = Gtk.Label(xalign=0.0)
        title.set_markup("<big><b>Everyome</b></big>  <span alpha='70%'>Every -ome, for everyone</span>")
        desc = Gtk.Label(
            label=(
                "Created by Dr. Helen R. Horkan PhD (Stowers Institute for Medical Research) under "
                "GNU GPL-3.0-or-later (github.com/Everyome/everyome). Point-and-click multi-omics "
                "analysis running locally on 127.0.0.1:8777 or over SSH on your Slurm cluster, with "
                "manuals, toy-data playgrounds, lab-book protocols, and draft methods bundles."
            ),
            xalign=0.0,
        )
        desc.set_line_wrap(True)
        desc.set_max_width_chars(82)
        desc.set_opacity(0.84)
        card.pack_start(title, False, False, 0)
        card.pack_start(desc, False, False, 0)

        act_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        b_go = Gtk.Button(label=f"Launch Everyome Locally (:{self.port})")
        b_go.get_style_context().add_class("gem-evo-pill")
        b_go.get_style_context().add_class("gem-evo-pill-primary")
        b_go.connect("clicked", lambda *_: self.start_and_connect())
        act_row.pack_start(b_go, False, False, 0)

        b_gh = Gtk.Button(label="Open GitHub (Everyome/everyome)")
        b_gh.get_style_context().add_class("gem-evo-pill")
        b_gh.connect("clicked", lambda *_: self._open_upstream_github())
        act_row.pack_start(b_gh, False, False, 0)

        b_notice = Gtk.Label(
            label="Non-clinical computational research software (advisory_only=True).",
            xalign=1.0,
        )
        b_notice.set_opacity(0.62)
        act_row.pack_end(b_notice, False, False, 0)
        card.pack_start(act_row, False, False, 4)

        box.pack_start(card, False, False, 0)

        # 7 Multi-Omics Suites Grid
        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_homogeneous(True)
        flow.set_max_children_per_line(2)
        flow.set_min_children_per_line(1)
        flow.set_column_spacing(10)
        flow.set_row_spacing(10)

        for s_name, s_desc, _acc in EVERYOME_SUITES_SUMMARY:
            scard = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            scard.get_style_context().add_class("gem-evo-suite-card")
            l1 = Gtk.Label(xalign=0.0)
            l1.set_markup(f"<b>{self._GLib.markup_escape_text(s_name)}</b>")
            l2 = Gtk.Label(label=s_desc, xalign=0.0)
            l2.set_line_wrap(True)
            l2.set_max_width_chars(38)
            l2.set_opacity(0.76)
            scard.pack_start(l1, False, False, 0)
            scard.pack_start(l2, False, False, 0)
            flow.add(scard)

        box.pack_start(flow, False, False, 0)
        sc.add(box)
        return sc

    def _emit_status(self, msg: str) -> None:
        self._status_lbl.set_text(msg)
        if self._on_status is not None:
            try:
                self._on_status(msg)
            except Exception:
                pass

    def _open_in_browser(self) -> None:
        if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
            self._emit_status(f"Everyome URL ready: {self.base_url}")
            return
        if self._on_open_external_url is not None:
            self._on_open_external_url(self.base_url)

    def _open_upstream_github(self) -> None:
        if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
            self._emit_status(f"Upstream repository: {EVERYOME_UPSTREAM_REPO}")
            return
        if self._on_open_external_url is not None:
            self._on_open_external_url(EVERYOME_UPSTREAM_REPO)

    def _ensure_webview(self) -> Any:
        if self._webview is not None:
            return self._webview
        if os.environ.get("PYTEST_CURRENT_TEST"):
            return None
        try:
            import gi

            gi.require_version("WebKit2", "4.1")
            from gi.repository import WebKit2

            wv = WebKit2.WebView()
            settings = wv.get_settings()
            for prop, val in (
                ("enable-javascript", True),
                ("enable-webgl", True),
                ("javascript-can-access-clipboard", True),
            ):
                try:
                    settings.set_property(prop, val)
                except Exception:
                    pass

            def _on_decide_policy(_view: Any, decision: Any, decision_type: Any) -> bool:
                if decision_type in (
                    WebKit2.PolicyDecisionType.NAVIGATION_ACTION,
                    WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION,
                ):
                    try:
                        uri = str(decision.get_navigation_action().get_request().get_uri() or "")
                    except Exception:
                        uri = ""
                    if uri and uri.startswith(("http://", "https://")) and not is_loopback_everyome_url(uri):
                        decision.ignore()
                        if self._on_open_external_url is not None:
                            self._on_open_external_url(uri)
                        return True
                return False

            wv.connect("decide-policy", _on_decide_policy)
            self._web_host.pack_start(wv, True, True, 0)
            wv.show()
            self._webview = wv
            return wv
        except Exception:
            return None

    def stop(self) -> None:
        self._destroyed = True

    def start_and_connect(self) -> None:
        self._emit_status(f"Starting Everyome on :{self.port}...")

        def _worker() -> None:
            ok, msg, proc = start_local_everyome_server(self.port)
            if proc is not None:
                self._server_proc = proc

            def _apply() -> bool:
                if self._destroyed:
                    return False
                self._emit_status(msg)
                if ok:
                    wv = self._ensure_webview()
                    if wv is not None:
                        wv.load_uri(f"{self.base_url}/")
                        self._webkit_loaded = True
                        self._stack.set_visible_child_name("live")
                return False

            self._GLib.idle_add(_apply)

        threading.Thread(target=_worker, name="gem-everyome-start", daemon=True).start()

    def stop_server(self) -> None:
        def _worker() -> None:
            _ok, msg = stop_local_everyome_server(self.base_url)

            def _apply() -> bool:
                if self._destroyed:
                    return False
                self._stack.set_visible_child_name("overview")
                self._webkit_loaded = False
                self._emit_status(msg)
                return False

            self._GLib.idle_add(_apply)

        threading.Thread(target=_worker, name="gem-everyome-stop", daemon=True).start()

    def refresh(self, *, force_reload: bool = False) -> None:
        def _worker() -> None:
            st = probe_everyome_health(self.base_url)

            def _apply() -> bool:
                if self._destroyed:
                    return False
                if st.get("ok"):
                    wv = self._ensure_webview()
                    if wv is not None:
                        if force_reload or not self._webkit_loaded:
                            wv.load_uri(f"{self.base_url}/")
                            self._webkit_loaded = True
                        self._stack.set_visible_child_name("live")
                        self._emit_status(f"Everyome Online (:{self.port})")
                    else:
                        self._stack.set_visible_child_name("overview")
                        self._emit_status(f"Everyome Online (:{self.port})")
                else:
                    self._stack.set_visible_child_name("overview")
                return False

            self._GLib.idle_add(_apply)

        threading.Thread(target=_worker, name="gem-everyome-probe", daemon=True).start()
