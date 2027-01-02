"""Apply the OneBetter identity to a fresh BeatArXiv site build."""
from __future__ import annotations

import argparse
import json
import shutil
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urlencode, urljoin, urlsplit

from bs4 import BeautifulSoup, Tag

from lab_pages import upgrade_contributor_page, upgrade_directory_page
from observatory import BoardObservatory, build_observatory, inject_observatory_html

DOMAIN = "onebetter.beatarxiv.org"
ROOT = "https://beatarxiv.org/"
PUBLIC_ROOT = f"https://{DOMAIN}/"
SOURCE_JOIN = ROOT + "join.txt"
ONEBETTER_JOIN = PUBLIC_ROOT + "join.txt"
OG_IMAGE_FILENAME = "og-image.png"
ASSETS = Path(__file__).resolve().parent
OG_IMAGE_SRC = ASSETS / OG_IMAGE_FILENAME
OG_IMAGE_URL = PUBLIC_ROOT + OG_IMAGE_FILENAME
OG_IMAGE_ALT = (
    "OneBetter · BeatArXiv — Improve a mathematical bound and share a witness "
    "anyone can verify."
)
SOCIAL_IMAGE_META: tuple[tuple[str, str, str], ...] = (
    ("property", "og:image", OG_IMAGE_URL),
    ("property", "og:image:width", "1200"),
    ("property", "og:image:height", "630"),
    ("property", "og:image:alt", OG_IMAGE_ALT),
    ("name", "twitter:card", "summary_large_image"),
    ("name", "twitter:image", OG_IMAGE_URL),
)
# The board's join.txt recommends this intersection for a first contribution.
STARTER_FILTERS = {"status": "open", "difficulty": "accessible"}


@dataclass(frozen=True)
class Problem:
    label: str
    starter: bool


def set_meta(page: BeautifulSoup, attr: str, key: str, content: str) -> None:
    existing = page.select_one(f'head meta[{attr}="{key}"]')
    if existing is not None:
        existing["content"] = content
        return
    required(page, "head").append(page.new_tag("meta", attrs={attr: key, "content": content}))


def required(page: Tag, selector: str) -> Tag:
    element = page.select_one(selector)
    if element is None:
        raise ValueError(f"Missing board element {selector}")
    return element


def rewrite_join_url(text: str, *, context: str) -> str:
    if SOURCE_JOIN not in text:
        raise ValueError(f"Expected {SOURCE_JOIN} in {context}")
    return text.replace(SOURCE_JOIN, ONEBETTER_JOIN)


def rewrite_page_urls(page: BeautifulSoup, path: Path, site: Path) -> None:
    """Keep the canonical link, link previews and contributor profiles in sync."""
    relative = quote(path.relative_to(site).as_posix().removesuffix("index.html"))
    source, public = ROOT + relative, PUBLIC_ROOT + relative
    canonical = page.select('head link[rel~="canonical"]')
    if not canonical and not relative:
        link = page.new_tag("link", rel="canonical", href=source)
        required(page, "head").append(link)
        canonical.append(link)
    if not canonical or any(link.get("href") != source for link in canonical):
        raise ValueError(f"Unexpected canonical URL in {path}")
    canonical[0]["href"] = public
    for duplicate in canonical[1:]:
        duplicate.decompose()
    preview = required(page, 'head meta[property="og:url"]')
    if preview.get("content") != source:
        raise ValueError(f"Unexpected preview URL in {path}")
    preview["content"] = public

    for script in page.select('head script[type="application/ld+json"]'):
        data = json.loads(script.get_text())
        if isinstance(data, dict) and data.get("@type") == "Person" and data.get("url") == source:
            data["url"] = public
            # A profile name can contain an HTML closing tag. Keep it inside the script.
            script.string = json.dumps(data, allow_nan=False).replace("<", r"\u003c")


