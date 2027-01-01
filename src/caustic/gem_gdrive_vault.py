"""Shared Hardened User-Authenticated Google Drive Vault Bridge & Reusable GTK3 Explorer Pane.

Powers live local `rclone` Google Drive archive discovery, `0600` local 0-token
indexing, breadcrumb folder browsing, capped 64 KiB read-only text preview, and
SHA-384 zero-execution staging across GEM's vendor & research hubs (Cisco,
Fortinet, Optical/Camera Firmware, DARPA/Research) with ZERO private Drive paths,
file IDs, or credentials stored in source code.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import html as _html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
from typing import Any, Callable, Mapping, Sequence

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_ibm import (
    DEFAULT_GDRIVE_REMOTE,
    _SAFE_REMOTE_RE,
    _TEXT_PREVIEW_EXTS,
    _sanitize_gdrive_path,
    _write_private_json,
    format_human_bytes,
)

GDRIVE_VAULT_CONTRACT: str = "gem-gdrive-vault/v1.0"

_DISCOVERY_TOP_RE = re.compile(
    r"(security|re\b|disclos|ablation|research|nuclide|books|archive|document|project|cisco|forti|axis|video|firm|camera|vision|darpa)",
    re.I,
)


class GDriveVaultBridge:
    """Parameterized, read-only local `rclone` Google Drive vault bridge for any GEM hub."""

    def __init__(
        self,
        *,
        slug: str,
        contract: str,
        path_regex: re.Pattern[str],
        classifier: Callable[[str], str],
        categories: Sequence[tuple[str, str]],
        remote: str | None = None,
        data_dir: Path | None = None,
        rclone_bin: str | None = None,
        expand_root_suffixes: Sequence[str] = (),
    ) -> None:
        raw_remote = (
            remote
            or os.environ.get(f"GEM_{slug.upper()}_GDRIVE_REMOTE")
            or os.environ.get("GEM_GDRIVE_REMOTE")
            or DEFAULT_GDRIVE_REMOTE
        ).strip().rstrip(":")
        if not _SAFE_REMOTE_RE.match(raw_remote):
            raise ValueError(f"Invalid rclone remote name: {raw_remote!r}")
        self.slug = slug.lower().strip()
        self.contract = contract
        self.path_regex = path_regex
        self.classifier = classifier
        self.categories = tuple(categories)
        self.remote = raw_remote
        self.data_dir = Path(data_dir) if data_dir is not None else (Path.home() / ".local" / "share" / f"gem-{self.slug}-hub")
        self.roots_file = self.data_dir / "gdrive_roots.json"
        self.index_file = self.data_dir / f"gdrive_{self.slug}_index.json"
        self.staging_dir = self.data_dir / "staging"
        self._rclone_bin = rclone_bin
        self._expand_root_suffixes = tuple(s.lower() for s in expand_root_suffixes)

    def rclone_path(self) -> str | None:
        return self._rclone_bin or shutil.which("rclone")

    def _run_rclone(self, args: Sequence[str], *, timeout: float = 30.0) -> tuple[bool, str, str]:
        rc = self.rclone_path()
        if not rc:
            return False, "", "rclone binary not found on PATH"
        try:
            proc = subprocess.run([rc, *args], capture_output=True, text=True, timeout=timeout)
            return proc.returncode == 0, proc.stdout, proc.stderr
        except subprocess.TimeoutExpired:
            return False, "", f"rclone timed out after {timeout:.0f}s"
        except OSError as exc:
            return False, "", str(exc)

    def check_status(self, *, timeout: float = 12.0) -> dict[str, Any]:
        rc = self.rclone_path()
        if not rc:
            return {
                "ok": False,
                "authenticated": False,
                "rclone_available": False,
                "remote": f"{self.remote}:",
                "error": "rclone is not installed; install rclone and configure `gdrive:` to browse Google Drive.",
                "constitutional": constitutional_metadata(),
            }
        ok, out, err = self._run_rclone(["about", f"{self.remote}:", "--json"], timeout=timeout)
        if not ok:
            return {
                "ok": False,
                "authenticated": False,
                "rclone_available": True,
                "remote": f"{self.remote}:",
                "error": err.strip()[:240] or "rclone remote unavailable",
                "constitutional": constitutional_metadata(),
            }
        try:
            quota = json.loads(out or "{}")
        except ValueError:
            quota = {}
        used = int(quota.get("used") or 0)
        free = int(quota.get("free") or 0)
        total = int(quota.get("total") or 0)
        return {
            "ok": True,
            "authenticated": True,
            "rclone_available": True,
            "remote": f"{self.remote}:",
            "used_bytes": used,
            "free_bytes": free,
            "total_bytes": total,
            "used_human": format_human_bytes(used),
            "free_human": format_human_bytes(free),
            "total_human": format_human_bytes(total),
            "constitutional": constitutional_metadata(),
        }

    def load_roots(self) -> list[dict[str, Any]]:
        if not self.roots_file.is_file():
            return []
        try:
            data = json.loads(self.roots_file.read_text(encoding="utf-8"))
            roots = data.get("roots") if isinstance(data, dict) else data
            if isinstance(roots, list):
                return [dict(r) for r in roots if isinstance(r, Mapping) and r.get("path")]
        except (OSError, ValueError):
            pass
        return []

    def save_roots(self, roots: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
        dedup: dict[str, dict[str, Any]] = {}
        for r in roots:
            p = _sanitize_gdrive_path(str(r.get("path") or ""))
            if not p:
                continue
            label = str(r.get("label") or p.rsplit("/", 1)[-1]).strip()
            dedup[p] = {
                "path": p,
                "label": label,
                "category": str(r.get("category") or self.classifier(p)),
                "added_utc": str(r.get("added_utc") or datetime.now(timezone.utc).isoformat()),
            }
        ordered = sorted(dedup.values(), key=lambda x: x["path"].lower())
        _write_private_json(
            self.roots_file,
            {
                "contract": self.contract,
                "remote": f"{self.remote}:",
                "updated_utc": datetime.now(timezone.utc).isoformat(),
                "roots": ordered,
            },
        )
        return ordered

    def add_root(self, remote_path: str, *, label: str = "") -> dict[str, Any]:
        clean = _sanitize_gdrive_path(remote_path)
        if not clean:
            return {"ok": False, "error": "Google Drive folder path must be non-empty"}
        roots = self.load_roots()
        roots.append({
            "path": clean,
            "label": label.strip() or clean.rsplit("/", 1)[-1],
            "category": self.classifier(clean),
            "added_utc": datetime.now(timezone.utc).isoformat(),
        })
        saved = self.save_roots(roots)
        return {"ok": True, "roots": saved, "count": len(saved)}

    def list_dir(
        self,
        remote_path: str = "",
        *,
        max_depth: int = 1,
        dirs_only: bool = False,
        timeout: float = 30.0,
    ) -> dict[str, Any]:
        try:
            clean = _sanitize_gdrive_path(remote_path)
        except ValueError as exc:
            return {"ok": False, "error": str(exc), "items": []}
        target = f"{self.remote}:{clean}" if clean else f"{self.remote}:"
        args = ["lsjson", target, "--max-depth", str(max(1, min(4, int(max_depth))))]
        if dirs_only:
            args.append("--dirs-only")
        ok, out, err = self._run_rclone(args, timeout=timeout)
        if not ok:
            return {
                "ok": False,
                "remote": f"{self.remote}:",
                "path": clean,
                "error": err.strip()[:260] or "rclone lsjson failed",
                "items": [],
                "constitutional": constitutional_metadata(),
            }
        try:
            raw_items = json.loads(out or "[]")
        except ValueError:
            raw_items = []
        items: list[dict[str, Any]] = []
        total_bytes = 0
        for row in raw_items:
            if not isinstance(row, Mapping):
                continue
            rel = str(row.get("Path") or row.get("Name") or "").strip("/")
            full_path = f"{clean}/{rel}" if clean and rel else (rel or clean)
            is_dir = bool(row.get("IsDir"))
            size_b = max(0, int(row.get("Size") or 0)) if not is_dir else 0
            total_bytes += size_b
            items.append({
                "path": full_path,
                "rel_path": rel,
                "name": str(row.get("Name") or rel.rsplit("/", 1)[-1]),
                "is_dir": is_dir,
                "size_bytes": size_b,
                "size_human": "DIR" if is_dir else format_human_bytes(size_b),
                "mime_type": str(row.get("MimeType") or ("inode/directory" if is_dir else "")),
                "mod_time": str(row.get("ModTime") or ""),
                "id": str(row.get("ID") or ""),
                "category": self.classifier(full_path),
            })
        items.sort(key=lambda x: (not x["is_dir"], x["name"].lower()))
        return {
            "ok": True,
            "remote": f"{self.remote}:",
            "path": clean,
            "dir_count": sum(1 for x in items if x["is_dir"]),
            "file_count": sum(1 for x in items if not x["is_dir"]),
            "total_bytes": total_bytes,
            "total_human": format_human_bytes(total_bytes),
            "items": items,
            "constitutional": constitutional_metadata(),
        }

    def discover_roots(self, *, timeout_per_step: float = 25.0) -> dict[str, Any]:
        top = self.list_dir("", max_depth=1, dirs_only=True, timeout=timeout_per_step)
        if not top.get("ok"):
            return top
        discovered: dict[str, dict[str, Any]] = {}
        candidate_parents: list[str] = []
        for item in top["items"]:
            p = item["path"]
            if self.path_regex.search(p):
                discovered[p] = {"path": p, "label": item["name"], "category": self.classifier(p)}
            elif _DISCOVERY_TOP_RE.search(item["name"]):
                candidate_parents.append(p)

        for parent in candidate_parents[:14]:
            sub = self.list_dir(parent, max_depth=3, dirs_only=True, timeout=timeout_per_step)
            if not sub.get("ok"):
                continue
            for item in sub["items"]:
                p = item["path"]
                if self.path_regex.search(p):
                    if any(p.startswith(existing + "/") for existing in discovered):
                        continue
                    for ex in [k for k in discovered if k.startswith(p + "/")]:
                        del discovered[ex]
                    discovered[p] = {"path": p, "label": item["name"], "category": self.classifier(p)}

        expanded: list[dict[str, Any]] = list(discovered.values())
        for root_path in list(discovered.keys()):
            low = root_path.lower()
            if any(low.endswith("/" + suf) or low == suf for suf in self._expand_root_suffixes):
                kids = self.list_dir(root_path, max_depth=1, dirs_only=True, timeout=timeout_per_step)
                if kids.get("ok"):
                    prefix = root_path.rsplit("/", 1)[-1]
                    for k in kids["items"]:
                        expanded.append({
                            "path": k["path"],
                            "label": f"{prefix} / {k['name']}",
                            "category": self.classifier(k["path"]),
                        })

        saved = self.save_roots(self.load_roots() + expanded)
        return {
            "ok": True,
            "remote": f"{self.remote}:",
            "discovered_count": len(expanded),
            "roots": saved,
            "constitutional": constitutional_metadata(),
        }

    def sync_index(
        self,
        *,
        max_depth: int = 2,
        max_items_per_root: int = 1000,
        timeout_per_root: float = 30.0,
        auto_discover_if_empty: bool = True,
    ) -> dict[str, Any]:
        roots = self.load_roots()
        if not roots and auto_discover_if_empty:
            dres = self.discover_roots()
            if not dres.get("ok"):
                return dres
            roots = dres.get("roots") or []
        if not roots:
            return {
                "ok": False,
                "error": f"No Google Drive {self.slug} roots configured or discovered yet.",
                "roots": [],
                "total_items": 0,
                "constitutional": constitutional_metadata(),
            }

        all_paths = {r["path"] for r in roots}
        leaf_roots = [
            r for r in roots
            if not any(other.startswith(r["path"] + "/") for other in all_paths if other != r["path"])
        ]

        all_items: list[dict[str, Any]] = []
        root_summaries: list[dict[str, Any]] = []
        seen: set[str] = set()
        total_files = 0
        total_dirs = 0
        total_bytes = 0

        for r in leaf_roots:
            rp = r["path"]
            depth = max(1, min(3, int(max_depth)))
            res = self.list_dir(rp, max_depth=depth, timeout=timeout_per_root)
            if not res.get("ok") and depth > 1:
                res = self.list_dir(rp, max_depth=1, timeout=timeout_per_root)
            items = (res.get("items") or [])[:max_items_per_root]
            rc_files = rc_dirs = rc_bytes = 0
            for it in items:
                fp = it["path"]
                if fp in seen:
                    continue
                seen.add(fp)
                rec = {**it, "root": rp, "root_label": r.get("label") or rp.rsplit("/", 1)[-1]}
                all_items.append(rec)
                if rec["is_dir"]:
                    rc_dirs += 1
                    total_dirs += 1
                else:
                    rc_files += 1
                    total_files += 1
                    rc_bytes += int(rec["size_bytes"])
                    total_bytes += int(rec["size_bytes"])
            root_summaries.append({
                "path": rp,
                "label": r.get("label") or rp.rsplit("/", 1)[-1],
                "category": r.get("category") or self.classifier(rp),
                "ok": bool(res.get("ok")),
                "error": str(res.get("error") or ""),
                "dirs": rc_dirs,
                "files": rc_files,
                "bytes": rc_bytes,
                "size_human": format_human_bytes(rc_bytes),
            })

        cat_counts: dict[str, int] = {}
        for it in all_items:
            c = it.get("category") or "general"
            cat_counts[c] = cat_counts.get(c, 0) + 1

        payload: dict[str, Any] = {
            "contract": self.contract,
            "remote": f"{self.remote}:",
            "synced_utc": datetime.now(timezone.utc).isoformat(),
            "roots": roots,
            "root_summaries": root_summaries,
            "total_items": len(all_items),
            "total_dirs": total_dirs,
            "total_files": total_files,
            "total_bytes": total_bytes,
            "total_human": format_human_bytes(total_bytes),
            "category_counts": cat_counts,
            "items": all_items,
            "constitutional": constitutional_metadata(),
        }
        payload["receipt_sha384"] = canonical_sha384({
            "slug": self.slug,
            "remote": f"{self.remote}:",
            "total_items": len(all_items),
            "total_bytes": total_bytes,
            "roots": [r["path"] for r in root_summaries],
        })
        _write_private_json(self.index_file, payload)
        return {
            "ok": True,
            "remote": f"{self.remote}:",
            "synced_utc": payload["synced_utc"],
            "roots_indexed": len(root_summaries),
            "total_items": len(all_items),
            "total_dirs": total_dirs,
            "total_files": total_files,
            "total_bytes": total_bytes,
            "total_human": payload["total_human"],
            "category_counts": cat_counts,
            "root_summaries": root_summaries,
            "receipt_sha384": payload["receipt_sha384"],
            "index_path": str(self.index_file),
            "constitutional": constitutional_metadata(),
        }

    def load_index(self) -> dict[str, Any]:
        if self.index_file.is_file():
            try:
                data = json.loads(self.index_file.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    data["synced"] = True
                    return data
            except (OSError, ValueError):
                pass
        return {
            "synced": False,
            "remote": f"{self.remote}:",
            "synced_utc": "",
            "roots": self.load_roots(),
            "root_summaries": [],
            "total_items": 0,
            "total_dirs": 0,
            "total_files": 0,
            "total_bytes": 0,
            "total_human": "0 B",
            "category_counts": {},
            "items": [],
            "receipt_sha384": "",
        }

    def search_index(
        self,
        query: str = "",
        *,
        category: str = "all",
        root_prefix: str = "",
        limit: int = 80,
    ) -> dict[str, Any]:
        idx = self.load_index()
        clean_q = str(query or "").strip()
        terms = [t.lower() for t in clean_q.split() if t.strip()]
        cat = str(category or "all").strip().lower()
        rpref = str(root_prefix or "").strip().strip("/")
        lim = max(1, min(300, int(limit or 80)))

        matches: list[dict[str, Any]] = []
        for it in idx.get("items") or []:
            if cat != "all" and str(it.get("category") or "") != cat:
                continue
            p = str(it.get("path") or "")
            if not terms and ("/.git/" in f"/{p}/" or it.get("name") == ".git"):
                continue
            if rpref and not (p == rpref or p.startswith(rpref + "/")):
                continue
            if terms:
                blob = f"{p} {it.get('name', '')} {it.get('mime_type', '')} {it.get('root_label', '')} {it.get('category', '')}".lower()
                if not all(t in blob for t in terms):
                    continue
            matches.append(it)
        return {
            "ok": True,
            "synced": bool(idx.get("synced")),
            "remote": f"{self.remote}:",
            "query": clean_q,
            "category": cat,
            "total_indexed": int(idx.get("total_items") or 0),
            "total_matches": len(matches),
            "results": matches[:lim],
            "tokens_used": 0,
            "constitutional": constitutional_metadata(),
        }

    def preview_text_file(self, remote_path: str, *, max_bytes: int = 65536, timeout: float = 25.0) -> dict[str, Any]:
        try:
            clean = _sanitize_gdrive_path(remote_path)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        if not clean:
            return {"ok": False, "error": "remote_path is required"}
        cap = max(256, min(131072, int(max_bytes or 65536)))
        ext = Path(clean).suffix.lower()
        name_low = Path(clean).name.lower()
        if ext and ext not in _TEXT_PREVIEW_EXTS and "readme" not in name_low and "license" not in name_low:
            return {
                "ok": False,
                "path": clean,
                "binary_skipped": True,
                "error": f"Preview skipped for non-text extension '{ext}'. Use Stage Locally for 0-exec static inspection.",
            }
        rc = self.rclone_path()
        if not rc:
            return {"ok": False, "error": "rclone not installed"}
        try:
            proc = subprocess.run([rc, "cat", "--count", str(cap), f"{self.remote}:{clean}"], capture_output=True, timeout=timeout)
        except (subprocess.TimeoutExpired, OSError) as exc:
            return {"ok": False, "path": clean, "error": str(exc)}
        if proc.returncode != 0:
            return {"ok": False, "path": clean, "error": proc.stderr.decode("utf-8", errors="replace").strip()[:240]}
        raw = proc.stdout[:cap]
        if b"\x00" in raw[:1024]:
            return {"ok": False, "path": clean, "binary_skipped": True, "error": "Binary NUL bytes detected; stage locally for static analysis."}
        return {
            "ok": True,
            "path": clean,
            "bytes_read": len(raw),
            "truncated": len(proc.stdout) >= cap,
            "sha384": hashlib.sha384(raw).hexdigest(),
            "text": raw.decode("utf-8", errors="replace").replace("\u2014", " - "),
            "constitutional": constitutional_metadata(),
        }

    def stage_file(self, remote_path: str, *, dest_dir: Path | str | None = None, timeout: float = 120.0) -> dict[str, Any]:
        try:
            clean = _sanitize_gdrive_path(remote_path)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        if not clean:
            return {"ok": False, "error": "remote_path is required"}
        base = Path(dest_dir) if dest_dir is not None else self.staging_dir
        base.mkdir(parents=True, exist_ok=True)
        dest = (base / clean).resolve()
        if not str(dest).startswith(str(base.resolve()) + os.sep):
            return {"ok": False, "error": "Staging destination escapes staging root"}
        dest.parent.mkdir(parents=True, exist_ok=True)
        ok, _out, err = self._run_rclone(["copyto", f"{self.remote}:{clean}", str(dest)], timeout=timeout)
        if not ok:
            return {"ok": False, "path": clean, "error": err.strip()[:260] or "rclone copyto failed"}
        h = hashlib.sha384()
        size = 0
        with dest.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
                size += len(chunk)
        return {
            "ok": True,
            "remote_path": clean,
            "local_path": str(dest),
            "size_bytes": size,
            "size_human": format_human_bytes(size),
            "sha384": h.hexdigest(),
            "binaries_executed": 0,
            "constitutional": constitutional_metadata(),
        }


def build_gdrive_vault_gtk_pane(
    *,
    bridge: GDriveVaultBridge,
    title: str,
    search_placeholder: str,
    on_status: Callable[[str], None] | None = None,
    on_synced: Callable[[], None] | None = None,
    on_speak: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Build a theme-neutral GTK3 Google Drive Vault Explorer widget bound to `bridge`."""
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gtk, Pango

    state: dict[str, Any] = {"cat": "all", "path": "", "selected": None, "destroyed": False}

    def _stat(msg: str) -> None:
        if on_status is not None:
            try:
                on_status(str(msg).replace("\u2014", " - "))
            except Exception:
                pass

    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    outer.set_border_width(12)
    outer.connect("destroy", lambda *_a: state.__setitem__("destroyed", True))

    top_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    top_card.get_style_context().add_class("gem-ibm-card")

    hrow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    hlbl = Gtk.Label()
    hlbl.set_xalign(0.0)
    hlbl.set_markup(f"<b>{_html.escape(title)}</b>")
    hrow.pack_start(hlbl, True, True, 0)

    btn_disc = Gtk.Button(label="Auto-Discover")
    btn_disc.get_style_context().add_class("gem-ibm-pill")
    hrow.pack_end(btn_disc, False, False, 0)

    btn_sync = Gtk.Button(label="Sync / Re-Index")
    btn_sync.get_style_context().add_class("gem-ibm-pill")
    btn_sync.get_style_context().add_class("gem-ibm-pill-active")
    hrow.pack_end(btn_sync, False, False, 0)
    top_card.pack_start(hrow, False, False, 0)

    status_lbl = Gtk.Label(label="")
    status_lbl.set_xalign(0.0)
    status_lbl.set_ellipsize(Pango.EllipsizeMode.END)
    status_lbl.get_style_context().add_class("gem-ibm-mono")
    top_card.pack_start(status_lbl, False, False, 0)

    roots_flow = Gtk.FlowBox()
    roots_flow.set_selection_mode(Gtk.SelectionMode.NONE)
    roots_flow.set_column_spacing(6)
    roots_flow.set_row_spacing(6)
    top_card.pack_start(roots_flow, False, False, 2)

    brow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    btn_up = Gtk.Button(label="Up")
    btn_up.get_style_context().add_class("gem-ibm-pill")
    brow.pack_start(btn_up, False, False, 0)

    path_entry = Gtk.Entry()
    path_entry.set_placeholder_text("Google Drive path (leave empty for indexed search, or enter path & Browse Live)")
    path_entry.set_hexpand(True)
    brow.pack_start(path_entry, True, True, 0)

    btn_go = Gtk.Button(label="Browse Live")
    btn_go.get_style_context().add_class("gem-ibm-pill")
    brow.pack_start(btn_go, False, False, 0)

    btn_pin = Gtk.Button(label="Pin Folder")
    btn_pin.get_style_context().add_class("gem-ibm-pill")
    brow.pack_end(btn_pin, False, False, 0)
    top_card.pack_start(brow, False, False, 0)

    srow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    search_entry = Gtk.SearchEntry()
    search_entry.set_placeholder_text(search_placeholder)
    search_entry.set_hexpand(True)
    srow.pack_start(search_entry, True, True, 0)

    cat_combo = Gtk.ComboBoxText()
    for cid, clbl in bridge.categories:
        cat_combo.append(cid, clbl)
    cat_combo.set_active_id("all")
    srow.pack_end(cat_combo, False, False, 0)
    top_card.pack_start(srow, False, False, 0)
    outer.pack_start(top_card, False, False, 0)

    paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
    paned.set_wide_handle(True)

    left_scr = Gtk.ScrolledWindow()
    left_scr.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    left_scr.add(list_box)
    paned.pack1(left_scr, True, False)

    right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    right.set_border_width(6)
    rhdr = Gtk.Label()
    rhdr.set_xalign(0.0)
    rhdr.set_markup("<b>Drive Item Inspector (Read-Only Preview &amp; SHA-384 Staging)</b>")
    right.pack_start(rhdr, False, False, 0)

    rbtns = Gtk.FlowBox()
    rbtns.set_selection_mode(Gtk.SelectionMode.NONE)
    rbtns.set_column_spacing(6)
    rbtns.set_row_spacing(6)
    rbtns.set_max_children_per_line(3)

    btn_prev = Gtk.Button(label="Preview (64K)")
    btn_prev.get_style_context().add_class("gem-ibm-pill")
    rbtns.add(btn_prev)

    btn_stage = Gtk.Button(label="Stage (SHA-384)")
    btn_stage.get_style_context().add_class("gem-ibm-pill")
    rbtns.add(btn_stage)

    btn_speak = Gtk.Button(label="Read (Lume)")
    btn_speak.get_style_context().add_class("gem-ibm-pill")
    rbtns.add(btn_speak)
    right.pack_start(rbtns, False, False, 0)

    iscr = Gtk.ScrolledWindow()
    iscr.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    insp_view = Gtk.TextView()
    insp_view.set_editable(False)
    insp_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
    insp_view.get_style_context().add_class("gem-ibm-mono")
    insp_buf = insp_view.get_buffer()
    insp_buf.set_text(
        "Select any Google Drive folder or file on the left.\n"
        "- Click Open on a folder to live-browse via rclone lsjson.\n"
        "- Click Preview Text (64 KiB) on text/markdown/config/MIB/SBOM files.\n"
        "- Click Stage Locally (SHA-384) to download read-only (0 binaries executed)."
    )
    iscr.add(insp_view)
    right.pack_start(iscr, True, True, 0)

    paned.pack2(right, True, False)
    paned.set_position(610)
    outer.pack_start(paned, True, True, 0)

    def _select(item: dict[str, Any]) -> None:
        state["selected"] = item
        insp_buf.set_text("\n".join([
            f"Name:       {item.get('name', '')}",
            f"Remote:     {bridge.remote}:{item.get('path', '')}",
            f"Type:       {'Directory' if item.get('is_dir') else 'File'} ({item.get('mime_type', '')})",
            f"Size:       {item.get('size_human', '')} ({item.get('size_bytes', 0)} bytes)",
            f"Category:   {item.get('category', 'general')}",
            f"Modified:   {item.get('mod_time', '')}",
        ]))

    def _render_items(items: list[dict[str, Any]], header_note: str) -> None:
        for ch in list(list_box.get_children()):
            list_box.remove(ch)
        note = Gtk.Label(label=header_note)
        note.set_xalign(0.0)
        note.set_ellipsize(Pango.EllipsizeMode.END)
        note.get_style_context().add_class("gem-ibm-mono")
        list_box.pack_start(note, False, False, 2)
        for it in items[:120]:
            card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            card.get_style_context().add_class("gem-ibm-card")
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            tl = Gtk.Label()
            tl.set_xalign(0.0)
            tl.set_ellipsize(Pango.EllipsizeMode.END)
            prefix = "[DIR]" if it.get("is_dir") else "[FILE]"
            tl.set_markup(f"<b>{prefix} {_html.escape(str(it.get('name', '')))}</b>")
            col.pack_start(tl, False, False, 0)
            sl = Gtk.Label()
            sl.set_xalign(0.0)
            sl.set_ellipsize(Pango.EllipsizeMode.END)
            sl.set_markup(
                f"<span size='small' alpha='72%'>{_html.escape(str(it.get('path', '')))} | "
                f"{_html.escape(str(it.get('size_human', '')))} | {_html.escape(str(it.get('category', '')))}</span>"
            )
            col.pack_start(sl, False, False, 0)
            card.pack_start(col, True, True, 0)
            if it.get("is_dir"):
                bo = Gtk.Button(label="Open")
                bo.get_style_context().add_class("gem-ibm-pill")
                bo.connect("clicked", lambda _b, p=it["path"], x=it: (_select(x), _browse_async(p)))
                card.pack_end(bo, False, False, 0)
            else:
                bi = Gtk.Button(label="Inspect")
                bi.get_style_context().add_class("gem-ibm-pill")
                bi.connect("clicked", lambda _b, x=it: _select(x))
                card.pack_end(bi, False, False, 0)
            list_box.pack_start(card, False, False, 0)
        list_box.show_all()

    def _browse_async(rpath: str) -> None:
        clean = str(rpath or "").strip().strip("/")
        state["path"] = clean
        path_entry.set_text(clean)
        _stat(f"Browsing live Google Drive: {bridge.remote}:{clean or '/'}...")

        def _w() -> None:
            res = bridge.list_dir(clean, max_depth=1)

            def _a() -> bool:
                if state["destroyed"]:
                    return False
                if not res.get("ok"):
                    _stat(f"Browse failed: {res.get('error', '')}")
                    return False
                _render_items(
                    res.get("items") or [],
                    f"LIVE: {res['remote']}{res['path'] or '/'} ({res['dir_count']} dirs, {res['file_count']} files, {res['total_human']})",
                )
                return False

            GLib.idle_add(_a)

        threading.Thread(target=_w, daemon=True).start()

    def _render_index() -> None:
        res = bridge.search_index(search_entry.get_text().strip(), category=state["cat"], limit=120)
        items = res.get("results") or []
        if not res.get("synced") and not items:
            _render_items([], "Not indexed yet. Click Auto-Discover then Sync / Re-Index.")
            return
        _render_items(items, f"INDEXED: showing {len(items)} / {res['total_matches']} matches (of {res['total_indexed']} cached, 0 cloud tokens)")

    def refresh_ui() -> None:
        idx = bridge.load_index()
        if idx.get("synced"):
            status_lbl.set_text(
                f"Remote: {idx['remote']} | Indexed: {idx['total_items']} items ({idx['total_dirs']} dirs, "
                f"{idx['total_files']} files, {idx['total_human']}) | Synced: {str(idx.get('synced_utc', ''))[:19]} | "
                f"SHA-384 {str(idx.get('receipt_sha384', ''))[:14]}..."
            )
        else:
            status_lbl.set_text(f"Remote: {bridge.remote}: | Not indexed yet. Click Auto-Discover then Sync / Re-Index.")
        for ch in list(roots_flow.get_children()):
            roots_flow.remove(ch)
        all_b = Gtk.Button(label="All Indexed")
        all_b.get_style_context().add_class("gem-ibm-pill")
        all_b.connect("clicked", lambda _b: (state.__setitem__("path", ""), path_entry.set_text(""), _render_index()))
        roots_flow.add(all_b)
        for r in bridge.load_roots()[:18]:
            rb = Gtk.Button(label=str(r.get("label") or r["path"].rsplit("/", 1)[-1])[:26])
            rb.get_style_context().add_class("gem-ibm-pill")
            rb.set_tooltip_text(r["path"])
            rb.connect("clicked", lambda _b, p=r["path"]: _browse_async(p))
            roots_flow.add(rb)
        roots_flow.show_all()
        if not state["path"]:
            _render_index()

    def _on_discover(_b: Any) -> None:
        btn_disc.set_sensitive(False)
        _stat(f"Auto-discovering {bridge.slug} folders in Google Drive...")

        def _w() -> None:
            res = bridge.discover_roots()

            def _a() -> bool:
                if state["destroyed"]:
                    return False
                btn_disc.set_sensitive(True)
                refresh_ui()
                _stat(f"Discovered {res.get('discovered_count', 0)} folders" if res.get("ok") else str(res.get("error", "")))
                return False

            GLib.idle_add(_a)

        threading.Thread(target=_w, daemon=True).start()

    def _on_sync(_b: Any) -> None:
        btn_sync.set_sensitive(False)
        _stat(f"Syncing {bridge.slug} Google Drive collections into local 0600 index...")

        def _w() -> None:
            res = bridge.sync_index(max_depth=2)

            def _a() -> bool:
                if state["destroyed"]:
                    return False
                btn_sync.set_sensitive(True)
                refresh_ui()
                if on_synced is not None:
                    on_synced()
                _stat(
                    f"Synced {res.get('total_items', 0)} items ({res.get('total_human', '0 B')})"
                    if res.get("ok")
                    else str(res.get("error", ""))
                )
                return False

            GLib.idle_add(_a)

        threading.Thread(target=_w, daemon=True).start()

    def _on_preview(_b: Any) -> None:
        it = state.get("selected")
        if not it or it.get("is_dir"):
            _stat("Select a file to preview.")
            return
        insp_buf.set_text(f"Loading safe read-only preview for {it['path']}...")

        def _w() -> None:
            res = bridge.preview_text_file(it["path"])

            def _a() -> bool:
                if not state["destroyed"]:
                    if res.get("ok"):
                        insp_buf.set_text(f"=== {it['path']} ({res['bytes_read']} B, SHA-384 {res['sha384'][:16]}...) ===\n\n{res['text']}")
                    else:
                        insp_buf.set_text(str(res.get("error") or "Preview unavailable."))
                return False

            GLib.idle_add(_a)

        threading.Thread(target=_w, daemon=True).start()

    def _on_stage(_b: Any) -> None:
        it = state.get("selected")
        if not it or it.get("is_dir"):
            _stat("Select a file to stage locally.")
            return
        insp_buf.set_text(f"Staging {it['path']} read-only (0-exec)...")

        def _w() -> None:
            res = bridge.stage_file(it["path"])

            def _a() -> bool:
                if not state["destroyed"]:
                    if res.get("ok"):
                        insp_buf.set_text(
                            f"STAGED READ-ONLY (binaries_executed=0)\nRemote: {res['remote_path']}\n"
                            f"Local:  {res['local_path']}\nSize:   {res['size_human']}\nSHA-384: {res['sha384']}"
                        )
                    else:
                        insp_buf.set_text(f"Stage failed: {res.get('error', '')}")
                return False

            GLib.idle_add(_a)

        threading.Thread(target=_w, daemon=True).start()

    btn_disc.connect("clicked", _on_discover)
    btn_sync.connect("clicked", _on_sync)
    btn_up.connect("clicked", lambda _b: _browse_async(state["path"].rsplit("/", 1)[0]) if "/" in state["path"] else (state.__setitem__("path", ""), path_entry.set_text(""), _render_index()))
    btn_go.connect("clicked", lambda _b: _browse_async(path_entry.get_text()))
    path_entry.connect("activate", lambda _e: _browse_async(path_entry.get_text()))
    btn_pin.connect("clicked", lambda _b: (bridge.add_root(path_entry.get_text().strip()), refresh_ui()) if path_entry.get_text().strip() else None)
    search_entry.connect("search-changed", lambda _e: _render_index())
    cat_combo.connect("changed", lambda _c: (state.__setitem__("cat", cat_combo.get_active_id() or "all"), _render_index()))
    btn_prev.connect("clicked", _on_preview)
    btn_stage.connect("clicked", _on_stage)
    btn_speak.connect("clicked", lambda _b: on_speak(insp_buf.get_text(*insp_buf.get_bounds(), False)) if on_speak else None)

    refresh_ui()
    return {"widget": outer, "refresh": refresh_ui, "search_entry": search_entry, "status_lbl": status_lbl}


