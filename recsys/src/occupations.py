"""Relier chaque titre d'offre à un métier ESCO (plan A4, points 5 et 6).

En simple : pour « Senior Data Engineer - Remote », on cherche le métier ESCO qui lui ressemble le
plus (« ingénieur de données ») et on garde un score de confiance entre 0 et 1.

Comment ça marche :
  1. chaque métier ESCO est transformé en « embedding » (384 nombres qui représentent son sens) ;
  2. chaque titre d'offre distinct aussi (il y en a quelques milliers, donc c'est rapide) ;
  3. le métier dont l'embedding est le plus proche (cosinus) est choisi ;
  4. on vérifie à la main 100 titres pour choisir le seuil de confiance au-dessus duquel on accepte.

Quatre commandes, à lancer depuis recsys/ dans cet ordre :
    python -m src.occupations map                 # calcule les rapprochements (n'écrit pas dans MySQL)
    python -m src.occupations review              # tire 100 titres à vérifier à la main
    python -m src.occupations evaluate            # après vérification : précision par seuil
    python -m src.occupations apply --threshold 0.80   # écrit dans job_offers
"""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

import config

MODEL_NAME = "intfloat/multilingual-e5-small"
PREFIX = "query: "     # pour comparer deux textes courts du même genre, e5 demande « query: » des deux côtés
# Les scores d'e5 sont tous élevés (médiane ~0,90 sur nos titres) : les seuils du plan (0,75-0,85)
# n'éliminent rien. On teste donc des seuils plus hauts.
THRESHOLDS = [0.86, 0.88, 0.90, 0.92, 0.94, 0.96, 0.98]
SENIORITY = {"senior", "sr", "sr.", "junior", "jr", "jr."}
TRAILING_LEVEL = {"ii", "iii", "iv"}
PROCESSED_DIR = config.BASE_DIR / "data" / "processed"
REPORTS_DIR = config.BASE_DIR / "reports"
MAPPING_CSV = PROCESSED_DIR / "title_occupation.csv"
REVIEW_CSV = PROCESSED_DIR / "titles_to_check.csv"
HOLDOUT_CSV = PROCESSED_DIR / "titles_holdout.csv"
EMB_CACHE = PROCESSED_DIR / "occupations_embeddings.npz"


# --- Titres ------------------------------------------------------------------
def normalize_title(title):
    """« Senior Data Engineer - Remote (US) » -> « senior data engineer ».
    On enlève les parenthèses et ce qui suit un tiret ou une barre verticale (lieu, horaires...)."""
    original = " ".join(str(title).lower().split())
    cleaned = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", str(title))
    cleaned = re.split(r"\s[-–—@]\s|\s*\|\s*", cleaned)[0]
    cleaned = " ".join(cleaned.lower().split()).strip(" ,;:-/")
    return cleaned or original


def match_key(title):
    """Titre prêt à être comparé aux métiers : normalisé, sans « senior », « junior » ni « II/III ».
    Le niveau d'expérience est géré à part (level_num) ; le garder ici trompe le rapprochement
    (« senior software engineer » tombait sur « software manager »)."""
    words = normalize_title(title).split()
    kept = [w for w in words if w not in SENIORITY]
    if len(kept) > 1 and kept[-1] in TRAILING_LEVEL:
        kept = kept[:-1]
    return " ".join(kept) or normalize_title(title)


def group_titles(rows):
    """rows : (id, titre) -> ({id: titre à comparer}, Counter(titre à comparer -> nombre d'offres))."""
    by_id = {offer_id: match_key(title) for offer_id, title in rows}
    return by_id, Counter(by_id.values())


