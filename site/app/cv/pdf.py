"""Génération du CV au format PDF (A4) à partir des données réelles du profil.

Mise en page sobre, lisible par les logiciels de recrutement (ATS) :
nom en grand, coordonnées sur une ligne, photo en haut à droite si elle existe,
sections séparées par un filet fin, dates alignées à droite.

Règles :
- On n'affiche que ce que l'étudiant a saisi : pas de section vide, rien d'inventé.
- Tout texte saisi par l'utilisateur est échappé (ReportLab interprète < et &).
- La photo n'est affichée que si le fichier existe et se décode correctement.
- Le texte reste du vrai texte (sélectionnable), en Helvetica, police standard
  des PDF dont l'encodage couvre tous les caractères du français (é, ç, œ, «, €…).

Point d'entrée : build_cv_pdf(...) qui renvoie un io.BytesIO.
"""
import io
import os
import unicodedata
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    Flowable, HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer,
    Table, TableStyle,
)

# ---------------------------------------------------------------------------
# Charte : blanc, texte gris anthracite, titres bleu marine. Aucune autre couleur.
# ---------------------------------------------------------------------------
NAVY = colors.HexColor("#172B4D")     # nom, titres de section, filets
TEXT = colors.HexColor("#1F2937")     # texte courant
MUTED = colors.HexColor("#4B5563")    # dates, coordonnées, mentions secondaires

PAGE_W, PAGE_H = A4
MARGIN_X = 1.9 * cm - 6   # + FRAME_PAD = marge visible de 1,9 cm
MARGIN_TOP = 1.6 * cm
MARGIN_BOTTOM = 1.7 * cm
FRAME_PAD = 6        # marge intérieure ajoutée par ReportLab autour du cadre de texte
CONTENT_W = PAGE_W - 2 * MARGIN_X - 2 * FRAME_PAD   # largeur réellement disponible
PHOTO_SIZE = 2.7 * cm
INDENT = 11          # retrait du texte après la puce « • »
DATE_COL_W = 3.6 * cm

# ---------------------------------------------------------------------------
# Libellés (valeurs stockées en base -> texte du CV)
# ---------------------------------------------------------------------------
LANG_NAMES = {
    "fr": "Français", "en": "Anglais", "ar": "Arabe", "es": "Espagnol",
    "de": "Allemand", "it": "Italien", "pt": "Portugais", "zh": "Chinois",
    "ja": "Japonais", "ru": "Russe", "nl": "Néerlandais", "tz": "Amazighe",
}
CECRL = {1: ("A1", "Débutant"), 2: ("A2", "Élémentaire"), 3: ("B1", "Intermédiaire"),
         4: ("B2", "Avancé"), 5: ("C1", "Courant"), 6: ("C2", "Maîtrise")}
LEVEL_LABELS = ["Étudiant(e)", "Junior", "Confirmé(e)", "Senior", "Expert(e)"]
TARGET_LABELS = {"stage": "Stage", "alternance": "Alternance", "emploi": "Emploi"}
CONTRACT_LABELS = {"stage": "Stage", "alternance": "Alternance", "CDD": "CDD",
                   "CDI": "CDI", "freelance": "Freelance"}
REMOTE_LABELS = {"oui": "Télétravail complet", "hybride": "Hybride", "non": "Sur site"}
MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin",
          "juil.", "août", "sept.", "oct.", "nov.", "déc."]
# Niveaux de compétence (1 à 5) regroupés, sans jauge ni barre de progression
SKILL_GROUPS = [((4, 5), "Maîtrise avancée"), ((3,), "Bonne maîtrise"), ((1, 2), "Notions")]


# ---------------------------------------------------------------------------
# Texte
# ---------------------------------------------------------------------------
def _clean(value):
    """Remplace les caractères que la police standard ne sait pas afficher
    (hors encodage Windows-1252) par leur forme de base, sinon les retire.
    Les caractères du français sont tous dans cet encodage : ils restent intacts."""
    if value is None:
        return ""
    out = []
    for ch in str(value):
        try:
            ch.encode("cp1252")
            out.append(ch)
        except UnicodeEncodeError:
            out.append(unicodedata.normalize("NFKD", ch).encode("cp1252", "ignore").decode("cp1252"))
    return "".join(out).strip()


