# Guide de navigation dans le code — 20 fichiers clés
## Projet 4A n°29 : Plateforme étudiants-entreprises

---

## Comment lire ce guide
Chaque section présente un fichier clé, son rôle, les lignes les plus importantes, et ce que vous devez être capable d'expliquer lors de la soutenance.

---

## CHAÎNE B — SITE WEB (site/)

### 1. `site/app/__init__.py` — Usine à application Flask

**Rôle :** Point d'entrée de l'application. Crée et configure Flask.

**Lignes importantes :**
```python
def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    
    db.init_app(app)        # SQLAlchemy
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)
    mail.init_app(app)
    
    # 10 blueprints enregistrés
    from app.auth import bp as auth_bp
    app.register_blueprint(auth_bp, url_prefix='/auth')
    # ... (reco, profile, offers, admin, cv, alerts, company, competences, main)
    
    @app.after_request
    def security_headers(response):
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Content-Security-Policy'] = "..."
        return response
```

**À expliquer :** Pourquoi Application Factory ? Avantages des blueprints. Que font chaque extension.

---

### 2. `site/app/db.py` — Accès à la base de données

**Rôle :** Trois fonctions partagées par tous les blueprints pour interroger MySQL.

```python
engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)

def query_all(sql, **params):
    with engine.connect() as c:
        return c.execute(text(sql), params).mappings().all()

def query_one(sql, **params):   # → premier résultat ou None
def execute(sql, **params):     # → pour INSERT/UPDATE/DELETE
```

**À expliquer :** `pool_pre_ping=True` (reconnexion automatique), `text(sql)` (paramètres liés, pas de concaténation), `.mappings()` (accès par nom de colonne).

---

### 3. `site/app/security.py` — Sécurité transversale

**Rôle :** Décorateur `@role_required` et génération/vérification de tokens.

```python
def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for("auth.login"))
            if current_user.role not in roles:
                abort(403)
            return f(*args, **kwargs)
        return wrapped
    return decorator

def generate_token(data, salt):   # → URLSafeTimedSerializer
def verify_token(token, salt, max_age=3600):
```

**À expliquer :** `@wraps(f)` (préserve le nom de la fonction décorée), `abort(403)`, différence entre token et session.

---

### 4. `site/app/auth/routes.py` — Authentification (lignes 1-145)

**Rôle :** Inscription, connexion, déconnexion, reset de mot de passe, vérification e-mail.

**Lignes importantes :**
- L. 56 : `@limiter.limit("20 per 15 minutes", methods=["POST"])` → rate limiting
- L. 68 : `if user is None or not user.check_password(...)` → vérification mdp
- L. 70 : `if not user.is_active:` → compte désactivé
- L. 76 : `if not next_page or not next_page.startswith("/"):` → open redirect prevention
- L. 92-101 : Vérification e-mail via token

**À expliquer :** Prévention open redirect (l. 76), pourquoi même message si e-mail existe ou non (l. 119-124), `login_user(user, remember=...)`.

---

### 5. `site/app/profile/routes.py` — Profil candidat (lignes 1-512)

**Rôle :** Affichage, édition, photo, export RGPD, suppression de compte.

**Lignes importantes :**
- L. 20-30 : `_get_or_create_profile()` → création du profil à la première visite
- L. 33-48 : `_completion_score()` → calcul 0-100%
- L. 176-281 : Transaction atomique `with engine.begin() as conn:`
- L. 199 : `needs_recompute = 1` → signal pour le moteur
- L. 296-307 : Vérification magic bytes photo (sécurité)
- L. 418-490 : Export RGPD JSON

**À expliquer :** Pourquoi transaction atomique (l. 190), que signifie `profile_version + 1` (l. 200), comment fonctionne l'export RGPD.

---

### 6. `site/app/reco/routes.py` — Recommandations (lignes 1-~120)

**Rôle :** Affichage des recommandations, feedback pertinent/rejet.

**Lignes importantes :**
```python
# Requête principale (index)
SELECT r.rank_pos, r.score, r.confidence, r.explanation, ...
FROM recommendations r JOIN job_offers jo ON jo.id = r.offer_id
WHERE r.profile_id = :pid
  AND jo.status = 'publiee'
  AND NOT EXISTS (
      SELECT 1 FROM feedback_events fe
      WHERE fe.profile_id = r.profile_id
        AND fe.offer_id = r.offer_id
        AND fe.event_type = 'rejet'
  )
ORDER BY r.rank_pos ASC LIMIT 20

# rejeter()
INSERT INTO feedback_events (event_type='rejet')
INSERT INTO corrections (relevance=0, confidence_shown=?)
UPDATE candidate_profiles SET needs_recompute=1
```

**À expliquer :** Pourquoi `NOT EXISTS` (filtre les rejetées), que contient `r.explanation` (JSON parsé en Jinja2).

---

### 7. `site/app/templates/reco/index.html` — Template recommandations

**Rôle :** Affichage des cartes d'offres avec scores et badges.

