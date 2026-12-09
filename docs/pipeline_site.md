# Pipeline B — Site web

## Vue d'ensemble des étapes

| Étape | Description | URL principale |
|-------|-------------|---------------|
| B1 | Squelette Flask, blueprints, base | — |
| B2 | Comptes, rôles, sécurité (rate-limit, CSRF, email) | `/auth/` |
| B3 | Profil candidat, visibilité, export RGPD | `/profil/` |
| B4 | Dépôt de CV PDF, génération PDF | `/cv/` |
| B5 | Espace entreprise, création d'offres | `/entreprise/` |
| B6 | Recherche d'offres (mots-clés, contrat, remote) | `/offres/` |
| B7 | Page recommandations, feedback (clics/rejets) | `/recommandations/` |
| B8 | Écarts de compétences | `/competences` |
| B9 | Alertes email (CLI `flask send-alerts`) | `/alertes/` |
| B10 | Liste de candidats pour les entreprises | `/entreprise/candidats/` |
| B11 | Administration (modération offres, comptes) | `/admin/` |
| B12 | Sécurité, 30 tests manuels, SUS, démo | — |

## Rôles utilisateurs

| Rôle | Accès |
|------|-------|
| `candidat` | Profil, CV, offres, recommandations, alertes |
| `entreprise` | Offres, candidatures reçues, liste candidats |
| `admin` | Modération offres, gestion comptes, audit log |

## Lancer le site

```bash
cd site/
flask run
# → http://localhost:5000
```

Comptes de démo (après `python db/seed_demo.py`) :

| Email | Mot de passe | Rôle |
|-------|-------------|------|
| `alice@demo-ensam.ma` | `Alice2024!` | Candidat |
| `techcorp@demo-ensam.ma` | `TechCorp2024!` | Entreprise |
| `admin@demo-ensam.ma` | `Admin2024!` | Admin |

## Sécurité

- Protection CSRF sur tous les formulaires (Flask-WTF)
- Rate limiting sur les connexions : 20 tentatives POST / 15 min par IP
- Mots de passe hachés (bcrypt)
- Validation des uploads (magic bytes PDF, extension image)
- Noms de fichiers UUID (pas le nom original)
- Journalisation des actions admin dans `audit_log`

Voir la [checklist de sécurité complète](securite_checklist.md).
