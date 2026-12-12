"""A10 : de la note S1 à la liste finale montrée à l'étudiant, puis écriture dans la table `recommendations`.

Pourquoi ce fichier existe
--------------------------
S1 (src/features.py) donne une note à chaque offre. Mais « les 10 meilleures notes » ne font pas une bonne liste :
on y trouve la même annonce dix fois. Ce fichier ajoute, dans l'ordre :

  1. la déduplication : deux offres presque identiques ne sont pas proposées ensemble ;
  2. les règles métier : pas d'offre déjà vue ou candidatée, au plus 2 offres par entreprise, note minimale ;
  3. le MMR : on construit la liste une offre à la fois, en pénalisant ce qui ressemble à ce qui est déjà choisi ;
  4. les explications : pourquoi cette offre (critères qui ont le plus pesé, compétences communes et manquantes) ;
  5. l'écriture dans la base : table `recommendations`, lue ensuite par le site (Douae).

Commandes (depuis le dossier recsys/) :
    python -m src.recommend show 12            # liste du profil 12 (ou P01 : profil d'évaluation), sans rien écrire
    python -m src.recommend run --profile 12   # calcule et écrit dans la base pour un profil
    python -m src.recommend run --all          # idem pour tous les profils
    python -m src.recommend dedup-report       # combien d'offres sont des copies (ne modifie rien)
    python -m src.recommend fill-demo          # remplit compétences et métiers des profils de démo (Alice, Brahim, Céline)
"""
import argparse
import json
import re
import unicodedata
from datetime import date

import numpy as np

import config
from src import features as ft
from src.confidence import confidence_for
from src import retrieve as rt

ENGINE_VERSION = "s1-mmr-v1"     # écrit dans recommendations.engine_version : permet de savoir quelle version a calculé la ligne
LIST_SIZE = 10                   # nombre d'offres montrées
POOL_SIZE = 80                   # le MMR choisit parmi les 80 meilleures notes S1 (inutile d'aller plus loin)
LAMBDA = 0.7                     # 1 = que la note ; 0 = que la variété. 0,7 : surtout la note, un peu de variété
DUP_COSINE = 0.99                # deux offres de même titre dont les embeddings dépassent ce cosinus = copies (retirées de la liste)
MAX_PER_COMPANY = 2              # au plus 2 offres d'une même entreprise dans une liste
MIN_SCORE = 0.25                 # sous cette note S1 on ne propose rien : mieux vaut une liste courte qu'une mauvaise offre
COMPANY_COLUMNS = ("company_name", "company", "employer_name", "company_id")   # noms possibles de la colonne entreprise
INTERACTION_TABLES = ("applications", "offer_views", "offer_interactions")      # tables possibles « déjà vu / candidaté »


# --- 1. Déduplication ----------------------------------------------------------------------------------------------------
GENDER_RE = re.compile(r"\(?\b(?:h\s*/\s*f|f\s*/\s*h|m\s*/\s*f(?:\s*/\s*[dx])?|m\s*/\s*w(?:\s*/\s*d)?)\b\)?")


def normalise_title(title):
    """« Software  Developer (H/F) » -> « software developer h f » : sans accents, sans ponctuation, en minuscules."""
    text = unicodedata.normalize("NFKD", str(title or "")).encode("ascii", "ignore").decode().lower()
    text = GENDER_RE.sub(" ", text)                       # « (H/F) », « m/f/d »… ne changent pas le poste
    return " ".join(re.findall(r"[a-z0-9]+", text))


def similarity(corpus, row_a, rows_b):
    """Ressemblance (0 à 1) entre l'offre `row_a` et chacune des offres `rows_b`.

    Avec les embeddings : le cosinus. Sans embeddings (cas de test) : 1 si même titre normalisé, sinon 0.
    """
    rows_b = np.asarray(rows_b, dtype=int)
    if corpus.embeddings is not None:
        return np.clip(corpus.embeddings[rows_b] @ corpus.embeddings[row_a], 0.0, 1.0)
    base = normalise_title(corpus.titles[row_a])
    return np.array([1.0 if normalise_title(corpus.titles[r]) == base else 0.0 for r in rows_b], dtype=np.float32)


