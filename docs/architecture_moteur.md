# Architecture du moteur de recommandation

Ce document montre, avec des diagrammes Mermaid (affichés directement par GitHub), comment le moteur est construit, comment il
communique avec le site et comment il se met à jour. Les diagrammes du site et du système complet (contexte, conteneurs) sont dans
`architecture.md`.

## 1. Vue d'ensemble : le moteur et ses voisins

Le moteur ne reçoit pas de requêtes web. Il communique avec le site **uniquement par les tables MySQL** : le site écrit les
profils, les événements et les corrections, le moteur écrit les recommandations.

```mermaid
flowchart TB
    subgraph SITE["Site web (Flask, Douae)"]
        UI["Interface étudiant et administrateur"]
        BACK["Serveur Flask"]
        UI <--> BACK
    end

    subgraph DB["Base MySQL reco_emploi"]
        P[("candidate_profiles<br/>profile_skills ...")]
        O[("job_offers<br/>offer_skills<br/>offer_embeddings")]
        REF[("skills_ref<br/>occupations_ref")]
        R[("recommendations<br/>skill_gaps")]
        F[("feedback_events")]
        C[("corrections")]
    end

    subgraph ENGINE["Moteur Python (conteneur engine)"]
        SCHED["Planificateur<br/>(schtasks ou scheduler.py)"]
        JOBS["Scripts : recompute, extract, refresh_gaps"]
        CORE["Cœur : candidates, note S1, MMR, confiance"]
        EXPORT["export_retraining"]
        SCHED --> JOBS --> CORE
    end

    KAGGLE[/"Fichier Kaggle (offres)"/] --> IMPORT["jobs.import_offers"] --> O
    ESCO[/"Référentiel ESCO (CSV)"/] -- "src.esco" --> REF

    BACK -- "écrit (profil modifié : needs_recompute = 1)" --> P
    BACK -- "écrit impressions, clics, rejets" --> F
    BACK -- "écrit corrections humaines" --> C
    P --> CORE
    O --> CORE
    REF --> CORE
    F -- "exclut offres rejetées ou candidatées" --> CORE
    CORE -- "écrit liste, score, confiance, explication" --> R
    R -- "lit" --> BACK
    C -- "corrections validées" --> EXPORT --> CSV[/"CSV de réentraînement"/]
```

## 2. Que se passe-t-il quand une personne modifie son profil

Objectif du plan : la liste est à jour moins de 3 minutes après la modification.

```mermaid
sequenceDiagram
    actor E as Étudiant
    participant S as Site Flask
    participant D as MySQL
    participant J as recompute_profiles (toutes les 2 min)
    E->>S: modifie ses compétences ou son contrat
    S->>D: UPDATE profil, needs_recompute = 1
    Note over J: au passage suivant (2 min au plus)
    J->>D: prend le verrou, lit les profils à refaire
    J->>J: candidates, note S1, MMR, confiance, explication
    J->>D: écrit recommendations et skill_gaps, needs_recompute = 0
    E->>S: ouvre « Mes recommandations »
    S->>D: lit recommendations
    S-->>E: liste à jour avec confiance
```

## 3. Dans le cœur du moteur : d'un profil à une liste

```mermaid
flowchart TD
    A["Profil (compétences, métiers visés, contrat, pays)"] --> B["Filtres durs<br/>offre publiée, contrat, langue, pays"]
    B --> C1["B1 : BM25 (mots)"]
    B --> C2["B2 : compétences pondérées IDF"]
    B --> C3["B3 : embeddings (sens)"]
    C1 --> D["Fusion RRF : environ 200 offres candidates"]
    C2 --> D
    C3 --> D
    D --> E["Note S1 = somme pondérée de 11 critères"]
    E --> F["Retrait des offres rejetées ou déjà candidatées"]
    F --> G["Déduplication + MMR : diversité, 2 offres max par entreprise"]
    G --> H["Explication : critères qui pèsent, compétences communes et manquantes"]
    H --> I["Confiance calibrée entre 0 et 1"]
    I --> J[("recommendations")]
    E --> K["Écarts de compétences : compétence ajoutée → offres débloquées"]
    K --> L[("skill_gaps")]
```

## 4. Préparation des offres (hors ligne, puis en continu)

```mermaid
flowchart LR
    A[/"Offres Kaggle"/] --> B["import_offers<br/>nettoyage, doublons"]
    B --> C[("job_offers")]
    C --> D["extract_skills<br/>dictionnaire d'alias ESCO"]
    D --> E[("offer_skills")]
    C --> F["occupations<br/>titre vers métier ESCO"]
    C --> G["embeddings<br/>vecteur de 384 nombres"]
    G --> H[("offer_embeddings + cache models/")]
    E --> I["Poids IDF par compétence"]
    I --> J[("skills_ref.idf")]
    K["Offre créée sur le site<br/>needs_extraction = 1"] --> L["extract_offer_skills<br/>toutes les 10 min"]
    L --> E
    L --> H
```

## 5. Boucle de retour humain (directive 4)

```mermaid
flowchart LR
    R[("recommendations<br/>+ confiance")] --> U["Site : liste affichée avec le score de confiance"]
    U -- "pertinent / pas pertinent" --> C[("corrections<br/>en_attente")]
    A["Annotateur : corrige compétences ou métier d'une offre"] --> C
    C -- "un administrateur valide" --> V[("corrections<br/>validee")]
    V --> X["export_retraining<br/>pertinence.csv, skills.csv, metiers.csv"]
    X --> T["Jeu de réentraînement et nouvelle calibration"]
    T --> M["Nouvelle version du moteur"]
    M --> R
```

Le réentraînement lui-même n'est pas automatisé dans la version 1 : le jeu de données est prêt et versionné, la décision de
relancer `python -m src.features fit` et `python -m src.confidence fit` se prend à la main.
