"""Database setup for the FastAPI Users sample application."""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

DATABASE_URL = "sqlite:///./users.db"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Declarative base for SQLAlchemy ORM models."""


def get_session() -> Generator[Session, None, None]:
    """Yield a scoped SQLAlchemy session and always close it on exit."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