def is_duplicate(corpus, row_a, row_b, cos=DUP_COSINE):
    """Deux offres sont des copies si leur titre normalisé est le même ET si leur sens est quasi identique."""
    if normalise_title(corpus.titles[row_a]) != normalise_title(corpus.titles[row_b]):
        return False
    if corpus.embeddings is None:
        return True
    return float(similarity(corpus, row_a, [row_b])[0]) >= cos


def dedup_report(corpus, sample=None):
    """(nombre d'offres, nombre d'offres qui ont au moins une copie de même titre) : mesure du problème, ne change rien."""
    by_title = {}
    for row, title in enumerate(corpus.titles):
        by_title.setdefault(normalise_title(title), []).append(row)
    in_group = 0
    for rows in by_title.values():
        if len(rows) < 2:
            continue
        rows = rows[:sample] if sample else rows
        copy = np.zeros(len(rows), dtype=bool)
        for i, a in enumerate(rows):
            if copy[i]:
                continue
            for j in range(i + 1, len(rows)):
                if not copy[j] and is_duplicate(corpus, a, rows[j]):
                    copy[j] = True
        in_group += int(copy.sum())
    return len(corpus.titles), in_group


# --- 2 et 3. Règles métier + MMR (la sélection se fait en une seule boucle) --------------------------------------------
def similarity_matrix(corpus, rows):
    """(raw, stretched) : deux matrices n x n de ressemblance entre les offres `rows`.

    raw       : cosinus des embeddings (ou 1/0 « même titre » sans embeddings), sert à repérer les copies.
    stretched : raw étalé de 0 à 1 sur l'écart réellement observé dans cette liste (le plus différent = 0, identique = 1).
                Les cosinus e5 sont tassés (0,83-0,97) : sans étalement, des offres assez différentes paraîtraient presque identiques.
    """
    rows = np.asarray(rows, dtype=int)
    if corpus.embeddings is not None:
        e = corpus.embeddings[rows]
        raw = np.clip(e @ e.T, 0.0, 1.0)
    else:
        t = [normalise_title(corpus.titles[r]) for r in rows]
        raw = np.array([[1.0 if a == b else 0.0 for b in t] for a in t], dtype=np.float32)
    n = len(rows)
    if n < 2:
        return raw, raw
    lo = float(raw[~np.eye(n, dtype=bool)].min())
    stretched = np.clip((raw - lo) / (1.0 - lo), 0.0, 1.0) if lo < 1.0 - 1e-6 else raw
    return raw, stretched


def mmr_select(corpus, rows, scores, k=LIST_SIZE, lam=LAMBDA, companies=None, max_per_company=MAX_PER_COMPANY,
               min_score=MIN_SCORE, dup_cos=DUP_COSINE):
    """Choisit jusqu'à k offres, une à la fois.

    rows    : lignes du corpus des offres candidates
    scores  : note S1 de chacune (même ordre que rows)
    A chaque tour, parmi les offres encore permises, on prend celle qui maximise
        valeur = lam * note_relative - (1 - lam) * ressemblance_max_avec_les_offres_déjà_choisies
    où note_relative = note S1 / meilleure note (pour que lam pèse de la même façon sur toutes les listes).
    Sont retirées de la suite : les offres sous min_score, les COPIES d'une offre choisie (même titre, cosinus >= dup_cos),
    et les offres d'une entreprise qui a déjà max_per_company offres dans la liste. Les offres seulement « proches » ne
    sont pas retirées : le MMR les fait descendre. Retourne les positions (dans rows) choisies, dans l'ordre de la liste.
    """
    rows, scores = list(rows), np.asarray(scores, dtype=np.float32)
    if len(rows) == 0:
        return []
    raw, sim = similarity_matrix(corpus, rows)
    titles = [normalise_title(corpus.titles[r]) for r in rows]
    relative = scores / (float(scores.max()) or 1.0)
    chosen, per_company = [], {}
    alive = [i for i in range(len(rows)) if scores[i] >= min_score]
    while alive and len(chosen) < k:
        values = {i: lam * float(relative[i]) - (1.0 - lam) * (float(sim[i, chosen].max()) if chosen else 0.0) for i in alive}
        best_i = max(alive, key=lambda i: values[i])          # à valeur égale, la première (meilleure note S1) l'emporte
        chosen.append(best_i)
        company = companies[rows[best_i]] if companies is not None else None
        if company is not None:
            per_company[company] = per_company.get(company, 0) + 1
        full = company is not None and per_company.get(company, 0) >= max_per_company
        alive = [i for i in alive if i != best_i
                 and not (titles[i] == titles[best_i] and (corpus.embeddings is None or raw[best_i, i] >= dup_cos))
                 and not (full and companies[rows[i]] == company)]
    return chosen


