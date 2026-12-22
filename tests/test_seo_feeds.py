"""Tests for deterministic sitemap.xml / feed.xml generation."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, ".github", "scripts"))

import generate_seo_feeds as seo  # noqa: E402


class SeoFeedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_cwd = os.getcwd()
        os.chdir(self.tmp.name)
        os.mkdir("data")
        os.mkdir("blog")

        self.write("index.html", "<title>Home</title><meta name=\"description\" content=\"Home desc\" />")
        self.write("about.html", "<title>About</title>")
        self.write(
            "blog/post-a.html",
            '<title>Post A</title><meta name="description" content="Post A desc" />'
            '<script>{"datePublished":"2026-07-20","dateModified":"2026-12-22"}</script>',
        )
        with open("data/history.json", "w") as fh:
            json.dump([{"date": "2026-12-20", "gold24k": 1},
                       {"date": "2026-12-21", "gold24k": 2}], fh)

    def tearDown(self):
        os.chdir(self.old_cwd)
        self.tmp.cleanup()

    def write(self, path, text):
        with open(path, "w") as fh:
            fh.write(text)

    def test_sitemap_uses_rate_date_and_article_modified_date(self):
        seo.main()
        sitemap = seo.read("sitemap.xml")
        self.assertIn("<loc>https://goldpricenepal.online/</loc>\n    <lastmod>2026-12-21</lastmod>", sitemap)
        self.assertIn("<loc>https://goldpricenepal.online/blog/post-a</loc>\n    <lastmod>2026-12-22</lastmod>", sitemap)
        self.assertIn("<loc>https://goldpricenepal.online/about</loc>", sitemap)

    def test_feed_uses_published_date_and_description(self):
        seo.main()
        feed = seo.read("feed.xml")
        self.assertIn("<title>Post A</title>", feed)
        self.assertIn("<description>Post A desc</description>", feed)
        self.assertIn("<pubDate>Mon, 20 Jul 2026 00:00:00 GMT</pubDate>", feed)
        self.assertIn("<lastBuildDate>Mon, 21 Dec 2026 00:00:00 GMT</lastBuildDate>", feed)

    def test_second_run_is_byte_identical(self):
        seo.main()
        first_sitemap, first_feed = seo.read("sitemap.xml"), seo.read("feed.xml")
        seo.main()
        self.assertEqual(seo.read("sitemap.xml"), first_sitemap)
        self.assertEqual(seo.read("feed.xml"), first_feed)


if __name__ == "__main__":
    unittest.main()
