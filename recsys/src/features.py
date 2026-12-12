"""Étage 2 : bien classer les ~200 offres candidates avec 11 critères et la formule S1 (plan A9).

En simple : l'étage 1 (A7) a trouvé 200 offres plausibles. Ici on donne à chacune une note entre 0 et 1 pour
CHAQUE critère (par exemple : « combien des compétences demandées possède le candidat ? »), puis on fait une
somme pondérée :

        S1(offre, profil) = poids_1 x critère_1 + poids_2 x critère_2 + ... + poids_11 x critère_11

Les 11 poids sont positifs et leur somme vaut 1. Ils sont choisis par recherche aléatoire guidée sur les
profils de DÉVELOPPEMENT annotés en A8 (jamais sur les profils de test), puis écrits dans
resources/s1_weights.json. Une formule à poids visibles permet d'EXPLIQUER chaque recommandation (A10).

    python -m src.features fit                 # règle les poids sur les profils de développement -> resources/s1_weights.json
    python -m src.features demo P01            # montre les 10 premières offres de S1 pour un profil de test, critère par critère
"""
import argparse
import json
import re
from datetime import date

import numpy as np

import config
from src import retrieve as rt

FEATURES = ("bm25", "embedding", "skill_cover", "required_cover", "nice_cover", "skill_precision",
            "title_match", "level_fit", "contract_fit", "location_fit", "freshness")
EXPLAIN = {   # phrase utilisée pour expliquer à quoi sert chaque critère
    "bm25": "mots du profil retrouvés dans l'offre", "embedding": "sens proche entre le profil et l'offre",
    "skill_cover": "part des compétences de l'offre que tu as", "required_cover": "part des compétences REQUISES que tu as",
    "nice_cover": "part des compétences souhaitées que tu as", "skill_precision": "part de tes compétences utiles pour l'offre",
    "title_match": "intitulé proche de ton métier visé", "level_fit": "niveau (stage, junior, senior) adapté",
    "contract_fit": "type de contrat souhaité", "location_fit": "lieu ou télétravail compatible", "freshness": "échéance encore lointaine",
}
DEFAULT_WEIGHTS = {"bm25": 0.10, "embedding": 0.20, "skill_cover": 0.10, "required_cover": 0.15, "nice_cover": 0.03,
                   "skill_precision": 0.07, "title_match": 0.15, "level_fit": 0.08, "contract_fit": 0.04,
                   "location_fit": 0.05, "freshness": 0.03}
WEIGHTS_JSON = config.BASE_DIR / "resources" / "s1_weights.json"
REPORT_CSV = config.BASE_DIR / "reports" / "s1_fit.csv"

SENIOR_RE = re.compile(r"\b(senior|sr|lead|principal|staff|manager|head|director|chief|architect|expert|confirm[ée])\b", re.I)
JUNIOR_RE = re.compile(r"\b(junior|jr|entry|d[ée]butant|graduate|trainee)\b", re.I)
INTERN_RE = re.compile(r"\b(intern|internship|stagiaire|stage|apprenti|alternance|apprentice)\b", re.I)


# --- Petits outils ---------------------------------------------------------------------------------------------------
def offer_level(title, contract=""):
    """Niveau deviné d'après l'intitulé : 0 stage, 1 junior, 2 confirmé (par défaut), 3 senior."""
    if contract == "stage" or INTERN_RE.search(title or ""):
        return 0
    if JUNIOR_RE.search(title or ""):
        return 1
    if SENIOR_RE.search(title or ""):
        return 3
    return 2


def _stem(token):
    return token[:-1] if len(token) > 3 and token.endswith("s") else token


# Mots de métier trop généraux pour dire quoi que ce soit : « ingénieur » ne distingue ni un électricien d'un ingénieur
# machine learning, ni « manager » un acheteur d'un chef de projet. On les ignore dans la CIBLE du profil (sauf si la cible
# n'est faite que de mots généraux : on les garde alors, sinon rien ne pourrait correspondre).
GENERIC_TITLE_WORDS = {"ingenieur", "engineer", "manager", "developpeur", "developer", "responsable", "specialiste", "specialist",
                       "technicien", "technician", "analyste", "analyst", "consultant", "assistant", "senior", "junior",
                       "stage", "stagiaire", "intern", "internship", "alternance"}


# False = comportement de la version évaluée (S1 v1, résultats du rapport). Essayé à True : le nDCG@5 de S1 sur le test est passé de
# 0,843 à 0,781 (voir le rapport, section 9). Comme l'idée venait des échecs de profils de TEST, elle n'est pas adoptée.
IGNORE_GENERIC_TITLE_WORDS = False


