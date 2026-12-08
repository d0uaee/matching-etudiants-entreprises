"""Tests B10 — Parcours d'intégration bout en bout.

Chaque scénario traverse plusieurs blueprints enchaînés pour vérifier
que les données circulent correctement à travers tout le système.
"""
import pytest
from werkzeug.security import generate_password_hash
from app.db import execute, query_one


# ── Emails de test ──────────────────────────────────────────────────────────
EMAIL_CAND  = "integ_candidat_b10@exemple.com"
EMAIL_ENT   = "integ_entreprise_b10@exemple.com"
EMAIL_ADMIN = "integ_admin_b10@exemple.com"


def _cleanup():
    execute("DELETE FROM users WHERE email = :e", e=EMAIL_CAND)
    execute("DELETE FROM users WHERE email = :e", e=EMAIL_ENT)
    execute("DELETE FROM users WHERE email = :e", e=EMAIL_ADMIN)
    execute("DELETE FROM job_offers WHERE external_id = 'TEST_B10'")


def _insert_user(email, role, verified=1):
    execute(
        "INSERT IGNORE INTO users "
        "(email, password_hash, role, email_verified, is_active) "
        "VALUES (:e, :h, :r, :v, 1)",
        e=email, h=generate_password_hash("mdp1234"), r=role, v=verified,
    )
    return query_one("SELECT id FROM users WHERE email = :e", e=email)["id"]


def _login(client, email):
    client.post(
        "/auth/connexion",
        data={"email": email, "password": "mdp1234", "remember_me": False},
        follow_redirects=True,
    )


def _logout(client):
    client.get("/auth/deconnexion", follow_redirects=True)


def setup_function():
    _cleanup()


def teardown_function():
    _cleanup()


# ── Scénario 1 : parcours candidat complet ──────────────────────────────────

class TestParcoursCandidat:
    """Candidat : connexion → profil → voir offre → postuler."""

    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_candidat_voit_offres_et_postule(self, client):
        # 1. Créer une offre publiée
        execute(
            """
            INSERT IGNORE INTO job_offers
                (source, external_id, title, description, contract, status, listed_at)
            VALUES ('test', 'TEST_B10', 'Offre Intégration B10',
                    'Description test', 'stage', 'publiee', NOW())
            """
        )
        offer_id = query_one(
            "SELECT id FROM job_offers WHERE external_id = 'TEST_B10'"
        )["id"]

        # 2. Créer et connecter le candidat
        uid = _insert_user(EMAIL_CAND, "candidat")
        execute(
            "INSERT IGNORE INTO candidate_profiles "
            "(user_id, target_type, visibility) VALUES (:uid, 'stage', 'prive')",
            uid=uid,
        )
        pid = query_one(
            "SELECT id FROM candidate_profiles WHERE user_id = :uid", uid=uid
        )["id"]
        _login(client, EMAIL_CAND)

        # 3. La liste des offres affiche l'offre
        r = client.get("/offres/")
        assert r.status_code == 200
        assert "Offre Intégration B10" in r.data.decode()

        # 4. La page de détail est accessible
        r = client.get(f"/offres/{offer_id}")
        assert r.status_code == 200
        assert "Envoyer ma candidature" in r.data.decode()

        # 5. Postuler crée la candidature en base
        r = client.post(
            f"/offres/{offer_id}/postuler",
            data={"message": "Je suis très motivé !"},
            follow_redirects=True,
        )
        assert r.status_code == 200
        assert "Candidature envoyée" in r.data.decode()

        row = query_one(
            "SELECT id FROM applications WHERE profile_id = :pid AND offer_id = :oid",
            pid=pid, oid=offer_id,
        )
        assert row is not None

    def test_candidat_ne_voit_pas_lespace_entreprise(self, client):
        _insert_user(EMAIL_CAND, "candidat")
        _login(client, EMAIL_CAND)
        r = client.get("/entreprise/", follow_redirects=False)
        assert r.status_code in (302, 403)

    def test_candidat_ne_voit_pas_ladmin(self, client):
        _insert_user(EMAIL_CAND, "candidat")
        _login(client, EMAIL_CAND)
        r = client.get("/admin/", follow_redirects=False)
        assert r.status_code in (302, 403)


# ── Scénario 2 : parcours entreprise + modération admin ─────────────────────

