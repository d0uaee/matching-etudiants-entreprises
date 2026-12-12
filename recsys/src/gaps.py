"""A11 du plan : écarts de compétences. « Quelle compétence ouvrirait le plus d'offres à cette personne ? »

Principe (simple et vérifiable)
-------------------------------
1. On prend les offres candidates du profil (après filtres durs) et sa liste S1 actuelle (les 10 meilleures).
2. Parmi les 80 meilleures offres, on compte pour chaque compétence que le profil n'a pas : combien d'offres la demandent
   (la demande) et son poids IDF (une compétence rare compte plus). Priorité = demande x poids.
3. Pour les 10 compétences de plus forte priorité, on SIMULE : on ajoute la compétence au profil, on recalcule la note S1
   de toutes les candidates, et on compte les offres qui ENTRENT dans le top 10 (offers_unlocked).

Ce n'est pas une promesse : c'est « avec cette compétence, le moteur proposerait N offres de plus ».

4. Écriture : table `skill_gaps` (profile_id, skill_id, priority, offers_unlocked, computed_at), lue par le site. Les anciennes
   lignes du profil sont supprimées puis les nouvelles insérées, en une seule transaction. La demande (nombre d'offres) sert au
   calcul mais n'est pas stockée : la table n'a pas cette colonne.

Commandes (depuis recsys/) :
    python -m src.gaps show P01          # écarts d'un profil d'évaluation ou d'un profil de la base (id numérique), sans rien écrire
    python -m src.gaps run --profile 1   # calcule et écrit dans skill_gaps pour un profil de la base
    python -m src.gaps run --all         # idem pour tous les profils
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


def write_skill_gaps(engine, profile_id, gaps):
    """Remplace TOUTES les lignes du profil dans skill_gaps, en une seule transaction (tout ou rien)."""
    from sqlalchemy import text
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM skill_gaps WHERE profile_id = :p"), {"p": profile_id})
        if gaps:
            conn.execute(text("INSERT INTO skill_gaps (profile_id, skill_id, priority, offers_unlocked) "
                              "VALUES (:p, :s, :pr, :u)"),
                         [{"p": profile_id, "s": int(g["skill_id"]), "pr": float(g["priority"]), "u": int(g["offers_unlocked"])}
                          for g in gaps])


def cmd_run(args):
    """Commande `run` : calcule et écrit les écarts de compétences d'un profil de la base (`--profile`) ou de tous (`--all`)."""
    from sqlalchemy import text
    from src import recommend as rc
    engine, corpus, model, labels, _ = rc._setup()
    if args.all:
        with engine.connect() as conn:
            ids = [r[0] for r in conn.execute(text("SELECT id FROM candidate_profiles ORDER BY id"))]
    else:
        ids = [args.profile]
    for pid in ids:
        profile, db_id = rc._profile_for(engine, model, pid)
        if db_id is None:
            raise SystemExit("`run` écrit dans la base : utilise un identifiant de profil de la base, pas P01...P50 (pour ceux-là : `show`).")
        gaps = skill_gaps(corpus, profile, labels=labels)
        write_skill_gaps(engine, db_id, gaps)
        print(f"profil {db_id} : {len(gaps)} compétence(s) écrite(s) dans skill_gaps")


def cmd_show(args):
    """Commande `show` : affiche les écarts d'un profil (de la base ou d'évaluation) sans rien écrire."""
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
    """Point d'entrée des commandes `show` et `run`.
    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`).
    """
    p = argparse.ArgumentParser(description="A11 : écarts de compétences")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show")
    s.add_argument("profile")
    s.set_defaults(func=cmd_show)
    r = sub.add_parser("run")
    r.add_argument("--profile", type=int)
    r.add_argument("--all", action="store_true")
    r.set_defaults(func=cmd_run)
    args = p.parse_args(argv)
    if args.cmd == "run" and not args.all and args.profile is None:
        p.error("run : donne --profile ID ou --all")
    args.func(args)


if __name__ == "__main__":
    main()
