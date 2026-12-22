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

import import_nmap  # noqa: E402
import init_db  # noqa: E402
import migrate_db  # noqa: E402
from import_nmap import import_to_db, summarize_hosts  # noqa: E402
from init_db import init_database  # noqa: E402
from migrate_db import existing_columns, migrate, table_exists  # noqa: E402
from parse_tools import parse_nmap_xml  # noqa: E402

SCHEMA = ROOT / "db" / "schema.sql"

NMAP_XML = """<?xml version="1.0" encoding="UTF-8"?>
<nmaprun scanner="nmap" args="nmap -sV -oX scan.xml" version="7.94" xmloutputversion="1.05">
  <host starttime="1" endtime="2">
    <status state="up" reason="syn-ack"/>
    <address addr="10.0.0.10" addrtype="ipv4"/>
    <hostnames><hostname name="web.lab.local" type="PTR"/></hostnames>
    <ports>
      <extraports state="closed" reason="reset" count="998"/>
      <port protocol="tcp" portid="22">
        <state state="open" reason="syn-ack"/>
        <service name="ssh" product="OpenSSH" version="9.6">
          <cpe>cpe:/a:openbsd:openssh:9.6</cpe>
        </service>
      </port>
      <port protocol="tcp" portid="80">
        <state state="closed" reason="reset"/>
        <service name="http"/>
      </port>
    </ports>
    <os><osmatch name="Linux 5.4 - 5.15" accuracy="95"/></os>
  </host>
  <host starttime="1" endtime="2">
    <status state="down" reason="no-response"/>
    <address addr="10.0.0.11" addrtype="ipv4"/>
  </host>
</nmaprun>
"""


class TestInitAndMigrate(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_init_database_without_seed(self):
        db = self.tmp / "empty.db"
        with redirect_stdout(io.StringIO()):
            init_database(db, SCHEMA, seed=False)
        with sqlite3.connect(db) as conn:
            tables = {
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                )
            }
            self.assertEqual(len(tables), 12)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM engagements").fetchone()[0], 0)

    def test_init_database_seed_is_idempotent(self):
        db = self.tmp / "seed.db"
        with redirect_stdout(io.StringIO()):
            init_database(db, SCHEMA, seed=True)
            init_database(db, SCHEMA, seed=True)
        with sqlite3.connect(db) as conn:
            counts = {
                table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for table in ("engagements", "assets", "findings", "evidences", "agent_logs")
            }
        self.assertEqual(counts["engagements"], 1)
        self.assertEqual(counts["assets"], 2)
        self.assertEqual(counts["findings"], 2)
        self.assertEqual(counts["evidences"], 1)
        self.assertGreaterEqual(counts["agent_logs"], 2)

    def test_init_database_missing_schema_raises(self):
        with self.assertRaises(FileNotFoundError):
            init_database(self.tmp / "x.db", self.tmp / "no-existe.sql")

    def test_init_db_cli_main_with_seed(self):
        db = self.tmp / "cli.db"
        out = io.StringIO()
        with (
            mock.patch.object(
                sys,
                "argv",
                ["init_db.py", "--db", str(db), "--schema", str(SCHEMA), "--seed"],
            ),
            redirect_stdout(out),
        ):
            init_db.main()
        self.assertIn("Datos de prueba insertados", out.getvalue())
        with sqlite3.connect(db) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM engagements").fetchone()[0], 1)

    def test_migrate_adds_missing_columns_and_preserves_data(self):
        db = self.tmp / "old.db"
        with sqlite3.connect(db) as conn:
            conn.executescript("""
                CREATE TABLE findings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    engagement_id INTEGER NOT NULL,
                    asset_id INTEGER NOT NULL,
                    finding_code TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    description TEXT NOT NULL
                );
                CREATE TABLE evidences (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    finding_id INTEGER NOT NULL,
                    file_path TEXT NOT NULL,
                    evidence_type TEXT NOT NULL,
                    sha256_hash TEXT
                );
                CREATE TABLE agent_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    engagement_id INTEGER,
                    agent_name TEXT NOT NULL,
                    action_summary TEXT NOT NULL,
                    approved_by_user INTEGER NOT NULL DEFAULT 0
                );
                INSERT INTO findings (engagement_id, asset_id, finding_code, title, severity, description)
                VALUES (1, 1, 'FND-OLD', 'Antiguo', 'Low', 'Dato previo');
                """)
        dry = migrate(db, dry_run=True)
        self.assertTrue(any("ALTER TABLE findings ADD COLUMN cve_ids" in a for a in dry))
        with sqlite3.connect(db) as conn:
            self.assertNotIn("cve_ids", existing_columns(conn, "findings"))
            self.assertTrue(table_exists(conn, "findings"))

        actions = migrate(db)
        self.assertTrue(any("ALTER TABLE findings ADD COLUMN cve_ids" in a for a in actions))
        with sqlite3.connect(db) as conn:
            cols = existing_columns(conn, "findings")
            self.assertTrue({"cve_ids", "verified_by", "verified_at"} <= cols)
            self.assertIn("authorization_id", existing_columns(conn, "agent_logs"))
            row = conn.execute(
                "SELECT finding_code, title FROM findings WHERE finding_code = 'FND-OLD'"
            ).fetchone()
            self.assertEqual(row, ("FND-OLD", "Antiguo"))
            log_count = conn.execute(
                "SELECT COUNT(*) FROM agent_logs WHERE agent_name = 'database-engineer'"
            ).fetchone()[0]
            self.assertEqual(log_count, 1)

        second = migrate(db)
        self.assertFalse(any(a.startswith("ALTER TABLE") for a in second))
        self.assertEqual(migrate(db, dry_run=True), [])


