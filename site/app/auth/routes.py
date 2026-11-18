from app.auth import bp


@bp.route("/connexion")
def login():
    return "Connexion — implémentée à l'étape B2."


@bp.route("/inscription")
def register():
    return "Inscription — implémentée à l'étape B2."


@bp.route("/deconnexion")
def logout():
    return "Déconnexion — implémentée à l'étape B2."
