#!/usr/bin/env python3
"""Emite, lista o revoca autorizaciones explícitas del Operador.

Cada autorización queda vinculada a un engagement y a un activo de la tabla
`assets` (validado con la misma lógica deny-by-default de check_scope), con
manifiesto JSON canónico y SHA-256 en `scope_manifests`.

Uso:
  python3 scripts/authorize.py --code ENG-2026-002 --target 209.13.97.59 \
      --classes L1,L2 --tools nmap,curl --approval-ref "Chat Operador 2026-12-18: autorizo todo" \
      --valid-hours 12 --scope "Reconocimiento no destructivo"
  python3 scripts/authorize.py --list --code ENG-2026-002
  python3 scripts/authorize.py --revoke AUTH-20261218-a1b2c3
"""

from __future__ import annotations

import argparse
import hashlib
import secrets
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bruce_lib import (  # noqa: E402
    DEFAULT_DB,
    canonical_json,
    connect_db,
    emit_json,
    find_scope_matches,
    get_engagement,
    iso_utc,
    utc_now,
)

VALID_CLASSES = {"L0", "L1", "L2", "L3", "L4"}


def _parse_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [v.strip() for v in value.split(",") if v.strip()]


def create_authorization(args: argparse.Namespace) -> dict:
    """Crea y persiste una autorización con manifiesto canónico y SHA-256."""
    classes = [c.upper() for c in _parse_csv(args.classes)]
    if not classes or any(c not in VALID_CLASSES for c in classes):
        raise SystemExit(f"[ERROR] --classes inválidas. Use subconjunto de {sorted(VALID_CLASSES)}")
    tools = _parse_csv(args.tools)

    conn = connect_db(args.db, readonly=False)
    try:
        eng = get_engagement(conn, args.code)
        matches = find_scope_matches(conn, eng["id"], args.target)
        if not matches:
            raise SystemExit(
                f"[ERROR] El objetivo '{args.target}' no está en assets de {args.code}; "
                "autorización denegada (deny-by-default)."
            )
        # Se toma el activo más específico: IP exacta antes que red, host antes que dominio.
        asset = matches[0]

        if args.valid_hours <= 0 or args.valid_hours > 72:
            raise SystemExit("[ERROR] --valid-hours debe estar entre 1 y 72")
        now = utc_now()
        until = now + timedelta(hours=args.valid_hours)

        auth_code = f"AUTH-{now.strftime('%Y%m%d')}-{secrets.token_hex(3)}"
        manifest = {
            "manifest_version": 1,
            "auth_code": auth_code,
            "engagement_code": eng["code"],
            "asset_id": asset["id"],
            "target": args.target,
            "asset_identifier": asset["identifier"],
            "target_classes": classes,
            "allowed_tools": tools or None,
            "scope_summary": args.scope or (eng["scope_summary"] or ""),
            "approved_by": "Operador",
            "approval_ref": args.approval_ref,
            "valid_from": iso_utc(now),
            "valid_until": iso_utc(until),
            "issued_at": iso_utc(now),
            "nonce": secrets.token_hex(8),
        }
        manifest_json = canonical_json(manifest)
        manifest_sha = hashlib.sha256(manifest_json.encode("utf-8")).hexdigest()

        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO authorizations (
                auth_code, engagement_id, asset_id, target, target_classes, allowed_tools,
                scope_summary, approved_by, approval_ref, valid_from, valid_until,
                body_sha256, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'Operador', ?, ?, ?, ?, 'active')
            """,
            (
                auth_code,
                eng["id"],
                asset["id"],
                args.target,
                canonical_json(classes),
                ",".join(tools) if tools else None,
                manifest["scope_summary"],
                args.approval_ref,
                manifest["valid_from"],
                manifest["valid_until"],
                manifest_sha,
            ),
        )
        auth_id = cur.lastrowid
        cur.execute(
            """
            INSERT INTO scope_manifests (authorization_id, engagement_id, manifest_json, manifest_sha256)
            VALUES (?, ?, ?, ?)
            """,
            (auth_id, eng["id"], manifest_json, manifest_sha),
        )
        cur.execute(
            """
            INSERT INTO agent_logs (engagement_id, agent_name, action_summary, approved_by_user,
                                    authorization_id, target, result)
            VALUES (?, 'operations-director', ?, 1, ?, ?, 'authorization_created')
            """,
            (
                eng["id"],
                f"[AUTORIZACION {auth_code}] {manifest['scope_summary']} | ref: {args.approval_ref}",
                auth_id,
                args.target,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "auth_code": auth_code,
        "asset_id": asset["id"],
        "target": args.target,
        "classes": classes,
        "allowed_tools": tools or None,
        "valid_from": manifest["valid_from"],
        "valid_until": manifest["valid_until"],
        "body_sha256": manifest_sha,
    }


def list_authorizations(args: argparse.Namespace) -> None:
    """Lista autorizaciones (opcionalmente filtradas por engagement) en JSON."""
    conn = connect_db(args.db, readonly=True)
    try:
        params: list = []
        where = ""
        if args.code:
            eng = get_engagement(conn, args.code)
            where = "WHERE a.engagement_id = ?"
            params.append(eng["id"])
        rows = conn.execute(
            f"""
            SELECT a.auth_code, e.code AS engagement_code, a.target, a.target_classes,
                   a.allowed_tools, a.status, a.valid_from, a.valid_until, a.approval_ref,
                   a.body_sha256
            FROM authorizations a JOIN engagements e ON e.id = a.engagement_id
            {where}
            ORDER BY a.id DESC
            """,
            params,
        ).fetchall()
        emit_json([dict(r) for r in rows])
    finally:
        conn.close()


def revoke_authorization(args: argparse.Namespace) -> None:
    """Marca una autorización como ``revoked`` y registra la acción."""
    conn = connect_db(args.db, readonly=False)
    try:
        row = conn.execute(
            "SELECT id FROM authorizations WHERE auth_code = ?", (args.revoke,)
        ).fetchone()
        if not row:
            raise SystemExit(f"[ERROR] No existe la autorización '{args.revoke}'")
        conn.execute("UPDATE authorizations SET status = 'revoked' WHERE id = ?", (row["id"],))
        conn.execute(
            """
            INSERT INTO agent_logs (agent_name, action_summary, approved_by_user, authorization_id, result)
            VALUES ('operations-director', ?, 1, ?, 'authorization_revoked')
            """,
            (f"[REVOCACION {args.revoke}] Autorización revocada por el Operador.", row["id"]),
        )
        conn.commit()
        print(f"[OK] Autorización revocada: {args.revoke}")
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Gestión de autorizaciones con manifiesto.")
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--code", help="Código de engagement")
    parser.add_argument("--target", help="Objetivo autorizado (debe estar en assets)")
    parser.add_argument("--classes", default="L1,L2", help="Clases permitidas (L1,L2,...)")
    parser.add_argument(
        "--tools", default="", help="Lista CSV de herramientas permitidas (vacío = todas)"
    )
    parser.add_argument("--scope", default="", help="Descripción del alcance autorizado")
    parser.add_argument("--approval-ref", default="", help="Referencia de aprobación del Operador")
    parser.add_argument("--valid-hours", type=int, default=12, help="Vigencia en horas (1-72)")
    parser.add_argument("--list", action="store_true", help="Listar autorizaciones")
    parser.add_argument("--revoke", metavar="AUTH_CODE", help="Revocar una autorización")
    args = parser.parse_args()

    if args.list:
        list_authorizations(args)
        return
    if args.revoke:
        revoke_authorization(args)
        return

    missing = [
        name
        for name, val in (
            ("--code", args.code),
            ("--target", args.target),
            ("--approval-ref", args.approval_ref),
        )
        if not val
    ]
    if missing:
        raise SystemExit("[ERROR] Faltan argumentos: " + ", ".join(missing))

    result = create_authorization(args)
    emit_json(result)
    print(
        f"[OK] Autorización emitida: {result['auth_code']} (vence {result['valid_until']})",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
