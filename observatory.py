"""Compute collective observatory data, verified specimens, and leaderboards from a board build."""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from html import escape
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

ASSETS = Path(__file__).resolve().parent
SPECIMENS_PATH = ASSETS / "specimens.json"

GEOMETRY_KEYWORDS = (
    "geometry",
    "grid",
    "packing",
    "polyomino",
    "dissection",
    "taeuber",
    "crossing",
    "simplices",
    "simplex",
    "queen",
    "circle",
    "cocircular",
    "coplanar",
    "torus",
    "sphere",
    "convex",
    "kissing",
    "distance",
    "polygon",
    "triangulation",
    "lattice",
    "square",
    "rectangle",
    "hexagon",
)


@dataclass(frozen=True)
class ContributorSummary:
    slug: str
    handle: str
    name: str
    has_page: bool
    records: int
    beaten: int
    first_bloods: int
    total_beats: int
    built_on: int
    literature: int
    curated: int
    audits: int
    closed_records: int
    record_ids: tuple[str, ...]
    dethroned: tuple[dict[str, Any], ...]
    toolchains: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class BoardObservatory:
    benchmarks: list[dict[str, Any]]
    collective: dict[str, Any]
    contributors: dict[str, ContributorSummary]
    specimens: list[dict[str, Any]]
    recent30_window: tuple[str, str, str]  # (cutoff_30, cutoff_7, max_date)
    recent30_rows: list[dict[str, Any]]
    biggest_jumps: list[dict[str, Any]]
    dominoes: dict[str, list[dict[str, Any]]]

    def to_client_json(self) -> dict[str, Any]:
        """Serialize compact, offline-ready payload for index.html."""
        contrib_list = [
            {
                "slug": c.slug,
                "handle": c.handle,
                "name": c.name,
                "has_page": c.has_page,
                "records": c.records,
                "beaten": c.beaten,
                "first_bloods": c.first_bloods,
                "total_beats": c.total_beats,
                "built_on": c.built_on,
                "literature": c.literature,
                "curated": c.curated,
                "audits": c.audits,
                "closed_records": c.closed_records,
                "record_ids": list(c.record_ids),
                "dethroned": list(c.dethroned),
            }
            for c in sorted(
                self.contributors.values(),
                key=lambda x: (-x.records, -x.beaten, -x.total_beats, -x.curated, x.slug),
            )
        ]
        return {
            "collective": self.collective,
            "benchmarks": self.benchmarks,
            "contributors": contrib_list,
            "specimens": self.specimens,
        }


def _classify_field(paper: dict[str, Any]) -> str:
    cat = str(paper.get("category") or "")
    if cat in {"math.MG", "math.DG", "math.GT", "cs.CG"}:
        return "Geometry & Packing"
    if cat in {"cs.IT", "cs.CR", "math.IT"}:
        return "Coding & Info Theory"
    if cat == "math.NT":
        return "Number Theory"
    if cat in {"math.CO", "cs.DM", "cs.FL"}:
        haystack = " ".join(
            [
                str(paper.get("id") or ""),
                str((paper.get("problem") or {}).get("family") or ""),
                " ".join(str(t) for t in (paper.get("tags") or [])),
            ]
        ).lower()
        if any(kw in haystack for kw in GEOMETRY_KEYWORDS):
            return "Geometry & Packing"
        return "Combinatorics"
    if cat.startswith("cs."):
        return "CS & Complexity"
    return "Physics & Optimization"


def _fmt_num(val: Any) -> str:
    if isinstance(val, bool):
        return str(val)
    if isinstance(val, int):
        return f"{val:,}"
    if isinstance(val, float):
        if val.is_integer():
            return f"{int(val):,}"
        return f"{val:,.4g}"
    return str(val)


def _is_strictly_better(val: float, ref: float, direction: str) -> bool:
    return val < ref if direction == "minimize" else val > ref


def _is_better_or_equal(val: float, ref: float, direction: str) -> bool:
    return val <= ref if direction == "minimize" else val >= ref


def _is_already_published(
    vi: Mapping[str, Any],
    literature_records: list[dict[str, Any]],
    direction: str,
) -> bool:
    """Match BeatArXiv's rule: literature dated >2 days earlier with >= metric is already published."""
    vd = str(vi.get("date") or "")
    vv = vi.get("metric_value")
    if not vd or not isinstance(vv, (int, float)):
        return False
    try:
        vdt = date.fromisoformat(vd)
    except ValueError:
        return False
    for lr in literature_records:
        ld = str(lr.get("date") or "")
        lv = lr.get("metric_value")
        if not ld or not isinstance(lv, (int, float)):
            continue
        try:
            ldt = date.fromisoformat(ld)
        except ValueError:
            continue
        if (vdt - ldt).days > 2 and _is_better_or_equal(float(lv), float(vv), direction):
            return True
    return False


def _active_record_improvement(paper: Mapping[str, Any]) -> dict[str, Any] | None:
    """Mirror BeatArXiv's active_record_index rule for verified improvements.

    Returns None if a literature record equals or beats best_verified, or if no
    verified improvement strictly improves on paper_baseline and matches best_verified.
    """
    imps = paper.get("verified_improvements") or []
    if not imps:
        return None
    bound = paper.get("bound") or {}
    direction = str(bound.get("direction") or "maximize")
    base = bound.get("paper_baseline")
    best = bound.get("best_verified")
    lits = list(paper.get("literature_records") or [])

    if not isinstance(best, (int, float)):
        return None
    if isinstance(base, (int, float)) and not _is_strictly_better(float(best), float(base), direction):
        return None

    for lr in lits:
        lv = lr.get("metric_value")
        if isinstance(lv, (int, float)) and _is_better_or_equal(float(lv), float(best), direction):
            return None

    matching = [
        (i, imp)
        for i, imp in enumerate(imps)
        if imp.get("metric_value") == best and not _is_already_published(imp, lits, direction)
    ]
    if not matching:
        return None
    _, winner = min(matching, key=lambda pair: (str(pair[1].get("date") or "9999-99-99"), pair[0]))
    return winner


