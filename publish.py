"""Apply the OneBetter identity to a fresh BeatArXiv site build."""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urljoin, urlsplit

from bs4 import BeautifulSoup, Tag

DOMAIN = "onebetter.beatarxiv.org"
ROOT = "https://beatarxiv.org/"
PUBLIC_ROOT = f"https://{DOMAIN}/"
SOURCE_JOIN = ROOT + "join.txt"
ONEBETTER_JOIN = PUBLIC_ROOT + "join.txt"
OG_IMAGE_FILENAME = "og-image.png"
OG_IMAGE_SRC = Path(__file__).resolve().parent / OG_IMAGE_FILENAME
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


def set_meta(page: BeautifulSoup, attr: str, key: str, content: str) -> None:
    existing = page.select_one(f'head meta[{attr}="{key}"]')
    if existing is not None:
        existing["content"] = content
        return
    required(page, "head").append(page.new_tag("meta", attrs={attr: key, "content": content}))


def required(page: BeautifulSoup, selector: str) -> Tag:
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


def brand(path: Path, site: Path) -> str:
    home = path == site / "index.html"
    page = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    title = required(page, "head title")
    original = title.get_text()
    if home:
        title.string = "OneBetter · Mathematical bounds on BeatArXiv"
        required(page, "header h1").string = "OneBetter"
        navigation = page.new_tag("nav", attrs={"aria-label": "Projects"})
        navigation["style"] = "font-size:0.9rem;margin-bottom:1rem;color:var(--muted)"
        for label, href in (("BeatArXiv", ROOT), ("Seed42", "https://seed42.beatarxiv.org/")):
            link = page.new_tag("a", href=href)
            link.string = label
            if navigation.contents:
                navigation.append("  ·  ")
            navigation.append(link)
        required(page, "header").insert(0, navigation)
        required(page, "header p.lead").string = (
            "OneBetter is BeatArXiv’s mathematical scoreboard. Improve a bound from a paper "
            "or preprint and share a witness anyone can verify."
        )
        required(page, "header p.lead").insert_after(
            BeautifulSoup('<p class="lead">Already using <a href="https://beatarxiv.org/#catalog">'
                          'BeatArXiv</a>? Your links, agent instructions and contributions still work here. '
                          'Both sites use the same records.</p>', "html.parser")
        )
        agent_url = required(page, "#agent-assignment a.agent-url")
        agent_url["href"] = "join.txt"
        agent_url.string = rewrite_join_url(agent_url.get_text(strip=True), context="#agent-assignment a.agent-url")
        copy_btn = required(page, "#copy-prompt-btn")
        copy_btn["data-copy"] = rewrite_join_url(str(copy_btn.get("data-copy", "")), context="#copy-prompt-btn")
        prompt_code = required(page, "#agent-prompt-code")
        prompt_code.string = rewrite_join_url(prompt_code.get_text(), context="#agent-prompt-code")
    else:
        title.string = original.removesuffix(" · BeatArXiv") + " · OneBetter"
        for link in page.select("a.back, nav.back a"):
            if link.get_text(strip=True) in {"BeatArXiv", "← BeatArXiv scoreboard"}:
                link.string = link.get_text().replace("BeatArXiv", "OneBetter")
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
        parts = PurePosixPath(unquote(target.path)).parts
        match parts:
            case ("/", "contributors", name) | ("/", "contributors", name, "index.html"):
                if name != ".." and not (site / "contributors" / name / "index.html").is_file():
                    link["href"] = target._replace(path=f"/contributors/{quote(name)}/").geturl()


def check_board(site: Path) -> None:
    if (site / "CNAME").read_text().strip() != "beatarxiv.org":
        raise ValueError("Expected a clean BeatArXiv build")
    catalog = json.loads((site / "papers.json").read_bytes())
    match catalog:
        case {"papers": list(papers), "count": int(count)} if papers and len(papers) == count:
            pass
        case _:
            raise ValueError("Incomplete board catalog")
    ids: set[str] = set()
    for paper in papers:
        match paper:
            case {"id": str(pid)} if pid and Path(pid).name == pid and pid != ".." and pid not in ids:
                ids.add(pid)
            case _:
                raise ValueError("Invalid or duplicate benchmark ID")
        for section, filename in (("problems", "index.html"), ("verifiers", "verify.py")):
            entry = site / section / pid / filename
            if not entry.is_file():
                raise FileNotFoundError(entry)
    if not OG_IMAGE_SRC.is_file():
        raise FileNotFoundError(OG_IMAGE_SRC)


def publish(site: Path) -> None:
    check_board(site)
    # Validate the whole board before touching the input. A malformed subpage
    # should leave the original build usable for inspection and a retry.
    home = site / "index.html"
    pages = {home: brand(home, site)}
    for path in site.rglob("index.html"):
        if path != home:
            pages[path] = brand(path, site)
    for path, html in pages.items():
        path.write_text(html, encoding="utf-8")
    shutil.copyfile(OG_IMAGE_SRC, site / OG_IMAGE_FILENAME)
    (site / "CNAME").write_text(DOMAIN + "\n", encoding="ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site-dir", type=Path, default=Path("site"), help="Fresh board build to brand in place")
    publish(parser.parse_args().site_dir)
