# 100 Questions-Réponses — Soutenance technique
## Projet 4A n°29 : Plateforme étudiants-entreprises

---

## PARTIE 1 — Architecture générale (Q1–Q15)

**Q1 : Quelle est l'architecture globale de la plateforme ?**
Trois couches : un navigateur web → un serveur Flask (site/) → une base MySQL ← un moteur Python (recsys/). Les deux chaînes de travail communiquent exclusivement via MySQL, jamais directement.

**Q2 : Pourquoi diviser en deux chaînes A et B ?**
Pour permettre deux étudiantes de travailler en parallèle sur des domaines différents (site web vs moteur de recommandation) sans conflits, et pour respecter le principe de séparation des responsabilités. Chaque chaîne a ses propres tables, son propre compte MySQL, son propre dossier.

**Q3 : Comment les deux chaînes se synchronisent-elles ?**
Via la colonne `needs_recompute` dans `candidate_profiles`. Le site (B) met cette colonne à 1 quand un profil change. Le moteur (A) surveille cette colonne, recalcule les recommandations, puis la remet à 0.

**Q4 : Pourquoi utiliser Docker Compose ?**
Pour la reproductibilité : n'importe qui peut lancer `docker compose up -d` et obtenir exactement le même environnement (même version de MariaDB, même Python, mêmes dépendances). Plus besoin de configurer XAMPP ou d'installer des dépendances à la main.

**Q5 : Quels sont les trois services Docker ?**
`db` (MariaDB 10.4), `site` (Flask + Waitress, port 5000), `recsys` (Python + scheduler).

**Q6 : Comment les services Docker communiquent-ils entre eux ?**
Via le réseau Docker interne. `site` et `recsys` utilisent le hostname `db` pour se connecter à MariaDB. La base n'expose pas de port externe (pas de `ports:` dans `docker-compose.yml` pour `db`).

**Q7 : Pourquoi Waitress et pas le serveur de développement Flask ?**
Le serveur Flask intégré est mono-thread, non sécurisé, non recommandé en production. Waitress est un serveur WSGI multi-thread, stable, sans dépendances système (contrairement à gunicorn qui est Linux-only).

**Q8 : Qu'est-ce que le pattern Application Factory dans Flask ?**
Au lieu d'une instance globale `app = Flask(__name__)`, on a une fonction `create_app()` qui crée et configure l'application. Avantage : on peut créer plusieurs instances (test, production) avec des configurations différentes.

**Q9 : Qu'est-ce qu'un Blueprint Flask ?**
Un Blueprint est un composant modulaire de Flask : il regroupe routes, templates et formulaires liés à une fonctionnalité. Le projet a 10 blueprints : auth, profile, reco, offers, admin, cv, alerts, company, competences, main.

**Q10 : Comment la base de données est-elle accédée depuis Flask ?**
Via SQLAlchemy avec des paramètres liés. Le fichier `site/app/db.py` expose `query_all`, `query_one`, et `execute`. Toutes les requêtes utilisent `text(sql)` avec `**params` (jamais de concaténation).

**Q11 : Quelle est la différence entre `app_site` et `app_reco` ?**
Ce sont deux comptes MySQL distincts avec des permissions minimales. `app_site` peut lire et écrire ses tables (users, profiles, feedback...) mais pas les tables de A. `app_reco` peut lire et écrire ses tables (recommendations, embeddings...) mais pas les tables de B.

**Q12 : Comment les secrets sont-ils gérés ?**
Via des fichiers `.env` chargés par `python-dotenv`. Ces fichiers ne sont jamais dans Git (`.gitignore`). En production Docker, `docker.env` est utilisé par `recsys`.

**Q13 : Comment les migrations de schéma fonctionnent-elles ?**
Un fichier `db/migrations/NNN_titre.sql` est créé pour chaque modification. Il est relu par les deux chaînes avant application. Exemple : `001_add_confidence.sql` a ajouté la colonne `confidence` à `recommendations`.

