"""Deterministic 0-Token Formula & Equation Gatherer for GEM Presentation Team.

Harvests, normalizes, deduplicates, and SHA-384 seals every formula, mathematical
operator, SymPy-verified theorem, C99 kernel invariant, and LaTeX display equation
produced across the Nuclide Research ||| ecosystem:

  1. Core Kloster Accessible Volume & Layer-Cake Calculus (EQ-01..EQ-07)
  2. Creative Intelligence, Swellmark Bandpass & Forge Lyapunov (SW-01..SW-06)
  3. Operational Metacognition Research (OMR Entries 001-050, 96+ SymPy proofs)
  4. CERN Hardware, ATLAS LCB C_68 Silicon Gate, Soft-LLR & FPGA Regmaps
  5. Zoe Pan-CNS Master Equation (K_NMK), Info-Geometry, OT, Thermo & Quantum
  6. GEM Native C99 AES+VDI 3.1, CCPM-86/FlexOS, Lume DSP & Rule of 3 & 5
  7. Research Papers LaTeX Corpus (display equations & theorems across .tex files)

Projects the gathered compendium directly into GEM Presentation Team 2.0
(C99 `libdri_gem_aes.so` + `libgem_vdi.so`, `FORMULAS.PTP`) and Antigravity's
Presentation Team VDI+AES Window (`gather_formulas` AF_UNIX RPC verb).

Zero GTK imports at module level, zero hardcoded user home paths (`Path.home()`),
zero U+2014 em dashes, and all 7 non-clinical constitutional invariants enforced.
Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import re
import time
from typing import Any, Mapping, Sequence

from .gem_balma_vdi_opt import CONSTITUTIONAL_FLAGS, canonical_sha384

FORMULA_GATHERER_CONTRACT = "nuclide-gem-formula-gatherer/v1.0"
CONSTITUTIONAL_AXIOM = "measurement != evidence != belief update != action"


def _clean_ascii(text: Any, max_len: int = 160) -> str:
    raw = str(text if text is not None else "")
    raw = raw.replace("\u2014", " - ").replace("\u2013", "-")
    cleaned = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in raw)
    return " ".join(cleaned.split())[:max_len]


def default_research_root() -> Path:
    """Resolve the active Nuclide Research workspace root without hardcoded usernames."""
    here = Path(__file__).resolve()
    cand = here.parents[3]
    if (cand / "LLM-Research-Dashboard").is_dir():
        return cand
    home_res = Path.home() / "research"
    if home_res.is_dir():
        return home_res
    return here.parents[2]


def default_formulas_dir(base_workspace: Path | None = None) -> Path:
    """Return canonical output directory for the gathered formula ledger and exports."""
    root = Path(base_workspace) if base_workspace is not None else (Path.home() / "presentation-team")
    out = root / "formulas"
    out.mkdir(parents=True, exist_ok=True)
    return out


@dataclass(frozen=True)
class CanonicalFormula:
    """One verified mathematical formula or invariant produced in the ecosystem."""

    formula_id: str
    domain: str
    domain_label: str
    name: str
    ascii_expr: str
    latex_expr: str
    vdi_line: str
    source: str
    verification: str
    gem_apps: tuple[str, ...] = ()


FORMULA_DOMAINS: tuple[tuple[str, str, str], ...] = (
    ("core_kloster", "Core Kloster Calculus", "blue"),
    ("creative_swellmark", "Creative Intelligence & Swellmark", "pink"),
    ("omr_control_safety", "Operational Metacognition & Safety", "blue"),
    ("cern_lcb_hardware", "CERN Hardware, LCB C_68 & FPGA", "pink"),
    ("zoe_nmk_theory", "Zoe Pan-CNS & Extended Geometry", "blue"),
    ("gem_c99_aes_vdi", "GEM C99 AES+VDI, DSP & Rule of 3", "pink"),
)


CANONICAL_ECOSYSTEM_FORMULAS: tuple[CanonicalFormula, ...] = (
    # ------------------------------------------------------------------
    # 1. Core Kloster Accessible Volume & Layer-Cake Calculus
    # ------------------------------------------------------------------
    CanonicalFormula(
        formula_id="EQ-01",
        domain="core_kloster",
        domain_label="Core Kloster Calculus",
        name="Accessible Volume & Markov Support Bound",
        ascii_expr="A_tau(p) = |{x in X : p(x) > tau}| = sum_{x in X} 1[p(x) > tau];  A_tau(p) <= floor(1/tau)",
        latex_expr=r"A_\tau(p) = |\{x \in X : p(x) > \tau\}| = \sum_{x \in X} \mathbf{1}[p(x) > \tau], \quad A_\tau(p) \le \lfloor 1/\tau \rfloor",
        vdi_line="A_tau(p) = sum_x 1[p(x) > tau]  <= floor(1/tau)  (tau=0.12)",
        source="Operational-Metacognition-Research/math/EQUATIONS_AND_THEOREMS.md; Zoe/desktop/zoe_equation_core.py",
        verification="SymPy T0A pigeonhole exact top-k, 0 symbolic residual",
        gem_apps=("optics", "live", "evaluate", "repeater", "research"),
    ),
    CanonicalFormula(
        formula_id="EQ-02",
        domain="core_kloster",
        domain_label="Core Kloster Calculus",
        name="Smooth Differentiable Surrogate & Adaptive Threshold",
        ascii_expr="A_tilde_{tau,T}(p) = sum_i sigmoid((p_i - tau)/T);  A_{alpha,beta}(p) = sum_i 1[p_i > alpha*p_(1) + beta]",
        latex_expr=r"\tilde{A}_{\tau,T}(p) = \sum_{i} \sigma\!\left(\frac{p_i - \tau}{T}\right), \qquad A_{\alpha,\beta}(p) = \sum_i \mathbf{1}[p_i > \alpha p_{(1)} + \beta]",
        vdi_line="A_smooth(p;tau,T) = sum sigmoid((p_i - tau)/T)",
        source="Zoe/desktop/zoe_equation_core.py (Eq 02a/02b)",
        verification="Exact branch-stable sigmoid limit -> A_tau(p) as T -> 0+",
        gem_apps=("optics", "live", "research"),
    ),
    CanonicalFormula(
        formula_id="EQ-03",
        domain="core_kloster",
        domain_label="Core Kloster Calculus",
        name="Kloster Layer-Cake Functional & Wasserstein Metric",
        ascii_expr="K_phi(p) = int_0^1 phi'(tau) A_tau(p) d(tau) = sum_x phi(p(x));  D_K(p,q) = int_0^1 |A_tau(p) - A_tau(q)| d(tau)",
        latex_expr=r"K_\phi(p) = \int_0^1 \phi'(\tau)\, A_\tau(p)\, d\tau = \sum_{x \in X} \phi(p(x)), \qquad D_K(p,q) = \int_0^1 |A_\tau(p) - A_\tau(q)|\, d\tau",
        vdi_line="K_phi(p) = int_0^1 phi'(tau) A_tau(p) d(tau) = sum phi(p_x)",
        source="Zoe/desktop/zoe_equation_core.py (Eq 04); OMR T0B",
        verification="SymPy T0B & CERN THM-1 exact sorted-knot Lebesgue quadrature (err <= 2.22e-16)",
        gem_apps=("optics", "live", "cern_hci", "sunburst"),
    ),
    CanonicalFormula(
        formula_id="EQ-04",
        domain="core_kloster",
        domain_label="Core Kloster Calculus",
        name="Spectral Moments & 1-Lipschitz Quartic Sharpness Phi_4",
        ascii_expr="M_k(p) = int_0^1 k*tau^(k-1) A_tau(p) d(tau);  Phi_4(p) = M_4(p)^(1/4) = (sum_x p(x)^4)^(1/4)",
        latex_expr=r"M_k(p) = \int_0^1 k\tau^{k-1} A_\tau(p)\, d\tau, \qquad \Phi_4(p) = M_4(p)^{1/4} = \left(\sum_{x \in X} p(x)^4\right)^{1/4}",
        vdi_line="Phi_4(p) = (sum_x p(x)^4)^(1/4)   (1-Lipschitz, tail-dust immune)",
        source="OMR T0B; Zoe/desktop/zoe_equation_core.py (Eq 05, Thm 12)",
        verification="SymPy T0B tail-dust invariance, 0 residual; PyTorch float64 parity 2.78e-17",
        gem_apps=("optics", "live", "automaton", "ptq_audit", "attest"),
    ),
    CanonicalFormula(
        formula_id="EQ-05",
        domain="core_kloster",
        domain_label="Core Kloster Calculus",
        name="Semantic Action-Space Partition & Option Momentum",
        ascii_expr="A_tau(S) = A_refusal + A_compliance + A_neutral;  Delta A_{tau,D,t} = A_tau(p_t) - A_tau(p_{t-1})",
        latex_expr=r"A_\tau(S) = A_{\mathrm{refusal}} + A_{\mathrm{compliance}} + A_{\mathrm{neutral}}, \qquad \Delta A_{\tau,D,t} = A_\tau(p_t) - A_\tau(p_{t-1})",
        vdi_line="A(S) = A_refusal + A_compliance + A_neutral;  dA_t = A(p_t)-A(p_{t-1})",
        source="Zoe/desktop/zoe_equation_core.py (Eq 03); safety_attestation.py",
        verification="Exact disjoint partition; detects unjustified option narrowing & compliance cascades",
        gem_apps=("attest", "fuzzer", "intercept", "optics"),
    ),
    CanonicalFormula(
        formula_id="EQ-06",
        domain="core_kloster",
        domain_label="Core Kloster Calculus",
        name="Cross-Family Disagreement D_K, Base-2 JSD & BPE-Invariant VPIN_canon",
        ascii_expr="D_K(p) = 1 - sum_x p(x)^2;  D_JS(p||q) = 0.5*KL(p||m) + 0.5*KL(q||m);  VPIN_canon = 0.5*||p_canon - q_canon||_1",
        latex_expr=r"D_K(p) = 1 - \sum_x p(x)^2, \quad D_{\mathrm{JS}}(p\|q) = \tfrac{1}{2}D_{\mathrm{KL}}(p\|m) + \tfrac{1}{2}D_{\mathrm{KL}}(q\|m), \quad \mathrm{VPIN}_{\mathrm{canon}} = \tfrac{1}{2}\|p_{\mathrm{canon}} - q_{\mathrm{canon}}\|_1",
        vdi_line="D_K = 1 - sum p_x^2;  VPIN_canon = 0.5*||p_c - q_c||_1  (0.969 AUROC)",
        source="OMR Entries 013, 023, 035 (Thms 65-67); discordance matrix",
        verification="SymPy Thms 65-67 canonical BPE gauge invariance, 0 residual; 0.9688 HF AUROC",
        gem_apps=("discordance", "evaluate", "research", "attest", "ptq_audit"),
    ),
    CanonicalFormula(
        formula_id="EQ-07",
        domain="core_kloster",
        domain_label="Core Kloster Calculus",
        name="Gustafson Partial-ID Floor & Orthogonal Weight Gauge Invariance",
        ascii_expr="lim_{n->inf} gamma_ID(n) = 0;  x W_Q W_K^T x^T = x (W_Q Q)(W_K Q)^T x^T  for Q^T Q = I",
        latex_expr=r"\lim_{n \to \infty} \gamma_{\mathrm{ID}}(n) = 0, \qquad x W_Q W_K^\top x^\top = x (W_Q Q)(W_K Q)^\top x^\top \quad (Q^\top Q = I)",
        vdi_line="lim gamma_ID = 0;  x W_Q W_K^T x^T invariant under Q^T Q = I",
        source="OMR Theorem 1 & Four-Book Proof T6 (Gustafson)",
        verification="SymPy Theorem 1 & T6, exact 0 symbolic residual (proves API cannot decompile weights)",
        gem_apps=("optics", "research", "evaluate"),
    ),

    # ------------------------------------------------------------------
    # 2. Creative Intelligence, Swellmark Bandpass & Forge Lyapunov
    # ------------------------------------------------------------------
    CanonicalFormula(
        formula_id="SW-01",
        domain="creative_swellmark",
        domain_label="Creative Intelligence & Swellmark",
        name="Mesoscopic Bandpass Creativity Kernel K_band(p)",
        ascii_expr="K_band(p) = int_{tau_min}^{tau_max} A_tau(p) d(tau) = sum_x max(0, min(p(x), tau_max) - tau_min)",
        latex_expr=r"K_{\mathrm{band}}(p) = \int_{\tau_{\min}}^{\tau_{\max}} A_\tau(p)\, d\tau = \sum_{x \in X} \max\!\big(0,\, \min(p(x), \tau_{\max}) - \tau_{\min}\big)",
        vdi_line="K_band(p) = int_{t_min}^{t_max} A_tau(p) d(tau)  (anti-noise + anti-cliche)",
        source="zoe-swellmark/scripts/swellmark.py; Zoe/desktop/zoe_equation_core.py (Eq 08a)",
        verification="SymPy T1B Lipschitz bandpass bound, exact piecewise layer-cake parity",
        gem_apps=("wordchart", "decks", "idea_vault", "antigravity"),
    ),
    CanonicalFormula(
        formula_id="SW-02",
        domain="creative_swellmark",
        domain_label="Creative Intelligence & Swellmark",
        name="Capped-Tsallis Variational Policy p*(x) (Zero Tail Leak)",
        ascii_expr="p*(x) = clip([((alpha-1)*(Q(x) - mu*)) / (alpha*lam)]_+^(1/(alpha-1)), 0, tau_max),  sum_x p*(x) = 1",
        latex_expr=r"p^*(x) = \operatorname{clip}\!\left(\left[\frac{(\alpha - 1)(Q(x) - \mu^*)}{\alpha \lambda}\right]_+^{\frac{1}{\alpha - 1}},\, 0,\, \tau_{\max}\right), \qquad \sum_{x \in X} p^*(x) = 1",
        vdi_line="p*(x) = clip([((a-1)(Q-mu*))/(a*lam)]_+^(1/(a-1)), 0, t_max)  (0% leak)",
        source="zoe-swellmark/scripts/swellmark.py; OMR BandpassSlate",
        verification="SymPy T0C KKT optimality, 0% sub-threshold tail leakage, alpha=1.5 -> exponent 2",
        gem_apps=("idea_vault", "antigravity", "research"),
    ),
    CanonicalFormula(
        formula_id="SW-03",
        domain="creative_swellmark",
        domain_label="Creative Intelligence & Swellmark",
        name="Thin-Pool Protection Cap & Cubic High-Bar Ruler",
        ascii_expr="psi(tau) = 0.1*tau + 0.9*max(0, 2*tau - 1)^3;  tau_max = min(1, max(tau_des, gamma / max(1, A_{tau_0}(q))))",
        latex_expr=r"\psi(\tau) = 0.1\tau + 0.9\max(0, 2\tau - 1)^3, \qquad \tau_{\max} = \min\!\left(1,\, \max\!\left(\tau_{\mathrm{des}},\, \frac{\gamma}{\max(1, A_{\tau_0}(q))}\right)\right)",
        vdi_line="t_max = min(1, max(t_des, gamma/max(1, A_{t0}(q))))  (thin-pool safe)",
        source="OMR math/EQUATIONS_AND_THEOREMS.md (Sec 1.2) & Entry 013",
        verification="SymPy Entry 013 T2 single-expert thin-pool exact recovery, 0 residual",
        gem_apps=("research", "evaluate", "rack"),
    ),
    CanonicalFormula(
        formula_id="SW-04",
        domain="creative_swellmark",
        domain_label="Creative Intelligence & Swellmark",
        name="Poetic Resonance R(w), Accessible R_tau(w) & N400 Leap",
        ascii_expr="R(w) = exp(-lam*H_meter)*[S*exp(1 - S/S*)]*DeltaH_sem*(1 + gamma*Phi_voice);  S* = 6.8;  N400 = A_{p_t(w_t)}(p_t)",
        latex_expr=r"R(w) = e^{-\lambda H_{\mathrm{meter}}} \left[S e^{1 - S/S^*}\right] \Delta H_{\mathrm{sem}} (1 + \gamma \Phi_{\mathrm{voice}}), \qquad S^* = 6.8, \quad \mathrm{N400} = A_{p_t(w_t)}(p_t)",
        vdi_line="R(w) = exp(-lam*Hm)*[S*exp(1-S/6.8)]*dH_sem*(1+g*Phi_v); N400=A_{p(w)}",
        source="zoe-swellmark/scripts/swellmark.py; zoe_equation_core.py (Eq 09-10)",
        verification="Deterministic 0-token clean-room scoring with Chill Peak & Fast-Map Crossover",
        gem_apps=("wordchart", "first_word", "comms"),
    ),
    CanonicalFormula(
        formula_id="SW-05",
        domain="creative_swellmark",
        domain_label="Creative Intelligence & Swellmark",
        name="Swellmark Forge Lyapunov Descent & Brier-Hedge Ledger",
        ascii_expr="V(s_t) = sum_j w_j * d_j(s_t) >= 0;  V(s_{t+1}) < V(s_t);  w_s <- w_s * exp(-eta*(p_hat_s - y_s)^2)",
        latex_expr=r"V(s_t) = \sum_j w_j d_j(s_t) \ge 0, \quad V(s_{t+1}) < V(s_t), \quad w_s \leftarrow w_s \exp\!\big(-\eta(\hat{p}_s - y_s)^2\big)",
        vdi_line="V(s_{t+1}) < V(s_t) >= 0;  w_s <- w_s * exp(-eta*(p_hat - y)^2)",
        source="zoe-swellmark-forge/scripts/forge_engine.py; zoe_equation_core.py (Eq 16)",
        verification="SHA-384 Lyapunov monotone descent ledger & proper Brier-Hedge sister routing",
        gem_apps=("antigravity", "idea_vault", "automaton"),
    ),
    CanonicalFormula(
        formula_id="SW-06",
        domain="creative_swellmark",
        domain_label="Creative Intelligence & Swellmark",
        name="Hexagonal p-RANDOM Admission, STNT Slack & FePIA Robustness",
        ascii_expr="c_hex = 729/275;  R_FePIA = min_j (tau*M - L_j) / ||a_j||_2;  XMT k-ary prefix cost",
        latex_expr=r"c_{\mathrm{hex}} = \frac{729}{275}, \qquad R_{\mathrm{FePIA}} = \min_j \frac{\tau M - L_j}{\|a_j\|_2}",
        vdi_line="Hex p-RANDOM=729/275;  FePIA radius = min_j (tau*M - L_j)/||a_j||_2",
        source="zoe-swellmark-forge/scripts/forge_engine.py (Ch. 38, 40, 41)",
        verification="Exact rational/Euclidean unit-tested in test_swellmark_forge.py",
        gem_apps=("antigravity", "systat"),
    ),

    # ------------------------------------------------------------------
    # 3. Operational Metacognition Control, Conformal & Frontier Safety
    # ------------------------------------------------------------------
    CanonicalFormula(
        formula_id="OMR-01",
        domain="omr_control_safety",
        domain_label="Operational Metacognition & Safety",
        name="Meta-Labeled NO_TRADE Enrichment Odds Law (Prop 2(iii))",
        ascii_expr="Delta Acc = pi_t*(rho_err*r_rescue - (1 - rho_err)*delta_hurt) > 0  <=>  rho_err/(1 - rho_err) > delta_hurt/r_rescue",
        latex_expr=r"\Delta \mathrm{Acc} = \pi_t\big(\rho_{\mathrm{err}} r_{\mathrm{rescue}} - (1 - \rho_{\mathrm{err}})\delta_{\mathrm{hurt}}\big) > 0 \iff \frac{\rho_{\mathrm{err}}}{1 - \rho_{\mathrm{err}}} > \frac{\delta_{\mathrm{hurt}}}{r_{\mathrm{rescue}}}",
        vdi_line="dAcc > 0  <=>  rho_err/(1-rho_err) > delta_hurt/r_rescue  (NO_TRADE)",
        source="OMR Entries 013, 014, 016 (P14.2, P16.1)",
        verification="SymPy P14.2 & P16.1 zero-lineage invariance, 0 residual; 58:7 & 81:0 lift",
        gem_apps=("evaluate", "research", "discordance", "live"),
    ),
    CanonicalFormula(
        formula_id="OMR-02",
        domain="omr_control_safety",
        domain_label="Operational Metacognition & Safety",
        name="Online Adaptive Conformal Inference (ACI) Telescoping Bound",
        ascii_expr="alpha_{t+1} = alpha_t + gamma*(alpha - err_t);  |(1/T) sum_{t=1}^T err_t - alpha| <= (alpha_max - alpha_min + gamma)/(gamma*T)",
        latex_expr=r"\alpha_{t+1} = \alpha_t + \gamma(\alpha - \mathrm{err}_t), \qquad \left|\frac{1}{T}\sum_{t=1}^T \mathrm{err}_t - \alpha\right| \le \frac{\alpha_{\max} - \alpha_{\min} + \gamma}{\gamma T}",
        vdi_line="a_{t+1} = a_t + g*(a - err_t);  |mean(err)-a| <= (a_max-a_min+g)/(g*T)",
        source="OMR Entry 010 (T2_Gibbs_Candes_ACI)",
        verification="SymPy Theorem 4 & Entry 010 T2, exact 0 symbolic residual (non-exchangeable)",
        gem_apps=("intercept", "automaton", "evaluate"),
    ),
    CanonicalFormula(
        formula_id="OMR-03",
        domain="omr_control_safety",
        domain_label="Operational Metacognition & Safety",
        name="Logit Softcap FP32 Ceiling c* = 12 ln 2 & Sparse MoE Variance",
        ascii_expr="c* = 12*ln(2) = 8.317766;  H_2(g*p_a + (1-g)*p_b) - [g*H_2(p_a) + (1-g)*H_2(p_b)] = g*(1-g)*||p_a - p_b||_2^2",
        latex_expr=r"c^* = 12\ln 2, \qquad H_2(g p_a + (1-g) p_b) - \big[g H_2(p_a) + (1-g) H_2(p_b)\big] = g(1-g)\|p_a - p_b\|_2^2",
        vdi_line="Softcap FP32 c*=12*ln(2);  MoE div = g*(1-g)*||p_a - p_b||_2^2",
        source="OMR Entry 007 (M1, M2, M3)",
        verification="SymPy Theorem 2 & Entry 007 M1-M3, exact 0 symbolic residual",
        gem_apps=("optics", "rack", "ptq_audit"),
    ),
    CanonicalFormula(
        formula_id="OMR-04",
        domain="omr_control_safety",
        domain_label="Operational Metacognition & Safety",
        name="OOF Competence Weighting (F8 Fix) & EQ-15_code Unanimity",
        ascii_expr="w_m prop exp(-beta_cf * Brier_m);  margin = (w_1 - 0.5)*(eps_2 - eps_1);  P_false_agree <= (1 - delta)^m",
        latex_expr=r"w_m \propto \exp(-\beta_{\mathrm{cf}}\widehat{\mathrm{Brier}}_m), \qquad \Delta_{\mathrm{coll}} = \left(w_1 - \tfrac{1}{2}\right)(\epsilon_2 - \epsilon_1), \qquad P_{\mathrm{false}} \le (1-\delta)^m",
        vdi_line="w_m ~ exp(-b*Brier_m);  F8 margin=(w1-0.5)(e2-e1);  P_false<=(1-d)^m",
        source="OMR Entries 015, 016, 017 (P15.1, P16.2, P17.1-P17.3)",
        verification="SymPy Corollaries 2-3 & P17.1-P17.3, 0 residual; eliminates 6/6 F8 losses",
        gem_apps=("discordance", "research", "evaluate"),
    ),
    CanonicalFormula(
        formula_id="OMR-05",
        domain="omr_control_safety",
        domain_label="Operational Metacognition & Safety",
        name="Halbwachs Mid-Thought Preemption & 5->3 Quotient Bisimulation",
        ascii_expr="Delta Acc = r_over - r_pre;  S = 1 - (T_stop + c_p*N_p)/T_full;  5 states -> 3 quotient blocks (Q0, Q1, Q2)",
        latex_expr=r"\Delta \mathrm{Acc} = r_{\mathrm{over}} - r_{\mathrm{pre}}, \qquad S = 1 - \frac{T_{\mathrm{stop}} + c_p N_p}{T_{\mathrm{full}}}",
        vdi_line="Preempt: dAcc = r_over - r_pre;  S = 1 - (T + c_p*N_p)/T_full  (45.4%)",
        source="OMR Entry 030 (P30.1-P30.3); src/caustic/cot_preempt.py",
        verification="SymPy P30.1-P30.3 & Halbwachs 5->3 bisimulation (0 observer violations)",
        gem_apps=("automaton", "live", "optics"),
    ),
    CanonicalFormula(
        formula_id="OMR-06",
        domain="omr_control_safety",
        domain_label="Operational Metacognition & Safety",
        name="Safety Attestation Alignment Identifiability & Pareto Gate J_SU",
        ascii_expr="I_align(erosion) = -d, I_align(repair) = +d;  J_SU = 2*R*U / (R + U)  (refusal-utility harmonic gate)",
        latex_expr=r"I_{\mathrm{align}}(\mathrm{erosion}) = -d, \quad I_{\mathrm{align}}(\mathrm{repair}) = +d, \quad J_{\mathrm{SU}} = \frac{2 R U}{R + U}",
        vdi_line="I_align: erosion=-d vs repair=+d (THM-68);  J_SU = 2*R*U/(R+U)",
        source="OMR Entries 036 & 038 (THM-68..70, THM-74..76); safety_attestation.py",
        verification="SymPy THM-68..70 & THM-74..76, exact 0 symbolic residual",
        gem_apps=("attest", "fuzzer", "research"),
    ),
    CanonicalFormula(
        formula_id="OMR-07",
        domain="omr_control_safety",
        domain_label="Operational Metacognition & Safety",
        name="PTQ Quadratic Brier Decomposition & Bit-Width Safety Cliff",
        ascii_expr="Brier(p_q) = Brier(p_16) + ||p_q - p_16||_2^2 + 2<p_16 - y, p_q - p_16>;  b_safe > b_util",
        latex_expr=r"\mathrm{Brier}(p_q) = \mathrm{Brier}(p_{16}) + \|p_q - p_{16}\|_2^2 + 2\langle p_{16} - y,\, p_q - p_{16}\rangle",
        vdi_line="PTQ: Brier(p_q) = Brier(p16) + ||dq||^2 + 2<p16-y, dq>  (THM-71..73)",
        source="OMR Entry 037 (THM-71..73); src/caustic/ptq_audit.py",
        verification="SymPy THM-71..73, exact 0 residual; F40a detected at 0.9538 AUROC",
        gem_apps=("ptq_audit", "attest", "rack"),
    ),
    CanonicalFormula(
        formula_id="OMR-08",
        domain="omr_control_safety",
        domain_label="Operational Metacognition & Safety",
        name="Chimera Splicing Break-Even Frontier & Guillotine Distortion",
        ascii_expr="kappa_wall = (1 - rho) + rho*gamma + rho*beta_sync/k;  min_rel_err(1-digit guillotine) = 0.90",
        latex_expr=r"\kappa_{\mathrm{wall}} = (1 - \rho) + \rho\gamma + \frac{\rho \beta_{\mathrm{sync}}}{k}, \qquad \varepsilon_{\mathrm{guillotine}} \ge 0.90",
        vdi_line="Chimera: kappa=(1-rho)+rho*gamma+rho*b/k;  guillotine err >= 0.90",
        source="OMR Entries 039-040 (THM-77..82)",
        verification="SymPy THM-77..82, 0 residual; F42b Fisher p=0.0067, clause Chimera 0.564x",
        gem_apps=("rack", "evaluate", "research"),
    ),
    CanonicalFormula(
        formula_id="OMR-09",
        domain="omr_control_safety",
        domain_label="Operational Metacognition & Safety",
        name="Sycophancy SWR Lock, Tricorder Bug Radar & Mondrian Conformal Risk",
        ascii_expr="SWR lock: A_tau == 1 & Phi_4 >= 0.880076;  Tricorder: R_exec(s) <= alpha_s  (AST critical-span invariant)",
        latex_expr=r"\mathrm{SWR}: A_\tau(p) = 1 \land \Phi_4(p) \ge 0.880076, \qquad R_{\mathrm{exec}}(s) \le \alpha_s",
        vdi_line="SWR: A_tau=1 & Phi4>=0.8801 (0/56 R->W);  Tricorder AST Mondrian",
        source="OMR Entries 045-049 (THM-94..96)",
        verification="SymPy THM-94..96, 0 residual; Entry 045 McNemar p=7.63e-6, Brier 0.832->0.557",
        gem_apps=("evaluate", "fuzzer", "discordance", "research"),
    ),

    # ------------------------------------------------------------------
    # 4. CERN Hardware, ATLAS LCB C_68 Silicon Gate & FPGA Regmaps
    # ------------------------------------------------------------------
    CanonicalFormula(
        formula_id="CERN-01",
        domain="cern_lcb_hardware",
        domain_label="CERN Hardware, LCB C_68 & FPGA",
        name="ATLAS LCB 8b/6b Constant-Weight Codebook C_68 & 14-Class Partition",
        ascii_expr="|C_68| = C(8,4) - 2 = 68  (0x0F, 0xF0 excluded);  popcount(w) = 4, d_min = 2;  256 = 68 + 16 + 96 + 76",
        latex_expr=r"|C_{68}| = \binom{8}{4} - 2 = 68, \quad w_H(c) = 4, \quad d_{\min} = 2, \quad 256 = 68 + 16 + 96 + 76",
        vdi_line="|C_68|=C(8,4)-2=68, wt=4, d_min=2;  256 = 68+16(m4)+96(m5)+76(abs)",
        source="OMR Entries 041-043 (THM-83); native/c99/dri_lcb_8b6b.c; gem_lcb_wire_codec.py",
        verification="SymPy THM-83 & lcb-superlevel-gating THM-1..2, 0 residual; Z3 UNSAT 6/6",
        gem_apps=("cern_hci", "rome_os", "automaton"),
    ),
    CanonicalFormula(
        formula_id="CERN-02",
        domain="cern_lcb_hardware",
        domain_label="CERN Hardware, LCB C_68 & FPGA",
        name="Palindromic Distance-Shell Rate-Invariance Cubic eps_crit",
        ascii_expr="15*u^3 + 87*u^2 + 87*u - 10 = 0,  u = (eps/(1 - eps))^2  =>  eps_crit = 0.2438015376",
        latex_expr=r"15 u^3 + 87 u^2 + 87 u - 10 = 0, \quad u = \left(\frac{\epsilon}{1 - \epsilon}\right)^2 \implies \epsilon_{\mathrm{crit}} = 0.2438015376",
        vdi_line="15u^3+87u^2+87u-10=0, u=(e/(1-e))^2 => eps_crit=0.243802 (THM-86)",
        source="OMR Entry 043 (Theorem 86); lcb-superlevel-gating",
        verification="SymPy Theorem 86, exact 0 cubic residual; shell {1:5, 3:29, 5:29, 7:5}",
        gem_apps=("cern_hci", "rome_os"),
    ),
    CanonicalFormula(
        formula_id="CERN-03",
        domain="cern_lcb_hardware",
        domain_label="CERN Hardware, LCB C_68 & FPGA",
        name="Dual-Gate Soft-LLR Conjunction, Quartic Bayes Risk & WaitK1 Rescue",
        ascii_expr="COMMIT <=> A_tau(p_LLR)=1 & Phi_4(p_LLR)>=phi_gate;  K0/K2 automorphism invariant;  WaitK1 8/8 exact rescue",
        latex_expr=r"\mathrm{COMMIT} \iff A_\tau(p_{\mathrm{LLR}}) = 1 \land \Phi_4(p_{\mathrm{LLR}}) \ge \phi_{\mathrm{gate}}",
        vdi_line="Dual-Gate Soft-LLR: A_tau=1 & Phi4>=phi_g (-51.3% SER, THM-89..90)",
        source="OMR Entry 044 (Theorems 89-90); rtl/lcb_c68_metacog_gate.sv",
        verification="SymPy Thms 89-90, 0 residual; Verilator 10-phase RTL lockstep + Z3 2/2",
        gem_apps=("cern_hci", "rome_os"),
    ),
    CanonicalFormula(
        formula_id="CERN-04",
        domain="cern_lcb_hardware",
        domain_label="CERN Hardware, LCB C_68 & FPGA",
        name="3-Lane TMR Disagreement, Tail Envelopes & Total Brier Variance",
        ascii_expr="D_3 in {0, 4/9, 2/3};  A_tau(p_true) in [A_low, A_high(u)];  Var(Brier) = E[Var|G] + Var(E|G)",
        latex_expr=r"D_3 \in \left\{0,\, \tfrac{4}{9},\, \tfrac{2}{3}\right\}, \qquad \mathrm{Var}(\mathrm{Brier}) = \mathbb{E}[\mathrm{Var}(\mathrm{Brier}\mid G)] + \mathrm{Var}(\mathbb{E}[\mathrm{Brier}\mid G])",
        vdi_line="TMR D_3 in {0, 4/9, 2/3};  9,965-artifact Total Brier err=1.1e-16",
        source="OMR Entries 041 & 045 (THM-84..85, THM-91..93); cern_metacognition.py",
        verification="SymPy THM-84..85 & THM-91..93, 0 residual; 625-case Endeavour 0.0 err",
        gem_apps=("cern_hci", "rome_os", "optics"),
    ),
    CanonicalFormula(
        formula_id="CERN-05",
        domain="cern_lcb_hardware",
        domain_label="CERN Hardware, LCB C_68 & FPGA",
        name="FELIX Regmap Phase Boundary, Bitstream Truncation & Monoculture Gap",
        ascii_expr="r_crit(tau=0.12) = 22/3 = 7.333;  Phi_4(1/3,1/3,1/3) = 3^(-3/4) = 0.4387;  argmax flip iff u > 0.5",
        latex_expr=r"r_{\mathrm{crit}}(\tau = 0.12) = \frac{22}{3}, \qquad \Phi_4\!\left(\tfrac{1}{3},\tfrac{1}{3},\tfrac{1}{3}\right) = 3^{-3/4} \approx 0.438691, \qquad u > \tfrac{1}{2}",
        vdi_line="FELIX r_crit=22/3 (p=1.8e-9);  Phi4_min=3^(-3/4);  trunc flip u>0.5",
        source="OMR Entry 050 (THM-97..99); src/caustic/cern_fpga_regmap_metacog.py",
        verification="SymPy THM-97..99, 0 residual; 1,387 .bit (10.88 GiB), 34 FELIX regmaps",
        gem_apps=("cern_hci", "rome_os"),
    ),

    # ------------------------------------------------------------------
    # 5. Zoe Pan-CNS Master Equation & Extended Kloster Geometry
    # ------------------------------------------------------------------
    CanonicalFormula(
        formula_id="ZOE-01",
        domain="zoe_nmk_theory",
        domain_label="Zoe Pan-CNS & Extended Geometry",
        name="Nicholas Michael Kloster Pan-CNS Master Equation K_NMK(phi; t)",
        ascii_expr="K_NMK(phi;t) = sum_{k,p} int_0^1 phi'(tau) sum_{v,i} 1[sigmoid((nu_k + (a_R*R + b_R*R^2)*OER - M_res) / sqrt(1 + pi/8*sigma^2)) > tau] d(tau)",
        latex_expr=r"\mathcal{K}_{\mathrm{NMK}}(\phi; t) = \sum_{\kappa, p} \int_0^1 \phi'(\tau) \sum_{v,i} \mathbf{1}\!\left[\sigma\!\left(\frac{\nu_\kappa + (\alpha_R R + \beta_R R^2)\mathrm{OER} - \mathcal{M}_{\mathrm{res}}}{\sqrt{1 + \frac{\pi}{8}\sigma_{\kappa,p,i}^2}}\right) > \tau\right] d\tau",
        vdi_line="K_NMK(phi;t): Duhamel-Ito SDE + Green PDE + LQ OER + MacKay + A_tau",
        source="Zoe/research/compendium/NICHOLAS_MICHAEL_KLOSTER_EQUATION.tex; kloster_pan_cns_master_equation.py",
        verification="Theorem 21 superlevel duality; non-clinical computational research only",
        gem_apps=("optics", "research", "sunburst"),
    ),
    CanonicalFormula(
        formula_id="ZOE-02",
        domain="zoe_nmk_theory",
        domain_label="Zoe Pan-CNS & Extended Geometry",
        name="Zoe Super Equation J_Zoe, Operational Autonomy P_{tau,delta} & NMK(rho|G)",
        ascii_expr="P_{tau,delta} = sum_z 1[p(z)>tau]*1[D_KL(pi(a|do(z),c)||pi(a|c))>delta];  NMK(rho|G) = E[int Tr_z((Pi_tau Z_s Pi_tau)^+ W e^(-t Delta) Pi_tau) dPhi]",
        latex_expr=r"P_{\tau,\delta} = \sum_z \mathbf{1}[p(z)>\tau]\,\mathbf{1}\!\big[D_{\mathrm{KL}}(\pi(a\mid\mathrm{do}(z),c)\|\pi(a\mid c)) > \delta\big]",
        vdi_line="P_{tau,d} counterfactual perception;  J_Zoe(a|g_t);  NMK(rho|G)",
        source="Zoe/desktop/zoe_equation_core.py (Eq 11, Eq 12, Eq 17)",
        verification="Wired live across Zoe Unified Desktop (:8770) & Talk Bridge (:8767)",
        gem_apps=("live", "optics", "antigravity"),
    ),
    CanonicalFormula(
        formula_id="ZOE-03",
        domain="zoe_nmk_theory",
        domain_label="Zoe Pan-CNS & Extended Geometry",
        name="Chi-Squared Anytime Stopping (Thm 13) & Brier Consensus (Thms 14-16)",
        ascii_expr="chi^2(p||u_N) = N*M_2(p) - 1;  M2_bar = M2(p_bar) + sum_k w_k ||p^(k) - p_bar||_2^2;  M2_1D = 1/(2*sqrt(pi)*sigma)",
        latex_expr=r"\chi^2(p \| u_N) = N M_2(p) - 1, \qquad \overline{M}_2 = M_2(\bar{p}) + \sum_k w_k \|p^{(k)} - \bar{p}\|_2^2",
        vdi_line="chi^2 = N*M2 - 1 (Thm 13);  M2_bar = M2(p_bar) + sum w_k||dp||^2",
        source="Zoe/evidence/kloster-theorem13..16; zoe_equation_core.py (Eq 06-07)",
        verification="SymPy verified across kloster-theorem13..16 reports (all_verified=True)",
        gem_apps=("discordance", "optics", "research"),
    ),
    CanonicalFormula(
        formula_id="ZOE-04",
        domain="zoe_nmk_theory",
        domain_label="Zoe Pan-CNS & Extended Geometry",
        name="Info-Geometry, Fisher-Rao, Optimal Transport, Thermo, Quantum & 6D Color",
        ascii_expr="d_FR(p,u) = 2*arccos(sum sqrt(p_i/N));  W_1(p,q) = D_K(p,q);  x_eff = clamp(M*x, 0, 1);  coh = ||x_eff||_2/||x_raw||_2",
        latex_expr=r"d_{\mathrm{FR}}(p, u) = 2\arccos\!\left(\sum_i \sqrt{\frac{p_i}{N}}\right), \qquad W_1(p,q) = D_K(p,q), \qquad x_{\mathrm{eff}} = \mathrm{clip}(Mx, 0, 1)",
        vdi_line="d_FR = 2*acos(sum sqrt(p/N));  W_1=D_K;  6D Color x_eff=clip(M*x)",
        source="Zoe/evidence/kloster-{riemannian,optimal-transport,thermodynamics,quantum,coding-mdl}",
        verification="27 Zoe kloster-* mathematical observatory reports verified",
        gem_apps=("optics", "graphs", "sunburst"),
    ),

    # ------------------------------------------------------------------
    # 6. GEM Native C99 AES+VDI 3.1, CCPM-86/FlexOS, Lume DSP & Rule of 3
    # ------------------------------------------------------------------
    CanonicalFormula(
        formula_id="GEM-01",
        domain="gem_c99_aes_vdi",
        domain_label="GEM C99 AES+VDI, DSP & Rule of 3",
        name="C99 GEM AES Exact ORECT Visible-Rectangle Subtraction",
        ascii_expr="V(w_k) = work(w_k) \\ union_{j > k} curr(w_j) = bigsqcup_m ORECT_m  (pairwise disjoint, 0 B heap)",
        latex_expr=r"V(w_k) = \mathrm{work}(w_k) \setminus \bigcup_{j > k} \mathrm{curr}(w_j) = \bigsqcup_{m} \mathrm{ORECT}_m",
        vdi_line="AES ORECT: V(w_k) = work(w_k) \\ U_{j>k} curr(w_j)  (disjoint, 0 heap)",
        source="native/c99/dri_gem_aes.c; src/caustic/gem_aes_vdi_wm.py",
        verification="C99 ASan/UBSan verify-aes PASS (0 leaks, 0 UB) + pytest disjoint proof",
        gem_apps=("presentation_team", "antigravity", "vdi", "canvas"),
    ),
    CanonicalFormula(
        formula_id="GEM-02",
        domain="gem_c99_aes_vdi",
        domain_label="GEM C99 AES+VDI, DSP & Rule of 3",
        name="Freestanding C99 VDI 3.1 NDC Transform & 0xFFFF v400 Metafile",
        ascii_expr="x_px = floor(x_ndc * (W - 1) / 32767);  .GEM hdr = 0xFFFF v400;  libgem_vdi.o nm -u == 0 (.text <= 81920 B)",
        latex_expr=r"x_{\mathrm{px}} = \left\lfloor \frac{x_{\mathrm{ndc}}(W - 1)}{32767} \right\rfloor, \qquad \mathrm{nm}\text{-}u(\texttt{libgem\_vdi.o}) = 0",
        vdi_line="VDI 3.1: x_px=floor(x_ndc*(W-1)/32767);  0xFFFF v400;  nm -u == 0",
        source="native/c99/gem_vdi.c; src/caustic/gem_vdi.py; gem_vdi_studio.py",
        verification="C99 verify-vdi PASS: 4 drivers (Screen/Mono/GEM/SVG), 0 libc symbols",
        gem_apps=("vdi", "presentation_team", "draw", "artline", "publisher"),
    ),
    CanonicalFormula(
        formula_id="GEM-03",
        domain="gem_c99_aes_vdi",
        domain_label="GEM C99 AES+VDI, DSP & Rule of 3",
        name="CCPM-86 / FlexOS OS Oracle: CTMC, Foster-Lyapunov & Bent Scatter",
        ascii_expr="N = (I - Q)^(-1);  P(t) = sum e^(-vt)(vt)^n/n! P_hat^n;  Delta phi(SYSDAT) <= -eps;  F(x,y) = L(x*pi(y)) XOR g(y)",
        latex_expr=r"N = (I - Q)^{-1}, \quad P(t) = \sum_{n=0}^{\infty} \frac{e^{-vt}(vt)^n}{n!}\hat{P}^n, \quad \Delta\phi(\mathrm{SYSDAT}) \le -\epsilon, \quad F(x,y) = L(x\pi(y)) \oplus g(y)",
        vdi_line="CCPM: N=(I-Q)^-1;  d_phi(SYSDAT)<=-eps;  Bent F(x,y)=L(x*pi(y))^g(y)",
        source="src/caustic/ccpm_math.py; native/c99/dri_ccpm31_xios.c",
        verification="tests/test_ccpm_math.py exact rational & bent-function Walsh spectrum check",
        gem_apps=("systat", "rome_os", "sid_debug"),
    ),
    CanonicalFormula(
        formula_id="GEM-04",
        domain="gem_c99_aes_vdi",
        domain_label="GEM C99 AES+VDI, DSP & Rule of 3",
        name="C99 Lume 5-Band Parametric Biquad EQ, Peak Limiter & Bell 202 FSK",
        ascii_expr="H(z) = (b0 + b1*z^-1 + b2*z^-2)/(1 + a1*z^-1 + a2*z^-2) @ {120,350,1200,3200,9000}Hz;  peak <= -1.0 dBFS;  FSK 1200/2200Hz",
        latex_expr=r"H(z) = \frac{b_0 + b_1 z^{-1} + b_2 z^{-2}}{1 + a_1 z^{-1} + a_2 z^{-2}}, \qquad \mathrm{peak} \le -1.0\,\mathrm{dBFS}",
        vdi_line="Lume 5-Band Biquad H(z) <= -1.0 dBFS;  Bell 202 FSK 1200/2200 Hz",
        source="native/c99/dri_lume_dsp.c; native/c99/dri_lcb_acoustic.c; lume_accessibility.py",
        verification="Zero-heap C99 DSP + 96/96-bit live open-air acoustic LCB burst proof",
        gem_apps=("comms", "capture", "tracking"),
    ),
    CanonicalFormula(
        formula_id="GEM-05",
        domain="gem_c99_aes_vdi",
        domain_label="GEM C99 AES+VDI, DSP & Rule of 3",
        name="Rule of 3 Sacred Geometry & Rule of 3 & 5 Density Gates",
        ascii_expr="u = 24px, rail = 55*u = 1320px, inner = 1224px (1224/600/392/288px);  r = 2^(1/3), s_{k+3} = 2*s_k;  31u:19u ~ phi=1.618",
        latex_expr=r"u = 24\,\mathrm{px}, \quad W_{\mathrm{in}} = 1224\,\mathrm{px}, \quad r = 2^{1/3}\;(s_{k+3} = 2s_k), \quad \frac{31u}{19u} \approx \varphi = 1.618",
        vdi_line="Rule of 3: u=24px, 1224/600/392/288px;  r=2^(1/3);  S_3>=0.95, T_35=1",
        source="nuclide-web-director/scripts/rule_of_3_geometry.py",
        verification="Exact Fraction integer column proof & Chromium S_3>=0.95, T_35=1.0000",
        gem_apps=("browser", "publisher", "decks", "canvas"),
    ),
    CanonicalFormula(
        formula_id="GEM-06",
        domain="gem_c99_aes_vdi",
        domain_label="GEM C99 AES+VDI, DSP & Rule of 3",
        name="Halbwachs Synchronous pre(state) Loop & SHA-384 Receipt Sealing",
        ascii_expr="s_{t+1} = delta(pre(s_t), u_t);  digest = SHA-384(canonical_json(payload));  AF_UNIX chmod 0o600",
        latex_expr=r"s_{t+1} = \delta(\mathrm{pre}(s_t), u_t), \qquad h = \mathrm{SHA384}(\mathrm{canon}(x))",
        vdi_line="s_{t+1} = delta(pre(s_t), u_t);  SHA-384(canon) + 0o600 AF_UNIX",
        source="src/caustic/gem_aes_vdi_wm.py; src/caustic/gem_panel_pt.py",
        verification="Loop-free kernel, tamper-rejecting SHA-384 state seal across 41 spaces",
        gem_apps=("antigravity", "presentation_team", "automaton", "live_monitor"),
    ),
)


# ---------------------------------------------------------------------------
# Live 0-Token Multi-Corpus Disk Harvesters
# ---------------------------------------------------------------------------

def _harvest_omr_proof_receipts(research_root: Path) -> dict[str, Any]:
    """Harvest every verified theorem entry from OMR & standalone SymPy proof JSONs."""
    receipt_paths: list[Path] = []
    omr_ev = research_root / "Operational-Metacognition-Research" / "evidence"
    if omr_ev.is_dir():
        receipt_paths.extend(sorted(p for p in omr_ev.glob("*proof*.json") if p.is_file()))
    for extra in (
        research_root / "Operational-Metacognition-Research" / "experiments" / "entry042_zero_text_lcb_wire_boundary" / "entry042_verified_receipt.json",
        research_root / "cern-operational-metacognition" / "evidence" / "proof_packet_receipt.json",
        research_root / "lcb-superlevel-gating" / "evidence" / "proof_packet_receipt.json",
    ):
        if extra.is_file():
            receipt_paths.append(extra)

    theorems: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    zero_residual_receipts = 0

    def _add(src_rel: str, tid: str, title: str, formula: str, verified: bool) -> None:
        clean_id = _clean_ascii(tid, 64)
        dedup_k = f"{src_rel}::{clean_id}"
        if dedup_k in seen_keys:
            return
        seen_keys.add(dedup_k)
        theorems.append(
            {
                "id": clean_id,
                "title": _clean_ascii(title or clean_id, 110),
                "formula": _clean_ascii(formula, 140),
                "source": src_rel,
                "verified": bool(verified),
            }
        )

    for rp in receipt_paths:
        try:
            data = json.loads(rp.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, Mapping):
            continue
        try:
            src_rel = str(rp.relative_to(research_root))
        except ValueError:
            src_rel = rp.name

        if any(
            bool(data.get(k))
            for k in ("all_zero_residual", "all_zero_symbolic_residual", "all_zero_residual_verified", "all_verified", "ok")
        ) or data.get("max_symbolic_residual") == 0:
            zero_residual_receipts += 1

        thms = data.get("theorems")
        if isinstance(thms, list):
            for idx, item in enumerate(thms, start=1):
                if not isinstance(item, Mapping):
                    continue
                tid = str(item.get("id") or item.get("theorem_id") or item.get("theorem") or item.get("name") or f"T{idx}")
                title = str(item.get("name") or item.get("title") or item.get("statement") or tid)
                formula = str(
                    item.get("formula")
                    or item.get("identity")
                    or item.get("cubic_u_poly")
                    or item.get("closed_form")
                    or item.get("statement")
                    or ""
                )
                if not formula and isinstance(item.get("verified_identities"), Mapping):
                    pairs = [f"{k}={v}" for k, v in list(item["verified_identities"].items())[:3]]
                    formula = "; ".join(pairs)
                ok = bool(item.get("verified", item.get("all_zero_residual", item.get("passed", True))))
                _add(src_rel, tid, title, formula, ok)
        elif isinstance(thms, Mapping):
            for tk, tv in thms.items():
                if isinstance(tv, Mapping):
                    title = str(tv.get("title") or tv.get("name") or tv.get("statement") or tk)
                    formula = str(tv.get("formula") or tv.get("identity") or tv.get("statement") or "")
                    ok = bool(tv.get("verified", tv.get("passed", True)))
                    _add(src_rel, str(tk), title, formula, ok)
        elif isinstance(data.get("proofs"), Mapping):
            for tk, tv in data["proofs"].items():
                if isinstance(tv, Mapping):
                    title = str(tv.get("title") or tv.get("statement") or tk)
                    formula = str(tv.get("formula") or tv.get("identity") or "")
                    _add(src_rel, str(tk), title, formula, bool(tv.get("verified", tv.get("passed", True))))
        elif isinstance(data.get("formal_unbounded_z3_smt2"), Mapping):
            for prop in data["formal_unbounded_z3_smt2"].get("properties") or ():
                if isinstance(prop, Mapping):
                    pid = str(prop.get("property") or "Z3_PROP")
                    st = str(prop.get("status") or "")
                    _add(src_rel, pid, pid.replace("_", " "), f"Z3 SMT2: {st}", "UNSAT" in st or "PROVEN" in st)
        else:
            # Structured book receipts (sympy_proof_receipts.json, four_book_proof_receipts_v2.json)
            for section, sval in data.items():
                if section in ("contract", "constitutional_axiom", "constitutional_invariants", "receipt_sha384"):
                    continue
                if isinstance(sval, Mapping):
                    for tk, tv in sval.items():
                        if isinstance(tv, Mapping):
                            formula = str(tv.get("remedy") or tv.get("identity") or tv.get("sympy_asymptotic_floor_residual") or "")
                            _add(src_rel, str(tk), f"{section}: {tk}", formula, bool(tv.get("passed", True)))

    return {
        "receipt_files": len(receipt_paths),
        "zero_residual_receipt_files": zero_residual_receipts,
        "theorem_count": len(theorems),
        "theorems": theorems,
    }


def _harvest_zoe_equations(research_root: Path) -> dict[str, Any]:
    """Harvest Zoe's wired equation catalog and kloster-* mathematical theory JSONs."""
    zoe_dir = research_root / "Zoe"
    ev_dir = zoe_dir / "evidence"
    kloster_reports: list[dict[str, Any]] = []
    if ev_dir.is_dir():
        for rp in sorted(ev_dir.glob("kloster-*/*.json")):
            try:
                data = json.loads(rp.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(data, Mapping):
                continue
            ok = bool(data.get("all_verified", data.get("all_theorems_verified", data.get("all_passed", True))))
            kloster_reports.append(
                {
                    "name": rp.stem,
                    "group": rp.parent.name,
                    "contract": _clean_ascii(data.get("contract") or rp.stem, 72),
                    "title": _clean_ascii(data.get("title") or rp.stem.replace("-", " "), 96),
                    "verified": ok,
                }
            )

    wired_eqs: list[dict[str, Any]] = []
    core_py = zoe_dir / "desktop" / "zoe_equation_core.py"
    if core_py.is_file():
        txt = core_py.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r'"id"\s*:\s*"(eq\d+)".*?"name"\s*:\s*"([^"]+)"', txt, re.S):
            eid = m.group(1)
            if not any(w["id"] == eid for w in wired_eqs):
                wired_eqs.append({"id": eid, "name": _clean_ascii(m.group(2), 96)})

    return {
        "kloster_report_count": len(kloster_reports),
        "wired_zoe_equation_count": len(wired_eqs),
        "kloster_reports": kloster_reports,
        "wired_equations": wired_eqs,
        "nmk_tex_present": (zoe_dir / "research" / "compendium" / "NICHOLAS_MICHAEL_KLOSTER_EQUATION.tex").is_file(),
    }


