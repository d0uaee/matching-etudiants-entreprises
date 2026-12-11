# Base de données (MySQL)

Première version du schéma, faite à partir du plan (section 2, « Le contrat entre A et B »). Adama relit les tables du côté A, Douae celles du côté B. Rien n'est figé : une fois l'extraction des données faite, on corrige avec des migrations.

## Fichiers

- `schema.sql` : crée la base `reco_emploi` et ses 33 tables. Chaque table porte `[A]` ou `[B]` en commentaire : c'est la personne qui a le droit d'y écrire.
- `accounts.sql` : crée les deux comptes MySQL et leurs droits.
- `migrations/` : tout changement fait après cette première version, un fichier par changement (`001_titre.sql`, `002_titre.sql`...), relu par l'autre personne avant d'être lancé.

## Installer en local

Ouvrir le client MySQL en root (`mysql -u root -p`), puis :

```
SOURCE chemin/vers/db/schema.sql;
```

Pour les comptes : copier `accounts.sql` en `accounts.local.sql` (ce fichier est ignoré par Git), remplacer dedans les deux `CHANGE_ME_...` par de vrais mots de passe, puis :

```
SOURCE chemin/vers/db/accounts.local.sql;
```

Les vrais mots de passe vont aussi dans le `.env` de chacun, jamais dans GitHub. Le site Flask se connecte avec `app_site`, les scripts du moteur avec `app_reco`. (`SOURCE` marche pareil sous Windows, Linux et Mac, contrairement à `mysql < fichier.sql` qui ne passe pas dans PowerShell. Sous Windows, écrire le chemin avec des `/`, par exemple `SOURCE C:/projet/db/schema.sql;`.)

## Qui relit quoi

**Adama (côté A)** : `cities`, `skills_ref`, `occupations_ref`, `occupation_skill`, `skill_relations`, `job_offers` (surtout : est-ce que les colonnes correspondent à ce que donnent Kaggle, France Travail et Jooble ?), `offer_skills`, `offer_embeddings`, `profile_embeddings`, `recommendations`, `skill_gaps`, `suggested_candidates`, `cv_suggestions`, `import_batches`, `engine_runs`, `eval_profiles`, `annotations`.

**Douae (côté B)** : `users`, `companies`, `candidate_profiles`, `profile_occupations`, `profile_skills`, `profile_languages`, `profile_experiences`, `cv_files`, `feedback_events`, `alerts`, `notifications`, `applications`, `invitations`, `learning_goals`, `skill_resources`, `audit_log`.

## Les règles à retenir

- **Une colonne, un auteur.** Les droits de `accounts.sql` le font respecter pour les tables et les colonnes. Pour deux cas, MySQL ne sait pas restreindre par ligne, donc c'est une règle d'équipe : `job_offers` (A écrit les offres dont `source` n'est pas `plateforme`) et `offer_skills` (A écrit `source = 'extraction'`, B écrit `source = 'entreprise'`).
- **A n'a aucun droit sur la table `users`**, donc il ne voit jamais `password_hash` ni les e-mails.
- **B ne peut pas écrire** dans `recommendations`, `skill_gaps`, `suggested_candidates`, les référentiels et les embeddings.
- **`rank_pos` et non `rank`** : `rank` est un mot réservé en MySQL 8.
- **Remplacer les recommandations d'un profil** se fait dans une seule transaction (DELETE puis INSERT).
- **Dates en UTC**, tables en InnoDB, texte en `utf8mb4`.

## Ce qui a été testé

J'ai chargé les deux fichiers sur MariaDB 10.11 (il n'y avait pas MySQL 8 sur la machine de test) et lancé 54 vérifications : les droits des deux comptes, les clés uniques, les contraintes CHECK, les suppressions en cascade, la mise à jour conditionnelle de `needs_recompute`, la recherche FULLTEXT. Tout passe. Ça n'a **pas** été essayé sur MySQL 8 : à la première installation, si une erreur apparaît, il faut la signaler.

## Documentation d'API

Ce projet n'expose pas d'API REST externe. Il n'y a pas d'endpoints JSON à documenter au sens d'une API publique ou inter-services — pas de Swagger ni de fichier OpenAPI.

**Pourquoi ?** L'architecture sépare deux processus indépendants :

- Le **moteur de recommandation** (`recsys/`) est un ensemble de scripts batch planifiés. Il lit les profils et les offres, calcule les scores, et écrit ses résultats dans les tables MySQL (`recommendations`, `skill_gaps`). Il ne répond à aucune requête HTTP.
- Le **site Flask** (`site/`) lit ces tables et les présente aux utilisateurs via des pages HTML rendues côté serveur. Les quelques routes qui retournent du JSON (ex. `/profil/api/skills` pour l'autocomplétion) sont des endpoints internes, utilisés uniquement par le JavaScript de la même page.

**La "frontière d'API" entre A et B, c'est la base MySQL.** Le contrat entre les deux chaînes est entièrement décrit par `schema.sql` et ce fichier README : quelles tables, quelles colonnes, qui écrit, qui lit.

Si le projet devait exposer une vraie API REST (pour une application mobile, par exemple), les routes concernées seraient documentées dans `docs/openapi.yaml`. Ce fichier n'existe pas car ce besoin n'a pas été identifié dans le cahier des charges.

## Points à décider ensemble

- Les profils de test pour l'évaluation (étape A8) : `app_reco` n'a pas le droit d'écrire dans `candidate_profiles`. Le plus simple est de les charger avec le compte root en local, depuis un fichier SQL.
- Le plus gros changement attendu vient des données : après l'extraction, Adama regarde `job_offers` et propose la migration `001` (salaire, secteur, durée... selon ce que les sources donnent vraiment).
