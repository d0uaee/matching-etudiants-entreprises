"""A12 : chaque semaine, recalcule les poids IDF puis fait refaire les listes et les écarts de compétences.

En simple
---------
Le poids IDF d'une compétence dit si elle est rare (importante pour distinguer les offres) ou répandue (peu informative). Il
dépend des offres présentes dans la base ; quand les offres changent, il faut le recalculer. Les écarts de compétences
(`skill_gaps`) en dépendent aussi. Ce script, lancé une fois par semaine par le Planificateur de tâches Windows :

  1. prend le verrou MySQL « refresh_gaps » (si une autre exécution tourne déjà, il s'arrête sans erreur) ;
  2. recalcule les poids IDF et les écrit dans skills_ref.idf (même fonction que `python -m src.embeddings idf`) ;
  3. met needs_recompute = 1 sur tous les profils (sauf avec --no-refresh) : le script recompute_profiles, qui tourne toutes
     les 2 minutes, refait alors les listes ET les écarts de compétences avec les nouveaux poids ;
  4. écrit UNE ligne dans logs/refresh_gaps.log (début, durée, offres, compétences, profils).

Code de sortie : 0 = tout va bien (ou verrou pris) ; 1 = erreur.

Lancer à la main depuis recsys/ (environnement virtuel activé, fichier .env présent) :
    python -m jobs.refresh_gaps
    python -m jobs.refresh_gaps --no-refresh     # poids seulement, sans faire recalculer les profils

Planifier (chaque dimanche à 3 h) :
    schtasks /create /tn "reco_refresh_gaps" /tr "<chemin>\\recsys\\jobs\\refresh.bat" /sc weekly /d SUN /st 03:00 /f
"""
import argparse
import logging
import sys
import time

import config
from jobs.extract_offer_skills import refresh_profiles
from jobs.recompute_profiles import EXIT_ERRORS, EXIT_OK, release_lock, take_lock

LOCK_NAME = "refresh_gaps"
LOG_FILE = config.BASE_DIR / "logs" / "refresh_gaps.log"

log = logging.getLogger("refresh_gaps")


def summary_line(n_offers, n_skills, n_profiles, seconds):
    """La ligne de journal d'une exécution réussie."""
    return (f"{n_skills} compétence(s) utilisée(s) sur {n_offers} offre(s), IDF recalculé ; "
            f"{n_profiles} profil(s) marqué(s) à recalculer, {seconds:.1f} s")


def setup_logging():
    """Branche le journal : une ligne par exécution dans logs/refresh_gaps.log, et la même à l'écran."""
    LOG_FILE.parent.mkdir(exist_ok=True)
    handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%Y-%m-%d %H:%M:%S"))
    log.addHandler(handler)
    log.addHandler(logging.StreamHandler(sys.stdout))
    log.setLevel(logging.INFO)


def main(argv=None):
    """Un passage du script hebdomadaire : recalcule les poids IDF puis marque les profils à recalculer.

    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`) ; `--no-refresh` recalcule seulement les poids.

    Returns:
        0 si tout va bien (ou verrou déjà pris), 1 en cas d'erreur.
    """
    parser = argparse.ArgumentParser(description="Recalcule les poids IDF et fait refaire les listes et les écarts")
    parser.add_argument("--no-refresh", action="store_true", help="ne pas marquer les profils à recalculer")
    args = parser.parse_args(argv)
    setup_logging()
    started = time.time()

    from src import embeddings as em
    from src.db import get_engine
    engine = get_engine()
    with engine.connect() as lock_conn:
        if not take_lock(lock_conn, LOCK_NAME):
            log.info("verrou déjà pris par une autre exécution, rien à faire")
            return EXIT_OK
        try:
            try:
                n_offers, n_skills, _ = em.store_idf(engine)
                refreshed = 0 if args.no_refresh else refresh_profiles(engine)
            except Exception as error:
                log.error("erreur : %s: %s", type(error).__name__, str(error)[:200])
                return EXIT_ERRORS
            log.info(summary_line(n_offers, n_skills, refreshed, time.time() - started))
            return EXIT_OK
        finally:
            release_lock(lock_conn, LOCK_NAME)


if __name__ == "__main__":
    sys.exit(main())
