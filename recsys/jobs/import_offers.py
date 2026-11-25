"""Import des offres Kaggle dans la table job_offers (étape A3 du plan).

Lancer depuis le dossier recsys/ :

    python -m jobs.import_offers --dry-run --limit 200   # essai : lit et nettoie, n'écrit rien
    python -m jobs.import_offers --limit 5000            # premier vrai import
    python -m jobs.import_offers                         # import du périmètre (50 000 offres)
    python -m jobs.import_offers --limit 0               # tout le périmètre, sans plafond

Ce que fait le script, dans l'ordre :
 1. Choisit les offres à importer : celles du périmètre (catégories de job_skills.csv),
    mélangées avec une graine fixe, puis les `limit` premières. Un petit import est donc
    toujours un sous-ensemble d'un grand import, et deux lancements choisissent les mêmes offres.
 2. Lit postings.csv par blocs de 5 000 lignes (le fichier fait 516 Mo).
 3. Nettoie chaque offre avec src/normalize.py ; les offres invalides sont comptées avec leur motif.
 4. Marque les doublons (même empreinte) au statut « doublon » : la première offre importée reste
    visible, les suivantes sont conservées mais invisibles pour le site.
 5. Écrit dans MySQL avec une clé unique (source, external_id) : relancer ne crée rien en double.
 6. Écrit un rapport dans import_batches (lues, insérées, mises à jour, rejetées avec motif).

« Lues » = lignes du périmètre examinées. Les lignes hors périmètre sont ignorées sans être
comptées comme rejetées, et on a toujours : lues = insérées + mises à jour + rejetées.
"""
import argparse
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

import pandas as pd

import config
from src.normalize import prepare_offer

# Colonnes de postings.csv dont on a besoin (les 31 autres sont ignorées à la lecture).
SOURCE_COLUMNS = [
    "job_id", "company_name", "title", "description", "location",
    "formatted_work_type", "formatted_experience_level", "remote_allowed",
    "listed_time", "expiry", "job_posting_url",
]


# ---------------------------------------------------------------------------
# 1. Choix des offres
# ---------------------------------------------------------------------------
def select_job_ids(postings_path, skills_path, categories, limit, seed):
    """Renvoie l'ensemble des job_id à importer.

    - on part des job_id réellement présents dans postings.csv (les « orphelins » de
      job_skills.csv, absents de postings.csv, sont donc ignorés) ;
    - si `categories` est donnée, on garde les offres ayant au moins une de ces catégories ;
    - on trie, on mélange avec la graine, on garde les `limit` premières (None = toutes).
    """
    ids = pd.read_csv(postings_path, usecols=["job_id"], dtype={"job_id": "int64"})["job_id"]
    allowed = set(ids.tolist())
    if categories:
        skills = pd.read_csv(skills_path, dtype={"job_id": "int64", "skill_abr": "str"})
        in_perimeter = skills.loc[skills["skill_abr"].isin(categories), "job_id"]
        allowed &= set(in_perimeter.tolist())
    ordered = sorted(allowed)               # ordre de départ fixe, quel que soit le fichier
    random.Random(seed).shuffle(ordered)    # mélange reproductible
    if limit:
        ordered = ordered[:limit]
    return set(ordered)


# ---------------------------------------------------------------------------
# 2. Nettoyage d'un bloc, sans base de données (donc facile à tester)
# ---------------------------------------------------------------------------
def process_records(records, source, reference_date, seen_hashes, reasons):
    """Nettoie une liste de lignes brutes ; renvoie les offres valides avec leur statut final.

    `seen_hashes` associe chaque empreinte à l'external_id de l'offre qui l'a vue en premier.
    Une offre dont l'empreinte appartient à une autre offre passe au statut « doublon ».
    `reasons` (un Counter) reçoit le motif de chaque rejet.
    """
    valid = []
    for raw in records:
        record, reason = prepare_offer(raw, source, reference_date)
        if reason:
            reasons[reason] += 1
            continue
        first_id = seen_hashes.setdefault(record["dedupe_hash"], record["external_id"])
        if first_id != record["external_id"]:
            record["status"] = "doublon"
        valid.append(record)
    return valid