def _safe(value):
    """Texte utilisateur -> texte sûr pour un Paragraph : nettoyé puis échappé
    (sinon ReportLab lit <, > et & comme du balisage)."""
    return escape(_clean(value))


def _lines(text):
    """Découpe une description en lignes, sans les puces que l'étudiant a tapées."""
    result = []
    for line in (text or "").splitlines():
        line = line.strip().lstrip("-•*–·").strip()
        if line:
            result.append(line)
    return result


def _cap(label):
    """Première lettre en majuscule (les libellés ESCO sont en minuscules)."""
    label = (label or "").strip()
    return label[:1].upper() + label[1:]


def _month_year(d):
    return f"{MONTHS[d.month - 1]} {d.year}"


def _period(start, end):
    if start and end:
        return f"{_month_year(start)} – {_month_year(end)}"
    if start:
        return f"Depuis {_month_year(start)}"
    if end:
        return _month_year(end)
    return ""


# ---------------------------------------------------------------------------
# Styles
# ---------------------------------------------------------------------------
def _styles():
    base = dict(fontName="Helvetica", textColor=TEXT)
    return {
        "name": ParagraphStyle("name", fontName="Helvetica-Bold", fontSize=25, leading=29,
                               textColor=NAVY, spaceAfter=2),
        "headline": ParagraphStyle("headline", fontName="Helvetica", fontSize=11.5, leading=15,
                                   textColor=NAVY, spaceAfter=4),
        "contact": ParagraphStyle("contact", fontSize=9.3, leading=13, textColor=MUTED, spaceBefore=3,
                                  fontName="Helvetica"),
        "section": ParagraphStyle("section", fontName="Helvetica-Bold", fontSize=11.5, leading=14,
                                  textColor=NAVY, spaceBefore=13, spaceAfter=3),
        "body": ParagraphStyle("body", fontSize=9.6, leading=13.4, **base),
        "entry": ParagraphStyle("entry", fontName="Helvetica-Bold", fontSize=10, leading=13.4,
                                textColor=TEXT, leftIndent=INDENT, bulletIndent=0,
                                bulletFontName="Helvetica-Bold"),
        "date": ParagraphStyle("date", fontSize=9.3, leading=13.4, textColor=MUTED,
                               fontName="Helvetica", alignment=TA_RIGHT),
        "detail": ParagraphStyle("detail", fontSize=9.4, leading=12.8, leftIndent=INDENT + 8,
                                 firstLineIndent=-8, **base),
        "sub": ParagraphStyle("sub", fontSize=9.4, leading=12.8, leftIndent=INDENT,
                              textColor=MUTED, fontName="Helvetica"),
        "item": ParagraphStyle("item", fontSize=9.6, leading=13.4, leftIndent=INDENT,
                               bulletIndent=0, **base),
        "footer": ParagraphStyle("footer", fontSize=8, textColor=MUTED, fontName="Helvetica"),
    }


# ---------------------------------------------------------------------------
# Photo : recadrée au centre (sans déformation), coins arrondis
# ---------------------------------------------------------------------------
def _valid_photo(path):
    """Renvoie un ImageReader si la photo existe et se décode, sinon None."""
    if not path or not os.path.isfile(path):
        return None
    try:
        img = ImageReader(path)
        w, h = img.getSize()
        img.getRGBData()            # force le décodage complet : un fichier abîmé échoue ici
        return img if w > 0 and h > 0 else None
    except Exception:
        return None


class _Photo(Flowable):
    def __init__(self, img, size, radius=6):
        super().__init__()
        self.img, self.size, self.radius = img, size, radius
        self.width = self.height = size

    def draw(self):
        c = self.canv
        iw, ih = self.img.getSize()
        scale = max(self.size / iw, self.size / ih)          # « cover » : remplit le carré
        dw, dh = iw * scale, ih * scale
        c.saveState()
        path = c.beginPath()
        path.roundRect(0, 0, self.size, self.size, self.radius)
        c.clipPath(path, stroke=0, fill=0)
        c.drawImage(self.img, (self.size - dw) / 2, (self.size - dh) / 2, dw, dh, mask="auto")
        c.restoreState()


