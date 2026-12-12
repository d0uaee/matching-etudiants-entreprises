"""Dictionnaire d'alias des compétences (plan A4, point 3).

À quoi ça sert, en simple : pour retrouver une compétence dans le texte d'une offre (étape A5),
on prépare une grande table « formulation -> compétence ». Ce module la fabrique :

  - il part de skills_ref (ESCO + liste maison) ;
  - pour chaque compétence, il prend ses libellés et synonymes ;
  - il les met sous une forme normalisée : minuscules, sans accents, mots ramenés à leur forme
    de base (« managing teams » devient « manage team ») ;
  - il écrit le résultat dans data/processed/aliases.csv.

IMPORTANT pour A5 : le texte des offres devra être normalisé avec exactement la même fonction
(normalize_many), sinon les formes ne se retrouveront pas.

Une langue = un jeu de lignes : « en » (anglais) et « fr » (français). A5 choisira le jeu selon
la langue de l'offre (colonne `lang` de job_offers).

Lancer depuis recsys/ :
    python -m src.aliases --limit 300      # essai rapide sur 300 compétences
    python -m src.aliases                  # tout
"""
import argparse
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

import pandas as pd

import config

PROCESSED_DIR = config.BASE_DIR / "data" / "processed"
MODELS = {"en": "en_core_web_sm", "fr": "fr_core_news_sm"}
PARENTHESES = re.compile(r"\s*\([^)]*\)")


# --- Normalisation ----------------------------------------------------------
def strip_accents(text):
    """Retire les accents d'un texte (« é » devient « e »).

    Args:
        text: le texte à transformer.
    """
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def pre_clean(text):
    """Avant spaCy : apostrophes droites, minuscules, espaces simples."""
    text = text.replace("’", "'").replace("‘", "'").replace("`", "'")
    return " ".join(text.lower().split())


def normalize_many(texts, nlp):
    """Liste de textes -> liste de formes normalisées (lemmes, sans accents, séparés par un espace).
    `nlp` est un modèle spaCy (ou tout objet qui a une méthode pipe)."""
    out = []
    for doc in nlp.pipe([pre_clean(t) for t in texts], batch_size=1000):
        lemmas = [strip_accents(tok.lemma_.lower()).strip() for tok in doc if not tok.is_space]
        out.append(" ".join(lemma for lemma in lemmas if lemma))
    return out


def variants(label):
    """« Python (computer programming) » -> [« Python (computer programming) », « Python »]."""
    label = label.strip()
    result = [label] if label else []
    short = PARENTHESES.sub("", label).strip()
    if short and short != label:
        result.append(short)
    return result


def load_models(languages=("en", "fr")):
    """Charge les modèles spaCy (analyse des mots) sans les parties inutiles ici (parser, entités).

    Args:
        languages: langues voulues, parmi « en » et « fr ».

    Returns:
        {langue: modèle spaCy}.
    """
    import spacy
    return {lang: spacy.load(MODELS[lang], disable=["parser", "ner"]) for lang in languages}


# --- Construction ------------------------------------------------------------
def as_list(value):
    """Convertit une valeur de la base (liste, texte JSON ou vide) en liste Python ; toute valeur illisible donne une liste vide.

    Args:
        value: liste, tuple, texte JSON ou None.
    """
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return list(value)
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, list) else []
    except (TypeError, ValueError):
        return []


def candidate_phrases(skill, flagged):
    """Toutes les formulations d'une compétence : [(langue, texte, source, ambigu_déclaré)].
    `flagged` = ensemble des noms déclarés ambigus dans la liste maison (valable pour toute compétence)."""
    out = []
    if skill["origin"] == "maison":
        names = [(skill["label_fr"], "maison_label")] + [(a, "maison_alias") for a in as_list(skill["alt_labels"])]
        for name, source in names:
            for lang in ("en", "fr"):   # un nom d'outil vaut dans les deux langues
                out.append((lang, name, source, name.lower() in flagged))
        return out
    for text in variants(skill["label_fr"] or ""):
        out.append(("fr", text, "label_fr", text.lower() in flagged))
    for alt in as_list(skill["alt_labels"]):
        for text in variants(alt):
            out.append(("fr", text, "alt", text.lower() in flagged))
    for text in variants(skill["label_en"] or ""):
        out.append(("en", text, "label_en", text.lower() in flagged))
    return out


