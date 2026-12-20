#!/usr/bin/env python3
"""Valida que un objetivo esté dentro del alcance autorizado (tabla `assets`).

Deny-by-default. Salida JSON y códigos de retorno:
  0 = permitido
  2 = fuera de alcance
  3 = error de entrada/BD

Uso:
  python3 scripts/check_scope.py --code ENG-2026-002 --target 209.13.97.59
  python3 scripts/check_scope.py --code ENG-2026-002 --target https://app.lab.local
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bruce_lib import DEFAULT_DB, check_scope, connect_db, emit_json  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Validador de alcance contra la tabla assets.")
    parser.add_argument("--code", required=True, help="Código del engagement (ej: ENG-2026-002)")
    parser.add_argument("--target", required=True, help="IP, CIDR, dominio o URL a validar")
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--quiet", action="store_true", help="Solo código de salida")
    args = parser.parse_args()

    try:
        conn = connect_db(args.db, readonly=True)
    except Exception as exc:  # noqa: BLE001 - se reporta cualquier fallo de apertura
        print(f"[ERROR] {exc}", file=sys.stderr)
        raise SystemExit(3) from None
    try:
        result = check_scope(conn, args.code, args.target)
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        raise SystemExit(3) from None
    finally:
        conn.close()

    if not args.quiet:
        emit_json(result)
    raise SystemExit(0 if result["allowed"] else 2)


if __name__ == "__main__":
    main()
