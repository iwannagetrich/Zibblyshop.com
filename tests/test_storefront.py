"""Smoke test for the Zibbly closet-light shop.

The site is a single static page. This fails unless index.html is that page
and the old planner catalog is gone.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "index.html"
VERCEL = ROOT / "vercel.json"


class ClosetLightShopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = INDEX.read_text(encoding="utf-8")
        cls.vercel = VERCEL.read_text(encoding="utf-8")

    def test_root_page_is_the_closet_light_shop(self):
        self.assertTrue(INDEX.is_file())
        self.assertIn("<title>Zibbly | Motion-Sensor Closet Lights, 3-Pack</title>", self.html)
        self.assertIn("Reach in.", self.html)
        self.assertIn("Lights on.", self.html)
        self.assertIn('paypalClientId:"BAA7458iU4hjHwjEN5OmKXeV3RYYPPukI_zpFm6wnoZ44IZTHoslczeA-b3ASfbGNYPjQeurJ9rvjX0eu0"', self.html)
        self.assertIn("CA$34.99", self.html)
        self.assertNotIn("zibblystore.etsy.com", self.html)
        self.assertNotIn("p:domain_verify", self.html)

    def test_old_planner_pages_and_assets_are_gone(self):
        self.assertFalse((ROOT / "p").exists())
        self.assertFalse((ROOT / "pins").exists())
        self.assertFalse((ROOT / "pins.xml").exists())
        self.assertFalse((ROOT / "scripts").exists())

    def test_vercel_serves_the_static_root(self):
        self.assertIn('"framework": null', self.vercel)
        self.assertIn('"buildCommand": null', self.vercel)
        self.assertIn('"installCommand": null', self.vercel)
        self.assertNotIn("redirects", self.vercel)
        self.assertNotIn("etsy", self.vercel.lower())
        self.assertNotIn("pinterest", self.vercel.lower())
        self.assertNotIn("pins.xml", self.vercel)


if __name__ == "__main__":
    unittest.main()
