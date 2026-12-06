import json
import os
import uuid

from flask import render_template, redirect, url_for, flash, request, jsonify, Response, current_app, send_from_directory, abort
from flask_login import login_required, current_user
from sqlalchemy import text

from app.profile import bp
from app.profile.forms import ProfileForm, DeleteAccountForm
from app.db import query_one, query_all, execute, engine
from app.security import role_required
from werkzeug.security import check_password_hash


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_or_create_profile(user_id):
    """Retourne le profil candidat existant ou crée un profil vide."""
    row = query_one("SELECT * FROM candidate_profiles WHERE user_id = :uid", uid=user_id)
    if row is None:
        execute(
            "INSERT INTO candidate_profiles (user_id, target_type, visibility) "
            "VALUES (:uid, 'stage', 'prive')",
            uid=user_id,
        )
        row = query_one("SELECT * FROM candidate_profiles WHERE user_id = :uid", uid=user_id)
    return row


def _completion_score(profile, skills, languages, experiences, occupations):
    """Calcul de l'indicateur de complétion (0–100)."""
    score = 0
    if occupations:
        score += 20
    if skills:
        score += 30
    if languages:
        score += 10
    if experiences:
        score += 20
    if profile["country"] or profile["city"]:
        score += 10
    if profile["level_num"] is not None:
        score += 10
    return score


# ---------------------------------------------------------------------------
# Page principale du profil
# ---------------------------------------------------------------------------

@bp.route("/")
@login_required
@role_required("candidat")
def index():
    profile = _get_or_create_profile(current_user.id)
    pid = profile["id"]
    skills = query_all(
        "SELECT ps.skill_id, ps.level, COALESCE(sr.label_fr, sr.label_en) AS label "
        "FROM profile_skills ps "
        "JOIN skills_ref sr ON sr.id = ps.skill_id "
        "WHERE ps.profile_id = :pid",
        pid=pid,
    )
    languages = query_all(
        "SELECT lang_code, level_cecrl FROM profile_languages WHERE profile_id = :pid",
        pid=pid,
    )
    experiences = query_all(
        "SELECT * FROM profile_experiences WHERE profile_id = :pid ORDER BY start_date DESC",
        pid=pid,
    )
    occupations = query_all(
        "SELECT po.occupation_id, po.rank_pos, "
        "COALESCE(o.label_fr, o.label_en) AS label "
        "FROM profile_occupations po "
        "JOIN occupations_ref o ON o.id = po.occupation_id "
        "WHERE po.profile_id = :pid ORDER BY po.rank_pos",
        pid=pid,
    )
    completion = _completion_score(profile, skills, languages, experiences, occupations)
    return render_template(
        "profile/index.html",
        profile=profile,
        skills=skills,
        languages=languages,
        experiences=experiences,
        occupations=occupations,
        completion=completion,
    )


# ---------------------------------------------------------------------------
# Édition du profil
# ---------------------------------------------------------------------------