# --- 4. Explications -------------------------------------------------------------------------------------------------------
def explanation(corpus, row, profile, feature_row, weights, labels=None, top=3, n_skills=5, baseline=None):
    """Dictionnaire JSON-compatible expliquant pourquoi l'offre est proposée.

    reasons        : les `top` critères qui ont le plus pesé (nom, part de la note, phrase)
    common_skills  : compétences demandées par l'offre que le profil a
    missing_skills : compétences demandées que le profil n'a pas (les plus rares d'abord : ce sont les plus « chères »)
    """
    labels = labels or {}
    picked = ft.explain(feature_row, weights, top, baseline)
    total = float(sum(c for _, c, _ in picked)) or 1.0       # part de chaque raison parmi les raisons montrées
    reasons = [{"feature": name, "share": round(c / total, 3), "text": text} for name, c, text in picked]
    offer_row = corpus.skill_matrix[row]
    cols, vals = offer_row.indices, offer_row.data
    mine = set(profile.get("skills", {}))
    common, missing = [], []
    for j, w in sorted(zip(cols, vals), key=lambda t: -t[1]):
        sid = corpus.skill_ids[j]
        (common if sid in mine else missing).append(str(labels.get(sid, sid)))
    summary = "Recommandée : " + "; ".join(r["text"] for r in reasons) if reasons else "Recommandée"
    if common:
        summary += f". Compétences communes : {', '.join(common[:n_skills])}"
    return {"summary": summary, "reasons": reasons, "common_skills": common[:n_skills], "missing_skills": missing[:n_skills]}


# --- Assemblage : une liste pour un profil ------------------------------------------------------------------------------
def recommend(corpus, profile, labels=None, k=LIST_SIZE, lam=LAMBDA, weights=None, today=None, excluded=None,
              companies=None, min_score=MIN_SCORE, max_per_company=MAX_PER_COMPANY, pool_size=POOL_SIZE):
    """Liste finale : [{"offer_id", "rank", "score", "explanation"}], du meilleur au moins bon.

    excluded  : ensemble d'offer_id à ne jamais proposer (déjà vues, candidatées, refusées)
    companies : tableau (une valeur par ligne du corpus) identifiant l'entreprise de chaque offre, ou None
    """
    weights = ft.load_weights() if weights is None else weights
    ctx = ft.make_context(corpus, profile, today)
    excluded = {int(x) for x in (excluded or ())}
    keep = [i for i, r in enumerate(ctx["cand_rows"]) if int(corpus.ids[r]) not in excluded]
    if not keep:
        return []
    rows = [ctx["cand_rows"][i] for i in keep]
    feats = ft.compute_features(corpus, profile, rows, ctx)
    scores = feats @ weights
    baseline = feats.mean(axis=0)          # niveau moyen de chaque critère parmi les candidates (pour expliquer ce qui distingue l'offre)
    order = np.argsort(-scores, kind="stable")[:pool_size]
    pool_rows = [rows[i] for i in order]
    chosen = mmr_select(corpus, pool_rows, scores[order], k=k, lam=lam, companies=companies,
                        max_per_company=max_per_company, min_score=min_score)
    out = []
    for rank, pos in enumerate(chosen, start=1):
        i = order[pos]
        out.append({"offer_id": int(corpus.ids[rows[i]]), "rank": rank, "score": float(scores[i]),
                    "confidence": confidence_for(float(scores[i])),      # None tant que `python -m src.confidence fit` n'a pas été lancé
                    "explanation": explanation(corpus, rows[i], profile, feats[i], weights, labels, baseline=baseline)})
    return out


