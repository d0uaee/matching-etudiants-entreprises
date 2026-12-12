"""Extraction des compétences d'une offre à partir de son texte (plan A5, points 1, 2 et 4).

En simple : on lit la description d'une offre et on repère les compétences qu'elle cite
(« Python », « gestion de projet », « SAP »...) grâce au dictionnaire d'alias construit en A4.

Les étapes pour UNE offre :
  1. on découpe le texte en petites unités (lignes, phrases) et on note dans quelle SECTION elles sont :
     « Exigences » ou « Nice to have / atouts ». Une compétence trouvée dans un souhait est
     « souhaitee », sinon « requise » ;
  2. chaque unité est normalisée EXACTEMENT comme les alias (minuscules, sans accents, mots ramenés à
     leur forme de base) ;
  3. on cherche dans l'unité les alias connus, en gardant toujours la PLUS LONGUE correspondance
     (« gestion de projet » gagne sur « gestion ») ;
  4. les alias ambigus (« R », « Go », « Excel »...) ne sont gardés que s'il y a un contexte clair :
     un mot comme « langage », « logiciel », « framework » à côté, ou une autre compétence sûre juste à côté
     (liste de technologies).

Le plan prévoit ensuite un repli par embeddings et une mesure sur 100 offres annotées : voir la suite d'A5.

Lancer depuis recsys/ :
    python -m src.extract_skills preview --n 10        # montre ce qui est trouvé, n'écrit rien
    python -m src.extract_skills run --limit 200 --dry-run
    python -m src.extract_skills run                   # écrit offer_skills et remet needs_extraction à 0
"""
import argparse
import re
import time
from collections import defaultdict
from pathlib import Path

import pandas as pd

import config
from src.aliases import pre_clean, strip_accents

ALIASES_CSV = config.BASE_DIR / "data" / "processed" / "aliases.csv"

# --- Sections ---------------------------------------------------------------------
# Un titre de section est reconnu seulement s'il est suivi de « : » ou d'un retour à la ligne.
NICE_HEADINGS = [r"nice[- ]to[- ]have(?: skills)?", r"preferred(?: qualifications| skills| experience)?",
                 r"bonus(?: points)?", r"desired(?: qualifications| skills)?", r"atouts?", r"souhait[ée]s?",
                 r"un plus", r"appréciés?", r"serait un plus"]
REQUIRED_HEADINGS = [r"requirements?", r"(?:minimum |basic |required )?qualifications?", r"required skills",
                     r"must[- ]have(?: skills)?", r"what you(?:'|’)ll need", r"what we(?:'|’)re looking for",
                     r"who you are", r"your profile", r"profil recherch[ée]", r"vous avez", r"exigences",
                     r"comp[ée]tences requises", r"pr[ée]requis", r"skills(?: and experience)?"]
OTHER_HEADINGS = [r"responsibilit(?:y|ies)", r"what you(?:'|’)ll do", r"about (?:us|the role|the job|the team)",
                  r"benefits?", r"what we offer", r"we offer", r"vos missions?", r"missions?",
                  r"ce que nous offrons", r"avantages", r"salary", r"compensation", r"equal opportunity",
                  r"description du poste", r"job description"]
HEADING_RE = re.compile(
    r"(?<![A-Za-zÀ-ÿ])(?:(?P<nice>" + "|".join(NICE_HEADINGS) + r")|(?P<required>" + "|".join(REQUIRED_HEADINGS)
    + r")|(?P<other>" + "|".join(OTHER_HEADINGS) + r"))\s*(?::|\n)", re.IGNORECASE)
# « Docker est un plus », « Python is a plus » : le souhait est dans la phrase elle-même.
INLINE_NICE_RE = re.compile(r"\b(?:nice to have|is a plus|are a plus|a plus|preferred|bonus|ideally|"
                            r"est un plus|sont un plus|un atout|souhait[ée]e?s?|idéalement)\b", re.IGNORECASE)
