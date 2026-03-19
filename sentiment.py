"""
Multilingual Sentiment Analysis for Tunisian Financial News
Supports: French + Arabic
"""

import re
import json
from typing import Dict, List, Tuple
from collections import defaultdict
from datetime import datetime

# ──────────────────────────────────────────────
# LEXICONS — Financial sentiment keywords
# ──────────────────────────────────────────────

POSITIVE_FR = [
    # Growth & performance
    "hausse", "haussier", "croissance", "progression", "augmentation",
    "bénéfice", "profit", "dividende", "gain", "rebond", "reprise",
    "record", "performance", "solide", "fort", "excellente", "bon résultat",
    # Markets
    "acquis", "achat", "recommande", "surperformance", "potentiel",
    "favorable", "optimiste", "confiance", "succès", "amélioration",
    "expansion", "investissement", "rentabilité", "positif", "progression",
    "accord", "contrat", "partenariat", "fusion", "acquisition",
    # Financials
    "bénéfice net", "chiffre d'affaires en hausse", "résultat positif",
    "flux positif", "rendement", "excédent", "surplus",
]

NEGATIVE_FR = [
    # Losses
    "baisse", "chute", "recul", "perte", "déficit", "déclin", "dégradation",
    "effondrement", "plonge", "rechute", "dévisse", "repli", "retrait",
    # Risks
    "risque", "inquiétude", "incertitude", "crise", "difficultés",
    "pression", "tension", "problème", "mauvais", "négatif", "pessimiste",
    "faible", "insuffisant", "dette", "endettement", "liquidation",
    # Market
    "vente", "correction", "résistance", "obstacle", "avertissement",
    "dégringolade", "krach", "faillite", "insolvable", "pénalité",
    "litige", "contentieux", "fraude", "irrégularité",
]

POSITIVE_AR = [
    # ارتفاع، نمو، ربح، أداء إيجابي
    "ارتفاع", "نمو", "ربح", "أرباح", "تحسن", "إيجابي", "صعود",
    "ازدهار", "نجاح", "توسع", "عوائد", "فائض", "تقدم", "قوي",
    "مكاسب", "توزيع أرباح", "استثمار", "شراكة", "عقد", "اتفاقية",
    "طفرة", "انتعاش", "تعافي", "فرصة", "متفائل", "واعد",
]

NEGATIVE_AR = [
    # انخفاض، خسارة، أزمة، مخاطر
    "انخفاض", "تراجع", "خسارة", "خسائر", "أزمة", "مخاطر", "ضعيف",
    "تدهور", "هبوط", "ضغط", "توتر", "مشكلة", "ديون", "عجز",
    "تصفية", "إفلاس", "احتيال", "مخالفات", "غرامة", "عقوبة",
    "تحذير", "ركود", "كساد", "سلبي", "تشاؤم", "صعوبات",
]

# Intensifiers
INTENSIFIERS_FR = {
    "très": 1.5, "fortement": 1.5, "significativement": 1.4,
    "considérablement": 1.4, "légèrement": 0.6, "faiblement": 0.5,
    "record": 1.8, "historique": 1.6, "exceptionnel": 1.7,
}

INTENSIFIERS_AR = {
    "جداً": 1.5, "بشكل كبير": 1.4, "ملحوظاً": 1.3,
    "تاريخي": 1.6, "استثنائي": 1.7, "قياسي": 1.8,
}

NEGATIONS_FR = ["ne pas", "n'est pas", "aucun", "sans", "ni", "jamais", "non"]
NEGATIONS_AR = ["لا ", "لم ", "لن ", "غير ", "بدون ", "ليس "]


# ──────────────────────────────────────────────
# Tunisian companies / tickers (BVMT)
# ──────────────────────────────────────────────
TUNISIAN_COMPANIES = {
    "BIAT": ["biat", "banque internationale arabe de tunisie", "بنك", "البنك الدولي"],
    "STB": ["stb", "société tunisienne de banque", "البنك التونسي"],
    "BNA": ["bna", "banque nationale agricole", "البنك الوطني الفلاحي"],
    "ATB": ["atb", "arab tunisian bank", "البنك العربي التونسي"],
    "BT": ["banque de tunisie", "bt ", " bt,"],
    "ATTIJARI": ["attijari", "اتجاري"],
    "TUNISAIR": ["tunisair", "تونيسار", "الخطوط التونسية"],
    "SFBT": ["sfbt", "société de fabrication des boissons", "مشروبات"],
    "SOTUMAG": ["sotumag"],
    "STAR": ["star assurances", "star ", "التأمين"],
    "ZITOUNA": ["zitouna", "الزيتونة"],
    "UIB": ["uib", "union internationale de banques"],
    "AMEN BANK": ["amen bank", "أمان"],
    "POULINA": ["poulina", "بولينا"],
    "MAGASIN GENERAL": ["magasin général", "mg "],
    "MONOPRIX": ["monoprix"],
    "SOMOCER": ["somocer"],
    "ARTES": ["artes"],
    "GIF": ["gif filter", "gif"],
    "SOTUVER": ["sotuver"],
    "SERVICOM": ["servicom"],
    "SAH": ["sah lilas", "sah"],
    "TPR": ["tpr"],
    "CIL": ["cil"],
    "ICF": ["icf"],
}


