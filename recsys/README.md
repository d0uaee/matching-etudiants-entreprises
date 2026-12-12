# Moteur de recommandation (partie A)

Ce dossier contient le moteur Python qui recommande des offres de stage et d'emploi à des étudiants. Il lit les offres et les
profils dans une base MySQL, calcule pour chaque profil une liste de 10 offres avec une explication et un score de confiance,
puis écrit le résultat dans la base. Le site (dossier `site/`) ne fait que lire ces tables : **l'interface entre le moteur et le
site, ce sont les tables MySQL**, il n'y a pas d'API web à documenter côté moteur.

## Ce que fait le moteur

1. **Importe** les offres (jeu Kaggle LinkedIn) dans `job_offers`, avec nettoyage et détection des doublons.
2. **Extrait** les compétences de chaque offre (dictionnaire ESCO + liste maison) et rattache chaque titre à un métier ESCO.
3. **Représente** offres et profils : poids IDF des compétences et embeddings (sens du texte).
4. **Recommande** : filtres durs, recherche de candidates (BM25, compétences, embeddings, fusion), note S1 à 11 critères,
   déduplication et diversité (MMR), explication, score de confiance entre 0 et 1.
5. **Écrit** dans `recommendations` et `skill_gaps` (écarts de compétences), puis **se met à jour tout seul** : des scripts
   planifiés recalculent les listes quand un profil ou une offre change.
6. **Évalue** le système sur 20 profils de test jugés à la main (P@5, nDCG, couverture, diversité, ablations).

Résultat actuel sur les 20 profils de test : la note S1 atteint un nDCG@5 de 0,847 (intervalle à 95 % : 0,735 à 0,945) et S1 avec
diversité (MMR) 0,851. Le détail et les limites sont dans `../docs/evaluation.md` et dans le rapport.

## Prérequis