def list_diversity(corpus, offer_ids):
    """Mesure pour A13 : 1 - ressemblance moyenne entre les offres de la liste (0 = toutes identiques, 1 = toutes différentes)."""
    rows = [corpus.row_of[o] for o in offer_ids]
    if len(rows) < 2:
        return 1.0
    sims = [float(similarity(corpus, a, [b])[0]) for i, a in enumerate(rows) for b in rows[i + 1:]]
    return 1.0 - float(np.mean(sims))


# --- 5. Base de données ------------------------------------------------------------------------------------------------
_COLUMN_CACHE = {}


def has_confidence_column(engine):
    """True si la table recommendations a la colonne `confidence` (migration 006). Évite de casser les tâches planifiées
    tant que la migration n'a pas été appliquée."""
    key = id(engine)
    if key not in _COLUMN_CACHE:
        from sqlalchemy import inspect
        _COLUMN_CACHE[key] = any(c["name"] == "confidence" for c in inspect(engine).get_columns("recommendations"))
    return _COLUMN_CACHE[key]


def write_recommendations(engine, profile_id, recs, version=ENGINE_VERSION):
    """Remplace TOUTES les lignes du profil par la nouvelle liste, en une seule transaction (tout ou rien)."""
    from sqlalchemy import text
    with_confidence = has_confidence_column(engine)
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM recommendations WHERE profile_id = :p"), {"p": profile_id})
        if recs:
            columns = "profile_id, offer_id, rank_pos, score, explanation, engine_version"
            values = ":p, :o, :r, :s, :e, :v"
            if with_confidence:
                columns += ", confidence"
                values += ", :c"
            conn.execute(text(f"INSERT INTO recommendations ({columns}) VALUES ({values})"),
                         [{"p": profile_id, "o": r["offer_id"], "r": r["rank"], "s": r["score"],
                           "e": json.dumps(r["explanation"], ensure_ascii=False), "v": version,
                           **({"c": r.get("confidence")} if with_confidence else {})} for r in recs])


def load_companies(corpus, engine):
    """Tableau (une valeur par ligne du corpus) avec l'entreprise de chaque offre, ou None si la base n'a pas cette colonne."""
    from sqlalchemy import inspect, text
    columns = {c["name"] for c in inspect(engine).get_columns("job_offers")}
    column = next((c for c in COMPANY_COLUMNS if c in columns), None)
    if column is None:
        return None
    with engine.connect() as conn:
        found = dict(conn.execute(text(f"SELECT id, {column} FROM job_offers WHERE status <> 'doublon'")).all())
    return np.array([found.get(int(o)) for o in corpus.ids], dtype=object)


EXCLUDING_EVENTS = ("rejet", "candidature")      # événements de feedback_events après lesquels on ne remontre plus l'offre


def load_feedback_excluded(engine, profile_id):
    """offer_id que la personne a rejetés ou déjà candidatés (table feedback_events du site). Table illisible : ensemble vide + message."""
    from sqlalchemy import text
    from sqlalchemy.exc import SQLAlchemyError
    try:
        with engine.connect() as conn:
            rows = conn.execute(text("SELECT DISTINCT offer_id FROM feedback_events WHERE profile_id = :p "
                                     "AND event_type IN ('rejet', 'candidature')"), {"p": profile_id})
            return {int(r[0]) for r in rows}
    except SQLAlchemyError as error:
        print(f"(table feedback_events ignorée : {str(error.__cause__ or error)[:90]})")
        return set()


