"""App pages: Play buttons that say where an install came from, and links to the app's guides."""
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import build  # noqa: E402


class AppPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.apps, _, _, cls.guides, _ = build.collect()

    def test_play_buttons_on_an_app_page_carry_the_app_page_referrer(self):
        for app in (a for a in self.apps if a["status"] == "live"):
            hrefs = re.findall(r'class="play[^"]*" href="([^"]+)"', build.PAGES[app["url"]])
            self.assertTrue(hrefs, app["slug"])
            for href in hrefs:
                self.assertIn(f"utm_medium%3Dapp_page%26utm_campaign%3D{app['slug']}", href, app["slug"])

    def test_an_app_page_links_every_guide_written_for_it(self):
        for g in (g for g in self.guides if g.get("app")):
            # A custom page (content/apps/<slug>.html) lays out its own sections.
            if not (build.CONTENT / "apps" / f"{g['app']}.html").exists():
                self.assertIn(f'href="{g["url"]}"', build.PAGES[f"/{g['app']}/"], g["slug"])


if __name__ == "__main__":
    unittest.main()
