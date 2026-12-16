"""Directive 4 : planificateur des tâches du moteur DANS le conteneur (remplace le Planificateur de tâches Windows).

En simple
---------
Sur ton PC, Windows lance les scripts à heure fixe (schtasks). Dans un conteneur Linux il n'y a pas de Planificateur Windows :
ce script joue ce rôle. Il tourne en continu et, toutes les 10 secondes, regarde quel script est « dû » :

  * recompute_profiles   toutes les 2 minutes  (recalcule les listes des profils modifiés)
  * extract_offer_skills toutes les 10 minutes (extrait compétences et embeddings des offres nouvelles)
  * extract_cv_skills    toutes les 5 minutes  (extrait compétences des CVs déposés → cv_suggestions)
  * refresh_gaps         toutes les semaines   (recalcule les poids IDF et fait refaire toutes les listes)

Chaque script est lancé comme sur ton PC (`python -m jobs.<nom>`), un à la fois ; ses verrous MySQL et ses codes de sortie sont
inchangés. Un échec est noté dans la sortie du conteneur et le script suivant se lance quand même.

Lancer à la main (hors conteneur, pour essayer) depuis recsys/ :
    python -m jobs.scheduler
    python -m jobs.scheduler --once      # un seul tour : lance tous les scripts une fois puis s'arrête
"""
import argparse
import subprocess
import sys
import time

TICK_SECONDS = 10
JOBS = (                                            # (module, délai en secondes entre deux lancements, lancé dès le démarrage ?)
    ("jobs.recompute_profiles", 120, True),
    ("jobs.extract_offer_skills", 600, True),
    ("jobs.extract_cv_skills", 300, True),
    ("jobs.refresh_gaps", 7 * 24 * 3600, False),
)


def due_jobs(now, last_run, jobs=JOBS, started=0.0):
    """Modules à lancer maintenant, dans l'ordre de JOBS.

    Args:
        now: heure actuelle (secondes).
        last_run: {module: heure du dernier lancement} (absent = jamais lancé).
        started: heure de démarrage du planificateur ; sert aux tâches non lancées au démarrage (refresh_gaps attend un délai).
    """
    due = []
    for module, every, at_start in jobs:
        previous = last_run.get(module, None if at_start else started)
        if previous is None or now - previous >= every:
            due.append(module)
    return due


def run_job(module):
    """Lance `python -m <module>`, renvoie son code de sortie (0 = bon, 1 = erreurs, 2 = autre problème)."""
    started = time.time()
    result = subprocess.run([sys.executable, "-m", module], capture_output=True, text=True)
    last = (result.stdout.strip().splitlines() or [""])[-1]
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {module} code {result.returncode} ({time.time() - started:.1f} s) {last}", flush=True)
    if result.returncode != 0 and result.stderr.strip():
        print(result.stderr.strip()[-500:], flush=True)
    return result.returncode


def main(argv=None):
    """Lance le planificateur (boucle sans fin) ou, avec `--once`, un seul tour.

    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`).

    Returns:
        Avec `--once`, le plus grand code de sortie des scripts lancés ; sinon la boucle ne s'arrête pas.
    """
    parser = argparse.ArgumentParser(description="Planificateur des tâches du moteur (conteneur)")
    parser.add_argument("--once", action="store_true", help="un seul tour : tout lancer une fois puis s'arrêter")
    args = parser.parse_args(argv)
    if args.once:
        return max(run_job(module) for module, _, _ in JOBS)
    started = time.time()
    last_run = {}
    print("Planificateur démarré.", flush=True)
    while True:
        for module in due_jobs(time.time(), last_run, started=started):
            run_job(module)
            last_run[module] = time.time()
        time.sleep(TICK_SECONDS)


if __name__ == "__main__":
    sys.exit(main())