@bp.route("/editer", methods=["GET", "POST"])
@login_required
@role_required("candidat")
def editer():
    profile = _get_or_create_profile(current_user.id)
    pid = profile["id"]

    # Chargement des données existantes
    skills = query_all(
        "SELECT ps.skill_id, ps.level, COALESCE(sr.label_fr, sr.label_en) AS label "
        "FROM profile_skills ps "
        "JOIN skills_ref sr ON sr.id = ps.skill_id "
        "WHERE ps.profile_id = :pid",
        pid=pid,
    )
    languages = query_all(
        "SELECT lang_code, level_cecrl FROM profile_languages WHERE profile_id = :pid",
        pid=pid,
    )
    experiences = query_all(
        "SELECT * FROM profile_experiences WHERE profile_id = :pid ORDER BY start_date DESC",
        pid=pid,
    )
    occupations = query_all(
        "SELECT po.occupation_id, po.rank_pos, "
        "COALESCE(o.label_fr, o.label_en) AS label "
        "FROM profile_occupations po "
        "JOIN occupations_ref o ON o.id = po.occupation_id "
        "WHERE po.profile_id = :pid ORDER BY po.rank_pos",
        pid=pid,
    )

    form = ProfileForm(obj=None)

    if request.method == "GET":
        # Pré-remplir le formulaire
        form.full_name.data = profile["full_name"]
        form.summary.data = profile["summary"]
        form.target_type.data = profile["target_type"]
        form.level_num.data = profile["level_num"]
        form.availability_date.data = profile["availability_date"]
        form.country.data = profile["country"]
        form.city.data = profile["city"]
        form.radius_km.data = profile["radius_km"]
        form.remote_pref.data = profile["remote_pref"]
        form.visibility.data = profile["visibility"]
        form.consent.data = profile["consent_at"] is not None
        # Contrats
        if profile["contract_prefs"]:
            form.contract_prefs.data = [c.strip() for c in profile["contract_prefs"].split(",")]
        # JSON pour les blocs dynamiques
        form.skills_json.data = json.dumps([
            {"skill_id": r["skill_id"], "label": r["label"], "level": r["level"]}
            for r in skills
        ])
        form.languages_json.data = json.dumps([
            {"lang_code": r["lang_code"], "level_cecrl": r["level_cecrl"]}
            for r in languages
        ])
        form.experiences_json.data = json.dumps([
            {
                "exp_id": r["id"],
                "kind": r["kind"],
                "title": r["title"],
                "organization": r["organization"] or "",
                "start_date": r["start_date"].isoformat() if r["start_date"] else "",
                "end_date": r["end_date"].isoformat() if r["end_date"] else "",
                "description": r["description"] or "",
            }
            for r in experiences
        ])
        form.occupations_json.data = json.dumps([
            {"occupation_id": r["occupation_id"], "label": r["label"], "rank_pos": r["rank_pos"]}
            for r in occupations
        ])

    if form.validate_on_submit():
        # Visibilité + consentement
        visibility = form.visibility.data
        consent_at_expr = "NOW()" if (visibility == "visible" and form.consent.data) else "NULL"

        # Contrats (SET MySQL)
        contract_prefs = ",".join(form.contract_prefs.data) if form.contract_prefs.data else None

        # Transaction atomique : profile + sous-tables
        skills_data = json.loads(form.skills_json.data or "[]")
        languages_data = json.loads(form.languages_json.data or "[]")
        experiences_data = json.loads(form.experiences_json.data or "[]")
        occupations_data = json.loads(form.occupations_json.data or "[]")

        with engine.begin() as conn:
            # Mise à jour du profil principal
            conn.execute(text(
                "UPDATE candidate_profiles SET "
                "  full_name = :full_name, summary = :summary, "
                "  target_type = :target_type, contract_prefs = :contract_prefs, "
                "  level_num = :level_num, availability_date = :availability_date, "
                "  country = :country, city = :city, radius_km = :radius_km, "
                "  remote_pref = :remote_pref, visibility = :visibility, "
                f" consent_at = {consent_at_expr}, "
                "  profile_version = profile_version + 1, "
                "  needs_recompute = 1, "
                "  updated_at = NOW() "
                "WHERE id = :pid"
            ), {
                "full_name": form.full_name.data or None,
                "summary": form.summary.data or None,
                "target_type": form.target_type.data,
                "contract_prefs": contract_prefs,
                "level_num": form.level_num.data,
                "availability_date": form.availability_date.data,
                "country": form.country.data or None,
                "city": form.city.data or None,
                "radius_km": form.radius_km.data,
                "remote_pref": form.remote_pref.data,
                "visibility": visibility,
                "pid": pid,
            })

            # Compétences
            conn.execute(text("DELETE FROM profile_skills WHERE profile_id = :pid"), {"pid": pid})
            for s in skills_data:
                conn.execute(text(
                    "INSERT INTO profile_skills (profile_id, skill_id, level, origin) "
                    "VALUES (:pid, :sid, :lv, 'utilisateur')"
                ), {"pid": pid, "sid": int(s["skill_id"]), "lv": int(s.get("level", 3))})

            # Langues
            conn.execute(text("DELETE FROM profile_languages WHERE profile_id = :pid"), {"pid": pid})
            for lang in languages_data:
                conn.execute(text(
                    "INSERT INTO profile_languages (profile_id, lang_code, level_cecrl) "
                    "VALUES (:pid, :lc, :lv)"
                ), {"pid": pid, "lc": lang["lang_code"][:2], "lv": int(lang["level_cecrl"])})

            # Expériences
            incoming_ids = {int(e["exp_id"]) for e in experiences_data if e.get("exp_id")}
            existing = conn.execute(
                text("SELECT id FROM profile_experiences WHERE profile_id = :pid"), {"pid": pid}
            ).fetchall()
            for row in existing:
                if row[0] not in incoming_ids:
                    conn.execute(
                        text("DELETE FROM profile_experiences WHERE id = :eid"), {"eid": row[0]}
                    )
            for exp in experiences_data:
                if exp.get("exp_id"):
                    conn.execute(text(
                        "UPDATE profile_experiences SET kind=:kind, title=:title, "
                        "organization=:org, start_date=:sd, end_date=:ed, description=:desc "
                        "WHERE id=:eid AND profile_id=:pid"
                    ), {
                        "kind": exp["kind"], "title": exp["title"],
                        "org": exp.get("organization") or None,
                        "sd": exp.get("start_date") or None,
                        "ed": exp.get("end_date") or None,
                        "desc": exp.get("description") or None,
                        "eid": int(exp["exp_id"]), "pid": pid,
                    })
                else:
                    conn.execute(text(
                        "INSERT INTO profile_experiences "
                        "(profile_id, kind, title, organization, start_date, end_date, description) "
                        "VALUES (:pid, :kind, :title, :org, :sd, :ed, :desc)"
                    ), {
                        "pid": pid, "kind": exp["kind"], "title": exp["title"],
                        "org": exp.get("organization") or None,
                        "sd": exp.get("start_date") or None,
                        "ed": exp.get("end_date") or None,
                        "desc": exp.get("description") or None,
                    })

            # Métiers visés
            conn.execute(text(
                "DELETE FROM profile_occupations WHERE profile_id = :pid"), {"pid": pid}
            )
            for i, occ in enumerate(occupations_data[:3], start=1):
                conn.execute(text(
                    "INSERT INTO profile_occupations (profile_id, occupation_id, rank_pos) "
                    "VALUES (:pid, :oid, :rank)"
                ), {"pid": pid, "oid": int(occ["occupation_id"]), "rank": i})

        flash("Profil enregistré.", "success")
        return redirect(url_for("profile.index"))

    return render_template(
        "profile/editer.html",
        form=form,
        profile=profile,
    )


