"""Directive 4 : transforme les corrections humaines validées en jeu de données de réentraînement.

En simple
---------
Le site enregistre chaque correction humaine dans la table `corrections` (migration 005). Une correction n'est utilisée qu'une
fois validée par un administrateur (status = 'validee'). Ce script lit ces corrections validées et écrit trois fichiers CSV
dans data/retraining/<date>/ :

  * pertinence.csv : profile_id, offer_id, label (1 = pertinent, 0 = pas pertinent), confidence_shown, engine_version
  * skills.csv     : offer_id, skill_id, label (1 = compétence à ajouter, 0 = compétence à retirer)
  * metiers.csv    : offer_id, old_value, new_value (métier corrigé)

Si une même paire a été corrigée plusieurs fois, la correction la plus récente gagne. Une ligne incohérente (par exemple une
« pertinence » sans profil) est ignorée et comptée dans le résumé. Le script ne modifie JAMAIS la base : il ne fait que lire.

Lancer depuis recsys/ (environnement virtuel activé) :
    python -m jobs.export_retraining
    python -m jobs.export_retraining --since 2026-12-01     # seulement les corrections créées à partir de cette date

Code de sortie : 0 = fichiers écrits (même vides) ; 1 = erreur.
"""
import argparse
import csv
import logging
import sys
from datetime import date

import config

OUT_DIR = config.BASE_DIR / "data" / "retraining"

PERTINENCE_LABELS = {"pertinent": 1, "non_pertinent": 0}
SKILL_LABELS = {"ajouter": 1, "retirer": 0}

PERTINENCE_COLUMNS = ["profile_id", "offer_id", "label", "confidence_shown", "engine_version"]
SKILL_COLUMNS = ["offer_id", "skill_id", "label"]
METIER_COLUMNS = ["offer_id", "old_value", "new_value"]

log = logging.getLogger("export_retraining")


def build_datasets(rows):
    """Range les corrections validées en trois jeux de données.

    Args:
        rows: liste de dictionnaires avec les colonnes de `corrections` (kind, action, offer_id, profile_id, skill_id,
            old_value, new_value, confidence_shown, engine_version, created_at, id). L'ordre n'a pas d'importance.

    Returns:
        (pertinence, skills, metiers, ignorees) : trois listes de dictionnaires, sans doublon (la correction la plus
        récente gagne), et le nombre de lignes incohérentes ignorées.
    """
    pertinence, skills, metiers = {}, {}, {}
    ignored = 0
    for row in sorted(rows, key=lambda r: (r["created_at"], r["id"])):
        kind, action = row["kind"], row["action"]
        if kind == "pertinence" and row.get("profile_id") is not None and action in PERTINENCE_LABELS:
            pertinence[(row["profile_id"], row["offer_id"])] = {
                "profile_id": row["profile_id"], "offer_id": row["offer_id"], "label": PERTINENCE_LABELS[action],
                "confidence_shown": row.get("confidence_shown"), "engine_version": row.get("engine_version")}
        elif kind == "skill_offre" and row.get("skill_id") is not None and action in SKILL_LABELS:
            skills[(row["offer_id"], row["skill_id"])] = {
                "offer_id": row["offer_id"], "skill_id": row["skill_id"], "label": SKILL_LABELS[action]}
        elif kind == "metier_offre" and action == "remplacer" and row.get("new_value"):
            metiers[row["offer_id"]] = {
                "offer_id": row["offer_id"], "old_value": row.get("old_value"), "new_value": row["new_value"]}
        else:
            ignored += 1
    return list(pertinence.values()), list(skills.values()), list(metiers.values()), ignored


def write_csv(path, columns, records):
    """Écrit un fichier CSV (UTF-8) avec une ligne d'en-tête, même si `records` est vide.

    Args:
        path: chemin du fichier à écrire.
        columns: noms des colonnes, dans l'ordre.
        records: liste de dictionnaires dont les clés sont `columns`.
    """
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(records)


def fetch_validated(engine, since=None):
    """Lit les corrections validées (lecture seule)."""
    from sqlalchemy import text
    sql = ("SELECT id, kind, offer_id, profile_id, skill_id, action, old_value, new_value, confidence_shown, "
           "engine_version, created_at FROM corrections WHERE status = 'validee'")
    params = {}
    if since:
        sql += " AND created_at >= :since"
        params["since"] = since
    with engine.connect() as conn:
        return [dict(r._mapping) for r in conn.execute(text(sql), params)]


def main(argv=None):
    """Point d'entrée : lit les corrections validées et écrit les trois CSV.

    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`).

    Returns:
        0 si les fichiers sont écrits, 1 en cas d'erreur.
    """
    parser = argparse.ArgumentParser(description="Exporte les corrections humaines validées en CSV de réentraînement")
    parser.add_argument("--since", help="date AAAA-MM-JJ : seulement les corrections créées à partir de ce jour")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    try:
        from src.db import get_engine
        rows = fetch_validated(get_engine(), args.since)
        pertinence, skills, metiers, ignored = build_datasets(rows)
        out = OUT_DIR / date.today().isoformat()
        out.mkdir(parents=True, exist_ok=True)
        write_csv(out / "pertinence.csv", PERTINENCE_COLUMNS, pertinence)
        write_csv(out / "skills.csv", SKILL_COLUMNS, skills)
        write_csv(out / "metiers.csv", METIER_COLUMNS, metiers)
    except Exception as error:
        log.error("erreur : %s: %s", type(error).__name__, str(error)[:200])
        return 1
    log.info("%d correction(s) validée(s) lue(s) : %d pertinence, %d compétences, %d métiers, %d ignorée(s) -> %s",
             len(rows), len(pertinence), len(skills), len(metiers), ignored, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
