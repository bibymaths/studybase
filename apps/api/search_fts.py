"""
Full-text search on studies, on SQLite and on PostgreSQL.

PostgreSQL searches ``studies.search_vector`` (a ``tsvector`` kept current by
a trigger) with ``plainto_tsquery('english', q)``: every word of ``q`` must
appear, as a word, after stemming.  On SQLite the same is done with an FTS5
table, ``studies_fts``, over ``name`` and ``description`` with the Porter
stemmer, kept current by triggers.

One known difference: PostgreSQL's English configuration drops stop words
("the", "of", ...) from the query; FTS5 does not, so on SQLite a stop word in
the query has to appear in the text.
"""

from __future__ import annotations

import re

from sqlalchemy import DDL, Float, Integer, event, text

FTS_TABLE = "studies_fts"

# Run in order after the ``studies`` table is created on SQLite.
SQLITE_DDL = [
    f"""CREATE VIRTUAL TABLE IF NOT EXISTS {FTS_TABLE} USING fts5(
        name, description,
        content='studies', content_rowid='id',
        tokenize='porter unicode61'
    )""",
    f"""CREATE TRIGGER IF NOT EXISTS studies_fts_ai AFTER INSERT ON studies BEGIN
        INSERT INTO {FTS_TABLE}(rowid, name, description)
        VALUES (new.id, new.name, new.description);
    END""",
    f"""CREATE TRIGGER IF NOT EXISTS studies_fts_ad AFTER DELETE ON studies BEGIN
        INSERT INTO {FTS_TABLE}({FTS_TABLE}, rowid, name, description)
        VALUES ('delete', old.id, old.name, old.description);
    END""",
    f"""CREATE TRIGGER IF NOT EXISTS studies_fts_au AFTER UPDATE OF name, description ON studies
    BEGIN
        INSERT INTO {FTS_TABLE}({FTS_TABLE}, rowid, name, description)
        VALUES ('delete', old.id, old.name, old.description);
        INSERT INTO {FTS_TABLE}(rowid, name, description)
        VALUES (new.id, new.name, new.description);
    END""",
    # Index rows that existed before the FTS table did.
    f"INSERT INTO {FTS_TABLE}({FTS_TABLE}) VALUES ('rebuild')",
]


# Run in order after the ``studies`` table is created on PostgreSQL.  The baseline
# migration (alembic/versions/0001_baseline.py) holds its own copy.
POSTGRES_DDL = [
    "CREATE INDEX IF NOT EXISTS idx_studies_fts ON studies USING GIN (search_vector)",
    "CREATE INDEX IF NOT EXISTS idx_studies_ontology ON studies USING GIN (ontology)",
    """CREATE OR REPLACE FUNCTION studies_search_vector_update()
    RETURNS TRIGGER LANGUAGE plpgsql AS $$
    BEGIN
        NEW.search_vector :=
            to_tsvector('english',
                coalesce(NEW.name, '') || ' ' || coalesce(NEW.description, ''));
        RETURN NEW;
    END;
    $$""",
    "DROP TRIGGER IF EXISTS trg_studies_search_vector ON studies",
    """CREATE TRIGGER trg_studies_search_vector
        BEFORE INSERT OR UPDATE OF name, description ON studies
        FOR EACH ROW EXECUTE FUNCTION studies_search_vector_update()""",
    """UPDATE studies
        SET search_vector = to_tsvector('english',
            coalesce(name, '') || ' ' || coalesce(description, ''))
        WHERE search_vector IS NULL""",
]


def register(studies_table) -> None:
    """Create the search index whenever ``studies`` is created.

    SQLite gets the FTS5 table and its triggers; PostgreSQL gets the
    ``search_vector`` trigger and the GIN indexes.
    """
    for statement in SQLITE_DDL:
        event.listen(studies_table, "after_create", DDL(statement).execute_if(dialect="sqlite"))
    for statement in POSTGRES_DDL:
        event.listen(studies_table, "after_create", DDL(statement).execute_if(dialect="postgresql"))


_WORD_RE = re.compile(r"\w+", re.UNICODE)


def match_expression(q: str, columns: list[str]) -> str | None:
    """Turn free text into an FTS5 query: every word, as a quoted string.

    Quoting every word means nothing in ``q`` is read as FTS5 syntax
    (``AND``, ``NEAR``, ``*``, ``column:``...).  Returns None when ``q`` holds
    no words, in which case nothing matches (as with an empty tsquery).
    """
    words = _WORD_RE.findall(q)
    if not words or not columns:
        return None
    phrase = " ".join('"' + w.replace('"', '""') + '"' for w in words)
    return "{" + " ".join(columns) + "} : (" + phrase + ")"


def ranked_matches(expression: str):
    """A subquery of matching studies: ``fts_id`` and ``fts_score``.

    ``fts_score`` is FTS5's BM25 negated, so that a higher score means a better
    match, as with PostgreSQL's ``ts_rank``.  Scores compare within one backend
    only.
    """
    return (
        text(
            f"SELECT rowid AS fts_id, -bm25({FTS_TABLE}) AS fts_score "
            f"FROM {FTS_TABLE} WHERE {FTS_TABLE} MATCH :fts_q"
        )
        .bindparams(fts_q=expression)
        .columns(fts_id=Integer, fts_score=Float)
        .subquery("fts")
    )
