import os
import pytest

os.environ.setdefault("SECRET_KEY", "cle-de-test-non-secrete")
os.environ.setdefault(
    "DATABASE_URL",
    "mysql+pymysql://root:root@localhost/reco_emploi_test",
)
os.environ.setdefault("TEST_DATABASE_URL", os.environ["DATABASE_URL"])

from app import create_app  # noqa: E402


@pytest.fixture()
def app():
    application = create_app("testing")
    yield application


@pytest.fixture()
def client(app):
    return app.test_client()
