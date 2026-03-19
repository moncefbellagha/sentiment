"""
Tunisia Market News Scraper — v2
Sources:
  - https://www.tustex.com/bourse-tunis
  - https://www.ilboursa.com/marches/actualites_bourse_tunis
  - https://irbe7.com/actualites/articles
  - https://irbe7.com/actualites/news

Each article is fetched in full so sentiment is based on real content,
not just the headline. Non-financial articles are filtered out.
"""

import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
import re
import time
from typing import List, Dict, Optional

# ── HTTP config ──────────────────────────────────────────────────────────────
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "fr-FR,fr;q=0.9,ar;q=0.8,en;q=0.7",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}
TIMEOUT = 20
ARTICLE_DELAY = 1.2   # seconds between article fetches (be polite)

# ── Date window ───────────────────────────────────────────────────────────────
def get_allowed_dates() -> set:
    today = datetime.now().date()
    return {
        str(today),
        str(today - timedelta(days=1)),
        str(today - timedelta(days=2)),
    }

TODAY = str(datetime.now().date())
YESTERDAY = str(datetime.now().date() - timedelta(days=1))

# ── Financial relevance keywords ─────────────────────────────────────────────
FINANCE_KEYWORDS_FR = [
    "bourse", "action", "titre", "cours", "cotation", "marché", "tunindex",
    "bvmt", "investisseur", "actionnaire", "dividende", "bénéfice", "résultat",
    "chiffre d'affaires", "émission", "obligation", "emprunt", "capital",
    "opv", "introduction en bourse", "indice", "séance", "transaction",
    "volume", "hausse", "baisse", "rendement", "portefeuille", "sicav",
    "opcvm", "broker", "placement", "financement", "dette", "trésorerie",
    "banque", "assurance", "leasing", "factoring", "crédit",
    # company names that are always finance-relevant
    "biat", "stb", "bna", "atb", "attijari", "amen bank", "zitouna",
    "tunisair", "sfbt", "poulina", "monoprix", "magasin général",
    "sotuver", "servicom", "sah", "sotumag", "star assurances",
    "sits", "sotetel", "siame", "spdit", "qnb", "tunindex20",
]
FINANCE_KEYWORDS_AR = [
    "بورصة", "سهم", "أسهم", "مؤشر", "تداول", "مستثمر", "ربح", "أرباح",
    "عائد", "توزيع", "رأس المال", "إصدار", "سند", "قرض", "بنك",
    "تأمين", "تمويل", "ديون", "خسارة", "نمو", "ارتفاع", "انخفاض",
]

def is_finance_relevant(text: str) -> bool:
    """Return True if the article is about financial markets."""
    text_lower = text.lower()
    for kw in FINANCE_KEYWORDS_FR:
        if kw in text_lower:
            return True
    for kw in FINANCE_KEYWORDS_AR:
        if kw in text:
            return True
    return False

# ── Language detection ────────────────────────────────────────────────────────
def detect_language(text: str) -> str:
    arabic = len(re.findall(r'[\u0600-\u06FF]', text))
    return "ar" if arabic / max(len(text), 1) > 0.12 else "fr"

# ── Date normalization ────────────────────────────────────────────────────────
MONTHS_FR = {
    "janvier": "01", "février": "02", "mars": "03", "avril": "04",
    "mai": "05", "juin": "06", "juillet": "07", "août": "08",
    "septembre": "09", "octobre": "10", "novembre": "11", "décembre": "12",
}
MONTHS_AR = {
    "يناير": "01", "فبراير": "02", "مارس": "03", "أبريل": "04",
    "مايو": "05", "يونيو": "06", "يوليو": "07", "أغسطس": "08",
    "سبتمبر": "09", "أكتوبر": "10", "نوفمبر": "11", "ديسمبر": "12",
}

