"""Directive 4 : score de confiance (0 à 1) attaché à chaque recommandation.

En simple
---------
La note S1 d'une offre (par exemple 0,62) n'est pas une probabilité : 0,62 ne veut pas dire « 62 % de chances que l'offre plaise ».
On la convertit donc en probabilité avec les jugements humains que nous avons déjà : pour chaque offre jugée, on sait si les juges
l'ont trouvée pertinente (note moyenne >= 1) ou non. On cherche la courbe qui transforme la note S1 en « probabilité que les
juges la trouvent pertinente » (méthode de Platt : une régression logistique à une seule variable, la note S1).

  * La courbe est ajustée sur les profils de DÉVELOPPEMENT uniquement.
  * Elle est vérifiée sur les profils de TEST (jamais vus) : une confiance de 0,7 doit correspondre à environ 70 % d'offres
    pertinentes. On mesure l'écart avec le score de Brier (plus bas = mieux) et l'ECE (écart moyen entre confiance annoncée et
    fréquence observée, plus bas = mieux), et on compare à la note S1 brute prise comme probabilité.
  * Les paramètres sont écrits dans resources/confidence.json ; le moteur les lit pour remplir `confidence` dans chaque ligne de
    `recommendations` (et dans l'explication JSON).

Limite à écrire dans le rapport : la confiance dit « à quel point des juges auraient trouvé l'offre pertinente pour ce type de
profil », sur nos 50 profils synthétiques et nos offres jugées (surtout des offres bien classées). Ce n'est pas une probabilité de
recrutement.

Lancer depuis recsys/ (environnement virtuel activé) :
    python -m src.confidence fit       # ajuste sur le développement, mesure sur le test, écrit le JSON et le tableau de fiabilité
    python -m src.confidence show 0.5  # affiche la confiance associée à une note S1 de 0,5
"""
import argparse
import json
import math

import numpy as np

import config

PARAMS_JSON = config.BASE_DIR / "resources" / "confidence.json"
RELIABILITY_CSV = config.BASE_DIR / "reports" / "confidence_fiabilite.csv"
RELEVANT_FROM = 1.0        # une offre est « pertinente » si la note moyenne des juges est au moins 1 (comme P@5)
HIGH, MEDIUM = 0.7, 0.4    # seuils d'affichage : confiance élevée / moyenne / faible

_cache = {}


def _sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -35, 35)))


def fit_platt(scores, relevant, iterations=50, ridge=1e-3):
    """Ajuste P(pertinent) = sigmoïde(a * note + b) par la méthode de Newton.

    Args:
        scores: notes S1 des offres jugées.
        relevant: 1 si l'offre est pertinente, 0 sinon (même longueur).
        ridge: petite pénalité qui évite des pentes absurdes quand les classes sont presque séparables.

    Returns:
        (a, b). Lève ValueError s'il n'y a qu'une seule classe ou trop peu de points.
    """
    x = np.asarray(scores, dtype=float)
    y = np.asarray(relevant, dtype=float)
    if len(x) < 20 or y.min() == y.max():
        raise ValueError("pas assez de jugements, ou une seule classe : calibration impossible")
    design = np.column_stack([x, np.ones_like(x)])
    beta = np.zeros(2)
    for _ in range(iterations):
        p = _sigmoid(design @ beta)
        gradient = design.T @ (p - y) + ridge * beta
        hessian = (design.T * (p * (1 - p))) @ design + ridge * np.eye(2)
        step = np.linalg.solve(hessian, gradient)
        beta -= step
        if np.abs(step).max() < 1e-9:
            break
    return float(beta[0]), float(beta[1])


def calibrate(score, a, b):
    """Confiance (0 à 1) pour une note S1."""
    return float(_sigmoid(a * float(score) + b))


def brier(probabilities, relevant):
    """Erreur quadratique moyenne entre probabilité annoncée et réalité (0 = parfait ; 0,25 = prédire toujours 0,5)."""
    p, y = np.asarray(probabilities, dtype=float), np.asarray(relevant, dtype=float)
    return float(np.mean((p - y) ** 2))


def reliability_table(probabilities, relevant, bins=5):
    """Une ligne par tranche de confiance : effectif, confiance moyenne annoncée, fréquence réellement observée."""
    p, y = np.asarray(probabilities, dtype=float), np.asarray(relevant, dtype=float)
    edges = np.linspace(0.0, 1.0, bins + 1)
    rows = []
    for i in range(bins):
        upper = p <= edges[i + 1] if i == bins - 1 else p < edges[i + 1]
        mask = (p >= edges[i]) & upper
        if mask.any():
            rows.append({"tranche": f"{edges[i]:.1f}-{edges[i + 1]:.1f}", "n": int(mask.sum()),
                         "confiance_moyenne": float(p[mask].mean()), "frequence_observee": float(y[mask].mean())})
    return rows


def ece(probabilities, relevant, bins=5):
    """Écart moyen (pondéré par l'effectif) entre confiance annoncée et fréquence observée."""
    rows = reliability_table(probabilities, relevant, bins)
    total = sum(r["n"] for r in rows)
    return float(sum(r["n"] * abs(r["confiance_moyenne"] - r["frequence_observee"]) for r in rows) / total) if total else 0.0


