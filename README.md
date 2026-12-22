# BruceOfficeV1.0

![BruceOffice V1.0 — laboratorio de Red Team con trazabilidad en SQLite](docs/assets/banner.svg)

Laboratorio de Red Team y Ciberseguridad con trazabilidad en SQLite: autorizaciones
human-in-the-loop, evidencia con integridad SHA-256, hallazgos verificados,
referencias CVE, OSINT pasivo e informes reproducibles en Markdown/PDF.

> **Uso autorizado únicamente.** Toda prueba activa requiere autorización registrada
> (`scripts/authorize.py`) y aprobación explícita del Operador. No almacenar
> credenciales en texto plano ni en informes/logs. Las autorizaciones vencidas no
> habilitan actividad nueva.

## Inicio rápido

```bash
./scripts/setup.sh --no-pip --test     # bootstrap + validaciones base
./scripts/quality.sh                   # validaciones + lint (si está instalado)
python3 -m unittest discover -s tests  # pruebas unitarias
bash scripts/secret_scan.sh            # escaneo de secretos (no imprime valores)
python3 scripts/verify_evidence.py --code ENG-2026-002
```

Requisitos: Python ≥ 3.11, Bash y SQLite 3. Node.js ≥ 18 solo para `bridge/`.
Dependencias Python en `requirements.txt` (`pip install --user -r requirements.txt`).

## Arquitectura

![Arquitectura de BruceOfficeV1.0: interfaz y orquestación, plano de control, integraciones externas y datos](docs/assets/diagrams/system-overview.svg)

*Interfaz y orquestación (Operador → OpenWebUI → Bridge → OpenCode → agentes),
plano de control (alcance/HITL, evidencia, análisis/OSINT, informes),
integraciones externas y trazabilidad en SQLite.*

