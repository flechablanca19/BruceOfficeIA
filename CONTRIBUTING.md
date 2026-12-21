# Contribuir — BruceOfficeV1.0

Gracias por tu interés en mejorar el laboratorio. Este documento describe el
flujo de trabajo, los estándares de código y las comprobaciones obligatorias.

## 1. Preparación del entorno

```bash
git clone <url-del-repo> BruceOfficeV1.0
cd BruceOfficeV1.0
cp .env.example .env && chmod 600 .env     # rellena solo lo necesario
python3 -m pip install --user -r requirements.txt
./scripts/setup.sh --no-pip --test
```

Herramientas de calidad (opcional pero recomendado antes de un PR):

```bash
python3 -m pip install --user -r requirements-dev.txt
# alternativa aislada si pip --user está bloqueado (PEP 668):
# uv venv .venv && uv pip install --python .venv/bin/python -r requirements-dev.txt
```

Requisitos: Python ≥ 3.11 (desarrollado y probado en 3.13), Bash, Node.js ≥ 18
(solo para `bridge/`), SQLite 3. Sin dependencias globales obligatorias.

## 2. Estándares de código

- **Formato y lint:** configuración en [`pyproject.toml`](pyproject.toml)
  (Ruff, Black y Mypy, línea 100, Python 3.11+). `.editorconfig` fija UTF-8, LF
  y espacio de 4/2.
- **Python:** `from __future__ import annotations`, type hints en funciones
  públicas, docstrings en módulos y funciones, `main()` + `if __name__ == "__main__"`.
- **Lógica común:** reutiliza `scripts/bruce_lib.py`; no dupliques parsers,
  conexión SQLite ni verificación de alcance.
- **Base de datos:** cambios **aditivos** en `db/schema.sql` y migración en
  `scripts/migrate_db.py`; prueba con `--dry-run` antes de aplicar.
- **Shell:** `set -euo pipefail` (o `set -uo pipefail` justificado), comillas en
  variables, mensajes a `stderr`, sin secretos en argumentos.
- **Seguridad:** nunca escribas credenciales, tokens o llaves en código, tests,
  fixtures, logs o docs. Redacta salidas con `redact_secrets()` /
  `sanitize_internal_paths()`.
- **Idioma:** documentación y comentarios en español; identificadores de código en
  inglés salvo convenciones existentes.

## 3. Flujo de trabajo

1. Crea una rama descriptiva (`feature/...`, `fix/...`, `docs/...`).
2. Haz cambios pequeños y atómicos.
3. Añade o actualiza pruebas en `tests/`.
4. Actualiza la documentación afectada (`docs/`, `README.md`, `CHANGELOG.md`).
5. Ejecuta las comprobaciones (apartado 4).
6. Abre un Pull Request explicando motivo, alcance y verificación.

### Convención de commits

Usa [Conventional Commits](https://www.conventionalcommits.org/):

```text
feat(scripts): añade parser de salida Nuclei
fix(bridge): corrige timeout en streaming
docs: actualiza catálogo de scripts
refactor(import_nmap): reutiliza parse_tools
test(retention): cubre reasignación de evidencias
chore(deps): actualiza weasyprint
```

## 4. Comprobaciones obligatorias

![Pipeline de calidad: pre-commit, quality.sh, CI, auditoría y cadena de suministro](docs/assets/diagrams/quality-pipeline.svg)

*El mismo conjunto de comprobaciones se ejecuta en local y en CI; cualquier
fallo detiene el flujo antes del merge.*

```bash
./scripts/quality.sh --require-lint
```

El script ejecuta `py_compile`, `unittest` (con cobertura si está instalado y
umbral mínimo del 75 %), `secret_scan.sh`, `node --check` y `node --test`
del bridge (si hay Node), `ruff check scripts tests`, `black --check scripts
tests` y `mypy scripts`. Si las herramientas están en un venv, usa
`QUALITY_BIN=.venv/bin PYTHON_BIN=.venv/bin/python ./scripts/quality.sh --require-lint`.
`./scripts/setup.sh --no-pip --test --lint` equivale a ejecutar la suite completa
durante el bootstrap. CI (`.github/workflows/ci.yml`) aplica las mismas
comprobaciones en Python 3.11 y 3.13, audita dependencias con `pip-audit` y se
complementa con Dependabot y CodeQL. Opcionalmente, instala los hooks locales con
`pip install pre-commit && pre-commit install`.

Para ejecuciones individuales:

```bash
python3 -m py_compile scripts/*.py
python3 -m unittest discover -s tests
python3 -m coverage run --source=scripts --omit='scripts/archive/*' -m unittest discover -s tests
python3 -m coverage report
bash scripts/secret_scan.sh
node --check bridge/openwebui-opencode-bridge.mjs
node --test bridge/test/bridge.test.mjs
ruff check scripts tests
black --check scripts tests
mypy scripts
```

## 5. Criterios para Pull Requests

- [ ] Las pruebas pasan (`unittest` y, si aplica, `pytest`).
- [ ] `secret_scan.sh` termina con código 0.
- [ ] No se añaden `.env`, `*.db`, `evidence/`, `reports/`, `backups/` ni copias de
      terceros (`agency-agents/`, `opencode-pixel-office/`).
- [ ] Cambios de BD documentados y migrables sin pérdida de datos.
- [ ] Scripts nuevos con docstring, `--help`, dry-run por defecto y entrada en
      `docs/SCRIPTS.md`.
- [ ] Cambios de comportamiento reflejados en `CHANGELOG.md`.
- [ ] Ningún cambio reduce las garantías HITL, de alcance o de integridad de
      evidencia.

## 6. Reportar problemas de seguridad

No abras issues públicas para vulnerabilidades. Sigue [`SECURITY.md`](SECURITY.md).
