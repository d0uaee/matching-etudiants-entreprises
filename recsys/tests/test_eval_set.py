"""Tests de src/eval_set.py (sans base ni modèle)."""
import numpy as np
import pandas as pd
import pytest

from src import eval_set as ev


def test_weighted_kappa_known_values():
    assert ev.weighted_kappa([0, 1, 2, 2, 1], [0, 1, 2, 2, 1]) == pytest.approx(1.0)
    assert ev.weighted_kappa([0, 0, 2, 2], [2, 2, 0, 0]) < 0                      # accord pire que le hasard
    near = ev.weighted_kappa([0, 1, 2, 0, 1, 2], [0, 1, 2, 1, 2, 2])             # petits écarts d'un point
    far = ev.weighted_kappa([0, 1, 2, 0, 1, 2], [0, 1, 2, 2, 0, 2])               # écarts de deux points : plus lourds
    assert far < near < 1
    assert np.isnan(ev.weighted_kappa([1, 1, 1], [1, 1, 1]))                      # un seul niveau utilisé : kappa indéfini


def test_kappa_between_uses_only_common_judgments():
    a = pd.DataFrame({"profile_id": ["P1"] * 3, "offer_id": [1, 2, 3], "label": [0, 1, 2]})
    b = pd.DataFrame({"profile_id": ["P1"] * 3, "offer_id": [2, 3, 4], "label": [1, 2, 0]})
    value, n = ev.kappa_between(a, b)
    assert n == 2
    assert len(ev.disagreements(a, pd.DataFrame({"profile_id": ["P1"], "offer_id": [1], "label": [2]}))) == 1


def test_read_judgments_ignores_blank_and_invalid(tmp_path):
    path = tmp_path / "annotations_x.csv"
    pd.DataFrame({"profile_id": ["P1", "P1", "P1"], "offer_id": [1, 2, 3], "note": ["2", "", "7"]}).to_csv(path, index=False)
    assert ev.read_judgments(path)["label"].tolist() == [2]


def test_split_is_stratified_and_reproducible():
    profiles = pd.read_csv(ev.PROFILES_CSV, keep_default_na=False)
    split = ev.split_profiles(profiles)
    counts = split.groupby(["segment", "split"]).size().unstack(fill_value=0)
    assert counts["test"].to_dict() == ev.TEST_PER_SEGMENT and counts["test"].sum() == 20 and counts["dev"].sum() == 30
    assert split.equals(ev.split_profiles(profiles))


def test_profiles_file_matches_the_plan():
    profiles = pd.read_csv(ev.PROFILES_CSV, keep_default_na=False)
    assert len(profiles) == 50 and profiles["profile_id"].is_unique
    assert profiles["segment"].value_counts().to_dict() == {"informatique": 12, "donnees": 10, "gestion": 8, "ingenierie": 8, "commerce": 6, "autres": 6}
    assert (profiles["summary"].str.len() > 60).all()


def test_build_pool_dedupes_caps_shuffles_and_hides_systems():
    rankings = {"B1": list(range(1, 11)), "B2": list(range(5, 15)), "B3": list(range(8, 18)), "FUS": list(range(20, 30))}
    pool = ev.build_pool(rankings, cap=15, seed=1)
    ids = [o for o, _ in pool]
    assert len(ids) == len(set(ids)) == 15
    assert 8 in ids and 9 in ids                                                  # offres proposées par plusieurs systèmes : gardées en priorité
    assert ids != sorted(ids)                                                     # mélangées
    assert pool == ev.build_pool(rankings, cap=15, seed=1)                        # reproductible


def test_pool_tables_do_not_leak_system_names():
    from tests.test_retrieve import make_corpus
    corpus = make_corpus()
    row = {"profile_id": "P01", "targets": "web developer", "summary": "Python developer"}
    judge, key = ev.pool_tables(row, [(100, {"B1": 1, "B3": 4}), (102, {"FUS": 2})], corpus, {1: "Python", 2: "SQL", 3: "Nursing", 4: "Spark"})
    assert "systemes" not in judge[0] and not any(s in str(judge) for s in ("B1", "B3", "FUS"))
    assert key[0]["systemes"] == "B1:1|B3:4" and judge[0]["competences_offre"] == "Python ; SQL"
