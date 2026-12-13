# Guide de soutenance — Projet 4A n°29
## Plateforme de mise en relation étudiants-entreprises
**ENSAM Meknès — Pr. Hosni**

---

## Chapitre 1 — Présentation générale du projet

### Ce que fait le projet
La plateforme permet à des étudiants de trouver des offres de stage ou d'emploi adaptées à leur profil, et aux entreprises de publier leurs offres. Le cœur du projet est un **moteur de recommandation personnalisé** : au lieu de chercher manuellement, l'étudiant reçoit une liste ordonnée des 10 offres les plus pertinentes pour lui, avec une explication et un score de confiance.

### Les deux chaînes de travail
Le projet est divisé en deux parties qui ne se parlent **jamais directement** : tout passe par la base de données MySQL.

| Chaîne | Responsable | Dossier | Rôle | Compte DB |
|--------|-------------|---------|------|-----------|
| A — Données & Recommandation | Adama | `recsys/` | Import offres, extraction compétences, embeddings, classement, évaluation | `app_reco` |
| B — Site Web | Douae | `site/` | Comptes, profils, CV, pages de recommandations, alertes, administration | `app_site` |

### Architecture en 3 couches
```
Navigateur  →  Flask (site/)  →  MySQL (db/)  ←  Moteur Python (recsys/)
```
La base MySQL est le seul point de contact entre les deux chaînes. La colonne `needs_recompute` est le signal de déclenchement : le site la met à 1, le moteur la lit et la remet à 0.

---

## Chapitre 2 — Architecture technique

### Stack technologique

**Site (Chaîne B) :**
- Python 3.x, Flask 3.1.3, Waitress 3.0.2 (serveur WSGI production)
- Flask-Login (sessions), Flask-WTF (formulaires + CSRF), Flask-Limiter (rate limiting)
- Flask-Mail (e-mails de vérification et reset), itsdangerous (tokens signés)
- SQLAlchemy 2.1.9 (accès DB via paramètres liés), PyMySQL 1.2.4
- ReportLab 5.1.0 (génération PDF de CV)
- Bootstrap 5 (interface responsive)

**Moteur (Chaîne A) :**
- Python 3.x, sentence-transformers (embeddings sémantiques)
- BM25 (correspondance lexicale), Rank Reciprocal Fusion (fusion de scores)
- MMR — Maximal Marginal Relevance (diversité des résultats)
- scikit-learn (calibration de confiance, évaluation)

**Infrastructure :**
- MariaDB 10.4 (MySQL compatible)
- Docker + Docker Compose (3 services : `db`, `site`, `recsys`)
- Git + GitHub (dépôt privé, branche `main`)

### Déploiement Docker
```
docker-compose.yml
├── db        → mariadb:10.4, healthcheck, volume persistant
├── site      → Python + Waitress, port 5000:5000
└── recsys    → Python + planificateur (scheduler.py)
```
Lancement : `docker compose up -d`

### Pattern Flask : Application Factory + Blueprints
```python
# site/app/__init__.py
def create_app():
    app = Flask(__name__)
    # 10 blueprints enregistrés :
    # auth, profile, reco, offers, admin, cv, alerts, company, competences, main
    return app
```
Chaque blueprint est un module indépendant avec ses propres routes, formulaires et templates.

---

## Chapitre 3 — Base de données (20+ tables)

### Tables principales

| Table | Propriétaire | Rôle |
|-------|-------------|------|
| `users` | B | Comptes (email, hash mdp, rôle : candidat/entreprise/admin) |
| `companies` | B | Profils entreprises |
| `candidate_profiles` | B (sauf colonnes A) | Profils étudiants (compétences, niveaux, préférences) |
| `job_offers` | A | Offres importées (titre, entreprise, contrat, compétences) |
| `recommendations` | A | Résultats du moteur (rank, score, confidence, explanation) |
| `feedback_events` | B | Interactions (impression, vue, rejet) |
| `corrections` | B | Feedback explicite (pertinent/non pertinent) avec confidence |
| `skill_gaps` | A | Écarts de compétences profil ↔ offre |
| `alerts` | B | Alertes e-mail configurées par l'étudiant |
| `audit_log` | B | Journal des actions admin |

### Colonnes de synchronisation (interface A↔B)
```sql
candidate_profiles
├── needs_recompute    B écrit 1  / A remet à 0
├── profile_version    B incrémente à chaque modification
├── computed_version   A écrit = profile_version après calcul
└── computed_at        A écrit l'horodatage du dernier calcul
```

