import numpy as np

from src import ablation as ab
from src import features as ft


def _groups():
    rng = np.random.default_rng(0)
    out = []
    for p in range(6):
        feats = rng.random((12, len(ft.FEATURES)))
        gains = (feats[:, ft.FEATURES.index("embedding")] > 0.5).astype(float) * 2   # seule la sémantique « sait » la vérité
        out.append((f"P{p}", feats, gains))
    return out


def test_without_group_zeroes_and_renormalises():
    w = np.full(len(ft.FEATURES), 1 / len(ft.FEATURES))
    new = ab.without_group(w, "recence")
    assert new[ft.FEATURES.index("freshness")] == 0 and abs(new.sum() - 1) < 1e-9


def test_removing_the_informative_group_hurts_more():
    w = np.full(len(ft.FEATURES), 1 / len(ft.FEATURES))
    table = ab.ablate(_groups(), w).set_index("variante")
    assert table.loc["S1 complet", "ecart"] == 0
    assert table.loc["sans semantique", "ecart"] < table.loc["sans recence", "ecart"]
    assert table.loc["sans semantique", "profils_ou_ca_baisse"] >= 4
