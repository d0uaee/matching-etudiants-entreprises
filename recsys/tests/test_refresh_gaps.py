import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jobs import refresh_gaps as rg


def test_summary_line_mentions_all_counts():
    line = rg.summary_line(48026, 2068, 3, 12.34)
    assert "2068" in line and "48026" in line and "3 profil" in line and "12.3 s" in line


def test_lock_name_is_distinct_from_other_jobs():
    from jobs import extract_offer_skills as ex
    from jobs import recompute_profiles as rp
    assert len({rg.LOCK_NAME, ex.LOCK_NAME, rp.LOCK_NAME}) == 3
