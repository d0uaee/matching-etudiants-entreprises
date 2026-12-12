"""Réparation : après une réimportation des offres (nouveaux numéros), remet les numéros d'offre des jugements à jour.

En simple
---------
Les jugements (annotations_*.csv, pool.csv, pool_key.csv, reports/annotations.csv) désignent chaque offre par son numéro. Après
la suppression accidentelle et la réimportation, les mêmes offres ont d'AUTRES numéros. Comme chaque ligne de jugement contient
aussi le début du texte de l'offre (colonne offre_extrait = « titre description » en minuscules, 600 premiers caractères),
on retrouve la même offre dans la base : même texte -> nouveau numéro.

Sécurité :
  * par défaut ne fait que VÉRIFIER (rien n'est écrit) et affiche : offres retrouvées, ambiguës (texte identique pour
    plusieurs offres), introuvables ;
  * avec --apply : écrit seulement si TOUT est retrouvé sans ambiguïté (sinon rien) ; chaque fichier modifié est d'abord copié en
    `<nom>.avant_remap` ;
  * les doublons (statut « doublon ») sont ignorés : le moteur ne les montre jamais.

Depuis recsys/ (environnement virtuel activé, fichier .env présent), APRÈS la réimportation, l'extraction et le rattachement :
    python -m jobs.remap_offer_ids            # vérification
    python -m jobs.remap_offer_ids --apply    # écriture
"""
import argparse
import shutil

import pandas as pd

import config
from src import eval_set as ev
from src.retrieve import TEXT_CHARS

EXTRACT_CHARS = 600
MAX_OUTLIER_SHARE = 0.25   # au-delà, l'ordre des numéros n'est plus fiable et on n'encadre pas


def text_key(title, description):
    """Même fabrication que Corpus.texts puis pool_tables : « titre description » coupé, en minuscules, 600 caractères."""
    return f"{title} {description or ''}"[:TEXT_CHARS].lower()[:EXTRACT_CHARS]


def group_by_text(db_rows):
    """Regroupe les offres de la base par texte : plusieurs offres au même texte ont la même clé.

    Args:
        db_rows: liste de (id, titre, description).

    Returns:
        {clé de texte: [identifiants des offres qui ont ce texte]}.
    """
    by_text = {}
    for offer_id, title, description in db_rows:
        by_text.setdefault(text_key(title, description), []).append(int(offer_id))
    return by_text


def build_mapping(old_rows, db_rows):
    """old_rows = [(ancien_id, extrait)] ; db_rows = [(id, titre, description)].
    Renvoie (mapping {ancien: nouveau}, ambigus [anciens], introuvables [anciens]).

    Cas d'un texte partagé par plusieurs offres : si TOUTES les offres de ce texte ont été jugées (autant d'anciens numéros
    que de nouveaux), on les associe dans l'ordre (les deux numérotations suivent l'ordre du fichier Kaggle), ce qui est exact.
    Sinon on ne devine pas : l'offre reste « ambiguë »."""
    by_text = group_by_text(db_rows)
    old_by_text = {}
    for old, extract in old_rows:
        old_by_text.setdefault(extract, []).append(int(old))
    mapping, ambiguous, missing = {}, [], []
    for extract, olds in old_by_text.items():
        found = sorted(by_text.get(extract, []))
        olds = sorted(olds)
        if not found:
            missing.extend(olds)
        elif len(found) == 1 and len(olds) == 1:
            mapping[olds[0]] = found[0]
        elif len(found) == len(olds):
            mapping.update(zip(olds, found))
        else:
            ambiguous.extend(olds)
    return mapping, sorted(ambiguous), sorted(missing)


def order_anchors(mapping):
    """Garde les offres retrouvées dont les nouveaux numéros forment la plus longue suite croissante (dans l'ordre des
    anciens numéros). Les autres sont des « écarts » (ex. même texte, autre exemplaire resté canonique). Renvoie (repères {ancien: nouveau}, écarts [anciens])."""
    from bisect import bisect_left
    pairs = sorted(mapping.items())
    values = [new for _, new in pairs]
    tail_values, tail_index, previous = [], [], [None] * len(pairs)
    for i, value in enumerate(values):
        k = bisect_left(tail_values, value)
        if k == len(tail_values):
            tail_values.append(value)
            tail_index.append(i)
        else:
            tail_values[k] = value
            tail_index[k] = i
        previous[i] = tail_index[k - 1] if k > 0 else None
    keep, i = set(), (tail_index[-1] if tail_index else None)
    while i is not None:
        keep.add(i)
        i = previous[i]
    anchors = {pairs[i][0]: pairs[i][1] for i in sorted(keep)}
    return anchors, [old for old, _ in pairs if old not in anchors]


