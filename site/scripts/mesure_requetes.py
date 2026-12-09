"""Mesure le temps réel des requêtes importantes du site (checklist sécurité, section 9).

Chaque requête est la copie exacte de celle du code (lecture seule, aucun
changement en base). Elle est lancée 3 fois pour chauffer le cache, puis
30 fois ; on garde la médiane et le 95e centile. EXPLAIN donne l'index
utilisé et le nombre de lignes que MySQL prévoit de lire.

Utilisation (depuis site/, avec le .env du site) :
    python scripts/mesure_requetes.py                  # base du site (DATABASE_URL)
    python scripts/mesure_requetes.py --echelle 50000  # base de TEST remplie de 50 000 offres de synthèse

La base locale du site ne contient que les offres de démonstration ; les
50 000 offres Kaggle sont importées par le moteur (A). L'option --echelle
remplit la base de test (jamais la vraie : son nom doit finir par _test)
pour mesurer au volume réel.
"""
import argparse
import os
import platform
import random
import statistics
import sys
import time
from datetime import datetime, timedelta

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from app.recherche import condition_mots_cles  # noqa: E402  (pur Python, ne lance pas le site)

WORDS = ("data analyst engineer manager sales support customer team project software "
         "python java sql excel cloud marketing finance accounting design quality "
         "production maintenance logistics business development experience skills "
         "communication remote office company benefits years degree required preferred").split()

RUNS = 30
WARMUP = 3

SEARCH_PAGE = """
    SELECT jo.id, jo.title, jo.company_name, jo.city, jo.country,
           jo.contract, jo.remote, jo.listed_at, jo.deadline
      FROM job_offers jo
     WHERE {where}
     ORDER BY jo.listed_at DESC
     LIMIT 20 OFFSET 0
"""

RECO = """
    SELECT r.rank_pos, r.score, r.explanation, r.computed_at,
           jo.id AS offer_id, jo.title, jo.company_name, jo.city,
           jo.country, jo.contract, jo.remote, jo.deadline, jo.source_url
      FROM recommendations r
      JOIN job_offers jo ON jo.id = r.offer_id
     WHERE r.profile_id = :pid
       AND jo.status = 'publiee'
       AND NOT EXISTS (
           SELECT 1 FROM feedback_events fe
            WHERE fe.profile_id = r.profile_id
              AND fe.offer_id = r.offer_id
              AND fe.event_type = 'rejet'
       )
     ORDER BY r.rank_pos ASC
     LIMIT 20
"""


def queries(pid, oid):
    base = "jo.status = 'publiee'"
    old_kw = base + " AND (jo.title LIKE :kw OR jo.description LIKE :kw)"   # ancien code, pour comparaison
    out = [
        ("Liste des offres, page 1 (sans filtre)  [offers/routes.py]",
         SEARCH_PAGE.format(where=base), {}),
        ("Comptage des offres (sans filtre)  [offers/routes.py]",
         f"SELECT COUNT(*) AS n FROM job_offers jo WHERE {base}", {}),
    ]
    for word in KEYWORD_SHARE:                      # du mot rare (0,5 %) au mot très fréquent (30 %)
        clause, params = condition_mots_cles(word)  # code actuel (FULLTEXT)
        new_kw = f"{base} AND {clause}"
        out += [
            (f"Recherche « {word} » ({KEYWORD_SHARE[word]:.1%} des offres), page 1 — FULLTEXT",
             SEARCH_PAGE.format(where=new_kw), params),
            (f"Comptage « {word} » — FULLTEXT",
             f"SELECT COUNT(*) AS n FROM job_offers jo WHERE {new_kw}", params),
        ]
    # L'ancien code relit toutes les descriptions quel que soit le mot : une mesure suffit
    out.append(("Comptage « python » — LIKE (ancien code)",
                f"SELECT COUNT(*) AS n FROM job_offers jo WHERE {old_kw}", {"kw": "%python%"}))
    return out + [
        ("Détail d'une offre  [offers/routes.py]",
         "SELECT * FROM job_offers jo WHERE jo.id = :id AND jo.status = 'publiee'", {"id": oid}),
        ("Recommandations d'un profil  [reco/routes.py]", RECO, {"pid": pid}),
        ("Profils à recalculer (needs_recompute = 1)  [admin, moteur A12]",
         "SELECT COUNT(*) AS n FROM candidate_profiles WHERE needs_recompute = 1", {}),
        ("Alertes actives  [commands.py send-alerts]",
         """SELECT a.*, cp.user_id, u.email AS user_email
              FROM alerts a
              JOIN candidate_profiles cp ON cp.id = a.profile_id
              JOIN users u ON u.id = cp.user_id
             WHERE a.active = 1""", {}),
    ]


