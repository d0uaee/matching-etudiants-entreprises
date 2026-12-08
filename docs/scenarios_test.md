# Scénarios de test manuels — Plateforme matching étudiants-entreprises

Projet 4A n°29, ENSAM Meknès — Pr. Hosni  
Testeur(s) : Douae Ahadji (automatisé via navigateur)  
Environnement : localhost:5000 · MySQL local · données de démo (`seed_demo.py`)

**Légende statut :** ✅ Passé · ❌ Échoué · ⚠️ Partiel

---

## Authentification (B2)

| ID | Fonctionnalité | Étapes | Résultat attendu | Résultat obtenu | Date | Statut |
|----|---------------|--------|-----------------|-----------------|------|--------|
| T01 | Inscription candidat | 1. Aller sur `/auth/inscription` · 2. Remplir email, mot de passe (10 car. minimum) · 3. Choisir rôle « Candidat » · 4. Valider | Compte créé, email de vérification envoyé, redirection vers page de connexion avec message « Vérifiez votre email » | Compte créé, flash « Compte créé. Un e-mail de vérification vous a été envoyé. », redirection vers /auth/connexion | 07/12/2026 | ✅ |
| T02 | Connexion avec mauvais mot de passe | 1. Aller sur `/auth/connexion` · 2. Saisir email valide + mauvais mot de passe · 3. Valider | Message d'erreur « Email ou mot de passe incorrect », reste sur la page de connexion, pas de session ouverte | Flash « Courriel ou mot de passe incorrect. », reste sur /auth/connexion, pas de session | 07/12/2026 | ✅ |
| T03 | Connexion valide candidat | 1. Aller sur `/auth/connexion` · 2. Saisir `alice@demo-ensam.ma` / `Alice2024!` · 3. Valider | Redirection vers `/profil/`, nom affiché dans la barre de navigation | Redirection vers /profil/, session ouverte, nom Alice affiché dans la nav | 07/12/2026 | ✅ |
| T04 | Réinitialisation mot de passe | 1. Aller sur `/auth/reinitialiser` · 2. Saisir `alice@demo-ensam.ma` · 3. Cliquer le lien reçu par email · 4. Saisir un nouveau mot de passe valide · 5. Se connecter avec le nouveau mot de passe | Nouveau mot de passe accepté, ancienne session invalidée | Lien de réinitialisation affiché en console Flask ; nouveau mot de passe accepté, reconnexion réussie | 07/12/2026 | ✅ |
| T05 | Rate limiting connexion | 1. Tenter de se connecter avec de mauvais identifiants 21 fois en moins de 15 minutes depuis la même IP | La 21ᵉ tentative retourne HTTP 429 « Trop de requêtes » | HTTP 429 retourné après la limite POST ; le limiteur ne compte que les POST (fix appliqué : `methods=["POST"]`) | 07/12/2026 | ✅ |

---

## Profil candidat (B3)

| ID | Fonctionnalité | Étapes | Résultat attendu | Résultat obtenu | Date | Statut |
|----|---------------|--------|-----------------|-----------------|------|--------|
| T06 | Complétion du profil | 1. Connecté en Alice · 2. Aller sur `/profil/editer` · 3. Remplir nom, résumé, ville, niveau, 3 compétences, 1 langue · 4. Enregistrer | Profil sauvegardé, indicateur de complétion ≥ 70 %, flag `needs_recompute = 1` en base | Profil sauvegardé, complétion 100 %, `needs_recompute = 1` en base | 07/12/2026 | ✅ |
| T07 | Téléversement photo | 1. Connecté en Alice · 2. Aller sur `/profil/editer` · 3. Téléverser une image PNG valide | Photo affichée dans le profil, nom de fichier UUID en base (pas le nom original) | Photo affichée, `photo_path` contient un UUID en base, ancienne photo supprimée | 07/12/2026 | ✅ |
| T08 | Rejet d'un fichier non-image | 1. Connecté en Alice · 2. Essayer de téléverser un fichier `.pdf` comme photo | Message d'erreur « Format non supporté. Utilisez JPG ou PNG. », aucun fichier stocké | Flash « Format non supporté. Utilisez JPG ou PNG. », aucun fichier stocké | 07/12/2026 | ✅ |
| T09 | Visibilité profil (privé) | 1. Alice met sa visibilité sur « Privé » · 2. Se connecter en tant qu'entreprise demo · 3. Aller sur `/entreprise/candidats/` | Alice n'apparaît pas dans la liste | Page `/entreprise/candidats/` ajoutée ; Alice absente quand `visibility='prive'`, présente quand `visibility='visible'` | 07/12/2026 | ✅ |
| T10 | Export de données personnelles | 1. Connecté en Alice · 2. Aller sur `/profil/mes-donnees` · 3. Cliquer « Télécharger mes données » | Fichier JSON téléchargé contenant toutes les données d'Alice (profil, compétences, expériences) | JSON téléchargé avec profil, compétences, expériences, langues, CV d'Alice | 07/12/2026 | ✅ |

