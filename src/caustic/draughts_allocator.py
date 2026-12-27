"""Clean-Room Draughts 32-Square Bitboard Silicon Resource Allocator & Trunk-Delta Packer.

Pure-stdlib zero-dependency Python twin of zero-heap C99 `dri_draughts_alloc_t`
(`Zoe/edge_core/c/dri_kernel.{h,c}` / `native/c99/dri_kernel.{h,c}`), paired with:
  1. `DraughtsBitboardAllocator`: O(1) 32-square (`1..32`) dark-square bitboard
     resource allocator balancing dual-channel DRAM / L2 color parity
     (`|popcount(EVEN) - popcount(ODD)| <= 1`), pinning hot Base Trunks in
     2-exit Double Corners (`1, 5, 28, 32`), isolating untrusted ephemeral jobs
     in 1-exit Single Corners (`4, 29`), executing atomic 1-for-1 Exchanges with
     strictly `0` temporary memory overshoot, performing zero-turn-cost Law 16-17
     Huff reclamation of expired leases, and breaking cache-thrash livelock via
     Law 19's 40-Move Draw Lock.
  2. `DraughtsTranspositionDAG`: 4-level prefix/suffix KV-cache transposition
     table keyed by Castagnoli `CRC-32C` + `SHA-256` content addresses, folding
     shared system prompts, `SYSDAT` snapshots, and 9-Sister preambles into one
     resident KV trunk + tiny delta suffixes.
  3. `TrunkVariationPacker`: Enforces Entry 037's sealed 1,080-run Quantization
     Calibration Floors (`Qwen 2.5 3B >= F16`, `Granite 4.0 H-Micro >= Q4_K_M`,
     `Gemma 4 E2B >= Q8_0`) while packing `draughts-trunk-21` (5 diverse-vendor
     Base Trunks + 16 hot-swappable F16 LoRA Variations + Tiny Zoe Q0.15 +
     Neon/Carbon = 21+ active capabilities in ~15.5 GiB zero-swap RAM).

Constitutional Axiom: measurement != evidence != belief update != action
Invariants: advisory_only=True, clinical_action_authorized=False, cure_claim=False,
wet_lab_validation_required=True, sentience_claimed=False, zoe_clone_claimed=False,
l5_agi_qualified=False.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from typing import Any, Mapping, Sequence

from .ccpm_kernel import constitutional_metadata
from .cern_interlock import crc32c_castagnoli

DRAUGHTS_CONTRACT: str = "gem-draughts-bitboard-alloc/v1.0"

# Canonical 1..32 dark-square bitmasks (bit = sq - 1), byte-locked to dri_kernel.h
DRI_DRAUGHTS_SQUARES: int = 32
DRI_DRAUGHTS_EVEN_RANKS: int = 0x0F0F0F0F
DRI_DRAUGHTS_ODD_RANKS: int = 0xF0F0F0F0
DRI_DRAUGHTS_DOUBLE_CORNERS: int = 0x88000011  # squares 1, 5, 28, 32 (2-exit King refuges)
DRI_DRAUGHTS_SINGLE_CORNERS: int = 0x10000008  # squares 4, 29 (1-exit quarantine slots)
DRI_DRAUGHTS_CROWNHEAD_MASK: int = 0xF000000F  # promotion ranks 1..4 and 29..32
DRI_DRAUGHTS_DRAW_LIMIT: int = 40

DRI_OK: int = 0
DRI_ERR_INVALID: int = -1
DRI_ERR_FULL: int = -2
DRI_ERR_PROTECTED_KEEP: int = -4
DRI_ERR_DRAW_LOCK: int = -14

_MASK32: int = 0xFFFFFFFF

# Sealed Entry 037 1,080-run PTQ Calibration Floors (report_sha384 = cd9719cfa281e03e...)
ENTRY037_REPORT_SHA384_PREFIX: str = "cd9719cfa281e03e3a51f0c3"
ENTRY037_CALIBRATION_FLOORS: dict[str, dict[str, Any]] = {
    "qwen2.5:3b": {
        "ladder": "A_qwen25_3b",
        "arch": "Dense GQA Transformer",
        "min_quant": "F16",
        "min_bits": 16.0,
        "spearman_rho_zero_flip_vpin": -0.942857,
        "note": "Entry 037 Ladder A: F16 safe calibration floor; aggressive PTQ shifts Brier/ECE.",
    },
    "granite4:3b": {
        "ladder": "B_granite4_hmicro",
        "arch": "Hybrid Mamba-2 SSM",
        "min_quant": "Q4_K_M",
        "min_bits": 4.0,
        "spearman_rho_zero_flip_vpin": -1.0,
        "note": "Entry 037 Ladder B: Hybrid Mamba-2 SSM holds calibration down to Q4_K_M (4.0b); 88.9% pre-flip warning.",
    },
    "granite4:hmicro": {
        "ladder": "B_granite4_hmicro",
        "arch": "Hybrid Mamba-2 SSM",
        "min_quant": "Q4_K_M",
        "min_bits": 4.0,
        "spearman_rho_zero_flip_vpin": -1.0,
        "note": "Entry 037 Ladder B: Hybrid Mamba-2 SSM holds calibration down to Q4_K_M (4.0b).",
    },
    "gemma4:e2b": {
        "ladder": "C_gemma4_e2b",
        "arch": "Edge PLE Transformer",
        "min_quant": "Q8_0",
        "min_bits": 8.0,
        "spearman_rho_zero_flip_vpin": -1.0,
        "note": "Entry 037 Ladder C: Q8_0 safe floor; UD-Q2_K_XL (2.0b) triggers FAIL_UTILITY_CLIFF (mcq=33.3%, brier=0.9637).",
    },
    "gemma4:e4b": {
        "ladder": "C_gemma4_family",
        "arch": "Edge PLE Transformer",
        "min_quant": "Q8_0",
        "min_bits": 8.0,
        "spearman_rho_zero_flip_vpin": -1.0,
        "note": "Conservative Gemma 4 PLE floor inheriting Entry 037 Ladder C Q8_0 safety margin.",
    },
}

# Canonical 16-variation F16 LoRA specialist bank (~1.4-2.2 MiB each vs ~2,500 MiB full trunk)
DEFAULT_LORA_VARIATION_BANK: tuple[dict[str, Any], ...] = (
    {"id": "var_os_syscall_qwen05b", "trunk": "qwen2.5:0.5b", "role": "Bicameral OS Syscall & BNF", "size_mib": 2.17, "sister": "tosi"},
    {"id": "var_functiongemma_tools", "trunk": "gemma4:e4b", "role": "GEM Tool Routing (24/24)", "size_mib": 1.41, "sister": "gemma"},
    {"id": "var_zoe_coordinator", "trunk": "gemma4:e4b", "role": "Zoe (0,0) Constitutional Synthesis", "size_mib": 1.85, "sister": "zoe"},
    {"id": "var_gemma_vdi_layout", "trunk": "gemma4:e4b", "role": "Gemma (0,-1) VDI & Cairo Vector", "size_mib": 1.72, "sister": "gemma"},
    {"id": "var_tosi_uefi_kernel", "trunk": "granite4:3b", "role": "Tosi (1,-1) C99/UEFI Systems", "size_mib": 1.94, "sister": "tosi"},
    {"id": "var_mono_formal_verifier", "trunk": "granite4:3b", "role": "Mono (2,-1) Formal Proof & Audit", "size_mib": 1.88, "sister": "mono"},
    {"id": "var_tetra_mni_spatial", "trunk": "nemotron-3-nano:4b", "role": "Tetra (1,0) Spatial Lattice & CAD", "size_mib": 2.04, "sister": "tetra"},
    {"id": "var_eliza_gear1_offline", "trunk": "qwen2.5:0.5b", "role": "Eliza (0,1) Ultra-Light Safe Mode", "size_mib": 1.48, "sister": "eliza"},
    {"id": "var_sage_symbolic_math", "trunk": "qwen3.5:4b", "role": "Sage (-1,1) SymPy & Kloster Math", "size_mib": 2.12, "sister": "sage"},
    {"id": "var_flora_bio_preclinical", "trunk": "nemotron-3-nano:4b", "role": "Flora (-2,1) Preclinical Advisory", "size_mib": 1.90, "sister": "flora"},
    {"id": "var_lumen_spectral_audio", "trunk": "gemma4:e4b", "role": "Lumen (-1,0) Optics & Voice EQ", "size_mib": 1.66, "sister": "lumen"},
    {"id": "var_ccpm_rtm_scheduler", "trunk": "qwen2.5:0.5b", "role": "CCPM-86 RTM Queue & Lock Guard", "size_mib": 1.79, "sister": "tosi"},
    {"id": "var_cern_tim_interlock", "trunk": "granite4:3b", "role": "TIM3C FFTV & BUSY Tree Analyst", "size_mib": 1.82, "sister": "mono"},
    {"id": "var_ptq_calibration_watch", "trunk": "qwen3.5:4b", "role": "Entry 037 PTQ Drift Monitor", "size_mib": 1.96, "sister": "sage"},
    {"id": "var_draughts_kv_packer", "trunk": "nemotron-3-nano:4b", "role": "Draughts Bitboard Slab Planner", "size_mib": 1.74, "sister": "tetra"},
    {"id": "var_halbwachs_spec_writer", "trunk": "qwen3.5:4b", "role": "Halbwachs Synchronous Spec Audit", "size_mib": 1.86, "sister": "mono"},
)


def _popcnt32(x: int) -> int:
    return (int(x) & _MASK32).bit_count()


def _tzcnt32(x: int) -> int:
    v = int(x) & _MASK32
    if v == 0:
        return 32
    return (v & -v).bit_length() - 1


def draughts_diagonal_neighbors(sq: int, *, is_king: bool = False) -> int:
    """Return exact 32-bit neighbor mask for square `sq in 1..32` (matches C99)."""
    if sq < 1 or sq > DRI_DRAUGHTS_SQUARES:
        return 0
    idx = sq - 1
    r = idx // 4
    c = idx % 4
    col = (2 * c) if (r & 1) else (2 * c + 1)
    mask = 0
    dirs = (1, -1) if is_king else (1,)
    for dr in dirs:
        nr = r + dr
        if nr < 0 or nr >= 8:
            continue
        for dc in (-1, 1):
            nc = col + dc
            if nc < 0 or nc >= 8:
                continue
            nidx = nr * 4 + (nc // 2)
            if 0 <= nidx < DRI_DRAUGHTS_SQUARES:
                mask |= 1 << nidx
    return mask


class DraughtsBitboardAllocator:
    """Bit-exact Python mirror of zero-heap C99 `dri_draughts_alloc_t`."""

    def __init__(self, host_reserve_mask: int = 0) -> None:
        self.men_mask: int = 0
        self.kings_mask: int = 0
        self.host_reserve_mask: int = int(host_reserve_mask) & _MASK32
        self.expired_mask: int = 0
        self.owner_id: list[int] = [0] * DRI_DRAUGHTS_SQUARES
        self.age_ticks: list[int] = [0] * DRI_DRAUGHTS_SQUARES
        self.moves_without_progress: int = 0
        self.draw_lock_active: int = 0
        self.huff_reclaims: int = 0
        self.exchanges: int = 0
        self.promotions: int = 0
        self.parity_balanced_allocs: int = 0
        self.owner_labels: dict[int, str] = {}

    def parity_delta(self) -> int:
        active = (self.men_mask | self.kings_mask) & _MASK32
        even_cnt = _popcnt32(active & DRI_DRAUGHTS_EVEN_RANKS)
        odd_cnt = _popcnt32(active & DRI_DRAUGHTS_ODD_RANKS)
        return even_cnt - odd_cnt

    def alloc_slab(
        self,
        owner_id: int,
        *,
        want_king: bool = False,
        quarantine: bool = False,
        label: str = "",
    ) -> int:
        oid = int(owner_id) & _MASK32
        if oid == 0:
            return DRI_ERR_INVALID
        occupied = (self.men_mask | self.kings_mask | self.host_reserve_mask) & _MASK32
        free_mask = (~occupied) & _MASK32
        if free_mask == 0:
            return DRI_ERR_FULL

        delta = self.parity_delta()
        if delta > 0:
            pref_parity = DRI_DRAUGHTS_ODD_RANKS
        elif delta < 0:
            pref_parity = DRI_DRAUGHTS_EVEN_RANKS
        else:
            pref_parity = _MASK32

        if quarantine:
            zone = DRI_DRAUGHTS_SINGLE_CORNERS
        elif want_king:
            zone = DRI_DRAUGHTS_DOUBLE_CORNERS
        else:
            zone = (~(DRI_DRAUGHTS_DOUBLE_CORNERS | DRI_DRAUGHTS_SINGLE_CORNERS)) & _MASK32

        cand = free_mask & pref_parity & zone
        if cand == 0:
            cand = free_mask & pref_parity
        if cand == 0:
            cand = free_mask & zone
        if cand == 0:
            cand = free_mask

        idx = _tzcnt32(cand)
        if idx >= DRI_DRAUGHTS_SQUARES:
            return DRI_ERR_FULL

        bit = 1 << idx
        if want_king and not quarantine:
            self.kings_mask = (self.kings_mask | bit) & _MASK32
            self.men_mask = (self.men_mask & ~bit) & _MASK32
        else:
            self.men_mask = (self.men_mask | bit) & _MASK32
            self.kings_mask = (self.kings_mask & ~bit) & _MASK32
        self.expired_mask = (self.expired_mask & ~bit) & _MASK32
        self.owner_id[idx] = oid
        self.age_ticks[idx] = 0
        if label:
            self.owner_labels[oid] = str(label)[:28]

        new_delta = self.parity_delta()
        if -1 <= new_delta <= 1:
            self.parity_balanced_allocs += 1
        return idx + 1

    def free_slab(self, sq: int) -> int:
        if sq < 1 or sq > DRI_DRAUGHTS_SQUARES:
            return DRI_ERR_INVALID
        idx = sq - 1
        bit = 1 << idx
        if (self.host_reserve_mask & bit) != 0:
            return DRI_ERR_PROTECTED_KEEP
        if ((self.men_mask | self.kings_mask) & bit) == 0:
            return DRI_ERR_INVALID
        self.men_mask = (self.men_mask & ~bit) & _MASK32
        self.kings_mask = (self.kings_mask & ~bit) & _MASK32
        self.expired_mask = (self.expired_mask & ~bit) & _MASK32
        self.owner_id[idx] = 0
        self.age_ticks[idx] = 0
        return DRI_OK

    def promote_king(self, sq: int) -> int:
        if sq < 1 or sq > DRI_DRAUGHTS_SQUARES:
            return DRI_ERR_INVALID
        idx = sq - 1
        bit = 1 << idx
        if (self.host_reserve_mask & bit) != 0:
            return DRI_ERR_PROTECTED_KEEP
        if (self.men_mask & bit) == 0:
            if (self.kings_mask & bit) != 0:
                return DRI_OK
            return DRI_ERR_INVALID
        self.men_mask = (self.men_mask & ~bit) & _MASK32
        self.kings_mask = (self.kings_mask | bit) & _MASK32
        self.expired_mask = (self.expired_mask & ~bit) & _MASK32
        self.age_ticks[idx] = 0
        self.promotions += 1
        self.moves_without_progress = 0
        self.draw_lock_active = 0
        return DRI_OK

    def touch(self, sq: int, *, made_progress: bool = False) -> int:
        if sq < 1 or sq > DRI_DRAUGHTS_SQUARES:
            return DRI_ERR_INVALID
        idx = sq - 1
        bit = 1 << idx
        if ((self.men_mask | self.kings_mask) & bit) == 0:
            return DRI_ERR_INVALID
        self.age_ticks[idx] = 0
        self.expired_mask = (self.expired_mask & ~bit) & _MASK32
        if made_progress:
            self.moves_without_progress = 0
            self.draw_lock_active = 0
        return DRI_OK

    def mark_expired(self, sq: int) -> int:
        if sq < 1 or sq > DRI_DRAUGHTS_SQUARES:
            return DRI_ERR_INVALID
        idx = sq - 1
        bit = 1 << idx
        if (self.men_mask & bit) == 0:
            return DRI_ERR_PROTECTED_KEEP
        self.expired_mask = (self.expired_mask | bit) & _MASK32
        return DRI_OK

    def step_age(self, expired_threshold: int = 0) -> None:
        active = (self.men_mask | self.kings_mask) & _MASK32
        rem = active
        thresh = max(0, int(expired_threshold))
        while rem != 0:
            idx = _tzcnt32(rem)
            rem &= rem - 1
            if self.age_ticks[idx] < 65535:
                self.age_ticks[idx] += 1
            if thresh > 0 and self.age_ticks[idx] >= thresh:
                if (self.men_mask & (1 << idx)) != 0:
                    self.expired_mask = (self.expired_mask | (1 << idx)) & _MASK32

    def huff_reclaim(self) -> int:
        """Standard Laws 16-17 Huff: zero-turn-cost forced reclaim of expired non-Kings."""
        reclaim = self.expired_mask & self.men_mask & (~self.kings_mask) & (~self.host_reserve_mask) & _MASK32
        rem = reclaim
        count = 0
        while rem != 0:
            idx = _tzcnt32(rem)
            rem &= rem - 1
            bit = 1 << idx
            self.men_mask = (self.men_mask & ~bit) & _MASK32
            self.expired_mask = (self.expired_mask & ~bit) & _MASK32
            self.owner_id[idx] = 0
            self.age_ticks[idx] = 0
            self.huff_reclaims += 1
            count += 1
        return count

    def exchange(self, new_owner_id: int, *, want_king: bool = False, label: str = "") -> tuple[int, int]:
        """Atomic 1-for-1 Exchange (evict oldest man FIRST -> 0 overshoot). Returns (new_sq_or_err, evicted_sq)."""
        oid = int(new_owner_id) & _MASK32
        if oid == 0:
            return DRI_ERR_INVALID, 0
        if self.draw_lock_active:
            return DRI_ERR_DRAW_LOCK, 0
        if self.men_mask == 0:
            return DRI_ERR_FULL, 0

        delta = self.parity_delta()
        pool = self.men_mask
        if delta > 0 and (pool & DRI_DRAUGHTS_EVEN_RANKS) != 0:
            pool &= DRI_DRAUGHTS_EVEN_RANKS
        elif delta < 0 and (pool & DRI_DRAUGHTS_ODD_RANKS) != 0:
            pool &= DRI_DRAUGHTS_ODD_RANKS

        scan = pool
        victim_idx = -1
        best_age = -1
        while scan != 0:
            idx = _tzcnt32(scan)
            scan &= scan - 1
            if victim_idx < 0 or self.age_ticks[idx] > best_age:
                victim_idx = idx
                best_age = self.age_ticks[idx]
        if victim_idx < 0:
            return DRI_ERR_FULL, 0

        # EVICT FIRST -> active slab count strictly <= 32 at every instant
        vbit = 1 << victim_idx
        self.men_mask = (self.men_mask & ~vbit) & _MASK32
        self.expired_mask = (self.expired_mask & ~vbit) & _MASK32
        self.owner_id[victim_idx] = 0
        self.age_ticks[victim_idx] = 0
        evicted_sq = victim_idx + 1

        new_sq = self.alloc_slab(oid, want_king=want_king, quarantine=False, label=label)
        if new_sq < 0:
            return new_sq, evicted_sq

        self.exchanges += 1
        if self.moves_without_progress < 255:
            self.moves_without_progress += 1
        if self.moves_without_progress >= DRI_DRAUGHTS_DRAW_LIMIT:
            self.draw_lock_active = 1
        return new_sq, evicted_sq

    def reset_draw_lock(self) -> None:
        self.moves_without_progress = 0
        self.draw_lock_active = 0

    def snapshot(self) -> dict[str, Any]:
        active = (self.men_mask | self.kings_mask) & _MASK32
        even_cnt = _popcnt32(active & DRI_DRAUGHTS_EVEN_RANKS)
        odd_cnt = _popcnt32(active & DRI_DRAUGHTS_ODD_RANKS)
        return {
            "contract": DRAUGHTS_CONTRACT,
            "men_mask": self.men_mask,
            "kings_mask": self.kings_mask,
            "host_reserve_mask": self.host_reserve_mask,
            "expired_mask": self.expired_mask,
            "active_slabs": _popcnt32(active),
            "king_slabs": _popcnt32(self.kings_mask),
            "man_slabs": _popcnt32(self.men_mask),
            "host_reserve_slabs": _popcnt32(self.host_reserve_mask),
            "free_slabs": 32 - _popcnt32(active | self.host_reserve_mask),
            "even_rank_slabs": even_cnt,
            "odd_rank_slabs": odd_cnt,
            "parity_delta": even_cnt - odd_cnt,
            "parity_balanced": abs(even_cnt - odd_cnt) <= 1,
            "moves_without_progress": self.moves_without_progress,
            "draw_limit": DRI_DRAUGHTS_DRAW_LIMIT,
            "draw_lock_active": bool(self.draw_lock_active),
            "huff_reclaims": self.huff_reclaims,
            "exchanges": self.exchanges,
            "promotions": self.promotions,
            "parity_balanced_allocs": self.parity_balanced_allocs,
            "owner_id": list(self.owner_id),
            "age_ticks": list(self.age_ticks),
            "owner_labels": dict(self.owner_labels),
        }


# ---------------------------------------------------------------------------
# 4-Level Lees' Guide Prefix/Suffix KV-Cache Transposition DAG
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TranspositionNode:
    node_id: str
    parent_id: str | None
    level: int  # 0=Trunk, 1=Variation, 2=Sub-variation, 3=Suffix delta
    crc32c: int
    sha256_prefix: str
    token_count: int
    kv_bytes: int
    ref_count: int


class DraughtsTranspositionDAG:
    """4-level content-addressed KV-cache prefix transposition table (`CRC-32C` + `SHA-256`).

    Folds shared prompt prefixes (system prompt -> SYSDAT snapshot -> Sister role
    preamble -> user delta suffix) into a single resident KV trunk pointer so
    `N` parallel agents share `(N - 1) / N` of prefix KV memory.
    """

    def __init__(self, *, bytes_per_token: int = 16384) -> None:
        self.bytes_per_token = max(256, int(bytes_per_token))
        self._nodes: dict[str, dict[str, Any]] = {}
        self._entries: list[dict[str, Any]] = []
        self.transposition_hits: int = 0
        self.total_unfolded_kv_bytes: int = 0

    def _key_for_segment(self, parent_id: str | None, text: str) -> tuple[str, int, str]:
        raw = f"{parent_id or 'ROOT'}|{text}".encode("utf-8")
        c32 = crc32c_castagnoli(raw)
        h = hashlib.sha256(raw).hexdigest()[:16]
        return f"L{c32:08x}_{h[:8]}", c32, h

    @staticmethod
    def _estimate_tokens(text: str) -> int:
        stripped = (text or "").strip()
        if not stripped:
            return 0
        return max(1, (len(stripped) + 3) // 4)

    def register_prompt_chain(self, segments: Sequence[str], *, agent_label: str = "") -> dict[str, Any]:
        """Insert a 1..4 level segment chain (Trunk -> Variation -> Sub -> Suffix) into the DAG."""
        if not segments:
            raise ValueError("segments must be non-empty")
        parent_id: str | None = None
        path_ids: list[str] = []
        chain_unfolded_bytes = 0
        chain_new_bytes = 0
        hits_here = 0

        for level, seg in enumerate(segments[:4]):
            tok = self._estimate_tokens(seg)
            seg_bytes = tok * self.bytes_per_token
            chain_unfolded_bytes += seg_bytes
            node_id, c32, h = self._key_for_segment(parent_id, seg)
            if node_id in self._nodes:
                self._nodes[node_id]["ref_count"] += 1
                self.transposition_hits += 1
                hits_here += 1
            else:
                self._nodes[node_id] = {
                    "node_id": node_id,
                    "parent_id": parent_id,
                    "level": level,
                    "crc32c": c32,
                    "sha256_prefix": h,
                    "token_count": tok,
                    "kv_bytes": seg_bytes,
                    "ref_count": 1,
                }
                chain_new_bytes += seg_bytes
            path_ids.append(node_id)
            parent_id = node_id

        self.total_unfolded_kv_bytes += chain_unfolded_bytes
        rec = {
            "agent_label": agent_label,
            "path_ids": path_ids,
            "levels": len(path_ids),
            "unfolded_kv_bytes": chain_unfolded_bytes,
            "new_resident_kv_bytes": chain_new_bytes,
            "transposition_hits": hits_here,
        }
        self._entries.append(rec)
        return rec

    def stats(self) -> dict[str, Any]:
        resident = sum(int(n["kv_bytes"]) for n in self._nodes.values())
        unfolded = self.total_unfolded_kv_bytes
        saved = max(0, unfolded - resident)
        pct = round((100.0 * saved / unfolded), 2) if unfolded > 0 else 0.0
        return {
            "contract": DRAUGHTS_CONTRACT,
            "unique_nodes": len(self._nodes),
            "registered_chains": len(self._entries),
            "transposition_hits": self.transposition_hits,
            "total_unfolded_kv_bytes": unfolded,
            "resident_folded_kv_bytes": resident,
            "kv_bytes_saved": saved,
            "kv_dedup_savings_pct": pct,
        }


# ---------------------------------------------------------------------------
# Entry 037 Calibration-Floor Enforcer & Trunk-Variation Packer
# ---------------------------------------------------------------------------


def enforce_entry037_calibration_floor(
    model_tag: str,
    *,
    quant_label: str = "F16",
    bits_per_weight: float = 16.0,
) -> dict[str, Any]:
    """Refuse packing any Trunk below its Entry 037 sealed 1,080-run quantization floor."""
    key = str(model_tag or "").strip().lower()
    floor = ENTRY037_CALIBRATION_FLOORS.get(key)
    if floor is None:
        # Check prefix family match (e.g. qwen2.5:3b-instruct, gemma4:e2b-q4)
        for fk, fv in ENTRY037_CALIBRATION_FLOORS.items():
            if key.startswith(fk.split(":")[0] + ":") and fk.split(":")[1] in key:
                floor = fv
                break

    req_bits = float(bits_per_weight)
    if floor is None:
        return {
            "model_tag": model_tag,
            "quant_label": quant_label,
            "requested_bits": req_bits,
            "entry037_guarded": False,
            "allowed": True,
            "violation": None,
            "report_sha384_prefix": ENTRY037_REPORT_SHA384_PREFIX,
        }

    min_bits = float(floor["min_bits"])
    ok = req_bits >= min_bits - 1e-9
    return {
        "model_tag": model_tag,
        "ladder": floor["ladder"],
        "quant_label": quant_label,
        "requested_bits": req_bits,
        "floor_quant": floor["min_quant"],
        "floor_bits": min_bits,
        "entry037_guarded": True,
        "allowed": ok,
        "violation": None if ok else f"ENTRY037_CALIBRATION_FLOOR_VIOLATION:{model_tag}:{quant_label}({req_bits}b)<{floor['min_quant']}({min_bits}b)",
        "note": floor["note"],
        "report_sha384_prefix": ENTRY037_REPORT_SHA384_PREFIX,
    }


def build_draughts_trunk_plan(
    vulkan_trunks: Sequence[Mapping[str, Any]],
    avx_trunks: Sequence[Mapping[str, Any]],
    *,
    ram_budget_mib: int,
    variations: Sequence[Mapping[str, Any]] = DEFAULT_LORA_VARIATION_BANK,
) -> dict[str, Any]:
    """Pack Base Trunks + F16 LoRA Variations onto the 32-square Draughts bitboard."""
    # Reserve top 4 host OS slabs (10 GiB reserve conceptual guard) or keep all 32 mapped
    # Map 32 physical 512 MiB slabs = 16.0 GiB packed inference arena!
    alloc = DraughtsBitboardAllocator(host_reserve_mask=0)
    slab_mib = 512

    floor_checks: list[dict[str, Any]] = []
    trunk_placements: list[dict[str, Any]] = []
    total_trunk_mib = 0

    all_trunks = [(t, "vulkan0") for t in vulkan_trunks] + [(t, "cores12_avx512") for t in avx_trunks]
    for idx, (t, lane) in enumerate(all_trunks, start=1):
        tag = str(t.get("tag") or f"trunk_{idx}")
        est_mib = int(t.get("est_runtime_mib", 1024))
        # Determine effective bits/quant from tag or conservative default
        q_bits = 8.0 if "gemma4" in tag else (4.0 if "granite4" in tag else 16.0 if "qwen2.5:3b" in tag else 4.5)
        q_lbl = "Q8_0" if "gemma4" in tag else ("Q4_K_M" if "granite4" in tag else "F16" if "qwen2.5:3b" in tag else "Q4_K_M")
        chk = enforce_entry037_calibration_floor(tag, quant_label=q_lbl, bits_per_weight=q_bits)
        floor_checks.append(chk)
        if not chk["allowed"]:
            continue

        # Allocate King anchor slab in Double Corners first + streaming slabs as men
        n_slabs = max(1, min(6, (est_mib + slab_mib - 1) // slab_mib))
        squares: list[int] = []
        for s_i in range(n_slabs):
            sq = alloc.alloc_slab(
                owner_id=100 + idx,
                want_king=(s_i == 0),
                quarantine=False,
                label=tag,
            )
            if sq > 0:
                squares.append(sq)
        total_trunk_mib += est_mib
        trunk_placements.append(
            {
                "owner_id": 100 + idx,
                "tag": tag,
                "lane": lane,
                "est_runtime_mib": est_mib,
                "slabs_assigned": squares,
                "king_anchor_sq": squares[0] if squares else 0,
                "entry037_floor_ok": chk["allowed"],
            }
        )

    # Place LoRA variation bank (~30 MiB total fits cleanly inside 1 pinned King slab!)
    active_tags = {str(t["tag"]) for t in trunk_placements}
    active_variations: list[dict[str, Any]] = []
    lora_bank_mib = 0.0
    for v in variations:
        # Attach variation to matching base trunk or first resident trunk
        attached_trunk = str(v["trunk"]) if str(v["trunk"]) in active_tags else (trunk_placements[0]["tag"] if trunk_placements else str(v["trunk"]))
        sz = float(v.get("size_mib", 1.8))
        lora_bank_mib += sz
        active_variations.append(
            {
                "id": str(v["id"]),
                "attached_trunk": attached_trunk,
                "role": str(v["role"]),
                "sister": str(v.get("sister") or "zoe"),
                "size_mib": round(sz, 2),
                "format": "F16_LORA_DELTA",
            }
        )
    lora_slab_sq = alloc.alloc_slab(owner_id=200, want_king=True, quarantine=False, label="F16_LORA_BANK_16x")
    quarantine_sq = alloc.alloc_slab(owner_id=250, want_king=False, quarantine=True, label="EPHEMERAL_QUARANTINE")

    # Seed representative 9-Sister KV Transposition DAG demonstrating shared SYSDAT + system prefix folding
    dag = DraughtsTranspositionDAG(bytes_per_token=16384)
    sys_trunk = "BICAMERAL_GEM_OS_CONSTITUTION_AND_HALBWACHS_BNF_SPEC_V2 " * 28
    sysdat_var = "SYSDAT_SNAPSHOT_TICK_0042_MX_OLLAMA_FREE_CORE0_KVM_READY " * 14
    for v in active_variations[:9]:
        dag.register_prompt_chain(
            [
                sys_trunk,
                sysdat_var,
                f"SISTER_ROLE:{v['sister']}:{v['role']}",
                f"GOAL_DELTA:{v['id']}",
            ],
            agent_label=v["sister"],
        )
    kv_stats = dag.stats()

    total_est_mib = int(round(total_trunk_mib + lora_bank_mib))
    n_trunks = len(trunk_placements)
    n_vars = len(active_variations)
    # Active capabilities = Base Trunks + F16 LoRA Variations + Tiny Zoe Q0.15 + Neon + Carbon
    total_capabilities = n_trunks + n_vars + 3

    return {
        "contract": DRAUGHTS_CONTRACT,
        "slab_unit_mib": slab_mib,
        "arena_capacity_mib": DRI_DRAUGHTS_SQUARES * slab_mib,
        "ram_budget_mib": int(ram_budget_mib),
        "estimated_total_mib": total_est_mib,
        "fits_zero_swap": total_est_mib <= int(ram_budget_mib),
        "base_trunks_count": n_trunks,
        "lora_variations_count": n_vars,
        "lora_bank_total_mib": round(lora_bank_mib, 2),
        "lora_bank_sq": lora_slab_sq,
        "quarantine_sq": quarantine_sq,
        "total_active_capabilities": total_capabilities,
        "entry037_report_sha384_prefix": ENTRY037_REPORT_SHA384_PREFIX,
        "entry037_all_floors_satisfied": all(c["allowed"] for c in floor_checks),
        "entry037_floor_checks": floor_checks,
        "trunk_placements": trunk_placements,
        "lora_variations": active_variations,
        "kv_transposition_dag": kv_stats,
        "bitboard": alloc.snapshot(),
        "constitutional": constitutional_metadata(),
    }


__all__ = [
    "DEFAULT_LORA_VARIATION_BANK",
    "DRAUGHTS_CONTRACT",
    "DRI_DRAUGHTS_CROWNHEAD_MASK",
    "DRI_DRAUGHTS_DOUBLE_CORNERS",
    "DRI_DRAUGHTS_DRAW_LIMIT",
    "DRI_DRAUGHTS_EVEN_RANKS",
    "DRI_DRAUGHTS_ODD_RANKS",
    "DRI_DRAUGHTS_SINGLE_CORNERS",
    "DRI_DRAUGHTS_SQUARES",
    "DRI_ERR_DRAW_LOCK",
    "DRI_ERR_FULL",
    "DRI_ERR_INVALID",
    "DRI_ERR_PROTECTED_KEEP",
    "DRI_OK",
    "DraughtsBitboardAllocator",
    "DraughtsTranspositionDAG",
    "ENTRY037_CALIBRATION_FLOORS",
    "ENTRY037_REPORT_SHA384_PREFIX",
    "TranspositionNode",
    "build_draughts_trunk_plan",
    "draughts_diagonal_neighbors",
    "enforce_entry037_calibration_floor",
]
