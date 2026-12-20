import hashlib
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import prune_reports as pr  # noqa: E402
from close_engagement import plan_closure  # noqa: E402
from prune_reports import parse_version, report_family, select_kept_ids  # noqa: E402


class TestReportRetention(unittest.TestCase):
    def test_parse_version(self):
        self.assertEqual(parse_version("1.0"), (1, 0))
        self.assertEqual(parse_version("1.10"), (1, 10))
        self.assertGreater(parse_version("1.10"), parse_version("1.2"))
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