def _corridor_progress(
    base: Any, best: Any, opp: Any, status: str, known_exact: bool
) -> float | None:
    if status == "closed" or (known_exact and opp is not None and best == opp):
        return 1.0
    if (
        isinstance(base, (int, float))
        and isinstance(best, (int, float))
        and isinstance(opp, (int, float))
        and opp != base
    ):
        frac = (best - base) / (opp - base)
        return round(max(0.0, min(1.0, float(frac))), 4)
    return None


def _compute_rabung_cosets(payload: dict[str, Any]) -> list[int]:
    prime = int(payload["p"])
    gen = int(payload["g"])
    r_val = int(payload["r"])
    s_vals = payload["S"]
    if prime > 250000:
        return [-1 if int(x) % prime == 0 else 0 for x in s_vals]
    dlog: dict[int, int] = {}
    cur = 1
    for exp in range(prime - 1):
        dlog[cur] = exp % r_val
        cur = (cur * gen) % prime
    return [-1 if int(x) % prime == 0 else dlog.get(int(x) % prime, 0) for x in s_vals]


def _find_board_papers_dir() -> Path | None:
    for candidate in (ASSETS / "board" / "papers", ASSETS.parent / "beatarxiv" / "papers"):
        if candidate.is_dir():
            return candidate
    return None


def _extract_embedded_witness_data(home_soup: BeautifulSoup) -> list[dict[str, Any]]:
    for script in home_soup.select("script"):
        text = script.string or ""
        if "const WITNESS_DATA =" not in text:
            continue
        match = re.search(r"const WITNESS_DATA\s*=\s*(\[.*?\]);", text, re.DOTALL)
        if match:
            try:
                parsed = json.loads(match.group(1))
                if isinstance(parsed, list):
                    return parsed
            except json.JSONDecodeError:
                return []
    return []


PILL_LABELS: Mapping[str, str] = {
    "taeuber-arp-dissection-defect-n15": "Hexagon Dissection",
    "binary-torus-window-covering-h2-w6-r2": "Torus Quilt",
    "black-square-queens-n61": "Queens (n=61)",
    "difference-triangle-set-n15-k5": "Difference Triangle",
    "grid-complete-set-n96": "Grid Complete",
    "binary-cyclic-covering-sequence-n9-r1": "Covering Necklace",
    "hales-jewett-t7-r2": "HJ Prime Circle",
}


def _build_specimens(
    papers_by_id: Mapping[str, dict[str, Any]],
    labels: Mapping[str, str],
    holders: Mapping[str, tuple[str | None, str | None, str | None]],
    home_soup: BeautifulSoup,
) -> list[dict[str, Any]]:
    board_papers = _find_board_papers_dir()
    raw_specs: list[dict[str, Any]] = []
    if SPECIMENS_PATH.is_file():
        loaded = json.loads(SPECIMENS_PATH.read_bytes())
        if isinstance(loaded, list):
            raw_specs = loaded

    specimens: list[dict[str, Any]] = []
    for spec in raw_specs:
        pid = str(spec.get("id") or "")
        paper = papers_by_id.get(pid)
        if not paper:
            continue
        bound = paper.get("bound") or {}
        best = bound.get("best_verified")
        base = bound.get("paper_baseline")
        direction = str(bound.get("direction") or "maximize")
        kind = str(spec.get("kind") or "")
        payload: dict[str, Any] | None = None

        if best == spec.get("expected_best") and isinstance(spec.get("payload"), dict):
            payload = spec["payload"]
        elif board_papers is not None:
            vis = paper.get("verified_improvements") or []
            match_vi = next((v for v in reversed(vis) if v.get("metric_value") == best), None)
            art = match_vi.get("artifact") if match_vi else None
            if art:
                art_path = board_papers / pid / art
                if art_path.is_file() and art_path.stat().st_size <= 65536:
                    try:
                        candidate = json.loads(art_path.read_bytes())
                        if isinstance(candidate, dict):
                            if kind == "rabung_circle" and "cosets" not in candidate:
                                candidate["cosets"] = _compute_rabung_cosets(candidate)
                            payload = candidate
                    except (OSError, json.JSONDecodeError, KeyError, ValueError):
                        payload = None

        if payload is None:
            continue

        holder_slug, holder_handle, holder_display = holders.get(pid, (None, None, None))
        specimens.append(
            {
                "id": pid,
                "kind": kind,
                "short_title": str(spec.get("short_title") or labels.get(pid, pid)),
                "pill_label": PILL_LABELS.get(pid, str(spec.get("short_title") or labels.get(pid, pid)).split("(")[0].strip()),
                "label": labels.get(pid, pid),
                "metric_name": str(bound.get("metric_name") or ""),
                "status": str(paper.get("status") or "beaten"),
                "direction": direction,
                "baseline": base,
                "best": best,
                "opposite_bound": bound.get("opposite_bound"),
                "holder_slug": holder_slug,
                "holder_handle": holder_handle,
                "holder_display": holder_display,
                "payload": payload,
            }
        )

    if specimens:
        return specimens

    # Graceful standalone fallback if a future board replaces all curated IDs.
    fallback: list[dict[str, Any]] = []
    for item in _extract_embedded_witness_data(home_soup)[:5]:
        kind = str(item.get("kind") or "")
        if kind == "rabung":
            fallback.append(
                {
                    "id": str(item.get("id") or "rabung"),
                    "kind": "rabung_circle",
                    "short_title": f"HJ({item.get('t')},{item.get('r')}) Prime Circle",
                    "label": str(item.get("label") or ""),
                    "metric_name": "Hales–Jewett lower bound",
                    "status": "beaten",
                    "direction": "maximize",
                    "baseline": None,
                    "best": int(item.get("p", 0)) + 1,
                    "opposite_bound": None,
                    "holder_slug": None,
                    "holder_handle": None,
                    "holder_display": str(item.get("label") or ""),
                    "payload": {
                        "t": item.get("t"),
                        "r": item.get("r"),
                        "p": item.get("p"),
                        "g": item.get("g"),
                        "S": item.get("S", []),
                        "cosets": item.get("cosets", []),
                    },
                }
            )
        elif kind == "covering" and isinstance(item.get("word"), str):
            fallback.append(
                {
                    "id": str(item.get("id") or "covering"),
                    "kind": "bit_necklace",
                    "short_title": f"Cyclic Covering ({item.get('window', 9)},{item.get('radius', 1)})",
                    "label": str(item.get("label") or ""),
                    "metric_name": "Covering sequence length",
                    "status": "beaten",
                    "direction": "minimize",
                    "baseline": None,
                    "best": len(item["word"]),
                    "opposite_bound": None,
                    "holder_slug": None,
                    "holder_handle": None,
                    "holder_display": str(item.get("label") or ""),
                    "payload": {
                        "word": item["word"],
                        "window": item.get("window", 9),
                        "radius": item.get("radius", 1),
                    },
                }
            )
    return fallback


