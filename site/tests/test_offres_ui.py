"""Tests de non-régression des pages offres et candidatures (refonte UI, lot 5).

Vérifient que les pages refaites s'affichent et que leurs formulaires gardent
les mêmes champs, actions et comportements qu'avant.
"""
from werkzeug.security import generate_password_hash
from app.db import execute, query_one

ENTR = "ui_lot5_entr@exemple.com"
CAND = "ui_lot5_cand@exemple.com"
MDP = "mdp1234"


def _cleanup():
    execute("DELETE FROM job_offers WHERE external_id LIKE 'TEST_LOT5%' OR title LIKE 'Offre Lot5%'")
    execute("DELETE FROM users WHERE email IN (:a, :b)", a=ENTR, b=CAND)


def _user(email, role):
    execute(
        "INSERT INTO users (email, password_hash, role, email_verified, is_active) "
        "VALUES (:e, :h, :r, 1, 1)",
        e=email, h=generate_password_hash(MDP), r=role,
    )
    return query_one("SELECT id FROM users WHERE email = :e", e=email)["id"]


def _login(client, email):
    client.post("/auth/connexion", data={"email": email, "password": MDP}, follow_redirects=True)


def _company():
    uid = _user(ENTR, "entreprise")
    execute("INSERT INTO companies (user_id, name) VALUES (:u, 'Entreprise Lot5')", u=uid)
    return query_one("SELECT id FROM companies WHERE user_id = :u", u=uid)["id"]


def _offer(cid=None, status="publiee", city=None, country=None):
    execute(
        "INSERT INTO job_offers (source, external_id, company_id, company_name, title, description, "
        "contract, city, country, status, listed_at) "
        "VALUES ('test', 'TEST_LOT5', :cid, 'Entreprise Lot5', 'Offre Lot5 Test', 'Description Lot5', "
        "'stage', :city, :country, :st, NOW())",
        cid=cid, st=status, city=city, country=country,
    )
    return query_one("SELECT id FROM job_offers WHERE external_id = 'TEST_LOT5'")["id"]


def setup_function():
    _cleanup()


def teardown_function():
    _cleanup()


def test_liste_offres_garde_les_filtres(client):
    _offer(city="VilleLot5")
    page = client.get("/offres/?city=VilleLot5&contract=stage").data.decode()
    assert "Offre Lot5 Test" in page
    for name in ('name="q"', 'name="contract"', 'name="city"', 'name="remote"'):
        assert name in page
    assert "Filtres actifs" in page


def test_detail_sans_ville_naffiche_pas_none(client):
    oid = _offer(city=None, country="Maroc")
    page = client.get(f"/offres/{oid}").data.decode()
    assert "Maroc" in page
    assert "None" not in page
    assert "Se connecter" in page


def test_detail_candidat_formulaire_postuler(client):
    oid = _offer()
    uid = _user(CAND, "candidat")
    _login(client, CAND)  # la connexion crée le profil (redirection vers Profil)
    page = client.get(f"/offres/{oid}").data.decode()
    assert f'action="/offres/{oid}/postuler"' in page
    assert 'name="message"' in page
    assert "Envoyer ma candidature" in page


def test_modifier_offre_get_et_post(client):
    cid = _company()
    oid = _offer(cid, status="en_attente")
    _login(client, ENTR)

    page = client.get(f"/entreprise/offres/{oid}/modifier").data.decode()
    assert "Modifier l'offre" in page
    for name in ("title", "description", "contract", "city", "country", "remote", "deadline", "level_num"):
        assert f'name="{name}"' in page

    r = client.post(f"/entreprise/offres/{oid}/modifier", data={
        "title": "Offre Lot5 Modifiée", "description": "Nouvelle description",
        "contract": "CDI", "remote": "oui", "level_num": "",
    }, follow_redirects=True)
    assert "Offre mise à jour" in r.data.decode()
    row = query_one("SELECT title, contract FROM job_offers WHERE id = :id", id=oid)
    assert row["title"] == "Offre Lot5 Modifiée" and row["contract"] == "CDI"


def test_mes_offres_formulaire_creation(client):
    cid = _company()
    _offer(cid)
    _login(client, ENTR)
    page = client.get("/entreprise/offres/").data.decode()
    assert 'action="/entreprise/offres/creer"' in page
    assert "Offre Lot5 Test" in page
    assert "/fermer" in page


def test_candidatures_recues_boutons_statut(client):
    cid = _company()
    oid = _offer(cid)
    uid = _user(CAND, "candidat")
    execute("INSERT INTO candidate_profiles (user_id, full_name, target_type, visibility) "
            "VALUES (:u, 'Candidat Lot5', 'stage', 'prive')", u=uid)
    pid = query_one("SELECT id FROM candidate_profiles WHERE user_id = :u", u=uid)["id"]
    execute("INSERT INTO applications (profile_id, offer_id, message) VALUES (:p, :o, 'Bonjour Lot5')",
            p=pid, o=oid)
    _login(client, ENTR)
    page = client.get(f"/entreprise/offres/{oid}/candidatures").data.decode()
    assert "Candidat Lot5" in page and "Bonjour Lot5" in page
    assert 'name="status" value="entretien"' in page
    assert 'name="status" value="refusee"' in page
    # comportement inchangé : la consultation passe la candidature en « vue »
    assert query_one("SELECT status FROM applications WHERE profile_id = :p", p=pid)["status"] == "vue"
