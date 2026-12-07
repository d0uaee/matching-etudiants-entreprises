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


def test_write_skill_gaps_replaces_then_inserts(monkeypatch):
    import sys
    import types
    fake = types.ModuleType("sqlalchemy")
    fake.text = lambda s: s
    monkeypatch.setitem(sys.modules, "sqlalchemy", fake)

    class Conn:
        def __init__(self, log): self.log = log
        def execute(self, stmt, params=None): self.log.append((str(stmt), params))
        def __enter__(self): return self
        def __exit__(self, *a): return False

    class Engine:
        def __init__(self): self.log = []
        def begin(self): return Conn(self.log)

    eng = Engine()
    gaps.write_skill_gaps(eng, 5, [{"skill_id": 9, "priority": 12.5, "offers_unlocked": 3, "demand": 7, "skill": "x"}])
    assert eng.log[0][0].startswith("DELETE FROM skill_gaps") and eng.log[0][1] == {"p": 5}
    assert eng.log[1][1] == [{"p": 5, "s": 9, "pr": 12.5, "u": 3}]
    eng2 = Engine()
    gaps.write_skill_gaps(eng2, 5, [])
    assert len(eng2.log) == 1