# ---------------------------------------------------------------------------
# Photo de profil
# ---------------------------------------------------------------------------

_PHOTO_MAGIC = {
    b"\xff\xd8\xff": "jpg",
    b"\x89PNG":      "png",
}

def _photo_magic(file_storage):
    header = file_storage.read(4)
    file_storage.seek(0)
    for magic, ext in _PHOTO_MAGIC.items():
        if header[:len(magic)] == magic:
            return ext
    return None


@bp.route("/photo")
@login_required
@role_required("candidat")
def servir_photo():
    row = query_one(
        "SELECT photo_path FROM candidate_profiles WHERE user_id = :uid",
        uid=current_user.id,
    )
    if not row or not row["photo_path"]:
        abort(404)
    return send_from_directory(current_app.config["PHOTO_UPLOAD_FOLDER"], row["photo_path"])


@bp.route("/photo/upload", methods=["POST"])
@login_required
@role_required("candidat")
def upload_photo():
    f = request.files.get("photo")
    if not f or not f.filename:
        flash("Aucun fichier sélectionné.", "danger")
        return redirect(url_for("profile.editer"))

    ext = _photo_magic(f)
    if ext is None:
        flash("Format non supporté. Utilisez JPG ou PNG.", "danger")
        return redirect(url_for("profile.editer"))

    stored_name = uuid.uuid4().hex + "." + ext
    folder = current_app.config["PHOTO_UPLOAD_FOLDER"]
    os.makedirs(folder, exist_ok=True)

    # Supprimer l'ancienne photo si elle existe
    row = query_one(
        "SELECT photo_path FROM candidate_profiles WHERE user_id = :uid",
        uid=current_user.id,
    )
    if row and row["photo_path"]:
        old = os.path.join(folder, row["photo_path"])
        if os.path.isfile(old):
            os.remove(old)

    f.save(os.path.join(folder, stored_name))

    with engine.begin() as conn:
        conn.execute(text(
            "UPDATE candidate_profiles SET photo_path = :p WHERE user_id = :uid"
        ), {"p": stored_name, "uid": current_user.id})

    flash("Photo mise à jour.", "success")
    return redirect(url_for("profile.editer"))


@bp.route("/photo/supprimer", methods=["POST"])
@login_required
@role_required("candidat")
def supprimer_photo():
    row = query_one(
        "SELECT photo_path FROM candidate_profiles WHERE user_id = :uid",
        uid=current_user.id,
    )
    if row and row["photo_path"]:
        path = os.path.join(current_app.config["PHOTO_UPLOAD_FOLDER"], row["photo_path"])
        if os.path.isfile(path):
            os.remove(path)
        with engine.begin() as conn:
            conn.execute(text(
                "UPDATE candidate_profiles SET photo_path = NULL WHERE user_id = :uid"
            ), {"uid": current_user.id})

    flash("Photo supprimée.", "info")
    return redirect(url_for("profile.editer"))


