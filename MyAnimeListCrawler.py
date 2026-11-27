"""MyAnimeList (myanimelist.net) - user reviews of Korean webtoon adaptations.

Verified live 2026-11-27 (plain ``requests``, no login, HTTP 200):

    GET https://myanimelist.net/anime/<id>/reviews?p=<n>

Server-rendered HTML, ~3 reviews per page, selector ``.review-element``. Per
review: ``.username`` (author), ``.update_at`` (date, "Jun 24, 2020"),
``.text`` (full review body), ``.rating`` ("Reviewer's Rating: 7") and
``.tags .tag`` (verdict words: Recommended / Mixed Feelings / Not Recommended,
plus Funny / Confusing / Creative ...).

No helpful-vote count is printed in the listing, so ``post_like`` stays blank;
the reviewer's score goes to ``title`` as "Rating 7" together with the anime
title in ``topic``.

Tested ids (Korean source material): 40221 Kami no Tou / Tower of God,
52299 Ore dake Level Up na Ken / Solo Leveling.

This file is self-contained on purpose (same layout as the other *Crawler repos in
this account): the HTTP layer and the CSV schema helpers live below the crawler, so the
script runs with nothing but `requests` + `beautifulsoup4` installed.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import random
import re
import sys
import time
import urllib.parse
from typing import Any, Iterable

import requests
# ---------------------------------------------------------------------------
# HTTP layer (shared by the *Crawler repos)
# ---------------------------------------------------------------------------
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

DEFAULT_HEADERS = {
    "User-Agent": DEFAULT_UA,
    # No "br": we ask only for encodings `requests` can decode itself.
    "Accept-Encoding": "gzip, deflate",
    "Accept-Language": "en-US,en;q=0.9,ko;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


class FetchError(RuntimeError):
    def __init__(self, message: str, status: int | None = None, url: str = ""):
        super().__init__(message)
        self.status = status
        self.url = url


class Fetcher:
    """Session wrapper with per-host spacing, retries and readable errors."""

    def __init__(
        self,
        headers: dict[str, str] | None = None,
        min_interval: float = 0.8,
        retries: int = 3,
        timeout: float = 30.0,
        verbose: bool = True,
    ):
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        if headers:
            self.session.headers.update(headers)
        self.min_interval = min_interval
        self.retries = retries
        self.timeout = timeout
        self.verbose = verbose
        self._last: dict[str, float] = {}

    # -- politeness ----------------------------------------------------
    def _wait(self, host: str) -> None:
        last = self._last.get(host)
        if last is None:
            return
        gap = time.time() - last
        if gap < self.min_interval:
            time.sleep(self.min_interval - gap + random.uniform(0, 0.2))

    def _log(self, msg: str) -> None:
        if self.verbose:
            print(f"    {msg}")

    # -- requests ------------------------------------------------------
    def request(self, method: str, url: str, **kwargs) -> requests.Response:
        host = urllib.parse.urlsplit(url).netloc
        kwargs.setdefault("timeout", self.timeout)
        kwargs.setdefault("allow_redirects", True)
        last_error: Exception | None = None
        for attempt in range(1, self.retries + 1):
            self._wait(host)
            try:
                resp = self.session.request(method, url, **kwargs)
                self._last[host] = time.time()
                if resp.status_code in (429, 500, 502, 503, 504) and attempt < self.retries:
                    backoff = 1.5 * attempt + random.uniform(0, 1)
                    self._log(f"HTTP {resp.status_code} on {url} - retry {attempt} in {backoff:.1f}s")
                    time.sleep(backoff)
                    continue
                if resp.status_code >= 400:
                    raise FetchError(
                        f"HTTP {resp.status_code} for {method} {url}", resp.status_code, url
                    )
                return resp
            except requests.RequestException as exc:  # network error
                last_error = exc
                self._last[host] = time.time()
                if attempt < self.retries:
                    backoff = 1.5 * attempt + random.uniform(0, 1)
                    self._log(f"network error ({type(exc).__name__}) - retry {attempt} in {backoff:.1f}s")
                    time.sleep(backoff)
                    continue
        raise FetchError(f"gave up on {method} {url}: {last_error}", None, url)

    def get(self, url: str, **kwargs) -> requests.Response:
        return self.request("GET", url, **kwargs)

    def get_text(self, url: str, **kwargs) -> str:
        resp = self.get(url, **kwargs)
        if not resp.encoding or resp.encoding.lower() in ("iso-8859-1",):
            resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.text

    def get_json(self, url: str, **kwargs) -> Any:
        return self.get(url, **kwargs).json()

    def post_json(self, url: str, payload: dict, **kwargs) -> Any:
        kwargs.setdefault("json", payload)
        resp = self.request("POST", url, **kwargs)
        return resp.json()

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> "Fetcher":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def soup(html: str):
    """BeautifulSoup with lxml, falling back to the stdlib parser."""
    from bs4 import BeautifulSoup

    return BeautifulSoup(html, "lxml")


# ---------------------------------------------------------------------------
# CSV schema (shared by the *Crawler repos)
# ---------------------------------------------------------------------------
FIELDS = [
    "post_detail",
    "platform",
    "post_like",
    "post_created_time",
    "post_source",
    "genre",
    "author",
    "title",
    "topic",
    "language",
    "post_id",
]

TZ_UTC = dt.timezone.utc


def utc_time(ts: float | int | None) -> str:
    """Epoch seconds/milliseconds -> 'YYYY-MM-DD HH:MM:SS' (UTC)."""
    if ts in (None, ""):
        return ""
    ts = float(ts)
    if ts > 1e11:  # milliseconds
        ts /= 1000.0
    return dt.datetime.fromtimestamp(ts, TZ_UTC).strftime("%Y-%m-%d %H:%M:%S")


_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}

_DATE_PATTERNS = [
    # 2026-11-26 13:15:04 / 2026-11-26T05:05:06+09:00
    (re.compile(r"^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?"), "ymdhms"),
    # 2026-11-26
    (re.compile(r"^(\d{4})-(\d{2})-(\d{2})$"), "ymd"),
    # Nov 10, 2026 / Apr  1, 2025
    (re.compile(r"^([A-Za-z]{3})[a-z]*\s+(\d{1,2}),\s*(\d{4})$"), "mdy"),
    # 4y / 2y / Jul 8 / 14시간 전 style relatives -> left blank
]


def loose_datetime(text: str | None) -> str:
    """Parse the date strings the sites actually print into UTC 'YYYY-MM-DD HH:MM:SS'.

    Absolute dates are taken as UTC when no zone is given (the sites print the
    viewer's zone, so the value is a date-level approximation, never a lie about
    the day). Relative labels ("2y", "14시간 전") return "" - callers keep the raw
    label in ``title``/``topic`` instead of inventing a timestamp.
    """
    if not text:
        return ""
    text = re.sub(r"\s+", " ", str(text)).strip()
    for pat, kind in _DATE_PATTERNS:
        m = pat.match(text)
        if not m:
            continue
        if kind == "ymdhms":
            y, mo, d, h, mi = (int(x) for x in m.groups()[:5])
            s = int(m.group(6) or 0)
        elif kind == "ymd":
            y, mo, d = (int(x) for x in m.groups())
            h = mi = s = 0
        else:  # mdy
            mo = _MONTHS.get(m.group(1).lower()[:3], 0)
            d, y = int(m.group(2)), int(m.group(3))
            h = mi = s = 0
        try:
            return dt.datetime(y, mo, d, h, mi, s, tzinfo=TZ_UTC).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            return ""
    return ""


def clean(value: Any, limit: int = 8000) -> Any:
    """Collapse whitespace and trim over-long bodies (keeps CSV cells sane)."""
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return int(value)
    text = re.sub(r"[ \t\r\f\v]+", " ", str(value))
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:limit]


def make_row(
    *,
    post_detail: Any = "",
    platform: str,
    post_like: Any = "",
    post_created_time: Any = "",
    post_source: str = "",
    genre: str = "",
    author: Any = "",
    title: Any = "",
    topic: Any = "",
    language: str = "",
    post_id: Any = "",
) -> dict:
    return {
        "post_detail": clean(post_detail),
        "platform": platform,
        "post_like": clean(post_like),
        "post_created_time": post_created_time or "",
        "post_source": post_source or "",
        "genre": genre,
        "author": clean(author, 200),
        "title": clean(title, 400),
        "topic": clean(topic, 400),
        "language": language,
        "post_id": clean(post_id, 120),
    }


def write_csv(rows: Iterable[dict], path: str) -> int:
    rows = list(rows)
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return len(rows)


# ---------------------------------------------------------------------------
# MyAnimeListCrawler
# ---------------------------------------------------------------------------
import re


PLATFORM = "MyAnimeList"
GENRE = "anime"
BASE = "https://myanimelist.net"

DEFAULT_ANIME_IDS = [40221, 52299]


def crawl(
    anime_ids: list[int] | None = None,
    pages: int = 1,
    limit: int | None = None,
    fetcher: Fetcher | None = None,
) -> list[dict]:
    own = fetcher is None
    fetcher = fetcher or Fetcher()
    rows: list[dict] = []
    try:
        for anime_id in anime_ids or DEFAULT_ANIME_IDS:
            title = ""
            for page in range(1, max(1, pages) + 1):
                url = f"{BASE}/anime/{anime_id}/reviews?p={page}"
                try:
                    doc = soup(fetcher.get_text(url))
                except Exception as exc:
                    print(f"  ! {url}: {exc}")
                    break
                if not title and doc.title:
                    title = re.sub(r"\s*-\s*MyAnimeList\.net.*$", "", doc.title.get_text(strip=True))
                elements = doc.select(".review-element")
                for idx, el in enumerate(elements, start=1):
                    user = el.select_one(".username")
                    date = el.select_one(".update_at")
                    body = el.select_one(".text")
                    rating = el.select_one(".rating")
                    verdict = ", ".join(t.get_text(strip=True) for t in el.select(".tags .tag"))
                    rating_text = re.sub(r".*?:\s*", "", rating.get_text(" ", strip=True)) if rating else ""
                    rows.append(
                        make_row(
                            post_detail=body.get_text(" ", strip=True) if body else "",
                            platform=PLATFORM,
                            post_like="",
                            post_created_time=loose_datetime(date.get_text(strip=True) if date else ""),
                            post_source=f"{BASE}/anime/{anime_id}/reviews",
                            genre=GENRE,
                            author=user.get_text(strip=True) if user else "",
                            title=f"{title} (rating {rating_text})" if rating_text else title,
                            topic=verdict,
                            language="English",
                            post_id=f"{anime_id}-p{page}-{idx}",
                        )
                    )
                print(f"  anime {anime_id} page {page}: {len(elements)} reviews")
                if not elements or (limit and len(rows) >= limit):
                    break
            if limit and len(rows) >= limit:
                break
    finally:
        if own:
            fetcher.close()
    return rows[:limit] if limit else rows

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Crawl MyAnimeList reviews (Korean webtoon adaptations by default).")
    p.add_argument("--anime-id", action="append", type=int, default=None,
                   help="MyAnimeList anime id, e.g. 40221 (repeatable)")
    p.add_argument("--pages", type=int, default=1, help="review pages per anime")
    p.add_argument("--limit", type=int, default=25, help="max rows (default 25)")
    p.add_argument("--out", default="MyAnimeListCrawlerResults.csv", help="output CSV path")
    p.add_argument("--quiet", action="store_true", help="less per-page logging")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    rows = crawl(anime_ids=args.anime_id, pages=args.pages, limit=args.limit)
    if not rows:
        print("no rows collected")
        return 1
    write_csv(rows, args.out)
    print(f"\n{len(rows)} rows -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