Detalle técnico en [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Flujo operativo

![Flujo operativo en cinco fases: alcance, OSINT pasivo, ejecución controlada, análisis y cierre](docs/assets/diagrams/workflow-phases.svg)

*Cada fase produce artefactos verificables; los controles transversales (HITL,
alcance, secretos y trazabilidad) aplican en todas.*

| Fase | Herramientas |
| :--- | :--- |
| 0. Alcance y autorización | `scripts/check_scope.py`, `scripts/authorize.py` |
| 1. Reconocimiento (OSINT pasivo) | `scripts/osint_collect.py`, salidas crudas en `evidence/` |
| 2. Ejecución controlada | `scripts/run_evidence.py` (gate de autorización + manifiesto SHA-256) |
| 3. Análisis y registro | `scripts/parse_tools.py`, `cvss_util.py`, `import_nmap.py` |
| 4. Informes y cierre | `scripts/generate_report.py`, `generate_osint_report.py`, `validate_report.py`, `close_engagement.py` |

Procedimiento completo en [`docs/OPERACIONES.md`](docs/OPERACIONES.md). Tutorial
reproducible paso a paso en [`docs/TUTORIAL.md`](docs/TUTORIAL.md).

## Equipo de agentes

![Organigrama: operations-director delega en doce especialistas con ámbito y herramientas acotadas](docs/assets/diagrams/agent-team.svg)

*Trece agentes con mínimo privilegio: `operations-director` es el único interlocutor
con el Operador y delega según especialidad. Reglas completas en
[`docs/AGENTS.md`](docs/AGENTS.md).*

## Estructura

- `agents/` — definiciones de los 13 agentes del equipo ([`docs/AGENTS.md`](docs/AGENTS.md)).
- `bridge/` — puente OpenWebUI ↔ OpenCode ([`bridge/README.md`](bridge/README.md)).
- `config/` — configuración local (layout Pixel Office; secretos ignorados).
- `pixel-office-theme/` — overlay del tema Cyberpunk 2077 (Night City) y utilidad de recoloreado; los instaladores lo aplican sobre Pixel Office.
- `db/` — `schema.sql` (esquema v2) y `redteam.db` local (ignorada por git).
- `docs/` — documentación técnica y operativa.
- `scripts/` — gates, evidencia, parsers, informes y utilidades; `scripts/archive/`
  guarda scripts one-off históricos.
- `templates/` — plantillas Jinja2 de informe, checklist PTES y revisión.
- `tests/` — pruebas unitarias (`unittest`).
- `evidence/<ENG>/`, `reports/`, `backups/` — datos generados (ignorados por git).

## Documentación

| Documento | Contenido |
| :--- | :--- |
| [`docs/OPERACIONES.md`](docs/OPERACIONES.md) | Procedimiento por fases, reglas críticas, rotación de claves |
| [`docs/TUTORIAL.md`](docs/TUTORIAL.md) | Tutorial reproducible: engagement de ejemplo de principio a fin |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Principios de diseño, componentes, flujo de datos |
| [`docs/DATABASE.md`](docs/DATABASE.md) | Esquema SQLite v2: 12 tablas, relaciones, consultas |
| [`docs/SCRIPTS.md`](docs/SCRIPTS.md) | Catálogo de scripts y códigos de salida |
| [`docs/AGENTS.md`](docs/AGENTS.md) | Equipo de agentes, reglas y delegación |
| [`docs/kali-ssh-setup.md`](docs/kali-ssh-setup.md) | Configuración de llave SSH hacia Kali Linux |
| [`docs/backup-verify.md`](docs/backup-verify.md) | Verificación y restauración de respaldos |
| [`docs/systemd-pixel-office.md`](docs/systemd-pixel-office.md) | Servicio systemd de Pixel Office |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Estándares, flujo de trabajo y comprobaciones |
| [`SECURITY.md`](SECURITY.md) | Modelo de seguridad y reporte de vulnerabilidades |
| [`CHANGELOG.md`](CHANGELOG.md) | Historial de cambios |

### Diagramas

Todos los diagramas están disponibles en SVG (fuente de verdad) y PNG @2x en
[`docs/assets/`](docs/assets/README.md), junto con su generador reproducible:

- [Arquitectura general](docs/assets/diagrams/system-overview.svg) · [Flujo por fases](docs/assets/diagrams/workflow-phases.svg) · [Equipo de agentes](docs/assets/diagrams/agent-team.svg)
- [Gate de autorización](docs/assets/diagrams/authorization-gate.svg) · [Integridad de evidencia](docs/assets/diagrams/evidence-integrity.svg) · [OSINT pasivo](docs/assets/diagrams/osint-flow.svg)
- [Modelo de datos](docs/assets/diagrams/data-model.svg) · [Pipeline de informes](docs/assets/diagrams/reporting-pipeline.svg) · [Calidad y CI](docs/assets/diagrams/quality-pipeline.svg) · [Bridge OpenWebUI ↔ OpenCode](docs/assets/diagrams/bridge-architecture.svg)

## Retención (política 2026-12-19)

- **Respaldos:** solo el más reciente (`scripts/prune_backups.sh`, retención 1 por defecto).
- **Informes:** solo la última versión por informe lógico (`scripts/prune_reports.py`).
- Ambos scripts son dry-run por defecto; usar `--apply` para ejecutar.

```bash
bash scripts/prune_backups.sh --apply
python3 scripts/prune_reports.py --apply
```

## Calidad

`scripts/quality.sh` ejecuta `py_compile`, pruebas unitarias (con cobertura si
`coverage` está instalado y umbral mínimo del 75 %), escaneo de secretos,
`node --check` y pruebas del bridge con `node --test` (si hay Node) y, si están
disponibles, `ruff`, `black --check` y `mypy` (configurados en `pyproject.toml`).

CI (`.github/workflows/ci.yml`) ejecuta la suite en Python 3.11 y 3.13, audita
dependencias con `pip-audit`, y se complementa con Dependabot
(`.github/dependabot.yml`) y CodeQL (`.github/workflows/codeql.yml`).

```bash
python3 -m pip install -r requirements-dev.txt   # o vía venv: uv pip install ...
./scripts/quality.sh --require-lint
./scripts/setup.sh --no-pip --test --lint        # bootstrap + todo
```

Hooks locales opcionales: `pip install pre-commit && pre-commit install`
(reglas en `.pre-commit-config.yaml`).

Si las herramientas están en un venv, apunta a sus binarios e intérprete con
`QUALITY_BIN=.venv/bin PYTHON_BIN=.venv/bin/python ./scripts/quality.sh --require-lint`.

## Seguridad

- `.env` (0600) contiene credenciales locales y está excluido del control de versiones
  y de `secret_scan.sh`; nunca pegarlo en chats, informes o logs.
- Rotación de la API key de OpenRouter: `./scripts/set_openrouter_key.sh`
  (lectura oculta por teclado) y luego `pm2 restart openwebui-opencode-bridge`.
- Respaldos cifrados opcionales: `./scripts/backup_workspace.sh --method gpg`.
- Reporte de vulnerabilidades: ver [`SECURITY.md`](SECURITY.md).

## Licencia

MIT — ver [`LICENSE`](LICENSE).
