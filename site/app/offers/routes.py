from flask import render_template, request, redirect, url_for, flash, abort
from flask_login import current_user, login_required
from flask_wtf import FlaskForm
from wtforms import TextAreaField
from wtforms.validators import Optional, Length

from app.offers import bp
from app.db import query_all, query_one, execute
from app.recherche import condition_mots_cles


class ApplicationForm(FlaskForm):
    message = TextAreaField("Message (optionnel)",
                            validators=[Optional(), Length(max=1000)])


@bp.route("/")
def index():
    keyword  = request.args.get("q", "").strip()
    contract = request.args.get("contract", "")
    city     = request.args.get("city", "").strip()
    remote   = request.args.get("remote", "")
    page     = max(1, request.args.get("page", 1, type=int))
    per_page = 20
    offset   = (page - 1) * per_page

    conditions = ["jo.status = 'publiee'"]
    params = {}

    if keyword:
        # Index FULLTEXT ft_offers (voir app/recherche.py)
        clause, kw_params = condition_mots_cles(keyword)
        conditions.append(clause)
        params.update(kw_params)
    if contract:
        conditions.append("jo.contract = :contract")
        params["contract"] = contract
    if city:
        conditions.append("jo.city LIKE :city")
        params["city"] = f"%{city}%"
    if remote in ("oui", "hybride"):
        conditions.append("jo.remote = :remote")
        params["remote"] = remote

    where = " AND ".join(conditions)

    total_row = query_one(
        f"SELECT COUNT(*) AS n FROM job_offers jo WHERE {where}", **params
    )
    total = total_row["n"] if total_row else 0

    params["limit"]  = per_page
    params["offset"] = offset
    offers = query_all(
        f"""
        SELECT jo.id, jo.title, jo.company_name, jo.city, jo.country,
               jo.contract, jo.remote, jo.listed_at, jo.deadline
          FROM job_offers jo
         WHERE {where}
         ORDER BY jo.listed_at DESC
         LIMIT :limit OFFSET :offset
        """,
        **params,
    )

    pages = max(1, (total + per_page - 1) // per_page)
    return render_template(
        "offers/index.html",
        offers=offers,
        keyword=keyword,
        contract=contract,
        city=city,
        remote=remote,
        page=page,
        pages=pages,
        total=total,
    )


@bp.route("/<int:offer_id>")
def detail(offer_id):
    offer = query_one(
        """
        SELECT jo.*, c.name AS company_name_official, c.website AS company_website
          FROM job_offers jo
          LEFT JOIN companies c ON c.id = jo.company_id
         WHERE jo.id = :id AND jo.status = 'publiee'
        """,
        id=offer_id,
    )
    if not offer:
        abort(404)

    already_applied = False
    form = None
    if current_user.is_authenticated and current_user.role == "candidat":
        profile = query_one(
            "SELECT id FROM candidate_profiles WHERE user_id = :uid",
            uid=current_user.id,
        )
        if profile:
            existing = query_one(
                "SELECT id, created_at FROM applications WHERE profile_id = :pid AND offer_id = :oid",
                pid=profile["id"], oid=offer_id,
            )
            already_applied = existing is not None
            if not already_applied:
                form = ApplicationForm()

    return render_template(
        "offers/detail.html",
        offer=offer,
        form=form,
        already_applied=already_applied,
    )


@bp.route("/mes-candidatures")
@login_required
def mes_candidatures():
    if current_user.role != "candidat":
        abort(403)
    profile = query_one(
        "SELECT id FROM candidate_profiles WHERE user_id = :uid",
        uid=current_user.id,
    )
    apps = []
    if profile:
        apps = query_all(
            """
            SELECT a.id, a.message, a.status, a.created_at,
                   jo.id AS offer_id, jo.title, jo.company_name,
                   jo.contract, jo.city, jo.status AS offer_status
              FROM applications a
              JOIN job_offers jo ON jo.id = a.offer_id
             WHERE a.profile_id = :pid
             ORDER BY a.created_at DESC
            """,
            pid=profile["id"],
        )
    return render_template("offers/mes_candidatures.html", apps=apps)


@bp.route("/<int:offer_id>/postuler", methods=["POST"])
@login_required
def postuler(offer_id):
    if current_user.role != "candidat":
        abort(403)

    offer = query_one(
        "SELECT id, title FROM job_offers WHERE id = :id AND status = 'publiee'",
        id=offer_id,
    )
    if not offer:
        abort(404)

    profile = query_one(
        "SELECT id FROM candidate_profiles WHERE user_id = :uid",
        uid=current_user.id,
    )
    if not profile:
        flash("Complétez votre profil avant de postuler.", "warning")
        return redirect(url_for("profile.index"))

    form = ApplicationForm()
    if not form.validate_on_submit():
        flash("Formulaire invalide.", "danger")
        return redirect(url_for("offers.detail", offer_id=offer_id))

    existing = query_one(
        "SELECT id FROM applications WHERE profile_id = :pid AND offer_id = :oid",
        pid=profile["id"], oid=offer_id,
    )
    if existing:
        flash("Vous avez déjà postulé à cette offre.", "info")
        return redirect(url_for("offers.detail", offer_id=offer_id))

    execute(
        """
        INSERT INTO applications (profile_id, offer_id, message)
        VALUES (:pid, :oid, :msg)
        """,
        pid=profile["id"], oid=offer_id, msg=form.message.data or None,
    )
    flash("Candidature envoyée !", "success")
    return redirect(url_for("offers.detail", offer_id=offer_id))
