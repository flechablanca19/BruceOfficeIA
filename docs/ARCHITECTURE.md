# Arquitectura — BruceOfficeV1.0

Visión general técnica del laboratorio de Red Team y Ciberseguridad. Para el
procedimiento operativo paso a paso consulta [`OPERACIONES.md`](OPERACIONES.md);
para el modelo de datos, [`DATABASE.md`](DATABASE.md); para el catálogo de
herramientas, [`SCRIPTS.md`](SCRIPTS.md).

## 1. Propósito

BruceOfficeV1.0 centraliza en una base SQLite trazable todo el ciclo de una
evaluación de seguridad: autorizaciones explícitas del Operador, evidencias con
integridad SHA-256, hallazgos verificados, referencias CVE, inteligencia de
fuentes abiertas (OSINT pasivo) e informes reproducibles en Markdown y PDF.

## 2. Principios de diseño

| Principio | Implementación |
| :--- | :--- |
| **Deny-by-default** | Ningún objetivo fuera de `assets` ni sin autorización `AUTH-...` vigente puede ejecutar actividad activa (`check_scope.py`, `authorize.py`, `run_evidence.py`). |
| **Human-in-the-loop** | Toda acción activa requiere autorización registrada con referencia de aprobación del Operador, vigencia máxima de 72 h y manifiesto canónico con SHA-256. |
| **Integridad de evidencia** | Cada ejecución y cada archivo se sellan con SHA-256; `verify_evidence.py` valida hashes contra la base y los manifiestos. |
| **Separación de confianza** | `osint_findings` (afirmaciones de terceros, `verified=0`) nunca se mezclan con `findings` (hallazgos verificados con evidencia). |
| **Lectura por defecto** | Consultas, generación de informes y validaciones abren la BD en solo lectura o modo dry-run; los cambios exigen `--apply`/`--register`. |
| **Secretos fuera del repo** | `.env`, llaves, sesiones y configuraciones locales están en `.gitignore`; `secret_scan.sh` y `redact_secrets()` evitan fugas. |
| **Reproducibilidad** | Los informes se generan desde la base con plantillas Jinja2 versionadas y registran su hash en `report_versions`. |

## 3. Estructura del repositorio

```text
BruceOfficeV1.0/
├── .github/workflows/      # CI (quality.sh en Python 3.11/3.13)
├── agents/                 # System prompts de los 13 agentes (ver docs/AGENTS.md)
├── bridge/                 # Puente OpenAI-compatible OpenWebUI ↔ OpenCode (Node.js)
├── config/                 # Configuración local (layout Pixel Office; secretos ignorados)
├── db/
│   ├── schema.sql          # Esquema SQLite v2 (fuente de verdad del modelo)
│   └── redteam.db          # Base de datos local (ignorada por git)
├── docs/                   # Documentación (operaciones, arquitectura, database, scripts, guías)
├── scripts/                # Gates, evidencia, parsers, informes, utilidades y mantenimiento
│   └── archive/            # Scripts one-off históricos (no forman parte del flujo activo)
├── templates/              # Plantillas Jinja2 de informes, checklist PTES y revisión
├── tests/                  # Pruebas unitarias (unittest)
├── evidence/               # Evidencia cruda y manifiestos (ignorada por git)
├── reports/                # Informes generados md/pdf/.sha256 (ignorada por git)
├── backups/                # Respaldos cifrados (ignorada por git)
├── requirements.txt        # Dependencias Python
├── requirements-dev.txt    # Herramientas de calidad (ruff, black, mypy)
├── pyproject.toml          # Metadatos y configuración de herramientas (ruff/black/mypy/pytest)
└── .env / .env.example     # Variables de entorno locales / plantilla
```

Directorios de terceros instalados localmente (`agency-agents/`,
`opencode-pixel-office/`) no se versionan; ver `.gitignore`.

## 4. Componentes

![Arquitectura general de BruceOfficeV1.0](assets/diagrams/system-overview.svg)

*Interfaz y orquestación, plano de control, integraciones externas y capa de
datos/trazabilidad. El detalle de cada componente está en los apartados 4.1–4.5.*

### 4.1 Capa de datos (`db/`)

SQLite en modo local, con `PRAGMA foreign_keys = ON`. El esquema (`schema.sql`)
define 12 tablas; las migraciones son aditivas e idempotentes
(`scripts/migrate_db.py`). Ver [`DATABASE.md`](DATABASE.md).

### 4.2 Capa de control (`scripts/`)

- **Alcance y autorización:** `check_scope.py`, `authorize.py`,
  `bruce_lib.py` (lógica de coincidencia de activos y redacción de secretos).
- **Evidencia:** `run_evidence.py` (gate + ejecución + manifiesto SHA-256),
  `verify_evidence.py`.
- **Análisis:** `parse_tools.py` (nikto/gobuster/headers/nmap-xml),
  `import_nmap.py`, `cvss_util.py`.
- **OSINT pasivo:** `osint_collect.py`, `generate_osint_report.py`.
- **Informes:** `generate_report.py`, `validate_report.py`, `prune_reports.py`.
- **Operación y mantenimiento:** `setup.sh`, `quality.sh`, `init_db.py`, `migrate_db.py`,
  `close_engagement.py`, `backup_workspace.sh`, `prune_backups.sh`,
  `secret_scan.sh`, `set_openrouter_key.sh`.

Catálogo completo en [`SCRIPTS.md`](SCRIPTS.md).

### 4.3 Agentes (`agents/` + `templates/`)

