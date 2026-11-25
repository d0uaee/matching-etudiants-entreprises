"""Tests B2 : comptes, rôles et sécurité."""
import pytest
from unittest.mock import patch
from app.db import execute, query_one


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _register(client, email="test@exemple.com", password="motdepasse123", role="candidat"):
    return client.post(
        "/auth/inscription",
        data={
            "email": email,
            "role": role,
            "password": password,
            "password2": password,
        },
        follow_redirects=True,
    )


def _login(client, email="test@exemple.com", password="motdepasse123"):
    return client.post(
        "/auth/connexion",
        data={"email": email, "password": password, "remember_me": False},
        follow_redirects=True,
    )


def _cleanup(email):
    execute("DELETE FROM users WHERE email = :e", e=email.lower())


# ---------------------------------------------------------------------------
# Inscription
# ---------------------------------------------------------------------------

class TestInscription:
    EMAIL = "inscrit_b2@exemple.com"

    def setup_method(self):
        _cleanup(self.EMAIL)

    def teardown_method(self):
        _cleanup(self.EMAIL)

    def test_get_affiche_formulaire(self, client):
        r = client.get("/auth/inscription")
        assert r.status_code == 200
        assert "Créer un compte".encode() in r.data

    def test_inscription_candidat_ok(self, client):
        r = _register(client, self.EMAIL, role="candidat")
        assert r.status_code == 200
        assert "Compte créé".encode() in r.data
        row = query_one("SELECT * FROM users WHERE email = :e", e=self.EMAIL)
        assert row is not None
        assert row["role"] == "candidat"
        assert row["email_verified"] == 0

    def test_inscription_entreprise_ok(self, client):
        r = _register(client, self.EMAIL, role="entreprise")
        assert r.status_code == 200
        row = query_one("SELECT role FROM users WHERE email = :e", e=self.EMAIL)
        assert row["role"] == "entreprise"

    def test_mot_de_passe_trop_court(self, client):
        r = _register(client, self.EMAIL, password="court")
        assert r.status_code == 200
        assert "10 caractères".encode() in r.data
        assert query_one("SELECT id FROM users WHERE email = :e", e=self.EMAIL) is None

    def test_email_duplique(self, client):
        _register(client, self.EMAIL)
        r = _register(client, self.EMAIL)
        assert "déjà utilisée".encode() in r.data

    def test_role_admin_refuse(self, client):
        r = client.post(
            "/auth/inscription",
            data={
                "email": self.EMAIL,
                "role": "admin",
                "password": "motdepasse123",
                "password2": "motdepasse123",
            },
            follow_redirects=True,
        )
        assert query_one("SELECT id FROM users WHERE email = :e", e=self.EMAIL) is None


# ---------------------------------------------------------------------------
# Connexion
# ---------------------------------------------------------------------------

class TestConnexion:
    EMAIL = "connexion_b2@exemple.com"

    def setup_method(self):
        _cleanup(self.EMAIL)
        from werkzeug.security import generate_password_hash
        execute(
            "INSERT INTO users (email, password_hash, role, email_verified, is_active)"
            " VALUES (:e, :h, 'candidat', 1, 1)",
            e=self.EMAIL,
            h=generate_password_hash("motdepasse123"),
        )

    def teardown_method(self):
        _cleanup(self.EMAIL)

    def test_connexion_ok(self, client):
        r = _login(client, self.EMAIL)
        assert r.status_code == 200

    def test_mauvais_mot_de_passe(self, client):
        r = _login(client, self.EMAIL, password="mauvais")
        assert "incorrect".encode() in r.data

    def test_email_inconnu(self, client):
        r = _login(client, "inconnu@exemple.com")
        assert "incorrect".encode() in r.data

    def test_compte_inactif(self, client):
        execute("UPDATE users SET is_active = 0 WHERE email = :e", e=self.EMAIL)
        r = _login(client, self.EMAIL)
        assert "désactivé".encode() in r.data

    def test_next_valide(self, client):
        r = client.post(
            "/auth/connexion?next=/profil",
            data={"email": self.EMAIL, "password": "motdepasse123", "remember_me": False},
            follow_redirects=False,
        )
        assert r.status_code == 302
        assert r.location == "/profil"

    def test_next_invalide_ignore(self, client):
        r = client.post(
            "/auth/connexion?next=http://evil.com",
            data={"email": self.EMAIL, "password": "motdepasse123", "remember_me": False},
            follow_redirects=False,
        )
        assert r.status_code == 302
        assert "evil.com" not in r.location