def band(confidence):
    """'elevee', 'moyenne' ou 'faible' : pour l'affichage sur le site."""
    if confidence is None:
        return None
    return "elevee" if confidence >= HIGH else "moyenne" if confidence >= MEDIUM else "faible"


def load_params(path=None):
    """(a, b) lus dans resources/confidence.json, ou None si la calibration n'a pas encore été faite."""
    path = path or PARAMS_JSON
    if path not in _cache:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            _cache[path] = (float(data["a"]), float(data["b"]))
        except (FileNotFoundError, KeyError, ValueError):
            _cache[path] = None
    return _cache[path]


def confidence_for(score, path=None):
    """Confiance arrondie à 3 décimales pour une note S1, ou None si aucune calibration n'est disponible."""
    params = load_params(path)
    return None if params is None else round(calibrate(score, *params), 3)


# --- Commandes ----------------------------------------------------------------------------------------------------------
def _pairs(groups, weights):
    """Notes S1 et pertinence (note moyenne des juges >= 1) de toutes les offres jugées des profils donnés."""
    scores = np.concatenate([f @ weights for _, f, _ in groups])
    relevant = np.concatenate([(g >= RELEVANT_FROM).astype(float) for _, _, g in groups])
    return scores, relevant


def cmd_fit(args):
    """Commande `fit` : ajuste la courbe de confiance sur les profils de développement, la mesure sur ceux de test, et écrit resources/confidence.json et reports/confidence_fiabilite.csv."""
    import pandas as pd
    from src import embeddings as em
    from src import eval_set as ev
    from src import extract_skills as ex
    from src import features as ft
    from src import retrieve as rt
    from src.db import get_engine
    engine = get_engine()
    corpus, model = rt.load_corpus(engine), em.load_model()
    indexes, nlps, labels = ex.load_indexes(), ex.load_models(), ex.skill_labels(engine)
    split = pd.read_csv(ev.SPLIT_CSV)
    profiles, judgments, weights = ev.read_profiles(), ft._load_judgments(), ft.load_weights()
    sets = {}
    for name in ("dev", "test"):
        ids = set(split[split["split"] == name]["profile_id"])
        sets[name] = _pairs(ft._judged_groups(corpus, profiles[profiles["profile_id"].isin(ids)], judgments,
                                              indexes, nlps, labels, model), weights)
    (dev_x, dev_y), (test_x, test_y) = sets["dev"], sets["test"]
    a, b = fit_platt(dev_x, dev_y)
    print(f"Développement : {len(dev_x)} offres jugées, {dev_y.mean():.0%} pertinentes. Test : {len(test_x)} offres, {test_y.mean():.0%} pertinentes.")
    print(f"Courbe : confiance = sigmoïde({a:.3f} x note S1 + {b:.3f})" + ("   ATTENTION : pente <= 0, résultat suspect" if a <= 0 else ""))
    calibrated = np.array([calibrate(s, a, b) for s in test_x])
    raw = np.clip(test_x, 0, 1)
    print("\nSur le TEST (profils jamais vus) :")
    print(f"  Brier : calibrée {brier(calibrated, test_y):.3f}   note S1 brute {brier(raw, test_y):.3f}   (0,25 = toujours 0,5)")
    print(f"  ECE   : calibrée {ece(calibrated, test_y):.3f}   note S1 brute {ece(raw, test_y):.3f}")
    table = pd.DataFrame(reliability_table(calibrated, test_y)).round(3)
    print("\nFiabilité sur le test (la confiance annoncée doit ressembler à la fréquence observée) :")
    print(table.to_string(index=False))
    RELIABILITY_CSV.parent.mkdir(exist_ok=True)
    table.to_csv(RELIABILITY_CSV, index=False)
    PARAMS_JSON.write_text(json.dumps({
        "a": round(a, 4), "b": round(b, 4), "relevant_from": RELEVANT_FROM, "dev_pairs": int(len(dev_x)),
        "test_pairs": int(len(test_x)), "brier_test": round(brier(calibrated, test_y), 4),
        "brier_test_raw": round(brier(raw, test_y), 4), "ece_test": round(ece(calibrated, test_y), 4)}, indent=2), encoding="utf-8")
    print(f"\nÉcrit : {PARAMS_JSON} et {RELIABILITY_CSV}")


def cmd_show(args):
    """Commande `show` : affiche la confiance (et son niveau d'affichage) associée à une note S1 donnée."""
    value = confidence_for(args.score)
    print("Aucune calibration : lance d'abord `python -m src.confidence fit`." if value is None
          else f"Note S1 {args.score:.2f} -> confiance {value:.3f} ({band(value)})")


def main(argv=None):
    """Point d'entrée des commandes `fit` et `show`.
    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`).
    """
    parser = argparse.ArgumentParser(description="Score de confiance calibré")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("fit").set_defaults(func=cmd_fit)
    show = sub.add_parser("show")
    show.add_argument("score", type=float)
    show.set_defaults(func=cmd_show)
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
