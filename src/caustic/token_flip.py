"""Reusable Token Flip Multi-Face State Machine, PyCairo Canvas, and SVG/ASCII Engine.

Implements the exact Halbwachs pre-guarded discrete state transition:

    S_{t+1} = F(S_t, LeftClick)      = (S_t + 1) mod k
            = F_i(S_t, RadialMenu)   = i               if 0 <= i < k
            = 0                                        if RESET
            = S_t                                      otherwise

where [ TOKEN ROOT ] holds immutable base stats / SHA-384 event metadata and
flipping between [ FACE 0 .. FACE k-1 ] never mutates the root fingerprint.

Backed by freestanding zero-libc C99 (`native/c99/libgem_token_flip.so`) with an
exact bit-identical pure-Python fallback.

Constitutional invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import ctypes
from dataclasses import dataclass, field
import hashlib
import html
import json
import math
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

try:
    import cairo
except Exception:  # pragma: no cover - optional headless cairo
    cairo = None  # type: ignore[assignment]

TOKEN_FLIP_CONTRACT: str = "gem-token-flip/v1.0"
MAX_FACES: int = 16

EV_NONE: int = 0
EV_LEFT_CLICK: int = 1
EV_RADIAL_SELECT: int = 2
EV_RESET: int = 3

CONSTITUTIONAL_INVARIANTS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

# Canonical Blue / Obsidian / Pink + Emerald accent palette
PALETTE_BLUE = "#3B82F6"
PALETTE_PINK = "#EC4899"
PALETTE_EMERALD = "#10B981"
PALETTE_AMBER = "#F59E0B"
PALETTE_BG = "#0B0B0D"
PALETTE_CARD = "#131722"
PALETTE_BORDER = "#26324A"
PALETTE_TEXT = "#E2E8F0"
PALETTE_MUTED = "#94A3B8"


def _canonical_sha384(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha384(raw).hexdigest()


class _CGemTfState(ctypes.Structure):
    _fields_ = [
        ("face_count", ctypes.c_uint32),
        ("active_face", ctypes.c_uint32),
        ("prev_face", ctypes.c_uint32),
        ("step_count", ctypes.c_uint32),
        ("root_tag", ctypes.c_uint64),
    ]


_C99_LIB: ctypes.CDLL | None = None
_C99_LOAD_TRIED: bool = False


def _load_c99_lib() -> ctypes.CDLL | None:
    global _C99_LIB, _C99_LOAD_TRIED
    if _C99_LOAD_TRIED:
        return _C99_LIB
    _C99_LOAD_TRIED = True
    here = Path(__file__).resolve()
    candidates = [
        here.parents[2] / "native" / "c99" / "libgem_token_flip.so",
        Path("/home/cowboy/research/LLM-Research-Dashboard/native/c99/libgem_token_flip.so"),
    ]
    for path in candidates:
        if path.is_file():
            try:
                lib = ctypes.CDLL(str(path))
                lib.gem_tf_init.argtypes = [
                    ctypes.POINTER(_CGemTfState),
                    ctypes.c_uint32,
                    ctypes.c_uint32,
                    ctypes.c_uint64,
                ]
                lib.gem_tf_init.restype = ctypes.c_int32
                lib.gem_tf_step.argtypes = [
                    ctypes.POINTER(_CGemTfState),
                    ctypes.c_int32,
                    ctypes.c_int32,
                ]
                lib.gem_tf_step.restype = ctypes.c_uint32
                lib.gem_tf_radial_hit.argtypes = [
                    ctypes.c_int32,
                    ctypes.c_int32,
                    ctypes.c_int32,
                    ctypes.c_int32,
                    ctypes.c_uint32,
                ]
                lib.gem_tf_radial_hit.restype = ctypes.c_int32
                lib.gem_tf_verify_invariants.argtypes = [
                    ctypes.POINTER(_CGemTfState),
                    ctypes.c_uint64,
                ]
                lib.gem_tf_verify_invariants.restype = ctypes.c_int32
                _C99_LIB = lib
                return lib
            except OSError:
                continue
    return None


def radial_hit_sector(
    dx: float,
    dy: float,
    r_inner: float,
    r_outer: float,
    k: int,
    *,
    use_c99: bool = True,
) -> int:
    """Return radial sector index in [0, k-1] centered at 12 o'clock, or -1 for cancel/outside."""
    if k < 1 or k > MAX_FACES or r_inner < 0 or r_outer <= r_inner:
        return -1
    if use_c99:
        lib = _load_c99_lib()
        if lib is not None:
            return int(
                lib.gem_tf_radial_hit(
                    int(round(dx)),
                    int(round(dy)),
                    int(round(r_inner)),
                    int(round(r_outer)),
                    int(k),
                )
            )
    r2 = dx * dx + dy * dy
    if r2 < r_inner * r_inner or r2 > r_outer * r_outer:
        return -1
    if k == 1:
        return 0
    # 12 o'clock (dx=0, dy<0) -> angle 0, clockwise
    ang = (math.atan2(dy, dx) + math.pi / 2.0) % (2.0 * math.pi)
    shifted = (ang + math.pi / float(k)) % (2.0 * math.pi)
    sector = int(math.floor(shifted / (2.0 * math.pi) * k))
    return min(max(0, sector), k - 1)


@dataclass(frozen=True)
class TokenRoot:
    """Immutable [ TOKEN ROOT ] holding actor stats or SHA-384 event metadata."""

    token_id: str
    title: str
    subtitle: str = ""
    base_stats: Mapping[str, Any] = field(default_factory=dict)
    root_sha384: str = ""

    def __post_init__(self) -> None:
        frozen_stats = json.loads(json.dumps(dict(self.base_stats), sort_keys=True, default=str))
        object.__setattr__(self, "base_stats", frozen_stats)
        digest = self.compute_sha384()
        if not self.root_sha384:
            object.__setattr__(self, "root_sha384", digest)

    def compute_sha384(self) -> str:
        return _canonical_sha384({
            "token_id": self.token_id,
            "title": self.title,
            "subtitle": self.subtitle,
            "base_stats": self.base_stats,
        })

    def root_tag_u64(self) -> int:
        return int(self.root_sha384[:16], 16)

    def to_dict(self) -> dict[str, Any]:
        return {
            "token_id": self.token_id,
            "title": self.title,
            "subtitle": self.subtitle,
            "base_stats": dict(self.base_stats),
            "root_sha384": self.root_sha384,
        }


