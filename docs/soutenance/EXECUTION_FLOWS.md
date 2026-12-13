# Flux d'exécution — 5 scénarios avec diagrammes
## Projet 4A n°29 : Plateforme étudiants-entreprises

---

## Scénario 1 — Inscription et vérification d'un étudiant

### Description
Alice crée son compte depuis la page d'inscription. Elle reçoit un e-mail de vérification, clique sur le lien, puis se connecte.

### Diagramme de séquence

```mermaid
sequenceDiagram
    actor Alice
    participant Site as Flask (site/)
    participant DB as MySQL
    participant Mail as Serveur e-mail

    Alice->>Site: GET /auth/inscription
    Site-->>Alice: Formulaire HTML (RegistrationForm)

    Alice->>Site: POST /auth/inscription (email, mdp, role=candidat)
    Site->>Site: form.validate_on_submit()
    Note over Site: Vérification CSRF token
    Site->>DB: INSERT INTO users (email, password_hash, role)
    DB-->>Site: OK (id généré)
    Site->>Site: generate_token(email, salt="verify-email")
    Site->>Mail: envoyer_verification(email, url_token)
    Site-->>Alice: flash "Compte créé" + redirect /auth/connexion

    Alice->>Alice: Ouvre l'e-mail, clique sur le lien
    Alice->>Site: GET /auth/verifier/<token>
    Site->>Site: verify_token(token, salt="verify-email", max_age=3600)
    Site->>DB: UPDATE users SET email_verified=1 WHERE email=?
    Site-->>Alice: flash "Adresse vérifiée" + redirect /auth/connexion

    Alice->>Site: POST /auth/connexion (email, mdp)
    Site->>DB: SELECT * FROM users WHERE email=?
    DB-->>Site: Row (hash, role, is_active)
    Site->>Site: check_password_hash(hash, mdp)
    Site->>DB: UPDATE users SET last_login_at=NOW()
    Site-->>Alice: Redirect /profil/ (role=candidat)
```

### Points clés à expliquer
- Le token est signé avec `SECRET_KEY` → impossible à falsifier
- Expiration 1 heure → même message si l'e-mail existe ou non (ne pas révéler les comptes)
- `email_verified` n'est pas obligatoire pour se connecter (choix de conception)

---

## Scénario 2 — Complétion du profil et déclenchement du recalcul

### Description
Alice remplit son profil (compétences, métiers visés, préférences). La sauvegarde déclenche automatiquement le recalcul des recommandations par le moteur.

### Diagramme

```mermaid
sequenceDiagram
    actor Alice
    participant Site as Flask (site/)
    participant DB as MySQL
    participant Motor as Moteur recsys (scheduler)

    Alice->>Site: GET /profil/editer
    Site->>DB: SELECT * FROM candidate_profiles WHERE user_id=?
    DB-->>Site: Profil existant (ou création si absent)
    Site-->>Alice: Formulaire pré-rempli (ProfileForm)

    Note over Alice: Ajoute compétences Python, SQL<br/>Choisit métier "Développeur logiciel"<br/>Type de contrat: stage

    Alice->>Site: POST /profil/editer (formulaire + skills_json + occupations_json)
    Site->>Site: form.validate_on_submit()
    
    Site->>DB: BEGIN TRANSACTION
    Site->>DB: UPDATE candidate_profiles SET full_name, target_type, ...<br/>profile_version + 1, needs_recompute = 1
    Site->>DB: DELETE FROM profile_skills WHERE profile_id=?
    Site->>DB: INSERT INTO profile_skills (skill_id=Python_id, level=3)
    Site->>DB: INSERT INTO profile_skills (skill_id=SQL_id, level=4)
    Site->>DB: DELETE FROM profile_occupations WHERE profile_id=?
    Site->>DB: INSERT INTO profile_occupations (occupation_id=dev_id, rank_pos=1)
    Site->>DB: COMMIT
    Site-->>Alice: flash "Profil enregistré" + redirect /profil/

    Note over Motor: Toutes les 2 minutes...<br/>Tick du scheduler (toutes les 10s)

    Motor->>DB: SELECT GET_LOCK('recompute_profiles', 0)
    DB-->>Motor: 1 (verrou acquis)
    Motor->>DB: SELECT id, profile_version FROM candidate_profiles<br/>WHERE needs_recompute = 1 LIMIT 50
    DB-->>Motor: [(profile_id=1, version=3)]

    Motor->>Motor: rc._setup() - charge corpus + modèle
    Motor->>Motor: rc._profile_for(engine, model, 1)
    Motor->>Motor: rc._recommend_for(...) → BM25 + embeddings + RRF + MMR
    Motor->>DB: DELETE FROM recommendations WHERE profile_id=1
    Motor->>DB: INSERT INTO recommendations (rank_pos, score, confidence, explanation) × 10
    Motor->>Motor: gaps.write_skill_gaps(...)
    Motor->>DB: INSERT/UPDATE skill_gaps
    Motor->>DB: UPDATE candidate_profiles SET<br/>needs_recompute=0, computed_at=NOW(), computed_version=3<br/>WHERE id=1 AND profile_version=3
    Motor->>DB: SELECT RELEASE_LOCK('recompute_profiles')
    Motor->>Motor: Log "1 profil traité, 0 erreur, 11.8s"
```

