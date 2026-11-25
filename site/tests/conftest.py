import os
import pytest

os.environ.setdefault("SECRET_KEY", "cle-de-test-non-secrete")

# TEST_DATABASE_URL prend la priorité ; si absent, root sans mot de passe (XAMPP par défaut)
_default_test_url = "mysql+pymysql://root:@localhost/reco_emploi"
_test_url = os.environ.get("TEST_DATABASE_URL", _default_test_url)
# db.py lit os.environ["DATABASE_URL"] directement, donc on le synchronise
os.environ["TEST_DATABASE_URL"] = _test_url
os.environ["DATABASE_URL"] = _test_url

from app import create_app  # noqa: E402


@pytest.fixture()
def app():
    application = create_app("testing")
    yield application


@pytest.fixture()
def client(app):
    return app.test_client()
