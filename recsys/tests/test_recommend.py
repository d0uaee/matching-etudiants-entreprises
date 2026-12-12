"""Tests de src/recommend.py : petit corpus fabriqué, sans base ni modèle."""
import dataclasses
import json

import numpy as np
import pytest
from test_retrieve import make_corpus

from src import features as ft
from src import recommend as rc


def corpus_with_copies():
    """6 offres : 0, 1, 2 = copies exactes de « Web Developer » ; 3 = autre sujet ; 4 et 5 = deux offres d'une même entreprise."""
    c = make_corpus()
    emb = np.zeros((6, 4), dtype=np.float32)
    emb[0:3, 0] = 1.0                      # trois copies : même direction
    emb[3, 1] = 1.0
    emb[4] = [0, 0, 1, 0]
    emb[5] = [0, 0, 0.6, 0.8]
    titles = ["Web Developer", "web  developer (H/F)", "Web Developer", "Data Analyst", "Nurse A", "Nurse B"]
    return dataclasses.replace(c, embeddings=emb, titles=titles)


def test_normalise_title():
    assert rc.normalise_title("Développeur  Web (H/F)") == "developpeur web"
    assert rc.normalise_title("Engineer (m/f/d)") == "engineer"
    assert rc.normalise_title(None) == ""


def test_duplicates_need_same_title_and_same_meaning():
    c = corpus_with_copies()
    assert rc.is_duplicate(c, 0, 1) and rc.is_duplicate(c, 0, 2)
    assert not rc.is_duplicate(c, 0, 3)                     # titres différents
    assert not rc.is_duplicate(c, 4, 5)                     # titres différents
    other = dataclasses.replace(c, titles=["Web Developer"] * 3 + c.titles[3:], embeddings=c.embeddings.copy())
    other.embeddings[1] = [0, 1, 0, 0]
    assert not rc.is_duplicate(other, 0, 1)                 # même titre mais sens différent : pas une copie


def test_dedup_report_counts_copies():
    n, copies = rc.dedup_report(corpus_with_copies())
    assert n == 6 and copies == 2                            # 1 et 2 sont des copies de 0


def test_mmr_removes_copies_and_keeps_best_first():
    c = corpus_with_copies()
    rows = [0, 1, 2, 3]
    scores = [0.7, 0.7, 0.7, 0.5]
    assert rc.mmr_select(c, rows, scores, k=3) == [0, 3]     # une seule copie gardée, puis l'autre sujet


def test_mmr_lambda_one_is_pure_score_order():
    c = corpus_with_copies()
    rows, scores = [4, 5, 3], [0.6, 0.5, 0.4]
    assert rc.mmr_select(c, rows, scores, k=3, lam=1.0) == [0, 1, 2]


def test_near_copies_are_demoted_not_removed():
    c = corpus_with_copies()
    c.embeddings[1] = np.array([0.95, 0.31, 0, 0], dtype=np.float32) / np.linalg.norm([0.95, 0.31])   # cosinus 0,95 avec l'offre 0
    c = dataclasses.replace(c, titles=["Web Developer", "Web Developer", "x", "Data Analyst", "n", "m"])
    out = rc.mmr_select(c, [0, 1, 3], [0.70, 0.69, 0.55], k=3, lam=0.5)
    assert out == [0, 2, 1]                  # pas retirée (cosinus < 0,99), mais passe après l'offre différente


def test_stretching_works_when_all_cosines_are_squeezed():
    c = make_corpus()
    base = np.array([1, 0, 0, 0], dtype=np.float32)
    emb = np.stack([base, base * 0.99 + np.array([0, 0.14, 0, 0]), base * 0.95 + np.array([0, 0, 0.31, 0]), base * 0.95 + np.array([0, 0, 0, 0.31])] + [base] * 2).astype(np.float32)
    emb /= np.linalg.norm(emb, axis=1, keepdims=True)
    c = dataclasses.replace(c, embeddings=emb, titles=["a", "b", "c", "d", "e", "f"])
    raw, stretched = rc.similarity_matrix(c, [0, 1, 2, 3])
    assert raw.min() > 0.9                                   # tout est tassé entre 0,9 et 1
    assert stretched.min() == pytest.approx(0.0) and stretched.max() == pytest.approx(1.0)


