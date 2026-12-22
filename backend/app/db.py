import os
from . import config  # noqa: F401 - loads local .env before reading settings
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.pool import StaticPool

DB_URL = os.getenv("TESTORA_DB_URL", "sqlite:///./testora.db")
connect_args = {"check_same_thread": False} if DB_URL.startswith("sqlite") else {}

if DB_URL in ("sqlite://", "sqlite:///:memory:"):
    engine = create_engine(
        DB_URL,
        connect_args=connect_args,
        poolclass=StaticPool,
    )
else:
    engine = create_engine(DB_URL, connect_args=connect_args)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