@dataclass(frozen=True)
class TokenFace:
    """One immutable selectable face [ FACE i ] attached to a [ TOKEN ROOT ]."""

    index: int
    face_id: str
    label: str
    subtitle: str = ""
    accent_hex: str = PALETTE_BLUE
    badge: str = ""
    body_lines: tuple[str, ...] = ()
    sprite_kind: str = "card"
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "body_lines", tuple(str(x) for x in self.body_lines))
        frozen_meta = json.loads(json.dumps(dict(self.metadata), sort_keys=True, default=str))
        object.__setattr__(self, "metadata", frozen_meta)

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "face_id": self.face_id,
            "label": self.label,
            "subtitle": self.subtitle,
            "accent_hex": self.accent_hex,
            "badge": self.badge,
            "body_lines": list(self.body_lines),
            "sprite_kind": self.sprite_kind,
            "metadata": dict(self.metadata),
        }


class TokenFlipMachine:
    """Discrete multi-face token state machine with immutable root and SHA-384 history."""

    def __init__(
        self,
        root: TokenRoot,
        faces: Sequence[TokenFace],
        *,
        initial_face: int = 0,
        use_c99: bool = True,
        max_history: int = 128,
    ) -> None:
        if not faces:
            raise ValueError("TokenFlipMachine requires at least 1 TokenFace.")
        if len(faces) > MAX_FACES:
            raise ValueError(f"TokenFlipMachine supports at most {MAX_FACES} faces.")
        self.root = root
        self.faces: tuple[TokenFace, ...] = tuple(
            TokenFace(
                index=idx,
                face_id=f.face_id,
                label=f.label,
                subtitle=f.subtitle,
                accent_hex=f.accent_hex,
                badge=f.badge,
                body_lines=f.body_lines,
                sprite_kind=f.sprite_kind,
                metadata=f.metadata,
            )
            for idx, f in enumerate(faces)
        )
        self._max_history = max(8, int(max_history))
        self._expected_root_sha384 = self.root.compute_sha384()
        self._root_tag = self.root.root_tag_u64()
        self._lib = _load_c99_lib() if use_c99 else None
        self._c_state = _CGemTfState()
        s0 = int(initial_face) if 0 <= int(initial_face) < len(self.faces) else 0
        if self._lib is not None:
            rc = self._lib.gem_tf_init(
                ctypes.byref(self._c_state),
                len(self.faces),
                s0,
                self._root_tag,
            )
            if rc != 0:
                self._lib = None
        if self._lib is None:
            self._c_state.face_count = len(self.faces)
            self._c_state.active_face = s0
            self._c_state.prev_face = s0
            self._c_state.step_count = 0
            self._c_state.root_tag = self._root_tag
        self.history: list[dict[str, Any]] = []
        self._last_step_sha384: str = self._expected_root_sha384

    @property
    def c99_accelerated(self) -> bool:
        return self._lib is not None

    @property
    def face_count(self) -> int:
        return len(self.faces)

    @property
    def active_index(self) -> int:
        return int(self._c_state.active_face)

    @property
    def prev_index(self) -> int:
        return int(self._c_state.prev_face)

    @property
    def step_count(self) -> int:
        return int(self._c_state.step_count)

    @property
    def active_face(self) -> TokenFace:
        return self.faces[self.active_index]

    def step(self, event: int, radial_index: int = -1) -> TokenFace:
        """Execute S_{t+1} = F(S_t, LeftClick) | F_i(S_t, RadialMenu) | S_t."""
        before = self.active_index
        if self._lib is not None:
            nxt = int(self._lib.gem_tf_step(ctypes.byref(self._c_state), int(event), int(radial_index)))
        else:
            k = len(self.faces)
            nxt = before
            if event == EV_LEFT_CLICK:
                nxt = (before + 1) % k
            elif event == EV_RADIAL_SELECT:
                if 0 <= int(radial_index) < k:
                    nxt = int(radial_index)
            elif event == EV_RESET:
                nxt = 0
            self._c_state.prev_face = before
            self._c_state.active_face = nxt
            self._c_state.step_count += 1

        ev_name = {
            EV_NONE: "OTHERWISE",
            EV_LEFT_CLICK: "LeftClick",
            EV_RADIAL_SELECT: "RadialMenu",
            EV_RESET: "Reset",
        }.get(int(event), "OTHERWISE")
        rec = {
            "t": self.step_count,
            "pre_face": before,
            "event": ev_name,
            "radial_index": int(radial_index) if event == EV_RADIAL_SELECT else None,
            "next_face": nxt,
            "face_id": self.faces[nxt].face_id,
            "face_label": self.faces[nxt].label,
            "root_sha384": self._expected_root_sha384,
            "prev_step_sha384": self._last_step_sha384,
        }
        rec["step_sha384"] = _canonical_sha384(rec)
        self._last_step_sha384 = rec["step_sha384"]
        self.history.append(rec)
        if len(self.history) > self._max_history:
            self.history = self.history[-self._max_history :]
        return self.faces[nxt]

    def left_click(self) -> TokenFace:
        return self.step(EV_LEFT_CLICK, -1)

    def radial_select(self, index: int) -> TokenFace:
        return self.step(EV_RADIAL_SELECT, int(index))

    def noop(self) -> TokenFace:
        return self.step(EV_NONE, -1)

    def reset(self) -> TokenFace:
        return self.step(EV_RESET, -1)

    def radial_hit(self, dx: float, dy: float, r_inner: float, r_outer: float) -> int:
        return radial_hit_sector(dx, dy, r_inner, r_outer, self.face_count, use_c99=self.c99_accelerated)

    def verify_invariants(self) -> bool:
        if self.root.compute_sha384() != self._expected_root_sha384:
            return False
        if not (0 <= self.active_index < self.face_count):
            return False
        if not (0 <= self.prev_index < self.face_count):
            return False
        if self._lib is not None:
            if int(self._lib.gem_tf_verify_invariants(ctypes.byref(self._c_state), self._root_tag)) != 1:
                return False
        else:
            if int(self._c_state.root_tag) != self._root_tag:
                return False
        return True

    def snapshot(self) -> dict[str, Any]:
        return {
            "contract": TOKEN_FLIP_CONTRACT,
            "c99_accelerated": self.c99_accelerated,
            "invariants_ok": self.verify_invariants(),
            "equation": "S_{t+1} = F(S_t, LeftClick) | F_i(S_t, RadialMenu) | S_t",
            "t": self.step_count,
            "active_face": self.active_index,
            "prev_face": self.prev_index,
            "face_count": self.face_count,
            "root": self.root.to_dict(),
            "active_face_data": self.active_face.to_dict(),
            "faces": [f.to_dict() for f in self.faces],
            "history": list(self.history[-16:]),
            "ascii_schematic": format_token_flip_ascii(self),
            "constitutional_invariants": dict(CONSTITUTIONAL_INVARIANTS),
        }