def build_entries(skills, ambiguous_by_label, nlps):
    """skills : liste de dict (id, uri, label_fr, label_en, alt_labels, skill_type, origin).
    ambiguous_by_label : {libellé maison en minuscules: {noms ambigus en minuscules}}."""
    flagged = set().union(*ambiguous_by_label.values()) if ambiguous_by_label else set()
    phrases = []
    for skill in skills:
        for lang, text, source, declared in candidate_phrases(skill, flagged):
            phrases.append((lang, text, skill, source, declared))

    normalized = {}
    for lang, nlp in nlps.items():
        texts = sorted({text for l, text, *_ in phrases if l == lang})
        normalized[lang] = dict(zip(texts, normalize_many(texts, nlp)))

    entries, seen = [], set()
    for lang, text, skill, source, declared in phrases:
        alias = normalized[lang][text]
        if not alias or (lang, alias, skill["id"]) in seen:
            continue
        seen.add((lang, alias, skill["id"]))
        # « trop court » se juge sur le texte d'origine : « iOS » devient « io » après lemmatisation
        # mais reste un nom de trois lettres, pas un mot ambigu de deux lettres.
        too_short = len(strip_accents(text.lower()).replace(" ", "")) <= 2
        entries.append({
            "lang": lang, "alias": alias, "skill_id": skill["id"], "uri": skill["uri"],
            "origin": skill["origin"], "skill_type": skill["skill_type"], "source": source,
            "n_tokens": len(alias.split()), "ambiguous": int(declared or too_short),
        })
    return entries


LABEL_SOURCES = ("label_fr", "label_en", "maison_label")


def priority(entry):
    """Qui gagne quand deux compétences ont le même alias :
      1. celle pour qui c'est le NOM PRINCIPAL, avant celle pour qui c'est un simple synonyme
         (« biologie » va à la compétence « biologie », pas à « sciences du vivant ») ;
      2. à égalité, ESCO avant la liste maison ;
      3. puis connaissance avant savoir-faire, puis le plus petit identifiant."""
    return (entry["source"] not in LABEL_SOURCES, entry["origin"] != "esco",
            entry["skill_type"] != "knowledge", entry["skill_id"])


def resolve_conflicts(entries, label_of):
    """Un alias (dans une langue) ne mène qu'à UNE compétence. Les perdants sont listés à part."""
    groups = defaultdict(list)
    for e in entries:
        groups[(e["lang"], e["alias"])].append(e)
    kept, conflicts = [], []
    for (lang, alias), group in groups.items():
        winner = min(group, key=priority)
        winner = dict(winner, ambiguous=int(any(e["ambiguous"] for e in group)))
        kept.append(winner)
        for e in group:
            if e["skill_id"] != winner["skill_id"]:
                conflicts.append({
                    "lang": lang, "alias": alias,
                    "kept_id": winner["skill_id"], "kept_label": label_of[winner["skill_id"]],
                    "kept_origin": winner["origin"],
                    "dropped_id": e["skill_id"], "dropped_label": label_of[e["skill_id"]],
                    "dropped_origin": e["origin"],
                })
    return kept, conflicts


# --- Règles manuelles (forcer ou exclure un alias) -------------------------------
def read_rules(path):
    """resources/alias_rules.csv : colonnes alias, action (force|exclude), skill_label."""
    if not path or not Path(path).exists():
        return []
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    return [r for r in df.to_dict("records") if r["alias"].strip()]


def apply_rules(kept, rules, by_label, nlps):
    """Corrige à la main les cas où la règle automatique se trompe.
      force   : l'alias va à la compétence nommée (même si ESCO le donne à une autre) ;
      exclude : l'alias est supprimé.
    Retourne (lignes, avertissements)."""
    index = {(e["lang"], e["alias"]): i for i, e in enumerate(kept)}
    removed, added, warnings = set(), [], []
    for rule in rules:
        action, text = rule["action"].strip().lower(), rule["alias"].strip()
        skill = by_label.get(rule["skill_label"].strip().lower()) if action == "force" else None
        if action == "force" and skill is None:
            warnings.append(f"règle ignorée : compétence « {rule['skill_label']} » introuvable (alias « {text} »)")
            continue
        for lang, nlp in nlps.items():
            alias = normalize_many([text], nlp)[0]
            old = index.get((lang, alias))
            if old is not None:
                removed.add(old)
            if action == "force" and alias:
                short = len(strip_accents(text.lower()).replace(" ", "")) <= 2
                added.append({
                    "lang": lang, "alias": alias, "skill_id": skill["id"], "uri": skill["uri"],
                    "origin": skill["origin"], "skill_type": skill["skill_type"], "source": "rule",
                    "n_tokens": len(alias.split()),
                    "ambiguous": int(short or (old is not None and kept[old]["ambiguous"])),
                })
    return [e for i, e in enumerate(kept) if i not in removed] + added, warnings


