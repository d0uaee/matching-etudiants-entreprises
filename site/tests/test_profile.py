"""Tests B3 : profil candidat et vie privée."""
import json
import pytest
from werkzeug.security import generate_password_hash
from app.db import execute, query_one, query_all


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

EMAIL = "profil_b3@exemple.com"


def _cleanup():
    execute("DELETE FROM users WHERE email = :e", e=EMAIL)


def _create_user_and_login(client):
    _cleanup()
    execute(
        "INSERT INTO users (email, password_hash, role, email_verified, is_active) "
        "VALUES (:e, :h, 'candidat', 1, 1)",
        e=EMAIL,
        h=generate_password_hash("motdepasse123"),
    )
    client.post(
        "/auth/connexion",
        data={"email": EMAIL, "password": "motdepasse123", "remember_me": False},
        follow_redirects=True,
    )
    return query_one("SELECT id FROM users WHERE email = :e", e=EMAIL)["id"]


def setup_function():
    _cleanup()


def teardown_function():
    _cleanup()


# ---------------------------------------------------------------------------
# Accès et création automatique du profil
# ---------------------------------------------------------------------------

class TestAccesProfil:
    def setup_method(self):
        _cleanup()

    def teardown_method(self):
        _cleanup()

    def test_non_connecte_redirige(self, client):
        r = client.get("/profil/", follow_redirects=False)
        assert r.status_code == 302
        assert "/auth/connexion" in r.location

    def test_profil_cree_automatiquement(self, client):
        uid = _create_user_and_login(client)
        r = client.get("/profil/")
        assert r.status_code == 200
        row = query_one("SELECT id FROM candidate_profiles WHERE user_id = :uid", uid=uid)
        assert row is not None

    def test_page_edition_accessible(self, client):
        _create_user_and_login(client)
        r = client.get("/profil/editer")
        assert r.status_code == 200
        assert "Modifier mon profil".encode() in r.data


# ---------------------------------------------------------------------------
# Enregistrement du profil
# ---------------------------------------------------------------------------

class TestEnregistrementProfil:
    def setup_method(self):
        _cleanup()

    def teardown_method(self):
        _cleanup()

    def _post_profile(self, client, extra=None):
        data = {
            "full_name": "Fatima Zahra",
            "summary": "Étudiante en génie informatique.",
            "target_type": "stage",
            "level_num": "0",
            "country": "Maroc",
            "city": "Meknès",
            "radius_km": "50",
            "remote_pref": "hybride",
            "visibility": "prive",
            "skills_json": json.dumps([]),
            "languages_json": json.dumps([
                {"lang_code": "fr", "level_cecrl": 5},
                {"lang_code": "en", "level_cecrl": 4},
            ]),
            "experiences_json": json.dumps([]),
            "occupations_json": json.dumps([]),
        }
        if extra:
            data.update(extra)
        return client.post("/profil/editer", data=data, follow_redirects=True)

    def test_profil_enregistre(self, client):
        uid = _create_user_and_login(client)
        r = self._post_profile(client)
        assert r.status_code == 200
        assert "enregistré".encode() in r.data
        row = query_one(
            "SELECT full_name, city, needs_recompute, profile_version "
            "FROM candidate_profiles WHERE user_id = :uid",
            uid=uid,
        )
        assert row["full_name"] == "Fatima Zahra"
        assert row["city"] == "Meknès"

    def test_needs_recompute_et_version(self, client):
        uid = _create_user_and_login(client)
        # Version initiale
        before = query_one(
            "SELECT profile_version FROM candidate_profiles WHERE user_id = :uid", uid=uid
        )
        v0 = before["profile_version"] if before else 1
        self._post_profile(client)
        after = query_one(
            "SELECT profile_version, needs_recompute FROM candidate_profiles WHERE user_id = :uid",
            uid=uid,
        )
        assert after["needs_recompute"] == 1
        assert after["profile_version"] == v0 + 1

    def test_profil_se_rouvre_identique(self, client):
        uid = _create_user_and_login(client)
        self._post_profile(client)
        r = client.get("/profil/editer")
        assert "Meknès".encode() in r.data
        assert "Fatima Zahra".encode() in r.data

    def test_langues_enregistrees(self, client):
        uid = _create_user_and_login(client)
        self._post_profile(client)
        pid = query_one(
            "SELECT id FROM candidate_profiles WHERE user_id = :uid", uid=uid
        )["id"]
        langs = query_all(
            "SELECT lang_code FROM profile_languages WHERE profile_id = :pid", pid=pid
        )
        codes = {r["lang_code"] for r in langs}
        assert "fr" in codes
        assert "en" in codes

    def test_visibilite_visible_avec_consentement(self, client):
        uid = _create_user_and_login(client)
        self._post_profile(client, {"visibility": "visible", "consent": "y"})
        row = query_one(
            "SELECT visibility, consent_at FROM candidate_profiles WHERE user_id = :uid",
            uid=uid,
        )
        assert row["visibility"] == "visible"
        assert row["consent_at"] is not None

    def test_visibilite_prive_sans_consentement(self, client):
        uid = _create_user_and_login(client)
        self._post_profile(client, {"visibility": "prive"})
        row = query_one(
            "SELECT consent_at FROM candidate_profiles WHERE user_id = :uid", uid=uid
        )
        assert row["consent_at"] is None


