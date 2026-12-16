"""Tests de la recherche par mots-clés (index FULLTEXT ft_offers, app/recherche.py)."""
from app.db import execute
from app.recherche import condition_mots_cles


# ---------------------------------------------------------------------------
# La fonction seule (sans base)
# ---------------------------------------------------------------------------

class TestConditionMotsCles:
    def test_vide(self):
        assert condition_mots_cles("   ") == ("", {})

    def test_mots_longs_fulltext_seul(self):
        sql, params = condition_mots_cles("Data Analyst")
        assert "MATCH" in sql and "LIKE" not in sql
        assert params == {"kw_ft": "+data* +analyst*"}

    def test_mot_court_garde_like(self):
        sql, params = condition_mots_cles("C++")
        assert "MATCH" not in sql and "LIKE" in sql
        assert params == {"kw_like": "%C++%"}

    def test_melange_court_et_long(self):
        sql, params = condition_mots_cles("BI developer")
        assert "MATCH" in sql and "LIKE" in sql
        assert params["kw_ft"] == "+developer*"
        assert params["kw_like"] == "%BI developer%"

    def test_mot_vide_ecarte_de_match(self):
        _, params = condition_mots_cles("head of sales")
        assert params["kw_ft"] == "+head* +sales*"      # « of » est un mot vide d'InnoDB

    def test_operateurs_booleens_ignores(self):
        _, params = condition_mots_cles('python -java "sql" (x)')
        # seuls des mots entrent dans MATCH : pas de -java, pas de guillemets
        assert params["kw_ft"] == "+python* +java* +sql*"


# ---------------------------------------------------------------------------
# Recherche réelle sur /offres/ (base de test)
# ---------------------------------------------------------------------------

OFFRES = [
    ("TEST_RCH_1", "Développeur Python Junior", "Django, SQL et tests automatisés."),
    ("TEST_RCH_2", "Data Analyst", "Tableaux de bord Power BI et Excel."),
    ("TEST_RCH_3", "Ingénieur C++ embarqué", "Microcontrôleurs et temps réel."),
]


def _cleanup():
    execute("DELETE FROM job_offers WHERE external_id LIKE 'TEST_RCH_%'")


# Ville propre à ces tests. La liste /offres/ n'affiche que 20 offres par page,
# triées par date : sans ce filtre, d'autres offres présentes dans la base de test
# (plus récentes et contenant le même mot) pouvaient pousser les offres du test
# en page 2, et le test échouait alors que la recherche était correcte.
VILLE_TEST = "VilleTestRecherche"


def _create_offers():
    for ext, title, desc in OFFRES:
        execute(
            "INSERT INTO job_offers (source, external_id, title, description, contract, status, city, listed_at) "
            "VALUES ('test', :e, :t, :d, 'stage', 'publiee', :v, NOW())",
            e=ext, t=title, d=desc, v=VILLE_TEST,
        )


class TestRechercheOffres:
    def setup_method(self):
        _cleanup()
        _create_offers()

    def teardown_method(self):
        _cleanup()

    def _titres(self, client, q):
        page = client.get("/offres/", query_string={"q": q, "city": VILLE_TEST}).data.decode()
        return {t for _, t, _ in OFFRES if t in page}

    def test_mot_dans_le_titre(self, client):
        assert self._titres(client, "python") == {"Développeur Python Junior"}

    def test_mot_dans_la_description(self, client):
        assert self._titres(client, "django") == {"Développeur Python Junior"}

    def test_debut_de_mot(self, client):
        assert self._titres(client, "analy") == {"Data Analyst"}

    def test_tous_les_mots_exiges(self, client):
        assert self._titres(client, "python excel") == set()

    def test_accents(self, client):
        assert self._titres(client, "ingénieur") == {"Ingénieur C++ embarqué"}

    def test_mot_court_via_like(self, client):
        assert self._titres(client, "C++") == {"Ingénieur C++ embarqué"}

    def test_operateurs_sans_erreur(self, client):
        r = client.get("/offres/", query_string={"q": '+"python" -(sql) ~*<>'})
        assert r.status_code == 200
