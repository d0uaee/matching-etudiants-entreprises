"""Script planifié : lit les CV déposés (cv_files.needs_extraction = 1) et écrit cv_suggestions (plan A5, point 7).

Lancer depuis recsys/ :
    python -m jobs.extract_cv_skills --uploads-dir chemin/des/CV
    CV_UPLOADS_DIR=chemin python -m jobs.extract_cv_skills   # via variable d'environnement
"""
import os
import sys

from src.cv import main

# Chemin par défaut : variable d'env CV_UPLOADS_DIR, sinon dossier partagé Docker
_DEFAULT_DIR = os.environ.get("CV_UPLOADS_DIR", "/app/site_storage/cv")

if __name__ == "__main__":
    argv = sys.argv[1:]
    if "--uploads-dir" not in argv and "-u" not in argv:
        argv = ["--uploads-dir", _DEFAULT_DIR] + argv
    main(["--pending"] + argv)
