"""Script planifié : extrait les compétences des offres dont needs_extraction = 1 (plan A5).

Lancer depuis recsys/ :   python -m jobs.extract_offer_skills            (offres à traiter)
                          python -m jobs.extract_offer_skills --all      (tout refaire après un changement d'alias)
"""
import sys

from src.extract_skills import main

if __name__ == "__main__":
    main(["run"] + sys.argv[1:])