def target_tokens(label, ignore_generic=None):
    """Mots d'un métier visé retenus pour title_match (sans les mots généraux si l'option est active)."""
    tokens = title_tokens(label)
    if IGNORE_GENERIC_TITLE_WORDS if ignore_generic is None else ignore_generic:
        return (tokens - GENERIC_TITLE_WORDS) or tokens
    return tokens


def title_tokens(text):
    """Mots d'un titre, ramenés à leur forme de base (pour comparer deux titres).

    Args:
        text: le titre (None accepté).

    Returns:
        L'ensemble des mots racinisés.
    """
    return {_stem(t) for t in rt.tokenize(text or "")}


def normalise_weights(weights):
    """Met les poids dans l'ordre des 11 critères, sans valeur négative, avec une somme égale à 1.

    Args:
        weights: {nom du critère: poids}. Un critère absent compte 0.

    Returns:
        Un tableau numpy de 11 poids ; poids égaux si tout est nul.
    """
    w = np.array([max(float(weights.get(name, 0.0)), 0.0) for name in FEATURES])
    return w / w.sum() if w.sum() > 0 else np.full(len(FEATURES), 1 / len(FEATURES))


def load_weights(path=WEIGHTS_JSON):
    """Poids réglés par `fit` s'ils existent, sinon les poids de départ."""
    try:
        return normalise_weights(json.loads(path.read_text(encoding="utf-8"))["weights"])
    except (FileNotFoundError, KeyError, ValueError):
        return normalise_weights(DEFAULT_WEIGHTS)


# --- Les 11 critères --------------------------------------------------------------------------------------------------
def make_context(corpus, profile, today=None):
    """Ce qu'il faut calculer UNE fois par profil : scores des moteurs sur tout le corpus et bornes de normalisation."""
    from scipy import sparse
    today = today or date.today()
    cand_rows = [corpus.row_of[o] for o, _ in rt.candidates(corpus, profile)]
    b1, b3 = rt.scores_b1(corpus, profile), rt.scores_b3(corpus, profile)
    cols = [corpus.col_of[s] for s in profile.get("skills", {}) if s in corpus.col_of]
    weights = np.array([corpus.skill_weights.get(corpus.skill_ids[j], 1.0) for j in cols], dtype=np.float32)
    # vecteur de 0/1 : la matrice des offres porte déjà w(s), donc offre x profil = somme des w(s) des compétences COMMUNES
    # (avec des poids des deux côtés, on obtiendrait w(s) au carré, ce qui n'est pas un pourcentage)
    vec = sparse.csr_matrix((np.ones(len(cols), dtype=np.float32), (cols, np.zeros(len(cols), dtype=int))), shape=(len(corpus.skill_ids), 1))
    ref = cand_rows or list(range(len(corpus.ids)))
    return {"today": today, "b1": b1, "b3": b3, "vec": vec, "profile_weight": float(weights.sum()),
            "bm25_max": float(b1[ref].max()) or 1.0, "emb_lo": float(b3[ref].min()), "emb_hi": float(b3[ref].max()),
            "targets": [target_tokens(t) for t in profile.get("occupation_labels", []) if t], "cand_rows": cand_rows}


def _ratio(num, den):
    """num / den, ou 0 quand den vaut 0 (offre sans compétence connue de ce type)."""
    out = np.zeros_like(num, dtype=np.float32)
    np.divide(num, den, out=out, where=den > 0)
    return np.clip(out, 0.0, 1.0)


