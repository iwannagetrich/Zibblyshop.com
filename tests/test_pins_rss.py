"""Pinterest RSS feed and product landing pages.

The feed at pins.xml is what Pinterest auto-publishes. Item links, guids,
and image URLs stay on go.zibblyshop.com. Etsy Share & Save URLs live only
on the landing pages.
"""

import importlib.util
import json
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PINS_XML = ROOT / "pins.xml"
IMG_DIR = ROOT / "pins" / "img"
PAGES = ROOT / "p"
MEDIA = "{http://search.yahoo.com/mrss/}content"
# Kept split so the new pages, feed, and scripts do not contain the name.
BANNED = "Make" + "-A-" + "Wish"

SHARE_LINKS = {
    "mini-planner": "https://zibblystore.etsy.com/ca/listing/4628538314/weekly-planner-printable-undated-habit",
    "reset-bundle": "https://zibblystore.etsy.com/ca/listing/4602697564/new-year-reset-bundle-2027-planner",
    "2027-planner": "https://zibblystore.etsy.com/ca/listing/4599086021/2027-planner-printable-new-year-goal",
    "budget": "https://zibblystore.etsy.com/ca/listing/4598975283/2027-budget-planner-printable-monthly",
    "adhd": "https://zibblystore.etsy.com/ca/listing/4599122160/adhd-planner-printable-daily-planner",
    "meal": "https://zibblystore.etsy.com/ca/listing/4599081891/meal-planner-printable-weekly-meal-plan",
    "fitness": "https://zibblystore.etsy.com/ca/listing/4599144707/fitness-planner-printable-2027-workout",
    "reading-journal": "https://zibblystore.etsy.com/ca/listing/4599128843/reading-journal-printable-book-log",
    "christmas": "https://zibblystore.etsy.com/ca/listing/4599148952/christmas-planner-printable-holiday",
    "holiday-bundle": "https://zibblystore.etsy.com/ca/listing/4602671949/holiday-planner-bundle-christmas-planner",
    "cleaning": "https://zibblystore.etsy.com/ca/listing/4599103238/cleaning-planner-printable-cleaning",
    "moving": "https://zibblystore.etsy.com/ca/listing/4599146635/moving-planner-printable-moving",
    "wedding": "https://zibblystore.etsy.com/ca/listing/4599126511/wedding-planner-printable-budget-guest",
    "travel": "https://zibblystore.etsy.com/ca/listing/4599127589/travel-planner-printable-itinerary",
    "small-business": "https://zibblystore.etsy.com/ca/listing/4599148289/small-business-planner-printable-2027",
}

SITE = "https://go.zibblyshop.com"

SEED_LINKS = {
    "2026-12-12-pin-fit-30": f"{SITE}/p/fitness",
    "2026-12-12-pin-mini-31": f"{SITE}/p/mini-planner",
    "2026-12-12-pin-mini-32": f"{SITE}/p/mini-planner",
    "2026-12-12-pin-mini-33": f"{SITE}/p/mini-planner",
}

SEED_TITLES = {
    "2026-12-12-pin-mini-31": "Weekly Review Printable, Sunday Reset Page for What Went Well and Next Week's Top 3",
    "2026-12-12-pin-mini-32": "Goal Planner Printable, 3 Reset Goals with Why It Matters and First 3 Steps",
    "2026-12-12-pin-mini-33": "Month at a Glance Printable, Undated Monthly Calendar with Focus and Notes",
}


def pin_id(item):
    """Stable id stored in the guid URL (the image file name without .png)."""
    guid = item.findtext("guid")
    name = (guid or "").rsplit("/", 1)[-1]
    if name.endswith(".png"):
        name = name[:-4]
    return name