# --- Métiers et embeddings -----------------------------------------------------
def build_occupation_texts(rows, with_alts=False):
    """Une ou plusieurs phrases par métier (anglais, français, éventuellement synonymes).
    Retourne (textes, propriétaires) : propriétaires[i] est l'id du métier du texte i."""
    texts, owners = [], []
    for row in rows:
        names = [row["label_en"], row["label_fr"]]
        if with_alts:
            alts = row.get("alt_labels") or []
            names += json.loads(alts) if isinstance(alts, str) else list(alts)
        seen = set()
        for name in names:
            name = " ".join((name or "").split())
            if name and name.lower() not in seen:
                seen.add(name.lower())
                texts.append(name)
                owners.append(row["id"])
    return texts, owners


def load_model():
    """Charge le modèle d'embeddings multilingue utilisé pour comparer titres d'offres et métiers ESCO."""
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(MODEL_NAME)


def embed(model, texts):
    """Transforme des textes en embeddings normalisés (avec le préfixe attendu par ce modèle).

    Args:
        model: modèle chargé par `load_model`.
        texts: liste de textes.

    Returns:
        Un tableau (nombre de textes, taille du vecteur) en float32.
    """
    vectors = model.encode([PREFIX + t for t in texts], batch_size=64, normalize_embeddings=True,
                           show_progress_bar=True)
    return np.asarray(vectors, dtype=np.float32)


def occupation_embeddings(model, texts, cache_path=EMB_CACHE):
    """Calcule (ou relit) les embeddings des métiers. Le cache évite de tout refaire à chaque essai."""
    key = hashlib.sha1((MODEL_NAME + "\n" + "\n".join(texts)).encode("utf-8")).hexdigest()
    if cache_path and Path(cache_path).exists():
        cached = np.load(cache_path, allow_pickle=False)
        if str(cached["key"]) == key:
            return cached["emb"]
    emb = embed(model, texts)
    if cache_path:
        Path(cache_path).parent.mkdir(parents=True, exist_ok=True)
        np.savez(cache_path, key=key, emb=emb)
    return emb


def best_matches(title_vecs, occ_vecs, owners, top_k=3, chunk=1000):
    """Pour chaque titre : les top_k métiers DIFFÉRENTS les plus proches, [(id_métier, cosinus), ...].
    Les vecteurs sont déjà normalisés : le produit scalaire est le cosinus."""
    owners = np.asarray(owners)
    out = []
    for start in range(0, len(title_vecs), chunk):
        sims = title_vecs[start:start + chunk] @ occ_vecs.T
        k = min(top_k * 4, sims.shape[1])
        candidates = np.argpartition(-sims, k - 1, axis=1)[:, :k]
        for row, cand in enumerate(candidates):
            picked = []
            for j in cand[np.argsort(-sims[row, cand])]:
                occ = int(owners[j])
                if all(occ != p[0] for p in picked):
                    picked.append((occ, float(sims[row, j])))
                if len(picked) == top_k:
                    break
            out.append(picked)
    return out


def build_mapping(counts, matches, titles, labels):
    """Tableau final : une ligne par titre distinct, avec ses 3 meilleurs métiers."""
    rows = []
    for title, picked in zip(titles, matches):
        row = {"title": title, "n_offers": counts[title]}
        for rank in range(3):
            occ, conf = picked[rank] if rank < len(picked) else (None, None)
            row[f"occ{rank + 1}_id"] = occ
            row[f"occ{rank + 1}_label"] = labels.get(occ)
            row[f"conf{rank + 1}"] = None if conf is None else round(conf, 4)
        rows.append(row)
    return pd.DataFrame(rows).sort_values("n_offers", ascending=False).reset_index(drop=True)


# --- Choix du seuil -------------------------------------------------------------
def sample_titles(mapping, n=100, seed=config.SEED):
    """100 titres distincts tirés au hasard (graine fixe : le même tirage à chaque fois)."""
    sample = mapping.sample(n=min(n, len(mapping)), random_state=seed)
    out = sample[["title", "n_offers", "occ1_label", "conf1", "occ2_label", "occ3_label"]].copy()
    out["ok"] = ""      # à remplir à la main : 1 = le métier proposé est bon, 0 = mauvais
    return out.reset_index(drop=True)


