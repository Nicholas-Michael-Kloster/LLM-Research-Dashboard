"""Unit and live GTK3 tests for Two-Lane GEM Browser Onboarding (Non-Secret Import Only)."""
from __future__ import annotations

import builtins
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from caustic.browser_onboarding import (
    CONSTITUTIONAL_INVARIANTS,
    CONTRACT_VERSION,
    detect_default_browser,
    extract_bookmarks_from_chromium_json,
    import_non_secret_bookmarks,
    load_quick_launch_bookmarks,
)
from caustic.cli import build_parser
from caustic.events import CausticSession
from caustic.gem_browser import build_gem_home_html
from caustic.gem_browser_control import ManagedChromiumLauncher


def _write_exec(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    path.chmod(0o755)
    return path


def _sample_chromium_bookmarks() -> dict:
    return {
        "checksum": "abc",
        "roots": {
            "bookmark_bar": {
                "type": "folder",
                "name": "Bookmarks bar",
                "id": "1",
                "children": [
                    {
                        "type": "url",
                        "id": "10",
                        "name": "Nuclide Research",
                        "url": "https://www.nuclide-research.com/",
                    },
                    {
                        "type": "url",
                        "id": "11",
                        "name": "Duplicate Nuclide",
                        "url": "https://www.nuclide-research.com/",
                    },
                    {
                        "type": "url",
                        "id": "12",
                        "name": "Blocked XSS Bookmarklet",
                        "url": "javascript:alert(1)",
                    },
                    {
                        "type": "url",
                        "id": "13",
                        "name": "Blocked File URI",
                        "url": "file:///etc/passwd",
                    },
                    {
                        "type": "folder",
                        "id": "14",
                        "name": "ML Papers",
                        "children": [
                            {
                                "type": "url",
                                "id": "15",
                                "name": "arXiv cs.LG",
                                "url": "https://arxiv.org/list/cs.LG/recent",
                            },
                            {
                                "type": "url",
                                "id": "16",
                                "name": "Userinfo Sanitized",
                                "url": "https://alice:topsecret@example.org:8443/lab?q=1",
                            },
                        ],
                    },
                ],
            },
            "other": {"type": "folder", "name": "Other bookmarks", "id": "2", "children": []},
            "synced": {"type": "folder", "name": "Mobile bookmarks", "id": "3", "children": []},
        },
        "version": 1,
    }


class TestBrowserOnboardingCore(unittest.TestCase):
    def test_detect_default_browser_prefers_xdg_and_reads_no_local_state(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "home"
            fake_bin = Path(td) / "bin"
            brave_exe = _write_exec(fake_bin / "brave-browser")
            chrome_exe = _write_exec(fake_bin / "google-chrome")

            brave_default = home / ".config" / "BraveSoftware" / "Brave-Browser" / "Default"
            brave_default.mkdir(parents=True, exist_ok=True)
            (brave_default / "Bookmarks").write_text(json.dumps(_sample_chromium_bookmarks()), encoding="utf-8")
            # Place a mock Local State and assert it is NEVER opened during discovery
            local_state = brave_default.parent / "Local State"
            local_state.write_text('{"os_crypt": {"encrypted_key": "DO_NOT_READ"}}', encoding="utf-8")

            opened_names: list[str] = []
            real_open = builtins.open

            def _spy_open(file, *args, **kwargs):
                try:
                    opened_names.append(Path(os.fspath(file)).name)
                except Exception:
                    pass
                return real_open(file, *args, **kwargs)

            which_map = {
                "brave-browser": str(brave_exe),
                "google-chrome": str(chrome_exe),
            }
            with mock.patch("builtins.open", side_effect=_spy_open):
                det = detect_default_browser(
                    home=home,
                    platform_name="linux",
                    xdg_desktop="brave-browser.desktop",
                    which_fn=lambda name: which_map.get(name),
                )

            self.assertTrue(det["ok"])
            self.assertTrue(det["detected"])
            self.assertEqual(det["id"], "brave")
            self.assertEqual(det["name"], "Brave")
            self.assertTrue(det["supports_cdp"])
            self.assertEqual(det["recommended_lane"], "main_browser")
            self.assertEqual(det["binary"], str(brave_exe))
            self.assertEqual(det["preferred_bookmarks_source"]["id"], "brave")
            self.assertFalse(det["constitutional"]["cross_browser_credential_scraping"])
            self.assertTrue(det["constitutional"]["non_secret_import_only"])
            self.assertNotIn("Local State", opened_names)

    def test_import_non_secret_bookmarks_strictly_never_opens_or_copies_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_root = root / "mock-brave"
            src_default = src_root / "Default"
            src_net = src_default / "Network"
            src_net.mkdir(parents=True, exist_ok=True)

            bm_src = src_default / "Bookmarks"
            bm_src.write_text(json.dumps(_sample_chromium_bookmarks()), encoding="utf-8")

            # Seed realistic sensitive credential artifacts in the source Brave profile
            secret_files = [
                src_root / "Local State",
                src_default / "Cookies",
                src_net / "Cookies",
                src_default / "Login Data",
                src_default / "Web Data",
                src_default / "Secure Preferences",
            ]
            for sf in secret_files:
                sf.write_bytes(b"ENCRYPTED_CREDENTIAL_MATERIAL_MUST_NEVER_BE_READ")

            target_profile = root / "gem-isolated-profile"
            ql_path = root / "gem-webkit" / "quick_launch_bookmarks.json"

            opened_files: list[str] = []
            real_open = builtins.open

            def _spy_open(file, *args, **kwargs):
                try:
                    opened_files.append(Path(os.fspath(file)).name)
                except Exception:
                    pass
                return real_open(file, *args, **kwargs)

            with mock.patch("builtins.open", side_effect=_spy_open):
                res1 = import_non_secret_bookmarks(
                    bm_src,
                    target_profile,
                    source_name="Brave",
                    quick_launch_path=ql_path,
                )

            self.assertTrue(res1["ok"])
            self.assertEqual(res1["contract"], CONTRACT_VERSION)
            # 3 valid deduplicated HTTP/HTTPS bookmarks: Nuclide, arXiv, sanitized example.org
            self.assertEqual(res1["imported_count"], 3)
            self.assertEqual(res1["total_in_folder"], 3)
            self.assertFalse(res1["constitutional"]["cross_browser_credential_scraping"])
            self.assertTrue(res1["constitutional"]["non_secret_import_only"])

            # Hard security assertion: ZERO sensitive files opened
            for forbidden in ("Cookies", "Login Data", "Web Data", "Local State", "Secure Preferences"):
                self.assertNotIn(forbidden, opened_files, f"Sensitive file {forbidden!r} was opened!")
                self.assertIn(forbidden, res1["skipped_sensitive_files"])

            # Hard security assertion: ZERO sensitive files copied into target profile
            copied_names = {p.name for p in target_profile.rglob("*") if p.is_file()}
            self.assertEqual(copied_names, {"Bookmarks"})

            # Verify sanitized bookmark contents & no embedded credentials
            written_doc = json.loads((target_profile / "Default" / "Bookmarks").read_text(encoding="utf-8"))
            bar_children = written_doc["roots"]["bookmark_bar"]["children"]
            self.assertEqual(len(bar_children), 1)
            self.assertEqual(bar_children[0]["name"], "Imported from Brave")
            urls = [c["url"] for c in bar_children[0]["children"]]
            self.assertEqual(
                urls,
                [
                    "https://www.nuclide-research.com/",
                    "https://arxiv.org/list/cs.LG/recent",
                    "https://example.org:8443/lab?q=1",
                ],
            )
            self.assertNotIn("topsecret", json.dumps(written_doc))

            # Idempotent re-import adds 0 duplicates
            res2 = import_non_secret_bookmarks(
                bm_src,
                target_profile,
                source_name="Brave",
                quick_launch_path=ql_path,
            )
            self.assertTrue(res2["ok"])
            self.assertEqual(res2["imported_count"], 0)
            self.assertEqual(res2["total_in_folder"], 3)

            # Quick-launch tiles mirror cleanly into gem://home HTML
            ql = load_quick_launch_bookmarks(ql_path)
            self.assertEqual(ql["source_name"], "Brave")
            self.assertEqual(len(ql["items"]), 3)
            home_html = build_gem_home_html("test-sess", [], quick_launch_bookmarks=ql)
            self.assertIn("Imported Bookmarks (Brave", home_html)
            self.assertIn("https://arxiv.org/list/cs.LG/recent", home_html)

            # Attempting to pass any forbidden file directly is refused with PermissionError
            for bad_path in (src_default / "Cookies", src_default / "Login Data", src_root / "Local State"):
                with self.assertRaises(PermissionError):
                    extract_bookmarks_from_chromium_json(bad_path)
                with self.assertRaises(PermissionError):
                    import_non_secret_bookmarks(bad_path, target_profile)

    def test_managed_chromium_launcher_two_lane_commands(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            fake_brave = _write_exec(root / "brave-browser")
            fake_chrome = _write_exec(root / "google-chrome")
            prof_dir = root / "isolated-prof"

            # Lane 1: main_browser rides user's own browser without overriding --user-data-dir
            lane1 = ManagedChromiumLauncher(
                port=9222,
                mode="main_browser",
                browser_binary=str(fake_brave),
            )
            plan1 = lane1.build_launch_command(
                "https://www.nuclide-research.com/",
                detected={"name": "Brave", "id": "brave", "supports_cdp": True, "binary": str(fake_brave)},
            )
            self.assertTrue(plan1["ok"])
            self.assertEqual(plan1["mode"], "main_browser")
            self.assertEqual(plan1["binary"], str(fake_brave))
            self.assertIn("--remote-debugging-address=127.0.0.1", plan1["cmd"])
            self.assertIn("--remote-debugging-port=9222", plan1["cmd"])
            self.assertFalse(any(arg.startswith("--user-data-dir=") for arg in plan1["cmd"]))
            self.assertFalse(plan1["constitutional"]["cross_browser_credential_scraping"])

            # Lane 2: isolated sets dedicated --user-data-dir + clean flags
            lane2 = ManagedChromiumLauncher(
                port=9223,
                mode="isolated",
                profile_dir=prof_dir,
                browser_binary=str(fake_chrome),
            )
            plan2 = lane2.build_launch_command("https://www.nuclide-research.com/")
            self.assertTrue(plan2["ok"])
            self.assertEqual(plan2["mode"], "isolated")
            self.assertIn(f"--user-data-dir={prof_dir}", plan2["cmd"])
            self.assertIn("--remote-debugging-port=9223", plan2["cmd"])
            self.assertIn("--no-first-run", plan2["cmd"])

            # Ephemeral always forces isolated mode
            eph = ManagedChromiumLauncher(ephemeral=True, browser_binary=str(fake_chrome))
            self.assertEqual(eph.mode, "isolated")

            # Invalid mode rejected cleanly
            with self.assertRaises(ValueError):
                ManagedChromiumLauncher(mode="cookie_theft")

    def test_cli_parser_onboarding_subcommands(self) -> None:
        ap = build_parser()
        ns_det = ap.parse_args(["browser", "detect-default", "--json"])
        self.assertEqual(ns_det.browser_action, "detect-default")
        self.assertTrue(ns_det.json)

        ns_imp = ap.parse_args(["browser", "import-bookmarks", "--json"])
        self.assertEqual(ns_imp.browser_action, "import-bookmarks")

        ns_iso = ap.parse_args(
            ["browser", "launch-chromium", "--mode", "isolated", "--no-import-bookmarks", "--cdp-port", "9222"]
        )
        self.assertEqual(ns_iso.mode, "isolated")
        self.assertTrue(ns_iso.no_import_bookmarks)


class TestBrowserOnboardingLiveGtkDrawer(unittest.TestCase):
    @unittest.skipUnless(
        os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"),
        "Requires live display for GTK3 Browser drawer wiring test",
    )
    def test_drawer_buttons_and_redacted_bookmark_import_event(self) -> None:
        from caustic.burp_engines import build_browser_pilot_drawer

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            session = CausticSession(root / "session")
            try:
                drawer = build_browser_pilot_drawer(session, enable_background_poller=False)
                self.assertIn("btn_my_browser", drawer)
                self.assertIn("btn_sandbox", drawer)
                self.assertIn("btn_gem_chromium", drawer)
                self.assertIn("btn_import_bookmarks", drawer)
                self.assertIn("My Browser (", drawer["btn_my_browser"].get_label())
                self.assertEqual(drawer["btn_import_bookmarks"].get_label(), "Import Bookmarks")

                src_dir = root / "mock-src" / "Default"
                src_dir.mkdir(parents=True, exist_ok=True)
                bm_file = src_dir / "Bookmarks"
                bm_file.write_text(json.dumps(_sample_chromium_bookmarks()), encoding="utf-8")
                (src_dir / "Cookies").write_bytes(b"SECRET")

                res = drawer["import_bookmarks"](
                    bm_file,
                    root / "target-prof",
                    quick_launch_path=root / "ql.json",
                )
                self.assertTrue(res["ok"])
                self.assertEqual(res["imported_count"], 3)
                self.assertEqual(res["event"]["phase"], "BROWSER_BOOKMARKS_IMPORTED")
                self.assertFalse(res["event"]["payload"]["constitutional"]["cross_browser_credential_scraping"])

                events = [
                    json.loads(line)
                    for line in (root / "session" / "events.jsonl").read_text(encoding="utf-8").splitlines()
                    if line.strip()
                ]
                self.assertTrue(any(ev.get("phase") == "BROWSER_BOOKMARKS_IMPORTED" for ev in events))
                drawer["stop"]()
            finally:
                session.close()

    def test_save_remove_and_native_browser_bookmarks_bar(self) -> None:
        from caustic.browser_onboarding import (
            is_url_bookmarked,
            load_quick_launch_bookmarks,
            remove_quick_launch_bookmark,
            save_quick_launch_bookmark,
        )
        from caustic.gem_browser import open_gem_browser, webkit2_available

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ql = root / "quick_launch_bookmarks.json"
            bad = save_quick_launch_bookmark("javascript:alert(1)", "XSS", quick_launch_path=ql)
            self.assertFalse(bad["ok"])
            ok1 = save_quick_launch_bookmark("https://www.nuclide-research.com/", "Nuclide", quick_launch_path=ql)
            self.assertTrue(ok1["ok"])
            self.assertTrue(ok1["added"])
            self.assertTrue(is_url_bookmarked("https://www.nuclide-research.com/", quick_launch_path=ql))
            self.assertEqual(len(load_quick_launch_bookmarks(ql)["items"]), 1)

            if webkit2_available():
                session = CausticSession(root / "session")
                win = open_gem_browser(
                    session,
                    initial_url="gem://home",
                    persistent_profile=False,
                    enable_control_server=False,
                    bookmarks_path=ql,
                )
                try:
                    # Non-empty bookmarks store shows clean horizontal bookmarks bar with 1 pill
                    self.assertTrue(win.bookmarks_bar.get_visible())
                    self.assertEqual(len(win.bookmarks_bar.get_children()), 1)
                    # Removing the last bookmark auto-hides the bar cleanly
                    rm = remove_quick_launch_bookmark("https://www.nuclide-research.com/", quick_launch_path=ql)
                    self.assertTrue(rm["removed"])
                    win.refresh_bookmarks_bar()
                    self.assertFalse(win.bookmarks_bar.get_visible())
                    self.assertFalse(is_url_bookmarked("https://www.nuclide-research.com/", quick_launch_path=ql))
                finally:
                    win.destroy()
                    session.close()


if __name__ == "__main__":
    unittest.main()
