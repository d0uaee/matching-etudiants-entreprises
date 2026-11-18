from flask import render_template, current_app
from app.main import bp
from app.db import query_one


@bp.route("/")
def index():
    try:
        row = query_one("SELECT COUNT(*) AS n FROM job_offers WHERE status = 'publiee'")
        offers_count = row["n"] if row else 0
    except Exception:
        current_app.logger.exception("Impossible de lire le nombre d'offres")
        offers_count = None
    return render_template("index.html", offers_count=offers_count)
