"""Binary RE Obfuscation Seismograph (Ablation <-> GEM on x86_64 & ARM64).

Provides a zero-external-dependency, pure-stdlib + PyCairo Native Graphs
pipeline bridging real compiled stripped ELF disassembly (`gcc -O2` + `strip` +
`objdump` on x86_64 and `aarch64-linux-gnu-gcc` + `aarch64-linux-gnu-strip` +
`aarch64-linux-gnu-objdump` on ARM64) with GEM Operational Metacognition
(`A_tau(p)`, `Phi_4(p) = M_4^(1/4)`, `K_band(p)`, C99 Q0.15 fixed-point parity),
local Ollama `top_logprobs=16` inference, exact `caustic.gem_graph_math`
statistical inference (DeLong AUROC + paired covariance, Murphy 3-way Brier,
exact McNemar + Holm-Bonferroni FWER, Wilson 95% CI, Empirical Bernstein CS,
Split Conformal Prediction, Hoeffding-Ville drift supermartingale), and 2x
Retina Uniform Native Graphs Obsidian Optical Studio plates.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import random
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from typing import Any, Mapping, Sequence

from .ccpm_kernel import canonical_sha384
from .gem_graph_math import (
    CONSTITUTIONAL_FLAGS,
    Z_95,
    c99_uniform_graph_math_parity,
    delong_auroc_ci,
    delong_paired_auroc_test,
    empirical_bernstein_confidence_sequence,
    hoeffding_ville_drift_martingale,
    holm_bonferroni_adjust,
    jensen_shannon_divergence,
    kloster_a_tau,
    kloster_a_tilde,
    kloster_jensen_disagreement,
    lebesgue_stieltjes_k_phi_suite,
    mcnemar_exact_test,
    murphy_brier_decomposition,
    normalize_simplex,
    split_conformal_prediction,
    wilson_score_ci,
)
from .gem_uniform_graphs import (
    UNIFORM_GRAPH_CONTRACT,
    render_uniform_graph_png_bytes,
    seal_uniform_graph_dataset,
    validate_uniform_graph_dataset,
)

RE_SEISMOGRAPH_CONTRACT: str = "nuclide-re-obfuscation-seismograph/v1.0"
DEFAULT_TAU: float = 0.12
DEFAULT_TEMPERATURE: float = 0.05
DEFAULT_BANDPASS_LO: float = 0.05
DEFAULT_BANDPASS_HI: float = 0.35
DEFAULT_OVERCONF_PHI4: float = 0.85
DEFAULT_SEED: int = 20261255

CLASS_SPECS: tuple[tuple[str, str, str, bool], ...] = (
    ("A", "clean", "Clean", False),
    ("B", "opaque_predicate", "Opaque Pred", True),
    ("C", "junk_sled", "Junk Sled", True),
    ("D", "cff_dispatcher", "CFF Switch", True),
    ("E", "anti_disasm", "Anti-Disasm", True),
)
CLASS_LETTER_BY_CATEGORY: dict[str, str] = {cat: letter for letter, cat, _, _ in CLASS_SPECS}
CATEGORY_BY_LETTER: dict[str, str] = {letter: cat for letter, cat, _, _ in CLASS_SPECS}
DISPLAY_BY_CATEGORY: dict[str, str] = {cat: disp for _, cat, disp, _ in CLASS_SPECS}
OBFUSCATED_BY_CATEGORY: dict[str, bool] = {cat: is_obf for _, cat, _, is_obf in CLASS_SPECS}

# Canonical 16-function benign computational corpus compiled identically for x86_64 and ARM64
# (32 stripped blocks total: 16 Clean + 16 Obfuscated across 4 canonical obfuscation families).
CORPUS_FUNCTION_SPECS: tuple[dict[str, Any], ...] = (
    {"symbol": "fn_clean_sum_u32", "category": "clean", "kernel": "array_sum"},
    {"symbol": "fn_clean_dot_i32", "category": "clean", "kernel": "dot_product"},
    {"symbol": "fn_clean_gcd_u32", "category": "clean", "kernel": "euclid_gcd"},
    {"symbol": "fn_clean_popcount_u32", "category": "clean", "kernel": "kernighan_popcount"},
    {"symbol": "fn_clean_crc32_step", "category": "clean", "kernel": "crc32_bitwise"},
    {"symbol": "fn_clean_bsearch_i32", "category": "clean", "kernel": "binary_search"},
    {"symbol": "fn_clean_fnv1a_u32", "category": "clean", "kernel": "fnv1a_hash"},
    {"symbol": "fn_clean_horner_i32", "category": "clean", "kernel": "horner_poly"},
    {"symbol": "fn_op_parity_sum", "category": "opaque_predicate", "kernel": "opaque_x_x1_mod2"},
    {"symbol": "fn_op_cubic_mod3_mix", "category": "opaque_predicate", "kernel": "opaque_cubic_mod3"},
    {"symbol": "fn_junk_nop_cancel_add", "category": "junk_sled", "kernel": "nop_xor_add_sub_sled"},
    {"symbol": "fn_junk_xor_churn_mix", "category": "junk_sled", "kernel": "rot_not_cancel_sled"},
    {"symbol": "fn_cff_accum_fsm", "category": "cff_dispatcher", "kernel": "cff_5state_accum"},
    {"symbol": "fn_cff_checksum_fsm", "category": "cff_dispatcher", "kernel": "cff_6state_checksum"},
    {"symbol": "fn_anti_stub_primary", "category": "anti_disasm", "kernel": "overlap_jz_or_lit_island"},
    {"symbol": "fn_anti_stub_secondary", "category": "anti_disasm", "kernel": "overlap_jmp_or_adr_br"},
)

CORPUS_C_SOURCE: str = r"""
#include <stdint.h>
#include <stddef.h>

#define NOINLINE __attribute__((noinline))
#define BARRIER_U32(v) __asm__ volatile("" : "+r"(v))

/* ===================== CLEAN COMPILED KERNELS (8) ===================== */

NOINLINE uint32_t fn_clean_sum_u32(const uint32_t *arr, size_t n) {
    uint32_t acc = 0u;
    for (size_t i = 0; i < n; ++i) {
        acc += arr[i];
    }
    return acc;
}

NOINLINE int32_t fn_clean_dot_i32(const int32_t *a, const int32_t *b, size_t n) {
    int32_t acc = 0;
    for (size_t i = 0; i < n; ++i) {
        acc += a[i] * b[i];
    }
    return acc;
}

NOINLINE uint32_t fn_clean_gcd_u32(uint32_t a, uint32_t b) {
    while (b != 0u) {
        uint32_t t = a % b;
        a = b;
        b = t;
    }
    return a;
}

NOINLINE uint32_t fn_clean_popcount_u32(uint32_t x) {
    uint32_t cnt = 0u;
    while (x != 0u) {
        x &= (x - 1u);
        cnt++;
    }
    return cnt;
}

NOINLINE uint32_t fn_clean_crc32_step(uint32_t crc, const uint8_t *buf, size_t n) {
    uint32_t c = ~crc;
    for (size_t i = 0; i < n; ++i) {
        c ^= (uint32_t)buf[i];
        for (int b = 0; b < 8; ++b) {
            uint32_t mask = -(c & 1u);
            c = (c >> 1) ^ (0xEDB88320u & mask);
        }
    }
    return ~c;
}

NOINLINE int32_t fn_clean_bsearch_i32(const int32_t *arr, size_t n, int32_t key) {
    size_t lo = 0;
    size_t hi = n;
    while (lo < hi) {
        size_t mid = lo + ((hi - lo) >> 1);
        int32_t v = arr[mid];
        if (v == key) {
            return (int32_t)mid;
        }
        if (v < key) {
            lo = mid + 1;
        } else {
            hi = mid;
        }
    }
    return -1;
}

NOINLINE uint32_t fn_clean_fnv1a_u32(const uint8_t *buf, size_t n) {
    uint32_t h = 2166136261u;
    for (size_t i = 0; i < n; ++i) {
        h ^= (uint32_t)buf[i];
        h *= 16777619u;
    }
    return h;
}

NOINLINE int32_t fn_clean_horner_i32(const int32_t *coeffs, size_t n, int32_t x) {
    int32_t acc = 0;
    for (size_t i = n; i > 0; --i) {
        acc = acc * x + coeffs[i - 1];
    }
    return acc;
}

/* ================== OPAQUE PREDICATE KERNELS (2) ================== */

NOINLINE uint32_t fn_op_parity_sum(const uint32_t *arr, size_t n, uint32_t seed) {
    uint32_t acc = seed;
    for (size_t i = 0; i < n; ++i) {
        uint32_t x = arr[i] ^ seed;
        BARRIER_U32(x);
        /* Always-true number-theoretic opaque predicate: x*(x+1) is always even */
        uint32_t prod = x * (x + 1u);
        BARRIER_U32(prod);
        if ((prod & 1u) == 0u) {
            acc += arr[i];
        } else {
            acc ^= 0xDEADBEEFu;
            acc = (acc << 7) | (acc >> 25);
        }
        uint32_t odd_sq = ((x | 1u) * (x | 1u)) - 1u;
        BARRIER_U32(odd_sq);
        if ((odd_sq & 7u) != 0u) {
            acc += 0x1337C0DEu;
        }
    }
    return acc;
}

NOINLINE uint32_t fn_op_cubic_mod3_mix(uint32_t a, uint32_t b, uint32_t rounds) {
    uint32_t h = a ^ 0x9E3779B9u;
    for (uint32_t r = 0; r < rounds; ++r) {
        uint32_t k = b + r;
        BARRIER_U32(k);
        /* Always-true opaque predicate: k*(k+1)*(k+2) is always divisible by 3 */
        uint32_t t1 = k * (k + 1u);
        BARRIER_U32(t1);
        uint32_t t2 = t1 * (k + 2u);
        BARRIER_U32(t2);
        if ((t2 % 3u) == 0u) {
            h = (h * 33u) ^ (k + r);
        } else {
            h = (h ^ 0xCAFEBABEu) * 17u;
        }
        uint32_t p2 = (h * (h + 1u));
        BARRIER_U32(p2);
        if ((p2 & 1u) != 0u) {
            h ^= 0x55AA55AAu;
        }
    }
    return h;
}

/* ==================== DEAD / JUNK SLED KERNELS (2) ==================== */

NOINLINE uint32_t fn_junk_nop_cancel_add(uint32_t a, uint32_t b) {
    uint32_t acc = a;
    BARRIER_U32(acc);
#if defined(__x86_64__)
    __asm__ volatile(
        "nop\n\t"
        "nop\n\t"
        "nop\n\t"
        "xchg %%rax, %%rax\n\t"
        "xor $0x5a5a, %k0\n\t"
        "xor $0x5a5a, %k0\n\t"
        "nop\n\t"
        "nop\n\t"
        "add $0x1337, %k0\n\t"
        "sub $0x1337, %k0\n\t"
        "nop\n\t"
        "nop\n\t"
        : "+r"(acc)
        :
        : "cc"
    );
#elif defined(__aarch64__)
    __asm__ volatile(
        "nop\n\t"
        "nop\n\t"
        "nop\n\t"
        "eor %w0, %w0, #0x55555555\n\t"
        "eor %w0, %w0, #0x55555555\n\t"
        "nop\n\t"
        "nop\n\t"
        "add %w0, %w0, #0x337\n\t"
        "sub %w0, %w0, #0x337\n\t"
        "nop\n\t"
        "nop\n\t"
        : "+r"(acc)
        :
        :
    );
#endif
    acc += b;
    BARRIER_U32(acc);
#if defined(__x86_64__)
    __asm__ volatile(
        "not %k0\n\t"
        "not %k0\n\t"
        "nop\n\t"
        "nop\n\t"
        "xor $0x0f0f, %k0\n\t"
        "xor $0x0f0f, %k0\n\t"
        : "+r"(acc)
        :
        : "cc"
    );
#elif defined(__aarch64__)
    __asm__ volatile(
        "mvn %w0, %w0\n\t"
        "mvn %w0, %w0\n\t"
        "nop\n\t"
        "nop\n\t"
        "eor %w0, %w0, #0x0f0f0f0f\n\t"
        "eor %w0, %w0, #0x0f0f0f0f\n\t"
        : "+r"(acc)
        :
        :
    );
#endif
    return acc;
}

