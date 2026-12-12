"""Étage 1 : trouver vite des offres candidates, et systèmes de base B0 à B3 (plan A7).

En simple : on a 48 000 offres et un profil. Avant de bien les classer (étage 2, A9), on veut trouver
en moins d'une seconde ~200 offres plausibles. Pour cela :
  1. FILTRES DURS : on écarte ce qui est impossible (offre non publiée ou expirée, contrat non souhaité,
     langue non parlée, mauvais pays sauf télétravail) ;
  2. QUATRE MOTEURS, chacun avec sa façon de comparer :
        B0  mots-clés exacts (les mots du profil écrits tels quels dans l'offre)
        B1  BM25 (recherche de texte classique : les mots rares comptent plus)
        B2  compétences (produit offres x profil, avec les poids IDF w(s) de A6)
        B3  embeddings (le SENS du texte, produit scalaire des vecteurs normalisés = cosinus)
  3. FUSION RRF (k = 60) des trois moteurs BM25, compétences et embeddings : on garde 200 offres.

Un « profil » est ici un simple dictionnaire (voir load_profile) : ainsi tout se teste sans base de données.

    python -m src.retrieve latency --profiles 100     # mesure le temps de chaque moteur -> reports/latency.csv
    python -m src.retrieve demo "web developer"       # montre les 5 meilleurs résultats de chaque moteur pour une requête libre
"""
import argparse
import pickle
import re
import time
from dataclasses import dataclass, field
from datetime import date

import numpy as np

import config
from src.aliases import strip_accents

MODELS_DIR = config.BASE_DIR / "models"
RRF_K = 60
TOP_PER_ENGINE = 300
KEEP = 200
BM25_K1, BM25_B = 1.5, 0.75
TEXT_CHARS = 3000
STOPWORDS = set("""the and of to in a an for with on at or is are be as by from this that you your we our will have has it its
into their they not but all can more other who what which also may must new within across about
les des du de la le et en un une pour avec dans sur au aux ou est sont que qui nous vous votre notre ce cette ces par plus
son sa ses leur leurs ont pas ne se sera etre avoir""".split())


def tokenize(text):
    """Mêmes étapes en français et en anglais : minuscules, sans accents, mots d'au moins 2 lettres, sans mots vides."""
    words = re.findall(r"[a-z0-9+#]+", strip_accents((text or "").lower()))
    return [w for w in words if len(w) > 1 and w not in STOPWORDS]


# --- BM25 (écrit à la main avec scipy : plus rapide que rank-bm25 et aucune installation en plus) --------------
class Bm25:
    """BM25 : score(d, q) = somme sur les mots m de q de  idf(m) * tf * (k1+1) / (tf + k1 * (1 - b + b * |d| / moyenne))."""

    def __init__(self, docs_tokens):
        from scipy import sparse
        vocab, rows, cols, vals = {}, [], [], []
        lengths = np.zeros(len(docs_tokens), dtype=np.float32)
        for i, tokens in enumerate(docs_tokens):
            lengths[i] = len(tokens)
            counts = {}
            for t in tokens:
                counts[t] = counts.get(t, 0) + 1
            for t, c in counts.items():
                rows.append(i); cols.append(vocab.setdefault(t, len(vocab))); vals.append(c)
        tf = sparse.csr_matrix((vals, (rows, cols)), shape=(len(docs_tokens), len(vocab)), dtype=np.float32)
        n = tf.shape[0]
        df = np.bincount(tf.indices, minlength=len(vocab)).astype(np.float32)
        idf = np.log(1 + (n - df + 0.5) / (df + 0.5))
        avg = max(float(lengths.mean()), 1.0)
        tf = tf.tocoo()
        denom = tf.data + BM25_K1 * (1 - BM25_B + BM25_B * lengths[tf.row] / avg)
        weights = idf[tf.col] * tf.data * (BM25_K1 + 1) / denom
        self.matrix = sparse.csc_matrix((weights.astype(np.float32), (tf.row, tf.col)), shape=tf.shape)
        self.vocab = vocab

    def scores(self, query_tokens):
        """Note BM25 de chaque offre pour une requête.

            Args:
                query_tokens: mots de la requête (déjà découpés et normalisés).

            Returns:
                Un tableau avec une note par offre (des zéros si aucun mot n'est connu).
        """
        cols = [self.vocab[t] for t in set(query_tokens) if t in self.vocab]
        if not cols:
            return np.zeros(self.matrix.shape[0], dtype=np.float32)
        return np.asarray(self.matrix[:, cols].sum(axis=1)).ravel()