class TestImportNmap(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.db = self.tmp / "redteam.db"
        with redirect_stdout(io.StringIO()):
            init_database(self.db, SCHEMA, seed=True)

    def tearDown(self):
        self._tmp.cleanup()

    def test_parse_and_summarize_hosts(self):
        xml = self.tmp / "scan.xml"
        xml.write_text(NMAP_XML, encoding="utf-8")
        parsed = parse_nmap_xml(xml)
        self.assertEqual(parsed["host_count"], 2)
        up = next(h for h in parsed["hosts"] if h["status"] == "up")
        self.assertEqual(up["address"], "10.0.0.10")
        self.assertEqual(up["os"], "Linux 5.4 - 5.15")
        self.assertEqual(up["open_ports"], [22])
        self.assertEqual(up["extraports"][0]["count"], 998)
        self.assertEqual(up["ports"][0]["service"]["cpe"], ["cpe:/a:openbsd:openssh:9.6"])

        hosts = summarize_hosts(parsed)
        self.assertEqual(len(hosts), 1)
        self.assertEqual(hosts[0]["ip"], "10.0.0.10")
        self.assertEqual(hosts[0]["hostnames"], "web.lab.local")
        self.assertIn("22/tcp ssh OpenSSH 9.6", hosts[0]["services"])

    def test_import_to_db_inserts_then_updates(self):
        hosts = [
            {
                "ip": "10.0.0.50",
                "hostnames": "host.lab",
                "os": "Linux 6.x",
                "services": "22/tcp ssh OpenSSH",
            }
        ]
        first = import_to_db(self.db, "ENG-2026-001", hosts)
        self.assertEqual(first, 1)

        hosts[0]["services"] = "22/tcp ssh OpenSSH; 443/tcp https nginx"
        second = import_to_db(self.db, "ENG-2026-001", hosts)
        self.assertEqual(second, 0)

        with sqlite3.connect(self.db) as conn:
            rows = conn.execute(
                "SELECT identifier, asset_type, os_or_stack, notes FROM assets WHERE identifier = '10.0.0.50'"
            ).fetchall()
            logs = conn.execute(
                "SELECT COUNT(*) FROM agent_logs WHERE action_summary LIKE 'Importación Nmap XML:%'"
            ).fetchone()[0]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], "host")
        self.assertEqual(rows[0][2], "Linux 6.x")
        self.assertIn("443/tcp https nginx", rows[0][3])
        self.assertEqual(logs, 2)


class TestDbToolCli(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_migrate_cli_dry_run_apply_and_missing_db(self):
        db = self.tmp / "empty.db"
        sqlite3.connect(db).close()

        out = io.StringIO()
        with (
            mock.patch.object(sys, "argv", ["migrate_db.py", "--db", str(db), "--dry-run"]),
            redirect_stdout(out),
        ):
            migrate_db.main()
        self.assertIn("[DRY-RUN] TABLA findings: no existe", out.getvalue())

        out = io.StringIO()
        with (
            mock.patch.object(sys, "argv", ["migrate_db.py", "--db", str(db)]),
            redirect_stdout(out),
        ):
            migrate_db.main()
        self.assertIn("[OK] schema.sql aplicado", out.getvalue())
        self.assertIn("Migración aplicada.", out.getvalue())

        out = io.StringIO()
        with (
            mock.patch.object(sys, "argv", ["migrate_db.py", "--db", str(db), "--dry-run"]),
            redirect_stdout(out),
        ):
            migrate_db.main()
        self.assertIn("Esquema ya actualizado", out.getvalue())

        with (
            mock.patch.object(
                sys, "argv", ["migrate_db.py", "--db", str(self.tmp / "no-existe.db")]
            ),
            self.assertRaises(SystemExit),
        ):
            migrate_db.main()

    def test_import_nmap_cli_inserts_hosts_and_rejects_missing_xml(self):
        db = self.tmp / "redteam.db"
        with redirect_stdout(io.StringIO()):
            init_database(db, SCHEMA, seed=True)
        xml = self.tmp / "scan.xml"
        xml.write_text(NMAP_XML, encoding="utf-8")

        out = io.StringIO()
        with (
            mock.patch.object(
                sys,
                "argv",
                [
                    "import_nmap.py",
                    "--code",
                    "ENG-2026-001",
                    "--xml",
                    str(xml),
                    "--db",
                    str(db),
                ],
            ),
            redirect_stdout(out),
        ):
            import_nmap.main()
        self.assertIn("1 hosts activos encontrados, 1 insertados", out.getvalue())
        with sqlite3.connect(db) as conn:
            rows = conn.execute(
                "SELECT identifier FROM assets WHERE identifier = '10.0.0.10'"
            ).fetchall()
        self.assertEqual(rows, [("10.0.0.10",)])

        with (
            mock.patch.object(
                sys,
                "argv",
                [
                    "import_nmap.py",
                    "--code",
                    "ENG-2026-001",
                    "--xml",
                    str(self.tmp / "no-existe.xml"),
                    "--db",
                    str(db),
                ],
            ),
            self.assertRaises(SystemExit),
        ):
            import_nmap.main()

    def test_summarize_hosts_skips_hosts_without_address(self):
        parsed = {
            "hosts": [
                {"status": "up"},
                {"status": "down", "address": "10.0.0.99"},
            ]
        }
        self.assertEqual(summarize_hosts(parsed), [])


if __name__ == "__main__":
    unittest.main()