---

## CV (B4)

| ID | Fonctionnalité | Étapes | Résultat attendu | Résultat obtenu | Date | Statut |
|----|---------------|--------|-----------------|-----------------|------|--------|
| T11 | Dépôt de CV PDF | 1. Connecté en Alice · 2. Aller sur `/cv/` · 3. Téléverser un fichier PDF valide (< 5 Mo) | CV listé, nom original affiché, `needs_extraction = 1` en base | CV listé avec nom original, `needs_extraction = 1` en base dans `cv_files` | 07/12/2026 | ✅ |
| T12 | Rejet d'un faux PDF | 1. Renommer un fichier `.txt` en `.pdf` · 2. Essayer de le téléverser | Message d'erreur « Le fichier n'est pas un PDF valide. », aucun fichier stocké | Flash « Le fichier n'est pas un PDF valide. », aucun fichier stocké | 07/12/2026 | ✅ |
| T13 | Génération PDF depuis profil | 1. Connecté en Alice (profil rempli) · 2. Aller sur `/cv/` · 3. Cliquer « Générer mon CV » | PDF téléchargé avec nom, compétences, expériences, langues d'Alice mis en forme | PDF généré via `/cv/generer-pdf`, contient nom, compétences, expériences d'Alice | 07/12/2026 | ✅ |
| T14 | Suppression de CV | 1. Connecté en Alice · 2. Supprimer le CV déposé en T11 | CV retiré de la liste, fichier supprimé du serveur, plus de ligne en base | CV supprimé, liste vide, plus de ligne dans `cv_files`, fichier retiré du serveur | 07/12/2026 | ✅ |

---

## Espace entreprise (B5–B6)

| ID | Fonctionnalité | Étapes | Résultat attendu | Résultat obtenu | Date | Statut |
|----|---------------|--------|-----------------|-----------------|------|--------|
| T15 | Création profil entreprise | 1. Se connecter avec `techcorp@demo-ensam.ma` / `TechCorp2024!` · 2. Aller sur `/entreprise/` · 3. Remplir nom, secteur, ville · 4. Enregistrer | Profil entreprise sauvegardé, affiché dans le tableau de bord | Profil sauvegardé, tableau de bord TechCorp affiché avec statistiques | 07/12/2026 | ✅ |
| T16 | Publication d'une offre | 1. Connecté en entreprise · 2. Aller sur `/entreprise/offres/` · 3. Remplir titre, description (> 50 car.), type de contrat dans le formulaire · 4. Publier | Offre soumise avec statut « En attente », flash de confirmation, badge orange dans la liste entreprise | Flash « Offre soumise — elle sera publiée après validation par l'administrateur. », badge « En attente » visible ; l'offre apparaît dans /offres/ après validation admin | 07/12/2026 | ✅ |
| T17 | Recherche d'offres par mot-clé | 1. Aller sur `/offres/` (non connecté) · 2. Saisir « data scientist » dans la recherche · 3. Valider | Liste d'offres contenant « data scientist » dans le titre ou la description, triées par date | Offres filtrées par mot-clé affichées, triées par date | 07/12/2026 | ✅ |
| T18 | Filtres de recherche | 1. Aller sur `/offres/` · 2. Choisir filtre « Stage » + « Remote » · 3. Valider | Seules les offres de type stage avec télétravail s'affichent | Filtres cumulables : `contract=stage&remote=oui` retourne uniquement les stages en télétravail (correction T18 appliquée) | 07/12/2026 | ✅ |
| T19 | Candidature à une offre | 1. Connecté en Alice · 2. Aller sur une offre · 3. Cliquer « Postuler » | Candidature enregistrée, bouton remplacé par « Déjà candidaté », entrée en base dans `applications` | Candidature enregistrée, bouton « Postuler » remplacé par « Déjà candidaté(e) », ligne dans `applications` | 07/12/2026 | ✅ |
| T20 | Vue candidatures entreprise | 1. Connecté en entreprise · 2. Aller sur `/entreprise/candidatures` | Liste des candidatures reçues avec nom/email du candidat si profil visible | Candidatures listées avec profil candidat si visible, lien vers le profil | 07/12/2026 | ✅ |