# --- Le corpus : tout ce qu'il faut en mémoire pour répondre vite ----------------------------------------------
@dataclass
class Corpus:
    """Tout ce qu'il faut garder en mémoire pour répondre vite : offres (identifiants, titres, textes, contrat, pays, langue, statut), matrice offres x compétences, index BM25 et embeddings. Les lignes de toutes les matrices suivent l'ordre de `ids`."""
    ids: np.ndarray                      # identifiants des offres (ordre = lignes de toutes les matrices)
    titles: list
    texts: list                          # titre + description en minuscules (pour B0)
    contract: np.ndarray
    remote: np.ndarray
    country: np.ndarray                  # en minuscules, '' si inconnu
    lang: np.ndarray
    status: np.ndarray
    deadline: list                       # date ou None
    skill_matrix: object                 # scipy.sparse CSR, offres x compétences, valeurs = w(s)
    skill_ids: list
    skill_weights: dict
    embeddings: object = None            # np.ndarray (n, 384) normalisée, ou None
    source: object = None                # np.ndarray des sources ('plateforme' = offre d'une entreprise du site), ou None
    required_matrix: object = None       # comme skill_matrix mais seulement les compétences « requise » (A9), ou None
    bm25: object = field(default=None)

    def __post_init__(self):
        self.row_of = {int(o): i for i, o in enumerate(self.ids)}
        self.col_of = {s: j for j, s in enumerate(self.skill_ids)}
        if self.bm25 is None:
            self.bm25 = Bm25([tokenize(t) for t in self.texts])


COUNTRY_NAMES = {   # noms de pays écrits autrement que dans les offres (anglais, en minuscules) -> nom utilisé dans les offres
    "maroc": "morocco", "ma": "morocco", "etats-unis": "united states", "états-unis": "united states", "usa": "united states",
    "us": "united states", "pays-bas": "netherlands", "royaume-uni": "united kingdom", "uk": "united kingdom",
    "allemagne": "germany", "espagne": "spain", "italie": "italy", "tunisie": "tunisia", "algerie": "algeria", "algérie": "algeria",
    "belgique": "belgium", "suisse": "switzerland", "senegal": "senegal", "sénégal": "senegal", "irlande": "ireland",
}


def normalise_country(value):
    """« Maroc », « MAROC » ou « Morocco » -> « morocco » ; '' si inconnu."""
    name = (value or "").strip().lower()
    return COUNTRY_NAMES.get(name, name)


def deadline_ok(corpus, today):
    """Échéance non dépassée. Les offres IMPORTÉES (Kaggle...) sont un instantané du passé : leur échéance est
    toujours dépassée, on ne la regarde donc que pour les offres de la plateforme."""
    imported = (corpus.source != "plateforme") if corpus.source is not None else np.zeros(len(corpus.ids), dtype=bool)
    return np.array([d is None or d >= today for d in corpus.deadline]) | imported


# --- 1. Filtres durs --------------------------------------------------------------------------------------------
def hard_filter(corpus, profile, today=None, statuses=("publiee",)):
    """Tableau de booléens : True = l'offre n'est pas écartée d'office pour ce profil."""
    today = today or date.today()
    mask = np.isin(corpus.status, list(statuses))
    mask &= deadline_ok(corpus, today)
    contracts = profile.get("contract_prefs")
    if contracts:                                    # une offre sans contrat connu n'est pas écartée
        mask &= np.isin(corpus.contract, list(contracts) + [""])
    languages = profile.get("languages")
    if languages:                                    # offre écrite dans une langue que le profil ne parle pas
        mask &= np.isin(corpus.lang, list(languages) + [""])
    country = normalise_country(profile.get("country"))
    if country:                                      # autre pays : accepté seulement si l'offre est en télétravail
        mask &= (corpus.country == country) | (corpus.remote == "oui") | (corpus.country == "")
    return mask


