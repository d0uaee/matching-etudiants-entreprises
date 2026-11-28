"""Nettoyage et normalisation des offres (étape A3 du plan).

Ce module ne parle jamais à la base de données : chaque fonction prend une valeur
brute (celle du CSV Kaggle) et renvoie une valeur propre. C'est ce qui permet de
les tester facilement avec pytest, sans MySQL.

Les tables de correspondance (CONTRACT_MAP, LEVEL_MAP...) sont des dictionnaires
simples en haut du fichier : si l'équipe change une décision (voir
docs/decisions.md), on modifie le dictionnaire, pas la logique.
"""
import hashlib
import html
import re
import unicodedata
from datetime import datetime, timezone

MIN_DESCRIPTION_LENGTH = 200  # plan A3 : en dessous, l'offre est rejetée

# ---------------------------------------------------------------------------
# Texte
# ---------------------------------------------------------------------------
# Une vraie balise commence par "<" ou "</" suivi d'une lettre. Cela évite de
# supprimer par erreur un texte comme "experience < 5 ans et salaire > 30k".
_TAG_RE = re.compile(r"</?[a-zA-Z][^>]*>")
_SPACE_RE = re.compile(r"\s+")


def _is_missing(value):
    """Vrai pour None et pour NaN (case vide de pandas)."""
    return value is None or (isinstance(value, float) and value != value)


def clean_text(value):
    """Décode les entités (&amp; -> &), retire les balises HTML, normalise les espaces."""
    if _is_missing(value):
        return ""
    text = html.unescape(str(value))
    text = _TAG_RE.sub(" ", text)  # une balise devient un espace : "a</p><p>b" -> "a b"
    text = text.replace("\xa0", " ")
    return _SPACE_RE.sub(" ", text).strip()


def _cut(text, size):
    """Coupe un texte à la taille de la colonne MySQL ; renvoie None s'il est vide."""
    if not text:
        return None
    return text[:size]


# ---------------------------------------------------------------------------
# Empreinte de dédoublonnage
# ---------------------------------------------------------------------------
def normalize_for_hash(value):
    """Minuscules, sans accents, sans HTML, espaces uniques."""
    text = clean_text(value).lower()
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return _SPACE_RE.sub(" ", text).strip()


def dedupe_hash(title, company, location, description):
    """SHA-1 (40 caractères) du titre, de l'entreprise, du lieu et des 300 premiers
    caractères de la description, tous normalisés (plan A3, point 7)."""
    parts = [
        normalize_for_hash(title),
        normalize_for_hash(company),
        normalize_for_hash(location),
        normalize_for_hash(description)[:300],
    ]
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Langue
# ---------------------------------------------------------------------------
def detect_lang(text):
    """Code de langue sur 2 lettres ('en', 'fr'...), ou None si indétectable.

    La graine est fixée pour que deux lancements donnent le même résultat.
    'zh-cn' est raccourci en 'zh' car la colonne lang est un CHAR(2).
    """
    # Import ici : les autres fonctions (nettoyage, contrat, lieu...) restent utilisables
    # sans langdetect. En revanche prepare_offer() l'appelle, donc il faut l'installer
    # (pip install langdetect) avant tout import réel.
    from langdetect import DetectorFactory, detect

    DetectorFactory.seed = 0
    try:
        return detect(text[:1000])[:2]
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Contrat, niveau, télétravail
# ---------------------------------------------------------------------------
# Part-time, Volunteer et Other n'ont pas d'équivalent dans l'ENUM : ils donnent None.
CONTRACT_MAP = {
    "internship": "stage",
    "contract": "CDD",
    "temporary": "CDD",
    "full-time": "CDI",
    # termes français, pour les futures sources en français
    "stage": "stage",
    "alternance": "alternance",
    "cdd": "CDD",
    "cdi": "CDI",
    "temps plein": "CDI",
    "freelance": "freelance",
}


def map_contract(label):
    if _is_missing(label):
        return None
    return CONTRACT_MAP.get(str(label).strip().lower())


# Échelle du plan : 0 étudiant/stage, 1 junior (0-2 ans), 2 confirmé (3-5),
# 3 senior (6-10), 4 expert/encadrement. Correspondance À VALIDER avec B.
LEVEL_MAP = {
    "internship": 0,
    "entry level": 1,
    "associate": 1,
    "mid-senior level": 2,
    "director": 3,
    "executive": 4,
}

# "3+ years of experience", "3-5 years experience", "3 ans d'expérience"
_YEARS_RE = re.compile(
    r"(\d{1,2})(?:\s*(?:-|–|to|à)\s*\d{1,2})?\s*\+?\s*(?:years?|yrs?|ans)\b"
    r"[^.\n]{0,40}?(?:experience|expérience)",
    re.IGNORECASE,
)


def level_from_years(years):
    if years <= 2:
        return 1
    if years <= 5:
        return 2
    if years <= 10:
        return 3
    return 4


