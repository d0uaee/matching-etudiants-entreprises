from flask import Blueprint

bp = Blueprint("competences", __name__)

from app.competences import routes  # noqa: E402, F401