def build_actor_demo_token(*, use_c99: bool = True) -> TokenFlipMachine:
    """Canonical 2-face Actor Token matching the Token Flip schematic."""
    root = TokenRoot(
        token_id="TOKEN-ACTOR-001",
        title="TOKEN ROOT",
        subtitle="Actor Data & Base Stats",
        base_stats={
            "actor_id": "ACTOR-WEREBEAR-01",
            "hp": 135,
            "ac": 14,
            "speed_ft": 30,
            "faces": 2,
        },
    )
    faces = (
        TokenFace(
            index=0,
            face_id="face_a",
            label="FACE A",
            subtitle="Standard Human Form",
            accent_hex=PALETTE_BLUE,
            badge="HUMAN",
            sprite_kind="human",
            body_lines=(
                "Form: Standard Human Form",
                "Actor Root: ACTOR-WEREBEAR-01 (immutable)",
                "Left-Click -> Cycle to FACE B",
                "Right-Click -> Radial Menu direct index i",
            ),
        ),
        TokenFace(
            index=1,
            face_id="face_b",
            label="FACE B",
            subtitle="Transformed Werebear",
            accent_hex=PALETTE_PINK,
            badge="WEREBEAR",
            sprite_kind="werebear",
            body_lines=(
                "Form: Transformed Werebear",
                "Actor Root: ACTOR-WEREBEAR-01 (immutable)",
                "Left-Click -> Cycle to FACE A",
                "Right-Click -> Radial Menu direct index i",
            ),
        ),
    )
    return TokenFlipMachine(root, faces, initial_face=0, use_c99=use_c99)


def _format_cache_hit(in_tok: int, cache_tok: int) -> str:
    denom = in_tok + cache_tok
    if denom <= 0:
        return "0.0%"
    return f"{(100.0 * cache_tok / denom):.1f}%"


def _format_latency_short(latency_ms: Any, latency_kind: str = "") -> str:
    if not isinstance(latency_ms, (int, float)) or latency_ms <= 0:
        return "-"
    sec = float(latency_ms) / 1000.0
    if latency_kind == "stale_clamped" or float(latency_ms) >= 599_999.0:
        return f"{sec:.1f}s [stale]"
    if latency_kind == "step_delta":
        return f"{sec:.1f}s (step)"
    return f"{sec:.1f}s"


