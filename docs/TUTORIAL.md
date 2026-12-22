# Tutorial — Engagement de ejemplo de principio a fin

Guía reproducible que recorre todo el flujo de BruceOfficeV1.0 sobre una base de
datos **temporal** y sin tráfico de red al objetivo ni a fuentes externas: crear
engagement y activo, validar alcance, emitir autorización, ejecutar evidencia
controlada, registrar un hallazgo, verificar integridad, generar y validar el
informe, y cerrar el engagement.

> **Seguridad:** todos los pasos escriben en `/tmp/bruce-tutorial`, no modifican
> `db/redteam.db` ni `evidence/` del repositorio. El comando ejecutado es `echo`
> (inocuo). Para un laboratorio real, sustituye el activo por uno autorizado y
> usa `nmap`/`curl` solo dentro de una autorización vigente.

![Flujo operativo en cinco fases: alcance, OSINT pasivo, ejecución controlada, análisis y cierre](assets/diagrams/workflow-phases.svg)

*El tutorial recorre el flujo operativo sobre una base temporal y sin tráfico de
red externo; la fase de OSINT pasivo (que consulta fuentes de terceros) se
documenta en `docs/OPERACIONES.md` y no se ejecuta aquí.*

Ejecuta todos los comandos desde la raíz del repositorio.

## 0. Preparar el entorno aislado

```bash
TUT=/tmp/bruce-tutorial
rm -rf "$TUT" && mkdir -p "$TUT/evidence" "$TUT/reports"
DB="$TUT/redteam.db"

python3 scripts/init_db.py --db "$DB" --schema db/schema.sql
```

Salida esperada: `[OK] Esquema aplicado en: /tmp/bruce-tutorial/redteam.db`.

## 1. Crear engagement y activo

El engagement se identifica por un código (`TUTORIAL-001`) y el activo debe
existir en `assets` para que el gate de alcance lo permita. La IP `203.0.113.10`
pertenece a TEST-NET-3 (RFC 5737), reservada para documentación.

```bash
python3 - "$DB" <<'PY'
import sqlite3, sys

db = sys.argv[1]
with sqlite3.connect(db) as conn:
    eng_id = conn.execute(
        "INSERT INTO engagements (code, client_name, scope_summary, start_date) VALUES (?, ?, ?, ?)",
        ("TUTORIAL-001", "Laboratorio de ejemplo", "Ejercicio guiado sin tráfico externo", "2026-12-20"),
    ).lastrowid
    conn.execute(
        "INSERT INTO assets (engagement_id, identifier, asset_type, os_or_stack, notes) "
        "VALUES (?, ?, 'ip', 'Linux', 'Activo de ejemplo RFC 5737')",
        (eng_id, "203.0.113.10"),
    )
PY
```

## 2. Validar alcance y emitir autorización

![Gate de autorización: aprobación explícita, vigencia y alcance](assets/diagrams/authorization-gate.svg)

*Aunque el comando sea `echo`, se pasa por el mismo gate que una herramienta
real: sin autorización `AUTH-...` vigente y activo en `assets`, `run_evidence.py`
deniega con exit code 4.*

`check_scope.py` es deny-by-default: devuelve `0` si el objetivo está en
`assets` y `2` si está fuera de alcance.

```bash
python3 scripts/check_scope.py --db "$DB" --code TUTORIAL-001 --target 203.0.113.10 --quiet
echo "scope_ok=$?"    # debe imprimir scope_ok=0
```

La autorización queda vinculada al engagement y al activo, con manifiesto
JSON canónico y SHA-256 en `scope_manifests`. Se captura su código `AUTH-...`
desde la salida JSON:

```bash
AUTH=$(python3 scripts/authorize.py --db "$DB" --code TUTORIAL-001 \
  --target 203.0.113.10 --classes L1,L2 --tools echo \
  --scope "Ejercicio guiado no destructivo" \
  --approval-ref "Tutorial local 2026-12-20" --valid-hours 1 2>/dev/null \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["auth_code"])')
echo "AUTH=$AUTH"
```

En un caso real, `--approval-ref` debe citar la referencia verificable de la
aprobación explícita del Operador y `--valid-hours` no puede superar 72.

## 3. Ejecutar evidencia controlada

`run_evidence.py` verifica autorización vigente, engagement, activo y
herramienta permitida antes de ejecutar. Guarda `stdout.txt`, `stderr.txt`,
`meta.json` y `manifest.json` (SHA-256) y registra la ejecución en
`evidence_runs` y `agent_logs`.

```bash
python3 scripts/run_evidence.py --db "$DB" --code TUTORIAL-001 --auth "$AUTH" \
  --target 203.0.113.10 --tool echo --out-root "$TUT/evidence" --timeout 10 \
  -- echo "Evidencia de prueba del tutorial" > "$TUT/run.json"

python3 -c 'import json; r=json.load(open("/tmp/bruce-tutorial/run.json")); print(r["run_id"], r["manifest_sha256"])'
```

Prueba del control HITL: si se usa una autorización revocada, vencida, una
herramienta no permitida o un target fuera de alcance, el script termina con
código `4` y mensaje `[DENY]`.

