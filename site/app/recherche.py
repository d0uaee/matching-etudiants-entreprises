"""Recherche d'offres par mots-clés avec l'index FULLTEXT `ft_offers` (title, description).

Pourquoi : `LIKE '%mot%'` ne peut utiliser aucun index ; MySQL relit toutes les
descriptions. Mesuré à 50 000 offres : 21 s par recherche (docs/securite_checklist.md).
`MATCH ... AGAINST` utilise l'index FULLTEXT et répond en quelques millisecondes.

Règles :
- chaque mot devient `+mot*` : tous les mots sont exigés (comme avant), et un
  début de mot suffit (« dev » trouve « developer ») ;
- l'index ignore les mots de moins de 3 lettres (innodb_ft_min_token_size = 3)
  et ses mots vides (« the », « de »...). Ces mots ne vont pas dans MATCH, sinon
  la recherche ne renverrait rien ;
- s'il reste au moins un de ces mots (ex. « C++ », « BI »), on ajoute l'ancien
  `LIKE` sur la phrase complète, pour garder exactement le même résultat ;
- la valeur tapée par l'utilisateur reste un paramètre lié (pas d'injection).
  Seuls des caractères de mots (\\w) entrent dans l'expression MATCH, donc les
  opérateurs du mode booléen (+ - " ( ) ~ < >) tapés par l'utilisateur sont ignorés.
"""
import re

MIN_TOKEN = 3

# Liste des mots vides par défaut d'InnoDB (INFORMATION_SCHEMA.INNODB_FT_DEFAULT_STOPWORD)
STOPWORDS = {
    "a", "about", "an", "are", "as", "at", "be", "by", "com", "de", "en", "for",
    "from", "how", "i", "in", "is", "it", "la", "of", "on", "or", "that", "the",
    "this", "to", "was", "what", "when", "where", "who", "will", "with", "und", "www",
}


def condition_mots_cles(keyword, alias="jo", prefix="kw"):
    """Renvoie (condition SQL, paramètres) pour chercher `keyword` dans titre + description.

    Renvoie ("", {}) si le mot-clé est vide.
    """
    keyword = (keyword or "").strip()
    if not keyword:
        return "", {}

    words = re.findall(r"\w+", keyword.lower())
    indexed = [w for w in words if len(w) >= MIN_TOKEN and w not in STOPWORDS]
    needs_like = len(indexed) < len(words) or not words

    parts, params = [], {}
    if indexed:
        parts.append(f"MATCH ({alias}.title, {alias}.description) "
                     f"AGAINST (:{prefix}_ft IN BOOLEAN MODE)")
        params[f"{prefix}_ft"] = " ".join(f"+{w}*" for w in indexed)
    if needs_like:
        parts.append(f"({alias}.title LIKE :{prefix}_like OR {alias}.description LIKE :{prefix}_like)")
        params[f"{prefix}_like"] = f"%{keyword}%"
    return "(" + " AND ".join(parts) + ")", params
