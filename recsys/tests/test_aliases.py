"""Tests de src/aliases.py. Lancer depuis recsys/ : python -m pytest tests -v

La plupart des tests utilisent un « faux spaCy » (StubNlp) pour tourner vite et sans modèle.
Le dernier test utilise les vrais modèles et est ignoré s'ils ne sont pas installés.
"""
import json
from types import SimpleNamespace

import pytest

from src import aliases


class StubNlp:
    """Imite spaCy : un mot = un jeton ; le lemme enlève le « s » final des mots de plus de 3 lettres."""

    def pipe(self, texts, batch_size=1000):
        for text in texts:
            yield [SimpleNamespace(lemma_=w[:-1] if len(w) > 3 and w.endswith("s") else w, is_space=False)
                   for w in text.split(" ") if w]


NLPS = {"en": StubNlp(), "fr": StubNlp()}


def skill(sid, label_fr, label_en=None, alts=(), kind="knowledge", origin="esco", uri="u"):
    return {"id": sid, "uri": uri + str(sid) if origin == "esco" else None, "label_fr": label_fr,
            "label_en": label_en, "alt_labels": json.dumps(list(alts)), "skill_type": kind, "origin": origin}


def test_strip_accents_and_pre_clean():
    assert aliases.strip_accents("référencement élevé çà") == "referencement eleve ca"
    assert aliases.pre_clean("  L’Équipe   Pro ") == "l'équipe pro"


def test_variants_remove_parenthesis():
    assert aliases.variants("Python (computer programming)") == ["Python (computer programming)", "Python"]
    assert aliases.variants("SQL") == ["SQL"]
    assert aliases.variants("  ") == []


def test_normalize_many_lowercases_lemmatizes_and_strips_accents():
    assert aliases.normalize_many(["Gérer des Équipes"], StubNlp()) == ["gerer des equipe"]


def test_esco_skill_gives_fr_and_en_entries_with_variants():
    s = skill(1, "Python (programmation informatique)", "Python (computer programming)", ["programmation python"])
    entries = aliases.build_entries([s], {}, NLPS)
    pairs = {(e["lang"], e["alias"], e["source"]) for e in entries}
    assert ("fr", "python (programmation informatique)", "label_fr") in pairs
    assert ("fr", "python", "label_fr") in pairs
    assert ("fr", "programmation python", "alt") in pairs
    assert ("en", "python", "label_en") in pairs


def test_maison_skill_exists_in_both_languages_and_flags_declared_ambiguous():
    s = skill(5, "Excel", alts=["microsoft excel"], origin="maison")
    entries = aliases.build_entries([s], {"excel": {"excel"}}, NLPS)
    langs = {e["lang"] for e in entries}
    assert langs == {"en", "fr"}
    flags = {(e["alias"], e["ambiguous"]) for e in entries}
    assert ("excel", 1) in flags and ("microsoft excel", 0) in flags


def test_very_short_alias_is_flagged_ambiguous():
    entries = aliases.build_entries([skill(7, "R", alts=["r language"], origin="maison")], {}, NLPS)
    by_alias = {e["alias"]: e["ambiguous"] for e in entries}
    assert by_alias["r"] == 1 and by_alias["r language"] == 0


def test_same_alias_twice_for_one_skill_is_written_once():
    s = skill(2, "Gestion", "Management", ["gestion", "Gestion"])
    entries = aliases.build_entries([s], {}, NLPS)
    assert [e["alias"] for e in entries if e["lang"] == "fr"] == ["gestion"]


def test_conflict_esco_wins_over_maison_and_loser_is_reported():
    esco = skill(1, "Python", "Python (computer programming)")
    maison = skill(9, "Python", alts=["python3"], origin="maison")
    entries = aliases.build_entries([esco, maison], {}, NLPS)
    label_of = {1: "Python", 9: "Python"}
    kept, conflicts = aliases.resolve_conflicts(entries, label_of)
    winners = {(e["lang"], e["alias"]): e["skill_id"] for e in kept}
    assert winners[("en", "python")] == 1 and winners[("fr", "python")] == 1
    assert winners[("en", "python3")] == 9          # l'alias propre à la liste maison est gardé
    assert {c["dropped_id"] for c in conflicts} == {9}
    assert len(winners) == len(kept)                 # un alias = une seule ligne


def test_conflict_knowledge_beats_skill_and_ambiguity_is_kept():
    knowledge = skill(3, "comptabilité", kind="knowledge")
    action = skill(4, "comptabilité", kind="skill")
    entries = aliases.build_entries([action, knowledge], {}, NLPS)
    entries[0]["ambiguous"] = 1
    kept, conflicts = aliases.resolve_conflicts(entries, {3: "a", 4: "b"})
    fr = [e for e in kept if e["lang"] == "fr"]
    assert len(fr) == 1 and fr[0]["skill_id"] == 3
    assert len(conflicts) >= 1


