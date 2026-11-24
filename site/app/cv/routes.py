import os
import uuid

from flask import (
    render_template, redirect, url_for, flash, request,
    send_from_directory, abort, current_app,
)
from flask_login import login_required, current_user
from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileRequired, FileAllowed
from wtforms import SubmitField
from sqlalchemy import text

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