### Points clés à expliquer
- Transaction atomique : si une insertion de compétence échoue, tout est annulé
- `needs_recompute = 1` est le seul signal entre les deux chaînes
- La garde `AND profile_version = 3` : si Alice modifie à nouveau pendant le calcul, `needs_recompute` reste à 1

---

## Scénario 3 — Consultation et feedback sur les recommandations

### Description
Alice consulte ses recommandations. Elle marque une offre comme "Pertinente" et rejette une autre.

### Diagramme

```mermaid
sequenceDiagram
    actor Alice
    participant Site as Flask (site/)
    participant DB as MySQL

    Alice->>Site: GET /recommandations/
    Site->>DB: SELECT id FROM candidate_profiles WHERE user_id=?
    DB-->>Site: profile_id = 1
    
    Site->>DB: SELECT r.rank_pos, r.score, r.confidence, r.explanation,<br/>jo.title, jo.company_name, ...<br/>FROM recommendations r JOIN job_offers jo<br/>WHERE r.profile_id=1 AND jo.status='publiee'<br/>AND NOT EXISTS (feedback rejet)<br/>ORDER BY rank_pos LIMIT 20
    DB-->>Site: 10 lignes (offres recommandées)
    
    Site->>Site: Pour chaque offre :<br/>- Parser explanation JSON → expl.common_skills, expl.missing_skills
    Site-->>Alice: Page avec 10 cartes (score%, badge confiance, compétences)

    Note over Alice: Clique "✓ Pertinent" sur l'offre #1

    Alice->>Site: POST /recommandations/pertinent/42
    Site->>DB: SELECT confidence FROM recommendations WHERE profile_id=1 AND offer_id=42
    DB-->>Site: confidence=0.82
    Site->>DB: INSERT INTO corrections (profile_id=1, offer_id=42, relevance=1, confidence_shown=0.82)
    Site-->>Alice: flash "Merci pour votre retour" + redirect /recommandations/

    Note over Alice: Clique "✕ Pas intéressé" sur l'offre #3

    Alice->>Site: POST /recommandations/rejeter/87
    Site->>DB: INSERT INTO feedback_events (profile_id=1, offer_id=87, event_type='rejet')
    Site->>DB: INSERT INTO corrections (profile_id=1, offer_id=87, relevance=0, confidence_shown=0.65)
    Site->>DB: UPDATE candidate_profiles SET needs_recompute=1 WHERE id=1
    Site-->>Alice: flash "Offre masquée" + redirect /recommandations/

    Note over Alice: La page se recharge, l'offre #3 n'apparaît plus<br/>(filtrée par NOT EXISTS feedback rejet)
```

### Points clés à expliquer
- L'offre rejetée n'est pas supprimée de la base, elle est filtrée par la requête SQL
- La correction sert à calibrer la confidence (table `corrections`)
- `needs_recompute=1` : le prochain passage du scheduler exclura l'offre rejetée du calcul

---

## Scénario 4 — Import d'offres et déclenchement des alertes

### Description
Le job d'extraction tourne, importe de nouvelles offres, extrait leurs compétences et déclenche des alertes e-mail pour les étudiants intéressés.

### Diagramme

