# Plateforme Matching Étudiants-Entreprises

**Projet académique 4A n°29 — ENSAM Meknès**  
Encadrant : Pr. Hosni  
Équipe : Douae Ahadji (site web) · Adama Basse (recommandation)

---

## Présentation

Plateforme web de mise en relation entre **chercheurs de stage/emploi** et **entreprises**, avec un **moteur de recommandation** intégré qui propose aux candidats les offres les plus pertinentes selon leur profil.

## Résultats clés

| Système | P@5 | nDCG@5 |
|---------|-----|--------|
| B1 — Mots-clés (BM25) | 0.84 | 0.684 |
| B3 — Sémantique (embeddings) | 0.93 | 0.838 |
| FUS — Fusion RRF | 0.86 | 0.738 |
| S1 — Score composite | 0.91 | 0.843 |
| **S1+MMR** (système final) | **0.91** | **0.851** |

*Évaluation sur 20 profils de test, jugements manuels 0/1/2.*

## Organisation du dépôt

```
matching-etudiants-entreprises/
├── site/        # Application Flask (Douae — côté B)
├── recsys/      # Moteur de recommandation (Adama — côté A)
├── db/          # Schéma MySQL, migrations, seed de démo
└── docs/        # Cette documentation
```

## Liens rapides

- [Architecture générale](architecture.md)
- [Démo 5 minutes](demo_scenario.md)
- [Résultats d'évaluation](evaluation.md)
- [Guide de déploiement](deploiement.md)
- [30 scénarios de test](scenarios_test.md)
- [Slides de soutenance](soutenance/README.md)
