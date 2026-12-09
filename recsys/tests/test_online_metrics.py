import sys
import types

import pandas as pd

from src import online_metrics as om
from src import recommend as rc


def ev(rows):
    return pd.DataFrame(rows, columns=["profile_id", "offer_id", "event_type", "position_shown", "engine_version"])


def test_rates_are_computed_on_distinct_pairs_per_version():
    events = ev([
        (1, 10, "impression", 1, "v1"), (1, 10, "impression", 1, "v1"),         # réaffichée : compte une fois
        (1, 11, "impression", 2, "v1"), (1, 12, "impression", 8, "v1"),
        (1, 10, "vue", None, None), (1, 10, "clic_externe", None, None),
        (1, 12, "rejet", None, None),
        (1, 11, "favori", None, None), (1, 11, "retrait_favori", None, None), (1, 11, "favori", None, None),
        (2, 20, "impression", 1, "v2"), (2, 20, "candidature", None, None),
        (3, 99, "vue", None, None),                                              # aucune impression connue
    ])
    table, unknown = om.online_metrics(events)
    t = table.set_index("version")
    assert unknown == 1
    assert t.loc["v1", "impressions"] == 3 and t.loc["v1", "impressions_top5"] == 2
    assert t.loc["v1", "taux_vue_top5"] == 0.5 and t.loc["v1", "taux_clic_top5"] == 0.5
    assert abs(t.loc["v1", "taux_rejet"] - 1 / 3) < 1e-9 and t.loc["v1", "favoris_nets"] == 0
    assert t.loc["v2", "candidatures"] == 1


def test_no_impression_gives_empty_table():
    table, _ = om.online_metrics(ev([(1, 1, "vue", None, None)]))
    assert table.empty


def test_feedback_excluded_reads_rejets_and_candidatures(monkeypatch):
    sa = types.ModuleType("sqlalchemy")
    sa.text = lambda s: s
    exc = types.ModuleType("sqlalchemy.exc")

    class SQLAlchemyError(Exception):
        pass
    exc.SQLAlchemyError = SQLAlchemyError
    monkeypatch.setitem(sys.modules, "sqlalchemy", sa)
    monkeypatch.setitem(sys.modules, "sqlalchemy.exc", exc)
    seen = []

    class Conn:
        def execute(self, stmt, params=None):
            seen.append((str(stmt), params))
            return [(5,), (7,)]
        def __enter__(self): return self
        def __exit__(self, *a): return False

    class Engine:
        def connect(self): return Conn()

    assert rc.load_feedback_excluded(Engine(), 3) == {5, 7}
    assert "'rejet'" in seen[0][0] and "'candidature'" in seen[0][0] and seen[0][1] == {"p": 3}

    class Broken:
        def connect(self): raise SQLAlchemyError("denied")

    assert rc.load_feedback_excluded(Broken(), 3) == set()