def load_excluded(engine, profile_id):
    """offer_id déjà vus / candidatés / refusés par ce profil.

    Tables optionnelles : une table absente, ou que le compte de la base n'a pas le droit de lire, est ignorée (avec un message).
    """
    from sqlalchemy import inspect, text
    from sqlalchemy.exc import SQLAlchemyError
    inspector, out = inspect(engine), set()
    for table in INTERACTION_TABLES:
        try:
            if not inspector.has_table(table):
                continue
            names = {c["name"] for c in inspector.get_columns(table)}
            if {"profile_id", "offer_id"} <= names:
                with engine.connect() as conn:
                    out |= {int(r[0]) for r in conn.execute(text(f"SELECT offer_id FROM {table} WHERE profile_id = :p"),
                                                            {"p": profile_id})}
        except SQLAlchemyError as error:
            print(f"(table {table} ignorée : {str(error.__cause__ or error)[:90]})")
    return out | load_feedback_excluded(engine, profile_id)


# --- Commandes ----------------------------------------------------------------------------------------------------------------
def _setup():
    from src import embeddings as em
    from src import extract_skills as ex
    from src.db import get_engine
    engine = get_engine()
    corpus, model = rt.load_corpus(engine), em.load_model()
    return engine, corpus, model, ex.skill_labels(engine), load_companies(corpus, engine)


def _eval_profile(engine, model, name):
    """Un des 50 profils d'évaluation (P01...P50), construit comme dans `python -m src.features demo`."""
    from src import eval_set as ev
    from src import extract_skills as ex
    row = ev.read_profiles().set_index("profile_id", drop=False).loc[name]
    return ev.build_profile(row, ex.load_indexes(), ex.load_models(), ex.skill_labels(engine), model)


def _profile_for(engine, model, profile_id):
    """(profil sous forme de dictionnaire, identifiant en base ou None pour un profil d'essai P01...P50)."""
    if isinstance(profile_id, str) and profile_id.upper().startswith("P"):
        return _eval_profile(engine, model, profile_id.upper()), None
    from sqlalchemy import text
    from sqlalchemy.exc import NoResultFound
    try:
        return rt.load_profile(engine, int(profile_id), model), int(profile_id)
    except NoResultFound:
        with engine.connect() as conn:
            ids = [r[0] for r in conn.execute(text("SELECT id FROM candidate_profiles ORDER BY id LIMIT 20"))]
        raise SystemExit(f"Le profil {profile_id} n'existe pas dans candidate_profiles. Identifiants existants : "
                         f"{ids or 'aucun (table vide)'}. Pour tester, utilise un profil d'évaluation : P01 ... P50.")


def _recommend_for(engine, corpus, model, labels, companies, profile_id, args, loaded=None):
    profile, db_id = loaded or _profile_for(engine, model, profile_id)
    return recommend(corpus, profile, labels=labels, k=args.k, lam=args.lam, companies=companies,
                     excluded=load_excluded(engine, db_id) if db_id is not None else set(), today=date.today())


def describe_profile(corpus, profile):
    """Ce que le moteur « voit » du profil : si un champ est vide, les critères qui en dépendent valent 0 pour toutes les offres."""
    n_candidates = len(ft.make_context(corpus, profile, date.today())["cand_rows"])
    return (f"profil vu par le moteur : métiers visés={profile.get('occupation_labels')} | compétences={len(profile.get('skills', {}))} "
            f"{profile.get('skill_labels', [])[:6]} | contrats={profile.get('contract_prefs')} | pays={profile.get('country')} | "
            f"niveau={profile.get('level_num')} | télétravail={profile.get('remote_pref')} | langues={profile.get('languages')}\n"
            f"offres candidates après les filtres : {n_candidates}")