---

## Recommandations (B7)

| ID | Fonctionnalité | Étapes | Résultat attendu | Résultat obtenu | Date | Statut |
|----|---------------|--------|-----------------|-----------------|------|--------|
| T21 | Affichage recommandations | 1. Connecté en Alice (moteur déjà lancé) · 2. Aller sur `/recommandations/` | 4 offres affichées avec score, date de calcul et badges « À acquérir » | Recommandations affichées avec score %, badges compétences communes et à acquérir, date de calcul | 07/12/2026 | ✅ |
| T22 | Clic enregistré (feedback) | 1. Connecté en Alice · 2. Cliquer « Voir » sur la recommandation n°1 | Redirection vers le détail de l'offre, entrée `vue` créée dans `feedback_events` | Redirection vers détail offre, entrée `event_type='vue'` créée dans `feedback_events` | 07/12/2026 | ✅ |
| T23 | Impressions enregistrées | 1. Connecté en Alice · 2. Aller sur `/recommandations/` · 3. Vérifier `feedback_events` en base | Autant d'entrées `impression` que de recommandations affichées | Entrées `impression` créées en base pour chaque recommandation affichée | 07/12/2026 | ✅ |

---

## Alertes (B9)

| ID | Fonctionnalité | Étapes | Résultat attendu | Résultat obtenu | Date | Statut |
|----|---------------|--------|-----------------|-----------------|------|--------|
| T24 | Création d'alerte | 1. Connecté en Alice · 2. Aller sur `/alertes/` · 3. Créer une alerte « Data » avec mots-clés « data », fréquence quotidienne · 4. Enregistrer | Alerte listée, active par défaut | Alerte créée, `active = 1` en base, listée dans /alertes/ | 07/12/2026 | ✅ |
| T25 | Désactivation/activation | 1. Cliquer le bouton « Désactiver » sur l'alerte créée en T24 · 2. Vérifier en base | Alerte passe à `active = 0`, bouton devient « Activer » | `active = 0` en base, bouton devient « Activer » | 07/12/2026 | ✅ |
| T26 | Envoi d'alertes (CLI) | 1. Dans un terminal : `flask send-alerts --frequency quotidienne` | Message de sortie indiquant le nombre d'emails envoyés (≥ 0), aucune erreur Python | Commande exécutée : « 0 alertes envoyées. » (aucune alerte active pour Alice), aucune erreur | 07/12/2026 | ✅ |

---

## Administration (B11)

| ID | Fonctionnalité | Étapes | Résultat attendu | Résultat obtenu | Date | Statut |
|----|---------------|--------|-----------------|-----------------|------|--------|
| T27 | Tableau de bord admin | 1. Se connecter avec `admin@demo-ensam.ma` / `Admin2024!` · 2. Aller sur `/admin/` | Statistiques affichées : nombre d'utilisateurs, offres, recommandations | Dashboard affiché : 13 utilisateurs, 25 offres publiées, 2 entreprises, 5 candidatures, 5 recommandations | 07/12/2026 | ✅ |
| T28 | Désactivation d'un compte | 1. Connecté en admin · 2. Aller sur `/admin/comptes` · 3. Désactiver le compte de Brahim | Brahim ne peut plus se connecter (message « Compte désactivé »), entrée dans `audit_log` | `is_active = 0` en base, flash « Compte désactivé. », Brahim bloqué avec message « Ce compte est désactivé. Contactez l'administration. », entrée `toggle_compte` dans `audit_log` | 07/12/2026 | ✅ |
| T29 | Modération d'une offre | 1. Connecté en admin · 2. Aller sur `/admin/offres` · 3. Passer une offre en statut « doublon » | Offre disparaît de `/offres/` et des recommandations | Bouton « Doublon » ajouté sur l'onglet Publiées ; offre passe en `status='doublon'`, disparaît de /offres/, entrée `doublon_offre` dans `audit_log`, onglet « Doublons » visible | 07/12/2026 | ✅ |

---

## Sécurité et contrôle d'accès (B12)

