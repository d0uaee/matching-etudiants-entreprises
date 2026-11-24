from flask import render_template, current_app, request, jsonify
from flask_login import login_required
from app.main import bp
from app.db import query_one, query_all


@bp.route("/")
def index():
    try:
        row = query_one("SELECT COUNT(*) AS n FROM job_offers WHERE status = 'publiee'")
        offers_count = row["n"] if row else 0
    except Exception:
        current_app.logger.exception("Impossible de lire le nombre d'offres")
        offers_count = None
    return render_template("index.html", offers_count=offers_count)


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
        pat=q + "%",
    )
    return jsonify([{"id": r["id"], "label": r["label"]} for r in rows])
