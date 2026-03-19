"""
Multilingual Sentiment Analysis — v2
Analyzes full article body (not just headline/excerpt).
Supports French + Arabic.
"""

import re
from typing import Dict, List, Tuple
from collections import defaultdict
from datetime import datetime, timedelta

TODAY = str(datetime.now().date())
YESTERDAY = str(datetime.now().date() - timedelta(days=1))

# ── Lexicons ──────────────────────────────────────────────────────────────────

POSITIVE_FR = [
    "hausse", "haussier", "croissance", "progression", "augmentation",
    "bénéfice", "profit", "dividende", "gain", "rebond", "reprise",
    "record", "performance", "solide", "fort", "excellente", "bon résultat",
    "acquis", "achat", "recommande", "surperformance", "potentiel",
    "favorable", "optimiste", "confiance", "succès", "amélioration",
    "expansion", "investissement", "rentabilité", "positif",
    "accord", "contrat", "partenariat", "fusion", "acquisition",
    "flux positif", "rendement", "excédent", "surplus", "bien orienté",
    "résilience", "dynamisme", "attractif", "porteur", "prometteur",
    "dépassement", "objectif atteint", "relèvement", "upgrade",
]

NEGATIVE_FR = [
    "baisse", "chute", "recul", "perte", "déficit", "déclin", "dégradation",
    "effondrement", "plonge", "rechute", "dévisse", "repli", "retrait",
    "risque", "inquiétude", "incertitude", "crise", "difficultés",
    "pression", "tension", "problème", "mauvais", "négatif", "pessimiste",
    "faible", "insuffisant", "dette", "endettement", "liquidation",
    "correction", "obstacle", "avertissement", "dégringolade", "krach",
    "faillite", "insolvable", "pénalité", "litige", "contentieux",
    "fraude", "irrégularité", "règlement judiciaire", "redressement judiciaire",
    "suspension", "mise sous surveillance", "dépréciation", "provision",
    "impayé", "arriérés", "retard de paiement", "downgrade", "dégradation de note",
]

POSITIVE_AR = [
    "ارتفاع", "نمو", "ربح", "أرباح", "تحسن", "إيجابي", "صعود",
    "ازدهار", "نجاح", "توسع", "عوائد", "فائض", "تقدم", "قوي",
    "مكاسب", "توزيع أرباح", "استثمار", "شراكة", "عقد", "اتفاقية",
    "طفرة", "انتعاش", "تعافي", "فرصة", "متفائل", "واعد", "قياسي",
]

NEGATIVE_AR = [
    "انخفاض", "تراجع", "خسارة", "خسائر", "أزمة", "مخاطر", "ضعيف",
    "تدهور", "هبوط", "ضغط", "توتر", "مشكلة", "ديون", "عجز",
    "تصفية", "إفلاس", "احتيال", "مخالفات", "غرامة", "عقوبة",
    "تحذير", "ركود", "كساد", "سلبي", "تشاؤم", "صعوبات",
]

INTENSIFIERS = {
    "très": 1.5, "fortement": 1.5, "significativement": 1.4,
    "considérablement": 1.4, "légèrement": 0.6, "faiblement": 0.5,
    "record": 1.8, "historique": 1.6, "exceptionnel": 1.7,
    "nettement": 1.4, "sensiblement": 1.3, "largement": 1.4,
    "جداً": 1.5, "بشكل كبير": 1.4, "ملحوظاً": 1.3,
    "تاريخي": 1.6, "استثنائي": 1.7, "قياسي": 1.8,
}

NEGATIONS_FR = ["ne pas", "n'est pas", "aucun", "sans", "ni", "jamais",
                "non", "n'a pas", "ne présente pas", "ne devrait pas"]
NEGATIONS_AR = ["لا ", "لم ", "لن ", "غير ", "بدون ", "ليس ", "لم يكن "]

# ── Company registry ─────────────────────────────────────────────────────────

TUNISIAN_COMPANIES = {
    "BIAT":       ["biat", "banque internationale arabe de tunisie"],
    "STB":        ["stb", "société tunisienne de banque"],
    "BNA":        ["bna", "banque nationale agricole", "البنك الوطني الفلاحي"],
    "ATB":        ["atb", "arab tunisian bank"],
    "BT":         ["banque de tunisie", " bt "],
    "ATTIJARI":   ["attijari", "اتجاري"],
    "AMEN BANK":  ["amen bank", "أمان بنك"],
    "ZITOUNA":    ["zitouna", "الزيتونة"],
    "UIB":        ["uib", "union internationale de banques"],
    "QNB":        ["qnb", "qnb tunisie"],
    "TUNISAIR":   ["tunisair", "تونيسار", "الخطوط التونسية"],
    "SFBT":       ["sfbt", "société de fabrication des boissons"],
    "POULINA":    ["poulina", "بولينا"],
    "MONOPRIX":   ["monoprix", "mnp"],
    "MAGASIN GENERAL": ["magasin général", " mg "],
    "SOTUMAG":    ["sotumag"],
    "STAR":       ["star assurances", "star "],
    "SOMOCER":    ["somocer"],
    "ARTES":      ["artes"],
    "SOTUVER":    ["sotuver"],
    "SERVICOM":   ["servicom"],
    "SAH":        ["sah lilas", " sah "],
    "TPR":        [" tpr "],
    "SITS":       ["sits"],
    "SOTETEL":    ["sotetel"],
    "SIAME":      ["siame"],
    "SPDIT":      ["spdit"],
    "EURO-CYCLES": ["euro-cycles", "euro cycles"],
    "TUNINDEX":   ["tunindex", "tunindex20", "bvmt"],
}


