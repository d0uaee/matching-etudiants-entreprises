# Architecture générale

## Niveau 1 — Contexte (C4)

Vue d'ensemble : qui utilise le système et avec quoi il communique.

```mermaid
C4Context
    title Système de matching étudiants–entreprises

    Person(candidat, "Candidat", "Étudiant cherchant un stage, alternance ou emploi")
    Person(entreprise, "Entreprise", "Recruteur publiant des offres")
    Person(admin, "Administrateur", "Modère les offres et les comptes")

    System(plateforme, "Plateforme matching", "Site web Flask + moteur de recommandation Python")

    System_Ext(ft, "France Travail API", "Source d'offres externes")
    System_Ext(mailtrap, "Serveur SMTP", "Envoi des e-mails (vérification, alertes)")

    Rel(candidat, plateforme, "Consulte les offres, postule, reçoit des recommandations", "HTTPS")
    Rel(entreprise, plateforme, "Publie des offres, suit les candidatures", "HTTPS")
    Rel(admin, plateforme, "Modère, valide, gère les comptes", "HTTPS")
    Rel(plateforme, ft, "Importe des offres", "REST/JSON")
    Rel(plateforme, mailtrap, "Envoie des e-mails", "SMTP")
```

---

## Niveau 2 — Conteneurs (C4)

Les deux chaînes indépendantes et leur base commune.

```mermaid
C4Container
    title Conteneurs de la plateforme

    Person(candidat, "Candidat")
    Person(entreprise, "Entreprise")
    Person(admin, "Administrateur")

    Container_Boundary(site_b, "Chaîne B — Site web (site/)") {
        Container(flask, "Application Flask", "Python 3.11, Flask 3", "Authentification, profils, offres, recommandations, alertes, administration")
    }

    Container_Boundary(reco_b, "Chaîne A — Moteur (recsys/)") {
        Container(moteur, "Scripts batch", "Python 3.11", "Import offres, extraction compétences, embeddings, scoring S1 + MMR, évaluation")
    }

    ContainerDb(db, "Base MySQL", "MySQL 8", "reco_emploi — 33 tables partagées")

    Rel(candidat, flask, "Utilise", "HTTPS")
    Rel(entreprise, flask, "Utilise", "HTTPS")
    Rel(admin, flask, "Utilise", "HTTPS")
    Rel(flask, db, "Lit et écrit (compte app_site)", "SQL/TCP")
    Rel(moteur, db, "Lit et écrit (compte app_reco)", "SQL/TCP")
```

---

## Flux de données

Cycle de vie d'une recommandation, de l'offre à l'affichage.

```mermaid
sequenceDiagram
    actor Recruteur
    participant Site as Site Flask
    participant DB as MySQL
    participant Moteur as Moteur batch

    Recruteur->>Site: Publie une offre
    Site->>DB: INSERT job_offers (status=en_attente)
    Note over DB: Admin valide → status=publiee

    Moteur->>DB: Lit les offres publiées
    Moteur->>Moteur: Extraction compétences (ESCO)
    Moteur->>DB: INSERT offer_skills, offer_embeddings

    Moteur->>DB: Lit les profils (needs_recompute=1)
    Moteur->>Moteur: Calcul embeddings profil
    Moteur->>Moteur: Score S1 (cosine) + MMR
    Moteur->>DB: INSERT recommendations (rank_pos, score, confidence)
    Moteur->>DB: UPDATE needs_recompute=0

    actor Candidat
    Candidat->>Site: Consulte ses recommandations
    Site->>DB: SELECT recommendations JOIN job_offers
    Site->>Candidat: Affiche top-5 avec score et explication
    Candidat->>Site: Clique "pertinent" ou "pas pertinent"
    Site->>DB: INSERT feedback_events
```

---

## Tables et propriétaires

| Table | Auteur en écriture | Description |
|---|---|---|
| `users` | B | Comptes utilisateurs |
| `candidate_profiles` | B (sauf `needs_recompute`) | Profils candidats |
| `job_offers` | A + B | Offres (A : sources externes, B : plateforme) |
| `offer_skills` | A + B | Compétences extraites ou saisies |
| `offer_embeddings` | A | Vecteurs d'offres |
| `profile_embeddings` | A | Vecteurs de profils |
| `recommendations` | A | Recommandations calculées (rank, score, confidence) |
| `skill_gaps` | A | Écarts de compétences |
| `feedback_events` | B | Clics, impressions, rejets |
| `corrections` | A + B | Corrections humaines (Human-in-the-Loop) |
| `applications` | B | Candidatures |
| `alerts` | B | Alertes e-mail |
| `audit_log` | B | Actions administrateur |

---

## Stack technique

| Couche | Technologie |
|---|---|
| Site web | Python 3.11, Flask 3, Jinja2, Bootstrap 5 |
| Auth / sécurité | Flask-Login, Flask-WTF (CSRF), Flask-Limiter |
| Base de données | MySQL 8, SQLAlchemy (texte brut), pymysql |
| Moteur IA | sentence-transformers, scikit-learn, numpy, pandas |
| Référentiel | ESCO v1.2 (compétences et métiers) |
| Tests | pytest — 115 tests site, suite recsys |
| E-mails (dev) | Mailtrap sandbox |

---

## Comptes MySQL

| Compte | Utilisé par | Permissions |
|---|---|---|
| `app_site` | Site Flask | Lecture/écriture sur tables B |
| `app_reco` | Moteur batch | Lecture/écriture sur tables A |
| `root` | Migrations, tests locaux | Tous droits (jamais en production) |

> Le détail complet des droits par table est dans `db/README.md`.