def normalize_date(raw: str) -> str:
    if not raw:
        return TODAY
    raw = raw.strip()
    # Already ISO
    m = re.search(r'(\d{4}-\d{2}-\d{2})', raw)
    if m:
        return m.group(1)
    # DD/MM/YYYY (ilboursa format e.g. "19/03/2026 11:08")
    m = re.search(r'(\d{2})/(\d{2})/(\d{4})', raw)
    if m:
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    # "Hier" / "Yesterday"
    if "hier" in raw.lower() or "yesterday" in raw.lower():
        return YESTERDAY
    # "Aujourd'hui" / "Today"
    if "aujourd" in raw.lower() or "today" in raw.lower():
        return TODAY
    # "X mars" / "X janvier" etc — assume current year
    for month_fr, num in MONTHS_FR.items():
        m = re.search(rf'(\d{{1,2}})\s+{month_fr}(?:\s+(\d{{4}}))?', raw.lower())
        if m:
            year = m.group(2) or str(datetime.now().year)
            return f"{year}-{num}-{m.group(1).zfill(2)}"
    for month_ar, num in MONTHS_AR.items():
        m = re.search(rf'(\d{{1,2}})\s+{month_ar}(?:\s+(\d{{4}}))?', raw)
        if m:
            year = m.group(2) or str(datetime.now().year)
            return f"{year}-{num}-{m.group(1).zfill(2)}"
    # "X jours" ago
    m = re.search(r'(\d+)\s*jour', raw.lower())
    if m:
        d = datetime.now().date() - timedelta(days=int(m.group(1)))
        return str(d)
    return TODAY

# ── Full article fetcher ──────────────────────────────────────────────────────
def fetch_article_body(url: str, source: str) -> str:
    """
    Fetch the actual article page and extract the main text body.
    Returns the clean article text (up to 2000 chars for sentiment analysis).
    """
    if not url or not url.startswith("http"):
        return ""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # Remove noise: nav, header, footer, sidebar, ads
        for tag in soup.select("nav, header, footer, aside, script, style, "
                               ".sidebar, .widget, .advertisement, .pub, "
                               ".related, .comments, .share, .social, "
                               "[class*='menu'], [class*='nav'], [id*='sidebar']"):
            tag.decompose()

        body_text = ""

        if source == "tustex":
            # Tustex: article body is in .field--name-body or .node__content
            for sel in [".field--name-body", ".node__content .field",
                        "article .field", ".view-content"]:
                el = soup.select_one(sel)
                if el:
                    body_text = el.get_text(" ", strip=True)
                    break

        elif source == "ilboursa":
            # IlBoursa: article in .article-content, .entry-content, or main p tags
            for sel in [".article-content", ".entry-content", ".post-content",
                        "article", ".content-article"]:
                el = soup.select_one(sel)
                if el:
                    body_text = el.get_text(" ", strip=True)
                    break
            if not body_text:
                # fallback: collect all <p> inside main content area
                paragraphs = soup.select("main p, #content p, .container p")
                body_text = " ".join(p.get_text(strip=True) for p in paragraphs[:10])

        elif source in ("irbe7_articles", "irbe7_news"):
            # Irbe7: article body typically in .article-body, .post-body, or <article>
            for sel in [".article-body", ".post-body", ".content-body",
                        "article .body", "article p", ".description"]:
                els = soup.select(sel)
                if els:
                    body_text = " ".join(e.get_text(strip=True) for e in els[:8])
                    break
            if not body_text:
                article_tag = soup.find("article")
                if article_tag:
                    body_text = article_tag.get_text(" ", strip=True)

        # Generic fallback
        if not body_text:
            # Try to grab the densest text block
            candidates = soup.select("article, main, .content, #content, .post, .entry")
            if candidates:
                body_text = max(candidates, key=lambda x: len(x.get_text())).get_text(" ", strip=True)

        # Clean up whitespace
        body_text = re.sub(r'\s+', ' ', body_text).strip()
        return body_text[:2500]

    except Exception as e:
        print(f"      ↳ Could not fetch article body ({url[:60]}): {e}")
        return ""


