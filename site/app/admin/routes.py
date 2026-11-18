from app.admin import bp
from app.security import role_required


@bp.route("/")
@role_required("admin")
def index():
    return "Administration — implémentée à l'étape B11."
