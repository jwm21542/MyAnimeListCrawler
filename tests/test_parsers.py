"""Offline checks for the parser - no network needed.

    python -m tests.test_parsers        # from the repo root

tests/fixtures/ holds a trimmed copy of the live response captured on
2026-11-27: same markup/keys, long bodies shortened, neighbour items dropped.
"""
import importlib.util
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "tests", "fixtures")

spec = importlib.util.spec_from_file_location("crawler", os.path.join(ROOT, "MyAnimeListCrawler.py"))
crawler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(crawler)


def fixture(name: str) -> str:
    with open(os.path.join(FIX, name), encoding="utf-8") as fh:
        return fh.read()


class FakeFetcher:
    """Answers the crawler's reads from fixtures, keyed by URL fragment."""

    min_interval = 0.0
    verbose = False

    def __init__(self, routes):
        self.routes = routes

    def _pick(self, url: str):
        for fragment, payload in self.routes:
            if fragment in url:
                return payload
        raise AssertionError(f"FakeFetcher has no route for {url}")

    def get_text(self, url, **kwargs):
        payload = self._pick(url)
        assert isinstance(payload, str), url
        return payload

    def get_json(self, url, **kwargs):
        payload = self._pick(url)
        return json.loads(payload) if isinstance(payload, str) else payload

    def post_json(self, url, payload, **kwargs):
        return self.get_json(url)

    def close(self):
        pass


class MyAnimeListTests(unittest.TestCase):
    def test_reviews(self):
        rows = crawler.crawl(anime_ids=[40221], pages=1, fetcher=FakeFetcher([
            ("/anime/40221/reviews", fixture("mal_reviews.html")),
        ]))
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["platform"], "MyAnimeList")
        self.assertIn("(rating", row["title"])
        self.assertTrue(row["author"])
        self.assertTrue(row["post_detail"])
        self.assertTrue(row["post_created_time"].startswith("20"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
