"""
Tunisia Market Bot — v2
- Scrapes every 10 minutes automatically
- Articles grouped: TODAY vs LAST 2 DAYS
- Full article body used for sentiment
- Non-financial articles filtered out

Usage:
  python main.py          # start 10-min loop
  python main.py --once   # run once and exit
  python main.py --demo   # demo data, no network
"""

import json
import os
import sys
import argparse
import time
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scrapers.scraper import run_all_scrapers
from scrapers.sentiment import run_sentiment_pipeline, normalize_date

INTERVAL_MINUTES = 10
TODAY     = str(datetime.now().date())
YESTERDAY = str(datetime.now().date() - timedelta(days=1))
DAY_BEFORE = str(datetime.now().date() - timedelta(days=2))

def get_allowed_dates() -> set:
    return {TODAY, YESTERDAY, DAY_BEFORE}

# ── Merge with existing saved data ───────────────────────────────────────────
def merge_with_existing(new_articles: list) -> list:
    existing = []
    path = "data/raw_articles.json"
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                existing = json.load(f)
        except Exception:
            existing = []

    allowed = get_allowed_dates()
    existing = [a for a in existing if a.get("date", "") in allowed]

    seen = {a["title"].lower().strip() for a in existing}
    added = 0
    for a in new_articles:
        key = a["title"].lower().strip()
        if key not in seen and len(key) > 5:
            existing.append(a)
            seen.add(key)
            added += 1

    print(f"   🔄  +{added} new articles | total in window: {len(existing)}")
    return existing

# ── Build dashboard data ─────────────────────────────────────────────────────
def build_dashboard_data(analyzed: list, aggregated: dict) -> dict:
    os.makedirs("output", exist_ok=True)

    # Split today vs older
    today_articles    = [a for a in analyzed if a.get("date") == TODAY]
    older_articles    = [a for a in analyzed if a.get("date") in {YESTERDAY, DAY_BEFORE}]

    def top(arts, positive=True, n=5):
        filtered = [a for a in arts if (a["sentiment_score"] > 0.05 if positive
                                        else a["sentiment_score"] < -0.05)]
        return sorted(filtered,
                      key=lambda x: x["sentiment_score"],
                      reverse=positive)[:n]

    sources = {}
    langs = {"fr": 0, "ar": 0}
    for a in analyzed:
        sources[a["source"]] = sources.get(a["source"], 0) + 1
        langs[a.get("language", "fr")] = langs.get(a.get("language", "fr"), 0) + 1

    # Company summary — today scores
    company_today = []
    for company, dates in aggregated.items():
        if company == "GENERAL":
            continue
        if TODAY in dates:
            d = dates[TODAY]
            company_today.append({
                "company": company,
                "date": TODAY,
                "score": d["avg_score"],
                "label": d["label"],
                "count": d["article_count"],
                "positive_count": d["positive_count"],
                "negative_count": d["negative_count"],
            })
    company_today.sort(key=lambda x: x["score"], reverse=True)

    # Company summary — last 2 days
    company_older = []
    for company, dates in aggregated.items():
        if company == "GENERAL":
            continue
        older_dates = {d: v for d, v in dates.items() if d in {YESTERDAY, DAY_BEFORE}}
        if older_dates:
            all_scores = []
            all_count = 0
            for d_data in older_dates.values():
                all_scores.append(d_data["avg_score"])
                all_count += d_data["article_count"]
            avg = round(sum(all_scores) / len(all_scores), 3)
            from scrapers.sentiment import classify_score
            company_older.append({
                "company": company,
                "score": avg,
                "label": classify_score(avg),
                "count": all_count,
            })
    company_older.sort(key=lambda x: x["score"], reverse=True)

    def article_summary(a):
        return {
            "title":    a["title"],
            "source":   a["source"],
            "score":    a["sentiment_score"],
            "label":    a["sentiment_label"],
            "link":     a["link"],
            "language": a.get("language", "fr"),
            "date":     a.get("date", TODAY),
            "text_length": a.get("text_length", 0),
        }

    return {
        "generated_at":     datetime.now().isoformat(),
        "today":            TODAY,
        "yesterday":        YESTERDAY,
        "total_articles":   len(analyzed),
        "today_count":      len(today_articles),
        "older_count":      len(older_articles),
        "sources":          sources,
        "languages":        langs,
        "company_today":    company_today,
        "company_older":    company_older,
        "top_positive_today":  [article_summary(a) for a in top(today_articles, True)],
        "top_negative_today":  [article_summary(a) for a in top(today_articles, False)],
        "top_positive_older":  [article_summary(a) for a in top(older_articles, True)],
        "top_negative_older":  [article_summary(a) for a in top(older_articles, False)],
        "aggregated":       aggregated,
    }

