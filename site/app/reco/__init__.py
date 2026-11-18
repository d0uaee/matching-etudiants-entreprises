from flask import Blueprint

bp = Blueprint("reco", __name__)

from app.reco import routes  # noqa: E402, F401