def compute_features(corpus, profile, rows, ctx=None):
    """Matrice (len(rows), 11) : une ligne par offre, une colonne par critère, toutes les valeurs entre 0 et 1."""
    ctx = ctx or make_context(corpus, profile)
    rows = np.asarray(rows, dtype=int)
    out = np.zeros((len(rows), len(FEATURES)), dtype=np.float32)
    col = {name: i for i, name in enumerate(FEATURES)}

    out[:, col["bm25"]] = np.clip(ctx["b1"][rows] / ctx["bm25_max"], 0, 1)
    span = ctx["emb_hi"] - ctx["emb_lo"]      # les cosinus e5 sont tassés (0,83-0,97) : on les étale sur les candidats
    out[:, col["embedding"]] = np.clip((ctx["b3"][rows] - ctx["emb_lo"]) / span, 0, 1) if span > 1e-6 else 0.0

    all_m = corpus.skill_matrix[rows]
    total = np.asarray(all_m.sum(axis=1)).ravel()
    matched = np.asarray((all_m @ ctx["vec"]).todense()).ravel()
    out[:, col["skill_cover"]] = _ratio(matched, total)
    out[:, col["skill_precision"]] = np.clip(matched / ctx["profile_weight"], 0, 1) if ctx["profile_weight"] > 0 else 0.0
    if corpus.required_matrix is not None:
        req_m = corpus.required_matrix[rows]
        req_total = np.asarray(req_m.sum(axis=1)).ravel()
        req_matched = np.asarray((req_m @ ctx["vec"]).todense()).ravel()
        nice_total, nice_matched = np.maximum(total - req_total, 0), np.maximum(matched - req_matched, 0)
        # une offre sans compétence « requise » reconnue : on retombe sur la couverture de toutes ses compétences
        out[:, col["required_cover"]] = np.where(req_total > 0, _ratio(req_matched, req_total), out[:, col["skill_cover"]])
        out[:, col["nice_cover"]] = _ratio(nice_matched, nice_total)
    else:
        out[:, col["required_cover"]] = out[:, col["skill_cover"]]

    wanted = int(profile["level_num"]) if profile.get("level_num") is not None else None
    for k, row in enumerate(rows):
        title = corpus.titles[row]
        tokens = title_tokens(title)
        out[k, col["title_match"]] = max((len(t & tokens) / len(t) for t in ctx["targets"] if t), default=0.0)
        out[k, col["level_fit"]] = 0.5 if wanted is None else 1.0 - abs(offer_level(title, corpus.contract[row]) - wanted) / 3.0
        prefs = profile.get("contract_prefs")
        offer_contract = corpus.contract[row]
        out[k, col["contract_fit"]] = 0.5 if (not prefs or not offer_contract) else (1.0 if offer_contract in prefs else 0.0)
        country = rt.normalise_country(profile.get("country"))
        if corpus.remote[row] == "oui":
            out[k, col["location_fit"]] = 1.0 if profile.get("remote_pref") in (None, "", "oui", "hybride") else 0.7
        elif country and corpus.country[row]:
            out[k, col["location_fit"]] = 1.0 if corpus.country[row] == country else 0.2
        else:
            out[k, col["location_fit"]] = 0.5
        deadline = corpus.deadline[row]
        platform = corpus.source is None or corpus.source[row] == "plateforme"
        out[k, col["freshness"]] = min(max((deadline - ctx["today"]).days, 0) / 30.0, 1.0) if (deadline and platform) else 0.5
    return out


# --- Le système S1 ----------------------------------------------------------------------------------------------------
def recommend_s1(corpus, profile, k=10, weights=None, today=None):
    """[(offer_id, score S1)] : les k meilleures offres, même forme que les systèmes B0 à B3."""
    weights = load_weights() if weights is None else weights
    ctx = make_context(corpus, profile, today)
    if not ctx["cand_rows"]:
        return []
    feats = compute_features(corpus, profile, ctx["cand_rows"], ctx)
    scores = feats @ weights
    order = np.argsort(-scores, kind="stable")[:k]
    return [(int(corpus.ids[ctx["cand_rows"][i]]), float(scores[i])) for i in order]


def explain(feature_row, weights, top=3, baseline=None):
    """Les `top` critères qui expliquent la note : [(critère, contribution, phrase)].

    Sans `baseline` : les critères qui pèsent le plus dans la note (niveau et sens reviennent presque toujours, car presque
    toutes les offres en ont un peu). Avec `baseline` (moyenne des critères sur les offres candidates) : ceux où CETTE offre
    fait mieux que la moyenne des candidates, donc ce qui la distingue vraiment ; si aucun, on retombe sur le premier cas."""
    contributions = feature_row * weights
    if baseline is not None:
        advantage = (feature_row - baseline) * weights
        if (advantage > 0).any():
            contributions = np.where(advantage > 0, advantage, 0.0)
    best = np.argsort(-contributions)[:top]
    return [(FEATURES[i], float(contributions[i]), EXPLAIN[FEATURES[i]]) for i in best if contributions[i] > 0]


# --- Mesure et réglage des poids ----------------------------------------------------------------------------------------
def ndcg_matrix(scores, gains, k=10):
    """nDCG@k de chaque ligne de `scores` (m jeux de poids x n offres jugées) ; `gains` = note 0/1/2 de chaque offre.
    nDCG = (somme des notes des k premières offres, pondérées par 1/log2(rang+1)) / (la même somme dans l'ordre idéal)."""
    gains = np.asarray(gains, dtype=float)
    k = min(k, len(gains))
    discount = 1.0 / np.log2(np.arange(2, k + 2))
    ideal = (np.sort(gains)[::-1][:k] * discount).sum()
    if ideal <= 0:
        return None
    order = np.argsort(-np.atleast_2d(scores), axis=1, kind="stable")[:, :k]
    return (gains[order] * discount).sum(axis=1) / ideal


