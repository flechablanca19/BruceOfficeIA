PRAGMA foreign_keys = ON;

-- ============================================================================
-- BruceOfficeV1.0 — Esquema SQLite (v2)
-- Migración aditiva: las instalaciones existentes se actualizan con
-- `python3 scripts/migrate_db.py` (no borra ni reescribe datos).
-- ============================================================================

-- 1. Proyectos / Auditorías
CREATE TABLE IF NOT EXISTS engagements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,              -- Ej: ENG-2026-001
    client_name TEXT NOT NULL,
    scope_summary TEXT,
    start_date TEXT NOT NULL,               -- Formato ISO: YYYY-MM-DD
    end_date TEXT,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('planned', 'active', 'reporting', 'closed')),
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- 2. Activos dentro del alcance
CREATE TABLE IF NOT EXISTS assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    engagement_id INTEGER NOT NULL,
    identifier TEXT NOT NULL,               -- IP, CIDR, dominio o URL
    asset_type TEXT NOT NULL CHECK (asset_type IN ('ip', 'domain', 'webapp', 'api', 'network', 'host', 'other')),
    os_or_stack TEXT,
    notes TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (engagement_id) REFERENCES engagements(id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_assets_engagement_identifier
    ON assets(engagement_id, identifier);

-- 3. Hallazgos / Vulnerabilidades
CREATE TABLE IF NOT EXISTS findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    engagement_id INTEGER NOT NULL,
    asset_id INTEGER NOT NULL,
    finding_code TEXT NOT NULL UNIQUE,      -- Ej: FND-001
    title TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('Critical', 'High', 'Medium', 'Low', 'Info')),
    cvss_score REAL CHECK (cvss_score >= 0.0 AND cvss_score <= 10.0),
    cvss_vector TEXT,
    cwe_id TEXT,
    description TEXT NOT NULL,
    poc TEXT,
    impact TEXT,
    remediation TEXT,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'verified', 'remediated', 'accepted_risk', 'false_positive')),
    discovered_by TEXT DEFAULT 'penetration-tester',
    cve_ids TEXT,                           -- CSV resumen; detalle en cve_references
    verified_by TEXT,
    verified_at TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (engagement_id) REFERENCES engagements(id) ON DELETE CASCADE,
    FOREIGN KEY (asset_id) REFERENCES assets(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_findings_engagement ON findings(engagement_id);
CREATE INDEX IF NOT EXISTS idx_findings_asset ON findings(asset_id);

-- 4. Evidencias vinculadas a hallazgos
CREATE TABLE IF NOT EXISTS evidences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    finding_id INTEGER NOT NULL,
    file_path TEXT NOT NULL,                -- Ruta relativa al proyecto (o absoluta justificada)
    evidence_type TEXT NOT NULL CHECK (evidence_type IN ('screenshot', 'log', 'scan_output', 'script', 'other')),
    sha256_hash TEXT,                       -- Integridad de la evidencia
    caption TEXT,
    tool TEXT,
    target TEXT,
    command TEXT,
    collected_at TEXT,
    verified INTEGER NOT NULL DEFAULT 0 CHECK (verified IN (0, 1)),
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (finding_id) REFERENCES findings(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_evidences_finding ON evidences(finding_id);

-- 5. Bitácora de acciones de agentes (Trazabilidad)
CREATE TABLE IF NOT EXISTS agent_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    engagement_id INTEGER,
    agent_name TEXT NOT NULL,
    action_summary TEXT NOT NULL,
    approved_by_user INTEGER NOT NULL DEFAULT 0 CHECK (approved_by_user IN (0, 1)),
    authorization_id INTEGER,
    target TEXT,
    command TEXT,
    result TEXT,
    model TEXT,
    evidence_path TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (engagement_id) REFERENCES engagements(id) ON DELETE SET NULL
);

-- 6. Autorizaciones explícitas del Operador (Human-in-the-Loop)
CREATE TABLE IF NOT EXISTS authorizations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    auth_code TEXT NOT NULL UNIQUE,         -- Ej: AUTH-20261218-a1b2c3
    engagement_id INTEGER NOT NULL,
    asset_id INTEGER NOT NULL,
    target TEXT NOT NULL,
    target_classes TEXT NOT NULL,           -- JSON array: ["L1","L2"]
    allowed_tools TEXT,                     -- CSV o NULL (todas las permitidas por clase)
    scope_summary TEXT NOT NULL,
    approved_by TEXT NOT NULL DEFAULT 'Operador',
    approval_ref TEXT NOT NULL,             -- Referencia verificable (chat, correo, fecha)
    valid_from TEXT NOT NULL,
    valid_until TEXT NOT NULL,
    body_sha256 TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'expired', 'revoked')),
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (engagement_id) REFERENCES engagements(id) ON DELETE CASCADE,
    FOREIGN KEY (asset_id) REFERENCES assets(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_authorizations_engagement ON authorizations(engagement_id, status);

-- 7. Manifiesto íntegro de cada autorización
CREATE TABLE IF NOT EXISTS scope_manifests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    authorization_id INTEGER NOT NULL,
    engagement_id INTEGER NOT NULL,
    manifest_json TEXT NOT NULL,
    manifest_sha256 TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (authorization_id) REFERENCES authorizations(id) ON DELETE CASCADE,
    FOREIGN KEY (engagement_id) REFERENCES engagements(id) ON DELETE CASCADE
);

