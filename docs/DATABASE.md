# Base de datos — BruceOfficeV1.0

Modelo de datos SQLite (`db/redteam.db`), definido en [`db/schema.sql`](../db/schema.sql)
(esquema v2). La base es **local** y está excluida del control de versiones (`*.db`).

## 1. Reglas generales

- `PRAGMA foreign_keys = ON` en cada conexión (`bruce_lib.connect_db`).
- Los cambios de esquema son **aditivos e idempotentes**:
  `python3 scripts/migrate_db.py --dry-run` y luego sin `--dry-run`.
- Los scripts abren la base en **solo lectura** salvo que registren datos
  (`--register`, `--apply`, `--mark-verified`).
- Fechas en ISO-8601 UTC (`YYYY-MM-DDTHH:MM:SSZ`) o `YYYY-MM-DD` según la columna.
- Secretos y rutas internas nunca se guardan en tablas: se redactan antes de
  persistir (`bruce_lib.redact_secrets`, `sanitize_internal_paths`).

## 2. Diagrama de relaciones

```text
engagements (1) ──< assets (N)
     │                  │
     ├──< authorizations (N) ──< scope_manifests (N)
     │         │
     │         └──< evidence_runs (N)   [authorization_id ON DELETE SET NULL]
     ├──< findings (N) ──< evidences (N)
     │        │
     │        └──< cve_references (N)
     ├──< osint_sources (N) ──< osint_findings (N)
     ├──< report_versions (N)
     └──< agent_logs (N)   [engagement_id ON DELETE SET NULL]
```

`assets`, `authorizations`, `findings`, `cve_references`, `osint_sources`,
`osint_findings` y `report_versions` se eliminan en cascada al borrar su
engagement. `evidences` y `cve_references` lo hacen al borrar su finding.

## 3. Tablas

### 3.1 `engagements` — Proyectos / auditorías

| Columna | Tipo | Notas |
| :--- | :--- | :--- |
| `id` | INTEGER PK | Autoincremental |
| `code` | TEXT UNIQUE | Ej. `ENG-2026-001` |
| `client_name` | TEXT | Cliente o laboratorio |
| `scope_summary` | TEXT | Resumen del alcance |
| `start_date` / `end_date` | TEXT | `YYYY-MM-DD` |
| `status` | TEXT | `planned` · `active` · `reporting` · `closed` |
| `created_at` | TEXT | Timestamp por defecto |

### 3.2 `assets` — Activos en alcance

| Columna | Tipo | Notas |
| :--- | :--- | :--- |
| `id` | INTEGER PK | |
| `engagement_id` | FK → `engagements` | `ON DELETE CASCADE` |
| `identifier` | TEXT | IP, CIDR, dominio, host o URL |
| `asset_type` | TEXT | `ip` · `domain` · `webapp` · `api` · `network` · `host` · `other` |
| `os_or_stack` | TEXT | SO o stack tecnológico |
| `notes` | TEXT | Notas libres |

Índice único: `(engagement_id, identifier)`. **Es la fuente de verdad del alcance**:
`check_scope.py` y `authorize.py` solo admiten objetivos que coincidan con un activo.

### 3.3 `findings` — Hallazgos verificados

| Columna | Tipo | Notas |
| :--- | :--- | :--- |
| `id` | INTEGER PK | |
| `engagement_id`, `asset_id` | FK | Cascada |
| `finding_code` | TEXT UNIQUE | Ej. `FND-001` |
| `title`, `description` | TEXT | Obligatorios |
| `severity` | TEXT | `Critical` · `High` · `Medium` · `Low` · `Info` |
| `cvss_score` | REAL | 0.0–10.0; debe ser coherente con `cvss_vector` |
| `cvss_vector` | TEXT | Vector CVSS v3.1 (`CVSS:3.1/...`) |
| `cwe_id` | TEXT | Ej. `CWE-79` |
| `poc`, `impact`, `remediation` | TEXT | Contenido técnico |
| `status` | TEXT | `open` · `verified` · `remediated` · `accepted_risk` · `false_positive` |
| `discovered_by` | TEXT | Agente por defecto `pentester` |
| `cve_ids` | TEXT | CSV resumen (detalle en `cve_references`) |
| `verified_by`, `verified_at` | TEXT | Validación humana/agente |

### 3.4 `evidences` — Evidencias de un hallazgo

| Columna | Tipo | Notas |
| :--- | :--- | :--- |
| `finding_id` | FK → `findings` | `ON DELETE CASCADE` |
| `file_path` | TEXT | Ruta relativa al repo (preferida) |
| `evidence_type` | TEXT | `screenshot` · `log` · `scan_output` · `script` · `other` |
| `sha256_hash` | TEXT | Integridad del archivo |
| `caption`, `tool`, `target`, `command`, `collected_at` | TEXT | Contexto |
| `verified` | INTEGER | `0`/`1` |

### 3.5 `agent_logs` — Bitácora de acciones