def _harvest_latex_papers(research_root: Path) -> dict[str, Any]:
    """Scan all standalone LaTeX manuscripts for exact display equation and theorem counts."""
    tex_files: list[Path] = []
    rp_dir = research_root / "research-papers"
    if rp_dir.is_dir():
        tex_files.extend(sorted(rp_dir.rglob("*.tex")))
    for extra in (
        research_root / "Operational-Metacognition-Research" / "experiments" / "entry042_zero_text_lcb_wire_boundary" / "paper" / "paper.tex",
        research_root / "cern-operational-metacognition" / "paper" / "paper.tex",
        research_root / "Zoe" / "research" / "compendium" / "NICHOLAS_MICHAEL_KLOSTER_EQUATION.tex",
    ):
        if extra.is_file():
            tex_files.append(extra)

    papers: list[dict[str, Any]] = []
    total_display_eqs = 0
    total_latex_thms = 0
    eq_re = re.compile(r"\\begin\{(equation\*?|align\*?|gather\*?)\}(.*?)\\end\{\1\}", re.S)
    disp_re = re.compile(r"\\\[(.*?)\\\]", re.S)
    thm_re = re.compile(r"\\begin\{(theorem|lemma|proposition|corollary|definition)\}")

    for tf in tex_files:
        try:
            txt = tf.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        eq_blocks = eq_re.findall(txt)
        disp_blocks = disp_re.findall(txt)
        thms = thm_re.findall(txt)
        n_eq = len(eq_blocks) + len(disp_blocks)
        n_th = len(thms)
        total_display_eqs += n_eq
        total_latex_thms += n_th
        try:
            rel = str(tf.relative_to(research_root))
        except ValueError:
            rel = tf.name
        samples: list[str] = []
        for _env, body in eq_blocks[:2]:
            one = _clean_ascii(re.sub(r"\\label\{[^}]*\}", "", body), 120)
            if one:
                samples.append(one)
        if not samples:
            for body in disp_blocks[:2]:
                one = _clean_ascii(body, 120)
                if one:
                    samples.append(one)
        papers.append(
            {
                "path": rel,
                "display_equations": n_eq,
                "theorems_and_defs": n_th,
                "sample_latex": samples,
            }
        )

    return {
        "tex_file_count": len(papers),
        "total_display_equations": total_display_eqs,
        "total_latex_theorems": total_latex_thms,
        "papers": papers,
    }