def _load_all_vault_bridges() -> list[tuple[str, Any]]:
    """Return all 4 configured local Google Drive vault bridges (IBM, Cisco, Fortinet, Camera/FW)."""
    from .gem_cisco import CiscoHubEngine
    from .gem_darpa_internet import DarpaInternetEngine
    from .gem_fortinet import FortinetHubEngine
    from .gem_ibm import IbmHubEngine

    return [
        ("ibm", IbmHubEngine().gdrive),
        ("cisco", CiscoHubEngine().gdrive),
        ("fortinet", FortinetHubEngine().gdrive),
        ("darpa_internet", DarpaInternetEngine().camera_gdrive),
    ]


def unified_drive_vaults_status(vault_bridges: Sequence[tuple[str, Any]] | None = None) -> dict[str, Any]:
    """0-token health, counts, and SHA-384 receipt summary across all 4 local Google Drive vaults."""
    bridges = list(vault_bridges) if vault_bridges is not None else _load_all_vault_bridges()
    vault_rows: list[dict[str, Any]] = []
    tot_items = tot_files = tot_dirs = tot_bytes = tot_roots = synced = 0
    for name, br in bridges:
        idx = br.load_index()
        n_items = int(idx.get("total_items") or 0)
        n_bytes = int(idx.get("total_bytes") or 0)
        n_roots = len(idx.get("roots") or ())
        is_synced = bool(idx.get("synced"))
        if is_synced:
            synced += 1
        tot_items += n_items
        tot_files += int(idx.get("total_files") or 0)
        tot_dirs += int(idx.get("total_dirs") or 0)
        tot_bytes += n_bytes
        tot_roots += n_roots
        vault_rows.append({
            "vault": name,
            "synced": is_synced,
            "roots": n_roots,
            "total_items": n_items,
            "total_bytes": n_bytes,
            "total_human": format_human_bytes(n_bytes),
            "synced_utc": str(idx.get("synced_utc") or ""),
            "receipt_sha384": str(idx.get("receipt_sha384") or ""),
        })
    out = {
        "ok": True,
        "contract": "gem-unified-gdrive-vaults/v1.0",
        "vaults_total": len(vault_rows),
        "vaults_synced": synced,
        "total_roots": tot_roots,
        "total_items": tot_items,
        "total_files": tot_files,
        "total_dirs": tot_dirs,
        "total_bytes": tot_bytes,
        "total_human": format_human_bytes(tot_bytes),
        "vaults": vault_rows,
        "constitutional": constitutional_metadata(),
    }
    out["receipt_sha384"] = canonical_sha384({
        "vaults": [(r["vault"], r["total_items"], r["total_bytes"], r["receipt_sha384"]) for r in vault_rows]
    })
    return out


