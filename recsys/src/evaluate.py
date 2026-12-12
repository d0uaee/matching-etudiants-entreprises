"""A11 : évaluation finale sur les 20 profils de TEST (ceux qui n'ont servi ni à régler les poids ni à choisir des seuils).

En simple : on prend les 6 systèmes — B1 (mots), B2 (compétences), B3 (sens), FUS (fusion des trois), S1 (note à 11 critères)
et S1+MMR (S1 avec la liste diversifiée) — et pour chaque profil de test on regarde leurs 10 premières offres. Avec les
jugements 0/1/2 de l'étape A8, on calcule :

  P@5       : sur les 5 premières offres, quelle part est au moins « possible » (note >= 1) ?
  P@5 strict: idem, mais seulement les offres « à postuler tout de suite » (note 2).
  nDCG@5/10 : la qualité du classement (1 = l'ordre idéal ; une bonne offre en 1re position compte plus qu'en 5e).
  couverture: part des 10 premières offres qui ont un jugement. Une offre non jugée compte 0 (non pertinente) : si la
              couverture est basse, le système est PÉNALISÉ à tort. D'où `a_annoter_s1.csv`, à annoter puis à fusionner.
  diversité : 1 - ressemblance moyenne entre les offres de la liste ; titres distincts : combien de titres différents.

Comme il n'y a que 20 profils, chaque moyenne vient avec un intervalle à 95 % (bootstrap : on retire 2 000 fois 20 profils
au hasard avec remise) et les comparaisons clés se font PAR PROFIL (même profil, deux systèmes), plus fiable que deux moyennes.

Lancer depuis recsys/ :
    python -m src.evaluate run
Écrit : reports/eval_final.csv (moyennes), reports/eval_par_profil.csv, data/processed/eval/a_annoter_s1.csv (offres sans jugement).
"""
import argparse
import math
from datetime import date

import numpy as np
import pandas as pd

import config
from src import features as ft
from src import recommend as rc
from src import retrieve as rt

SYSTEMS = ("B1", "B2", "B3", "FUS", "S1", "S1+MMR")
K = 10
FINAL_CSV = config.BASE_DIR / "reports" / "eval_final.csv"
PER_PROFILE_CSV = config.BASE_DIR / "reports" / "eval_par_profil.csv"
TO_ANNOTATE_CSV = config.BASE_DIR / "data" / "processed" / "eval" / "a_annoter_s1.csv"
COMPARISONS = (("S1", "FUS"), ("S1", "B3"), ("S1+MMR", "S1"), ("FUS", "B3"))   # (système, référence)


# --- Métriques ---------------------------------------------------------------------------------------------------------
def dcg(gains):
    """Somme des gains, chacun divisé par log2(rang + 1) : une bonne offre en tête pèse plus."""
    return float(sum(g / math.log2(i + 2) for i, g in enumerate(gains)))


def ndcg_at_k(ranked_ids, judged, k):
    """nDCG@k : DCG de la liste / DCG de la meilleure liste possible avec les offres jugées de ce profil."""
    gains = [float(judged.get(o, 0.0)) for o in ranked_ids[:k]]
    ideal = sorted((float(v) for v in judged.values()), reverse=True)[:k]
    best = dcg(ideal)
    return dcg(gains) / best if best > 0 else 0.0


def precision_at_k(ranked_ids, judged, k, min_label=1.0):
    """Part des k premières offres dont la note est >= min_label (une offre non jugée compte pour 0)."""
    top = ranked_ids[:k]
    return sum(1 for o in top if judged.get(o, 0.0) >= min_label) / k if top else 0.0


def coverage_at_k(ranked_ids, judged, k):
    """Part des k premières offres qui ont un jugement (une offre non jugée compte 0 ailleurs, donc une couverture basse pénalise à tort).

    Args:
        ranked_ids: identifiants d'offres dans l'ordre de la liste.
        judged: {offer_id: note moyenne des juges} pour ce profil.
        k: nombre d'offres regardées.

    Returns:
        Un nombre entre 0 et 1 (0 si la liste est vide).
    """
    top = ranked_ids[:k]
    return sum(1 for o in top if o in judged) / len(top) if top else 0.0