Trece definiciones de agente en Markdown con front-matter compatible con
OpenCode (`description`, `mode`, `model`, `steps`, `color`, `permissions`) y
reglas operativas. El `operations-director` es el único interlocutor con el Operador y
delega según especialidad. Ver [`AGENTS.md`](AGENTS.md).

### 4.4 Puente OpenWebUI ↔ OpenCode (`bridge/`)

Servicio Node.js (`openwebui-opencode-bridge.mjs`) que expone una API compatible
con OpenAI (`/health`, `/v1/models`, `/v1/chat/completions`) y la traduce a
sesiones del agente `operations-director` en OpenCode. Detalles en
[`../bridge/README.md`](../bridge/README.md).

### 4.5 Integración con Kali Linux (`config/kali-mcp.json`)

El agente `penetration-tester` ejecuta herramientas a través del MCP `kali-linux` por SSH.
La configuración local no se versiona (contiene credenciales/rutas). Guía de
llaves en [`kali-ssh-setup.md`](kali-ssh-setup.md).

## 5. Flujo de datos por fases

![Flujo operativo por fases: alcance y autorización, OSINT pasivo, ejecución controlada, análisis y cierre](assets/diagrams/workflow-phases.svg)

| Fase | Script | Salida persistida |
| :--- | :--- | :--- |
| 0. Alcance | `check_scope.py` | `assets` (solo lectura) |
| 0. Autorización | `authorize.py` | `authorizations` + `scope_manifests` |
| 1. OSINT pasivo | `osint_collect.py` | `evidence/<ENG>/osint` + `osint_sources` / `osint_findings` |
| 2. Actividad controlada | `run_evidence.py` | `evidence/<ENG>/runs` + `evidence_runs` + manifiesto SHA-256 |
| 3. Análisis | `parse_tools.py` / `cvss_util.py` / `import_nmap.py` | `findings`, `evidences`, `cve_references` |
| 4. Informes y cierre | `generate_report.py`, `validate_report.py`, `close_engagement.py` | `report_versions`, `reports/*.md|pdf`, `engagements.status=closed` |

Detalle operativo e invocación de cada comando en [`OPERACIONES.md`](OPERACIONES.md).

## 6. Modelo de autorización

![Gate de autorización deny-by-default y ciclo de vida de autorizaciones](assets/diagrams/authorization-gate.svg)

1. El Operador aprueba explícitamente (referencia verificable en `approval_ref`).
2. `authorize.py` valida que el objetivo pertenezca a `assets` y registra:
   - `authorizations`: vigencia (`valid_from`/`valid_until`, máx. 72 h), clases
     `L0`–`L4`, herramientas permitidas, `body_sha256`.
   - `scope_manifests`: manifiesto JSON canónico y su SHA-256.
3. `run_evidence.py` exige autorización `active`, vigente, del mismo engagement,
   con target dentro del activo y herramienta permitida; si algo falla, deniega
   con exit code 4.
4. `close_engagement.py` desactiva autorizaciones activas (`expired`/`revoked`)
   al cerrar el engagement. La revocación es terminal; continuar exige una
   autorización nueva.

## 7. Informes y retención

![Pipeline de generación, validación y retención de informes](assets/diagrams/reporting-pipeline.svg)

- Plantillas Jinja2 en `templates/` (`pentest_report_template.md`,
  `osint_report_template.md`, `security_review_template.md`,
  `pentest_checklist.md`).
- `generate_report.py` renderiza Markdown, opcionalmente exporta PDF con
  WeasyPrint, redacta rutas internas y registra hashes en `report_versions`.
- `validate_report.py` comprueba secciones obligatorias (§1–§9), CVSS coherente,
  secretos, rutas internas y referencias en SQLite.
- La vía OSINT (`generate_osint_report.py`) produce su propio informe con
  procedencia y confianza, sin mezclar `osint_findings` con `findings`.
- Política de retención: conservar solo la última versión por informe lógico
  (`prune_reports.py`) y el respaldo más reciente (`prune_backups.sh`). Ambas son
  dry-run por defecto.

## 8. Seguridad y datos sensibles

![Cadena de custodia de evidencia y verificación independiente de hashes](assets/diagrams/evidence-integrity.svg)

- **Clasificación de cambios:** `agent_logs` registra acciones de agentes con
  `approved_by_user`, autorización, comando y resultado.
- **Redacción:** `bruce_lib.redact_secrets()` y `sanitize_internal_paths()`
  evitan filtrar secretos o rutas de estación en informes.
- **Escaneo de secretos:** `scripts/secret_scan.sh` (solo `archivo:línea`).
- **Permisos:** archivos sensibles se escriben con `0600` y directorios `0700`
  (`write_private`).
- **Respaldos:** `backup_workspace.sh` (GPG/Age) y retención en
  `prune_backups.sh`. Guía de verificación en [`backup-verify.md`](backup-verify.md).

## 9. Cómo extender

1. Añade el nuevo script en `scripts/` con docstring, type hints y `main()`.
2. Reutiliza `bruce_lib.py` (conexión, hashing, alcance, redacción); evita
   duplicar lógica.
3. Si toca datos, actualiza `db/schema.sql` de forma **aditiva** y añade la
   migración en `scripts/migrate_db.py`; prueba con `--dry-run`.
4. Añade pruebas en `tests/` y ejecuta `python3 -m unittest discover -s tests`.
5. Documenta el cambio en [`SCRIPTS.md`](SCRIPTS.md) y `CHANGELOG.md`.