def accepted_titles(mapping, threshold, margin):
    """Titres qui passent la règle d'acceptation (score >= seuil et écart >= marge)."""
    margin_col = margin_of(mapping["conf1"], mapping["conf2"])
    return mapping[(mapping["conf1"] >= threshold) & (margin_col >= margin)]


def holdout_sample(mapping, reviewed_titles, threshold, margin, n=40, seed=config.SEED + 1):
    """Titres NEUFS (jamais vérifiés) qui passent la règle : sert à contrôler que la précision mesurée
    ne vient pas d'un choix de règle ajusté sur les mêmes 100 titres."""
    pool = accepted_titles(mapping, threshold, margin)
    pool = pool[~pool["title"].isin(set(reviewed_titles))]
    out = pool.sample(n=min(n, len(pool)), random_state=seed)[
        ["title", "n_offers", "occ1_label", "conf1", "occ2_label", "occ3_label"]].copy()
    out["ok"] = ""
    return out.reset_index(drop=True)


def wilson_interval(successes, n, z=1.96):
    """Intervalle de confiance à 95 % d'une proportion (méthode de Wilson), adapté aux petits échantillons."""
    if n == 0:
        return (None, None)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / denom
    return (round(centre - half, 3), round(centre + half, 3))


def holdout_result(holdout):
    """Précision sur les titres neufs : par titre, et pondérée par le nombre d'offres."""
    done = holdout.copy()
    done["ok"] = pd.to_numeric(done["ok"], errors="coerce")
    done["n_offers"] = pd.to_numeric(done["n_offers"], errors="coerce").fillna(1)
    done = done[done["ok"].isin([0, 1])]
    n, good = len(done), int(done["ok"].sum())
    low, high = wilson_interval(good, n)
    weighted = float((done["ok"] * done["n_offers"]).sum() / done["n_offers"].sum()) if n else None
    return {"titres_verifies": n, "bons": good, "precision": round(good / n, 3) if n else None,
            "intervalle_95%": (low, high), "precision_ponderee_offres": None if weighted is None else round(weighted, 3)}


def evaluate_thresholds(mapping, reviewed, thresholds=THRESHOLDS):
    """Pour chaque seuil : précision sur les titres vérifiés, et part des titres/offres rattachés."""
    reviewed = reviewed.copy()
    reviewed["ok"] = pd.to_numeric(reviewed["ok"], errors="coerce")
    reviewed = reviewed[reviewed["ok"].isin([0, 1])].merge(mapping[["title", "conf1"]], on="title", how="left",
                                                            suffixes=("_r", ""))
    conf_col = "conf1_r" if "conf1_r" in reviewed else "conf1"
    total_offers = mapping["n_offers"].sum()
    rows = []
    for thr in thresholds:
        kept = reviewed[reviewed[conf_col] >= thr]
        accepted = mapping[mapping["conf1"] >= thr]
        rows.append({
            "seuil": thr,
            "titres_verifies_gardes": len(kept),
            "precision": round(float(kept["ok"].mean()), 3) if len(kept) else None,
            "titres_rattaches_%": round(100 * len(accepted) / len(mapping), 1),
            "offres_rattachees_%": round(100 * accepted["n_offers"].sum() / total_offers, 1),
        })
    return pd.DataFrame(rows)


MARGINS = [0.0, 0.01, 0.02, 0.03, 0.05, 0.08]
CONF_FLOORS = [0.86, 0.90]


def margin_of(conf1, conf2):
    """Écart entre le meilleur et le deuxième métier. Un grand écart = le modèle ne « hésite » pas."""
    return (conf1 - conf2.fillna(0)).round(4)


