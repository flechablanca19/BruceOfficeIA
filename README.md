# BruceOfficeV1.0

Laboratorio de Red Team y Ciberseguridad con trazabilidad en SQLite: autorizaciones,
evidencia con SHA-256, hallazgos, referencias CVE, informes y OSINT pasivo.

> **Uso autorizado únicamente.** Toda prueba activa requiere autorización registrada
> (`scripts/authorize.py`) y aprobación explícita del Operador. No almacenar
> credenciales en texto plano ni en informes/logs. Las autorizaciones vencidas no
> habilitan actividad nueva.

## Inicio rápido

```bash
./scripts/setup.sh --no-pip --test     # verificaciones base y estado de la BD
python3 -m unittest discover -s tests  # pruebas unitarias
bash scripts/secret_scan.sh            # escaneo de secretos (no imprime valores)
python3 scripts/verify_evidence.py --code ENG-2026-002
```

## Flujo operativo

| Fase | Herramientas |
| :--- | :--- |
| 0. Alcance y autorización | `scripts/authorize.py`, `scripts/check_scope.py` |
| 1. Reconocimiento | `scripts/osint_collect.py` (OSINT pasivo), salidas crudas en `evidence/` |
| 2. Ejecución controlada | `scripts/run_evidence.py` (gate de autorización + manifiesto SHA-256) |
| 3. Análisis y registro | `scripts/parse_tools.py`, `cvss_util.py`, `import_nmap.py` |
| 4. Informes y cierre | `scripts/generate_report.py`, `generate_osint_report.py`, `validate_report.py`, `close_engagement.py` |

## Estructura

- `agents/` — definiciones de los 9 agentes del equipo.
- `templates/` — checklist PTES y plantillas de informe/revisión.
- `scripts/` — gates, evidencia, parsers, informes y utilidades.
- `db/redteam.db` — activos, autorizaciones, evidencias, hallazgos, OSINT, informes.
- `evidence/<ENG>/` — evidencia cruda y manifiestos (permisos 0600).
- `reports/` — informes vigentes (md + pdf + `.sha256`).
- `docs/OPERACIONES.md` — procedimiento detallado y reglas críticas.
- `bridge/` — puente OpenWebUI ↔ OpenCode.

## Retención (política 2026-12-19)

- **Respaldos:** solo el más reciente (`scripts/prune_backups.sh`, retención 1 por defecto).
- **Informes:** solo la última versión por informe lógico (`scripts/prune_reports.py`).
- Ambos scripts son dry-run por defecto; usar `--apply` para ejecutar.

```bash
bash scripts/prune_backups.sh --apply
python3 scripts/prune_reports.py --apply
```

## Seguridad

- `.env` (0600) contiene credenciales locales y está excluido del control de versiones
  y de `secret_scan.sh`; nunca pegarlo en chats, informes o logs.
- Rotación de la API key de OpenRouter: `./scripts/set_openrouter_key.sh`
  (lectura oculta por teclado) y luego `pm2 restart openwebui-opencode-bridge`.
- Respaldos cifrados opcionales: `./scripts/backup_workspace.sh --method gpg`.
