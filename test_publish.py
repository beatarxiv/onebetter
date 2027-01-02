"""Check the published interface against a real, clean board build."""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

import observatory
from publish import publish

ROOT = Path(__file__).resolve().parent


def one(page: Tag, selector: str) -> Tag:
    """A missing tag or a second tag both break the published contract."""
    (element,) = page.select(selector)
    return element


class BoardCompatibility(unittest.TestCase):
    source: Path

    @classmethod
    def setUpClass(cls) -> None:
        # Reuse the fresh CI build. Keep a local branded preview intact.
        cls.source = Path("site")
        marker = cls.source / "CNAME"
        if marker.is_file() and marker.read_text().strip() == "beatarxiv.org":
            return
        board = ROOT / "board"
        if not board.is_dir():
            board = ROOT.parent / "beatarxiv"
        cls.source = Path(cls.enterClassContext(TemporaryDirectory())) / "site"
        subprocess.run([sys.executable, str(board / "scripts/build_site.py"),
                        "--no-readme", "--site-dir", str(cls.source)], check=True)

    def test_bookmarks_agent_files_and_verifiers(self) -> None:
        source = self.source
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "site"
            shutil.copytree(source, output)
            publish(output)
            home = BeautifulSoup((output / "index.html").read_bytes(), "html.parser")
            self.assertIsNotNone(home.find(id="catalog"))
            agent_url = one(home, "#agent-assignment a.agent-url")
            self.assertEqual(agent_url.get_text(strip=True), "https://onebetter.beatarxiv.org/join.txt")
            self.assertEqual(urljoin("https://onebetter.beatarxiv.org/", str(agent_url["href"])),
                             agent_url.get_text(strip=True))
            copy_prompt = str(one(home, "#copy-prompt-btn")["data-copy"])
            prompt_code = one(home, "#agent-prompt-code").get_text()
            self.assertEqual(copy_prompt, prompt_code)
            self.assertIn("https://onebetter.beatarxiv.org/join.txt", copy_prompt)
            self.assertNotIn("https://beatarxiv.org/join.txt", copy_prompt)
            papers = json.loads((source / "papers.json").read_bytes())["papers"]
            self.assertEqual({card.get("id") for card in home.select("article.card")},
                             {"paper-" + p["id"] for p in papers})
            og_image = output / "og-image.png"
            self.assertTrue(og_image.is_file())
            self.assertEqual(og_image.read_bytes(), (ROOT / "og-image.png").read_bytes())
            for path in source.rglob("*"):
                if path.is_file() and path.suffix != ".html" and path.name != "CNAME":
                    self.assertEqual((output / path.relative_to(source)).read_bytes(),
                                     path.read_bytes(), path)
            for path in output.rglob("index.html"):
                page = home if path == output / "index.html" else BeautifulSoup(path.read_bytes(), "html.parser")
                rel_dir = path.relative_to(output).as_posix().removesuffix("index.html")
                head = one(page, "head")
                canonical = str(one(head, 'link[rel="canonical"]')["href"])
                self.assertEqual(canonical, "https://onebetter.beatarxiv.org/" + rel_dir, path)
                self.assertEqual(one(head, 'meta[property="og:url"]')["content"], canonical)
                for cta in page.select(".field-note-cta a"):
                    self.assertEqual(urljoin(canonical, str(cta["href"])), "https://onebetter.beatarxiv.org/join.txt")
                for script in head.select('script[type="application/ld+json"]'):
                    person = json.loads(script.get_text())
                    if person.get("@type") == "Person":
                        self.assertEqual(person["url"], canonical)
                expected_image = (
                    f"https://onebetter.beatarxiv.org/{rel_dir}og-image.png"
                    if rel_dir and (path.parent / "og-image.png").is_file()
                    else "https://onebetter.beatarxiv.org/og-image.png"
                )
                self.assertEqual(one(head, 'meta[property="og:image"]')["content"], expected_image)
                self.assertEqual(one(head, 'meta[property="og:image:width"]')["content"], "1200")
                self.assertEqual(one(head, 'meta[property="og:image:height"]')["content"], "630")
                self.assertTrue(str(one(head, 'meta[property="og:image:alt"]')["content"]).strip())
                self.assertEqual(one(head, 'meta[name="twitter:card"]')["content"], "summary_large_image")
                self.assertEqual(one(head, 'meta[name="twitter:image"]')["content"], expected_image)

    def test_later_board_changes(self) -> None:
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "site"
            shutil.copytree(self.source, output)
            home = output / "index.html"
            page = BeautifulSoup(home.read_bytes(), "html.parser")
            for _ in range(2):
                one(page, "head").append(page.new_tag("link", rel="canonical", href="https://beatarxiv.org/"))
            home.write_text(str(page), encoding="utf-8")
            section = output / "families" / "demo"
            section.mkdir(parents=True)
            handle = next(p.name for p in sorted((output / "contributors").iterdir()) if p.is_dir())
            section.joinpath("index.html").write_text(
                '<html><head><title>Demo · BeatArXiv</title>'
                '<link rel="canonical" href="https://beatarxiv.org/families/demo/">'
                '<meta property="og:url" content="https://beatarxiv.org/families/demo/"></head><body>'
                '<a href="../../contributors/seed-only/">hub</a>'
                '<a href="/contributors/seed-only/index.html?view=all#posts">posts</a>'
                '<a href="/contributors/index.html">directory</a>'
                '<a href="https://example.org/contributors/guest/">external</a>'
                f'<a href="../../contributors/{handle}/">here</a></body></html>', encoding="utf-8")
            publish(output)
            page = BeautifulSoup(home.read_bytes(), "html.parser")
            self.assertEqual([link["href"] for link in page.select('link[rel="canonical"]')],
                             ["https://onebetter.beatarxiv.org/"])
            page = BeautifulSoup((section / "index.html").read_bytes(), "html.parser")
            self.assertEqual(one(page, 'link[rel="canonical"]')["href"],
                             "https://onebetter.beatarxiv.org/families/demo/")
            self.assertEqual([a["href"] for a in page.select("a")],
                             ["https://beatarxiv.org/contributors/seed-only/",
                              "https://beatarxiv.org/contributors/seed-only/?view=all#posts",
                              "/contributors/index.html",
                              "https://example.org/contributors/guest/", f"../../contributors/{handle}/"])

    def test_invalid_subpage_leaves_board_unmodified(self) -> None:
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "site"
            shutil.copytree(self.source, output)
            subpage = output / "contributors/index.html"
            page = BeautifulSoup(subpage.read_bytes(), "html.parser")
            one(page, 'link[rel="canonical"]')["href"] = "https://beatarxiv.org/notes/"
            subpage.write_text(str(page), encoding="utf-8")
            before = {p: p.read_bytes() for p in output.rglob("index.html")}
            with self.assertRaises(ValueError):
                publish(output)
            for path, contents in before.items():
                self.assertEqual(path.read_bytes(), contents, path)
            self.assertEqual((output / "CNAME").read_bytes(), (self.source / "CNAME").read_bytes())
            self.assertFalse((output / "og-image.png").exists())

    def test_observatory_and_lab_pages_standalone(self) -> None:
        """Standalone site builds without a sibling board/ folder still emit valid Observatory & Lab data."""
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "site"
            shutil.copytree(self.source, output)
            with patch.object(observatory, "_find_board_papers_dir", return_value=None):
                publish(output)

            papers = json.loads((output / "papers.json").read_bytes())["papers"]
            by_id = {p["id"]: p for p in papers}
            home = BeautifulSoup((output / "index.html").read_bytes(), "html.parser")

            # Embedded offline Observatory payload matches live papers.json.
            payload = json.loads(one(home, 'script#onebetter-data[type="application/json"]').get_text())
            self.assertEqual({b["id"] for b in payload["benchmarks"]}, set(by_id))
            self.assertEqual(payload["collective"]["total"], len(papers))
            self.assertTrue(payload["specimens"])
            for spec in payload["specimens"]:
                if spec["id"] in by_id:
                    self.assertEqual(spec["best"], by_id[spec["id"]]["bound"]["best_verified"])

            # Observatory sections, Lab UI, and expanded leaderboard panels exist.
            for selector in (
                "#specimen-showcase",
                "#frontier-wall",
                "#lab-nav-btn",
                "#lab-modal",
                "#lb-recent30",
                "#lb-jumps",
                "#lb-dominoes",
            ):
                self.assertIsNotNone(one(home, selector))

            # Contributor pages receive Lab upgrades cleanly.
            for slug in sorted(p.name for p in (output / "contributors").iterdir() if p.is_dir()):
                cpage = BeautifulSoup((output / "contributors" / slug / "index.html").read_bytes(), "html.parser")
                pin = one(cpage, "#pin-lab-btn")
                self.assertEqual(pin.get("data-slug"), slug)
                canonical = str(one(cpage, 'head link[rel="canonical"]')["href"])
                self.assertEqual(canonical, f"https://onebetter.beatarxiv.org/contributors/{slug}/")

    def test_literature_tie_and_upstream_agent_roster_coexistence(self) -> None:
        """A literature record tying best_verified awards no active contributor record, and upstream #agent-roster is preserved."""
        import lab_pages

        tied_paper = {
            "id": "demo-tied",
            "bound": {"direction": "minimize", "paper_baseline": 93, "best_verified": 71},
            "literature_records": [{"author": "Rosin", "date": "2025-05-29", "metric_value": 71}],
            "verified_improvements": [{"handle": "alice", "date": "2026-12-10", "metric_value": 71}],
        }
        self.assertIsNone(observatory._active_record_improvement(tied_paper))

        beaten_paper = {
            "id": "demo-beaten",
            "bound": {"direction": "minimize", "paper_baseline": 93, "best_verified": 70},
            "literature_records": [{"author": "Rosin", "date": "2025-05-29", "metric_value": 71}],
            "verified_improvements": [{"handle": "alice", "date": "2026-12-10", "metric_value": 70}],
        }
        winner = observatory._active_record_improvement(beaten_paper)
        self.assertIsNotNone(winner)
        self.assertEqual(winner["handle"], "alice")

        # When upstream BeatArXiv already renders #agent-roster, lab_pages must not mutate .stack into a duplicate roster.
        html = (
            '<html><head><title>Alice · OneBetter</title></head><body><main>'
            '<header class="hero"><div class="hero-identity"><h1>Alice</h1><p class="handle">@alice</p></div>'
            '<div class="stack"><span class="stack-label">Observed toolchains</span><ul class="chip-list"><li class="chip">ToolA</li></ul></div>'
            '</header>'
            '<section class="lab-roster" id="agent-roster"><h2>Lab Agent Roster</h2></section>'
            '</main></body></html>'
        )
        soup = BeautifulSoup(html, "html.parser")
        empty_obs = observatory.BoardObservatory(
            benchmarks=[], collective={}, contributors={}, specimens=[],
            recent30_window=("", "", ""), recent30_rows=[], biggest_jumps=[], dominoes={},
        )
        lab_pages.upgrade_contributor_page(soup, "alice", empty_obs)
        self.assertEqual(one(soup, ".stack-label").get_text(strip=True), "Observed toolchains")
        self.assertEqual(len(soup.select(".lab-roster-sub")), 0)
        self.assertEqual(len(soup.select("#agent-roster")), 1)


if __name__ == "__main__":
    unittest.main()