# ── Scoring ───────────────────────────────────────────────────────────────────

def score_text(text: str, language: str) -> float:
    """Score [-1.0, +1.0] based on full article text."""
    text_lower = text.lower()
    pos_words = POSITIVE_AR if language == "ar" else POSITIVE_FR
    neg_words = NEGATIVE_AR if language == "ar" else NEGATIVE_FR
    negations = NEGATIONS_AR if language == "ar" else NEGATIONS_FR

    pos_score = 0.0
    neg_score = 0.0

    def is_negated(word: str) -> bool:
        idx = text_lower.find(word)
        if idx == -1:
            return False
        context = text_lower[max(0, idx - 50):idx]
        return any(neg in context for neg in negations)

    def get_multiplier(word: str) -> float:
        idx = text_lower.find(word)
        window = text_lower[max(0, idx - 40):idx]
        for intens, weight in INTENSIFIERS.items():
            if intens in window:
                return weight
        return 1.0

    for word in pos_words:
        count = text_lower.count(word)
        if count > 0:
            m = get_multiplier(word)
            if is_negated(word):
                neg_score += count * m
            else:
                pos_score += count * m

    for word in neg_words:
        count = text_lower.count(word)
        if count > 0:
            m = get_multiplier(word)
            if is_negated(word):
                pos_score += count * m
            else:
                neg_score += count * m

    total = pos_score + neg_score
    if total == 0:
        return 0.0
    return round(max(-1.0, min(1.0, (pos_score - neg_score) / total)), 3)


def classify_score(score: float) -> str:
    if score >= 0.35:   return "très positif"
    if score >= 0.10:   return "positif"
    if score <= -0.35:  return "très négatif"
    if score <= -0.10:  return "négatif"
    return "neutre"


def extract_companies(text: str) -> List[str]:
    text_lower = text.lower()
    found = []
    for ticker, aliases in TUNISIAN_COMPANIES.items():
        for alias in aliases:
            if alias.lower() in text_lower:
                found.append(ticker)
                break
    return list(set(found))


def analyze_article(article: Dict) -> Dict:
    # Use full_text if available, fall back to title + excerpt
    content = article.get("full_text") or ""
    if not content:
        content = article.get("title", "") + " " + article.get("excerpt", "")
    lang = article.get("language", "fr")
    score = score_text(content, lang)
    companies = extract_companies(content + " " + article.get("title", ""))
    return {
        **article,
        "sentiment_score": score,
        "sentiment_label": classify_score(score),
        "companies_mentioned": companies,
        "text_length": len(content),
    }


# ── Daily aggregation ─────────────────────────────────────────────────────────

def normalize_date(raw: str) -> str:
    """Thin wrapper — same logic as in scraper.py."""
    if not raw:
        return TODAY
    m = re.search(r'(\d{4}-\d{2}-\d{2})', raw)
    if m:
        return m.group(1)
    m = re.search(r'(\d{2})/(\d{2})/(\d{4})', raw)
    if m:
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    if "hier" in raw.lower():
        return YESTERDAY
    return TODAY


def aggregate_daily_scores(analyzed: List[Dict]) -> Dict:
    """
    Returns per-company per-date scores.
    Structure: { "BIAT": { "2026-03-19": { avg_score, articles, ... } } }
    Also adds a special "GENERAL" key for articles with no company match.
    """
    by_company_date = defaultdict(lambda: defaultdict(list))
    for art in analyzed:
        date_str = art.get("date", TODAY)
        companies = art.get("companies_mentioned", [])
        if not companies:
            companies = ["GENERAL"]
        for company in companies:
            by_company_date[company][date_str].append(art)

    result = {}
    for company, dates in by_company_date.items():
        result[company] = {}
        for date, arts in dates.items():
            scores = [a["sentiment_score"] for a in arts]
            avg = round(sum(scores) / len(scores), 3) if scores else 0.0
            result[company][date] = {
                "avg_score": avg,
                "label": classify_score(avg),
                "article_count": len(arts),
                "positive_count": sum(1 for s in scores if s > 0.1),
                "negative_count": sum(1 for s in scores if s < -0.1),
                "neutral_count":  sum(1 for s in scores if -0.1 <= s <= 0.1),
                "articles": [
                    {
                        "title":    a["title"],
                        "source":   a["source"],
                        "link":     a["link"],
                        "score":    a["sentiment_score"],
                        "label":    a["sentiment_label"],
                        "language": a["language"],
                        "date":     a["date"],
                        "text_length": a.get("text_length", 0),
                    }
                    for a in arts
                ],
            }
    return result


def run_sentiment_pipeline(raw_articles: List[Dict]) -> Tuple[List[Dict], Dict]:
    print("\n📊 Running sentiment analysis on full article texts...")
    analyzed = [analyze_article(a) for a in raw_articles]

    full_text_count = sum(1 for a in analyzed if a.get("text_length", 0) > 100)
    print(f"   Articles with full body text: {full_text_count}/{len(analyzed)}")

    aggregated = aggregate_daily_scores(analyzed)
    companies = [k for k in aggregated if k != "GENERAL"]
    print(f"   Companies detected: {companies}")
    return analyzed, aggregated
