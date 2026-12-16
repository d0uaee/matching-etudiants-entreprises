"""Tests des tableaux de bord (refonte UI, lot 4).

- Tableau de bord étudiant (/tableau-de-bord) : accès réservé aux candidats,
  données réelles affichées, page en lecture seule (aucune écriture en base).
- Tableau de bord entreprise : candidatures et offres récentes affichées.
"""
import json
from werkzeug.security import generate_password_hash
from app.db import execute, query_one

CAND = "dash_cand@exemple.com"
ENTR = "dash_entr@exemple.com"
MDP = "mdp1234"


def _cleanup():
    execute("DELETE FROM job_offers WHERE external_id = 'TEST_DASH'")
    execute("DELETE FROM users WHERE email IN (:a, :b)", a=CAND, b=ENTR)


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


def _profile(uid):
    execute(
        "INSERT INTO candidate_profiles (user_id, full_name, target_type, visibility) "
        "VALUES (:uid, 'Candidate Dashboard', 'stage', 'prive')", uid=uid,
    )
    return query_one("SELECT id FROM candidate_profiles WHERE user_id = :uid", uid=uid)["id"]


def _offer(company_id=None):
    execute(
        "INSERT INTO job_offers (source, external_id, company_id, company_name, title, "
        "description, contract, status, listed_at) "
        "VALUES ('test', 'TEST_DASH', :cid, 'Entreprise Dash', 'Offre Dashboard Test', "
        "'Desc', 'stage', 'publiee', NOW())",
        cid=company_id,
    )
    return query_one("SELECT id FROM job_offers WHERE external_id = 'TEST_DASH'")["id"]


class TestDashboardEtudiant:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_non_connecte_redirige(self, client):
        r = client.get("/tableau-de-bord", follow_redirects=False)
        assert r.status_code == 302
        assert "/auth/connexion" in r.location

    def test_entreprise_refusee(self, client):
        _user(ENTR, "entreprise")
        _login(client, ENTR)
        assert client.get("/tableau-de-bord").status_code == 403

    def test_sans_profil_ne_cree_rien(self, client):
        uid = _user(CAND, "candidat")
        _login(client, CAND)
        # La connexion redirige vers la page Profil, qui crée un profil vide :
        # on le retire pour tester le cas « pas encore de profil ».
        execute("DELETE FROM candidate_profiles WHERE user_id = :u", u=uid)
        r = client.get("/tableau-de-bord")
        assert r.status_code == 200
        assert "Pas encore de recommandation" in r.data.decode()
        # Lecture seule : la page ne crée pas de profil
        assert query_one("SELECT id FROM candidate_profiles WHERE user_id = :u", u=uid) is None

    def test_affiche_reco_et_candidature(self, client):
        uid = _user(CAND, "candidat")
        pid = _profile(uid)
        oid = _offer()
        execute(
            "INSERT INTO recommendations (profile_id, offer_id, rank_pos, score, confidence, "
            "explanation, engine_version) VALUES (:p, :o, 1, 0.82, 0.9, :e, 'test-v0')",
            p=pid, o=oid, e=json.dumps({"common_skills": ["Python"]}),
        )
        execute("INSERT INTO applications (profile_id, offer_id, status) VALUES (:p, :o, 'entretien')",
                p=pid, o=oid)
        _login(client, CAND)
        page = client.get("/tableau-de-bord").data.decode()
        assert "Offre Dashboard Test" in page
        assert "82%" in page
        assert "confiance élevée" in page
        assert "Entretien" in page
        # Le tableau de bord n'enregistre pas d'impression (seule la page Recommandations le fait)
        row = query_one(
            "SELECT COUNT(*) AS n FROM feedback_events WHERE profile_id = :p AND event_type = 'impression'",
            p=pid,
        )
        assert row["n"] == 0


    def test_message_selon_completion(self, client):
        """Profil incomplet : on invite à le compléter. Profil à 100 % sans
        recommandation : on n'invite plus à le compléter (audit lot 8)."""
        uid = _user(CAND, "candidat")
        pid = _profile(uid)
        _login(client, CAND)
        page = client.get("/tableau-de-bord").data.decode()
        assert "Complétez votre profil" in page

        execute("INSERT INTO skills_ref (uri, label_fr, origin) VALUES ('test://dash/skill', 'Skill Dash', 'esco')")
        execute("INSERT INTO occupations_ref (uri, label_fr) VALUES ('test://dash/occ', 'Metier Dash')")
        try:
            sid = query_one("SELECT id FROM skills_ref WHERE uri = 'test://dash/skill'")["id"]
            oid = query_one("SELECT id FROM occupations_ref WHERE uri = 'test://dash/occ'")["id"]
            execute("UPDATE candidate_profiles SET city = 'Meknès', level_num = 0 WHERE id = :p", p=pid)
            execute("INSERT INTO profile_skills (profile_id, skill_id) VALUES (:p, :s)", p=pid, s=sid)
            execute("INSERT INTO profile_occupations (profile_id, occupation_id) VALUES (:p, :o)", p=pid, o=oid)
            execute("INSERT INTO profile_languages (profile_id, lang_code, level_cecrl) VALUES (:p, 'fr', 4)", p=pid)
            execute("INSERT INTO profile_experiences (profile_id, title) VALUES (:p, 'Stage Dash')", p=pid)
            page = client.get("/tableau-de-bord").data.decode()
            assert "100" in page
            assert "Complétez votre profil" not in page
            assert "Votre profil est complet" in page
        finally:
            execute("DELETE FROM users WHERE email = :e", e=CAND)   # le profil part en cascade
            execute("DELETE FROM skills_ref WHERE uri = 'test://dash/skill'")
            execute("DELETE FROM occupations_ref WHERE uri = 'test://dash/occ'")


class TestDashboardEntreprise:
    def setup_method(self): _cleanup()
    def teardown_method(self): _cleanup()

    def test_candidatures_et_offres_recentes(self, client):
        uid_e = _user(ENTR, "entreprise")
        execute("INSERT INTO companies (user_id, name) VALUES (:u, 'Entreprise Dash')", u=uid_e)
        cid = query_one("SELECT id FROM companies WHERE user_id = :u", u=uid_e)["id"]
        oid = _offer(cid)
        pid = _profile(_user(CAND, "candidat"))
        execute("INSERT INTO applications (profile_id, offer_id) VALUES (:p, :o)", p=pid, o=oid)

        _login(client, ENTR)
        page = client.get("/entreprise/").data.decode()
        assert "Mon espace entreprise" in page
        assert "Candidate Dashboard" in page          # candidature récente
        assert "Offre Dashboard Test" in page         # offre récente
        assert "Candidatures récentes" in page
