"""Tests for Milestone M2: Hermetic Linux Packaging (.deb, pure-Go AppImage, static Go launchers, gem-store)."""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))


def _find_go() -> str | None:
    return shutil.which("go") or ("/usr/local/go/bin/go" if Path("/usr/local/go/bin/go").is_file() else None)


class TestGemStoreLauncher(unittest.TestCase):
    def test_cli_list_and_verify(self) -> None:
        from caustic import gem_store_launcher

        buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
            rc = gem_store_launcher.main(["list", "--json"])
        self.assertEqual(rc, 0)
        rows = json.loads(buf.getvalue())
        self.assertIsInstance(rows, list)
        self.assertGreater(len(rows), 0)

        buf2 = io.StringIO()
        with mock.patch("sys.stdout", buf2):
            rc2 = gem_store_launcher.main(["verify", "--json"])
        self.assertEqual(rc2, 0)
        ver = json.loads(buf2.getvalue())
        self.assertTrue(ver.get("ok"))

    def test_headless_default_falls_back_to_store_list(self) -> None:
        from caustic import gem_store_launcher

        clean_env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}
        buf = io.StringIO()
        with mock.patch.dict(os.environ, clean_env, clear=True):
            with mock.patch.object(gem_store_launcher, "launch_store_gui") as mock_gui:
                with mock.patch("sys.stdout", buf):
                    rc = gem_store_launcher.main([])
        self.assertEqual(rc, 0)
        mock_gui.assert_not_called()
        self.assertIn("app_store", buf.getvalue())

    def test_gui_flag_activates_app_store_on_caustic_window(self) -> None:
        from caustic import gem_store_launcher

        fake_win = mock.MagicMock()
        fake_gtk = mock.MagicMock()
        fake_gtk.init_check.return_value = (True, [])
        fake_glib = mock.MagicMock()
        fake_gi = mock.MagicMock()
        fake_repo = mock.MagicMock(Gtk=fake_gtk, GLib=fake_glib)

        fake_gtk_app = mock.MagicMock()
        fake_gtk_app.APP_ID = "com.nuclide.gem"
        fake_gtk_app.CausticWindow.return_value = fake_win
        fake_events = mock.MagicMock()

        with mock.patch.dict(
            sys.modules,
            {
                "gi": fake_gi,
                "gi.repository": fake_repo,
                "caustic.gtk_app": fake_gtk_app,
                "caustic.events": fake_events,
            },
        ):
            rc = gem_store_launcher.main(["--gui"])
        self.assertEqual(rc, 0)
        fake_gtk_app.CausticWindow.assert_called_once()
        _, kwargs = fake_gtk_app.CausticWindow.call_args
        self.assertFalse(kwargs.get("embed_terminal"))
        fake_win.activate_shell_app.assert_called_once_with("app_store")
        fake_win.present.assert_called_once()
        fake_gtk.main.assert_called_once()