**Lignes importantes :**
- L. 5-13 : Alerte si `needs_recompute` (modifications en attente)
- L. 71-72 : Calcul du % de correspondance coloré
- L. 82-90 : Badge confiance (vert/orange/gris selon seuils)
- L. 48-65 : Affichage compétences communes et à acquérir depuis `r.expl`
- L. 93-105 : Formulaires POST avec CSRF token (Pertinent/Rejet)
- L. 130-137 : Initialisation des tooltips Bootstrap

**À expliquer :** `r.expl.common_skills` (accès au JSON), `csrf_token()` dans formulaire, seuils 0.7 et 0.4.

---

### 8. `db/schema.sql` — Schéma complet de la base (20+ tables)

**Rôle :** Définit toutes les tables, relations (FK), marqueurs de propriété `[A]` ou `[B]`.

**Tables clés à connaître :**
```sql
users                    -- [B] comptes
candidate_profiles       -- [B]+[A] profils (needs_recompute, profile_version, computed_at)
job_offers               -- [A] offres importées
recommendations          -- [A] résultats du moteur (rank, score, confidence, explanation JSON)
feedback_events          -- [B] interactions (impression/vue/rejet)
corrections              -- [B] feedback explicite (relevance, confidence_shown)
skill_gaps               -- [A] écarts de compétences
skills_ref               -- [A] référentiel de compétences
occupations_ref          -- [A] référentiel de métiers
```

**À expliquer :** Pourquoi `[A]` et `[B]`, que signifient les FK ON DELETE CASCADE, comment `recommendations.explanation` est de type JSON.

---

### 9. `docker-compose.yml` — Orchestration Docker

**Rôle :** Définit les 3 services, leurs dépendances, volumes, réseaux.

**Points importants :**
```yaml
db:
  image: mariadb:10.4
  healthcheck:
    test: ["CMD", "mysqladmin", "ping", "-h", "localhost"]
  volumes:
    - db_data:/var/lib/mysql

site:
  depends_on:
    db:
      condition: service_healthy  # attend que DB soit prête
  ports:
    - "5000:5000"

recsys:
  env_file: docker.env  # jamais dans Git
```

**À expliquer :** Pourquoi `condition: service_healthy`, différence ports vs expose, que fait `env_file`.

---

### 10. `site/requirements.txt` — Dépendances figées

**Rôle :** Liste exacte avec versions pour la reproductibilité.

**Dépendances clés :**
| Package | Version | Rôle |
|---------|---------|------|
| Flask | 3.1.3 | Framework web |
| Flask-Login | 0.6.3 | Sessions authentification |
| Flask-WTF | 1.3.0 | Formulaires + CSRF |
| Flask-Limiter | 4.1.1 | Rate limiting |
| SQLAlchemy | 2.1.9 | ORM / accès DB |
| PyMySQL | 1.2.4 | Driver MySQL pur Python |
| Waitress | 3.0.2 | Serveur WSGI production |
| reportlab | 5.1.0 | Génération PDF |
| itsdangerous | 2.2.0 | Tokens signés |

**À expliquer :** Pourquoi figer les versions, différence Waitress vs serveur Flask de dev.

---

## CHAÎNE A — MOTEUR RECSYS (recsys/)

### 11. `recsys/jobs/scheduler.py` — Planificateur Docker

**Rôle :** Remplace le Planificateur Windows à l'intérieur du conteneur.

```python
JOBS = (
    ("jobs.recompute_profiles", 120, True),    # toutes les 2 min
    ("jobs.extract_offer_skills", 600, True),  # toutes les 10 min
    ("jobs.refresh_gaps", 7*24*3600, False),   # 1x/semaine
)

while True:
    for module in due_jobs(time.time(), last_run):
        run_job(module)  # subprocess Python
        last_run[module] = time.time()
    time.sleep(TICK_SECONDS)  # = 10s
```

**À expliquer :** `at_start=True/False`, pourquoi subprocess (isolation, même code que Windows), que fait `--once`.

---

### 12. `recsys/jobs/recompute_profiles.py` — Recalcul automatique

**Rôle :** Lit les profils avec `needs_recompute=1`, calcule et écrit les recommandations.

**Lignes importantes :**
- L. 43-57 : `process()` — logique pure testable sans base
- L. 70-83 : `pending_profiles()` — sélection des profils à traiter
- L. 86-104 : `mark_done()` — remet le drapeau à 0 avec garde `profile_version`
- L. 107-114 : `take_lock()` / `release_lock()` — verrou MySQL
- L. 150-174 : `main()` — orchestration

**À expliquer :** Garde `AND profile_version = :v` (l. 100), pourquoi le verrou MySQL, que fait `compute(pid)` → `write(pid, recs)`.

---

### 13. `recsys/src/recommend.py` — Cœur du moteur (non lu intégralement)

**Rôle :** Calcule les recommandations BM25 + embeddings + RRF + MMR.

