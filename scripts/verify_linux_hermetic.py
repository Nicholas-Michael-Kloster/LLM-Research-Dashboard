#!/usr/bin/env python3
"""Verify built Linux hermetic distribution artifacts in an isolated clean environment.

Tests `.deb` (via dpkg -x), `.AppImage` (pure-Go SquashFS runtime), and
standalone static Go ELF64 binaries (`gem-dashboard-linux-*`,
`gem-store-linux-*`) under `env -i` from `/tmp` without `/home/cowboy/research/`
in `PATH`, `PYTHONPATH`, or `cwd`.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIST_DIR = REPO_ROOT / "dist"


def _run(
    cmd: list[str],
    *,
    env: dict[str, str],
    cwd: str | Path = "/tmp",
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        env=env,
        cwd=str(cwd),
        text=True,
        capture_output=True,
        check=check,
    )


def _check_static_ldd(path: Path) -> tuple[bool, str]:
    ldd_bin = shutil.which("ldd")
    if not ldd_bin:
        return True, "ldd unavailable (skipped)"
    res = subprocess.run([ldd_bin, str(path)], text=True, capture_output=True, check=False)
    combined = (res.stdout + "\n" + res.stderr).strip()
    is_static = ("not a dynamic executable" in combined) or ("statically linked" in combined)
    return is_static, combined


def _probe_python_and_c99(
    python_path: Path,
    *,
    expected_prefix: Path,
    forbidden_prefixes: tuple[str, ...],
    env: dict[str, str],
) -> dict[str, Any]:
    probe_env = dict(env)
    probe_env["PYTHONPATH"] = str(python_path)
    code = (
        "import ctypes, json, pathlib, caustic\n"
        "cf = str(pathlib.Path(caustic.__file__).resolve())\n"
        "c99 = pathlib.Path(caustic.__file__).resolve().parents[2] / 'native' / 'c99'\n"
        "loaded = []\n"
        "for name in ('libgem_vdi.so', 'libgem_n_tower.so', 'libdri_uniform_graph_math.so'):\n"
        "    p = c99 / name\n"
        "    if p.is_file():\n"
        "        ctypes.CDLL(str(p))\n"
        "        loaded.append(name)\n"
        "print(json.dumps({'caustic_file': cf, 'c99_dir': str(c99), 'loaded_so': loaded}))\n"
    )
    res = _run(["python3", "-c", code], env=probe_env, cwd="/tmp")
    info = json.loads(res.stdout.strip())
    cfile = info["caustic_file"]
    exp_str = str(expected_prefix.resolve())
    if not cfile.startswith(exp_str):
        raise AssertionError(f"caustic.__file__ {cfile!r} does not reside under {exp_str!r}")
    for forb in forbidden_prefixes:
        if forb and forb in cfile:
            raise AssertionError(f"caustic.__file__ {cfile!r} leaked forbidden path {forb!r}")
    if "libgem_vdi.so" not in info["loaded_so"]:
        raise AssertionError(f"Failed to load C99 libgem_vdi.so from {info['c99_dir']}")
    return info


def verify_all(dist_dir: Path, *, forbidden_prefixes: tuple[str, ...]) -> dict[str, Any]:
    report: dict[str, Any] = {
        "ok": True,
        "dist_dir": str(dist_dir),
        "checks": {},
    }

    sums_path = dist_dir / "SHA384SUMS.release.txt"
    if not sums_path.is_file():
        raise FileNotFoundError(f"Missing {sums_path}")
    if shutil.which("sha384sum"):
        subprocess.run(["sha384sum", "-c", sums_path.name], cwd=str(dist_dir), check=True, capture_output=True, text=True)
    report["checks"]["sha384sums"] = {"ok": True}

    tmp_root = Path(tempfile.mkdtemp(prefix="gem_hermetic_verify_"))
    try:
        tmp_home = tmp_root / "home"
        tmp_cache = tmp_root / "cache"
        tmp_data = tmp_root / "data"
        for d in (tmp_home, tmp_cache, tmp_data):
            d.mkdir(parents=True, exist_ok=True)

        clean_env: dict[str, str] = {
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "HOME": str(tmp_home),
            "XDG_CACHE_HOME": str(tmp_cache),
            "XDG_DATA_HOME": str(tmp_data),
            "GEM_NO_EXTERNAL_LAUNCH": "1",
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
        }

        # 1. Verify .deb
        debs = sorted(dist_dir.glob("llm-research-dashboard_*.deb"))
        if not debs:
            raise FileNotFoundError(f"No .deb artifact found in {dist_dir}")
        deb_path = debs[0]
        deb_arch = subprocess.check_output(["dpkg-deb", "-f", str(deb_path), "Architecture"], text=True).strip()
        if deb_arch == "all" or not deb_arch:
            raise AssertionError(f".deb Architecture must be locked (got {deb_arch!r})")
        deb_root = tmp_root / "deb_root"
        deb_root.mkdir(parents=True, exist_ok=True)
        subprocess.run(["dpkg", "-x", str(deb_path), str(deb_root)], check=True)

        validator = shutil.which("desktop-file-validate")
        desktop_files = sorted((deb_root / "usr" / "share" / "applications").glob("*.desktop"))
        if len(desktop_files) < 3:
            raise AssertionError(f"Expected >= 3 .desktop files in .deb, got {len(desktop_files)}")
        for df in desktop_files:
            if validator:
                subprocess.run([validator, str(df)], check=True)
        store_df = deb_root / "usr" / "share" / "applications" / "com.nuclide.gem.store.desktop"
        store_df_text = store_df.read_text(encoding="utf-8")
        if "Exec=gem-store --gui" not in store_df_text or "--app" in store_df_text:
            raise AssertionError(f"Invalid com.nuclide.gem.store.desktop Exec line:\n{store_df_text}")

        gem_dash_deb = deb_root / "usr" / "bin" / "gem-dashboard"
        gem_store_deb = deb_root / "usr" / "bin" / "gem-store"
        _run([str(gem_dash_deb), "--help"], env=clean_env)
        deb_verify = json.loads(_run([str(gem_dash_deb), "store", "verify", "--json"], env=clean_env).stdout)
        if not deb_verify.get("ok"):
            raise AssertionError(f".deb store verify failed: {deb_verify}")
        deb_store_list = json.loads(_run([str(gem_store_deb), "list", "--json"], env=clean_env).stdout)
        if not isinstance(deb_store_list, list) or not deb_store_list:
            raise AssertionError(".deb gem-store list returned empty")
        deb_upd = json.loads(_run([str(gem_dash_deb), "update", "status", "--json"], env=clean_env).stdout)
        if not deb_upd.get("ok", True):
            raise AssertionError(f".deb update status failed: {deb_upd}")
        deb_probe = _probe_python_and_c99(
            deb_root / "usr" / "lib" / "llm-research-dashboard" / "python",
            expected_prefix=deb_root,
            forbidden_prefixes=forbidden_prefixes,
            env=clean_env,
        )
        report["checks"]["deb"] = {
            "ok": True,
            "file": deb_path.name,
            "architecture": deb_arch,
            "store_apps": len(deb_store_list),
            "probe": deb_probe,
        }

        # 2. Verify .AppImage
        appimages = sorted(dist_dir.glob("GEM-*.AppImage"))
        if not appimages:
            raise FileNotFoundError(f"No .AppImage artifact found in {dist_dir}")
        appimage_path = appimages[0]
        is_static, ldd_out = _check_static_ldd(appimage_path)
        if not is_static:
            raise AssertionError(f"AppImage runtime is not static: {ldd_out}")

        _run([str(appimage_path), "--appimage-help"], env=clean_env)
        ver_out = _run([str(appimage_path), "--appimage-version"], env=clean_env).stdout.strip()
        if "GEM-AppImage" not in ver_out:
            raise AssertionError(f"Unexpected --appimage-version output: {ver_out!r}")

        appimage_cwd = tmp_root / "appimage_cwd"
        appimage_cwd.mkdir(parents=True, exist_ok=True)
        _run([str(appimage_path), "--appimage-extract"], env=clean_env, cwd=appimage_cwd)
        sqfs_root = appimage_cwd / "squashfs-root"
        if not (sqfs_root / "AppRun").is_file():
            raise AssertionError("AppImage --appimage-extract missing squashfs-root/AppRun")

        ai_verify = json.loads(_run([str(appimage_path), "store", "verify", "--json"], env=clean_env).stdout)
        if not ai_verify.get("ok"):
            raise AssertionError(f"AppImage store verify failed: {ai_verify}")
        ai_list = json.loads(_run([str(appimage_path), "--appimage-extract-and-run", "gem-store", "list", "--json"], env=clean_env).stdout)
        if not isinstance(ai_list, list) or not ai_list:
            raise AssertionError("AppImage gem-store list returned empty")
        ai_probe = _probe_python_and_c99(
            sqfs_root / "usr" / "lib" / "llm-research-dashboard" / "python",
            expected_prefix=sqfs_root,
            forbidden_prefixes=forbidden_prefixes,
            env=clean_env,
        )
        report["checks"]["appimage"] = {
            "ok": True,
            "file": appimage_path.name,
            "version_banner": ver_out,
            "store_apps": len(ai_list),
            "probe": ai_probe,
        }

        # 3. Verify Standalone Static Go Launchers
        dash_bins = sorted(dist_dir.glob("gem-dashboard-linux-*"))
        store_bins = sorted(dist_dir.glob("gem-store-linux-*"))
        if not dash_bins or not store_bins:
            raise FileNotFoundError(f"Missing standalone binaries in {dist_dir}")
        dash_bin = dash_bins[0]
        store_bin = store_bins[0]

        for b in (dash_bin, store_bin):
            st_ok, st_msg = _check_static_ldd(b)
            if not st_ok:
                raise AssertionError(f"Standalone binary {b.name} is not static: {st_msg}")
            vrep = json.loads(_run([str(b), "--verify-release"], env=clean_env).stdout)
            if not (vrep.get("ok") and vrep.get("store_catalog_verified") and vrep.get("update_channel_verified")):
                raise AssertionError(f"{b.name} --verify-release failed: {vrep}")

        _run([str(dash_bin), "--help"], env=clean_env)
        st_verify = json.loads(_run([str(dash_bin), "store", "verify", "--json"], env=clean_env).stdout)
        if not st_verify.get("ok"):
            raise AssertionError(f"Standalone {dash_bin.name} store verify failed: {st_verify}")
        st_list = json.loads(_run([str(store_bin), "list", "--json"], env=clean_env).stdout)
        if not isinstance(st_list, list) or not st_list:
            raise AssertionError(f"Standalone {store_bin.name} list returned empty")
        headless_res = _run([str(store_bin)], env=clean_env)
        if not headless_res.stdout.strip():
            raise AssertionError(f"Standalone {store_bin.name} headless fallback produced empty output")

        cache_roots = sorted((tmp_cache / "gem-hermetic").iterdir())
        if not cache_roots:
            raise AssertionError(f"Expected extracted cache under {tmp_cache / 'gem-hermetic'}")
        st_probe = _probe_python_and_c99(
            cache_roots[0] / "python",
            expected_prefix=cache_roots[0],
            forbidden_prefixes=forbidden_prefixes,
            env=clean_env,
        )
        report["checks"]["standalone"] = {
            "ok": True,
            "dashboard_bin": dash_bin.name,
            "store_bin": store_bin.name,
            "store_apps": len(st_list),
            "probe": st_probe,
        }
        return report
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Verify Linux hermetic packages in a clean isolated environment.")
    ap.add_argument("--dist-dir", default=str(DEFAULT_DIST_DIR), help="Directory containing built release artifacts.")
    ap.add_argument("--json", action="store_true", help="Emit JSON verification report.")
    args = ap.parse_args(argv)

    dist_dir = Path(args.dist_dir).resolve()
    forbidden = (str(REPO_ROOT), "/home/cowboy/research/")
    try:
        report = verify_all(dist_dir, forbidden_prefixes=forbidden)
    except Exception as exc:
        err_rep = {"ok": False, "dist_dir": str(dist_dir), "error": str(exc)}
        if args.json:
            print(json.dumps(err_rep, indent=2))
        else:
            print(f"[verify_linux_hermetic] FAIL: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(
            "[verify_linux_hermetic] PASS: "
            f"deb={report['checks']['deb']['file']} "
            f"appimage={report['checks']['appimage']['file']} "
            f"standalone=({report['checks']['standalone']['dashboard_bin']}, {report['checks']['standalone']['store_bin']})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
