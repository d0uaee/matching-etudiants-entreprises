"""Tests de src/normalize.py. Lancer depuis le dossier recsys/ :  python -m pytest tests -v"""
from datetime import datetime

import pytest

from src.normalize import (
    clean_text,
    dedupe_hash,
    detect_lang,
    map_contract,
    map_level,
    map_remote,
    ms_to_datetime,
    parse_location,
    prepare_offer,
)

REFERENCE = datetime(2024, 4, 20, 0, 26, 56)


# --- Les trois tests demandés par le plan (A3, point 9) --------------------
def test_clean_text_removes_html_and_decodes_entities():
    raw = "<p>Join <b>Acme</b> &amp; grow</p><ul><li>Python</li><li>SQL</li></ul>"
    assert clean_text(raw) == "Join Acme & grow Python SQL"


def test_detect_lang_english_and_french():
    pytest.importorskip("langdetect")
    assert detect_lang("We are looking for a software engineer to join our team and build web applications.") == "en"
    assert detect_lang("Nous recherchons un ingénieur logiciel pour rejoindre notre équipe et développer des applications web.") == "fr"


def test_dedupe_hash_is_identical_for_near_identical_offers():
    a = dedupe_hash("Data Analyst", "Acme Corp", "Austin, TX", "<p>We are hiring a Data Analyst.</p>")
    b = dedupe_hash("  data analyst ", "ACME corp", "austin, tx", "We are   hiring a data analyst.")
    assert a == b
    assert len(a) == 40
    assert a != dedupe_hash("Data Engineer", "Acme Corp", "Austin, TX", "We are hiring a Data Analyst.")


# --- Tests supplémentaires -------------------------------------------------
def test_clean_text_keeps_comparison_signs_and_handles_missing():
    assert clean_text("experience < 5 ans et salaire > 30k") == "experience < 5 ans et salaire > 30k"
    assert clean_text(None) == ""
    assert clean_text(float("nan")) == ""


def test_map_contract():
    assert map_contract("Internship") == "stage"
    assert map_contract("Full-time") == "CDI"
    assert map_contract("Contract") == "CDD"
    assert map_contract("Part-time") is None
    assert map_contract(None) is None


def test_map_level_uses_label_then_description():
    assert map_level("Entry level") == 1
    assert map_level("Mid-Senior level") == 2
    assert map_level(None, "We need 5 years of experience in sales") == 2
    assert map_level(None, "3+ years experience with Python") == 2
    assert map_level(None, "2 ans d'expérience minimum") == 1
    assert map_level(None, "no requirement here") is None


def test_map_remote():
    assert map_remote(1.0) == "oui"
    assert map_remote(float("nan")) == "non"


def test_parse_location():
    assert parse_location("New York, NY") == ("New York", "United States")
    assert parse_location("United States") == (None, "United States")
    assert parse_location("California, United States") == (None, "United States")
    assert parse_location("Los Angeles, California, United States") == ("Los Angeles", "United States")
    assert parse_location("Greater Houston") == (None, None)
    assert parse_location("Austin, Texas Metropolitan Area") == (None, None)
    assert parse_location("Ottawa, ON") == ("Ottawa", "Canada")
    assert parse_location("Lisse, South Holland, Netherlands") == ("Lisse", "Netherlands")
    assert parse_location(None) == (None, None)


def test_ms_to_datetime_gives_utc():
    assert ms_to_datetime(1713572816000) == datetime(2024, 4, 20, 0, 26, 56)
    assert ms_to_datetime(float("nan")) is None


def _row(**changes):
    row = {
        "job_id": 12345, "title": "Data Analyst", "company_name": "Acme",
        "description": "We are hiring a data analyst to work with SQL and Python. " * 6,
        "location": "Austin, TX", "formatted_work_type": "Full-time",
        "formatted_experience_level": "Entry level", "remote_allowed": float("nan"),
        "listed_time": 1713000000000, "expiry": 1720000000000,
        "job_posting_url": "https://example.com/job/12345",
    }
    row.update(changes)
    return row


def test_prepare_offer_valid_row():
    pytest.importorskip("langdetect")  # prepare_offer détecte la langue
    record, reason = prepare_offer(_row(), "kaggle_linkedin", REFERENCE)
    assert reason is None
    assert record["external_id"] == "12345"
    assert record["contract"] == "CDI"
    assert record["level_num"] == 1
    assert (record["city"], record["country"]) == ("Austin", "United States")
    assert record["status"] == "publiee"


def test_prepare_offer_expired_at_reference_date():
    pytest.importorskip("langdetect")
    record, _ = prepare_offer(_row(expiry=1712903448000), "kaggle_linkedin", REFERENCE)  # 12/04/2024
    assert record["status"] == "expiree"


def test_prepare_offer_rejections():
    assert prepare_offer(_row(title=" "), "s", REFERENCE) == (None, "titre_vide")
    assert prepare_offer(_row(description=None), "s", REFERENCE) == (None, "description_vide")
    assert prepare_offer(_row(description="trop court"), "s", REFERENCE) == (None, "description_trop_courte")
    assert prepare_offer(_row(job_id=float("nan")), "s", REFERENCE) == (None, "id_manquant")
