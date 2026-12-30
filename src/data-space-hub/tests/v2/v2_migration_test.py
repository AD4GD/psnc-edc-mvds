"""The alembic migration creates exactly the tables that api/v2/db.py describes."""
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from api.v2.db import PtfBase
from sqlalchemy import create_engine, inspect
from sqlalchemy.pool import NullPool


def _ptf_only(name, type_, parent_names):
    return type_ != "table" or name.startswith("ptf_")


def test_the_migration_matches_the_models(database_url):
    engine = create_engine(database_url, poolclass=NullPool)
    with engine.connect() as conn:
        context = MigrationContext.configure(conn, opts={"compare_type": True, "include_name": _ptf_only})
        differences = compare_metadata(context, PtfBase.metadata)
    engine.dispose()

    assert differences == []


def test_the_v1_tables_are_still_there(database_url):
    engine = create_engine(database_url, poolclass=NullPool)
    tables = set(inspect(engine).get_table_names())
    engine.dispose()

    assert {"participant", "connector", "issued_credentials", "registration_request", "registration_token", "location"} <= tables
    assert {t.name for t in PtfBase.metadata.sorted_tables} <= tables
