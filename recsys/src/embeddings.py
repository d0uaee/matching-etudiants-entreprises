"""Représentations des offres et des profils (plan A6).

En simple : pour comparer une offre et un profil par le calcul, on les transforme en nombres, de deux façons :
  1. un vecteur de COMPÉTENCES pondéré : une compétence rare (Kubernetes) pèse plus qu'une banale (communication).
     Poids  w(s) = ln((N+1)/(df(s)+1)) + 1,   N = nombre d'offres, df(s) = nombre d'offres qui citent s ;
  2. un EMBEDDING : 384 nombres qui résument le SENS du texte (même modèle pour le français et l'anglais).

Commandes (depuis recsys/) :
    python -m src.embeddings idf                     # calcule les poids et les écrit dans skills_ref.idf   (1 min)
    python -m src.embeddings encode [--limit N]      # encode les offres -> table offer_embeddings (LONG : à lancer la nuit,
                                                     #   reprend là où il s'est arrêté si on l'interrompt avec Ctrl+C)
    python -m src.embeddings cache                   # écrit models/offer_emb.npy + models/offer_ids.npy (rapide à relire)
    python -m src.embeddings search "web developer"  # contrôle visuel : les 5 offres les plus proches de la requête
"""
import argparse
import math
import time

import numpy as np

import config
from src.occupations import MODEL_NAME

MODELS_DIR = config.BASE_DIR / "models"
OFFER_PREFIX, QUERY_PREFIX = "passage: ", "query: "
MAX_SEQ_LENGTH = 256           # on coupe les textes à 256 « mots-pièces » : assez pour titre + exigences, 2x plus rapide que 512
DESCRIPTION_CHARS = 1500
DIM = 384


# --- Poids IDF ----------------------------------------------------------------------------------------------
def idf_weight(n_offers, df):
    """Poids IDF d'une compétence : ln((N+1)/(df+1)) + 1. Une compétence rare pèse plus qu'une banale.

    Args:
        n_offers: nombre d'offres (N).
        df: nombre d'offres qui citent la compétence.
    """
    return math.log((n_offers + 1) / (df + 1)) + 1


def idf_weights(n_offers, df_by_skill, all_skill_ids):
    """{skill_id: w(s)} pour TOUTES les compétences (df = 0 si elle n'apparaît dans aucune offre)."""
    return {s: idf_weight(n_offers, df_by_skill.get(s, 0)) for s in all_skill_ids}


def store_idf(engine):
    """Recalcule les poids IDF de toutes les compétences et les écrit dans skills_ref.idf.

    Args:
        engine: connexion SQLAlchemy à la base.

    Returns:
        (nombre d'offres comptées, nombre de compétences utilisées, {id de compétence: poids}).
    """
    from sqlalchemy import text
    with engine.connect() as conn:
        n_offers = conn.execute(text("SELECT COUNT(*) FROM job_offers WHERE status <> 'doublon'")).scalar()
        df = dict(conn.execute(text("SELECT skill_id, COUNT(DISTINCT offer_id) FROM offer_skills GROUP BY skill_id")).all())
        ids = [r[0] for r in conn.execute(text("SELECT id FROM skills_ref"))]
    weights = idf_weights(n_offers, df, ids)
    with engine.begin() as conn:
        conn.execute(text("UPDATE skills_ref SET idf = :w WHERE id = :s"), [{"s": s, "w": float(w)} for s, w in weights.items()])
    return n_offers, len(df), weights


# --- Matrice creuse ----------------------------------------------------------------------------------------
def build_offer_matrix(pairs, offer_ids, skill_ids, weights):
    """pairs = [(offer_id, skill_id)] ; lignes = offer_ids (dans cet ordre), colonnes = skill_ids. Valeur = w(s)."""
    from scipy import sparse
    row_of = {o: i for i, o in enumerate(offer_ids)}
    col_of = {s: j for j, s in enumerate(skill_ids)}
    rows, cols, vals = [], [], []
    for offer_id, skill_id in pairs:
        if offer_id in row_of and skill_id in col_of:
            rows.append(row_of[offer_id]); cols.append(col_of[skill_id]); vals.append(weights.get(skill_id, 1.0))
    return sparse.csr_matrix((vals, (rows, cols)), shape=(len(offer_ids), len(skill_ids)), dtype=np.float32)


