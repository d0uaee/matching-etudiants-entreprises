import os
import logging
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)

engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)


def query_all(sql, **params):
    with engine.connect() as c:
        return c.execute(text(sql), params).mappings().all()


def query_one(sql, **params):
    with engine.connect() as c:
        return c.execute(text(sql), params).mappings().first()


def execute(sql, **params):
    with engine.begin() as c:
        return c.execute(text(sql), params)
