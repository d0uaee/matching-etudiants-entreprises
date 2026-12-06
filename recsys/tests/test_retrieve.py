"""Tests de src/retrieve.py : un petit corpus fabriqué, sans base ni modèle."""
from datetime import date, timedelta

import numpy as np
import pytest

from src import embeddings as em
from src import retrieve as rt

DOCS = [   # (titre, description, contrat, télétravail, pays, langue, statut, échéance, compétences)
    ("Web developer", "build web applications with python django and sql", "stage", "non", "morocco", "en", "publiee", None, [1, 2]),
    ("Développeur web", "développement d'applications web avec python et sql", "stage", "non", "morocco", "fr", "publiee", None, [1, 2]),
    ("Nurse", "care for patients in the hospital ward", "CDI", "non", "morocco", "en", "publiee", None, [3]),
    ("Data engineer", "build data pipelines with python spark and sql", "CDI", "oui", "france", "en", "publiee", None, [1, 2, 4]),
    ("Old web developer", "web applications python", "stage", "non", "morocco", "en", "expiree", None, [1]),
    ("Expired offer", "python sql", "stage", "non", "morocco", "en", "publiee", date.today() - timedelta(days=1), [1, 2]),
]


def make_corpus():
    skill_ids = [1, 2, 3, 4]
    weights = {1: 1.5, 2: 1.2, 3: 3.0, 4: 6.0}
    ids = [100 + i for i in range(len(DOCS))]
    pairs = [(100 + i, s) for i, d in enumerate(DOCS) for s in d[8]]
    matrix = em.build_offer_matrix(pairs, ids, skill_ids, weights)
    emb = np.zeros((len(DOCS), 4), dtype=np.float32)
    topic = {0: 0, 1: 0, 2: 1, 3: 2, 4: 0, 5: 2}          # « web » proche de « web » même en français
    for i, t in topic.items():
        emb[i, t] = 1.0
    return rt.Corpus(ids=np.array(ids), titles=[d[0] for d in DOCS], texts=[f"{d[0]} {d[1]}".lower() for d in DOCS],
                     contract=np.array([d[2] for d in DOCS]), remote=np.array([d[3] for d in DOCS]),
                     country=np.array([d[4] for d in DOCS]), lang=np.array([d[5] for d in DOCS]),
                     status=np.array([d[6] for d in DOCS]), deadline=[d[7] for d in DOCS],
                     skill_matrix=matrix, skill_ids=skill_ids, skill_weights=weights, embeddings=emb)


def test_tokenize_is_the_same_for_french_and_english():
    assert rt.tokenize("Développeur Web : the Python, et SQL !") == ["developpeur", "web", "python", "sql"]


def test_bm25_rare_word_wins():
    bm = rt.Bm25([["python", "web"], ["python", "nurse"], ["python", "python", "data"]])
    assert bm.scores(["nurse"]).argmax() == 1
    assert bm.scores(["unknownword"]).sum() == 0


def test_hard_filters():
    c = make_corpus()
    mask = rt.hard_filter(c, {"contract_prefs": {"stage"}, "country": "Morocco", "languages": ["fr", "en"]})
    assert [int(i) for i in c.ids[mask]] == [100, 101]       # stage, au Maroc, publiées, non expirées ; 104 expirée, 105 échéance passée
    remote_ok = rt.hard_filter(c, {"contract_prefs": {"CDI"}, "country": "morocco"})
    assert sorted(int(i) for i in c.ids[remote_ok]) == [102, 103]   # CDI : l'infirmier, et l'offre française en télétravail
    only_french = rt.hard_filter(c, {"languages": ["fr"]})
    assert [int(i) for i in c.ids[only_french]] == [101]


def test_engines_return_ordered_lists_of_the_same_shape():
    c = make_corpus()
    profile = {"occupation_labels": ["web developer"], "skill_labels": ["python", "sql"], "skills": {1: 3, 2: 3},
               "embedding": np.array([1, 0, 0, 0], dtype=np.float32), "contract_prefs": {"stage"}}
    for name in ("B0", "B1", "B2", "B3"):
        result = rt.make_recommender(c, f"{name}" )(profile, 5)
        assert result and all(isinstance(o, int) and isinstance(s, float) for o, s in result)
        assert [s for _, s in result] == sorted([s for _, s in result], reverse=True)
        assert {o for o, _ in result} <= {100, 101}


