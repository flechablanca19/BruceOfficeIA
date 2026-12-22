#!/usr/bin/env python3
"""Política de retención de informes: conserva solo la última versión por informe lógico.

Agrupa `report_versions` por (engagement_id, asset_id, familia), donde la familia es:
  - `osint`:    generador `generate_osint_report.py` o nombre `osint_*`
  - `pentest`:  resto (informes generados y manuales)

Dentro de cada grupo calcula la versión más alta (comparación numérica por componentes)
y conserva todas las filas de esa versión (normalmente md y pdf). La versión v1.1
generada desde SQLite reemplaza a los borradores manuales v1.0.

Con `--apply` elimina además:
  - archivos de informe obsoletos y sus sidecars `.sha256`,
  - cualquier archivo huérfano bajo `reports/` que no pertenezca a la versión conservada,
  - directorios vacíos bajo `reports/`,
  - las filas obsoletas de `report_versions` y registra la poda en `agent_logs`.

Además, si alguna `evidences` documental apunta a un informe eliminado/ausente,
la reasigna al informe vigente (v1.1) del mismo activo antes de borrar las filas
obsoletas, evitando referencias huérfanas.

Por defecto es DRY-RUN (no modifica archivos ni BD).

Uso:
  python3 scripts/prune_reports.py            # dry-run
  python3 scripts/prune_reports.py --apply    # aplica la política
"""

from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bruce_lib import DEFAULT_DB, REPO_ROOT, connect_db, sha256_file  # noqa: E402

REPORTS_DIR = (REPO_ROOT / "reports").resolve()


def parse_version(value: str) -> tuple[int, ...]:
    """Convierte una versión textual simple (1.1, 2.0.1) a tupla comparable."""
    parts: list[int] = []
    for chunk in re.split(r"[.\-]", (value or "").strip()):
        if not chunk:
            continue
        if chunk.isdigit():
            parts.append(int(chunk))
        else:
            m = re.match(r"(\d+)", chunk)
            parts.append(int(m.group(1)) if m else 0)
    return tuple(parts) or (0,)


def report_family(row: dict) -> str:
    """Clasifica un informe en ``osint`` o ``pentest``."""
    name = Path(row["report_path"] or "").name.lower()
    generator = (row.get("generator") or "").lower()
    if "generate_osint_report" in generator or name.startswith("osint_"):
        return "osint"
    return "pentest"


def group_key(row: dict) -> tuple[int, int | None, str]:
    """Clave lógica de agrupación: (engagement, activo, familia)."""
    return (row["engagement_id"], row["asset_id"], report_family(row))


def select_kept_ids(rows: list[dict]) -> set[int]:
    """Devuelve los IDs de la versión más alta de cada grupo lógico."""
    groups: dict[tuple[int, int | None, str], list[dict]] = {}
    for row in rows:
        groups.setdefault(group_key(row), []).append(row)
    kept: set[int] = set()
    for items in groups.values():
        best = max(parse_version(str(r["version"])) for r in items)
        for r in items:
            if parse_version(str(r["version"])) == best:
                kept.add(int(r["id"]))
    return kept


def _resolve_report(rel_path: str) -> Path:
    """Resuelve una ruta de informe y garantiza que quede dentro de ``reports/``."""
    p = (REPO_ROOT / rel_path).resolve()
    try:
        p.relative_to(REPORTS_DIR)
    except ValueError as exc:
        raise SystemExit(f"[ERROR] Ruta de informe fuera de reports/: {rel_path}") from exc
    return p


def _sidecar(path: Path) -> Path:
    """Ruta del archivo sidecar ``.sha256`` de un informe."""
    return path.with_name(path.name + ".sha256")


def plan(rows: list[dict]) -> dict:
    """Calcula filas vigentes/obsoletas y archivos a eliminar (sin modificar nada)."""
    kept_ids = select_kept_ids(rows)
    kept_rows = [r for r in rows if int(r["id"]) in kept_ids]
    removed_rows = [r for r in rows if int(r["id"]) not in kept_ids]

    kept_files: set[Path] = set()
    for r in kept_rows:
        p = _resolve_report(r["report_path"])
        kept_files.add(p)
        kept_files.add(_sidecar(p))

    candidate_files: set[Path] = set()
    for r in removed_rows:
        p = _resolve_report(r["report_path"])
        candidate_files.add(p)
        candidate_files.add(_sidecar(p))

    # Archivos existentes en reports/ que no pertenecen a la versión conservada
    if REPORTS_DIR.is_dir():
        for p in REPORTS_DIR.rglob("*"):
            # No seguir symlinks: un enlace podría apuntar fuera de reports/ y
            # resolverlo haría que unlink borrase el archivo destino externo.
            if p.is_symlink() or not p.is_file():
                continue
            if p.resolve() not in kept_files:
                candidate_files.add(p.resolve())

    files_to_delete = sorted(p for p in candidate_files if p.exists())
    groups = sorted(
        {group_key(r) for r in rows},
        key=lambda k: (k[0], -1 if k[1] is None else k[1], k[2]),
    )
    return {
        "rows": rows,
        "kept_ids": kept_ids,
        "kept_rows": kept_rows,
        "removed_rows": removed_rows,
        "kept_files": kept_files,
        "files_to_delete": files_to_delete,
        "groups": groups,
    }