# Phrases juridiques (égalité des chances, etc.) : jamais des compétences (« genetic information », « pregnancy »...).
SKIP_UNIT_RE = re.compile(r"equal opportunity|equal employment|discriminat|protected (?:class|status|veteran)|"
                          r"genetic information|sexual orientation|gender identity|egalite des chances|"
                          r"without regard to", re.IGNORECASE)
SEPARATORS = {",", ";", "/", "&", "and", "et", "or", "ou", "(", ")", "|", "-"}
UNIT_SPLIT_RE = re.compile(r"\n+|(?<=[.!?;])\s+")


def split_units(text):
    """Découpe en unités (lignes, phrases) avec leur importance : [(« requise » | « souhaitee », texte)]."""
    state, last, segments = "requise", 0, []
    for match in HEADING_RE.finditer(text):
        segments.append((state, text[last:match.start()]))
        state = "souhaitee" if match.group("nice") else "requise"
        last = match.end()
    segments.append((state, text[last:]))
    units = []
    for state, segment in segments:
        for unit in UNIT_SPLIT_RE.split(segment):
            unit = unit.strip(" \t•-*·–—.;!?")
            if unit and not SKIP_UNIT_RE.search(strip_accents(unit.lower())):
                units.append(("souhaitee" if (state == "souhaitee" or INLINE_NICE_RE.search(unit)) else "requise", unit))
    return units


# --- Dictionnaire -----------------------------------------------------------------------
class AliasIndex:
    """Les alias d'une langue, rangés par premier mot, les plus longs d'abord."""

    def __init__(self, table):
        self.by_first = defaultdict(list)
        for row in table.itertuples():
            tokens = tuple(str(row.alias).split())
            if tokens:
                self.by_first[tokens[0]].append((tokens, int(row.skill_id), bool(row.ambiguous)))
        for entries in self.by_first.values():
            entries.sort(key=lambda e: -len(e[0]))


def load_indexes(path=ALIASES_CSV):
    """Charge le dictionnaire d'alias, un index par langue.

    Args:
        path: fichier aliases.csv écrit par `python -m src.aliases`.

    Returns:
        {"en": index anglais, "fr": index français}.
    """
    table = pd.read_csv(path, keep_default_na=False, dtype={"alias": str})
    return {lang: AliasIndex(table[table["lang"] == lang]) for lang in ("en", "fr")}


def lemma_tokens(texts, nlp):
    """Mêmes étapes que aliases.normalize_many, mais on garde la liste de mots (indispensable : sinon
    « teams » ne retrouverait pas « team »)."""
    out = []
    for doc in nlp.pipe([pre_clean(t) for t in texts], batch_size=64):
        tokens = [strip_accents(tok.lemma_.lower()).strip() for tok in doc if not tok.is_space]
        out.append([t for t in tokens if t])
    return out


# --- Recherche ----------------------------------------------------------------------------
CONTEXT_WORDS = {"language", "langage", "programming", "programmation", "software", "logiciel", "framework",
                 "library", "bibliotheque", "tool", "outil", "stack", "technology", "technologie", "skill",
                 "competence", "experience", "knowledge", "proficiency", "maitrise", "connaissance"}


def find_matches(tokens, index):
    """[(début, fin, skill_id, ambigu)] : toujours la correspondance la plus longue à chaque position."""
    matches, i = [], 0
    while i < len(tokens):
        found = None
        for alias_tokens, skill_id, ambiguous in index.by_first.get(tokens[i], ()):
            if tuple(tokens[i:i + len(alias_tokens)]) == alias_tokens:
                found = (i, i + len(alias_tokens), skill_id, ambiguous)
                break
        if found:
            matches.append(found)
            i = found[1]
        else:
            i += 1
    return matches