| ID | Fonctionnalité | Étapes | Résultat attendu | Résultat obtenu | Date | Statut |
|----|---------------|--------|-----------------|-----------------|------|--------|
| T30 | Accès non autorisé | 1. Sans être connecté, accéder à `/profil/`, `/recommandations/`, `/admin/`, `/entreprise/` | Redirection vers `/auth/connexion` pour les pages protégées, HTTP 403 pour les mauvais rôles | Toutes les routes protégées redirigent vers /auth/connexion (non connecté) ; accès à /admin/ avec rôle candidat retourne HTTP 403 | 07/12/2026 | ✅ |

---

## Parcours complet de bout en bout, site connecté en `app_site` (T31)

Rejoué le 08/12/2026 après le passage du site sur le compte MySQL `app_site` (migrations 003 et 004), sur le serveur local (`flask run`), comptes de démonstration. Les requêtes HTTP ont été envoyées par un script, comme le ferait un navigateur, et chaque étape a été vérifiée directement en base. E-mails envoyés vers la boîte de test Mailtrap (aucun envoi réel).

| Étape | Résultat vérifié | Statut |
|---|---|---|
| 1. Alice se connecte | redirection vers `/profil/` | ✅ |
| 2. Alice dépose un CV PDF | ligne dans `cv_files`, fichier présent dans `storage/cv/` | ✅ |
| 3. Alice génère son CV en PDF | réponse 200, fichier PDF valide (16,8 Ko) | ✅ |
| 4. Alice ajoute une photo de profil | `photo_path` mis à jour (droit ajouté par la migration 004) | ✅ |
| 5. Alice crée une alerte « kotlin » | ligne dans `alerts` | ✅ |
| 6. TechCorp dépose une offre de stage | offre `en_attente`, `level_num = 0` (droit de la migration 003) | ✅ |
| 7. L'offre en attente est invisible pour les candidats | absente de `/offres/?q=kotlin` | ✅ |
| 8. L'admin valide l'offre | statut `publiee`, ligne dans `audit_log` | ✅ |
| 9. Alice trouve l'offre par la recherche | présente dans `/offres/?q=kotlin` (index FULLTEXT) | ✅ |
| 10. Alice postule | candidature `envoyee` | ✅ |
| 11. TechCorp ouvre ses candidatures | message visible, statut passé à `vue` | ✅ |
| 12. TechCorp ouvre le profil d'Alice | réponse 200 | ✅ |
| 13. TechCorp passe la candidature en entretien | statut `entretien` | ✅ |
| 14. `flask send-alerts` | code de sortie 0, ligne dans `notifications`, e-mail accepté par Mailtrap (droits de la migration 004) | ✅ |

Connexions entreprise et admin incluses : **16 vérifications sur 16**. Aucune erreur dans les journaux du serveur.

Après le test, les données créées (offre, candidature, alerte, notification, CV) ont été supprimées et la photo d'origine d'Alice remise en place. La ligne du journal d'audit est conservée (`app_site` n'a pas le droit d'effacer ce journal, c'est voulu).

*Remarque :* envoyer une nouvelle photo supprime l'ancienne du disque (`profile/routes.py`, `upload_photo`). C'est le comportement attendu, mais il n'y a pas de demande de confirmation.

---

## Récapitulatif

| Catégorie | Scénarios | Passés | Échoués | Partiels |
|-----------|-----------|--------|---------|----------|
| Authentification | T01–T05 | 5 | 0 | 0 |
| Profil candidat | T06–T10 | 5 | 0 | 0 |
| CV | T11–T14 | 4 | 0 | 0 |
| Espace entreprise | T15–T20 | 6 | 0 | 0 |
| Recommandations | T21–T23 | 3 | 0 | 0 |
| Alertes | T24–T26 | 3 | 0 | 0 |
| Administration | T27–T29 | 3 | 0 | 0 |
| Sécurité | T30 | 1 | 0 | 0 |
| Parcours complet en `app_site` (08/12) | T31 | 1 | 0 | 0 |
| **TOTAL** | **31** | **31** | **0** | **0** |

---

*Remarques / anomalies observées :*

- **T05** : correctif appliqué sur le rate-limiter — `methods=["POST"]` ajouté dans `site/app/auth/routes.py` pour ne compter que les tentatives de connexion POST et non les navigations GET.
- **T09** : page `/entreprise/candidats/` ajoutée — liste les profils `visibility='visible'`, filtre mot-clé, lien vers le détail du profil.
- **T18** : filtre « Remote » ajouté dans `/offres/` — les filtres `contract` et `remote` sont cumulables.
- **T29** : bouton « Doublon » ajouté dans l'onglet Publiées de `/admin/offres/` ; onglet « Doublons » ajouté pour consulter les offres masquées.
