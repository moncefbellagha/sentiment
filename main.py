"""
Tunisia Market Bot — Main Runner
Usage: python main.py [--schedule] [--demo]
"""

import json
import os
import sys
import argparse
from datetime import datetime

# Ensure local imports work
sys.path.insert(0, os.path.dirname(__file__))
from scrapers.scraper import run_all_scrapers
from scrapers.sentiment import run_sentiment_pipeline


def run_once(use_demo: bool = False) -> dict:
    """Run the full pipeline once and return results summary."""
    print("\n" + "=" * 60)
    print(f"  Tunisia Market Bot — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    if use_demo:
        print("\n[DEMO MODE] Using sample data instead of live scraping\n")
        raw_articles = get_demo_articles()
    else:
        raw_articles = run_all_scrapers()

    if not raw_articles:
        print("⚠️  No articles scraped. Check your internet connection or try --demo")
        return {}

    # Save raw articles
    os.makedirs("data", exist_ok=True)
    raw_path = "data/raw_articles.json"
    with open(raw_path, "w", encoding="utf-8") as f:
        json.dump(raw_articles, f, ensure_ascii=False, indent=2)

    # Run sentiment analysis
    analyzed, aggregated = run_sentiment_pipeline(raw_articles)

    # Save results
    with open("data/analyzed_articles.json", "w", encoding="utf-8") as f:
        json.dump(analyzed, f, ensure_ascii=False, indent=2)
    with open("data/daily_scores.json", "w", encoding="utf-8") as f:
        json.dump(aggregated, f, ensure_ascii=False, indent=2)

    # Generate dashboard data
    dashboard_data = build_dashboard_data(analyzed, aggregated)
    with open("output/dashboard_data.json", "w", encoding="utf-8") as f:
        json.dump(dashboard_data, f, ensure_ascii=False, indent=2)

    # Print summary
    print_summary(aggregated)
    print(f"\n✅ All data saved. Open dashboard.html to visualize results.")
    return aggregated


def build_dashboard_data(analyzed: list, aggregated: dict) -> dict:
    """Build optimized data structure for the HTML dashboard."""
    os.makedirs("output", exist_ok=True)

    # Top articles by sentiment extremity
    top_positive = sorted(
        [a for a in analyzed if a["sentiment_score"] > 0],
        key=lambda x: x["sentiment_score"], reverse=True
    )[:5]
    top_negative = sorted(
        [a for a in analyzed if a["sentiment_score"] < 0],
        key=lambda x: x["sentiment_score"]
    )[:5]

    # Source distribution
    sources = {}
    for a in analyzed:
        s = a["source"]
        sources[s] = sources.get(s, 0) + 1

    # Language distribution
    langs = {"fr": 0, "ar": 0}
    for a in analyzed:
        lang = a.get("language", "fr")
        langs[lang] = langs.get(lang, 0) + 1

    # Company sentiment summary (latest date per company)
    company_summary = []
    for company, dates in aggregated.items():
        if company == "GENERAL":
            continue
        latest_date = max(dates.keys()) if dates else None
        if latest_date:
            data = dates[latest_date]
            company_summary.append({
                "company": company,
                "date": latest_date,
                "score": data["avg_score"],
                "label": data["label"],
                "count": data["article_count"],
            })

    company_summary.sort(key=lambda x: x["score"], reverse=True)

    return {
        "generated_at": datetime.now().isoformat(),
        "total_articles": len(analyzed),
        "sources": sources,
        "languages": langs,
        "company_summary": company_summary,
        "top_positive": [
            {"title": a["title"], "source": a["source"], "score": a["sentiment_score"],
             "link": a["link"], "language": a.get("language", "fr")}
            for a in top_positive
        ],
        "top_negative": [
            {"title": a["title"], "source": a["source"], "score": a["sentiment_score"],
             "link": a["link"], "language": a.get("language", "fr")}
            for a in top_negative
        ],
        "aggregated": aggregated,
    }


def print_summary(aggregated: dict):
    print("\n" + "─" * 60)
    print("  📈 DAILY SENTIMENT SUMMARY")
    print("─" * 60)
    for company, dates in sorted(aggregated.items()):
        if company == "GENERAL":
            continue
        latest = max(dates.keys())
        d = dates[latest]
        bar = sentiment_bar(d["avg_score"])
        print(f"  {company:<18} {bar}  {d['avg_score']:+.2f}  ({d['article_count']} articles)")
    print("─" * 60)


def sentiment_bar(score: float) -> str:
    filled = int((score + 1) / 2 * 10)
    return "▓" * filled + "░" * (10 - filled)


def get_demo_articles() -> list:
    return [
        {
            "source": "tustex",
            "title": "BIAT enregistre une forte hausse de ses bénéfices nets au premier trimestre",
            "excerpt": "La Banque Internationale Arabe de Tunisie affiche un profit record et distribue des dividendes en hausse.",
            "date": datetime.now().strftime("%Y-%m-%d"),
            "language": "fr", "link": "https://tustex.com",
        },
        {
            "source": "ilboursa",
            "title": "Tunisair en difficulté : les pertes s'accumulent et la dette s'alourdit",
            "excerpt": "La compagnie nationale fait face à une crise de liquidités et des difficultés opérationnelles majeures.",
            "date": datetime.now().strftime("%Y-%m-%d"),
            "language": "fr", "link": "https://ilboursa.com",
        },
        {
            "source": "irbe7",
            "title": "ارتفاع ملحوظ في أسهم بنك الزيتونة بعد نتائج إيجابية",
            "excerpt": "سجّلت أسهم بنك الزيتونة ارتفاعاً قياسياً في البورصة التونسية وسط توقعات بنمو مستدام.",
            "date": datetime.now().strftime("%Y-%m-%d"),
            "language": "ar", "link": "https://irbe7.com",
        },
        {
            "source": "tustex",
            "title": "BNA annonce un partenariat stratégique avec une banque européenne",
            "excerpt": "La Banque Nationale Agricole signe un accord de coopération favorisant l'accès au financement agricole.",
            "date": datetime.now().strftime("%Y-%m-%d"),
            "language": "fr", "link": "https://tustex.com",
        },
        {
            "source": "ilboursa",
            "title": "SFBT : solide performance et reprise de la croissance",
            "excerpt": "La Société de Fabrication des Boissons de Tunisie affiche des résultats en progression.",
            "date": datetime.now().strftime("%Y-%m-%d"),
            "language": "fr", "link": "https://ilboursa.com",
        },
        {
            "source": "irbe7",
            "title": "Attijari Bank يحقق أرباحاً قياسية في الربع الثالث",
            "excerpt": "أعلن البنك عن نمو استثنائي في الإيرادات وتوسع ملحوظ في قاعدة العملاء.",
            "date": datetime.now().strftime("%Y-%m-%d"),
            "language": "ar", "link": "https://irbe7.com",
        },
        {
            "source": "tustex",
            "title": "Poulina Group annonce une expansion régionale et des contrats prometteurs",
            "excerpt": "Le groupe agroalimentaire renforce sa présence en Afrique du Nord avec de nouveaux partenariats.",
            "date": datetime.now().strftime("%Y-%m-%d"),
            "language": "fr", "link": "https://tustex.com",
        },
        {
            "source": "ilboursa",
            "title": "STB : recul des résultats trimestriels face aux tensions du marché",
            "excerpt": "La Société Tunisienne de Banque publie des résultats en baisse et prévoit des mesures correctives.",
            "date": datetime.now().strftime("%Y-%m-%d"),
            "language": "fr", "link": "https://ilboursa.com",
        },
    ]


# ──────────────────────────────────────────────
# Scheduler (optional)
# ──────────────────────────────────────────────
def run_scheduled(interval_hours: int = 6):
    """Run the bot every N hours."""
    try:
        import schedule
        import time
        print(f"⏰ Scheduler started — running every {interval_hours}h")
        schedule.every(interval_hours).hours.do(run_once)
        run_once()  # Run immediately
        while True:
            schedule.run_pending()
            time.sleep(60)
    except ImportError:
        print("Install 'schedule' for scheduling: pip install schedule")
        run_once()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Tunisia Market News Bot")
    parser.add_argument("--schedule", action="store_true", help="Run on schedule every 6h")
    parser.add_argument("--demo", action="store_true", help="Use demo data (no network required)")
    parser.add_argument("--hours", type=int, default=6, help="Schedule interval in hours")
    args = parser.parse_args()

    os.makedirs("output", exist_ok=True)

    if args.schedule:
        run_scheduled(args.hours)
    else:
        run_once(use_demo=args.demo)