def keep_ambiguous(matches, tokens, window=3, list_distance=4):
    """Un alias ambigu est gardé s'il a un mot de contexte tout près, ou une compétence sûre juste à côté."""
    sure = [m for m in matches if not m[3]]
    kept = []
    for m in matches:
        if not m[3]:
            kept.append(m)
            continue
        start, end = m[0], m[1]
        around = tokens[max(0, start - window):start] + tokens[end:end + window]
        near_sure = any(
            (0 < o[0] - end <= list_distance and all(t in SEPARATORS for t in tokens[end:o[0]]))
            or (0 < start - o[1] <= list_distance and all(t in SEPARATORS for t in tokens[o[1]:start]))
            for o in sure)
        if any(word in CONTEXT_WORDS for word in around) or near_sure:
            kept.append(m)
    return kept


def extract_offer(text, index, nlp):
    """{skill_id: « requise » | « souhaitee »} pour une offre."""
    units = split_units(text)
    found = {}
    for (importance, _), tokens in zip(units, lemma_tokens([u for _, u in units], nlp)):
        for _, _, skill_id, _ in keep_ambiguous(find_matches(tokens, index), tokens):
            if found.get(skill_id) != "requise":
                found[skill_id] = importance
    return found


# --- Base de données --------------------------------------------------------------------------
def read_offers(engine, limit=None, only_pending=True, random_seed=None):
    """Lit les offres à traiter (doublons exclus).

    Args:
        engine: connexion SQLAlchemy à la base.
        limit: nombre maximum d'offres ; None = toutes.
        only_pending: True = seulement celles qui ont needs_extraction = 1.
        random_seed: si donné, ordre aléatoire reproductible (pour tirer un échantillon) ; sinon ordre des identifiants.

    Returns:
        Liste de lignes (id, description, lang, updated_at).
    """
    from sqlalchemy import text
    sql = "SELECT id, description, lang, updated_at FROM job_offers WHERE status <> 'doublon'"
    if only_pending:
        sql += " AND needs_extraction = 1"
    sql += f" ORDER BY RAND({int(random_seed)})" if random_seed is not None else " ORDER BY id"
    if limit:
        sql += f" LIMIT {int(limit)}"
    with engine.connect() as conn:
        return [dict(zip(("id", "description", "lang", "updated_at"), r)) for r in conn.execute(text(sql))]


def skill_labels(engine):
    """Libellé de chaque compétence (anglais d'abord, sinon français).

    Args:
        engine: connexion SQLAlchemy à la base.

    Returns:
        {id de compétence: libellé}.
    """
    from sqlalchemy import text
    with engine.connect() as conn:
        return {i: (en or fr) for i, fr, en in conn.execute(text("SELECT id, label_fr, label_en FROM skills_ref"))}


def write_extraction(engine, results):
    """results : liste de (offre, {skill_id: importance}). Remplace seulement les lignes `extraction`."""
    from sqlalchemy import text
    from src.esco import chunks
    for block in chunks(results, 200):
        with engine.begin() as conn:     # un bloc = une transaction : tout ou rien
            for offer, skills in block:
                # la remise à zéro n'a lieu que si l'offre n'a pas été modifiée entre-temps
                done = conn.execute(text("UPDATE job_offers SET needs_extraction = 0 "
                                         "WHERE id = :id AND updated_at = :ts"), {"id": offer["id"], "ts": offer["updated_at"]})
                if done.rowcount == 0:
                    continue
                conn.execute(text("DELETE FROM offer_skills WHERE offer_id = :id AND source = 'extraction'"), {"id": offer["id"]})
                if skills:
                    conn.execute(text("INSERT INTO offer_skills (offer_id, skill_id, importance, source, confidence) "
                                      "VALUES (:o, :s, :i, 'extraction', 1)"),
                                 [{"o": offer["id"], "s": s, "i": imp} for s, imp in skills.items()])


def load_models():
    """Charge les modèles spaCy anglais et français (voir `src.aliases.load_models`)."""
    from src.aliases import load_models as load
    return load()


def pick_language(offer):
    """Langue à utiliser pour une offre : « fr » si la colonne `lang` le dit, « en » dans tous les autres cas.

    Args:
        offer: ligne ou dictionnaire d'offre avec la clé `lang`.
    """
    return "fr" if (offer["lang"] or "").lower() == "fr" else "en"


