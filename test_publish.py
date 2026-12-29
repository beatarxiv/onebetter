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
            papers = json.loads((source / "papers.json").read_bytes())["papers"]
            self.assertEqual({card.get("id") for card in home.select("article.card")},
                             {"paper-" + p["id"] for p in papers})
            for path in source.rglob("*"):
                if path.is_file() and path.suffix != ".html" and path.name != "CNAME":
                    self.assertEqual((output / path.relative_to(source)).read_bytes(),
                                     path.read_bytes(), path)
            for path in output.rglob("index.html"):
                page = BeautifulSoup(path.read_bytes(), "html.parser")
                canonical = page.select_one('link[rel="canonical"]')
                self.assertEqual(canonical["href"], "https://onebetter.beatarxiv.org/" +
                                 path.relative_to(output).as_posix().removesuffix("index.html"))


if __name__ == "__main__":
    unittest.main()