def build_observatory(
    site: Path,
    labels: Mapping[str, str],
    home_soup: BeautifulSoup,
) -> BoardObservatory:
    """Derive 100% real observatory state from a clean BeatArXiv build."""
    papers_raw = json.loads((site / "papers.json").read_bytes())
    papers: list[dict[str, Any]] = papers_raw["papers"]
    papers_by_id = {p["id"]: p for p in papers}

    credits: list[dict[str, Any]] = []
    credits_path = site / "credits.json"
    if credits_path.is_file():
        credits = json.loads(credits_path.read_bytes()).get("contributions") or []

    profiles_by_slug: dict[str, dict[str, Any]] = {}
    profiles_path = site / "profiles.json"
    if profiles_path.is_file():
        for prof in json.loads(profiles_path.read_bytes()).get("profiles") or []:
            slug = str(prof.get("handle") or "").lower()
            if slug:
                profiles_by_slug[slug] = prof

    contrib_dir = site / "contributors"
    contrib_pages: set[str] = (
        {p.name for p in contrib_dir.iterdir() if p.is_dir() and (p / "index.html").is_file()}
        if contrib_dir.is_dir()
        else set()
    )

    # Read display names & canonical handles from contributor directory cards when present.
    handle_case: dict[str, str] = {}
    display_names: dict[str, str] = {}
    for slug, prof in profiles_by_slug.items():
        if prof.get("display_name"):
            display_names[slug] = str(prof["display_name"])
        gh_url = str((prof.get("links") or {}).get("github") or "")
        if gh_url.startswith("https://github.com/"):
            handle_case[slug] = gh_url.removeprefix("https://github.com/").strip("/")

    dir_index = contrib_dir / "index.html"
    if dir_index.is_file():
        dir_soup = BeautifulSoup(dir_index.read_bytes(), "html.parser")
        for li in dir_soup.select(".directory-grid > li"):
            link = li.select_one("h2 a[href]")
            handle_el = li.select_one(".handle")
            if link and handle_el:
                slug = str(link["href"]).strip("/").lower()
                display_names.setdefault(slug, link.get_text(strip=True))
                raw_h = handle_el.get_text(strip=True).lstrip("@")
                if raw_h:
                    handle_case.setdefault(slug, raw_h)

    # Index active records from credits.json if present.
    credit_active_holder: dict[str, tuple[str, str, str]] = {}
    contrib_lit: Counter[str] = Counter()
    contrib_curated: Counter[str] = Counter()
    contrib_audits: Counter[str] = Counter()
    for c in credits:
        h = str(c.get("handle") or "")
        slug = h.lower()
        if not slug:
            continue
        handle_case.setdefault(slug, h)
        if c.get("display_name"):
            display_names.setdefault(slug, str(c["display_name"]))
        kind = str(c.get("kind") or "")
        if kind == "beat" and c.get("active_record"):
            credit_active_holder[str(c.get("target_id") or "")] = (
                slug,
                handle_case[slug],
                display_names.get(slug, h),
            )
        elif kind == "literature":
            contrib_lit[slug] += 1
        elif kind in {"scout", "formalizer"}:
            contrib_curated[slug] += 1
        elif kind == "audit":
            contrib_audits[slug] += 1

    # Walk papers.json for beats, holders, first bloods, dethronements, and timeline.
    benchmarks: list[dict[str, Any]] = []
    holders_map: dict[str, tuple[str | None, str | None, str | None]] = {}
    daily_beats: Counter[str] = Counter()
    all_beats: list[dict[str, Any]] = []

    contrib_beaten_pids: dict[str, set[str]] = defaultdict(set)
    contrib_record_pids: dict[str, list[str]] = defaultdict(list)
    contrib_first_bloods: Counter[str] = Counter()
    contrib_total_beats: Counter[str] = Counter()
    contrib_closed_records: Counter[str] = Counter()
    contrib_built_on: Counter[str] = Counter()
    contrib_dethroned: dict[str, list[dict[str, Any]]] = defaultdict(list)
    contrib_toolchains: dict[str, Counter[str]] = defaultdict(Counter)

    # Also capture scouts/lit if credits.json wasn't present.
    if not credits:
        for p in papers:
            for k in ("scouted_by", "formalized_by"):
                obj = p.get(k)
                if isinstance(obj, dict) and obj.get("handle"):
                    s = str(obj["handle"]).lower()
                    contrib_curated[s] += 1
                    handle_case.setdefault(s, str(obj["handle"]))
                    if obj.get("contributor"):
                        display_names.setdefault(s, str(obj["contributor"]))
            for lr in p.get("literature_records") or []:
                rb = lr.get("reported_by") or {}
                if rb.get("handle"):
                    s = str(rb["handle"]).lower()
                    contrib_lit[s] += 1
                    handle_case.setdefault(s, str(rb["handle"]))

    # Index (pid, artifact) -> owner slug across all verified improvements so explicit
    # builds_on citations match BeatArXiv's "Built On by Others" counts exactly.
    artifact_owner: dict[tuple[str, str], str] = {}
    for p in papers:
        pid_key = str(p["id"])
        for vi in p.get("verified_improvements") or []:
            art_key = str(vi.get("artifact") or "")
            h_slug = str(vi.get("handle") or "").strip().lower()
            if art_key and h_slug:
                artifact_owner[(pid_key, art_key)] = h_slug

    built_on_citations: dict[str, set[tuple[str, str, str]]] = defaultdict(set)
    for p in papers:
        citing_pid = str(p["id"])
        for idx_vi, vi in enumerate(p.get("verified_improvements") or []):
            citing_slug = str(vi.get("handle") or "").strip().lower()
            citing_art = str(vi.get("artifact") or f"#{idx_vi}")
            if not citing_slug:
                continue
            for ref in vi.get("builds_on") or []:
                if not isinstance(ref, dict):
                    continue
                ref_pid = str(ref.get("target") or citing_pid)
                ref_art = str(ref.get("artifact") or "")
                owner = artifact_owner.get((ref_pid, ref_art))
                if owner and owner != citing_slug:
                    built_on_citations[owner].add((citing_pid, citing_art, citing_slug))
    for owner, cites in built_on_citations.items():
        contrib_built_on[owner] = len(cites)

    for p in papers:
        pid = p["id"]
        bound = p["bound"]
        status = str(p.get("status") or "open")
        diff = str(p.get("difficulty") or "frontier")
        direction = str(bound.get("direction") or "maximize")
        base = bound.get("paper_baseline")
        best = bound.get("best_verified")
        opp = bound.get("opposite_bound")
        known_exact = bool(bound.get("known_exact"))
        vis: list[dict[str, Any]] = list(p.get("verified_improvements") or [])
        lits: list[dict[str, Any]] = list(p.get("literature_records") or [])

        # Sort verified improvements chronologically preserving original order on same date.
        ordered_vis = sorted(
            enumerate(vis),
            key=lambda pair: (str(pair[1].get("date") or "9999-99-99"), pair[0]),
        )

        # Register handles/names and record beats.
        contrib_best_val: dict[str, float] = {}
        beat_contributors: list[str] = []
        seen_c: set[str] = set()
        first_blood_awarded = False

        for _, vi in ordered_vis:
            raw_handle = str(vi.get("handle") or "").strip()
            slug = raw_handle.lower()
            d_str = str(vi.get("date") or "")
            val = vi.get("metric_value")
            model = str(vi.get("model") or "").strip()
            already_pub = _is_already_published(vi, lits, direction)
            if d_str:
                daily_beats[d_str] += 1
            if slug:
                handle_case.setdefault(slug, raw_handle)
                if vi.get("contributor"):
                    display_names.setdefault(slug, str(vi["contributor"]))
                contrib_total_beats[slug] += 1
                if model:
                    contrib_toolchains[slug][model] += 1
                if not already_pub:
                    contrib_beaten_pids[slug].add(pid)
                    if not first_blood_awarded:
                        contrib_first_bloods[slug] += 1
                        first_blood_awarded = True
                if slug not in seen_c:
                    seen_c.add(slug)
                    beat_contributors.append(slug)
                if isinstance(val, (int, float)) and (
                    slug not in contrib_best_val
                    or _is_strictly_better(float(val), contrib_best_val[slug], direction)
                ):
                    contrib_best_val[slug] = float(val)

            all_beats.append(
                {
                    "pid": pid,
                    "label": labels.get(pid, pid),
                    "title": str(p.get("title") or ""),
                    "status": status,
                    "direction": direction,
                    "baseline": base,
                    "opposite_bound": opp,
                    "value": val,
                    "date": d_str,
                    "slug": slug,
                    "handle": handle_case.get(slug, raw_handle) if slug else "",
                    "name": display_names.get(slug, str(vi.get("contributor") or raw_handle)),
                    "model": model,
                }
            )

        # Determine active record holder (strictly aligned with BeatArXiv's active_record_index).
        holder_slug: str | None = None
        holder_handle: str | None = None
        holder_display: str | None = None

        if pid in credit_active_holder:
            holder_slug, holder_handle, _ = credit_active_holder[pid]
            holder_display = f"@{holder_handle}"
        else:
            best_vi = _active_record_improvement(p)
            if best_vi is not None and best_vi.get("handle"):
                raw_h = str(best_vi["handle"]).strip()
                holder_slug = raw_h.lower()
                holder_handle = handle_case.get(holder_slug, raw_h)
                holder_display = f"@{holder_handle}"
            elif status in {"beaten", "closed"}:
                lit_match = next(
                    (lr for lr in reversed(lits) if lr.get("metric_value") == best),
                    lits[-1] if lits else None,
                )
                if lit_match and lit_match.get("author"):
                    holder_display = f"Literature · {lit_match['author']}"

        holders_map[pid] = (holder_slug, holder_handle, holder_display)
        if holder_slug:
            contrib_record_pids[holder_slug].append(pid)
            if status == "closed":
                contrib_closed_records[holder_slug] += 1

        # Dethroned / challenged tracking.
        for slug, their_best in contrib_best_val.items():
            if holder_slug == slug:
                continue
            if isinstance(best, (int, float)) and _is_strictly_better(
                float(best), their_best, direction
            ):
                contrib_dethroned[slug].append(
                    {
                        "id": pid,
                        "label": labels.get(pid, pid),
                        "yours": their_best,
                        "best": best,
                        "holder_slug": holder_slug,
                        "holder_display": holder_display or "Board record",
                    }
                )

        progress = _corridor_progress(base, best, opp, status, known_exact)
        last_date = ordered_vis[-1][1].get("date") if ordered_vis else None
        benchmarks.append(
            {
                "id": pid,
                "label": labels.get(pid, pid),
                "title": str(p.get("title") or ""),
                "status": status,
                "diff": diff,
                "cat": str(p.get("category") or ""),
                "field": _classify_field(p),
                "dir": "min" if direction == "minimize" else "max",
                "base": base,
                "best": best,
                "opp": opp,
                "exact": status == "closed" or (known_exact and opp is not None and best == opp),
                "progress": progress,
                "holder": holder_slug,
                "holder_display": holder_display,
                "beats": len(vis),
                "contributors": beat_contributors,
                "last_date": last_date,
            }
        )

    # Assemble contributor summaries for every contributor directory + active handle.
    all_slugs = (
        contrib_pages
        | set(handle_case)
        | set(contrib_beaten_pids)
        | set(contrib_curated)
        | set(contrib_lit)
        | set(contrib_audits)
    )
    contributors: dict[str, ContributorSummary] = {}
    for slug in sorted(all_slugs):
        handle = handle_case.get(slug, slug)
        name = display_names.get(slug, handle)
        toolchains = tuple(contrib_toolchains[slug].most_common(12))
        contributors[slug] = ContributorSummary(
            slug=slug,
            handle=handle,
            name=name,
            has_page=slug in contrib_pages,
            records=len(contrib_record_pids[slug]),
            beaten=len(contrib_beaten_pids[slug]),
            first_bloods=contrib_first_bloods[slug],
            total_beats=contrib_total_beats[slug],
            built_on=contrib_built_on[slug],
            literature=contrib_lit[slug],
            curated=contrib_curated[slug],
            audits=contrib_audits[slug],
            closed_records=contrib_closed_records[slug],
            record_ids=tuple(contrib_record_pids[slug]),
            dethroned=tuple(contrib_dethroned[slug]),
            toolchains=toolchains,
        )

    # Build cumulative collective timeline.
    sorted_dates = sorted(d for d in daily_beats if len(d) == 10)
    timeline: list[dict[str, Any]] = []
    running = 0
    for d_str in sorted_dates:
        n_day = daily_beats[d_str]
        running += n_day
        timeline.append({"d": d_str, "n": n_day, "cum": running})

    max_date_str = sorted_dates[-1] if sorted_dates else date.today().isoformat()
    max_dt = date.fromisoformat(max_date_str)
    cutoff_30 = (max_dt - timedelta(days=29)).isoformat()
    cutoff_7 = (max_dt - timedelta(days=6)).isoformat()

    recent_30_beats = [b for b in all_beats if b["date"] and b["date"] >= cutoff_30]
    recent_7_beats = [b for b in all_beats if b["date"] and b["date"] >= cutoff_7]

    # Rolling 30-day leaderboard.
    r30_beats: Counter[str] = Counter()
    r30_pids: dict[str, set[str]] = defaultdict(set)
    r7_beats: Counter[str] = Counter()
    r30_latest: dict[str, str] = {}
    for b in recent_30_beats:
        slug = b["slug"]
        if not slug:
            continue
        r30_beats[slug] += 1
        r30_pids[slug].add(b["pid"])
        if b["date"] > r30_latest.get(slug, ""):
            r30_latest[slug] = b["date"]
    for b in recent_7_beats:
        slug = b["slug"]
        if slug:
            r7_beats[slug] += 1

    recent30_rows: list[dict[str, Any]] = []
    for slug, count30 in r30_beats.items():
        c = contributors[slug]
        recent30_rows.append(
            {
                "slug": slug,
                "handle": c.handle,
                "name": c.name,
                "has_page": c.has_page,
                "beats_30d": count30,
                "benchmarks_30d": len(r30_pids[slug]),
                "beats_7d": r7_beats[slug],
                "records": c.records,
                "latest": r30_latest.get(slug, ""),
            }
        )
    recent30_rows.sort(
        key=lambda r: (-r["beats_7d"], -r["benchmarks_30d"], -r["beats_30d"], r["slug"])
    )

    # Biggest Jumps leaderboard (deduplicated per (pid, slug), taking each contributor's best on that benchmark).
    best_per_pair: dict[tuple[str, str], dict[str, Any]] = {}
    for b in all_beats:
        val = b["value"]
        base = b["baseline"]
        opp = b["opposite_bound"]
        if not isinstance(val, (int, float)) or not isinstance(base, (int, float)):
            continue
        if not _is_strictly_better(float(val), float(base), b["direction"]):
            continue
        rel_gain = abs(float(val) - float(base)) / max(1.0, abs(float(base)))
        corridor_pct: float | None = None
        if isinstance(opp, (int, float)) and opp != base:
            corridor_pct = max(0.0, min(1.0, abs(float(val) - float(base)) / abs(float(opp) - float(base))))
        score = max(corridor_pct or 0.0, min(1.0, rel_gain))
        # Reward exact closure and huge relative jumps cleanly.
        if b["status"] == "closed" and corridor_pct == 1.0:
            score += 0.25
        key = (b["pid"], b["slug"] or b["name"])
        entry = {
            **b,
            "rel_gain": rel_gain,
            "corridor_pct": corridor_pct,
            "score": score,
        }
        prev = best_per_pair.get(key)
        if prev is None or entry["score"] > prev["score"]:
            best_per_pair[key] = entry

    biggest_jumps = sorted(
        best_per_pair.values(),
        key=lambda e: (-e["score"], -e["rel_gain"], e["date"], e["pid"]),
    )[:15]

    # Next Dominoes: Closest to Exact, Contested Races, Ready for First Blood.
    closest_exact: list[dict[str, Any]] = []
    for bm in benchmarks:
        if bm["status"] == "closed":
            continue
        opp = bm["opp"]
        best = bm["best"]
        if isinstance(opp, (int, float)) and isinstance(best, (int, float)) and opp != best:
            gap = abs(float(opp) - float(best))
            rel_gap = gap / max(1.0, abs(float(opp)))
            closest_exact.append({**bm, "gap": gap, "rel_gap": rel_gap})
    closest_exact.sort(key=lambda x: (x["gap"] > 5, x["rel_gap"], x["gap"], x["id"]))

    contested = [
        bm for bm in benchmarks if bm["beats"] >= 2
    ]
    contested.sort(
        key=lambda x: (
            -len(x["contributors"]),
            -x["beats"],
            -date.fromisoformat(x["last_date"]).toordinal() if x.get("last_date") else 0,
            x["id"],
        )
    )

    first_blood = [
        bm for bm in benchmarks if bm["status"] == "open" and bm["diff"] == "accessible"
    ]
    first_blood.sort(
        key=lambda x: (
            0 if isinstance(x["opp"], (int, float)) else 1,
            abs(float(x["opp"]) - float(x["best"])) / max(1.0, abs(float(x["opp"])))
            if isinstance(x["opp"], (int, float)) and isinstance(x["best"], (int, float))
            else 999.0,
            x["id"],
        )
    )

    collective = {
        "total": len(benchmarks),
        "beaten_total": sum(1 for bm in benchmarks if bm["status"] in {"beaten", "closed"}),
        "beaten_only": sum(1 for bm in benchmarks if bm["status"] == "beaten"),
        "closed": sum(1 for bm in benchmarks if bm["status"] == "closed"),
        "open": sum(1 for bm in benchmarks if bm["status"] == "open"),
        "accessible_open": len(first_blood),
        "verified_beats": len(all_beats),
        "contributors": len(contrib_pages) or len(contributors),
        "recent_30d_beats": len(recent_30_beats),
        "recent_7d_beats": len(recent_7_beats),
        "window_start": cutoff_30,
        "window_end": max_date_str,
        "timeline": timeline,
    }

    specimens = _build_specimens(papers_by_id, labels, holders_map, home_soup)

    return BoardObservatory(
        benchmarks=benchmarks,
        collective=collective,
        contributors=contributors,
        specimens=specimens,
        recent30_window=(cutoff_30, cutoff_7, max_date_str),
        recent30_rows=recent30_rows,
        biggest_jumps=biggest_jumps,
        dominoes={
            "closest_exact": closest_exact[:8],
            "contested": contested[:8],
            "first_blood": first_blood[:8],
        },
    )