def profile_metrics(ranked_ids, judged):
    """Toutes les mesures d'une liste pour un profil : P@5, P@5 strict, nDCG@5, nDCG@10, couverture@10 et nombre d'offres.

    Args:
        ranked_ids: identifiants d'offres dans l'ordre de la liste.
        judged: {offer_id: note moyenne des juges} pour ce profil.

    Returns:
        Un dictionnaire de mesures (clés p5, p5_strict, ndcg5, ndcg10, couverture10, offres).
    """
    return {"p5": precision_at_k(ranked_ids, judged, 5), "p5_strict": precision_at_k(ranked_ids, judged, 5, 2.0),
            "ndcg5": ndcg_at_k(ranked_ids, judged, 5), "ndcg10": ndcg_at_k(ranked_ids, judged, 10),
            "couverture10": coverage_at_k(ranked_ids, judged, 10), "offres": len(ranked_ids[:10])}


def bootstrap_ci(values, n=2000, seed=config.SEED):
    """(moyenne, borne basse, borne haute) à 95 % en retirant des profils au hasard avec remise."""
    values = np.asarray(values, dtype=float)
    if len(values) == 0:
        return float("nan"), float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    means = values[rng.integers(0, len(values), size=(n, len(values)))].mean(axis=1)
    return float(values.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def paired_difference(a, b, n=2000, seed=config.SEED):
    """Différence moyenne a - b profil par profil : (moyenne, bas, haut, profils où a gagne, où b gagne)."""
    d = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    mean, lo, hi = bootstrap_ci(d, n, seed)
    return mean, lo, hi, int((d > 1e-9).sum()), int((d < -1e-9).sum())


# --- Listes de chaque système ------------------------------------------------------------------------------------------
def system_lists(corpus, profile, weights, k=K, today=None):
    """{système: [offer_id, ...]} : les k premières offres de chacun des 6 systèmes pour un profil."""
    today = today or date.today()
    mask = rt.hard_filter(corpus, profile)
    out = {name: [o for o, _ in rt.run_engine(corpus, profile, name, k, mask)] for name in ("B1", "B2", "B3")}
    out["FUS"] = [o for o, _ in rt.candidates(corpus, profile, keep=k)]
    out["S1"] = [o for o, _ in ft.recommend_s1(corpus, profile, k=k, weights=weights, today=today)]
    out["S1+MMR"] = [r["offer_id"] for r in rc.recommend(corpus, profile, k=k, weights=weights, today=today, min_score=0.0)]
    return out


def judged_by_profile(judgments):
    """{profile_id: {offer_id: note moyenne des juges}}."""
    mean = judgments.groupby(["profile_id", "offer_id"])["label"].mean()
    out = {}
    for (pid, oid), value in mean.items():
        out.setdefault(pid, {})[int(oid)] = float(value)
    return out


def evaluate(lists, judged, corpus=None):
    """DataFrame : une ligne par (système, profil). lists = {profil: {système: [offer_id]}}."""
    rows = []
    for pid, per_system in lists.items():
        for system, ids in per_system.items():
            row = {"systeme": system, "profile_id": pid, **profile_metrics(ids, judged.get(pid, {}))}
            if corpus is not None and len(ids) >= 1:
                row["diversite"] = rc.list_diversity(corpus, ids)
                row["titres_distincts"] = len({rc.normalise_title(corpus.titles[corpus.row_of[o]]) for o in ids})
            rows.append(row)
    return pd.DataFrame(rows)


def summarise(per_profile, systems=SYSTEMS):
    """Moyennes par système avec l'intervalle à 95 % sur nDCG@5, et la table des comparaisons par profil."""
    metrics = [c for c in ("p5", "p5_strict", "ndcg5", "ndcg10", "couverture10", "diversite", "titres_distincts") if c in per_profile]
    means = []
    for system in systems:
        part = per_profile[per_profile["systeme"] == system]
        if part.empty:
            continue
        row = {"systeme": system, "profils": len(part), **{m: part[m].mean() for m in metrics}}
        _, row["ndcg5_bas"], row["ndcg5_haut"] = bootstrap_ci(part["ndcg5"].to_numpy())
        means.append(row)
    wide = per_profile.pivot(index="profile_id", columns="systeme", values="ndcg5")
    comparisons = []
    for a, b in COMPARISONS:
        if a in wide and b in wide:
            mean, lo, hi, wins, losses = paired_difference(wide[a].to_numpy(), wide[b].to_numpy())
            comparisons.append({"comparaison": f"{a} - {b} (nDCG@5)", "difference": mean, "bas": lo, "haut": hi,
                                "profils_ou_gagne": wins, "profils_ou_perd": losses,
                                "verdict": "net" if (lo > 0 or hi < 0) else "non concluant"})
    return pd.DataFrame(means), pd.DataFrame(comparisons)


def by_segment(per_profile, segments, systems=("B3", "FUS", "S1", "S1+MMR")):
    """nDCG@5 moyen par segment et par système ; segments = {profile_id: segment}."""
    data = per_profile[per_profile["systeme"].isin(systems)].copy()
    data["segment"] = data["profile_id"].map(segments)
    table = data.pivot_table(index="segment", columns="systeme", values="ndcg5", aggfunc="mean")
    table.insert(0, "profils", data[data["systeme"] == systems[0]].groupby("segment")["profile_id"].nunique())
    return table[["profils", *[c for c in systems if c in table]]]


def worst_profiles(per_profile, system="S1+MMR", n=10):
    """Les n profils où le système a le plus faible nDCG@5 : point de départ de l'analyse des échecs."""
    part = per_profile[per_profile["systeme"] == system]
    return part.sort_values(["ndcg5", "p5"]).head(n)[["profile_id", "ndcg5", "p5", "p5_strict", "couverture10"]]


# --- Commande ------------------------------------------------------------------------------------------------------------
def cmd_run(args):
    """Commande `run` : évalue les 6 systèmes sur les profils de TEST, affiche et écrit les moyennes, comparaisons, segments et pires profils dans reports/, et la liste des offres sans jugement (a_annoter_s1.csv)."""
    from src import embeddings as em
    from src import eval_set as ev
    from src import extract_skills as ex
    from src.db import get_engine
    engine = get_engine()
    corpus, model = rt.load_corpus(engine), em.load_model()
    indexes, nlps, labels = ex.load_indexes(), ex.load_models(), ex.skill_labels(engine)
    split = pd.read_csv(ev.SPLIT_CSV)
    test_ids = set(split[split["split"] == "test"]["profile_id"])
    profiles = ev.read_profiles()
    profiles = profiles[profiles["profile_id"].isin(test_ids)]
    judged = judged_by_profile(ft._load_judgments())
    weights = ft.load_weights()
    print(f"{len(profiles)} profils de TEST ; poids S1 : {ft.WEIGHTS_JSON.name} (réglés sur les profils de développement uniquement)")

    lists, missing = {}, []
    for _, row in profiles.iterrows():
        profile = ev.build_profile(row, indexes, nlps, labels, model)
        lists[row["profile_id"]] = system_lists(corpus, profile, weights)
        unjudged = [o for system in ("S1", "S1+MMR") for o in lists[row["profile_id"]][system]
                    if o not in judged.get(row["profile_id"], {})]
        if unjudged:
            judge_rows, _ = ev.pool_tables(row, [(o, {}) for o in dict.fromkeys(unjudged)], corpus, labels)
            missing.extend(judge_rows)

    per_profile = evaluate(lists, judged, corpus)
    means, comparisons = summarise(per_profile)
    FINAL_CSV.parent.mkdir(exist_ok=True)
    means.round(3).to_csv(FINAL_CSV, index=False)
    per_profile.round(3).to_csv(PER_PROFILE_CSV, index=False)
    pd.set_option("display.width", 200)
    print("\nMoyennes sur les profils de test :")
    print(means.round(3).to_string(index=False))
    print("\nComparaisons par profil (intervalle à 95 %) :")
    print(comparisons.round(3).to_string(index=False))
    segments = dict(zip(profiles["profile_id"], profiles["segment"]))
    seg_table = by_segment(per_profile, segments)
    print("\nnDCG@5 par segment (profils de test) :")
    print(seg_table.round(3).to_string())
    seg_table.round(3).to_csv(FINAL_CSV.with_name("eval_par_segment.csv"))
    worst = worst_profiles(per_profile)
    print("\nLes 10 profils les plus faibles pour S1+MMR :")
    print(worst.round(3).to_string(index=False))
    worst.round(3).to_csv(FINAL_CSV.with_name("eval_pires_profils.csv"), index=False)
    if missing:
        TO_ANNOTATE_CSV.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(missing).to_csv(TO_ANNOTATE_CSV, index=False, encoding="utf-8-sig")
        print(f"\n{len(missing)} offres de S1 / S1+MMR n'ont pas de jugement (comptées 0, donc S1 est sous-estimé) : {TO_ANNOTATE_CSV}")
    print(f"\nÉcrit : {FINAL_CSV} et {PER_PROFILE_CSV}")


def main(argv=None):
    """Point d'entrée de la commande `run`.
    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`).
    """
    p = argparse.ArgumentParser(description="A11 : évaluation finale sur les profils de test")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("run").set_defaults(func=cmd_run)
    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