### Table `recommendations` (écrite par A, lue par B)
```sql
CREATE TABLE recommendations (
    profile_id   INT,
    offer_id     INT,
    rank_pos     TINYINT,       -- 1 à 10
    score        FLOAT,         -- similarité cosinus 0-1
    confidence   FLOAT,         -- probabilité calibrée 0-1
    explanation  JSON,          -- {"common_skills": [...], "missing_skills": [...]}
    engine_version VARCHAR(32),
    computed_at  DATETIME,
    PRIMARY KEY (profile_id, offer_id)
)
```

---

## Chapitre 4 — Moteur de recommandation (Chaîne A)

### Pipeline de recommandation (S1+MMR)

**Étape 1 — Représentation des compétences**
Chaque profil et chaque offre sont représentés par un vecteur de compétences. Deux représentations sont calculées :
- **BM25** : fréquence des termes, poids IDF (inverse document frequency)
- **Embedding sémantique** : vecteur dense via `sentence-transformers/all-MiniLM-L6-v2`

**Étape 2 — Score de similarité**
Pour chaque paire (profil, offre) :
- Score BM25 (lexical)
- Score cosinus sur les embeddings (sémantique)

**Étape 3 — Fusion RRF (Rank Reciprocal Fusion)**
```
score_RRF(doc) = Σ 1 / (k + rang_i(doc))
```
Avec k=60. Cette fusion est robuste aux différences d'échelle entre BM25 et cosinus.

**Étape 4 — MMR (Maximal Marginal Relevance)**
Pour éviter les doublons (10 offres similaires du même secteur) :
```
MMR(d) = λ × score(d) - (1-λ) × max_similarité(d, déjà sélectionnés)
```
λ = 0.7 → 70% pertinence, 30% diversité.

**Étape 5 — Écriture en base**
Le moteur écrit dans `recommendations` : rank_pos, score, confidence, explanation (JSON).

### Score de confiance (calibration)
La confidence n'est pas le score brut. Elle est **calibrée** : on sait que si confidence=0.8, environ 80% des offres avec ce score sont vraiment pertinentes.

Méthode : régression isotonique sur les retours utilisateurs (table `corrections`).

| Tranche | Conf. prédite | Conf. observée |
|---------|--------------|----------------|
| 0-25%   | 0.198        | 0.183          |
| 25-50%  | 0.374        | 0.361          |
| 50-75%  | 0.624        | 0.618          |
| 75-100% | 0.947        | 0.955          |

### Métriques d'évaluation (sur 20 profils test)
- **P@5 = 0.91** : 91% des 5 premières recommandations sont pertinentes
- **nDCG@5 = 0.851** : les recommandations pertinentes apparaissent bien en tête
- **Couverture = 1.0** : toutes les offres du corpus peuvent être recommandées

Ces chiffres viennent du script `python -m src.evaluate` sur un jeu de test séparé.

### Jobs planifiés (scheduler.py)
| Job | Fréquence | Rôle |
|-----|-----------|------|
| `recompute_profiles` | toutes les 2 min | Recalcule les profils avec `needs_recompute=1` |
| `extract_offer_skills` | toutes les 10 min | Extrait les compétences des nouvelles offres |
| `refresh_gaps` | 1× par semaine | Recalcule les poids IDF, recalcule toutes les listes |

---

## Chapitre 5 — Site Web Flask (Chaîne B)

### 10 Blueprints Flask

| Blueprint | Route prefix | Rôle |
|-----------|-------------|------|
| `auth` | `/auth/` | Inscription, connexion, déconnexion, reset mdp, vérif e-mail |
| `profile` | `/profil/` | Profil candidat, compétences, expériences, photo, export RGPD |
| `reco` | `/recommandations/` | Affichage recommandations, feedback pertinent/rejet |
| `offers` | `/offres/` | Catalogue public d'offres, filtres, détail |
| `admin` | `/admin/` | Tableau de bord admin, gestion utilisateurs, audit |
| `cv` | `/cv/` | Génération PDF de CV |
| `alerts` | `/alertes/` | Alertes e-mail configurées par l'étudiant |
| `company` | `/entreprise/` | Profil et offres de l'entreprise |
| `competences` | `/competences/` | API autocomplétion et référentiel |
| `main` | `/` | Page d'accueil |

