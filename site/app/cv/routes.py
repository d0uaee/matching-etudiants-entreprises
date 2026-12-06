import io
import os
import uuid

from flask import (
    render_template, redirect, url_for, flash, request,
    send_from_directory, abort, current_app, send_file,
)
from flask_login import login_required, current_user
from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileRequired, FileAllowed
from wtforms import SubmitField
from sqlalchemy import text

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, HRFlowable, Table, TableStyle, Image as RLImage,
)

from app.cv import bp
from app.db import query_one, query_all, engine
from app.security import role_required


class UploadCVForm(FlaskForm):
    cv_file = FileField(
        "CV (PDF, max 5 Mo)",
        validators=[FileRequired(), FileAllowed(["pdf"], "PDF uniquement.")],
    )
    submit = SubmitField("Déposer le CV")


def _get_profile_id(user_id):
    row = query_one(
        "SELECT id FROM candidate_profiles WHERE user_id = :uid", uid=user_id
    )
    return row["id"] if row else None


def _owns_cv(cv_id, profile_id):
    return query_one(
        "SELECT id FROM cv_files WHERE id = :cid AND profile_id = :pid",
        cid=cv_id, pid=profile_id,
    ) is not None


def _pdf_magic(file_storage):
    header = file_storage.read(4)
    file_storage.seek(0)
    return header == b"%PDF"


# ---------------------------------------------------------------------------
# Page principale : liste des CVs + suggestions en attente
# ---------------------------------------------------------------------------

@bp.route("/")
@login_required
@role_required("candidat")
def index():
    pid = _get_profile_id(current_user.id)
    if pid is None:
        flash("Créez votre profil avant de déposer un CV.", "info")
        return redirect(url_for("profile.index"))

    cvs = query_all(
        "SELECT id, stored_name, original_name, size_bytes, uploaded_at, needs_extraction "
        "FROM cv_files WHERE profile_id = :pid ORDER BY uploaded_at DESC",
        pid=pid,
    )
    suggestions = query_all(
        "SELECT cs.id, cs.cv_file_id, cs.skill_id, cs.confidence, cs.decision, cs.created_at, "
        "       COALESCE(sr.label_fr, sr.label_en) AS skill_label, "
        "       cf.original_name AS cv_name "
        "FROM cv_suggestions cs "
        "JOIN skills_ref sr ON sr.id = cs.skill_id "
        "JOIN cv_files cf ON cf.id = cs.cv_file_id "
        "WHERE cs.profile_id = :pid "
        "ORDER BY cs.cv_file_id DESC, cs.confidence DESC",
        pid=pid,
    )
    form = UploadCVForm()
    return render_template(
        "cv/index.html",
        cvs=cvs,
        suggestions=suggestions,
        form=form,
    )


# ---------------------------------------------------------------------------
# Dépôt d'un CV
# ---------------------------------------------------------------------------

@bp.route("/deposer", methods=["POST"])
@login_required
@role_required("candidat")
def deposer():
    form = UploadCVForm()
    if not form.validate_on_submit():
        for field_errors in form.errors.values():
            for err in field_errors:
                flash(err, "danger")
        return redirect(url_for("cv.index"))

    pid = _get_profile_id(current_user.id)
    if pid is None:
        flash("Profil introuvable.", "danger")
        return redirect(url_for("profile.index"))

    f = form.cv_file.data

    if not _pdf_magic(f):
        flash("Le fichier n'est pas un PDF valide.", "danger")
        return redirect(url_for("cv.index"))

    stored_name = uuid.uuid4().hex + ".pdf"
    upload_folder = current_app.config["CV_UPLOAD_FOLDER"]
    os.makedirs(upload_folder, exist_ok=True)
    dest = os.path.join(upload_folder, stored_name)
    f.save(dest)
    size_bytes = os.path.getsize(dest)

    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO cv_files (profile_id, stored_name, original_name, size_bytes) "
            "VALUES (:pid, :sn, :on, :sz)"
        ), {
            "pid": pid,
            "sn": stored_name,
            "on": f.filename[:255] if f.filename else None,
            "sz": size_bytes,
        })

    flash("CV déposé avec succès.", "success")
    return redirect(url_for("cv.index"))


# ---------------------------------------------------------------------------
# Téléchargement d'un CV (propriétaire uniquement)
# ---------------------------------------------------------------------------