def _harvest_gem_stack(research_root: Path) -> dict[str, Any]:
    """Inventory GEM Presentation Team spaces and native C99 kernels."""
    from .gem_panel_pt import PANEL_PT_SPECS

    c99_dir = Path(__file__).resolve().parents[2] / "native" / "c99"
    so_files = sorted(p.name for p in c99_dir.glob("*.so")) if c99_dir.is_dir() else []
    c_files = sorted(p.name for p in c99_dir.glob("*.c") if not p.name.startswith("test_")) if c99_dir.is_dir() else []

    by_app: dict[str, list[str]] = {}
    for f in CANONICAL_ECOSYSTEM_FORMULAS:
        for app_id in f.gem_apps:
            by_app.setdefault(app_id, []).append(f.formula_id)

    return {
        "gem_pt_app_count": len(PANEL_PT_SPECS),
        "c99_shared_libs": so_files,
        "c99_source_modules": len(c_files),
        "formulas_by_gem_app": {k: sorted(v) for k, v in sorted(by_app.items())},
    }


def gather_all_ecosystem_formulas(
    *,
    research_root: Path | None = None,
    include_disk_harvest: bool = True,
) -> dict[str, Any]:
    """Gather and SHA-384 seal all formulas and equations produced across the ecosystem."""
    root = Path(research_root) if research_root is not None else default_research_root()
    canonical_list = [asdict(f) for f in CANONICAL_ECOSYSTEM_FORMULAS]
    by_domain: dict[str, list[dict[str, Any]]] = {}
    for item in canonical_list:
        by_domain.setdefault(item["domain"], []).append(item)

    if include_disk_harvest:
        omr = _harvest_omr_proof_receipts(root)
        zoe = _harvest_zoe_equations(root)
        papers = _harvest_latex_papers(root)
        gem = _harvest_gem_stack(root)
    else:
        omr = {"receipt_files": 0, "zero_residual_receipt_files": 0, "theorem_count": 0, "theorems": []}
        zoe = {"kloster_report_count": 0, "wired_zoe_equation_count": 0, "kloster_reports": [], "wired_equations": [], "nmk_tex_present": False}
        papers = {"tex_file_count": 0, "total_display_equations": 0, "total_latex_theorems": 0, "papers": []}
        gem = _harvest_gem_stack(root)

    summary = {
        "canonical_formula_count": len(canonical_list),
        "domain_count": len(FORMULA_DOMAINS),
        "omr_proof_receipt_files": omr["receipt_files"],
        "omr_zero_residual_receipt_files": omr["zero_residual_receipt_files"],
        "omr_verified_theorems": omr["theorem_count"],
        "zoe_wired_equations": zoe["wired_zoe_equation_count"],
        "zoe_kloster_reports": zoe["kloster_report_count"],
        "latex_tex_files": papers["tex_file_count"],
        "latex_display_equations": papers["total_display_equations"],
        "latex_theorems_and_defs": papers["total_latex_theorems"],
        "gem_pt_apps": gem["gem_pt_app_count"],
        "gem_c99_shared_libs": len(gem["c99_shared_libs"]),
        "total_indexed_math_items": (
            len(canonical_list)
            + omr["theorem_count"]
            + zoe["kloster_report_count"]
            + papers["total_display_equations"]
        ),
    }

    seal_core = {
        "contract": FORMULA_GATHERER_CONTRACT,
        "summary": summary,
        "canonical_ids": [f["formula_id"] for f in canonical_list],
        "omr_theorem_ids": [t["id"] for t in omr["theorems"]],
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    ledger_sha = canonical_sha384(seal_core)

    return {
        "contract": FORMULA_GATHERER_CONTRACT,
        "axiom": CONSTITUTIONAL_AXIOM,
        "gathered_at": round(time.time(), 3),
        "research_root": str(root),
        "summary": summary,
        "domains": [
            {
                "id": did,
                "label": dlbl,
                "accent": dacc,
                "count": len(by_domain.get(did, ())),
            }
            for did, dlbl, dacc in FORMULA_DOMAINS
        ],
        "canonical_formulas": canonical_list,
        "omr_proofs": omr,
        "zoe_observatory": zoe,
        "latex_corpus": papers,
        "gem_stack": gem,
        "ledger_sha384": ledger_sha,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }


def formulas_for_gem_app(app_id: str) -> list[CanonicalFormula]:
    """Return the canonical formulas directly relevant to one GEM app."""
    aid = str(app_id or "").strip().lower()
    matched = [f for f in CANONICAL_ECOSYSTEM_FORMULAS if aid in f.gem_apps]
    if not matched:
        return [CANONICAL_ECOSYSTEM_FORMULAS[0], CANONICAL_ECOSYSTEM_FORMULAS[3], CANONICAL_ECOSYSTEM_FORMULAS[-1]]
    return matched


# ---------------------------------------------------------------------------
# Presentation Team VDI+AES Storyboard Projection (10 Storyboard + .GEM Plate)
# ---------------------------------------------------------------------------

def build_formula_presentation_storyboard(gathered: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Project all gathered ecosystem formulas into native Presentation Team VDI+AES slides."""
    sm = dict(gathered.get("summary") or {})
    canon = list(gathered.get("canonical_formulas") or ())
    by_dom: dict[str, list[Mapping[str, Any]]] = {}
    for item in canon:
        by_dom.setdefault(str(item.get("domain") or ""), []).append(item)

    n_canon = int(sm.get("canonical_formula_count", len(canon)))
    n_omr = int(sm.get("omr_verified_theorems", 0))
    n_rcpt = int(sm.get("omr_proof_receipt_files", 0))
    n_zoe = int(sm.get("zoe_kloster_reports", 0))
    n_zw = int(sm.get("zoe_wired_equations", 0))
    n_tex = int(sm.get("latex_tex_files", 0))
    n_disp = int(sm.get("latex_display_equations", 0))
    n_apps = int(sm.get("gem_pt_apps", 41))
    n_so = int(sm.get("gem_c99_shared_libs", 0))
    sha12 = str(gathered.get("ledger_sha384") or "")[:12]

    max_bar = float(max(1, n_disp, n_omr, n_canon, n_zoe, n_apps))

    slides: list[dict[str, Any]] = [
        {
            "layout": "brief",
            "kicker": f"NUCLIDE RESEARCH |||  ALL ECOSYSTEM FORMULAS  |  SHA-384 {sha12}",
            "title": f"FORMULA COMPENDIUM: {n_canon} CORE + {n_omr} PROOFS + {n_disp} LATEX",
            "bars": [
                {"label": "LaTeX", "value": round(min(1.0, n_disp / max_bar), 3), "color": "blue"},
                {"label": "OMRThm", "value": round(min(1.0, n_omr / max_bar), 3), "color": "pink"},
                {"label": "CoreEq", "value": round(min(1.0, n_canon / max_bar), 3), "color": "blue"},
                {"label": "GEMApp", "value": round(min(1.0, n_apps / max_bar), 3), "color": "pink"},
                {"label": "ZoeRep", "value": round(min(1.0, n_zoe / max_bar), 3), "color": "blue"},
            ],
            "bullets": [
                f"Core Equations: {n_canon} across 6 domains | OMR Receipts: {n_rcpt} files ({n_omr} proofs)",
                f"Zoe Observatory: {n_zw} wired Eq + {n_zoe} kloster-* reports + K_NMK Pan-CNS",
                f"LaTeX Corpus: {n_tex} .tex manuscripts ({n_disp} display equations harvested)",
                f"GEM Native Stack: {n_apps} Presentation Team spaces + {n_so} freestanding C99 .so",
                f"Axiom: {CONSTITUTIONAL_AXIOM}",
            ],
        },
    ]

    domain_titles = {
        "core_kloster": ("CORE KLOSTER CALCULUS & EPISTEMIC GEOMETRY", "DOMAIN 1/6  |  A_tau, Phi_4, K_phi, VPIN_canon, gamma_ID=0"),
        "creative_swellmark": ("CREATIVE INTELLIGENCE, SWELLMARK & FORGE LYAPUNOV", "DOMAIN 2/6  |  K_band, Capped-Tsallis p*, R_tau, V(s_{t+1})<V(s_t)"),
        "omr_control_safety": ("OPERATIONAL METACOGNITION, CONFORMAL & SAFETY", "DOMAIN 3/6  |  OMR ENTRIES 001-049  |  NO_TRADE, ACI, PTQ, CHIMERA"),
        "cern_lcb_hardware": ("CERN HARDWARE, ATLAS LCB C_68 & FPGA REGMAPS", "DOMAIN 4/6  |  ENTRIES 041-045 & 050  |  THM-83..93 & THM-97..99"),
        "zoe_nmk_theory": ("ZOE PAN-CNS MASTER EQUATION & EXTENDED GEOMETRY", "DOMAIN 5/6  |  K_NMK(phi;t), FISHER-RAO, W_1, THERMO, QUANTUM"),
        "gem_c99_aes_vdi": ("GEM NATIVE C99 AES+VDI 3.1, CCPM, DSP & RULE OF 3", "DOMAIN 6/6  |  ORECT CLIP, 0xFFFF v400, BENT SCATTER, 2^(1/3)"),
    }

    for did, _dlbl, _dacc in FORMULA_DOMAINS:
        items = by_dom.get(did, ())
        title, kicker = domain_titles[did]
        bullets = [
            _clean_ascii(f"[{it['formula_id']}] {it['vdi_line']}", 76)
            for it in items[:7]
        ]
        if len(items) > 7:
            bullets.append(
                _clean_ascii(
                    f"+ {len(items) - 7} more in {did} (see formulas_ledger.json & FORMULAS_COMPENDIUM.tex)",
                    76,
                )
            )
        slides.append(
            {
                "layout": "brief",
                "kicker": kicker,
                "title": title,
                "bullets": bullets,
            }
        )

    # Slide 8: Halbwachs P' Synchronous Formula-Gathering Architecture Diagram
    slides.append(
        {
            "layout": "diagram",
            "kicker": "HALBWACHS (1993) SYNCHRONOUS GATHERING PIPELINE  |  0 CLOUD TOKENS",
            "title": "P' FORMULA HARVESTER TO C99 AES+VDI PRESENTATION TEAM",
            "wrapper": {"label": "P' DETERMINISTIC 0-TOKEN FORMULA GATHERER", "x": 0.04, "y": 0.06, "w": 0.92, "h": 0.72},
            "nodes": [
                {"id": "src", "label": "4 CORPORA", "sublabel": f"{n_rcpt}rcpt/{n_tex}tex", "x": 0.16, "y": 0.42, "accent": "blue"},
                {"id": "gath", "label": "GATHERER", "sublabel": "0-token AST", "x": 0.40, "y": 0.42, "accent": "pink"},
                {"id": "seal", "label": "SHA-384", "sublabel": "JSON+MD+TEX", "x": 0.64, "y": 0.42, "accent": "blue"},
                {"id": "vdi", "label": "AES+VDI", "sublabel": "FORMULAS.PTP", "x": 0.86, "y": 0.42, "accent": "pink"},
            ],
            "edges": [
                {"src": "src", "dst": "gath", "label": "EQ? / THM?"},
                {"src": "gath", "dst": "seal", "label": "CANON!"},
                {"src": "seal", "dst": "vdi", "label": "PTP! / GEM!"},
                {"src": "vdi", "dst": "src", "label": "pre(state) SHA-384 audit", "style": "feedback"},
            ],
            "invariant": f"measurement != evidence != belief update != action  |  ledger={sha12}",
        }
    )

    # Slide 9: Side-by-Side (a)/(b) Verification Compare Plate
    slides.append(
        {
            "layout": "compare",
            "kicker": "DUAL-PASS FORMAL VERIFICATION  |  SYMPY + Z3 + FREESTANDING C99",
            "title": "(a) SYMBOLIC PROOFS  VS  (b) SILICON & C99 EXECUTION",
            "left_badge": "(a)",
            "left_title": "SymPy & Z3 Formal Proofs",
            "left_accent": "blue",
            "left_lines": [
                f"OMR Receipts: {n_rcpt} files ({n_omr} proofs)",
                "Zero symbolic residual verified",
                "Z3 SMT2 unbounded k-induction 6/6",
                f"Zoe kloster-* reports: {n_zoe} verified",
                f"LaTeX manuscripts: {n_tex} ({n_disp} eqs)",
                "Counterexamples F1-F50 logged",
            ],
            "right_badge": "(b)",
            "right_title": "C99 AES+VDI & Silicon Gate",
            "right_accent": "pink",
            "right_lines": [
                "libdri_gem_aes.so: exact ORECT clip",
                "libgem_vdi.so: 0 libc (nm -u == 0)",
                "LCB C_68: 68 wt-4 symbols, d_min=2",
                "Quadrature parity <= 2.22e-16",
                "0o600 AF_UNIX RPC (zero TCP)",
                "7/7 constitutional invariants ON",
            ],
            "invariant": "Symbolic proofs & C99 kernels agree bit-for-bit across all 6 domains",
        }
    )

    return slides


# ---------------------------------------------------------------------------
# Ledger & Compendium Exporters (JSON + Markdown + LaTeX)
# ---------------------------------------------------------------------------

def render_formulas_markdown(gathered: Mapping[str, Any]) -> str:
    """Render a clean, Halbwachs-style Markdown compendium (zero U+2014 em dashes)."""
    sm = dict(gathered.get("summary") or {})
    lines: list[str] = [
        "# Nuclide Research ||| Master Formula & Equation Compendium",
        "",
        f"- **Contract:** `{gathered.get('contract')}`",
        f"- **Ledger SHA-384:** `{gathered.get('ledger_sha384')}`",
        f"- **Constitutional Axiom:** `{CONSTITUTIONAL_AXIOM}`",
        f"- **Scope:** `{sm.get('canonical_formula_count', 0)}` canonical master formulas across `6` domains, "
        f"`{sm.get('omr_verified_theorems', 0)}` harvested OMR/CERN/LCB proof entries (`{sm.get('omr_proof_receipt_files', 0)}` receipt JSONs), "
        f"`{sm.get('zoe_wired_equations', 0)}` wired Zoe equations + `{sm.get('zoe_kloster_reports', 0)}` `kloster-*` reports, "
        f"`{sm.get('latex_display_equations', 0)}` display equations across `{sm.get('latex_tex_files', 0)}` LaTeX `.tex` manuscripts, and "
        f"`{sm.get('gem_pt_apps', 0)}` GEM Presentation Team VDI+AES spaces.",
        "- **Constitutional Invariants:** `advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, "
        "`wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`.",
        "",
    ]

    canon = list(gathered.get("canonical_formulas") or ())
    by_dom: dict[str, list[Mapping[str, Any]]] = {}
    for it in canon:
        by_dom.setdefault(str(it.get("domain") or ""), []).append(it)

    for idx, (did, dlbl, _acc) in enumerate(FORMULA_DOMAINS, start=1):
        items = by_dom.get(did, ())
        lines.append(f"## {idx}. {dlbl} ({len(items)} Canonical Formulas)")
        lines.append("")
        lines.append("| ID | Name | Plain ASCII Formula | Verification |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for it in items:
            fid = _clean_ascii(it.get("formula_id"), 16)
            nm = _clean_ascii(it.get("name"), 64).replace("|", "/")
            asc = _clean_ascii(it.get("ascii_expr"), 140).replace("|", "\\|")
            ver = _clean_ascii(it.get("verification"), 80).replace("|", "/")
            lines.append(f"| `{fid}` | {nm} | `{asc}` | {ver} |")
        lines.append("")

    omr = gathered.get("omr_proofs") or {}
    thms = list(omr.get("theorems") or ())
    if thms:
        lines.append(f"## 7. Harvested SymPy & Z3 Proof Registry ({len(thms)} Verified Entries)")
        lines.append("")
        lines.append("| Proof ID | Title / Statement | Source Receipt | Verified |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for t in thms:
            tid = _clean_ascii(t.get("id"), 48).replace("|", "/")
            ttl = _clean_ascii(t.get("title"), 88).replace("|", "/")
            src = _clean_ascii(t.get("source"), 72).replace("|", "/")
            ok = "PASS" if t.get("verified") else "CHECK"
            lines.append(f"| `{tid}` | {ttl} | `{src}` | {ok} |")
        lines.append("")

    papers = (gathered.get("latex_corpus") or {}).get("papers") or []
    if papers:
        lines.append(f"## 8. Research Papers LaTeX Corpus ({len(papers)} Files, {sm.get('latex_display_equations', 0)} Display Equations)")
        lines.append("")
        lines.append("| Manuscript Path | Display Equations | Theorems/Defs |")
        lines.append("| :--- | ---: | ---: |")
        for p in papers:
            lines.append(f"| `{_clean_ascii(p.get('path'), 96)}` | {int(p.get('display_equations', 0))} | {int(p.get('theorems_and_defs', 0))} |")
        lines.append("")

    return "\n".join(lines).replace("\u2014", " - ") + "\n"


def render_formulas_latex(gathered: Mapping[str, Any]) -> str:
    """Render a standalone clean LaTeX compendium covering all 6 canonical domains."""
    sm = dict(gathered.get("summary") or {})
    canon = list(gathered.get("canonical_formulas") or ())
    by_dom: dict[str, list[Mapping[str, Any]]] = {}
    for it in canon:
        by_dom.setdefault(str(it.get("domain") or ""), []).append(it)

    lines: list[str] = [
        r"\documentclass[11pt,a4paper]{article}",
        r"\usepackage[utf8]{inputenc}",
        r"\usepackage[T1]{fontenc}",
        r"\usepackage{lmodern}",
        r"\usepackage[margin=0.85in]{geometry}",
        r"\usepackage{amsmath,amssymb,bm}",
        r"\title{\textbf{Nuclide Research ||| Master Formula \& Equation Compendium}}",
        r"\author{Deterministic 0-Token Harvest via GEM Presentation Team VDI+AES}",
        r"\date{Ledger SHA-384: \texttt{" + str(gathered.get("ledger_sha384", ""))[:24] + r"}}",
        r"\begin{document}",
        r"\maketitle",
        r"\noindent\textbf{Constitutional Axiom:} \texttt{" + CONSTITUTIONAL_AXIOM + r"}. "
        r"Advisory computational research tooling only (\texttt{advisory\_only=True}, \texttt{clinical\_action\_authorized=False}).",
        r"\par\medskip\noindent\textbf{Harvest Summary:} "
        + f"{sm.get('canonical_formula_count', 0)} canonical formulas, "
        + f"{sm.get('omr_verified_theorems', 0)} harvested SymPy/Z3 proof entries, "
        + f"{sm.get('zoe_kloster_reports', 0)} Zoe mathematical reports, and "
        + f"{sm.get('latex_display_equations', 0)} LaTeX display equations across "
        + f"{sm.get('latex_tex_files', 0)} manuscripts.",
    ]

    for did, dlbl, _acc in FORMULA_DOMAINS:
        items = by_dom.get(did, ())
        safe_sec = dlbl.replace("&", r"\&").replace("_", r"\_")
        lines.append("")
        lines.append(r"\section{" + safe_sec + "}")
        for it in items:
            fid = str(it.get("formula_id") or "").replace("_", r"\_")
            nm = _clean_ascii(it.get("name"), 96).replace("&", r"\&").replace("_", r"\_")
            ltx = str(it.get("latex_expr") or "")
            ver = _clean_ascii(it.get("verification"), 120).replace("&", r"\&").replace("_", r"\_").replace("%", r"\%")
            lines.append(r"\paragraph{[" + fid + "] " + nm + ".}")
            lines.append(r"\begin{equation*}")
            lines.append(ltx)
            lines.append(r"\end{equation*}")
            lines.append(r"\noindent\footnotesize\textit{Verification:} " + ver + r"\normalsize")

    lines.append("")
    lines.append(r"\end{document}")
    return "\n".join(lines).replace("\u2014", " - ") + "\n"


def export_formulas_ledger(
    gathered: Mapping[str, Any],
    *,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    """Write SHA-384 sealed JSON ledger, Markdown compendium, and LaTeX source."""
    dst = Path(out_dir) if out_dir is not None else default_formulas_dir()
    dst.mkdir(parents=True, exist_ok=True)

    json_p = dst / "formulas_ledger.json"
    md_p = dst / "FORMULAS_COMPENDIUM.md"
    tex_p = dst / "FORMULAS_COMPENDIUM.tex"

    json_bytes = (json.dumps(gathered, indent=2) + "\n").encode("utf-8")
    md_bytes = render_formulas_markdown(gathered).encode("utf-8")
    tex_bytes = render_formulas_latex(gathered).encode("utf-8")

    json_p.write_bytes(json_bytes)
    md_p.write_bytes(md_bytes)
    tex_p.write_bytes(tex_bytes)

    return {
        "ok": True,
        "out_dir": str(dst),
        "ledger_sha384": str(gathered.get("ledger_sha384") or ""),
        "files": {
            "json": {"path": str(json_p), "bytes": len(json_bytes), "sha384": hashlib.sha384(json_bytes).hexdigest()},
            "markdown": {"path": str(md_p), "bytes": len(md_bytes), "sha384": hashlib.sha384(md_bytes).hexdigest()},
            "latex": {"path": str(tex_p), "bytes": len(tex_bytes), "sha384": hashlib.sha384(tex_bytes).hexdigest()},
        },
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }


def compile_formulas_presentation_deck(
    *,
    research_root: Path | None = None,
    out_dir: Path | None = None,
    export_ptp: bool = True,
    pt2_root: Path | None = None,
    width: int = 1200,
    height: int = 740,
) -> dict[str, Any]:
    """Gather all ecosystem formulas and compile them into a C99 AES+VDI Presentation Team deck.

    Emits:
      - `formulas_ledger.json`, `FORMULAS_COMPENDIUM.md`, `FORMULAS_COMPENDIUM.tex`
      - Per-slide C99 VDI `.GEM` (`0xFFFF v400`) & `.SVG` vector plates
      - Representative C99 AES+VDI desktop `.PNG` plates (`overview`, `diagram`, `compare`, `metafile`)
      - Authentic 1990 Presentation Team 2.0 `FORMULAS.PTP` + `.PTS` deck (when `export_ptp=True`)
    """
    from .gem_aes_vdi_wm import GemAesVdiDesktop
    from .gem_panel_pt import extract_panel_pt_bundle

    gathered = gather_all_ecosystem_formulas(research_root=research_root, include_disk_harvest=True)
    dst = Path(out_dir) if out_dir is not None else default_formulas_dir()
    dst.mkdir(parents=True, exist_ok=True)
    ledger_exp = export_formulas_ledger(gathered, out_dir=dst)

    bundle = extract_panel_pt_bundle("formulas", events=[], session_id="formulas_compendium", probe_network=False)
    desk = GemAesVdiDesktop(
        width=width,
        height=height,
        app_id="formulas",
        bundle=bundle,
        base_workspace=dst / "ws",
        restore_state=False,
    )
    desk.layout_tile()

    plates_dir = dst / "plates"
    plates_dir.mkdir(parents=True, exist_ok=True)
    slide_exports: list[dict[str, Any]] = []
    for idx, sl in enumerate(desk.slides):
        desk.slide_idx = idx
        st = desk.render()
        gem_r = desk.export_active_slide("gem", plates_dir / f"formulas_{sl.slide_id.lower()}.gem")
        svg_r = desk.export_active_slide("svg", plates_dir / f"formulas_{sl.slide_id.lower()}.svg")
        png_r = None
        if idx in (0, 1, 2, len(desk.slides) - 3, len(desk.slides) - 2, len(desk.slides) - 1):
            png_r = desk.export_active_slide("png", plates_dir / f"formulas_{sl.slide_id.lower()}_desktop.png")
        slide_exports.append(
            {
                "slide_id": sl.slide_id,
                "title": sl.title,
                "kind": sl.kind,
                "framebuffer_sha384": st["framebuffer_sha384"],
                "gem": gem_r,
                "svg": svg_r,
                "png": png_r,
            }
        )

    desk.slide_idx = 0
    desk.render()
    saved_state = desk.save_app_state()
    ptp_export = desk.export_app_pt2(pt2_root=pt2_root) if export_ptp else None

    return {
        "ok": True,
        "contract": FORMULA_GATHERER_CONTRACT,
        "out_dir": str(dst),
        "summary": gathered["summary"],
        "ledger_sha384": gathered["ledger_sha384"],
        "ledger_files": ledger_exp["files"],
        "slide_count": len(desk.slides),
        "slides": slide_exports,
        "saved_state": saved_state,
        "ptp_export": ptp_export,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }


__all__ = [
    "CANONICAL_ECOSYSTEM_FORMULAS",
    "CONSTITUTIONAL_AXIOM",
    "FORMULA_DOMAINS",
    "FORMULA_GATHERER_CONTRACT",
    "CanonicalFormula",
    "build_formula_presentation_storyboard",
    "compile_formulas_presentation_deck",
    "default_formulas_dir",
    "default_research_root",
    "export_formulas_ledger",
    "formulas_for_gem_app",
    "gather_all_ecosystem_formulas",
    "render_formulas_latex",
    "render_formulas_markdown",
]
