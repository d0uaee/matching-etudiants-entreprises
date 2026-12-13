# Guide de déploiement — Plateforme matching étudiants-entreprises

Projet 4A n°29, ENSAM Meknès — Pr. Hosni  
Auteurs : Douae (site B) · Adama (moteur A)

---

## Lancement rapide (Docker — recommandé)

| Outil | Version testée |
|-------|---------------|
| Docker Desktop | 4.x |
| Docker Compose | v2 |

```powershell
git clone https://github.com/d0uaee/matching-etudiants-entreprises.git
cd matching-etudiants-entreprises

# Variables d'environnement
Copy-Item .env.example .env
# Éditer .env : APP_SITE_PASSWORD, APP_RECO_PASSWORD, DB_ROOT_PASSWORD, SECRET_KEY

# Démarrer tous les services (db + site + recsys)
docker compose up -d
```

- Site : <http://localhost:5000>
- Moteur recsys : scheduler actif, recalcul automatique toutes les 2 min
- Logs : `docker compose logs -f recsys`

Pour charger les données de démo :

```powershell
docker compose exec site flask seed-demo
```

---

## Prérequis (installation manuelle — alternative)

| Outil | Version testée | Rôle |
|-------|---------------|------|
| Windows 10/11 | — | OS de développement |
| XAMPP | 8.x | MySQL 8.0 en local |
| Anaconda (conda) | — | Python pour le moteur |
| Python venv | 3.11+ | Site Flask |
| Git | — | Gestion de version |

---

## 1. Cloner le dépôt

```powershell
git clone https://github.com/d0uaee/matching-etudiants-entreprises.git
cd matching-etudiants-entreprises
```

---

## 2. Base de données MySQL

### 2.1 Créer la base et les comptes

Démarrer MySQL via XAMPP, puis ouvrir un terminal :

```bash
mysql -u root reco_emploi < db/schema.sql
mysql -u root reco_emploi < db/accounts.sql
```

`accounts.sql` crée deux comptes applicatifs :
- `app_site` — utilisé par le site Flask (lecture/écriture profils, offres, etc.)
- `app_reco` — utilisé par le moteur de recommandation (lecture + écriture recommendations)

Les mots de passe sont dans `db/accounts.local.sql` (ne jamais committer ce fichier).

### 2.2 Données ESCO

Les données ESCO (skills_ref, occupations_ref) ne sont pas dans le dépôt (trop volumineuses).  
Adama fournit un dump `esco_data.sql` à importer :

```bash
mysql -u root --default-character-set=utf8mb4 reco_emploi < esco_data.sql
```

### 2.3 Données de démonstration

```bash
cd site
python scripts/seed_demo.py
```

Crée 3 candidats (Alice, Brahim, Céline), 1 entreprise, et quelques offres de démonstration.

---

## 3. Site Flask (dossier `site/`)

### 3.1 Environnement Python

```powershell
cd site
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 3.2 Variables d'environnement

Créer `site/.env` (ne jamais committer) :

```dotenv
SECRET_KEY=une_chaine_aleatoire_longue_et_secrete
DATABASE_URL=mysql+pymysql://app_site:MOT_DE_PASSE_SITE@localhost/reco_emploi

# Email (optionnel en développement : utiliser MailHog sur localhost:1025)
MAIL_SERVER=localhost
MAIL_PORT=1025
MAIL_USE_TLS=false
MAIL_DEFAULT_SENDER=noreply@matching-ensam.ma
```

Pour la production, ajouter :
```dotenv
FLASK_ENV=production
SESSION_COOKIE_SECURE=true
```

### 3.3 Lancer le serveur

```powershell
cd site
.venv\Scripts\activate
flask run
```

L'application est accessible sur `http://localhost:5000`.

---

## 4. Moteur de recommandation (dossier `recsys/`)

### 4.1 Environnement conda

Deux environnements Python sont nécessaires :

