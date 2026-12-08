"""Tests candidatures — côté candidat et côté entreprise."""
import pytest
from werkzeug.security import generate_password_hash
from app.db import execute, query_one

EMAIL_CAND = "cand_ctest@exemple.com"
EMAIL_ENT  = "ent_ctest@exemple.com"
EMAIL_OTHER = "other_ctest@exemple.com"
EXT_ID = "TEST_CAND_OFFER"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _cleanup():
    for email in (EMAIL_CAND, EMAIL_ENT, EMAIL_OTHER):
        user = query_one("SELECT id FROM users WHERE email = :e", e=email)
        if user:
            execute("DELETE FROM users WHERE id = :uid", uid=user["id"])
    execute("DELETE FROM job_offers WHERE external_id = :eid", eid=EXT_ID)


def _create_user(email, role):
    execute(
        "INSERT IGNORE INTO users (email, password_hash, role, email_verified, is_active) "
        "VALUES (:e, :h, :r, 1, 1)",
        e=email, h=generate_password_hash("mdp1234"), r=role,
    )
    return query_one("SELECT id FROM users WHERE email = :e", e=email)["id"]


def _login(client, email):
    client.post("/auth/connexion",
                data={"email": email, "password": "mdp1234", "remember_me": False},
                follow_redirects=True)


def _create_company(uid):
    execute("INSERT IGNORE INTO companies (user_id, name) VALUES (:uid, 'TestCo Cand')", uid=uid)
    return query_one("SELECT id FROM companies WHERE user_id = :uid", uid=uid)["id"]


def _create_offer_publiee(cid):
    execute(
        """
        INSERT IGNORE INTO job_offers
            (source, external_id, company_id, company_name,
             title, description, contract, status, listed_at)
        VALUES ('plateforme', :eid, :cid, 'TestCo Cand',
                'Offre Test Candidatures', 'Description test',
                'stage', 'publiee', NOW())
        """,
        eid=EXT_ID, cid=cid,
    )
    return query_one("SELECT id FROM job_offers WHERE external_id = :eid", eid=EXT_ID)["id"]


def _create_profile(uid):
    execute(
        "INSERT IGNORE INTO candidate_profiles (user_id, full_name, target_type, visibility) "
        "VALUES (:uid, 'Test Candidat', 'stage', 'visible')",
        uid=uid,
    )
    return query_one("SELECT id FROM candidate_profiles WHERE user_id = :uid", uid=uid)["id"]


def setup_function():
    _cleanup()


def teardown_function():
    _cleanup()


# ---------------------------------------------------------------------------
# Côté candidat — postuler
# ---------------------------------------------------------------------------

