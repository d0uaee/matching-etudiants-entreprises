# Pipeline A — Moteur de recommandation

## Vue d'ensemble des étapes

| Étape | Description | Livrable |
|-------|-------------|---------|
| A1 | Environnement et connexion à la base | `recsys/config.py`, `.env` |
| A2 | Exploration des données Kaggle | `docs/donnees.md` |
| A3 | Import et nettoyage des offres | `jobs/import_offers.py` |
| A4 | Référentiel ESCO et métiers | `src/occupations.py` |
| A5 | Extraction des compétences | `src/extract_skills.py` |
| A6 | Embeddings et poids IDF | `src/embeddings.py` |
| A7 | Retrieval B1/B2/B3 + fusion RRF | `src/retrieve.py` |
| A8 | Jeu de test annoté | `data/processed/eval/` |
| A9 | Score S1 (11 critères) | `src/features.py` |
| A10 | MMR, règles métier, explications | `src/recommend.py` |
| A11 | Écarts de compétences | `src/gaps.py` |
| A12 | Script de recalcul planifié | `jobs/recompute_profiles.py` |
| A13 | Évaluation finale | `reports/eval_final.csv` |

## Les 6 systèmes comparés

- **B1** : BM25 sur les mots du titre/description
- **B2** : correspondance de compétences (vecteur IDF)
- **B3** : similarité sémantique (embeddings `all-MiniLM-L6-v2`)
- **FUS** : fusion RRF des trois systèmes de base
- **S1** : score composite à 11 critères (compétences, métier, contrat, niveau, lieu, langue…)
- **S1+MMR** : S1 + diversification par Maximum Marginal Relevance (λ = 0.7)

## Score S1 — critères pondérés

```python
DEFAULT_WEIGHTS = {
    "skill_overlap": 3.0,    # compétences communes
    "semantic_sim":  2.0,    # similarité sémantique
    "occupation":    2.0,    # métier visé
    "contract":      1.5,    # type de contrat
    "level":         1.0,    # niveau requis
    "location":      0.5,    # ville / pays
    "language":      0.5,    # langues
    # ...
}
```

## Lancer le moteur

```bash
cd recsys/

# Recalculer les recommandations de tous les profils
python -m src.recommend run --all

# Recalculer un profil spécifique
python -m src.recommend run --profile 1

# Voir les écarts de compétences d'un profil
python -m src.gaps show P01

# Évaluation finale
python -m src.evaluate run
```

## Recalcul automatique

Le script `jobs/recompute_profiles.py` tourne toutes les 2 minutes (Planificateur de tâches Windows) et recalcule uniquement les profils dont `needs_recompute = 1` a été positionné par le site après une modification.