def build_discordance_token(
    item_id: str,
    rows: Sequence[Mapping[str, Any]],
    autopsy_info: Mapping[str, Any] | None = None,
    *,
    use_c99: bool = True,
) -> TokenFlipMachine:
    """Build the 4-face GEM Cross-Family Discordance & Live Tap token for an item."""
    iid = str(item_id or "ITEM-NONE").strip() or "ITEM-NONE"
    info = dict(autopsy_info or {})
    pattern = str(info.get("pattern") or ("OPERATIONAL_TRACE_ONLY" if rows else "NO_DATA"))
    gold = str(info.get("gold") or "-")
    arms = [str(r.get("arm") or "-") for r in rows]
    any_logprobs = any(
        (r.get("logprobs_available") is True)
        or (r.get("a_tau") is not None)
        or (isinstance(r.get("phi4"), (int, float)))
        for r in rows
    )
    sha_list = [str(r.get("event_sha384") or "") for r in rows if r.get("event_sha384")]
    tap_keys = [str(r.get("tap_key") or "") for r in rows if r.get("tap_key")]

    root = TokenRoot(
        token_id=iid,
        title=f"TOKEN ROOT: {iid}",
        subtitle=f"{pattern} | {len(rows)} arm(s)",
        base_stats={
            "item_id": iid,
            "pattern": pattern,
            "gold": gold,
            "n_arms": len(rows),
            "arms": arms[:8],
            "logprobs_available": any_logprobs,
            "tap_keys": tap_keys[:8],
            "event_sha384_prefix": sha_list[0][:16] if sha_list else "",
        },
    )

    # Face 0: Cross-Family Discordance / Arm Diff
    f0_lines: list[str] = [f"Pattern: {pattern} | Arms: {len(rows)} | Gold: {gold}"]
    for r in rows[:5]:
        arm = str(r.get("arm") or "-")[:28]
        if pattern == "OPERATIONAL_TRACE_ONLY":
            in_t = int(r.get("input_tokens") or 0)
            ca_t = int(r.get("cache_read_tokens") or 0)
            out_t = int(r.get("output_tokens") or 0)
            lat_s = _format_latency_short(r.get("latency_ms"), str(r.get("latency_kind") or ""))
            f0_lines.append(f"{arm} | in={in_t:,} cache={ca_t:,} ({_format_cache_hit(in_t, ca_t)}) out={out_t:,} | {lat_s}")
        else:
            pred = str(r.get("pred") or "-")
            res = "OK" if r.get("correct") is True else ("MISS" if r.get("correct") is False else "-")
            act = str(r.get("action") or "-")
            f0_lines.append(f"{arm} | pred={pred} res={res} gate={act}")
    if not rows:
        f0_lines.append("Select any probed item or live agy step to populate arm diff.")

    # Face 1: Operational Telemetry
    tot_in = sum(int(r.get("input_tokens") or 0) for r in rows)
    tot_cache = sum(int(r.get("cache_read_tokens") or 0) for r in rows)
    tot_out = sum(int(r.get("output_tokens") or 0) for r in rows)
    tot_think = sum(int(r.get("thinking_tokens") or 0) for r in rows)
    tot_think_est = sum(int(r.get("thinking_tokens_est") or 0) for r in rows)
    tot_tools = sum(int(r.get("tool_call_count") or 0) for r in rows)
    think_lbl = f"thinking={tot_think:,}" if tot_think > 0 else (f"think_est~{tot_think_est:,}" if tot_think_est > 0 else "thinking=0")
    regimes = [str(r.get("behavioral_regime") or "") for r in rows if r.get("behavioral_regime")]
    reg_s = f" | regime={regimes[-1]}" if regimes else ""
    f1_lines: list[str] = [
        f"Tokens: in={tot_in:,} | cache={tot_cache:,} (hit {_format_cache_hit(tot_in, tot_cache)})",
        f"Output: out={tot_out:,} | {think_lbl} | tool_calls={tot_tools}{reg_s}",
    ]
    for r in rows[:3]:
        arm = str(r.get("arm") or "-")[:22]
        eff = str(r.get("effort") or "-")
        lat_s = _format_latency_short(r.get("latency_ms"), str(r.get("latency_kind") or ""))
        tps = r.get("effective_output_tps")
        tps_s = f" ({float(tps):.1f} t/s)" if isinstance(tps, (int, float)) and float(tps) > 0 else ""
        tools = ",".join(str(t) for t in (r.get("tool_names") or [])[:3]) or "none"
        f1_lines.append(f"{arm} ({eff}): {lat_s}{tps_s} | tools={tools}")
    distinct_convs = sorted({tk.split(":", 1)[0][:8] for tk in tap_keys if ":" in tk})
    if len(distinct_convs) > 1:
        f1_lines.append(f"Notice: legacy bare step ID merged {len(distinct_convs)} conversations ({','.join(distinct_convs)})")

    # Face 2: Distributional Geometry (Hosted gamma_ID=0 vs Local White-Box Witness peer_gamma_ID=1 vs Tier 3)
    witness = next((r.get("whitebox_peer_witness") for r in rows if isinstance(r.get("whitebox_peer_witness"), Mapping)), None)
    if witness is None and isinstance((autopsy_info or {}).get("whitebox_peer_witness"), Mapping):
        witness = (autopsy_info or {}).get("whitebox_peer_witness")
    tomo = next((r.get("blackbox_tomography") for r in rows if isinstance(r.get("blackbox_tomography"), Mapping)), None)
    if tomo is None and isinstance((autopsy_info or {}).get("blackbox_tomography"), Mapping):
        tomo = (autopsy_info or {}).get("blackbox_tomography")

    if any_logprobs:
        f2_lines = ["Output Distribution Geometry (A_tau, Phi_4 = M_4^(1/4)):"]
        for r in rows[:4]:
            arm = str(r.get("arm") or "-")[:24]
            a_s = str(r.get("a_tau")) if r.get("a_tau") is not None else "-"
            p4 = r.get("phi4")
            p4_s = f"{float(p4):.3f}" if isinstance(p4, (int, float)) else "-"
            simp = str(r.get("simplex") or "-")
            f2_lines.append(f"{arm} | A_tau={a_s} Phi_4={p4_s} | {simp}")
    elif witness is not None or tomo is not None:
        f2_lines = [
            "Hosted cloud: gamma_ID=0, logprobs=false",
        ]
        if witness is not None:
            raw_mod = str(witness.get("witness_model") or "local_8080")
            short_mod = raw_mod.split("/")[-1][:18]
            w_g = int(witness.get("peer_gamma_id_weights") or 0)
            w_a = witness.get("peer_a_tau", "-")
            w_p4 = float(witness.get("peer_phi4") or 0.0)
            w_h = float(witness.get("peer_h_nats") or 0.0)
            w_tail = float(witness.get("peer_tail_mass") or 0.0)
            w_gate = str(witness.get("peer_decision_gate") or "-")
            w_top = str(witness.get("peer_top_token") or "-")[:12]
            w_priv = str(witness.get("privacy_mode") or "action_only")
            f2_lines.append(f"Peer: {short_mod} (peer_gamma_ID={w_g})")
            f2_lines.append(f"A_tau={w_a} | Phi_4={w_p4:.3f} | H={w_h:.3f} [{w_gate}]")
            f2_lines.append(f"tail={w_tail:.4f} | top={w_top} | {w_priv}")
        if tomo is not None:
            t_src = str(tomo.get("distribution_source") or "blackbox")
            t_a = tomo.get("a_tau", "-")
            t_p4 = float(tomo.get("phi4") or 0.0)
            t_n = tomo.get("n_samples", "-")
            f2_lines.append(f"Tier-3 {t_src} (N={t_n}, gamma_ID=0): A={t_a} P4={t_p4:.3f}")
    else:
        f2_lines = [
            "Output logprobs unavailable (logprobs_available=false, gamma_ID=0)",
            "Hosted frontier API does not expose next-token logit simplex.",
            "Hidden CoT text exposed: false (metadata-only boundary preserved).",
            "Attach local :8080 PyTorch witness (peer_gamma_ID=1) or Tier-3 MC.",
        ]

    # Face 3: Immutable Record (SHA-384)
    f3_lines: list[str] = [
        f"Root SHA-384: {root.root_sha384[:32]}...",
    ]
    for r in rows[:3]:
        arm = str(r.get("arm") or "-")[:22]
        sha = str(r.get("event_sha384") or "-")
        tk = str(r.get("tap_key") or f"seq:{r.get('seq', 0)}")
        f3_lines.append(f"{arm} | {tk} | sha384={sha[:18]}")
    f3_lines.append("Invariants: advisory_only=True | clinical_action_authorized=False | gamma_ID=0")

    faces = (
        TokenFace(
            index=0,
            face_id="discordance",
            label="FACE A: DISCORDANCE",
            subtitle="Cross-Family Arm Comparison",
            accent_hex=PALETTE_BLUE,
            badge="DIFF",
            sprite_kind="discordance",
            body_lines=tuple(f0_lines),
        ),
        TokenFace(
            index=1,
            face_id="telemetry",
            label="FACE B: TELEMETRY",
            subtitle="Tokens, Cache Hit Rate & Latency",
            accent_hex=PALETTE_PINK,
            badge="OPS",
            sprite_kind="telemetry",
            body_lines=tuple(f1_lines),
        ),
        TokenFace(
            index=2,
            face_id="geometry",
            label="FACE C: GEOMETRY",
            subtitle="Distributional Simplex (A_tau / Phi_4)",
            accent_hex=PALETTE_EMERALD,
            badge="SIMPLEX",
            sprite_kind="geometry",
            body_lines=tuple(f2_lines),
        ),
        TokenFace(
            index=3,
            face_id="immutable",
            label="FACE D: SHA-384",
            subtitle="Immutable Record & Provenance",
            accent_hex=PALETTE_AMBER,
            badge="SHA-384",
            sprite_kind="sha384",
            body_lines=tuple(f3_lines),
        ),
    )
    default_face = 1 if pattern == "OPERATIONAL_TRACE_ONLY" else 0
    return TokenFlipMachine(root, faces, initial_face=default_face, use_c99=use_c99)


