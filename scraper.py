"""
Tunisia Market News Scraper
Scrapes: tustex.com, irbe7.com, ilboursa.com
"""

import requests
from bs4 import BeautifulSoup
from datetime import datetime
import json
import time
import re
from typing import List, Dict, Optional

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "fr-FR,fr;q=0.9,ar;q=0.8,en;q=0.7",
}

TIMEOUT = 15


# ──────────────────────────────────────────────
# SOURCE 1 — Tustex
# ──────────────────────────────────────────────
def scrape_tustex() -> List[Dict]:
    url = "https://www.tustex.com/bourse-tunis"
    articles = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # Articles are in <div class="views-row"> or similar news blocks
        items = soup.select("article, .views-row, .node--type-article, .article-item")
        if not items:
            # Fallback: find links that look like news
            items = soup.select("a[href*='/actualites'], a[href*='/news'], a[href*='/article']")

        for item in items[:20]:
            title_tag = item.find(["h2", "h3", "h4", "a"])
            title = title_tag.get_text(strip=True) if title_tag else ""
            if not title:
                continue

            link_tag = item.find("a", href=True)
            link = ""
            if link_tag:
                href = link_tag["href"]
                link = href if href.startswith("http") else "https://www.tustex.com" + href

            date_tag = item.find(["time", "span", "div"], class_=re.compile(r"date|time|posted", re.I))
            date_str = date_tag.get_text(strip=True) if date_tag else datetime.now().strftime("%Y-%m-%d")

            excerpt_tag = item.find(["p", "div"], class_=re.compile(r"summary|excerpt|body|content|description", re.I))
            excerpt = excerpt_tag.get_text(strip=True)[:300] if excerpt_tag else ""

            articles.append({
                "source": "tustex",
                "title": title,
                "excerpt": excerpt,
                "link": link,
                "date": date_str,
                "language": detect_language(title + " " + excerpt),
                "scraped_at": datetime.now().isoformat(),
            })

        print(f"[tustex] {len(articles)} articles scraped")
    except Exception as e:
        print(f"[tustex] ERROR: {e}")

    return articles


# ──────────────────────────────────────────────
# SOURCE 2 — Irbe7
# ──────────────────────────────────────────────
def scrape_irbe7() -> List[Dict]:
    url = "https://irbe7.com/actualites/articles"
    articles = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        items = soup.select(".article-card, .news-item, .post-item, article, .actualite-item, .item")
        if not items:
            items = soup.select("a[href*='/actualites/']")

        for item in items[:20]:
            title_tag = item.find(["h2", "h3", "h4", "a"])
            title = title_tag.get_text(strip=True) if title_tag else ""
            if not title or len(title) < 5:
                continue

            link_tag = item.find("a", href=True)
            link = ""
            if link_tag:
                href = link_tag["href"]
                link = href if href.startswith("http") else "https://irbe7.com" + href

            date_tag = item.find(["time", "span", "small"], class_=re.compile(r"date|time|created", re.I))
            date_str = date_tag.get_text(strip=True) if date_tag else datetime.now().strftime("%Y-%m-%d")

            excerpt_tag = item.find(["p", "div"], class_=re.compile(r"excerpt|body|description|content", re.I))
            excerpt = excerpt_tag.get_text(strip=True)[:300] if excerpt_tag else ""

            articles.append({
                "source": "irbe7",
                "title": title,
                "excerpt": excerpt,
                "link": link,
                "date": date_str,
                "language": detect_language(title + " " + excerpt),
                "scraped_at": datetime.now().isoformat(),
            })

        print(f"[irbe7] {len(articles)} articles scraped")
    except Exception as e:
        print(f"[irbe7] ERROR: {e}")

    return articles


# ──────────────────────────────────────────────
# SOURCE 3 — IlBoursa
# ──────────────────────────────────────────────
def scrape_ilboursa() -> List[Dict]:
    url = "https://www.ilboursa.com/marches/actualites_bourse_tunis"
    articles = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        items = soup.select(".news-item, .actu-item, .article, .list-item, tr.actu")
        if not items:
            items = soup.select("table tr")  # ilboursa often uses tables

        for item in items[:20]:
            title_tag = item.find(["a", "h3", "h4", "td"])
            title = title_tag.get_text(strip=True) if title_tag else ""
            if not title or len(title) < 5:
                continue

            link_tag = item.find("a", href=True)
            link = ""
            if link_tag:
                href = link_tag["href"]
                link = href if href.startswith("http") else "https://www.ilboursa.com" + href

            date_tag = item.find(["time", "td", "span"], class_=re.compile(r"date|time|jour", re.I))
            date_str = date_tag.get_text(strip=True) if date_tag else datetime.now().strftime("%Y-%m-%d")

            excerpt_tag = item.find(["p", "div", "td"], class_=re.compile(r"desc|resume|body", re.I))
            excerpt = excerpt_tag.get_text(strip=True)[:300] if excerpt_tag else ""

            articles.append({
                "source": "ilboursa",
                "title": title,
                "excerpt": excerpt,
                "link": link,
                "date": date_str,
                "language": detect_language(title + " " + excerpt),
                "scraped_at": datetime.now().isoformat(),
            })

        print(f"[ilboursa] {len(articles)} articles scraped")
    except Exception as e:
        print(f"[ilboursa] ERROR: {e}")

    return articles


# ──────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────
def detect_language(text: str) -> str:
    """Detect Arabic vs French based on character presence."""
    arabic_chars = len(re.findall(r'[\u0600-\u06FF\u0750-\u077F]', text))
    total_chars = max(len(text.strip()), 1)
    return "ar" if arabic_chars / total_chars > 0.15 else "fr"


def run_all_scrapers() -> List[Dict]:
    print("=" * 50)
    print("Starting Tunisia Market News Scraper")
    print("=" * 50)
    all_articles = []
    for fn in [scrape_tustex, scrape_irbe7, scrape_ilboursa]:
        all_articles.extend(fn())
        time.sleep(1.5)  # polite delay

    # Deduplicate by title
    seen = set()
    unique = []
    for a in all_articles:
        key = a["title"].lower().strip()
        if key not in seen and len(key) > 5:
            seen.add(key)
            unique.append(a)

    print(f"\n✅ Total unique articles: {len(unique)}")
    return unique


if __name__ == "__main__":
    articles = run_all_scrapers()
    out_path = "data/raw_articles.json"
    import os; os.makedirs("data", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(articles, f, ensure_ascii=False, indent=2)
    print(f"Saved to {out_path}")