def plan_evidence_repair(
    conn: sqlite3.Connection, kept_rows: list[dict], kept_files: set[Path]
) -> dict:
    """Detecta evidencias documentales que apuntan a informes eliminados/ausentes
    y las reasigna al informe vigente (v1.1) del mismo activo.
    """
    kept_map: dict[tuple[int, int | None], dict] = {}
    for r in kept_rows:
        if report_family(r) == "pentest" and r["report_format"] == "md":
            kept_map[(int(r["engagement_id"]), r["asset_id"])] = r

    rows = [dict(r) for r in conn.execute("""
            SELECT e.id AS evidence_id, e.finding_id, e.file_path, e.tool, e.target,
                   e.collected_at, e.verified, e.caption,
                   f.engagement_id, f.asset_id, a.identifier AS asset_identifier
            FROM evidences e
            JOIN findings f ON f.id = e.finding_id
            LEFT JOIN assets a ON a.id = f.asset_id
            WHERE e.file_path LIKE 'reports/%'
            ORDER BY e.id
            """).fetchall()]

    stale: list[dict] = []
    for r in rows:
        p = (REPO_ROOT / r["file_path"]).resolve()
        if p in kept_files and p.is_file():
            continue
        stale.append(r)

    existing_kept_paths: dict[int, set[str]] = {}
    for r in rows:
        p = (REPO_ROOT / r["file_path"]).resolve()
        if p in kept_files and p.is_file():
            existing_kept_paths.setdefault(int(r["finding_id"]), set()).add(str(p))

    by_finding: dict[int, list[dict]] = {}
    for r in stale:
        by_finding.setdefault(int(r["finding_id"]), []).append(r)

    inserts: list[dict] = []
    for finding_id, items in sorted(by_finding.items()):
        first = items[0]
        rep = kept_map.get((int(first["engagement_id"]), first["asset_id"]))
        if rep is None:
            rep = kept_map.get((int(first["engagement_id"]), None))
        if rep is None:
            raise SystemExit(
                f"[ERROR] No hay informe vigente para reasignar la evidencia del hallazgo #{finding_id}"
            )
        rep_path = (REPO_ROOT / rep["report_path"]).resolve()
        if not rep_path.is_file():
            raise SystemExit(f"[ERROR] Informe vigente inexistente: {rep['report_path']}")
        if str(rep_path) in existing_kept_paths.get(finding_id, set()):
            continue
        inserts.append(
            {
                "finding_id": finding_id,
                "file_path": rep["report_path"],
                "evidence_type": "other",
                "sha256_hash": sha256_file(rep_path),
                "caption": (
                    f"Informe definitivo v{rep['version']} del activo "
                    "(evidencia documental; sustituye a versiones anteriores)"
                ),
                "tool": first.get("tool") or "reporting-engineer",
                "target": first.get("target") or first.get("asset_identifier"),
                "collected_at": str(rep.get("generated_at") or "")[:10] or None,
                "verified": 1,
            }
        )

    return {"stale": stale, "inserts": inserts}