def test_profile_identical_to_an_offer_finds_it_first():
    c = make_corpus()
    for row in (0, 2, 3):
        profile = rt.profile_from_offer(c, row)
        profile["skill_labels"] = [c.titles[row].lower()]
        for name in ("B1", "B2", "B3"):
            assert rt.run_engine(c, profile, name, 3)[0][0] == int(c.ids[row]), (row, name)


def test_embeddings_find_offers_in_the_other_language():
    c = make_corpus()
    profile = {"embedding": c.embeddings[0], "languages": ["fr", "en"]}          # profil « web » : trouve aussi l'offre en français
    assert 101 in [o for o, _ in rt.run_engine(c, profile, "B3", 5)]


def test_rrf_rewards_agreement():
    fused = rt.rrf([[1, 2, 3], [2, 1, 4], [2, 5, 6]], k=60, keep=3)
    assert [row for row, _ in fused][0] == 2 and len(fused) == 3
    assert fused[0][1] == pytest.approx(1 / 62 + 1 / 61 + 1 / 61)


def test_candidates_applies_filters_and_keeps_at_most_200():
    c = make_corpus()
    profile = {"occupation_labels": ["web developer"], "skills": {1: 3}, "skill_labels": ["python"],
               "embedding": np.array([1, 0, 0, 0], dtype=np.float32), "contract_prefs": {"stage"}, "country": "morocco"}
    ids = [o for o, _ in rt.candidates(c, profile)]
    assert ids[0] == 100 and set(ids) <= {100, 101}


def test_latency_table_has_one_row_per_engine():
    table = rt.measure_latency(make_corpus(), [0, 1, 2])
    assert [r["moteur"] for r in table] == ["B0", "B1", "B2", "B3", "RRF (étage 1)"]


def test_filter_report_shows_where_offers_disappear():
    c = make_corpus()
    steps = dict(rt.filter_report(c, {"contract_prefs": {"stage"}, "country": "morocco"}))
    assert steps["offres au départ"] == 6 and steps["statut publiée"] == 5
    assert steps["échéance non dépassée"] == 4 and steps["contrat souhaité"] == 2 and steps["pays ou télétravail"] == 2


def test_imported_offers_ignore_their_deadline_but_platform_offers_do_not():
    c = make_corpus()
    c.source = np.array(["kaggle"] * 6)
    assert [int(i) for i in c.ids[rt.hard_filter(c, {"contract_prefs": {"stage"}})]] == [100, 101, 105]
    c.source = np.array(["plateforme"] * 6)
    assert [int(i) for i in c.ids[rt.hard_filter(c, {"contract_prefs": {"stage"}})]] == [100, 101]


def test_bm25_pickle_written_as_main_can_be_read(tmp_path):
    """Le fichier models/bm25.pkl écrit par `python -m src.retrieve` doit se relire depuis un autre programme."""
    import pickle
    from src import retrieve as rt
    bm = rt.Bm25(["web developer python", "nurse patient care"])
    import sys
    main = sys.modules["__main__"]
    rt.Bm25.__module__ = "__main__"      # simule l'écriture depuis `python -m src.retrieve`
    main.Bm25 = rt.Bm25
    try:
        data = pickle.dumps({"n": 2, "last": 2, "bm25": bm})
    finally:
        rt.Bm25.__module__ = "src.retrieve"
        del main.Bm25
    f = tmp_path / "bm25.pkl"
    f.write_bytes(data)
    saved = rt._load_bm25_file(f)
    assert saved is not None and saved["n"] == 2
    assert isinstance(saved["bm25"], rt.Bm25)


def test_country_names_in_french_or_english_are_the_same():
    assert rt.normalise_country("Maroc") == rt.normalise_country(" morocco ") == "morocco"
    assert rt.normalise_country(None) == "" and rt.normalise_country("France") == "france"
    c = make_corpus()
    fr = rt.hard_filter(c, {"contract_prefs": {"stage"}, "country": "Maroc", "languages": ["fr", "en"]})
    en = rt.hard_filter(c, {"contract_prefs": {"stage"}, "country": "Morocco", "languages": ["fr", "en"]})
    assert fr.tolist() == en.tolist()
