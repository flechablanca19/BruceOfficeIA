#!/usr/bin/env python3
"""Ejecuta un comando de evidencia bajo autorización verificable y guarda
stdout/stderr/exit code + manifest con SHA-256.

Requisitos antes de ejecutar (deny-by-default):
  1. Autorización existente, `status='active'` y vigente.
  2. El engagement coincide.
  3. El target cae dentro del objetivo autorizado y del activo en `assets`.
  4. La herramienta (`--tool`) está permitida por la autorización.

Uso:
  python3 scripts/run_evidence.py --code ENG --auth AUTH-... --target 127.0.0.1 \
      --tool nmap -- nmap -sT -Pn -p 5000 127.0.0.1
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shlex
import sqlite3
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bruce_lib import (  # noqa: E402
    DEFAULT_DB,
    REPO_ROOT,
    connect_db,
    emit_json,
    find_secret_hits,
    get_engagement,
    iso_utc,
    parse_iso_utc,
    redact_secrets,
    sha256_bytes,
    sha256_file,
    target_matches_asset,
    utc_now,
    write_private,
)


def _deny(message: str, code: int = 4) -> None:
    """Aborta la ejecución con código de salida ``code`` y mensaje ``[DENY]``."""
    print(f"[DENY] {message}", file=sys.stderr)
    raise SystemExit(code)


def _load_authorization(conn: sqlite3.Connection, auth_code: str) -> sqlite3.Row:
    """Busca una autorización por ``auth_code`` o deniega si no existe."""
    row = conn.execute("SELECT * FROM authorizations WHERE auth_code = ?", (auth_code,)).fetchone()
    if not row:
        _deny(f"No existe la autorización '{auth_code}'")
    return row


def _validate(conn: sqlite3.Connection, args: argparse.Namespace, auth: sqlite3.Row) -> None:
    """Valida vigencia, alcance, activo y herramienta; deniega si algo no cuadra."""
    eng = get_engagement(conn, args.code)
    if auth["engagement_id"] != eng["id"]:
        _deny("La autorización no pertenece al engagement indicado")

    if auth["status"] == "revoked":
        _deny("Autorización revocada")
    if auth["status"] == "expired" or parse_iso_utc(auth["valid_until"]) <= utc_now():
        conn.execute("UPDATE authorizations SET status = 'expired' WHERE id = ?", (auth["id"],))
        conn.commit()
        _deny(f"Autorización expirada (válida hasta {auth['valid_until']})")

    # target autorizado
    same_target = args.target.strip() == auth["target"].strip()
    inside_asset = target_matches_asset(args.target, auth["target"], "ip") or target_matches_asset(
        args.target, auth["target"], "domain"
    )
    if not same_target and not inside_asset:
        _deny(f"Target '{args.target}' no coincide con la autorización '{auth['target']}'")

    # alcance vigente en assets
    asset = conn.execute(
        "SELECT id, identifier, asset_type FROM assets WHERE id = ?", (auth["asset_id"],)
    ).fetchone()
    if not asset or not target_matches_asset(args.target, asset["identifier"], asset["asset_type"]):
        _deny(f"Target '{args.target}' fuera del activo autorizado #{auth['asset_id']}")

    # herramienta permitida
    allowed_tools = [t.strip() for t in (auth["allowed_tools"] or "").split(",") if t.strip()]
    if allowed_tools and args.tool not in allowed_tools:
        _deny(f"Herramienta '{args.tool}' no permitida (permitidas: {', '.join(allowed_tools)})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Ejecución de evidencia con manifiesto y hash.")
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--code", required=True)
    parser.add_argument("--auth", required=True, help="Código AUTH-...")
    parser.add_argument("--target", required=True)
    parser.add_argument("--tool", required=True)
    parser.add_argument("--out-root", default=str(REPO_ROOT / "evidence"))
    parser.add_argument(
        "--timeout", type=int, default=0, help="Timeout en segundos (0 = sin límite)"
    )
    parser.add_argument("--note", default="", help="Nota libre para el manifiesto")
    parser.add_argument(
        "--propagate-exit", action="store_true", help="Devolver el exit code de la herramienta"
    )
    parser.add_argument("cmd", nargs=argparse.REMAINDER, help="Comando tras '--'")
    args = parser.parse_args()

    cmd = list(args.cmd)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        raise SystemExit("[ERROR] Falta el comando a ejecutar (usar '-- <comando> ...')")

    conn = connect_db(args.db, readonly=False)
    try:
        eng = get_engagement(conn, args.code)
        auth = _load_authorization(conn, args.auth)
        _validate(conn, args, auth)

        started = utc_now()
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                timeout=args.timeout if args.timeout > 0 else None,
                check=False,
            )
            stdout, stderr, exit_code = proc.stdout, proc.stderr, proc.returncode
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout or b""
            stderr = (exc.stderr or b"") + b"\n[TIMEOUT] comando excedio el tiempo limite\n"
            exit_code = 124
        except FileNotFoundError as exc:
            _deny(f"No se encontró el ejecutable: {exc}", code=3)

        finished = utc_now()
        run_id = f"RUN-{started.strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(3)}"
        run_dir = Path(args.out_root) / eng["code"] / "runs" / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(run_dir, 0o700)

        stdout_text = stdout.decode("utf-8", errors="replace")
        stderr_text = stderr.decode("utf-8", errors="replace")
        warnings = len(find_secret_hits(stdout_text)) + len(find_secret_hits(stderr_text))

        stdout_path = write_private(run_dir / "stdout.txt", stdout)
        stderr_path = write_private(run_dir / "stderr.txt", stderr)

        # El comando puede contener credenciales (p. ej. tokens en URL/headers):
        # se redactan antes de persistirlas en meta.json, manifiesto, BD y logs.
        stored_argv = [redact_secrets(part) for part in cmd]
        stored_command = shlex.join(stored_argv)
        command_redacted = stored_argv != cmd

        meta = {
            "run_id": run_id,
            "engagement": eng["code"],
            "auth_code": auth["auth_code"],
            "authorization_body_sha256": auth["body_sha256"],
            "target": args.target,
            "tool": args.tool,
            "command_argv": stored_argv,
            "command": stored_command,
            "command_redacted": command_redacted,
            "started_at": iso_utc(started),
            "finished_at": iso_utc(finished),
            "exit_code": exit_code,
            "note": args.note,
            "stdout_bytes": len(stdout),
            "stderr_bytes": len(stderr),
            "secret_pattern_warnings": warnings,
        }
        meta_path = write_private(
            run_dir / "meta.json", json.dumps(meta, indent=2, ensure_ascii=False)
        )

        manifest = {
            "manifest_version": 1,
            "run_id": run_id,
            "meta": meta,
            "files": {
                "stdout.txt": {"sha256": sha256_bytes(stdout), "size": len(stdout)},
                "stderr.txt": {"sha256": sha256_bytes(stderr), "size": len(stderr)},
                "meta.json": {"sha256": sha256_file(meta_path), "size": meta_path.stat().st_size},
            },
        }
        manifest_path = write_private(
            run_dir / "manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False)
        )
        manifest_sha = sha256_file(manifest_path)
        manifest_rel = (
            str(manifest_path.resolve().relative_to(REPO_ROOT))
            if manifest_path.resolve().is_relative_to(REPO_ROOT)
            else str(manifest_path)
        )

        conn.execute(
            """
            INSERT INTO evidence_runs (
                run_id, engagement_id, authorization_id, target, tool, command,
                exit_code, started_at, finished_at, manifest_path, manifest_sha256
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                eng["id"],
                auth["id"],
                args.target,
                args.tool,
                meta["command"],
                exit_code,
                meta["started_at"],
                meta["finished_at"],
                manifest_rel,
                manifest_sha,
            ),
        )
        conn.execute(
            """
            INSERT INTO agent_logs (
                engagement_id, agent_name, action_summary, approved_by_user,
                authorization_id, target, command, result, evidence_path
            ) VALUES (?, 'penetration-tester', ?, 1, ?, ?, ?, ?, ?)
            """,
            (
                eng["id"],
                f"[EVIDENCIA {run_id}] {args.tool} sobre {args.target} (exit {exit_code})",
                auth["id"],
                args.target,
                meta["command"],
                f"exit={exit_code}",
                manifest_rel,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    emit_json(
        {
            "run_id": run_id,
            "exit_code": exit_code,
            "manifest_path": str(manifest_path),
            "manifest_sha256": manifest_sha,
            "stdout_path": str(stdout_path),
            "stderr_path": str(stderr_path),
            "secret_pattern_warnings": warnings,
        }
    )
    if command_redacted:
        print(
            "[WARN] Se redactaron secretos del comando antes de guardarlo en la evidencia.",
            file=sys.stderr,
        )
    if warnings:
        print(
            f"[WARN] {warnings} coincidencia(s) de patrón de secreto en la salida; "
            "revisar antes de incluir en un informe (no se imprimió el valor).",
            file=sys.stderr,
        )
    if args.propagate_exit and exit_code != 0:
        raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
