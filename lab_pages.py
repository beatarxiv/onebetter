"""Upgrade OneBetter contributor profile pages into personal Lab pages."""
from __future__ import annotations

from collections import Counter
from datetime import date
from html import escape
from pathlib import Path
from typing import Any
from urllib.parse import quote

from bs4 import BeautifulSoup

from observatory import BoardObservatory, ContributorSummary, _fmt_num

ASSETS = Path(__file__).resolve().parent


def _classify_history_entry(label_text: str, classes: list[str]) -> str:
    low = label_text.lower()
    if "entry-beat" in classes or "verified improvement" in low:
        return "beat"
    if "entry-lit" in classes or "literature" in low:
        return "lit"
    if any(k in low for k in ("scout", "formaliz", "source", "relation", "search", "audit")):
        return "curated"
    return "other"


def _build_milestones(
    page: BeautifulSoup,
    summary: ContributorSummary | None,
    stat_map: dict[str, int],
) -> list[tuple[str, str]]:
    badges: list[tuple[str, str]] = []
    records = summary.records if summary else stat_map.get("records held", 0)
    closed = summary.closed_records if summary else 0
    first_bloods = summary.first_bloods if summary else 0
    built_on = max(summary.built_on if summary else 0, stat_map.get("built on by others", 0))
    lit = max(summary.literature if summary else 0, stat_map.get("literature reports", 0))
    curated = max(
        summary.curated if summary else 0,
        stat_map.get("benchmarks scouted", 0) + stat_map.get("benchmarks formalized", 0),
    )
    audits = summary.audits if summary else 0
    has_notes = page.select_one("#field-notes") is not None

    if closed > 0:
        badges.append((f"Exact Closure ({closed})", "lab-badge-gold"))
    if records > 0:
        badges.append((f"Record Holder ({records})", "lab-badge-emerald"))
    if first_bloods > 0:
        badges.append((f"First Blood ({first_bloods})", "lab-badge-emerald"))
    if built_on > 0:
        badges.append((f"Relay Anchor ({built_on})", "lab-badge-accent"))
    if lit > 0:
        badges.append((f"Historian ({lit})", "lab-badge-accent"))
    if curated > 0:
        badges.append((f"Scout & Formalizer ({curated})", "lab-badge"))
    if audits > 0:
        badges.append((f"Auditor ({audits})", "lab-badge-accent"))
    if has_notes:
        badges.append(("Field Author", "lab-badge"))
    return badges


def _build_activity_pulse_html(dates: list[str]) -> str:
    clean_dates = sorted(d for d in dates if len(d) == 10 and d[4] == "-" and d[7] == "-")
    if not clean_dates:
        return ""
    by_day = Counter(clean_dates)
    buckets: list[tuple[str, int]]
    if len(by_day) <= 28:
        buckets = sorted(by_day.items())
        unit = "day"
    else:
        by_week: Counter[str] = Counter()
        for d_str, cnt in by_day.items():
            try:
                iso_y, iso_w, _ = date.fromisoformat(d_str).isocalendar()
                by_week[f"{iso_y}-W{iso_w:02d}"] += cnt
            except ValueError:
                continue
        buckets = sorted(by_week.items())
        unit = "week"

    if len(buckets) < 2:
        return ""

    w, h = 560, 68
    pad_x, pad_top, pad_bot = 12, 10, 14
    plot_w = w - 2 * pad_x
    plot_h = h - pad_top - pad_bot
    max_v = max(v for _, v in buckets) or 1
    n = len(buckets)
    slot = plot_w / max(n, 1)
    bar_w = max(4.0, min(28.0, slot * 0.72))

    rects: list[str] = []
    for idx, (label, count) in enumerate(buckets):
        bh = max(4.0, (count / max_v) * plot_h)
        cx = pad_x + idx * slot + (slot - bar_w) / 2
        cy = pad_top + (plot_h - bh)
        rects.append(
            f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" '
            f'rx="2.5" fill="var(--accent-2)" opacity="0.86">'
            f"<title>{escape(label)}: {count} contribution{'s' if count != 1 else ''}</title></rect>"
        )

    span_text = (
        f"{buckets[0][0]} → {buckets[-1][0]} ({len(clean_dates)} dated entries by {unit})"
        if len(buckets) > 1
        else f"{buckets[0][0]} ({len(clean_dates)} dated {'entry' if len(clean_dates) == 1 else 'entries'})"
    )
    return (
        '<div class="lab-pulse" aria-label="Activity pulse">'
        '<div class="lab-pulse-head">'
        '<span class="lab-pulse-title">Activity Pulse</span>'
        f'<span class="lab-pulse-range">{escape(span_text)}</span>'
        "</div>"
        f'<svg class="lab-pulse-svg" viewBox="0 0 {w} {h}" role="img" '
        f'aria-label="Contribution activity over time">'
        f'<line x1="{pad_x}" y1="{pad_top + plot_h + 1}" x2="{w - pad_x}" y2="{pad_top + plot_h + 1}" '
        f'stroke="var(--border)" stroke-width="1"/>'
        f"{''.join(rects)}</svg></div>"
    )