@bp.route("/<stored_name>")
@login_required
@role_required("candidat")
def telecharger(stored_name):
    pid = _get_profile_id(current_user.id)
    if pid is None:
        abort(403)

    row = query_one(
        "SELECT stored_name, original_name FROM cv_files "
        "WHERE stored_name = :sn AND profile_id = :pid",
        sn=stored_name, pid=pid,
    )
    if row is None:
        abort(404)

    upload_folder = current_app.config["CV_UPLOAD_FOLDER"]
    return send_from_directory(
        upload_folder,
        row["stored_name"],
        as_attachment=True,
        download_name=row["original_name"] or row["stored_name"],
    )


# ---------------------------------------------------------------------------
# Suppression d'un CV
# ---------------------------------------------------------------------------

@bp.route("/<int:cv_id>/supprimer", methods=["POST"])
@login_required
@role_required("candidat")
def supprimer(cv_id):
    pid = _get_profile_id(current_user.id)
    if pid is None:
        abort(403)

    row = query_one(
        "SELECT stored_name FROM cv_files WHERE id = :cid AND profile_id = :pid",
        cid=cv_id, pid=pid,
    )
    if row is None:
        abort(404)

    upload_folder = current_app.config["CV_UPLOAD_FOLDER"]
    path = os.path.join(upload_folder, row["stored_name"])
    if os.path.isfile(path):
        os.remove(path)

    with engine.begin() as conn:
        conn.execute(text("DELETE FROM cv_files WHERE id = :cid"), {"cid": cv_id})

    flash("CV supprimé.", "success")
    return redirect(url_for("cv.index"))


# ---------------------------------------------------------------------------
# Génération PDF du CV depuis le profil
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Design professionnel ATS-friendly — palette Navy/Teal
# ---------------------------------------------------------------------------

NAVY  = colors.HexColor("#1D3557")
SLATE = colors.HexColor("#526477")
TEAL  = colors.HexColor("#397C83")

LANG_NAMES = {
    'fr': 'Français', 'en': 'Anglais', 'ar': 'Arabe',
    'es': 'Espagnol', 'de': 'Allemand', 'it': 'Italien',
    'pt': 'Portugais', 'zh': 'Chinois', 'ja': 'Japonais',
    'ru': 'Russe', 'nl': 'Néerlandais',
}

CECRL_LABELS = [
    "", "A1 — Débutant", "A2 — Élémentaire",
    "B1 — Intermédiaire", "B2 — Avancé", "C1 — Courant", "C2 — Maîtrise",
]

LEVEL_LABELS = ["Étudiant(e)", "Junior", "Confirmé(e)", "Senior", "Expert(e)"]

TARGET_LABELS = {
    'stage': 'Stage', 'alternance': 'Alternance',
    'emploi': 'Emploi', 'freelance': 'Freelance',
}

KIND_LABELS = {
    'stage': 'Stage', 'cdi': 'CDI', 'cdd': 'CDD', 'freelance': 'Freelance',
    'projet': 'Projet académique', 'formation': 'Formation',
    'bénévolat': 'Bénévolat', 'alternance': 'Alternance',
}


def _pdf_styles(content_w):
    s = {
        'name': ParagraphStyle("name",
            fontName="Helvetica-Bold", fontSize=24, leading=29,
            textColor=NAVY, spaceAfter=3),
        'subtitle': ParagraphStyle("subtitle",
            fontName="Helvetica", fontSize=11, leading=14,
            textColor=SLATE, spaceAfter=2),
        'contact': ParagraphStyle("contact",
            fontName="Helvetica", fontSize=9.5, leading=12,
            textColor=SLATE, spaceAfter=0),
        'section': ParagraphStyle("section",
            fontName="Helvetica-Bold", fontSize=11, leading=14,
            textColor=NAVY, spaceBefore=10, spaceAfter=2),
        'body': ParagraphStyle("body",
            fontName="Helvetica", fontSize=10, leading=14, spaceAfter=2),
        'body_bold': ParagraphStyle("body_bold",
            fontName="Helvetica-Bold", fontSize=10, leading=14, spaceAfter=1),
        'secondary': ParagraphStyle("secondary",
            fontName="Helvetica-Oblique", fontSize=9, leading=12,
            textColor=SLATE, spaceAfter=2),
        'bullet': ParagraphStyle("bullet",
            fontName="Helvetica", fontSize=9.5, leading=13,
            leftIndent=10, spaceAfter=1),
        'skill': ParagraphStyle("skill",
            fontName="Helvetica", fontSize=9.5, leading=13, spaceAfter=3),
        'date_right': ParagraphStyle("date_right",
            fontName="Helvetica", fontSize=9, leading=12,
            textColor=SLATE, alignment=2),
    }
    return s, content_w


