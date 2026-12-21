#!/usr/bin/env python3
"""Valida que un objetivo esté dentro del alcance autorizado (tabla `assets`).

Deny-by-default. Salida JSON y códigos de retorno:
  0 = permitido (o todos permitidos con --targets-file)
  2 = fuera de alcance (o alguno fuera de alcance con --targets-file)
  3 = error de entrada/BD

Uso:
  python3 scripts/check_scope.py --code ENG-2026-002 --target 209.13.97.59
  python3 scripts/check_scope.py --code ENG-2026-002 --target https://app.lab.local
  python3 scripts/check_scope.py --code ENG-2026-002 --targets-file objetivos.txt
  cat objetivos.txt | python3 scripts/check_scope.py --code ENG-2026-002 --targets-file -
  python3 scripts/check_scope.py --code ENG-2026-002 --target 10.0.0.5 --compact
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bruce_lib import (  # noqa: E402
    DEFAULT_DB,
    check_scope,
    check_scope_many,
    connect_db,
    emit_json,
)


def _read_targets(path_arg: str) -> list[str]:
    """Lee objetivos (uno por línea, ignorando vacíos y comentarios) de archivo o stdin."""
    if path_arg == "-":
        lines = sys.stdin.read().splitlines()
    else:
        path = Path(path_arg)
        if not path.is_file():
            raise SystemExit(f"[ERROR] No existe el archivo de objetivos: {path}")
        lines = path.read_text(encoding="utf-8").splitlines()
    targets = []
    for line in lines:
        value = line.split("#", 1)[0].strip()
        if value:
            targets.append(value)
    if not targets:
        raise SystemExit("[ERROR] No hay objetivos en el archivo indicado.")
    return targets


def main() -> None:
    parser = argparse.ArgumentParser(description="Validador de alcance contra la tabla assets.")
    parser.add_argument("--code", required=True, help="Código del engagement (ej: ENG-2026-002)")
    parser.add_argument("--target", help="IP, CIDR, dominio o URL a validar")
    parser.add_argument(
        "--targets-file",
        help="Archivo con un objetivo por línea ('-' para stdin); emite un lote de resultados",
    )
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--quiet", action="store_true", help="Solo código de salida")
    parser.add_argument(
        "--compact", action="store_true", help="JSON compacto en una línea (menos tokens)"
    )
    args = parser.parse_args()

    if not args.target and not args.targets_file:
        parser.error("Debes indicar --target o --targets-file")
    if args.target and args.targets_file:
        parser.error("Usa --target o --targets-file, no ambos a la vez")

    targets = _read_targets(args.targets_file) if args.targets_file else []

    try:
        conn = connect_db(args.db, readonly=True)
    except Exception as exc:  # noqa: BLE001 - se reporta cualquier fallo de apertura
        print(f"[ERROR] {exc}", file=sys.stderr)
        raise SystemExit(3) from None
    try:
        if args.targets_file:
            batch = check_scope_many(conn, args.code, targets)
            output: dict = batch
            allowed = bool(batch["all_allowed"])
        else:
            output = check_scope(conn, args.code, args.target)
            allowed = bool(output["allowed"])
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        raise SystemExit(3) from None
    finally:
        conn.close()

    if not args.quiet:
        emit_json(output, compact=args.compact or None)
    raise SystemExit(0 if allowed else 2)


if __name__ == "__main__":
    main()
