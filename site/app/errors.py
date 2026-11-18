import logging
from flask import render_template

logger = logging.getLogger(__name__)


def register_error_handlers(app):

    @app.errorhandler(403)
    def forbidden(e):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(e):
        logger.exception("Erreur serveur")
        return render_template("errors/500.html"), 500