def _format_gap(bm: dict[str, Any]) -> str:
    gap = bm.get("gap")
    if gap is None:
        return ""
    if float(gap).is_integer():
        return f"gap {int(gap):,}"
    return f"gap {gap:,.4g}"


def _build_recent30_panel_html(obs: BoardObservatory) -> str:
    cutoff_30, cutoff_7, max_date = obs.recent30_window
    if not obs.recent30_rows:
        return (
            '<div class="lb-panel hidden" id="lb-recent30">'
            '<p class="pub-meta">No verified beats recorded in the latest 30-day window.</p>'
            "</div>"
        )
    max_b = max(r["beats_30d"] for r in obs.recent30_rows) or 1
    rows_html: list[str] = []
    for idx, row in enumerate(obs.recent30_rows, 1):
        rank_cls = f"rank-{idx}" if idx <= 3 else "rank-4"
        width = max(8, round(100 * row["beats_30d"] / max_b))
        link = (
            f'<a class="contributor-link" href="contributors/{escape(row["slug"])}/">@{escape(row["handle"])}</a>'
            if row["has_page"]
            else f"@{escape(row['handle'])}"
        )
        pulse = f'<span class="lb-pulse-pill">+{row["beats_7d"]}</span>' if row["beats_7d"] else "—"
        rows_html.append(
            "<tr>"
            f'<td><span class="rank-pill {rank_cls}">#{idx}</span></td>'
            f"<td>{escape(row['name'])} ({link})</td>"
            f"<td>{pulse}</td>"
            f'<td><strong>{row["benchmarks_30d"]}</strong>'
            f'<div class="lb-bar-wrap"><div class="lb-bar" style="width:{width}%"></div></div></td>'
            f"<td>{row['beats_30d']}</td>"
            f"<td>{row['records']}</td>"
            f'<td class="mono-cell">{escape(row["latest"])}</td>'
            "</tr>"
        )
    return (
        '<div class="lb-panel hidden" id="lb-recent30">'
        f'<p class="lb-window-note">Rolling 30-day window ({escape(cutoff_30)} to {escape(max_date)}), '
        f"sorted by latest 7-day burst ({escape(cutoff_7)}+) and benchmarks beaten.</p>"
        '<div class="table-wrap"><table><thead><tr>'
        "<th>Rank</th><th>Contributor</th><th>Last 7d</th><th>Benchmarks (30d)</th>"
        "<th>Beats (30d)</th><th>Records Held</th><th>Latest Beat</th>"
        f"</tr></thead><tbody>{''.join(rows_html)}</tbody></table></div></div>"
    )