# ══════════════════════════════════════════════════════════════════════════════
# SOURCE 1 — Tustex  (www.tustex.com/bourse-tunis)
# Screenshot shows: cards with image + bold title + date + excerpt + "Lire la suite"
# The news section is labeled "ACTUALITÉS BOURSIÈRES"
# ══════════════════════════════════════════════════════════════════════════════
def scrape_tustex() -> List[Dict]:
    url = "https://www.tustex.com/bourse-tunis"
    articles = []
    allowed = get_allowed_dates()
    print(f"\n[tustex] Fetching {url}")
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # The "ACTUALITÉS BOURSIÈRES" block — find the section header then its items
        # Tustex uses Drupal-style markup: .view-actualites or .view-bourse
        items = soup.select(".views-row, .node--type-article, .article-teaser")

        # Fallback: find all "Lire la suite" links and walk up
        if not items:
            lire_links = soup.find_all("a", string=re.compile(r"lire la suite", re.I))
            items = [lnk.find_parent(["article", "div", "li"]) for lnk in lire_links if lnk.find_parent(["article", "div"])]
            items = [i for i in items if i]

        # Second fallback: any article block with a date
        if not items:
            items = soup.select("article, .card, .news-item")

        print(f"         Found {len(items)} candidate blocks")

        for item in items[:25]:
            # Title
            title_tag = item.find(["h2", "h3", "h4", "h5"])
            if not title_tag:
                title_tag = item.find("a", class_=re.compile(r"title|headline", re.I))
            title = title_tag.get_text(strip=True) if title_tag else ""
            if len(title) < 8:
                continue

            # Link
            link_tag = item.find("a", href=True)
            link = ""
            if link_tag:
                href = link_tag["href"]
                link = href if href.startswith("http") else "https://www.tustex.com" + href

            # Date — tustex shows "Publié le: DD/MM/YYYY - HH:MM"
            date_tag = item.find(string=re.compile(r"publié|date|posted", re.I))
            if not date_tag:
                date_tag = item.find(["time", "span", "div"],
                                     class_=re.compile(r"date|time|post", re.I))
            raw_date = date_tag.strip() if isinstance(date_tag, str) else (
                date_tag.get("datetime") or date_tag.get_text(strip=True)
                if date_tag else "")
            date_str = normalize_date(raw_date)

            if date_str not in allowed:
                continue

            # Excerpt from listing page
            excerpt_tag = item.find(["p", "div"],
                                    class_=re.compile(r"summary|excerpt|body|teaser|desc", re.I))
            excerpt = excerpt_tag.get_text(strip=True)[:400] if excerpt_tag else ""

            articles.append({
                "source": "tustex",
                "title": title,
                "excerpt": excerpt,
                "link": link,
                "date": date_str,
                "full_text": "",
                "language": detect_language(title + " " + excerpt),
                "scraped_at": datetime.now().isoformat(),
            })

        # Fetch full article bodies
        print(f"         Fetching full text for {len(articles)} articles...")
        for art in articles:
            if art["link"]:
                art["full_text"] = fetch_article_body(art["link"], "tustex")
                time.sleep(ARTICLE_DELAY)

        # Filter non-financial articles
        before = len(articles)
        articles = [a for a in articles
                    if is_finance_relevant(a["title"] + " " + a["full_text"])]
        print(f"[tustex] ✅ {len(articles)} financial articles "
              f"(filtered {before - len(articles)} non-financial)")

    except Exception as e:
        print(f"[tustex] ERROR: {e}")

    return articles


# ══════════════════════════════════════════════════════════════════════════════
# SOURCE 2 — IlBoursa  (www.ilboursa.com/marches/actualites_bourse_tunis)
# Screenshot shows: table rows with red timestamp "DD/MM/YYYY HH:MM" + title link
# Very clean structure — each row is a <tr> or <div> with date + link
# ══════════════════════════════════════════════════════════════════════════════
def scrape_ilboursa() -> List[Dict]:
    url = "https://www.ilboursa.com/marches/actualites_bourse_tunis"
    articles = []
    allowed = get_allowed_dates()
    print(f"\n[ilboursa] Fetching {url}")
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # IlBoursa uses a table or list — each row has:
        # [red date "19/03/2026 11:08"] [article title as link]
        rows = soup.select("table tr, .actu-list li, .news-list li")

        if not rows:
            # The date is in a red <span> or <td> with the timestamp pattern
            # Try finding all elements that contain a date pattern
            date_pattern = re.compile(r'\d{2}/\d{2}/\d{4}')
            rows = []
            for el in soup.find_all(["tr", "li", "div"]):
                if date_pattern.search(el.get_text()):
                    rows.append(el)

        print(f"         Found {len(rows)} candidate rows")

        for row in rows[:30]:
            text = row.get_text(" ", strip=True)

            # Extract date from the red timestamp
            date_match = re.search(r'(\d{2}/\d{2}/\d{4})', text)
            if not date_match:
                continue
            date_str = normalize_date(date_match.group(1))
            if date_str not in allowed:
                continue

            # Title = the link text
            link_tag = row.find("a", href=True)
            if not link_tag:
                continue
            title = link_tag.get_text(strip=True)
            if len(title) < 8:
                continue

            href = link_tag["href"]
            link = href if href.startswith("http") else "https://www.ilboursa.com" + href

            articles.append({
                "source": "ilboursa",
                "title": title,
                "excerpt": "",
                "link": link,
                "date": date_str,
                "full_text": "",
                "language": detect_language(title),
                "scraped_at": datetime.now().isoformat(),
            })

        # Deduplicate by title
        seen = set()
        unique = []
        for a in articles:
            k = a["title"].lower().strip()
            if k not in seen:
                seen.add(k)
                unique.append(a)
        articles = unique

        # Fetch full article bodies
        print(f"         Fetching full text for {len(articles)} articles...")
        for art in articles:
            if art["link"]:
                art["full_text"] = fetch_article_body(art["link"], "ilboursa")
                # Re-detect language from full text
                art["language"] = detect_language(art["title"] + " " + art["full_text"])
                time.sleep(ARTICLE_DELAY)

        # Filter non-financial
        before = len(articles)
        articles = [a for a in articles
                    if is_finance_relevant(a["title"] + " " + art.get("full_text", ""))
                    or is_finance_relevant(a["title"])]  # IlBoursa is mostly financial anyway
        print(f"[ilboursa] ✅ {len(articles)} financial articles "
              f"(filtered {before - len(articles)} non-financial)")

    except Exception as e:
        print(f"[ilboursa] ERROR: {e}")

    return articles