def measure(conn, sql, params, runs=RUNS, warmup=WARMUP):
    for _ in range(warmup):
        conn.execute(text(sql), params).fetchall()
    times = []
    for _ in range(runs):
        t0 = time.perf_counter()
        conn.execute(text(sql), params).fetchall()
        times.append((time.perf_counter() - t0) * 1000)
    times.sort()
    return statistics.median(times), times[int(0.95 * (len(times) - 1))]


def explain(conn, sql, params):
    """Résumé d'EXPLAIN : pour chaque table, type d'accès / index / lignes prévues."""
    rows = conn.execute(text("EXPLAIN " + sql), params).mappings().all()
    parts = []
    for r in rows:
        parts.append(f"{r['table']}: {r['type']}, index={r['key'] or 'aucun'}, ~{r['rows']} lignes")
    return " ; ".join(parts)


# Mots-clés placés à une fréquence choisie (part des offres qui les contiennent),
# du plus rare au plus fréquent : on mesure ainsi aussi le pire cas.
KEYWORD_SHARE = {"kubernetes": 0.005, "python": 0.05, "excel": 0.15, "engineer": 0.30}


def fill_test_db(engine, n):
    """Remplit job_offers de la base de TEST avec n offres de synthèse (description ~200 mots,
    comme les offres Kaggle). Graine fixe : deux exécutions donnent les mêmes offres.

    Vocabulaire de 20 000 pseudo-mots tirés selon une loi de Zipf (comme dans un vrai texte :
    quelques mots très fréquents, beaucoup de mots rares), plus les mots-clés de KEYWORD_SHARE.
    """
    rng = random.Random(42)
    vocab = [f"mot{i:05d}" for i in range(20000)]
    zipf = [1 / (rank + 1) for rank in range(len(vocab))]
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM job_offers WHERE source = 'synthese'"))
        start = datetime(2024, 3, 24)
        batch = []
        for i in range(n):
            words = rng.choices(vocab, weights=zipf, k=200)
            for kw, share in KEYWORD_SHARE.items():
                if rng.random() < share:
                    words[rng.randrange(len(words))] = kw
            title = " ".join(rng.choices(WORDS, k=3)).title()
            desc = " ".join(words)
            batch.append({"ext": f"SYN{i}", "t": title, "d": desc,
                          "c": rng.choice(["stage", "CDD", "CDI", None]),
                          "l": start + timedelta(minutes=rng.randint(0, 40000))})
            if len(batch) == 1000 or i == n - 1:
                conn.execute(text(
                    "INSERT INTO job_offers (source, external_id, title, description, contract, status, listed_at) "
                    "VALUES ('synthese', :ext, :t, :d, :c, 'publiee', :l)"), batch)
                batch = []


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--echelle", type=int, default=0,
                        help="remplir la base de TEST avec ce nombre d'offres de synthèse")
    args = parser.parse_args()

    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
    if args.echelle:
        url = os.environ["TEST_DATABASE_URL"]
        if not (make_url(url).database or "").endswith("_test"):
            sys.exit("Refusé : --echelle n'écrit que dans une base dont le nom finit par _test.")
        engine = create_engine(url)
        print(f"Remplissage de la base de test avec {args.echelle} offres de synthèse...")
        fill_test_db(engine, args.echelle)
    else:
        engine = create_engine(os.environ["DATABASE_URL"])
    with engine.connect() as conn:
        version = conn.execute(text("SELECT VERSION()")).scalar()
        n_offers = conn.execute(text("SELECT COUNT(*) FROM job_offers")).scalar()
        pid = conn.execute(text(
            "SELECT profile_id FROM recommendations GROUP BY profile_id "
            "ORDER BY COUNT(*) DESC LIMIT 1")).scalar() or 0
        oid = conn.execute(text(
            "SELECT id FROM job_offers WHERE status = 'publiee' LIMIT 1")).scalar() or 0

        print(f"Date : {datetime.now():%d/%m/%Y %H:%M} — MySQL/MariaDB {version} — "
              f"{platform.system()} {platform.release()} — {n_offers} offres en base")
        print(f"{RUNS} exécutions par requête après {WARMUP} de chauffe\n")
        print("| Requête | Médiane | 95e centile | EXPLAIN |")
        print("|---|---|---|---|")
        for label, sql, params in queries(pid, oid):
            if "ancien code" in label:   # ~20 s par exécution à 50 000 offres : 3 suffisent pour comparer
                med, p95 = measure(conn, sql, params, runs=3, warmup=0)
                label += " (3 exécutions)"
            else:
                med, p95 = measure(conn, sql, params)
            print(f"| {label} | {med:.1f} ms | {p95:.1f} ms | {explain(conn, sql, params)} |")


if __name__ == "__main__":
    main()
