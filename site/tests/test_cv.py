"""Tests B4 : dépôt de CV et suggestions."""
import io
import os
import pytest
from werkzeug.security import generate_password_hash
from app.db import execute, query_one, query_all


EMAIL = "cv_b4@exemple.com"
_PDF_BYTES = b"%PDF-1.4 tiny test file"
_FAKE_BYTES = b"PK\x03\x04not a pdf"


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
    uid = query_one("SELECT id FROM users WHERE email = :e", e=EMAIL)["id"]
    execute(
        "INSERT IGNORE INTO candidate_profiles (user_id, target_type, visibility) "
        "VALUES (:uid, 'stage', 'prive')",
        uid=uid,
    )
    pid = query_one("SELECT id FROM candidate_profiles WHERE user_id = :uid", uid=uid)["id"]
    return uid, pid


def setup_function():
    _cleanup()


def teardown_function():
    _cleanup()


# ---------------------------------------------------------------------------
# Accès
# ---------------------------------------------------------------------------

class TestAccesCv:
    def setup_method(self):
        _cleanup()

    def teardown_method(self):
        _cleanup()

    def test_non_connecte_redirige(self, client):
        r = client.get("/cv/", follow_redirects=False)
        assert r.status_code == 302
        assert "/auth/connexion" in r.location

    def test_candidat_voit_page(self, client):
        _create_user_and_login(client)
        r = client.get("/cv/")
        assert r.status_code == 200
        assert "Déposer un nouveau CV" in r.data.decode()


# ---------------------------------------------------------------------------
# Dépôt de CV
# ---------------------------------------------------------------------------

class TestDeposerCv:
    def setup_method(self):
        _cleanup()

    def teardown_method(self):
        _cleanup()
        # Nettoyer les fichiers déposés durant le test
        from app import create_app
        app = create_app("testing")
        folder = app.config["CV_UPLOAD_FOLDER"]
        if os.path.isdir(folder):
            for f in os.listdir(folder):
                if f.endswith(".pdf"):
                    try:
                        os.remove(os.path.join(folder, f))
                    except OSError:
                        pass

    def test_deposer_pdf_valide(self, client):
        uid, pid = _create_user_and_login(client)
        data = {
            "cv_file": (io.BytesIO(_PDF_BYTES), "mon_cv.pdf"),
        }
        r = client.post("/cv/deposer", data=data,
                        content_type="multipart/form-data", follow_redirects=True)
        assert r.status_code == 200
        assert "CV déposé avec succès" in r.data.decode()
        row = query_one("SELECT * FROM cv_files WHERE profile_id = :pid", pid=pid)
        assert row is not None
        assert row["original_name"] == "mon_cv.pdf"
        assert row["needs_extraction"] == 1

    def test_deposer_non_pdf_rejete(self, client):
        uid, pid = _create_user_and_login(client)
        data = {
            "cv_file": (io.BytesIO(_PDF_BYTES), "cv.txt"),
        }
        r = client.post("/cv/deposer", data=data,
                        content_type="multipart/form-data", follow_redirects=True)
        assert r.status_code == 200
        assert "PDF" in r.data.decode()
        assert query_one("SELECT id FROM cv_files WHERE profile_id = :pid", pid=pid) is None

    def test_deposer_magic_bytes_faux(self, client):
        uid, pid = _create_user_and_login(client)
        data = {
            "cv_file": (io.BytesIO(_FAKE_BYTES), "malveillant.pdf"),
        }
        r = client.post("/cv/deposer", data=data,
                        content_type="multipart/form-data", follow_redirects=True)
        assert r.status_code == 200
        assert "PDF valide" in r.data.decode()
        assert query_one("SELECT id FROM cv_files WHERE profile_id = :pid", pid=pid) is None

    def test_sans_fichier_rejete(self, client):
        _create_user_and_login(client)
        r = client.post("/cv/deposer", data={},
                        content_type="multipart/form-data", follow_redirects=True)
        assert r.status_code == 200


# ---------------------------------------------------------------------------
# Téléchargement et suppression
# ---------------------------------------------------------------------------