Registro de auditoría de agentes: `agent_name`, `action_summary`,
`approved_by_user` (`0`/`1`), `authorization_id`, `target`, `command`,
`result`, `model`, `evidence_path`, `created_at`.

### 3.6 `authorizations` — Autorizaciones HITL

| Columna | Tipo | Notas |
| :--- | :--- | :--- |
| `auth_code` | TEXT UNIQUE | Ej. `AUTH-20261218-a1b2c3` |
| `engagement_id`, `asset_id` | FK | Cascada |
| `target` | TEXT | Objetivo exacto autorizado |
| `target_classes` | TEXT | JSON array: `["L0"…"L4"]` |
| `allowed_tools` | TEXT | CSV de herramientas o `NULL` |
| `scope_summary` | TEXT | Descripción del alcance aprobado |
| `approved_by` | TEXT | Por defecto `Operador` |
| `approval_ref` | TEXT | Referencia verificable (chat, correo, fecha) |
| `valid_from` / `valid_until` | TEXT | Vigencia máxima 72 h |
| `body_sha256` | TEXT | Hash canónico del cuerpo |
| `status` | TEXT | `active` · `expired` · `revoked` |

### 3.7 `scope_manifests` — Manifiesto íntegro

Almacena `manifest_json` (canónico, claves ordenadas) y `manifest_sha256` de cada
autorización.

### 3.8 `evidence_runs` — Ejecuciones de evidencia

| Columna | Tipo | Notas |
| :--- | :--- | :--- |
| `run_id` | TEXT UNIQUE | Ej. `RUN-20261218T170000Z-a1b2c3` |
| `engagement_id` | FK | Cascada |
| `authorization_id` | FK | `ON DELETE SET NULL` |
| `target`, `tool`, `command` | TEXT | Comando ejecutado y objetivo |
| `exit_code` | INTEGER | Código de salida |
| `started_at` / `finished_at` | TEXT | Marca temporal |
| `manifest_path`, `manifest_sha256` | TEXT | Manifiesto de archivos generados |

### 3.9 `cve_references` — CVEs verificadas

`cve_id`, `component`, `verified_source` (`NVD` · `CVE.org` · `vendor` · `mitre`),
`verified_at`, `cvss_score`, `reachability` (`direct` · `latent` · `conditional` ·
`not_applicable` · `unknown`), `notes`. Único por `(finding_id, cve_id)`.

### 3.10 `osint_sources` — Fuentes OSINT con procedencia

`source_name`, `source_url`, `query`, `source_type` (`passive` · `active`),
`retrieved_at`, `raw_file_path`, `raw_sha256`, `confidence` (`low` · `medium` ·
`high`), `notes`.

### 3.11 `osint_findings` — Afirmaciones OSINT

`source_id`, `category`, `claim`, `value`, `confidence`, `verified` (`0`/`1`).
**Nunca** se mezclan con `findings` verificados: son afirmaciones de terceros
pendientes de validación.

### 3.12 `report_versions` — Versiones de informes

`engagement_id`, `asset_id`, `report_path`, `report_format` (`md` · `pdf` · `html` ·
`json`), `version`, `sha256`, `generated_at`, `generator`, `notes`.

## 4. Ciclo de vida de datos

| Fase | Escritura | Lectura |
| :--- | :--- | :--- |
| Alcance | `init_db.py`, `import_nmap.py` | `check_scope.py` |
| Autorización | `authorize.py` | `authorize.py --list` |
| OSINT | `osint_collect.py` | `generate_osint_report.py` |
| Evidencia | `run_evidence.py`, `verify_evidence.py --mark-verified` | `verify_evidence.py` |
| Análisis | flujo con revisión humana (SQL/scripts) | `generate_report.py` |
| Informes | `generate_report.py --register`, `prune_reports.py --apply` | `validate_report.py` |
| Cierre | `close_engagement.py` | — |

## 5. Consultas útiles (solo lectura)

```bash
# Autorizaciones activas y vigentes
sqlite3 -header -column db/redteam.db \
  "SELECT auth_code, target, valid_until, status FROM authorizations WHERE status='active';"

# Hallazgos por severidad
sqlite3 -header -column db/redteam.db \
  "SELECT severity, COUNT(*) AS total FROM findings GROUP BY severity ORDER BY total DESC;"

# Informes registrados
sqlite3 -header -column db/redteam.db \
  "SELECT report_path, version, sha256 FROM report_versions ORDER BY generated_at DESC;"
```

## 6. Respaldo y recuperación

- Respaldo cifrado: `./scripts/backup_workspace.sh` (GPG o Age). Guía de
  verificación en [`backup-verify.md`](backup-verify.md).
- Retención: `./scripts/prune_backups.sh --apply` conserva solo el respaldo más
  reciente y rellena hashes `.sha256` faltantes (`--hash-missing`).
- Reconstrucción desde cero: `python3 scripts/init_db.py` (sin `--seed` no inserta
  datos de ejemplo) o `python3 scripts/migrate_db.py` sobre una copia existente.
