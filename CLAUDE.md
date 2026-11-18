# Projet 4A n°29 : plateforme de mise en relation étudiants-entreprises

Projet académique, ENSAM Meknès, encadrant Pr. Hosni. Deux étudiantes, deux chaînes de travail qui ne s'appellent jamais : tout passe par la base MySQL.

- **A, données et recommandation** (Python, dossier `recsys/`) : import des offres, extraction des compétences, représentations, classement, explications, évaluation.
- **B, site web** (Flask + MySQL, dossier `site/`) : comptes, profils, CV, offres, pages de recommandations, alertes, administration.

## À lire avant de coder

1. `docs/plan_recommandation.pdf` : la logique du recommandeur (section 1), le contrat MySQL (section 2), les étapes A1 à A13 (section 3) et B1 à B12 (section 4), l'organisation (section 5). Chaque étape a un « Terminé quand » : c'est le critère de fin.
2. `db/README.md` et `db/schema.sql` : les tables, avec `[A]` ou `[B]` pour qui écrit.

## Règles

- Tu travailles dans le dossier de la personne qui te lance (`recsys/` pour A, `site/` pour B). Tu ne modifies pas le dossier de l'autre.
- Une colonne, un seul auteur en écriture (voir `schema.sql` et `db/accounts.sql`). Le site se connecte avec `app_site`, le moteur avec `app_reco`.
- Aucun changement de schéma directement dans `schema.sql` une fois la base utilisée : un fichier `db/migrations/NNN_titre.sql`, relu par l'autre personne.
- Une étape à la fois, dans l'ordre du plan. Avant de coder, dis en quelques lignes ce que tu vas faire et comment on vérifiera que c'est terminé. Après, explique le code pour qu'une étudiante puisse le défendre devant l'encadrant.
- Code simple et lisible, bibliothèques de la liste du plan uniquement. Si tu veux en ajouter une, demande d'abord.
- Requêtes SQL avec paramètres liés (jamais de texte concaténé). Pas de mot de passe ni de clé dans Git : tout va dans `.env`.
- Tout chiffre d'évaluation (P@5, NDCG@5...) doit venir d'un script exécuté sur le jeu de test, jamais d'une estimation écrite à la main.
- **Sauvegarde sur GitHub.** Tout le travail vit dans le dépôt GitHub du projet. Après chaque étape terminée, et toujours en fin de session : `git add`, commit avec un message clair en français, `git pull --rebase`, puis `git push`. Jamais de `--force`. Si le push échoue, le dire et ne rien contourner. Ne jamais mettre `.env` ni `db/accounts.local.sql` dans Git.
- Données : pas de scraping non autorisé. La licence du jeu Kaggle est à vérifier avant de s'en servir.

## Environnement

Windows, Python (Anaconda), VS Code, MySQL en local. Tests avec pytest.
