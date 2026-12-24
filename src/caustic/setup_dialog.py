"""Native GTK3 Burp-Suite-style Model & Provider Setup Dialog for GEM.

Four guided tabs so any outside researcher can configure local/remote models by hand
without leaving GEM or touching config files:
  1. Quick Setup & Status   (live Ollama, Zoe :8088, Cloud APIs, Custom Models, Offline Replay)
  2. Add Model / Endpoint   (by-hand loader, .gguf Browse picker, masked API key, Test Connection)
  3. Saved Models           (manage ~/.config/caustic/custom_models.json with 0600 permissions)
  4. OMR Method Presets     (1-click Operational Metacognition Research workflows)
"""
from __future__ import annotations

import threading
from typing import Any, Callable

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from .models_hub import download_ollama_model
from .setup_store import (
    OMR_METHOD_PRESETS,
    PROVIDER_LABELS,
    PROVIDER_TYPES,
    add_custom_model,
    get_setup_status,
    load_custom_models,
    redact_models_list,
    remove_custom_model,
    test_model_connection,
)
from .starter_kits import FAQ_PROMPTS, evaluate_starter_kits


class ModelSetupDialog(Gtk.Dialog):
    """Guided 4-tab Model & Provider Setup Dialog."""

    def __init__(
        self,
        parent: Gtk.Window | None,
        *,
        on_models_changed: Callable[[], None] | None = None,
        on_set_target: Callable[[str], None] | None = None,
        on_toggle_scout: Callable[[str], None] | None = None,
        on_apply_preset: Callable[[dict[str, Any]], None] | None = None,
        on_send_to_terminal: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(title="GEM Model & Provider Setup", transient_for=parent, flags=0)
        self.add_button("Close", Gtk.ResponseType.CLOSE)
        self.set_default_size(780, 560)
        self._on_models_changed = on_models_changed
        self._on_set_target = on_set_target
        self._on_toggle_scout = on_toggle_scout
        self._on_apply_preset = on_apply_preset
        self._on_send_to_terminal = on_send_to_terminal

        area = self.get_content_area()
        area.set_border_width(8)
        area.set_spacing(6)

        self.notebook = Gtk.Notebook()
        area.pack_start(self.notebook, True, True, 0)

        self._build_status_tab()
        self._build_add_tab()
        self._build_saved_tab()
        self._build_presets_tab()
        self._build_starter_guides_tab()

        self.status_bar = Gtk.Label(label="Credentials are saved locally in ~/.config/caustic/custom_models.json (0600, never logged).", xalign=0)
        area.pack_start(self.status_bar, False, False, 0)

        self.refresh_saved_list()
        self.refresh_status_async()
        self.show_all()

    # -------------------------------------------------------- Tab 1: Status
    def _build_status_tab(self) -> None:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(8)
        hdr = Gtk.Box(spacing=6)
        hdr.pack_start(Gtk.Label(label="Environment & Provider Readiness", xalign=0), True, True, 0)
        b_det = Gtk.Button(label="Auto-Detect All")
        b_det.connect("clicked", lambda *_: self.refresh_status_async())
        hdr.pack_end(b_det, False, False, 0)
        box.pack_start(hdr, False, False, 0)

        # item, status, details
        self.status_store = Gtk.ListStore(str, str, str)
        self.status_tree = Gtk.TreeView(model=self.status_store)
        for idx, title in enumerate(("Provider / Component", "Status", "Details")):
            col = Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=idx)
            col.set_resizable(True)
            self.status_tree.append_column(col)
        sc = Gtk.ScrolledWindow()
        sc.add(self.status_tree)
        box.pack_start(sc, True, True, 0)

        self.notebook.append_page(box, Gtk.Label(label="Quick Setup & Status"))

    def refresh_status_async(self) -> None:
        self.status_store.clear()
        self.status_store.append(["Scanning...", "...", "Checking Ollama, Zoe LLM (:8088), Cloud APIs, and custom models"])

        def work() -> None:
            st = get_setup_status(offline=False)
            GLib.idle_add(self._fill_status, st)

        threading.Thread(target=work, daemon=True).start()

    def _fill_status(self, st: dict[str, Any]) -> bool:
        self.status_store.clear()
        pr = st.get("providers_ready") or {}
        zoe = st.get("zoe_llm") or {}
        self.status_store.append([
            "Zoe White-Box LLM (:8088)",
            "ONLINE" if zoe.get("online") else "PORTABLE FALLBACK",
            f"{zoe.get('model_id')} ({zoe.get('latency_ms')} ms, top_logprobs)" if zoe.get("online") else f"Offline at {zoe.get('url')} (Zoe will use your active/custom model)",
        ])
        self.status_store.append([
            "Local Ollama",
            "ONLINE" if st.get("ollama_online") else "OFFLINE",
            f"{st.get('ollama_count', 0)} models at {st.get('ollama_host', 'http://127.0.0.1:11434')}",
        ])
        for label, key in (
            ("Google Gemini API", "gemini_api"),
            ("Google Gemini CLI", "gemini_cli"),
            ("DeepSeek Cloud API", "deepseek"),
            ("OpenAI API", "openai"),
            ("Anthropic Claude API", "anthropic"),
        ):
            self.status_store.append([label, "READY" if pr.get(key) else "NOT SET", "Detected from environment" if pr.get(key) else "Add in 'Add Model / Endpoint' or export API key"])
        self.status_store.append([
            "Saved Custom Models",
            f"{len(st.get('custom_models') or [])} saved",
            str(st.get("custom_models_path", "")),
        ])
        self.status_store.append([
            "Offline Replay Suite",
            "READY",
            "5 verified OMR demos (zero API keys required)",
        ])
        return False

    # -------------------------------------------------------- Tab 2: Add Model
    def _build_add_tab(self) -> None:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(8)
        grid = Gtk.Grid(column_spacing=10, row_spacing=8)

        grid.attach(Gtk.Label(label="Provider:", xalign=1), 0, 0, 1, 1)
        self.prov_combo = Gtk.ComboBoxText()
        for p in PROVIDER_TYPES:
            self.prov_combo.append(p, PROVIDER_LABELS[p])
        self.prov_combo.set_active(0)
        self.prov_combo.connect("changed", lambda *_: self._on_provider_changed())
        grid.attach(self.prov_combo, 1, 0, 2, 1)

        grid.attach(Gtk.Label(label="Display Name:", xalign=1), 0, 1, 1, 1)
        self.name_entry = Gtk.Entry(placeholder_text="e.g. Local vLLM Qwen or Zoe :8088")
        self.name_entry.set_hexpand(True)
        grid.attach(self.name_entry, 1, 1, 2, 1)

        grid.attach(Gtk.Label(label="Base URL:", xalign=1), 0, 2, 1, 1)
        self.url_entry = Gtk.Entry(placeholder_text="http://127.0.0.1:8088 or https://api.example.com/v1")
        grid.attach(self.url_entry, 1, 2, 2, 1)

        grid.attach(Gtk.Label(label="Model ID:", xalign=1), 0, 3, 1, 1)
        self.model_entry = Gtk.Entry(placeholder_text="e.g. Qwen/Qwen4-35B-A3B or ministral-3:8b")
        grid.attach(self.model_entry, 1, 3, 2, 1)

        grid.attach(Gtk.Label(label="Local .gguf File:", xalign=1), 0, 4, 1, 1)
        self.gguf_entry = Gtk.Entry(placeholder_text="Optional local GGUF file path")
        grid.attach(self.gguf_entry, 1, 4, 1, 1)
        self.gguf_browse_btn = Gtk.Button(label="Browse...")
        self.gguf_browse_btn.connect("clicked", lambda *_: self._browse_gguf())
        grid.attach(self.gguf_browse_btn, 2, 4, 1, 1)

        grid.attach(Gtk.Label(label="API Key (masked):", xalign=1), 0, 5, 1, 1)
        self.key_entry = Gtk.Entry(placeholder_text="Stored 0600 locally (leave blank if local/env)")
        self.key_entry.set_visibility(False)
        grid.attach(self.key_entry, 1, 5, 2, 1)

        grid.attach(Gtk.Label(label="Or Env Var:", xalign=1), 0, 6, 1, 1)
        self.env_entry = Gtk.Entry(placeholder_text="e.g. OPENAI_API_KEY or GEMINI_API_KEY")
        grid.attach(self.env_entry, 1, 6, 2, 1)

        grid.attach(Gtk.Label(label="Default Role:", xalign=1), 0, 7, 1, 1)
        self.role_combo = Gtk.ComboBoxText()
        for r_id, r_lbl in (("catalog", "Catalog Only"), ("target", "Set as Active Target"), ("scout", "Add to Scout Jury")):
            self.role_combo.append(r_id, r_lbl)
        self.role_combo.set_active(0)
        grid.attach(self.role_combo, 1, 7, 2, 1)

        box.pack_start(grid, False, False, 0)

        btns = Gtk.Box(spacing=8)
        self.test_btn = Gtk.Button(label="Test Connection")
        self.test_btn.connect("clicked", lambda *_: self._on_test_clicked())
        self.save_btn = Gtk.Button(label="Save & Add to Rack")
        self.save_btn.connect("clicked", lambda *_: self._on_save_clicked())
        btns.pack_start(self.test_btn, False, False, 0)
        btns.pack_start(self.save_btn, False, False, 0)
        box.pack_start(btns, False, False, 0)

        self.test_result_label = Gtk.Label(label="", xalign=0)
        self.test_result_label.set_line_wrap(True)
        box.pack_start(self.test_result_label, False, False, 0)

        self._on_provider_changed()
        self.notebook.append_page(box, Gtk.Label(label="Add Model / Endpoint"))

    def _on_provider_changed(self) -> None:
        prov = self.prov_combo.get_active_id() or "openai-compat"
        if prov == "zoe" and not self.url_entry.get_text().strip():
            self.url_entry.set_text("http://127.0.0.1:8088")
        elif prov == "ollama" and not self.url_entry.get_text().strip():
            self.url_entry.set_text("http://127.0.0.1:11434")
        is_gguf = prov == "gguf"
        self.gguf_entry.set_sensitive(is_gguf)
        self.gguf_browse_btn.set_sensitive(is_gguf)

    def _browse_gguf(self) -> None:
        dlg = Gtk.FileChooserDialog(
            title="Select Local .gguf Model",
            parent=self,
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        flt = Gtk.FileFilter()
        flt.set_name("GGUF Weights (*.gguf)")
        flt.add_pattern("*.gguf")
        dlg.add_filter(flt)
        if dlg.run() == Gtk.ResponseType.OK:
            path = dlg.get_filename() or ""
            self.gguf_entry.set_text(path)
            if not self.model_entry.get_text().strip():
                self.model_entry.set_text(path.rsplit("/", 1)[-1])
        dlg.destroy()

    def _on_test_clicked(self) -> None:
        prov = self.prov_combo.get_active_id() or "openai-compat"
        url = self.url_entry.get_text().strip()
        mid = self.model_entry.get_text().strip()
        key = self.key_entry.get_text().strip()
        env_var = self.env_entry.get_text().strip()
        gguf = self.gguf_entry.get_text().strip()
        self.test_result_label.set_text("Testing connection...")

        def work() -> None:
            res = test_model_connection(
                provider=prov, model_id=mid, base_url=url, api_key=key, api_key_env=env_var, gguf_path=gguf
            )
            msg = res.get("message") if res.get("ok") else f"Failed: {res.get('error', 'unreachable')}"
            GLib.idle_add(self.test_result_label.set_text, str(msg))

        threading.Thread(target=work, daemon=True).start()

    def _on_save_clicked(self) -> None:
        prov = self.prov_combo.get_active_id() or "openai-compat"
        role = self.role_combo.get_active_id() or "catalog"
        try:
            entry = add_custom_model(
                name=self.name_entry.get_text().strip(),
                provider=prov,
                model_id=self.model_entry.get_text().strip(),
                base_url=self.url_entry.get_text().strip(),
                api_key=self.key_entry.get_text().strip(),
                api_key_env=self.env_entry.get_text().strip(),
                gguf_path=self.gguf_entry.get_text().strip(),
                role=role,
            )
        except Exception as exc:
            self.test_result_label.set_text(f"Save error: {exc}")
            return
        self.key_entry.set_text("")
        self.test_result_label.set_text(f"Saved {entry['spec']} (0600).")
        self.refresh_saved_list()
        self.refresh_status_async()
        if role == "target" and self._on_set_target is not None:
            self._on_set_target(entry["spec"])
        elif role == "scout" and self._on_toggle_scout is not None:
            self._on_toggle_scout(entry["spec"])
        if self._on_models_changed is not None:
            self._on_models_changed()

    # -------------------------------------------------------- Tab 3: Saved
    def _build_saved_tab(self) -> None:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(8)
        # id, spec, name, provider, base_url, key_status
        self.saved_store = Gtk.ListStore(str, str, str, str, str, str)
        self.saved_tree = Gtk.TreeView(model=self.saved_store)
        for idx, title in ((1, "Spec"), (2, "Name"), (3, "Provider"), (4, "Endpoint / Path"), (5, "Auth")):
            col = Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=idx)
            col.set_resizable(True)
            self.saved_tree.append_column(col)
        sc = Gtk.ScrolledWindow()
        sc.add(self.saved_tree)
        box.pack_start(sc, True, True, 0)

        acts = Gtk.Box(spacing=6)
        for lbl, cb in (
            ("Test Selected", self._saved_test),
            ("Set Target", self._saved_set_target),
            ("Toggle Scout", self._saved_toggle_scout),
            ("Remove", self._saved_remove),
        ):
            b = Gtk.Button(label=lbl)
            b.connect("clicked", lambda *_a, fn=cb: fn())
            acts.pack_start(b, False, False, 0)
        box.pack_start(acts, False, False, 0)
        self.saved_status = Gtk.Label(label="", xalign=0)
        box.pack_start(self.saved_status, False, False, 0)

        self.notebook.append_page(box, Gtk.Label(label="Saved Models"))

    def refresh_saved_list(self) -> None:
        self.saved_store.clear()
        for m in redact_models_list(load_custom_models()):
            loc = m.get("base_url") or m.get("gguf_path") or "(provider default)"
            auth = "key set" if m.get("has_api_key") else "none"
            self.saved_store.append([str(m["id"]), str(m["spec"]), str(m["name"]), str(m["provider"]), str(loc), auth])

    def _saved_selected(self) -> list[str] | None:
        model, it = self.saved_tree.get_selection().get_selected()
        return list(model[it]) if it is not None else None

    def _saved_test(self) -> None:
        row = self._saved_selected()
        if not row:
            return
        eid = row[0]
        raw = next((m for m in load_custom_models() if m.get("id") == eid), None)
        if not raw:
            return
        self.saved_status.set_text(f"Testing {raw['spec']}...")

        def work() -> None:
            res = test_model_connection(
                provider=str(raw.get("provider", "openai-compat")),
                model_id=str(raw.get("model_id", "")),
                base_url=str(raw.get("base_url", "")),
                api_key=str(raw.get("api_key", "")),
                api_key_env=str(raw.get("api_key_env", "")),
                gguf_path=str(raw.get("gguf_path", "")),
            )
            msg = res.get("message") if res.get("ok") else f"Failed: {res.get('error', 'unreachable')}"
            GLib.idle_add(self.saved_status.set_text, f"{raw['spec']}: {msg}")

        threading.Thread(target=work, daemon=True).start()

    def _saved_set_target(self) -> None:
        row = self._saved_selected()
        if row and self._on_set_target is not None:
            self._on_set_target(row[1])
            self.saved_status.set_text(f"Active target set to {row[1]}")

    def _saved_toggle_scout(self) -> None:
        row = self._saved_selected()
        if row and self._on_toggle_scout is not None:
            self._on_toggle_scout(row[1])
            self.saved_status.set_text(f"Toggled scout {row[1]}")

    def _saved_remove(self) -> None:
        row = self._saved_selected()
        if not row:
            return
        if remove_custom_model(row[0]):
            self.saved_status.set_text(f"Removed {row[1]}")
            self.refresh_saved_list()
            self.refresh_status_async()
            if self._on_models_changed is not None:
                self._on_models_changed()

    # -------------------------------------------------------- Tab 4: Presets
    def _build_presets_tab(self) -> None:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(8)
        box.pack_start(Gtk.Label(label="Reproduce Operational Metacognition Research workflows in one click:", xalign=0), False, False, 0)

        # id, title, summary
        self.preset_store = Gtk.ListStore(str, str, str)
        for p in OMR_METHOD_PRESETS:
            self.preset_store.append([p["id"], p["title"], p["summary"]])
        self.preset_tree = Gtk.TreeView(model=self.preset_store)
        for idx, title in ((1, "OMR Method Preset"), (2, "Description")):
            col = Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=idx)
            col.set_resizable(True)
            self.preset_tree.append_column(col)
        sc = Gtk.ScrolledWindow()
        sc.add(self.preset_tree)
        box.pack_start(sc, True, True, 0)

        row = Gtk.Box(spacing=8)
        b_apply = Gtk.Button(label="Apply Preset (Load Target & Scouts)")
        b_apply.connect("clicked", lambda *_: self._apply_selected_preset())
        row.pack_start(b_apply, False, False, 0)
        box.pack_start(row, False, False, 0)

        self.preset_status = Gtk.Label(label="", xalign=0)
        self.preset_status.set_line_wrap(True)
        box.pack_start(self.preset_status, False, False, 0)
        self.notebook.append_page(box, Gtk.Label(label="OMR Method Presets"))

    def _apply_selected_preset(self) -> None:
        model, it = self.preset_tree.get_selection().get_selected()
        if it is None:
            return
        pid = str(model[it][0])
        preset = next((p for p in OMR_METHOD_PRESETS if p["id"] == pid), None)
        if not preset:
            return
        if self._on_apply_preset is not None:
            self._on_apply_preset(preset)
        self.preset_status.set_text(f"Applied '{preset['title']}'. CLI equivalent: {preset['cli_command']}")

    # -------------------------------------------------------- Tab 5: Starter Kits & Guides
    def _build_starter_guides_tab(self) -> None:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(8)

        box.pack_start(Gtk.Label(label="Starter Model Kits (RAM-checked for this machine):", xalign=0), False, False, 0)
        self._kits = evaluate_starter_kits()
        # id, title, size, ram_fit, summary
        self.kit_store = Gtk.ListStore(str, str, str, str, str)
        for k in self._kits:
            sz = "0 GB" if k["approx_gb"] <= 0 else f"~{k['approx_gb']} GB"
            self.kit_store.append([k["id"], k["title"], sz, k["ram_fit"], k["summary"]])
        self.kit_tree = Gtk.TreeView(model=self.kit_store)
        for idx, title in ((1, "Starter Kit"), (2, "Disk"), (3, "RAM Fit"), (4, "What It Includes")):
            col = Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=idx)
            col.set_resizable(True)
            self.kit_tree.append_column(col)
        ksc = Gtk.ScrolledWindow()
        ksc.set_min_content_height(110)
        ksc.add(self.kit_tree)
        box.pack_start(ksc, False, False, 0)

        krow = Gtk.Box(spacing=6)
        b_pull = Gtk.Button(label="Load / Pull Selected Kit")
        b_pull.connect("clicked", lambda *_: self._load_or_pull_selected_kit())
        krow.pack_start(b_pull, False, False, 0)
        self.kit_status = Gtk.Label(label="Select a kit or copy any AI Agent walkthrough prompt below.", xalign=0)
        self.kit_status.set_line_wrap(True)
        krow.pack_start(self.kit_status, True, True, 0)
        box.pack_start(krow, False, False, 0)

        box.pack_start(Gtk.Label(label="Prompt-Powered FAQ (Copy into any AI agent or send to GEM terminal):", xalign=0), False, False, 0)
        # id, question, prompt
        self.faq_store = Gtk.ListStore(str, str, str)
        for fp in FAQ_PROMPTS:
            self.faq_store.append([fp["id"], fp["question"], fp["prompt"]])
        self.faq_tree = Gtk.TreeView(model=self.faq_store)
        col_q = Gtk.TreeViewColumn("Question / Walkthrough", Gtk.CellRendererText(), text=1)
        col_q.set_resizable(True)
        self.faq_tree.append_column(col_q)
        fsc = Gtk.ScrolledWindow()
        fsc.set_min_content_height(150)
        fsc.add(self.faq_tree)
        box.pack_start(fsc, True, True, 0)

        frow = Gtk.Box(spacing=6)
        b_copy = Gtk.Button(label="Copy Prompt")
        b_copy.connect("clicked", lambda *_: self._copy_selected_faq())
        b_send = Gtk.Button(label="Send Prompt to Terminal")
        b_send.set_sensitive(self._on_send_to_terminal is not None)
        b_send.connect("clicked", lambda *_: self._send_selected_faq())
        frow.pack_start(b_copy, False, False, 0)
        frow.pack_start(b_send, False, False, 0)
        box.pack_start(frow, False, False, 0)

        self.notebook.append_page(box, Gtk.Label(label="Starter Kits & Guides"))

    def _load_or_pull_selected_kit(self) -> None:
        model, it = self.kit_tree.get_selection().get_selected()
        if it is None:
            return
        kid = str(model[it][0])
        kit = next((k for k in self._kits if k["id"] == kid), None)
        if not kit:
            return
        if not kit["ollama_tags"]:
            if self._on_apply_preset is not None:
                self._on_apply_preset({
                    "preferred_target": kit["target"],
                    "fallback_target": kit["target"],
                    "preferred_scouts": kit["scouts"],
                    "fallback_scouts": kit["scouts"],
                })
            self.kit_status.set_text(f"Loaded {kit['title']}. Run 'gem-dashboard demo' to start immediately.")
            return
        tags = list(kit["ollama_tags"])
        self.kit_status.set_text(f"Pulling {len(tags)} Ollama models in background: {', '.join(tags)}...")

        def work() -> None:
            ok_tags: list[str] = []
            for tag in tags:
                GLib.idle_add(self.kit_status.set_text, f"Pulling ollama/{tag}...")
                try:
                    res = download_ollama_model(tag)
                    if res.get("ok"):
                        ok_tags.append(tag)
                except Exception as exc:
                    GLib.idle_add(self.kit_status.set_text, f"Ollama pull failed on {tag}: {str(exc)[:100]}")
                    return
            GLib.idle_add(self.kit_status.set_text, f"Ready: pulled {', '.join(ok_tags)}.")
            if self._on_models_changed is not None:
                GLib.idle_add(self._on_models_changed)

        threading.Thread(target=work, daemon=True).start()

    def _copy_selected_faq(self) -> None:
        model, it = self.faq_tree.get_selection().get_selected()
        if it is None:
            return
        prompt_text = str(model[it][2])
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(prompt_text, -1)
        self.kit_status.set_text(f"Copied prompt '{model[it][1]}' to clipboard.")

    def _send_selected_faq(self) -> None:
        model, it = self.faq_tree.get_selection().get_selected()
        if it is None or self._on_send_to_terminal is None:
            return
        fid = str(model[it][0])
        self._on_send_to_terminal(f"gem-dashboard guides --id {fid}")
        self.kit_status.set_text(f"Sent walkthrough '{fid}' to active terminal.")
