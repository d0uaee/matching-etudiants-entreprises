"""Script planifié : lit les CV déposés (cv_files.needs_extraction = 1) et écrit cv_suggestions (plan A5, point 7).

Lancer depuis recsys/ :   python -m jobs.extract_cv_skills --uploads-dir chemin/des/CV
"""
import sys

from src.cv import main

if __name__ == "__main__":
    main(["--pending"] + sys.argv[1:])