def _render_trophy_card(bm: dict[str, Any]) -> str:
    pid = str(bm["id"])
    exact = bool(bm.get("exact"))
    base = bm.get("base")
    best = bm.get("best")
    opp = bm.get("opp")
    direction = str(bm.get("dir") or "max")
    progress = bm.get("progress")

    rel_txt = ""
    if isinstance(base, (int, float)) and isinstance(best, (int, float)) and base != 0:
        pct = abs(float(best) - float(base)) / abs(float(base)) * 100
        sign = "-" if direction == "min" else "+"
        rel_txt = f'<span class="trophy-delta">{sign}{pct:.1f}%</span>'

    card_cls = "trophy-card trophy-card-exact" if exact else "trophy-card"
    tag_cls = "trophy-tag trophy-tag-exact" if exact else "trophy-tag"
    tag_txt = "Exact" if exact else "Record"

    if progress is not None:
        fill_pct = max(6, round(float(progress) * 100))
        right_label = f"Target {_fmt_num(opp)}" if opp is not None else "Closed"
        left_label = "100% exact" if exact else f"{round(float(progress) * 100)}% corridor"
    else:
        fill_pct = 100
        left_label = "One-sided frontier"
        right_label = "Open upper" if direction == "max" else "Open lower"

    return (
        f'<div class="{card_cls}">'
        '<div class="trophy-top">'
        f'<a class="trophy-title" href="../../problems/{escape(pid)}/">{escape(str(bm["label"]))}</a>'
        f'<span class="{tag_cls}">{tag_txt}</span>'
        "</div>"
        '<div class="trophy-values">'
        f'<span>{escape(_fmt_num(base))}</span><span>&rarr;</span>'
        f'<strong>{escape(_fmt_num(best))}</strong>{rel_txt}'
        "</div>"
        '<div class="trophy-bar-wrap">'
        f'<div class="trophy-bar"><div class="trophy-bar-fill" style="width:{fill_pct}%"></div></div>'
        f'<div class="trophy-bar-meta"><span>{escape(left_label)}</span><span>{escape(right_label)}</span></div>'
        "</div>"
        "</div>"
    )


def _build_records_section_html(
    slug: str,
    obs: BoardObservatory,
) -> str:
    records = [bm for bm in obs.benchmarks if bm.get("holder") == slug]
    if not records:
        return ""

    # Sort exact closures first, then highest corridor progress, then most recent beat.
    records.sort(
        key=lambda bm: (
            0 if bm.get("exact") else 1,
            -(bm["progress"] if bm.get("progress") is not None else -1.0),
            -(1 if bm.get("beats", 0) >= 2 else 0),
            bm["id"],
        )
    )

    featured = records[:6]
    rest = records[6:]
    featured_html = "".join(_render_trophy_card(bm) for bm in featured)
    more_html = ""
    if rest:
        rest_cards = "".join(_render_trophy_card(bm) for bm in rest)
        more_html = (
            '<details class="lab-more-records">'
            f"<summary>Show all {len(records)} active records (+{len(rest)} more)</summary>"
            f'<div class="lab-records-grid">{rest_cards}</div>'
            "</details>"
        )

    return (
        '<section class="lab-records-section" aria-labelledby="lab-records-heading">'
        '<div class="lab-records-head">'
        '<h2 id="lab-records-heading">Active Records &amp; Highlights</h2>'
        f'<span>{len(records)} active record{"s" if len(records) != 1 else ""} held</span>'
        "</div>"
        f'<div class="lab-records-grid">{featured_html}</div>'
        f"{more_html}"
        "</section>"
    )