def level_from_description(description):
    """Cherche « X ans d'expérience » ; prend le premier nombre trouvé."""
    match = _YEARS_RE.search(clean_text(description))
    if not match:
        return None
    return level_from_years(int(match.group(1)))


def map_level(label, description=""):
    """Niveau par dictionnaire, puis, si le champ est vide, par expression dans la description."""
    if not _is_missing(label):
        level = LEVEL_MAP.get(str(label).strip().lower())
        if level is not None:
            return level
    return level_from_description(description)


def map_remote(value):
    """1.0 -> 'oui'. Vide -> 'non' : défaut du schéma, voir docs/decisions.md (À DÉCIDER)."""
    if not _is_missing(value) and float(value) == 1.0:
        return "oui"
    return "non"


# ---------------------------------------------------------------------------
# Lieu
# ---------------------------------------------------------------------------
US_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan",
    "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey",
    "NM": "New Mexico", "NY": "New York", "NC": "North Carolina", "ND": "North Dakota",
    "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
    "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee",
    "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}
US_STATE_NAMES = set(US_STATES.values())
CA_PROVINCES = {"ON", "QC", "BC", "AB", "MB", "SK", "NS", "NB", "NL", "PE", "YT", "NT", "NU"}
_REGION_RE = re.compile(r"\b(Area|Metropolitan|Metroplex|Metro|Greater|Region)\b", re.IGNORECASE)


def parse_location(value):
    """Renvoie (ville, pays). Chaque élément vaut None quand il n'est pas identifiable.

    'New York, NY'                          -> ('New York', 'United States')
    'California, United States'             -> (None, 'United States')   état seul : pas de ville
    'Los Angeles, California, United States'-> ('Los Angeles', 'United States')
    'United States'                         -> (None, 'United States')
    'Greater Houston'                       -> (None, None)              région : on ne devine pas
    """
    text = clean_text(value)
    parts = [p.strip() for p in text.split(",") if p.strip()]
    if not parts:
        return None, None
    last = parts[-1]

    if len(parts) == 2 and last in US_STATES:  # code exact, en majuscules
        return parts[0], "United States"
    if len(parts) == 2 and last in CA_PROVINCES:
        return parts[0], "Canada"
    if last in ("United States", "United States of America"):
        if len(parts) >= 3:
            return parts[0], "United States"
        if len(parts) == 2 and parts[0] not in US_STATE_NAMES:
            return parts[0], "United States"
        return None, "United States"  # "United States" seul, ou "Texas, United States"
    if _REGION_RE.search(text):
        return None, None
    if len(parts) >= 3:  # ex. 'Lisse, South Holland, Netherlands'
        return parts[0], last
    return None, None


# ---------------------------------------------------------------------------
# Dates
# ---------------------------------------------------------------------------
def ms_to_datetime(value):
    """Millisecondes depuis 1970 -> datetime UTC sans fuseau (format DATETIME de MySQL)."""
    if _is_missing(value):
        return None
    moment = datetime.fromtimestamp(float(value) / 1000, tz=timezone.utc)
    return moment.replace(tzinfo=None)


# ---------------------------------------------------------------------------
# Une offre complète
# ---------------------------------------------------------------------------
def prepare_offer(row, source, reference_date):
    """Transforme une ligne brute du CSV en dictionnaire prêt pour job_offers.

    Renvoie (enregistrement, None) si l'offre est valide, ou (None, motif_de_rejet).
    Le statut 'doublon' n'est pas décidé ici : il faut avoir vu les autres offres,
    c'est le travail du script d'import.
    """
    if _is_missing(row.get("job_id")):
        return None, "id_manquant"
    title = clean_text(row.get("title"))
    if not title:
        return None, "titre_vide"
    description = clean_text(row.get("description"))
    if not description:
        return None, "description_vide"
    if len(description) < MIN_DESCRIPTION_LENGTH:
        return None, "description_trop_courte"

    company = clean_text(row.get("company_name")) or None
    location = row.get("location")
    city, country = parse_location(location)
    listed_at = ms_to_datetime(row.get("listed_time"))
    expiry = ms_to_datetime(row.get("expiry"))

    # Statut : la date de référence remplace la date du jour (docs/decisions.md)
    status = "expiree" if (expiry is not None and expiry < reference_date) else "publiee"

    url = row.get("job_posting_url")
    url = None if _is_missing(url) or len(str(url)) > 1000 else str(url)

    record = {
        "source": source,
        "external_id": str(int(row["job_id"])),
        "company_name": _cut(company, 255),
        "title": title[:255],
        "description": description,
        "lang": detect_lang(description),
        "contract": map_contract(row.get("formatted_work_type")),
        "level_num": map_level(row.get("formatted_experience_level"), description),
        "country": _cut(country, 100),
        "city": _cut(city, 120),
        "remote": map_remote(row.get("remote_allowed")),
        "listed_at": listed_at,
        "deadline": expiry.date() if expiry is not None else None,
        "source_url": url,
        "status": status,
        "dedupe_hash": dedupe_hash(title, company, location, description),
    }
    return record, None