class TestPostuler:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_postuler_success(self, client):
        uid_ent = _create_user(EMAIL_ENT, "entreprise")
        cid = _create_company(uid_ent)
        offer_id = _create_offer_publiee(cid)
        uid_cand = _create_user(EMAIL_CAND, "candidat")
        _create_profile(uid_cand)
        _login(client, EMAIL_CAND)

        r = client.post(f"/offres/{offer_id}/postuler",
                        data={"message": "Je suis motivé !"},
                        follow_redirects=True)
        assert r.status_code == 200
        assert "Candidature envoy" in r.data.decode()
        row = query_one(
            "SELECT a.id FROM applications a "
            "JOIN candidate_profiles cp ON cp.id = a.profile_id "
            "WHERE cp.user_id = :uid AND a.offer_id = :oid",
            uid=uid_cand, oid=offer_id,
        )
        assert row is not None

    def test_postuler_deux_fois_refuse(self, client):
        uid_ent = _create_user(EMAIL_ENT, "entreprise")
        cid = _create_company(uid_ent)
        offer_id = _create_offer_publiee(cid)
        uid_cand = _create_user(EMAIL_CAND, "candidat")
        pid = _create_profile(uid_cand)
        _login(client, EMAIL_CAND)

        client.post(f"/offres/{offer_id}/postuler",
                    data={"message": "Première fois"},
                    follow_redirects=True)
        r = client.post(f"/offres/{offer_id}/postuler",
                        data={"message": "Deuxième tentative"},
                        follow_redirects=True)
        assert r.status_code == 200
        assert "déjà postulé" in r.data.decode()
        # Une seule ligne en base
        from app.db import query_all
        apps = query_all(
            "SELECT id FROM applications WHERE profile_id = :pid AND offer_id = :oid",
            pid=pid, oid=offer_id,
        )
        assert len(apps) == 1

    def test_postuler_sans_profil_redirige(self, client):
        uid_ent = _create_user(EMAIL_ENT, "entreprise")
        cid = _create_company(uid_ent)
        offer_id = _create_offer_publiee(cid)
        _create_user(EMAIL_CAND, "candidat")
        _login(client, EMAIL_CAND)

        r = client.post(f"/offres/{offer_id}/postuler",
                        data={"message": ""},
                        follow_redirects=True)
        # Redirige vers la page profil
        assert r.status_code == 200
        assert "profil" in r.data.decode().lower()

    def test_entreprise_ne_peut_pas_postuler(self, client):
        uid_ent = _create_user(EMAIL_ENT, "entreprise")
        cid = _create_company(uid_ent)
        offer_id = _create_offer_publiee(cid)
        _login(client, EMAIL_ENT)

        r = client.post(f"/offres/{offer_id}/postuler",
                        data={"message": ""},
                        follow_redirects=False)
        assert r.status_code in (302, 403)

    def test_non_connecte_redirige_vers_login(self, client):
        uid_ent = _create_user(EMAIL_ENT, "entreprise")
        cid = _create_company(uid_ent)
        offer_id = _create_offer_publiee(cid)

        r = client.post(f"/offres/{offer_id}/postuler",
                        data={"message": ""},
                        follow_redirects=False)
        assert r.status_code == 302
        assert "/auth" in r.headers["Location"]


# ---------------------------------------------------------------------------
# Côté candidat — mes candidatures
# ---------------------------------------------------------------------------

class TestMesCandidatures:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_page_accessible_candidat(self, client):
        _create_user(EMAIL_CAND, "candidat")
        _login(client, EMAIL_CAND)
        r = client.get("/offres/mes-candidatures")
        assert r.status_code == 200
        assert "Mes candidatures" in r.data.decode()

    def test_page_inaccessible_entreprise(self, client):
        _create_user(EMAIL_ENT, "entreprise")
        _login(client, EMAIL_ENT)
        r = client.get("/offres/mes-candidatures", follow_redirects=False)
        assert r.status_code in (302, 403)

    def test_candidature_apparait_dans_liste(self, client):
        uid_ent = _create_user(EMAIL_ENT, "entreprise")
        cid = _create_company(uid_ent)
        offer_id = _create_offer_publiee(cid)
        uid_cand = _create_user(EMAIL_CAND, "candidat")
        _create_profile(uid_cand)
        _login(client, EMAIL_CAND)

        client.post(f"/offres/{offer_id}/postuler",
                    data={"message": "Bonjour"},
                    follow_redirects=True)

        r = client.get("/offres/mes-candidatures")
        assert r.status_code == 200
        assert "Offre Test Candidatures" in r.data.decode()


# ---------------------------------------------------------------------------
# Côté entreprise — vue candidatures + changement statut
# ---------------------------------------------------------------------------