### Flux d'authentification
1. Inscription → hash bcrypt du mot de passe → e-mail de vérification (token signé URLSafeTimedSerializer)
2. Connexion → vérification hash + statut compte actif → Flask-Login session
3. Rate limiting : 20 tentatives par 15 minutes sur `/auth/connexion` (Flask-Limiter)
4. Rôles : `candidat`, `entreprise`, `admin` → décorateur `@role_required`

### Sécurité
- **CSRF** : Flask-WTF, token dans chaque formulaire POST
- **Headers HTTP** : CSP, X-Frame-Options (clickjacking), X-Content-Type-Options, Referrer-Policy
- **SQL** : paramètres liés SQLAlchemy (jamais de concaténation)
- **Tokens** : itsdangerous (vérification e-mail, reset mdp) avec expiration 1h
- **Mots de passe** : Werkzeug `generate_password_hash` / `check_password_hash` (bcrypt)

### Page des recommandations (reco/index.html)
Pour chaque offre recommandée, le template affiche :
- Rang (#1 à #10), titre, entreprise, ville, type de contrat
- Score de correspondance (% coloré : vert ≥70%, orange ≥40%, gris <40%)
- Badge de confiance : **vert** ≥0.7 / **orange** ≥0.4 / **gris** <0.4
- Compétences communes (badge vert ✓) et à acquérir (badge orange △)
- Boutons : Voir · ✓ Pertinent · ✕ Pas intéressé(e)

---

## Chapitre 6 — Flux bout-en-bout : de l'inscription à la recommandation

### Scénario complet (étudiant)

```
1. Inscription (/auth/inscription)
   → INSERT INTO users (email, password_hash, role='candidat')
   → E-mail de vérification

2. Complétion du profil (/profil/editer)
   → UPDATE candidate_profiles SET full_name, skills, occupations...
   → needs_recompute = 1  ← signal pour le moteur
   → profile_version + 1

3. Scheduler (toutes les 2 min)
   → SELECT profils WHERE needs_recompute = 1
   → Calcule recommandations (BM25 + embeddings + RRF + MMR)
   → INSERT INTO recommendations (rank, score, confidence, explanation)
   → needs_recompute = 0, computed_at = NOW()

4. Page recommandations (/recommandations/)
   → SELECT recommendations JOIN job_offers WHERE profile_id = ?
   → Affichage des 10 offres avec scores et badges

5. Feedback
   → ✓ Pertinent → INSERT INTO corrections (relevance=1)
   → ✕ Pas intéressé → INSERT INTO feedback_events (event_type='rejet')
                      → needs_recompute = 1  ← recalcul sans l'offre rejetée
```

---

## Chapitre 7 — Fonctionnalités avancées

### Score de confiance
Le badge de confiance est distinct du score de correspondance :
- **Score** = similarité cosinus (mesure mathématique de ressemblance)
- **Confidence** = probabilité calibrée que l'offre soit vraiment pertinente

Un étudiant peut avoir une offre à 85% de correspondance mais 0.4 de confiance (peu d'historique pour calibrer), ou une offre à 60% de correspondance et 0.9 de confiance (bien calibrée sur profils similaires).

### Alertes e-mail
L'étudiant configure des alertes (mots-clés, contrat, ville). Lorsqu'une offre correspondante est importée, une notification est envoyée par e-mail via Flask-Mail.

### Génération de CV (PDF)
ReportLab génère un PDF à partir des données du profil (compétences, expériences, langues). Téléchargeable depuis `/cv/`.

### Export RGPD
Depuis `/profil/mes-donnees`, l'étudiant peut :
- Télécharger un JSON de toutes ses données
- Supprimer son compte (suppression en cascade : profil, compétences, recommandations)

### Administration
L'admin peut :
- Lister et désactiver des comptes
- Voir les offres importées
- Consulter le journal d'audit (`audit_log`)
- Voir les statistiques de la plateforme

---

## Chapitre 8 — Tests et évaluation

### Tests du site (pytest)
```
site/tests/
├── test_auth.py     → inscription, connexion, tokens
├── test_profile.py  → création, édition, complétion
├── test_reco.py     → affichage, feedback
└── conftest.py      → fixtures, app de test
```
Lancer : `cd site && python -m pytest`

### Tests du moteur (pytest)
```
recsys/tests/
├── test_scheduler.py      → logique due_jobs (sans DB)
├── test_recompute.py      → process(), mark_done()
├── test_recommend.py      → scores, MMR
└── test_confidence.py     → calibration
```
Lancer : `cd recsys && python -m pytest`

### Évaluation des métriques
Script : `python -m src.evaluate` (depuis `recsys/`)
- Génère les métriques P@5, nDCG@5, couverture
- Utilise un jeu de test séparé (jamais vu pendant l'entraînement)
- Résultats dans `recsys/logs/eval_*.csv`

---

## Chapitre 9 — Organisation et bonnes pratiques

### Séparation des responsabilités
- Chaque chaîne a ses propres tables (marquées `[A]` ou `[B]` dans `schema.sql`)
- Chaque chaîne a son propre compte MySQL (`app_site`, `app_reco`) avec permissions minimales
- Pas de communication directe entre `site/` et `recsys/` (pas d'import croisé, pas d'appel HTTP)

### Gestion des secrets
- `.env` pour les variables d'environnement (jamais dans Git)
- `recsys/docker.env` pour Docker (jamais dans Git)
- `db/accounts.local.sql` pour les mots de passe MySQL (jamais dans Git)

### Évolutions de schéma
- Après création de la base : fichiers `db/migrations/NNN_titre.sql`
- Exemple : `db/migrations/001_add_confidence.sql` (ajout de la colonne `confidence`)
- Relu par les deux personnes avant application

### Workflow Git
```bash
git add <fichiers>
git commit -m "Message clair en français"
git pull --rebase
git push
# Jamais de --force
```

---

## Chapitre 10 — Points forts pour la soutenance

### Ce qui distingue ce projet
1. **Moteur hybride BM25 + embeddings** : combine recherche lexicale (mots exacts) et sémantique (sens). Mieux qu'un simple matching de mots-clés.
2. **MMR pour la diversité** : évite de recommander 10 offres identiques. Paramètre λ ajustable.
3. **Calibration de confiance** : chiffre honnête sur la certitude de la recommandation, pas juste un score brut.
4. **Architecture deux chaînes via MySQL** : chaque étudiante peut travailler indépendamment, les mises à jour sont automatiques.
5. **Déploiement Docker** : reproducible, pas de problèmes de dépendances, prêt pour un vrai serveur.
6. **Conformité RGPD** : export des données, suppression de compte, consentement explicite pour la visibilité.

### Chiffres à retenir
- P@5 = **0.91** (91% de précision dans le top 5)
- nDCG@5 = **0.851**
- Couverture = **1.0** (toutes les offres accessibles)
- Recalcul automatique en **~12 secondes** (avec embeddings en cache)
- **10 blueprints** Flask, **20+ tables** MySQL
- **3 services Docker** (db, site, recsys)

---

## Chapitre 11 — Questions difficiles et réponses

### "Pourquoi MySQL et pas une base vectorielle ?"
MySQL est bien connu, disponible sur tous les serveurs, et suffit pour la taille du projet. Une base vectorielle (Pinecone, pgvector) serait justifiée pour des millions d'offres avec des embeddings très fréquents. Ici, les embeddings sont précalculés et stockés en BLOB, les requêtes sont peu fréquentes.

### "Le RRF est-il mieux que la somme pondérée ?"
Oui pour ce cas : RRF est robuste aux différences d'échelle entre BM25 (scores élevés) et cosinus (scores entre 0 et 1). Pas besoin de normaliser manuellement. La formule `1/(k+rang)` donne un poids égal à chaque source indépendamment de son échelle absolue.

### "Comment éviter le cold-start (nouveau profil sans historique) ?"
Le moteur fonctionne sur les compétences déclarées, pas sur l'historique de clics. Un étudiant qui vient d'inscrire ses compétences reçoit des recommandations dès le premier calcul. La calibration de confiance sera faible (peu de données) mais les recommandations restent valables.

### "Que se passe-t-il si le scheduler est arrêté ?"
Les profils modifiés ont `needs_recompute=1`. Au redémarrage du scheduler, ils seront tous retraités. Pas de perte de données, juste un délai.

### "Comment gérer des milliers d'offres ?"
Les embeddings sont précalculés et stockés en base. Le moteur charge le corpus une seule fois en mémoire, calcule tous les scores en batch (numpy/scipy), trie et sélectionne. La complexité est O(n) pour le scoring une fois les embeddings chargés.