# ── Console summary ──────────────────────────────────────────────────────────
def print_summary(aggregated: dict):
    def bar(score):
        filled = int((score + 1) / 2 * 10)
        return "▓" * filled + "░" * (10 - filled)

    print("\n" + "─" * 62)
    print("  TODAY")
    print("─" * 62)
    for company, dates in sorted(aggregated.items()):
        if company == "GENERAL" or TODAY not in dates:
            continue
        d = dates[TODAY]
        print(f"  {company:<18} {bar(d['avg_score'])}  "
              f"{d['avg_score']:+.2f}  ({d['article_count']} art.)")

    print("\n" + "─" * 62)
    print("  YESTERDAY / DAY BEFORE")
    print("─" * 62)
    for company, dates in sorted(aggregated.items()):
        if company == "GENERAL":
            continue
        older = {d: v for d, v in dates.items()
                 if d in {YESTERDAY, DAY_BEFORE}}
        if not older:
            continue
        for date, d in sorted(older.items(), reverse=True):
            print(f"  {company:<18} {bar(d['avg_score'])}  "
                  f"{d['avg_score']:+.2f}  ({d['article_count']} art.)  [{date}]")
    print("─" * 62)

# ── Single run ───────────────────────────────────────────────────────────────
def run_once(use_demo: bool = False) -> dict:
    global TODAY, YESTERDAY, DAY_BEFORE
    TODAY      = str(datetime.now().date())
    YESTERDAY  = str(datetime.now().date() - timedelta(days=1))
    DAY_BEFORE = str(datetime.now().date() - timedelta(days=2))

    print("\n" + "═" * 62)
    print(f"  Tunisia Market Bot  —  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  Window: {TODAY} (today) | {YESTERDAY} | {DAY_BEFORE}")
    print("═" * 62)

    if use_demo:
        raw_articles = get_demo_articles()
    else:
        raw_articles = run_all_scrapers()

    if not raw_articles:
        print("⚠️  No articles scraped.")
        return {}

    raw_articles = merge_with_existing(raw_articles)

    os.makedirs("data", exist_ok=True)
    with open("data/raw_articles.json", "w", encoding="utf-8") as f:
        json.dump(raw_articles, f, ensure_ascii=False, indent=2)

    analyzed, aggregated = run_sentiment_pipeline(raw_articles)

    with open("data/analyzed_articles.json", "w", encoding="utf-8") as f:
        json.dump(analyzed, f, ensure_ascii=False, indent=2)
    with open("data/daily_scores.json", "w", encoding="utf-8") as f:
        json.dump(aggregated, f, ensure_ascii=False, indent=2)

    dashboard_data = build_dashboard_data(analyzed, aggregated)
    with open("output/dashboard_data.json", "w", encoding="utf-8") as f:
        json.dump(dashboard_data, f, ensure_ascii=False, indent=2)

    print_summary(aggregated)
    print(f"\n✅ Done. Open dashboard.html to view results.")
    return aggregated

# ── Continuous loop ──────────────────────────────────────────────────────────
def run_loop(use_demo: bool = False):
    run_count = 0
    print(f"\n🚀 Bot started — scraping every {INTERVAL_MINUTES} minutes")
    print(f"   Ctrl+C to stop\n")
    while True:
        run_count += 1
        print(f"\n{'─'*20} Run #{run_count} {'─'*20}")
        try:
            run_once(use_demo=use_demo)
        except KeyboardInterrupt:
            raise
        except Exception as e:
            print(f"⚠️  Run failed: {e}")

        next_run = datetime.now() + timedelta(minutes=INTERVAL_MINUTES)
        print(f"\n   ⏰ Next run at {next_run.strftime('%H:%M:%S')}")
        time.sleep(INTERVAL_MINUTES * 60)

