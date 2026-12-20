# Agentes — BruceOfficeV1.0

El equipo está formado por **9 agentes** definidos en `agents/*.md`. Cada archivo
tiene front-matter YAML (`name`, `role`, `description`, `color`, `tools`) seguido
del system prompt operativo. El `admin-general` es el único interlocutor con el
Operador y delega en los especialistas según su especialidad.

## 1. Plantilla del equipo

| Agente | Rol | Herramientas declaradas | Ámbito principal |
| :--- | :--- | :--- | :--- |
| `admin-general` | Administrador General y Orquestador Red Team | agent-delegation, file-read, file-write, sqlite-query | Contacto con el Operador, planificación, delegación, autorizaciones, consolidación |
| `sys-engineer` | Ingeniero en Sistemas e Infraestructura | shell-exec, file-read, file-write | Linux/Windows, redes, Docker, servicios en segundo plano, SSH |
| `sec-engineer` | Ingeniero en Ciberseguridad y Arquitectura | file-read, file-write | Análisis de riesgos, hardening, marcos normativos (OWASP, NIST, CIS, ISO 27001) |
| `pentester` | Ingeniero Pentester (Operaciones Ofensivas) | kali-mcp, file-read, file-write | Reconocimiento, enumeración, validación, post-explotación ética vía MCP Kali |
| `db-engineer` | Ingeniero en Bases de Datos | sqlite-query, file-read, file-write | Esquema SQLite, integridad referencial, consultas de activos/hallazgos/evidencias |
| `dev-engineer` | Ingeniero en Desarrollo y Automatización | file-read, file-write, shell-exec | Scripts Python/Bash/Go, parsers de herramientas, automatización de reportes |
| `soceng-engineer` | Ingeniero en Ingeniería Social y OSINT | file-read, file-write | OSINT, superficie de exposición humana, campañas controladas de concienciación |
| `report-engineer` | Ingeniero en Reportes de Ciberseguridad | file-read, file-write, sqlite-query | Informes ejecutivos/técnicos, métricas CVSS, exportación Markdown/PDF/HTML |
| `prompt-engineer` | Ingeniero en Prompts y Optimización de Agentes | file-read, file-write | Auditoría y mejora de system prompts, plantillas y flujos de razonamiento |

## 2. Reglas críticas (todas las delegaciones)

1. **Human-in-the-Loop:** ninguna acción activa, destructiva o instalación global se
   ejecuta sin plan presentado y aprobación explícita del Operador.
2. **Alcance estricto:** `pentester` y `soceng-engineer` solo operan sobre activos
   autorizados y dentro de `assets`.
3. **Credenciales:** prohibido escribir contraseñas, tokens o llaves privadas en
   logs, reportes, tablas o archivos versionados.
4. **Trazabilidad:** todo hallazgo validado se registra en SQLite (`findings`) antes
   de pasar a `report-engineer`; las afirmaciones OSINT viven separadas
   (`osint_findings`, `verified=0`).

## 3. Flujo de delegación

```text
Operador
   │  objetivo + aprobación
   ▼
admin-general
   ├─► sys-engineer     (infraestructura y laboratorio)
   ├─► sec-engineer     (riesgo, controles, hardening)
   ├─► pentester        (acción activa vía MCP Kali, con autorización AUTH-...)
   ├─► soceng-engineer  (OSINT pasivo / concienciación)
   ├─► db-engineer      (registro SQLite y consultas)
   ├─► dev-engineer     (scripts/automatización)
   ├─► report-engineer  (informe + CVSS)
   └─► prompt-engineer  (mejora de prompts de cualquier agente)
```

## 4. Cómo añadir o modificar un agente

1. Copia la estructura YAML + secciones de un agente existente en `agents/`.
2. Mantén `name` igual al nombre del archivo (sin `.md`).
3. Declara solo las herramientas realmente necesarias (principio de mínimo privilegio).
4. Incluye las reglas HITL, alcance, secretos y trazabilidad del apartado 2.
5. Actualiza la tabla anterior y ejecuta `python3 -m unittest discover -s tests`.
6. Los cambios de prompts deben validarse con `prompt-engineer` antes de commitear.

## 5. Modelos

El modelo por defecto de los agentes se configura en
`~/.config/opencode/opencode.json` (no versionado) y puede sobrescribirse por
agente. El puente de OpenWebUI usa `OPENCODE_AGENT` y `OPENCODE_MODEL_PROVIDER` /
`OPENCODE_MODEL_ID` (ver `.env.example` y `bridge/README.md`).
