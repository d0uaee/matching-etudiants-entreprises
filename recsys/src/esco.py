"""Chargement du référentiel ESCO (CSV) et de la liste maison dans MySQL (plan A4).

Ce que fait ce module, en simple :
  1. il LIT les fichiers CSV d'ESCO (compétences, métiers, liens métier-compétence, liens
     compétence-compétence) et les nettoie ;
  2. il les ÉCRIT dans les tables skills_ref, occupations_ref, occupation_skill, skill_relations ;
  3. il peut aussi ajouter la liste maison (resources/skills_maison.csv) dans skills_ref.

Les fonctions « read_* » ne touchent pas à la base : on peut les tester sans MySQL.
On peut relancer le chargement sans risque : rien n'est dupliqué (clé = l'URI ESCO).

Lancer depuis recsys/ :
    python -m src.esco --dry-run                       # lit et compte, n'écrit rien
    python -m src.esco                                 # charge ESCO
    python -m src.esco --maison resources/skills_maison.csv   # charge aussi la liste maison
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path

import pandas as pd

import config

SKILL_TYPES = {"skill/competence": "skill", "knowledge": "knowledge"}
RELATIONS = {"essential", "optional"}
CHUNK = 2000


# --- Petits outils -----------------------------------------------------------
def read_csv(path):
    """Lit un fichier CSV en gardant tout en texte (pour ne pas perdre les zéros ni transformer les vides en NaN).

    Args:
        path: chemin du fichier.
    """
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def find_file(directory, prefix):
    """Trouve p.ex. skills_fr.csv (ou skills_en.csv) sans connaître la langue."""
    found = sorted(Path(directory).glob(f"{prefix}_*.csv"))
    if not found:
        raise FileNotFoundError(f"Aucun fichier {prefix}_*.csv dans {directory}")
    return found[0]


def split_labels(*texts):
    """« a\\nb\\nc » -> ['a', 'b', 'c'] (sans vides ni doublons, ordre gardé).
    Dans les CSV d'ESCO, les synonymes sont séparés par un retour à la ligne."""
    out = []
    for text in texts:
        for part in re.split(r"[\n|]", text or ""):
            part = part.strip()
            if part and part not in out:
                out.append(part)
    return out


def is_released(status):
    """Dit si une fiche ESCO est « publiée » (statut vide ou « released ») et donc à garder.

    Args:
        status: valeur de la colonne `status`.
    """
    return status.strip().lower() in ("", "released")


def to_json(labels):
    """Convertit des libellés en texte JSON (accents conservés) pour les stocker dans une colonne.

    Args:
        labels: liste ou dictionnaire de libellés.
    """
    return json.dumps(labels, ensure_ascii=False)


# --- Lecture ----------------------------------------------------------------
def read_skill_relations_with_labels(directory):
    """occupationSkillRelations : liens métier -> compétence, avec les libellés qu'ils portent.
    Dans le paquet « fr », ces libellés sont en anglais : on s'en sert pour label_en."""
    df = read_csv(find_file(directory, "occupationSkillRelations"))
    return df


def read_skills(directory, label_en=None):
    """Compétences ESCO -> liste de dict prêts pour skills_ref."""
    label_en = label_en or {}
    df = read_csv(find_file(directory, "skills"))
    records, dropped = [], 0
    for row in df.to_dict("records"):
        if not is_released(row["status"]) or not row["conceptUri"] or not row["preferredLabel"].strip():
            dropped += 1
            continue
        records.append({
            "uri": norm_uri(row["conceptUri"]),
            "label_fr": row["preferredLabel"].strip()[:255],
            "label_en": (label_en.get(norm_uri(row["conceptUri"])) or None),
            # synonymes + variantes cachées (fautes courantes) : utiles pour retrouver la compétence
            "alt_labels": to_json(split_labels(row["altLabels"], row["hiddenLabels"])),
            "skill_type": SKILL_TYPES.get(row["skillType"].strip(), row["skillType"].strip() or None),
            "origin": "esco",
        })
    return records, dropped


def read_occupations(directory, label_en=None):
    """Lit les métiers ESCO et ignore ceux qui ne sont pas publiés ou n'ont ni identifiant ni libellé.

    Args:
        directory: dossier des CSV ESCO.
        label_en: {adresse ESCO: libellé anglais}, pour compléter les métiers.

    Returns:
        (liste de métiers prête à écrire, nombre de lignes ignorées).
    """
    label_en = label_en or {}
    df = read_csv(find_file(directory, "occupations"))
    records, dropped = [], 0
    for row in df.to_dict("records"):
        if not is_released(row["status"]) or not row["conceptUri"] or not row["preferredLabel"].strip():
            dropped += 1
            continue
        records.append({
            "uri": norm_uri(row["conceptUri"]),
            "label_fr": row["preferredLabel"].strip()[:255],
            "label_en": (label_en.get(norm_uri(row["conceptUri"])) or None),
            "alt_labels": to_json(split_labels(row["altLabels"], row["hiddenLabels"])),
            "isco_code": row["iscoGroup"].strip()[:10] or None,
        })
    return records, dropped