| Env | Python | Rôle |
|-----|--------|------|
| `base` | 3.13 | sentence-transformers (embeddings) |
| `vision_env` | 3.10 | spaCy (extraction de compétences) |

```powershell
# Installer spaCy dans vision_env
conda activate vision_env
pip install spacy
python -m spacy download en_core_web_sm
python -m spacy download fr_core_news_sm
```

### 4.2 Variables d'environnement recsys

Créer `recsys/.env` :

```dotenv
DATABASE_URL=mysql+pymysql://app_reco:MOT_DE_PASSE_RECO@localhost/reco_emploi
```

### 4.3 Pipeline complet (première exécution)

```powershell
# Depuis recsys/
$env:KMP_DUPLICATE_LIB_OK = "TRUE"

# 1. Construire le dictionnaire d'alias (spaCy → vision_env)
conda run -n vision_env python -m src.aliases

# 2. Remplir les profils de démo
conda run -n vision_env python -m src.recommend fill-demo

# 3. Extraire les compétences des offres
conda run -n vision_env python -m src.extract_skills run

# 4. Calculer les embeddings et lancer les recommandations (base Python)
python -m src.recommend run --profile ID
```

### 4.4 Recommander pour tous les profils

```powershell
$env:KMP_DUPLICATE_LIB_OK = "TRUE"
python -m src.recommend run   # sans --profile : traite tous les profils éligibles
```

---

## 5. Tâches planifiées

Ces commandes Flask CLI doivent être exécutées régulièrement (tâche Windows planifiée ou cron) :

```powershell
# Depuis site/, avec .venv activé

# Expirer les offres dont la date limite est dépassée (quotidien)
flask expire-offers

# Envoyer les alertes email quotidiennes
flask send-alerts --frequency quotidienne

# Envoyer les alertes immédiates (après chaque import d'offres)
flask send-alerts --frequency immediate
```

---

## 6. Vérification de l'installation

| Test | Commande / URL |
|------|---------------|
| Site accessible | `http://localhost:5000` |
| Connexion admin | `admin@demo-ensam.ma` / `Admin1234!` |
| Connexion candidat | `alice@demo-ensam.ma` / `Alice1234!` |
| Recommandations Alice | `http://localhost:5000/recommandations/` |
| Tests automatisés | `cd site && pytest tests/ -v` |
| Moteur (import check) | `cd recsys && python -c "from src.recommend import *"` |

---

## 7. Structure des fichiers importants

```
matching-etudiants-entreprises/
├── db/
│   ├── schema.sql          # Schéma complet (à ne modifier qu'avec migration)
│   ├── accounts.sql        # Comptes MySQL (sans mots de passe)
│   ├── accounts.local.sql  # Mots de passe réels (JAMAIS dans Git)
│   └── migrations/         # Migrations numérotées NNN_titre.sql
├── docs/
│   ├── plan_recommandation.pdf
│   ├── deploiement.md      # Ce fichier
│   └── securite_checklist.md
├── recsys/                 # Moteur de recommandation (Adama)
│   ├── src/
│   ├── data/               # Exclu de Git (.gitignore)
│   └── models/             # Exclu de Git (.gitignore)
└── site/                   # Application web Flask (Douae)
    ├── app/
    ├── scripts/
    ├── tests/
    ├── .env                # JAMAIS dans Git
    └── requirements.txt
```

---

## 8. Points de vigilance production

- Générer une `SECRET_KEY` aléatoire longue (ex. `python -c "import secrets; print(secrets.token_hex(32))"`)
- Activer `SESSION_COOKIE_SECURE=true` derrière HTTPS
- Configurer un vrai serveur mail (ou service SMTP comme Mailgun)
- Mettre le dossier `storage/` hors de la racine web
- Activer les logs d'erreurs serveur (`logging.basicConfig` en production)
- Exécuter le moteur de recommandation la nuit (charge CPU élevée pour les embeddings)
