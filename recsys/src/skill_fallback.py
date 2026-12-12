"""Repli par embeddings pour l'extraction de compétences (plan A5, point 3).

En simple : le dictionnaire (src/extract_skills.py) ne reconnaît que les mots qu'il connaît. Pour les lignes
d'une offre où il ne trouve RIEN (« soudure à l'arc », « lecture de plans »...), on demande à un modèle
d'embeddings quelle compétence ESCO ressemble le plus à la ligne. On ne garde la réponse que si elle est
SÛRE : score assez haut ET assez d'écart avec la 2e proposition (les scores e5 sont tous serrés autour de 0,8-0,9,
comme pour les métiers en A4 : un seuil seul ne suffit pas).

Les seuils ne sont pas devinés : on te fait vérifier ~150 propositions (commande `review`), puis `evaluate`
calcule la précision de chaque règle et conseille la meilleure, comme en A4.

Lancer depuis recsys/ :
    python -m src.skill_fallback review --n 150         # écrit data/processed/fallback_review.csv à remplir (colonne ok = 1 ou 0)
    python -m src.skill_fallback evaluate               # précision par règle (seuil, écart)
    python -m src.skill_fallback run --threshold T --margin M [--limit N] [--dry-run]
"""
import argparse
import hashlib
import time
from pathlib import Path

import numpy as np
import pandas as pd

import config
from src import extract_skills as ex
from src.occupations import best_matches, embed, load_model, wilson_interval

PROCESSED = config.BASE_DIR / "data" / "processed"
REVIEW_CSV = PROCESSED / "fallback_review.csv"
MIN_WORDS, MAX_WORDS = 2, 14
THRESHOLDS = [0.82, 0.84, 0.86, 0.88, 0.90, 0.92]
MARGINS = [0.0, 0.01, 0.02, 0.03, 0.05]


# --- Lignes sans compétence trouvée ------------------------------------------------------------------
def unmatched_units(text, index, nlp):
    """[(importance, ligne)] : lignes courtes où le dictionnaire n'a rien trouvé."""
    units = ex.split_units(text)
    out = []
    for (importance, unit), tokens in zip(units, ex.lemma_tokens([u for _, u in units], nlp)):
        words = len(unit.split())
        if not MIN_WORDS <= words <= MAX_WORDS:
            continue
        if ex.keep_ambiguous(ex.find_matches(tokens, index), tokens):
            continue
        out.append((importance, unit))
    return out


def accepted(matches, threshold, margin):
    """matches = [(skill_id, score), ...] triés. Renvoie (skill_id, score) si la règle est satisfaite, sinon None."""
    if not matches:
        return None
    best_id, best = matches[0]
    second = matches[1][1] if len(matches) > 1 else 0.0
    return (best_id, best) if best >= threshold and best - second >= margin else None


# --- Embeddings des compétences -------------------------------------------------------------------------
def skill_texts(rows, lang):
    """rows = [(id, label_fr, label_en)] -> (ids, textes) ; le libellé de la langue de l'offre, l'autre à défaut."""
    ids, texts = [], []
    for skill_id, fr, en in rows:
        label = (fr or en) if lang == "fr" else (en or fr)
        if label:
            ids.append(int(skill_id))
            texts.append(str(label))
    return ids, texts


def cached_embeddings(model, texts, name):
    """Embeddings d'une liste de textes, relus depuis un cache si les textes n'ont pas changé.

    Args:
        model: modèle d'embeddings.
        texts: liste de textes.
        name: nom du cache (fichier skill_embeddings_<name>.npz).

    Returns:
        Un tableau d'embeddings, un par texte.
    """
    key = hashlib.sha1("\n".join(texts).encode("utf-8")).hexdigest()
    path = PROCESSED / f"skill_embeddings_{name}.npz"
    if path.exists():
        cached = np.load(path, allow_pickle=False)
        if str(cached["key"]) == key:
            return cached["emb"]
    emb = embed(model, texts)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    np.savez(path, key=key, emb=emb)
    return emb


def suggest(units, model, skill_ids, skill_vecs, labels_by_id=None):
    """units = liste de textes. Renvoie pour chacun [(skill_id, score), (skill_id, score)] (top 2)."""
    if not units:
        return []
    unique = list(dict.fromkeys(units))              # beaucoup de lignes se répètent : on les calcule une fois
    vecs = embed(model, unique)
    found = dict(zip(unique, best_matches(vecs, skill_vecs, skill_ids, top_k=2)))
    return [found[u] for u in units]