# ---------------------------------------------------------------------------
# API autocomplétion compétences
# ---------------------------------------------------------------------------

@bp.route("/api/skills")
@login_required
def api_skills():
    q = request.args.get("q", "").strip()
    if len(q) < 2:
        return jsonify([])
    rows = query_all(
        "SELECT id, COALESCE(label_fr, label_en) AS label "
        "FROM skills_ref "
        "WHERE label_fr LIKE :pat OR label_en LIKE :pat "
        "LIMIT 10",
        pat=q + "%",
    )
    return jsonify([{"id": r["id"], "label": r["label"]} for r in rows])


# ---------------------------------------------------------------------------
# Page « Mes données »
# ---------------------------------------------------------------------------

@bp.route("/mes-donnees")
@login_required
@role_required("candidat")
def mes_donnees():
    form = DeleteAccountForm()
    return render_template("profile/mes_donnees.html", form=form)


@bp.route("/mes-donnees/export")
@login_required
@role_required("candidat")
def export_donnees():
    uid = current_user.id
    user = query_one("SELECT id, email, role, created_at FROM users WHERE id = :uid", uid=uid)
    profile = query_one("SELECT * FROM candidate_profiles WHERE user_id = :uid", uid=uid)

    data = {
        "compte": {
            "email": user["email"],
            "role": user["role"],
            "cree_le": str(user["created_at"]),
        },
        "profil": None,
        "competences": [],
        "langues": [],
        "experiences": [],
        "metiers_vises": [],
    }

    if profile:
        pid = profile["id"]
        data["profil"] = {
            "nom": profile["full_name"],
            "objectif": profile["target_type"],
            "niveau": profile["level_num"],
            "pays": profile["country"],
            "ville": profile["city"],
            "rayon_km": profile["radius_km"],
            "teletravail": profile["remote_pref"],
            "visibilite": profile["visibility"],
            "resume": profile["summary"],
        }
        data["competences"] = [
            {"competence": r["label"], "niveau": r["level"]}
            for r in query_all(
                "SELECT COALESCE(sr.label_fr, sr.label_en) AS label, ps.level "
                "FROM profile_skills ps JOIN skills_ref sr ON sr.id = ps.skill_id "
                "WHERE ps.profile_id = :pid", pid=pid
            )
        ]
        data["langues"] = [
            {"code": r["lang_code"], "niveau_cecrl": r["level_cecrl"]}
            for r in query_all(
                "SELECT lang_code, level_cecrl FROM profile_languages WHERE profile_id = :pid",
                pid=pid,
            )
        ]
        data["experiences"] = [
            {
                "type": r["kind"], "titre": r["title"],
                "organisation": r["organization"],
                "debut": str(r["start_date"]) if r["start_date"] else None,
                "fin": str(r["end_date"]) if r["end_date"] else None,
                "description": r["description"],
            }
            for r in query_all(
                "SELECT * FROM profile_experiences WHERE profile_id = :pid", pid=pid
            )
        ]
        data["metiers_vises"] = [
            {"metier": r["label"], "rang": r["rank_pos"]}
            for r in query_all(
                "SELECT COALESCE(o.label_fr, o.label_en) AS label, po.rank_pos "
                "FROM profile_occupations po JOIN occupations_ref o ON o.id = po.occupation_id "
                "WHERE po.profile_id = :pid ORDER BY po.rank_pos", pid=pid
            )
        ]

    json_str = json.dumps(data, ensure_ascii=False, indent=2)
    return Response(
        json_str,
        mimetype="application/json",
        headers={"Content-Disposition": "attachment; filename=mes_donnees.json"},
    )


@bp.route("/mes-donnees/supprimer", methods=["POST"])
@login_required
@role_required("candidat")
def supprimer_compte():
    form = DeleteAccountForm()
    if form.validate_on_submit():
        user = query_one("SELECT password_hash FROM users WHERE id = :uid", uid=current_user.id)
        if not check_password_hash(user["password_hash"], form.password.data):
            flash("Mot de passe incorrect.", "danger")
            return redirect(url_for("profile.mes_donnees"))
        from flask_login import logout_user
        uid = current_user.id
        logout_user()
        # La suppression en cascade retire profil, compétences, langues, expériences
        execute("DELETE FROM users WHERE id = :uid", uid=uid)
        flash("Votre compte a été supprimé.", "info")
        return redirect(url_for("main.index"))
    flash("Erreur lors de la suppression.", "danger")
    return redirect(url_for("profile.mes_donnees"))