def unified_drive_vaults_search(
    query: str = "",
    *,
    vault: str = "all",
    limit: int = 50,
    vault_bridges: Sequence[tuple[str, Any]] | None = None,
) -> dict[str, Any]:
    """0-token cross-vault search spanning IBM, Cisco, Fortinet, and Camera/Optical FW Drive caches."""
    bridges = list(vault_bridges) if vault_bridges is not None else _load_all_vault_bridges()
    vf = str(vault or "all").strip().lower()
    lim = max(1, min(300, int(limit or 50)))
    matches: list[dict[str, Any]] = []
    searched_vaults: list[str] = []
    for name, br in bridges:
        if vf != "all" and name != vf:
            continue
        searched_vaults.append(name)
        res = br.search_index(query, limit=lim)
        for item in (res.get("results") or res.get("items") or ()):
            matches.append({**item, "vault": name})
    matches.sort(key=lambda r: (str(r.get("vault", "")), str(r.get("path", "")).lower()))
    return {
        "ok": True,
        "query": str(query or "").strip(),
        "vault_filter": vf,
        "searched_vaults": searched_vaults,
        "total_matches": len(matches),
        "items": matches[:lim],
        "constitutional": constitutional_metadata(),
    }


def unified_drive_vaults_sync(
    *,
    max_depth: int = 1,
    vault: str = "all",
    vault_bridges: Sequence[tuple[str, Any]] | None = None,
) -> dict[str, Any]:
    """Sync all configured Google Drive vaults in one bounded pass."""
    bridges = list(vault_bridges) if vault_bridges is not None else _load_all_vault_bridges()
    vf = str(vault or "all").strip().lower()
    results: list[dict[str, Any]] = []
    all_ok = True
    for name, br in bridges:
        if vf != "all" and name != vf:
            continue
        r = br.sync_index(max_depth=max_depth)
        if not r.get("ok"):
            all_ok = False
        results.append({
            "vault": name,
            "ok": bool(r.get("ok")),
            "total_items": int(r.get("total_items") or 0),
            "total_human": str(r.get("total_human") or "0 B"),
            "error": str(r.get("error") or ""),
        })
    return {
        "ok": all_ok,
        "max_depth": int(max_depth),
        "results": results,
        "constitutional": constitutional_metadata(),
    }


__all__ = [
    "GDRIVE_VAULT_CONTRACT",
    "GDriveVaultBridge",
    "build_gdrive_vault_gtk_pane",
    "unified_drive_vaults_search",
    "unified_drive_vaults_status",
    "unified_drive_vaults_sync",
]
