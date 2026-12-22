# Changelog — BruceOfficeV1.0

El formato sigue [Keep a Changelog](https://keepachangelog.com/es/1.1.0/) y el
versionado [SemVer](https://semver.org/lang/es/).

## [v1.4.2]

### Cambiado
- **Nombres visibles de los agentes en inglés profesional:** las etiquetas de Pixel Office (`displayLabels.ts`), las señales de zona (`PixiScene.tsx`), los nombres de estaciones y zonas de `config/pixel-office-layout.json`, las descripciones y el nombre de rol en `agents/*.md`, la tabla de `docs/AGENTS.md` y el organigrama (`docs/assets/diagrams/agent-team.svg/.png`) usan ahora nombres como `Operations Director`, `Systems Engineer`, `Security Engineer`, `Penetration Tester`, `Database Engineer`, `Development Engineer`, `Social Engineering Specialist`, `Reporting Engineer`, `Prompt Engineer`, `Forensic Engineer`, `Incident Response Engineer`, `Cloud Engineer` y `Malware Analyst`.
- **UI de Pixel Office en inglés:** paneles, estados, leyenda de zonas y textos de cabecera traducidos para coherencia con los nombres de los agentes.
- Los IDs de agente y los alias de compatibilidad se mantienen sin cambios.
- **Bridge compatible con PM2 7:** `isMainModule()` en `bridge/openwebui-opencode-bridge.mjs` usa `pm_exec_path` para detectar el arranque vía PM2 fork mode y volver a exponer `/health` y `/v1/models`.
- `INSTALLER_VERSION` actualizado a `1.3.2`.

### Pruebas
- `npm run build:client` y `npx tsc --noEmit -p client/tsconfig.json` → OK.
- `python3 docs/assets/generator/build.py` + `render_svg.sh` → diagramas regenerados.
- `bash scripts/quality.sh --no-lint` → tests + secret_scan + bridge OK.

## [v1.4.1]

### Añadido
- **Regla de datos no confiables en los 13 agentes:** añadida explícitamente a `database-engineer`, `development-engineer`, `reporting-engineer`, `security-engineer`, `social-engineering-specialist` y `systems-engineer` tras validación con `prompt-engineer`; documentada como regla crítica 5 en `docs/AGENTS.md`.

### Cambiado
- **Build de Pixel Office optimizado:** code-splitting con `manualChunks` en `client/vite.config.ts` (`pixi` 617 kB / `react` 134 kB / `index` 60 kB) y `chunkSizeWarningLimit` ajustado; overlay `pixel-office-theme/dist` reconstruido.
- **Browserslist actualizado:** `npx update-browserslist-db@latest` (caniuse-lite al día).
- `INSTALLER_VERSION` actualizado a `1.3.1`.

### Pruebas
- `npm run build:client` sin advertencias de tamaño de chunk.
- `npx tsc --noEmit -p client/tsconfig.json` → OK.
- `bash scripts/quality.sh --no-lint` → tests + secret_scan + bridge OK.

## [v1.4.0]

### Cambiado
- **Nombres profesionales en inglés para todos los agentes:** se renombran los identificadores abreviados para alinearlos con los roles DFIR/IR/Cloud/Malware.
  - `admin-general` → `operations-director`
  - `sys-engineer` → `systems-engineer`
  - `sec-engineer` → `security-engineer`
  - `pentester` → `penetration-tester`
  - `db-engineer` → `database-engineer`
  - `dev-engineer` → `development-engineer`
  - `soceng-engineer` → `social-engineering-specialist`
  - `report-engineer` → `reporting-engineer`
  - `prompt-engineer`, `forensic-engineer`, `ir-engineer`, `cloud-engineer` y `malware-analyst` mantienen su nombre.
- `agents/*.md` renombrados, referencias cruzadas actualizadas en documentación, diagramas, bridge, scripts, tests, esquema SQLite, layout de Pixel Office e instaladores.
- `displayLabels.ts`: nuevas claves y alias (se conservan los alias antiguos para sesiones previas) y etiqueta `Dir. Operaciones`.
- `INSTALLER_VERSION` actualizado a `1.3.0`.

### Pruebas
- `python3 docs/assets/generator/build.py` + render de diagramas actualizados.
- `npm run build:client` y `npx tsc --noEmit -p client/tsconfig.json` → OK.
- `node --check scripts/install_office.mjs` y `bash -n scripts/install.sh` → OK.
- `bash scripts/quality.sh --no-lint` → tests + secret_scan + bridge OK.

## [v1.3.0]

### Añadido
- **Informática forense y DFIR:** nuevo agente `forensic-engineer` (`#D6D9E0`) para adquisición/preservación de evidencia, cadena de custodia, hashing SHA-256, timeline y análisis de artefactos.
- **Respuesta a incidentes:** nuevo agente `ir-engineer` (`#FF3B30`) para triage, contención, erradicación, recuperación y lecciones aprendidas con HITL.
- **Cloud:** nuevo agente `cloud-engineer` (`#5EEAD4`) para arquitectura y hardening AWS/Azure/GCP, IAM, redes, IaC y CSPM.
- **Análisis de malware:** nuevo subagente de apoyo `malware-analyst` (`#FFD166`) para análisis aislado de muestras, IOCs, YARA/Sigma y TTPs.
- **Equipo ampliado a 13 agentes:** `operations-director` delega en 12 especialistas; documentación, organigrama, colores de Pixel Office, overlay y sembrado de los instaladores actualizados.

### Cambiado
- `INSTALLER_VERSION` actualizado a `1.2.0`.
- `displayLabels.ts`: nuevas etiquetas, zonas y colores para `forensic-engineer`, `ir-engineer`, `cloud-engineer` y `malware-analyst`.
- Instaladores `install.sh` e `install.ps1` siembran los 13 agentes en Pixel Office.

### Pruebas
- `npm run build:client` y `npx tsc --noEmit -p client/tsconfig.json` → OK.
- `node --check scripts/install_office.mjs` y `bash -n scripts/install.sh` → OK.
- `bash scripts/quality.sh --no-lint` → tests + secret_scan + bridge OK.

## [v1.2.0]

### Añadido
- **Tema Cyberpunk 2077 (Night City):** paleta nocturna con amarillo señal `#FCEE0A`, cian `#00F0FF`, magenta `#FF2A6D` y violeta `#B026FF` en la UI de Pixel Office, HUD de la escena, carteles de zona, burbujas y fondo `office.png` recoloreado.
- **Identidad visual por agente:** color neón estable por rol en `displayLabels.ts` (`AGENT_COLORS`), aplicado al tinte del sprite, chip de etiqueta y perfil; colores sincronizados en el front-matter `color` de los 9 `agents/*.md`.
- **Overlay versionado:** `pixel-office-theme/dist/` con el cliente temático y `pixel-office-theme/tools/recolor_office.py` reproducible; los instaladores `install_office.mjs`, `install.sh` e `install.ps1` lo aplican tras instalar el paquete npm.
- **Textos profesionales:** título `BRUCE OFFICE // NIGHT CITY`, transmisión del Director y estados de enlace en español.

### Cambiado
- `INSTALLER_VERSION` actualizado a `1.1.0`.
- `installPixelOfficeApp()` acepta `themeDir`, limpia el `client/dist` previo y reporta `themeApplied`.
- Estilos retro rojo/cian reemplazados por estética Night City con rejilla, scanlines y brillos neón.

### Solucionado
- `scripts/install.sh`: comilla sin cerrar en la detección de la API key (`grep` de `apiKey`) que rompía `bash -n` e impedía ejecutar el bootstrap.

### Pruebas
- `npm run build:client` → build Vite OK.
- `node --check scripts/install_office.mjs` → sintaxis OK.
- `bash scripts/quality.sh --no-lint` → tests + secret_scan + bridge OK.

## [v1.1.1]

### Añadido
- **Installer multiplataforma:** scripts `install_office.mjs`, `install.sh` y `install.ps1` para OpenCode + OpenRouter + Pixel Office con 9 agentes, --dry-run, --skip-*, configuración V2 y siembra de agentes vía POST /events.
- **OpenWebUI Bridge:** actualizada documentación y verificación de compatibilidad con los 9 agentes de BruceOffice.
- **Calidad de código:** suite `quality.sh` con 117 tests unittest, secret_scan, node --check y node --test bridge (8/8 pass).
- **Seguridad:** placeholder seguro en scripts de instalación que pasa `secret_scan.sh` sin falsos positivos; credenciales never impresas en logs.
- **Documentación:** README, AGENTS.md, OPERACIONES.md y CHANGELOG actualizados con nuevas funcionalidades y reglas HITL.

### Cambiado
- Versionado semántico actualizado de v1.1.0 a v1.1.1.
- Migración automática legacy → V2 de configuración OpenRouter (`providers.openrouter.settings.apiKey`).
- Mejoras en el instalador: --ask-key, --key-file, --key-stdin, --no-seed, --no-start flags.
- Sincronización de agentes `agents/*.md` → `~/.config/opencode/agents/` con backup atómico.

### Solucionado
- Fallo de auth en push a GitHub (documentado: requiere PAT o SSH configurado).
- Contentillo "hoola USER?" detectado en validación visual — reemplazado por mensajes profesionales.
- Variable de nombre de usuario eliminada de salidas públicas.

### Pruebas
- `node --check scripts/install_office.mjs` → sintaxis OK.
- `bash scripts/quality.sh --no-lint` → 117 tests + secret_scan + bridge 8/8 tests OK.
- `bash scripts/secret_scan.sh` → sin coincidencias fuera allowlist.

## [Unreleased]

### Añadido
- **OSINT/Ingeniería social:** nueva fuente pasiva `wayback` (Wayback CDX) que
  extrae URLs históricas y marca rutas potencialmente sensibles (`admin`,
  `login`, `backup`, `.env`, `vpn`, ...) como indicio de baja confianza.
- **Rendimiento OSINT:** `osint_collect.py --workers N` consulta fuentes en
  paralelo y `--max-raw-bytes` limita el JSON crudo guardado (resumen con
  SHA-256 del original si se excede).
- **Alcance por lotes:** `check_scope.py --targets-file` valida múltiples
  objetivos reutilizando una sola lectura de engagement/activos.
- **Informes:** `generate_report.py --html` exporta un HTML autónomo con CSS y
  sidecar `.sha256` (registrable en `report_versions`).
- **Calidad de informes:** `validate_report.py` cruza los conteos de severidad
  de §1 con la matriz §3 y el total declarado.
- **Ahorro de tokens:** salida JSON compacta con `--compact` (o
  `BRUCE_JSON_COMPACT=1`) en `check_scope`, `validate_report` y `osint_collect`.
- **Agentes:** front-matter compatible con OpenCode (`mode`, `steps`,
  `permissions` con delegación recursiva denegada en especialistas); prompts
  condensados sin bloques redundantes de proveedor/modelo y con contrato de
  salida breve (≤20 líneas o JSON compacto). Copias sincronizadas en
  `~/.config/opencode/agents/`.
- **Capacidad de agentes:** `steps` ampliado a 100 (especialistas) y 120
  (`operations-director`/`penetration-tester`); permisos explícitos de `shell`, `edit`,
  `read`/`glob`/`grep`, `webfetch`/`websearch`, `skill` y directorios externos
  acotados (`/tmp/opencode/**`, `~/.config/opencode/**`); nuevo bloque de
  razonamiento planificar → actuar → verificar → corregir en los 9 prompts.

### Rendimiento
- `bruce_lib` cachea el parseo de IP/red/host (`lru_cache`) y comparte el
  criterio de ordenación de coincidencias de alcance.

### Pruebas
- 92 tests (+8) cubriendo Wayback, truncado de payload, `--workers`,
  `--compact`, lote de alcance, exportación HTML y coherencia de severidades.
- Cobertura de líneas ampliada al **100 %** (117 tests) con caminos borde de
  `check_scope`, `close_engagement`, `generate_report`, `generate_osint_report`,
  `init_db`, `prune_reports`, `run_evidence` y `validate_report` (rollbacks,
  PDF/HTML, errores de importación, stdin, timeout y propagación de exit).

### Seguridad
- `run_evidence.py` redacta secretos (`sk-or-…`, tokens Bearer, claves privadas,
  etc.) del comando antes de guardarlo en `meta.json`, manifiesto, SQLite y
  `agent_logs`; la ejecución usa el argv original.
- `prune_reports.py` ignora symlinks al buscar archivos huérfanos en `reports/`
  para no resolverlos y borrar un destino externo.
- `close_engagement.py` rechaza un `--end-date` anterior a `start_date`.
- `sanitize_internal_paths()` redacta cualquier `/home/<usuario>` y
  `/Users/<usuario>`, no solo rutas conocidas.
- Documentación aclarada: el OSINT pasivo consulta fuentes de terceros (tráfico
  saliente externo, nunca al objetivo) y el tutorial no ejecuta esa fase.

### Pruebas
- Cobertura ampliada del 78 % al 93 % (80 tests) con pruebas de
  `prune_reports`, `authorize`, `verify_evidence`, `migrate_db`, `parse_tools`,
  `import_nmap`, CLI de `close_engagement` y redacción de secretos/comandos.

## [1.1.0] — 2026-12-20

### Añadido
- Documentación gráfica profesional: banner y diez diagramas vectoriales (SVG)
  con copia PNG @2x en `docs/assets/`: arquitectura general, flujo por fases,
  equipo de agentes, gate de autorización, integridad de evidencia, OSINT
  pasivo, modelo relacional, pipeline de informes, calidad/CI y arquitectura del
  bridge.
- Generador reproducible en `docs/assets/generator/` (`diagram_lib.py`,
  `gen_core.py`, `gen_agents_sec.py`, `gen_data_flows.py`, `build.py` y
  `render_svg.sh`) e índice de assets en `docs/assets/README.md`.
- Diagramas integrados en `README.md`, `docs/ARCHITECTURE.md`,
  `docs/DATABASE.md`, `docs/OPERACIONES.md`, `docs/AGENTS.md`, `SECURITY.md`,
  `docs/TUTORIAL.md`, `CONTRIBUTING.md` y `bridge/README.md`, sustituyendo los
  esquemas ASCII.
- Optimización de los PNG @2x (`docs/assets/generator/optimize_png.py`):
  cuantización adaptativa a 256 colores sin tramado, de ~6,2 MB a ~1,9 MB
  (~70 % menos) sin pérdida apreciable; se ejecuta automáticamente al final de
  `render_svg.sh` si Pillow está disponible.

## [1.0.0] — 2026-12-20

### Añadido
- Tutorial reproducible de principio a fin (`docs/TUTORIAL.md`): engagement y
  activo temporales, alcance, autorización, evidencia, hallazgo, informe
  validado y cierre.
- Plantillas de contribución en `.github/`: `ISSUE_TEMPLATE/` (bug y mejora) y
  `pull_request_template.md`.
- Pruebas de flujo autorización → evidencia → verificación
  (`tests/test_workflow.py`), de BD e importación Nmap (`tests/test_db_tools.py`),
  de OSINT con HTTP mockeado (`tests/test_osint.py`) y de los CLIs de alcance,
  informes, cierre y validación (`tests/test_reports.py`): 62 tests en total.
- Cobertura con `coverage.py` (umbral mínimo del 75 % en `pyproject.toml`,
  integrado en `scripts/quality.sh`).
- Pruebas del bridge con `node:test` (`bridge/test/bridge.test.mjs`) y
  `bridge/package.json` con scripts `test`, `check` y `start`.
- Job de auditoría de dependencias (`pip-audit`) en CI, Dependabot
  (`.github/dependabot.yml`), CodeQL (`.github/workflows/codeql.yml`) y hooks
  locales de `.pre-commit-config.yaml`.
- Dependencias de desarrollo `coverage==7.18.0` y `pip-audit==2.10.1`.
- Documentación de variables del bridge (`OPENCODE_CLI`,
  `OPENCODE_SERVICE_JSON`, `SESSIONS_FILE`, `ANSWER_RETRIES`).
- Script `scripts/quality.sh` (validaciones base + `ruff`/`black --check`/`mypy`,
  con `--require-lint`, `--no-lint`, `--lint-only` y soporte `QUALITY_BIN`).
- `requirements-dev.txt` con versiones fijadas de las herramientas de calidad.
- Workflow CI `.github/workflows/ci.yml` (Python 3.11 y 3.13) que ejecuta
  `scripts/quality.sh --require-lint`.
- Flag `--lint` en `scripts/setup.sh`; `--test` ahora delega en `scripts/quality.sh`.
- Documentación integral: `docs/ARCHITECTURE.md`, `docs/DATABASE.md`,
  `docs/SCRIPTS.md`, `docs/AGENTS.md`, `CONTRIBUTING.md`, `SECURITY.md`,
  `CHANGELOG.md` y `LICENSE` (MIT).
- Guía `docs/kali-ssh-setup.md` y notas movidas a `docs/` (`backup-verify.md`,
  `systemd-pixel-office.md`).
- Configuración de estándares: `pyproject.toml` (Ruff, Black, Mypy, Pytest),
  `.editorconfig`.
- `.env.example` documenta las variables del puente (`OPENCODE_AGENT`,
  `OPENCODE_MODEL_PROVIDER`, `OPENCODE_MODEL_ID`, `OPENCODE_DIRECTORY`).
- Docstrings y type hints en los módulos de `scripts/`.
- Ordenación por especificidad en `bruce_lib.find_scope_matches` (coincidencia
  exacta antes que CIDR/subdominio).
- `parse_tools.parse_nmap_xml` extrae también el nombre de sistema operativo.

### Cambiado
- `bridge/openwebui-opencode-bridge.mjs`: el fallback de `HOME` usa
  `os.homedir()`; `createServer()`/`start()` y guard de ejecución directa
  permiten importarlo en pruebas sin arrancar el servidor.
- CI instala `requirements.txt` antes de ejecutar la suite de calidad.
- `README.md`, `CONTRIBUTING.md`, `docs/SCRIPTS.md`, `docs/OPERACIONES.md` y
  `bridge/README.md` actualizados (cobertura, pruebas del bridge, pre-commit,
  tutorial y rutas genéricas).
- Referencias a directorios no versionados eliminadas de
  `agents/prompt-engineer.md` y `agents/systems-engineer.md`.
- `scripts/import_nmap.py` reescrito para reutilizar `parse_tools.parse_nmap_xml`
  y `bruce_lib` (se elimina parser XML y conexión SQLite duplicados).
- `scripts/authorize.py` importa `timedelta` al inicio y valida `--valid-hours`
  (1–72) antes de calcular la vigencia.
- `scripts/check_scope.py` simplifica el manejo de excepciones de conexión.
- `scripts/osint_collect.py` simplifica la construcción de extensiones de salida.
- `bridge/openwebui-opencode-bridge.mjs` deriva `OPENCODE_DIRECTORY` de la
  ubicación del script en lugar de una ruta fija; el modelo por defecto se
  unifica como `openrouter/z-ai/glm-5.3:free` en documentación.
- `scripts/secret_scan.sh` amplía exclusiones a directorios de datos y copias de
  terceros (`evidence`, `reports`, `osint_pasivo`, `agency-agents`,
  `opencode-pixel-office`, `dist`).
- `scripts/set_openrouter_key.sh` se instala con permisos `0700` y `setup.sh` los
  refuerza.
- `scripts/prune_reports.py` incorpora type hints en funciones auxiliares.
- `README.md` ampliado con índice de documentación y arquitectura.
- Formateo con Black (línea 100) y correcciones Ruff (UP017 `datetime.UTC`,
  imports sin uso, B904 `raise ... from`) y Mypy (tipado de patrones y guardas
  `isinstance`) en `scripts/` y `tests/`.

### Eliminado
- `osint_pasivo/` (evidencia OSINT de IPs reales) y artefactos basura
  (`opencode-pixel-office.tar.gz` corrupto, `__pycache__`, `.bak`).
- Scripts obsoletos `scripts/Nota_systemd.txt`, `scripts/instalaciones.sh` y
  `scripts/ComandosparaCrearlaLlaveSSHhaciaKaliLinux.sh` (sustituido por la guía
  de documentación).
- Desversionado `agency-agents/` y `opencode-pixel-office/` (copias locales
  conservadas e ignoradas).
- Archivo histórico: scripts one-off movidos a `scripts/archive/`
  (`register_eng002.py`, `register_eng002_raw.py`, `record_mcp_run.py`).
- `Estructura SQLite.md` (sustituido por `docs/DATABASE.md`).

### Corregido
- `.gitignore`: patrón `evidences/` corregido a `evidence/`; añadidos `osint_pasivo/`,
  `agency-agents/`, `opencode-pixel-office/`, `*.pyc`, `*.pyo`, `.venv/`,
  `.ruff_cache/`, `.mypy_cache/`, `.pytest_cache/`, `*.egg-info/`, `*.tar.gz`.
- Referencia a `db/migrate_db.py` corregida a `scripts/migrate_db.py` en
  `docs/OPERACIONES.md`.
- Inconsistencia del modelo por defecto entre `bridge/README.md` y el código.

### Seguridad
- Escaneo de secretos y suites de pruebas verificados tras el refactor
  (`unittest`: 62 tests Python con 78 % de cobertura; `node --test`: 8 tests del
  bridge; `secret_scan.sh`: sin coincidencias).
- Tras la limpieza no quedan en el repositorio evidencias de evaluaciones
  anteriores ni datos de clientes.

## [0.9.0] — 2026-12-19 (referencia)

- Limpieza post-evaluación: base depurada de ENG-2026-004/003, `reports/` vacío y
  `evidence/` eliminado.
- Política de retención (respaldos e informes) con dry-run por defecto.