def mean_ndcg(weight_sets, groups, k=10):
    """nDCG@k moyen de chaque jeu de poids (m x 11) sur les profils de `groups` = [(features, gains)]."""
    total, count = np.zeros(len(weight_sets)), 0
    for feats, gains in groups:
        values = ndcg_matrix(weight_sets @ feats.T, gains, k)
        if values is not None:
            total += values; count += 1
    return total / max(count, 1)


def constant_features(groups):
    """Critères qui ne varient JAMAIS entre les offres d'un même profil (ex. échéance des offres importées, contrat souhaité
    absent) : ils ne peuvent pas classer, donc leur poids ne peut pas être appris. Renvoie leurs positions."""
    return [i for i in range(len(FEATURES)) if all(np.ptp(feats[:, i]) < 1e-9 for feats, _ in groups)]


def search_weights(groups, n_samples=20000, top_share=0.01, seed=config.SEED, k=10):
    """Recherche aléatoire : tire des jeux de poids au hasard (somme = 1), garde le 1 % meilleur et en prend la MOYENNE
    (plus stable que le seul meilleur, qui profite du hasard). Les critères constants gardent leur poids de départ ;
    seuls les autres sont réglés. Renvoie le vecteur de 11 poids."""
    rng = np.random.default_rng(seed)
    start = normalise_weights(DEFAULT_WEIGHTS)
    fixed = constant_features(groups)
    free = [i for i in range(len(FEATURES)) if i not in fixed]
    room = 1.0 - start[fixed].sum()                     # part du total que les critères libres se partagent
    draws = rng.dirichlet(np.ones(len(free)), n_samples) * room
    candidates = np.tile(start, (n_samples + 2, 1))
    candidates[2:, free] = draws
    candidates[1, free] = room / len(free)              # variante « tous égaux » (critères libres seulement)
    candidates[0] = start
    values = mean_ndcg(candidates, groups, k)
    best = np.argsort(-values)[:max(int(len(candidates) * top_share), 1)]
    weights = candidates[best].mean(axis=0)
    return weights / weights.sum()


def cross_validate(groups, folds=5, seed=config.SEED, k=10):
    """nDCG@k sur des profils NON vus : on règle les poids sur 4 parts des profils, on mesure sur la 5e, et on répète."""
    idx = np.random.default_rng(seed).permutation(len(groups))
    parts = np.array_split(idx, folds)
    fitted, default, uniform = [], [], []
    for held in parts:
        train = [groups[i] for i in idx if i not in set(held)]
        test = [groups[i] for i in held]
        w = search_weights(train, n_samples=5000, seed=seed, k=k)
        sets = np.vstack([w, normalise_weights(DEFAULT_WEIGHTS), np.full(len(FEATURES), 1 / len(FEATURES))])
        a, b, c = mean_ndcg(sets, test, k)
        fitted.append(a); default.append(b); uniform.append(c)
    return float(np.mean(fitted)), float(np.mean(default)), float(np.mean(uniform))


# --- Commandes ----------------------------------------------------------------------------------------------------------
def _judged_groups(corpus, profiles_rows, judgments, indexes, nlps, labels, model):
    """[(profil, features, notes)] : pour chaque profil, les features des offres jugées et leur note moyenne."""
    from src import eval_set as ev
    groups = []
    for _, row in profiles_rows.iterrows():
        mine = judgments[judgments["profile_id"] == row["profile_id"]].groupby("offer_id")["label"].mean()
        mine = mine[[o in corpus.row_of for o in mine.index]]
        if len(mine) < 5:
            continue
        profile = ev.build_profile(row, indexes, nlps, labels, model)
        ctx = make_context(corpus, profile)
        feats = compute_features(corpus, profile, [corpus.row_of[int(o)] for o in mine.index], ctx)
        groups.append((row["profile_id"], feats, mine.to_numpy(dtype=float)))
    return groups


def _load_judgments():
    import pandas as pd
    from src import eval_set as ev
    if ev.ANNOTATIONS_CSV.exists():
        return pd.read_csv(ev.ANNOTATIONS_CSV)
    return ev.read_judgments(ev.EVAL_DIR / "annotations_claude.csv")