-- 8. Ejecuciones de evidencia con manifiesto y hash
CREATE TABLE IF NOT EXISTS evidence_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL UNIQUE,            -- Ej: RUN-20261218T170000Z-a1b2c3
    engagement_id INTEGER NOT NULL,
    authorization_id INTEGER,
    target TEXT NOT NULL,
    tool TEXT NOT NULL,
    command TEXT NOT NULL,
    exit_code INTEGER,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    manifest_path TEXT NOT NULL,
    manifest_sha256 TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (engagement_id) REFERENCES engagements(id) ON DELETE CASCADE,
    FOREIGN KEY (authorization_id) REFERENCES authorizations(id) ON DELETE SET NULL
);

-- 9. Referencias CVE verificadas (NVD / CVE.org / vendor)
CREATE TABLE IF NOT EXISTS cve_references (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    finding_id INTEGER NOT NULL,
    cve_id TEXT NOT NULL,                   -- Ej: CVE-2014-0160
    component TEXT,
    verified_source TEXT NOT NULL CHECK (verified_source IN ('NVD', 'CVE.org', 'vendor', 'mitre')),
    verified_at TEXT,
    cvss_score REAL,
    reachability TEXT NOT NULL DEFAULT 'unknown'
        CHECK (reachability IN ('direct', 'latent', 'conditional', 'not_applicable', 'unknown')),
    notes TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(finding_id, cve_id),
    FOREIGN KEY (finding_id) REFERENCES findings(id) ON DELETE CASCADE
);

-- 10. Fuentes OSINT con procedencia
CREATE TABLE IF NOT EXISTS osint_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    engagement_id INTEGER NOT NULL,
    asset_id INTEGER,
    source_name TEXT NOT NULL,
    source_url TEXT,
    query TEXT,
    source_type TEXT NOT NULL CHECK (source_type IN ('passive', 'active')),
    retrieved_at TEXT NOT NULL,
    raw_file_path TEXT,
    raw_sha256 TEXT,
    confidence TEXT NOT NULL DEFAULT 'medium' CHECK (confidence IN ('low', 'medium', 'high')),
    notes TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (engagement_id) REFERENCES engagements(id) ON DELETE CASCADE,
    FOREIGN KEY (asset_id) REFERENCES assets(id) ON DELETE SET NULL
);

-- 11. Afirmaciones OSINT derivadas (separadas de hallazgos verificados)
CREATE TABLE IF NOT EXISTS osint_findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id INTEGER NOT NULL,
    engagement_id INTEGER NOT NULL,
    asset_id INTEGER,
    category TEXT NOT NULL,
    claim TEXT NOT NULL,
    value TEXT,
    confidence TEXT NOT NULL DEFAULT 'medium' CHECK (confidence IN ('low', 'medium', 'high')),
    verified INTEGER NOT NULL DEFAULT 0 CHECK (verified IN (0, 1)),
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (source_id) REFERENCES osint_sources(id) ON DELETE CASCADE,
    FOREIGN KEY (engagement_id) REFERENCES engagements(id) ON DELETE CASCADE,
    FOREIGN KEY (asset_id) REFERENCES assets(id) ON DELETE SET NULL
);

-- 12. Versiones de informes generados (trazabilidad de entregables)
CREATE TABLE IF NOT EXISTS report_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    engagement_id INTEGER NOT NULL,
    asset_id INTEGER,
    report_path TEXT NOT NULL,
    report_format TEXT NOT NULL CHECK (report_format IN ('md', 'pdf', 'html', 'json')),
    version TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    generated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    generator TEXT,
    notes TEXT,
    FOREIGN KEY (engagement_id) REFERENCES engagements(id) ON DELETE CASCADE,
    FOREIGN KEY (asset_id) REFERENCES assets(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_report_versions_engagement ON report_versions(engagement_id);