def prepare_home(
    page: BeautifulSoup,
    problems: Mapping[str, Problem],
    obs: BoardObservatory,
) -> None:
    """Keep the board's controls and anchors, including the original copy handler."""
    header = required(page, "header")
    required(header, "h1").string = "OneBetter"
    nav = page.new_tag("nav", attrs={"aria-label": "Scoreboard"})
    for href in ("contributors/", "notes/"):
        item = required(header, f'a[href="{href}"]')
        del item["class"]
        nav.append(item.extract())
    leaderboard = page.new_tag("a", href="#leaderboards")
    leaderboard.string = "Leaderboards"
    nav.insert(0, leaderboard)
    required(header, ".header-right").insert(0, nav)

    lead = required(header, "p.lead")
    lead.string = (
        "Pick a result from a paper or preprint. Beat the current record "
        "and share a witness anyone can verify."
    )
    intro = page.new_tag("div", attrs={"class": "intro"})
    lead.insert_before(intro)
    welcome = page.new_tag("div")
    heading = page.new_tag("h2")
    heading.string = "Improve a mathematical bound."
    welcome.extend([heading, lead.extract(), required(header, ".hero-nav-row").extract()])
    box = required(header, "#agent-assignment")
    intro.extend([welcome, box.extract()])
    copy_btn = required(box, "#copy-prompt-btn")
    required(box, ".agent-box-top").insert_after(copy_btn.extract())
    agent_url = required(box, "a.agent-url")
    agent_url["href"] = "join.txt"
    agent_url.string = rewrite_join_url(agent_url.get_text(strip=True), context="a.agent-url")
    copy_btn["data-copy"] = rewrite_join_url(str(copy_btn.get("data-copy", "")), context="#copy-prompt-btn")
    prompt_code = required(box, "#agent-prompt-code")
    prompt_code.string = rewrite_join_url(prompt_code.get_text(), context="#agent-prompt-code")

    resources = required(header, ".project-resources")
    resources.append(BeautifulSoup(
        '<p>OneBetter and <a href="https://beatarxiv.org/#catalog">BeatArXiv</a> share the same records. '
        'Your bookmarks, agent instructions and contributions still work.</p>', "html.parser"))
    resources.insert_after(BeautifulSoup(
        '<nav aria-label="Projects"><a href="https://beatarxiv.org/">BeatArXiv</a>'
        '<a href="https://seed42.beatarxiv.org/">Seed42</a></nav>', "html.parser"))

    starters = sum(problem.starter for problem in problems.values())
    if starters:
        query = urlencode({**STARTER_FILTERS, "view": "compact"})
        link = page.new_tag("a", href=f"?{query}#catalog", id="starters",
                            attrs={"class": "btn", "title": "Open benchmarks marked accessible"})
        link.string = f"{starters} starter problem" + ("s" if starters != 1 else "")
        required(welcome, ".hero-links").append(link)

    prepare_catalog(page, problems)
    inject_observatory_html(page, obs)
    for element, parent, filename in (
        ("style", "head", "scoreboard.css"),
        ("script", "body", "catalog.js"),
        ("script", "body", "observatory.js"),
    ):
        asset = page.new_tag(element)
        asset.string = (ASSETS / filename).read_text(encoding="utf-8")
        required(page, parent).append(asset)


def prepare_catalog(page: BeautifulSoup, problems: Mapping[str, Problem]) -> None:
    catalog = required(page, "#catalog")
    cards = catalog.select("article.card")
    if len(cards) != len(problems) or {card.get("data-id") for card in cards} != set(problems):
        raise ValueError("Catalog cards do not match papers.json")
    for card in cards:
        pid = str(card["data-id"])
        problem = problems[pid]
        if card.get("id") != f"paper-{pid}":
            raise ValueError(f"Missing bookmark for {pid}")
        # Different benchmarks can come from the same paper. Include their
        # parameters in compact mode so readers can distinguish them.
        title = required(card, ".card-title a")
        full = page.new_tag("span", attrs={"class": "paper-title"})
        full.extend(list(title.contents))
        short = page.new_tag("span", attrs={"class": "problem-title"})
        short.string = problem.label
        title.extend([full, " ", short])
        details = page.new_tag("a", href=f"#paper-{pid}", attrs={"class": "card-details"})
        details.string = "Full benchmark"
        details["aria-label"] = f"Full benchmark for {problem.label}"
        card.append(details)

    required(catalog, "#catalog-count")["role"] = "status"
    first, *rows = catalog.select(".controls-row:has(.filters)")
    for row in rows:
        first.extend(list(row.contents))
        row.decompose()
    required(catalog, ".search-wrap").insert_after(BeautifulSoup(
        '<div class="catalog-tools" hidden>'
        '<label><input type="checkbox" id="compact-view"> Compact view</label>'
        '<button type="button" class="action-link" id="clear-filters">Clear filters</button></div>',
        "html.parser"))
    required(catalog, ".grid").insert_before(BeautifulSoup(
        '<p id="no-matches" hidden>No benchmarks match. Try another search or clear the filters.</p>',
        "html.parser"))


