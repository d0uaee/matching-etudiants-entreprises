"""Tests du CV généré en PDF (app/cv/pdf.py et route /cv/generer-pdf).

Le texte du PDF est relu avec la bibliothèque standard uniquement :
ReportLab compresse chaque page (ASCII85 puis Flate) et écrit le texte
entre parenthèses avant l'opérateur Tj, avec l'encodage Windows-1252.
"""
import base64
import datetime as dt
import re
import zlib

from werkzeug.security import generate_password_hash

from app.cv.pdf import build_cv_pdf
from app.db import execute, query_one

EMAIL = "cv_pdf_test@exemple.com"
MDP = "mdp1234567"


# --- Lecture du texte d'un PDF -------------------------------------------------

def _unescape(raw):
    out, i = bytearray(), 0
    while i < len(raw):
        c = raw[i]
        if c == 0x5C:                                   # antislash
            nxt = raw[i + 1:i + 2]
            if nxt and nxt.isdigit():
                m = re.match(rb"[0-7]{1,3}", raw[i + 1:])
                out.append(int(m.group(), 8)); i += 1 + len(m.group()); continue
            out += {b"n": b"\n", b"r": b"\r", b"t": b"\t"}.get(nxt, nxt); i += 2; continue
        out.append(c); i += 1
    return bytes(out)


def pdf_text(data):
    parts = []
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        chunk = m.group(1).strip()
        try:
            if chunk.endswith(b"~>"):
                chunk = base64.a85decode(chunk[:-2])
            chunk = zlib.decompress(chunk)
        except Exception:
            continue
        for s in re.findall(rb"\(((?:\\.|[^\\)])*)\)\s*Tj", chunk, re.S):
            parts.append(_unescape(s).decode("cp1252"))
    return " ".join(parts)


def page_count(data):
    return len(re.findall(rb"/Type /Page\b", data))


# --- Données ------------------------------------------------------------------

def _profile(**extra):
    p = {"full_name": "Inès Benjelloun", "city": "Meknès", "country": "Maroc",
         "summary": "Élève ingénieure passionnée par la data.", "target_type": "stage",
         "contract_prefs": "stage,CDI", "level_num": 0, "remote_pref": "hybride",
         "radius_km": 50, "availability_date": dt.date(2027, 2, 1)}
    p.update(extra)
    return p


SKILLS = [{"label": "Python", "level": 5}, {"label": "SQL", "level": 3}, {"label": "Docker", "level": 1}]
LANGS = [{"lang_code": "fr", "level_cecrl": 6}, {"lang_code": "en", "level_cecrl": 5}]
OCCS = [{"label": "scientifique des données"}, {"label": "ingénieur logiciel"}]
EXPS = [
    {"kind": "experience", "title": "Stagiaire data", "organization": "Société Œuvre & Cie",
     "start_date": dt.date(2025, 7, 1), "end_date": dt.date(2025, 9, 30),
     "description": "- Pipeline de données\n• Tableau de bord"},
    {"kind": "projet", "title": "Plateforme de recommandation", "organization": "ENSAM",
     "start_date": dt.date(2026, 9, 1), "end_date": None, "description": ""},
    {"kind": "formation", "title": "Cycle ingénieur", "organization": "ENSAM Meknès",
     "start_date": dt.date(2022, 9, 1), "end_date": None, "description": None},
]


def _build(profile=None, skills=SKILLS, langs=LANGS, exps=EXPS, occs=OCCS, photo=None):
    return build_cv_pdf(profile or _profile(), skills, langs, exps, occs,
                        "ines@exemple.com", photo).getvalue()


# --- Contenu et mise en page --------------------------------------------------

def test_pdf_a4_avec_toutes_les_sections():
    data = _build()
    assert data.startswith(b"%PDF")
    assert re.search(rb"/MediaBox \[\s*0 0 595\.27\d* 841\.88\d*\s*\]", data)   # A4
    text = pdf_text(data)
    assert "INÈS BENJELLOUN" in text and "Meknès, Maroc" in text and "ines@exemple.com" in text
    for section in ("PROFIL PROFESSIONNEL", "OBJECTIF PROFESSIONNEL", "EXPÉRIENCE PROFESSIONNELLE",
                    "PROJETS", "COMPÉTENCES CLÉS", "FORMATION", "LANGUES"):
        assert section in text, section
    assert "Scientifique des données" in text            # intitulé sous le nom (majuscule)
    assert "Stage, CDI" in text and "à partir du 01/02/2027" in text
    assert "Hybride, jusqu'à 50 km autour de Meknès" in text
    assert "Maîtrise avancée" in text and "Bonne maîtrise" in text and "Notions" in text
    assert "Maîtrise (C2)" in text and "Courant (C1)" in text
    assert "juil. 2025 – sept. 2025" in text and "Depuis sept. 2026" in text
    assert "Pipeline de données" in text and "Tableau de bord" in text   # puces de l'étudiant retirées
    assert "• Tableau" not in text
    assert "None" not in text


