"""A12 : prépare les offres nouvelles ou modifiées (publiées par une entreprise sur le site) pour qu'elles puissent être recommandées.

En simple
---------
Une offre créée sur le site arrive avec needs_extraction = 1, sans compétences et sans embedding. Tant que ce n'est pas fait, le
moteur ne sait pas la classer correctement. Ce script, lancé toutes les 10 minutes :

  1. prend le verrou MySQL « extract_offer_skills » (déjà pris : il s'arrête sans erreur) ;
  2. cherche des offres à traiter (needs_extraction = 1) ou sans embedding ; aucune : il s'arrête tout de suite ;
  3. extrait les compétences (même dictionnaire que pour les offres importées) et les écrit dans offer_skills, ce qui remet
     needs_extraction à 0 ;
  4. calcule l'embedding des offres traitées et des offres qui n'en ont pas, et l'écrit dans offer_embeddings (le moteur lit
     ces vecteurs, au-delà du fichier cache models/offer_emb.npy) ;
  5. si une offre publiée a été traitée, remet needs_recompute = 1 pour les profils : les listes seront refaites par
     recompute_profiles et pourront montrer la nouvelle offre (option --no-refresh pour ne pas le faire) ;
  6. écrit UNE ligne dans logs/extract_offer_skills.log.

Code de sortie : 0 = bien (ou rien à faire / verrou pris) ; 1 = erreur pendant le traitement.

Lancer à la main depuis recsys/ (environnement virtuel activé, fichier .env présent) :
    python -m jobs.extract_offer_skills                 # un passage, 200 offres au plus
    python -m jobs.extract_offer_skills --no-refresh    # sans marquer les profils à recalculer
"""
import argparse
import logging
import sys
import time

import config
from jobs.recompute_profiles import EXIT_ERRORS, EXIT_OK, release_lock, take_lock

LOCK_NAME = "extract_offer_skills"
BATCH = 200
LOG_FILE = config.BASE_DIR / "logs" / "extract_offer_skills.log"

log = logging.getLogger("extract_offer_skills")


# --- Logique pure (testée sans base) ------------------------------------------------------------------------------------
def ids_to_encode(extracted_ids, no_embedding_ids):
    """Offres dont on calcule l'embedding : celles qu'on vient d'extraire (leur texte a pu changer) et celles sans embedding."""
    return sorted({int(i) for i in extracted_ids} | {int(i) for i in no_embedding_ids})


def needs_profile_refresh(rows):
    """Vrai si au moins une offre traitée est publiée (seules celles-là peuvent apparaître dans une liste). rows = [(id, status)]."""
    return any(status == "publiee" for _, status in rows)


# --- Accès à la base ----------------------------------------------------------------------------------------------------
def fetch_offers(engine, ids):
    """[(id, title, description, status)] pour ces identifiants."""
    from sqlalchemy import text
    if not ids:
        return []
    marks = ", ".join(f":i{k}" for k in range(len(ids)))
    with engine.connect() as conn:
        return conn.execute(text(f"SELECT id, title, description, status FROM job_offers WHERE id IN ({marks})"),
                            {f"i{k}": int(i) for k, i in enumerate(ids)}).all()


def refresh_profiles(engine):
    """Marque tous les profils « à recalculer » pour que leurs listes tiennent compte des nouvelles offres.

    Args:
        engine: connexion SQLAlchemy à la base.

    Returns:
        Le nombre de profils marqués (needs_recompute = 1).
    """
    from sqlalchemy import text
    with engine.begin() as conn:
        return conn.execute(text("UPDATE candidate_profiles SET needs_recompute = 1")).rowcount


def setup_logging():
    """Branche le journal : une ligne par exécution dans logs/extract_offer_skills.log, et la même à l'écran."""
    LOG_FILE.parent.mkdir(exist_ok=True)
    handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%Y-%m-%d %H:%M:%S"))
    log.addHandler(handler)
    log.addHandler(logging.StreamHandler(sys.stdout))
    log.setLevel(logging.INFO)


def main(argv=None):
    """Un passage du script : extrait les compétences et embeddings des offres à traiter.

    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`) ; `--batch` limite le nombre d'offres,
            `--no-refresh` évite de marquer les profils à recalculer.

    Returns:
        0 si tout va bien (ou rien à faire, ou verrou déjà pris), 1 en cas d'erreur.
    """
    parser = argparse.ArgumentParser(description="Extrait compétences et embeddings des offres nouvelles ou modifiées")
    parser.add_argument("--batch", type=int, default=BATCH, help="nombre maximum d'offres par passage (200)")
    parser.add_argument("--no-refresh", action="store_true", help="ne pas marquer les profils à recalculer")
    args = parser.parse_args(argv)
    setup_logging()
    started = time.time()

    from src import embeddings as em
    from src import extract_skills as ex
    from src.db import get_engine
    engine = get_engine()
    with engine.connect() as lock_conn:
        if not take_lock(lock_conn, LOCK_NAME):
            log.info("verrou déjà pris par une autre exécution, rien à faire")
            return EXIT_OK
        try:
            offers = ex.read_offers(engine, args.batch, only_pending=True)
            no_embedding = [r[0] for r in em.pending_offers(engine, args.batch)]
            if not offers and not no_embedding:
                log.info("rien à traiter (%.1f s)", time.time() - started)
                return EXIT_OK
            try:
                if offers:
                    indexes, nlps = ex.load_indexes(), ex.load_models()
                    results = []
                    for offer in offers:
                        lang = ex.pick_language(offer)
                        results.append((offer, ex.extract_offer(offer["description"], indexes[lang], nlps[lang])))
                    ex.write_extraction(engine, results)
                todo = fetch_offers(engine, ids_to_encode([o["id"] for o in offers], no_embedding))
                if todo:
                    model = em.load_model()
                    vectors = em.encode(model, [em.offer_text(r[1], r[2]) for r in todo])
                    em.save_embeddings(engine, [r[0] for r in todo], vectors)
                refreshed = 0
                if todo and not args.no_refresh and needs_profile_refresh([(r[0], r[3]) for r in todo]):
                    refreshed = refresh_profiles(engine)
            except Exception as error:
                log.error("erreur : %s: %s", type(error).__name__, str(error)[:200])
                return EXIT_ERRORS
            log.info("%d offre(s) extraite(s), %d embedding(s) calculé(s), %d profil(s) marqué(s) à recalculer, %.1f s",
                     len(offers), len(todo), refreshed, time.time() - started)
            return EXIT_OK
        finally:
            release_lock(lock_conn, LOCK_NAME)


if __name__ == "__main__":
    sys.exit(main())
