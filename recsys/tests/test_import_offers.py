"""Tests de jobs/import_offers.py. Lancer depuis recsys/ :  python -m pytest tests -v

On n'utilise pas MySQL ici : MemoryWriter imite la table job_offers (clé unique
(source, external_id), mise à jour du titre et de la description seulement). Ce qui est
testé, c'est la logique du script : périmètre, tirage, doublons, comptage, relance.
Les requêtes SQL elles-mêmes se vérifient sur la vraie base (voir le guide d'import).
"""
from datetime import datetime

import pandas as pd
import pytest

from jobs import import_offers as imp

REFERENCE = datetime(2024, 4, 20, 0, 26, 56)
SOURCE = "kaggle_linkedin"
LONG = "We are hiring a motivated professional to join our growing team and work on {}. "


@pytest.fixture(autouse=True)
def no_langdetect(monkeypatch):
    """Les tests ne dépendent pas de langdetect (lent, et déjà testé dans test_normalize)."""
    monkeypatch.setattr("src.normalize.detect_lang", lambda text: "en")


@pytest.fixture
def files(tmp_path):
    """30 offres. Périmètre « IT » = job_id impairs (15 offres).

    - 5 et 7 : même titre, entreprise, lieu et description  -> doublon
    - 9 : description trop courte ; 11 : titre vide         -> rejetées
    - 999 est dans job_skills.csv mais pas dans postings.csv (orphelin)
    """
    rows = []
    for i in range(1, 31):
        rows.append({
            "job_id": str(i), "company_name": f"Company {i}", "title": f"Title {i}",
            "description": LONG.format(f"project number {i}") * 4, "location": "Austin, TX",
            "formatted_work_type": "Full-time", "formatted_experience_level": "Entry level",
            "remote_allowed": None, "listed_time": "1713000000000", "expiry": "1720000000000",
            "job_posting_url": f"https://example.com/{i}",
        })
    rows[6].update(company_name="Company 5", title="Title 5", description=rows[4]["description"])
    rows[8]["description"] = "trop court"
    rows[10]["title"] = ""
    postings = tmp_path / "postings.csv"
    pd.DataFrame(rows).to_csv(postings, index=False)

    skills = [{"job_id": i, "skill_abr": "IT" if i % 2 else "HR"} for i in range(1, 31)]
    skills.append({"job_id": 999, "skill_abr": "IT"})
    skills_path = tmp_path / "job_skills.csv"
    pd.DataFrame(skills).to_csv(skills_path, index=False)
    return postings, skills_path


class MemoryWriter:
    """Imite job_offers et import_batches, sans MySQL."""

    def __init__(self):
        self.rows = {}
        self.batches = []
        self.fail_on_upsert = False

    def start_batch(self, source, file_name):
        self.batches.append({"status": "running"})
        return len(self.batches) - 1

    def finish_batch(self, batch_id, status, counters, reasons, error):
        self.batches[batch_id].update(status=status, counters=dict(counters),
                                      reasons=dict(reasons), error=error)

    def load_seen_hashes(self, source):
        seen = {}
        for (src, ext), row in self.rows.items():
            if src == source and row["status"] != "doublon":
                seen.setdefault(row["dedupe_hash"], ext)
        return seen

    def existing_ids(self, source, external_ids):
        return {i for i in external_ids if (source, i) in self.rows}

    def upsert(self, records):
        if self.fail_on_upsert:
            raise RuntimeError("base indisponible")
        for r in records:
            key = (r["source"], r["external_id"])
            if key in self.rows:  # ON DUPLICATE KEY UPDATE : titre et description seulement
                self.rows[key]["title"] = r["title"]
                self.rows[key]["description"] = r["description"]
            else:
                self.rows[key] = dict(r)


def run(files, writer, limit=0, seed=42, categories=("IT",)):
    postings, skills = files
    return imp.run_import(postings, skills, writer, SOURCE, limit, list(categories), seed,
                          REFERENCE, chunksize=7, log=lambda message: None)


