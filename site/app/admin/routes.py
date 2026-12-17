from flask import render_template, redirect, url_for, flash, abort, request
from flask_login import current_user

from app.admin import bp
from app.db import query_all, query_one, execute
from app.security import role_required
from app.email import envoyer_alerte


def _notifier_alertes(offer):
    """Envoie un e-mail aux candidats dont l'alerte immédiate correspond à l'offre."""
    alertes = query_all(
        """
        SELECT a.id, a.name, a.keywords, a.contract, a.city, a.frequency,
               u.email,
               cp.id AS profile_id
          FROM alerts a
          JOIN candidate_profiles cp ON cp.id = a.profile_id
          JOIN users u ON u.id = cp.user_id
         WHERE a.active = 1 AND a.frequency = 'immediate'
        """
    )
    for alerte in alertes:
        # Filtre contrat
        if alerte["contract"] and alerte["contract"] != offer["contract"]:
            continue
        # Filtre ville (insensible à la casse)
        if alerte["city"] and offer.get("city"):
            if alerte["city"].lower() not in offer["city"].lower():
                continue
        elif alerte["city"] and not offer.get("city"):
            continue
        # Filtre mots-clés : au moins un doit figurer dans titre ou description
        if alerte["keywords"]:
            kws = [k.strip().lower() for k in alerte["keywords"].split(",") if k.strip()]
            texte = (offer["title"] + " " + (offer.get("description") or "")).lower()
            if kws and not any(k in texte for k in kws):
                continue
        # Critères OK — envoi
        try:
            envoyer_alerte(
                email=alerte["email"],
                alert_name=alerte["name"],
                offer=offer,
                url=url_for("offers.detail", offer_id=offer["id"], _external=True),
                alerts_url=url_for("alerts.index", _external=True),
            )
        except Exception:
            pass  # Échec e-mail : on ne bloque pas la publication


def _audit(action, target_type=None, target_id=None):
    execute(
        """
        INSERT INTO audit_log (admin_user_id, action, target_type, target_id)
        VALUES (:uid, :action, :tt, :tid)
        """,
        uid=current_user.id, action=action,
        tt=target_type, tid=str(target_id) if target_id is not None else None,
    )


# -------------------------------------------------------------------------
# Dashboard
# -------------------------------------------------------------------------

@bp.route("/")
@role_required("admin")
def index():
    stats = {}
    for key, sql in [
        ("nb_users",        "SELECT COUNT(*) AS n FROM users"),
        ("nb_candidats",    "SELECT COUNT(*) AS n FROM users WHERE role='candidat'"),
        ("nb_entreprises",  "SELECT COUNT(*) AS n FROM users WHERE role='entreprise'"),
        ("nb_offres",       "SELECT COUNT(*) AS n FROM job_offers WHERE status='publiee'"),
        ("nb_en_attente",   "SELECT COUNT(*) AS n FROM job_offers WHERE status='en_attente'"),
        ("nb_candidatures", "SELECT COUNT(*) AS n FROM applications"),
        ("nb_candidatures_semaine",
         "SELECT COUNT(*) AS n FROM applications WHERE created_at >= DATE_SUB(NOW(), INTERVAL 7 DAY)"),
        ("nb_recos",        "SELECT COUNT(*) AS n FROM recommendations"),
        ("nb_recompute",    "SELECT COUNT(*) AS n FROM candidate_profiles WHERE needs_recompute = 1"),
        ("nb_corrections_attente",
         "SELECT COUNT(*) AS n FROM corrections WHERE status = 'en_attente'"),
    ]:
        row = query_one(sql)
        stats[key] = row["n"] if row else 0

    recent_logs = query_all(
        """
        SELECT al.action, al.target_type, al.target_id, al.created_at,
               u.email AS admin_email
          FROM audit_log al
          LEFT JOIN users u ON u.id = al.admin_user_id
         ORDER BY al.created_at DESC
         LIMIT 20
        """
    )
    return render_template("admin/index.html", stats=stats, recent_logs=recent_logs)


# -------------------------------------------------------------------------
# Modération des offres
# -------------------------------------------------------------------------

