import os
import logging

from flask import Flask
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_mail import Mail
from dotenv import load_dotenv

load_dotenv()

login_manager = LoginManager()
csrf = CSRFProtect()
limiter = Limiter(key_func=get_remote_address)
mail = Mail()


def create_app(config_name=None):
    if config_name is None:
        config_name = os.environ.get("FLASK_ENV", "development")

    app = Flask(__name__)

    from config import config as config_map
    app.config.from_object(config_map[config_name])

    if not app.debug:
        logging.basicConfig(level=logging.WARNING)

    login_manager.login_view = "auth.login"
    login_manager.session_protection = "strong"
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)
    mail.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        from app.auth.models import User
        from app.db import query_one
        row = query_one("SELECT * FROM users WHERE id = :id", id=int(user_id))
        return User(row) if row else None

    from app.main import bp as main_bp
    app.register_blueprint(main_bp)

    from app.auth import bp as auth_bp
    app.register_blueprint(auth_bp, url_prefix="/auth")

    from app.profile import bp as profile_bp
    app.register_blueprint(profile_bp, url_prefix="/profil")

    from app.offers import bp as offers_bp
    app.register_blueprint(offers_bp, url_prefix="/offres")

    from app.reco import bp as reco_bp
    app.register_blueprint(reco_bp, url_prefix="/recommandations")

    from app.company import bp as company_bp
    app.register_blueprint(company_bp, url_prefix="/entreprise")

    from app.admin import bp as admin_bp
    app.register_blueprint(admin_bp, url_prefix="/admin")

    from app.cv import bp as cv_bp
    app.register_blueprint(cv_bp, url_prefix="/cv")

    from app.alerts import bp as alerts_bp
    app.register_blueprint(alerts_bp, url_prefix="/alertes")

    from app.competences import bp as competences_bp
    app.register_blueprint(competences_bp, url_prefix="/competences")

    from app.errors import register_error_handlers
    register_error_handlers(app)

    @app.after_request
    def security_headers(response):
        """En-têtes HTTP de sécurité, ajoutés à chaque réponse (checklist sécurité, section 10).

        - Content-Security-Policy : le navigateur ne charge scripts, styles, images et
          requêtes que depuis le site lui-même ('self'). 'unsafe-inline' reste nécessaire
          pour les scripts et styles écrits dans les templates (limite connue).
        - frame-ancestors 'none' + X-Frame-Options : le site ne peut pas être affiché dans
          une iframe d'un autre site (protection contre le clickjacking).
        - X-Content-Type-Options : le navigateur respecte le type déclaré des fichiers.
        - Referrer-Policy : l'adresse complète des pages n'est pas transmise aux autres sites.
        """
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; "
            "object-src 'none'; "
            "base-uri 'self'; "
            "form-action 'self'; "
            "frame-ancestors 'none'",
        )
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    from commands import register_commands
    register_commands(app)

    return app