def test_mmr_prefers_different_over_similar_when_scores_are_close():
    c = corpus_with_copies()
    c.embeddings[5] = c.embeddings[4] * 0.99 + np.array([0, 0.14, 0, 0], dtype=np.float32)   # offre 5 ressemble beaucoup à 4
    rows, scores = [4, 5, 3], [0.70, 0.68, 0.60]
    assert rc.mmr_select(c, rows, scores, k=2, lam=0.5)[1] == 2   # l'offre 3 (différente) passe devant 5 (presque pareille que 4)


def test_minimum_score_gives_short_list():
    c = corpus_with_copies()
    assert rc.mmr_select(c, [0, 3], [0.9, 0.1], k=5, min_score=0.25) == [0]
    assert rc.mmr_select(c, [], [], k=5) == []


def test_max_two_offers_per_company():
    c = corpus_with_copies()
    companies = np.array(["A", "B", "C", "D", "X", "X"], dtype=object)
    c2 = dataclasses.replace(c, titles=["t0", "t1", "t2", "t3", "t4", "t5"])      # plus de copies : seule la règle entreprise joue
    out = rc.mmr_select(c2, [4, 5, 0], [0.9, 0.85, 0.8], k=3, companies=companies, max_per_company=1)
    assert [int(x) for x in out] == [0, 2]                    # 4 choisie, 5 (même entreprise X) écartée, 0 gardée
    out = rc.mmr_select(c2, [4, 5, 0], [0.9, 0.85, 0.8], k=3, companies=companies, max_per_company=2, lam=1.0)
    assert out == [0, 1, 2]


PROFILE = {"occupation_labels": ["web developer"], "skills": {1: 3, 2: 3}, "skill_labels": ["python", "sql"],
           "embedding": np.array([1, 0, 0, 0], dtype=np.float32), "contract_prefs": {"stage"}, "country": "Morocco",
           "level_num": 0, "languages": ["en", "fr"]}


def test_recommend_returns_ranked_json_ready_list():
    c = make_corpus()
    weights = ft.normalise_weights(ft.DEFAULT_WEIGHTS)
    recs = rc.recommend(c, PROFILE, labels={1: "Python", 2: "SQL", 3: "Soins", 4: "Docker"}, weights=weights, min_score=0.0)
    assert recs and [r["rank"] for r in recs] == list(range(1, len(recs) + 1))
    assert all(0 <= r["score"] <= 1 for r in recs)
    json.dumps(recs[0]["explanation"])                                  # doit être sérialisable
    assert set(recs[0]["explanation"]) == {"summary", "reasons", "common_skills", "missing_skills"}


def test_excluded_offers_never_appear():
    c = make_corpus()
    weights = ft.normalise_weights(ft.DEFAULT_WEIGHTS)
    first = rc.recommend(c, PROFILE, weights=weights, min_score=0.0)
    banned = first[0]["offer_id"]
    again = rc.recommend(c, PROFILE, weights=weights, min_score=0.0, excluded={banned})
    assert banned not in [r["offer_id"] for r in again]
    assert rc.recommend(c, PROFILE, weights=weights, excluded={r["offer_id"] for r in first}) == []


def test_explanation_lists_common_and_missing_skills():
    c = make_corpus()
    weights = ft.normalise_weights(ft.DEFAULT_WEIGHTS)
    row = c.row_of[103]                                                 # offre 103 : compétences 1, 2 (communes) et 4 (manquante)
    feats = ft.compute_features(c, PROFILE, [row])
    e = rc.explanation(c, row, PROFILE, feats[0], weights, labels={1: "Python", 2: "SQL", 4: "Docker"})
    assert set(e["common_skills"]) == {"Python", "SQL"} and e["missing_skills"] == ["Docker"]
    assert len(e["reasons"]) <= 3 and abs(sum(x["share"] for x in e["reasons"])) <= 1.0001


