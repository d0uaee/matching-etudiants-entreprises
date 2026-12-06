"""Tests B9 — Administration."""
import pytest
from werkzeug.security import generate_password_hash
from app.db import execute, query_one

EMAIL_ADMIN   = "admin_b9@exemple.com"
EMAIL_CANDIDAT = "candidat_b9@exemple.com"
EMAIL_ENT     = "ent_b9@exemple.com"


def _cleanup():
    execute("DELETE FROM users WHERE email IN (:a, :c, :e)",
            a=EMAIL_ADMIN, c=EMAIL_CANDIDAT, e=EMAIL_ENT)
    execute("DELETE FROM job_offers WHERE external_id = 'TEST_B9'")


def _create_admin(client):
    execute(
        "INSERT IGNORE INTO users (email, password_hash, role, email_verified, is_active) "
        "VALUES (:e, :h, 'admin', 1, 1)",
        e=EMAIL_ADMIN, h=generate_password_hash("mdp1234"),
    )
    client.post("/auth/connexion",
                data={"email": EMAIL_ADMIN, "password": "mdp1234", "remember_me": False},
                follow_redirects=True)
    return query_one("SELECT id FROM users WHERE email = :e", e=EMAIL_ADMIN)["id"]


def _create_offer_en_attente():
    execute(
        "INSERT IGNORE INTO users (email, password_hash, role, email_verified, is_active) "
        "VALUES (:e, :h, 'entreprise', 1, 1)",
        e=EMAIL_ENT, h=generate_password_hash("mdp1234"),
    )
    ent_uid = query_one("SELECT id FROM users WHERE email = :e", e=EMAIL_ENT)["id"]
    execute(
        "INSERT IGNORE INTO companies (user_id, name) VALUES (:uid, 'EntB9')",
        uid=ent_uid,
    )
    cid = query_one("SELECT id FROM companies WHERE user_id = :uid", uid=ent_uid)["id"]
    execute(
        """
        INSERT IGNORE INTO job_offers
            (source, external_id, company_id, company_name, title, description,
             contract, status)
        VALUES ('plateforme', 'TEST_B9', :cid, 'EntB9',
                'Offre Test B9', 'Desc', 'stage', 'en_attente')
        """,
        cid=cid,
    )
    return query_one("SELECT id FROM job_offers WHERE external_id = 'TEST_B9'")["id"]


def setup_function():
    _cleanup()


def teardown_function():
    _cleanup()


class TestAccesAdmin:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_non_connecte_redirige(self, client):
        r = client.get("/admin/", follow_redirects=False)
        assert r.status_code == 302

    def test_candidat_ne_peut_pas_acceder(self, client):
        execute(
            "INSERT IGNORE INTO users (email, password_hash, role, email_verified, is_active) "
            "VALUES (:e, :h, 'candidat', 1, 1)",
            e=EMAIL_CANDIDAT, h=generate_password_hash("mdp1234"),
        )
        client.post("/auth/connexion",
                    data={"email": EMAIL_CANDIDAT, "password": "mdp1234", "remember_me": False},
                    follow_redirects=True)
        r = client.get("/admin/", follow_redirects=False)
        assert r.status_code in (302, 403)

    def test_admin_voit_dashboard(self, client):
        _create_admin(client)
        r = client.get("/admin/")
        assert r.status_code == 200
        assert "Administration" in r.data.decode()


class TestModerationOffres:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_voir_offres_en_attente(self, client):
        _create_admin(client)
        offer_id = _create_offer_en_attente()
        r = client.get("/admin/offres/")
        assert r.status_code == 200
        assert "Offre Test B9" in r.data.decode()

    def test_publier_offre(self, client):
        _create_admin(client)
        offer_id = _create_offer_en_attente()
        r = client.post(f"/admin/offres/{offer_id}/publier", follow_redirects=True)
        assert r.status_code == 200
        assert "publiée" in r.data.decode()
        row = query_one("SELECT status FROM job_offers WHERE id = :id", id=offer_id)
        assert row["status"] == "publiee"

    def test_rejeter_offre(self, client):
        _create_admin(client)
        offer_id = _create_offer_en_attente()
        r = client.post(f"/admin/offres/{offer_id}/rejeter", follow_redirects=True)
        assert r.status_code == 200
        row = query_one("SELECT status FROM job_offers WHERE id = :id", id=offer_id)
        assert row["status"] == "fermee"

    def test_publier_enregistre_audit(self, client):
        _create_admin(client)
        offer_id = _create_offer_en_attente()
        client.post(f"/admin/offres/{offer_id}/publier", follow_redirects=True)
        log = query_one(
            "SELECT id FROM audit_log WHERE action='publier_offre' AND target_id=:tid",
            tid=str(offer_id),
        )
        assert log is not None


class TestGestionComptes:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_voir_liste_comptes(self, client):
        _create_admin(client)
        r = client.get("/admin/comptes/")
        assert r.status_code == 200

    def test_toggle_desactive_compte(self, client):
        _create_admin(client)
        execute(
            "INSERT IGNORE INTO users (email, password_hash, role, email_verified, is_active) "
            "VALUES (:e, :h, 'candidat', 1, 1)",
            e=EMAIL_CANDIDAT, h=generate_password_hash("mdp1234"),
        )
        uid = query_one("SELECT id FROM users WHERE email = :e", e=EMAIL_CANDIDAT)["id"]
        r = client.post(f"/admin/comptes/{uid}/toggle", follow_redirects=True)
        assert r.status_code == 200
        row = query_one("SELECT is_active FROM users WHERE id = :id", id=uid)
        assert row["is_active"] == 0