# ══════════════════════════════════════════════════════════════════════════════
# SOURCE 3a — Irbe7 Articles  (irbe7.com/actualites/articles)
# Screenshot shows: card grid — image + bold title + category tag
# Category is "Analyse Boursière (BVMT)" — already pre-filtered
# ══════════════════════════════════════════════════════════════════════════════
def scrape_irbe7_articles() -> List[Dict]:
    url = "https://irbe7.com/actualites/articles"
    articles = []
    allowed = get_allowed_dates()
    print(f"\n[irbe7/articles] Fetching {url}")
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # Card grid — each card has an image, title, category
        # Irbe7 is a React/Next.js app, so markup may be minimal
        items = soup.select(".article-card, .card, [class*='article'], [class*='card']")

        if not items:
            # Try finding linked blocks with images
            items = []
            for a_tag in soup.find_all("a", href=re.compile(r'/actualites/')):
                parent = a_tag.find_parent(["div", "article", "li"])
                if parent and parent not in items:
                    items.append(parent)

        if not items:
            # Last resort: all links inside the main content area
            main = soup.select_one("main, #__next, .content, body")
            if main:
                items = main.find_all("a", href=re.compile(r'/actualites/'))

        print(f"         Found {len(items)} candidate blocks")

        for item in items[:20]:
            # If item is an <a> tag itself
            if item.name == "a":
                title = item.get_text(strip=True)
                href = item["href"]
            else:
                title_tag = item.find(["h2", "h3", "h4", "p",
                                       "span"], class_=re.compile(r"title|heading|name", re.I))
                if not title_tag:
                    title_tag = item.find(["h2", "h3", "h4"])
                title = title_tag.get_text(strip=True) if title_tag else ""
                link_tag = item.find("a", href=True)
                href = link_tag["href"] if link_tag else ""

            if len(title) < 8:
                continue

            link = href if href.startswith("http") else "https://irbe7.com" + href

            # Date — may not be on listing page, default to today
            date_tag = item.find(["time", "span"], class_=re.compile(r"date|time", re.I))
            raw_date = date_tag.get_text(strip=True) if date_tag else TODAY
            date_str = normalize_date(raw_date)

            # For irbe7 articles with no date shown, we'll check after fetching body
            articles.append({
                "source": "irbe7_articles",
                "title": title,
                "excerpt": "",
                "link": link,
                "date": date_str,
                "full_text": "",
                "language": detect_language(title),
                "scraped_at": datetime.now().isoformat(),
            })

        # Fetch full bodies + extract real date from article page
        print(f"         Fetching full text for {len(articles)} articles...")
        valid = []
        for art in articles:
            if not art["link"]:
                continue
            full = fetch_article_body(art["link"], "irbe7_articles")
            art["full_text"] = full
            art["language"] = detect_language(art["title"] + " " + full)

            # Try to extract date from article page
            try:
                resp2 = requests.get(art["link"], headers=HEADERS, timeout=TIMEOUT)
                s2 = BeautifulSoup(resp2.text, "html.parser")
                date_el = s2.find(["time", "span", "div", "p"],
                                  class_=re.compile(r"date|published|created", re.I))
                if date_el:
                    d = normalize_date(date_el.get("datetime") or date_el.get_text())
                    if d in allowed:
                        art["date"] = d
                        valid.append(art)
                    # else: article is old, skip
                else:
                    # Can't confirm date, include if title is fresh-looking
                    if art["date"] in allowed:
                        valid.append(art)
            except Exception:
                if art["date"] in allowed:
                    valid.append(art)

            time.sleep(ARTICLE_DELAY)

        articles = valid

        # Filter non-financial
        before = len(articles)
        articles = [a for a in articles
                    if is_finance_relevant(a["title"] + " " + a["full_text"])]
        print(f"[irbe7/articles] ✅ {len(articles)} financial articles "
              f"(filtered {before - len(articles)} non-financial)")

    except Exception as e:
        print(f"[irbe7/articles] ERROR: {e}")

    return articles


