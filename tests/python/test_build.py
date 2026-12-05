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

    def test_an_app_with_a_trailer_embeds_it_and_describes_it_in_json_ld(self):
        for app in (a for a in self.apps if a.get("video")):
            page = build.PAGES[app["url"]]
            vid = app["video"]["youtube"]
            self.assertIn(f'src="https://www.youtube-nocookie.com/embed/{vid}"', page, app["slug"])
            self.assertIn('"@type": "VideoObject"', page, app["slug"])
            self.assertIn(f"https://www.youtube.com/watch?v={vid}", page, app["slug"])

    def test_omaha_pages_no_longer_claim_no_ads(self):
        # The Omaha app shows AdMob ads since 1.2.2.
        for path, page in build.PAGES.items():
            if path == "/OmahaPoker/" or path.startswith("/blog/omaha"):
                self.assertNotIn("no ads", page.lower(), path)


class IndexingTests(unittest.TestCase):
    def test_the_keep_list_overrides_the_noindex_rules(self):
        self.assertTrue(build.indexable("/skills/graphify.html", "de", []))
        self.assertTrue(build.indexable("/blog/blackjack-never-hit-hard-17.html", "ja", []))
        self.assertFalse(build.indexable("/skills/not-listed.html", "en", []))
        self.assertFalse(build.indexable("/blog/not-listed.html", "ja", []))


if __name__ == "__main__":
    unittest.main()
