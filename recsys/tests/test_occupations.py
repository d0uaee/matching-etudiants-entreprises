"""Tests de src/occupations.py (sans modèle ni base : des petits vecteurs inventés).
Lancer depuis recsys/ : python -m pytest tests -v"""
import numpy as np
import pandas as pd

from src import occupations as occ


def test_normalize_title_removes_noise():
    assert occ.normalize_title("Senior Data Engineer - Remote (US)") == "senior data engineer"
    assert occ.normalize_title("Sales Associate | Part Time") == "sales associate"
    assert occ.normalize_title("Infirmier (H/F)  ") == "infirmier"
    assert occ.normalize_title("C++ Developer") == "c++ developer"
    assert occ.normalize_title("Front-End Developer") == "front-end developer"   # tiret sans espaces : gardé
    assert occ.normalize_title("(Remote)") == "(remote)"                          # rien d'autre : on garde l'original


def test_match_key_drops_seniority_but_keeps_the_job():
    assert occ.match_key("Senior Software Engineer - NY") == "software engineer"
    assert occ.match_key("Jr. Accountant") == "accountant"
    assert occ.match_key("Accountant II") == "accountant"
    assert occ.match_key("Senior") == "senior"                  # rien d'autre : on garde le mot
    assert occ.match_key("Staff Accountant") == "staff accountant"


def test_group_titles_counts_distinct_normalized_titles():
    by_id, counts = occ.group_titles([(1, "Data Engineer - NY"), (2, "Senior data engineer"), (3, "Nurse")])
    assert by_id == {1: "data engineer", 2: "data engineer", 3: "nurse"}
    assert counts == {"data engineer": 2, "nurse": 1}


def test_build_occupation_texts_gives_one_owner_per_text_and_skips_duplicates():
    rows = [{"id": 7, "label_en": "nurse", "label_fr": "infirmier", "alt_labels": '["infirmière", "Nurse"]'},
            {"id": 8, "label_en": "cook", "label_fr": "cook", "alt_labels": None}]
    texts, owners = occ.build_occupation_texts(rows)
    assert texts == ["nurse", "infirmier", "cook"] and owners == [7, 7, 8]
    texts, owners = occ.build_occupation_texts(rows, with_alts=True)
    assert texts == ["nurse", "infirmier", "infirmière", "cook"] and owners == [7, 7, 7, 8]


def test_best_matches_returns_distinct_occupations_sorted_by_similarity():
    occ_vecs = np.array([[1, 0, 0], [0.9, 0.1, 0], [0, 1, 0], [0, 0, 1]], dtype=np.float32)
    occ_vecs /= np.linalg.norm(occ_vecs, axis=1, keepdims=True)
    owners = [10, 10, 20, 30]           # deux textes pour le métier 10
    titles = np.array([[1, 0, 0], [0, 0.2, 1]], dtype=np.float32)
    titles /= np.linalg.norm(titles, axis=1, keepdims=True)
    first, second = occ.best_matches(titles, occ_vecs, owners, top_k=3, chunk=1)
    assert [o for o, _ in first] == [10, 20, 30]             # le métier 10 n'apparaît qu'une fois
    assert first[0][1] > 0.99
    assert second[0][0] == 30 and second[0][1] > first[1][1]


def test_build_mapping_fills_three_ranks_and_sorts_by_frequency():
    counts = {"nurse": 5, "cook": 9}
    matches = [[(7, 0.91), (8, 0.80)], [(8, 0.77)]]
    mapping = occ.build_mapping(counts, matches, ["nurse", "cook"], {7: "nurse", 8: "cook"})
    assert list(mapping["title"]) == ["cook", "nurse"]
    nurse = mapping[mapping["title"] == "nurse"].iloc[0]
    assert nurse["occ1_label"] == "nurse" and nurse["conf1"] == 0.91 and nurse["occ2_label"] == "cook"
    assert pd.isna(nurse["occ3_id"])


def _mapping():
    return pd.DataFrame({"title": ["a", "b", "c", "d"], "n_offers": [10, 10, 10, 10],
                         "conf1": [0.95, 0.86, 0.80, 0.70]})


def test_sample_is_reproducible_and_has_empty_ok_column():
    mapping = pd.DataFrame({"title": [f"t{i}" for i in range(30)], "n_offers": 1, "occ1_label": "x",
                            "conf1": 0.8, "occ2_label": "y", "occ3_label": "z"})
    one, two = occ.sample_titles(mapping, 10), occ.sample_titles(mapping, 10)
    assert list(one["title"]) == list(two["title"]) and len(one) == 10
    assert (one["ok"] == "").all()


