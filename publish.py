"""Apply the OneBetter identity to a fresh BeatArXiv site build."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
from urllib.parse import quote, unquote, urlsplit

from bs4 import BeautifulSoup, Tag

DOMAIN = "onebetter.beatarxiv.org"
ROOT = "https://beatarxiv.org/"
SOURCE_JOIN = ROOT + "join.txt"
ONEBETTER_JOIN = f"https://{DOMAIN}/join.txt"
OG_IMAGE_FILENAME = "og-image.png"
OG_IMAGE_SRC = Path(__file__).resolve().parent / OG_IMAGE_FILENAME
OG_IMAGE_URL = f"https://{DOMAIN}/{OG_IMAGE_FILENAME}"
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


def brand(path: Path, site: Path, *, home: bool) -> None:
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
        agent_url.string = rewrite_join_url(agent_url.get_text(strip=True), context="#agent-assignment a.agent-url")
        copy_btn = required(page, "#copy-prompt-btn")
        copy_btn["data-copy"] = rewrite_join_url(str(copy_btn.get("data-copy", "")), context="#copy-prompt-btn")
        prompt_code = required(page, "#agent-prompt-code")
        prompt_code.string = rewrite_join_url(prompt_code.get_text(), context="#agent-prompt-code")
        if page.select_one('head link[rel="canonical"]') is None:
            required(page, "head").append(page.new_tag("link", rel="canonical", href=ROOT))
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
    for tag, attr in (('link[rel="canonical"]', "href"), ('meta[property="og:url"]', "content")):
        element = required(page, tag)
        url = urlsplit(str(element[attr]))
        if url.hostname != "beatarxiv.org":
            raise ValueError(f"Unexpected source URL in {path}")
        element[attr] = url._replace(netloc=DOMAIN).geturl()
    link_hub_contributors(page, path, site)
    path.write_text(str(page), encoding="utf-8")


def link_hub_contributors(page: BeautifulSoup, path: Path, site: Path) -> None:
    """Send links for contributors without a page here to the BeatArXiv hub.

    The hub also lists people who only have Seed42 credits. Field Notes can name them.
    """
    for link in page.select('a[href*="contributors/"]'):
        href = urlsplit(str(link["href"]))
        if href.scheme or href.netloc:
            continue
        target = (path.parent / unquote(href.path)).resolve()
        if target.parent == (site / "contributors").resolve() and not (target / "index.html").is_file():
            link["href"] = f"{ROOT}contributors/{quote(target.name, safe='~')}/"


def publish(site: Path) -> None:
    if (site / "CNAME").read_text().strip() != "beatarxiv.org":
        raise ValueError("Expected a clean BeatArXiv build")
    catalog = json.loads((site / "papers.json").read_bytes())
    papers = catalog["papers"]
    if not papers or len(papers) != catalog["count"]:
        raise ValueError("Incomplete board catalog")
    for paper in papers:
        for section, filename in (("problems", "index.html"), ("verifiers", "verify.py")):
            entry = site / section / paper["id"] / filename
            if not entry.is_file():
                raise FileNotFoundError(entry)
    home = site / "index.html"
    brand(home, site, home=True)
    # Every page, so a section the board adds later never keeps the hub's canonical URL.
    for path in site.rglob("index.html"):
        if path != home:
            brand(path, site, home=False)
    if not OG_IMAGE_SRC.is_file():
        raise FileNotFoundError(OG_IMAGE_SRC)
    shutil.copyfile(OG_IMAGE_SRC, site / OG_IMAGE_FILENAME)
    (site / "CNAME").write_text(DOMAIN + "\n", encoding="ascii")


if __name__ == "__main__":
    publish(Path("site"))
