"""Contrôle de resources/skills_maison.csv (la liste maison d'outils, plan A4 point 4).

Ces tests ne regardent pas si la liste est « bonne » (c'est le travail de la comparaison avec les
offres), mais si le fichier est propre : pas de doublon, pas d'alias contradictoire, et la règle
du plan sur les alias très courts est respectée.
Lancer depuis recsys/ :  python -m pytest tests -v
"""
from collections import defaultdict
from pathlib import Path

import pandas as pd
import pytest

CSV = Path(__file__).resolve().parents[1] / "resources" / "skills_maison.csv"
CATEGORIES = {
    "langage", "framework_web", "mobile", "base_de_donnees", "donnees_ml", "bi_analyse",
    "cloud_devops", "systeme_reseau", "securite", "collaboration", "bureautique", "erp_crm",
    "design_cao", "ingenierie", "cms_ecommerce", "marketing_analytics", "test_qualite",
    "methode", "outils_dev", "finance_compta",
}


def split(cell):
    return [part.strip() for part in cell.split("|") if part.strip()]


@pytest.fixture(scope="module")
def maison():
    return pd.read_csv(CSV, dtype=str, keep_default_na=False)


def test_columns_and_size(maison):
    assert list(maison.columns) == ["label", "aliases", "category", "ambiguous"]
    assert 180 <= len(maison) <= 300   # « environ 200 » dans le plan, à ajuster avec les offres


def test_labels_are_unique_and_not_empty(maison):
    labels = maison["label"].str.strip()
    assert (labels != "").all()
    lowered = labels.str.lower()
    assert not lowered.duplicated().any(), lowered[lowered.duplicated()].tolist()


def test_categories_are_known(maison):
    unknown = set(maison["category"]) - CATEGORIES
    assert not unknown, unknown


def test_aliases_are_lowercase_and_not_redundant(maison):
    for _, row in maison.iterrows():
        for alias in split(row["aliases"]):
            assert alias == alias.lower(), f"{row['label']} : alias « {alias} » doit être en minuscules"
            assert alias != row["label"].lower(), f"{row['label']} : alias identique au libellé"


def test_no_name_is_used_by_two_different_tools(maison):
    owners = defaultdict(set)
    for _, row in maison.iterrows():
        for name in [row["label"].lower()] + split(row["aliases"]):
            owners[name].add(row["label"])
    conflicts = {name: tools for name, tools in owners.items() if len(tools) > 1}
    assert not conflicts, conflicts


def test_ambiguous_names_belong_to_their_own_row(maison):
    for _, row in maison.iterrows():
        names = {row["label"].lower()} | set(split(row["aliases"]))
        for name in split(row["ambiguous"]):
            assert name in names, f"{row['label']} : « {name} » n'est ni le libellé ni un alias"


def test_very_short_names_are_flagged_ambiguous(maison):
    """Règle du plan (A5) : un nom de deux caractères ou moins (R, C, Go...) n'est accepté que
    dans un contexte explicite. Les noms avec symbole (C++, C#) ne sont pas concernés."""
    for _, row in maison.iterrows():
        names = {row["label"].lower()} | set(split(row["aliases"]))
        for name in names:
            if name.isalnum() and len(name) <= 2:
                assert name in split(row["ambiguous"]), f"« {name} » ({row['label']}) doit être marqué ambigu"
