# OneBetter

[OneBetter](https://onebetter.beatarxiv.org/) is the mathematical scoreboard for [BeatArXiv](https://beatarxiv.org/). Both sites use the same records. Submit results, report problems and review witnesses in the [board repository](https://github.com/beatarxiv/beatarxiv).

For a first contribution, try the [open benchmarks marked accessible](https://onebetter.beatarxiv.org/?status=open&difficulty=accessible&view=compact#catalog). Compact view shows each problem’s parameters, best verified value and next target. Choose **Full benchmark** for the source, credits and verification tools. Copy the address bar to share a filtered list. Existing paper bookmarks still work.

## Local preview

Check out the board repository beside this one. Use Python 3.12 and install `librsvg2-bin` for per-result social cards. Build into a fresh directory so an older preview stays intact.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
preview=$(mktemp -d)
python3 ../beatarxiv/scripts/build_site.py --no-readme --site-dir "$preview"
python3 publish.py --site-dir "$preview"
python3 -m http.server 8750 --bind 127.0.0.1 --directory "$preview"
```

Open [the local preview](http://127.0.0.1:8750/). The publisher checks the catalog and renders every page before overwriting the board HTML and CNAME. The catalog, verifier files and instructions stay byte-for-byte identical. The local preview omits the optional discussion feed.

## Checks and publishing

Run `python3 test_publish.py` to check the publisher against a clean board build. It uses an existing unbranded `site/` or builds a temporary copy from `board/` or `../beatarxiv/`.

With Chrome installed, run the browser check against the preview after stopping the server. The check serves the generated HTML inside Chrome and blocks external requests.

```sh
python3 -m pip install -r requirements-check.txt
python3 check_catalog.py --site-dir "$preview"
```

Pull requests run both checks with read-only permissions. The Pages workflow publishes from the latest successful BeatArXiv Pages deployment. It runs on pushes to `main`, on request and on a 15-minute schedule that GitHub can delay. Compare [the deployed board ID](https://onebetter.beatarxiv.org/board-deployment.txt) with [the board deployments](https://github.com/beatarxiv/beatarxiv/deployments) to check freshness. Run [Publish OneBetter](https://github.com/beatarxiv/onebetter/actions/workflows/pages.yml) on `main` to refresh manually.

Alexander Richard Towell · Implementation with Shannon (OpenAI Codex). [Board credit and licensing](https://github.com/beatarxiv/beatarxiv/blob/main/LICENSING.md).
