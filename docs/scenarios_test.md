# Scénarios de test manuels — Plateforme matching étudiants-entreprises

Projet 4A n°29, ENSAM Meknès — Pr. Hosni  
Testeur(s) : ___________________________  
Environnement : localhost:5000 · MySQL local · données de démo (`seed_demo.py`)

**Légende statut :** ✅ Passé · ❌ Échoué · ⚠️ Partiel

---

## Authentification (B2)

| ID | Fonctionnalité | Étapes | Résultat attendu | Résultat obtenu | Date | Statut |
|----|---------------|--------|-----------------|-----------------|------|--------|
| T01 | Inscription candidat | 1. Aller sur `/auth/inscription` · 2. Remplir email, mot de passe (8 car., 1 majuscule, 1 chiffre) · 3. Choisir rôle « Candidat » · 4. Valider | Compte créé, email de vérification envoyé, redirection vers page de connexion avec message « Vérifiez votre email » | | | |
| T02 | Connexion avec mauvais mot de passe | 1. Aller sur `/auth/connexion` · 2. Saisir email valide + mauvais mot de passe · 3. Valider | Message d'erreur « Email ou mot de passe incorrect », reste sur la page de connexion, pas de session ouverte | | | |
| T03 | Connexion valide candidat | 1. Aller sur `/auth/connexion` · 2. Saisir `alice@demo-ensam.ma` / `Alice1234!` · 3. Valider | Redirection vers `/profil/`, nom affiché dans la barre de navigation | | | |
| T04 | Réinitialisation mot de passe | 1. Aller sur `/auth/reinitialiser` · 2. Saisir `alice@demo-ensam.ma` · 3. Cliquer le lien reçu par email · 4. Saisir un nouveau mot de passe valide · 5. Se connecter avec le nouveau mot de passe | Nouveau mot de passe accepté, ancienne session invalidée | | | |
| T05 | Rate limiting connexion | 1. Tenter de se connecter avec de mauvais identifiants 21 fois en moins de 15 minutes depuis la même IP | La 21ᵉ tentative retourne HTTP 429 « Trop de requêtes » | | | |

---

## Profil candidat (B3)

| ID | Fonctionnalité | Étapes | Résultat attendu | Résultat obtenu | Date | Statut |
|----|---------------|--------|-----------------|-----------------|------|--------|
| T06 | Complétion du profil | 1. Connecté en Alice · 2. Aller sur `/profil/editer` · 3. Remplir nom, résumé, ville, niveau, 3 compétences, 1 langue · 4. Enregistrer | Profil sauvegardé, indicateur de complétion ≥ 70 %, flag `needs_recompute = 1` en base | | | |
| T07 | Téléversement photo | 1. Connecté en Alice · 2. Aller sur `/profil/editer` · 3. Téléverser une image PNG valide | Photo affichée dans le profil, nom de fichier UUID en base (pas le nom original) | | | |
| T08 | Rejet d'un fichier non-image | 1. Connecté en Alice · 2. Essayer de téléverser un fichier `.pdf` comme photo | Message d'erreur « Format non supporté. Utilisez JPG ou PNG. », aucun fichier stocké | | | |
| T09 | Visibilité profil (privé) | 1. Alice met sa visibilité sur « Privé » · 2. Se connecter en tant qu'entreprise demo · 3. Aller sur la liste de candidats | Alice n'apparaît pas dans la liste | | | |
| T10 | Export de données personnelles | 1. Connecté en Alice · 2. Aller sur `/profil/mes-donnees` · 3. Cliquer « Télécharger mes données » | Fichier JSON téléchargé contenant toutes les données d'Alice (profil, compétences, expériences) | | | |

---

## CV (B4)

| ID | Fonctionnalité | Étapes | Résultat attendu | Résultat obtenu | Date | Statut |
|----|---------------|--------|-----------------|-----------------|------|--------|
| T11 | Dépôt de CV PDF | 1. Connecté en Alice · 2. Aller sur `/cv/` · 3. Téléverser un fichier PDF valide (< 5 Mo) | CV listé, nom original affiché, `needs_extraction = 1` en base | | | |
| T12 | Rejet d'un faux PDF | 1. Renommer un fichier `.txt` en `.pdf` · 2. Essayer de le téléverser | Message d'erreur « Le fichier n'est pas un PDF valide. », aucun fichier stocké | | | |
| T13 | Génération PDF depuis profil | 1. Connecté en Alice (profil rempli) · 2. Aller sur `/cv/` · 3. Cliquer « Générer mon CV » | PDF téléchargé avec nom, compétences, expériences, langues d'Alice mis en forme | | | |
| T14 | Suppression de CV | 1. Connecté en Alice · 2. Supprimer le CV déposé en T11 | CV retiré de la liste, fichier supprimé du serveur, plus de ligne en base | | | |

---

## Espace entreprise (B5–B6)

