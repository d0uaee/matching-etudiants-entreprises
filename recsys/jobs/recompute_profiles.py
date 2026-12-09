"""A12 (version réduite) : recalcule tout seul les recommandations des profils que l'étudiant a modifiés sur le site.

En simple
---------
Quand une personne change son profil sur le site (compétences, métiers visés, contrat...), le site met la colonne
`candidate_profiles.needs_recompute` à 1. Ce script, lancé toutes les 2 minutes par le Planificateur de tâches Windows :

  1. prend le verrou MySQL « recompute_profiles » (si une autre exécution tourne déjà, il s'arrête sans erreur) ;
  2. cherche au plus 50 profils avec needs_recompute = 1 ; s'il n'y en a aucun, il s'arrête tout de suite (sans charger
     les 50 000 offres ni le modèle : c'est le cas presque toujours, donc le script ne coûte rien) ;
  3. pour chacun : calcule la liste (même fonction que `python -m src.recommend run`), l'écrit dans `recommendations`,
     calcule et écrit aussi les écarts de compétences dans `skill_gaps` (si cette partie échoue, on le note dans le journal
     mais les recommandations restent valables), puis remet needs_recompute à 0 (et computed_at / computed_version). Si la personne a encore modifié son profil pendant le calcul (colonne
     profile_version, si elle existe), le drapeau reste à 1 et le profil sera refait à la prochaine exécution ;
  4. écrit UNE ligne dans logs/recompute_profiles.log (début, durée, profils traités, erreurs).

Code de sortie : 0 = tout va bien (ou rien à faire, ou verrou pris) ; 1 = au moins un profil en erreur ;
2 = la base n'a pas la colonne attendue (message explicite).

Lancer à la main depuis recsys/ (environnement virtuel activé, DATABASE_URL défini) :
    python -m jobs.recompute_profiles                 # un passage, 50 profils au plus
    python -m jobs.recompute_profiles --profile 12    # force le recalcul du profil 12 (même sans drapeau)

Planifier sous Windows (toutes les 2 minutes) : voir docs/planification.md ou la commande donnée par l'assistant.
"""
import argparse
import logging
import sys
import time
from datetime import datetime

import config

LOCK_NAME = "recompute_profiles"
BATCH = 50
LOG_FILE = config.BASE_DIR / "logs" / "recompute_profiles.log"
EXIT_OK, EXIT_ERRORS, EXIT_SCHEMA = 0, 1, 2

log = logging.getLogger("recompute_profiles")


# --- Logique pure (testée sans base) ------------------------------------------------------------------------------------
def process(pending, compute, write, done):
    """Traite les profils un par un ; une erreur sur l'un n'arrête pas les autres. Renvoie (réussis, [(id, message)]).

    pending : [(profile_id, version ou None)] ; compute(id) -> liste ; write(id, liste) ; done(id, version).
    """
    ok, errors = 0, []
    for profile_id, version in pending:
        try:
            write(profile_id, compute(profile_id))
            done(profile_id, version)
            ok += 1
        except Exception as error:                     # un profil cassé ne doit pas bloquer les autres
            errors.append((profile_id, f"{type(error).__name__}: {str(error)[:150]}"))
            log.warning("profil %s en erreur : %s", profile_id, errors[-1][1])
    return ok, errors


def exit_code(errors):
    return EXIT_ERRORS if errors else EXIT_OK


# --- Accès à la base ----------------------------------------------------------------------------------------------------
def columns_of(engine, table):
    from sqlalchemy import inspect
    return {c["name"] for c in inspect(engine).get_columns(table)}


def pending_profiles(engine, batch=BATCH, only=None):
    """[(id, profile_version ou None)] des profils à refaire. `only` force un profil précis."""
    from sqlalchemy import text
    columns = columns_of(engine, "candidate_profiles")
    if "needs_recompute" not in columns and only is None:
        raise KeyError("candidate_profiles.needs_recompute")
    version = "profile_version" if "profile_version" in columns else "NULL"
    with engine.connect() as conn:
        if only is not None:
            rows = conn.execute(text(f"SELECT id, {version} FROM candidate_profiles WHERE id = :p"), {"p": only}).all()
        else:
            rows = conn.execute(text(f"SELECT id, {version} FROM candidate_profiles WHERE needs_recompute = 1 ORDER BY id LIMIT :n"),
                                {"n": batch}).all()
    return [(int(r[0]), r[1]) for r in rows]