def _build_jumps_panel_html(obs: BoardObservatory) -> str:
    if not obs.biggest_jumps:
        return (
            '<div class="lb-panel hidden" id="lb-jumps">'
            '<p class="pub-meta">No verified bound jumps recorded yet.</p></div>'
        )
    rows_html: list[str] = []
    for idx, item in enumerate(obs.biggest_jumps, 1):
        rank_cls = f"rank-{idx}" if idx <= 3 else "rank-4"
        slug = item["slug"]
        has_page = slug in obs.contributors and obs.contributors[slug].has_page
        who = (
            f'<a class="contributor-link" href="contributors/{escape(slug)}/">@{escape(item["handle"])}</a>'
            if has_page
            else escape(item["name"])
        )
        base_s = _fmt_num(item["baseline"])
        val_s = _fmt_num(item["value"])
        sign = "-" if item["direction"] == "minimize" else "+"
        rel_pct = f"{sign}{item['rel_gain'] * 100:.1f}%"
        if item["corridor_pct"] is not None:
            corr_badge = (
                '<span class="jump-badge jump-exact">Exact 100%</span>'
                if item["status"] == "closed" and item["corridor_pct"] >= 0.9999
                else f'<span class="jump-badge">{item["corridor_pct"] * 100:.0f}% corridor</span>'
            )
        else:
            corr_badge = f'<span class="jump-badge">{rel_pct}</span>'
        rows_html.append(
            "<tr>"
            f'<td><span class="rank-pill {rank_cls}">#{idx}</span></td>'
            f'<td><a href="problems/{escape(item["pid"])}/">{escape(item["label"])}</a></td>'
            f"<td>{who}</td>"
            f'<td class="mono-cell">{escape(base_s)} &rarr; <strong>{escape(val_s)}</strong> '
            f'<span class="delta-pill">{escape(rel_pct)}</span></td>'
            f"<td>{corr_badge}</td>"
            f'<td class="mono-cell">{escape(item["date"])}</td>'
            "</tr>"
        )
    return (
        '<div class="lb-panel hidden" id="lb-jumps">'
        '<p class="lb-window-note">Single-breakthrough improvements ranked by bound corridor closed and relative gain.</p>'
        '<div class="table-wrap"><table><thead><tr>'
        "<th>Rank</th><th>Benchmark</th><th>Contributor</th><th>Jump (Baseline &rarr; Value)</th>"
        "<th>Impact</th><th>Date</th>"
        f"</tr></thead><tbody>{''.join(rows_html)}</tbody></table></div></div>"
    )