def evaluate_rules(mapping, reviewed, floors=CONF_FLOORS, margins=MARGINS):
    """Règle d'acceptation = score >= plancher ET écart avec le 2e métier >= marge.
    Pour chaque combinaison : précision sur les titres vérifiés et part des titres/offres rattachés."""
    reviewed = reviewed[["title", "ok"]].copy()
    reviewed["ok"] = pd.to_numeric(reviewed["ok"], errors="coerce")
    reviewed = reviewed[reviewed["ok"].isin([0, 1])].merge(mapping[["title", "conf1", "conf2"]], on="title")
    reviewed["margin"] = margin_of(reviewed["conf1"], reviewed["conf2"])
    mapping = mapping.assign(margin=margin_of(mapping["conf1"], mapping["conf2"]))
    total_offers = mapping["n_offers"].sum()
    rows = []
    for floor in floors:
        for margin in margins:
            kept = reviewed[(reviewed["conf1"] >= floor) & (reviewed["margin"] >= margin)]
            accepted = mapping[(mapping["conf1"] >= floor) & (mapping["margin"] >= margin)]
            rows.append({
                "score_min": floor, "ecart_min": margin, "titres_verifies_gardes": len(kept),
                "precision": round(float(kept["ok"].mean()), 3) if len(kept) else None,
                "titres_rattaches_%": round(100 * len(accepted) / len(mapping), 1),
                "offres_rattachees_%": round(100 * accepted["n_offers"].sum() / total_offers, 1),
            })
    return pd.DataFrame(rows)


def suggest_rule(table, target=0.80, min_kept=10):
    """Parmi les règles assez précises et appuyées sur assez de titres, celle qui rattache le plus d'offres."""
    ok = table[(table["precision"].fillna(0) >= target) & (table["titres_verifies_gardes"] >= min_kept)]
    return None if ok.empty else ok.sort_values("offres_rattachees_%", ascending=False).iloc[0].to_dict()


def stale_review(mapping, reviewed):
    """Titres dont le métier proposé a changé depuis la vérification (la table a été recalculée) :
    leur note 'ok' ne vaut plus rien."""
    merged = reviewed.merge(mapping[["title", "occ1_label"]], on="title", how="left", suffixes=("", "_now"))
    return int((merged["occ1_label"] != merged["occ1_label_now"]).sum())


def suggest_threshold(table, target=0.80, min_kept=10):
    """Le plus petit seuil dont la précision atteint la cible (donc le plus de couverture)."""
    ok = table[(table["precision"].fillna(0) >= target) & (table["titres_verifies_gardes"] >= min_kept)]
    return None if ok.empty else float(ok.iloc[0]["seuil"])


# --- Base de données -------------------------------------------------------------
def read_occupations(engine):
    """Lit les métiers ESCO de la base (occupations_ref).

    Args:
        engine: connexion SQLAlchemy à la base.

    Returns:
        Liste de dictionnaires (id, label_fr, label_en, alt_labels).
    """
    from sqlalchemy import text
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT id, label_fr, label_en, alt_labels FROM occupations_ref ORDER BY id")).fetchall()
    return [dict(zip(("id", "label_fr", "label_en", "alt_labels"), r)) for r in rows]


def read_titles(engine):
    """Lit le titre de chaque offre.

    Args:
        engine: connexion SQLAlchemy à la base.

    Returns:
        Liste de (id de l'offre, titre).
    """
    from sqlalchemy import text
    with engine.connect() as conn:
        return [(r[0], r[1]) for r in conn.execute(text("SELECT id, title FROM job_offers"))]


def write_assignments(engine, assignments):
    """assignments : liste de {id, occupation_id, occupation_conf}."""
    from src.esco import run_many
    run_many(engine, "UPDATE job_offers SET occupation_id = :occupation_id, occupation_conf = :occupation_conf "
                     "WHERE id = :id", assignments)


def read_table(path):
    """Relit un CSV en ne traitant comme « vide » que le vide : un titre « N/A » ou « None » reste un titre."""
    return pd.read_csv(path, keep_default_na=False, na_values=[""])


