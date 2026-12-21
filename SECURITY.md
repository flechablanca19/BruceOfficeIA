# Política de seguridad — BruceOfficeV1.0

## 1. Uso previsto y ético

BruceOfficeV1.0 es un **laboratorio de Red Team** para pruebas **autorizadas**.
Su uso solo es legítimo sobre sistemas propios o con autorización escrita,
explícita y verificable del propietario. El proyecto incorpora controles
deny-by-default y human-in-the-loop, pero la responsabilidad legal del uso recae
en el Operador.

Nunca ejecutes actividad activa sin:
1. objetivo registrado en `assets` (`scripts/check_scope.py`),
2. autorización vigente aprobada por el Operador (`scripts/authorize.py`),
3. ejecución a través del gate de evidencia (`scripts/run_evidence.py`).

## 2. Modelo de seguridad del proyecto

![Gate de autorización HITL: criterios, denegación por defecto y ciclo de vida](docs/assets/diagrams/authorization-gate.svg)

*El gate de `run_evidence.py` exige autorización activa, vigente (≤ 72 h),
del mismo engagement, con el objetivo en alcance y la herramienta permitida;
cualquier fallo deniega con exit code 4.*

- **Autorización verificable:** `authorizations` + `scope_manifests` con hash
  canónico; vigencia máxima 72 h; revocación y cierre desactivan autorizaciones.
- **Integridad de evidencia:** SHA-256 por archivo y por manifiesto de ejecución;
  `verify_evidence.py` detecta alteraciones o archivos ausentes.
- **Separación OSINT/hallazgos:** las afirmaciones de fuentes abiertas
  (`osint_findings`, `verified=0`) no contaminan `findings`.
- **Defensa contra fugas:** `secret_scan.sh` (sin imprimir valores),
  `redact_secrets()`, `sanitize_internal_paths()`, permisos `0600`/`0700` para
  archivos sensibles (`write_private`).
- **Secretos fuera del repositorio:** `.env`, llaves, sesiones y configuración
  local (`config/kali-mcp.json`, `config/openwebui-sessions.json`) están en
  `.gitignore`. Los respaldos son cifrados (GPG/Age).

## 3. Manejo de secretos

- No pegues `.env`, tokens, contraseñas ni llaves en issues, PRs, chats, informes
  o logs.
- Para rotar la API key de OpenRouter usa `./scripts/set_openrouter_key.sh`
  (lectura oculta, escritura atómica, permisos 0600/0700).
- Si un secreto llega a un commit: **revócalo inmediatamente**, rota la
  credencial y limpia el historial (no basta con borrarlo en un commit nuevo).
- `secret_scan.sh` excluye `.env`, `evidence/`, `reports/`, `backups/` y copias de
  terceros; no sustituye una revisión humana del diff.

## 4. Reportar una vulnerabilidad del proyecto

Si encuentras una debilidad en el código, scripts, esquema o puente:

1. **No** abras una issue pública ni publiques detalles explotables.
2. Envía un reporte privado al mantenedor/Operador del repositorio con:
   - componente y versión/commit afectado,
   - descripción del impacto,
   - pasos mínimos de reproducción (sin datos reales ni secretos),
   - mitigación sugerida si la tienes.
3. Acuse de recibo y coordinación de la divulgación en un plazo razonable
   (objetivo: 72 h para acuse, 90 días para divulgación coordinada).

No incluyas en el reporte evidencia real de clientes ni credenciales.

## 5. Alcance de esta política

Aplica al código de BruceOfficeV1.0 (`scripts/`, `bridge/`, `db/`, `templates/`,
`tests/`, `agents/`). No cubre vulnerabilidades de terceros (OpenCode, OpenWebUI,
WeasyPrint, SQLite, Kali Linux, etc.), que deben reportarse a sus respectivos
proyectos.

## 6. Versiones soportadas

| Versión | Soporte de seguridad |
| :--- | :--- |
| 1.0.x | Activo |
