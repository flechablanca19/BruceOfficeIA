# Catálogo de scripts — BruceOfficeV1.0

Todos los scripts viven en `scripts/`. Los de Python comparten
[`bruce_lib.py`](../scripts/bruce_lib.py) (conexión SQLite, hashing, alcance,
redacción de secretos). Los scripts one-off históricos están en `scripts/archive/`
y **no forman parte del flujo activo**.

Convención general:
- Por defecto operan en **solo lectura** o **dry-run**; los cambios exigen
  `--apply` o `--register`.
- Códigos de salida: `0` éxito; `2` fuera de alcance/entrada inválida; `3` error
  de BD; `4` denegado por el gate de autorización.

## 1. Núcleo y alcance

| Script | Propósito | Uso principal |
| :--- | :--- | :--- |
| `bruce_lib.py` | Librería común: conexión, hashing, canonicalización, alcance, redacción | Se importa desde el resto de scripts |
| `check_scope.py` | Valida que un objetivo esté en `assets` (deny-by-default, JSON; `--targets-file` para lotes, `--compact`) | `python3 scripts/check_scope.py --code ENG-2026-001 --target 10.0.0.5` |
| `cvss_util.py` | CVSS v3.1 base score local y clasificación de severidad | Se importa / `--vector "CVSS:3.1/..."` |
| `parse_tools.py` | Normaliza salidas de nikto, gobuster, headers y nmap-xml a JSON | `python3 scripts/parse_tools.py nmap-xml --file scan.xml` |

## 2. Autorización y evidencia

| Script | Propósito | Uso principal |
| :--- | :--- | :--- |
| `authorize.py` | Emite, lista o revoca autorizaciones HITL (manifiesto SHA-256) | `python3 scripts/authorize.py --code ENG-2026-001 --target ... --classes L1 --tools nmap --approval-ref "..." --valid-hours 12 --scope "..."` |
| `run_evidence.py` | Ejecuta un comando bajo autorización y guarda salida + manifiesto SHA-256 | `python3 scripts/run_evidence.py --code ENG-2026-001 --target ... --tool nmap --auth AUTH-... --out-dir evidence/ENG-2026-001/scans -- <cmd>` |
| `verify_evidence.py` | Verifica hashes de evidencias, manifiestos y reportes | `python3 scripts/verify_evidence.py --code ENG-2026-001 [--json] [--mark-verified]` |
| `import_nmap.py` | Importa Nmap XML a `assets` (reutiliza `parse_tools`) | `python3 scripts/import_nmap.py --code ENG-2026-001 --xml scan.xml` |

## 3. OSINT pasivo

| Script | Propósito | Uso principal |
| :--- | :--- | :--- |
| `osint_collect.py` | Consulta fuentes de terceros (RDAP, RIPEstat, Shodan InternetDB, PTR, crt.sh, Wayback CDX) y registra procedencia; nunca envía tráfico al objetivo (`--workers`, `--max-raw-bytes`, `--compact`) | `python3 scripts/osint_collect.py --code ENG-2026-001 --asset-id 3 --sources rdap,ripestat` |
| `generate_osint_report.py` | Genera informe OSINT Markdown/PDF desde `osint_sources`/`osint_findings` | `python3 scripts/generate_osint_report.py --code ENG-2026-001 --asset-id 3 --register` |

## 4. Informes

| Script | Propósito | Uso principal |
| :--- | :--- | :--- |
| `generate_report.py` | Genera informe pentest Markdown/PDF/HTML desde SQLite (solo lectura salvo `--register`) | `python3 scripts/generate_report.py --code ENG-2026-001 [--asset-id 3] [--version 1.1] [--html] [--register]` |
| `validate_report.py` | Valida informe: secciones §1–§9, CVSS, secretos, rutas internas, CVE/finding en SQLite y conteos de severidad §1 vs §3 (`--compact`) | `python3 scripts/validate_report.py --file reports/reporte_ENG-2026-001.md --code ENG-2026-001 --db db/redteam.db` |
| `prune_reports.py` | Retención: conserva la última versión por informe lógico; reasigna evidencias documentales | `python3 scripts/prune_reports.py [--apply]` |

## 5. Operación y mantenimiento

| Script | Propósito | Uso principal |
| :--- | :--- | :--- |
| `setup.sh` | Bootstrap seguro del workspace (no sobrescribe código) | `./scripts/setup.sh [--with-mcp] [--no-pip] [--test] [--lint]` |
| `quality.sh` | Suite de calidad: `py_compile`, tests + cobertura (≥75 %), secretos, `node --check`/`node --test`, `ruff`, `black --check`, `mypy` | `./scripts/quality.sh [--no-lint] [--lint-only] [--require-lint]` |
| `init_db.py` | Crea la BD desde `schema.sql`; `--seed` inserta datos de ejemplo | `python3 scripts/init_db.py [--seed]` |
| `migrate_db.py` | Migración aditiva e idempotente del esquema | `python3 scripts/migrate_db.py [--dry-run]` |
| `close_engagement.py` | Cierra engagement y desactiva autorizaciones activas | `python3 scripts/close_engagement.py --code ENG-2026-001 [--end-date YYYY-MM-DD]` |
| `backup_workspace.sh` | Respaldo cifrado (GPG/Age) de BD y evidencias | `./scripts/backup_workspace.sh [--method gpg\|age]` |
| `prune_backups.sh` | Retención de respaldos (1 por defecto) y hashes faltantes | `./scripts/prune_backups.sh [--apply] [--keep N] [--hash-missing]` |
| `secret_scan.sh` | Escaneo de secretos sin imprimir valores (`archivo:línea`) | `./scripts/secret_scan.sh [DIR]` |
| `set_openrouter_key.sh` | Instala API key de OpenRouter de forma oculta/atómica (permisos 0700) | `./scripts/set_openrouter_key.sh` |

## 6. Archivo histórico (`scripts/archive/`)

`register_eng002.py`, `register_eng002_raw.py`, `record_mcp_run.py`: scripts one-off
de un engagement concreto y rutas fijas. Se conservan solo como referencia y no
deben reactivarse sin adaptarlos y revisarlos.

## 7. Plantillas y puente

- `templates/pentest_report_template.md` — informe pentest (Jinja2).
- `templates/osint_report_template.md` — informe OSINT (Jinja2).
- `templates/security_review_template.md` — revisión de seguridad.
- `templates/pentest_checklist.md` — checklist PTES.
- `bridge/openwebui-opencode-bridge.mjs` — puente OpenAI-compatible OpenWebUI ↔
  OpenCode; ver [`../bridge/README.md`](../bridge/README.md).
- `.github/workflows/ci.yml` — CI (Python 3.11/3.13) que ejecuta
  `scripts/quality.sh --require-lint`.
- `requirements-dev.txt` — versiones fijadas de `ruff`, `black` y `mypy`.