def english_labels(relations):
    """URI -> libellé anglais, pris dans les fichiers de relations (première valeur non vide)."""
    skills, occupations = {}, {}
    for row in relations[["occupationUri", "occupationLabel", "skillUri", "skillLabel"]].to_dict("records"):
        if row["skillLabel"].strip():
            skills.setdefault(norm_uri(row["skillUri"]), row["skillLabel"].strip()[:255])
        if row["occupationLabel"].strip():
            occupations.setdefault(norm_uri(row["occupationUri"]), row["occupationLabel"].strip()[:255])
    return skills, occupations


def read_skill_skill(directory):
    """Lit les liens entre compétences (essentielle, optionnelle, etc.).

    Args:
        directory: dossier des CSV ESCO.

    Returns:
        Liste de (compétence d'origine, compétence liée, type de lien en minuscules).
    """
    df = read_csv(find_file(directory, "skillSkillRelations"))
    return [(r["originalSkillUri"], r["relatedSkillUri"], r["relationType"].strip().lower())
            for r in df.to_dict("records")]


def read_maison(csv_path):
    """Liste maison -> dict prêts pour skills_ref (uri NULL, origin 'maison')."""
    df = read_csv(csv_path)
    records = []
    for row in df.to_dict("records"):
        label = row["label"].strip()
        records.append({
            "uri": None, "label_fr": label, "label_en": label,
            "alt_labels": to_json(split_labels(row["aliases"])),
            "skill_type": "technology", "origin": "maison",
        })
    return records


# --- Écriture dans MySQL ----------------------------------------------------
def chunks(items, size=CHUNK):
    """Découpe une liste en blocs de taille fixe (pour écrire dans la base par paquets).

    Args:
        items: la liste à découper.
        size: taille d'un bloc.
    """
    for i in range(0, len(items), size):
        yield items[i:i + size]


SKILL_UPSERT = """
INSERT INTO skills_ref (uri, label_fr, label_en, alt_labels, skill_type, origin)
VALUES (:uri, :label_fr, :label_en, :alt_labels, :skill_type, :origin)
ON DUPLICATE KEY UPDATE label_fr = VALUES(label_fr), label_en = VALUES(label_en),
                        alt_labels = VALUES(alt_labels), skill_type = VALUES(skill_type)
"""
OCC_UPSERT = """
INSERT INTO occupations_ref (uri, label_fr, label_en, alt_labels, isco_code)
VALUES (:uri, :label_fr, :label_en, :alt_labels, :isco_code)
ON DUPLICATE KEY UPDATE label_fr = VALUES(label_fr), label_en = VALUES(label_en),
                        alt_labels = VALUES(alt_labels), isco_code = VALUES(isco_code)
"""
OCC_SKILL_INSERT = "INSERT IGNORE INTO occupation_skill (occupation_id, skill_id, relation) VALUES (:o, :s, :r)"
SKILL_REL_INSERT = "INSERT IGNORE INTO skill_relations (skill_id, related_skill_id, relation) VALUES (:a, :b, :r)"


def run_many(engine, sql, rows):
    """Exécute une requête d'écriture pour toutes les lignes, par blocs ; chaque bloc est une transaction (tout ou rien).

    Args:
        engine: connexion SQLAlchemy à la base.
        sql: requête avec paramètres nommés.
        rows: liste de dictionnaires de paramètres.
    """
    from sqlalchemy import text
    for block in chunks(rows):
        with engine.begin() as conn:  # un bloc = une transaction : tout ou rien
            conn.execute(text(sql), block)


def norm_uri(uri):
    """Même écriture partout : sans espaces ni retours à la ligne autour."""
    return str(uri).strip()


def id_map(engine, table):
    """URI -> id, tel qu'enregistré en base."""
    from sqlalchemy import text
    with engine.connect() as conn:
        result = conn.execute(text(f"SELECT id, uri FROM {table} WHERE uri IS NOT NULL")).fetchall()
    return {norm_uri(row[1]): row[0] for row in result}


def count(engine, table):
    """Nombre de lignes d'une table.

    Args:
        engine: connexion SQLAlchemy à la base.
        table: nom de la table (doit venir du code, jamais d'une saisie).
    """
    from sqlalchemy import text
    with engine.connect() as conn:
        return conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()


