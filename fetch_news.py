"""Fetch latest Manchester United news from Sky Sports RSS and summarize in Japanese via Gemini API."""

import json
import logging
import os
import sys
import time
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Literal, Optional

import feedparser
import requests
from bs4 import BeautifulSoup
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

RSS_URL = "https://www.skysports.com/rss/11667"
OUTPUT_PATH = Path("data/news.json")
MAX_ARTICLES = 10
DEFAULT_MODEL = "gemini-3.5-flash-lite"
REQUEST_TIMEOUT = 15
ARTICLE_MAX_CHARS = 5000

JST = timezone(timedelta(hours=9))

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-GB,en;q=0.9",
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


TagType = Literal["試合結果", "移籍", "怪我", "監督会見", "その他"]


class ArticleDetails(BaseModel):
    tactics_or_numbers: Optional[str] = Field(
        default=None,
        description="具体的な数字や戦術・展開のポイント。元記事に記載がなければnull。",
    )
    quotes: Optional[str] = Field(
        default=None,
        description="監督や選手の発言・コメントの要約。元記事に記載がなければnull。",
    )
    outlook: Optional[str] = Field(
        default=None,
        description="次節への影響や今後の見通し。元記事に記載がなければnull。",
    )


class SummarizedArticle(BaseModel):
    title_ja: str = Field(description="分かりやすく自然な日本語のニュース見出し。")
    tag: TagType = Field(
        description="記事のジャンル。試合結果 / 移籍 / 怪我 / 監督会見 / その他 のいずれか。"
    )
    summary_3lines: list[str] = Field(
        min_length=3,
        max_length=3,
        description="記事の要点を簡潔にまとめた3行の配列（各要素1文・40〜70文字目安）。",
    )
    details: ArticleDetails = Field(
        description="詳細パート。元記事に根拠がない項目は無理に書かずnullにする。"
    )


SYSTEM_INSTRUCTION = """\
あなたはマンチェスター・ユナイテッド専門のサッカーニュース編集者です。
提供された英語ニュース記事（Sky Sports）を、日本のサッカーファンがスマホで素早く理解できるように正確な日本語へ要約してください。

ルール:
1. 事実ベースで要約し、元記事にない推測や創作は書かないこと。
2. 選手名・監督名・クラブ名は日本で一般的なカタカナ表記にすること（例: ブルーノ・フェルナンデス、オールド・トラッフォード）。
3. `title_ja` は一目で内容が伝わる簡潔な日本語タイトル（35〜55文字程度）にすること。
4. `tag` は必ず「試合結果」「移籍」「怪我」「監督会見」「その他」の5つから最も適切な1つを選ぶこと。
5. `summary_3lines` は必ず3つの文字列からなる配列にし、重複を避けて重要ポイントを3行で簡潔にまとめること。
6. `details` の各項目（`tactics_or_numbers`, `quotes`, `outlook`）は元記事に該当する情報がある場合のみ簡潔に記述し、記載がない項目は必ず null にすること。
"""


