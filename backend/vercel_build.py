"""Migrate and initialize the production database before Vercel serves requests."""

import os


def migrate_production() -> None:
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text
    from sqlalchemy.orm import Session

    from app.database import engine, seed_default_settings

    if engine.dialect.name != "postgresql":
        raise RuntimeError("The Vercel production build requires PostgreSQL.")
    config = Config("alembic.ini")
    with engine.begin() as connection:
        # Serialize overlapping deployments through the schema migration and seeding.
        connection.execute(text("SELECT pg_advisory_xact_lock(1245794902)"))
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
        with Session(bind=connection) as db:
            seed_default_settings(db)
            db.flush()


if __name__ == "__main__" and os.getenv("VERCEL_ENV") == "production":
    migrate_production()