def _section_block(text, s):
    return [
        Paragraph(text.upper(), s['section']),
        HRFlowable(width="100%", thickness=0.8, color=TEAL, spaceAfter=5),
    ]


def _build_pdf(profile, skills, languages, experiences, occupations, email, photo_path=None):
    buf = io.BytesIO()
    MARGIN = 1.8 * cm
    CONTENT_W = A4[0] - 2 * MARGIN

    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=MARGIN, rightMargin=MARGIN,
        topMargin=1.5*cm, bottomMargin=1.5*cm,
    )

    s, _ = _pdf_styles(CONTENT_W)
    story = []

    # ----- EN-TÊTE -----
    name = profile.get("full_name") or email

    subtitle_parts = []
    target = TARGET_LABELS.get(profile.get("target_type", ""), "")
    if target:
        subtitle_parts.append(target)
    level_num = profile.get("level_num")
    if level_num is not None:
        subtitle_parts.append(LEVEL_LABELS[int(level_num)])

    contact_parts = []
    loc = ", ".join(filter(None, [profile.get("city"), profile.get("country")]))
    if loc:
        contact_parts.append(loc)
    contact_parts.append(email)
    if profile.get("remote_pref") and profile["remote_pref"] != "non":
        contact_parts.append("Télétravail 100 %" if profile["remote_pref"] == "oui" else "Hybride")

    # Colonne texte de l'en-tête
    text_col = [
        Paragraph(name, s['name']),
        Paragraph("  ·  ".join(subtitle_parts), s['subtitle']),
        Paragraph("  ·  ".join(contact_parts), s['contact']),
    ]

    if photo_path and os.path.isfile(photo_path):
        PHOTO_W = 2.7 * cm
        PHOTO_H = 3.4 * cm
        photo_img = RLImage(photo_path, width=PHOTO_W, height=PHOTO_H)
        # Aligner la photo à droite
        s_photo_cell = ParagraphStyle("pcell", alignment=2)
        hdr_tbl = Table(
            [[text_col, photo_img]],
            colWidths=[CONTENT_W - PHOTO_W - 0.4*cm, PHOTO_W],
        )
        hdr_tbl.setStyle(TableStyle([
            ("VALIGN",        (0, 0), (-1, -1), "TOP"),
            ("ALIGN",         (1, 0), (1, 0),   "RIGHT"),
            ("LEFTPADDING",   (0, 0), (-1, -1), 0),
            ("RIGHTPADDING",  (0, 0), (-1, -1), 0),
            ("TOPPADDING",    (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ]))
        story.append(hdr_tbl)
    else:
        for item in text_col:
            story.append(item)

    story.append(Spacer(1, 7))
    story.append(HRFlowable(width="100%", thickness=2.5, color=TEAL, spaceAfter=0))

    # ----- PROFIL -----
    if profile.get("summary"):
        story.extend(_section_block("Profil professionnel", s))
        story.append(Paragraph(profile["summary"], s['body']))

    # ----- COMPÉTENCES -----
    if skills:
        story.extend(_section_block("Compétences techniques", s))
        advanced     = [sk["label"] for sk in skills if sk.get("level", 0) >= 4]
        intermediate = [sk["label"] for sk in skills if 2 <= sk.get("level", 0) <= 3]
        notions      = [sk["label"] for sk in skills if sk.get("level", 0) == 1]
        for label, group in [("Avancé", advanced), ("Intermédiaire", intermediate), ("Notions", notions)]:
            if group:
                story.append(Paragraph(f"<b>{label} :</b>  {',  '.join(group)}", s['skill']))

    # ----- LANGUES -----
    if languages:
        story.extend(_section_block("Langues", s))
        for l in languages:
            lang = LANG_NAMES.get(l["lang_code"], l["lang_code"].upper())
            cefr = CECRL_LABELS[l["level_cecrl"]] if l.get("level_cecrl") else ""
            line = f"<b>{lang}</b>"
            if cefr:
                line += f"  —  {cefr}"
            story.append(Paragraph(line, s['skill']))

    # ----- EXPÉRIENCES & FORMATIONS -----
    if experiences:
        story.extend(_section_block("Expériences & Formations", s))
        for exp in experiences:
            # Titre · Organisation | Date (droite)
            left = f"<b>{exp['title']}</b>"
            if exp.get("organization"):
                left += f"  ·  {exp['organization']}"
            dates = ""
            if exp.get("start_date"):
                dates = exp["start_date"].strftime("%m/%Y")
                dates += f" – {exp['end_date'].strftime('%m/%Y')}" if exp.get("end_date") else " – présent"

            row = [[Paragraph(left, s['body']), Paragraph(dates, s['date_right'])]]
            tbl = Table(row, colWidths=[CONTENT_W * 0.70, CONTENT_W * 0.30])
            tbl.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING",   (0, 0), (-1, -1), 0),
                ("RIGHTPADDING",  (0, 0), (-1, -1), 0),
                ("TOPPADDING",    (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ]))
            story.append(tbl)

            if exp.get("kind"):
                story.append(Paragraph(KIND_LABELS.get(exp["kind"], exp["kind"].capitalize()), s['secondary']))

            if exp.get("description"):
                for line in exp["description"].split("\n"):
                    line = line.strip()
                    if line:
                        story.append(Paragraph(f"•  {line}", s['bullet']))

            story.append(Spacer(1, 5))

    # ----- DOMAINES VISÉS -----
    if occupations:
        story.extend(_section_block("Domaines visés", s))
        story.append(Paragraph(",  ".join(o["label"] for o in occupations), s['body']))

    doc.build(story)
    buf.seek(0)
    return buf


@bp.route("/generer-pdf")
@login_required
@role_required("candidat")
def generer_pdf():
    pid = _get_profile_id(current_user.id)
    if pid is None:
        flash("Complétez votre profil avant de générer un CV.", "warning")
        return redirect(url_for("profile.index"))

    profile = query_one("SELECT * FROM candidate_profiles WHERE id = :pid", pid=pid)
    skills = query_all(
        "SELECT ps.level, COALESCE(sr.label_fr, sr.label_en) AS label "
        "FROM profile_skills ps JOIN skills_ref sr ON sr.id = ps.skill_id "
        "WHERE ps.profile_id = :pid", pid=pid,
    )
    languages = query_all(
        "SELECT lang_code, level_cecrl FROM profile_languages WHERE profile_id = :pid", pid=pid,
    )
    experiences = query_all(
        "SELECT * FROM profile_experiences WHERE profile_id = :pid ORDER BY start_date DESC", pid=pid,
    )
    occupations = query_all(
        "SELECT COALESCE(o.label_fr, o.label_en) AS label "
        "FROM profile_occupations po JOIN occupations_ref o ON o.id = po.occupation_id "
        "WHERE po.profile_id = :pid ORDER BY po.rank_pos", pid=pid,
    )

    photo_stored = profile.get("photo_path")
    photo_abs = None
    if photo_stored:
        photo_abs = os.path.join(current_app.config["PHOTO_UPLOAD_FOLDER"], photo_stored)

    buf = _build_pdf(profile, skills, languages, experiences, occupations, current_user.email, photo_abs)
    name_slug = (profile.get("full_name") or "cv").replace(" ", "_")
    filename = f"CV_{name_slug}.pdf"

    return send_file(buf, mimetype="application/pdf",
                     as_attachment=True, download_name=filename)


# ---------------------------------------------------------------------------
# Réponse à une suggestion (acceptée / refusée)
# ---------------------------------------------------------------------------

@bp.route("/suggestion/<int:sug_id>/<decision>", methods=["POST"])
@login_required
@role_required("candidat")
def repondre_suggestion(sug_id, decision):
    if decision not in ("acceptee", "refusee"):
        abort(400)

    pid = _get_profile_id(current_user.id)
    if pid is None:
        abort(403)

    row = query_one(
        "SELECT id, skill_id, cv_file_id FROM cv_suggestions "
        "WHERE id = :sid AND profile_id = :pid",
        sid=sug_id, pid=pid,
    )
    if row is None:
        abort(404)

    with engine.begin() as conn:
        conn.execute(text(
            "UPDATE cv_suggestions SET decision = :dec WHERE id = :sid"
        ), {"dec": decision, "sid": sug_id})

        if decision == "acceptee":
            conn.execute(text(
                "INSERT IGNORE INTO profile_skills (profile_id, skill_id, level, origin) "
                "VALUES (:pid, :skill_id, 3, 'cv')"
            ), {"pid": pid, "skill_id": row["skill_id"]})
            conn.execute(text(
                "UPDATE candidate_profiles "
                "SET profile_version = profile_version + 1, needs_recompute = 1 "
                "WHERE id = :pid"
            ), {"pid": pid})

    return redirect(url_for("cv.index"))