# --- Mesure sur des offres annotées à la main -------------------------------------------------------
ANNOTATION_CSV = config.BASE_DIR / "data" / "processed" / "offres_a_annoter.csv"
SEP = "|"


def split_cell(value):
    """« Python | SQL » -> ['python', 'sql'] (minuscules, sans vides)."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    return [part.strip().lower() for part in str(value).split(SEP) if part.strip()]


def score_annotations(table):
    """Précision, rappel et F1 (somme sur toutes les offres).

    trouvees      = ce que le programme a extrait
    a_supprimer   = les erreurs que tu as repérées dans « trouvees »
    a_ajouter     = les compétences demandées par l'offre que le programme a ratées
    Bien trouvées = trouvees - a_supprimer ; vérité = bien trouvées + a_ajouter.
    """
    found = good = truth = 0
    removed_counts, added_counts, unknown = defaultdict(int), defaultdict(int), []
    for row in table.itertuples():
        f, r, a = split_cell(row.trouvees), split_cell(row.a_supprimer), split_cell(row.a_ajouter)
        unknown += [(row.offer_id, x) for x in r if x not in f]
        kept = [x for x in f if x not in r]
        found += len(f)
        good += len(kept)
        truth += len(kept) + len(a)
        for x in r:
            removed_counts[x] += 1
        for x in a:
            added_counts[x] += 1
    precision = good / found if found else 0.0
    recall = good / truth if truth else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"offres": len(table), "trouvees": found, "bonnes": good, "verite": truth,
            "precision": precision, "rappel": recall, "f1": f1,
            "erreurs_frequentes": sorted(removed_counts.items(), key=lambda kv: -kv[1]),
            "oublis_frequents": sorted(added_counts.items(), key=lambda kv: -kv[1]),
            "a_supprimer_introuvables": unknown}


# Alias écartés après la première mesure (les erreurs les plus fréquentes, voir resources/alias_rules.csv).
EXCLUDED_AFTER_REVIEW = {"securities", "logging", "company policies", "economics", "electronics", "crafting", "golf",
                         "ecosystems", "hybrid model", "orthodontics", "life sciences", "personal development", "ethics"}
REPORT_CSV = config.BASE_DIR / "reports" / "extraction.csv"


def score_without(table, excluded):
    """Même mesure, comme si les alias `excluded` n'existaient pas (ils disparaissent des compétences trouvées)."""
    original, table = table, table.copy()
    table["trouvees"] = [f" {SEP} ".join(x for x in str(v).split(SEP) if x.strip() and x.strip().lower() not in excluded)
                         for v in table["trouvees"]]
    result = score_annotations(table)
    # une bonne compétence exclue par erreur reste « demandée par l'offre » : elle compte parmi les oublis
    lost = score_annotations(original)["bonnes"] - result["bonnes"]
    result["verite"] += lost
    result["rappel"] = result["bonnes"] / result["verite"] if result["verite"] else 0.0
    p, r = result["precision"], result["rappel"]
    result["f1"] = 2 * p * r / (p + r) if p + r else 0.0
    return result


def extraction_report(table, fallback=None):
    """Tableau de qualité : une ligne par variante. `fallback` = résultat de la mesure du repli (dict) ou None."""
    rows = []
    for name, result, note in [
        ("dictionnaire seul (première version)", score_annotations(table), "mesure sur les offres annotées, avant correction des alias"),
        ("dictionnaire + exclusions", score_without(table, EXCLUDED_AFTER_REVIEW),
         "13 alias exclus d'après les erreurs de ce même jeu : valeur optimiste, à confirmer sur des offres neuves"),
    ]:
        rows.append({"variante": name, "offres": result["offres"], "trouvees": result["trouvees"], "bonnes": result["bonnes"],
                     "verite": result["verite"], "precision": round(result["precision"], 3), "rappel": round(result["rappel"], 3),
                     "f1": round(result["f1"], 3), "remarque": note})
    if fallback:
        rows.append({"variante": "dictionnaire + repli embeddings (non activé)", "offres": "", "trouvees": fallback["gardees"],
                     "bonnes": fallback["bonnes"], "verite": "", "precision": round(fallback["precision"], 3), "rappel": "", "f1": "",
                     "remarque": f"meilleure règle seuil {fallback['seuil']}, écart {fallback['ecart']} : précision {fallback['precision']:.0%} "
                                 f"sur {fallback['gardees']} propositions (< 80 % et échantillon trop petit)"})
    return pd.DataFrame(rows)