class TestPureGoAppImageRuntime(unittest.TestCase):
    def test_byte_for_byte_extraction_parity_and_zero_rodata_magic(self) -> None:
        go_bin = _find_go()
        mksq = shutil.which("mksquashfs")
        if not go_bin or not mksq:
            self.skipTest("go or mksquashfs not available")

        with tempfile.TemporaryDirectory(prefix="test_appimage_rt_") as td:
            tmp = Path(td)
            go_stage = tmp / "go_rt"
            go_stage.mkdir()
            (go_stage / "go.mod").write_text("module test/appimage\n\ngo 1.22\n", encoding="utf-8")
            shutil.copy2(REPO_ROOT / "packaging" / "linux" / "appimage_runtime.go", go_stage / "appimage_runtime.go")

            rt_bin = tmp / "runtime_bin"
            env = dict(os.environ, CGO_ENABLED="0", GOOS="linux")
            subprocess.run(
                [go_bin, "build", "-ldflags=-s -w -X main.appVersion=2.10.0-test", "-o", str(rt_bin), "appimage_runtime.go"],
                cwd=str(go_stage),
                env=env,
                check=True,
            )

            # Verify zero contiguous "hsqs" literal in compiled ELF runtime
            rt_bytes = rt_bin.read_bytes()
            self.assertNotIn(b"hsqs", rt_bytes, "AppImage ELF runtime must not contain contiguous 'hsqs' literal")

            # Construct synthetic AppDir with multi-block, empty, nested, and symlink entries
            appdir = tmp / "Test.AppDir"
            (appdir / "usr" / "bin").mkdir(parents=True)
            (appdir / "usr" / "lib" / "nested").mkdir(parents=True)
            apprun = appdir / "AppRun"
            apprun.write_text("#!/bin/sh\necho APPDIR=$APPDIR GEM_HERMETIC=$GEM_HERMETIC ARG1=${1:-}\n", encoding="utf-8")
            apprun.chmod(0o755)
            (appdir / "usr" / "lib" / "empty.txt").write_bytes(b"")
            (appdir / "usr" / "lib" / "nested" / "big.bin").write_bytes(os.urandom(300 * 1024))
            (appdir / "usr" / "lib" / "nested" / "zeros.bin").write_bytes(b"\x00" * (160 * 1024))
            os.symlink("nested/big.bin", appdir / "usr" / "lib" / "big_link.bin")

            sqfs_file = tmp / "test.sqfs"
            subprocess.run(
                [mksq, str(appdir), str(sqfs_file), "-comp", "gzip", "-no-fragments", "-noappend", "-root-owned"],
                check=True,
                stdout=subprocess.DEVNULL,
            )

            bundle = tmp / "Test.AppImage"
            bundle.write_bytes(rt_bytes + sqfs_file.read_bytes())
            bundle.chmod(0o755)

            # Execute in a stripped PATH that has NO unsquashfs / fusermount
            empty_bin = tmp / "empty_path"
            empty_bin.mkdir()
            cache_dir = tmp / "cache"
            clean_env = {
                "PATH": f"{empty_bin}:/bin",
                "HOME": str(tmp / "home"),
                "XDG_CACHE_HOME": str(cache_dir),
            }

            help_res = subprocess.run([str(bundle), "--appimage-help"], env=clean_env, text=True, capture_output=True, check=True)
            self.assertIn("--appimage-extract", help_res.stdout)

            ver_res = subprocess.run([str(bundle), "--appimage-version"], env=clean_env, text=True, capture_output=True, check=True)
            self.assertIn("2.10.0-test", ver_res.stdout)

            extract_cwd = tmp / "extract_cwd"
            extract_cwd.mkdir()
            subprocess.run([str(bundle), "--appimage-extract"], env=clean_env, cwd=str(extract_cwd), check=True, stdout=subprocess.DEVNULL)
            extracted = extract_cwd / "squashfs-root"
            self.assertTrue((extracted / "AppRun").is_file())

            # Byte-for-byte parity check against source AppDir
            src_files: dict[str, tuple[str, str]] = {}
            for p in sorted(appdir.rglob("*")):
                rel = p.relative_to(appdir).as_posix()
                if p.is_symlink():
                    src_files[rel] = ("symlink", os.readlink(p))
                elif p.is_dir():
                    src_files[rel] = ("dir", "")
                else:
                    src_files[rel] = ("file", hashlib.sha384(p.read_bytes()).hexdigest())

            dst_files: dict[str, tuple[str, str]] = {}
            for p in sorted(extracted.rglob("*")):
                rel = p.relative_to(extracted).as_posix()
                if p.is_symlink():
                    dst_files[rel] = ("symlink", os.readlink(p))
                elif p.is_dir():
                    dst_files[rel] = ("dir", "")
                else:
                    dst_files[rel] = ("file", hashlib.sha384(p.read_bytes()).hexdigest())

            self.assertEqual(src_files, dst_files)
            self.assertTrue(os.access(extracted / "AppRun", os.X_OK))

            # Verify --appimage-extract-and-run executes AppRun with APPDIR & GEM_HERMETIC=1
            run_res = subprocess.run(
                [str(bundle), "--appimage-extract-and-run", "hello-m2"],
                env=clean_env,
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertIn("GEM_HERMETIC=1", run_res.stdout)
            self.assertIn("ARG1=hello-m2", run_res.stdout)


class TestStandaloneLauncherAndDistArtifacts(unittest.TestCase):
    def test_hermetic_launcher_rejects_unpinned_pubkey(self) -> None:
        go_bin = _find_go()
        if not go_bin:
            self.skipTest("go toolchain not available")

        import build_linux_packages as blp

        with tempfile.TemporaryDirectory(prefix="test_go_tamper_") as td:
            tmp = Path(td)
            (tmp / "go.mod").write_text("module test/launcher\n\ngo 1.22\n", encoding="utf-8")
            shutil.copy2(REPO_ROOT / "packaging" / "linux" / "gem_hermetic_launcher.go", tmp / "gem_hermetic_launcher.go")
            payload_tgz = tmp / "payload.tar.gz"
            payload_sha = blp.build_deterministic_payload_targz(REPO_ROOT, payload_tgz)

            # Build with an intentionally wrong 32-byte pinned pubkey
            wrong_pub_b64 = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
            bad_bin = tmp / "gem-dashboard-badkey"
            env = dict(os.environ, CGO_ENABLED="0", GOOS="linux")
            ldflags = (
                f"-s -w -X main.launcherRole=dashboard "
                f"-X main.payloadSHA384={payload_sha} "
                f"-X main.pinnedPubKeyB64={wrong_pub_b64} "
                f"-X main.appVersion=2.10.0"
            )
            subprocess.run([go_bin, "build", f"-ldflags={ldflags}", "-o", str(bad_bin), "gem_hermetic_launcher.go"], cwd=str(tmp), env=env, check=True)
            res = subprocess.run([str(bad_bin), "--verify-release"], text=True, capture_output=True, check=False)
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("does not match", res.stderr)

    def test_dist_artifacts_pass_isolated_hermetic_verification(self) -> None:
        dist_dir = REPO_ROOT / "dist"
        if not (dist_dir / "SHA384SUMS.release.txt").is_file():
            self.skipTest("dist/SHA384SUMS.release.txt not built yet")

        import verify_linux_hermetic as vlh

        rep = vlh.verify_all(dist_dir, forbidden_prefixes=(str(REPO_ROOT), "/home/cowboy/research/"))
        self.assertTrue(rep["ok"])
        self.assertNotEqual(rep["checks"]["deb"]["architecture"], "all")
        self.assertTrue(rep["checks"]["appimage"]["ok"])
        self.assertTrue(rep["checks"]["standalone"]["ok"])

    def test_install_gem_linux_fail_closed_and_verified_offline_install(self) -> None:
        dist_dir = REPO_ROOT / "dist"
        installer = REPO_ROOT / "scripts" / "install_gem_linux.sh"
        self.assertTrue(installer.is_file(), f"Missing installer script: {installer}")
        if not (dist_dir / "SHA384SUMS.release.txt.sig").is_file():
            self.skipTest("dist/SHA384SUMS.release.txt.sig not signed yet")

        with tempfile.TemporaryDirectory(prefix="test_gem_installer_") as td:
            tmp = Path(td)
            install_bin = tmp / "bin"
            clean_env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp / "home")}

            # 1. Valid offline install of static ELF64 binaries + AppImage verify-only under stripped env
            res_ok = subprocess.run(
                [
                    "bash",
                    str(installer),
                    "--artifact",
                    "static",
                    "--local-dir",
                    str(dist_dir),
                    "--install-dir",
                    str(install_bin),
                ],
                env=clean_env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res_ok.returncode, 0, f"Installer failed: {res_ok.stderr}\n{res_ok.stdout}")
            self.assertTrue((install_bin / "gem-dashboard").is_file())
            self.assertTrue((install_bin / "gem-store").is_file())
            self.assertTrue(os.access(install_bin / "gem-dashboard", os.X_OK))

            res_app = subprocess.run(
                [
                    "bash",
                    str(installer),
                    "--artifact",
                    "appimage",
                    "--local-dir",
                    str(dist_dir),
                    "--verify-only",
                ],
                env=clean_env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res_app.returncode, 0, f"AppImage verify-only failed: {res_app.stderr}")

            # 2. Tampered manifest must fail closed
            tamper_dir = tmp / "tamper_manifest"
            tamper_dir.mkdir()
            shutil.copy2(dist_dir / "SHA384SUMS.release.txt", tamper_dir / "SHA384SUMS.release.txt")
            shutil.copy2(dist_dir / "SHA384SUMS.release.txt.sig", tamper_dir / "SHA384SUMS.release.txt.sig")
            shutil.copy2(dist_dir / "GEM-2.10.0-x86_64.AppImage", tamper_dir / "GEM-2.10.0-x86_64.AppImage")
            with (tamper_dir / "SHA384SUMS.release.txt").open("ab") as fh:
                fh.write(b" ")
            res_bad_man = subprocess.run(
                ["bash", str(installer), "--artifact", "appimage", "--local-dir", str(tamper_dir), "--verify-only"],
                env=clean_env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(res_bad_man.returncode, 0)

            # 3. Missing .sig must fail closed
            (tamper_dir / "SHA384SUMS.release.txt.sig").unlink()
            res_nosig = subprocess.run(
                ["bash", str(installer), "--artifact", "appimage", "--local-dir", str(tamper_dir), "--verify-only"],
                env=clean_env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(res_nosig.returncode, 0)

            # 4. Tampered artifact binary with valid signed manifest must fail closed
            tamper_bin = tmp / "tamper_bin"
            tamper_bin.mkdir()
            shutil.copy2(dist_dir / "SHA384SUMS.release.txt", tamper_bin / "SHA384SUMS.release.txt")
            shutil.copy2(dist_dir / "SHA384SUMS.release.txt.sig", tamper_bin / "SHA384SUMS.release.txt.sig")
            (tamper_bin / "GEM-2.10.0-x86_64.AppImage").write_bytes(b"corrupted-payload")
            res_bad_bin = subprocess.run(
                ["bash", str(installer), "--artifact", "appimage", "--local-dir", str(tamper_bin), "--verify-only"],
                env=clean_env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(res_bad_bin.returncode, 0)
            self.assertIn("SHA-384 mismatch", res_bad_bin.stderr)

    def test_zero_em_dashes_in_m2_files(self) -> None:
        owned = [
            REPO_ROOT / "src" / "caustic" / "gem_store_launcher.py",
            REPO_ROOT / "packaging" / "linux" / "gem_hermetic_launcher.go",
            REPO_ROOT / "packaging" / "linux" / "appimage_runtime.go",
            REPO_ROOT / "scripts" / "build_linux_packages.py",
            REPO_ROOT / "scripts" / "verify_linux_hermetic.py",
            REPO_ROOT / "scripts" / "install_gem_linux.sh",
            REPO_ROOT / ".github" / "workflows" / "release.yml",
            REPO_ROOT / "tests" / "test_linux_hermetic_packaging.py",
        ]
        for p in owned:
            self.assertTrue(p.is_file(), f"Missing M2 file: {p}")
            self.assertNotIn("\u2014", p.read_text(encoding="utf-8"), f"Found U+2014 em dash in {p}")


if __name__ == "__main__":
    unittest.main()