def filter_report(corpus, profile, today=None, statuses=("publiee",)):
    """Combien d'offres restent après chaque filtre ? (pour comprendre pourquoi une liste est vide)"""
    today = today or date.today()
    mask = np.ones(len(corpus.ids), dtype=bool)
    steps = [("offres au départ", int(mask.sum()))]
    checks = [("statut publiée", np.isin(corpus.status, list(statuses))),
              ("échéance non dépassée", deadline_ok(corpus, today))]
    if profile.get("contract_prefs"):
        checks.append(("contrat souhaité", np.isin(corpus.contract, list(profile["contract_prefs"]) + [""])))
    if profile.get("languages"):
        checks.append(("langue parlée", np.isin(corpus.lang, list(profile["languages"]) + [""])))
    if (profile.get("country") or "").strip():
        c = normalise_country(profile["country"])
        checks.append(("pays ou télétravail", (corpus.country == c) | (corpus.remote == "oui") | (corpus.country == "")))
    for name, ok in checks:
        mask &= ok
        steps.append((name, int(mask.sum())))
    return steps


# --- 2. Les moteurs ---------------------------------------------------------------------------------------------
def query_text(profile):
    """Texte de recherche d'un profil : ses métiers visés, ses compétences et les titres de ses expériences.

    Args:
        profile: dictionnaire de profil (voir `load_profile`).
    """
    return " ".join(profile.get("occupation_labels", []) + profile.get("skill_labels", []) + profile.get("experience_titles", []))


def scores_b0(corpus, profile):
    """Mots-clés exacts : nombre de mots-clés du profil (métiers visés, compétences) écrits tels quels dans l'offre."""
    keywords = {k.strip().lower() for k in profile.get("occupation_labels", []) + profile.get("skill_labels", []) if k.strip()}
    return np.array([sum(1 for k in keywords if k in text) for text in corpus.texts], dtype=np.float32)


def scores_b1(corpus, profile):
    """Système B1 : note BM25 (recherche de texte) de chaque offre pour ce profil.

    Args:
        corpus: le corpus en mémoire.
        profile: dictionnaire de profil.

    Returns:
        Un tableau avec une note par offre, dans l'ordre du corpus.
    """
    return corpus.bm25.scores(tokenize(query_text(profile)))


def scores_b2(corpus, profile):
    """Système B2 : somme, pour chaque offre, des poids IDF des compétences qu'elle demande et que le profil a.

    Args:
        corpus: le corpus en mémoire.
        profile: dictionnaire de profil.

    Returns:
        Un tableau avec une note par offre (des zéros si le profil n'a aucune compétence connue).
    """
    from scipy import sparse
    rows = [corpus.col_of[s] for s in profile.get("skills", {}) if s in corpus.col_of]
    if not rows:
        return np.zeros(len(corpus.ids), dtype=np.float32)
    vec = sparse.csr_matrix((np.array([corpus.skill_weights.get(corpus.skill_ids[j], 1.0) for j in rows], dtype=np.float32),
                             (rows, np.zeros(len(rows), dtype=int))), shape=(len(corpus.skill_ids), 1))
    return np.asarray((corpus.skill_matrix @ vec).todense()).ravel()


def scores_b3(corpus, profile):
    """Système B3 : cosinus entre l'embedding du profil et celui de chaque offre.

    Args:
        corpus: le corpus en mémoire.
        profile: dictionnaire de profil.

    Returns:
        Un tableau avec une note par offre (des zéros s'il manque les embeddings ou celui du profil).
    """
    vec = profile.get("embedding")
    if corpus.embeddings is None or vec is None:
        return np.zeros(len(corpus.ids), dtype=np.float32)
    return corpus.embeddings @ np.asarray(vec, dtype=np.float32)


