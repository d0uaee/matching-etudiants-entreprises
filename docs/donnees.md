# Sources de données et dictionnaire de données

Dernière mise à jour : 21/11/2026 (étape A2, notebook `recsys/notebooks/01_exploration.ipynb`).

## 1. Registre des sources

### LinkedIn Job Postings (2023–2024), Kaggle
- Lien : https://www.kaggle.com/dsv/9200871
- Auteur : Arsh Koneru & Zoey Yu Zou
- Téléchargé le : 20/11/2026
- Licence : CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/)
- Obligations : citer la source, indiquer les modifications, redistribuer toute donnée dérivée sous la même licence
- Modifications prévues : nettoyage, normalisation, extraction de compétences par nos soins
- Usage : académique, en local ; les fichiers sont dans `recsys/data/raw/` et ne sont jamais versionnés dans Git
- Réserve : la licence CC BY-SA est celle choisie par le publiant sur Kaggle ; les annonces proviennent de LinkedIn, dont les conditions interdisent le scraping non autorisé. Cette origine est à signaler dans le rapport (cahier des charges, section 8.1). Ce n'est pas un avis juridique : l'encadrant valide.

### Fichiers du jeu

| Fichier | Contenu | Usage |
|---|---|---|
| `postings.csv` (516,8 Mo) | 123 849 offres, 31 colonnes | Source principale de `job_offers` (A3) |
| `jobs/job_skills.csv` + `mappings/skills.csv` | Catégories de métier (35 codes : IT, SALE, MGMT...), pas des compétences | Choix du périmètre, segments d'évaluation |
| `jobs/job_industries.csv`, `jobs/salaries.csv`, `jobs/benefits.csv` | Secteurs, salaires, avantages | Non utilisés en V1 |
| `companies/*.csv` | Fiches entreprises | Non utilisés en V1 |

## 2. Constats de l'exploration

