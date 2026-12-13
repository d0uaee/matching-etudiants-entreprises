# Matching Étudiants–Entreprises

Projet 4A n°29 — ENSAM Meknès, encadrant Pr. Hosni.  
Douae Ahadji (B — site Flask) · Adama Basse (A — moteur de recommandation)

📖 **Documentation complète :** [matching-etudiants-entreprises.readthedocs.io](https://matching-etudiants-entreprises.readthedocs.io/fr/latest/)

---

## Lancement rapide (Docker — recommandé)

```powershell
# Copier les variables d'environnement
Copy-Item .env.example .env
# Éditer .env : renseigner les mots de passe (APP_SITE_PASSWORD, APP_RECO_PASSWORD, etc.)

docker compose up -d
```

Le site est accessible sur <http://localhost:5000>.  
Le moteur de recommandation (`recsys`) démarre automatiquement et recalcule toutes les 2 min.

---

## Prérequis (installation manuelle)

| Outil | Version testée |
|---|---|
| Python (Anaconda) | 3.11+ |
| MySQL | 8.0+ |
| Git | n'importe |

---

## 1. Cloner le dépôt

```powershell
git clone https://github.com/d0uaee/matching-etudiants-entreprises.git
cd matching-etudiants-entreprises
```

---

## 2. Base de données

Ouvrir MySQL en root :

```powershell
C:\xampp\mysql\bin\mysql.exe -u root -p
```

Dans le client MySQL, créer le schéma :

```sql
SOURCE C:/matching-etudiants-entreprises/db/schema.sql;
```

Créer les comptes applicatifs — copier d'abord le fichier modèle, remplacer les deux `CHANGE_ME_...` par de vrais mots de passe, puis charger :

```powershell
Copy-Item db\accounts.sql db\accounts.local.sql
# Éditer accounts.local.sql et remplacer CHANGE_ME_SITE et CHANGE_ME_RECO
```

```sql
SOURCE C:/matching-etudiants-entreprises/db/accounts.local.sql;
```

Puis appliquer les migrations, dans l'ordre (toujours en root) :

```sql
SOURCE C:/matching-etudiants-entreprises/db/migrations/001_grant_app_reco_applications.sql;
SOURCE C:/matching-etudiants-entreprises/db/migrations/002_photo_profil_candidat.sql;
SOURCE C:/matching-etudiants-entreprises/db/migrations/003_grant_app_site_level_num.sql;
SOURCE C:/matching-etudiants-entreprises/db/migrations/004_grant_app_site_photo_alertes.sql;
```

Le site se connecte avec `app_site` (jamais `root`) : c'est ce compte et son mot de passe qui vont dans `DATABASE_URL` (étape 3b).

**Performances (XAMPP) :** le cache MySQL par défaut (16 Mo) est trop petit pour 50 000 offres (recherche de 0,5 à 3 s au lieu de quelques ms). Dans `C:\xampp\mysql\bin\my.ini`, remplacer `innodb_buffer_pool_size=16M` par `innodb_buffer_pool_size=256M`, puis redémarrer MySQL. Mesures dans `docs/securite_checklist.md`, section 9.

Charger les données de démonstration (optionnel) :

```powershell
cd site
python scripts/seed_demo.py
cd ..
```

---

## 3. Site Flask (dossier `site/`)

### 3a. Dépendances

```powershell
cd site
python -m pip install -r requirements.txt
```

> Sur Windows avec Anaconda, remplacer `python` par le chemin complet si nécessaire, par exemple `C:\Users\<vous>\anaconda3\python.exe`.

### 3b. Variables d'environnement

```powershell
Copy-Item .env.example .env
# Éditer .env :
#   DATABASE_URL=mysql+pymysql://app_site:MOT_DE_PASSE_SITE@localhost/reco_emploi
#   TEST_DATABASE_URL=mysql+pymysql://root:MOT_DE_PASSE_ROOT@localhost/reco_emploi_test
#   SECRET_KEY=<générer avec : python -c "import secrets; print(secrets.token_hex(32))">
#   MAIL_* : credentials Mailtrap (https://mailtrap.io) pour les e-mails de test
```

### 3c. Lancer le serveur

```powershell
python -m flask run
```

Ouvrir <http://localhost:5000>.

### 3d. Tests

Les tests tournent sur une base séparée, `reco_emploi_test` (jamais sur la vraie base : ils refusent de démarrer si le nom ne finit pas par `_test`). Créer ou remettre à zéro cette base une fois :

```powershell
python scripts/create_test_db.py
```

```powershell
python -m pytest tests/ -q
```

---

## 4. Moteur de recommandation (dossier `recsys/`)

### 4a. Dépendances

```powershell
cd recsys
python -m pip install -r requirements.txt
python -m spacy download fr_core_web_sm
```

### 4b. Variables d'environnement

```powershell
# Créer recsys/.env (ne pas mettre dans Git)
# DB_USER=app_reco
# DB_PASS=MOT_DE_PASSE_RECO
# DB_HOST=localhost
# DB_PORT=3306
# DB_NAME=reco_emploi
```

### 4c. Calculer les recommandations pour un profil

```powershell
# Depuis le dossier recsys/
C:\Users\ahadj\anaconda3\python.exe -m src.recommend run --profile <id_profil>
```

---

## 5. Structure du projet

```
matching-etudiants-entreprises/
├── db/
│   ├── schema.sql          # Schéma complet (33 tables)
│   ├── accounts.sql        # Modèle comptes MySQL
│   └── migrations/         # Changements de schéma après la v1
├── recsys/                 # Moteur de recommandation [Adama]
│   ├── src/
│   └── tests/
├── site/                   # Site Flask [Douae]
│   ├── app/
│   │   ├── auth/           # Authentification, e-mails
│   │   ├── profil/         # Profil candidat
│   │   ├── cv/             # Gestion des CV
│   │   ├── offres/         # Liste et détail des offres
│   │   ├── reco/           # Page de recommandations
│   │   ├── alerts/         # Alertes e-mail
│   │   ├── company/        # Espace entreprise
│   │   └── admin/          # Administration
│   ├── scripts/
│   │   └── seed_demo.py    # Données de démonstration
│   └── tests/
└── docs/
    └── plan_recommandation.pdf
```

---

## 6. Comptes de démonstration (après seed_demo.py)

| Rôle | E-mail | Mot de passe |
|---|---|---|
| Admin | admin@demo-ensam.ma | Admin2024! |
| Candidat | alice@demo-ensam.ma | Alice2024! |
| Candidat | brahim@demo-ensam.ma | Brahim2024! |
| Candidat | celine@demo-ensam.ma | Celine2024! |
| Entreprise | techcorp@demo-ensam.ma | TechCorp2024! |
| Entreprise | datastudio@demo-ensam.ma | DataStudio2024! |

---

## 7. Règles de contribution

- Chaque chaîne travaille dans son dossier (`site/` ou `recsys/`).
- Tout changement de schéma → fichier `db/migrations/NNN_titre.sql`, relu par l'autre personne.
- Les mots de passe et `.env` ne vont jamais dans Git.
- Après chaque étape : `git add`, commit en français, `git pull --rebase`, `git push`.