def format_published_jst(entry: feedparser.FeedParserDict) -> str:
    """Convert RSS entry published timestamp to readable JST string."""
    published_raw = entry.get("published") or entry.get("updated")
    if published_raw:
        try:
            dt = parsedate_to_datetime(published_raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(JST).strftime("%Y/%m/%d %H:%M")
        except (TypeError, ValueError):
            pass

    parsed_struct = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed_struct:
        dt = datetime(*parsed_struct[:6], tzinfo=timezone.utc)
        return dt.astimezone(JST).strftime("%Y/%m/%d %H:%M")

    return datetime.now(JST).strftime("%Y/%m/%d %H:%M")


def fetch_rss_entries(url: str, limit: int) -> list[feedparser.FeedParserDict]:
    """Fetch and parse Sky Sports RSS feed."""
    logger.info("Fetching RSS feed: %s", url)
    response = requests.get(url, headers=HTTP_HEADERS, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    feed = feedparser.parse(response.content)

    if feed.bozo and not feed.entries:
        raise RuntimeError(f"Failed to parse RSS feed: {feed.bozo_exception}")

    entries = list(feed.entries[:limit])
    logger.info("Fetched %d RSS entries", len(entries))
    return entries


def extract_article_body(url: str) -> str:
    """Best-effort fetch of article body text from Sky Sports page."""
    try:
        resp = requests.get(url, headers=HTTP_HEADERS, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
    except requests.RequestException as exc:
        logger.warning("Could not fetch full article (%s): %s", url, exc)
        return ""

    soup = BeautifulSoup(resp.text, "html.parser")

    # Remove non-content elements
    for tag in soup(["script", "style", "nav", "header", "footer", "aside", "noscript"]):
        tag.decompose()

    # Sky Sports typically puts article copy inside sdc-article-body or <article>
    container = (
        soup.select_one(".sdc-article-body")
        or soup.select_one("[data-component-name='sdc-article-body']")
        or soup.find("article")
        or soup
    )

    paragraphs: list[str] = []
    for p in container.find_all("p"):
        text = " ".join(p.get_text(" ", strip=True).split())
        if len(text) >= 25:
            paragraphs.append(text)

    body = "\n".join(paragraphs)
    return body[:ARTICLE_MAX_CHARS]


def load_existing_cache(path: Path) -> dict[str, dict]:
    """Load previously summarized articles keyed by URL to avoid redundant API calls."""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        articles = data.get("articles", [])
        return {
            item["url"]: item
            for item in articles
            if isinstance(item, dict) and item.get("url") and item.get("title_ja")
        }
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not load existing cache %s: %s", path, exc)
        return {}


def clean_details(details: ArticleDetails) -> dict[str, str]:
    """Drop empty or null detail fields so omitted items stay omitted in JSON."""
    cleaned: dict[str, str] = {}
    for key in ("tactics_or_numbers", "quotes", "outlook"):
        value = getattr(details, key, None)
        if isinstance(value, str):
            stripped = value.strip()
            if stripped and stripped.lower() not in {"null", "none", "n/a", "特になし", "なし"}:
                cleaned[key] = stripped
    return cleaned


def summarize_with_gemini(
    client: genai.Client,
    model_name: str,
    title_en: str,
    rss_summary: str,
    body_text: str,
    max_retries: int = 3,
) -> SummarizedArticle:
    """Call Gemini API with structured JSON output and retry on transient errors."""
    prompt_parts = [
        f"英語タイトル:\n{title_en}",
        f"RSS概要:\n{rss_summary or '(なし)'}",
    ]
    if body_text:
        prompt_parts.append(f"本文抜粋:\n{body_text}")
    prompt = "\n\n".join(prompt_parts)

    last_error: Optional[Exception] = None
    for attempt in range(1, max_retries + 1):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    response_schema=SummarizedArticle,
                    temperature=0.2,
                ),
            )
            if not response.text:
                raise ValueError("Empty response text from Gemini API")
            return SummarizedArticle.model_validate_json(response.text)
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            wait_seconds = min(5 * attempt, 20)
            logger.warning(
                "Gemini API error (attempt %d/%d): %s. Retrying in %ds...",
                attempt,
                max_retries,
                exc,
                wait_seconds,
            )
            if attempt < max_retries:
                time.sleep(wait_seconds)

    assert last_error is not None
    raise last_error


def main() -> int:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        logger.error("Environment variable GEMINI_API_KEY is not set.")
        return 1

    model_name = os.environ.get("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    force_refresh = os.environ.get("FORCE_REFRESH", "").lower() in {"1", "true", "yes"}

    entries = fetch_rss_entries(RSS_URL, MAX_ARTICLES)
    existing_cache = {} if force_refresh else load_existing_cache(OUTPUT_PATH)

    client = genai.Client(api_key=api_key)
    results: list[dict] = []

    for idx, entry in enumerate(entries, start=1):
        url = (entry.get("link") or "").strip()
        title_en = (entry.get("title") or "").strip()
        rss_summary = BeautifulSoup(
            entry.get("summary") or entry.get("description") or "",
            "html.parser",
        ).get_text(" ", strip=True)
        published = format_published_jst(entry)

        if not url or not title_en:
            logger.warning("Skipping entry #%d due to missing URL or title.", idx)
            continue

        if url in existing_cache:
            logger.info("[%d/%d] Reusing cached summary: %s", idx, len(entries), title_en)
            cached = dict(existing_cache[url])
            cached["published"] = published
            results.append(cached)
            continue

        logger.info("[%d/%d] Summarizing: %s", idx, len(entries), title_en)
        body_text = extract_article_body(url)

        try:
            summarized = summarize_with_gemini(
                client=client,
                model_name=model_name,
                title_en=title_en,
                rss_summary=rss_summary,
                body_text=body_text,
            )
        except Exception as exc:  # noqa: BLE001
            logger.error("Failed to summarize article '%s': %s", title_en, exc)
            continue

        article_record = {
            "title_ja": summarized.title_ja.strip(),
            "tag": summarized.tag,
            "summary_3lines": [line.strip() for line in summarized.summary_3lines if line.strip()][:3],
            "details": clean_details(summarized.details),
            "url": url,
            "published": published,
        }
        results.append(article_record)

        # Gentle pacing to stay well within Gemini free-tier RPM limits
        if idx < len(entries):
            time.sleep(2.0)

    if not results:
        logger.error("No articles could be processed. Keeping existing data unchanged.")
        return 1

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "updated_at": datetime.now(JST).strftime("%Y/%m/%d %H:%M"),
        "source": "Sky Sports",
        "source_url": RSS_URL,
        "articles": results,
    }
    OUTPUT_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    logger.info("Saved %d articles to %s", len(results), OUTPUT_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