def test_evaluate_thresholds_precision_and_coverage():
    reviewed = pd.DataFrame({"title": ["a", "b", "c", "d"], "ok": [1, 1, 0, 0]})
    table = occ.evaluate_thresholds(_mapping(), reviewed, [0.75, 0.85, 0.90])
    by = table.set_index("seuil")
    assert by.loc[0.75, "titres_verifies_gardes"] == 3 and abs(by.loc[0.75, "precision"] - 0.667) < 0.001
    assert by.loc[0.85, "precision"] == 1.0 and by.loc[0.85, "offres_rattachees_%"] == 50.0
    assert by.loc[0.90, "titres_rattaches_%"] == 25.0


def test_evaluate_ignores_unreviewed_rows_and_suggests_lowest_good_threshold():
    reviewed = pd.DataFrame({"title": ["a", "b", "c", "d"], "ok": [1, 1, "", 0]})
    table = occ.evaluate_thresholds(_mapping(), reviewed, [0.75, 0.85])
    assert table.set_index("seuil").loc[0.75, "titres_verifies_gardes"] == 2   # c non vérifié, d sous le seuil
    assert occ.suggest_threshold(table, 0.80, min_kept=1) == 0.75
    assert occ.suggest_threshold(table, 0.80, min_kept=5) is None


def test_evaluate_rules_margin_improves_precision():
    mapping = pd.DataFrame({"title": ["a", "b", "c", "d"], "n_offers": [10, 10, 10, 10],
                            "conf1": [0.95, 0.93, 0.93, 0.93], "conf2": [0.80, 0.92, 0.91, None]})
    reviewed = pd.DataFrame({"title": ["a", "b", "c", "d"], "ok": [1, 0, 0, 1]})
    table = occ.evaluate_rules(mapping, reviewed, floors=[0.90], margins=[0.0, 0.05])
    by = table.set_index("ecart_min")
    assert by.loc[0.0, "precision"] == 0.5 and by.loc[0.0, "offres_rattachees_%"] == 100.0
    assert by.loc[0.05, "titres_verifies_gardes"] == 2 and by.loc[0.05, "precision"] == 1.0   # a et d (sans 2e métier)
    assert by.loc[0.05, "offres_rattachees_%"] == 50.0
    best = occ.suggest_rule(table, 0.8, min_kept=2)
    assert best["ecart_min"] == 0.05
    assert occ.suggest_rule(table, 0.99, min_kept=3) is None   # aucune règle n'a 3 titres vérifiés à 99 %


def test_stale_review_detects_changed_proposals():
    mapping = pd.DataFrame({"title": ["a", "b"], "occ1_label": ["x", "NEW"]})
    reviewed = pd.DataFrame({"title": ["a", "b"], "occ1_label": ["x", "y"], "ok": [1, 0]})
    assert occ.stale_review(mapping, reviewed) == 1


def _big_mapping():
    return pd.DataFrame({
        "title": [f"t{i}" for i in range(20)], "n_offers": 1, "occ1_label": "x", "occ2_label": "y", "occ3_label": "z",
        "conf1": [0.95] * 10 + [0.80] * 10, "conf2": [0.90] * 5 + [0.93] * 5 + [0.5] * 10})


def test_accepted_titles_applies_score_and_margin():
    kept = occ.accepted_titles(_big_mapping(), 0.86, 0.03)
    assert set(kept["title"]) == {f"t{i}" for i in range(5)}


def test_holdout_sample_excludes_already_reviewed_and_non_accepted():
    sample = occ.holdout_sample(_big_mapping(), ["t0", "t1"], 0.86, 0.03, n=10)
    assert set(sample["title"]) == {"t2", "t3", "t4"}
    assert (sample["ok"] == "").all()


def test_wilson_interval_is_wide_for_small_samples_and_contains_the_estimate():
    low, high = occ.wilson_interval(13, 16)
    assert 0.5 < low < 0.813 < high < 0.97
    low2, high2 = occ.wilson_interval(130, 160)
    assert (high2 - low2) < (high - low)
    assert occ.wilson_interval(0, 0) == (None, None)


def test_holdout_result_counts_only_reviewed_rows_and_weights_by_offers():
    holdout = pd.DataFrame({"title": ["a", "b", "c"], "n_offers": [3, 1, 5], "ok": ["1", "0", ""]})
    result = occ.holdout_result(holdout)
    assert result["titres_verifies"] == 2 and result["bons"] == 1 and result["precision"] == 0.5
    assert result["precision_ponderee_offres"] == 0.75
