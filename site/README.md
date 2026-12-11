# Site Flask — Matching Étudiants–Entreprises

Interface web du projet 4A n°29, ENSAM Meknès.  
Responsable : Douae Ahadji (chaîne B).

---

## Description

Application Flask qui permet :

- aux **candidats** de créer leur profil, déposer leur CV, consulter les offres et recevoir des recommandations personnalisées ;
- aux **entreprises** de publier des offres et suivre les candidatures reçues ;
- aux **administrateurs** de modérer les offres et gérer les comptes.

Les recommandations sont calculées par le moteur (`recsys/`) et lues depuis la table MySQL `recommendations`. Le site ne fait aucun calcul d'IA : il affiche ce que le moteur a écrit.

---

## Prérequis

| Outil | Version testée |
|---|---|
| Python (Anaconda) | 3.11+ |
| MySQL | 8.0+ |
| Pip packages | voir `requirements.txt` |

La base de données doit être créée avant de lancer le site. Voir `db/README.md` à la racine.

---

## Installation

```powershell
cd site
python -m pip install -r requirements.txt
```

> Sur Windows avec Anaconda, utiliser le chemin complet si `python` n'est pas dans le PATH, par exemple `C:\Users\<vous>\anaconda3\python.exe`.

---

## Variables d'environnement

Copier le fichier modèle et le remplir :

```powershell
Copy-Item .env.example .env
```

| Variable | Description | Exemple |
|---|---|---|
| `SECRET_KEY` | Clé secrète Flask (générer aléatoirement) | `python -c "import secrets; print(secrets.token_hex(32))"` |
| `DATABASE_URL` | Connexion MySQL (compte `app_site`) | `mysql+pymysql://app_site:MOT_DE_PASSE@localhost/reco_emploi` |
| `TEST_DATABASE_URL` | Base de test séparée | `mysql+pymysql://root:@localhost/reco_emploi_test` |
| `MAIL_SERVER` | Serveur SMTP (Mailtrap en dev) | `sandbox.smtp.mailtrap.io` |
| `MAIL_PORT` | Port SMTP | `2525` |
| `MAIL_USE_TLS` | TLS activé | `true` |
| `MAIL_USERNAME` | Identifiant SMTP | — |
| `MAIL_PASSWORD` | Mot de passe SMTP | — |
| `MAIL_DEFAULT_SENDER` | Adresse expéditeur | `noreply@matching-ensam.ma` |

Le fichier `.env` ne doit **jamais** être commité dans Git.

---

## Lancer le serveur de développement

```powershell
cd site
python -m flask run
```

Ouvrir <http://localhost:5000>.

---

## Tests

Les tests tournent sur une base dédiée `reco_emploi_test` (jamais sur la vraie base).

**Créer la base de test (une seule fois) :**

```powershell
python scripts/create_test_db.py
```

**Lancer tous les tests :**

```powershell
python -m pytest tests/ -v
```

**115 tests**, répartis en :

| Fichier | Ce qu'il teste |
|---|---|
| `test_access.py` | Accès de base, 404 |
| `test_auth.py` | Inscription, connexion, e-mails, réinitialisation mdp |
| `test_profile.py` | Profil candidat, langues, export, suppression de compte |
| `test_cv.py` | Dépôt, téléchargement, suppression de CV |
| `test_offers_b7.py` | Liste, filtre, détail, candidature |
| `test_reco_b6.py` | Page recommandations, feedback |
| `test_alerts.py` | Alertes e-mail (CRUD) |
| `test_company_b8.py` | Espace entreprise, offres, IDOR |
| `test_admin_b9.py` | Dashboard admin, modération, gestion comptes |
| `test_integration_b10.py` | Parcours bout en bout (candidat, entreprise+admin, admin) |
| `test_security_b11.py` | CSRF, rate limiting, cloisonnement rôles, IDOR, injections |

---

## Données de démonstration

```powershell
python scripts/seed_demo.py
```

Crée 6 comptes prêts à l'emploi (voir README racine pour les mots de passe).

---

## Structure

```
site/
├── app/
│   ├── __init__.py        # Factory Flask, blueprints, extensions
│   ├── db.py              # Helpers MySQL (query_one, query_all, execute)
│   ├── security.py        # Décorateur role_required
│   ├── auth/              # Inscription, connexion, e-mails de vérification
│   ├── profil/            # Profil candidat, compétences, export RGPD
│   ├── cv/                # Dépôt et gestion des CV PDF
│   ├── offres/            # Liste, filtre, détail, candidature
│   ├── reco/              # Page recommandations, feedback
│   ├── alerts/            # Alertes e-mail (création, activation, suppression)
│   ├── company/           # Espace entreprise : profil, offres, candidatures
│   ├── admin/             # Tableau de bord, modération, gestion comptes
│   └── errors/            # Handlers 404, 403, 500
├── scripts/
│   ├── seed_demo.py       # Données de démonstration (idempotent)
│   └── create_test_db.py  # Crée la base de test
├── tests/                 # 115 tests pytest
├── config.py              # DevelopmentConfig, TestingConfig, ProductionConfig
├── requirements.txt
└── .env.example
```

---

## Configuration par environnement

| Config | `FLASK_ENV` | Base | CSRF | Rate limit | E-mails |
|---|---|---|---|---|---|
| `DevelopmentConfig` | `development` | `reco_emploi` | Activé | Activé | Mailtrap |
| `TestingConfig` | `testing` | `reco_emploi_test` | Désactivé | Désactivé | Supprimés |
| `ProductionConfig` | `production` | `reco_emploi` | Activé | Activé | SMTP réel |
