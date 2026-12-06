"""Tests B5 — Alertes email."""
import pytest
from werkzeug.security import generate_password_hash
from app.db import execute, query_one, query_all

EMAIL = "alerts_b5@exemple.com"


def _cleanup():
    execute("DELETE FROM users WHERE email = :e", e=EMAIL)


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


def setup_function():
    _cleanup()


def teardown_function():
    _cleanup()


class TestAccesAlertes:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_non_connecte_redirige(self, client):
        r = client.get("/alertes/", follow_redirects=False)
        assert r.status_code == 302
        assert "/auth/connexion" in r.location

    def test_candidat_voit_page(self, client):
        _create_and_login(client)
        r = client.get("/alertes/")
        assert r.status_code == 200
        assert "Créer une alerte" in r.data.decode()


class TestCrudAlertes:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_creer_alerte(self, client):
        uid, pid = _create_and_login(client)
        r = client.post("/alertes/creer", data={
            "name": "Stage Python",
            "keywords": "Python",
            "contract": "stage",
            "city": "Paris",
            "country": "",
            "frequency": "quotidienne",
        }, follow_redirects=True)
        assert r.status_code == 200
        assert "Alerte créée" in r.data.decode()
        row = query_one("SELECT * FROM alerts WHERE profile_id = :pid", pid=pid)
        assert row is not None
        assert row["name"] == "Stage Python"
        assert row["keywords"] == "Python"

    def test_creer_sans_nom_rejete(self, client):
        _create_and_login(client)
        r = client.post("/alertes/creer", data={
            "name": "",
            "keywords": "Python",
            "contract": "",
            "city": "",
            "country": "",
            "frequency": "quotidienne",
        }, follow_redirects=True)
        assert r.status_code == 200

    def test_supprimer_alerte(self, client):
        uid, pid = _create_and_login(client)
        execute(
            "INSERT INTO alerts (profile_id, name, frequency) VALUES (:pid, 'Test', 'quotidienne')",
            pid=pid,
        )
        alert_id = query_one("SELECT id FROM alerts WHERE profile_id = :pid", pid=pid)["id"]
        r = client.post(f"/alertes/{alert_id}/supprimer", follow_redirects=True)
        assert r.status_code == 200
        assert "Alerte supprimée" in r.data.decode()
        assert query_one("SELECT id FROM alerts WHERE id = :id", id=alert_id) is None

    def test_toggle_alerte(self, client):
        uid, pid = _create_and_login(client)
        execute(
            "INSERT INTO alerts (profile_id, name, frequency, active) VALUES (:pid, 'Toggle', 'quotidienne', 1)",
            pid=pid,
        )
        alert_id = query_one("SELECT id FROM alerts WHERE profile_id = :pid", pid=pid)["id"]
        client.post(f"/alertes/{alert_id}/toggle")
        row = query_one("SELECT active FROM alerts WHERE id = :id", id=alert_id)
        assert row["active"] == 0

    def test_supprimer_alerte_autre_interdit(self, client):
        uid, pid = _create_and_login(client)
        execute(
            "INSERT INTO users (email, password_hash, role, email_verified, is_active) "
            "VALUES ('autre_b5@ex.com', 'x', 'candidat', 1, 1)"
        )
        autre_uid = query_one("SELECT id FROM users WHERE email = 'autre_b5@ex.com'")["id"]
        execute(
            "INSERT INTO candidate_profiles (user_id, target_type, visibility) "
            "VALUES (:uid, 'stage', 'prive')", uid=autre_uid,
        )
        autre_pid = query_one("SELECT id FROM candidate_profiles WHERE user_id = :uid", uid=autre_uid)["id"]
        execute(
            "INSERT INTO alerts (profile_id, name, frequency) VALUES (:pid, 'Autre', 'quotidienne')",
            pid=autre_pid,
        )
        alert_id = query_one("SELECT id FROM alerts WHERE profile_id = :pid", pid=autre_pid)["id"]
        r = client.post(f"/alertes/{alert_id}/supprimer")
        assert r.status_code == 404
        execute("DELETE FROM users WHERE email = 'autre_b5@ex.com'")