@bp.route("/offres/")
@role_required("admin")
def offres():
    status_filter = request.args.get("status", "en_attente")
    allowed = ("en_attente", "publiee", "fermee", "expiree", "brouillon", "doublon")
    if status_filter not in allowed:
        status_filter = "en_attente"

    offers = query_all(
        """
        SELECT jo.id, jo.title, jo.company_name, jo.contract, jo.city,
               jo.status, jo.created_at, jo.source,
               c.name AS company_official
          FROM job_offers jo
          LEFT JOIN companies c ON c.id = jo.company_id
         WHERE jo.status = :status
         ORDER BY jo.created_at DESC
         LIMIT 100
        """,
        status=status_filter,
    )
    counts = {}
    for s in allowed:
        row = query_one("SELECT COUNT(*) AS n FROM job_offers WHERE status = :s", s=s)
        counts[s] = row["n"] if row else 0

    return render_template("admin/offres.html",
                           offers=offers, status_filter=status_filter, counts=counts)


@bp.route("/offres/<int:offer_id>/publier", methods=["POST"])
@role_required("admin")
def publier_offre(offer_id):
    offer = query_one("SELECT id, status FROM job_offers WHERE id = :id", id=offer_id)
    if not offer:
        abort(404)
    if offer["status"] != "en_attente":
        flash("Cette offre n'est pas en attente de validation.", "warning")
        return redirect(url_for("admin.offres"))

    execute(
        "UPDATE job_offers SET status='publiee', listed_at=NOW() WHERE id=:id",
        id=offer_id,
    )
    _audit("publier_offre", "job_offer", offer_id)
    offre_publiee = query_one("SELECT * FROM job_offers WHERE id = :id", id=offer_id)
    if offre_publiee:
        _notifier_alertes(offre_publiee)
    flash("Offre publiée.", "success")
    return redirect(url_for("admin.offres"))


@bp.route("/offres/<int:offer_id>/rejeter", methods=["POST"])
@role_required("admin")
def rejeter_offre(offer_id):
    offer = query_one("SELECT id, status FROM job_offers WHERE id = :id", id=offer_id)
    if not offer:
        abort(404)

    execute(
        "UPDATE job_offers SET status='fermee' WHERE id=:id",
        id=offer_id,
    )
    _audit("rejeter_offre", "job_offer", offer_id)
    flash("Offre rejetée.", "success")
    return redirect(url_for("admin.offres"))


@bp.route("/offres/<int:offer_id>/doublon", methods=["POST"])
@role_required("admin")
def doublon_offre(offer_id):
    offer = query_one("SELECT id, status FROM job_offers WHERE id = :id", id=offer_id)
    if not offer:
        abort(404)
    if offer["status"] != "publiee":
        flash("Seule une offre publiée peut être marquée doublon.", "warning")
        return redirect(url_for("admin.offres", status="publiee"))

    execute(
        "UPDATE job_offers SET status='doublon' WHERE id=:id",
        id=offer_id,
    )
    _audit("doublon_offre", "job_offer", offer_id)
    flash("Offre marquée comme doublon — retirée de la liste publique.", "success")
    return redirect(url_for("admin.offres", status="publiee"))


# -------------------------------------------------------------------------
# Gestion des comptes
# -------------------------------------------------------------------------

@bp.route("/comptes/")
@role_required("admin")
def comptes():
    role_filter = request.args.get("role", "")
    search_q   = request.args.get("q", "").strip()
    etat_filter = request.args.get("etat", "")  # "actif" | "inactif" | ""

    conditions = []
    params: dict = {}

    if role_filter in ("candidat", "entreprise", "admin"):
        conditions.append("u.role = :role")
        params["role"] = role_filter
    else:
        role_filter = ""

    if search_q:
        conditions.append("u.email LIKE :q")
        params["q"] = f"%{search_q}%"

    if etat_filter == "actif":
        conditions.append("u.is_active = 1")
    elif etat_filter == "inactif":
        conditions.append("u.is_active = 0")
    else:
        etat_filter = ""

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    limit_clause = "" if conditions else "LIMIT 200"

    users = query_all(
        f"""
        SELECT u.id, u.email, u.role, u.is_active, u.email_verified,
               u.created_at,
               c.verified AS company_verified, c.id AS company_id
          FROM users u
          LEFT JOIN companies c ON c.user_id = u.id
         {where}
         ORDER BY u.created_at DESC
         {limit_clause}
        """,
        **params,
    )
    return render_template(
        "admin/comptes.html",
        users=users,
        role_filter=role_filter,
        search_q=search_q,
        etat_filter=etat_filter,
    )