def test_list_diversity():
    c = corpus_with_copies()
    assert rc.list_diversity(c, [int(c.ids[0]), int(c.ids[1])]) == pytest.approx(0.0)
    assert rc.list_diversity(c, [int(c.ids[0]), int(c.ids[3])]) == pytest.approx(1.0)


class FakeConn:
    def __init__(self, log): self.log = log
    def execute(self, stmt, params=None):
        self.log.append((str(stmt), params))
    def __enter__(self): return self
    def __exit__(self, *a): return False


class FakeEngine:
    def __init__(self): self.log = []
    def begin(self): return FakeConn(self.log)


def test_write_replaces_then_inserts_with_json(monkeypatch):
    import sys
    import types
    fake = types.ModuleType("sqlalchemy")
    fake.text = lambda s: s                                             # sans la vraie bibliothèque : on teste seulement la logique
    monkeypatch.setitem(sys.modules, "sqlalchemy", fake)
    monkeypatch.setattr(rc, "has_confidence_column", lambda engine: False)
    eng = FakeEngine()
    recs = [{"offer_id": 7, "rank": 1, "score": 0.5, "explanation": {"summary": "é"}}]
    rc.write_recommendations(eng, 12, recs)
    assert eng.log[0][0].startswith("DELETE FROM recommendations") and eng.log[0][1] == {"p": 12}
    assert eng.log[1][0].startswith("INSERT INTO recommendations")
    row = eng.log[1][1][0]
    assert row["o"] == 7 and row["r"] == 1 and row["v"] == rc.ENGINE_VERSION and json.loads(row["e"]) == {"summary": "é"}
    eng2 = FakeEngine()
    rc.write_recommendations(eng2, 12, [])
    assert len(eng2.log) == 1                                           # liste vide : on efface seulement


def test_fill_demo_writes_skills_and_occupations(monkeypatch):
    import sys
    import types
    fake = types.ModuleType("sqlalchemy")
    fake.text = lambda s: s
    monkeypatch.setitem(sys.modules, "sqlalchemy", fake)
    eng = FakeEngine()
    rc.write_profile_features(eng, 1, [10, 11], [5, 6])
    sql = [entry[0] for entry in eng.log]
    assert sql[0].startswith("DELETE FROM profile_skills") and sql[1].startswith("DELETE FROM profile_occupations")
    assert eng.log[2][1] == [{"p": 1, "s": 10, "l": 3}, {"p": 1, "s": 11, "l": 3}]
    assert eng.log[3][1] == [{"p": 1, "o": 5, "r": 1}, {"p": 1, "o": 6, "r": 2}]
    assert set(rc.DEMO_PERSONAS) == {"alice", "brahim", "celine"}



def test_confidence_written_only_when_column_exists(monkeypatch):
    import sys
    import types
    fake = types.ModuleType("sqlalchemy")
    fake.text = lambda s: s
    monkeypatch.setitem(sys.modules, "sqlalchemy", fake)
    recs = [{"offer_id": 7, "rank": 1, "score": 0.5, "confidence": 0.61, "explanation": {"summary": "x"}}]
    monkeypatch.setattr(rc, "has_confidence_column", lambda engine: True)
    with_col = FakeEngine()
    rc.write_recommendations(with_col, 1, recs)
    assert ", confidence)" in with_col.log[1][0] and with_col.log[1][1][0]["c"] == 0.61
    monkeypatch.setattr(rc, "has_confidence_column", lambda engine: False)
    without = FakeEngine()
    rc.write_recommendations(without, 1, recs)
    assert "confidence" not in without.log[1][0] and "c" not in without.log[1][1][0]
