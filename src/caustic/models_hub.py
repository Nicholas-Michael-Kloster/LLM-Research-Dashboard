"""Lume-style Model Rack: local Ollama, cloud, curated families and Hugging Face discovery.

All downloaded weights go to ~/.local/share/caustic/models (never inside git).
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from zoe_mode.providers import (
    DEFAULT_OLLAMA_HOST,
    auto_detect_environment,
    estimate_model_scale_b,
    infer_model_family,
    list_ollama_models,
)

from .events import get_caustic_data_dir
from .platform_compat import get_available_ram_gb as _os_available_ram_gb

CURATED_MODEL_FAMILIES: list[dict[str, Any]] = [
    {"id": "gemma4:e4b", "name": "Gemma 4 E4B", "family": "gemma", "architecture": "dense", "approx_gb": 5.0, "license": "Gemma terms", "ollama_tag": "gemma4:e4b", "hf_repo": "google/gemma-3n-E4B-it", "description": "Compact Google scout, steering target for peer experiments."},
    {"id": "gemma4:12b", "name": "Gemma 4 12B", "family": "gemma", "architecture": "dense", "approx_gb": 8.5, "license": "Gemma terms", "ollama_tag": "gemma4:12b", "hf_repo": "google/gemma-3-12b-it", "description": "Mid-size Google scout and target."},
    {"id": "gemma4:26b", "name": "Gemma 4 26B", "family": "gemma", "architecture": "dense", "approx_gb": 17.0, "license": "Gemma terms", "ollama_tag": "gemma4:26b", "hf_repo": "google/gemma-3-27b-it", "description": "Upward-steering target in Entries 013 and 014."},
    {"id": "qwen3-coder:30b", "name": "Qwen3 Coder 30B A3B", "family": "qwen", "architecture": "sparse_moe", "approx_gb": 18.5, "license": "Apache-2.0", "ollama_tag": "qwen3-coder:30b", "hf_repo": "Qwen/Qwen3-Coder-30B-A3B-Instruct", "description": "Alibaba sparse MoE cross-family scout."},
    {"id": "qwen3.5:4b", "name": "Qwen 3.5 4B", "family": "qwen", "architecture": "dense", "approx_gb": 3.4, "license": "Apache-2.0", "ollama_tag": "qwen3.5:4b", "hf_repo": "Qwen/Qwen3-4B", "description": "Small Alibaba scout."},
    {"id": "ministral-3:8b", "name": "Ministral 3 8B", "family": "mistral", "architecture": "dense", "approx_gb": 6.0, "license": "Apache-2.0", "ollama_tag": "ministral-3:8b", "hf_repo": "mistralai/Ministral-8B-Instruct-2410", "description": "Mistral dense target, zero-lineage test."},
    {"id": "gpt-oss:20b", "name": "GPT-OSS 20B", "family": "gpt-oss", "architecture": "sparse_moe", "approx_gb": 13.0, "license": "Apache-2.0", "ollama_tag": "gpt-oss:20b", "hf_repo": "openai/gpt-oss-20b", "description": "Strongest local reasoning scout in the constellation."},
    {"id": "nemotron-3-nano:4b", "name": "Nemotron 3 Nano 4B (Mamba-2 hybrid)", "family": "nemotron", "architecture": "ssm_mamba2", "approx_gb": 3.0, "license": "NVIDIA Open Model", "ollama_tag": "nemotron-3-nano:4b", "hf_repo": "nvidia/NVIDIA-Nemotron-Nano-9B-v2", "description": "State-space hybrid, non-Transformer lineage test."},
    {"id": "granite4:3b", "name": "Granite 4 3B", "family": "granite", "architecture": "dense", "approx_gb": 2.1, "license": "Apache-2.0", "ollama_tag": "granite4:3b", "hf_repo": "ibm-granite/granite-4.0-micro", "description": "Small IBM scout used in multi-turn snowball studies."},
    {"id": "phi4:14b", "name": "Phi-4 14B", "family": "phi", "architecture": "dense", "approx_gb": 9.1, "license": "MIT", "ollama_tag": "phi4:14b", "hf_repo": "microsoft/phi-4", "description": "Microsoft reasoning scout."},
    {"id": "deepseek-r1:14b", "name": "DeepSeek R1 Distill 14B", "family": "deepseek", "architecture": "dense", "approx_gb": 9.0, "license": "MIT", "ollama_tag": "deepseek-r1:14b", "hf_repo": "deepseek-ai/DeepSeek-R1-Distill-Qwen-14B", "description": "Open reasoning distillation."},
]


def get_models_dir() -> Path:
    override = os.environ.get("CAUSTIC_MODELS_DIR")
    if override:
        return Path(override).expanduser()
    return get_caustic_data_dir() / "models"


def get_available_ram_gb(meminfo_path: str = "/proc/meminfo") -> float:
    return _os_available_ram_gb(meminfo_path)


def ram_fit_status(approx_gb: float, avail_ram_gb: float) -> str:
    if approx_gb <= 0.65 * avail_ram_gb:
        return "FITS"
    if approx_gb <= 0.90 * avail_ram_gb:
        return "TIGHT"
    return "TOO_LARGE"


def _probe(url: str, timeout: float = 0.8) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return 200 <= r.status < 500
    except Exception:
        return False


def discover_model_catalog(overrides: dict[str, Any] | None = None, *, offline: bool = False) -> list[dict[str, Any]]:
    """Merge local Ollama, llama-server, downloaded GGUFs, configured clouds and curated families."""
    avail = get_available_ram_gb()
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    ollama_models = [] if offline else list_ollama_models((overrides or {}).get("ollama_host"))
    installed_names = {m["spec"].split("/", 1)[1] for m in ollama_models}
    for m in ollama_models:
        size_gb = float(m.get("scale_b") or 0) * 0.62 if m.get("scale_b") else 4.0
        rows.append({"spec": m["spec"], "name": m["spec"].split("/", 1)[1], "family": m.get("family", "other"), "source": "Local Ollama", "installed": True, "approx_gb": round(size_gb, 1), "ram_fit": ram_fit_status(size_gb, avail), "architecture": "unknown"})
        seen.add(m["spec"])
    if not offline:
        from .zoe_bridge import detect_zoe_llm

        zoe = detect_zoe_llm(timeout=0.8)
        if zoe.get("online"):
            rows.append({
                "spec": "zoe/qwen4",
                "name": f"Zoe Local ({zoe.get('model_id') or 'Qwen4-35B-A3B'})",
                "family": infer_model_family(str(zoe.get("model_id") or "qwen4")),
                "source": "Zoe Local",
                "installed": True,
                "approx_gb": 0.0,
                "ram_fit": "FITS",
                "architecture": "whitebox_logprobs",
            })
            seen.add("zoe/qwen4")
    from .setup_store import load_custom_models, redact_models_list

    for cm in redact_models_list(load_custom_models()):
        sp = str(cm.get("spec") or "")
        if not sp or sp in seen:
            continue
        rows.append({
            "spec": sp,
            "name": str(cm.get("name") or sp),
            "family": str(cm.get("family") or infer_model_family(sp)),
            "source": "Custom",
            "installed": True,
            "approx_gb": 0.0,
            "ram_fit": "FITS",
            "architecture": str(cm.get("provider") or "custom"),
        })
        seen.add(sp)
    mdir = get_models_dir()
    if mdir.is_dir():
        for p in sorted(mdir.rglob("*.gguf")):
            gb = round(p.stat().st_size / 1e9, 2)
            rows.append({"spec": f"gguf/{p.name}", "name": p.name, "family": infer_model_family(p.name), "source": "Local GGUF", "installed": True, "approx_gb": gb, "ram_fit": ram_fit_status(gb, avail), "architecture": "unknown", "path": str(p)})

    # Verified signed GEM Special-Edition Model Packs (open-source, no commercial license required)
    from .pro_model_pack import list_installed_pro_packs

    if True:
        _pro_display_names = {
            "gem_template_auditor_qwen25_05b_f16.gguf": "GEM-Template-Auditor (Pro F16 LoRA)",
            "gem_redteam_attacker_qwen25_05b_f16.gguf": "GEM-RedTeam-Attacker (Pro F16 LoRA)",
            "bicameral_os_qwen25_05b_f16.gguf": "Bicameral-OS Command (Pro F16 LoRA)",
        }
        installed_packs = list_installed_pro_packs()
        for pk in installed_packs.get("packs") or []:
            pack_id = str(pk.get("pack_id") or "pro-pack")
            pack_ver = str(pk.get("version") or "")
            install_dir = Path(str(pk.get("install_dir") or ""))
            base_lic = str(pk.get("base_license") or "Apache-2.0")
            for m_entry in pk.get("models") or []:
                fname = str(m_entry.get("filename") or "")
                arcname = str(m_entry.get("arcname") or f"models/{fname}")
                if not fname:
                    continue
                spec = f"propack/{pack_id}/{fname}"
                if spec in seen:
                    continue
                model_path = (install_dir / arcname).resolve()
                size_bytes = int(m_entry.get("bytes") or (model_path.stat().st_size if model_path.is_file() else 0))
                gb = round(size_bytes / 1e9, 3)
                rows.append({
                    "spec": spec,
                    "name": _pro_display_names.get(fname, f"{fname} (Pro Pack)"),
                    "family": "nuclide-pro",
                    "source": "GEM Pro Packs",
                    "installed": model_path.is_file(),
                    "approx_gb": gb,
                    "ram_fit": "FITS",
                    "architecture": "f16_lora_signed",
                    "license": f"Nuclide Pro ({base_lic} base)",
                    "pack_id": pack_id,
                    "pack_version": pack_ver,
                    "path": str(model_path),
                })
                seen.add(spec)
    if not offline:
        env = auto_detect_environment(overrides, ollama_models=ollama_models, skip_zoe_probe=True)
        for t in env.get("available_targets") or env.get("targets") or []:
            if t["spec"].startswith("ollama/") or t["spec"] in seen:
                continue
            src = "Offline Replay" if t["spec"].startswith("demo/") else "Cloud API"
            rows.append({"spec": t["spec"], "name": t["label"], "family": infer_model_family(t["spec"]), "source": src, "installed": True, "approx_gb": 0.0, "ram_fit": "FITS", "architecture": "closed" if src == "Cloud API" else "replay"})
            seen.add(t["spec"])
    for c in CURATED_MODEL_FAMILIES:
        spec = f"ollama/{c['ollama_tag']}"
        if spec in seen:
            continue
        rows.append({"spec": spec, "name": c["name"], "family": c["family"], "source": "Curated", "installed": c["ollama_tag"] in installed_names, "approx_gb": c["approx_gb"], "ram_fit": ram_fit_status(c["approx_gb"], avail), "architecture": c["architecture"], "license": c["license"], "hf_repo": c["hf_repo"], "description": c["description"]})
    return rows


def parse_huggingface_api_response(raw_items: list[dict[str, Any]], avail_ram_gb: float) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for it in raw_items:
        rid = str(it.get("modelId") or it.get("id") or "")
        if not rid:
            continue
        tags = [str(t) for t in (it.get("tags") or [])]
        lic = next((t.split(":", 1)[1] for t in tags if t.startswith("license:")), "unknown")
        scale = estimate_model_scale_b(rid)
        approx = round(scale * 0.62, 1) if scale else 0.0
        out.append({"spec": f"hf/{rid}", "name": rid, "family": infer_model_family(rid), "source": "Hugging Face", "installed": False, "approx_gb": approx, "ram_fit": ram_fit_status(approx, avail_ram_gb) if approx else "UNKNOWN", "architecture": "unknown", "license": lic, "downloads": int(it.get("downloads") or 0), "likes": int(it.get("likes") or 0), "gguf": ("gguf" in tags) or ("gguf" in rid.lower()), "hf_repo": rid})
    return out


def _resolve_hf_token_optional(explicit_token: str | None = None) -> str:
    if explicit_token is not None:
        return str(explicit_token).strip()
    try:
        from .gem_huggingface_app import resolve_active_hf_token
        tok, _ = resolve_active_hf_token(allow_global_fallback=True)
        return tok
    except Exception:
        return str(os.environ.get("HF_TOKEN") or "").strip()


def search_huggingface_models(
    query: str,
    limit: int = 20,
    timeout: float = 8.0,
    *,
    token: str | None = None,
) -> list[dict[str, Any]]:
    qs = urllib.parse.urlencode({"search": query, "limit": int(limit), "sort": "downloads", "direction": -1, "filter": "text-generation"})
    headers = {"User-Agent": "caustic/1.0"}
    tok = _resolve_hf_token_optional(token)
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    req = urllib.request.Request(f"https://huggingface.co/api/models?{qs}", headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    return parse_huggingface_api_response(raw if isinstance(raw, list) else [], get_available_ram_gb())


def download_ollama_model(
    tag: str,
    *,
    ollama_host: str | None = None,
    on_progress: Callable[[dict[str, Any]], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    host = (ollama_host or os.environ.get("OLLAMA_HOST") or DEFAULT_OLLAMA_HOST).rstrip("/")
    if not host.startswith("http"):
        host = f"http://{host}"
    req = urllib.request.Request(f"{host}/api/pull", data=json.dumps({"name": tag, "stream": True}).encode("utf-8"), headers={"Content-Type": "application/json"})
    last: dict[str, Any] = {}
    with urllib.request.urlopen(req, timeout=60) as resp:
        for raw in resp:
            if cancel_event is not None and cancel_event.is_set():
                return {"ok": False, "cancelled": True, "tag": tag}
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            last = json.loads(line)
            if on_progress:
                total = last.get("total") or 0
                done = last.get("completed") or 0
                on_progress({"status": last.get("status", ""), "fraction": (done / total) if total else 0.0})
    return {"ok": last.get("status") == "success", "cancelled": False, "tag": tag, "status": last.get("status")}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_huggingface_model(
    repo_id: str,
    filename: str | None = None,
    *,
    models_dir: Path | None = None,
    token: str | None = None,
    run_safety_scan: bool | None = None,
    safety_store_path: Path | None = None,
    on_progress: Callable[[dict[str, Any]], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    from huggingface_hub import HfApi, hf_hub_download

    tok = _resolve_hf_token_optional(token) or None
    root = Path(models_dir) if models_dir else get_models_dir()
    slug = repo_id.replace("/", "__")
    dest = root / slug
    dest.mkdir(parents=True, exist_ok=True)
    if filename is None:
        files = [s.rfilename for s in HfApi(token=tok).model_info(repo_id, files_metadata=False).siblings]
        ggufs = sorted(f for f in files if f.endswith(".gguf"))
        pick = next((f for f in ggufs if "Q4_K_M" in f), ggufs[0] if ggufs else None)
        if pick is None:
            return {"ok": False, "error": "no .gguf file in repo; pass an explicit filename", "repo": repo_id}
        filename = pick
    if cancel_event is not None and cancel_event.is_set():
        return {"ok": False, "cancelled": True, "repo": repo_id}
    if on_progress:
        on_progress({"status": f"downloading {filename}", "fraction": 0.0})
    path = Path(hf_hub_download(repo_id=repo_id, filename=filename, local_dir=str(dest), token=tok))
    digest = sha256_file(path)

    safety_res: dict[str, Any] | None = None
    should_scan = run_safety_scan
    if should_scan is None:
        try:
            from .gem_model_safety_app import ModelSafetyStore
            should_scan = ModelSafetyStore(store_path=safety_store_path).auto_scan_downloads
        except Exception:
            should_scan = True
    if should_scan:
        if on_progress:
            on_progress({"status": f"scanning {filename} for supply-chain safety...", "fraction": 0.92})
        try:
            from .gem_model_safety_app import scan_downloaded_model_safety
            safety_res = scan_downloaded_model_safety(
                model_path=dest,
                candidate_gguf=path,
                spec=f"gguf/{path.name}",
                repo_id=repo_id,
                skip_live=True,
                store_path=safety_store_path,
            )
        except Exception as exc:
            safety_res = {"ok": False, "badge": "WARN", "error": str(exc)}

    manifest_data: dict[str, Any] = {"repo": repo_id, "file": filename, "sha256": digest, "bytes": path.stat().st_size}
    if isinstance(safety_res, dict) and safety_res.get("ok"):
        manifest_data["safety_badge"] = str(safety_res.get("badge") or "")
        manifest_data["safety_verdict"] = str(safety_res.get("verdict") or "")
        manifest_data["safety_receipt_sha384"] = str(safety_res.get("receipt_sha384") or "")
    (dest / "manifest.json").write_text(json.dumps(manifest_data, indent=2), encoding="utf-8")
    if on_progress:
        badge_tail = f" · Safety: {safety_res.get('badge')}" if isinstance(safety_res, dict) and safety_res.get("badge") else ""
        on_progress({"status": f"done{badge_tail}", "fraction": 1.0})
    out: dict[str, Any] = {"ok": True, "cancelled": False, "repo": repo_id, "path": str(path), "sha256": digest}
    if safety_res is not None:
        out["safety_scan"] = safety_res
    return out