## 4. Registrar hallazgo y evidencia

Tras validar la salida, el hallazgo se registra en `findings` y la evidencia
documental en `evidences` con su SHA-256. En una evaluación real, antes de
registrar un CVE hay que verificarlo en NVD/CVE.org y añadirlo a
`cve_references` con su alcanzabilidad.

```bash
python3 - "$DB" "$TUT/run.json" <<'PY'
import hashlib, json, sqlite3, sys
from datetime import UTC, datetime

db, run_json = sys.argv[1], sys.argv[2]
run = json.load(open(run_json, encoding="utf-8"))
stdout_path = run["stdout_path"]
sha = hashlib.sha256(open(stdout_path, "rb").read()).hexdigest()

with sqlite3.connect(db) as conn:
    eng_id = conn.execute(
        "SELECT id FROM engagements WHERE code = 'TUTORIAL-001'"
    ).fetchone()[0]
    asset_id = conn.execute(
        "SELECT id FROM assets WHERE engagement_id = ? AND identifier = '203.0.113.10'",
        (eng_id,),
    ).fetchone()[0]
    finding_id = conn.execute(
        """
        INSERT INTO findings (
            engagement_id, asset_id, finding_code, title, severity, cvss_score,
            cvss_vector, cwe_id, description, poc, impact, remediation, status, discovered_by
        ) VALUES (?, ?, 'FND-TUT-001', 'Hallazgo de ejemplo del tutorial', 'Medium', 5.3,
                  'CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:N/A:N', 'CWE-200',
                  'Hallazgo ilustrativo registrado tras validar la evidencia.',
                  'python3 scripts/run_evidence.py ... -- echo "Evidencia de prueba del tutorial"',
                  'Exposición simulada de información.',
                  'Aplicar el control correspondiente y volver a validar.',
                  'verified', 'penetration-tester')
        """,
        (eng_id, asset_id),
    ).lastrowid
    conn.execute(
        """
        INSERT INTO evidences (
            finding_id, file_path, evidence_type, sha256_hash, caption,
            tool, target, collected_at, verified
        ) VALUES (?, ?, 'log', ?, 'Salida de la ejecución controlada', 'echo', '203.0.113.10', ?, 0)
        """,
        (finding_id, stdout_path, sha, datetime.now(UTC).isoformat()),
    )
PY
```

El CVSS declarado (`5.3`) debe coincidir con el vector v3.1; el validador de
informes recalcula el score localmente.

## 5. Verificar integridad

```bash
python3 scripts/verify_evidence.py --db "$DB" --code TUTORIAL-001
```

Salida esperada: `[OK] Integridad verificada sin errores.` Aparecerá un
`[WARN] ... usa ruta absoluta` porque la evidencia está en `/tmp`; en el flujo
normal la evidencia vive en `evidence/` (relativa al repositorio).

## 6. Generar y validar el informe

```bash
python3 scripts/generate_report.py --db "$DB" --code TUTORIAL-001 \
  --out-dir "$TUT/reports" --no-pdf --register

REPORT=$(ls "$TUT"/reports/reporte_TUTORIAL-001_*_v1.0.md | head -1)
python3 scripts/validate_report.py --file "$REPORT" --db "$DB" --code TUTORIAL-001
```

Salida esperada: `[OK] Informe válido: 1 vector(es) CVSS verificados, 0 CVE
referenciado(s).` El informe queda registrado en `report_versions` con su
SHA-256 y el sidecar `.md.sha256` junto al archivo. Si tienes `weasyprint`
instalado, omite `--no-pdf` para obtener también el PDF.

## 7. Cerrar el engagement

El cierre es dry-run por defecto. Con `--apply` pasa el engagement a `closed`,
desactiva las autorizaciones activas (`expired`/`revoked`) y lo registra en
`agent_logs`.

```bash
python3 scripts/close_engagement.py --db "$DB" --code TUTORIAL-001 --end-date 2026-12-20
python3 scripts/close_engagement.py --db "$DB" --code TUTORIAL-001 --end-date 2026-12-20 --apply

python3 scripts/verify_evidence.py --db "$DB" --code TUTORIAL-001
```

Tras el cierre, cualquier actividad nueva exige una autorización nueva.

## 8. Limpiar

```bash
rm -rf "$TUT"
```

## Variantes útiles

- **OSINT pasivo:** añade un activo de dominio/IP y ejecuta
  `python3 scripts/osint_collect.py --db "$DB" --code TUTORIAL-001 --asset-id 1 --dry-run`
  antes de lanzar consultas reales; después genera el informe con
  `generate_osint_report.py`. Las afirmaciones OSINT nunca se mezclan con
  `findings` verificados.
- **Flujo real sobre la BD del repositorio:** omite `--db "$DB"` y `--out-dir`
  para usar `db/redteam.db`, `evidence/` y `reports/` (todos ignorados por Git).
- **Respaldo previo:** `./scripts/backup_workspace.sh` antes de tocar la BD real.
- **Validación automática:** `./scripts/quality.sh` ejecuta tests, cobertura,
  escaneo de secretos y lint; ver [`CONTRIBUTING.md`](../CONTRIBUTING.md).