# ══════════════════════════════════════════════════════════════════════════════
# SOURCE 3b — Irbe7 News  (irbe7.com/actualites/news)
# Screenshot shows: simple list — title + date on right ("Hier", "16 mars"...)
# Very clean, like a Bloomberg terminal feed
# ══════════════════════════════════════════════════════════════════════════════
def scrape_irbe7_news() -> List[Dict]:
    url = "https://irbe7.com/actualites/news"
    articles = []
    allowed = get_allowed_dates()
    print(f"\n[irbe7/news] Fetching {url}")
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # List items — each row has a title link + date on right
        # "Hier", "16 mars", etc.
        items = soup.select("li, .news-row, .list-item, tr")

        if not items:
            # Find elements containing date-like text ("Hier", "mars", etc.)
            date_re = re.compile(r'hier|aujourd|mars|avril|mai|juin|janvier|'
                                 r'février|juillet|août|septembre|octobre|novembre|décembre',
                                 re.I)
            items = [el.find_parent(["li", "tr", "div"])
                     for el in soup.find_all(string=date_re)
                     if el.find_parent(["li", "tr", "div"])]
            items = list({id(i): i for i in items if i}.values())

        print(f"         Found {len(items)} candidate rows")

        for item in items[:30]:
            link_tag = item.find("a", href=True)
            if not link_tag:
                continue
            title = link_tag.get_text(strip=True)
            if len(title) < 8:
                continue

            href = link_tag["href"]
            link = href if href.startswith("http") else "https://irbe7.com" + href

            # Date is a sibling text node or span
            date_text = ""
            for sibling in item.strings:
                s = sibling.strip()
                if s and s != title and len(s) < 30:
                    date_text = s
                    break
            date_str = normalize_date(date_text) if date_text else TODAY

            if date_str not in allowed:
                continue

            articles.append({
                "source": "irbe7_news",
                "title": title,
                "excerpt": "",
                "link": link,
                "date": date_str,
                "full_text": "",
                "language": detect_language(title),
                "scraped_at": datetime.now().isoformat(),
            })

        # Fetch full bodies
        print(f"         Fetching full text for {len(articles)} articles...")
        for art in articles:
            if art["link"]:
                art["full_text"] = fetch_article_body(art["link"], "irbe7_news")
                art["language"] = detect_language(art["title"] + " " + art["full_text"])
                time.sleep(ARTICLE_DELAY)

        # Filter non-financial
        before = len(articles)
        articles = [a for a in articles
                    if is_finance_relevant(a["title"] + " " + a["full_text"])]
        print(f"[irbe7/news] ✅ {len(articles)} financial articles "
              f"(filtered {before - len(articles)} non-financial)")

    except Exception as e:
        print(f"[irbe7/news] ERROR: {e}")

    return articles


# ══════════════════════════════════════════════════════════════════════════════
# Master runner
# ══════════════════════════════════════════════════════════════════════════════
def run_all_scrapers() -> List[Dict]:
    print("\n" + "═" * 60)
    print("  Tunisia Market Scraper — starting all sources")
    print("═" * 60)

    all_articles = []
    for fn in [scrape_tustex, scrape_ilboursa,
               scrape_irbe7_articles, scrape_irbe7_news]:
        all_articles.extend(fn())
        time.sleep(2)

    # Global deduplication by title
    seen = set()
    unique = []
    for a in all_articles:
        key = a["title"].lower().strip()
        if key not in seen and len(key) > 5:
            seen.add(key)
            unique.append(a)

    # Sort by date descending
    unique.sort(key=lambda x: x["date"], reverse=True)

    today_count = sum(1 for a in unique if a["date"] == TODAY)
    older_count = len(unique) - today_count
    print(f"\n✅ Total unique financial articles: {len(unique)}")
    print(f"   Today: {today_count} | Last 2 days: {older_count}")
    return unique
