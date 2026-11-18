from app.offers import bp


@bp.route("/")
def index():
    return "Offres — implémentées à l'étape B6."
