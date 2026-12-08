# Checklist de sécurité — Plateforme matching étudiants-entreprises

Projet 4A n°29, ENSAM Meknès — Pr. Hosni  
Date de vérification : 06/12/2026, mise à jour le 08/12/2026 (mesures réelles, compte `app_site`)  
Vérificatrice : Douae (site B)

---

## 1. Injections SQL

| Point de contrôle | Statut | Référence |
|-------------------|--------|-----------|
| Toutes les requêtes utilisent des paramètres liés (`:param`) via SQLAlchemy | ✅ OK | tous les fichiers `routes.py` |
| Aucune concaténation de chaîne dans les requêtes avec données utilisateur | ✅ OK | vérifié manuellement |
| Clause WHERE dynamique dans `send-alerts` : structure en dur, valeurs paramétrées | ✅ OK | `site/commands.py` |

**Test manuel :** `' OR '1'='1` saisi dans la recherche → la valeur est passée en paramètre lié (`LIKE :kw`), elle est cherchée comme du texte ordinaire : aucune injection possible.

---

## 2. Cross-Site Scripting (XSS)

| Point de contrôle | Statut | Référence |
|-------------------|--------|-----------|
| Jinja2 auto-escaping activé par défaut | ✅ OK | comportement par défaut Flask |
| Aucun filtre `\|safe` appliqué à des données utilisateur | ✅ OK | vérifié dans tous les templates |
| Contenu JSON injecté via `data-*` attributes ou `json.dumps` encodé | ✅ OK | `profile/editer.html` (skills_json, etc.) |
| Pages d'erreur personnalisées (pas de stack trace en production) | ✅ OK | `app/errors.py` + `config.py` DEBUG=False en prod |

---

## 3. CSRF (Cross-Site Request Forgery)

| Point de contrôle | Statut | Référence |
|-------------------|--------|-----------|
| `Flask-WTF CSRFProtect` activé globalement | ✅ OK | `app/__init__.py` |
| Tous les formulaires incluent `{{ form.hidden_tag() }}` ou `{{ csrf_token() }}` | ✅ OK | vérifié dans tous les templates |
| `WTF_CSRF_ENABLED = True` en développement et production | ✅ OK | `site/config.py` |
| `SESSION_COOKIE_SAMESITE = "Lax"` | ✅ OK | `site/config.py` |

---

## 4. Contrôle d'accès

| Point de contrôle | Statut | Référence |
|-------------------|--------|-----------|
| Décorateur `@role_required("candidat")` sur toutes les routes candidat | ✅ OK | blueprints profile, cv, reco, alerts |
| Décorateur `@role_required("entreprise")` sur toutes les routes entreprise | ✅ OK | blueprint company |
| Décorateur `@role_required("admin")` sur toutes les routes admin | ✅ OK | blueprint admin |
| Vérification propriétaire pour les CV (`_owns_cv`) | ✅ OK | `cv/routes.py` |
| Vérification propriétaire pour les alertes (`_owns_alert`) | ✅ OK | `alerts/routes.py` |
| Une entreprise ne voit un profil candidat que s'il est visible (`visibility='visible'`) ou si le candidat a postulé chez elle ; sinon 403 | ✅ OK | `company/routes.py`, testé par `tests/test_candidatures.py` (règle dans `docs/decisions.md`, 08/12) |
| L'admin ne peut pas se supprimer lui-même | ✅ OK | `admin/routes.py` |

**Test manuel :** Alice (candidat) accède à `/admin/` → 403. Bob (entreprise) accède à `/profil/` → 403.

---

## 5. Téléversement de fichiers

| Point de contrôle | Statut | Référence |
|-------------------|--------|-----------|
| Vérification par magic bytes (PDF : `%PDF`, JPG : `\xff\xd8\xff`, PNG : `\x89PNG`) | ✅ OK | `cv/routes.py` `_pdf_magic`, `profile/routes.py` `_photo_magic` |
| Nom de fichier stocké remplacé par UUID (jamais le nom original) | ✅ OK | `uuid.uuid4().hex` dans les deux routes |
| Taille maximale : 5 Mo (`MAX_CONTENT_LENGTH`) | ✅ OK | `site/config.py` |
| Dossier de stockage hors de la racine web (`storage/cv/`, `storage/photos/`) | ✅ OK | `site/config.py`, servi via `send_from_directory` |
| Extension vérifiée par Flask-WTF (`FileAllowed(["pdf"])`) en plus des magic bytes | ✅ OK | `cv/routes.py` |

