"""Cross-platform OS helpers for GEM (Linux, Windows, and Apple macOS).

Centralizes file locking, RAM/RSS inspection, multiprocessing start methods,
and OS-standard user data/config paths so the core ledger, SQLite WAL store,
benchmarks, Zoe bridge, and Qt6 desktop run natively across Linux, Windows,
and macOS with zero third-party dependencies.
"""
from __future__ import annotations

import contextlib
import ctypes
import multiprocessing
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Iterator

IS_WINDOWS = sys.platform.startswith("win")
IS_MACOS = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")


def get_os_data_dir(app_name: str = "caustic") -> Path:
    """Return standard per-user application data directory outside git."""
    if IS_WINDOWS:
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        root = Path(base) if base else Path.home() / "AppData" / "Local"
        return root / "GEM"
    if IS_MACOS:
        return Path.home() / "Library" / "Application Support" / "GEM"
    xdg = os.environ.get("XDG_DATA_HOME")
    base_p = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "share"
    return base_p / app_name


def get_os_config_dir(app_name: str = "caustic") -> Path:
    """Return standard per-user configuration directory outside git."""
    if IS_WINDOWS:
        base = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
        root = Path(base) if base else Path.home() / "AppData" / "Roaming"
        return root / "GEM"
    if IS_MACOS:
        return Path.home() / "Library" / "Application Support" / "GEM" / "config"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base_p = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base_p / app_name


def chmod_owner_only(path: Path) -> None:
    """Restrict file permissions to owner-only (0600) on POSIX systems."""
    if IS_WINDOWS:
        return
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


@contextlib.contextmanager
def exclusive_file_lock(lock_path: Path, *, timeout: float = 15.0) -> Iterator[None]:
    """Cross-platform exclusive advisory lock backed by fcntl (POSIX) or msvcrt (Windows)."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as fh:
        if IS_WINDOWS:
            import msvcrt

            fh.seek(0)
            if fh.tell() == 0:
                try:
                    fh.write(b"\0")
                    fh.flush()
                except OSError:
                    pass
            deadline = time.monotonic() + timeout
            locked = False
            while True:
                try:
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                    locked = True
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"Timed out waiting for lock {lock_path}")
                    time.sleep(0.01)
            try:
                yield
            finally:
                if locked:
                    try:
                        fh.seek(0)
                        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                    except OSError:
                        pass
        else:
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def get_available_ram_gb(meminfo_path: str = "/proc/meminfo") -> float:
    """Return available system RAM in GB across Linux, macOS, and Windows."""
    if meminfo_path != "/proc/meminfo" and Path(meminfo_path).is_file():
        try:
            vals: dict[str, int] = {}
            for line in Path(meminfo_path).read_text(encoding="utf-8").splitlines():
                k, _, rest = line.partition(":")
                if rest.strip():
                    vals[k.strip()] = int(rest.strip().split()[0])
            kb = vals.get("MemAvailable") or vals.get("MemTotal") or 0
            if kb > 0:
                return round(kb / 1048576.0, 2)
        except Exception:
            pass
    if IS_WINDOWS:
        try:
            class _MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                avail = stat.ullAvailPhys or stat.ullTotalPhys
                return round(avail / (1024.0 ** 3), 2)
        except Exception:
            return 8.0
    if IS_MACOS:
        try:
            out = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True, timeout=2.0).strip()
            total_b = int(out)
            return round((total_b * 0.65) / (1024.0 ** 3), 2)
        except Exception:
            return 8.0
    try:
        vals: dict[str, int] = {}
        for line in Path(meminfo_path).read_text(encoding="utf-8").splitlines():
            k, _, rest = line.partition(":")
            if rest.strip():
                vals[k.strip()] = int(rest.strip().split()[0])
        kb = vals.get("MemAvailable") or vals.get("MemTotal") or 0
        return round(kb / 1048576.0, 2)
    except Exception:
        return 8.0


def get_process_rss_mb() -> float:
    """Return peak/current process RSS in MB across Linux, macOS, and Windows."""
    if IS_WINDOWS:
        try:
            class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", ctypes.c_ulong),
                    ("PageFaultCount", ctypes.c_ulong),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            pmc = _PROCESS_MEMORY_COUNTERS()
            pmc.cb = ctypes.sizeof(_PROCESS_MEMORY_COUNTERS)
            hproc = ctypes.windll.kernel32.GetCurrentProcess()
            if ctypes.windll.psapi.GetProcessMemoryInfo(hproc, ctypes.byref(pmc), pmc.cb):
                return round(pmc.WorkingSetSize / (1024.0 * 1024.0), 2)
        except Exception:
            return 0.0
    try:
        import resource

        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # macOS reports ru_maxrss in bytes; Linux reports kilobytes.
        divisor = (1024.0 * 1024.0) if IS_MACOS else 1024.0
        return round(rss / divisor, 2)
    except Exception:
        return 0.0


def get_mp_context() -> multiprocessing.context.BaseContext:
    """Use fork on Linux for speed and spawn on Windows/macOS for safety."""
    if IS_LINUX:
        return multiprocessing.get_context("fork")
    return multiprocessing.get_context("spawn")


def default_shell_argv() -> list[str]:
    """Return the native interactive shell command for the current OS."""
    if IS_WINDOWS:
        for candidate in ("pwsh.exe", "powershell.exe", "cmd.exe"):
            import shutil

            found = shutil.which(candidate)
            if found:
                return [found]
        return ["cmd.exe"]
    sh = os.environ.get("SHELL")
    if sh and Path(sh).is_file():
        return [sh]
    return ["/bin/zsh"] if IS_MACOS and Path("/bin/zsh").is_file() else ["/bin/bash"]