def load_builder():
    path = ROOT / "scripts" / "build_pins_rss.py"
    spec = importlib.util.spec_from_file_location("build_pins_rss", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PinsRssTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = PINS_XML.read_text(encoding="utf-8")
        cls.tree = ET.fromstring(cls.raw)
        cls.items = cls.tree.findall("./channel/item")
        cls.builder = load_builder()

    def test_feed_is_rss_2_with_items(self):
        self.assertEqual(self.tree.tag, "rss")
        self.assertEqual(self.tree.attrib.get("version"), "2.0")
        self.assertIn('xmlns:media="http://search.yahoo.com/mrss/"', self.raw)
        self.assertIn('xmlns:atom="http://www.w3.org/2005/Atom"', self.raw)
        self.assertGreaterEqual(len(self.items), 4)
        self.assertLessEqual(len(self.items), 60)
        self.assertEqual(self.tree.findtext("./channel/link"), SITE)
        atom = self.tree.find("./channel/{http://www.w3.org/2005/Atom}link")
        self.assertIsNotNone(atom)
        self.assertEqual(atom.attrib.get("href"), f"{SITE}/pins.xml")
        self.assertEqual(atom.attrib.get("rel"), "self")
        self.assertEqual(atom.attrib.get("type"), "application/rss+xml")

    def test_item_links_match_landing_pages(self):
        self.assertGreaterEqual(len(self.items), 1)
        for item in self.items:
            link = item.findtext("link")
            self.assertIsNotNone(link)
            self.assertTrue(
                link.startswith(f"{SITE}/p/"),
                link,
            )
            self.assertNotIn("etsy.com", link)
            slug = link.removeprefix(f"{SITE}/p/")
            self.assertNotIn("/", slug)
            self.assertTrue(slug)
            page = PAGES / slug / "index.html"
            self.assertTrue(page.is_file(), page)
            self.assertIn(slug, SHARE_LINKS)

    def test_enclosures_match_image_bytes(self):
        for item in self.items:
            enclosure = item.find("enclosure")
            self.assertIsNotNone(enclosure)
            url = enclosure.attrib["url"]
            self.assertTrue(url.startswith(f"{SITE}/pins/img/"), url)
            self.assertTrue(url.endswith(".png"), url)
            name = url.rsplit("/", 1)[-1]
            path = IMG_DIR / name
            self.assertTrue(path.is_file(), path)
            self.assertEqual(enclosure.attrib["type"], "image/png")
            self.assertEqual(int(enclosure.attrib["length"]), path.stat().st_size)
            media = item.find(MEDIA)
            self.assertIsNotNone(media)
            self.assertEqual(media.attrib.get("url"), url)
            self.assertEqual(media.attrib.get("medium"), "image")
            self.assertEqual(media.attrib.get("type"), "image/png")

    def test_required_item_fields(self):
        seen = set()
        for item in self.items:
            title = item.findtext("title")
            description = item.findtext("description")
            self.assertTrue(title and title.strip())
            self.assertTrue(description and description.strip())
            pub = item.findtext("pubDate")
            parsed = parsedate_to_datetime(pub)
            self.assertIsNotNone(parsed.tzinfo)
            guid = item.find("guid")
            self.assertIsNotNone(guid)
            self.assertEqual(guid.attrib.get("isPermaLink"), "false")
            self.assertTrue(guid.text and guid.text.strip())
            self.assertTrue(guid.text.startswith(f"{SITE}/"), guid.text)
            self.assertNotIn(guid.text, seen)
            seen.add(guid.text)
        dates = [parsedate_to_datetime(item.findtext("pubDate")) for item in self.items]
        self.assertEqual(dates, sorted(dates, reverse=True))

    def test_seed_pins(self):
        manifest = json.loads((ROOT / "pins" / "manifest.json").read_text(encoding="utf-8"))
        window = manifest.get("window", 60)
        newest = {item["guid"] for item in self.builder.newest_items(manifest["items"], window)}
        by_guid = {pin_id(item): item for item in self.items}
        self.assertLessEqual(len(self.items), window)
        for guid, link in SEED_LINKS.items():
            self.assertTrue((IMG_DIR / f"{guid}.png").is_file())
            if guid not in newest:
                self.assertNotIn(guid, by_guid)
                continue
            self.assertIn(guid, by_guid)
            self.assertEqual(by_guid[guid].findtext("link"), link)
            self.assertIn(f"{guid}.png", by_guid[guid].find("enclosure").attrib["url"])
        for guid, title in SEED_TITLES.items():
            if guid not in by_guid:
                continue
            self.assertEqual(by_guid[guid].findtext("title"), title)
        if "2026-12-12-pin-fit-30" in by_guid:
            fitness = by_guid["2026-12-12-pin-fit-30"].findtext("description")
            self.assertIn("fitness goals", fitness)
            self.assertIn("CA$7.99", fitness)

    def test_feed_matches_builder(self):
        self.assertEqual(self.builder.render_feed(), self.raw)

    def test_window_keeps_newest_sixty(self):
        base = datetime(2026, 1, 1, tzinfo=timezone.utc)
        items = []
        for offset in range(61):
            moment = base + timedelta(days=offset)
            items.append(
                {
                    "guid": f"g{offset:02d}",
                    "slug": "fitness",
                    "title": "Title",
                    "description": "Description",
                    "image": "x.png",
                    "pubDate": moment.strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
            )
        chosen = self.builder.newest_items(items, 60)
        guids = [item["guid"] for item in chosen]
        self.assertEqual(len(chosen), 60)
        self.assertEqual(guids[0], "g60")
        self.assertEqual(guids[-1], "g01")
        self.assertNotIn("g00", guids)

    def test_no_banned_name_in_feed_or_pages(self):
        self.assertNotIn(BANNED, self.raw)
        scripts = sorted((ROOT / "scripts").glob("*.py"))
        self.assertGreaterEqual(len(scripts), 1)
        for script in scripts:
            self.assertNotIn(BANNED, script.read_text(encoding="utf-8"), script)
        self.assertNotIn(BANNED, (ROOT / "pins" / "manifest.json").read_text(encoding="utf-8"))
        pages = sorted(PAGES.rglob("*.html"))
        self.assertGreaterEqual(len(pages), len(SHARE_LINKS))
        for page in pages:
            self.assertNotIn(BANNED, page.read_text(encoding="utf-8"), page)
        self.assertNotIn(BANNED, (PAGES / "landing.css").read_text(encoding="utf-8"))

    def test_landing_pages_use_exact_share_links(self):
        for slug, url in SHARE_LINKS.items():
            page = PAGES / slug / "index.html"
            html = page.read_text(encoding="utf-8")
            self.assertIn(f'href="{url}"', html, slug)
            self.assertIn("Get it on Etsy", html, slug)
            self.assertIn("30% off right now on Etsy", html, slug)
            self.assertIn("25% of every sale goes to charity", html, slug)
            self.assertIn('href="https://zibblyshop.com"', html, slug)
            self.assertNotIn("etsy.com/listing", html, slug)
            self.assertNotIn("www.etsy.com", html, slug)

    def test_vercel_serves_clean_product_urls_and_rss_type(self):
        vercel = (ROOT / "vercel.json").read_text(encoding="utf-8")
        self.assertIn('"cleanUrls": true', vercel)
        self.assertIn('"trailingSlash": false', vercel)
        self.assertIn('"/pins.xml"', vercel)
        self.assertIn("application/rss+xml; charset=utf-8", vercel)


if __name__ == "__main__":
    unittest.main()