def format_token_flip_ascii(machine: TokenFlipMachine) -> str:
    """Render a compact Halbwachs ASCII schematic (<80 cols, zero U+2014 em dashes)."""
    root_title = f"[ {machine.root.title} ]"[:47]
    root_sub = (machine.root.subtitle or f"sha384={machine.root.root_sha384[:16]}")[:47]
    faces = machine.faces
    act = machine.active_index
    lines = [
        "+---------------------------------------------------+",
        f"| {root_title:^49} |",
        f"| {root_sub:^49} |",
        "+-------------------------+-------------------------+",
        "                          |",
        "                          v",
        "            [ Left-Click / Radial Menu ]",
        f"    S_{machine.step_count} = {act} ({faces[act].label}) | pre(S) = {machine.prev_index} | k = {machine.face_count}",
        "                          |",
    ]
    row_items: list[str] = []
    for f in faces:
        mark = "*" if f.index == act else " "
        row_items.append(f"[{mark}{f.index}: {f.label[:14]}]")
    for i in range(0, len(row_items), 2):
        chunk = "   ".join(row_items[i : i + 2])
        lines.append(f"  {chunk}")
    lines.append("  S_{t+1} = F(S_t, LeftClick) | F_i(S_t, RadialMenu) | S_t")
    return "\n".join(lines)


def _hex_to_rgb(hex_color: str) -> tuple[float, float, float]:
    h = str(hex_color or PALETTE_BLUE).lstrip("#")
    if len(h) != 6:
        return (0.23, 0.51, 0.96)
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def token_flip_to_svg(
    machine: TokenFlipMachine,
    *,
    width: int = 560,
    height: int = 220,
    radial_open: bool = False,
    hover_sector: int = -1,
) -> str:
    """Emit a self-contained zero-CDN, zero-<ellipse> SVG for the current token state."""
    w = max(240, int(width))
    h = max(140, int(height))
    face = machine.active_face
    accent = html.escape(face.accent_hex)
    esc = html.escape
    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="Token Flip State">',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{PALETTE_BG}"/>',
        f'<rect x="8" y="8" width="{w - 16}" height="{h - 16}" rx="6" fill="{PALETTE_CARD}" stroke="{accent}" stroke-width="1.5"/>',
        f'<rect x="8" y="8" width="{w - 16}" height="30" rx="6" fill="#111827"/>',
        f'<text x="18" y="27" fill="{PALETTE_TEXT}" font-family="monospace" font-size="12" font-weight="bold">{esc(machine.root.title)}</text>',
        f'<text x="{w - 18}" y="27" text-anchor="end" fill="{accent}" font-family="monospace" font-size="11">S_{machine.step_count}={machine.active_index} [{esc(face.badge or face.label)}]</text>',
        f'<text x="18" y="56" fill="{accent}" font-family="monospace" font-size="13" font-weight="bold">{esc(face.label)} : {esc(face.subtitle)}</text>',
    ]
    y = 76
    max_svg_chars = 50 if radial_open else 74
    for line in face.body_lines[:5]:
        parts.append(
            f'<text x="18" y="{y}" fill="{PALETTE_TEXT}" font-family="monospace" font-size="11">{esc(line[:max_svg_chars])}</text>'
        )
        y += 18
    # Face selector indicators along bottom (circles only, zero <ellipse>)
    dot_y = h - 22
    dot_x0 = 22
    for f in machine.faces:
        cx = dot_x0 + f.index * 92
        active = f.index == machine.active_index
        fill = esc(f.accent_hex) if active else "#1E293B"
        stroke = esc(f.accent_hex)
        parts.append(f'<circle cx="{cx}" cy="{dot_y}" r="5" fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>')
        parts.append(
            f'<text x="{cx + 10}" y="{dot_y + 4}" fill="{PALETTE_TEXT if active else PALETTE_MUTED}" font-family="monospace" font-size="10">{f.index}:{esc((f.badge or f.label)[:8])}</text>'
        )

    if radial_open:
        cx = w - 82
        cy = h // 2 + 8
        r_out = 56
        r_in = 20
        k = machine.face_count
        for i, f in enumerate(machine.faces):
            a0 = -math.pi / 2.0 - math.pi / k + i * (2.0 * math.pi / k)
            a1 = a0 + (2.0 * math.pi / k)
            x0o, y0o = cx + r_out * math.cos(a0), cy + r_out * math.sin(a0)
            x1o, y1o = cx + r_out * math.cos(a1), cy + r_out * math.sin(a1)
            x1i, y1i = cx + r_in * math.cos(a1), cy + r_in * math.sin(a1)
            x0i, y0i = cx + r_in * math.cos(a0), cy + r_in * math.sin(a0)
            large = 1 if (a1 - a0) > math.pi else 0
            d = (
                f"M {x0o:.1f} {y0o:.1f} "
                f"A {r_out} {r_out} 0 {large} 1 {x1o:.1f} {y1o:.1f} "
                f"L {x1i:.1f} {y1i:.1f} "
                f"A {r_in} {r_in} 0 {large} 0 {x0i:.1f} {y0i:.1f} Z"
            )
            hi = i == hover_sector or i == machine.active_index
            wfill = esc(f.accent_hex) if hi else "#1E293B"
            wop = "0.85" if i == hover_sector else ("0.45" if i == machine.active_index else "0.75")
            parts.append(f'<path d="{d}" fill="{wfill}" fill-opacity="{wop}" stroke="{PALETTE_BG}" stroke-width="1.5"/>')
            amid = 0.5 * (a0 + a1)
            tx = cx + 0.5 * (r_in + r_out) * math.cos(amid)
            ty = cy + 0.5 * (r_in + r_out) * math.sin(amid) + 4
            parts.append(
                f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="middle" fill="#FFFFFF" font-family="monospace" font-size="10" font-weight="bold">{i}</text>'
            )
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r_in}" fill="{PALETTE_BG}" stroke="{PALETTE_MUTED}" stroke-width="1"/>')
        parts.append(f'<text x="{cx}" y="{cy + 3}" text-anchor="middle" fill="{PALETTE_MUTED}" font-family="monospace" font-size="8">ROOT</text>')

    parts.append("</svg>")
    return "\n".join(parts)


