"""Tests de non-régression des pages profil, compétences, CV et alertes (refonte UI, lot 6).

Le comportement (enregistrement, dépôt, suppression, alertes, suggestions) est
déjà couvert par test_profile.py, test_cv.py et test_alerts.py. Ici on vérifie
ce que la nouvelle présentation ajoute, à partir de données réelles insérées
dans la base de test.
"""
from werkzeug.security import generate_password_hash
from app.db import execute, query_one

EMAIL = "ui_lot6@exemple.com"
MDP = "mdp1234"


def _cleanup():
    execute("DELETE FROM users WHERE email = :e", e=EMAIL)


def _login(client):
    _cleanup()
    execute(
        "INSERT INTO users (email, password_hash, role, email_verified, is_active) "
        "VALUES (:e, :h, 'candidat', 1, 1)",
        e=EMAIL, h=generate_password_hash(MDP),
    )
    # La connexion redirige vers la page Profil, qui crée le profil
    client.post("/auth/connexion", data={"email": EMAIL, "password": MDP}, follow_redirects=True)
    uid = query_one("SELECT id FROM users WHERE email = :e", e=EMAIL)["id"]
    return query_one("SELECT id FROM candidate_profiles WHERE user_id = :u", u=uid)["id"]


def setup_function():
    _cleanup()


def teardown_function():
    _cleanup()


def test_profil_vide_liste_ce_qui_manque(client):
    _login(client)
    page = client.get("/profil/").data.decode()
    assert "0%" in page
    # chaque critère manquant mène à sa section du formulaire
    for anchor in ("section-metiers", "section-competences", "section-experiences",
                   "section-langues", "section-localisation", "section-objectif"):
        assert f"/profil/editer#{anchor}" in page
    assert "+30 pts" in page


def test_profil_photo_absente_affiche_initiales(client):
    pid = _login(client)
    execute("UPDATE candidate_profiles SET full_name = 'Zoé Test', photo_path = 'introuvable.png' "
            "WHERE id = :p", p=pid)
    page = client.get("/profil/").data.decode()
    assert "ZO" in page                      # initiales toujours présentes
    assert 'onerror="this.remove()"' in page  # la photo cassée est retirée


def test_edition_garde_les_champs_et_sections(client):
    _login(client)
    page = client.get("/profil/editer").data.decode()
    for name in ("skills_json", "languages_json", "experiences_json", "occupations_json",
                 "full_name", "summary", "target_type", "level_num", "contract_prefs",
                 "country", "city", "radius_km", "remote_pref", "visibility"):
        assert f'name="{name}"' in page
    for sid in ("section-metiers", "section-competences", "section-langues", "section-experiences"):
        assert f'id="{sid}"' in page
    for js_id in ("skill-search", "skill-list", "occ-search-btn", "lang-add", "exp-add", "consent-block"):
        assert f'id="{js_id}"' in page


def test_cv_version_actuelle_et_ancienne(client):
    pid = _login(client)
    execute(
        "INSERT INTO cv_files (profile_id, stored_name, original_name, size_bytes, uploaded_at, needs_extraction) VALUES "
        "(:p, 'lot6_ancien.pdf', 'cv_2025.pdf', 120000, '2026-01-01 10:00:00', 0), "
        "(:p, 'lot6_recent.pdf', 'cv_2026.pdf', 2400000, '2026-06-01 10:00:00', 1)",
        p=pid,
    )
    page = client.get("/cv/").data.decode()
    assert "Déposer un nouveau CV" in page
    assert page.index("cv_2026.pdf") < page.index("cv_2025.pdf")
    assert "Version actuelle" in page and "Ancienne version" in page
    assert "2.3 Mo" in page and "117 Ko" in page
    assert "Remplacer votre CV" in page
    assert 'name="cv_file"' in page


def test_alertes_lien_vers_offres(client):
    pid = _login(client)
    execute(
        "INSERT INTO alerts (profile_id, name, keywords, contract, city, frequency, active) "
        "VALUES (:p, 'Alerte Lot6', 'python', 'stage', 'Rabat', 'immediate', 0)",
        p=pid,
    )
    page = client.get("/alertes/").data.decode()
    assert "Alerte Lot6" in page and "Inactive" in page and "Activer" in page
    assert "/offres/?q=python&amp;contract=stage&amp;city=Rabat" in page
    assert "Créer une alerte" in page


def test_competences_sans_donnees(client):
    _login(client)
    page = client.get("/competences/").data.decode()
    assert "Aucune compétence dans votre profil" in page
    assert "Analyse en cours" in page
