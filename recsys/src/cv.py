"""Compétences détectées dans un CV déposé (plan A5, point 7).

En simple : l'étudiant dépose un CV en PDF. On en lit le texte, on y cherche les compétences avec le même
dictionnaire que pour les offres, et on écrit des SUGGESTIONS dans la table cv_suggestions. Le site (B) les
montre à l'étudiant, qui accepte ou refuse chacune (colonne `decision`, qui n'est jamais écrasée ici).

Un CV scanné (une image sans texte) n'est pas pris en charge dans cette première version : la fonction lève
l'erreur ScannedCvError, et le site affiche un message clair.

    python -m src.cv fichier.pdf                                  # montre les compétences trouvées, n'écrit rien
    python -m src.cv fichier.pdf --cv-file-id 7                   # écrit dans cv_suggestions pour ce CV
    python -m src.cv --pending --uploads-dir chemin/des/CV        # traite tous les cv_files.needs_extraction = 1
"""
import argparse
import re
from pathlib import Path

from src import extract_skills as ex

MIN_TEXT_CHARS = 80          # en dessous : le PDF est probablement une image (CV scanné)
FRENCH_WORDS = {"le", "la", "les", "des", "du", "de", "et", "un", "une", "en", "avec", "pour", "dans", "sur", "au", "aux",
                "compétences", "expérience", "formation", "stage", "projet", "langues", "ingénieur", "étudiant"}
ENGLISH_WORDS = {"the", "and", "of", "to", "in", "with", "for", "on", "at", "skills", "experience", "education", "internship",
                 "project", "languages", "engineer", "student", "work"}


class ScannedCvError(ValueError):
    """Le PDF ne contient pas de texte lisible (probablement un scan)."""


def read_pdf_text(path):
    """Lit le texte d'un CV en PDF.

    Args:
        path: chemin du fichier PDF.

    Returns:
        Le texte, espaces nettoyés.

    Raises:
        ScannedCvError: si le PDF n'a presque pas de texte (CV scanné : non pris en charge).
    """
    from pypdf import PdfReader
    reader = PdfReader(str(path))
    text = "\n".join((page.extract_text() or "") for page in reader.pages)
    text = re.sub(r"[ \t]+", " ", text).strip()
    if len(text) < MIN_TEXT_CHARS:
        raise ScannedCvError("Ce CV ne contient pas de texte lisible (scan ou image). Dépose un PDF créé depuis un traitement de texte.")
    return text


def guess_language(text):
    """Devine la langue d'un texte (« fr » ou « en ») en comptant les mots courants de chaque langue.

    Args:
        text: texte du CV.
    """
    words = re.findall(r"[a-zàâçéèêëîïôûùüÿœ]+", text.lower())
    fr = sum(w in FRENCH_WORDS for w in words)
    en = sum(w in ENGLISH_WORDS for w in words)
    return "fr" if fr > en else "en"


def extract_text(text, indexes, nlps):
    """{skill_id: confiance}. Dans un CV, « souhaitee »/« requise » n'ont pas de sens : seule la présence compte."""
    lang = guess_language(text)
    return {skill_id: 1.0 for skill_id in ex.extract_offer(text, indexes[lang], nlps[lang])}


def extract_from_cv(path, indexes=None, nlps=None):
    """Compétences d'un CV PDF : {skill_id: confiance}."""
    return extract_text(read_pdf_text(path), indexes or ex.load_indexes(), nlps or ex.load_models())


def save_suggestions(engine, cv_file_id, profile_id, skills):
    """Remplace les suggestions encore « en_attente » de ce CV ; ne touche jamais aux choix déjà faits par l'étudiant."""
    from sqlalchemy import text
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM cv_suggestions WHERE cv_file_id = :c AND decision = 'en_attente'"), {"c": cv_file_id})
        decided = {r[0] for r in conn.execute(text("SELECT skill_id FROM cv_suggestions WHERE cv_file_id = :c"), {"c": cv_file_id})}
        rows = [{"c": cv_file_id, "p": profile_id, "s": s, "k": float(conf)} for s, conf in skills.items() if s not in decided]
        if rows:
            conn.execute(text("INSERT INTO cv_suggestions (cv_file_id, profile_id, skill_id, confidence) VALUES (:c, :p, :s, :k)"), rows)
        conn.execute(text("UPDATE cv_files SET needs_extraction = 0 WHERE id = :c"), {"c": cv_file_id})
    return len(rows)


def run_pending(engine, uploads_dir, log=print):
    """Traite tous les CV en attente (cv_files.needs_extraction = 1) : extrait leurs compétences et écrit des suggestions.

    Un CV scanné est marqué traité (le site affiche le message) pour ne pas être relu sans cesse ; un fichier absent est signalé.

    Args:
        engine: connexion SQLAlchemy à la base.
        uploads_dir: dossier où le site range les CV déposés.
        log: fonction d'affichage des messages.
    """
    from sqlalchemy import text
    with engine.connect() as conn:
        files = conn.execute(text("SELECT id, profile_id, stored_name FROM cv_files WHERE needs_extraction = 1")).all()
    indexes, nlps = ex.load_indexes(), ex.load_models()
    for cv_id, profile_id, stored_name in files:
        try:
            skills = extract_from_cv(Path(uploads_dir) / stored_name, indexes, nlps)
        except ScannedCvError as error:
            log(f"CV {cv_id} : {error}")
            with engine.begin() as conn:       # on le marque traité pour ne pas le relire sans cesse ; le site affiche le message
                conn.execute(text("UPDATE cv_files SET needs_extraction = 0 WHERE id = :c"), {"c": cv_id})
            continue
        except FileNotFoundError:
            log(f"CV {cv_id} : fichier {stored_name} introuvable dans {uploads_dir}")
            continue
        log(f"CV {cv_id} : {save_suggestions(engine, cv_id, profile_id, skills)} suggestions")
    log(f"{len(files)} CV traités")


def main(argv=None):
    """Point d'entrée : montre les compétences d'un PDF, les écrit pour un CV (`--cv-file-id`) ou traite tous les CV en attente (`--pending`).
    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`).
    """
    p = argparse.ArgumentParser(description="Compétences détectées dans un CV")
    p.add_argument("pdf", nargs="?")
    p.add_argument("--cv-file-id", type=int)
    p.add_argument("--pending", action="store_true")
    p.add_argument("--uploads-dir")
    args = p.parse_args(argv)
    from src.db import get_engine
    engine = get_engine()
    if args.pending:
        if not args.uploads_dir:
            raise SystemExit("--pending demande --uploads-dir (le dossier où le site range les CV)")
        run_pending(engine, args.uploads_dir)
        return
    if not args.pdf:
        raise SystemExit("Donne le chemin d'un PDF, ou utilise --pending")
    skills = extract_from_cv(args.pdf)
    labels = ex.skill_labels(engine)
    print(f"{len(skills)} compétences trouvées :")
    for skill_id in skills:
        print("  -", labels.get(skill_id, skill_id))
    if args.cv_file_id:
        from sqlalchemy import text
        with engine.connect() as conn:
            profile_id = conn.execute(text("SELECT profile_id FROM cv_files WHERE id = :c"), {"c": args.cv_file_id}).scalar()
        print(f"{save_suggestions(engine, args.cv_file_id, profile_id, skills)} suggestions écrites")


if __name__ == "__main__":
    main()
