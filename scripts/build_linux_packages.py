#!/usr/bin/env python3
"""Build hermetic Linux and Python release artifacts into dist/.

Produces:
  1. Universal Python wheel (.whl) and sdist (.tar.gz)
  2. Debian/Ubuntu architecture-locked .deb package (with C99 .so libs)
  3. Static Go standalone ELF64 launchers (gem-dashboard-linux-<arch>,
     gem-store-linux-<arch>) with embedded .tar.gz payload + pure-Go
     Ed25519/SHA-384 verification
  4. Hermetic AppImage bundle (GEM-<ver>-<arch>.AppImage) powered by a pure-Go
     SquashFS v4 runtime (zero unsquashfs / libfuse2 runtime dependency)
  5. SHA384SUMS.release.txt manifest covering every artifact
"""
from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile

REPO_ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = REPO_ROOT / "dist"


def _read_version(repo_root: Path) -> str:
    init_py = repo_root / "src" / "caustic" / "__init__.py"
    text = init_py.read_text(encoding="utf-8")
    m = re.search(r'CAUSTIC_VERSION\s*=\s*["\']([^"\']+)["\']', text)
    if m:
        return m.group(1)
    raise RuntimeError(f"Could not resolve CAUSTIC_VERSION in {init_py}")


def _sha384(path: Path) -> str:
    h = hashlib.sha384()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _find_go() -> str:
    cand = shutil.which("go")
    if cand:
        return cand
    std = Path("/usr/local/go/bin/go")
    if std.is_file():
        return str(std)
    raise RuntimeError("Go toolchain not found on PATH or /usr/local/go/bin/go")


def _dpkg_arch() -> str:
    if shutil.which("dpkg"):
        out = subprocess.check_output(["dpkg", "--print-architecture"], text=True).strip()
        if out:
            return out
    mach = platform.machine().lower()
    return {"x86_64": "amd64", "aarch64": "arm64"}.get(mach, mach)


def _host_machine() -> str:
    mach = platform.machine().lower()
    return {"amd64": "x86_64", "arm64": "aarch64"}.get(mach, mach)


def ensure_c99_shared_libs(repo_root: Path) -> None:
    """Ensure C99 shared libraries exist before packaging."""
    c99_dir = repo_root / "native" / "c99"
    if not c99_dir.is_dir():
        raise FileNotFoundError(f"Missing native/c99 directory at {c99_dir}")
    if (c99_dir / "libgem_vdi.so").is_file():
        return
    if shutil.which("make") and shutil.which("gcc") and (c99_dir / "Makefile").is_file():
        subprocess.run(["make", "-C", str(c99_dir), "shared"], check=True)


def verify_pinned_signing_assets(repo_root: Path) -> str:
    """Validate that pinned Ed25519 pubkey and detached .sig files exist."""
    data_dir = repo_root / "src" / "caustic" / "data"
    pub_path = data_dir / "release_signing_ed25519.pub"
    store_sig = data_dir / "store_catalog.json.sig"
    upd_sig = data_dir / "update_channel.json.sig"

    missing = [str(p) for p in (pub_path, store_sig, upd_sig) if not p.is_file()]
    if missing:
        raise FileNotFoundError(
            "Missing M1 detached Ed25519 release signing assets: " + ", ".join(missing)
        )
    pub_b64 = pub_path.read_text(encoding="utf-8").strip()
    raw = base64.b64decode(pub_b64.encode("ascii"), validate=True)
    if len(raw) != 32:
        raise ValueError(f"Expected 32-byte Ed25519 public key in {pub_path}, got {len(raw)} bytes")
    return pub_b64


def _copy_hermetic_tree(repo_root: Path, pkg_root: Path) -> None:
    """Populate <pkg_root>/{python/{caustic,zoe_mode},native/c99,benchmarks,proofs}."""
    py_dir = pkg_root / "python"
    c99_dst = pkg_root / "native" / "c99"
    py_dir.mkdir(parents=True, exist_ok=True)
    c99_dst.mkdir(parents=True, exist_ok=True)

    ignore_py = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo")
    shutil.copytree(repo_root / "src" / "caustic", py_dir / "caustic", ignore=ignore_py)
    shutil.copytree(repo_root / "src" / "zoe_mode", py_dir / "zoe_mode", ignore=ignore_py)
    shutil.copytree(repo_root / "benchmarks", pkg_root / "benchmarks")
    shutil.copytree(repo_root / "proofs", pkg_root / "proofs", ignore=ignore_py)

    c99_src = repo_root / "native" / "c99"
    for item in sorted(c99_src.iterdir()):
        if not item.is_file():
            continue
        if item.suffix in (".so", ".c", ".h") or item.name.startswith("Makefile"):
            shutil.copy2(item, c99_dst / item.name)

    for fn in ("LICENSE", "NOTICE", "README.md"):
        src_fn = repo_root / fn
        if src_fn.is_file():
            shutil.copy2(src_fn, pkg_root / fn)


