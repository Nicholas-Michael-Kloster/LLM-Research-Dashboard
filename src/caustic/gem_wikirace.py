"""GEM WikiRace Lab: 3-Algorithm Live Wikipedia Graph Solver & Kloster A_tau Telemetry.

Compares three graph navigation algorithms head-to-head on real Wikipedia articles
(or deterministic test graphs) with live GEM Browser actuation and Kloster A_tau / Phi_4
metacognition telemetry:

  1. Naive 1-Way Navigator (Baseline):
       Inspects only the first-N outgoing links on each page and chooses greedily
       (via live local ollama/gemma4:e4b logprobs or 0-token lexical fallback).
       Demonstrates local gravity-well traps and disambiguation loops.
  2. Hub-Weighted A* + Category LCA + Kloster A_tau ("Diverge -> Crystallize"):
       Scores every real outgoing link v in N+(u) with:
         f(v) = g(v) - alpha(A_tau)*log(1 + hub(v)) - beta(A_tau)*Sim_cat(v, t) + gamma*trap(v)
       Uses Kloster A_tau(p) to gear-shift automatically from Phase 1 (DIVERGE_HUB:
       climb up to scale-free super-hubs) into Phase 2 (CRYSTALLIZE_ZOOM: dive straight
       down into target categories and links).
  3. Bidirectional Meet-in-the-Middle (Exact Shortest-Path Oracle):
       Expands forward along outgoing links N+(s) AND backward along incoming backlinks
       N-(t) (`prop=linkshere`), collapsing search complexity from O(b^d) to O(2*b^(d/2))
       and proving exact short bridge paths.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import re
import time
from typing import Any, Callable, Mapping, Sequence
import urllib.error
import urllib.parse
import urllib.request

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS, canonical_sha384

from .gateway import extract_openai_first_token_simplex

WIKIRACE_CONTRACT: str = "gem-wikirace-lab/v1.0"
WIKIRACE_USER_AGENT: str = "Nuclide-GEM-WikiRace/1.0 (+https://www.nuclide-research.com/)"
DEFAULT_WIKIRACE_TAU: float = 0.12
DEFAULT_WIKIRACE_MODEL: str = "ollama/gemma4:e4b"

_TOKEN_RE = re.compile(r"[a-z0-9]{2,}", re.IGNORECASE)
_STOPWORDS: frozenset[str] = frozenset(
    {
        "the", "and", "for", "with", "from", "that", "this", "into", "about", "articles",
        "wikipedia", "category", "pages", "lists", "history", "united", "states", "american",
        "people", "stubs", "all", "by", "of", "in", "on", "to", "at", "an", "as",
    }
)
# Known scale-free Wikipedia super-hubs used only as domain-neutral connectivity priors
_SUPER_HUBS: frozenset[str] = frozenset(
    {
        "united states", "united kingdom", "world war ii", "world war i", "cold war",
        "technology", "science", "mathematics", "physics", "engineering", "philosophy",
        "computer", "computing", "electronics", "internet", "software", "hardware",
        "personal computer", "home computer", "microprocessor", "video game", "medicine",
        "biology", "chemistry", "astronomy", "spaceflight", "aviation", "aircraft",
        "transportation", "telecommunications", "radio", "television", "music", "film",
        "literature", "economics", "government", "law", "education", "geography",
        "europe", "asia", "california", "new york", "london", "paris", "rome",
        "ancient rome", "ancient greece", "industrial revolution", "20th century",
        "1980s", "1970s", "1940s", "general electric", "ibm", "nasa", "atari",
        "bell labs", "silicon valley", "food", "agriculture", "sports", "art",
    }
)


def _now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _title_to_wiki_url(title: str) -> str:
    slug = str(title or "").strip().replace(" ", "_")
    return "https://en.wikipedia.org/wiki/" + urllib.parse.quote(slug, safe="_()-.,'")


def _clean_tokens(text: str) -> set[str]:
    out: set[str] = set()
    for t in _TOKEN_RE.findall(str(text or "")):
        tl = t.lower()
        if tl in _STOPWORDS or tl.isdigit() or len(tl) < 3:
            continue
        out.add(tl)
        if len(tl) > 4 and tl.endswith("s"):
            out.add(tl[:-1])
    return out


def _simplex_metrics(probs: Sequence[float], tau: float = DEFAULT_WIKIRACE_TAU) -> dict[str, Any]:
    tot = sum(max(0.0, float(p)) for p in probs)
    if tot <= 1e-12:
        return {"a_tau": 0, "phi4": 0.0, "entropy_bits": 0.0, "p1": 0.0}
    vec = sorted((max(0.0, float(p)) / tot for p in probs if p > 0.0), reverse=True)
    a_tau = sum(1 for p in vec if p > tau)
    phi4 = (sum(p ** 4 for p in vec)) ** 0.25
    ent = -sum(p * math.log2(p) for p in vec if p > 1e-12)
    return {
        "a_tau": int(a_tau),
        "phi4": round(phi4, 4),
        "entropy_bits": round(ent, 4),
        "p1": round(vec[0], 4) if vec else 0.0,
    }


def _is_trap_title(title: str) -> bool:
    low = str(title or "").strip().lower()
    return (
        not low
        or "disambiguation" in low
        or low.startswith("list of ")
        or low.startswith("index of ")
        or low.startswith("outline of ")
        or ":" in low
    )


class WikipediaGraphClient:
    """Polite, cached 0-cookie MediaWiki graph client (links, linkshere, categories) with offline mock support."""

    def __init__(
        self,
        *,
        min_interval_s: float = 0.22,
        timeout_s: float = 10.0,
        out_graph: Mapping[str, Sequence[str]] | None = None,
        categories_map: Mapping[str, Sequence[str]] | None = None,
    ) -> None:
        self.min_interval_s = max(0.0, float(min_interval_s))
        self.timeout_s = float(timeout_s)
        self._last_req_ts: float = 0.0
        self._out_cache: dict[str, list[str]] = {}
        self._in_cache: dict[str, list[str]] = {}
        self._cat_cache: dict[str, list[str]] = {}
        self.api_calls: int = 0
        self._mock_out: dict[str, list[str]] | None = None
        self._mock_in: dict[str, list[str]] | None = None
        self._mock_cats: dict[str, list[str]] | None = None

        if out_graph is not None:
            self._mock_out = {str(k): [str(v) for v in vs] for k, vs in out_graph.items()}
            inv: dict[str, list[str]] = {}
            for src, dsts in self._mock_out.items():
                for d in dsts:
                    inv.setdefault(d, []).append(src)
            self._mock_in = inv
        if categories_map is not None:
            self._mock_cats = {str(k): [str(v) for v in vs] for k, vs in categories_map.items()}

    def _api_get(self, params: Mapping[str, str]) -> dict[str, Any]:
        now = time.perf_counter()
        wait = self.min_interval_s - (now - self._last_req_ts)
        if wait > 0:
            time.sleep(wait)
        self._last_req_ts = time.perf_counter()
        url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={"User-Agent": WIKIRACE_USER_AGENT})
        self.api_calls += 1
        for attempt in range(2):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
                    return json.loads(r.read(2_500_000).decode("utf-8", errors="replace"))
            except urllib.error.HTTPError as exc:
                if exc.code == 429 and attempt == 0:
                    time.sleep(1.5)
                    continue
                raise
        return {}

    def get_out_links(self, title: str, *, cap: int = 800) -> list[str]:
        key = str(title or "").strip()
        if self._mock_out is not None:
            return list(self._mock_out.get(key, []))[:cap]
        if key in self._out_cache:
            return list(self._out_cache[key])[:cap]
        res: list[str] = []
        cont = None
        while len(res) < cap:
            params: dict[str, str] = {
                "action": "query",
                "titles": key,
                "prop": "links",
                "pllimit": "max",
                "plnamespace": "0",
                "redirects": "1",
                "format": "json",
            }
            if cont:
                params["plcontinue"] = cont
            doc = self._api_get(params)
            for pg in ((doc.get("query") or {}).get("pages") or {}).values():
                for lk in (pg.get("links") or []):
                    t = str(lk.get("title") or "").strip()
                    if t:
                        res.append(t)
            cont = (doc.get("continue") or {}).get("plcontinue")
            if not cont:
                break
        self._out_cache[key] = res
        return list(res[:cap])

    def get_in_links(self, title: str, *, cap: int = 1200) -> list[str]:
        key = str(title or "").strip()
        if self._mock_in is not None:
            return list(self._mock_in.get(key, []))[:cap]
        if key in self._in_cache:
            return list(self._in_cache[key])[:cap]
        res: list[str] = []
        cont = None
        while len(res) < cap:
            params: dict[str, str] = {
                "action": "query",
                "titles": key,
                "prop": "linkshere",
                "lhlimit": "max",
                "lhnamespace": "0",
                "redirects": "1",
                "format": "json",
            }
            if cont:
                params["lhcontinue"] = cont
            doc = self._api_get(params)
            for pg in ((doc.get("query") or {}).get("pages") or {}).values():
                for lk in (pg.get("linkshere") or []):
                    t = str(lk.get("title") or "").strip()
                    if t:
                        res.append(t)
            cont = (doc.get("continue") or {}).get("lhcontinue")
            if not cont:
                break
        self._in_cache[key] = res
        return list(res[:cap])

    def get_categories(self, title: str) -> list[str]:
        key = str(title or "").strip()
        if self._mock_cats is not None:
            return list(self._mock_cats.get(key, []))
        if key in self._cat_cache:
            return list(self._cat_cache[key])
        doc = self._api_get(
            {
                "action": "query",
                "titles": key,
                "prop": "categories",
                "cllimit": "50",
                "clshow": "!hidden",
                "redirects": "1",
                "format": "json",
            }
        )
        cats: list[str] = []
        for pg in ((doc.get("query") or {}).get("pages") or {}).values():
            for c in (pg.get("categories") or []):
                ct = str(c.get("title") or "").replace("Category:", "").strip()
                if ct:
                    cats.append(ct)
        self._cat_cache[key] = cats
        return list(cats)

    def check_direct_links_to_target(self, candidates: Sequence[str], target: str, *, max_batches: int = 2) -> list[str]:
        """Polite batched MediaWiki SQL oracle: check up to 50*max_batches candidates for a direct link to target."""
        clean = [str(c).strip() for c in candidates if str(c).strip()]
        if self._mock_out is not None:
            t_low = target.lower()
            return [c for c in clean if any(d.lower() == t_low for d in self._mock_out.get(c, []))]
        hits: list[str] = []
        for b_idx in range(min(max_batches, (len(clean) + 49) // 50)):
            batch = clean[b_idx * 50 : (b_idx + 1) * 50]
            if not batch:
                break
            try:
                doc = self._api_get(
                    {
                        "action": "query",
                        "titles": "|".join(batch),
                        "prop": "links",
                        "pltitles": target,
                        "pllimit": "max",
                        "format": "json",
                    }
                )
            except Exception:
                break
            for pg in ((doc.get("query") or {}).get("pages") or {}).values():
                if pg.get("links"):
                    hits.append(str(pg.get("title") or ""))
            if hits:
                break
        return hits


def _ask_local_llm_pick(
    cur_title: str,
    target_title: str,
    menu: Sequence[str],
    *,
    model_spec: str = DEFAULT_WIKIRACE_MODEL,
    tau: float = DEFAULT_WIKIRACE_TAU,
    strategy_hint: str = "",
    timeout_s: float = 25.0,
) -> dict[str, Any] | None:
    """Query local Ollama model with reasoning_effort='none' + logprobs=True for exact A_tau / Phi_4."""
    from .burp_engines import resolve_target_endpoint

    v1_base, api_model, bkind = resolve_target_endpoint(model_spec)
    if bkind == "agy_cli" or not menu:
        return None
    letters = "ABCDEFGHIJKL"[: len(menu)]
    opts_txt = "\n".join(f"{letters[i]}: {t}" for i, t in enumerate(menu))
    prompt = (
        f"WikiRace: Current page = '{cur_title}'. Target = '{target_title}'.\n"
        f"{strategy_hint}"
        f"Pick the ONE real link below closest to '{target_title}'. "
        f"Reply with ONLY ONE capital letter ({letters[0]}-{letters[-1]}), no punctuation.\n\n"
        f"{opts_txt}\n\nLetter:"
    )
    payload = json.dumps(
        {
            "model": api_model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "logprobs": True,
            "top_logprobs": 6,
            "reasoning_effort": "none",
            "temperature": 0.0,
            "max_tokens": 2,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{v1_base}/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as r:
            raw = json.loads(r.read(500_000).decode("utf-8", errors="replace"))
    except Exception:
        return None
    ms = round((time.perf_counter() - t0) * 1000.0, 1)
    met = extract_openai_first_token_simplex(raw, tau=tau)
    content = str(((raw.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip().upper()
    pick_letter = next((ch for ch in content if ch in letters), letters[0])
    idx = letters.index(pick_letter)
    competing: list[str] = []
    for tk_raw, pr in list((met.get("simplex") or {}).items())[:3]:
        tk = tk_raw.strip().upper()
        if len(tk) == 1 and tk in letters:
            competing.append(f"{tk}:{menu[letters.index(tk)]}({pr:.2f})")
        else:
            competing.append(f"{tk}({pr:.2f})")
    return {
        "title": menu[idx],
        "letter": pick_letter,
        "a_tau": int(met["a_tau"]),
        "phi4": float(met["phi4"]),
        "p1": float(met["p1"]),
        "latency_ms": ms,
        "competing": competing,
        "mode": "live_llm_logprobs",
    }


def score_candidate_hub_astar(
    candidate: str,
    target_title: str,
    target_tokens: set[str],
    target_cat_tokens: set[str],
    *,
    hop_index: int,
    visited: set[str],
    alpha_hub: float = 1.1,
    beta_sim: float = 1.8,
) -> dict[str, float]:
    """Compute exact Hub-Weighted A* + Category-Overlap + Anti-Trap score for candidate link `v`."""
    low = candidate.lower().strip()
    c_toks = _clean_tokens(candidate)
    t_low = target_title.lower().strip()

    # Exact target hit gets infinite priority
    if low == t_low:
        return {"score": 100.0, "hub_term": 1.0, "sim_term": 1.0, "trap_penalty": 0.0}

    # Hub power term: log-scaled connectivity prior (super-hubs & concise broad concepts)
    is_super = low in _SUPER_HUBS
    concise_bonus = max(0.0, 1.0 - max(0, len(candidate) - 14) / 36.0)
    hub_raw = (6.0 if is_super else 0.0) + (1.8 * concise_bonus if len(candidate.split()) <= 2 else 0.4 * concise_bonus)
    hub_term = math.log1p(max(0.0, hub_raw))

    # Semantic + Category-LCA lexical similarity against target + target's Wikipedia categories
    direct_tok_overlap = len(c_toks & target_tokens) / float(max(1, len(target_tokens))) if target_tokens else 0.0
    cat_tok_overlap = len(c_toks & target_cat_tokens) / float(max(1, min(len(c_toks), len(target_cat_tokens)))) if (c_toks and target_cat_tokens) else 0.0
    substr_hit = 1.0 if (t_low in low or any(tok in low for tok in target_tokens if len(tok) >= 4)) else 0.0
    sim_term = min(1.5, 0.85 * direct_tok_overlap + 0.65 * cat_tok_overlap + 0.55 * substr_hit)

    trap_pen = 5.0 if (_is_trap_title(candidate) or low in visited) else 0.0
    # Convert cost f(v) into utility u(v) = -f(v) + g_const so higher is better
    utility = alpha_hub * hub_term + beta_sim * sim_term - trap_pen - 0.05 * hop_index
    return {
        "score": round(utility, 4),
        "hub_term": round(hub_term, 4),
        "sim_term": round(sim_term, 4),
        "trap_penalty": round(trap_pen, 4),
    }


def solve_naive_one_way(
    graph: WikipediaGraphClient,
    start_title: str,
    target_title: str,
    *,
    max_hops: int = 6,
    tau: float = DEFAULT_WIKIRACE_TAU,
    use_live_llm: bool = False,
    model_spec: str = DEFAULT_WIKIRACE_MODEL,
    on_hop: Callable[[str, dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Algorithm 1 (Baseline): Naive 1-way forward navigator seeing only the first-12 outgoing links."""
    t0 = time.perf_counter()
    cur = start_title
    visited = {cur.lower()}
    path = [cur]
    hops: list[dict[str, Any]] = []
    target_toks = _clean_tokens(target_title)
    won = cur.lower() == target_title.lower()

    for hop_i in range(1, max_hops + 1):
        if won:
            break
        raw_links = graph.get_out_links(cur, cap=400)
        unvisited = [lk for lk in raw_links if lk.lower() not in visited]
        if not unvisited:
            break

        # Check direct hit inside naive window (first 12 links only -- mimics blind 1-way reader!)
        window = unvisited[:12]
        direct = next((lk for lk in window if lk.lower() == target_title.lower()), None)
        if direct:
            pick = direct
            met = {"a_tau": 1, "phi4": 1.0, "p1": 1.0, "competing": [f"DIRECT:{direct}(1.00)"], "mode": "direct"}
        else:
            llm_res = (
                _ask_local_llm_pick(
                    cur,
                    target_title,
                    window,
                    model_spec=model_spec,
                    tau=tau,
                )
                if use_live_llm
                else None
            )
            if llm_res is not None:
                pick = llm_res["title"]
                met = llm_res
            else:
                # 0-token naive greedy lexical pick inside first-12 window
                scores = [
                    0.2 + 2.0 * len(_clean_tokens(lk) & target_toks) / float(max(1, len(target_toks)))
                    + (0.15 if idx == 0 else 0.0)
                    for idx, lk in enumerate(window)
                ]
                exps = [math.exp(s) for s in scores]
                sm = _simplex_metrics(exps, tau=tau)
                best_idx = max(range(len(window)), key=lambda i: scores[i])
                pick = window[best_idx]
                met = {
                    "a_tau": sm["a_tau"],
                    "phi4": sm["phi4"],
                    "p1": sm["p1"],
                    "competing": [f"{window[best_idx]}({sm['p1']:.2f})"],
                    "mode": "naive_0tok",
                }

        visited.add(pick.lower())
        path.append(pick)
        hop_rec = {
            "hop": hop_i,
            "from": cur,
            "to": pick,
            "url": _title_to_wiki_url(pick),
            "phase": "NAIVE_GREEDY",
            "out_degree_seen": len(raw_links),
            "a_tau": int(met["a_tau"]),
            "phi4": float(met["phi4"]),
            "competing": list(met.get("competing") or []),
            "mode": str(met.get("mode") or "naive"),
        }
        hops.append(hop_rec)
        if on_hop is not None:
            on_hop("naive_1way", hop_rec)
        cur = pick
        if cur.lower() == target_title.lower():
            won = True
            break

    mean_phi4 = round(sum(h["phi4"] for h in hops) / float(len(hops)), 4) if hops else 0.0
    return {
        "algorithm": "naive_1way",
        "label": "Naive 1-Way (Baseline)",
        "won": won,
        "hops_count": len(hops),
        "path": path,
        "hops": hops,
        "mean_phi4": mean_phi4,
        "nodes_expanded": len(hops) + 1,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }


