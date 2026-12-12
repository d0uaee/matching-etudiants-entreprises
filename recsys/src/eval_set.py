"""Jeu de test annoté (plan A8) : profils, pool d'offres à juger, accord entre juges, séparation dev/test.

En simple : pour savoir si nos recommandations sont BONNES, il faut une « vérité » : pour des profils types,
des personnes disent quelles offres leur conviennent. Ce fichier prépare tout cela :

  1. `profiles`  : lit resources/eval_profiles.csv (50 profils) et vérifie quelles compétences le dictionnaire y trouve ;
  2. `pool`      : pour chaque profil, rassemble les 10 premières offres de chaque système (B1, B2, B3 et la fusion) en
                   ~30 offres MÉLANGÉES, sans le nom du système, pour que le juge ne sache pas qui a proposé quoi ;
  3. `split`     : sépare 30 profils de développement (pour régler) et 20 de test (à ne plus toucher) ;
  4. `kappa`     : mesure à quel point deux juges sont d'accord (kappa pondéré quadratique, 1 = parfait, 0 = hasard) ;
  5. `merge`     : regroupe tous les fichiers de jugements dans reports/annotations.csv.

Les jugements : 2 = « je lui conseillerais de postuler tout de suite », 1 = « possible, avec un écart notable »,
0 = « non : autre métier ou exigence hors de portée ». Voir docs/guide_annotation.md.

Lancer depuis recsys/ :
    python -m src.eval_set profiles
    python -m src.eval_set pool
    python -m src.eval_set split
    python -m src.eval_set kappa --a claude --b adama
    python -m src.eval_set merge
"""
import argparse
import random
from pathlib import Path

import numpy as np
import pandas as pd

import config
from src import extract_skills as ex
from src import retrieve as rt

PROFILES_CSV = config.BASE_DIR / "resources" / "eval_profiles.csv"
EVAL_DIR = config.BASE_DIR / "data" / "processed" / "eval"
POOL_CSV, KEY_CSV, SPLIT_CSV = EVAL_DIR / "pool.csv", EVAL_DIR / "pool_key.csv", EVAL_DIR / "eval_split.csv"
ANNOTATIONS_CSV = config.BASE_DIR / "reports" / "annotations.csv"
SYSTEMS = ("B1", "B2", "B3", "FUS")       # FUS = fusion RRF ; elle sera remplacée par S1 quand A9 sera fait
PER_SYSTEM, POOL_MAX = 10, 35
TEST_PER_SEGMENT = {"informatique": 5, "donnees": 4, "gestion": 3, "ingenierie": 3, "commerce": 3, "autres": 2}   # 20 profils de test
LABELS = (0, 1, 2)


# --- Profils ----------------------------------------------------------------------------------------------------------
def read_profiles(path=PROFILES_CSV):
    """Lit les 50 profils d'évaluation (resources/eval_profiles.csv).

    Args:
        path: fichier CSV des profils.
    """
    return pd.read_csv(path, keep_default_na=False)


def build_profile(row, indexes, nlps, label_of, model=None):
    """Dictionnaire de profil comme en A7 : compétences trouvées dans le résumé (même dictionnaire que pour les CV)."""
    from src import embeddings as em
    found = ex.extract_offer(row["summary"], indexes[row["lang"]], nlps[row["lang"]])
    targets = [t.strip() for t in str(row["targets"]).split(";") if t.strip()]
    labels = [label_of[s] for s in found if s in label_of]
    profile = {"id": row["profile_id"], "occupation_labels": targets, "skills": {s: 3 for s in found}, "skill_labels": labels,
               "experience_titles": [], "languages": ["en", "fr"], "level_num": int(row["level_num"])}
    if model is not None:
        profile["embedding"] = em.encode(model, [em.profile_text(targets, labels, [])])[0]
    return profile


# --- Pool -----------------------------------------------------------------------------------------------------------------
def system_rankings(corpus, profile, n=PER_SYSTEM):
    """{système: [offer_id, ...]} : les n premières offres de chaque système, après filtres durs."""
    mask = rt.hard_filter(corpus, profile)
    out = {name: [o for o, _ in rt.run_engine(corpus, profile, name, n, mask)] for name in ("B1", "B2", "B3")}
    out["FUS"] = [o for o, _ in rt.candidates(corpus, profile, keep=n)]
    return out