def _draw_sprite_emblem(cr: Any, cx: float, cy: float, r: float, sprite_kind: str, rgb: tuple[float, float, float]) -> None:
    """Draw a crisp monochrome/accent vector token emblem inside a circular medallion."""
    cr.save()
    cr.new_path()
    cr.arc(cx, cy, r, 0.0, 2.0 * math.pi)
    cr.set_source_rgba(rgb[0], rgb[1], rgb[2], 0.16)
    cr.fill_preserve()
    cr.set_source_rgb(*rgb)
    cr.set_line_width(1.8)
    cr.stroke()

    cr.set_source_rgb(*rgb)
    cr.set_line_width(1.6)
    if sprite_kind == "human":
        # Stylized humanoid silhouette (head circle + shoulders arc)
        cr.new_path()
        cr.arc(cx, cy - r * 0.26, r * 0.24, 0.0, 2.0 * math.pi)
        cr.stroke()
        cr.new_path()
        cr.arc(cx, cy + r * 0.52, r * 0.44, math.pi * 1.15, math.pi * 1.85)
        cr.stroke()
    elif sprite_kind == "werebear":
        # Stylized bear crest (rounded ears + angular snout + claw bars)
        cr.new_path()
        cr.arc(cx - r * 0.38, cy - r * 0.36, r * 0.17, 0.0, 2.0 * math.pi)
        cr.stroke()
        cr.new_path()
        cr.arc(cx + r * 0.38, cy - r * 0.36, r * 0.17, 0.0, 2.0 * math.pi)
        cr.stroke()
        cr.new_path()
        cr.arc(cx, cy + r * 0.04, r * 0.44, 0.0, 2.0 * math.pi)
        cr.stroke()
        cr.new_path()
        cr.move_to(cx - r * 0.16, cy + r * 0.14)
        cr.line_to(cx, cy + r * 0.30)
        cr.line_to(cx + r * 0.16, cy + r * 0.14)
        cr.stroke()
    elif sprite_kind == "telemetry":
        # 3-bar token gauge
        for idx, frac in enumerate((0.45, 0.85, 0.62)):
            bx = cx - r * 0.42 + idx * r * 0.32
            bh = r * 0.9 * frac
            cr.rectangle(bx, cy + r * 0.42 - bh, r * 0.20, bh)
            cr.fill()
    elif sprite_kind == "geometry":
        # Simplex triangle
        cr.move_to(cx, cy - r * 0.48)
        cr.line_to(cx + r * 0.46, cy + r * 0.38)
        cr.line_to(cx - r * 0.46, cy + r * 0.38)
        cr.close_path()
        cr.stroke()
    elif sprite_kind == "sha384":
        # Hash chain interlocking squares
        cr.rectangle(cx - r * 0.42, cy - r * 0.22, r * 0.46, r * 0.46)
        cr.stroke()
        cr.rectangle(cx - r * 0.04, cy - r * 0.04, r * 0.46, r * 0.46)
        cr.stroke()
    else:
        # Discordance split diamond
        cr.move_to(cx, cy - r * 0.46)
        cr.line_to(cx + r * 0.46, cy)
        cr.line_to(cx, cy + r * 0.46)
        cr.line_to(cx - r * 0.46, cy)
        cr.close_path()
        cr.stroke()
        cr.move_to(cx, cy - r * 0.46)
        cr.line_to(cx, cy + r * 0.46)
        cr.stroke()
    cr.restore()


def radial_geometry_for_canvas(width: float, height: float) -> tuple[float, float, float, float]:
    """Return `(cx, cy, r_inner, r_outer)` for the radial menu centered in the right zone."""
    w = max(160.0, float(width))
    h = max(96.0, float(height))
    r_outer = max(34.0, min(62.0, min(w * 0.22, h * 0.38)))
    r_inner = max(14.0, r_outer * 0.36)
    cx = w - r_outer - 16.0
    cy = h * 0.54
    return (cx, cy, r_inner, r_outer)


