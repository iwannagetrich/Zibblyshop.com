"""Smoke test for the Zibbly planner page.

A README-only commit previously deployed over the shop and the domain 404ed.
This fails unless index.html is still the static catalog with its prices
and Share & Save listing links.

The homepage leads with New Year Reset & 2027 Printable Planners.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "index.html"
VERCEL = ROOT / "vercel.json"
BANNED_WISH = "Make" + "-A-" + "Wish"
BANNED_SALE = "Black" + " Friday"
BANNED_CYBER = "Cyber" + " Monday"

# name, price, Share & Save URL
PRODUCTS = [
    ("New Year Reset Bundle", "14.99", "https://zibblystore.etsy.com/ca/listing/4602697564/new-year-reset-bundle-2027-planner"),
    ("New Year Reset Mini Planner", "2.49", "https://zibblystore.etsy.com/ca/listing/4628538314/weekly-planner-printable-undated-habit"),
    ("2027 Planner", "6.99", "https://zibblystore.etsy.com/ca/listing/4599086021/2027-planner-printable-new-year-goal"),
    ("Fitness Planner", "7.99", "https://zibblystore.etsy.com/ca/listing/4599144707/fitness-planner-printable-2027-workout"),
    ("Meal Planner", "5.99", "https://zibblystore.etsy.com/ca/listing/4599081891/meal-planner-printable-weekly-meal-plan"),
    ("ADHD Planner", "6.99", "https://zibblystore.etsy.com/ca/listing/4599122160/adhd-planner-printable-daily-planner"),
    ("Budget Planner", "7.99", "https://zibblystore.etsy.com/ca/listing/4598975283/2027-budget-planner-printable-monthly"),
    ("Cleaning Planner", "5.99", "https://zibblystore.etsy.com/ca/listing/4599103238/cleaning-planner-printable-cleaning"),
    ("Moving Planner", "7.99", "https://zibblystore.etsy.com/ca/listing/4599146635/moving-planner-printable-moving"),
    ("Wedding Planner", "12.99", "https://zibblystore.etsy.com/ca/listing/4599126511/wedding-planner-printable-budget-guest"),
    ("Travel Planner", "7.99", "https://zibblystore.etsy.com/ca/listing/4599127589/travel-planner-printable-itinerary"),
    ("Reading Journal", "7.99", "https://zibblystore.etsy.com/ca/listing/4599128843/reading-journal-printable-book-log"),
    ("Small Business Planner", "9.99", "https://zibblystore.etsy.com/ca/listing/4599148289/small-business-planner-printable-2027"),
]


class StorefrontRecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = INDEX.read_text(encoding="utf-8")
        cls.vercel = VERCEL.read_text(encoding="utf-8")

    def test_static_file_has_no_build(self):
        self.assertTrue(INDEX.is_file())
        self.assertGreater(INDEX.stat().st_size, 1000)
        self.assertFalse((ROOT / "package.json").exists())

    def test_domain_verify_tags_stay(self):
        self.assertIn('<meta name="p:domain_verify" content="c033a961bbce7b9072b5f3a9f8a3c6d8"/>', self.html)
        self.assertIn('<meta name="p:domain_verify" content="43828ae03558d20a6bb5fa2e63902b85"/>', self.html)
        self.assertEqual(self.html.count('name="p:domain_verify"'), 2)

    def test_catalog_prices_and_listing_links(self):
        rows = re.findall(
            r'\["((?:\\.|[^"\\])*)","((?:\\.|[^"\\])*)","([0-9.]+)","(https://zibblystore\.etsy\.com/ca/listing/[^"]+)"',
            self.html,
        )
        self.assertEqual(len(rows), 13)
        found = [(name, price, url) for name, _blurb, price, url in rows]
        self.assertEqual(found, list(PRODUCTS))
        self.assertEqual([name for name, _price, _url in found[:3]], [
            "New Year Reset Bundle",
            "New Year Reset Mini Planner",
            "2027 Planner",
        ])
        self.assertNotIn("4602671949", self.html)
        self.assertNotIn("4599148952", self.html)
        self.assertNotIn("christmas", self.html.lower())
        self.assertNotIn("holiday", self.html.lower())
        self.assertNotIn("https://www.etsy.com", self.html)
        self.assertIn('href="https://zibblystore.etsy.com"', self.html)
        self.assertIn("Buy now on Etsy", self.html)
        self.assertNotIn(">Buy on Etsy<", self.html)
        self.assertIn("CA$'+p[2]", self.html)
        for _name, _price, url in PRODUCTS:
            self.assertIn(url, self.html)

    def test_page_copy_and_policies(self):
        for phrase in (
            "Printable planners.",
            "Download in seconds.",
            "Nothing is shipped",
            "refunds and exchanges are not available",
            "Last updated October 20, 2026",
            "This website does not collect personal information",
            "no accounts, forms, cookies or analytics",
            'build(PLANNERS,"grid")',
            "25% of every sale goes to charity",
            "New Year Reset &amp; 2027 Printable Planners",
            "New Year Reset Bundle · CA$14.99",
            "New Year Reset Mini Planner · CA$2.49",
            "30% off shop-wide on Etsy",
            "New Year Reset sale, through Jan 2.",
        ):
            self.assertIn(phrase, self.html)
        self.assertNotIn(BANNED_WISH, self.html)
        self.assertNotIn(BANNED_SALE, self.html)
        self.assertNotIn(BANNED_CYBER, self.html)

    def test_new_year_hero_replaces_the_sale_banner(self):
        html = self.html
        for gone in (
            "hero-christmas",
            "hero-default",
            "hero-season",
            "SEASONAL-CHRISTMAS",
            "data-show-through",
            "BLACK_FRIDAY_PERCENT",
            "data-bf-suffix",
            "TidyFoundry",
            "Zibbly Tidy",
            BANNED_SALE,
            BANNED_CYBER,
            BANNED_WISH,
        ):
            self.assertNotIn(gone, html)
        self.assertLess(html.index('id="hero-reset"'), html.index('id="planners"'))
        hero = html.split('id="hero-reset"', 1)[1].split('id="planners"', 1)[0]
        for phrase in (
            "New Year Reset &amp; 2027 Printable Planners",
            "New Year Reset Bundle",
            "New Year Reset Mini Planner",
            "CA$14.99",
            "CA$2.49",
            "data-reset-bundle",
            "25% of every sale goes to charity",
            "https://zibblystore.etsy.com/ca/listing/4628538314/weekly-planner-printable-undated-habit",
        ):
            self.assertIn(phrase, hero)
        urls = re.findall(r'NEW_YEAR_RESET_BUNDLE_URL\s*=\s*"([^"]+)"', html)
        self.assertEqual(urls, ["https://zibblystore.etsy.com/ca/listing/4602697564/new-year-reset-bundle-2027-planner"])
        self.assertEqual(html.count("https://zibblystore.etsy.com/ca/listing/4602697564/new-year-reset-bundle-2027-planner"), 2)
        self.assertIn("el.href = NEW_YEAR_RESET_BUNDLE_URL;", html)
        self.assertNotRegex(html, r"\d[\d,]*\s+reviews?")
        self.assertNotIn("★★", html)

    def test_retired_pages_stay_reachable_and_are_not_cross_sold(self):
        for slug in ("christmas", "holiday-bundle"):
            page = ROOT / "p" / slug / "index.html"
            self.assertTrue(page.is_file(), page)
        for page in sorted((ROOT / "p").glob("*/index.html")):
            if page.parent.name in {"christmas", "holiday-bundle"}:
                continue
            html = page.read_text(encoding="utf-8").lower()
            self.assertNotIn("christmas", html, page)
            self.assertNotIn("holiday", html, page)
            self.assertNotIn("4602671949", html, page)
            self.assertNotIn("4599148952", html, page)

    def test_vercel_serves_static_root_and_skips_a_bad_commit(self):
        self.assertIn('"framework": null', self.vercel)
        self.assertIn('"buildCommand": null', self.vercel)
        self.assertIn('"installCommand": null', self.vercel)
        self.assertIn("tests/test_storefront.py", self.vercel)
        self.assertIn("&& exit 1 || exit 0", self.vercel)


if __name__ == "__main__":
    unittest.main()