def collect(offers, indexes, nlps):
    """[(offre, importance, ligne, langue)] pour toutes les lignes sans résultat du dictionnaire."""
    rows = []
    for offer in offers:
        lang = ex.pick_language(offer)
        for importance, unit in unmatched_units(offer["description"], indexes[lang], nlps[lang]):
            rows.append((offer, importance, unit, lang))
    return rows


def suggestions(rows, model, engine):
    """Ajoute à chaque ligne ses 2 meilleures compétences : [(offre, importance, ligne, [(id, score), ...])]."""
    from sqlalchemy import text
    with engine.connect() as conn:
        skills = [tuple(r) for r in conn.execute(text("SELECT id, label_fr, label_en FROM skills_ref"))]
    out = [None] * len(rows)
    for lang in ("en", "fr"):
        positions = [i for i, r in enumerate(rows) if r[3] == lang]
        if not positions:
            continue
        ids, texts = skill_texts(skills, lang)
        vecs = cached_embeddings(model, texts, lang)
        for i, top in zip(positions, suggest([rows[i][2] for i in positions], model, ids, vecs)):
            out[i] = (rows[i][0], rows[i][1], rows[i][2], top)
    return out


def sample_by_score(table, n, seed):
    """Tire un échantillon réparti sur toute l'échelle des scores, sinon il ne contiendrait que des cas faciles."""
    if table.empty:
        return table
    classes = pd.cut(table["score"], bins=[0, 0.84, 0.86, 0.88, 0.90, 0.92, 1.01])
    per_class = max(1, n // 6)
    parts = [g.sample(min(len(g), per_class), random_state=seed) for _, g in table.groupby(classes, observed=True)]
    return pd.concat(parts).sort_values("score", ascending=False)


# --- Évaluation -----------------------------------------------------------------------------------------------
def evaluate_rules(table):
    """table : colonnes score, margin, ok (1/0). Précision de chaque règle (seuil, écart) sur les lignes vérifiées."""
    reviewed = table[table["ok"].isin([0, 1])]
    rows = []
    for t in THRESHOLDS:
        for m in MARGINS:
            kept = reviewed[(reviewed["score"] >= t) & (reviewed["margin"] >= m)]
            n, good = len(kept), int(kept["ok"].sum())
            low, high = wilson_interval(good, n) if n else (0.0, 0.0)
            rows.append({"seuil": t, "ecart": m, "verifiees": n, "bonnes": good,
                         "precision": good / n if n else 0.0, "ic_bas": low, "ic_haut": high})
    return pd.DataFrame(rows)


def best_rule(rules, min_precision=0.8, min_rows=15):
    """La règle qui garde le plus de lignes avec une précision d'au moins 80 %."""
    ok = rules[(rules["precision"] >= min_precision) & (rules["verifiees"] >= min_rows)]
    return None if ok.empty else ok.sort_values(["verifiees", "precision"], ascending=False).iloc[0]


# --- Commandes --------------------------------------------------------------------------------------------------
def cmd_review(args):
    """Commande `review` : écrit des propositions de compétences à vérifier à la main (colonne « ok » à remplir) ; refuse d'écraser un fichier existant sans `--force`."""
    from src.db import get_engine
    if REVIEW_CSV.exists() and not args.force:
        raise SystemExit(f"{REVIEW_CSV} existe déjà (tes annotations !). Ajoute --force pour l'écraser.")
    engine = get_engine()
    indexes, nlps, labels = ex.load_indexes(), ex.load_models(), ex.skill_labels(engine)
    offers = ex.read_offers(engine, args.offers, only_pending=False, random_seed=args.seed)
    model = load_model()
    found = suggestions(collect(offers, indexes, nlps), model, engine)
    table = pd.DataFrame([{"offer_id": o["id"], "importance": imp, "ligne": unit,
                           "competence": labels.get(top[0][0], top[0][0]), "score": round(top[0][1], 4),
                           "margin": round(top[0][1] - (top[1][1] if len(top) > 1 else 0), 4), "ok": ""}
                          for o, imp, unit, top in found if top and top[0][1] >= THRESHOLDS[0]])
    sample = sample_by_score(table, args.n, args.seed)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    sample.to_csv(REVIEW_CSV, index=False, encoding="utf-8-sig")
    print(f"{len(sample)} propositions écrites dans {REVIEW_CSV}. Mets 1 dans « ok » si la compétence est bien "
          "demandée par la ligne, 0 sinon. Puis : python -m src.skill_fallback evaluate")


def cmd_evaluate(args):
    """Commande `evaluate` : calcule la précision de chaque règle (seuil, écart) sur les propositions vérifiées et conseille la meilleure."""
    table = pd.read_csv(REVIEW_CSV, keep_default_na=False)
    table["ok"] = pd.to_numeric(table["ok"], errors="coerce")
    print(f"{int(table['ok'].isin([0, 1]).sum())} lignes vérifiées sur {len(table)}")
    rules = evaluate_rules(table)
    print(rules.round(3).to_string(index=False))
    (config.BASE_DIR / "reports").mkdir(exist_ok=True)
    rules.to_csv(config.BASE_DIR / "reports" / "fallback_rules.csv", index=False)
    best = best_rule(rules)
    if best is None:
        print("\nAucune règle n'atteint 80 % de précision avec assez de lignes : le repli n'est pas assez fiable, "
              "on ne l'active pas (ou on monte le seuil et on vérifie plus de lignes).")
    else:
        print(f"\nRègle conseillée : seuil {best['seuil']}, écart {best['ecart']} -> {int(best['verifiees'])} lignes "
              f"gardées, précision {best['precision']:.0%} (IC {best['ic_bas']:.0%}-{best['ic_haut']:.0%})")


def cmd_run(args):
    """Commande `run` : applique la règle choisie (`--threshold`, `--margin`) aux offres et écrit les compétences trouvées dans offer_skills (confidence < 1) ; `--dry-run` n'écrit rien."""
    from sqlalchemy import text
    from src.db import get_engine
    engine = get_engine()
    indexes, nlps = ex.load_indexes(), ex.load_models()
    offers = ex.read_offers(engine, args.limit, only_pending=False)
    print(f"{len(offers)} offres")
    start = time.time()
    found = suggestions(collect(offers, indexes, nlps), load_model(), engine)
    per_offer = {}
    for offer, importance, unit, top in found:
        pick = accepted(top, args.threshold, args.margin)
        if pick:
            skill_id, score = pick
            kept = per_offer.setdefault(offer["id"], {})
            if kept.get(skill_id, (None, 0))[1] < score:
                kept[skill_id] = (importance, score)
    print(f"{sum(len(v) for v in per_offer.values())} compétences ajoutées sur {len(per_offer)} offres "
          f"({time.time() - start:.0f} s)")
    if args.dry_run:
        print("Essai à blanc : rien n'est écrit.")
        return
    from src.esco import chunks
    for block in chunks(list(per_offer.items()), 200):
        with engine.begin() as conn:
            for offer_id, skills in block:
                conn.execute(text("DELETE FROM offer_skills WHERE offer_id = :o AND source = 'extraction' AND confidence < 1"),
                             {"o": offer_id})
                existing = {r[0] for r in conn.execute(text("SELECT skill_id FROM offer_skills WHERE offer_id = :o"), {"o": offer_id})}
                rows = [{"o": offer_id, "s": s, "i": imp, "c": round(float(score), 4)}
                        for s, (imp, score) in skills.items() if s not in existing]
                if rows:
                    conn.execute(text("INSERT INTO offer_skills (offer_id, skill_id, importance, source, confidence) "
                                      "VALUES (:o, :s, :i, 'extraction', :c)"), rows)
    print("Écrit dans offer_skills (confidence = score du modèle, < 1).")


def main(argv=None):
    """Point d'entrée des commandes `review`, `evaluate` et `run`.
    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`).
    """
    p = argparse.ArgumentParser(description="Repli par embeddings pour les compétences")
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("review", help="écrit des propositions à vérifier à la main")
    r.add_argument("--n", type=int, default=150)
    r.add_argument("--offers", type=int, default=300, help="nombre d'offres tirées au hasard dont on prend les lignes")
    r.add_argument("--seed", type=int, default=config.SEED)
    r.add_argument("--force", action="store_true")
    r.set_defaults(func=cmd_review)
    e = sub.add_parser("evaluate", help="précision de chaque règle sur les lignes vérifiées")
    e.set_defaults(func=cmd_evaluate)
    u = sub.add_parser("run", help="ajoute les compétences trouvées par le repli à offer_skills")
    u.add_argument("--threshold", type=float, required=True)
    u.add_argument("--margin", type=float, required=True)
    u.add_argument("--limit", type=int, default=None)
    u.add_argument("--dry-run", action="store_true")
    u.set_defaults(func=cmd_run)
    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
