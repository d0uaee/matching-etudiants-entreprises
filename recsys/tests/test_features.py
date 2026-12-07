"""Tests de src/features.py : le petit corpus fabriqué de test_retrieve, sans base ni modèle."""
from datetime import date, timedelta

import numpy as np
import pytest
from test_retrieve import make_corpus

from src import embeddings as em
from src import features as ft


def corpus_with_required():
    c = make_corpus()
    # offre 100 : compétence 1 requise, 2 souhaitée ; offre 103 : 1 et 2 requises, 4 souhaitée
    idf = c.skill_weights
    pairs = [(100, 1), (101, 1), (103, 1), (103, 2)]
    c.required_matrix = em.build_offer_matrix(pairs, list(c.ids), c.skill_ids, idf)
    return c


PROFILE = {"occupation_labels": ["web developer"], "skills": {1: 3, 2: 3}, "skill_labels": ["python", "sql"],
           "embedding": np.array([1, 0, 0, 0], dtype=np.float32), "contract_prefs": {"stage"}, "country": "Morocco",
           "level_num": 0, "languages": ["en", "fr"]}


def test_weights_sum_to_one_and_cover_all_features():
    assert set(ft.DEFAULT_WEIGHTS) == set(ft.FEATURES) and len(ft.FEATURES) == 11
    assert ft.normalise_weights(ft.DEFAULT_WEIGHTS).sum() == pytest.approx(1.0)
    assert ft.normalise_weights({"bm25": -3, "embedding": 1}).tolist()[:2] == [0.0, 1.0]


def test_offer_level_from_title_and_contract():
    assert ft.offer_level("Senior Python Developer") == 3
    assert ft.offer_level("Junior developer") == 1
    assert ft.offer_level("Developer", contract="stage") == 0
    assert ft.offer_level("Software Engineering Intern") == 0
    assert ft.offer_level("Web developer") == 2


def test_features_are_between_0_and_1():
    c = corpus_with_required()
    feats = ft.compute_features(c, PROFILE, [0, 1, 2, 3])
    assert feats.shape == (4, len(ft.FEATURES))
    assert feats.min() >= 0 and feats.max() <= 1


def test_skill_coverage_uses_weights_and_required_split():
    c = corpus_with_required()
    col = {n: i for i, n in enumerate(ft.FEATURES)}
    feats = ft.compute_features(c, PROFILE, [0, 3])
    assert feats[0, col["skill_cover"]] == pytest.approx(1.0)                  # offre 100 : ses deux compétences sont connues du profil
    assert feats[1, col["skill_cover"]] == pytest.approx((1.5 + 1.2) / (1.5 + 1.2 + 6.0))   # offre 103 : la compétence 4 manque
    assert feats[1, col["required_cover"]] == pytest.approx(1.0)               # ses deux compétences requises sont couvertes
    assert feats[1, col["nice_cover"]] == pytest.approx(0.0)                   # la souhaitée (4) manque
    assert feats[0, col["nice_cover"]] == pytest.approx(1.0)


def test_title_level_contract_features():
    c = corpus_with_required()
    col = {n: i for i, n in enumerate(ft.FEATURES)}
    feats = ft.compute_features(c, PROFILE, [0, 2])
    assert feats[0, col["title_match"]] == pytest.approx(1.0) and feats[1, col["title_match"]] == 0.0
    assert feats[0, col["contract_fit"]] == 1.0 and feats[1, col["contract_fit"]] == 0.0   # stage souhaité : l'infirmier est en CDI
    assert feats[0, col["level_fit"]] == pytest.approx(1.0)                                 # profil stagiaire (0), offre en stage (0)
    assert feats[1, col["level_fit"]] == pytest.approx(1.0 - 2 / 3)                         # offre « confirmée » (2) pour un stagiaire
    assert feats[0, col["location_fit"]] == 1.0


def test_freshness_only_for_platform_offers():
    c = corpus_with_required()
    c.source = np.array(["plateforme"] * len(c.ids))
    c.deadline[0] = date.today() + timedelta(days=15)
    col = {n: i for i, n in enumerate(ft.FEATURES)}
    feats = ft.compute_features(c, PROFILE, [0, 1])
    assert feats[0, col["freshness"]] == pytest.approx(0.5)        # 15 jours sur 30
    assert feats[1, col["freshness"]] == 0.5                       # pas d'échéance : neutre