def build_pool(rankings, cap=POOL_MAX, seed=0):
    """Réunit les listes, enlève les doublons, limite à `cap` offres et mélange.
    Renvoie [(offer_id, {système: rang})] dans un ordre aléatoire (donc sans indice sur l'origine)."""
    seen = {}
    for name, ids in rankings.items():
        for rank, offer_id in enumerate(ids, 1):
            seen.setdefault(offer_id, {})[name] = rank
    items = sorted(seen.items(), key=lambda kv: (-len(kv[1]), min(kv[1].values()), kv[0]))[:cap]   # les plus consensuelles d'abord
    random.Random(seed).shuffle(items)
    return items


def pool_tables(profile_row, pool, corpus, label_of):
    """(lignes pour le juge, lignes de la clé secrète) d'un profil."""
    judge, key = [], []
    for item, (offer_id, ranks) in enumerate(pool, 1):
        row = corpus.row_of[offer_id]
        skills = [label_of.get(corpus.skill_ids[j], str(corpus.skill_ids[j])) for j in corpus.skill_matrix[row].indices][:10]
        judge.append({"profile_id": profile_row["profile_id"], "item": item, "offer_id": offer_id,
                      "profil": f"{profile_row['targets']} | {profile_row['summary']}",
                      "offre_titre": corpus.titles[row], "contrat": corpus.contract[row], "pays": corpus.country[row],
                      "offre_extrait": corpus.texts[row][:600], "competences_offre": " ; ".join(skills), "note": ""})
        key.append({"profile_id": profile_row["profile_id"], "offer_id": offer_id,
                    "systemes": "|".join(f"{n}:{r}" for n, r in sorted(ranks.items()))})
    return judge, key


# --- Accord entre juges ----------------------------------------------------------------------------------------------------
def weighted_kappa(a, b, k=len(LABELS)):
    """Kappa pondéré quadratique : 1 = accord parfait, 0 = accord du au hasard. Une erreur 0↔2 pèse 4 fois une erreur 0↔1."""
    a, b = np.asarray(a, dtype=int), np.asarray(b, dtype=int)
    observed = np.zeros((k, k))
    for x, y in zip(a, b):
        observed[x, y] += 1
    expected = np.outer(observed.sum(axis=1), observed.sum(axis=0)) / observed.sum()
    weights = np.array([[(i - j) ** 2 for j in range(k)] for i in range(k)], dtype=float) / (k - 1) ** 2
    denominator = (weights * expected).sum()
    return float("nan") if denominator == 0 else float(1 - (weights * observed).sum() / denominator)


def read_judgments(path):
    """Un fichier de juge -> DataFrame (profile_id, offer_id, label) ; les lignes sans note sont ignorées."""
    table = pd.read_csv(path, keep_default_na=False)
    table["label"] = pd.to_numeric(table["note"], errors="coerce")
    table = table[table["label"].isin(LABELS)]
    return table[["profile_id", "offer_id", "label"]].astype({"label": int})


def kappa_between(first, second):
    """(kappa, nombre de jugements communs) pour deux DataFrames de jugements."""
    both = first.merge(second, on=["profile_id", "offer_id"], suffixes=("_a", "_b"))
    return (weighted_kappa(both["label_a"], both["label_b"]) if len(both) else float("nan")), len(both)


def disagreements(first, second, min_gap=2):
    """Jugements sur lesquels deux juges s'écartent d'au moins `min_gap` points (par défaut 2 : 0 contre 2).

    Args:
        first: jugements du premier juge (colonnes profile_id, offer_id, label).
        second: jugements du second juge (mêmes colonnes).
        min_gap: écart minimal pour être listé.
    """
    both = first.merge(second, on=["profile_id", "offer_id"], suffixes=("_a", "_b"))
    return both[(both["label_a"] - both["label_b"]).abs() >= min_gap]


# --- Séparation dev / test -----------------------------------------------------------------------------------------------------
def split_profiles(profiles, test_per_segment=TEST_PER_SEGMENT, seed=config.SEED):
    """Tire au sort, segment par segment, les profils de test ; tous les autres sont des profils de développement."""
    rng = random.Random(seed)
    rows = []
    for segment, group in profiles.groupby("segment", sort=True):
        ids = sorted(group["profile_id"])
        rng.shuffle(ids)
        test = set(ids[:test_per_segment.get(segment, 0)])
        rows += [{"profile_id": i, "segment": segment, "split": "test" if i in test else "dev"} for i in sorted(ids)]
    return pd.DataFrame(rows)


