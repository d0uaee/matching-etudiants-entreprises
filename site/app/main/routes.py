from flask import render_template, current_app, request, jsonify
from flask_login import login_required, current_user
from app.main import bp
from app.db import query_one, query_all
from app.security import role_required


@bp.route("/")
def index():
    try:
        row = query_one("SELECT COUNT(*) AS n FROM job_offers WHERE status = 'publiee'")
        offers_count = row["n"] if row else 0
    except Exception:
        current_app.logger.exception("Impossible de lire le nombre d'offres")
        offers_count = None
    return render_template("index.html", offers_count=offers_count)


@bp.route("/tableau-de-bord")
@role_required("candidat")
def tableau_de_bord():
    """Tableau de bord étudiant (lecture seule, ajouté par la refonte UI).

    Rassemble des données déjà présentes en base : complétion du profil,
    meilleures recommandations, suivi des candidatures. Cette page n'écrit rien :
    elle ne crée pas de profil et n'enregistre pas d'« impression » (seule la page
    Recommandations le fait), pour ne pas fausser les retours envoyés au moteur.
    """
    from app.profile.routes import _completion_score  # même calcul que la page Profil

    profile = query_one(
        "SELECT * FROM candidate_profiles WHERE user_id = :uid", uid=current_user.id
    )
    data = {
        "profile": profile, "completion": 0, "checklist": [],
        "recos": [], "nb_recos": 0, "computed_at": None,
        "apps_by_status": {}, "recent_apps": [], "nb_cv": 0, "nb_alertes": 0,
    }
    if profile:
        pid = profile["id"]

        def count(sql):
            row = query_one(sql, pid=pid)
            return row["n"] if row else 0

        nb_skills = count("SELECT COUNT(*) AS n FROM profile_skills WHERE profile_id = :pid")
        nb_langs = count("SELECT COUNT(*) AS n FROM profile_languages WHERE profile_id = :pid")
        nb_exps = count("SELECT COUNT(*) AS n FROM profile_experiences WHERE profile_id = :pid")
        nb_occs = count("SELECT COUNT(*) AS n FROM profile_occupations WHERE profile_id = :pid")
        data["completion"] = _completion_score(profile, nb_skills, nb_langs, nb_exps, nb_occs)
        # Mêmes critères et mêmes points que _completion_score
        data["checklist"] = [
            ("Métier visé", bool(nb_occs), 20),
            ("Compétences", bool(nb_skills), 30),
            ("Expériences ou projets", bool(nb_exps), 20),
            ("Langues", bool(nb_langs), 10),
            ("Ville ou pays", bool(profile["country"] or profile["city"]), 10),
            ("Niveau d'études", profile["level_num"] is not None, 10),
        ]

        # Recommandations : mêmes filtres que la page Recommandations
        reco_filter = """
              FROM recommendations r
              JOIN job_offers jo ON jo.id = r.offer_id
             WHERE r.profile_id = :pid
               AND jo.status = 'publiee'
               AND NOT EXISTS (
                   SELECT 1 FROM feedback_events fe
                    WHERE fe.profile_id = r.profile_id AND fe.offer_id = r.offer_id
                      AND fe.event_type = 'rejet')
        """
        data["nb_recos"] = count("SELECT COUNT(*) AS n " + reco_filter)
        data["recos"] = query_all(
            "SELECT r.rank_pos, r.score, r.confidence, r.computed_at, "
            "jo.id AS offer_id, jo.title, jo.company_name, jo.city, jo.country "
            + reco_filter + " ORDER BY r.rank_pos ASC LIMIT 3",
            pid=pid,
        )
        if data["recos"]:
            data["computed_at"] = data["recos"][0]["computed_at"]

        data["apps_by_status"] = {
            r["status"]: r["n"] for r in query_all(
                "SELECT status, COUNT(*) AS n FROM applications "
                "WHERE profile_id = :pid GROUP BY status",
                pid=pid,
            )
        }
        data["recent_apps"] = query_all(
            """
            SELECT a.status, a.created_at, jo.id AS offer_id, jo.title, jo.company_name
              FROM applications a
              JOIN job_offers jo ON jo.id = a.offer_id
             WHERE a.profile_id = :pid
             ORDER BY a.created_at DESC
             LIMIT 4
            """,
            pid=pid,
        )
        data["nb_cv"] = count("SELECT COUNT(*) AS n FROM cv_files WHERE profile_id = :pid")
        data["nb_alertes"] = count(
            "SELECT COUNT(*) AS n FROM alerts WHERE profile_id = :pid AND active = 1"
        )
    return render_template("main/tableau_de_bord.html", **data)


@bp.route("/api/occupations")
@login_required
def api_occupations():
    q = request.args.get("q", "").strip()
    if len(q) < 2:
        return jsonify([])
    rows = query_all(
        "SELECT id, COALESCE(label_fr, label_en) AS label "
        "FROM occupations_ref "
        "WHERE label_fr LIKE :pat OR label_en LIKE :pat "
        "LIMIT 10",
        pat="%" + q + "%",
    )
    return jsonify([{"id": r["id"], "label": r["label"]} for r in rows])
