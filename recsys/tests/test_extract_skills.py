"""Tests de src/extract_skills.py (faux spaCy, sans base). Lancer depuis recsys/ : python -m pytest tests -v"""
from types import SimpleNamespace

import pandas as pd
import pytest

from src import extract_skills as ex


class StubNlp:
    """Un mot = un jeton (ponctuation collée aux mots enlevée) ; le lemme enlève le « s » final des mots > 3 lettres."""

    def pipe(self, texts, batch_size=64):
        import re
        for text in texts:
            words = re.findall(r"[a-z0-9+#]+|[,;:]", text)
            yield [SimpleNamespace(lemma_=w[:-1] if len(w) > 3 and w.endswith("s") else w, is_space=False) for w in words]


def index(rows):
    return ex.AliasIndex(pd.DataFrame(rows, columns=["alias", "skill_id", "ambiguous"]))


IDX = index([("python", 1, 0), ("sql", 2, 0), ("gestion de projet", 3, 0), ("gestion", 4, 0),
             ("r", 5, 1), ("go", 6, 1), ("docker", 7, 0)])


# --- Sections ----------------------------------------------------------------
def test_split_units_marks_nice_to_have_section_and_inline_plus():
    text = "Requirements:\nPython and SQL.\nNice to have:\nDocker\nSome extra line\nResponsibilities:\nWrite code. Docker is a plus."
    units = ex.split_units(text)
    by_text = {u: k for k, u in units}
    assert by_text["Python and SQL"] == "requise"
    assert by_text["Docker"] == "souhaitee" and by_text["Some extra line"] == "souhaitee"
    assert by_text["Write code"] == "requise"          # « Responsibilities » ferme la section de souhaits
    assert by_text["Docker is a plus"] == "souhaitee"  # souhait dans la phrase elle-même


def test_heading_needs_colon_or_newline():
    units = ex.split_units("We have requirements for this job and Python is needed")
    assert all(kind == "requise" for kind, _ in units) and len(units) == 1


def test_french_headings():
    units = ex.split_units("Profil recherché :\nPython\nAtouts :\nDocker")
    assert dict((u, k) for k, u in units) == {"Python": "requise", "Docker": "souhaitee"}


# --- Recherche -------------------------------------------------------------------------
def test_longest_match_wins():
    tokens = ["experience", "en", "gestion", "de", "projet", "et", "python"]
    matches = ex.find_matches(tokens, IDX)
    assert [(m[2]) for m in matches] == [3, 1]          # « gestion de projet », pas « gestion »


def test_ambiguous_alias_needs_context():
    assert ex.keep_ambiguous(ex.find_matches(["la", "route", "go", "vers", "paris"], IDX), ["la", "route", "go", "vers", "paris"]) == []
    tokens = ["langage", "r", "pour", "les", "stat"]
    assert [m[2] for m in ex.keep_ambiguous(ex.find_matches(tokens, IDX), tokens)] == [5]


def test_ambiguous_alias_kept_inside_a_technology_list():
    tokens = ["python", ",", "sql", ",", "r"]
    kept = ex.keep_ambiguous(ex.find_matches(tokens, IDX), tokens)
    assert sorted(m[2] for m in kept) == [1, 2, 5]


def test_extract_offer_importance_and_lemmatization():
    text = "Requirements:\nExperience with Pythons and SQL.\nNice to have:\nDocker. SQL is great."
    found = ex.extract_offer(text, IDX, StubNlp())
    assert found == {1: "requise", 2: "requise", 7: "souhaitee"}   # SQL déjà requise : elle le reste


def test_requise_beats_souhaitee_whatever_the_order():
    found = ex.extract_offer("Nice to have:\nDocker\nRequirements:\nDocker", IDX, StubNlp())
    assert found == {7: "requise"}


def test_pick_language():
    assert ex.pick_language({"lang": "fr"}) == "fr"
    assert ex.pick_language({"lang": "en"}) == "en" and ex.pick_language({"lang": None}) == "en"


def test_ambiguous_not_kept_when_only_a_normal_word_separates():
    tokens = ["google", "tag", "manager", "go", "to", "market"]
    assert [m[2] for m in ex.keep_ambiguous(ex.find_matches(tokens, index([("google tag manager", 8, 0), ("go", 6, 1)])), tokens)] == [8]


def test_legal_sentences_are_skipped():
    units = ex.split_units("Python\nWe do not discriminate on genetic information or pregnancy")
    assert [u for _, u in units] == ["Python"]


def test_score_annotations():
    table = pd.DataFrame([
        {"offer_id": 1, "trouvees": "Python | SQL | energy", "a_supprimer": "Energy", "a_ajouter": "Docker | Git"},
        {"offer_id": 2, "trouvees": "", "a_supprimer": "", "a_ajouter": ""},
        {"offer_id": 3, "trouvees": "SAP", "a_supprimer": "oops", "a_ajouter": ""},
    ])
    r = ex.score_annotations(table)
    assert (r["trouvees"], r["bonnes"], r["verite"]) == (4, 3, 5)
    assert r["precision"] == pytest.approx(3 / 4) and r["rappel"] == pytest.approx(3 / 5)
    assert r["erreurs_frequentes"][0] == ("energy", 1)
    assert r["a_supprimer_introuvables"] == [(3, "oops")]


def test_score_without_counts_wrongly_excluded_good_skills_as_misses():
    table = pd.DataFrame([{"offer_id": 1, "trouvees": "Python | energy | SQL", "a_supprimer": "energy", "a_ajouter": ""}])
    r = ex.score_without(table, {"energy", "sql"})          # « sql » était bon : exclure ce mot fait perdre une bonne compétence
    assert (r["trouvees"], r["bonnes"], r["verite"]) == (1, 1, 2)
    assert r["precision"] == 1.0 and r["rappel"] == pytest.approx(0.5)