# ── Demo data ────────────────────────────────────────────────────────────────
def get_demo_articles():
    return [
        {
            "source": "tustex", "date": TODAY, "language": "fr",
            "link": "https://www.tustex.com/bourse-tunis",
            "title": "La BIAT lève 250 MD sur le marché obligataire",
            "excerpt": "",
            "full_text": (
                "La Banque Internationale Arabe de Tunisie (BIAT) a annoncé que les souscriptions "
                "à l'Emprunt Obligataire Subordonné BIAT Subordonné 2026Z1, émis pour un montant "
                "de 200 millions de dinars, ont été clôturées le 18 mars 2026 pour le montant maximal "
                "de 250 millions de dinars. La BIAT affiche un bénéfice record et une très forte hausse "
                "de ses dividendes. Les résultats positifs témoignent de l'excellente santé financière "
                "de la banque et de la confiance des investisseurs."
            ),
        },
        {
            "source": "ilboursa", "date": TODAY, "language": "fr",
            "link": "https://www.ilboursa.com/marches/actualites_bourse_tunis",
            "title": "Bourse de Tunis : Le Tunindex reste bien orienté",
            "excerpt": "",
            "full_text": (
                "Le Tunindex a confirmé son rebond mercredi à la Bourse de Tunis. "
                "L'indice de référence se contente toutefois d'une hausse de 0.23% à 15 432.03 points, "
                "dans un volume de 4.6 MD. Les performances restent solides sur l'ensemble des secteurs "
                "avec une progression notable des valeurs bancaires et industrielles."
            ),
        },
        {
            "source": "irbe7_news", "date": TODAY, "language": "fr",
            "link": "https://irbe7.com/actualites/news",
            "title": "Amen Bank émet un emprunt obligataire subordonné de 60 millions de dinars",
            "excerpt": "",
            "full_text": (
                "Amen Bank a annoncé l'émission d'un emprunt obligataire subordonné de 60 millions "
                "de dinars. Cette opération vise à renforcer les fonds propres de la banque et à "
                "financer sa croissance. Le rendement attractif de cet emprunt témoigne de la "
                "confiance du marché envers Amen Bank."
            ),
        },
        {
            "source": "irbe7_articles", "date": TODAY, "language": "fr",
            "link": "https://irbe7.com/actualites/articles",
            "title": "Euro-Cycles : Chiffre d'affaires sous les 100 millions de dinars en 2025",
            "excerpt": "",
            "full_text": (
                "Euro-Cycles a enregistré un chiffre d'affaires en baisse, sous la barre des "
                "100 millions de dinars en 2025. La société fait face à des difficultés liées "
                "à la contraction du marché et à la pression sur les marges. Le recul des ventes "
                "et la hausse des charges ont pesé sur les résultats. Les actionnaires s'inquiètent "
                "de cette dégradation de la performance."
            ),
        },
        {
            "source": "ilboursa", "date": YESTERDAY, "language": "fr",
            "link": "https://www.ilboursa.com/marches/actualites_bourse_tunis",
            "title": "La SITEX placée sous règlement judiciaire pour éviter le naufrage",
            "excerpt": "",
            "full_text": (
                "La SITEX, entreprise textile cotée à la Bourse de Tunis, a été placée sous "
                "règlement judiciaire. La société cumule des pertes importantes et fait face à "
                "une crise de liquidités majeure. La dette s'est alourdie et la situation financière "
                "s'est fortement dégradée ces derniers mois, menaçant la continuité d'exploitation."
            ),
        },
        {
            "source": "irbe7_news", "date": YESTERDAY, "language": "ar",
            "link": "https://irbe7.com/actualites/news",
            "title": "ارتفاع ملحوظ في أسهم بنك الزيتونة بعد نتائج إيجابية",
            "excerpt": "",
            "full_text": (
                "سجّلت أسهم بنك الزيتونة ارتفاعاً قياسياً في البورصة التونسية وسط توقعات "
                "بنمو مستدام وأرباح استثنائية. أعلن البنك عن نتائج إيجابية جداً وتوزيع أرباح "
                "على المساهمين. الأداء المالي القوي يعكس ثقة المستثمرين في البنك."
            ),
        },
    ]

# ── Entry point ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Tunisia Market Bot v2")
    parser.add_argument("--demo", action="store_true",
                        help="Use demo data (no network required)")
    parser.add_argument("--once", action="store_true",
                        help="Run once then exit (no loop)")
    args = parser.parse_args()

    os.makedirs("data",   exist_ok=True)
    os.makedirs("output", exist_ok=True)

    if args.once:
        run_once(use_demo=args.demo)
    else:
        run_loop(use_demo=args.demo)