# ──────────────────────────────────────────────
# Scoring engine
# ──────────────────────────────────────────────
def score_text(text: str, language: str) -> float:
    """
    Returns a sentiment score in [-1.0, +1.0]:
     +1.0 = very positive
      0.0 = neutral
     -1.0 = very negative
    """
    text_lower = text.lower()
    pos_words = POSITIVE_AR if language == "ar" else POSITIVE_FR
    neg_words = NEGATIVE_AR if language == "ar" else NEGATIVE_FR
    intensifiers = INTENSIFIERS_AR if language == "ar" else INTENSIFIERS_FR
    negations = NEGATIONS_AR if language == "ar" else NEGATIONS_FR

    pos_score = 0.0
    neg_score = 0.0

    # Check negation context (simple window approach)
    def is_negated(word: str, window: int = 4) -> bool:
        idx = text_lower.find(word)
        if idx == -1:
            return False
        context = text_lower[max(0, idx - 40):idx]
        return any(neg in context for neg in negations)

    # Positive keywords
    for word in pos_words:
        count = text_lower.count(word)
        if count > 0:
            multiplier = 1.0
            # Apply intensifiers
            for intens, weight in intensifiers.items():
                if intens in text_lower[max(0, text_lower.find(word) - 30):text_lower.find(word)]:
                    multiplier = weight
                    break
            if is_negated(word):
                neg_score += count * multiplier  # negated positive = negative
            else:
                pos_score += count * multiplier

    # Negative keywords
    for word in neg_words:
        count = text_lower.count(word)
        if count > 0:
            multiplier = 1.0
            for intens, weight in intensifiers.items():
                if intens in text_lower[max(0, text_lower.find(word) - 30):text_lower.find(word)]:
                    multiplier = weight
                    break
            if is_negated(word):
                pos_score += count * multiplier  # negated negative = positive
            else:
                neg_score += count * multiplier

    total = pos_score + neg_score
    if total == 0:
        return 0.0

    raw = (pos_score - neg_score) / total
    # Normalize to [-1, 1] with sigmoid-like smoothing
    return round(max(-1.0, min(1.0, raw)), 3)


def classify_score(score: float) -> str:
    if score >= 0.35:
        return "très positif"
    elif score >= 0.1:
        return "positif"
    elif score <= -0.35:
        return "très négatif"
    elif score <= -0.1:
        return "négatif"
    else:
        return "neutre"


def extract_companies(text: str) -> List[str]:
    """Extract mentioned company tickers from text."""
    text_lower = text.lower()
    found = []
    for ticker, aliases in TUNISIAN_COMPANIES.items():
        for alias in aliases:
            if alias.lower() in text_lower:
                found.append(ticker)
                break
    return list(set(found))


def analyze_article(article: Dict) -> Dict:
    """Add sentiment score + company extraction to a single article."""
    full_text = f"{article.get('title', '')} {article.get('excerpt', '')}"
    lang = article.get("language", "fr")
    score = score_text(full_text, lang)
    companies = extract_companies(full_text)

    return {
        **article,
        "sentiment_score": score,
        "sentiment_label": classify_score(score),
        "companies_mentioned": companies,
    }


