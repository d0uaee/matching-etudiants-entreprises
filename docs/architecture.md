# Architecture générale

## Vue d'ensemble

Le projet est découpé en **deux chaînes indépendantes** qui ne communiquent jamais directement : toute coordination passe par la base MySQL.

```
┌─────────────────────────────┐     ┌─────────────────────────────┐
│   Chaîne A — Recommandation  │     │      Chaîne B — Site web     │
│   (Python, recsys/)          │     │      (Flask, site/)           │
│                              │     │                              │
│  import offres               │     │  inscription / connexion     │
│  extraction compétences      │     │  profil candidat + CV        │
│  embeddings                  │     │  espace entreprise + offres  │
│  score S1 + MMR              │     │  page recommandations        │
│  évaluation P@5 / nDCG       │     │  alertes email               │
│                              │     │  administration              │
└──────────┬──────────────────┘     └──────────┬──────────────────┘
           │                                   │
           └──────────────┬────────────────────┘
                          │
                   ┌──────▼──────┐
                   │  MySQL      │
                   │  reco_emploi│
                   └─────────────┘
```

## Comptes MySQL

| Compte | Utilisé par | Permissions |
|--------|-------------|-------------|
| `app_site` | Site Flask | SELECT, INSERT, UPDATE sur tables B |
| `app_reco` | Moteur Python | SELECT, INSERT, UPDATE sur tables A |

!!! note "En développement local"
    Le `.env` local utilise `root` pour simplifier. En production, les deux comptes sont séparés (voir [Guide de déploiement](deploiement.md)).

## Tables et propriétaires

| Table | Auteur en écriture | Description |
|-------|--------------------|-------------|
| `users` | B | Comptes utilisateurs |
| `candidate_profiles` | B (sauf `needs_recompute`) | Profils candidats |
| `job_offers` | A + B | Offres d'emploi |
| `recommendations` | A | Recommandations calculées |
| `skill_gaps` | A | Écarts de compétences |
| `feedback_events` | B | Clics, impressions, rejets |
| `applications` | B | Candidatures |
| `alerts` | B | Alertes email |

## Stack technique

- **Backend** : Python 3.11, Flask 3, SQLAlchemy, Flask-Login, Flask-WTF
- **Moteur** : sentence-transformers, scikit-learn, numpy, pandas
- **Base** : MySQL 8, pymysql
- **Frontend** : Bootstrap 5, Jinja2
- **Tests** : pytest (recsys), tests manuels 30 scénarios (site)