def cmd_fit(args):
    """Commande `fit` : règle les poids de S1 sur les profils de DÉVELOPPEMENT jugés (jamais sur le test), affiche la comparaison avec les poids de départ et écrit resources/s1_weights.json."""
    import pandas as pd
    from src import embeddings as em
    from src import eval_set as ev
    from src import extract_skills as ex
    from src.db import get_engine
    engine = get_engine()
    corpus, model = rt.load_corpus(engine), em.load_model()
    indexes, nlps, labels = ex.load_indexes(), ex.load_models(), ex.skill_labels(engine)
    split = pd.read_csv(ev.SPLIT_CSV)
    dev_ids = set(split[split["split"] == "dev"]["profile_id"])
    profiles = ev.read_profiles()
    profiles = profiles[profiles["profile_id"].isin(dev_ids)]
    groups = _judged_groups(corpus, profiles, _load_judgments(), indexes, nlps, labels, model)
    data = [(f, g) for _, f, g in groups]
    print(f"{len(data)} profils de développement avec jugements (le test n'est PAS utilisé).")

    weights = search_weights(data)
    fixed = [FEATURES[i] for i in constant_features(data)]
    if fixed:
        print(f"Critères constants dans ce test (poids de départ conservés, non appris) : {', '.join(fixed)}")
    cv_fit, cv_default, cv_uniform = cross_validate(data)
    sets = np.vstack([weights, normalise_weights(DEFAULT_WEIGHTS), np.full(len(FEATURES), 1 / len(FEATURES))] + [np.eye(len(FEATURES))[i] for i in range(len(FEATURES))])
    values = mean_ndcg(sets, data)
    rows = [{"poids": "réglés (S1)", "ndcg10_dev": values[0]}, {"poids": "de départ", "ndcg10_dev": values[1]},
            {"poids": "tous égaux", "ndcg10_dev": values[2]}]
    rows += [{"poids": f"critère seul : {name}", "ndcg10_dev": values[3 + i]} for i, name in enumerate(FEATURES)]
    table = pd.DataFrame(rows).round(3)
    print(table.to_string(index=False))
    print(f"\nSur des profils NON vus (validation croisée 5 parts) : réglés {cv_fit:.3f}, de départ {cv_default:.3f}, égaux {cv_uniform:.3f}")
    print("\nPoids retenus :")
    for name, w in sorted(zip(FEATURES, weights), key=lambda x: -x[1]):
        print(f"  {name:16s} {w:.3f}  ({EXPLAIN[name]})")
    REPORT_CSV.parent.mkdir(exist_ok=True)
    table.to_csv(REPORT_CSV, index=False)
    WEIGHTS_JSON.write_text(json.dumps({"weights": {n: round(float(w), 4) for n, w in zip(FEATURES, weights)},
                                        "ndcg10_dev": round(float(values[0]), 4), "ndcg10_cv": round(cv_fit, 4),
                                        "ndcg10_cv_default": round(cv_default, 4), "profiles": len(data)}, indent=2), encoding="utf-8")
    print(f"\nÉcrit : {WEIGHTS_JSON} et {REPORT_CSV}")


def cmd_demo(args):
    """Commande `demo` : montre les 10 premières offres de S1 pour un profil d'évaluation, critère par critère."""
    from src import embeddings as em
    from src import eval_set as ev
    from src import extract_skills as ex
    from src.db import get_engine
    engine = get_engine()
    corpus, model = rt.load_corpus(engine), em.load_model()
    indexes, nlps, labels = ex.load_indexes(), ex.load_models(), ex.skill_labels(engine)
    row = ev.read_profiles().set_index("profile_id", drop=False).loc[args.profile]
    profile = ev.build_profile(row, indexes, nlps, labels, model)
    weights = load_weights()
    ctx = make_context(corpus, profile)
    feats = compute_features(corpus, profile, ctx["cand_rows"], ctx)
    scores = feats @ weights
    print(f"{args.profile} : {row['targets']}  (niveau {row['level_num']})")
    for i in np.argsort(-scores, kind="stable")[:10]:
        r = ctx["cand_rows"][i]
        why = "; ".join(f"{EXPLAIN[n]} ({c:.2f})" for n, c, _ in explain(feats[i], weights))
        print(f"{scores[i]:.3f}  {corpus.titles[r][:50]:50s}  {why}")


def main(argv=None):
    """Point d'entrée des commandes `fit` et `demo`.
    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`).
    """
    p = argparse.ArgumentParser(description="Étage 2 : critères et formule S1 (A9)")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("fit").set_defaults(func=cmd_fit)
    d = sub.add_parser("demo"); d.add_argument("profile"); d.set_defaults(func=cmd_demo)
    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
