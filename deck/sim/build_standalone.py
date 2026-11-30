"""Build the one-file copies of the plant simulator pages.

Two outputs:
- deck/plant-running-standalone.html, from deck/plant-running.html (the drawn chain);
- deck/plant-on-map-standalone.html, from deck/plant-on-map.html (the same simulator on
  the real map of Denmark).

A live page loads data files next to it (data/*.js). A viewer that opens the page
without its folder (for example the file pane of a desktop app, or an e-mail
attachment) cannot load them, and the map stays empty. This script copies each page
and puts its data files inside it, so the copy works anywhere.

The copy of plant-on-map.html still needs the internet for the background map
(map library and map tiles). Without it, the page shows the drawn chain after 5 seconds.

Run after every change to a page or the data:
    python deck/sim/build_standalone.py
"""
import re
import sys
from pathlib import Path

DECK = Path(__file__).resolve().parent.parent
# page, one-file copy, the data files the page must load (any order)
PAGES = [
    ("plant-running.html", "plant-running-standalone.html",
     ["data/chain.js", "data/map-info.js", "data/sim-events.js"]),
    ("plant-on-map.html", "plant-on-map-standalone.html",
     ["data/chain.js", "data/denmark-outline.js", "data/geo-places.js", "data/geo-routes.js",
      "data/map-alarms.js", "data/map-icons.js", "data/map-info.js", "data/sim-events.js",
      "data/tanker-gps.js"]),
]


def build(page: str, out_name: str, expected: list) -> int:
    html = (DECK / page).read_text(encoding="utf-8")
    tags = re.findall(r'<script src="(data/[^"]+\.js)"></script>', html)
    if sorted(tags) != sorted(expected):
        print(f"{page}: unexpected data script tags: {tags}", file=sys.stderr)
        return 1
    for src in tags:
        js = (DECK / src).read_text(encoding="utf-8")
        # a literal </script inside the data would end the inline script early
        js = js.replace("</script", "<\\/script")
        tag = f'<script src="{src}"></script>'
        inline = f"<script>/* inlined from {src} */\n{js}\n</script>"
        html = html.replace(tag, inline, 1)
    if 'src="data/' in html:
        print(f"{page}: a data script tag is still present", file=sys.stderr)
        return 1
    out = DECK / out_name
    out.write_text(html, encoding="utf-8", newline="")
    print(f"wrote {out.relative_to(DECK.parent)}: {out.stat().st_size:,} bytes")
    return 0


def main() -> int:
    return max(build(*p) for p in PAGES)


if __name__ == "__main__":
    sys.exit(main())
