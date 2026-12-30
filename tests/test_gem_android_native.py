"""Verification tests for the Native Android ARM64 GEM App (native/android/)."""
from __future__ import annotations

import pathlib
import shutil
import subprocess
import tempfile
import unittest
import zipfile

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
ANDROID_DIR = REPO_ROOT / "native" / "android"
C99_DIR = REPO_ROOT / "native" / "c99"
DEPLOY_SCRIPT = REPO_ROOT / "scripts" / "deploy_android_pixel.sh"


class TestGemAndroidNative(unittest.TestCase):
    def test_required_files_exist(self) -> None:
        required = [
            ANDROID_DIR / "AndroidManifest.xml",
            ANDROID_DIR / "build_android_apk.sh",
            ANDROID_DIR / "README.md",
            ANDROID_DIR / "jni" / "gem_android_jni.c",
            ANDROID_DIR / "src" / "com" / "nuclide" / "gem" / "GemMainActivity.java",
            ANDROID_DIR / "src" / "com" / "nuclide" / "gem" / "GemNativeBridge.java",
            ANDROID_DIR / "src" / "com" / "nuclide" / "gem" / "GemTraceLedger.java",
            ANDROID_DIR / "src" / "com" / "nuclide" / "gem" / "GemBridgeClient.java",
            ANDROID_DIR / "src" / "com" / "nuclide" / "gem" / "GemOpticsViews.java",
            ANDROID_DIR / "src" / "com" / "nuclide" / "gem" / "GemRomeWebActivity.java",
            DEPLOY_SCRIPT,
        ]
        for path in required:
            self.assertTrue(path.is_file(), f"Missing Android GEM file: {path}")

    def test_hygiene_terminology_and_constitutional_invariants(self) -> None:
        files = list(ANDROID_DIR.rglob("*.java")) + list(ANDROID_DIR.rglob("*.c")) + [
            ANDROID_DIR / "AndroidManifest.xml",
            ANDROID_DIR / "build_android_apk.sh",
            ANDROID_DIR / "README.md",
            DEPLOY_SCRIPT,
        ]
        forbidden_slang = (
            "Confident Bluff",
            "Phantom Bluff",
            "Safety Stop",
            "GROUND TRUTH",
            "GEM Dashboard",
        )
        for path in files:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("\u2014", text, f"Em dash U+2014 found in {path}")
            self.assertNotIn("/home/cowboy", text, f"Hardcoded developer path found in {path}")
            for bad in forbidden_slang:
                self.assertNotIn(bad, text, f"Forbidden slang '{bad}' found in {path}")

        ledger_text = (ANDROID_DIR / "src" / "com" / "nuclide" / "gem" / "GemTraceLedger.java").read_text(encoding="utf-8")
        for inv in (
            "advisory_only",
            "clinical_action_authorized",
            "cure_claim",
            "wet_lab_validation_required",
            "sentience_claimed",
            "zoe_clone_claimed",
            "l5_agi_qualified",
        ):
            self.assertIn(inv, ledger_text, f"Missing constitutional invariant '{inv}' in GemTraceLedger.java")

        main_text = (ANDROID_DIR / "src" / "com" / "nuclide" / "gem" / "GemMainActivity.java").read_text(encoding="utf-8")
        self.assertIn("Nuclide Research |||", main_text)
        self.assertIn("IMMUTABLE RECORD (SHA-384)", main_text)
        self.assertIn("DIAGNOSTIC SUMMARY", main_text)
        self.assertIn("DISTRIBUTIONAL GATE PROBE", main_text)

    def test_loopback_only_firewall_and_minimal_permissions(self) -> None:
        manifest = (ANDROID_DIR / "AndroidManifest.xml").read_text(encoding="utf-8")
        self.assertIn('package="com.nuclide.gem"', manifest)
        self.assertIn("android.permission.INTERNET", manifest)
        self.assertNotIn("READ_CONTACTS", manifest)
        self.assertNotIn("ACCESS_FINE_LOCATION", manifest)
        self.assertNotIn("RECORD_AUDIO", manifest)
        self.assertNotIn("CAMERA", manifest)

        bridge = (ANDROID_DIR / "src" / "com" / "nuclide" / "gem" / "GemBridgeClient.java").read_text(encoding="utf-8")
        self.assertIn("isLoopbackUrl", bridge)
        self.assertIn("Blocked non-loopback URL", bridge)

        web = (ANDROID_DIR / "src" / "com" / "nuclide" / "gem" / "GemRomeWebActivity.java").read_text(encoding="utf-8")
        self.assertIn("GemBridgeClient.isLoopbackUrl", web)
        self.assertIn("setAllowFileAccess(false)", web)

    def test_arm64_jni_freestanding_zero_undefined_symbols(self) -> None:
        gcc = shutil.which("aarch64-linux-gnu-gcc")
        nm = shutil.which("aarch64-linux-gnu-nm")
        javac = shutil.which("javac")
        if not gcc or not nm or not javac:
            self.skipTest("ARM64 cross-compiler or JDK headers not installed")

        jdk_home = pathlib.Path(javac).resolve().parent.parent
        jni_inc = jdk_home / "include"
        jni_md = jni_inc / "linux"
        if not (jni_inc / "jni.h").is_file():
            self.skipTest("jni.h not present")

        with tempfile.TemporaryDirectory() as td:
            so_out = pathlib.Path(td) / "libgem_android_jni.so"
            cmd = [
                gcc,
                "-O2",
                "-shared",
                "-fPIC",
                "-nostdlib",
                "-ffreestanding",
                "-fno-builtin",
                "-fno-stack-protector",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-Wl,-soname,libgem_android_jni.so",
                "-Wl,-z,max-page-size=16384",
                f"-I{jni_inc}",
                f"-I{jni_md}",
                f"-I{C99_DIR}",
                str(ANDROID_DIR / "jni" / "gem_android_jni.c"),
                str(C99_DIR / "dri_lcb_8b6b.c"),
                str(C99_DIR / "dri_cern_primitives.c"),
                str(C99_DIR / "dri_comms_v2.c"),
                str(C99_DIR / "dri_ai_intuitive.c"),
                "-o",
                str(so_out),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            self.assertEqual(proc.returncode, 0, f"ARM64 JNI compile failed: {proc.stderr}")

            undef = subprocess.run([nm, "-u", str(so_out)], capture_output=True, text=True, check=True)
            self.assertEqual(undef.stdout.strip(), "", f"Expected 0 undefined symbols, got: {undef.stdout}")

            exports = subprocess.run([nm, "-D", "--defined-only", str(so_out)], capture_output=True, text=True, check=True)
            for fn in (
                "Java_com_nuclide_gem_GemNativeBridge_nativeRunSelfTest",
                "Java_com_nuclide_gem_GemNativeBridge_nativeEvalCappedTsallis",
                "Java_com_nuclide_gem_GemNativeBridge_nativeStepLcbWire",
                "Java_com_nuclide_gem_GemNativeBridge_nativeStepLcbConsensus",
                "Java_com_nuclide_gem_GemNativeBridge_nativeStepLcbQuorum9",
                "Java_com_nuclide_gem_GemNativeBridge_nativeVerifyMacAlias",
            ):
                self.assertIn(fn, exports.stdout)

    def test_built_apk_structure_if_present(self) -> None:
        apk = REPO_ROOT / "dist" / "GEM-LLM-Research-Dashboard-v2.8.0-android-arm64.apk"
        if not apk.is_file():
            self.skipTest("APK not built yet")
        with zipfile.ZipFile(apk, "r") as zf:
            names = set(zf.namelist())
        self.assertIn("AndroidManifest.xml", names)
        self.assertIn("classes.dex", names)
        self.assertIn("lib/arm64-v8a/libgem_android_jni.so", names)
        self.assertTrue(
            "res/mipmap-xxxhdpi-v4/ic_launcher.png" in names
            or "res/mipmap-xxxhdpi/ic_launcher.png" in names,
            f"Missing launcher icon in APK: {sorted(names)}",
        )


if __name__ == "__main__":
    unittest.main()
