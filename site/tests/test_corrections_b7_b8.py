"""Tests B7 & B8 — Corrections humaines (interface de validation + page admin)."""
import pytest
from werkzeug.security import generate_password_hash
from app.db import execute, query_one, query_all

CANDIDAT_EMAIL = "corr_candidat@exemple.com"
ADMIN_EMAIL    = "corr_admin@exemple.com"


def _cleanup():
    execute("DELETE FROM users WHERE email IN (:c, :a)", c=CANDIDAT_EMAIL, a=ADMIN_EMAIL)
    execute("DELETE FROM job_offers WHERE external_id = 'TEST_CORR'")


def _create_candidat(client):
    execute(
        "INSERT INTO users (email, password_hash, role, email_verified, is_active) "
        "VALUES (:e, :h, 'candidat', 1, 1)",
        e=CANDIDAT_EMAIL, h=generate_password_hash("mdp1234"),
    )
    client.post("/auth/connexion",
                data={"email": CANDIDAT_EMAIL, "password": "mdp1234", "remember_me": False},
                follow_redirects=True)
    uid = query_one("SELECT id FROM users WHERE email = :e", e=CANDIDAT_EMAIL)["id"]
    execute(
        "INSERT IGNORE INTO candidate_profiles (user_id, target_type, visibility) "
        "VALUES (:uid, 'stage', 'prive')", uid=uid,
    )
    pid = query_one("SELECT id FROM candidate_profiles WHERE user_id = :uid", uid=uid)["id"]
    return uid, pid


def _create_admin(client):
    execute(
        "INSERT INTO users (email, password_hash, role, email_verified, is_active) "
        "VALUES (:e, :h, 'admin', 1, 1)",
        e=ADMIN_EMAIL, h=generate_password_hash("mdp1234"),
    )
    client.post("/auth/connexion",
                data={"email": ADMIN_EMAIL, "password": "mdp1234", "remember_me": False},
                follow_redirects=True)
    uid = query_one("SELECT id FROM users WHERE email = :e", e=ADMIN_EMAIL)["id"]
    return uid


def _create_offer():
    execute(
        """
        INSERT IGNORE INTO job_offers
            (source, external_id, title, description, contract, status, listed_at)
        VALUES ('test', 'TEST_CORR', 'Offre Corrections', 'Desc', 'stage', 'publiee', NOW())
        """
    )
    return query_one("SELECT id FROM job_offers WHERE external_id = 'TEST_CORR'")["id"]


def setup_function():
    _cleanup()


def teardown_function():
    _cleanup()


class TestCorrectionsB7:
    """Tests des boutons pertinent/non_pertinent (tâche 7)."""

    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_pertinent_cree_correction(self, client):
        uid, pid = _create_candidat(client)
        oid = _create_offer()
        execute(
            "INSERT IGNORE INTO recommendations "
            "(profile_id, offer_id, rank_pos, score) VALUES (:pid, :oid, 1, 0.8)",
            pid=pid, oid=oid,
        )
        r = client.post(f"/recommandations/{oid}/pertinent", follow_redirects=True)
        assert r.status_code == 200
        row = query_one(
            "SELECT action, status FROM corrections "
            "WHERE offer_id=:oid AND profile_id=:pid AND kind='pertinence'",
            oid=oid, pid=pid,
        )
        assert row is not None
        assert row["action"] == "pertinent"
        assert row["status"] == "en_attente"

    def test_rejet_cree_correction_non_pertinent(self, client):
        uid, pid = _create_candidat(client)
        oid = _create_offer()
        execute(
            "INSERT IGNORE INTO recommendations "
            "(profile_id, offer_id, rank_pos, score) VALUES (:pid, :oid, 1, 0.8)",
            pid=pid, oid=oid,
        )
        client.post(f"/recommandations/{oid}/rejeter", follow_redirects=True)
        row = query_one(
            "SELECT action FROM corrections "
            "WHERE offer_id=:oid AND profile_id=:pid AND action='non_pertinent'",
            oid=oid, pid=pid,
        )
        assert row is not None


class TestCorrectionsB8:
    """Tests de la page admin de validation des corrections (tâche 8)."""

    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_page_corrections_admin(self, client):
        _create_admin(client)
        r = client.get("/admin/corrections/")
        assert r.status_code == 200
        assert "Corrections humaines" in r.data.decode()

    def test_valider_correction(self, client):
        uid_admin = _create_admin(client)
        oid = _create_offer()
        # Crée une correction manuellement
        execute(
            """
            INSERT INTO corrections
                (kind, offer_id, action, corrected_by, status)
            VALUES ('pertinence', :oid, 'pertinent', :uid, 'en_attente')
            """,
            oid=oid, uid=uid_admin,
        )
        corr_id = query_one(
            "SELECT id FROM corrections WHERE offer_id=:oid AND corrected_by=:uid",
            oid=oid, uid=uid_admin,
        )["id"]
        r = client.post(f"/admin/corrections/{corr_id}/valider", follow_redirects=True)
        assert r.status_code == 200
        row = query_one("SELECT status FROM corrections WHERE id=:id", id=corr_id)
        assert row["status"] == "validee"

    def test_rejeter_correction(self, client):
        uid_admin = _create_admin(client)
        oid = _create_offer()
        execute(
            """
            INSERT INTO corrections
                (kind, offer_id, action, corrected_by, status)
            VALUES ('pertinence', :oid, 'non_pertinent', :uid, 'en_attente')
            """,
            oid=oid, uid=uid_admin,
        )
        corr_id = query_one(
            "SELECT id FROM corrections WHERE offer_id=:oid AND corrected_by=:uid",
            oid=oid, uid=uid_admin,
        )["id"]
        r = client.post(f"/admin/corrections/{corr_id}/rejeter", follow_redirects=True)
        assert r.status_code == 200
        row = query_one("SELECT status FROM corrections WHERE id=:id", id=corr_id)
        assert row["status"] == "rejetee"

    def test_page_corriger_offre(self, client):
        _create_admin(client)
        oid = _create_offer()
        r = client.get(f"/admin/offres/{oid}/corriger")
        assert r.status_code == 200
        assert "Offre Corrections" in r.data.decode()
        assert "Compétences actuelles" in r.data.decode()
