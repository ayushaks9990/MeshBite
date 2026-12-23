import os

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

url = make_url(os.environ["DATABASE_URL"]).set(drivername="postgresql+psycopg")
db = create_engine(
    url, pool_pre_ping=True, pool_size=5, max_overflow=4, connect_args={"prepare_threshold": None}
)


def sql(c, q, *p):
    return c.exec_driver_sql(q, p)


def rows(c, q, *p):
    return [dict(r) for r in sql(c, q, *p).mappings()]


def one(c, q, *p):
    r = sql(c, q, *p).mappings().first()
    return dict(r) if r else None


def val(c, q, *p):
    return sql(c, q, *p).scalar()