**Q14 : Qu'est-ce que l'audit_log ?**
Une table qui enregistre les actions sensibles effectuées par les administrateurs (désactivation de compte, suppression d'offre...). Permet de tracer qui a fait quoi et quand.

**Q15 : Comment est géré le déploiement en production ?**
Docker Compose suffit. `docker compose up -d` lance les 3 services. Les données MySQL sont persistées dans un volume Docker. Les logs sont accessibles via `docker compose logs -f`.

---

## PARTIE 2 — Authentification et sécurité (Q16–Q30)

**Q16 : Comment les mots de passe sont-ils stockés ?**
Via `werkzeug.security.generate_password_hash` qui utilise bcrypt avec sel aléatoire. Jamais en clair. La vérification se fait avec `check_password_hash`.

**Q17 : Qu'est-ce que le CSRF et comment est-il protégé ?**
CSRF (Cross-Site Request Forgery) : une attaque où un site malveillant envoie des requêtes au nom d'un utilisateur connecté. Flask-WTF génère un token unique par session, inclus dans chaque formulaire POST. Le serveur vérifie ce token avant de traiter la requête.

**Q18 : Qu'est-ce que le rate limiting et comment est-il configuré ?**
Flask-Limiter limite le nombre de requêtes. Sur la route de connexion : 20 tentatives POST par 15 minutes. Prévient les attaques par force brute.

**Q19 : Comment fonctionnent les tokens de vérification d'e-mail ?**
`itsdangerous.URLSafeTimedSerializer` génère un token signé avec la clé secrète Flask. Le token contient l'adresse e-mail et expire après 1 heure. Impossible à falsifier sans la clé secrète.

**Q20 : Qu'est-ce que le décorateur `@role_required` ?**
Défini dans `site/app/security.py`. Vérifie que l'utilisateur est connecté ET que son rôle est dans la liste autorisée. Retourne une redirection vers la connexion si non connecté, ou HTTP 403 si rôle insuffisant.

**Q21 : Quels headers HTTP de sécurité sont ajoutés ?**
Via `@app.after_request` dans `__init__.py` :
- `Content-Security-Policy` : empêche le chargement de ressources externes non autorisées
- `X-Frame-Options: DENY` : empêche le clickjacking (affichage dans une iframe)
- `X-Content-Type-Options: nosniff` : empêche le MIME-sniffing
- `Referrer-Policy: strict-origin-when-cross-origin`

**Q22 : Qu'est-ce que le clickjacking ?**
Une attaque où un site malveillant affiche votre site dans une iframe invisible et vous fait cliquer sur des éléments sans le savoir. `X-Frame-Options: DENY` empêche le site d'être affiché dans une iframe.

**Q23 : Comment Flask-Login gère-t-il les sessions ?**
Il stocke l'ID de l'utilisateur dans un cookie de session signé. À chaque requête, la fonction `load_user` est appelée avec cet ID pour récupérer l'utilisateur depuis la base. `@login_required` vérifie que la session est active.

**Q24 : Qu'est-ce que l'injection SQL et comment est-elle évitée ?**
L'injection SQL consiste à injecter du code SQL malveillant dans une requête (ex : `' OR 1=1 --`). La parade : utiliser des paramètres liés (`WHERE email = :email`) au lieu de concaténer des chaînes. SQLAlchemy garantit l'échappement.

**Q25 : Que se passe-t-il si un utilisateur tente d'accéder à `/admin/` sans être admin ?**
Le décorateur `@role_required("admin")` vérifie le rôle. Si le rôle est `candidat` ou `entreprise`, Flask retourne HTTP 403 (Forbidden).

**Q26 : Comment est géré le reset de mot de passe ?**
1. L'utilisateur demande un reset → token signé envoyé par e-mail
2. Token valide 1 heure (URLSafeTimedSerializer)
3. L'utilisateur clique → formulaire de nouveau mot de passe
4. Nouveau hash sauvegardé en base
5. Même message que l'e-mail existe ou non (ne pas révéler les comptes existants)

**Q27 : Qu'est-ce que la suppression en cascade RGPD ?**
Quand un étudiant supprime son compte (`DELETE FROM users WHERE id = ?`), les FK avec `ON DELETE CASCADE` suppriment automatiquement toutes ses données liées : profil, compétences, langues, expériences, recommandations, feedback...

**Q28 : Comment la photo de profil est-elle sécurisée ?**
La fonction `_photo_magic()` lit les 4 premiers octets du fichier et vérifie la signature magique (JPEG : `\xff\xd8\xff`, PNG : `\x89PNG`). Refuse les fichiers qui ne sont pas JPEG ou PNG même s'ils ont la bonne extension.

**Q29 : Qu'est-ce que la Content Security Policy (CSP) ?**
Un header HTTP qui déclare quelles sources de ressources sont autorisées. Empêche l'exécution de scripts injectés (XSS). La politique du projet est restrictive : seules les ressources du même origine et des CDN connus sont autorisées.

**Q30 : Pourquoi Flask-WTF et pas la validation côté client seulement ?**
La validation côté client (JavaScript) est contournable. Flask-WTF valide les formulaires côté serveur, ce qui est fiable. La protection CSRF est également côté serveur.

---

## PARTIE 3 — Moteur de recommandation (Q31–Q55)

**Q31 : Qu'est-ce que BM25 ?**
Best Match 25 : algorithme de ranking de documents basé sur la fréquence des termes (TF) et la fréquence inverse des documents (IDF). Donne un score élevé aux documents qui contiennent les mots de la requête, ajusté par leur rareté dans le corpus.

**Q32 : Qu'est-ce qu'un embedding sémantique ?**
Une représentation vectorielle d'un texte dans un espace de haute dimension (ex : 384 dimensions pour MiniLM-L6). Les textes de sens proche ont des vecteurs proches (cosinus élevé). Le modèle `sentence-transformers/all-MiniLM-L6-v2` est léger et rapide.

**Q33 : Quelle est la différence entre BM25 et les embeddings ?**
BM25 est lexical : il fait correspondre des mots exacts. Un profil avec "Python" matchera les offres avec "Python". Les embeddings sont sémantiques : "développeur logiciel" sera proche de "software engineer" même sans mots communs.

**Q34 : Pourquoi combiner BM25 et embeddings ?**
Chaque méthode a des forces complémentaires. BM25 est fiable pour les termes techniques précis (noms de langages, outils). Les embeddings capturent les synonymes et les relations sémantiques. La combinaison est plus robuste.

**Q35 : Qu'est-ce que le Rank Reciprocal Fusion (RRF) ?**
Une méthode de fusion de listes de classement. `score_RRF(d) = Σ 1/(k+rang_i(d))` avec k=60. Avantage : robuste aux différences d'échelle. BM25 peut donner des scores de 0 à 20, cosinus de 0 à 1 — RRF ne compare que les rangs.

**Q36 : Pourquoi k=60 dans RRF ?**
Valeur standard de la littérature (Cormack et al., 2009). k contrôle l'importance des premiers rangs. k=60 donne un poids substantiel aux 60 premiers résultats de chaque liste, sans trop pénaliser les résultats en milieu de liste.

**Q37 : Qu'est-ce que MMR (Maximal Marginal Relevance) ?**
Algorithme de sélection de résultats qui équilibre pertinence et diversité. `MMR(d) = λ × score(d) - (1-λ) × max_sim(d, déjà_sélectionnés)`. Évite de recommander 10 offres très similaires.

**Q38 : Que signifie λ = 0.7 dans MMR ?**
70% de poids pour la pertinence, 30% pour la diversité. Réglage empirique : on veut surtout des résultats pertinents, avec un peu de diversité. λ=1.0 serait pur ranking, λ=0.0 serait pure diversité.

**Q39 : Qu'est-ce que la précision P@5 ?**
Precision at 5 : proportion d'offres pertinentes parmi les 5 premières recommandations. P@5 = 0.91 signifie qu'en moyenne, 4.55 des 5 premières offres sont pertinentes.

**Q40 : Qu'est-ce que le nDCG@5 ?**
Normalized Discounted Cumulative Gain at 5. Mesure la qualité du classement : une offre pertinente en position 1 vaut plus qu'en position 5. nDCG=0.851 est très bon (1.0 = classement parfait).

**Q41 : Comment est définie la pertinence pour l'évaluation ?**
Via les retours utilisateurs dans la table `corrections`. Un clic "Pertinent" = pertinence 1, un clic "Pas intéressé" = pertinence 0. Sur 20 profils test avec au moins 5 retours chacun.

**Q42 : Qu'est-ce que la couverture = 1.0 ?**
100% des offres du corpus peuvent être recommandées à au moins un profil. Cela signifie que le moteur n'a pas de biais vers un sous-ensemble d'offres.

**Q43 : Comment fonctionne le scheduler en Docker ?**
`recsys/jobs/scheduler.py` tourne en boucle infinie, vérifiant toutes les 10 secondes quels jobs sont "dûs" selon leurs intervalles. Lance chaque job comme un sous-processus Python. Un job qui échoue n'arrête pas les autres.

**Q44 : Qu'est-ce que le verrou MySQL GET_LOCK ?**
`SELECT GET_LOCK('recompute_profiles', 0)` acquiert un verrou nommé MySQL. Si une autre exécution du script tient déjà le verrou, `GET_LOCK` retourne 0 et le script s'arrête proprement. Évite deux exécutions concurrentes qui écraseraient mutuellement leurs résultats.

**Q45 : Qu'est-ce que la calibration de confiance ?**
La calibration vérifie que les scores de confiance correspondent à la réalité. Si confidence=0.8, 80% des offres avec ce score devraient être pertinentes. La régression isotonique ajuste les scores bruts pour qu'ils soient bien calibrés.

**Q46 : Qu'est-ce que la régression isotonique ?**
Un algorithme de lissage qui ajuste une courbe pour qu'elle soit monotone (toujours croissante). Utilisé ici pour mapper les scores bruts du modèle vers des probabilités bien calibrées. Entraîné sur les retours utilisateurs.

**Q47 : Qu'est-ce que le cold-start problem ?**
Un nouveau profil sans historique de retours n'a pas de données de calibration. Le moteur retourne quand même des recommandations (basées sur les compétences déclarées) mais avec une confiance moins précise.

**Q48 : Comment les embeddings des offres sont-ils stockés ?**
Dans la table `offer_embeddings` (écrite par A) sous forme de BLOB sérialisé (numpy array). Ils sont calculés une seule fois lors de l'extraction et réutilisés à chaque recalcul.

**Q49 : Qu'est-ce que le job `extract_offer_skills` ?**
Il prend les nouvelles offres importées, en extrait les compétences (parsing du texte), calcule leurs embeddings, et les stocke en base. Tourne toutes les 10 minutes.

**Q50 : Qu'est-ce que le job `refresh_gaps` ?**
Recalcule les poids IDF (qui changent avec l'ajout de nouvelles offres) et relance le recalcul de toutes les recommandations. Tourne une fois par semaine pour garder les scores à jour.

**Q51 : Qu'est-ce que les `skill_gaps` ?**
Pour chaque paire (profil, offre recommandée), la table `skill_gaps` stocke les compétences manquantes. Affiché dans l'explication "△ À acquérir" sur la page des recommandations.

**Q52 : Comment est mesurée l'efficacité du MMR ?**
En comparant la diversité des résultats avec et sans MMR. La diversité est mesurée par la similarité cosinus moyenne entre les recommandations : avec MMR, les paires de recommandations sont moins similaires entre elles.

**Q53 : Que contient le JSON `explanation` dans `recommendations` ?**
```json
{
  "common_skills": ["Python", "SQL", "Machine Learning"],
  "missing_skills": ["Docker", "Kubernetes"]
}
```
Ces listes sont calculées par comparaison des compétences du profil et des compétences de l'offre.

**Q54 : Comment le moteur gère-t-il les profils sans compétences ?**
Si un profil n'a aucune compétence ni métier visé, le moteur ne peut pas calculer de score. Il retourne une liste vide. Le site affiche alors "Vos recommandations sont en cours de calcul" et invite à compléter le profil.

**Q55 : Quelle est la complexité du calcul des recommandations ?**
O(n) pour le scoring (calcul vectoriel sur toutes les offres), O(n log n) pour le tri, O(k²) pour MMR (k = taille de la liste, typiquement 10). En pratique, avec numpy/scipy vectorisé, très rapide même pour 50 000 offres.

---

## PARTIE 4 — Site Web et UX (Q56–Q75)

**Q56 : Comment est calculé le score de complétion du profil ?**
Dans `profile/routes.py`, `_completion_score()` ajoute des points : métiers visés (+20), compétences (+30), langues (+10), expériences (+20), localisation (+10), niveau d'études (+10). Total possible : 100%.

**Q57 : Comment fonctionnent les blocs dynamiques du profil (compétences, expériences) ?**
Les données sont encodées en JSON dans des champs cachés du formulaire (`skills_json`, `experiences_json`...). JavaScript gère l'ajout/suppression côté client. À la soumission, Flask parse le JSON et effectue les INSERT/DELETE/UPDATE nécessaires.

**Q58 : Comment l'autocomplétion des compétences fonctionne-t-elle ?**
La route `/profil/api/skills?q=py` interroge la table `skills_ref` avec `LIKE 'py%'` et retourne un JSON de 10 résultats. JavaScript affiche un dropdown. L'ID de la compétence (pas le label) est stocké dans le profil.

**Q59 : Pourquoi stocker l'ID de la compétence et non le label ?**
Pour la normalisation : deux profils avec "Python" et "python" référencent le même ID dans `skills_ref`. Cela permet des correspondances exactes avec les offres qui utilisent le même référentiel.

**Q60 : Qu'est-ce que la transaction atomique dans la sauvegarde du profil ?**
Dans `profile/routes.py`, `with engine.begin() as conn:` englobe toutes les opérations (UPDATE profil, DELETE/INSERT compétences, langues, expériences, métiers). Si une opération échoue, toutes sont annulées (rollback). Le profil ne peut pas être partiellement sauvegardé.

**Q61 : Comment les offres rejetées sont-elles exclues des recommandations ?**
Dans la requête SQL de `reco/routes.py` :
```sql
AND NOT EXISTS (
    SELECT 1 FROM feedback_events fe
    WHERE fe.profile_id = r.profile_id
    AND fe.offer_id = r.offer_id
    AND fe.event_type = 'rejet'
)
```
Les offres rejetées restent en base (pour l'entraînement du modèle) mais ne sont plus affichées.

**Q62 : Que se passe-t-il côté base quand l'étudiant clique "Pas intéressé" ?**
1. INSERT dans `feedback_events` (event_type='rejet')
2. INSERT dans `corrections` (relevance=0, confidence_shown=valeur affichée)
3. UPDATE `candidate_profiles` SET `needs_recompute=1`
4. Flash message "Offre masquée"
5. Redirect vers la liste (l'offre n'apparaît plus)

**Q63 : Que se passe-t-il côté base quand l'étudiant clique "Pertinent" ?**
INSERT dans `corrections` (relevance=1, confidence_shown=valeur affichée). Pas de redirection, pas de suppression de l'offre. La correction sert à améliorer la calibration du modèle.

**Q64 : Comment le badge de confiance est-il déterminé ?**
Dans le template Jinja2 : `confidence >= 0.7` → badge vert "confiance élevée", `>= 0.4` → orange "confiance moyenne", sinon gris "confiance faible". La valeur `confidence` vient de la colonne `recommendations.confidence`.

**Q65 : Comment le score de correspondance (%) est-il calculé ?**
`pct = (r.score * 100) | round | int`. Si score ≥ 0.7 → vert, ≥ 0.4 → orange, sinon gris. Le score est la similarité cosinus entre l'embedding du profil et celui de l'offre, entre 0 et 1.

**Q66 : Qu'est-ce que le message "en cours de calcul" ?**
Affiché quand `recos` est vide mais `needs_recompute=1` (ou profil incomplet). La requête SQL n'a retourné aucune recommandation valide. Le scheduler recalculera dans les prochaines 2 minutes.

**Q67 : Comment le CV PDF est-il généré ?**
ReportLab génère un PDF à partir des données du profil (compétences, expériences, langues, niveaux). La route `/cv/telecharger` crée le PDF en mémoire et le retourne comme `application/pdf` avec un header `Content-Disposition: attachment`.

**Q68 : Comment les alertes e-mail fonctionnent-elles ?**
L'étudiant configure des alertes (mots-clés, contrat, ville). Quand `extract_offer_skills` importe de nouvelles offres, il compare les offres aux alertes configurées et envoie un e-mail via Flask-Mail si une correspondance est trouvée.

**Q69 : Comment est gérée la visibilité du profil ?**
Le champ `visibility` peut être `prive` (par défaut) ou `visible`. Si `visible`, un consentement explicite (`consent_at`) est requis. Les entreprises ne peuvent voir que les profils `visible` avec consentement.

**Q70 : Qu'est-ce que l'export RGPD ?**
La route `/profil/mes-donnees/export` génère un JSON de toutes les données de l'utilisateur : compte, profil, compétences, langues, expériences, métiers visés. Téléchargeable comme `mes_donnees.json`. Conformité avec l'article 20 du RGPD (portabilité des données).

**Q71 : Comment un admin désactive-t-il un compte ?**
Via l'interface admin, qui met `users.is_active = 0`. Lors de la connexion, `auth/routes.py` vérifie `if not user.is_active` et affiche "Ce compte est désactivé". L'utilisateur ne peut pas se connecter.

**Q72 : Comment les entreprises publient-elles des offres ?**
Via leur espace entreprise. Les offres sont d'abord à l'état `brouillon`, puis `publiee` après validation admin. Seules les offres `publiee` apparaissent dans les recommandations et le catalogue.

**Q73 : Qu'est-ce que le `profile_version` / `computed_version` ?**
`profile_version` est incrémenté à chaque modification du profil. Après le calcul, le moteur écrit `computed_version = profile_version`. Si `profile_version > computed_version`, le profil a été modifié depuis le dernier calcul → les recommandations actuelles ne sont plus à jour.

**Q74 : Pourquoi les tooltips Bootstrap sur les badges ?**
Pour expliquer ce que signifient les badges (confidence, score) sans surcharger l'interface. L'info-bulle "Probabilité élevée que cette offre soit pertinente" apparaît au survol. Initialisé via `new bootstrap.Tooltip(el)` dans `extra_scripts`.

**Q75 : Comment la page des offres gère-t-elle le filtrage ?**
Via des paramètres GET (`?contrat=stage&ville=Rabat&q=python`). La route `/offres/` construit dynamiquement la requête SQL avec les filtres actifs. Pagination via `LIMIT` et `OFFSET`.

---

## PARTIE 5 — Tests, qualité, déploiement (Q76–Q100)

**Q76 : Comment est structurée la suite de tests Flask ?**
`site/tests/` avec pytest. `conftest.py` crée une app Flask de test avec une base de test dédiée. Fixtures pour créer des utilisateurs, des profils, des offres. Tests d'intégration : vérifient les routes HTTP (status codes, redirections, contenu HTML).

**Q77 : Comment tester les routes protégées par `@login_required` ?**
Via le client de test Flask : `with client.session_transaction() as sess: sess['_user_id'] = str(user_id)`. Ou via un helper qui fait une vraie connexion et garde le cookie de session.

**Q78 : Qu'est-ce qu'un test d'intégration vs un test unitaire ?**
Unitaire : teste une fonction isolée (ex : `_completion_score()`). Intégration : teste une route complète avec accès à la base (ex : POST `/auth/inscription` → vérifier que l'utilisateur est créé en base).

**Q79 : Comment les tests du scheduler sont-ils écrits sans base de données ?**
La fonction `due_jobs(now, last_run)` ne dépend pas de la base. Elle est testée en passant des timestamps simulés. `test_scheduler.py` vérifie que les bons jobs sont sélectionnés selon le temps écoulé.

**Q80 : Comment sont gérés les tests en isolation (ne pas polluer la base de prod) ?**
Le `.env` de test pointe vers une base différente (ex : `etudiants_test`). Ou : chaque test utilise une transaction annulée à la fin (rollback fixture). La base de production n'est jamais touchée pendant les tests.

**Q81 : Comment vérifier que `P@5=0.91` est fiable ?**
Le jeu de test (20 profils, chacun avec ≥5 retours explicites) est séparé du jeu d'entraînement de la calibration. Les métriques sont calculées par `python -m src.evaluate` et jamais estimées à la main.

**Q82 : Comment debugger si les recommandations ne se mettent pas à jour ?**
1. Vérifier `needs_recompute` dans la base : `SELECT needs_recompute FROM candidate_profiles WHERE id=?`
2. Vérifier les logs du scheduler : `docker compose logs recsys`
3. Vérifier `computed_at` dans `recommendations`
4. Lancer manuellement : `python -m jobs.recompute_profiles --profile <id>`

**Q83 : Que fait `git pull --rebase` avant le push ?**
Récupère les commits distants et rejoue les commits locaux par-dessus, au lieu de créer un commit de merge. Garde un historique linéaire. Si conflit, Git s'arrête et demande de résoudre avant de continuer.

**Q84 : Pourquoi jamais `git push --force` ?**
`--force` écrase l'historique distant. Si quelqu'un d'autre a poussé entre-temps, ses commits sont perdus. Sur un projet collaboratif, c'est interdit sauf cas très exceptionnels avec l'accord de tous.

**Q85 : Comment est géré le fichier `.env` en production ?**
Il est créé manuellement sur le serveur, jamais téléchargé depuis Git. `docker-compose.yml` le charge via `env_file: .env`. Un exemple `.env.example` (sans vraies valeurs) est dans Git pour documenter les variables requises.

**Q86 : Qu'est-ce que le healthcheck Docker pour `db` ?**
```yaml
healthcheck:
  test: ["CMD", "mysqladmin", "ping", "-h", "localhost"]
  interval: 10s
  retries: 5
```
Le service `site` attend que `db` passe le healthcheck avant de démarrer (via `depends_on: db: condition: service_healthy`). Évite le crash si Flask démarre avant que MySQL soit prêt.

**Q87 : Comment les volumes Docker assurent-ils la persistance ?**
Le volume `db_data` est monté dans `/var/lib/mysql` du conteneur `db`. Les données MySQL sont sur le disque hôte, pas dans le conteneur. `docker compose down` arrête les conteneurs sans supprimer les données. `docker compose down -v` supprime aussi les volumes (perte de données).

**Q88 : Comment tester la plateforme avec des données de démo ?**
`docker compose exec db mysql -u root -p etudiants < db/seed_demo.sql` (ou équivalent). Le fichier `seed_demo.sql` contient des utilisateurs, profils, offres et recommandations fictives pour une démo.

**Q89 : Comment voir les logs de tous les services ?**
`docker compose logs -f` : flux en temps réel de tous les services. `docker compose logs site` : logs du site uniquement. `docker compose logs recsys` : logs du scheduler.

**Q90 : Qu'est-ce que la licence Kaggle du jeu de données ?**
Les données d'offres viennent d'un jeu Kaggle vérifié pour usage académique non-commercial. La licence interdit le scraping de nouveaux sites sans autorisation explicite. Le projet n'utilise que le jeu fourni.

**Q91 : Comment est versionnée la base de données ?**
Via les fichiers `db/migrations/NNN_titre.sql`. La version actuelle peut être vérifiée en regardant quelles migrations ont été appliquées. Pas de système d'ORM migrations (Alembic) — migrations manuelles adaptées à la contrainte de collaboration deux chaînes.

**Q92 : Pourquoi `pool_pre_ping=True` dans SQLAlchemy ?**
Évite les erreurs "MySQL server has gone away" quand une connexion du pool est restée ouverte trop longtemps. Avant chaque utilisation, SQLAlchemy fait un ping pour vérifier que la connexion est encore vivante.

**Q93 : Comment déployer sur un vrai serveur Linux ?**
1. Installer Docker et docker-compose
2. Cloner le repo : `git clone ...`
3. Créer `.env` et `recsys/docker.env`
4. `docker compose up -d`
5. Configurer un reverse proxy Nginx sur le port 5000
6. Configurer SSL avec Let's Encrypt

**Q94 : Comment monitorer le planificateur en production ?**
Les logs du scheduler sont dans `recsys/logs/recompute_profiles.log` (dans le conteneur) et dans la sortie standard (visible via `docker compose logs recsys`). Chaque passage du scheduler loggue : heure, profils traités, durée, erreurs.

**Q95 : Que faire si le scheduler produit 0 recommandations pour un profil ?**
Vérifier : (1) le profil a des compétences ou des métiers visés ? (2) les offres ont leurs embeddings calculés ? (3) les logs indiquent-ils une erreur ? Lancer `python -m jobs.recompute_profiles --profile <id>` manuellement et observer la sortie.

**Q96 : Quelle est la taille approximative des embeddings en base ?**
Un embedding MiniLM-L6-v2 = 384 flottants × 4 octets = ~1.5 KB par document. Pour 50 000 offres : ~75 MB. Pour 1 000 profils : ~1.5 MB. Stocké en BLOB dans `offer_embeddings` et `profile_embeddings`.

**Q97 : Comment est géré l'ajout de nouvelles compétences au référentiel ?**
La table `skills_ref` contient les compétences normalisées (label_fr, label_en). Nouvelles compétences ajoutées via un fichier de migration ou un script d'import. L'autocomplétion du profil interroge cette table.

**Q98 : Quelle est la stratégie de sauvegarde des données ?**
En production : backup quotidien du volume Docker `db_data` via `mysqldump`. Le code est dans Git. Les modèles entraînés sont dans `recsys/models/` (si présents) ou recalculables. Les `.env` sont stockés séparément (gestionnaire de secrets).

**Q99 : Comment la plateforme passerait-elle à l'échelle ?**
- Remplacer Waitress par gunicorn (Linux) avec plusieurs workers
- Mettre en cache Redis pour les embeddings fréquents
- Séparer DB sur un serveur dédié avec réplication
- Load balancer devant plusieurs instances du site
- Mais pour la taille actuelle (< 10 000 utilisateurs), l'architecture actuelle suffit largement.

**Q100 : Quelle est la prochaine évolution naturelle du moteur ?**
Apprentissage par renforcement : utiliser le ratio de clics "Pertinent" / "Pas intéressé" pour ajuster les poids du RRF automatiquement. Ou filtrage collaboratif : "les étudiants avec un profil similaire au tien ont apprécié ces offres". Ces évolutions nécessitent plus de données d'historique.