def upgrade_contributor_page(
    page: BeautifulSoup,
    slug: str,
    obs: BoardObservatory,
) -> None:
    """Enhance an individual contributor page into an interactive OneBetter Lab page."""
    head = page.select_one("head")
    body = page.select_one("body")
    hero = page.select_one("header.hero")
    if head is None or body is None or hero is None:
        return

    summary = obs.contributors.get(slug.lower())
    handle = summary.handle if summary else slug
    handle_el = hero.select_one(".handle")
    if handle_el is not None:
        parsed_h = handle_el.get_text(strip=True).lstrip("@")
        if parsed_h:
            handle = parsed_h

    # Parse visible stat map from <dl class="stats"> if present.
    stat_map: dict[str, int] = {}
    for row in hero.select("dl.stats > div"):
        dt = row.select_one("dt")
        dd = row.select_one("dd")
        if dt and dd:
            try:
                stat_map[dt.get_text(strip=True).lower()] = int(
                    dd.get_text(strip=True).replace(",", "")
                )
            except ValueError:
                pass

    # 1. Add "Pin as my Lab" + "View on Frontier Wall" actions in .hero-identity.
    identity = hero.select_one(".hero-identity")
    if identity is not None:
        actions = BeautifulSoup(
            '<div class="hero-lab-actions">'
            f'<button type="button" class="pin-lab-btn" id="pin-lab-btn" '
            f'data-slug="{escape(slug.lower())}" data-handle="{escape(handle)}" aria-pressed="false">'
            '<span class="pin-dot" aria-hidden="true"></span>'
            '<span class="pin-lab-label">Pin as my Lab</span>'
            "</button>"
            f'<a class="lab-wall-link" href="../../?lab={escape(quote(handle, safe=""))}#frontier-wall">Frontier view &rarr;</a>'
            "</div>",
            "html.parser",
        )
        identity.append(actions)

    # 2. Add Milestones / Badges strip.
    badges = _build_milestones(page, summary, stat_map)
    if badges:
        badges_html = "".join(
            f'<li class="lab-badge {cls}">{escape(label)}</li>' for label, cls in badges
        )
        badge_list = BeautifulSoup(
            f'<ul class="lab-badges" aria-label="Lab milestones" role="list">{badges_html}</ul>',
            "html.parser",
        )
        links = hero.select_one(".links")
        if links is not None:
            links.insert_after(badge_list)
        elif identity is not None:
            identity.insert_after(badge_list)

    # 3. Upgrade legacy .stack into Lab Agent & Solver Roster only when upstream #agent-roster is absent.
    has_upstream_roster = page.select_one("#agent-roster") is not None
    stack = hero.select_one(".stack") if not has_upstream_roster else None
    if stack is not None:
        lbl = stack.select_one(".stack-label")
        if lbl is not None:
            lbl.string = "Lab Agent & Solver Roster"
            lbl.insert_after(
                BeautifulSoup(
                    '<p class="lab-roster-sub">Agents &amp; toolchains operated in this Lab</p>',
                    "html.parser",
                )
            )
        if summary and summary.toolchains:
            counts = dict(summary.toolchains)
            for chip in stack.select("li.chip"):
                txt = chip.get_text(strip=True)
                cnt = counts.get(txt)
                if cnt:
                    chip.append(
                        BeautifulSoup(
                            f'<span class="chip-count">{cnt} beat{"s" if cnt != 1 else ""}</span>',
                            "html.parser",
                        )
                    )

    # 4. Collect dates across the page's history and insert Activity Pulse SVG.
    history_section = None
    for sec in page.select("section.history"):
        if sec.select_one("#history") is not None:
            history_section = sec
            break
    dates = [
        str(t.get("datetime") or t.get_text(strip=True))
        for t in page.select("section.history time")
    ]
    pulse_html = _build_activity_pulse_html(dates)
    if pulse_html:
        stats_dl = hero.select_one("dl.stats")
        if stats_dl is not None:
            stats_dl.insert_after(BeautifulSoup(pulse_html, "html.parser"))
        else:
            hero.append(BeautifulSoup(pulse_html, "html.parser"))

    # 5. Insert Active Records & Highlights Grid above Contribution History.
    records_html = _build_records_section_html(slug.lower(), obs)
    if records_html:
        target = history_section or page.select_one("section.history")
        if target is not None:
            target.insert_before(BeautifulSoup(records_html, "html.parser"))
        else:
            hero.insert_after(BeautifulSoup(records_html, "html.parser"))

    # 6. Add History Filter Pill Bar & search for Contribution History.
    if history_section is not None:
        ol = history_section.select_one("ol.record-list")
        if ol is not None:
            ol["id"] = "contrib-history-list"
            entries = ol.select(":scope > li.entry")
            kind_counts: Counter[str] = Counter()
            for li in entries:
                span = li.select_one(".entry-meta span")
                label_txt = span.get_text(strip=True) if span else ""
                cls_list = list(li.get("class") or [])
                k = _classify_history_entry(label_txt, cls_list)
                li["data-kind"] = k
                kind_counts[k] += 1

            if len(entries) >= 4 or len(kind_counts) >= 2:
                pill_defs = [
                    ("all", f"All ({len(entries)})"),
                    ("beat", f"Verified Beats ({kind_counts['beat']})"),
                    ("lit", f"Literature ({kind_counts['lit']})"),
                    ("curated", f"Curated ({kind_counts['curated']})"),
                    ("other", f"Other ({kind_counts['other']})"),
                ]
                pill_btns = []
                for key, lbl_txt in pill_defs:
                    if key != "all" and kind_counts[key] == 0:
                        continue
                    active_cls = " active" if key == "all" else ""
                    pressed = "true" if key == "all" else "false"
                    pill_btns.append(
                        f'<button type="button" class="history-pill{active_cls}" '
                        f'data-filter="{key}" aria-pressed="{pressed}">{escape(lbl_txt)}</button>'
                    )
                search_box = (
                    '<input type="text" class="history-filter-input" id="history-filter-input" '
                    'placeholder="Filter by benchmark, ID, or toolchain…" aria-label="Filter contribution history">'
                    if len(entries) >= 15
                    else ""
                )
                controls_html = (
                    '<div class="history-controls" id="history-controls">'
                    f'<div class="history-pills" role="group" aria-label="Filter contribution type">'
                    f"{''.join(pill_btns)}</div>{search_box}</div>"
                    '<p class="history-count-note" id="history-count-note"></p>'
                )
                ol.insert_before(BeautifulSoup(controls_html, "html.parser"))
                if len(entries) > 40:
                    ol.insert_after(
                        BeautifulSoup(
                            '<button type="button" class="history-show-more" id="history-show-more" hidden></button>',
                            "html.parser",
                        )
                    )

    # 7. Inline lab_page.css and lab_page.js.
    css_tag = page.new_tag("style")
    css_tag.string = (ASSETS / "lab_page.css").read_text(encoding="utf-8")
    head.append(css_tag)
    js_tag = page.new_tag("script")
    js_tag.string = (ASSETS / "lab_page.js").read_text(encoding="utf-8")
    body.append(js_tag)


