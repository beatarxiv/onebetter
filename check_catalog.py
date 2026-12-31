"""Exercise the published catalog in Chrome, without contacting the live board."""
import argparse
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Page, expect, sync_playwright

ORIGIN = "https://onebetter.test/"


def visible_ids(page: Page) -> set[str]:
    return set(page.locator("#catalog article:visible").evaluate_all(
        "cards => cards.map(card => card.id)"
    ))


def check_catalog(site: Path) -> None:
    papers = json.loads((site / "papers.json").read_bytes())["papers"]
    starters = {p["id"] for p in papers if p["status"] == "open" and p.get("difficulty") == "accessible"}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 320, "height": 840})
        errors: list[Exception] = []
        page.on("pageerror", errors.append)
        page.route("**/*", lambda route: route.abort())
        page.route(ORIGIN + "**", lambda route: route.fulfill(path=site / "index.html"))
        page.goto(ORIGIN)
        if starters:
            page.locator("#starters").click()
            expect(page.get_by_role("checkbox", name="Compact view")).to_be_checked()
            assert visible_ids(page) == {"paper-" + pid for pid in starters}
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            pid = min(starters)
            page.locator(f'#catalog a[href="#paper-{pid}"]').click()
            expect(page.locator(f"#paper-{pid} .bound-box")).to_be_visible()
            page.reload()
            expect(page.get_by_role("checkbox", name="Compact view")).to_be_checked()
            assert visible_ids(page) == {"paper-" + pid for pid in starters}
            expect(page.locator(f"#paper-{pid} .bound-box")).to_be_visible()
            page.go_back()
            expect(page.locator(f"#paper-{pid} .bound-box")).to_be_hidden()
            page.locator("#clear-filters").click()
        else:
            expect(page.locator("#starters")).to_have_count(0)
            page.goto(ORIGIN + "#catalog")

        category = papers[0]["category"]
        page.get_by_role("combobox", name="Category").select_option(category)
        expected = {"paper-" + p["id"] for p in papers if p["category"] == category}
        assert visible_ids(page) == expected
        query = "not a benchmark + # & ?"
        search = page.get_by_role("searchbox")
        search.fill(query)
        page.wait_for_url(lambda url: parse_qs(urlsplit(url).query).get("q") == [query])
        page.reload()
        expect(search).to_have_value(query)
        expect(page.locator("#no-matches")).to_be_visible()
        assert not visible_ids(page)
        search.clear()
        assert visible_ids(page) == expected
        page.locator("#clear-filters").click()
        assert len(visible_ids(page)) == len(papers)

        # A historical bookmark wins even when the URL also contains a stale filter.
        page.set_viewport_size({"width": 1280, "height": 900})
        record = next((p for p in papers if p.get("aliases")), papers[0])
        bookmark = (record.get("aliases") or [record["id"]])[0]
        page.goto(ORIGIN + "?q=missing-result#paper-" + bookmark)
        expect(page.locator(f'#paper-{record["id"]} .bound-box')).to_be_visible()
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site-dir", type=Path, default=Path("site"))
    check_catalog(parser.parse_args().site_dir)