# ---------------------------------------------------------------------------
# API autocomplétion compétences
# ---------------------------------------------------------------------------

class TestApiSkills:
    def setup_method(self):
        _cleanup()

    def teardown_method(self):
        _cleanup()

    def test_query_trop_courte(self, client):
        _create_user_and_login(client)
        r = client.get("/profil/api/skills?q=a")
        assert r.status_code == 200
        assert r.get_json() == []

    def test_retourne_json(self, client):
        _create_user_and_login(client)
        r = client.get("/profil/api/skills?q=py")
        assert r.status_code == 200
        data = r.get_json()
        assert isinstance(data, list)
        for item in data:
            assert "id" in item and "label" in item


# ---------------------------------------------------------------------------
# Export JSON
# ---------------------------------------------------------------------------

class TestExportDonnees:
    def setup_method(self):
        _cleanup()

    def teardown_method(self):
        _cleanup()

    def test_export_contient_email(self, client):
        _create_user_and_login(client)
        r = client.get("/profil/mes-donnees/export")
        assert r.status_code == 200
        data = r.get_json()
        assert data["compte"]["email"] == EMAIL

    def test_export_complet_apres_enregistrement(self, client):
        uid = _create_user_and_login(client)
        client.post("/profil/editer", data={
            "full_name": "Test Export",
            "target_type": "stage",
            "remote_pref": "indifferent",
            "visibility": "prive",
            "skills_json": json.dumps([]),
            "languages_json": json.dumps([{"lang_code": "fr", "level_cecrl": 5}]),
            "experiences_json": json.dumps([]),
            "occupations_json": json.dumps([]),
        }, follow_redirects=True)
        r = client.get("/profil/mes-donnees/export")
        data = r.get_json()
        assert data["profil"]["nom"] == "Test Export"
        assert len(data["langues"]) == 1


# ---------------------------------------------------------------------------
# Suppression de compte
# ---------------------------------------------------------------------------

class TestSuppressionCompte:
    def setup_method(self):
        _cleanup()

    def teardown_method(self):
        _cleanup()

    def test_mauvais_mdp_refuse(self, client):
        _create_user_and_login(client)
        r = client.post("/profil/mes-donnees/supprimer",
                        data={"password": "mauvais"}, follow_redirects=True)
        assert "incorrect".encode() in r.data
        assert query_one("SELECT id FROM users WHERE email = :e", e=EMAIL) is not None

    def test_suppression_ok(self, client):
        _create_user_and_login(client)
        r = client.post("/profil/mes-donnees/supprimer",
                        data={"password": "motdepasse123"}, follow_redirects=True)
        assert r.status_code == 200
        assert query_one("SELECT id FROM users WHERE email = :e", e=EMAIL) is None