def load_esco(engine, directory, log=print):
    """Lit les CSV ESCO et les écrit dans skills_ref, occupations_ref, occupation_skill et skill_relations.

    Relançable sans risque : rien n'est dupliqué (la clé est l'adresse ESCO).

    Args:
        engine: connexion SQLAlchemy à la base.
        directory: dossier des CSV ESCO.
        log: fonction d'affichage des comptes.
    """
    relations = read_skill_relations_with_labels(directory)
    skill_en, occ_en = english_labels(relations)
    skills, sk_dropped = read_skills(directory, skill_en)
    occupations, oc_dropped = read_occupations(directory, occ_en)
    log(f"Compétences lues : {len(skills)} (ignorées : {sk_dropped}), dont {sum(1 for s in skills if s['label_en'])} avec libellé anglais")
    log(f"Métiers lus      : {len(occupations)} (ignorés : {oc_dropped}), dont {sum(1 for o in occupations if o['label_en'])} avec libellé anglais")

    run_many(engine, SKILL_UPSERT, skills)
    run_many(engine, OCC_UPSERT, occupations)
    skill_ids, occ_ids = id_map(engine, "skills_ref"), id_map(engine, "occupations_ref")
    log(f"URI connues en base : {len(skill_ids)} compétences, {len(occ_ids)} métiers")

    rows, skipped = [], Counter()
    unknown = {"métier": [], "compétence": []}
    for r in relations.to_dict("records"):
        o, s = occ_ids.get(norm_uri(r["occupationUri"])), skill_ids.get(norm_uri(r["skillUri"]))
        rel = r["relationType"].strip().lower()
        if o is None:
            skipped["métier inconnu"] += 1
            unknown["métier"].append(r["occupationUri"])
        elif s is None:
            skipped["compétence inconnue"] += 1
            unknown["compétence"].append(r["skillUri"])
        elif rel not in RELATIONS:
            skipped[f"type de lien « {rel} »"] += 1
        else:
            rows.append({"o": o, "s": s, "r": rel})
    run_many(engine, OCC_SKILL_INSERT, rows)
    log(f"Liens métier-compétence : {len(rows)} envoyés, ignorés : {dict(skipped)}")
    for kind, examples in unknown.items():
        if examples:
            log(f"  exemple de {kind} inconnu(e) : {examples[0]!r}")
    if not rows:
        log(f"  clé de la base, pour comparer : {next(iter(skill_ids), None)!r}")

    rows, skipped = [], Counter()
    for a, b, rel in read_skill_skill(directory):
        a, b = norm_uri(a), norm_uri(b)
        if a in skill_ids and b in skill_ids and rel:
            rows.append({"a": skill_ids[a], "b": skill_ids[b], "r": rel})
        else:
            skipped["compétence inconnue"] += 1
    run_many(engine, SKILL_REL_INSERT, rows)
    log(f"Liens compétence-compétence : {len(rows)} envoyés, ignorés : {dict(skipped)}")

    for table in ("skills_ref", "occupations_ref", "occupation_skill", "skill_relations"):
        log(f"  {table:18s}: {count(engine, table)} lignes en base")


def read_merges(path):
    """resources/maison_merges.csv : colonnes maison_label, esco_label.
    Dit « cet outil de la liste maison est déjà dans ESCO sous tel libellé »."""
    if not path or not Path(path).exists():
        return {}
    df = read_csv(path)
    return {r["maison_label"].strip().lower(): r["esco_label"].strip() for r in df.to_dict("records")
            if r["maison_label"].strip() and r["esco_label"].strip()}


def plan_merges(records, merges, esco_by_label):
    """Sépare la liste maison en deux : ce qu'on ajoute comme nouvelles compétences (`keep`) et ce qu'on
    rattache à une compétence ESCO existante (`extras`).
    esco_by_label : {libellé ESCO en minuscules: id}. Retourne (keep, extras, merged_labels, missing)."""
    keep, extras, merged, missing = [], {}, [], []
    for record in records:
        key = record["label_fr"].lower()
        target = merges.get(key)
        if target is None:
            keep.append(record)
        elif target.lower() in esco_by_label:
            esco_id = esco_by_label[target.lower()]
            extras.setdefault(esco_id, []).extend([record["label_fr"]] + json.loads(record["alt_labels"]))
            merged.append(record["label_fr"])
        else:                       # libellé ESCO introuvable : on garde l'outil comme compétence maison
            keep.append(record)
            missing.append((record["label_fr"], target))
    return keep, extras, merged, missing


