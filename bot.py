"""
Vietnam News Telegram Bot
Lấy tin tức về Việt Nam từ Google News RSS, NewsAPI và web scraping
Gửi tự động 2 lần/ngày (sáng 7h, chiều 17h)
"""
from dotenv import load_dotenv
load_dotenv()
import asyncio
import hashlib
import json
import logging
import os
import re
import sqlite3
from datetime import datetime
from typing import Optional

import feedparser
import httpx
import schedule
import time
from bs4 import BeautifulSoup
from telegram import Bot
from telegram.constants import ParseMode

# ─── Logging ────────────────────────────────────────────────────────────────
logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(message)s",
    level=logging.INFO,
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("bot.log", encoding="utf-8"),
    ],
)
log = logging.getLogger(__name__)

# ─── Config ─────────────────────────────────────────────────────────────────
TELEGRAM_TOKEN   = os.getenv("TELEGRAM_TOKEN", "YOUR_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "YOUR_CHAT_ID")   # channel: "@mychannel" | group: "-100xxx"
NEWSAPI_KEY      = os.getenv("NEWSAPI_KEY", "")                     # optional – bỏ trống nếu không dùng
DB_PATH          = "seen_articles.db"

SEND_TIMES = ["07:00", "17:00"]   # giờ gửi mỗi ngày (HH:MM, múi giờ máy chủ)
MAX_ARTICLES_PER_BATCH = 8        # số bài tối đa mỗi lần gửi

# ─── Category emoji ─────────────────────────────────────────────────────────
CATEGORIES = {
    "politics|diplomatic|government|president|minister|congress|parliament|election|policy": "🏛️",
    "economy|gdp|trade|export|import|invest|business|market|stock|bank|finance|growth":      "💰",
    "military|defense|navy|army|weapon|war|conflict|south china sea|territorial":             "⚔️",
    "disaster|flood|typhoon|storm|earthquake|climate|environment|pollution":                  "🌪️",
    "tourism|culture|heritage|festival|food|cuisine|travel":                                  "🌏",
    "sport|football|soccer|olympic|sea games|medal":                                          "⚽",
    "technology|startup|digital|ai|innovation|semiconductor":                                  "💻",
    "health|covid|disease|hospital|vaccine|pandemic":                                          "🏥",
}

def get_emoji(title: str, description: str = "") -> str:
    text = (title + " " + description).lower()
    for pattern, emoji in CATEGORIES.items():
        if re.search(pattern, text):
            return emoji
    return "🇻🇳"


# ─── Database ────────────────────────────────────────────────────────────────
def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS seen (
            url_hash TEXT PRIMARY KEY,
            title    TEXT,
            seen_at  TEXT
        )
    """)
    conn.commit()
    conn.close()

def is_seen(url: str) -> bool:
    h = hashlib.md5(url.encode()).hexdigest()
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT 1 FROM seen WHERE url_hash=?", (h,)).fetchone()
    conn.close()
    return row is not None

def mark_seen(url: str, title: str):
    h = hashlib.md5(url.encode()).hexdigest()
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT OR IGNORE INTO seen (url_hash, title, seen_at) VALUES (?,?,?)",
        (h, title, datetime.utcnow().isoformat()),
    )
    conn.commit()
    conn.close()


# ─── Fetchers ────────────────────────────────────────────────────────────────

VIETNAM_KEYWORDS = ["vietnam", "viet nam", "việt nam", "hanoi", "ho chi minh", "saigon"]

def is_vietnam_related(title: str, desc: str = "") -> bool:
    text = (title + " " + desc).lower()
    return any(kw in text for kw in VIETNAM_KEYWORDS)


def fetch_google_news_rss() -> list[dict]:
    """Lấy tin từ Google News RSS – miễn phí, không cần API key"""
    queries = [
        "Vietnam",
        "Viet+Nam",
        "Ha+Noi",
        "Ho+Chi+Minh+City",
    ]
    articles = []
    for q in queries:
        url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:15]:
                title = entry.get("title", "")
                link  = entry.get("link", "")
                desc  = BeautifulSoup(entry.get("summary", ""), "html.parser").get_text()
                pub   = entry.get("published", "")
                if link and not is_seen(link) and is_vietnam_related(title, desc):
                    articles.append({
                        "title":  title,
                        "url":    link,
                        "desc":   desc[:200],
                        "source": "Google News",
                        "pub":    pub,
                    })
        except Exception as e:
            log.warning(f"[RSS] Error fetching {q}: {e}")
    log.info(f"[RSS] Found {len(articles)} new articles")
    return articles


def fetch_newsapi() -> list[dict]:
    """Lấy tin từ NewsAPI (cần API key miễn phí tại newsapi.org)"""
    if not NEWSAPI_KEY:
        return []
    articles = []
    try:
        resp = httpx.get(
            "https://newsapi.org/v2/everything",
            params={
                "q":          '"Vietnam" OR "Viet Nam"',
                "sortBy":     "publishedAt",
                "pageSize":   20,
                "language":   "en",
                "apiKey":     NEWSAPI_KEY,
            },
            timeout=15,
        )
        data = resp.json()
        for item in data.get("articles", []):
            url   = item.get("url", "")
            title = item.get("title", "") or ""
            desc  = item.get("description", "") or ""
            if url and not is_seen(url) and "[Removed]" not in title:
                articles.append({
                    "title":  title,
                    "url":    url,
                    "desc":   desc[:200],
                    "source": item.get("source", {}).get("name", "NewsAPI"),
                    "pub":    item.get("publishedAt", ""),
                })
    except Exception as e:
        log.warning(f"[NewsAPI] Error: {e}")
    log.info(f"[NewsAPI] Found {len(articles)} new articles")
    return articles


SCRAPE_SOURCES = [
    {
        "name":     "Reuters",
        "url":      "https://www.reuters.com/search/news?blob=vietnam&sortBy=date&dateRange=pastWeek",
        "selector": "h3.search-result-title a",
        "base_url": "https://www.reuters.com",
    },
    {
        "name":     "BBC Vietnam tag",
        "url":      "https://www.bbc.com/news/topics/c77jz3mdpq4t",
        "selector": "a[class*='PromoLink']",
        "base_url": "https://www.bbc.com",
    },
    {
        "name":     "AP News Vietnam",
        "url":      "https://apnews.com/hub/vietnam",
        "selector": "a.Link[href*='/article/']",
        "base_url": "https://apnews.com",
    },
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}

def fetch_scraped() -> list[dict]:
    """Scrape trực tiếp từ Reuters, BBC, AP News"""
    articles = []
    for src in SCRAPE_SOURCES:
        try:
            resp = httpx.get(src["url"], headers=HEADERS, timeout=20, follow_redirects=True)
            soup = BeautifulSoup(resp.text, "html.parser")
            links = soup.select(src["selector"])[:10]
            for tag in links:
                href  = tag.get("href", "")
                title = tag.get_text(strip=True)
                if not href or len(title) < 10:
                    continue
                if href.startswith("/"):
                    href = src["base_url"] + href
                if not href.startswith("http"):
                    continue
                if not is_seen(href) and is_vietnam_related(title):
                    articles.append({
                        "title":  title,
                        "url":    href,
                        "desc":   "",
                        "source": src["name"],
                        "pub":    "",
                    })
        except Exception as e:
            log.warning(f"[Scrape:{src['name']}] Error: {e}")
    log.info(f"[Scrape] Found {len(articles)} new articles")
    return articles


# ─── Formatter ───────────────────────────────────────────────────────────────

def format_article(article: dict, index: int) -> str:
    emoji  = get_emoji(article["title"], article["desc"])
    title  = article["title"].strip()
    source = article["source"]
    url    = article["url"]
    desc   = article["desc"].strip()

    lines = [f"{emoji} <b>{title}</b>"]
    if desc:
        lines.append(f"<i>{desc[:180]}{'...' if len(desc) > 180 else ''}</i>")
    lines.append(f"📰 {source}  |  <a href='{url}'>Đọc thêm →</a>")
    return "\n".join(lines)


def build_digest(articles: list[dict], session: str) -> str:
    now    = datetime.now().strftime("%d/%m/%Y %H:%M")
    header = f"🌐 <b>Vietnam News Digest</b> – {session} {now}\n"
    header += "─" * 32 + "\n\n"

    body = "\n\n─────────────────\n\n".join(
        format_article(a, i + 1) for i, a in enumerate(articles)
    )

    footer = f"\n\n─" * 16 + f"\n📡 {len(articles)} bài từ {len(set(a['source'] for a in articles))} nguồn"
    return header + body + footer


# ─── Sender ──────────────────────────────────────────────────────────────────

async def send_digest(session: str = "📰"):
    log.info(f"[Bot] Bắt đầu lấy tin – session: {session}")

    all_articles: list[dict] = []
    all_articles += fetch_google_news_rss()
    all_articles += fetch_newsapi()
    all_articles += fetch_scraped()

    # Deduplicate by title similarity (simple)
    seen_titles = set()
    unique = []
    for a in all_articles:
        key = re.sub(r"[^\w]", "", a["title"].lower())[:60]
        if key not in seen_titles:
            seen_titles.add(key)
            unique.append(a)

    if not unique:
        log.info("[Bot] Không có bài mới.")
        return

    batch = unique[:MAX_ARTICLES_PER_BATCH]
    message = build_digest(batch, session)

    bot = Bot(token=TELEGRAM_TOKEN)
    try:
        await bot.send_message(
            chat_id=TELEGRAM_CHAT_ID,
            text=message,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=False,
        )
        log.info(f"[Bot] Đã gửi {len(batch)} bài lên Telegram ✅")
        for a in batch:
            mark_seen(a["url"], a["title"])
    except Exception as e:
        log.error(f"[Bot] Lỗi gửi Telegram: {e}")


# ─── Scheduler ───────────────────────────────────────────────────────────────

def run_morning():
    asyncio.run(send_digest("🌅 Bản tin sáng"))

def run_evening():
    asyncio.run(send_digest("🌆 Bản tin chiều"))


def main():
    init_db()
    log.info("🤖 Vietnam News Bot đang chạy...")
    log.info(f"   Gửi lúc: {SEND_TIMES[0]} (sáng) và {SEND_TIMES[1]} (chiều)")

    schedule.every().day.at(SEND_TIMES[0]).do(run_morning)
    schedule.every().day.at(SEND_TIMES[1]).do(run_evening)

    # Gửi ngay khi khởi động (tuỳ chọn – bỏ comment nếu muốn)
    asyncio.run(send_digest("🚀 Khởi động bot"))

    while True:
        schedule.run_pending()
        time.sleep(30)


if __name__ == "__main__":
    main()
