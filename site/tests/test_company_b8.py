"""Tests B8 — Espace entreprise."""
import pytest
from werkzeug.security import generate_password_hash
from app.db import execute, query_one

EMAIL_ENT = "company_b8@exemple.com"
EMAIL_OTHER = "other_b8@exemple.com"


def _cleanup():
    execute("DELETE FROM users WHERE email IN (:e1, :e2)", e1=EMAIL_ENT, e2=EMAIL_OTHER)
    execute("DELETE FROM job_offers WHERE external_id = 'TEST_B8'")


def _create_and_login(client, email=EMAIL_ENT):
    execute(
        "INSERT IGNORE INTO users (email, password_hash, role, email_verified, is_active) "
        "VALUES (:e, :h, 'entreprise', 1, 1)",
        e=email, h=generate_password_hash("mdp1234"),
    )
    client.post("/auth/connexion",
                data={"email": email, "password": "mdp1234", "remember_me": False},
                follow_redirects=True)
    uid = query_one("SELECT id FROM users WHERE email = :e", e=email)["id"]
    return uid


def _create_company(uid, name="TestCo B8"):
    execute(
        "INSERT IGNORE INTO companies (user_id, name) VALUES (:uid, :name)",
        uid=uid, name=name,
    )
    return query_one("SELECT id FROM companies WHERE user_id = :uid", uid=uid)["id"]


def _create_offer(cid, name="TestCo B8"):
    execute(
        """
        INSERT IGNORE INTO job_offers
            (source, external_id, company_id, company_name, title, description,
             contract, status, listed_at)
        VALUES ('plateforme', 'TEST_B8', :cid, :cname, 'Offre Test B8',
                'Description', 'stage', 'en_attente', NOW())
        """,
        cid=cid, cname=name,
    )
    return query_one("SELECT id FROM job_offers WHERE external_id = 'TEST_B8'")["id"]


def setup_function():
    _cleanup()


def teardown_function():
    _cleanup()


class TestAccesEspaceEntreprise:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_non_connecte_redirige(self, client):
        r = client.get("/entreprise/", follow_redirects=False)
        assert r.status_code == 302

    def test_entreprise_voit_dashboard(self, client):
        _create_and_login(client)
        r = client.get("/entreprise/")
        assert r.status_code == 200
        assert "Mon espace entreprise" in r.data.decode()

    def test_candidat_ne_peut_pas_acceder(self, client):
        execute(
            "INSERT IGNORE INTO users (email, password_hash, role, email_verified, is_active) "
            "VALUES (:e, :h, 'candidat', 1, 1)",
            e=EMAIL_OTHER, h=generate_password_hash("mdp1234"),
        )
        client.post("/auth/connexion",
                    data={"email": EMAIL_OTHER, "password": "mdp1234", "remember_me": False},
                    follow_redirects=True)
        r = client.get("/entreprise/", follow_redirects=False)
        assert r.status_code in (302, 403)


class TestProfilEntreprise:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_creer_profil(self, client):
        _create_and_login(client)
        r = client.post("/entreprise/profil", data={
            "name": "ACME Corp",
            "sector": "Informatique",
            "size_range": "11-50",
            "city": "Paris",
            "country": "France",
            "website": "",
            "description": "Une belle entreprise.",
        }, follow_redirects=True)
        assert r.status_code == 200
        assert "Profil enregistré" in r.data.decode()
        row = query_one("SELECT name FROM companies WHERE name = 'ACME Corp'")
        assert row is not None

    def test_profil_sans_nom_rejete(self, client):
        _create_and_login(client)
        r = client.post("/entreprise/profil", data={
            "name": "", "sector": "", "size_range": "",
            "city": "", "country": "", "website": "", "description": "",
        }, follow_redirects=True)
        assert r.status_code == 200
        assert "invalide" in r.data.decode()


class TestGestionOffres:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_creer_offre(self, client):
        uid = _create_and_login(client)
        _create_company(uid)
        r = client.post("/entreprise/offres/creer", data={
            "title": "Dev Python",
            "description": "Mission sympa",
            "contract": "stage",
            "city": "Lyon",
            "country": "France",
            "remote": "non",
            "deadline": "",
            "level_num": "",
        }, follow_redirects=True)
        assert r.status_code == 200
        assert "soumise" in r.data.decode()

    def test_fermer_offre(self, client):
        uid = _create_and_login(client)
        cid = _create_company(uid)
        offer_id = _create_offer(cid)
        r = client.post(f"/entreprise/offres/{offer_id}/fermer", follow_redirects=True)
        assert r.status_code == 200
        row = query_one("SELECT status FROM job_offers WHERE id = :id", id=offer_id)
        assert row["status"] == "fermee"

    def test_fermer_offre_autre_entreprise_interdit(self, client):
        uid = _create_and_login(client)
        cid = _create_company(uid)
        offer_id = _create_offer(cid)
        # deuxième entreprise
        execute(
            "INSERT IGNORE INTO users (email, password_hash, role, email_verified, is_active) "
            "VALUES (:e, :h, 'entreprise', 1, 1)",
            e=EMAIL_OTHER, h=generate_password_hash("mdp1234"),
        )
        client.get("/auth/deconnexion")
        client.post("/auth/connexion",
                    data={"email": EMAIL_OTHER, "password": "mdp1234", "remember_me": False},
                    follow_redirects=True)
        r = client.post(f"/entreprise/offres/{offer_id}/fermer")
        assert r.status_code in (403, 404)
