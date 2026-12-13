# Glossaire technique — 60 termes
## Projet 4A n°29 : Plateforme étudiants-entreprises

---

## A

**Application Factory**
Pattern Flask où l'application est créée par une fonction `create_app()` plutôt qu'une instance globale. Permet de créer plusieurs instances (test, production) avec des configurations différentes. → `site/app/__init__.py`

**audit_log**
Table MySQL qui enregistre les actions sensibles effectuées par les administrateurs. Chaque ligne : qui, quoi, quand, sur quel enregistrement. Conformité et traçabilité.

**autocomplétion (skills)**
L'interface de profil propose des compétences à partir de `skills_ref` via une requête AJAX `GET /profil/api/skills?q=py`. Retourne un JSON de 10 résultats. L'ID (pas le label) est stocké.

---

## B

**bcrypt**
Algorithme de hachage de mots de passe. Lent par conception (empêche les attaques par force brute), avec sel aléatoire (empêche les rainbow tables). Utilisé via `werkzeug.security`.

**BM25 (Best Match 25)**
Algorithme de ranking de documents. Score = TF (fréquence du terme dans le document) × IDF (inverse de la fréquence dans le corpus). "25" = version 2.5 de la famille BM. Poids IDF recalculés par `refresh_gaps`.

**Blueprint (Flask)**
Module autonome qui regroupe routes, templates et formulaires liés à une fonctionnalité. Enregistré sur l'application principale avec un préfixe URL. Le projet en a 10.

---

## C

**calibration (confidence)**
Processus qui vérifie que les probabilités prédites correspondent à la réalité. Un modèle calibré : si confidence=0.8, environ 80% des prédictions sont correctes. Méthode : régression isotonique.

**candidate_profiles**
Table MySQL centrale : un profil par étudiant candidat. Colonnes `[B]` (site) : skills, langues, expériences. Colonnes d'interface `[A]`↔`[B]` : `needs_recompute`, `profile_version`, `computed_at`.

**cold-start**
Problème : un nouvel utilisateur sans historique ne peut pas être recommandé via le filtrage collaboratif. Solution ici : le moteur est basé sur les compétences déclarées, pas sur l'historique.

**computed_version / profile_version**
Mécanisme de garde contre les race conditions. `profile_version` est incrémenté à chaque modification. Après calcul, le moteur écrit `computed_version = profile_version WHERE profile_version = :v`. Si le profil a changé entre-temps, la garde échoue et `needs_recompute` reste à 1.

**Content Security Policy (CSP)**
Header HTTP qui déclare les sources autorisées pour les scripts, styles, images. Prévient les attaques XSS en empêchant l'exécution de scripts injectés. Configuré dans `@app.after_request`.

