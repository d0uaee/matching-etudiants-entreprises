import numpy as np

from src import gaps
from tests.test_retrieve import make_corpus


def _profile(skills):
    return {"occupation_labels": ["web developer"], "skill_labels": [], "skills": {s: 3 for s in skills},
            "embedding": np.array([1, 0, 0, 0], dtype=np.float32), "country": "morocco", "languages": ["fr", "en"], "level_num": 1}


def test_gaps_only_propose_missing_skills_and_never_crash():
    corpus = make_corpus()
    weights = np.ones(11, dtype=np.float32) / 11
    result = gaps.skill_gaps(corpus, _profile([1]), weights=weights)
    assert all(g["skill_id"] != 1 for g in result)
    assert all(g["offers_unlocked"] >= 0 and g["demand"] > 0 for g in result)
    keys = [(-g["offers_unlocked"], -g["priority"]) for g in result]
    assert keys == sorted(keys)


def test_gaps_empty_when_no_candidate():
    corpus = make_corpus()
    weights = np.ones(11, dtype=np.float32) / 11
    profile = _profile([1])
    profile["contract_prefs"] = {"contrat inexistant"}
    assert gaps.skill_gaps(corpus, profile, weights=weights) == []


def test_generic_skills_are_not_proposed():
    corpus = make_corpus()
    weights = np.ones(11, dtype=np.float32) / 11
    labels = {1: "python", 2: "communication", 3: "docker", 4: "kubernetes"}
    result = gaps.skill_gaps(corpus, _profile([1]), labels=labels, weights=weights)
    assert "communication" not in [g["skill"] for g in result]