- Python 3.11 (testé avec 3.11.5) et `pip`.
- MySQL 8.0 avec la base `reco_emploi` créée par `../db/schema.sql` (voir `../db/README.md`).
- Environ 5 Go de disque libres (données Kaggle, modèles, cache d'embeddings) et 8 Go de mémoire.
- Les fichiers de données (hors Git) : le fichier Kaggle des offres et les CSV du référentiel ESCO, voir `../docs/donnees.md`.
- Facultatif : Docker, pour le lancement en conteneurs (section plus bas).

## Installation (Windows, invite de commandes, depuis `recsys/`)

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m spacy download en_core_web_sm
python -m spacy download fr_core_news_sm
```

## Variables d'environnement

Le moteur lit un fichier `.env` placé dans `recsys/` (jamais envoyé sur Git). Aucun mot de passe n'est écrit dans le code.

| Variable | Rôle | Exemple de valeur |
| --- | --- | --- |
| `DB_HOST` | machine de la base MySQL | `localhost` (en conteneur : `db`) |
| `DB_PORT` | port MySQL | `3306` |
| `DB_NAME` | nom de la base | `reco_emploi` |
| `DB_USER` | compte du moteur (droits limités) | `app_reco` |
| `DB_PASS` | mot de passe de ce compte | à choisir, jamais dans Git |
| `DATABASE_URL` | facultatif : adresse complète utilisée seulement par `python -m src.recommend fill-demo` (compte du site) | |

Pour les conteneurs, le fichier `docker.env` (modèle : `docker.env.example`) contient `DB_ROOT_PASSWORD`, `DB_RECO_PASSWORD`
et `DB_SITE_PASSWORD`.

## Mise en route des données (une seule fois, dans cet ordre)

Chaque commande se lance depuis `recsys/` avec l'environnement virtuel activé. Les étapes longues sont indiquées.

| Étape | Commande | À quoi ça sert |
| --- | --- | --- |
| 1. Référentiel | `python -m src.esco` puis `python -m src.esco --maison resources/skills_maison.csv` | charge les compétences et métiers ESCO et la liste maison |
| 2. Alias | `python -m src.aliases` | construit le dictionnaire « formulation → compétence » |
| 3. Offres | `python -m jobs.import_offers --dry-run --limit 200` puis `python -m jobs.import_offers` | importe les offres Kaggle (essai sans écriture, puis import du périmètre : 50 000 offres) |
| 4. Compétences | `python -m src.extract_skills run` | extrait les compétences de chaque offre dans `offer_skills` |
| 5. Métiers | `python -m src.occupations map` puis `python -m src.occupations apply --threshold 0.80` | rattache chaque titre à un métier ESCO |
| 6. Poids et vecteurs | `python -m src.embeddings idf`, `python -m src.embeddings encode` (long, à lancer la nuit), `python -m src.embeddings cache` | poids IDF, embeddings des offres, cache `models/` |
| 7. Confiance | `python -m src.confidence fit` | calibre le score de confiance (nécessite les jugements du jeu de test) |
| 8. Listes | `python -m src.recommend run --all` | calcule et écrit les recommandations de tous les profils |

Les détails de chaque étape sont dans l'en-tête du fichier correspondant (`python -m src.<module> --help`).

## Commandes courantes

```
python -m src.recommend show 12            # liste du profil 12, sans rien écrire (P01 à P50 : profils d'évaluation)
python -m src.recommend run --profile 12   # calcule et écrit la liste d'un profil
python -m src.gaps show P01                # compétences qui ouvriraient le plus d'offres
python -m src.evaluate run                 # évaluation sur les 20 profils de test -> reports/
python -m src.ablation run                 # que se passe-t-il sans un groupe de critères
python -m src.online_metrics               # clics, rejets, favoris par version du moteur
python -m jobs.export_retraining           # corrections humaines validées -> CSV de réentraînement
python -m pytest -q                        # tous les tests
```

## Tâches planifiées (le moteur se met à jour tout seul)

| Script | Rythme | Rôle |
| --- | --- | --- |
| `jobs.recompute_profiles` | toutes les 2 minutes | refait la liste et les écarts des profils modifiés sur le site |
| `jobs.extract_offer_skills` | toutes les 10 minutes | extrait compétences et embeddings des offres nouvelles |
| `jobs.refresh_gaps` | chaque dimanche à 3 h | recalcule les poids IDF et fait refaire toutes les listes |

Chaque script prend un verrou MySQL (deux exécutions ne se chevauchent pas), écrit une ligne dans `logs/` et renvoie un code de
sortie : 0 = bon, 1 = erreur, 2 = base incomplète. Sous Windows, ils sont lancés par le Planificateur de tâches (modèles :
`jobs/recompute.bat`, `jobs/extract.bat`, `jobs/refresh.bat`). Exemple :

```
schtasks /create /tn "reco_recompute" /tr "<chemin complet>\recsys\jobs\recompute.bat" /sc minute /mo 2 /f
```

(remplacer `<chemin complet>` par le chemin réel du projet sur la machine).

## Lancement en conteneurs (Docker)

Deux conteneurs : `db` (MySQL dédié au moteur) et `engine` (le moteur et son planificateur `jobs/scheduler.py`).

```
copy docker.env.example docker.env        # puis y choisir les trois mots de passe (lettres et chiffres)
docker compose --env-file docker.env up -d --build
docker compose --env-file docker.env logs engine
```

La base du conteneur démarre avec les tables, les comptes et les migrations (`../db/docker/init-db.sh`) mais **sans les données** :
il faut ensuite y charger la sauvegarde des offres et des embeddings (étapes 1 à 6 ci-dessus, ou restauration d'une sauvegarde
`mysqldump`). Arrêter : `docker compose --env-file docker.env down` (ne jamais ajouter `-v` : cela supprime la base).

## Tables lues et écrites

| Le moteur écrit | Le moteur lit |
| --- | --- |
| `recommendations` (liste, score, confiance, explication JSON), `skill_gaps`, `offer_skills`, `offer_embeddings`, `job_offers` (import), `cv_suggestions`, `notifications` | `candidate_profiles`, `profile_skills`, `profile_occupations`, `profile_languages`, `feedback_events`, `corrections`, `applications` |

Le flux inverse passe aussi par la base : le site écrit les événements (`feedback_events`) et les corrections humaines
(`corrections`) ; le moteur les lit pour exclure les offres rejetées et pour constituer le jeu de réentraînement.

## Organisation du dossier

```
src/        les étapes du moteur (une par fichier, chacune lançable avec python -m src.<nom>)
jobs/       les scripts planifiés, l'import et le planificateur du conteneur
resources/  listes et paramètres versionnés (poids S1, calibration de la confiance, profils d'évaluation)
tests/      tests automatiques (python -m pytest -q)
data/ models/ logs/ reports/   données, modèles, journaux, résultats : hors Git
```

## Pour aller plus loin

`../docs/pipeline_recsys.md` (le pipeline), `../docs/evaluation.md` (protocole d'évaluation), `../docs/decisions.md` (décisions
de l'équipe), `../docs/architecture.md` (architecture générale).