def upgrade_directory_page(page: BeautifulSoup) -> None:
    """Highlight the user's pinned Lab card inside contributors/index.html."""
    head = page.select_one("head")
    body = page.select_one("body")
    if head is None or body is None:
        return
    style = page.new_tag("style")
    style.string = (
        ".entry.is-my-lab { border-color: var(--accent-2); "
        "box-shadow: 0 0 0 2px color-mix(in srgb, var(--accent-2) 22%, transparent); }\n"
        ".my-lab-pill { display: inline-block; margin-left: .45rem; padding: .1rem .48rem; "
        "border-radius: 999px; font: 700 .68rem/1.3 var(--mono); text-transform: uppercase; "
        "background: color-mix(in srgb, var(--accent-2) 16%, transparent); color: var(--accent-2); "
        "border: 1px solid color-mix(in srgb, var(--accent-2) 40%, transparent); vertical-align: middle; }"
    )
    head.append(style)
    script = page.new_tag("script")
    script.string = (
        "(() => {\n"
        "  let saved = '';\n"
        "  try { saved = (localStorage.getItem('onebetter-lab-handle') || '').trim().toLowerCase(); } catch (_) {}\n"
        "  if (!saved) return;\n"
        "  for (const card of document.querySelectorAll('.directory-grid > li.entry')) {\n"
        "    const link = card.querySelector('h2 a[href]');\n"
        "    if (!link) continue;\n"
        "    const slug = (link.getAttribute('href') || '').replace(/\\/+$/, '').toLowerCase();\n"
        "    if (slug === saved) {\n"
        "      card.classList.add('is-my-lab');\n"
        "      const pill = document.createElement('span');\n"
        "      pill.className = 'my-lab-pill';\n"
        "      pill.textContent = 'Your Lab';\n"
        "      link.parentElement?.appendChild(pill);\n"
        "      break;\n"
        "    }\n"
        "  }\n"
        "})();"
    )
    body.append(script)
