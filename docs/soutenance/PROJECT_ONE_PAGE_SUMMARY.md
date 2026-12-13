# Résumé une page — Projet 4A n°29
## Plateforme de mise en relation étudiants-entreprises
**ENSAM Meknès — Pr. Hosni**

---

## Ce que fait le projet
Plateforme web permettant à des étudiants de recevoir des **recommandations personnalisées d'offres de stage/emploi**, basées sur leurs compétences et préférences. Les entreprises publient des offres, le moteur les classe automatiquement pour chaque profil.

---

## Équipe et responsabilités
| | Douae (Chaîne B) | Adama (Chaîne A) |
|-|-----------------|-----------------|
| **Dossier** | `site/` | `recsys/` |
| **Rôle** | Site web Flask | Moteur de recommandation Python |
| **Compte DB** | `app_site` | `app_reco` |
| **Communication** | Colonne `needs_recompute` → 1 | Lit `needs_recompute`, remet à 0 |

---

## Architecture (3 services Docker)
```
Navigateur → Flask/Waitress (port 5000) → MySQL (MariaDB 10.4) ← Scheduler Python
```

---

## Fonctionnalités clés

**Chaîne B — Site web**
- Authentification sécurisée (bcrypt, tokens signés, rate limiting, CSRF)
- Profil étudiant complet : compétences, langues, expériences, métiers visés
- Page de recommandations : top-10 avec score de correspondance (%) et badge de confiance (vert/orange/gris)
- Feedback : ✓ Pertinent / ✕ Pas intéressé → déclenche recalcul automatique
- Alertes e-mail, génération PDF de CV, export RGPD (JSON + suppression compte)
- Interface admin : gestion des comptes, audit log, statistiques

**Chaîne A — Moteur**
- Import d'offres depuis Kaggle, extraction des compétences
- Pipeline : BM25 (lexical) + embeddings sémantiques (`all-MiniLM-L6-v2`) → RRF (fusion) → MMR (diversité)
- Score de confiance calibré (régression isotonique sur les retours utilisateurs)
- Planificateur Docker : recalcul toutes les 2 min, extraction offres toutes les 10 min

---

## Métriques d'évaluation (sur 20 profils test)
| Métrique | Valeur |
|----------|--------|
| **P@5** | 0.91 (91% de précision dans le top 5) |
| **nDCG@5** | 0.851 (excellent classement) |
| **Couverture** | 1.0 (toutes les offres accessibles) |
| **Recalcul** | ~12 secondes (embeddings en cache) |

---

## Points techniques à retenir

1. **Séparation stricte A/B** via MySQL (pas d'appels directs, pas d'imports croisés)
2. **Hybride BM25 + embeddings** → meilleur que le pur matching de mots-clés
3. **MMR (λ=0.7)** → 10 recommandations pertinentes ET diversifiées
4. **Confidence calibrée** → chiffre honnête (0.947 prédit vs 0.955 observé)
5. **Docker** → déploiement reproductible en une commande (`docker compose up -d`)
6. **Transactions atomiques** → profil jamais partiellement sauvegardé
7. **Paramètres liés** → jamais d'injection SQL

---

## Chiffres du projet
- **10** blueprints Flask
- **20+** tables MySQL
- **3** services Docker
- **15+** bibliothèques Python (site) + 10+ (recsys)
- **100%** des requêtes SQL avec paramètres liés
- **0** secret dans Git (`.env` + `.gitignore`)

---

## Lancement en 3 commandes
```bash
docker compose up -d                              # démarrer tout
docker compose logs -f                            # voir les logs
docker compose exec db mysql -u root -p etudiants # accéder à la base
```
