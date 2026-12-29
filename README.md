# OneBetter

[OneBetter](https://onebetter.beatarxiv.org/) is the mathematical scoreboard for [BeatArXiv](https://beatarxiv.org/). Existing links and agent prompts still work. The [board repository](https://github.com/beatarxiv/beatarxiv) remains the place to submit results, report problems and review witnesses.

This repository publishes a second view of the same records. It contains no separate benchmark database. It follows successful BeatArXiv Pages deployments and checks for updates every 15 minutes. GitHub can delay scheduled runs. Run the Pages workflow manually to refresh immediately.

## Local preview

From a clean checkout beside the board repository, install the dependencies in a virtual environment. Start with a fresh output directory.

```sh
python3 -m pip install -r requirements.txt
python3 ../beatarxiv/scripts/build_site.py --no-readme --site-dir "$PWD/site"
python3 publish.py
python3 -m http.server 8750 --bind 127.0.0.1 --directory site
```

The publisher changes the HTML branding, navigation, canonical URLs and CNAME. The catalog, verifier files and instructions come directly from the board. A local preview omits the optional discussion feed.

Alexander Richard Towell · Implementation with Shannon (OpenAI Codex). [Board credit and licensing](https://github.com/beatarxiv/beatarxiv/blob/main/LICENSING.md).