**corrections**
Table MySQL (écrite par B). Enregistre les retours explicites : `relevance=1` (pertinent) ou `relevance=0` (rejeté), avec `confidence_shown` (valeur affichée à l'étudiant). Données d'entraînement pour la calibration.

**CSRF (Cross-Site Request Forgery)**
Attaque où un site malveillant envoie des requêtes POST au nom d'un utilisateur connecté. Protection : token aléatoire dans chaque formulaire, vérifié côté serveur. Flask-WTF gère automatiquement.

---

## D

**Docker Compose**
Outil d'orchestration de conteneurs. Définit et démarre plusieurs services (db, site, recsys) avec un seul fichier `docker-compose.yml`. `docker compose up -d` → démarrage en arrière-plan.

**depends_on (Docker)**
Spécifie les dépendances entre services. `site: depends_on: db: condition: service_healthy` → le site attend que la base soit prête avant de démarrer.

---

## E

**embedding sémantique**
Représentation vectorielle d'un texte. `sentence-transformers/all-MiniLM-L6-v2` produit des vecteurs de 384 dimensions. Textes de sens proche → vecteurs proches (cosinus élevé). Stocké en BLOB dans `offer_embeddings`.

**engine (SQLAlchemy)**
Pool de connexions à la base de données. Créé une fois (`create_engine(DATABASE_URL)`), réutilisé par toutes les requêtes. `pool_pre_ping=True` : vérifie chaque connexion avant usage.

**explanation (JSON)**
Colonne JSON dans `recommendations`. Contient `{"common_skills": [...], "missing_skills": [...]}`. Calculée par comparaison des compétences du profil et de l'offre. Affichée comme badges dans le template.

---

## F

**feedback_events**
Table MySQL (écrite par B). Enregistre les interactions implicites : `impression` (offre vue dans la liste), `vue` (page détail ouverte), `rejet` (bouton "Pas intéressé"). `rejet` déclenche `needs_recompute=1`.

**Flask-Limiter**
Extension Flask pour le rate limiting. `@limiter.limit("20 per 15 minutes", methods=["POST"])` sur la route de connexion. Stockage en mémoire par défaut.

**Flask-Login**
Gère les sessions utilisateur. `login_user(user)`, `logout_user()`, `@login_required`. Stocke l'ID utilisateur dans un cookie de session signé. `load_user` callback recharge l'objet à chaque requête.

**Flask-Mail**
Envoi d'e-mails depuis Flask. Utilisé pour les e-mails de vérification, reset de mot de passe, et alertes offres. Configuré avec SMTP dans `.env`.

**Flask-WTF**
Forms + CSRF pour Flask. `form.validate_on_submit()` : vérifie méthode POST et validateurs. `csrf_token()` dans les templates. `WTF_CSRF_ENABLED = False` pour les tests.

---

## G

**GET_LOCK (MySQL)**
Fonction MySQL qui acquiert un verrou nommé avec timeout. `GET_LOCK('nom', 0)` : retourne 1 (succès) ou 0 (déjà pris). Le verrou vit tant que la connexion qui l'a acquis reste ouverte.

---

## H

**healthcheck (Docker)**
Commande exécutée périodiquement dans le conteneur pour vérifier qu'il est prêt. `mysqladmin ping -h localhost` pour MariaDB. `condition: service_healthy` attend que le check passe.

---

## I

**IDF (Inverse Document Frequency)**
Composant de BM25. `IDF(t) = log((N-n+0.5)/(n+0.5))` où N = nombre de documents, n = documents contenant le terme. Donne moins de poids aux termes fréquents ("développeur") et plus aux termes rares ("Kubernetes").

**itsdangerous**
Bibliothèque Python pour les tokens signés. `URLSafeTimedSerializer` : sérialise des données Python + signature HMAC + horodatage. Impossible à falsifier sans la clé secrète. Expiration configurable.

---

## J

**job (planificateur)**
Script Python lancé périodiquement par le scheduler. Chaque job = un module `recsys/jobs/xxx.py`. Lancé via `subprocess.run([sys.executable, "-m", "jobs.xxx"])`. Un échec n'arrête pas les autres jobs.

---

## L

**LAMBDA (MMR)**
Paramètre λ = 0.7 dans l'algorithme MMR. `score_MMR = λ × pertinence - (1-λ) × redondance`. À 0.7 : 70% pertinence, 30% diversité. Valeur empirique.

---

## M

**magic bytes**
Signature binaire au début d'un fichier identifiant son format. JPEG : `\xff\xd8\xff`, PNG : `\x89PNG`. Vérification dans `_photo_magic()` pour s'assurer que le fichier téléchargé est bien une image.

**MariaDB**
Fork open-source de MySQL, 100% compatible. Version 10.4 utilisée. Mêmes commandes SQL, même connecteur PyMySQL.

**MMR (Maximal Marginal Relevance)**
Algorithme de sélection greedy : à chaque étape, choisit le document qui maximise `λ × score - (1-λ) × max_sim(doc, déjà_sélectionnés)`. Résultats pertinents ET diversifiés.

**migration (base de données)**
Fichier SQL `db/migrations/NNN_titre.sql` appliquant une modification de schéma. Relu par les deux chaînes. Exemple : `001_add_confidence.sql`. Alternative à modifier `schema.sql` directement.

---

## N

**nDCG (Normalized Discounted Cumulative Gain)**
Métrique de ranking. DCG pondère les résultats pertinents par leur position (pertinent en #1 > pertinent en #5). nDCG = DCG / DCG_idéal. 1.0 = classement parfait. nDCG@5 = 0.851.

**needs_recompute**
Colonne boléenne dans `candidate_profiles`. Signal d'interface entre les deux chaînes. B écrit 1 (profil modifié). A lit, traite, remet à 0. Convention : seul B écrit, seul A remet à 0.

---

## O

**occupations_ref**
Table de référence des métiers (ingénieur logiciel, data analyst, etc.). Labels en français et anglais. L'étudiant choisit jusqu'à 3 métiers visés (table `profile_occupations`).

**ON DELETE CASCADE**
Clause SQL sur les clés étrangères. Si la ligne parente est supprimée, toutes les lignes filles sont automatiquement supprimées. `DELETE FROM users WHERE id=?` → supprime profil, compétences, recommandations...

---

## P

**P@5 (Precision at 5)**
Proportion d'offres pertinentes parmi les 5 premières recommandations. P@5 = 0.91 → 4.55/5 offres pertinentes en moyenne sur 20 profils test.

**paramètres liés (SQL)**
`WHERE email = :email` avec `params={"email": value}`. SQLAlchemy échappe les valeurs automatiquement → prévention des injections SQL. Jamais `f"WHERE email = '{email}'"`.

**pool_pre_ping**
Option SQLAlchemy. Avant chaque utilisation d'une connexion du pool, envoie un ping MySQL. Si la connexion a expiré (timeout serveur), elle est recréée. Prévient "MySQL server has gone away".

**profile_version**
Compteur incrémenté à chaque modification du profil (UPDATE ... SET `profile_version = profile_version + 1`). Utilisé comme garde dans `mark_done()` pour détecter les modifications concurrent.

**PyMySQL**
Pilote MySQL pur Python (pas de dépendance C). Compatible avec SQLAlchemy via `mysql+pymysql://...`. Avantage : fonctionne partout sans compilation.

---

## R

**rate limiting**
Limitation du nombre de requêtes par période. Prévient les attaques par force brute sur la connexion et les abus d'API. Flask-Limiter stocke les compteurs en mémoire (ou Redis pour la production).

**recommendations**
Table MySQL (écrite par A, lue par B). Une ligne par paire (profile_id, offer_id). Colonnes : rank_pos (1-10), score (0-1), confidence (0-1), explanation (JSON), computed_at.

**ReportLab**
Bibliothèque Python de génération PDF. Utilisée pour le CV. Crée des objets graphiques (Rectangle, Paragraph, Table) et les assemble en document PDF.

**refresh_gaps**
Job planificateur (1×/semaine). Recalcule les poids IDF (changent avec l'ajout de nouvelles offres) et marque tous les profils pour recalcul. Garantit que les scores restent à jour.

**régression isotonique**
Algorithme de calibration. Ajuste une courbe monotone croissante sur les données observées. Entrée : scores bruts du modèle + labels de pertinence. Sortie : probabilités bien calibrées.

**RGPD**
Règlement Général sur la Protection des Données (UE). Articles implémentés : art. 7 (consentement explicite pour la visibilité), art. 20 (portabilité : export JSON), art. 17 (droit à l'effacement : suppression de compte).

**RRF (Rank Reciprocal Fusion)**
`score_RRF(d) = Σ 1/(k+rang_i(d))` avec k=60. Fusionne plusieurs listes de classement sans avoir besoin de normaliser les scores. Chaque liste contribue de manière équitable.

**role_required**
Décorateur dans `security.py`. `@role_required("candidat")` : vérifie authentification + rôle. Retourne redirect(login) si non connecté, abort(403) si mauvais rôle.

---

## S

**salt (token)**
Paramètre ajouté à la signature d'un token pour différencier les usages. `salt="verify-email"` vs `salt="reset-password"` : même payload, tokens différents, non interchangeables.

**scheduler**
`recsys/jobs/scheduler.py`. Remplace le Planificateur de tâches Windows dans le conteneur Docker. Boucle infinie, tick de 10 secondes, lance les jobs via subprocess Python.

**sentence-transformers**
Bibliothèque Python pour les embeddings de phrases. Modèle utilisé : `all-MiniLM-L6-v2`. Produit des vecteurs de 384 dimensions. Rapide et léger.

**similarité cosinus**
`cos(a,b) = (a·b) / (|a| × |b|)`. Mesure l'angle entre deux vecteurs, indépendamment de leur magnitude. 1.0 = identiques, 0.0 = orthogonaux. Utilisé pour comparer profil et offre dans l'espace des embeddings.

**skill_gaps**
Table MySQL (écrite par A). Pour chaque paire (profil, offre), liste les compétences présentes dans l'offre mais absentes du profil. Affichées comme "△ À acquérir" dans l'interface.

**skills_ref**
Table de référence des compétences normalisées. Labels en français et anglais. Partagée par `profile_skills` et `offer_skills`. L'autocomplétion l'interroge via LIKE.

**SQLAlchemy**
ORM Python pour les bases de données. Utilisé ici en mode Core (pas ORM complet) : `engine`, `text()`, `engine.connect()`. Version 2.1.9.

---

## T

**TF (Term Frequency)**
Fréquence d'un terme dans un document. Composant de BM25. Normalisé par la longueur du document pour éviter de favoriser les documents longs.

**token (sécurité)**
Chaîne encodée et signée représentant des données. `URLSafeTimedSerializer` encode les données en base64 URL-safe + signature HMAC-SHA1 + horodatage. Expiration configurable.

**transaction atomique**
Bloc `with engine.begin() as conn:`. Toutes les opérations réussissent ou toutes sont annulées (rollback). Garantit la cohérence de la base. Critique pour la sauvegarde du profil.

---

## U

**URLSafeTimedSerializer**
Classe `itsdangerous`. Génère des tokens signés avec expiration. Utilisé pour les tokens de vérification e-mail et reset de mot de passe. `s.loads(token, max_age=3600)` → données ou exception.

---

## V

**visibility**
Champ du profil candidat : `prive` (par défaut) ou `visible`. Seuls les profils `visible` avec consentement (`consent_at IS NOT NULL`) sont visibles par les entreprises.

**volume (Docker)**
Mécanisme de persistance des données Docker. `db_data:/var/lib/mysql` → les données MySQL sont sur le disque hôte, survivent aux redémarrages du conteneur. `docker compose down` ne supprime pas les volumes.

---

## W

**Waitress**
Serveur WSGI Python multi-thread. Compatible Windows et Linux (contrairement à gunicorn). Recommandé pour la production Flask. Lancé via `python -m waitress --host=0.0.0.0 --port=5000 'app:create_app()'`.

---

## X

**X-Frame-Options: DENY**
Header HTTP qui empêche le site d'être affiché dans une iframe. Prévient le clickjacking (superposition d'une iframe invisible pour capturer les clics).

**XSS (Cross-Site Scripting)**
Attaque d'injection de scripts dans une page web. Préventions : CSP, `MarkupSafe` (Jinja2 échappe automatiquement le HTML), validation côté serveur.
