import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jobs import remap_offer_ids as rm


def test_mapping_finds_same_offer_under_new_number():
    db = [(1001, "Web Developer", "Build REST APIs"), (1002, "Nurse", "Care for patients")]
    old = [(55, rm.text_key("Web Developer", "Build REST APIs")), (77, rm.text_key("Nurse", "Care for patients"))]
    mapping, ambiguous, missing = rm.build_mapping(old, db)
    assert mapping == {55: 1001, 77: 1002} and not ambiguous and not missing


def test_ambiguous_and_missing_are_reported_not_guessed():
    db = [(1, "A", "same text"), (2, "A", "same text")]
    old = [(10, rm.text_key("A", "same text")), (11, "texte inconnu")]
    mapping, ambiguous, missing = rm.build_mapping(old, db)
    assert mapping == {} and ambiguous == [10] and missing == [11]


def test_remap_column_replaces_numbers():
    table = pd.DataFrame({"profile_id": ["P01", "P01"], "offer_id": [55, 77], "note": [2, 0]})
    assert rm.remap_column(table, {55: 1001, 77: 1002})["offer_id"].tolist() == [1001, 1002]
    with pytest.raises(KeyError):
        rm.remap_column(table, {55: 1001})


def test_shared_text_all_judged_is_mapped_in_order():
    db = [(300, "A", "same"), (301, "A", "same"), (302, "A", "same")]
    key = rm.text_key("A", "same")
    mapping, ambiguous, missing = rm.build_mapping([(20, key), (10, key), (15, key)], db)
    assert mapping == {10: 300, 15: 301, 20: 302} and not ambiguous and not missing


def test_shared_text_partly_judged_stays_ambiguous():
    db = [(300, "A", "same"), (301, "A", "same"), (302, "A", "same")]
    key = rm.text_key("A", "same")
    mapping, ambiguous, missing = rm.build_mapping([(10, key)], db)
    assert mapping == {} and ambiguous == [10]


def test_diagnose_mentions_duplicates_and_candidates():
    old = [(5, rm.text_key("A", "x")), (6, rm.text_key("B", "y"))]
    visible = [(1, "A", "x"), (2, "A", "x")]
    everything = visible + [(3, "B", "y")]
    text = rm.diagnose(old, visible, everything, [5], [6])
    assert "2 candidat" in text and "doublon" in text


def _rows(n):
    return [(100 + i, f"T{i}", "d") for i in range(n)]


def test_refine_uses_order_to_pick_unique_candidate():
    # offres 100..104 uniques ; deux offres de même texte S aux numéros 102 et 110 (ancien numéro encadré par 1 et 3)
    db = [(100, "T0", "d"), (101, "T1", "d"), (102, "S", "s"), (103, "T3", "d"), (110, "S", "s"), (111, "T5", "d")]
    old = [(1, rm.text_key("T0", "d")), (2, rm.text_key("T1", "d")), (3, rm.text_key("S", "s")),
           (4, rm.text_key("T3", "d")), (5, rm.text_key("T5", "d"))]
    mapping, ambiguous, missing = rm.build_mapping(old, db)
    assert ambiguous == [3]
    mapping, ambiguous, approx, ordered = rm.refine_by_order(mapping, old, db, ambiguous)
    assert ordered and mapping[3] == 102 and not ambiguous and not approx


def test_refine_refuses_when_order_is_broken():
    db = [(100, "A", "d"), (101, "B", "d"), (102, "S", "s"), (103, "S", "s")]
    old = [(1, rm.text_key("A", "d")), (2, rm.text_key("B", "d")), (3, rm.text_key("S", "s"))]
    mapping = {1: 101, 2: 100}  # ordre inversé : incohérent
    mapping, ambiguous, approx, ordered = rm.refine_by_order(mapping, old, db, [3])
    assert not ordered and ambiguous == [3]


def test_refine_approximate_picks_smallest_free_candidate():
    db = [(100, "A", "d"), (110, "S", "s"), (111, "S", "s"), (120, "B", "d")]
    old = [(1, rm.text_key("A", "d")), (2, rm.text_key("S", "s")), (3, rm.text_key("B", "d"))]
    mapping = {1: 100, 3: 120}
    exact, left, approx, _ = rm.refine_by_order(mapping, old, db, [2])
    assert left == [2] and not approx
    mapping2, left2, approx2, _ = rm.refine_by_order(mapping, old, db, [2], approximate=True)
    assert mapping2[2] == 110 and approx2 == [2] and not left2


def test_order_violations_lists_inverted_neighbours():
    assert rm.order_violations({1: 10, 2: 20, 3: 15, 4: 30}) == [(2, 20, 3, 15)]
    assert rm.order_violations({1: 10, 2: 20}) == []


def test_anchors_ignore_a_few_outliers():
    mapping = {i: 100 + i for i in range(1, 41)}
    mapping[20] = 5  # une offre hors ordre
    anchors, outliers = rm.order_anchors(mapping)
    assert outliers == [20] and 20 not in anchors and len(anchors) == 39


def test_refine_works_despite_one_outlier():
    n = 60
    db = [(1000 + i, f"T{i}", "d") for i in range(n)] + [(1030, "x", "x")]
    db = [(1000 + i, f"T{i}", "d") for i in range(n) if i not in (30, 31)] + [(1030, "S", "s"), (1500, "S", "s")]
    old = [(i, rm.text_key(f"T{i}", "d")) for i in range(n) if i not in (30, 31)] + [(30, rm.text_key("S", "s"))]
    mapping, ambiguous, missing = rm.build_mapping(old, db)
    assert ambiguous == [30]
    mapping[10] = 1059  # écart : une offre dont le texte a un autre exemplaire resté canonique
    mapping, ambiguous, approx, ordered = rm.refine_by_order(mapping, old, db, ambiguous)
    assert ordered and mapping[30] == 1030 and not ambiguous


def test_approximate_falls_back_to_nearest_candidate_outside_bracket():
    db = [(100, "A", "d"), (150, "S", "s"), (500, "S", "s"), (120, "B", "d")]
    old = [(1, rm.text_key("A", "d")), (2, rm.text_key("S", "s")), (3, rm.text_key("B", "d"))]
    mapping = {1: 100, 3: 120}          # encadrement (100, 120) : aucun des deux candidats n'y est
    got, left, approx, _ = rm.refine_by_order(mapping, old, db, [2], approximate=True)
    assert got[2] == 150 and approx == [2] and not left
    exact, still, none, _ = rm.refine_by_order(mapping, old, db, [2])
    assert still == [2] and 2 not in exact
