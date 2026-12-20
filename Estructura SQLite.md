---

## 3. Estructura de Carpetas y Esquema SQLite

### Estructura de Carpetas del Proyecto

```text
redteam-workspace/
├── .env                        # Credenciales y configuración (en .gitignore)
├── .gitignore                  # Excluye .env, *.db, llaves SSH y evidencias crudas
├── agents/                     # System prompts de los 9 agentes (agency-agents)
│   ├── admin-general.md
│   ├── sys-engineer.md
│   ├── sec-engineer.md
│   ├── pentester.md
│   ├── db-engineer.md
│   ├── dev-engineer.md
│   ├── soceng-engineer.md
│   ├── report-engineer.md
│   └── prompt-engineer.md
├── config/                     # Configuración de MCP Kali Linux y Pixel Office
│   ├── kali-mcp.json
│   └── pixel-office-layout.json
├── db/                         # Base de datos SQLite y migraciones
│   ├── schema.sql
│   └── redteam.db
├── evidence/                   # Evidencias organizadas por proyecto
│   └── ENG-001/
│       ├── scans/              # Salidas crudas (Nmap, Nuclei, etc.)
│       ├── screenshots/        # Capturas de PoC
│       └── logs/               # Logs de ejecución de comandos
├── reports/                    # Reportes generados (MD, PDF, HTML)
├── scripts/                    # Automatizaciones (exportador SQLite -> MD/PDF)
└── templates/                  # Plantillas de reportes y prompts
    └── pentest_report_template.md