| ID | Fonctionnalité | Étapes | Résultat attendu | Résultat obtenu | Date | Statut |
|----|---------------|--------|-----------------|-----------------|------|--------|
| T15 | Création profil entreprise | 1. Se connecter avec `entreprise@demo-ensam.ma` / `Ent1234!` · 2. Aller sur `/entreprise/` · 3. Remplir nom, secteur, ville · 4. Enregistrer | Profil entreprise sauvegardé, affiché dans le tableau de bord | | | |
| T16 | Publication d'une offre | 1. Connecté en entreprise · 2. Aller sur `/entreprise/offres/nouvelle` · 3. Remplir titre, description (> 50 car.), type de contrat · 4. Publier | Offre visible dans `/offres/` avec statut « publiée », apparaît dans les résultats de recherche | | | |
| T17 | Recherche d'offres par mot-clé | 1. Aller sur `/offres/` (non connecté) · 2. Saisir « data scientist » dans la recherche · 3. Valider | Liste d'offres contenant « data scientist » dans le titre ou la description, triées par date | | | |
| T18 | Filtres de recherche | 1. Aller sur `/offres/` · 2. Choisir filtre « Stage » + « Remote » · 3. Valider | Seules les offres de type stage avec télétravail s'affichent | | | |
| T19 | Candidature à une offre | 1. Connecté en Alice · 2. Aller sur une offre · 3. Cliquer « Postuler » | Candidature enregistrée, bouton remplacé par « Déjà candidaté », entrée en base dans `applications` | | | |
| T20 | Vue candidatures entreprise | 1. Connecté en entreprise · 2. Aller sur `/entreprise/candidatures` | Liste des candidatures reçues avec nom/email du candidat si profil visible | | | |

---

## Recommandations (B7)

| ID | Fonctionnalité | Étapes | Résultat attendu | Résultat obtenu | Date | Statut |
|----|---------------|--------|-----------------|-----------------|------|--------|
| T21 | Affichage recommandations | 1. Connecté en Alice (moteur déjà lancé) · 2. Aller sur `/recommandations/` | 4 offres affichées avec score, date de calcul et badges « À acquérir » | | | |
| T22 | Clic enregistré (feedback) | 1. Connecté en Alice · 2. Cliquer « Voir » sur la recommandation n°1 | Redirection vers le détail de l'offre, entrée `vue` créée dans `feedback_events` | | | |
| T23 | Impressions enregistrées | 1. Connecté en Alice · 2. Aller sur `/recommandations/` · 3. Vérifier `feedback_events` en base | Autant d'entrées `impression` que de recommandations affichées | | | |

---

## Alertes (B9)

| ID | Fonctionnalité | Étapes | Résultat attendu | Résultat obtenu | Date | Statut |
|----|---------------|--------|-----------------|-----------------|------|--------|
| T24 | Création d'alerte | 1. Connecté en Alice · 2. Aller sur `/alertes/` · 3. Créer une alerte « Data » avec mots-clés « data », fréquence quotidienne · 4. Enregistrer | Alerte listée, active par défaut | | | |
| T25 | Désactivation/activation | 1. Cliquer le bouton « Désactiver » sur l'alerte créée en T24 · 2. Vérifier en base | Alerte passe à `active = 0`, bouton devient « Activer » | | | |
| T26 | Envoi d'alertes (CLI) | 1. Dans un terminal : `flask send-alerts --frequency quotidienne` | Message de sortie indiquant le nombre d'emails envoyés (≥ 0), aucune erreur Python | | | |

---

## Administration (B11)

| ID | Fonctionnalité | Étapes | Résultat attendu | Résultat obtenu | Date | Statut |
|----|---------------|--------|-----------------|-----------------|------|--------|
| T27 | Tableau de bord admin | 1. Se connecter avec `admin@demo-ensam.ma` / `Admin1234!` · 2. Aller sur `/admin/` | Statistiques affichées : nombre d'utilisateurs, offres, recommandations | | | |
| T28 | Désactivation d'un compte | 1. Connecté en admin · 2. Aller sur `/admin/comptes` · 3. Désactiver le compte de Brahim | Brahim ne peut plus se connecter (message « Compte désactivé »), entrée dans `audit_log` | | | |
| T29 | Modération d'une offre | 1. Connecté en admin · 2. Aller sur `/admin/offres` · 3. Passer une offre en statut « doublon » | Offre disparaît de `/offres/` et des recommandations | | | |

---

## Sécurité et contrôle d'accès (B12)

| ID | Fonctionnalité | Étapes | Résultat attendu | Résultat obtenu | Date | Statut |
|----|---------------|--------|-----------------|-----------------|------|--------|
| T30 | Accès non autorisé | 1. Sans être connecté, accéder à `/profil/`, `/recommandations/`, `/admin/`, `/entreprise/` | Redirection vers `/auth/connexion` pour les pages protégées, HTTP 403 pour les mauvais rôles | | | |

---

## Récapitulatif

| Catégorie | Scénarios | Passés | Échoués | Partiels |
|-----------|-----------|--------|---------|----------|
| Authentification | T01–T05 | | | |
| Profil candidat | T06–T10 | | | |
| CV | T11–T14 | | | |
| Espace entreprise | T15–T20 | | | |
| Recommandations | T21–T23 | | | |
| Alertes | T24–T26 | | | |
| Administration | T27–T29 | | | |
| Sécurité | T30 | | | |
| **TOTAL** | **30** | | | |

---

*Remarques / anomalies observées :*

_______________________________________________

_______________________________________________

_______________________________________________