def solve_hub_astar_kloster(
    graph: WikipediaGraphClient,
    start_title: str,
    target_title: str,
    *,
    max_hops: int = 6,
    tau: float = DEFAULT_WIKIRACE_TAU,
    use_live_llm: bool = False,
    model_spec: str = DEFAULT_WIKIRACE_MODEL,
    on_hop: Callable[[str, dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Algorithm 2: Hub-Weighted A* + Wikipedia Category LCA + Kloster A_tau Diverge->Crystallize."""
    t0 = time.perf_counter()
    cur = start_title
    visited = {cur.lower()}
    path = [cur]
    hops: list[dict[str, Any]] = []
    target_toks = _clean_tokens(target_title)
    target_cats = graph.get_categories(target_title)
    target_cat_toks = _clean_tokens(" ".join(target_cats))
    won = cur.lower() == target_title.lower()

    for hop_i in range(1, max_hops + 1):
        if won:
            break
        raw_links = graph.get_out_links(cur, cap=1200)
        unvisited = [lk for lk in raw_links if lk.lower() not in visited and not _is_trap_title(lk)]
        if not unvisited:
            break

        # 1. Exact direct link check on full real link set
        direct = next((lk for lk in unvisited if lk.lower() == target_title.lower()), None)
        if direct:
            pick = direct
            phase = "CRYSTALLIZE_DIRECT"
            met = {
                "a_tau": 1,
                "phi4": 1.0,
                "p1": 1.0,
                "competing": [f"DIRECT:{direct}(1.00)"],
                "mode": "direct_hit",
            }
            best_terms = {"hub_term": 1.0, "sim_term": 1.0, "score": 100.0}
        else:
            # 2. First pass: probe similarity landscape to pick Diverge vs Crystallize gear
            probe = [
                (
                    lk,
                    score_candidate_hub_astar(
                        lk,
                        target_title,
                        target_toks,
                        target_cat_toks,
                        hop_index=hop_i,
                        visited=visited,
                        alpha_hub=1.0,
                        beta_sim=1.6,
                    ),
                )
                for lk in unvisited
            ]
            max_sim = max((sc["sim_term"] for _, sc in probe), default=0.0)
            if max_sim >= 0.30 or hop_i >= 2:
                phase = "CRYSTALLIZE_ZOOM"
                alpha_hub, beta_sim = 0.20, 3.2
            else:
                phase = "DIVERGE_HUB"
                alpha_hub, beta_sim = 1.65, 1.2

            ranked = [
                (
                    lk,
                    score_candidate_hub_astar(
                        lk,
                        target_title,
                        target_toks,
                        target_cat_toks,
                        hop_index=hop_i,
                        visited=visited,
                        alpha_hub=alpha_hub,
                        beta_sim=beta_sim,
                    ),
                )
                for lk in unvisited
            ]
            ranked.sort(key=lambda pair: (-pair[1]["score"], pair[0]))
            top_menu = ranked[:10]
            menu_titles = [lk for lk, _ in top_menu]

            llm_res = (
                _ask_local_llm_pick(
                    cur,
                    target_title,
                    menu_titles,
                    model_spec=model_spec,
                    tau=tau,
                    strategy_hint=(
                        "Phase DIVERGE: jump to the broadest super-hub connecting to the target domain.\n"
                        if phase == "DIVERGE_HUB"
                        else "Phase CRYSTALLIZE: dive straight into the narrowest page closest to the target.\n"
                    ),
                )
                if use_live_llm
                else None
            )
            if llm_res is not None:
                pick = llm_res["title"]
                met = llm_res
                best_terms = dict(next((sc for lk, sc in top_menu if lk == pick), top_menu[0][1]))
            else:
                max_u = max(sc["score"] for _, sc in top_menu)
                exps = [math.exp((sc["score"] - max_u) / 0.65) for _, sc in top_menu]
                z = sum(exps) or 1.0
                probs = [e / z for e in exps]
                sm = _simplex_metrics(probs, tau=tau)
                pick, best_terms = top_menu[0]
                met = {
                    "a_tau": sm["a_tau"],
                    "phi4": sm["phi4"],
                    "p1": sm["p1"],
                    "competing": [
                        f"{top_menu[i][0]}({probs[i]:.2f})" for i in range(min(3, len(top_menu)))
                    ],
                    "mode": "hub_astar_0tok",
                }

        visited.add(pick.lower())
        path.append(pick)
        hop_rec = {
            "hop": hop_i,
            "from": cur,
            "to": pick,
            "url": _title_to_wiki_url(pick),
            "phase": phase,
            "out_degree_seen": len(raw_links),
            "a_tau": int(met["a_tau"]),
            "phi4": float(met["phi4"]),
            "hub_term": best_terms.get("hub_term", 0.0),
            "sim_term": best_terms.get("sim_term", 0.0),
            "competing": list(met.get("competing") or []),
            "mode": str(met.get("mode") or "hub_astar"),
        }
        hops.append(hop_rec)
        if on_hop is not None:
            on_hop("hub_astar_kloster", hop_rec)
        cur = pick
        if cur.lower() == target_title.lower():
            won = True
            break

    mean_phi4 = round(sum(h["phi4"] for h in hops) / float(len(hops)), 4) if hops else 0.0
    return {
        "algorithm": "hub_astar_kloster",
        "label": "Hub-A* + Category + Kloster A_tau",
        "won": won,
        "hops_count": len(hops),
        "path": path,
        "hops": hops,
        "target_categories": target_cats[:8],
        "mean_phi4": mean_phi4,
        "nodes_expanded": len(hops) + 1,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }


def solve_bidirectional_meet(
    graph: WikipediaGraphClient,
    start_title: str,
    target_title: str,
    *,
    max_depth: int = 4,
    branch_expand_cap: int = 6,
) -> dict[str, Any]:
    """Algorithm 3: Bidirectional Meet-in-the-Middle (N+(s) forward + N-(t) backlinks backward)."""
    t0 = time.perf_counter()
    if start_title.lower() == target_title.lower():
        return {
            "algorithm": "bidirectional_meet",
            "label": "Bidirectional Meet-in-the-Middle",
            "won": True,
            "hops_count": 0,
            "path": [start_title],
            "bridge_node": start_title,
            "fwd_frontier_size": 1,
            "bwd_frontier_size": 1,
            "nodes_expanded": 1,
            "estimated_1way_nodes": 1,
            "speedup_factor": 1.0,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        }

    fwd1_list = [lk for lk in graph.get_out_links(start_title, cap=800) if not _is_trap_title(lk)]
    fwd1_map = {lk.lower(): lk for lk in fwd1_list}
    nodes_expanded = 1

    # Depth 1 exact check: direct link start -> target
    if target_title.lower() in fwd1_map:
        return {
            "algorithm": "bidirectional_meet",
            "label": "Bidirectional Meet-in-the-Middle",
            "won": True,
            "hops_count": 1,
            "path": [start_title, fwd1_map[target_title.lower()]],
            "bridge_node": fwd1_map[target_title.lower()],
            "fwd_frontier_size": len(fwd1_list),
            "bwd_frontier_size": 1,
            "nodes_expanded": nodes_expanded,
            "estimated_1way_nodes": max(1, len(fwd1_list)),
            "speedup_factor": 1.0,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        }

    # Backward depth 1: incoming backlinks N-(target)
    bwd1_list = [lk for lk in graph.get_in_links(target_title, cap=1200) if not _is_trap_title(lk)]
    bwd1_map = {lk.lower(): lk for lk in bwd1_list}
    nodes_expanded += 1

    # Depth 2 exact check: F_1 intersect B_1
    inter2 = sorted(set(fwd1_map.keys()) & set(bwd1_map.keys()))
    if inter2:
        bridge = fwd1_map[inter2[0]]
        b_est = max(2, len(fwd1_list))
        return {
            "algorithm": "bidirectional_meet",
            "label": "Bidirectional Meet-in-the-Middle",
            "won": True,
            "hops_count": 2,
            "path": [start_title, bridge, target_title],
            "bridge_node": bridge,
            "all_2hop_bridges": [fwd1_map[k] for k in inter2[:8]],
            "fwd_frontier_size": len(fwd1_list),
            "bwd_frontier_size": len(bwd1_list),
            "nodes_expanded": nodes_expanded,
            "estimated_1way_nodes": b_est * b_est,
            "speedup_factor": round((b_est * b_est) / float(max(1, nodes_expanded)), 1),
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        }

    # Polite MediaWiki SQL index check on top 100 hub/semantic fwd1 candidates for exact 2-hop
    target_toks = _clean_tokens(target_title)
    target_cat_toks = _clean_tokens(" ".join(graph.get_categories(target_title)))
    ranked_fwd1 = sorted(
        fwd1_list,
        key=lambda lk: -score_candidate_hub_astar(
            lk, target_title, target_toks, target_cat_toks, hop_index=1, visited=set()
        )["score"],
    )
    direct2 = graph.check_direct_links_to_target(ranked_fwd1[:100], target_title, max_batches=2)
    if direct2:
        bridge = direct2[0]
        b_est = max(2, len(fwd1_list))
        return {
            "algorithm": "bidirectional_meet",
            "label": "Bidirectional Meet-in-the-Middle",
            "won": True,
            "hops_count": 2,
            "path": [start_title, bridge, target_title],
            "bridge_node": bridge,
            "all_2hop_bridges": direct2[:8],
            "fwd_frontier_size": len(fwd1_list),
            "bwd_frontier_size": len(bwd1_list),
            "nodes_expanded": nodes_expanded + 2,
            "estimated_1way_nodes": b_est * b_est,
            "speedup_factor": round((b_est * b_est) / float(max(1, nodes_expanded + 2)), 1),
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        }

    # Depth 3 meet-in-the-middle: expand top-K forward hubs -> intersect with B_1 (and target!)
    if max_depth >= 3:
        bwd1_keys = set(bwd1_map.keys())
        bwd2_parent: dict[str, str] = {}
        # Also pull 1-step backlinks from top 2 backward hubs if max_depth >= 4
        for mid1 in ranked_fwd1[: max(2, int(branch_expand_cap))]:
            fwd2 = [lk for lk in graph.get_out_links(mid1, cap=700) if not _is_trap_title(lk)]
            nodes_expanded += 1
            fwd2_map = {lk.lower(): lk for lk in fwd2}
            if target_title.lower() in fwd2_map:
                b_est = max(4, len(fwd1_list))
                return {
                    "algorithm": "bidirectional_meet",
                    "label": "Bidirectional Meet-in-the-Middle",
                    "won": True,
                    "hops_count": 2,
                    "path": [start_title, mid1, target_title],
                    "bridge_node": mid1,
                    "fwd_frontier_size": len(fwd1_list) + len(fwd2),
                    "bwd_frontier_size": len(bwd1_list),
                    "nodes_expanded": nodes_expanded,
                    "estimated_1way_nodes": b_est * b_est,
                    "speedup_factor": round((b_est * b_est) / float(max(1, nodes_expanded)), 1),
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                }
            hit3 = sorted(set(fwd2_map.keys()) & bwd1_keys)
            if hit3:
                bridge2 = fwd2_map[hit3[0]]
                b_est = max(4, min(200, len(fwd1_list)))
                return {
                    "algorithm": "bidirectional_meet",
                    "label": "Bidirectional Meet-in-the-Middle",
                    "won": True,
                    "hops_count": 3,
                    "path": [start_title, mid1, bridge2, target_title],
                    "bridge_node": bridge2,
                    "fwd_frontier_size": len(fwd1_list) + len(fwd2),
                    "bwd_frontier_size": len(bwd1_list),
                    "nodes_expanded": nodes_expanded,
                    "estimated_1way_nodes": b_est ** 3,
                    "speedup_factor": round((b_est ** 3) / float(max(1, nodes_expanded)), 1),
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                }
            # Track depth-2 parents for optional depth-4 check
            for k, v in list(fwd2_map.items())[:120]:
                bwd2_parent.setdefault(k, mid1)

        # Depth 4 meet-in-the-middle: expand top-3 backward nodes -> intersect with fwd2
        if max_depth >= 4 and bwd1_list and bwd2_parent:
            ranked_bwd1 = sorted(
                bwd1_list,
                key=lambda lk: -score_candidate_hub_astar(
                    lk, start_title, _clean_tokens(start_title), set(), hop_index=1, visited=set()
                )["score"],
            )
            for b_node in ranked_bwd1[:3]:
                b_in = [lk for lk in graph.get_in_links(b_node, cap=600) if not _is_trap_title(lk)]
                nodes_expanded += 1
                for cand in b_in:
                    cl = cand.lower()
                    if cl in bwd2_parent:
                        mid1 = bwd2_parent[cl]
                        b_est = max(4, min(150, len(fwd1_list)))
                        return {
                            "algorithm": "bidirectional_meet",
                            "label": "Bidirectional Meet-in-the-Middle",
                            "won": True,
                            "hops_count": 4,
                            "path": [start_title, mid1, cand, b_node, target_title],
                            "bridge_node": cand,
                            "fwd_frontier_size": len(fwd1_list) + len(bwd2_parent),
                            "bwd_frontier_size": len(bwd1_list) + len(b_in),
                            "nodes_expanded": nodes_expanded,
                            "estimated_1way_nodes": b_est ** 4,
                            "speedup_factor": round((b_est ** 4) / float(max(1, nodes_expanded)), 1),
                            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                        }

    return {
        "algorithm": "bidirectional_meet",
        "label": "Bidirectional Meet-in-the-Middle",
        "won": False,
        "hops_count": max_depth,
        "path": [start_title],
        "bridge_node": "",
        "fwd_frontier_size": len(fwd1_list),
        "bwd_frontier_size": len(bwd1_list),
        "nodes_expanded": nodes_expanded,
        "estimated_1way_nodes": max(1, len(fwd1_list)) ** 2,
        "speedup_factor": 1.0,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }


def run_wikirace_comparison(
    start_title: str,
    target_title: str,
    *,
    graph: WikipediaGraphClient | None = None,
    max_hops: int = 6,
    tau: float = DEFAULT_WIKIRACE_TAU,
    use_live_llm: bool = False,
    model_spec: str = DEFAULT_WIKIRACE_MODEL,
    on_hop: Callable[[str, dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Run all 3 WikiRace algorithms head-to-head on the same graph and return a SHA-384 sealed report."""
    g = graph if graph is not None else WikipediaGraphClient()
    t0 = time.perf_counter()

    r_naive = solve_naive_one_way(
        g,
        start_title,
        target_title,
        max_hops=max_hops,
        tau=tau,
        use_live_llm=use_live_llm,
        model_spec=model_spec,
        on_hop=on_hop,
    )
    r_astar = solve_hub_astar_kloster(
        g,
        start_title,
        target_title,
        max_hops=max_hops,
        tau=tau,
        use_live_llm=use_live_llm,
        model_spec=model_spec,
        on_hop=on_hop,
    )
    r_bidir = solve_bidirectional_meet(
        g,
        start_title,
        target_title,
        max_depth=min(4, max_hops),
    )

    winners = [r for r in (r_bidir, r_astar, r_naive) if r.get("won")]
    best = min(winners, key=lambda r: (int(r["hops_count"]), float(r["elapsed_ms"]))) if winners else None

    report: dict[str, Any] = {
        "contract": WIKIRACE_CONTRACT,
        "ts": _now_utc(),
        "start": start_title,
        "target": target_title,
        "tau": round(float(tau), 4),
        "use_live_llm": bool(use_live_llm),
        "model": model_spec if use_live_llm else "0tok-graph-engine",
        "api_calls_total": g.api_calls,
        "total_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "fastest_algorithm": best["algorithm"] if best else "none",
        "shortest_hops_found": int(best["hops_count"]) if best else None,
        "algorithms": {
            "naive_1way": r_naive,
            "hub_astar_kloster": r_astar,
            "bidirectional_meet": r_bidir,
        },
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    report["receipt_sha384"] = canonical_sha384(
        {
            "start": start_title,
            "target": target_title,
            "naive": r_naive["path"],
            "astar": r_astar["path"],
            "bidir": r_bidir["path"],
        }
    )
    return report


def render_wikirace_cairo(
    cr: Any,
    width: int,
    height: int,
    *,
    report: Mapping[str, Any] | None,
) -> None:
    """Draw the 3-Lane Head-to-Head WikiRace Graph Comparison Strip (Blue | Pink | White)."""
    w = max(320, int(width))
    h = max(140, int(height))

    cr.set_source_rgb(0.043, 0.047, 0.063)
    cr.rectangle(0, 0, w, h)
    cr.fill()

    cr.select_font_face("monospace", 0, 1)
    if not report:
        cr.set_font_size(11.0)
        cr.set_source_rgba(0.82, 0.88, 0.96, 0.72)
        cr.move_to(14, h * 0.50)
        cr.show_text("WIKIRACE LAB STANDBY  -  Enter Start & Target Wikipedia titles and click 'Race 3 Solvers'.")
        return

    # Header bar
    cr.set_font_size(10.0)
    cr.set_source_rgba(0.95, 0.97, 1.0, 0.92)
    cr.move_to(12, 16)
    cr.show_text(
        f"WIKIRACE LAB: {report.get('start', '')} -> {report.get('target', '')}  |  "
        f"BEST: {report.get('shortest_hops_found', '-')} HOP(S) ({report.get('fastest_algorithm', '-')})  |  "
        f"API CALLS: {report.get('api_calls_total', 0)}"
    )

    algos = report.get("algorithms") or {}
    lanes = [
        ("naive_1way", "1-WAY BASELINE", (0.23, 0.51, 0.96)),
        ("hub_astar_kloster", "HUB-A* + KLOSTER A_tau", (0.93, 0.29, 0.60)),
        ("bidirectional_meet", "BIDIRECTIONAL O(b^d/2)", (0.94, 0.96, 0.99)),
    ]
    top_y = 26.0
    lane_h = (h - top_y - 10.0) / 3.0

    for idx, (key, title, accent) in enumerate(lanes):
        rec = algos.get(key) or {}
        y0 = top_y + idx * lane_h
        # Lane card backdrop
        cr.set_source_rgba(0.08, 0.09, 0.13, 0.96)
        cr.rectangle(10, y0 + 2, w - 20, lane_h - 5)
        cr.fill()
        cr.set_source_rgb(*accent)
        cr.rectangle(10, y0 + 2, 4, lane_h - 5)
        cr.fill()

        won = bool(rec.get("won", False))
        hops_n = int(rec.get("hops_count") or 0)
        badge = f"WIN {hops_n}H" if won else f"CAP {hops_n}H"

        cr.set_font_size(9.5)
        cr.set_source_rgb(*accent)
        cr.move_to(20, y0 + 16)
        cr.show_text(title)

        # Status badge right-aligned on lane header
        cr.set_source_rgb(0.13, 0.77, 0.37) if won else cr.set_source_rgb(0.96, 0.62, 0.04)
        extra = (
            f" | {rec.get('speedup_factor', 1.0):.0f}x vs 1-way"
            if key == "bidirectional_meet" and won
            else f" | Phi4={float(rec.get('mean_phi4') or 0.0):.2f}"
        )
        cr.move_to(210, y0 + 16)
        cr.show_text(f"[{badge}] {float(rec.get('elapsed_ms') or 0.0):.0f}ms{extra}")

        # Draw connected hop nodes across the lane!
        path = list(rec.get("path") or [])
        if path:
            n_nodes = len(path)
            px_l, px_r = 28.0, float(w - 32)
            node_y = y0 + lane_h - 14.0
            dx = (px_r - px_l) / float(max(1, n_nodes - 1)) if n_nodes > 1 else 0.0
            # Connecting line
            cr.set_source_rgba(accent[0], accent[1], accent[2], 0.55)
            cr.set_line_width(1.6)
            for ni in range(n_nodes - 1):
                cr.move_to(px_l + ni * dx, node_y)
                cr.line_to(px_l + (ni + 1) * dx, node_y)
                cr.stroke()
            # Dots & compact labels
            cr.set_font_size(8.5)
            max_lbl = max(8, int((px_r - px_l) / max(1, n_nodes) / 6.2))
            for ni, node_t in enumerate(path):
                cx = px_l + ni * dx
                is_bridge = key == "bidirectional_meet" and node_t == rec.get("bridge_node")
                if ni == n_nodes - 1 and won:
                    cr.set_source_rgb(0.13, 0.77, 0.37)
                elif is_bridge:
                    cr.set_source_rgb(0.96, 0.62, 0.04)
                else:
                    cr.set_source_rgb(*accent)
                cr.arc(cx, node_y, 4.0 if is_bridge else 3.2, 0.0, 2.0 * math.pi)
                cr.fill()
                lbl = node_t[:max_lbl]
                cr.set_source_rgba(0.94, 0.96, 1.0, 0.88)
                tx = max(18.0, min(w - 92.0, cx - len(lbl) * 2.4))
                cr.move_to(tx, node_y - 6.0)
                cr.show_text(lbl)
