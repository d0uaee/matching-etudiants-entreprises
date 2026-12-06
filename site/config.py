import os

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class Config:
    SECRET_KEY = os.environ["SECRET_KEY"]
    DATABASE_URL = os.environ["DATABASE_URL"]
    DEBUG = False
    TESTING = False
    WTF_CSRF_ENABLED = True
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 Mo
    CV_UPLOAD_FOLDER    = os.path.join(_BASE_DIR, "storage", "cv")
    PHOTO_UPLOAD_FOLDER = os.path.join(_BASE_DIR, "storage", "photos")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    # Flask-Mail
    MAIL_SERVER   = os.environ.get("MAIL_SERVER", "localhost")
    MAIL_PORT     = int(os.environ.get("MAIL_PORT", 1025))
    MAIL_USE_TLS  = os.environ.get("MAIL_USE_TLS", "false").lower() == "true"
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD")
    MAIL_DEFAULT_SENDER = os.environ.get("MAIL_DEFAULT_SENDER", "noreply@matching-ensam.ma")


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    RATELIMIT_ENABLED = False
    DATABASE_URL = os.environ.get(
        "TEST_DATABASE_URL",
        "mysql+pymysql://root:root@localhost/reco_emploi_test",
    )
    MAIL_SUPPRESS_SEND = True


class ProductionConfig(Config):
    SESSION_COOKIE_SECURE = True


config = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
