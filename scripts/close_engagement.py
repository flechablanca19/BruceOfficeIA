#!/usr/bin/env python3
"""Cierra formalmente un engagement y desactiva sus autorizaciones vigentes.

Reglas:
  - El engagement pasa a `status='closed'` con `end_date` (por defecto hoy UTC).
  - Toda autorización `active` del engagement se desactiva:
      * `expired` si su `valid_until` ya pasó,
      * `revoked` si todavía estaba vigente (un engagement cerrado no debe
        conservar autorizaciones usables).
  - La acción queda registrada en `agent_logs` (approved_by_user=1).

Por defecto es DRY-RUN: muestra los cambios sin modificar la base.

Uso:
  python3 scripts/close_engagement.py --code ENG-2026-002
  python3 scripts/close_engagement.py --code ENG-2026-002 --apply
  python3 scripts/close_engagement.py --code ENG-2026-002 --end-date 2026-12-19 --apply
"""

from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bruce_lib import DEFAULT_DB, connect_db, parse_iso_utc  # noqa: E402


def _today_utc() -> str:
    """Fecha actual UTC en formato ``YYYY-MM-DD``."""
    return datetime.now(UTC).strftime("%Y-%m-%d")


def plan_closure(conn: sqlite3.Connection, code: str, end_date: str) -> dict:
    """Calcula (sin aplicar) el cierre del engagement y el estado de sus autorizaciones."""
    eng = conn.execute("SELECT * FROM engagements WHERE code = ?", (code,)).fetchone()
    if not eng:
        raise SystemExit(f"[ERROR] No existe el engagement '{code}'")

    now = datetime.now(UTC)
    rows = conn.execute(
        "SELECT id, auth_code, status, valid_until FROM authorizations "
        "WHERE engagement_id = ? ORDER BY id",
        (eng["id"],),
    ).fetchall()

    changes: list[dict] = []
    for a in rows:
        if a["status"] != "active":
            continue
        new_status = "expired" if parse_iso_utc(a["valid_until"]) <= now else "revoked"
        changes.append(
            {
                "id": int(a["id"]),
                "auth_code": a["auth_code"],
                "old_status": a["status"],
                "new_status": new_status,
                "valid_until": a["valid_until"],
            }
        )

    return {
        "engagement": dict(eng),
        "auth_changes": changes,
        "end_date": end_date,
        "already_closed": eng["status"] == "closed",
        "same_end_date": (eng["end_date"] or "") == end_date,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Cierra un engagement y desactiva sus autorizaciones."
    )
    parser.add_argument("--code", required=True, help="Código del engagement, ej. ENG-2026-002")
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--end-date", default=_today_utc(), help="Fecha de cierre YYYY-MM-DD (UTC)")
    parser.add_argument(
        "--apply", action="store_true", help="Aplica los cambios (sin esto es dry-run)"
    )
    args = parser.parse_args()

    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.end_date):
        raise SystemExit("[ERROR] --end-date debe tener formato YYYY-MM-DD")

    conn = connect_db(args.db, readonly=not args.apply)
    try:
        result = plan_closure(conn, args.code, args.end_date)
        eng = result["engagement"]
        if eng.get("start_date") and args.end_date < eng["start_date"]:
            raise SystemExit(
                f"[ERROR] --end-date ({args.end_date}) es anterior a "
                f"start_date ({eng['start_date']})"
            )
        changes = result["auth_changes"]

        print(
            f"[INFO] {eng['code']}: status={eng['status']} end_date={eng['end_date']} "
            f"-> status=closed end_date={args.end_date}"
        )
        for c in changes:
            print(
                f"  [{'APPLY' if args.apply else 'DRY-RUN'}] {c['auth_code']}: "
                f"{c['old_status']} -> {c['new_status']} (valid_until={c['valid_until']})"
            )

        no_changes = result["already_closed"] and result["same_end_date"] and not changes
        if no_changes:
            print("[OK] El engagement ya estaba cerrado y no hay autorizaciones activas.")
            return

        if not args.apply:
            print("[INFO] Dry-run: ejecutar con --apply para aplicar el cierre.")
            return

        with conn:
            for c in changes:
                conn.execute(
                    "UPDATE authorizations SET status = ? WHERE id = ?",
                    (c["new_status"], c["id"]),
                )
            conn.execute(
                "UPDATE engagements SET status = 'closed', end_date = ? WHERE id = ?",
                (args.end_date, eng["id"]),
            )
            expired = sum(1 for c in changes if c["new_status"] == "expired")
            revoked = sum(1 for c in changes if c["new_status"] == "revoked")
            summary = (
                f"[CIERRE-ENGAGEMENT] {eng['code']} cerrado con end_date={args.end_date}; "
                f"{len(changes)} autorización(es) desactivada(s) "
                f"({expired} expired, {revoked} revoked)."
            )
            conn.execute(
                """
                INSERT INTO agent_logs (
                    engagement_id, agent_name, action_summary, approved_by_user,
                    result, evidence_path
                ) VALUES (?, 'operations-director', ?, 1, 'ok', 'db/redteam.db')
                """,
                (eng["id"], summary),
            )

        print(
            f"[OK] {eng['code']} cerrado; {len(changes)} autorización(es) desactivada(s) "
            f"({sum(1 for c in changes if c['new_status'] == 'expired')} expired, "
            f"{sum(1 for c in changes if c['new_status'] == 'revoked')} revoked)."
        )
    except Exception:
        if args.apply:
            conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
