# Journal des décisions

Statuts : DÉCIDÉ, À VALIDER (proposition de A, à relire par B ou l'encadrant), À DÉCIDER.

## 2026-11-21 · Compétences extraites du texte · DÉCIDÉ
Décision : toutes les compétences des offres sont extraites des descriptions (étape A5).
Raison : `job_skills.csv` ne contient que 35 catégories de métier (IT, SALE, MGMT...), pas de compétences ; `skills_desc` est vide à 98 %. Les catégories servent au périmètre et aux segments d'évaluation, pas au score.

## 2026-11-21 · Date de référence des offres importées · DÉCIDÉ
Décision : `REFERENCE_DATE = 2024-04-20 00:26:56 UTC` (plus récente `listed_time` du jeu), définie dans `config.py`. Elle remplace la date du jour pour la récence et l'expiration des offres importées. Les offres déposées sur la plateforme utilisent la vraie date du jour.
Raison : à la date réelle, toutes les offres de 2024 seraient expirées et la récence serait nulle. À cette date de référence, 27 offres sont déjà expirées.
Conséquence : toute page ou requête du site qui compare des dates (filtre « publiée depuis 7 ou 30 jours », expiration) doit utiliser cette date de référence pour les offres importées, sinon elle ne renvoie rien.

## 2026-11-21 · Fenêtre de publication d'environ 4 semaines · DÉCIDÉ (constat)
Les offres ont été publiées du 24/03/2024 au 20/04/2024. Aucune tendance temporelle n'est affirmée dans le rapport. L'analyse des compétences est présentée avec sa période et ses limites (RF-SKL-01). La décroissance de 180 jours des écarts de compétences n'a presque pas d'effet sur ce jeu.

## 2026-11-21 · Correspondances de contrat et de niveau · À VALIDER
Contrat : Internship → stage ; Contract, Temporary → CDD ; Full-time → CDI ; Part-time, Volunteer, Other (10 745 offres) → NULL, faute de valeur équivalente dans l'ENUM.
Niveau (`level_num`) : Internship 0 ; Entry level 1 ; Associate 1 ; Mid-Senior 2 ; Director 3 ; Executive 4. Valeurs vides (23,7 %) : repli sur les expressions « X ans d'expérience » de la description. « Mid-Senior » couvre en réalité les niveaux 2 et 3.

## 2026-11-24 · Champ remote · DÉCIDÉ
Défaut « non » du schéma conservé, sans migration. Les offres sans information de télétravail sont enregistrées « non ».

## 2026-11-24 · Tirage des offres importées · DÉCIDÉ
Les offres du périmètre sont mélangées avec la graine 42 (config.py), puis on garde les 50 000 premières : un petit import est un sous-ensemble d'un grand. Doublons : la première offre importée reste visible, les suivantes passent au statut « doublon ».

## 2026-11-21 · Lieu · À VALIDER
Les lieux ont plusieurs formats (ville et état, état seul, région, pays seul). `city` n'est renseigné que si la ville est identifiable, sinon NULL. À définir : la note de la caractéristique `lieu` pour une offre sans ville, et le remplissage de la table `cities` (GeoNames), absent du plan.
Constat : le jeu est quasi exclusivement américain ; les profils de test devront être localisés aux États-Unis ou sans contrainte de lieu.

## 2026-11-21 · Périmètre du prototype · PROVISOIRE, à valider avec l'encadrant
- Catégories retenues : IT, ANLS, ENG, MNFC, MGMT, FIN, ACCT, SALE, MRKT, BD, soit 79 192 offres distinctes.
- Import initial limité à 50 000 offres tirées dans ce périmètre (tirage aléatoire à graine fixée) ; le reste sert aux tests de montée en charge.
- Les 1 753 offres sans catégorie et les catégories hors périmètre sont mises de côté.
- Les doublons (environ 6 615) sont importés au statut `doublon`, invisibles pour le site.
- Segments minces à surveiller : « données » (3 775 offres avec ANLS seul) et stages (983 offres Internship).

## 2026-11-21 · Orphelins de `job_skills.csv` · DÉCIDÉ
Les 4 711 `job_id` de `job_skills.csv` absents de `postings.csv` sont ignorés.

## 2026-11-25 · Tirage des offres importées · DÉCIDÉ
Décision : graine 42 ; les offres du périmètre sont mélangées avec cette graine, puis on garde les 50 000 premières. Un petit import est donc toujours inclus dans un grand.
Doublons : la première offre importée reste visible, les suivantes sont enregistrées au statut `doublon`.
Résultat : 49 856 offres en base.

## 2026-11-25 · Référentiel de compétences et de métiers · DÉCIDÉ
Décision : ESCO (CSV français) est la base ; les libellés anglais viennent des fichiers de relations ; une liste maison de 227 outils complète ESCO (`origin = 'maison'`). Les fichiers « Collection » et les hiérarchies d'ESCO ne sont pas chargés pour l'instant.
Raison : les offres Kaggle sont en anglais, il faut donc des libellés anglais ; ESCO connaît peu les outils (SAP, Docker...).
Téléchargement du paquet anglais pour les synonymes, selon les résultats de l'extraction (A5).

## 2026-11-26 · Offres françaises (API « La bonne alternance ») · À DÉCIDER avec l'encadrant
Piste : offres d'alternance en français via l'API, avec compte et clé, usage non lucratif seulement. Ne couvre pas les stages. Qualité des descriptions à vérifier sur quelques offres.
## À faire (non datés)
- Ajouter au plan une tâche « charger `cities` (GeoNames) et renseigner `city_id` des offres », avant A9.
- Collecte complémentaire d'au moins 300 offres en français : source et validation à définir avec l'encadrant.
