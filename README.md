# MyAnimeListCrawler

### Collects MyAnimeList user reviews - full text, reviewer name, reviewer score, verdict tags and date - for Korean webtoon adaptations such as Tower of God and Solo Leveling.

Live-tested on **2026-11-27 (UTC)** from a Korean IP with plain `requests`, no login and no API key. The collected sample in `samples/myanimelist_sample.csv` holds **12 real rows** from that run.

The complete research record for **all 16 platforms** that were probed (including the ones that are blocked and why) is in [`docs/ALL_PLATFORMS_TESTED.md`](docs/ALL_PLATFORMS_TESTED.md).

### What it collects

These reviews are the longest-form English discussion of Korean source material that exists, and they come with the reviewer's own 1-10 score plus a verdict tag (Recommended / Mixed Feelings / Not Recommended).

### How it gets the data

**Server-rendered HTML.** No JSON, no login, no challenge - the review list is in the page source.

```
GET https://myanimelist.net/anime/<id>/reviews?p=<n>
```

* Selector `article`-level blocks `.review-element`; about 3 reviews per page.
* `.username` (author), `.update_at` (`Jun 24, 2020`), `.text` (full body), `.rating` (`Reviewer's Rating: 7`), `.tags .tag` (verdict words).
* The page includes `recaptcha/api.js` in its footer; during the live test no captcha appeared and every request returned 200 with content.

### Required Libraries

```
python -m pip install -r requirements.txt
```

`requests`, `beautifulsoup4`, `lxml` — nothing else. No browser, no account, no token.

### Usage

```
python MyAnimeListCrawler.py                                   # defaults, 12-ish rows
python MyAnimeListCrawler.py --limit 50 --out my_run.csv
```

| Flag | Default | Meaning |
|------|---------|---------|
| `--anime-id` | `40221` (Tower of God), `52299` (Solo Leveling) | MAL anime id, repeatable |
| `--pages` | `1` | review pages per anime |
| `--limit` | `25` | max rows |
| `--out` | `MyAnimeListCrawlerResults.csv` | output CSV path |

Examples:

```
python MyAnimeListCrawler.py --limit 5 --out quick.csv
```

The CSV is written UTF-8 with a BOM so Excel opens Korean/Chinese text correctly.

### Output schema

`post_detail, platform, post_like, post_created_time, post_source, genre, author, title, topic, language, post_id`

| HTML element | Column |
|--------------|--------|
| `.text` | `post_detail` |
| `.username` | `author` |
| `.update_at` | `post_created_time` (date only) |
| `.rating` | inside `title` (`(rating 7)`) |
| `.tags .tag` | `topic` |
| anime id + page | `post_id` |

`post_created_time` is **UTC** in `YYYY-MM-DD HH:MM:SS`.

### Notes and limits

* No helpful-vote count is printed in the listing, so **`post_like` stays empty**.
* Dates are date-only (`Jun 24, 2020`), stored at 00:00:00 UTC.
* Popular titles have only a handful of reviews (Tower of God: 3 on page 1), so a small `--limit` is normal; add more `--anime-id`s for volume.

Ids used in the live test: `40221` Kami no Tou (Tower of God), `52299` Ore dake Level Up na Ken (Solo Leveling). Find others on the anime's page URL.

### Tests

```
python -m tests.test_parsers
```

crawl() is exercised offline against `tests/fixtures/mal_reviews.html` (one trimmed `.review-element`). No network is needed for the tests.

### Etiquette

The crawler waits 0.8 s between calls to the same host (1.5 s on rate-limited APIs) and backs off on `429/5xx`. Keep that pacing: the sites rate-limit by IP, and a fast loop gets the whole block page instead of data.

---

# 마이애니메리스트 크롤러 — 마이애니메리스트 한국 웹툰 원작 애니 리뷰 크롤러

### 《신의 탑》·《나 혼자만 레벨업》 같은 한국 웹툰 원작 애니의 마이애니메리스트 유저 리뷰(전문·작성자·개인 점수·평가 태그·날짜)를 수집합니다.

**2026-11-27(UTC)** 한국 IP에서 일반 `requests`로, 로그인·API 키 없이 실제 테스트했습니다. `samples/myanimelist_sample.csv`에는 그 실행에서 나온 **실제 12행**의 결과가 들어 있습니다.

### 무엇을 수집하나

한국 원작에 대한 영어권 최장문 논의가 여기에 모이고, 작성자 본인의 10점 만점 점수와 평가 태그(Recommended 등)가 함께 붙습니다.

### 동작 방식

**서버 렌더링 HTML**을 읽습니다. JSON도, 로그인도, 챌린지도 없습니다.

```
GET https://myanimelist.net/anime/<id>/reviews?p=<n>
```

* 리뷰 블록은 `.review-element`, 페이지당 약 3개
* `.username`(작성자), `.update_at`(날짜), `.text`(전문), `.rating`(작성자 점수), `.tags .tag`(평가 태그)
* 페이지 하단에 `recaptcha/api.js`가 포함되지만 테스트 중 캡차는 한 번도 나타나지 않았고 모두 200 응답이었습니다.

### 설치

```
python -m pip install -r requirements.txt
```

`requests`, `beautifulsoup4`, `lxml` 세 개면 됩니다. 브라우저도, 계정도, 토큰도 필요 없습니다.

### 사용법

```
python MyAnimeListCrawler.py                          # 기본값 실행
python MyAnimeListCrawler.py --limit 50 --out my_run.csv
```

| 옵션 | 기본값 | 설명 |
|------|--------|------|
| `--anime-id` | `40221`(신의 탑), `52299`(나 혼자만 레벨업) | MAL 애니 id, 여러 번 지정 가능 |
| `--pages` | `1` | 애니당 리뷰 페이지 수 |
| `--limit` | `25` | 최대 행 수 |
| `--out` | `MyAnimeListCrawlerResults.csv` | 출력 CSV 경로 |

CSV는 UTF-8(BOM)으로 저장되어 엑셀에서 한글·중국어가 깨지지 않습니다.

### 출력 컬럼

`post_detail, platform, post_like, post_created_time, post_source, genre, author, title, topic, language, post_id`

`post_created_time`은 **UTC** 기준 `YYYY-MM-DD HH:MM:SS` 형식입니다.

### 주의사항

* 리뷰 목록에 도움돼요 수가 없어 **`post_like`는 비어 있습니다.**
* 날짜는 일 단위(`Jun 24, 2020`)만 제공되어 00:00:00 UTC로 저장됩니다.
* 인기작도 리뷰가 몇 개뿐이라(신의 탑 1페이지 3개) 행 수가 적은 것이 정상입니다.

### 테스트

```
python -m tests.test_parsers
```

네트워크 없이 수집해 둔 fixture로 파서를 검증합니다.

### 수집 예절

같은 호스트에 0.8초 간격(속도 제한이 있는 API는 1.5초)을 두고, `429/5xx`에서는 백오프합니다.
사이트는 IP 기준으로 요청을 제한하므로 이 속도를 유지해 주세요. 빠르게 반복하면 데이터 대신 차단
페이지가 돌아옵니다.