class TestCandidaturesEntreprise:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def _setup_candidature(self, client):
        """Crée entreprise + offre + candidat + candidature, retourne (offer_id, app_id)."""
        uid_ent = _create_user(EMAIL_ENT, "entreprise")
        cid = _create_company(uid_ent)
        offer_id = _create_offer_publiee(cid)

        uid_cand = _create_user(EMAIL_CAND, "candidat")
        pid = _create_profile(uid_cand)
        execute(
            "INSERT INTO applications (profile_id, offer_id, message) "
            "VALUES (:pid, :oid, 'Test message')",
            pid=pid, oid=offer_id,
        )
        app = query_one(
            "SELECT id FROM applications WHERE profile_id = :pid AND offer_id = :oid",
            pid=pid, oid=offer_id,
        )
        return offer_id, app["id"], uid_ent, pid

    def test_entreprise_voit_ses_candidatures(self, client):
        offer_id, _, uid_ent, _ = self._setup_candidature(client)
        _login(client, EMAIL_ENT)
        r = client.get(f"/entreprise/offres/{offer_id}/candidatures")
        assert r.status_code == 200
        assert "Test Candidat" in r.data.decode()

    def test_auto_marquage_vue(self, client):
        offer_id, app_id, uid_ent, _ = self._setup_candidature(client)
        _login(client, EMAIL_ENT)
        client.get(f"/entreprise/offres/{offer_id}/candidatures")
        row = query_one("SELECT status FROM applications WHERE id = :id", id=app_id)
        assert row["status"] == "vue"

    def test_maj_statut_entretien(self, client):
        offer_id, app_id, uid_ent, _ = self._setup_candidature(client)
        _login(client, EMAIL_ENT)
        r = client.post(f"/entreprise/candidatures/{app_id}/statut",
                        data={"status": "entretien"},
                        follow_redirects=True)
        assert r.status_code == 200
        row = query_one("SELECT status FROM applications WHERE id = :id", id=app_id)
        assert row["status"] == "entretien"

    def test_maj_statut_refusee(self, client):
        offer_id, app_id, uid_ent, _ = self._setup_candidature(client)
        _login(client, EMAIL_ENT)
        r = client.post(f"/entreprise/candidatures/{app_id}/statut",
                        data={"status": "refusee"},
                        follow_redirects=True)
        assert r.status_code == 200
        row = query_one("SELECT status FROM applications WHERE id = :id", id=app_id)
        assert row["status"] == "refusee"

    def test_statut_invalide_rejete(self, client):
        offer_id, app_id, uid_ent, _ = self._setup_candidature(client)
        _login(client, EMAIL_ENT)
        r = client.post(f"/entreprise/candidatures/{app_id}/statut",
                        data={"status": "hacked"},
                        follow_redirects=False)
        assert r.status_code == 400

    def test_autre_entreprise_ne_peut_pas_changer_statut(self, client):
        offer_id, app_id, _, _ = self._setup_candidature(client)
        # Deuxième entreprise
        _create_user(EMAIL_OTHER, "entreprise")
        _login(client, EMAIL_OTHER)
        r = client.post(f"/entreprise/candidatures/{app_id}/statut",
                        data={"status": "refusee"},
                        follow_redirects=False)
        assert r.status_code in (403, 404)


# ---------------------------------------------------------------------------
# Côté entreprise — vue profil candidat
# ---------------------------------------------------------------------------

class TestProfilCandidatEntreprise:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_entreprise_voit_profil_candidat_ayant_postule(self, client):
        uid_ent = _create_user(EMAIL_ENT, "entreprise")
        cid = _create_company(uid_ent)
        offer_id = _create_offer_publiee(cid)
        uid_cand = _create_user(EMAIL_CAND, "candidat")
        pid = _create_profile(uid_cand)
        execute(
            "INSERT INTO applications (profile_id, offer_id) VALUES (:pid, :oid)",
            pid=pid, oid=offer_id,
        )
        _login(client, EMAIL_ENT)
        r = client.get(f"/entreprise/candidat/{pid}")
        assert r.status_code == 200
        assert "Test Candidat" in r.data.decode()

    # Règle d'accès (docs/decisions.md, 2026-12-08) : une entreprise voit un profil
    # s'il est « visible » OU si le candidat a postulé à l'une de ses offres.

    def test_entreprise_sans_candidature_ne_voit_pas_profil_prive(self, client):
        uid_ent = _create_user(EMAIL_ENT, "entreprise")
        _create_company(uid_ent)
        # Candidat au profil privé, sans candidature vers cette entreprise
        uid_cand = _create_user(EMAIL_CAND, "candidat")
        pid = _create_profile(uid_cand)
        execute("UPDATE candidate_profiles SET visibility = 'prive' WHERE id = :pid", pid=pid)
        _login(client, EMAIL_ENT)
        r = client.get(f"/entreprise/candidat/{pid}")
        assert r.status_code == 403

    def test_entreprise_voit_profil_visible_sans_candidature(self, client):
        uid_ent = _create_user(EMAIL_ENT, "entreprise")
        _create_company(uid_ent)
        uid_cand = _create_user(EMAIL_CAND, "candidat")
        pid = _create_profile(uid_cand)          # créé « visible »
        _login(client, EMAIL_ENT)
        r = client.get(f"/entreprise/candidat/{pid}")
        assert r.status_code == 200
        assert "Test Candidat" in r.data.decode()