class TestParcoursEntrepriseAdmin:
    """Entreprise crée une offre → admin la publie → candidat postule
    → entreprise voit la candidature."""

    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def _setup_entreprise(self, client):
        uid = _insert_user(EMAIL_ENT, "entreprise")
        execute(
            "INSERT IGNORE INTO companies (user_id, name) VALUES (:uid, 'EntrepTest B10')",
            uid=uid,
        )
        cid = query_one("SELECT id FROM companies WHERE user_id = :uid", uid=uid)["id"]
        return uid, cid

    def test_offre_creee_en_attente_puis_publiee_par_admin(self, client):
        # 1. Entreprise crée une offre → statut en_attente
        uid_ent, cid = self._setup_entreprise(client)
        _login(client, EMAIL_ENT)

        r = client.post(
            "/entreprise/offres/creer",
            data={
                "title": "Offre Intégration B10",
                "description": "Description test intégration",
                "contract": "stage",
                "remote": "non",
                "level_num": "",
            },
            follow_redirects=True,
        )
        assert r.status_code == 200

        offer = query_one(
            "SELECT id, status FROM job_offers WHERE company_id = :cid",
            cid=cid,
        )
        assert offer is not None
        assert offer["status"] == "en_attente"
        offer_id = offer["id"]

        # 2. Admin publie l'offre
        _logout(client)
        _insert_user(EMAIL_ADMIN, "admin")
        _login(client, EMAIL_ADMIN)

        r = client.post(
            f"/admin/offres/{offer_id}/publier",
            follow_redirects=True,
        )
        assert r.status_code == 200

        row = query_one("SELECT status FROM job_offers WHERE id = :id", id=offer_id)
        assert row["status"] == "publiee"

        # 3. L'audit log enregistre l'action
        log = query_one(
            "SELECT id FROM audit_log WHERE action = 'publier_offre' AND target_id = :tid",
            tid=str(offer_id),
        )
        assert log is not None

    def test_candidature_visible_par_entreprise(self, client):
        # 1. Créer l'offre directement publiée
        uid_ent, cid = self._setup_entreprise(client)
        execute(
            """
            INSERT IGNORE INTO job_offers
                (source, external_id, company_id, company_name, title, description,
                 contract, status, listed_at)
            VALUES ('plateforme', 'TEST_B10', :cid, 'EntrepTest B10',
                    'Offre Intégration B10', 'Desc', 'stage', 'publiee', NOW())
            """,
            cid=cid,
        )
        offer_id = query_one(
            "SELECT id FROM job_offers WHERE external_id = 'TEST_B10'"
        )["id"]

        # 2. Candidat postule
        uid_cand = _insert_user(EMAIL_CAND, "candidat")
        execute(
            "INSERT IGNORE INTO candidate_profiles "
            "(user_id, target_type, visibility) VALUES (:uid, 'stage', 'prive')",
            uid=uid_cand,
        )
        pid = query_one(
            "SELECT id FROM candidate_profiles WHERE user_id = :uid", uid=uid_cand
        )["id"]
        execute(
            "INSERT IGNORE INTO applications "
            "(profile_id, offer_id, message, status) "
            "VALUES (:pid, :oid, 'Je suis motivé', 'envoyee')",
            pid=pid, oid=offer_id,
        )

        # 3. Entreprise voit la candidature dans son espace
        _login(client, EMAIL_ENT)
        r = client.get(f"/entreprise/offres/{offer_id}/candidatures")
        assert r.status_code == 200
        assert "Je suis motivé" in r.data.decode()
        # Ouvrir la liste marque automatiquement la candidature comme « vue »
        status = query_one(
            "SELECT status FROM applications WHERE profile_id = :pid AND offer_id = :oid",
            pid=pid, oid=offer_id,
        )["status"]
        assert status == "vue"


# ── Scénario 3 : parcours admin ─────────────────────────────────────────────

class TestParcoursAdmin:
    """Admin : dashboard → modérer offre → désactiver compte."""

    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_dashboard_accessible(self, client):
        _insert_user(EMAIL_ADMIN, "admin")
        _login(client, EMAIL_ADMIN)
        r = client.get("/admin/")
        assert r.status_code == 200
        assert "Administration" in r.data.decode()

    def test_desactiver_compte_via_toggle(self, client):
        _insert_user(EMAIL_ADMIN, "admin")
        _login(client, EMAIL_ADMIN)

        uid_cand = _insert_user(EMAIL_CAND, "candidat")
        r = client.post(
            f"/admin/comptes/{uid_cand}/toggle",
            follow_redirects=True,
        )
        assert r.status_code == 200
        row = query_one("SELECT is_active FROM users WHERE id = :id", id=uid_cand)
        assert row["is_active"] == 0

    def test_compte_desactive_ne_peut_pas_se_connecter(self, client):
        _insert_user(EMAIL_ADMIN, "admin")
        _login(client, EMAIL_ADMIN)

        uid_cand = _insert_user(EMAIL_CAND, "candidat")
        # Désactiver le compte
        client.post(f"/admin/comptes/{uid_cand}/toggle", follow_redirects=True)

        _logout(client)
        # Tenter de se connecter avec le compte désactivé
        r = client.post(
            "/auth/connexion",
            data={"email": EMAIL_CAND, "password": "mdp1234", "remember_me": False},
            follow_redirects=True,
        )
        assert r.status_code == 200
        assert "désactivé" in r.data.decode()
