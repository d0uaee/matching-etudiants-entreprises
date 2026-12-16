from flask import render_template, request, redirect, url_for, flash, abort
from flask_login import current_user
from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField, SelectField, DateField
from wtforms.validators import DataRequired, Optional, Length, URL

from app.company import bp
from app.db import query_all, query_one, execute
from app.security import role_required

CONTRACT_CHOICES = [
    ("", "— Choisir —"),
    ("stage", "Stage"),
    ("alternance", "Alternance"),
    ("CDD", "CDD"),
    ("CDI", "CDI"),
    ("freelance", "Freelance"),
]

REMOTE_CHOICES = [
    ("non", "Non"),
    ("hybride", "Hybride"),
    ("oui", "100 % remote"),
]

LEVEL_CHOICES = [
    ("", "— Non spécifié —"),
    ("0", "Étudiant"),
    ("1", "Junior"),
    ("2", "Confirmé"),
    ("3", "Senior"),
    ("4", "Expert"),
]


class CompanyProfileForm(FlaskForm):
    name        = StringField("Nom de l'entreprise", validators=[DataRequired(), Length(max=255)])
    sector      = StringField("Secteur", validators=[Optional(), Length(max=120)])
    size_range  = SelectField("Taille", choices=[
        ("", "— Non spécifié —"),
        ("1-10", "1–10"), ("11-50", "11–50"), ("51-200", "51–200"),
        ("201-500", "201–500"), ("501+", "501+"),
    ], validators=[Optional()])
    city        = StringField("Ville", validators=[Optional(), Length(max=120)])
    country     = StringField("Pays", validators=[Optional(), Length(max=100)])
    website     = StringField("Site web", validators=[Optional(), URL(), Length(max=255)])
    description = TextAreaField("Présentation", validators=[Optional(), Length(max=2000)])


class OfferForm(FlaskForm):
    title       = StringField("Titre du poste", validators=[DataRequired(), Length(max=255)])
    description = TextAreaField("Description", validators=[DataRequired(), Length(max=10000)])
    contract    = SelectField("Type de contrat", choices=CONTRACT_CHOICES,
                              validators=[DataRequired(message="Choisissez un type de contrat.")])
    city        = StringField("Ville", validators=[Optional(), Length(max=120)])
    country     = StringField("Pays", validators=[Optional(), Length(max=100)])
    remote      = SelectField("Télétravail", choices=REMOTE_CHOICES, validators=[Optional()])
    deadline    = DateField("Date limite", validators=[Optional()])
    level_num   = SelectField("Niveau requis", choices=LEVEL_CHOICES, validators=[Optional()])


def _get_company(user_id):
    return query_one("SELECT * FROM companies WHERE user_id = :uid", uid=user_id)


def _owns_offer(offer_id, company_id):
    return query_one(
        "SELECT id FROM job_offers WHERE id = :id AND company_id = :cid",
        id=offer_id, cid=company_id,
    )


# -------------------------------------------------------------------------
# Tableau de bord
# -------------------------------------------------------------------------

