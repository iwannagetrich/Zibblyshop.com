#!/usr/bin/env python3
"""Build pins.xml for Pinterest RSS auto-publish.

Pinterest reads https://go.zibblyshop.com/pins.xml and creates a pin for each
item. Item links, guids, and image URLs stay on go.zibblyshop.com. The Etsy
Share & Save URL lives on the landing page, not in the feed.

Add a daily pin:

1. Save the 1000x1500 PNG as pins/img/YYYY-MM-DD-short-name.png.
2. Append an object to items in pins/manifest.json:
     guid        stable id, never reused (the file name without .png)
     slug        folder name under p/ (the feed links to /p/<slug>)
     title       pin title
     description pin description
     pubDate     UTC timestamp, YYYY-MM-DDTHH:MM:SSZ
     image       file name in pins/img/
3. Run: python3 scripts/build_pins_rss.py
4. Commit the PNG, pins/manifest.json, and pins.xml.

The script keeps the newest `window` items (default 60). Pinterest publishes
the oldest new item first, up to its daily cap.

`scripts/generate_daily_pins.py` adds 10 pins for the current UTC date and
then runs this builder. The daily GitHub Action commits that result.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "pins" / "manifest.json"
IMAGE_DIR = ROOT / "pins" / "img"
OUTPUT_PATH = ROOT / "pins.xml"
PAGES_DIR = ROOT / "p"

SITE = "https://go.zibblyshop.com"
FEED_PATH = "/pins.xml"
DEFAULT_WINDOW = 60
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
IMAGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.png$")
REQUIRED_ITEM_FIELDS = ("guid", "slug", "title", "description", "pubDate", "image")


class FeedError(ValueError):
    """The manifest or an image cannot produce a valid Pinterest feed."""


def parse_pubdate(value: str) -> datetime:
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise FeedError(f"pubDate must be ISO-8601 UTC, got {value!r}") from exc
    if parsed.tzinfo is None:
        raise FeedError(f"pubDate must include a timezone, got {value!r}")
    return parsed.astimezone(timezone.utc)


def rfc2822(moment: datetime) -> str:
    return format_datetime(moment.astimezone(timezone.utc), usegmt=True)


def newest_items(items: list[dict], limit: int) -> list[dict]:
    """Return up to `limit` items, newest pubDate first."""
    if limit < 1:
        raise FeedError("window must be a positive integer")
    ordered = sorted(items, key=lambda item: item["guid"])
    ordered.sort(key=lambda item: parse_pubdate(item["pubDate"]), reverse=True)
    return ordered[:limit]


def _require_text(item: dict, field: str, guid: str) -> str:
    value = item.get(field)
    if not isinstance(value, str) or not value.strip():
        raise FeedError(f"{guid or '(missing guid)'}: {field} must be a non-empty string")
    return value.strip()


def load_manifest(path: Path = MANIFEST_PATH) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise FeedError(f"missing manifest: {path}") from exc
    except json.JSONDecodeError as exc:
        raise FeedError(f"manifest is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise FeedError("manifest must be a JSON object")
    return data


def render_feed(manifest: dict | None = None, root: Path = ROOT) -> str:
    data = load_manifest(root / "pins" / "manifest.json") if manifest is None else manifest
    items = data.get("items")
    if not isinstance(items, list):
        raise FeedError("manifest items must be a list")

    window = data.get("window", DEFAULT_WINDOW)
    if isinstance(window, bool) or not isinstance(window, int):
        raise FeedError("window must be a positive integer")

    title = data.get("title")
    link = data.get("link")
    description = data.get("description")
    for label, value in (("title", title), ("link", link), ("description", description)):
        if not isinstance(value, str) or not value.strip():
            raise FeedError(f"channel {label} must be a non-empty string")
    if not link.startswith(f"{SITE}/") and link != SITE:
        raise FeedError(f"channel link must be on {SITE}")

    normalized: list[dict] = []
    seen_guids: set[str] = set()
    for raw in items:
        if not isinstance(raw, dict):
            raise FeedError("each item must be an object")
        guid = raw.get("guid")
        if not isinstance(guid, str) or not guid.strip():
            raise FeedError("each item needs a non-empty guid")
        guid = guid.strip()
        if guid in seen_guids:
            raise FeedError(f"duplicate guid: {guid}")
        seen_guids.add(guid)
        slug = raw.get("slug")
        image = raw.get("image")
        retired_blob = f"{guid} {slug} {image}".lower()
        if slug in {"christmas", "holiday-bundle"} or "christmas" in retired_blob or "holiday-bundle" in retired_blob:
            continue
        normalized.append({field: _require_text(raw, field, guid) for field in REQUIRED_ITEM_FIELDS})

    selected = newest_items(normalized, window)
    image_dir = root / "pins" / "img"
    pages_dir = root / "p"
    blocks: list[str] = []
    for item in selected:
        slug = item["slug"]
        if SLUG_RE.fullmatch(slug) is None:
            raise FeedError(f"{item['guid']}: slug {slug!r} is not a safe product slug")
        page = pages_dir / slug / "index.html"
        if not page.is_file():
            raise FeedError(f"{item['guid']}: no landing page at {page.relative_to(root)}")
        image_name = item["image"]
        if IMAGE_RE.fullmatch(image_name) is None or "/" in image_name or "\\" in image_name:
            raise FeedError(f"{item['guid']}: image must be a png file name, got {image_name!r}")
        image_path = image_dir / image_name
        if not image_path.is_file():
            raise FeedError(f"{item['guid']}: missing image {image_path.relative_to(root)}")
        size = image_path.stat().st_size
        if size < 1:
            raise FeedError(f"{item['guid']}: image is empty")
        page_url = f"{SITE}/p/{slug}"
        image_url = f"{SITE}/pins/img/{image_name}"
        if "etsy.com" in page_url:
            raise FeedError(f"{item['guid']}: item link must stay on {SITE}")
        published = rfc2822(parse_pubdate(item["pubDate"]))
        blocks.append(
            "\n".join(
                [
                    "    <item>",
                    f"      <title>{escape(item['title'])}</title>",
                    f"      <link>{escape(page_url)}</link>",
                    f"      <description>{escape(item['description'])}</description>",
                    f"      <pubDate>{published}</pubDate>",
                    f"      <guid isPermaLink=\"false\">{escape(image_url)}</guid>",
                    f"      <enclosure url={quoteattr(image_url)} type={quoteattr('image/png')} length={quoteattr(str(size))}/>",
                    f"      <media:content url={quoteattr(image_url)} medium={quoteattr('image')} type={quoteattr('image/png')}/>",
                    "    </item>",
                ]
            )
        )

    last_build = ""
    if selected:
        last_build = f"    <lastBuildDate>{rfc2822(parse_pubdate(selected[0]['pubDate']))}</lastBuildDate>\n"
    body = "\n".join(blocks)
    if body:
        body += "\n"
    feed_url = f"{SITE}{FEED_PATH}"
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/">\n'
        "  <channel>\n"
        f"    <title>{escape(title.strip())}</title>\n"
        f"    <link>{escape(link.strip())}</link>\n"
        f"    <atom:link href={quoteattr(feed_url)} rel={quoteattr('self')} type={quoteattr('application/rss+xml')}/>\n"
        f"    <description>{escape(description.strip())}</description>\n"
        "    <language>en</language>\n"
        f"{last_build}"
        f"{body}"
        "  </channel>\n"
        "</rss>\n"
    )


def main() -> int:
    try:
        xml = render_feed()
    except FeedError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    OUTPUT_PATH.write_text(xml, encoding="utf-8")
    count = xml.count("<item>")
    print(f"wrote {OUTPUT_PATH.relative_to(ROOT)} with {count} items")
    return 0


if __name__ == "__main__":
    sys.exit(main())