def test_read_ambiguous_from_maison_csv():
    from pathlib import Path
    csv = Path(__file__).resolve().parents[1] / "resources" / "skills_maison.csv"
    flags = aliases.read_ambiguous(csv)
    assert any(flags.values())                       # la liste a bien des noms ambigus
    assert all(name == name.lower() for names in flags.values() for name in names)


def test_real_models_lemmatize_english_and_french():
    pytest.importorskip("spacy")
    try:
        nlps = aliases.load_models()
    except OSError:
        pytest.skip("modèles spaCy non installés")
    assert aliases.normalize_many(["Managing teams"], nlps["en"]) == ["manage team"]
    french = aliases.normalize_many(["gérer des équipes"], nlps["fr"])[0].split()
    assert "equipe" in french and "equipes" not in french


def test_main_name_beats_synonym_of_another_skill():
    """Cas vu dans les vraies données : « biologie » doit aller à la compétence « biologie »,
    pas à « sciences du vivant » qui l'a comme synonyme (même si son identifiant est plus petit)."""
    vivant = skill(245, "sciences du vivant", alts=["biologie"])
    biologie = skill(8156, "biologie")
    kept, conflicts = aliases.resolve_conflicts(aliases.build_entries([vivant, biologie], {}, NLPS),
                                                {245: "sciences du vivant", 8156: "biologie"})
    winner = next(e for e in kept if e["lang"] == "fr" and e["alias"] == "biologie")
    assert winner["skill_id"] == 8156
    assert conflicts[0]["dropped_id"] == 245


def test_maison_tool_beats_esco_generic_skill_that_lists_it_as_synonym():
    """« visual basic » : la compétence maison du même nom l'emporte sur « programmation
    informatique » qui le cite comme synonyme."""
    generic = skill(1826, "programmation informatique", alts=["visual basic"])
    tool = skill(1047, "Visual Basic", origin="maison")
    kept, _ = aliases.resolve_conflicts(aliases.build_entries([generic, tool], {}, NLPS),
                                        {1826: "programmation informatique", 1047: "Visual Basic"})
    winner = next(e for e in kept if e["lang"] == "en" and e["alias"] == "visual basic")
    assert winner["skill_id"] == 1047


# --- Règles manuelles et cas vus dans les vraies données ---------------------------
def test_ios_is_not_flagged_as_a_two_letter_word_even_though_lemma_is_io():
    class IosNlp(StubNlp):
        def pipe(self, texts, batch_size=1000):
            for text in texts:
                yield [SimpleNamespace(lemma_="io" if w == "ios" else w, is_space=False) for w in text.split(" ")]
    entries = aliases.build_entries([skill(1, "iOS")], {}, {"en": IosNlp(), "fr": IosNlp()})
    assert {(e["alias"], e["ambiguous"]) for e in entries} == {("io", 0)}


def test_declared_ambiguous_name_also_flags_esco_skill_with_same_name():
    entries = aliases.build_entries([skill(1, "Go")], {"golang": {"go"}}, NLPS)
    assert all(e["ambiguous"] == 1 for e in entries)


def _kept_for_spark():
    ada = skill(9582, "SPARK", "SPARK")
    spark = skill(14040, "Apache Spark", alts=["spark"], origin="maison")
    entries = aliases.build_entries([ada, spark], {}, NLPS)
    kept, _ = aliases.resolve_conflicts(entries, {9582: "SPARK", 14040: "Apache Spark"})
    by_label = {"spark": ada, "apache spark": spark}
    return kept, by_label


def test_force_rule_gives_alias_to_chosen_skill():
    kept, by_label = _kept_for_spark()
    assert next(e for e in kept if e["lang"] == "en" and e["alias"] == "spark")["skill_id"] == 9582  # avant la règle
    rules = [{"alias": "Spark", "action": "force", "skill_label": "Apache Spark"}]
    result, warnings = aliases.apply_rules(kept, rules, by_label, NLPS)
    spark_rows = [e for e in result if e["alias"] == "spark"]
    assert warnings == []
    assert {e["lang"] for e in spark_rows} == {"en", "fr"}
    assert all(e["skill_id"] == 14040 and e["source"] == "rule" for e in spark_rows)


def test_exclude_rule_removes_alias_and_unknown_target_is_reported():
    kept, by_label = _kept_for_spark()
    result, _ = aliases.apply_rules(kept, [{"alias": "spark", "action": "exclude", "skill_label": ""}], by_label, NLPS)
    assert not [e for e in result if e["alias"] == "spark"]
    result, warnings = aliases.apply_rules(kept, [{"alias": "x", "action": "force", "skill_label": "Inconnu"}], by_label, NLPS)
    assert len(result) == len(kept) and "Inconnu" in warnings[0]


def test_shipped_rules_file_is_valid():
    from pathlib import Path
    rules = aliases.read_rules(Path(__file__).resolve().parents[1] / "resources" / "alias_rules.csv")
    assert rules and all(r["action"] in ("force", "exclude") for r in rules)
    assert all(r["skill_label"] for r in rules if r["action"] == "force")
