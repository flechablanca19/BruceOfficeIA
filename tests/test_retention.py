import hashlib
import io
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import prune_reports as pr  # noqa: E402
from close_engagement import plan_closure  # noqa: E402
from init_db import init_database  # noqa: E402
from prune_reports import parse_version, report_family, select_kept_ids  # noqa: E402

SCHEMA = ROOT / "db" / "schema.sql"


class TestReportRetention(unittest.TestCase):
    def test_parse_version(self):
        self.assertEqual(parse_version("1.0"), (1, 0))
        self.assertEqual(parse_version("1.10"), (1, 10))
        self.assertGreater(parse_version("1.10"), parse_version("1.2"))
        self.assertEqual(parse_version("1.2a"), (1, 2))
        self.assertEqual(parse_version("1.abc"), (1, 0))
        self.assertEqual(parse_version(""), (0,))

    def test_family(self):
        self.assertEqual(
            report_family({"report_path": "reports/osint_X.md", "generator": ""}),
            "osint",
        )
        self.assertEqual(
            report_family(
                {"report_path": "reports/x.md", "generator": "scripts/generate_report.py"}
            ),
            "pentest",
        )

    def test_select_keeps_latest_version_per_group(self):
        rows = [
            {
                "id": 1,
                "engagement_id": 2,
                "asset_id": 3,
                "report_path": "reports/pentest-ENG/209_pentest.md",
                "version": "1.0",
                "generator": "manual",
            },
            {
                "id": 2,
                "engagement_id": 2,
                "asset_id": 3,
                "report_path": "reports/pentest-ENG/209_pentest.pdf",
                "version": "1.0",
                "generator": "manual",
            },
            {
                "id": 3,
                "engagement_id": 2,
                "asset_id": 3,
                "report_path": "reports/reporte_ENG_209_v1.1.md",
                "version": "1.1",
                "generator": "scripts/generate_report.py",
            },
            {
                "id": 4,
                "engagement_id": 2,
                "asset_id": 3,
                "report_path": "reports/reporte_ENG_209_v1.1.pdf",
                "version": "1.1",
                "generator": "scripts/generate_report.py",
            },
            {
                "id": 5,
                "engagement_id": 2,
                "asset_id": 3,
                "report_path": "reports/osint_ENG_209_v1.0.md",
                "version": "1.0",
                "generator": "scripts/generate_osint_report.py",
            },
            {
                "id": 6,
                "engagement_id": 2,
                "asset_id": 3,
                "report_path": "reports/osint_ENG_209_v1.0.pdf",
                "version": "1.0",
                "generator": "scripts/generate_osint_report.py",
            },
            {
                "id": 7,
                "engagement_id": 2,
                "asset_id": None,
                "report_path": "reports/reporte_ENG_v1.1.md",
                "version": "1.1",
                "generator": "scripts/generate_report.py",
            },
        ]
        self.assertEqual(select_kept_ids(rows), {3, 4, 5, 6, 7})


