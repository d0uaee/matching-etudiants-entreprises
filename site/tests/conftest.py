import os
from pathlib import Path

import pytest
from dotenv import load_dotenv
from sqlalchemy.engine import make_url

# On lit site/.env AVANT tout le reste, pour connaître TEST_DATABASE_URL.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")
os.environ.setdefault("SECRET_KEY", "cle-de-test-non-secrete")

# TEST_DATABASE_URL prend la priorité ; si absent, root sans mot de passe (XAMPP par défaut)
_default_test_url = "mysql+pymysql://root:@localhost/reco_emploi_test"
_test_url = os.environ.get("TEST_DATABASE_URL", _default_test_url)

# Garde-fou : les tests créent et suppriment des lignes. Ils ne doivent jamais
# tourner sur la vraie base. Créer la base de test : python scripts/create_test_db.py
_test_db = make_url(_test_url).database or ""
if not _test_db.endswith("_test"):
    pytest.exit(
        f"Refusé : les tests doivent utiliser une base qui finit par _test (reçu : {_test_db!r}).",
        returncode=2,
    )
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