# --- Choix des offres ------------------------------------------------------
def test_select_keeps_only_perimeter_and_ignores_orphans(files):
    postings, skills = files
    selected = imp.select_job_ids(postings, skills, ["IT"], 0, 42)
    assert selected == set(range(1, 31, 2))   # impairs seulement ; 999 (orphelin) exclu


def test_select_without_perimeter_takes_everything(files):
    postings, skills = files
    assert imp.select_job_ids(postings, skills, None, 0, 42) == set(range(1, 31))


def test_select_is_reproducible_and_small_import_is_subset_of_big_one(files):
    postings, skills = files
    small = imp.select_job_ids(postings, skills, ["IT"], 4, 42)
    big = imp.select_job_ids(postings, skills, ["IT"], 9, 42)
    assert len(small) == 4 and len(big) == 9
    assert small <= big
    assert small == imp.select_job_ids(postings, skills, ["IT"], 4, 42)
    assert small != imp.select_job_ids(postings, skills, ["IT"], 4, 7)  # autre graine, autre tirage


# --- Premier import --------------------------------------------------------
def test_first_run_counts_and_rejection_reasons(files):
    writer = MemoryWriter()
    counters, reasons, stats = run(files, writer)
    assert counters["read"] == 15
    assert counters["rejected"] == 2
    assert dict(reasons) == {"description_trop_courte": 1, "titre_vide": 1}
    assert counters["inserted"] == 13 and counters["updated"] == 0
    assert counters["read"] == counters["inserted"] + counters["updated"] + counters["rejected"]
    assert len(writer.rows) == 13
    assert writer.batches[0]["status"] == "done"
    assert writer.batches[0]["reasons"] == {"description_trop_courte": 1, "titre_vide": 1}


def test_duplicate_is_kept_but_marked_and_first_one_stays_visible(files):
    writer = MemoryWriter()
    run(files, writer)
    assert writer.rows[(SOURCE, "5")]["status"] != "doublon"
    assert writer.rows[(SOURCE, "7")]["status"] == "doublon"
    assert writer.rows[(SOURCE, "5")]["dedupe_hash"] == writer.rows[(SOURCE, "7")]["dedupe_hash"]
    assert [r["status"] for r in writer.rows.values()].count("doublon") == 1


def test_statuses_use_the_reference_date(files):
    writer = MemoryWriter()
    run(files, writer)
    # expiry = 1720000000000 ms = 03/07/2024, après la date de référence -> publiée
    assert writer.rows[(SOURCE, "1")]["status"] == "publiee"


# --- Relance ---------------------------------------------------------------
def test_second_run_inserts_nothing(files):
    """Critère « terminé quand » du plan A3."""
    writer = MemoryWriter()
    run(files, writer)
    counters, _, _ = run(files, writer)
    assert counters["inserted"] == 0
    assert counters["updated"] == 13
    assert len(writer.rows) == 13
    assert [b["status"] for b in writer.batches] == ["done", "done"]
    statuses = [r["status"] for r in writer.rows.values()]
    assert statuses.count("doublon") == 1   # la relance ne crée pas de second doublon


def test_small_import_then_big_import_never_leaves_two_visible_duplicates(files):
    writer = MemoryWriter()
    run(files, writer, limit=6)
    run(files, writer, limit=0)
    assert len(writer.rows) == 13
    visible = [r["dedupe_hash"] for r in writer.rows.values() if r["status"] != "doublon"]
    assert len(visible) == len(set(visible)) == 12
    assert [r["status"] for r in writer.rows.values()].count("doublon") == 1


# --- Échec -----------------------------------------------------------------
def test_failed_run_is_recorded_and_error_is_raised(files):
    writer = MemoryWriter()
    writer.fail_on_upsert = True
    with pytest.raises(RuntimeError):
        run(files, writer)
    assert writer.batches[0]["status"] == "failed"
    assert "base indisponible" in writer.batches[0]["error"]
