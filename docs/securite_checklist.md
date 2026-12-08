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
| En-tête `Content-Security-Policy` : scripts, styles, images et requêtes chargés seulement depuis le site (`'self'`), `object-src 'none'`, `base-uri 'self'`, `form-action 'self'` | ✅ OK (avec limite) | `app/__init__.py` (`security_headers`), testé par `tests/test_security_b11.py::TestEnTetesSecurite` ; vérifié dans le navigateur le 08/12 : aucune page bloquée |
| Limite de la CSP : `'unsafe-inline'` autorisé pour les scripts et styles, car les templates contiennent du JavaScript dans la page (4 balises `<script>`, des `onclick`) | ⚠️ Limite | Pour l'enlever : déplacer ce JavaScript dans des fichiers `static/js/` |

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
| Anti-clickjacking : `X-Frame-Options: DENY` + `frame-ancestors 'none'` (le site ne peut pas être affiché dans une iframe d'un autre site) | ✅ OK | `app/__init__.py`, testé |
| `X-Content-Type-Options: nosniff` et `Referrer-Policy: strict-origin-when-cross-origin` | ✅ OK | `app/__init__.py`, testé |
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

Environnement : 08/12/2026, MariaDB 10.4.32 (XAMPP), Windows 11, poste de développement (32 Go de RAM).
Volume : la base locale du site ne contient que les 26 offres de démonstration (les offres Kaggle sont importées par A). Pour mesurer au volume réel, la base de **test** est remplie de **50 000 offres de synthèse** : description de 200 mots tirés d'un vocabulaire de 20 000 mots (loi de Zipf, comme un vrai texte), et des mots-clés placés dans une part connue des offres (0,5 % à 30 %), pour mesurer aussi le pire cas.

```powershell
python scripts/mesure_requetes.py --echelle 50000
```

### Recherche par mot-clé : deux corrections successives

1. **Code** : jusqu'au 08/12, la recherche utilisait `LIKE '%mot%'`, qui ne peut utiliser aucun index (MySQL relit toutes les descriptions). Elle utilise maintenant l'index FULLTEXT `ft_offers` (`MATCH … AGAINST`, `site/app/recherche.py`), dans `/offres/` et dans `send-alerts`.
2. **Configuration MySQL** : le cache InnoDB (`innodb_buffer_pool_size`) était à **16 Mo**, valeur par défaut de XAMPP, pour une table `job_offers` de **209 Mo** (données + index) : chaque recherche relisait le disque. Il est passé à **256 Mo** dans `C:\xampp\mysql\bin\my.ini`.

Temps du comptage des résultats (médiane / 95e centile) :

| Mot cherché (part des offres) | `LIKE`, cache 16 Mo (avant) | FULLTEXT, cache 16 Mo | **FULLTEXT, cache 256 Mo (actuel)** |
|---|---|---|---|
| « kubernetes » (0,5 %) | ≈ 30 s | 0,5 s / 0,8 s | **1,7 ms / 3,2 ms** |
| « python » (5 %) | ≈ 30 s | 2,0 s / 2,5 s | **28 ms / 47 ms** |
| « excel » (15 %) | ≈ 30 s | 2,0 s / 2,8 s | **41 ms / 67 ms** |
| « engineer » (30 %) | ≈ 30 s | 2,7 s / 3,1 s | **67 ms / 112 ms** |

`LIKE` relit toutes les descriptions quel que soit le mot : une seule mesure (« python », 3 exécutions) vaut pour tous les mots. Pour isoler l'effet de chaque correction : avec le cache de 256 Mo, l'ancien `LIKE` prend encore 840 ms ; c'est l'index FULLTEXT qui le ramène à 28 ms.

Page 1 de la recherche (ce que l'utilisateur attend réellement, cache 256 Mo) : 1,9 ms (« kubernetes ») à 70 ms (« engineer »), 98 ms au pire au 95e centile.

### Autres requêtes (50 000 offres, cache 256 Mo)

| Requête (fichier) | Index utilisé (EXPLAIN) | Médiane | 95e centile |
|---|---|---|---|
| Liste des offres, page 1, sans filtre (`offers/routes.py`) | `idx_offers_status` | 0,8 ms | 2,0 ms |
| Comptage des offres, sans filtre (`offers/routes.py`) | `idx_offers_status` | 15 ms | 26 ms |
| Détail d'une offre (`offers/routes.py`) | `PRIMARY` | 0,7 ms | 1,2 ms |
| Recommandations d'un profil (`reco/routes.py`) | `idx_reco_rank`, `PRIMARY`, `idx_fb_profile` | 4,0 ms | 6,1 ms |
| Profils à recalculer (`needs_recompute = 1`) | `idx_profiles_recompute` | 0,7 ms | 1,0 ms |
| Alertes actives (`commands.py send-alerts`) | `idx_alerts_active` | 0,6 ms | 1,0 ms |

**Conclusion :** à 50 000 offres, toutes les requêtes du site répondent en moins de 115 ms au 95e centile. Sur la base de démonstration (26 offres), toutes prennent moins de 6 ms.
**À reproduire sur toute nouvelle machine :** régler `innodb_buffer_pool_size=256M` dans `my.ini` (le réglage par défaut de XAMPP, 16 Mo, multiplie les temps de recherche par 30 à 300).

---

## 10. Points restants / améliorations futures

| Point | Priorité | Note |
|-------|----------|------|
| JavaScript écrit dans les templates (empêche une CSP sans `'unsafe-inline'`) | Bas | Déplacer dans `static/js/` ; les autres en-têtes sont en place (section 2) |
| Vérification email obligatoire avant connexion | Bas | Flux implémenté, non bloquant en démo |
| Journalisation des connexions échouées | Bas | Flask-Limiter bloque après 20 essais, pas de log dédié |
| `send-notifications` (B9) : commande stub | Bas | Non critique, alertes email fonctionnelles via `send-alerts` |
| Migration 004 (droits photo et alertes de `app_site`) | Moyen | Appliquée en local et testée (scénario T31) ; envoyée à A pour relecture le 08/12, réponse attendue |

---

## Résumé

**Niveau de sécurité global : SATISFAISANT pour un prototype académique.**

Les 9 catégories OWASP Top 10 pertinentes pour ce type d'application sont couvertes :
injection SQL, XSS, CSRF, contrôle d'accès, mauvaise configuration de sécurité,
fichiers uploadés, exposition de données sensibles, authentification.

Aucune vulnérabilité critique identifiée. Un problème de performance a été mesuré puis corrigé : la recherche
par mot-clé passe de ≈ 30 s à moins de 115 ms à 50 000 offres (index FULLTEXT + cache MySQL, section 9). Les autres points restants
concernent le durcissement pour un déploiement en production réelle.