# ---------------------------------------------------------------------------
# 3. Les « écrivains » : tout ce qui touche à MySQL est ici, et seulement ici
# ---------------------------------------------------------------------------
UPSERT_SQL = """
INSERT INTO job_offers
  (source, external_id, company_name, title, description, lang, contract, level_num,
   country, city, remote, listed_at, deadline, source_url, status, dedupe_hash,
   needs_extraction)
VALUES
  (:source, :external_id, :company_name, :title, :description, :lang, :contract, :level_num,
   :country, :city, :remote, :listed_at, :deadline, :source_url, :status, :dedupe_hash, 1)
ON DUPLICATE KEY UPDATE
  needs_extraction = IF(CAST(description AS BINARY) <> CAST(VALUES(description) AS BINARY),
                        1, needs_extraction),
  title = VALUES(title),
  description = VALUES(description)
"""
# Remarques sur UPSERT_SQL :
# - needs_extraction doit être écrit AVANT description : MySQL exécute les affectations de
#   gauche à droite, donc il compare encore l'ancienne description à la nouvelle.
# - on ne touche ni au statut ni à l'empreinte d'une offre déjà présente : un doublon reste un
#   doublon. updated_at se met à jour tout seul (ON UPDATE CURRENT_TIMESTAMP) quand une valeur
#   change vraiment, donc un second lancement identique ne modifie aucune ligne.


class MySQLWriter:
    """Écrit dans la vraie base, avec le compte app_reco (voir src/db.py)."""

    def __init__(self, engine):
        self.engine = engine

    def start_batch(self, source, file_name):
        from sqlalchemy import text
        with self.engine.begin() as conn:
            result = conn.execute(
                text("INSERT INTO import_batches (source, file_name, status) "
                     "VALUES (:source, :file_name, 'running')"),
                {"source": source, "file_name": file_name},
            )
            return result.lastrowid

    def finish_batch(self, batch_id, status, counters, reasons, error):
        from sqlalchemy import text
        with self.engine.begin() as conn:
            conn.execute(
                text("UPDATE import_batches SET status = :status, finished_at = NOW(), "
                     "rows_read = :read, rows_inserted = :inserted, rows_updated = :updated, "
                     "rows_rejected = :rejected, rejected_reasons = :reasons, "
                     "error_message = :error WHERE id = :id"),
                {"status": status, "read": counters["read"], "inserted": counters["inserted"],
                 "updated": counters["updated"], "rejected": counters["rejected"],
                 "reasons": json.dumps(dict(reasons)), "error": error, "id": batch_id},
            )

    def load_seen_hashes(self, source):
        """Empreintes des offres déjà en base (hors doublons) : la première importée gagne."""
        from sqlalchemy import text
        seen = {}
        with self.engine.connect() as conn:
            rows = conn.execute(
                text("SELECT dedupe_hash, external_id FROM job_offers "
                     "WHERE source = :source AND status <> 'doublon' AND dedupe_hash IS NOT NULL "
                     "ORDER BY id"),
                {"source": source},
            )
            for dedupe_hash, external_id in rows:
                seen.setdefault(dedupe_hash, external_id)
        return seen

    def existing_ids(self, source, external_ids):
        """Parmi ces external_id, ceux qui sont déjà en base (ils seront « mis à jour »)."""
        from sqlalchemy import bindparam, text
        statement = text("SELECT external_id FROM job_offers "
                         "WHERE source = :source AND external_id IN :ids"
                         ).bindparams(bindparam("ids", expanding=True))
        with self.engine.connect() as conn:
            rows = conn.execute(statement, {"source": source, "ids": list(external_ids)})
            return {row[0] for row in rows}

    def upsert(self, records):
        from sqlalchemy import text
        with self.engine.begin() as conn:  # un bloc = une transaction : tout ou rien
            conn.execute(text(UPSERT_SQL), records)


class DryRunWriter:
    """Pour --dry-run : ne touche pas à MySQL, garde quelques offres pour les afficher."""

    def __init__(self):
        self.samples = []

    def start_batch(self, source, file_name):
        return None

    def finish_batch(self, batch_id, status, counters, reasons, error):
        pass

    def load_seen_hashes(self, source):
        return {}

    def existing_ids(self, source, external_ids):
        return set()

    def upsert(self, records):
        for record in records:
            if len(self.samples) < 3:
                self.samples.append(record)