# ---------------------------------------------------------------------------
# Pagination : « Nom — page x / y » en pied de page, seulement si plusieurs pages
# ---------------------------------------------------------------------------
def _numbered_canvas(owner_name):
    class NumberedCanvas(rl_canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._pages = []

        def showPage(self):
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._pages)
            for state in self._pages:
                self.__dict__.update(state)
                if total > 1:
                    self.setFont("Helvetica", 8)
                    self.setFillColor(MUTED)
                    self.drawRightString(PAGE_W - MARGIN_X - FRAME_PAD, 0.9 * cm,
                                         f"{owner_name} — page {self._pageNumber} / {total}")
                super().showPage()
            super().save()

    return NumberedCanvas


# ---------------------------------------------------------------------------
# Blocs
# ---------------------------------------------------------------------------
def _heading(title, s):
    return [Paragraph(escape(title.upper()), s["section"]),
            HRFlowable(width="100%", thickness=0.7, color=NAVY, spaceBefore=0, spaceAfter=5)]


def _section(title, blocks, s):
    """Titre + filet, puis les blocs. Le titre reste collé au premier bloc
    (jamais de titre seul en bas de page)."""
    if not blocks:
        return []
    first = KeepTogether(_heading(title, s) + list(blocks[0]))
    return [first] + [KeepTogether(list(b)) for b in blocks[1:]]


def _entry(title_html, date_text, s, details=(), sub=None):
    """Une ligne « • Titre | Organisation ......... date » puis ses détails."""
    left = Paragraph(title_html, s["entry"], bulletText="•")
    if date_text:
        row = Table([[left, Paragraph(escape(date_text), s["date"])]],
                    colWidths=[CONTENT_W - DATE_COL_W, DATE_COL_W])
    else:
        row = Table([[left]], colWidths=[CONTENT_W])
    row.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
    ]))
    block = [row]
    if sub:
        block.append(Paragraph(sub, s["sub"]))
    block += [Paragraph(f"-&nbsp;&nbsp;{_safe(d)}", s["detail"]) for d in details]
    block.append(Spacer(1, 6))
    return block


def _experience_blocks(items, s):
    blocks = []
    for e in items:
        title = f"{_safe(e['title'])}"
        if e.get("organization"):
            title += f" <font name='Helvetica'>|</font> {_safe(e['organization'])}"
        blocks.append(_entry(title, _period(e.get("start_date"), e.get("end_date")), s,
                             details=_lines(e.get("description"))))
    return blocks


def _sort_experiences(experiences):
    """En cours d'abord, puis du plus récent au plus ancien ; sans date à la fin."""
    def key(e):
        start, end = e.get("start_date"), e.get("end_date")
        current = 1 if (start and not end) else 0
        latest = end or start
        return (latest is not None, current, latest.toordinal() if latest else 0)
    return sorted(experiences, key=key, reverse=True)