---

## 6. Sessions et authentification

| Point de contrôle | Statut | Référence |
|-------------------|--------|-----------|
| `session_protection = "strong"` (invalide la session en cas de changement d'IP/UA) | ✅ OK | `app/__init__.py` |
| `SESSION_COOKIE_HTTPONLY = True` (cookie non accessible en JS) | ✅ OK | `site/config.py` |
| `SESSION_COOKIE_SECURE = True` activé en production | ✅ OK | `site/config.py` ProductionConfig |
| Mots de passe hachés avec `werkzeug.security.generate_password_hash` (PBKDF2-SHA256) | ✅ OK | `auth/routes.py` |
| Token de réinitialisation signé + expirant 1 h (`URLSafeTimedSerializer`) | ✅ OK | `security.py` |
| Rate limiting sur la connexion : 20 requêtes / 15 min par IP | ✅ OK | `auth/routes.py` ligne 56 |

---

## 7. Comptes MySQL séparés

| Point de contrôle | Statut | Référence |
|-------------------|--------|-----------|
| `app_site` : droits limités aux tables du site, pas d'accès à `skills_ref` en écriture | ✅ OK | `db/accounts.sql` + migrations 003 et 004 |
| Le site se connecte réellement avec `app_site` (et non `root`) | ✅ OK | `site/.env` ; vérifié le 08/12 : les 36 écritures du site passent sans refus de droits, parcours candidat / entreprise / admin sans erreur |
| `app_reco` : lecture seule sur les tables utilisateur, écriture sur recommendations | ✅ OK | `db/accounts.sql` |
| Les tests automatiques n'écrivent jamais dans la vraie base | ✅ OK | base séparée `reco_emploi_test`, garde-fou dans `tests/conftest.py` |
| Mot de passe root MySQL | ⚠️ Local seulement | root sans mot de passe sur le poste de développement (XAMPP) ; n'est utilisé ni par le site ni par le moteur. À protéger avant tout déploiement |
| Mots de passe hors de Git (`accounts.local.sql` dans `.gitignore`) | ✅ OK | `.gitignore` racine |

---

## 8. Pages d'erreur

| Point de contrôle | Statut | Référence |
|-------------------|--------|-----------|
| Page 403 personnalisée (pas de stack trace) | ✅ OK | `templates/errors/403.html` |
| Page 404 personnalisée | ✅ OK | `templates/errors/404.html` |
| Page 500 personnalisée (erreur loggée serveur, message neutre à l'utilisateur) | ✅ OK | `templates/errors/500.html` + `app/errors.py` |

---

## 9. Index et performances des requêtes critiques

Temps **mesurés** (et non estimés) avec `site/scripts/mesure_requetes.py`, qui rejoue les requêtes exactes du code : 3 exécutions de chauffe, puis 30 exécutions ; on garde la médiane et le 95e centile.

Environnement : 08/12/2026, MariaDB 10.4.32 (XAMPP, réglages par défaut), Windows 11, poste de développement.
Volume : la base locale du site ne contient que les 26 offres de démonstration (les offres Kaggle sont importées par A). Pour mesurer au volume réel, la base de **test** est remplie de **50 000 offres de synthèse** : description de 200 mots tirés d'un vocabulaire de 20 000 mots (loi de Zipf, comme un vrai texte), et des mots-clés placés dans une part connue des offres (0,5 % à 30 %), pour mesurer aussi le pire cas.

```powershell
python scripts/mesure_requetes.py --echelle 50000
```

### Recherche par mot-clé : ancien code (`LIKE`) contre nouveau code (FULLTEXT)

Jusqu'au 08/12, la recherche utilisait `LIKE '%mot%'`, qui ne peut utiliser aucun index : MySQL relisait toutes les descriptions. Elle utilise maintenant l'index FULLTEXT `ft_offers` (`MATCH … AGAINST`, `site/app/recherche.py`), dans `/offres/` et dans `send-alerts`.

| Mot cherché (part des offres qui le contiennent) | Ancien code `LIKE` | Nouveau code FULLTEXT (médiane / 95e c.) |
|---|---|---|
| « kubernetes » (0,5 %) | ≈ 30 s (relit tout) | 0,5 s / 0,9 s |
| « python » (5 %) | ≈ 30 s | 2,0 s / 2,9 s |
| « excel » (15 %) | ≈ 30 s | 2,7 s / 3,3 s |
| « engineer » (30 %) | ≈ 30 s | 2,9 s / 3,1 s |

L'ancien code relit toutes les descriptions quel que soit le mot : une seule mesure (« python », 3 exécutions : 30 s) vaut pour tous les mots.

### Autres requêtes (50 000 offres)

| Requête (fichier) | Index utilisé (EXPLAIN) | Médiane | 95e centile |
|---|---|---|---|
| Liste des offres, page 1, sans filtre (`offers/routes.py`) | `idx_offers_status` | 3,0 ms | 11,5 ms |
| Comptage des offres, sans filtre (`offers/routes.py`) | `idx_offers_status` | 219 ms | 449 ms |
| Détail d'une offre (`offers/routes.py`) | `PRIMARY` | 2,4 ms | 4,7 ms |
| Recommandations d'un profil (`reco/routes.py`) | `idx_reco_rank`, `PRIMARY`, `idx_fb_profile` | 2,2 ms | 3,5 ms |
| Profils à recalculer (`needs_recompute = 1`) | `idx_profiles_recompute` | 1,6 ms | 3,7 ms |
| Alertes actives (`commands.py send-alerts`) | `idx_alerts_active` | 2,4 ms | 3,3 ms |

Sur la base de démonstration (26 offres), toutes les requêtes prennent moins de 6 ms au 95e centile.

**Constat :** le passage au FULLTEXT divise le temps de recherche par 10 à 60, mais une recherche reste à 0,5 – 3 s à 50 000 offres. Cause identifiée : le cache de MySQL (`innodb_buffer_pool_size`) est à **16 Mo**, valeur par défaut de XAMPP, alors que la table `job_offers` (données + index) pèse **209 Mo** ; chaque recherche relit donc le disque.
**Action prévue :** passer `innodb_buffer_pool_size` à 256 Mo dans `C:\xampp\mysql\bin\my.ini`, redémarrer MySQL, puis relancer la mesure (non encore fait : les chiffres ci-dessus sont ceux de la configuration par défaut).

---

## 10. Points restants / améliorations futures

| Point | Priorité | Note |
|-------|----------|------|
| Recherche d'offres : passée au FULLTEXT (≈ 30 s → 0,5 – 3 s à 50 000 offres) ; cache MySQL de 16 Mo | **Haut** | Augmenter `innodb_buffer_pool_size` puis remesurer (section 9) |
| En-têtes HTTP de sécurité (Content-Security-Policy, X-Frame-Options) | Moyen | À ajouter via Flask-Talisman en production |
| Vérification email obligatoire avant connexion | Bas | Flux implémenté, non bloquant en démo |
| Journalisation des connexions échouées | Bas | Flask-Limiter bloque après 20 essais, pas de log dédié |
| `send-notifications` (B9) : commande stub | Bas | Non critique, alertes email fonctionnelles via `send-alerts` |
| Migration 004 (droits photo et alertes de `app_site`) | Moyen | Appliquée en local, en attente de relecture par A |

---

## Résumé

**Niveau de sécurité global : SATISFAISANT pour un prototype académique.**

Les 9 catégories OWASP Top 10 pertinentes pour ce type d'application sont couvertes :
injection SQL, XSS, CSRF, contrôle d'accès, mauvaise configuration de sécurité,
fichiers uploadés, exposition de données sensibles, authentification.

Aucune vulnérabilité critique identifiée. Un problème de performance a été mesuré puis réduit : la recherche
par mot-clé passe de ≈ 30 s à 0,5 – 3 s à 50 000 offres (index FULLTEXT) ; le réglage du cache MySQL reste à faire (section 9). Les autres points restants
concernent le durcissement pour un déploiement en production réelle.