@bp.route("/")
@role_required("entreprise")
def index():
    company = _get_company(current_user.id)
    stats = {"nb_offres": 0, "nb_candidatures": 0}
    if company:
        row = query_one(
            "SELECT COUNT(*) AS n FROM job_offers WHERE company_id = :cid AND status != 'doublon'",
            cid=company["id"],
        )
        stats["nb_offres"] = row["n"] if row else 0
        row2 = query_one(
            """
            SELECT COUNT(*) AS n FROM applications a
              JOIN job_offers jo ON jo.id = a.offer_id
             WHERE jo.company_id = :cid
            """,
            cid=company["id"],
        )
        stats["nb_candidatures"] = row2["n"] if row2 else 0

    # Données du tableau de bord (lecture seule, ajoutées par la refonte UI) :
    # répartition des offres et des candidatures par statut, dernières offres
    # et dernières candidatures reçues.
    offers_by_status, apps_by_status = {}, {}
    recent_offers, recent_apps = [], []
    if company:
        offers_by_status = {
            r["status"]: r["n"] for r in query_all(
                "SELECT status, COUNT(*) AS n FROM job_offers "
                "WHERE company_id = :cid AND status != 'doublon' GROUP BY status",
                cid=company["id"],
            )
        }
        apps_by_status = {
            r["status"]: r["n"] for r in query_all(
                """
                SELECT a.status, COUNT(*) AS n FROM applications a
                  JOIN job_offers jo ON jo.id = a.offer_id
                 WHERE jo.company_id = :cid
                 GROUP BY a.status
                """,
                cid=company["id"],
            )
        }
        recent_offers = query_all(
            """
            SELECT id, title, contract, city, status, created_at,
                   (SELECT COUNT(*) FROM applications WHERE offer_id = job_offers.id) AS nb_candidatures
              FROM job_offers
             WHERE company_id = :cid AND status != 'doublon'
             ORDER BY created_at DESC
             LIMIT 5
            """,
            cid=company["id"],
        )
        recent_apps = query_all(
            """
            SELECT a.status, a.created_at, cp.id AS profile_id, cp.full_name,
                   jo.id AS offer_id, jo.title
              FROM applications a
              JOIN job_offers jo ON jo.id = a.offer_id
              JOIN candidate_profiles cp ON cp.id = a.profile_id
             WHERE jo.company_id = :cid
             ORDER BY a.created_at DESC
             LIMIT 5
            """,
            cid=company["id"],
        )

    form = CompanyProfileForm(obj=None)
    if company:
        form = CompanyProfileForm(data={
            "name":        company["name"],
            "sector":      company["sector"],
            "size_range":  company["size_range"],
            "city":        company["city"],
            "country":     company["country"],
            "website":     company["website"],
            "description": company["description"],
        })
    return render_template("company/index.html",
                           company=company, stats=stats, form=form,
                           offers_by_status=offers_by_status,
                           apps_by_status=apps_by_status,
                           recent_offers=recent_offers,
                           recent_apps=recent_apps)


@bp.route("/profil", methods=["POST"])
@role_required("entreprise")
def save_profil():
    form = CompanyProfileForm()
    if not form.validate_on_submit():
        flash("Formulaire invalide. Vérifiez les champs.", "danger")
        return redirect(url_for("company.index"))

    company = _get_company(current_user.id)
    if company:
        execute(
            """
            UPDATE companies
               SET name=:name, sector=:sector, size_range=:size,
                   city=:city, country=:country, website=:website, description=:desc
             WHERE user_id=:uid
            """,
            name=form.name.data, sector=form.sector.data or None,
            size=form.size_range.data or None, city=form.city.data or None,
            country=form.country.data or None, website=form.website.data or None,
            desc=form.description.data or None, uid=current_user.id,
        )
    else:
        execute(
            """
            INSERT INTO companies (user_id, name, sector, size_range, city, country, website, description)
            VALUES (:uid, :name, :sector, :size, :city, :country, :website, :desc)
            """,
            uid=current_user.id, name=form.name.data,
            sector=form.sector.data or None, size=form.size_range.data or None,
            city=form.city.data or None, country=form.country.data or None,
            website=form.website.data or None, desc=form.description.data or None,
        )
    flash("Profil enregistré.", "success")
    return redirect(url_for("company.index"))


# -------------------------------------------------------------------------
# Gestion des offres
# -------------------------------------------------------------------------

@bp.route("/offres/")
@role_required("entreprise")
def offres():
    company = _get_company(current_user.id)
    if not company:
        flash("Créez d'abord le profil de votre entreprise.", "warning")
        return redirect(url_for("company.index"))

    offers = query_all(
        """
        SELECT id, title, contract, city, status, created_at,
               (SELECT COUNT(*) FROM applications WHERE offer_id = job_offers.id) AS nb_candidatures
          FROM job_offers
         WHERE company_id = :cid AND status != 'doublon'
         ORDER BY created_at DESC
        """,
        cid=company["id"],
    )
    form = OfferForm()
    return render_template("company/offres.html", offers=offers, form=form)


@bp.route("/offres/creer", methods=["POST"])
@role_required("entreprise")
def creer_offre():
    company = _get_company(current_user.id)
    if not company:
        abort(403)

    form = OfferForm()
    if not form.validate_on_submit():
        flash("Formulaire invalide. Vérifiez les champs obligatoires.", "danger")
        return redirect(url_for("company.offres"))

    level = int(form.level_num.data) if form.level_num.data else None
    execute(
        """
        INSERT INTO job_offers
            (source, company_id, company_name, title, description,
             contract, city, country, remote, deadline, level_num,
             status, needs_extraction, listed_at)
        VALUES ('plateforme', :cid, :cname, :title, :desc,
                :contract, :city, :country, :remote, :deadline, :level,
                'en_attente', 1, NOW())
        """,
        cid=company["id"], cname=company["name"],
        title=form.title.data, desc=form.description.data,
        contract=form.contract.data, city=form.city.data or None,
        country=form.country.data or None, remote=form.remote.data or "non",
        deadline=form.deadline.data, level=level,
    )
    flash("Offre soumise — elle sera publiée après validation par l'administrateur.", "success")
    return redirect(url_for("company.offres"))