# ──────────────────────────────────────────────
# Daily aggregation
# ──────────────────────────────────────────────
def aggregate_daily_scores(analyzed_articles: List[Dict]) -> Dict:
    """
    Returns per-company daily sentiment scores.
    Structure: { "BIAT": { "2025-01-15": { score, count, articles[] } } }
    """
    # Group articles by date
    by_company_date = defaultdict(lambda: defaultdict(list))

    for art in analyzed_articles:
        # Normalize date
        raw_date = art.get("date", "")
        date_str = normalize_date(raw_date)
        companies = art.get("companies_mentioned", [])

        if not companies:
            companies = ["GENERAL"]  # unattributed articles go to general market

        for company in companies:
            by_company_date[company][date_str].append(art)

    # Compute aggregated scores
    result = {}
    for company, dates in by_company_date.items():
        result[company] = {}
        for date, articles in dates.items():
            scores = [a["sentiment_score"] for a in articles]
            avg_score = round(sum(scores) / len(scores), 3) if scores else 0.0
            result[company][date] = {
                "avg_score": avg_score,
                "label": classify_score(avg_score),
                "article_count": len(articles),
                "positive_count": sum(1 for s in scores if s > 0.1),
                "negative_count": sum(1 for s in scores if s < -0.1),
                "neutral_count": sum(1 for s in scores if -0.1 <= s <= 0.1),
                "articles": [
                    {
                        "title": a["title"],
                        "source": a["source"],
                        "link": a["link"],
                        "score": a["sentiment_score"],
                        "label": a["sentiment_label"],
                        "language": a["language"],
                    }
                    for a in articles
                ],
            }

    return result


def normalize_date(raw: str) -> str:
    """Try to extract YYYY-MM-DD from various date formats."""
    # Already ISO
    m = re.search(r"(\d{4}-\d{2}-\d{2})", raw)
    if m:
        return m.group(1)
    # DD/MM/YYYY
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", raw)
    if m:
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    # French: 15 janvier 2025
    MONTHS_FR = {
        "janvier": "01", "février": "02", "mars": "03", "avril": "04",
        "mai": "05", "juin": "06", "juillet": "07", "août": "08",
        "septembre": "09", "octobre": "10", "novembre": "11", "décembre": "12",
    }
    for month_fr, num in MONTHS_FR.items():
        m = re.search(rf"(\d{{1,2}})\s+{month_fr}\s+(\d{{4}})", raw.lower())
        if m:
            return f"{m.group(2)}-{num}-{m.group(1).zfill(2)}"
    # Arabic months
    MONTHS_AR = {
        "يناير": "01", "فبراير": "02", "مارس": "03", "أبريل": "04",
        "مايو": "05", "يونيو": "06", "يوليو": "07", "أغسطس": "08",
        "سبتمبر": "09", "أكتوبر": "10", "نوفمبر": "11", "ديسمبر": "12",
    }
    for month_ar, num in MONTHS_AR.items():
        m = re.search(rf"(\d{{1,2}})\s+{month_ar}\s+(\d{{4}})", raw)
        if m:
            return f"{m.group(2)}-{num}-{m.group(1).zfill(2)}"

    return datetime.now().strftime("%Y-%m-%d")


# ──────────────────────────────────────────────
# Pipeline entry point
# ──────────────────────────────────────────────
def run_sentiment_pipeline(raw_articles: List[Dict]) -> Tuple[List[Dict], Dict]:
    print("\n📊 Running sentiment analysis...")
    analyzed = [analyze_article(a) for a in raw_articles]
    print(f"   Analyzed {len(analyzed)} articles")

    aggregated = aggregate_daily_scores(analyzed)
    print(f"   Companies detected: {list(aggregated.keys())}")
    return analyzed, aggregated


if __name__ == "__main__":
    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

    # Load raw articles if available
    data_path = "data/raw_articles.json"
    if os.path.exists(data_path):
        with open(data_path, encoding="utf-8") as f:
            raw = json.load(f)
    else:
        # Demo data
        raw = [
            {
                "source": "tustex", "title": "BIAT enregistre une forte hausse de ses bénéfices au T1",
                "excerpt": "La banque affiche un profit record...",
                "date": "2025-01-15", "language": "fr", "link": "#",
            },
            {
                "source": "ilboursa", "title": "Tunisair en difficulté, les pertes s'accumulent",
                "excerpt": "La compagnie aérienne fait face à une crise majeure...",
                "date": "2025-01-15", "language": "fr", "link": "#",
            },
            {
                "source": "irbe7", "title": "ارتفاع أسهم بنك الزيتونة في بورصة تونس",
                "excerpt": "شهدت أسهم البنك ارتفاعاً ملحوظاً اليوم...",
                "date": "2025-01-15", "language": "ar", "link": "#",
            },
        ]

    analyzed, aggregated = run_sentiment_pipeline(raw)

    os.makedirs("data", exist_ok=True)
    with open("data/analyzed_articles.json", "w", encoding="utf-8") as f:
        json.dump(analyzed, f, ensure_ascii=False, indent=2)
    with open("data/daily_scores.json", "w", encoding="utf-8") as f:
        json.dump(aggregated, f, ensure_ascii=False, indent=2)

    print("\n✅ Results saved to data/")
