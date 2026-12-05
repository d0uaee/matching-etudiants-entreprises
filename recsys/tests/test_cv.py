"""Tests de src/cv.py (PDF fabriqués avec reportlab ; sans base)."""
import pandas as pd
import pytest

from src import cv
from src import extract_skills as ex


def make_pdf(path, lines):
    reportlab = pytest.importorskip("reportlab.pdfgen.canvas")
    c = reportlab.Canvas(str(path))
    y = 800
    for line in lines:
        c.drawString(50, y, line)
        y -= 18
    c.save()


def test_guess_language():
    assert cv.guess_language("Ingénieur étudiant avec une expérience en stage pour les projets") == "fr"
    assert cv.guess_language("Student engineer with experience in the internship and project work") == "en"


def test_read_pdf_text(tmp_path):
    make_pdf(tmp_path / "cv.pdf", ["Skills", "Python, SQL and Docker", "Experience: data engineering internship at ACME Corp for six months"])
    assert "Python, SQL and Docker" in cv.read_pdf_text(tmp_path / "cv.pdf")


def test_scanned_cv_raises_clear_error(tmp_path):
    make_pdf(tmp_path / "vide.pdf", [])                  # une page sans aucun texte, comme un scan
    with pytest.raises(cv.ScannedCvError):
        cv.read_pdf_text(tmp_path / "vide.pdf")


def test_extract_text_uses_language_index():
    index = ex.AliasIndex(pd.DataFrame([("python", 1, 0)], columns=["alias", "skill_id", "ambiguous"]))

    class Nlp:
        def pipe(self, texts, batch_size=64):
            from types import SimpleNamespace
            import re
            for t in texts:
                yield [SimpleNamespace(lemma_=w, is_space=False) for w in re.findall(r"[a-z0-9+#]+", t)]

    found = cv.extract_text("Skills: Python and the experience with the project", {"en": index, "fr": index}, {"en": Nlp(), "fr": Nlp()})
    assert found == {1: 1.0}