def mark_done(engine, profile_id, version):
    """needs_recompute = 0 (+ computed_at, + computed_version = version du profil lue au départ), sauf si le profil a été
    modifié depuis la lecture (profile_version différente) : dans ce cas rien ne change et le profil sera refait."""
    from sqlalchemy import text
    columns = columns_of(engine, "candidate_profiles")
    if "needs_recompute" not in columns:
        return
    sets, params = ["needs_recompute = 0"], {"p": profile_id}
    if "computed_at" in columns:
        sets.append("computed_at = NOW()")
    guarded = version is not None and "profile_version" in columns
    if guarded and "computed_version" in columns:
        sets.append("computed_version = :v")
    sql = f"UPDATE candidate_profiles SET {', '.join(sets)} WHERE id = :p"
    if guarded:
        sql += " AND profile_version = :v"
        params["v"] = version
    with engine.begin() as conn:
        conn.execute(text(sql), params)


def take_lock(conn, name=LOCK_NAME):
    from sqlalchemy import text
    return conn.execute(text("SELECT GET_LOCK(:n, 0)"), {"n": name}).scalar() == 1


def release_lock(conn, name=LOCK_NAME):
    from sqlalchemy import text
    conn.execute(text("SELECT RELEASE_LOCK(:n)"), {"n": name})


# --- Programme ----------------------------------------------------------------------------------------------------------
def setup_logging():
    LOG_FILE.parent.mkdir(exist_ok=True)
    handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%Y-%m-%d %H:%M:%S"))
    log.addHandler(handler)
    log.addHandler(logging.StreamHandler(sys.stdout))
    log.setLevel(logging.INFO)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Recalcule les recommandations des profils modifiés")
    parser.add_argument("--batch", type=int, default=BATCH, help="nombre maximum de profils par passage (50)")
    parser.add_argument("--profile", type=int, default=None, help="forcer le recalcul d'un profil")
    args = parser.parse_args(argv)
    setup_logging()
    started = time.time()

    from src.db import get_engine
    engine = get_engine()
    with engine.connect() as lock_conn:                # le verrou MySQL vit tant que cette connexion reste ouverte
        if not take_lock(lock_conn):
            log.info("début : verrou déjà pris par une autre exécution, rien à faire")
            return EXIT_OK
        try:
            try:
                pending = pending_profiles(engine, args.batch, args.profile)
            except KeyError as missing:
                log.error("colonne absente : %s. À demander à la personne B (voir docs).", missing)
                return EXIT_SCHEMA
            if not pending:
                log.info("rien à recalculer (%.1f s)", time.time() - started)
                return EXIT_OK
            from src import recommend as rc
            engine_, corpus, model, labels, companies = rc._setup()
            namespace = argparse.Namespace(k=rc.LIST_SIZE, lam=rc.LAMBDA)

            from src import gaps
            loaded = {}

            def compute(pid):
                loaded[pid] = rc._profile_for(engine_, model, pid)
                return rc._recommend_for(engine_, corpus, model, labels, companies, pid, namespace, loaded=loaded[pid])

            def write(pid, recs):
                rc.write_recommendations(engine_, pid, recs)
                profile, _ = loaded.pop(pid)
                try:                                   # les écarts de compétences ne doivent pas faire échouer les recommandations
                    gaps.write_skill_gaps(engine_, pid, gaps.skill_gaps(corpus, profile, labels=labels))
                except Exception as error:
                    log.warning("profil %s : skill_gaps non écrit (%s: %s)", pid, type(error).__name__, str(error)[:120])

            ok, errors = process(pending, compute, write, lambda pid, version: mark_done(engine_, pid, version))
            log.info("début %s | %d profil(s) traité(s), %d erreur(s), %.1f s",
                     datetime.fromtimestamp(started).strftime("%H:%M:%S"), ok, len(errors), time.time() - started)
            return exit_code(errors)
        finally:
            release_lock(lock_conn)


if __name__ == "__main__":
    sys.exit(main())
