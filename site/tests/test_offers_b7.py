"""Tests B7 — Liste et détail des offres, candidature."""
import pytest
from werkzeug.security import generate_password_hash
from app.db import execute, query_one

EMAIL = "offers_b7@exemple.com"
OFFER_ID = None  # défini dans setup


def _cleanup():
    execute("DELETE FROM users WHERE email = :e", e=EMAIL)
    execute("DELETE FROM job_offers WHERE external_id = 'TEST_B7'")


def _create_offer():
    execute(
        """
        INSERT IGNORE INTO job_offers
            (source, external_id, title, description, contract, city, status, listed_at)
        VALUES ('test', 'TEST_B7', 'Développeur Test B7',
                'Description test B7', 'stage', 'Paris', 'publiee', NOW())
        """
    )
    row = query_one("SELECT id FROM job_offers WHERE external_id = 'TEST_B7'")
    return row["id"]


def _create_and_login(client):
    execute("DELETE FROM users WHERE email = :e", e=EMAIL)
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


class TestListeOffres:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_liste_accessible_sans_connexion(self, client):
        r = client.get("/offres/")
        assert r.status_code == 200
        assert "Offres d'emploi" in r.data.decode()

    def test_liste_affiche_offre_publiee(self, client):
        _create_offer()
        r = client.get("/offres/")
        assert r.status_code == 200
        assert "Développeur Test B7" in r.data.decode()

    def test_filtre_contrat(self, client):
        _create_offer()
        r = client.get("/offres/?contract=CDI")
        assert r.status_code == 200
        assert "Développeur Test B7" not in r.data.decode()

    def test_filtre_mot_cle(self, client):
        _create_offer()
        r = client.get("/offres/?q=B7")
        assert r.status_code == 200
        assert "Développeur Test B7" in r.data.decode()


class TestDetailOffre:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_detail_accessible(self, client):
        offer_id = _create_offer()
        r = client.get(f"/offres/{offer_id}")
        assert r.status_code == 200
        assert "Développeur Test B7" in r.data.decode()

    def test_detail_introuvable(self, client):
        r = client.get("/offres/9999999")
        assert r.status_code == 404

    def test_detail_bouton_connexion_si_non_connecte(self, client):
        offer_id = _create_offer()
        r = client.get(f"/offres/{offer_id}")
        assert "Se connecter" in r.data.decode()

    def test_detail_formulaire_candidature_si_connecte(self, client):
        offer_id = _create_offer()
        _create_and_login(client)
        r = client.get(f"/offres/{offer_id}")
        assert "Envoyer ma candidature" in r.data.decode()


class TestCandidature:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_postuler_cree_candidature(self, client):
        offer_id = _create_offer()
        uid, pid = _create_and_login(client)
        r = client.post(f"/offres/{offer_id}/postuler",
                        data={"message": "Je suis motivé !"},
                        follow_redirects=True)
        assert r.status_code == 200
        assert "Candidature envoyée" in r.data.decode()
        row = query_one("SELECT id FROM applications WHERE profile_id = :pid AND offer_id = :oid",
                        pid=pid, oid=offer_id)
        assert row is not None

    def test_postuler_deux_fois_interdit(self, client):
        offer_id = _create_offer()
        uid, pid = _create_and_login(client)
        client.post(f"/offres/{offer_id}/postuler", data={"message": "1er"}, follow_redirects=True)
        r = client.post(f"/offres/{offer_id}/postuler", data={"message": "2ème"}, follow_redirects=True)
        assert r.status_code == 200
        assert "déjà postulé" in r.data.decode()

    def test_postuler_non_connecte_redirige(self, client):
        offer_id = _create_offer()
        r = client.post(f"/offres/{offer_id}/postuler",
                        data={"message": "test"},
                        follow_redirects=False)
        assert r.status_code == 302
