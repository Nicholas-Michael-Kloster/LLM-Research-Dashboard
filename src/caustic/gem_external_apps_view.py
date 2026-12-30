"""Dedicated Native CLI & Isolated-Browser App Compartments for GEM v2.8.4.

Provides:
  1. ``GEM_WEB_APP_SPECS``: Registry of 7 dedicated Web Apps launching directly
     inside GEM's isolated WebKit2GTK Browser sandbox (``gemini``, ``youtube``,
     ``google_play``, ``perplexity``, ``grok``, ``copilot``, ``amazon``).
  2. ``GemCliCompanionView``: Native multi-tab VTE 2.91 compartments wired to
     ``$GEM_SESSION`` for ``antigravity`` (Google Antigravity ``agy``),
     ``claude`` (Claude CLI + ``https://claude.ai/``), and ``codex`` (OpenAI
     Codex CLI + ``https://chatgpt.com/``).
  3. ``GemAblationAppView``: Native ABLATION compartment bridging
     ``/home/cowboy/bin/ablation-gem`` + interactive ``ablation`` CLI VTE tab
     with strict test-runner launch guards.

Strict theme-neutral GTK3 CSS (zero ``background-color``).
Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any, Callable

from .ccpm_kernel import constitutional_metadata

EXTERNAL_APPS_CONTRACT: str = "gem-external-apps/v1.0"

EXTERNAL_APPS_CSS: str = """
.gem-ext-toolbar {
    padding: 5px 10px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.11);
}
.gem-ext-pill {
    border-radius: 6px;
    padding: 4px 10px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.045);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
}
.gem-ext-pill:hover {
    border-color: alpha(#60A5FA, 0.60);
    background: alpha(#3B82F6, 0.14);
}
.gem-ext-pill-pink:hover {
    border-color: alpha(#EC4899, 0.65);
    background: alpha(#EC4899, 0.14);
}
"""


@dataclass(frozen=True)
class GemWebAppSpec:
    """Declarative isolated-browser web application entry."""

    app_id: str
    label: str
    url: str
    role_cue: str
    accent: str
    description: str


GEM_WEB_APP_SPECS: tuple[GemWebAppSpec, ...] = (
    GemWebAppSpec(
        app_id="gemini",
        label="Gemini",
        url="https://gemini.google.com/",
        role_cue="Google Gemini",
        accent="blue",
        description="Google Gemini web workspace inside GEM's isolated WebKit2GTK Browser.",
    ),
    GemWebAppSpec(
        app_id="youtube",
        label="YouTube",
        url="https://www.youtube.com/",
        role_cue="Video & Media",
        accent="pink",
        description="YouTube media and research talks inside GEM's isolated WebKit2GTK Browser.",
    ),
    GemWebAppSpec(
        app_id="google_play",
        label="Google Play",
        url="https://play.google.com/",
        role_cue="Google App Store",
        accent="blue",
        description="Google Play Store web catalog inside GEM's isolated WebKit2GTK Browser.",
    ),
    GemWebAppSpec(
        app_id="perplexity",
        label="Perplexity",
        url="https://www.perplexity.ai/",
        role_cue="Cited AI Search",
        accent="blue",
        description="Perplexity AI cited web search inside GEM's isolated WebKit2GTK Browser.",
    ),
    GemWebAppSpec(
        app_id="grok",
        label="Grok",
        url="https://grok.com/",
        role_cue="xAI Grok",
        accent="slate",
        description="Grok AI workspace inside GEM's isolated WebKit2GTK Browser.",
    ),
    GemWebAppSpec(
        app_id="copilot",
        label="Copilot",
        url="https://copilot.microsoft.com/",
        role_cue="Microsoft Copilot",
        accent="blue",
        description="Microsoft Copilot workspace inside GEM's isolated WebKit2GTK Browser.",
    ),
    GemWebAppSpec(
        app_id="amazon",
        label="Amazon",
        url="https://www.amazon.com/",
        role_cue="Amazon Store",
        accent="slate",
        description="Amazon web catalog inside GEM's isolated WebKit2GTK Browser.",
    ),
    GemWebAppSpec(
        app_id="apple_app_store",
        label="Apple App Store",
        url="https://apps.apple.com/",
        role_cue="Apple App Store",
        accent="blue",
        description="Apple App Store catalog inside GEM's isolated WebKit2GTK Browser.",
    ),
    GemWebAppSpec(
        app_id="graphene_app_store",
        label="GrapheneOS Apps",
        url="https://apps.grapheneos.org/",
        role_cue="GrapheneOS Store",
        accent="slate",
        description="GrapheneOS official Apps repository inside GEM's isolated WebKit2GTK Browser.",
    ),
    GemWebAppSpec(
        app_id="tiktok",
        label="TikTok",
        url="https://www.tiktok.com/",
        role_cue="Short Video",
        accent="pink",
        description="TikTok short-form video feed inside GEM's isolated WebKit2GTK Browser.",
    ),
    GemWebAppSpec(
        app_id="x_com",
        label="X",
        url="https://x.com/",
        role_cue="X.com Feed",
        accent="slate",
        description="X.com timeline and live posts inside GEM's isolated WebKit2GTK Browser.",
    ),
    GemWebAppSpec(
        app_id="instagram",
        label="Instagram",
        url="https://www.instagram.com/",
        role_cue="Photos & Reels",
        accent="pink",
        description="Instagram photos, stories, and reels inside GEM's isolated WebKit2GTK Browser.",
    ),
    GemWebAppSpec(
        app_id="doordash",
        label="DoorDash",
        url="https://www.doordash.com/",
        role_cue="Local Delivery",
        accent="pink",
        description="DoorDash restaurant and grocery delivery inside GEM's isolated WebKit2GTK Browser.",
    ),
    GemWebAppSpec(
        app_id="ebay",
        label="eBay",
        url="https://www.ebay.com/",
        role_cue="Marketplace",
        accent="blue",
        description="eBay marketplace and listings inside GEM's isolated WebKit2GTK Browser.",
    ),
    GemWebAppSpec(
        app_id="white_house",
        label="White House",
        url="https://www.whitehouse.gov/",
        role_cue="WhiteHouse.gov",
        accent="blue",
        description="Official White House website (whitehouse.gov) inside GEM's isolated WebKit2GTK Browser.",
    ),
    GemWebAppSpec(
        app_id="oreilly_learn",
        label="GEM O'Reilly",
        url="https://learning.oreilly.com/",
        role_cue="AI Courses & Verify",
        accent="pink",
        description="Connect O'Reilly Learning so your AI assistant can take courses, run live xterm.js labs, pass practice exams, and seal SHA-384 verification receipts.",
    ),
)

GEM_WEB_APP_BY_ID: dict[str, GemWebAppSpec] = {sp.app_id: sp for sp in GEM_WEB_APP_SPECS}


def find_ablation_launcher() -> Path | None:
    """Locate `/home/cowboy/bin/ablation-gem` or `ablation` CLI on PATH."""
    cand = Path.home() / "bin" / "ablation-gem"
    if cand.is_file() and os.access(cand, os.X_OK):
        return cand
    found = shutil.which("ablation-gem") or shutil.which("ablation")
    return Path(found) if found else None


def launch_standalone_ablation(cwd: str | None = None) -> tuple[bool, str]:
    """Launch the standalone ABLATION desktop app if installed (blocked under pytest)."""
    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
        return False, "Skipped external ABLATION launch under test runner."
    launcher = find_ablation_launcher()
    if launcher is None:
        return False, "ABLATION launcher not found on this host (install ablation-gem or ablation CLI)."
    target_cwd = str(cwd or Path.cwd())
    cmd = [str(launcher), target_cwd] if launcher.name == "ablation-gem" else [str(launcher), "app", target_cwd]
    try:
        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True, f"Launched standalone ABLATION ({launcher.name})."
    except Exception as exc:
        return False, f"Failed to launch ABLATION: {exc}"


def probe_cli_companion_binary(bin_name: str) -> dict[str, Any]:
    """Check whether a local CLI companion (`agy`, `claude`, `codex`, `ablation`) is installed."""
    resolved = shutil.which(bin_name) or ""
    if not resolved and bin_name == "agy":
        cand = Path.home() / "bin" / "agy"
        if cand.is_file() and os.access(cand, os.X_OK):
            resolved = str(cand)
    return {
        "contract": EXTERNAL_APPS_CONTRACT,
        "binary": bin_name,
        "installed": bool(resolved),
        "path": resolved,
        "constitutional": constitutional_metadata(),
    }


class GemCliCompanionView:
    """Dedicated GTK3 compartment embedding a native VTE tab for Antigravity, Claude, or Codex."""

    def __init__(
        self,
        *,
        app_id: str,
        title: str,
        subtitle: str,
        agent_key: str,
        binary_name: str,
        web_url: str = "",
        web_label: str = "",
        terminal_factory: Callable[[], Any],
        on_open_url: Callable[[str], None] | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        self._Gtk = Gtk
        self.app_id = app_id
        self.title = title
        self.agent_key = agent_key
        self.binary_name = binary_name
        self.web_url = web_url
        self._on_open_url = on_open_url
        self._on_status = on_status
        self._terminal_factory = terminal_factory
        self.terminal_pane: Any = None
        self._spawned_once: bool = False

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_hexpand(True)
        root.set_vexpand(True)
        self.widget = root

        info = probe_cli_companion_binary(binary_name)

        tbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tbar.get_style_context().add_class("gem-ext-toolbar")
        lbl = Gtk.Label(xalign=0.0)
        lbl.set_markup(f"<b>{title}</b>  <span alpha='65%'>{subtitle}</span>")
        tbar.pack_start(lbl, False, False, 4)

        b_new = Gtk.Button(label=f"+ New {title} Tab")
        b_new.set_relief(Gtk.ReliefStyle.NONE)
        b_new.get_style_context().add_class("gem-ext-pill")
        b_new.connect("clicked", lambda *_: self.spawn_agent_tab())
        tbar.pack_start(b_new, False, False, 0)

        b_sh = Gtk.Button(label="+ Shell Tab")
        b_sh.set_relief(Gtk.ReliefStyle.NONE)
        b_sh.get_style_context().add_class("gem-ext-pill")
        b_sh.connect("clicked", lambda *_: self.spawn_shell_tab())
        tbar.pack_start(b_sh, False, False, 0)

        if web_url and on_open_url is not None:
            b_web = Gtk.Button(label=web_label or f"Open {title} Web")
            b_web.set_relief(Gtk.ReliefStyle.NONE)
            b_web.get_style_context().add_class("gem-ext-pill")
            b_web.connect("clicked", lambda *_: self._open_companion_web())
            tbar.pack_end(b_web, False, False, 0)

        st_txt = f"{binary_name} ready" if info["installed"] else f"{binary_name} not on PATH (shell ready)"
        self._status_lbl = Gtk.Label(label=st_txt, xalign=1.0)
        self._status_lbl.set_opacity(0.75)
        tbar.pack_end(self._status_lbl, False, False, 6)

        root.pack_start(tbar, False, False, 0)

        self._host = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._host.set_hexpand(True)
        self._host.set_vexpand(True)
        root.pack_start(self._host, True, True, 0)

    def _emit_status(self, msg: str) -> None:
        self._status_lbl.set_text(msg)
        if self._on_status is not None:
            try:
                self._on_status(msg)
            except Exception:
                pass

    def _open_companion_web(self) -> None:
        if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
            self._emit_status(f"Web companion target: {self.web_url}")
            return
        if self._on_open_url is not None and self.web_url:
            self._on_open_url(self.web_url)
            self._emit_status(f"Opened {self.web_url} in GEM Browser")

    def _ensure_pane(self) -> Any:
        if self.terminal_pane is None:
            self.terminal_pane = self._terminal_factory()
            self._host.pack_start(self.terminal_pane, True, True, 0)
            self.terminal_pane.show_all()
        return self.terminal_pane

    def spawn_agent_tab(self) -> None:
        pane = self._ensure_pane()
        info = probe_cli_companion_binary(self.binary_name)
        in_test = bool(os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1")
        if info["installed"] and not in_test:
            pane.new_tab(self.agent_key, command=info["path"], title=self.title)
            self._emit_status(f"Started {self.title} ({self.binary_name})")
        else:
            pane.new_tab("shell", title=self.title)
            if in_test and info["installed"]:
                self._emit_status(f"{self.title} ({self.binary_name}) ready (shell mode under test runner)")
            else:
                self._emit_status(f"{self.binary_name} not installed; opened $GEM_SESSION shell")

    def spawn_shell_tab(self) -> None:
        pane = self._ensure_pane()
        pane.new_tab("shell", title=f"{self.title} Shell")

    def refresh(self) -> None:
        pane = self._ensure_pane()
        if not self._spawned_once and not getattr(pane, "tabs", None):
            self._spawned_once = True
            self.spawn_agent_tab()
        act = getattr(pane, "active_tab", None)
        if callable(act):
            act = act()
        vte_w = getattr(act, "vte", None) or getattr(act, "terminal", None)
        if vte_w is not None:
            vte_w.grab_focus()


class GemAblationAppView:
    """Native GEM compartment for ABLATION (`/home/cowboy/bin/ablation-gem` + CLI tab)."""

    def __init__(
        self,
        *,
        terminal_factory: Callable[[], Any],
        cwd: str | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        self._Gtk = Gtk
        self._terminal_factory = terminal_factory
        self._cwd = cwd or str(Path.cwd())
        self._on_status = on_status
        self.terminal_pane: Any = None
        self._spawned_once: bool = False

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_hexpand(True)
        root.set_vexpand(True)
        self.widget = root

        launcher = find_ablation_launcher()

        tbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tbar.get_style_context().add_class("gem-ext-toolbar")
        lbl = Gtk.Label(xalign=0.0)
        lbl.set_markup("<b>ABLATION</b>  <span alpha='65%'>Deterministic Code &amp; Security Lab</span>")
        tbar.pack_start(lbl, False, False, 4)

        b_launch = Gtk.Button(label="Launch ABLATION Desktop")
        b_launch.set_relief(Gtk.ReliefStyle.NONE)
        b_launch.get_style_context().add_class("gem-ext-pill")
        b_launch.get_style_context().add_class("gem-ext-pill-pink")
        b_launch.connect("clicked", lambda *_: self.open_standalone_window())
        tbar.pack_start(b_launch, False, False, 0)

        b_cli = Gtk.Button(label="+ ABLATION CLI Tab")
        b_cli.set_relief(Gtk.ReliefStyle.NONE)
        b_cli.get_style_context().add_class("gem-ext-pill")
        b_cli.connect("clicked", lambda *_: self.spawn_ablation_tab())
        tbar.pack_start(b_cli, False, False, 0)

        st_txt = f"Ready ({launcher.name})" if launcher else "CLI shell ready"
        self._status_lbl = Gtk.Label(label=st_txt, xalign=1.0)
        self._status_lbl.set_opacity(0.75)
        tbar.pack_end(self._status_lbl, False, False, 6)

        root.pack_start(tbar, False, False, 0)

        self._host = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._host.set_hexpand(True)
        self._host.set_vexpand(True)
        root.pack_start(self._host, True, True, 0)

    def _emit_status(self, msg: str) -> None:
        self._status_lbl.set_text(msg)
        if self._on_status is not None:
            try:
                self._on_status(msg)
            except Exception:
                pass

    def open_standalone_window(self) -> tuple[bool, str]:
        ok, msg = launch_standalone_ablation(self._cwd)
        self._emit_status(msg)
        return ok, msg

    def _ensure_pane(self) -> Any:
        if self.terminal_pane is None:
            self.terminal_pane = self._terminal_factory()
            self._host.pack_start(self.terminal_pane, True, True, 0)
            self.terminal_pane.show_all()
        return self.terminal_pane

    def spawn_ablation_tab(self) -> None:
        pane = self._ensure_pane()
        pane.new_tab("shell", title="ABLATION")
        self._emit_status("ABLATION shell tab ready ($GEM_SESSION wired)")

    def refresh(self) -> None:
        pane = self._ensure_pane()
        if not self._spawned_once and not getattr(pane, "tabs", None):
            self._spawned_once = True
            self.spawn_ablation_tab()