def cmd_show(args):
    """Commande `show` : affiche la liste d'un profil (base ou profil d'évaluation P01...P50) avec sa diversité, sans rien écrire dans la base."""
    engine, corpus, model, labels, companies = _setup()
    if companies is None:
        print("(la table job_offers n'a pas de colonne entreprise : la règle « 2 offres par entreprise » n'est pas appliquée)")
    loaded = _profile_for(engine, model, args.profile)
    print(describe_profile(corpus, loaded[0]))
    recs = _recommend_for(engine, corpus, model, labels, companies, args.profile, args, loaded)
    for r in recs:
        print(f"{r['rank']:2d}  {r['score']:.3f}  {corpus.titles[corpus.row_of[r['offer_id']]][:50]:50s}  {r['explanation']['summary'][:110]}")
    print(f"diversité de la liste : {list_diversity(corpus, [r['offer_id'] for r in recs]):.2f}  (offres : {len(recs)})")
    # repères pour savoir si ce chiffre est bon : mêmes mesures sans MMR (lam = 1) et sur des offres tirées au hasard
    args.lam = 1.0
    plain = _recommend_for(engine, corpus, model, labels, companies, args.profile, args, loaded)
    rng = np.random.default_rng(config.SEED)
    random_ids = [int(corpus.ids[i]) for i in rng.choice(len(corpus.ids), size=args.k, replace=False)]
    print(f"repères : sans MMR (lam=1) {list_diversity(corpus, [r['offer_id'] for r in plain]):.2f}   |   "
          f"{args.k} offres au hasard {list_diversity(corpus, random_ids):.2f}")
    kept = sum(1 for a, b in zip(recs, plain) if a["offer_id"] == b["offer_id"])
    print(f"offres communes aux deux listes : {len(set(r['offer_id'] for r in recs) & set(r['offer_id'] for r in plain))} sur {args.k}")


def cmd_run(args):
    """Commande `run` : calcule la liste d'un profil (`--profile`) ou de tous (`--all`) et l'écrit dans `recommendations`, une transaction par profil."""
    from sqlalchemy import text
    engine, corpus, model, labels, companies = _setup()
    if args.all:
        with engine.connect() as conn:
            ids = [r[0] for r in conn.execute(text("SELECT id FROM candidate_profiles ORDER BY id"))]
    else:
        ids = [args.profile]
    for pid in ids:
        recs = _recommend_for(engine, corpus, model, labels, companies, pid, args)
        write_recommendations(engine, pid, recs)
        print(f"profil {pid} : {len(recs)} recommandations écrites ({ENGINE_VERSION})")


# --- Profils de démonstration : compétences et métiers manquants dans la base -----------------------------------------------
# Texte décrivant chaque profil de démo (hypothèse de A : à adapter si Douae avait d'autres profils en tête).
DEMO_PERSONAS = {
    "alice": {"targets": ["data scientist", "artificial intelligence specialist"],
              "summary": "Student looking for a data science internship. Python, machine learning, natural language processing, "
                         "pandas, scikit-learn, PyTorch, SQL, Git."},
    "brahim": {"targets": ["web developer", "software developer"],
               "summary": "Student looking for a web development internship. Python, Django, Flask, REST API, JavaScript, React, "
                          "PostgreSQL, Docker, Git."},
    "celine": {"targets": ["devops engineer", "cloud engineer"],
               "summary": "Student looking for a cloud and DevOps internship. Docker, Kubernetes, AWS, CI/CD, Linux, Terraform, "
                          "Python, Git."},
}


def write_profile_features(engine, profile_id, skill_ids, occupation_ids, level=3):
    """Remplace les compétences et les métiers visés d'un profil (tables profile_skills et profile_occupations)."""
    from sqlalchemy import text
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM profile_skills WHERE profile_id = :p"), {"p": profile_id})
        conn.execute(text("DELETE FROM profile_occupations WHERE profile_id = :p"), {"p": profile_id})
        if skill_ids:
            conn.execute(text("INSERT INTO profile_skills (profile_id, skill_id, level) VALUES (:p, :s, :l)"),
                         [{"p": profile_id, "s": int(s), "l": level} for s in skill_ids])
        if occupation_ids:
            conn.execute(text("INSERT INTO profile_occupations (profile_id, occupation_id, rank_pos) VALUES (:p, :o, :r)"),
                         [{"p": profile_id, "o": int(o), "r": r} for r, o in enumerate(occupation_ids, start=1)])


def find_occupation_ids(engine, targets):
    """Pour chaque métier visé, identifiant ESCO du premier libellé qui correspond (exact, sinon « commence par »)."""
    from sqlalchemy import text
    found, missing = [], []
    with engine.connect() as conn:
        for target in targets:
            row = conn.execute(text("SELECT id FROM occupations_ref WHERE LOWER(label_en) = :t LIMIT 1"), {"t": target.lower()}).first() \
                or conn.execute(text("SELECT id FROM occupations_ref WHERE LOWER(label_en) LIKE :t ORDER BY LENGTH(label_en) LIMIT 1"),
                                {"t": target.lower() + "%"}).first()
            (found if row else missing).append(row[0] if row else target)
    return found, missing