# ---------------------------------------------------------------------------
# Construction du document
# ---------------------------------------------------------------------------
def build_cv_pdf(profile, skills, languages, experiences, occupations, email, photo_path=None):
    """Construit le CV et renvoie un io.BytesIO positionné au début.

    profile      : ligne candidate_profiles (dict)
    skills       : [{label, level}]           languages : [{lang_code, level_cecrl}]
    experiences  : lignes profile_experiences  occupations : [{label}] dans l'ordre de priorité
    email        : courriel du compte          photo_path : chemin absolu ou None
    """
    s = _styles()
    name = (profile.get("full_name") or "").strip() or email
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=MARGIN_X, rightMargin=MARGIN_X,
        topMargin=MARGIN_TOP, bottomMargin=MARGIN_BOTTOM,
        title=f"CV — {name}", author=name, subject="Curriculum vitae",
        creator="Plateforme Matching Étudiants–Entreprises",
    )
    story = []

    # ----- En-tête : nom, intitulé, coordonnées, photo éventuelle -----
    head = [Paragraph(_safe(name).upper(), s["name"])]
    if occupations:
        head.append(Paragraph(_safe(_cap(occupations[0]["label"])), s["headline"]))
    contact = [x for x in (", ".join(filter(None, [profile.get("city"), profile.get("country")])), email) if x]
    head.append(Paragraph("&nbsp;&nbsp;•&nbsp;&nbsp;".join(_safe(c) for c in contact), s["contact"]))

    photo = _valid_photo(photo_path)
    if photo:
        gap = 0.6 * cm
        header = Table([[head, _Photo(photo, PHOTO_SIZE)]],
                       colWidths=[CONTENT_W - PHOTO_SIZE - gap, PHOTO_SIZE + gap])
        header.setStyle(TableStyle([
            ("VALIGN", (0, 0), (0, 0), "MIDDLE"), ("VALIGN", (1, 0), (1, 0), "TOP"),
            ("ALIGN", (1, 0), (1, 0), "RIGHT"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ]))
        story.append(header)
    else:
        story.extend(head)
    story.append(HRFlowable(width="100%", thickness=1.3, color=NAVY, spaceBefore=10, spaceAfter=2))

    # ----- Profil professionnel -----
    summary = (profile.get("summary") or "").strip()
    if summary:
        text = "<br/>".join(_safe(l) for l in summary.splitlines() if l.strip())
        story += _section("Profil professionnel", [[Paragraph(text, s["body"])]], s)

    # ----- Objectif : postes visés, contrat, disponibilité, mobilité -----
    goal = []
    if occupations:
        goal.append(("Postes visés", ", ".join(_cap(o["label"]) for o in occupations if o.get("label"))))
    contracts = [c for c in (profile.get("contract_prefs") or "").split(",") if c]
    target = TARGET_LABELS.get(profile.get("target_type") or "")
    if contracts:
        goal.append(("Contrat recherché", ", ".join(CONTRACT_LABELS.get(c, c) for c in contracts)))
    elif target:
        goal.append(("Contrat recherché", target))
    if profile.get("availability_date"):
        goal.append(("Disponibilité", f"à partir du {profile['availability_date'].strftime('%d/%m/%Y')}"))
    if profile.get("level_num") is not None and 0 <= int(profile["level_num"]) < len(LEVEL_LABELS):
        goal.append(("Niveau", LEVEL_LABELS[int(profile["level_num"])]))
    mobility = []
    if profile.get("remote_pref") in REMOTE_LABELS:
        mobility.append(REMOTE_LABELS[profile["remote_pref"]])
    if profile.get("radius_km") and profile.get("city"):
        mobility.append(f"jusqu'à {int(profile['radius_km'])} km autour de {profile['city']}")
    if mobility:
        goal.append(("Mobilité", ", ".join(mobility)))
    if goal:
        story += _section("Objectif professionnel", [[
            Paragraph(f"<b>{escape(k)} :</b> {_safe(v)}", s["item"], bulletText="•") for k, v in goal
        ]], s)

    # ----- Expériences, projets, formation -----
    ordered = _sort_experiences(experiences)
    jobs = [e for e in ordered if (e.get("kind") or "experience") == "experience"]
    projects = [e for e in ordered if e.get("kind") == "projet"]
    studies = [e for e in ordered if e.get("kind") == "formation"]
    story += _section("Expérience professionnelle", _experience_blocks(jobs, s), s)
    story += _section("Projets", _experience_blocks(projects, s), s)

    # ----- Compétences : regroupées par niveau, sans jauge -----
    skill_lines = []
    for levels, label in SKILL_GROUPS:
        names = sorted({sk["label"] for sk in skills if sk.get("label") and (sk.get("level") or 3) in levels},
                       key=str.lower)
        if names:
            skill_lines.append(Paragraph(f"<b>{label} :</b> {_safe(', '.join(names))}",
                                         s["item"], bulletText="•"))
    if skill_lines:
        story += _section("Compétences clés", [skill_lines], s)

    story += _section("Formation", _experience_blocks(studies, s), s)

    # ----- Langues -----
    lang_lines = []
    for l in languages:
        code = (l.get("lang_code") or "").lower()
        label = LANG_NAMES.get(code, code.upper())
        level = CECRL.get(l.get("level_cecrl"))
        text = f"<b>{_safe(label)} :</b>"
        if level:
            text += f" {level[1]} ({level[0]})"
        lang_lines.append(Paragraph(text, s["item"], bulletText="•"))
    if lang_lines:
        story += _section("Langues", [lang_lines], s)

    doc.build(story, canvasmaker=_numbered_canvas(_clean(name)))
    buf.seek(0)
    return buf