# --- Commandes ------------------------------------------------------------------------------------
def cmd_preview(args):
    """Commande `preview` : montre ce qui est extrait sur quelques offres tirées au hasard, sans rien écrire."""
    from src.db import get_engine
    engine = get_engine()
    indexes, nlps, labels = load_indexes(), load_models(), skill_labels(engine)
    offers = read_offers(engine, args.n, only_pending=False, random_seed=args.seed)
    counts = []
    for offer in offers:
        lang = pick_language(offer)
        found = extract_offer(offer["description"], indexes[lang], nlps[lang])
        counts.append(len(found))
        print("=" * 90)
        print(f"Offre {offer['id']} ({lang}) : {offer['description'][:350].strip()!r}...")
        for skill_id, importance in found.items():
            print(f"   [{importance:9s}] {labels.get(skill_id, skill_id)}")
        if not found:
            print("   (aucune compétence trouvée)")
    print("=" * 90)
    print(f"{len(offers)} offres : {sum(counts) / max(1, len(counts)):.1f} compétences en moyenne, "
          f"{sum(1 for c in counts if c == 0)} offres sans aucune")


def cmd_run(args):
    """Commande `run` : extrait les compétences des offres en attente (ou de toutes avec `--all`) et les écrit dans offer_skills."""
    from src.db import get_engine
    engine = get_engine()
    indexes, nlps = load_indexes(), load_models()
    offers = read_offers(engine, args.limit, only_pending=not args.all)
    print(f"{len(offers)} offres à traiter" + (" (toutes, même déjà extraites)" if args.all else ""))
    start, results = time.time(), []
    for i, offer in enumerate(offers, 1):
        lang = pick_language(offer)
        results.append((offer, extract_offer(offer["description"], indexes[lang], nlps[lang])))
        if i % 500 == 0:
            print(f"  {i} offres ({time.time() - start:.0f} s)")
    total = sum(len(r[1]) for r in results)
    print(f"Compétences trouvées : {total} ({total / max(1, len(results)):.1f} par offre), "
          f"offres sans aucune : {sum(1 for r in results if not r[1])}")
    if args.dry_run:
        print("Essai à blanc : rien n'est écrit dans la base.")
        return
    write_extraction(engine, results)
    print(f"Écrit dans offer_skills en {time.time() - start:.0f} s.")


def cmd_annotate(args):
    """Commande `annotate` : écrit un fichier de vérification à remplir à la main (refuse d'écraser un fichier existant sans `--force`)."""
    from src.db import get_engine
    engine = get_engine()
    if ANNOTATION_CSV.exists() and not args.force:
        raise SystemExit(f"{ANNOTATION_CSV} existe déjà (tes annotations !). Ajoute --force pour l'écraser.")
    indexes, nlps, labels = load_indexes(), load_models(), skill_labels(engine)
    rows = []
    for offer in read_offers(engine, args.n, only_pending=False, random_seed=args.seed):
        lang = pick_language(offer)
        found = extract_offer(offer["description"], indexes[lang], nlps[lang])
        rows.append({"offer_id": offer["id"], "lang": lang, "texte": offer["description"],
                     "trouvees": f" {SEP} ".join(str(labels.get(s, s)) for s in found),
                     "a_supprimer": "", "a_ajouter": ""})
    ANNOTATION_CSV.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(ANNOTATION_CSV, index=False, encoding="utf-8-sig")
    print(f"{len(rows)} offres écrites dans {ANNOTATION_CSV}")