def alt_list(value):
    """alt_labels lu en base (texte JSON ou déjà une liste) -> liste."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            value = []
    return list(value or [])


def union_labels(existing, extras):
    """Ajoute des synonymes sans doublon (comparaison sans tenir compte des majuscules)."""
    out = list(existing)
    seen = {label.lower() for label in out}
    for label in extras:
        if label.strip() and label.lower() not in seen:
            out.append(label.strip())
            seen.add(label.lower())
    return out


def load_maison(engine, csv_path, merges_path=None, log=print):
    """Ajoute la liste maison. Pas d'URI pour retrouver une ligne : on compare les libellés.
    Les outils que ESCO a déjà (voir maison_merges.csv) ne deviennent PAS de nouvelles compétences :
    leurs noms sont ajoutés comme synonymes de la compétence ESCO, et leur éventuelle ligne maison
    est supprimée de skills_ref (pour que le site n'affiche pas « Java » deux fois)."""
    from sqlalchemy import bindparam, text
    records = read_maison(csv_path)
    merges = read_merges(merges_path)
    with engine.connect() as conn:
        esco_rows = conn.execute(text("SELECT id, label_fr, alt_labels FROM skills_ref WHERE origin = 'esco' ORDER BY id")).fetchall()
        existing = {label.lower(): i for i, label in
                    conn.execute(text("SELECT id, label_fr FROM skills_ref WHERE origin = 'maison'"))}
    esco_by_label = {}
    for row in esco_rows:
        esco_by_label.setdefault((row[1] or "").lower(), row[0])
    alt_of = {row[0]: row[2] for row in esco_rows}

    keep, extras, merged, missing = plan_merges(records, merges, esco_by_label)

    updates = [{"id": esco_id, "alt_labels": to_json(union_labels(alt_list(alt_of[esco_id]), labels))}
               for esco_id, labels in extras.items()]
    run_many(engine, "UPDATE skills_ref SET alt_labels = :alt_labels WHERE id = :id", updates)

    to_delete = [label.lower() for label in merged if label.lower() in existing]
    if to_delete:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM skills_ref WHERE origin = 'maison' AND LOWER(label_fr) IN :labels")
                         .bindparams(bindparam("labels", expanding=True)), {"labels": to_delete})

    new = [r for r in keep if r["label_fr"].lower() not in existing]
    old = [dict(r, id=existing[r["label_fr"].lower()]) for r in keep if r["label_fr"].lower() in existing]
    run_many(engine, "INSERT INTO skills_ref (uri, label_fr, label_en, alt_labels, skill_type, origin) "
                     "VALUES (:uri, :label_fr, :label_en, :alt_labels, :skill_type, :origin)", new)
    run_many(engine, "UPDATE skills_ref SET alt_labels = :alt_labels WHERE id = :id", old)
    log(f"Liste maison : {len(new)} ajoutées, {len(old)} mises à jour, "
        f"{len(merged)} rattachées à ESCO (dont {len(to_delete)} lignes maison supprimées)")
    for label, target in missing:
        log(f"  ATTENTION : « {label} » devait être rattaché à « {target} », introuvable dans ESCO : gardé comme compétence maison")


# --- Programme principal ----------------------------------------------------
def main(argv=None):
    """Point d'entrée : charge ESCO (et, avec `--maison`, la liste maison) ; `--dry-run` lit et compte sans écrire.
    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`).
    """
    p = argparse.ArgumentParser(description="Charge ESCO (et la liste maison) dans MySQL")
    p.add_argument("--dir", type=Path, default=config.RAW_DIR / "esco" / "fr", help="dossier des CSV ESCO")
    p.add_argument("--maison", type=Path, default=None, help="chemin de skills_maison.csv à charger aussi")
    p.add_argument("--merges", type=Path, default=config.BASE_DIR / "resources" / "maison_merges.csv",
                   help="outils de la liste maison déjà présents dans ESCO (rattachés au lieu d'être ajoutés)")
    p.add_argument("--dry-run", action="store_true", help="lit les fichiers et affiche les comptes, sans écrire")
    args = p.parse_args(argv)

    if args.dry_run:
        relations = read_skill_relations_with_labels(args.dir)
        skill_en, occ_en = english_labels(relations)
        skills, sk_dropped = read_skills(args.dir, skill_en)
        occupations, oc_dropped = read_occupations(args.dir, occ_en)
        print(f"Compétences : {len(skills)} (ignorées {sk_dropped}), avec libellé anglais : {sum(1 for s in skills if s['label_en'])}")
        print(f"Métiers     : {len(occupations)} (ignorés {oc_dropped}), avec libellé anglais : {sum(1 for o in occupations if o['label_en'])}")
        print(f"Liens métier-compétence : {len(relations)} ; compétence-compétence : {len(read_skill_skill(args.dir))}")
        for s in skills[:5]:
            print("  exemple :", s["label_fr"], "|", s["label_en"], "|", s["skill_type"])
        if args.maison:
            print(f"Liste maison : {len(read_maison(args.maison))} lignes, dont {len(read_merges(args.merges))} outils à rattacher à ESCO")
        return

    from src.db import get_engine
    engine = get_engine()
    load_esco(engine, args.dir)
    if args.maison:
        load_maison(engine, args.maison, args.merges)


if __name__ == "__main__":
    main()