# ---------------------------------------------------------------------------
# 4. Le programme principal
# ---------------------------------------------------------------------------
def run_import(postings_path, skills_path, writer, source, limit, categories, seed,
               reference_date, chunksize, log=print):
    """Importe les offres ; renvoie (compteurs, motifs de rejet, statistiques)."""
    started = time.time()
    log("Choix des offres à importer (lecture des identifiants)...")
    selected = select_job_ids(postings_path, skills_path, categories, limit, seed)
    log(f"  {len(selected)} offres sélectionnées")

    batch_id = writer.start_batch(source, Path(postings_path).name)
    counters, reasons = Counter(), Counter()
    stats = {"status": Counter(), "lang": Counter(), "contract": Counter(),
             "niveau_vide": 0, "ville_vide": 0}

    try:
        seen_hashes = writer.load_seen_hashes(source)
        reader = pd.read_csv(postings_path, usecols=SOURCE_COLUMNS, dtype=str,
                             chunksize=chunksize)
        for number, chunk in enumerate(reader, start=1):
            ids = pd.to_numeric(chunk["job_id"], errors="coerce")
            chunk = chunk[ids.isin(selected)]
            if not chunk.empty:
                # Les cases vides deviennent None, quelle que soit la version de pandas.
                records = chunk.astype(object).where(chunk.notna(), None).to_dict("records")
                valid = process_records(records, source, reference_date, seen_hashes, reasons)
                counters["read"] += len(records)
                counters["rejected"] += len(records) - len(valid)
                if valid:
                    already = writer.existing_ids(source, [r["external_id"] for r in valid])
                    writer.upsert(valid)
                    counters["updated"] += len(already)
                    counters["inserted"] += len(valid) - len(already)
                for r in valid:
                    stats["status"][r["status"]] += 1
                    stats["lang"][r["lang"]] += 1
                    stats["contract"][r["contract"]] += 1
                    stats["niveau_vide"] += r["level_num"] is None
                    stats["ville_vide"] += r["city"] is None
            log(f"  bloc {number} : {counters['read']} lignes examinées, "
                f"{counters['inserted']} insérées, {counters['updated']} mises à jour, "
                f"{counters['rejected']} rejetées ({time.time() - started:.0f} s)")
            if counters["read"] >= len(selected):
                break  # toutes les offres choisies ont été vues : inutile de lire la suite
    except Exception as error:
        writer.finish_batch(batch_id, "failed", counters, reasons, str(error)[:2000])
        raise
    writer.finish_batch(batch_id, "done", counters, reasons, None)
    return counters, reasons, stats


def print_report(counters, reasons, stats, log=print):
    log("")
    log("=== Rapport d'import ===")
    log(f"Lues (dans le périmètre) : {counters['read']}")
    log(f"Insérées                 : {counters['inserted']}")
    log(f"Mises à jour             : {counters['updated']}")
    log(f"Rejetées                 : {counters['rejected']}  {dict(reasons)}")
    log(f"Statuts                  : {dict(stats['status'])}")
    log(f"Langues (top 5)          : {dict(stats['lang'].most_common(5))}")
    log(f"Contrats                 : {dict(stats['contract'])}")
    valid = counters["inserted"] + counters["updated"]
    if valid:
        log(f"Niveau non déterminé     : {stats['niveau_vide']} ({100 * stats['niveau_vide'] / valid:.1f} %)")
        log(f"Ville non identifiée     : {stats['ville_vide']} ({100 * stats['ville_vide'] / valid:.1f} %)")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Importe les offres Kaggle dans job_offers.")
    parser.add_argument("--file", default=str(config.RAW_DIR / "postings.csv"))
    parser.add_argument("--skills-file", default=str(config.RAW_DIR / "jobs" / "job_skills.csv"))
    parser.add_argument("--source", default="kaggle_linkedin")
    parser.add_argument("--limit", type=int, default=config.DEFAULT_IMPORT_LIMIT,
                        help="nombre d'offres à importer (0 = tout le périmètre)")
    parser.add_argument("--all-categories", action="store_true",
                        help="ignorer le périmètre : toutes les offres du fichier")
    parser.add_argument("--seed", type=int, default=config.SEED)
    parser.add_argument("--chunksize", type=int, default=config.IMPORT_CHUNK_SIZE)
    parser.add_argument("--dry-run", action="store_true",
                        help="lire et nettoyer sans écrire dans MySQL")
    args = parser.parse_args(argv)

    categories = None if args.all_categories else config.PERIMETER_CATEGORIES
    if args.dry_run:
        writer = DryRunWriter()
        print("MODE ESSAI (--dry-run) : rien n'est écrit dans MySQL.")
    else:
        from src.db import get_engine
        writer = MySQLWriter(get_engine())

    counters, reasons, stats = run_import(
        args.file, args.skills_file, writer, args.source, args.limit, categories,
        args.seed, config.REFERENCE_DATE, args.chunksize)
    print_report(counters, reasons, stats)

    if args.dry_run:
        print("\nExemples d'offres telles qu'elles seraient écrites :")
        for record in writer.samples:
            shown = {k: (v[:70] + "...") if k == "description" else v for k, v in record.items()}
            print(shown)


if __name__ == "__main__":
    sys.exit(main())