def render_token_flip_cairo(
    cr: Any,
    width: float,
    height: float,
    machine: TokenFlipMachine,
    *,
    radial_open: bool = False,
    hover_sector: int = -1,
    font_scale: float = 1.0,
    theme: Mapping[str, Any] | None = None,
) -> None:
    """Render the interactive Token Flip card and optional polar Radial Menu in Cairo."""
    w = max(180.0, float(width))
    h = max(96.0, float(height))
    fs = max(0.75, min(1.5, float(font_scale)))
    face = machine.active_face
    rgb = _hex_to_rgb(face.accent_hex)
    bg_rgb = _hex_to_rgb(str((theme or {}).get("bg") or PALETTE_BG))
    card_rgb = _hex_to_rgb(str((theme or {}).get("card") or PALETTE_CARD))

    # Background + card border
    cr.set_source_rgb(*bg_rgb)
    cr.rectangle(0, 0, w, h)
    cr.fill()

    pad = 6.0
    cr.set_source_rgb(*card_rgb)
    cr.rectangle(pad, pad, w - 2 * pad, h - 2 * pad)
    cr.fill()

    cr.set_source_rgb(*rgb)
    cr.set_line_width(1.5)
    cr.rectangle(pad, pad, w - 2 * pad, h - 2 * pad)
    cr.stroke()

    # Header bar
    hdr_h = 24.0 * fs
    cr.set_source_rgb(0.067, 0.094, 0.153)
    cr.rectangle(pad + 1, pad + 1, w - 2 * pad - 2, hdr_h)
    cr.fill()

    cr.select_font_face("monospace", 0, 1)
    cr.set_font_size(10.5 * fs)
    cr.set_source_rgb(0.89, 0.91, 0.94)
    cr.move_to(pad + 8, pad + hdr_h * 0.72)
    cr.show_text(f"{machine.root.title[:34]}")

    state_tag = f"S_{machine.step_count}={machine.active_index}/{machine.face_count - 1} [{face.badge or face.label}]"
    ext = cr.text_extents(state_tag)
    cr.set_source_rgb(*rgb)
    cr.move_to(max(pad + 120, w - pad - 8 - ext.width), pad + hdr_h * 0.72)
    cr.show_text(state_tag)

    # Left medallion emblem
    emblem_r = min(24.0, max(15.0, (h - hdr_h - 36.0) * 0.34))
    emblem_cx = pad + 12.0 + emblem_r
    emblem_cy = pad + hdr_h + 12.0 + emblem_r
    _draw_sprite_emblem(cr, emblem_cx, emblem_cy, emblem_r, face.sprite_kind, rgb)

    # Active face heading + body lines
    tx = emblem_cx + emblem_r + 12.0
    max_text_w = max(80.0, (w - tx - (142.0 if radial_open else 14.0)))
    max_chars = max(18, int(max_text_w / (5.8 * fs)))

    cr.select_font_face("monospace", 0, 1)
    cr.set_font_size(11.0 * fs)
    cr.set_source_rgb(*rgb)
    cr.move_to(tx, pad + hdr_h + 16.0 * fs)
    title_line = f"{face.label} - {face.subtitle}" if face.subtitle else face.label
    cr.show_text(title_line[:max_chars])

    cr.select_font_face("monospace", 0, 0)
    cr.set_font_size(9.5 * fs)
    cr.set_source_rgb(0.84, 0.88, 0.93)
    ly = pad + hdr_h + 32.0 * fs
    line_h = 13.5 * fs
    for line in face.body_lines:
        if ly > h - pad - 24.0:
            break
        cr.move_to(tx, ly)
        cr.show_text(line[:max_chars])
        ly += line_h

    # Bottom face pills + interaction hint
    foot_y = h - pad - 8.0
    cr.set_font_size(9.0 * fs)
    px = pad + 10.0
    for f in machine.faces:
        frgb = _hex_to_rgb(f.accent_hex)
        active = f.index == machine.active_index
        cr.new_path()
        cr.arc(px + 4.0, foot_y - 3.5, 4.0, 0.0, 2.0 * math.pi)
        if active:
            cr.set_source_rgb(*frgb)
            cr.fill()
        else:
            cr.set_source_rgb(*frgb)
            cr.set_line_width(1.1)
            cr.stroke()
        cr.set_source_rgb(0.92, 0.95, 0.98) if active else cr.set_source_rgb(0.58, 0.64, 0.72)
        lbl = f"{f.index}:{f.badge or f.label[:6]}"
        cr.move_to(px + 11.0, foot_y)
        cr.show_text(lbl)
        px += cr.text_extents(lbl).width + 20.0

    hint = "L-Click: Cycle | R-Click: Radial"
    hext = cr.text_extents(hint)
    if px + hext.width + 12.0 < w - pad:
        cr.set_source_rgb(0.58, 0.64, 0.72)
        cr.move_to(w - pad - 8.0 - hext.width, foot_y)
        cr.show_text(hint)

    # Polar Radial Menu overlay
    if radial_open:
        cx, cy, r_in, r_out = radial_geometry_for_canvas(w, h)
        k = machine.face_count
        cr.save()
        for i, f in enumerate(machine.faces):
            a0 = -math.pi / 2.0 - math.pi / k + i * (2.0 * math.pi / k)
            a1 = a0 + (2.0 * math.pi / k)
            frgb = _hex_to_rgb(f.accent_hex)
            cr.new_path()
            cr.arc(cx, cy, r_out, a0, a1)
            cr.arc_negative(cx, cy, r_in, a1, a0)
            cr.close_path()
            if i == hover_sector:
                cr.set_source_rgba(frgb[0], frgb[1], frgb[2], 0.92)
            elif i == machine.active_index:
                cr.set_source_rgba(frgb[0], frgb[1], frgb[2], 0.55)
            else:
                cr.set_source_rgba(0.11, 0.15, 0.24, 0.90)
            cr.fill_preserve()
            cr.set_source_rgb(*bg_rgb)
            cr.set_line_width(1.6)
            cr.stroke()

            amid = 0.5 * (a0 + a1)
            rmid = 0.5 * (r_in + r_out)
            lx = cx + rmid * math.cos(amid)
            ly_txt = cy + rmid * math.sin(amid)
            tag = f"{i}"
            cr.select_font_face("monospace", 0, 1)
            cr.set_font_size(10.0 * fs)
            te = cr.text_extents(tag)
            cr.set_source_rgb(1.0, 1.0, 1.0)
            cr.move_to(lx - te.width / 2.0, ly_txt + te.height / 2.0)
            cr.show_text(tag)

        # Center dead-zone cancel button
        cr.new_path()
        cr.arc(cx, cy, r_in, 0.0, 2.0 * math.pi)
        cr.set_source_rgb(*bg_rgb)
        cr.fill_preserve()
        cr.set_source_rgb(0.58, 0.64, 0.72)
        cr.set_line_width(1.2)
        cr.stroke()
        cr.select_font_face("monospace", 0, 1)
        cr.set_font_size(7.5 * fs)
        ce = cr.text_extents("ROOT")
        cr.set_source_rgb(0.75, 0.80, 0.88)
        cr.move_to(cx - ce.width / 2.0, cy + ce.height / 2.0)
        cr.show_text("ROOT")
        cr.restore()


