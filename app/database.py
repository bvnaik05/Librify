"""Database initialization and configuration."""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# Base class for all models
Base = declarative_base()


def init_db(database_url='sqlite:///librify.db'):
    """Initialize database connection and create engine."""
    engine = create_engine(database_url, echo=True)
    Session = sessionmaker(bind=engine)
    return engine, Session


def create_all_tables(engine):
    """Create all database tables."""
    Base.metadata.create_all(engine)
