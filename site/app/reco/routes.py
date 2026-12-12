import json
from flask import render_template, redirect, url_for, abort, flash
from flask_login import current_user

from app.reco import bp
from sqlalchemy import text

from app.db import query_all, query_one, execute, engine
from app.security import role_required


def _get_profile_id(user_id):
    row = query_one("SELECT id FROM candidate_profiles WHERE user_id = :uid", uid=user_id)
    return row["id"] if row else None


@bp.route("/")
@role_required("candidat")
def index():
    profile_id = _get_profile_id(current_user.id)
    recos = []
    if profile_id:
        rows = query_all(
            """
            SELECT r.rank_pos, r.score, r.confidence, r.explanation, r.computed_at,
                   jo.id AS offer_id, jo.title, jo.company_name, jo.city,
                   jo.country, jo.contract, jo.remote, jo.deadline, jo.source_url
              FROM recommendations r
              JOIN job_offers jo ON jo.id = r.offer_id
             WHERE r.profile_id = :pid
               AND jo.status = 'publiee'
               AND NOT EXISTS (
                   SELECT 1 FROM feedback_events fe
                    WHERE fe.profile_id = r.profile_id
                      AND fe.offer_id = r.offer_id
                      AND fe.event_type = 'rejet'
               )
             ORDER BY r.rank_pos ASC
             LIMIT 20
            """,
            pid=profile_id,
        )
        for row in rows:
            expl = {}
            if row["explanation"]:
                try:
                    expl = json.loads(row["explanation"]) if isinstance(row["explanation"], str) else row["explanation"]
                except (ValueError, TypeError):
                    expl = {}
            recos.append({**row, "expl": expl})

        # Enregistre une impression pour chaque reco affichée,
        # en une seule transaction (une requête groupée au lieu d'une par offre)
        if recos:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO feedback_events "
                        "(profile_id, offer_id, event_type, position_shown) "
                        "VALUES (:pid, :oid, 'impression', :pos)"
                    ),
                    [{"pid": profile_id, "oid": r["offer_id"], "pos": r["rank_pos"]}
                     for r in recos],
                )

    computed_at = recos[0]["computed_at"] if recos else None

    needs_recompute = False
    if profile_id:
        row = query_one(
            "SELECT needs_recompute FROM candidate_profiles WHERE id = :pid",
            pid=profile_id,
        )
        needs_recompute = bool(row and row["needs_recompute"])

    return render_template("reco/index.html",
                           recos=recos, computed_at=computed_at,
                           needs_recompute=needs_recompute)


@bp.route("/<int:offer_id>/voir")
@role_required("candidat")
def voir(offer_id):
    """Enregistre un clic et redirige vers le détail de l'offre."""
    profile_id = _get_profile_id(current_user.id)
    if profile_id:
        execute(
            """
            INSERT IGNORE INTO feedback_events
                (profile_id, offer_id, event_type)
            VALUES (:pid, :oid, 'vue')
            """,
            pid=profile_id, oid=offer_id,
        )
    return redirect(url_for("offers.detail", offer_id=offer_id))


@bp.route("/<int:offer_id>/pertinent", methods=["POST"])
@role_required("candidat")
def pertinent(offer_id):
    """Enregistre un retour positif dans le registre des corrections."""
    profile_id = _get_profile_id(current_user.id)
    if profile_id:
        conf_row = query_one(
            "SELECT confidence FROM recommendations WHERE profile_id = :pid AND offer_id = :oid",
            pid=profile_id, oid=offer_id,
        )
        confidence_shown = conf_row["confidence"] if conf_row else None
        execute(
            """
            INSERT INTO corrections
                (kind, offer_id, profile_id, action, confidence_shown, corrected_by)
            VALUES ('pertinence', :oid, :pid, 'pertinent', :conf, :uid)
            """,
            oid=offer_id, pid=profile_id, conf=confidence_shown, uid=current_user.id,
        )
    flash("Merci pour votre retour !", "success")
    return redirect(url_for("reco.index"))


@bp.route("/<int:offer_id>/rejeter", methods=["POST"])
@role_required("candidat")
def rejeter(offer_id):
    """Rejet : masque l'offre, marque needs_recompute, enregistre une correction."""
    profile_id = _get_profile_id(current_user.id)
    if profile_id:
        conf_row = query_one(
            "SELECT confidence FROM recommendations WHERE profile_id = :pid AND offer_id = :oid",
            pid=profile_id, oid=offer_id,
        )
        confidence_shown = conf_row["confidence"] if conf_row else None
        with engine.begin() as conn:
            conn.execute(
                text("""
                INSERT IGNORE INTO feedback_events
                    (profile_id, offer_id, event_type)
                VALUES (:pid, :oid, 'rejet')
                """),
                {"pid": profile_id, "oid": offer_id},
            )
            conn.execute(
                text("UPDATE candidate_profiles SET needs_recompute = 1 WHERE id = :pid"),
                {"pid": profile_id},
            )
            conn.execute(
                text("""
                INSERT INTO corrections
                    (kind, offer_id, profile_id, action, confidence_shown, corrected_by)
                VALUES ('pertinence', :oid, :pid, 'non_pertinent', :conf, :uid)
                """),
                {"oid": offer_id, "pid": profile_id, "conf": confidence_shown, "uid": current_user.id},
            )
    flash("Offre masquée de vos recommandations.", "info")
    return redirect(url_for("reco.index"))
