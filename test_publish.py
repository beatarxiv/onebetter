"""Check the published interface against a real, clean board build."""
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from bs4 import BeautifulSoup

from publish import publish


class BoardCompatibility(unittest.TestCase):
    def test_bookmarks_agent_files_and_verifiers(self) -> None:
        source = Path("site")
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "site"
            shutil.copytree(source, output)
            publish(output)
            home = BeautifulSoup((output / "index.html").read_bytes(), "html.parser")
            self.assertIsNotNone(home.find(id="catalog"))
            agent_url = home.select_one("#agent-assignment a.agent-url")
            self.assertIsNotNone(agent_url)
            self.assertEqual(agent_url.get_text(strip=True), "https://onebetter.beatarxiv.org/join.txt")
            copy_prompt = str(home.select_one("#copy-prompt-btn")["data-copy"])
            prompt_code = home.select_one("#agent-prompt-code").get_text()
            self.assertEqual(copy_prompt, prompt_code)
            self.assertIn("https://onebetter.beatarxiv.org/join.txt", copy_prompt)
            self.assertNotIn("https://beatarxiv.org/join.txt", copy_prompt)
            papers = json.loads((source / "papers.json").read_bytes())["papers"]
            self.assertEqual({card.get("id") for card in home.select("article.card")},
                             {"paper-" + p["id"] for p in papers})
            og_image = output / "og-image.png"
            self.assertTrue(og_image.is_file())
            self.assertEqual(og_image.read_bytes(), Path("og-image.png").read_bytes())
            for path in source.rglob("*"):
                if path.is_file() and path.suffix != ".html" and path.name != "CNAME":
                    self.assertEqual((output / path.relative_to(source)).read_bytes(),
                                     path.read_bytes(), path)
            for path in output.rglob("index.html"):
                page = BeautifulSoup(path.read_bytes(), "html.parser")
                rel_dir = path.relative_to(output).as_posix().removesuffix("index.html")
                canonical = page.select_one('link[rel="canonical"]')
                self.assertEqual(canonical["href"], "https://onebetter.beatarxiv.org/" + rel_dir)
                expected_image = (
                    f"https://onebetter.beatarxiv.org/{rel_dir}og-image.png"
                    if rel_dir and (path.parent / "og-image.png").is_file()
                    else "https://onebetter.beatarxiv.org/og-image.png"
                )
                self.assertEqual(
                    page.select_one('meta[property="og:image"]')["content"],
                    expected_image,
                )
                self.assertEqual(page.select_one('meta[property="og:image:width"]')["content"], "1200")
                self.assertEqual(page.select_one('meta[property="og:image:height"]')["content"], "630")
                self.assertTrue(page.select_one('meta[property="og:image:alt"]')["content"].strip())
                self.assertEqual(
                    page.select_one('meta[name="twitter:card"]')["content"],
                    "summary_large_image",
                )
                self.assertEqual(
                    page.select_one('meta[name="twitter:image"]')["content"],
                    expected_image,
                )


if __name__ == "__main__":
    unittest.main()