```mermaid
flowchart TD
    A[Scheduler - tick toutes les 10s] --> B{extract_offer_skills dû ?<br/>last_run + 600s ≤ now}
    B -->|Non| C[Attendre prochain tick]
    B -->|Oui| D[python -m jobs.extract_offer_skills]
    
    D --> E[SELECT job_offers WHERE skills_extracted = 0]
    E --> F{Nouvelles offres ?}
    F -->|Non| G[Log: rien à faire, sortie 0]
    F -->|Oui| H[Pour chaque nouvelle offre...]
    
    H --> I[NLP: extraire compétences du texte]
    I --> J[INSERT INTO offer_skills]
    J --> K[Calculer embedding offer avec sentence-transformers]
    K --> L[INSERT INTO offer_embeddings]
    L --> M[UPDATE job_offers SET skills_extracted=1]
    
    M --> N[Vérifier alertes étudiants]
    N --> O{Offre correspond à une alerte ?<br/>mots-clés, contrat, ville}
    O -->|Non| P[Passer à l'offre suivante]
    O -->|Oui| Q[Flask-Mail: envoyer notification]
    Q --> R[INSERT INTO notifications]
    
    H --> S{Toutes les offres traitées}
    S --> T[Log: N offres traitées, durée Xs]
    
    style D fill:#e8f4fd
    style Q fill:#e8f8e8
    style T fill:#fff3cd
```

### Points clés à expliquer
- `skills_extracted = 0` : marqueur pour ne pas retraiter les offres déjà traitées
- L'embedding est calculé une seule fois et stocké → ne pas recalculer à chaque recommandation
- Les alertes sont vérifiées immédiatement après l'import, pas lors du recalcul

---

## Scénario 5 — Démarrage Docker et cycle de vie complet

### Description
Démarrage de l'environnement complet via Docker Compose, avec la séquence d'initialisation des services.

### Diagramme

```mermaid
sequenceDiagram
    participant CLI as Terminal
    participant DC as Docker Compose
    participant DB as db (MariaDB)
    participant Site as site (Flask)
    participant Motor as recsys (Scheduler)

    CLI->>DC: docker compose up -d
    
    DC->>DB: Démarrer mariadb:10.4
    Note over DB: Montage volume db_data<br/>Initialisation si première fois<br/>(schema.sql, accounts.sql)
    
    loop Healthcheck toutes les 10s
        DC->>DB: mysqladmin ping -h localhost
        DB-->>DC: OK après ~20s
    end
    
    DC->>Site: Démarrer (depends_on: db healthy)
    Note over Site: pip install + python -m waitress<br/>Charge DATABASE_URL depuis .env<br/>SQLAlchemy pool_pre_ping=True
    Site->>DB: Test connexion (pool_pre_ping)
    DB-->>Site: Connexion OK
    Note over Site: Prêt sur port 5000

    DC->>Motor: Démarrer (depends_on: db healthy)
    Note over Motor: pip install + python -m jobs.scheduler<br/>Charge DB_HOST, DB_USER depuis docker.env
    Motor->>DB: Test connexion recsys
    DB-->>Motor: Connexion OK
    
    Motor->>Motor: Log "Planificateur démarré"
    
    loop Toutes les 10 secondes (TICK)
        Motor->>Motor: due_jobs(now, last_run)
        
        alt recompute_profiles dû (toutes les 2 min)
            Motor->>DB: SELECT GET_LOCK('recompute_profiles', 0)
            Motor->>DB: SELECT profils WHERE needs_recompute=1
            Motor->>DB: INSERT INTO recommendations
            Motor->>DB: RELEASE_LOCK
        end
        
        alt extract_offer_skills dû (toutes les 10 min)
            Motor->>DB: SELECT offres non traitées
            Motor->>DB: INSERT offer_skills, offer_embeddings
        end
        
        alt refresh_gaps dû (1x/semaine)
            Motor->>Motor: Recalcule poids IDF
            Motor->>DB: Mark ALL profiles needs_recompute=1
        end
    end

    Note over CLI: docker compose logs -f<br/>→ flux en temps réel
    Note over CLI: docker compose down<br/>→ arrêt propre, données conservées
```

### Points clés à expliquer
- L'ordre de démarrage est garanti par `depends_on: condition: service_healthy`
- Si la base redémarre, les services relancent automatiquement leurs connexions (SQLAlchemy pool_pre_ping)
- `docker compose down -v` supprime les données (à ne faire qu'en développement)
- Le scheduler `--once` permet de tester un seul passage sans boucle infinie