def cmd_fill_demo(args):
    """Commande `fill-demo` : remplit compétences et métiers des profils de démonstration (Alice, Brahim, Céline). Utilise `DATABASE_URL` (compte du site) s'il est défini, sinon le compte du moteur."""
    from sqlalchemy import text
    from sqlalchemy.exc import SQLAlchemyError
    from src import extract_skills as ex
    import os

    from src.db import get_engine
    if os.environ.get("DATABASE_URL"):      # compte du site (app_site) : c'est lui qui a le droit d'écrire les profils
        from sqlalchemy import create_engine
        engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
        print("(connexion via DATABASE_URL, compte du site)")
    else:
        engine = get_engine()
    indexes, nlps, labels = ex.load_indexes(), ex.load_models(), ex.skill_labels(engine)
    with engine.connect() as conn:
        profiles = conn.execute(text("SELECT id, full_name FROM candidate_profiles ORDER BY id")).all()
    for pid, name in profiles:
        persona = next((v for k, v in DEMO_PERSONAS.items() if k in str(name).lower().replace("é", "e")), None)
        if persona is None:
            continue
        skills = ex.extract_offer(persona["summary"], indexes["en"], nlps["en"])
        occupations, missing = find_occupation_ids(engine, persona["targets"])
        print(f"profil {pid} ({name}) : {len(skills)} compétences {[labels.get(s, s) for s in list(skills)[:8]]}, "
              f"{len(occupations)} métiers" + (f" (introuvables dans occupations_ref : {missing})" if missing else ""))
        try:
            write_profile_features(engine, pid, list(skills), occupations)
        except SQLAlchemyError as error:
            raise SystemExit(f"Écriture refusée : {str(error.__cause__ or error)[:200]}\n"
                             "Si c'est un problème de droits, lance cette commande avec un compte qui peut écrire dans "
                             "profile_skills et profile_occupations (par exemple root, ou demande le GRANT INSERT, DELETE à Douae).")


def cmd_dedup(args):
    """Commande `dedup-report` : compte les offres qui ont au moins une copie (même titre, cosinus d'embeddings très élevé). Ne modifie rien."""
    engine, corpus, _, _, _ = _setup()
    n, copies = dedup_report(corpus, sample=args.sample)
    print(f"{copies} offres sur {n} ont au moins une copie (même titre, cosinus >= {DUP_COSINE}) parmi {args.sample or 'toutes'} offres par titre")


def main(argv=None):
    """Point d'entrée des commandes `show`, `run`, `fill-demo` et `dedup-report`.
    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`).
    """
    p = argparse.ArgumentParser(description="A10 : déduplication, MMR, règles métier, explications, écriture")
    sub = p.add_subparsers(dest="command", required=True)
    for name, func in (("show", cmd_show), ("run", cmd_run)):
        s = sub.add_parser(name)
        if name == "show":
            s.add_argument("profile", help="identifiant de candidate_profiles (ex. 12) ou profil d'évaluation (ex. P01)")
        else:
            s.add_argument("--profile", type=int)
            s.add_argument("--all", action="store_true")
        s.add_argument("--k", type=int, default=LIST_SIZE)
        s.add_argument("--lam", type=float, default=LAMBDA)
        s.set_defaults(func=func)
    sub.add_parser("fill-demo", help="remplit compétences et métiers des profils de démo (Alice, Brahim, Céline)").set_defaults(func=cmd_fill_demo)
    d = sub.add_parser("dedup-report")
    d.add_argument("--sample", type=int, default=300, help="au plus N offres comparées par titre (rapide)")
    d.set_defaults(func=cmd_dedup)
    args = p.parse_args(argv)
    if args.command == "run" and not (args.all or args.profile):
        p.error("donne --profile ID ou --all")
    args.func(args)


if __name__ == "__main__":
    main()