ENGINES = {"B0": scores_b0, "B1": scores_b1, "B2": scores_b2, "B3": scores_b3}


def top_k(scores, mask, k):
    """Les k meilleures lignes parmi celles autorisées, avec un score > 0 : [(ligne, score)]."""
    masked = np.where(mask, scores, -np.inf)
    k = min(k, int(mask.sum()))
    if k <= 0:
        return []
    best = np.argpartition(-masked, k - 1)[:k]
    best = best[np.argsort(-masked[best])]
    return [(int(i), float(masked[i])) for i in best if masked[i] > 0]


def run_engine(corpus, profile, name, k=10, mask=None):
    """recommend_Bx : renvoie [(offer_id, score)] ordonné, de la même forme pour les quatre systèmes."""
    mask = hard_filter(corpus, profile) if mask is None else mask
    return [(int(corpus.ids[i]), s) for i, s in top_k(ENGINES[name](corpus, profile), mask, k)]


def make_recommender(corpus, name):
    """Fabrique une fonction `recommender(profile, k=10)` qui renvoie les k meilleures offres du système demandé.

    Args:
        corpus: le corpus en mémoire.
        name: nom du système (B0, B1, B2 ou B3).
    """
    return lambda profile, k=10: run_engine(corpus, profile, name, k)


# --- 3. Fusion RRF ------------------------------------------------------------------------------------------------
def rrf(rankings, k=RRF_K, keep=KEEP):
    """Reciprocal Rank Fusion : chaque moteur donne à l'offre de rang r le score 1 / (k + r) ; on additionne."""
    fused = {}
    for ranking in rankings:
        for rank, row in enumerate(ranking, 1):
            fused[row] = fused.get(row, 0.0) + 1.0 / (k + rank)
    return sorted(fused.items(), key=lambda kv: -kv[1])[:keep]


def candidates(corpus, profile, keep=KEEP):
    """Étage 1 : [(offer_id, score_rrf)] — 200 offres plausibles (BM25 + compétences + embeddings, après filtres durs)."""
    mask = hard_filter(corpus, profile)
    rankings = [[row for row, _ in top_k(ENGINES[name](corpus, profile), mask, TOP_PER_ENGINE)] for name in ("B1", "B2", "B3")]
    return [(int(corpus.ids[row]), score) for row, score in rrf(rankings, keep=keep)]


# --- Chargement depuis la base ------------------------------------------------------------------------------------------
class _Bm25Unpickler(pickle.Unpickler):
    """Relit models/bm25.pkl quel que soit le programme qui l'a écrit.

    Le fichier note le nom du module où vit la classe Bm25. Écrit depuis
    `python -m src.retrieve`, ce nom est "__main__", introuvable ailleurs.
    On redirige donc toujours vers la classe Bm25 de ce fichier."""

    def find_class(self, module, name):
        """Redirige la classe `Bm25` vers celle de ce fichier, pour relire le cache quel que soit le programme qui l'a écrit ; les autres classes sont traitées normalement."""
        if name == "Bm25":
            return Bm25
        return super().find_class(module, name)


def _load_bm25_file(path):
    import io
    try:
        return _Bm25Unpickler(io.BytesIO(path.read_bytes())).load()
    except Exception:  # fichier abîmé ou ancien : on reconstruira l'index
        return None