@bp.route("/comptes/<int:user_id>/toggle", methods=["POST"])
@role_required("admin")
def toggle_compte(user_id):
    if user_id == current_user.id:
        flash("Vous ne pouvez pas désactiver votre propre compte.", "danger")
        return redirect(url_for("admin.comptes"))

    user = query_one("SELECT id, is_active FROM users WHERE id = :id", id=user_id)
    if not user:
        abort(404)

    new_state = 0 if user["is_active"] else 1
    execute("UPDATE users SET is_active=:s WHERE id=:id", s=new_state, id=user_id)
    _audit("toggle_compte", "user", user_id)
    flash(f"Compte {'activé' if new_state else 'désactivé'}.", "success")
    return redirect(url_for("admin.comptes"))


@bp.route("/entreprises/<int:company_id>/verifier", methods=["POST"])
@role_required("admin")
def verifier_entreprise(company_id):
    company = query_one("SELECT id, verified FROM companies WHERE id = :id", id=company_id)
    if not company:
        abort(404)

    new_state = 0 if company["verified"] else 1
    execute("UPDATE companies SET verified=:v WHERE id=:id", v=new_state, id=company_id)
    _audit("verifier_entreprise", "company", company_id)
    flash(f"Entreprise {'vérifiée' if new_state else 'non vérifiée'}.", "success")
    return redirect(url_for("admin.comptes", role="entreprise"))


# -------------------------------------------------------------------------
# Corrections humaines (tâche 7 & 8)
# -------------------------------------------------------------------------

@bp.route("/corrections/")
@role_required("admin")
def corrections():
    status_filter = request.args.get("status", "en_attente")
    allowed = ("en_attente", "validee", "rejetee")
    if status_filter not in allowed:
        status_filter = "en_attente"

    items = query_all(
        """
        SELECT c.id, c.kind, c.action, c.status, c.created_at,
               c.old_value, c.new_value, c.confidence_shown,
               jo.title AS offer_title, jo.id AS offer_id,
               u.email AS corrector_email,
               r.email AS reviewer_email,
               sr.label_fr AS skill_label,
               cp.id AS profile_id
          FROM corrections c
          JOIN job_offers jo ON jo.id = c.offer_id
          JOIN users u ON u.id = c.corrected_by
          LEFT JOIN users r ON r.id = c.reviewed_by
          LEFT JOIN skills_ref sr ON sr.id = c.skill_id
          LEFT JOIN candidate_profiles cp ON cp.id = c.profile_id
         WHERE c.status = :status
         ORDER BY c.created_at DESC
         LIMIT 200
        """,
        status=status_filter,
    )
    counts = {}
    for s in allowed:
        row = query_one("SELECT COUNT(*) AS n FROM corrections WHERE status = :s", s=s)
        counts[s] = row["n"] if row else 0

    return render_template("admin/corrections.html",
                           items=items, status_filter=status_filter, counts=counts)


@bp.route("/corrections/<int:corr_id>/valider", methods=["POST"])
@role_required("admin")
def valider_correction(corr_id):
    corr = query_one("SELECT id, status FROM corrections WHERE id = :id", id=corr_id)
    if not corr:
        abort(404)
    if corr["status"] != "en_attente":
        flash("Cette correction n'est pas en attente.", "warning")
        return redirect(url_for("admin.corrections"))

    execute(
        """
        UPDATE corrections
           SET status='validee', reviewed_by=:uid, reviewed_at=NOW()
         WHERE id=:id
        """,
        uid=current_user.id, id=corr_id,
    )
    _audit("valider_correction", "correction", corr_id)
    flash("Correction validée.", "success")
    return redirect(url_for("admin.corrections"))