def profile_vector(profile_skill_ids, skill_ids, weights):
    """Même chose pour un profil : une ligne creuse (1 x nb compétences)."""
    return build_offer_matrix([(0, s) for s in profile_skill_ids], [0], skill_ids, weights)


# --- Textes ----------------------------------------------------------------------------------------------------
def offer_text(title, description):
    """« passage: » + titre + début de la description (les exigences sont presque toujours dans les 1500 premiers signes)."""
    return f"{OFFER_PREFIX}{(title or '').strip()}. {(description or '').strip()[:DESCRIPTION_CHARS]}"


def profile_text(occupation_labels, skill_labels, experience_titles):
    """« query: » + métiers visés + compétences + intitulés d'expériences."""
    parts = [", ".join(occupation_labels), ", ".join(skill_labels[:30]), ", ".join(experience_titles)]
    return QUERY_PREFIX + ". ".join(p for p in parts if p)


def to_bytes(vector):
    """Convertit un vecteur en octets (float32) pour le stocker dans la base.

    Args:
        vector: le vecteur d'embedding.
    """
    return np.asarray(vector, dtype=np.float32).tobytes()


def from_bytes(blob):
    """Opération inverse de `to_bytes` : relit un vecteur float32 depuis les octets stockés.

    Args:
        blob: octets lus dans la base.
    """
    return np.frombuffer(blob, dtype=np.float32)


# --- Modèle ------------------------------------------------------------------------------------------------------
def load_model():
    """Charge le modèle d'embeddings (le même pour le français et l'anglais), avec la longueur de texte maximale choisie."""
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(MODEL_NAME)
    model.max_seq_length = MAX_SEQ_LENGTH
    return model


def encode(model, texts):
    """Transforme des textes en embeddings normalisés (le produit scalaire de deux vecteurs est alors leur cosinus).

    Args:
        model: modèle chargé par `load_model`.
        texts: liste de textes.

    Returns:
        Un tableau (nombre de textes, taille du vecteur) en float32.
    """
    return np.asarray(model.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False), dtype=np.float32)


# --- Base de données -------------------------------------------------------------------------------------------------
def pending_offers(engine, limit=None):
    """Offres qui n'ont pas encore d'embedding (doublons exclus), dans l'ordre des identifiants.

    Args:
        engine: connexion SQLAlchemy à la base.
        limit: nombre maximum d'offres ; None = toutes.

    Returns:
        Liste de lignes (id, titre, description).
    """
    from sqlalchemy import text
    sql = ("SELECT o.id, o.title, o.description FROM job_offers o LEFT JOIN offer_embeddings e ON e.offer_id = o.id "
           "WHERE e.offer_id IS NULL AND o.status <> 'doublon' ORDER BY o.id")
    if limit:
        sql += f" LIMIT {int(limit)}"
    with engine.connect() as conn:
        return conn.execute(text(sql)).all()


def save_embeddings(engine, ids, vectors):
    """Écrit des embeddings dans offer_embeddings ; un embedding déjà présent est remplacé.

    Args:
        engine: connexion SQLAlchemy à la base.
        ids: identifiants des offres.
        vectors: un vecteur par offre, dans le même ordre.
    """
    from sqlalchemy import text
    rows = [{"o": int(i), "m": MODEL_NAME, "d": int(v.shape[0]), "e": to_bytes(v)} for i, v in zip(ids, vectors)]
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO offer_embeddings (offer_id, model, dim, embedding) VALUES (:o, :m, :d, :e) "
                          "ON DUPLICATE KEY UPDATE model = VALUES(model), dim = VALUES(dim), embedding = VALUES(embedding)"), rows)


def encode_all_offers(engine, limit=None, chunk=512, log=print):
    """Encode toutes les offres sans embedding, par blocs, en écrivant chaque bloc dans la base (reprise possible si on interrompt).

    Args:
        engine: connexion SQLAlchemy à la base.
        limit: nombre maximum d'offres ; None = toutes.
        chunk: taille d'un bloc écrit d'un coup.
        log: fonction d'affichage de l'avancement.
    """
    rows = pending_offers(engine, limit)
    log(f"{len(rows)} offres à encoder")
    if not rows:
        return
    model, start, done = load_model(), time.time(), 0
    for i in range(0, len(rows), chunk):
        block = rows[i:i + chunk]
        # on trie par longueur dans le bloc : les lots de 64 ont alors des textes de taille voisine (plus rapide)
        block = sorted(block, key=lambda r: len(r[2] or ""))
        vectors = encode(model, [offer_text(r[1], r[2]) for r in block])
        save_embeddings(engine, [r[0] for r in block], vectors)
        done += len(block)
        speed = done / (time.time() - start)
        log(f"  {done}/{len(rows)} offres ({speed:.1f}/s, reste environ {(len(rows) - done) / speed / 60:.0f} min)")


