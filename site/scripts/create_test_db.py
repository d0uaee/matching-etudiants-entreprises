"""Crée (ou recrée) la base de test à partir de db/schema.sql et des migrations.

Pourquoi : les tests pytest écrivent et suppriment des lignes. Ils ne doivent
jamais tourner sur la vraie base `reco_emploi`. Ce script fabrique une base
séparée, vide, avec exactement le même schéma.

Utilisation (depuis le dossier site/) :
    python scripts/create_test_db.py

La base visée est celle de TEST_DATABASE_URL (fichier .env). Par sécurité,
son nom doit finir par « _test », sinon le script s'arrête sans rien faire.
"""
import os
import re
import sys
from pathlib import Path

import pymysql
from dotenv import load_dotenv
from sqlalchemy.engine import make_url

SITE_DIR = Path(__file__).resolve().parent.parent
DB_DIR = SITE_DIR.parent / "db"


def main():
    load_dotenv(SITE_DIR / ".env")
    raw_url = os.environ.get("TEST_DATABASE_URL")
    if not raw_url:
        sys.exit("TEST_DATABASE_URL manquant dans site/.env")
    url = make_url(raw_url)
    name = url.database or ""
    if not name.endswith("_test"):
        sys.exit(f"Refusé : la base de test doit finir par _test (reçu : {name!r}).")

    # Schéma : on remplace le nom de la vraie base par celui de la base de test.
    schema = (DB_DIR / "schema.sql").read_text(encoding="utf-8")
    schema = re.sub(r"\breco_emploi\b", name, schema)

    # Migrations : seulement les changements de structure. Les GRANT concernent
    # les comptes app_site / app_reco sur la vraie base, pas la base de test.
    # On retire donc les requêtes GRANT / REVOKE / FLUSH, mais on garde le reste
    # du fichier : une migration peut créer une table ET donner des droits
    # (ex. 005_corrections.sql). Ignorer le fichier entier oubliait la table.
    migrations = []
    for path in sorted((DB_DIR / "migrations").glob("*.sql")):
        sql = _sans_droits(path.read_text(encoding="utf-8"))
        if not _a_du_sql(sql):
            continue  # fichier qui ne contenait que des droits
        migrations.append((path.name, sql))

    conn = pymysql.connect(
        host=url.host or "localhost", port=url.port or 3306,
        user=url.username, password=url.password or "",
        charset="utf8mb4", client_flag=pymysql.constants.CLIENT.MULTI_STATEMENTS,
    )
    try:
        with conn.cursor() as cur:
            cur.execute(f"DROP DATABASE IF EXISTS `{name}`")
            _run(cur, schema)
            cur.execute(f"USE `{name}`")
            for file_name, sql in migrations:
                _run(cur, sql)
                print(f"migration appliquée : {file_name}")
        conn.commit()
    finally:
        conn.close()
    print(f"Base de test prête : {name}")


_DROITS = re.compile(r"^\s*(GRANT|REVOKE|FLUSH)\b[^;]*;", re.IGNORECASE | re.MULTILINE)


def _sans_droits(sql):
    """Retire les requêtes GRANT, REVOKE et FLUSH d'un script SQL."""
    return _DROITS.sub("", sql)


def _a_du_sql(sql):
    """Vrai s'il reste une requête une fois les commentaires « -- » et les lignes vides enlevés."""
    lignes = [l for l in sql.splitlines() if l.strip() and not l.strip().startswith("--")]
    return bool(lignes)


def _run(cur, sql):
    """Exécute un script de plusieurs requêtes et consomme tous les résultats."""
    cur.execute(sql)
    while cur.nextset():
        pass


if __name__ == "__main__":
    main()