# ---------------------------------------------------------------------------
# Vérification courriel
# ---------------------------------------------------------------------------

class TestVerificationCourriel:
    EMAIL = "verif_b2@exemple.com"

    def setup_method(self):
        _cleanup(self.EMAIL)
        from werkzeug.security import generate_password_hash
        execute(
            "INSERT INTO users (email, password_hash, role, email_verified, is_active)"
            " VALUES (:e, :h, 'candidat', 0, 1)",
            e=self.EMAIL,
            h=generate_password_hash("motdepasse123"),
        )

    def teardown_method(self):
        _cleanup(self.EMAIL)

    def test_lien_valide_verifie(self, client, app):
        with app.app_context():
            from app.security import generate_token
            token = generate_token(self.EMAIL, salt="verify-email")
        r = client.get(f"/auth/verifier/{token}", follow_redirects=True)
        assert "vérifiée".encode() in r.data or "Vérifiée".encode() in r.data or "Adresse".encode() in r.data
        row = query_one("SELECT email_verified FROM users WHERE email = :e", e=self.EMAIL)
        assert row["email_verified"] == 1

    def test_lien_invalide(self, client):
        r = client.get("/auth/verifier/jeton-bidon", follow_redirects=True)
        assert "invalide".encode() in r.data


# ---------------------------------------------------------------------------
# Réinitialisation mot de passe
# ---------------------------------------------------------------------------

class TestResetMotDePasse:
    EMAIL = "reset_b2@exemple.com"

    def setup_method(self):
        _cleanup(self.EMAIL)
        from werkzeug.security import generate_password_hash
        execute(
            "INSERT INTO users (email, password_hash, role, email_verified, is_active)"
            " VALUES (:e, :h, 'candidat', 1, 1)",
            e=self.EMAIL,
            h=generate_password_hash("ancien_mdp_123"),
        )

    def teardown_method(self):
        _cleanup(self.EMAIL)

    def test_demande_email_inconnu_meme_message(self, client):
        r = client.post(
            "/auth/reinitialiser",
            data={"email": "inconnu@exemple.com"},
            follow_redirects=True,
        )
        assert "enregistrée".encode() in r.data

    def test_demande_email_connu_meme_message(self, client):
        r = client.post(
            "/auth/reinitialiser",
            data={"email": self.EMAIL},
            follow_redirects=True,
        )
        assert "enregistrée".encode() in r.data

    def test_reset_jeton_valide(self, client, app):
        with app.app_context():
            from app.security import generate_token
            token = generate_token(self.EMAIL, salt="reset-password")
        r = client.post(
            f"/auth/reinitialiser/{token}",
            data={"password": "nouveau_mdp_456", "password2": "nouveau_mdp_456"},
            follow_redirects=True,
        )
        assert "mis à jour".encode() in r.data
        from werkzeug.security import check_password_hash
        row = query_one("SELECT password_hash FROM users WHERE email = :e", e=self.EMAIL)
        assert check_password_hash(row["password_hash"], "nouveau_mdp_456")

    def test_reset_jeton_invalide(self, client):
        r = client.get("/auth/reinitialiser/jeton-bidon", follow_redirects=True)
        assert "invalide".encode() in r.data


# ---------------------------------------------------------------------------
# Déconnexion
# ---------------------------------------------------------------------------

class TestDeconnexion:
    EMAIL = "deco_b2@exemple.com"

    def setup_method(self):
        _cleanup(self.EMAIL)
        from werkzeug.security import generate_password_hash
        execute(
            "INSERT INTO users (email, password_hash, role, email_verified, is_active)"
            " VALUES (:e, :h, 'candidat', 1, 1)",
            e=self.EMAIL,
            h=generate_password_hash("motdepasse123"),
        )

    def teardown_method(self):
        _cleanup(self.EMAIL)

    def test_deconnexion_redirige(self, client):
        _login(client, self.EMAIL)
        r = client.get("/auth/deconnexion", follow_redirects=True)
        assert r.status_code == 200
        assert "déconnecté".encode() in r.data
