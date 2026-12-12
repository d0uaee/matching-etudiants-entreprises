import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import confidence as cf


def synthetic(n=4000, a=6.0, b=-3.0, seed=0):
    rng = np.random.default_rng(seed)
    x = rng.uniform(0, 1, n)
    y = (rng.uniform(0, 1, n) < cf._sigmoid(a * x + b)).astype(float)
    return x, y


def test_fit_recovers_the_true_curve():
    x, y = synthetic()
    a, b = cf.fit_platt(x, y)
    assert abs(a - 6.0) < 0.6 and abs(b + 3.0) < 0.4


def test_calibrated_beats_raw_score_on_brier_and_ece():
    x, y = synthetic(b=-4.5)     # ici la note brute annonce beaucoup trop de pertinence
    a, b = cf.fit_platt(x, y)
    calibrated = np.array([cf.calibrate(s, a, b) for s in x])
    assert cf.brier(calibrated, y) < cf.brier(x, y)
    assert cf.ece(calibrated, y) < 0.03 < cf.ece(x, y) - 0.05


def test_confidence_increases_with_score():
    x, y = synthetic()
    a, b = cf.fit_platt(x, y)
    values = [cf.calibrate(s, a, b) for s in (0.1, 0.4, 0.7, 0.95)]
    assert values == sorted(values) and 0 < values[0] < values[-1] < 1


def test_fit_refuses_one_class_or_few_points():
    with pytest.raises(ValueError):
        cf.fit_platt(np.linspace(0, 1, 50), np.ones(50))
    with pytest.raises(ValueError):
        cf.fit_platt([0.1, 0.9], [0, 1])


def test_reliability_table_counts_everything():
    p = np.array([0.05, 0.25, 0.45, 0.65, 0.85, 1.0])
    rows = cf.reliability_table(p, np.array([0, 0, 1, 1, 1, 1]))
    assert sum(r["n"] for r in rows) == 6


def test_band_thresholds():
    assert cf.band(0.9) == "elevee" and cf.band(0.5) == "moyenne" and cf.band(0.1) == "faible" and cf.band(None) is None


def test_missing_params_file_gives_none(tmp_path):
    assert cf.confidence_for(0.5, tmp_path / "absent.json") is None


def test_params_file_is_used(tmp_path):
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"a": 4.0, "b": -2.0}))
    assert cf.confidence_for(0.5, path) == 0.5
    assert cf.confidence_for(1.0, path) > cf.confidence_for(0.2, path)
