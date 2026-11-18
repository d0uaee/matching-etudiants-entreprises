from app.company import bp


@bp.route("/")
def index():
    return "Espace entreprise — implémenté à l'étape B5."