@bp.route("/offres/<int:offer_id>/modifier", methods=["GET", "POST"])
@role_required("entreprise")
def modifier_offre(offer_id):
    company = _get_company(current_user.id)
    if not company:
        abort(403)
    offer = _owns_offer(offer_id, company["id"])
    if not offer:
        abort(404)

    offer = query_one("SELECT * FROM job_offers WHERE id = :id", id=offer_id)
    if offer["status"] not in ("brouillon", "en_attente"):
        flash("Cette offre ne peut plus être modifiée.", "warning")
        return redirect(url_for("company.offres"))

    form = OfferForm(data={
        "title":       offer["title"],
        "description": offer["description"],
        "contract":    offer["contract"] or "",
        "city":        offer["city"],
        "country":     offer["country"],
        "remote":      offer["remote"],
        "deadline":    offer["deadline"],
        "level_num":   str(offer["level_num"]) if offer["level_num"] is not None else "",
    })

    if form.validate_on_submit():
        level = int(form.level_num.data) if form.level_num.data else None
        execute(
            """
            UPDATE job_offers
               SET title=:title, description=:desc, contract=:contract,
                   city=:city, country=:country, remote=:remote,
                   deadline=:deadline, level_num=:level, needs_extraction=1
             WHERE id=:id
            """,
            title=form.title.data, desc=form.description.data,
            contract=form.contract.data, city=form.city.data or None,
            country=form.country.data or None, remote=form.remote.data or "non",
            deadline=form.deadline.data, level=level, id=offer_id,
        )
        flash("Offre mise à jour.", "success")
        return redirect(url_for("company.offres"))

    return render_template("company/offre_form.html", form=form, offer=offer)


@bp.route("/offres/<int:offer_id>/fermer", methods=["POST"])
@role_required("entreprise")
def fermer_offre(offer_id):
    company = _get_company(current_user.id)
    if not company:
        abort(403)
    if not _owns_offer(offer_id, company["id"]):
        abort(404)

    execute(
        "UPDATE job_offers SET status='fermee' WHERE id=:id",
        id=offer_id,
    )
    flash("Offre fermée.", "success")
    return redirect(url_for("company.offres"))


# -------------------------------------------------------------------------
# Candidatures reçues
# -------------------------------------------------------------------------

@bp.route("/offres/<int:offer_id>/candidatures")
@role_required("entreprise")
def candidatures(offer_id):
    company = _get_company(current_user.id)
    if not company:
        abort(403)
    offer = _owns_offer(offer_id, company["id"])
    if not offer:
        abort(404)

    # Auto-marquer "envoyée" → "vue"
    execute(
        """
        UPDATE applications SET status='vue'
         WHERE offer_id = :oid AND status = 'envoyee'
        """,
        oid=offer_id,
    )

    offer = query_one("SELECT id, title FROM job_offers WHERE id = :id", id=offer_id)
    apps = query_all(
        """
        SELECT a.id, a.message, a.status, a.created_at,
               cp.full_name, cp.id AS profile_id, u.email
          FROM applications a
          JOIN candidate_profiles cp ON cp.id = a.profile_id
          JOIN users u ON u.id = cp.user_id
         WHERE a.offer_id = :oid
         ORDER BY a.created_at DESC
        """,
        oid=offer_id,
    )
    return render_template("company/candidatures.html", offer=offer, apps=apps)


