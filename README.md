# 🇹🇳 Tunisia Market Sentiment Bot

Bot de scraping + analyse de sentiment pour la Bourse de Tunis (BVMT).

## Sources scrappées
| Source | URL |
|--------|-----|
| Tustex | https://www.tustex.com/bourse-tunis |
| Irbe7  | https://irbe7.com/actualites/articles |
| IlBoursa | https://www.ilboursa.com/marches/actualites_bourse_tunis |

## Fonctionnalités
- ✅ Scraping de 3 sources tunisiennes
- ✅ Analyse de sentiment FR + AR (lexicon-based)
- ✅ Score agrégé quotidien par entreprise ([-1.0 → +1.0])
- ✅ Détection de 20+ tickers BVMT
- ✅ Intensificateurs, négations, contexte linguistique
- ✅ Dashboard HTML interactif (heatmap, charts, articles)
- ✅ Mode planification automatique (toutes les 6h)

## Installation

```bash
pip install -r requirements.txt
```

## Usage

```bash
# Lancer une fois (scraping réel)
python main.py

# Mode démo (pas de réseau requis)
python main.py --demo

# Mode planifié (toutes les 6h)
python main.py --schedule

# Mode planifié personnalisé (toutes les 2h)
python main.py --schedule --hours 2
```

## Structure des fichiers

```
tunisia-market-bot/
├── main.py                    # Orchestrateur principal
├── requirements.txt
├── dashboard.html             # Dashboard de visualisation
├── scrapers/
│   ├── scraper.py             # Scraping des 3 sources
│   └── sentiment.py           # Analyse FR/AR + agrégation
├── data/
│   ├── raw_articles.json      # Articles bruts
│   ├── analyzed_articles.json # Articles avec scores
│   └── daily_scores.json      # Scores agrégés par entreprise
└── output/
    └── dashboard_data.json    # Données pour le dashboard
```

## Format de sortie — daily_scores.json

```json
{
  "BIAT": {
    "2025-01-15": {
      "avg_score": 0.487,
      "label": "très positif",
      "article_count": 3,
      "positive_count": 2,
      "negative_count": 1,
      "neutral_count": 0,
      "articles": [...]
    }
  }
}
```

## Score de sentiment
| Score | Label |
|-------|-------|
| ≥ +0.35 | Très positif |
| +0.10 à +0.35 | Positif |
| -0.10 à +0.10 | Neutre |
| -0.35 à -0.10 | Négatif |
| ≤ -0.35 | Très négatif |

## Dashboard
Ouvrez `dashboard.html` dans un navigateur après avoir lancé `main.py`.
Les données sont lues depuis `output/dashboard_data.json`.
