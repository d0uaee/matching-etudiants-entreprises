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

## 2026-11-30 · Rattachement des titres d'offres aux métiers ESCO · DÉCIDÉ
Méthode : titres normalisés (sans « senior », « junior », « II/III », parenthèses, lieu), embeddings multilingual-e5-small (préfixe `query:` des deux côtés), métier ESCO le plus proche en cosinus (libellés anglais et français).
Règle d'acceptation : score du meilleur métier ≥ 0,86 ET écart avec le deuxième ≥ 0,02. Les seuils du plan (0,75 à 0,85) n'éliminent rien, car les scores d'e5 sont tous élevés (médiane 0,90).
Résultat : 14 956 offres sur 49 856 rattachées (30,0 %). `occupation_conf` est rempli pour toutes les offres ; `occupation_id` seulement si la règle est satisfaite.
Mesure : sur 100 titres tirés au hasard, la précision du score seul ne dépasse 80 % qu'à 0,94 (16 titres, 24 % des offres). La règle score+écart donne 87,5 % sur 32 titres. Contrôle sur 40 titres neufs : 90 % (intervalle à 95 % : 77 à 96 %) ; 70 % avec une lecture plus stricte de 8 cas discutables.
Critère d'annotation : « même famille de métier, niveau hiérarchique ignoré » (le niveau est géré par `level_num`). Les 100 titres ont été annotés par A puis harmonisés avec l'aide d'un assistant IA (22 changements, liste conservée) ; les 40 titres de contrôle ont été annotés avec son aide.
Limites : 70 % des offres restent sans métier ; erreurs typiques sur les acronymes, noms de marque et titres américains sans équivalent ESCO (« brand ambassador » → « ambassador », « custodian » → « customs officer »).
Pistes si nécessaire : corrections manuelles des titres les plus fréquents, modèle plus gros, ou déduire le métier des compétences extraites (A5).
À prévenir B : `occupation_id` est NULL pour 70 % des offres ; la caractéristique « même métier » ne doit pas supposer qu'il est toujours renseigné.

## 2026-11-30 · Référentiel de compétences : outils de la liste maison déjà dans ESCO · DÉCIDÉ
44 outils de la liste maison (Python, Java, SQL...) sont rattachés à la compétence ESCO correspondante : leurs noms deviennent des synonymes ESCO, et la ligne maison en double n'existe plus dans `skills_ref`. Les cas où un alias ESCO se trompe se corrigent dans `recsys/resources/alias_rules.csv`.

Le repli a été testé sur 150 propositions réparties sur toute l'échelle des scores, vérifiées avec l'assistant.
La meilleure règle donnait 79 % de précision sur 14 propositions seulement, ce qui est insuffisant et trop peu pour être sûr.
Le repli n'est pas activé. Le rappel reste donc limité (environ 42 % sur le jeu de 99 offres), surtout pour les métiers manuels et la vente.
Piste d'amélioration : n'appliquer le repli qu'aux lignes d'une section « exigences » détectée, ou ajouter une classe « pas une compétence » avant la comparaison.


## 2026-12-09 — Reconstruction de la base d'offres et alertes côté site

Contexte. Une commande SQL mal adaptée (DELETE FROM job_offers sans condition utile) a supprimé les 49 881 offres de la base locale
de A, avec leurs compétences, embeddings et recommandations (suppressions en cascade).

Décision. La base est reconstruite par le même import (jobs.import_offers, graine 42), puis extraction des compétences, poids IDF,
rattachement aux métiers (seuil 0,86, écart 0,02) et embeddings. Les numéros d'offres changent (ils reprennent à 54 872) : les
1 488 offres déjà jugées sont retrouvées par leur texte (jobs.remap_offer_ids), dont 14 appariées parmi des exemplaires de même texte
(ville ou date possiblement différente). Les fichiers d'origine sont conservés en .avant_remap.

Effets. L'évaluation sur les 20 profils de test est quasi identique (S1 0,843 -> 0,847 ; S1 + MMR 0,851). B2 et la fusion RRF changent
davantage : leurs égalités de score sont départagées par le numéro de l'offre. Six offres des listes de S1 ont été jugées de nouveau ;
le kappa passe de 0,629 (115 jugements) à 0,609 (121 jugements). Un dump des offres Kaggle est remis à B, car son ancien dump est périmé.

Mesures de prévention. Sauvegarde mysqldump après chaque étape importante ; toute suppression est précédée d'un SELECT COUNT(*) avec
la même condition.

Alertes. Les alertes sont envoyées par le site (commande flask send-alerts, migration 004) : A n'écrit pas dans notifications ni dans
alerts. Cela remplace le detect_alerts prévu côté moteur.

## 2026-12-08 · Accès des entreprises aux profils candidats · DÉCIDÉ (B)
Décision : une entreprise peut ouvrir la fiche d'un candidat si le profil est « visible » (le candidat a donné son consentement dans son profil) OU si le candidat a postulé à l'une de ses offres. Un profil « privé » sans candidature reste inaccessible (403).
Raison : la page `/entreprise/candidats/` (B10) liste les profils visibles ; il faut pouvoir ouvrir leur fiche. Le candidat garde le contrôle : repasser en « privé » retire l'accès, sauf pour les entreprises où il a postulé.
Testé par : `site/tests/test_candidatures.py::TestProfilCandidatEntreprise`.

## 2026-12-09 · Offres rejetées · DÉCIDÉ (B + A)
Le bouton « Rejeter » écrit `feedback_events.event_type = 'rejet'` et met `needs_recompute = 1` sur le profil dans la même transaction (côté B, `site/app/reco/routes.py`). Le site masque ces offres sur la page des recommandations. Le moteur (A12) exclut les offres rejetées lors du recalcul via `load_excluded` dans `recsys/src/recommend.py`.

## 2026-12-08 · Questionnaire SUS non passé · DÉCIDÉ (B), limite assumée
Décision : le questionnaire SUS (étape B12) n'est pas passé avant la soutenance, faute de temps. Aucun score n'est présenté et aucune affirmation sur l'utilisabilité n'est faite. Le protocole reste prêt (`docs/questionnaire_sus.md`).
Raison : une passation bâclée ou des réponses non vérifiables seraient moins défendables qu'une limite déclarée.
À dire dans le rapport : les fonctions sont vérifiées (30 scénarios manuels, 147 tests automatiques), l'utilisabilité ne l'est pas encore.

## 2026-12-08 · Migration 004 (droits app_site : photo, envoi des alertes) · DÉCIDÉ (A et B)
Décision : la migration `db/migrations/004_grant_app_site_photo_alertes.sql` est validée par A (Adama), qui l'applique sur sa base. `notifications` (création) et `alerts.last_checked_at` passent de A à B, car c'est le site qui envoie les alertes (`flask send-alerts`) ; `app_reco` n'écrit pas ces colonnes, la règle « un seul auteur par colonne » reste respectée.
Vérification : parcours complet T31 en `app_site` (`docs/scenarios_test.md`), 16/16.


## À faire (non datés)
- Ajouter au plan une tâche « charger `cities` (GeoNames) et renseigner `city_id` des offres », avant A9.
- Collecte complémentaire d'au moins 300 offres en français : source et validation à définir avec l'encadrant.