def _build_dominoes_panel_html(obs: BoardObservatory) -> str:
    def render_col(title: str, subtitle: str, items: list[dict[str, Any]], mode: str) -> str:
        li_parts: list[str] = []
        for bm in items:
            pid = bm["id"]
            if mode == "closest":
                meta = (
                    f'{escape(_fmt_num(bm["best"]))} vs {escape(_fmt_num(bm["opp"]))} · '
                    f'<strong>{escape(_format_gap(bm))}</strong>'
                )
                pill = '<span class="domino-pill domino-warn">Close</span>'
            elif mode == "contested":
                n_ppl = len(bm["contributors"])
                meta = f'{bm["beats"]} beats · {n_ppl} contributor{"s" if n_ppl != 1 else ""}'
                if bm["holder_display"]:
                    meta += f' · {escape(bm["holder_display"])}'
                pill = '<span class="domino-pill domino-beaten">Active</span>'
            else:
                opp_txt = f' · target bound {escape(_fmt_num(bm["opp"]))}' if bm["opp"] is not None else ""
                meta = f'Baseline {escape(_fmt_num(bm["base"]))}{opp_txt}'
                pill = '<span class="domino-pill domino-open">Starter</span>'
            li_parts.append(
                '<li class="domino-item">'
                f'<div class="domino-top"><a href="problems/{escape(pid)}/">{escape(bm["label"])}</a>{pill}</div>'
                f'<div class="domino-meta">{meta}</div>'
                "</li>"
            )
        body = (
            f'<ul class="domino-list" role="list">{"".join(li_parts)}</ul>'
            if li_parts
            else '<p class="pub-meta">None right now.</p>'
        )
        return (
            '<div class="domino-col">'
            f"<h3>{escape(title)}</h3>"
            f'<p class="domino-sub">{escape(subtitle)}</p>'
            f"{body}</div>"
        )

    cols = "".join(
        [
            render_col(
                "Closest to Exact",
                "Smallest remaining gap between best verified and opposite bound.",
                obs.dominoes["closest_exact"],
                "closest",
            ),
            render_col(
                "Contested Races",
                "Benchmarks with back-and-forth verified records across contributors.",
                obs.dominoes["contested"],
                "contested",
            ),
            render_col(
                "Ready for First Blood",
                "Open benchmarks marked accessible, waiting for a first verified beat.",
                obs.dominoes["first_blood"],
                "first_blood",
            ),
        ]
    )
    return (
        '<div class="lb-panel hidden" id="lb-dominoes">'
        f'<div class="domino-grid">{cols}</div>'
        "</div>"
    )


