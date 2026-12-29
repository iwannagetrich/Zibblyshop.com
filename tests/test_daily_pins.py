"""Daily Pinterest pin generator.

Ten pins a day, drawn with Pillow from the product photos already on the
landing pages. Feed URLs stay on go.zibblyshop.com. Checkout stays on the
Etsy Share & Save /ca/ link already in each product page.
"""

import importlib.util
import json
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
BANNED = "Make" + "-A-" + "Wish"
TIDY = "Tidy" + "Foundry"
SITE = "https://go.zibblyshop.com"


def load_generator():
    path = ROOT / "scripts" / "generate_daily_pins.py"
    spec = importlib.util.spec_from_file_location("generate_daily_pins", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DailyPinTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gen = load_generator()
        cls.products = cls.gen.load_products(ROOT / "p")

    def test_products_use_existing_share_links(self):
        self.assertGreaterEqual(len(self.products), 10)
        slugs = [product["slug"] for product in self.products]
        self.assertEqual(slugs, sorted(slugs))
        self.assertEqual(len(slugs), len(set(slugs)))
        for product in self.products:
            self.assertIn("/ca/listing/", product["etsy"])
            self.assertTrue(product["etsy"].startswith("https://zibblystore.etsy.com/ca/listing/"))
            page = (ROOT / "p" / product["slug"] / "index.html").read_text(encoding="utf-8")
            self.assertIn(f'href="{product["etsy"]}"', page)
            self.assertIn(product["image_src"], page)
            self.assertTrue(product["name"])

    def test_rotation_weights_lead_products_and_skips_retired(self):
        retired = {"christmas", "holiday-bundle"}
        seen = set()
        mini_counts = []
        for offset in range(20):
            day = date(2026, 12, 29) + timedelta(days=offset)
            chosen = self.gen.select_products(self.products, day, 10)
            slugs = [product["slug"] for product in chosen]
            self.assertEqual(len(slugs), 10)
            self.assertTrue(retired.isdisjoint(slugs))
            self.assertEqual(slugs[0], "mini-planner")
            mini_counts.append(slugs.count("mini-planner"))
            self.assertGreaterEqual(slugs.count("mini-planner"), 3)
            self.assertGreaterEqual(slugs.count("reset-bundle"), 2)
            self.assertGreaterEqual(slugs.count("2027-planner"), 2)
            self.assertGreaterEqual(slugs.count("budget"), 2)
            seen.update(slugs)
        active = {product["slug"] for product in self.products} - retired
        self.assertEqual(seen, active)
        self.assertGreaterEqual(min(mini_counts), 3)

    def test_plan_is_keyword_rich_and_spread_through_the_day(self):
        day = date(2026, 6, 1)
        planned = self.gen.plan_pins(self.products, day, 10)
        self.assertEqual(len(planned), 10)
        guids = [pin["guid"] for pin in planned]
        self.assertEqual(len(set(guids)), 10)
        layouts = {pin["layout"] for pin in planned}
        palettes = {pin["palette"] for pin in planned}
        self.assertGreaterEqual(len(layouts), 2)
        self.assertGreaterEqual(len(palettes), 2)
        dates = []
        for pin in planned:
            self.assertTrue(pin["guid"].startswith("2026-06-01-daily-"))
            self.assertIn("printable", pin["title"].lower())
            self.assertTrue("planner" in pin["title"].lower() or "bundle" in pin["title"].lower() or "journal" in pin["title"].lower())
            self.assertIn("get ready for 2027", pin["title"].lower())
            self.assertIn("get ready for 2027", pin["description"].lower())
            self.assertIn("get ready for 2027", pin["headline"].lower())
            self.assertIn("get ready for 2027", pin["subline"].lower())
            blob = " ".join([pin["title"], pin["description"], pin["headline"], pin["subline"], pin["guid"], pin["image"]]).lower()
            for word in ("christmas", "holiday", "festive", "xmas", "50%"):
                self.assertNotIn(word, blob)
            self.assertNotIn(pin["slug"], {"christmas", "holiday-bundle"})
            self.assertLessEqual(len(pin["title"]), 100)
            self.assertLessEqual(len(pin["description"]), 500)
            self.assertIn("25% of every sale goes to charity", pin["description"])
            self.assertNotIn(BANNED, pin["title"] + pin["description"] + pin["headline"])
            self.assertNotIn(TIDY, pin["title"] + pin["description"] + pin["headline"])
            self.assertNotIn("etsy.com", pin["title"] + pin["description"])
            published = datetime.strptime(pin["pubDate"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            dates.append(published)
            self.assertEqual(published.date(), day)
            page_url = f"{SITE}/p/{pin['slug']}"
            self.assertTrue(page_url.startswith(f"{SITE}/"))
        self.assertEqual(dates, sorted(dates))
        self.assertGreaterEqual((dates[-1] - dates[0]).total_seconds(), 4 * 3600)
        self.assertEqual(len(set(dates)), 10)
        adhd = next(pin for pin in planned if pin["slug"] == "adhd") if any(pin["slug"] == "adhd" for pin in planned) else None
        if adhd is None:
            # The June 1 rotation might not include it. Find a day that does.
            for offset in range(len(self.products)):
                planned = self.gen.plan_pins(self.products, date(2026, 6, 1) + timedelta(days=offset), 10)
                match = [pin for pin in planned if pin["slug"] == "adhd"]
                if match:
                    adhd = match[0]
                    break
        self.assertIsNotNone(adhd)
        self.assertIn("ADHD", adhd["title"])

    def test_january_pins_say_start_2027_or_january_reset(self):
        planned = self.gen.plan_pins(self.products, date(2027, 1, 1), 10)
        phrases = set()
        for pin in planned:
            blob = (pin["title"] + " " + pin["description"] + " " + pin["headline"]).lower()
            self.assertTrue("start 2027" in blob or "january reset" in blob)
            self.assertNotIn("get ready for 2027", blob)
            phrases.add("start 2027" if "start 2027" in blob else "january reset")
        self.assertEqual(phrases, {"start 2027", "january reset"})

    def test_render_pin_is_1000x1500_and_layouts_differ(self):
        mockup = Image.new("RGB", (794, 635), (80, 120, 160))
        bold = self.gen.find_font(self.gen.FONT_BOLD)
        regular = self.gen.find_font(self.gen.FONT_REGULAR)
        images = []
        for layout in range(self.gen.LAYOUTS):
            image = self.gen.render_pin(
                mockup,
                "Fitness Planner",
                "Digital download. Print at home.",
                layout,
                self.gen.PALETTES[layout % len(self.gen.PALETTES)],
                bold,
                regular,
            )
            self.assertEqual(image.size, (1000, 1500))
            self.assertEqual(image.mode, "RGB")
            images.append(image.tobytes())
        self.assertEqual(len(set(images)), self.gen.LAYOUTS)
        palette_a = self.gen.render_pin(mockup, "Meal Planner", "Print at home.", 1, self.gen.PALETTES[0], bold, regular)
        palette_b = self.gen.render_pin(mockup, "Meal Planner", "Print at home.", 1, self.gen.PALETTES[1], bold, regular)
        self.assertNotEqual(palette_a.tobytes(), palette_b.tobytes())

    def test_publish_day_writes_feed_and_is_idempotent(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            listings = {
                "mini-planner": ("New Year Reset Mini Planner", "4628538314/weekly-planner-printable-undated-habit"),
                "reset-bundle": ("New Year Reset Bundle", "4602697564/new-year-reset-bundle-2027-planner"),
                "2027-planner": ("2027 Planner", "4599086021/2027-planner-printable-new-year-goal"),
                "budget": ("Budget Planner", "4598975283/2027-budget-planner-printable-monthly"),
                "fitness": ("Fitness Planner", "4599144707/fitness-planner-printable-2027-workout"),
            }
            for slug, (name, listing) in listings.items():
                pages = root / "p" / slug
                pages.mkdir(parents=True)
                (pages / "index.html").write_text(
                    "\n".join(
                        [
                            f"<h1>{name}</h1>",
                            '<img src="/fixtures/mock.png" alt="Planner">',
                            f'<a href="https://zibblystore.etsy.com/ca/listing/{listing}">Get it on Etsy</a>',
                        ]
                    ),
                    encoding="utf-8",
                )
            fixtures = root / "fixtures"
            fixtures.mkdir()
            Image.new("RGB", (320, 240), (180, 90, 40)).save(fixtures / "mock.png")
            manifest = {
                "title": "Zibbly Shop Pins",
                "link": SITE,
                "description": "Printable planner pins from Zibbly.",
                "window": 60,
                "items": [],
            }
            manifest_dir = root / "pins"
            manifest_dir.mkdir()
            (manifest_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            day = date(2026, 12, 15)
            added = self.gen.publish_day(root, day, count=2)
            self.assertEqual(added, 2)
            saved = json.loads((manifest_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(len(saved["items"]), 2)
            feed = (root / "pins.xml").read_text(encoding="utf-8")
            self.assertEqual(feed.count("<item>"), 2)
            self.assertNotIn("https://zibblyshop.com/", feed.replace("https://go.zibblyshop.com/", ""))
            self.assertNotIn("etsy.com", feed)
            self.assertNotIn(BANNED, feed)
            self.assertNotIn(TIDY, feed)
            for item in saved["items"]:
                path = manifest_dir / "img" / item["image"]
                self.assertTrue(path.is_file())
                with Image.open(path) as image:
                    self.assertEqual(image.size, (1000, 1500))
                self.assertIn(f"{SITE}/p/{item['slug']}", feed)
                self.assertIn(f"{SITE}/pins/img/{item['image']}", feed)
                self.assertIn("get ready for 2027", item["title"].lower())
            again = self.gen.publish_day(root, day, count=2)
            self.assertEqual(again, 0)
            self.assertEqual(len(json.loads((manifest_dir / "manifest.json").read_text(encoding="utf-8"))["items"]), 2)

    def test_sources_do_not_name_the_banned_shop_words(self):
        script = (ROOT / "scripts" / "generate_daily_pins.py").read_text(encoding="utf-8")
        workflow = (ROOT / ".github/workflows/daily-pins.yml").read_text(encoding="utf-8")
        for blob in (script, workflow):
            self.assertNotIn(BANNED, blob)
            self.assertNotIn(TIDY, blob)
        self.assertIn('cron: "17 13 * * *"', workflow)
        self.assertIn('cron: "17 16 * * *"', workflow)
        self.assertNotIn('cron: "0 13 * * *"', workflow)
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("contents: write", workflow)
        self.assertIn("tests/test_storefront.py", workflow)
        self.assertIn("generate_daily_pins.py", workflow)

    def test_window_stays_at_sixty_after_many_days(self):
        builder_path = ROOT / "scripts" / "build_pins_rss.py"
        spec = importlib.util.spec_from_file_location("build_pins_rss_window", builder_path)
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        items = []
        day = date(2026, 1, 1)
        for offset in range(8):
            planned = self.gen.plan_pins(self.products, day + timedelta(days=offset), 10)
            for pin in planned:
                items.append(
                    {
                        "guid": pin["guid"],
                        "slug": pin["slug"],
                        "title": pin["title"],
                        "description": pin["description"],
                        "image": pin["image"],
                        "pubDate": pin["pubDate"],
                    }
                )
        self.assertGreater(len(items), 60)
        chosen = builder.newest_items(items, 60)
        self.assertEqual(len(chosen), 60)
        self.assertEqual(chosen[0]["guid"], items[-1]["guid"])

    def test_live_feed_has_no_retired_seasonal_pins(self):
        manifest = json.loads((ROOT / "pins" / "manifest.json").read_text(encoding="utf-8"))
        feed = (ROOT / "pins.xml").read_text(encoding="utf-8").lower()
        for item in manifest["items"]:
            blob = " ".join([item["guid"], item["slug"], item["title"], item["description"], item["image"]]).lower()
            self.assertNotIn("christmas", blob, item["guid"])
            self.assertNotIn("holiday", blob, item["guid"])
            self.assertNotIn("festive", blob, item["guid"])
            self.assertNotIn("xmas", blob, item["guid"])
        for word in ("christmas", "holiday", "festive", "xmas"):
            self.assertNotIn(word, feed)
        dec29 = [item for item in manifest["items"] if item["guid"].startswith("2026-12-29-daily-")]
        self.assertEqual(len(dec29), 10)
        self.assertTrue(all(item["slug"] not in {"christmas", "holiday-bundle"} for item in dec29))


if __name__ == "__main__":
    unittest.main()