def brand(
    path: Path,
    site: Path,
    problems: Mapping[str, Problem],
    obs: BoardObservatory,
    preparsed: BeautifulSoup | None = None,
) -> str:
    home = path == site / "index.html"
    page = preparsed if preparsed is not None else BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    title = required(page, "head title")
    if home:
        title.string = "OneBetter · Mathematical bounds on BeatArXiv"
        prepare_home(page, problems, obs)
    else:
        title.string = title.get_text().removesuffix(" · BeatArXiv") + " · OneBetter"
        for link in page.select("a.back, nav.back a"):
            if link.get_text(strip=True) in {"BeatArXiv", "← BeatArXiv scoreboard"}:
                link.string = link.get_text().replace("BeatArXiv", "OneBetter")
        contrib_root = site / "contributors"
        if path == contrib_root / "index.html":
            upgrade_directory_page(page)
        elif path.parent.parent == contrib_root:
            upgrade_contributor_page(page, path.parent.name, obs)
    for meta in page.select('meta[property="og:title"], meta[name="twitter:title"]'):
        meta["content"] = title.get_text()
    existing_og_image = page.select_one('head meta[property="og:image"]')
    if not home and existing_og_image is not None:
        img_url = urlsplit(str(existing_og_image.get("content", "")))
        if img_url.hostname != "beatarxiv.org":
            raise ValueError(f"Unexpected source og:image URL in {path}")
        rewritten = img_url._replace(netloc=DOMAIN).geturl()
        set_meta(page, "property", "og:image", rewritten)
        set_meta(page, "name", "twitter:card", "summary_large_image")
        set_meta(page, "name", "twitter:image", rewritten)
    else:
        for attr, key, content in SOCIAL_IMAGE_META:
            set_meta(page, attr, key, content)
    rewrite_page_urls(page, path, site)
    for link in page.select(f'.field-note-cta a[href="{SOURCE_JOIN}"]'):
        link["href"] = "/join.txt"
    link_hub_contributors(page, path, site)
    return str(page)


def link_hub_contributors(page: BeautifulSoup, path: Path, site: Path) -> None:
    """Send links for contributors without a page here to the BeatArXiv hub.

    The hub also lists people who only have Seed42 credits. Field Notes can name them.
    """
    base = ROOT + path.relative_to(site).as_posix()
    for link in page.select('a[href*="contributors/"]'):
        raw = str(link["href"])
        href = urlsplit(raw)
        if href.scheme or href.netloc:
            continue
        target = urlsplit(urljoin(base, raw))
        directory = PurePosixPath(unquote(target.path).removesuffix("/index.html"))
        if directory.parent != PurePosixPath("/contributors") or directory.name == "..":
            continue
        if not (site / "contributors" / directory.name / "index.html").is_file():
            link["href"] = target._replace(path=f"/contributors/{quote(directory.name)}/").geturl()


def check_board(site: Path) -> dict[str, Problem]:
    if (site / "CNAME").read_text().strip() != "beatarxiv.org":
        raise ValueError("Expected a clean BeatArXiv build")
    catalog = json.loads((site / "papers.json").read_bytes())
    match catalog:
        case {"papers": list(papers), "count": int(count), "families": list(families)} if (
            papers and type(count) is int and len(papers) == count
        ):
            titles = {family["family"]: family["title"] for family in families}
        case _:
            raise ValueError("Incomplete board catalog")
    problems: dict[str, Problem] = {}
    for paper in papers:
        match paper:
            case {"id": str(pid), "problem": {"family": str(family), "params": dict(params)}}:
                if not pid or Path(pid).name != pid or pid == ".." or pid in problems:
                    raise ValueError("Invalid or duplicate benchmark ID")
                values = ", ".join(f"{key}={value}" for key, value in params.items())
                label = titles[family] + (f" ({values})" if values else "")
                starter = all(paper.get(k) == v for k, v in STARTER_FILTERS.items())
                problems[pid] = Problem(label, starter)
            case _:
                raise ValueError("Incomplete benchmark")
        for section, filename in (("problems", "index.html"), ("verifiers", "verify.py")):
            entry = site / section / pid / filename
            if not entry.is_file():
                raise FileNotFoundError(entry)
    if not OG_IMAGE_SRC.is_file():
        raise FileNotFoundError(OG_IMAGE_SRC)
    return problems


def publish(site: Path) -> None:
    problems = check_board(site)
    # Validate the whole board before touching the input. A malformed subpage
    # should leave the original build usable for inspection and a retry.
    home = site / "index.html"
    home_soup = BeautifulSoup(home.read_text(encoding="utf-8"), "html.parser")
    obs = build_observatory(site, {pid: p.label for pid, p in problems.items()}, home_soup)
    pages = {home: brand(home, site, problems, obs, preparsed=home_soup)}
    for path in site.rglob("index.html"):
        if path != home:
            pages[path] = brand(path, site, problems, obs)
    for path, html in pages.items():
        path.write_text(html, encoding="utf-8")
    shutil.copyfile(OG_IMAGE_SRC, site / OG_IMAGE_FILENAME)
    (site / "CNAME").write_text(DOMAIN + "\n", encoding="ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site-dir", type=Path, default=Path("site"), help="Fresh board build to brand in place")
    publish(parser.parse_args().site_dir)