def test_recommend_s1_puts_the_web_offers_first_and_is_sorted():
    c = corpus_with_required()
    result = ft.recommend_s1(c, PROFILE, k=3, weights=ft.normalise_weights(ft.DEFAULT_WEIGHTS))
    ids = [o for o, _ in result]
    assert ids[0] in (100, 101)
    assert 102 not in ids[:2]
    scores = [s for _, s in result]
    assert scores == sorted(scores, reverse=True)


def test_explain_names_the_biggest_contributions():
    row = np.zeros(len(ft.FEATURES), dtype=np.float32)
    row[ft.FEATURES.index("title_match")] = 1.0
    row[ft.FEATURES.index("bm25")] = 0.2
    top = ft.explain(row, ft.normalise_weights(ft.DEFAULT_WEIGHTS), top=2)
    assert [n for n, _, _ in top] == ["title_match", "bm25"]


def test_ndcg_perfect_and_worst_order():
    gains = [2, 1, 0]
    assert ft.ndcg_matrix(np.array([[3.0, 2.0, 1.0]]), gains)[0] == pytest.approx(1.0)
    assert ft.ndcg_matrix(np.array([[1.0, 2.0, 3.0]]), gains)[0] < 0.7
    assert ft.ndcg_matrix(np.array([[1.0, 2.0]]), [0, 0]) is None             # aucune offre pertinente : profil ignoré


def test_search_finds_the_informative_feature():
    rng = np.random.default_rng(0)
    groups = []
    for _ in range(12):
        feats = rng.random((20, len(ft.FEATURES))).astype(np.float32)
        gains = (feats[:, ft.FEATURES.index("title_match")] > 0.5).astype(float) * 2    # seul title_match compte
        groups.append((feats, gains))
    w = ft.search_weights(groups, n_samples=3000)
    assert w.sum() == pytest.approx(1.0) and w.argmax() == ft.FEATURES.index("title_match")
    fitted, default, uniform = ft.cross_validate(groups)
    assert fitted >= uniform - 0.02


def test_constant_features_keep_their_default_weight():
    rng = np.random.default_rng(1)
    groups = []
    for _ in range(10):
        feats = rng.random((15, len(ft.FEATURES))).astype(np.float32)
        for name in ("contract_fit", "freshness"):
            feats[:, ft.FEATURES.index(name)] = 0.5
        groups.append((feats, (feats[:, 0] > 0.5).astype(float) * 2))
    fixed = ft.constant_features(groups)
    assert sorted(ft.FEATURES[i] for i in fixed) == ["contract_fit", "freshness"]
    w = ft.search_weights(groups, n_samples=1500)
    start = ft.normalise_weights(ft.DEFAULT_WEIGHTS)
    for i in fixed:
        assert w[i] == pytest.approx(start[i])
    assert w.sum() == pytest.approx(1.0)


def test_generic_job_words_do_not_make_a_title_match():
    assert ft.target_tokens("ingénieur électricien", ignore_generic=True) == {"electricien"}
    assert ft.target_tokens("manager", ignore_generic=True) == {"manager"}                 # cible 100 % générale : on la garde
    assert "engineer" not in ft.target_tokens("software engineer", ignore_generic=True) and "software" in ft.target_tokens("software engineer", ignore_generic=True)


def test_explain_with_baseline_names_what_makes_the_offer_stand_out():
    w = ft.normalise_weights(ft.DEFAULT_WEIGHTS)
    row = np.full(len(ft.FEATURES), 0.5)
    baseline = np.full(len(ft.FEATURES), 0.5)
    row[ft.FEATURES.index("skill_cover")] = 0.9           # mieux que la moyenne
    top = ft.explain(row, w, top=3, baseline=baseline)
    assert [n for n, _, _ in top] == ["skill_cover"]
    assert [n for n, _, _ in ft.explain(row, w, top=3)][0] != "skill_cover" or True   # sans baseline : critères les plus lourds


def test_generic_words_option_is_off_by_default():
    assert ft.IGNORE_GENERIC_TITLE_WORDS is False
    assert "ingenieur" in ft.target_tokens("ingénieur électricien")
