"""Tests de jobs/recompute_profiles.py : la logique de traitement, sans base."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jobs import recompute_profiles as job


def test_process_continues_after_a_failing_profile():
    written, done = [], []

    def compute(pid):
        if pid == 2:
            raise ValueError("profil cassé")
        return [f"liste-{pid}"]

    ok, errors = job.process([(1, 5), (2, 1), (3, None)], compute, lambda pid, recs: written.append((pid, recs)),
                             lambda pid, version: done.append((pid, version)))
    assert ok == 2 and [e[0] for e in errors] == [2] and "profil cassé" in errors[0][1]
    assert written == [(1, ["liste-1"]), (3, ["liste-3"])]
    assert done == [(1, 5), (3, None)]                     # le profil en erreur garde son drapeau à 1


def test_failed_write_does_not_clear_the_flag():
    done = []

    def bad_write(pid, recs):
        raise RuntimeError("écriture refusée")

    ok, errors = job.process([(7, 1)], lambda pid: [], bad_write, lambda pid, version: done.append(pid))
    assert ok == 0 and len(errors) == 1 and done == []


def test_exit_codes():
    assert job.exit_code([]) == job.EXIT_OK == 0
    assert job.exit_code([(1, "x")]) == job.EXIT_ERRORS == 1
    assert job.EXIT_SCHEMA == 2


def test_nothing_pending_is_fine():
    assert job.process([], lambda pid: [], lambda *a: None, lambda *a: None) == (0, [])