**Fonctions clés :**
- `_setup()` : charge corpus, modèle sentence-transformers, labels
- `_profile_for(engine, model, pid)` : vectorise le profil
- `_recommend_for(engine, corpus, model, labels, companies, pid, namespace)` : pipeline complet
- `write_recommendations(engine, pid, recs)` : écrit en base avec confidence
- `LIST_SIZE = 10`, `LAMBDA = 0.7` (MMR)

**À expliquer :** Que fait `_setup()`, différence score vs confidence, que contient `corpus`.

---

### 14. `recsys/src/gaps.py` — Écarts de compétences (non lu)

**Rôle :** Calcule les compétences manquantes pour chaque paire (profil, offre recommandée).

**Fonction clé :** `skill_gaps(corpus, profile, labels)` → liste de compétences à acquérir.

Résultats écrits dans `skill_gaps` et dans le JSON `explanation.missing_skills`.

---

### 15. `recsys/src/confidence.py` — Calibration (non lu)

**Rôle :** Entraîne le modèle de calibration et prédit la confidence.

**Méthode :** Régression isotonique sur `corrections.relevance` vs scores bruts.

Résultats : courbe de calibration, scores ajustés → colonne `recommendations.confidence`.

---

### 16. `db/migrations/001_add_confidence.sql` — Exemple de migration

**Rôle :** Ajoute la colonne `confidence` à `recommendations`.

```sql
ALTER TABLE recommendations
    ADD COLUMN confidence FLOAT NULL
    AFTER score;
```

**À expliquer :** Pourquoi un fichier de migration au lieu de modifier `schema.sql` directement, processus de validation à deux chaînes.

---

### 17. `site/app/auth/models.py` — Modèle User

**Rôle :** Classe `User` compatible avec Flask-Login.

```python
class User:
    def __init__(self, row):
        self.id = row["id"]
        self.email = row["email"]
        self.role = row["role"]
        self.is_active = bool(row["is_active"])
    
    # Flask-Login interface
    def is_authenticated(self): return True
    def is_active(self): return self._is_active
    def get_id(self): return str(self.id)
    def check_password(self, password): ...
```

**À expliquer :** Pourquoi Flask-Login a besoin de `get_id()`, différence `is_active` (compte) vs `is_authenticated` (session).

---

### 18. `site/app/profile/forms.py` — Formulaire de profil

**Rôle :** Définit les champs WTForms avec validateurs.

**Champs importants :**
- `full_name`, `summary`, `target_type` (stage/emploi)
- `skills_json`, `languages_json`, `experiences_json`, `occupations_json` : champs cachés JSON
- `contract_prefs` : MultipleSelectField (cases à cocher)
- `consent` : BooleanField (RGPD)

**À expliquer :** Pourquoi des champs JSON cachés (gestion de listes dynamiques), que fait `validate_on_submit()`.

---

### 19. `recsys/tests/test_scheduler.py` — Tests du scheduler

**Rôle :** Tests unitaires de la logique du scheduler sans base de données.

```python
def test_at_start_jobs_run_immediately():
    now = 1000.0
    last_run = {}
    result = due_jobs(now, last_run)
    assert "jobs.recompute_profiles" in result  # at_start=True

def test_job_not_due_before_interval():
    last_run = {"jobs.recompute_profiles": 999.0}
    result = due_jobs(1000.0, last_run)
    assert "jobs.recompute_profiles" not in result  # 1s < 120s
```

**À expliquer :** Pourquoi tester sans base (vitesse, isolation), que prouve ce test.

---

### 20. `site/tests/conftest.py` — Fixtures de test

**Rôle :** Configure l'app de test, crée des fixtures réutilisables.

```python
@pytest.fixture
def app():
    app = create_app()
    app.config["TESTING"] = True
    app.config["DATABASE_URL"] = "mysql+pymysql://test:test@localhost/test_db"
    app.config["WTF_CSRF_ENABLED"] = False  # désactivé pour les tests
    return app

@pytest.fixture
def client(app):
    return app.test_client()

@pytest.fixture
def candidat_connecte(client):
    # Crée un utilisateur et simule la connexion
    ...
```

**À expliquer :** Pourquoi `WTF_CSRF_ENABLED = False` en test, comment `app.test_client()` simule HTTP.

---

## Résumé : fichiers à lire avant la soutenance

| Priorité | Fichier | Temps de lecture |
|----------|---------|-----------------|
| ★★★ | `site/app/reco/routes.py` | 15 min |
| ★★★ | `site/app/profile/routes.py` (l. 176-281) | 10 min |
| ★★★ | `recsys/jobs/recompute_profiles.py` | 15 min |
| ★★★ | `site/app/templates/reco/index.html` | 10 min |
| ★★★ | `db/schema.sql` (tables clés) | 20 min |
| ★★ | `site/app/__init__.py` | 10 min |
| ★★ | `recsys/jobs/scheduler.py` | 10 min |
| ★★ | `site/app/auth/routes.py` | 15 min |
| ★ | `docker-compose.yml` | 5 min |
| ★ | `site/app/security.py` | 5 min |