def inject_observatory_html(page: BeautifulSoup, obs: BoardObservatory) -> None:
    """Attach the Hero Specimen Showcase, Frontier Wall, Lab Mode UI, and Leaderboard tabs."""
    header = page.select_one("header")
    main = page.select_one("main")
    if header is None or main is None:
        raise ValueError("Missing header or main element on homepage")

    # 1. Header nav pill for Lab Mode.
    nav = header.select_one(".header-right nav")
    if nav is not None:
        lab_btn = BeautifulSoup(
            '<button type="button" class="lab-nav-btn" id="lab-nav-btn" aria-haspopup="dialog">'
            '<span class="lab-dot" aria-hidden="true"></span>'
            '<span id="lab-nav-label">Your Lab</span>'
            "</button>",
            "html.parser",
        )
        nav.append(lab_btn)

    # 2. Restructure .intro into [welcome, Specimen Showcase] and place #agent-assignment cleanly below .intro.
    intro = header.select_one(".intro")
    agent_box = header.select_one("#agent-assignment")
    if intro is not None and agent_box is not None:
        specimen_shell = BeautifulSoup(
            '<aside class="specimen-card" id="specimen-showcase" aria-label="Verified mathematical witness showcase">'
            '<div class="specimen-top">'
            '<span class="specimen-kicker">Verified Witness</span>'
            '<div class="specimen-nav">'
            '<button type="button" class="specimen-step" id="specimen-prev" aria-label="Previous specimen">&larr;</button>'
            '<span class="specimen-counter" id="specimen-counter">1 / 1</span>'
            '<button type="button" class="specimen-step" id="specimen-next" aria-label="Next specimen">&rarr;</button>'
            "</div>"
            "</div>"
            '<div class="specimen-stage">'
            '<svg id="specimen-svg" viewBox="0 0 360 210" role="img" aria-label="Mathematical witness diagram"></svg>'
            "</div>"
            '<div class="specimen-caption">'
            '<div class="specimen-caption-main">'
            '<a class="specimen-title" id="specimen-title" href="#catalog">Loading verified witness…</a>'
            '<span class="specimen-delta" id="specimen-delta"></span>'
            "</div>"
            '<div class="specimen-caption-sub" id="specimen-sub"></div>'
            "</div>"
            '<div class="specimen-pills" id="specimen-pills" role="tablist" aria-label="Choose specimen"></div>'
            "</aside>",
            "html.parser",
        )
        # Move #agent-assignment right after .intro so hero top row is [Welcome | Specimen Showcase].
        intro.insert_after(agent_box.extract())
        intro.append(specimen_shell)

    # 3. Personal Lab Strip (hidden until pinned) + Frontier Wall at the top of <main>.
    c = obs.collective
    pct_beaten = round(100 * c["beaten_total"] / max(1, c["total"]))
    lab_strip = BeautifulSoup(
        '<section class="lab-strip" id="lab-strip" aria-label="Your pinned Lab" hidden></section>',
        "html.parser",
    )
    frontier_wall = BeautifulSoup(
        '<section class="frontier-wall" id="frontier-wall" aria-labelledby="frontier-heading">'
        '<div class="frontier-head">'
        '<div class="frontier-title-block">'
        f'<p class="frontier-eyebrow">Collective Observatory · {c["beaten_only"]} improved + {c["closed"]} exact closed</p>'
        '<h2 id="frontier-heading">The Frontier</h2>'
        '<div class="frontier-kpis">'
        f'<div class="fkpi"><span class="fkpi-v fkpi-beaten">{c["beaten_total"]} / {c["total"]}</span>'
        f'<span class="fkpi-l">Beaten or Closed ({pct_beaten}%)</span></div>'
        f'<div class="fkpi"><span class="fkpi-v fkpi-closed">{c["closed"]}</span>'
        '<span class="fkpi-l">Exact Closed</span></div>'
        f'<div class="fkpi"><span class="fkpi-v">{c["verified_beats"]}</span>'
        '<span class="fkpi-l">Verified Beats</span></div>'
        f'<div class="fkpi"><span class="fkpi-v">{c["contributors"]}</span>'
        '<span class="fkpi-l">Contributors</span></div>'
        f'<div class="fkpi fkpi-pill"><span class="fkpi-v">+{c["recent_30d_beats"]}</span>'
        '<span class="fkpi-l">Last 30d Beats</span></div>'
        "</div>"
        "</div>"
        '<div class="frontier-velocity">'
        '<div class="velocity-head">'
        '<span>Collective velocity</span>'
        '<span class="velocity-readout" id="velocity-readout">'
        f'{c["verified_beats"]} cumulative beats</span>'
        "</div>"
        '<svg id="velocity-svg" viewBox="0 0 320 76" role="img" aria-label="Cumulative verified improvements over time"></svg>'
        "</div>"
        "</div>"
        '<div class="frontier-controls">'
        '<div class="frontier-group-tabs" role="group" aria-label="Group frontier benchmarks">'
        '<button type="button" class="fgroup-btn active" data-fgroup="all" aria-pressed="true">All</button>'
        '<button type="button" class="fgroup-btn" data-fgroup="field" aria-pressed="false">By Field</button>'
        '<button type="button" class="fgroup-btn" data-fgroup="status" aria-pressed="false">By Status</button>'
        "</div>"
        '<div class="frontier-legend" aria-label="Status legend">'
        '<span class="fleg"><i class="fleg-swatch fleg-closed"></i>Closed exact</span>'
        '<span class="fleg"><i class="fleg-swatch fleg-beaten"></i>Beaten (corridor fill)</span>'
        '<span class="fleg"><i class="fleg-swatch fleg-starter"></i>Accessible open</span>'
        '<span class="fleg"><i class="fleg-swatch fleg-open"></i>Frontier open</span>'
        '<label class="fleg-lab-toggle" id="lab-highlight-wrap" hidden>'
        '<input type="checkbox" id="lab-highlight-toggle" checked> Highlight my Lab'
        "</label>"
        "</div>"
        "</div>"
        '<div class="frontier-mosaic" id="frontier-mosaic" role="region" aria-label="All benchmarks status mosaic"></div>'
        '<div class="frontier-inspector" id="frontier-inspector" aria-live="polite">'
        f'<span>Hover or focus any of the <strong>{c["total"]}</strong> tiles to inspect bounds, gap, and record holder. Click a tile to jump to its card.</span>'
        "</div>"
        "</section>",
        "html.parser",
    )
    main.insert(0, frontier_wall)
    main.insert(0, lab_strip)

    # 4. Upgrade #leaderboards with Last 30 Days, Biggest Jumps, and Next Dominoes tabs.
    lb = page.select_one("#leaderboards")
    if lb is not None:
        tabs = lb.select_one(".lb-tabs")
        if tabs is not None:
            for tab_id, tab_label in (
                ("recent30", "Last 30 Days"),
                ("jumps", "Biggest Jumps"),
                ("dominoes", "Next Dominoes"),
            ):
                btn = page.new_tag("button", attrs={"class": "tab-btn", "data-tab": tab_id})
                btn.string = tab_label
                tabs.append(btn)
        lb.append(BeautifulSoup(_build_recent30_panel_html(obs), "html.parser"))
        lb.append(BeautifulSoup(_build_jumps_panel_html(obs), "html.parser"))
        lb.append(BeautifulSoup(_build_dominoes_panel_html(obs), "html.parser"))

    # 5. Add extended curated specimens to #witness-select in #witness-viz.
    wit_sel = page.select_one("#witness-select")
    if wit_sel is not None:
        for spec in reversed(obs.specimens):
            if spec["kind"] in {
                "hexagon_dissection",
                "torus_quilt",
                "queens_board",
                "ruler_comb",
                "grid_lattice",
                "bit_necklace",
            }:
                opt = page.new_tag("option", value=f"ob:{spec['id']}")
                who = f" · {spec['holder_display']}" if spec.get("holder_display") else ""
                opt.string = (
                    f"{spec['short_title']} ({_fmt_num(spec['baseline'])} → "
                    f"{_fmt_num(spec['best'])}){who}"
                )
                wit_sel.insert(0, opt)

    # 6. Tag catalog cards with data-holder for Lab filtering (without touching article.card IDs).
    holder_by_pid = {bm["id"]: bm["holder"] for bm in obs.benchmarks if bm.get("holder")}
    for card in page.select("#catalog article.card"):
        pid = str(card.get("data-id") or "")
        if pid in holder_by_pid:
            card["data-holder"] = str(holder_by_pid[pid])

    # 7. Native <dialog id="lab-modal"> for zero-backend Lab selection.
    lab_modal = BeautifulSoup(
        '<dialog id="lab-modal" class="lab-dialog" aria-labelledby="lab-modal-title">'
        '<div class="lab-dialog-head">'
        '<div><strong id="lab-modal-title">Your Lab</strong>'
        '<p class="lab-dialog-sub">Pin a contributor handle locally in this browser (no login required).</p></div>'
        '<button type="button" class="action-link" id="lab-modal-close">Close</button>'
        "</div>"
        '<form id="lab-handle-form" class="lab-handle-form">'
        '<label class="sr-only" for="lab-handle-input">GitHub handle</label>'
        '<input type="text" id="lab-handle-input" placeholder="Enter or filter @handle (e.g. queelius, sc0ttbr0wn)…" autocomplete="off" spellcheck="false">'
        '<button type="submit" class="btn btn-primary">Pin Lab</button>'
        "</form>"
        '<p class="lab-form-error" id="lab-handle-error" role="alert" hidden></p>'
        '<div class="lab-picker-list" id="lab-picker-list" role="list"></div>'
        '<div class="lab-dialog-foot">'
        '<a class="action-link" id="lab-starter-cta" href="?status=open&amp;difficulty=accessible&amp;view=compact#catalog">New here? Explore starter problems &rarr;</a>'
        '<button type="button" class="action-link" id="lab-unpin-btn" hidden>Unpin Lab</button>'
        "</div>"
        "</dialog>",
        "html.parser",
    )
    body = page.select_one("body")
    if body is not None:
        body.append(lab_modal)
        # 8. Embed compact offline observatory data JSON safely.
        data_tag = page.new_tag("script", id="onebetter-data", type="application/json")
        data_tag.string = json.dumps(obs.to_client_json(), separators=(",", ":"), allow_nan=False).replace(
            "<", r"\u003c"
        )
        body.append(data_tag)
