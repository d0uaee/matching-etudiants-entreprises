import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jobs import extract_offer_skills as job


def test_ids_to_encode_merges_without_duplicates():
    assert job.ids_to_encode([5, 3], [3, 9]) == [3, 5, 9]
    assert job.ids_to_encode([], []) == []


def test_refresh_only_when_a_published_offer_was_processed():
    assert job.needs_profile_refresh([(1, "brouillon"), (2, "publiee")]) is True
    assert job.needs_profile_refresh([(1, "brouillon"), (2, "en_attente")]) is False
    assert job.needs_profile_refresh([]) is False