def refine_by_order(mapping, old_rows, db_rows, ambiguous, approximate=False):
    """Résout les ambiguës grâce à l'ordre : anciens et nouveaux numéros suivent le même ordre (celui du fichier Kaggle).
    Une ambiguë dont l'ancien numéro est entre deux offres déjà retrouvées a son nouveau numéro entre les nouveaux numéros
    de ces deux voisines. Si un seul candidat convient, c'est lui (exact). Avec approximate=True, un reste de plusieurs
    candidats est tranché par le plus petit numéro libre (même texte, seule la ville ou la date peut différer).
    Renvoie (mapping, encore_ambigus, approximés, ordre_respecté)."""
    from bisect import bisect_left, bisect_right
    anchors, outliers = order_anchors(mapping)
    if len(outliers) > MAX_OUTLIER_SHARE * max(len(mapping), 1):
        return dict(mapping), sorted(ambiguous), [], False
    by_text = group_by_text(db_rows)
    extract_of = dict(old_rows)
    mapping = dict(mapping)
    todo = sorted(ambiguous)
    approximated = []

    def bracket(old):
        olds = sorted(anchors)
        i, j = bisect_left(olds, old), bisect_right(olds, old)
        lo = anchors[olds[i - 1]] if i > 0 else -1
        hi = anchors[olds[j]] if j < len(olds) else float("inf")
        return lo, hi

    def candidates(old, lo, hi):
        used = set(mapping.values())
        return [c for c in sorted(by_text.get(extract_of[old], [])) if lo < c < hi and c not in used]

    progress = True
    while progress and todo:
        progress = False
        groups = {}
        for old in todo:
            lo, hi = bracket(old)
            groups.setdefault((extract_of[old], lo, hi), []).append(old)
        for (extract, lo, hi), olds in groups.items():
            cands = candidates(olds[0], lo, hi)
            if len(cands) == len(olds):
                mapping.update(zip(olds, cands))
                anchors.update(zip(olds, cands))
                progress = True
        todo = [old for old in todo if old not in mapping]
    if approximate:
        for old in list(todo):
            lo, hi = bracket(old)
            cands = candidates(old, lo, hi)
            if cands:
                choice = cands[0]
            else:   # aucun candidat dans l'encadrement : le plus proche de l'encadrement (même texte)
                everywhere = candidates(old, -1, float("inf"))
                if not everywhere:
                    continue
                choice = min(everywhere, key=lambda c: (lo - c) if c <= lo else (c - hi))
            mapping[old] = choice
            approximated.append(old)
        todo = [old for old in todo if old not in mapping]
    return mapping, sorted(todo), sorted(approximated), True


def order_violations(mapping):
    """Couples d'offres voisines (par ancien numéro) dont les nouveaux numéros sont à l'envers : [(ancien_a, nouveau_a, ancien_b, nouveau_b)]."""
    pairs = sorted(mapping.items())
    return [(a[0], a[1], b[0], b[1]) for a, b in zip(pairs, pairs[1:]) if b[1] <= a[1]]


def diagnose(old_rows, db_rows, all_rows, ambiguous, missing, limit=15):
    """Texte d'explication : pour chaque offre ambiguë (anciens numéros / nouveaux candidats), pour chaque introuvable
    (existe-t-elle ailleurs, par exemple en doublon ?)."""
    extract_of = dict(old_rows)
    by_text, all_by_text = group_by_text(db_rows), group_by_text(all_rows)
    old_count = {}
    for _, extract in old_rows:
        old_count[extract] = old_count.get(extract, 0) + 1
    lines = ["--- ambiguës : (ancien numéro | anciens jugés pour ce texte | nouveaux candidats | début du texte) ---"]
    for old in ambiguous[:limit]:
        extract = extract_of[old]
        lines.append(f"{old} | {old_count[extract]} jugé(s) | {len(by_text.get(extract, []))} candidat(s) | {extract[:70]!r}")
    lines.append("--- introuvables : (ancien numéro | présent avec un autre statut ? | début du texte) ---")
    for old in missing[:limit]:
        extract = extract_of[old]
        lines.append(f"{old} | {'oui (doublon)' if all_by_text.get(extract) else 'non'} | {extract[:70]!r}")
    return "\n".join(lines)