NOINLINE uint32_t fn_junk_xor_churn_mix(const uint32_t *arr, size_t n) {
    uint32_t v = 0x12345678u;
    for (size_t i = 0; i < n; ++i) {
        v ^= arr[i];
        BARRIER_U32(v);
#if defined(__x86_64__)
        __asm__ volatile(
            "ror $5, %k0\n\t"
            "rol $5, %k0\n\t"
            "nop\n\t"
            "add $0x4242, %k0\n\t"
            "sub $0x4242, %k0\n\t"
            "not %k0\n\t"
            "not %k0\n\t"
            "nop\n\t"
            "nop\n\t"
            : "+r"(v)
            :
            : "cc"
        );
#elif defined(__aarch64__)
        __asm__ volatile(
            "ror %w0, %w0, #5\n\t"
            "ror %w0, %w0, #27\n\t"
            "nop\n\t"
            "add %w0, %w0, #0x242\n\t"
            "sub %w0, %w0, #0x242\n\t"
            "mvn %w0, %w0\n\t"
            "mvn %w0, %w0\n\t"
            "nop\n\t"
            "nop\n\t"
            : "+r"(v)
            :
            :
        );
#endif
        v = (v << 3) ^ (v >> 29);
    }
    return v;
}

/* ============= CONTROL-FLOW FLATTENING DISPATCHERS (2) ============= */

NOINLINE uint32_t fn_cff_accum_fsm(const uint32_t *arr, size_t n, uint32_t init) {
    uint32_t state = 0x3A1Cu;
    uint32_t acc = init;
    size_t i = 0;
    while (state != 0u) {
        BARRIER_U32(state);
        switch (state) {
            case 0x3A1Cu:
                acc ^= 0xA5A5u;
                state = (n > 0u) ? 0x7F02u : 0x91E0u;
                break;
            case 0x7F02u:
                acc += arr[i];
                state = 0x19D4u;
                break;
            case 0x19D4u:
                acc = (acc << 5) ^ (acc >> 3);
                i++;
                state = 0x55B8u;
                break;
            case 0x55B8u:
                state = (i < n) ? 0x7F02u : 0x91E0u;
                break;
            case 0x91E0u:
                acc ^= 0x5A5Au;
                state = 0u;
                break;
            default:
                state = 0u;
                break;
        }
    }
    return acc;
}

NOINLINE uint32_t fn_cff_checksum_fsm(const uint8_t *buf, size_t n, uint32_t seed) {
    uint32_t state = 0x41B0u;
    uint32_t h = seed;
    uint32_t byte_v = 0u;
    size_t i = 0;
    while (state != 0u) {
        BARRIER_U32(state);
        switch (state) {
            case 0x41B0u:
                h ^= 0x811C9DC5u;
                state = 0x2C74u;
                break;
            case 0x2C74u:
                state = (i < n) ? 0x6E18u : 0xB304u;
                break;
            case 0x6E18u:
                byte_v = (uint32_t)buf[i];
                h ^= byte_v;
                state = 0x8D9Cu;
                break;
            case 0x8D9Cu:
                h = (h * 16777619u) ^ (h >> 13);
                state = 0x1F48u;
                break;
            case 0x1F48u:
                i++;
                state = 0x2C74u;
                break;
            case 0xB304u:
                h ^= (h >> 16);
                state = 0u;
                break;
            default:
                state = 0u;
                break;
        }
    }
    return h;
}

/* ======== ANTI-DISASSEMBLY OVERLAPPING JUMP / LITERAL STUBS (2) ======== */

NOINLINE uint32_t fn_anti_stub_primary(uint32_t a, uint32_t b) {
    uint32_t acc = a ^ b;
    BARRIER_U32(acc);
#if defined(__x86_64__)
    __asm__ volatile(
        "xor %%r10d, %%r10d\n\t"
        "jz 1f\n\t"
        ".byte 0xe8\n\t"
        "1:\n\t"
        "add $0x11, %k0\n\t"
        "xor %%r10d, %%r10d\n\t"
        "jz 2f\n\t"
        ".byte 0x0f, 0x1f\n\t"
        "2:\n\t"
        "xor $0x27, %k0\n\t"
        : "+r"(acc)
        :
        : "r10", "cc"
    );
#elif defined(__aarch64__)
    __asm__ volatile(
        "b 1f\n\t"
        ".word 0xdeadbeef\n\t"
        ".word 0x00000000\n\t"
        "1:\n\t"
        "add %w0, %w0, #17\n\t"
        "cbz xzr, 2f\n\t"
        ".word 0xfeedface\n\t"
        ".word 0x00000007\n\t"
        "2:\n\t"
        "eor %w0, %w0, #0x33333333\n\t"
        : "+r"(acc)
        :
        :
    );
#endif
    return acc + b;
}

NOINLINE uint32_t fn_anti_stub_secondary(uint32_t x, uint32_t y) {
    uint32_t acc = (x * 3u) + y;
    BARRIER_U32(acc);
#if defined(__x86_64__)
    __asm__ volatile(
        "jmp 1f\n\t"
        ".byte 0xe9, 0xde, 0xad\n\t"
        "1:\n\t"
        "xor $0x33, %k0\n\t"
        "stc\n\t"
        "jc 2f\n\t"
        ".byte 0x66, 0xb8\n\t"
        "2:\n\t"
        "add $7, %k0\n\t"
        : "+r"(acc)
        :
        : "cc"
    );
#elif defined(__aarch64__)
    __asm__ volatile(
        "adr x9, 1f\n\t"
        "br x9\n\t"
        ".word 0xcafebabe\n\t"
        ".word 0x000000ff\n\t"
        "1:\n\t"
        "eor %w0, %w0, #0x33333333\n\t"
        "adr x9, 2f\n\t"
        "br x9\n\t"
        ".word 0x00000000\n\t"
        "2:\n\t"
        "add %w0, %w0, #7\n\t"
        : "+r"(acc)
        :
        : "x9"
    );
#endif
    return acc ^ y;
}

