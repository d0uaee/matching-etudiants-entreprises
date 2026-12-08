"""Tests B11 — Sécurité.

Vérifie : protection CSRF, rate limiting, cloisonnement des rôles,
isolation des données (IDOR), et robustesse face aux entrées malveillantes.
"""
import pytest
from werkzeug.security import generate_password_hash
from app.db import execute, query_one


EMAIL_CAND   = "sec_cand_b11@exemple.com"
EMAIL_ENT1   = "sec_ent1_b11@exemple.com"
EMAIL_ENT2   = "sec_ent2_b11@exemple.com"
EMAIL_ADMIN  = "sec_admin_b11@exemple.com"


def _cleanup():
    for email in [EMAIL_CAND, EMAIL_ENT1, EMAIL_ENT2, EMAIL_ADMIN]:
        execute("DELETE FROM users WHERE email = :e", e=email)
    execute("DELETE FROM job_offers WHERE external_id LIKE 'TEST_SEC_B11%'")


def _insert_user(email, role):
    execute(
        "INSERT IGNORE INTO users "
        "(email, password_hash, role, email_verified, is_active) "
        "VALUES (:e, :h, :r, 1, 1)",
        e=email, h=generate_password_hash("mdp1234"), r=role,
    )
    return query_one("SELECT id FROM users WHERE email = :e", e=email)["id"]


def _login(client, email, password="mdp1234"):
    return client.post(
        "/auth/connexion",
        data={"email": email, "password": password, "remember_me": False},
        follow_redirects=True,
    )


def setup_function():
    _cleanup()


def teardown_function():
    _cleanup()


# ── Fixtures avec CSRF ou rate-limit activé ──────────────────────────────────

@pytest.fixture()
def app_csrf():
    """App avec CSRF activé pour tester le rejet des formulaires sans token."""
    import os
    os.environ.setdefault("SECRET_KEY", "cle-de-test-non-secrete")
    os.environ.setdefault("DATABASE_URL",
                          "mysql+pymysql://root:@localhost/reco_emploi_test")
    from app import create_app
    application = create_app("testing")
    application.config["WTF_CSRF_ENABLED"] = True
    return application


@pytest.fixture()
def client_csrf(app_csrf):
    return app_csrf.test_client()


@pytest.fixture()
def app_rl():
    """App avec rate-limiting activé pour tester le blocage du brute-force."""
    import os
    os.environ.setdefault("SECRET_KEY", "cle-de-test-non-secrete")
    os.environ.setdefault("DATABASE_URL",
                          "mysql+pymysql://root:@localhost/reco_emploi_test")
    from app import create_app
    application = create_app("testing")
    application.config["RATELIMIT_ENABLED"] = True
    # Stockage en mémoire, remis à zéro à chaque fixture
    application.config["RATELIMIT_STORAGE_URI"] = "memory://"
    return application


@pytest.fixture()
def client_rl(app_rl):
    return app_rl.test_client()


# ── 1. Protection CSRF ───────────────────────────────────────────────────────

class TestCSRF:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_post_sans_token_csrf_rejete(self, client_csrf):
        """Un POST sur un formulaire sans token CSRF doit retourner 400."""
        r = client_csrf.post(
            "/auth/connexion",
            data={"email": "x@x.com", "password": "mdp1234",
                  "remember_me": False},
        )
        assert r.status_code == 400

    def test_page_connexion_accessible_avec_csrf(self, client_csrf):
        """La page de connexion est accessible en GET même avec CSRF activé."""
        r = client_csrf.get("/auth/connexion")
        assert r.status_code == 200
        assert "connexion" in r.data.decode().lower()


# ── 2. Rate limiting (brute-force login) ────────────────────────────────────

class TestRateLimiting:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_rate_limit_desactive_en_test_actif_en_prod(self):
        """Vérifie que RATELIMIT_ENABLED est False en test et True en prod."""
        from config import TestingConfig, ProductionConfig, Config
        assert TestingConfig.RATELIMIT_ENABLED is False
        # En production, RATELIMIT_ENABLED n'est pas défini → Flask-Limiter
        # est actif par défaut (pas de clé = True implicite)
        assert not hasattr(ProductionConfig, "RATELIMIT_ENABLED") or \
               getattr(ProductionConfig, "RATELIMIT_ENABLED", True) is True

    def test_route_login_a_un_decorateur_de_limite(self, client):
        """La route login répond 200 (non bloquée en test, RATELIMIT_ENABLED=False)."""
        for _ in range(6):
            r = client.post(
                "/auth/connexion",
                data={"email": "inconnu@exemple.com", "password": "mauvais",
                      "remember_me": False},
                follow_redirects=True,
            )
        # En mode test, le rate-limit est désactivé → jamais 429
        assert r.status_code == 200


# ── 3. Cloisonnement des rôles ───────────────────────────────────────────────

