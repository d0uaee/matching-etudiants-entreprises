"""Tests de src/embeddings.py (sans modèle ni base). Le test avec le vrai modèle est ignoré s'il n'est pas installé."""
import math

import numpy as np
import pytest

from src import embeddings as em


def test_idf_rare_skill_weighs_more():
    assert em.idf_weight(1000, 0) > em.idf_weight(1000, 10) > em.idf_weight(1000, 1000)
    assert em.idf_weight(1000, 999) == pytest.approx(math.log(1001 / 1000) + 1)
    assert em.idf_weight(1000, 1000) == pytest.approx(1 + math.log(1001 / 1001))      # = 1 : le poids minimal


def test_idf_weights_cover_all_skills():
    w = em.idf_weights(100, {1: 50}, [1, 2])
    assert set(w) == {1, 2} and w[2] > w[1]


def test_build_offer_matrix_and_profile_vector():
    weights = {10: 2.0, 20: 1.0, 30: 3.0}
    m = em.build_offer_matrix([(1, 10), (1, 20), (2, 30), (3, 99)], [1, 2], [10, 20, 30], weights)
    assert m.shape == (2, 3) and m.toarray().tolist() == [[2.0, 1.0, 0.0], [0.0, 0.0, 3.0]]
    v = em.profile_vector([10, 30, 777], [10, 20, 30], weights)
    assert (m @ v.T).toarray().ravel().tolist() == [4.0, 9.0]       # 2*2  et  3*3 : le produit mesure les compétences communes pondérées


def test_texts_have_expected_prefixes_and_are_cut():
    assert em.offer_text("Dev", "x" * 5000).startswith("passage: Dev. ") and len(em.offer_text("Dev", "x" * 5000)) < 1600
    assert em.profile_text(["web developer"], ["Python", "SQL"], ["Intern"]) == "query: web developer. Python, SQL. Intern"
    assert em.profile_text([], [], []) == "query: "


def test_bytes_roundtrip():
    v = np.random.rand(384).astype(np.float32)
    assert np.array_equal(em.from_bytes(em.to_bytes(v)), v)
    assert len(em.to_bytes(v)) == 384 * 4


def test_real_model_similarity():
    pytest.importorskip("sentence_transformers")
    model = em.load_model()
    a, b, c = em.encode(model, ["query: développeur web", "query: web developer", "query: infirmier"])
    assert float(a @ a) == pytest.approx(1.0, abs=1e-4)
    assert float(a @ b) > float(a @ c)
