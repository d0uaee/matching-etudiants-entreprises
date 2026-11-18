from app.profile import bp


@bp.route("/")
def index():
    return "Profil candidat — implémenté à l'étape B3."
