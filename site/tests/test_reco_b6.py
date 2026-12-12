"""Tests B6 — Page des recommandations."""
import json
import pytest
from werkzeug.security import generate_password_hash
from app.db import execute, query_one

EMAIL = "reco_b6@exemple.com"


def _cleanup():
    execute("DELETE FROM users WHERE email = :e", e=EMAIL)
    execute("DELETE FROM job_offers WHERE external_id = 'TEST_B6'")


def _create_and_login(client):
    _cleanup()
    execute(
        "INSERT INTO users (email, password_hash, role, email_verified, is_active) "
        "VALUES (:e, :h, 'candidat', 1, 1)",
        e=EMAIL, h=generate_password_hash("mdp1234"),
    )
    client.post("/auth/connexion",
                data={"email": EMAIL, "password": "mdp1234", "remember_me": False},
                follow_redirects=True)
    uid = query_one("SELECT id FROM users WHERE email = :e", e=EMAIL)["id"]
    execute(
        "INSERT IGNORE INTO candidate_profiles (user_id, target_type, visibility) "
        "VALUES (:uid, 'stage', 'prive')", uid=uid,
    )
    pid = query_one("SELECT id FROM candidate_profiles WHERE user_id = :uid", uid=uid)["id"]
    return uid, pid


def _create_offer_and_reco(pid):
    execute(
        """
        INSERT IGNORE INTO job_offers
            (source, external_id, title, description, contract, status, listed_at)
        VALUES ('test', 'TEST_B6', 'Offre Reco B6', 'Desc', 'stage', 'publiee', NOW())
        """
    )
    oid = query_one("SELECT id FROM job_offers WHERE external_id = 'TEST_B6'")["id"]
    expl = json.dumps({
        # Clés écrites par le moteur A (commit a52938c) : common_skills / missing_skills
        "common_skills": ["Python", "SQL"],
        "missing_skills": ["Docker"],
    })
    execute(
        """
        INSERT IGNORE INTO recommendations
            (profile_id, offer_id, rank_pos, score, explanation, engine_version)
        VALUES (:pid, :oid, 1, 0.82, :expl, 'test-v0')
        """,
        pid=pid, oid=oid, expl=expl,
    )
    return oid


def setup_function():
    _cleanup()


def teardown_function():
    _cleanup()


class TestRecommandations:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_non_connecte_redirige(self, client):
        r = client.get("/recommandations/", follow_redirects=False)
        assert r.status_code == 302
        assert "/auth/connexion" in r.location

    def test_page_vide_sans_recos(self, client):
        _create_and_login(client)
        r = client.get("/recommandations/")
        assert r.status_code == 200
        assert "en cours de calcul" in r.data.decode()

    def test_affiche_recommandation(self, client):
        uid, pid = _create_and_login(client)
        _create_offer_and_reco(pid)
        r = client.get("/recommandations/")
        assert r.status_code == 200
        assert "Offre Reco B6" in r.data.decode()
        assert "82%" in r.data.decode()

    def test_affiche_explication(self, client):
        uid, pid = _create_and_login(client)
        _create_offer_and_reco(pid)
        r = client.get("/recommandations/")
        assert "Python" in r.data.decode()
        assert "Docker" in r.data.decode()

    def test_voir_enregistre_feedback(self, client):
        uid, pid = _create_and_login(client)
        oid = _create_offer_and_reco(pid)
        client.get(f"/recommandations/{oid}/voir", follow_redirects=False)
        row = query_one(
            "SELECT id FROM feedback_events WHERE profile_id=:pid AND offer_id=:oid AND event_type='vue'",
            pid=pid, oid=oid,
        )
        assert row is not None

    def test_rejet_masque_offre(self, client):
        uid, pid = _create_and_login(client)
        oid = _create_offer_and_reco(pid)
        r = client.post(f"/recommandations/{oid}/rejeter", follow_redirects=True)
        assert r.status_code == 200
        row = query_one(
            "SELECT id FROM feedback_events WHERE profile_id=:pid AND offer_id=:oid AND event_type='rejet'",
            pid=pid, oid=oid,
        )
        assert row is not None
        # L'offre rejetée n'apparaît plus dans la liste
        r = client.get("/recommandations/")
        assert "Offre Reco B6" not in r.data.decode()
        # Le rejet déclenche un recalcul du profil (demande Adama A12)
        row = query_one(
            "SELECT needs_recompute FROM candidate_profiles WHERE id = :pid",
            pid=pid,
        )
        assert row is not None and row["needs_recompute"] == 1

    def test_impressions_enregistrees(self, client):
        uid, pid = _create_and_login(client)
        oid = _create_offer_and_reco(pid)
        client.get("/recommandations/")
        row = query_one(
            "SELECT position_shown FROM feedback_events "
            "WHERE profile_id=:pid AND offer_id=:oid AND event_type='impression'",
            pid=pid, oid=oid,
        )
        assert row is not None and row["position_shown"] == 1

    def test_pertinent_enregistre_correction(self, client):
        uid, pid = _create_and_login(client)
        oid = _create_offer_and_reco(pid)
        r = client.post(f"/recommandations/{oid}/pertinent", follow_redirects=True)
        assert r.status_code == 200
        row = query_one(
            "SELECT id FROM corrections "
            "WHERE offer_id=:oid AND profile_id=:pid AND action='pertinent'",
            oid=oid, pid=pid,
        )
        assert row is not None

    def test_rejet_enregistre_correction(self, client):
        uid, pid = _create_and_login(client)
        oid = _create_offer_and_reco(pid)
        client.post(f"/recommandations/{oid}/rejeter", follow_redirects=True)
        row = query_one(
            "SELECT id FROM corrections "
            "WHERE offer_id=:oid AND profile_id=:pid AND action='non_pertinent'",
            oid=oid, pid=pid,
        )
        assert row is not None
