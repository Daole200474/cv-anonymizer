from src.ui.database import _hybrid_row_factory, _postgres_sql


def test_postgres_row_factory_accepts_statements_without_returned_rows():
    class CursorWithoutResult:
        description = None

    make_row = _hybrid_row_factory(CursorWithoutResult())

    assert make_row(()) == ()


def test_postgres_translation_for_existing_sqlite_transaction_and_migrations():
    assert _postgres_sql("BEGIN IMMEDIATE") == "BEGIN"
    assert "information_schema.columns" in _postgres_sql("pragma table_info(jobs)")
    assert _postgres_sql("alter table jobs add column score real") == (
        "alter table jobs add column IF NOT EXISTS score real"
    )


def test_postgres_translation_for_parameterized_insert_and_placeholders():
    assert _postgres_sql("insert or ignore into jobs (id) values (?)") == (
        "insert into jobs (id) values (%s) ON CONFLICT DO NOTHING"
    )


def test_postgres_translation_escapes_literal_percent_before_restoring_parameters():
    assert _postgres_sql("select id from submissions where path like 's3://%' and id=?") == (
        "select id from submissions where path like 's3://%%' and id=%s"
    )
