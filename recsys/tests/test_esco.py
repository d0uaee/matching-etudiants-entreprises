"""Tests de src/esco.py (lecture des CSV, sans MySQL). Lancer depuis recsys/ : python -m pytest tests -v"""
import json
from pathlib import Path

import pandas as pd
import pytest

from src import esco

MAISON = Path(__file__).resolve().parents[1] / "resources" / "skills_maison.csv"


@pytest.fixture
def folder(tmp_path):
    pd.DataFrame([
        {"conceptUri": "s1", "skillType": "knowledge", "preferredLabel": "Python (programmation informatique)",
         "altLabels": "python\nprogrammation python", "hiddenLabels": "pyton", "status": "released"},
        {"conceptUri": "s2", "skillType": "skill/competence", "preferredLabel": "gérer des équipes",
         "altLabels": "", "hiddenLabels": "", "status": "released"},
        {"conceptUri": "s3", "skillType": "skill/competence", "preferredLabel": "vieille compétence",
         "altLabels": "", "hiddenLabels": "", "status": "deprecated"},
        {"conceptUri": "", "skillType": "knowledge", "preferredLabel": "sans uri",
         "altLabels": "", "hiddenLabels": "", "status": "released"},
    ]).to_csv(tmp_path / "skills_fr.csv", index=False)
    pd.DataFrame([
        {"conceptUri": "o1", "iscoGroup": "2512", "preferredLabel": "développeur/développeuse de logiciels",
         "altLabels": "programmeur\ndéveloppeur", "hiddenLabels": "", "status": "released"},
    ]).to_csv(tmp_path / "occupations_fr.csv", index=False)
    pd.DataFrame([
        {"occupationUri": "o1", "occupationLabel": "software developer", "relationType": "essential",
         "skillType": "knowledge", "skillUri": "s1", "skillLabel": "Python (computer programming)"},
        {"occupationUri": "o1", "occupationLabel": "software developer", "relationType": "optional",
         "skillType": "skill/competence", "skillUri": "s2", "skillLabel": "manage teams"},
    ]).to_csv(tmp_path / "occupationSkillRelations_fr.csv", index=False)
    pd.DataFrame([
        {"originalSkillUri": "s1", "originalSkillType": "knowledge", "relationType": "optional",
         "relatedSkillType": "skill/competence", "relatedSkillUri": "s2"},
    ]).to_csv(tmp_path / "skillSkillRelations_fr.csv", index=False)
    return tmp_path


def test_split_labels_handles_newlines_pipes_blanks_and_duplicates():
    assert esco.split_labels("a\nb\n\nc | d", "a\ne") == ["a", "b", "c", "d", "e"]
    assert esco.split_labels("", None) == []


def test_find_file_ignores_language_and_similar_names(folder):
    (folder / "skillsHierarchy_fr.csv").write_text("x\n1\n")
    assert esco.find_file(folder, "skills").name == "skills_fr.csv"
    with pytest.raises(FileNotFoundError):
        esco.find_file(folder, "inexistant")


def test_read_skills_filters_and_converts(folder):
    skills, dropped = esco.read_skills(folder, {"s1": "Python (computer programming)"})
    assert dropped == 2   # « deprecated » et « sans uri »
    assert [s["uri"] for s in skills] == ["s1", "s2"]
    py = skills[0]
    assert py["skill_type"] == "knowledge" and skills[1]["skill_type"] == "skill"
    assert py["label_en"] == "Python (computer programming)" and skills[1]["label_en"] is None
    assert json.loads(py["alt_labels"]) == ["python", "programmation python", "pyton"]
    assert py["origin"] == "esco"


def test_read_occupations(folder):
    occupations, dropped = esco.read_occupations(folder, {"o1": "software developer"})
    assert dropped == 0 and len(occupations) == 1
    assert occupations[0]["isco_code"] == "2512"
    assert occupations[0]["label_en"] == "software developer"
    assert json.loads(occupations[0]["alt_labels"]) == ["programmeur", "développeur"]


def test_english_labels_come_from_relations(folder):
    relations = esco.read_skill_relations_with_labels(folder)
    skills, occupations = esco.english_labels(relations)
    assert skills == {"s1": "Python (computer programming)", "s2": "manage teams"}
    assert occupations == {"o1": "software developer"}


def test_read_skill_skill(folder):
    assert esco.read_skill_skill(folder) == [("s1", "s2", "optional")]


def test_maison_list_is_readable():
    records = esco.read_maison(MAISON)
    assert 180 <= len(records) <= 300
    assert all(r["uri"] is None and r["origin"] == "maison" for r in records)
    sql = next(r for r in records if r["label_fr"] == "SQL") if any(r["label_fr"] == "SQL" for r in records) else records[0]
    assert isinstance(json.loads(sql["alt_labels"]), list)


# --- Rattachement des outils maison déjà présents dans ESCO ---------------------------
def _maison(label, aliases=()):
    return {"label_fr": label, "alt_labels": json.dumps(list(aliases), ensure_ascii=False), "uri": None,
            "label_en": label, "skill_type": "technology", "origin": "maison"}


def test_plan_merges_attaches_known_tools_and_keeps_the_others():
    records = [_maison("Python", ["python3", "py"]), _maison("Docker", ["docker"]), _maison("Maven", ["maven"])]
    merges = {"python": "Python (programmation informatique)", "maven": "Apache Maven"}
    esco_by_label = {"python (programmation informatique)": 11168}   # Apache Maven absent
    keep, extras, merged, missing = esco.plan_merges(records, merges, esco_by_label)
    assert [r["label_fr"] for r in keep] == ["Docker", "Maven"]       # Maven gardé : cible introuvable
    assert extras == {11168: ["Python", "python3", "py"]}
    assert merged == ["Python"]
    assert missing == [("Maven", "Apache Maven")]


def test_union_labels_adds_without_duplicates_ignoring_case():
    assert esco.union_labels(["python"], ["Python", "python3", "python3", " "]) == ["python", "python3"]


def test_alt_list_accepts_json_text_or_list():
    assert esco.alt_list('["a","b"]') == ["a", "b"] and esco.alt_list(["a"]) == ["a"]
    assert esco.alt_list(None) == [] and esco.alt_list("pas du json") == []


def test_shipped_merges_file_is_valid():
    merges = esco.read_merges(Path(__file__).resolve().parents[1] / "resources" / "maison_merges.csv")
    assert len(merges) >= 40 and all(merges.values())
    assert esco.read_merges(None) == {}