# --- Commandes -----------------------------------------------------------------------
def cmd_map(args):
    """Commande `map` : calcule pour chaque titre distinct les métiers ESCO les plus proches et écrit le tableau (CSV), sans toucher à MySQL."""
    from src.db import get_engine
    engine = get_engine()
    occupations = read_occupations(engine)
    labels = {o["id"]: o["label_en"] or o["label_fr"] for o in occupations}
    _, counts = group_titles(read_titles(engine))
    titles = sorted(counts)
    print(f"{len(occupations)} métiers ESCO, {sum(counts.values())} offres, {len(titles)} titres distincts")

    model = load_model()
    texts, owners = build_occupation_texts(occupations, with_alts=args.with_alts)
    occ_vecs = occupation_embeddings(model, texts, EMB_CACHE if not args.with_alts else None)
    title_vecs = embed(model, titles)
    mapping = build_mapping(counts, best_matches(title_vecs, occ_vecs, owners), titles, labels)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    mapping.to_csv(MAPPING_CSV, index=False, encoding="utf-8")
    print(f"Écrit : {MAPPING_CSV}")
    print("Répartition des scores du meilleur métier :")
    print(mapping["conf1"].describe(percentiles=[.1, .25, .5, .75, .9]).round(3).to_string())
    print("\nLes 10 titres les plus fréquents et leur métier :")
    print(mapping.head(10)[["title", "n_offers", "occ1_label", "conf1"]].to_string(index=False))


def cmd_review(args):
    """Commande `review` : tire des titres à vérifier à la main (colonne « ok » à remplir) ; refuse d'écraser un fichier existant sans `--force`."""
    if REVIEW_CSV.exists() and not args.force:
        raise SystemExit(f"{REVIEW_CSV} existe déjà (ta vérification est peut-être dedans). "
                         "Ajoute --force pour le remplacer.")
    sample = sample_titles(read_table(MAPPING_CSV), args.n)
    sample.to_csv(REVIEW_CSV, index=False, encoding="utf-8")
    print(f"{len(sample)} titres écrits dans {REVIEW_CSV}. Remplis la colonne « ok » (1 ou 0), "
          "puis lance : python -m src.occupations evaluate")


def cmd_holdout(args):
    """Commande `holdout` : tire des titres NEUFS (jamais vérifiés) parmi ceux qui passent la règle, pour mesurer la précision sans biais."""
    if HOLDOUT_CSV.exists() and not args.force:
        raise SystemExit(f"{HOLDOUT_CSV} existe déjà (ta vérification est peut-être dedans). Ajoute --force pour le remplacer.")
    mapping = read_table(MAPPING_CSV)
    already = read_table(REVIEW_CSV)["title"]
    sample = holdout_sample(mapping, already, args.threshold, args.margin, args.n)
    sample.to_csv(HOLDOUT_CSV, index=False, encoding="utf-8")
    pool = len(accepted_titles(mapping, args.threshold, args.margin))
    print(f"{len(sample)} titres NEUFS écrits dans {HOLDOUT_CSV} (tirés parmi {pool} titres qui passent la règle). "
          "Remplis « ok » avec la même règle que la première fois, puis : python -m src.occupations check-holdout")


def cmd_check_holdout(args):
    """Commande `check-holdout` : calcule la précision (avec intervalle à 95 %) sur les titres neufs vérifiés à la main."""
    result = holdout_result(read_table(HOLDOUT_CSV))
    print(f"Titres vérifiés : {result['titres_verifies']} (bons : {result['bons']})")
    print(f"Précision : {result['precision']}   intervalle à 95 % : {result['intervalle_95%']}")
    print(f"Précision pondérée par le nombre d'offres : {result['precision_ponderee_offres']}")