def write_cache(engine, log=print):
    """Relit toute la table et écrit deux fichiers .npy : les identifiants et la matrice (offres x 384)."""
    from sqlalchemy import text
    ids, vecs = [], []
    with engine.connect() as conn:
        for offer_id, blob in conn.execution_options(stream_results=True).execute(
                text("SELECT offer_id, embedding FROM offer_embeddings ORDER BY offer_id")):
            ids.append(offer_id)
            vecs.append(from_bytes(blob))
    MODELS_DIR.mkdir(exist_ok=True)
    np.save(MODELS_DIR / "offer_ids.npy", np.asarray(ids, dtype=np.int64))
    np.save(MODELS_DIR / "offer_emb.npy", np.vstack(vecs))
    log(f"{len(ids)} vecteurs écrits dans {MODELS_DIR}")


def load_cache():
    """Relit le cache des embeddings écrit par `cache` (models/offer_ids.npy et models/offer_emb.npy).

    Returns:
        (identifiants des offres, matrice des embeddings).
    """
    return np.load(MODELS_DIR / "offer_ids.npy"), np.load(MODELS_DIR / "offer_emb.npy")


def embed_profile(engine, profile_id, model=None):
    """Vecteur (384,) d'un profil : métiers visés + compétences + intitulés d'expériences."""
    from sqlalchemy import text
    with engine.connect() as conn:
        occupations = [r[0] for r in conn.execute(text(
            "SELECT COALESCE(o.label_en, o.label_fr) FROM profile_occupations p JOIN occupations_ref o ON o.id = p.occupation_id "
            "WHERE p.profile_id = :p ORDER BY p.rank_pos"), {"p": profile_id})]
        skills = [r[0] for r in conn.execute(text(
            "SELECT COALESCE(s.label_en, s.label_fr) FROM profile_skills p JOIN skills_ref s ON s.id = p.skill_id "
            "WHERE p.profile_id = :p ORDER BY p.level DESC"), {"p": profile_id})]
        titles = [r[0] for r in conn.execute(text("SELECT title FROM profile_experiences WHERE profile_id = :p"), {"p": profile_id})]
    return encode(model or load_model(), [profile_text(occupations, skills, titles)])[0]


def search(query, k=5):
    """Contrôle visuel : les k offres les plus proches d'une requête libre."""
    from sqlalchemy import text
    from src.db import get_engine
    ids, matrix = load_cache()
    vec = encode(load_model(), [QUERY_PREFIX + query])[0]
    sims = matrix @ vec
    top = np.argsort(-sims)[:k]
    with get_engine().connect() as conn:
        for rank, i in enumerate(top, 1):
            title = conn.execute(text("SELECT title FROM job_offers WHERE id = :i"), {"i": int(ids[i])}).scalar()
            print(f"{rank}. [{sims[i]:.3f}] {title}")


def main(argv=None):
    """Point d'entrée des commandes `idf`, `encode`, `cache` et `search`.
    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`).
    """
    p = argparse.ArgumentParser(description="Représentations : poids IDF et embeddings")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("idf")
    e = sub.add_parser("encode")
    e.add_argument("--limit", type=int, default=None)
    sub.add_parser("cache")
    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--k", type=int, default=5)
    args = p.parse_args(argv)
    if args.command == "search":
        search(args.query, args.k)
        return
    from src.db import get_engine
    engine = get_engine()
    if args.command == "idf":
        n, used, weights = store_idf(engine)
        print(f"{n} offres, {used} compétences utilisées, {len(weights)} poids écrits (min {min(weights.values()):.2f}, max {max(weights.values()):.2f})")
    elif args.command == "encode":
        encode_all_offers(engine, args.limit)
    else:
        write_cache(engine)


if __name__ == "__main__":
    main()
