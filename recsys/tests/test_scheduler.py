import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jobs import scheduler as sc

R, E, G = "jobs.recompute_profiles", "jobs.extract_offer_skills", "jobs.refresh_gaps"


def test_at_start_recompute_and_extract_run_but_not_refresh():
    assert sc.due_jobs(1000.0, {}, started=1000.0) == [R, E]


def test_recompute_every_two_minutes_extract_every_ten():
    last = {R: 1000.0, E: 1000.0}
    assert sc.due_jobs(1100.0, last, started=1000.0) == []
    assert sc.due_jobs(1120.0, last, started=1000.0) == [R]
    assert sc.due_jobs(1600.0, last, started=1000.0) == [R, E]


def test_refresh_gaps_waits_one_week_from_start():
    week = 7 * 24 * 3600
    last = {R: 0.0 + week - 1, E: 0.0 + week - 1}
    assert G not in sc.due_jobs(week - 1, last, started=0.0)
    assert G in sc.due_jobs(week, {R: week, E: week}, started=0.0)


def test_every_job_has_a_module_in_the_jobs_package():
    for module, _, _ in sc.JOBS:
        assert (Path(__file__).resolve().parents[1] / (module.replace(".", "/") + ".py")).exists()
