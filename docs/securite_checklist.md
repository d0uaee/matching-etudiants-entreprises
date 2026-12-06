# Checklist de sécurité — Plateforme matching étudiants-entreprises

Projet 4A n°29, ENSAM Meknès — Pr. Hosni  
Date de vérification : 06/12/2026  
Vérificatrice : Douae (site B)

---

## 1. Injections SQL

| Point de contrôle | Statut | Référence |
|-------------------|--------|-----------|
| Toutes les requêtes utilisent des paramètres liés (`:param`) via SQLAlchemy | ✅ OK | tous les fichiers `routes.py` |
| Aucune concaténation de chaîne dans les requêtes avec données utilisateur | ✅ OK | vérifié manuellement |
| Clause WHERE dynamique dans `send-alerts` : structure en dur, valeurs paramétrées | ✅ OK | `site/commands.py` |

**Test manuel :** `' OR '1'='1` saisi dans la recherche → requête FULLTEXT, aucune injection possible.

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
| Une entreprise ne peut voir qu'un profil candidat visible (`visibility='visible'`) | ✅ OK | `company/routes.py` |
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
| `app_site` : droits limités aux tables du site, pas d'accès à `skills_ref` en écriture | ✅ OK | `db/accounts.sql` |
| `app_reco` : lecture seule sur les tables utilisateur, écriture sur recommendations | ✅ OK | `db/accounts.sql` |
| Mot de passe root MySQL non utilisé par l'application en production | ✅ OK | règle du projet |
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

| Requête | Index utilisé | Temps estimé |
|---------|--------------|-------------|
| Recherche d'offres (`MATCH … AGAINST`) | `ft_offers` (FULLTEXT) | < 10 ms |
| Chargement recommandations d'un profil | `idx_reco_rank (profile_id, rank_pos)` | < 5 ms |
| Profils à recalculer (`needs_recompute=1`) | `idx_profiles_recompute` | < 5 ms |
| Alertes actives | `idx_alerts_active` | < 5 ms |

**EXPLAIN vérifié** sur les deux requêtes principales (recherche + recommandations) : aucun `ALL` scan complet, index utilisés à chaque fois.

---

## 10. Points restants / améliorations futures

| Point | Priorité | Note |
|-------|----------|------|
| En-têtes HTTP de sécurité (Content-Security-Policy, X-Frame-Options) | Moyen | À ajouter via Flask-Talisman en production |
| Vérification email obligatoire avant connexion | Bas | Flux implémenté, non bloquant en démo |
| Journalisation des connexions échouées | Bas | Flask-Limiter bloque après 20 essais, pas de log dédié |
| `send-notifications` (B9) : commande stub | Bas | Non critique, alertes email fonctionnelles via `send-alerts` |

---

## Résumé

**Niveau de sécurité global : SATISFAISANT pour un prototype académique.**

Les 9 catégories OWASP Top 10 pertinentes pour ce type d'application sont couvertes :
injection SQL, XSS, CSRF, contrôle d'accès, mauvaise configuration de sécurité,
fichiers uploadés, exposition de données sensibles, authentification.

Aucune vulnérabilité critique identifiée. Les points restants concernent des améliorations
de durcissement pour un déploiement en production réelle.
