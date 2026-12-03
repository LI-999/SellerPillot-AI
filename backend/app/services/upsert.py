"""Dialect-aware idempotent batch upsert helper (MySQL 8 & SQLite)."""

from collections.abc import Sequence
from typing import Any

from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import DeclarativeBase, Session


def upsert_rows(
    db: Session,
    model: type[DeclarativeBase],
    rows: Sequence[dict[str, Any]],
    *,
    conflict_columns: Sequence[str],
    update_columns: Sequence[str],
    chunk_size: int = 500,
) -> int:
    """Idempotently insert or update ``rows`` on MySQL or SQLite."""
    if not rows:
        return 0

    bind = db.get_bind()
    dialect_name = bind.dialect.name
    table = model.__table__

    for start in range(0, len(rows), chunk_size):
        batch = list(rows[start : start + chunk_size])
        if dialect_name == "mysql":
            stmt = mysql_insert(table).values(batch)
            update_mapping = {col: stmt.inserted[col] for col in update_columns}
            stmt = stmt.on_duplicate_key_update(**update_mapping)
        elif dialect_name == "sqlite":
            stmt = sqlite_insert(table).values(batch)
            update_mapping = {col: getattr(stmt.excluded, col) for col in update_columns}
            stmt = stmt.on_conflict_do_update(
                index_elements=list(conflict_columns),
                set_=update_mapping,
            )
        else:
            raise NotImplementedError(f"Unsupported SQL dialect for upsert: {dialect_name}")
        db.execute(stmt)

    return len(rows)