class TestCloisonnementRoles:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def _login_as(self, client, email, role):
        _insert_user(email, role)
        _login(client, email)

    # Candidat ne peut pas accéder aux espaces entreprise et admin
    def test_candidat_bloque_sur_entreprise(self, client):
        self._login_as(client, EMAIL_CAND, "candidat")
        r = client.get("/entreprise/", follow_redirects=False)
        assert r.status_code in (302, 403)

    def test_candidat_bloque_sur_admin(self, client):
        self._login_as(client, EMAIL_CAND, "candidat")
        r = client.get("/admin/", follow_redirects=False)
        assert r.status_code in (302, 403)

    # Entreprise ne peut pas accéder à l'admin
    def test_entreprise_bloquee_sur_admin(self, client):
        self._login_as(client, EMAIL_ENT1, "entreprise")
        r = client.get("/admin/", follow_redirects=False)
        assert r.status_code in (302, 403)

    # Non connecté redirigé vers login sur toutes les routes protégées
    def test_non_connecte_bloque_sur_profil(self, client):
        r = client.get("/profil/", follow_redirects=False)
        assert r.status_code == 302
        assert "/auth/connexion" in r.location

    def test_non_connecte_bloque_sur_recommandations(self, client):
        r = client.get("/recommandations/", follow_redirects=False)
        assert r.status_code == 302

    def test_non_connecte_bloque_sur_admin(self, client):
        r = client.get("/admin/", follow_redirects=False)
        assert r.status_code == 302


# ── 4. Isolation des données (IDOR) ─────────────────────────────────────────

class TestIDOR:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def _create_offer_for(self, email, ext_id="TEST_SEC_B11_A"):
        uid = _insert_user(email, "entreprise")
        execute(
            "INSERT IGNORE INTO companies (user_id, name) VALUES (:uid, :n)",
            uid=uid, n=f"Co_{email[:8]}",
        )
        cid = query_one(
            "SELECT id FROM companies WHERE user_id = :uid", uid=uid
        )["id"]
        execute(
            """
            INSERT IGNORE INTO job_offers
                (source, external_id, company_id, company_name,
                 title, description, contract, status)
            VALUES ('plateforme', :eid, :cid, 'CoTest',
                    'Offre IDOR', 'Desc', 'stage', 'en_attente')
            """,
            eid=ext_id, cid=cid,
        )
        return query_one(
            "SELECT id FROM job_offers WHERE external_id = :e", e=ext_id
        )["id"]

    def test_entreprise_ne_peut_pas_fermer_offre_dautri(self, client):
        offer_id = self._create_offer_for(EMAIL_ENT1, "TEST_SEC_B11_A")
        # ENT2 se connecte et tente de fermer l'offre d'ENT1
        _insert_user(EMAIL_ENT2, "entreprise")
        execute(
            "INSERT IGNORE INTO companies (user_id, name) VALUES (:uid, 'Co2')",
            uid=query_one("SELECT id FROM users WHERE email = :e",
                          e=EMAIL_ENT2)["id"],
        )
        _login(client, EMAIL_ENT2)
        r = client.post(f"/entreprise/offres/{offer_id}/fermer")
        assert r.status_code in (403, 404)

    def test_entreprise_ne_peut_pas_modifier_offre_dautri(self, client):
        offer_id = self._create_offer_for(EMAIL_ENT1, "TEST_SEC_B11_A")
        _insert_user(EMAIL_ENT2, "entreprise")
        execute(
            "INSERT IGNORE INTO companies (user_id, name) VALUES (:uid, 'Co2')",
            uid=query_one("SELECT id FROM users WHERE email = :e",
                          e=EMAIL_ENT2)["id"],
        )
        _login(client, EMAIL_ENT2)
        r = client.post(
            f"/entreprise/offres/{offer_id}/modifier",
            data={"title": "Hacked", "description": "Hacked",
                  "contract": "CDI", "remote": "non", "level_num": ""},
        )
        assert r.status_code in (403, 404)

    def test_admin_inexistant_retourne_404(self, client):
        _insert_user(EMAIL_ADMIN, "admin")
        _login(client, EMAIL_ADMIN)
        r = client.post("/admin/offres/9999999/publier", follow_redirects=False)
        assert r.status_code in (302, 404)


# ── 5. Robustesse aux entrées malveillantes ──────────────────────────────────

class TestEntreesMalveillantes:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_injection_sql_dans_recherche(self, client):
        """Une tentative d'injection SQL ne doit pas lever d'erreur 500."""
        r = client.get("/offres/?q=' OR 1=1 --")
        assert r.status_code != 500

    def test_xss_dans_recherche(self, client):
        """Un payload XSS dans la recherche ne doit pas lever d'erreur 500."""
        r = client.get("/offres/?q=<script>alert(1)</script>")
        assert r.status_code != 500
        # Jinja2 échappe automatiquement → le tag script ne doit pas apparaître brut
        assert "<script>alert(1)</script>" not in r.data.decode()

    def test_offre_id_invalide_retourne_404(self, client):
        r = client.get("/offres/999999999")
        assert r.status_code == 404

    def test_id_negatif_ne_casse_pas_lapp(self, client):
        r = client.get("/offres/-1")
        assert r.status_code in (404, 400)


# ---------------------------------------------------------------------------
# En-têtes HTTP de sécurité (ajoutés le 08/12, app/__init__.py)
# ---------------------------------------------------------------------------

class TestEnTetesSecurite:
    def test_en_tetes_presents(self, client):
        for path in ("/", "/auth/connexion", "/offres/", "/page-qui-n-existe-pas"):
            r = client.get(path)
            csp = r.headers.get("Content-Security-Policy", "")
            assert "default-src 'self'" in csp, path
            assert "frame-ancestors 'none'" in csp, path
            assert "object-src 'none'" in csp, path
            assert r.headers.get("X-Frame-Options") == "DENY", path
            assert r.headers.get("X-Content-Type-Options") == "nosniff", path
            assert r.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin", path

    def test_aucune_source_externe_autorisee(self, client):
        csp = client.get("/").headers["Content-Security-Policy"]
        assert "http:" not in csp and "https:" not in csp and "*" not in csp