def _write_posix_wrappers(bin_dir: Path) -> None:
    """Write relative-prefix POSIX wrapper scripts in <bin_dir>."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    wrappers = (
        ("gem-dashboard", "caustic.cli"),
        ("gem-store", "caustic.gem_store_launcher"),
        ("gem-omr", "caustic.cli"),
        ("zoe-mode", "zoe_mode.cli"),
    )
    for cmd_name, module_call in wrappers:
        wrapper = bin_dir / cmd_name
        wrapper.write_text(
            "#!/bin/sh\n"
            'SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"\n'
            'PREFIX="$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)"\n'
            'LIB_DIR="$PREFIX/lib/llm-research-dashboard"\n'
            'if [ ! -d "$LIB_DIR/python" ] && [ -d "/usr/lib/llm-research-dashboard/python" ]; then\n'
            '    LIB_DIR="/usr/lib/llm-research-dashboard"\n'
            "fi\n"
            'export PYTHONPATH="$LIB_DIR/python${PYTHONPATH:+:$PYTHONPATH}"\n'
            'export ZOE_C99_DIR="$LIB_DIR/native/c99"\n'
            f'exec python3 -m {module_call} "$@"\n',
            encoding="utf-8",
        )
        wrapper.chmod(0o755)


def _write_desktop_entries(
    repo_root: Path,
    app_dir: Path,
    ico_svg_dir: Path,
    ico_png_dir: Path,
) -> list[Path]:
    """Write and validate .desktop launcher files and copy icons."""
    app_dir.mkdir(parents=True, exist_ok=True)
    ico_svg_dir.mkdir(parents=True, exist_ok=True)
    ico_png_dir.mkdir(parents=True, exist_ok=True)
    icons_src = repo_root / "src" / "caustic" / "icons"

    desktop_files: list[Path] = []

    gem_desktop = app_dir / "com.nuclide.gem.desktop"
    gem_desktop.write_text(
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
    desktop_files.append(gem_desktop)
    shutil.copy2(icons_src / "gem-icon.svg", ico_svg_dir / "com.nuclide.gem.svg")
    shutil.copy2(icons_src / "gem-icon.png", ico_png_dir / "com.nuclide.gem.png")

    browser_desktop = app_dir / "com.nuclide.gem.browser.desktop"
    browser_desktop.write_text(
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
    desktop_files.append(browser_desktop)
    shutil.copy2(icons_src / "gem-browser-icon.svg", ico_svg_dir / "com.nuclide.gem.browser.svg")
    shutil.copy2(icons_src / "gem-browser-icon.png", ico_png_dir / "com.nuclide.gem.browser.png")

    store_desktop = app_dir / "com.nuclide.gem.store.desktop"
    store_desktop.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=GEM App Center\n"
        "GenericName=GEM Software Store\n"
        "Comment=Signed App Center for optional GEM tools with atomic SHA-384 verification\n"
        "Keywords=GEM;Store;Apps;Software;\n"
        "Exec=gem-store --gui\n"
        "Icon=com.nuclide.gem.store\n"
        "Terminal=false\n"
        "Categories=Development;System;Utility;\n"
        "StartupWMClass=com.nuclide.gem\n",
        encoding="utf-8",
    )
    desktop_files.append(store_desktop)
    shutil.copy2(icons_src / "gem-icon.svg", ico_svg_dir / "com.nuclide.gem.store.svg")
    shutil.copy2(icons_src / "gem-icon.png", ico_png_dir / "com.nuclide.gem.store.png")

    validator = shutil.which("desktop-file-validate")
    if validator:
        for df in desktop_files:
            subprocess.run([validator, str(df)], check=True)
    return desktop_files


def build_deb(out_dir: Path, *, repo_root: Path = REPO_ROOT) -> Path:
    """Assemble an architecture-locked Debian/Ubuntu .deb package via dpkg-deb."""
    version = _read_version(repo_root)
    deb_arch = _dpkg_arch()
    stage = Path(tempfile.mkdtemp(prefix="gem_deb_"))
    try:
        pkg_root = stage / f"llm-research-dashboard_{version}_{deb_arch}"
        deb_dir = pkg_root / "DEBIAN"
        lib_dir = pkg_root / "usr" / "lib" / "llm-research-dashboard"
        bin_dir = pkg_root / "usr" / "bin"
        app_dir = pkg_root / "usr" / "share" / "applications"
        ico_svg_dir = pkg_root / "usr" / "share" / "icons" / "hicolor" / "scalable" / "apps"
        ico_png_dir = pkg_root / "usr" / "share" / "icons" / "hicolor" / "256x256" / "apps"

        for d in (deb_dir, lib_dir, bin_dir, app_dir, ico_svg_dir, ico_png_dir):
            d.mkdir(parents=True, exist_ok=True)

        _copy_hermetic_tree(repo_root, lib_dir)
        _write_posix_wrappers(bin_dir)
        _write_desktop_entries(repo_root, app_dir, ico_svg_dir, ico_png_dir)

        (deb_dir / "control").write_text(
            "Package: llm-research-dashboard\n"
            f"Version: {version}\n"
            "Section: science\n"
            "Priority: optional\n"
            f"Architecture: {deb_arch}\n"
            "Maintainer: Nicholas Michael Kloster <ablation@nuclide-research.com>\n"
            "Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-3.0, gir1.2-vte-2.91, python3-cairo\n"
            "Homepage: https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard\n"
            "Description: GEM (LLM Research Dashboard) native GTK3 workbench\n"
            " Three-column LLM research dashboard uniting Zoe Operational Metacognition\n"
            " equations, ABLATION taint firewalls, SQLite WAL storage, and live steering.\n",
            encoding="utf-8",
        )

        deb_out = out_dir / f"llm-research-dashboard_{version}_{deb_arch}.deb"
        subprocess.run(["dpkg-deb", "--build", "--root-owner-group", str(pkg_root), str(deb_out)], check=True)
        return deb_out
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def build_deterministic_payload_targz(repo_root: Path, out_targz: Path) -> str:
    """Create a deterministic gzipped tar payload and return its SHA-384 hex."""
    stage = Path(tempfile.mkdtemp(prefix="gem_payload_"))
    try:
        pkg_root = stage / "payload"
        _copy_hermetic_tree(repo_root, pkg_root)

        files: list[Path] = []
        for root_dir, dirnames, filenames in os.walk(pkg_root):
            dirnames.sort()
            filenames.sort()
            for dn in dirnames:
                files.append(Path(root_dir) / dn)
            for fn in filenames:
                files.append(Path(root_dir) / fn)
        files.sort(key=lambda p: p.relative_to(pkg_root).as_posix())

        with out_targz.open("wb") as raw_fh:
            with gzip.GzipFile(fileobj=raw_fh, mode="wb", mtime=0) as gz_fh:
                with tarfile.open(fileobj=gz_fh, mode="w") as tf:
                    for path in files:
                        rel = path.relative_to(pkg_root).as_posix()
                        ti = tf.gettarinfo(str(path), arcname=rel)
                        ti.uid = 0
                        ti.gid = 0
                        ti.uname = "root"
                        ti.gname = "root"
                        ti.mtime = 0
                        if ti.isreg():
                            with path.open("rb") as src_f:
                                tf.addfile(ti, src_f)
                        else:
                            tf.addfile(ti)
        return _sha384(out_targz)
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def build_standalone_binaries(
    out_dir: Path,
    *,
    repo_root: Path = REPO_ROOT,
    launcher_go: Path | None = None,
) -> list[Path]:
    """Build CGO_ENABLED=0 static Go launchers with embedded .tar.gz payload."""
    go_bin = _find_go()
    version = _read_version(repo_root)
    pub_b64 = verify_pinned_signing_assets(repo_root)
    machine = _host_machine()
    go_src = launcher_go or (REPO_ROOT / "packaging" / "linux" / "gem_hermetic_launcher.go")

    stage = Path(tempfile.mkdtemp(prefix="gem_go_launcher_"))
    try:
        (stage / "go.mod").write_text("module nuclide/hermetic\n\ngo 1.22\n", encoding="utf-8")
        shutil.copy2(go_src, stage / "gem_hermetic_launcher.go")
        payload_tgz = stage / "payload.tar.gz"
        payload_sha = build_deterministic_payload_targz(repo_root, payload_tgz)

        outputs: list[Path] = []
        env = dict(os.environ)
        env["CGO_ENABLED"] = "0"
        env["GOOS"] = "linux"
        env["GOARCH"] = {"x86_64": "amd64", "aarch64": "arm64"}.get(machine, machine)

        for role, out_name in (
            ("dashboard", f"gem-dashboard-linux-{machine}"),
            ("store", f"gem-store-linux-{machine}"),
        ):
            out_path = out_dir / out_name
            ldflags = (
                f"-s -w "
                f"-X main.launcherRole={role} "
                f"-X main.payloadSHA384={payload_sha} "
                f"-X main.pinnedPubKeyB64={pub_b64} "
                f"-X main.appVersion={version}"
            )
            subprocess.run(
                [go_bin, "build", f"-ldflags={ldflags}", "-o", str(out_path), "gem_hermetic_launcher.go"],
                cwd=str(stage),
                env=env,
                check=True,
            )
            out_path.chmod(0o755)
            outputs.append(out_path)
        return outputs
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def build_appimage(
    out_dir: Path,
    *,
    repo_root: Path = REPO_ROOT,
    runtime_go: Path | None = None,
) -> Path:
    """Build hermetic AppImage using pure-Go SquashFS v4 runtime + mksquashfs."""
    go_bin = _find_go()
    mksq = shutil.which("mksquashfs")
    if not mksq:
        raise RuntimeError("mksquashfs not found on PATH (install squashfs-tools)")

    version = _read_version(repo_root)
    machine = _host_machine()
    go_src = runtime_go or (REPO_ROOT / "packaging" / "linux" / "appimage_runtime.go")

    stage = Path(tempfile.mkdtemp(prefix="gem_appimage_"))
    try:
        go_stage = stage / "go_rt"
        go_stage.mkdir(parents=True, exist_ok=True)
        (go_stage / "go.mod").write_text("module nuclide/appimage\n\ngo 1.22\n", encoding="utf-8")
        shutil.copy2(go_src, go_stage / "appimage_runtime.go")

        runtime_bin = stage / "appimage_runtime"
        env = dict(os.environ)
        env["CGO_ENABLED"] = "0"
        env["GOOS"] = "linux"
        env["GOARCH"] = {"x86_64": "amd64", "aarch64": "arm64"}.get(machine, machine)
        subprocess.run(
            [
                go_bin,
                "build",
                f"-ldflags=-s -w -X main.appVersion={version}",
                "-o",
                str(runtime_bin),
                "appimage_runtime.go",
            ],
            cwd=str(go_stage),
            env=env,
            check=True,
        )

        appdir = stage / "GEM.AppDir"
        lib_dir = appdir / "usr" / "lib" / "llm-research-dashboard"
        bin_dir = appdir / "usr" / "bin"
        app_share = appdir / "usr" / "share" / "applications"
        ico_svg = appdir / "usr" / "share" / "icons" / "hicolor" / "scalable" / "apps"
        ico_png = appdir / "usr" / "share" / "icons" / "hicolor" / "256x256" / "apps"

        _copy_hermetic_tree(repo_root, lib_dir)
        _write_posix_wrappers(bin_dir)
        _write_desktop_entries(repo_root, app_share, ico_svg, ico_png)

        shutil.copy2(app_share / "com.nuclide.gem.desktop", appdir / "com.nuclide.gem.desktop")
        shutil.copy2(ico_png / "com.nuclide.gem.png", appdir / "com.nuclide.gem.png")
        shutil.copy2(ico_png / "com.nuclide.gem.png", appdir / ".DirIcon")

        apprun = appdir / "AppRun"
        apprun.write_text(
            "#!/bin/sh\n"
            'HERE="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"\n'
            'LIB="$HERE/usr/lib/llm-research-dashboard"\n'
            'export PYTHONPATH="$LIB/python${PYTHONPATH:+:$PYTHONPATH}"\n'
            'export ZOE_C99_DIR="$LIB/native/c99"\n'
            "export GEM_HERMETIC=1\n"
            'case "${ARGV0:-$0}" in\n'
            "    *gem-store*)\n"
            '        exec python3 -m caustic.gem_store_launcher "$@"\n'
            "        ;;\n"
            "esac\n"
            'if [ "${1:-}" = "gem-store" ]; then\n'
            "    shift\n"
            '    exec python3 -m caustic.gem_store_launcher "$@"\n'
            "fi\n"
            'exec python3 -m caustic.cli "$@"\n',
            encoding="utf-8",
        )
        apprun.chmod(0o755)

        sqfs_path = stage / "appdir.sqfs"
        subprocess.run(
            [
                mksq,
                str(appdir),
                str(sqfs_path),
                "-comp",
                "gzip",
                "-no-fragments",
                "-noappend",
                "-root-owned",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )

        appimage_out = out_dir / f"GEM-{version}-{machine}.AppImage"
        with appimage_out.open("wb") as out_fh:
            out_fh.write(runtime_bin.read_bytes())
            with sqfs_path.open("rb") as sq_fh:
                shutil.copyfileobj(sq_fh, out_fh, length=1 << 20)
        appimage_out.chmod(stat.S_IRWXU | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH)
        return appimage_out
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def seal_release_checksums(out_dir: Path, *, repo_root: Path = REPO_ROOT, require_sign: bool = False) -> Path:
    """Write and verify SHA384SUMS.release.txt (and detached Ed25519 .sig if signing key exists)."""
    skip_names = {"SHA384SUMS.release.txt", "SHA384SUMS.release.txt.sig", "release_signing_ed25519.pub"}
    files = sorted(p for p in out_dir.iterdir() if p.is_file() and p.name not in skip_names)
    lines = [f"{_sha384(p)}  {p.name}" for p in files]
    sums_path = out_dir / "SHA384SUMS.release.txt"
    sums_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if shutil.which("sha384sum"):
        subprocess.run(["sha384sum", "-c", sums_path.name], cwd=str(out_dir), check=True)

    pub_src = repo_root / "src" / "caustic" / "data" / "release_signing_ed25519.pub"
    if pub_src.is_file():
        shutil.copy2(pub_src, out_dir / "release_signing_ed25519.pub")

    sys.path.insert(0, str(repo_root / "src"))
    from caustic.gem_release_signing import (
        DEFAULT_PRIVATE_KEY_PATH,
        sign_detached_ed25519_file,
        verify_detached_ed25519_file,
    )

    if DEFAULT_PRIVATE_KEY_PATH.is_file():
        sign_detached_ed25519_file(sums_path, privkey_path=DEFAULT_PRIVATE_KEY_PATH)
        ver = verify_detached_ed25519_file(sums_path)
        if not ver.get("ok"):
            raise RuntimeError(f"Detached Ed25519 self-check failed for {sums_path}: {ver.get('error')}")
    elif require_sign:
        raise FileNotFoundError(f"Private signing key required but missing: {DEFAULT_PRIVATE_KEY_PATH}")
    return sums_path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build hermetic Linux release artifacts (.whl, .tar.gz, .deb, .AppImage, static launchers).")
    ap.add_argument("--repo-root", default=str(REPO_ROOT), help="Repository root path.")
    ap.add_argument("--out-dir", default=str(DIST_DIR), help="Output directory (default: dist/).")
    ap.add_argument("--skip-wheel", action="store_true", help="Skip python3 -m build (.whl/.tar.gz).")
    ap.add_argument("--keep-existing", action="store_true", help="Do not clean existing files in --out-dir first.")
    ap.add_argument("--require-sign", action="store_true", help="Fail if local Ed25519 private signing key is absent.")
    args = ap.parse_args(argv)

    repo_root = Path(args.repo_root).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if not args.keep_existing:
        for old in out_dir.glob("*"):
            if old.is_file():
                old.unlink()

    ensure_c99_shared_libs(repo_root)
    verify_pinned_signing_assets(repo_root)

    if not args.skip_wheel:
        subprocess.run([sys.executable, "-m", "build", "--no-isolation", "--outdir", str(out_dir)], cwd=str(repo_root), check=True)
    if shutil.which("dpkg-deb"):
        build_deb(out_dir, repo_root=repo_root)
    build_standalone_binaries(out_dir, repo_root=repo_root)
    if shutil.which("mksquashfs"):
        build_appimage(out_dir, repo_root=repo_root)

    sums_path = seal_release_checksums(out_dir, repo_root=repo_root, require_sign=args.require_sign)
    files = sorted(p for p in out_dir.iterdir() if p.is_file() and p.name != sums_path.name)
    for p in files:
        print(f"built {p.name} ({p.stat().st_size:,} bytes)")
    print(f"sealed {len(files)} artifacts -> {sums_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