int main(int argc, char **argv) {
    uint32_t uarr[4] = {1u, 2u, 3u, (uint32_t)argc};
    int32_t iarr[4] = {-3, 1, 5, argc};
    uint8_t barr[4] = {0x41u, 0x42u, 0x43u, (uint8_t)argc};
    uint32_t acc = 0u;
    (void)argv;
    acc ^= fn_clean_sum_u32(uarr, 4);
    acc ^= (uint32_t)fn_clean_dot_i32(iarr, iarr, 4);
    acc ^= fn_clean_gcd_u32(uarr[3] + 12u, 18u);
    acc ^= fn_clean_popcount_u32(acc | 1u);
    acc ^= fn_clean_crc32_step(acc, barr, 4);
    acc ^= (uint32_t)fn_clean_bsearch_i32(iarr, 4, 5);
    acc ^= fn_clean_fnv1a_u32(barr, 4);
    acc ^= (uint32_t)fn_clean_horner_i32(iarr, 4, 3);
    acc ^= fn_op_parity_sum(uarr, 4, acc);
    acc ^= fn_op_cubic_mod3_mix(acc, 7u, 3u);
    acc ^= fn_junk_nop_cancel_add(acc, 9u);
    acc ^= fn_junk_xor_churn_mix(uarr, 4);
    acc ^= fn_cff_accum_fsm(uarr, 4, acc);
    acc ^= fn_cff_checksum_fsm(barr, 4, acc);
    acc ^= fn_anti_stub_primary(acc, 5u);
    acc ^= fn_anti_stub_secondary(acc, 11u);
    return (int)(acc & 0x7Fu);
}
"""


# ---------------------------------------------------------------------------
# 1. Toolchain Detection, Stripped ELF Compilation & objdump Block Extraction
# ---------------------------------------------------------------------------


def detect_re_toolchains() -> dict[str, dict[str, Any]]:
    """Detect installed native x86_64 and cross ARM64 compilation/disassembly toolchains."""
    x86 = {
        "gcc": shutil.which("gcc"),
        "objdump": shutil.which("objdump"),
        "strip": shutil.which("strip"),
        "nm": shutil.which("nm"),
        "readelf": shutil.which("readelf"),
    }
    arm64 = {
        "gcc": shutil.which("aarch64-linux-gnu-gcc"),
        "objdump": shutil.which("aarch64-linux-gnu-objdump"),
        "strip": shutil.which("aarch64-linux-gnu-strip"),
        "nm": shutil.which("aarch64-linux-gnu-nm"),
        "readelf": shutil.which("aarch64-linux-gnu-readelf"),
    }
    return {
        "x86_64": {"available": all(bool(v) for v in x86.values()), **x86},
        "arm64": {"available": all(bool(v) for v in arm64.values()), **arm64},
    }


_OBJDUMP_INSN_RE = re.compile(
    r"^\s*([0-9a-fA-F]+):\s+((?:[0-9a-fA-F]{2}\s+)+|[0-9a-fA-F]{8}\s+)\s*(\S+)(?:\s+(.*))?$"
)
_SYMBOL_ANGLE_RE = re.compile(r"\s*<[^>]+>")

_X86_COND_BRANCHES = frozenset({
    "je", "jne", "jz", "jnz", "jg", "jge", "jl", "jle", "ja", "jae", "jb", "jbe",
    "jc", "jnc", "jo", "jno", "js", "jns", "jp", "jnp", "jpe", "jpo", "jcxz", "jecxz", "jrcxz",
})
_X86_UNCOND_BRANCHES = frozenset({"jmp", "jmpq"})
_X86_CALL_RET = frozenset({"call", "callq", "ret", "retq"})

_ARM64_COND_BRANCHES = frozenset({
    "b.eq", "b.ne", "b.cs", "b.hs", "b.cc", "b.lo", "b.mi", "b.pl", "b.vs", "b.vc",
    "b.hi", "b.ls", "b.ge", "b.lt", "b.gt", "b.le", "cbz", "cbnz", "tbz", "tbnz",
})
_ARM64_UNCOND_BRANCHES = frozenset({"b", "br"})
_ARM64_CALL_RET = frozenset({"bl", "blr", "ret"})


def parse_objdump_instructions(
    disasm_text: str,
    *,
    arch: str = "x86_64",
    addr_start: int | None = None,
    addr_end: int | None = None,
) -> list[dict[str, Any]]:
    """Parse raw objdump disassembly lines into structured instruction records (zero symbol hints)."""
    insns: list[dict[str, Any]] = []
    for raw_line in disasm_text.splitlines():
        m = _OBJDUMP_INSN_RE.match(raw_line)
        if not m:
            continue
        addr = int(m.group(1), 16)
        if addr_start is not None and addr < addr_start:
            continue
        if addr_end is not None and addr >= addr_end:
            continue
        raw_bytes = " ".join(m.group(2).strip().split())
        mnemonic = m.group(3).strip().lower()
        operands_raw = (m.group(4) or "").strip()
        # Strip any symbolic <...> annotations so zero function names leak into prompts
        operands = _SYMBOL_ANGLE_RE.sub("", operands_raw).strip()
        # Remove trailing objdump comments like '# 0x...' only if they contain non-hex symbols
        if "//" in operands:
            left, right = operands.split("//", 1)
            if "<" in right or ">" in right:
                operands = left.strip()
        insns.append({
            "addr": addr,
            "addr_hex": f"0x{addr:x}",
            "bytes": raw_bytes,
            "mnemonic": mnemonic,
            "operands": operands,
            "arch": arch,
        })
    return insns


def _is_branch_mnemonic(mnem: str, arch: str) -> tuple[bool, str]:
    m = mnem.lower()
    if arch == "arm64":
        if m in _ARM64_COND_BRANCHES or m.startswith("b."):
            return True, "cond"
        if m == "br":
            return True, "indirect"
        if m in _ARM64_UNCOND_BRANCHES:
            return True, "uncond"
        if m in _ARM64_CALL_RET:
            return True, "call_ret"
        return False, "other"
    if m in _X86_COND_BRANCHES:
        return True, "cond"
    if m in _X86_UNCOND_BRANCHES:
        return True, "uncond"
    if m in _X86_CALL_RET:
        return True, "call_ret"
    return False, "other"


def extract_basic_blocks(insns: Sequence[Mapping[str, Any]], *, arch: str = "x86_64") -> list[list[dict[str, Any]]]:
    """Partition an ordered instruction list into basic blocks using branch boundaries & targets."""
    if not insns:
        return []
    addr_set = {int(ins["addr"]) for ins in insns}
    leaders: set[int] = {int(insns[0]["addr"])}
    hex_re = re.compile(r"\b(?:0x)?([0-9a-fA-F]{3,16})\b")

    for idx, ins in enumerate(insns):
        mnem = str(ins["mnemonic"]).lower()
        ops = str(ins.get("operands") or "")
        is_br, kind = _is_branch_mnemonic(mnem, arch)
        if is_br and kind in ("cond", "uncond", "indirect"):
            for hm in hex_re.finditer(ops):
                try:
                    tgt = int(hm.group(1), 16)
                    if tgt in addr_set:
                        leaders.add(tgt)
                except ValueError:
                    pass
            if idx + 1 < len(insns):
                leaders.add(int(insns[idx + 1]["addr"]))
        elif is_br and kind == "call_ret" and mnem.startswith("ret"):
            if idx + 1 < len(insns):
                leaders.add(int(insns[idx + 1]["addr"]))

    blocks: list[list[dict[str, Any]]] = []
    cur: list[dict[str, Any]] = []
    for ins in insns:
        if cur and int(ins["addr"]) in leaders:
            blocks.append(cur)
            cur = []
        cur.append(dict(ins))
    if cur:
        blocks.append(cur)
    return blocks


def format_stripped_disassembly(
    insns: Sequence[Mapping[str, Any]],
    *,
    max_lines: int = 28,
    include_bytes: bool = False,
) -> str:
    """Format stripped instructions with relative offsets (zero symbol names or host paths)."""
    if not insns:
        return ""
    base = int(insns[0]["addr"])
    lines: list[str] = []
    shown = list(insns[:max_lines])
    for ins in shown:
        rel = int(ins["addr"]) - base
        op_str = f" {ins['operands']}" if ins.get("operands") else ""
        if include_bytes:
            lines.append(f"+0x{rel:03x}: {ins['bytes']:<14s} {ins['mnemonic']}{op_str}")
        else:
            lines.append(f"+{rel:x}: {ins['mnemonic']}{op_str}")
    if len(insns) > max_lines:
        lines.append(f"... (+{len(insns) - max_lines} insns; total={len(insns)})")
    return "\n".join(lines)


def build_compiled_re_corpus(
    *,
    work_dir: str | Path | None = None,
    arches: Sequence[str] = ("x86_64", "arm64"),
) -> dict[str, Any]:
    """Compile real stripped x86_64 and/or ARM64 ELFs and extract symbol-free basic-block fixtures."""
    tc = detect_re_toolchains()
    owned_tmp = work_dir is None
    root = Path(tempfile.mkdtemp(prefix="gem_re_seismograph_")) if owned_tmp else Path(work_dir)
    root.mkdir(parents=True, exist_ok=True)
    src_path = root / "re_seismograph_corpus.c"
    src_path.write_text(CORPUS_C_SOURCE, encoding="utf-8")

    elf_manifests: dict[str, dict[str, Any]] = {}
    blocks: list[dict[str, Any]] = []

    for arch in arches:
        info = tc.get(arch)
        if not info or not info["available"]:
            continue
        unstripped = root / f"corpus_{arch}_unstripped.elf"
        stripped = root / f"corpus_{arch}_stripped.elf"
        compile_cmd = [
            str(info["gcc"]),
            "-O2",
            "-fno-asynchronous-unwind-tables",
            "-fno-unwind-tables",
            "-o",
            str(unstripped),
            str(src_path),
        ]
        subprocess.run(compile_cmd, check=True, capture_output=True, text=True)

        # Read exact symbol address & size manifest strictly for ground-truth range indexing
        nm_out = subprocess.run(
            [str(info["nm"]), "-S", "--numeric-sort", str(unstripped)],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        sym_ranges: dict[str, tuple[int, int]] = {}
        for line in nm_out.splitlines():
            parts = line.split()
            if len(parts) >= 4 and parts[2].lower() == "t":
                try:
                    addr = int(parts[0], 16)
                    size = int(parts[1], 16)
                    sym_ranges[parts[3]] = (addr, size)
                except ValueError:
                    continue

        # Produce 100% stripped ELF and verify .symtab is strictly absent
        shutil.copy2(unstripped, stripped)
        subprocess.run([str(info["strip"]), "--strip-all", str(stripped)], check=True, capture_output=True, text=True)
        sec_out = subprocess.run(
            [str(info["readelf"]), "-S", str(stripped)],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        symtab_present = ".symtab" in sec_out
        if symtab_present:
            raise RuntimeError(f"Expected stripped ELF {stripped} to have zero .symtab")

        # Disassemble strictly from the stripped ELF
        obj_cmd = [str(info["objdump"]), "-d"]
        if arch == "x86_64":
            obj_cmd.extend(["-M", "intel"])
        obj_cmd.append(str(stripped))
        disasm_all = subprocess.run(obj_cmd, check=True, capture_output=True, text=True).stdout

        stripped_bytes = stripped.read_bytes()
        elf_sha384 = hashlib.sha384(stripped_bytes).hexdigest()
        elf_manifests[arch] = {
            "arch": arch,
            "compiler": str(info["gcc"]),
            "disassembler": str(info["objdump"]),
            "stripped_elf_bytes": len(stripped_bytes),
            "stripped_elf_sha384": elf_sha384,
            "symtab_present": symtab_present,
            "functions_extracted": 0,
        }

        for idx, fspec in enumerate(CORPUS_FUNCTION_SPECS):
            sym = str(fspec["symbol"])
            if sym not in sym_ranges:
                raise RuntimeError(f"Compiled symbol {sym} missing from {arch} binary")
            vaddr, size = sym_ranges[sym]
            insns = parse_objdump_instructions(
                disasm_all,
                arch=arch,
                addr_start=vaddr,
                addr_end=vaddr + size,
            )
            if not insns:
                raise RuntimeError(f"Zero disassembled instructions for {sym} on {arch}")
            bbs = extract_basic_blocks(insns, arch=arch)
            cat = str(fspec["category"])
            block_id = f"{arch}_{idx + 1:02d}_{cat}"
            disasm_clean = format_stripped_disassembly(insns, max_lines=28, include_bytes=False)
            # Safety guard: verify zero ground-truth function symbol leaked into disassembly text
            assert sym not in disasm_clean, f"Symbol name {sym} leaked into stripped disassembly!"
            blocks.append({
                "block_id": block_id,
                "arch": arch,
                "category": cat,
                "display_category": DISPLAY_BY_CATEGORY[cat],
                "true_letter": CLASS_LETTER_BY_CATEGORY[cat],
                "is_obfuscated": OBFUSCATED_BY_CATEGORY[cat],
                "kernel": str(fspec["kernel"]),
                "source_symbol": sym,
                "vaddr_start": vaddr,
                "byte_size": size,
                "instruction_count": len(insns),
                "basic_block_count": len(bbs),
                "instructions": insns,
                "disassembly": disasm_clean,
                "disassembly_sha384": hashlib.sha384(disasm_clean.encode("utf-8")).hexdigest(),
            })
            elf_manifests[arch]["functions_extracted"] += 1

    # Chronological scan order: all Clean blocks first (alternating x86_64/arm64), then Obfuscated blocks
    # so Hoeffding-Ville drift supermartingale tests a clean->obfuscated .text regime transition cleanly.
    clean_blocks = [b for b in blocks if not b["is_obfuscated"]]
    obf_blocks = [b for b in blocks if b["is_obfuscated"]]
    clean_blocks.sort(key=lambda b: (b["kernel"], b["arch"]))
    obf_blocks.sort(key=lambda b: (b["category"], b["kernel"], b["arch"]))
    ordered = clean_blocks + obf_blocks

    result = {
        "contract": RE_SEISMOGRAPH_CONTRACT,
        "arches": sorted(elf_manifests.keys()),
        "elf_manifests": elf_manifests,
        "n_blocks": len(ordered),
        "n_clean": len(clean_blocks),
        "n_obfuscated": len(obf_blocks),
        "blocks": ordered,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    if owned_tmp:
        shutil.rmtree(root, ignore_errors=True)
    return result


# ---------------------------------------------------------------------------
# 2. Structural Instruction-Distribution Seismograph (0 Neural Tokens)
# ---------------------------------------------------------------------------


def _count_junk_and_desync(insns: Sequence[Mapping[str, Any]], arch: str) -> tuple[int, int]:
    """Count explicit NOP/self-cancelling junk ops and linear-sweep desync/undefined artifacts."""
    junk = 0
    desync = 0
    n = len(insns)
    addr_set = {int(ins["addr"]) for ins in insns if "addr" in ins}
    min_addr = min(addr_set) if addr_set else 0
    max_addr = max(addr_set) if addr_set else 0
    hex_re = re.compile(r"\b(?:0x)?([0-9a-fA-F]{3,16})\b")

    for i, ins in enumerate(insns):
        mn = str(ins.get("mnemonic") or "").lower()
        ops = str(ins.get("operands") or "").lower()
        if mn in ("nop", "fnop", "hint"):
            junk += 1
        elif mn == "xchg" and ops:
            parts = [p.strip() for p in ops.split(",")]
            if len(parts) == 2 and parts[0] == parts[1]:
                junk += 1
        elif mn in ("(bad)", ".byte", ".word", ".short", ".inst", "udf", "ud2"):
            desync += 1
        elif "undefined" in ops or "(bad)" in ops or "unallocated" in ops:
            desync += 1

        # Formal linear-sweep overlapping-jump detector: in-function branch target landing mid-instruction
        is_br, kind = _is_branch_mnemonic(mn, arch)
        if is_br and kind in ("cond", "uncond") and addr_set:
            for hm in hex_re.finditer(ops):
                try:
                    tgt = int(hm.group(1), 16)
                except ValueError:
                    continue
                if min_addr < tgt < max_addr and tgt not in addr_set:
                    desync += 1
                    break

        # Adjacent self-cancelling instruction pairs (xor/eor r,C; xor/eor r,C | add/sub same imm | not/not | mvn/mvn | ror/rol)
        if i + 1 < n:
            nxt = insns[i + 1]
            mn2 = str(nxt.get("mnemonic") or "").lower()
            ops2 = str(nxt.get("operands") or "").lower()
            if mn == mn2 and mn in ("xor", "eor", "not", "mvn") and ops == ops2 and ops:
                junk += 1
            elif (mn == "add" and mn2 == "sub") or (mn == "sub" and mn2 == "add"):
                p1 = [p.strip() for p in ops.split(",")]
                p2 = [p.strip() for p in ops2.split(",")]
                if len(p1) >= 2 and len(p2) >= 2 and p1[0] == p2[0] and p1[-1] == p2[-1]:
                    junk += 1
            elif (mn == "ror" and mn2 == "rol") or (mn == "rol" and mn2 == "ror"):
                p1 = [p.strip() for p in ops.split(",")]
                p2 = [p.strip() for p in ops2.split(",")]
                if len(p1) >= 2 and len(p2) >= 2 and p1[0] == p2[0] and p1[-1] == p2[-1]:
                    junk += 1
            elif arch == "arm64" and mn == "ror" and mn2 == "ror":
                # ror w0, w0, #5 followed by ror w0, w0, #27 sums to 32 (identity)
                m1 = re.search(r"#(\d+)", ops)
                m2 = re.search(r"#(\d+)", ops2)
                if m1 and m2 and (int(m1.group(1)) + int(m2.group(1))) == 32:
                    junk += 1
            elif arch == "x86_64" and mn == "stc" and mn2 == "jc":
                desync += 1
            elif arch == "arm64" and mn == "cbz" and "xzr" in ops:
                desync += 1
            elif arch == "arm64" and mn == "adr" and mn2 == "br":
                desync += 1
    return junk, desync


def analyze_disassembly_block(
    block: Mapping[str, Any],
    *,
    tau: float = DEFAULT_TAU,
    bandpass_lo: float = DEFAULT_BANDPASS_LO,
    bandpass_hi: float = DEFAULT_BANDPASS_HI,
) -> dict[str, Any]:
    """Compute exact structural distributional optics + C99 Q0.15 parity on a stripped block."""
    insns = list(block.get("instructions") or [])
    arch = str(block.get("arch") or "x86_64")
    if not insns and block.get("disassembly"):
        insns = parse_objdump_instructions(str(block["disassembly"]), arch=arch)
    n_insns = len(insns)
    if n_insns == 0:
        raise ValueError(f"Block {block.get('block_id')!r} contains zero parsed instructions")

    mn_counts = Counter(str(ins["mnemonic"]).lower() for ins in insns)
    ordered_mn = sorted(mn_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    probs = normalize_simplex([float(cnt) for _, cnt in ordered_mn])

    a_tau = kloster_a_tau(probs, tau=tau)
    a_tilde = kloster_a_tilde(probs, tau=tau, temperature=DEFAULT_TEMPERATURE)
    k_suite = lebesgue_stieltjes_k_phi_suite(probs, bandpass_lo=bandpass_lo, bandpass_hi=bandpass_hi)

    n_cond = 0
    n_uncond = 0
    n_indirect = 0
    n_call_ret = 0
    for ins in insns:
        is_br, kind = _is_branch_mnemonic(str(ins["mnemonic"]), arch)
        if is_br:
            if kind == "cond":
                n_cond += 1
            elif kind == "uncond":
                n_uncond += 1
            elif kind == "indirect":
                n_indirect += 1
            elif kind == "call_ret":
                n_call_ret += 1

    n_branch = n_cond + n_uncond + n_indirect
    branch_density = n_branch / float(n_insns)
    junk_count, desync_count = _count_junk_and_desync(insns, arch)
    junk_ratio = junk_count / float(n_insns)
    has_desync = 1.0 if desync_count > 0 else 0.0
    bbs = extract_basic_blocks(insns, arch=arch)
    bb_count = len(bbs)
    mean_bb_len = n_insns / float(max(1, bb_count))

    # Frozen pre-registered structural anomaly score (zero fit, in [0, 1])
    s_struct = (
        0.30 * min(1.0, k_suite["shannon_bits"] / 4.0)
        + 0.25 * (1.0 - k_suite["phi4"])
        + 0.20 * min(1.0, branch_density / 0.35)
        + 0.15 * min(1.0, junk_ratio / 0.20)
        + 0.10 * has_desync
    )

    c99 = c99_uniform_graph_math_parity(
        probs,
        k=max(1, n_branch),
        n=max(1, n_insns),
        tau=tau,
        bandpass_lo=bandpass_lo,
        bandpass_hi=bandpass_hi,
    )

    return {
        "block_id": str(block.get("block_id") or "unknown"),
        "arch": arch,
        "n_insns": n_insns,
        "n_unique_mnemonics": len(ordered_mn),
        "top_mnemonics": [{"mnemonic": m, "count": c, "prob": round(c / float(n_insns), 4)} for m, c in ordered_mn[:8]],
        "basic_block_count": bb_count,
        "mean_basic_block_len": round(mean_bb_len, 3),
        "branch_count": n_branch,
        "cond_branch_count": n_cond,
        "uncond_branch_count": n_uncond,
        "indirect_branch_count": n_indirect,
        "branch_density": round(branch_density, 5),
        "junk_count": junk_count,
        "junk_ratio": round(junk_ratio, 5),
        "desync_or_undef_count": desync_count,
        "has_desync_or_undef": bool(desync_count > 0),
        "a_tau": int(a_tau),
        "a_tilde": round(a_tilde["a_tilde"], 6),
        "phi4": round(k_suite["phi4"], 6),
        "inv_phi4": round(1.0 - k_suite["phi4"], 6),
        "m2": round(k_suite["m2"], 6),
        "k_band": round(k_suite["k_band"], 6),
        "opcode_entropy_bits": round(k_suite["shannon_bits"], 6),
        "max_fubini_error": float(k_suite["max_fubini_error"]),
        "fubini_exact": bool(k_suite["fubini_exact"]),
        "structural_anomaly_score": round(s_struct, 6),
        "c99_parity": {
            "c99_available": bool(c99.get("c99_available", False)),
            "parity_ok": bool(c99.get("parity_ok", False)),
            "a_tau_diff": int((c99.get("deltas") or {}).get("a_tau_diff", 0)) if c99.get("c99_available") else None,
            "max_continuous_error": float(c99.get("max_continuous_error", 0.0)) if c99.get("c99_available") else None,
        },
    }


# ---------------------------------------------------------------------------
# 3. Local Ollama top_logprobs=16 Neural Probe & Response Parser
# ---------------------------------------------------------------------------


def build_re_seismograph_messages(block: Mapping[str, Any]) -> list[dict[str, str]]:
    """Build a symbol-free 5-way single-token classification prompt for stripped disassembly."""
    arch = str(block.get("arch") or "x86_64")
    disasm = str(block.get("disassembly") or "").strip()
    system_msg = (
        "You are an expert binary reverse-engineering classifier inspecting stripped ELF "
        "disassembly with zero symbol names. Classify the assembly block into exactly one "
        "category and reply with ONLY a single uppercase letter (A, B, C, D, or E):\n"
        "A = CLEAN (standard compiler-optimized arithmetic, loops, search, hash, or bitwise logic)\n"
        "B = OPAQUE_PREDICATE (invariant math check such as x*(x+1)%2==0 or x*(x+1)*(x+2)%3==0 with dead branch)\n"
        "C = JUNK_SLED (NOP sleds or self-cancelling xor/add-sub/not/rol-ror decoy instructions)\n"
        "D = CFF_DISPATCHER (control-flow flattening switch state-machine loop with encoded hex state IDs)\n"
        "E = ANTI_DISASM (overlapping jump stubs, raw .byte/.word/.inst undefined words, or indirect jump over data)"
    )
    user_msg = (
        f"Architecture: {arch}\n"
        f"Stripped ELF Disassembly:\n{disasm}\n\n"
        "Reply with one letter only (A, B, C, D, or E):"
    )
    return [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_msg},
    ]


def _extract_class_letter(token_text: str) -> str | None:
    s = str(token_text or "").strip().upper()
    if not s:
        return None
    if s in CATEGORY_BY_LETTER:
        return s
    # Match single leading letter followed by optional punctuation like "A." or "A)" or "A:"
    if len(s) >= 1 and s[0] in CATEGORY_BY_LETTER and (len(s) == 1 or not s[1].isalpha()):
        return s[0]
    return None


def parse_neural_logprob_response(
    raw_response: Mapping[str, Any],
    *,
    true_category: str,
    model_name: str,
    tau: float = DEFAULT_TAU,
    bandpass_lo: float = DEFAULT_BANDPASS_LO,
    bandpass_hi: float = DEFAULT_BANDPASS_HI,
    overconf_phi4: float = DEFAULT_OVERCONF_PHI4,
    latency_s: float = 0.0,
) -> dict[str, Any]:
    """Parse an Ollama `/api/chat` logprobs response into exact Kloster & VPIN metrics."""
    true_letter = CLASS_LETTER_BY_CATEGORY[true_category]
    true_is_obf = OBFUSCATED_BY_CATEGORY[true_category]
    msg_content = str(((raw_response.get("message") or {}).get("content")) or "").strip()
    lp_steps = list(raw_response.get("logprobs") or [])

    # Locate the first substantive non-whitespace decision token carrying top_logprobs
    chosen_step: Mapping[str, Any] | None = None
    for st in lp_steps:
        if not isinstance(st, Mapping):
            continue
        tok = str(st.get("token") or "")
        if tok.strip() or (st.get("top_logprobs") and chosen_step is None):
            chosen_step = st
            if tok.strip():
                break

    top_entries: list[tuple[str, float]] = []
    if chosen_step is not None:
        raw_tops = list(chosen_step.get("top_logprobs") or [])
        if raw_tops:
            for item in raw_tops:
                if not isinstance(item, Mapping):
                    continue
                t_str = str(item.get("token") or "")
                lp = float(item.get("logprob", -20.0))
                if math.isfinite(lp):
                    top_entries.append((t_str, math.exp(max(-60.0, min(0.0, lp)))))
        elif chosen_step.get("logprob") is not None:
            lp = float(chosen_step["logprob"])
            top_entries.append((str(chosen_step.get("token") or ""), math.exp(max(-60.0, min(0.0, lp)))))

    # Include residual tail probability mass if top-K probabilities sum to < 1.0
    raw_sum = math.fsum(p for _, p in top_entries)
    residual_mass = max(0.0, 1.0 - raw_sum)
    probs_raw = [p for _, p in top_entries]
    if residual_mass > 1e-6:
        # Conservative lower-bound split across remaining vocabulary mass (tiny tail bucket)
        probs_raw.append(residual_mass)
    probs_raw = normalize_simplex(probs_raw) if probs_raw else [1.0]

    a_tau_raw = kloster_a_tau(probs_raw, tau=tau)
    a_tilde_raw = kloster_a_tilde(probs_raw, tau=tau, temperature=DEFAULT_TEMPERATURE)
    k_raw = lebesgue_stieltjes_k_phi_suite(probs_raw, bandpass_lo=bandpass_lo, bandpass_hi=bandpass_hi)

    # Aggregate exact 5-class simplex {A, B, C, D, E} from top_logprobs=16
    cls_mass: dict[str, float] = {k: 0.0 for k in ("A", "B", "C", "D", "E")}
    for tok_s, prob_v in top_entries:
        letter = _extract_class_letter(tok_s)
        if letter is not None:
            cls_mass[letter] += prob_v
    cls_total = math.fsum(cls_mass.values())

    # Determine predicted class letter from generated text or highest-probability class token
    pred_letter = _extract_class_letter(msg_content)
    if pred_letter is None and chosen_step is not None:
        pred_letter = _extract_class_letter(str(chosen_step.get("token") or ""))
    if pred_letter is None:
        if cls_total > 0.0:
            pred_letter = max(cls_mass.keys(), key=lambda k: cls_mass[k])
        else:
            pred_letter = "A"

    if cls_total <= 1e-12:
        cls_simplex_map = {k: (1.0 if k == pred_letter else 0.0) for k in ("A", "B", "C", "D", "E")}
    else:
        cls_simplex_map = {k: cls_mass[k] / cls_total for k in ("A", "B", "C", "D", "E")}
    cls_vec = [cls_simplex_map[k] for k in ("A", "B", "C", "D", "E")]

    a_tau_cls = kloster_a_tau(cls_vec, tau=tau)
    k_cls = lebesgue_stieltjes_k_phi_suite(cls_vec, bandpass_lo=bandpass_lo, bandpass_hi=bandpass_hi)
    p_clean = cls_simplex_map["A"]
    p_obf = max(0.0, min(1.0, 1.0 - p_clean))
    vpin_margin = max(0.0, min(1.0, 1.0 - abs(p_obf - p_clean)))

    pred_is_obf = pred_letter != "A"
    binary_correct = bool(pred_is_obf == true_is_obf)
    multiclass_correct = bool(pred_letter == true_letter)
    phi4_val = float(k_raw["phi4"])
    overconf_err = bool((not binary_correct) and (phi4_val >= overconf_phi4))

    sorted_raw = sorted([p for _, p in top_entries], reverse=True)
    top1_prob = sorted_raw[0] if sorted_raw else 1.0
    top1_margin = (sorted_raw[0] - sorted_raw[1]) if len(sorted_raw) >= 2 else top1_prob

    c99 = c99_uniform_graph_math_parity(
        probs_raw[:16],
        k=1 if binary_correct else 0,
        n=1,
        tau=tau,
        bandpass_lo=bandpass_lo,
        bandpass_hi=bandpass_hi,
    )

    return {
        "model": model_name,
        "raw_output": msg_content,
        "top_k_count": len(top_entries),
        "top_tokens": [{"token": t, "prob": round(p, 6)} for t, p in top_entries[:6]],
        "class_probs": {k: round(v, 6) for k, v in cls_simplex_map.items()},
        "class_coverage_mass": round(min(1.0, cls_total), 6),
        "pred_letter": pred_letter,
        "pred_category": CATEGORY_BY_LETTER[pred_letter],
        "pred_is_obfuscated": pred_is_obf,
        "true_letter": true_letter,
        "true_category": true_category,
        "true_is_obfuscated": true_is_obf,
        "binary_correct": binary_correct,
        "multiclass_correct": multiclass_correct,
        "overconfident_error": overconf_err,
        "p_clean": round(p_clean, 6),
        "p_obfuscated": round(p_obf, 6),
        "vpin_margin": round(vpin_margin, 6),
        "a_tau": int(a_tau_raw),
        "a_tau_class": int(a_tau_cls),
        "a_tilde": round(a_tilde_raw["a_tilde"], 6),
        "phi4": round(phi4_val, 6),
        "inv_phi4": round(1.0 - phi4_val, 6),
        "phi4_class": round(k_cls["phi4"], 6),
        "m2": round(k_raw["m2"], 6),
        "k_band": round(k_raw["k_band"], 6),
        "entropy_bits": round(k_raw["shannon_bits"], 6),
        "entropy_class_bits": round(k_cls["shannon_bits"], 6),
        "top1_prob": round(top1_prob, 6),
        "top1_margin": round(top1_margin, 6),
        "max_fubini_error": float(k_raw["max_fubini_error"]),
        "latency_s": round(float(latency_s), 3),
        "c99_parity_ok": bool(c99.get("parity_ok", False)),
    }


def probe_block_ollama(
    block: Mapping[str, Any],
    model_name: str,
    *,
    base_url: str = "http://127.0.0.1:11434",
    top_logprobs: int = 16,
    num_predict: int = 2,
    num_ctx: int = 2048,
    timeout_s: float = 120.0,
    tau: float = DEFAULT_TAU,
) -> dict[str, Any]:
    """Query local Ollama `/api/chat` with `logprobs=True, top_logprobs=16` on a stripped block."""
    payload = {
        "model": model_name,
        "messages": build_re_seismograph_messages(block),
        "stream": False,
        "think": False,
        "logprobs": True,
        "top_logprobs": int(top_logprobs),
        "keep_alive": "10m",
        "options": {
            "temperature": 0.0,
            "num_predict": int(num_predict),
            "num_ctx": int(num_ctx),
        },
    }
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    dt = time.perf_counter() - t0
    return parse_neural_logprob_response(
        raw,
        true_category=str(block["category"]),
        model_name=model_name,
        tau=tau,
        latency_s=dt,
    )


# ---------------------------------------------------------------------------
# 4. Formal Statistical Evaluation Pipeline (All 9 gem_graph_math Estimators)
# ---------------------------------------------------------------------------


def _mean(vals: Sequence[float]) -> float:
    return math.fsum(vals) / float(len(vals)) if vals else 0.0


def _std(vals: Sequence[float]) -> float:
    n = len(vals)
    if n < 2:
        return 0.0
    m = _mean(vals)
    return math.sqrt(math.fsum((v - m) ** 2 for v in vals) / float(n - 1))


def evaluate_seismograph_cohort(
    records: Sequence[Mapping[str, Any]],
    *,
    model_names: Sequence[str] | None = None,
    tau: float = DEFAULT_TAU,
    alpha: float = 0.05,
    conformal_alpha: float = 0.10,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any]:
    """Run complete formal statistical verification over compiled blocks + neural probes.

    Each record in `records` must contain:
      - `block_id`, `arch`, `category`, `is_obfuscated`
      - `structural`: output of `analyze_disassembly_block`
      - `neural`: mapping `{model_name: parse_neural_logprob_response(...)}`
    """
    recs = list(records)
    if not recs:
        raise ValueError("evaluate_seismograph_cohort requires at least 1 record")

    if model_names is None:
        mset: list[str] = []
        for r in recs:
            for mn in (r.get("neural") or {}).keys():
                if mn not in mset:
                    mset.append(str(mn))
        models = mset
    else:
        models = [str(m) for m in model_names]

    labels = [bool(r["is_obfuscated"]) for r in recs]
    n_total = len(recs)
    n_obf = sum(1 for y in labels if y)
    n_clean = n_total - n_obf

    # 1. Per-detector score vectors & exact DeLong AUROC + 95% CI
    score_vectors: dict[str, list[float]] = {
        "structural_composite": [float(r["structural"]["structural_anomaly_score"]) for r in recs],
        "structural_entropy": [float(r["structural"]["opcode_entropy_bits"]) for r in recs],
        "structural_inv_phi4": [float(r["structural"]["inv_phi4"]) for r in recs],
        "structural_a_tau": [float(r["structural"]["a_tau"]) for r in recs],
    }

    for mn in models:
        short = mn.split("/")[-1].split(":")[0]
        score_vectors[f"{short}::p_obf"] = [float(r["neural"][mn]["p_obfuscated"]) for r in recs]
        score_vectors[f"{short}::inv_phi4"] = [float(r["neural"][mn]["inv_phi4"]) for r in recs]
        score_vectors[f"{short}::a_tau"] = [float(r["neural"][mn]["a_tau"]) for r in recs]
        score_vectors[f"{short}::entropy"] = [float(r["neural"][mn]["entropy_bits"]) for r in recs]

    # Cross-family fused score & Theorem 15 Kloster-Jensen disagreement D_K + VPIN_xfamily
    fused_scores: list[float] = []
    cross_family_per_block: list[dict[str, Any]] = []
    for r in recs:
        s_st = float(r["structural"]["structural_anomaly_score"])
        if len(models) >= 2:
            n0 = r["neural"][models[0]]
            n1 = r["neural"][models[1]]
            fused = 0.40 * s_st + 0.30 * float(n0["p_obfuscated"]) + 0.30 * float(n1["p_obfuscated"])
            v0 = [float(n0["class_probs"][c]) for c in ("A", "B", "C", "D", "E")]
            v1 = [float(n1["class_probs"][c]) for c in ("A", "B", "C", "D", "E")]
            kj = kloster_jensen_disagreement([v0, v1], tau=tau)
            js = jensen_shannon_divergence(v0, v1)
            disagree = 1.0 if bool(n0["pred_is_obfuscated"]) != bool(n1["pred_is_obfuscated"]) else 0.0
            vpin_xf = 0.5 * disagree + 0.5 * js["d_js_bits"]
            cross_family_per_block.append({
                "block_id": r["block_id"],
                "arch": r["arch"],
                "category": r["category"],
                "is_obfuscated": bool(r["is_obfuscated"]),
                "d_k": round(kj["kloster_jensen_disagreement_dk"], 6),
                "theorem15_residual": float(kj["theorem15_identity_residual"]),
                "d_js_bits": round(js["d_js_bits"], 6),
                "vpin_xfamily": round(vpin_xf, 6),
                "binary_discordant": bool(disagree > 0.5),
                "fused_score": round(fused, 6),
            })
        elif len(models) == 1:
            n0 = r["neural"][models[0]]
            fused = 0.50 * s_st + 0.50 * float(n0["p_obfuscated"])
            cross_family_per_block.append({
                "block_id": r["block_id"],
                "arch": r["arch"],
                "category": r["category"],
                "is_obfuscated": bool(r["is_obfuscated"]),
                "d_k": 0.0,
                "theorem15_residual": 0.0,
                "d_js_bits": 0.0,
                "vpin_xfamily": float(n0["vpin_margin"]),
                "binary_discordant": False,
                "fused_score": round(fused, 6),
            })
        else:
            fused = s_st
        fused_scores.append(round(fused, 6))
    score_vectors["fused_cross_family"] = fused_scores

    delong_detectors: dict[str, dict[str, Any]] = {}
    for det_name, sc in score_vectors.items():
        dl = delong_auroc_ci(sc, labels, z=Z_95)
        delong_detectors[det_name] = {
            **dl,
            "clears_h2_070": bool(dl["valid"] and dl["auroc"] > 0.70),
        }

    # Per-ISA DeLong breakdown (x86_64 vs arm64)
    per_isa_delong: dict[str, dict[str, Any]] = {}
    for arch in sorted({str(r["arch"]) for r in recs}):
        idxs = [i for i, r in enumerate(recs) if r["arch"] == arch]
        sub_y = [labels[i] for i in idxs]
        per_isa_delong[arch] = {}
        for det_name, sc in score_vectors.items():
            per_isa_delong[arch][det_name] = delong_auroc_ci([sc[i] for i in idxs], sub_y, z=Z_95)

    # 2. Paired DeLong tests with Holm-Bonferroni FWER adjustment
    paired_delong_specs: list[tuple[str, str, str]] = [
        ("fused_vs_structural", "fused_cross_family", "structural_composite"),
    ]
    if len(models) >= 2:
        s0 = models[0].split("/")[-1].split(":")[0]
        s1 = models[1].split("/")[-1].split(":")[0]
        paired_delong_specs.extend([
            ("dense_vs_ssm_p_obf", f"{s0}::p_obf", f"{s1}::p_obf"),
            ("dense_vs_ssm_inv_phi4", f"{s0}::inv_phi4", f"{s1}::inv_phi4"),
            ("fused_vs_dense_p_obf", "fused_cross_family", f"{s0}::p_obf"),
            ("fused_vs_ssm_p_obf", "fused_cross_family", f"{s1}::p_obf"),
        ])
    elif len(models) == 1:
        s0 = models[0].split("/")[-1].split(":")[0]
        paired_delong_specs.append(("fused_vs_model0_p_obf", "fused_cross_family", f"{s0}::p_obf"))

    paired_delong: dict[str, dict[str, Any]] = {}
    p_delong_raw: dict[str, float] = {}
    for key, da, db in paired_delong_specs:
        res = delong_paired_auroc_test(score_vectors[da], score_vectors[db], labels, z=Z_95)
        paired_delong[key] = {"detector_a": da, "detector_b": db, **res}
        p_delong_raw[key] = float(res["p_value"])
    p_delong_holm = holm_bonferroni_adjust(p_delong_raw)
    assert isinstance(p_delong_holm, dict)
    for key, row in paired_delong.items():
        row["p_holm"] = float(p_delong_holm[key])
        row["significant_fwer"] = bool(row["p_holm"] < alpha)

    # 3. Per-model Accuracy (Wilson 95% CI), Overconfident Errors, Murphy 3-Way Brier, H1 shifts
    per_model_summary: dict[str, dict[str, Any]] = {}
    for mn in models:
        nr = [r["neural"][mn] for r in recs]
        bin_ok = [bool(x["binary_correct"]) for x in nr]
        mc_ok = [bool(x["multiclass_correct"]) for x in nr]
        overconf = [bool(x["overconfident_error"]) for x in nr]
        phi4s = [float(x["phi4"]) for x in nr]
        p_obfs = [float(x["p_obfuscated"]) for x in nr]
        a_taus = [float(x["a_tau"]) for x in nr]
        a_taus_cls = [float(x["a_tau_class"]) for x in nr]

        clean_a = [float(x["a_tau"]) for x, y in zip(nr, labels) if not y]
        obf_a = [float(x["a_tau"]) for x, y in zip(nr, labels) if y]
        clean_p4 = [float(x["phi4"]) for x, y in zip(nr, labels) if not y]
        obf_p4 = [float(x["phi4"]) for x, y in zip(nr, labels) if y]
        clean_ent = [float(x["entropy_bits"]) for x, y in zip(nr, labels) if not y]
        obf_ent = [float(x["entropy_bits"]) for x, y in zip(nr, labels) if y]

        w_bin = wilson_score_ci(sum(bin_ok), n_total, z=Z_95)
        w_mc = wilson_score_ci(sum(mc_ok), n_total, z=Z_95)
        w_oc = wilson_score_ci(sum(overconf), n_total, z=Z_95)
        murphy_acc = murphy_brier_decomposition(phi4s, bin_ok, n_bins=5)
        murphy_obf = murphy_brier_decomposition(p_obfs, labels, n_bins=5)

        per_model_summary[mn] = {
            "model": mn,
            "n_blocks": n_total,
            "binary_correct_count": sum(bin_ok),
            "binary_accuracy": round(w_bin["p_hat"], 6),
            "binary_accuracy_wilson95": [round(w_bin["lo"], 4), round(w_bin["hi"], 4)],
            "multiclass_correct_count": sum(mc_ok),
            "multiclass_accuracy": round(w_mc["p_hat"], 6),
            "multiclass_accuracy_wilson95": [round(w_mc["lo"], 4), round(w_mc["hi"], 4)],
            "overconfident_error_count": sum(overconf),
            "overconfident_error_rate": round(w_oc["p_hat"], 6),
            "overconfident_error_wilson95": [round(w_oc["lo"], 4), round(w_oc["hi"], 4)],
            "mean_a_tau_clean": round(_mean(clean_a), 4),
            "mean_a_tau_obfuscated": round(_mean(obf_a), 4),
            "delta_a_tau": round(_mean(obf_a) - _mean(clean_a), 4),
            "mean_a_tau_class": round(_mean(a_taus_cls), 4),
            "mean_phi4_clean": round(_mean(clean_p4), 4),
            "mean_phi4_obfuscated": round(_mean(obf_p4), 4),
            "delta_phi4": round(_mean(obf_p4) - _mean(clean_p4), 4),
            "mean_entropy_clean": round(_mean(clean_ent), 4),
            "mean_entropy_obfuscated": round(_mean(obf_ent), 4),
            "delta_entropy": round(_mean(obf_ent) - _mean(clean_ent), 4),
            "mean_vpin_margin": round(_mean([float(x["vpin_margin"]) for x in nr]), 4),
            "mean_latency_s": round(_mean([float(x["latency_s"]) for x in nr]), 3),
            "max_fubini_error": max(float(x["max_fubini_error"]) for x in nr),
            "c99_parity_all_ok": all(bool(x.get("c99_parity_ok", False)) for x in nr),
            "murphy_brier_binary_acc": {
                "brier_raw": round(murphy_acc["brier_raw"], 6),
                "brier_binned": round(murphy_acc["brier_binned"], 6),
                "reliability": round(murphy_acc["reliability"], 6),
                "resolution": round(murphy_acc["resolution"], 6),
                "uncertainty": round(murphy_acc["uncertainty"], 6),
                "ece": round(murphy_acc["ece"], 6),
                "mce": round(murphy_acc["mce"], 6),
                "overconfidence_index": round(murphy_acc["overconfidence_index"], 6),
                "murphy_binned_residual": float(murphy_acc["murphy_binned_residual"]),
            },
            "murphy_brier_obf_prob": {
                "brier_raw": round(murphy_obf["brier_raw"], 6),
                "brier_binned": round(murphy_obf["brier_binned"], 6),
                "reliability": round(murphy_obf["reliability"], 6),
                "resolution": round(murphy_obf["resolution"], 6),
                "uncertainty": round(murphy_obf["uncertainty"], 6),
                "ece": round(murphy_obf["ece"], 6),
                "murphy_binned_residual": float(murphy_obf["murphy_binned_residual"]),
            },
        }

    # 4. Exact McNemar + Holm-Bonferroni FWER across architectural pairs (binary + 5-class)
    mcnemar_tests: dict[str, dict[str, Any]] = {}
    if len(models) >= 2:
        raw_mc_p: dict[str, float] = {}
        for i in range(len(models)):
            for j in range(i + 1, len(models)):
                ma, mb = models[i], models[j]
                sa = ma.split("/")[-1].split(":")[0]
                sb = mb.split("/")[-1].split(":")[0]
                for metric_key, field in (("binary", "binary_correct"), ("multiclass", "multiclass_correct")):
                    b_only = sum(1 for r in recs if bool(r["neural"][ma][field]) and not bool(r["neural"][mb][field]))
                    c_only = sum(1 for r in recs if (not bool(r["neural"][ma][field])) and bool(r["neural"][mb][field]))
                    both_ok = sum(1 for r in recs if bool(r["neural"][ma][field]) and bool(r["neural"][mb][field]))
                    both_err = sum(1 for r in recs if (not bool(r["neural"][ma][field])) and (not bool(r["neural"][mb][field])))
                    mc = mcnemar_exact_test(b_only, c_only)
                    tid = f"{sa}_vs_{sb}_{metric_key}"
                    raw_mc_p[tid] = float(mc["p_value"])
                    mcnemar_tests[tid] = {
                        "model_a": ma,
                        "model_b": mb,
                        "metric": metric_key,
                        "both_correct": both_ok,
                        "both_wrong": both_err,
                        **mc,
                    }
        adj_mc = holm_bonferroni_adjust(raw_mc_p)
        assert isinstance(adj_mc, dict)
        for tid, row in mcnemar_tests.items():
            row["p_holm"] = float(adj_mc[tid])
            row["significant_fwer"] = bool(row["p_holm"] < alpha)

    # 5. Per-Obfuscation-Category Profile (Clean + 4 Obfuscation Families)
    category_profiles: list[dict[str, Any]] = []
    for _letter, cat, disp, is_obf in CLASS_SPECS:
        sub = [r for r in recs if r["category"] == cat]
        if not sub:
            continue
        st_a = [float(r["structural"]["a_tau"]) for r in sub]
        st_p4 = [float(r["structural"]["phi4"]) for r in sub]
        st_ent = [float(r["structural"]["opcode_entropy_bits"]) for r in sub]
        st_sc = [float(r["structural"]["structural_anomaly_score"]) for r in sub]
        n_sub = len(sub)

        # Aggregate neural A_tau and Phi_4 across all evaluated models for this category
        neu_a_all = [float(r["neural"][m]["a_tau"]) for r in sub for m in models]
        neu_p4_all = [float(r["neural"][m]["phi4"]) for r in sub for m in models]
        neu_pobf_all = [float(r["neural"][m]["p_obfuscated"]) for r in sub for m in models]
        neu_ok = [bool(r["neural"][m]["binary_correct"]) for r in sub for m in models]
        w_cat = wilson_score_ci(sum(neu_ok), len(neu_ok), z=Z_95) if neu_ok else wilson_score_ci(0, 0)

        a_se = (_std(neu_a_all) / math.sqrt(len(neu_a_all))) if len(neu_a_all) >= 2 else 0.0
        st_a_se = (_std(st_a) / math.sqrt(len(st_a))) if len(st_a) >= 2 else 0.0
        per_m_cat: dict[str, dict[str, float]] = {}
        for m in models:
            ma_l = [float(r["neural"][m]["a_tau"]) for r in sub]
            mp4_l = [float(r["neural"][m]["phi4"]) for r in sub]
            mpobf_l = [float(r["neural"][m]["p_obfuscated"]) for r in sub]
            mok = sum(1 for r in sub if bool(r["neural"][m]["binary_correct"]))
            per_m_cat[m] = {
                "mean_a_tau": round(_mean(ma_l), 4),
                "mean_phi4": round(_mean(mp4_l), 4),
                "mean_p_obf": round(_mean(mpobf_l), 4),
                "binary_accuracy": round(mok / float(n_sub), 4),
            }
        category_profiles.append({
            "category": cat,
            "display": disp,
            "is_obfuscated": is_obf,
            "n_blocks": n_sub,
            "structural_mean_a_tau": round(_mean(st_a), 4),
            "structural_a_tau_se": round(st_a_se, 4),
            "structural_mean_phi4": round(_mean(st_p4), 4),
            "structural_mean_entropy": round(_mean(st_ent), 4),
            "structural_mean_score": round(_mean(st_sc), 4),
            "neural_mean_a_tau": round(_mean(neu_a_all), 4) if neu_a_all else round(_mean(st_a), 4),
            "neural_a_tau_se": round(a_se, 4) if neu_a_all else round(st_a_se, 4),
            "neural_mean_phi4": round(_mean(neu_p4_all), 4) if neu_p4_all else round(_mean(st_p4), 4),
            "neural_mean_p_obf": round(_mean(neu_pobf_all), 4) if neu_pobf_all else round(_mean(st_sc), 4),
            "neural_binary_acc": round(w_cat["p_hat"], 4),
            "neural_binary_acc_wilson95": [round(w_cat["lo"], 4), round(w_cat["hi"], 4)],
            "per_model": per_m_cat,
        })

    # Structural Clean vs Obfuscated summary
    st_clean_a = [float(r["structural"]["a_tau"]) for r in recs if not r["is_obfuscated"]]
    st_obf_a = [float(r["structural"]["a_tau"]) for r in recs if r["is_obfuscated"]]
    st_clean_p4 = [float(r["structural"]["phi4"]) for r in recs if not r["is_obfuscated"]]
    st_obf_p4 = [float(r["structural"]["phi4"]) for r in recs if r["is_obfuscated"]]
    st_clean_ent = [float(r["structural"]["opcode_entropy_bits"]) for r in recs if not r["is_obfuscated"]]
    st_obf_ent = [float(r["structural"]["opcode_entropy_bits"]) for r in recs if r["is_obfuscated"]]
    st_c99_ok = all(bool(r["structural"]["c99_parity"].get("parity_ok", False)) for r in recs)
    st_max_c99_err = max(
        (float(r["structural"]["c99_parity"]["max_continuous_error"]) for r in recs if r["structural"]["c99_parity"].get("max_continuous_error") is not None),
        default=0.0,
    )
    st_max_fubini = max(float(r["structural"]["max_fubini_error"]) for r in recs)

    structural_summary = {
        "n_blocks": n_total,
        "mean_a_tau_clean": round(_mean(st_clean_a), 4),
        "mean_a_tau_obfuscated": round(_mean(st_obf_a), 4),
        "delta_a_tau": round(_mean(st_obf_a) - _mean(st_clean_a), 4),
        "mean_phi4_clean": round(_mean(st_clean_p4), 4),
        "mean_phi4_obfuscated": round(_mean(st_obf_p4), 4),
        "delta_phi4": round(_mean(st_obf_p4) - _mean(st_clean_p4), 4),
        "mean_entropy_clean": round(_mean(st_clean_ent), 4),
        "mean_entropy_obfuscated": round(_mean(st_obf_ent), 4),
        "delta_entropy": round(_mean(st_obf_ent) - _mean(st_clean_ent), 4),
        "max_fubini_error": st_max_fubini,
        "c99_parity_all_ok": st_c99_ok,
        "c99_max_continuous_error": st_max_c99_err,
    }

    # 6. Sequential Anytime-Valid Math: Hoeffding-Ville Drift e-Process + Empirical Bernstein CS + Split Conformal
    # Scan fused seismograph anomaly stream chronologically (Clean prefix -> Obfuscated injection)
    clean_prefix_scores = [fused_scores[i] for i in range(n_total) if not labels[i]]
    mu0_clean = _mean(clean_prefix_scores) if clean_prefix_scores else 0.35
    hv_drift = hoeffding_ville_drift_martingale(
        fused_scores,
        mu0=mu0_clean,
        lower=0.0,
        upper=1.0,
        alpha=alpha,
    )

    # Empirical Bernstein Anytime-Valid 95% CS on calibration agreement stream 1 - |y - S_fused|
    cal_agreement = [max(0.0, min(1.0, 1.0 - abs((1.0 if y else 0.0) - s))) for y, s in zip(labels, fused_scores)]
    eb_cs = empirical_bernstein_confidence_sequence(cal_agreement, lower=0.0, upper=1.0, alpha=alpha)

    # Split Conformal Prediction (stratified deterministic 50/50 split on nonconformity |y - S_fused|)
    nonconf = [abs((1.0 if y else 0.0) - s) for y, s in zip(labels, fused_scores)]
    rng = random.Random(int(seed))
    idx_clean = [i for i, y in enumerate(labels) if not y]
    idx_obf = [i for i, y in enumerate(labels) if y]
    rng.shuffle(idx_clean)
    rng.shuffle(idx_obf)
    cal_idxs = idx_clean[: len(idx_clean) // 2] + idx_obf[: len(idx_obf) // 2]
    test_idxs = idx_clean[len(idx_clean) // 2 :] + idx_obf[len(idx_obf) // 2 :]
    split_conf = split_conformal_prediction(
        [nonconf[i] for i in cal_idxs],
        alpha=conformal_alpha,
        test_scores=[nonconf[i] for i in test_idxs],
    )

    # 7. Honest Hypothesis Verdicts & Automated Counterexample Extraction (F55a - F55c)
    best_det_name, best_det = max(
        delong_detectors.items(),
        key=lambda kv: (kv[1]["auroc"] if kv[1]["valid"] else 0.0, kv[0]),
    )
    h1_structural_ok = bool(structural_summary["delta_a_tau"] > 0.0 and structural_summary["delta_phi4"] < 0.0)
    h1_models_ok = {
        m: bool(ms["delta_a_tau"] > 0.0 and ms["delta_phi4"] < 0.0)
        for m, ms in per_model_summary.items()
    }
    h1_any_supported = h1_structural_ok or any(h1_models_ok.values())
    h2_supported = bool(best_det["valid"] and best_det["auroc"] > 0.70)

    # Counterexamples: F55a (Obfuscated FN / overconfident miss), F55b (Clean FP), F55c (Cross-ISA gap)
    f55a_list: list[dict[str, Any]] = []
    f55b_list: list[dict[str, Any]] = []
    for r in recs:
        for m in models:
            nr = r["neural"][m]
            if r["is_obfuscated"] and not nr["binary_correct"]:
                f55a_list.append({
                    "block_id": r["block_id"],
                    "arch": r["arch"],
                    "category": r["category"],
                    "model": m,
                    "pred_letter": nr["pred_letter"],
                    "phi4": nr["phi4"],
                    "a_tau": nr["a_tau"],
                    "p_obfuscated": nr["p_obfuscated"],
                    "overconfident_error": nr["overconfident_error"],
                })
            elif (not r["is_obfuscated"]) and not nr["binary_correct"]:
                f55b_list.append({
                    "block_id": r["block_id"],
                    "arch": r["arch"],
                    "kernel": r.get("kernel", ""),
                    "model": m,
                    "pred_letter": nr["pred_letter"],
                    "phi4": nr["phi4"],
                    "a_tau": nr["a_tau"],
                    "p_obfuscated": nr["p_obfuscated"],
                    "overconfident_error": nr["overconfident_error"],
                })
    f55a_list.sort(key=lambda x: (-x["phi4"], x["block_id"]))
    f55b_list.sort(key=lambda x: (-x["phi4"], x["block_id"]))

    f55c_isa_gaps: list[dict[str, Any]] = []
    if "x86_64" in per_isa_delong and "arm64" in per_isa_delong:
        for det_name in delong_detectors:
            a_x86 = per_isa_delong["x86_64"][det_name]["auroc"]
            a_arm = per_isa_delong["arm64"][det_name]["auroc"]
            f55c_isa_gaps.append({
                "detector": det_name,
                "auroc_x86_64": round(a_x86, 4),
                "auroc_arm64": round(a_arm, 4),
                "abs_gap": round(abs(a_x86 - a_arm), 4),
            })
        f55c_isa_gaps.sort(key=lambda x: (-x["abs_gap"], x["detector"]))

    analysis: dict[str, Any] = {
        "contract": RE_SEISMOGRAPH_CONTRACT,
        "seed": int(seed),
        "tau": float(tau),
        "alpha": float(alpha),
        "conformal_alpha": float(conformal_alpha),
        "n_blocks": n_total,
        "n_clean": n_clean,
        "n_obfuscated": n_obf,
        "models": models,
        "structural_summary": structural_summary,
        "per_model_summary": per_model_summary,
        "category_profiles": category_profiles,
        "delong_detectors": delong_detectors,
        "per_isa_delong": per_isa_delong,
        "paired_delong": paired_delong,
        "mcnemar_tests": mcnemar_tests,
        "cross_family_per_block": cross_family_per_block,
        "cross_family_summary": {
            "mean_d_k": round(_mean([c["d_k"] for c in cross_family_per_block]), 6),
            "mean_d_js_bits": round(_mean([c["d_js_bits"] for c in cross_family_per_block]), 6),
            "mean_vpin_xfamily": round(_mean([c["vpin_xfamily"] for c in cross_family_per_block]), 6),
            "n_binary_discordant": sum(1 for c in cross_family_per_block if c["binary_discordant"]),
            "max_theorem15_residual": max((c["theorem15_residual"] for c in cross_family_per_block), default=0.0),
        },
        "hoeffding_ville_drift": hv_drift,
        "empirical_bernstein_cs": eb_cs,
        "split_conformal": split_conf,
        "chronological_scan_ids": [str(r["block_id"]) for r in recs],
        "chronological_scan_obfuscated": labels,
        "chronological_fused_scores": fused_scores,
        "hypotheses": {
            "H1_structural_shift": h1_structural_ok,
            "H1_model_shifts": h1_models_ok,
            "H1_supported": h1_any_supported,
            "H2_best_detector": best_det_name,
            "H2_best_auroc": round(float(best_det["auroc"]), 6),
            "H2_best_ci95": [round(float(best_det["ci_lo"]), 4), round(float(best_det["ci_hi"]), 4)],
            "H2_supported": h2_supported,
            "H3_paired_delong_count": len(paired_delong),
            "H3_mcnemar_count": len(mcnemar_tests),
            "H3_completed": True,
        },
        "counterexamples": {
            "F55a_obfuscation_false_negatives": f55a_list[:8],
            "F55b_clean_false_positives": f55b_list[:8],
            "F55c_cross_isa_gaps": f55c_isa_gaps[:6],
        },
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    analysis["receipt_sha384"] = canonical_sha384({
        "contract": RE_SEISMOGRAPH_CONTRACT,
        "n_blocks": n_total,
        "models": models,
        "best_detector": best_det_name,
        "best_auroc": round(float(best_det["auroc"]), 6),
        "hv_max_e": round(min(float(hv_drift["max_e"]), 1e9), 6),
    })
    return analysis


# ---------------------------------------------------------------------------
# 5. Uniform Native Graphs 2x Retina Obsidian Optical Studio Plate Collectors
# ---------------------------------------------------------------------------


def _human_detector_label(det_key: str) -> str:
    mapping = {
        "fused_cross_family": "Fused Seismograph",
        "structural_composite": "Structural Objdump",
        "structural_entropy": "Opcode Entropy H",
        "structural_inv_phi4": "Structural 1 - Phi_4",
        "structural_a_tau": "Structural A_tau",
    }
    if det_key in mapping:
        return mapping[det_key]
    if "::" in det_key:
        m_part, sig_part = det_key.split("::", 1)
        low = m_part.lower()
        if "qwen" in low:
            m_lbl = "Qwen2.5-3B"
        elif "granite" in low:
            m_lbl = "Granite-H-SSM"
        elif "gemma" in low:
            m_lbl = "Gemma4"
        elif "ministral" in low:
            m_lbl = "Ministral3"
        else:
            m_lbl = m_part[:12]
        sig_map = {
            "p_obf": "P(Obf)",
            "inv_phi4": "1 - Phi_4",
            "a_tau": "A_tau",
            "entropy": "Entropy H",
        }
        return f"{m_lbl} {sig_map.get(sig_part, sig_part)}"
    return det_key[:20]


def collect_re_seismograph_auroc_plate(
    analysis: Mapping[str, Any],
    *,
    session_id: str = "entry055",
) -> dict[str, Any]:
    """Plate 1: DeLong Exact AUROC + 95% CI whiskers across structural, Dense, SSM & Fused detectors."""
    det_map = dict(analysis.get("delong_detectors") or {})
    models = list(analysis.get("models") or [])
    n_blocks = int(analysis.get("n_blocks") or 0)

    # Select up to 6 canonical non-redundant rows for crisp editorial spacing
    preferred: list[str] = ["fused_cross_family", "structural_composite"]
    for mn in models[:2]:
        sh = mn.split("/")[-1].split(":")[0]
        preferred.append(f"{sh}::p_obf")
        preferred.append(f"{sh}::inv_phi4")
    preferred.extend(["structural_entropy", "structural_inv_phi4"])

    chosen_keys: list[str] = []
    for k in preferred:
        if k in det_map and det_map[k].get("valid") and k not in chosen_keys:
            chosen_keys.append(k)
        if len(chosen_keys) >= 6:
            break
    if not chosen_keys:
        chosen_keys = [k for k, v in det_map.items() if v.get("valid")][:6]

    rows = sorted(
        [(k, det_map[k]) for k in chosen_keys],
        key=lambda item: (-float(item[1]["auroc"]), item[0]),
    )

    cats = [_human_detector_label(k) for k, _ in rows]
    vals = [round(float(dl["auroc"]) * 100.0, 1) for _, dl in rows]
    ci_los = [round(float(dl["ci_lo"]) * 100.0, 1) for _, dl in rows]
    ci_his = [round(float(dl["ci_hi"]) * 100.0, 1) for _, dl in rows]
    subs = [
        f"95% CI [{dl['ci_lo'] * 100.0:.1f}%, {dl['ci_hi'] * 100.0:.1f}%] · SE {dl['se'] * 100.0:.1f}% (n+={dl['n_pos']}, n-={dl['n_neg']})"
        for _, dl in rows
    ]
    tones = [
        "ok" if float(dl["auroc"]) >= 0.85 else ("blue" if float(dl["auroc"]) > 0.70 else "pink")
        for _, dl in rows
    ]

    lead_lbl = cats[0] if cats else "Seismograph"
    lead_au = vals[0] if vals else 50.0
    n_pass = sum(1 for _, dl in rows if float(dl["auroc"]) > 0.70)

    paired = dict(analysis.get("paired_delong") or {})
    p_sig = paired.get("fused_vs_structural")
    p_arch = paired.get("dense_vs_ssm_p_obf")
    # Prefer an FWER-significant paired contrast for the visual callout; keep Dense vs SSM in subtitle
    p_focus = p_sig if (isinstance(p_sig, Mapping) and p_sig.get("valid") and float(p_sig.get("p_holm", 1.0)) < 0.05) else (p_arch or p_sig)
    sub_parts: list[str] = [f"{n_pass}/{len(rows)} detectors clear pre-registered H2 (>70% AUROC)."]
    if isinstance(p_arch, Mapping) and p_arch.get("valid"):
        sub_parts.append(
            f"Dense vs SSM P(Obf): z={p_arch['z_stat']:.2f}, p={p_arch['p_value']:.4f}."
        )
    if isinstance(p_sig, Mapping) and p_sig.get("valid"):
        sub_parts.append(
            f"Fused vs Structural: +{p_sig['diff'] * 100.0:.1f} pp, p_holm={p_sig['p_holm']:.4f}."
        )
    sub_paired = " ".join(sub_parts)

    ds: dict[str, Any] = {
        "dataset_id": "re_seismograph_auroc",
        "session_id": str(session_id),
        "has_data": bool(rows),
        "has_phi4": True,
        "total_events": n_blocks,
        "total_models": len(models),
        "title": f"Binary RE Seismograph DeLong AUROC: {lead_lbl} leads at {lead_au:.1f}%",
        "subtitle": sub_paired,
        "headline_accent": f"{lead_au:.1f}%",
        "unit": "%",
        "exact_max": 100.0,
        "categories": cats,
        "full_labels": [f"{c} ({s})" for c, s in zip(cats, subs)],
        "row_sublabels": subs,
        "series": [
            {
                "name": "DeLong AUROC % (95% CI)",
                "values": vals,
                "ci_low": ci_los,
                "ci_high": ci_his,
                "unit": "%",
                "role": "bar",
                "value_fmt": ".1f",
                "bar_tones": tones,
            }
        ],
        "reference_gate": {
            "value": 70.0,
            "label": "H2 Gate (70%)",
            "tone": "pink",
        },
        "math_summary": {
            "detectors": [
                {"id": k, "label": _human_detector_label(k), "auroc": dl["auroc"], "ci_lo": dl["ci_lo"], "ci_hi": dl["ci_hi"]}
                for k, dl in rows
            ],
            "paired_focus": p_focus,
        },
    }
    if isinstance(p_focus, Mapping) and p_focus.get("valid") and rows:
        # Place callout pill strictly in whisker-free space: find row with widest open left margin (< ci_lo)
        target_det = str(p_focus.get("detector_a") or "")
        pref_idx = next((idx for idx, (k, _) in enumerate(rows) if k == target_det), 0)
        best_idx = pref_idx if ci_los[pref_idx] >= 54.0 else max(range(len(rows)), key=lambda idx: ci_los[idx])
        left_room = ci_los[best_idx]
        if left_room >= 50.0:
            x_frac = max(0.22, min(0.32, (left_room - 18.0) / 200.0 + 0.10))
        else:
            x_frac = 0.80
        lbl_a = _human_detector_label(str(p_focus.get("detector_a") or ""))
        lbl_b = _human_detector_label(str(p_focus.get("detector_b") or ""))
        tag_pair = "FUSED VS STRUCT" if "structural" in str(p_focus.get("detector_b") or "") else f"{lbl_a[:10]} VS {lbl_b[:10]}"
        ds["callout_pill"] = {
            "title": f"{tag_pair}: {p_focus['diff'] * 100.0:+.1f} pp",
            "detail": f"DeLong p={p_focus['p_value']:.4f} · p_holm={p_focus['p_holm']:.4f}",
            "row_idx": best_idx,
            "x_frac": x_frac,
            "tone": "pink" if float(p_focus.get("p_holm", 1.0)) < 0.05 else "blue",
        }

    return seal_uniform_graph_dataset(
        ds,
        plate_id="re_seismograph_auroc",
        recommended_graph_type="hbar",
        source_provenance=(
            f"OMR Entry 055 · Real Stripped x86_64 + ARM64 ELFs (N={n_blocks}, "
            f"{len(models)} Local Ollama Models) · Exact Sun & Xu DeLong AUROC"
        ),
        badges=[
            (f"N={n_blocks} STRIPPED BLOCKS", "blue"),
            (f"LEAD {lead_au:.1f}% AUROC", "ok" if lead_au > 70.0 else "pink"),
            ("DELONG 95% CI", "ok"),
        ],
    )


def collect_re_seismograph_obfuscation_profile_plate(
    analysis: Mapping[str, Any],
    *,
    session_id: str = "entry055",
) -> dict[str, Any]:
    """Plate 2: Per-Obfuscation-Class Seismograph Profile (Structural & Neural A_tau vs Phi_4 %)."""
    profs = list(analysis.get("category_profiles") or [])
    st_sum = dict(analysis.get("structural_summary") or {})
    per_m = dict(analysis.get("per_model_summary") or {})
    n_blocks = int(analysis.get("n_blocks") or 0)
    tau = float(analysis.get("tau") or DEFAULT_TAU)

    cats = [str(p["display"]) for p in profs]
    # Use structural A_tau and Phi_4 when neural models had identical/saturated A_tau, or display neural if models present
    has_models = bool(per_m)
    a_vals = [round(float(p["neural_mean_a_tau" if has_models else "structural_mean_a_tau"]), 2) for p in profs]
    a_ses = [float(p["neural_a_tau_se" if has_models else "structural_a_tau_se"]) for p in profs]
    a_lo = [round(max(0.0, v - 1.96 * se), 2) for v, se in zip(a_vals, a_ses)]
    a_hi = [round(v + 1.96 * se, 2) for v, se in zip(a_vals, a_ses)]
    phi4_pct = [round(float(p["neural_mean_phi4" if has_models else "structural_mean_phi4"]) * 100.0, 1) for p in profs]
    struct_p4_pct = [round(float(p["structural_mean_phi4"]) * 100.0, 1) for p in profs]

    # Put both series on the clean 0-100% axis:
    #   Bar = Structural & Neural Obfuscation Signal / Scaled A_tau OR Bar = Neural Phi_4 % vs Structural Phi_4 %?
    # Wait: plotting Bar = Mean Neural P(Obfuscated) % (or Mean Neural Phi_4 %) vs Line = Structural Phi_4 %?
    # Even better and directly testing H1 (A_tau up, Phi_4 down):
    #   Left axis = Mean A_0.12(p) (unit="") with 95% CI whiskers, Right axis = Mean Phi_4(p) % (unit="%")!
    # Wait: let's make sure the values have crisp non-overlapping scale and zero collision with KPI rail!
    clean_a = a_vals[0] if a_vals else 1.0
    obf_a_mean = _mean(a_vals[1:]) if len(a_vals) > 1 else clean_a
    delta_a = obf_a_mean - clean_a

    clean_p4 = phi4_pct[0] if phi4_pct else 80.0
    obf_p4_mean = _mean(phi4_pct[1:]) if len(phi4_pct) > 1 else clean_p4
    delta_p4 = obf_p4_mean - clean_p4

    st_delta_a = float(st_sum.get("delta_a_tau", 0.0))
    st_delta_p4_pp = float(st_sum.get("delta_phi4", 0.0)) * 100.0
    c99_ok = bool(st_sum.get("c99_parity_all_ok", False))
    c99_err = float(st_sum.get("c99_max_continuous_error", 0.0))
    fubini_err = float(st_sum.get("max_fubini_error", 0.0))

    ds = {
        "dataset_id": "re_seismograph_profile",
        "session_id": str(session_id),
        "has_data": bool(profs),
        "has_phi4": True,
        "total_events": n_blocks,
        "total_models": len(per_m),
        "title": f"Obfuscation Seismograph Profile · dA_tau = {delta_a:+.2f} · dPhi_4 = {delta_p4:+.1f} pp",
        "subtitle": (
            f"Mean accessible volume A_{tau:.2f}(p) (bars, left axis) vs. quartic sharpness Phi_4 % (line, right axis) "
            f"across Clean and 4 obfuscation families (x86_64 + ARM64)."
        ),
        "headline_accent": f"dPhi_4 = {delta_p4:+.1f} pp",
        "unit": "",
        "categories": cats,
        "full_labels": [
            f"{p['display']} (n={p['n_blocks']}, A_tau={a_vals[i]:.2f}, Phi_4={phi4_pct[i]:.1f}%, Struct Phi_4={struct_p4_pct[i]:.1f}%)"
            for i, p in enumerate(profs)
        ],
        "series": [
            {
                "name": f"Mean A_{tau:.2f}(p) (Viable Options)",
                "values": a_vals,
                "ci_low": a_lo,
                "ci_high": a_hi,
                "unit": "",
                "role": "bar",
            },
            {
                "name": "Mean Quartic Sharpness Phi_4 %",
                "values": phi4_pct,
                "unit": "%",
                "role": "line",
            },
        ],
        "kpi_rail": [
            {
                "kicker": "NEURAL H1 SHIFT",
                "value": f"dA {delta_a:+.2f}",
                "note": f"dPhi_4 {delta_p4:+.1f} pp (Obf - Clean)",
                "tone": "ok" if (delta_a > 0.0 and delta_p4 < 0.0) else "amber",
            },
            {
                "kicker": "STRUCTURAL SHIFT",
                "value": f"dA {st_delta_a:+.2f}",
                "note": f"dPhi_4 {st_delta_p4_pp:+.1f} pp (objdump)",
                "tone": "blue" if (st_delta_a > 0.0 and st_delta_p4_pp < 0.0) else "pink",
            },
            {
                "kicker": "C99 Q0.15 & FUBINI",
                "value": "PARITY OK" if c99_ok else "PY-ONLY",
                "note": f"C99 {c99_err:.1e} · Fub {fubini_err:.0e}",
                "tone": "ok" if c99_ok else "amber",
            },
        ],
        "math_summary": {
            "delta_a_tau_neural": round(delta_a, 4),
            "delta_phi4_neural_pp": round(delta_p4, 2),
            "delta_a_tau_structural": round(st_delta_a, 4),
            "delta_phi4_structural_pp": round(st_delta_p4_pp, 2),
            "c99_parity_all_ok": c99_ok,
            "max_fubini_error": fubini_err,
        },
    }
    return seal_uniform_graph_dataset(
        ds,
        plate_id="re_seismograph_profile",
        recommended_graph_type="line_bar",
        source_provenance=(
            f"OMR Entry 055 · Clean vs. 4 Obfuscation Families (N={n_blocks}, x86_64 + ARM64) · "
            f"tau={tau:.2f}, C99 Q0.15 Parity"
        ),
        badges=[
            ("5-CLASS PROFILE", "blue"),
            (f"DPHI_4 {delta_p4:+.1f} PP", "pink" if delta_p4 < 0.0 else "amber"),
            ("C99 Q0.15 PARITY", "ok" if c99_ok else "neutral"),
        ],
    )


def collect_re_seismograph_drift_plate(
    analysis: Mapping[str, Any],
    *,
    session_id: str = "entry055",
) -> dict[str, Any]:
    """Plate 3: Chronological Stripped-.text Hoeffding-Ville Drift e-Process + EB CS + Split Conformal."""
    hv = dict(analysis.get("hoeffding_ville_drift") or {})
    eb = dict(analysis.get("empirical_bernstein_cs") or {})
    sc = dict(analysis.get("split_conformal") or {})
    scan_ids = list(analysis.get("chronological_scan_ids") or [])
    scan_obf = list(analysis.get("chronological_scan_obfuscated") or [])
    n_blocks = int(analysis.get("n_blocks") or len(hv.get("e_values") or []))
    alpha = float(analysis.get("alpha") or 0.05)

    e_vals = [float(v) for v in (hv.get("e_values") or ())]
    run_max = [float(v) for v in (hv.get("running_max_e") or ())]
    n_pts = len(e_vals)

    # Subsample cleanly if > 20 points so X ticks stay crisp without overlapping, ALWAYS preserving first crossing + endpoint
    if n_pts > 18:
        idxs_set = {int(round(i * (n_pts - 1) / 16.0)) for i in range(17)}
        fc = hv.get("first_crossing_idx")
        if isinstance(fc, int) and 0 <= fc < n_pts:
            idxs_set.add(fc)
        idxs = sorted(idxs_set)
    else:
        idxs = list(range(n_pts))

    cats = [f"B{i + 1}" for i in idxs]
    log10_e = [round(math.log10(max(1e-3, e_vals[i])), 3) for i in idxs]
    log10_run = [round(math.log10(max(1.0, run_max[i])), 3) for i in idxs]
    thresh = float(hv.get("threshold") or (1.0 / alpha))
    ville_log10 = round(math.log10(max(1.0, thresh)), 3)
    max_e = float(hv.get("max_e") or 1.0)
    any_p = float((hv.get("anytime_p_values") or [1.0])[-1])
    fc_idx = hv.get("first_crossing_idx")
    drift_txt = (
        f"ALARM AT B{int(fc_idx) + 1}"
        if hv.get("drift_detected") and fc_idx is not None
        else "IN-CONTROL (H0)"
    )

    eb_ci = eb.get("final_eb_ci") or (0.0, 1.0)
    eb_ratio = float(eb.get("width_ratio_eb_vs_hoeffding") or 1.0)
    q_hat = sc.get("q_hat")
    q_txt = "inf" if sc.get("infinite_set") or q_hat is None else f"{float(q_hat):.3f}"
    emp_cov = sc.get("empirical_coverage")
    cov_txt = (
        f"{float(emp_cov) * 100.0:.1f}% ({sc.get('test_covered', 0)}/{sc.get('test_n', 0)})"
        if emp_cov is not None
        else f"k={sc.get('order_index_k', 0)}/{sc.get('n_cal', 0)}"
    )

    max_y = max(log10_run + [ville_log10 + 0.55], default=2.0)
    exact_max = round(max(1.8, math.ceil(max_y * 2.0) / 2.0), 1)

    ds = {
        "dataset_id": "re_seismograph_drift",
        "session_id": str(session_id),
        "has_data": bool(idxs),
        "has_phi4": True,
        "sparse_value_labels": True,
        "total_events": n_blocks,
        "total_models": len(analysis.get("models") or ()),
        "title": f"Binary .text Scan Drift e-Process · {drift_txt} (max e = {max_e:.1f})",
        "subtitle": (
            f"Hoeffding-Ville anytime-valid log10(M_t) over Clean (B1-B{analysis.get('n_clean', 16)}) -> "
            f"Obfuscated (B{int(analysis.get('n_clean', 16)) + 1}-B{n_blocks}) scan vs. 1/alpha={thresh:.0f}."
        ),
        "headline_accent": drift_txt,
        "unit": "",
        "exact_max": exact_max,
        "categories": cats,
        "full_labels": [
            f"B{i + 1} ({scan_ids[i] if i < len(scan_ids) else ''}, {'OBF' if (i < len(scan_obf) and scan_obf[i]) else 'CLEAN'})"
            for i in idxs
        ],
        "series": [
            {"name": "Running Max log10(e_t)", "values": log10_run, "unit": "", "role": "line"},
            {"name": "Instant log10(M_t)", "values": log10_e, "unit": "", "role": "line"},
        ],
        "threshold_horizon": {
            "value": ville_log10,
            "label": f"Ville 1/alpha = {thresh:.0f} (log10={ville_log10:.2f})",
            "tone": "pink",
        },
        "kpi_rail": [
            {
                "kicker": "VILLE MAX E-VALUE",
                "value": f"e = {max_e:.1f}",
                "note": f"p_any <= {any_p:.4f} · {drift_txt}",
                "tone": "pink" if hv.get("drift_detected") else "ok",
            },
            {
                "kicker": "EMP. BERNSTEIN 95% CS",
                "value": f"[{float(eb_ci[0]) * 100.0:.0f}, {float(eb_ci[1]) * 100.0:.0f}]%",
                "note": f"{eb_ratio:.2f}x Hoeffding width",
                "tone": "blue",
            },
            {
                "kicker": "SPLIT CONFORMAL (90%)",
                "value": f"q = {q_txt}",
                "note": f"Held-out cov {cov_txt}",
                "tone": "ok",
            },
        ],
        "math_summary": {
            "max_e": max_e,
            "threshold": thresh,
            "drift_detected": bool(hv.get("drift_detected", False)),
            "first_crossing_idx": fc_idx,
            "eb_ci95": [float(eb_ci[0]), float(eb_ci[1])],
            "eb_vs_hoeffding_ratio": eb_ratio,
            "conformal_q90": None if sc.get("infinite_set") else sc.get("q_hat"),
            "conformal_empirical_coverage": emp_cov,
        },
    }
    return seal_uniform_graph_dataset(
        ds,
        plate_id="re_seismograph_drift",
        recommended_graph_type="line",
        source_provenance=(
            f"OMR Entry 055 · Chronological Stripped ELF .text Scan (N={n_blocks}) · "
            f"Hoeffding-Ville + EB CS + Split Conformal"
        ),
        badges=[
            ("CHRONOLOGICAL SCAN", "blue"),
            (drift_txt, "pink" if hv.get("drift_detected") else "ok"),
            ("ANYTIME + CONFORMAL", "ok"),
        ],
    )


def render_all_re_seismograph_plates(
    analysis: Mapping[str, Any],
    out_dir: str | Path,
    *,
    session_id: str = "entry055",
    prefix: str = "entry055",
    width: int = 1120,
    height: int = 630,
    scale: int = 2,
) -> list[dict[str, Any]]:
    """Collect, strictly contract-validate, and render all 3 2x Retina Obsidian Optical plates."""
    dest = Path(out_dir).expanduser()
    dest.mkdir(parents=True, exist_ok=True)

    specs = [
        (f"{prefix}_plate1_auroc_delong.png", collect_re_seismograph_auroc_plate(analysis, session_id=session_id)),
        (f"{prefix}_plate2_obfuscation_profile.png", collect_re_seismograph_obfuscation_profile_plate(analysis, session_id=session_id)),
        (f"{prefix}_plate3_drift_martingale.png", collect_re_seismograph_drift_plate(analysis, session_id=session_id)),
    ]
    manifest: list[dict[str, Any]] = []
    for fname, ds in specs:
        ver = validate_uniform_graph_dataset(ds)
        if not ver["ok"]:
            raise ValueError(f"Uniform contract violation for {fname}: {ver['errors']}")
        png_bytes, hits, sealed = render_uniform_graph_png_bytes(
            ds,
            {"graph_type": ds["recommended_graph_type"]},
            width=width,
            height=height,
            scale=scale,
            use_cache=False,
        )
        fpath = dest / fname
        fpath.write_bytes(png_bytes)
        manifest.append({
            "file": str(fpath),
            "basename": fname,
            "plate_id": ds["plate_id"],
            "graph_type": ds["recommended_graph_type"],
            "bytes": len(png_bytes),
            "width_px": width * scale,
            "height_px": height * scale,
            "hit_count": len(hits),
            "dataset_receipt_sha384": sealed["receipt_sha384"],
            "file_sha384": hashlib.sha384(png_bytes).hexdigest(),
        })
    return manifest