def cmd_evaluate(args):
    """Commande `evaluate` : après vérification manuelle, calcule précision, rappel et F1 de l'extraction et liste les erreurs les plus fréquentes."""
    table = pd.read_csv(ANNOTATION_CSV, keep_default_na=False)
    result = score_annotations(table)
    print(f"{result['offres']} offres : {result['trouvees']} compétences trouvées, {result['bonnes']} bonnes, "
          f"{result['verite']} demandées au total")
    print(f"Précision {result['precision']:.1%} | Rappel {result['rappel']:.1%} | F1 {result['f1']:.1%}")
    print("\nErreurs les plus fréquentes (à ajouter dans alias_rules.csv) :")
    for label, n in result["erreurs_frequentes"][:20]:
        print(f"  {n:3d} x {label}")
    print("\nOublis les plus fréquents (alias à créer) :")
    for label, n in result["oublis_frequents"][:20]:
        print(f"  {n:3d} x {label}")
    if result["a_supprimer_introuvables"]:
        print("\nAttention, ces « a_supprimer » ne correspondent à aucune compétence trouvée (faute de frappe ?) :")
        for offer_id, label in result["a_supprimer_introuvables"][:20]:
            print(f"  offre {offer_id} : {label}")


def cmd_report(args):
    """Commande `report` : écrit reports/extraction.csv (précision, rappel et F1 par variante d'extraction, avec le repli par embeddings si sa vérification existe)."""
    table = pd.read_csv(ANNOTATION_CSV, keep_default_na=False)
    fallback = None
    review = ANNOTATION_CSV.parent / "fallback_review.csv"
    if review.exists():
        from src.skill_fallback import best_rule, evaluate_rules
        rev = pd.read_csv(review, keep_default_na=False)
        rev["ok"] = pd.to_numeric(rev["ok"], errors="coerce")
        rules = evaluate_rules(rev)
        best = rules[rules["verifiees"] >= 10].sort_values(["precision", "verifiees"], ascending=False).iloc[0]
        fallback = {"seuil": best["seuil"], "ecart": best["ecart"], "gardees": int(best["verifiees"]),
                    "bonnes": int(best["bonnes"]), "precision": float(best["precision"])}
    report = extraction_report(table, fallback)
    REPORT_CSV.parent.mkdir(exist_ok=True)
    report.to_csv(REPORT_CSV, index=False, encoding="utf-8-sig")
    print(report.drop(columns="remarque").to_string(index=False))
    print(f"\nÉcrit dans {REPORT_CSV}")


def main(argv=None):
    """Point d'entrée des commandes `preview`, `run`, `annotate`, `evaluate` et `report`.
    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`).
    """
    p = argparse.ArgumentParser(description="Extraction des compétences des offres")
    sub = p.add_subparsers(dest="command", required=True)
    v = sub.add_parser("preview", help="montre l'extraction sur quelques offres tirées au hasard")
    v.add_argument("--n", type=int, default=10)
    v.add_argument("--seed", type=int, default=config.SEED)
    v.set_defaults(func=cmd_preview)
    r = sub.add_parser("run", help="traite les offres avec needs_extraction = 1")
    r.add_argument("--limit", type=int, default=None)
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--all", action="store_true", help="retraite aussi les offres déjà extraites (après avoir changé le dictionnaire)")
    r.set_defaults(func=cmd_run)
    a = sub.add_parser("annotate", help="écrit le fichier de 100 offres à annoter")
    a.add_argument("--n", type=int, default=100)
    a.add_argument("--seed", type=int, default=2026)
    a.add_argument("--force", action="store_true")
    a.set_defaults(func=cmd_annotate)
    e = sub.add_parser("evaluate", help="calcule précision, rappel et F1 sur le fichier annoté")
    e.set_defaults(func=cmd_evaluate)
    rp = sub.add_parser("report", help="écrit reports/extraction.csv (précision, rappel, F1 par variante)")
    rp.set_defaults(func=cmd_report)
    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
