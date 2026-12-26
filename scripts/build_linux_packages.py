#!/usr/bin/env python3
"""Build Linux and Python release artifacts (.whl, .tar.gz, .deb) into dist/."""
from __future__ import annotations

import hashlib
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))
from caustic import CAUSTIC_VERSION  # noqa: E402

DIST_DIR = REPO_ROOT / "dist"


def _sha384(path: Path) -> str:
    h = hashlib.sha384()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_deb(out_dir: Path) -> Path:
    """Assemble a clean Debian/Ubuntu .deb package via dpkg-deb."""
    stage = Path(tempfile.mkdtemp(prefix="gem_deb_"))
    try:
        pkg_root = stage / f"llm-research-dashboard_{CAUSTIC_VERSION}_all"
        deb_dir = pkg_root / "DEBIAN"
        lib_dir = pkg_root / "usr" / "lib" / "llm-research-dashboard"
        bin_dir = pkg_root / "usr" / "bin"
        app_dir = pkg_root / "usr" / "share" / "applications"
        ico_svg_dir = pkg_root / "usr" / "share" / "icons" / "hicolor" / "scalable" / "apps"
        ico_png_dir = pkg_root / "usr" / "share" / "icons" / "hicolor" / "256x256" / "apps"

        for d in (deb_dir, lib_dir, bin_dir, app_dir, ico_svg_dir, ico_png_dir):
            d.mkdir(parents=True, exist_ok=True)

        # Copy source, bundled benchmarks, proofs, LICENSE, NOTICE
        shutil.copytree(REPO_ROOT / "src" / "caustic", lib_dir / "caustic", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        shutil.copytree(REPO_ROOT / "src" / "zoe_mode", lib_dir / "zoe_mode", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        shutil.copytree(REPO_ROOT / "benchmarks", lib_dir / "benchmarks")
        shutil.copytree(REPO_ROOT / "proofs", lib_dir / "proofs")
        for fn in ("LICENSE", "NOTICE", "README.md"):
            if (REPO_ROOT / fn).is_file():
                shutil.copy2(REPO_ROOT / fn, lib_dir / fn)

        # Wrapper executables
        for cmd_name, module_call in (
            ("gem-dashboard", "caustic.cli"),
            ("gem-omr", "caustic.cli"),
            ("zoe-mode", "zoe_mode.cli"),
        ):
            wrapper = bin_dir / cmd_name
            wrapper.write_text(
                "#!/bin/sh\n"
                'export PYTHONPATH="/usr/lib/llm-research-dashboard${PYTHONPATH:+:$PYTHONPATH}"\n'
                f'exec python3 -m {module_call} "$@"\n',
                encoding="utf-8",
            )
            wrapper.chmod(0o755)

        # Desktop launcher + icons
        (app_dir / "com.nuclide.gem.desktop").write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=GEM\n"
            "GenericName=LLM Research Dashboard\n"
            "Comment=Black-box multi-model steering, ABLATION taint firewall, and Zoe Operational Metacognition workbench\n"
            "Keywords=GEM;LLM;Research;Dashboard;\n"
            "Exec=gem-dashboard gui\n"
            "Icon=com.nuclide.gem\n"
            "Terminal=false\n"
            "Categories=Development;Science;Utility;\n"
            "StartupWMClass=com.nuclide.gem\n",
            encoding="utf-8",
        )
        shutil.copy2(REPO_ROOT / "src" / "caustic" / "icons" / "gem-icon.svg", ico_svg_dir / "com.nuclide.gem.svg")
        shutil.copy2(REPO_ROOT / "src" / "caustic" / "icons" / "gem-icon.png", ico_png_dir / "com.nuclide.gem.png")

        (app_dir / "com.nuclide.gem.browser.desktop").write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=GEM Browser\n"
            "GenericName=Isolated Optical Security Browser\n"
            "Comment=Isolated WebKit2GTK GEM Browser sandbox with DOM taint scanning and loopback Agent Handoff\n"
            "Keywords=GEM;Browser;Sandbox;Security;WebKit;\n"
            "Exec=gem-dashboard browser-window\n"
            "Icon=com.nuclide.gem.browser\n"
            "Terminal=false\n"
            "Categories=Network;WebBrowser;Development;Security;\n"
            "StartupWMClass=com.nuclide.gem.browser\n",
            encoding="utf-8",
        )
        shutil.copy2(REPO_ROOT / "src" / "caustic" / "icons" / "gem-browser-icon.svg", ico_svg_dir / "com.nuclide.gem.browser.svg")
        shutil.copy2(REPO_ROOT / "src" / "caustic" / "icons" / "gem-browser-icon.png", ico_png_dir / "com.nuclide.gem.browser.png")

        # DEBIAN/control
        (deb_dir / "control").write_text(
            "Package: llm-research-dashboard\n"
            f"Version: {CAUSTIC_VERSION}\n"
            "Section: science\n"
            "Priority: optional\n"
            "Architecture: all\n"
            "Maintainer: Nicholas Michael Kloster <ablation@nuclide-research.com>\n"
            "Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-3.0, gir1.2-vte-2.91, python3-cairo\n"
            "Homepage: https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard\n"
            "Description: GEM (LLM Research Dashboard) native GTK3 workbench\n"
            " Three-column LLM research dashboard uniting Zoe Operational Metacognition\n"
            " equations, ABLATION taint firewalls, SQLite WAL storage, and live steering.\n",
            encoding="utf-8",
        )

        deb_out = out_dir / f"llm-research-dashboard_{CAUSTIC_VERSION}_all.deb"
        subprocess.run(["dpkg-deb", "--build", "--root-owner-group", str(pkg_root), str(deb_out)], check=True)
        return deb_out
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def main() -> int:
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    for old in DIST_DIR.glob("*"):
        if old.is_file():
            old.unlink()
    # 1. Build universal wheel + sdist
    subprocess.run([sys.executable, "-m", "build", "--no-isolation", "--outdir", str(DIST_DIR)], cwd=str(REPO_ROOT), check=True)
    # 2. Build Debian/Ubuntu .deb if dpkg-deb is present
    if shutil.which("dpkg-deb"):
        build_deb(DIST_DIR)
    # 3. Write SHA384SUMS.release.txt
    files = sorted(p for p in DIST_DIR.iterdir() if p.is_file() and p.name != "SHA384SUMS.release.txt")
    lines = [f"{_sha384(p)}  {p.name}" for p in files]
    (DIST_DIR / "SHA384SUMS.release.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for p in files:
        print(f"built {p.name} ({p.stat().st_size:,} bytes)")
    print(f"sealed {len(files)} artifacts -> dist/SHA384SUMS.release.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