# --- Entrée / sortie ----------------------------------------------------------
def read_ambiguous(maison_csv):
    """{libellé en minuscules: {noms ambigus}} depuis skills_maison.csv."""
    df = pd.read_csv(maison_csv, dtype=str, keep_default_na=False)
    return {row["label"].strip().lower(): {n.strip().lower() for n in row["ambiguous"].split("|") if n.strip()}
            for row in df.to_dict("records")}


def read_skills(engine, limit=None):
    """Lit les compétences de skills_ref (ESCO et liste maison).

    Args:
        engine: connexion SQLAlchemy à la base.
        limit: ne lire que les N premières (pour un essai) ; None = toutes.

    Returns:
        Liste de dictionnaires (id, uri, label_fr, label_en, alt_labels, skill_type, origin).
    """
    from sqlalchemy import text
    sql = "SELECT id, uri, label_fr, label_en, alt_labels, skill_type, origin FROM skills_ref ORDER BY id"
    if limit:
        sql += f" LIMIT {int(limit)}"
    with engine.connect() as conn:
        rows = conn.execute(text(sql)).fetchall()
    return [dict(zip(("id", "uri", "label_fr", "label_en", "alt_labels", "skill_type", "origin"), r)) for r in rows]


def run(skills, maison_csv, nlps, out_dir, rules_csv=None, log=print):
    """Construit le dictionnaire d'alias et l'écrit dans `out_dir`/aliases.csv.

    Étapes : un alias par libellé et synonyme (normalisé), résolution des conflits (deux compétences pour le même alias),
    application des règles manuelles (resources/alias_rules.csv), puis écriture triée par langue et alias.

    Args:
        skills: compétences lues par `read_skills`.
        maison_csv: fichier de la liste maison (pour repérer les alias ambigus).
        nlps: modèles spaCy par langue (voir `load_models`).
        out_dir: dossier de sortie (créé si besoin).
        rules_csv: fichier de règles manuelles, ou None.
        log: fonction d'affichage des messages.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    label_of = {s["id"]: s["label_fr"] or s["label_en"] for s in skills}
    entries = build_entries(skills, read_ambiguous(maison_csv), nlps)
    kept, conflicts = resolve_conflicts(entries, label_of)
    by_label = {}
    for s in sorted(skills, key=lambda x: x["id"]):
        by_label.setdefault((s["label_fr"] or "").lower(), s)
    kept, warnings = apply_rules(kept, read_rules(rules_csv), by_label, nlps)
    for message in warnings:
        log("ATTENTION : " + message)

    table = pd.DataFrame(kept).sort_values(["lang", "alias"])
    table.to_csv(out_dir / "aliases.csv", index=False, encoding="utf-8")
    pd.DataFrame(conflicts).to_csv(out_dir / "aliases_conflicts.csv", index=False, encoding="utf-8")

    log(f"Compétences lues : {len(skills)}")
    log(f"Alias écrits : {len(table)}  ->  {out_dir / 'aliases.csv'}")
    log(table.groupby(["lang", "origin"]).size().to_string())
    log(f"Alias ambigus (désactivés par défaut en A5) : {int(table['ambiguous'].sum())}")
    log(f"Alias réclamés par plusieurs compétences : {len(conflicts)}  ->  {out_dir / 'aliases_conflicts.csv'}")
    return table, conflicts


def main(argv=None):
    """Point d'entrée : lit les compétences en base et écrit le dictionnaire d'alias (options `--maison`, `--rules`, `--out`, `--limit`).
    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`).
    """
    p = argparse.ArgumentParser(description="Construit le dictionnaire d'alias des compétences")
    p.add_argument("--maison", type=Path, default=config.BASE_DIR / "resources" / "skills_maison.csv")
    p.add_argument("--rules", type=Path, default=config.BASE_DIR / "resources" / "alias_rules.csv")
    p.add_argument("--out", type=Path, default=PROCESSED_DIR)
    p.add_argument("--limit", type=int, default=None, help="n'utiliser que les N premières compétences (essai)")
    args = p.parse_args(argv)

    from src.db import get_engine
    skills = read_skills(get_engine(), args.limit)
    run(skills, args.maison, load_models(), args.out, args.rules)


if __name__ == "__main__":
    main()