def _remove_empty_dirs() -> list[Path]:
    """Elimina directorios vacíos bajo ``reports/`` y devuelve los eliminados."""
    removed_dirs: list[Path] = []
    if not REPORTS_DIR.is_dir():
        return removed_dirs
    dirs = sorted(
        (p for p in REPORTS_DIR.rglob("*") if p.is_dir()),
        key=lambda p: len(p.parts),
        reverse=True,
    )
    for d in dirs:
        try:
            d.rmdir()
            removed_dirs.append(d)
        except OSError:
            pass
    return removed_dirs


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Retención de informes: conserva solo la última versión por informe lógico."
    )
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--apply", action="store_true", help="Aplica la poda (sin esto es dry-run)")
    args = parser.parse_args()

    conn = connect_db(args.db, readonly=not args.apply)
    try:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT id, engagement_id, asset_id, report_path, report_format, version, generated_at, generator FROM report_versions ORDER BY id"
            ).fetchall()
        ]
        result = plan(rows)
        kept_rows = result["kept_rows"]
        removed_rows = result["removed_rows"]
        files = result["files_to_delete"]
        repair = plan_evidence_repair(conn, kept_rows, result["kept_files"])

        print(
            f"[INFO] report_versions: {len(rows)} filas | grupos lógicos: {len(result['groups'])} | "
            f"conservar: {len(kept_rows)} filas | obsoletas: {len(removed_rows)} filas | "
            f"archivos a eliminar: {len(files)} | evidencias obsoletas: {len(repair['stale'])}"
        )
        for eng_id, asset_id, family in result["groups"]:
            group_rows = [r for r in rows if group_key(r) == (eng_id, asset_id, family)]
            best = max(parse_version(str(r["version"])) for r in group_rows)
            label = "engagement" if asset_id is None else f"asset #{asset_id}"
            print(
                f"  [KEEP] eng={eng_id} {label} family={family} version={best} filas={len([r for r in group_rows if parse_version(str(r['version'])) == best])}"
            )

        for r in removed_rows:
            print(
                f"  [{'DELETED' if args.apply else 'DRY-RUN'}] fila report_version #{r['id']} "
                f"v{r['version']} -> {r['report_path']}"
            )
        removed_paths = {_resolve_report(r["report_path"]) for r in removed_rows}
        for p in files:
            rel = p.relative_to(REPO_ROOT.resolve())
            if p not in removed_paths and not p.name.endswith(".sha256"):
                print(f"  [{'DELETED' if args.apply else 'DRY-RUN'}] archivo huérfano -> {rel}")
            elif p not in removed_paths:
                print(f"  [{'DELETED' if args.apply else 'DRY-RUN'}] sidecar -> {rel}")

        for s in repair["stale"]:
            print(
                f"  [{'APPLY' if args.apply else 'DRY-RUN'}] evidencia obsoleta #{s['evidence_id']} "
                f"finding #{s['finding_id']} -> {s['file_path']}"
            )
        for ins in repair["inserts"]:
            print(
                f"  [{'APPLY' if args.apply else 'DRY-RUN'}] remapear evidencia finding #{ins['finding_id']} "
                f"-> {ins['file_path']}"
            )

        if not removed_rows and not files and not repair["stale"]:
            print("[OK] No hay informes obsoletos que podar.")
            return

        if not args.apply:
            print("[INFO] Dry-run: ejecutar con --apply para aplicar la política.")
            return

        if repair["stale"]:
            stale_ids = [int(s["evidence_id"]) for s in repair["stale"]]
            qmarks = ",".join("?" for _ in stale_ids)
            conn.execute(f"DELETE FROM evidences WHERE id IN ({qmarks})", stale_ids)
            for ins in repair["inserts"]:
                conn.execute(
                    """
                    INSERT INTO evidences (
                        finding_id, file_path, evidence_type, sha256_hash, caption,
                        tool, target, collected_at, verified
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ins["finding_id"],
                        ins["file_path"],
                        ins["evidence_type"],
                        ins["sha256_hash"],
                        ins["caption"],
                        ins["tool"],
                        ins["target"],
                        ins["collected_at"],
                        ins["verified"],
                    ),
                )

        if removed_rows:
            ids = [int(r["id"]) for r in removed_rows]
            qmarks = ",".join("?" for _ in ids)
            conn.execute(f"DELETE FROM report_versions WHERE id IN ({qmarks})", ids)

        eng_ids = {int(r["engagement_id"]) for r in removed_rows}
        eng_ids |= {int(s["engagement_id"]) for s in repair["stale"]}
        for eng_id in sorted(eng_ids):
            summary = (
                f"[RETENCION-INFORMES] Poda aplicada: {len(removed_rows)} fila(s) obsoleta(s) "
                f"eliminada(s), {len(kept_rows)} fila(s) vigente(s); "
                f"{len(files)} archivo(s) eliminado(s); {len(repair['stale'])} evidencia(s) "
                f"obsoleta(s) reasignada(s) a {len(repair['inserts'])} referencia(s) vigente(s)."
            )
            conn.execute(
                """
                INSERT INTO agent_logs (
                    engagement_id, agent_name, action_summary, approved_by_user,
                    result, evidence_path
                ) VALUES (?, 'reporting-engineer', ?, 1, 'ok', 'reports')
                """,
                (eng_id, summary),
            )

        for p in files:
            p.unlink(missing_ok=True)
        removed_dirs = _remove_empty_dirs()
        conn.commit()
        if removed_dirs:
            for d in removed_dirs:
                print(f"  [DELETED DIR] {d.relative_to(REPO_ROOT.resolve())}")
        print(
            f"[OK] Política aplicada: {len(kept_rows)} fila(s) de informe conservada(s), "
            f"{len(removed_rows)} eliminada(s); {len(repair['stale'])} evidencia(s) obsoleta(s) "
            f"remapeada(s) a {len(repair['inserts'])} referencia(s) vigente(s)."
        )
    except Exception:
        if args.apply:
            conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
