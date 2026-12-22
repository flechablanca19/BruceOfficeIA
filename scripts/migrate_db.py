#!/usr/bin/env python3
"""Migración aditiva del esquema SQLite de BruceOfficeV1.0.

- Aplica `db/schema.sql` (solo CREATE ... IF NOT EXISTS).
- Agrega columnas faltantes con ALTER TABLE ADD COLUMN (no borra datos).
- Deja registro en `agent_logs` cuando hay cambios.

Uso: python3 scripts/migrate_db.py [--db db/redteam.db] [--dry-run]
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bruce_lib import DEFAULT_DB, REPO_ROOT, connect_db, iso_utc  # noqa: E402

SCHEMA_PATH = REPO_ROOT / "db" / "schema.sql"

# Columnas nuevas para bases creadas con el esquema v1.
COLUMN_MIGRATIONS: dict[str, list[tuple[str, str]]] = {
    "findings": [
        ("cve_ids", "TEXT"),
        ("verified_by", "TEXT"),
        ("verified_at", "TEXT"),
    ],
    "evidences": [
        ("tool", "TEXT"),
        ("target", "TEXT"),
        ("command", "TEXT"),
        ("collected_at", "TEXT"),
        ("verified", "INTEGER NOT NULL DEFAULT 0"),
    ],
    "agent_logs": [
        ("authorization_id", "INTEGER"),
        ("target", "TEXT"),
        ("command", "TEXT"),
        ("result", "TEXT"),
        ("model", "TEXT"),
        ("evidence_path", "TEXT"),
    ],
}


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    """Indica si existe una tabla en la base."""
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
    ).fetchone()
    return row is not None


def existing_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    """Devuelve el conjunto de columnas actuales de ``table``."""
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def migrate(db_path: Path, dry_run: bool = False) -> list[str]:
    """Aplica el esquema y migraciones aditivas; devuelve las acciones realizadas."""
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    actions: list[str] = []

    conn = connect_db(db_path, readonly=False)
    try:
        if dry_run:
            # En dry-run solo describimos cambios de columnas y tablas faltantes.
            for table, cols in COLUMN_MIGRATIONS.items():
                if not table_exists(conn, table):
                    actions.append(f"TABLA {table}: no existe (se creará con schema.sql)")
                    continue
                have = existing_columns(conn, table)
                for name, ddl in cols:
                    if name not in have:
                        actions.append(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
            return actions

        conn.executescript(schema_sql)
        actions.append("schema.sql aplicado (CREATE IF NOT EXISTS)")

        for table, cols in COLUMN_MIGRATIONS.items():
            have = existing_columns(conn, table)
            for name, ddl in cols:
                if name not in have:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
                    actions.append(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")

        if any(a.startswith("ALTER TABLE") for a in actions):
            conn.execute(
                """
                INSERT INTO agent_logs (engagement_id, agent_name, action_summary, approved_by_user, result)
                VALUES (NULL, 'database-engineer', ?, 1, 'ok')
                """,
                (
                    f"[MIGRACION-ESQUEMA {iso_utc()}] Migración aditiva aplicada: {len(actions)} operaciones.",
                ),
            )
        conn.commit()
    finally:
        conn.close()
    return actions


def main() -> None:
    parser = argparse.ArgumentParser(description="Migración aditiva del esquema SQLite.")
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    db_path = Path(args.db).expanduser()
    if not db_path.is_file():
        raise SystemExit(f"[ERROR] No existe la base de datos: {db_path}")

    actions = migrate(db_path, dry_run=args.dry_run)
    if not actions:
        print("[OK] Esquema ya actualizado; no hay cambios pendientes.")
        return
    prefix = "[DRY-RUN] " if args.dry_run else "[OK] "
    for action in actions:
        print(prefix + action)
    print(
        prefix + f"{len(actions)} operación(es)." + ("" if args.dry_run else " Migración aplicada.")
    )


if __name__ == "__main__":
    main()
