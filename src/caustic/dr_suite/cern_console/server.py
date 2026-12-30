#!/usr/bin/env python3
"""Loopback-only, read-only server for the CERN GEM Console."""

from __future__ import annotations

import argparse
from functools import partial
import hashlib
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import re
import threading
from urllib.parse import parse_qs, unquote, urlsplit
import webbrowser

from build import APP_ROOT, GALLERY, digest

STATIC_FILES = {
    "/": "index.html",
    "/index.html": "index.html",
    "/styles.css": "styles.css",
    "/app.js": "app.js",
    "/vdi.js": "vdi.js",
    "/helios.js": "helios.js",
    "/atelier.js": "atelier.js",
    "/atelier-formats.js": "atelier-formats.js",
    "/atelier-ui.js": "atelier-ui.js",
    "/data/catalog.json": "data/catalog.json",
    "/data/helios-reference.json": "data/helios-reference.json",
    "/assets/pc.png": "assets/pc.png",
    "/assets/gem2red.png": "assets/gem2red.png",
    "/assets/gem3red.png": "assets/gem3red.png",
}
ARTLINE_ROOT = Path("/media/cowboy/research/GEM/Books/Official_Digital_Research/Applications/Artline_2.0")
ARTLINE_FILES = {
    "/artline/release-notes": ARTLINE_ROOT / "5161-1001-003_Artline_Release_Note_#3_Jan91.pdf",
    "/artline/graphics-utilities": ARTLINE_ROOT / "5161-2042-002_Artline_Graphics_Utilities_Guide_Aug90.pdf",
    "/artline/installation": ARTLINE_ROOT / "5161-2052-002_Artline_Installation_Startup_Tutorial_Nov90.pdf",
    "/artline/user-reference": ARTLINE_ROOT / "5161-2062-002_Artline_User_Reference_Guide_Nov90.pdf",
    "/artline/supplement": ARTLINE_ROOT / "5161-2375-002_Artline_Supplement_#2_Jan91.pdf",
}
DRIVER_FILES = {
    "/driver/IMOUSE.A86": Path("/media/cowboy/research/GEM/analysis/deltasoft-corpus/extracted/screendr/COMMON/IMOUSE.A86"),
    "/driver/geminput.c": Path("/media/cowboy/research/GEM/analysis/deltasoft-corpus/extracted/viewaes/geminput.c"),
    "/driver/vdi.html": Path("/media/cowboy/research/GEM/Gem/vdi.html"),
}
TEXT_EXTENSIONS = {
    ".c", ".cc", ".cpp", ".h", ".hpp", ".py", ".v", ".vhd", ".vhdl",
    ".asm", ".a86", ".mac", ".txt", ".md", ".yaml", ".yml", ".json",
    ".csv", ".tcl", ".do", ".htm", ".html", ".shtml", ".xml", ".rsc",
}
ID_PATTERN = re.compile(r"^E\d{5}$")


class EvidenceStore:
    def __init__(self, app_root: Path = APP_ROOT):
        self.app_root = app_root.resolve()
        self.catalog_path = self.app_root / "data/catalog.json"
        self.runtime_path = self.app_root / "data/runtime.json"
        if not self.catalog_path.is_file() or not self.runtime_path.is_file():
            raise FileNotFoundError("Console data is missing; run python3 build.py first")
        self.catalog = json.loads(self.catalog_path.read_text(encoding="utf-8"))
        self.runtime = json.loads(self.runtime_path.read_text(encoding="utf-8"))
        self.catalog_digest = digest(self.catalog_path)
        if self.catalog_digest != self.runtime["catalog_sha256"]:
            raise ValueError("catalog.json does not match runtime.json; rebuild the console data")
        if self.catalog["build_id"] != self.runtime["build_id"]:
            raise ValueError("Catalog and runtime build identities differ")
        self.root = Path(self.runtime["cern_root"]).resolve()
        self.entries = {entry["id"]: entry for entry in self.catalog["entries"]}
        self.documents = {document["entry_id"]: document for document in self.catalog["documents"]}

    def source_path(self, entry_id: str) -> tuple[Path, dict]:
        if not ID_PATTERN.fullmatch(entry_id) or entry_id not in self.entries:
            raise KeyError(entry_id)
        entry = self.entries[entry_id]
        path = (self.root / entry["path"]).resolve()
        if not path.is_relative_to(self.root) or not path.is_file():
            raise FileNotFoundError(entry["path"])
        if entry["kind"] == "file" and path.stat().st_size != entry["bytes"]:
            raise ValueError(f"Source size changed; rebuild required: {entry['path']}")
        return path, entry

    def preview_path(self, entry_id: str) -> tuple[Path, dict]:
        if entry_id not in self.documents:
            raise KeyError(entry_id)
        document = self.documents[entry_id]
        path = (self.root / document["preview"]).resolve()
        if not path.is_relative_to(self.root) or not path.is_file():
            raise FileNotFoundError(document["preview"])
        return path, document

    def health(self) -> dict:
        return {
            "schema": "cern-gem-console/health-v1",
            "title": self.catalog["title"],
            "build_id": self.catalog["build_id"],
            "catalog_sha256": self.catalog_digest,
            "stats": self.catalog["stats"],
            "mode": "offline read-only evidence and logical replay",
            "hardware_access": False,
            "writes_to_cern": False,
        }


class ConsoleServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], handler: type[BaseHTTPRequestHandler], store: EvidenceStore):
        super().__init__(address, handler)
        self.store = store


class ConsoleHandler(BaseHTTPRequestHandler):
    server: ConsoleServer

    def log_message(self, format_string: str, *args: object) -> None:
        print(f"{self.address_string()} - {format_string % args}")

    def end_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def do_HEAD(self) -> None:
        self.dispatch(send_body=False)

    def do_GET(self) -> None:
        self.dispatch(send_body=True)

    def do_POST(self) -> None:
        self.send_error(HTTPStatus.METHOD_NOT_ALLOWED, "This console is read-only")

    def dispatch(self, send_body: bool) -> None:
        try:
            parsed = urlsplit(self.path)
            path = unquote(parsed.path)
            if path == "/api/health":
                self.send_json(self.server.store.health(), send_body=send_body)
                return
            match = re.fullmatch(r"/source/(E\d{5})(?:/[^/]*)?", path)
            if match:
                source, entry = self.server.store.source_path(match.group(1))
                query = parse_qs(parsed.query)
                self.send_file(source, send_body=send_body, download=query.get("download") == ["1"], entry=entry)
                return
            match = re.fullmatch(r"/preview/(E\d{5})", path)
            if match:
                preview, _document = self.server.store.preview_path(match.group(1))
                self.send_file(preview, send_body=send_body, mime="image/png")
                return
            if path in ARTLINE_FILES or path in DRIVER_FILES:
                reference = (ARTLINE_FILES.get(path) or DRIVER_FILES.get(path)).resolve()
                allowed_root = ARTLINE_ROOT if path in ARTLINE_FILES else Path("/media/cowboy/research/GEM")
                if not reference.is_relative_to(allowed_root) or not reference.is_file():
                    raise FileNotFoundError(path)
                self.send_file(reference, send_body=send_body, mime=None if path in ARTLINE_FILES else "text/plain")
                return
            if path in STATIC_FILES:
                static = (self.server.store.app_root / STATIC_FILES[path]).resolve()
                approot = self.server.store.app_root
                if not static.is_relative_to(approot) or not static.is_file():
                    raise FileNotFoundError(path)
                self.send_file(static, send_body=send_body)
                return
            self.send_error(HTTPStatus.NOT_FOUND, "Unknown console resource")
        except KeyError:
            self.send_error(HTTPStatus.NOT_FOUND, "Unknown evidence identifier")
        except FileNotFoundError as exc:
            self.send_error(HTTPStatus.NOT_FOUND, str(exc))
        except (ValueError, OSError) as exc:
            self.send_error(HTTPStatus.CONFLICT, str(exc))

    def send_json(self, value: object, status: int = 200, send_body: bool = True) -> None:
        payload = json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if send_body:
            self.wfile.write(payload)

    def send_file(self, path: Path, send_body: bool, download: bool = False, mime: str | None = None, entry: dict | None = None) -> None:
        size = path.stat().st_size
        suffix = path.suffix.lower()
        content_type = mime or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if suffix in TEXT_EXTENSIONS and entry is not None:
            content_type = "text/plain"
        if content_type.startswith("text/") or content_type in {"application/json", "application/xml"}:
            content_type += "; charset=utf-8"
        start, end = 0, size - 1
        status = HTTPStatus.OK
        range_header = self.headers.get("Range")
        if range_header:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
            if not match or (not match.group(1) and not match.group(2)) or size == 0:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            if match.group(1):
                start = int(match.group(1))
                end = min(int(match.group(2)), size - 1) if match.group(2) else size - 1
            else:
                length = int(match.group(2))
                start = max(0, size - length)
            if start >= size or end < start:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            status = HTTPStatus.PARTIAL_CONTENT
        length = max(0, end - start + 1)
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        if status == HTTPStatus.PARTIAL_CONTENT:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        if entry:
            self.send_header("X-Evidence-ID", entry["id"])
            if entry.get("sha256"):
                self.send_header("X-Evidence-SHA256", entry["sha256"])
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="{path.name.replace(chr(34), "")}"')
        elif suffix in {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".svg"}:
            self.send_header("Content-Disposition", f'inline; filename="{path.name.replace(chr(34), "")}"')
        self.end_headers()
        if not send_body or length == 0:
            return
        with path.open("rb") as stream:
            stream.seek(start)
            remaining = length
            while remaining:
                block = stream.read(min(128 * 1024, remaining))
                if not block:
                    raise OSError(f"Source changed while reading: {path}")
                self.wfile.write(block)
                remaining -= len(block)


def create_server(port: int = 0, app_root: Path = APP_ROOT) -> ConsoleServer:
    store = EvidenceStore(app_root)
    return ConsoleServer(("127.0.0.1", port), ConsoleHandler, store)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--check", action="store_true", help="Validate catalog/runtime consistency and exit")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("port must be between 0 and 65535")
    if args.check:
        store = EvidenceStore()
        print(json.dumps(store.health(), indent=2, sort_keys=True))
        return
    httpd = create_server(args.port)
    host, port = httpd.server_address
    url = f"http://{host}:{port}/"
    print(f"CERN GEM Console: {url}")
    print("Loopback only. Original evidence is read-only. Press Ctrl+C to stop.")
    if not args.no_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping CERN GEM Console")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