try:
    import gi

    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, Gtk

    class TokenFlipCanvas(Gtk.DrawingArea):
        """Interactive PyCairo Token Flip widget (Left-Click cycle + Right-Click Radial Menu)."""

        def __init__(
            self,
            machine: TokenFlipMachine | None = None,
            *,
            on_face_changed: Callable[[TokenFlipMachine, TokenFace], None] | None = None,
        ) -> None:
            super().__init__()
            self.machine: TokenFlipMachine = machine or build_actor_demo_token()
            self.on_face_changed = on_face_changed
            self.radial_open: bool = False
            self.hover_sector: int = -1
            self.font_scale: float = 1.0
            self.theme: dict[str, Any] | None = None
            self.set_size_request(260, 126)
            self.set_can_focus(True)
            self.add_events(
                Gdk.EventMask.BUTTON_PRESS_MASK
                | Gdk.EventMask.POINTER_MOTION_MASK
                | Gdk.EventMask.LEAVE_NOTIFY_MASK
                | Gdk.EventMask.KEY_PRESS_MASK
            )
            self.connect("draw", self._on_draw)
            self.connect("button-press-event", self._on_button_press)
            self.connect("motion-notify-event", self._on_motion)
            self.connect("leave-notify-event", self._on_leave)
            self.connect("key-press-event", self._on_key_press)

        def set_machine(self, machine: TokenFlipMachine) -> None:
            self.machine = machine
            self.radial_open = False
            self.hover_sector = -1
            self.queue_draw()

        def toggle_radial_menu(self) -> None:
            self.radial_open = not self.radial_open
            self.hover_sector = -1
            self.queue_draw()

        def _notify(self, face: TokenFace) -> None:
            self.queue_draw()
            if self.on_face_changed is not None:
                self.on_face_changed(self.machine, face)

        def _on_draw(self, widget: Any, cr: Any) -> bool:
            render_token_flip_cairo(
                cr,
                widget.get_allocated_width(),
                widget.get_allocated_height(),
                self.machine,
                radial_open=self.radial_open,
                hover_sector=self.hover_sector,
                font_scale=self.font_scale,
                theme=self.theme,
            )
            return False

        def _on_button_press(self, widget: Any, event: Any) -> bool:
            self.grab_focus()
            btn = int(getattr(event, "button", 1))
            if btn == 3:
                self.toggle_radial_menu()
                return True
            if btn == 1:
                if self.radial_open:
                    cx, cy, r_in, r_out = radial_geometry_for_canvas(
                        widget.get_allocated_width(),
                        widget.get_allocated_height(),
                    )
                    sec = self.machine.radial_hit(float(event.x) - cx, float(event.y) - cy, r_in, r_out)
                    self.radial_open = False
                    self.hover_sector = -1
                    face = self.machine.radial_select(sec) if sec >= 0 else self.machine.noop()
                    self._notify(face)
                    return True
                face = self.machine.left_click()
                self._notify(face)
                return True
            return False

        def _on_motion(self, widget: Any, event: Any) -> bool:
            if not self.radial_open:
                return False
            cx, cy, r_in, r_out = radial_geometry_for_canvas(
                widget.get_allocated_width(),
                widget.get_allocated_height(),
            )
            sec = self.machine.radial_hit(float(event.x) - cx, float(event.y) - cy, r_in, r_out)
            if sec != self.hover_sector:
                self.hover_sector = sec
                self.queue_draw()
            return False

        def _on_leave(self, _widget: Any, _event: Any) -> bool:
            if self.hover_sector != -1:
                self.hover_sector = -1
                self.queue_draw()
            return False

        def _on_key_press(self, _widget: Any, event: Any) -> bool:
            keyval = int(getattr(event, "keyval", 0))
            if keyval == Gdk.KEY_space:
                self.radial_open = False
                self._notify(self.machine.left_click())
                return True
            if keyval == Gdk.KEY_Escape:
                if self.radial_open:
                    self.radial_open = False
                    self.hover_sector = -1
                    self._notify(self.machine.noop())
                    return True
                return False
            if Gdk.KEY_1 <= keyval <= Gdk.KEY_9:
                idx = keyval - Gdk.KEY_1
                self.radial_open = False
                self.hover_sector = -1
                self._notify(self.machine.radial_select(idx))
                return True
            return False

except Exception:  # pragma: no cover - headless environments without GTK3
    TokenFlipCanvas = None  # type: ignore[assignment,misc]