def load_corpus(engine, log=print):
    """Charge en mémoire les offres, leurs compétences pondérées, l'index BM25 et les embeddings (doublons exclus).

    Args:
        engine: connexion SQLAlchemy à la base.
        log: fonction d'affichage des messages.

    Returns:
        Un objet `Corpus`.
    """
    from sqlalchemy import text
    from src import embeddings as em
    from src.embeddings import build_offer_matrix
    with engine.connect() as conn:
        offers = conn.execute(text("SELECT id, title, description, contract, remote, country, lang, status, deadline, source "
                                   "FROM job_offers WHERE status <> 'doublon' ORDER BY id")).all()
        triples = conn.execute(text("SELECT offer_id, skill_id, importance FROM offer_skills")).all()
        weights = dict(conn.execute(text("SELECT id, idf FROM skills_ref")).all())
    skill_ids = sorted(weights)
    ids = np.array([o[0] for o in offers], dtype=np.int64)
    idf = {s: (w or 1.0) for s, w in weights.items()}
    matrix = build_offer_matrix([(o, s) for o, s, _ in triples], list(ids), skill_ids, idf)
    required = build_offer_matrix([(o, s) for o, s, imp in triples if imp == "requise"], list(ids), skill_ids, idf)
    embeddings = None
    try:
        cache_ids, cache = em.load_cache()
        row = {int(o): i for i, o in enumerate(cache_ids)}
        embeddings = np.zeros((len(ids), cache.shape[1]), dtype=np.float32)
        for i, o in enumerate(ids):
            if int(o) in row:
                embeddings[i] = cache[row[int(o)]]
        # offres plus récentes que le cache (publiées sur le site depuis) : on lit leur vecteur dans la table offer_embeddings
        missing = [int(o) for o in ids if int(o) not in row]
        for start in range(0, len(missing), 500):
            part = missing[start:start + 500]
            marks = ", ".join(f":i{k}" for k in range(len(part)))
            with engine.connect() as conn:
                found = conn.execute(text(f"SELECT offer_id, embedding FROM offer_embeddings WHERE offer_id IN ({marks})"),
                                     {f"i{k}": o for k, o in enumerate(part)}).all()
            at = {int(o): i for i, o in enumerate(ids)}
            for offer_id, blob in found:
                embeddings[at[int(offer_id)]] = em.from_bytes(blob)
    except FileNotFoundError:
        log("Pas de cache d'embeddings (models/offer_emb.npy) : B3 renverra des listes vides.")
    texts = [f"{o[1]} {o[2] or ''}"[:TEXT_CHARS].lower() for o in offers]
    bm25_path = MODELS_DIR / "bm25.pkl"
    bm25 = None
    if bm25_path.exists():
        saved = _load_bm25_file(bm25_path)
        if saved and saved["n"] == len(ids) and saved["last"] == int(ids[-1]):
            bm25 = saved["bm25"]
    corpus = Corpus(ids=ids, titles=[o[1] for o in offers], texts=texts,
                    contract=np.array([o[3] or "" for o in offers]), remote=np.array([o[4] or "" for o in offers]),
                    country=np.array([normalise_country(o[5]) for o in offers]), lang=np.array([o[6] or "" for o in offers]),
                    status=np.array([o[7] for o in offers]), deadline=[o[8] for o in offers], source=np.array([o[9] or "" for o in offers]),
                    skill_matrix=matrix, skill_ids=skill_ids, skill_weights={s: (w or 1.0) for s, w in weights.items()},
                    embeddings=embeddings, bm25=bm25, required_matrix=required)
    if bm25 is None:
        MODELS_DIR.mkdir(exist_ok=True)
        bm25_path.write_bytes(pickle.dumps({"n": len(ids), "last": int(ids[-1]), "bm25": corpus.bm25}))
        log("Index BM25 construit et enregistré dans models/bm25.pkl")
    return corpus


def load_profile(engine, profile_id, model=None):
    """Un profil de la base sous forme de dictionnaire."""
    from sqlalchemy import text
    from src import embeddings as em
    with engine.connect() as conn:
        p = conn.execute(text("SELECT target_type, contract_prefs, level_num, country, city, remote_pref FROM candidate_profiles "
                              "WHERE id = :p"), {"p": profile_id}).one()
        occ = [r[0] for r in conn.execute(text("SELECT COALESCE(o.label_en, o.label_fr) FROM profile_occupations p JOIN occupations_ref o "
                                               "ON o.id = p.occupation_id WHERE p.profile_id = :p ORDER BY p.rank_pos"), {"p": profile_id})]
        skills = conn.execute(text("SELECT p.skill_id, p.level, COALESCE(s.label_en, s.label_fr) FROM profile_skills p JOIN skills_ref s "
                                   "ON s.id = p.skill_id WHERE p.profile_id = :p"), {"p": profile_id}).all()
        langs = [r[0] for r in conn.execute(text("SELECT lang_code FROM profile_languages WHERE profile_id = :p"), {"p": profile_id})]
        titles = [r[0] for r in conn.execute(text("SELECT title FROM profile_experiences WHERE profile_id = :p"), {"p": profile_id})]
    contracts = set(p[1].split(",")) if p[1] else {p[0]}
    return {"id": profile_id, "contract_prefs": contracts, "level_num": p[2], "country": p[3], "city": p[4], "remote_pref": p[5],
            "occupation_labels": occ, "skills": {s[0]: s[1] for s in skills}, "skill_labels": [s[2] for s in skills],
            "languages": langs, "experience_titles": titles, "embedding": em.embed_profile(engine, profile_id, model)}


