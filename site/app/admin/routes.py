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
    if role_filter in ("candidat", "entreprise", "admin"):
        users = query_all(
            """
            SELECT u.id, u.email, u.role, u.is_active, u.email_verified,
                   u.created_at,
                   c.verified AS company_verified, c.id AS company_id
              FROM users u
              LEFT JOIN companies c ON c.user_id = u.id
             WHERE u.role = :role
             ORDER BY u.created_at DESC
            """,
            role=role_filter,
        )
    else:
        role_filter = ""
        users = query_all(
            """
            SELECT u.id, u.email, u.role, u.is_active, u.email_verified,
                   u.created_at,
                   c.verified AS company_verified, c.id AS company_id
              FROM users u
              LEFT JOIN companies c ON c.user_id = u.id
             ORDER BY u.created_at DESC
             LIMIT 200
            """
        )
    return render_template("admin/comptes.html", users=users, role_filter=role_filter)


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
