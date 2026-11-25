"""Paramètres du moteur de recommandation (partie A). Pas de mot de passe ici : ils sont dans .env.

Ce fichier peut donc rester dans Git. Il regroupe les valeurs que l'équipe a décidées
(voir docs/decisions.md) pour qu'elles ne soient écrites qu'à un seul endroit.
"""
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent          # le dossier recsys/
RAW_DIR = BASE_DIR / "data" / "raw"                  # données brutes, hors Git

# Graine aléatoire : le tirage des offres importées est identique à chaque lancement.
SEED = 42

# Date de référence (docs/decisions.md) : plus récente listed_time du jeu Kaggle, en UTC.
# Elle remplace la date du jour pour l'expiration et la récence des offres importées.
REFERENCE_DATE = datetime(2024, 4, 20, 0, 26, 56)

# Périmètre provisoire du prototype (docs/decisions.md, « À valider avec l'encadrant »).
# Codes de mappings/skills.csv : IT informatique, ANLS analyse, ENG ingénierie,
# MNFC production, MGMT gestion, FIN finance, ACCT comptabilité, SALE vente,
# MRKT marketing, BD développement commercial.
PERIMETER_CATEGORIES = ["IT", "ANLS", "ENG", "MNFC", "MGMT", "FIN", "ACCT", "SALE", "MRKT", "BD"]

# Nombre d'offres importées par défaut (0 = tout le périmètre).
DEFAULT_IMPORT_LIMIT = 50_000

# Taille des blocs de lecture du CSV (plan A3, point 1).
IMPORT_CHUNK_SIZE = 5_000
