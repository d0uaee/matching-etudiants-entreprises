import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jobs import export_retraining as ex


def row(id, kind, action, day, **kw):
    base = {"id": id, "kind": kind, "action": action, "offer_id": 10, "profile_id": None, "skill_id": None,
            "old_value": None, "new_value": None, "confidence_shown": None, "engine_version": None,
            "created_at": datetime(2026, 12, day)}
    base.update(kw)
    return base


def test_labels_for_each_kind():
    rows = [row(1, "pertinence", "pertinent", 1, profile_id=3, confidence_shown=0.8),
            row(2, "pertinence", "non_pertinent", 1, profile_id=4, offer_id=11),
            row(3, "skill_offre", "ajouter", 1, skill_id=7),
            row(4, "skill_offre", "retirer", 1, skill_id=8),
            row(5, "metier_offre", "remplacer", 1, old_value="a", new_value="b")]
    pert, skills, metiers, ignored = ex.build_datasets(rows)
    assert sorted(r["label"] for r in pert) == [0, 1]
    assert sorted(r["label"] for r in skills) == [0, 1]
    assert metiers == [{"offer_id": 10, "old_value": "a", "new_value": "b"}]
    assert ignored == 0


def test_latest_correction_wins():
    rows = [row(1, "pertinence", "pertinent", 1, profile_id=3),
            row(2, "pertinence", "non_pertinent", 5, profile_id=3)]
    pert, _, _, _ = ex.build_datasets(rows)
    assert len(pert) == 1 and pert[0]["label"] == 0


def test_same_day_uses_higher_id():
    rows = [row(9, "skill_offre", "retirer", 2, skill_id=7), row(4, "skill_offre", "ajouter", 2, skill_id=7)]
    _, skills, _, _ = ex.build_datasets(rows)
    assert skills[0]["label"] == 0


def test_inconsistent_rows_are_ignored_and_counted():
    rows = [row(1, "pertinence", "pertinent", 1),                       # pas de profil
            row(2, "skill_offre", "pertinent", 1, skill_id=7),          # action qui ne va pas avec le type
            row(3, "metier_offre", "remplacer", 1),                     # pas de nouveau métier
            row(4, "skill_offre", "ajouter", 1)]                        # pas de compétence
    pert, skills, metiers, ignored = ex.build_datasets(rows)
    assert (pert, skills, metiers) == ([], [], []) and ignored == 4


def test_write_csv_has_header_even_when_empty(tmp_path):
    path = tmp_path / "x.csv"
    ex.write_csv(path, ex.SKILL_COLUMNS, [])
    assert path.read_text(encoding="utf-8").strip() == "offer_id,skill_id,label"