# --- Profils d'essai et mesure de latence -------------------------------------------------------------------------------------
def profile_from_offer(corpus, row, label_of=None):
    """Profil fabriqué à partir d'une offre (pour les tests et la mesure de latence) : ses compétences et son titre."""
    skills_row = corpus.skill_matrix[row]
    skills = {corpus.skill_ids[j]: 3 for j in skills_row.indices}
    profile = {"occupation_labels": [corpus.titles[row]], "skills": skills,
               "skill_labels": [label_of[s] for s in skills if label_of and s in label_of]}
    if corpus.embeddings is not None:
        profile["embedding"] = corpus.embeddings[row]
    return profile


def measure_latency(corpus, rows, label_of=None):
    """Temps (médiane et 95e centile, en millisecondes) de chaque moteur et de la fusion, sur ces offres prises comme profils."""
    profiles = [profile_from_offer(corpus, r, label_of) for r in rows]
    times = {name: [] for name in list(ENGINES) + ["RRF (étage 1)"]}
    for profile in profiles:
        mask = hard_filter(corpus, profile)
        for name in ENGINES:
            start = time.perf_counter(); run_engine(corpus, profile, name, 10, mask); times[name].append(time.perf_counter() - start)
        start = time.perf_counter(); candidates(corpus, profile); times["RRF (étage 1)"].append(time.perf_counter() - start)
    return [{"moteur": n, "profils": len(v), "mediane_ms": round(float(np.median(v)) * 1000, 1),
             "p95_ms": round(float(np.percentile(v, 95)) * 1000, 1)} for n, v in times.items()]


def main(argv=None):
    """Point d'entrée des commandes `latency` et `demo`.
    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`).
    """
    p = argparse.ArgumentParser(description="Étage 1 et systèmes de base B0 à B3")
    sub = p.add_subparsers(dest="command", required=True)
    lt = sub.add_parser("latency"); lt.add_argument("--profiles", type=int, default=100)
    dm = sub.add_parser("demo"); dm.add_argument("query")
    args = p.parse_args(argv)
    from src.db import get_engine
    engine = get_engine()
    corpus = load_corpus(engine)
    if args.command == "latency":
        import pandas as pd
        rng = np.random.default_rng(config.SEED)
        rows = rng.choice(len(corpus.ids), size=min(args.profiles, len(corpus.ids)), replace=False)
        table = pd.DataFrame(measure_latency(corpus, rows))
        (config.BASE_DIR / "reports").mkdir(exist_ok=True)
        table.to_csv(config.BASE_DIR / "reports" / "latency.csv", index=False)
        print(table.to_string(index=False))
        return
    from src import embeddings as em
    profile = {"occupation_labels": [args.query], "skills": {}, "skill_labels": [],
               "embedding": em.encode(em.load_model(), [em.QUERY_PREFIX + args.query])[0]}
    mask = hard_filter(corpus, profile)
    for step, count in filter_report(corpus, profile):
        print(f"  {step:28s} {count:6d}")
    for name in ENGINES:
        print(f"--- {name}")
        for offer_id, score in run_engine(corpus, profile, name, 5, mask):
            print(f"  [{score:.3f}] {corpus.titles[corpus.row_of[offer_id]]}")


if __name__ == "__main__":
    main()