@bp.route("/corrections/<int:corr_id>/rejeter", methods=["POST"])
@role_required("admin")
def rejeter_correction(corr_id):
    corr = query_one("SELECT id, status FROM corrections WHERE id = :id", id=corr_id)
    if not corr:
        abort(404)
    if corr["status"] != "en_attente":
        flash("Cette correction n'est pas en attente.", "warning")
        return redirect(url_for("admin.corrections"))

    execute(
        """
        UPDATE corrections
           SET status='rejetee', reviewed_by=:uid, reviewed_at=NOW()
         WHERE id=:id
        """,
        uid=current_user.id, id=corr_id,
    )
    _audit("rejeter_correction", "correction", corr_id)
    flash("Correction rejetée.", "info")
    return redirect(url_for("admin.corrections"))


@bp.route("/offres/<int:offer_id>/corriger", methods=["GET", "POST"])
@role_required("admin")
def corriger_offre(offer_id):
    offer = query_one(
        """
        SELECT jo.id, jo.title, jo.company_name, jo.occupation_id,
               occ.label_fr AS occupation_label
          FROM job_offers jo
          LEFT JOIN occupations_ref occ ON occ.id = jo.occupation_id
         WHERE jo.id = :id
        """,
        id=offer_id,
    )
    if not offer:
        abort(404)

    if request.method == "POST":
        action = request.form.get("action")

        if action in ("ajouter_skill", "retirer_skill"):
            skill_id = request.form.get("skill_id", type=int)
            if not skill_id:
                flash("Compétence non sélectionnée.", "warning")
                return redirect(url_for("admin.corriger_offre", offer_id=offer_id))
            corr_action = "ajouter" if action == "ajouter_skill" else "retirer"
            execute(
                """
                INSERT INTO corrections
                    (kind, offer_id, skill_id, action, corrected_by)
                VALUES ('skill_offre', :oid, :sid, :act, :uid)
                """,
                oid=offer_id, sid=skill_id, act=corr_action, uid=current_user.id,
            )
            _audit(f"correction_skill_{corr_action}", "job_offer", offer_id)
            flash(f"Correction de compétence ({corr_action}) enregistrée — en attente de validation.", "success")

        elif action == "remplacer_metier":
            new_occ_id = request.form.get("new_occupation_id", type=int)
            if not new_occ_id:
                flash("Métier non sélectionné.", "warning")
                return redirect(url_for("admin.corriger_offre", offer_id=offer_id))
            new_occ = query_one(
                "SELECT label_fr FROM occupations_ref WHERE id = :id", id=new_occ_id
            )
            execute(
                """
                INSERT INTO corrections
                    (kind, offer_id, action, old_value, new_value, corrected_by)
                VALUES ('metier_offre', :oid, 'remplacer', :old, :new, :uid)
                """,
                oid=offer_id,
                old=offer["occupation_label"] or "",
                new=new_occ["label_fr"] if new_occ else str(new_occ_id),
                uid=current_user.id,
            )
            _audit("correction_metier", "job_offer", offer_id)
            flash("Correction de métier enregistrée — en attente de validation.", "success")

        return redirect(url_for("admin.corriger_offre", offer_id=offer_id))

    skills_actuelles = query_all(
        """
        SELECT os.skill_id, os.importance, os.source,
               sr.label_fr, sr.label_en
          FROM offer_skills os
          JOIN skills_ref sr ON sr.id = os.skill_id
         WHERE os.offer_id = :oid
         ORDER BY sr.label_fr
        """,
        oid=offer_id,
    )
    skills_dispo = query_all(
        """
        SELECT id, label_fr, label_en
          FROM skills_ref
         ORDER BY label_fr
         LIMIT 500
        """
    )
    occupations_dispo = query_all(
        """
        SELECT id, label_fr
          FROM occupations_ref
         WHERE label_fr IS NOT NULL
         ORDER BY label_fr
         LIMIT 300
        """
    )
    corrections_en_cours = query_all(
        """
        SELECT c.id, c.kind, c.action, c.status, c.created_at,
               sr.label_fr AS skill_label,
               c.old_value, c.new_value
          FROM corrections c
          LEFT JOIN skills_ref sr ON sr.id = c.skill_id
         WHERE c.offer_id = :oid
         ORDER BY c.created_at DESC
         LIMIT 20
        """,
        oid=offer_id,
    )

    return render_template(
        "admin/offre_corriger.html",
        offer=offer,
        skills_actuelles=skills_actuelles,
        skills_dispo=skills_dispo,
        occupations_dispo=occupations_dispo,
        corrections_en_cours=corrections_en_cours,
    )
