from app.reco import bp


@bp.route("/")
def index():
    return "Recommandations — implémentées à l'étape B7."