def remap_column(table, mapping):
    """Copie d'une table de jugements où chaque `offer_id` est remplacé par son nouveau numéro.

    Args:
        table: DataFrame avec une colonne `offer_id` (anciens numéros).
        mapping: {ancien numéro: nouveau numéro}.
    """
    out = table.copy()
    out["offer_id"] = out["offer_id"].map(lambda value: mapping[int(value)])
    return out


def files_to_fix():
    """Fichiers de jugements à réécrire : tous les CSV du dossier d'évaluation et le fichier des annotations (s'ils existent)."""
    files = sorted(ev.EVAL_DIR.glob("*.csv")) + [ev.ANNOTATIONS_CSV]
    return [path for path in files if path.exists()]


def collect_old_rows(paths):
    """Lit les fichiers et rassemble (ancien numéro, extrait de texte de l'offre) sans doublon.

    Args:
        paths: fichiers CSV ayant les colonnes `offer_id` et `offre_extrait`.

    Returns:
        Liste triée de (ancien numéro, extrait).
    """
    rows = {}
    for path in paths:
        table = pd.read_csv(path, keep_default_na=False, dtype=str, encoding="utf-8-sig")
        if {"offer_id", "offre_extrait"} <= set(table.columns):
            for old, extract in zip(table["offer_id"], table["offre_extrait"]):
                if str(old).isdigit() and extract:
                    rows.setdefault(int(old), extract)
    return sorted(rows.items())


def main(argv=None):
    """Point d'entrée : affiche le diagnostic du remplacement des numéros, et l'applique avec `--apply`.

    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`) ; `--apply` écrit (après copie `.avant_remap`),
            `--details` liste les cas difficiles, `--accept-approx` accepte les rapprochements approchés.

    Returns:
        0 si tout est retrouvé (ou appliqué), 1 sinon.
    """
    parser = argparse.ArgumentParser(description="Remet à jour les numéros d'offre des jugements après réimportation")
    parser.add_argument("--apply", action="store_true", help="écrire les fichiers (sinon : vérification seulement)")
    parser.add_argument("--accept-approx", action="store_true",
                        help="pour les ambiguës restantes, prendre le plus petit candidat de l'encadrement (même texte)")
    parser.add_argument("--details", action="store_true", help="expliquer les offres ambiguës et introuvables")
    args = parser.parse_args(argv)
    from sqlalchemy import text
    from src.db import get_engine
    paths = files_to_fix()
    old_rows = collect_old_rows(paths)
    with get_engine().connect() as conn:
        all_rows = conn.execute(text("SELECT id, title, description, status FROM job_offers")).all()
    db_rows = [row[:3] for row in all_rows if row[3] != "doublon"]
    all_rows = [row[:3] for row in all_rows]
    mapping, ambiguous, missing = build_mapping(old_rows, db_rows)
    mapping_before = dict(mapping)
    if ambiguous:
        mapping, ambiguous, approximated, ordered = refine_by_order(mapping, old_rows, db_rows, ambiguous, args.accept_approx)
        print("ordre des numéros respecté (anciens -> nouveaux) :", "oui" if ordered else "NON, encadrement non utilisé")
        outliers = order_anchors(mapping_before)[1]
        print(f"  {len(outliers)} offres hors ordre sur {len(mapping_before)} ({100 * len(outliers) / max(len(mapping_before), 1):.1f} %, ignorées comme repères, leur correspondance par texte reste valable) :", outliers[:12])
        if approximated:
            print(f"{len(approximated)} offres choisies par approximation (même texte, ville ou date possiblement différente) :", approximated)
    print(f"{len(old_rows)} offres jugées distinctes | retrouvées : {len(mapping)} | ambiguës : {len(ambiguous)} | introuvables : {len(missing)}")
    print("fichiers concernés :", ", ".join(p.name for p in paths))
    if ambiguous or missing:
        print("ambiguës (10 premières) :", ambiguous[:10], "| introuvables (10 premières) :", missing[:10])
        if args.details:
            print(diagnose(old_rows, db_rows, all_rows, ambiguous, missing))
        print("Rien n'est écrit : il faut d'abord comprendre pourquoi (relance avec --details et colle le résultat à l'assistant).")
        return 1
    if not args.apply:
        print("Tout est retrouvé sans ambiguïté. Relance avec --apply pour écrire.")
        return 0
    for path in paths:
        table = pd.read_csv(path, keep_default_na=False, encoding="utf-8-sig")
        if "offer_id" not in table.columns:
            continue
        shutil.copy2(path, path.with_name(path.name + ".avant_remap"))
        remap_column(table, mapping).to_csv(path, index=False, encoding="utf-8-sig")
        print(f"  {path.name} : {len(table)} lignes remises à jour")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
