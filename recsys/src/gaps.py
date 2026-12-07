"""A11 du plan : écarts de compétences. « Quelle compétence ouvrirait le plus d'offres à cette personne ? »

Principe (simple et vérifiable)
-------------------------------
1. On prend les offres candidates du profil (après filtres durs) et sa liste S1 actuelle (les 10 meilleures).
2. Parmi les 80 meilleures offres, on compte pour chaque compétence que le profil n'a pas : combien d'offres la demandent
   (la demande) et son poids IDF (une compétence rare compte plus). Priorité = demande x poids.
3. Pour les 10 compétences de plus forte priorité, on SIMULE : on ajoute la compétence au profil, on recalcule la note S1
   de toutes les candidates, et on compte les offres qui ENTRENT dans le top 10 (offers_unlocked).

Ce n'est pas une promesse : c'est « avec cette compétence, le moteur proposerait N offres de plus ». Rien n'est écrit
en base (la table skill_gaps n'existe pas encore : à définir avec la personne B).

Commande (depuis recsys/) :
    python -m src.gaps show P01          # écarts d'un profil d'évaluation ou d'un profil de la base (id numérique)
"""
import argparse
from datetime import date

import numpy as np
from scipy import sparse

from src import features as ft

# Compétences trop générales pour être un conseil (elles apparaissent dans presque toutes les offres, ou viennent d'une
# extraction bruitée comme « grammar »). Choix éditorial, écrit ici pour qu'on puisse le relire et le changer.
GENERIC_SKILLS = {"communication", "computer science", "grammar", "meet deadlines", "database"}

TOP_SKILLS = 10      # nombre de compétences proposées
POOL = 80            # on regarde les demandes dans les 80 meilleures offres
LIST_SIZE = 10


def _scores(corpus, profile, ctx, rows, weights):
    feats = ft.compute_features(corpus, profile, rows, ctx)
    return feats @ weights


def _with_skill(corpus, profile, ctx, skill_id):
    """Copie du profil et du contexte avec une compétence de plus (on ne recalcule pas BM25 ni embeddings)."""
    new_profile = dict(profile)
    new_profile["skills"] = {**profile.get("skills", {}), skill_id: 3}
    col = corpus.col_of[skill_id]
    vec = ctx["vec"].tolil()
    vec[col, 0] = 1.0
    new_ctx = dict(ctx)
    new_ctx["vec"] = sparse.csr_matrix(vec)
    new_ctx["profile_weight"] = ctx["profile_weight"] + float(corpus.skill_weights.get(skill_id, 1.0))
    return new_profile, new_ctx


def skill_gaps(corpus, profile, labels=None, weights=None, today=None, top=TOP_SKILLS):
    """[{"skill_id", "skill", "demand", "priority", "offers_unlocked"}], de la plus utile à la moins utile."""
    weights = ft.load_weights() if weights is None else weights
    ctx = ft.make_context(corpus, profile, today or date.today())
    rows = ctx["cand_rows"]
    if not rows:
        return []
    base = _scores(corpus, profile, ctx, rows, weights)
    order = np.argsort(-base, kind="stable")
    pool = [rows[i] for i in order[:POOL]]
    base_top = {int(corpus.ids[rows[i]]) for i in order[:LIST_SIZE]}

    owned = {corpus.col_of[s] for s in profile.get("skills", {}) if s in corpus.col_of}
    demand = np.asarray((corpus.skill_matrix[pool] > 0).sum(axis=0)).ravel()
    ranked = []
    for j in np.argsort(-demand):
        if demand[j] == 0:
            break
        if int(j) in owned:
            continue
        sid = corpus.skill_ids[j]
        if str((labels or {}).get(sid, "")).strip().lower() in GENERIC_SKILLS:
            continue
        ranked.append((sid, int(demand[j]), float(demand[j]) * float(corpus.skill_weights.get(sid, 1.0))))
    ranked.sort(key=lambda t: -t[2])

    out = []
    for sid, dem, priority in ranked[:top]:
        new_profile, new_ctx = _with_skill(corpus, profile, ctx, sid)
        new = _scores(corpus, new_profile, new_ctx, rows, weights)
        new_top = {int(corpus.ids[rows[i]]) for i in np.argsort(-new, kind="stable")[:LIST_SIZE]}
        out.append({"skill_id": sid, "skill": (labels or {}).get(sid, str(sid)), "demand": dem,
                    "priority": round(priority, 2), "offers_unlocked": len(new_top - base_top)})
    out.sort(key=lambda r: (-r["offers_unlocked"], -r["priority"]))
    return out


def cmd_show(args):
    from src import recommend as rc
    engine, corpus, model, labels, _ = rc._setup()
    profile, _ = rc._profile_for(engine, model, args.profile)
    print(rc.describe_profile(corpus, profile))
    gaps = skill_gaps(corpus, profile, labels=labels)
    if not gaps:
        print("Aucune compétence à proposer (profil sans offres candidates).")
        return
    print(f"\n{'compétence':40s} demande  priorité  offres débloquées")
    for g in gaps:
        print(f"{g['skill'][:40]:40s} {g['demand']:7d}  {g['priority']:8.1f}  {g['offers_unlocked']:17d}")


def main(argv=None):
    p = argparse.ArgumentParser(description="A11 : écarts de compétences")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show")
    s.add_argument("profile")
    s.set_defaults(func=cmd_show)
    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
