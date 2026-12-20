#!/usr/bin/env python3
"""Verifica integridad de evidencias, manifiestos de ejecución y reportes.

Comprueba:
  - `evidences.file_path` existe y su SHA-256 coincide con `sha256_hash`.
  - `evidence_runs.manifest_path` existe y coincide con `manifest_sha256`;
    además verifica los archivos listados dentro de cada manifiesto.
  - `report_versions.report_path` existe y coincide con su `sha256`.

Uso:
  python3 scripts/verify_evidence.py [--db db/redteam.db] [--json] [--mark-verified]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bruce_lib import DEFAULT_DB, REPO_ROOT, connect_db, emit_json, sha256_file  # noqa: E402


def _resolve(path_value: str) -> Path:
    """Resuelve rutas relativas (al repo) o absolutas."""
    p = Path(path_value)
    return p if p.is_absolute() else REPO_ROOT / p


def verify(db_path: str, mark_verified: bool = False, engagement_code: str | None = None) -> dict:
    """Verifica hashes de evidencias, manifiestos y reportes; devuelve el informe."""
    readonly = not mark_verified
    conn = connect_db(db_path, readonly=readonly)
    errors: list[str] = []
    warnings: list[str] = []
    evidences_report: list[dict] = []
    runs_report: list[dict] = []
    reports_report: list[dict] = []

    eng_id: int | None = None
    if engagement_code:
        eng_row = conn.execute(
            "SELECT id FROM engagements WHERE code = ?", (engagement_code,)
        ).fetchone()
        if not eng_row:
            conn.close()
            raise ValueError(f"No existe el engagement '{engagement_code}'")
        eng_id = eng_row["id"]

    try:
        ev_sql = """
            SELECT e.id, e.finding_id, f.finding_code, e.file_path, e.evidence_type,
                   e.sha256_hash, e.verified
            FROM evidences e JOIN findings f ON f.id = e.finding_id
        """
        ev_params: tuple = ()
        if eng_id is not None:
            ev_sql += " WHERE f.engagement_id = ?"
            ev_params = (eng_id,)
        ev_sql += " ORDER BY e.id"
        rows = conn.execute(ev_sql, ev_params).fetchall()
        for r in rows:
            p = _resolve(r["file_path"])
            item = {
                "id": r["id"],
                "finding_code": r["finding_code"],
                "file_path": r["file_path"],
            }
            if Path(r["file_path"]).is_absolute():
                warnings.append(f"evidence #{r['id']} usa ruta absoluta: {r['file_path']}")
            if not p.is_file():
                item["status"] = "missing"
                errors.append(f"evidence #{r['id']} ({r['finding_code']}): archivo inexistente {p}")
            elif not r["sha256_hash"]:
                item["status"] = "no_hash"
                errors.append(f"evidence #{r['id']} ({r['finding_code']}): sin sha256_hash en BD")
            else:
                actual = sha256_file(p)
                item["actual_sha256"] = actual
                if actual == r["sha256_hash"]:
                    item["status"] = "ok"
                else:
                    item["status"] = "mismatch"
                    errors.append(
                        f"evidence #{r['id']} ({r['finding_code']}): hash no coincide ({actual[:12]}… != {r['sha256_hash'][:12]}…)"
                    )
            if mark_verified:
                conn.execute(
                    "UPDATE evidences SET verified = ? WHERE id = ?",
                    (1 if item["status"] == "ok" else 0, r["id"]),
                )
            evidences_report.append(item)

        runs_sql = "SELECT run_id, manifest_path, manifest_sha256, exit_code, tool, target FROM evidence_runs"
        runs_params: tuple = ()
        if eng_id is not None:
            runs_sql += " WHERE engagement_id = ?"
            runs_params = (eng_id,)
        runs = conn.execute(runs_sql + " ORDER BY id", runs_params).fetchall()
        for r in runs:
            p = _resolve(r["manifest_path"])
            item = {
                "run_id": r["run_id"],
                "manifest_path": r["manifest_path"],
                "tool": r["tool"],
                "target": r["target"],
            }
            if not p.is_file():
                item["status"] = "missing"
                errors.append(f"run {r['run_id']}: manifiesto inexistente {p}")
            else:
                actual = sha256_file(p)
                if actual != r["manifest_sha256"]:
                    item["status"] = "manifest_mismatch"
                    errors.append(f"run {r['run_id']}: manifest_sha256 no coincide")
                else:
                    item["status"] = "ok"
                    try:
                        manifest = json.loads(p.read_text(encoding="utf-8"))
                        for rel, meta in (manifest.get("files") or {}).items():
                            fpath = p.parent / rel
                            if not fpath.is_file() or sha256_file(fpath) != meta.get("sha256"):
                                item["status"] = "file_mismatch"
                                errors.append(
                                    f"run {r['run_id']}: archivo {rel} ausente o alterado"
                                )
                    except (OSError, ValueError) as exc:
                        item["status"] = "manifest_invalid"
                        errors.append(f"run {r['run_id']}: manifiesto inválido: {exc}")
            runs_report.append(item)

        reports_sql = "SELECT id, engagement_id, asset_id, report_path, report_format, version, sha256 FROM report_versions"
        reports_params: tuple = ()
        if eng_id is not None:
            reports_sql += " WHERE engagement_id = ?"
            reports_params = (eng_id,)
        reports = conn.execute(reports_sql + " ORDER BY id", reports_params).fetchall()
        for r in reports:
            p = _resolve(r["report_path"])
            item = {
                "id": r["id"],
                "report_path": r["report_path"],
                "version": r["version"],
                "format": r["report_format"],
            }
            if not p.is_file():
                item["status"] = "missing"
                errors.append(f"report_version #{r['id']}: archivo inexistente {p}")
            else:
                actual = sha256_file(p)
                if actual != r["sha256"]:
                    item["status"] = "mismatch"
                    errors.append(f"report_version #{r['id']}: hash no coincide")
                else:
                    item["status"] = "ok"
            reports_report.append(item)

        if mark_verified:
            conn.commit()
    finally:
        conn.close()

    return {
        "evidences": evidences_report,
        "evidence_runs": runs_report,
        "report_versions": reports_report,
        "errors": errors,
        "warnings": warnings,
        "ok": not errors,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verificación de integridad de evidencias y reportes."
    )
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--json", action="store_true", help="Salida JSON completa")
    parser.add_argument(
        "--mark-verified", action="store_true", help="Actualizar columna evidences.verified"
    )
    parser.add_argument("--code", help="Filtrar verificación por engagement (ej: ENG-2026-002)")
    args = parser.parse_args()

    try:
        result = verify(args.db, mark_verified=args.mark_verified, engagement_code=args.code)
    except ValueError as exc:
        raise SystemExit(f"[ERROR] {exc}") from exc
    if args.json:
        emit_json(result)
    else:
        print(
            f"Evidencias: {len(result['evidences'])} | "
            f"manifiestos: {len(result['evidence_runs'])} | "
            f"reportes: {len(result['report_versions'])}"
        )
        for err in result["errors"]:
            print(f"[ERROR] {err}")
        for warn in result["warnings"]:
            print(f"[WARN] {warn}")
        if result["ok"]:
            print("[OK] Integridad verificada sin errores.")
        else:
            print(f"[FAIL] {len(result['errors'])} error(es) de integridad.")
    raise SystemExit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