@bp.route("/candidats/")
@role_required("entreprise")
def candidats():
    keyword = request.args.get("q", "").strip()
    page    = max(1, request.args.get("page", 1, type=int))
    per_page = 20
    offset  = (page - 1) * per_page

    conditions = ["cp.visibility = 'visible'"]
    params = {}
    if keyword:
        conditions.append(
            "(cp.full_name LIKE :kw OR cp.city LIKE :kw OR cp.summary LIKE :kw)"
        )
        params["kw"] = f"%{keyword}%"
    where = " AND ".join(conditions)

    total_row = query_one(
        f"SELECT COUNT(*) AS n FROM candidate_profiles cp WHERE {where}", **params
    )
    total = total_row["n"] if total_row else 0

    params["limit"]  = per_page
    params["offset"] = offset
    profiles = query_all(
        f"""
        SELECT cp.id, cp.full_name, cp.city, cp.country, cp.target_type,
               cp.level_num, cp.summary, cp.visibility
          FROM candidate_profiles cp
         WHERE {where}
         ORDER BY cp.updated_at DESC
         LIMIT :limit OFFSET :offset
        """,
        **params,
    )

    enriched = []
    for p in profiles:
        p_skills = query_all(
            "SELECT COALESCE(sr.label_fr, sr.label_en) AS label "
            "FROM profile_skills ps JOIN skills_ref sr ON sr.id = ps.skill_id "
            "WHERE ps.profile_id = :pid LIMIT 5",
            pid=p["id"],
        )
        enriched.append({**p, "skills": [s["label"] for s in p_skills]})
    profiles = enriched

    pages = max(1, (total + per_page - 1) // per_page)
    return render_template(
        "company/candidats.html",
        profiles=profiles, keyword=keyword,
        page=page, pages=pages, total=total,
    )


@bp.route("/candidat/<int:profile_id>")
@role_required("entreprise")
def profil_candidat(profile_id):
    company = _get_company(current_user.id)
    if not company:
        abort(403)

    # Accès autorisé si candidature reçue OU si le profil est visible publiquement
    has_application = query_one(
        """
        SELECT a.id FROM applications a
          JOIN job_offers jo ON jo.id = a.offer_id
         WHERE a.profile_id = :pid AND jo.company_id = :cid
         LIMIT 1
        """,
        pid=profile_id, cid=company["id"],
    )
    is_visible = query_one(
        "SELECT id FROM candidate_profiles WHERE id = :pid AND visibility = 'visible'",
        pid=profile_id,
    )
    if not has_application and not is_visible:
        abort(403)

    # Seulement les champs affichés à l'entreprise (pas d'identifiants internes,
    # ni de colonnes techniques du moteur)
    profile = query_one(
        """
        SELECT id, full_name, target_type, level_num, country, city,
               remote_pref, availability_date, summary
          FROM candidate_profiles WHERE id = :pid
        """,
        pid=profile_id,
    )
    if not profile:
        abort(404)

    skills = query_all(
        "SELECT ps.skill_id, ps.level, COALESCE(sr.label_fr, sr.label_en) AS label "
        "FROM profile_skills ps "
        "JOIN skills_ref sr ON sr.id = ps.skill_id "
        "WHERE ps.profile_id = :pid",
        pid=profile_id,
    )
    languages = query_all(
        "SELECT lang_code, level_cecrl FROM profile_languages WHERE profile_id = :pid",
        pid=profile_id,
    )
    experiences = query_all(
        "SELECT * FROM profile_experiences WHERE profile_id = :pid ORDER BY start_date DESC",
        pid=profile_id,
    )
    occupations = query_all(
        "SELECT po.occupation_id, po.rank_pos, "
        "COALESCE(o.label_fr, o.label_en) AS label "
        "FROM profile_occupations po "
        "JOIN occupations_ref o ON o.id = po.occupation_id "
        "WHERE po.profile_id = :pid ORDER BY po.rank_pos",
        pid=profile_id,
    )
    return render_template(
        "company/profil_candidat.html",
        profile=profile,
        skills=skills,
        languages=languages,
        experiences=experiences,
        occupations=occupations,
    )


@bp.route("/candidatures/<int:app_id>/statut", methods=["POST"])
@role_required("entreprise")
def maj_statut_candidature(app_id):
    company = _get_company(current_user.id)
    if not company:
        abort(403)

    app = query_one(
        """
        SELECT a.id, a.offer_id FROM applications a
          JOIN job_offers jo ON jo.id = a.offer_id
         WHERE a.id = :aid AND jo.company_id = :cid
        """,
        aid=app_id, cid=company["id"],
    )
    if not app:
        abort(404)

    new_status = request.form.get("status", "")
    allowed = ("vue", "entretien", "refusee", "acceptee")
    if new_status not in allowed:
        abort(400)

    execute("UPDATE applications SET status=:s WHERE id=:id", s=new_status, id=app_id)
    flash("Statut mis à jour.", "success")
    return redirect(url_for("company.candidatures", offer_id=app["offer_id"]))
