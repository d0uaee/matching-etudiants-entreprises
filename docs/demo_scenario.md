# Scénario de démonstration — 5 minutes

Projet 4A n°29 · ENSAM Meknès · Pr. Hosni  
Douae Ahadji (site B) · Adama Basse (moteur A)

---

## Avant de commencer

### Option Docker (recommandée)

```powershell
docker compose up -d
```

Les 3 services démarrent automatiquement : base de données, site Flask (port 5000), moteur de recommandation.

| Préparer | Détail |
|----------|--------|
| Docker Desktop lancé | 3 containers verts dans Docker Desktop |
| Navigateur ouvert | `http://localhost:5000` |
| Profil Alice prêt | candidat avec CV déposé et compétences extraites |
| Offre TechCorp prête | offre publiée par l'entreprise de démo |

### Option XAMPP (alternative)

| Préparer | Détail |
|----------|--------|
| XAMPP démarré | MySQL actif (port 3306) |
| Flask lancé | `flask run` depuis `site/` dans un terminal |
| Navigateur ouvert | `http://127.0.0.1:5000` |

---

## Acte 1 — Côté candidat (2 min)

### 1.1 Inscription et profil (30 s)
> « Un étudiant crée son compte et renseigne son profil. »

1. Aller sur `/auth/register` → créer un compte rôle **candidat**
2. Se connecter, aller sur **Mon profil**
3. Montrer : métiers visés, contrats, niveau, ville — tous les filtres que le moteur utilisera

### 1.2 Dépôt de CV et extraction des compétences (30 s)
> « Il dépose son CV en PDF. Le moteur lit le document et en extrait les compétences ESCO automatiquement. »

1. Aller sur **Mes CV** → déposer un PDF
2. Montrer la liste des compétences extraites (badge ESCO à côté de chaque compétence)
3. Le candidat peut corriger ou ajouter des compétences manuellement

### 1.3 Recommandations personnalisées (30 s)
> « En un clic, il obtient les offres les plus adaptées à son profil, avec une explication. »

1. Cliquer sur **Recommandations**
2. Montrer la liste triée : score, titre, entreprise
3. Cliquer sur la première offre → déplier l'explication :
   - Compétences en commun (vert)
   - Compétences manquantes (orange)
4. Cliquer **Postuler** (ou **Rejeter** pour montrer que l'offre disparaît de la liste)

### 1.4 Écarts de compétences (30 s)
> « La plateforme lui dit quelle compétence apprendre en priorité pour débloquer le plus d'offres. »

1. Aller sur **Mes compétences**
2. Colonne gauche : compétences acquises avec leur niveau
3. Colonne droite : top 15 compétences manquantes, triées par priorité
4. Montrer la barre de progression et le badge « +N offres » — expliquer : *si tu apprends cette compétence, le moteur te proposerait N offres supplémentaires*

---

## Acte 2 — Côté entreprise (1 min)

> « Une entreprise publie une offre en quelques clics. »

1. Se déconnecter, se connecter avec le compte **entreprise** (`techcorp@demo-ensam.ma` / `TechCorp2024!`)
2. Aller sur **Mon espace** → **Mes offres** (le formulaire "Publier une nouvelle offre" est en haut de page)
3. Remplir : titre, description, compétences requises, contrat, ville
4. Publier → l'offre apparaît immédiatement dans la liste des offres

> « Elle voit aussi les candidatures reçues. »

5. Cliquer sur l'offre « Stage développeur Python / Django » → **Candidatures** → voir Alice et Brahim avec leurs messages

---

## Acte 3 — Côté admin + pipeline (1 min)

### 3.1 Administration (30 s)
> « Un administrateur surveille la plateforme. »

1. Se connecter avec le compte **admin**
2. Aller sur **Administration** → montrer : liste des utilisateurs, offres importées, statistiques

### 3.2 Pipeline de recommandation (30 s)
> « En coulisses, le moteur tourne automatiquement en Docker. »

Avec Docker, le scheduler est déjà actif. Pour le montrer :

```powershell
docker compose logs recsys --tail 20
```

> « Le moteur vérifie toutes les 2 minutes s'il y a des profils à recalculer. Dès qu'un étudiant modifie son profil, ses recommandations sont mises à jour automatiquement. »

*(Alternative XAMPP : montrer les commandes manuelles `python -m src.recommend run --all`)*

---

## Acte 4 — Alertes (30 s)

> « Le candidat peut aussi créer des alertes pour être notifié par email dès qu'une offre correspond à ses critères. »

1. Revenir sur le compte candidat
2. Aller sur **Mes alertes** → créer une alerte (mots-clés « data », contrat CDI, ville Paris)
3. Montrer : fréquence (quotidienne / hebdomadaire), activation/désactivation

---

## Points clés à souligner devant l'encadrant

| Aspect | Ce qu'on montre |
|--------|-----------------|
| **Séparation des rôles** | app_site (Flask) et app_reco (moteur) ne partagent que MySQL |
| **ESCO** | 14 000+ compétences standardisées, extraction automatique depuis le PDF |
| **Recommandation hybride** | 11 critères (BM25 + embeddings + filtres durs) |
| **Explications** | Chaque recommandation dit pourquoi (compétences communes / manquantes) |
| **Écarts de compétences** | Conseil actionnable : « apprends X, tu débloques N offres » |
| **Sécurité** | Paramètres liés SQL, CSRF, moindre privilège MySQL, hachage bcrypt |

---

## Plan de secours si quelque chose ne marche pas

| Problème | Solution |
|----------|----------|
| Docker : site inaccessible | `docker compose ps` → vérifier que le container `site` est `Up` |
| Docker : recos vides | `docker compose logs recsys` → le scheduler a-t-il tourné ? |
| XAMPP : Flask ne démarre pas | Vérifier `.env` et que MySQL est actif |
| Recommandations vides (XAMPP) | Vérifier que `recommend run` a bien tourné |
| Skill gaps vides | Relancer `run_gaps.py` avec Anaconda base |
| Email non reçu | Montrer le code Flask-Mail, expliquer que ça marche en prod |