def cmd_evaluate(args):
    """Commande `evaluate` : calcule la précision de chaque seuil sur les titres vérifiés et signale ceux dont le métier proposé a changé depuis la vérification."""
    mapping = read_table(MAPPING_CSV)
    reviewed = read_table(REVIEW_CSV)
    done = pd.to_numeric(reviewed["ok"], errors="coerce").isin([0, 1]).sum()
    print(f"Titres vérifiés : {done} sur {len(reviewed)}")
    stale = stale_review(mapping, reviewed)
    if stale:
        print(f"ATTENTION : pour {stale} titres, le métier proposé a changé depuis ta vérification "
              "(la table a été recalculée). Refais « review --force » et la vérification.")
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    print("\n== Règle 1 : score seul ==")
    table = evaluate_thresholds(mapping, reviewed)
    print(table.to_string(index=False))
    table.to_csv(REPORTS_DIR / "occupation_threshold.csv", index=False, encoding="utf-8")

    print("\n== Règle 2 : score ET écart avec le 2e métier ==")
    rules = evaluate_rules(mapping, reviewed)
    print(rules.to_string(index=False))
    rules.to_csv(REPORTS_DIR / "occupation_rules.csv", index=False, encoding="utf-8")

    best = suggest_rule(rules)
    print("\nRègle conseillée (précision >= 80 %, assez de titres vérifiés, le plus d'offres rattachées) : "
          + (f"score >= {best['score_min']} et écart >= {best['ecart_min']} "
             f"(précision {best['precision']}, {best['offres_rattachees_%']} % des offres)" if best
             else "aucune : aucune règle n'atteint 80 % avec assez de titres vérifiés."))


def cmd_apply(args):
    """Commande `apply` : rattache chaque offre à son métier si le score atteint `--threshold` avec l'écart `--margin` sur le 2e candidat, et écrit job_offers.occupation_id et occupation_conf."""
    from src.db import get_engine
    engine = get_engine()
    mapping = read_table(MAPPING_CSV)
    best = mapping.set_index("title")[["occ1_id", "conf1", "conf2"]]
    by_id, _ = group_titles(read_titles(engine))
    assignments = []
    for offer_id, title in by_id.items():
        occ, conf, conf2 = best.loc[title]
        accepted = conf >= args.threshold and (conf - (0 if pd.isna(conf2) else conf2)) >= args.margin
        assignments.append({"id": offer_id, "occupation_id": int(occ) if accepted else None,
                            "occupation_conf": float(conf)})
    write_assignments(engine, assignments)
    attached = sum(a["occupation_id"] is not None for a in assignments)
    print(f"Règle (score >= {args.threshold}, écart >= {args.margin}) : {attached} offres sur {len(assignments)} rattachées à un métier "
          f"({100 * attached / len(assignments):.1f} %). occupation_conf est rempli pour toutes les offres.")


def main(argv=None):
    """Point d'entrée des commandes `map`, `review`, `holdout`, `check-holdout`, `evaluate` et `apply`.
    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`).
    """
    p = argparse.ArgumentParser(description="Relie les titres d'offres aux métiers ESCO")
    sub = p.add_subparsers(dest="command", required=True)
    m = sub.add_parser("map", help="calcule les rapprochements titre -> métier")
    m.add_argument("--with-alts", action="store_true", help="ajoute les synonymes français des métiers")
    m.set_defaults(func=cmd_map)
    r = sub.add_parser("review", help="tire les titres à vérifier à la main")
    r.add_argument("--n", type=int, default=100)
    r.add_argument("--force", action="store_true")
    r.set_defaults(func=cmd_review)
    h = sub.add_parser("holdout", help="tire des titres NEUFS qui passent la règle, pour la contrôler")
    h.add_argument("--threshold", type=float, required=True)
    h.add_argument("--margin", type=float, required=True)
    h.add_argument("--n", type=int, default=40)
    h.add_argument("--force", action="store_true")
    h.set_defaults(func=cmd_holdout)
    c = sub.add_parser("check-holdout", help="précision de la règle sur les titres neufs")
    c.set_defaults(func=cmd_check_holdout)
    e = sub.add_parser("evaluate", help="précision par seuil, après vérification")
    e.set_defaults(func=cmd_evaluate)
    a = sub.add_parser("apply", help="écrit occupation_id et occupation_conf dans job_offers")
    a.add_argument("--threshold", type=float, required=True, help="score minimum du meilleur métier")
    a.add_argument("--margin", type=float, default=0.0, help="écart minimum avec le deuxième métier")
    a.set_defaults(func=cmd_apply)
    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