def test_aucune_section_vide_ni_inventee():
    data = _build(_profile(summary=None, contract_prefs=None, level_num=None, remote_pref="indifferent",
                           radius_km=None, availability_date=None, city=None, country=None),
                  skills=[], langs=[], exps=[], occs=[])
    text = pdf_text(data)
    assert "INÈS BENJELLOUN" in text and "ines@exemple.com" in text
    for absent in ("PROFIL", "EXPÉRIENCE", "PROJETS", "COMPÉTENCES", "FORMATION", "LANGUES",
                   "CERTIFICATIONS", "Postes visés", "Mobilité", "None"):
        assert absent not in text, absent
    assert "Contrat recherché" in text                     # seul le type de contrat est connu


def test_nom_absent_remplace_par_le_courriel():
    text = pdf_text(_build(_profile(full_name=None)))
    assert "INES@EXEMPLE.COM" in text


def test_texte_utilisateur_echappe_et_caracteres_speciaux():
    data = _build(_profile(summary="R&D <b>gras</b> 1 < 2 — « guillemets » œ € ’ 😀 ≥ 中"))
    text = re.sub(r"\s+", "", pdf_text(data))   # ReportLab découpe parfois la ligne en morceaux
    assert "R&D<b>gras</b>1<2" in text            # affiché tel quel, pas interprété comme balise
    assert "—«guillemets»œ€’" in text             # caractères du français conservés
    assert "😀" not in text and "中" not in text   # non affichables : retirés sans erreur


def test_pagination_cv_long():
    long_exps = [dict(EXPS[0], title=f"Mission {i}", description="- ligne\n" * 8,
                      start_date=dt.date(2010 + i, 1, 1), end_date=dt.date(2010 + i, 12, 1))
                 for i in range(14)]
    data = _build(exps=long_exps)
    assert page_count(data) >= 2
    text = pdf_text(data)
    assert "Inès Benjelloun — page 1 / " in text
    assert "Mission 13" in text and "Mission 0" in text


def test_cv_court_sans_pied_de_page():
    data = _build()
    assert page_count(data) == 1
    assert "page 1 / 1" not in pdf_text(data)


# --- Photo ----------------------------------------------------------------------

def _jpeg(path):
    from PIL import Image
    Image.new("RGB", (300, 400), (120, 130, 150)).save(path, "JPEG")


def test_photo_valide_incluse(tmp_path):
    img = tmp_path / "p.jpg"; _jpeg(img)
    assert b"/Subtype /Image" in _build(photo=str(img))


def test_photo_absente_ou_cassee_ignoree(tmp_path):
    bad = tmp_path / "cassee.jpg"; bad.write_bytes(b"\xff\xd8\xff\xe0 pas une image")
    for path in (None, str(tmp_path / "introuvable.jpg"), str(bad)):
        data = _build(photo=path)
        assert b"/Subtype /Image" not in data
        assert "INÈS BENJELLOUN" in pdf_text(data)


# --- Route ----------------------------------------------------------------------

def _cleanup():
    execute("DELETE FROM users WHERE email = :e", e=EMAIL)


def setup_function():
    _cleanup()


def teardown_function():
    _cleanup()


def _login(client, role="candidat"):
    execute("INSERT INTO users (email, password_hash, role, email_verified, is_active) "
            "VALUES (:e, :h, :r, 1, 1)", e=EMAIL, h=generate_password_hash(MDP), r=role)
    client.post("/auth/connexion", data={"email": EMAIL, "password": MDP}, follow_redirects=True)
    return query_one("SELECT id FROM users WHERE email = :e", e=EMAIL)["id"]


def test_route_genere_le_cv_du_profil(client):
    uid = _login(client)
    execute("UPDATE candidate_profiles SET full_name = 'Zoé Route', city = 'Fès', "
            "photo_path = 'photo_introuvable.jpg' WHERE user_id = :u", u=uid)
    execute("INSERT INTO profile_experiences (profile_id, kind, title, organization) "
            "SELECT id, 'formation', 'Master Données', 'Université Test' FROM candidate_profiles "
            "WHERE user_id = :u", u=uid)
    r = client.get("/cv/generer-pdf")
    assert r.status_code == 200
    assert r.mimetype == "application/pdf"
    assert "attachment" in r.headers["Content-Disposition"]
    text = pdf_text(r.data)
    assert "ZOÉ ROUTE" in text and "Fès" in text and EMAIL in text
    assert "Master Données" in text and "FORMATION" in text
    assert b"/Subtype /Image" not in r.data          # photo enregistrée mais fichier absent


def test_route_reservee_aux_candidats(client):
    _login(client, role="entreprise")
    assert client.get("/cv/generer-pdf").status_code == 403
