"""Tests de src/skill_fallback.py (sans modèle ni base)."""
from types import SimpleNamespace

import numpy as np
import pandas as pd

from src import skill_fallback as fb
from src import extract_skills as ex


class StubNlp:
    def pipe(self, texts, batch_size=64):
        import re
        for text in texts:
            yield [SimpleNamespace(lemma_=w, is_space=False) for w in re.findall(r"[a-z0-9+#]+|[,;:]", text)]


IDX = ex.AliasIndex(pd.DataFrame([("python", 1, 0)], columns=["alias", "skill_id", "ambiguous"]))


def test_unmatched_units_keeps_only_short_lines_without_dictionary_match():
    text = "Requirements:\nPython and SQL\nArc welding of steel parts\nGreat\n" + "word " * 30
    units = fb.unmatched_units(text, IDX, StubNlp())
    assert [u for _, u in units] == ["Arc welding of steel parts"]   # « Python » trouvé, « Great » trop court, ligne de 30 mots trop longue


def test_accepted_needs_score_and_margin():
    assert fb.accepted([(1, 0.90), (2, 0.80)], 0.88, 0.05) == (1, 0.90)
    assert fb.accepted([(1, 0.90), (2, 0.89)], 0.88, 0.05) is None      # trop proche de la 2e
    assert fb.accepted([(1, 0.85), (2, 0.70)], 0.88, 0.05) is None      # score trop bas
    assert fb.accepted([], 0.5, 0.0) is None


def test_skill_texts_picks_language_label_with_fallback():
    rows = [(1, "soudure", "welding"), (2, None, "forklift"), (3, "grue", None), (4, None, None)]
    assert fb.skill_texts(rows, "en") == ([1, 2, 3], ["welding", "forklift", "grue"])
    assert fb.skill_texts(rows, "fr") == ([1, 2, 3], ["soudure", "forklift", "grue"])


def test_evaluate_rules_and_best_rule():
    rows = [{"score": 0.95, "margin": 0.05, "ok": 1}] * 20 + [{"score": 0.85, "margin": 0.01, "ok": 0}] * 20
    rules = fb.evaluate_rules(pd.DataFrame(rows))
    best = fb.best_rule(rules)
    assert best is not None and best["precision"] == 1.0 and best["verifiees"] == 20 and best["ecart"] >= 0.02
    assert fb.best_rule(fb.evaluate_rules(pd.DataFrame([{"score": 0.9, "margin": 0.1, "ok": 0}] * 30))) is None


def test_sample_by_score_covers_the_whole_scale():
    table = pd.DataFrame({"score": [0.83] * 50 + [0.87] * 50 + [0.95] * 50, "margin": 0.0, "ok": ""})
    sample = fb.sample_by_score(table, 30, 1)
    assert len(sample) == 15 and sample["score"].is_monotonic_decreasing
    assert set(sample["score"]) == {0.83, 0.87, 0.95}
    assert fb.sample_by_score(table.iloc[0:0], 30, 1).empty
