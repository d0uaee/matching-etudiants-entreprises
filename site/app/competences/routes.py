"""B8 — Page des écarts de compétences (skill gaps).

Lit skill_gaps (écrit par le moteur A, étape A11) et profile_skills pour
afficher au candidat ses compétences acquises et celles à développer en
priorité, avec le nombre d'offres supplémentaires que chacune débloque.
"""
from flask import render_template
from flask_login import current_user

from app.competences import bp
from app.db import query_all, query_one
from app.security import role_required


def _get_profile_id(user_id):
    row = query_one(
        "SELECT id FROM candidate_profiles WHERE user_id = :uid", uid=user_id
    )
    return row["id"] if row else None


@bp.route("/")
@role_required("candidat")
def index():
    profile_id = _get_profile_id(current_user.id)

    # Compétences déjà acquises
    acquired = query_all(
        """
        SELECT ps.skill_id, ps.level,
               COALESCE(sr.label_fr, sr.label_en) AS label
          FROM profile_skills ps
          JOIN skills_ref sr ON sr.id = ps.skill_id
         WHERE ps.profile_id = :pid
         ORDER BY ps.level DESC, label
        """,
        pid=profile_id,
    ) if profile_id else []

    # Écarts de compétences (top 15 par priorité)
    gaps = query_all(
        """
        SELECT sg.skill_id, sg.priority, sg.offers_unlocked, sg.computed_at,
               COALESCE(sr.label_fr, sr.label_en) AS label
          FROM skill_gaps sg
          JOIN skills_ref sr ON sr.id = sg.skill_id
         WHERE sg.profile_id = :pid
         ORDER BY sg.priority DESC
         LIMIT 15
        """,
        pid=profile_id,
    ) if profile_id else []

    computed_at = gaps[0]["computed_at"] if gaps else None

    return render_template(
        "competences/index.html",
        acquired=acquired,
        gaps=gaps,
        computed_at=computed_at,
        has_data=bool(gaps),
    )