# --- Commandes ------------------------------------------------------------------------------------------------------------------
def cmd_profiles(args):
    """Commande `profiles` : affiche, pour chaque profil d'évaluation, les compétences que le dictionnaire y trouve (et signale ceux qui en ont moins de 3)."""
    from src.db import get_engine
    engine = get_engine()
    indexes, nlps, labels = ex.load_indexes(), ex.load_models(), ex.skill_labels(engine)
    for _, row in read_profiles().iterrows():
        profile = build_profile(row, indexes, nlps, labels)
        flag = "  <-- PEU DE COMPÉTENCES" if len(profile["skills"]) < 3 else ""
        print(f"{row['profile_id']} ({row['segment']}, {row['lang']}) {len(profile['skills'])} compétences : "
              f"{', '.join(profile['skill_labels'][:8])}{flag}")


def cmd_pool(args):
    """Commande `pool` : pour chaque profil, rassemble en une liste mélangée, sans nom de système, les offres de B1, B2, B3 et de la fusion à faire juger."""
    from src import embeddings as em
    from src.db import get_engine
    engine = get_engine()
    corpus, model = rt.load_corpus(engine), em.load_model()
    indexes, nlps, labels = ex.load_indexes(), ex.load_models(), ex.skill_labels(engine)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    judge_rows, key_rows = [], []
    for n, (_, row) in enumerate(read_profiles().iterrows()):
        profile = build_profile(row, indexes, nlps, labels, model)
        pool = build_pool(system_rankings(corpus, profile), seed=config.SEED + n)
        judge, key = pool_tables(row, pool, corpus, labels)
        judge_rows += judge; key_rows += key
        print(f"{row['profile_id']} : {len(pool)} offres à juger")
    pd.DataFrame(judge_rows).to_csv(POOL_CSV, index=False, encoding="utf-8-sig")
    pd.DataFrame(key_rows).to_csv(KEY_CSV, index=False, encoding="utf-8-sig")
    print(f"{len(judge_rows)} jugements à faire -> {POOL_CSV}\nclé secrète (quel système a proposé quoi) -> {KEY_CSV} : ne la montre pas aux juges")


def cmd_split(args):
    """Commande `split` : sépare les profils en développement (réglages) et test (gelé), et écrit eval_split.csv."""
    split = split_profiles(read_profiles())
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    split.to_csv(SPLIT_CSV, index=False, encoding="utf-8-sig")
    print(split.groupby(["segment", "split"]).size().unstack(fill_value=0).to_string())
    print(f"\nÉcrit dans {SPLIT_CSV}. Gèle maintenant le jeu de test : git add {SPLIT_CSV.name} (copie dans docs/) puis git tag jeu-de-test-v1")


def cmd_kappa(args):
    """Commande `kappa` : mesure l'accord entre deux juges (kappa pondéré quadratique) et liste les désaccords de 2 points."""
    first, second = read_judgments(EVAL_DIR / f"annotations_{args.a}.csv"), read_judgments(EVAL_DIR / f"annotations_{args.b}.csv")
    value, n = kappa_between(first, second)
    print(f"{n} jugements communs : kappa pondéré = {value:.3f}" + ("  (< 0,6 : relire les désaccords et corriger le guide)" if value < 0.6 else ""))
    gaps = disagreements(first, second)
    if len(gaps):
        print(f"\n{len(gaps)} désaccords de 2 points (0 contre 2) à relire :")
        print(gaps.head(30).to_string(index=False))


def cmd_merge(args):
    """Commande `merge` : regroupe les fichiers de jugements de tous les juges en un seul (annotations.csv)."""
    frames = []
    for path in sorted(EVAL_DIR.glob("annotations_*.csv")):
        table = read_judgments(path)
        table["annotator"] = path.stem.replace("annotations_", "")
        frames.append(table)
    merged = pd.concat(frames, ignore_index=True)
    ANNOTATIONS_CSV.parent.mkdir(exist_ok=True)
    merged.to_csv(ANNOTATIONS_CSV, index=False)
    print(merged.groupby("annotator").size().to_string(), f"\n-> {ANNOTATIONS_CSV}")


def main(argv=None):
    """Point d'entrée des commandes `profiles`, `pool`, `split`, `kappa` et `merge`.
    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`).
    """
    p = argparse.ArgumentParser(description="Jeu de test annoté (A8)")
    sub = p.add_subparsers(dest="command", required=True)
    for name, func in [("profiles", cmd_profiles), ("pool", cmd_pool), ("split", cmd_split), ("merge", cmd_merge)]:
        sub.add_parser(name).set_defaults(func=func)
    k = sub.add_parser("kappa")
    k.add_argument("--a", required=True); k.add_argument("--b", required=True)
    k.set_defaults(func=cmd_kappa)
    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
