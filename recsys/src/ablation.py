"""A13 du plan : ablations (que se passe-t-il si on retire un groupe de critères ?) et analyse des échecs.

Ablation, en simple
-------------------
S1 est une somme pondérée de 11 critères. Pour savoir ce qui compte vraiment, on RETIRE un groupe de critères (poids mis à 0,
les autres poids sont remis à somme 1) et on regarde de combien le nDCG@5 baisse. Si rien ne baisse, le groupe ne sert à rien ;
si ça baisse beaucoup, il est important. On compare PROFIL PAR PROFIL (même profil, avec et sans le groupe) avec un
intervalle à 95 %.

Comme dans `features fit`, on reclasse les offres JUGÉES de chaque profil (c'est la seule façon d'être équitable : une offre
non jugée vaudrait 0 et pénaliserait à tort la variante).

Groupes :  couverture  = skill_cover, required_cover, nice_cover, skill_precision
           semantique  = bm25, embedding, title_match
           niveau_lieu = level_fit, contract_fit, location_fit
           recence     = freshness

Commandes (depuis recsys/) :
    python -m src.ablation run                      # ablations sur les profils de développement ET de test
    python -m src.ablation failures P36 P25 P46     # les 10 offres de S1+MMR de ces profils, avec leur jugement
"""
import argparse

import numpy as np
import pandas as pd

import config
from src import evaluate as evl
from src import features as ft

GROUPS = {
    "couverture": ("skill_cover", "required_cover", "nice_cover", "skill_precision"),
    "semantique": ("bm25", "embedding", "title_match"),
    "niveau_lieu": ("level_fit", "contract_fit", "location_fit"),
    "recence": ("freshness",),
}
ABLATION_CSV = config.BASE_DIR / "reports" / "ablations.csv"


def without_group(weights, group):
    """Vecteur de poids (ordre ft.FEATURES) sans les critères du groupe, renormalisé à somme 1."""
    w = np.array(weights, dtype=float).copy()
    for name in GROUPS[group]:
        w[ft.FEATURES.index(name)] = 0.0
    total = w.sum()
    return w / total if total > 0 else w


def ndcg_by_profile(groups, weights, k=5):
    """{profil: nDCG@k} en reclassant les offres jugées de chaque profil avec ces poids. groups = [(profil, features, notes)]."""
    out = {}
    for pid, feats, gains in groups:
        value = ft.ndcg_matrix(np.atleast_2d(weights) @ feats.T, gains, k)
        if value is not None:
            out[pid] = float(value[0])
    return out


def ablate(groups, weights, k=5):
    """DataFrame : une ligne par variante (S1 complet, puis un groupe retiré à la fois) avec nDCG@k moyen et écart apparié."""
    full = ndcg_by_profile(groups, weights, k)
    pids = sorted(full)
    base = np.array([full[p] for p in pids])
    mean, lo, hi = evl.bootstrap_ci(base)
    rows = [{"variante": "S1 complet", "ndcg5": mean, "ecart": 0.0, "ecart_bas": 0.0, "ecart_haut": 0.0,
             "profils_ou_ca_baisse": 0, "profils_ou_ca_monte": 0, "verdict": "", "profils": len(pids)}]
    for group in GROUPS:
        part = ndcg_by_profile(groups, without_group(weights, group), k)
        values = np.array([part[p] for p in pids])
        diff, dlo, dhi, up, down = evl.paired_difference(values, base)
        rows.append({"variante": f"sans {group}", "ndcg5": values.mean(), "ecart": diff, "ecart_bas": dlo, "ecart_haut": dhi,
                     "profils_ou_ca_baisse": down, "profils_ou_ca_monte": up,
                     "verdict": "net" if (dlo > 0 or dhi < 0) else "non concluant", "profils": len(pids)})
    return pd.DataFrame(rows)


def cmd_run(args):
    """Commande `run` : pour chaque groupe de critères, retire-le et compare le nDCG@5 profil par profil avec S1 complet (profils de développement puis de test), avec intervalle à 95 %."""
    from src import embeddings as em
    from src import eval_set as ev
    from src import extract_skills as ex
    from src import retrieve as rt
    from src.db import get_engine
    engine = get_engine()
    corpus, model = rt.load_corpus(engine), em.load_model()
    indexes, nlps, labels = ex.load_indexes(), ex.load_models(), ex.skill_labels(engine)
    split = pd.read_csv(ev.SPLIT_CSV)
    judgments = ft._load_judgments()
    weights = np.asarray(ft.load_weights(), dtype=float)
    profiles_all = ev.read_profiles()
    pd.set_option("display.width", 200)
    tables = []
    for part in ("dev", "test"):
        ids = set(split[split["split"] == part]["profile_id"])
        groups = ft._judged_groups(corpus, profiles_all[profiles_all["profile_id"].isin(ids)], judgments, indexes, nlps, labels, model)
        table = ablate(groups, weights)
        table.insert(0, "jeu", part)
        tables.append(table)
        print(f"\nAblations sur les profils de {'développement' if part == 'dev' else 'test'} (nDCG@5 en reclassant les offres jugées) :")
        print(table.round(3).to_string(index=False))
    ABLATION_CSV.parent.mkdir(exist_ok=True)
    pd.concat(tables).round(3).to_csv(ABLATION_CSV, index=False)
    print(f"\nÉcrit : {ABLATION_CSV}")


def cmd_failures(args):
    """Pour chaque profil demandé : la liste S1+MMR avec le jugement de chaque offre, pour classer la cause de l'échec."""
    from datetime import date
    from src import recommend as rc
    engine, corpus, model, labels, companies = rc._setup()
    judged = evl.judged_by_profile(ft._load_judgments())
    for name in args.profiles:
        profile, _ = rc._profile_for(engine, model, name)
        print("\n" + "=" * 100)
        print(f"{name} : {rc.describe_profile(corpus, profile)}")
        recs = rc.recommend(corpus, profile, labels=labels, companies=companies, today=date.today())
        for r in recs:
            row = corpus.row_of[r["offer_id"]]
            label = judged.get(name, {}).get(r["offer_id"])
            why = r["explanation"]
            reasons = "; ".join(str(x) for x in why.get("reasons", [])[:3])
            print(f"{r['rank']:2d}. [jugement {label if label is not None else '?'}] {corpus.titles[row][:60]:60s} S1={r['score']:.2f}")
            print(f"      communes: {why.get('common_skills')} | manquantes: {why.get('missing_skills')}")
            print(f"      raisons : {reasons}")


def main(argv=None):
    """Point d'entrée des commandes `run` et `failures`.
    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`).
    """
    p = argparse.ArgumentParser(description="Ablations et analyse des échecs")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run").set_defaults(func=cmd_run)
    f = sub.add_parser("failures")
    f.add_argument("profiles", nargs="+")
    f.set_defaults(func=cmd_failures)
    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
