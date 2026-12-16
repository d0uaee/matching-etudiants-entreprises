"""Tests de non-régression des pages refaites au lot 7 de la refonte UI.

Accueil, authentification, pages d'erreur, recherche de candidats (entreprise)
et pages d'administration. Le comportement métier est déjà couvert par
test_auth.py, test_company_b8.py et test_admin_b9.py : ici on vérifie que les
formulaires, champs et liens sont toujours présents dans la nouvelle présentation.
"""
from werkzeug.security import generate_password_hash
from app.db import execute, query_one

CAND = "ui_lot7_cand@exemple.com"
ENTR = "ui_lot7_entr@exemple.com"
ADMIN = "ui_lot7_admin@exemple.com"
MDP = "mdp1234567"


def _cleanup():
    execute("DELETE FROM users WHERE email IN (:a, :b, :c)", a=CAND, b=ENTR, c=ADMIN)


def _user(email, role):
    execute(
        "INSERT INTO users (email, password_hash, role, email_verified, is_active) "
        "VALUES (:e, :h, :r, 1, 1)",
        e=email, h=generate_password_hash(MDP), r=role,
    )
    return query_one("SELECT id FROM users WHERE email = :e", e=email)["id"]


def _login(client, email):
    client.post("/auth/connexion", data={"email": email, "password": MDP},
                follow_redirects=True)


def setup_function():
    _cleanup()


def teardown_function():
    _cleanup()


# --- Accueil -----------------------------------------------------------------

def test_accueil_chiffre_reel_et_liens(client):
    page = client.get("/").data.decode()
    n = query_one("SELECT COUNT(*) AS n FROM job_offers WHERE status = 'publiee'")["n"]
    assert "{:,}".format(n).replace(",", " ") in page   # nombre réel d'offres publiées
    assert 'href="/auth/inscription"' in page
    assert 'href="/offres/"' in page
    assert "None" not in page


def test_accueil_connecte_lien_vers_espace(client):
    _user(CAND, "candidat")
    _login(client, CAND)
    page = client.get("/").data.decode()
    assert "Accéder à mon espace" in page
    assert 'href="/tableau-de-bord"' in page


# --- Authentification --------------------------------------------------------

def test_connexion_garde_les_champs(client):
    page = client.get("/auth/connexion").data.decode()
    for name in ('name="email"', 'name="password"', 'name="remember_me"'):
        assert name in page
    assert 'autocomplete="current-password"' in page
    assert 'href="/auth/reinitialiser"' in page
    assert "data-password-toggle" in page


def test_inscription_role_en_cartes_radio(client):
    page = client.get("/auth/inscription").data.decode()
    assert page.count('name="role"') == 2
    assert 'value="candidat" checked' in page
    assert 'value="entreprise"' in page
    for name in ('name="email"', 'name="password"', 'name="password2"'):
        assert name in page


def test_inscription_erreurs_et_role_conserve(client):
    _user(CAND, "candidat")
    r = client.post("/auth/inscription", data={
        "email": CAND, "role": "entreprise", "password": "court", "password2": "autre",
    })
    page = r.data.decode()
    assert "déjà utilisée" in page and "Se connecter ?" in page
    assert "Les mots de passe ne correspondent pas." in page
    assert 'value="entreprise" checked' in page       # le choix n'est pas perdu
    assert query_one("SELECT COUNT(*) AS n FROM users WHERE email = :e", e=CAND)["n"] == 1


# --- Pages d'erreur ----------------------------------------------------------

def test_404_avec_recherche_et_retour(client):
    r = client.get("/page-qui-n-existe-pas")
    page = r.data.decode()
    assert r.status_code == 404
    assert "Page introuvable" in page
    assert 'action="/offres/"' in page
    assert "Retour à l&#39;accueil" in page or "Retour à l'accueil" in page


def test_403_propose_l_espace_du_role(client):
    _user(CAND, "candidat")
    _login(client, CAND)
    r = client.get("/admin/")
    page = r.data.decode()
    assert r.status_code == 403
    assert "Accès refusé" in page
    assert "Mon tableau de bord" in page
    assert CAND in page


# --- Entreprise : recherche de candidats --------------------------------------

def test_candidats_cartes_et_recherche(client):
    uid_c = _user(CAND, "candidat")
    execute("INSERT INTO candidate_profiles (user_id, full_name, city, target_type, visibility, summary) "
            "VALUES (:u, 'Candidat Lotsept', 'Oujda', 'stage', 'visible', 'Résumé test lot 7')", u=uid_c)
    uid_e = _user(ENTR, "entreprise")
    execute("INSERT INTO companies (user_id, name) VALUES (:u, 'Entreprise Lot7')", u=uid_e)
    _login(client, ENTR)

    page = client.get("/entreprise/candidats/?q=Lotsept").data.decode()
    pid = query_one("SELECT id FROM candidate_profiles WHERE user_id = :u", u=uid_c)["id"]
    assert "Candidat Lotsept" in page
    assert f'href="/entreprise/candidat/{pid}"' in page
    assert 'name="q"' in page and 'value="Lotsept"' in page

    profil = client.get(f"/entreprise/candidat/{pid}").data.decode()
    assert "Candidat Lotsept" in profil and "Oujda" in profil
    assert "Recherche un stage" in profil


# --- Administration ------------------------------------------------------------

def test_admin_comptes_formulaires(client):
    _user(ADMIN, "admin")
    uid_e = _user(ENTR, "entreprise")
    execute("INSERT INTO companies (user_id, name) VALUES (:u, 'Entreprise Lot7')", u=uid_e)
    cid = query_one("SELECT id FROM companies WHERE user_id = :u", u=uid_e)["id"]
    _login(client, ADMIN)

    page = client.get("/admin/comptes/?role=entreprise").data.decode()
    assert f'action="/admin/comptes/{uid_e}/toggle"' in page
    assert f'action="/admin/entreprises/{cid}/verifier"' in page
    assert "Entreprise à vérifier" in page


def test_admin_offres_et_corrections_s_affichent(client):
    _user(ADMIN, "admin")
    _login(client, ADMIN)
    for url in ("/admin/offres/", "/admin/offres/?status=publiee", "/admin/corrections/",
                "/admin/corrections/?status=rejetee"):
        r = client.get(url)
        assert r.status_code == 200, url
    page = client.get("/admin/offres/").data.decode()
    assert "Modération des offres" in page and "En attente" in page
