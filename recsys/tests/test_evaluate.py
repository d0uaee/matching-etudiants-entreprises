"""Tests de src/evaluate.py : métriques calculées à la main, petit corpus fabriqué, sans base ni modèle."""
import math

import numpy as np
import pandas as pd
import pytest
from test_retrieve import make_corpus

from src import evaluate as evl
from src import features as ft


def test_dcg_and_ndcg_by_hand():
    assert evl.dcg([2, 1]) == pytest.approx(2 / math.log2(2) + 1 / math.log2(3))
    judged = {1: 2.0, 2: 1.0, 3: 0.0}
    assert evl.ndcg_at_k([1, 2, 3], judged, 3) == pytest.approx(1.0)               # ordre idéal
    worse = evl.ndcg_at_k([3, 2, 1], judged, 3)
    assert 0 < worse < 1
    assert evl.ndcg_at_k([9, 8], judged, 3) == 0.0                                  # offres non jugées = 0
    assert evl.ndcg_at_k([1], {}, 3) == 0.0                                         # rien de pertinent : pas de division par 0


def test_precision_and_coverage():
    judged = {1: 2.0, 2: 1.0, 3: 0.0, 4: 1.0}
    ranked = [1, 2, 3, 99, 4]                                                       # 99 non jugée
    assert evl.precision_at_k(ranked, judged, 5) == pytest.approx(3 / 5)           # 1, 2, 4 (note >= 1)
    assert evl.precision_at_k(ranked, judged, 5, min_label=2.0) == pytest.approx(1 / 5)
    assert evl.coverage_at_k(ranked, judged, 5) == pytest.approx(4 / 5)
    assert evl.precision_at_k([], judged, 5) == 0.0


def test_bootstrap_and_paired_difference():
    mean, lo, hi = evl.bootstrap_ci([0.5] * 10)
    assert mean == lo == hi == pytest.approx(0.5)
    mean, lo, hi = evl.bootstrap_ci([0.1, 0.9] * 10)
    assert lo < mean < hi
    m, lo, hi, wins, losses = evl.paired_difference([0.8, 0.9, 0.7, 0.6], [0.5, 0.5, 0.5, 0.5])
    assert m == pytest.approx(0.25) and lo > 0 and wins == 4 and losses == 0
    assert evl.bootstrap_ci([])[0] != evl.bootstrap_ci([])[0]                      # nan


def test_judged_by_profile_averages_judges():
    j = pd.DataFrame({"profile_id": ["P1", "P1", "P1"], "offer_id": [5, 5, 6], "label": [2, 1, 0], "annotator": ["a", "b", "a"]})
    assert evl.judged_by_profile(j) == {"P1": {5: 1.5, 6: 0.0}}


PROFILE = {"occupation_labels": ["web developer"], "skills": {1: 3, 2: 3}, "skill_labels": ["python", "sql"],
           "embedding": np.array([1, 0, 0, 0], dtype=np.float32), "contract_prefs": {"stage"}, "country": "Morocco",
           "level_num": 0, "languages": ["en", "fr"]}


def test_system_lists_has_the_six_systems_and_valid_ids():
    c = make_corpus()
    lists = evl.system_lists(c, PROFILE, ft.normalise_weights(ft.DEFAULT_WEIGHTS), k=3)
    assert set(lists) == set(evl.SYSTEMS)
    known = {int(i) for i in c.ids}
    assert all(set(ids) <= known for ids in lists.values())
    assert all(len(ids) <= 3 for ids in lists.values())


def test_evaluate_and_summarise():
    c = make_corpus()
    lists = {"P1": {"S1": [100, 101, 102], "FUS": [102, 101, 100]}, "P2": {"S1": [100, 101, 102], "FUS": [102, 101, 100]}}
    judged = {"P1": {100: 2.0, 101: 1.0, 102: 0.0}, "P2": {100: 2.0, 101: 1.0, 102: 0.0}}
    per = evl.evaluate(lists, judged, c)
    assert set(per["systeme"]) == {"S1", "FUS"} and {"diversite", "titres_distincts"} <= set(per.columns)
    means, comparisons = evl.summarise(per, systems=("S1", "FUS"))
    assert means.set_index("systeme").loc["S1", "ndcg5"] > means.set_index("systeme").loc["FUS", "ndcg5"]
    row = comparisons[comparisons["comparaison"].str.startswith("S1 - FUS")].iloc[0]
    assert row["difference"] > 0 and row["profils_ou_gagne"] == 2


def test_by_segment_and_worst():
    import pandas as pd
    from src import evaluate as e
    df = pd.DataFrame([
        {"systeme": s, "profile_id": p, "ndcg5": v, "p5": v, "p5_strict": v, "couverture10": 1.0}
        for s in ("B3", "S1") for p, v in (("P1", 0.2), ("P2", 0.8), ("P3", 0.6))])
    table = e.by_segment(df, {"P1": "a", "P2": "a", "P3": "b"}, systems=("B3", "S1"))
    assert table.loc["a", "profils"] == 2 and abs(table.loc["a", "S1"] - 0.5) < 1e-9
    assert list(e.worst_profiles(df, "S1", 2)["profile_id"]) == ["P1", "P3"]