class TestEvidenceRepair(unittest.TestCase):
    def test_remaps_stale_documental_evidence_to_kept_report(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            reports = root / "reports"
            reports.mkdir()
            report = reports / "vigente.md"
            report.write_text("informe v1.1", encoding="utf-8")

            conn = sqlite3.connect(":memory:")
            conn.row_factory = sqlite3.Row
            conn.executescript("""
                CREATE TABLE assets(id INTEGER PRIMARY KEY, identifier TEXT);
                CREATE TABLE findings(id INTEGER PRIMARY KEY, engagement_id INTEGER, asset_id INTEGER);
                CREATE TABLE evidences(
                    id INTEGER PRIMARY KEY, finding_id INTEGER, file_path TEXT,
                    tool TEXT, target TEXT, collected_at TEXT, verified INTEGER, caption TEXT
                );
                INSERT INTO assets VALUES (3, '209.13.97.59');
                INSERT INTO findings VALUES (18, 2, 3);
                INSERT INTO evidences VALUES
                    (18, 18, 'reports/viejo.md', 'nmap', '209.13.97.59', '2026-12-16', 1, 'vieja');
                """)
            kept_rows = [
                {
                    "id": 17,
                    "engagement_id": 2,
                    "asset_id": 3,
                    "report_path": "reports/vigente.md",
                    "report_format": "md",
                    "version": "1.1",
                    "generated_at": "2026-12-19T09:57:00Z",
                    "generator": "scripts/generate_report.py",
                }
            ]
            kept_files = {
                report.resolve(),
                (reports / "vigente.md.sha256").resolve(),
            }
            original_root = pr.REPO_ROOT
            pr.REPO_ROOT = root
            try:
                result = pr.plan_evidence_repair(conn, kept_rows, kept_files)
                self.assertEqual(len(result["stale"]), 1)
                self.assertEqual(len(result["inserts"]), 1)
                ins = result["inserts"][0]
                self.assertEqual(ins["file_path"], "reports/vigente.md")
                self.assertEqual(
                    ins["sha256_hash"],
                    hashlib.sha256(b"informe v1.1").hexdigest(),
                )

                # Idempotencia: si la evidencia ya apunta al informe vigente no hay cambios.
                conn.execute("UPDATE evidences SET file_path = 'reports/vigente.md' WHERE id = 18")
                again = pr.plan_evidence_repair(conn, kept_rows, kept_files)
                self.assertEqual(again["stale"], [])
                self.assertEqual(again["inserts"], [])
            finally:
                pr.REPO_ROOT = original_root
                conn.close()

    def test_repair_skips_finding_that_already_has_kept_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            reports = root / "reports"
            reports.mkdir()
            report = reports / "vigente.md"
            report.write_text("informe v1.1", encoding="utf-8")
            conn = sqlite3.connect(":memory:")
            conn.row_factory = sqlite3.Row
            conn.executescript("""
                CREATE TABLE assets(id INTEGER PRIMARY KEY, identifier TEXT);
                CREATE TABLE findings(id INTEGER PRIMARY KEY, engagement_id INTEGER, asset_id INTEGER);
                CREATE TABLE evidences(
                    id INTEGER PRIMARY KEY, finding_id INTEGER, file_path TEXT,
                    tool TEXT, target TEXT, collected_at TEXT, verified INTEGER, caption TEXT
                );
                INSERT INTO assets VALUES (3, '209.13.97.59');
                INSERT INTO findings VALUES (18, 2, 3);
                INSERT INTO evidences VALUES
                    (18, 18, 'reports/vigente.md', 'nmap', '209.13.97.59', '2026-12-16', 1, 'vigente'),
                    (19, 18, 'reports/viejo.md', 'nmap', '209.13.97.59', '2026-12-16', 1, 'vieja');
                """)
            kept_rows = [
                {
                    "id": 17,
                    "engagement_id": 2,
                    "asset_id": 3,
                    "report_path": "reports/vigente.md",
                    "report_format": "md",
                    "version": "1.1",
                    "generated_at": "2026-12-19T09:57:00Z",
                    "generator": "scripts/generate_report.py",
                }
            ]
            kept_files = {
                report.resolve(),
                (reports / "vigente.md.sha256").resolve(),
            }
            original_root = pr.REPO_ROOT
            pr.REPO_ROOT = root
            try:
                result = pr.plan_evidence_repair(conn, kept_rows, kept_files)
                self.assertEqual(len(result["stale"]), 1)
                self.assertEqual(result["inserts"], [])
            finally:
                pr.REPO_ROOT = original_root
                conn.close()

    def test_remove_empty_dirs_missing_root_and_non_empty(self):
        original = pr.REPORTS_DIR
        try:
            with tempfile.TemporaryDirectory() as td:
                pr.REPORTS_DIR = Path(td) / "no-existe"
                self.assertEqual(pr._remove_empty_dirs(), [])

                root = Path(td) / "reports"
                nested = root / "sub"
                nested.mkdir(parents=True)
                (nested / "file.txt").write_text("x", encoding="utf-8")
                pr.REPORTS_DIR = root
                self.assertEqual(pr._remove_empty_dirs(), [])
                self.assertTrue(nested.is_dir())
        finally:
            pr.REPORTS_DIR = original


class TestPruneReportsPipeline(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.reports = self.root / "reports"
        self.reports.mkdir()
        self.db = self.root / "redteam.db"
        with redirect_stdout(io.StringIO()):
            init_database(self.db, SCHEMA, seed=False)
        self._orig_root = pr.REPO_ROOT
        self._orig_reports = pr.REPORTS_DIR
        pr.REPO_ROOT = self.root
        pr.REPORTS_DIR = self.reports.resolve()

    def tearDown(self):
        pr.REPO_ROOT = self._orig_root
        pr.REPORTS_DIR = self._orig_reports
        self._tmp.cleanup()

    def _seed(self) -> None:
        (self.reports / "reporte_ENG_10_v1.0.md").write_text("viejo", encoding="utf-8")
        (self.reports / "reporte_ENG_10_v1.0.md.sha256").write_text("old", encoding="utf-8")
        (self.reports / "reporte_ENG_10_v1.1.md").write_text("vigente", encoding="utf-8")
        (self.reports / "reporte_ENG_10_v1.1.md.sha256").write_text("new", encoding="utf-8")
        (self.reports / "osint_ENG_10_v1.0.md").write_text("osint", encoding="utf-8")
        (self.reports / "huerfano.txt").write_text("basura", encoding="utf-8")
        (self.reports / "vacio").mkdir()
        with sqlite3.connect(self.db) as conn:
            conn.executescript("""
                INSERT INTO engagements (id, code, client_name, scope_summary, start_date)
                    VALUES (1, 'ENG-10', 'Cliente', 'Lab', '2026-01-01');
                INSERT INTO assets (id, engagement_id, identifier, asset_type)
                    VALUES (3, 1, '10.0.0.10', 'ip');
                INSERT INTO findings (id, engagement_id, asset_id, finding_code, title, severity, description)
                    VALUES (7, 1, 3, 'FND-7', 'Hallazgo', 'Low', 'Descripción');
                INSERT INTO report_versions
                    (id, engagement_id, asset_id, report_path, report_format, version, sha256, generated_at, generator)
                VALUES
                    (1, 1, 3, 'reports/reporte_ENG_10_v1.0.md', 'md', '1.0', 'x', '2026-12-01', 'manual'),
                    (2, 1, 3, 'reports/reporte_ENG_10_v1.1.md', 'md', '1.1', 'y', '2026-12-19T09:00:00Z', 'scripts/generate_report.py'),
                    (3, 1, 3, 'reports/osint_ENG_10_v1.0.md', 'md', '1.0', 'z', '2026-12-19', 'scripts/generate_osint_report.py');
                INSERT INTO evidences
                    (id, finding_id, file_path, evidence_type, sha256_hash, caption, tool, target, collected_at, verified)
                VALUES
                    (11, 7, 'reports/reporte_ENG_10_v1.0.md', 'other', 'x', 'vieja', 'nmap', '10.0.0.10', '2026-12-01', 1);
                """)

    def _run_main(self, *extra: str) -> str:
        out = io.StringIO()
        with (
            mock.patch.object(sys, "argv", ["prune_reports.py", "--db", str(self.db), *extra]),
            redirect_stdout(out),
        ):
            pr.main()
        return out.getvalue()

    def test_plan_rejects_report_path_outside_reports_dir(self):
        rows = [
            {
                "id": 1,
                "engagement_id": 1,
                "asset_id": 3,
                "report_path": "../evil.md",
                "report_format": "md",
                "version": "1.0",
                "generator": "",
            }
        ]
        with self.assertRaises(SystemExit):
            pr.plan(rows)

    def test_dry_run_reports_changes_without_touching_files_or_db(self):
        self._seed()
        output = self._run_main()
        self.assertIn("Dry-run: ejecutar con --apply", output)
        self.assertIn("[DRY-RUN] fila report_version #1", output)
        self.assertIn("[DRY-RUN] archivo huérfano", output)
        self.assertIn("[DRY-RUN] sidecar", output)
        self.assertTrue((self.reports / "reporte_ENG_10_v1.0.md").exists())
        self.assertTrue((self.reports / "huerfano.txt").exists())
        with sqlite3.connect(self.db) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM report_versions").fetchone()[0], 3)
            self.assertEqual(conn.execute("SELECT id FROM evidences").fetchall(), [(11,)])

    def test_apply_prunes_obsolete_rows_files_orphans_and_repairs_evidence(self):
        self._seed()
        output = self._run_main("--apply")
        self.assertIn("[OK] Política aplicada", output)
        self.assertIn("[DELETED DIR]", output)

        self.assertFalse((self.reports / "reporte_ENG_10_v1.0.md").exists())
        self.assertFalse((self.reports / "reporte_ENG_10_v1.0.md.sha256").exists())
        self.assertFalse((self.reports / "huerfano.txt").exists())
        self.assertFalse((self.reports / "vacio").exists())
        self.assertTrue((self.reports / "reporte_ENG_10_v1.1.md").exists())
        self.assertTrue((self.reports / "reporte_ENG_10_v1.1.md.sha256").exists())
        self.assertTrue((self.reports / "osint_ENG_10_v1.0.md").exists())

        with sqlite3.connect(self.db) as conn:
            conn.row_factory = sqlite3.Row
            kept_ids = {r[0] for r in conn.execute("SELECT id FROM report_versions")}
            evidence = conn.execute(
                "SELECT file_path, evidence_type, sha256_hash, verified, tool, target FROM evidences"
            ).fetchall()
            logs = conn.execute(
                "SELECT action_summary FROM agent_logs WHERE action_summary LIKE '[RETENCION-INFORMES]%'"
            ).fetchall()
        self.assertEqual(kept_ids, {2, 3})
        self.assertEqual(len(evidence), 1)
        ev = evidence[0]
        self.assertEqual(ev["file_path"], "reports/reporte_ENG_10_v1.1.md")
        self.assertEqual(ev["evidence_type"], "other")
        self.assertEqual(ev["verified"], 1)
        self.assertEqual(ev["tool"], "nmap")
        self.assertEqual(
            ev["sha256_hash"],
            hashlib.sha256((self.reports / "reporte_ENG_10_v1.1.md").read_bytes()).hexdigest(),
        )
        self.assertEqual(len(logs), 1)
        self.assertIn("1 fila(s) obsoleta(s)", logs[0]["action_summary"])

        # Una segunda pasada no tiene nada que podar.
        again = self._run_main("--apply")
        self.assertIn("No hay informes obsoletos que podar", again)

    def test_apply_ignores_symlinks_pointing_outside_reports(self):
        self._seed()
        outside = self.root / "fuera.txt"
        outside.write_text("no debe borrarse", encoding="utf-8")
        link = self.reports / "enlace.txt"
        link.symlink_to(outside)

        self._run_main("--apply")

        self.assertTrue(outside.exists())
        self.assertTrue(link.is_symlink())

    def test_apply_failure_rolls_back(self):
        self._seed()
        with sqlite3.connect(self.db) as conn:
            conn.execute(
                "CREATE TRIGGER fail_log BEFORE INSERT ON agent_logs "
                "BEGIN SELECT RAISE(ABORT, 'fallo simulado'); END"
            )
        with self.assertRaises(sqlite3.IntegrityError):
            self._run_main("--apply")
        with sqlite3.connect(self.db) as conn:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM report_versions").fetchone()[0], 3
            )
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM evidences").fetchone()[0], 1)
        self.assertTrue((self.reports / "reporte_ENG_10_v1.0.md").exists())

    def test_evidence_repair_requires_a_kept_pentest_report(self):
        self._seed()
        with sqlite3.connect(self.db) as conn:
            conn.row_factory = sqlite3.Row
            with self.assertRaises(SystemExit):
                pr.plan_evidence_repair(conn, [], set())

    def test_evidence_repair_fails_if_kept_report_file_is_missing(self):
        with sqlite3.connect(self.db) as conn:
            conn.row_factory = sqlite3.Row
            conn.executescript("""
                INSERT INTO engagements (id, code, client_name, scope_summary, start_date)
                    VALUES (1, 'ENG-10', 'Cliente', 'Lab', '2026-01-01');
                INSERT INTO assets (id, engagement_id, identifier, asset_type)
                    VALUES (3, 1, '10.0.0.10', 'ip');
                INSERT INTO findings (id, engagement_id, asset_id, finding_code, title, severity, description)
                    VALUES (7, 1, 3, 'FND-7', 'Hallazgo', 'Low', 'Descripción');
                INSERT INTO evidences (id, finding_id, file_path, evidence_type)
                    VALUES (11, 7, 'reports/viejo.md', 'other');
            """)
            kept_rows = [
                {
                    "id": 2,
                    "engagement_id": 1,
                    "asset_id": 3,
                    "report_path": "reports/inexistente_v1.1.md",
                    "report_format": "md",
                    "version": "1.1",
                    "generated_at": "2026-12-19",
                    "generator": "scripts/generate_report.py",
                }
            ]
            with self.assertRaises(SystemExit):
                pr.plan_evidence_repair(conn, kept_rows, set())


class TestCloseEngagementPlan(unittest.TestCase):
    def test_expires_or_revokes_active_authorizations(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            CREATE TABLE engagements(id INTEGER PRIMARY KEY, code TEXT, status TEXT, end_date TEXT);
            CREATE TABLE authorizations(
                id INTEGER PRIMARY KEY, engagement_id INTEGER, auth_code TEXT,
                status TEXT, valid_until TEXT
            );
            INSERT INTO engagements VALUES (2, 'ENG-2026-002', 'active', NULL);
            INSERT INTO authorizations VALUES
                (1, 2, 'AUTH-OLD', 'active', '2020-01-01T00:00:00Z'),
                (2, 2, 'AUTH-NEW', 'active', '2999-01-01T00:00:00Z'),
                (3, 2, 'AUTH-REV', 'revoked', '2999-01-01T00:00:00Z');
            """)
        result = plan_closure(conn, "ENG-2026-002", "2026-12-19")
        changes = {c["auth_code"]: c["new_status"] for c in result["auth_changes"]}
        self.assertEqual(changes, {"AUTH-OLD": "expired", "AUTH-NEW": "revoked"})
        self.assertFalse(result["already_closed"])
        conn.close()


if __name__ == "__main__":
    unittest.main()