class TestTelechargerSupprimer:
    def setup_method(self):
        _cleanup()
        from app import create_app
        app = create_app("testing")
        self._folder = app.config["CV_UPLOAD_FOLDER"]
        os.makedirs(self._folder, exist_ok=True)

    def teardown_method(self):
        _cleanup()
        if os.path.isdir(self._folder):
            for f in os.listdir(self._folder):
                if f.endswith(".pdf"):
                    try:
                        os.remove(os.path.join(self._folder, f))
                    except OSError:
                        pass

    def _insert_cv(self, pid, stored_name="test_cv.pdf"):
        path = os.path.join(self._folder, stored_name)
        with open(path, "wb") as fh:
            fh.write(_PDF_BYTES)
        execute(
            "INSERT INTO cv_files (profile_id, stored_name, original_name, size_bytes) "
            "VALUES (:pid, :sn, :on, :sz)",
            pid=pid, sn=stored_name, on="original.pdf", sz=len(_PDF_BYTES),
        )
        return query_one("SELECT id FROM cv_files WHERE stored_name = :sn", sn=stored_name)["id"]

    def test_telecharger_son_cv(self, client):
        uid, pid = _create_user_and_login(client)
        self._insert_cv(pid)
        r = client.get("/cv/test_cv.pdf")
        assert r.status_code == 200
        assert r.data == _PDF_BYTES

    def test_telecharger_cv_autre_interdit(self, client):
        uid, pid = _create_user_and_login(client)
        execute(
            "INSERT INTO users (email, password_hash, role, email_verified, is_active) "
            "VALUES ('autre@ex.com', 'x', 'candidat', 1, 1)"
        )
        autre_id = query_one("SELECT id FROM users WHERE email = 'autre@ex.com'")["id"]
        execute(
            "INSERT INTO candidate_profiles (user_id, target_type, visibility) "
            "VALUES (:uid, 'stage', 'prive')", uid=autre_id
        )
        autre_pid = query_one(
            "SELECT id FROM candidate_profiles WHERE user_id = :uid", uid=autre_id
        )["id"]
        self._insert_cv(autre_pid, stored_name="autre_cv.pdf")
        r = client.get("/cv/autre_cv.pdf")
        assert r.status_code == 404
        execute("DELETE FROM users WHERE email = 'autre@ex.com'")

    def test_supprimer_cv(self, client):
        uid, pid = _create_user_and_login(client)
        cv_id = self._insert_cv(pid)
        r = client.post(f"/cv/{cv_id}/supprimer", follow_redirects=True)
        assert r.status_code == 200
        assert "CV supprimé" in r.data.decode()
        assert query_one("SELECT id FROM cv_files WHERE id = :id", id=cv_id) is None


# ---------------------------------------------------------------------------
# Suggestions
# ---------------------------------------------------------------------------

class TestSuggestions:
    def setup_method(self):
        _cleanup()

    def teardown_method(self):
        _cleanup()

    def _insert_skill(self):
        existing = query_one(
            "SELECT id FROM skills_ref WHERE label_fr = 'Python (test)'"
        )
        if existing:
            return existing["id"]
        execute(
            "INSERT INTO skills_ref (label_fr, origin) VALUES ('Python (test)', 'maison')"
        )
        return query_one(
            "SELECT id FROM skills_ref WHERE label_fr = 'Python (test)'"
        )["id"]

    def _insert_cv_and_suggestion(self, pid, skill_id):
        execute(
            "INSERT INTO cv_files (profile_id, stored_name, original_name, size_bytes) "
            "VALUES (:pid, 'sug_test.pdf', 'cv.pdf', 100)",
            pid=pid,
        )
        cv_id = query_one(
            "SELECT id FROM cv_files WHERE stored_name = 'sug_test.pdf'"
        )["id"]
        execute(
            "INSERT INTO cv_suggestions (cv_file_id, profile_id, skill_id, confidence) "
            "VALUES (:cid, :pid, :sid, 0.9)",
            cid=cv_id, pid=pid, sid=skill_id,
        )
        return query_one(
            "SELECT id FROM cv_suggestions WHERE cv_file_id = :cid", cid=cv_id
        )["id"]

    def test_suggestions_visibles(self, client):
        uid, pid = _create_user_and_login(client)
        skill_id = self._insert_skill()
        self._insert_cv_and_suggestion(pid, skill_id)
        r = client.get("/cv/")
        assert r.status_code == 200
        assert "Python (test)" in r.data.decode()

    def test_accepter_suggestion(self, client):
        uid, pid = _create_user_and_login(client)
        skill_id = self._insert_skill()
        sug_id = self._insert_cv_and_suggestion(pid, skill_id)
        r = client.post(f"/cv/suggestion/{sug_id}/acceptee", follow_redirects=True)
        assert r.status_code == 200
        row = query_one("SELECT decision FROM cv_suggestions WHERE id = :id", id=sug_id)
        assert row["decision"] == "acceptee"
        ps = query_one(
            "SELECT origin FROM profile_skills WHERE profile_id = :pid AND skill_id = :sid",
            pid=pid, sid=skill_id,
        )
        assert ps is not None
        assert ps["origin"] == "cv"

    def test_refuser_suggestion(self, client):
        uid, pid = _create_user_and_login(client)
        skill_id = self._insert_skill()
        sug_id = self._insert_cv_and_suggestion(pid, skill_id)
        r = client.post(f"/cv/suggestion/{sug_id}/refusee", follow_redirects=True)
        assert r.status_code == 200
        row = query_one("SELECT decision FROM cv_suggestions WHERE id = :id", id=sug_id)
        assert row["decision"] == "refusee"
        assert query_one(
            "SELECT profile_id FROM profile_skills WHERE profile_id = :pid AND skill_id = :sid",
            pid=pid, sid=skill_id,
        ) is None

    def test_decision_invalide(self, client):
        uid, pid = _create_user_and_login(client)
        r = client.post("/cv/suggestion/999/invalide")
        assert r.status_code == 400
