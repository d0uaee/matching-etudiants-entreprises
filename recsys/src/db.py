import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

load_dotenv()

def get_engine():
    url = URL.create(
        "mysql+pymysql",
        username=os.getenv("DB_USER"),
        password=os.getenv("DB_PASS"),
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        database=os.getenv("DB_NAME", "reco_emploi"),
        query={"charset": "utf8mb4"},
    )
    return create_engine(url, pool_pre_ping=True)

if __name__ == "__main__":
    with get_engine().connect() as c:
        print("MySQL :", c.execute(text("SELECT VERSION()")).scalar())
        print("skills_ref :", c.execute(text("SELECT COUNT(*) FROM skills_ref")).scalar(), "lignes")