- Dimensions : 123 849 offres (la fiche Kaggle annonce « plus de 124 000 »). Aucun `job_id` en double.
- Dates en millisecondes depuis 1970. `listed_time` : du 24/03/2024 au 20/04/2024, soit environ 4 semaines. `original_listed_time` remonte au 05/12/2023. `expiry` : du 12/04/2024 au 17/10/2024.
- Catégories : 122 096 offres (98,6 %) ont au moins une catégorie, 1 753 n'en ont aucune. 4 711 `job_id` de `job_skills.csv` n'existent pas dans `postings.csv` et sont ignorés.
- Descriptions : médiane de 3 435 caractères ; 7 vides et 620 de moins de 200 caractères (rejetées à l'import, A3).
- Doublons : 26 904 lignes avec même titre et même entreprise ; 6 615 (5,3 %) avec la définition du plan (titre, entreprise, lieu, 300 premiers caractères de la description).
- Contrats : Full-time 98 814, Contract 12 117, Part-time 9 696, Temporary 1 190, Internship 983, Volunteer 562, Other 487.
- Niveaux : Mid-Senior 41 489, Entry level 36 708, Associate 9 826, Director 3 746, Internship 1 449, Executive 1 222, vide 29 409.
- Lieux : jeu quasi exclusivement américain. Formats variés (« New York, NY », « California, United States », régions, « United States » seul : 8 125 offres). 18 759 offres (15 %) n'ont pas le format « Ville, ST ». Offres hors États-Unis : quelques dizaines (Canada, Pays-Bas, Philippines, Argentine, Afrique du Sud, Brésil, Gambie).

## 3. Dictionnaire de données (31 colonnes de `postings.csv`)

| Colonne | % vide | Utile ? | Traitement prévu |
|---|---|---|---|
| job_id | 0 | Oui | `external_id`, avec `source = 'kaggle_linkedin'` |
| company_name | 1,4 | Oui | `company_name` (NULL autorisé) |
| title | 0 | Oui | `title` |
| description | 0 (7 vides) | Oui | `description` : retrait HTML, espaces ; rejet si vide ou moins de 200 caractères |
| location | 0 | Oui | `city` et `country` par extraction ; NULL si la ville n'est pas identifiable |
| formatted_work_type | 0 | Oui | `contract` : Internship → stage ; Contract, Temporary → CDD ; Full-time → CDI ; Part-time, Volunteer, Other → NULL (à valider) |
| formatted_experience_level | 23,7 | Oui | `level_num` : Internship 0, Entry level 1, Associate 1, Mid-Senior 2, Director 3, Executive 4 ; vides : repli sur « X ans d'expérience » dans la description (à valider) |
| remote_allowed | 87,7 | Partiel | `remote` (1,0 → oui ; vide = inconnu, voir `decisions.md`) |
| listed_time | 0 | Oui | `listed_at` (millisecondes → date UTC) |
| expiry | 0 | Oui | `deadline` |
| job_posting_url | 0 | Oui | `source_url` |
| work_type | 0 | À vérifier | Probablement la même information que `formatted_work_type`, en codes |
| company_id | 1,4 | Non | Utile seulement pour joindre `companies/*.csv` |
| original_listed_time | 0 | Non | Première publication ; non utilisée |
| views | 1,4 | Non | Popularité, biais d'exposition ; non utilisée en V1 |
| applies | 81,2 | Non | Idem |
| application_url | 29,6 | Non | `source_url` suffit pour la redirection |
| application_type | 0 | Non | Non utilisée |
| posting_domain | 32,3 | Non | Non utilisée |
| sponsored | 0 | Non | Non utilisée |
| closed_time | 99,1 | Non | Quasi vide |
| skills_desc | 98,0 | Non | Quasi vide ; bonus possible pour l'extraction (A5) |
| min_salary | 75,9 | Non | Pas de colonne salaire dans le schéma |
| max_salary | 75,9 | Non | Idem |
| med_salary | 94,9 | Non | Idem |
| normalized_salary | 70,9 | Non | Idem |
| pay_period | 70,9 | Non | Idem |
| currency | 70,9 | Non | Idem |
| compensation_type | 70,9 | Non | Idem |
| zip_code | 16,9 | Non | Non utilisé pour l'instant |
| fips | 22,1 | Non | Non utilisé |

## 4. Limites connues

1. Jeu très américain et anglophone : les résultats ne se transposent pas tels quels au marché marocain ou français.
2. Fenêtre de publication d'environ 4 semaines : aucune tendance temporelle ne peut être établie.
3. Très peu de stages (983 offres Internship, 0,8 %) alors que le public cible comprend des étudiants.
4. Aucune compétence précise dans le jeu : tout repose sur l'extraction depuis le texte (A5).
5. Lieux hétérogènes : le calcul de distance n'est possible que pour les offres où la ville est identifiable.
6. Origine LinkedIn (voir la réserve dans la section 1).

### ESCO (European Skills, Competences, Qualifications and Occupations)
- Source : Commission européenne, https://esco.ec.europa.eu (téléchargement CSV « classification », français).
- Contenu chargé en base (le 2026-11-26) : 13 939 compétences, 3 039 métiers, 126 051 liens métier-compétence, 5 818 liens compétence-compétence.
- Libellés anglais : tirés des fichiers de relations (13 495 compétences sur 13 960, tous les métiers). Les synonymes (`alt_labels`) sont en français seulement ; le paquet anglais pourrait les compléter.
- Licence :2011/833/EU.
- Limites : 21 compétences et 4 métiers du fichier n'ont pas de ligne propre en base (URI en double probable) ; les libellés des fichiers de relations sont en anglais même dans le paquet « fr ».

### Liste maison d'outils et technologies
- Fichier `recsys/resources/skills_maison.csv` : 227 outils (langages, bases de données, cloud, ERP, CAO, finance...), écrits par A, avec alias et noms ambigus.
- Rôle : compléter ESCO, qui connaît mal les noms d'outils. Chargée dans `skills_ref` avec `origin = 'maison'`.
- À comparer aux compétences les plus fréquentes des offres après A5.

### Piste non retenue pour l'instant : API « La bonne alternance »
- Offres d'alternance françaises, mises à jour chaque jour ; accès avec un compte et une clé ; usage non lucratif seulement.
- Pas de stages. Qualité des descriptions non vérifiée. À discuter avec l'encadrant.

## 5. À compléter

- Collecte complémentaire d'au moins 300 offres en français, avec autorisation écrite ou API officielle (plan A2, point 6) : source et personne qui valide à définir avec l'encadrant.
- Registre ESCO (version, conditions de réutilisation) : à noter à l'étape A4.
